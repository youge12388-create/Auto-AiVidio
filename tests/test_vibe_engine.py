"""Lightweight unit tests for the Vibe Motion core (vibe.py + vibe/vibe_kit.js + vibe/stage.html)."""
from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
VIBE_DIR = ROOT / "vibe"
STAGE_HTML = VIBE_DIR / "stage.html"


class TestVibeMotionCore(unittest.TestCase):
    def test_vibe_cli_help(self) -> None:
        res = subprocess.run(
            [sys.executable, str(ROOT / "vibe.py"), "--help"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=True,
        )
        for cmd in ("analyze", "preview", "render"):
            self.assertIn(cmd, res.stdout)

    def test_vibe_kit_deterministic_springs_and_webgl_stage(self) -> None:
        demo_film = ROOT / "projects" / "vibe_user_demo" / "film.js"
        if not demo_film.is_file():
            self.skipTest("Local demo project projects/vibe_user_demo/film.js not present")
        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                headless=True,
                args=[
                    "--allow-file-access-from-files",
                    "--enable-webgl",
                    "--ignore-gpu-blocklist",
                ],
            )
            page = browser.new_page(viewport={"width": 1920, "height": 1080})
            url = f"{STAGE_HTML.as_uri()}?mode=render&film=../projects/vibe_user_demo/film.js"
            page.goto(url, wait_until="load")
            page.wait_for_function("() => window.__vibeReady === true", timeout=15000)

            res = page.evaluate(
                """() => {
                    const K = window.VibeKit;
                    const s0 = K.spring(0);
                    const sMid = K.spring(0.25, { stiffness: 200, damping: 16 });
                    const sEnd = K.spring(3.0, { stiffness: 200, damping: 16 });
                    const p1 = window.__vibeFramePlan(1.5);
                    const p4 = window.__vibeFramePlan(11.0);
                    const meta = window.__vibeMeta();
                    window.__vibeRender(3.55, 'back');
                    window.__vibeRender(3.55, 'front');
                    return {
                        s0, sMid, sEnd,
                        p1Mode: p1.passMode,
                        p4Mode: p4.passMode,
                        sfxCount: (meta.sfx || []).length,
                        subCount: (meta.subtitles || []).length,
                    };
                }"""
            )
            browser.close()

        self.assertEqual(res["s0"], 0)
        self.assertGreater(res["sMid"], 0.6)
        self.assertAlmostEqual(res["sEnd"], 1.0, places=3)
        self.assertEqual(res["p1Mode"], "sandwich")
        self.assertEqual(res["p4Mode"], "full")
        self.assertGreaterEqual(res["sfxCount"], 20)
        self.assertGreaterEqual(res["subCount"], 5)

    def test_vibe_anime_route_a_single_pass_stage(self) -> None:
        anime_film = ROOT / "projects" / "vibe_anime_demo" / "film.js"
        if not anime_film.is_file():
            self.skipTest("Local demo project projects/vibe_anime_demo/film.js not present")
        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                headless=True,
                args=[
                    "--allow-file-access-from-files",
                    "--enable-webgl",
                    "--ignore-gpu-blocklist",
                ],
            )
            page = browser.new_page(viewport={"width": 1920, "height": 1080})
            url = f"{STAGE_HTML.as_uri()}?mode=render&film=../projects/vibe_anime_demo/film.js"
            page.goto(url, wait_until="load")
            page.wait_for_function("() => window.__vibeReady === true", timeout=15000)

            res = page.evaluate(
                """() => {
                    const p1 = window.__vibeFramePlan(1.45);
                    const meta = window.__vibeMeta();
                    window.__vibeRender(1.45, 'all');
                    const cardCues = (meta.sfx || []).filter(s => String(s.name).startsWith('card_deal_'));
                    return {
                        p1Mode: p1.passMode,
                        totalSfx: (meta.sfx || []).length,
                        cardDeals: cardCues.length,
                        hasStereoPan: cardCues.some(s => Math.abs(s.pan || 0) > 0.3),
                    };
                }"""
            )
            browser.close()

        self.assertEqual(res["p1Mode"], "full")
        self.assertGreaterEqual(res["cardDeals"], 14)
        self.assertTrue(res["hasStereoPan"])

    def test_render_cli_hard_gates_block_without_preview_or_approval(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / "gate_proj"
            out_dir = proj / "output"
            out_dir.mkdir(parents=True, exist_ok=True)

            # 1) vibe.py render blocks when preview_sheet.jpg is missing
            r1 = subprocess.run(
                [sys.executable, str(ROOT / "vibe.py"), "render", str(proj)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            self.assertEqual(r1.returncode, 2)
            self.assertIn("[GATE BLOCKED]", r1.stderr)

            # 2) vibe.py render STILL blocks when preview_sheet.jpg exists but --approved is missing
            (out_dir / "preview_sheet.jpg").write_bytes(b"\xff\xd8\xff")
            r2 = subprocess.run(
                [sys.executable, str(ROOT / "vibe.py"), "render", str(proj)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            self.assertEqual(r2.returncode, 2)
            self.assertIn("[GATE BLOCKED]", r2.stderr)
            self.assertIn("--approved", r2.stderr)

            # 3) make_video.py render blocks when contact_sheet.jpg is missing
            r3 = subprocess.run(
                [sys.executable, str(ROOT / "make_video.py"), "render", str(proj)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            self.assertEqual(r3.returncode, 2)
            self.assertIn("[GATE BLOCKED]", r3.stderr)

            # 4) make_video.py render STILL blocks when contact_sheet.jpg exists but --approved is missing
            (out_dir / "contact_sheet.jpg").write_bytes(b"\xff\xd8\xff")
            r4 = subprocess.run(
                [sys.executable, str(ROOT / "make_video.py"), "render", str(proj)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            self.assertEqual(r4.returncode, 2)
            self.assertIn("[GATE BLOCKED]", r4.stderr)
            self.assertIn("--approved", r4.stderr)


if __name__ == "__main__":
    unittest.main()
