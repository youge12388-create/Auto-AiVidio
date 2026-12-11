"""T-029 企业经营汇报：青水沉稳高管旁白 + CC0 配乐 + 镜头推进扫频与预警提示音"""
from pathlib import Path
from synth import assets, beep, bell, impact, tick, whoosh


def score(m):
    assets(m, Path(__file__).parent, music=0.21, duck=0.42, voice=0.95)
    m.put(impact(m), 0.12, 0.28)
    m.put(whoosh(m, 0.45, 280, 2200), 3.6, 0.16)
    m.put(whoosh(m, 0.45, 320, 2400), 7.4, 0.16)
    m.put(impact(m), 8.6, 0.22)
    m.put(whoosh(m, 0.45, 300, 2000), 11.35, 0.14)
    m.put(bell(880, 0.8), 12.4, 0.12)
    for k in range(4):
        m.put(tick(m, 2600), 0.4 + k * 0.18, 0.08)
