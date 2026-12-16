"""画后 Sound Skill 声音精修闭环引擎（Post-Visual Sound Pass）。

定位：在“画面全部定型、出预览接触表（contact_sheet.jpg）之后，正式整片渲染之前”独立运行，
把“已定型画面材质 + 精确毫秒级动作锚点 + 留白禁区”打包喂给 Sound Skill，完成：
1. `build_sound_brief` — 生成画后声音勘测单（output/sound_pass_brief.json & .md）；
2. `apply_sound_pass` — 自动检索/下载/声学体检/绑定实录音效 + 快速全片预混音 + 9 项 audio_qa 体检 + 写入 audio.sound_pass 状态与中文编排摘要；
3. `render_sound_preview` — 无需整片渲染，快速导出带完整最终混音（人声降噪 + BGM 闪避 + 峰值对齐 SFX）的 3–5 秒声画抽听小样或全片混音预听轨；
4. `format_sound_summary_zh` — 生成面向用户的大白话声音编排摘要，随预览接触表一并呈报验收。
"""

from __future__ import annotations

import json
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .audio import (
    MASTER_PROFILES,
    build_sfx_events,
    measure_ebur128,
    render_mixed_audio,
    resolve_bgm_plan,
    resolve_pause_windows,
)
from .config import ASSETS_AUDIO_CUSTOM_DIR, ASSETS_AUDIO_V3_DIR, resolve_ffmpeg_binaries
from .probe import probe_video
from .sfx import (
    autofill_project_sfx,
    inspect_sfx_audio,
    load_sfx_source_config,
    resolve_motion_cue_query,
)

_AUDIO_EXTS = {".wav", ".mp3", ".ogg", ".flac", ".m4a"}
_DECORATIVE_TRANSITION_SFX = frozenset({
    "whoosh_cut",
    "swoosh_reverse",
    "whip_pan",
    "air_slide_soft",
    "pop_card",
})
_BGM_STYLE_LABELS_ZH: dict[str, str] = {
    "clean_minimal": "极简科技脉冲",
    "groove_tech": "律动电子科技",
    "business_pulse": "商业洞察节奏",
    "warm_story": "温暖叙事原声",
    "cinematic_epic": "电影感史诗氛围",
    "indie_vibe": "轻快独立律动",
    "phonk_showreel": "强节奏卡点电子",
    "nudisco_ui": "轻奢霓虹电子",
    "lofi_editorial": "克制编辑部 Lo-Fi",
    "felt_piano": "柔和毛毡钢琴",
    "silicon_minimal": "硅谷冷感极简",
    "science_pulse": "科普探索脉动",
    "chill_jazz": "松弛轻爵士",
    "investigative_doc": "深度调查纪录片",
    "humanist_hope": "人文希望弦乐",
    "deep_house_design": "设计感深邃舞曲",
    "deep_ambient": "深空低频氛围",
}
_PROFILE_LABELS_ZH: dict[str, str] = {
    "viral_explainer": "爆款口播响度（贴耳有力）",
    "editorial_cinema": "纪录质感响度（自然耐听）",
    "music_showcase": "音乐卡点响度（节拍突出）",
}


