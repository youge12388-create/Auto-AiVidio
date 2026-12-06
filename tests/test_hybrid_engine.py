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

from koubo import audio, compose, jianying, ledger, media, qa, receipts, stock, tts  # noqa: E402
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

    def test_six_spatial_3d_and_converge_components(self) -> None:
        from koubo import graphics

        card_img = self.proj / "assets" / "broll" / "card_shot.jpg"
        _make_test_image(card_img, (40, 95, 160), w=640, h=360)

        tpls = [
            ("orbit_3d_ring", "dark", {"focus_at": 1.6, "cards": [{"tag": "A1", "title": "实景卡片", "image": "assets/broll/card_shot.jpg"}]}),
            ("scroll_converge", "dark", {"converge_at": 3.5}),
            ("stage_wall_3d", "light", {"focus_at": [5.4]}),
            ("particle_converge", "dark", {"converge_at": 7.5, "target_num": 3567}),
            ("deck_shuffle_3d", "dark", {"fan_at": 8.6, "flip_at": [9.1, 9.5]}),
            ("beam_hub_matrix", "light", {"beats": [10.8, 11.4], "layout": "right"}),
        ]
        scenes = []
        sample_times: list[float] = []
        for idx, (tpl, theme, data) in enumerate(tpls):
            st = idx * 2.0
            ed = st + 2.0
            scenes.append({"start": st, "end": ed, "template": tpl, "theme": theme, "data": data})
            sample_times.extend([round(st + 0.5, 2), round(st + 1.3, 2)])

        sb = {
            "meta": {"width": 1920, "height": 1080, "fps": 30},
            "scenes": scenes,
        }
        frames = list(
            graphics.render_graphics_frames(
                sb,
                sample_times,
                use_cache=True,
                transparent_intervals=[(0.3, 1.6)],
                base_dir=self.proj,
            )
        )
        self.assertEqual(len(frames), 12)
        # 第 0 幕处于透明叠层区间，应返回 BGRA 且同时包含透明背景像素与不透明前景像素
        self.assertEqual(frames[0].shape, (1080, 1920, 4))
        alpha_ch = frames[0][:, :, 3]
        self.assertLess(int(np.min(alpha_ch)), 10)
        self.assertGreater(int(np.max(alpha_ch)), 240)

        # 每一款 3D / 聚合组件在相邻采样时刻都必须产生连续运动（即使 use_cache=True 且含 light 主题）
        for i in range(6):
            f_a = frames[i * 2][:, :, :3].astype(np.float32)
            f_b = frames[i * 2 + 1][:, :, :3].astype(np.float32)
            diff = float(np.mean(np.abs(f_b - f_a)))
            self.assertGreater(diff, 0.25, f"{tpls[i][0]} 未产生连续帧间运动")

        sfx_events = audio.build_sfx_events(sb, 12.0)
        self.assertGreaterEqual(len(sfx_events), 4)
        self.assertLessEqual(len(sfx_events), 16)

    def test_v35_expanded_42_effects_36_sfx_and_content_matcher(self) -> None:
        from koubo import graphics, matcher

        # 1. 校验 36 类内置音效全部可生成且 rich / ultra 两档阶梯密度生效
        assets = audio.ensure_default_audio_assets()
        self.assertGreaterEqual(len(assets) - 5, 36)  # 扣除 5 首 BGM 后 >= 36 类 SFX

        scenes = [
            {"start": 0.0, "end": 3.0, "template": "floating_wing_badges", "theme": "dark", "data": {"beats": [0.5, 1.2, 2.0]}},
            {"start": 3.0, "end": 6.0, "template": "kinetic_typo_stomp", "theme": "dark", "data": {"beats": [3.3, 4.0, 4.8]}},
            {"start": 6.0, "end": 9.0, "template": "paper_balance_scale", "theme": "light", "data": {}},
            {"start": 9.0, "end": 12.0, "template": "terminal_code_matrix", "theme": "dark", "data": {"beats": [9.6, 10.4, 11.2]}},
            {"start": 12.0, "end": 15.0, "template": "stamp_verdict_seal", "theme": "light", "data": {"stamp_at": 12.6}},
            {"start": 15.0, "end": 18.0, "template": "radar_pentagon_chart", "theme": "dark", "data": {"beats": [15.6, 16.4, 17.2]}},
        ]
        person = [
            {"t": 0.0, "mode": "full", "layout": "card"},
            {"t": 2.2, "mode": "full", "layout": "card", "zoom": 1.14},
            {"t": 6.0, "mode": "panel"},
            {"t": 12.0, "mode": "hidden"},
        ]
        ev_curated = audio.build_sfx_events({"meta": {"pacing": "curated"}, "person": person, "scenes": scenes}, 18.0)
        ev_rich = audio.build_sfx_events({"meta": {"pacing": "rich"}, "person": person, "scenes": scenes}, 18.0)
        ev_ultra = audio.build_sfx_events({"meta": {"pacing": "ultra"}, "person": person, "scenes": scenes}, 18.0)
        self.assertGreater(len(ev_rich), len(ev_curated))
        self.assertGreaterEqual(len(ev_ultra), len(ev_rich))

        # 2. 抽检新增的 20 套舞台特效渲染无异常且具备帧间动态
        new_tpls = [
            "floating_wing_badges", "kinetic_typo_stomp", "paper_balance_scale", "sticker_relay_handoff",
            "masonry_media_collage", "spotlight_x_ray", "console_hud_telemetry", "terminal_code_matrix",
            "highlighter_doc_extract", "phone_mockup_reels", "danmaku_barrage_storm", "before_after_wipe",
            "glitch_cyber_alert", "stamp_verdict_seal", "funnel_conversion", "radar_pentagon_chart",
            "bar_race_leaderboard", "timeline_evolution", "mindmap_burst", "magazine_editorial_split",
        ]
        fx_scenes = [
            {"start": i * 2.0, "end": (i + 1) * 2.0, "template": name, "theme": "light" if i % 3 == 1 else "dark", "data": {}}
            for i, name in enumerate(new_tpls)
        ]
        sample_ts: list[float] = []
        for i in range(len(new_tpls)):
            sample_ts.extend([round(i * 2.0 + 0.35, 2), round(i * 2.0 + 1.25, 2)])
        frames = list(graphics.render_graphics_frames({"meta": {"width": 1920, "height": 1080}, "scenes": fx_scenes}, sample_ts, use_cache=True, base_dir=self.proj))
        self.assertEqual(len(frames), len(new_tpls) * 2)
        for i, name in enumerate(new_tpls):
            diff = float(np.mean(np.abs(frames[i * 2 + 1].astype(np.float32) - frames[i * 2].astype(np.float32))))
            self.assertGreater(diff, 0.08, f"新增特效 {name} 未检测到帧间动态")

        # 3. 校验内容语义槽位拆解与不重样特效推荐
        subs = [
            {"start": 0.0, "end": 2.4, "text": "很多人以为做口播视频只能靠十几个死板模板"},
            {"start": 2.4, "end": 5.2, "text": "其实接入AI多源并发检索后效率直接提升10倍"},
            {"start": 5.2, "end": 8.4, "text": "第一步自动解析程序员代码与浏览器网页证据"},
            {"start": 8.4, "end": 11.6, "text": "第二步为小红书和抖音匹配海量高清实拍画面"},
            {"start": 11.6, "end": 15.0, "text": "最后总结一句话：内容驱动才是高完播率核心"},
        ]
        slots_rich = matcher.analyze_content_slots(subs, pacing="rich")
        slots_ultra = matcher.analyze_content_slots(subs, pacing="ultra")
        self.assertGreaterEqual(len(slots_ultra), len(slots_rich))
        rec_tpls = [s["recommended_effect"]["template"] for s in slots_ultra]
        for j in range(1, len(rec_tpls)):
            self.assertNotEqual(rec_tpls[j], rec_tpls[j - 1])

    def test_v4_aesthetic_profiles_bokeh_bg_and_qa_audit(self) -> None:
        from koubo import graphics, matcher

        self.assertGreaterEqual(len(matcher.STAGE_EFFECT_CATALOG), 45)

        # 1. 验证 bg_dim 奶油柔焦与去饱和处理正常生效
        sharp_img = np.zeros((360, 640, 3), dtype=np.uint8)
        cv2.rectangle(sharp_img, (180, 80), (460, 280), (0, 255, 255), -1)  # 高饱和硬边色块
        bokeh_out = media._apply_dim_and_vignette(sharp_img, dim=0.68, vignette=True, blur_sigma=16.0, desaturate=0.35)
        self.assertEqual(bokeh_out.shape, sharp_img.shape)
        # 硬边跳变经奶油柔焦后梯度显著平滑，且饱和度被温和收敛
        edge_raw = float(np.max(np.abs(np.diff(sharp_img.astype(np.float32), axis=1))))
        edge_bokeh = float(np.max(np.abs(np.diff(bokeh_out.astype(np.float32), axis=1))))
        self.assertLess(edge_bokeh, edge_raw * 0.25)

        # 2. 验证三大高定母版与新增 3 套百万播放级旗舰原语渲染正常且低饱和克制
        profiles = [
            ("editorial_mono", "editorial_stat_sheet", "light"),
            ("wallstreet_gold", "cinema_stage_chart", "dark"),
            ("cinema_atelier", "atelier_title_plate", "dark"),
        ]
        for aes, tpl, thm in profiles:
            sb = {
                "meta": {"width": 1920, "height": 1080, "aesthetic": aes},
                "chapters": [{"name": "01 成本", "start": 0.0}, {"name": "02 图表", "start": 0.1}],
                "scenes": [{"start": 0.0, "end": 3.0, "template": tpl, "theme": thm, "data": {}}],
            }
            f_pair = list(graphics.render_graphics_frames(sb, [0.35, 1.55], use_cache=True, base_dir=self.proj))
            self.assertEqual(len(f_pair), 2)
            diff = float(np.mean(np.abs(f_pair[1].astype(np.float32) - f_pair[0].astype(np.float32))))
            self.assertGreater(diff, 0.12, f"{aes}/{tpl} 未产生平滑动态演进")
            hsv = cv2.cvtColor(f_pair[1], cv2.COLOR_BGR2HSV)
            self.assertLess(float(np.mean(hsv[:, :, 1])), 75.0, f"{aes}/{tpl} 违反低饱和克制审美定律")

        # 3. 验证 pill 与 cinema 双模高定字幕及 QA 光学审美审计
        canvas = np.full((1080, 1920, 3), 24, dtype=np.uint8)
        compose._SubtitleRenderer(1920, 1080, style="pill").render_overlay(canvas, "高定无描边深邃胶囊字幕")
        compose._SubtitleRenderer(1920, 1080, style="cinema").render_overlay(canvas, "无框电影级柔光暗托字幕")
        self.assertGreater(int(np.max(canvas)), 220)

        vid_ok = self.proj / "clean_aes.mp4"
        _make_test_video(vid_ok, dur=2.0, w=640, h=360, with_audio=False)
        audit = qa._audit_visual_aesthetics(vid_ok)
        self.assertEqual(audit["flash_spikes"], 0)
        self.assertGreater(audit["sampled_frames"], 5)

    def test_v5_saas_violet_own_first_and_window_frame(self) -> None:
        from koubo import graphics, matcher

        # 1. 全量组件目录已扩充至 >= 51 套，覆盖 6 套标杆白紫 SaaS 高定原语
        self.assertGreaterEqual(len(matcher.STAGE_EFFECT_CATALOG), 51)
        ids = {x["id"] for x in matcher.STAGE_EFFECT_CATALOG}
        saas_tpls = [
            "saas_hero_metric",
            "saas_compare_flow",
            "saas_receipt_verdict",
            "saas_sidebar_showcase",
            "saas_curve_flow",
            "saas_window_stage",
        ]
        for tpl in saas_tpls:
            self.assertIn(tpl, ids)

        # 2. 验证 6 套白紫 SaaS 模板在 saas_violet 母版下全部平滑演进且低饱和克制
        for tpl in saas_tpls:
            thm = "dark" if tpl in ("saas_sidebar_showcase", "saas_window_stage") else "light"
            sb = {
                "meta": {"width": 1920, "height": 1080, "aesthetic": "saas_violet", "brand": "MUSE AI", "status_pill": "24H 实测"},
                "chapters": [{"name": "01 引入", "start": 0.0}],
                "scenes": [{"start": 0.0, "end": 3.0, "template": tpl, "theme": thm, "data": {
                    "tabs": [{"no": "01", "title": "实机接入", "cards": [{"stat": "24H", "caption": "自动运行", "tag": "LIVE"}]}],
                    "rows": [{"no": "01", "label": "BOSS 自动投递", "sub": "全流程", "value": "已跑通"}],
                    "logs": [{"text": "01 接管 Chrome", "status": "✓ 已连接"}],
                }}],
            }
            frames = list(graphics.render_graphics_frames(sb, [0.25, 1.35], use_cache=True, base_dir=self.proj))
            self.assertEqual(len(frames), 2)
            hsv = cv2.cvtColor(frames[1], cv2.COLOR_BGR2HSV).astype(np.float32)
            # 感知彩度 (S * V / 255)，避免极低亮度炭黑底 (V≈20) 的 HSV 除法放大失真
            chroma = float(np.mean(hsv[:, :, 1] * (hsv[:, :, 2] / 255.0)))
            self.assertLess(chroma, 35.0, f"saas_violet/{tpl} 感知彩度超标 ({chroma:.1f})")

        # 3. 验证 saas_window 窗口顶栏缓存合成与自有素材优先匹配（零默认外网爬虫）
        raw_frame = np.full((600, 1000, 3), 60, dtype=np.uint8)
        framed = media._apply_saas_window_frame(
            raw_frame, 1000, 646, frame_style="saas_window", window_title="Chrome · 实机演示", status_badge="LIVE"
        )
        self.assertEqual(framed.shape, (646, 1000, 3))
        self.assertGreater(float(np.mean(framed[:44])), 210.0)  # 浅色 macOS 顶栏正常绘制

        own_src = self.proj / "own_src_dir"
        own_src.mkdir(parents=True, exist_ok=True)
        _make_test_video(own_src / "muse操作boss-1.mp4", dur=1.5, w=320, h=180, with_audio=False)
        plan = matcher.match_project_assets(
            self.proj,
            own_dir=own_src,
            own_first=True,
            external_stock=False,
            with_receipts=False,
            text_override="我们用 Muse 全自动 BOSS 投递简历，整套自己跑完。",
        )
        self.assertEqual(plan["strategy"], "own_first_saas_hybrid")
        self.assertEqual(plan["summary"]["own_assets_count"], 1)
        self.assertEqual(plan["summary"]["receipts_captured"], 0)

    def test_v6_ledger_reviews_face_detect_and_stage_plugins(self) -> None:
        """验证 meta.visual_reviews + assets/own 台账读取、人脸自动加载与轻量 custom_stage.js/css 插件注入。"""
        from koubo import face, graphics

        # 1. 台账应读取 meta.visual_reviews 并自动扫描 assets/own/
        cut = self.proj / "cut.mp4"
        _make_test_video(cut, dur=8.0, w=640, h=360)
        own_dir = self.proj / "assets" / "own"
        own_dir.mkdir(parents=True, exist_ok=True)
        own_vid = own_dir / "demo_app.mp4"
        own_pic = own_dir / "demo_card.jpg"
        _make_test_video(own_vid, dur=4.0, w=640, h=360, with_audio=False)
        _make_test_image(own_pic, (35, 75, 145))

        sb = {
            "meta": {
                "width": 1920,
                "height": 1080,
                "aesthetic": "saas_violet",
                "brand": "KOUBO LAB",
                "visual_reviews": {
                    "assets/own/demo_app.mp4": {"score": 5, "note": "自有真机录屏"},
                    "assets/own/demo_card.jpg": {"score": 4, "note": "自有界面截图"},
                },
            },
            "scenes": [
                {"start": 0.0, "end": 4.0, "template": "my_plugin_card", "theme": "light", "data": {"label": "PLUGIN_OK"}},
                {"start": 4.0, "end": 8.0, "template": "saas_hero_metric", "theme": "dark", "data": {}},
            ],
            "media_clips": [
                {"id": "c1", "src": "assets/own/demo_app.mp4", "media_type": "video", "layout": "full", "start": 1.0, "end": 4.0},
            ],
        }
        (self.proj / "storyboard.json").write_text(json.dumps(sb, ensure_ascii=False), encoding="utf-8")
        (self.proj / "subtitles.json").write_text("[]", encoding="utf-8")

        led = ledger.build_footage_ledger(self.proj, write=True)
        self.assertEqual(led["summary"]["total_assets_indexed"], 2)  # 含未使用的 assets/own/demo_card.jpg
        self.assertEqual(led["summary"]["used_unique_assets"], 1)
        self.assertEqual(led["summary"]["reviewed_used_count"], 1)
        used_asset = [a for a in led["assets"] if a["usages"]][0]
        self.assertEqual(used_asset["review_score"], 5.0)
        self.assertEqual(used_asset["provider"], "own_asset")

        # 2. face_detect.json 自动回退加载
        (self.proj / "face_detect.json").write_text(
            json.dumps({"detected": True, "face": {"cx": 0.42, "cy": 0.36, "size": 0.58}}),
            encoding="utf-8",
        )
        loaded_face = face.load_project_face(self.proj, sb)
        self.assertAlmostEqual(loaded_face["cx"], 0.42, delta=0.001)
        self.assertAlmostEqual(loaded_face["cy"], 0.36, delta=0.001)

        # 3. 轻量 custom_stage.js + custom_stage.css 注入共享 templates/stage.html 正常渲染且动态演进
        (self.proj / "custom_stage.css").write_text(
            ".plugin-box{position:absolute;inset:120px;border-radius:24px;background:#7C4DFF;color:#fff;font-size:64px;display:flex;align-items:center;justify-content:center;}",
            encoding="utf-8",
        )
        (self.proj / "custom_stage.js").write_text(
            """
            window.KouboStage.registerRenderer("my_plugin_card", function (scene, t) {
              const p = window.KouboStage.helpers.pr(t, scene.start, scene.start + 1.5);
              const el = document.createElement("div");
              el.className = "plugin-box";
              el.style.transform = `translateY(${((1 - p) * 140).toFixed(1)}px)`;
              el.textContent = (scene.data && scene.data.label) || "CUSTOM";
              return el;
            });
            """,
            encoding="utf-8",
        )
        frames = list(graphics.render_graphics_frames(sb, [0.2, 1.4], use_cache=True, base_dir=self.proj))
        self.assertEqual(len(frames), 2)
        self.assertEqual(frames[0].shape, (1080, 1920, 3))
        diff = float(np.mean(np.abs(frames[1].astype(np.float32) - frames[0].astype(np.float32))))
        self.assertGreater(diff, 1.0, "自定义插件组件应产生明显帧间动态且不被静态缓存冻结")

        # QA 应识别轻量插件为 pass 而非惩罚未复制万行 stage.html
        report = qa.run_qa_audit(self.proj, mode="plan", strict=False)
        by_id = {c["id"]: c for c in report["checks"]}
        self.assertEqual(by_id["custom_stage"]["severity"], "pass")
        self.assertIn("custom_stage.js", report["metrics"]["stage_plugins"])

    def test_v6_short_video_qa_restraint_and_real_foley(self) -> None:
        """验证取消 60 秒短片 QA 豁免、新增短片视觉收束检查以及 custom 真实 CC0 Foley 覆盖。"""
        # 1. 验证 assets/audio/custom/ 已接入 >= 12 类真实 Foley 实录并优先被 audio 引擎加载
        summary = audio.get_custom_audio_summary()
        self.assertGreaterEqual(summary["custom_sfx_count"], 12)
        assets = audio.ensure_default_audio_assets()
        self.assertEqual(assets["ui_click"].parent.name, "custom")
        self.assertEqual(assets["wood_tap"].parent.name, "custom")

        # 2. 42 秒短片全隐藏真人 + 纯代码 > 60% + 堆叠 10 种模板：必须触发 pure_code FAIL、visual_restraint WARN、person_presence WARN
        cut = self.proj / "cut.mp4"
        _make_test_video(cut, dur=42.0, w=640, h=360)
        sb = {
            "meta": {"width": 1920, "height": 1080, "aesthetic": "saas_violet", "brand": "DEMO", "pacing": "rich"},
            "person": [{"t": 0.0, "mode": "hidden"}],
            "scenes": [
                {"start": i * 4.2, "end": min(42.0, (i + 1) * 4.2), "template": f"tpl_{i}", "theme": "dark" if i % 2 else "light", "animated": True, "data": {}}
                for i in range(10)
            ],
            "media_clips": [],
        }
        (self.proj / "storyboard.json").write_text(json.dumps(sb), encoding="utf-8")
        (self.proj / "subtitles.json").write_text("[]", encoding="utf-8")

        report = qa.run_qa_audit(self.proj, mode="plan", strict=False)
        by_id = {c["id"]: c for c in report["checks"]}
        self.assertEqual(by_id["pure_code_ratio"]["severity"], "fail")
        self.assertEqual(by_id["visual_restraint"]["severity"], "warn")
        self.assertEqual(by_id["person_presence"]["severity"], "warn")
        # 即使没有 projects/<name>/stage.html，启用 saas_violet + brand 也应通过 custom_stage
        self.assertEqual(by_id["custom_stage"]["severity"], "pass")

    def test_v6_hotwords_roughcut_and_portrait_9x16_pipeline(self) -> None:
        """验证热词加载、文本级口播粗剪与还原、以及原生 9:16 竖屏全链路（舞台/B-roll/字幕/剪映/QA）。"""
        from koubo import asr, graphics, roughcut

        # 1. 热词合并加载
        (self.proj / "hotwords.txt").write_text("# 领域术语\nMuse, BOSS直聘\nAntigravity\n", encoding="utf-8")
        hws = asr.load_hotwords(self.proj, extra_hotwords="BOSS直聘, 剪映专业版")
        self.assertEqual(hws, ["Muse", "BOSS直聘", "Antigravity", "剪映专业版"])

        # 2. 文本级口播粗剪分析、执行与回滚
        cut = self.proj / "cut.mp4"
        _make_test_video(cut, dur=10.0, w=540, h=960, with_audio=True)
        transcript = {
            "language": "zh",
            "duration": 10.0,
            "segments": [
                {"id": 0, "start": 0.2, "end": 0.7, "text": "呃", "words": [{"word": "呃", "start": 0.2, "end": 0.7, "prob": 0.9}]},
                {"id": 1, "start": 1.0, "end": 2.4, "text": "今天分享一个", "words": [{"word": "今天", "start": 1.0, "end": 1.6}, {"word": "分享一个", "start": 1.6, "end": 2.4}]},
                {"id": 2, "start": 2.6, "end": 4.8, "text": "今天分享一个超级好用的AI工具", "words": [{"word": "今天", "start": 2.6, "end": 3.1}, {"word": "分享一个", "start": 3.1, "end": 3.8}, {"word": "超级好用的AI工具", "start": 3.8, "end": 4.8}]},
                {"id": 3, "start": 6.4, "end": 9.2, "text": "三分钟就能全自动出片", "words": [{"word": "三分钟", "start": 6.4, "end": 7.2}, {"word": "就能全自动出片", "start": 7.2, "end": 9.2}]},
            ],
        }
        (self.proj / "transcript.json").write_text(json.dumps(transcript, ensure_ascii=False), encoding="utf-8")
        (self.proj / "subtitles.json").write_text("[]", encoding="utf-8")

        plan = roughcut.analyze_roughcut(self.proj, max_pause=0.50, write=True)
        reasons = {c["reason"] for c in plan["cuts"]}
        self.assertIn("filler_standalone", reasons)
        self.assertIn("retake_ng", reasons)
        self.assertIn("long_pause", reasons)

        applied = roughcut.apply_roughcut(self.proj)
        self.assertTrue(applied["applied"])
        self.assertLess(applied["new_duration"], 8.0)
        self.assertTrue((self.proj / "cut_raw.mp4").is_file())
        new_subs = json.loads((self.proj / "subtitles.json").read_text(encoding="utf-8"))
        full_sub_text = "".join(s["text"] for s in new_subs)
        self.assertIn("超级好用的AI工具", full_sub_text)
        self.assertNotIn("呃", full_sub_text)

        self.assertTrue(roughcut.restore_roughcut(self.proj))

        # 3. 原生 9:16 竖屏母版全链路（1080x1920 舞台 + B-roll 边界 + 折行字幕 + 剪映草稿）
        broll_img = self.proj / "assets" / "broll" / "portrait_card.jpg"
        _make_test_image(broll_img, (40, 85, 160), w=1280, h=720)
        sb_p = {
            "meta": {"aspect": "9:16", "aesthetic": "saas_violet", "brand": "MUSE AI", "status_pill": "竖屏实测"},
            "person": [{"t": 0.0, "mode": "full", "layout": "card"}, {"t": 3.0, "mode": "panel"}],
            "scenes": [
                {"start": 0.0, "end": 5.0, "template": "saas_hero_metric", "theme": "light", "data": {"giant": "24H"}},
                {"start": 5.0, "end": 10.0, "template": "saas_compare_flow", "theme": "dark", "data": {}},
            ],
            "media_clips": [
                {"id": "ov_p", "src": "assets/broll/portrait_card.jpg", "media_type": "photo", "layout": "overlay", "start": 1.0, "end": 4.0},
                {"id": "rp_p", "src": "assets/broll/portrait_card.jpg", "media_type": "photo", "layout": "right_panel", "start": 5.0, "end": 8.0},
            ],
        }
        (self.proj / "storyboard.json").write_text(json.dumps(sb_p, ensure_ascii=False), encoding="utf-8")
        (self.proj / "subtitles.json").write_text(
            json.dumps([{"start": 0.5, "end": 4.0, "text": "这是一条测试抖音竖屏安全区自动折行的超长字幕文案"}], ensure_ascii=False),
            encoding="utf-8",
        )

        # 校验 9:16 舞台渲染尺寸为 (1920, 1080, 3)
        p_frames = list(graphics.render_graphics_frames(sb_p, [1.0, 6.0], use_cache=True, base_dir=self.proj))
        self.assertEqual(p_frames[0].shape, (1920, 1080, 3))
        self.assertEqual(p_frames[1].shape, (1920, 1080, 3))

        # 校验 9:16 B-roll 盒模型均严格落在 1080x1920 内且留出底部抖音安全区
        norm_p = media.normalize_media_clips(self.proj, sb_p, duration=10.0, canvas_w=1080, canvas_h=1920)
        for c in norm_p:
            bx, by, bw, bh = c["box"]
            self.assertLessEqual(bx + bw, 1080)
            self.assertLessEqual(by + bh, 1920 - 300)

        # 校验 9:16 字幕渲染在底部安全区上方且不越界
        canvas_p = np.full((1920, 1080, 3), 24, dtype=np.uint8)
        compose._SubtitleRenderer(1080, 1920, style="pill").render_overlay(
            canvas_p, "这是一条测试抖音竖屏安全区自动折行的超长字幕文案"
        )
        # 底部 260px 抖音文案栏区域应保持干净未被字幕覆盖
        self.assertEqual(int(np.max(canvas_p[1920 - 260 :, :])), 24)
        # 安全区上方应出现字幕亮像素
        self.assertGreater(int(np.max(canvas_p[1200 : 1920 - 280, :])), 220)

        # 校验 9:16 剪映草稿分辨率为 1080x1920
        stage_clean = self.proj / "output" / "assets" / "stage_clean.mp4"
        stage_clean.parent.mkdir(parents=True, exist_ok=True)
        _make_test_video(stage_clean, dur=10.0, w=1080, h=1920, with_audio=False)
        jy_res = jianying.export_jianying_draft(self.proj, draft_name="unit_portrait_9x16", copy_to_jianying=False)
        jy_data = json.loads((Path(jy_res["local_draft_dir"]) / "draft_content.json").read_text(encoding="utf-8"))
        self.assertEqual(jy_data["canvas_config"]["width"], 1080)
        self.assertEqual(jy_data["canvas_config"]["height"], 1920)

    def test_v7_srt_fast_track_and_storyboard_plan(self) -> None:
        """验证剪映 SRT 零耗时直通导入（免 Whisper 与免静音重剪）以及前置可读分镜确认表生成。"""
        from koubo import asr, planner

        inp = self.proj / "input.mp4"
        _make_test_video(inp, dur=8.0, w=640, h=360, with_audio=True)

        ext_srt = Path(self._tmp.name) / "jianying_export.srt"
        ext_srt.write_text(
            "\ufeff1\n00:00:00,200 --> 00:00:02,600\n只要3个skill就能自动剪视频！\n\n"
            "2\n00:00:02.800 --> 00:00:05.400\n<i>先看风格预演图</i>，\n再确认分镜表。\n\n"
            "3\n00:00:05,600 --> 00:00:07,800\n{\\an8}最后打开工作台微调并一键导出。\n",
            encoding="utf-8",
        )

        # 通过 CLI 运行 prep --srt，验证跳过 Whisper 与静音切除
        proc = subprocess.run(
            [
                sys.executable,
                str(ROOT_DIR / "make_video.py"),
                "prep",
                str(self.proj),
                "--srt",
                str(ext_srt),
                "--no-face-detect",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=True,
        )
        self.assertIn("SRT 导入完成", proc.stdout)
        self.assertTrue((self.proj / "input.srt").is_file())
        self.assertTrue((self.proj / "cut.mp4").is_file())
        subs = json.loads((self.proj / "subtitles.json").read_text(encoding="utf-8"))
        self.assertEqual(len(subs), 3)
        self.assertEqual(subs[0]["text"], "只要3个skill就能自动剪视频")
        self.assertEqual(subs[1]["text"], "先看风格预演图， 再确认分镜表")
        self.assertEqual(subs[2]["text"], "最后打开工作台微调并一键导出")

        # 测试长句自动拆分选项
        split_items = asr.parse_srt_text(
            "1\n00:00:00,000 --> 00:00:04,000\n这是一段非常长的剪映合并字幕，我们需要验证超长时可以按标点自动拆分。\n",
            max_chars=12,
        )
        self.assertGreaterEqual(len(split_items), 2)

        # 未写 storyboard.json 时生成初版分镜表
        draft_plan = planner.build_storyboard_plan(self.proj, pacing="curated", aesthetic="saas_violet", write=True)
        self.assertEqual(draft_plan["source_mode"], "draft_from_transcript")
        self.assertGreaterEqual(draft_plan["shots_count"], 1)
        md_text = Path(draft_plan["plan_md_path"]).read_text(encoding="utf-8")
        self.assertIn("只要3个skill就能自动剪视频", md_text)

        # 写完 storyboard.json 后刷新锁定分镜表
        sb = {
            "meta": {"aspect": "16:9", "aesthetic": "saas_violet", "brand": "KOUBO AI"},
            "person": [{"t": 0.0, "mode": "full", "layout": "card"}, {"t": 4.0, "mode": "panel"}],
            "audio": {"sfx_cues": [{"t": 4.0, "sfx": "whoosh_cut"}]},
            "scenes": [
                {"start": 0.0, "end": 4.0, "template": "person_callout", "theme": "light", "data": {"title": "开场痛点"}},
                {"start": 4.0, "end": 8.0, "template": "saas_hero_metric", "theme": "dark", "data": {"metric": "3×", "title": "效率飙升"}},
            ],
            "media_clips": [],
        }
        (self.proj / "storyboard.json").write_text(json.dumps(sb, ensure_ascii=False), encoding="utf-8")
        final_plan = planner.build_storyboard_plan(self.proj, write=True)
        self.assertEqual(final_plan["source_mode"], "storyboard")
        self.assertEqual(final_plan["shots_count"], 2)
        final_md = Path(final_plan["plan_md_path"]).read_text(encoding="utf-8")
        self.assertIn("saas_hero_metric", final_md)
        self.assertIn("whoosh_cut", final_md)

    def test_v7_lookdev_previews_reference_palette_and_subtitle_controls(self) -> None:
        """验证前置风格定调预演图（含对标参考色板反推）、元素缩放与字幕位置字号控制。"""
        from koubo import graphics, lookdev

        cut = self.proj / "cut.mp4"
        _make_test_video(cut, dur=6.0, w=640, h=360, with_audio=False)
        (self.proj / "subtitles.json").write_text(
            json.dumps(
                [
                    {"start": 0.2, "end": 2.4, "text": "只要3个步骤就能完成口播精剪"},
                    {"start": 2.6, "end": 5.5, "text": "先看风格预演图再确定分镜不返工"},
                ],
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

        # 构造一张暗底 + 鲜明珊瑚橙主强调色的对标参考图
        ref_img = self.proj / "ref_style.png"
        arr = np.full((720, 1280, 3), (18, 20, 28), dtype=np.uint8)  # RGB 深炭底
        arr[180:540, 320:960] = (242, 92, 46)  # RGB 鲜明珊瑚橙强调区
        Image.fromarray(arr).save(ref_img)

        res = lookdev.generate_style_previews(
            self.proj,
            styles=["saas_violet", "wallstreet_gold"],
            aspect="16:9",
            ref_path=ref_img,
            brand="TEST LAB",
        )
        self.assertEqual(len(res["options"]), 3)  # 2 预设 + 1 对标复刻
        self.assertEqual(res["options"][-1]["key"], "ref_matched")
        self.assertTrue(Path(res["style_preview_jpg"]).is_file())
        self.assertTrue(Path(res["style_preview_html"]).is_file())
        self.assertTrue(Path(res["manifest_path"]).is_file())
        self.assertEqual(res["ref_analysis"]["dominant_theme"], "dark")
        self.assertTrue(res["ref_analysis"]["extracted_accent_hex"].startswith("#"))

        # 验证 meta.palette 与 scene.scale 在 stage.html 中真实生效
        pal = res["ref_analysis"]["palette"]
        sb_normal = {
            "meta": {"width": 1920, "height": 1080, "aesthetic": "saas_violet", "palette": pal},
            "scenes": [{"start": 0.0, "end": 4.0, "template": "saas_hero_metric", "theme": "light", "scale": 1.0, "data": {"metric": "3×", "title": "正常缩放"}}],
        }
        sb_scaled = {
            "meta": {"width": 1920, "height": 1080, "aesthetic": "saas_violet", "palette": pal},
            "scenes": [{"start": 0.0, "end": 4.0, "template": "saas_hero_metric", "theme": "light", "scale": 0.72, "offset_y": -60, "data": {"metric": "3×", "title": "正常缩放"}}],
        }
        f_norm = list(graphics.render_graphics_frames(sb_normal, [1.5], use_cache=False, base_dir=self.proj))[0]
        f_scl = list(graphics.render_graphics_frames(sb_scaled, [1.5], use_cache=False, base_dir=self.proj))[0]
        self.assertGreater(float(np.mean(np.abs(f_norm.astype(np.float32) - f_scl.astype(np.float32)))), 2.0)

        # 验证 meta.subtitle 的 font_size / bottom_margin / y_offset 真实移动字幕像素位置
        c_low = np.zeros((1080, 1920, 3), dtype=np.uint8)
        c_high = np.zeros((1080, 1920, 3), dtype=np.uint8)
        compose._build_subtitle_renderer(1920, 1080, {"subtitle": {"style": "pill", "font_size": 42, "bottom_margin": 42, "y_offset": 0}}, "saas_violet").render_overlay(c_low, "字幕位置测试")
        compose._build_subtitle_renderer(1920, 1080, {"subtitle": {"style": "pill", "font_size": 52, "bottom_margin": 42, "y_offset": -220}}, "saas_violet").render_overlay(c_high, "字幕位置测试")
        ys_low = np.where(c_low.max(axis=2) > 120)[0]
        ys_high = np.where(c_high.max(axis=2) > 120)[0]
        self.assertLess(float(np.mean(ys_high)), float(np.mean(ys_low)) - 180.0)

    def test_v7_studio_workbench_api_and_audio_stems(self) -> None:
        """验证本地可视化微调工作台 HTTP API（含 Range 视频流、路径穿越防护、保存回写）以及三路独立音轨导出。"""
        import threading
        import urllib.error
        import urllib.request
        from koubo import studio

        cut = self.proj / "cut.mp4"
        _make_test_video(cut, dur=4.0, w=640, h=360, with_audio=True)
        sb = {
            "meta": {"aspect": "16:9", "aesthetic": "saas_violet", "brand": "STUDIO TEST"},
            "audio": {"bgm_style": "clean_minimal", "bgm_volume": 0.14, "sfx_cues": [{"t": 1.0, "sfx": "wood_tap"}]},
            "person": [{"t": 0.0, "mode": "full", "layout": "card"}],
            "scenes": [{"start": 0.0, "end": 4.0, "template": "saas_hero_metric", "theme": "light", "data": {"metric": "10×"}}],
            "media_clips": [],
        }
        (self.proj / "storyboard.json").write_text(json.dumps(sb, ensure_ascii=False), encoding="utf-8")
        (self.proj / "subtitles.json").write_text(
            json.dumps([{"start": 0.2, "end": 3.5, "text": "工作台保存与三路音轨测试"}], ensure_ascii=False),
            encoding="utf-8",
        )
        (self.proj / "custom_stage.css").write_text("/* studio-plugin-sentinel */", encoding="utf-8")

        # 1. 验证三路独立分轨导出 (voice / bgm / sfx)
        mixed_wav = self.proj / "output" / "mixed_audio.wav"
        mixed_wav.parent.mkdir(parents=True, exist_ok=True)
        aud_res = audio.render_mixed_audio(cut, sb, mixed_wav, duration=4.0, export_stems=True)
        stems = aud_res.get("stems") or {}
        for k in ("voice", "bgm", "sfx"):
            self.assertTrue(Path(stems[k]).is_file(), f"缺少独立分轨: {k}")
            self.assertGreater(Path(stems[k]).stat().st_size, 1024)

        # 2. 启动本机工作台 HTTP 服务（port=0 随机空闲端口）并测试全套端点
        server, url = studio.create_studio_server(self.proj, port=0)
        th = threading.Thread(target=server.serve_forever, daemon=True)
        th.start()
        try:
            # 首页 HTML
            with urllib.request.urlopen(url) as resp:
                body = resp.read().decode("utf-8")
                self.assertEqual(resp.status, 200)
                self.assertIn("KOUBO STUDIO", body)

            # /stage 自动注入项目 custom_stage.css
            with urllib.request.urlopen(url + "stage") as resp:
                stage_html = resp.read().decode("utf-8")
                self.assertIn("studio-plugin-sentinel", stage_html)

            # /api/state 返回完整项目状态与目录
            with urllib.request.urlopen(url + "api/state") as resp:
                st = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(st["project"], self.proj.name)
                self.assertEqual(st["canvas"]["width"], 1920)
                self.assertGreaterEqual(len(st["catalog"]["effects"]), 50)

            # /media/cut.mp4 支持 HTTP Range 分片拖动
            req_range = urllib.request.Request(url + "media/cut.mp4", headers={"Range": "bytes=0-1023"})
            with urllib.request.urlopen(req_range) as resp:
                self.assertEqual(resp.status, 206)
                self.assertEqual(len(resp.read()), 1024)

            # 路径穿越防护应返回 404
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(url + "media/../../make_video.py")
            self.assertEqual(ctx.exception.code, 404)

            # POST /api/save 回写 storyboard.json、留备份并刷新 storyboard_plan.md
            sb["meta"]["subtitle"] = {"style": "cinema", "font_size": 48, "bottom_margin": 60, "y_offset": -40}
            sb["meta"]["base_uri"] = "/media/"
            sb["scenes"][0]["scale"] = 0.88
            save_req = urllib.request.Request(
                url + "api/save",
                data=json.dumps({"storyboard": sb}, ensure_ascii=False).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(save_req) as resp:
                sv = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(sv["ok"])

            saved_sb = json.loads((self.proj / "storyboard.json").read_text(encoding="utf-8"))
            self.assertNotIn("base_uri", saved_sb["meta"])
            self.assertEqual(saved_sb["meta"]["subtitle"]["font_size"], 48)
            self.assertAlmostEqual(saved_sb["scenes"][0]["scale"], 0.88)
            self.assertTrue((self.proj / "storyboard.orig.bak.json").is_file())
            self.assertTrue((self.proj / "storyboard_plan.md").is_file())
        finally:
            server.shutdown()
            server.server_close()

    def test_v8_sound_skill_fusion_priority_heuristics_inspect_and_project_sfx(self) -> None:
        """验证融合 vibe-motion/sound 后的多源检索优先级、口碑与描述启发式、声学包络质检、去静音标准化、槽位升级与项目专属 assets/sfx/ 混音。"""
        from koubo import sfx

        # 1. 验证 sfx_sources.json 搜索优先级配置与状态统计
        st = sfx.get_sfx_sources_status()
        self.assertEqual(st["search_priority"], ["kenney", "freesound", "mixkit", "pixabay"])
        self.assertEqual(st["external_search_priority"], ["freesound", "mixkit", "pixabay"])
        self.assertGreaterEqual(st["real_foley_slots_count"], 20)
        self.assertEqual(sfx.resolve_source_priority("mixkit,freesound"), ["mixkit", "freesound"])

        # 2. 验证本地 Kenney 实录毫秒检索 + 中文动效语义路由
        kn_hits = sfx.search_kenney_local("click button", limit=4)
        self.assertGreaterEqual(len(kn_hits), 1)
        self.assertEqual(kn_hits[0]["provider"], "kenney")
        self.assertEqual(kn_hits[0]["license"], "CC0")
        routed = sfx.resolve_motion_cue_query("卡片飞入 0.3秒")
        self.assertIn("whoosh", routed["query"].lower())
        self.assertLessEqual(routed["max_dur"], 0.8)

        # 3. 验证 Freesound HTML 解析与 vibe-motion/sound 选材启发式（低保真口技降权、非商用标记、下载数/评分人数评分）
        sample_fs_html = """
        <div class="bw-search__result" data-sound-id="101" data-title="Crisp Whoosh Pro" data-duration="0.42"
             data-username="foley_master" data-num-downloads="8420" data-mp3="https://cdn.freesound.org/previews/0/101-lq.mp3">
          <a title="License: Creative Commons 0">CC0</a>
          <span aria-label="Average rating of 4.6"></span><span class="bw-rating__count">(210)</span>
          <div class="max-h-60px">Recorded with Zoom H6 studio foley swish</div>
        </div>
        <div class="bw-search__result" data-sound-id="102" data-title="Mouth Whoosh" data-duration="0.50"
             data-username="amateur" data-num-downloads="9999" data-mp3="https://cdn.freesound.org/previews/0/102-lq.mp3">
          <a title="License: Attribution NonCommercial">BY-NC</a>
          <span aria-label="Average rating of 4.9"></span><span class="bw-rating__count">(4)</span>
          <div class="max-h-60px">Made with my mouth on built-in mic</div>
        </div>
        """
        cfg = sfx.load_sfx_source_config()
        fs_rows = sfx._parse_freesound_search_html(sample_fs_html)
        self.assertEqual(len(fs_rows), 2)
        self.assertTrue(fs_rows[0]["preview"].endswith("-hq.mp3"))
        for r in fs_rows:
            sfx._score_and_annotate_candidate(r, config=cfg, target_max_dur=1.0)
        self.assertGreater(fs_rows[0]["quality_score"], fs_rows[1]["quality_score"])
        self.assertTrue(fs_rows[0]["commercial_safe"])
        self.assertFalse(fs_rows[1]["commercial_safe"])
        self.assertTrue(any(w.startswith("lofi_desc:") for w in fs_rows[1]["warnings"]))
        self.assertTrue(any(w.startswith("non_commercial:") for w in fs_rows[1]["warnings"]))

        # 4. 验证 Mixkit HTML 解析
        sample_mk_html = """
        <div class="item-grid__item">
          <h2 class="item-grid-card__title">Fast Air Whoosh</h2>
          <span class="duration">0:01</span>
          <div data-url="https://assets.mixkit.co/active_storage/sfx/1492/1492-preview.mp3"></div>
        </div>
        """
        mk_rows = sfx._parse_mixkit_search_html(sample_mk_html)
        self.assertEqual(len(mk_rows), 1)
        self.assertEqual(mk_rows[0]["key"], "mk:1492")
        self.assertEqual(mk_rows[0]["license"], "Mixkit Free")
        self.assertAlmostEqual(mk_rows[0]["duration_sec"], 1.0, delta=0.05)

        # 5. 验证声学包络质检（前导静音识别）+ 去静音标准化 + 版权清单登记 + 槽位升级
        sr = sfx.SAMPLE_RATE
        # 构造带 0.25s 前导死静音 + 0.18s 短脉冲 + 0.25s 尾端死静音的测试 WAV
        raw_sig = np.zeros((int(0.68 * sr), 2), dtype=np.float32)
        t_pulse = np.arange(int(0.18 * sr), dtype=np.float64) / sr
        pulse = (0.35 * np.exp(-16.0 * t_pulse) * np.sin(2.0 * np.pi * 620.0 * t_pulse)).astype(np.float32)
        i_start = int(0.25 * sr)
        raw_sig[i_start : i_start + len(pulse), 0] = pulse
        raw_sig[i_start : i_start + len(pulse), 1] = pulse
        raw_wav = Path(self._tmp.name) / "leading_silence_raw.wav"
        sfx._write_pcm16_wav(raw_wav, raw_sig, sr)

        raw_ins = sfx.inspect_sfx_audio(raw_wav)
        self.assertGreaterEqual(raw_ins["leading_silence_sec"], 0.20)
        self.assertEqual(len(raw_ins["energy_sparkline"]), 12)

        idx_file = Path(self._tmp.name) / "test_sfx_index.json"
        sfx.save_sfx_index(
            [
                {
                    "key": "fs:999001",
                    "provider": "freesound",
                    "title": "Test Studio Whoosh",
                    "author": "sound_designer",
                    "license": "BY",
                    "attribution_required": True,
                    "url": str(raw_wav),
                    "source_url": "https://freesound.org/s/999001/",
                }
            ],
            index_path=idx_file,
        )
        proj_sfx_dir = self.proj / "assets" / "sfx"
        mock_custom_dir = Path(self._tmp.name) / "mock_custom_audio"
        dl = sfx.fetch_sfx_keys(
            ["fs:999001"],
            proj_sfx_dir,
            normalize=True,
            trim_silence=True,
            promote_slot="custom_test_slot",
            index_path=idx_file,
            custom_dir=mock_custom_dir,
        )
        self.assertEqual(dl["succeeded"], 1)
        norm_file = Path(dl["items"][0]["file"])
        self.assertTrue(norm_file.is_file())
        # 去静音后前导静音应缩至 <= 0.03s，时长显著变短
        self.assertLessEqual(dl["items"][0]["inspect"]["leading_silence_sec"], 0.03)
        self.assertLess(dl["items"][0]["inspect"]["duration_sec"], 0.35)
        self.assertTrue(Path(dl["credits_path"]).is_file())
        self.assertTrue((mock_custom_dir / "custom_test_slot.wav").is_file())
        self.assertTrue((mock_custom_dir / "sfx_manifest.json").is_file())

        # 6. 验证项目专属 assets/sfx/ 音效在 build_sfx_events / render_mixed_audio / jianying / qa 全链路生效
        cut = self.proj / "cut.mp4"
        _make_test_video(cut, dur=6.0, w=640, h=360, with_audio=True)
        rel_sfx = norm_file.relative_to(self.proj).as_posix()
        sb = {
            "meta": {"aspect": "16:9", "aesthetic": "saas_violet", "brand": "SOUND FUSION"},
            "audio": {
                "bgm_enabled": True,
                "bgm_volume": 0.14,
                "sfx_volume": 0.22,
                "sfx_cues": [
                    {"t": 1.2, "name": "card_whoosh", "path": rel_sfx, "gain": 0.95},
                    {"t": 3.5, "sfx": norm_file.stem, "gain": 0.85},
                ],
            },
            "person": [{"t": 0.0, "mode": "full", "layout": "card"}],
            "scenes": [
                {"start": 0.0, "end": 3.0, "template": "saas_hero_metric", "theme": "light", "data": {}},
                {"start": 3.0, "end": 6.0, "template": "saas_compare_flow", "theme": "dark", "sfx": rel_sfx, "data": {}},
            ],
            "media_clips": [],
        }
        (self.proj / "storyboard.json").write_text(json.dumps(sb, ensure_ascii=False), encoding="utf-8")
        (self.proj / "subtitles.json").write_text("[]", encoding="utf-8")

        evs = audio.build_sfx_events(sb, 6.0, project_dir=self.proj)
        self.assertTrue(any(e["name"] == "card_whoosh" and Path(e["path"]).resolve() == norm_file.resolve() for e in evs))
        self.assertTrue(any(e["name"] == norm_file.stem and Path(e["path"]).resolve() == norm_file.resolve() for e in evs))

        mixed_wav = self.proj / "output" / "mixed_audio.wav"
        mixed_wav.parent.mkdir(parents=True, exist_ok=True)
        aud_rep = audio.render_mixed_audio(cut, sb, mixed_wav, duration=6.0, project_dir=self.proj)
        self.assertGreaterEqual(aud_rep["sfx_count"], 2)

        qa_rep = qa.run_qa_audit(self.proj, mode="plan", strict=False)
        by_id = {c["id"]: c for c in qa_rep["checks"]}
        self.assertIn("sfx_license", by_id)
        self.assertEqual(by_id["sfx_license"]["severity"], "pass")

        # 7. 验证 stock.available_providers(kind="sfx") 免 Key 即就绪且全局 36/36 全实录覆盖
        sfx_provs = stock.available_providers(kind="sfx")
        self.assertIn("kenney", sfx_provs)
        self.assertIn("freesound", sfx_provs)
        self.assertIn("mixkit", sfx_provs)
        self.assertGreaterEqual(st["real_foley_slots_count"], 39)
        self.assertEqual(st["synth_fallback_slots_count"], 0)
        loaded_assets = audio.ensure_default_audio_assets()
        for slot_key in (sfx.load_sfx_source_config().get("slot_queries") or {}).keys():
            self.assertEqual(loaded_assets[slot_key].parent.name, "custom", f"槽位 {slot_key} 未命中 custom 实录")

    def test_v8_sfx_autofill_resolves_queries_bespoke_and_binds_storyboard(self) -> None:
        """验证 sfx autofill 自动解析 storyboard 中的 sfx_query/search:、拉取质检并回写绑定，随后混音可调用。"""
        from koubo import sfx

        cut = self.proj / "cut.mp4"
        _make_test_video(cut, dur=6.0, w=640, h=360, with_audio=True)
        # 构造两份本地模拟外部实录 WAV 作为 mocked search_sfx 返回目标
        sr = sfx.SAMPLE_RATE
        t = np.arange(int(0.24 * sr), dtype=np.float64) / sr
        wav_a = Path(self._tmp.name) / "mock_fs_whoosh.wav"
        wav_b = Path(self._tmp.name) / "mock_mk_shutter.wav"
        sig_a = (0.4 * np.exp(-12.0 * t) * np.sin(2.0 * np.pi * 420.0 * t)).astype(np.float32)
        sig_b = (0.45 * np.exp(-20.0 * t) * np.sin(2.0 * np.pi * 960.0 * t)).astype(np.float32)
        sfx._write_pcm16_wav(wav_a, np.column_stack([sig_a, sig_a]), sr)
        sfx._write_pcm16_wav(wav_b, np.column_stack([sig_b, sig_b]), sr)

        sb = {
            "meta": {"aspect": "16:9", "aesthetic": "saas_violet", "brand": "AUTOFILL"},
            "audio": {
                "bgm_enabled": False,
                "sfx_volume": 0.22,
                "sfx_cues": [
                    {"t": 1.2, "sfx_query": "卡片飞入 0.3秒", "gain": 0.9},
                ],
            },
            "person": [{"t": 0.0, "mode": "full", "layout": "card"}],
            "scenes": [
                {"start": 0.0, "end": 3.0, "template": "saas_hero_metric", "theme": "light", "data": {}},
                {"start": 3.0, "end": 6.0, "template": "saas_compare_flow", "theme": "dark", "sfx": "search:camera shutter", "data": {}},
            ],
            "media_clips": [],
        }
        sb_file = self.proj / "storyboard.json"
        sb_file.write_text(json.dumps(sb, ensure_ascii=False), encoding="utf-8")
        (self.proj / "subtitles.json").write_text("[]", encoding="utf-8")

        def _fake_search(query: str, **kwargs):
            if "shutter" in query.lower() or "camera" in query.lower():
                cands = [
                    {
                        "key": "mk:7002",
                        "provider": "mixkit",
                        "title": "Mock DSLR Shutter",
                        "duration_sec": 0.24,
                        "author": "Mixkit",
                        "license": "Mixkit Free",
                        "attribution_required": False,
                        "commercial_safe": True,
                        "warnings": [],
                        "url": str(wav_b),
                        "source_url": "https://mixkit.co/mock/7002",
                        "stats": "Mixkit Free",
                    }
                ]
            else:
                cands = [
                    {
                        "key": "fs:7001",
                        "provider": "freesound",
                        "title": "Mock Soft Whoosh",
                        "duration_sec": 0.24,
                        "author": "foley_pro",
                        "license": "CC0",
                        "attribution_required": False,
                        "commercial_safe": True,
                        "warnings": [],
                        "url": str(wav_a),
                        "source_url": "https://freesound.org/s/7001/",
                        "stats": "↓980 ★4.7(42)",
                    }
                ]
            return {"query": query, "priority": ["freesound", "mixkit"], "candidates": cands, "errors": []}

        idx_file = Path(self._tmp.name) / "autofill_idx.json"
        with mock.patch.object(sfx, "search_sfx", side_effect=_fake_search):
            rep = sfx.autofill_project_sfx(
                self.proj,
                license_filter="cc0",
                bespoke=False,
                bind=True,
                index_path=idx_file,
            )

        self.assertEqual(rep["tasks_planned"], 2)
        self.assertEqual(rep["resolved_count"], 2)
        self.assertTrue(rep["storyboard_updated"])
        self.assertTrue(Path(rep["storyboard_backup"]).is_file())
        self.assertTrue(Path(rep["report_path"]).is_file())

        updated_sb = json.loads(sb_file.read_text(encoding="utf-8"))
        cue_path = updated_sb["audio"]["sfx_cues"][0]["path"]
        scene_sfx_path = updated_sb["scenes"][1]["sfx"]
        self.assertTrue(cue_path.startswith("assets/sfx/"))
        self.assertTrue(scene_sfx_path.startswith("assets/sfx/"))
        self.assertTrue((self.proj / cue_path).is_file())
        self.assertTrue((self.proj / scene_sfx_path).is_file())

        # 验证回写后的 storyboard 可直接被 audio 混音引擎消费并触发对应文件
        evs = audio.build_sfx_events(updated_sb, 6.0, project_dir=self.proj)
        resolved_paths = {Path(e["path"]).resolve() for e in evs}
        self.assertIn((self.proj / cue_path).resolve(), resolved_paths)
        self.assertIn((self.proj / scene_sfx_path).resolve(), resolved_paths)

    def test_v9_schema_covers_all_57_stage_renderers(self):
        """验证 57 套内置舞台原语的精确参数 Schema 与 templates/stage.html 的 RENDERERS 零遗漏同步。"""
        import re
        from koubo.matcher import STAGE_EFFECT_CATALOG
        from koubo.schema import format_template_schemas, load_stage_template_schemas

        stage_html = (ROOT_DIR / "templates" / "stage.html").read_text(encoding="utf-8")
        m = re.search(r"const\s+RENDERERS\s*=\s*\{([\s\S]*?)\};", stage_html)
        self.assertIsNotNone(m)
        renderer_ids = [k for k, _ in re.findall(r"([a-z0-9_]+)\s*:\s*([A-Za-z0-9_]+)", m.group(1))]
        grammar_js_path = ROOT_DIR / "templates" / "motion_grammar.js"
        if grammar_js_path.is_file():
            mg = re.search(r"const\s+RENDERERS\s*=\s*\{([\s\S]*?)\};", grammar_js_path.read_text(encoding="utf-8"))
            if mg:
                renderer_ids.extend(k for k, _ in re.findall(r"([a-z0-9_]+)\s*:\s*([A-Za-z0-9_]+)", mg.group(1)))
        catalog_ids = [item["id"] for item in STAGE_EFFECT_CATALOG]

        schemas = load_stage_template_schemas()
        self.assertEqual(len(schemas), 64)
        self.assertEqual(set(schemas.keys()), set(renderer_ids))
        self.assertEqual(set(schemas.keys()), set(catalog_ids))

        for tid, sc in schemas.items():
            self.assertTrue(sc["fields"], f"{tid} 应至少提取出 1 个 data 字段")

        # 验证关键原语的精确字段名与嵌套结构
        self.assertIn("brand_title", schemas["saas_hero_metric"]["fields"])
        self.assertIn("metric", schemas["saas_hero_metric"]["fields"])
        self.assertIn("left", schemas["saas_compare_flow"]["nested"])
        self.assertIn("rows", schemas["saas_receipt_verdict"]["nested"])

        # 验证按需查询 5 套原语输出极致紧凑
        txt = format_template_schemas(
            ["saas_hero_metric", "saas_compare_flow", "saas_receipt_verdict", "floating_wing_badges", "kinetic_typo_stomp"]
        )
        self.assertLess(len(txt), 2500)
        self.assertIn("brand_title", txt)
        self.assertIn("rows=[{no, label, sub, value}]", txt)

        # 验证 CLI `catalog --schema`
        proc = subprocess.run(
            [sys.executable, str(ROOT_DIR / "make_video.py"), "catalog", "--schema", "saas_hero_metric,saas_compare_flow"],
            cwd=str(ROOT_DIR),
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )
        self.assertIn("[saas_hero_metric]", proc.stdout)
        self.assertIn("[saas_compare_flow]", proc.stdout)
        self.assertNotIn("全局共享池库存", proc.stdout)

    def test_v9_scaffold_polish_gate_assets_sheet_brief_and_preflight(self):
        """验证低耗高质闭环：brief、scaffold 合规底稿、_needs_polish 防偷懒阻断、assets_sheet.jpg 与一键 preflight。"""
        from PIL import Image
        from koubo.qa import generate_assets_sheet, generate_contact_sheet, run_qa_audit
        from koubo.scaffold import generate_storyboard_scaffold

        cut = self.proj / "cut.mp4"
        _make_test_video(cut, dur=32.0, w=640, h=360, with_audio=True)
        own_dir = self.proj / "assets" / "own"
        own_dir.mkdir(parents=True, exist_ok=True)
        own_vid = own_dir / "实机演示_01.mp4"
        _make_test_video(own_vid, dur=8.0, w=640, h=360, with_audio=False)
        own_img = own_dir / "核心界面截图.jpg"
        Image.new("RGB", (1280, 720), (40, 60, 120)).save(own_img, quality=90)

        subs = [
            {"start": 0.0, "end": 4.5, "text": "很多人还在手动操作重复网页任务"},
            {"start": 4.5, "end": 9.5, "text": "传统对话AI顶多帮你写文案给思路"},
            {"start": 9.5, "end": 15.0, "text": "现在直接上实机演示全自动接管浏览器"},
            {"start": 15.0, "end": 21.0, "text": "24小时自动筛选沟通效率提升10倍"},
            {"start": 21.0, "end": 26.5, "text": "三步自动化链路无缝闭环全程零人工"},
            {"start": 26.5, "end": 32.0, "text": "关注领取这套实战配置清单马上上手"},
        ]
        (self.proj / "subtitles.json").write_text(json.dumps(subs, ensure_ascii=False, indent=2), encoding="utf-8")

        # 1. brief 单屏速览 & 自动生成 assets_sheet.jpg
        brief_proc = subprocess.run(
            [sys.executable, str(ROOT_DIR / "make_video.py"), "brief", str(self.proj)],
            cwd=str(ROOT_DIR),
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )
        self.assertIn("带时间码精简字幕", brief_proc.stdout)
        self.assertIn("实机演示_01.mp4", brief_proc.stdout)
        assets_jpg = self.proj / "output" / "assets_sheet.jpg"
        self.assertTrue(assets_jpg.is_file())
        with Image.open(assets_jpg) as im:
            self.assertLessEqual(im.width, 1280)

        # 2. scaffold 生成带 _needs_polish 门禁的合规底稿
        sc_res = generate_storyboard_scaffold(
            self.proj,
            aesthetic="saas_violet",
            aspect="16:9",
            pacing="curated",
            brand="MUSE",
        )
        self.assertTrue(Path(sc_res["storyboard_path"]).is_file())
        self.assertGreaterEqual(sc_res["media_clips_count"], 1)
        self.assertLessEqual(len(sc_res["distinct_templates"]), 6)

        # 未精修前 QA 必须被 scaffold_polish 硬阻断
        qa_before = run_qa_audit(self.proj, mode="plan", strict=False)
        self.assertEqual(qa_before["status"], "fail")
        fail_ids = {c["id"] for c in qa_before["checks"] if c["severity"] == "fail"}
        self.assertIn("scaffold_polish", fail_ids)

        # 3. 模拟导演审片打分 + 精修文案 + 移除 _needs_polish 标记
        sb_file = self.proj / "storyboard.json"
        sb = json.loads(sb_file.read_text(encoding="utf-8"))
        sb["meta"].pop("_needs_polish", None)
        sb["meta"].pop("_polish_checklist", None)
        for rel in list((sb["meta"].get("visual_reviews") or {}).keys()):
            sb["meta"]["visual_reviews"][rel] = {"score": 5, "note": "已目视 assets_sheet 审片：清晰无水印与台词贴合"}
        sb_file.write_text(json.dumps(sb, ensure_ascii=False, indent=2), encoding="utf-8")

        qa_after = run_qa_audit(self.proj, mode="plan", strict=False)
        self.assertEqual(qa_after["fail_count"], 0, f"精修后不应存在 QA 阻断项: {[c for c in qa_after['checks'] if c['severity'] == 'fail']}")
        self.assertEqual(qa_after["status"], "pass")

        # 4. 紧凑审片接触表 & 一键 preflight + verify 紧凑终端打印
        cs = generate_contact_sheet(self.proj, from_final=False, compact=True)
        with Image.open(cs["contact_sheet_jpg"]) as im_cs:
            self.assertLessEqual(im_cs.width, 1520)

        pre_proc = subprocess.run(
            [sys.executable, str(ROOT_DIR / "make_video.py"), "preflight", str(self.proj), "--strict", "--no-sheet"],
            cwd=str(ROOT_DIR),
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )
        self.assertIn("[preflight 1/3 · ledger]", pre_proc.stdout)
        self.assertIn("[preflight 2/3 · verify(plan)]", pre_proc.stdout)
        self.assertIn("PASS", pre_proc.stdout)
        # 默认紧凑模式不刷满屏通过项
        self.assertNotIn("[anti_template/custom_stage]", pre_proc.stdout)

        # --verbose 模式展开通过项
        ver_verbose = subprocess.run(
            [sys.executable, str(ROOT_DIR / "make_video.py"), "verify", str(self.proj), "--mode", "plan", "--verbose"],
            cwd=str(ROOT_DIR),
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )
        self.assertIn("[anti_template/custom_stage]", ver_verbose.stdout)
        self.assertGreater(len(ver_verbose.stdout), len(pre_proc.stdout))

        # 再次直接调用 generate_assets_sheet 确认中文路径素材兼容
        as_res = generate_assets_sheet(self.proj)
        self.assertEqual(as_res["count"], 2)

    def test_tts_module_helpers_and_studio_clean_voice_mastering(self) -> None:
        """验证豆包 Seed Audio 配音工具函数、分镜字符级时间轴重映射与纯净干声自动免降噪路径。"""
        # 1. 音色别名与纯人声提示词约束
        ref_url, label = tts.resolve_voice_reference("yunzhou")
        self.assertEqual(ref_url, "speaker://zh_male_m191_uranus_bigtts")
        self.assertIn("云舟", label)

        custom_ref, _ = tts.resolve_voice_reference("S_demo_clone_01")
        self.assertEqual(custom_ref, "speaker://S_demo_clone_01")

        prompt = tts.build_clean_voice_prompt("第一句测试\n第二句收尾", style="blogger_sharp")
        self.assertIn("禁止任何背景音乐", prompt)
        self.assertIn("第一句测试，第二句收尾。", prompt)

        # 2. SRT 时间轴平移与字符级分镜重映射（含合并拆句场景）
        shifted = tts.shift_srt_text("1\n00:00:00,500 --> 00:00:02,000\n测试字幕\n", -0.3)
        self.assertIn("00:00:00,200 --> 00:00:01,700", shifted)

        old_subs = [
            {"start": 0.0, "end": 2.0, "text": "为什么刷手机停不下来"},
            {"start": 2.0, "end": 4.0, "text": "干货宁可纯干声"},
            {"start": 4.0, "end": 6.0, "text": "截屏存好三步自查"},
        ]
        new_subs = [
            {"start": 0.0, "end": 2.6, "text": "为什么刷手机停不下来"},
            {"start": 2.8, "end": 5.4, "text": "干货宁可纯干声，截屏存好三步自查"},
        ]
        sb = {
            "chapters": [{"name": "开头", "start": 0.0}, {"name": "纯干声", "start": 2.0}],
            "media_clips": [{"id": "c1", "start": 0.0, "end": 2.0}, {"id": "c2", "start": 2.0, "end": 4.0}],
            "scenes": [
                {"start": 0.0, "end": 2.0, "data": {"setup_at": [0.5], "punch_at": 1.5}},
                {"start": 4.0, "end": 6.0, "data": {}},
            ],
            "audio": {
                "bgm_segments": [{"start": 0.0, "end": 2.0}, {"start": 4.0, "end": 6.0}],
                "sfx_cues": [{"t": 2.0, "name": "pop_card"}],
            },
        }
        remapped = tts.remap_storyboard_timings(sb, old_subs, new_subs, old_duration=6.0, new_duration=5.6)
        self.assertEqual(remapped["scenes"][0]["start"], 0.0)
        self.assertEqual(remapped["scenes"][-1]["end"], 5.6)
        self.assertGreater(remapped["audio"]["bgm_segments"][0]["end"], 2.3)
        self.assertLess(remapped["audio"]["bgm_segments"][0]["end"], 3.4)
        self.assertGreater(remapped["audio"]["sfx_cues"][0]["t"], 2.3)

        # 3. 录音棚/大模型纯净干声（底噪 < -62dB）必须触发 auto_studio_clean，不误跑谱减降噪
        sr = audio.SAMPLE_RATE
        dur = 5.0
        n = int(dur * sr)
        t = np.arange(n, dtype=np.float64) / sr
        speech_mask = np.zeros(n, dtype=np.float64)
        for st, ed in ((0.4, 1.8), (2.4, 4.2)):
            speech_mask[int(st * sr) : int(ed * sr)] = 1.0
        clean_voice = speech_mask * (
            0.14 * np.sin(2.0 * np.pi * 200.0 * t)
            + 0.08 * np.sin(2.0 * np.pi * 520.0 * t)
            + 0.04 * np.sin(2.0 * np.pi * 1600.0 * t)
        )
        wav_clean = self.proj / "studio_clean_voice.wav"
        audio._write_stereo_wav(wav_clean, np.column_stack([clean_voice, clean_voice]).astype(np.float32), sr)
        mastered, vm = audio.extract_mastered_voice(wav_clean, duration=dur, return_metrics=True)
        self.assertEqual(vm["denoise_mode"], "auto_studio_clean")
        self.assertGreater(vm["mastered"]["snr_db"], 45.0)
        self.assertGreater(vm["mastered"]["speech_rms_db"], -17.0)
        self.assertLess(vm["mastered"]["speech_rms_db"], -14.0)
        self.assertLessEqual(float(np.max(np.abs(mastered))), 0.92)

        # 4. CLI `make_video.py tts voices --json` 冒烟校验
        proc = subprocess.run(
            [sys.executable, str(ROOT_DIR / "make_video.py"), "tts", "voices", "--json"],
            cwd=str(ROOT_DIR),
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )
        payload = json.loads(proc.stdout)
        self.assertIn("yunzhou", payload["voices"])

    def test_webgl_3d_primitives_and_person_segmenter(self) -> None:
        """验证 6 套 WebGL 3D/Shader 原语 Schema、Seed 生成、人像前景分割与真 3D 渲染出图非黑屏。"""
        from koubo import graphics, matcher, schema, segment

        # 1. 目录数量升至 64 套（含 7 套可组合语法原语），6 套 webgl_3d 原语 Schema 完整可解析
        self.assertEqual(len(matcher.STAGE_EFFECT_CATALOG), 64)
        webgl_ids = [
            "ar_spatial_orbit_3d",
            "vision_curved_terminal_3d",
            "shader_tyndall_reveal",
            "bento_glass_stack_3d",
            "prism_metric_monolith_3d",
            "spatial_carousel_deck_3d",
        ]
        all_schemas = schema.load_stage_template_schemas()
        for tid in webgl_ids:
            self.assertIn(tid, all_schemas)
            self.assertTrue(len(all_schemas[tid]["fields"]) >= 3, msg=f"{tid} fields too short")
            seed = schema.build_template_seed_data(
                tid,
                said="用 vibe-motion/colorize 把 10 张秋日照片上色，效率提升 12 倍",
                start=0.0,
                end=4.5,
                shot_idx=1,
            )
            self.assertIsInstance(seed, dict)
            self.assertTrue(len(seed) >= 3)

        # 2. PersonSegmenter 真实 ONNX 推理与离线回退掩码形态校验
        dummy_bgr = np.zeros((360, 640, 3), dtype=np.uint8)
        cv2.circle(dummy_bgr, (320, 120), 46, (180, 160, 145), -1)
        cv2.ellipse(dummy_bgr, (320, 265), (90, 110), 0, 0, 360, (120, 130, 140), -1)

        seg_real = segment.PersonSegmenter()
        alpha_real = seg_real.segment_person_alpha(dummy_bgr, face={"cx": 0.5, "cy": 0.35, "size": 0.4})
        self.assertEqual(alpha_real.shape, (360, 640, 1))
        self.assertEqual(alpha_real.dtype, np.float32)
        self.assertGreaterEqual(float(alpha_real.min()), 0.0)
        self.assertLessEqual(float(alpha_real.max()), 1.0)

        seg_fb = segment.PersonSegmenter(model_path=self.proj / "nonexistent.onnx")
        alpha_fb = seg_fb.segment_person_alpha(dummy_bgr, face={"cx": 0.5, "cy": 0.35, "size": 0.4})
        self.assertEqual(alpha_fb.shape, (360, 640, 1))
        self.assertGreater(float(alpha_fb[120, 320, 0]), 0.6)
        self.assertLess(float(alpha_fb[10, 10, 0]), 0.1)

        # 3. Chrome Headless WebGL 2.0 真 3D 渲染校验 + ar_sandwich 双通道透明度校验
        sb = {
            "meta": {"width": 640, "height": 360, "fps": 30, "aesthetic": "cyber_prism"},
            "chapters": [{"name": "3D 测试", "start": 0.0}],
            "person": [{"t": 0.0, "mode": "full", "zoom": 1.0}],
            "scenes": [
                {
                    "start": 0.0,
                    "end": 2.0,
                    "theme": "dark",
                    "layer": "ar_sandwich",
                    "template": "ar_spatial_orbit_3d",
                    "data": {"badge_text": "vibe-motion/colorize", "badge_at": 0.8},
                },
                {
                    "start": 2.0,
                    "end": 4.0,
                    "theme": "dark",
                    "template": "vision_curved_terminal_3d",
                    "data": {"window_title": "~/test", "skill_tag": "vibe-motion/colorize"},
                },
            ],
        }
        over_iv, ar_iv = graphics.collect_overlay_scene_intervals(sb)
        self.assertEqual(over_iv, [])
        self.assertEqual(ar_iv, [(0.0, 2.0)])

        back_map = graphics.render_ar_depth_pass_frames(sb, [0.9, 1.4], ar_iv, depth_pass="back", base_dir=self.proj)
        self.assertEqual(len(back_map), 2)
        for fr in back_map.values():
            self.assertEqual(fr.shape, (360, 640, 4))
            # 透明通道应包含卡片像素与透明背景区域
            self.assertGreater(int(np.sum(fr[:, :, 3] > 20)), 100)
            self.assertGreater(int(np.sum(fr[:, :, 3] == 0)), 1000)

        frames = list(graphics.render_graphics_frames(sb, [1.2, 2.8, 3.6], use_cache=False, base_dir=self.proj, ar_front_intervals=ar_iv))
        self.assertEqual(len(frames), 3)
        self.assertEqual(frames[0].shape, (360, 640, 4))
        self.assertEqual(frames[1].shape, (360, 640, 3))
        self.assertGreater(float(np.std(frames[1])), 8.0)
        self.assertGreater(float(np.mean(np.abs(frames[2].astype(np.float32) - frames[1].astype(np.float32)))), 1.5)


if __name__ == "__main__":
    unittest.main(verbosity=2)
