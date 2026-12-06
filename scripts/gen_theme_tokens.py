"""Generate or verify synchronized theme token blocks in templates/stage.html and vibe/vibe_kit.js.

Usage:
    python scripts/gen_theme_tokens.py          # update marker blocks in place
    python scripts/gen_theme_tokens.py --check  # exit 0 if in sync, non-zero otherwise
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from koubo.themes import render_css_block, render_js_tokens  # noqa: E402

STAGE_HTML_PATH = ROOT / "templates" / "stage.html"
VIBE_KIT_PATH = ROOT / "vibe" / "vibe_kit.js"

STAGE_BEGIN = "/* @@THEME_TOKENS_BEGIN@@ */"
STAGE_END = "/* @@THEME_TOKENS_END@@ */"

VIBE_BEGIN = "/* @@VIBE_THEME_TOKENS_BEGIN@@ */"
VIBE_END = "/* @@VIBE_THEME_TOKENS_END@@ */"


def _replace_marker_block(text: str, begin: str, end: str, body: str) -> tuple[str, bool]:
    pattern = re.compile(
        re.escape(begin) + r".*?" + re.escape(end),
        flags=re.DOTALL,
    )
    match = pattern.search(text)
    if not match:
        raise RuntimeError(f"Marker block not found: {begin} ... {end}")
    replacement = f"{begin}\n{body}\n  {end}"
    new_text = text[: match.start()] + replacement + text[match.end() :]
    return new_text, (new_text != text)


def sync_tokens(check_only: bool = False) -> list[str]:
    """Sync token blocks; return list of out-of-sync file paths."""
    targets = [
        (STAGE_HTML_PATH, STAGE_BEGIN, STAGE_END, render_css_block()),
        (VIBE_KIT_PATH, VIBE_BEGIN, VIBE_END, render_js_tokens()),
    ]
    changed: list[str] = []
    for path, begin, end, body in targets:
        raw = path.read_text(encoding="utf-8")
        # Normalize CRLF only for comparison, preserve existing newline style on write
        eol = "\r\n" if "\r\n" in raw else "\n"
        norm_raw = raw.replace("\r\n", "\n")
        norm_body = body.replace("\r\n", "\n")
        updated_norm, is_diff = _replace_marker_block(norm_raw, begin, end, norm_body)
        if is_diff:
            changed.append(str(path.relative_to(ROOT)))
            if not check_only:
                out_text = updated_norm.replace("\n", eol)
                path.write_text(out_text, encoding="utf-8", newline="")
    return changed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Sync theme token blocks from src/koubo/themes.py")
    parser.add_argument(
        "--check",
        action="store_true",
        help="Verify token blocks are in sync without modifying files; exit 1 if drift detected.",
    )
    args = parser.parse_args(argv)
    changed = sync_tokens(check_only=args.check)
    if args.check:
        if changed:
            print(f"[FAIL] Theme token blocks out of sync: {', '.join(changed)}", file=sys.stderr)
            return 1
        print("[OK] Theme token blocks in sync.")
        return 0
    if changed:
        print(f"[UPDATED] Synced theme token blocks: {', '.join(changed)}")
    else:
        print("[OK] Theme token blocks already up to date.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
