"""T-036 个性化年度报告批量生成：温润男声旁白 + CC0 轻快配乐 + 用户切换与徽章解锁提示音"""
from pathlib import Path
from synth import assets, bell, tick, whoosh

def score(m):
    assets(m, Path(__file__).parent, music=0.20, duck=0.48, voice=0.96)
    for k in range(4):
        m.put(tick(m, 2200), 1.4 + k * 0.4, 0.08)
    m.put(bell(880, 0.6), 4.6, 0.11)
    m.put(whoosh(m, 0.45, 280, 1800), 6.8, 0.14)
    m.put(bell(1046.5, 0.7), 10.6, 0.12)
