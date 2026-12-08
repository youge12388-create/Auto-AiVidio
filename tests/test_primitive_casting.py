"""64 套全量平等选角、跨片防撞脸、导演风格松绑与旧原语竖屏适配回归测试。"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from PIL import Image

ROOT_DIR = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from koubo import media, qa, scaffold  # noqa: E402
from koubo.config import resolve_ffmpeg_binaries  # noqa: E402
from koubo.matcher import STAGE_EFFECT_CATALOG  # noqa: E402
from koubo.primitives import (  # noqa: E402
    PRIMITIVE_CAPABILITIES,
    load_primitive_usage_history,
    rank_primitives_for_slot,
    record_project_primitives,
)
from koubo.schema import build_template_seed_data  # noqa: E402

NEW_7_PRIMITIVES = {
    "kinetic_stamp_pop",
    "card_stack_3d",
    "card_flip_reveal",
    "framed_media_callout",
    "parallax_wall_hero",
    "timeline_graph_flow",
    "asymmetric_focus_morph",
}


def _make_hd_video(path: Path, *, w: int = 1920, h: int = 1080, dur: float = 4.0) -> None:
    ffmpeg_bin, _ = resolve_ffmpeg_binaries()
    path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        ffmpeg_bin,
        "-y",
        "-v",
        "error",
        "-f",
        "lavfi",
        "-i",
        f"color=c=0x1e293b:s={w}x{h}:r=30:d={dur:.2f}",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-t",
        f"{dur:.2f}",
        str(path),
    ]
    subprocess.run(cmd, check=True)


class PrimitiveCastingAndGeneralizationTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_root = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_all_64_primitives_have_complete_capability_cards(self) -> None:
        catalog_ids = {item["id"] for item in STAGE_EFFECT_CATALOG}
        card_ids = set(PRIMITIVE_CAPABILITIES.keys())
        self.assertEqual(catalog_ids, card_ids)
        self.assertGreaterEqual(len(card_ids), 64)
        for pid, card in PRIMITIVE_CAPABILITIES.items():
            self.assertTrue(card["semantics"], f"{pid} missing semantics")
            self.assertTrue(card["needs"], f"{pid} missing needs")
            self.assertTrue(card["domains"], f"{pid} missing domains")
            self.assertIn(card["aspects"], ("both", "16:9", "9:16"))
            self.assertIn(card["energy"], ("low", "mid", "high"))
            self.assertGreaterEqual(float(card["min_hold_s"]), 1.0)
            self.assertTrue(card["moves"], f"{pid} missing moves")

    def test_equal_casting_three_genres_low_overlap_and_alternatives(self) -> None:
        ledger_path = self.tmp_root / "usage_ledger.json"
        genres = {
            "consumer_pricing": [
                {"start": 0.0, "end": 5.0, "text": "为什么买咖啡总选大杯，逛超市总多买一倍？其实早被设计好了。"},
                {"start": 5.0, "end": 11.0, "text": "第一，诱饵效应。MIT实验发现，只要加一个中间档，买最贵套餐的人就会从32%飙到84%。"},
                {"start": 11.0, "end": 17.0, "text": "第二，慢音乐减速。经典超市实验证明，把背景音乐放慢，单日销售额大涨38.2%。"},
                {"start": 17.0, "end": 23.0, "text": "第三，左位数错觉。19块9和20块只差一毛，但大脑从左往右读，觉得便宜一大截。"},
                {"start": 23.0, "end": 29.0, "text": "从音乐节奏、杯型定价到小数点，每个细节都在悄悄替你按下付款键。"},
                {"start": 29.0, "end": 35.0, "text": "下次买单记住三招：看单价、列清单、把九块九当整十看，立省一半。"},
            ],
            "ai_tool_review": [
                {"start": 0.0, "end": 5.0, "text": "还在手动复制粘贴写代码？这款开源AI终端工具直接把开发效率拉满。"},
                {"start": 5.0, "end": 11.0, "text": "第一步打开命令行运行自动化部署脚本，三秒自动排查API报错日志。"},
                {"start": 11.0, "end": 17.0, "text": "传统手动调试要花两小时，现在AI智能体并发跑测只要40秒就能全部通过。"},
                {"start": 17.0, "end": 23.0, "text": "拆解底层架构：多代理协作路由、浏览器自动接管、单元测试闭环验证三层联动。"},
                {"start": 23.0, "end": 29.0, "text": "五维能力实测跑分：推理速度、代码准确率、插件生态与内存占用全面领先。"},
                {"start": 29.0, "end": 35.0, "text": "记住这三个配置技巧：开热词、锁测试、配工作流，马上把重复劳动交给AI。"},
            ],
            "history_science": [
                {"start": 0.0, "end": 5.0, "text": "1929年纽约华尔街一声钟响，为什么短短几天就改写了整个二十世纪的世界格局？"},
                {"start": 5.0, "end": 11.0, "text": "回顾历史演进：从1920年代信用狂热，到1929年黑色星期二，再到1933年罗斯福新政。"},
                {"start": 11.0, "end": 17.0, "text": "引用当时美联储研究报告原文，核心警句指出流动性枯竭才是真正推手。"},
                {"start": 17.0, "end": 23.0, "text": "很多人以为只是股市泡沫破灭，但恰恰相反，金本位锁死了各国央行的救市空间。"},
                {"start": 23.0, "end": 29.0, "text": "对比伦敦与纽约两大金融中心，城市工业产值与失业率曲线走出了截然不同的轨迹。"},
                {"start": 29.0, "end": 35.0, "text": "以史为鉴：读懂周期规律、守住现金流底线、敬畏杠杆风险，才是穿越周期的答案。"},
            ],
        }

        picked_by_genre: dict[str, set[str]] = {}
        for name, subs in genres.items():
            proj = self.tmp_root / name
            proj.mkdir(parents=True, exist_ok=True)
            (proj / "subtitles.json").write_text(json.dumps(subs, ensure_ascii=False), encoding="utf-8")
            scaffold.generate_storyboard_scaffold(
                proj,
                aesthetic="archival_paper" if name == "history_science" else "saas_violet",
                aspect="16:9",
                no_presenter=True,
                overwrite=True,
                usage_ledger_path=ledger_path,
                record_usage=True,
            )
            sb = json.loads((proj / "storyboard.json").read_text(encoding="utf-8"))
            tpls = [sc["template"] for sc in sb["scenes"]]
            picked_by_genre[name] = set(tpls)

            # 不应全片锁死在 7 套新语法原语里
            non_new7 = [t for t in tpls if t not in NEW_7_PRIMITIVES]
            self.assertGreaterEqual(len(non_new7), 2, f"{name} 仍过度偏向 7 套新原语: {tpls}")

            # 每幕必须附带理由 why 与 2 个备选 alternatives
            for sc in sb["scenes"]:
                self.assertTrue(sc.get("why"), f"{name} 缺少 why: {sc}")
                self.assertEqual(len(sc.get("alternatives") or []), 2, f"{name} 缺少 2 个备选: {sc}")

        # 跨题材重合度必须低（任意两题材 Jaccard 相似度 <= 0.35）
        names = list(picked_by_genre.keys())
        for i in range(len(names)):
            for j in range(i + 1, len(names)):
                s1, s2 = picked_by_genre[names[i]], picked_by_genre[names[j]]
                jacc = len(s1 & s2) / max(1, len(s1 | s2))
                self.assertLessEqual(
                    jacc,
                    0.35,
                    f"{names[i]} 与 {names[j]} 重合度过高 ({jacc:.2f}): {s1} vs {s2}",
                )

        # 跨片账本应已记录 3 个项目
        ledger_data = json.loads(ledger_path.read_text(encoding="utf-8"))
        self.assertEqual(len(ledger_data["projects"]), 3)

    def test_cross_project_ledger_penalizes_recently_used(self) -> None:
        ledger_path = self.tmp_root / "ledger_decay.json"
        text = "MIT实验发现只要加一个中间档，买最贵套餐的人就会从32%飙到84%。"
        base = rank_primitives_for_slot(text, seed_key="proj_next", top_k=3)
        first_id = base["selected"]["id"]

        # 模拟最近连续 2 条片子都用过 first_id
        record_project_primitives("prev_1", [first_id], ledger_path=ledger_path)
        record_project_primitives("prev_2", [first_id], ledger_path=ledger_path)
        hist = load_primitive_usage_history(ledger_path=ledger_path, exclude_project="proj_next")
        self.assertGreater(hist.get(first_id, 0.0), 1.5)

        next_res = rank_primitives_for_slot(text, cross_project_usage=hist, seed_key="proj_next", top_k=3)
        self.assertNotEqual(
            next_res["selected"]["id"],
            first_id,
            f"跨片账本应降低刚用过的 {first_id} 优先级，换用同级优质组件",
        )

    def test_portrait_hd_fullbleed_allowed_and_lowres_still_blocked(self) -> None:
        # 9:16 竖屏原生 1080x1920 高清视频 -> 允许全屏直出不降级
        res_hd = media.resolve_adaptive_frame(
            1080, 1920, None, 1080, 1920, layout="full", actual_kind="video"
        )
        self.assertEqual(res_hd["layout"], "full")
        self.assertIsNone(res_hd["demoted_from"])

        # 9:16 竖屏低清 720x1280 视频 -> 放大 1.5x > 1.25x，仍自动降级保护清晰度
        res_low = media.resolve_adaptive_frame(
            720, 1280, None, 1080, 1920, layout="full", actual_kind="video"
        )
        self.assertEqual(res_low["demoted_from"], "full")
        self.assertNotEqual(res_low["layout"], "full")

        # QA fullbleed_lowres：竖屏原生 1080x1920 放行，720x1280 仍阻断
        ok_checks = qa.evaluate_media_framing_checks([
            {
                "id": "v_portrait_hd",
                "layout": "full",
                "upscale": 1.0,
                "effective_upscale": 1.0,
                "area_ratio": 1.0,
                "fit": "cover",
                "crop_loss": 0.0,
                "src_width": 1080,
                "src_height": 1920,
                "flags": [],
            }
        ])
        by_id_ok = {c["id"]: c for c in ok_checks}
        self.assertEqual(by_id_ok["fullbleed_lowres"]["severity"], "pass")

        bad_checks = qa.evaluate_media_framing_checks([
            {
                "id": "v_portrait_sd",
                "layout": "full",
                "upscale": 1.2,
                "effective_upscale": 1.2,
                "area_ratio": 1.0,
                "fit": "cover",
                "crop_loss": 0.0,
                "src_width": 720,
                "src_height": 1280,
                "flags": [],
            }
        ])
        by_id_bad = {c["id"]: c for c in bad_checks}
        self.assertEqual(by_id_bad["fullbleed_lowres"]["severity"], "fail")

    def test_scaffold_editing_style_controls_hd_fullbleed_vs_framed(self) -> None:
        subs = [
            {"start": 0.0, "end": 4.0, "text": "开场直接提出核心问题"},
            {"start": 4.0, "end": 8.0, "text": "看这段真实实拍演示画面"},
            {"start": 8.0, "end": 12.0, "text": "拆解背后的三步原理结构"},
            {"start": 12.0, "end": 16.0, "text": "最后总结一条核心建议"},
        ]

        # 1) mediastorm + 1080p 原生高清实拍视频 -> 裸全屏直出，不强套画框卡片
        proj_ms = self.tmp_root / "proj_mediastorm"
        proj_ms.mkdir(parents=True, exist_ok=True)
        (proj_ms / "subtitles.json").write_text(json.dumps(subs, ensure_ascii=False), encoding="utf-8")
        _make_hd_video(proj_ms / "assets" / "broll" / "real_demo.mp4", w=1920, h=1080, dur=4.5)
        scaffold.generate_storyboard_scaffold(
            proj_ms,
            aesthetic="editorial_mono",
            aspect="16:9",
            editing_style="mediastorm",
            no_presenter=True,
            overwrite=True,
        )
        sb_ms = json.loads((proj_ms / "storyboard.json").read_text(encoding="utf-8"))
        self.assertEqual(sb_ms["meta"]["editing_style"], "mediastorm")
        self.assertEqual(sb_ms["media_clips"][0]["layout"], "full")
        self.assertEqual(sb_ms["media_clips"][0]["frame"], "none")
        self.assertTrue(sb_ms["media_clips"][0]["allow_fullbleed"])
        self.assertFalse(any(s.get("template") == "framed_media_callout" for s in sb_ms["scenes"]))

        # 2) xiaolin + 同一段高清实拍视频 -> 保持自适应画框与夹心图文标注
        proj_xl = self.tmp_root / "proj_xiaolin"
        proj_xl.mkdir(parents=True, exist_ok=True)
        (proj_xl / "subtitles.json").write_text(json.dumps(subs, ensure_ascii=False), encoding="utf-8")
        _make_hd_video(proj_xl / "assets" / "broll" / "real_demo.mp4", w=1920, h=1080, dur=4.5)
        scaffold.generate_storyboard_scaffold(
            proj_xl,
            aesthetic="saas_violet",
            aspect="16:9",
            editing_style="xiaolin",
            no_presenter=True,
            overwrite=True,
        )
        sb_xl = json.loads((proj_xl / "storyboard.json").read_text(encoding="utf-8"))
        self.assertEqual(sb_xl["media_clips"][0]["layout"], "auto")
        self.assertTrue(any(s.get("template") == "framed_media_callout" for s in sb_xl["scenes"]))

    def test_single_polarity_and_short_video_no_forced_flips(self) -> None:
        # 24s 短片默认不硬翻明暗
        proj_short = self.tmp_root / "proj_short_calm"
        proj_short.mkdir(parents=True, exist_ok=True)
        subs_short = [
            {"start": 0.0, "end": 6.0, "text": "为什么很多人越努力越焦虑？"},
            {"start": 6.0, "end": 12.0, "text": "数据对比揭示真实效率瓶颈。"},
            {"start": 12.0, "end": 18.0, "text": "三步拆解聚焦核心高价值动作。"},
            {"start": 18.0, "end": 24.0, "text": "记住这三条原则就能轻松翻盘。"},
        ]
        (proj_short / "subtitles.json").write_text(json.dumps(subs_short, ensure_ascii=False), encoding="utf-8")
        res_short = scaffold.generate_storyboard_scaffold(
            proj_short, aesthetic="warm_studio", aspect="9:16", no_presenter=True, overwrite=True
        )
        self.assertEqual(res_short["polarity_flips"], 0)

        # 90s 长片显式 single_polarity=True -> 0 翻转且 QA polarity_flip_count / theme_contrast 全部通过
        proj_uni = self.tmp_root / "proj_unified_long"
        proj_uni.mkdir(parents=True, exist_ok=True)
        subs_long = [
            {"start": i * 10.0, "end": (i + 1) * 10.0, "text": f"第{i + 1}段讲述一个完整的故事与关键数据{i + 1}0%"}
            for i in range(9)
        ]
        (proj_uni / "subtitles.json").write_text(json.dumps(subs_long, ensure_ascii=False), encoding="utf-8")
        Image.new("RGB", (1440, 900), (30, 50, 80)).save(proj_uni / "assets" / "own" / "s1.jpg" if False else proj_uni / "tmp.jpg")
        res_uni = scaffold.generate_storyboard_scaffold(
            proj_uni,
            aesthetic="midnight_blueprint",
            aspect="16:9",
            single_polarity=True,
            no_presenter=True,
            overwrite=True,
        )
        self.assertEqual(res_uni["polarity_flips"], 0)
        sb_uni = json.loads((proj_uni / "storyboard.json").read_text(encoding="utf-8"))
        self.assertTrue(sb_uni["meta"].get("single_polarity"))
        qa_res = qa.run_qa_audit(proj_uni, mode="plan", strict=False)
        by_id = {c["id"]: c for c in qa_res["checks"]}
        self.assertEqual(by_id["polarity_flip_count"]["severity"], "pass")
        self.assertEqual(by_id["theme_contrast"]["severity"], "pass")

    def test_legacy_templates_portrait_layout_zero_overflow(self) -> None:
        from playwright.sync_api import sync_playwright

        tpls = [
            "editorial_stat_sheet",
            "cinema_stage_chart",
            "atelier_title_plate",
            "bullets",
            "compare",
            "pipeline",
            "split_showcase",
            "counter_equation",
            "quote",
            "metrics",
            "myth_buster",
            "speed_race",
            "terminal_code_matrix",
            "highlighter_doc_extract",
        ]
        scenes = [
            {
                "start": i * 4.0,
                "end": (i + 1) * 4.0,
                "theme": "dark" if i % 2 == 0 else "light",
                "template": t,
                "data": build_template_seed_data(
                    t,
                    said="核心对比数据飙升84%三步完成闭环",
                    start=i * 4.0,
                    end=(i + 1) * 4.0,
                    shot_idx=i + 1,
                ),
            }
            for i, t in enumerate(tpls)
        ]
        sb = {
            "meta": {
                "aspect": "9:16",
                "width": 1080,
                "height": 1920,
                "aesthetic": "saas_violet",
                "brand": "PORTRAIT",
            },
            "chapters": [{"name": "01", "start": 0}],
            "scenes": scenes,
        }
        stage_uri = (ROOT_DIR / "templates" / "stage.html").resolve().as_uri()
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page(viewport={"width": 1080, "height": 1920})
            page.goto(stage_uri)
            page.evaluate("sb => window.loadStoryboard(sb)", sb)
            for i, t in enumerate(tpls):
                rect = page.evaluate(
                    """tm => {
                        window.renderAt(tm);
                        const el = document.getElementById('scenes-layer').firstElementChild;
                        if (!el) return null;
                        const rc = el.getBoundingClientRect();
                        return {
                            left: Math.round(rc.left),
                            right: Math.round(rc.right),
                            top: Math.round(rc.top),
                            bottom: Math.round(rc.bottom),
                            width: Math.round(rc.width),
                            height: Math.round(rc.height),
                        };
                    }""",
                    i * 4.0 + 2.5,
                )
                self.assertIsNotNone(rect, f"{t} 未渲染 DOM")
                self.assertGreaterEqual(rect["left"], -2, f"{t} 左侧溢出: {rect}")
                self.assertLessEqual(rect["right"], 1082, f"{t} 右侧溢出: {rect}")
                self.assertGreaterEqual(rect["width"], 200, f"{t} 宽度异常收缩: {rect}")
                self.assertLessEqual(rect["bottom"], 1620, f"{t} 侵入底部字幕安全区: {rect}")
            browser.close()

    def test_cli_catalog_recommend_works(self) -> None:
        proc = subprocess.run(
            [
                sys.executable,
                str(ROOT_DIR / "make_video.py"),
                "catalog",
                "--recommend",
                "1929年华尔街金融风暴如何演进到全球格局变化",
                "--aspect",
                "9:16",
                "--top-k",
                "3",
            ],
            cwd=str(ROOT_DIR),
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )
        self.assertIn("64 套平等选角推荐", proc.stdout)
        self.assertIn("[首选]", proc.stdout)
        self.assertIn("[备选1]", proc.stdout)


if __name__ == "__main__":
    unittest.main()
