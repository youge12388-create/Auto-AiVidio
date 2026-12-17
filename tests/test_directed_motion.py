"""End-to-end checks for speech-driven actions, media assignment and actual motion."""
import json
import sys
import tempfile
import unittest
from unittest.mock import patch
import hashlib
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from koubo import acceptance_gate as gate, matcher, visual_script as script, scaffold


class DirectedMotionTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def save(self, name, value):
        (self.root / name).write_text(json.dumps(value, ensure_ascii=False), encoding="utf8")

    def test_select_fresh_alternative_and_skip_identical_copy(self):
        files = ["old.mp4", "fresh.mp4", "copy.mp4", "other.mp4"]
        for name, content in zip(files, [b"old", b"yes", b"yes", b"other"]):
            (self.root / name).write_bytes(content)
        self.save("content_match_plan.json", {"slots": [
            dict(start=0, end=3, matched_candidates={"videos": files[:2]}),
            dict(start=3, end=6, matched_candidates={"videos": files[2:]})]})
        scenes = [dict(start=t, end=t+3) for t in (0,3)]
        recent = {hashlib.sha256(b"old").hexdigest(): ["previous"]}
        with patch("koubo.stock.get_recent_broll_usage", return_value=recent):
            clips, _ = scaffold.assign_scene_media(self.root, scenes, 1920, 1080, True, directed=True)
        self.assertEqual([c["src"] for c in clips], ["fresh.mp4", "other.mp4"])

    def test_match_plan_does_not_discard_fresh_second_choice(self):
        hits = [{"file": "old.mp4", "sha256": "old"}, {"file": "new.mp4", "sha256": "fresh"}]
        with patch("koubo.stock.get_recent_broll_usage", return_value={"old": ["prior"]}), \
             patch.object(matcher, "fetch_stock_assets", return_value={"candidates": hits}):
            plan = matcher.match_project_assets(self.root, text_override="检查代码", external_stock=True,
                                                auto_promote=False, max_image_themes=0)
        self.assertEqual(plan["slots"][0]["matched_candidates"]["videos"], ["new.mp4"])

    def test_state_follows_other_amounts_and_other_tasks(self):
        lines = ["写代码，报错", "满两百免邮，刚好两百，仍然收运费", "大于号改成大于等于",
                 "一百九十九元收运费，两百元免邮", "全部通过"]
        self.save("subtitles.json", [dict(text=t,start=i*6,end=i*6+5) for i,t in enumerate(lines)])
        script.init_visual_script(self.root, direct=True)
        script.compile_visual_script(self.root, strict=True)
        sb = json.loads((self.root/"storyboard.json").read_text(encoding="utf8"))
        self.assertTrue(script.validate_visual_script(self.root, storyboard=sb)["ok"])
        shots = sb["scenes"]
        objects = [c["visual"] for s in shots for c in s["speech_cues"]]
        self.assertEqual(objects[0]["subject"]["limit"], "200")
        self.assertEqual(objects[-1]["subject"]["rows"], [["199元","收运费"],["200元","免邮"]])
        self.save("subtitles.json", [dict(start=0,end=4,text="输入会议纪要，点击运行，测试失败")])
        script.init_visual_script(self.root, direct=True, overwrite=True)
        script.compile_visual_script(self.root, strict=True)
        resolved = json.loads((self.root/"visual_script.resolved.json").read_text(encoding="utf8"))
        last = resolved["shots"][-1]["speech_cues"][-1]["visual"]
        self.assertEqual(last["subject"]["type"], "run")
        self.assertNotIn("200", str(last))

    def test_spoken_units_and_rounded_scene_starts(self):
        lines = ["降到百分之一", "24小时全天在线", "节省 90% 的时间", "提高二十倍", "WorkBuddy"]
        self.save("subtitles.json", [dict(text=t, start=i*6+.018, end=i*6+5) for i,t in enumerate(lines)])
        shots = script.init_visual_script(self.root, direct=True)["visual_script"]["shots"]
        labels = [c["visual"]["label"] for s in shots for c in s["speech_cues"]]
        self.assertEqual(labels, ["1%", "24小时", "90%", "20倍", "WorkBuddy"])

    def test_direct_compile_keeps_editorial_aspect(self):
        self.save("subtitles.json", [dict(start=0, end=4, text="微信群消息同步到待办")])
        script.init_visual_script(self.root, direct=True, aspect="3:4")
        script.compile_visual_script(self.root, strict=True)
        meta = json.loads((self.root/"storyboard.json").read_text(encoding="utf8"))["meta"]
        self.assertEqual((meta["aspect"], meta["width"], meta["height"]), ("3:4",1080,1440))

    def test_compare_thresholds_without_hardcoding_an_amount(self):
        self.save("subtitles.json", [dict(start=0,end=5,text="满两百免单，刚好两百，仍然扣款")])
        sh = script.init_visual_script(self.root, direct=True)["visual_script"]["shots"][0]
        self.assertEqual([c["visual"]["label"] for c in sh["speech_cues"]], ["200", "200", "扣款"])
        self.assertEqual(sh["speech_cues"][1]["occurrence"], 2)
        self.assertEqual(sh["speech_cues"][2]["visual"]["kind"], "error")

    def test_recompile_refreshes_untouched_generated_code(self):
        self.save("subtitles.json", [dict(start=0, end=4, text="点击按钮")])
        script.init_visual_script(self.root, direct=True)
        script.compile_visual_script(self.root, strict=True)
        v = json.loads((self.root/"visual_script.json").read_text(encoding="utf8"))
        v["shots"][0]["id"] = "opening"
        self.save("visual_script.json", v)
        script.compile_visual_script(self.root, strict=True)
        self.assertIn('defineScene("opening"', (self.root/"scenes.js").read_text(encoding="utf8"))

    def test_match_plan_reaches_directed_scene_and_preserves_edits(self):
        self.save("subtitles.json", [dict(start=0, end=4, text="检查报错再修改")])
        self.save("content_match_plan.json", {"slots": [
            dict(start=0, end=4, matched_candidates={"videos":["missing.mp4", "clip.mp4"]})]})
        writer = cv2.VideoWriter(str(self.root/"clip.mp4"), cv2.VideoWriter_fourcc(*"mp4v"), 10, (640,360))
        for _ in range(42):
            writer.write(np.full((360,640,3),110,np.uint8))
        writer.release()
        script.init_visual_script(self.root, direct=True)
        script.compile_visual_script(self.root, strict=True)
        sb = json.loads((self.root/"storyboard.json").read_text(encoding="utf8"))
        self.assertEqual([m["src"] for m in sb["media_clips"]], ["clip.mp4"])
        self.assertEqual(sb["scenes"][0]["layer"], "media_sandwich")
        self.assertTrue(sb["scenes"][0]["focus_zooms"])
        sb["media_clips"][0]["layout"] = "framed_center"
        self.save("storyboard.json", sb)
        script.compile_visual_script(self.root, strict=True)
        self.assertEqual(json.loads((self.root/"storyboard.json").read_text(encoding="utf8"))["media_clips"], sb["media_clips"])

    def test_actions_win_over_generic_topics(self):
        for phrase, term in [("AI 自动测试代码，修复报错", "debug"),
                             ("AI 整理会议记录生成表格", "spreadsheet"),
                             ("让 AI 把群聊消息同步到待办", "messag")]:
            with self.subTest(phrase=phrase):
                slot = matcher.analyze_content_slots([dict(start=0, end=4, text=phrase)])[0]
                self.assertIn(term, slot["video_queries"][0])
                self.assertNotIn("robotic arm technology", slot["video_queries"])

    def test_carry_across_shots_and_no_false_success(self):
        lines = ["输入提示词", "逐渐变长", "然后划掉", "测试没有通过", "小于号改成小于等于"]
        self.save("subtitles.json", [dict(text=t, start=i*6, end=i*6+5) for i,t in enumerate(lines)])
        shots = script.init_visual_script(self.root, direct=True)["visual_script"]["shots"]
        states = [s["speech_cues"][-1]["visual"] for s in shots]
        self.assertEqual(states[2]["label"], "提示词")
        self.assertNotEqual(states[3]["kind"], "check")
        self.assertEqual(states[4]["change"], ["<", "<="])

    def test_report_missing_motion_even_if_title_is_visible(self):
        self.save("subtitles.json", [dict(start=0, end=2, text="每月成本减少50元")])
        script.init_visual_script(self.root, direct=True)
        script.compile_visual_script(self.root, strict=True)
        sb = json.loads((self.root / "storyboard.json").read_text(encoding="utf8"))
        file = self.root / "scenes.js"
        g2, _ = gate.run_gates_2_and_3_runtime_audit(self.root, sb, sample_fps=2)
        self.assertGreater(g2["subject_probes_checked"], 0)
        self.assertEqual(next(c["severity"] for c in g2["checks"] if c["id"]=="gate2_key_payoff_delivery"), "pass")
        file.write_text(file.read_text(encoding="utf8").replace("layer.append(art);", ""), encoding="utf8")
        g2, _ = gate.run_gates_2_and_3_runtime_audit(self.root, sb, sample_fps=2)
        self.assertEqual(next(c["severity"] for c in g2["checks"] if c["id"]=="gate2_key_payoff_delivery"), "fail")

    def test_every_cue_and_explicit_point_survives(self):
        cues = [dict(id=str(i), t=i * .3, at_word="动作") for i in range(1, 31)]
        sb = {"scenes": [dict(id="a", start=0, end=10, speech_cues=cues)],
              "payoff_manifest": [{"t": 1.21, "expected_tokens": ["12"]}]}
        pts = gate._build_payoff_probe_points(self.root, sb, 10)
        self.assertEqual(len(pts), 31)
        self.assertEqual(pts[-1]["t"], 9)
        self.assertTrue(any(p["expected_tokens"] == ["12"] for p in pts))

    def test_static_clips_and_cut_do_not_pass_as_motion(self):
        path = self.root / "still.mp4"
        writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 20, (320, 180))
        for i in range(80):
            writer.write(np.full((180, 320, 3), 40 if i < 40 else 210, np.uint8))
        writer.release()
        scenes = [dict(id=str(i), start=i*2, end=i*2+2) for i in range(2)]
        sb = {"meta": {"duration": 4, "no_presenter": True}, "scenes": scenes,
              "media_clips": [dict(src="still.mp4", start=0, end=4, layout="full")]}
        g2, g3 = gate.run_gates_2_and_3_runtime_audit(self.root, sb, video_path=path)
        checks = {c["id"]: c["severity"] for c in g2["checks"] + g3["checks"]}
        self.assertNotEqual(checks["gate2_key_payoff_delivery"], "pass")
        self.assertEqual(checks["gate3_dead_ppt"], "fail")
        self.assertEqual(checks["gate3_opening_hook"], "fail")
        self.assertEqual(g3["opening_peak_diff"], 0)

    def test_direct_and_compile_multiple_subjects(self):
        for words, kind in [("每月成本从120元降到30元", "measure"),
                            ("微信群消息自动同步到待办列表", "flow"),
                            ("执行测试发现报错，修改后测试通过", "check")]:
            with self.subTest(words=words):
                self.save("subtitles.json", [dict(start=0, end=4, text=words)])
                v = script.init_visual_script(self.root, direct=True, overwrite=True)["visual_script"]
                self.assertTrue(script.validate_visual_script(self.root)["ok"])
                script.compile_visual_script(self.root, strict=True)
                sb = json.loads((self.root / "storyboard.json").read_text(encoding="utf8"))
                cues = sb["scenes"][0]["speech_cues"]
                self.assertIn(kind, [c["visual"]["kind"] for c in cues])
                self.assertTrue(all(c["matched_speech"] for c in cues))
                self.assertTrue(v["shots"][0]["attention"]["cue"])
                js = self.root / "scenes.js"
                self.assertTrue(js.is_file())
                js.write_text("// custom", encoding="utf8")
                script.compile_visual_script(self.root, strict=True)
                scaffold.generate_scaffold(self.root)
                self.assertEqual(js.read_text(encoding="utf8"), "// custom")
                js.unlink()
                scaffold.generate_scaffold(self.root)
                self.assertNotIn("scene-placeholder", js.read_text(encoding="utf8"))
                js.unlink()
                v["shots"][0]["speech_cues"][0]["visual"] = {"kind": "unknown"}
                self.assertFalse(script.validate_visual_script(self.root, script_data=v)["ok"])
