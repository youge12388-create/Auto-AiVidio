"""语音+文案驱动的声画同步导演画面稿模块（Visual Script）。

把创作流程从“拍脑袋直接写代码/拿旧素材凑画面”升级为真正的导演闭环：
1. `init_visual_script`：先读语音骨架（词级时间戳 + 停顿气口 + 重音峰 + 粗剪接缝）与真实素材色温，
   结合专业黑话词典（264 条动效/运镜/布光 + 48 套影像史风格）自动生成带语音锚点候选的初始画面稿
   `visual_script.json` 与 `visual_script.md`；
2. `validate_visual_script`：检查整片美术世界观与每一幕是否写实（心目中的画面描写、有效专业黑话、
   挂靠词与幕内语音触发词是否真实存在并落在区间内、素材组建计划是否明确）；
3. `compile_visual_script`：把 AI 写完的《声画同步导演画面稿》编译落地——
   - 精确解析换镜挂靠词（停顿前早 ~120ms 吸进气口，句中 0ms 贴词）与幕内 `speech_cues` 触发时刻；
   - 透传专业黑话对应的 `spec_en` 物理参数；
   - 产出 `visual_script.resolved.json`、`visual_script.md`（人眼审阅拍板版）、`asset_build_list.json`
     （按画面稿汇总的定向组建清单：需新拍/拉新/文生图提示词/3D/自由画布）；
   - 无损同步到 `storyboard.json`（并可选生成带 `ctx.cue("词")` 与 `spec_en` 注释的起手 `scenes.js`）。
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .component_hub import recommend_hub_for_shots
from .config import resolve_canvas_size
from .lexicon import resolve_lexicon_refs, suggest_for_speech
from .matcher import analyze_content_slots
from .speech_sync import build_speech_skeleton, locate_phrase_time
from .tts import parse_director_script

_PLACEHOLDER_HINTS = (
    "待 AI",
    "待补充",
    "TODO",
    "TBD",
    "自由设计原创画面",
)


def _fmt_tc(sec: float) -> str:
    s = max(0.0, float(sec))
    m = int(s // 60)
    r = s - m * 60
    return f"{m:02d}:{r:04.1f}"


def _esc_md(text: str) -> str:
    return str(text or "").replace("|", "\\|").replace("\n", " ").strip()


def _is_placeholder_text(text: Any) -> bool:
    s = str(text or "").strip()
    if not s:
        return True
    return any(hint in s for hint in _PLACEHOLDER_HINTS)


def _lines_in_range(lines: list[dict[str, Any]], start: float, end: float) -> list[dict[str, Any]]:
    hits: list[dict[str, Any]] = []
    for ln in lines:
        ls = float(ln.get("start", 0.0))
        le = float(ln.get("end", 0.0))
        mid = (ls + le) * 0.5
        if (start - 0.12 <= mid <= end + 0.12) or (le > start + 0.05 and ls < end - 0.05 and min(le, end) - max(ls, start) >= 0.25):
            hits.append(ln)
    return hits


def _extract_candidate_cue_words(lines_slice: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """从该幕对应语音中挑出最适合绑定幕内动效的词候选（重音词 + 数字/实体关键词）。"""
    cands: list[dict[str, Any]] = []
    seen: set[str] = set()
    for ln in lines_slice:
        for e in (ln.get("emphasis") or []):
            w = str(e.get("word") or "").strip()
            if w and w not in seen:
                seen.add(w)
                cands.append({
                    "at_word": w,
                    "t": e.get("t"),
                    "reason": f"人声重音峰(+{e.get('boost_db', 0)}dB)",
                })
        txt = str(ln.get("text") or "")
        for m in re.finditer(r"\d+(?:\.\d+)?\s*(?:%|倍|万|亿|秒|分钟|小时|x|×)|[A-Za-z][A-Za-z0-9\-]{1,16}", txt):
            tok = m.group(0).strip()
            if tok and tok not in seen:
                seen.add(tok)
                cands.append({
                    "at_word": tok,
                    "t": None,
                    "reason": "数字/专有名词实体",
                })
    # 换镜选实体，镜内动作还要考虑改变状态的词和反转。
    changes = []
    for ln in lines_slice:
        for m in re.finditer(r"反过来|但是|还是|结果|却|其实|拆成|拆开|放进|倒回|勾选|删掉|翻倍|变成|消失|拉开|合上|打开|只剩", str(ln.get("text", ""))):
            if not any(x["at_word"] == m[0] for x in changes):
                changes.append({"at_word": m[0], "reason": "状态改变或转折"})
    if changes:
        cands = changes + [x for x in cands if x["at_word"] not in {v["at_word"] for v in changes}]
    if not cands:
        # 兜底：该幕既无重音峰也无数字/英文实体时，从文案中挑 2-4 字语义关键词作为候选触发词
        norm_text = re.sub(r"[\s，,。.、！!？?：:；;]+", "", "".join(str(ln.get("text") or "") for ln in lines_slice))
        for seg in re.findall(r"[\u4e00-\u9fff]{2,4}|[A-Za-z0-9]{2,8}", norm_text):
            if seg and seg not in seen:
                seen.add(seg)
                cands.append({
                    "at_word": seg,
                    "t": None,
                    "reason": "语义关键词候选",
                })
            if len(cands) >= 2:
                break
    return cands[:4]


def _merge_style(defaults: dict, overrides: dict) -> dict:
    result = dict(defaults)
    for key, value in overrides.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            value = _merge_style(result[key], value)
        result[key] = value
    return result


def _norm_cn_alnum(text: str) -> str:
    return re.sub(r"[^\u4e00-\u9fff0-9a-zA-Z]", "", str(text or "")).lower()


def _load_project_director_notes(proj: Path) -> tuple[str, list[dict[str, Any]]]:
    """若项目存在带括号画面注记的 script.md / director_script.md，返回 (文件名, entries)。"""
    for name in ("script.md", "director_script.md"):
        fp = proj / name
        if not fp.is_file():
            continue
        try:
            parsed = parse_director_script(fp.read_text(encoding="utf-8"))
        except Exception:
            continue
        if parsed.get("has_director_notes") and parsed.get("entries"):
            return name, list(parsed["entries"])
    return "", []


def _match_director_notes_for_slot(
    said: str,
    entries: list[dict[str, Any]],
) -> tuple[str, list[str]]:
    """按字符重叠将括号导演脚本中与当前幕台词匹配的画面/行话注记提取出来。"""
    slot_norm = _norm_cn_alnum(said)
    if not slot_norm or not entries:
        return "", []

    matched_notes: list[str] = []
    matched_lex: list[str] = []
    for ent in entries:
        notes = [str(n).strip() for n in (ent.get("visual_notes") or []) if str(n).strip()]
        if not notes:
            continue
        ent_norm = _norm_cn_alnum(ent.get("spoken") or "")
        if not ent_norm:
            continue
        hit = False
        if ent_norm in slot_norm or slot_norm in ent_norm:
            hit = True
        else:
            # 计算较短串在较长串中的字符命中率（兼容语音识别同音/拆句微小差异）
            shorter, longer = (ent_norm, slot_norm) if len(ent_norm) <= len(slot_norm) else (slot_norm, ent_norm)
            if len(shorter) >= 4:
                # 滑动窗口 2-gram 重叠
                grams = {shorter[i:i + 2] for i in range(len(shorter) - 1)}
                if grams:
                    overlap = sum(1 for g in grams if g in longer) / len(grams)
                    if overlap >= 0.45:
                        hit = True
        if hit:
            for n in notes:
                if n not in matched_notes:
                    matched_notes.append(n)
            for lid in (ent.get("lexicon_ids") or []):
                if lid not in matched_lex:
                    matched_lex.append(lid)
    return "；".join(matched_notes), matched_lex


def init_visual_script(
    project_dir: str | Path,
    *,
    pacing: str = "curated",
    aspect: str = "16:9",
    editing_style: str = "",
    production_mode: str = "hybrid_talking_head",
    overwrite: bool = False,
) -> dict[str, Any]:
    """基于语音骨架与黑话词典，生成初始声画同步导演画面稿 `visual_script.json` 与 `visual_script.md`。"""
    proj = Path(project_dir).resolve()
    vs_path = proj / "visual_script.json"
    if vs_path.is_file() and not overwrite:
        existing = json.loads(vs_path.read_text(encoding="utf-8"))
        return {
            "project": proj.name,
            "visual_script_path": str(vs_path),
            "created": False,
            "shots_count": len(existing.get("shots") or []),
            "visual_script": existing,
        }

    skeleton = build_speech_skeleton(proj, write=True)
    lines = skeleton.get("lines") or []
    subtitles = [{"start": ln["start"], "end": ln["end"], "text": ln["text"]} for ln in lines]
    cw, ch, is_portrait = resolve_canvas_size({"aspect": aspect})

    material_brief_path = proj / "output" / "lookdev" / "material_brief.json"
    material_mood = ""
    if material_brief_path.is_file():
        try:
            mb = json.loads(material_brief_path.read_text(encoding="utf-8"))
            pres = mb.get("presenter_color_profile") or {}
            if pres:
                material_mood = f"出镜色温:{pres.get('warmth', '')}/{pres.get('luminance_mood', '')}"
        except Exception:
            pass

    ep_path = proj / "edit_plan.resolved.json"
    slots: list[dict[str, Any]] = []
    if ep_path.is_file():
        ep = json.loads(ep_path.read_text(encoding="utf-8"))
        if not editing_style and ep.get("style"):
            editing_style = str(ep["style"])
        evs = [e for e in (ep.get("events") or []) if isinstance(e, dict) and str(e.get("layer") or "base") == "base"]
        evs.sort(key=lambda x: float(x.get("t", 0.0)))
        dur_all = float(skeleton.get("duration") or ep.get("duration") or 0.0)
        for i, ev in enumerate(evs):
            st = round(float(ev.get("t", 0.0)), 3)
            ed = round(float(ev["end"]), 3) if ev.get("end") is not None else (
                round(float(evs[i + 1].get("t", st + 3.0)), 3) if i + 1 < len(evs) else round(dur_all, 3)
            )
            slots.append({
                "start": st,
                "end": max(st + 0.5, ed),
                "text": str(ev.get("sentence_text") or "").strip(),
                "anchor_word": str(ev.get("at") or "").strip(),
                "why": str(ev.get("why") or "").strip(),
                "sfx": "",
            })
    elif subtitles:
        raw_slots = analyze_content_slots(subtitles, pacing=pacing, aspect="9:16" if is_portrait else "16:9", project_name=proj.name)
        for sl in raw_slots:
            intent = sl.get("visual_intent") or {}
            slots.append({
                "start": round(float(sl.get("start", 0.0)), 3),
                "end": round(float(sl.get("end", 0.0)), 3),
                "text": str(sl.get("text") or "").strip(),
                "anchor_word": "",
                "why": str(intent.get("brief") or "").strip(),
                "sfx": str(intent.get("sfx") or "").strip(),
            })

    if not slots:
        slots = [{
            "start": 0.0,
            "end": round(float(skeleton.get("duration") or 5.0), 3),
            "text": "",
            "anchor_word": "",
            "why": "开场建立视觉世界观",
            "sfx": "riser_hit",
        }]

    full_text = " ".join(ln["text"] for ln in lines)
    global_hints = suggest_for_speech(full_text, limit=5)
    director_script_source, director_entries = _load_project_director_notes(proj)
    director_notes_matched = 0

    shots: list[dict[str, Any]] = []
    for idx, sl in enumerate(slots, start=1):
        st = float(sl["start"])
        ed = float(sl["end"])
        lns_here = _lines_in_range(lines, st, ed)
        said = sl["text"] or " ".join(x["text"] for x in lns_here)
        has_emp = any(bool(x.get("emphasis")) for x in lns_here)
        has_pause = bool(lns_here and float(lns_here[0].get("pause_before") or 0.0) >= 0.25)
        dir_note, dir_lex = _match_director_notes_for_slot(said, director_entries)
        if dir_note:
            director_notes_matched += 1
        hints = suggest_for_speech(
            f"{said} {dir_note}".strip(),
            has_emphasis=has_emp,
            has_pause_before=has_pause,
            limit=3,
        )
        cue_cands = _extract_candidate_cue_words(lns_here)

        # 默认把每幕重音/实体词作为起手 speech_cues 占位，方便 AI 直接填上精确画面动作
        speech_cues: list[dict[str, Any]] = []
        for cc in cue_cands:
            hit = locate_phrase_time(skeleton, cc["at_word"], window_start=st, window_end=ed, snap_pause=False)
            if not hit:
                continue
            c_idx = len(speech_cues)
            if c_idx >= 2:
                break
            t_hit = hit["t"]
            speech_cues.append({
                "id": f"cue_{c_idx + 1}",
                "at_word": cc["at_word"],
                "t": t_hit,
                "local_t": round(max(0.0, t_hit - st), 3),
                "action": f"待 AI 描写：念到「{cc['at_word']}」瞬间的具体画面动作（{cc['reason']}）",
                "lexicon": hints["motions"][c_idx % len(hints["motions"])]["id"] if hints["motions"] else "#001",
                "sfx": "",  # 留待画面定型后，在画后 Sound Skill 阶段对照预览图与精确动作时间点统一精修
            })

        lex_refs = list(dict.fromkeys([x for x in dir_lex if x.startswith("#")] + [m["id"] for m in hints["motions"][:2]]))
        shot_obj: dict[str, Any] = {
            "id": f"s{idx:02d}",
            "start": round(st, 3),
            "end": round(ed, 3),
            "anchor_word": sl.get("anchor_word", ""),
            "said": said,
            "speech_meta": {
                "line_indices": [x["index"] for x in lns_here],
                "pause_before": round(float(lns_here[0]["pause_before"]), 3) if lns_here else 0.0,
                "pause_after": round(float(lns_here[-1]["pause_after"]), 3) if lns_here else 0.0,
                "emphasis_words": [e["word"] for x in lns_here for e in (x.get("emphasis") or [])],
            },
            "visual_vision": dir_note or "待 AI 结合本幕语音与文案写出心目中的完整画面（Z0底面/Z1信息层/Z2主体/Z3前景与情绪）",
            "lexicon_refs": lex_refs,
            "suggested_lexicon": [f"{m['id']} {m['name_zh']} ({m['name_en']})" for m in hints["motions"]],
            "camera_and_lighting": "待 AI 用专业镜头/布光黑话描写（如推镜/变焦/轮廓光/景深层次）",
            "attention": {"expect": "", "focus": "", "before": "", "after": "", "handoff": "", "cue": ""},
            "speech_cues": speech_cues,
            "asset_needs": [
                {
                    "kind": "free_canvas",
                    "desc": "待 AI 写明本幕是纯自由画布、自有实拍、拉新素材、文生图还是 3D 镜头",
                    "prompt_zh": "",
                    "prompt_en": "",
                }
            ],
            "why": sl.get("why") or "待 AI 写明此刀剪辑与画面语义依据",
        }
        if dir_note:
            shot_obj["director_note"] = dir_note
        shots.append(shot_obj)

    plan = recommend_hub_for_shots(shots)
    for shot, result in zip(shots, plan["shots"]):
        shot.update(component="", hub_candidates=result["hub_candidates"])

    prod_mode = str(production_mode or "hybrid_talking_head").strip().lower() or "hybrid_talking_head"
    is_pure_motion = prod_mode in {"cinema_3d", "pure_motion", "motion_graphics"}
    script_data: dict[str, Any] = {
        "version": 1,
        "project": proj.name,
        "_draft": True,
        "style_contract": {
            "name": "editorial_clean",
            "polarity": "light_gallery_with_dark_hud",
            "bg_light": "#F8F9FB",
            "bg_dark": "#14161B",
            "surface": "#FFFFFF",
            "surface_dark": "rgba(20, 22, 27, 0.80)",
            "ink": "#0F172A",
            "ink_dark": "#F8FAFC",
            "muted": "#64748B",
            "accent": "#7C3AED",
            "accent_soft": "rgba(124, 58, 237, 0.12)",
            "radius": 20,
            "shadow": "0 18px 42px rgba(15, 23, 42, 0.08)",
            "stage_cadence_sec": [4.0, 6.0],
            "subtitle_style": "compact_dark_pill",
            "source_note_position": "bottom_left",
            "optical_grain": 0.025,
            "banned_effects": ["screen_shake", "white_flash", "slam_spam", "neon_rainbow"],
        },
        "reuse_plan": plan["reuse_plan"],
        "meta": {
            "production_mode": prod_mode,
            "no_presenter": is_pure_motion,
            "aspect": "9:16" if is_portrait else "16:9",
            "width": cw,
            "height": ch,
            "duration": skeleton.get("duration", 0.0),
            "editing_style": editing_style or "xiaolin",
            "pacing": pacing,
            "word_timing_source": skeleton.get("word_timing_source", ""),
            "material_context": material_mood,
            "director_script_source": director_script_source,
            "director_notes_matched": director_notes_matched,
        },
        "art_direction": {
            "concept": "待 AI 结合全片语音情绪与素材色温确立独一无二的美术世界观",
            "film_style_refs": [s["id"] for s in global_hints["styles"][:1]],
            "suggested_film_styles": [
                f"{s['id']} {s['name_zh']} ({s['name_en']}) 色卡:{'/'.join(s['palette'])}"
                for s in global_hints["styles"]
            ],
            "palette": {
                "dominant_60": "",
                "structure_30": "",
                "accent_10": "",
            },
            "material_and_lighting": "待 AI 用专业材质与布光黑话定调（如暗房颗粒/蓝晒纸纹/磨砂玻璃/伦勃朗光）",
            "typography": "待 AI 定字阶反差（标题:正文 >= 2.4x，留白 30%-45%）",
            "motion_feel": "待 AI 定物理动效手感（如 3-4 帧干脆盖章弹簧 / 阻尼慢推）",
        },
        "audio_skeleton": {
            "bgm_style": "clean_minimal",
            "master_profile": "editorial_cinema" if editing_style in ("mediastorm", "hetongxue") else "viral_explainer",
            "silence_notes": "待 AI 标注金句与反差留白段；具体逐幕实录音效在画面定型出接触表后由画后 Sound Skill 阶段统一精修",
            "post_visual_sound_pass": True,
        },
        "no_edit": [],
        "shots": shots,
    }

    vs_path.write_text(json.dumps(script_data, ensure_ascii=False, indent=2), encoding="utf-8")
    md_path = proj / "visual_script.md"
    md_path.write_text(render_visual_script_markdown(script_data), encoding="utf-8")
    return {
        "project": proj.name,
        "created": True,
        "visual_script_path": str(vs_path),
        "visual_script_md_path": str(md_path),
        "speech_skeleton_path": skeleton["skeleton_path"],
        "shots_count": len(shots),
        "visual_script": script_data,
    }


def _resolve_shots(script_data: dict, skeleton: dict, duration: float) -> list[dict]:
    # 第一遍：解析每幕换镜挂靠词（带停顿吸附）
    raw_shots = list(script_data.get("shots") or [])
    resolved_shots: list[dict[str, Any]] = []
    for idx, sh in enumerate(raw_shots, start=1):
        sc = dict(sh)
        sid = str(sc.get("id") or f"s{idx:02d}")
        st = float(sc.get("start", 0.0))
        ed = float(sc.get("end", st + 2.5))
        anchor = str(sc.get("anchor_word") or "").strip()
        anchor_hit = None
        if anchor and idx > 1:
            anchor_hit = locate_phrase_time(
                skeleton,
                anchor,
                window_start=st,
                window_end=ed,
                snap_pause=True,
            )
            if anchor_hit is not None:
                st = float(anchor_hit["t"])
        sc["id"] = sid
        sc["start"] = round(st, 3)
        sc["end"] = round(ed, 3)
        sc["_anchor_resolved"] = anchor_hit
        resolved_shots.append(sc)

    # 保证相邻幕时间首尾无缝衔接（除手动留空白外，前一幕 end 对齐后一幕 start）
    for idx in range(len(resolved_shots) - 1):
        nxt_st = resolved_shots[idx + 1]["start"]
        if nxt_st > resolved_shots[idx]["start"] + 0.35:
            resolved_shots[idx]["end"] = round(nxt_st, 3)
    if resolved_shots and duration > resolved_shots[-1]["start"] + 0.35:
        resolved_shots[-1]["end"] = round(max(resolved_shots[-1]["end"], duration), 3)

    return resolved_shots


def _resolve_cue(cue: dict, skeleton: dict, st: float, ed: float, index: int) -> dict:
    word = str(cue.get("at_word") or cue.get("word") or "").strip()
    key = str(cue.get("id") or word or f"cue_{index}").strip()
    hit = locate_phrase_time(skeleton, word, window_start=st, window_end=ed,
                             occurrence=cue.get("occurrence"), offset_ms=float(cue.get("offset_ms") or 0))
    if hit:
        at = hit["t"]
    elif cue.get("t") is not None:
        at = float(cue["t"])
    elif cue.get("local_t") is not None:
        at = st + float(cue["local_t"])
    else:
        at = None
    return {**cue, "id": key, "at_word": word, "matched_speech": bool(hit),
            "t": round(at, 3) if at is not None else None,
            "local_t": round(at - st, 3) if at is not None else None,
            "matches": hit["matches_in_window"] if hit else 0}


def validate_visual_script(
    project_dir: str | Path,
    script_data: dict[str, Any] | None = None,
    skeleton: dict[str, Any] | None = None,
    storyboard: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """校验《声画同步导演画面稿》是否写实、语音锚点是否真实存在、专业黑话是否合法。"""
    proj = Path(project_dir).resolve()
    vs_path = proj / "visual_script.json"
    if script_data is None:
        if not vs_path.is_file():
            return {"ok": False, "errors": [f"未找到画面稿文件: {vs_path}"], "warnings": []}
        script_data = json.loads(vs_path.read_text(encoding="utf-8"))

    if skeleton is None:
        sk_path = proj / "output" / "speech_skeleton.json"
        if sk_path.is_file():
            skeleton = json.loads(sk_path.read_text(encoding="utf-8"))
        else:
            skeleton = build_speech_skeleton(proj, write=False)

    errors: list[str] = []
    warnings: list[str] = []

    if script_data.get("_draft"):
        errors.append("visual_script.json 仍带有 _draft: true 标记（请完成 AI 导演画面描写并删除 _draft）")

    art = script_data.get("art_direction") or {}
    if _is_placeholder_text(art.get("concept")):
        errors.append("art_direction.concept 尚未填写具体美术世界观")
    if _is_placeholder_text(art.get("material_and_lighting")):
        warnings.append("art_direction.material_and_lighting 建议用材质与布光专业黑话写实")

    film_refs = art.get("film_style_refs") or []
    if film_refs:
        fs_res = resolve_lexicon_refs(film_refs)
        if fs_res["unresolved"]:
            errors.append(f"art_direction.film_style_refs 存在无效风格编号: {', '.join(fs_res['unresolved'])}")

    duration = float(skeleton.get("duration") or (script_data.get("meta") or {}).get("duration") or 0)
    shots = _resolve_shots(script_data, skeleton, duration)
    actual = storyboard.get("scenes", []) if storyboard is not None else []
    if storyboard is not None and len(actual) != len(shots):
        errors.append("实际分镜数与画面稿不同，请重新编译")
    seen_ids = set()
    if not shots:
        errors.append("shots 不能为空")

    total_lex_refs = 0
    total_cues = 0
    non_no_edit_count = 0
    filled_attention_count = 0
    schema_has_attention = any("attention" in s for s in shots)
    valid_ui_focus = {"", "none", "cursor_zoom", "card_pullout", "clean_closeup", "spotlight_crop", "chart_tour", "slice_relay"}
    ui_focus_seq: list[tuple[str, str]] = []
    planned_real_video_shots = 0
    for idx, sh in enumerate(shots, start=1):
        sid = str(sh.get("id") or f"s{idx:02d}")
        if sid in seen_ids:
            errors.append(f"{sid}: 幕号重复")
        seen_ids.add(sid)
        vision = str(sh.get("visual_vision") or "").strip()
        if _is_placeholder_text(vision) or len(vision) < 12:
            errors.append(f"{sid}: visual_vision 画面效果描写缺失或过于简略（至少写清主体、构图层次与动势）")

        lex_refs = sh.get("lexicon_refs") or []
        lex_res = resolve_lexicon_refs(lex_refs)
        total_lex_refs += len(lex_res["motions"]) + len(lex_res["styles"])
        if lex_res["unresolved"]:
            errors.append(f"{sid}: lexicon_refs 存在词库中不存在的编号/词条: {', '.join(lex_res['unresolved'])}")
        if not lex_refs:
            warnings.append(f"{sid}: 未引用专业黑话编号（建议从 264 词典选 1-3 个如 #001/#004/#033 明确画面技法）")

        st = float(sh.get("start", 0.0))
        ed = float(sh.get("end", st + 1.0))
        anchor = str(sh.get("anchor_word") or "").strip()
        if idx > 1 and anchor and not sh["_anchor_resolved"]:
            warnings.append(f"{sid}: 换镜挂靠词「{anchor}」未命中，保留手工起点 {st:.2f}s")
        if not 0 <= st < ed or (idx > 1 and st < shots[idx - 2]["end"]):
            errors.append(f"{sid}: 解析后时间区间无效或与前幕重叠")
        cues = sh.get("speech_cues") or []
        expected = []
        ids = set()
        for c_idx, raw in enumerate(cues, start=1):
            label = f"{sid} cue#{c_idx}"
            if not isinstance(raw, dict):
                errors.append(f"{label}: 动作格式无效")
                continue
            total_cues += 1
            try:
                cue = _resolve_cue(raw, skeleton, st, ed, c_idx)
                dur = float(cue.get("duration", 0.38))
            except (TypeError, ValueError):
                errors.append(f"{label}: 时间格式错误")
                continue
            expected.append(cue)
            if _is_placeholder_text(cue.get("action")):
                errors.append(f"{label}: 请写清该词出口时的具体画面变化")
            if not cue["id"] or cue["id"] in ids:
                errors.append(f"{label}: 动作 id 为空或重复，重复词应使用独立 id")
            ids.add(cue["id"])
            if cue["at_word"] and not cue["matched_speech"]:
                errors.append(f"{label}: 触发词「{cue['at_word']}」或指定次数未在本幕命中")
            elif cue["matches"] > 1 and "occurrence" not in cue:
                warnings.append(f"{label}: 重复词默认第一次，建议指定 occurrence")
            elif not cue["at_word"] and cue["t"] is not None:
                warnings.append(f"{label}: 使用手工时刻，未与语音匹配")
            if cue["t"] is None or not st <= cue["t"] < ed or not 0 < dur <= ed - st:
                errors.append(f"{label}: 缺失时间、动作越界或时长无效")
            elif cue["t"] + dur > ed - 0.5:
                warnings.append(f"{label}: 动作后留白不足半秒，请检查是否被切断")
            c_lex = str(cue.get("lexicon") or "").strip()
            if c_lex:
                c_res = resolve_lexicon_refs([c_lex])
                if c_res["unresolved"]:
                    errors.append(f"{sid} cue#{c_idx}: 无效黑话编号 {c_lex}")

        att = sh.get("attention") or {}
        cm_raw = sh.get("camera_motion")
        if cm_raw and cm_raw != "none":
            cm_obj = cm_raw if isinstance(cm_raw, dict) else {"kind": str(cm_raw)}
            cm_kind = str(cm_obj.get("kind") or "").strip().lower()
            if cm_kind in ("dolly_drift", "settle_push") or (
                cm_kind in ("push_in", "pull_out", "macro_focus")
                and not (isinstance(cm_obj.get("focus"), (list, tuple)) or isinstance(cm_obj.get("target"), (list, tuple)) or isinstance(cm_obj.get("stops"), list))
            ):
                errors.append(f"{sid}: 禁止使用无观察目标的伪动态运镜 camera_motion={cm_kind!r}（改用 'none' 或带明确焦点的 directedCamera）")
        is_no_edit = bool(sh.get("no_edit"))
        if not is_no_edit:
            non_no_edit_count += 1
        # 校验单幕横屏界面聚焦招式声明与实拍规划统计
        u_mode = str(sh.get("ui_focus_mode") or "").strip().lower()
        if u_mode not in valid_ui_focus:
            errors.append(f"{sid}: 无效 ui_focus_mode={u_mode!r}（支持 cursor_zoom / card_pullout / clean_closeup / spotlight_crop / chart_tour / slice_relay / none）")
        elif u_mode and u_mode != "none":
            ui_focus_seq.append((sid, u_mode))
        for nd in (sh.get("asset_needs") or []):
            if isinstance(nd, dict):
                ndk = str(nd.get("kind") or "").strip().lower()
                if ndk in ("broll_video", "real_broll", "own_video", "screen_recording", "video_broll", "broll"):
                    planned_real_video_shots += 1
                    break
        if att and not isinstance(att, dict):
            errors.append(f"{sid}: attention 应为对象")
        elif any(att.values()):
            missing = [k for k in ("expect", "focus", "before", "after", "handoff") if _is_placeholder_text(att.get(k))]
            if missing:
                errors.append(f"{sid}: 补全视觉叙事 {', '.join(missing)}")
            elif not is_no_edit and att.get("cue") not in ids:
                errors.append(f"{sid}: attention.cue 必须指向本幕动作 id")
            else:
                filled_attention_count += 1
        elif not is_no_edit:
            if idx == 1:
                errors.append(f"{sid}: 开场第一幕必须填写 attention（expect/focus/before/cue/after/handoff），避免静态 PPT 开屏")
            elif "attention" in sh:
                warnings.append(f"{sid}: 未规划视线与结果，需人工复核")
        if idx <= len(actual):
            sc = actual[idx - 1]
            keys = ("id", "at_word", "t", "local_t", "action", "duration")
            def signature(items):
                return [tuple(c.get(k) for k in keys) for c in items]
            if (any(sc.get(k) != sh.get(k) for k in ("id", "start", "end", "attention"))
                    or signature(sc.get("speech_cues") or []) != signature(expected)):
                errors.append(f"{sid}: 实际分镜的时间、动作或视觉叙事与画面稿不同，请重新编译")

    if schema_has_attention and non_no_edit_count >= 3:
        min_att = max(2, int((non_no_edit_count * 3 + 9) // 10))
        if filled_attention_count < min_att:
            errors.append(
                f"全片视觉注意力规划不足（已填实 {filled_attention_count}/{non_no_edit_count} 幕，至少需 {min_att} 幕覆盖开场、转折与证据高潮）"
            )

    if shots and total_lex_refs == 0:
        errors.append("全片未引用任何专业视觉黑话（请先用 lexicon search/suggest 挑选并填入 lexicon_refs）")

    # 策划阶段即拦截连续重复 cursor_zoom（防矫枉过正）
    consec_ui = [f"{a}→{b}" for (a, ma), (b, mb) in zip(ui_focus_seq, ui_focus_seq[1:]) if ma == "cursor_zoom" and mb == "cursor_zoom"]
    if consec_ui:
        errors.append(f"画面稿中相邻界面幕连续使用 cursor_zoom（{', '.join(consec_ui[:4])}），请穿插 card_pullout / clean_closeup / spotlight_crop 防止变焦疲劳")

    # 策划阶段提前预警实拍空镜规划缺口（未获用户显式豁免时，绝不静默跳过实拍）
    vs_meta = script_data.get("meta") if isinstance(script_data.get("meta"), dict) else {}
    bw = vs_meta.get("broll_waiver") if isinstance(vs_meta.get("broll_waiver"), dict) else {}
    has_waiver = bool(bw.get("approved_by_user") is True and len(str(bw.get("reason") or "").strip()) >= 6)
    if duration >= 25.0 and not has_waiver:
        min_planned_vid = 4 if duration >= 50.0 else 2
        has_media_clips_vids = False
        if isinstance(storyboard, dict):
            v_clips = [c for c in (storyboard.get("media_clips") or []) if isinstance(c, dict) and str(c.get("src") or "").lower().endswith((".mp4", ".mov", ".mkv", ".webm"))]
            if len(v_clips) >= min_planned_vid:
                has_media_clips_vids = True
        if planned_real_video_shots < min_planned_vid and not has_media_clips_vids:
            warnings.append(
                f"当前画面稿仅规划了 {planned_real_video_shots} 幕实拍视频空镜（{duration:.0f}s 建议 >= {min_planned_vid} 幕且空窗 <= 20s）；若缺贴题实拍素材请提前向用户预警，禁止借口纯 3D 跳过或塞入无关老空镜"
            )

    return {
        "ok": len(errors) == 0,
        "shots_count": len(shots),
        "total_lexicon_refs": total_lex_refs,
        "total_speech_cues": total_cues,
        "errors": errors,
        "warnings": warnings,
    }


def render_visual_script_markdown(
    script_data: dict[str, Any],
    resolved_data: dict[str, Any] | None = None,
) -> str:
    """渲染人眼极易审阅拍板的《声画同步导演画面稿》Markdown。"""
    src = resolved_data or script_data
    meta = src.get("meta") or {}
    art = src.get("art_direction") or {}
    pal = art.get("palette") or {}
    pal_txt = " / ".join(f"{k}:{v}" for k, v in pal.items() if v) if isinstance(pal, dict) else str(pal)

    lines = [
        f"# 声画同步导演画面稿 · {src.get('project', '')}",
        "",
        f"> **画幅**：`{meta.get('aspect', '16:9')}` | **总时长**：`{float(meta.get('duration') or 0):.1f}s` | "
        f"**剪辑节奏**：`{meta.get('editing_style') or 'free'}` | **词级对齐**：`{meta.get('word_timing_source') or 'N/A'}`",
        "",
        "## 一、 整片美术世界观",
        f"- **核心视觉概念**：{art.get('concept', '')}",
        f"- **参考影像流派**：{', '.join(art.get('film_style_refs') or []) or '原创自由流派'}",
        f"- **色彩秩序（60-30-10）**：{pal_txt or '待定'}",
        f"- **材质与布光黑话**：{art.get('material_and_lighting', '')}",
        f"- **排版与留白**：{art.get('typography', '')}",
        f"- **动效物理手感**：{art.get('motion_feel', '')}",
        "",
        "## 二、 逐幕声画同步分镜（语音驱动画面）",
        "",
        "| 幕号 | 时间段 | 语音原话与挂靠词 | AI 导演心目中的画面描写 | 专业黑话与物理技法 | 幕内声画触发点（卡词） | 组建需求 |",
        "| :---: | :---: | :--- | :--- | :--- | :--- | :--- |",
    ]

    for sh in (src.get("shots") or []):
        st = float(sh.get("start", 0.0))
        ed = float(sh.get("end", st))
        tc = f"`{_fmt_tc(st)}–{_fmt_tc(ed)}`<br>({max(0.0, ed - st):.1f}s)"
        said = _esc_md(sh.get("said") or "")
        anchor = str(sh.get("anchor_word") or "").strip()
        if anchor:
            said = f"**[挂词: {_esc_md(anchor)}]**<br>{said}"

        vision = _esc_md(sh.get("visual_vision") or "")
        dir_note = _esc_md(sh.get("director_note") or "")
        if dir_note and dir_note != vision:
            vision = f"**[括号确认脚本]** {dir_note}<br>{vision}"
        elif dir_note:
            vision = f"**[括号确认脚本]** {vision}"
        att = sh.get("attention") or {}
        if isinstance(att, dict) and any(att.values()):
            vision += "<br>" + " → ".join(_esc_md(att.get(k, "")) for k in ("expect", "focus", "before", "cue", "after", "handoff"))
        cam = _esc_md(sh.get("camera_and_lighting") or "")
        if cam:
            vision = f"{vision}<br>_运镜/布光：{cam}_"

        lex_resolved = (sh.get("lexicon_resolved") or {}).get("motions") or []
        if lex_resolved:
            lex_cell = "<br>".join(f"`{m['id']}` {_esc_md(m['name_zh'])} ({_esc_md(m['name_en'])})" for m in lex_resolved)
        else:
            lex_cell = ", ".join(f"`{x}`" for x in (sh.get("lexicon_refs") or [])) or "—"

        cues_parts: list[str] = []
        for c in (sh.get("speech_cues") or []):
            if not isinstance(c, dict):
                continue
            w = _esc_md(c.get("at_word") or c.get("id") or "")
            lt = c.get("local_t")
            lt_txt = f"+{float(lt):.2f}s" if lt is not None else "?"
            act = _esc_md(c.get("action") or "")
            lx = f" `{c['lexicon']}`" if c.get("lexicon") else ""
            cues_parts.append(f"「{w}」({lt_txt}){lx}: {act}")
        cues_cell = "<br>".join(cues_parts) if cues_parts else "平稳铺陈"

        needs_parts: list[str] = []
        for nd in (sh.get("asset_needs") or []):
            if isinstance(nd, dict):
                needs_parts.append(f"`{nd.get('kind', 'free_canvas')}` {_esc_md(nd.get('desc', ''))}")
            elif isinstance(nd, str):
                needs_parts.append(_esc_md(nd))
        needs_cell = "<br>".join(needs_parts) if needs_parts else "自由画布"

        lines.append(f"| `{sh.get('id', '')}` | {tc} | {said} | {vision} | {lex_cell} | {cues_cell} | {needs_cell} |")

    no_edits = src.get("no_edit") or []
    if no_edits:
        lines.extend(["", "## 三、 主动留白不剪句（`no_edit`）"])
        for it in no_edits:
            if isinstance(it, dict):
                lines.append(f"- 「{_esc_md(it.get('at', ''))}」：{_esc_md(it.get('why', '情绪呼吸留白'))}")
            else:
                lines.append(f"- {_esc_md(it)}")

    lines.append("")
    return "\n".join(lines)


def _build_guided_scenes_js(resolved: dict[str, Any]) -> str:
    """根据编译后的《声画同步导演画面稿》，生成带画面描写、黑话物理参数与 ctx.cue(\"词\") 的起手脚本。"""
    art = resolved.get("art_direction") or {}
    lines = [
        "/**",
        f" * 项目自由画布场景脚本 · {resolved.get('project', '')}",
        f" * 美术世界观: {str(art.get('concept') or '').replace('*/', '')}",
        f" * 材质与布光: {str(art.get('material_and_lighting') or '').replace('*/', '')}",
        " * 声画同步 API: ctx.cue(\"动作id\") 自动沿用画面稿时长（勿硬编码覆盖），ctx.beat(sceneId, cueId) 跨幕共享进度，",
        " *              ctx.prop(sceneId, propName) 复用跨幕透明道具，ctx.speech.energy 读取 0..1 人声能量。",
        " * 反 PPT 镜头/字幕 API: ctx.camera(stops) 多关键帧推拉摇移 · ctx.parallax(depth, cam) 层间视差 ·",
        " *                      ctx.reflow(k) 舞台内空间重排 · ctx.stampText(tokens) 盖章砸落大字 · ctx.kineticSubtitle() 声画联动字幕。",
        " */",
        "(function () {",
        '  "use strict";',
        "  const KC = window.KouboCanvas;",
        "  if (!KC) return;",
        "  const M = KC.math;",
        "",
    ]
    for sh in (resolved.get("shots") or []):
        sid = str(sh.get("id") or "s01")
        vision = str(sh.get("visual_vision") or "").replace("*/", "").replace("\n", " ")
        cam = str(sh.get("camera_and_lighting") or "").replace("*/", "").replace("\n", " ")
        att = sh.get("attention") if isinstance(sh.get("attention"), dict) else {}
        lex_motions = (sh.get("lexicon_resolved") or {}).get("motions") or []
        cues = sh.get("speech_cues") or []
        lines.append(f"  // ── {sid} [{sh['start']:.2f}s - {sh['end']:.2f}s] ──")
        lines.append(f"  // 语音: {str(sh.get('said') or '').replace('*/', '')[:64]}")
        lines.append(f"  // 画面构思: {vision[:96]}")
        if any(att.values()):
            lines.append(
                f"  // 注意力闭环: 预期「{str(att.get('expect') or '')[:28]}」| 焦点「{str(att.get('focus') or '')[:24]}」"
                f"| 前态「{str(att.get('before') or '')[:24]}」-> 动作({att.get('cue') or '-'}) -> 后态「{str(att.get('after') or '')[:24]}」"
                f"| 衔接「{str(att.get('handoff') or '')[:24]}」"
            )
        if cam:
            lines.append(f"  // 运镜/布光: {cam[:88]}")
        for m in lex_motions[:3]:
            spec_preview = " | ".join((m.get("spec_en") or [])[:2])
            lines.append(f"  // 黑话 {m['id']} {m['name_zh']} ({m['name_en']}): {spec_preview[:110]}")
        for c in cues:
            if isinstance(c, dict):
                dur_note = f", dur={float(c['duration']):.2f}s" if c.get("duration") is not None else ""
                lines.append(
                    f"  // 语音锚点 ctx.cue({json.dumps(c.get('id') or c.get('at_word') or '', ensure_ascii=False)}) "
                    f"@ localT={float(c.get('local_t') or 0):.2f}s{dur_note} -> {str(c.get('action') or '')[:56]}"
                )
        primary_cue_key = str(att.get("cue") or "").strip()
        if not primary_cue_key and cues and isinstance(cues[0], dict):
            primary_cue_key = str(cues[0].get("id") or cues[0].get("at_word") or "")
        lines.extend([
            f'  KC.defineScene("{sid}", function (ctx) {{',
            "    // 请按上方【画面构思 / 注意力闭环 / 黑话】自由编写本幕原创画面，勿保留静态居中占位",
            f"    const hit = {('ctx.cue(' + json.dumps(primary_cue_key, ensure_ascii=False) + ', undefined, M.easeOutCubic)') if primary_cue_key else 'M.easeOutCubic(M.clamp(ctx.localT / 0.45, 0, 1))'};",
            "    const cam = KC.evalCamera([",
            "      { t: 0, zoom: 1.0, x: 0, y: 0 },",
            "      { t: Math.max(0.6, ctx.duration * 0.85), zoom: 1.08, x: -24, y: -12 },",
            "    ], ctx.localT);",
            "    return KC.cameraFrame(cam, { className: \"scene-shell\" },",
            "      KC.parallaxLayer(0.35, cam, { className: \"scene-bg\" }),",
            "      KC.parallaxLayer(1.0, cam, { className: \"scene-main\", style: { display: \"flex\", alignItems: \"center\", justifyContent: \"center\" } },",
            "        KC.stampText([ctx.data.title || ctx.scene.said || \"\"], ctx.localT, { startAt: 0, accentScale: 1.15, progressOverride: hit })",
            "      )",
            "    );",
            "  });",
            "",
        ])
    lines.append("})();")
    lines.append("")
    return "\n".join(lines)


def compile_visual_script(
    project_dir: str | Path,
    *,
    write_storyboard: bool = True,
    write_scenes_js: bool = False,
    overwrite_scenes_js: bool = False,
    strict: bool = False,
) -> dict[str, Any]:
    """编译《声画同步导演画面稿》：解析语音词级时间点 + 注入黑话物理参数 + 输出组建清单与分镜。"""
    proj = Path(project_dir).resolve()
    vs_path = proj / "visual_script.json"
    if not vs_path.is_file():
        raise FileNotFoundError(f"未找到导演画面稿: {vs_path}；请先运行 make_video.py script init {proj}")

    script_data = json.loads(vs_path.read_text(encoding="utf-8"))
    skeleton = build_speech_skeleton(proj, write=True)
    validation = validate_visual_script(proj, script_data=script_data, skeleton=skeleton)
    if strict and not validation["ok"]:
        raise ValueError("导演画面稿校验未通过:\n- " + "\n- ".join(validation["errors"]))

    duration = float(skeleton.get("duration") or (script_data.get("meta") or {}).get("duration") or 0.0)
    art = dict(script_data.get("art_direction") or {})
    art_styles = resolve_lexicon_refs(art.get("film_style_refs") or [])
    art["film_styles_resolved"] = art_styles["styles"]

    resolved_shots = _resolve_shots(script_data, skeleton, duration)

    # 第二遍：解析每幕黑话物理规格、幕内 speech_cues 精确秒数、以及定向组建清单
    asset_build_list: list[dict[str, Any]] = []
    derived_sfx_cues: list[dict[str, Any]] = []
    style_prompt_en_suffix = ", ".join(s.get("prompt_en", "") for s in art_styles["styles"][:1] if s.get("prompt_en"))
    style_prompt_zh_suffix = "，".join(s.get("prompt_zh", "") for s in art_styles["styles"][:1] if s.get("prompt_zh"))

    for sh in resolved_shots:
        st = float(sh["start"])
        ed = float(sh["end"])
        lex_refs = list(sh.get("lexicon_refs") or [])
        cues_out: list[dict[str, Any]] = []

        for c_idx, raw_cue in enumerate(sh.get("speech_cues") or [], start=1):
            if not isinstance(raw_cue, dict):
                continue
            cue = _resolve_cue(raw_cue, skeleton, st, ed, c_idx)
            if cue["t"] is None:
                continue  # 非严格模式保留校验错误，绝不编造触发时刻
            c_word, c_id, t_abs = cue["at_word"], cue["id"], cue["t"]
            c_lex = str(cue.get("lexicon") or "").strip()
            if c_lex and c_lex not in lex_refs:
                lex_refs.append(c_lex)
            cues_out.append(cue)

            sfx_name = str(cue.get("sfx") or "").strip()
            if sfx_name:
                derived_sfx_cues.append({
                    "t": t_abs,
                    "visual_cue": f"{sh['id']}/{c_id}",
                    "sfx": sfx_name,
                    "gain": 0.75,
                    "align": "peak",
                    "lead_ms": -16,
                    "reason": f"{sh['id']} 「{c_word or c_id}」: {str(cue.get('action') or '')[:32]}",
                })

        sh["speech_cues"] = cues_out
        sh["lexicon_resolved"] = resolve_lexicon_refs(lex_refs)

        for nd in (sh.get("asset_needs") or []):
            if isinstance(nd, dict):
                nd_entry = {
                    "shot_id": sh["id"],
                    "start": st,
                    "end": ed,
                    "kind": str(nd.get("kind") or "free_canvas"),
                    "desc": str(nd.get("desc") or ""),
                    "prompt_zh": str(nd.get("prompt_zh") or ""),
                    "prompt_en": str(nd.get("prompt_en") or ""),
                }
                if nd_entry["kind"] in ("ai_image", "ai_image_prompt", "key_visual"):
                    if nd_entry["prompt_zh"] and style_prompt_zh_suffix and style_prompt_zh_suffix not in nd_entry["prompt_zh"]:
                        nd_entry["prompt_zh_full"] = f"{nd_entry['prompt_zh']}，{style_prompt_zh_suffix}"
                    if nd_entry["prompt_en"] and style_prompt_en_suffix and style_prompt_en_suffix not in nd_entry["prompt_en"]:
                        nd_entry["prompt_en_full"] = f"{nd_entry['prompt_en']}, {style_prompt_en_suffix}"
                asset_build_list.append(nd_entry)

    resolved: dict[str, Any] = {
        "version": 1,
        "project": proj.name,
        "meta": {
            **(script_data.get("meta") or {}),
            "duration": round(duration, 3),
            "word_timing_source": skeleton.get("word_timing_source", ""),
        },
        "art_direction": art,
        "no_edit": script_data.get("no_edit") or [],
        "shots": resolved_shots,
        "style_contract": script_data.get("style_contract") or {},
        "reuse_plan": script_data.get("reuse_plan") or {},
        "validation": validation,
        "asset_build_list": asset_build_list,
    }

    resolved_path = proj / "visual_script.resolved.json"
    resolved_path.write_text(json.dumps(resolved, ensure_ascii=False, indent=2), encoding="utf-8")

    md_path = proj / "visual_script.md"
    md_path.write_text(render_visual_script_markdown(script_data, resolved), encoding="utf-8")

    build_list_path = proj / "asset_build_list.json"
    build_list_path.write_text(
        json.dumps(
            {
                "project": proj.name,
                "art_direction": art.get("concept", ""),
                "items": asset_build_list,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    sb_path = proj / "storyboard.json"
    if write_storyboard:
        existing_sb: dict[str, Any] = {}
        if sb_path.is_file():
            existing_sb = json.loads(sb_path.read_text(encoding="utf-8"))

        ex_meta = dict(existing_sb.get("meta") or {})
        if resolved["style_contract"]:
            ex_meta["style_contract"] = _merge_style(
                resolved["style_contract"], ex_meta.get("style_contract") or {})
        # 只撤销上次编译自动加入的依赖，保留用户主动预载的插件。
        previous = (ex_meta.get("visual_script") or {}).get("added_components") or []
        preload = ex_meta.get("components") or []
        if isinstance(preload, str):
            preload = [preload]
        preload = [c for c in preload if c not in previous]
        added = []
        vs_meta = resolved["meta"]
        cw, ch, is_portrait = resolve_canvas_size({"aspect": vs_meta.get("aspect", ex_meta.get("aspect", "16:9"))})
        ex_meta.update({
            "mode": "free_canvas",
            "aspect": "9:16" if is_portrait else "16:9",
            "width": cw,
            "height": ch,
            "fps": int(ex_meta.get("fps") or 30),
            "duration": round(duration, 3),
            "topbar_height": int(ex_meta.get("topbar_height", 0)),
            "editing_style": vs_meta.get("editing_style") or ex_meta.get("editing_style") or "",
            "art_direction": art.get("concept") or ex_meta.get("art_direction") or "",
            "visual_script": {
                "file": "visual_script.json",
                "film_style_refs": art.get("film_style_refs") or [],
                "material_and_lighting": art.get("material_and_lighting") or "",
                "motion_feel": art.get("motion_feel") or "",
                "validated": validation["ok"],
            },
            "no_edit": resolved["no_edit"],
        })
        if vs_meta.get("production_mode"):
            pm_val = str(vs_meta["production_mode"]).strip().lower()
            ex_meta["production_mode"] = pm_val
            if pm_val in {"cinema_3d", "pure_motion", "motion_graphics"} and "no_presenter" not in vs_meta and "no_presenter" not in ex_meta:
                ex_meta["no_presenter"] = True
        if "no_presenter" in vs_meta:
            ex_meta["no_presenter"] = bool(vs_meta["no_presenter"])
        if isinstance(art.get("palette"), dict) and any(art["palette"].values()):
            ex_meta["palette"] = art["palette"]

        # 保留已有场景中人工精修好的 data/media_clip_id/layer/enter_transition/camera_motion/html 等字段
        old_scene_map = {
            str(s.get("id") or s.get("renderer") or ""): s
            for s in (existing_sb.get("scenes") or [])
            if isinstance(s, dict)
        }
        merged_scenes: list[dict[str, Any]] = []
        for sh in resolved_shots:
            sid = sh["id"]
            base = dict(old_scene_map.get(sid) or {})
            component = str(sh.get("component") or "").strip()
            if component:
                base.update(renderer=component, component=component)
                if component not in preload and component not in added:
                    added.append(component)
            elif "component" in sh and base.get("component"):
                if base.get("renderer") == base["component"]:
                    base["renderer"] = sid
                base.pop("component")
            if "hub_candidates" in sh:
                base["hub_candidates"] = sh["hub_candidates"]
            if isinstance(sh.get("data"), dict):
                base["data"] = {**sh["data"], **(base.get("data") or {})}
            base.update({
                "id": sid,
                "renderer": base.get("renderer") or sid,
                "start": sh["start"],
                "end": sh["end"],
                "said": sh.get("said", ""),
                "anchor_word": sh.get("anchor_word", ""),
                "why": sh.get("why", ""),
                "visual_vision": sh.get("visual_vision", ""),
                "camera_and_lighting": sh.get("camera_and_lighting", ""),
                "lexicon_refs": sh.get("lexicon_refs") or [],
                "attention": sh.get("attention"),
                "no_edit": bool(sh.get("no_edit")),
                "speech_cues": [
                    {
                        **{k: c[k] for k in ("matched_speech", "occurrence", "duration") if k in c},
                        "id": c["id"],
                        "at_word": c["at_word"],
                        "t": c["t"],
                        "local_t": c["local_t"],
                        "action": c.get("action", ""),
                        "lexicon": c.get("lexicon", ""),
                    }
                    for c in (sh.get("speech_cues") or [])
                ],
                "data": base.get("data") if isinstance(base.get("data"), dict) else {},
            })
            if "no_edit" not in sh and "no_edit" in old_scene_map.get(sid, {}):
                base["no_edit"] = old_scene_map[sid]["no_edit"]
            if sh.get("prop_refs"):
                base["prop_refs"] = list(sh["prop_refs"])
            if sh.get("camera_motion"):
                base["camera_motion"] = sh["camera_motion"]
            if sh.get("ui_focus_mode"):
                base["ui_focus_mode"] = str(sh["ui_focus_mode"]).strip().lower()
            if not validation["ok"]:
                base["_needs_polish"] = True
            else:
                base.pop("_needs_polish", None)
            merged_scenes.append(base)

        if added or previous:
            ex_meta["components"] = preload + added
            ex_meta["visual_script"]["added_components"] = added

        audio_sk = script_data.get("audio_skeleton") or {}
        audio_cfg = dict(existing_sb.get("audio") or {
            "bgm_style": str(audio_sk.get("bgm_style") or "clean_minimal"),
            "master_profile": str(audio_sk.get("master_profile") or "editorial_cinema"),
            "sfx_policy": vs_meta.get("pacing", "curated"),
        })
        if isinstance(audio_sk, dict):
            if audio_sk.get("bgm_style") and not (existing_sb.get("audio") or {}).get("bgm_style"):
                audio_cfg["bgm_style"] = str(audio_sk["bgm_style"])
            if audio_sk.get("master_profile") and not (existing_sb.get("audio") or {}).get("master_profile"):
                audio_cfg["master_profile"] = str(audio_sk["master_profile"])
        existing_cues = list(audio_cfg.get("sfx_cues") or [])
        if derived_sfx_cues:
            # 仅当画面稿显式填写了 speech_cues[].sfx 时同步对应项；画后 Sound Skill 精修阶段留空不覆盖已精修音效
            manual = [c for c in existing_cues if not c.get("visual_cue")]
            audio_cfg["sfx_cues"] = manual + derived_sfx_cues
        elif existing_cues:
            audio_cfg["sfx_cues"] = existing_cues

        cut_exists = (proj / "cut.mp4").is_file()
        default_person = [{"t": 0.0, "mode": "hidden"}] if (ex_meta.get("no_presenter") or not cut_exists) else [{"t": 0.0, "mode": "full"}]
        out_sb = {
            **existing_sb,
            "meta": ex_meta,
            "chapters": existing_sb.get("chapters") or [{"name": "开篇", "start": 0.0}],
            "person": existing_sb.get("person") or default_person,
            "media_clips": existing_sb.get("media_clips") or [],
            "scenes": merged_scenes,
            "audio": audio_cfg,
        }
        sb_path.write_text(json.dumps(out_sb, ensure_ascii=False, indent=2), encoding="utf-8")

    scenes_js_path = proj / "scenes.js"
    if write_scenes_js and (overwrite_scenes_js or not scenes_js_path.is_file()):
        scenes_js_path.write_text(_build_guided_scenes_js(resolved), encoding="utf-8")

    return {
        "project": proj.name,
        "validation": validation,
        "resolved_path": str(resolved_path),
        "visual_script_md_path": str(md_path),
        "asset_build_list_path": str(build_list_path),
        "storyboard_path": str(sb_path) if write_storyboard else "",
        "scenes_js_path": str(scenes_js_path) if (write_scenes_js and scenes_js_path.is_file()) else "",
        "shots_count": len(resolved_shots),
        "asset_needs_count": len(asset_build_list),
        "resolved": resolved,
    }
