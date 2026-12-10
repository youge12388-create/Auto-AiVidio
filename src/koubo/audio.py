"""广播级人声自适应降噪母带处理、多情绪 BGM 与内容驱动拟真微音效混音模块。"""

from __future__ import annotations

import json
import math
import re
import subprocess
import tempfile
import warnings
import wave
from collections import Counter
from pathlib import Path
from typing import Any

import numpy as np

from .config import ASSETS_AUDIO_CUSTOM_DIR, ASSETS_AUDIO_V3_DIR, resolve_ffmpeg_binaries

SAMPLE_RATE = 48000

# 音效语义优先级（冲突裁剪与舒适密度筛选时高优先保留）
_SFX_PRIORITY: dict[str, int] = {
    "riser_hit": 9,
    "bass_drop": 9,
    "stamp_slam": 9,
    "bumper_hit": 8,
    "camera_shutter": 8,
    "shutter_burst": 8,
    "strike_slash": 7,
    "glitch_spark": 7,
    "paper_rustle": 7,
    "marker_swipe": 7,
    "card_snap_crisp": 7,
    "cash_chime": 6,
    "coin_cascade": 6,
    "success_chord": 6,
    "highlight_chime": 6,
    "magic_shimmer": 6,
    "warm_swell": 6,
    "heartbeat_pulse": 6,
    "scan_ping": 5,
    "laser_zap": 5,
    "digital_telemetry": 5,
    "keyboard_burst": 5,
    "glass_ting": 5,
    "error_buzz": 5,
    "msg_pop": 5,
    "air_slide_soft": 5,
    "bubble_pop": 4,
    "page_flip": 4,
    "whip_pan": 4,
    "swoosh_reverse": 4,
    "whoosh_cut": 4,
    "soft_thud": 4,
    "clock_tick": 4,
    "micro_pop_soft": 4,
    "pen_click": 3,
    "ui_click": 3,
    "wood_tap": 3,
    "pop_card": 2,
    "tick_roll": 2,
}

# 各角色音效相对增益基准（确保轻提示温柔退后、重音沉稳不抢戏）
_SFX_ROLE_SCALE: dict[str, float] = {
    "wood_tap": 0.72,
    "pop_card": 0.70,
    "ui_click": 0.65,
    "pen_click": 0.68,
    "tick_roll": 0.62,
    "clock_tick": 0.66,
    "micro_pop_soft": 0.64,
    "card_snap_crisp": 0.80,
    "air_slide_soft": 0.76,
    "msg_pop": 0.74,
    "bubble_pop": 0.72,
    "soft_thud": 0.84,
    "paper_rustle": 0.85,
    "page_flip": 0.80,
    "marker_swipe": 0.82,
    "whoosh_cut": 0.78,
    "swoosh_reverse": 0.80,
    "whip_pan": 0.82,
    "scan_ping": 0.76,
    "digital_telemetry": 0.70,
    "laser_zap": 0.76,
    "glitch_spark": 0.80,
    "keyboard_burst": 0.72,
    "warm_swell": 0.82,
    "magic_shimmer": 0.80,
    "glass_ting": 0.76,
    "camera_shutter": 0.90,
    "shutter_burst": 0.88,
    "strike_slash": 0.88,
    "stamp_slam": 0.94,
    "bass_drop": 0.92,
    "heartbeat_pulse": 0.86,
    "highlight_chime": 0.82,
    "cash_chime": 0.84,
    "coin_cascade": 0.86,
    "success_chord": 0.86,
    "error_buzz": 0.82,
    "bumper_hit": 0.96,
    "riser_hit": 0.92,
}

# 适合微幅变调（Round-Robin）的打击/拟音类音效；和声类只做声像与明暗微调以免跑调
_PITCH_VARIATION_ALLOWED = {
    "wood_tap",
    "pop_card",
    "soft_thud",
    "ui_click",
    "pen_click",
    "tick_roll",
    "clock_tick",
    "micro_pop_soft",
    "card_snap_crisp",
    "air_slide_soft",
    "msg_pop",
    "bubble_pop",
    "whoosh_cut",
    "swoosh_reverse",
    "whip_pan",
    "paper_rustle",
    "page_flip",
    "marker_swipe",
    "camera_shutter",
    "shutter_burst",
    "strike_slash",
    "stamp_slam",
    "keyboard_burst",
    "laser_zap",
    "glitch_spark",
}

# 音效频段安全通道分类（<220Hz low / 3.2-7.5kHz air / 宽立体声侧翼 side）
_SFX_BAND_MAP: dict[str, str] = {
    "soft_thud": "low",
    "bass_drop": "low",
    "bumper_hit": "low",
    "heartbeat_pulse": "low",
    "stamp_slam": "low",
    "clock_tick": "air",
    "tick_roll": "air",
    "micro_pop_soft": "air",
    "card_snap_crisp": "air",
    "ui_click": "air",
    "pen_click": "air",
    "wood_tap": "air",
    "page_flip": "air",
    "paper_rustle": "air",
    "camera_shutter": "air",
    "shutter_burst": "air",
    "keyboard_burst": "air",
    "marker_swipe": "air",
    "glass_ting": "air",
    "cash_chime": "air",
    "coin_cascade": "air",
    "bubble_pop": "air",
    "msg_pop": "air",
    "pop_card": "air",
    "whoosh_cut": "side",
    "swoosh_reverse": "side",
    "air_slide_soft": "side",
    "whip_pan": "side",
    "riser_hit": "side",
    "warm_swell": "side",
    "magic_shimmer": "side",
    "highlight_chime": "side",
    "success_chord": "side",
    "scan_ping": "side",
    "digital_telemetry": "side",
    "laser_zap": "side",
    "glitch_spark": "side",
    "strike_slash": "side",
    "error_buzz": "side",
}

# 长尾音效集合（>0.65s 尾音，禁止两段长尾音相互叠糊）
_LONG_TAIL_SFX = {"warm_swell", "riser_hit", "magic_shimmer", "bumper_hit", "bass_drop", "shutter_burst", "heartbeat_pulse"}

# 高优先级语义音效（说话期退让 -4.0dB，装饰音退让 -6.5dB）
_SEMANTIC_PRIORITY_SFX = {
    "riser_hit",
    "bumper_hit",
    "stamp_slam",
    "bass_drop",
    "camera_shutter",
    "shutter_burst",
    "strike_slash",
    "card_snap_crisp",
    "cash_chime",
    "coin_cascade",
    "success_chord",
    "highlight_chime",
}

BGM_STYLE_MAP: dict[str, str] = {
    "tech_groove": "bgm_groove_tech",
    "groove_tech": "bgm_groove_tech",
    "funk_tech_groove": "bgm_groove_tech",
    "business_pulse": "bgm_business_pulse",
    "news_house_pulse": "bgm_business_pulse",
    "warm_story": "bgm_warm_story",
    "editorial_felt_piano": "bgm_warm_story",
    "cinematic_epic": "bgm_cinematic_epic",
    "cinematic_strings_lift": "bgm_cinematic_epic",
    "clean_minimal": "bgm_clean_minimal",
    "minimal_ambient_pad": "bgm_clean_minimal",
    "indie_vibe_clean": "bgm_indie_vibe",
    "indie_vibe": "bgm_indie_vibe",
    "phonk_showreel_drop": "bgm_phonk_showreel",
    "phonk_showreel": "bgm_phonk_showreel",
    "nudisco_ui_demo": "bgm_nudisco_ui",
    "nudisco_ui": "bgm_nudisco_ui",
    "lofi_editorial": "bgm_lofi_editorial",
    "lofi": "bgm_lofi_editorial",
    "lofi_study": "bgm_lofi_editorial",
    "felt_piano": "bgm_felt_piano",
    "felt_piano_essay": "bgm_felt_piano",
    "modern_piano": "bgm_felt_piano",
    "silicon_minimal": "bgm_silicon_minimal",
    "silicon_minimal_tech": "bgm_silicon_minimal",
    "minimal_tech": "bgm_silicon_minimal",
    "science_pulse": "bgm_science_pulse",
    "science_explainer_pulse": "bgm_science_pulse",
    "chill_jazz": "bgm_chill_jazz",
    "coffeehouse_chill_jazz": "bgm_chill_jazz",
    "smooth_jazz": "bgm_chill_jazz",
    "investigative_doc": "bgm_investigative_doc",
    "investigative_doc_tension": "bgm_investigative_doc",
    "documentary_tension": "bgm_investigative_doc",
    "humanist_hope": "bgm_humanist_hope",
    "humanist_cinematic_hope": "bgm_humanist_hope",
    "deep_house_design": "bgm_deep_house_design",
    "deep_house_design_reel": "bgm_deep_house_design",
    "design_showreel": "bgm_deep_house_design",
    "deep_ambient": "bgm_deep_ambient",
    "deep_ambient_space": "bgm_deep_ambient",
}

# BGM 段落能量映射（intro / body / breakdown / climax / showreel）
BGM_SECTION_ENERGY_GAIN: dict[str, float] = {
    "intro": 0.90,
    "body": 1.00,
    "breakdown": 0.72,
    "climax": 1.18,
    "showreel": 1.55,
}

# EBU R128 母带响度档位（对标 V1–V7 实测目标）
MASTER_PROFILES: dict[str, dict[str, Any]] = {
    "viral_explainer": {
        "target_lufs": -11.5,
        "tolerance_lu": 0.8,
        "lra_min": 1.5,
        "lra_max": 3.5,
        "max_tp_dbtp": -1.0,
        "bgm_under_voice_db": -16.0,
        "comp_ratio": 2.2,
        "comp_threshold_db": -18.0,
    },
    "editorial_cinema": {
        "target_lufs": -13.5,
        "tolerance_lu": 0.8,
        "lra_min": 2.0,
        "lra_max": 4.5,
        "max_tp_dbtp": -1.2,
        "bgm_under_voice_db": -19.5,
        "comp_ratio": 1.6,
        "comp_threshold_db": -20.0,
    },
    "music_showcase": {
        "target_lufs": -13.0,
        "tolerance_lu": 0.8,
        "lra_min": 1.5,
        "lra_max": 6.0,
        "max_tp_dbtp": -1.0,
        "bgm_under_voice_db": 0.0,
        "comp_ratio": 1.3,
        "comp_threshold_db": -16.0,
    },
}

# 契约 X5：动效 <-> 音效 8 大核心配方 + 3 辅助微配方（单一代码真源）
RECIPES: dict[str, dict[str, Any]] = {
    "kinetic_char_pop_burst": {
        "kind": "burst",
        "slot": "micro_pop_soft",
        "fallback_slot": "wood_tap",
        "align": "peak",
        "lead_ms": -10.0,
        "gain": 0.42,
        "max_steps": 6,
        "pitch_ramp_pct": 3.0,
        "pan_alt": 0.18,
        "band": "air",
        "pre_air_slot": "air_slide_soft",
        "pre_air_offset_ms": -60.0,
        "pre_air_gain": 0.28,
        "final_slot": "wood_tap",
    },
    "card_flip_3d_compound": {
        "kind": "compound",
        "align": "peak",
        "lead_ms": 0.0,
        "band": "compound",
        "second_card_db": -3.0,
        "second_card_rate": 1.05,
        "second_card_pan_offset": 0.22,
        "layers": [
            {"name": "air_slide_soft", "fallback": "whoosh_cut", "offset_ms": -110.0, "align": "peak", "gain": 0.65, "pan": -0.25, "band": "side"},
            {"name": "card_snap_crisp", "fallback": "page_flip", "offset_ms": -15.0, "align": "peak", "gain": 0.58, "pan": -0.20, "band": "air"},
            {"name": "soft_thud", "fallback": "soft_thud", "offset_ms": 15.0, "align": "peak", "gain": 0.50, "pan": -0.20, "band": "low"},
        ],
    },
    "card_3d_lift_stack": {
        "kind": "compound",
        "align": "peak",
        "lead_ms": -15.0,
        "band": "side",
        "lift_slot": "swoosh_reverse",
        "lift_offset_ms": 0.0,
        "lift_gain": 0.72,
        "pill_slot": "micro_pop_soft",
        "pill_fallback": "clock_tick",
        "pill_gain": 0.36,
        "pill_max_steps": 4,
        "pill_pitch_ramp_pct": 2.5,
        "pill_pan_alt": 0.16,
        "layers": [
            {"name": "swoosh_reverse", "fallback": "air_slide_soft", "offset_ms": 0.0, "align": "peak", "gain": 0.72, "pan": 0.0, "band": "side"},
        ],
    },
    "framed_media_glide": {
        "kind": "single",
        "slot": "air_slide_soft",
        "fallback_slot": "whoosh_cut",
        "align": "peak",
        "lead_ms": -15.0,
        "gain": 0.62,
        "band": "side",
    },
    "timeline_node_cascade": {
        "kind": "burst",
        "slot": "clock_tick",
        "fallback_slot": "wood_tap",
        "align": "peak",
        "lead_ms": -10.0,
        "gain": 0.42,
        "max_steps": 5,
        "pitch_ramp_pct": 4.0,
        "pan_alt": 0.15,
        "entry_slot": "air_slide_soft",
        "entry_gain": 0.58,
        "lock_slot": "highlight_chime",
        "lock_gain": 0.62,
        "band": "air",
    },
    "hook_bg_drift_reveal": {
        "kind": "compound",
        "align": "peak",
        "lead_ms": -20.0,
        "band": "compound",
        "layers": [
            {"name": "air_slide_soft", "fallback": "whoosh_cut", "offset_ms": 0.0, "align": "peak", "gain": 0.62, "pan": 0.0, "band": "side"},
            {"name": "soft_thud", "fallback": "soft_thud", "offset_ms": -20.0, "align": "peak", "gain": 0.68, "pan": 0.0, "band": "low"},
        ],
    },
    "section_riser_hit": {
        "kind": "single",
        "slot": "riser_hit",
        "fallback_slot": "riser_hit",
        "align": "peak",
        "lead_ms": -15.0,
        "gain": 0.80,
        "band": "side",
    },
    "news_pause_stinger": {
        "kind": "single",
        "slot": "whoosh_cut",
        "fallback_slot": "air_slide_soft",
        "align": "peak",
        "lead_ms": -35.0,
        "gain": 0.72,
        "band": "side",
    },
    "semantic_foley_accent": {
        "kind": "single",
        "slot": "camera_shutter",
        "fallback_slot": "stamp_slam",
        "align": "peak",
        "lead_ms": -15.0,
        "gain": 0.82,
        "band": "air",
    },
    "counter_roll_ticks": {
        "kind": "burst",
        "slot": "clock_tick",
        "fallback_slot": "tick_roll",
        "align": "peak",
        "lead_ms": -10.0,
        "gain": 0.38,
        "max_steps": 5,
        "pitch_ramp_pct": 3.0,
        "pan_alt": 0.12,
        "lock_slot": "wood_tap",
        "lock_gain": 0.55,
        "band": "air",
    },
    "micro_tick": {
        "kind": "single",
        "slot": "clock_tick",
        "fallback_slot": "micro_pop_soft",
        "align": "peak",
        "lead_ms": -10.0,
        "gain": 0.36,
        "band": "air",
    },
    "bubble_soft": {
        "kind": "single",
        "slot": "micro_pop_soft",
        "fallback_slot": "bubble_pop",
        "align": "peak",
        "lead_ms": -10.0,
        "gain": 0.34,
        "band": "air",
    },
}

_SFX_PEAK_CACHE: dict[tuple[str, int], float] = {}
_SFX_MANIFEST_CACHE: dict[str, tuple[int, dict[str, dict[str, Any]]]] = {}


