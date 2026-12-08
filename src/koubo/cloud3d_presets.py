"""云端 Blender 4.2 Cycles 光追 3D 预设场景库（支持中文字体思源黑体、16:9/9:16、动态运镜与透明底 Alpha）。

设计原则：
- 本模块生成两个互相配合的纯 Python 脚本在云端执行：
  1) `hud_builder.py`（在云端系统 Python 运行，使用 Pillow + 思源黑体 Noto Sans CJK 渲染 2K 超清透明文字/图表贴图）；
  2) `scene_render.py`（在云端无头 Blender 4.2 LTS 内置 Python 运行，无第三方依赖，强制启用 Cycles GPU OptiX/CUDA + OpenImageDenoise + AgX 电影级色彩空间）。
- 所有预设支持：
  * `preview` 模式（仅渲染少量关键帧，如 [0, mid, end]，极低成本快速审片）；
  * `render` 模式（按指定 fps 与 duration 渲染全序列帧，并支持 `transparent=True` 导出带 Alpha 通道的 PNG 序列 / 透明视频）。
"""

from __future__ import annotations

from typing import Any

CLOUD3D_PRESETS: dict[str, dict[str, Any]] = {
    "obsidian_crystal_hud": {
        "id": "obsidian_crystal_hud",
        "label": "暗金黑曜石 · 光学水晶核心与烟熏磨砂数据屏",
        "best_for": "科技财经、AI 算力/芯片分析、商业战略与重磅数据趋势展示",
        "supports_transparent": True,
        "default_duration": 3.0,
        "default_spec": {
            "badge": "OPTIX PATH TRACING",
            "top_right": "CYCLES 4.2 · GPU",
            "kicker": "核心趋势",
            "metric": "99.4",
            "unit": "%",
            "title": "云端物理光追质感引擎",
            "specs": [
                ["色彩管理", "AgX 电影影调"],
                ["光影引擎", "物理全局光照"],
                ["材质精度", "微倒角拉丝 PBR"],
            ],
            "series": [18, 24, 21, 35, 42, 38, 56, 68, 63, 82, 91, 99],
            "footer": "GLOBAL ILLUMINATION · REAL REFRACTION · MICRO-BEVEL PBR",
            "sub_kicker": "光学景深",
            "sub_metric": "F / 2.8",
            "sub_bars": [0.45, 0.72, 0.58, 0.91, 0.84, 0.66, 0.95, 0.78],
            "accent_gold": [0.86, 0.68, 0.38],
            "accent_cyan": [0.30, 0.82, 1.0],
        },
    },
    "minimal_studio_monolith": {
        "id": "minimal_studio_monolith",
        "label": "极简苹果棚拍 · 亮银金属方碑与冰透水晶展台",
        "best_for": "数码评测、产品发布会、极简高级知识科普、亮场口播开篇",
        "supports_transparent": True,
        "default_duration": 3.0,
        "default_spec": {
            "badge": "STUDIO KEYNOTE",
            "top_right": "3D PATH TRACED",
            "kicker": "设计革新",
            "metric": "3.2",
            "unit": "×",
            "title": "新一代高定视觉架构",
            "specs": [
                ["镜头语言", "56mm 电影景深"],
                ["材质表现", "阳极氧化亮银"],
                ["光照模型", "柔和棚拍天光"],
            ],
            "series": [22, 28, 34, 41, 49, 55, 63, 71, 79, 86, 93, 98],
            "footer": "PRECISION ANODIZED ALUMINUM · PHYSICAL REFRACTION",
            "sub_kicker": "帧率标准",
            "sub_metric": "60 FPS",
            "sub_bars": [0.42, 0.55, 0.68, 0.76, 0.82, 0.88, 0.94, 0.98],
            "accent_gold": [0.22, 0.46, 0.95],
            "accent_cyan": [0.14, 0.68, 0.88],
        },
    },
    "kinetic_title_glass": {
        "id": "kinetic_title_glass",
        "label": "悬浮磨砂玻璃立体大标题卡（原生适配透明底叠加口播）",
        "best_for": "口播前 3 秒高燃开场钩子、章节大标题、重磅金句透明叠层",
        "supports_transparent": True,
        "default_duration": 2.5,
        "default_spec": {
            "badge": "CHAPTER 01",
            "top_right": "HIGHLIGHT",
            "kicker": "核心观点",
            "metric": "",
            "unit": "",
            "title": "算力通胀时代：1度电决定AI天花板",
            "subtitle": "从芯片竞赛到能源底座的底层逻辑重构",
            "specs": [
                ["关键信号", "数据中心能耗飙升"],
                ["核心瓶颈", "电力与散热极限"],
                ["投资主线", "高效能基础设施"],
            ],
            "footer": "PHYSICAL FROSTED GLASS · ALPHA READY",
            "accent_gold": [0.92, 0.72, 0.36],
            "accent_cyan": [0.35, 0.84, 1.0],
        },
    },
}


def list_cloud3d_presets() -> list[dict[str, Any]]:
    return [
        {
            "id": p["id"],
            "label": p["label"],
            "best_for": p["best_for"],
            "supports_transparent": p["supports_transparent"],
            "default_duration": p["default_duration"],
        }
        for p in CLOUD3D_PRESETS.values()
    ]


def merge_preset_spec(preset_id: str, user_spec: dict[str, Any] | None = None) -> dict[str, Any]:
    if preset_id not in CLOUD3D_PRESETS:
        raise ValueError(f"未知的 3D 预设 '{preset_id}'，可选: {', '.join(CLOUD3D_PRESETS)}")
    merged = dict(CLOUD3D_PRESETS[preset_id]["default_spec"])
    if user_spec:
        for k, v in user_spec.items():
            if v is not None:
                merged[k] = v
    merged["preset_id"] = preset_id
    return merged


