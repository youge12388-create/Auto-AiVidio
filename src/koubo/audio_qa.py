"""音频节奏、EBU R128 响度、真实 BGM、峰值对齐与克制密度自动化质检模块（audio_qa）。

返回的每条检查项与 `koubo.qa._check_item` 完全同构：
`{"id": check_id, "category": category, "severity": severity, "detail": detail, "fix_hint": fix_hint}`
可直接被 `qa.run_qa_audit` 导入并合并。
"""

from __future__ import annotations

import statistics
from pathlib import Path
from typing import Any

from .audio import (
    MASTER_PROFILES,
    _LONG_TAIL_SFX,
    build_sfx_events,
    measure_ebur128,
    resolve_bgm_plan,
    resolve_pause_windows,
)
from .config import ASSETS_AUDIO_CUSTOM_DIR, ASSETS_AUDIO_V3_DIR
from .sound_pass import (
    _DECORATIVE_TRANSITION_SFX,
    detect_return_to_presenter_times,
    find_unresolved_sfx_queries,
)


def _check_item(
    check_id: str,
    category: str,
    severity: str,
    detail: str,
    fix_hint: str = "",
) -> dict[str, Any]:
    return {
        "id": check_id,
        "category": category,
        "severity": severity,  # pass | warn | fail
        "detail": detail,
        "fix_hint": fix_hint,
    }


def _infer_duration(storyboard: dict[str, Any], duration: float | None = None) -> float:
    if duration is not None and duration > 0:
        return float(duration)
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
    return max(10.0, max_t)