def _write_stereo_wav(path: Path, samples: np.ndarray, sample_rate: int = SAMPLE_RATE) -> None:
    """将 shape=(N, 2) 范围 [-1, 1] 的 float32 立体声数组写入 16-bit PCM WAV。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    clipped = np.clip(samples, -1.0, 1.0)
    pcm16 = (clipped * 32767.0).astype("<i2")
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm16.tobytes())


def _read_audio_stereo_f32(path: Path, target_sr: int = SAMPLE_RATE) -> np.ndarray:
    """读取任意本地音频文件并统一解码为 target_sr 双声道 float32 数组。"""
    if path.suffix.lower() == ".wav":
        with wave.open(str(path), "rb") as wf:
            ch = wf.getnchannels()
            sw = wf.getsampwidth()
            sr = wf.getframerate()
            n_frames = wf.getnframes()
            if sr == target_sr and sw == 2 and ch in (1, 2):
                raw = wf.readframes(n_frames)
                arr = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
                if ch == 1:
                    arr = np.column_stack([arr, arr])
                else:
                    arr = arr.reshape((-1, 2))
                return arr

    ffmpeg_bin, _ = resolve_ffmpeg_binaries()
    cmd = [
        ffmpeg_bin,
        "-v",
        "error",
        "-i",
        str(path),
        "-ac",
        "2",
        "-ar",
        str(target_sr),
        "-f",
        "f32le",
        "-",
    ]
    res = subprocess.run(cmd, capture_output=True, check=True)
    arr = np.frombuffer(res.stdout, dtype=np.float32)
    n = len(arr) // 2
    return arr[: n * 2].reshape((n, 2)).copy()


# =====================================================================
# 通用声学塑形工具（用于拟真物理建模微音效 & 人声避让 EQ）
# =====================================================================


def _pink_noise(rng: np.random.Generator, n: int) -> np.ndarray:
    """频域生成自然 1/f 粉红噪声（比白噪温润自然，适合空气/纸张/布料拟音）。"""
    white = rng.normal(0.0, 1.0, size=n)
    spec = np.fft.rfft(white)
    freqs = np.fft.rfftfreq(n, 1.0 / SAMPLE_RATE)
    scale = 1.0 / np.sqrt(np.maximum(freqs, 25.0))
    scale[0] = 0.0
    pink = np.fft.irfft(spec * scale, n=n)
    peak = float(np.max(np.abs(pink))) or 1.0
    return pink / peak


def _bandpass_fft(sig: np.ndarray, sr: int, center_hz: float, bw_hz: float) -> np.ndarray:
    n = len(sig)
    spec = np.fft.rfft(sig)
    freqs = np.fft.rfftfreq(n, 1.0 / sr)
    mask = np.exp(-0.5 * ((freqs - center_hz) / max(15.0, bw_hz)) ** 2)
    mask[0] = 0.0
    return np.fft.irfft(spec * mask, n=n)


def _lowpass_fft(sig: np.ndarray, sr: int, cutoff_hz: float, order: float = 2.0) -> np.ndarray:
    n = len(sig)
    spec = np.fft.rfft(sig)
    freqs = np.fft.rfftfreq(n, 1.0 / sr)
    gain = 1.0 / np.sqrt(1.0 + (freqs / max(60.0, cutoff_hz)) ** (2.0 * order))
    return np.fft.irfft(spec * gain, n=n)


def _add_early_room(stereo: np.ndarray, sr: int, mix: float = 0.14) -> np.ndarray:
    """施加柔和自然室内早反射（11ms/22ms/34ms），消除纯合成音的干瘪塑料感。"""
    n = len(stereo)
    pad_tail = int(0.06 * sr)
    buf = np.zeros((n + pad_tail, 2), dtype=np.float64)
    buf[:n] += stereo
    taps = [
        (int(0.011 * sr), 0.55, 0.35),
        (int(0.022 * sr), 0.30, 0.45),
        (int(0.034 * sr), 0.18, 0.22),
    ]
    wet = np.zeros_like(buf)
    for d, gl, gr in taps:
        if d < n + pad_tail:
            take = min(n, n + pad_tail - d)
            wet[d : d + take, 0] += stereo[:take, 0] * gl + stereo[:take, 1] * (gr * 0.35)
            wet[d : d + take, 1] += stereo[:take, 1] * gr + stereo[:take, 0] * (gl * 0.35)
    wet[:, 0] = _lowpass_fft(wet[:, 0], sr, 2800.0, order=1.5)
    wet[:, 1] = _lowpass_fft(wet[:, 1], sr, 2800.0, order=1.5)
    out = buf + wet * mix
    fade = min(len(out) // 4, int(0.018 * sr))
    if fade > 1:
        out[-fade:] *= np.linspace(1.0, 0.0, fade)[:, None]
    return out


def _calibrate_sfx(
    stereo: np.ndarray,
    sr: int = SAMPLE_RATE,
    target_rms: float = 0.18,
    max_peak: float = 0.72,
    lowpass_hz: float = 7200.0,
    room_mix: float = 0.12,
) -> np.ndarray:
    """按感知响度（活跃段 RMS）统一标定 SFX，加室内微反射与柔和高切，杜绝爆耳刺耳。"""
    out = stereo.astype(np.float64)
    if room_mix > 0.0:
        out = _add_early_room(out, sr, mix=room_mix)
    if lowpass_hz > 0.0:
        out[:, 0] = _lowpass_fft(out[:, 0], sr, lowpass_hz, order=1.8)
        out[:, 1] = _lowpass_fft(out[:, 1], sr, lowpass_hz, order=1.8)
    # 防爆音极短淡入淡出
    fi = min(len(out) // 6, int(0.002 * sr))
    fo = min(len(out) // 4, int(0.012 * sr))
    if fi > 1:
        out[:fi] *= np.linspace(0.0, 1.0, fi)[:, None]
    if fo > 1:
        out[-fo:] *= np.linspace(1.0, 0.0, fo)[:, None]

    # 按有效发声段 RMS 标定，再施加峰值天花板保护
    energy = np.mean(out * out, axis=1)
    peak_e = float(np.max(energy))
    active = energy[energy >= peak_e * 0.04] if peak_e > 1e-12 else energy
    cur_rms = float(np.sqrt(np.mean(active))) if len(active) > 0 else 1.0
    if cur_rms > 1e-6:
        out *= target_rms / cur_rms
    peak = float(np.max(np.abs(out))) or 1.0
    if peak > max_peak:
        out *= max_peak / peak
    return out.astype(np.float32)


# =====================================================================
# 5 套多情绪背景音乐合成器（保持风格识别度，柔化高频避免产生沙沙底噪感）
# =====================================================================


def _synth_bgm_groove_tech(sr: int = SAMPLE_RATE) -> np.ndarray:
    """合成 32 秒（120 BPM × 16 小节）弹性鼓点 + 切分贝斯 + 科技拨弦无缝循环 BGM。"""
    dur = 32.0
    n = int(round(dur * sr))
    bar_dur = 2.0
    sixteenth = 0.125

    chords = [
        (220.00, 261.63, 329.63, 392.00, 493.88),
        (174.61, 220.00, 261.63, 329.63, 392.00),
        (130.81, 196.00, 246.94, 293.66, 329.63),
        (196.00, 246.94, 293.66, 329.63, 440.00),
    ]
    bass_roots = [110.00, 87.31, 65.41, 98.00]

    left = np.zeros(n, dtype=np.float64)
    right = np.zeros(n, dtype=np.float64)
    rng = np.random.default_rng(4090)

    # 柔和带通打击沙槌池（限定在 3500~6500Hz，不再使用刺耳高频白噪）
    perc_noise = _bandpass_fft(_pink_noise(rng, n), sr, 4200.0, 1400.0)
    perc_noise /= float(np.max(np.abs(perc_noise))) or 1.0

    for bar_idx in range(16):
        chord = chords[bar_idx % 4]
        root = bass_roots[bar_idx % 4]
        i0 = int(bar_idx * bar_dur * sr)
        i1 = min(n, int((bar_idx + 1) * bar_dur * sr))
        tb = np.arange(i1 - i0, dtype=np.float64) / sr

        pad_env = np.minimum(1.0, tb / 0.06) * np.minimum(1.0, (bar_dur - tb) / 0.08)
        pad = (
            0.14 * np.sin(2.0 * np.pi * chord[0] * tb)
            + 0.11 * np.sin(2.0 * np.pi * chord[1] * tb)
            + 0.08 * np.sin(2.0 * np.pi * chord[2] * tb)
        ) * pad_env
        left[i0:i1] += pad * 0.96
        right[i0:i1] += pad * 1.04

        bass_pattern = [1, 0, 0, 1, 0, 0, 1, 0, 1, 0, 1, 0, 0, 1, 0, 1]
        for step, hit in enumerate(bass_pattern):
            if not hit:
                continue
            s0 = i0 + int(step * sixteenth * sr)
            s_len = min(n - s0, int(0.19 * sr))
            if s_len <= 0:
                continue
            tb_s = np.arange(s_len, dtype=np.float64) / sr
            f_b = root * (2.0 if step in (6, 10, 15) else 1.0)
            env_b = np.minimum(1.0, tb_s / 0.008) * np.exp(-13.0 * tb_s)
            note_b = 0.44 * env_b * (np.sin(2.0 * np.pi * f_b * tb_s) + 0.28 * np.sin(4.0 * np.pi * f_b * tb_s))
            left[s0 : s0 + s_len] += note_b
            right[s0 : s0 + s_len] += note_b

        arp_steps = [0, 3, 6, 8, 11, 14]
        arp_freqs = [chord[2], chord[3], chord[4], chord[1], chord[3], chord[4]]
        for idx_a, step in enumerate(arp_steps):
            a0 = i0 + int(step * sixteenth * sr)
            a_len = min(n - a0, int(0.28 * sr))
            if a_len <= 0:
                continue
            ta = np.arange(a_len, dtype=np.float64) / sr
            fa = arp_freqs[idx_a]
            env_a = np.minimum(1.0, ta / 0.006) * np.exp(-10.5 * ta)
            pluck = 0.16 * env_a * (np.sin(2.0 * np.pi * fa * ta) + 0.26 * np.sin(4.0 * np.pi * fa * ta))
            pan = 0.35 if idx_a % 2 == 0 else 0.65
            left[a0 : a0 + a_len] += pluck * (1.0 - pan) * 1.4
            right[a0 : a0 + a_len] += pluck * pan * 1.4

        for beat in range(4):
            k0 = i0 + int(beat * 0.5 * sr)
            k_len = min(n - k0, int(0.18 * sr))
            if k_len <= 0:
                continue
            tk = np.arange(k_len, dtype=np.float64) / sr
            kf = 52.0 + 145.0 * np.exp(-46.0 * tk)
            kph = 2.0 * np.pi * np.cumsum(kf) / sr
            kick = 0.52 * np.minimum(1.0, tk / 0.002) * np.exp(-17.0 * tk) * np.sin(kph)
            left[k0 : k0 + k_len] += kick
            right[k0 : k0 + k_len] += kick

        for beat in (1, 3):
            r0 = i0 + int(beat * 0.5 * sr)
            r_len = min(n - r0, int(0.09 * sr))
            if r_len <= 0:
                continue
            tr = np.arange(r_len, dtype=np.float64) / sr
            env_r = np.minimum(1.0, tr / 0.002) * np.exp(-40.0 * tr)
            snap_tone = 0.22 * env_r * (np.sin(2.0 * np.pi * 1450.0 * tr) + 0.4 * np.sin(2.0 * np.pi * 2100.0 * tr))
            snap_noise = 0.15 * np.exp(-52.0 * tr) * perc_noise[r0 : r0 + r_len]
            left[r0 : r0 + r_len] += (snap_tone + snap_noise) * 0.92
            right[r0 : r0 + r_len] += (snap_tone + snap_noise) * 1.08

        for step in range(16):
            h0 = i0 + int(step * sixteenth * sr)
            h_len = min(n - h0, int(0.030 * sr))
            if h_len <= 0:
                continue
            th = np.arange(h_len, dtype=np.float64) / sr
            accent = 0.065 if step % 4 == 2 else (0.04 if step % 2 == 0 else 0.02)
            sh = accent * np.exp(-95.0 * th) * perc_noise[h0 : h0 + h_len]
            if step % 2 == 0:
                left[h0 : h0 + h_len] += sh * 1.12
                right[h0 : h0 + h_len] += sh * 0.88
            else:
                left[h0 : h0 + h_len] += sh * 0.88
                right[h0 : h0 + h_len] += sh * 1.12

    stereo = np.column_stack([left, right])
    fade_n = int(0.012 * sr)
    ramp = np.linspace(0.0, 1.0, fade_n)[:, None]
    stereo[:fade_n] *= ramp
    stereo[-fade_n:] *= ramp[::-1]
    peak = float(np.max(np.abs(stereo))) or 1.0
    return (stereo * (0.78 / peak)).astype(np.float32)


def _synth_bgm_business_pulse(sr: int = SAMPLE_RATE) -> np.ndarray:
    """商业增长实战 112 BPM 律动 BGM：温暖大调电钢切分 + 弹性贝斯 + 干练现代鼓点。"""
    beat_dur = 60.0 / 112.0
    bar_dur = beat_dur * 4.0
    n_bars = 16
    dur = bar_dur * n_bars
    n = int(round(dur * sr))
    left = np.zeros(n, dtype=np.float64)
    right = np.zeros(n, dtype=np.float64)

    chords = [
        (261.63, 329.63, 392.00, 493.88, 587.33),
        (220.00, 261.63, 329.63, 392.00, 493.88),
        (174.61, 220.00, 261.63, 329.63, 392.00),
        (196.00, 246.94, 293.66, 329.63, 440.00),
    ]
    roots = [65.41, 55.00, 87.31, 98.00]
    rng = np.random.default_rng(112)
    clap_pool = _bandpass_fft(_pink_noise(rng, n), sr, 2400.0, 900.0)
    clap_pool /= float(np.max(np.abs(clap_pool))) or 1.0

    for b in range(n_bars):
        chord = chords[b % 4]
        root = roots[b % 4]
        i0 = int(round(b * bar_dur * sr))
        i1 = min(n, int(round((b + 1) * bar_dur * sr)))
        tb = np.arange(i1 - i0, dtype=np.float64) / sr

        pad_env = np.minimum(1.0, tb / 0.06) * np.minimum(1.0, (bar_dur - tb) / 0.08)
        pad = np.zeros_like(tb)
        for k, f in enumerate(chord[:4]):
            pad += (0.14 if k < 2 else 0.09) * np.sin(2.0 * np.pi * f * tb + k * 0.5)
        left[i0:i1] += pad * pad_env * 0.96
        right[i0:i1] += pad * pad_env * 1.04

        for s_idx, beat_pos in enumerate([0.0, 0.75, 1.5, 2.5, 3.25]):
            a0 = i0 + int(round(beat_pos * beat_dur * sr))
            a_len = min(n - a0, int(0.42 * sr))
            if a_len <= 0:
                continue
            ta = np.arange(a_len, dtype=np.float64) / sr
            f = chord[(s_idx + b) % len(chord)]
            env = np.minimum(1.0, ta / 0.008) * np.exp(-7.5 * ta)
            note = 0.22 * env * (np.sin(2.0 * np.pi * f * ta) + 0.20 * np.sin(4.0 * np.pi * f * ta))
            pan = 0.36 if s_idx % 2 == 0 else 0.64
            left[a0 : a0 + a_len] += note * (1.0 - pan) * 1.35
            right[a0 : a0 + a_len] += note * pan * 1.35

        for step in range(4):
            b0 = i0 + int(round(step * beat_dur * sr))
            b_len = min(n - b0, int(0.32 * sr))
            if b_len <= 0:
                continue
            ts = np.arange(b_len, dtype=np.float64) / sr
            f_bass = root * (1.5 if step == 3 else 1.0)
            env_b = np.minimum(1.0, ts / 0.01) * np.exp(-6.0 * ts)
            bass = 0.40 * env_b * (np.sin(2.0 * np.pi * f_bass * ts) + 0.32 * np.sin(4.0 * np.pi * f_bass * ts))
            left[b0 : b0 + b_len] += bass
            right[b0 : b0 + b_len] += bass

        for beat_k in (0, 2):
            k0 = i0 + int(round(beat_k * beat_dur * sr))
            k_len = min(n - k0, int(0.13 * sr))
            if k_len > 0:
                tk = np.arange(k_len, dtype=np.float64) / sr
                kf = 50.0 + 95.0 * np.exp(-42.0 * tk)
                kick = 0.36 * np.minimum(1.0, tk / 0.003) * np.exp(-22.0 * tk) * np.sin(2.0 * np.pi * np.cumsum(kf) / sr)
                left[k0 : k0 + k_len] += kick
                right[k0 : k0 + k_len] += kick
        for beat_c in (1, 3):
            c0 = i0 + int(round(beat_c * beat_dur * sr))
            c_len = min(n - c0, int(0.065 * sr))
            if c_len > 0:
                tc = np.arange(c_len, dtype=np.float64) / sr
                clap = 0.09 * np.minimum(1.0, tc / 0.002) * np.exp(-52.0 * tc) * clap_pool[c0 : c0 + c_len]
                left[c0 : c0 + c_len] += clap * 0.92
                right[c0 : c0 + c_len] += clap * 1.08

    stereo = np.column_stack([left, right])
    fade_n = int(0.012 * sr)
    ramp = np.linspace(0.0, 1.0, fade_n)[:, None]
    stereo[:fade_n] *= ramp
    stereo[-fade_n:] *= ramp[::-1]
    peak = float(np.max(np.abs(stereo))) or 1.0
    return (stereo * (0.74 / peak)).astype(np.float32)


def _synth_bgm_warm_story(sr: int = SAMPLE_RATE) -> np.ndarray:
    """温情走心故事 84 BPM 氛围 BGM：柔和电钢琴分解和弦 + 温暖弦乐 Pad，零强鼓点。"""
    beat_dur = 60.0 / 84.0
    bar_dur = beat_dur * 4.0
    n_bars = 8
    dur = bar_dur * n_bars
    n = int(round(dur * sr))
    left = np.zeros(n, dtype=np.float64)
    right = np.zeros(n, dtype=np.float64)

    chords = [
        (174.61, 220.00, 261.63, 329.63, 440.00),
        (196.00, 246.94, 293.66, 329.63, 440.00),
        (164.81, 196.00, 246.94, 293.66, 392.00),
        (220.00, 261.63, 329.63, 392.00, 523.25),
    ]
    for b in range(n_bars):
        chord = chords[b % 4]
        i0 = int(round(b * bar_dur * sr))
        i1 = min(n, int(round((b + 1) * bar_dur * sr)))
        tb = np.arange(i1 - i0, dtype=np.float64) / sr
        env_p = np.minimum(1.0, tb / 0.25) * np.minimum(1.0, (bar_dur - tb) / 0.28)
        pad = np.zeros_like(tb)
        for k, f in enumerate(chord[:4]):
            pad += (0.18 if k < 2 else 0.11) * np.sin(2.0 * np.pi * f * tb + k * 0.6)
            pad += 0.03 * np.sin(2.0 * np.pi * (f * 2.0) * tb)
        left[i0:i1] += pad * env_p * (1.0 + 0.05 * np.sin(2.0 * np.pi * 0.3 * tb))
        right[i0:i1] += pad * env_p * (1.0 - 0.05 * np.sin(2.0 * np.pi * 0.3 * tb))

        pattern = [0, 2, 3, 4, 2, 3, 4, 3]
        for step, c_idx in enumerate(pattern):
            a0 = i0 + int(round(step * beat_dur * 0.5 * sr))
            a_len = min(n - a0, int(0.85 * sr))
            if a_len <= 0:
                continue
            ta = np.arange(a_len, dtype=np.float64) / sr
            f = chord[c_idx]
            env_n = np.minimum(1.0, ta / 0.015) * np.exp(-3.4 * ta)
            piano = 0.20 * env_n * (np.sin(2.0 * np.pi * f * ta) + 0.16 * np.sin(4.0 * np.pi * f * ta))
            pan = 0.38 + 0.24 * (c_idx / 4.0)
            left[a0 : a0 + a_len] += piano * (1.0 - pan) * 1.4
            right[a0 : a0 + a_len] += piano * pan * 1.4

    stereo = np.column_stack([left, right])
    fade_n = int(0.02 * sr)
    ramp = np.linspace(0.0, 1.0, fade_n)[:, None]
    stereo[:fade_n] *= ramp
    stereo[-fade_n:] *= ramp[::-1]
    peak = float(np.max(np.abs(stereo))) or 1.0
    return (stereo * (0.72 / peak)).astype(np.float32)


def _synth_bgm_cinematic_epic(sr: int = SAMPLE_RATE) -> np.ndarray:
    """史诗商业高潮 108 BPM 暗金 BGM：深沉低音脉动 + 五度史诗弦乐铺底 + 柔和定音鼓脉冲。"""
    beat_dur = 60.0 / 108.0
    bar_dur = beat_dur * 4.0
    n_bars = 16
    dur = bar_dur * n_bars
    n = int(round(dur * sr))
    left = np.zeros(n, dtype=np.float64)
    right = np.zeros(n, dtype=np.float64)

    chords = [
        (146.83, 220.00, 293.66, 349.23, 440.00),
        (116.54, 174.61, 233.08, 293.66, 349.23),
        (174.61, 261.63, 349.23, 440.00, 523.25),
        (130.81, 196.00, 261.63, 329.63, 392.00),
    ]
    roots = [73.42, 58.27, 87.31, 65.41]
    rng = np.random.default_rng(108)
    snare_pool = _bandpass_fft(_pink_noise(rng, n), sr, 1800.0, 700.0)
    snare_pool /= float(np.max(np.abs(snare_pool))) or 1.0

    for b in range(n_bars):
        chord = chords[b % 4]
        root = roots[b % 4]
        i0 = int(round(b * bar_dur * sr))
        i1 = min(n, int(round((b + 1) * bar_dur * sr)))
        tb = np.arange(i1 - i0, dtype=np.float64) / sr

        env_s = np.minimum(1.0, tb / 0.14) * np.minimum(1.0, (bar_dur - tb) / 0.16)
        str_l = np.zeros_like(tb)
        str_r = np.zeros_like(tb)
        for k, f in enumerate(chord):
            w = 0.16 if k < 3 else 0.10
            str_l += w * (np.sin(2.0 * np.pi * f * tb) + 0.28 * np.sin(2.0 * np.pi * (f * 1.003) * tb))
            str_r += w * (np.sin(2.0 * np.pi * (f * 0.997) * tb) + 0.28 * np.sin(2.0 * np.pi * f * tb))
        left[i0:i1] += str_l * env_s
        right[i0:i1] += str_r * env_s

        for step in range(8):
            p0 = i0 + int(round(step * beat_dur * 0.5 * sr))
            p_len = min(n - p0, int(0.24 * sr))
            if p_len <= 0:
                continue
            tp = np.arange(p_len, dtype=np.float64) / sr
            accent = 1.2 if step in (0, 4) else 0.72
            env_p = np.minimum(1.0, tp / 0.008) * np.exp(-9.0 * tp)
            pulse = 0.38 * accent * env_p * (
                np.sin(2.0 * np.pi * root * tp) + 0.40 * np.sin(4.0 * np.pi * root * tp)
            )
            left[p0 : p0 + p_len] += pulse
            right[p0 : p0 + p_len] += pulse

        k_len = min(n - i0, int(0.26 * sr))
        if k_len > 0:
            tk = np.arange(k_len, dtype=np.float64) / sr
            kf = 42.0 + 75.0 * np.exp(-28.0 * tk)
            boom = 0.52 * np.minimum(1.0, tk / 0.005) * np.exp(-10.5 * tk) * np.sin(2.0 * np.pi * np.cumsum(kf) / sr)
            left[i0 : i0 + k_len] += boom
            right[i0 : i0 + k_len] += boom

        if b % 2 == 0:
            h_len = min(n - i0, int(0.9 * sr))
            th = np.arange(h_len, dtype=np.float64) / sr
            chime = 0.10 * np.minimum(1.0, th / 0.01) * np.exp(-4.0 * th) * np.sin(2.0 * np.pi * chord[4] * 2.0 * th)
            left[i0 : i0 + h_len] += chime * 0.85
            right[i0 : i0 + h_len] += chime * 1.15

        s0 = i0 + int(round(3.5 * beat_dur * sr))
        s_len = min(n - s0, int(0.075 * sr))
        if s_len > 0:
            ts = np.arange(s_len, dtype=np.float64) / sr
            sn = 0.07 * np.exp(-40.0 * ts) * snare_pool[s0 : s0 + s_len]
            left[s0 : s0 + s_len] += sn
            right[s0 : s0 + s_len] += sn

    stereo = np.column_stack([left, right])
    fade_n = int(0.015 * sr)
    ramp = np.linspace(0.0, 1.0, fade_n)[:, None]
    stereo[:fade_n] *= ramp
    stereo[-fade_n:] *= ramp[::-1]
    peak = float(np.max(np.abs(stereo))) or 1.0
    return (stereo * (0.76 / peak)).astype(np.float32)


def _synth_bgm_clean_minimal(sr: int = SAMPLE_RATE) -> np.ndarray:
    """极简知性科普 104 BPM 轻快拨弦 BGM。"""
    beat_dur = 60.0 / 104.0
    bar_dur = beat_dur * 4.0
    n_bars = 8
    dur = bar_dur * n_bars
    n = int(round(dur * sr))
    left = np.zeros(n, dtype=np.float64)
    right = np.zeros(n, dtype=np.float64)

    chords = [
        (261.63, 329.63, 392.00, 523.25),
        (293.66, 349.23, 440.00, 587.33),
        (246.94, 293.66, 392.00, 493.88),
        (220.00, 261.63, 329.63, 440.00),
    ]
    for b in range(n_bars):
        chord = chords[b % 4]
        i0 = int(round(b * bar_dur * sr))
        for step in range(8):
            a0 = i0 + int(round(step * beat_dur * 0.5 * sr))
            a_len = min(n - a0, int(0.28 * sr))
            if a_len <= 0:
                continue
            ta = np.arange(a_len, dtype=np.float64) / sr
            f = chord[step % 4]
            env = np.minimum(1.0, ta / 0.004) * np.exp(-12.0 * ta)
            pluck = 0.28 * env * (np.sin(2.0 * np.pi * f * ta) + 0.14 * np.sin(6.0 * np.pi * f * ta))
            pan = 0.35 if step % 2 == 0 else 0.65
            left[a0 : a0 + a_len] += pluck * (1.0 - pan) * 1.4
            right[a0 : a0 + a_len] += pluck * pan * 1.4
    stereo = np.column_stack([left, right])
    peak = float(np.max(np.abs(stereo))) or 1.0
    return (stereo * (0.70 / peak)).astype(np.float32)


def _synth_bgm_indie_vibe(sr: int = SAMPLE_RATE) -> np.ndarray:
    """120 BPM 轻盈科技独立电子回退曲（带高频空气感，优先被 custom 真实曲目覆盖）。"""
    return _synth_bgm_groove_tech(sr)


def _synth_bgm_phonk_showreel(sr: int = SAMPLE_RATE) -> np.ndarray:
    """128 BPM 展示高燃电子回退曲（优先被 custom 真实曲目覆盖）。"""
    return _synth_bgm_cinematic_epic(sr)


def _synth_bgm_nudisco_ui(sr: int = SAMPLE_RATE) -> np.ndarray:
    """120 BPM 律动 UI 演示回退曲（优先被 custom 真实曲目覆盖）。"""
    return _synth_bgm_business_pulse(sr)


def _synth_micro_pop_soft(sr: int = SAMPLE_RATE) -> np.ndarray:
    """0.065s 极轻阻尼木质微弹（适合 5 字逐个弹出与胶囊级联，避开人声核心中频）。"""
    dur = 0.065
    n = int(round(dur * sr))
    t = np.arange(n, dtype=np.float64) / sr
    rng = np.random.default_rng(701)
    f_sweep = 420.0 + 180.0 * np.exp(-90.0 * t)
    body = np.sin(2.0 * np.pi * f_sweep * t) * np.exp(-62.0 * t)
    click = _bandpass_fft(_pink_noise(rng, n), sr, 4200.0, 900.0) * np.exp(-180.0 * t) * 0.45
    attack = np.minimum(1.0, t / 0.002)
    sig = attack * (0.75 * body + click)
    # 轻微立体声展开（Haas 2.5ms）
    shift = max(1, int(0.0025 * sr))
    r_ch = np.pad(sig[:-shift], (shift, 0))
    return _calibrate_sfx(np.column_stack([sig, r_ch]), sr, target_rms=0.14, max_peak=0.52, lowpass_hz=6800.0, room_mix=0.08)


def _synth_card_snap_crisp(sr: int = SAMPLE_RATE) -> np.ndarray:
    """0.09s 3D 翻牌清脆纸塑扣合（主能 3.5–5.5 kHz + 极短低频触感，避开人声中频）。"""
    dur = 0.09
    n = int(round(dur * sr))
    t = np.arange(n, dtype=np.float64) / sr
    rng = np.random.default_rng(702)
    snap_hi = _bandpass_fft(_pink_noise(rng, n), sr, 4300.0, 1100.0) * np.exp(-95.0 * t)
    flick_mid = _bandpass_fft(_pink_noise(rng, n), sr, 1800.0, 450.0) * np.exp(-130.0 * t) * 0.28
    thump = np.sin(2.0 * np.pi * 160.0 * t) * np.exp(-85.0 * t) * 0.35
    attack = np.minimum(1.0, t / 0.0015)
    l = attack * (snap_hi + flick_mid + thump)
    r = attack * (_bandpass_fft(_pink_noise(rng, n), sr, 4500.0, 1100.0) * np.exp(-92.0 * t) + flick_mid * 0.9 + thump)
    return _calibrate_sfx(np.column_stack([l, r]), sr, target_rms=0.16, max_peak=0.60, lowpass_hz=7400.0, room_mix=0.10)


def _synth_air_slide_soft(sr: int = SAMPLE_RATE) -> np.ndarray:
    """0.36s 宽立体声丝滑空气侧滑（主能 300–2200Hz，中频轻挖，平滑钟形包络，峰值居中）。"""
    dur = 0.36
    n = int(round(dur * sr))
    t = np.arange(n, dtype=np.float64) / sr
    rng = np.random.default_rng(703)
    env = np.sin(np.pi * (t / dur)) ** 1.65
    # 双独立粉红噪声通道构建自然宽立体声空气感
    n_l = _pink_noise(rng, n)
    n_r = _pink_noise(rng, n)
    air_l = _bandpass_fft(n_l, sr, 920.0, 620.0) + 0.35 * _bandpass_fft(n_l, sr, 2400.0, 800.0)
    air_r = _bandpass_fft(n_r, sr, 980.0, 640.0) + 0.35 * _bandpass_fft(n_r, sr, 2600.0, 820.0)
    # 左右微扫像，增强横移空间感
    pan_l = np.linspace(1.12, 0.88, n)
    pan_r = np.linspace(0.88, 1.12, n)
    l = env * air_l * pan_l
    r = env * air_r * pan_r
    return _calibrate_sfx(np.column_stack([l, r]), sr, target_rms=0.16, max_peak=0.58, lowpass_hz=3200.0, room_mix=0.16)


# =====================================================================
# 17 类物理材质拟真微音效合成器（v3：告别塑料正弦电子音，音色高度差异化）
# =====================================================================


def _synth_wood_tap(sr: int = SAMPLE_RATE) -> np.ndarray:
    """0.15s 温润阻尼马林巴木敲（有机高级触感，替代廉价塑料弹出音）。"""
    dur = 0.15
    n = int(round(dur * sr))
    t = np.arange(n, dtype=np.float64) / sr
    rng = np.random.default_rng(301)

    # 软木槌瞬态冲击（极短 3ms）
    mallet = _bandpass_fft(_pink_noise(rng, n), sr, 1350.0, 520.0) * np.exp(-260.0 * t)
    # 马林巴木条真实非整数泛音比 (1 : 3.92 : 9.2)
    f0 = 329.63
    body = (
        0.78 * np.sin(2.0 * np.pi * f0 * t) * np.exp(-26.0 * t)
        + 0.22 * np.sin(2.0 * np.pi * (f0 * 3.92) * t) * np.exp(-72.0 * t)
        + 0.06 * np.sin(2.0 * np.pi * (f0 * 9.2) * t) * np.exp(-150.0 * t)
    )
    attack = np.minimum(1.0, t / 0.0025)
    mono = attack * (body + 0.32 * mallet)
    stereo = np.column_stack([mono * 0.96, mono * 1.04])
    return _calibrate_sfx(stereo, sr, target_rms=0.17, max_peak=0.64, lowpass_hz=4200.0, room_mix=0.16)


def _synth_soft_thud(sr: int = SAMPLE_RATE) -> np.ndarray:
    """0.22s 低沉温厚毡槌落定（适合暗色观点卡、实景图定格，完全避开人声中高频）。"""
    dur = 0.22
    n = int(round(dur * sr))
    t = np.arange(n, dtype=np.float64) / sr
    rng = np.random.default_rng(302)

    f = 96.0 * np.exp(-18.0 * t) + 46.0
    sub = np.sin(2.0 * np.pi * np.cumsum(f) / sr) * np.minimum(1.0, t / 0.005) * np.exp(-15.0 * t)
    felt = _bandpass_fft(_pink_noise(rng, n), sr, 340.0, 180.0) * np.exp(-42.0 * t)
    mono = 0.85 * sub + 0.35 * felt
    stereo = np.column_stack([mono, mono * 0.97])
    return _calibrate_sfx(stereo, sr, target_rms=0.20, max_peak=0.68, lowpass_hz=1800.0, room_mix=0.14)


def _synth_pop_card(sr: int = SAMPLE_RATE) -> np.ndarray:
    """0.13s 柔和软硅胶气泡轻弹（温和低通，彻底去除尖锐电子啸叫）。"""
    dur = 0.13
    n = int(round(dur * sr))
    t = np.arange(n, dtype=np.float64) / sr
    rng = np.random.default_rng(303)

    f = 225.0 + 215.0 * (1.0 - np.exp(-34.0 * t))
    ph = 2.0 * np.pi * np.cumsum(f) / sr
    env = np.minimum(1.0, t / 0.004) * np.exp(-30.0 * t)
    air_puff = _bandpass_fft(_pink_noise(rng, n), sr, 880.0, 380.0) * np.exp(-70.0 * t)
    mono = env * (0.82 * np.sin(ph) + 0.16 * np.sin(2.0 * ph)) + 0.20 * air_puff
    stereo = np.column_stack([mono * 1.02, mono * 0.96])
    return _calibrate_sfx(stereo, sr, target_rms=0.16, max_peak=0.60, lowpass_hz=2600.0, room_mix=0.14)


def _synth_whoosh_cut(sr: int = SAMPLE_RATE) -> np.ndarray:
    """0.30s 丝滑低通空气拂过（宽带粉红气流共振峰滑移，温柔不嘶哑）。"""
    dur = 0.30
    n = int(round(dur * sr))
    t = np.arange(n, dtype=np.float64) / sr
    rng = np.random.default_rng(304)

    pink = _pink_noise(rng, n)
    low_band = _bandpass_fft(pink, sr, 280.0, 140.0)
    mid_band = _bandpass_fft(pink, sr, 680.0, 290.0)
    hi_band = _bandpass_fft(pink, sr, 1350.0, 420.0)

    u = t / dur
    env_all = (np.sin(np.pi * u) ** 1.5)
    # 气流频心从低→中→低丝滑滑过
    w_mid = np.sin(np.pi * u) ** 2.0
    w_hi = np.exp(-0.5 * ((u - 0.45) / 0.18) ** 2)
    air = (0.55 * low_band + 0.65 * mid_band * w_mid + 0.32 * hi_band * w_hi) * env_all
    warm = 0.16 * np.sin(2.0 * np.pi * np.cumsum(115.0 + 75.0 * np.sin(np.pi * u)) / sr) * env_all
    mono = air + warm
    pan_l = np.linspace(0.64, 0.38, n)
    stereo = np.column_stack([mono * pan_l * 1.4, mono * (1.0 - pan_l) * 1.4])
    return _calibrate_sfx(stereo, sr, target_rms=0.17, max_peak=0.62, lowpass_hz=2800.0, room_mix=0.15)


def _synth_swoosh_reverse(sr: int = SAMPLE_RATE) -> np.ndarray:
    """0.34s 轻盈反向吸气推镜过渡（适合切入实拍 B-roll 或揭晓大画面）。"""
    dur = 0.34
    n = int(round(dur * sr))
    t = np.arange(n, dtype=np.float64) / sr
    rng = np.random.default_rng(305)

    pink = _pink_noise(rng, n)
    b1 = _bandpass_fft(pink, sr, 360.0, 180.0)
    b2 = _bandpass_fft(pink, sr, 980.0, 380.0)
    u = np.clip(t / 0.28, 0.0, 1.0)
    in_env = np.where(t < 0.28, u ** 2.2, np.exp(-55.0 * np.maximum(0.0, t - 0.28)))
    # 0.27s 柔和收口空气顿点
    td = np.maximum(0.0, t - 0.265)
    thump = (t >= 0.265).astype(np.float64) * 0.42 * np.sin(2.0 * np.pi * 88.0 * td) * np.exp(-32.0 * td)
    mono = in_env * (0.55 * b1 + 0.55 * b2 * u) + thump
    pan_l = np.linspace(0.42, 0.60, n)
    stereo = np.column_stack([mono * pan_l * 1.4, mono * (1.0 - pan_l) * 1.4])
    return _calibrate_sfx(stereo, sr, target_rms=0.16, max_peak=0.60, lowpass_hz=3200.0, room_mix=0.16)


def _synth_paper_rustle(sr: int = SAMPLE_RATE) -> np.ndarray:
    """0.34s 真实纸张翻页展开声（多颗粒纤维摩擦，温情信件与报表证据专用）。"""
    dur = 0.34
    n = int(round(dur * sr))
    t = np.arange(n, dtype=np.float64) / sr
    rng = np.random.default_rng(306)

    pink = _pink_noise(rng, n)
    fiber_lo = _bandpass_fft(pink, sr, 950.0, 420.0)
    fiber_hi = _bandpass_fft(pink, sr, 2650.0, 880.0)
    # 3 个自然错落的纸张折弯波包
    e1 = np.exp(-0.5 * ((t - 0.08) / 0.045) ** 2)
    e2 = 0.85 * np.exp(-0.5 * ((t - 0.17) / 0.055) ** 2)
    e3 = 0.55 * np.exp(-0.5 * ((t - 0.25) / 0.042) ** 2)
    env = (e1 + e2 + e3) * np.minimum(1.0, t / 0.015) * np.minimum(1.0, (dur - t) / 0.04)
    mono = env * (0.62 * fiber_lo + 0.48 * fiber_hi)
    stereo = np.column_stack([mono * np.linspace(0.68, 0.36, n), mono * np.linspace(0.36, 0.68, n)])
    return _calibrate_sfx(stereo, sr, target_rms=0.16, max_peak=0.58, lowpass_hz=5200.0, room_mix=0.14)


def _synth_camera_shutter(sr: int = SAMPLE_RATE) -> np.ndarray:
    """0.20s 三段式拟真单反反光板+机械快门帘幕声（拍照/出图瞬间专用）。"""
    dur = 0.20
    n = int(round(dur * sr))
    t = np.arange(n, dtype=np.float64) / sr
    rng = np.random.default_rng(307)

    pink = _pink_noise(rng, n)
    mech_hi = _bandpass_fft(pink, sr, 2750.0, 950.0)
    mech_mid = _bandpass_fft(pink, sr, 1250.0, 480.0)

    # 1) 镜箱微闷震 (0ms)
    mirror_up = 0.45 * np.sin(2.0 * np.pi * 170.0 * t) * np.exp(-85.0 * t)
    # 2) 前帘开启 (12ms)
    t1 = np.maximum(0.0, t - 0.012)
    curtain1 = (t >= 0.012).astype(np.float64) * np.exp(-110.0 * t1) * (0.75 * mech_hi + 0.50 * mech_mid)
    # 3) 后帘闭合+反光板回落 (68ms)
    t2 = np.maximum(0.0, t - 0.068)
    curtain2 = (t >= 0.068).astype(np.float64) * (
        np.exp(-85.0 * t2) * (0.65 * mech_mid + 0.55 * mech_hi)
        + 0.32 * np.sin(2.0 * np.pi * 210.0 * t2) * np.exp(-65.0 * t2)
    )
    mono = mirror_up + curtain1 + curtain2
    stereo = np.column_stack([mono * 1.0, mono * 0.94])
    return _calibrate_sfx(stereo, sr, target_rms=0.18, max_peak=0.68, lowpass_hz=6200.0, room_mix=0.14)


def _synth_ui_click(sr: int = SAMPLE_RATE) -> np.ndarray:
    """0.06s 精细阻尼机械微动开关点击（软件/网页真实点击，极短不吵闹）。"""
    dur = 0.06
    n = int(round(dur * sr))
    t = np.arange(n, dtype=np.float64) / sr
    rng = np.random.default_rng(308)

    shell = _bandpass_fft(_pink_noise(rng, n), sr, 2100.0, 750.0)
    c1 = np.exp(-210.0 * t) * (0.65 * shell + 0.35 * np.sin(2.0 * np.pi * 1550.0 * t))
    t2 = np.maximum(0.0, t - 0.016)
    c2 = (t >= 0.016).astype(np.float64) * 0.45 * np.exp(-190.0 * t2) * (
        0.55 * shell + 0.45 * np.sin(2.0 * np.pi * 1180.0 * t2)
    )
    mono = c1 + c2
    stereo = np.column_stack([mono, mono * 0.95])
    return _calibrate_sfx(stereo, sr, target_rms=0.15, max_peak=0.58, lowpass_hz=4800.0, room_mix=0.10)


def _synth_tick_roll(sr: int = SAMPLE_RATE) -> np.ndarray:
    """0.055s 瑞士机械拨盘/棘轮阻尼轻哒（数字滚动/列表步进专用，细腻不刺耳）。"""
    dur = 0.055
    n = int(round(dur * sr))
    t = np.arange(n, dtype=np.float64) / sr
    rng = np.random.default_rng(309)

    ratchet = _bandpass_fft(_pink_noise(rng, n), sr, 1850.0, 620.0) * np.exp(-230.0 * t)
    body = 0.65 * np.sin(2.0 * np.pi * 880.0 * t) * np.exp(-120.0 * t) + 0.25 * np.sin(2.0 * np.pi * 1760.0 * t) * np.exp(-180.0 * t)
    mono = np.minimum(1.0, t / 0.001) * (body + 0.55 * ratchet)
    stereo = np.column_stack([mono * 0.96, mono])
    return _calibrate_sfx(stereo, sr, target_rms=0.14, max_peak=0.54, lowpass_hz=4200.0, room_mix=0.10)


def _synth_msg_pop(sr: int = SAMPLE_RATE) -> np.ndarray:
    """0.12s 清润柔和玻璃水滴气泡（聊天消息弹出专用）。"""
    dur = 0.12
    n = int(round(dur * sr))
    t = np.arange(n, dtype=np.float64) / sr

    f = 410.0 + 270.0 * (1.0 - np.exp(-42.0 * t))
    ph = 2.0 * np.pi * np.cumsum(f) / sr
    env = np.minimum(1.0, t / 0.003) * np.exp(-32.0 * t)
    mono = env * (0.86 * np.sin(ph) + 0.14 * np.sin(2.0 * ph) * np.exp(-45.0 * t))
    stereo = np.column_stack([mono * 0.94, mono * 1.04])
    return _calibrate_sfx(stereo, sr, target_rms=0.16, max_peak=0.58, lowpass_hz=3000.0, room_mix=0.14)


def _synth_bumper_hit(sr: int = SAMPLE_RATE) -> np.ndarray:
    """0.58s 电影低频胸腔 Sub 沉落 + 柔和空气暗涌（大章扉页专用，沉稳不遮人声）。"""
    dur = 0.58
    n = int(round(dur * sr))
    t = np.arange(n, dtype=np.float64) / sr
    rng = np.random.default_rng(310)

    sub_f = 84.0 * np.exp(-8.5 * t) + 39.0
    sub = np.sin(2.0 * np.pi * np.cumsum(sub_f) / sr) * np.minimum(1.0, t / 0.008) * np.exp(-4.8 * t)
    air = _bandpass_fft(_pink_noise(rng, n), sr, 420.0, 220.0) * np.minimum(1.0, t / 0.025) * np.exp(-7.0 * t)
    warm_chord = 0.16 * np.exp(-6.5 * t) * (
        np.sin(2.0 * np.pi * 220.0 * t) + 0.6 * np.sin(2.0 * np.pi * 329.63 * t)
    )
    l = 0.78 * sub + 0.36 * air + warm_chord
    r = 0.78 * sub + 0.36 * np.roll(air, 140) + warm_chord * 0.92
    stereo = np.column_stack([l, r])
    return _calibrate_sfx(stereo, sr, target_rms=0.22, max_peak=0.72, lowpass_hz=2200.0, room_mix=0.16)


def _synth_strike_slash(sr: int = SAMPLE_RATE) -> np.ndarray:
    """0.25s 干脆粉笔/毛笔疾扫 + 低中频顿点（打破旧观念红线划除专用，去掉刺耳白噪）。"""
    dur = 0.25
    n = int(round(dur * sr))
    t = np.arange(n, dtype=np.float64) / sr
    rng = np.random.default_rng(311)

    pink = _pink_noise(rng, n)
    brush = _bandpass_fft(pink, sr, 1050.0, 480.0) * (np.sin(np.pi * np.clip(t / 0.19, 0.0, 1.0)) ** 1.3) * np.exp(-8.5 * t)
    # 低中频利落落笔顿点
    t_hit = np.maximum(0.0, t - 0.04)
    hit_f = 240.0 * np.exp(-25.0 * t_hit) + 95.0
    thump = (t >= 0.04).astype(np.float64) * 0.68 * np.sin(2.0 * np.pi * np.cumsum(hit_f) / sr) * np.exp(-22.0 * t_hit)
    mono = 0.65 * brush + thump
    pan_l = np.linspace(0.74, 0.30, n)
    stereo = np.column_stack([mono * pan_l * 1.35, mono * (1.0 - pan_l) * 1.35])
    return _calibrate_sfx(stereo, sr, target_rms=0.19, max_peak=0.66, lowpass_hz=3200.0, room_mix=0.12)


def _synth_riser_hit(sr: int = SAMPLE_RATE) -> np.ndarray:
    """0.78s 柔和能量推升 + 温暖深沉低音落点（切入高潮/大结论专用）。"""
    dur = 0.78
    n = int(round(dur * sr))
    t = np.arange(n, dtype=np.float64) / sr
    split = 0.42
    rng = np.random.default_rng(312)

    air = _bandpass_fft(_pink_noise(rng, n), sr, 620.0, 320.0)
    rise_mask = (t < split).astype(np.float64)
    u = np.clip(t / split, 0.0, 1.0)
    rise_f = 110.0 + 250.0 * (u ** 2)
    riser = rise_mask * (u ** 1.9) * (0.55 * air + 0.40 * np.sin(2.0 * np.pi * np.cumsum(rise_f) / sr))

    th = np.maximum(0.0, t - split)
    hit_mask = (t >= split).astype(np.float64)
    hf = 44.0 + 96.0 * np.exp(-22.0 * th)
    hit = hit_mask * np.exp(-7.5 * th) * (0.90 * np.sin(2.0 * np.pi * np.cumsum(hf) / sr) + 0.25 * air * np.exp(-14.0 * th))

    mono = riser * 0.68 + hit
    stereo = np.column_stack([mono * 0.98, mono * 1.02])
    return _calibrate_sfx(stereo, sr, target_rms=0.20, max_peak=0.70, lowpass_hz=2600.0, room_mix=0.18)


def _synth_highlight_chime(sr: int = SAMPLE_RATE) -> np.ndarray:
    """0.56s 温暖 Rhodes 电钢五度柔音定格（核心结论点睛，彻底告别刺耳闹钟铃）。"""
    dur = 0.56
    n = int(round(dur * sr))
    t = np.arange(n, dtype=np.float64) / sr

    e1 = np.minimum(1.0, t / 0.010) * np.exp(-6.2 * t)
    t2 = np.maximum(0.0, t - 0.055)
    e2 = (t >= 0.055).astype(np.float64) * np.minimum(1.0, t2 / 0.010) * np.exp(-5.4 * t2)
    # 温暖 A4 (440Hz) + E5 (659.25Hz)，温柔二次泛音快速衰减
    s1 = e1 * (0.82 * np.sin(2.0 * np.pi * 440.0 * t) + 0.18 * np.sin(2.0 * np.pi * 880.0 * t) * np.exp(-12.0 * t))
    s2 = e2 * (0.82 * np.sin(2.0 * np.pi * 659.25 * t2) + 0.18 * np.sin(2.0 * np.pi * 1318.5 * t2) * np.exp(-12.0 * t2))
    stereo = np.column_stack([s1 + 0.78 * s2, 0.78 * s1 + s2])
    return _calibrate_sfx(stereo, sr, target_rms=0.16, max_peak=0.60, lowpass_hz=3200.0, room_mix=0.22)


def _synth_cash_chime(sr: int = SAMPLE_RATE) -> np.ndarray:
    """0.48s 清透柔和双音铜铃（商业成交/核心业绩落定专用）。"""
    dur = 0.48
    n = int(round(dur * sr))
    t = np.arange(n, dtype=np.float64) / sr

    e1 = np.minimum(1.0, t / 0.006) * np.exp(-9.0 * t)
    t2 = np.maximum(0.0, t - 0.072)
    e2 = (t >= 0.072).astype(np.float64) * np.minimum(1.0, t2 / 0.006) * np.exp(-6.5 * t2)
    # 温润 C5 (523.25Hz) -> G5 (783.99Hz)
    s1 = e1 * (0.80 * np.sin(2.0 * np.pi * 523.25 * t) + 0.20 * np.sin(2.0 * np.pi * 1046.5 * t) * np.exp(-18.0 * t))
    s2 = e2 * (0.80 * np.sin(2.0 * np.pi * 783.99 * t2) + 0.20 * np.sin(2.0 * np.pi * 1568.0 * t2) * np.exp(-16.0 * t2))
    stereo = np.column_stack([s1 + 0.85 * s2, 0.85 * s1 + s2])
    return _calibrate_sfx(stereo, sr, target_rms=0.16, max_peak=0.60, lowpass_hz=3800.0, room_mix=0.20)


def _synth_scan_ping(sr: int = SAMPLE_RATE) -> np.ndarray:
    """0.34s 低韵全息科技脉冲（软件扫描/体态分析专用，温和不刺耳）。"""
    dur = 0.34
    n = int(round(dur * sr))
    t = np.arange(n, dtype=np.float64) / sr

    env = np.minimum(1.0, t / 0.015) * np.exp(-9.5 * t)
    f = 392.0 + 195.0 * (1.0 - np.exp(-16.0 * t))
    ph = 2.0 * np.pi * np.cumsum(f) / sr
    s = env * (0.75 * np.sin(ph) + 0.25 * np.sin(2.0 * ph) * np.exp(-15.0 * t))
    stereo = np.column_stack([s * 1.04, s * 0.92])
    return _calibrate_sfx(stereo, sr, target_rms=0.15, max_peak=0.56, lowpass_hz=3000.0, room_mix=0.20)


def _synth_warm_swell(sr: int = SAMPLE_RATE) -> np.ndarray:
    """0.65s 温情暖弦轻托（走心故事、鼓励信、情感升华专用）。"""
    dur = 0.65
    n = int(round(dur * sr))
    t = np.arange(n, dtype=np.float64) / sr

    u = t / dur
    env = (np.sin(np.pi * u) ** 1.6)
    # Fmaj7 温润低中频和声呼吸
    l = env * (
        0.45 * np.sin(2.0 * np.pi * 174.61 * t)
        + 0.35 * np.sin(2.0 * np.pi * 261.63 * t)
        + 0.25 * np.sin(2.0 * np.pi * 329.63 * t)
    )
    r = env * (
        0.45 * np.sin(2.0 * np.pi * 175.1 * t)
        + 0.35 * np.sin(2.0 * np.pi * 261.1 * t)
        + 0.25 * np.sin(2.0 * np.pi * 330.3 * t)
    )
    stereo = np.column_stack([l, r])
    return _calibrate_sfx(stereo, sr, target_rms=0.15, max_peak=0.52, lowpass_hz=1600.0, room_mix=0.24)


def _synth_keyboard_burst(sr: int = SAMPLE_RATE) -> np.ndarray:
    dur = 0.34
    n = int(round(dur * sr))
    rng = np.random.default_rng(301)
    l = np.zeros(n, dtype=np.float64)
    r = np.zeros(n, dtype=np.float64)
    for idx, onset in enumerate((0.0, 0.075, 0.145, 0.22)):
        i0 = int(onset * sr)
        ln = min(int(0.055 * sr), n - i0)
        tt = np.arange(ln, dtype=np.float64) / sr
        click = np.exp(-tt * 95.0) * (0.7 * np.sin(2.0 * np.pi * (1850 + idx * 190) * tt) + 0.45 * rng.normal(0, 1, ln))
        pan = -0.15 + 0.10 * idx
        l[i0 : i0 + ln] += click * (1.0 - pan)
        r[i0 : i0 + ln] += click * (1.0 + pan)
    return _calibrate_sfx(np.column_stack([l, r]), sr, target_rms=0.15, max_peak=0.58, lowpass_hz=5800.0, room_mix=0.08)


def _synth_stamp_slam(sr: int = SAMPLE_RATE) -> np.ndarray:
    dur = 0.42
    n = int(round(dur * sr))
    t = np.arange(n, dtype=np.float64) / sr
    rng = np.random.default_rng(302)
    f_sweep = 145.0 * np.exp(-t * 9.0) + 46.0
    body = np.exp(-t * 11.5) * np.sin(2.0 * np.pi * np.cumsum(f_sweep) / sr)
    slap = np.exp(-t * 48.0) * rng.normal(0, 0.7, n)
    sig = 0.78 * body + 0.35 * slap
    return _calibrate_sfx(np.column_stack([sig, sig * 0.96]), sr, target_rms=0.22, max_peak=0.72, lowpass_hz=3200.0, room_mix=0.18)


def _synth_laser_zap(sr: int = SAMPLE_RATE) -> np.ndarray:
    dur = 0.24
    n = int(round(dur * sr))
    t = np.arange(n, dtype=np.float64) / sr
    freq = 1650.0 * np.exp(-t * 14.0) + 220.0
    phase = 2.0 * np.pi * np.cumsum(freq) / sr
    env = np.exp(-t * 13.0)
    l = env * np.sin(phase)
    r = env * np.sin(phase + 0.35)
    return _calibrate_sfx(np.column_stack([l, r]), sr, target_rms=0.16, max_peak=0.58, lowpass_hz=5200.0, room_mix=0.12)


def _synth_glitch_spark(sr: int = SAMPLE_RATE) -> np.ndarray:
    dur = 0.26
    n = int(round(dur * sr))
    t = np.arange(n, dtype=np.float64) / sr
    rng = np.random.default_rng(304)
    gate = (np.sin(2.0 * np.pi * 34.0 * t) > -0.15).astype(np.float64)
    buzz = gate * np.exp(-t * 8.5) * (0.55 * np.sign(np.sin(2.0 * np.pi * 420.0 * t)) + 0.45 * rng.normal(0, 0.6, n))
    return _calibrate_sfx(np.column_stack([buzz, np.roll(buzz, 18)]), sr, target_rms=0.15, max_peak=0.58, lowpass_hz=4800.0, room_mix=0.06)


def _synth_page_flip(sr: int = SAMPLE_RATE) -> np.ndarray:
    dur = 0.25
    n = int(round(dur * sr))
    t = np.arange(n, dtype=np.float64) / sr
    rng = np.random.default_rng(305)
    env = np.sin(np.pi * np.clip(t / dur, 0, 1)) ** 1.8
    swish = env * rng.normal(0, 1.0, n)
    l = swish * np.linspace(1.1, 0.7, n)
    r = swish * np.linspace(0.7, 1.1, n)
    return _calibrate_sfx(np.column_stack([l, r]), sr, target_rms=0.15, max_peak=0.55, lowpass_hz=5400.0, room_mix=0.10)


def _synth_marker_swipe(sr: int = SAMPLE_RATE) -> np.ndarray:
    dur = 0.32
    n = int(round(dur * sr))
    t = np.arange(n, dtype=np.float64) / sr
    rng = np.random.default_rng(306)
    env = np.sin(np.pi * (t / dur)) ** 1.2
    felt = env * (0.7 * rng.normal(0, 0.8, n) + 0.3 * np.sin(2.0 * np.pi * (680.0 + 260.0 * t) * t))
    return _calibrate_sfx(np.column_stack([felt * 1.05, felt * 0.95]), sr, target_rms=0.14, max_peak=0.52, lowpass_hz=4200.0, room_mix=0.08)


def _synth_glass_ting(sr: int = SAMPLE_RATE) -> np.ndarray:
    dur = 0.46
    n = int(round(dur * sr))
    t = np.arange(n, dtype=np.float64) / sr
    sig = np.exp(-t * 9.5) * (0.65 * np.sin(2.0 * np.pi * 2093.0 * t) + 0.35 * np.sin(2.0 * np.pi * 3136.0 * t))
    return _calibrate_sfx(np.column_stack([sig, np.roll(sig, 12) * 0.96]), sr, target_rms=0.14, max_peak=0.54, lowpass_hz=6400.0, room_mix=0.22)


def _synth_bass_drop(sr: int = SAMPLE_RATE) -> np.ndarray:
    dur = 0.58
    n = int(round(dur * sr))
    t = np.arange(n, dtype=np.float64) / sr
    freq = 132.0 * np.exp(-t * 4.2) + 38.0
    phase = 2.0 * np.pi * np.cumsum(freq) / sr
    sig = np.exp(-t * 4.8) * np.tanh(1.5 * np.sin(phase))
    return _calibrate_sfx(np.column_stack([sig, sig]), sr, target_rms=0.22, max_peak=0.70, lowpass_hz=900.0, room_mix=0.14)


def _synth_clock_tick(sr: int = SAMPLE_RATE) -> np.ndarray:
    dur = 0.26
    n = int(round(dur * sr))
    l = np.zeros(n, dtype=np.float64)
    r = np.zeros(n, dtype=np.float64)
    for idx, onset in enumerate((0.0, 0.13)):
        i0 = int(onset * sr)
        ln = min(int(0.045 * sr), n - i0)
        tt = np.arange(ln, dtype=np.float64) / sr
        f = 1480.0 if idx == 0 else 1180.0
        tk = np.exp(-tt * 120.0) * np.sin(2.0 * np.pi * f * tt)
        l[i0 : i0 + ln] += tk * (1.05 if idx == 0 else 0.9)
        r[i0 : i0 + ln] += tk * (0.9 if idx == 0 else 1.05)
    return _calibrate_sfx(np.column_stack([l, r]), sr, target_rms=0.14, max_peak=0.54, lowpass_hz=5000.0, room_mix=0.06)


def _synth_success_chord(sr: int = SAMPLE_RATE) -> np.ndarray:
    dur = 0.55
    n = int(round(dur * sr))
    t = np.arange(n, dtype=np.float64) / sr
    env = np.minimum(1.0, t / 0.02) * np.exp(-t * 5.8)
    l = env * (0.42 * np.sin(2.0 * np.pi * 523.25 * t) + 0.34 * np.sin(2.0 * np.pi * 659.25 * t) + 0.28 * np.sin(2.0 * np.pi * 783.99 * t))
    r = env * (0.42 * np.sin(2.0 * np.pi * 524.0 * t) + 0.34 * np.sin(2.0 * np.pi * 658.5 * t) + 0.28 * np.sin(2.0 * np.pi * 1046.5 * t))
    return _calibrate_sfx(np.column_stack([l, r]), sr, target_rms=0.17, max_peak=0.60, lowpass_hz=5200.0, room_mix=0.22)


def _synth_error_buzz(sr: int = SAMPLE_RATE) -> np.ndarray:
    dur = 0.30
    n = int(round(dur * sr))
    t = np.arange(n, dtype=np.float64) / sr
    env = np.exp(-t * 8.0) * ((t < 0.12) | (t > 0.15)).astype(np.float64)
    sig = env * np.tanh(2.2 * (0.6 * np.sin(2.0 * np.pi * 155.0 * t) + 0.4 * np.sin(2.0 * np.pi * 164.0 * t)))
    return _calibrate_sfx(np.column_stack([sig, sig * 0.95]), sr, target_rms=0.17, max_peak=0.58, lowpass_hz=1800.0, room_mix=0.10)


def _synth_bubble_pop(sr: int = SAMPLE_RATE) -> np.ndarray:
    dur = 0.18
    n = int(round(dur * sr))
    t = np.arange(n, dtype=np.float64) / sr
    freq = 360.0 + 780.0 * np.clip(t / 0.09, 0, 1) ** 1.5
    phase = 2.0 * np.pi * np.cumsum(freq) / sr
    sig = np.exp(-t * 22.0) * np.sin(phase)
    return _calibrate_sfx(np.column_stack([sig, np.roll(sig, 8)]), sr, target_rms=0.15, max_peak=0.56, lowpass_hz=4500.0, room_mix=0.10)


def _synth_whip_pan(sr: int = SAMPLE_RATE) -> np.ndarray:
    dur = 0.22
    n = int(round(dur * sr))
    t = np.arange(n, dtype=np.float64) / sr
    rng = np.random.default_rng(313)
    env = np.sin(np.pi * (t / dur)) ** 2.2
    sweep = env * (0.65 * rng.normal(0, 1, n) + 0.35 * np.sin(2.0 * np.pi * (240.0 + 900.0 * (t / dur)) * t))
    l = sweep * np.linspace(1.2, 0.4, n)
    r = sweep * np.linspace(0.4, 1.2, n)
    return _calibrate_sfx(np.column_stack([l, r]), sr, target_rms=0.16, max_peak=0.60, lowpass_hz=4600.0, room_mix=0.12)


def _synth_digital_telemetry(sr: int = SAMPLE_RATE) -> np.ndarray:
    dur = 0.28
    n = int(round(dur * sr))
    l = np.zeros(n, dtype=np.float64)
    r = np.zeros(n, dtype=np.float64)
    notes = (1174.66, 1396.91, 1760.0, 1567.98)
    for idx, f in enumerate(notes):
        i0 = int(idx * 0.058 * sr)
        ln = min(int(0.05 * sr), n - i0)
        tt = np.arange(ln, dtype=np.float64) / sr
        pip = np.exp(-tt * 65.0) * np.sin(2.0 * np.pi * f * tt)
        l[i0 : i0 + ln] += pip * (1.0 if idx % 2 == 0 else 0.75)
        r[i0 : i0 + ln] += pip * (0.75 if idx % 2 == 0 else 1.0)
    return _calibrate_sfx(np.column_stack([l, r]), sr, target_rms=0.13, max_peak=0.50, lowpass_hz=5600.0, room_mix=0.12)


def _synth_coin_cascade(sr: int = SAMPLE_RATE) -> np.ndarray:
    dur = 0.48
    n = int(round(dur * sr))
    l = np.zeros(n, dtype=np.float64)
    r = np.zeros(n, dtype=np.float64)
    freqs = (2349.3, 2637.0, 3136.0, 3520.0)
    for idx, f in enumerate(freqs):
        i0 = int(idx * 0.065 * sr)
        ln = n - i0
        tt = np.arange(ln, dtype=np.float64) / sr
        ding = np.exp(-tt * 12.0) * (0.7 * np.sin(2.0 * np.pi * f * tt) + 0.3 * np.sin(2.0 * np.pi * f * 1.5 * tt))
        l[i0:] += ding * (0.85 + 0.08 * (idx % 2))
        r[i0:] += ding * (0.95 - 0.08 * (idx % 2))
    return _calibrate_sfx(np.column_stack([l, r]), sr, target_rms=0.16, max_peak=0.58, lowpass_hz=6800.0, room_mix=0.18)


def _synth_pen_click(sr: int = SAMPLE_RATE) -> np.ndarray:
    dur = 0.14
    n = int(round(dur * sr))
    t = np.arange(n, dtype=np.float64) / sr
    c1 = np.exp(-t * 150.0) * np.sin(2.0 * np.pi * 2400.0 * t)
    t2 = np.maximum(0.0, t - 0.045)
    c2 = (t >= 0.045) * np.exp(-t2 * 130.0) * np.sin(2.0 * np.pi * 1920.0 * t2)
    sig = c1 + 0.75 * c2
    return _calibrate_sfx(np.column_stack([sig, sig * 0.94]), sr, target_rms=0.14, max_peak=0.55, lowpass_hz=6200.0, room_mix=0.06)


def _synth_shutter_burst(sr: int = SAMPLE_RATE) -> np.ndarray:
    single = _synth_camera_shutter(sr)
    dur = 0.44
    n = int(round(dur * sr))
    out = np.zeros((n, 2), dtype=np.float32)
    for idx, onset in enumerate((0.0, 0.13, 0.26)):
        i0 = int(onset * sr)
        ln = min(len(single), n - i0)
        out[i0 : i0 + ln] += single[:ln] * (0.85 if idx > 0 else 1.0)
    return np.clip(out, -0.75, 0.75).astype(np.float32)


def _synth_magic_shimmer(sr: int = SAMPLE_RATE) -> np.ndarray:
    dur = 0.56
    n = int(round(dur * sr))
    t = np.arange(n, dtype=np.float64) / sr
    env = np.sin(np.pi * (t / dur)) ** 1.3
    freqs = (1046.5, 1318.5, 1568.0, 2093.0, 2637.0)
    l = np.zeros(n, dtype=np.float64)
    r = np.zeros(n, dtype=np.float64)
    for i, f in enumerate(freqs):
        mod = 0.5 + 0.5 * np.sin(2.0 * np.pi * (6.0 + i * 1.7) * t + i)
        tone = env * mod * np.sin(2.0 * np.pi * f * t) / len(freqs)
        l += tone * (1.1 if i % 2 == 0 else 0.8)
        r += tone * (0.8 if i % 2 == 0 else 1.1)
    return _calibrate_sfx(np.column_stack([l, r]), sr, target_rms=0.15, max_peak=0.54, lowpass_hz=6800.0, room_mix=0.26)


def _synth_heartbeat_pulse(sr: int = SAMPLE_RATE) -> np.ndarray:
    dur = 0.52
    n = int(round(dur * sr))
    l = np.zeros(n, dtype=np.float64)
    for onset, amp in ((0.0, 1.0), (0.19, 0.72)):
        i0 = int(onset * sr)
        ln = min(int(0.16 * sr), n - i0)
        tt = np.arange(ln, dtype=np.float64) / sr
        thump = amp * np.exp(-tt * 22.0) * np.sin(2.0 * np.pi * (72.0 - 18.0 * tt / 0.16) * tt)
        l[i0 : i0 + ln] += thump
    return _calibrate_sfx(np.column_stack([l, l]), sr, target_rms=0.20, max_peak=0.66, lowpass_hz=420.0, room_mix=0.14)


def _apply_vocal_pocket_eq(stereo: np.ndarray, sr: int = SAMPLE_RATE) -> np.ndarray:
    """对 BGM 总线做人声频段挖槽（350Hz -3dB、1600Hz -4.5dB、>7.5kHz 轻高切），保持暖底不打架。"""
    n = len(stereo)
    if n < 64:
        return stereo
    freqs = np.fft.rfftfreq(n, 1.0 / sr)
    dip_low = -3.0 * np.exp(-0.5 * ((freqs - 350.0) / 140.0) ** 2)
    dip_mid = -4.5 * np.exp(-0.5 * ((freqs - 1600.0) / 580.0) ** 2)
    hi_shelf = -3.0 / (1.0 + (7500.0 / np.maximum(freqs, 1.0)) ** 3.0)
    gain_curve = 10.0 ** ((dip_low + dip_mid + hi_shelf) / 20.0)
    out = np.empty_like(stereo, dtype=np.float32)
    for ch in range(stereo.shape[1]):
        spec = np.fft.rfft(stereo[:, ch].astype(np.float64))
        out[:, ch] = np.fft.irfft(spec * gain_curve, n=n).astype(np.float32)
    return out


def _apply_stereo_width(stereo: np.ndarray, width: float = 1.0) -> np.ndarray:
    """Mid/Side 立体声宽度控制（0.45 私密近场单声道 ~ 1.15 宽阔电影声场）。"""
    w = float(np.clip(width, 0.0, 1.6))
    if abs(w - 1.0) < 1e-3 or stereo.ndim != 2 or stereo.shape[1] < 2:
        return stereo
    mid = 0.5 * (stereo[:, 0] + stereo[:, 1])
    side = 0.5 * (stereo[:, 0] - stereo[:, 1]) * w
    out = np.empty_like(stereo, dtype=np.float32)
    out[:, 0] = (mid + side).astype(np.float32)
    out[:, 1] = (mid - side).astype(np.float32)
    return out


def _apply_haas_widening(clip: np.ndarray, sr: int = SAMPLE_RATE, delay_ms: float = 4.2, band: str = "side") -> np.ndarray:
    """对纯单声道 SFX 施加 3–6ms Haas 立体声微展宽，消除与中央单声道人声重叠粘连。"""
    if len(clip) < 64 or clip.ndim != 2 or clip.shape[1] < 2 or band == "low":
        return clip
    mid = 0.5 * (clip[:, 0] + clip[:, 1])
    side = 0.5 * (clip[:, 0] - clip[:, 1])
    m_rms = float(np.sqrt(np.mean(mid * mid)) + 1e-12)
    s_rms = float(np.sqrt(np.mean(side * side)))
    if s_rms / m_rms >= 0.12:
        return clip  # 本身已是真立体声，无需人工展宽
    delay_n = max(1, int(round(np.clip(delay_ms, 3.0, 6.0) * 0.001 * sr)))
    if delay_n >= len(clip) // 2:
        return clip
    out = clip.astype(np.float32).copy()
    delayed = np.zeros_like(out[:, 1])
    delayed[delay_n:] = out[:-delay_n, 1]
    # 轻微混入反相延迟高通分量，保证单声道下混不产生严重梳状抵消
    out[:, 1] = (0.42 * out[:, 1] + 0.58 * delayed).astype(np.float32)
    return out


def _apply_sfx_band_separation_eq(clip: np.ndarray, band: str, sr: int = SAMPLE_RATE) -> np.ndarray:
    """三段式频谱错峰隔离 EQ：low(<220Hz) / air(3.2–7.5kHz) / side(中频侧翼挖槽)。"""
    n = len(clip)
    if n < 64:
        return clip
    freqs = np.fft.rfftfreq(n, 1.0 / sr)
    if band == "low":
        dip_mid = -3.5 * np.exp(-0.5 * ((freqs - 1600.0) / 700.0) ** 2)
        gain_c = 10.0 ** (dip_mid / 20.0)
        out = np.empty_like(clip, dtype=np.float32)
        for ch in range(2):
            out[:, ch] = np.fft.irfft(np.fft.rfft(clip[:, ch].astype(np.float64)) * gain_c, n=n).astype(np.float32)
        return out
    if band == "air":
        dip_vocal = -3.0 * np.exp(-0.5 * ((freqs - 1700.0) / 620.0) ** 2)
        hi_roll = -3.5 / (1.0 + (7800.0 / np.maximum(freqs, 1.0)) ** 3.0)
        gain_c = 10.0 ** ((dip_vocal + hi_roll) / 20.0)
        out = np.empty_like(clip, dtype=np.float32)
        for ch in range(2):
            out[:, ch] = np.fft.irfft(np.fft.rfft(clip[:, ch].astype(np.float64)) * gain_c, n=n).astype(np.float32)
        return out
    if band == "side":
        # 仅在 Mid 通道对人声核心带 (1.2-2.8kHz) 挖 -4dB，保留 Side 宽度绕过人声
        mid = 0.5 * (clip[:, 0] + clip[:, 1]).astype(np.float64)
        side = 0.5 * (clip[:, 0] - clip[:, 1]).astype(np.float64)
        dip_mid = -4.0 * np.exp(-0.5 * ((freqs - 1950.0) / 650.0) ** 2)
        hi_roll = -3.0 / (1.0 + (7800.0 / np.maximum(freqs, 1.0)) ** 3.0)
        mid_eq = np.fft.irfft(np.fft.rfft(mid) * (10.0 ** ((dip_mid + hi_roll) / 20.0)), n=n)
        side_eq = np.fft.irfft(np.fft.rfft(side) * (10.0 ** (hi_roll / 20.0)), n=n)
        out = np.empty_like(clip, dtype=np.float32)
        out[:, 0] = (mid_eq + side_eq).astype(np.float32)
        out[:, 1] = (mid_eq - side_eq).astype(np.float32)
        return out
    return clip


def _apply_sfx_voice_carve_eq(stereo: np.ndarray, sr: int = SAMPLE_RATE) -> np.ndarray:
    """对 SFX 总线施加温和人声让位 EQ（2.4kHz -3dB + >7.5kHz 柔和高切），确保动效退居人声身后。"""
    n = len(stereo)
    if n < 64:
        return stereo
    freqs = np.fft.rfftfreq(n, 1.0 / sr)
    dip_vocal = -3.2 * np.exp(-0.5 * ((freqs - 2400.0) / 780.0) ** 2)
    hi_soft = -3.5 / (1.0 + (7500.0 / np.maximum(freqs, 1.0)) ** 3.0)
    gain_curve = 10.0 ** ((dip_vocal + hi_soft) / 20.0)
    out = np.empty_like(stereo, dtype=np.float32)
    for ch in range(stereo.shape[1]):
        spec = np.fft.rfft(stereo[:, ch].astype(np.float64))
        out[:, ch] = np.fft.irfft(spec * gain_curve, n=n).astype(np.float32)
    return out


def _apply_sfx_variation(
    clip: np.ndarray,
    name: str,
    occurrence_idx: int,
    *,
    explicit_rate: float | None = None,
    explicit_pan: float | None = None,
) -> np.ndarray:
    """Round-Robin 物理微变体 + 显式 rate/pan 支持（支持微爆发步进升调与左右交替声像）。"""
    if len(clip) < 64:
        return clip
    out = clip.astype(np.float32).copy()

    # 1. 音高/速率调整：显式 rate 优先，否则在重复出现时做温和 Round-Robin
    rate = float(explicit_rate) if explicit_rate is not None else 1.0
    if explicit_rate is None and occurrence_idx > 0 and name in _PITCH_VARIATION_ALLOWED:
        rates = (1.0, 1.045, 0.96, 1.07, 0.935)
        rate = rates[occurrence_idx % len(rates)]
    if abs(rate - 1.0) > 1e-3:
        new_n = max(32, int(round(len(out) / max(0.5, min(2.0, rate)))))
        x_old = np.linspace(0.0, 1.0, len(out), dtype=np.float64)
        x_new = np.linspace(0.0, 1.0, new_n, dtype=np.float64)
        l_new = np.interp(x_new, x_old, out[:, 0])
        r_new = np.interp(x_new, x_old, out[:, 1])
        out = np.column_stack([l_new, r_new]).astype(np.float32)

    # 2. 立体声声像（等功率 pan [-1..+1]）
    if explicit_pan is not None and abs(float(explicit_pan)) > 1e-3:
        p = float(np.clip(explicit_pan, -1.0, 1.0))
        ang = (p + 1.0) * (math.pi * 0.25)
        out[:, 0] *= float(math.cos(ang) * 1.41421356)
        out[:, 1] *= float(math.sin(ang) * 1.41421356)
    elif occurrence_idx > 0:
        pans = (0.0, -0.10, 0.10, -0.06, 0.06)
        pan = pans[occurrence_idx % len(pans)]
        out[:, 0] *= float(1.0 - pan)
        out[:, 1] *= float(1.0 + pan)
        dyn = (1.0, 0.93, 0.97, 0.90)
        out *= float(dyn[occurrence_idx % len(dyn)])
    return out


# =====================================================================
# 峰值时刻缓存、节拍网格分析与 EBU R128 响度闭环校准
# =====================================================================


def _load_sfx_manifest_index(custom_dir: Path = ASSETS_AUDIO_CUSTOM_DIR) -> dict[str, dict[str, Any]]:
    manifest_p = custom_dir / "sfx_manifest.json"
    if not manifest_p.is_file():
        return {}
    key = str(manifest_p.resolve())
    mtime_ns = manifest_p.stat().st_mtime_ns
    cached = _SFX_MANIFEST_CACHE.get(key)
    if cached and cached[0] == mtime_ns:
        return cached[1]
    idx: dict[str, dict[str, Any]] = {}
    try:
        rows = json.loads(manifest_p.read_text(encoding="utf-8"))
        if isinstance(rows, list):
            for r in rows:
                if isinstance(r, dict):
                    sl = str(r.get("slot") or "").strip()
                    fn = str(r.get("file") or "").strip()
                    if sl:
                        idx[sl] = r
                    if fn:
                        idx[fn] = r
    except Exception:
        idx = {}
    _SFX_MANIFEST_CACHE[key] = (mtime_ns, idx)
    return idx


def measure_wav_peak_time(path: Path) -> float:
    """精确测量音频文件的声学峰值时刻 peak_time_sec（秒，4 位小数，亚毫秒级）。"""
    p = Path(path).resolve()
    if not p.is_file():
        return 0.0
    st = p.stat()
    ck = (str(p), st.st_mtime_ns)
    if ck in _SFX_PEAK_CACHE:
        return _SFX_PEAK_CACHE[ck]
    try:
        arr = _read_audio_stereo_f32(p, SAMPLE_RATE)
        if len(arr) == 0:
            peak_t = 0.0
        else:
            mono = np.mean(arr, axis=1)
            peak_idx = int(np.argmax(np.abs(mono)))
            peak_t = round(peak_idx / float(SAMPLE_RATE), 4)
    except Exception:
        peak_t = 0.0
    _SFX_PEAK_CACHE[ck] = peak_t
    return peak_t


def get_sfx_peak_time(
    name_or_path: str | Path,
    *,
    custom_dir: Path = ASSETS_AUDIO_CUSTOM_DIR,
    audio_dir: Path = ASSETS_AUDIO_V3_DIR,
) -> float:
    """获取 SFX 槽位或文件的声学峰值时刻（优先使用 sfx_manifest.json 校验缓存，否则即时测算）。"""
    p = Path(name_or_path)
    if not p.is_file():
        clean = str(name_or_path).replace(".wav", "").strip()
        for base in (custom_dir, audio_dir):
            cand = base / f"{clean}.wav"
            if cand.is_file():
                p = cand
                break
    if not p.is_file():
        return 0.0
    try:
        idx = _load_sfx_manifest_index(custom_dir)
        rec = idx.get(p.stem) or idx.get(p.name)
        if rec and rec.get("peak_time_sec") is not None:
            size_ok = int(rec.get("size_bytes") or 0) == p.stat().st_size
            if size_ok and p.parent.resolve() == custom_dir.resolve():
                return float(rec["peak_time_sec"])
    except Exception:
        pass
    return measure_wav_peak_time(p)


def resolve_bgm_file(
    style_or_slot: str,
    *,
    custom_dir: Path = ASSETS_AUDIO_CUSTOM_DIR,
    audio_dir: Path = ASSETS_AUDIO_V3_DIR,
    project_dir: Path | None = None,
    warn_on_fallback: bool = True,
) -> tuple[Path | None, bool]:
    """按 custom -> v3 顺序解析 BGM 文件，返回 (path, is_synth_fallback)；回退合成音时打印醒目警告。"""
    raw = str(style_or_slot or "").strip()
    if not raw or raw.lower() == "none":
        return None, False

    direct = Path(raw)
    if direct.is_file():
        return direct, False
    if project_dir is not None:
        for cand in (Path(project_dir) / raw, Path(project_dir) / "assets" / "audio" / raw, Path(project_dir) / "assets" / "audio" / f"{raw}.wav"):
            if cand.is_file():
                return cand, False

    slot = BGM_STYLE_MAP.get(raw, raw if raw.startswith("bgm_") else f"bgm_{raw}")
    if custom_dir.exists():
        for ext in (".wav", ".mp3", ".flac", ".m4a"):
            cand = custom_dir / f"{slot}{ext}"
            if cand.is_file() and cand.stat().st_size > 10_000:
                return cand, False

    # 尝试确保合成回退文件存在
    assets = ensure_default_audio_assets(audio_dir=audio_dir, custom_dir=custom_dir)
    fb = assets.get(slot) or assets.get("bgm_groove_tech")
    if fb is not None and fb.is_file():
        is_custom = fb.parent.resolve() == custom_dir.resolve()
        if not is_custom and warn_on_fallback:
            msg = (
                f"[WARNING][BGM] Real BGM asset missing in {custom_dir} for '{slot}'; "
                f"falling back to muffled v3 synth loop: {fb}. Run `python scripts/fetch_bgm.py` to provision real BGM."
            )
            print(msg)
            warnings.warn(msg, UserWarning, stacklevel=2)
        return fb, (not is_custom)
    return None, False


def measure_ebur128(path: str | Path) -> dict[str, float | None]:
    """调用 FFmpeg ebur128 滤镜精准测量集成响度 I (LUFS)、动态范围 LRA (LU) 与真峰 True Peak (dBTP)。"""
    p = Path(path)
    if not p.is_file():
        return {"integrated_lufs": None, "lra_lu": None, "true_peak_dbtp": None}
    ffmpeg_bin, _ = resolve_ffmpeg_binaries()
    proc = subprocess.run(
        [
            ffmpeg_bin,
            "-hide_banner",
            "-nostats",
            "-i",
            str(p),
            "-af",
            "ebur128=peak=true",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    stderr = proc.stderr or ""
    # 只解析末尾 Summary 区块
    sum_idx = stderr.rfind("Summary:")
    tail = stderr[sum_idx:] if sum_idx >= 0 else stderr
    i_lufs: float | None = None
    lra: float | None = None
    tp: float | None = None
    m_i = re.search(r"I:\s*(-?[0-9]+(?:\.[0-9]+)?)\s*LUFS", tail)
    if m_i:
        i_lufs = float(m_i.group(1))
    m_lra = re.search(r"LRA:\s*([0-9]+(?:\.[0-9]+)?)\s*LU", tail)
    if m_lra:
        lra = float(m_lra.group(1))
    m_tp = re.search(r"Peak:\s*(-?[0-9]+(?:\.[0-9]+)?)\s*dBFS", tail)
    if m_tp:
        tp = float(m_tp.group(1))
    return {
        "integrated_lufs": round(i_lufs, 2) if i_lufs is not None else None,
        "lra_lu": round(lra, 2) if lra is not None else None,
        "true_peak_dbtp": round(tp, 2) if tp is not None else None,
    }


def _soft_peak_limit(stereo: np.ndarray, ceiling_lin: float = 0.89) -> np.ndarray:
    """平滑软拐点真峰保护（避免硬削波谐波失真）。"""
    peak = float(np.max(np.abs(stereo))) if stereo.size else 0.0
    if peak <= ceiling_lin:
        return stereo.astype(np.float32)
    knee = ceiling_lin * 0.88
    headroom = max(0.01, ceiling_lin - knee)
    mag = np.abs(stereo).astype(np.float64)
    excess = np.maximum(0.0, mag - knee)
    limited = knee + headroom * np.tanh(excess / headroom)
    out = np.sign(stereo) * np.where(mag > knee, limited, mag)
    return np.clip(out, -ceiling_lin, ceiling_lin).astype(np.float32)


def calibrate_master_loudness(
    mix_stereo: np.ndarray,
    sr: int = SAMPLE_RATE,
    *,
    profile: str = "viral_explainer",
    target_lufs: float | None = None,
    max_tp_dbtp: float | None = None,
) -> tuple[np.ndarray, dict[str, Any]]:
    """基于 FFmpeg ebur128 测量闭环微调总母带响度与真峰，精确落入所选档位容差区间。"""
    prof = MASTER_PROFILES.get(profile, MASTER_PROFILES["viral_explainer"])
    tgt = float(target_lufs if target_lufs is not None else prof["target_lufs"])
    tp_cap = float(max_tp_dbtp if max_tp_dbtp is not None else prof["max_tp_dbtp"])
    ceiling_lin = float(10.0 ** ((tp_cap - 0.15) / 20.0))

    if mix_stereo.size == 0 or float(np.max(np.abs(mix_stereo))) < 1e-4:
        return mix_stereo.astype(np.float32), {
            "profile": profile,
            "target_lufs": tgt,
            "integrated_lufs": None,
            "lra_lu": None,
            "true_peak_dbtp": None,
            "gain_applied_db": 0.0,
        }

    out = mix_stereo.astype(np.float32).copy()
    # 1. viral_explainer 施加温和母带总线压限（ratio 2.2:1, threshold -18dB）以匹配手机外放紧致穿透力
    comp_ratio = float(prof.get("comp_ratio", 1.8))
    comp_thr = float(prof.get("comp_threshold_db", -18.0))
    if comp_ratio > 1.35 and len(out) >= sr // 4:
        ffmpeg_bin, _ = resolve_ffmpeg_binaries()
        af = (
            f"acompressor=threshold={comp_thr}dB:ratio={comp_ratio}:attack=12:release=140:knee=5:makeup=1.0,"
            f"alimiter=limit={ceiling_lin:.4f}:attack=4:release=50:level=false"
        )
        proc = subprocess.run(
            [
                ffmpeg_bin,
                "-v",
                "error",
                "-f",
                "f32le",
                "-ar",
                str(sr),
                "-ac",
                "2",
                "-i",
                "pipe:0",
                "-af",
                af,
                "-f",
                "f32le",
                "-",
            ],
            input=out.astype("<f4").tobytes(),
            capture_output=True,
        )
        if proc.returncode == 0 and len(proc.stdout) >= 8:
            n_f = len(proc.stdout) // 8
            out = np.frombuffer(proc.stdout[: n_f * 8], dtype=np.float32).reshape((-1, 2)).copy()

    # 2. 最多两轮 ebur128 闭环响度微调 + 真峰限幅
    total_gain_db = 0.0
    stats: dict[str, float | None] = {"integrated_lufs": None, "lra_lu": None, "true_peak_dbtp": None}
    with tempfile.TemporaryDirectory(prefix="koubo_ebur128_") as tmp:
        tmp_wav = Path(tmp) / "mix.wav"
        for it in range(2):
            _write_stereo_wav(tmp_wav, out, sr)
            stats = measure_ebur128(tmp_wav)
            cur_i = stats.get("integrated_lufs")
            if cur_i is None or cur_i < -60.0:
                break
            delta_db = tgt - cur_i
            if abs(delta_db) <= 0.35 and (stats.get("true_peak_dbtp") or -99.0) <= tp_cap:
                break
            # 限制单次增益幅度防止异常放大底噪
            step_db = float(np.clip(delta_db, -12.0, 12.0))
            total_gain_db += step_db
            out = (out * float(10.0 ** (step_db / 20.0))).astype(np.float32)
            out = _soft_peak_limit(out, ceiling_lin=ceiling_lin)
            if it == 1:
                _write_stereo_wav(tmp_wav, out, sr)
                stats = measure_ebur128(tmp_wav)
        # 若第二轮未重测，做最终一次精确测量
        if stats.get("true_peak_dbtp") is not None and float(stats["true_peak_dbtp"]) > tp_cap:
            over_db = float(stats["true_peak_dbtp"]) - (tp_cap - 0.15)
            out = (out * float(10.0 ** (-over_db / 20.0))).astype(np.float32)
            out = _soft_peak_limit(out, ceiling_lin=ceiling_lin)
            _write_stereo_wav(tmp_wav, out, sr)
            stats = measure_ebur128(tmp_wav)

    return out.astype(np.float32), {
        "profile": profile,
        "target_lufs": tgt,
        "integrated_lufs": stats.get("integrated_lufs"),
        "lra_lu": stats.get("lra_lu"),
        "true_peak_dbtp": stats.get("true_peak_dbtp"),
        "gain_applied_db": round(total_gain_db, 2),
    }


def analyze_beat_grid(
    audio_or_path: str | Path | np.ndarray,
    sr: int = SAMPLE_RATE,
    *,
    bpm_min: float = 72.0,
    bpm_max: float = 172.0,
) -> dict[str, Any]:
    """非人声频段（Sub 30–160Hz + HiHat 6.5–14kHz + Side）自相关 + 梳状滤波节拍网格与曲式段落分析器。

    返回: {"bpm": float, "phase_s": float, "beats": list[float], "downbeats": list[float], "sections": list[dict]}
    """
    if isinstance(audio_or_path, (str, Path)):
        stereo = _read_audio_stereo_f32(Path(audio_or_path), target_sr=sr)
    else:
        arr = np.asarray(audio_or_path, dtype=np.float32)
        if arr.ndim == 1:
            stereo = np.column_stack([arr, arr])
        else:
            stereo = arr[:, :2]

    n = len(stereo)
    duration = n / float(sr) if sr > 0 else 0.0
    if n < sr // 2:
        return {"bpm": 120.0, "phase_s": 0.0, "beats": [], "downbeats": [], "sections": []}

    # 10ms 帧移 (100Hz 包络采样率) STFT 计算非人声多频段瞬态创新度
    n_fft = 1024
    hop = max(64, int(round(0.010 * sr)))  # 10ms
    env_sr = sr / float(hop)
    n_frames = max(0, (n - n_fft) // hop + 1)
    if n_frames < 20:
        return {"bpm": 120.0, "phase_s": 0.0, "beats": [], "downbeats": [], "sections": []}

    window = np.hanning(n_fft).astype(np.float32)
    mid = 0.5 * (stereo[:, 0] + stereo[:, 1])
    side = 0.5 * (stereo[:, 0] - stereo[:, 1])

    def _frame_matrix(sig: np.ndarray) -> np.ndarray:
        return np.lib.stride_tricks.as_strided(
            sig,
            shape=(n_frames, n_fft),
            strides=(sig.strides[0] * hop, sig.strides[0]),
        ) * window[None, :]

    mag_m = np.abs(np.fft.rfft(_frame_matrix(mid), axis=1))
    mag_s = np.abs(np.fft.rfft(_frame_matrix(side), axis=1))
    freqs = np.fft.rfftfreq(n_fft, 1.0 / sr)

    sub_mask = (freqs >= 30.0) & (freqs <= 165.0)
    hi_mask = (freqs >= 6500.0) & (freqs <= 14000.0)
    wide_mask = (freqs >= 30.0) & (freqs <= 14000.0)

    def _flux(mat: np.ndarray) -> np.ndarray:
        if mat.shape[1] == 0:
            return np.zeros(n_frames, dtype=np.float64)
        log_m = np.log1p(12.0 * mat.astype(np.float64))
        diff = np.maximum(0.0, np.diff(log_m, axis=0, prepend=log_m[:1]))
        f = np.mean(diff, axis=1)
        std = float(np.std(f))
        return f / std if std > 1e-8 else np.zeros_like(f)

    sub_flux = _flux(mag_m[:, sub_mask])
    hi_flux = _flux(mag_m[:, hi_mask])
    side_flux = _flux(mag_s[:, wide_mask])
    wide_flux = _flux(mag_m[:, wide_mask])

    # 若音频几乎全在中频（例如纯单频 Click Track 测试音），自动回退加权全频瞬态
    non_vocal_energy = float(np.mean(mag_m[:, sub_mask | hi_mask]))
    total_energy = float(np.mean(mag_m[:, wide_mask]) + 1e-12)
    if non_vocal_energy / total_energy < 0.08:
        onset = wide_flux
    else:
        onset = 0.45 * sub_flux + 0.25 * hi_flux + 0.15 * side_flux + 0.15 * wide_flux

    onset = np.maximum(0.0, onset - float(np.median(onset)))
    if float(np.max(onset)) < 1e-6:
        return {"bpm": 120.0, "phase_s": 0.0, "beats": [], "downbeats": [], "sections": []}

    # 自相关 + 梳状脉冲滤波器在 [bpm_min, bpm_max] 精细扫描（0.25 BPM 步进）
    cand_bpms = np.arange(bpm_min, bpm_max + 0.01, 0.25)
    t_env = np.arange(n_frames, dtype=np.float64) / env_sr
    # 轻微高斯平滑 onset 容忍 ±15ms 演奏人性抖动
    k_r = 2
    kx = np.arange(-k_r, k_r + 1, dtype=np.float64)
    k_g = np.exp(-0.5 * (kx / 1.1) ** 2)
    k_g /= np.sum(k_g)
    onset_sm = np.convolve(onset, k_g, mode="same")

    # 先用自相关粗筛，再用梳状匹配精定 BPM 与相位
    ac_full = np.correlate(onset_sm, onset_sm, mode="full")[n_frames - 1 :]
    if ac_full[0] > 0:
        ac_full = ac_full / ac_full[0]

    best_score = -1.0
    best_bpm = 120.0
    for bpm in cand_bpms:
        period_s = 60.0 / bpm
        lag = int(round(period_s * env_sr))
        if lag <= 2 or lag >= len(ac_full):
            continue
        # 结合 1 拍、2 拍与 4 拍谐波自相关得分，并对常用区间 95-145 BPM 给温和先验防止倍频跳变
        s1 = float(ac_full[lag])
        s2 = float(ac_full[2 * lag]) if 2 * lag < len(ac_full) else s1 * 0.6
        s4 = float(ac_full[4 * lag]) if 4 * lag < len(ac_full) else s2 * 0.6
        half_lag = max(1, lag // 2)
        s_half = float(ac_full[half_lag]) if half_lag < len(ac_full) else 0.0
        # 若半拍相关性近似等于整拍（说明实际节奏快一倍），略微惩罚低倍频
        prior = 1.0 + 0.08 * math.exp(-0.5 * ((bpm - 118.0) / 28.0) ** 2)
        score = (0.50 * s1 + 0.30 * s2 + 0.20 * s4 - 0.12 * max(0.0, s_half - s1 * 0.92)) * prior
        if score > best_score:
            best_score = score
            best_bpm = float(bpm)

    # 相位对齐：在 [0, period_s) 内以 10ms 精度寻找梳状能量最大相位
    period_s = 60.0 / best_bpm
    period_frames = period_s * env_sr
    n_phase = max(1, int(round(period_frames)))
    best_phase_f = 0
    best_phase_score = -1.0
    for ph in range(n_phase):
        idxs = np.round(np.arange(ph, n_frames, period_frames)).astype(int)
        idxs = idxs[idxs < n_frames]
        sc = float(np.mean(onset_sm[idxs])) if len(idxs) else 0.0
        if sc > best_phase_score:
            best_phase_score = sc
            best_phase_f = ph

    phase_s = round(best_phase_f / env_sr, 3)
    beats: list[float] = []
    cur_t = phase_s
    while cur_t < duration - 0.02:
        beats.append(round(cur_t, 3))
        cur_t += period_s

    # 强拍（Downbeats，每 4 拍选择平均瞬态/低频最强的起始偏移）
    downbeats: list[float] = []
    if beats:
        best_bar_off = 0
        best_bar_sc = -1.0
        for off in range(min(4, len(beats))):
            idxs = [min(n_frames - 1, int(round(bt * env_sr))) for bt in beats[off::4]]
            sc = float(np.mean(onset_sm[idxs] + 0.5 * sub_flux[idxs])) if idxs else 0.0
            if sc > best_bar_sc:
                best_bar_sc = sc
                best_bar_off = off
        downbeats = beats[best_bar_off::4]

    # 曲式段落切换点检测（2 秒窗口频谱能量变化率 novelty 峰值，最小间隔 8 秒）
    sections: list[dict[str, Any]] = []
    win_sec = 2.0
    w_f = max(10, int(round(win_sec * env_sr)))
    if n_frames >= w_f * 3:
        band_e = np.column_stack(
            [
                np.mean(mag_m[:, sub_mask], axis=1),
                np.mean(mag_m[:, wide_mask], axis=1),
                np.mean(mag_s[:, wide_mask], axis=1),
            ]
        )
        nov = np.zeros(n_frames, dtype=np.float64)
        for i in range(w_f, n_frames - w_f, max(1, int(0.25 * env_sr))):
            prev_m = np.mean(band_e[i - w_f : i], axis=0)
            next_m = np.mean(band_e[i : i + w_f], axis=0)
            nov[i] = float(np.linalg.norm(next_m - prev_m) / (np.linalg.norm(prev_m) + 1e-6))
        nz = nov[nov > 0]
        thr = float(np.percentile(nz, 88)) if len(nz) > 4 else 999.0
        last_sec_t = -99.0
        for i in range(w_f, n_frames - w_f):
            if nov[i] >= thr and nov[i] >= nov[max(0, i - 1)] and nov[i] >= nov[min(n_frames - 1, i + 1)]:
                t_sec = round(i / env_sr, 2)
                if t_sec - last_sec_t >= 8.0 and 4.0 <= t_sec <= duration - 4.0:
                    sections.append({"t": t_sec, "novelty": round(float(nov[i]), 3)})
                    last_sec_t = t_sec

    return {
        "bpm": round(best_bpm, 1),
        "phase_s": phase_s,
        "beats": beats,
        "downbeats": downbeats,
        "sections": sections,
    }


def ensure_default_audio_assets(
    audio_dir: Path = ASSETS_AUDIO_V3_DIR,
    custom_dir: Path = ASSETS_AUDIO_CUSTOM_DIR,
) -> dict[str, Path]:
    """确保多风格 BGM（8 套）与 39 类多材质微音效 WAV 资产存在；优先命中本地 custom 真实录音。"""
    audio_dir.mkdir(parents=True, exist_ok=True)
    builders = {
        "bgm_groove_tech": _synth_bgm_groove_tech,
        "bgm_business_pulse": _synth_bgm_business_pulse,
        "bgm_warm_story": _synth_bgm_warm_story,
        "bgm_cinematic_epic": _synth_bgm_cinematic_epic,
        "bgm_clean_minimal": _synth_bgm_clean_minimal,
        "bgm_indie_vibe": _synth_bgm_indie_vibe,
        "bgm_phonk_showreel": _synth_bgm_phonk_showreel,
        "bgm_nudisco_ui": _synth_bgm_nudisco_ui,
        "wood_tap": _synth_wood_tap,
        "soft_thud": _synth_soft_thud,
        "pop_card": _synth_pop_card,
        "whoosh_cut": _synth_whoosh_cut,
        "swoosh_reverse": _synth_swoosh_reverse,
        "paper_rustle": _synth_paper_rustle,
        "camera_shutter": _synth_camera_shutter,
        "ui_click": _synth_ui_click,
        "tick_roll": _synth_tick_roll,
        "msg_pop": _synth_msg_pop,
        "bumper_hit": _synth_bumper_hit,
        "strike_slash": _synth_strike_slash,
        "riser_hit": _synth_riser_hit,
        "highlight_chime": _synth_highlight_chime,
        "cash_chime": _synth_cash_chime,
        "scan_ping": _synth_scan_ping,
        "warm_swell": _synth_warm_swell,
        "keyboard_burst": _synth_keyboard_burst,
        "stamp_slam": _synth_stamp_slam,
        "laser_zap": _synth_laser_zap,
        "glitch_spark": _synth_glitch_spark,
        "page_flip": _synth_page_flip,
        "marker_swipe": _synth_marker_swipe,
        "glass_ting": _synth_glass_ting,
        "bass_drop": _synth_bass_drop,
        "clock_tick": _synth_clock_tick,
        "success_chord": _synth_success_chord,
        "error_buzz": _synth_error_buzz,
        "bubble_pop": _synth_bubble_pop,
        "whip_pan": _synth_whip_pan,
        "digital_telemetry": _synth_digital_telemetry,
        "coin_cascade": _synth_coin_cascade,
        "pen_click": _synth_pen_click,
        "shutter_burst": _synth_shutter_burst,
        "magic_shimmer": _synth_magic_shimmer,
        "heartbeat_pulse": _synth_heartbeat_pulse,
        "micro_pop_soft": _synth_micro_pop_soft,
        "card_snap_crisp": _synth_card_snap_crisp,
        "air_slide_soft": _synth_air_slide_soft,
    }
    paths: dict[str, Path] = {}
    for name, fn in builders.items():
        # 若在 assets/audio/custom/ 存在真实录音素材，自动优先使用
        custom_hit: Path | None = None
        if custom_dir.exists():
            for ext in (".wav", ".mp3", ".flac", ".m4a"):
                cand = custom_dir / f"{name}{ext}"
                if cand.is_file():
                    custom_hit = cand
                    break
        if custom_hit is not None:
            paths[name] = custom_hit
            continue

        p = audio_dir / f"{name}.wav"
        if not p.is_file():
            _write_stereo_wav(p, fn(SAMPLE_RATE), SAMPLE_RATE)
        paths[name] = p
    return paths


def get_custom_audio_summary(custom_dir: Path = ASSETS_AUDIO_CUSTOM_DIR) -> dict[str, Any]:
    """统计 assets/audio/custom/ 下已覆盖的真实 BGM 与真实 Foley SFX 列表。"""
    bgm_slots: list[str] = []
    sfx_slots: list[str] = []
    if custom_dir.exists():
        for p in sorted(custom_dir.iterdir()):
            if not p.is_file() or p.suffix.lower() not in (".wav", ".mp3", ".flac", ".m4a"):
                continue
            if p.stem.startswith("bgm_"):
                bgm_slots.append(p.stem)
            else:
                sfx_slots.append(p.stem)
    return {
        "custom_bgm_count": len(bgm_slots),
        "custom_bgm": bgm_slots,
        "custom_sfx_count": len(sfx_slots),
        "custom_sfx": sfx_slots,
    }


def _snap_bgm_switch_time(
    t: float,
    chapters: list[dict[str, Any]],
    pause_windows: list[tuple[float, float]] | None,
) -> float:
    """将 BGM 段落切换点自动吸附至章节起点（±2.0s）或附近 >=0.35s 停顿气口（±1.5s）。"""
    best_t = t
    best_d = 2.05
    for ch in chapters or []:
        ct = float(ch.get("start", -99.0))
        if ct > 0.3 and abs(ct - t) < best_d:
            best_d = abs(ct - t)
            best_t = ct
    if best_d <= 2.0:
        return round(best_t, 3)

    best_p = t
    best_pd = 1.55
    for p_st, p_ed in pause_windows or []:
        if (p_ed - p_st) >= 0.35:
            mid = 0.5 * (p_st + p_ed)
            if abs(mid - t) < best_pd:
                best_pd = abs(mid - t)
                best_p = mid
    if best_pd <= 1.5:
        return round(best_p, 3)
    return round(t, 3)


def resolve_bgm_plan(
    storyboard: dict[str, Any],
    duration: float,
    audio_dir: Path = ASSETS_AUDIO_V3_DIR,
    *,
    custom_dir: Path = ASSETS_AUDIO_CUSTOM_DIR,
    pause_windows: list[tuple[float, float]] | None = None,
    warn_on_fallback: bool = True,
) -> list[dict[str, Any]]:
    """解析单风格或多情绪分段 BGM 计划（优先 custom 真实曲目、支持 section_energy/stereo_width 与智能切点吸附）。"""
    audio_cfg = storyboard.get("audio") or {}
    if not bool(audio_cfg.get("bgm_enabled", True)):
        return []
    default_vol = float(audio_cfg.get("bgm_volume", 0.14))
    chapters = storyboard.get("chapters") or []

    raw_segs = audio_cfg.get("bgm_segments")
    if isinstance(raw_segs, list) and raw_segs:
        sorted_segs = sorted(raw_segs, key=lambda x: float(x.get("start", 0.0)))
        plan: list[dict[str, Any]] = []
        for idx_s, seg in enumerate(sorted_segs):
            st = max(0.0, float(seg.get("start", 0.0)))
            ed = min(duration, float(seg.get("end", duration)))
            if idx_s > 0 and seg.get("snap", True) and (chapters or pause_windows):
                snapped = _snap_bgm_switch_time(st, chapters, pause_windows)
                if plan and snapped > float(plan[-1]["start"]) + 0.5 and snapped < ed - 0.5:
                    plan[-1]["end"] = snapped
                    st = snapped
            if ed - st < 0.5:
                continue
            custom_p = seg.get("path")
            style = str(seg.get("style", "business_pulse"))
            if custom_p and Path(custom_p).is_file():
                p: Path | None = Path(custom_p)
                is_fb = False
            else:
                p, is_fb = resolve_bgm_file(
                    style,
                    custom_dir=custom_dir,
                    audio_dir=audio_dir,
                    warn_on_fallback=warn_on_fallback,
                )
            if p is None or not p.is_file():
                continue
            energy = str(seg.get("section_energy") or "body").lower().strip()
            if energy not in BGM_SECTION_ENERGY_GAIN:
                energy = "body"
            sw = float(np.clip(float(seg.get("stereo_width", 1.0)), 0.45, 1.15))
            plan.append(
                {
                    "start": round(st, 3),
                    "end": round(ed, 3),
                    "path": str(p),
                    "volume": float(seg.get("volume", default_vol)),
                    "style": style,
                    "section_energy": energy,
                    "stereo_width": round(sw, 3),
                    "is_synth_fallback": is_fb,
                }
            )
        if plan:
            return plan

    custom_bgm = audio_cfg.get("bgm_path")
    style = str(audio_cfg.get("bgm_style", "tech_groove"))
    if custom_bgm and Path(custom_bgm).is_file():
        bgm_path: Path | None = Path(custom_bgm)
        is_fb = False
    else:
        bgm_path, is_fb = resolve_bgm_file(
            style,
            custom_dir=custom_dir,
            audio_dir=audio_dir,
            warn_on_fallback=warn_on_fallback,
        )
    if default_vol <= 0.0 or bgm_path is None or not bgm_path.is_file():
        return []
    return [
        {
            "start": 0.0,
            "end": round(duration, 3),
            "path": str(bgm_path),
            "volume": default_vol,
            "style": style,
            "section_energy": str(audio_cfg.get("section_energy") or "body"),
            "stereo_width": float(np.clip(float(audio_cfg.get("stereo_width", 1.0)), 0.45, 1.15)),
            "is_synth_fallback": is_fb,
        }
    ]


# =====================================================================
# 广播级自适应降噪与无损动态人声母带链（彻底消除沙沙噪点放大与削波失真）
# =====================================================================


def _measure_mono_voice_stats(mono: np.ndarray, sr: int = SAMPLE_RATE) -> dict[str, float]:
    """统计单声道人声的整体 RMS、有效说话段 RMS、底噪分位（p05/p10）与信噪比 SNR。"""
    if len(mono) < 64:
        return {"rms_db": -90.0, "speech_rms_db": -90.0, "noise_p05_db": -90.0, "noise_p10_db": -90.0, "p90_db": -90.0, "snr_db": 0.0}
    win = max(64, int(0.05 * sr))
    n_blk = len(mono) // win
    if n_blk < 2:
        rms_db = float(20.0 * np.log10(np.sqrt(np.mean(mono * mono)) + 1e-12))
        return {"rms_db": round(rms_db, 2), "speech_rms_db": round(rms_db, 2), "noise_p05_db": round(rms_db, 2), "noise_p10_db": round(rms_db, 2), "p90_db": round(rms_db, 2), "snr_db": 0.0}

    blks = mono[: n_blk * win].reshape(n_blk, win)
    rms_blk = np.sqrt(np.mean(blks * blks, axis=1)) + 1e-12
    db = 20.0 * np.log10(rms_blk)
    p05, p10, p50, p90 = [float(v) for v in np.percentile(db, [5, 10, 50, 90])]
    rms_db = float(20.0 * np.log10(np.sqrt(np.mean(mono * mono)) + 1e-12))
    active = blks[db >= max(p50 - 6.0, p05 + 6.0)]
    speech_rms_db = float(20.0 * np.log10(np.sqrt(np.mean(active * active)) + 1e-12)) if len(active) > 0 else rms_db
    return {
        "rms_db": round(rms_db, 2),
        "speech_rms_db": round(speech_rms_db, 2),
        "noise_p05_db": round(p05, 2),
        "noise_p10_db": round(p10, 2),
        "p90_db": round(p90, 2),
        "snr_db": round(p90 - p05, 2),
    }


def _soft_stft_wiener_denoise(
    mono: np.ndarray,
    sr: int = SAMPLE_RATE,
    max_atten_db: float = 11.0,
    oversub: float = 1.45,
) -> np.ndarray:
    """自适应时频双平滑柔和 Wiener 稳态底噪抑制。

    直接从音频最安静的 5% 有效帧建模真实房间底噪功率谱（无论是空调低频嗡嗡、风扇中频还是
    48kbps AAC 高频沙沙嘶声均能精准跟踪），通过 3-tap 频域平滑 + 非对称时域平滑 + 增益地板，
    避免传统谱减产生的金属/水下电音伪影。
    """
    n = len(mono)
    n_fft = 2048
    hop = 512
    if n < n_fft * 2 or max_atten_db <= 0.5:
        return mono

    window = np.hanning(n_fft).astype(np.float64)
    pad_x = np.pad(mono.astype(np.float64), (n_fft, n_fft))
    n_frames = (len(pad_x) - n_fft) // hop + 1
    frames = (
        np.lib.stride_tricks.as_strided(
            pad_x,
            shape=(n_frames, n_fft),
            strides=(pad_x.strides[0] * hop, pad_x.strides[0]),
        )
        * window[None, :]
    )
    S = np.fft.rfft(frames, axis=1)
    mag2 = np.abs(S) ** 2
    frame_e = np.mean(mag2, axis=1)

    valid = frame_e > 1e-10
    if np.sum(valid) < 8:
        return mono

    # 取最安静 5% 有效帧的中位数谱作为稳态底噪模型
    quiet_thr = float(np.percentile(frame_e[valid], 5))
    quiet_mask = valid & (frame_e <= quiet_thr)
    if np.sum(quiet_mask) < 3:
        return mono
    noise_psd = np.median(mag2[quiet_mask], axis=0)

    g_min = float(10.0 ** (-abs(max_atten_db) / 20.0))
    snr_post = mag2 / (noise_psd[None, :] * oversub + 1e-12)
    gain_raw = np.clip((snr_post - 1.0) / np.maximum(snr_post, 1e-6), g_min, 1.0)

    # 频域 3-tap 柔和滤波，抹平孤立频点避免 musical noise
    gain = np.copy(gain_raw)
    gain[:, 1:-1] = 0.25 * gain_raw[:, :-2] + 0.50 * gain_raw[:, 1:-1] + 0.25 * gain_raw[:, 2:]

    # 时域非对称递归平滑（人声起音快保留清晰字头，尾音衰减慢顺滑无斩断）
    for i in range(1, n_frames):
        alpha = np.where(gain[i] > gain[i - 1], 0.68, 0.32)
        gain[i] = gain[i - 1] * (1.0 - alpha) + gain[i] * alpha

    frames_out = np.fft.irfft(S * gain, n=n_fft, axis=1) * window[None, :]
    out = np.zeros(len(pad_x), dtype=np.float64)
    wsum = np.zeros(len(pad_x), dtype=np.float64)
    w2 = window * window
    for i in range(n_frames):
        st = i * hop
        out[st : st + n_fft] += frames_out[i]
        wsum[st : st + n_fft] += w2

    clean = out / np.maximum(wsum, 1e-8)
    return clean[n_fft : n_fft + n].astype(np.float32)


def _soft_downward_expander(
    mono: np.ndarray,
    sr: int = SAMPLE_RATE,
    thresh_db: float = -34.0,
    max_atten_db: float = 6.0,
) -> np.ndarray:
    """柔和向下扩展器：仅在低于说话电平的停顿气口平滑衰减残余底噪，绝不硬切断音。"""
    n = len(mono)
    if n < 256 or max_atten_db <= 0.2:
        return mono
    win = max(64, int(0.02 * sr))
    pad = (win - (n % win)) % win
    blks = np.pad(mono.astype(np.float64), (0, pad)).reshape((-1, win))
    rms = np.sqrt(np.mean(blks * blks, axis=1)) + 1e-12
    db = 20.0 * np.log10(rms)

    # 12dB 宽柔和拐点 smoothstep 过渡
    t = np.clip((db - (thresh_db - 12.0)) / 12.0, 0.0, 1.0)
    t = t * t * (3.0 - 2.0 * t)
    target_db = -(1.0 - t) * max_atten_db

    # 极快起音保护字头，平缓释放保留自然气口
    sm = np.empty_like(target_db)
    cur = float(target_db[0])
    for i, val in enumerate(target_db):
        alpha = 0.70 if val > cur else 0.14
        cur = cur + (float(val) - cur) * alpha
        sm[i] = cur

    gain = np.repeat(10.0 ** (sm / 20.0), win)[:n].astype(np.float32)
    return (mono * gain).astype(np.float32)


def extract_mastered_voice(
    cut_video_path: Path,
    out_voice_wav: Path | None = None,
    duration: float | None = None,
    audio_cfg: dict[str, Any] | None = None,
    return_metrics: bool = False,
) -> np.ndarray | tuple[np.ndarray, dict[str, Any]]:
    """对口播原声执行自适应降噪 + 温和音色清理 + 无失真轻压缩 + 标准响度校准，返回立体声 f32 数组。"""
    ffmpeg_bin, _ = resolve_ffmpeg_binaries()
    cfg = audio_cfg or {}
    denoise_mode = str(cfg.get("voice_denoise", "auto")).lower().strip()
    mastering_enabled = bool(cfg.get("voice_mastering", True))

    # 1. 先单声道解码原声并测量原始底噪/信噪比（避免立体声下混 3dB 偏差且提速 2x）
    raw_cmd = [
        ffmpeg_bin,
        "-v",
        "error",
        "-i",
        str(cut_video_path),
        "-vn",
        "-ac",
        "1",
        "-ar",
        str(SAMPLE_RATE),
        "-f",
        "f32le",
        "-",
    ]
    res_raw = subprocess.run(raw_cmd, capture_output=True)
    if res_raw.returncode == 0 and len(res_raw.stdout) >= 4:
        raw_mono = np.frombuffer(res_raw.stdout, dtype=np.float32).copy()
    else:
        n = max(1, int(round((duration or 1.0) * SAMPLE_RATE)))
        raw_mono = np.zeros(n, dtype=np.float32)

    raw_stats = _measure_mono_voice_stats(raw_mono, SAMPLE_RATE)

    if not mastering_enabled or float(np.max(np.abs(raw_mono))) < 1e-5:
        mono = raw_mono
        applied_mode = "bypass"
    else:
        nf_db = raw_stats["noise_p05_db"]
        studio_clean_post = False
        if denoise_mode == "off":
            wiener_atten, oversub, exp_atten = 0.0, 1.0, 0.0
            applied_mode = "off"
            studio_clean_post = True
        elif denoise_mode == "light":
            wiener_atten, oversub, exp_atten = 7.5, 1.30, 3.5
            applied_mode = "light"
        elif denoise_mode == "medium":
            wiener_atten, oversub, exp_atten = 13.0, 1.65, 6.5
            applied_mode = "medium"
        else:
            if nf_db <= -62.0 and raw_stats["snr_db"] >= 45.0:
                # 录音棚/高保真大模型 TTS 纯净干声：跳过谱减与扩展器，避免吃掉气口与高频空气感
                wiener_atten, oversub, exp_atten = 0.0, 1.0, 0.0
                applied_mode = "auto_studio_clean"
                studio_clean_post = True
            elif nf_db <= -55.0:
                wiener_atten, oversub, exp_atten = 6.0, 1.20, 2.5
                applied_mode = "auto_clean"
            elif nf_db <= -38.0:
                wiener_atten, oversub, exp_atten = 12.5, 1.65, 6.0
                applied_mode = "auto_moderate"
            else:
                wiener_atten, oversub, exp_atten = 14.5, 1.80, 7.5
                applied_mode = "auto_strong"

        # 2. 黄金母带顺序 A：先在原始线性动态上切次声 + 自适应柔和 STFT Wiener 稳态降噪
        #    （必须先降噪再压缩！避免压缩器先把底噪和人声拉近导致降噪失效或产生泵浦沙沙声）
        hp_freq = 55 if studio_clean_post else 85
        hp_cmd = [
            ffmpeg_bin,
            "-v",
            "error",
            "-i",
            str(cut_video_path),
            "-vn",
            "-af",
            f"highpass=f={hp_freq}:poles=2",
            "-ac",
            "1",
            "-ar",
            str(SAMPLE_RATE),
            "-f",
            "f32le",
            "-",
        ]
        res_hp = subprocess.run(hp_cmd, capture_output=True)
        mono = (
            np.frombuffer(res_hp.stdout, dtype=np.float32).copy()
            if res_hp.returncode == 0 and len(res_hp.stdout) >= 4
            else raw_mono
        )

        if wiener_atten > 0.5:
            mono = _soft_stft_wiener_denoise(mono, SAMPLE_RATE, max_atten_db=wiener_atten, oversub=oversub)

        # 3. 黄金母带顺序 B：干净干声仅做透明防削波保护；带房间底噪录音做温和音色清理 + 去齿音 + 轻压缩
        if studio_clean_post:
            post_af = "lowpass=f=18500:poles=2,alimiter=limit=0.90:attack=5:release=60:level=false"
        else:
            post_af = (
                "equalizer=f=240:t=q:w=1.2:g=-1.5,"
                "equalizer=f=2800:t=q:w=1.5:g=0.8,"
                "deesser=i=0.22:m=0.35:f=0.5:s=o,"
                "lowpass=f=13500:poles=2,"
                "acompressor=threshold=-16dB:ratio=1.8:attack=15:release=160:knee=4:makeup=1.08,"
                "alimiter=limit=0.89:attack=5:release=60:level=false"
            )
        post_cmd = [
            ffmpeg_bin,
            "-v",
            "error",
            "-f",
            "f32le",
            "-ar",
            str(SAMPLE_RATE),
            "-ac",
            "1",
            "-i",
            "pipe:0",
            "-af",
            post_af,
            "-f",
            "f32le",
            "-",
        ]
        res_post = subprocess.run(post_cmd, input=mono.astype("<f4").tobytes(), capture_output=True)
        if res_post.returncode == 0 and len(res_post.stdout) >= 4:
            mono = np.frombuffer(res_post.stdout, dtype=np.float32).copy()

        # 4. 柔和向下扩展器：仅在低于说话声的纯停顿间隙平滑衰减残余底噪，无生硬切音感
        mid_stats = _measure_mono_voice_stats(mono, SAMPLE_RATE)
        if exp_atten > 0.2 and mid_stats["snr_db"] > 8.0:
            exp_thresh = min(-26.0, mid_stats["p90_db"] - 21.0)
            mono = _soft_downward_expander(mono, SAMPLE_RATE, thresh_db=exp_thresh, max_atten_db=exp_atten)

        # 5. 广播级目标说话响度平滑校准（目标说话有效段 RMS = -15.5 dBFS ≈ -16 LUFS）
        #    限制最大补益 <= +7.5dB，防止极小声录音被强行拉起底噪
        post_stats = _measure_mono_voice_stats(mono, SAMPLE_RATE)
        target_speech_db = float(cfg.get("voice_target_db", -15.5))
        cur_sp_db = post_stats["speech_rms_db"]
        if -55.0 < cur_sp_db < -3.0:
            delta_db = float(np.clip(target_speech_db - cur_sp_db, -6.0, 7.5))
            gain = float(10.0 ** (delta_db / 20.0))
            mono = (mono * gain).astype(np.float32)

        # 6. 柔和防削波真峰保护（仅对极少数超过 0.85 的瞬态峰做温和软拐点）
        pk = float(np.max(np.abs(mono)))
        if pk > 0.86:
            knee = 0.82
            excess = np.maximum(0.0, np.abs(mono) - knee)
            compressed = knee + 0.08 * np.tanh(excess / 0.08)
            mono = (np.sign(mono) * np.where(np.abs(mono) > knee, compressed, np.abs(mono))).astype(np.float32)

    if duration is not None:
        target_n = max(1, int(round(duration * SAMPLE_RATE)))
        if len(mono) < target_n:
            mono = np.pad(mono, (0, target_n - len(mono)))
        else:
            mono = mono[:target_n]

    final_stats = _measure_mono_voice_stats(mono, SAMPLE_RATE)
    voice = np.column_stack([mono, mono]).astype(np.float32)

    if out_voice_wav is not None:
        _write_stereo_wav(out_voice_wav, voice, SAMPLE_RATE)

    if return_metrics:
        metrics = {
            "denoise_mode": applied_mode,
            "raw": raw_stats,
            "mastered": final_stats,
            "snr_gain_db": round(final_stats["snr_db"] - raw_stats["snr_db"], 2),
        }
        return voice, metrics
    return voice


# =====================================================================
# 内容与情绪驱动的克制精选微音效编排引擎（拒绝“为了配音而配音”）
# =====================================================================


def _mood_at_time(bgm_plan: list[dict[str, Any]], t: float) -> str:
    for idx, seg in enumerate(bgm_plan):
        st, ed = float(seg["start"]), float(seg["end"])
        is_last = idx == len(bgm_plan) - 1
        if (st <= t < ed) or (is_last and st <= t <= ed):
            return str(seg.get("style", "business_pulse"))
    return str(bgm_plan[0].get("style", "business_pulse")) if bgm_plan else "business_pulse"


def _adapt_sfx_to_mood(name: str, mood: str, scene_tpl: str = "") -> str | None:
    """将泛用音效按当前情绪氛围与场景题材路由到真正契合的材质音色（必要时留白返回 None）。"""
    is_warm = mood in ("warm_story", "felt_piano", "humanist_hope") or scene_tpl == "letter_ui"
    is_epic = mood in ("cinematic_epic", "investigative_doc")
    is_minimal = mood in ("clean_minimal", "lofi_editorial", "silicon_minimal", "science_pulse", "chill_jazz", "deep_ambient")

    if is_warm:
        # 温情走心段落禁用塑料电子 pop/tick/scan，改用自然纸张、暖弦或留白
        if name in ("pop_card", "tick_roll", "ui_click", "scan_ping"):
            return None
        if name == "whoosh_cut":
            return "warm_swell"
        if name == "highlight_chime":
            return "warm_swell"
        return name

    if is_epic:
        if name == "pop_card":
            return "soft_thud"
        if name == "tick_roll":
            return "soft_thud"
        return name

    if is_minimal:
        if name == "pop_card":
            return "wood_tap"
        return name

    # 默认 business_pulse / tech_groove：优先用温润木敲/软落定替换高频塑料 pop_card
    if name == "pop_card":
        return "wood_tap" if scene_tpl not in ("hero_callout", "person_callout") else "soft_thud"
    return name


def _normalize_sfx_master_volume(audio_cfg: dict[str, Any]) -> float:
    """将 sfx_volume 约束在“配合人声、绝不喧宾夺主”的健康区间（保留 raw 逃生口）。"""
    raw_vol = float(audio_cfg.get("sfx_volume", 0.22))
    if str(audio_cfg.get("sfx_mix_mode", "balanced")).lower() == "raw":
        return max(0.0, min(1.0, raw_vol))
    # 兼容历史 storyboard（旧版默认写 0.44~0.50）：柔和映射至 0.22~0.28，确保永远退居人声之下
    if raw_vol <= 0.24:
        return max(0.0, raw_vol)
    return round(min(0.28, 0.22 + (raw_vol - 0.24) * 0.20), 4)


def _scan_project_sfx_assets(project_dir: Path | None) -> dict[str, Path]:
    """扫描项目专属音效目录 projects/<name>/assets/sfx/（允许覆盖内置槽位或按文件名/stem 直接调用）。"""
    found: dict[str, Path] = {}
    if project_dir is None:
        return found
    sfx_dir = Path(project_dir) / "assets" / "sfx"
    if not sfx_dir.is_dir():
        return found
    for p in sorted(sfx_dir.rglob("*")):
        if not p.is_file() or p.suffix.lower() not in (".wav", ".mp3", ".ogg", ".flac", ".m4a"):
            continue
        found[p.stem] = p
        rel = p.relative_to(project_dir).as_posix()
        found[rel] = p
    return found


def _resolve_custom_sfx_file(raw_ref: str, project_dir: Path | None) -> Path | None:
    if not raw_ref:
        return None
    p = Path(raw_ref)
    if p.is_file():
        return p
    if project_dir is not None:
        cand = (Path(project_dir) / raw_ref).resolve()
        if cand.is_file():
            return cand
        cand2 = (Path(project_dir) / "assets" / "sfx" / raw_ref).resolve()
        if cand2.is_file():
            return cand2
    return None


def _extract_silence_intervals(storyboard: dict[str, Any]) -> list[tuple[float, float]]:
    """收集标记了 sfx_silence: true 的镜头区间（金句/口语模仿绝对留白区）。"""
    out: list[tuple[float, float]] = []
    for sc in storyboard.get("scenes") or []:
        if not isinstance(sc, dict):
            continue
        data = sc.get("data") or {}
        if bool(sc.get("sfx_silence")) or bool(data.get("sfx_silence")):
            st = float(sc.get("start", 0.0))
            ed = float(sc.get("end", st))
            if ed > st:
                out.append((st, ed))
    return out


def _in_intervals(t: float, intervals: list[tuple[float, float]]) -> bool:
    return any(st <= t <= ed for st, ed in intervals)


def _has_pause_before(
    t: float,
    storyboard: dict[str, Any],
    pause_windows: list[tuple[float, float]] | None = None,
    min_pause_sec: float = 0.45,
) -> bool:
    """检查时刻 t 前方是否存在 >= min_pause_sec 的停顿气口（用于决定 section_riser_hit vs news_pause_stinger）。"""
    for p_st, p_ed in pause_windows or []:
        if (p_ed - p_st) >= min_pause_sec and -0.25 <= (t - p_ed) <= 0.65:
            return True
    audio_cfg = storyboard.get("audio") or {}
    for pw in audio_cfg.get("pause_windows") or []:
        if isinstance(pw, dict):
            p_st, p_ed = float(pw.get("start", 0.0)), float(pw.get("end", 0.0))
        elif isinstance(pw, (list, tuple)) and len(pw) >= 2:
            p_st, p_ed = float(pw[0]), float(pw[1])
        else:
            continue
        if (p_ed - p_st) >= min_pause_sec and -0.25 <= (t - p_ed) <= 0.65:
            return True
    subs = storyboard.get("subtitles") or []
    if isinstance(subs, list) and subs:
        prev_end: float | None = None
        for s in subs:
            if not isinstance(s, dict):
                continue
            s_st = float(s.get("start", 0.0))
            s_ed = float(s.get("end", 0.0))
            if s_st >= t - 0.15:
                if prev_end is not None and (s_st - prev_end) >= min_pause_sec:
                    return True
                break
            prev_end = max(prev_end or 0.0, s_ed)
    return False


def derive_motion_cues(
    storyboard: dict[str, Any],
    *,
    duration: float | None = None,
    pause_windows: list[tuple[float, float]] | None = None,
) -> list[dict[str, Any]]:
    """契约 X5 自动推导器：读取 7 个新原语时间锚点与 enter_transition，输出高精准 SFX 配方 cues。"""
    derived: list[dict[str, Any]] = []
    scenes = storyboard.get("scenes") or []
    media_layout = storyboard.get("_media_layout") or {}
    media_clips_by_id = {
        str(c.get("id")): c for c in (storyboard.get("media_clips") or []) if isinstance(c, dict) and c.get("id")
    }
    prev_theme: str | None = None

    for idx, sc in enumerate(scenes):
        if not isinstance(sc, dict):
            continue
        st = float(sc.get("start", 0.0))
        ed = float(sc.get("end", st))
        tpl = str(sc.get("template", "")).strip()
        theme = str(sc.get("theme", "")).strip()
        data = sc.get("data") or {}
        if not isinstance(data, dict):
            data = {}
        is_silent = bool(sc.get("sfx_silence")) or bool(data.get("sfx_silence"))

        # 0. 转场语法（enter_transition: radial_wipe / curtain_up 明暗翻转）
        trans = sc.get("enter_transition")
        if isinstance(trans, dict) and not is_silent and st > 0.15:
            kind = str(trans.get("kind") or "").lower().strip()
            if kind in ("radial_wipe", "curtain_up"):
                if _has_pause_before(st, storyboard, pause_windows=pause_windows, min_pause_sec=0.45):
                    derived.append({
                        "t": st,
                        "recipe": "news_pause_stinger",
                        "group_id": f"x5_trans_{idx}",
                        "_derived": True,
                        "reason": f"x5_scene_{idx}_{kind}_stinger",
                    })
                else:
                    derived.append({
                        "t": st,
                        "recipe": "section_riser_hit",
                        "group_id": f"x5_trans_{idx}",
                        "_derived": True,
                        "reason": f"x5_scene_{idx}_{kind}_riser",
                    })
        prev_theme = theme or prev_theme

        if is_silent:
            continue

        # 1. kinetic_stamp_pop -> kinetic_char_pop_burst / counter_roll_ticks / bubble_soft
        if tpl == "kinetic_stamp_pop":
            tokens = data.get("tokens")
            steps: list[float] = []
            if isinstance(tokens, list) and tokens:
                for tk in tokens:
                    if isinstance(tk, dict) and tk.get("at") is not None:
                        steps.append(float(tk["at"]))
            elif data.get("start_at") is not None:
                start_at = float(data["start_at"])
                stagger = float(data.get("stagger_ms") or 90.0) / 1000.0
                text = str(data.get("text") or "")
                n_tok = max(1, min(6, len(text.strip()) or 4))
                steps = [round(start_at + i * stagger, 4) for i in range(n_tok)]
            if steps:
                derived.append({
                    "t": steps[0],
                    "recipe": "kinetic_char_pop_burst",
                    "steps": steps[:6],
                    "group_id": f"x5_stamp_{idx}",
                    "_derived": True,
                    "reason": f"x5_scene_{idx}_kinetic_stamp",
                })
            counter = data.get("counter")
            if isinstance(counter, dict) and counter.get("at") is not None:
                c_at = float(counter["at"])
                c_dur = max(0.3, float(counter.get("dur_ms") or 1000.0) / 1000.0)
                c_steps = [round(c_at + c_dur * f, 4) for f in (0.05, 0.25, 0.48, 0.72, 0.96)]
                derived.append({
                    "t": c_at,
                    "recipe": "counter_roll_ticks",
                    "steps": c_steps,
                    "group_id": f"x5_counter_{idx}",
                    "_derived": True,
                    "reason": f"x5_scene_{idx}_counter_roll",
                })
            if data.get("subline_at") is not None:
                derived.append({
                    "t": float(data["subline_at"]),
                    "recipe": "bubble_soft",
                    "_derived": True,
                    "reason": f"x5_scene_{idx}_subline",
                })

        # 2. card_stack_3d -> card_3d_lift_stack
        elif tpl == "card_stack_3d":
            lift_t = data.get("separate_at") if data.get("separate_at") is not None else data.get("tilt_at")
            if lift_t is None:
                lift_t = st + 0.15
            pills_steps: list[float] = []
            if data.get("pills_at") is not None:
                p_at = float(data["pills_at"])
                p_stag = float(data.get("pill_stagger_ms") or 100.0) / 1000.0
                n_pills = min(4, max(1, len(data.get("layers") or [1, 2, 3])))
                pills_steps = [round(p_at + i * p_stag, 4) for i in range(n_pills)]
            derived.append({
                "t": float(lift_t),
                "recipe": "card_3d_lift_stack",
                "steps": pills_steps,
                "group_id": f"x5_stack_{idx}",
                "_derived": True,
                "reason": f"x5_scene_{idx}_card_stack",
            })

        # 3. card_flip_reveal -> card_flip_3d_compound (第 2 张起自动 -3dB / rate 1.05 / 声像偏移) + zoom_handoff
        elif tpl == "card_flip_reveal":
            raw_flip = data.get("flip_at")
            flip_ms = float(data.get("flip_ms") or 400.0)
            stagger_ms = float(data.get("stagger_ms") or 200.0)
            cards = data.get("cards")
            variant = str(data.get("variant") or "pair").lower()
            n_cards = len(cards) if isinstance(cards, list) and cards else (1 if variant == "single" else (3 if variant == "triple" else 2))
            flip_times: list[float] = []
            if isinstance(raw_flip, list) and raw_flip:
                flip_times = [float(x) for x in raw_flip]
            elif raw_flip is not None:
                base_f = float(raw_flip)
                flip_times = [round(base_f + k * (stagger_ms / 1000.0), 4) for k in range(n_cards)]
            for k, ft in enumerate(flip_times):
                t_apex = round(ft + (flip_ms * 0.5 / 1000.0), 4)
                derived.append({
                    "t": t_apex,
                    "recipe": "card_flip_3d_compound",
                    "card_index": k,
                    "group_id": f"x5_flip_{idx}_c{k}",
                    "_derived": True,
                    "reason": f"x5_scene_{idx}_card_flip_{k}",
                })
            zh = data.get("zoom_handoff")
            if isinstance(zh, dict) and zh.get("at") is not None:
                derived.append({
                    "t": float(zh["at"]),
                    "recipe": "framed_media_glide",
                    "gain": 0.58,
                    "_derived": True,
                    "reason": f"x5_scene_{idx}_zoom_handoff",
                })

        # 4. framed_media_callout -> framed_media_glide / micro_tick / bubble_soft
        elif tpl == "framed_media_callout":
            clip_id = str(data.get("clip_id") or "")
            glide_t = st
            if clip_id and clip_id in media_layout and media_layout[clip_id].get("start") is not None:
                glide_t = float(media_layout[clip_id]["start"])
            elif clip_id and clip_id in media_clips_by_id and media_clips_by_id[clip_id].get("start") is not None:
                glide_t = float(media_clips_by_id[clip_id]["start"])
            derived.append({
                "t": glide_t,
                "recipe": "framed_media_glide",
                "_derived": True,
                "reason": f"x5_scene_{idx}_framed_glide",
            })
            pills = data.get("pills")
            if isinstance(pills, list):
                p_times = [float(p["at"]) for p in pills if isinstance(p, dict) and p.get("at") is not None]
                if len(p_times) >= 2:
                    derived.append({
                        "t": p_times[0],
                        "recipe": "micro_tick",
                        "steps": p_times[:6],
                        "group_id": f"x5_pills_{idx}",
                        "_derived": True,
                        "reason": f"x5_scene_{idx}_pills_ticks",
                    })
                elif len(p_times) == 1:
                    derived.append({
                        "t": p_times[0],
                        "recipe": "micro_tick",
                        "_derived": True,
                        "reason": f"x5_scene_{idx}_pill_0",
                    })
            outer = data.get("outer")
            if isinstance(outer, dict):
                callout = outer.get("callout")
                if isinstance(callout, dict) and callout.get("at") is not None:
                    derived.append({
                        "t": float(callout["at"]),
                        "recipe": "bubble_soft",
                        "_derived": True,
                        "reason": f"x5_scene_{idx}_outer_callout",
                    })

        # 5. parallax_wall_hero -> hook_bg_drift_reveal + kinetic_char_pop_burst + shift/kpi
        elif tpl == "parallax_wall_hero":
            title = data.get("title")
            t_steps: list[float] = []
            if isinstance(title, dict) and isinstance(title.get("tokens"), list):
                t_steps = [float(tk["at"]) for tk in title["tokens"] if isinstance(tk, dict) and tk.get("at") is not None]
            # 优先将开屏空气滑音峰值对齐至主标题首字落点（如 0.4s/1.2s），确保 0s 附近既有零前导气流感又无负预滚滞后
            if t_steps:
                hero_t = t_steps[0]
            elif data.get("eyebrow_at") is not None:
                hero_t = float(data["eyebrow_at"])
            else:
                hero_t = st
            derived.append({
                "t": hero_t,
                "recipe": "hook_bg_drift_reveal",
                "group_id": f"x5_hero_{idx}",
                "_derived": True,
                "reason": f"x5_scene_{idx}_parallax_hook",
            })
            if t_steps:
                derived.append({
                    "t": t_steps[0],
                    "recipe": "kinetic_char_pop_burst",
                    "steps": t_steps[:6],
                    "group_id": f"x5_hero_title_{idx}",
                    "_derived": True,
                    "reason": f"x5_scene_{idx}_hero_title_burst",
                })
            shift = data.get("shift")
            if isinstance(shift, dict) and shift.get("at") is not None:
                derived.append({
                    "t": float(shift["at"]),
                    "recipe": "framed_media_glide",
                    "gain": 0.45,
                    "_derived": True,
                    "reason": f"x5_scene_{idx}_hero_shift",
                })
            kpi = data.get("kpi_card")
            if isinstance(kpi, dict) and kpi.get("at") is not None:
                derived.append({
                    "t": float(kpi["at"]),
                    "recipe": "bubble_soft",
                    "_derived": True,
                    "reason": f"x5_scene_{idx}_hero_kpi",
                })

        # 6. timeline_graph_flow -> timeline_node_cascade
        elif tpl == "timeline_graph_flow":
            node_ts: list[float] = []
            for arr_key in ("nodes", "edges", "groups"):
                arr = data.get(arr_key)
                if isinstance(arr, list):
                    for item in arr:
                        if isinstance(item, dict) and item.get("at") is not None:
                            node_ts.append(float(item["at"]))
            node_ts = sorted(set(round(x, 4) for x in node_ts))
            if node_ts:
                derived.append({
                    "t": node_ts[0],
                    "recipe": "timeline_node_cascade",
                    "steps": node_ts[:5],
                    "group_id": f"x5_timeline_{idx}",
                    "_derived": True,
                    "reason": f"x5_scene_{idx}_timeline_cascade",
                })

        # 7. asymmetric_focus_morph -> framed_media_glide (低增益)
        elif tpl == "asymmetric_focus_morph":
            fks = data.get("focus_keys")
            if isinstance(fks, list):
                for fk_i, fk in enumerate(fks):
                    if isinstance(fk, dict) and fk.get("t") is not None:
                        derived.append({
                            "t": float(fk["t"]),
                            "recipe": "framed_media_glide",
                            "gain": 0.44,
                            "_derived": True,
                            "reason": f"x5_scene_{idx}_focus_morph_{fk_i}",
                        })

    if duration is not None:
        derived = [c for c in derived if 0.0 <= float(c.get("t", 0.0)) <= duration]

    # 通用 t=0 预滚护栏：绝不输出任何 t + lead_ms/1000 - peak_time_sec < 0 的自动推导 cue
    def _slot_preroll(slot_name: str, anchor_t: float, lead_ms_val: float, rate_val: float = 1.0, align_val: str | None = None) -> float:
        pk = get_sfx_peak_time(slot_name)
        eff_align = align_val if align_val in ("peak", "start") else ("peak" if pk > 0.04 else "start")
        eff_pk = (pk / max(0.5, rate_val)) if eff_align == "peak" else 0.0
        return anchor_t + (lead_ms_val / 1000.0) - eff_pk

    guarded: list[dict[str, Any]] = []
    for cue in derived:
        recipe_id = str(cue.get("recipe") or "").strip()
        recipe = RECIPES.get(recipe_id) if recipe_id else None
        base_t = float(cue.get("t", 0.0))

        # 1) 复合配方（如 hook_bg_drift_reveal / card_flip_3d_compound / card_3d_lift_stack）
        if recipe is not None and recipe.get("kind") == "compound":
            lead_ms_c = float(cue.get("lead_ms", 0.0))
            valid_layers: list[dict[str, Any]] = []
            for lay in recipe.get("layers") or []:
                l_slot = str(lay["name"])
                l_t = base_t + float(lay.get("offset_ms", 0.0)) / 1000.0
                l_align = cue.get("align", lay.get("align", "peak"))
                l_rate = float(lay.get("rate", 1.0))
                if _slot_preroll(l_slot, l_t, lead_ms_c, l_rate, l_align) >= 0.0:
                    valid_layers.append(dict(lay))
                elif l_slot == "air_slide_soft" and _slot_preroll("whoosh_cut", l_t, lead_ms_c, l_rate, "peak") >= 0.0:
                    # 近 t=0 处用更短起音的宽频立体声 whoosh_cut 替代长预滚 air_slide_soft，保持峰值精准超前
                    swapped = dict(lay)
                    swapped["name"] = "whoosh_cut"
                    swapped["align"] = "peak"
                    valid_layers.append(swapped)
            valid_steps = [
                float(st_t)
                for st_t in (cue.get("steps") or [])
                if _slot_preroll(str(recipe.get("pill_slot") or "micro_pop_soft"), float(st_t), -10.0, 1.0, "peak") >= 0.0
            ]
            if valid_layers:
                c_out = dict(cue)
                if len(valid_layers) != len(recipe.get("layers") or []) or any(
                    a["name"] != b["name"] for a, b in zip(valid_layers, recipe.get("layers") or [])
                ):
                    c_out["layers"] = valid_layers
                if cue.get("steps") is not None:
                    c_out["steps"] = valid_steps
                guarded.append(c_out)
            elif valid_steps:
                c_out = dict(cue)
                c_out["steps"] = valid_steps
                c_out.pop("recipe", None)
                c_out["name"] = str(recipe.get("pill_slot") or "micro_pop_soft")
                guarded.append(c_out)
            continue

        # 2) 微爆发序列（steps）
        raw_steps = cue.get("steps")
        if isinstance(raw_steps, list) and raw_steps:
            slot_s = str(cue.get("name") or (recipe or {}).get("slot") or "micro_pop_soft")
            lead_s = float(cue.get("lead_ms", (recipe or {}).get("lead_ms", -10.0)))
            align_s = cue.get("align", (recipe or {}).get("align", "peak"))
            ok_steps = [float(st_t) for st_t in raw_steps if _slot_preroll(slot_s, float(st_t), lead_s, 1.0, align_s) >= 0.0]
            if ok_steps:
                c_out = dict(cue)
                c_out["t"] = ok_steps[0]
                c_out["steps"] = ok_steps
                guarded.append(c_out)
            continue

        # 3) 单发配方 / 单发 cue
        slot_1 = str(cue.get("name") or (recipe or {}).get("slot") or "")
        lead_1 = float(cue.get("lead_ms", (recipe or {}).get("lead_ms", -20.0)))
        align_1 = cue.get("align", (recipe or {}).get("align"))
        if slot_1 and _slot_preroll(slot_1, base_t, lead_1, float(cue.get("rate", 1.0)), align_1) >= 0.0:
            guarded.append(cue)
        elif slot_1 == "air_slide_soft" and _slot_preroll("whoosh_cut", base_t, lead_1, 1.0, "peak") >= 0.0:
            c_out = dict(cue)
            c_out["name"] = "whoosh_cut"
            c_out["align"] = "peak"
            c_out.pop("recipe", None)
            guarded.append(c_out)
        # 否则预滚 < 0（无法在 t=0 前完成预滚），跳过该自动推导 cue

    return guarded


def _expand_cue_to_primitives(
    cue: dict[str, Any],
    *,
    cue_idx: int,
    assets: dict[str, Path],
    project_dir: Path | None = None,
) -> list[dict[str, Any]]:
    """将单条 sfx_cue（单发 / recipe / steps 微爆发 / layers 复合层 / 旧版 volume 键）展开为标准原语列表。"""
    if not isinstance(cue, dict):
        return []
    base_t = float(cue.get("t", 0.0))
    recipe_id = str(cue.get("recipe") or "").strip()
    recipe = RECIPES.get(recipe_id) if recipe_id else None
    is_explicit = bool(cue.get("explicit", not bool(cue.get("_derived"))))

    # 兼容旧版 volume 键 -> 读作 gain 并发出警告
    used_legacy_volume = False
    if "gain" not in cue and "volume" in cue:
        warnings.warn(
            f"sfx_cues[{cue_idx}] uses legacy 'volume' key; reading as 'gain'. Please migrate to 'gain'.",
            DeprecationWarning,
            stacklevel=3,
        )
        raw_gain: float | None = float(cue["volume"])
        used_legacy_volume = True
    elif "gain" in cue:
        raw_gain = float(cue["gain"])
    else:
        raw_gain = None

    group_id = str(cue.get("group_id") or cue.get("burst_group") or (f"grp_{cue_idx}" if (cue.get("steps") or cue.get("layers") or recipe) else ""))
    reason_base = str(cue.get("reason") or f"cue_{cue_idx}_{recipe_id or cue.get('name') or cue.get('sfx') or 'sfx'}")

    def _pick_slot(primary: str, fallback: str = "") -> str:
        if primary in assets:
            return primary
        if fallback and fallback in assets:
            return fallback
        return primary

    items: list[dict[str, Any]] = []

    # 情形 A：显式 layers 复合层
    raw_layers = cue.get("layers")
    if isinstance(raw_layers, list) and raw_layers:
        card_index = int(cue.get("card_index", 0))
        gain_mult = (10.0 ** (-3.0 * card_index / 20.0)) if card_index > 0 else 1.0
        rate_mult = (1.0 + 0.05 * card_index) if card_index > 0 else 1.0
        pan_shift = (0.22 * card_index) if card_index > 0 else 0.0
        for l_i, lay in enumerate(raw_layers):
            if not isinstance(lay, dict):
                continue
            l_name = _pick_slot(str(lay.get("name") or lay.get("sfx") or ""), str(lay.get("fallback") or ""))
            l_off_ms = float(lay.get("offset_ms", 0.0))
            l_gain_raw = lay.get("gain", lay.get("volume", raw_gain if raw_gain is not None else 0.65))
            if "gain" not in lay and "volume" in lay:
                used_legacy_volume = True
                warnings.warn(f"sfx_cues[{cue_idx}].layers[{l_i}] uses legacy 'volume' key.", DeprecationWarning, stacklevel=3)
            l_pan = float(np.clip(float(lay.get("pan", cue.get("pan", 0.0))) + pan_shift, -1.0, 1.0))
            l_rate = float(lay.get("rate", cue.get("rate", 1.0))) * rate_mult
            items.append({
                "anchor_t": base_t + l_off_ms / 1000.0,
                "name": l_name,
                "path_raw": str(lay.get("path") or lay.get("file") or ""),
                "rel_gain": float(l_gain_raw) * gain_mult,
                "align": lay.get("align", cue.get("align")),
                "lead_ms": float(lay.get("lead_ms", 0.0)),  # layers 已由 offset_ms 表达精确偏移
                "pan": l_pan,
                "rate": round(l_rate, 4),
                "band": str(lay.get("band") or _SFX_BAND_MAP.get(l_name, "side")),
                "group_id": group_id or f"cmp_{cue_idx}",
                "burst": False,
                "compound": True,
                "explicit": is_explicit,
                "legacy_volume": used_legacy_volume,
                "reason": f"{reason_base}_L{l_i}_{l_name}",
            })
        return items

    # 情形 B：配方展开（card_flip_3d_compound / card_3d_lift_stack / hook_bg_drift_reveal 等复合配方）
    if recipe is not None and recipe.get("kind") == "compound":
        card_index = int(cue.get("card_index", 0))
        second_db = float(recipe.get("second_card_db", -3.0))
        second_rate = float(recipe.get("second_card_rate", 1.05))
        second_pan = float(recipe.get("second_card_pan_offset", 0.22))
        gain_mult = (10.0 ** (second_db / 20.0)) ** card_index if card_index > 0 else 1.0
        if raw_gain is not None:
            gain_mult *= raw_gain
        rate_mult = (second_rate ** card_index) if card_index > 0 else 1.0
        pan_shift = (second_pan * card_index) if card_index > 0 else 0.0
        for l_i, lay in enumerate(recipe.get("layers") or []):
            l_name = _pick_slot(str(lay["name"]), str(lay.get("fallback") or ""))
            l_off_ms = float(lay.get("offset_ms", 0.0))
            l_pan = float(np.clip(float(lay.get("pan", 0.0)) + pan_shift, -1.0, 1.0))
            l_rate = float(lay.get("rate", 1.0)) * rate_mult
            items.append({
                "anchor_t": base_t + l_off_ms / 1000.0,
                "name": l_name,
                "path_raw": "",
                "rel_gain": float(lay.get("gain", 0.60)) * gain_mult,
                "align": cue.get("align", lay.get("align", "peak")),
                "lead_ms": float(cue.get("lead_ms", 0.0)),
                "pan": l_pan,
                "rate": round(l_rate, 4),
                "band": str(lay.get("band") or _SFX_BAND_MAP.get(l_name, "side")),
                "group_id": group_id or f"rec_{cue_idx}",
                "burst": False,
                "compound": True,
                "explicit": is_explicit,
                "legacy_volume": used_legacy_volume,
                "reason": f"{reason_base}_L{l_i}_{l_name}",
            })
        # card_3d_lift_stack 附加胶囊微爆发 steps
        raw_steps = cue.get("steps")
        if isinstance(raw_steps, list) and raw_steps and recipe.get("pill_slot"):
            p_slot = _pick_slot(str(recipe["pill_slot"]), str(recipe.get("pill_fallback") or "clock_tick"))
            p_cap = int(recipe.get("pill_max_steps", 4))
            p_ramp = float(recipe.get("pill_pitch_ramp_pct", 2.5))
            p_pan = float(recipe.get("pill_pan_alt", 0.16))
            for s_i, st_t in enumerate(raw_steps[:p_cap]):
                items.append({
                    "anchor_t": float(st_t),
                    "name": p_slot,
                    "path_raw": "",
                    "rel_gain": float(recipe.get("pill_gain", 0.36)) * (0.94 ** s_i),
                    "align": "peak",
                    "lead_ms": -10.0,
                    "pan": (-p_pan if s_i % 2 == 0 else p_pan),
                    "rate": round(1.0 + s_i * (p_ramp / 100.0), 4),
                    "band": "air",
                    "group_id": f"{group_id or f'rec_{cue_idx}'}_pills",
                    "burst": True,
                    "compound": False,
                    "explicit": is_explicit,
                    "legacy_volume": used_legacy_volume,
                    "reason": f"{reason_base}_pill_{s_i}",
                })
        return items

    # 情形 C：steps 微爆发序列（显式或 burst 配方，上限 6 声，豁免 min_gap / same_cd）
    raw_steps = cue.get("steps")
    if isinstance(raw_steps, list) and raw_steps:
        max_steps = min(6, int((recipe or {}).get("max_steps", 6)))
        step_times = [float(x) for x in raw_steps[:max_steps]]
        slot_req = str(cue.get("name") or cue.get("sfx") or (recipe or {}).get("slot") or "micro_pop_soft")
        slot_fb = str((recipe or {}).get("fallback_slot") or "wood_tap")
        slot_name = _pick_slot(slot_req, slot_fb)
        step_gain = float(raw_gain if raw_gain is not None else (recipe or {}).get("gain", 0.42))
        pitch_ramp = float(cue.get("pitch_ramp_pct", (recipe or {}).get("pitch_ramp_pct", 3.0)))
        pan_alt = float(cue.get("pan_alt", (recipe or {}).get("pan_alt", 0.18)))
        align_val = cue.get("align", (recipe or {}).get("align", "peak"))
        lead_val = float(cue.get("lead_ms", (recipe or {}).get("lead_ms", -10.0)))
        base_rate = float(cue.get("rate", 1.0))
        grp = group_id or f"burst_{cue_idx}"

        # 可选前置微空气铺垫（如 timeline_node_cascade）
        if recipe and recipe.get("entry_slot") and step_times:
            e_slot = _pick_slot(str(recipe["entry_slot"]), "whoosh_cut")
            items.append({
                "anchor_t": max(0.0, step_times[0] - 0.12),
                "name": e_slot,
                "path_raw": "",
                "rel_gain": float(recipe.get("entry_gain", 0.55)),
                "align": "peak",
                "lead_ms": -15.0,
                "pan": 0.0,
                "rate": 1.0,
                "band": "side",
                "group_id": grp,
                "burst": True,
                "compound": False,
                "explicit": is_explicit,
                "legacy_volume": used_legacy_volume,
                "reason": f"{reason_base}_entry",
            })

        for s_i, st_t in enumerate(step_times):
            use_slot = slot_name
            use_rate = round(base_rate * (1.0 + s_i * (pitch_ramp / 100.0)), 4)
            use_pan = float(np.clip(-pan_alt if s_i % 2 == 0 else pan_alt, -1.0, 1.0))
            if recipe and recipe.get("lock_slot") and s_i == len(step_times) - 1 and len(step_times) >= 3:
                use_slot = _pick_slot(str(recipe["lock_slot"]), slot_name)
                use_rate = 1.0
                use_pan = 0.0
                cur_gain = float(recipe.get("lock_gain", step_gain * 1.25))
            else:
                cur_gain = step_gain
            items.append({
                "anchor_t": st_t,
                "name": use_slot,
                "path_raw": str(cue.get("path") or cue.get("file") or ""),
                "rel_gain": cur_gain,
                "align": align_val,
                "lead_ms": lead_val,
                "pan": use_pan,
                "rate": use_rate,
                "band": str((recipe or {}).get("band") or _SFX_BAND_MAP.get(use_slot, "air")),
                "group_id": grp,
                "burst": True,
                "compound": False,
                "explicit": is_explicit,
                "legacy_volume": used_legacy_volume,
                "reason": f"{reason_base}_step_{s_i}",
            })
        return items

    # 情形 D：单发 cue（含 single recipe 或普通 cue）
    slot_req = str(cue.get("name") or cue.get("sfx") or (recipe or {}).get("slot") or "").strip()
    slot_fb = str((recipe or {}).get("fallback_slot") or "")
    slot_name = _pick_slot(slot_req, slot_fb) if slot_req else ""
    eff_gain = float(raw_gain if raw_gain is not None else (recipe or {}).get("gain", 0.95))
    align_val = cue.get("align", (recipe or {}).get("align"))
    lead_default = float((recipe or {}).get("lead_ms", -20.0)) if recipe else (float(cue["lead_ms"]) if "lead_ms" in cue else None)
    items.append({
        "anchor_t": base_t,
        "name": slot_name,
        "path_raw": str(cue.get("path") or cue.get("file") or ""),
        "rel_gain": eff_gain,
        "align": align_val,
        "lead_ms": lead_default,
        "pan": float(cue.get("pan", 0.0)),
        "rate": float(cue.get("rate", 1.0)),
        "band": str(cue.get("band") or (recipe or {}).get("band") or _SFX_BAND_MAP.get(slot_name, "air")),
        "group_id": group_id or None,
        "burst": False,
        "compound": False,
        "explicit": is_explicit,
        "legacy_volume": used_legacy_volume,
        "reason": reason_base,
    })
    return items


def build_sfx_events(
    storyboard: dict[str, Any],
    duration: float,
    audio_dir: Path = ASSETS_AUDIO_V3_DIR,
    project_dir: Path | None = None,
    *,
    custom_dir: Path = ASSETS_AUDIO_CUSTOM_DIR,
    pause_windows: list[tuple[float, float]] | None = None,
) -> list[dict[str, Any]]:
    """根据叙事内容、契约 X5 动效锚点配方、峰值预滚对齐与 6 条克制红线生成精准微音效清单。"""
    assets = dict(ensure_default_audio_assets(audio_dir=audio_dir, custom_dir=custom_dir))
    assets.update(_scan_project_sfx_assets(project_dir))
    audio_cfg = storyboard.get("audio") or {}
    if not bool(audio_cfg.get("sfx_enabled", True)):
        return []

    meta_pacing = str((storyboard.get("meta") or {}).get("pacing", "")).lower().strip()
    raw_policy = str(audio_cfg.get("sfx_policy", "")).lower().strip()
    if raw_policy:
        policy = "ultra" if raw_policy == "max" else raw_policy
    elif meta_pacing in ("rich", "ultra", "max"):
        policy = "ultra" if meta_pacing == "max" else meta_pacing
    else:
        policy = "curated"
    is_rich = policy in ("rich", "ultra")
    is_ultra = policy == "ultra"
    master_sfx = _normalize_sfx_master_volume(audio_cfg)
    if master_sfx <= 0.001:
        return []

    bgm_plan = resolve_bgm_plan(
        storyboard,
        duration,
        audio_dir=audio_dir,
        custom_dir=custom_dir,
        pause_windows=pause_windows,
        warn_on_fallback=False,
    )
    silence_intervals = _extract_silence_intervals(storyboard)
    candidates: list[dict[str, Any]] = []

    def push(
        t: float,
        name: str,
        rel_gain: float,
        reason: str,
        *,
        explicit: bool = False,
        priority_bonus: int = 0,
        cooldown_sec: float | None = None,
        explicit_path: Path | None = None,
        align: str | None = None,
        lead_ms: float | None = None,
        pan: float = 0.0,
        rate: float = 1.0,
        band: str | None = None,
        group_id: str | None = None,
        burst: bool = False,
        compound: bool = False,
        allow_zero: bool = False,
        allow_negative_preroll: bool = True,
        legacy_volume: bool = False,
    ) -> None:
        anchor_t = float(t)
        if not allow_zero and anchor_t < 0.04:
            return
        if anchor_t < 0.0 or anchor_t > max(0.08, duration - 0.05):
            return
        if not explicit and _in_intervals(anchor_t, silence_intervals):
            return
        resolved_path = explicit_path or assets.get(name)
        if resolved_path is None:
            return

        peak_t = get_sfx_peak_time(resolved_path, custom_dir=custom_dir, audio_dir=audio_dir)
        eff_rate = max(0.5, min(2.0, float(rate)))
        eff_peak_t = peak_t / eff_rate

        # 默认峰值对齐规则：只要 peak_time_sec > 0.04 即默认 align="peak"；显式 align 优先
        if align in ("peak", "start"):
            eff_align = align
        else:
            eff_align = "peak" if peak_t > 0.04 else "start"

        if lead_ms is not None:
            eff_lead_ms = float(lead_ms)
        elif eff_align == "peak":
            eff_lead_ms = -20.0
        else:
            eff_lead_ms = 0.0

        if eff_align == "peak":
            raw_place = anchor_t + (eff_lead_ms / 1000.0) - eff_peak_t
        else:
            raw_place = anchor_t + (eff_lead_ms / 1000.0)

        trim_start_sec = 0.0
        if raw_place < 0.0:
            if not allow_negative_preroll:
                return
            trim_start_sec = round(-raw_place, 4)
            place_t = 0.0
        else:
            place_t = raw_place

        if place_t >= duration - 0.02:
            return

        role_scale = _SFX_ROLE_SCALE.get(name, 0.80)
        eff_gain = min(0.32, max(0.015, rel_gain * role_scale * master_sfx))
        eff_band = band or _SFX_BAND_MAP.get(name, "air")
        peak_offset_ms = round(((raw_place + eff_peak_t) - anchor_t) * 1000.0, 2)

        candidates.append(
            {
                "time": round(place_t, 4),
                "anchor_time": round(anchor_t, 4),
                "trim_start_sec": trim_start_sec,
                "peak_time_sec": round(eff_peak_t, 4),
                "align": eff_align,
                "lead_ms": round(eff_lead_ms, 2),
                "effective_peak_offset_ms": peak_offset_ms,
                "name": name,
                "path": str(resolved_path),
                "gain": round(eff_gain, 4),
                "pan": round(float(np.clip(pan, -1.0, 1.0)), 3),
                "rate": round(eff_rate, 4),
                "band": eff_band,
                "group_id": group_id,
                "burst": burst,
                "compound": compound,
                "legacy_volume": legacy_volume,
                "priority": _SFX_PRIORITY.get(name, 4 if explicit_path else 2) + (6 if explicit else 0) + priority_bonus,
                "explicit": explicit,
                "cooldown_sec": cooldown_sec,
                "reason": reason,
            }
        )

    # 1. 显式内容点睛 SFX（支持 recipe / steps 微爆发 / layers 复合层 / peak 对齐 / 旧版 volume 兼容）
    explicit_times: list[float] = []
    for c_idx, cue in enumerate(audio_cfg.get("sfx_cues") or []):
        expanded = _expand_cue_to_primitives(cue, cue_idx=c_idx, assets=assets, project_dir=project_dir)
        for item in expanded:
            ct = float(item["anchor_t"])
            cname = str(item["name"]).strip()
            cpath_raw = str(item["path_raw"]).strip()
            resolved_custom = _resolve_custom_sfx_file(cpath_raw, project_dir) if cpath_raw else None
            if resolved_custom is None and cname and cname not in assets:
                resolved_custom = _resolve_custom_sfx_file(cname, project_dir)

            if resolved_custom is not None:
                label = cname if (cname and "/" not in cname and "\\" not in cname) else resolved_custom.stem
                explicit_times.append(ct)
                push(
                    ct,
                    label,
                    min(1.10, float(item["rel_gain"])),
                    item["reason"],
                    explicit=True,
                    explicit_path=resolved_custom,
                    align=item["align"],
                    lead_ms=item["lead_ms"],
                    pan=item["pan"],
                    rate=item["rate"],
                    band=item["band"],
                    group_id=item["group_id"],
                    burst=item["burst"],
                    compound=item["compound"],
                    allow_zero=True,
                    legacy_volume=item["legacy_volume"],
                )
            elif cname in assets:
                explicit_times.append(ct)
                mapped = "wood_tap" if (policy != "legacy" and cname == "pop_card") else cname
                push(
                    ct,
                    mapped,
                    min(1.10, float(item["rel_gain"])),
                    item["reason"],
                    explicit=True,
                    cooldown_sec=1.4 if mapped == "strike_slash" else None,
                    align=item["align"],
                    lead_ms=item["lead_ms"],
                    pan=item["pan"],
                    rate=item["rate"],
                    band=item["band"],
                    group_id=item["group_id"],
                    burst=item["burst"],
                    compound=item["compound"],
                    allow_zero=True,
                    legacy_volume=item["legacy_volume"],
                )

    def _near_explicit(t: float, window: float = 0.75) -> bool:
        return any(abs(t - et) < window for et in explicit_times)

    # 1b. 契约 X5 自动推导（7 大新原语 + enter_transition），以显式 cue 优先避免重复
    x5_derived_times: list[float] = []
    for d_idx, dcue in enumerate(derive_motion_cues(storyboard, duration=duration, pause_windows=pause_windows)):
        dt = float(dcue.get("t", 0.0))
        if _near_explicit(dt, 0.45):
            continue
        expanded = _expand_cue_to_primitives(dcue, cue_idx=1000 + d_idx, assets=assets, project_dir=project_dir)
        for item in expanded:
            cname = str(item["name"]).strip()
            if cname not in assets:
                continue
            ct = float(item["anchor_t"])
            x5_derived_times.append(ct)
            push(
                ct,
                cname,
                min(1.05, float(item["rel_gain"])),
                item["reason"],
                explicit=False,
                priority_bonus=3,
                align=item["align"],
                lead_ms=item["lead_ms"],
                pan=item["pan"],
                rate=item["rate"],
                band=item["band"],
                group_id=item["group_id"],
                burst=item["burst"],
                compound=item["compound"],
                allow_zero=True,
                allow_negative_preroll=False,
            )

    def _near_explicit_or_x5(t: float, window: float = 0.65) -> bool:
        return _near_explicit(t, window) or any(abs(t - xt) < window for xt in x5_derived_times)

    # 2. 原生真实媒体轨 media_clips（<1s 框内快速换图强制降级为 micro_tick，严禁 Whoosh）
    raw_clips = sorted(
        [c for c in (storyboard.get("media_clips") or []) if isinstance(c, dict)],
        key=lambda c: float(c.get("start", 0.0)),
    )
    prev_clip_st = -99.0
    for m_idx, clip in enumerate(raw_clips):
        st = float(clip.get("start", 0.0))
        clip_gap = st - prev_clip_st
        prev_clip_st = st
        if st < 0.35 or _near_explicit_or_x5(st, 0.65):
            continue
        layout = str(clip.get("layout", "full"))
        mtype = str(clip.get("media_type", "photo"))
        mood = _mood_at_time(bgm_plan, st)
        # 克制铁律 #6：框内快速换图（< 1.0s/张）只允许 micro_tick，严禁 Whoosh
        if clip_gap < 1.0 and layout != "ambient_bg":
            tick_slot = "clock_tick" if "clock_tick" in assets else "micro_pop_soft"
            push(st, tick_slot, 0.36, f"media_{m_idx}_rapid_micro_tick", align="peak", lead_ms=-10.0, band="air")
            continue
        if layout == "full" and mtype == "video":
            snd = "warm_swell" if mood == "warm_story" else "swoosh_reverse"
            push(st, snd, 0.82, f"media_{m_idx}_video_full", priority_bonus=2)
        elif layout in ("framed_center", "framed_left", "framed_right", "split_left", "split_right", "editorial_float", "device_phone"):
            snd = "air_slide_soft" if "air_slide_soft" in assets else "whoosh_cut"
            push(st, snd, 0.62, f"media_{m_idx}_framed_glide", priority_bonus=1, align="peak", lead_ms=-15.0, band="side")
        elif layout == "overlay" and mtype == "receipt":
            push(st, "paper_rustle", 0.78, f"media_{m_idx}_receipt_overlay", priority_bonus=2)
        elif layout == "right_panel":
            snd = "paper_rustle" if mood == "warm_story" else "soft_thud"
            push(st, snd, 0.72, f"media_{m_idx}_right_panel", priority_bonus=1)
        elif is_rich and layout == "overlay":
            push(st, "glass_ting", 0.70, f"media_{m_idx}_photo_overlay", priority_bonus=1)
        elif is_ultra and layout == "bg_dim":
            push(st, "swoosh_reverse", 0.68, f"media_{m_idx}_bg_dim")

    # 3. 人像机位切换（curated 克制留白；rich 大机位快甩；ultra 连同重音 Punch Zoom 均赋予轻巧律动）
    person_kfs = sorted(storyboard.get("person") or [], key=lambda x: float(x.get("t", 0.0)))
    last_cam_sfx_t = -99.0
    cam_alt = 0
    cam_cd = 1.6 if is_ultra else (3.6 if is_rich else 8.5)
    for i, kf in enumerate(person_kfs):
        if i == 0:
            continue
        t = float(kf.get("t", 0.0))
        prev_mode = str(person_kfs[i - 1].get("mode", "full"))
        cur_mode = str(kf.get("mode", "full"))
        cur_zoom = float(kf.get("zoom", 1.0))
        prev_zoom = float(person_kfs[i - 1].get("zoom", 1.0))
        if policy != "legacy":
            if cur_mode == prev_mode:
                if is_ultra and cur_zoom > prev_zoom + 0.05 and t - last_cam_sfx_t >= 1.8 and not _near_explicit_or_x5(t, 0.5):
                    push(t, "whip_pan", 0.68, f"person_punch_zoom_{i}", cooldown_sec=1.6)
                    last_cam_sfx_t = t
                continue
            if cur_mode == "full" and not is_ultra:
                continue
            if t - last_cam_sfx_t < cam_cd or _near_explicit_or_x5(t, 0.65):
                continue
            mood = _mood_at_time(bgm_plan, t)
            snd = "warm_swell" if mood == "warm_story" else ("whip_pan" if is_rich and cam_alt % 2 == 0 else ("whoosh_cut" if cam_alt % 2 == 0 else "swoosh_reverse"))
            push(t, snd, 0.72, f"person_{prev_mode}_to_{cur_mode}", cooldown_sec=cam_cd)
            last_cam_sfx_t = t
            cam_alt += 1
        else:
            push(t, "whoosh_cut", 0.78, f"person_{cur_mode}")

    # 4. 叙事场景与内容关键转折（兼容 57+ 旧模板与新 7 大语法原语）
    scenes = storyboard.get("scenes") or []
    last_scene_enter_t = -99.0
    enter_cycle = ("wood_tap", "soft_thud", "swoosh_reverse", "glass_ting", "page_flip", "pen_click")
    enter_cycle_idx = 0
    enter_gap_min = 0.75 if is_ultra else (2.0 if is_rich else 6.0)
    x5_templates = {
        "kinetic_stamp_pop",
        "card_stack_3d",
        "card_flip_reveal",
        "framed_media_callout",
        "parallax_wall_hero",
        "timeline_graph_flow",
        "asymmetric_focus_morph",
    }

    tpl_enter_map: dict[str, str] = {
        "quote": "highlight_chime",
        "browser_agent": "scan_ping",
        "radar_to_sheet": "scan_ping",
        "body_sim": "scan_ping",
        "orbit_3d_ring": "scan_ping",
        "beam_hub_matrix": "laser_zap",
        "deck_shuffle_3d": "page_flip",
        "floating_wing_badges": "glass_ting",
        "kinetic_typo_stomp": "bass_drop",
        "paper_balance_scale": "soft_thud",
        "sticker_relay_handoff": "bubble_pop",
        "masonry_media_collage": "shutter_burst",
        "spotlight_x_ray": "magic_shimmer",
        "console_hud_telemetry": "digital_telemetry",
        "terminal_code_matrix": "keyboard_burst",
        "highlighter_doc_extract": "marker_swipe",
        "phone_mockup_reels": "ui_click",
        "danmaku_barrage_storm": "bubble_pop",
        "before_after_wipe": "whip_pan",
        "glitch_cyber_alert": "glitch_spark",
        "stamp_verdict_seal": "paper_rustle",
        "funnel_conversion": "coin_cascade",
        "radar_pentagon_chart": "digital_telemetry",
        "bar_race_leaderboard": "clock_tick",
        "timeline_evolution": "pen_click",
        "mindmap_burst": "laser_zap",
        "magazine_editorial_split": "page_flip",
    }

    for idx, sc in enumerate(scenes):
        st = float(sc.get("start", 0.0))
        ed = float(sc.get("end", 0.0))
        tpl = str(sc.get("template", ""))
        data = sc.get("data") or {}
        mood = _mood_at_time(bgm_plan, st)

        if bool(sc.get("sfx_silence")) or (isinstance(data, dict) and bool(data.get("sfx_silence"))):
            continue
        # 新 7 大语法原语已由契约 X5 derive_motion_cues 精准编排，除非显式声明 scene.sfx 文件路径，否则不叠加机械入场音
        if tpl in x5_templates and not (isinstance(sc.get("sfx"), str) and sc.get("sfx") not in ("", "none")):
            continue

        if tpl == "chapter_bumper":
            push(st, "bumper_hit", 0.98, f"scene_{idx}_bumper", priority_bonus=3)
            last_scene_enter_t = st
            continue

        # 4a. 场景入场
        custom_sfx = sc.get("sfx")
        if custom_sfx != "none" and not _near_explicit_or_x5(st, 0.55 if is_rich else 0.7):
            chosen_enter: str | None = None
            chosen_enter_path: Path | None = None
            if isinstance(custom_sfx, str) and custom_sfx not in assets:
                resolved_sc_sfx = _resolve_custom_sfx_file(custom_sfx, project_dir)
                if resolved_sc_sfx is not None:
                    chosen_enter = resolved_sc_sfx.stem
                    chosen_enter_path = resolved_sc_sfx
            if chosen_enter_path is not None:
                pass
            elif isinstance(custom_sfx, str) and custom_sfx in assets:
                if policy == "legacy" or is_rich or custom_sfx not in _SFX_PRIORITY:
                    chosen_enter = _adapt_sfx_to_mood(custom_sfx, mood, tpl)
                elif custom_sfx in ("scan_ping", "camera_shutter", "paper_rustle", "highlight_chime", "cash_chime", "riser_hit", "strike_slash"):
                    chosen_enter = _adapt_sfx_to_mood(custom_sfx, mood, tpl)
                elif st - last_scene_enter_t >= 5.0 and tpl not in ("chat_battle", "social_feed_sim", "letter_ui"):
                    chosen_enter = _adapt_sfx_to_mood(custom_sfx, mood, tpl)
            elif tpl in tpl_enter_map:
                if tpl == "quote" and mood == "warm_story":
                    chosen_enter = "warm_swell"
                else:
                    chosen_enter = _adapt_sfx_to_mood(tpl_enter_map[tpl], mood, tpl)
            elif policy == "legacy" and tpl != "person_callout":
                chosen_enter = "pop_card"
            elif st - last_scene_enter_t >= enter_gap_min and (is_ultra or tpl not in ("person_callout", "chat_battle", "social_feed_sim", "letter_ui", "cutaway_hold")):
                cand = enter_cycle[enter_cycle_idx % len(enter_cycle)]
                enter_cycle_idx += 1
                chosen_enter = _adapt_sfx_to_mood(cand, mood, tpl)

            if chosen_enter:
                push(st, chosen_enter, 0.78, f"scene_{idx}_{tpl}_enter", explicit_path=chosen_enter_path)
                last_scene_enter_t = st

        # 4b. 场景内部强语义物理动作（真实对应画面内容）
        has_semantic_inside = False

        if tpl == "myth_buster":
            for k, rt in enumerate(data.get("strike_at", [])):
                push(float(rt), "strike_slash", 0.92, f"scene_{idx}_strike_{k}", priority_bonus=2, cooldown_sec=1.4)
                has_semantic_inside = True
            if data.get("punch_at") is not None:
                push(float(data["punch_at"]), "highlight_chime", 0.88, f"scene_{idx}_punch", priority_bonus=2)
                has_semantic_inside = True

        elif tpl == "browser_agent":
            clicks = [float(x) for x in (data.get("clicks") or [])][:2]
            for k, r in enumerate(clicks):
                push(r, "ui_click", 0.76, f"scene_{idx}_click_{k}", priority_bonus=1, cooldown_sec=1.5)
                has_semantic_inside = True

        elif tpl == "radar_to_sheet":
            if data.get("scan_at") is not None and abs(float(data["scan_at"]) - st) >= 0.5:
                push(float(data["scan_at"]), "scan_ping", 0.78, f"scene_{idx}_scan")
                has_semantic_inside = True
            rows = [float(x) for x in (data.get("rows_at") or [])]
            if rows:
                push(rows[0], "tick_roll", 0.72, f"scene_{idx}_row_first")
                if len(rows) >= 3:
                    push(rows[-1], "wood_tap", 0.72, f"scene_{idx}_row_last")
                has_semantic_inside = True

        elif tpl == "counter_equation":
            rs = float(data.get("roll_start", st + 0.15))
            rd = max(0.4, float(data.get("roll_dur", 1.2)))
            push(rs, "tick_roll", 0.72, f"scene_{idx}_roll_start")
            push(rs + rd, "cash_chime", 0.88, f"scene_{idx}_roll_lock", priority_bonus=2)
            has_semantic_inside = True

        elif tpl == "speed_race":
            beats = [float(x) for x in (data.get("beats") or [])]
            if beats:
                push(beats[-1], "highlight_chime", 0.86, f"scene_{idx}_race_verdict", priority_bonus=1)
                has_semantic_inside = True

        elif tpl in ("chat_battle", "social_feed_sim"):
            beats = [float(x) for x in (data.get("beats") or [])]
            last_msg_t = -99.0
            msg_cnt = 0
            for k, r in enumerate(beats):
                if r - last_msg_t >= 1.5 and msg_cnt < 3:
                    push(r, "msg_pop", 0.74, f"scene_{idx}_msg_{k}", priority_bonus=1, cooldown_sec=1.5)
                    last_msg_t = r
                    msg_cnt += 1
                    has_semantic_inside = True
            if data.get("strike_at") is not None and not _near_explicit(float(data["strike_at"]), 0.5):
                push(float(data["strike_at"]), "strike_slash", 0.90, f"scene_{idx}_chat_strike", priority_bonus=2)

        elif tpl == "letter_ui":
            if data.get("letter_at") is not None and not _near_explicit(float(data["letter_at"]), 0.6):
                push(float(data["letter_at"]), "paper_rustle", 0.86, f"scene_{idx}_letter_open", priority_bonus=2)
            if data.get("stamp_at") is not None and not _near_explicit(float(data["stamp_at"]), 0.6):
                push(float(data["stamp_at"]), "warm_swell", 0.85, f"scene_{idx}_letter_stamp", priority_bonus=2)
            has_semantic_inside = True

        elif tpl == "body_sim":
            if data.get("snap_at") is not None and not _near_explicit(float(data["snap_at"]), 0.6):
                push(float(data["snap_at"]), "camera_shutter", 0.92, f"scene_{idx}_body_snap", priority_bonus=2)
            has_semantic_inside = True

        elif tpl == "orbit_3d_ring":
            focus_t = float(data["focus_at"]) if data.get("focus_at") is not None else (st + (ed - st) * 0.56)
            if st + 0.35 <= focus_t <= ed - 0.2 and not _near_explicit(focus_t, 0.6):
                push(focus_t, "highlight_chime", 0.80, f"scene_{idx}_orbit_focus", priority_bonus=1)
                has_semantic_inside = True

        elif tpl == "scroll_converge":
            conv_t = float(data["converge_at"]) if data.get("converge_at") is not None else (st + (ed - st) * 0.50)
            if st + 0.45 <= conv_t <= ed - 0.25 and not _near_explicit(conv_t, 0.6):
                push(max(st + 0.1, conv_t - 0.26), "swoosh_reverse", 0.72, f"scene_{idx}_conv_suck")
                push(conv_t, "riser_hit", 0.86, f"scene_{idx}_conv_hit", priority_bonus=2)
                has_semantic_inside = True

        elif tpl == "stage_wall_3d":
            f_beats = [float(x) for x in (data.get("focus_at") or data.get("beats") or []) if st + 0.3 <= float(x) <= ed - 0.2]
            if f_beats and not _near_explicit(f_beats[0], 0.6):
                push(f_beats[0], "soft_thud", 0.80, f"scene_{idx}_wall3d_focus", priority_bonus=1)
                has_semantic_inside = True

        elif tpl == "particle_converge":
            conv_t = float(data["converge_at"]) if data.get("converge_at") is not None else (st + (ed - st) * 0.52)
            if st + 0.4 <= conv_t <= ed - 0.25 and not _near_explicit(conv_t, 0.6):
                push(conv_t, "riser_hit", 0.86, f"scene_{idx}_particle_lock", priority_bonus=2)
                has_semantic_inside = True

        elif tpl == "deck_shuffle_3d":
            flips = [float(x) for x in (data.get("flip_at") or data.get("beats") or []) if st + 0.35 <= float(x) <= ed - 0.2]
            if flips:
                push(flips[0], "wood_tap", 0.74, f"scene_{idx}_deck_flip_first")
                if len(flips) >= 2 and flips[-1] - flips[0] >= 1.1:
                    push(flips[-1], "highlight_chime", 0.84, f"scene_{idx}_deck_flip_ace", priority_bonus=1)
                has_semantic_inside = True

        elif tpl == "beam_hub_matrix":
            b_pts = [float(x) for x in (data.get("beats") or []) if st + 0.4 <= float(x) <= ed - 0.2]
            if b_pts and not _near_explicit(b_pts[-1], 0.6):
                push(b_pts[-1], "highlight_chime", 0.82, f"scene_{idx}_beam_done", priority_bonus=1)
                has_semantic_inside = True

        elif tpl == "stamp_verdict_seal":
            st_at = float(data["stamp_at"]) if data.get("stamp_at") is not None else (st + 0.45)
            if st_at <= ed - 0.15 and not _near_explicit(st_at, 0.5):
                push(st_at, "stamp_slam", 0.92, f"scene_{idx}_stamp_slam", priority_bonus=3)
                has_semantic_inside = True

        elif tpl == "danmaku_barrage_storm":
            p_at = float(data["punch_at"]) if data.get("punch_at") is not None else (st + (ed - st) * 0.52)
            if p_at <= ed - 0.15 and not _near_explicit(p_at, 0.5):
                push(p_at, "riser_hit", 0.90, f"scene_{idx}_danmaku_break", priority_bonus=2)
                has_semantic_inside = True

        elif tpl == "highlighter_doc_extract":
            sw_at = st + 0.40
            if sw_at <= ed - 0.2 and not _near_explicit(sw_at, 0.5):
                push(sw_at, "marker_swipe", 0.82, f"scene_{idx}_doc_swipe", priority_bonus=1)
                has_semantic_inside = True

        elif tpl in ("kinetic_typo_stomp", "floating_wing_badges"):
            b_pts = [float(x) for x in (data.get("beats") or []) if st + 0.25 <= float(x) <= ed - 0.15]
            accent_pool = ("glass_ting", "wood_tap", "soft_thud", "highlight_chime") if tpl == "floating_wing_badges" else ("soft_thud", "whip_pan", "bass_drop", "highlight_chime")
            limit_n = len(b_pts) if is_ultra else (min(3, len(b_pts)) if is_rich else min(1, len(b_pts)))
            for k, bp in enumerate(b_pts[:limit_n]):
                push(bp, accent_pool[k % len(accent_pool)], 0.78, f"scene_{idx}_{tpl}_{k}", priority_bonus=1)
                has_semantic_inside = True

        else:
            for k_name in ("strike_at", "strike1_at", "strike2_at"):
                v = data.get(k_name)
                if isinstance(v, (int, float)) and not _near_explicit(float(v), 0.5):
                    push(float(v), "strike_slash", 0.88, f"scene_{idx}_{k_name}", priority_bonus=2, cooldown_sec=1.4)
                    has_semantic_inside = True
            if isinstance(data.get("seal_at"), (int, float)) and not _near_explicit(float(data["seal_at"]), 0.5):
                push(float(data["seal_at"]), "stamp_slam", 0.88, f"scene_{idx}_seal", priority_bonus=1)
                has_semantic_inside = True
            if isinstance(data.get("roll_at"), (int, float)) and not _near_explicit(float(data["roll_at"]), 0.5):
                push(float(data["roll_at"]), "tick_roll", 0.70, f"scene_{idx}_roll")
                has_semantic_inside = True

            if policy == "legacy":
                step_sfx = str(sc.get("step_sfx", "wood_tap"))
                if step_sfx not in assets:
                    step_sfx = "wood_tap"
                for key in ("reveal_at", "active_at", "anim_at", "beats"):
                    vals = data.get(key)
                    if isinstance(vals, list):
                        for k, rt in enumerate(vals):
                            r = float(rt)
                            if abs(r - st) >= 0.25:
                                push(r, step_sfx, 0.72, f"scene_{idx}_{key}_{k}")
            else:
                scene_has_explicit = any(st <= et <= ed for et in explicit_times)
                if (is_rich or (not has_semantic_inside and not scene_has_explicit)) and mood != "warm_story":
                    raw_points: list[float] = []
                    for key in ("beats", "reveal_at", "active_at", "anim_at"):
                        vals = data.get(key)
                        if isinstance(vals, list) and vals:
                            raw_points = [float(v) for v in vals if st + 0.28 <= float(v) <= ed - 0.20]
                            if raw_points:
                                break
                    if raw_points:
                        if is_ultra:
                            picked = raw_points[:6]
                        elif is_rich:
                            picked = raw_points[:3]
                        else:
                            picked = [raw_points[0]]
                            if (ed - st) >= 8.5 and len(raw_points) >= 3 and (raw_points[-1] - raw_points[0]) >= 3.2:
                                picked.append(raw_points[-1])
                        rich_palette = ("wood_tap", "glass_ting", "pen_click", "bubble_pop", "page_flip", "highlight_chime")
                        raw_step = str(sc.get("step_sfx", "wood_tap"))
                        for p_i, pt in enumerate(picked):
                            if is_rich:
                                cand = rich_palette[(idx + p_i) % len(rich_palette)]
                            else:
                                cand = raw_step if raw_step in assets else "wood_tap"
                                if p_i == len(picked) - 1 and len(picked) > 1 and cand in ("wood_tap", "pop_card", "tick_roll"):
                                    cand = "soft_thud" if mood == "cinematic_epic" else "highlight_chime"
                            adapted = _adapt_sfx_to_mood(cand, mood, tpl)
                            if adapted:
                                push(pt, adapted, 0.72, f"scene_{idx}_accent_{p_i}")

    # 5. 防撞 + 同音冷却 + 微爆发/复合层豁免 + 并发与长尾重叠护栏
    min_gap = 0.20 if policy == "legacy" else (0.24 if is_ultra else (0.38 if is_rich else 0.65))
    explicit_min_gap = 0.22 if is_ultra else 0.35
    default_same_cooldown = 0.8 if policy == "legacy" else (1.3 if is_ultra else (2.4 if is_rich else 4.5))

    candidates.sort(key=lambda item: (-item["priority"], item["anchor_time"], item["time"]))
    selected: list[dict[str, Any]] = []

    for item in candidates:
        t_anchor = item["anchor_time"]
        t_place = item["time"]
        name = item["name"]
        is_exp = bool(item["explicit"])
        is_burst = bool(item.get("burst"))
        is_compound = bool(item.get("compound"))
        grp = item.get("group_id")

        # 同组微爆发 (burst_group) 或复合层 (compound) 豁免全局 min_gap 与 same_cd
        same_group_bypass = bool(grp and (is_burst or is_compound))

        if not same_group_bypass:
            gap_need = explicit_min_gap if is_exp else min_gap
            if any(abs(t_anchor - kept["anchor_time"]) < gap_need for kept in selected):
                continue
            same_cd = item["cooldown_sec"] if item["cooldown_sec"] is not None else (1.4 if is_exp else default_same_cooldown)
            if any(kept["name"] == name and abs(t_anchor - kept["anchor_time"]) < same_cd for kept in selected):
                continue
        else:
            # 即便是微爆发组，也对组外无关低优事件保持并发约束（同组内部全额放行）
            if is_burst:
                same_grp_count = sum(1 for kept in selected if kept.get("group_id") == grp)
                if same_grp_count >= 7:  # 至多 1 entry + 6 burst steps
                    continue

        # 并发护栏：任意 100ms 窗口内非同一 compound 组最多 2 个同时发声
        if not is_compound:
            concurrent = [
                kept for kept in selected
                if abs(t_place - kept["time"]) < 0.10 and not (grp and kept.get("group_id") == grp)
            ]
            if len(concurrent) >= 2:
                continue

        # 长尾护栏：禁止两段长尾音在 0.65s 内相互叠糊（同 compound 组除外）
        if name in _LONG_TAIL_SFX and not is_compound:
            if any(
                kept["name"] in _LONG_TAIL_SFX
                and abs(t_place - kept["time"]) < 0.65
                and not (grp and kept.get("group_id") == grp)
                for kept in selected
            ):
                continue

        selected.append(item)

    # 6. 非 legacy 模式按簇（cluster）施加密度预算（同一 burst/compound 组计作 1 簇）
    if policy != "legacy":
        per_min_cap = 80.0 if is_ultra else (45.0 if is_rich else 22.0)
        max_clusters = max(6, int(round(duration / 60.0 * per_min_cap)))

        def _cluster_key(ev: dict[str, Any], idx_k: int) -> str:
            return str(ev["group_id"]) if ev.get("group_id") else f"solo_{idx_k}"

        cluster_map: dict[str, list[dict[str, Any]]] = {}
        for k_i, ev in enumerate(selected):
            ck = _cluster_key(ev, k_i)
            cluster_map.setdefault(ck, []).append(ev)

        if len(cluster_map) > max_clusters:
            must_keys = {
                ck
                for ck, evs in cluster_map.items()
                if any(e["explicit"] or e["name"] in ("bumper_hit", "riser_hit", "stamp_slam", "camera_shutter") for e in evs)
            }
            opt_keys = [ck for ck in cluster_map.keys() if ck not in must_keys]
            opt_keys.sort(key=lambda ck: (-max(e["priority"] for e in cluster_map[ck]), min(e["anchor_time"] for e in cluster_map[ck])))
            remain = max(0, max_clusters - len(must_keys))
            keep_keys = must_keys | set(opt_keys[:remain])
            selected = [e for ck in keep_keys for e in cluster_map[ck]]

    selected.sort(key=lambda item: (item["time"], item["anchor_time"]))

    # 7. 写入 occurrence 索引与完整峰值对齐元数据
    occ_counter: Counter[str] = Counter()
    cleaned: list[dict[str, Any]] = []
    for item in selected:
        occ = occ_counter[item["name"]]
        occ_counter[item["name"]] += 1
        cleaned.append(
            {
                "time": item["time"],
                "anchor_time": item["anchor_time"],
                "trim_start_sec": item["trim_start_sec"],
                "peak_time_sec": item["peak_time_sec"],
                "align": item["align"],
                "lead_ms": item["lead_ms"],
                "effective_peak_offset_ms": item["effective_peak_offset_ms"],
                "name": item["name"],
                "path": item["path"],
                "gain": item["gain"],
                "pan": item["pan"],
                "rate": item["rate"],
                "band": item["band"],
                "group_id": item["group_id"],
                "burst": item["burst"],
                "compound": item["compound"],
                "legacy_volume": item["legacy_volume"],
                "occurrence": occ,
                "reason": item["reason"],
            }
        )
    return cleaned


def _compute_voice_activity(voice_stereo: np.ndarray, sr: int) -> np.ndarray:
    """计算人声活跃度包络 [0.0=停顿气口, 1.0=响亮说话]（用于 BGM 与 SFX 的人声优先闪避）。"""
    n = len(voice_stereo)
    if n == 0:
        return np.zeros(0, dtype=np.float32)

    mono = np.mean(voice_stereo, axis=1).astype(np.float64)
    win = max(1, int(0.025 * sr))
    pad_n = (win - (n % win)) % win
    blocks = np.pad(mono, (0, pad_n)).reshape((-1, win))
    block_rms = np.sqrt(np.mean(blocks * blocks, axis=1))

    # 自适应锚定在人声真实电平（不再写死绝对阈值，兼容不同响度）
    p90 = float(np.percentile(block_rms, 90)) if len(block_rms) else 0.15
    low_t = max(0.012, p90 * 0.16)
    high_t = max(low_t + 0.025, p90 * 0.62)
    active = np.clip((block_rms - low_t) / (high_t - low_t), 0.0, 1.0)

    smoothed = np.empty_like(active)
    cur = 0.0
    for i, val in enumerate(active):
        alpha = 0.58 if val > cur else 0.16
        cur = cur + (float(val) - cur) * alpha
        smoothed[i] = cur
    return np.repeat(smoothed, win)[:n].astype(np.float32)


def _detect_voice_pauses(voice_stereo: np.ndarray, sr: int = SAMPLE_RATE, min_dur: float = 0.25) -> list[tuple[float, float]]:
    """从人声活跃度包络中提取连续停顿区间 [(start_s, end_s), ...]。"""
    n = len(voice_stereo)
    if n == 0:
        return []
    hop = max(1, int(0.010 * sr))  # 10ms 分辨率
    mono = np.mean(voice_stereo, axis=1).astype(np.float64)
    n_blk = n // hop
    if n_blk == 0:
        return []
    blks = mono[: n_blk * hop].reshape((n_blk, hop))
    rms = np.sqrt(np.mean(blks * blks, axis=1))
    p90 = float(np.percentile(rms, 90)) if len(rms) else 0.15
    if p90 < 0.005:
        return [(0.0, n / float(sr))]
    thr = max(0.012, p90 * 0.18)
    quiet = rms < thr

    pauses: list[tuple[float, float]] = []
    in_q = False
    q0 = 0
    for i, is_q in enumerate(quiet):
        if is_q and not in_q:
            in_q = True
            q0 = i
        elif not is_q and in_q:
            dur = (i - q0) * (hop / float(sr))
            if dur >= min_dur:
                pauses.append((round(q0 * hop / float(sr), 3), round(i * hop / float(sr), 3)))
            in_q = False
    if in_q:
        dur = (n_blk - q0) * (hop / float(sr))
        if dur >= min_dur:
            pauses.append((round(q0 * hop / float(sr), 3), round(n / float(sr), 3)))
    return pauses


def compute_lookahead_ducking_envelope(
    voice_stereo: np.ndarray,
    sr: int = SAMPLE_RATE,
    base_vol: float = 1.0,
    *,
    lookahead_ms: float = 40.0,
    attack_ms: float = 35.0,
    short_release_ms: float = 180.0,
    long_release_ms: float = 280.0,
    fade_in_sec: float = 0.15,
    fade_out_sec: float = 1.2,
    return_showreel_mask: bool = False,
) -> np.ndarray | tuple[np.ndarray, np.ndarray]:
    """前瞻式非对称动态闪避（40ms 前瞻 / 35ms 起压 / 三档停顿抬升 + >=1.5s 展示段释放 Vocal Pocket）。

    停顿抬升分档（对标 V1/V2/V3/V5）：
    - 0.25–0.45s（短气口）：+4.0 dB（+3.5~4.5dB）
    - 0.45–1.00s（章节/新闻停顿）：+7.5 dB（+6.0~9.5dB）
    - 1.00–1.50s（长呼吸段）：+9.5 dB
    - >= 1.50s（纯展示/Showreel 间奏）：+12.0 dB（+10~14dB）+ 同步淡除人声频段挖槽
    """
    n = len(voice_stereo)
    if n == 0:
        empty = np.ones((0, 1), dtype=np.float32) * base_vol
        return (empty, np.zeros((0, 1), dtype=np.float32)) if return_showreel_mask else empty

    hop = max(1, int(0.010 * sr))  # 10ms 控制率
    dt_ms = hop * 1000.0 / float(sr)
    n_blk = int(math.ceil(n / float(hop)))
    pad_n = n_blk * hop - n
    mono = np.mean(voice_stereo, axis=1).astype(np.float64)
    if pad_n > 0:
        mono = np.pad(mono, (0, pad_n))
    rms = np.sqrt(np.mean(mono.reshape((n_blk, hop)) ** 2, axis=1))

    p90 = float(np.percentile(rms, 90)) if len(rms) else 0.15
    if p90 < 0.005:
        # 零旁白纯音乐展示模式
        env = np.ones((n, 1), dtype=np.float32) * float(base_vol)
        sr_mask = np.ones((n, 1), dtype=np.float32)
        return (env, sr_mask) if return_showreel_mask else env

    low_t = max(0.012, p90 * 0.16)
    high_t = max(low_t + 0.025, p90 * 0.58)
    raw_active = np.clip((rms - low_t) / (high_t - low_t), 0.0, 1.0)

    # 40ms 前瞻：把人声活跃信号提前移位，使 BGM 在第一个辅音字头前 40ms 就先压下去
    la_blks = max(1, int(round(lookahead_ms / dt_ms)))
    lookahead_active = np.copy(raw_active)
    for k in range(1, la_blks + 1):
        lookahead_active[:-k] = np.maximum(lookahead_active[:-k], raw_active[k:])

    # 识别连续静音停顿段并按时长赋予分档目标抬升（dB）
    quiet = lookahead_active < 0.22
    target_boost_db = np.zeros(n_blk, dtype=np.float64)
    target_rel_ms = np.full(n_blk, short_release_ms, dtype=np.float64)
    showreel_blk = np.zeros(n_blk, dtype=np.float64)

    i = 0
    while i < n_blk:
        if not quiet[i]:
            i += 1
            continue
        j = i
        while j < n_blk and quiet[j]:
            j += 1
        dur_s = (j - i) * (dt_ms / 1000.0)
        if dur_s >= 1.50:
            target_boost_db[i:j] = 12.0
            target_rel_ms[i:j] = long_release_ms
            showreel_blk[i:j] = 1.0
        elif dur_s >= 1.00:
            target_boost_db[i:j] = 9.5
            target_rel_ms[i:j] = long_release_ms
            showreel_blk[i:j] = 0.5
        elif dur_s >= 0.45:
            target_boost_db[i:j] = 7.5
            target_rel_ms[i:j] = 0.5 * (short_release_ms + long_release_ms)
        elif dur_s >= 0.25:
            target_boost_db[i:j] = 4.0
            target_rel_ms[i:j] = short_release_ms
        # < 0.25s 微停顿保持 0 dB，防止抽搐泵浦
        i = j

    target_lin = 10.0 ** (target_boost_db / 20.0)
    alpha_att = 1.0 - math.exp(-dt_ms / max(5.0, attack_ms))

    sm_lin = np.empty(n_blk, dtype=np.float64)
    sm_sr = np.empty(n_blk, dtype=np.float64)
    cur = float(target_lin[0])
    cur_sr = float(showreel_blk[0])
    for idx_b in range(n_blk):
        tgt = float(target_lin[idx_b])
        if tgt < cur:
            # 人声到来 -> 快速起压 35ms
            cur = cur + (tgt - cur) * alpha_att
        else:
            # 进入停顿 -> 按短/长停顿平滑释放 180 / 280ms
            alpha_rel = 1.0 - math.exp(-dt_ms / max(20.0, float(target_rel_ms[idx_b])))
            cur = cur + (tgt - cur) * alpha_rel
        sm_lin[idx_b] = cur

        sr_t = float(showreel_blk[idx_b])
        sr_alpha = alpha_att if sr_t < cur_sr else (1.0 - math.exp(-dt_ms / max(40.0, long_release_ms)))
        cur_sr = cur_sr + (sr_t - cur_sr) * sr_alpha
        sm_sr[idx_b] = cur_sr

    # 线性插值回采样级包络（完全无阶梯拉链噪声）
    x_blk = np.arange(n_blk, dtype=np.float64) * hop
    x_smp = np.arange(n, dtype=np.float64)
    env = (np.interp(x_smp, x_blk, sm_lin) * float(base_vol)).astype(np.float32)
    sr_mask = np.interp(x_smp, x_blk, sm_sr).astype(np.float32)

    fi = min(n, int(max(0.0, fade_in_sec) * sr))
    if fi > 1:
        env[:fi] *= np.linspace(0.35, 1.0, fi, dtype=np.float32)
    fo = min(n, int(max(0.0, fade_out_sec) * sr))
    if fo > 1:
        t_out = np.linspace(0.0, np.pi / 2.0, fo, dtype=np.float32)
        env[-fo:] *= np.cos(t_out)

    if return_showreel_mask:
        return env[:, None], sr_mask[:, None]
    return env[:, None]


def _compute_ducking_envelope(
    voice_stereo: np.ndarray,
    sr: int,
    base_vol: float,
    idle_boost: float = 1.35,
) -> np.ndarray:
    """根据增强后的人声包络计算 BGM 自适应闪避增益曲线（已升级为前瞻式分档停顿闪避）。"""
    return compute_lookahead_ducking_envelope(voice_stereo, sr, base_vol=base_vol)


def _write_bgm_credits_file(
    out_dir: Path,
    bgm_plan: list[dict[str, Any]],
    custom_dir: Path = ASSETS_AUDIO_CUSTOM_DIR,
) -> Path | None:
    """汇总本片所用 CC-BY 真实 BGM 的署名信息并输出 output/credits.txt。"""
    manifest_p = custom_dir / "manifest.json"
    meta_by_file: dict[str, dict[str, Any]] = {}
    if manifest_p.is_file():
        try:
            rows = json.loads(manifest_p.read_text(encoding="utf-8"))
            if isinstance(rows, list):
                for r in rows:
                    if isinstance(r, dict):
                        if r.get("file"):
                            meta_by_file[str(r["file"])] = r
                        if r.get("slot"):
                            meta_by_file[str(r["slot"])] = r
        except Exception:
            pass

    lines: list[str] = ["# Audio & BGM Credits (Auto-AiVidio)", ""]
    seen: set[str] = set()
    for seg in bgm_plan:
        p = Path(str(seg.get("path") or ""))
        if not p.name or p.name in seen:
            continue
        seen.add(p.name)
        info = meta_by_file.get(p.name) or meta_by_file.get(p.stem)
        if info and not seg.get("is_synth_fallback"):
            title = info.get("title") or p.stem
            artist = info.get("artist") or "Unknown"
            lic = info.get("license") or "CC-BY 3.0"
            src_url = info.get("source_url") or ""
            lines.append(f"- BGM [{info.get('slot', p.stem)}]: \"{title}\" by {artist} | License: {lic}")
            if src_url:
                lines.append(f"  Source: {src_url}")
        elif seg.get("is_synth_fallback"):
            lines.append(f"- BGM [{p.stem}]: Auto-AiVidio built-in synth fallback ({p.name})")
        else:
            lines.append(f"- BGM [{p.stem}]: Local custom track ({p.name})")

    if len(lines) <= 2:
        return None
    credits_path = out_dir / "credits.txt"
    credits_path.parent.mkdir(parents=True, exist_ok=True)
    credits_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return credits_path


def render_mixed_audio(
    cut_video_path: Path,
    storyboard: dict[str, Any],
    out_wav_path: Path,
    duration: float | None = None,
    voice_out_path: Path | None = None,
    export_stems: bool = True,
    project_dir: Path | None = None,
) -> dict[str, Any]:
    """将自适应降噪人声 + 前瞻闪避真实多段 BGM + 峰值对齐宽声场微音效混合输出，并执行 EBU R128 响度闭环校准。"""
    ensure_default_audio_assets()
    eff_project_dir = Path(project_dir) if project_dir is not None else (cut_video_path.parent if cut_video_path.is_file() else None)
    if voice_out_path is None:
        voice_out_path = out_wav_path.parent / "assets" / "voice_mastered.wav"

    audio_cfg = storyboard.get("audio") or {}
    meta_audio = ((storyboard.get("meta") or {}).get("audio") or {}) if isinstance(storyboard.get("meta"), dict) else {}
    master_profile = str(audio_cfg.get("master_profile") or meta_audio.get("master_profile") or "viral_explainer").lower().strip()
    prof_spec = MASTER_PROFILES.get(master_profile, MASTER_PROFILES["viral_explainer"])

    voice, voice_metrics = extract_mastered_voice(
        cut_video_path,
        out_voice_wav=voice_out_path,
        duration=duration,
        audio_cfg=audio_cfg,
        return_metrics=True,
    )
    actual_dur = len(voice) / SAMPLE_RATE
    voice_activity = _compute_voice_activity(voice, SAMPLE_RATE)
    pause_windows = _detect_voice_pauses(voice, SAMPLE_RATE, min_dur=0.25)
    mix = voice.copy()

    # 1. BGM 总线（custom 真实曲目优先 + 智能切点吸附 + 段落能量/声场宽度 + 40ms 前瞻分档闪避 + 展示段释放挖槽）
    bgm_plan = resolve_bgm_plan(storyboard, actual_dur, pause_windows=pause_windows)
    bgm_enabled = len(bgm_plan) > 0
    any_synth_fallback = any(bool(seg.get("is_synth_fallback")) for seg in bgm_plan)
    bgm_vol = float(audio_cfg.get("bgm_volume", 0.14))
    bgm_fade_in_sec = float(audio_cfg.get("bgm_fade_in_sec", meta_audio.get("bgm_fade_in_sec", 0.15)))
    bgm_ducked = np.zeros_like(mix, dtype=np.float32)

    if bgm_enabled:
        bgm_bus_raw = np.zeros_like(mix, dtype=np.float32)
        xfade_sec = float(audio_cfg.get("bgm_crossfade_sec", 1.2))
        xfade_n = max(1, int(round(xfade_sec * SAMPLE_RATE)))
        # 根据档位标定口播活跃期 BGM 相对人声基准（viral_explainer -15..-17dB / editorial_cinema -18..-21dB）
        voice_mono_rms = float(np.sqrt(np.mean(voice[:, 0] ** 2)))
        target_under_db = float(prof_spec.get("bgm_under_voice_db", -16.0))
        profile_bgm_scale = float(10.0 ** ((target_under_db + 16.0) / 20.0)) if target_under_db < 0 else 1.0

        for idx_b, seg in enumerate(bgm_plan):
            seg_path = Path(seg["path"])
            if not seg_path.is_file():
                continue
            loop_arr = _read_audio_stereo_f32(seg_path, SAMPLE_RATE)
            if len(loop_arr) == 0:
                continue
            s0 = max(0, int(round(seg["start"] * SAMPLE_RATE)))
            s1 = min(len(mix), int(round(seg["end"] * SAMPLE_RATE)))
            seg_n = s1 - s0
            if seg_n <= 0:
                continue
            reps = int(np.ceil(seg_n / len(loop_arr)))
            tiled = np.tile(loop_arr, (reps, 1))[:seg_n].astype(np.float32)

            # 按段落 stereo_width (0.45-1.15) 塑造声场宽度弧线
            sw = float(seg.get("stereo_width", 1.0))
            if abs(sw - 1.0) > 1e-3:
                tiled = _apply_stereo_width(tiled, sw)

            # 按真实 RMS 轻微归一化 BGM 曲目，避免不同真实曲目原始响度差异导致铺底忽大忽小
            seg_rms = float(np.sqrt(np.mean(tiled * tiled)) + 1e-9)
            norm_scale = float(np.clip(0.16 / seg_rms, 0.45, 2.0)) if voice_mono_rms > 0.005 else 1.0
            energy_mult = BGM_SECTION_ENERGY_GAIN.get(str(seg.get("section_energy", "body")), 1.0)
            seg_vol = min(0.24, float(seg["volume"]) * norm_scale * profile_bgm_scale * energy_mult)

            env_seg = np.ones((seg_n, 1), dtype=np.float32) * seg_vol
            fi = min(seg_n // 3, xfade_n if idx_b > 0 else int(max(0.05, bgm_fade_in_sec) * SAMPLE_RATE))
            fo = min(seg_n // 3, xfade_n if idx_b < len(bgm_plan) - 1 else int(1.2 * SAMPLE_RATE))
            if fi > 1:
                env_seg[:fi] *= np.linspace(0.0, 1.0, fi, dtype=np.float32)[:, None]
            if fo > 1:
                env_seg[-fo:] *= np.cos(np.linspace(0.0, np.pi / 2.0, fo, dtype=np.float32))[:, None]
            bgm_bus_raw[s0:s1] += tiled * env_seg

        bgm_bus_pocket = _apply_vocal_pocket_eq(bgm_bus_raw, SAMPLE_RATE)
        duck_norm, showreel_mask = compute_lookahead_ducking_envelope(
            voice,
            SAMPLE_RATE,
            base_vol=1.0,
            fade_in_sec=bgm_fade_in_sec,
            return_showreel_mask=True,
        )
        # 在 >=1.5s 纯展示间奏窗口中平滑淡除 Vocal Pocket 挖槽，还原本真全频音乐质感
        bgm_blended = bgm_bus_pocket * (1.0 - showreel_mask) + bgm_bus_raw * showreel_mask
        bgm_ducked = (bgm_blended * duck_norm).astype(np.float32)
        mix += bgm_ducked

    bgm_path = Path(bgm_plan[0]["path"]) if bgm_plan else None
    credits_path = _write_bgm_credits_file(out_wav_path.parent, bgm_plan) if bgm_enabled else None

    # 2. 独立 SFX 总线：峰值预滚对齐 + Haas 单声道微展宽 + 三通道频谱分离 + 分级人声活跃闪避 + 安全护栏
    events = build_sfx_events(storyboard, actual_dur, project_dir=eff_project_dir, pause_windows=pause_windows)
    sfx_bus = np.zeros_like(mix, dtype=np.float32)
    sfx_cache: dict[str, np.ndarray] = {}
    for ev in events:
        p = ev["path"]
        if p not in sfx_cache:
            sfx_cache[p] = _read_audio_stereo_f32(Path(p), SAMPLE_RATE)
        raw_clip = sfx_cache[p]
        band = str(ev.get("band") or _SFX_BAND_MAP.get(ev["name"], "air"))
        # 25 条单声道素材自动施加 3–6ms Haas 立体声微展宽
        clip = _apply_haas_widening(raw_clip, SAMPLE_RATE, delay_ms=4.2, band=band)
        ev_rate = float(ev.get("rate", 1.0))
        ev_pan = float(ev.get("pan", 0.0))
        has_custom_rp = abs(ev_rate - 1.0) > 1e-3 or abs(ev_pan) > 1e-3 or bool(ev.get("burst")) or bool(ev.get("compound"))
        clip = _apply_sfx_variation(
            clip,
            ev["name"],
            int(ev.get("occurrence", 0)),
            explicit_rate=ev_rate if has_custom_rp else None,
            explicit_pan=ev_pan if has_custom_rp else None,
        )
        clip = _apply_sfx_band_separation_eq(clip, band, SAMPLE_RATE)

        trim_s = float(ev.get("trim_start_sec", 0.0))
        if trim_s > 0.0:
            trim_i = int(round(trim_s * SAMPLE_RATE))
            if trim_i >= len(clip):
                continue
            clip = clip[trim_i:]

        s0 = int(round(ev["time"] * SAMPLE_RATE))
        if s0 < 0 or s0 >= len(mix):
            continue
        take = min(len(clip), len(mix) - s0)
        if take > 0:
            # 双阈值分级退让：说话期装饰音退让 -6.5dB (0.47x)，重语义/转场退让 -4.0dB (0.63x)，气口全开
            act_slice = voice_activity[s0 : s0 + take]
            is_sem = ev["name"] in _SEMANTIC_PRIORITY_SFX or bool(ev.get("compound"))
            duck_depth = 0.37 if is_sem else 0.53
            duck_sfx = (1.0 - duck_depth * act_slice)[:, None]
            sfx_bus[s0 : s0 + take] += clip[:take] * float(ev["gain"]) * duck_sfx

    sfx_peak = 0.0
    if len(events) > 0:
        sfx_bus = _apply_sfx_voice_carve_eq(sfx_bus, SAMPLE_RATE)
        # 物理硬护栏：确保 SFX 峰值绝不超过人声 p95 有效峰值的 72%（杜绝喧宾夺主）
        voice_abs = np.abs(voice[:, 0])
        v_active = voice_abs[voice_abs > 0.015]
        voice_ref_peak = float(np.percentile(v_active, 95)) if len(v_active) > 100 else 0.30
        cur_sfx_peak = float(np.max(np.abs(sfx_bus)))
        max_allowed_sfx_peak = max(0.06, voice_ref_peak * 0.72)
        if cur_sfx_peak > max_allowed_sfx_peak:
            sfx_bus *= max_allowed_sfx_peak / cur_sfx_peak
        sfx_peak = float(np.max(np.abs(sfx_bus)))
        mix += sfx_bus

    # 3. EBU R128 母带响度闭环校准与 True Peak 安全天花板
    ebur_stats: dict[str, Any]
    if master_profile in MASTER_PROFILES and not bool(audio_cfg.get("skip_ebur128", False)):
        mix, ebur_stats = calibrate_master_loudness(mix, SAMPLE_RATE, profile=master_profile)
    else:
        mix = _soft_peak_limit(mix, ceiling_lin=0.88)
        ebur_stats = {"profile": master_profile, "integrated_lufs": None, "lra_lu": None, "true_peak_dbtp": None}

    _write_stereo_wav(out_wav_path, mix.astype(np.float32), SAMPLE_RATE)
    events_path = out_wav_path.with_name("sfx_events.json")
    events_path.write_text(json.dumps(events, ensure_ascii=False, indent=2), encoding="utf-8")

    stems_paths: dict[str, str] = {}
    if export_stems:
        stems_dir = out_wav_path.parent / "stems"
        stems_dir.mkdir(parents=True, exist_ok=True)
        voice_stem = stems_dir / "voice.wav"
        bgm_stem = stems_dir / "bgm.wav"
        sfx_stem = stems_dir / "sfx.wav"
        _write_stereo_wav(voice_stem, voice.astype(np.float32), SAMPLE_RATE)
        _write_stereo_wav(bgm_stem, bgm_ducked.astype(np.float32), SAMPLE_RATE)
        _write_stereo_wav(sfx_stem, sfx_bus.astype(np.float32), SAMPLE_RATE)
        stems_paths = {
            "dir": str(stems_dir),
            "voice": str(voice_stem),
            "bgm": str(bgm_stem),
            "sfx": str(sfx_stem),
        }

    return {
        "mixed_wav_path": str(out_wav_path),
        "voice_mastered_path": str(voice_out_path),
        "stems": stems_paths,
        "voice_metrics": voice_metrics,
        "bgm_path": str(bgm_path) if bgm_enabled else None,
        "bgm_enabled": bgm_enabled,
        "bgm_fallback_synth": any_synth_fallback,
        "bgm_volume": bgm_vol,
        "credits_path": str(credits_path) if credits_path else None,
        "master_profile": master_profile,
        "ebur128": ebur_stats,
        "sfx_count": len(events),
        "sfx_types_used": len({e["name"] for e in events}),
        "sfx_peak_level": round(sfx_peak, 4),
        "sfx_events_path": str(events_path),
        "duration": round(actual_dur, 3),
        "rms_level": round(float(np.sqrt(np.mean(mix * mix))), 4),
        "peak_level": round(float(np.max(np.abs(mix))), 4),
    }
