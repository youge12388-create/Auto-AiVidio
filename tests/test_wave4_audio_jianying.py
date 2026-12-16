"""Wave 4 回归测试：真实画面峰配音 / 等功率 BGM 交叉淡化 / RR 峰值校准 / 音频门禁 / 剪映高保真交付。"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

ROOT_DIR = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from koubo import audio, audio_qa, compose, jianying, qa, sound_pass  # noqa: E402
from koubo.config import resolve_ffmpeg_binaries  # noqa: E402


def _write_stereo(path: Path, sig: np.ndarray, sr: int | None = None) -> None:
    sr = sr or audio.SAMPLE_RATE
    path.parent.mkdir(parents=True, exist_ok=True)
    audio._write_stereo_wav(path, np.asarray(sig, dtype=np.float32), sr)


def _sine_wav(path: Path, dur: float, freq: float, amp: float = 0.35) -> None:
    sr = audio.SAMPLE_RATE
    t = np.arange(int(round(dur * sr)), dtype=np.float64) / sr
    sig = amp * np.sin(2.0 * np.pi * freq * t)
    _write_stereo(path, np.column_stack([sig, sig]).astype(np.float32), sr)


def _make_color_video(path: Path, dur: float, w: int = 640, h: int = 360, fps: int = 15) -> None:
    ffmpeg_bin, _ = resolve_ffmpeg_binaries()
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            ffmpeg_bin,
            "-y",
            "-v",
            "error",
            "-f",
            "lavfi",
            "-i",
            f"color=c=0x1e2230:s={w}x{h}:d={dur:.3f}:r={fps}",
            "-an",
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            str(path),
        ],
        check=True,
    )


def _rms(arr: np.ndarray) -> float:
    return float(np.sqrt(np.mean(np.asarray(arr, dtype=np.float64) ** 2)))


class Wave4AudioJianyingTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="koubo_wave4_")
        self.proj = Path(self._tmp.name) / "proj"
        self.proj.mkdir(parents=True, exist_ok=True)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    # ── 1. sound brief 接入真实画面运动峰 + scenes.js 锚点 ────────────────
    def test_build_sound_brief_extracts_motion_peaks_and_script_cue_anchors(self) -> None:
        sb = {
            "meta": {"duration": 6.0},
            "scenes": [
                {
                    "id": "s01", "renderer": "s01", "start": 0.0, "end": 3.0,
                    "speech_cues": [
                        {"id": "c1", "at_word": "核心", "t": 1.2, "duration": 0.4, "action": "大字砸落"},
                        {"id": "c2", "at_word": "落定", "t": 2.4, "duration": 0.35, "action": "卡片停稳"},
                    ],
                },
                {
                    "id": "s02", "renderer": "s02", "start": 3.0, "end": 6.0,
                    "speech_cues": [
                        {"id": "c3", "at_word": "开场", "t": 3.1, "duration": 0.3},
                        {"id": "c4", "at_word": "结论", "t": 3.6, "duration": 0.3},
                        {"id": "c5", "at_word": "观点", "t": 4.2, "duration": 0.5},
                    ],
                },
            ],
            "audio": {"bgm_enabled": False, "sfx_enabled": False},
        }
        (self.proj / "storyboard.json").write_text(json.dumps(sb, ensure_ascii=False), encoding="utf-8")
        out_dir = self.proj / "output"
        out_dir.mkdir(parents=True, exist_ok=True)
        audit = {
            "gates": {
                "gate3": {
                    "motion_curve": [
                        {"scene_id": "s01", "t": 0.5, "diff_score": 0.05},
                        {"scene_id": "s01", "t": 0.75, "diff_score": 0.38},
                        {"scene_id": "s01", "t": 1.0, "diff_score": 0.01},
                    ],
                    "scene_verdicts": [
                        {"scene_id": "s02", "peak_t": 3.75, "diff_score": 0.44, "settle_t": 4.35, "max_diff": 0.44},
                    ],
                }
            }
        }
        (out_dir / "acceptance_audit.json").write_text(json.dumps(audit, ensure_ascii=False), encoding="utf-8")
        (self.proj / "scenes.js").write_text(
            """
            window.KouboCanvas.defineScene("s01", function (ctx) {
              const a = ctx.cueRaw("核心", { dur: 0.45, finishAt: true });
              const b = ctx.cue("落定", 0.35, null, undefined, {});
              return ctx.el("div", {}, String(a + b));
            });
            window.KouboCanvas.defineScene("s02", function (ctx) {
              const s = ctx.cueSpan("开场", "结论", {});
              const c = KC.cueRaw(ctx.scene, ctx.localT, "观点", { dur: 0.5, finishAt: true });
              return ctx.el("div", {}, String(s + c));
            });
            """,
            encoding="utf-8",
        )

        brief = sound_pass.build_sound_brief(self.proj, write=True)
        peaks = {p["scene_id"]: p for p in brief["visual_motion_peaks"]}
        self.assertEqual(set(peaks), {"s01", "s02"})
        self.assertAlmostEqual(peaks["s01"]["peak_t"], 0.75, delta=0.001)
        self.assertAlmostEqual(peaks["s01"]["diff_score"], 0.38, delta=0.001)
        self.assertAlmostEqual(peaks["s01"]["settle_t"], 1.0, delta=0.001)
        self.assertAlmostEqual(peaks["s02"]["peak_t"], 3.75, delta=0.001)
        self.assertAlmostEqual(peaks["s02"]["settle_t"], 4.35, delta=0.001)

        anchors = {(a["scene_id"], a["word"]): a for a in brief["script_cue_anchors"]}
        self.assertEqual(len(anchors), 4)
        self.assertAlmostEqual(anchors[("s01", "核心")]["at_sec"], 1.2, delta=0.001)
        self.assertTrue(anchors[("s01", "核心")]["finishAt"])
        self.assertAlmostEqual(anchors[("s01", "核心")]["dur"], 0.45, delta=0.001)
        self.assertAlmostEqual(anchors[("s01", "落定")]["at_sec"], 2.4, delta=0.001)
        self.assertFalse(anchors[("s01", "落定")]["finishAt"])
        self.assertAlmostEqual(anchors[("s01", "落定")]["dur"], 0.35, delta=0.001)
        self.assertAlmostEqual(anchors[("s02", "开场")]["at_sec"], 3.1, delta=0.001)
        self.assertAlmostEqual(anchors[("s02", "开场")]["dur"], 0.5, delta=0.001)
        self.assertAlmostEqual(anchors[("s02", "观点")]["at_sec"], 4.2, delta=0.001)
        self.assertTrue(anchors[("s02", "观点")]["finishAt"])
        self.assertAlmostEqual(anchors[("s02", "观点")]["dur"], 0.5, delta=0.001)

        saved = json.loads((out_dir / "sound_pass_brief.json").read_text(encoding="utf-8"))
        self.assertIn("visual_motion_peaks", saved)
        self.assertIn("script_cue_anchors", saved)
        md = (out_dir / "sound_pass_brief.md").read_text(encoding="utf-8")
        self.assertIn("真实画面运动峰", md)
        self.assertIn("核心", md)
        self.assertEqual(saved["stats"]["visual_motion_peaks_count"], 2)
        self.assertEqual(saved["stats"]["script_cue_anchors_count"], 4)

    # ── 2. 多段 BGM 等功率交叉淡化 + 消除开场双倍淡入 ────────────────────
    def test_bgm_equal_power_crossfade_and_single_opening_fade(self) -> None:
        bgm_a = self.proj / "bgmA.wav"
        bgm_b = self.proj / "bgmB.wav"
        _sine_wav(bgm_a, 2.0, 440.0, 0.35)
        _sine_wav(bgm_b, 2.0, 660.0, 0.35)
        silent = self.proj / "silent.wav"
        sr = audio.SAMPLE_RATE
        _write_stereo(silent, np.zeros((int(6.0 * sr), 2), dtype=np.float32), sr)
        sb = {
            "meta": {"duration": 6.0},
            "audio": {
                "bgm_enabled": True,
                "bgm_segments": [
                    {"start": 0.0, "end": 3.0, "path": str(bgm_a), "style": "clean_minimal", "volume": 0.2},
                    {"start": 3.0, "end": 6.0, "path": str(bgm_b), "style": "warm_story", "volume": 0.2},
                ],
                "bgm_crossfade_sec": 0.8,
                "bgm_fade_in_sec": 0.2,
                "bgm_volume": 0.2,
                "sfx_enabled": False,
                "skip_ebur128": True,
            },
            "scenes": [],
        }
        out_mix = self.proj / "output" / "mixed_crossfade.wav"
        audio.render_mixed_audio(silent, sb, out_mix, duration=6.0, export_stems=True, project_dir=self.proj)
        bgm_stem = self.proj / "output" / "stems" / "bgm.wav"
        arr = audio._read_audio_stereo_f32(bgm_stem, sr)
        mono = arr.mean(axis=1)

        rms_a = _rms(mono[int(1.0 * sr) : int(2.4 * sr)])
        rms_b = _rms(mono[int(3.6 * sr) : int(4.5 * sr)])
        rms_mid = _rms(mono[int(2.98 * sr) : int(3.02 * sr)])
        self.assertGreater(rms_a, 0.01)
        self.assertGreater(rms_b, 0.01)
        self.assertGreaterEqual(rms_mid, 0.75 * min(rms_a, rms_b), f"边界中点能量塌陷: mid={rms_mid}, a={rms_a}, b={rms_b}")

        # 开场 0.08–0.12s 仅为单次 0→1 线性淡入（约 0.25~0.75 倍稳态，而非双重叠乘过闷）
        rms_open = _rms(mono[int(0.08 * sr) : int(0.12 * sr)])
        self.assertGreater(rms_open / max(rms_a, 1e-9), 0.35)
        self.assertLess(rms_open / max(rms_a, 1e-9), 0.75)

    # ── 3. Round-Robin rate != 1.0 峰值重算与混音实际落点 <=5ms ───────────
    def test_round_robin_rate_recalibrates_peak_and_actual_waveform_peak(self) -> None:
        sr = audio.SAMPLE_RATE
        imp = np.zeros((int(0.6 * sr), 2), dtype=np.float32)
        peak_sample = int(0.350 * sr)
        t_burst = np.arange(96, dtype=np.float64) / sr
        burst = (0.85 * np.hanning(96) * np.sin(2.0 * np.pi * 1800.0 * t_burst)).astype(np.float32)
        imp[peak_sample - 48 : peak_sample + 48, 0] = burst
        imp[peak_sample - 48 : peak_sample + 48, 1] = burst
        hit = self.proj / "assets" / "sfx" / "rr_hit.wav"
        _write_stereo(hit, imp, sr)
        base_peak = audio.get_sfx_peak_time(hit)
        self.assertAlmostEqual(base_peak, 0.350, delta=0.002)

        sb = {
            "meta": {"duration": 6.0},
            "scenes": [],
            "audio": {
                "bgm_enabled": False,
                "sfx_enabled": True,
                "skip_ebur128": True,
                "sfx_policy": "curated",
                "sfx_cues": [
                    {"t": 1.0, "path": "assets/sfx/rr_hit.wav", "name": "wood_tap", "align": "peak", "lead_ms": -20, "gain": 0.8},
                    {"t": 2.8, "path": "assets/sfx/rr_hit.wav", "name": "wood_tap", "align": "peak", "lead_ms": -20, "gain": 0.8},
                    {"t": 4.6, "path": "assets/sfx/rr_hit.wav", "name": "wood_tap", "align": "peak", "lead_ms": -20, "gain": 0.8},
                ],
            },
        }
        events = audio.build_sfx_events(sb, duration=6.0, project_dir=self.proj)
        self.assertEqual(len(events), 3)
        self.assertTrue(all(ev["name"] == "wood_tap" for ev in events))
        self.assertAlmostEqual(events[0]["rate"], 1.0, delta=0.001)
        self.assertAlmostEqual(events[1]["rate"], 1.045, delta=0.001)
        self.assertAlmostEqual(events[2]["rate"], 0.96, delta=0.001)
        for ev in events[1:]:
            expected_peak = round(base_peak / ev["rate"], 4)
            self.assertAlmostEqual(ev["peak_time_sec"], expected_peak, delta=0.001)
            expected_time = ev["anchor_time"] - 0.020 - ev["peak_time_sec"]
            self.assertAlmostEqual(ev["time"], expected_time, delta=0.002)
            self.assertAlmostEqual(ev["effective_peak_offset_ms"], -20.0, delta=0.5)

        out_mix = self.proj / "output" / "rr_mix.wav"
        audio.render_mixed_audio(hit, sb, out_mix, duration=6.0, export_stems=False, project_dir=self.proj)
        mix = audio._read_audio_stereo_f32(out_mix, sr)
        mono = np.abs(mix.mean(axis=1))
        for ev in events:
            expected_t = ev["anchor_time"] - 0.020
            lo = max(0, int((expected_t - 0.08) * sr))
            hi = min(len(mono), int((expected_t + 0.08) * sr))
            measured_t = (lo + int(np.argmax(mono[lo:hi]))) / float(sr)
            self.assertLessEqual(abs(measured_t - expected_t) * 1000.0, 5.0, f"rate={ev['rate']} 峰值漂移: {measured_t} vs {expected_t}")

    # ── 4. 短脆 Foley 默认峰值对齐过 Gate #4；ultra 回切不插 Whoosh 过 Gate #8
    def test_short_crisp_foley_default_peak_and_explicit_start_preserved(self) -> None:
        sr = audio.SAMPLE_RATE
        n = int(0.25 * sr)
        arr = np.zeros((n, 2), dtype=np.float32)
        pk = int(0.025 * sr)
        burst = np.hanning(32).astype(np.float32) * 0.8
        arr[pk - 16 : pk + 16, 0] = burst
        arr[pk - 16 : pk + 16, 1] = burst
        tap = self.proj / "assets" / "sfx" / "short_tap.wav"
        _write_stereo(tap, arr, sr)
        sb = {
            "meta": {"duration": 4.0},
            "scenes": [],
            "audio": {
                "bgm_enabled": False,
                "sfx_enabled": True,
                "sfx_cues": [
                    {"t": 2.0, "path": "assets/sfx/short_tap.wav", "name": "short_tap", "gain": 0.6},
                ],
            },
        }
        events = audio.build_sfx_events(sb, duration=4.0, project_dir=self.proj)
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["align"], "peak")
        self.assertAlmostEqual(events[0]["peak_time_sec"], 0.025, delta=0.002)
        self.assertLessEqual(events[0]["effective_peak_offset_ms"], 10.0)

        checks = {c["id"]: c for c in audio_qa.run_audio_checks(self.proj, sb, duration=4.0)}
        self.assertEqual(checks["sfx_peak_alignment"]["severity"], "pass", checks["sfx_peak_alignment"]["detail"])

        sb_start = json.loads(json.dumps(sb))
        sb_start["audio"]["sfx_cues"][0]["align"] = "start"
        ev_start = audio.build_sfx_events(sb_start, duration=4.0, project_dir=self.proj)
        self.assertEqual(ev_start[0]["align"], "start")

    def test_ultra_return_to_presenter_never_auto_inserts_whoosh(self) -> None:
        sb = {
            "meta": {"duration": 8.0},
            "scenes": [],
            "audio": {
                "bgm_enabled": False,
                "sfx_enabled": True,
                "sfx_policy": "ultra",
                "sfx_cues": [],
            },
            "person": [
                {"t": 0.0, "mode": "full"},
                {"t": 2.0, "mode": "hidden"},
                {"t": 4.0, "mode": "full"},
                {"t": 5.5, "mode": "hidden"},
                {"t": 6.5, "mode": "full"},
            ],
        }
        events = audio.build_sfx_events(sb, duration=8.0)
        for rt in (4.0, 6.5):
            near = [e for e in events if abs(e["anchor_time"] - rt) <= 0.12]
            self.assertEqual(near, [], f"切回主讲不应自动插音: {near}")
        checks = {c["id"]: c for c in audio_qa.run_audio_checks(self.proj, sb, duration=8.0)}
        self.assertEqual(checks["sfx_return_to_presenter_restraint"]["severity"], "pass", checks["sfx_return_to_presenter_restraint"]["detail"])

    # ── 5. pause_windows 统一传递 + compose AAC True-Peak 默认开启 ────────
    def test_resolve_pause_windows_priority_and_call_sites_and_aac_limit(self) -> None:
        subs = [
            {"start": 0.0, "end": 2.0, "text": "第一句"},
            {"start": 2.6, "end": 5.0, "text": "第二句"},
            {"start": 6.0, "end": 8.0, "text": "第三句"},
        ]
        (self.proj / "subtitles.json").write_text(json.dumps(subs, ensure_ascii=False), encoding="utf-8")
        self.assertEqual(audio.resolve_pause_windows(self.proj), [(2.0, 2.6), (5.0, 6.0)])

        out_dir = self.proj / "output"
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "speech_skeleton.json").write_text(
            json.dumps({"pauses": [{"start": 1.0, "end": 1.4, "dur": 0.4}]}, ensure_ascii=False),
            encoding="utf-8",
        )
        # speech_skeleton 优先于字幕空隙
        self.assertEqual(audio.resolve_pause_windows(self.proj), [(1.0, 1.4)])
        (out_dir / "speech_skeleton.json").unlink()

        sb = {
            "meta": {"duration": 8.0, "no_presenter": True},
            "person": [{"t": 0.0, "mode": "hidden"}],
            "scenes": [],
            "audio": {
                "bgm_enabled": True,
                "bgm_segments": [
                    {"start": 0.0, "end": 3.0, "style": "clean_minimal", "volume": 0.12},
                    {"start": 3.0, "end": 8.0, "style": "warm_story", "volume": 0.12},
                ],
                "sfx_enabled": False,
            },
        }
        (self.proj / "storyboard.json").write_text(json.dumps(sb, ensure_ascii=False), encoding="utf-8")
        expected_pw = [(2.0, 2.6), (5.0, 6.0)]

        captured_audio_qa: dict[str, object] = {}
        real_bgm_audio_qa = audio_qa.resolve_bgm_plan

        def _spy_audio_qa(sb_arg, dur_arg, **kwargs):
            captured_audio_qa["pw"] = kwargs.get("pause_windows")
            return real_bgm_audio_qa(sb_arg, dur_arg, **kwargs)

        with mock.patch.object(audio_qa, "resolve_bgm_plan", side_effect=_spy_audio_qa):
            audio_qa.run_audio_checks(self.proj, sb, duration=8.0)
        self.assertEqual(captured_audio_qa.get("pw"), expected_pw)

        captured_qa: dict[str, object] = {}
        real_bgm_qa = qa.resolve_bgm_plan

        def _spy_qa(sb_arg, dur_arg, *args, **kwargs):
            captured_qa["pw"] = kwargs.get("pause_windows")
            return real_bgm_qa(sb_arg, dur_arg, *args, **kwargs)

        with mock.patch.object(qa, "resolve_bgm_plan", side_effect=_spy_qa):
            qa.run_qa_audit(self.proj, mode="plan", strict=False)
        self.assertEqual(captured_qa.get("pw"), expected_pw)

        # 纯配音项目无 cut 也能导出，并验证 jianying 接收同一份 pause_windows
        _sine_wav(self.proj / "voice_master.wav", 8.0, 220.0, 0.12)
        captured_jy: dict[str, object] = {}
        real_bgm_jy = jianying.resolve_bgm_plan

        def _spy_jy(sb_arg, dur_arg, *args, **kwargs):
            captured_jy["pw"] = kwargs.get("pause_windows")
            return real_bgm_jy(sb_arg, dur_arg, *args, **kwargs)

        with mock.patch.object(jianying, "resolve_bgm_plan", side_effect=_spy_jy):
            jianying.export_jianying_draft(self.proj, draft_name="wave4_pw_consistency", copy_to_jianying=False)
        self.assertEqual(captured_jy.get("pw"), expected_pw)

        self.assertEqual(compose._resolve_aac_peak_limit({}), 0.89)
        self.assertEqual(compose._resolve_aac_peak_limit({"aac_peak_limit": None}), 0.89)
        self.assertIsNone(compose._resolve_aac_peak_limit({"aac_peak_limit": False}))
        self.assertIsNone(compose._resolve_aac_peak_limit({"aac_peak_limit": 0}))
        self.assertEqual(compose._resolve_aac_peak_limit({"aac_peak_limit": 0.92}), 0.92)
        self.assertEqual(compose._resolve_aac_peak_limit({"aac_peak_limit": True}), 0.89)
        with self.assertRaises(ValueError):
            compose._resolve_aac_peak_limit({"aac_peak_limit": 0.01})
        with self.assertRaises(ValueError):
            compose._resolve_aac_peak_limit({"aac_peak_limit": 1.2})

    # ── 6. 剪映：Stems 优先挂载 ───────────────────────────────────────────
    def test_jianying_prefers_refined_stems(self) -> None:
        sr = audio.SAMPLE_RATE
        _write_stereo(self.proj / "voice_master.wav", np.zeros((int(3.0 * sr), 2), dtype=np.float32), sr)
        stems_dir = self.proj / "output" / "stems"
        _sine_wav(stems_dir / "voice.wav", 3.0, 220.0, 0.2)
        _sine_wav(stems_dir / "bgm.wav", 3.0, 330.0, 0.08)
        _sine_wav(stems_dir / "sfx.wav", 3.0, 880.0, 0.05)
        _make_color_video(self.proj / "output" / "assets" / "stage_clean.mp4", 3.0)
        sb = {
            "meta": {"width": 1280, "height": 720, "fps": 15, "no_presenter": True, "duration": 3.0},
            "person": [{"t": 0.0, "mode": "hidden"}],
            "scenes": [],
            "audio": {"bgm_enabled": True, "sfx_enabled": True, "sfx_cues": []},
        }
        (self.proj / "storyboard.json").write_text(json.dumps(sb, ensure_ascii=False), encoding="utf-8")
        (self.proj / "subtitles.json").write_text("[]", encoding="utf-8")

        res = jianying.export_jianying_draft(self.proj, draft_name="wave4_stems", copy_to_jianying=False)
        self.assertTrue(res["stems_used"])
        self.assertEqual(res["audio_mode"], "stems")
        self.assertEqual(res["person_segments"], 0)
        draft = json.loads((Path(res["local_draft_dir"]) / "draft_content.json").read_text(encoding="utf-8"))
        track_names = [t.get("name", "") for t in draft.get("tracks", [])]
        self.assertNotIn("口播人像主轨", track_names)
        audio_paths = {Path(str(m.get("path", ""))).name for m in (draft.get("materials", {}).get("audios") or [])}
        self.assertIn("voice.wav", audio_paths)
        self.assertIn("bgm.wav", audio_paths)
        self.assertIn("sfx.wav", audio_paths)
        self.assertTrue(any("精修分轨" in n for n in track_names))

    # ── 7. 剪映：回退模式 4 路并发 SFX 全部保留 ──────────────────────────
    def test_jianying_fallback_dynamic_sfx_tracks_keep_four_concurrent_events(self) -> None:
        _sine_wav(self.proj / "voice_master.wav", 2.0, 220.0, 0.15)
        _sine_wav(self.proj / "assets" / "sfx" / "long_sfx.wav", 1.2, 600.0, 0.2)
        _make_color_video(self.proj / "output" / "assets" / "stage_clean.mp4", 2.0)
        sb = {
            "meta": {"width": 1280, "height": 720, "fps": 15, "no_presenter": True, "duration": 2.0},
            "person": [{"t": 0.0, "mode": "hidden"}],
            "scenes": [],
            "audio": {"bgm_enabled": False, "sfx_enabled": True, "sfx_cues": []},
        }
        (self.proj / "storyboard.json").write_text(json.dumps(sb, ensure_ascii=False), encoding="utf-8")
        (self.proj / "subtitles.json").write_text("[]", encoding="utf-8")
        fake_events = [
            {
                "time": 0.2,
                "anchor_time": 0.25,
                "trim_start_sec": 0.0,
                "peak_time_sec": 0.05,
                "align": "peak",
                "lead_ms": -20.0,
                "effective_peak_offset_ms": -20.0,
                "name": f"layer{i}",
                "path": str(self.proj / "assets" / "sfx" / "long_sfx.wav"),
                "gain": 0.2,
                "pan": 0.0,
                "rate": 1.0,
                "band": "air",
                "group_id": None,
                "burst": False,
                "compound": False,
                "occurrence": i,
                "reason": "test",
            }
            for i in range(4)
        ]
        with mock.patch.object(jianying, "build_sfx_events", return_value=fake_events):
            res = jianying.export_jianying_draft(self.proj, draft_name="wave4_4sfx", copy_to_jianying=False)
        self.assertEqual(res["sfx_segments"], 4)
        self.assertGreaterEqual(res["sfx_tracks"], 4)
        draft = json.loads((Path(res["local_draft_dir"]) / "draft_content.json").read_text(encoding="utf-8"))
        sfx_tracks = [t for t in draft.get("tracks", []) if "动效配音轨" in str(t.get("name", ""))]
        self.assertEqual(len(sfx_tracks), 4)
        self.assertTrue(all(len(t.get("segments") or []) == 1 for t in sfx_tracks))

    # ── 8. 剪映：no_presenter 无 cut.mp4 零崩溃 ───────────────────────────
    def test_jianying_no_presenter_without_cut_exports_cleanly(self) -> None:
        _sine_wav(self.proj / "voice_master.wav", 2.0, 220.0, 0.15)
        sb = {
            "meta": {"width": 1280, "height": 720, "fps": 15, "no_presenter": True, "duration": 2.0},
            "person": [{"t": 0.0, "mode": "hidden"}],
            "scenes": [],
            "audio": {"bgm_enabled": False, "sfx_enabled": False, "sfx_cues": []},
        }
        (self.proj / "storyboard.json").write_text(json.dumps(sb, ensure_ascii=False), encoding="utf-8")
        (self.proj / "subtitles.json").write_text("[]", encoding="utf-8")
        self.assertFalse((self.proj / "cut.mp4").exists())
        res = jianying.export_jianying_draft(self.proj, draft_name="wave4_no_presenter", copy_to_jianying=False)
        self.assertTrue((Path(res["local_draft_dir"]) / "draft_content.json").is_file())
        self.assertEqual(res["person_segments"], 0)
        self.assertAlmostEqual(res["duration_sec"], 2.0, delta=0.2)
        draft = json.loads((Path(res["local_draft_dir"]) / "draft_content.json").read_text(encoding="utf-8"))
        track_names = [t.get("name", "") for t in draft.get("tracks", [])]
        self.assertNotIn("口播人像主轨", track_names)
        audio_paths = {Path(str(m.get("path", ""))).name for m in (draft.get("materials", {}).get("audios") or [])}
        self.assertIn("voice_master.wav", audio_paths)

    # ── 9. 剪映：over_person 图形叠加轨在 t_person 之后 ───────────────────
    def test_jianying_over_person_overlay_track_above_person(self) -> None:
        _make_color_video(self.proj / "cut.mp4", 2.0, 640, 360, fps=15)
        _make_color_video(self.proj / "output" / "assets" / "stage_clean.mp4", 2.0, 1280, 720, fps=15)
        _sine_wav(self.proj / "output" / "assets" / "voice_mastered.wav", 2.0, 220.0, 0.15)
        (self.proj / "scenes.js").write_text(
            """
            window.KouboCanvas.defineScene("over_badge", function (ctx) {
              return ctx.el("div", {
                style: { position: "absolute", left: "80px", top: "60px", width: "320px",
                         height: "120px", background: "#10B981", borderRadius: "24px" }
              }, "OVER PERSON");
            });
            """,
            encoding="utf-8",
        )
        sb = {
            "meta": {"width": 1280, "height": 720, "fps": 15, "duration": 2.0},
            "person": [{"t": 0.0, "mode": "full"}],
            "scenes": [
                {"id": "s1", "renderer": "over_badge", "start": 0.0, "end": 2.0, "layer": "over_person"},
            ],
            "audio": {"bgm_enabled": False, "sfx_enabled": False, "sfx_cues": []},
        }
        (self.proj / "storyboard.json").write_text(json.dumps(sb, ensure_ascii=False), encoding="utf-8")
        (self.proj / "subtitles.json").write_text("[]", encoding="utf-8")
        res = jianying.export_jianying_draft(self.proj, draft_name="wave4_over_person", copy_to_jianying=False)
        self.assertGreaterEqual(res["over_person_segments"], 1)
        draft = json.loads((Path(res["local_draft_dir"]) / "draft_content.json").read_text(encoding="utf-8"))
        track_names = [t.get("name", "") for t in draft.get("tracks", [])]
        person_idx = track_names.index("口播人像主轨")
        over_idx = next(i for i, n in enumerate(track_names) if "over_person" in n)
        self.assertGreater(over_idx, person_idx)

    # ── 10. 剪映：media_sandwich 动态前景不冻结单图 ────────────────────────
    def test_jianying_media_sandwich_dynamic_foreground_exports_alpha_video(self) -> None:
        _sine_wav(self.proj / "voice_master.wav", 2.0, 220.0, 0.15)
        _make_color_video(self.proj / "output" / "assets" / "stage_clean.mp4", 2.0, 640, 360, fps=8)
        (self.proj / "scenes.js").write_text(
            """
            window.KouboCanvas.defineScene("dyn_fg", function (ctx) {
              const x = 60 + ctx.localT * 140;
              return ctx.el("div", {
                class: "koubo-fg",
                style: { position: "absolute", left: x.toFixed(1) + "px", top: "80px",
                         width: "180px", height: "80px", background: "#F59E0B", borderRadius: "24px" }
              }, "DYN");
            });
            """,
            encoding="utf-8",
        )
        sb = {
            "meta": {"width": 640, "height": 360, "fps": 8, "no_presenter": True, "duration": 2.0},
            "person": [{"t": 0.0, "mode": "hidden"}],
            "scenes": [
                {"id": "s1", "renderer": "dyn_fg", "start": 0.0, "end": 2.0, "layer": "media_sandwich"},
            ],
            "audio": {"bgm_enabled": False, "sfx_enabled": False, "sfx_cues": []},
        }
        (self.proj / "storyboard.json").write_text(json.dumps(sb, ensure_ascii=False), encoding="utf-8")
        (self.proj / "subtitles.json").write_text("[]", encoding="utf-8")
        res = jianying.export_jianying_draft(self.proj, draft_name="wave4_dyn_fg", copy_to_jianying=False)
        self.assertGreaterEqual(res["stage_fg_segments"], 1)
        self.assertGreaterEqual(res["stage_fg_dynamic_segments"], 1)
        fg_dir = self.proj / "output" / "assets" / "stage_fg"
        movs = list(fg_dir.glob("*.mov"))
        self.assertTrue(movs, "动态前景应导出带透明通道的视频而不是单张静图")
        draft = json.loads((Path(res["local_draft_dir"]) / "draft_content.json").read_text(encoding="utf-8"))
        fg_track = next(t for t in draft.get("tracks", []) if t.get("name") == "前景排版叠层轨")
        self.assertGreaterEqual(len(fg_track.get("segments") or []), 1)
        video_paths = {str(m.get("path", "")) for m in (draft.get("materials", {}).get("videos") or [])}
        self.assertTrue(any(p.endswith(".mov") for p in video_paths))

    # ── 11. 剪映：box_keys hold/step 平台段保持关键帧不线性慢漂移 ──────────
    def test_box_keys_hold_step_keyframes_anchor_plateaus(self) -> None:
        clip = {
            "start": 0.0,
            "fit": "cover",
            "keys": [
                {"t": 0.0, "box": [100.0, 100.0, 500.0, 400.0]},
                {"t": 1.0, "box": [300.0, 100.0, 700.0, 400.0], "dur_ms": 300, "ease": "hold"},
                {"t": 2.0, "box": [300.0, 100.0, 700.0, 400.0], "dur_ms": 300, "ease": "step"},
            ],
        }
        schedule = jianying._build_box_keyframe_schedule(
            clip, mat_w=1280, mat_h=720, cw=1280, ch=720, src_dur_us=3_000_000
        )
        by_t = {t: (tx, ty, sc) for t, tx, ty, sc in schedule}

        def _tx_of_box(x0: float, x1: float) -> float:
            return (((x0 + (x1 - x0) * 0.5) - 640.0) / 640.0)

        old_tx = _tx_of_box(100.0, 500.0)
        new_tx = _tx_of_box(300.0, 700.0)
        self.assertTrue(any(abs(t - 1_000_000) <= 2000 for t in by_t), "hold 变位起点缺少前一点保持关键帧")
        # 1.0s 起点保持旧位置，直到 1.3s 结束前 1ms 仍保持旧位置，随后瞬时跳到新位置
        start_key = min((t for t in by_t if abs(t - 1_000_000) <= 2000))
        self.assertAlmostEqual(by_t[start_key][0], old_tx, delta=0.002)
        hold_key = max(t for t in by_t if 1_200_000 <= t < 1_300_000)
        self.assertAlmostEqual(by_t[hold_key][0], old_tx, delta=0.002)
        self.assertAlmostEqual(by_t[1_300_000][0], new_tx, delta=0.002)
        # 平台段（step 同值）前后均保持新位置，不发生慢漂移
        self.assertAlmostEqual(by_t[2_000_000][0], new_tx, delta=0.002)
        self.assertAlmostEqual(by_t[2_299_000][0], new_tx, delta=0.002)
        self.assertAlmostEqual(by_t[2_300_000][0], new_tx, delta=0.002)


if __name__ == "__main__":
    unittest.main(verbosity=2)
