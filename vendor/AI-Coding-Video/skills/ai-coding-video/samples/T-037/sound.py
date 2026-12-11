"""T-037 研究报告与制度文档转视频：沉稳男声旁白 + CC0 底乐 + 翻页呼啸与修订同步提示音"""
from pathlib import Path
from synth import assets, bell, tick, whoosh

def score(m):
    assets(m, Path(__file__).parent, music=0.18, duck=0.48, voice=0.96)
    m.put(tick(m, 2000), 2.1, 0.10)
    m.put(whoosh(m, 0.45, 240, 1400), 5.3, 0.15)
    m.put(bell(880, 0.7), 9.2, 0.12)
    m.put(bell(1046.5, 0.8), 12.6, 0.10)
