"""广播级人声自适应降噪母带处理、多情绪 BGM 与内容驱动拟真微音效混音模块。"""

from __future__ import annotations

import json
import subprocess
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
    "bumper_hit": 8,
    "camera_shutter": 8,
    "strike_slash": 7,
    "paper_rustle": 7,
    "cash_chime": 6,
    "highlight_chime": 6,
    "warm_swell": 6,
    "scan_ping": 5,
    "msg_pop": 5,
    "swoosh_reverse": 4,
    "whoosh_cut": 4,
    "soft_thud": 4,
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
    "tick_roll": 0.62,
    "msg_pop": 0.74,
    "soft_thud": 0.84,
    "paper_rustle": 0.85,
    "whoosh_cut": 0.78,
    "swoosh_reverse": 0.80,
    "scan_ping": 0.76,
    "warm_swell": 0.82,
    "camera_shutter": 0.90,
    "strike_slash": 0.88,
    "highlight_chime": 0.82,
    "cash_chime": 0.84,
    "bumper_hit": 0.96,
    "riser_hit": 0.92,
}

# 适合微幅变调（Round-Robin）的打击/拟音类音效；和声类只做声像与明暗微调以免跑调
_PITCH_VARIATION_ALLOWED = {
    "wood_tap",
    "pop_card",
    "soft_thud",
    "ui_click",
    "tick_roll",
    "msg_pop",
    "whoosh_cut",
    "swoosh_reverse",
    "paper_rustle",
    "camera_shutter",
    "strike_slash",
}

BGM_STYLE_MAP: dict[str, str] = {
    "tech_groove": "bgm_groove_tech",
    "groove_tech": "bgm_groove_tech",
    "business_pulse": "bgm_business_pulse",
    "warm_story": "bgm_warm_story",
    "cinematic_epic": "bgm_cinematic_epic",
    "clean_minimal": "bgm_clean_minimal",
}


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


def _apply_sfx_voice_carve_eq(stereo: np.ndarray, sr: int = SAMPLE_RATE) -> np.ndarray:
    """对 SFX 总线施加温和人声让位 EQ（2.4kHz -3dB + >7kHz 柔和高切），确保动效退居人声身后。"""
    n = len(stereo)
    if n < 64:
        return stereo
    freqs = np.fft.rfftfreq(n, 1.0 / sr)
    dip_vocal = -3.2 * np.exp(-0.5 * ((freqs - 2400.0) / 780.0) ** 2)
    hi_soft = -3.5 / (1.0 + (7000.0 / np.maximum(freqs, 1.0)) ** 3.0)
    gain_curve = 10.0 ** ((dip_vocal + hi_soft) / 20.0)
    out = np.empty_like(stereo, dtype=np.float32)
    for ch in range(stereo.shape[1]):
        spec = np.fft.rfft(stereo[:, ch].astype(np.float64))
        out[:, ch] = np.fft.irfft(spec * gain_curve, n=n).astype(np.float32)
    return out


def _apply_sfx_variation(clip: np.ndarray, name: str, occurrence_idx: int) -> np.ndarray:
    """Round-Robin 物理微变体：同一种音效重复出现时微调音高/声像/呼吸，消除机械复制感。"""
    if occurrence_idx <= 0 or len(clip) < 64:
        return clip
    out = clip.astype(np.float32).copy()

    # 1. 对拟音/触感类施加温和音高与时值微偏（±3.5%~±6%）
    if name in _PITCH_VARIATION_ALLOWED:
        rates = (1.0, 1.045, 0.96, 1.07, 0.935)
        rate = rates[occurrence_idx % len(rates)]
        if abs(rate - 1.0) > 1e-3:
            new_n = max(32, int(round(len(out) / rate)))
            x_old = np.linspace(0.0, 1.0, len(out), dtype=np.float64)
            x_new = np.linspace(0.0, 1.0, new_n, dtype=np.float64)
            l_new = np.interp(x_new, x_old, out[:, 0])
            r_new = np.interp(x_new, x_old, out[:, 1])
            out = np.column_stack([l_new, r_new]).astype(np.float32)

    # 2. 轻微立体声声像呼吸（-10% ~ +10%）+ 自然力度微差
    pans = (0.0, -0.10, 0.10, -0.06, 0.06)
    pan = pans[occurrence_idx % len(pans)]
    out[:, 0] *= float(1.0 - pan)
    out[:, 1] *= float(1.0 + pan)

    dyn = (1.0, 0.93, 0.97, 0.90)
    out *= float(dyn[occurrence_idx % len(dyn)])
    return out


