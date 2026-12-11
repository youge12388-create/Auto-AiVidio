"""G-037 活动宣传与会后回顾双版联展：活力少女公开音色 + 轻快 CC0 底乐 + 会前会后章节切换音"""
from pathlib import Path
from synth import assets, bell, impact, tick, whoosh

def score(m):
    assets(m, Path(__file__).parent, music=0.22, duck=0.46, voice=0.95)
    for k in range(3):
        m.put(tick(m, 2500), 1.8 + k * 0.7, 0.09)
    m.put(whoosh(m, 0.45, 320, 2200), 7.3, 0.16)
    m.put(impact(m), 7.55, 0.16)
    m.put(bell(1046.5, 0.9), 12.6, 0.11)
