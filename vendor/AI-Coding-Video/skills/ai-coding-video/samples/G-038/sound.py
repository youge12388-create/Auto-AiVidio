"""G-038 同脚本三画风独立对照演绎：温润男声公开音色 + 轻快 CC0 底乐 + 5s/10s 画风切换触感音"""
from pathlib import Path
from synth import assets, bell, whoosh

def score(m):
    assets(m, Path(__file__).parent, music=0.22, duck=0.46, voice=0.95)
    m.put(whoosh(m, 0.42, 260, 1900), 6.0, 0.16)
    m.put(bell(880, 0.6), 6.2, 0.11)
    m.put(whoosh(m, 0.42, 300, 2200), 10.1, 0.16)
    m.put(bell(1046.5, 0.7), 10.3, 0.12)