def ensure_default_audio_assets(
    audio_dir: Path = ASSETS_AUDIO_V3_DIR,
    custom_dir: Path = ASSETS_AUDIO_CUSTOM_DIR,
) -> dict[str, Path]:
    """确保新版 v3 多风格 BGM（5 套）与 17 类拟真多材质微音效 WAV 资产存在；优先覆盖本地 custom 真实 Foley。"""
    audio_dir.mkdir(parents=True, exist_ok=True)
    builders = {
        "bgm_groove_tech": _synth_bgm_groove_tech,
        "bgm_business_pulse": _synth_bgm_business_pulse,
        "bgm_warm_story": _synth_bgm_warm_story,
        "bgm_cinematic_epic": _synth_bgm_cinematic_epic,
        "bgm_clean_minimal": _synth_bgm_clean_minimal,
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
    }
    paths: dict[str, Path] = {}
    for name, fn in builders.items():
        # 若用户在 assets/audio/custom/ 放入了真实录音素材，自动优先使用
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


def resolve_bgm_plan(
    storyboard: dict[str, Any],
    duration: float,
    audio_dir: Path = ASSETS_AUDIO_V3_DIR,
) -> list[dict[str, Any]]:
    """解析单风格或多情绪分段 BGM 计划（每段包含 start, end, path, volume, style）。"""
    assets = ensure_default_audio_assets(audio_dir)
    audio_cfg = storyboard.get("audio") or {}
    if not bool(audio_cfg.get("bgm_enabled", True)):
        return []
    default_vol = float(audio_cfg.get("bgm_volume", 0.14))

    raw_segs = audio_cfg.get("bgm_segments")
    if isinstance(raw_segs, list) and raw_segs:
        plan: list[dict[str, Any]] = []
        for seg in sorted(raw_segs, key=lambda x: float(x.get("start", 0.0))):
            st = max(0.0, float(seg.get("start", 0.0)))
            ed = min(duration, float(seg.get("end", duration)))
            if ed - st < 0.5:
                continue
            custom_p = seg.get("path")
            style = str(seg.get("style", "business_pulse"))
            if custom_p and Path(custom_p).is_file():
                p = Path(custom_p)
            else:
                key = BGM_STYLE_MAP.get(style, style if style in assets else "bgm_groove_tech")
                p = assets.get(key, assets["bgm_groove_tech"])
            plan.append(
                {
                    "start": round(st, 3),
                    "end": round(ed, 3),
                    "path": str(p),
                    "volume": float(seg.get("volume", default_vol)),
                    "style": style,
                }
            )
        if plan:
            return plan

    custom_bgm = audio_cfg.get("bgm_path")
    style = str(audio_cfg.get("bgm_style", "tech_groove"))
    if custom_bgm and Path(custom_bgm).is_file():
        bgm_path = Path(custom_bgm)
    else:
        key = BGM_STYLE_MAP.get(style, style if style in assets else "bgm_groove_tech")
        bgm_path = assets.get(key, assets["bgm_groove_tech"])
    if default_vol <= 0.0 or not bgm_path.is_file():
        return []
    return [
        {
            "start": 0.0,
            "end": round(duration, 3),
            "path": str(bgm_path),
            "volume": default_vol,
            "style": style,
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
        # 2. 黄金母带顺序 A：先在原始线性动态上切次声 + 自适应柔和 STFT Wiener 稳态降噪
        #    （必须先降噪再压缩！避免压缩器先把底噪和人声拉近导致降噪失效或产生泵浦沙沙声）
        hp_cmd = [
            ffmpeg_bin,
            "-v",
            "error",
            "-i",
            str(cut_video_path),
            "-vn",
            "-af",
            "highpass=f=85:poles=2",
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

        nf_db = raw_stats["noise_p05_db"]
        if denoise_mode == "off":
            wiener_atten, oversub, exp_atten = 0.0, 1.0, 0.0
            applied_mode = "off"
        elif denoise_mode == "light":
            wiener_atten, oversub, exp_atten = 7.5, 1.30, 3.5
            applied_mode = "light"
        elif denoise_mode == "medium":
            wiener_atten, oversub, exp_atten = 13.0, 1.65, 6.5
            applied_mode = "medium"
        else:
            if nf_db <= -55.0:
                wiener_atten, oversub, exp_atten = 6.0, 1.20, 2.5
                applied_mode = "auto_clean"
            elif nf_db <= -38.0:
                wiener_atten, oversub, exp_atten = 12.5, 1.65, 6.0
                applied_mode = "auto_moderate"
            else:
                wiener_atten, oversub, exp_atten = 14.5, 1.80, 7.5
                applied_mode = "auto_strong"

        if wiener_atten > 0.5:
            mono = _soft_stft_wiener_denoise(mono, SAMPLE_RATE, max_atten_db=wiener_atten, oversub=oversub)

        # 3. 黄金母带顺序 B：降噪后再做温和音色清理 + 去齿音 + 轻度动态控制（彻底修复旧版 makeup=6.5 灾难）
        #    - 240Hz -1.5dB 轻去房间浑浊，2800Hz 仅 +0.8dB 温和提清
        #    - deesser 抚平 48kbps AAC 齿音嘶沙毛刺，lowpass=13500Hz 去无用极高频噪声
        #    - acompressor: threshold=-16dB, ratio=1.8, makeup=1.08 (+0.7dB 线性倍率！), knee=4
        #    - alimiter: level=false 关闭自动补益，纯作真峰透明防削波保护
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
    is_warm = mood == "warm_story" or scene_tpl == "letter_ui"
    is_epic = mood == "cinematic_epic"
    is_minimal = mood == "clean_minimal"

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


def build_sfx_events(
    storyboard: dict[str, Any],
    duration: float,
    audio_dir: Path = ASSETS_AUDIO_V3_DIR,
) -> list[dict[str, Any]]:
    """根据叙事内容、BGM 情绪氛围与真实素材轨生成克制、多样化、贴合语义的微音效清单。"""
    assets = ensure_default_audio_assets(audio_dir)
    audio_cfg = storyboard.get("audio") or {}
    if not bool(audio_cfg.get("sfx_enabled", True)):
        return []

    policy = str(audio_cfg.get("sfx_policy", "curated")).lower().strip()
    master_sfx = _normalize_sfx_master_volume(audio_cfg)
    if master_sfx <= 0.001:
        return []

    bgm_plan = resolve_bgm_plan(storyboard, duration, audio_dir=audio_dir)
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
    ) -> None:
        if t < 0.04 or t > max(0.08, duration - 0.12):
            return
        if name not in assets:
            return
        role_scale = _SFX_ROLE_SCALE.get(name, 0.78)
        eff_gain = min(0.32, max(0.03, rel_gain * role_scale * master_sfx))
        candidates.append(
            {
                "time": round(float(t), 3),
                "name": name,
                "path": str(assets[name]),
                "gain": round(eff_gain, 4),
                "priority": _SFX_PRIORITY.get(name, 2) + (6 if explicit else 0) + priority_bonus,
                "explicit": explicit,
                "cooldown_sec": cooldown_sec,
                "reason": reason,
            }
        )

    # 1. 显式内容点睛 SFX（由导演按台词内容精准指定，优先级最高）
    explicit_times: list[float] = []
    for c_idx, cue in enumerate(audio_cfg.get("sfx_cues") or []):
        cname = str(cue.get("name", ""))
        ct = float(cue.get("t", 0.0))
        if cname in assets:
            explicit_times.append(ct)
            # 即使显式指定了 pop_card，也升级为温润 wood_tap 避免廉价电子感
            mapped = "wood_tap" if (policy != "legacy" and cname == "pop_card") else cname
            push(
                ct,
                mapped,
                min(1.10, float(cue.get("gain", 0.95))),
                f"cue_{c_idx}_{mapped}",
                explicit=True,
                cooldown_sec=1.4 if mapped == "strike_slash" else None,
            )

    def _near_explicit(t: float, window: float = 0.75) -> bool:
        return any(abs(t - et) < window for et in explicit_times)

    # 2. 原生真实媒体轨 media_clips（按真实素材语义匹配极轻质感过渡）
    for m_idx, clip in enumerate(storyboard.get("media_clips") or []):
        st = float(clip.get("start", 0.0))
        if st < 0.35 or _near_explicit(st, 0.8):
            continue
        layout = str(clip.get("layout", "full"))
        mtype = str(clip.get("media_type", "photo"))
        mood = _mood_at_time(bgm_plan, st)
        if layout == "full" and mtype == "video":
            snd = "warm_swell" if mood == "warm_story" else "swoosh_reverse"
            push(st, snd, 0.82, f"media_{m_idx}_video_full", priority_bonus=2)
        elif layout == "overlay" and mtype == "receipt":
            push(st, "paper_rustle", 0.78, f"media_{m_idx}_receipt_overlay", priority_bonus=2)
        elif layout == "right_panel":
            snd = "paper_rustle" if mood == "warm_story" else "soft_thud"
            push(st, snd, 0.72, f"media_{m_idx}_right_panel", priority_bonus=1)

    # 3. 人像机位切换（克制原则：Punch Zoom 静默、普通切回真人静默，仅大幅版式切换轻过渡）
    person_kfs = sorted(storyboard.get("person") or [], key=lambda x: float(x.get("t", 0.0)))
    last_cam_sfx_t = -99.0
    cam_alt = 0
    for i, kf in enumerate(person_kfs):
        if i == 0:
            continue
        t = float(kf.get("t", 0.0))
        prev_mode = str(person_kfs[i - 1].get("mode", "full"))
        cur_mode = str(kf.get("mode", "full"))
        if policy != "legacy":
            # 同模式微推镜（Punch Zoom）绝对不加风声
            if cur_mode == prev_mode:
                continue
            # 切回真人露脸自然说话，不需要强行“咻”一声抢嘴
            if cur_mode == "full":
                continue
            if t - last_cam_sfx_t < 8.5 or _near_explicit(t, 0.85):
                continue
            mood = _mood_at_time(bgm_plan, t)
            snd = "warm_swell" if mood == "warm_story" else ("whoosh_cut" if cam_alt % 2 == 0 else "swoosh_reverse")
            push(t, snd, 0.72, f"person_{prev_mode}_to_{cur_mode}", cooldown_sec=8.0)
            last_cam_sfx_t = t
            cam_alt += 1
        else:
            push(t, "whoosh_cut", 0.78, f"person_{cur_mode}")

    # 4. 叙事场景与内容关键转折（情绪适配 + 材质多样化 + 绝不给每个节奏点机械刷屏）
    scenes = storyboard.get("scenes") or []
    last_scene_enter_t = -99.0
    enter_cycle = ("wood_tap", "soft_thud", "swoosh_reverse")
    enter_cycle_idx = 0

    for idx, sc in enumerate(scenes):
        st = float(sc.get("start", 0.0))
        ed = float(sc.get("end", 0.0))
        tpl = str(sc.get("template", ""))
        data = sc.get("data") or {}
        mood = _mood_at_time(bgm_plan, st)

        if tpl == "chapter_bumper":
            push(st, "bumper_hit", 0.98, f"scene_{idx}_bumper", priority_bonus=3)
            last_scene_enter_t = st
            continue

        # 4a. 场景入场（精选而非逢幕必响）
        custom_sfx = sc.get("sfx")
        if custom_sfx != "none" and not _near_explicit(st, 0.7):
            chosen_enter: str | None = None
            if isinstance(custom_sfx, str) and custom_sfx in assets:
                if policy == "legacy":
                    chosen_enter = custom_sfx
                elif custom_sfx in ("scan_ping", "camera_shutter", "paper_rustle", "highlight_chime", "cash_chime", "riser_hit", "strike_slash"):
                    chosen_enter = _adapt_sfx_to_mood(custom_sfx, mood, tpl)
                elif st - last_scene_enter_t >= 5.0 and tpl not in ("chat_battle", "social_feed_sim", "letter_ui"):
                    chosen_enter = _adapt_sfx_to_mood(custom_sfx, mood, tpl)
            elif tpl == "quote":
                chosen_enter = "warm_swell" if mood == "warm_story" else "highlight_chime"
            elif tpl in ("browser_agent", "radar_to_sheet", "body_sim"):
                chosen_enter = "scan_ping"
            elif policy == "legacy" and tpl != "person_callout":
                chosen_enter = "pop_card"
            elif st - last_scene_enter_t >= 6.0 and tpl not in ("person_callout", "chat_battle", "social_feed_sim", "letter_ui", "cutaway_hold"):
                cand = enter_cycle[enter_cycle_idx % len(enter_cycle)]
                enter_cycle_idx += 1
                chosen_enter = _adapt_sfx_to_mood(cand, mood, tpl)

            if chosen_enter:
                push(st, chosen_enter, 0.78, f"scene_{idx}_{tpl}_enter")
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
                # 仅点首行入库，不再每行嘀嘀嘀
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
            # 聊天模拟只对最多 3 条间隔 >= 1.5s 的核心气泡配轻柔水滴音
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
            # 温情信件幕：只给展信翻纸 + 终局印章暖托，彻底消除 7 声塑料 pop_card
            if data.get("letter_at") is not None and not _near_explicit(float(data["letter_at"]), 0.6):
                push(float(data["letter_at"]), "paper_rustle", 0.86, f"scene_{idx}_letter_open", priority_bonus=2)
            if data.get("stamp_at") is not None and not _near_explicit(float(data["stamp_at"]), 0.6):
                push(float(data["stamp_at"]), "warm_swell", 0.85, f"scene_{idx}_letter_stamp", priority_bonus=2)
            has_semantic_inside = True

        elif tpl == "body_sim":
            if data.get("snap_at") is not None and not _near_explicit(float(data["snap_at"]), 0.6):
                push(float(data["snap_at"]), "camera_shutter", 0.92, f"scene_{idx}_body_snap", priority_bonus=2)
            has_semantic_inside = True

        else:
            # 通用/定制模板：优先识别语义时间点（strike / snap / letter / seal / roll）
            for k_name in ("strike_at", "strike1_at", "strike2_at"):
                v = data.get(k_name)
                if isinstance(v, (int, float)) and not _near_explicit(float(v), 0.5):
                    push(float(v), "strike_slash", 0.88, f"scene_{idx}_{k_name}", priority_bonus=2, cooldown_sec=1.4)
                    has_semantic_inside = True
            if isinstance(data.get("seal_at"), (int, float)) and not _near_explicit(float(data["seal_at"]), 0.5):
                push(float(data["seal_at"]), "soft_thud", 0.84, f"scene_{idx}_seal", priority_bonus=1)
                has_semantic_inside = True
            if isinstance(data.get("roll_at"), (int, float)) and not _near_explicit(float(data["roll_at"]), 0.5):
                push(float(data["roll_at"]), "tick_roll", 0.70, f"scene_{idx}_roll")
                has_semantic_inside = True

            # 常规 beats/reveal_at/active_at/anim_at：克制精选，绝不逐个狂轰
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
                if not has_semantic_inside and not scene_has_explicit and mood != "warm_story":
                    raw_points: list[float] = []
                    for key in ("beats", "reveal_at", "active_at", "anim_at"):
                        vals = data.get(key)
                        if isinstance(vals, list) and vals:
                            raw_points = [float(v) for v in vals if st + 0.35 <= float(v) <= ed - 0.25]
                            if raw_points:
                                break
                    if raw_points:
                        # 仅精选 1 个代表转折点（长镜头 >8s 最多 2 个），并避开同音复读
                        picked = [raw_points[0]]
                        if (ed - st) >= 8.5 and len(raw_points) >= 3 and (raw_points[-1] - raw_points[0]) >= 3.2:
                            picked.append(raw_points[-1])
                        raw_step = str(sc.get("step_sfx", "wood_tap"))
                        for p_i, pt in enumerate(picked):
                            cand = raw_step if raw_step in assets else "wood_tap"
                            if p_i == len(picked) - 1 and len(picked) > 1 and cand in ("wood_tap", "pop_card", "tick_roll"):
                                cand = "soft_thud" if mood == "cinematic_epic" else "highlight_chime"
                            adapted = _adapt_sfx_to_mood(cand, mood, tpl)
                            if adapted:
                                push(pt, adapted, 0.72, f"scene_{idx}_accent_{p_i}")

    # 5. 防撞 + 同音冷却 + 舒适密度与多样性门控
    min_gap = 0.20 if policy == "legacy" else 0.65
    explicit_min_gap = 0.35
    default_same_cooldown = 0.8 if policy == "legacy" else 4.5

    # 高优先级优先占位
    candidates.sort(key=lambda item: (-item["priority"], item["time"]))
    selected: list[dict[str, Any]] = []

    for item in candidates:
        t = item["time"]
        name = item["name"]
        is_exp = bool(item["explicit"])
        gap_need = explicit_min_gap if is_exp else min_gap

        # 全局时间间隔防撞
        if any(abs(t - kept["time"]) < gap_need for kept in selected):
            continue

        # 同类音效防机械复读冷却（显式指定且带专用冷却的除外）
        same_cd = item["cooldown_sec"] if item["cooldown_sec"] is not None else (2.0 if is_exp else default_same_cooldown)
        if any(kept["name"] == name and abs(t - kept["time"]) < same_cd for kept in selected):
            continue

        selected.append(item)

    # 6. 非 legacy 模式施加舒适节奏上限（约 <= 18 次/分钟，绝不裁剪显式 cues 与大章扉页）
    if policy != "legacy":
        max_total = max(6, int(round(duration / 60.0 * 18.0)))
        if len(selected) > max_total:
            must_keep = [e for e in selected if e["explicit"] or e["name"] in ("bumper_hit", "riser_hit", "camera_shutter")]
            optional = [e for e in selected if e not in must_keep]
            optional.sort(key=lambda item: (-item["priority"], item["time"]))
            remain = max(0, max_total - len(must_keep))
            selected = must_keep + optional[:remain]

    selected.sort(key=lambda item: item["time"])

    # 7. 为每次出现写入 occurrence 索引（供混音阶段做 Round-Robin 物理微变体）
    occ_counter: Counter[str] = Counter()
    cleaned: list[dict[str, Any]] = []
    for item in selected:
        occ = occ_counter[item["name"]]
        occ_counter[item["name"]] += 1
        cleaned.append(
            {
                "time": item["time"],
                "name": item["name"],
                "path": item["path"],
                "gain": item["gain"],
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
    low_t = max(0.015, p90 * 0.18)
    high_t = max(low_t + 0.03, p90 * 0.65)
    active = np.clip((block_rms - low_t) / (high_t - low_t), 0.0, 1.0)

    smoothed = np.empty_like(active)
    cur = 0.0
    for i, val in enumerate(active):
        alpha = 0.55 if val > cur else 0.12
        cur = cur + (float(val) - cur) * alpha
        smoothed[i] = cur
    return np.repeat(smoothed, win)[:n].astype(np.float32)


def _compute_ducking_envelope(
    voice_stereo: np.ndarray,
    sr: int,
    base_vol: float,
    idle_boost: float = 1.35,
) -> np.ndarray:
    """根据增强后的人声包络计算 BGM 自适应闪避增益曲线。"""
    n = len(voice_stereo)
    if n == 0:
        return np.ones((0, 1), dtype=np.float32) * base_vol

    activity = _compute_voice_activity(voice_stereo, sr)
    env = (base_vol * (idle_boost - (idle_boost - 1.0) * activity)).astype(np.float32)

    fi = min(n, int(0.45 * sr))
    if fi > 0:
        env[:fi] *= np.linspace(0.25, 1.0, fi, dtype=np.float32)
    fo = min(n, int(1.5 * sr))
    if fo > 0:
        t_out = np.linspace(0.0, np.pi / 2.0, fo, dtype=np.float32)
        env[-fo:] *= np.cos(t_out)
    return env[:, None]


def render_mixed_audio(
    cut_video_path: Path,
    storyboard: dict[str, Any],
    out_wav_path: Path,
    duration: float | None = None,
    voice_out_path: Path | None = None,
) -> dict[str, Any]:
    """将自适应降噪人声 + 挖槽闪避多情绪 BGM + 人声优先让位拟真微音效混合输出为 48kHz WAV。"""
    ensure_default_audio_assets()
    if voice_out_path is None:
        voice_out_path = out_wav_path.parent / "assets" / "voice_mastered.wav"

    audio_cfg = storyboard.get("audio") or {}
    voice, voice_metrics = extract_mastered_voice(
        cut_video_path,
        out_voice_wav=voice_out_path,
        duration=duration,
        audio_cfg=audio_cfg,
        return_metrics=True,
    )
    actual_dur = len(voice) / SAMPLE_RATE
    voice_activity = _compute_voice_activity(voice, SAMPLE_RATE)
    mix = voice.copy()

    # 1. BGM 总线（人声频段挖槽 + 温和自适应闪避，音量自动压在安全铺底区间）
    bgm_plan = resolve_bgm_plan(storyboard, actual_dur)
    bgm_enabled = len(bgm_plan) > 0
    bgm_vol = float(audio_cfg.get("bgm_volume", 0.14))

    if bgm_enabled:
        bgm_bus = np.zeros_like(mix, dtype=np.float32)
        xfade_sec = float(audio_cfg.get("bgm_crossfade_sec", 1.2))
        xfade_n = max(1, int(round(xfade_sec * SAMPLE_RATE)))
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
            # 轻度收敛过高 bgm_volume，防止背景音乐和底噪浑在一起抢人声
            seg_vol = min(0.18, float(seg["volume"]) * 0.78)
            env_seg = np.ones((seg_n, 1), dtype=np.float32) * seg_vol
            fi = min(seg_n // 3, xfade_n if idx_b > 0 else int(0.45 * SAMPLE_RATE))
            fo = min(seg_n // 3, xfade_n if idx_b < len(bgm_plan) - 1 else int(1.5 * SAMPLE_RATE))
            if fi > 1:
                env_seg[:fi] *= np.linspace(0.0, 1.0, fi, dtype=np.float32)[:, None]
            if fo > 1:
                env_seg[-fo:] *= np.cos(np.linspace(0.0, np.pi / 2.0, fo, dtype=np.float32))[:, None]
            bgm_bus[s0:s1] += tiled * env_seg

        bgm_bus = _apply_vocal_pocket_eq(bgm_bus, SAMPLE_RATE)
        duck_norm = _compute_ducking_envelope(voice, SAMPLE_RATE, base_vol=1.0, idle_boost=1.32)
        mix += bgm_bus * duck_norm

    bgm_path = Path(bgm_plan[0]["path"]) if bgm_plan else None

    # 2. 独立 SFX 总线：Round-Robin 物理微变体 + 实时人声活跃闪避 + 人声频段让位 EQ + 峰值护栏
    events = build_sfx_events(storyboard, actual_dur)
    sfx_bus = np.zeros_like(mix, dtype=np.float32)
    sfx_cache: dict[str, np.ndarray] = {}
    for ev in events:
        p = ev["path"]
        if p not in sfx_cache:
            sfx_cache[p] = _read_audio_stereo_f32(Path(p), SAMPLE_RATE)
        clip = _apply_sfx_variation(sfx_cache[p], ev["name"], int(ev.get("occurrence", 0)))
        s0 = int(round(ev["time"] * SAMPLE_RATE))
        if s0 >= len(mix):
            continue
        take = min(len(clip), len(mix) - s0)
        if take > 0:
            # 人物正在清晰说话时，动效自动再向后退让约 -4.2dB，气口处自然凸显
            act_slice = voice_activity[s0 : s0 + take]
            duck_sfx = (1.0 - 0.38 * act_slice)[:, None]
            sfx_bus[s0 : s0 + take] += clip[:take] * float(ev["gain"]) * duck_sfx

    sfx_peak = 0.0
    if len(events) > 0:
        sfx_bus = _apply_sfx_voice_carve_eq(sfx_bus, SAMPLE_RATE)
        # 物理硬护栏：确保 SFX 峰值绝不超过人声 p95 有效峰值的 75%（杜绝喧宾夺主）
        voice_abs = np.abs(voice[:, 0])
        v_active = voice_abs[voice_abs > 0.015]
        voice_ref_peak = float(np.percentile(v_active, 95)) if len(v_active) > 100 else 0.30
        cur_sfx_peak = float(np.max(np.abs(sfx_bus)))
        max_allowed_sfx_peak = max(0.06, voice_ref_peak * 0.72)
        if cur_sfx_peak > max_allowed_sfx_peak:
            sfx_bus *= max_allowed_sfx_peak / cur_sfx_peak
        sfx_peak = float(np.max(np.abs(sfx_bus)))
        mix += sfx_bus

    # 3. 温柔总线峰值安全保护（不再像旧版强压到 -7dB 破坏动态）
    peak = float(np.max(np.abs(mix)))
    if peak > 0.90:
        knee = 0.86
        mag = np.abs(mix)
        excess = np.maximum(0.0, mag - knee)
        limited = knee + 0.06 * np.tanh(excess / 0.06)
        mix = (np.sign(mix) * np.where(mag > knee, limited, mag)).astype(np.float32)

    _write_stereo_wav(out_wav_path, mix.astype(np.float32), SAMPLE_RATE)
    events_path = out_wav_path.with_name("sfx_events.json")
    events_path.write_text(json.dumps(events, ensure_ascii=False, indent=2), encoding="utf-8")

    return {
        "mixed_wav_path": str(out_wav_path),
        "voice_mastered_path": str(voice_out_path),
        "voice_metrics": voice_metrics,
        "bgm_path": str(bgm_path) if bgm_enabled else None,
        "bgm_enabled": bgm_enabled,
        "bgm_volume": bgm_vol,
        "sfx_count": len(events),
        "sfx_types_used": len({e["name"] for e in events}),
        "sfx_peak_level": round(sfx_peak, 4),
        "sfx_events_path": str(events_path),
        "duration": round(actual_dur, 3),
        "rms_level": round(float(np.sqrt(np.mean(mix * mix))), 4),
        "peak_level": round(float(np.max(np.abs(mix))), 4),
    }
