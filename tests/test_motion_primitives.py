"""Unit & Playwright rendering tests for the 7 composable motion primitives, transitions, and VibeKit 3D (Blueprint §4.1)."""

from __future__ import annotations

import json
import re
import sys
import unittest
from pathlib import Path

import cv2
import numpy as np
from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from koubo.matcher import STAGE_EFFECT_CATALOG
from koubo.schema import (
    TIME_FIELD_PATTERN,
    build_template_seed_data,
    get_template_schema,
    load_stage_template_schemas,
)

STAGE_HTML = ROOT / "templates" / "stage.html"
MOTION_GRAMMAR_JS = ROOT / "templates" / "motion_grammar.js"
VIBE_STAGE_HTML = ROOT / "vibe" / "stage.html"
SMOKE_DIR = ROOT / "tests" / "fixtures" / "grammar_smoke"

NEW_PRIMITIVES = [
    "kinetic_stamp_pop",
    "card_stack_3d",
    "card_flip_reveal",
    "framed_media_callout",
    "parallax_wall_hero",
    "timeline_graph_flow",
    "asymmetric_focus_morph",
]


def _py_contract_ease(name: str, u: float) -> float:
    x = max(0.0, min(1.0, float(u)))
    if name == "linear":
        return x
    if name == "out_cubic":
        return 1.0 - (1.0 - x) ** 3
    if name == "out_quart":
        return 1.0 - (1.0 - x) ** 4
    if name == "out_back":
        return 1.0 + 2.70158 * ((x - 1.0) ** 3) + 1.70158 * ((x - 1.0) ** 2)
    return 4.0 * x ** 3 if x < 0.5 else 1.0 - ((-2.0 * x + 2.0) ** 3) / 2.0


class MotionPrimitivesTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._pw = sync_playwright().start()
        cls._browser = cls._pw.chromium.launch(
            headless=True,
            args=["--disable-gpu-sandbox", "--allow-file-access-from-files", "--enable-webgl"],
        )

    @classmethod
    def tearDownClass(cls) -> None:
        try:
            cls._browser.close()
        finally:
            cls._pw.stop()

    def _open_stage(self, width: int = 1280, height: int = 720):
        page = self._browser.new_page(viewport={"width": width, "height": height}, device_scale_factor=1)
        errors: list[str] = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.goto(STAGE_HTML.resolve().as_uri(), wait_until="load")
        return page, errors

    def test_catalog_registers_7_new_primitives(self) -> None:
        cat_map = {item["id"]: item for item in STAGE_EFFECT_CATALOG}
        for tid in NEW_PRIMITIVES:
            self.assertIn(tid, cat_map, f"Missing {tid} from STAGE_EFFECT_CATALOG")
            self.assertEqual(cat_map[tid]["category"], "grammar")
        schemas = load_stage_template_schemas()
        self.assertEqual(len(schemas), len(STAGE_EFFECT_CATALOG))
        self.assertGreaterEqual(len(schemas), 64)

    def test_schema_extracts_new_fields_from_motion_grammar_js(self) -> None:
        expected_fields = {
            "kinetic_stamp_pop": {"variant", "tokens", "text", "start_at", "counter", "bg_strip", "fg"},
            "card_stack_3d": {"variant", "layers", "top_frosted", "tilt_at", "separate_at", "pills_at", "legend"},
            "card_flip_reveal": {"variant", "title_pill", "cards", "flip_at", "flip_ms", "zoom_handoff"},
            "framed_media_callout": {"clip_id", "variant", "pills", "outer", "chapter_rail", "ratio_bar", "annotations"},
            "parallax_wall_hero": {"variant", "tiles", "rows", "scrim", "eyebrow_at", "title", "shift", "kpi_card"},
            "timeline_graph_flow": {"mode", "nodes", "edges", "groups", "camera", "ruler", "max_visible"},
            "asymmetric_focus_morph": {"variant", "panels", "focus_keys", "focus_w", "side_w", "morph_ms"},
        }
        for tid, req in expected_fields.items():
            sc = get_template_schema(tid)
            self.assertIsNotNone(sc, f"Schema missing for {tid}")
            fset = set(sc["fields"])
            self.assertTrue(req.issubset(fset), f"{tid} missing extracted fields: {req - fset}")
            # Verify Contract X1 time field regex consistency
            for tf in sc["time_fields"]:
                self.assertRegex(tf, TIME_FIELD_PATTERN)
            seed = build_template_seed_data(tid, said="测试 300% 提效对比方案", start=1.0, end=4.0)
            self.assertIsInstance(seed, dict)
            self.assertGreater(len(seed), 0)

    def test_new_renderers_have_no_hex_literals(self) -> None:
        src = MOTION_GRAMMAR_JS.read_text(encoding="utf-8")
        hits = re.findall(r"#[0-9a-fA-F]{3,8}\b", src)
        self.assertEqual(hits, [], f"motion_grammar.js MUST NOT contain hardcoded hex colors: {hits}")

    def test_render_each_new_primitive_light_and_dark(self) -> None:
        page, errors = self._open_stage(1920, 1080)
        try:
            registered = page.evaluate("() => window.KouboStage.listRenderers()")
            for tid in NEW_PRIMITIVES:
                self.assertIn(tid, registered, f"{tid} not registered on window.KouboStage")

            for tid in NEW_PRIMITIVES:
                for polarity in ("light", "dark"):
                    seed = build_template_seed_data(tid, said="五轴语法 300% 提效方案", start=0.0, end=4.0)
                    sb = {
                        "meta": {
                            "width": 1920,
                            "height": 1080,
                            "fps": 30,
                            "aesthetic": "archival_paper" if polarity == "light" else "midnight_blueprint",
                            "chrome": "none",
                        },
                        "_media_layout": {
                            "clip_test": {
                                "start": 0.0,
                                "end": 4.0,
                                "layout": "framed_left",
                                "frame": "monitor",
                                "radius": 16,
                                "keys": [{"t": 0.0, "box": [120, 180, 1040, 700], "inner": [120, 180, 1040, 700]}],
                            }
                        },
                        "scenes": [{"start": 0.0, "end": 4.0, "theme": polarity, "template": tid, "data": seed}],
                    }
                    if tid == "framed_media_callout":
                        seed["clip_id"] = "clip_test"
                    page.evaluate("(sb) => window.loadStoryboard(sb)", sb)
                    page.evaluate("() => window.renderAt(2.2)")
                    png = page.screenshot(type="png")
                    img = cv2.imdecode(np.frombuffer(png, dtype=np.uint8), cv2.IMREAD_COLOR)
                    self.assertIsNotNone(img)
                    # Non-flat image (std > 1.5 proves visible content rendered cleanly)
                    self.assertGreater(
                        float(np.std(img)),
                        1.5,
                        f"{tid} ({polarity}) rendered blank/uniform frame",
                    )
            self.assertEqual(errors, [], f"Console/page errors while rendering new primitives: {errors}")
        finally:
            page.close()

    def test_stage_fg_pass_only_fg_visible(self) -> None:
        page, errors = self._open_stage(1920, 1080)
        try:
            sb = {
                "meta": {"width": 1920, "height": 1080, "fps": 30, "aesthetic": "saas_violet", "chrome": "default"},
                "_media_layout": {
                    "clip_01": {
                        "start": 0.0,
                        "end": 5.0,
                        "layout": "framed_left",
                        "frame": "monitor",
                        "radius": 16,
                        "keys": [{"t": 0.0, "box": [120, 200, 1020, 720], "inner": [120, 200, 1020, 720]}],
                    }
                },
                "scenes": [
                    {
                        "start": 0.0,
                        "end": 5.0,
                        "theme": "light",
                        "layer": "media_sandwich",
                        "template": "framed_media_callout",
                        "data": {
                            "clip_id": "clip_01",
                            "variant": "outer_editorial",
                            "pills": [{"text": "前景实底胶囊", "at": 0.2}],
                            "outer": {
                                "side": "right",
                                "title_parts": [{"t": "外部排版区"}],
                            },
                        },
                    }
                ],
            }
            page.evaluate("(sb) => window.loadStoryboard(sb)", sb)
            page.evaluate(
                "() => { document.documentElement.classList.add('koubo-bg-transparent'); "
                "window.KouboStage.setDepthPass('stage_fg'); window.renderAt(1.5); }"
            )
            depth_attr = page.evaluate("() => document.documentElement.dataset.kouboDepthPass")
            self.assertEqual(depth_attr, "stage_fg")

            png = page.screenshot(type="png", omit_background=True)
            bgra = cv2.imdecode(np.frombuffer(png, dtype=np.uint8), cv2.IMREAD_UNCHANGED)
            self.assertEqual(bgra.shape[2], 4)
            alpha = bgra[..., 3]
            # Top-right outer editorial region (outside media box) MUST be fully transparent (alpha == 0)
            outer_region = alpha[200:700, 1100:1850]
            self.assertEqual(int(outer_region.max()), 0, "Non-.koubo-fg outer editorial leaked into stage_fg pass!")
            # Top-bar region (y < 72) MUST be fully transparent in stage_fg
            self.assertEqual(int(alpha[0:70, :].max()), 0, "Topbar leaked into stage_fg pass!")
            # Inside top edge of media box (y in 200..310, x in 120..1020) MUST have visible .koubo-fg pill pixels
            pill_region = alpha[200:320, 140:1000]
            self.assertGreater(int((pill_region > 200).sum()), 500, "Foreground .koubo-fg pill missing in stage_fg pass!")
            self.assertEqual(errors, [])
        finally:
            page.close()

    def test_media_box_interpolation_matches_python_easing(self) -> None:
        page, errors = self._open_stage(1920, 1080)
        try:
            for ease_name in ("linear", "out_cubic", "inout_cubic", "out_quart", "out_back"):
                sb = {
                    "meta": {"width": 1920, "height": 1080, "fps": 30, "aesthetic": "saas_violet"},
                    "_media_layout": {
                        "c1": {
                            "start": 10.0,
                            "end": 14.0,
                            "layout": "framed_center",
                            "frame": "monitor",
                            "radius": 18,
                            "keys": [
                                {"t": 10.0, "box": [400, 180, 1520, 810], "inner": [400, 180, 1520, 810]},
                                {"t": 12.0, "box": [100, 260, 780, 640], "inner": [100, 260, 780, 640], "dur_ms": 500, "ease": ease_name},
                            ],
                        }
                    },
                    "scenes": [],
                }
                page.evaluate("(sb) => window.loadStoryboard(sb)", sb)
                for u in (0.0, 0.25, 0.5, 0.75, 1.0):
                    t_val = 12.0 + u * 0.5
                    res = page.evaluate("([id, t]) => window.KouboStage.mediaBox(id, t)", ["c1", t_val])
                    p = _py_contract_ease(ease_name, u)
                    exp_x = 400 + (100 - 400) * p
                    exp_y = 180 + (260 - 180) * p
                    exp_w = (1520 + (780 - 1520) * p) - exp_x
                    exp_h = (810 + (640 - 810) * p) - exp_y
                    self.assertAlmostEqual(res["x"], exp_x, places=2, msg=f"{ease_name} u={u} x mismatch")
                    self.assertAlmostEqual(res["y"], exp_y, places=2, msg=f"{ease_name} u={u} y mismatch")
                    self.assertAlmostEqual(res["w"], exp_w, places=2, msg=f"{ease_name} u={u} w mismatch")
                    self.assertAlmostEqual(res["h"], exp_h, places=2, msg=f"{ease_name} u={u} h mismatch")
            self.assertEqual(errors, [])
        finally:
            page.close()

    def test_radial_wipe_transition_midpoint(self) -> None:
        page, errors = self._open_stage(1280, 720)
        try:
            sb = {
                "meta": {"width": 1280, "height": 720, "fps": 30, "aesthetic": "midnight_blueprint", "chrome": "none"},
                "scenes": [
                    {
                        "id": "prev",
                        "start": 0.0,
                        "end": 2.0,
                        "theme": "dark",
                        "template": "kinetic_stamp_pop",
                        "data": {"text": "暗场起点", "start_at": 0.1},
                    },
                    {
                        "id": "next",
                        "start": 2.0,
                        "end": 4.0,
                        "theme": "light",
                        "aesthetic_override": "porcelain_jade",
                        "enter_transition": {"kind": "radial_wipe", "origin": [0.82, 0.14], "dur_ms": 400},
                        "template": "kinetic_stamp_pop",
                        "data": {"text": "亮场换肤", "start_at": 2.0},
                    },
                ],
            }
            page.evaluate("(sb) => window.loadStoryboard(sb)", sb)
            # Midpoint of 400ms * 0.85(snappy) = 340ms -> 2.17s
            page.evaluate("() => window.renderAt(2.17)")
            info = page.evaluate(
                """() => {
                    const el = document.querySelector('.koubo-tr-radial_wipe');
                    if (!el) return null;
                    return {
                        kind: el.dataset.transitionKind,
                        clipPath: el.style.clipPath,
                        hasPrev: Boolean(document.querySelector('.koubo-tr-from')),
                    };
                }"""
            )
            self.assertIsNotNone(info, "Radial wipe host element missing at transition midpoint")
            self.assertEqual(info["kind"], "radial_wipe")
            self.assertTrue(info["clipPath"].startswith("circle("), f"Unexpected clipPath: {info['clipPath']}")
            self.assertTrue(info["hasPrev"], "Outgoing scene missing underneath radial_wipe")
            # Extract radius percentage and check strictly between 5% and 145%
            rm = re.search(r"circle\(([\d.]+)%", info["clipPath"])
            self.assertIsNotNone(rm)
            r_val = float(rm.group(1))
            self.assertGreater(r_val, 5.0)
            self.assertLess(r_val, 145.0)
            self.assertEqual(errors, [])
        finally:
            page.close()

    def test_timeline_auto_layout_no_overlap_10_nodes(self) -> None:
        page, errors = self._open_stage(1920, 1080)
        try:
            nodes = [
                {
                    "id": f"n{i}",
                    "label": f"节点 {i}",
                    "year": str(2016 + i),
                    "parent": None if i == 0 else f"n{(i - 1) // 2}",
                    "at": i * 0.3,
                }
                for i in range(10)
            ]
            edges = [{"from": f"n{i}", "to": f"n{i + 1}", "at": i * 0.3 + 0.1} for i in range(9)]
            for mode in ("rail", "atlas", "tree", "flow", "path_compare"):
                pos_map = page.evaluate(
                    "([d, w, h]) => window.KouboMotionGrammar.computeTimelineLayout(d, w, h)",
                    [{"mode": mode, "nodes": nodes, "edges": edges, "layout": "auto", "max_visible": 6}, 1920, 1008],
                )
                self.assertEqual(len(pos_map), 10)
                ids = list(pos_map.keys())
                for i in range(len(ids)):
                    a = pos_map[ids[i]]
                    ax0, ay0, ax1, ay1 = a["x"] - a["w"] / 2, a["y"] - a["h"] / 2, a["x"] + a["w"] / 2, a["y"] + a["h"] / 2
                    for j in range(i + 1, len(ids)):
                        b = pos_map[ids[j]]
                        bx0, by0, bx1, by1 = b["x"] - b["w"] / 2, b["y"] - b["h"] / 2, b["x"] + b["w"] / 2, b["y"] + b["h"] / 2
                        overlap_x = min(ax1, bx1) - max(ax0, bx0)
                        overlap_y = min(ay1, by1) - max(ay0, by0)
                        self.assertFalse(
                            overlap_x > 1.0 and overlap_y > 1.0,
                            f"Mode {mode}: nodes {ids[i]} and {ids[j]} overlap ({overlap_x:.1f}x{overlap_y:.1f})",
                        )
            self.assertEqual(errors, [])
        finally:
            page.close()

    def test_timeline_auto_layout_avoids_media_obstacle(self) -> None:
        page, errors = self._open_stage(1920, 1080)
        try:
            nodes = [{"id": f"n{i}", "label": f"节点 {i}", "at": i * 0.2} for i in range(5)]
            edges = [{"from": f"n{i}", "to": f"n{i + 1}", "at": i * 0.2 + 0.1} for i in range(4)]
            # Centered device_phone obstacle (x=777..1143, y=100..850)
            obs = [{"id": "clip_portrait", "x": 777, "y": 100, "w": 366, "h": 750}]
            pos_map = page.evaluate(
                "([d, w, h, obs]) => window.KouboMotionGrammar.computeTimelineLayout(d, w, h, obs)",
                [{"mode": "rail", "nodes": nodes, "edges": edges, "layout": "auto", "max_visible": 6}, 1920, 1008, obs],
            )
            self.assertEqual(len(pos_map), 5)
            ox0, oy0, ox1, oy1 = 777, 100, 777 + 366, 100 + 750
            for nid, p in pos_map.items():
                nx0, ny0, nx1, ny1 = p["x"] - p["w"] / 2, p["y"] - p["h"] / 2, p["x"] + p["w"] / 2, p["y"] + p["h"] / 2
                ov_x = min(nx1, ox1) - max(nx0, ox0)
                ov_y = min(ny1, oy1) - max(ny0, oy0)
                self.assertFalse(ov_x > 0 and ov_y > 0, f"Node {nid} overlaps centered device_phone obstacle!")
                self.assertGreaterEqual(nx0, 56, f"Node {nid} violates left safe margin")
                self.assertLessEqual(nx1, 1920 - 56, f"Node {nid} violates right safe margin")
            self.assertEqual(errors, [])
        finally:
            page.close()

    def test_framed_media_callout_respects_safe_margin_on_box_keys_reflow(self) -> None:
        page, errors = self._open_stage(1920, 1080)
        try:
            sb = {
                "meta": {"width": 1920, "height": 1080, "fps": 30, "aesthetic": "midnight_blueprint", "chrome": "default"},
                "_media_layout": {
                    "clip_vid": {
                        "start": 6.5,
                        "end": 10.5,
                        "layout": "framed_left",
                        "frame": "monitor",
                        "radius": 14,
                        "keys": [
                            {"t": 6.5, "box": [72, 190, 1072, 752], "inner": [72, 190, 1072, 752]},
                            {"t": 9.2, "box": [430, 190, 1490, 786], "inner": [430, 190, 1490, 786], "dur_ms": 350, "ease": "inout_cubic"},
                        ],
                    }
                },
                "scenes": [
                    {
                        "start": 6.5,
                        "end": 10.5,
                        "theme": "light",
                        "layer": "media_sandwich",
                        "template": "framed_media_callout",
                        "data": {
                            "clip_id": "clip_vid",
                            "variant": "outer_editorial",
                            "outer": {
                                "side": "right",
                                "title_parts": [{"t": "前景排版"}, {"t": "清晰不遮挡", "accent": True}],
                                "kpi": {"pre": "放大倍率", "value": "≤1.25", "unit": "×", "at": 7.0},
                                "chips": ["stage_bg", "framed_media", "stage_fg"],
                            },
                        },
                    }
                ],
            }
            page.evaluate("(sb) => window.loadStoryboard(sb)", sb)
            for t_check in (8.0, 9.38, 10.2):
                page.evaluate("(t) => window.renderAt(t)", t_check)
                rect = page.evaluate(
                    """() => {
                        const el = document.querySelector('.mg-outer-editorial');
                        if (!el) return null;
                        const r = el.getBoundingClientRect();
                        return { left: r.left, right: r.right, width: r.width, opacity: parseFloat(el.style.opacity || '1') };
                    }"""
                )
                if rect is not None:
                    self.assertLessEqual(
                        rect["right"],
                        1920 - 56,
                        f"Outer editorial panel breached 56px safe margin at t={t_check}: right={rect['right']}",
                    )
                    self.assertGreaterEqual(rect["left"], 56)
            self.assertEqual(errors, [])
        finally:
            page.close()

    def test_card_flip_zoom_handoff_stays_within_stage_bounds(self) -> None:
        page, errors = self._open_stage(1920, 1080)
        try:
            sb = {
                "meta": {"width": 1920, "height": 1080, "fps": 30, "aesthetic": "saas_violet", "chrome": "default"},
                "scenes": [
                    {
                        "start": 10.5,
                        "end": 13.5,
                        "theme": "dark",
                        "template": "card_flip_reveal",
                        "data": {
                            "variant": "pair",
                            "title_pill": {"text": "真 3D 翻牌"},
                            "cards": [
                                {"front": {"index": "01", "title": "A"}, "back": {"media_kind": "component", "label": "Back A", "index": "01"}},
                                {"front": {"index": "02", "title": "B"}, "back": {"media_kind": "component", "label": "Back B", "index": "02"}},
                            ],
                            "flip_at": 11.0,
                            "flip_ms": 400,
                            "zoom_handoff": {"card": 0, "at": 13.0, "dur_ms": 400},
                        },
                    }
                ],
            }
            page.evaluate("(sb) => window.loadStoryboard(sb)", sb)
            for t_check in (13.2, 13.45):
                page.evaluate("(t) => window.renderAt(t)", t_check)
                rect = page.evaluate(
                    """() => {
                        const el = document.querySelector('.mg-flip-slot[data-card-index="0"]');
                        if (!el) return null;
                        const r = el.getBoundingClientRect();
                        return { top: r.top, bottom: r.bottom, left: r.left, right: r.right, width: r.width, height: r.height };
                    }"""
                )
                self.assertIsNotNone(rect)
                self.assertGreaterEqual(rect["top"], 72.0, f"Zoomed card slid under topbar at t={t_check}: top={rect['top']}")
                self.assertLessEqual(rect["bottom"], 1080.0 - 20.0, f"Zoomed card clipped bottom at t={t_check}: bottom={rect['bottom']}")
                self.assertLessEqual(rect["width"], 1285.0, f"Zoomed 720p card exceeded 1.0x native width: w={rect['width']}")
            self.assertEqual(errors, [])
        finally:
            page.close()

    def test_vibe_viewport_9x16(self) -> None:
        context = self._browser.new_context(viewport={"width": 1080, "height": 1920}, device_scale_factor=1)
        context.add_init_script("window.__VIBE_VIEWPORT = { w: 1080, h: 1920 };")
        page = context.new_page()
        errors: list[str] = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        try:
            url = f"{VIBE_STAGE_HTML.resolve().as_uri()}?mode=render&w=1080&h=1920"
            page.goto(url, wait_until="load")
            res = page.evaluate(
                """() => {
                    const gl = document.getElementById('vibe-gl');
                    const sh = document.getElementById('stage-shell');
                    const applied = window.VibeKit.applyTheme('archival_paper', 'light');
                    return {
                        W: window.VibeKit.W,
                        H: window.VibeKit.H,
                        canvasW: gl.width,
                        canvasH: gl.height,
                        shellW: sh.clientWidth,
                        shellH: sh.clientHeight,
                        tokenCount: Object.keys(window.VibeKit.TOKENS || {}).length,
                        appliedAccent: applied.accent,
                    };
                }"""
            )
            self.assertEqual(res["W"], 1080)
            self.assertEqual(res["H"], 1920)
            self.assertEqual(res["canvasW"], 1080)
            self.assertEqual(res["canvasH"], 1920)
            self.assertEqual(res["shellW"], 1080)
            self.assertEqual(res["shellH"], 1920)
            self.assertEqual(res["tokenCount"], 10)
            self.assertEqual(res["appliedAccent"], "#B63319")
            self.assertEqual(errors, [])
        finally:
            context.close()

    def test_vibekit_flip_card_two_textures(self) -> None:
        context = self._browser.new_context(viewport={"width": 1280, "height": 720}, device_scale_factor=1)
        page = context.new_page()
        errors: list[str] = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        try:
            url = f"{VIBE_STAGE_HTML.resolve().as_uri()}?mode=render&w=1280&h=720"
            page.goto(url, wait_until="load")
            res = page.evaluate(
                """() => {
                    function mkTex(color) {
                        const c = document.createElement('canvas');
                        c.width = 128; c.height = 128;
                        const g = c.getContext('2d');
                        g.fillStyle = color;
                        g.fillRect(0, 0, 128, 128);
                        return new THREE.CanvasTexture(c);
                    }
                    const frontTex = mkTex('#ff2222');
                    const backTex = mkTex('#2266ff');
                    const card = VibeKit.createFlipCardMesh(frontTex, backTex, { w: 2.8, h: 3.4, thickness: 0.08 });
                    const s0 = card.flipAt(0.0, 1.0, 400);
                    const sMid = card.flipAt(1.2, 1.0, 400);
                    const sEnd = card.flipAt(2.0, 1.0, 400);

                    const kt = VibeKit.createKineticText('AI实战', { stagger_ms: 60 });
                    kt.updateAt(0.5);
                    const fm = VibeKit.createFramedMediaCard({
                        frame: 'monitor',
                        hud: { title: 'Test HUD', kpi: '60fps', chips: ['Locked'] },
                        hudContainer: document.getElementById('vibe-fg-dom'),
                    });
                    const ng = VibeKit.createNodeGraph(
                        [{ id: 'a', label: 'A', x: -1, y: 0 }, { id: 'b', label: 'B', x: 1, y: 0 }],
                        [{ from: 'a', to: 'b', at: 0.1, draw_ms: 300 }]
                    );
                    ng.updateAt(0.5);

                    return {
                        sameTex: card.userData.frontMat.uniforms.uMap.value === card.userData.backMat.uniforms.uMap.value,
                        frontMatches: card.userData.frontMat.uniforms.uMap.value === frontTex,
                        backMatches: card.userData.backMat.uniforms.uMap.value === backTex,
                        frontSide: card.userData.frontMat.side === THREE.FrontSide,
                        backSide: card.userData.backMat.side === THREE.FrontSide,
                        backRotY: card.userData.backMesh.rotation.y,
                        s0,
                        sMid,
                        sEnd,
                        kineticTokens: kt.userData.tokens.length,
                        hasHud: Boolean(fm.userData.hudEl),
                        graphNodes: ng.userData.nodes.length,
                        graphEdges: ng.userData.edges.length,
                    };
                }"""
            )
            self.assertFalse(res["sameTex"], "Flip card front and back MUST NOT share the same texture")
            self.assertTrue(res["frontMatches"])
            self.assertTrue(res["backMatches"])
            self.assertTrue(res["frontSide"])
            self.assertTrue(res["backSide"])
            self.assertAlmostEqual(res["backRotY"], 3.14159265, places=3)
            self.assertFalse(res["s0"]["showingBack"])
            self.assertTrue(res["sEnd"]["showingBack"])
            self.assertAlmostEqual(res["sEnd"]["angleRad"], 3.14159265, places=3)
            self.assertEqual(res["kineticTokens"], 4)
            self.assertTrue(res["hasHud"])
            self.assertEqual(res["graphNodes"], 2)
            self.assertEqual(res["graphEdges"], 1)
            self.assertEqual(errors, [])
        finally:
            context.close()

    def test_grammar_smoke_fixture_valid(self) -> None:
        sb_path = SMOKE_DIR / "storyboard.json"
        self.assertTrue(sb_path.is_file())
        sb = json.loads(sb_path.read_text(encoding="utf-8"))
        self.assertAlmostEqual(float(sb["meta"]["duration"]), 24.0, places=1)
        templates = {s["template"] for s in sb["scenes"]}
        for tid in NEW_PRIMITIVES:
            self.assertIn(tid, templates, f"grammar_smoke missing primitive {tid}")
        # Verify >= 2 polarity flips and >= 1 radial_wipe
        pols = [s["theme"] for s in sb["scenes"]]
        flips = sum(1 for i in range(1, len(pols)) if pols[i] != pols[i - 1])
        self.assertGreaterEqual(flips, 2)
        self.assertTrue(
            any((s.get("enter_transition") or {}).get("kind") == "radial_wipe" for s in sb["scenes"])
        )
        # Verify fixture media dimensions
        with Image.open(SMOKE_DIR / "assets" / "lowres_800x600.jpg") as im:
            self.assertEqual(im.size, (800, 600))
        with Image.open(SMOKE_DIR / "assets" / "portrait_1080x1920.jpg") as im:
            self.assertEqual(im.size, (1080, 1920))
        self.assertTrue((SMOKE_DIR / "assets" / "clip_720p.mp4").is_file())


if __name__ == "__main__":
    unittest.main()
