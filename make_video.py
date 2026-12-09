"""AI 口播全自动定制剪辑工具命令行入口：prep | tts | brief | roughcut | lookdev | editplan | plan | scaffold | match | stock | sfx | capture | catalog | atlas | style | profile | cloud3d | ledger | stills | sheet | verify | preflight | studio | render | draft。"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

# 确保可以直接导入 src/koubo
ROOT_DIR = Path(__file__).resolve().parent
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from koubo.asr import import_srt_subtitles, transcribe_video  # noqa: E402
from koubo.atlas import generate_visual_atlas  # noqa: E402
from koubo.cloud3d import (  # noqa: E402
    Cloud3DConfig,
    get_cloud3d_status,
    list_cloud3d_presets,
    preview_cloud3d_shot,
    render_cloud3d_shot,
    stop_all_colab_sessions,
)
from koubo.compose import export_stills, render_final_video  # noqa: E402
from koubo.config import resolve_ffmpeg_binaries  # noqa: E402
from koubo.editorial import (  # noqa: E402
    check_edit_plan,
    estimate_words_from_script,
    format_editorial_guide,
    resolve_edit_plan,
)
from koubo.face import detect_video_face  # noqa: E402
from koubo.jianying import export_jianying_draft  # noqa: E402
from koubo.ledger import build_footage_ledger  # noqa: E402
from koubo.lookdev import DEFAULT_LOOKDEV_STYLES, generate_style_previews  # noqa: E402
from koubo.matcher import get_engine_capabilities, match_project_assets  # noqa: E402
from koubo.planner import build_storyboard_plan  # noqa: E402
from koubo.primitives import (  # noqa: E402
    backfill_primitive_usage_ledger,
    format_primitive_recommendations,
    format_script_recommendations,
    record_project_primitives,
)
from koubo.probe import probe_video  # noqa: E402
from koubo.qa import (  # noqa: E402
    generate_assets_sheet,
    generate_contact_sheet,
    generate_theme_check_sheets,
    run_qa_audit,
)
from koubo.receipts import capture_topic_receipt, capture_web_receipt  # noqa: E402
from koubo.roughcut import analyze_roughcut, apply_roughcut, restore_roughcut  # noqa: E402
from koubo.scaffold import generate_storyboard_scaffold  # noqa: E402
from koubo.schema import format_template_schemas  # noqa: E402
from koubo.sfx import (  # noqa: E402
    autofill_project_sfx,
    fetch_sfx_keys,
    get_sfx_sources_status,
    inspect_sfx_audio,
    resolve_motion_cue_query,
    search_sfx,
)
from koubo.silence import cut_silences  # noqa: E402
from koubo.stock import (  # noqa: E402
    backfill_broll_usage_ledger,
    fetch_public_clip_ytdlp,
    fetch_stock_assets,
    record_project_broll_usage,
    seed_local_library_from_workspace,
)
from koubo.studio import run_studio_server  # noqa: E402
from koubo.themes import THEMES, list_all_themes  # noqa: E402
from koubo.tts import ARK_PRESET_VOICES, VOICE_STYLE_PRESETS, generate_project_voiceover  # noqa: E402
from koubo.visual_library import (  # noqa: E402
    compile_film_history_style,
    get_active_creator_profile_id,
    import_external_visual_styles,
    list_creator_profiles,
    list_custom_styles,
    list_film_history_style_ids,
    load_creator_profile,
    remix_themes,
    save_creator_profile,
    save_custom_style,
    save_style_from_reference,
    search_film_history_styles,
    search_motion_prompts,
    set_active_creator_profile,
)


def _extract_mid_frame(video_path: Path, out_jpg: Path, duration: float) -> None:
    ffmpeg_bin, _ = resolve_ffmpeg_binaries()
    mid_t = max(0.0, duration * 0.5)
    cmd = [
        ffmpeg_bin,
        "-y",
        "-v",
        "error",
        "-ss",
        f"{mid_t:.3f}",
        "-i",
        str(video_path),
        "-frames:v",
        "1",
        "-q:v",
        "2",
        str(out_jpg),
    ]
    subprocess.run(cmd, check=True)


def cmd_prep(args: argparse.Namespace) -> None:
    proj = Path(args.project).resolve()
    input_path = proj / "input.mp4"
    if not input_path.is_file():
        raise FileNotFoundError(f"找不到输入视频: {input_path}")

    srt_path: Path | None = None
    if args.srt:
        srt_path = Path(args.srt).resolve()
    elif (not args.no_srt) and (proj / "input.srt").is_file():
        srt_path = (proj / "input.srt").resolve()

    # 使用剪映人工粗剪 + SRT 直通时，默认关闭自动静音切除，确保原片与 SRT 时间轴 100% 锁定对齐
    effective_no_cut = bool(args.no_cut or (srt_path is not None and not args.force_cut))

    print(f"[prep] 1/5 探测原片: {input_path}")
    info = probe_video(input_path)
    (proj / "probe.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"       原片信息: {info['width']}x{info['height']} @ {info['fps']}fps, 时长 {info['duration']:.2f}s")

    cut_path = proj / "cut.mp4"
    mode_desc = "保留人工粗剪时间轴 (SRT直通)" if (srt_path is not None and effective_no_cut) else f"no_cut={effective_no_cut}, noise_db={args.noise_db}"
    print(f"[prep] 2/5 静音与原片准备 ({mode_desc}) -> {cut_path}")
    cut_res = cut_silences(input_path, cut_path, noise_db=args.noise_db, no_cut=effective_no_cut)
    (proj / "cut_report.json").write_text(
        json.dumps(cut_res, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(
        f"       原片处理完成: 原长 {cut_res['original_duration']:.2f}s -> 现长 {cut_res['cut_duration']:.2f}s "
        f"(保留 {len(cut_res['keep_intervals'])} 段)"
    )

    frame_mid = proj / "frame_mid.jpg"

    def _run_visual_prep() -> tuple[dict[str, Any] | None]:
        _extract_mid_frame(cut_path, frame_mid, cut_res["cut_duration"])
        face_res = detect_video_face(cut_path, out_json=proj / "face_detect.json") if not args.no_face_detect else None
        return (face_res,)

    # 字幕转写/导入与抽帧+人脸定位相互独立，并发执行缩短 prep 等待
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as prep_pool:
        vis_fut = prep_pool.submit(_run_visual_prep)
        if srt_path is not None:
            print(f"[prep] 3/5 剪映/人工 SRT 字幕直通导入（跳过 Whisper 转写）: {srt_path}")
            asr_res = import_srt_subtitles(
                srt_path,
                proj,
                duration=float(cut_res["cut_duration"]),
                max_chars=int(args.srt_max_chars or 0),
            )
            print(
                f"       SRT 导入完成: {asr_res['subtitles_count']} 条精准字幕 (已归档 {asr_res['srt_path']})"
            )
        else:
            print(f"[prep] 3/5 本地 ASR 转写 ({args.model}, hotwords={bool(args.hotwords)})...")
            asr_res = transcribe_video(
                cut_path,
                proj,
                model_size=args.model,
                hotwords=args.hotwords,
                denoise_asr=not args.no_denoise_asr,
            )
            print(
                f"       转写完成: {asr_res['segments_count']} 句，切分 {asr_res['subtitles_count']} 条字幕"
            )
        (face_res,) = vis_fut.result()

    print(f"[prep] 4/5 抽取中间帧 -> {frame_mid}")
    if face_res is not None:
        print("[prep] 5/5 多帧自动检测主讲人人脸构图...")
        info["detected_face"] = face_res["face"]
        (proj / "probe.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
        print(
            f"       人脸定位 ({face_res['method']}, {face_res['hit_frames']}/{face_res['sampled_frames']} 帧, "
            f"conf={face_res['confidence']}): meta.face = {json.dumps(face_res['face'])}"
        )
    print("[prep] 全部预处理步骤已完成。")


def cmd_lookdev(args: argparse.Namespace) -> None:
    proj = Path(args.project).resolve()
    raw_styles = getattr(args, "styles", None)
    preset_only = bool(getattr(args, "preset_only", False))
    styles = [s.strip() for s in str(raw_styles).split(",") if s.strip()] if raw_styles else (list(DEFAULT_LOOKDEV_STYLES) if preset_only else None)
    remix_from = [s.strip() for s in args.remix_from.split(",") if s.strip()] if getattr(args, "remix_from", None) else None
    smart_mix = (styles is None) and (not remix_from)
    prof_arg = "none" if getattr(args, "no_profile", False) else getattr(args, "profile", None)
    ref_tag = f", ref={args.ref}" if args.ref else ""
    mode_tag = (
        f"remix={','.join(remix_from)}"
        if remix_from
        else ("smart_mix(主号底风+48影像史+基因混搭)" if smart_mix else f"styles={','.join(styles or [])}")
    )
    print(f"[lookdev] 正在用真实出镜帧与真实口播文案渲染风格预演图 ({mode_tag}{ref_tag})...")
    res = generate_style_previews(
        proj,
        styles=styles,
        aspect=args.aspect,
        ref_path=args.ref,
        brand=args.brand,
        text_override=args.text,
        remix_from=remix_from,
        remix_count=int(getattr(args, "remix_count", 4) or 4),
        profile=prof_arg,
        save_ref_style=getattr(args, "save_style", None),
        save_ref_label=getattr(args, "style_label", None),
        smart_mix=smart_mix,
    )
    print(
        f"[lookdev] 风格定调预演图已生成 ({res['aspect']}, 共 {len(res['options'])} 套方案):\n"
        f"          单屏对比拼图: {res['style_preview_jpg']}\n"
        f"          交互预览网页: {res['style_preview_html']}\n"
        f"          方案清单JSON: {res['manifest_path']}"
    )
    for opt in res["options"]:
        print(f"  - 方案 {opt['code']} [{opt['key']}] {opt['name']} | {opt['tag']}")
    if res.get("saved_ref_style"):
        print(f"  [私人风格库] 对标风格已永久入库: {res['saved_ref_style']}（运行 atlas 可在图鉴看板中浏览）")
    if res.get("ref_analysis"):
        ra = res["ref_analysis"]
        print(
            f"  [对标反推] 基调={ra['dominant_theme']} | 主强调色={ra['extracted_accent_hex']} | "
            f"推荐母版={ra['recommended_base_aesthetic']} | 抽帧条={ra['ref_keyframes']}"
        )


def cmd_plan(args: argparse.Namespace) -> None:
    proj = Path(args.project).resolve()
    res = build_storyboard_plan(
        proj,
        pacing=args.pacing,
        aesthetic=args.aesthetic,
        aspect=args.aspect,
        write=True,
    )
    print(
        f"[plan] 可读分镜确认表已生成 (来源={res['source_mode']}, 共 {res['shots_count']} 镜 / "
        f"{res['distinct_templates']} 种动效, 总时长 {res['total_duration']:.1f}s):\n"
        f"       Markdown 分镜表: {res['plan_md_path']}\n"
        f"       结构化清单 JSON: {res['plan_json_path']}"
    )


def cmd_studio(args: argparse.Namespace) -> None:
    proj = Path(args.project).resolve()
    run_studio_server(proj, host=args.host, port=args.port, open_browser=not args.no_open)


def cmd_roughcut(args: argparse.Namespace) -> None:
    proj = Path(args.project).resolve()
    if args.restore:
        ok = restore_roughcut(proj)
        print("[roughcut] 已从 cut_raw.mp4 恢复粗剪前的原片与转写。" if ok else "[roughcut] 未找到 cut_raw.mp4 备份，无需恢复。")
        return

    if args.apply:
        plan_file = proj / "roughcut_plan.json"
        if not plan_file.is_file():
            analyze_roughcut(
                proj,
                max_pause=args.max_pause,
                remove_fillers=not args.no_fillers,
                remove_retakes=not args.no_retakes,
                write=True,
            )
        res = apply_roughcut(proj)
        if not res["applied"]:
            print(f"[roughcut] 无需重剪 ({res.get('reason')})，原片时长 {res['original_duration']}s。")
            return
        print(
            f"[roughcut] 文本粗剪执行完成! 原长 {res['original_duration']}s -> 现长 {res['new_duration']}s "
            f"(节省 {res['saved_sec']}s, 切除 {res['cuts_applied']} 处, 保留 {res['keep_segments']} 段)\n"
            f"           字幕已同步无损重算 ({res['subtitles_count']} 条)，原片备份: {res['backup_video']}"
        )
        return

    plan = analyze_roughcut(
        proj,
        max_pause=args.max_pause,
        remove_fillers=not args.no_fillers,
        remove_retakes=not args.no_retakes,
        write=True,
    )
    s = plan["summary"]
    print(
        f"[roughcut] 文本粗剪分析完成 ({proj.name}): 检出 {s['total_candidates']} 处候选删减 "
        f"(口癖 {s['fillers_count']} / NG重录 {s['retakes_count']} / 长停顿 {s['long_pauses_count']})\n"
        f"           预计时长: {plan['original_duration']}s -> {plan['estimated_duration']}s (省 {plan['saved_sec']}s)\n"
        f"           方案文件: {plan['plan_path']}（审定后可加 --apply 执行，支持 --restore 一键回滚）"
    )
    for c in plan["cuts"][:15]:
        extra = f" -> 重说: {c['replaced_by']}" if c.get("replaced_by") else ""
        print(f"  - [{c['id']}] {c['start']:.2f}-{c['end']:.2f}s ({c['reason']}) {c['text']}{extra}")


def cmd_stills(args: argparse.Namespace) -> None:
    proj = Path(args.project).resolve()
    times = [float(x.strip()) for x in args.times.split(",") if x.strip()]
    if not times:
        raise ValueError("请通过 --times 提供至少一个时间点，例如 --times 1,5,8")
    print(f"[stills] 导出 {len(times)} 张审片静帧...")
    saved = export_stills(proj, times, use_cache=not args.no_cache)
    for p in saved:
        print(f"  - {p}")


def cmd_render(args: argparse.Namespace) -> None:
    proj = Path(args.project).resolve()
    if not getattr(args, "skip_gate", False):
        contact_sheet = proj / "output" / "contact_sheet.jpg"
        if not contact_sheet.is_file():
            print(
                "[GATE BLOCKED] 尚未生成审片接触表，禁止直接整片渲染！\n"
                f"  1. 请先运行预审生成接触表: python make_video.py preflight {args.project} --strict\n"
                f"  2. 将生成的 {contact_sheet} 与分镜方案发给用户验收确认后，再附加 --approved 渲染\n"
                "     （仅当用户原话明确要求“跳过确认/直接渲染出片”时，方可使用 --skip-gate）。",
                file=sys.stderr,
            )
            sys.exit(2)
        if not getattr(args, "approved", False):
            print(
                "[GATE BLOCKED] 整片渲染前必须经用户验收审片接触表并明确拍板！\n"
                f"  - 请先向用户展示分镜方案与审片接触表: {contact_sheet}\n"
                "  - 结束本轮等待用户回复确认或提出修改意见；\n"
                f"  - 获用户确认后，再运行: python make_video.py render {args.project} --approved ...\n"
                "    （“文案/动效你来安排”属于创意委托而非免确认豁免；仅用户原话明确要求跳过确认时可使用 --skip-gate）。",
                file=sys.stderr,
            )
            sys.exit(2)
    if getattr(args, "autofill_sfx", False):
        af = autofill_project_sfx(proj, license_filter="cc0", bespoke=False, bind=True)
        print(
            f"[sfx/autofill] 渲染前自动配音补齐: 规划 {af['tasks_planned']} 项 -> 完成 {af['resolved_count']} 项"
            + ("（已回写 storyboard.json）" if af.get("storyboard_updated") else "")
        )
    print(f"[render] 开始渲染成片: {proj}")
    res = render_final_video(proj, use_cache=not args.no_cache)
    stems = res.get("stems") or {}
    stems_line = f"         三路独立音轨: {stems['dir']} (voice.wav / bgm.wav / sfx.wav)\n" if stems.get("dir") else ""
    print(
        f"[render] 完成! 输出: {res['output_path']}\n"
        f"         纯净舞台轨: {res['stage_clean_path']}\n"
        f"{stems_line}"
        f"         原生 B-roll 片段: {res.get('broll_clips_count', 0)} 段 | 共写入 {res['frames']} 帧 | 耗时 {res['elapsed_sec']}s\n"
        f"         成片规格: {res['probe']['width']}x{res['probe']['height']} @ {res['probe']['fps']}fps, "
        f"时长 {res['probe']['duration']:.2f}s"
    )
    # 渲染完成后自动把真实成片选用的动效原语与素材回写双跨片防复用账本，防止精修出片后漏记导致下片撞脸
    try:
        sb_fp = proj / "storyboard.json"
        if sb_fp.is_file():
            sb_data = json.loads(sb_fp.read_text(encoding="utf-8"))
            sb_meta = sb_data.get("meta") or {}
            used_tpls = [
                str(s.get("template") or "").strip()
                for s in (sb_data.get("scenes") or [])
                if isinstance(s, dict)
                and str(s.get("template") or "").strip()
                and str(s.get("template") or "").strip() != "framed_media_callout"
            ]
            if used_tpls:
                record_project_primitives(
                    proj.name,
                    used_tpls,
                    aesthetic=str(sb_meta.get("style_id") or sb_meta.get("aesthetic") or ""),
                    editing_style=str(sb_meta.get("editing_style") or ""),
                    aspect=str(sb_meta.get("aspect") or "16:9"),
                )
            used_media_paths: list[Path] = []
            for clip in sb_data.get("media_clips") or []:
                if isinstance(clip, dict) and clip.get("src"):
                    src_p = Path(str(clip["src"]))
                    cand = src_p if src_p.is_absolute() else (proj / src_p)
                    if cand.is_file():
                        used_media_paths.append(cand)
            if used_media_paths:
                record_project_broll_usage(proj.name, used_media_paths)
            print(
                f"[ledger/sync] 跨片防复用双账本已同步更新: 动效 {len(set(used_tpls))} 套 / 素材 {len(used_media_paths)} 段"
            )
    except Exception:
        pass
    if args.with_draft:
        d_res = export_jianying_draft(proj, draft_name=args.draft_name, copy_to_jianying=True)
        print(
            f"[draft] 剪映草稿同步生成: {d_res['jianying_draft_dir']}\n"
            f"        工程备份: {d_res['local_draft_dir']} "
            f"(B-roll {d_res.get('broll_segments', 0)} 段 / 字幕 {d_res['subtitle_segments']} 条 / "
            f"BGM {d_res['bgm_segments']} 段 / 音效 {d_res['sfx_segments']} 处)"
        )
    if args.verify:
        qa_res = run_qa_audit(proj, mode="full", strict=False)
        _print_qa_summary(qa_res)
        cs_res = generate_contact_sheet(proj, from_final=True)
        print(
            f"[sheet] 审片接触表已生成:\n"
            f"        网格大图: {cs_res['contact_sheet_jpg']}\n"
            f"        交互网页: {cs_res['contact_sheet_html']}"
        )


def _print_qa_summary(qa_res: dict, *, verbose: bool = False) -> None:
    print(
        f"[verify] QA 自动验收结果: {qa_res['status'].upper()} | 综合得分 {qa_res['score']}/100 "
        f"(通过 {qa_res['pass_count']} / 提醒 {qa_res['warn_count']} / 阻断 {qa_res['fail_count']})"
    )
    vm = (qa_res.get("metrics") or {}).get("visual_mix")
    if vm:
        print(
            f"  [画面构成] 真人 {vm['person_talking_ratio']:.0%} | 真视频B-roll {vm['real_video_ratio']:.0%} | "
            f"摄影与证据 {vm['photo_or_receipt_ratio']:.0%} | 纯代码 {vm['pure_code_ratio']:.0%} "
            f"(其中网页证据 {vm['receipt_ratio']:.0%})"
        )
    shown = 0
    for c in qa_res["checks"]:
        if (not verbose) and c["severity"] == "pass":
            continue
        mark = "✓" if c["severity"] == "pass" else ("⚠" if c["severity"] == "warn" else "✗")
        print(f"  {mark} [{c['category']}/{c['id']}] {c['detail']}")
        if c.get("fix_hint") and c["severity"] != "pass":
            print(f"      -> 修复建议: {c['fix_hint']}")
        shown += 1
    if (not verbose) and shown == 0:
        print(f"  ✓ 全部 {qa_res['pass_count']} 项检查通过（加 --verbose 可展开逐项明细）")
    print(f"  报告路径: {qa_res['report_path']}")


def cmd_brief(args: argparse.Namespace) -> None:
    """以极简紧凑纯文本输出项目全貌（规格/人脸/素材/压缩字幕），避免反复读取多个大 JSON。"""
    proj = Path(args.project).resolve()
    probe_path = proj / "probe.json"
    face_path = proj / "face_detect.json"
    sub_path = proj / "subtitles.json"
    sb_path = proj / "storyboard.json"
    match_path = proj / "content_match_plan.json"
    cut_path = proj / "cut.mp4"

    info: dict = {}
    if probe_path.is_file():
        info = json.loads(probe_path.read_text(encoding="utf-8"))
    elif cut_path.is_file():
        info = probe_video(cut_path)

    dur = float(info.get("duration") or 0.0)
    if cut_path.is_file():
        try:
            dur = float(probe_video(cut_path).get("duration") or dur)
        except Exception:
            pass
    face = None
    if face_path.is_file():
        face = json.loads(face_path.read_text(encoding="utf-8")).get("face")
    elif info.get("detected_face"):
        face = info["detected_face"]

    print(f"=== 项目速览: {proj.name} ===")
    print(
        f"视频: {info.get('width', '?')}x{info.get('height', '?')} @ {info.get('fps', '?')}fps | "
        f"cut时长: {dur:.2f}s | storyboard: {'已有' if sb_path.is_file() else '未生成'} | "
        f"face: {json.dumps(face, ensure_ascii=False) if face else '未检测'}"
    )

    as_res = generate_assets_sheet(proj)
    if as_res["count"] > 0:
        print(f"\n[候选素材 ({as_res['count']} 份) · 总览审片图: {as_res['assets_sheet_jpg']}]")
        for it in as_res["items"]:
            d_tag = f" {it['duration']:.1f}s" if it["kind"] == "video" else ""
            print(f"  #{it['idx']:02d} [{it['tag']}/{it['kind']}] {it['rel']} ({it['width']}x{it['height']}{d_tag})")
    else:
        print("\n[候选素材] 0 份（可传入 --own-dir 跑 match 导入自有素材，或按需用 stock/capture 补料）")

    if sub_path.is_file():
        subs = json.loads(sub_path.read_text(encoding="utf-8"))
        print(f"\n[带时间码精简字幕 ({len(subs)} 条 · 严禁再去整读词级 transcript.json)]")
        for i, s in enumerate(subs, start=1):
            print(f"  {i:02d}. [{float(s['start']):05.2f}-{float(s['end']):05.2f}s] {s['text']}")
    else:
        print("\n[字幕] 尚未生成 subtitles.json（请先运行 prep）")

    if match_path.is_file() and not args.no_match_slots:
        mdata = json.loads(match_path.read_text(encoding="utf-8"))
        slots = mdata.get("slots") or []
        print(f"\n[语义槽位建议 ({len(slots)} 镜 · pacing={mdata.get('pacing', '?')})]")
        for i, sl in enumerate(slots, start=1):
            eff = (sl.get("recommended_effect") or {}).get("template", "?")
            cands = sl.get("matched_candidates") or {}
            own_names = [Path(str(x.get("file", ""))).name for x in (cands.get("own_hits") or [])[:2]]
            vid_names = [Path(str(x)).name for x in (cands.get("videos") or [])[:1]]
            hit_str = f" | 素材={','.join(own_names or vid_names)}" if (own_names or vid_names) else ""
            print(f"  #{i:02d} [{float(sl['start']):05.2f}-{float(sl['end']):05.2f}s] {eff}{hit_str}")


def cmd_scaffold(args: argparse.Namespace) -> None:
    proj = Path(args.project).resolve()
    prof_arg = "none" if getattr(args, "no_profile", False) else getattr(args, "profile", None)
    res = generate_storyboard_scaffold(
        proj,
        aesthetic=args.aesthetic,
        aspect=args.aspect,
        pacing=args.pacing,
        editing_style=getattr(args, "editing_style", None),
        single_polarity=bool(getattr(args, "single_polarity", False)),
        brand=args.brand or "",
        no_presenter=args.no_presenter,
        overwrite=args.overwrite,
        motion_boost=getattr(args, "motion_boost", "standard") or "standard",
        profile=prof_arg,
    )
    style_tag = f" / 剪辑风格:{res['editing_style']}" if res.get("editing_style") else ""
    boost_tag = f" / 动效吸睛:{res['motion_boost']}" if res.get("motion_boost") else ""
    prof_tag = f" / 个人指纹:{res['profile']}" if res.get("profile") else ""
    origin_tag = f" ({res['style_origin']})" if res.get("style_origin") and res["style_origin"] != "builtin" else ""
    mp_list = res.get("motion_prompts_used") or []
    mp_line = f"\n           接入词典招式 ({len(mp_list)} 项): {', '.join(mp_list)}" if mp_list else ""
    print(
        f"[scaffold] 已生成合规三层混合制分镜底稿: {res['storyboard_path']}\n"
        f"           规格: {res['aspect']} / {res['aesthetic']}{origin_tag} / {res['pacing']}{style_tag}{boost_tag}{prof_tag} | 时长 {res['duration']:.2f}s\n"
        f"           统计: 舞台 {res['scenes_count']} 幕 ({len(res['distinct_templates'])} 种组件) | "
        f"素材轨 {res['media_clips_count']} 段 | 人像关键帧 {res['person_keyframes_count']} 处 | 音效 {res['sfx_cues_count']} 处\n"
        f"           选用组件: {', '.join(res['distinct_templates'])}{mp_line}"
    )
    if res["needs_review_assets"]:
        as_res = generate_assets_sheet(proj)
        print(
            f"           待审片素材 ({len(res['needs_review_assets'])} 份): "
            f"{as_res.get('assets_sheet_jpg') or '无拼图'}"
        )
    print("           [质量门禁] 底稿已标记 meta._needs_polish=true；请完成审片打分与文案精修后删除该标记，再运行 preflight。")
    if (not args.no_schema) and res["distinct_templates"]:
        print("")
        print(format_template_schemas(res["distinct_templates"]))


def cmd_preflight(args: argparse.Namespace) -> None:
    """一步串联 ledger + verify(plan) + sheet，将 3 轮预检合并为 1 轮。"""
    proj = Path(args.project).resolve()
    l_res = build_footage_ledger(proj, write=True)
    ls = l_res["summary"]
    print(
        f"[preflight 1/3 · ledger] 索引 {ls['total_assets_indexed']} 份 | 已用去重 {ls['used_unique_assets']} 份 "
        f"(真视频 {ls['used_video_assets']} / 静图 {ls['used_photo_assets']}) | "
        f"复用冲突 {ls['reuse_violation_count']} 处 | 缺失 {ls['missing_count']} 处"
    )
    for v in l_res["reuse_violations"]:
        print(f"  ✗ [复用违规] {v['file']} ({v['sha256']}): {v['detail']}")
    for m in l_res["missing_files"]:
        print(f"  ✗ [文件缺失] {m}")

    print("[preflight 2/3 · verify(plan)] 运行 8 维渲染前预检...")
    qa_res = run_qa_audit(proj, mode="plan", strict=False)
    _print_qa_summary(qa_res, verbose=args.verbose)

    if not args.no_sheet:
        print("[preflight 3/3 · sheet] 生成全片审片接触表...")
        cs_res = generate_contact_sheet(proj, from_final=False, compact=not args.hd_sheet)
        print(
            f"  接触表 ({cs_res['slots_count']} 镜): {cs_res['contact_sheet_jpg']}\n"
            f"  交互网页: {cs_res['contact_sheet_html']}"
        )
        as_jpg = proj / "output" / "assets_sheet.jpg"
        if not as_jpg.is_file():
            as_res = generate_assets_sheet(proj)
            if as_res["assets_sheet_jpg"]:
                print(f"  素材总览图 ({as_res['count']} 份): {as_res['assets_sheet_jpg']}")
    else:
        print("[preflight 3/3 · sheet] 已跳过 (--no-sheet)")

    if getattr(args, "themes", None):
        theme_list = [t.strip() for t in str(args.themes).split(",") if t.strip()]
        if theme_list:
            print(f"[preflight · themes] 正在渲染多主题防锁死验证接触表 ({', '.join(theme_list)})...")
            tc = generate_theme_check_sheets(proj, theme_list, compact=not args.hd_sheet)
            for th, path in tc["sheets"].items():
                print(f"  - [{th}] -> {path}")
            if tc["pairwise_delta_e"]:
                de_str = ", ".join(f"{k}={v:.1f}" for k, v in tc["pairwise_delta_e"].items())
                print(f"  [主题色差 ΔE] min={tc['min_delta_e']:.1f} ({de_str})")

    has_ledger_err = ls["reuse_violation_count"] > 0 or ls["missing_count"] > 0
    if args.strict and (has_ledger_err or qa_res["status"] != "pass"):
        sys.exit(2)


def cmd_stock(args: argparse.Namespace) -> None:
    proj = Path(args.project).resolve()
    if args.ytdlp_url:
        print(f"[stock/yt-dlp] 拉取公开实拍片段: {args.ytdlp_url}")
        res = fetch_public_clip_ytdlp(
            proj,
            url=args.ytdlp_url,
            name=args.query or "public_clip",
            start_sec=args.start_sec,
            end_sec=args.end_sec,
        )
        print(f"[stock/yt-dlp] 已完成静音标准化转码 -> {res['file']} ({res['width']}x{res['height']}, {res['duration_sec']}s)")
        return

    if not args.query:
        raise ValueError("请提供 --query 关键词，或使用 --ytdlp-url 指定公开视频源")

    prefer_fresh = not bool(getattr(args, "local_first", False))
    mode_lbl = "外部拉新优先+本地冷却兜底" if prefer_fresh else "本地共享池优先"
    print(f"[stock] 检索 {args.kind} B-roll 素材: {args.query!r} ({mode_lbl}, aggregate={args.aggregate}, promote={args.promote}) ...")
    res = fetch_stock_assets(
        proj,
        query=args.query,
        kind=args.kind,
        count=args.count,
        provider=args.provider,
        aggregate=args.aggregate,
        auto_promote=args.promote,
        prefer_fresh=prefer_fresh,
    )
    print(f"[stock] 已获取 {res['count']} 份候选素材 (来源: {res['provider']}) -> {res['dir']}")
    for c in res["candidates"]:
        dur_hint = f", {c['duration_sec']}s" if c.get("duration_sec") else ""
        cool_hint = (
            f", 跨片冷却权重={c['recent_usage_weight']}"
            if c.get("provider") == "local" and c.get("recent_usage_weight", 0) > 0
            else ""
        )
        print(f"  - {c['file']} ({c.get('license', '')}{dur_hint}{cool_hint})")
    print(f"  版权清单: {res['manifest']}")


def cmd_capture(args: argparse.Namespace) -> None:
    proj = Path(args.project).resolve()
    if args.topic:
        print(f"[capture] 按口播主题词自动检索百科并 2× DPI 实拍: {args.topic!r}")
        res = capture_topic_receipt(
            proj,
            topic=args.topic,
            name=args.name if args.name != "receipt" else None,
            viewport_w=args.width,
            viewport_h=args.height,
            scale_factor=args.scale,
        )
    else:
        if not args.url:
            raise ValueError("请提供 --url 目标网址，或提供 --topic 主题词自动检索实拍")
        print(f"[capture] 2× DPI 实拍网页证据: {args.url}")
        res = capture_web_receipt(
            proj,
            url=args.url,
            name=args.name,
            viewport_w=args.width,
            viewport_h=args.height,
            scale_factor=args.scale,
            selector=args.selector,
            highlight_selector=args.highlight,
            scroll_y=args.scroll_y,
            full_page=args.full_page,
            wait_ms=args.wait_ms,
        )
    print(
        f"[capture] 实拍完成 -> {res['file']} ({res['width']}x{res['height']} @ {res['device_scale_factor']}x)\n"
        f"          页面标题: {res['title']}\n"
        f"          清单路径: {res['manifest']}"
    )


def cmd_match(args: argparse.Namespace) -> None:
    proj = Path(args.project).resolve()
    mode_tag = "自有素材优先" if not args.external_stock else "跨多源外网扩召回"
    print(f"[match] 按视频内容语义拆解与素材组件匹配 ({mode_tag}, pacing={args.pacing})...")
    plan = match_project_assets(
        proj,
        pacing=args.pacing,
        per_query_count=args.per_query,
        max_video_themes=args.max_video_themes,
        max_image_themes=args.max_image_themes,
        with_receipts=args.with_receipts,
        max_receipts=args.max_receipts,
        auto_promote=not args.no_promote,
        text_override=args.text,
        own_dir=args.own_dir,
        own_first=not args.external_stock,
        external_stock=args.external_stock,
    )
    s = plan["summary"]
    print(
        f"[match] 内容匹配完成!\n"
        f"        视觉槽位数: {s['slots_count']} 镜 | 规划不重样特效: {s['distinct_effects_planned']} 种 | 自有素材: {s.get('own_assets_count', 0)} 份\n"
        f"        就绪视频: {s['unique_videos_fetched']} 段 | 就绪图片: {s['unique_images_fetched']} 张 | "
        f"网页截图: {s['receipts_captured']} 张 (合计 {s['total_unique_assets_ready']} 份)\n"
        f"        全局共享池累计沉淀: {s['local_library_total_after_promote']} 份素材\n"
        f"        排期方案文件: {plan['plan_path']}"
    )
    as_res = generate_assets_sheet(proj)
    if as_res["assets_sheet_jpg"]:
        print(f"        素材总览审片图 ({as_res['count']} 份 · 一图完成审片打分): {as_res['assets_sheet_jpg']}")
        for it in as_res["items"]:
            d_tag = f" {it['duration']:.1f}s" if it["kind"] == "video" else ""
            print(f"          #{it['idx']:02d} [{it['tag']}/{it['kind']}] {it['rel']} ({it['width']}x{it['height']}{d_tag})")
    if getattr(args, "autofill_sfx", False):
        af = autofill_project_sfx(proj, license_filter="cc0", bespoke=True, max_clips=4, bind=True)
        print(
            f"[sfx/autofill] 已为本项目自动匹配专属外部实录音效: "
            f"{af['resolved_count']}/{af['tasks_planned']} 项 -> {af['sfx_dir']}"
        )
        for it in af.get("items") or []:
            ins = it.get("inspect") or {}
            print(
                f"        - {it['raw_cue']} -> {it.get('rel_path', it['chosen_key'])} "
                f"[{it['provider']}/{it['license']}] env=[{ins.get('energy_sparkline', '')}]"
            )


def _resolve_sfx_out_dir(target: str) -> Path:
    p = Path(target).resolve()
    # 若传入的是项目目录（含 input.mp4/cut.mp4/storyboard.json/subtitles.json），自动落盘到 <project>/assets/sfx
    is_proj = any((p / marker).is_file() for marker in ("input.mp4", "cut.mp4", "storyboard.json", "subtitles.json"))
    if is_proj and p.name.lower() != "sfx":
        return p / "assets" / "sfx"
    return p


def _print_sfx_search_rows(res: dict, show_urls: bool = False) -> None:
    print(
        f"[sfx] 查询: {res['query']!r} | 优先级: {' -> '.join(res['priority'])} | "
        f"许可: {res['license_filter']} | 渠道状态: {json.dumps(res['source_status'], ensure_ascii=False)}"
    )
    if not res["candidates"]:
        print("  (无匹配候选；可放宽 --max-dur、改用英文词或切换 --license by/any)")
    for r in res["candidates"]:
        warn_tag = f"  [!{','.join(r['warnings'])}]" if r.get("warnings") else ""
        parts = [
            f"{r['key']:14s}",
            f"[{r['provider']:9s}]",
            f"{r['dur']:>6s}",
            f"{r['license']:<11s}",
            f"{r.get('stats', ''):<18s}",
            f"{r['title'][:36]}",
        ]
        if r.get("desc"):
            parts.append(f"— {r['desc'][:72]}")
        if warn_tag:
            parts.append(warn_tag)
        print("  " + " ".join(parts))
        if show_urls and r.get("preview"):
            print(f"      preview: {r['preview']}")
    for err in res.get("errors") or []:
        print(f"  [warn] {err}")


def cmd_sfx(args: argparse.Namespace) -> None:
    act = args.sfx_action
    if act == "sources":
        st = get_sfx_sources_status()
        if args.json:
            print(json.dumps(st, ensure_ascii=False, indent=2))
            return
        print(
            f"=== Auto-AiVidio × vibe-motion/sound 音效源优先级配置 ===\n"
            f"  • 配置文件: {st['config_path']}\n"
            f"  • 默认优先级: {' -> '.join(st['search_priority'])}\n"
            f"  • 纯外部优先级: {' -> '.join(st['external_search_priority'])}\n"
            f"  • 默认商业许可策略: {st['default_license']} (支持 cc0 / by / any)\n"
            f"  • 36 槽位实录覆盖: {st['real_foley_slots_count']}/{st['total_slots']} 实录 Foley | "
            f"{st['synth_fallback_slots_count']} 槽位为合成兜底\n"
            f"  • 待升级合成槽位: {', '.join(st['synth_fallback_slots']) or '(已全部实录覆盖)'}\n"
            f"  • 各源就绪状态:"
        )
        for name, info in st["providers"].items():
            mark = "✓" if info.get("ready") else "·"
            extra = f", count={info['count']}" if "count" in info else ""
            print(f"      {mark} {name:10s} [{info.get('mode')}{extra}]")
        return

    if act == "search":
        res = search_sfx(
            args.query,
            sources=args.sources,
            external_only=args.external,
            license_filter=args.license,
            sort=args.sort,
            limit=args.limit,
            page=args.page,
            pages=args.pages,
            min_dur=args.min_dur,
            max_dur=args.max_dur,
            aggregate=not args.first_hit,
        )
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
            return
        _print_sfx_search_rows(res, show_urls=args.urls)
        return

    if act == "match":
        routed = resolve_motion_cue_query(args.cue)
        eff_max_dur = args.max_dur if args.max_dur is not None else routed["max_dur"]
        res = search_sfx(
            routed["query"],
            sources=args.sources,
            external_only=args.external,
            license_filter=args.license,
            sort=args.sort,
            limit=args.limit,
            pages=args.pages,
            min_dur=args.min_dur,
            max_dur=eff_max_dur,
        )
        payload = {"cue": args.cue, "routed": routed, **res}
        if args.json:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
            return
        print(
            f"[sfx/match] 动效语义解析: {args.cue!r} -> query={routed['query']!r}, "
            f"slot={routed['matched_slot']}, max_dur<={eff_max_dur}s ({routed['reason']})"
        )
        _print_sfx_search_rows(res, show_urls=args.urls)
        return

    if act == "get":
        out_dir = _resolve_sfx_out_dir(args.target)
        res = fetch_sfx_keys(
            args.keys,
            out_dir,
            normalize=not args.raw,
            trim_silence=not args.no_trim,
            max_duration_sec=args.max_dur,
            promote_slot=args.promote_slot,
        )
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
            return
        print(f"[sfx/get] 输出目录: {res['out_dir']} (成功 {res['succeeded']} / 失败 {res['failed']})")
        for it in res["items"]:
            if not it.get("ok"):
                print(f"  ✗ {it['key']}: {it.get('error')}")
                continue
            ins = it["inspect"]
            cred = f"  [{it['credit_note']}]" if it.get("credit_note") else "  [免署名]"
            print(
                f"  ✓ {it['filename']}  {ins['duration_sec']:.2f}s  "
                f"onset={ins['onset_sec']:.2f}s peak={ins['peak_time_sec']:.2f}s tail={ins['tail_sec']:.2f}s  "
                f"env=[{ins['energy_sparkline']}]  {it['license']}{cred}"
            )
        if res.get("credits_path"):
            print(f"  版权清单: {res['credits_path']}")
        if res.get("promoted_slot_path"):
            print(f"  已升级全局槽位实录: {res['promoted_slot_path']}")
        return

    if act == "inspect":
        reports = [inspect_sfx_audio(p) for p in args.files]
        if args.json:
            print(json.dumps(reports, ensure_ascii=False, indent=2))
            return
        for rep in reports:
            print(
                f"[sfx/inspect] {Path(rep['file']).name}\n"
                f"  时长: {rep['duration_sec']:.3f}s (有效 {rep['active_duration_sec']:.3f}s | "
                f"前导静音 {rep['leading_silence_sec']:.3f}s | 尾音 {rep['tail_sec']:.3f}s)\n"
                f"  电平: active_RMS={rep['active_rms_db']:.1f} dBFS | peak={rep['peak_db']:.1f} dBFS @ {rep['peak_time_sec']:.3f}s | "
                f"波峰因数 {rep['crest_factor_db']:.1f} dB\n"
                f"  包络: [{rep['energy_sparkline']}]\n"
                f"  诊断: {'；'.join(rep['advice'])}"
            )
        return

    if act == "autofill":
        proj = Path(args.project).resolve()
        rep = autofill_project_sfx(
            proj,
            sources=args.sources,
            license_filter=args.license,
            bespoke=args.bespoke,
            max_clips=args.max_clips,
            bind=not args.no_bind,
            dry_run=args.dry_run,
        )
        if args.json:
            print(json.dumps(rep, ensure_ascii=False, indent=2))
            return
        print(
            f"[sfx/autofill] 项目: {rep['project']} (来源: {rep['source_doc']}, 全局实录槽位: {rep['global_real_slots_count']}/36)\n"
            f"               规划任务: {rep['tasks_planned']} 项 | 成功落地: {rep['resolved_count']} 项 | "
            f"回写分镜: {'是' if rep['storyboard_updated'] else '否'} | dry_run={rep['dry_run']}"
        )
        for it in rep.get("items") or []:
            ins = it.get("inspect") or {}
            env_s = f" env=[{ins['energy_sparkline']}]" if ins.get("energy_sparkline") else ""
            dur_s = f" {ins['duration_sec']:.2f}s" if ins.get("duration_sec") else ""
            dest_s = it.get("rel_path") or it["chosen_key"]
            print(f"  ✓ [{it['kind']}] {it['raw_cue']} -> {dest_s} ({it['chosen_key']} {it['license']}{dur_s}{env_s})")
        for err in rep.get("errors") or []:
            print(f"  [warn] {err}")
        if rep.get("report_path"):
            print(f"  报告路径: {rep['report_path']}")
        return


def cmd_catalog(args: argparse.Namespace) -> None:
    if getattr(args, "count", False):
        caps = get_engine_capabilities()
        print(int(caps["stage_effects_count"]))
        return
    if getattr(args, "backfill_ledgers", False):
        p_bf = backfill_primitive_usage_ledger()
        b_bf = backfill_broll_usage_ledger()
        print(
            f"[catalog/backfill] 跨片防复用双账本历史回填完成:\n"
            f"  - 动效账本: 扫描 {p_bf['scanned']} 项目 -> 补录 {p_bf['recorded']} 项目 ({p_bf['ledger_path']})\n"
            f"  - 素材冷却账本: 扫描 {b_bf['scanned']} 项目 -> 补录 {b_bf['recorded']} 项目 ({b_bf['ledger_path']})"
        )
        return
    if getattr(args, "recommend_script", None):
        sp = Path(str(args.recommend_script)).expanduser().resolve()
        if not sp.is_file():
            raise FileNotFoundError(f"未找到脚本文本或字幕文件: {sp}")
        raw_txt = sp.read_text(encoding="utf-8")
        if sp.suffix.lower() == ".json":
            parsed = json.loads(raw_txt)
            sents = [str(x.get("text", "")).strip() for x in parsed if isinstance(x, dict) and str(x.get("text", "")).strip()]
        else:
            sents = [ln.strip() for ln in raw_txt.splitlines() if ln.strip() and not ln.strip().startswith("#")]
        excl_raw = str(getattr(args, "exclude", "") or "").strip()
        excl_list = [x.strip() for x in excl_raw.split(",") if x.strip()] if excl_raw else None
        print(
            format_script_recommendations(
                sents,
                aspect=getattr(args, "aspect", "16:9") or "16:9",
                project_name=getattr(args, "project", None) or sp.parent.name or "preview",
                motion_boost=getattr(args, "motion_boost", "standard") or "standard",
                seed_key=getattr(args, "seed_key", None),
                exclude_ids=excl_list,
                top_k=max(1, int(getattr(args, "top_k", 3) or 3)),
            )
        )
        return
    if getattr(args, "recommend", None):
        excl_raw = str(getattr(args, "exclude", "") or "").strip()
        excl_list = [x.strip() for x in excl_raw.split(",") if x.strip()] if excl_raw else None
        print(
            format_primitive_recommendations(
                str(args.recommend),
                aspect=getattr(args, "aspect", "16:9") or "16:9",
                project_name=getattr(args, "project", None) or "preview",
                top_k=max(1, int(getattr(args, "top_k", 5) or 5)),
                motion_boost=getattr(args, "motion_boost", "standard") or "standard",
                seed_key=getattr(args, "seed_key", None),
                exclude_ids=excl_list,
            )
        )
        return
    if getattr(args, "schema", None):
        raw = str(args.schema).strip()
        tpl_ids = None if raw.lower() == "all" else [x.strip() for x in raw.split(",") if x.strip()]
        print(format_template_schemas(tpl_ids))
        return
    if args.seed:
        seeded = seed_local_library_from_workspace()
        print(f"[catalog] 已从工作区历史项目入库共享池: 视频 {seeded['videos']} 段, 图片 {seeded['images']} 张")
    caps = get_engine_capabilities()
    ca = caps.get("custom_audio") or {}
    ss = caps.get("sfx_sources") or {}
    print(
        f"=== Auto-AiVidio 全量特效与多源素材能力清单 ===\n"
        f"  • 通用动态舞台特效原语: {caps['stage_effects_count']} 套 (+ 项目轻量 custom_stage.js/css 插件扩展)\n"
        f"  • 内置拟真与科技微音效: {caps['sfx_count']} 类 (其中 custom 真实 Foley 实录覆盖 {ca.get('custom_sfx_count', 0)} 类)\n"
        f"  • Sound Skill 多源音效优先级: {' -> '.join(ss.get('search_priority') or [])} (make_video.py sfx)\n"
        f"  • 情绪背景音乐 BGM 曲库: {len(caps['bgm_styles'])} 套 ({', '.join(caps['bgm_styles'])} | custom 真实曲库 {ca.get('custom_bgm_count', 0)} 首)\n"
        f"  • 支持画幅规格: 16:9 横屏 (1920x1080) & 9:16 竖屏 (1080x1920, meta.aspect='9:16')\n"
        f"  • 就绪视频检索源: {', '.join(caps['providers_ready']['video'])}\n"
        f"  • 就绪图片检索源: {', '.join(caps['providers_ready']['image'])}\n"
        f"  • 就绪音效检索源: {', '.join(caps['providers_ready'].get('sfx') or [])}\n"
        f"  • 全局共享池库存: 共 {caps['local_library']['total']} 份 "
        f"(视频 {caps['local_library']['videos']} / 图片 {caps['local_library']['images']})\n"
        f"  • 可选剪辑密度档位:"
    )
    for k, desc in caps["pacing_modes"].items():
        print(f"      - {k}: {desc}")
    if args.verbose:
        print(f"\n[{len(caps['stage_effects'])} 套舞台特效列表]")
        for item in caps["stage_effects"]:
            print(f"  - {item['id']:26s} [{item['category']}] {item['title']}")
        print(f"\n[{len(caps['sfx_catalog'])} 类内置音效列表]")
        for item in caps["sfx_catalog"]:
            print(f"  - {item['id']:20s} [{item['group']}] {item['desc']}")


def cmd_ledger(args: argparse.Namespace) -> None:
    proj = Path(args.project).resolve()
    res = build_footage_ledger(proj, write=not args.no_write)
    s = res["summary"]
    print(
        f"[ledger] 素材台账 ({res['project']}): 索引 {s['total_assets_indexed']} 份 | "
        f"已用去重 {s['used_unique_assets']} 份 (真视频 {s['used_video_assets']} / 静图 {s['used_photo_assets']}) | "
        f"总引用 {s['total_usages']} 次 | 复用冲突 {s['reuse_violation_count']} 处"
    )
    for v in res["reuse_violations"]:
        print(f"  ✗ [复用违规] {v['file']} ({v['sha256']}): {v['detail']}")
    for m in res["missing_files"]:
        print(f"  ✗ [文件缺失] {m}")
    print(f"  台账路径: {res['ledger_path']}")
    if args.strict and (s["reuse_violation_count"] > 0 or s["missing_count"] > 0):
        sys.exit(2)


def cmd_sheet(args: argparse.Namespace) -> None:
    proj = Path(args.project).resolve()
    if getattr(args, "assets_only", False):
        as_res = generate_assets_sheet(proj)
        print(f"[sheet/assets] 候选素材总览图 ({as_res['count']} 份): {as_res['assets_sheet_jpg'] or '无候选素材'}")
        return
    print(f"[sheet] 生成全片审片接触表 (from_final={args.from_final}, compact={not getattr(args, 'hd', False)})...")
    res = generate_contact_sheet(proj, from_final=args.from_final, compact=not getattr(args, "hd", False))
    print(
        f"[sheet] 完成! 共覆盖 {res['slots_count']} 镜\n"
        f"        网格大图: {res['contact_sheet_jpg']}\n"
        f"        交互网页: {res['contact_sheet_html']}"
    )
    if getattr(args, "assets", False):
        as_res = generate_assets_sheet(proj)
        print(f"        素材总览: {as_res['assets_sheet_jpg'] or '无候选素材'} ({as_res['count']} 份)")


def cmd_verify(args: argparse.Namespace) -> None:
    proj = Path(args.project).resolve()
    qa_res = run_qa_audit(proj, mode=args.mode, strict=False)
    _print_qa_summary(qa_res, verbose=getattr(args, "verbose", False))
    if args.strict and qa_res["status"] != "pass":
        sys.exit(2)


def cmd_tts(args: argparse.Namespace) -> None:
    action = args.tts_action
    if action == "voices":
        if getattr(args, "json", False):
            print(json.dumps({"voices": ARK_PRESET_VOICES, "styles": list(VOICE_STYLE_PRESETS.keys())}, ensure_ascii=False, indent=2))
            return
        print("[tts] 火山方舟 Doubao Seed Audio 1.5 预置精品音色:")
        for key, meta in ARK_PRESET_VOICES.items():
            print(f"      - {key:<10s} | {meta['name']:<10s} | {meta['desc']} ({meta['speaker_url']})")
        print(f"      声音复刻透传: 支持直接传入 speaker://S_xxxxxxxx 或参考音频 http(s):// URL")
        print(f"      内置风格档位: {', '.join(VOICE_STYLE_PRESETS.keys())}")
        return

    if action == "generate":
        proj = Path(args.project).resolve()
        print(f"[tts] 调用 Doubao Seed Audio 1.5 生成整段纯人声干声: {proj} (voice={args.voice}, style={args.style})")
        res = generate_project_voiceover(
            proj,
            text=args.text,
            script_path=args.script,
            voice=args.voice,
            style=args.style,
            custom_prompt=args.prompt,
            speech_rate=args.rate,
            loudness_rate=args.loudness,
            pitch_rate=args.pitch,
            max_sub_chars=args.max_chars,
            aspect=args.aspect,
            no_presenter=True if args.no_presenter else None,
            sync_storyboard=not args.no_sync_storyboard,
            backup_existing=not args.no_backup,
        )
        print(
            f"[tts] 高拟真配音完成!\n"
            f"      模型/音色 : {res['model']} | {res['voice']}\n"
            f"      干声文件  : {res['wav_path']} (时长 {res['video_duration_sec']:.2f}s, 前导裁静 {res['lead_trim_sec']:.2f}s)\n"
            f"      同步字幕  : {res['subtitles_count']} 条 -> {proj / 'subtitles.json'}\n"
            f"      分镜同步  : {'已按字符序列对齐重映射 storyboard.json' if res['storyboard_remapped'] else '未修改分镜'}\n"
            f"      旧版备份  : {res['backup_dir'] or '无'}"
        )
        return

    raise ValueError(f"未知 tts 子命令: {action}")


def cmd_editplan(args: argparse.Namespace) -> None:
    action = args.editplan_action
    if action == "estimate":
        res = estimate_words_from_script(
            args.script,
            start_text=args.start_text,
            stop_text=args.stop_text,
            cps=args.cps,
            adlib=args.adlib,
            out_path=args.out,
        )
        if args.out:
            print(
                f"[editplan] 录前逐字时间轴估算完成: {res['chunks']} 块，预计时长 {res['duration']:.1f}s "
                f"(语速 {res['cps']} 字/秒 × adlib {res['adlib']}) -> {res['out_path']}"
            )
        else:
            print(json.dumps(res["words"], ensure_ascii=False, indent=1))
        return

    if action == "resolve":
        proj = Path(args.project).resolve()
        plan_file = Path(args.plan).resolve() if args.plan else (proj / "edit_plan.json")
        if not plan_file.is_file():
            raise FileNotFoundError(f"找不到剪辑计划文件: {plan_file}")
        res = resolve_edit_plan(
            plan_file,
            project_dir=proj,
            words_path=args.words,
            voice_path=args.voice,
            script_path=args.script,
            edl_path=args.edl,
            start=args.start,
            end=args.end,
            out_json=args.out,
            out_md=args.md,
            skip_missing=args.skip_missing,
            estimated=args.estimated,
        )
        print(
            f"[editplan] 词锚点时间解析完成 ({res['style']}): {res['edit_count']} 个剪辑 + {res['sound_count']} 个音效，"
            f"修正开口 {res['onsets_fixed']} 处，{len(res['warnings'])} 条提示\n"
            f"           解析 JSON : {res['resolved_json_path']}\n"
            f"           审片清单  : {res['plan_md_path']}"
        )
        for w in res["warnings"][:15]:
            print(f"  ! {w}")
        return

    if action == "check":
        res = check_edit_plan(args.target, style=args.style)
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
            return
        print(res["summary_text"])
        return

    if action == "guide":
        print(format_editorial_guide(sentence=args.sentence, prim=args.prim, style=args.style))
        return

    raise ValueError(f"未知 editplan 子命令: {action}")


def cmd_atlas(args: argparse.Namespace) -> None:
    res = generate_visual_atlas(out_path=args.out, open_browser=bool(args.open))
    print(
        f"[atlas] 双引擎交互式视觉参考图鉴已生成:\n"
        f"        图鉴网页: {res['atlas_html']}\n"
        f"        收录统计: 皮肤 {res['styles_count']} 套（含私人收藏/混搭 {res['custom_styles_count']} 套） | "
        f"白模动效 {res['primitives_count']} 套 | 专业词典 {res['motion_prompt_count']} 项 | "
        f"影像艺术史 {res['film_history_count']} 套 | 个人指纹 {res['profiles_count']} 份"
    )


def cmd_style(args: argparse.Namespace) -> None:
    act = args.style_action
    if act == "list":
        customs = list_custom_styles()
        fh_ids = list_film_history_style_ids()
        print(f"=== 视觉皮肤库（内置 {len(THEMES)} 套 + 私人收藏/混搭 {len(customs)} 套 + 可直出影像史 {len(fh_ids)} 套）===")
        for tid, th in THEMES.items():
            print(f"  [内置] {tid:22s} {th['label']} | 亮={th['light']['accent']} 暗={th['dark']['accent']} | 手感={th['motion_feel']}")
        for cid, ch in customs.items():
            print(f"  [私人] {cid:22s} {ch.get('label', cid)} | 亮={ch['light']['accent']} 暗={ch['dark']['accent']} | 来源={ch.get('origin', 'custom')}")
        if getattr(args, "film_history", False):
            for fid in fh_ids:
                fth = compile_film_history_style(fid)
                if fth:
                    print(
                        f"  [影像史] {fid:28s} {fth['label']} | 亮={fth['light']['accent']} 暗={fth['dark']['accent']} | 底纹={fth['surface']['light']}"
                    )
        else:
            print(f"  [提示] 以上外还内置 {len(fh_ids)} 套可直接用于 --styles / --aesthetic 渲染的影像艺术史皮肤（加 --film-history 展开）")
        return

    if act == "compile":
        compiled = compile_film_history_style(args.style_id)
        if not compiled:
            raise FileNotFoundError(f"未在影像艺术史风格库中找到: {args.style_id}")
        wc = compiled.get("wcag") or {}
        saved_msg = ""
        if getattr(args, "save", False):
            saved = save_custom_style(compiled, style_id=compiled["id"])
            saved_msg = f"\n                 已沉淀入私人库: {saved['file_path']}"
        print(
            f"[style/compile] 影像艺术史风格已编译为合规双极性皮肤:\n"
            f"                ID={compiled['id']} | 名称={compiled['label']} | 基底={compiled['base_aesthetic']}\n"
            f"                亮场 bg={compiled['light']['bg']} accent={compiled['light']['accent']} (CR {wc.get('light_accent')})\n"
            f"                暗场 bg={compiled['dark']['bg']} accent={compiled['dark']['accent']} (CR {wc.get('dark_accent')})\n"
            f"                底纹={compiled['surface']['light']}/{compiled['surface']['dark']} | 字体={compiled['type'].get('display')} | 手感={compiled['motion_feel']}"
            f"{saved_msg}"
        )
        return

    if act == "save-ref":
        saved = save_style_from_reference(
            args.ref,
            style_id=args.id,
            label=args.label,
            base_theme=args.base,
            surface_light=args.surface_light,
            surface_dark=args.surface_dark,
            notes=args.notes or "",
        )
        print(
            f"[style/save-ref] 已将对标参考收编进私人风格库:\n"
            f"                 ID={saved['id']} | 名称={saved['label']} | 亮主色={saved['light']['accent']} (WCAG {saved['wcag']['light_accent']}) | "
            f"暗主色={saved['dark']['accent']} (WCAG {saved['wcag']['dark_accent']})\n"
            f"                 保存路径: {saved['file_path']}"
        )
        return

    if act == "remix":
        src_ids = [s.strip() for s in str(args.sources).split(",") if s.strip()]
        prof = load_creator_profile(args.profile) if args.profile else None
        results = remix_themes(src_ids, count=int(args.count or 6), seed=args.seed or "remix", profile=prof)
        print(f"=== 风格基因混搭裂变结果（源={','.join(src_ids)}，产出 {len(results)} 套）===")
        for idx, rm in enumerate(results, start=1):
            wc = rm.get("wcag") or {}
            saved_tag = ""
            if args.save:
                s = save_custom_style(rm, style_id=rm["id"])
                saved_tag = f" [已入库 -> {Path(s['file_path']).name}]"
            print(
                f"  #{idx:02d} [{rm['id']}] {rm['label']} | 亮={rm['light']['accent']}(CR {wc.get('light_accent')}) "
                f"暗={rm['dark']['accent']}(CR {wc.get('dark_accent')}) | {rm['notes']}{saved_tag}"
            )
        return

    if act == "import":
        res = import_external_visual_styles(args.file)
        print(
            f"[style/import] 外部风格清单导入完成: 新增 {res['added']} 条（累计扩展 {res['total_imported']} 条）\n"
            f"               存储文件: {res['storage_path']}"
        )
        return

    if act == "motion-prompt":
        hits = search_motion_prompts(
            query=args.query or "",
            pack=args.pack or "",
            bridged_only=bool(args.bridged),
            limit=int(args.limit or 20),
        )
        print(f"=== Motion Prompt 专业视觉词典检索（命中 {len(hits)} 条）===")
        for it in hits:
            br = f" [内置积木: {it['engine_bridge']['api']}]" if it.get("engine_bridge") else ""
            print(f"  {it['id']} [{it['pack']:8s}] {it['name_zh']} ({it['name_en']}) — {it['meaning_zh']}{br}")
            if it.get("prompt_zh"):
                print(f"       提示词: {it['prompt_zh']}")
        return

    if act == "film-history":
        hits = search_film_history_styles(query=args.query or "", era=args.era or "", limit=int(args.limit or 20))
        print(f"=== 200 年影像艺术史与视觉风格词典（命中 {len(hits)} 条 · 全部支持直接传入 --styles / --aesthetic 渲染）===")
        for s in hits:
            print(f"  [{s['id']}] ({s.get('year', '')}) {s['name_zh']} ({s['name_en']}) | 基底={s.get('recommended_theme')}")
            print(f"       中文提示词: {s.get('prompt_zh')}")
        return


def cmd_profile(args: argparse.Namespace) -> None:
    act = args.profile_action
    if act == "list":
        profs = list_creator_profiles()
        active_id = get_active_creator_profile_id()
        print(f"=== 创作者个人指纹档案（共 {len(profs)} 份 · 当前默认激活: {active_id or '无'}）===")
        for pid, pf in profs.items():
            badge = " [默认激活]" if pid == active_id else ""
            print(
                f"  - {pid:20s}{badge} {pf.get('name')} | 品牌={pf.get('brand')} | 底风={pf.get('base_aesthetic')} | "
                f"节奏={pf.get('editing_style')} | 动效增强={pf.get('motion_boost')}"
            )
        return

    if act == "activate":
        act_id = set_active_creator_profile(args.id)
        if act_id:
            print(f"[profile/activate] 已设为全局默认激活指纹: {act_id}（lookdev 与 scaffold 将自动生效，传 --no-profile 可临时跳过）")
        else:
            print("[profile/activate] 已清除全局默认激活指纹。")
        return

    if act == "show":
        pf = load_creator_profile(args.id)
        if not pf:
            raise FileNotFoundError(f"找不到个人指纹档案: {args.id}")
        print(json.dumps(pf, ensure_ascii=False, indent=2))
        return

    if act == "save":
        existing = load_creator_profile(args.id) or {}
        payload = dict(existing)
        payload["id"] = args.id
        if args.name:
            payload["name"] = args.name
        if args.brand:
            payload["brand"] = args.brand
        if args.aesthetic:
            payload["base_aesthetic"] = args.aesthetic
        if args.accent_light is not None:
            payload["accent_light"] = args.accent_light
        if args.accent_dark is not None:
            payload["accent_dark"] = args.accent_dark
        if args.editing_style:
            payload["editing_style"] = args.editing_style
        if args.motion_boost:
            payload["motion_boost"] = args.motion_boost
        if args.subtitle_style:
            payload["subtitle_style"] = args.subtitle_style
        if args.ip_character:
            payload["ip_character_path"] = args.ip_character
        if args.outro_cta:
            payload["outro_cta"] = args.outro_cta
        if args.signature_moves:
            payload["signature_moves"] = [x.strip() for x in args.signature_moves.split(",") if x.strip()]
        if args.notes:
            payload["notes"] = args.notes
        saved = save_creator_profile(payload, profile_id=args.id)
        print(
            f"[profile/save] 个人指纹档案已保存: {saved['id']} ({saved['name']})\n"
            f"               路径: {saved['file_path']}"
        )
        return


def _load_cloud3d_spec_arg(spec_arg: str | None) -> dict[str, Any] | None:
    if not spec_arg:
        return None
    p = Path(spec_arg)
    if p.is_file():
        return json.loads(p.read_text(encoding="utf-8"))
    return json.loads(spec_arg)


def cmd_cloud3d(args: argparse.Namespace) -> None:
    action = args.cloud3d_action
    cfg = Cloud3DConfig(
        backend=getattr(args, "backend", "colab"),
        gpu=getattr(args, "gpu", "T4"),
        session_name=getattr(args, "session", "koubo_blender3d"),
        proxy_url=getattr(args, "proxy", "") or "",
        keep_session=bool(getattr(args, "keep_session", False)),
        clear_orphans=bool(getattr(args, "clear_orphans", False)),
    )

    if action == "presets":
        presets = list_cloud3d_presets()
        if args.json:
            print(json.dumps(presets, ensure_ascii=False, indent=2))
            return
        print(f"[cloud3d/presets] 共 {len(presets)} 套高定 Blender 4.2 Cycles 光追动态预设:")
        for p in presets:
            print(
                f"  - {p['id']:<25} | {p['label']} (默认 {p['default_duration']}s, "
                f"透明底: {'支持' if p['supports_transparent'] else '否'})\n"
                f"    适用: {p['best_for']}"
            )
        return

    if action == "status":
        st = get_cloud3d_status(cfg)
        if args.json:
            print(json.dumps(st, ensure_ascii=False, indent=2))
            return
        print(
            f"[cloud3d/status] 后端: {st['backend']} | Colab CLI: {'已就绪' if st['installed'] else '未安装'} "
            f"| 自动代理: {st['proxy_detected'] or '直连'}"
        )
        if st["usage"]:
            for ln in st["usage"].splitlines():
                print(f"                 {ln}")
        if st["sessions"]:
            print("                 活跃会话:")
            for s in st["sessions"]:
                print(f"                   - {s}")
        else:
            print("                 活跃会话: 0（无算力占用）")
        if st["error"]:
            print(f"                 提醒: {st['error']}")
        return

    if action == "stop":
        res = stop_all_colab_sessions(cfg)
        print(f"[cloud3d/stop] 已清理云端会话: {res['stopped'] or '无残留活跃会话'}")
        return

    proj = Path(args.project).resolve()
    spec_dict = _load_cloud3d_spec_arg(getattr(args, "spec", None))
    if getattr(args, "title", None):
        spec_dict = dict(spec_dict or {})
        spec_dict["title"] = args.title
    if getattr(args, "metric", None):
        spec_dict = dict(spec_dict or {})
        spec_dict["metric"] = args.metric
    if getattr(args, "unit", None):
        spec_dict = dict(spec_dict or {})
        spec_dict["unit"] = args.unit

    custom_script = Path(args.script).resolve() if getattr(args, "script", None) else None
    preset_id = None if custom_script else getattr(args, "preset", "obsidian_crystal_hud")

    if action == "preview":
        frames = [int(x.strip()) for x in args.frames.split(",") if x.strip()] if args.frames else None
        print(f"[cloud3d/preview] 启动云端 {cfg.gpu} 预览抽帧: project={proj.name}, shot={args.shot}, preset={preset_id or 'custom'}")
        res = preview_cloud3d_shot(
            proj,
            shot_name=args.shot,
            preset_id=preset_id,
            custom_script=custom_script,
            user_spec=spec_dict,
            aspect=args.aspect,
            width=args.width,
            height=args.height,
            fps=args.fps,
            duration=args.duration,
            samples=args.samples,
            transparent=args.transparent,
            preview_frames=frames,
            cfg=cfg,
        )
        print(
            f"[cloud3d/preview] 关键帧预览拼图完成!\n"
            f"                  预览拼图: {res['preview_sheet']}\n"
            f"                  中帧原图: {res['preview_hero']}\n"
            f"                  抽帧序号: {res['frames']} | 会话保留: {res['session_kept']}"
        )
        return

    if action == "render":
        print(f"[cloud3d/render] 启动云端 {cfg.gpu} 整段动画渲染: project={proj.name}, shot={args.shot}, preset={preset_id or 'custom'}")
        res = render_cloud3d_shot(
            proj,
            shot_name=args.shot,
            preset_id=preset_id,
            custom_script=custom_script,
            user_spec=spec_dict,
            aspect=args.aspect,
            width=args.width,
            height=args.height,
            fps=args.fps,
            duration=args.duration,
            samples=args.samples,
            transparent=args.transparent,
            approved=bool(args.approved),
            skip_gate=bool(args.skip_gate),
            cfg=cfg,
        )
        print(
            f"[cloud3d/render] 云端光追视频成片已归档至自有素材库!\n"
            f"                 成片路径: {res['video_path']}\n"
            f"                 项目相对: {res['relative_path']} | 透明通道: {res['transparent']}\n"
            f"                 清单记录: {res['manifest_path']}"
        )
        return


def cmd_draft(args: argparse.Namespace) -> None:
    proj = Path(args.project).resolve()
    print(f"[draft] 开始生成剪映专业版草稿: {proj}")
    res = export_jianying_draft(
        proj,
        draft_name=args.name,
        copy_to_jianying=not args.local_only,
    )
    print(
        f"[draft] 草稿生成完成!\n"
        f"        草稿名称: {res['draft_name']}\n"
        f"        本地备份: {res['local_draft_dir']}\n"
        f"        剪映目录: {res['jianying_draft_dir'] or '已跳过 (--local-only)'}\n"
        f"        轨道统计: B-roll {res.get('broll_segments', 0)} 段 | 人像 {res['person_segments']} 段 | "
        f"字幕 {res['subtitle_segments']} 条 | BGM {res['bgm_segments']} 段 | 动效音 {res['sfx_segments']} 处"
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="AI 内容驱动混合制口播剪辑引擎 (koubo)")
    sub = parser.add_subparsers(dest="command", required=True)

    p_prep = sub.add_parser("prep", help="探测原片、切除静音（或 SRT 直通保留人工粗剪节奏）、热词 ASR/SRT 导入、抽帧并自动定位人脸")
    p_prep.add_argument("project", help="项目目录，如 projects/my_video")
    p_prep.add_argument("--srt", default=None, help="可选：直接导入剪映/人工校对好的 .srt 字幕文件（自动跳过 Whisper 与静音切除，保真人工气口与零错别字）")
    p_prep.add_argument("--no-srt", action="store_true", help="即使项目目录存在 input.srt 也忽略，强制跑本地 Whisper ASR")
    p_prep.add_argument("--srt-max-chars", type=int, default=0, help="可选：导入 SRT 时超过指定有效字数自动断句拆分（默认 0 保留剪映原断句）")
    p_prep.add_argument("--force-cut", action="store_true", help="配合 --srt 强行再切静音（一般不建议，会改变原片时间轴）")
    p_prep.add_argument("--no-cut", action="store_true", help="跳过静音切除，直接复制 input.mp4")
    p_prep.add_argument("--noise-db", default="-35dB", help="静音检测阈值，默认 -35dB")
    p_prep.add_argument("--model", default="small", help="faster-whisper 模型尺寸，默认 small")
    p_prep.add_argument("--hotwords", default=None, help="逗号分隔的专有名词热词，如 'Muse,BOSS直聘,Antigravity'（也会自动读取项目 hotwords.txt）")
    p_prep.add_argument("--no-denoise-asr", action="store_true", help="关闭 ASR 转写前的轻量滤波降噪")
    p_prep.add_argument("--no-face-detect", action="store_true", help="跳过多帧自动人脸构图定位")
    p_prep.set_defaults(func=cmd_prep)

    p_tts = sub.add_parser("tts", help="火山方舟 Doubao Seed Audio 1.5 高拟真纯人声配音与项目分镜无缝重配")
    tts_sub = p_tts.add_subparsers(dest="tts_action", required=True)

    p_tts_voices = tts_sub.add_parser("voices", help="列出预置 2.0 精品音色与口播风格档位")
    p_tts_voices.add_argument("--json", action="store_true", help="输出原始 JSON")
    p_tts_voices.set_defaults(func=cmd_tts)

    p_tts_gen = tts_sub.add_parser("generate", help="整段生成 44.1kHz 无损纯人声干声 + 原生 SRT 字幕，并自动同步基准视频与分镜时间轴")
    p_tts_gen.add_argument("project", help="项目目录，如 projects/viral_500_views")
    p_tts_gen.add_argument("--text", default=None, help="直接传入完整口播文案（不传时自动读取项目既有逐字稿/字幕）")
    p_tts_gen.add_argument("--script", default=None, help="口播脚本文本路径（.txt / .md）")
    p_tts_gen.add_argument("--voice", default="yunzhou", help="音色别名 (yunzhou/xiaotian/vivi/xiaohe/tim/dacey) 或 speaker://... / 参考音频 URL")
    p_tts_gen.add_argument("--style", default="blogger_sharp", choices=list(VOICE_STYLE_PRESETS.keys()), help="内置口播导演风格，默认 blogger_sharp")
    p_tts_gen.add_argument("--prompt", default=None, help="自定义自然语言声线与表演提示词（自动追加禁 BGM/音效约束）")
    p_tts_gen.add_argument("--rate", type=int, default=0, help="语速调节 (-50 到 100)，默认 0")
    p_tts_gen.add_argument("--loudness", type=int, default=0, help="音量调节 (-50 到 100)，默认 0")
    p_tts_gen.add_argument("--pitch", type=int, default=0, help="音高调节 (-12 到 12)，默认 0")
    p_tts_gen.add_argument("--max-chars", type=int, default=16, help="单行字幕最大字数（用于自动拆行），默认 16，填 0 保留原生断句")
    p_tts_gen.add_argument("--aspect", default=None, choices=["16:9", "9:16"], help="纯配音占位画布比例，默认读取分镜配置")
    p_tts_gen.add_argument("--no-presenter", action="store_true", help="强制按纯配音无出镜模式封装基准视频")
    p_tts_gen.add_argument("--no-sync-storyboard", action="store_true", help="不自动重映射已有 storyboard.json 的时间轴")
    p_tts_gen.add_argument("--no-backup", action="store_true", help="跳过替换前的旧配音与成片备份")
    p_tts_gen.set_defaults(func=cmd_tts)

    p_brief = sub.add_parser("brief", help="紧凑单屏速览项目规格、人脸、候选素材（并生成 assets_sheet.jpg）与带时间码精简字幕")
    p_brief.add_argument("project", help="项目目录，如 projects/my_video")
    p_brief.add_argument("--no-match-slots", action="store_true", help="不打印 content_match_plan 槽位建议")
    p_brief.set_defaults(func=cmd_brief)

    p_scaf = sub.add_parser("scaffold", help="一键生成合规三层混合制 storyboard.json 底稿（含 _needs_polish 精修门禁）并输出所选原语精确 Schema")
    p_scaf.add_argument("project", help="项目目录，如 projects/my_video")
    p_scaf.add_argument("--aesthetic", default="saas_violet", help="美学母版，默认 saas_violet")
    p_scaf.add_argument("--aspect", default="16:9", choices=["16:9", "9:16"], help="画幅比例，默认 16:9")
    p_scaf.add_argument("--pacing", default="curated", choices=["curated", "rich", "ultra"], help="节奏与音效密度，默认 curated")
    p_scaf.add_argument("--editing-style", default=None, choices=["xiaolin", "hetongxue", "mediastorm", "koubo_pip"], help="可选：剪辑导演风格（hetongxue/mediastorm 高清实拍允许裸全屏不加画框）")
    p_scaf.add_argument("--single-polarity", action="store_true", help="保持全片统一明暗基调，不自动安排明暗切换")
    p_scaf.add_argument("--brand", default="", help="可选：品牌印记文案")
    p_scaf.add_argument("--profile", default=None, help="可选：挂载创作者个人指纹档案 ID（未传时自动读取已激活默认指纹）")
    p_scaf.add_argument("--no-profile", action="store_true", help="显式禁用已激活的默认个人指纹")
    p_scaf.add_argument("--motion-boost", default="standard", choices=["standard", "engaging", "high"], help="注意力动效配合档位：standard=标准克制，engaging=三层混合制前提下多加动效配合吸睛，high=高冲击")
    p_scaf.add_argument("--no-presenter", action="store_true", help="纯配音混剪模式（不露脸）")
    p_scaf.add_argument("--overwrite", action="store_true", help="允许覆盖已存在的 storyboard.json")
    p_scaf.add_argument("--no-schema", action="store_true", help="生成后不顺带打印所选原语的参数 Schema")
    p_scaf.set_defaults(func=cmd_scaffold)

    p_ld = sub.add_parser("lookdev", help="前置风格定调：用真实出镜帧与真实文案 3 秒渲染多套风格预演图，支持内置/影像史/混搭/对标反推")
    p_ld.add_argument("project", help="项目目录，如 projects/my_video")
    p_ld.add_argument("--styles", default=None, help="逗号分隔候选风格（支持内置8套/私人风/48套影像史fh_*或all；省略时自动智能组合白紫主力+高定内置+影像史+基因混搭共6套）")
    p_ld.add_argument("--preset-only", action="store_true", help="未指定 --styles 时使用固定内置 6 套高定皮肤，不做智能影像史与混搭推荐")
    p_ld.add_argument("--aspect", default=None, choices=["16:9", "9:16"], help="指定预演画幅（默认 16:9 横屏，按需 9:16 竖屏）")
    p_ld.add_argument("--ref", default=None, help="可选：对标参考视频或截图路径，自动抽帧提取明暗基调与主强调色并生成复刻预演方案")
    p_ld.add_argument("--save-style", default=None, help="配合 --ref 将提取到的对标配色永久入库为私人风格 ID")
    p_ld.add_argument("--style-label", default=None, help="配合 --save-style 指定私人风格中文名")
    p_ld.add_argument("--remix-from", default=None, help="逗号分隔 2-5 套基础/影像史/私人风格，直接基因混搭裂变并渲染对比预演图")
    p_ld.add_argument("--remix-count", type=int, default=4, help="配合 --remix-from 渲染的混搭候选数（2-8），默认 4")
    p_ld.add_argument("--profile", default=None, help="可选：在风格预演上叠加创作者个人指纹档案（未传时自动读取已激活默认指纹）")
    p_ld.add_argument("--no-profile", action="store_true", help="显式禁用已激活的默认个人指纹")
    p_ld.add_argument("--brand", default=None, help="可选：自定义品牌印记文案")
    p_ld.add_argument("--text", default=None, help="可选：未运行 prep 时直接传入几句真实文案用于预演")
    p_ld.set_defaults(func=cmd_lookdev)

    p_plan = sub.add_parser("plan", help="生成可供用户逐镜审阅与点菜修改的可读分镜确认表 storyboard_plan.md")
    p_plan.add_argument("project", help="项目目录，如 projects/my_video")
    p_plan.add_argument("--pacing", default="curated", choices=["curated", "rich", "ultra"], help="草拟分镜时的节奏档位，默认 curated")
    p_plan.add_argument("--aesthetic", default=None, help="标注推荐美学母版")
    p_plan.add_argument("--aspect", default=None, choices=["16:9", "9:16"], help="标注目标画幅")
    p_plan.set_defaults(func=cmd_plan)

    p_ep = sub.add_parser("editplan", help="口播剪辑决策引擎（融合 kelip-edit）：录前估时、挂词精确帧解析、粗剪接缝核查与头部作者节奏对标")
    ep_sub = p_ep.add_subparsers(dest="editplan_action", required=True)

    p_ep_est = ep_sub.add_parser("estimate", help="录前按口播稿与语速（默认 5.35 字/秒）估算逐字时间轴，提前规划剪辑密度与素材清单")
    p_ep_est.add_argument("script", help="口播稿路径（.md / .txt）")
    p_ep_est.add_argument("--out", default=None, help="输出 JSON 路径（省略则打印到标准输出）")
    p_ep_est.add_argument("--from", dest="start_text", default=None, help="从稿件中该段文字起算")
    p_ep_est.add_argument("--to", dest="stop_text", default=None, help="到稿件中该段文字结束")
    p_ep_est.add_argument("--cps", type=float, default=5.35, help="每秒有效字数（默认 5.35）")
    p_ep_est.add_argument("--adlib", type=float, default=1.0, help="实录口语扩写拉伸倍率（如 1.18）")
    p_ep_est.set_defaults(func=cmd_editplan)

    p_ep_res = ep_sub.add_parser("resolve", help="把挂在口播原话上的 edit_plan.json 解析成精确帧号、吸进停顿并核查接缝/停留/why")
    p_ep_res.add_argument("project", help="项目目录，如 projects/my_video")
    p_ep_res.add_argument("--plan", default=None, help="剪辑计划路径，默认 <project>/edit_plan.json")
    p_ep_res.add_argument("--words", default=None, help="逐字时间路径，默认自动读取项目 transcript.json / words_estimated.json / subtitles.json")
    p_ep_res.add_argument("--voice", default=None, help="人声音频/视频路径（用于能量门限纠偏与停顿检测），默认自动读取项目 cut.mp4")
    p_ep_res.add_argument("--script", default=None, help="可选：原始口播稿（用于更准确分句）")
    p_ep_res.add_argument("--edl", default=None, help="可选：外部 edl.json（未指定时自动读取项目 roughcut_plan.json / cut_report.json 接缝）")
    p_ep_res.add_argument("--start", type=float, default=None, help="仅规划此起始秒数之后")
    p_ep_res.add_argument("--end", type=float, default=None, help="仅规划此结束秒数之前")
    p_ep_res.add_argument("--out", default=None, help="输出 resolved JSON 路径")
    p_ep_res.add_argument("--md", default=None, help="输出可读审片 Markdown 路径")
    p_ep_res.add_argument("--skip-missing", action="store_true", help="跳过未命中口播的事件而不中断")
    p_ep_res.add_argument("--estimated", action="store_true", help="标记当前使用录前估算时间轴")
    p_ep_res.set_defaults(func=cmd_editplan)

    p_ep_chk = ep_sub.add_parser("check", help="对照 xiaolin / hetongxue / mediastorm / koubo_pip 头部基准体检剪辑计划或 storyboard.json")
    p_ep_chk.add_argument("target", help="项目目录、edit_plan.resolved.json 或 storyboard.json 路径")
    p_ep_chk.add_argument("--style", default=None, help="覆盖对照风格（xiaolin / hetongxue / mediastorm / koubo_pip / kelip）")
    p_ep_chk.add_argument("--json", action="store_true", help="输出结构化 JSON")
    p_ep_chk.set_defaults(func=cmd_editplan)

    p_ep_g = ep_sub.add_parser("guide", help="按句子语义、原语族或节奏预设低耗速查头部数据与 Auto-AiVidio 落地招式")
    p_ep_g.add_argument("--sentence", default=None, help="逗号分隔的句子语义关键词，如 '数据,转折,对比'")
    p_ep_g.add_argument("--prim", default=None, help="逗号分隔的原语族或手法词，如 'CUT,CAM,GFX'")
    p_ep_g.add_argument("--style", default=None, help="节奏预设名称（xiaolin / hetongxue / mediastorm / koubo_pip / all）")
    p_ep_g.set_defaults(func=cmd_editplan)

    p_studio = sub.add_parser("studio", help="启动本地浏览器可视化微调工作台（在线调字幕位置/字号/错字、元素缩放、动效时长并一键导出成片与三路音轨）")
    p_studio.add_argument("project", help="项目目录，如 projects/my_video")
    p_studio.add_argument("--host", default="127.0.0.1", help="监听地址，默认仅本机 127.0.0.1")
    p_studio.add_argument("--port", type=int, default=8765, help="端口，默认 8765（占用时自动换空闲端口）")
    p_studio.add_argument("--no-open", action="store_true", help="仅启动服务，不自动打开系统浏览器")
    p_studio.set_defaults(func=cmd_studio)

    p_rc = sub.add_parser("roughcut", help="基于 ASR 词级时间戳自动分析/切除口癖、NG 重录句与长气口，并同步重算字幕时间轴")
    p_rc.add_argument("project", help="项目目录，如 projects/my_video")
    p_rc.add_argument("--apply", action="store_true", help="按 roughcut_plan.json 执行重剪（自动备份 cut_raw.mp4）")
    p_rc.add_argument("--restore", action="store_true", help="从 cut_raw.mp4 一键恢复粗剪前的原片与字幕")
    p_rc.add_argument("--max-pause", type=float, default=0.50, help="触发裁切的句间最大气口停顿秒数，默认 0.50（设为 0 关闭）")
    p_rc.add_argument("--no-fillers", action="store_true", help="不切除口癖填充词")
    p_rc.add_argument("--no-retakes", action="store_true", help="不切除 NG 卡壳重复句")
    p_rc.set_defaults(func=cmd_roughcut)

    p_stills = sub.add_parser("stills", help="渲染指定时间点的合成静帧用于审片")
    p_stills.add_argument("project", help="项目目录，如 projects/my_video")
    p_stills.add_argument("--times", required=True, help="逗号分隔的时间点列表（秒）")
    p_stills.add_argument("--no-cache", action="store_true", help="禁用静态图形帧缓存")
    p_stills.set_defaults(func=cmd_stills)

    p_render = sub.add_parser("render", help="渲染输出 1920x1080 30fps 成片 MP4（含 B-roll、BGM 与动效配音）")
    p_render.add_argument("project", help="项目目录，如 projects/my_video")
    p_render.add_argument("--no-cache", action="store_true", help="禁用静态图形帧缓存")
    p_render.add_argument("--with-draft", action="store_true", help="渲染后自动同步生成剪映草稿")
    p_render.add_argument("--draft-name", default=None, help="自定义剪映草稿名称")
    p_render.add_argument("--autofill-sfx", action="store_true", help="渲染前自动解析 storyboard.json 中的 sfx_query / search: 并补齐缺失实录音效")
    p_render.add_argument("--verify", action="store_true", help="渲染后自动执行 8 维 QA 验收并生成审片接触表")
    p_render.add_argument("--approved", action="store_true", help="确认已向用户展示方案与 contact_sheet.jpg 并获用户明确批准")
    p_render.add_argument("--skip-gate", action="store_true", help="仅当用户原话明确要求跳过确认直出时使用")
    p_render.set_defaults(func=cmd_render)

    p_draft = sub.add_parser("draft", help="基于现有分镜导出剪映专业版可编辑多轨草稿（含独立 B-roll 轨）")
    p_draft.add_argument("project", help="项目目录，如 projects/my_video")
    p_draft.add_argument("--name", default=None, help="自定义剪映草稿名称，默认 koubo_<项目名>")
    p_draft.add_argument("--local-only", action="store_true", help="仅写入项目 output/jianying_draft，不复制到剪映目录")
    p_draft.set_defaults(func=cmd_draft)

    p_stock = sub.add_parser("stock", help="从本地素材池或免费无版权库检索下载 B-roll 图片/真视频/音效")
    p_stock.add_argument("project", help="项目目录，如 projects/my_video")
    p_stock.add_argument("--query", default="", help="检索关键词（建议英文以获更高命中率；或配合 --ytdlp-url 作输出名）")
    p_stock.add_argument("--kind", default="image", choices=["image", "video", "sfx"], help="素材类型")
    p_stock.add_argument("--count", type=int, default=4, help="下载候选数，默认 4")
    p_stock.add_argument("--provider", default=None, help="强制指定来源（local/pexels/pixabay/openverse/wikimedia/nasa/archive/kenney/freesound/mixkit）")
    p_stock.add_argument("--aggregate", action="store_true", help="跨多个可用源并发聚合拉满候选数量")
    p_stock.add_argument("--promote", action="store_true", help="将拉取到的合格外部素材自动去重入库至全局共享池 assets/broll_library")
    p_stock.add_argument("--local-first", action="store_true", help="优先检索本地共享池（默认外部拉新优先、本地按跨片冷却兜底）")
    p_stock.add_argument("--ytdlp-url", default=None, help="可选：使用本机 yt-dlp 拉取公开视频源")
    p_stock.add_argument("--start-sec", type=float, default=None, help="配合 --ytdlp-url 指定起始秒数")
    p_stock.add_argument("--end-sec", type=float, default=None, help="配合 --ytdlp-url 指定结束秒数")
    p_stock.set_defaults(func=cmd_stock)

    p_sfx = sub.add_parser("sfx", help="Sound Skill 多源动效音效检索、口碑筛选、声学包络质检与并发下载（Kenney/Freesound/Mixkit/Pixabay）")
    sfx_sub = p_sfx.add_subparsers(dest="sfx_action", required=True)

    p_sfx_src = sfx_sub.add_parser("sources", help="查看多源音效库搜索优先级配置与 36 槽位实录覆盖状态")
    p_sfx_src.add_argument("--json", action="store_true", help="输出原始 JSON")
    p_sfx_src.set_defaults(func=cmd_sfx)

    p_sfx_search = sfx_sub.add_parser("search", help="按优先级跨源检索动效音效（融合 vibe-motion/sound 下载量/评分/描述/许可筛选）")
    p_sfx_search.add_argument("query", help="检索关键词（推荐英文，如 'soft whoosh'、'paper slide'、'ui click'）")
    p_sfx_search.add_argument("--sources", default=None, help="覆盖搜索优先级，逗号分隔（如 freesound,mixkit 或 kenney,freesound,mixkit,pixabay）")
    p_sfx_search.add_argument("--external", action="store_true", help="跳过本地 Kenney 包，仅检索外部音效库")
    p_sfx_search.add_argument("--license", default="by", choices=["cc0", "by", "any"], help="许可过滤：cc0=仅CC0，by=CC0+署名(默认)，any=不限")
    p_sfx_search.add_argument("--sort", default="relevance", choices=["relevance", "downloads", "rating", "short"], help="Freesound 排序策略（默认 relevance 多页抓回按下载量重排）")
    p_sfx_search.add_argument("-n", "--limit", type=int, default=8, help="最多返回候选数，默认 8")
    p_sfx_search.add_argument("-p", "--page", type=int, default=1, help="Freesound 起始页，默认 1")
    p_sfx_search.add_argument("--pages", type=int, default=3, help="Freesound 并发抓取页数，默认 3")
    p_sfx_search.add_argument("--min-dur", type=float, default=None, help="最小时长秒数过滤")
    p_sfx_search.add_argument("--max-dur", type=float, default=None, help="最大时长秒数过滤（短动效建议 <= 1.5）")
    p_sfx_search.add_argument("--first-hit", action="store_true", help="高优先源命中足够候选后即停止后续低优先源")
    p_sfx_search.add_argument("--urls", action="store_true", help="打印试听/下载预览链接")
    p_sfx_search.add_argument("--json", action="store_true", help="输出原始 JSON")
    p_sfx_search.set_defaults(func=cmd_sfx)

    p_sfx_match = sfx_sub.add_parser("match", help="按中文动效描述或 36 类内置槽位名自动转英文关键词并搜索最佳实录音效")
    p_sfx_match.add_argument("cue", help="动效描述或槽位名（如 '卡片飞入 0.3秒'、'camera_shutter'、'印章盖落'）")
    p_sfx_match.add_argument("--sources", default=None, help="覆盖搜索优先级（如 kenney,freesound,mixkit）")
    p_sfx_match.add_argument("--external", action="store_true", help="仅搜索外部音效库（适合升级合成槽位）")
    p_sfx_match.add_argument("--license", default="by", choices=["cc0", "by", "any"], help="许可过滤，默认 by")
    p_sfx_match.add_argument("--sort", default="relevance", choices=["relevance", "downloads", "rating", "short"], help="排序方式")
    p_sfx_match.add_argument("-n", "--limit", type=int, default=8, help="最多返回候选数，默认 8")
    p_sfx_match.add_argument("--pages", type=int, default=3, help="Freesound 并发抓取页数")
    p_sfx_match.add_argument("--min-dur", type=float, default=None, help="最小时长过滤")
    p_sfx_match.add_argument("--max-dur", type=float, default=None, help="覆盖自动推荐的最大时长过滤")
    p_sfx_match.add_argument("--urls", action="store_true", help="打印试听链接")
    p_sfx_match.add_argument("--json", action="store_true", help="输出原始 JSON")
    p_sfx_match.set_defaults(func=cmd_sfx)

    p_sfx_get = sfx_sub.add_parser("get", help="并发下载指定 key（fs:<id> / mk:<id> / kn:<slot>），默认去静音标准化为 48kHz WAV 并登记版权")
    p_sfx_get.add_argument("target", help="目标目录或项目目录（传入项目目录时自动落盘至 <project>/assets/sfx/）")
    p_sfx_get.add_argument("keys", nargs="+", help="一个或多个候选 key（如 fs:71852 mk:1492 kn:whoosh_cut）")
    p_sfx_get.add_argument("--raw", action="store_true", help="保留原始下载音频不转码（默认标准化为 48kHz WAV）")
    p_sfx_get.add_argument("--no-trim", action="store_true", help="标准化时不自动裁剪前导/尾端死静音")
    p_sfx_get.add_argument("--max-dur", type=float, default=None, help="标准化时截断最大时长（秒）")
    p_sfx_get.add_argument("--promote-slot", default=None, help="将单条下载音效同时升级为全局实录槽位 assets/audio/custom/<slot>.wav 并更新 sfx_manifest.json")
    p_sfx_get.add_argument("--json", action="store_true", help="输出原始 JSON")
    p_sfx_get.set_defaults(func=cmd_sfx)

    p_sfx_ins = sfx_sub.add_parser("inspect", help="声学质检本地音效的时长、前导静音、峰值时刻、尾音长度与 12 格能量包络")
    p_sfx_ins.add_argument("files", nargs="+", help="待检测的本地音频文件路径")
    p_sfx_ins.add_argument("--json", action="store_true", help="输出原始 JSON")
    p_sfx_ins.set_defaults(func=cmd_sfx)

    p_sfx_auto = sfx_sub.add_parser("autofill", help="自动扫描项目分镜/匹配方案中的 sfx_query 与关键槽位，联网检索质检并绑定至 projects/<name>/assets/sfx/")
    p_sfx_auto.add_argument("project", help="项目目录，如 projects/my_video")
    p_sfx_auto.add_argument("--sources", default=None, help="覆盖搜索优先级（如 freesound,mixkit 或 kenney,freesound,mixkit）")
    p_sfx_auto.add_argument("--license", default="cc0", choices=["cc0", "by"], help="商用许可门槛：cc0=仅免署名(默认)，by=允许 CC-BY")
    p_sfx_auto.add_argument("--bespoke", action="store_true", help="即使全局 36 槽位已全部实录，也额外从 Freesound/Mixkit 为本项目定制专属差异化实录")
    p_sfx_auto.add_argument("--max-clips", type=int, default=6, help="单次最多自动下载的音效数，默认 6")
    p_sfx_auto.add_argument("--no-bind", action="store_true", help="仅下载到 assets/sfx/，不自动回写 storyboard.json")
    p_sfx_auto.add_argument("--dry-run", action="store_true", help="仅检索规划候选，不下载也不修改分镜")
    p_sfx_auto.add_argument("--json", action="store_true", help="输出原始 JSON")
    p_sfx_auto.set_defaults(func=cmd_sfx)

    p_cap = sub.add_parser("capture", help="使用 Playwright 按 2× DPI 实拍真实网页证据（支持直接给 URL 或给主题词自动查百科）")
    p_cap.add_argument("project", help="项目目录，如 projects/my_video")
    p_cap.add_argument("--url", default="", help="目标网页 URL（支持 http(s):// 或 file://）")
    p_cap.add_argument("--topic", default="", help="可选：免 URL 直接按口播概念/实体词自动检索百科词条并高亮实拍")
    p_cap.add_argument("--name", default="receipt", help="输出文件名（不含后缀）")
    p_cap.add_argument("--selector", default=None, help="可选：精准截取指定 CSS 选择器元素")
    p_cap.add_argument("--highlight", default=None, help="可选：高亮框选页面内关键段落/数字的 CSS 选择器")
    p_cap.add_argument("--width", type=int, default=1280, help="逻辑视口宽度（2× 输出即 2560），默认 1280")
    p_cap.add_argument("--height", type=int, default=720, help="逻辑视口高度（2× 输出即 1440），默认 720")
    p_cap.add_argument("--scale", type=float, default=2.0, help="device_scale_factor，默认 2.0")
    p_cap.add_argument("--scroll-y", type=int, default=0, help="截图前纵向滚动像素")
    p_cap.add_argument("--full-page", action="store_true", help="截取整个长网页（可用于后续多镜裁切）")
    p_cap.add_argument("--wait-ms", type=int, default=1200, help="页面渲染稳定等待毫秒数，默认 1200")
    p_cap.set_defaults(func=cmd_capture)

    p_match = sub.add_parser("match", help="按逐字稿内容语义优先匹配自有素材与全量高定舞台原语（默认克制外部截图与网抓空镜）")
    p_match.add_argument("project", help="项目目录，如 projects/my_video")
    p_match.add_argument("--own-dir", default=None, help="可选：导入自有实拍/录屏素材所在文件夹（自动排除出镜口播原片）")
    p_match.add_argument("--pacing", default="rich", choices=["rich", "ultra", "curated"], help="剪辑与特效密度档位：rich=丰沛快节奏，ultra=极致拉满")
    p_match.add_argument("--external-stock", action="store_true", help="按需开启外网免费素材库并发补充（默认关闭，坚持自有素材优先）")
    p_match.add_argument("--with-receipts", action="store_true", help="按需少量实拍网页证据（默认关闭，防止维基百科整页截图刷屏）")
    p_match.add_argument("--per-query", type=int, default=3, help="每组语义关键词拉取的候选数，默认 3")
    p_match.add_argument("--max-video-themes", type=int, default=4, help="单片最多并发检索的视频语义主题组数，默认 4")
    p_match.add_argument("--max-image-themes", type=int, default=4, help="单片最多并发检索的图片语义主题组数，默认 4")
    p_match.add_argument("--max-receipts", type=int, default=1, help="按需网页证据上限，默认 1")
    p_match.add_argument("--no-promote", action="store_true", help="跳过自动沉淀至全局共享素材池")
    p_match.add_argument("--autofill-sfx", action="store_true", help="匹配完成后同步从 Freesound/Mixkit 为本项目自动拉取专属差异化实录音效至 assets/sfx/")
    p_match.add_argument("--text", default=None, help="可选：在尚未运行 prep 时直接传入一段口播文案做匹配测试")
    p_match.set_defaults(func=cmd_match)

    p_cat = sub.add_parser("catalog", help="查看全量内置舞台特效原语、微音效、多源渠道与共享池库存")
    p_cat.add_argument("--count", action="store_true", help="仅打印当前内置舞台原语实时总数（整数）")
    p_cat.add_argument("--recommend", default=None, help="按一句口播文案在全部 64 套动效中平等打分推荐首选与备选")
    p_cat.add_argument("--recommend-script", default=None, help="传入 script.md/.txt 或 subtitles.json 整稿逐句去重推荐动效")
    p_cat.add_argument("--project", default=None, help="配合 --recommend / --recommend-script 指定项目名（用于排除本项目账本并生成区分种子）")
    p_cat.add_argument("--exclude", default=None, help="配合 --recommend 按逗号分隔排除本片已选动效 ID")
    p_cat.add_argument("--seed-key", default=None, help="配合 --recommend 指定确定性打散种子，打破同分平局")
    p_cat.add_argument("--aspect", default="16:9", choices=["16:9", "9:16"], help="配合 --recommend 指定目标画幅，默认 16:9")
    p_cat.add_argument("--motion-boost", default="standard", choices=["standard", "engaging", "high"], help="配合 --recommend 指定动效吸睛档位")
    p_cat.add_argument("--top-k", type=int, default=5, help="配合 --recommend 返回候选数量，默认 5")
    p_cat.add_argument("--backfill-ledgers", action="store_true", help="扫描所有历史项目 storyboard.json 一次性回填动效+素材双跨片防复用账本")
    p_cat.add_argument("--seed", action="store_true", help="顺便将工作区历史项目中的实拍素材沉淀入库至 assets/broll_library")
    p_cat.add_argument("--verbose", action="store_true", help="打印全部特效与音效明细表")
    p_cat.add_argument("--schema", default=None, help="按逗号分隔打印指定内置原语的精确 data 字段与嵌套结构（填 all 打印全部内置原语）")
    p_cat.set_defaults(func=cmd_catalog)

    p_atlas = sub.add_parser("atlas", help="生成离线可交互「双引擎视觉参考图鉴看板」HTML（风格/混搭/64白模动效/264专业词典/影像史/个人指纹）")
    p_atlas.add_argument("--out", default=None, help="自定义输出 HTML 路径，默认 output/visual_atlas.html")
    p_atlas.add_argument("--open", action="store_true", help="生成后自动在默认浏览器中打开")
    p_atlas.set_defaults(func=cmd_atlas)

    p_style = sub.add_parser("style", help="管理私人视觉风格库：收藏对标风格、基因两两混搭裂变、导入外部风格清单、检索专业运镜与影像史词典")
    st_sub = p_style.add_subparsers(dest="style_action", required=True)

    p_st_list = st_sub.add_parser("list", help="列出全部内置 10 套 + 私人收藏/混搭风格（可选展开 48 套可直出影像史）")
    p_st_list.add_argument("--film-history", action="store_true", help="同时列出全部 48 套实时可编译影像艺术史皮肤")
    p_st_list.set_defaults(func=cmd_style)

    p_st_cmp = st_sub.add_parser("compile", help="将任意影像艺术史风格 ID（如 fh_19_wong_kar_wai）实时编译为 WCAG 双极性主题并检查色卡")
    p_st_cmp.add_argument("style_id", help="影像艺术史风格 ID，如 fh_19_wong_kar_wai")
    p_st_cmp.add_argument("--save", action="store_true", help="同时另存一份到私人风格库 custom_styles/")
    p_st_cmp.set_defaults(func=cmd_style)

    p_st_ref = st_sub.add_parser("save-ref", help="从爆款参考截图或视频自动反推配色、校正对比度并永久入库到私人风格库")
    p_st_ref.add_argument("ref", help="参考截图或视频路径")
    p_st_ref.add_argument("--id", default=None, help="风格唯一 ID（英文/下划线）")
    p_st_ref.add_argument("--label", default=None, help="风格中文名")
    p_st_ref.add_argument("--base", default=None, help="可选：指定继承的基础内置主题")
    p_st_ref.add_argument("--surface-light", default=None, help="可选：指定亮底画布材质")
    p_st_ref.add_argument("--surface-dark", default=None, help="可选：指定暗底画布材质")
    p_st_ref.add_argument("--notes", default="", help="风格说明备注")
    p_st_ref.set_defaults(func=cmd_style)

    p_st_mix = st_sub.add_parser("remix", help="对 2-5 套基础风格进行 5 轴视觉基因两两混搭裂变（自动过 WCAG 对比度守护）")
    p_st_mix.add_argument("--from", dest="sources", required=True, help="逗号分隔的基础风格 ID，如 saas_violet,archival_paper,midnight_blueprint")
    p_st_mix.add_argument("--count", type=int, default=6, help="裂变生成数量，默认 6")
    p_st_mix.add_argument("--seed", default="remix", help="确定性随机种子")
    p_st_mix.add_argument("--profile", default=None, help="可选：叠加创作者个人指纹")
    p_st_mix.add_argument("--save", action="store_true", help="将裂变结果一并保存到私人风格库")
    p_st_mix.set_defaults(func=cmd_style)

    p_st_imp = st_sub.add_parser("import", help="批量导入外部视觉风格清单（JSON 或 CSV）到影像艺术史扩展参考库")
    p_st_imp.add_argument("file", help="JSON 或 CSV 文件路径")
    p_st_imp.set_defaults(func=cmd_style)

    p_st_mp = st_sub.add_parser("motion-prompt", help="检索 MIT 开源 Motion Prompt 264 项运镜/光影/物理动效中文词典")
    p_st_mp.add_argument("--query", default="", help="搜索编号（如 #032）、中文名或英文词")
    p_st_mp.add_argument("--pack", default="", help="限定分类（motion/camera/photo/motion2/camera2/artstyle/diagram/ui/lp/lp2/lp3）")
    p_st_mp.add_argument("--bridged", action="store_true", help="仅显示已内置 2D/3D 引擎代码积木的条目")
    p_st_mp.add_argument("--limit", type=int, default=20, help="最多返回条数")
    p_st_mp.set_defaults(func=cmd_style)

    p_st_fh = st_sub.add_parser("film-history", help="检索跨越 200 年的影像艺术史与当代视觉风格提示词库")
    p_st_fh.add_argument("--query", default="", help="搜索年代、流派、胶片或光学关键词")
    p_st_fh.add_argument("--era", default="", help="限定年代分类")
    p_st_fh.add_argument("--limit", type=int, default=20, help="最多返回条数")
    p_st_fh.set_defaults(func=cmd_style)

    p_prof = sub.add_parser("profile", help="管理创作者个人指纹档案（专属品牌、色域、IP 形象、节奏偏好与注意力动效增强档位）")
    pf_sub = p_prof.add_subparsers(dest="profile_action", required=True)

    p_pf_list = pf_sub.add_parser("list", help="列出全部个人指纹档案")
    p_pf_list.set_defaults(func=cmd_profile)

    p_pf_act = pf_sub.add_parser("activate", help="设置或清除全局默认激活的创作者个人指纹（传入 none 清除）")
    p_pf_act.add_argument("id", help="档案 ID（如 default_engaging）或 none")
    p_pf_act.set_defaults(func=cmd_profile)

    p_pf_show = pf_sub.add_parser("show", help="查看指定个人指纹档案详情")
    p_pf_show.add_argument("id", help="档案 ID")
    p_pf_show.set_defaults(func=cmd_profile)

    p_pf_save = pf_sub.add_parser("save", help="创建或更新创作者个人指纹档案")
    p_pf_save.add_argument("id", help="档案 ID，如 yousir_tech")
    p_pf_save.add_argument("--name", default=None, help="档案中文名")
    p_pf_save.add_argument("--brand", default=None, help="频道/品牌名")
    p_pf_save.add_argument("--aesthetic", default=None, help="基础视觉风格 ID（支持内置 10 套或私人收藏风）")
    p_pf_save.add_argument("--accent-light", default=None, help="亮场专属主强调色（如 #2563EB）")
    p_pf_save.add_argument("--accent-dark", default=None, help="暗场专属主强调色（如 #38BDF8）")
    p_pf_save.add_argument("--editing-style", default=None, choices=["xiaolin", "hetongxue", "mediastorm", "koubo_pip"], help="默认剪辑节奏基准")
    p_pf_save.add_argument("--motion-boost", default=None, choices=["standard", "engaging", "high"], help="注意力动效配合档位")
    p_pf_save.add_argument("--subtitle-style", default=None, choices=["capsule_dark", "capsule_light", "minimal_low"], help="偏好字幕样式")
    p_pf_save.add_argument("--ip-character", default=None, help="IP 虚拟角色透明 PNG 路径")
    p_pf_save.add_argument("--outro-cta", default=None, help="常用结尾关注引导语")
    p_pf_save.add_argument("--signature-moves", default=None, help="逗号分隔的招牌动效/运镜编号（如 #001,#030,#032）")
    p_pf_save.add_argument("--notes", default=None, help="备注")
    p_pf_save.set_defaults(func=cmd_profile)

    p_ledger = sub.add_parser("ledger", help="生成/校验素材防复用台账 footage-ledger.json")
    p_ledger.add_argument("project", help="项目目录，如 projects/my_video")
    p_ledger.add_argument("--no-write", action="store_true", help="仅检查不写盘")
    p_ledger.add_argument("--strict", action="store_true", help="发现复用或缺失时返回非零退出码")
    p_ledger.set_defaults(func=cmd_ledger)

    p_sheet = sub.add_parser("sheet", help="生成全片审片接触表 contact_sheet.jpg 与 contact_sheet.html（及候选素材总览图）")
    p_sheet.add_argument("project", help="项目目录，如 projects/my_video")
    p_sheet.add_argument("--from-final", action="store_true", help="直接从成片 output/final.mp4 抽帧")
    p_sheet.add_argument("--hd", action="store_true", help="使用更高分辨率网格大图（默认紧凑清晰版以节省视觉 Token）")
    p_sheet.add_argument("--assets", action="store_true", help="同时生成候选素材总览审片图 output/assets_sheet.jpg")
    p_sheet.add_argument("--assets-only", action="store_true", help="仅生成候选素材总览审片图 output/assets_sheet.jpg")
    p_sheet.set_defaults(func=cmd_sheet)

    p_verify = sub.add_parser("verify", help="运行 8 维自动化质量验收门禁，输出 qa_report.json")
    p_verify.add_argument("project", help="项目目录，如 projects/my_video")
    p_verify.add_argument("--mode", default="full", choices=["plan", "full"], help="plan=渲染前预检，full=成片全量验收")
    p_verify.add_argument("--strict", action="store_true", help="不通过时以非零退出码阻断流水线")
    p_verify.add_argument("--verbose", action="store_true", help="展开打印全部通过项（默认仅打印提醒/阻断项以节省终端输出）")
    p_verify.set_defaults(func=cmd_verify)

    p_pre = sub.add_parser("preflight", help="一键串联 ledger + verify(plan) + sheet，将渲染前三检合并为单轮执行")
    p_pre.add_argument("project", help="项目目录，如 projects/my_video")
    p_pre.add_argument("--strict", action="store_true", help="台账违规或 QA 未通过时返回非零退出码（仍可先生成接触表便于定位）")
    p_pre.add_argument("--no-sheet", action="store_true", help="仅跑台账与 QA 预检，暂不渲染接触表")
    p_pre.add_argument("--hd-sheet", action="store_true", help="接触表使用高清尺寸而非紧凑版")
    p_pre.add_argument("--themes", default=None, help="逗号分隔的多主题列表，按每个主题渲染接触表到 output/theme_check/<theme>.jpg 并计算 Lab ΔE")
    p_pre.add_argument("--verbose", action="store_true", help="展开打印全部 QA 通过项")
    p_pre.set_defaults(func=cmd_preflight)

    p_c3d = sub.add_parser("cloud3d", help="云端 GPU (Colab T4/L4/A100 或扩展 SSH) Blender 4.2 Cycles 硬件光追 3D 渲染引擎")
    c3d_sub = p_c3d.add_subparsers(dest="cloud3d_action", required=True)

    p_c3d_st = c3d_sub.add_parser("status", help="查看云端 GPU 算力余额、活跃会话、本地代理与环境状态")
    p_c3d_st.add_argument("--proxy", default=None, help="可选：显式指定本地代理地址，如 http://127.0.0.1:7897")
    p_c3d_st.add_argument("--json", action="store_true", help="输出结构化 JSON")
    p_c3d_st.set_defaults(func=cmd_cloud3d)

    p_c3d_pr = c3d_sub.add_parser("presets", help="列出内置高定 Blender 4.2 Cycles 光追动态 3D 预设")
    p_c3d_pr.add_argument("--json", action="store_true", help="输出结构化 JSON")
    p_c3d_pr.set_defaults(func=cmd_cloud3d)

    p_c3d_stop = c3d_sub.add_parser("stop", help="一键停止并释放所有云端 Colab GPU 会话，防止白烧额度")
    p_c3d_stop.add_argument("--proxy", default=None, help="可选：显式指定本地代理地址")
    p_c3d_stop.set_defaults(func=cmd_cloud3d)

    for act_name, act_help in [
        ("preview", "云端渲染 3 个关键帧拼图与中帧原图供审片验收（几十秒低成本验证构图与材质）"),
        ("render", "获批后云端渲染完整 3D 光追动画并自动打包 MP4 / 透明通道 MOV 归档至 assets/own/"),
    ]:
        p_c3d_job = c3d_sub.add_parser(act_name, help=act_help)
        p_c3d_job.add_argument("project", help="项目目录，如 projects/my_video")
        p_c3d_job.add_argument("--shot", default="hero01", help="镜头标识名，默认 hero01")
        p_c3d_job.add_argument("--preset", default="obsidian_crystal_hud", help="内置 3D 预设 ID（与 --script 互斥）")
        p_c3d_job.add_argument("--script", default=None, help="可选：自定义 Blender Python 场景脚本路径")
        p_c3d_job.add_argument("--spec", default=None, help="可选：JSON 字符串或 JSON 文件路径，覆盖标题/数字/曲线/配色等参数")
        p_c3d_job.add_argument("--title", default=None, help="快捷覆盖主标题文案（支持中文思源黑体）")
        p_c3d_job.add_argument("--metric", default=None, help="快捷覆盖核心大数字，如 4.2 或 99.4")
        p_c3d_job.add_argument("--unit", default=None, help="快捷覆盖核心数字单位，如 倍 或 %%")
        p_c3d_job.add_argument("--aspect", default="16:9", choices=["16:9", "9:16"], help="画幅比例，默认 16:9")
        p_c3d_job.add_argument("--width", type=int, default=None, help="可选：自定义输出宽度")
        p_c3d_job.add_argument("--height", type=int, default=None, help="可选：自定义输出高度")
        p_c3d_job.add_argument("--fps", type=int, default=24, help="动画帧率，默认 24")
        p_c3d_job.add_argument("--duration", type=float, default=None, help="镜头时长（秒），默认按预设（2.5~3.0s）")
        p_c3d_job.add_argument("--samples", type=int, default=64, help="Cycles 光追采样数，默认 64（预览/动画兼顾速度与细腻）")
        p_c3d_job.add_argument("--transparent", action="store_true", help="开启透明底 Alpha 通道渲染（导出 ProRes 4444 .mov 叠于真人前后）")
        p_c3d_job.add_argument("--gpu", default="T4", choices=["T4", "L4", "A100", "H100"], help="Colab GPU 型号，默认 T4")
        p_c3d_job.add_argument("--session", default="koubo_blender3d", help="云端会话名，默认 koubo_blender3d")
        p_c3d_job.add_argument("--proxy", default=None, help="可选：显式指定本地代理地址")
        p_c3d_job.add_argument("--keep-session", action="store_true", help="完成后暂不关机（方便连续审片与紧接着渲染，记得用完执行 cloud3d stop）")
        p_c3d_job.add_argument("--clear-orphans", action="store_true", help="申请 GPU 被旧孤儿会话拦截时自动清理后重试")
        if act_name == "preview":
            p_c3d_job.add_argument("--frames", default=None, help="可选：逗号分隔自定义抽帧序号，如 1,36,72")
        else:
            p_c3d_job.add_argument("--approved", action="store_true", help="确认用户已验收预览拼图，允许执行整段动画渲染")
            p_c3d_job.add_argument("--skip-gate", action="store_true", help="仅在用户原话明确跳过预览确认时使用")
        p_c3d_job.set_defaults(func=cmd_cloud3d)

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
