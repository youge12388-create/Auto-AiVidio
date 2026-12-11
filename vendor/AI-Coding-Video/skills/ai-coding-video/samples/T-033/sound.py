"""T-033 实物使用与对比测评：青水精英青年旁白 + CC0 科技感配乐 + 切换扫频与参数打勾音"""
from pathlib import Path
from synth import assets, bell, impact, tick, whoosh


def score(m):
    assets(m, Path(__file__).parent, music=0.20, duck=0.42, voice=0.95)
    m.put(impact(m), 0.35, 0.26)
    m.put(whoosh(m, 0.4, 280, 2200), 3.75, 0.15)
    m.put(whoosh(m, 0.4, 300, 2100), 7.55, 0.15)
    for k in range(6):
        m.put(tick(m, 3000), 7.8 + k * 0.24, 0.1)
    m.put(whoosh(m, 0.4, 260, 1900), 11.5, 0.14)
    m.put(bell(988, 0.75), 12.2, 0.14)
