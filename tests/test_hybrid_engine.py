"""koubo 混合制引擎（media / receipts / stock / ledger / compose / jianying / qa）自动化测试套件。"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import cv2
import numpy as np
from PIL import Image

ROOT_DIR = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from koubo import audio, compose, jianying, ledger, media, qa, receipts, stock  # noqa: E402
from koubo.config import resolve_ffmpeg_binaries  # noqa: E402


def _make_test_video(path: Path, dur: float = 4.0, w: int = 640, h: int = 360, with_audio: bool = True) -> None:
    ffmpeg_bin, _ = resolve_ffmpeg_binaries()
    cmd = [
        ffmpeg_bin,
        "-y",
        "-v",
        "error",
        "-f",
        "lavfi",
        "-i",
        f"testsrc2=size={w}x{h}:rate=30:duration={dur}",
    ]
    if with_audio:
        cmd += ["-f", "lavfi", "-i", f"sine=frequency=440:sample_rate=48000:duration={dur}"]
    cmd += ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p"]
    if with_audio:
        cmd += ["-c:a", "aac", "-shortest"]
    else:
        cmd += ["-an"]
    cmd.append(str(path))
    subprocess.run(cmd, check=True)


def _make_test_image(path: Path, color: tuple[int, int, int], w: int = 1600, h: int = 900) -> None:
    arr = np.zeros((h, w, 3), dtype=np.uint8)
    arr[:, :] = color
    # 画一个带斜线与方格的图案，便于检验推镜变化与清晰度
    cv2.rectangle(arr, (w // 4, h // 4), (3 * w // 4, 3 * h // 4), (240, 210, 80), 12)
    cv2.line(arr, (0, 0), (w - 1, h - 1), (255, 255, 255), 6)
    Image.fromarray(arr).save(path, quality=92)


class HybridEngineTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="koubo_test_")
        self.proj = Path(self._tmp.name) / "proj"
        self.proj.mkdir(parents=True, exist_ok=True)
        (self.proj / "assets" / "broll").mkdir(parents=True, exist_ok=True)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_subpixel_ken_burns_smooth_and_clamped(self) -> None:
        img_path = self.proj / "assets" / "broll" / "photo_a.jpg"
        _make_test_image(img_path, (30, 80, 140))
        with Image.open(img_path) as im:
            f0 = media.render_photo_subpixel(im, 640, 360, elapsed_sec=0.0, rate_per_sec=0.015)
            f1 = media.render_photo_subpixel(im, 640, 360, elapsed_sec=2.0, rate_per_sec=0.015)
            f_fast = media.render_photo_subpixel(im, 640, 360, elapsed_sec=2.0, rate_per_sec=0.25)
            f_cap = media.render_photo_subpixel(im, 640, 360, elapsed_sec=2.0, rate_per_sec=media.MAX_KEN_BURNS_RATE)

        self.assertEqual(f0.shape, (360, 640, 3))
        self.assertEqual(f1.shape, (360, 640, 3))
        # 2 秒推进后画面应确实产生轻微像素变化
        self.assertGreater(float(np.mean(np.abs(f1.astype(np.float32) - f0.astype(np.float32)))), 0.5)
        # 超速参数应被钳位至 MAX_KEN_BURNS_RATE
        self.assertTrue(np.array_equal(f_fast, f_cap))

    def test_video_clip_prepare_and_loop(self) -> None:
        vid_src = self.proj / "assets" / "broll" / "clip_src.mp4"
        _make_test_video(vid_src, dur=2.0, w=640, h=360, with_audio=True)

        sb = {
            "meta": {"width": 1920, "height": 1080, "fps": 30},
            "media_clips": [
                {
                    "id": "v_loop",
                    "src": "assets/broll/clip_src.mp4",
                    "media_type": "video",
                    "layout": "full",
                    "start": 1.0,
                    "end": 4.5,
                    "trim_start": 0.5,
                    "loop": True,
                }
            ],
        }
        clips = media.normalize_media_clips(self.proj, sb, duration=6.0)
        self.assertEqual(len(clips), 1)
        out_mp4 = media.prepare_broll_video_clip(clips[0], self.proj / "output" / "assets" / "broll_clips", fps=30)
        self.assertTrue(out_mp4.is_file())

        from koubo.probe import probe_video

        info = probe_video(out_mp4)
        self.assertFalse(info["has_audio"])  # 强制静音
        self.assertAlmostEqual(info["duration"], 3.5, delta=0.25)

    def test_punch_zoom_timeline_and_instant_cut(self) -> None:
        sb = {
            "meta": {"face": {"cx": 0.5, "cy": 0.4, "size": 0.5}},
            "person": [
                {"t": 0.0, "mode": "full", "layout": "card", "align": "left"},
                {"t": 2.0, "mode": "full", "layout": "card", "align": "left", "zoom": 1.15},
                {"t": 4.0, "mode": "full", "layout": "card", "align": "left", "zoom": 1.0},
            ],
        }
        tl = compose._build_person_timeline(sb, 1080, 1920, 1920, 1080)
        self.assertEqual(tl[1]["dur"], 0.0)  # 同模式微推镜默认瞬切
        c0 = tl[0]["state"]["crop"]
        c1 = tl[1]["state"]["crop"]
        self.assertLess(c1[2], c0[2])  # 源裁切宽度缩小，表示画面推近
        self.assertAlmostEqual(c0[2] / c1[2], 1.15, delta=0.02)

    def test_capture_web_receipt_2x_dpi(self) -> None:
        html_file = self.proj / "sample_page.html"
        html_file.write_text(
            "<!doctype html><html><head><meta charset='utf-8'><title>官方报价证据</title></head>"
            "<body style='margin:0;background:#fff;padding:40px;font-family:sans-serif'>"
            "<div id='card' style='width:600px;padding:24px;border:2px solid #111'>"
            "<h1>AI 实测效率对比</h1><p id='metric'>平均提速 4.8 倍</p></div></body></html>",
            encoding="utf-8",
        )
        res = receipts.capture_web_receipt(
            self.proj,
            url=html_file.as_uri(),
            name="pricing_evidence",
            viewport_w=960,
            viewport_h=540,
            scale_factor=2.0,
            highlight_selector="#metric",
            wait_ms=150,
        )
        out_png = Path(res["file"])
        self.assertTrue(out_png.is_file())
        self.assertEqual(res["width"], 1920)
        self.assertEqual(res["height"], 1080)
        self.assertEqual(res["title"], "官方报价证据")
        self.assertTrue(Path(res["manifest"]).is_file())

    def test_ledger_detects_sha256_duplicate_and_allows_non_overlap_video(self) -> None:
        cut = self.proj / "cut.mp4"
        _make_test_video(cut, dur=12.0, w=640, h=360)
        img1 = self.proj / "assets" / "broll" / "pic1.jpg"
        img1_copy = self.proj / "assets" / "broll" / "pic1_renamed.jpg"
        _make_test_image(img1, (40, 120, 60))
        shutil.copy2(img1, img1_copy)

        vid_long = self.proj / "assets" / "broll" / "long_src.mp4"
        _make_test_video(vid_long, dur=10.0, w=640, h=360, with_audio=False)

        sb = {
            "meta": {"width": 1920, "height": 1080, "fps": 30},
            "scenes": [
                {"start": 0.0, "end": 4.0, "template": "a", "data": {"bg_image": "assets/broll/pic1.jpg"}},
                {"start": 4.0, "end": 8.0, "template": "b", "data": {}},
                {"start": 8.0, "end": 12.0, "template": "c", "data": {}},
            ],
            "media_clips": [
                {"id": "dup_img", "src": "assets/broll/pic1_renamed.jpg", "media_type": "photo", "layout": "overlay", "start": 4.2, "end": 6.0},
                {"id": "v_seg1", "src": "assets/broll/long_src.mp4", "media_type": "video", "layout": "full", "start": 6.2, "end": 8.2, "trim_start": 0.0},
                {"id": "v_seg2", "src": "assets/broll/long_src.mp4", "media_type": "video", "layout": "full", "start": 8.5, "end": 10.5, "trim_start": 5.0},
            ],
        }
        (self.proj / "storyboard.json").write_text(json.dumps(sb), encoding="utf-8")
        (self.proj / "subtitles.json").write_text("[]", encoding="utf-8")

        res = ledger.build_footage_ledger(self.proj, write=True)
        self.assertTrue((self.proj / "footage-ledger.json").is_file())
        # 改名复制的同 SHA-256 图片应被拦截；同一视频源 0-2s 与 5-7s 非重叠裁切应放行
        self.assertEqual(res["summary"]["reuse_violation_count"], 1)
        self.assertEqual(res["reuse_violations"][0]["kind"], "image_duplicate_reuse")

    def test_qa_gates_block_fake_video_fast_kb_and_pure_code(self) -> None:
        cut = self.proj / "cut.mp4"
        _make_test_video(cut, dur=65.0, w=640, h=360)
        img1 = self.proj / "assets" / "broll" / "p1.jpg"
        img2 = self.proj / "assets" / "broll" / "p2.jpg"
        _make_test_image(img1, (20, 40, 120))
        _make_test_image(img2, (120, 40, 20))

        sb = {
            "meta": {"width": 1920, "height": 1080, "fps": 30},
            "person": [{"t": 0.0, "mode": "hidden"}],
            "scenes": [
                {"start": i * 10.0, "end": min(65.0, (i + 1) * 10.0), "template": f"tpl_{i}", "theme": "dark" if i % 2 else "light", "animated": True, "data": {}}
                for i in range(7)
            ],
            "media_clips": [
                # 静图冒充 video + 超速 Ken Burns
                {"id": "fake_v", "src": "assets/broll/p1.jpg", "media_type": "video", "layout": "full", "start": 2.0, "end": 5.0, "ken_burns": {"rate_per_sec": 0.05}},
                {"id": "ok_p", "src": "assets/broll/p2.jpg", "media_type": "photo", "layout": "overlay", "start": 12.0, "end": 16.0},
            ],
        }
        (self.proj / "storyboard.json").write_text(json.dumps(sb), encoding="utf-8")
        (self.proj / "subtitles.json").write_text("[]", encoding="utf-8")

        report = qa.run_qa_audit(self.proj, mode="plan", strict=False)
        by_id = {c["id"]: c for c in report["checks"]}
        self.assertEqual(by_id["fake_video_broll"]["severity"], "fail")
        self.assertEqual(by_id["ken_burns_speed"]["severity"], "fail")
        self.assertEqual(by_id["pure_code_ratio"]["severity"], "fail")
        self.assertEqual(report["status"], "fail")

    def test_stock_local_library_and_circuit_breaker(self) -> None:
        lib_dir = Path(self._tmp.name) / "mock_broll_lib"
        (lib_dir / "fitness").mkdir(parents=True, exist_ok=True)
        vid = lib_dir / "fitness" / "gym_workout.mp4"
        _make_test_video(vid, dur=2.0, w=640, h=360, with_audio=False)
        (lib_dir / "index.json").write_text(
            json.dumps({"assets": [{"file": "fitness/gym_workout.mp4", "tags": ["健身房", "workout", "gym"], "license": "cc0"}]}),
            encoding="utf-8",
        )
        with mock.patch.object(stock, "ASSETS_BROLL_LIBRARY_DIR", lib_dir):
            res = stock.fetch_stock_assets(self.proj, query="健身房 workout", kind="video", count=2)
            self.assertEqual(res["provider"], "local")
            self.assertEqual(res["count"], 1)
            self.assertTrue(Path(res["candidates"][0]["file"]).is_file())

        # 验证 yt-dlp 未安装时给出友好提示
        with mock.patch("shutil.which", return_value=None):
            with self.assertRaisesRegex(RuntimeError, "yt-dlp"):
                stock.fetch_public_clip_ytdlp(self.proj, "https://example.com/v")

    def test_jianying_exports_independent_broll_tracks(self) -> None:
        cut = self.proj / "cut.mp4"
        _make_test_video(cut, dur=6.0, w=720, h=1280, with_audio=True)
        stage_clean = self.proj / "output" / "assets" / "stage_clean.mp4"
        stage_clean.parent.mkdir(parents=True, exist_ok=True)
        _make_test_video(stage_clean, dur=6.0, w=1920, h=1080, with_audio=False)

        broll_vid = self.proj / "assets" / "broll" / "city.mp4"
        _make_test_video(broll_vid, dur=3.0, w=640, h=360, with_audio=True)
        broll_img = self.proj / "assets" / "broll" / "evidence.jpg"
        _make_test_image(broll_img, (20, 60, 100))

        sb = {
            "meta": {"width": 1920, "height": 1080, "fps": 30, "face": {"cx": 0.5, "cy": 0.4, "size": 0.5}},
            "person": [
                {"t": 0.0, "mode": "full", "layout": "card", "align": "left"},
                {"t": 2.0, "mode": "full", "layout": "card", "align": "left", "zoom": 1.14},
                {"t": 4.0, "mode": "panel", "x": 60, "y": 96, "width": 356},
            ],
            "scenes": [],
            "media_clips": [
                {"id": "bg1", "src": "assets/broll/city.mp4", "media_type": "video", "layout": "bg_dim", "start": 0.0, "end": 2.0},
                {"id": "ov1", "src": "assets/broll/evidence.jpg", "media_type": "receipt", "layout": "overlay", "start": 2.2, "end": 4.0},
                {"id": "rp1", "src": "assets/broll/city.mp4", "media_type": "video", "layout": "right_panel", "start": 4.0, "end": 5.8, "trim_start": 0.5},
            ],
        }
        (self.proj / "storyboard.json").write_text(json.dumps(sb), encoding="utf-8")
        (self.proj / "subtitles.json").write_text(
            json.dumps([{"start": 0.2, "end": 2.5, "text": "测试独立剪映多轨导出"}]),
            encoding="utf-8",
        )

        res = jianying.export_jianying_draft(self.proj, draft_name="unit_test_draft", copy_to_jianying=False)
        self.assertEqual(res["broll_segments"], 3)
        draft_json = Path(res["local_draft_dir"]) / "draft_content.json"
        self.assertTrue(draft_json.is_file())
        data = json.loads(draft_json.read_text(encoding="utf-8"))
        v_tracks = [t for t in data["tracks"] if t["type"] == "video"]
        # 应包含 底纹原片轨 + 舞台轨 + 侧栏轨 + 人像主轨 + 前景轨 = 5 条视频轨
        self.assertEqual(len(v_tracks), 5)
        for m in (data["materials"].get("videos") or []) + (data["materials"].get("audios") or []):
            if m.get("path"):
                self.assertTrue(Path(m["path"]).is_file(), f"草稿引用素材缺失: {m['path']}")
        # 校验剪映动效轨音量未被翻倍放大（严防喧宾夺主）
        for tr in data["tracks"]:
            if tr.get("type") == "audio" and "动效" in str(tr.get("name", "")):
                for seg in tr.get("segments") or []:
                    self.assertLessEqual(float(seg.get("volume", 0.0)), 0.35)

    def test_voice_mastering_reduces_noise_floor_and_improves_snr(self) -> None:
        """验证人声母带链可抑制房间与高频沙沙底噪、提升信噪比，绝不反向拉爆底噪。"""
        sr = audio.SAMPLE_RATE
        dur = 8.0
        n = int(dur * sr)
        t = np.arange(n, dtype=np.float64) / sr
        rng = np.random.default_rng(2026)

        # 模拟持续环境底噪（约 -36dB）+ 间歇人声说话段（约 -16dB）
        noise = rng.normal(0.0, 0.016, size=n)
        speech_mask = np.zeros(n, dtype=np.float64)
        for st, ed in ((0.6, 2.2), (3.0, 4.8), (5.6, 7.2)):
            i0, i1 = int(st * sr), int(ed * sr)
            u = np.linspace(0.0, 1.0, i1 - i0)
            env = np.minimum(1.0, u / 0.04) * np.minimum(1.0, (1.0 - u) / 0.04)
            speech_mask[i0:i1] = env
        voice_tone = speech_mask * (
            0.16 * np.sin(2.0 * np.pi * 185.0 * t)
            + 0.10 * np.sin(2.0 * np.pi * 490.0 * t)
            + 0.05 * np.sin(2.0 * np.pi * 1250.0 * t)
        )
        sig = np.column_stack([voice_tone + noise, voice_tone + noise]).astype(np.float32)
        wav_src = self.proj / "noisy_voice.wav"
        audio._write_stereo_wav(wav_src, sig, sr)

        out_wav = self.proj / "voice_mastered.wav"
        mastered, vm = audio.extract_mastered_voice(wav_src, out_voice_wav=out_wav, duration=dur, return_metrics=True)
        self.assertTrue(out_wav.is_file())
        self.assertEqual(mastered.shape[1], 2)
        # 信噪比应显著提升（不再像旧版 makeup=6.5 那样暴跌）
        self.assertGreater(vm["snr_gain_db"], 4.0)
        self.assertGreater(vm["mastered"]["snr_db"], 24.0)
        # 峰值安全无削波
        self.assertLessEqual(float(np.max(np.abs(mastered))), 0.92)

    def test_sfx_curated_policy_prevents_spam_and_stays_below_voice(self) -> None:
        """验证精选内容驱动音效：不刷屏、温情段不用电子 pop、多样化且不喧宾夺主。"""
        sr = audio.SAMPLE_RATE
        dur = 42.0
        n = int(dur * sr)
        t = np.arange(n, dtype=np.float64) / sr
        speech = (0.20 * np.sin(2.0 * np.pi * 220.0 * t) * (np.sin(2.0 * np.pi * 0.4 * t) > -0.3)).astype(np.float32)
        wav_src = self.proj / "speech_42s.wav"
        audio._write_stereo_wav(wav_src, np.column_stack([speech, speech]), sr)

        sb = {
            "audio": {
                "bgm_enabled": True,
                "bgm_volume": 0.16,
                "bgm_segments": [
                    {"start": 0.0, "end": 22.0, "style": "business_pulse", "volume": 0.16},
                    {"start": 22.0, "end": 42.0, "style": "warm_story", "volume": 0.16},
                ],
                "sfx_enabled": True,
                "sfx_volume": 0.48,  # 故意传入旧版偏大音量，验证自动收敛护栏
                "sfx_cues": [
                    {"t": 8.0, "name": "camera_shutter", "gain": 1.0},
                    {"t": 15.0, "name": "strike_slash", "gain": 1.0},
                ],
            },
            "person": [
                {"t": 0.0, "mode": "full", "layout": "card"},
                {"t": 3.0, "mode": "full", "layout": "card", "zoom": 1.15},  # Punch Zoom 不应配风声
                {"t": 6.0, "mode": "hidden"},
                {"t": 20.0, "mode": "full", "layout": "card"},  # 自然切回人物不应硬配风声
            ],
            "scenes": [
                {"start": 0.0, "end": 6.0, "template": "hero_callout", "sfx": "pop_card", "data": {"beats": [1.0, 2.0, 3.0, 4.0]}},
                {"start": 6.0, "end": 12.0, "template": "body_sim", "sfx": "scan_ping", "data": {"snap_at": 8.0, "anim_at": [7.0, 8.0, 9.0, 10.0, 11.0]}},
                {"start": 12.0, "end": 14.0, "template": "chapter_bumper", "data": {}},
                {"start": 14.0, "end": 22.0, "template": "chat_battle", "sfx": "pop_card", "data": {"beats": [14.4, 16.5, 18.8], "strike_at": 15.0}},
                {
                    "start": 22.0,
                    "end": 42.0,
                    "template": "letter_ui",
                    "sfx": "pop_card",
                    "step_sfx": "pop_card",
                    "data": {
                        "letter_at": 26.0,
                        "stamp_at": 38.0,
                        "anim_at": [23.0, 24.5, 26.0, 29.0, 32.0, 35.0, 38.0],
                    },
                },
            ],
        }
        events = audio.build_sfx_events(sb, dur)
        # 42s 视频克制精选，绝不出现几十声刷屏
        self.assertGreaterEqual(len(events), 5)
        self.assertLessEqual(len(events), 15)
        # 温情 letter_ui 段（22-42s）中绝不出现塑料电子 pop_card / tick_roll
        warm_names = {e["name"] for e in events if e["time"] >= 22.0}
        self.assertTrue(warm_names.isdisjoint({"pop_card", "tick_roll", "scan_ping"}))
        self.assertIn("paper_rustle", warm_names)
        # Punch Zoom (3.0s) 不加 whoosh_cut
        self.assertFalse(any(abs(e["time"] - 3.0) < 0.3 and e["name"] == "whoosh_cut" for e in events))
        # 所有增益均被收敛到克制区间（绝不盖过人声）
        self.assertLessEqual(max(e["gain"] for e in events), 0.32)
        # 音色多样化
        self.assertGreaterEqual(len({e["name"] for e in events}), 4)

        # 验证完整混音后 SFX 峰值严格低于人声有效峰值
        mixed_wav = self.proj / "output" / "mixed_audio.wav"
        report = audio.render_mixed_audio(wav_src, sb, mixed_wav, duration=dur)
        voice_arr = audio._read_audio_stereo_f32(Path(report["voice_mastered_path"]))
        v_ref = float(np.percentile(np.abs(voice_arr[:, 0])[np.abs(voice_arr[:, 0]) > 0.015], 95))
        self.assertLess(report["sfx_peak_level"], v_ref * 0.78)


if __name__ == "__main__":
    unittest.main(verbosity=2)
