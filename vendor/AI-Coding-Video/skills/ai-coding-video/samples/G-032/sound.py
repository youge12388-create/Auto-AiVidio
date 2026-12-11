"""G-032 MG 科学原理动画：青水温润男声旁白 + CC0 轻快科普配乐 + 活塞加压、放大镜弹出与总结提示音"""
from pathlib import Path
from synth import assets, bell, impact, tick, whoosh


def score(m):
    assets(m, Path(__file__).parent, music=0.22, duck=0.42, voice=0.95)
    m.put(whoosh(m, 0.5, 220, 1400), 2.3, 0.16)
    for k in range(5):
        m.put(tick(m, 2400), 4.0 + k * 0.55, 0.1)
    m.put(whoosh(m, 0.45, 300, 2600), 7.3, 0.18)
    m.put(impact(m), 7.7, 0.18)
    m.put(bell(880, 0.8), 11.7, 0.14)