def _fmt_tc(sec: float) -> str:
    s = max(0.0, float(sec))
    m = int(s // 60)
    r = s - m * 60
    return f"{m:02d}:{r:05.2f}"


def _estimate_duration(proj: Path, storyboard: dict[str, Any]) -> float:
    for cand in (proj / "voice_master.wav", proj / "cut.mp4"):
        if cand.is_file():
            try:
                d = float(probe_video(cand).get("duration") or 0.0)
                if d > 0:
                    return d
            except Exception:
                pass
    meta = storyboard.get("meta") or {}
    if isinstance(meta, dict) and meta.get("duration"):
        try:
            d = float(meta["duration"])
            if d > 0:
                return d
        except (TypeError, ValueError):
            pass
    max_t = 0.0
    for sc in storyboard.get("scenes") or []:
        if isinstance(sc, dict):
            max_t = max(max_t, float(sc.get("end", 0.0)))
    for cl in storyboard.get("media_clips") or []:
        if isinstance(cl, dict):
            max_t = max(max_t, float(cl.get("end", 0.0)))
    for cue in ((storyboard.get("audio") or {}).get("sfx_cues") or []):
        if isinstance(cue, dict):
            max_t = max(max_t, float(cue.get("t", 0.0)) + 1.0)
    return max(5.0, max_t)


def _load_project_storyboard_for_sound(proj: Path) -> tuple[dict[str, Any], bool]:
    """加载分镜用于画后声音精修；若为 Vibe 3D/卡点项目（无 storyboard.json），自动从 Vibe 清单/时间线/画面稿桥接。"""
    sb_path = proj / "storyboard.json"
    if sb_path.is_file():
        return json.loads(sb_path.read_text(encoding="utf-8")), False

    manifest_path = proj / "output" / "vibe_audio_manifest.json"
    tl_path = proj / "timeline.json"
    film_path = proj / "film.js"
    if not (manifest_path.is_file() or tl_path.is_file() or film_path.is_file()):
        raise FileNotFoundError(f"未找到分镜文件: {sb_path}")

    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.is_file() else {}
    timeline = json.loads(tl_path.read_text(encoding="utf-8")) if tl_path.is_file() else {}
    vs_path = proj / "visual_script.json"
    vs = json.loads(vs_path.read_text(encoding="utf-8")) if vs_path.is_file() else {}

    duration = float(manifest.get("duration") or timeline.get("duration") or 15.0)
    vibe_meta = manifest.get("meta") if isinstance(manifest.get("meta"), dict) else {}
    audio_mode = str(
        vibe_meta.get("audioMode")
        or manifest.get("audio_mode")
        or timeline.get("audio_mode")
        or ("voice" if (proj / "voice_master.wav").is_file() else "bgm_direct")
    ).strip().lower()
    raw_sfx = manifest.get("sfx") if isinstance(manifest.get("sfx"), list) else []
    sound_actions = vibe_meta.get("soundActions") if isinstance(vibe_meta.get("soundActions"), list) else []

    sfx_cues: list[dict[str, Any]] = []
    for c in raw_sfx:
        if not isinstance(c, dict):
            continue
        item = dict(c)
        if "name" not in item and "sfx" in item:
            item["name"] = item["sfx"]
        sfx_cues.append(item)

    scenes: list[dict[str, Any]] = []
    sk_path = proj / "output" / "speech_skeleton.json"
    skeleton = json.loads(sk_path.read_text(encoding="utf-8")) if sk_path.is_file() else {}
    if isinstance(vs.get("shots"), list) and vs["shots"]:
        for idx, sh in enumerate(vs["shots"], start=1):
            if not isinstance(sh, dict):
                continue
            scenes.append({
                "id": str(sh.get("id") or f"s{idx:02d}"),
                "start": float(sh.get("start", 0.0)),
                "end": float(sh.get("end", duration)),
                "said": str(sh.get("said") or ""),
                "visual_vision": str(sh.get("visual_vision") or ""),
                "camera_and_lighting": str(sh.get("camera_and_lighting") or ""),
                "lexicon_refs": sh.get("lexicon_refs") or [],
                "speech_cues": sh.get("speech_cues") or [],
                "no_edit": bool(sh.get("no_edit")),
            })
    elif isinstance(skeleton.get("lines"), list) and skeleton["lines"]:
        for idx, ln in enumerate(skeleton["lines"], start=1):
            if not isinstance(ln, dict):
                continue
            ls = float(ln.get("start", 0.0))
            le = float(ln.get("end", ls + 1.0))
            line_actions = [
                {
                    "id": f"act_{i + 1}",
                    "at_word": str(a.get("action") or a.get("name") or f"action_{i + 1}"),
                    "t": round((float(a.get("start", 0.0)) + float(a.get("end", 0.0))) * 0.5, 3),
                    "action": f"{a.get('action', '')} ({a.get('name', '')}) [{a.get('start', 0)}-{a.get('end', 0)}s]",
                }
                for i, a in enumerate(sound_actions)
                if isinstance(a, dict) and ls - 0.2 <= float(a.get("start", 0.0)) <= le + 0.2
            ]
            scenes.append({
                "id": f"line_{idx:02d}",
                "start": ls,
                "end": le,
                "said": str(ln.get("text") or ""),
                "visual_vision": f"Vibe 3D 配音舞台（audioMode={audio_mode}）",
                "speech_cues": line_actions,
            })
    else:
        action_cues = [
            {
                "id": f"act_{i + 1}",
                "at_word": str(a.get("action") or a.get("name") or f"action_{i + 1}"),
                "t": round((float(a.get("start", 0.0)) + float(a.get("end", 0.0))) * 0.5, 3),
                "action": f"{a.get('action', '')} ({a.get('name', '')}) [{a.get('start', 0)}-{a.get('end', 0)}s]",
            }
            for i, a in enumerate(sound_actions)
            if isinstance(a, dict)
        ]
        scenes.append({
            "id": "vibe_stage",
            "start": 0.0,
            "end": duration,
            "said": "",
            "visual_vision": f"Vibe 3D 舞台（audioMode={audio_mode}）",
            "speech_cues": action_cues,
        })

    bgm_raw = str(vibe_meta.get("bgm") or "clean_minimal").strip()
    bgm_enabled = bgm_raw.lower() != "none"
    bgm_style = (bgm_raw[4:] if bgm_raw.lower().startswith("bgm_") else bgm_raw) if bgm_enabled else "clean_minimal"
    default_profile = "music_showcase" if audio_mode == "bgm_direct" else "viral_explainer"
    master_profile = str(vibe_meta.get("masterProfile") or default_profile).lower().strip()

    synth = {
        "meta": {
            "duration": duration,
            "no_presenter": not bool(manifest.get("has_video", False)),
            "engine": "vibe",
            "production_mode": "cinema_3d",
            "audio_mode": audio_mode,
            "sound_actions": sound_actions,
            "vibe_meta": vibe_meta,
        },
        "scenes": scenes,
        "audio": {
            "bgm_style": bgm_style,
            "bgm_enabled": bgm_enabled,
            "master_profile": master_profile,
            "sfx_policy": "curated",
            "sfx_cues": sfx_cues,
        },
    }
    return synth, True


def _resolve_voice_source(proj: Path) -> Path | None:
    for cand in (proj / "voice_master.wav", proj / "cut.mp4"):
        if cand.is_file():
            return cand
    return None


def _file_exists_for_sfx(proj: Path, ref: str) -> bool:
    if not ref:
        return False
    p = Path(ref)
    if p.is_file():
        return True
    if (proj / ref).is_file():
        return True
    if (proj / "assets" / "sfx" / ref).is_file():
        return True
    return False


def find_unresolved_sfx_queries(
    storyboard: dict[str, Any],
    project_dir: str | Path | None = None,
) -> list[dict[str, Any]]:
    """扫描 storyboard 中仍处于占位状态的 `sfx_query` / `search:` 条目（尚未下载绑定真实文件）。"""
    proj = Path(project_dir).resolve() if project_dir is not None else None
    unresolved: list[dict[str, Any]] = []
    audio_cfg = storyboard.get("audio") or {}

    def _has_file(ref: str) -> bool:
        if not ref:
            return False
        if proj is None:
            return Path(ref).is_file()
        return _file_exists_for_sfx(proj, ref)

    for c_idx, cue in enumerate(audio_cfg.get("sfx_cues") or []):
        if not isinstance(cue, dict):
            continue
        raw_path = str(cue.get("path") or cue.get("file") or "").strip()
        raw_name = str(cue.get("name") or cue.get("sfx") or "").strip()
        raw_query = str(cue.get("sfx_query") or cue.get("query") or "").strip()
        if not raw_query and raw_name.lower().startswith("search:"):
            raw_query = raw_name[7:].strip()
        if raw_query and not _has_file(raw_path):
            unresolved.append({
                "where": f"audio.sfx_cues[{c_idx}]",
                "t": float(cue.get("t", 0.0)),
                "query": raw_query,
            })

        for l_idx, lay in enumerate(cue.get("layers") or []):
            if not isinstance(lay, dict):
                continue
            l_path = str(lay.get("path") or lay.get("file") or "").strip()
            l_name = str(lay.get("name") or lay.get("sfx") or "").strip()
            l_query = str(lay.get("sfx_query") or lay.get("query") or "").strip()
            if not l_query and l_name.lower().startswith("search:"):
                l_query = l_name[7:].strip()
            if l_query and not _has_file(l_path):
                unresolved.append({
                    "where": f"audio.sfx_cues[{c_idx}].layers[{l_idx}]",
                    "t": float(cue.get("t", 0.0)),
                    "query": l_query,
                })

    for s_idx, sc in enumerate(storyboard.get("scenes") or []):
        if not isinstance(sc, dict):
            continue
        sc_sfx = str(sc.get("sfx") or "").strip()
        sc_query = str(sc.get("sfx_query") or "").strip()
        if not sc_query and sc_sfx.lower().startswith("search:"):
            sc_query = sc_sfx[7:].strip()
        if sc_query and not _has_file(sc_sfx):
            unresolved.append({
                "where": f"scenes[{s_idx}]({sc.get('id', s_idx)})",
                "t": float(sc.get("start", 0.0)),
                "query": sc_query,
            })

    return unresolved


def detect_return_to_presenter_times(storyboard: dict[str, Any]) -> list[float]:
    """识别 person 轨中从非 full（画中画/隐藏/分屏等）切回 full（真人主讲）的精确时间点。"""
    meta = storyboard.get("meta") or {}
    if isinstance(meta, dict) and meta.get("no_presenter"):
        return []
    person_list = [p for p in (storyboard.get("person") or []) if isinstance(p, dict) and p.get("t") is not None]
    if len(person_list) < 2:
        return []
    ordered = sorted(person_list, key=lambda x: float(x.get("t", 0.0)))
    returns: list[float] = []
    prev_mode = str(ordered[0].get("mode") or "full").lower().strip()
    for seg in ordered[1:]:
        cur_mode = str(seg.get("mode") or "full").lower().strip()
        t_val = float(seg.get("t", 0.0))
        if cur_mode == "full" and prev_mode != "full" and t_val > 0.05:
            returns.append(round(t_val, 3))
        prev_mode = cur_mode
    return returns


def _person_mode_at(storyboard: dict[str, Any], t: float) -> str:
    person_list = [p for p in (storyboard.get("person") or []) if isinstance(p, dict) and p.get("t") is not None]
    if not person_list:
        meta = storyboard.get("meta") or {}
        return "hidden" if (isinstance(meta, dict) and meta.get("no_presenter")) else "full"
    ordered = sorted(person_list, key=lambda x: float(x.get("t", 0.0)))
    mode = str(ordered[0].get("mode") or "full").lower().strip()
    for seg in ordered:
        if float(seg.get("t", 0.0)) <= t + 1e-6:
            mode = str(seg.get("mode") or "full").lower().strip()
        else:
            break
    return mode


def _detect_rapid_media_cuts(storyboard: dict[str, Any]) -> list[float]:
    clips = sorted(
        [
            c
            for c in (storyboard.get("media_clips") or [])
            if isinstance(c, dict) and str(c.get("layout") or "") != "ambient_bg"
        ],
        key=lambda c: float(c.get("start", 0.0)),
    )
    rapid: list[float] = []
    for i in range(1, len(clips)):
        dt = float(clips[i].get("start", 0.0)) - float(clips[i - 1].get("start", 0.0))
        if 0.0 <= dt < 1.0:
            rapid.append(round(float(clips[i].get("start", 0.0)), 3))
    return rapid


def _strip_js_comments_simple(src: str) -> str:
    """移除 JS 块注释与整行 // 注释，避免把被注释掉的 cue 调用当成真实锚点。"""
    src = re.sub(r"/\*[\s\S]*?\*/", " ", src)
    return "\n".join(re.sub(r"^\s*//.*$", "", line) for line in src.splitlines())


def _first_num(mapping: dict[str, Any], keys: tuple[str, ...]) -> float | None:
    for key in keys:
        if key in mapping and mapping[key] is not None:
            try:
                return float(mapping[key])
            except (TypeError, ValueError):
                continue
    return None


def _extract_visual_motion_peaks(
    proj: Path,
    storyboard: dict[str, Any],
) -> list[dict[str, Any]]:
    """从铁闸 3 验收报告或 motion_audit 提取每幕真实主动作爆发峰与落定时刻。"""
    scenes = [sc for sc in (storyboard.get("scenes") or []) if isinstance(sc, dict)]
    scene_ranges: list[dict[str, Any]] = []
    scene_ranges_by_id: dict[str, dict[str, Any]] = {}
    for idx, sc in enumerate(scenes, start=1):
        sid = str(sc.get("id") or sc.get("renderer") or f"s{idx:02d}")
        st = float(sc.get("start", 0.0))
        ed = float(sc.get("end", st))
        item = {"scene_id": sid, "scene_index": idx - 1, "start": st, "end": ed}
        scene_ranges.append(item)
        scene_ranges_by_id[sid] = item

    def _scene_id_for_time(t: float) -> str:
        for r in scene_ranges:
            if r["start"] - 1e-4 <= t <= r["end"] + 1e-4:
                return str(r["scene_id"])
        if scene_ranges:
            nearest = min(scene_ranges, key=lambda r: abs(t - 0.5 * (r["start"] + r["end"])))
            return str(nearest["scene_id"])
        return ""

    time_keys = ("peak_t", "peak_time", "peak_time_sec", "t", "time", "at", "sec", "timestamp", "sample_t")
    diff_keys = ("diff_score", "frame_diff", "diff", "change_ratio", "max_diff", "max_change_ratio", "score", "motion", "value", "peak_diff")
    sid_keys = ("scene_id", "scene", "renderer")
    settle_keys = ("settle_t", "settle_time", "settle_at", "settled_t")

    def _parse_blocks(blocks: list[Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        points: list[dict[str, Any]] = []
        fallbacks: list[dict[str, Any]] = []

        def _walk(node: Any, default_sid: str = "") -> None:
            if isinstance(node, list):
                for item in node:
                    _walk(item, default_sid)
                return
            if not isinstance(node, dict):
                return
            sid = ""
            for k in sid_keys:
                v = node.get(k)
                if isinstance(v, str) and v.strip():
                    sid = v.strip()
                    break
            if not sid and isinstance(node.get("id"), str):
                id_raw = str(node.get("id")).strip()
                if id_raw in scene_ranges_by_id or (node.get("t") is None and node.get("max_diff") is not None):
                    sid = id_raw
            if not sid and node.get("scene_index") is not None:
                try:
                    s_idx = int(node["scene_index"])
                    if 0 <= s_idx < len(scene_ranges):
                        sid = str(scene_ranges[s_idx]["scene_id"])
                except (TypeError, ValueError):
                    pass
            if not sid:
                sid = default_sid
            for nested_key in (
                "pairs", "curve", "samples", "frames", "points", "series",
                "motion_curve", "frame_diffs", "motion_profile", "peak",
                "peaks", "motion", "motion_peak",
            ):
                nested = node.get(nested_key)
                if isinstance(nested, (list, dict)):
                    _walk(nested, sid)
            t_val = _first_num(node, time_keys)
            d_val = _first_num(node, diff_keys)
            if t_val is not None and d_val is not None:
                resolved_sid = sid or _scene_id_for_time(t_val)
                point = {"scene_id": resolved_sid, "t": round(t_val, 3), "diff_score": round(d_val, 4)}
                settle_val = _first_num(node, settle_keys)
                if settle_val is not None:
                    point["settle_t"] = round(settle_val, 3)
                points.append(point)
            elif d_val is not None and t_val is None and sid:
                range_info = scene_ranges_by_id.get(sid) or {}
                fallbacks.append({
                    "scene_id": sid,
                    "diff_score": round(d_val, 4),
                    "scene_start": range_info.get("start"),
                    "scene_end": range_info.get("end"),
                })
            # 兼容 {"s01": [...], "s02": [...]} / {"times": [...], "diffs": [...]} 映射
            times = node.get("times") or node.get("sample_times")
            vals = node.get("diffs") or node.get("diff_scores") or node.get("values") or node.get("frame_diffs")
            if isinstance(times, list) and isinstance(vals, list):
                for t_i, d_i in zip(times, vals):
                    try:
                        tf, df = float(t_i), float(d_i)
                    except (TypeError, ValueError):
                        continue
                    resolved_sid = sid or _scene_id_for_time(tf)
                    points.append({"scene_id": resolved_sid, "t": round(tf, 3), "diff_score": round(df, 4)})
            for k, v in node.items():
                if k in (
                    "pairs", "curve", "samples", "frames", "points", "series",
                    "motion_curve", "frame_diffs", "motion_profile", "peak", "peaks",
                    "motion", "motion_peak", "times", "sample_times", "diffs",
                    "diff_scores", "values",
                ):
                    continue
                if isinstance(v, (list, dict)) and k in scene_ranges_by_id:
                    _walk(v, k)

        for blk in blocks:
            _walk(blk)
        return points, fallbacks

    def _peaks_from_blocks(blocks: list[Any], source: str) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        pts, fallbacks = _parse_blocks(blocks)
        grouped: dict[str, list[dict[str, Any]]] = {}
        for p in pts:
            grouped.setdefault(str(p["scene_id"]), []).append(p)
        peaks: list[dict[str, Any]] = []
        for sid, sc_pts in grouped.items():
            sc_pts.sort(key=lambda x: x["t"])
            peak_pt = max(sc_pts, key=lambda x: x["diff_score"])
            peak_t = float(peak_pt["t"])
            peak_diff = float(peak_pt["diff_score"])
            stable_thr = max(0.005, peak_diff * 0.15)
            settle_t: float | None = None
            explicit_settle = peak_pt.get("settle_t")
            if explicit_settle is not None:
                try:
                    settle_t = float(explicit_settle)
                except (TypeError, ValueError):
                    settle_t = None
            after = [p for p in sc_pts if float(p["t"]) > peak_t + 1e-6]
            if settle_t is None:
                for p in after:
                    if float(p["diff_score"]) <= stable_thr:
                        settle_t = float(p["t"])
                        break
            if settle_t is None:
                if after:
                    settle_t = float(after[0]["t"])
                else:
                    info = scene_ranges_by_id.get(sid) or {}
                    sc_end = float(info.get("end", peak_t + 0.25))
                    settle_t = min(sc_end, peak_t + 0.25) if sc_end > peak_t else peak_t
            idx_val = (scene_ranges_by_id.get(sid) or {}).get("scene_index")
            if idx_val is None:
                try:
                    idx_val = int(re.search(r"(\d+)$", sid).group(1)) - 1  # type: ignore[union-attr]
                except Exception:
                    idx_val = len(peaks)
            peaks.append({
                "scene_id": sid,
                "scene_index": idx_val,
                "peak_t": round(peak_t, 3),
                "t": round(peak_t, 3),
                "time": round(peak_t, 3),
                "diff_score": round(peak_diff, 4),
                "settle_t": round(max(peak_t, settle_t), 3),
                "source": source,
            })
        peaks.sort(key=lambda x: float(x["peak_t"]))
        return peaks, fallbacks

    acc_blocks: list[Any] = []
    acc_path = proj / "output" / "acceptance_audit.json"
    if acc_path.is_file():
        try:
            acc = json.loads(acc_path.read_text(encoding="utf-8"))
            g3 = ((acc.get("gates") or {}).get("gate3") or {}) if isinstance(acc, dict) else {}
            for container in (g3, acc):
                if not isinstance(container, dict):
                    continue
                for key in (
                    "motion_curve", "motion_series", "motion_samples", "frame_diffs", "curve",
                    "samples", "frames", "motion_points", "scene_verdicts", "scenes",
                    "scene_peaks", "motion_peaks", "peaks", "motion_profile", "frame_diff_curve",
                ):
                    if key in container and container[key]:
                        acc_blocks.append(container[key])
        except Exception:
            acc_blocks = []
    acc_peaks, acc_fallbacks = _peaks_from_blocks(acc_blocks, "acceptance_audit") if acc_blocks else ([], [])

    ma_blocks: list[Any] = []
    ma_path = proj / "output" / "motion_audit.json"
    if ma_path.is_file():
        try:
            ma = json.loads(ma_path.read_text(encoding="utf-8"))
            if isinstance(ma, dict):
                for key in ("scenes", "motion_curve", "motion_peaks", "peaks"):
                    if key in ma and ma[key]:
                        ma_blocks.append(ma[key])
        except Exception:
            ma_blocks = []
    ma_peaks, ma_fallbacks = _peaks_from_blocks(ma_blocks, "motion_audit") if ma_blocks else ([], [])

    if acc_peaks:
        # 若验收报告只覆盖部分幕，可用 motion_audit 补齐真实落点
        have = {p["scene_id"] for p in acc_peaks}
        return acc_peaks + [p for p in ma_peaks if p["scene_id"] not in have]
    if ma_peaks:
        return ma_peaks
    # 兼容仅含每幕 max_diff、没有时间曲线的旧验收报告：用幕区间落点给出保守锚点
    fallback_peaks: list[dict[str, Any]] = []
    for fb in acc_fallbacks or ma_fallbacks:
        sid = str(fb["scene_id"])
        info = scene_ranges_by_id.get(sid) or {}
        st = float(info.get("start", fb.get("scene_start") or 0.0))
        ed = float(info.get("end", fb.get("scene_end") or (st + 0.5)))
        peak_t = round(st + min(0.8, max(0.0, (ed - st) * 0.35)), 3)
        settle_t = round(min(ed, st + max(0.25, (ed - st) * 0.75)), 3)
        fallback_peaks.append({
            "scene_id": sid,
            "scene_index": info.get("scene_index", len(fallback_peaks)),
            "peak_t": peak_t,
            "t": peak_t,
            "time": peak_t,
            "diff_score": float(fb["diff_score"]),
            "settle_t": max(peak_t, settle_t),
            "source": "acceptance_scene_max_diff",
        })
    fallback_peaks.sort(key=lambda x: float(x["peak_t"]))
    return fallback_peaks


def _split_js_call_args(args_text: str) -> list[str]:
    parts: list[str] = []
    buf: list[str] = []
    depth_paren = depth_brace = depth_bracket = 0
    quote: str | None = None
    esc = False
    for ch in args_text:
        if quote is not None:
            buf.append(ch)
            if esc:
                esc = False
            elif ch == "\\":
                esc = True
            elif ch == quote:
                quote = None
            continue
        if ch in ("'", '"', "`"):
            quote = ch
            buf.append(ch)
        elif ch == "(":
            depth_paren += 1
            buf.append(ch)
        elif ch == ")":
            depth_paren = max(0, depth_paren - 1)
            buf.append(ch)
        elif ch == "{":
            depth_brace += 1
            buf.append(ch)
        elif ch == "}":
            depth_brace = max(0, depth_brace - 1)
            buf.append(ch)
        elif ch == "[":
            depth_bracket += 1
            buf.append(ch)
        elif ch == "]":
            depth_bracket = max(0, depth_bracket - 1)
            buf.append(ch)
        elif ch == "," and depth_paren == 0 and depth_brace == 0 and depth_bracket == 0:
            parts.append("".join(buf).strip())
            buf = []
        else:
            buf.append(ch)
    tail = "".join(buf).strip()
    if tail:
        parts.append(tail)
    return parts


def _parse_js_string_literal(token: str) -> str | None:
    tok = token.strip()
    if len(tok) >= 2 and tok[0] in ("'", '"', "`") and tok[-1] == tok[0]:
        inner = tok[1:-1]
        inner = inner.replace("\\n", "\n").replace("\\t", "\t").replace("\\'", "'").replace('\\"', '"').replace("\\\\", "\\")
        return inner
    return None


def _extract_script_cue_anchors(
    proj: Path,
    storyboard: dict[str, Any],
) -> list[dict[str, Any]]:
    """静态解析 scenes.js 中的 ctx.cueRaw/cue/cueSpan/KC.cueRaw 调用并绑定精确秒数。"""
    js_path = proj / "scenes.js"
    if not js_path.is_file():
        return []
    try:
        raw_js = js_path.read_text(encoding="utf-8")
    except Exception:
        return []
    js = _strip_js_comments_simple(raw_js)

    scene_map: dict[str, dict[str, Any]] = {}
    all_scenes: list[dict[str, Any]] = []
    for idx, sc in enumerate(storyboard.get("scenes") or [], start=1):
        if not isinstance(sc, dict):
            continue
        sid = str(sc.get("id") or sc.get("renderer") or sc.get("scene") or f"s{idx:02d}")
        info = {"id": sid, "scene": sc, "start": float(sc.get("start", 0.0)), "end": float(sc.get("end", 0.0))}
        all_scenes.append(info)
        for key in (sc.get("id"), sc.get("renderer"), sc.get("scene"), sc.get("template"), sid):
            if isinstance(key, str) and key.strip():
                scene_map.setdefault(key.strip(), info)

    def_re = re.compile(r"""(?:KC|KouboCanvas|KouboStage)\.(?:defineScene|registerRenderer)\s*\(\s*['"]([^'"]+)['"]""")
    defs = [(m.start(), m.group(1).strip()) for m in def_re.finditer(js)]

    def _scene_id_at(pos: int) -> str:
        sid = ""
        for start_pos, name in defs:
            if start_pos <= pos:
                sid = name
            else:
                break
        return sid

    def _resolve_word_in_scene(sc_info: dict[str, Any] | None, word: str) -> tuple[float | None, float | None]:
        if sc_info is not None:
            sc = sc_info["scene"]
            cues = [c for c in (sc.get("speech_cues") or []) if isinstance(c, dict)]
            for cue in cues:
                if str(cue.get("id") or "") == word or str(cue.get("at_word") or "") == word:
                    t_val = cue.get("t")
                    if t_val is not None:
                        dur_val = cue.get("duration")
                        return float(t_val), float(dur_val) if dur_val is not None else None
                    lt = cue.get("local_t")
                    if lt is not None:
                        dur_val = cue.get("duration")
                        return float(sc_info["start"]) + float(lt), float(dur_val) if dur_val is not None else None
            for cue in cues:
                at_word = str(cue.get("at_word") or "")
                if at_word and (word in at_word or at_word in word):
                    if cue.get("t") is not None:
                        dur_val = cue.get("duration")
                        return float(cue["t"]), float(dur_val) if dur_val is not None else None
        # 全片 speech_cues 兜底
        for info in all_scenes:
            for cue in (info["scene"].get("speech_cues") or []):
                if not isinstance(cue, dict):
                    continue
                if str(cue.get("id") or "") == word or str(cue.get("at_word") or "") == word:
                    if cue.get("t") is not None:
                        dur_val = cue.get("duration")
                        return float(cue["t"]), float(dur_val) if dur_val is not None else None
        return None, None

    subs: list[dict[str, Any]] = []
    sub_path = proj / "subtitles.json"
    if sub_path.is_file():
        try:
            loaded = json.loads(sub_path.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                subs = [s for s in loaded if isinstance(s, dict)]
        except Exception:
            subs = []

    def _resolve_word_in_subtitles(sc_info: dict[str, Any] | None, word: str) -> float | None:
        candidates: list[dict[str, Any]] = []
        for s in subs:
            try:
                st_s, ed_s = float(s.get("start", 0.0)), float(s.get("end", 0.0))
            except (TypeError, ValueError):
                continue
            if sc_info is not None and not (st_s <= sc_info["end"] + 0.05 and ed_s >= sc_info["start"] - 0.05):
                continue
            if word and word in str(s.get("text") or ""):
                candidates.append(s)
        if not candidates and sc_info is None:
            candidates = [s for s in subs if word and word in str(s.get("text") or "")]
        if not candidates:
            return None
        s = min(candidates, key=lambda x: abs(float(x.get("start", 0.0)) - (sc_info["start"] if sc_info else 0.0)))
        text = str(s.get("text") or "")
        idx = max(0, text.find(word))
        st_s, ed_s = float(s.get("start", 0.0)), float(s.get("end", 0.0))
        ratio = idx / max(1, len(text))
        return round(st_s + max(0.0, ed_s - st_s) * ratio, 3)

    call_re = re.compile(r"\b(ctx|KC|KouboCanvas)\.(cueRaw|cueSpan|cue)\s*\(")
    anchors: list[dict[str, Any]] = []
    call_idx = 0
    for m in call_re.finditer(js):
        receiver = m.group(1)
        method = m.group(2)
        open_pos = m.end() - 1
        depth = 0
        quote: str | None = None
        esc = False
        end_pos = -1
        for i in range(open_pos, len(js)):
            ch = js[i]
            if quote is not None:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == quote:
                    quote = None
                continue
            if ch in ("'", '"', "`"):
                quote = ch
            elif ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0:
                    end_pos = i
                    break
        if end_pos < 0:
            continue
        args_text = js[open_pos + 1 : end_pos]
        args = _split_js_call_args(args_text)
        call_idx += 1
        sid_ctx = _scene_id_at(m.start())
        sc_info = scene_map.get(sid_ctx) or (all_scenes[0] if len(all_scenes) == 1 else None)

        def _first_str_from(start_i: int = 0) -> tuple[int, str] | tuple[None, None]:
            for i_a in range(start_i, len(args)):
                lit = _parse_js_string_literal(args[i_a])
                if lit is not None:
                    return i_a, lit
            return None, None

        opts_text = "\n".join(a for a in args if a.strip().startswith("{"))
        finish_at = bool(re.search(r"finishAt\s*:\s*true", opts_text, re.IGNORECASE))
        m_lead = re.search(r"\bleadSec\s*:\s*(-?(?:\d+(?:\.\d+)?|\.\d+))", opts_text, re.IGNORECASE)
        lead_sec = float(m_lead.group(1)) if m_lead else 0.0
        m_dur = re.search(r"\bdur\s*:\s*(-?(?:\d+(?:\.\d+)?|\.\d+))", opts_text, re.IGNORECASE)
        opt_dur = float(m_dur.group(1)) if m_dur else None

        words: list[str] = []
        word_start_idx = 0
        if method == "cueSpan":
            str_indices = []
            for i_a, a in enumerate(args):
                if _parse_js_string_literal(a) is not None:
                    str_indices.append(i_a)
            if receiver in ("KC", "KouboCanvas"):
                kc_indices = [i_a for i_a in str_indices if i_a >= 2]
                if len(kc_indices) >= 2:
                    str_indices = kc_indices
            for i_a in str_indices[:2]:
                lit = _parse_js_string_literal(args[i_a])
                if lit is not None:
                    words.append(lit)
        else:
            search_start = 2 if receiver in ("KC", "KouboCanvas") else 0
            i_str, lit = _first_str_from(search_start)
            if i_str is None and search_start > 0:
                i_str, lit = _first_str_from(0)
            if i_str is not None and lit is not None:
                word_start_idx = i_str
                words.append(lit)
        if not words:
            continue

        word = words[0]
        end_word = words[1] if len(words) > 1 else ""
        cue_time, cue_dur = _resolve_word_in_scene(sc_info, word)
        if cue_time is None:
            cue_time = _resolve_word_in_subtitles(sc_info, word)
        end_time: float | None = None
        if end_word:
            end_time, _ = _resolve_word_in_scene(sc_info, end_word)
            if end_time is None:
                end_time = _resolve_word_in_subtitles(sc_info, end_word)

        dur_val: float | None = opt_dur
        if dur_val is None and method == "cue":
            for a in args[word_start_idx + 1 :]:
                if _parse_js_string_literal(a) is None and re.fullmatch(r"-?(?:\d+(?:\.\d+)?|\.\d+)", a.strip()):
                    dur_val = float(a.strip())
                    break
            if dur_val is None and cue_dur is not None:
                dur_val = cue_dur
            if dur_val is None:
                dur_val = 0.38
        elif dur_val is None and method == "cueRaw":
            dur_val = cue_dur if cue_dur is not None else 0.55
        elif dur_val is None and method == "cueSpan":
            if cue_time is not None and end_time is not None:
                dur_val = round(max(0.0, end_time - cue_time), 3)

        if cue_time is None:
            at_sec: float | None = None
            start_sec: float | None = None
            end_sec: float | None = None
        else:
            at_sec = round(cue_time - lead_sec, 3)
            if finish_at and dur_val is not None:
                start_sec = round(at_sec - dur_val, 3)
                end_sec = at_sec
            else:
                start_sec = at_sec
                end_sec = round(at_sec + (dur_val or 0.0), 3)
        anchors.append({
            "call_index": call_idx,
            "scene_id": sid_ctx or (str(sc_info["id"]) if sc_info else ""),
            "method": method,
            "word": word,
            "keyword": word,
            "end_word": end_word,
            "at_sec": at_sec,
            "t": at_sec,
            "finishAt": finish_at,
            "finish_at": finish_at,
            "dur": round(float(dur_val), 3) if dur_val is not None else None,
            "lead_sec": round(lead_sec, 3),
            "start_sec": start_sec,
            "end_sec": end_sec,
            "resolved": cue_time is not None,
        })
    anchors.sort(key=lambda a: (float(a["at_sec"]) if a.get("at_sec") is not None else 1e9, int(a.get("call_index") or 0)))
    return anchors


def build_sound_brief(
    project_dir: str | Path,
    *,
    write: bool = True,
    custom_dir: Path = ASSETS_AUDIO_CUSTOM_DIR,
) -> dict[str, Any]:
    """基于已定型的画面分镜与精确动作时间点，生成画后 Sound Skill 声音勘测单。"""
    proj = Path(project_dir).resolve()
    storyboard, is_vibe = _load_project_storyboard_for_sound(proj)
    duration = _estimate_duration(proj, storyboard)
    audio_cfg = storyboard.get("audio") or {}
    meta = storyboard.get("meta") or {}
    cfg = load_sfx_source_config()

    real_global_slots = (
        {
            p.stem
            for p in custom_dir.iterdir()
            if p.is_file() and p.suffix.lower() in _AUDIO_EXTS and not p.stem.startswith("bgm_")
        }
        if custom_dir.is_dir()
        else set()
    )
    sfx_dir = proj / "assets" / "sfx"
    proj_local_slots = (
        {p.stem for p in sfx_dir.iterdir() if p.is_file() and p.suffix.lower() in _AUDIO_EXTS}
        if sfx_dir.is_dir()
        else set()
    )

    # 读取可选的 visual_script.resolved.json 补充更丰富的视觉材质描写
    vs_map: dict[str, dict[str, Any]] = {}
    vs_resolved_path = proj / "visual_script.resolved.json"
    if vs_resolved_path.is_file():
        try:
            vs_data = json.loads(vs_resolved_path.read_text(encoding="utf-8"))
            for sh in vs_data.get("shots") or []:
                if isinstance(sh, dict) and sh.get("id"):
                    vs_map[str(sh["id"])] = sh
        except Exception:
            pass

    media_map = {
        str(c.get("id") or ""): c
        for c in (storyboard.get("media_clips") or [])
        if isinstance(c, dict) and c.get("id")
    }
    return_times = detect_return_to_presenter_times(storyboard)
    rapid_cuts = _detect_rapid_media_cuts(storyboard)
    unresolved = find_unresolved_sfx_queries(storyboard, proj)
    visual_motion_peaks = _extract_visual_motion_peaks(proj, storyboard)
    script_cue_anchors = _extract_script_cue_anchors(proj, storyboard)

    existing_cues = [c for c in (audio_cfg.get("sfx_cues") or []) if isinstance(c, dict)]
    pause_windows = resolve_pause_windows(proj)
    bgm_plan = resolve_bgm_plan(
        storyboard,
        duration,
        custom_dir=custom_dir,
        pause_windows=pause_windows,
        warn_on_fallback=False,
    )

    scenes_brief: list[dict[str, Any]] = []
    silence_scenes: list[str] = []

    for idx, sc in enumerate(storyboard.get("scenes") or [], start=1):
        if not isinstance(sc, dict):
            continue
        sid = str(sc.get("id") or f"s{idx:02d}")
        st = round(float(sc.get("start", 0.0)), 3)
        ed = round(float(sc.get("end", st)), 3)
        vs_sh = vs_map.get(sid) or {}

        visual_vision = str(sc.get("visual_vision") or vs_sh.get("visual_vision") or "").strip()
        cam_light = str(sc.get("camera_and_lighting") or vs_sh.get("camera_and_lighting") or "").strip()
        said = str(sc.get("said") or vs_sh.get("said") or "").strip()
        is_no_edit = bool(sc.get("no_edit"))
        is_sfx_silence = bool(sc.get("sfx_silence"))
        person_mode = _person_mode_at(storyboard, st + 0.05)

        is_return_presenter = any(abs(rt - st) <= 0.15 for rt in return_times)
        has_rapid_cut = any(st - 0.05 <= rc <= ed + 0.05 for rc in rapid_cuts)

        restraint_flags: list[str] = []
        if is_sfx_silence:
            restraint_flags.append("scene.sfx_silence=true（本幕静音留白）")
        if is_no_edit:
            restraint_flags.append("no_edit 留白句（克制不加装饰音）")
        if is_return_presenter:
            restraint_flags.append("切回真人主讲（默认留白，不加转场音）")
        if has_rapid_cut:
            restraint_flags.append("存在 <1s 连续快切（禁用 Whoosh，最多 micro_tick）")

        if is_sfx_silence or is_no_edit or is_return_presenter:
            silence_scenes.append(sid)

        mc_id = str(sc.get("media_clip_id") or "")
        mc_info = media_map.get(mc_id) or {}
        media_summary = ""
        if mc_info:
            media_summary = f"{mc_info.get('type', 'media')}:{Path(str(mc_info.get('src', ''))).name} ({mc_info.get('layout', 'auto')})"

        action_anchors: list[dict[str, Any]] = []
        for cue in sc.get("speech_cues") or []:
            if not isinstance(cue, dict) or cue.get("t") is None:
                continue
            act_text = str(cue.get("action") or cue.get("at_word") or "").strip()
            cue_t = round(float(cue["t"]), 3)
            routed = resolve_motion_cue_query(act_text or visual_vision or "ui subtle pop", config=cfg)
            matched_slot = routed.get("matched_slot")
            slot_ready_local = bool(matched_slot and (matched_slot in real_global_slots or matched_slot in proj_local_slots))
            action_anchors.append({
                "id": str(cue.get("id") or ""),
                "at_word": str(cue.get("at_word") or ""),
                "t": cue_t,
                "action": act_text,
                "suggested_slot": matched_slot,
                "slot_ready_local": slot_ready_local,
                "sound_skill_query": routed.get("query", ""),
                "suggested_max_dur": routed.get("max_dur", 0.8),
            })

        matched_cues_here = [
            {
                "t": round(float(c.get("t", 0.0)), 3),
                "name": str(c.get("name") or c.get("sfx") or c.get("recipe") or ""),
                "sfx_query": str(c.get("sfx_query") or c.get("query") or ""),
                "path": str(c.get("path") or c.get("file") or ""),
                "gain": c.get("gain"),
            }
            for c in existing_cues
            if st - 0.12 <= float(c.get("t", -999.0)) < ed + 0.05
        ]

        scenes_brief.append({
            "id": sid,
            "start": st,
            "end": ed,
            "duration": round(max(0.0, ed - st), 3),
            "said": said,
            "person_mode": person_mode,
            "media": media_summary,
            "enter_transition": str(sc.get("enter_transition") or "cut"),
            "visual_vision": visual_vision,
            "camera_and_lighting": cam_light,
            "lexicon_refs": sc.get("lexicon_refs") or [],
            "restraint_flags": restraint_flags,
            "action_anchors": action_anchors,
            "current_sfx_cues": matched_cues_here,
        })

    master_profile = str(
        audio_cfg.get("master_profile")
        or ((meta.get("audio") or {}).get("master_profile") if isinstance(meta, dict) else "")
        or "viral_explainer"
    ).lower().strip()
    bgm_style = str(audio_cfg.get("bgm_style") or "clean_minimal").strip()
    contact_sheet = proj / "output" / ("preview_sheet.jpg" if is_vibe else "contact_sheet.jpg")

    brief: dict[str, Any] = {
        "version": 1,
        "project": proj.name,
        "engine": "vibe" if is_vibe else "koubo",
        "duration": round(duration, 3),
        "contact_sheet_ready": contact_sheet.is_file(),
        "contact_sheet_path": str(contact_sheet) if contact_sheet.is_file() else "",
        "audio_skeleton": {
            "bgm_style": bgm_style,
            "bgm_enabled": bool(audio_cfg.get("bgm_enabled", True)),
            "bgm_segments_count": len(bgm_plan),
            "master_profile": master_profile,
            "sfx_policy": str(audio_cfg.get("sfx_policy") or meta.get("pacing") or "curated"),
            "sound_pass_status": str(((audio_cfg.get("sound_pass") or {}).get("status")) or "pending"),
        },
        "restraint_summary": {
            "return_to_presenter_times": return_times,
            "rapid_media_cut_times": rapid_cuts,
            "silence_scenes": silence_scenes,
            "unresolved_sfx_queries": unresolved,
        },
        "stats": {
            "scenes_count": len(scenes_brief),
            "action_anchors_count": sum(len(s["action_anchors"]) for s in scenes_brief),
            "visual_motion_peaks_count": len(visual_motion_peaks),
            "script_cue_anchors_count": len(script_cue_anchors),
            "existing_sfx_cues_count": len(existing_cues),
            "local_real_slots_count": len(real_global_slots),
            "project_custom_sfx_count": len(proj_local_slots),
        },
        "visual_motion_peaks": visual_motion_peaks,
        "script_cue_anchors": script_cue_anchors,
        "scenes": scenes_brief,
    }

    if write:
        out_dir = proj / "output"
        out_dir.mkdir(parents=True, exist_ok=True)
        brief_json_path = out_dir / "sound_pass_brief.json"
        brief_md_path = out_dir / "sound_pass_brief.md"
        brief_json_path.write_text(json.dumps(brief, ensure_ascii=False, indent=2), encoding="utf-8")
        brief_md_path.write_text(_render_sound_brief_md(brief), encoding="utf-8")
        brief["brief_json_path"] = str(brief_json_path)
        brief["brief_md_path"] = str(brief_md_path)

    return brief


def _render_sound_brief_md(brief: dict[str, Any]) -> str:
    sk = brief["audio_skeleton"]
    st = brief["stats"]
    rs = brief["restraint_summary"]
    lines = [
        f"# 画后 Sound Skill 声音勘测单 · {brief['project']}",
        "",
        f"- 片长：`{brief['duration']:.2f}s` | 接触表：`{'已就绪' if brief['contact_sheet_ready'] else '尚未生成'}`",
        f"- 音乐与响度骨架：`bgm_style={sk['bgm_style']}`（{len(rs['silence_scenes'])} 幕留白 / {sk['bgm_segments_count']} 段 BGM）| `master_profile={sk['master_profile']}`",
        f"- 当前进度：共 {st['scenes_count']} 幕、{st['action_anchors_count']} 个毫秒级动作锚点、已配置 {st['existing_sfx_cues_count']} 条音效、未解析检索词 {len(rs['unresolved_sfx_queries'])} 项",
        f"- 真实画面运动峰：{st.get('visual_motion_peaks_count', 0)} 幕已从 4fps 渲染帧/Gate3 实测提取；脚本语音锚点：{st.get('script_cue_anchors_count', 0)} 处已从 `scenes.js` 静态解析",
        f"- 切回真人主讲留白点：{', '.join(f'{t:.2f}s' for t in rs['return_to_presenter_times']) or '无'}",
        f"- `<1s` 快切禁 Whoosh 点：{', '.join(f'{t:.2f}s' for t in rs['rapid_media_cut_times']) or '无'}",
        "",
        "## 真实画面运动峰（4fps 渲染帧 / Gate 3）",
        "",
    ]
    if brief.get("visual_motion_peaks"):
        for pk in brief["visual_motion_peaks"]:
            lines.append(
                f"- 幕 `{pk['scene_id']}`：主动作爆发峰 `{pk['peak_t']:.3f}s`（diff_score={pk['diff_score']:.4f}），"
                f"稳态落定 `{pk['settle_t']:.3f}s`（来源 {pk.get('source', '-')}）"
            )
    else:
        lines.append("- 暂无 4fps 渲染帧运动审计数据（可先运行 `accept` 生成铁闸 3 报告或 `contact-sheet` 生成 motion_audit.json）")
    lines.extend([
        "",
        "## 脚本语音锚点（scenes.js -> speech_cues / subtitles）",
        "",
    ])
    if brief.get("script_cue_anchors"):
        for anc in brief["script_cue_anchors"]:
            at_txt = f"{anc['at_sec']:.3f}s" if anc.get("at_sec") is not None else "未解析"
            fin_txt = "finishAt=true（落稳于锚点）" if anc.get("finishAt") else "从锚点起跑"
            lines.append(
                f"- 幕 `{anc.get('scene_id') or '-'}` `{anc.get('method')}` 关键词「{anc['word']}」"
                f" → `{at_txt}`，{fin_txt}，起跑时长 dur={anc.get('dur')}"
            )
    else:
        lines.append("- 未在项目 `scenes.js` 中发现 `ctx.cueRaw` / `ctx.cue` / `ctx.cueSpan` / `KC.cueRaw` 调用")
    lines.extend([
        "",
        "## 逐幕画面材质与动作锚点",
        "",
    ])
    for sc in brief["scenes"]:
        flags = "；".join(sc["restraint_flags"]) if sc["restraint_flags"] else "可按动作材质配音"
        lines.append(f"### {sc['id']} [{_fmt_tc(sc['start'])} - {_fmt_tc(sc['end'])}]（人物:{sc['person_mode']} / 入场:{sc['enter_transition']}）")
        if sc["said"]:
            lines.append(f"- 口播：{sc['said']}")
        if sc["visual_vision"]:
            lines.append(f"- 画面与材质：{sc['visual_vision']}")
        if sc["media"]:
            lines.append(f"- 实拍/媒体：{sc['media']}")
        lines.append(f"- 克制提醒：{flags}")
        if sc["action_anchors"]:
            for anc in sc["action_anchors"]:
                ready_tag = "本地实录就绪" if anc["slot_ready_local"] else "建议联网 Sound Skill 搜选"
                lines.append(
                    f"  - 动作 `{anc['t']:.3f}s`「{anc['at_word']}」：{anc['action']} "
                    f"→ 槽位 `{anc['suggested_slot'] or '-'}`（{ready_tag}）| 检索词 `{anc['sound_skill_query']}`"
                )
        if sc["current_sfx_cues"]:
            cues_str = ", ".join(
                f"{c['t']:.2f}s:{c['name'] or c['sfx_query'] or Path(c['path']).name}"
                for c in sc["current_sfx_cues"]
            )
            lines.append(f"- 当前已配音效：{cues_str}")
        lines.append("")
    return "\n".join(lines)


def format_sound_summary_zh(report: dict[str, Any]) -> str:
    """将画后声音精修报告格式化为 3–5 行通俗中文摘要，便于随预览图一并呈报用户验收。"""
    bgm_style = str(report.get("bgm_style") or "clean_minimal")
    bgm_label = _BGM_STYLE_LABELS_ZH.get(bgm_style, bgm_style)
    prof = str(report.get("master_profile") or "viral_explainer")
    prof_label = _PROFILE_LABELS_ZH.get(prof, prof)

    lines: list[str] = []
    if report.get("bgm_enabled", True):
        seg_n = int(report.get("bgm_segments_count") or 1)
        lines.append(f"- 背景音乐：采用「{bgm_label}」真实编曲（共 {seg_n} 段），人声开口自动压低、停顿气口自动抬升；整体按{prof_label}校准。")
    else:
        lines.append(f"- 背景音乐：本片按无背景音乐纯人声处理；整体按{prof_label}校准。")

    sfx_total = int(report.get("sfx_events_count") or 0)
    ext_items = report.get("resolved_external_items") or []
    if ext_items:
        titles = [str(it.get("raw_cue") or it.get("title") or "") for it in ext_items[:4] if it.get("raw_cue") or it.get("title")]
        lines.append(
            f"- 实录音效：全片共精准对齐 {sfx_total} 处微音效（均按声学峰值提前拉动画面），"
            f"其中通过实录音效库专门匹配了 {len(ext_items)} 处特色动作（{'、'.join(titles)}）。"
        )
    else:
        lines.append(
            f"- 实录音效：全片共精准对齐 {sfx_total} 处高频实录微音效（均按声学峰值提前拉动画面），无多余杂音。"
        )

    silence_scenes = report.get("silence_scenes") or []
    return_cnt = int(report.get("return_to_presenter_count") or 0)
    restraint_parts: list[str] = []
    if silence_scenes:
        restraint_parts.append(f"在 {len(silence_scenes)} 处重点表达/金句段落做了纯人声留白")
    if return_cnt > 0:
        restraint_parts.append(f"{return_cnt} 处切回真人主讲均保持干净无转场音")
    if restraint_parts:
        lines.append(f"- 克制与留白：{'，'.join(restraint_parts)}，避免抢戏和吵闹。")
    else:
        lines.append("- 克制与留白：已按说话期退让、快切禁呼呼声与低并发护栏收敛，保证人声清晰居中。")

    qa_fail = int(report.get("qa_fail") or 0)
    qa_warn = int(report.get("qa_warn") or 0)
    eb = report.get("ebur128") or {}
    lufs_str = f"，实测响度 {eb['integrated_lufs']:.1f} LUFS" if eb.get("integrated_lufs") is not None else ""
    if qa_fail == 0 and qa_warn == 0:
        lines.append(f"- 声学体检：全部 9 项声音质检通过{lufs_str}，无拖拍、无刺耳爆音。")
    elif qa_fail == 0:
        lines.append(f"- 声学体检：无硬错误{lufs_str}，有 {qa_warn} 条温和优化提示已记录。")
    else:
        lines.append(f"- 声学体检：发现 {qa_fail} 项必须先修复的问题（另有 {qa_warn} 条提示）{lufs_str}，需修完再渲染。")

    return "\n".join(lines)


def apply_sound_pass(
    project_dir: str | Path,
    *,
    sources: list[str] | str | None = None,
    license_filter: str = "cc0",
    bespoke: bool = False,
    max_clips: int = 6,
    render_preview_mix: bool = True,
    dry_run: bool = False,
    custom_dir: Path = ASSETS_AUDIO_CUSTOM_DIR,
    audio_dir: Path = ASSETS_AUDIO_V3_DIR,
) -> dict[str, Any]:
    """执行完整画后 Sound Skill 声音精修闭环：选材落地 -> 声学体检 -> 快速预混音 -> 9 项 audio_qa -> 写入状态与摘要。"""
    from .audio_qa import run_audio_checks

    proj = Path(project_dir).resolve()
    sb_path = proj / "storyboard.json"
    storyboard, is_vibe = _load_project_storyboard_for_sound(proj)
    duration = _estimate_duration(proj, storyboard)

    # 1. 判断是否需要调用 Sound Skill 联网/多源自动补齐（本地优先，有 sfx_query/缺失槽位或 bespoke=True 才触发检索）
    unresolved_before = find_unresolved_sfx_queries(storyboard, proj)
    cfg = load_sfx_source_config()
    slot_queries = cfg.get("slot_queries") or {}
    real_global_slots = (
        {
            p.stem
            for p in custom_dir.iterdir()
            if p.is_file() and p.suffix.lower() in _AUDIO_EXTS and not p.stem.startswith("bgm_")
        }
        if custom_dir.is_dir()
        else set()
    )
    sfx_dir = proj / "assets" / "sfx"
    proj_local_slots = (
        {p.stem for p in sfx_dir.iterdir() if p.is_file() and p.suffix.lower() in _AUDIO_EXTS}
        if sfx_dir.is_dir()
        else set()
    )

    missing_real_slots = False
    audio_cfg_raw = storyboard.get("audio") or {}
    for cue in audio_cfg_raw.get("sfx_cues") or []:
        if isinstance(cue, dict):
            nm = str(cue.get("name") or cue.get("sfx") or "").strip()
            if nm in slot_queries and nm not in real_global_slots and nm not in proj_local_slots:
                missing_real_slots = True
                break

    autofill_report: dict[str, Any] | None = None
    if (not is_vibe) and (unresolved_before or missing_real_slots or bespoke):
        autofill_report = autofill_project_sfx(
            proj,
            sources=sources,
            license_filter=license_filter,
            bespoke=bespoke,
            max_clips=max_clips,
            bind=not dry_run,
            dry_run=dry_run,
            custom_dir=custom_dir,
        )
        if not dry_run and autofill_report.get("storyboard_updated"):
            storyboard = json.loads(sb_path.read_text(encoding="utf-8"))

    # 2. 对本项目 assets/sfx/ 下已落地的实录音效执行声学包络体检
    inspected_sfx: list[dict[str, Any]] = []
    if sfx_dir.is_dir():
        for wav in sorted(sfx_dir.iterdir()):
            if wav.is_file() and wav.suffix.lower() in _AUDIO_EXTS:
                try:
                    inspected_sfx.append(inspect_sfx_audio(wav))
                except Exception:
                    pass

    # 3. 快速生成全片预混音（仅需数秒，提前解锁真实 EBU R128 实测与局部带声试听）
    preview_mix_path: Path | None = None
    ebur128_metrics: dict[str, Any] = {}
    out_mix = proj / "output" / "mixed_audio_preview.wav"
    if not is_vibe:
        voice_src = _resolve_voice_source(proj)
        if render_preview_mix and not dry_run and voice_src is not None:
            out_mix.parent.mkdir(parents=True, exist_ok=True)
            mix_res = render_mixed_audio(
                voice_src,
                storyboard,
                out_mix,
                duration=duration,
                export_stems=False,
                project_dir=proj,
            )
            if out_mix.is_file():
                preview_mix_path = out_mix
                ebur128_metrics = mix_res.get("ebur128") or measure_ebur128(out_mix)

    # 4. 构建 SFX 事件与留白统计
    audio_cfg = dict(storyboard.get("audio") or {})
    meta = storyboard.get("meta") or {}
    pause_windows = resolve_pause_windows(proj)
    sfx_events = build_sfx_events(
        storyboard,
        duration,
        audio_dir=audio_dir,
        project_dir=proj,
        custom_dir=custom_dir,
        pause_windows=pause_windows,
    )
    bgm_plan = resolve_bgm_plan(
        storyboard,
        duration,
        audio_dir=audio_dir,
        custom_dir=custom_dir,
        pause_windows=pause_windows,
        warn_on_fallback=False,
    )
    return_times = detect_return_to_presenter_times(storyboard)
    silence_scenes = [
        str(sc.get("id") or f"s{i + 1:02d}")
        for i, sc in enumerate(storyboard.get("scenes") or [])
        if isinstance(sc, dict) and (sc.get("sfx_silence") or sc.get("no_edit"))
    ]

    master_profile = str(
        audio_cfg.get("master_profile")
        or ((meta.get("audio") or {}).get("master_profile") if isinstance(meta, dict) else "")
        or "viral_explainer"
    ).lower().strip()
    bgm_style = str(audio_cfg.get("bgm_style") or "clean_minimal").strip()
    resolved_items = (autofill_report or {}).get("items") or []

    # 先写入拟定 sound_pass 标记，以便 audio_qa 在本次评估中识别为已执行画后精修
    now_iso = datetime.now(timezone.utc).isoformat(timespec="seconds")
    from .qa import compute_audio_hash, compute_visual_hash

    visual_hash = compute_visual_hash(proj, storyboard)
    audio_hash = compute_audio_hash(storyboard)
    provisional_state: dict[str, Any] = {
        "status": "passed",
        "completed_at": now_iso,
        "mode": "bespoke" if bespoke else "local_first",
        "bgm_style": bgm_style,
        "master_profile": master_profile,
        "sfx_events_count": len(sfx_events),
        "resolved_external_count": len(resolved_items),
        "silence_scenes": silence_scenes,
        "preview_mix_path": "output/mixed_audio_preview.wav" if preview_mix_path else "",
        "audio_hash": audio_hash,
        "visual_hash": visual_hash,
    }
    sb_for_qa = {**storyboard, "audio": {**audio_cfg, "sound_pass": provisional_state}}

    # 5. 运行全套 9 项音频质检
    checks = run_audio_checks(
        proj,
        sb_for_qa,
        final_path=preview_mix_path,
        duration=duration,
        custom_dir=custom_dir,
        audio_dir=audio_dir,
    )
    qa_fail = sum(1 for c in checks if c.get("severity") == "fail")
    qa_warn = sum(1 for c in checks if c.get("severity") == "warn")
    qa_pass = sum(1 for c in checks if c.get("severity") == "pass")
    final_status = "passed" if qa_fail == 0 else "needs_fix"

    provisional_state.update({
        "status": final_status,
        "qa_pass": qa_pass,
        "qa_warn": qa_warn,
        "qa_fail": qa_fail,
    })

    if not dry_run:
        if is_vibe:
            vibe_sp = proj / "output" / "vibe_sound_pass.json"
            vibe_sp.parent.mkdir(parents=True, exist_ok=True)
            vibe_sp.write_text(json.dumps(provisional_state, ensure_ascii=False, indent=2), encoding="utf-8")
        else:
            storyboard["audio"] = {**audio_cfg, "sound_pass": provisional_state}
            sb_path.write_text(json.dumps(storyboard, ensure_ascii=False, indent=2), encoding="utf-8")

    report: dict[str, Any] = {
        "project": proj.name,
        "status": final_status,
        "dry_run": dry_run,
        "mode": "bespoke" if bespoke else "local_first",
        "duration": round(duration, 3),
        "bgm_style": bgm_style,
        "bgm_enabled": bool(audio_cfg.get("bgm_enabled", True)) and len(bgm_plan) > 0,
        "bgm_segments_count": len(bgm_plan),
        "master_profile": master_profile,
        "sfx_events_count": len(sfx_events),
        "resolved_external_count": len(resolved_items),
        "resolved_external_items": resolved_items,
        "autofill_errors": (autofill_report or {}).get("errors") or [],
        "inspected_sfx_count": len(inspected_sfx),
        "silence_scenes": silence_scenes,
        "return_to_presenter_count": len(return_times),
        "preview_mix_path": str(preview_mix_path) if preview_mix_path else "",
        "ebur128": ebur128_metrics,
        "qa_pass": qa_pass,
        "qa_warn": qa_warn,
        "qa_fail": qa_fail,
        "checks": checks,
        "sound_pass": provisional_state,
    }
    report["summary_zh"] = format_sound_summary_zh(report)

    if not dry_run:
        out_dir = proj / "output"
        out_dir.mkdir(parents=True, exist_ok=True)
        summary_md = out_dir / "sound_pass_summary.md"
        summary_md.write_text(
            f"# 画后声音精修摘要 · {proj.name}\n\n{report['summary_zh']}\n",
            encoding="utf-8",
        )
        report["summary_md_path"] = str(summary_md)

    return report


def render_sound_preview(
    project_dir: str | Path,
    *,
    at: float | None = None,
    duration: float = 4.0,
    audio_only: bool = False,
    fps: int = 12,
    force_remix: bool = False,
) -> dict[str, Any]:
    """无需整片渲染，快速导出带完整最终混音的局部声画抽听小样或全片预混音轨。"""
    proj = Path(project_dir).resolve()
    sb_path = proj / "storyboard.json"
    if not sb_path.is_file():
        raise FileNotFoundError(f"未找到分镜文件: {sb_path}")

    storyboard = json.loads(sb_path.read_text(encoding="utf-8"))
    total_dur = _estimate_duration(proj, storyboard)
    voice_src = _resolve_voice_source(proj)
    if voice_src is None:
        raise FileNotFoundError(f"项目 {proj.name} 缺少人声音源（voice_master.wav 或 cut.mp4），无法生成混音试听")

    mix_wav = proj / "output" / "mixed_audio_preview.wav"
    mix_wav.parent.mkdir(parents=True, exist_ok=True)
    need_mix = force_remix or (not mix_wav.is_file()) or (mix_wav.stat().st_mtime < sb_path.stat().st_mtime)
    if need_mix:
        mix_res = render_mixed_audio(
            voice_src,
            storyboard,
            mix_wav,
            duration=total_dur,
            export_stems=False,
            project_dir=proj,
        )
        eb = mix_res.get("ebur128") or measure_ebur128(mix_wav)
    else:
        eb = measure_ebur128(mix_wav)

    if audio_only or at is None:
        return {
            "project": proj.name,
            "mode": "audio_only",
            "audio_path": str(mix_wav),
            "video_path": "",
            "duration": round(total_dur, 3),
            "ebur128": eb,
        }

    t_center = float(at)
    if not 0.0 <= t_center < total_dur:
        raise ValueError(f"抽听时间点 {t_center:.2f}s 超出片长 {total_dur:.2f}s")

    clip_dur = max(1.5, min(8.0, float(duration)))
    start = max(0.0, t_center - 0.8)
    actual_len = min(clip_dur, total_dur - start)
    eff_fps = max(8, min(30, int(fps)))
    count = max(2, int(round(actual_len * eff_fps)))

    from .compose import export_stills

    folder = proj / "output" / "preview_check"
    folder.mkdir(parents=True, exist_ok=True)
    times = [start + i / eff_fps for i in range(count)]
    stills = export_stills(proj, times, stills_dir_override=folder / "sound_frames")
    if len(stills) != count:
        raise RuntimeError("声画抽听抽帧不完整")

    ffmpeg, _ = resolve_ffmpeg_binaries()
    out_mp4 = folder / f"sound_preview_{t_center:.2f}s.mp4"
    cmd = [
        ffmpeg,
        "-y",
        "-v",
        "error",
        "-f",
        "image2pipe",
        "-framerate",
        str(eff_fps),
        "-i",
        "-",
        "-ss",
        f"{start:.3f}",
        "-i",
        str(mix_wav),
        "-map",
        "0:v",
        "-map",
        "1:a",
        "-t",
        f"{count / eff_fps:.3f}",
        "-vf",
        "scale=960:-2",
        "-pix_fmt",
        "yuv420p",
        "-c:v",
        "libx264",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        str(out_mp4),
    ]
    subprocess.run(cmd, input=b"".join(p.read_bytes() for p in stills), check=True)
    return {
        "project": proj.name,
        "mode": "video_with_final_mix",
        "at": round(t_center, 3),
        "start": round(start, 3),
        "clip_duration": round(count / eff_fps, 3),
        "audio_path": str(mix_wav),
        "video_path": str(out_mp4),
        "ebur128": eb,
    }


# 兼容旧调用名：局部带声抽听与全片预混音统一走 render_sound_preview。
preview_sound_excerpt = render_sound_preview
