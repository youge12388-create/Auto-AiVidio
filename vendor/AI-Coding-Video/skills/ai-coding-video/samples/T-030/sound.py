"""T-030 代码运行与调试讲解：青水精英青年旁白 + CC0 律动配乐 + 报错重音、键盘敲击与测试通过钟声"""
from pathlib import Path
from synth import assets, bell, impact, tick, whoosh


def score(m):
    assets(m, Path(__file__).parent, music=0.20, duck=0.42, voice=0.95)
    m.put(whoosh(m, 0.35, 300, 1800), 0.1, 0.14)
    m.put(impact(m), 3.7, 0.28)
    m.put(whoosh(m, 0.4, 340, 2200), 7.5, 0.14)
    for k in range(8):
        m.put(tick(m, 3100), 8.0 + k * 0.26, 0.1)
    m.put(bell(1046, 0.9), 12.9, 0.16)
