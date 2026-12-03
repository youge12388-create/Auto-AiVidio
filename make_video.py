"""AI 口播全自动定制剪辑工具命令行入口：prep | roughcut | match | stock | capture | catalog | ledger | stills | sheet | verify | render | draft。"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

# 确保可以直接导入 src/koubo
ROOT_DIR = Path(__file__).resolve().parent
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from koubo.asr import transcribe_video  # noqa: E402
from koubo.compose import export_stills, render_final_video  # noqa: E402
from koubo.config import resolve_ffmpeg_binaries  # noqa: E402
from koubo.face import detect_video_face  # noqa: E402
from koubo.jianying import export_jianying_draft  # noqa: E402
from koubo.ledger import build_footage_ledger  # noqa: E402
from koubo.matcher import get_engine_capabilities, match_project_assets  # noqa: E402
from koubo.probe import probe_video  # noqa: E402
from koubo.qa import generate_contact_sheet, run_qa_audit  # noqa: E402
from koubo.receipts import capture_topic_receipt, capture_web_receipt  # noqa: E402
from koubo.roughcut import analyze_roughcut, apply_roughcut, restore_roughcut  # noqa: E402
from koubo.silence import cut_silences  # noqa: E402
from koubo.stock import fetch_public_clip_ytdlp, fetch_stock_assets, seed_local_library_from_workspace  # noqa: E402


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

    print(f"[prep] 1/4 探测原片: {input_path}")
    info = probe_video(input_path)
    (proj / "probe.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"       原片信息: {info['width']}x{info['height']} @ {info['fps']}fps, 时长 {info['duration']:.2f}s")

    cut_path = proj / "cut.mp4"
    print(f"[prep] 2/4 静音切除 (no_cut={args.no_cut}, noise_db={args.noise_db}) -> {cut_path}")
    cut_res = cut_silences(input_path, cut_path, noise_db=args.noise_db, no_cut=args.no_cut)
    (proj / "cut_report.json").write_text(
        json.dumps(cut_res, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(
        f"       静音处理完成: 原长 {cut_res['original_duration']:.2f}s -> 现长 {cut_res['cut_duration']:.2f}s "
        f"(保留 {len(cut_res['keep_intervals'])} 段)"
    )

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

    frame_mid = proj / "frame_mid.jpg"
    print(f"[prep] 4/5 抽取中间帧 -> {frame_mid}")
    _extract_mid_frame(cut_path, frame_mid, cut_res["cut_duration"])

    if not args.no_face_detect:
        print("[prep] 5/5 多帧自动检测主讲人人脸构图...")
        face_res = detect_video_face(cut_path, out_json=proj / "face_detect.json")
        info["detected_face"] = face_res["face"]
        (proj / "probe.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
        print(
            f"       人脸定位 ({face_res['method']}, {face_res['hit_frames']}/{face_res['sampled_frames']} 帧, "
            f"conf={face_res['confidence']}): meta.face = {json.dumps(face_res['face'])}"
        )
    print("[prep] 全部预处理步骤已完成。")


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
    print(f"[render] 开始渲染成片: {proj}")
    res = render_final_video(proj, use_cache=not args.no_cache)
    print(
        f"[render] 完成! 输出: {res['output_path']}\n"
        f"         纯净舞台轨: {res['stage_clean_path']}\n"
        f"         原生 B-roll 片段: {res.get('broll_clips_count', 0)} 段 | 共写入 {res['frames']} 帧 | 耗时 {res['elapsed_sec']}s\n"
        f"         成片规格: {res['probe']['width']}x{res['probe']['height']} @ {res['probe']['fps']}fps, "
        f"时长 {res['probe']['duration']:.2f}s"
    )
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


def _print_qa_summary(qa_res: dict) -> None:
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
    for c in qa_res["checks"]:
        mark = "✓" if c["severity"] == "pass" else ("⚠" if c["severity"] == "warn" else "✗")
        print(f"  {mark} [{c['category']}/{c['id']}] {c['detail']}")
        if c.get("fix_hint") and c["severity"] != "pass":
            print(f"      -> 修复建议: {c['fix_hint']}")
    print(f"  报告路径: {qa_res['report_path']}")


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

    print(f"[stock] 检索 {args.kind} B-roll 素材: {args.query!r} (aggregate={args.aggregate}, promote={args.promote}) ...")
    res = fetch_stock_assets(
        proj,
        query=args.query,
        kind=args.kind,
        count=args.count,
        provider=args.provider,
        aggregate=args.aggregate,
        auto_promote=args.promote,
    )
    print(f"[stock] 已获取 {res['count']} 份候选素材 (来源: {res['provider']}) -> {res['dir']}")
    for c in res["candidates"]:
        dur_hint = f", {c['duration_sec']}s" if c.get("duration_sec") else ""
        print(f"  - {c['file']} ({c.get('license', '')}{dur_hint})")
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


def cmd_catalog(args: argparse.Namespace) -> None:
    if args.seed:
        seeded = seed_local_library_from_workspace()
        print(f"[catalog] 已从工作区历史项目入库共享池: 视频 {seeded['videos']} 段, 图片 {seeded['images']} 张")
    caps = get_engine_capabilities()
    ca = caps.get("custom_audio") or {}
    print(
        f"=== Auto-AiVidio 全量特效与多源素材能力清单 ===\n"
        f"  • 通用动态舞台特效原语: {caps['stage_effects_count']} 套 (+ 项目轻量 custom_stage.js/css 插件扩展)\n"
        f"  • 内置拟真与科技微音效: {caps['sfx_count']} 类 (其中 custom 真实 Foley 实录覆盖 {ca.get('custom_sfx_count', 0)} 类)\n"
        f"  • 情绪背景音乐 BGM 曲库: {len(caps['bgm_styles'])} 套 ({', '.join(caps['bgm_styles'])} | custom 真实曲库 {ca.get('custom_bgm_count', 0)} 首)\n"
        f"  • 支持画幅规格: 16:9 横屏 (1920x1080) & 9:16 竖屏 (1080x1920, meta.aspect='9:16')\n"
        f"  • 就绪视频检索源: {', '.join(caps['providers_ready']['video'])}\n"
        f"  • 就绪图片检索源: {', '.join(caps['providers_ready']['image'])}\n"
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
    print(f"[sheet] 生成全片审片接触表 (from_final={args.from_final})...")
    res = generate_contact_sheet(proj, from_final=args.from_final)
    print(
        f"[sheet] 完成! 共覆盖 {res['slots_count']} 镜\n"
        f"        网格大图: {res['contact_sheet_jpg']}\n"
        f"        交互网页: {res['contact_sheet_html']}"
    )


def cmd_verify(args: argparse.Namespace) -> None:
    proj = Path(args.project).resolve()
    qa_res = run_qa_audit(proj, mode=args.mode, strict=False)
    _print_qa_summary(qa_res)
    if args.strict and qa_res["status"] != "pass":
        sys.exit(2)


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

    p_prep = sub.add_parser("prep", help="探测原片、切除静音、热词 ASR 转写、抽帧并自动定位人脸")
    p_prep.add_argument("project", help="项目目录，如 projects/my_video")
    p_prep.add_argument("--no-cut", action="store_true", help="跳过静音切除，直接复制 input.mp4")
    p_prep.add_argument("--noise-db", default="-35dB", help="静音检测阈值，默认 -35dB")
    p_prep.add_argument("--model", default="small", help="faster-whisper 模型尺寸，默认 small")
    p_prep.add_argument("--hotwords", default=None, help="逗号分隔的专有名词热词，如 'Muse,BOSS直聘,Antigravity'（也会自动读取项目 hotwords.txt）")
    p_prep.add_argument("--no-denoise-asr", action="store_true", help="关闭 ASR 转写前的轻量滤波降噪")
    p_prep.add_argument("--no-face-detect", action="store_true", help="跳过多帧自动人脸构图定位")
    p_prep.set_defaults(func=cmd_prep)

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
    p_render.add_argument("--verify", action="store_true", help="渲染后自动执行 8 维 QA 验收并生成审片接触表")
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
    p_stock.add_argument("--provider", default=None, help="强制指定来源（local/pexels/pixabay/openverse/wikimedia/nasa/archive/freesound）")
    p_stock.add_argument("--aggregate", action="store_true", help="跨多个可用源并发聚合拉满候选数量")
    p_stock.add_argument("--promote", action="store_true", help="将拉取到的合格外部素材自动去重入库至全局共享池 assets/broll_library")
    p_stock.add_argument("--ytdlp-url", default=None, help="可选：使用本机 yt-dlp 拉取公开视频源")
    p_stock.add_argument("--start-sec", type=float, default=None, help="配合 --ytdlp-url 指定起始秒数")
    p_stock.add_argument("--end-sec", type=float, default=None, help="配合 --ytdlp-url 指定结束秒数")
    p_stock.set_defaults(func=cmd_stock)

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

    p_match = sub.add_parser("match", help="按逐字稿内容语义优先匹配自有素材与 51 套高定 SaaS 组件（默认克制外部截图与网抓空镜）")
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
    p_match.add_argument("--text", default=None, help="可选：在尚未运行 prep 时直接传入一段口播文案做匹配测试")
    p_match.set_defaults(func=cmd_match)

    p_cat = sub.add_parser("catalog", help="查看全量 51 套舞台特效、36 类微音效、多源渠道与共享池库存")
    p_cat.add_argument("--seed", action="store_true", help="顺便将工作区历史项目中的实拍素材沉淀入库至 assets/broll_library")
    p_cat.add_argument("--verbose", action="store_true", help="打印全部特效与音效明细表")
    p_cat.set_defaults(func=cmd_catalog)

    p_ledger = sub.add_parser("ledger", help="生成/校验素材防复用台账 footage-ledger.json")
    p_ledger.add_argument("project", help="项目目录，如 projects/my_video")
    p_ledger.add_argument("--no-write", action="store_true", help="仅检查不写盘")
    p_ledger.add_argument("--strict", action="store_true", help="发现复用或缺失时返回非零退出码")
    p_ledger.set_defaults(func=cmd_ledger)

    p_sheet = sub.add_parser("sheet", help="生成全片审片接触表 contact_sheet.jpg 与 contact_sheet.html")
    p_sheet.add_argument("project", help="项目目录，如 projects/my_video")
    p_sheet.add_argument("--from-final", action="store_true", help="直接从成片 output/final.mp4 抽帧")
    p_sheet.set_defaults(func=cmd_sheet)

    p_verify = sub.add_parser("verify", help="运行 8 维自动化质量验收门禁，输出 qa_report.json")
    p_verify.add_argument("project", help="项目目录，如 projects/my_video")
    p_verify.add_argument("--mode", default="full", choices=["plan", "full"], help="plan=渲染前预检，full=成片全量验收")
    p_verify.add_argument("--strict", action="store_true", help="不通过时以非零退出码阻断流水线")
    p_verify.set_defaults(func=cmd_verify)

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
