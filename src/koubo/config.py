"""项目路径、FFmpeg 定位与全局默认参数配置。"""

from __future__ import annotations

import os
import shutil
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
TEMPLATES_DIR = ROOT_DIR / "templates"
TEMPLATES_FONTS_DIR = TEMPLATES_DIR / "fonts"
STAGE_HTML_PATH = TEMPLATES_DIR / "canvas_stage.html"
TOOLS_FFMPEG_DIR = ROOT_DIR / "tools" / "ffmpeg"
ASSETS_DIR = ROOT_DIR / "assets"
ASSETS_AUDIO_DIR = ASSETS_DIR / "audio"
ASSETS_AUDIO_V2_DIR = ASSETS_AUDIO_DIR / "v2"
ASSETS_AUDIO_V3_DIR = ASSETS_AUDIO_DIR / "v3"
ASSETS_AUDIO_CUSTOM_DIR = ASSETS_AUDIO_DIR / "custom"
ASSETS_AUDIO_PIXABAY_DIR = ASSETS_AUDIO_DIR / "pixabay"
ASSETS_AUDIO_SFX_CONFIG_PATH = ASSETS_AUDIO_DIR / "sfx_sources.json"
ASSETS_BROLL_LIBRARY_DIR = ASSETS_DIR / "broll_library"
ASSETS_COMPONENT_LIBRARY_DIR = ASSETS_DIR / "component_library"
ASSETS_VISUAL_LIBRARY_DIR = ASSETS_DIR / "visual_library"
MOTION_PROMPT_CATALOG_PATH = ASSETS_VISUAL_LIBRARY_DIR / "motion_prompt_catalog.json"
FILM_HISTORY_STYLES_PATH = ASSETS_VISUAL_LIBRARY_DIR / "film_history_styles.json"
CINEMATIC_LEXICON_PATH = ASSETS_VISUAL_LIBRARY_DIR / "cinematic_lexicon.json"
CODE_VIDEO_STYLES_PATH = ASSETS_VISUAL_LIBRARY_DIR / "code_video_styles.json"
SELFIE_SEG_MODEL_PATH = ASSETS_DIR / "models" / "selfie_segmentation.onnx"

DEFAULT_WIDTH = 1920
DEFAULT_HEIGHT = 1080
PORTRAIT_WIDTH = 1080
PORTRAIT_HEIGHT = 1920
PORTRAIT_3X4_WIDTH = 1080
PORTRAIT_3X4_HEIGHT = 1440
DEFAULT_FPS = 30
TOP_BAR_HEIGHT = 0


def resolve_canvas_size(meta: dict | None) -> tuple[int, int, bool]:
    """根据 meta.aspect / width / height 解析画布尺寸 (width, height, is_portrait)。"""
    m = meta or {}
    aspect = str(m.get("aspect", "")).strip().lower()
    raw_w = m.get("width")
    raw_h = m.get("height")
    if aspect in ("3:4", "editorial_portrait", "xhs", "xiaohongshu"):
        return int(raw_w or PORTRAIT_3X4_WIDTH), int(raw_h or PORTRAIT_3X4_HEIGHT), True
    if aspect in ("9:16", "portrait", "vertical", "shorts", "douyin"):
        w = int(raw_w) if raw_w else PORTRAIT_WIDTH
        h = int(raw_h) if raw_h else PORTRAIT_HEIGHT
        if w > h:
            w, h = PORTRAIT_WIDTH, PORTRAIT_HEIGHT
        return w, h, True
    if aspect in ("16:9", "landscape", "horizontal"):
        w = int(raw_w) if raw_w else DEFAULT_WIDTH
        h = int(raw_h) if raw_h else DEFAULT_HEIGHT
        if h > w:
            w, h = DEFAULT_WIDTH, DEFAULT_HEIGHT
        return w, h, False
    w = int(raw_w) if raw_w else DEFAULT_WIDTH
    h = int(raw_h) if raw_h else DEFAULT_HEIGHT
    return w, h, h > w