def build_remote_hud_builder_script() -> str:
    """生成在云端系统 Python 中执行的 2K 超清 HUD/标题贴图生成脚本（原生支持思源黑体中文）。"""
    return r'''import json
import math
import os
import sys
from PIL import Image, ImageDraw, ImageFont


def find_fonts():
    bold_candidates = [
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/noto-cjk/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansSC-Bold.otf",
        "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ]
    reg_candidates = [
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
        "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.otf",
        "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ]
    bold = next((p for p in bold_candidates if os.path.exists(p)), None)
    reg = next((p for p in reg_candidates if os.path.exists(p)), bold)
    return bold, reg


def load_font(path, size):
    if path:
        try:
            # For TTC fonts (like NotoSansCJK), index=2 is usually Simplified Chinese (SC)
            if path.lower().endswith(".ttc") and "noto" in path.lower():
                for idx in (2, 0):
                    try:
                        return ImageFont.truetype(path, size, index=idx)
                    except Exception:
                        continue
            return ImageFont.truetype(path, size)
        except Exception:
            pass
    return ImageFont.load_default()


def wrap_text(draw, text, font, max_w):
    if not text:
        return []
    lines = []
    cur = ""
    for ch in str(text):
        if ch == "\n":
            lines.append(cur)
            cur = ""
            continue
        test = cur + ch
        bbox = draw.textbbox((0, 0), test, font=font)
        if bbox[2] - bbox[0] <= max_w or not cur:
            cur = test
        else:
            lines.append(cur)
            cur = ch
    if cur:
        lines.append(cur)
    return lines


def draw_main_hud(spec, out_path, light_mode=False):
    W, H = 2048, 1250
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    f_bold, f_reg = find_fonts()

    if light_mode:
        border = (42, 66, 118, 125)
        accent = (34, 96, 232, 248)
        accent2 = (14, 148, 198, 240)
        ink = (16, 24, 42, 250)
        muted = (72, 88, 118, 210)
        pill_bg = (34, 96, 232, 34)
        grid_col = (28, 46, 86, 46)
        bar_col = (34, 118, 238, 92)
    else:
        border = (235, 212, 168, 125)
        accent = (255, 206, 124, 245)
        accent2 = (135, 224, 255, 242)
        ink = (248, 250, 255, 252)
        muted = (192, 206, 228, 198)
        pill_bg = (255, 195, 110, 44)
        grid_col = (205, 222, 255, 42)
        bar_col = (128, 212, 255, 86)
    if spec.get("hud_accent"):
        ha = tuple(int(c) for c in spec["hud_accent"][:3])
        accent = (*ha, 248)
        border = (*ha, 128)
        pill_bg = (*ha, 38 if light_mode else 46)
    if spec.get("hud_accent2"):
        ha2 = tuple(int(c) for c in spec["hud_accent2"][:3])
        accent2 = (*ha2, 242)
        bar_col = (*ha2, 92 if light_mode else 88)

    pad = 64
    draw.rounded_rectangle([pad, pad, W - pad, H - pad], radius=44, outline=border, width=4)
    c_len = 56
    for (x0, y0, dx, dy) in [
        (pad, pad, 1, 1),
        (W - pad, pad, -1, 1),
        (pad, H - pad, 1, -1),
        (W - pad, H - pad, -1, -1),
    ]:
        draw.line([(x0, y0), (x0 + dx * c_len, y0)], fill=accent, width=7)
        draw.line([(x0, y0), (x0, y0 + dy * c_len)], fill=accent, width=7)

    badge = str(spec.get("badge", "OPTIX PATH TRACING"))
    top_right = str(spec.get("top_right", "CYCLES 4.2"))
    f_badge = load_font(f_bold, 34)
    b_box = draw.textbbox((0, 0), badge, font=f_badge)
    bw = max(360, (b_box[2] - b_box[0]) + 110)
    draw.rounded_rectangle([120, 114, 120 + bw, 186], radius=36, fill=pill_bg, outline=accent, width=3)
    draw.ellipse([152, 138, 176, 162], fill=accent)
    draw.text((196, 127), badge, font=f_badge, fill=accent)

    f_tr = load_font(f_reg, 34)
    tr_box = draw.textbbox((0, 0), top_right, font=f_tr)
    draw.text((W - 120 - (tr_box[2] - tr_box[0]), 128), top_right, font=f_tr, fill=accent2)

    title = str(spec.get("title", ""))
    kicker = str(spec.get("kicker", ""))
    metric = str(spec.get("metric", ""))
    unit = str(spec.get("unit", ""))

    if title:
        f_title = load_font(f_bold, 62)
        t_lines = wrap_text(draw, title, f_title, 1100)[:2]
        ty = 224
        for ln in t_lines:
            draw.text((120, ty), ln, font=f_title, fill=ink)
            ty += 78
    else:
        ty = 236

    if kicker:
        draw.text((120, ty + 6), kicker, font=load_font(f_reg, 36), fill=muted)
        ty += 56

    if metric:
        f_metric = load_font(f_bold, 186)
        m_box = draw.textbbox((0, 0), metric, font=f_metric)
        draw.text((120, ty - 6), metric, font=f_metric, fill=ink)
        if unit:
            draw.text((140 + (m_box[2] - m_box[0]), ty + 64), unit, font=load_font(f_bold, 88), fill=accent)

    specs = spec.get("specs") or []
    sy = 248
    for item in specs[:3]:
        k, v = (str(item[0]), str(item[1])) if isinstance(item, (list, tuple)) and len(item) >= 2 else ("", str(item))
        draw.text((1290, sy), k, font=load_font(f_reg, 30), fill=muted)
        draw.text((1290, sy + 38), v, font=load_font(f_bold, 44), fill=ink)
        draw.line([(1290, sy + 104), (1900, sy + 104)], fill=grid_col, width=2)
        sy += 126

    # Smooth telemetry chart
    gx0, gy0, gx1, gy1 = 120, 710, 1920, 1082
    for i in range(5):
        yy = gy0 + int((gy1 - gy0) * i / 4)
        draw.line([(gx0, yy), (gx1, yy)], fill=grid_col, width=2)

    raw_series = spec.get("series") or [18, 25, 29, 40, 48, 52, 65, 74, 80, 92, 99]
    vals = [float(v) for v in raw_series]
    v_min = min(vals)
    v_max = max(vals) if max(vals) > v_min else v_min + 1.0

    # Interpolate smoothly to 44 points
    pts = []
    n_out = 44
    for i in range(n_out):
        u = i / (n_out - 1)
        pos = u * (len(vals) - 1)
        idx0 = int(math.floor(pos))
        idx1 = min(len(vals) - 1, idx0 + 1)
        frac = pos - idx0
        s = frac * frac * (3 - 2 * frac)
        v = vals[idx0] * (1 - s) + vals[idx1] * s
        y_norm = 0.12 + 0.80 * ((v - v_min) / (v_max - v_min))
        x = gx0 + u * (gx1 - gx0)
        y = gy1 - y_norm * (gy1 - gy0)
        pts.append((x, y))

    for i in range(0, n_out, 2):
        x, y = pts[i]
        draw.line([(x, gy1), (x, y + 18)], fill=bar_col, width=15)

    glow_col = (*accent[:3], 110)
    draw.line(pts, fill=glow_col, width=22)
    draw.line(pts, fill=accent, width=9)
    lx, ly = pts[-1]
    draw.ellipse([lx - 26, ly - 26, lx + 26, ly + 26], fill=(*accent[:3], 95))
    draw.ellipse([lx - 13, ly - 13, lx + 13, ly + 13], fill=(255, 252, 245, 255))

    footer = str(spec.get("footer", ""))
    if footer:
        draw.text((120, 1118), footer, font=load_font(f_reg, 28), fill=muted)

    img.save(out_path)


def draw_sub_hud(spec, out_path, light_mode=False):
    W, H = 1600, 1000
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    f_bold, f_reg = find_fonts()

    accent = (34, 96, 232, 235) if light_mode else (255, 206, 124, 235)
    accent2 = (14, 148, 198, 235) if light_mode else (135, 224, 255, 235)
    if spec.get("hud_accent"):
        accent = (*tuple(int(c) for c in spec["hud_accent"][:3]), 240)
    if spec.get("hud_accent2"):
        accent2 = (*tuple(int(c) for c in spec["hud_accent2"][:3]), 240)
    ink = (18, 26, 44, 245) if light_mode else (248, 250, 255, 245)

    draw.rounded_rectangle([48, 48, W - 48, H - 48], radius=36, outline=(*accent[:3], 115), width=4)
    draw.text((100, 105), str(spec.get("sub_kicker", "光学景深")), font=load_font(f_bold, 46), fill=accent2)
    draw.text((100, 188), str(spec.get("sub_metric", "F / 2.8")), font=load_font(f_bold, 150), fill=ink)

    bars = spec.get("sub_bars") or [0.45, 0.72, 0.58, 0.91, 0.84, 0.66, 0.95, 0.78]
    for idx, val in enumerate(bars[:8]):
        bx = 110 + idx * 172
        bh = int(max(0.15, min(1.0, float(val))) * 390)
        col = (*accent2[:3], 150) if idx % 2 == 0 else (*accent[:3], 190)
        draw.rounded_rectangle([bx, 880 - bh, bx + 98, 880], radius=18, fill=col)

    img.save(out_path)


def draw_title_card_hud(spec, out_path):
    W, H = 2048, 1152
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    f_bold, f_reg = find_fonts()

    accent = (255, 206, 124, 250)
    cyan = (135, 224, 255, 242)
    ink = (250, 252, 255, 255)
    muted = (200, 214, 234, 220)

    pad = 72
    draw.rounded_rectangle([pad, pad, W - pad, H - pad], radius=48, outline=(245, 215, 165, 135), width=4)
    c_len = 64
    for (x0, y0, dx, dy) in [
        (pad, pad, 1, 1),
        (W - pad, pad, -1, 1),
        (pad, H - pad, 1, -1),
        (W - pad, H - pad, -1, -1),
    ]:
        draw.line([(x0, y0), (x0 + dx * c_len, y0)], fill=accent, width=8)
        draw.line([(x0, y0), (x0, y0 + dy * c_len)], fill=accent, width=8)

    badge = str(spec.get("badge", "CHAPTER 01"))
    f_badge = load_font(f_bold, 38)
    bb = draw.textbbox((0, 0), badge, font=f_badge)
    bw = max(320, (bb[2] - bb[0]) + 110)
    draw.rounded_rectangle([140, 138, 140 + bw, 216], radius=39, fill=(255, 198, 110, 48), outline=accent, width=3)
    draw.ellipse([174, 164, 200, 190], fill=accent)
    draw.text((222, 152), badge, font=f_badge, fill=accent)

    tr = str(spec.get("top_right", ""))
    if tr:
        f_tr = load_font(f_reg, 36)
        tb = draw.textbbox((0, 0), tr, font=f_tr)
        draw.text((W - 140 - (tb[2] - tb[0]), 154), tr, font=f_tr, fill=cyan)

    title = str(spec.get("title", "高定 3D 透明标题卡"))
    f_title = load_font(f_bold, 112)
    lines = wrap_text(draw, title, f_title, W - 280)[:2]
    ty = 310
    for ln in lines:
        draw.text((140, ty), ln, font=f_title, fill=ink)
        ty += 140

    subtitle = str(spec.get("subtitle", ""))
    if subtitle:
        draw.text((140, ty + 16), subtitle, font=load_font(f_reg, 52), fill=muted)
        ty += 92

    # Bottom 3 glass pill specs
    specs = spec.get("specs") or []
    if specs:
        y_box = 810
        col_w = (W - 280 - 48) // 3
        for idx, item in enumerate(specs[:3]):
            k, v = (str(item[0]), str(item[1])) if isinstance(item, (list, tuple)) and len(item) >= 2 else ("", str(item))
            x0 = 140 + idx * (col_w + 24)
            draw.rounded_rectangle([x0, y_box, x0 + col_w, y_box + 178], radius=28, fill=(255, 255, 255, 22), outline=(255, 225, 180, 90), width=2)
            draw.text((x0 + 36, y_box + 30), k, font=load_font(f_reg, 32), fill=accent)
            draw.text((x0 + 36, y_box + 82), v, font=load_font(f_bold, 44), fill=ink)

    img.save(out_path)


if __name__ == "__main__":
    spec_path = sys.argv[1]
    with open(spec_path, "r", encoding="utf-8") as f:
        spec = json.load(f)
    preset = spec.get("preset_id", "obsidian_crystal_hud")
    if preset == "kinetic_title_glass":
        draw_title_card_hud(spec, "/content/hud_main.png")
    elif preset == "minimal_studio_monolith":
        draw_main_hud(spec, "/content/hud_main.png", light_mode=True)
        draw_sub_hud(spec, "/content/hud_sub.png", light_mode=True)
    else:
        draw_main_hud(spec, "/content/hud_main.png", light_mode=False)
        draw_sub_hud(spec, "/content/hud_sub.png", light_mode=False)
    print("[HUD_OK]", preset, flush=True)
'''


