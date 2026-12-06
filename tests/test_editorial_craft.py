"""口播剪辑决策引擎（src/koubo/editorial.py）与 planner/qa 融合能力单元测试。"""

from __future__ import annotations

import json
import math
import struct
import subprocess
import sys
import tempfile
import unittest
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from koubo.editorial import (  # noqa: E402
    check_edit_plan,
    detect_speech_pauses,
    estimate_words_from_script,
    extract_project_seams,
    fix_whisper_onsets,
    format_editorial_guide,
    load_editing_presets,
    resolve_edit_plan,
)
from koubo.planner import build_storyboard_plan  # noqa: E402
from koubo.qa import run_qa_audit  # noqa: E402


def _write_test_voice_wav(path: Path, speech_spans: list[tuple[float, float]], total_sec: float, sr: int = 16000) -> None:
    """生成带清晰发声与静音停顿的 16kHz 单声道测试人声 WAV。"""
    n = int(round(total_sec * sr))
    samples = [0] * n
    for a, b in speech_spans:
        ia = max(0, int(round(a * sr)))
        ib = min(n, int(round(b * sr)))
        for i in range(ia, ib):
            samples[i] = int(12000 * math.sin(2.0 * math.pi * 240.0 * i / sr))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(struct.pack(f"<{n}h", *samples))


