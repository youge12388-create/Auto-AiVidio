"""Unit tests for the tokenized polarized theme system (Blueprint §2.3 & §4.1)."""

from __future__ import annotations

import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from koubo.lookdev import STYLE_PRESETS
from koubo.themes import (
    POLARITY_KEYS,
    THEMES,
    contrast_ratio,
    get_theme,
    get_tokens,
    list_themes,
    render_css_block,
    render_js_tokens,
)

STAGE_HTML = ROOT / "templates" / "stage.html"
GEN_SCRIPT = ROOT / "scripts" / "gen_theme_tokens.py"


class ThemeTokensTest(unittest.TestCase):
    def test_ten_themes_have_light_dark_all_keys(self) -> None:
        ids = list_themes()
        self.assertEqual(len(ids), 10, f"Expected 10 themes, got {len(ids)}: {ids}")
        expected = {
            "saas_violet",
            "editorial_mono",
            "wallstreet_gold",
            "cinema_atelier",
            "cyber_prism",
            "gallery_white",
            "archival_paper",
            "midnight_blueprint",
            "porcelain_jade",
            "warm_studio",
        }
        self.assertEqual(set(ids), expected)
        for tid in ids:
            th = get_theme(tid)
            self.assertIn("light", th)
            self.assertIn("dark", th)
            self.assertIn("surface", th)
            self.assertIn("type", th)
            self.assertIn("motion_feel", th)
            self.assertIn("radius", th)
            self.assertIn("subtitle", th)
            for pol in ("light", "dark"):
                toks = get_tokens(tid, pol)
                for k in POLARITY_KEYS:
                    self.assertIn(k, toks, f"Theme {tid}.{pol} missing key {k}")
                    self.assertTrue(str(toks[k]).strip(), f"Theme {tid}.{pol}.{k} is empty")
                self.assertIn("surface", toks)
                self.assertIn("motion", toks)

    def test_saas_violet_differs_from_editorial_mono(self) -> None:
        sv_l = get_tokens("saas_violet", "light")
        em_l = get_tokens("editorial_mono", "light")
        sv_d = get_tokens("saas_violet", "dark")
        em_d = get_tokens("editorial_mono", "dark")
        self.assertNotEqual(sv_l["accent"].lower(), em_l["accent"].lower())
        self.assertNotEqual(sv_d["accent"].lower(), em_d["accent"].lower())
        self.assertNotEqual(sv_l["bg"].lower(), em_l["bg"].lower())
        self.assertNotEqual(sv_l["surface"], em_l["surface"])
        self.assertNotEqual(sv_l["type"]["display"], em_l["type"]["display"])

    def test_gen_theme_tokens_check_in_sync(self) -> None:
        proc = subprocess.run(
            [sys.executable, str(GEN_SCRIPT), "--check"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
        )
        self.assertEqual(
            proc.returncode,
            0,
            f"scripts/gen_theme_tokens.py --check failed:\nstdout={proc.stdout}\nstderr={proc.stderr}",
        )
        css = render_css_block()
        js = render_js_tokens()
        for tid in list_themes():
            self.assertIn(f'data-aesthetic="{tid}"', css)
            self.assertIn(f'"{tid}"', js)

    def test_no_hardcoded_neon_hex_outside_token_block(self) -> None:
        raw = STAGE_HTML.read_text(encoding="utf-8")
        stripped = re.sub(
            r"/\* @@THEME_TOKENS_BEGIN@@ \*/.*?/\* @@THEME_TOKENS_END@@ \*/",
            "",
            raw,
            flags=re.DOTALL,
        )
        neon_pat = re.compile(
            r"#(?:22D3EE|34D399|0EA5E9|6366F1|EC4899|06B6D4|10B981|7C5CFF|A855F7|F43F5E|38BDF8|818CF8|A78BFA|F472B6)\b",
            re.IGNORECASE,
        )
        hits = neon_pat.findall(stripped)
        self.assertEqual(hits, [], f"Found hardcoded neon hex literals outside token block: {hits[:12]}")

    def test_polarity_accent_contrast_wcag_ge_4_5(self) -> None:
        for tid in list_themes():
            for pol in ("light", "dark"):
                toks = get_tokens(tid, pol)
                cr_accent = contrast_ratio(toks["accent"], toks["bg"])
                self.assertGreaterEqual(
                    cr_accent,
                    4.5,
                    f"{tid}.{pol} accent {toks['accent']} on bg {toks['bg']} has WCAG contrast {cr_accent:.2f} < 4.5",
                )
                cr_ink = contrast_ratio(toks["ink"], toks["bg"])
                self.assertGreaterEqual(
                    cr_ink,
                    7.0,
                    f"{tid}.{pol} ink {toks['ink']} on bg {toks['bg']} has WCAG contrast {cr_ink:.2f} < 7.0",
                )

    def test_theme_overrides_and_unknown_fallback(self) -> None:
        fb = get_theme("nonexistent_theme_xyz")
        self.assertEqual(fb["id"], "saas_violet")
        ov = get_tokens(
            "archival_paper",
            "dark",
            overrides={"dark": {"accent": "#E0A44A"}, "surface": {"dark": "halftone"}, "motion_feel": "snappy"},
        )
        self.assertEqual(ov["accent"], "#E0A44A")
        self.assertEqual(ov["surface"], "halftone")
        self.assertEqual(ov["motion_feel"], "snappy")
        self.assertAlmostEqual(ov["motion"]["dur_scale"], 0.85, places=2)
        # Ensure original THEMES dict was not mutated
        self.assertEqual(THEMES["archival_paper"]["dark"]["accent"], "#C29445")

    def test_lookdev_presets_cover_all_ten_themes(self) -> None:
        self.assertEqual(set(STYLE_PRESETS.keys()), set(list_themes()))
        for tid, preset in STYLE_PRESETS.items():
            self.assertEqual(preset["aesthetic"], tid)
            self.assertEqual({preset["presenter_theme"], preset["graphic_theme"]}, {"light", "dark"})


if __name__ == "__main__":
    unittest.main()