def run_audio_checks(
    project_dir: str | Path,
    storyboard: dict[str, Any],
    final_path: str | Path | None = None,
    *,
    duration: float | None = None,
    custom_dir: Path = ASSETS_AUDIO_CUSTOM_DIR,
    audio_dir: Path = ASSETS_AUDIO_V3_DIR,
) -> list[dict[str, Any]]:
    """执行 9 项音频节奏、响度与画后 Sound Skill 精修门禁检查：
    1. `bgm_real_asset` — 拦截静默回退至 v3 合成 BGM 循环
    2. `ebur128_loudness` — 校验集成响度 LUFS / LRA / True Peak 是否符合所选 master_profile（优先实测 final.mp4 / mixed_audio_preview.wav）
    3. `sfx_legacy_volume_key` — 拦截 sfx_cues 误用旧版 `volume` 替代 `gain`
    4. `sfx_peak_alignment` — 校验 peak_time_sec > 60ms 的音效是否启用峰值预滚与视觉提前量
    5. `sfx_density_budget` — 按题材原型检验独立 SFX 簇密度与短切禁 Whoosh 红线
    6. `sfx_concurrency` — 校验 100ms 窗口并发 <= 2（复合层除外）与长尾不叠糊
    7. `sfx_unresolved_queries` — 拦截尚未通过 Sound Skill 检索落地的 sfx_query / search: 占位
    8. `sfx_return_to_presenter_restraint` — 校验切回真人主讲人默认不加装饰性转场音效
    9. `post_visual_sound_pass` — 校验画面定型后是否已完成画后 Sound Skill 声音精修闭环
    """
    proj = Path(project_dir)
    dur = _infer_duration(storyboard, duration)
    audio_cfg = storyboard.get("audio") or {}
    meta = storyboard.get("meta") or {}
    meta_audio = (meta.get("audio") or {}) if isinstance(meta, dict) else {}
    master_profile = str(
        audio_cfg.get("master_profile") or meta_audio.get("master_profile") or "viral_explainer"
    ).lower().strip()
    prof_spec = MASTER_PROFILES.get(master_profile, MASTER_PROFILES["viral_explainer"])

    checks: list[dict[str, Any]] = []
    pause_windows = resolve_pause_windows(proj)

    # 1. bgm_real_asset：是否误回退至 v3 闷糊合成器循环
    bgm_plan = resolve_bgm_plan(
        storyboard,
        dur,
        audio_dir=audio_dir,
        custom_dir=custom_dir,
        pause_windows=pause_windows,
        warn_on_fallback=False,
    )
    if not bgm_plan:
        checks.append(_check_item("bgm_real_asset", "audio", "pass", "BGM 未启用或无外部回退风险"))
    else:
        synth_hits = [
            f"{seg.get('style')}({Path(str(seg.get('path', ''))).name})"
            for seg in bgm_plan
            if seg.get("is_synth_fallback") or Path(str(seg.get("path", ""))).parent.name == "v3"
        ]
        if synth_hits:
            checks.append(
                _check_item(
                    "bgm_real_asset",
                    "audio",
                    "warn",
                    f"检测到 BGM 回退至 v3 合成循环: {', '.join(synth_hits)}",
                    "运行 `python scripts/fetch_bgm.py` 将真实多段编曲 BGM 落盘至 assets/audio/custom/",
                )
            )
        else:
            real_names = [Path(str(seg.get("path", ""))).name for seg in bgm_plan]
            checks.append(
                _check_item(
                    "bgm_real_asset",
                    "audio",
                    "pass",
                    f"全部 {len(bgm_plan)} 段 BGM 均命中真实曲目资产: {', '.join(real_names)}",
                )
            )

    # 2. ebur128_loudness：集成响度 / LRA / True Peak 门禁
    target_lufs = float(prof_spec["target_lufs"])
    tol_lu = float(prof_spec["tolerance_lu"])
    max_tp = float(prof_spec["max_tp_dbtp"])
    audio_target: Path | None = None
    if final_path is not None and Path(final_path).is_file():
        audio_target = Path(final_path)
    else:
        cand_final = proj / "output" / "final.mp4"
        cand_preview_mix = proj / "output" / "mixed_audio_preview.wav"
        cand_mix = proj / "output" / "mixed_audio.wav"
        if cand_final.is_file():
            audio_target = cand_final
        elif cand_preview_mix.is_file():
            audio_target = cand_preview_mix
        elif cand_mix.is_file():
            audio_target = cand_mix

    if audio_target is None:
        checks.append(
            _check_item(
                "ebur128_loudness",
                "audio",
                "pass",
                f"计划阶段已配置响度档位 {master_profile}（目标 {target_lufs:.1f} ±{tol_lu:.1f} LUFS, TP <= {max_tp:.1f} dBTP）",
            )
        )
    else:
        eb = measure_ebur128(audio_target)
        i_lufs = eb.get("integrated_lufs")
        lra = eb.get("lra_lu")
        tp = eb.get("true_peak_dbtp")
        if i_lufs is None or i_lufs < -60.0:
            checks.append(
                _check_item(
                    "ebur128_loudness",
                    "audio",
                    "fail",
                    f"无法测得有效响度（I={i_lufs} LUFS, file={audio_target.name}）",
                    "检查音轨是否静音或损坏",
                )
            )
        else:
            diff_lu = abs(i_lufs - target_lufs)
            tp_over = tp is not None and tp > max_tp + 0.25
            tp_clip = tp is not None and tp > 0.0
            if diff_lu > 2.5 or tp_clip:
                sev = "fail"
            elif diff_lu > tol_lu + 0.2 or tp_over:
                sev = "warn"
            else:
                sev = "pass"
            detail = (
                f"EBU R128 [{master_profile}]: I={i_lufs:.2f} LUFS (目标 {target_lufs:.1f}±{tol_lu:.1f}), "
                f"LRA={lra if lra is not None else '?'} LU, TP={tp if tp is not None else '?'} dBTP (上限 {max_tp:.1f})"
            )
            hint = "" if sev == "pass" else f"启用 audio.master_profile='{master_profile}' 闭环响度校准并检查 True Peak 限幅"
            checks.append(_check_item("ebur128_loudness", "audio", sev, detail, hint))

    # 3. sfx_legacy_volume_key：拦截 sfx_cues 中误用 volume 键替代 gain
    legacy_hits: list[str] = []
    for c_i, cue in enumerate(audio_cfg.get("sfx_cues") or []):
        if not isinstance(cue, dict):
            continue
        if "volume" in cue and "gain" not in cue:
            legacy_hits.append(f"sfx_cues[{c_i}]")
        for l_i, lay in enumerate(cue.get("layers") or []):
            if isinstance(lay, dict) and "volume" in lay and "gain" not in lay:
                legacy_hits.append(f"sfx_cues[{c_i}].layers[{l_i}]")
    if legacy_hits:
        checks.append(
            _check_item(
                "sfx_legacy_volume_key",
                "audio",
                "warn",
                f"发现 {len(legacy_hits)} 处 sfx_cues 使用旧版无效键 'volume': {', '.join(legacy_hits[:6])}",
                "将 sfx_cues 中的 'volume' 统一改为 'gain'（bgm_segments 仍保留 'volume'）",
            )
        )
    else:
        checks.append(_check_item("sfx_legacy_volume_key", "audio", "pass", "sfx_cues 全部规范使用 'gain' 字段，无旧版 'volume' 误用"))

    # 构建完整 SFX 事件清单，用于后续 3 项精准声学检查
    sfx_events = build_sfx_events(
        storyboard,
        dur,
        audio_dir=audio_dir,
        project_dir=proj if proj.exists() else None,
        custom_dir=custom_dir,
        pause_windows=pause_windows,
    )

    # 4. sfx_peak_alignment：峰值预滚与提前量检查
    lagged_events: list[str] = []
    offsets_ms: list[float] = []
    for ev in sfx_events:
        pk = float(ev.get("peak_time_sec", 0.0))
        off_ms = float(ev.get("effective_peak_offset_ms", 0.0))
        offsets_ms.append(off_ms)
        if pk > 0.06 and (ev.get("align") != "peak" or off_ms > 20.0):
            lagged_events.append(f"{ev['name']}@{ev.get('anchor_time', ev['time'])}s(+{off_ms:.0f}ms)")

    if not sfx_events:
        checks.append(_check_item("sfx_peak_alignment", "audio", "pass", "本片无叠加 SFX，无需峰值预滚对齐"))
    else:
        med_off = round(float(statistics.median(offsets_ms)), 1)
        if lagged_events:
            sev = "fail" if med_off > 80.0 else "warn"
            checks.append(
                _check_item(
                    "sfx_peak_alignment",
                    "audio",
                    sev,
                    f"检测到 {len(lagged_events)} 处高滞后 SFX 未启用峰值预滚 (中位偏移 {med_off:+.1f}ms): {', '.join(lagged_events[:4])}",
                    "为 peak_time_sec > 0.04s 的音效开启 align='peak' 与 lead_ms=-15..-35",
                )
            )
        elif med_off > 10.0:
            checks.append(
                _check_item(
                    "sfx_peak_alignment",
                    "audio",
                    "warn",
                    f"SFX 声学峰值中位偏移滞后画面 {med_off:+.1f}ms（推荐 [-47, 0]ms 超前）",
                    "为转场与重音 SFX 设置 lead_ms=-15..-35",
                )
            )
        else:
            checks.append(
                _check_item(
                    "sfx_peak_alignment",
                    "audio",
                    "pass",
                    f"全部 {len(sfx_events)} 处 SFX 峰值对齐达标（中位声画偏移 {med_off:+.1f}ms，零拖拍）",
                )
            )

    # 5. sfx_density_budget：按原型校验独立簇密度 + 快切禁 Whoosh
    cluster_ids: set[str] = set()
    for idx_e, ev in enumerate(sfx_events):
        gid = ev.get("group_id")
        cluster_ids.add(f"grp:{gid}" if gid else f"solo:{idx_e}")
    n_clusters = len(cluster_ids)
    clusters_per_min = n_clusters / max(dur / 60.0, 0.1)

    policy = str(audio_cfg.get("sfx_policy") or meta.get("pacing") or "curated").lower().strip()
    if master_profile == "music_showcase" or policy in ("ultra", "max"):
        max_cpm = 85.0
    elif policy == "rich":
        max_cpm = 48.0
    elif master_profile == "editorial_cinema":
        max_cpm = 16.0 if dur >= 25.0 else 22.0
    else:
        max_cpm = 24.0 if dur >= 25.0 else 30.0

    # 检查是否存在 <1s 连续快切媒体误配 Whoosh
    rapid_whoosh_hits: list[str] = []
    sorted_clips = sorted(
        [c for c in (storyboard.get("media_clips") or []) if isinstance(c, dict) and c.get("layout") != "ambient_bg"],
        key=lambda c: float(c.get("start", 0.0)),
    )
    rapid_starts = [
        float(sorted_clips[i].get("start", 0.0))
        for i in range(1, len(sorted_clips))
        if float(sorted_clips[i].get("start", 0.0)) - float(sorted_clips[i - 1].get("start", 0.0)) < 1.0
    ]
    for rs in rapid_starts:
        for ev in sfx_events:
            if abs(float(ev.get("anchor_time", ev["time"])) - rs) < 0.12 and ev["name"] in ("whoosh_cut", "swoosh_reverse", "whip_pan"):
                rapid_whoosh_hits.append(f"{ev['name']}@{rs:.2f}s")

    if rapid_whoosh_hits:
        checks.append(
            _check_item(
                "sfx_density_budget",
                "audio",
                "warn",
                f"框内 <1s 快速切图误用了吵闹 Whoosh ({', '.join(rapid_whoosh_hits[:4])})；当前密度 {clusters_per_min:.1f} 簇/分",
                "短时高频换图（<1s/张）仅允许 micro_tick 或留白，严禁连发 Whoosh",
            )
        )
    elif clusters_per_min > max_cpm:
        checks.append(
            _check_item(
                "sfx_density_budget",
                "audio",
                "warn",
                f"SFX 独立簇密度偏高 ({clusters_per_min:.1f} 簇/分 > 上限 {max_cpm:.0f}，共 {n_clusters} 簇 / {len(sfx_events)} 声)",
                "精简非关键装饰音，为金句与口语反差段设置 scene.sfx_silence=true",
            )
        )
    else:
        checks.append(
            _check_item(
                "sfx_density_budget",
                "audio",
                "pass",
                f"SFX 簇密度克制合标（{n_clusters} 独立簇 / {len(sfx_events)} 声，{clusters_per_min:.1f} 簇/分 <= {max_cpm:.0f}）",
            )
        )

    # 6. sfx_concurrency：任意 100ms 窗口非复合层并发 <= 2 + 长尾不相互叠糊
    concurrency_violations: list[str] = []
    long_tail_overlaps: list[str] = []
    for i, ev in enumerate(sfx_events):
        t_i = float(ev["time"])
        g_i = ev.get("group_id")
        if not ev.get("compound"):
            # 统计 [t_i, t_i + 0.10) 内独立发声（同一 compound 组计为 1 个发声体）
            bucket_keys: set[str] = set()
            for j, ev2 in enumerate(sfx_events):
                t_j = float(ev2["time"])
                if t_i <= t_j < t_i + 0.10:
                    g_j = ev2.get("group_id")
                    if ev2.get("compound") and g_j:
                        bucket_keys.add(f"cmp:{g_j}")
                    elif ev2.get("burst") and g_j and g_j == g_i:
                        bucket_keys.add(f"bst:{g_j}")
                    else:
                        bucket_keys.add(f"ev:{j}")
            if len(bucket_keys) > 2:
                concurrency_violations.append(f"{t_i:.2f}s({len(bucket_keys)}路)")

        if ev["name"] in _LONG_TAIL_SFX and not ev.get("compound"):
            for j in range(i + 1, len(sfx_events)):
                ev2 = sfx_events[j]
                if ev2["name"] in _LONG_TAIL_SFX and not ev2.get("compound"):
                    if float(ev2["time"]) - t_i < 0.65 and not (g_i and g_i == ev2.get("group_id")):
                        long_tail_overlaps.append(f"{ev['name']}@{t_i:.2f}s+{ev2['name']}@{float(ev2['time']):.2f}s")

    if concurrency_violations or long_tail_overlaps:
        parts = []
        if concurrency_violations:
            parts.append(f"100ms 并发超限(>2): {', '.join(concurrency_violations[:4])}")
        if long_tail_overlaps:
            parts.append(f"长尾重叠(<0.65s): {', '.join(long_tail_overlaps[:4])}")
        checks.append(
            _check_item(
                "sfx_concurrency",
                "audio",
                "warn",
                "; ".join(parts),
                "确保任意 100ms 窗口非复合并发 <= 2，并错开长尾音（riser_hit / warm_swell / magic_shimmer）",
            )
        )
    else:
        checks.append(
            _check_item(
                "sfx_concurrency",
                "audio",
                "pass",
                "SFX 并发与长尾隔离健康（任意 100ms 窗口非复合并发 <= 2，无长尾叠糊）",
            )
        )

    # 7. sfx_unresolved_queries：拦截尚未通过 Sound Skill 下载绑定真实文件的 sfx_query / search: 占位
    unresolved_q = find_unresolved_sfx_queries(storyboard, proj if proj.exists() else None)
    if unresolved_q:
        sample = ", ".join(f"{u['where']}:{u['query']}" for u in unresolved_q[:4])
        checks.append(
            _check_item(
                "sfx_unresolved_queries",
                "audio",
                "fail",
                f"发现 {len(unresolved_q)} 处尚未通过 Sound Skill 检索落地的音效占位: {sample}",
                f"运行 `make_video.py sound polish {proj}` 自动检索、声学体检并绑定真实实录音效",
            )
        )
    else:
        checks.append(
            _check_item(
                "sfx_unresolved_queries",
                "audio",
                "pass",
                "无悬空未解析的音效检索词，所有音效引用均已指向有效资产",
            )
        )

    # 8. sfx_return_to_presenter_restraint：切回真人主讲默认不加装饰性转场音效
    return_times = detect_return_to_presenter_times(storyboard)
    return_violations: list[str] = []
    for rt in return_times:
        for ev in sfx_events:
            if ev["name"] not in _DECORATIVE_TRANSITION_SFX:
                continue
            ev_t = float(ev.get("anchor_time", ev["time"]))
            if abs(ev_t - rt) <= 0.12:
                reason_txt = str(ev.get("reason") or "")
                if "allow_return_sfx" not in reason_txt and "刻意" not in reason_txt:
                    return_violations.append(f"{ev['name']}@{rt:.2f}s")
    if return_violations:
        checks.append(
            _check_item(
                "sfx_return_to_presenter_restraint",
                "audio",
                "warn",
                f"检测到 {len(return_violations)} 处切回真人主讲边界误加装饰转场音: {', '.join(return_violations[:4])}",
                "切回真人主讲默认保持干净无转场音效；请移除该处装饰音或在 reason 中注明刻意保留理由",
            )
        )
    else:
        checks.append(
            _check_item(
                "sfx_return_to_presenter_restraint",
                "audio",
                "pass",
                f"切回真人主讲留白合规（共检测 {len(return_times)} 处回切边界，无多余转场音）",
            )
        )

    # 9. post_visual_sound_pass：画后 Sound Skill 声音精修完成度检查
    sfx_enabled = bool(audio_cfg.get("sfx_enabled", True))
    has_scenes = bool(storyboard.get("scenes"))
    sound_pass_info = audio_cfg.get("sound_pass") if isinstance(audio_cfg.get("sound_pass"), dict) else {}
    sp_status = str(sound_pass_info.get("status") or "").lower().strip()
    if not sfx_enabled or not has_scenes:
        checks.append(
            _check_item(
                "post_visual_sound_pass",
                "audio",
                "pass",
                "本片未启用音效或无分镜场景，无需执行画后 Sound Skill 精修",
            )
        )
    elif sp_status == "passed":
        checks.append(
            _check_item(
                "post_visual_sound_pass",
                "audio",
                "pass",
                f"已完成画后 Sound Skill 声音精修（mode={sound_pass_info.get('mode', 'local_first')}, "
                f"音效={sound_pass_info.get('sfx_events_count', len(sfx_events))} 处）",
            )
        )
    elif sp_status == "needs_fix":
        checks.append(
            _check_item(
                "post_visual_sound_pass",
                "audio",
                "warn",
                f"画后 Sound Skill 声音精修存在待修复项（fail={sound_pass_info.get('qa_fail', '?')}）",
                f"修复音频告警后重跑 `make_video.py sound polish {proj}`",
            )
        )
    else:
        checks.append(
            _check_item(
                "post_visual_sound_pass",
                "audio",
                "warn",
                "尚未执行画后 Sound Skill 声音精修（建议在画面接触表定型后独立精修音效并预混音实测）",
                f"运行 `make_video.py sound brief {proj}` 审图配音后，再运行 `make_video.py sound polish {proj}`",
            )
        )

    return checks