class EditorialCraftTest(unittest.TestCase):
    def test_presets_and_guide_lookup(self) -> None:
        presets = load_editing_presets()
        for key in ("xiaolin", "hetongxue", "mediastorm", "koubo_pip", "kelip"):
            self.assertIn(key, presets)
        out = format_editorial_guide(style="all", sentence="数据,转折", prim="CUT.SCALE,GFX.BUILD")
        self.assertIn("小Lin说", out)
        self.assertIn("M.DATA", out)
        self.assertIn("M.TURN", out)
        self.assertIn("CUT.SCALE", out)
        self.assertIn("GFX.BUILD", out)

    def test_estimate_words_from_script(self) -> None:
        with tempfile.TemporaryDirectory(prefix="koubo_est_") as tmp:
            td = Path(tmp)
            script = td / "script.md"
            script.write_text(
                "标题：测试口播\n---\n# 段落一\n【备注】今天我们用 3 组真实数据看 AI 视频剪辑，但是别忘了停顿呼吸。\n",
                encoding="utf-8",
            )
            out_json = td / "words_estimated.json"
            res = estimate_words_from_script(script, cps=5.35, adlib=1.18, out_path=out_json)
            self.assertTrue(out_json.is_file())
            self.assertGreater(res["chunks"], 2)
            self.assertGreater(res["duration"], 3.0)
            # 确认前置配置块与【备注】已被剔除
            joined = "".join(w["word"] for w in res["words"])
            self.assertNotIn("标题", joined)
            self.assertNotIn("备注", joined)
            self.assertIn("真实数据", joined)

    def test_resolve_with_voice_gate_onset_fix_snap_and_seams(self) -> None:
        with tempfile.TemporaryDirectory(prefix="koubo_res_") as tmp:
            proj = Path(tmp)
            # 0.0-1.2 发声，1.2-1.8 静音停顿，1.8-4.5 发声，4.5-5.0 静音停顿，5.0-7.5 发声
            wav = proj / "voice-cut.wav"
            _write_test_voice_wav(wav, [(0.05, 1.20), (1.80, 4.50), (5.00, 7.50)], total_sec=7.8)

            runs, gstat = detect_speech_pauses(wav, t0=0.0, t1=7.8)
            self.assertGreater(gstat["silence_share"], 0.10)
            self.assertTrue(any(s <= 1.5 <= e for s, e in runs))

            # 模拟 Whisper 把 "增长" 错误拉长进了 [1.2, 1.8] 停顿里
            transcript = {
                "segments": [
                    {
                        "id": 0,
                        "start": 0.05,
                        "end": 1.20,
                        "text": "大家好今天看数据",
                        "words": [
                            {"word": "大家好", "start": 0.05, "end": 0.50},
                            {"word": "今天看数据", "start": 0.50, "end": 1.20},
                        ],
                    },
                    {
                        "id": 1,
                        "start": 1.35,
                        "end": 4.50,
                        "text": "增长达到了300%非常夸张",
                        "words": [
                            {"word": "增长", "start": 1.35, "end": 2.15},
                            {"word": "达到了", "start": 2.15, "end": 2.80},
                            {"word": "300%", "start": 2.80, "end": 3.60},
                            {"word": "非常夸张", "start": 3.60, "end": 4.50},
                        ],
                    },
                    {
                        "id": 2,
                        "start": 5.00,
                        "end": 7.50,
                        "text": "但是其实背后原因很简单",
                        "words": [
                            {"word": "但是", "start": 5.00, "end": 5.45},
                            {"word": "其实背后原因很简单", "start": 5.45, "end": 7.50},
                        ],
                    },
                ]
            }
            (proj / "transcript.json").write_text(json.dumps(transcript, ensure_ascii=False), encoding="utf-8")

            # 模拟粗剪留下的接缝：4.00s 处有一条接缝（此时主讲在画面外，不受影响）以及 6.50s 处（此时主讲在画面上且未盖，应告警）
            (proj / "cut_raw.mp4").write_bytes(b"stub")
            (proj / "roughcut_plan.json").write_text(
                json.dumps({"keep_intervals": [[0.0, 4.0], [5.0, 7.5], [8.0, 9.3]]}, ensure_ascii=False),
                encoding="utf-8",
            )
            seams, _ = extract_project_seams(proj, w0=0.0, w1=7.8)
            self.assertEqual(seams, [4.0, 6.5])

            plan = {
                "style": "xiaolin",
                "fps": 30,
                "no_edit": [{"at": "非常夸张", "why": "陪衬句，感叹不配字图"}],
                "events": [
                    {"id": "e001", "at": "大家好", "layer": "base", "host": True, "why": "开头直接进口播，主讲整屏"},
                    {
                        "id": "e002",
                        "at": "增长",
                        "layer": "base",
                        "prim": "CUT.HARD",
                        "content": ["GFX.CHART"],
                        "template": "cinema_stage_chart",
                        "show": "增长趋势柱状图",
                        "why": "数据句：把数字画成图（小Lin说 58% 出图）",
                    },
                    {
                        "id": "e003",
                        "at": "300%",
                        "layer": "overlay",
                        "prim": "TXT.NUMBER",
                        "until": "cut",
                        "show": "巨型数字 300%",
                        "why": "数据句：数字强调",
                    },
                    {
                        "id": "e004",
                        "with": "e002",
                        "layer": "sound",
                        "show": "framed_media_glide",
                        "why": "切出主讲进数据图表引导音",
                    },
                    {
                        "id": "e005",
                        "at": "但是",
                        "layer": "base",
                        "host": True,
                        "why": "转折句：切回主讲（小Lin说转折 43% 切回主讲）",
                    },
                ],
            }
            plan_path = proj / "edit_plan.json"
            plan_path.write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")

            res = resolve_edit_plan(plan_path, project_dir=proj)
            self.assertGreaterEqual(res["onsets_fixed"], 1)
            by_id = {e["id"]: e for e in res["events"]}
            # e002 修正开口到 ~1.80s 且因停顿后提前 ~117ms 落进停顿里 (~1.67s)
            self.assertTrue(by_id["e002"]["pause_initial"])
            self.assertTrue(by_id["e002"]["in_pause"])
            self.assertLess(by_id["e002"]["t"], 1.80)
            self.assertGreater(by_id["e002"]["t"], 1.55)
            # e003 在句中，接近 2.80s
            self.assertFalse(by_id["e003"]["pause_initial"])
            self.assertAlmostEqual(by_id["e003"]["t"], 2.767, delta=0.08)
            # e004 同步 e002
            self.assertEqual(by_id["e004"]["frame"], by_id["e002"]["frame"])
            # 6.50s 接缝此时主讲已切回（e005 ~4.87s），应触发粗剪接缝告警
            self.assertTrue(any("粗剪接缝" in w and "6.5" in w for w in res["warnings"]))
            self.assertTrue(Path(res["plan_md_path"]).is_file())

            # 对标检查
            chk = check_edit_plan(res["resolved_json_path"], style="xiaolin")
            self.assertEqual(chk["style"], "xiaolin")
            self.assertGreater(len(chk["rows"]), 5)

    def test_storyboard_check_planner_and_qa_integration(self) -> None:
        with tempfile.TemporaryDirectory(prefix="koubo_sb_ed_") as tmp:
            proj = Path(tmp)
            (proj / "subtitles.json").write_text(
                json.dumps(
                    [
                        {"start": 0.0, "end": 3.0, "text": "大家好我们看核心数据"},
                        {"start": 3.0, "end": 6.5, "text": "效率提升了300%"},
                        {"start": 6.5, "end": 10.0, "text": "但是大家容易踩坑"},
                    ],
                    ensure_ascii=False,
                ),
                encoding="utf-8",
            )
            sb = {
                "meta": {
                    "aesthetic": "editorial_mono",
                    "editing_style": "xiaolin",
                    "aspect": "16:9",
                    "no_presenter": True,
                    "no_edit": [{"at": "很容易理解", "why": "陪衬句留白"}],
                },
                "audio": {"bgm_enabled": False, "sfx_cues": []},
                "scenes": [
                    {
                        "start": 0.0,
                        "end": 3.0,
                        "template": "kinetic_stamp_pop",
                        "theme": "dark",
                        "anchor_word": "核心数据",
                        "sentence_type": "M.HOOK",
                        "why": "钩子句：开场直接砸屏",
                        "data": {"title": "核心数据"},
                    },
                    {
                        "start": 3.0,
                        "end": 6.5,
                        "template": "counter_equation",
                        "theme": "light",
                        "anchor_word": "300%",
                        "sentence_type": "M.DATA",
                        "why": "数据句：大数字滚停",
                        "data": {"title": "效率提升", "metric": "300%"},
                    },
                    {
                        "start": 6.5,
                        "end": 10.0,
                        "template": "myth_buster",
                        "theme": "dark",
                        "anchor_word": "但是",
                        "sentence_type": "M.TURN",
                        "why": "转折句：破立反转",
                        "enter_transition": {"kind": "curtain_up", "dur_ms": 380},
                        "data": {"title": "踩坑反转"},
                    },
                ],
                "media_clips": [],
            }
            sb_path = proj / "storyboard.json"
            sb_path.write_text(json.dumps(sb, ensure_ascii=False, indent=2), encoding="utf-8")

            # 1) check_edit_plan 直接支持 storyboard.json
            chk = check_edit_plan(proj, style="xiaolin")
            self.assertEqual(chk["source_kind"], "storyboard")
            self.assertEqual(chk["duration"], 10.0)

            # 2) planner 渲染挂词、why、editing_style 与 no_edit
            plan_res = build_storyboard_plan(proj, write=True)
            md_txt = Path(plan_res["plan_md_path"]).read_text(encoding="utf-8")
            self.assertIn("xiaolin", md_txt)
            self.assertIn("**核心数据**", md_txt)
            self.assertIn("故意不剪的留白句", md_txt)

            # 3) qa 接入 editorial_text_dwell / editorial_transition_restraint / editorial_audit
            qa = run_qa_audit(proj, mode="plan", strict=False)
            chk_ids = {c["id"]: c["severity"] for c in qa["checks"]}
            self.assertEqual(chk_ids.get("editorial_text_dwell"), "pass")
            self.assertEqual(chk_ids.get("editorial_transition_restraint"), "pass")
            self.assertIn("editorial_audit", qa["metrics"])

    def test_resolve_warns_on_short_overlay_settle_and_thin_why(self) -> None:
        with tempfile.TemporaryDirectory(prefix="koubo_warn_") as tmp:
            proj = Path(tmp)
            words = [
                {"word": "今天", "start": 0.0, "end": 0.4},
                {"word": "聊聊", "start": 0.4, "end": 0.9},
                {"word": "核心", "start": 1.0, "end": 1.4},
                {"word": "方案", "start": 1.5, "end": 2.0},
                {"word": "总结", "start": 2.1, "end": 3.5},
            ]
            (proj / "words-cut.json").write_text(json.dumps(words, ensure_ascii=False), encoding="utf-8")
            plan = {
                "style": "xiaolin",
                "events": [
                    {"id": "e1", "at": "今天", "layer": "base", "host": True, "why": "画面好看"},
                    {"id": "e2", "at": "核心", "layer": "overlay", "prim": "TXT.KEYWORD", "until": "cut", "why": "数据句"},
                    {"id": "e3", "at": "方案", "layer": "base", "prim": "CUT.HARD", "why": "论点"},
                    {"id": "e4", "at": "总结", "layer": "base", "host": True, "why": "结尾"},
                ],
            }
            p_path = proj / "edit_plan.json"
            p_path.write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
            res = resolve_edit_plan(p_path, project_dir=proj, words_path=proj / "words-cut.json")
            joined_w = "\n".join(res["warnings"])
            self.assertIn("叠字/图仅停", joined_w)
            self.assertIn("缺少句子语义依据", joined_w)

    def test_qa_editorial_warns_on_violations(self) -> None:
        with tempfile.TemporaryDirectory(prefix="koubo_qa_warn_") as tmp:
            proj = Path(tmp)
            import shutil

            fixture_clip = ROOT / "tests" / "fixtures" / "grammar_smoke" / "assets" / "clip_720p.mp4"
            shutil.copy2(fixture_clip, proj / "cut.mp4")
            (proj / "subtitles.json").write_text(
                json.dumps([{"start": 0.0, "end": 8.0, "text": "测试转场和短镜头告警"}], ensure_ascii=False),
                encoding="utf-8",
            )
            (proj / "cut_report.json").write_text(
                json.dumps({"skipped": False, "keep_intervals": [[0.0, 3.5], [4.5, 9.0]]}, ensure_ascii=False),
                encoding="utf-8",
            )
            sb = {
                "meta": {"aesthetic": "saas_violet", "aspect": "16:9", "no_presenter": False},
                "audio": {"bgm_enabled": False, "sfx_cues": []},
                "person": [{"t": 0.0, "mode": "full"}],
                "scenes": [
                    {"start": 0.0, "end": 0.6, "template": "title_card", "theme": "dark", "enter_transition": {"kind": "fade"}, "data": {"title": "太短"}},
                    {"start": 0.6, "end": 2.6, "template": "bullets", "theme": "light", "enter_transition": {"kind": "curtain_up"}, "data": {"items": ["A"]}},
                    {"start": 2.6, "end": 5.2, "template": "quote", "theme": "dark", "enter_transition": {"kind": "radial_wipe"}, "data": {"quote": "B"}},
                    {"start": 5.2, "end": 8.0, "template": "metrics", "theme": "light", "data": {"items": []}},
                ],
                "media_clips": [],
            }
            (proj / "storyboard.json").write_text(json.dumps(sb, ensure_ascii=False), encoding="utf-8")
            qa = run_qa_audit(proj, mode="plan", strict=False)
            chk_ids = {c["id"]: c["severity"] for c in qa["checks"]}
            self.assertEqual(chk_ids.get("editorial_text_dwell"), "warn")
            self.assertEqual(chk_ids.get("editorial_transition_restraint"), "warn")
            self.assertEqual(chk_ids.get("editorial_seam_cover"), "warn")

    def test_no_presenter_hides_person_in_compose_and_jianying(self) -> None:
        from koubo.compose import _build_person_timeline
        from koubo.jianying import _build_person_segments

        sb = {"meta": {"no_presenter": True}, "scenes": []}
        tl = _build_person_timeline(sb, 1080, 1920, 1080, 1920)
        self.assertEqual(len(tl), 1)
        self.assertEqual(tl[0]["mode"], "hidden")
        segs = _build_person_segments(sb, 10_000_000)
        self.assertEqual(segs, [])

    def test_cli_editplan_guide_runs(self) -> None:
        proc = subprocess.run(
            [sys.executable, str(ROOT / "make_video.py"), "editplan", "guide", "--style", "mediastorm", "--sentence", "设问"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )
        self.assertIn("影视飓风", proc.stdout)
        self.assertIn("M.QUESTION", proc.stdout)


if __name__ == "__main__":
    unittest.main()
