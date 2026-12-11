"""T-034 三维结构与机制讲解：青水沉稳高管旁白 + CC0 科技配乐 + 剖面切开扫频与单向阀节奏机械微音"""
from pathlib import Path
from synth import assets, bell, impact, tick, whoosh


def score(m):
    assets(m, Path(__file__).parent, music=0.20, duck=0.42, voice=0.95)
    m.put(whoosh(m, 0.55, 220, 1800), 3.4, 0.16)
    m.put(impact(m), 5.2, 0.18)
    for k in range(8):
        m.put(tick(m, 2200), 5.8 + k * 1.1, 0.1)
    m.put(bell(880, 0.7), 11.9, 0.12)