def build_remote_blender_scene_script() -> str:
    """生成在云端 Blender 4.2 中执行的参数化 3D 光追场景与关键帧动画渲染脚本。"""
    return r'''import json
import math
import os
import random
import sys
import bpy
from mathutils import Vector


def parse_args():
    argv = sys.argv
    if "--" in argv:
        args = argv[argv.index("--") + 1:]
    else:
        args = []
    return args[0] if args else "/content/job_spec.json"


def set_inp(node, name, value):
    if name in node.inputs:
        node.inputs[name].default_value = value


def smooth_obj(obj):
    if obj.type == "MESH" and obj.data:
        for p in obj.data.polygons:
            p.use_smooth = True


def add_bevel(obj, width=0.012, segments=4):
    mod = obj.modifiers.new(name="Bevel", type="BEVEL")
    mod.width = width
    mod.segments = segments
    mod.limit_method = "ANGLE"
    mod.angle_limit = math.radians(30)
    return mod


def enable_cycles_gpu(scene):
    scene.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    chosen = None
    for dev_type in ("OPTIX", "CUDA"):
        try:
            prefs.compute_device_type = dev_type
            prefs.get_devices()
            gpu_devs = [d for d in prefs.devices if d.type == dev_type]
            if gpu_devs:
                for d in prefs.devices:
                    d.use = (d.type == dev_type)
                chosen = (dev_type, [d.name for d in gpu_devs])
                break
        except Exception:
            continue
    if chosen:
        scene.cycles.device = "GPU"
        print(f"[CYCLES] GPU enabled ({chosen[0]}): {chosen[1]}", flush=True)
    else:
        scene.cycles.device = "CPU"
        print("[CYCLES] Fallback to CPU", flush=True)


def make_floor_mat(light_mode=False):
    mat = bpy.data.materials.new("StudioFloorMat")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (4.5, 4.5, 4.5)

    n1 = nt.nodes.new("ShaderNodeTexNoise")
    n1.inputs["Scale"].default_value = 3.2
    n1.inputs["Detail"].default_value = 8.0
    n1.inputs["Roughness"].default_value = 0.62

    n2 = nt.nodes.new("ShaderNodeTexNoise")
    n2.inputs["Scale"].default_value = 26.0
    n2.inputs["Detail"].default_value = 5.0

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.25
    ramp.color_ramp.elements[1].position = 0.80
    if light_mode:
        ramp.color_ramp.elements[0].color = (0.16, 0.16, 0.16, 1.0)
        ramp.color_ramp.elements[1].color = (0.38, 0.38, 0.38, 1.0)
        set_inp(bsdf, "Base Color", (0.78, 0.80, 0.84, 1.0))
        set_inp(bsdf, "Metallic", 0.04)
    else:
        ramp.color_ramp.elements[0].color = (0.10, 0.10, 0.10, 1.0)
        ramp.color_ramp.elements[1].color = (0.30, 0.30, 0.30, 1.0)
        set_inp(bsdf, "Base Color", (0.018, 0.021, 0.028, 1.0))
        set_inp(bsdf, "Metallic", 0.18)

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.03
    bump.inputs["Distance"].default_value = 0.008

    set_inp(bsdf, "Specular IOR Level", 0.65)
    set_inp(bsdf, "Coat Weight", 0.35)
    set_inp(bsdf, "Coat Roughness", 0.08)

    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], n1.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], n2.inputs["Vector"])
    nt.links.new(n1.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Roughness"])
    nt.links.new(n2.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def make_metal_mat(name, color, roughness=0.19, bump_strength=0.022, aniso=0.65):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    tc = nt.nodes.new("ShaderNodeTexCoord")
    mp = nt.nodes.new("ShaderNodeMapping")
    mp.inputs["Scale"].default_value = (24.0, 2.5, 24.0)

    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 12.0
    noise.inputs["Detail"].default_value = 6.0
    noise.inputs["Roughness"].default_value = 0.6

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    r_lo = max(0.05, roughness - 0.05)
    r_hi = min(0.65, roughness + 0.09)
    ramp.color_ramp.elements[0].position = 0.2
    ramp.color_ramp.elements[0].color = (r_lo, r_lo, r_lo, 1.0)
    ramp.color_ramp.elements[1].position = 0.8
    ramp.color_ramp.elements[1].color = (r_hi, r_hi, r_hi, 1.0)

    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = bump_strength
    bump.inputs["Distance"].default_value = 0.004

    set_inp(bsdf, "Base Color", (*color, 1.0))
    set_inp(bsdf, "Metallic", 1.0)
    set_inp(bsdf, "Anisotropic", aniso)
    set_inp(bsdf, "Coat Weight", 0.22)
    set_inp(bsdf, "Coat Roughness", 0.06)

    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    nt.links.new(mp.outputs["Vector"], noise.inputs["Vector"])
    nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Roughness"])
    nt.links.new(noise.outputs["Fac"], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def make_crystal_mat(name="Crystal", tint=(0.94, 0.98, 1.0), roughness=0.014, ior=1.55):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    set_inp(bsdf, "Base Color", (*tint, 1.0))
    set_inp(bsdf, "Metallic", 0.0)
    set_inp(bsdf, "Roughness", roughness)
    set_inp(bsdf, "IOR", ior)
    set_inp(bsdf, "Transmission Weight", 1.0)
    set_inp(bsdf, "Coat Weight", 1.0)
    set_inp(bsdf, "Coat Roughness", 0.01)
    set_inp(bsdf, "Specular IOR Level", 0.8)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def make_frosted_glass_mat(name="FrostedGlass", tint=(0.11, 0.14, 0.20), roughness=0.095, transmission=0.80):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    tc = nt.nodes.new("ShaderNodeTexCoord")

    noise = nt.nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 95.0
    noise.inputs["Detail"].default_value = 4.0

    ramp = nt.nodes.new("ShaderNodeValToRGB")
    r_lo = max(0.03, roughness - 0.03)
    r_hi = roughness + 0.04
    ramp.color_ramp.elements[0].position = 0.2
    ramp.color_ramp.elements[0].color = (r_lo, r_lo, r_lo, 1.0)
    ramp.color_ramp.elements[1].position = 0.85
    ramp.color_ramp.elements[1].color = (r_hi, r_hi, r_hi, 1.0)

    set_inp(bsdf, "Base Color", (*tint, 1.0))
    set_inp(bsdf, "Metallic", 0.04)
    set_inp(bsdf, "IOR", 1.50)
    set_inp(bsdf, "Transmission Weight", transmission)
    set_inp(bsdf, "Coat Weight", 1.0)
    set_inp(bsdf, "Coat Roughness", 0.018)
    set_inp(bsdf, "Specular IOR Level", 0.78)

    nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])
    nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Roughness"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def make_emit_mat(name, color, strength=12.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (*color, 1.0)
    em.inputs["Strength"].default_value = strength
    nt.links.new(em.outputs["Emission"], out.inputs["Surface"])
    return mat


def make_hud_overlay_mat(name, img_path, emit_strength=2.8, light_mode=False):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    mix = nt.nodes.new("ShaderNodeMixShader")
    transp = nt.nodes.new("ShaderNodeBsdfTransparent")
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = bpy.data.images.load(img_path)

    if light_mode:
        bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
        set_inp(bsdf, "Roughness", 0.85)
        set_inp(bsdf, "Specular IOR Level", 0.02)
        set_inp(bsdf, "Emission Strength", 0.0)
        nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
        nt.links.new(bsdf.outputs["BSDF"], mix.inputs[2])
    else:
        em = nt.nodes.new("ShaderNodeEmission")
        em.inputs["Strength"].default_value = emit_strength
        nt.links.new(tex.outputs["Color"], em.inputs["Color"])
        nt.links.new(em.outputs["Emission"], mix.inputs[2])

    nt.links.new(tex.outputs["Alpha"], mix.inputs["Fac"])
    nt.links.new(transp.outputs["BSDF"], mix.inputs[1])
    nt.links.new(mix.outputs["Shader"], out.inputs["Surface"])
    return mat


def create_precision_ring(name, r_outer, r_inner, depth, loc, rot_deg, mat):
    bpy.ops.mesh.primitive_cylinder_add(vertices=96, radius=r_outer, depth=depth, location=(0, 0, 0))
    outer = bpy.context.active_object
    outer.name = name

    bpy.ops.mesh.primitive_cylinder_add(vertices=96, radius=r_inner, depth=depth + 0.1, location=(0, 0, 0))
    cutter = bpy.context.active_object

    bool_mod = outer.modifiers.new(name="Cut", type="BOOLEAN")
    bool_mod.operation = "DIFFERENCE"
    bool_mod.object = cutter
    bpy.context.view_layer.objects.active = outer
    bpy.ops.object.modifier_apply(modifier="Cut")
    bpy.data.objects.remove(cutter, do_unlink=True)

    add_bevel(outer, width=min(0.012, (r_outer - r_inner) * 0.22), segments=4)
    smooth_obj(outer)
    outer.location = loc
    outer.rotation_euler = tuple(math.radians(a) for a in rot_deg)
    outer.data.materials.append(mat)
    return outer


def create_glass_card(name, w, h, thickness, loc, rot_deg, glass_mat, frame_mat, hud_img_path, emit_strength=2.8, light_mode=False):
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, 0))
    slab = bpy.context.active_object
    slab.name = name
    slab.scale = (w, thickness, h)
    bpy.ops.object.transform_apply(scale=True)
    add_bevel(slab, width=0.014, segments=4)
    smooth_obj(slab)
    slab.data.materials.append(glass_mat)

    for sign in (-1, 1):
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0, 0, sign * (h / 2.0 + 0.004)))
        bar = bpy.context.active_object
        bar.scale = (w * 0.96, thickness + 0.008, 0.010)
        bpy.ops.object.transform_apply(scale=True)
        add_bevel(bar, width=0.003, segments=3)
        smooth_obj(bar)
        bar.data.materials.append(frame_mat)
        bar.parent = slab

    bpy.ops.mesh.primitive_plane_add(size=1.0, location=(0, -(thickness / 2.0 + 0.002), 0))
    hud = bpy.context.active_object
    hud.name = f"{name}_HUD"
    hud.rotation_euler = (math.radians(90), 0, 0)
    hud.scale = (w * 0.94, h * 0.94, 1.0)
    hud.data.materials.append(make_hud_overlay_mat(f"{name}_HUDMat", hud_img_path, emit_strength=emit_strength, light_mode=light_mode))
    hud.parent = slab

    slab.location = loc
    slab.rotation_euler = tuple(math.radians(a) for a in rot_deg)
    return slab


def add_area_light(name, loc, target, energy, color, size_x, size_y, spread_deg=70):
    ldata = bpy.data.lights.new(name=name, type="AREA")
    ldata.energy = energy
    ldata.color = color
    ldata.shape = "RECTANGLE"
    ldata.size = size_x
    ldata.size_y = size_y
    if hasattr(ldata, "spread"):
        ldata.spread = math.radians(spread_deg)
    lobj = bpy.data.objects.new(name=name, object_data=ldata)
    bpy.context.collection.objects.link(lobj)
    lobj.location = loc
    lobj.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    return lobj


def animate_camera_arc(cam_obj, cam_data, total_frames, focus_pt, start_loc, end_loc, fstop=2.8):
    focus_empty = bpy.data.objects.new("CameraTarget", None)
    bpy.context.collection.objects.link(focus_empty)
    focus_empty.location = focus_pt

    track = cam_obj.constraints.new(type="TRACK_TO")
    track.target = focus_empty
    track.track_axis = "TRACK_NEGATIVE_Z"
    track.up_axis = "UP_Y"

    cam_data.dof.use_dof = True
    cam_data.dof.focus_object = focus_empty
    cam_data.dof.aperture_fstop = fstop
    cam_data.dof.aperture_blades = 7

    for f_idx in range(1, total_frames + 1):
        u = (f_idx - 1) / max(1, total_frames - 1)
        # Smooth filmic ease-in-out cubic
        s = u * u * (3.0 - 2.0 * u)
        loc = Vector(start_loc).lerp(Vector(end_loc), s)
        # Subtle organic arc sway
        loc.z += 0.04 * math.sin(u * math.pi)
        cam_obj.location = loc
        cam_obj.keyframe_insert(data_path="location", frame=f_idx)


def build_obsidian_or_minimal(spec, total_frames, is_portrait, transparent, light_mode=False):
    scene = bpy.context.scene
    gold_rgb = tuple(spec.get("accent_gold", [0.86, 0.68, 0.38]))
    cyan_rgb = tuple(spec.get("accent_cyan", [0.30, 0.82, 1.0]))

    mat_floor = make_floor_mat(light_mode=light_mode)
    mat_primary_metal = (
        make_metal_mat("AnodizedSilver", (0.86, 0.88, 0.92), roughness=0.16, bump_strength=0.015, aniso=0.65)
        if light_mode
        else make_metal_mat("DarkTitanium", (0.045, 0.050, 0.062), roughness=0.21, bump_strength=0.028, aniso=0.65)
    )
    mat_accent_metal = make_metal_mat("AccentMetal", gold_rgb, roughness=0.16, bump_strength=0.018, aniso=0.72)
    mat_platinum = make_metal_mat("Platinum", (0.84, 0.82, 0.82), roughness=0.12, bump_strength=0.012, aniso=0.55)
    mat_crystal = make_crystal_mat("CrystalCore", tint=(0.94, 0.98, 1.0), roughness=0.012, ior=1.55)
    mat_frosted = (
        make_frosted_glass_mat("FrostedLight", tint=(0.92, 0.95, 0.99), roughness=0.13, transmission=0.72)
        if light_mode
        else make_frosted_glass_mat("FrostedDark", tint=(0.11, 0.14, 0.20), roughness=0.095, transmission=0.80)
    )
    mat_emit_gold = make_emit_mat("AccentGlow", gold_rgb, strength=12.0 if light_mode else 18.0)
    mat_emit_cyan = make_emit_mat("CyanGlow", cyan_rgb, strength=10.0 if light_mode else 14.0)
    mat_emit_core = make_emit_mat("CoreHeart", (1.0, 0.56, 0.16) if not light_mode else (0.28, 0.58, 1.0), strength=22.0)

    if not transparent:
        bpy.ops.mesh.primitive_plane_add(size=26.0, location=(0, 2.0, 0.0))
        floor = bpy.context.active_object
        floor.data.materials.append(mat_floor)

        bpy.ops.mesh.primitive_cylinder_add(vertices=64, radius=10.5, depth=12.0, location=(0, 3.0, 6.0))
        bg_cyl = bpy.context.active_object
        smooth_obj(bg_cyl)
        mat_bg = bpy.data.materials.new("Backdrop")
        mat_bg.use_nodes = True
        bsdf_bg = mat_bg.node_tree.nodes.get("Principled BSDF")
        set_inp(bsdf_bg, "Base Color", (0.86, 0.88, 0.92, 1.0) if light_mode else (0.010, 0.014, 0.022, 1.0))
        set_inp(bsdf_bg, "Roughness", 0.78)
        bg_cyl.data.materials.append(mat_bg)

    # Layout shifts gracefully between 16:9 horizontal and 9:16 vertical framing
    if is_portrait:
        hx, hy, cz = 0.0, 0.05, 1.48
        card_loc = (0.0, -0.25, 0.58)
        card_rot = (4.0, 0.0, 0.0)
        card_w, card_h = 1.24, 0.76
        cam_start = Vector((-0.26, -5.65, 1.22))
        cam_end = Vector((0.22, -5.15, 1.14))
        focus_pt = Vector((0.0, -0.05, 1.02))
        lens = 58.0
    else:
        hx, hy, cz = -0.68, 0.05, 1.04
        card_loc = (0.84, -0.08, 1.06)
        card_rot = (3.0, 0.0, -18.0)
        card_w, card_h = 1.32, 0.80
        cam_start = Vector((-0.22, -5.20, 1.38))
        cam_end = Vector((0.26, -4.72, 1.26))
        focus_pt = Vector((0.06, -0.02, 0.90))
        lens = 56.0

    # Hero stepped pedestal
    if not transparent:
        bpy.ops.mesh.primitive_cylinder_add(vertices=96, radius=1.04, depth=0.13, location=(hx, hy, 0.065))
        b1 = bpy.context.active_object
        add_bevel(b1, width=0.016, segments=4)
        smooth_obj(b1)
        b1.data.materials.append(mat_primary_metal)

        bpy.ops.mesh.primitive_torus_add(major_segments=96, minor_segments=24, major_radius=0.86, minor_radius=0.010, location=(hx, hy, 0.134))
        rg = bpy.context.active_object
        smooth_obj(rg)
        rg.data.materials.append(mat_emit_gold)

        bpy.ops.mesh.primitive_cylinder_add(vertices=96, radius=0.74, depth=0.08, location=(hx, hy, 0.17))
        b2 = bpy.context.active_object
        add_bevel(b2, width=0.014, segments=4)
        smooth_obj(b2)
        b2.data.materials.append(mat_primary_metal)

    # 3-Axis Animated Precision Gyro Rings + Optical Crystal Core
    r1 = create_precision_ring("GyroOuter", 0.67, 0.59, 0.072, (hx, hy, cz), (26, -18, 16), mat_accent_metal)
    r2 = create_precision_ring("GyroMid", 0.52, 0.45, 0.064, (hx, hy, cz), (-34, 42, 22), mat_primary_metal)
    r3 = create_precision_ring("GyroInner", 0.39, 0.34, 0.048, (hx, hy, cz), (58, 16, -28), mat_platinum)

    # Smooth continuous rotation keyframes across full shot duration
    for obj, delta_deg in [
        (r1, (22, 14, 48)),
        (r2, (-30, 26, -55)),
        (r3, (40, -32, 65)),
    ]:
        base_rot = tuple(obj.rotation_euler)
        obj.keyframe_insert(data_path="rotation_euler", frame=1)
        obj.rotation_euler = (
            base_rot[0] + math.radians(delta_deg[0]),
            base_rot[1] + math.radians(delta_deg[1]),
            base_rot[2] + math.radians(delta_deg[2]),
        )
        obj.keyframe_insert(data_path="rotation_euler", frame=total_frames)
        if obj.animation_data and obj.animation_data.action:
            for fc in obj.animation_data.action.fcurves:
                for kp in fc.keyframe_points:
                    kp.interpolation = "BEZIER"

    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=5, radius=0.25, location=(hx, hy, cz))
    crystal = bpy.context.active_object
    for v in crystal.data.vertices:
        p = v.co
        mod = 1.0 + 0.05 * math.sin(p.x * 13.0) * math.cos(p.y * 13.0) * math.sin(p.z * 13.0)
        v.co = p * mod
    smooth_obj(crystal)
    crystal.data.materials.append(mat_crystal)

    bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=32, radius=0.056, location=(hx, hy, cz))
    heart = bpy.context.active_object
    smooth_obj(heart)
    heart.data.materials.append(mat_emit_core)

    # Floating Main Frosted Glass HUD Card with subtle hover animation
    main_card = create_glass_card(
        "MainGlassHUD",
        w=card_w, h=card_h, thickness=0.026,
        loc=card_loc, rot_deg=card_rot,
        glass_mat=mat_frosted, frame_mat=mat_accent_metal,
        hud_img_path="/content/hud_main.png",
        emit_strength=3.0, light_mode=light_mode,
    )
    main_card.keyframe_insert(data_path="location", frame=1)
    main_card.location = (card_loc[0], card_loc[1], card_loc[2] + 0.055)
    main_card.keyframe_insert(data_path="location", frame=max(2, total_frames // 2))
    main_card.location = card_loc
    main_card.keyframe_insert(data_path="location", frame=total_frames)

    if not is_portrait and not transparent:
        create_glass_card(
            "SubGlassHUD",
            w=0.88, h=0.55, thickness=0.020,
            loc=(-1.85, 1.15, 1.48), rot_deg=(2.0, 0.0, 24.0),
            glass_mat=mat_frosted, frame_mat=mat_platinum,
            hud_img_path="/content/hud_sub.png",
            emit_strength=2.2, light_mode=light_mode,
        )

    # Architectural background monoliths + light slits (omitted in transparent mode)
    if not transparent:
        for i, px in enumerate([-2.6, -1.65, -0.7, 0.45, 1.55, 2.55]):
            bpy.ops.mesh.primitive_cube_add(size=1.0, location=(px, 3.25 + (i % 2) * 0.4, 2.1))
            pil = bpy.context.active_object
            pil.scale = (0.34, 0.34, 4.2)
            bpy.ops.object.transform_apply(scale=True)
            add_bevel(pil, width=0.015, segments=3)
            smooth_obj(pil)
            pil.data.materials.append(mat_primary_metal)

            bpy.ops.mesh.primitive_cube_add(size=1.0, location=(px + 0.19, 3.35 + (i % 2) * 0.4, 1.85))
            slit = bpy.context.active_object
            slit.scale = (0.022, 0.022, 2.7)
            slit.data.materials.append(mat_emit_gold if i % 2 == 0 else mat_emit_cyan)

    # Floating micro bokeh motes
    rng = random.Random(42)
    for mx, my, mz, mr, mmat in [
        (-1.12, -0.65, 0.62, 0.024, mat_accent_metal),
        (0.18, -0.88, 1.65, 0.020, mat_crystal),
        (1.52, -0.58, 0.58, 0.022, mat_accent_metal),
        (-0.98, 0.45, 1.68, 0.030, mat_crystal),
        (0.28, 0.52, 0.48, 0.024, mat_accent_metal),
        (1.62, 0.65, 1.66, 0.028, mat_crystal),
    ]:
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=mr, location=(mx, my, mz))
        mote = bpy.context.active_object
        mote.rotation_euler = (rng.uniform(0, 3), rng.uniform(0, 3), rng.uniform(0, 3))
        smooth_obj(mote)
        mote.data.materials.append(mmat)

    # World & 4-Point Commercial Studio Lights
    world = bpy.data.worlds.new("StudioWorld")
    scene.world = world
    world.use_nodes = True
    wnt = world.node_tree
    wnt.nodes.clear()
    w_out = wnt.nodes.new("ShaderNodeOutputWorld")
    bg = wnt.nodes.new("ShaderNodeBackground")
    if light_mode:
        bg.inputs["Color"].default_value = (0.86, 0.89, 0.95, 1.0)
        bg.inputs["Strength"].default_value = 0.85
    else:
        bg.inputs["Color"].default_value = (0.005, 0.008, 0.015, 1.0)
        bg.inputs["Strength"].default_value = 0.22
    wnt.links.new(bg.outputs["Background"], w_out.inputs["Surface"])

    add_area_light("OverheadStrip", (0.0, -0.3, 3.9), (0.0, 0.0, 0.9), 520 if not light_mode else 420, (0.95, 0.97, 1.0), 4.4, 0.35, 60)
    add_area_light("KeyCoolLeft", (-3.8, -2.4, 2.2), (-0.4, 0.0, 0.95), 360 if not light_mode else 460, (0.72, 0.88, 1.0), 1.8, 2.2, 65)
    add_area_light("RimWarmRight", (3.2, 2.4, 2.5), (-0.1, 0.0, 0.95), 820 if not light_mode else 520, (1.0, 0.74, 0.38) if not light_mode else (0.92, 0.96, 1.0), 1.6, 2.5, 55)
    if not light_mode:
        add_area_light("FloorSkim", (0.2, 2.8, 0.45), (-0.1, -0.2, 0.1), 160, (0.45, 0.72, 1.0), 3.5, 0.35, 50)

    cam_data = bpy.data.cameras.new("MainCamera")
    cam_data.lens = lens
    cam_data.sensor_width = 36.0
    cam_obj = bpy.data.objects.new("MainCamera", cam_data)
    bpy.context.collection.objects.link(cam_obj)
    scene.camera = cam_obj
    animate_camera_arc(cam_obj, cam_data, total_frames, focus_pt, cam_start, cam_end, fstop=2.8)


def build_kinetic_title_glass(spec, total_frames, is_portrait, transparent):
    scene = bpy.context.scene
    gold_rgb = tuple(spec.get("accent_gold", [0.92, 0.72, 0.36]))

    mat_gold = make_metal_mat("TitleGold", gold_rgb, roughness=0.14, bump_strength=0.015, aniso=0.7)
    mat_frosted = make_frosted_glass_mat("TitleGlass", tint=(0.08, 0.11, 0.17), roughness=0.085, transmission=0.76)

    if not transparent:
        bpy.ops.mesh.primitive_plane_add(size=24.0, location=(0, 1.5, 0.0))
        fl = bpy.context.active_object
        fl.data.materials.append(make_floor_mat(light_mode=False))

    w, h = (1.35, 0.76) if is_portrait else (1.92, 1.08)
    card = create_glass_card(
        "TitleGlassSlab",
        w=w, h=h, thickness=0.034,
        loc=(0.0, 0.0, 1.05),
        rot_deg=(2.0, 0.0, -5.0),
        glass_mat=mat_frosted, frame_mat=mat_gold,
        hud_img_path="/content/hud_main.png",
        emit_strength=3.2, light_mode=False,
    )

    # Smooth entrance pitch & yaw glide
    card.rotation_euler = (math.radians(8.0), 0.0, math.radians(-14.0))
    card.keyframe_insert(data_path="rotation_euler", frame=1)
    card.rotation_euler = (math.radians(2.0), 0.0, math.radians(-3.0))
    card.keyframe_insert(data_path="rotation_euler", frame=max(2, int(total_frames * 0.45)))
    card.rotation_euler = (math.radians(1.0), 0.0, math.radians(4.0))
    card.keyframe_insert(data_path="rotation_euler", frame=total_frames)

    world = bpy.data.worlds.new("TitleWorld")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs["Color"].default_value = (0.008, 0.012, 0.020, 1.0)
        bg.inputs["Strength"].default_value = 0.25

    # Sweeping specular light bar creating luxury glass sheen across the card
    sweep = add_area_light("SweepBar", (-2.6, -2.2, 2.5), (0.0, 0.0, 1.05), 620, (1.0, 0.92, 0.78), 0.45, 2.8, 55)
    sweep.keyframe_insert(data_path="location", frame=1)
    sweep.location = (2.6, -2.2, 2.5)
    sweep.keyframe_insert(data_path="location", frame=total_frames)

    add_area_light("RimCool", (2.4, 2.2, 1.8), (0.0, 0.0, 1.05), 520, (0.62, 0.85, 1.0), 2.0, 1.8, 65)

    cam_data = bpy.data.cameras.new("MainCamera")
    cam_data.lens = 58.0
    cam_data.sensor_width = 36.0
    cam_obj = bpy.data.objects.new("MainCamera", cam_data)
    bpy.context.collection.objects.link(cam_obj)
    scene.camera = cam_obj

    dist = -4.6 if is_portrait else -3.85
    animate_camera_arc(
        cam_obj, cam_data, total_frames,
        Vector((0.0, 0.0, 1.05)),
        Vector((-0.18, dist - 0.35, 1.12)),
        Vector((0.14, dist, 1.05)),
        fstop=3.5,
    )


def main():
    spec_path = parse_args()
    with open(spec_path, "r", encoding="utf-8") as f:
        spec = json.load(f)

    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    enable_cycles_gpu(scene)

    preset = spec.get("preset_id", "obsidian_crystal_hud")
    width = int(spec.get("width", 1920))
    height = int(spec.get("height", 1080))
    fps = int(spec.get("fps", 24))
    duration = float(spec.get("duration", 3.0))
    total_frames = max(2, int(round(fps * duration)))
    samples = int(spec.get("samples", 64))
    transparent = bool(spec.get("transparent", False))
    frames_to_render = spec.get("frames")  # list of 1-based frame ints for preview, or None for full animation
    out_dir = spec.get("out_dir", "/content/render_frames")
    os.makedirs(out_dir, exist_ok=True)

    is_portrait = height > width
    scene.frame_start = 1
    scene.frame_end = total_frames
    scene.render.fps = fps

    if preset == "kinetic_title_glass":
        build_kinetic_title_glass(spec, total_frames, is_portrait, transparent)
    elif preset == "minimal_studio_monolith":
        build_obsidian_or_minimal(spec, total_frames, is_portrait, transparent, light_mode=True)
    else:
        build_obsidian_or_minimal(spec, total_frames, is_portrait, transparent, light_mode=False)

    scene.render.resolution_x = width
    scene.render.resolution_y = height
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = transparent
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"

    scene.cycles.samples = samples
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.018
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = "OPENIMAGEDENOISE"
    scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    if hasattr(scene.cycles, "denoising_prefilter"):
        scene.cycles.denoising_prefilter = "FAST"
    scene.cycles.max_bounces = 8
    scene.cycles.diffuse_bounces = 4
    scene.cycles.glossy_bounces = 5
    scene.cycles.transmission_bounces = 8
    scene.cycles.transparent_max_bounces = 8
    scene.cycles.caustics_reflective = False
    scene.cycles.caustics_refractive = False
    scene.cycles.sample_clamp_indirect = 8.0
    if hasattr(scene.render, "use_persistent_data"):
        scene.render.use_persistent_data = True
    if not frames_to_render and total_frames > 2:
        scene.render.use_motion_blur = True
        scene.render.motion_blur_shutter = 0.45

    scene.view_settings.view_transform = "AgX"
    for look_name in ("AgX - High Contrast", "AgX - Punchy", "None"):
        try:
            scene.view_settings.look = look_name
            break
        except Exception:
            continue
    scene.view_settings.exposure = 0.05

    # Subtle optical bloom (skip or dial gently on transparent alpha to keep alpha crisp)
    if not transparent:
        scene.use_nodes = True
        cnt = scene.node_tree
        cnt.nodes.clear()
        rl = cnt.nodes.new("CompositorNodeRLayers")
        glare = cnt.nodes.new("CompositorNodeGlare")
        glare.glare_type = "FOG_GLOW"
        glare.quality = "HIGH"
        glare.threshold = 1.55
        glare.size = 7
        glare.mix = -0.78
        comp = cnt.nodes.new("CompositorNodeComposite")
        cnt.links.new(rl.outputs["Image"], glare.inputs["Image"])
        cnt.links.new(glare.outputs["Image"], comp.inputs["Image"])

    if frames_to_render:
        target_frames = [max(1, min(total_frames, int(f))) for f in frames_to_render]
    else:
        target_frames = list(range(1, total_frames + 1))

    for f_idx in target_frames:
        scene.frame_set(f_idx)
        scene.render.filepath = os.path.join(out_dir, f"frame_{f_idx:04d}.png")
        print(f"[FRAME] Rendering {f_idx}/{total_frames} -> {scene.render.filepath}", flush=True)
        bpy.ops.render.render(write_still=True)

    print(f"[RENDER_COMPLETE] frames={len(target_frames)} dir={out_dir}", flush=True)


if __name__ == "__main__":
    main()
'''
