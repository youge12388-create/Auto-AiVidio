"""T-031 软件功能发布录屏：青水自信科技女声旁白 + CC0 现代配乐 + 3D 飞入扫频、真实点击按键音与收尾钟声"""
from pathlib import Path
from synth import assets, bell, impact, tick, whoosh


def score(m):
    a = assets(m, Path(__file__).parent, music=0.20, duck=0.42, voice=0.95)
    m.put(impact(m), 0.1, 0.22)
    m.put(whoosh(m, 0.45, 260, 2200), 1.7, 0.16)
    rec = next(i for i in a["items"] if i["kind"] == "录屏")
    for p in rec.get("cursor", []):
        if p[3]:
            m.put(tick(m, 3300), 1.85 + p[0], 0.16)
    m.put(whoosh(m, 0.45, 320, 1800), 11.9, 0.15)
    m.put(bell(988, 0.8), 12.4, 0.14)
