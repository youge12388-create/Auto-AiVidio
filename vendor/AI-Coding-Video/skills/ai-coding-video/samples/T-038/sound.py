"""T-038 新闻更正与持续事件追踪：新闻女声旁白 + CC0 紧迫底乐 + 盖章重击与事实对照提示音"""
from pathlib import Path
from synth import assets, bell, impact, tick, whoosh

def score(m):
    assets(m, Path(__file__).parent, music=0.18, duck=0.50, voice=0.96)
    m.put(tick(m, 2400), 1.6, 0.09)
    m.put(impact(m), 5.1, 0.22)
    m.put(whoosh(m, 0.4, 300, 1700), 5.2, 0.14)
    m.put(bell(880, 0.7), 11.4, 0.11)
