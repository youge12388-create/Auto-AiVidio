"""Targeted behavior tests for cross-project anti-reuse hard gates,
retired local stock filtering, diversified primitive casting, and default camera motion.
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from koubo.camera import apply_virtual_camera, eval_camera_state, normalize_camera_track
from koubo.compose import _build_person_timeline, _build_subtitle_renderer, _compose_frame, _eval_person_state, _MaskCache
from koubo.config import STAGE_HTML_PATH
from koubo.media import DEFAULT_FRAMED_KB_RATE, normalize_media_clips
from koubo.primitives import (
    infer_sentence_intent,
    recommend_primitives_for_script,
    record_project_primitives,
)
from koubo.qa import run_qa_audit
from koubo.stock import (
    _fetch_local_library,
    _sha256_path,
    get_recent_broll_usage,
    get_retired_broll_hashes,
    list_local_library_assets,
    record_project_broll_usage,
)


def _write_img(path: Path, color: tuple[int, int, int], w: int = 1280, h: int = 720) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(path), np.full((h, w, 3), color, dtype=np.uint8))
    return path


def _make_minimal_project(root: Path, name: str, storyboard: dict) -> Path:
    proj = root / "projects" / name
    proj.mkdir(parents=True, exist_ok=True)
    (proj / "storyboard.json").write_text(json.dumps(storyboard, ensure_ascii=False, indent=2), encoding="utf-8")
    (proj / "subtitles.json").write_text(
        json.dumps([{"start": 0.0, "end": 4.0, "text": "测试字幕内容"}], ensure_ascii=False),
        encoding="utf-8",
    )
    return proj


def _find_check(report: dict, check_id: str) -> dict:
    for item in report.get("checks", []):
        if item.get("id") == check_id:
            return item
    raise AssertionError(f"Missing QA check: {check_id}")


class AntiReuseAndCameraMotionTests(unittest.TestCase):
    def test_retired_assets_filtered_and_cooldown_blocked(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            lib = Path(td) / "broll_library"
            f_ret = _write_img(lib / "images" / "keyboard_old.jpg", (20, 20, 20))
            f_recent = _write_img(lib / "images" / "design_recent.jpg", (50, 80, 120))
            f_fresh = _write_img(lib / "images" / "design_fresh.jpg", (120, 160, 200))
            idx = {
                "assets": [
                    {
                        "file": "images/keyboard_old.jpg",
                        "sha256": _sha256_path(f_ret),
                        "kind": "image",
                        "tags": ["design", "keyboard"],
                        "retired": True,
                        "retired_reason": "高频滥用测试停用",
                    },
                    {
                        "file": "images/design_recent.jpg",
                        "sha256": _sha256_path(f_recent),
                        "kind": "image",
                        "tags": ["design", "poster"],
                    },
                    {
                        "file": "images/design_fresh.jpg",
                        "sha256": _sha256_path(f_fresh),
                        "kind": "image",
                        "tags": ["design", "poster"],
                    },
                ]
            }
            (lib / "index.json").write_text(json.dumps(idx, ensure_ascii=False), encoding="utf-8")

            ledger = Path(td) / "broll_ledger.json"
            record_project_broll_usage("proj_prev", [f_recent], ledger_path=ledger)

            retired = get_retired_broll_hashes(library_dir=lib)
            self.assertIn(_sha256_path(f_ret).lower(), retired)

            with mock.patch("koubo.stock.ASSETS_BROLL_LIBRARY_DIR", lib):
                active = list_local_library_assets(kind="image")
                self.assertEqual([a["rel"] for a in active], ["images/design_fresh.jpg", "images/design_recent.jpg"])

                out_dir = Path(td) / "out"
                out_dir.mkdir()
                picked = _fetch_local_library(
                    "design poster keyboard",
                    "image",
                    count=3,
                    out_dir=out_dir,
                    exclude_project="proj_new",
                    ledger_path=ledger,
                    cooldown_projects=4,
                    min_eff_score=0.05,
                )
                self.assertEqual(len(picked), 1)
                self.assertIn("design_fresh.jpg", picked[0]["file"])

            # Beyond 4-project window the asset leaves hard cooldown
            for i in range(4):
                other = _write_img(Path(td) / f"other_{i}.jpg", (10 + i * 20, 40, 60))
                record_project_broll_usage(f"proj_later_{i}", [other], ledger_path=ledger)
            recent_after = get_recent_broll_usage(recent_n=4, ledger_path=ledger, exclude_project="proj_new")
            self.assertNotIn(_sha256_path(f_recent).lower(), recent_after)

    def test_qa_cross_project_broll_gate_blocks_retired_and_recent_but_exempts_own(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            lib = root / "lib"
            ret_src = _write_img(lib / "images" / "kbd.jpg", (11, 22, 33))
            rec_src = _write_img(lib / "images" / "rec.jpg", (44, 55, 66))
            (lib / "index.json").write_text(
                json.dumps({"assets": [{"file": "images/kbd.jpg", "sha256": _sha256_path(ret_src), "retired": True, "retired_reason": "停用键盘"}]}),
                encoding="utf-8",
            )
            b_ledger = root / "broll_ledger.json"
            p_ledger = root / "prim_ledger.json"
            record_project_broll_usage("prev_1", [rec_src], ledger_path=b_ledger)

            # 1) Stock clip hitting recent 4-project window -> fail
            proj_fail = _make_minimal_project(root, "curr_fail", {
                "meta": {"aspect": "16:9", "no_presenter": True},
                "media_clips": [{"id": "c1", "src": "assets/stock/rec.jpg", "media_type": "image", "source": "stock", "start": 0.0, "end": 4.0}],
                "scenes": [{"start": 0.0, "end": 4.0, "theme": "light", "template": "framed_media_callout", "data": {"clip_id": "c1"}}],
            })
            _write_img(proj_fail / "assets" / "stock" / "rec.jpg", (44, 55, 66))
            rep_fail = run_qa_audit(proj_fail, mode="plan", broll_ledger_path=b_ledger, primitive_ledger_path=p_ledger, library_dir=lib)
            self.assertEqual(_find_check(rep_fail, "cross_project_broll_reuse")["severity"], "fail")

            # 2) Stock clip hitting retired asset -> fail
            proj_ret = _make_minimal_project(root, "curr_ret", {
                "meta": {"aspect": "16:9", "no_presenter": True},
                "media_clips": [{"id": "c1", "src": "assets/stock/kbd.jpg", "media_type": "image", "source": "stock", "start": 0.0, "end": 4.0}],
                "scenes": [{"start": 0.0, "end": 4.0, "theme": "light", "template": "framed_media_callout", "data": {"clip_id": "c1"}}],
            })
            _write_img(proj_ret / "assets" / "stock" / "kbd.jpg", (11, 22, 33))
            rep_ret = run_qa_audit(proj_ret, mode="plan", broll_ledger_path=b_ledger, primitive_ledger_path=p_ledger, library_dir=lib)
            self.assertEqual(_find_check(rep_ret, "cross_project_broll_reuse")["severity"], "fail")

            # 3) Own asset with identical hash -> exempt (pass)
            proj_own = _make_minimal_project(root, "curr_own", {
                "meta": {"aspect": "16:9", "no_presenter": True},
                "media_clips": [{"id": "c1", "src": "assets/own/rec.jpg", "media_type": "image", "source": "own", "start": 0.0, "end": 4.0}],
                "scenes": [{"start": 0.0, "end": 4.0, "theme": "light", "template": "framed_media_callout", "data": {"clip_id": "c1"}}],
            })
            _write_img(proj_own / "assets" / "own" / "rec.jpg", (44, 55, 66))
            rep_own = run_qa_audit(proj_own, mode="plan", broll_ledger_path=b_ledger, primitive_ledger_path=p_ledger, library_dir=lib)
            self.assertEqual(_find_check(rep_own, "cross_project_broll_reuse")["severity"], "pass")

    def test_qa_cross_project_primitive_gate_warn_and_fail(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            b_ledger = root / "broll_ledger.json"
            p_ledger = root / "prim_ledger.json"
            lib = root / "lib"
            record_project_primitives("prev_a", ["card_flip_reveal", "card_stack_3d", "bullets"], ledger_path=p_ledger)

            # 2/3 overlap (67% > 30%) -> fail
            proj_fail = _make_minimal_project(root, "curr_p_fail", {
                "meta": {"aspect": "16:9", "no_presenter": True},
                "scenes": [
                    {"start": 0.0, "end": 1.4, "theme": "dark", "template": "card_flip_reveal", "data": {}},
                    {"start": 1.4, "end": 2.8, "theme": "light", "template": "card_stack_3d", "data": {}},
                    {"start": 2.8, "end": 4.0, "theme": "dark", "template": "kinetic_hero", "data": {}},
                ],
            })
            rep_fail = run_qa_audit(proj_fail, mode="plan", broll_ledger_path=b_ledger, primitive_ledger_path=p_ledger, library_dir=lib)
            self.assertEqual(_find_check(rep_fail, "cross_project_primitive_reuse")["severity"], "fail")

            # 1/4 overlap (25% <= 30%) -> warn
            proj_warn = _make_minimal_project(root, "curr_p_warn", {
                "meta": {"aspect": "16:9", "no_presenter": True},
                "scenes": [
                    {"start": 0.0, "end": 1.0, "theme": "dark", "template": "card_flip_reveal", "data": {}},
                    {"start": 1.0, "end": 2.0, "theme": "light", "template": "kinetic_hero", "data": {}},
                    {"start": 2.0, "end": 3.0, "theme": "dark", "template": "pipeline", "data": {}},
                    {"start": 3.0, "end": 4.0, "theme": "light", "template": "mindmap_burst", "data": {}},
                ],
            })
            rep_warn = run_qa_audit(proj_warn, mode="plan", broll_ledger_path=b_ledger, primitive_ledger_path=p_ledger, library_dir=lib)
            self.assertEqual(_find_check(rep_warn, "cross_project_primitive_reuse")["severity"], "warn")

    def test_script_recommendation_diversifies_design_sentences(self) -> None:
        sents = [
            "美工的天塌了，就在刚刚谷歌发布了新的生图模型 Nano Banana 3",
            "这次重点不是出图，是改图，以前改个字就得重抽",
            "现在能自动拆图层，背景、主体、文字分开，遮挡处自动补全",
            "原生透明底，图标和主体直接生成，不用手动抠",
            "也支持指定色值和字体局部调，API端能出文字可改的 SVG，而且 1K 调用价和上一代持平",
            "当然，审美还得靠人，换成你先拿它试哪种图？",
        ]
        # None of these rich sentences should fall back to bare M.CLAIM anymore
        for s in sents:
            intent = infer_sentence_intent(s)
            self.assertNotEqual(intent["semantics"], ["M.CLAIM"], f"Fell back to M.CLAIM: {s}")

        with tempfile.TemporaryDirectory() as td:
            recs = recommend_primitives_for_script(sents, aspect="16:9", project_name="nb3_check", ledger_path=Path(td) / "empty.json")
        chosen = [r["selected"]["id"] for r in recs]
        self.assertEqual(len(set(chosen)), len(chosen), f"Expected unique picks per sentence, got {chosen}")

    def test_default_framing_motion_and_qa_camera_coverage(self) -> None:
        self.assertGreaterEqual(DEFAULT_FRAMED_KB_RATE, 0.015)
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            img1 = _write_img(root / "assets" / "own" / "a.jpg", (90, 90, 90))
            img2 = _write_img(root / "assets" / "own" / "b.jpg", (110, 110, 110))
            sb = {
                "meta": {"aspect": "16:9", "width": 1920, "height": 1080, "no_presenter": True},
                "media_clips": [
                    {"id": "c1", "src": str(img1), "media_type": "image", "source": "own", "layout": "framed_center", "area": 0.30, "start": 0.0, "end": 3.0},
                    {"id": "c2", "src": str(img2), "media_type": "image", "source": "own", "layout": "framed_left", "area": 0.30, "start": 3.0, "end": 6.0},
                    {"id": "c3", "src": str(img1), "media_type": "image", "source": "own", "layout": "framed_center", "area": 0.30, "start": 6.0, "end": 9.0, "box_keys": []},
                ],
                "scenes": [],
            }
            norm = normalize_media_clips(root, sb, duration=9.0, canvas_w=1920, canvas_h=1080)
            self.assertEqual(len(norm[0]["keys"]), 2)
            self.assertEqual(len(norm[1]["keys"]), 2)
            # Explicit empty box_keys opts out of auto box motion
            self.assertEqual(len(norm[2]["keys"]), 1)
            # Alternating directions: c1 zooms in (wider end box), c2 zooms out (narrower end box)
            w0_start = norm[0]["keys"][0]["box"][2] - norm[0]["keys"][0]["box"][0]
            w0_end = norm[0]["keys"][1]["box"][2] - norm[0]["keys"][1]["box"][0]
            w1_start = norm[1]["keys"][0]["box"][2] - norm[1]["keys"][0]["box"][0]
            w1_end = norm[1]["keys"][1]["box"][2] - norm[1]["keys"][1]["box"][0]
            self.assertGreater(w0_end, w0_start)
            self.assertLess(w1_end, w1_start)

            # QA camera_motion_coverage warns when static, passes when camera_motion set
            proj_static = _make_minimal_project(root, "p_static", {
                "meta": {"aspect": "16:9", "no_presenter": True},
                "scenes": [
                    {"start": 0.0, "end": 2.0, "theme": "dark", "template": "kinetic_hero", "data": {}},
                    {"start": 2.0, "end": 4.0, "theme": "light", "template": "pipeline", "data": {}},
                ],
            })
            rep_s = run_qa_audit(proj_static, mode="plan", broll_ledger_path=root / "b.json", primitive_ledger_path=root / "p.json", library_dir=root / "lib")
            self.assertEqual(_find_check(rep_s, "camera_motion_coverage")["severity"], "warn")

            proj_dyn = _make_minimal_project(root, "p_dyn", {
                "meta": {"aspect": "16:9", "no_presenter": True},
                "scenes": [
                    {"start": 0.0, "end": 2.0, "theme": "dark", "template": "kinetic_hero", "camera_motion": "push_in", "data": {}},
                    {"start": 2.0, "end": 4.0, "theme": "light", "template": "pipeline", "camera_motion": "pull_out", "data": {}},
                ],
            })
            rep_d = run_qa_audit(proj_dyn, mode="plan", broll_ledger_path=root / "b.json", primitive_ledger_path=root / "p.json", library_dir=root / "lib")
            self.assertEqual(_find_check(rep_d, "camera_motion_coverage")["severity"], "pass")

    def test_stage_camera_motion_renders_scale_change_in_chrome(self) -> None:
        from playwright.sync_api import sync_playwright

        errors: list[str] = []
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="chrome", headless=True, args=["--disable-gpu-sandbox"])
            try:
                page = browser.new_page(viewport={"width": 1280, "height": 720})
                page.on("pageerror", lambda err: errors.append(str(err)))
                page.goto(STAGE_HTML_PATH.resolve().as_uri(), wait_until="load")
                sb = {
                    "meta": {"aspect": "16:9", "width": 1280, "height": 720, "aesthetic": "gallery_white"},
                    "scenes": [
                        {"start": 0.0, "end": 3.0, "theme": "dark", "template": "title_card", "camera_motion": "push_in", "data": {"title": "Push"}},
                        {"start": 3.0, "end": 6.0, "theme": "light", "template": "title_card", "camera_motion": "pull_out", "data": {"title": "Pull"}},
                    ],
                }
                page.evaluate("sb => window.loadStoryboard(sb)", sb)
                page.evaluate("t => window.renderAt(t)", 0.2)
                tf_p0 = page.eval_on_selector(".koubo-scene-cam", "el => el.style.transform")
                page.evaluate("t => window.renderAt(t)", 2.8)
                tf_p1 = page.eval_on_selector(".koubo-scene-cam", "el => el.style.transform")
                page.evaluate("t => window.renderAt(t)", 3.2)
                tf_o0 = page.eval_on_selector(".koubo-scene-cam", "el => el.style.transform")
                page.evaluate("t => window.renderAt(t)", 5.8)
                tf_o1 = page.eval_on_selector(".koubo-scene-cam", "el => el.style.transform")
            finally:
                browser.close()

        self.assertEqual(errors, [])
        def _parse_scale(tf: str) -> float:
            return float(tf.split("scale(")[1].split(")")[0])

        self.assertGreater(_parse_scale(tf_p1), _parse_scale(tf_p0) + 0.05)
        self.assertLess(_parse_scale(tf_o1), _parse_scale(tf_o0) - 0.05)

    def test_virtual_camera_whip_zoom_chain_and_subtitle_stays_fixed(self) -> None:
        sb = {
            "meta": {"aspect": "16:9", "width": 640, "height": 360},
            "scenes": [
                {
                    "start": 0.0,
                    "end": 6.0,
                    "theme": "dark",
                    "template": "title_card",
                    "focus_zooms": [
                        {"id": "z1", "at": 1.0, "in_ms": 300, "hold_ms": 1000, "out_ms": 300, "zoom": 2.2, "target": [0.85, 0.20], "dim_outside": 0.35},
                        {"id": "z2", "at": 2.1, "in_ms": 300, "hold_ms": 800, "out_ms": 300, "zoom": 2.0, "target": [0.15, 0.80], "ease_in": "inout_expo"},
                    ],
                }
            ],
        }
        cues = normalize_camera_track(sb)
        self.assertEqual(len(cues), 2)
        # Before zoom: zero-copy pass-through
        s_idle = eval_camera_state(cues, 0.5)
        self.assertEqual(s_idle["active"], 0.0)
        # Mid whip-in: high speed + partial zoom
        s_in = eval_camera_state(cues, 1.08)
        self.assertGreater(s_in["zoom"], 1.3)
        self.assertGreater(s_in["speed"], 0.05)
        # Locked hold: exact target zoom, zero speed
        s_hold = eval_camera_state(cues, 1.65)
        self.assertAlmostEqual(s_hold["zoom"], 2.2, places=2)
        self.assertAlmostEqual(s_hold["speed"], 0.0, places=3)
        # Chained whip pan handoff: stays zoomed >= 1.9 without dipping back to 1.0
        s_chain = eval_camera_state(cues, 2.25)
        self.assertGreaterEqual(s_chain["zoom"], 1.95)
        self.assertGreater(s_chain["tx"], 0.2)
        self.assertLess(s_chain["tx"], 0.8)
        # Returned cleanly after second cue out_end
        s_end = eval_camera_state(cues, 4.0)
        self.assertEqual(s_end["active"], 0.0)

        # Frame warp produces exact size and brings bright corner target near center with zero black border
        img = np.full((360, 640, 3), 40, dtype=np.uint8)
        cv2.circle(img, (int(640 * 0.85), int(360 * 0.20)), 18, (255, 220, 80), -1)
        out_hold = apply_virtual_camera(img, s_hold)
        self.assertEqual(out_hold.shape, img.shape)
        for edge in (out_hold[0, :], out_hold[-1, :], out_hold[:, 0], out_hold[:, -1]):
            self.assertGreater(int(edge.mean()), 15)

        # _compose_frame applies virtual camera BEFORE subtitles so subtitle pixels stay identical
        gfx = np.full((360, 640, 3), 24, dtype=np.uint8)
        cv2.rectangle(gfx, (420, 40), (600, 120), (80, 140, 255), -1)
        src = np.zeros((360, 640, 3), dtype=np.uint8)
        tl = _build_person_timeline({"meta": {"no_presenter": True}, "person": [{"t": 0.0, "mode": "hidden"}]}, 640, 360, 640, 360)
        state = _eval_person_state(tl, 1.65)
        sub_r = _build_subtitle_renderer(640, 360, {"subtitle": {"style": "capsule_dark"}}, "gallery_white")
        c_plain, _ = _compose_frame(gfx, src, state, _MaskCache(), sub_r, "重点字幕保持不动", {"cx": 0.5, "cy": 0.4, "size": 0.5}, t=1.65, camera_cues=None)
        c_zoom, _ = _compose_frame(gfx, src, state, _MaskCache(), sub_r, "重点字幕保持不动", {"cx": 0.5, "cy": 0.4, "size": 0.5}, t=1.65, camera_cues=cues)
        # Top content region changed dramatically due to 2.2x focus zoom
        self.assertGreater(float(np.abs(c_zoom[:200].astype(np.float32) - c_plain[:200].astype(np.float32)).mean()), 8.0)
        # Central subtitle capsule band remains anchored and unchanged in brightness/position
        sub_plain = c_plain[295:345, 200:440]
        sub_zoom = c_zoom[295:345, 200:440]
        self.assertLess(float((np.abs(sub_zoom.astype(np.float32) - sub_plain.astype(np.float32)) > 40).mean()), 0.12)

        # TTS timing remap updates top-level camera_track and scene.focus_zooms anchors
        from koubo.tts import remap_storyboard_timings
        sb_tts = {
            "meta": {"aspect": "16:9", "no_presenter": True},
            "camera_track": [{"at": 2.0, "zoom": 2.0, "target": [0.5, 0.5]}],
            "scenes": [{"start": 0.0, "end": 4.0, "focus_zooms": [{"at": 1.0, "zoom": 1.8, "target": [0.3, 0.4]}]}],
        }
        old_subs = [{"start": 0.0, "end": 4.0, "text": "测试一句字幕"}]
        new_subs = [{"start": 0.0, "end": 8.0, "text": "测试一句字幕"}]
        remapped = remap_storyboard_timings(sb_tts, old_subs, new_subs, old_duration=4.0, new_duration=8.0)
        self.assertAlmostEqual(remapped["camera_track"][0]["at"], 4.0, places=2)
        self.assertAlmostEqual(remapped["scenes"][0]["focus_zooms"][0]["at"], 2.0, places=2)


if __name__ == "__main__":
    unittest.main()
