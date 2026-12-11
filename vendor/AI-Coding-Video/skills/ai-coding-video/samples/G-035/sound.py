"""G-035 数字人口播与知识图解：两段无缝衔接音画同生口播原声（0s/8s）+ 轻柔底乐 + 分屏展开、权重锁定与总结提示音"""
from pathlib import Path
from synth import assets, bell, tick, whoosh


def score(m):
    # 直接使用两段数字人视频自带原声（assets.json 中 kind="原声"），压低底乐保证口播清晰
    assets(m, Path(__file__).parent, music=0.14, duck=0.55, voice=1.0)
    m.put(whoosh(m, 0.4, 260, 1500), 2.35, 0.11)
    for k in range(3):
        m.put(tick(m, 2200), 3.6 + k * 0.45, 0.08)
    m.put(whoosh(m, 0.35, 420, 2100), 8.05, 0.10)
    m.put(bell(880.0, 0.7), 9.9, 0.10)
    m.put(bell(1046.5, 0.8), 12.15, 0.11)
