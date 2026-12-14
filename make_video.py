"""AI 口播全自动自由画布创作引擎命令行入口：prep | tts | brief | roughcut | lookdev | editplan | plan | scaffold | match | stock | sfx | capture | catalog | cloud3d | ext | hub | ledger | stills | sheet | verify | preflight | studio | render | draft。"""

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

from koubo.acceptance_gate import run_acceptance_gate  # noqa: E402
from koubo.asr import import_srt_subtitles, transcribe_video  # noqa: E402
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
from koubo.component_hub import (  # noqa: E402
    ALL_SOURCES,
    CUSTOM_COMPONENT_KINDS,
    format_hub_inventory_report,
    format_hub_search_report,
    format_script_plan_report,
    get_hub_inventory,
    inspect_hub_item,
    plan_script_assets,
    promote_project_stage_plugin,
    register_component,
    remove_component,
    render_custom_component,
    search_hub,
)
from koubo.ext_engines import (  # noqa: E402
    format_external_engines_report,
    format_fredtalk_search_report,
    list_external_engines,
    render_external_html_clip,
    render_manim_clip,
    search_fredtalk_catalog,
)
from koubo.face import detect_video_face  # noqa: E402
from koubo.jianying import export_jianying_draft  # noqa: E402
from koubo.ledger import build_footage_ledger, sync_finished_videos_archive  # noqa: E402
from koubo.lexicon import (  # noqa: E402
    format_cinematic_item,
    format_code_style,
    format_film_style,
    format_motion_item,
    get_cinematic_item,
    get_code_style,
    get_film_style,
    get_lexicon_summary,
    get_motion_prompt,
    list_cinematic_categories,
    list_code_style_categories,
    list_eras,
    list_packs,
    search_cinematic,
    search_code_styles,
    search_film_styles,
    search_motion_prompts,
    suggest_for_speech,
)
from koubo.lookdev import extract_material_palette, render_concept_previews  # noqa: E402
from koubo.matcher import get_engine_capabilities, match_project_assets  # noqa: E402
from koubo.planner import build_storyboard_plan  # noqa: E402
from koubo.probe import probe_video  # noqa: E402
from koubo.qa import (  # noqa: E402
    generate_assets_sheet,
    generate_contact_sheet,
    export_motion_excerpt,
    run_qa_audit,
)
from koubo.receipts import capture_topic_receipt, capture_web_receipt  # noqa: E402
from koubo.roughcut import analyze_roughcut, apply_roughcut, restore_roughcut  # noqa: E402
from koubo.scaffold import generate_scaffold  # noqa: E402
from koubo.sfx import (  # noqa: E402
    autofill_project_sfx,
    fetch_sfx_keys,
    get_sfx_sources_status,
    inspect_sfx_audio,
    refresh_sfx_manifest_metrics,
    resolve_motion_cue_query,
    search_sfx,
)
from koubo.silence import cut_silences  # noqa: E402
from koubo.sound_pass import (  # noqa: E402
    apply_sound_pass,
    build_sound_brief,
    find_unresolved_sfx_queries,
    render_sound_preview,
)
from koubo.speech_sync import build_speech_skeleton, format_speech_skeleton_brief, locate_phrase_time  # noqa: E402
from koubo.stock import (  # noqa: E402
    backfill_broll_usage_ledger,
    fetch_public_clip_ytdlp,
    fetch_stock_assets,
    record_project_broll_usage,
    seed_local_library_from_workspace,
)
from koubo.studio import run_studio_server  # noqa: E402
from koubo.tts import ARK_PRESET_VOICES, VOICE_STYLE_PRESETS, generate_project_voiceover  # noqa: E402
from koubo.visual_script import (  # noqa: E402
    compile_visual_script,
    init_visual_script,
    render_visual_script_markdown,
    validate_visual_script,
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
    # 预处理完成后自动提取语音节奏骨架（词级时间戳/气口/重音峰），供导演画面稿与自由画布 ctx.cue 使用
    try:
        sk_res = build_speech_skeleton(proj)
        print(
            f"[prep] 语音骨架已生成 ({sk_res['summary']['line_count']} 句 / "
            f"{sk_res['summary']['word_count']} 词级时间戳 / "
            f"{sk_res['summary']['emphasis_peak_count']} 处重音峰): {sk_res['skeleton_path']}"
        )
    except Exception:
        pass


def cmd_lookdev(args: argparse.Namespace) -> None:
    proj = Path(args.project).resolve()
    raw_concepts = getattr(args, "concepts", None)
    if raw_concepts:
        concept_paths = [c.strip() for c in str(raw_concepts).split(",") if c.strip()]
        res = render_concept_previews(
            proj,
            concept_paths,
            aspect=args.aspect or "16:9",
            time_sec=float(getattr(args, "time_sec", 0.8) or 0.8),
        )
        print(
            f"[lookdev] 原创概念视觉方向对比图已生成 ({res['aspect']}, 共 {len(res['concepts'])} 套原创方案):\n"
            f"          对比预演图: {res['style_preview_jpg']}"
        )
        for c in res["concepts"]:
            print(f"  - {c['title']} -> {c['png']}")
        return

    report = extract_material_palette(proj)
    pres = report.get("presenter_color_profile")
    print(f"[lookdev] 已提取本片真实素材色温档案（零模板自由画布）: {report['manifest_path']}")
    if pres:
        sw = ", ".join(x["hex"] for x in pres.get("dominant_colors") or [])
        print(f"  • 出镜画面色温: {pres['warmth']} / {pres['luminance_mood']} | 主色: {sw}")
    print(f"  • 实拍素材采样: {len(report.get('material_samples') or [])} 份 | 字幕前句: {len(report.get('opening_copy_lines') or [])} 条")
    print("  • 下一步: AI 根据本片文案与素材主色自由设计 2-3 套原创概念 HTML，再加 --concepts a.html,b.html 渲染对比图。")


def cmd_plan(args: argparse.Namespace) -> None:
    proj = Path(args.project).resolve()
    res = build_storyboard_plan(
        proj,
        pacing=args.pacing,
        aesthetic=getattr(args, "art_direction", None),
        aspect=args.aspect,
        write=True,
    )
    print(
        f"[plan] 可读分镜策划表已生成 (来源={res['source_mode']}, 共 {res['shots_count']} 镜 / "
        f"{res['distinct_scenes']} 幕独立构图, 总时长 {res['total_duration']:.1f}s):\n"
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
    # 防劣质视频四道铁闸硬门禁（除非显式 --override-acceptance）
    if not getattr(args, "override_acceptance", False):
        acc_path = proj / "output" / "acceptance_audit.json"
        acc_data: dict[str, Any] | None = None
        if acc_path.is_file():
            try:
                acc_data = json.loads(acc_path.read_text(encoding="utf-8"))
            except Exception:
                acc_data = None
        if acc_data is None:
            print("[accept] 渲染前自动执行四道铁闸防劣质审核...")
            acc_data = run_acceptance_gate(proj, require_blind_review=not getattr(args, "skip_gate", False), write=True)
        g13_fails = sum(int((acc_data.get("gates") or {}).get(k, {}).get("fail_count", 0)) for k in ("gate1", "gate2", "gate3"))
        g4_status = str(((acc_data.get("gates") or {}).get("gate4") or {}).get("status") or "fail")
        if g13_fails > 0 or (not getattr(args, "skip_gate", False) and g4_status != "pass"):
            print(
                "[ANTI-SLOP BLOCKED] 防劣质视频四道铁闸未通过，拒绝渲染出片！\n"
                f"  验收报告: {proj / 'output' / 'acceptance_report.md'}\n"
                f"  阻断原因 ({len(acc_data.get('blocking_reasons') or [])} 项):",
                file=sys.stderr,
            )
            for reason in (acc_data.get("blocking_reasons") or [])[:8]:
                print(f"    ✗ {reason}", file=sys.stderr)
            print(
                f"  请按报告整改并完成独立盲审后重跑: python make_video.py accept {args.project} --strict",
                file=sys.stderr,
            )
            sys.exit(2)
        # 同步核查实拍空镜三道硬红线（占比 + 段数 + 最大空窗期），禁止跳过 preflight 绕过实拍硬门槛
        qa_plan = run_qa_audit(proj, mode="plan", strict=False)
        broll_hard_ids = {"broll_presence", "real_video_broll_ratio", "broll_segment_count", "broll_max_drought_gap"}
        broll_blocks = [c for c in (qa_plan.get("checks") or []) if c.get("id") in broll_hard_ids and c.get("severity") == "fail"]
        if broll_blocks:
            print(
                "[BROLL GATE BLOCKED] 实拍空镜硬红线未达标，拒绝渲染出片！",
                file=sys.stderr,
            )
            for bc in broll_blocks:
                print(f"    ✗ [{bc['id']}] {bc['detail']}", file=sys.stderr)
                if bc.get("fix_hint"):
                    print(f"      → {bc['fix_hint']}", file=sys.stderr)
            sys.exit(2)
    sb_check_fp = proj / "storyboard.json"
    sb_precheck: dict[str, Any] = {}
    if sb_check_fp.is_file():
        try:
            sb_precheck = json.loads(sb_check_fp.read_text(encoding="utf-8"))
        except Exception:
            sb_precheck = {}
    unresolved_sfx = find_unresolved_sfx_queries(sb_precheck, proj) if sb_precheck else []
    if getattr(args, "autofill_sfx", False) or unresolved_sfx:
        af = autofill_project_sfx(proj, license_filter="cc0", bespoke=False, bind=True)
        print(
            f"[sfx/autofill] 渲染前自动配音补齐: 规划 {af['tasks_planned']} 项 -> 完成 {af['resolved_count']} 项"
            + ("（已回写 storyboard.json）" if af.get("storyboard_updated") else "")
        )
    sp_state = ((sb_precheck.get("audio") or {}).get("sound_pass") or {}) if isinstance(sb_precheck, dict) else {}
    if sb_precheck.get("scenes") and bool((sb_precheck.get("audio") or {}).get("sfx_enabled", True)) and sp_state.get("status") != "passed":
        print(
            f"[sound/hint] 本片尚未登记画后 Sound Skill 声音精修（建议渲染前先运行: "
            f"python make_video.py sound polish {args.project}）。"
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
    # 渲染完成后自动把真实成片选用的素材回写跨片素材冷却账本
    try:
        sb_fp = proj / "storyboard.json"
        if sb_fp.is_file():
            sb_data = json.loads(sb_fp.read_text(encoding="utf-8"))
            used_media_paths: list[Path] = []
            for clip in sb_data.get("media_clips") or []:
                if isinstance(clip, dict) and clip.get("src"):
                    src_p = Path(str(clip["src"]))
                    cand = src_p if src_p.is_absolute() else (proj / src_p)
                    if cand.is_file():
                        used_media_paths.append(cand)
            if used_media_paths:
                record_project_broll_usage(proj.name, used_media_paths)
                print(f"[ledger/sync] 跨片素材冷却账本已同步更新: {len(used_media_paths)} 段")
    except Exception:
        pass
    # 仅对仓库 projects/ 下的正式项目自动归档至 output/finished_videos/ 并刷新中文备注清单
    try:
        projects_root = (ROOT_DIR / "projects").resolve()
        if proj.parent.resolve() == projects_root:
            arch = sync_finished_videos_archive(projects_root=projects_root, only_project=proj.name)
            print(f"[archive] 成片已自动归档至统一成品库: {arch['archive_dir']} (共 {arch['count']} 支)")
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
    # 渲染完成后始终重跑全量 QA：保证 qa_report.json 描述的就是本次交付的成片，
    # 避免沿用渲染前的旧报告（旧报告中的响度/峰值/画面比例可能与成片不符）。
    qa_res = run_qa_audit(proj, mode="full", strict=False)
    _print_qa_summary(qa_res)
    if args.verify:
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
        pm_lbl = str((qa_res.get("metrics") or {}).get("production_mode") or "hybrid_talking_head")
        print(
            f"  [画面构成 | 片型={pm_lbl}] 真人 {vm['person_talking_ratio']:.0%} | 真视频B-roll {vm['real_video_ratio']:.0%} | "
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

    # 自动提取语音节奏骨架（词级时间戳/气口/重音峰），供导演画面稿与 ctx.cue 使用
    try:
        sk_res = build_speech_skeleton(proj)
        print(f"\n{format_speech_skeleton_brief(sk_res)}")
    except Exception:
        pass

    if match_path.is_file() and not args.no_match_slots:
        mdata = json.loads(match_path.read_text(encoding="utf-8"))
        slots = mdata.get("slots") or []
        print(f"\n[语义槽位建议 ({len(slots)} 镜 · pacing={mdata.get('pacing', '?')})]")
        for i, sl in enumerate(slots, start=1):
            intent = (sl.get("visual_intent") or sl.get("recommended_effect") or {})
            eff = intent.get("intent") or intent.get("template") or "free"
            cands = sl.get("matched_candidates") or {}
            own_names = [Path(str(x.get("file", ""))).name for x in (cands.get("own_hits") or [])[:2]]
            vid_names = [Path(str(x)).name for x in (cands.get("videos") or [])[:1]]
            hit_str = f" | 素材={','.join(own_names or vid_names)}" if (own_names or vid_names) else ""
            print(f"  #{i:02d} [{float(sl['start']):05.2f}-{float(sl['end']):05.2f}s] {eff}{hit_str}")


def _save_editorial_aspect(path: str, document: dict) -> None:
    """竖屏生成器只区分横竖，保留 CLI 选择的 3:4，防止下一次编译重置高度。"""
    document["meta"]["aspect"] = "3:4"
    Path(path).write_text(json.dumps(document, ensure_ascii=False, indent=2), encoding="utf-8")


def cmd_scaffold(args: argparse.Namespace) -> None:
    proj = Path(args.project).resolve()
    res = generate_scaffold(
        proj,
        aspect=args.aspect,
        pacing=args.pacing,
        editing_style=getattr(args, "editing_style", None),
        no_presenter=bool(args.no_presenter),
        brand=args.brand or "",
        write=True,
        overwrite_scenes_js=bool(getattr(args, "overwrite", False)),
    )
    if res["compiled"]:
        print("[scaffold] 保留已编译的分镜、语音锚点和素材轨，仅处理画布入口。请按组建清单绑定素材。")
        return
    if args.aspect == "3:4":
        _save_editorial_aspect(res["storyboard_path"], res["storyboard"])
    print(
        f"[scaffold] 已生成零模板纯时间轴分镜骨架:\n"
        f"           分镜结构: {res['storyboard_path']}（{res['scenes_count']} 幕自由画面占位 / {res['media_clips_count']} 段素材轨）\n"
        f"           自由画布脚本: {res['scenes_js_path']}\n"
        f"           自由画布样式: {res['scenes_css_path']}\n"
        f"           下一步: 请在 scenes.js / scenes.css（或单幕独立 .html）中按本片文案与素材自由设计每一幕画面，完成后删除 _needs_polish。"
    )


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

    has_motion_err = False
    if not args.no_sheet:
        print("[preflight 3/3 · sheet] 生成全片审片接触表...")
        cs_res = generate_contact_sheet(proj, from_final=False, compact=not args.hd_sheet)
        print(
            f"  接触表 ({cs_res['slots_count']} 镜): {cs_res['contact_sheet_jpg']}\n"
            f"  交互网页: {cs_res['contact_sheet_html']}"
        )
        m_audit = cs_res.get("motion_audit") or {}
        frozen = list(m_audit.get("frozen_scenes") or [])
        if frozen:
            has_motion_err = True
            print(f"  ✗ [静态 PPT 阻断] 开场/主动作画面实测几乎静止 (<0.5% 变化): {', '.join(frozen)}")
            # 重跑一次极速 plan QA 使 qa_preflight.json 同步写入 attention_motion_alive 阻断结果
            qa_res = run_qa_audit(proj, mode="plan", strict=False)
        elif m_audit.get("scenes"):
            print(f"  ✓ [实帧动态验证] {len(m_audit['scenes'])} 幕开场与主动作均测得真实像素变化")
        as_jpg = proj / "output" / "assets_sheet.jpg"
        if not as_jpg.is_file():
            as_res = generate_assets_sheet(proj)
            if as_res["assets_sheet_jpg"]:
                print(f"  素材总览图 ({as_res['count']} 份): {as_res['assets_sheet_jpg']}")
    else:
        print("[preflight 3/3 · sheet] 已跳过 (--no-sheet)")

    if getattr(args, "motion_at", None) is not None:
        print("局部动态抽检（原声或静音，不含最终混音）", export_motion_excerpt(proj, args.motion_at))

    has_accept_err = False
    if not getattr(args, "no_accept", False) and not getattr(args, "no_sheet", False):
        print("[preflight 4/4 · accept(1-3)] 运行防劣质前三道铁闸（静态扫雷 + DOM 体检 + 4fps 运动法医）...")
        acc_res = run_acceptance_gate(proj, require_blind_review=False, write=True)
        g13_fail = sum(int(acc_res["gates"][k]["fail_count"]) for k in ("gate1", "gate2", "gate3"))
        if g13_fail > 0:
            has_accept_err = True
            print(f"  ✗ [防劣质铁闸阻断] 共拦截 {g13_fail} 项劣质问题（详见 {acc_res.get('audit_md')}）:")
            for r in acc_res["blocking_reasons"][:8]:
                print(f"    - {r}")
        else:
            print(
                f"  ✓ [防劣质前三闸全绿] 静态/DOM/运动法医均通过 | 运动曲线图: {acc_res['gates']['gate3'].get('motion_profile_png')}"
            )

    has_ledger_err = ls["reuse_violation_count"] > 0 or ls["missing_count"] > 0
    if args.strict and (has_ledger_err or has_motion_err or has_accept_err or qa_res["status"] != "pass"):
        sys.exit(2)


def cmd_accept(args: argparse.Namespace) -> None:
    """运行防劣质视频四道铁闸完整审核验收，输出 acceptance_audit.json / acceptance_report.md / motion_profile.png。"""
    proj = Path(args.project).resolve()
    vp = (proj / "output" / "final.mp4") if getattr(args, "from_final", False) else None
    res = run_acceptance_gate(
        proj,
        video_path=vp,
        require_blind_review=not getattr(args, "no_blind_review", False),
        sample_fps=float(getattr(args, "fps", 4.0) or 4.0),
        write=True,
    )
    print(
        f"[accept] 防劣质四道铁闸结果: {res['status'].upper()} "
        f"(阻断 {res['fail_count']} / 提醒 {res['warn_count']})\n"
        f"  - 铁闸1(静态扫雷): {res['gates']['gate1']['status'].upper()}\n"
        f"  - 铁闸2(DOM 体检): {res['gates']['gate2']['status'].upper()} (抽检 {res['gates']['gate2'].get('probes_checked', 0)} 帧)\n"
        f"  - 铁闸3(运动法医): {res['gates']['gate3']['status'].upper()} (采样 {res['gates']['gate3'].get('sampled_frames', 0)} 帧 @ {res['gates']['gate3'].get('sample_fps', 0)}fps)\n"
        f"  - 铁闸4(独立盲审): {res['gates']['gate4']['status'].upper()} (得分 {res['gates']['gate4'].get('total_score', 0)}/100)\n"
        f"  验收报告: {res.get('audit_md')}\n"
        f"  手机缩略: {res['gates']['gate2'].get('mobile_thumb_jpg') or '(无)'}\n"
        f"  运动曲线: {res['gates']['gate3'].get('motion_profile_png') or '(无)'}"
    )
    for r in res.get("blocking_reasons") or []:
        print(f"  ✗ {r}")
    if getattr(args, "strict", False) and res["status"] != "pass":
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
            f"[sfx/autofill] 项目: {rep['project']} (来源: {rep['source_doc']}, 全局实录槽位: {rep['global_real_slots_count']}/39)\n"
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

    if act == "refresh-manifest":
        rows = refresh_sfx_manifest_metrics()
        if getattr(args, "json", False):
            print(json.dumps(rows, ensure_ascii=False, indent=2))
            return
        print(f"[sfx/refresh-manifest] 已重测并刷新 {len(rows)} 个实录音效槽位的声学峰值与起音指标。")
        return


def cmd_sound(args: argparse.Namespace) -> None:
    """画后 Sound Skill 声音精修闭环：brief 勘测画面动作点 -> polish 选材体检预混音 -> preview 局部带声抽听。"""
    act = args.sound_action
    proj = Path(args.project).resolve()

    if act == "brief":
        res = build_sound_brief(proj, write=not getattr(args, "no_write", False))
        if getattr(args, "json", False):
            print(json.dumps(res, ensure_ascii=False, indent=2))
            return
        sk = res["audio_skeleton"]
        st = res["stats"]
        rs = res["restraint_summary"]
        print(
            f"[sound/brief] 画后声音勘测完成: {res['project']} ({res['duration']:.2f}s)\n"
            f"              接触表就绪: {'是' if res['contact_sheet_ready'] else '否'} | "
            f"BGM: {sk['bgm_style']} ({sk['bgm_segments_count']} 段) | 响度档位: {sk['master_profile']}\n"
            f"              场景数: {st['scenes_count']} 幕 | 精确动作锚点: {st['action_anchors_count']} 个 | "
            f"已配音效: {st['existing_sfx_cues_count']} 条 | 未解析检索词: {len(rs['unresolved_sfx_queries'])} 项\n"
            f"              留白场景: {len(rs['silence_scenes'])} 幕 | 切回主讲留白点: {len(rs['return_to_presenter_times'])} 处 | "
            f"<1s 快切禁 Whoosh 点: {len(rs['rapid_media_cut_times'])} 处"
        )
        if res.get("brief_md_path"):
            print(f"              勘测清单: {res['brief_md_path']}")
        return

    if act == "polish":
        res = apply_sound_pass(
            proj,
            sources=getattr(args, "sources", None),
            license_filter=getattr(args, "license", "cc0"),
            bespoke=bool(getattr(args, "bespoke", False)),
            max_clips=int(getattr(args, "max_clips", 6)),
            render_preview_mix=not bool(getattr(args, "no_mix", False)),
            dry_run=bool(getattr(args, "dry_run", False)),
        )
        if getattr(args, "json", False):
            print(json.dumps(res, ensure_ascii=False, indent=2))
            return
        print(
            f"[sound/polish] 画后 Sound Skill 声音精修完成: {res['project']} -> {res['status'].upper()} "
            f"(mode={res['mode']}, pass={res['qa_pass']} / warn={res['qa_warn']} / fail={res['qa_fail']})"
        )
        print(res["summary_zh"])
        for chk in res.get("checks") or []:
            if chk.get("severity") != "pass":
                print(f"  [{chk['severity'].upper()}] {chk['id']}: {chk['detail']}")
                if chk.get("fix_hint"):
                    print(f"         建议: {chk['fix_hint']}")
        if res.get("preview_mix_path"):
            print(f"  预混音轨: {res['preview_mix_path']}")
        if res.get("summary_md_path"):
            print(f"  声音摘要: {res['summary_md_path']}")
        if getattr(args, "strict", False) and res["qa_fail"] > 0:
            sys.exit(2)
        return

    if act == "preview":
        res = render_sound_preview(
            proj,
            at=getattr(args, "at", None),
            duration=float(getattr(args, "duration", 4.0)),
            audio_only=bool(getattr(args, "audio_only", False)),
            fps=int(getattr(args, "fps", 12)),
            force_remix=bool(getattr(args, "force_remix", False)),
        )
        if getattr(args, "json", False):
            print(json.dumps(res, ensure_ascii=False, indent=2))
            return
        eb = res.get("ebur128") or {}
        lufs_s = (
            f" | EBU R128: {eb['integrated_lufs']:.2f} LUFS (TP {eb.get('true_peak_dbtp', '?')} dBTP)"
            if eb.get("integrated_lufs") is not None
            else ""
        )
        if res["mode"] == "video_with_final_mix":
            print(
                f"[sound/preview] 带完整最终混音的局部抽听小样已生成 ({res['start']:.2f}s, 时长 {res['clip_duration']:.2f}s{lufs_s}):\n"
                f"                视频小样: {res['video_path']}\n"
                f"                全片预混: {res['audio_path']}"
            )
        else:
            print(f"[sound/preview] 全片最终混音预听轨已生成 ({res['duration']:.2f}s{lufs_s}):\n                {res['audio_path']}")
        return

    raise ValueError(f"未知 sound 子命令: {act}")


def cmd_catalog(args: argparse.Namespace) -> None:
    if getattr(args, "backfill_ledgers", False):
        b_bf = backfill_broll_usage_ledger()
        print(
            f"[catalog/backfill] 跨片素材冷却账本历史回填完成:\n"
            f"  - 素材冷却账本: 扫描 {b_bf['scanned']} 项目 -> 补录 {b_bf['recorded']} 项目 ({b_bf['ledger_path']})"
        )
        return
    if args.seed:
        seeded = seed_local_library_from_workspace()
        print(f"[catalog] 已从工作区历史项目入库共享池: 视频 {seeded['videos']} 段, 图片 {seeded['images']} 张")
    caps = get_engine_capabilities()
    ca = caps.get("custom_audio") or {}
    ss = caps.get("sfx_sources") or {}
    print(
        f"=== Auto-AiVidio 自由画布引擎能力与素材清单 ===\n"
        f"  • 画面创作模式: 100% 零模板自由画布（HTML/CSS/SVG/Canvas/Three.js + 单幕独立 HTML + 文生图 + Cloud3D + Manim + Lottie）\n"
        f"  • 内置拟真与科技微音效: {caps['sfx_count']} 类 (其中 custom 真实 Foley 实录覆盖 {ca.get('custom_sfx_count', 0)} 类)\n"
        f"  • Sound Skill 多源音效优先级: {' -> '.join(ss.get('search_priority') or [])} (make_video.py sfx)\n"
        f"  • 情绪背景音乐 BGM 曲库: {len(caps['bgm_styles'])} 套 ({', '.join(caps['bgm_styles'])} | custom 真实曲库 {ca.get('custom_bgm_count', 0)} 首)\n"
        f"  • 支持画幅规格: 16:9 横屏 (1920x1080)、9:16 竖屏 (1080x1920)、3:4 竖屏 (1080x1440)\n"
        f"  • 就绪视频检索源: {', '.join(caps['providers_ready']['video'])}\n"
        f"  • 就绪图片检索源: {', '.join(caps['providers_ready']['image'])}\n"
        f"  • 就绪音效检索源: {', '.join(caps['providers_ready'].get('sfx') or [])}\n"
        f"  • 全局共享池库存: 共 {caps['local_library']['total']} 份 "
        f"(视频 {caps['local_library']['videos']} / 图片 {caps['local_library']['images']})"
    )
    if args.verbose:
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
        # TTS 干声已就绪：自动提取词级语音骨架，为声画同步导演画面稿提供词级时间戳/气口/重音峰
        try:
            sk_res = build_speech_skeleton(proj)
            print(
                f"[tts] 语音骨架已生成 ({sk_res['summary']['line_count']} 句 / "
                f"{sk_res['summary']['word_count']} 词级时间戳 / "
                f"{sk_res['summary']['emphasis_peak_count']} 处重音峰): {sk_res['skeleton_path']}"
            )
        except Exception:
            pass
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


def cmd_ext(args: argparse.Namespace) -> None:
    action = getattr(args, "ext_action", "list")
    if action == "list":
        if getattr(args, "json", False):
            print(json.dumps(list_external_engines(), ensure_ascii=False, indent=2))
        else:
            print(format_external_engines_report(verbose=bool(getattr(args, "verbose", False))))
        return
    if action == "html":
        res = render_external_html_clip(
            args.html,
            args.out,
            start=float(args.start),
            end=float(args.end),
            fps=int(args.fps),
            width=int(args.width),
            height=int(args.height),
            time_expr=getattr(args, "time_expr", None),
            query=str(getattr(args, "query", "") or ""),
        )
        print(
            f"[ext/html] 锁帧渲染完成: {res['output']} "
            f"({res['width']}x{res['height']} @ {res['fps']}fps, {res['duration']:.2f}s, errors={len(res['page_errors'])})"
        )
        return
    if action == "manim":
        res = render_manim_clip(
            args.script,
            args.scene,
            args.out,
            quality=str(args.quality),
            transparent=bool(getattr(args, "transparent", False)),
        )
        print(
            f"[ext/manim] 渲染完成: {res['output']} "
            f"({res['width']}x{res['height']} @ {res['fps']}fps, {res['duration']:.2f}s, transparent={res['transparent']})"
        )
        return
    if action == "fredtalk":
        if getattr(args, "json", False):
            res = search_fredtalk_catalog(
                str(getattr(args, "query", "") or ""),
                limit=int(args.limit),
                access=str(args.access),
                kind=getattr(args, "kind", None),
                scene_type=getattr(args, "scene_type", None),
                use=getattr(args, "use", None),
                ref_id=getattr(args, "id", None),
            )
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            print(
                format_fredtalk_search_report(
                    str(getattr(args, "query", "") or ""),
                    limit=int(args.limit),
                    access=str(args.access),
                    kind=getattr(args, "kind", None),
                    scene_type=getattr(args, "scene_type", None),
                    use=getattr(args, "use", None),
                    ref_id=getattr(args, "id", None),
                )
            )
        return
    raise ValueError(f"未知 ext 子命令: {action}")


def _parse_csv_arg(raw: str | None) -> list[str] | None:
    if not raw:
        return None
    normalized = str(raw).replace("，", ",").replace(" ", ",")
    parts = [p.strip() for p in normalized.split(",") if p.strip()]
    return parts or None


def cmd_hub(args: argparse.Namespace) -> None:
    action = getattr(args, "hub_action", "list")

    if action == "list":
        proj_dir = Path(args.project_dir).expanduser().resolve() if getattr(args, "project_dir", None) else None
        inv = get_hub_inventory(project_dir=proj_dir)
        if getattr(args, "json", False):
            print(json.dumps(inv, ensure_ascii=False, indent=2))
        else:
            print(format_hub_inventory_report(inv))
        return

    if action == "search":
        raw_sources = _parse_csv_arg(getattr(args, "source", None))
        if raw_sources and "all" in raw_sources:
            raw_sources = None
        proj_dir = Path(args.project_dir).expanduser().resolve() if getattr(args, "project_dir", None) else None
        res = search_hub(
            str(getattr(args, "query", "") or ""),
            sources=raw_sources,
            aspect=str(args.aspect),
            motion_boost=str(args.motion_boost),
            top_k=int(args.top_k),
            per_source_k=int(args.per_source_k),
            project_name=getattr(args, "project", None),
            project_dir=proj_dir,
            exclude_ids=_parse_csv_arg(getattr(args, "exclude", None)),
            fredtalk_access=str(args.fredtalk_access),
            include_cooling_broll=bool(getattr(args, "include_cooling", False)),
        )
        if getattr(args, "json", False):
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            print(format_hub_search_report(res))
        return

    if action == "plan":
        script_src = getattr(args, "text", None) or getattr(args, "script", None)
        if not script_src:
            raise ValueError("请提供文案文件路径，或通过 --text 直接传入文案内容")
        raw_sources = _parse_csv_arg(getattr(args, "source", None))
        if raw_sources and "all" in raw_sources:
            raw_sources = None
        proj_dir = Path(args.project_dir).expanduser().resolve() if getattr(args, "project_dir", None) else None
        plan = plan_script_assets(
            script_src,
            mode=str(args.mode),
            sources=raw_sources,
            aspect=str(args.aspect),
            motion_boost=str(args.motion_boost),
            top_k=int(args.top_k),
            project_name=str(getattr(args, "project", None) or (proj_dir.name if proj_dir else "preview")),
            project_dir=proj_dir,
            fredtalk_access=str(args.fredtalk_access),
        )
        out_path = getattr(args, "out", None)
        if out_path:
            dst = Path(out_path).expanduser().resolve()
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_text(json.dumps(plan, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        if getattr(args, "json", False):
            print(json.dumps(plan, ensure_ascii=False, indent=2))
        else:
            print(format_script_plan_report(plan))
            if out_path:
                print(f"\n[hub/plan] 结构化配料方案已保存: {Path(out_path).expanduser().resolve()}")
        return

    if action == "add":
        sample_data = None
        if getattr(args, "sample_data", None):
            raw_sd = str(args.sample_data).strip()
            sd_path = Path(raw_sd)
            if len(raw_sd) < 260 and sd_path.is_file():
                sample_data = json.loads(sd_path.read_text(encoding="utf-8"))
            else:
                sample_data = json.loads(raw_sd)
        mf = register_component(
            component_id=str(args.id),
            kind=str(args.kind),
            title=str(args.title),
            entry_path=args.entry,
            description=str(getattr(args, "desc", "") or ""),
            tags=_parse_csv_arg(getattr(args, "tags", None)),
            concepts=_parse_csv_arg(getattr(args, "concepts", None)),
            uses=_parse_csv_arg(getattr(args, "uses", None)),
            aspects=str(args.aspect),
            energy=str(args.energy),
            native_duration_s=getattr(args, "duration", None),
            template_id=getattr(args, "template_id", None),
            css_path=getattr(args, "css", None),
            scene_name=getattr(args, "scene_name", None),
            preview_path=getattr(args, "preview", None),
            sample_data=sample_data,
            adaptation=str(getattr(args, "adaptation", "") or ""),
            source_origin=str(getattr(args, "origin", "custom") or "custom"),
            overwrite=bool(getattr(args, "overwrite", False)),
        )
        if getattr(args, "json", False):
            print(json.dumps(mf, ensure_ascii=False, indent=2))
        else:
            print(
                f"[hub/add] 组件已入库并立即可搜: {mf['id']} ({mf['kind']})\n"
                f"  标题: {mf['title']}\n"
                f"  模板/ID: {mf['template_id']}\n"
                f"  概念: {', '.join(mf.get('concepts') or []) or '-'}\n"
                f"  用途: {', '.join(mf.get('uses') or []) or '-'}\n"
                f"  目录: {mf['library_dir']}\n"
                f"  用法: {mf['adaptation']}"
            )
        return

    if action == "promote":
        mf = promote_project_stage_plugin(
            args.project,
            component_id=getattr(args, "id", None),
            title=str(getattr(args, "title", "") or ""),
            description=str(getattr(args, "desc", "") or ""),
            tags=_parse_csv_arg(getattr(args, "tags", None)),
            aspects=str(args.aspect),
            energy=str(args.energy),
            template_id=getattr(args, "template_id", None),
            overwrite=bool(getattr(args, "overwrite", False)),
        )
        if getattr(args, "json", False):
            print(json.dumps(mf, ensure_ascii=False, indent=2))
        else:
            print(
                f"[hub/promote] 已从项目沉淀为全局直出舞台组件: {mf['id']} (template='{mf['template_id']}')\n"
                f"  目录: {mf['library_dir']}\n"
                f"  以后任何新项目在 storyboard.json 写 template='{mf['template_id']}' 即可免拷贝直出渲染。"
            )
        return

    if action == "inspect":
        proj_dir = Path(args.project_dir).expanduser().resolve() if getattr(args, "project_dir", None) else None
        item = inspect_hub_item(args.key, project_dir=proj_dir)
        if item is None:
            raise SystemExit(f"未在统一资产中枢中找到: {args.key}")
        print(json.dumps(item, ensure_ascii=False, indent=2))
        return

    if action == "render":
        res = render_custom_component(
            args.id,
            args.out,
            start=float(args.start),
            end=args.end,
            fps=int(args.fps),
            width=int(args.width),
            height=int(args.height),
            quality=str(args.quality),
            transparent=bool(getattr(args, "transparent", False)),
            query=str(getattr(args, "query", "") or ""),
            time_expr=getattr(args, "time_expr", None),
            scene_name=getattr(args, "scene_name", None),
        )
        if getattr(args, "json", False):
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            print(
                f"[hub/render] 自建组件 {res['component_id']} ({res['kind']}) 渲染完成: {res['output']} "
                f"({res['width']}x{res['height']} @ {res['fps']}fps, {res['duration']:.2f}s)"
            )
        return

    if action == "remove":
        ok = remove_component(args.id)
        if not ok:
            raise SystemExit(f"自建组件库中未找到组件: {args.id}")
        print(f"[hub/remove] 已从自建组件库移除: {args.id}")
        return

    raise ValueError(f"未知 hub 子命令: {action}")


def cmd_lexicon(args: argparse.Namespace) -> None:
    """专业视觉黑话词典（264 条动效/运镜/布光/UI/画风/图解 + 48 套影像史流派）检索。"""
    if getattr(args, "summary", False):
        summ = get_lexicon_summary()
        print(
            "[lexicon] 专业视觉黑话词典资产:\n"
            f"  • 动态图形/镜头运动/布光/UI/画风/图解黑话: {summ['motion_prompt_count']} 条 (来源: showheyohtaki/motion-prompt, MIT)\n"
            f"  • 200 年影像艺术史与当代视觉流派: {summ['film_style_count']} 套\n"
            f"  • 电影摄影与导演黑话图鉴: {summ['cinematic_count']} 条 ({summ['cinematic_categories_count']} 大类, 来源: Rylaispirit/cinematic-video-prompt-skill, MIT)\n"
            f"  • 代码驱动视频风格库: {summ['code_style_count']} 条 ({summ['code_style_categories_count']} 类, 来源: Chans-gh/AI-Coding-Video, MIT)\n"
            f"  • 词库文件:\n"
            f"    - {summ['motion_catalog_path']}\n"
            f"    - {summ['film_styles_path']}\n"
            f"    - {summ['cinematic_lexicon_path']}\n"
            f"    - {summ['code_video_styles_path']}"
        )
        return

    if getattr(args, "packs", False):
        print(f"[lexicon] 动效黑话分类包（共 {len(list_packs())} 类）:")
        for pk in list_packs():
            print(f"  • {pk['pack']:9s} {pk['title_zh']} ({pk['title_en']})  {pk['count']} 条")
        return

    if getattr(args, "eras", False):
        print(f"[lexicon] 影像艺术史年代分区（共 {len(list_eras())} 段）:")
        for era in list_eras():
            print(f"  • {era['id']:12s} {era['label']}  {era['count']} 套")
        return

    if getattr(args, "cin_cats", False):
        cats = list_cinematic_categories()
        print(f"[lexicon] 电影摄影黑话七大分类（共 {sum(c['count'] for c in cats)} 条）:")
        for c in cats:
            print(f"  • {c['id']:20s} {c['zh']} ({c['en']})  {c['count']} 条")
        return

    if getattr(args, "code_cats", False):
        cats = list_code_style_categories()
        print(f"[lexicon] 代码驱动视频风格分类（共 {sum(c['count'] for c in cats)} 条）:")
        for c in cats:
            print(f"  • {c['id']:12s} {c['zh']}  {c['count']} 条")
        return

    if getattr(args, "get", "").strip():
        ref = str(args.get).strip()
        mp = get_motion_prompt(ref)
        if mp is not None:
            print("[lexicon] 命中动效黑话词条:")
            print(format_motion_item(mp))
            return
        fs = get_film_style(ref)
        if fs is not None:
            print("[lexicon] 命中影像流派词条:")
            print(format_film_style(fs))
            return
        cx_item = get_cinematic_item(ref)
        if cx_item is not None:
            print("[lexicon] 命中电影摄影黑话词条:")
            print(format_cinematic_item(cx_item))
            return
        cs_item = get_code_style(ref)
        if cs_item is not None:
            print("[lexicon] 命中代码驱动视频风格词条:")
            print(format_code_style(cs_item))
            return
        raise SystemExit(f"词典中未找到词条: {ref}")

    if getattr(args, "suggest_for", "").strip():
        text = str(args.suggest_for).strip()
        res = suggest_for_speech(text, limit=int(args.limit))
        print(f"[lexicon] 根据这句口播文案自动推荐的画面黑话（{len(res['themes'])} 个语义主题）:")
        print(f"  • 文案: {text}")
        for m in res["motions"]:
            print(f"  • 动效 {m['id']} {m['name_zh']} ({m['name_en']}) - {m['meaning_zh']}")
            if m.get("spec_en"):
                print(f"       spec: {str(m['spec_en'][0])[:110]}")
        for s in res["styles"]:
            print(f"  • 流派 {s['id']} {s['name_zh']} ({s['name_en']}) 色卡: {', '.join(s['palette'])}")
        return

    # 动效黑话检索
    query = getattr(args, "query", "") or ""
    motions = search_motion_prompts(query, pack=getattr(args, "pack", None), category=getattr(args, "category", None), limit=int(args.limit))
    print(f"[lexicon] 动效/运镜/布光/画风黑话检索（query={query or '全部'}, 命中 {len(motions)} 条）:")
    for m in motions:
        print(format_motion_item(m, include_spec=bool(getattr(args, "show_spec", False))))
        print()

    styles = search_film_styles(query, limit=int(args.limit) // 2 or 3)
    print(f"[lexicon] 影像史流派检索（命中 {len(styles)} 套）:")
    for s in styles:
        print(format_film_style(s))
        print()

    cin_cat = str(getattr(args, "cin_category", "") or "").strip() or None
    cin_hits = search_cinematic(query, category=cin_cat, limit=int(args.limit))
    cat_note = f"（分类={cin_cat}）" if cin_cat else ""
    print(f"[lexicon] 电影摄影黑话检索{cat_note}（命中 {len(cin_hits)} 条）:")
    for c in cin_hits:
        print(format_cinematic_item(c))
        print()

    code_cat = str(getattr(args, "code_category", "") or "").strip() or None
    code_hits = search_code_styles(query, category=code_cat, limit=int(args.limit))
    code_note = f"（分类={code_cat}）" if code_cat else ""
    print(f"[lexicon] 代码驱动视频风格检索{code_note}（命中 {len(code_hits)} 条）:")
    for c in code_hits:
        print(format_code_style(c))
        print()
    if cin_cat or code_cat:
        return


def cmd_speech(args: argparse.Namespace) -> None:
    """语音骨架提取与声画锚点定位（词级时间戳、停顿气口、人声重音峰、粗剪接缝）。"""
    proj = Path(args.project).resolve()

    if getattr(args, "locate", "").strip():
        sk = build_speech_skeleton(proj, write=True)
        hit = locate_phrase_time(
            sk,
            str(args.locate),
            window_start=float(args.start) if args.start is not None else None,
            window_end=float(args.end) if args.end is not None else None,
            snap_pause=bool(args.snap),
            offset_ms=float(args.offset_ms or 0.0),
        )
        if hit is None:
            raise SystemExit(f"语音骨架中未找到词/短语: {args.locate}")
        print(
            f"[speech] 定位成功: 「{hit['phrase']}」开口 @ {hit['t']:.3f}s"
            f" (所在行 {hit['line_index']}: {hit['line_text'][:36]})"
            f"{' | 已吸进气口停顿(早120ms)' if hit['snapped_to_pause'] else ''}"
        )
        return

    sk = build_speech_skeleton(proj, write=True)
    print(f"[speech] 语音骨架已生成/刷新: {sk['skeleton_path']}")
    print(format_speech_skeleton_brief(sk))


def cmd_script(args: argparse.Namespace) -> None:
    """声画同步导演画面稿工作流：init 生成初始画面稿 -> AI 描写逐幕画面 -> validate 校验 -> compile 编译落地。"""
    action = args.script_action
    proj = Path(args.project).resolve()

    if action == "init":
        res = init_visual_script(
            proj,
            pacing=args.pacing,
            aspect=args.aspect or "16:9",
            editing_style=getattr(args, "editing_style", "") or "",
            production_mode=getattr(args, "mode", "hybrid_talking_head") or "hybrid_talking_head",
            overwrite=bool(args.overwrite),
        )
        if not res["created"]:
            print(f"[script] visual_script.json 已存在（使用 --overwrite 重新初始化）: {res['visual_script_path']}")
            return
        if args.aspect == "3:4":
            script = res["visual_script"]
            _save_editorial_aspect(res["visual_script_path"], script)
            Path(res["visual_script_md_path"]).write_text(render_visual_script_markdown(script), encoding="utf-8")
        print(
            f"[script/init] 已根据语音骨架 + 黑话词典生成初始导演画面稿（{res['shots_count']} 幕）:\n"
            f"     结构化画面稿: {res['visual_script_path']}\n"
            f"     人读审阅版  : {res['visual_script_md_path']}\n"
            f"     语音骨架    : {res['speech_skeleton_path']}\n"
            f"     下一步: AI 按每幕语音原话、气口与重音峰，用专业黑话把 visual_vision / "
            f"camera_and_lighting / speech_cues.action / asset_needs 全部写实，删除 _draft 后运行 script validate"
        )
        return

    if action == "validate":
        vs_path = proj / "visual_script.json"
        if not vs_path.is_file():
            raise FileNotFoundError(f"未找到导演画面稿: {vs_path}；请先运行 make_video.py script init {proj}")
        res = validate_visual_script(proj)
        status = "PASS" if res["ok"] else "FAIL"
        print(
            f"[script/validate] 声画同步导演画面稿校验: {status} "
            f"({res['shots_count']} 幕 / 黑话引用 {res['total_lexicon_refs']} 项 / 语音动作锚点 {res['total_speech_cues']} 个)"
        )
        for e in res["errors"]:
            print(f"  [ERROR] {e}")
        for w in res["warnings"]:
            print(f"  [WARN ] {w}")
        if not res["ok"]:
            raise SystemExit(1)
        return

    if action == "compile":
        res = compile_visual_script(
            proj,
            write_storyboard=not args.no_storyboard,
            write_scenes_js=bool(args.scenes_js),
            overwrite_scenes_js=bool(args.scenes_js),
            strict=bool(args.strict),
        )
        if res["storyboard_path"] and res["resolved"]["meta"].get("aspect") == "3:4":
            path = res["storyboard_path"]
            _save_editorial_aspect(path, json.loads(Path(path).read_text(encoding="utf-8")))
        print(
            f"[script/compile] 声画同步导演画面稿编译完成: {res['validation']['ok'] and 'PASS' or 'WARN(非严格模式)'}\n"
            f"     编译结果    : {res['resolved_path']}\n"
            f"     审阅拍板版  : {res['visual_script_md_path']}\n"
            f"     定向组建清单: {res['asset_build_list_path']} ({res['asset_needs_count']} 项)"
        )
        for issue in res["validation"]["errors"] + res["validation"]["warnings"]:
            print(f"     [校验] {issue}")
        if res["storyboard_path"]:
            print(f"     已同步分镜  : {res['storyboard_path']} ({res['shots_count']} 幕，语音锚点已解析)")
        if res["scenes_js_path"]:
            print(f"     起手场景脚本: {res['scenes_js_path']}（含 ctx.cue(\"词\") 声画锚点注释）")
        return

    raise ValueError(f"未知 script 子命令: {action}")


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
    p_tts_gen.add_argument("--aspect", default=None, choices=["16:9", "9:16", "3:4"], help="纯配音占位画布比例，默认读取分镜配置")
    p_tts_gen.add_argument("--no-presenter", action="store_true", help="强制按纯配音无出镜模式封装基准视频")
    p_tts_gen.add_argument("--no-sync-storyboard", action="store_true", help="不自动重映射已有 storyboard.json 的时间轴")
    p_tts_gen.add_argument("--no-backup", action="store_true", help="跳过替换前的旧配音与成片备份")
    p_tts_gen.set_defaults(func=cmd_tts)

    p_brief = sub.add_parser("brief", help="紧凑单屏速览项目规格、人脸、候选素材（并生成 assets_sheet.jpg）与带时间码精简字幕")
    p_brief.add_argument("project", help="项目目录，如 projects/my_video")
    p_brief.add_argument("--no-match-slots", action="store_true", help="不打印 content_match_plan 槽位建议")
    p_brief.set_defaults(func=cmd_brief)

    p_scaf = sub.add_parser("scaffold", help="生成零模板纯时间轴与高清素材占位分镜骨架（含空白 scenes.js/css）")
    p_scaf.add_argument("project", help="项目目录，如 projects/my_video")
    p_scaf.add_argument("--aspect", default="16:9", choices=["16:9", "9:16", "3:4"], help="画幅比例，默认 16:9")
    p_scaf.add_argument("--pacing", default="curated", choices=["curated", "rich", "ultra"], help="节奏与音效密度，默认 curated")
    p_scaf.add_argument("--editing-style", default=None, choices=["xiaolin", "hetongxue", "mediastorm", "koubo_pip"], help="可选：剪辑导演风格（hetongxue/mediastorm 高清实拍允许裸全屏不加画框）")
    p_scaf.add_argument("--brand", default="", help="可选：品牌印记文案")
    p_scaf.add_argument("--no-presenter", action="store_true", help="纯配音混剪模式（不露脸）")
    p_scaf.add_argument("--overwrite", action="store_true", help="允许覆盖已存在的 scenes.js/css")
    p_scaf.set_defaults(func=cmd_scaffold)

    p_ld = sub.add_parser("lookdev", help="素材色温档案分析 + 渲染 AI 原创概念方向对比预演图（零固定模板皮肤）")
    p_ld.add_argument("project", help="项目目录，如 projects/my_video")
    p_ld.add_argument("--concepts", default=None, help="逗号分隔的 AI 原创概念 HTML 路径，渲染并拼合为 output/style_preview.jpg")
    p_ld.add_argument("--aspect", default="16:9", choices=["16:9", "9:16", "3:4"], help="指定预演画幅（默认 16:9 横屏）")
    p_ld.add_argument("--time-sec", type=float, default=0.8, help="概念样帧定格时间点（秒），默认 0.8")
    p_ld.set_defaults(func=cmd_lookdev)

    p_plan = sub.add_parser("plan", help="生成可供用户逐镜审阅与确认的可读分镜策划表 storyboard_plan.md")
    p_plan.add_argument("project", help="项目目录，如 projects/my_video")
    p_plan.add_argument("--pacing", default="curated", choices=["curated", "rich", "ultra"], help="草拟分镜时的节奏档位，默认 curated")
    p_plan.add_argument("--art-direction", default=None, help="标注本片原创视觉美术方向说明")
    p_plan.add_argument("--aspect", default=None, choices=["16:9", "9:16", "3:4"], help="标注目标画幅")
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
    p_render.add_argument("--verify", action="store_true", help="渲染后额外生成基于成片的审片接触表（QA 报告始终自动刷新）")
    p_render.add_argument("--approved", action="store_true", help="确认已向用户展示方案与 contact_sheet.jpg 并获用户明确批准")
    p_render.add_argument("--skip-gate", action="store_true", help="仅当用户原话明确要求跳过确认直出时使用")
    p_render.add_argument("--override-acceptance", action="store_true", help="仅当用户明确要求强制跳过防劣质四道铁闸时使用")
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

    p_sfx_src = sfx_sub.add_parser("sources", help="查看多源音效库搜索优先级配置与 39 槽位实录覆盖状态")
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

    p_sfx_match = sfx_sub.add_parser("match", help="按中文动效描述或 39 类内置槽位名自动转英文关键词并搜索最佳实录音效")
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
    p_sfx_auto.add_argument("--bespoke", action="store_true", help="即使全局 39 槽位已全部实录，也额外从 Freesound/Mixkit 为本项目定制专属差异化实录")
    p_sfx_auto.add_argument("--max-clips", type=int, default=6, help="单次最多自动下载的音效数，默认 6")
    p_sfx_auto.add_argument("--no-bind", action="store_true", help="仅下载到 assets/sfx/，不自动回写 storyboard.json")
    p_sfx_auto.add_argument("--dry-run", action="store_true", help="仅检索规划候选，不下载也不修改分镜")
    p_sfx_auto.add_argument("--json", action="store_true", help="输出原始 JSON")
    p_sfx_auto.set_defaults(func=cmd_sfx)

    p_sfx_ref = sfx_sub.add_parser("refresh-manifest", help="重新测算并刷新全部全局实录音效槽位的声学峰值、起音与时长元数据")
    p_sfx_ref.add_argument("--json", action="store_true", help="输出刷新后的清单 JSON")
    p_sfx_ref.set_defaults(func=cmd_sfx)

    # ── 画后 Sound Skill 声音精修闭环（画面定型后独立精修音效、快速预混音体检与带声抽听） ──
    p_sound = sub.add_parser(
        "sound",
        help="画后 Sound Skill 声音精修闭环：brief 勘测画面动作点 / polish 选材体检预混音 / preview 带完整混音局部抽听",
    )
    sound_sub = p_sound.add_subparsers(dest="sound_action", required=True)

    p_snd_brief = sound_sub.add_parser("brief", help="基于已定型画面与精确毫秒动作点，生成画后声音勘测单（含留白禁区与 Sound Skill 检索词）")
    p_snd_brief.add_argument("project", help="项目目录，如 projects/my_video")
    p_snd_brief.add_argument("--no-write", action="store_true", help="仅打印概览，不落盘 sound_pass_brief.json/.md")
    p_snd_brief.add_argument("--json", action="store_true", help="输出原始 JSON")
    p_snd_brief.set_defaults(func=cmd_sound)

    p_snd_polish = sound_sub.add_parser("polish", help="一键执行画后 Sound Skill 选材落地、声学体检、快速全片预混音与 9 项音频门禁验收")
    p_snd_polish.add_argument("project", help="项目目录，如 projects/my_video")
    p_snd_polish.add_argument("--sources", default=None, help="覆盖检索优先级（如 freesound,mixkit）")
    p_snd_polish.add_argument("--license", default="cc0", choices=["cc0", "by"], help="商用许可门槛，默认 cc0")
    p_snd_polish.add_argument("--bespoke", action="store_true", help="为全片重点槽位强制从外部库定制差异化新实录")
    p_snd_polish.add_argument("--max-clips", type=int, default=6, help="单次最多联网下载音效数，默认 6")
    p_snd_polish.add_argument("--no-mix", action="store_true", help="跳过全片预混音生成（仅做选材落地与静态音频门禁）")
    p_snd_polish.add_argument("--dry-run", action="store_true", help="仅预演规划，不下载、不改写分镜也不混音")
    p_snd_polish.add_argument("--strict", action="store_true", help="存在音频 fail 项时返回非零退出码")
    p_snd_polish.add_argument("--json", action="store_true", help="输出原始 JSON")
    p_snd_polish.set_defaults(func=cmd_sound)

    p_snd_prev = sound_sub.add_parser("preview", help="无需整片渲染，快速导出带完整最终混音（人声+BGM闪避+峰值SFX）的局部声画小样或全片预混音")
    p_snd_prev.add_argument("project", help="项目目录，如 projects/my_video")
    p_snd_prev.add_argument("--at", type=float, default=None, help="局部抽听中心时间点（秒）；省略则仅输出全片预混音 WAV")
    p_snd_prev.add_argument("--duration", type=float, default=4.0, help="局部抽听视频时长（秒，1.5-8.0），默认 4.0")
    p_snd_prev.add_argument("--fps", type=int, default=12, help="局部抽听帧率，默认 12")
    p_snd_prev.add_argument("--audio-only", action="store_true", help="仅输出全片预混音 WAV 与 EBU R128 测量")
    p_snd_prev.add_argument("--force-remix", action="store_true", help="忽略缓存强制重混全片预听音轨")
    p_snd_prev.add_argument("--json", action="store_true", help="输出原始 JSON")
    p_snd_prev.set_defaults(func=cmd_sound)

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

    p_match = sub.add_parser("match", help="按逐字稿内容语义优先匹配自有实拍素材与自由画面视觉意图（默认克制外部截图与网抓空镜）")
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

    p_cat = sub.add_parser("catalog", help="查看自由画布引擎能力、微音效库、多源素材渠道与共享池库存")
    p_cat.add_argument("--backfill-ledgers", action="store_true", help="扫描历史项目 storyboard.json 一次性回填跨片素材冷却账本")
    p_cat.add_argument("--seed", action="store_true", help="将工作区历史项目中的实拍素材沉淀入库至 assets/broll_library")
    p_cat.add_argument("--verbose", action="store_true", help="打印全部内置实录音效明细表")
    p_cat.set_defaults(func=cmd_catalog)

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
    p_pre.add_argument("--motion-at", type=float, help="围绕指定秒数额外生成至多三秒的原声动态抽检片段")
    p_pre.add_argument("--strict", action="store_true", help="台账违规或 QA 未通过时返回非零退出码（仍可先生成接触表便于定位）")
    p_pre.add_argument("--no-sheet", action="store_true", help="仅跑台账与 QA 预检，暂不渲染接触表")
    p_pre.add_argument("--hd-sheet", action="store_true", help="接触表使用高清尺寸而非紧凑版")
    p_pre.add_argument("--no-accept", action="store_true", help="暂不运行防劣质前三道铁闸（仅快速排查用）")
    p_pre.add_argument("--verbose", action="store_true", help="展开打印全部 QA 通过项")
    p_pre.set_defaults(func=cmd_preflight)

    p_acc = sub.add_parser("accept", help="运行防劣质视频四道铁闸完整审核验收（静态扫雷 + DOM 体检 + 4fps 运动法医 + 独立盲审）")
    p_acc.add_argument("project", help="项目目录，如 projects/my_video")
    p_acc.add_argument("--from-final", action="store_true", help="直接对已渲染的 output/final.mp4 跑运动法医分析")
    p_acc.add_argument("--no-blind-review", action="store_true", help="暂不强求铁闸 4 独立盲审文件（仅查前三闸）")
    p_acc.add_argument("--fps", type=float, default=4.0, help="运动法医采样帧率（默认 4fps）")
    p_acc.add_argument("--strict", action="store_true", help="任一铁闸阻断时返回非零退出码")
    p_acc.set_defaults(func=cmd_accept)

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
        p_c3d_job.add_argument("--aspect", default="16:9", choices=["16:9", "9:16", "3:4"], help="画幅比例，默认 16:9")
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

    p_ext = sub.add_parser("ext", help="外部开源动效与渲染引擎统一桥接（FredTalk / Lottie / Manim / HTML 模板包）")
    ext_sub = p_ext.add_subparsers(dest="ext_action", required=True)

    p_ext_ls = ext_sub.add_parser("list", help="盘点已接入的 FredTalk / Lottie / Manim / 外部模板库状态")
    p_ext_ls.add_argument("--verbose", action="store_true", help="展开列出全部子技能/模板名")
    p_ext_ls.add_argument("--json", action="store_true", help="输出结构化 JSON")
    p_ext_ls.set_defaults(func=cmd_ext)

    p_ext_ft = ext_sub.add_parser("fredtalk", help="按口播或画面描写语义检索 FredTalk 本地组件与素材库")
    p_ext_ft.add_argument("--query", default="", help="口播文案或画面描述关键词，如 '两个工具对比'")
    p_ext_ft.add_argument("--id", default=None, help="精确按 FredTalk 组件 ID / 别名检索，如 T05h")
    p_ext_ft.add_argument("--limit", type=int, default=5, help="返回候选数量，默认 5")
    p_ext_ft.add_argument("--access", choices=["installed", "public", "all"], default="installed", help="筛选可用范围，默认 installed（本地已就绪）")
    p_ext_ft.add_argument("--kind", default=None, help="可选：components / clips / transitions / text-effects")
    p_ext_ft.add_argument("--scene-type", default=None, help="可选：按场景类型筛选")
    p_ext_ft.add_argument("--use", default=None, help="可选：按用途筛选（explain / handoff / data / images 等）")
    p_ext_ft.add_argument("--json", action="store_true", help="输出结构化 JSON")
    p_ext_ft.set_defaults(func=cmd_ext)

    p_ext_html = ext_sub.add_parser("html", help="用本机 Chrome + Playwright 对任意外部确定性 HTML 模板锁帧导出 MP4（免 npm）")
    p_ext_html.add_argument("--html", required=True, help="外部 HTML 入口文件路径")
    p_ext_html.add_argument("--out", required=True, help="输出 MP4 路径（建议 projects/<name>/assets/own/<clip>.mp4）")
    p_ext_html.add_argument("--start", type=float, default=0.0, help="起始秒数，默认 0.0")
    p_ext_html.add_argument("--end", type=float, default=5.0, help="结束秒数，默认 5.0")
    p_ext_html.add_argument("--fps", type=int, default=30, help="目标帧率，默认 30")
    p_ext_html.add_argument("--width", type=int, default=1920, help="画幅宽，默认 1920")
    p_ext_html.add_argument("--height", type=int, default=1080, help="画幅高，默认 1080")
    p_ext_html.add_argument("--time-expr", default=None, help="可选自定义 JS 时间推进体，如 window.go(t)")
    p_ext_html.add_argument("--query", default="", help="可选 URL 查询参数，如 theme=dark")
    p_ext_html.set_defaults(func=cmd_ext)

    p_ext_manim = ext_sub.add_parser("manim", help="调用本机 Manim Community 渲染 3Blue1Brown 风格高清 MP4 或透明底 MOV")
    p_ext_manim.add_argument("--script", required=True, help="Manim Python 场景脚本路径")
    p_ext_manim.add_argument("--scene", required=True, help="场景类名")
    p_ext_manim.add_argument("--out", required=True, help="输出 MP4 或 MOV 路径")
    p_ext_manim.add_argument("--quality", default="1080p30", choices=["480p15", "720p30", "1080p30", "1080p60", "1080x1920p30", "4k60"], help="清晰度与帧率预设")
    p_ext_manim.add_argument("--transparent", action="store_true", help="输出透明通道 MOV 叠层素材")
    p_ext_manim.set_defaults(func=cmd_ext)

    p_hub = sub.add_parser("hub", help="可生长统一组件资产库与全池融合检索引擎（内置65套 + 自建库 + FredTalk + 实拍素材 + 开源配方）")
    hub_sub = p_hub.add_subparsers(dest="hub_action", required=True)

    p_hub_list = hub_sub.add_parser("list", help="盘点五大资产池实时库存与自建沉淀组件列表")
    p_hub_list.add_argument("--project-dir", default=None, help="可选：附带统计某项目的 assets/own 自有素材")
    p_hub_list.add_argument("--json", action="store_true", help="输出结构化 JSON")
    p_hub_list.set_defaults(func=cmd_hub)

    p_hub_search = hub_sub.add_parser("search", help="按一句文案或画面描写，一次检索五大资产池并均衡排序")
    p_hub_search.add_argument("query", nargs="?", default="", help="文案或画面描写，如 '三个工具价格对比'")
    p_hub_search.add_argument("--source", default="all", help=f"筛选资产池（逗号分隔），可选 all 或 {','.join(ALL_SOURCES)}")
    p_hub_search.add_argument("--aspect", default="16:9", choices=["16:9", "9:16", "3:4"], help="目标画幅，默认 16:9")
    p_hub_search.add_argument("--motion-boost", default="standard", choices=["standard", "engaging", "high"], help="动效吸睛档位")
    p_hub_search.add_argument("--top-k", type=int, default=8, help="综合榜返回条数，默认 8")
    p_hub_search.add_argument("--per-source-k", type=int, default=3, help="各资产池分桶展示条数，默认 3")
    p_hub_search.add_argument("--project", default=None, help="当前项目名（用于跨片防撞脸与素材冷却排除自身）")
    p_hub_search.add_argument("--project-dir", default=None, help="可选：纳入指定项目的 assets/own 自有素材优先检索")
    p_hub_search.add_argument("--exclude", default=None, help="按逗号分隔排除已选组件 ID / uid")
    p_hub_search.add_argument("--fredtalk-access", default="installed", choices=["installed", "public", "all"], help="FredTalk 检索范围，默认 installed")
    p_hub_search.add_argument("--include-cooling", action="store_true", help="包含冷却期内的共享实拍素材（默认自动过滤）")
    p_hub_search.add_argument("--json", action="store_true", help="输出结构化 JSON")
    p_hub_search.set_defaults(func=cmd_hub)

    p_hub_plan = hub_sub.add_parser("plan", help="整篇纯文案/字幕自动分幕 + 跨幕去重全池配料")
    p_hub_plan.add_argument("script", nargs="?", default=None, help="文案文件路径（.txt / .md / .srt / subtitles.json）")
    p_hub_plan.add_argument("--text", default=None, help="直接通过命令行传入一段完整文案")
    p_hub_plan.add_argument("--mode", default="pure_copy", choices=["pure_copy", "talking_head"], help="创作模式：pure_copy（纯文案成片，默认）或 talking_head（口播混合制）")
    p_hub_plan.add_argument("--source", default="all", help=f"筛选资产池（逗号分隔），可选 all 或 {','.join(ALL_SOURCES)}")
    p_hub_plan.add_argument("--aspect", default="16:9", choices=["16:9", "9:16", "3:4"], help="目标画幅，默认 16:9")
    p_hub_plan.add_argument("--motion-boost", default="standard", choices=["standard", "engaging", "high"], help="动效吸睛档位")
    p_hub_plan.add_argument("--top-k", type=int, default=3, help="每幕返回候选数（1 首选 + 备选），默认 3")
    p_hub_plan.add_argument("--project", default=None, help="当前项目名（用于防撞脸账本）")
    p_hub_plan.add_argument("--project-dir", default=None, help="可选：纳入该项目的 assets/own 自有素材")
    p_hub_plan.add_argument("--fredtalk-access", default="installed", choices=["installed", "public", "all"], help="FredTalk 检索范围")
    p_hub_plan.add_argument("--out", default=None, help="可选：将结构化配料方案保存为 JSON 文件")
    p_hub_plan.add_argument("--json", action="store_true", help="输出结构化 JSON")
    p_hub_plan.set_defaults(func=cmd_hub)

    p_hub_add = hub_sub.add_parser("add", help="将新生成的组件沉淀入库到 assets/component_library/ 并立即可搜")
    p_hub_add.add_argument("--id", required=True, help="组件唯一 ID（小写字母/数字/下划线，如 price_drop_card）")
    p_hub_add.add_argument("--kind", required=True, choices=list(CUSTOM_COMPONENT_KINDS), help="组件形态")
    p_hub_add.add_argument("--title", required=True, help="组件中文标题")
    p_hub_add.add_argument("--entry", required=True, help="组件主文件（stage_plugin=.js / html_clip=.html / lottie=.json / manim_scene=.py / remotion_ref=文件或目录）")
    p_hub_add.add_argument("--css", default=None, help="可选：stage_plugin 配套 CSS 文件")
    p_hub_add.add_argument("--desc", default="", help="组件视觉效果与适用场景描述")
    p_hub_add.add_argument("--tags", default=None, help="关键词标签（逗号分隔）")
    p_hub_add.add_argument("--concepts", default=None, help="可选：手动指定概念标签（逗号分隔，默认自动推导）")
    p_hub_add.add_argument("--uses", default=None, help="可选：手动指定用途标签（逗号分隔，默认自动推导）")
    p_hub_add.add_argument("--aspect", default="both", choices=["both", "16:9", "9:16", "3:4"], help="适配画幅，默认 both")
    p_hub_add.add_argument("--energy", default="mid", choices=["low", "mid", "high"], help="动效能量档位，默认 mid")
    p_hub_add.add_argument("--duration", type=float, default=None, help="可选：建议原生时长（秒）")
    p_hub_add.add_argument("--template-id", default=None, help="可选：stage_plugin 注册的模板名（默认自动从 registerRenderer 提取）")
    p_hub_add.add_argument("--scene-name", default=None, help="可选：manim_scene 的场景类名")
    p_hub_add.add_argument("--preview", default=None, help="可选：组件预览图路径")
    p_hub_add.add_argument("--sample-data", default=None, help="可选：示例 data JSON 字符串或 JSON 文件路径")
    p_hub_add.add_argument("--adaptation", default="", help="可选：自定义使用说明")
    p_hub_add.add_argument("--origin", default="custom", help="可选：来源标记（如 custom / adapted_from_fredtalk）")
    p_hub_add.add_argument("--overwrite", action="store_true", help="若 ID 已存在则覆盖更新")
    p_hub_add.add_argument("--json", action="store_true", help="输出入库后的 manifest JSON")
    p_hub_add.set_defaults(func=cmd_hub)

    p_hub_promote = hub_sub.add_parser("promote", help="从已有项目的 custom_stage.js 一键沉淀为全局直出舞台组件")
    p_hub_promote.add_argument("project", help="项目目录路径，如 projects/demo_video")
    p_hub_promote.add_argument("--id", default=None, help="可选：指定入库组件 ID（默认自动提取 registerRenderer 名称）")
    p_hub_promote.add_argument("--template-id", default=None, help="可选：指定模板名")
    p_hub_promote.add_argument("--title", default="", help="组件中文标题")
    p_hub_promote.add_argument("--desc", default="", help="组件效果与场景说明")
    p_hub_promote.add_argument("--tags", default=None, help="关键词标签（逗号分隔）")
    p_hub_promote.add_argument("--aspect", default="both", choices=["both", "16:9", "9:16", "3:4"], help="适配画幅")
    p_hub_promote.add_argument("--energy", default="mid", choices=["low", "mid", "high"], help="动效能量档位")
    p_hub_promote.add_argument("--overwrite", action="store_true", help="覆盖已存在同名组件")
    p_hub_promote.add_argument("--json", action="store_true", help="输出入库后的 manifest JSON")
    p_hub_promote.set_defaults(func=cmd_hub)

    p_hub_inspect = hub_sub.add_parser("inspect", help="查看统一资产池中任意组件的完整元数据、源码路径与用法")
    p_hub_inspect.add_argument("key", help="组件 uid（如 custom:xxx / builtin:compare）或短 ID（如 107-03）")
    p_hub_inspect.add_argument("--project-dir", default=None, help="可选：附带检查某项目自有素材")
    p_hub_inspect.set_defaults(func=cmd_hub)

    p_hub_render = hub_sub.add_parser("render", help="按组件 ID 渲染自建库中的 html_clip 或 manim_scene，导出 MP4 或透明底 MOV")
    p_hub_render.add_argument("id", help="自建组件 ID")
    p_hub_render.add_argument("--out", required=True, help="输出视频路径（.mp4 或透明 .mov）")
    p_hub_render.add_argument("--start", type=float, default=0.0, help="html_clip 起始秒数，默认 0.0")
    p_hub_render.add_argument("--end", type=float, default=None, help="html_clip 结束秒数（默认按组件原生时长）")
    p_hub_render.add_argument("--fps", type=int, default=30, help="帧率，默认 30")
    p_hub_render.add_argument("--width", type=int, default=1920, help="画幅宽，默认 1920")
    p_hub_render.add_argument("--height", type=int, default=1080, help="画幅高，默认 1080")
    p_hub_render.add_argument("--quality", default="1080p30", choices=["480p15", "720p30", "1080p30", "1080p60", "1080x1920p30", "4k60"], help="manim_scene 清晰度预设")
    p_hub_render.add_argument("--transparent", action="store_true", help="manim_scene 输出透明通道 MOV")
    p_hub_render.add_argument("--scene-name", default=None, help="覆盖 manim_scene 的场景类名")
    p_hub_render.add_argument("--time-expr", default=None, help="覆盖 html_clip 的 JS 时间推进表达式")
    p_hub_render.add_argument("--query", default="", help="附加给 html_clip 的 URL 查询参数")
    p_hub_render.add_argument("--json", action="store_true", help="输出渲染结果 JSON")
    p_hub_render.set_defaults(func=cmd_hub)

    p_hub_rm = hub_sub.add_parser("remove", help="从自建组件库中移除指定组件")
    p_hub_rm.add_argument("id", help="自建组件 ID")
    p_hub_rm.set_defaults(func=cmd_hub)

    # ── 专业视觉黑话词典（264 动效/运镜/布光/画风黑话 + 48 套影像史流派） ──
    p_lex = sub.add_parser("lexicon", help="检索专业视觉黑话词典（264 条动效/运镜/布光/画风 + 48 套影像史流派，含物理参数 spec_en）")
    p_lex.add_argument("query", nargs="?", default="", help="检索词（中文/英文/编号 #001/流派名均可）")
    p_lex.add_argument("--get", default="", help="精确查词条：编号(#001) / slug(pop-in) / 中英文名")
    p_lex.add_argument("--pack", default=None, help="限定动效分类包（motion/camera/ui/lp/photo/artstyle/diagram 等）")
    p_lex.add_argument("--category", default=None, help="限定子分类（如 camera-movement / lighting / transitions）")
    p_lex.add_argument("--limit", type=int, default=5, help="返回条数（默认 5）")
    p_lex.add_argument("--show-spec", action="store_true", help="展示精确物理参数 spec_en")
    p_lex.add_argument("--suggest-for", default="", help="给一句口播文案，自动推荐贴合的黑话与流派")
    p_lex.add_argument("--packs", action="store_true", help="列出全部动效黑话分类包")
    p_lex.add_argument("--eras", action="store_true", help="列出影像史年代分区")
    p_lex.add_argument("--cin-cats", action="store_true", help="列出电影摄影黑话七大分类")
    p_lex.add_argument("--cin-category", default="", help="限定电影黑话分类（机位/运镜/布光/构图/镜头技术/风格/材质 等）")
    p_lex.add_argument("--code-cats", action="store_true", help="列出代码驱动视频风格分类")
    p_lex.add_argument("--code-category", default="", help="限定代码风格分类（canvas/footage/generated/webgl/svg_html 等）")
    p_lex.add_argument("--summary", action="store_true", help="输出词库资产概览")
    p_lex.set_defaults(func=cmd_lexicon)

    # ── 语音骨架与声画锚点 ──
    p_speech = sub.add_parser("speech", help="提取语音骨架（词级时间戳/气口停顿/人声重音峰/粗剪接缝）与定位词级开口时刻")
    p_speech.add_argument("project", help="项目目录")
    p_speech.add_argument("--locate", default="", help="在语音骨架中精确定位词/短语开口时刻（如「全绿通过」）")
    p_speech.add_argument("--start", type=float, default=None, help="定位词所在时间窗起点（秒）")
    p_speech.add_argument("--end", type=float, default=None, help="定位词所在时间窗终点（秒）")
    p_speech.add_argument("--snap", action="store_true", help="整屏切镜模式：前方 <=0.35s 有气口时早 120ms 吸进停顿")
    p_speech.add_argument("--offset-ms", type=float, default=0.0, help="叠字叠图触发微调偏移（毫秒）")
    p_speech.set_defaults(func=cmd_speech)

    # ── 声画同步导演画面稿工作流（语音与文案驱动画面：init -> AI 描写 -> validate -> compile） ──
    p_script = sub.add_parser("script", help="声画同步导演画面稿工作流（语音+文案驱动画面：先写画面效果稿，再编译组建视频）")
    script_sub = p_script.add_subparsers(dest="script_action", required=True)
    p_script_init = script_sub.add_parser("init", help="按语音骨架+黑话词典生成初始画面稿 visual_script.json / visual_script.md")
    p_script_init.add_argument("project", help="项目目录")
    p_script_init.add_argument("--pacing", default="curated", choices=["curated", "rich", "ultra"], help="节奏档位")
    p_script_init.add_argument("--aspect", default="16:9", help="画幅 16:9、9:16 或 3:4")
    p_script_init.add_argument("--editing-style", default="", help="剪辑节奏预设（xiaolin/hetongxue/mediastorm/koubo_pip）")
    p_script_init.add_argument(
        "--mode",
        default="hybrid_talking_head",
        choices=["hybrid_talking_head", "pure_motion", "cinema_3d", "motion_graphics"],
        help="片型制作模式（pure_motion/cinema_3d 免除纯代码占比与强制空镜门槛）",
    )
    p_script_init.add_argument("--overwrite", action="store_true", help="覆盖已存在的 visual_script.json")
    p_script_init.set_defaults(func=cmd_script)

    p_script_val = script_sub.add_parser("validate", help="校验画面稿：美术世界观/逐幕画面/黑话编号/语音锚点是否写实合法")
    p_script_val.add_argument("project", help="项目目录")
    p_script_val.set_defaults(func=cmd_script)

    p_script_comp = script_sub.add_parser("compile", help="编译画面稿：解析挂靠词与 ctx.cue 语音锚点、透传黑话 spec_en、产出定向组建清单并同步 storyboard.json")
    p_script_comp.add_argument("project", help="项目目录")
    p_script_comp.add_argument("--strict", action="store_true", help="校验不通过则中止编译")
    p_script_comp.add_argument("--no-storyboard", action="store_true", help="不同步 storyboard.json")
    p_script_comp.add_argument("--scenes-js", action="store_true", help="生成/覆盖带 ctx.cue(\"词\") 注释的起手 scenes.js")
    p_script_comp.set_defaults(func=cmd_script)

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
