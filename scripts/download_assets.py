"""从 GitHub Releases 按需下载可选大体积素材资源包（BGM 真实编曲包 / 精选无版权空镜包）。

本仓库默认保持轻量克隆（仅随仓携带代码、44 槽轻量 CC0 Foley 音效、16 套可复用动效组件、视觉词典与 YuNet 人脸模型），
大体积多段 BGM 与共享空镜池托管在 GitHub Releases，由使用者按需自由选择是否下载。

用法示例:
    python scripts/download_assets.py --list
    python scripts/download_assets.py --bgm
    python scripts/download_assets.py --broll
    python scripts/download_assets.py --all
"""

from __future__ import annotations

import argparse
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_REPO = "youge12388-create/Auto-AiVidio"

PACKS: dict[str, dict[str, str]] = {
    "bgm": {
        "filename": "auto-aividio-bgm-pack.zip",
        "desc": "8 首 CC-BY 3.0 真实多段编曲 BGM 音频包（解压至 assets/audio/custom/）",
    },
    "broll": {
        "filename": "auto-aividio-broll-pack.zip",
        "desc": "精选免版权高清实拍空镜基础包（解压至 assets/broll_library/）",
    },
}

UA = {"User-Agent": "AutoAiVidio-AssetDownloader/1.0"}


def _build_url(repo: str, tag: str, filename: str) -> str:
    if not tag or tag.lower() == "latest":
        return f"https://github.com/{repo}/releases/latest/download/{filename}"
    return f"https://github.com/{repo}/releases/download/{tag}/{filename}"


def _safe_extract_zip(zip_path: Path, dest_root: Path) -> list[str]:
    extracted: list[str] = []
    root_resolved = dest_root.resolve()
    with zipfile.ZipFile(zip_path, "r") as zf:
        for member in zf.infolist():
            if member.is_dir():
                continue
            target = (root_resolved / member.filename).resolve()
            if root_resolved not in target.parents:
                raise RuntimeError(f"Unsafe archive entry blocked: {member.filename}")
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(member, "r") as src, target.open("wb") as dst:
                while True:
                    chunk = src.read(1024 * 256)
                    if not chunk:
                        break
                    dst.write(chunk)
            extracted.append(member.filename)
    return extracted


def download_pack(pack_key: str, *, repo: str = DEFAULT_REPO, tag: str = "latest") -> int:
    info = PACKS[pack_key]
    filename = info["filename"]
    url = _build_url(repo, tag, filename)
    print(f"[assets] 正在下载可选资源包 [{pack_key}]: {info['desc']}")
    print(f"         下载地址: {url}")

    with tempfile.TemporaryDirectory(prefix="aividio_pack_") as tmp:
        zip_path = Path(tmp) / filename
        req = urllib.request.Request(url, headers=UA)
        try:
            with urllib.request.urlopen(req, timeout=180) as resp:
                total = int(resp.headers.get("Content-Length") or 0)
                done = 0
                with zip_path.open("wb") as out:
                    while True:
                        buf = resp.read(1024 * 512)
                        if not buf:
                            break
                        out.write(buf)
                        done += len(buf)
                        if total > 0:
                            pct = min(100.0, done * 100.0 / total)
                            print(f"\r         已下载: {done / 1048576:.1f} / {total / 1048576:.1f} MB ({pct:.0f}%)", end="", flush=True)
                if total > 0:
                    print()
        except urllib.error.HTTPError as exc:
            print(f"[assets] 下载失败 (HTTP {exc.code}): {url}", file=sys.stderr)
            return 1
        except Exception as exc:
            print(f"[assets] 下载失败: {exc}", file=sys.stderr)
            return 1

        files = _safe_extract_zip(zip_path, ROOT_DIR)
        print(f"[assets] 解压完成 [{pack_key}]: 共写入 {len(files)} 个文件。")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="按需下载 Auto-AiVidio GitHub Releases 可选资源包")
    parser.add_argument("--list", action="store_true", help="查看可选资源包清单")
    parser.add_argument("--bgm", action="store_true", help="下载真实多段编曲 BGM 音频包")
    parser.add_argument("--broll", action="store_true", help="下载精选免版权空镜基础包")
    parser.add_argument("--all", action="store_true", help="下载全部可选资源包")
    parser.add_argument("--repo", default=DEFAULT_REPO, help=f"GitHub 仓库，默认 {DEFAULT_REPO}")
    parser.add_argument("--tag", default="latest", help="Release 标签名，默认 latest")
    args = parser.parse_args()

    if args.list or not (args.bgm or args.broll or args.all):
        print("Auto-AiVidio 可选素材资源包（托管于 GitHub Releases，按需自选下载）：")
        for key, info in PACKS.items():
            print(f"  --{key:<6s} {info['filename']:<32s} {info['desc']}")
        print("\n示例：python scripts/download_assets.py --bgm")
        return 0

    selected = list(PACKS.keys()) if args.all else [k for k in PACKS if getattr(args, k, False)]
    for key in selected:
        rc = download_pack(key, repo=args.repo, tag=args.tag)
        if rc != 0:
            return rc
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
