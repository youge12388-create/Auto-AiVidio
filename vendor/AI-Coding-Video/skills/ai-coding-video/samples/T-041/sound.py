"""T-041 PDF 课程转视频（腾讯 2026 Q3 业绩公告）：新闻主播高清旁白 + CC0 轻快专栏配乐铺底 + 翻页/荧光标注轻音效"""
from pathlib import Path
import numpy as np
from synth import SR, fade, load

HERE = Path(__file__).resolve().parent


def loop_music(path, dur, xf=1.2):
    src = load(path)
    n_target = int(round(dur * SR))
    if len(src) >= n_target:
        return src[:n_target]
    n_xf = min(int(round(xf * SR)), len(src) // 4)
    out = np.zeros((n_target, 2), dtype=np.float32)
    step = len(src) - n_xf
    pos = 0
    while pos < n_target:
        chunk = src[:min(len(src), n_target - pos)].copy()
        if pos > 0 and n_xf > 0:
            k = min(n_xf, len(chunk))
            ramp = np.linspace(0.0, 1.0, k, dtype=np.float32)[:, None]
            out[pos:pos + k] = out[pos:pos + k] * (1.0 - ramp) + chunk[:k] * ramp
            if len(chunk) > k:
                out[pos + k:pos + len(chunk)] = chunk[k:]
        else:
            out[pos:pos + len(chunk)] = chunk
        pos += step
    return out


def score(m):
    a_dir = HERE / "assets"
    dur = m.dur

    # 1. 明快克制的知识专栏底乐（旁白期稳居低位 -19dB，结语自然抬升淡出）
    mus = loop_music(a_dir / "music.mp3", dur, xf=1.2)
    t = np.arange(len(mus)) / SR
    env = np.full(len(mus), 0.14, dtype=np.float32)
    env[t < 0.35] = np.linspace(0.0, 0.24, np.sum(t < 0.35), dtype=np.float32)
    dip = (t >= 0.35) & (t < 27.6)
    env[dip] = 0.12
    rise = (t >= 27.6) & (t < 28.2)
    if np.any(rise):
        env[rise] = np.linspace(0.12, 0.28, np.sum(rise), dtype=np.float32)
    out_m = t >= 28.2
    if np.any(out_m):
        env[out_m] = np.linspace(0.28, 0.0, np.sum(out_m), dtype=np.float32)
    m.put(mus * env[:, None], 0.0, 0.90)

    # 2. 新闻主播高清旁白（t=0.35s 起，27.58s 整段清晰讲解）
    vo = fade(load(a_dir / "vo.mp3"), 0.02, 0.12)
    m.put(vo, 0.35, 1.00)

    # 3. 3D 翻页扫风与重点标注轻滴答（精准对齐课程切页与高亮节拍）
    swish = load(a_dir / "sfx_swish.mp3")
    tick = load(a_dir / "sfx_tick.mp3")
    for ts in (3.95, 8.80, 13.10, 20.15, 24.45):
        m.put(swish, ts, 0.22)
    for ts in (2.45, 5.70, 9.20, 10.90, 16.35, 21.10):
        m.put(tick, ts, 0.16)
