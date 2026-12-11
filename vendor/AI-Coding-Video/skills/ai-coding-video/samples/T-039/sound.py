"""T-039 企业岗位 SOP 操作与纠错培训：职场男声旁白 + CC0 底乐 + 步骤勾选与错误告警提示音"""
from pathlib import Path
from synth import assets, bell, impact, tick

def score(m):
    assets(m, Path(__file__).parent, music=0.18, duck=0.48, voice=0.96)
    for k in range(4):
        m.put(tick(m, 2300), 1.8 + k * 1.5, 0.10)
    m.put(impact(m), 8.2, 0.20)
    m.put(bell(987.77, 0.7), 11.8, 0.12)
