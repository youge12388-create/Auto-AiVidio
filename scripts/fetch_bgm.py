"""按 assets/audio/custom/manifest.json 一键拉取 5 首 CC-BY 3.0 真实情绪 BGM 并转码为 48kHz 立体声 WAV。"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT_DIR / "src"))

from koubo.config import ASSETS_AUDIO_CUSTOM_DIR, resolve_ffmpeg_binaries  # noqa: E402

UA = {"User-Agent": "AutoAiVidio/2.0 (CC-BY BGM Bootstrap)"}


def main() -> None:
    manifest_path = ASSETS_AUDIO_CUSTOM_DIR / "manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"找不到 BGM 清单文件: {manifest_path}")

    items = json.loads(manifest_path.read_text(encoding="utf-8"))
    ffmpeg_bin, _ = resolve_ffmpeg_binaries()
    ASSETS_AUDIO_CUSTOM_DIR.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="koubo_bgm_") as tmp:
        tmp_dir = Path(tmp)
        for item in items:
            out_wav = ASSETS_AUDIO_CUSTOM_DIR / item["file"]
            if out_wav.is_file() and out_wav.stat().st_size > 100_000:
                print(f"[SKIP] 已存在: {out_wav.name} ({item.get('title')})")
                continue
            url = item["source_url"]
            print(f"[GET ] {out_wav.name} <- {item.get('title')} ({item.get('license')})")
            raw_mp3 = tmp_dir / f"{item['slot']}.mp3"
            req = urllib.request.Request(url, headers=UA)
            raw_mp3.write_bytes(urllib.request.urlopen(req, timeout=60).read())
            # 截取前 96 秒并标准化为 48kHz 立体声 WAV（供无缝循环与 Vocal Pocket EQ 使用）
            cmd = [
                ffmpeg_bin,
                "-y",
                "-v",
                "error",
                "-i",
                str(raw_mp3),
                "-t",
                "96",
                "-ac",
                "2",
                "-ar",
                "48000",
                "-c:a",
                "pcm_s16le",
                str(out_wav),
            ]
            subprocess.run(cmd, check=True)
            print(f"[OK  ] 已就绪: {out_wav} ({out_wav.stat().st_size // 1024} KB)")

    print("全部 5 套真实情绪 BGM 准备完成。")


if __name__ == "__main__":
    main()
