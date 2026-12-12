"""Track D 音频节奏引擎专项单元测试（峰值对齐 / 微爆发 / 复合层 / X5 推导 / 真实 BGM / 前瞻闪避 / EBU R128 / 节拍网 / audio_qa）。"""

from __future__ import annotations

import json
import math
import sys
import tempfile
import unittest
import warnings
from pathlib import Path
from unittest import mock

import numpy as np

ROOT_DIR = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import vibe  # noqa: E402
from koubo import audio, audio_qa, sfx  # noqa: E402
from koubo.config import ASSETS_AUDIO_CUSTOM_DIR, ASSETS_AUDIO_V3_DIR  # noqa: E402


def _make_voice_with_pauses(
    sr: int,
    dur: float,
    speech_windows: list[tuple[float, float]],
    amp: float = 0.22,
) -> np.ndarray:
    n = int(round(dur * sr))
    t = np.arange(n, dtype=np.float64) / sr
    mask = np.zeros(n, dtype=np.float64)
    for st, ed in speech_windows:
        i0 = max(0, int(round(st * sr)))
        i1 = min(n, int(round(ed * sr)))
        if i1 > i0:
            u = np.linspace(0.0, 1.0, i1 - i0)
            env = np.minimum(1.0, u / 0.02) * np.minimum(1.0, (1.0 - u) / 0.02)
            mask[i0:i1] = np.maximum(mask[i0:i1], env)
    sig = mask * amp * (
        0.65 * np.sin(2.0 * np.pi * 195.0 * t)
        + 0.35 * np.sin(2.0 * np.pi * 540.0 * t)
        + 0.20 * np.sin(2.0 * np.pi * 1380.0 * t)
    )
    return np.column_stack([sig, sig]).astype(np.float32)


class AudioRhythmEngineTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="koubo_audio_rhythm_")
        self.tmp_dir = Path(self._tmp.name)
        self.proj = self.tmp_dir / "proj"
        self.proj.mkdir(parents=True, exist_ok=True)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_peak_align_places_riser_hit_0_934s_early(self) -> None:
        """验证 riser_hit (peak=0.919s) + lead_ms=-15 精准提前 0.934s 起播，且波形峰值落点误差 <= 2ms。"""
        riser_p = ASSETS_AUDIO_CUSTOM_DIR / "riser_hit.wav"
        self.assertTrue(riser_p.is_file(), f"Missing {riser_p}")
        pk = audio.get_sfx_peak_time(riser_p)
        self.assertAlmostEqual(pk, 0.919, delta=0.002)

        sb = {
            "audio": {
                "bgm_enabled": False,
                "sfx_enabled": True,
                "sfx_cues": [
                    {"t": 4.0, "name": "riser_hit", "align": "peak", "lead_ms": -15, "gain": 0.80}
                ],
            },
            "scenes": [],
        }
        events = audio.build_sfx_events(sb, duration=8.0)
        self.assertEqual(len(events), 1)
        ev = events[0]
        self.assertEqual(ev["align"], "peak")
        # 4.0 - 0.015 - 0.919 = 3.066 (提前 0.934s)
        self.assertAlmostEqual(4.0 - ev["time"], 0.934, delta=0.002)
        self.assertAlmostEqual(ev["effective_peak_offset_ms"], -15.0, delta=0.5)

        # 端到端波形实测：构造峰值位于 0.350s 的合成脉冲 WAV，检验混音与 vibe 实际峰值落点误差 <= 2ms
        sr = audio.SAMPLE_RATE
        imp = np.zeros((int(0.60 * sr), 2), dtype=np.float32)
        peak_sample = int(0.350 * sr)
        t_burst = np.arange(96, dtype=np.float64) / sr
        burst = (0.85 * np.hanning(96) * np.sin(2.0 * np.pi * 1800.0 * t_burst)).astype(np.float32)
        imp[peak_sample - 48 : peak_sample + 48, 0] = burst
        imp[peak_sample - 48 : peak_sample + 48, 1] = burst
        imp_wav = self.proj / "assets" / "sfx" / "test_peak_350.wav"
        audio._write_stereo_wav(imp_wav, imp, sr)

        silent_src = self.proj / "silent.wav"
        audio._write_stereo_wav(silent_src, np.zeros((int(4.0 * sr), 2), dtype=np.float32), sr)

        sb_imp = {
            "audio": {
                "bgm_enabled": False,
                "sfx_enabled": True,
                "skip_ebur128": True,
                "sfx_cues": [
                    {"t": 2.0, "name": "test_peak_350", "align": "peak", "lead_ms": -20, "gain": 0.95}
                ],
            },
            "scenes": [],
        }
        out_mix = self.proj / "output" / "peak_mix.wav"
        audio.render_mixed_audio(silent_src, sb_imp, out_mix, duration=4.0, export_stems=False, project_dir=self.proj)
        arr = audio._read_audio_stereo_f32(out_mix, sr)
        measured_peak_t = int(np.argmax(np.abs(arr.mean(axis=1)))) / float(sr)
        expected_peak_t = 2.0 - 0.020
        self.assertLessEqual(abs(measured_peak_t - expected_peak_t) * 1000.0, 2.0)

        # 同步校验 vibe._render_audio_master 峰值对齐精度 <= 2ms
        out_vibe = self.proj / "output" / "vibe_peak.wav"
        vibe._render_audio_master(
            silent_src,
            4.0,
            {"audioMode": "bgm_direct", "bgmGain": 0.0, "skipLoudness": True},
            [{"t": 2.0, "name": "test_peak_350", "align": "peak", "lead_ms": -20, "gain": 0.8}],
            out_vibe,
            proj=self.proj,
        )
        v_arr = audio._read_audio_stereo_f32(out_vibe, sr)
        v_peak_t = int(np.argmax(np.abs(v_arr.mean(axis=1)))) / float(sr)
        self.assertLessEqual(abs(v_peak_t - expected_peak_t) * 1000.0, 2.0)

    def test_burst_group_bypasses_min_gap(self) -> None:
        """验证 steps 微爆发序列豁免 min_gap/same_cd，最多 6 声、步进升调 +3%、左右交替声像。"""
        steps_9 = [2.00, 2.13, 2.26, 2.39, 2.52, 2.65, 2.78, 2.91, 3.04]
        sb = {
            "audio": {
                "bgm_enabled": False,
                "sfx_enabled": True,
                "sfx_policy": "curated",
                "sfx_cues": [
                    {
                        "t": 2.00,
                        "recipe": "kinetic_char_pop_burst",
                        "steps": steps_9,
                        "group_id": "hook_burst",
                    }
                ],
            },
            "scenes": [],
        }
        events = audio.build_sfx_events(sb, duration=6.0)
        # 9 步自动截断至克制上限 6 声，且 130ms 步距全部保留（不被 0.65s min_gap 误杀）
        self.assertEqual(len(events), 6)
        rates = [e["rate"] for e in events]
        self.assertTrue(all(rates[i + 1] > rates[i] for i in range(len(rates) - 1)))
        self.assertAlmostEqual(rates[1] - rates[0], 0.03, delta=0.005)
        pans = [e["pan"] for e in events]
        self.assertLess(pans[0], 0.0)
        self.assertGreater(pans[1], 0.0)
        self.assertTrue(all(e["burst"] for e in events))

    def test_compound_layers_offsets(self) -> None:
        """验证复合层 layers 组内豁免并发/冷却，并严格保持相对主锚点偏移。"""
        sb = {
            "audio": {
                "bgm_enabled": False,
                "sfx_enabled": True,
                "sfx_cues": [
                    {
                        "t": 10.0,
                        "recipe": "card_flip_3d_compound",
                        "group_id": "flip_01",
                        "layers": [
                            {"name": "air_slide_soft", "offset_ms": -110, "align": "peak", "gain": 0.65, "pan": -0.25},
                            {"name": "card_snap_crisp", "offset_ms": -15, "align": "peak", "gain": 0.58, "pan": -0.20},
                            {"name": "soft_thud", "offset_ms": 15, "align": "peak", "gain": 0.50, "pan": -0.20},
                        ],
                    }
                ],
            },
            "scenes": [],
        }
        events = audio.build_sfx_events(sb, duration=15.0)
        self.assertEqual(len(events), 3)
        by_name = {e["name"]: e for e in events}
        self.assertAlmostEqual(by_name["air_slide_soft"]["anchor_time"], 9.890, delta=0.001)
        self.assertAlmostEqual(by_name["card_snap_crisp"]["anchor_time"], 9.985, delta=0.001)
        self.assertAlmostEqual(by_name["soft_thud"]["anchor_time"], 10.015, delta=0.001)
        self.assertTrue(all(e["compound"] and e["group_id"] == "flip_01" for e in events))

    def test_second_flip_card_minus_3db(self) -> None:
        """验证双卡连翻时第 2 张卡自动衰减 -3 dB、升调 rate=1.05、声像右移 +0.22。"""
        sb = {
            "audio": {"bgm_enabled": False, "sfx_enabled": True},
            "scenes": [
                {
                    "start": 6.0,
                    "end": 12.0,
                    "template": "card_flip_reveal",
                    "theme": "dark",
                    "data": {
                        "variant": "pair",
                        "cards": [{"front": {"title": "A"}}, {"front": {"title": "B"}}],
                        "flip_at": 8.0,
                        "flip_ms": 400,
                        "stagger_ms": 200,
                    },
                }
            ],
        }
        events = audio.build_sfx_events(sb, duration=14.0)
        c0 = [e for e in events if e.get("group_id") == "x5_flip_0_c0"]
        c1 = [e for e in events if e.get("group_id") == "x5_flip_0_c1"]
        self.assertEqual(len(c0), 3)
        self.assertEqual(len(c1), 3)

        c0_map = {e["name"]: e for e in c0}
        c1_map = {e["name"]: e for e in c1}
        for slot in c0_map:
            self.assertIn(slot, c1_map)
            db_diff = 20.0 * math.log10(c1_map[slot]["gain"] / c0_map[slot]["gain"])
            self.assertAlmostEqual(db_diff, -3.0, delta=0.25)
            self.assertAlmostEqual(c1_map[slot]["rate"], 1.05, delta=0.005)
            self.assertGreater(c1_map[slot]["pan"], c0_map[slot]["pan"] + 0.15)

    def test_legacy_volume_key_read_as_gain(self) -> None:
        """验证 sfx_cues 中旧版 volume 键被兼容读作 gain 并发出 DeprecationWarning。"""
        sb_legacy = {
            "audio": {
                "bgm_enabled": False,
                "sfx_enabled": True,
                "sfx_cues": [{"t": 3.0, "name": "wood_tap", "volume": 0.55}],
            },
            "scenes": [],
        }
        sb_modern = {
            "audio": {
                "bgm_enabled": False,
                "sfx_enabled": True,
                "sfx_cues": [{"t": 3.0, "name": "wood_tap", "gain": 0.55}],
            },
            "scenes": [],
        }
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            ev_old = audio.build_sfx_events(sb_legacy, duration=6.0)
        self.assertTrue(any(issubclass(w.category, DeprecationWarning) for w in caught))
        ev_new = audio.build_sfx_events(sb_modern, duration=6.0)
        self.assertEqual(len(ev_old), 1)
        self.assertAlmostEqual(ev_old[0]["gain"], ev_new[0]["gain"], places=4)
        self.assertTrue(ev_old[0]["legacy_volume"])

        qa_items = audio_qa.run_audio_checks(self.proj, sb_legacy, duration=6.0)
        by_id = {c["id"]: c for c in qa_items}
        self.assertEqual(by_id["sfx_legacy_volume_key"]["severity"], "warn")

    def test_derive_motion_cues_from_card_flip_anchor(self) -> None:
        """验证契约 X5 自动推导覆盖全部 7 大新原语锚点与 radial_wipe/curtain_up 转场。"""
        sb = {
            "subtitles": [
                {"start": 0.0, "end": 13.0, "text": "前半段讲解"},
                {"start": 14.0, "end": 19.0, "text": "停顿一秒后切换"},
            ],
            "media_clips": [{"id": "clip_01", "start": 7.2, "end": 10.0}],
            "scenes": [
                {
                    "start": 0.0,
                    "end": 4.0,
                    "template": "kinetic_stamp_pop",
                    "theme": "dark",
                    "data": {
                        "tokens": [{"text": "全", "at": 1.0}, {"text": "是", "at": 1.15}, {"text": "AI", "at": 1.35}],
                        "counter": {"at": 0.2, "dur_ms": 800},
                        "subline_at": 2.4,
                    },
                },
                {
                    "start": 4.0,
                    "end": 7.0,
                    "template": "card_flip_reveal",
                    "theme": "dark",
                    "data": {"variant": "pair", "flip_at": 5.0, "flip_ms": 400, "stagger_ms": 200, "zoom_handoff": {"at": 6.6}},
                },
                {
                    "start": 7.0,
                    "end": 10.5,
                    "template": "framed_media_callout",
                    "theme": "light",
                    "data": {"clip_id": "clip_01", "pills": [{"text": "A", "at": 7.8}, {"text": "B", "at": 8.4}], "outer": {"callout": {"at": 9.2}}},
                },
                {
                    "start": 10.5,
                    "end": 14.0,
                    "template": "card_stack_3d",
                    "theme": "dark",
                    "data": {"tilt_at": 11.0, "separate_at": 11.4, "pills_at": 11.8, "pill_stagger_ms": 110, "layers": [{}, {}, {}]},
                },
                {
                    "start": 14.0,
                    "end": 18.0,
                    "template": "timeline_graph_flow",
                    "theme": "light",
                    "enter_transition": {"kind": "curtain_up", "dur_ms": 400},
                    "data": {"nodes": [{"id": "a", "at": 14.6}, {"id": "b", "at": 15.0}, {"id": "c", "at": 15.4}]},
                },
                {
                    "start": 18.0,
                    "end": 22.0,
                    "template": "asymmetric_focus_morph",
                    "theme": "dark",
                    "enter_transition": {"kind": "radial_wipe", "dur_ms": 400},
                    "data": {"focus_keys": [{"t": 18.5, "focus": 0}, {"t": 20.2, "focus": 1}]},
                },
                {
                    "start": 22.0,
                    "end": 25.0,
                    "template": "kinetic_stamp_pop",
                    "theme": "light",
                    "sfx_silence": True,
                    "data": {"tokens": [{"text": "金句", "at": 22.5}]},
                },
            ],
        }
        cues = audio.derive_motion_cues(sb, duration=25.0)
        recipes_seen = {c.get("recipe") for c in cues}
        for expected in (
            "kinetic_char_pop_burst",
            "counter_roll_ticks",
            "bubble_soft",
            "card_flip_3d_compound",
            "framed_media_glide",
            "micro_tick",
            "card_3d_lift_stack",
            "timeline_node_cascade",
            "news_pause_stinger",  # 14.0s 前方存在 1.0s 停顿 -> news_pause_stinger
            "section_riser_hit",   # 18.0s 前方无停顿 -> section_riser_hit
        ):
            self.assertIn(expected, recipes_seen, f"Missing X5 recipe {expected}; got {recipes_seen}")
        # sfx_silence 镜头（22-25s）不得生成任何自动装饰 cue
        self.assertFalse(any(22.0 <= float(c["t"]) <= 25.0 for c in cues))

    def test_bgm_lookup_prefers_custom_dir(self) -> None:
        """验证 audio.py 与 vibe.py 双引擎均优先命中 custom 真实 BGM，缺失时才告警回退 v3。"""
        mock_custom = self.tmp_dir / "mock_custom"
        mock_v3 = self.tmp_dir / "mock_v3"
        mock_custom.mkdir()
        mock_v3.mkdir()
        sr = audio.SAMPLE_RATE
        dummy = np.zeros((sr, 2), dtype=np.float32)
        dummy[:, 0] = 0.2 * np.sin(2.0 * np.pi * 440.0 * np.arange(sr) / sr)
        dummy[:, 1] = dummy[:, 0]
        custom_bgm = mock_custom / "bgm_groove_tech.wav"
        v3_bgm = mock_v3 / "bgm_groove_tech.wav"
        audio._write_stereo_wav(custom_bgm, dummy, sr)
        audio._write_stereo_wav(v3_bgm, dummy, sr)

        # 1. audio.py 优先 custom
        p, is_fb = audio.resolve_bgm_file("tech_groove", custom_dir=mock_custom, audio_dir=mock_v3)
        self.assertEqual(p.resolve(), custom_bgm.resolve())
        self.assertFalse(is_fb)

        # 2. vibe.py 优先 custom（不再硬编码 ASSETS_AUDIO_V3_DIR）
        with mock.patch.object(vibe, "ASSETS_AUDIO_CUSTOM_DIR", mock_custom), mock.patch.object(vibe, "ASSETS_AUDIO_V3_DIR", mock_v3):
            vp, vis_fb = vibe._audio_resolve_bgm_file("bgm_groove_tech")
            self.assertEqual(vp.resolve(), custom_bgm.resolve())
            self.assertFalse(vis_fb)

        # 3. custom 缺失时告警并回退 v3
        custom_bgm.unlink()
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always")
            p2, is_fb2 = audio.resolve_bgm_file("tech_groove", custom_dir=mock_custom, audio_dir=mock_v3)
        self.assertEqual(p2.resolve(), v3_bgm.resolve())
        self.assertTrue(is_fb2)
        self.assertTrue(len(caught) >= 1)

        # 4. 校验仓内真实 custom 目录已就绪真实 BGM（无回退）
        real_p, real_fb = audio.resolve_bgm_file("tech_groove")
        self.assertIsNotNone(real_p)
        self.assertEqual(real_p.parent.resolve(), ASSETS_AUDIO_CUSTOM_DIR.resolve())
        self.assertFalse(real_fb)

    def test_ducking_pause_swell_tiers(self) -> None:
        """验证 40ms 前瞻闪避与三档停顿抬升（短气口 +4dB / 章节停顿 +7.5dB / >=1.5s Showreel +12dB + 释放挖槽）。"""
        sr = audio.SAMPLE_RATE
        # 说话段：[0.0, 1.0], [1.12, 2.0] (0.12s 微停顿), [2.35, 3.3] (0.35s 短气口), [4.05, 5.0] (0.75s 章节停顿), [7.2, 8.2] (2.2s Showreel)
        voice = _make_voice_with_pauses(
            sr,
            8.5,
            [(0.0, 1.0), (1.12, 2.0), (2.35, 3.3), (4.05, 5.0), (7.2, 8.2)],
        )
        env, sr_mask = audio.compute_lookahead_ducking_envelope(
            voice,
            sr,
            base_vol=1.0,
            fade_in_sec=0.05,
            fade_out_sec=0.05,
            return_showreel_mask=True,
        )
        env_1d = env[:, 0]
        sr_1d = sr_mask[:, 0]

        def _db_at(t0: float, t1: float) -> float:
            seg = env_1d[int(t0 * sr) : int(t1 * sr)]
            return 20.0 * math.log10(float(np.mean(seg)) + 1e-9)

        active_db = _db_at(0.40, 0.80)
        short_db = _db_at(2.12, 2.28)
        chapter_db = _db_at(3.65, 3.92)
        showreel_db = _db_at(6.20, 6.95)

        self.assertLess(abs(active_db), 0.5)
        self.assertGreater(short_db - active_db, 1.5)
        self.assertGreater(chapter_db - short_db, 1.8)
        self.assertGreater(showreel_db - chapter_db, 2.5)
        self.assertGreater(showreel_db - active_db, 9.5)

        # 前瞻验证：在 7.20s 恢复说话前的 25ms (7.175s) 处，包络应已开始明显低于 Showreel 平台值
        pre_speech_gain = float(env_1d[int(7.175 * sr)])
        plateau_gain = float(env_1d[int(6.50 * sr)])
        self.assertLess(pre_speech_gain, plateau_gain * 0.90)

        # Showreel 挖槽释放掩码在 2.2s 纯展示段 > 0.7，在说话段 < 0.1
        self.assertGreater(float(np.mean(sr_1d[int(6.2 * sr) : int(6.9 * sr)])), 0.70)
        self.assertLess(float(np.mean(sr_1d[int(0.4 * sr) : int(0.8 * sr)])), 0.10)

    def test_master_profile_loudness_within_tolerance(self) -> None:
        """验证 EBU R128 闭环母带校准精确命中 viral_explainer (-11.5) / editorial_cinema (-13.5) / music_showcase (-13.0)。"""
        sr = audio.SAMPLE_RATE
        voice = _make_voice_with_pauses(sr, 6.0, [(0.2, 2.6), (3.0, 5.6)], amp=0.14)

        for profile, target, max_tp in (
            ("viral_explainer", -11.5, -1.0),
            ("editorial_cinema", -13.5, -1.2),
            ("music_showcase", -13.0, -1.0),
        ):
            cal, stats = audio.calibrate_master_loudness(voice, sr, profile=profile)
            self.assertIsNotNone(stats["integrated_lufs"])
            self.assertAlmostEqual(stats["integrated_lufs"], target, delta=0.8, msg=f"profile={profile}, stats={stats}")
            self.assertLessEqual(stats["true_peak_dbtp"], max_tp + 0.15, msg=f"profile={profile}, stats={stats}")
            self.assertLessEqual(float(np.max(np.abs(cal))), 0.92)

    def test_beat_grid_on_click_track(self) -> None:
        """验证 analyze_beat_grid 在 120 BPM 节拍轨上准确估计 BPM、节拍序列与每 4 拍强拍。"""
        sr = audio.SAMPLE_RATE
        dur = 12.0
        n = int(dur * sr)
        arr = np.zeros((n, 2), dtype=np.float32)
        bpm_true = 120.0
        period = 60.0 / bpm_true  # 0.500s
        phase = 0.10
        rng = np.random.default_rng(42)

        t_click = np.arange(int(0.06 * sr), dtype=np.float64) / sr
        kick = (0.75 * np.exp(-38.0 * t_click) * np.sin(2.0 * np.pi * (95.0 - 40.0 * t_click / 0.06) * t_click)).astype(np.float32)
        hat = (0.35 * np.exp(-85.0 * t_click) * rng.normal(0.0, 1.0, size=len(t_click))).astype(np.float32)

        beat_idx = 0
        t_cur = phase
        while t_cur < dur - 0.1:
            i0 = int(round(t_cur * sr))
            ln = min(len(kick), n - i0)
            amp = 1.0 if beat_idx % 4 == 0 else 0.72
            arr[i0 : i0 + ln, 0] += (kick[:ln] + hat[:ln] * 0.5) * amp
            arr[i0 : i0 + ln, 1] += (kick[:ln] + hat[:ln] * 0.65) * amp
            t_cur += period
            beat_idx += 1

        grid = audio.analyze_beat_grid(arr, sr=sr)
        self.assertAlmostEqual(grid["bpm"], bpm_true, delta=1.2)
        self.assertGreaterEqual(len(grid["beats"]), 20)
        self.assertGreaterEqual(len(grid["downbeats"]), 4)
        intervals = np.diff(grid["beats"])
        self.assertAlmostEqual(float(np.median(intervals)), period, delta=0.015)

    def test_audio_qa_items_shape(self) -> None:
        """验证 audio_qa.run_audio_checks 返回与 qa._check_item 完全同构的 9 项音频门禁。"""
        sr = audio.SAMPLE_RATE
        voice = _make_voice_with_pauses(sr, 8.0, [(0.2, 3.6), (4.2, 7.6)], amp=0.18)
        voice_wav = self.proj / "voice.wav"
        audio._write_stereo_wav(voice_wav, voice, sr)

        sb = {
            "meta": {"duration": 8.0},
            "audio": {
                "master_profile": "viral_explainer",
                "bgm_enabled": True,
                "bgm_style": "tech_groove",
                "sfx_enabled": True,
                "sfx_cues": [
                    {"t": 4.0, "name": "riser_hit", "align": "peak", "lead_ms": -15, "gain": 0.80}
                ],
            },
            "scenes": [],
        }
        mixed = self.proj / "output" / "mixed_audio.wav"
        audio.render_mixed_audio(voice_wav, sb, mixed, duration=8.0, export_stems=False, project_dir=self.proj)

        items = audio_qa.run_audio_checks(self.proj, sb, final_path=mixed, duration=8.0)
        expected_ids = {
            "bgm_real_asset",
            "ebur128_loudness",
            "sfx_peak_alignment",
            "sfx_legacy_volume_key",
            "sfx_density_budget",
            "sfx_concurrency",
            "sfx_unresolved_queries",
            "sfx_return_to_presenter_restraint",
            "post_visual_sound_pass",
        }
        self.assertEqual({it["id"] for it in items}, expected_ids)
        for it in items:
            self.assertEqual(set(it.keys()), {"id", "category", "severity", "detail", "fix_hint"})
            self.assertEqual(it["category"], "audio")
            self.assertIn(it["severity"], ("pass", "warn", "fail"))
            self.assertEqual(it["severity"], "pass", f"Expected pass for {it['id']}: {it['detail']}")

    def test_whoosh_and_swoosh_reverse_spectral_and_peak_sanity(self) -> None:
        """验证修复后的 whoosh_cut / swoosh_reverse 与新增 3 槽满足宽频立体声、真反向峰值与清单元数据规范。"""
        for slot in ("whoosh_cut", "swoosh_reverse", "air_slide_soft", "card_snap_crisp", "micro_pop_soft"):
            p = ASSETS_AUDIO_CUSTOM_DIR / f"{slot}.wav"
            self.assertTrue(p.is_file(), f"Missing repaired/new SFX slot: {p}")
            val = sfx.validate_sfx_asset(p, slot_name=slot)
            self.assertTrue(val["ok"], f"{slot} failed acoustic validation: {val['issues']} | inspect={val['inspect']}")

        # 校验 sfx_manifest.json 全部槽位已登记实测 peak_time_sec / centroid_hz / stereo_width / band
        manifest = json.loads((ASSETS_AUDIO_CUSTOM_DIR / "sfx_manifest.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(manifest), 39)
        for row in manifest:
            for key in ("peak_time_sec", "centroid_hz", "stereo_width", "band"):
                self.assertIn(key, row, f"Missing {key} in sfx_manifest.json for {row.get('slot')}")

    def test_rapid_media_cuts_use_micro_tick_never_whoosh(self) -> None:
        """验证框内 <1s 快速换图自动降级为 micro_tick，绝不连发吵闹 Whoosh。"""
        sb = {
            "audio": {"bgm_enabled": False, "sfx_enabled": True},
            "scenes": [],
            "media_clips": [
                {"id": "m1", "start": 2.0, "end": 2.7, "layout": "framed_center", "media_type": "photo"},
                {"id": "m2", "start": 2.7, "end": 3.4, "layout": "framed_center", "media_type": "photo"},
                {"id": "m3", "start": 3.4, "end": 4.1, "layout": "framed_center", "media_type": "photo"},
            ],
        }
        events = audio.build_sfx_events(sb, duration=6.0)
        rapid_evs = [e for e in events if e["anchor_time"] >= 2.65]
        for e in rapid_evs:
            self.assertNotIn(e["name"], ("whoosh_cut", "swoosh_reverse", "whip_pan"))

    def test_derive_motion_cues_preroll_guard_near_t0(self) -> None:
        """验证 t=0 附近自动推导预滚护栏：绝不产生负预滚或 +351ms 滞后告警（含 grammar_smoke 开场场景）。"""
        # 1. grammar_smoke 同款开场 parallax_wall_hero (eyebrow_at=0.1, title.tokens=[0.4, 0.62])
        sb_smoke = {
            "meta": {"duration": 6.0},
            "audio": {"bgm_enabled": True, "sfx_enabled": True},
            "scenes": [
                {
                    "start": 0.0,
                    "end": 3.2,
                    "theme": "dark",
                    "template": "parallax_wall_hero",
                    "data": {
                        "eyebrow_at": 0.1,
                        "title": {"tokens": [{"text": "告别", "at": 0.4}, {"text": "模板锁死", "at": 0.62}]},
                        "shift": {"at": 1.7},
                        "kpi_card": {"at": 1.75},
                    },
                }
            ],
        }
        evs = audio.build_sfx_events(sb_smoke, duration=6.0)
        self.assertGreaterEqual(len(evs), 3)
        for ev in evs:
            self.assertEqual(ev["trim_start_sec"], 0.0, f"Auto-derived event should not have negative preroll: {ev}")
            self.assertLessEqual(ev["effective_peak_offset_ms"], 5.0, f"Auto-derived event lagged: {ev}")
        qa_smoke = {c["id"]: c for c in audio_qa.run_audio_checks(self.proj, sb_smoke, duration=6.0)}
        self.assertEqual(qa_smoke["sfx_peak_alignment"]["severity"], "pass", qa_smoke["sfx_peak_alignment"]["detail"])

        # 2. 极靠近 t=0 且无长预滚余量（eyebrow_at=0.02 无标题 token + t=0.3 radial_wipe 无法容纳 0.934s riser）
        sb_edge = {
            "meta": {"duration": 4.0},
            "audio": {"bgm_enabled": False, "sfx_enabled": True},
            "scenes": [
                {
                    "start": 0.0,
                    "end": 0.3,
                    "theme": "dark",
                    "template": "parallax_wall_hero",
                    "data": {"eyebrow_at": 0.02},
                },
                {
                    "start": 0.3,
                    "end": 4.0,
                    "theme": "light",
                    "enter_transition": {"kind": "radial_wipe", "dur_ms": 400},
                    "template": "framed_media_callout",
                    "data": {},
                },
            ],
        }
        edge_evs = audio.build_sfx_events(sb_edge, duration=4.0)
        for ev in edge_evs:
            self.assertEqual(ev["trim_start_sec"], 0.0, f"Negative preroll leaked near t=0: {ev}")
            self.assertLessEqual(ev["effective_peak_offset_ms"], 5.0, f"Peak lag leaked near t=0: {ev}")
        qa_edge = {c["id"]: c for c in audio_qa.run_audio_checks(self.proj, sb_edge, duration=4.0)}
        self.assertEqual(qa_edge["sfx_peak_alignment"]["severity"], "pass", qa_edge["sfx_peak_alignment"]["detail"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
