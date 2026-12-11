"""T-040 长访谈多主题切片短视频：精确裁出 54s 访谈中的三段原声 1:1 对应画面切片 + 极轻空间底乐 + 切条提示音"""
from pathlib import Path
from synth import assets, fade, load, tick

def score(m):
    here = Path(__file__).parent
    assets(m, here, music=0.14, duck=0.45, voice=1.0)
    talk = here / "assets/talk.mp3"
    # 与 clips.json 中 3 段切片起止点 1:1 严格对齐
    segs = [(0.0, 4.85, 0.0), (5.0, 5.35, 4.85), (45.2, 4.8, 10.2)]
    for ss, dur, at in segs:
        m.put(fade(load(talk, ss, dur), 0.04, 0.08), at, 1.0)
    m.put(tick(m, 2200), 4.82, 0.12)
    m.put(tick(m, 2400), 10.17, 0.12)
