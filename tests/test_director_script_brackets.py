from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from koubo.tts import format_script_for_speech, parse_director_script
from koubo.visual_script import init_visual_script


class TestDirectorScriptBrackets(unittest.TestCase):
    def test_strip_standalone_and_inline_director_notes_keep_normal_parens(self) -> None:
        raw = """
# 测试脚本
（开场0.5s暗房光缝破黑，预备蓄力 #001）
为什么同样的AI（人工智能），别人做出的片子不像PPT？
（黑底正中唯一焦点Staging：3帧盖章砸落弹簧砸出“不像PPT”，慢入慢出落定后纹丝不动 #012）
差距不在工具，在打开AI之前那20秒。（运镜：微距推近至大数字20秒，前景失焦让位）
"""
        parsed = parse_director_script(raw)
        self.assertTrue(parsed["has_director_notes"])
        self.assertEqual(len(parsed["entries"]), 2)

        spoken = format_script_for_speech(raw)
        # 括号里的导演/行话内容绝不进配音
        self.assertNotIn("光缝破黑", spoken)
        self.assertNotIn("盖章砸落", spoken)
        self.assertNotIn("#012", spoken)
        self.assertNotIn("微距推近", spoken)
        # 普通行内口播括号保留
        self.assertIn("AI（人工智能）", spoken)
        self.assertIn("差距不在工具，在打开AI之前那20秒。", spoken)

        # 第一句合并了开场前置括号 + 句后括号，并提取黑话编号
        e1 = parsed["entries"][0]
        self.assertEqual(len(e1["visual_notes"]), 2)
        self.assertIn("#001", e1["lexicon_ids"])
        self.assertIn("#012", e1["lexicon_ids"])

        # 第二句提取了行内运镜括号
        e2 = parsed["entries"][1]
        self.assertEqual(len(e2["visual_notes"]), 1)
        self.assertIn("微距推近", e2["visual_notes"][0])

    def test_leading_bracket_without_prefix_user_real_example(self) -> None:
        raw = (
            "（开局文字从左到右依次落下，说到20倍的时候文字落下屏幕正中央并且其他文字消失）"
            "WorkBuddy 里最贵的模型和最便宜的，消耗差了二十倍，该怎么用才最有性价比？"
        )
        parsed = parse_director_script(raw)
        self.assertTrue(parsed["has_director_notes"])
        self.assertEqual(len(parsed["entries"]), 1)
        self.assertEqual(
            parsed["entries"][0]["spoken"],
            "WorkBuddy 里最贵的模型和最便宜的，消耗差了二十倍，该怎么用才最有性价比？",
        )
        self.assertIn("屏幕正中央", parsed["entries"][0]["visual_notes"][0])

        spoken = format_script_for_speech(raw)
        self.assertEqual(
            spoken,
            "WorkBuddy 里最贵的模型和最便宜的，消耗差了二十倍，该怎么用才最有性价比？",
        )
        self.assertNotIn("开局文字", spoken)
        self.assertNotIn("正中央", spoken)

        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / "demo_leading"
            proj.mkdir(parents=True, exist_ok=True)
            (proj / "script.md").write_text(raw, encoding="utf-8")
            subs = [
                {
                    "start": 0.0,
                    "end": 4.2,
                    "text": "WorkBuddy 里最贵的模型和最便宜的，消耗差了二十倍，该怎么用才最有性价比？",
                }
            ]
            (proj / "subtitles.json").write_text(json.dumps(subs, ensure_ascii=False), encoding="utf-8")
            res = init_visual_script(proj, overwrite=True)
            shots = res["visual_script"]["shots"]
            self.assertIn("屏幕正中央", shots[0].get("director_note", ""))
            self.assertIn("其他文字消失", shots[0].get("visual_vision", ""))

    def test_init_visual_script_imports_bracket_notes_from_script_md(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / "demo_bracket"
            proj.mkdir(parents=True, exist_ok=True)
            (proj / "script.md").write_text(
                "\n".join([
                    "为什么同样的AI，别人做出的片子不像PPT？",
                    "（黑底正中唯一焦点Staging：3帧盖章砸落弹簧砸出“不像PPT”，快出慢停 #012）",
                    "差距不在工具，而在开局那二十秒。",
                    "（黑白极性硬切，大字20秒预备蓄力砸落，配角进度条晚80ms跟随收束）",
                ]),
                encoding="utf-8",
            )
            subs = [
                {"start": 0.0, "end": 2.6, "text": "为什么同样的AI，别人做出的片子不像PPT？"},
                {"start": 2.6, "end": 5.2, "text": "差距不在工具，而在开局那二十秒。"},
            ]
            (proj / "subtitles.json").write_text(json.dumps(subs, ensure_ascii=False), encoding="utf-8")

            res = init_visual_script(proj, overwrite=True)
            vs = res["visual_script"]
            self.assertEqual(vs["meta"]["director_script_source"], "script.md")
            self.assertGreaterEqual(vs["meta"]["director_notes_matched"], 1)

            shots = vs["shots"]
            all_notes = " ".join(str(sh.get("director_note") or "") for sh in shots)
            self.assertIn("盖章砸落弹簧", all_notes)
            self.assertIn("黑白极性硬切", all_notes)

            all_lex = [lid for sh in shots for lid in (sh.get("lexicon_refs") or [])]
            self.assertIn("#012", all_lex)

            md_text = (proj / "visual_script.md").read_text(encoding="utf-8")
            self.assertIn("[括号确认脚本]", md_text)


if __name__ == "__main__":
    unittest.main()