def _resolve_default_font_path() -> str:
    """跨平台定位高质量中文字体，优先仓内精工字体（MiSans / 得意黑），无则回退系统字体。"""
    bundled = [
        TEMPLATES_FONTS_DIR / "MiSans-Semibold.otf",
        TEMPLATES_FONTS_DIR / "MiSans-Medium.otf",
        TEMPLATES_FONTS_DIR / "MiSans-Heavy.otf",
        TEMPLATES_FONTS_DIR / "SmileySans-Oblique.ttf",
        ROOT_DIR / "vendor" / "FredTalk" / "library" / "fonts" / "MiSans-Semibold.otf",
    ]
    for p in bundled:
        if p.is_file():
            return str(p)
    candidates = [
        "/System/Library/Fonts/PingFang.ttc",
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc",
        "C:/Windows/Fonts/msyhbd.ttc",
        "C:/Windows/Fonts/msyh.ttc",
        "/System/Library/Fonts/STHeiti Medium.ttc",
        "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    ]
    for p in candidates:
        if Path(p).is_file():
            return p
    return candidates[0]


def resolve_subtitle_font_path(style: str = "capsule_dark") -> str:
    """按字幕风格选择精工字体：cinema/minimal_low 优先得意黑，胶囊字幕优先 MiSans Semibold。"""
    st = str(style or "").strip().lower()
    if st in ("cinema", "minimal_low", "editorial_oblique"):
        for cand in (
            TEMPLATES_FONTS_DIR / "SmileySans-Oblique.ttf",
            TEMPLATES_FONTS_DIR / "MiSans-Semibold.otf",
        ):
            if cand.is_file():
                return str(cand)
    return _resolve_default_font_path()


DEFAULT_FONT_PATH = _resolve_default_font_path()


def resolve_jianying_draft_dir() -> Path:
    """定位本机剪映专业版草稿根目录。"""
    env_val = os.environ.get("KOUBO_JIANYING_DRAFTS", "").strip()
    if env_val:
        return Path(env_val)
    local_app = os.environ.get("LOCALAPPDATA", "")
    if local_app:
        return Path(local_app) / "JianyingPro" / "User Data" / "Projects" / "com.lveditor.draft"
    return Path.home() / "AppData" / "Local" / "JianyingPro" / "User Data" / "Projects" / "com.lveditor.draft"

# 1920x1080 横屏画布下的人像预设机位中心坐标 (cx, cy)
SLOTS: dict[str, tuple[int, int]] = {
    "bottom-left": (250, 800),
    "bottom-center": (960, 830),
    "bottom-right": (1670, 800),
    "top-right": (1680, 300),
    "top-center": (960, 330),
    "right": (1640, 560),
    "left": (280, 560),
}

# 1080x1920 竖屏画布下的人像预设机位中心坐标（避开右侧点赞栏与底部 320px 文案安全区）
SLOTS_PORTRAIT: dict[str, tuple[int, int]] = {
    "bottom-left": (240, 1340),
    "bottom-center": (540, 1360),
    "bottom-right": (780, 1340),
    "top-right": (800, 360),
    "top-center": (540, 340),
    "right": (780, 900),
    "left": (240, 900),
}


def _find_exe_in_dir(base: Path, exe_name: str) -> Path | None:
    if not base.exists():
        return None
    direct = base / exe_name
    if direct.is_file():
        return direct
    for match in base.rglob(exe_name):
        if match.is_file():
            return match
    return None


def resolve_ffmpeg_binaries() -> tuple[str, str]:
    """按优先级定位 ffmpeg 与 ffprobe 可执行文件。"""
    env_val = os.environ.get("KOUBO_FFMPEG", "").strip()
    if env_val:
        p = Path(env_val)
        if p.is_file():
            probe = p.with_name("ffprobe.exe" if os.name == "nt" else "ffprobe")
            return str(p), str(probe if probe.is_file() else (shutil.which("ffprobe") or "ffprobe"))
        if p.is_dir():
            ff = _find_exe_in_dir(p, "ffmpeg.exe")
            fp = _find_exe_in_dir(p, "ffprobe.exe")
            if ff and fp:
                return str(ff), str(fp)

    # 本地 tools/ffmpeg 目录
    ff = _find_exe_in_dir(TOOLS_FFMPEG_DIR, "ffmpeg.exe")
    fp = _find_exe_in_dir(TOOLS_FFMPEG_DIR, "ffprobe.exe")
    if ff and fp:
        return str(ff), str(fp)

    # WinGet 安装目录
    local_app = os.environ.get("LOCALAPPDATA", "")
    if local_app:
        winget_pkgs = Path(local_app) / "Microsoft" / "WinGet" / "Packages"
        if winget_pkgs.exists():
            for pkg in winget_pkgs.glob("Gyan.FFmpeg*"):
                ff = _find_exe_in_dir(pkg, "ffmpeg.exe")
                fp = _find_exe_in_dir(pkg, "ffprobe.exe")
                if ff and fp:
                    return str(ff), str(fp)

    # 系统 PATH
    ff_path = shutil.which("ffmpeg")
    fp_path = shutil.which("ffprobe")
    if ff_path and fp_path:
        return ff_path, fp_path

    raise FileNotFoundError(
        "未找到 ffmpeg/ffprobe，请安装 Gyan.FFmpeg 或设置环境变量 KOUBO_FFMPEG。"
    )
