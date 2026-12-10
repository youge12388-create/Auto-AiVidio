"""Tests for unified growable component library & fused semantic search hub."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from koubo import component_hub as hub
from koubo.graphics import render_graphics_frames, resolve_stage_plugins

_SAMPLE_PLUGIN_JS = r"""
(function () {
  if (!window.KouboStage || typeof window.KouboStage.registerRenderer !== "function") return;
  window.KouboStage.registerRenderer("test_price_drop_banner", function (s, t) {
    const d = (s && s.data) || {};
    const start = Number((s && s.start) || 0);
    const dur = Math.max(0.2, Number((s && s.end) || (start + 2)) - start);
    const p = Math.max(0, Math.min(1, (t - start) / dur));
    const wrap = document.createElement("div");
    wrap.className = "koubo-scene test-price-drop-root";
    const h = document.createElement("div");
    h.className = "test-price-drop-title";
    h.textContent = d.title || "价格直降对比";
    h.style.transform = "translateX(" + (p * 180).toFixed(1) + "px)";
    wrap.appendChild(h);
    return wrap;
  });
})();
"""

_SAMPLE_PLUGIN_CSS = """
.test-price-drop-root {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  background: #101426;
}
.test-price-drop-title {
  font-size: 88px;
  font-weight: 800;
  color: #f5c249;
  padding: 28px 56px;
  border-radius: 20px;
  background: #232b4a;
}
"""


class ComponentHubTests(unittest.TestCase):
    def test_inventory_aggregates_all_pools_without_adu(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            inv = hub.get_hub_inventory(component_library_dir=Path(td))
            self.assertNotIn("builtin", inv["counts"])
            self.assertGreaterEqual(inv["counts"]["fredtalk"], 1)
            self.assertGreaterEqual(inv["counts"]["ext_skill"], 1)
            all_items = hub.load_all_hub_assets(component_library_dir=Path(td))
            uids = [x["uid"] for x in all_items]
            self.assertFalse(any("adu-motion-video" in u for u in uids))

    def test_register_custom_components_and_fused_search(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            lib_dir = tmp / "comp_lib"
            js_file = tmp / "my_price.js"
            css_file = tmp / "my_price.css"
            js_file.write_text(_SAMPLE_PLUGIN_JS, encoding="utf-8")
            css_file.write_text(_SAMPLE_PLUGIN_CSS, encoding="utf-8")

            # 1. 注册 stage_plugin，自动推导概念/用途与 template_id
            mf = hub.register_component(
                component_id="price_drop_banner",
                kind="stage_plugin",
                title="价格断崖降价对比横幅",
                entry_path=js_file,
                css_path=css_file,
                description="展示旧价划掉、新价直降对比与省钱数字冲击",
                tags=["价格", "降价", "对比", "省钱"],
                component_library_dir=lib_dir,
            )
            self.assertEqual(mf["id"], "price_drop_banner")
            self.assertEqual(mf["template_id"], "test_price_drop_banner")
            self.assertIn("comparison", mf["concepts"])
            self.assertIn("data", mf["concepts"])
            self.assertTrue((lib_dir / "index.json").is_file())

            # 2. 边界校验：不允许未带 overwrite 覆盖已有 ID
            with self.assertRaises(FileExistsError):
                hub.register_component(
                    component_id="price_drop_banner",
                    kind="stage_plugin",
                    title="重复测试",
                    entry_path=js_file,
                    component_library_dir=lib_dir,
                )

            # 3. 校验非法 Lottie 拦截 & 合法 HTML 入库
            bad_lottie = tmp / "bad.json"
            bad_lottie.write_text("[1,2,3]", encoding="utf-8")
            with self.assertRaises(ValueError):
                hub.register_component(
                    component_id="bad_lt",
                    kind="lottie",
                    title="坏Lottie",
                    entry_path=bad_lottie,
                    component_library_dir=lib_dir,
                )

            html_file = tmp / "demo.html"
            html_file.write_text("<html><body><h1>Demo</h1></body></html>", encoding="utf-8")
            mf_html = hub.register_component(
                component_id="custom_pricing_html",
                kind="html_clip",
                title="自定义价格对比动态网页",
                entry_path=html_file,
                tags=["价格", "对比"],
                component_library_dir=lib_dir,
            )
            self.assertEqual(mf_html["kind"], "html_clip")

            # 4. 融合检索应同时召回自建库 + FredTalk
            res = hub.search_hub(
                "两个工具价格对比，旧价划掉降到 20 美元",
                top_k=10,
                component_library_dir=lib_dir,
            )
            self.assertGreaterEqual(res["total_matched"], 2)
            hit_sources = set(res["by_source"].keys())
            self.assertIn("custom", hit_sources)
            self.assertIn("fredtalk", hit_sources)
            custom_ids = [x["component_id"] for x in res["by_source"]["custom"]]
            self.assertIn("price_drop_banner", custom_ids)

            # 5. inspect 精确查详情
            insp = hub.inspect_hub_item("custom:price_drop_banner", component_library_dir=lib_dir)
            self.assertIsNotNone(insp)
            self.assertEqual(insp["render_mode"], "direct_stage")

    def test_promote_project_stage_plugin_and_remove(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            proj = tmp / "demo_proj"
            proj.mkdir()
            (proj / "custom_stage.js").write_text(_SAMPLE_PLUGIN_JS, encoding="utf-8")
            (proj / "custom_stage.css").write_text(_SAMPLE_PLUGIN_CSS, encoding="utf-8")
            lib_dir = tmp / "comp_lib"

            mf = hub.promote_project_stage_plugin(
                proj,
                title="项目抽提的降价横幅",
                tags=["降价", "横幅"],
                component_library_dir=lib_dir,
            )
            self.assertEqual(mf["id"], "test_price_drop_banner")
            self.assertEqual(mf["template_id"], "test_price_drop_banner")
            self.assertEqual(mf["source_origin"], "project:demo_proj")

            self.assertTrue(hub.remove_component("test_price_drop_banner", component_library_dir=lib_dir))
            self.assertFalse(hub.remove_component("test_price_drop_banner", component_library_dir=lib_dir))
            idx = json.loads((lib_dir / "index.json").read_text(encoding="utf-8"))
            self.assertEqual(idx["count"], 0)

    def test_global_stage_plugin_renders_directly_without_project_copy(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            lib_dir = tmp / "comp_lib"
            js_file = tmp / "my_price.js"
            css_file = tmp / "my_price.css"
            js_file.write_text(_SAMPLE_PLUGIN_JS, encoding="utf-8")
            css_file.write_text(_SAMPLE_PLUGIN_CSS, encoding="utf-8")

            hub.register_component(
                component_id="price_drop_banner",
                kind="stage_plugin",
                title="价格断崖降价对比横幅",
                entry_path=js_file,
                css_path=css_file,
                component_library_dir=lib_dir,
            )

            # 新项目目录里完全没有 custom_stage.js / custom_stage.css
            empty_proj = tmp / "brand_new_project"
            empty_proj.mkdir()
            storyboard = {
                "meta": {"aspect": "16:9", "width": 640, "height": 360, "aesthetic": "wallstreet_gold"},
                "scenes": [
                    {
                        "id": "s1",
                        "start": 0.0,
                        "end": 2.0,
                        "theme": "dark",
                        "template": "test_price_drop_banner",
                        "data": {"title": "直出渲染验证 $20"},
                    }
                ],
            }

            with mock.patch.object(hub, "ASSETS_COMPONENT_LIBRARY_DIR", lib_dir):
                css_paths, js_paths = resolve_stage_plugins(empty_proj, storyboard)
                self.assertEqual(len(css_paths), 1)
                self.assertEqual(len(js_paths), 1)

                frames = list(
                    render_graphics_frames(
                        storyboard,
                        [0.1, 1.5],
                        use_cache=False,
                        base_dir=empty_proj,
                        workers=1,
                    )
                )
            self.assertEqual(len(frames), 2)
            diff = float(np.mean(np.abs(frames[1].astype(np.float32) - frames[0].astype(np.float32))))
            self.assertGreater(diff, 1.0, f"Expected animated custom global stage plugin frames, diff={diff}")

    def test_pure_copy_script_plan_splits_and_deduplicates_across_segments(self) -> None:
        script = """
        90% 的团队做 AI 视频，还在手工一张张找模板、拼素材，效率太低了！

        把旧流程和新流程放到一起对比，以前一条片子要花 6 小时，现在 20 分钟就能出片。

        整个工作流其实只有三步：输入文案、自动检索组件、直接渲染成片。

        实测下来成本直接下降 80%，而且每次新生成的组件都能沉淀进资产库越用越强。

        记住一句话：把好组件沉淀成复利，才是内容团队真正的护城河。
        """
        with tempfile.TemporaryDirectory() as td:
            plan = hub.plan_script_assets(
                script,
                mode="pure_copy",
                aspect="16:9",
                top_k=3,
                component_library_dir=Path(td),
            )
            self.assertEqual(plan["segment_count"], 5)
            self.assertEqual(plan["segments"][0]["role"], "开场钩子")
            self.assertEqual(plan["segments"][-1]["role"], "收束定论")

            # 相邻两幕主力推荐严禁重复
            primaries = [s["primary"]["uid"] for s in plan["segments"] if s.get("primary")]
            self.assertEqual(len(primaries), 5)
            for i in range(1, len(primaries)):
                self.assertNotEqual(primaries[i], primaries[i - 1])
            # 至少存在有效主力推荐且相邻不重复
            for seg in plan["segments"]:
                self.assertIsNotNone(seg["primary"])


if __name__ == "__main__":
    unittest.main()
