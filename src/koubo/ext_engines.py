"""外部开源动效与渲染引擎统一桥接层（Lottie / Manim / 纯 HTML 模板包）。

零新增 Node.js 依赖：
- Lottie：离线 airbnb/lottie-web (MIT)，在共享舞台 templates/stage.html 中按帧 goToAndStop 精确锁帧；
- 纯 HTML 模板：复用 .venv Playwright + 系统 Chrome 逐帧管道喂入 FFmpeg 输出高清 MP4；
- Manim：调度当前 Python 环境中的 Manim Community (MIT) 渲染 3Blue1Brown 风格 MP4 或透明底 MOV。
"""

from __future__ import annotations

import copy
import importlib.metadata
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

from .config import ROOT_DIR, resolve_ffmpeg_binaries
from .probe import probe_video

VENDOR_DIR = ROOT_DIR / "vendor"
FREDTALK_DIR = VENDOR_DIR / "FredTalk"
LOTTIE_PLAYER_PATH = ROOT_DIR / "templates" / "vendor" / "lottie.min.js"
LOTTIE_PLUGIN_PATH = ROOT_DIR / "templates" / "lottie_plugin.js"
VENDOR_FONTS_DIR = FREDTALK_DIR / "library" / "fonts"

_MANIM_QUALITY_MAP: dict[str, tuple[str, str, int]] = {
    "480p15": ("l", "854,480", 15),
    "720p30": ("m", "1280,720", 30),
    "1080p30": ("h", "1920,1080", 30),
    "1080p60": ("h", "1920,1080", 60),
    "1080x1920p30": ("h", "1080,1920", 30),
    "4k60": ("k", "3840,2160", 60),
}


def _utf8_python_env() -> dict[str, str]:
    """强制 Python 子进程使用 UTF-8，兼容中文 Windows 默认 GBK 导致的解码/读文件失败。"""
    env = dict(os.environ)
    # 这些子进程读取的都是 UTF-8 工程文件，必须覆盖掉可能存在的 GBK/UTF-8=0 设置
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def inline_storyboard_lottie_assets(
    storyboard: dict[str, Any],
    base_dir: Path | None,
    *,
    component_library_dir: Path | None = None,
) -> dict[str, Any]:
    """返回深拷贝的 storyboard（仅内存中），将本地 Lottie JSON 文件路径内联为 lottie_data，规避 file:// CORS。"""
    scenes = storyboard.get("scenes") if isinstance(storyboard, dict) else None
    if not isinstance(scenes, list):
        return storyboard
    needs_inline = any(
        isinstance(sc, dict)
        and (
            (isinstance(sc.get("data"), dict) and (sc["data"].get("lottie_src") or sc["data"].get("lottie_id")) and not sc["data"].get("lottie_data"))
            or any(isinstance(ov, dict) and (ov.get("src") or ov.get("lottie_id")) and not ov.get("lottie_data") for ov in (sc.get("lottie_overlays") or []))
        )
        for sc in scenes
    )
    if not needs_inline:
        return storyboard

    cloned = copy.deepcopy(storyboard)
    cache: dict[Path, dict[str, Any]] = {}

    def _load_json(raw_src: str) -> dict[str, Any] | None:
        s = str(raw_src or "").strip()
        if not s:
            return None
        resolved: Path | None = None
        if s.lower().startswith("hub:"):
            comp_id = s.split(":", 1)[1].strip()
            if comp_id:
                from .config import ASSETS_COMPONENT_LIBRARY_DIR

                hub_root = Path(component_library_dir).resolve() if component_library_dir else ASSETS_COMPONENT_LIBRARY_DIR
                hub_cand = (hub_root / comp_id / "animation.json").resolve()
                if hub_cand.is_file():
                    resolved = hub_cand
                else:
                    mf_path = (hub_root / comp_id / "manifest.json").resolve()
                    if mf_path.is_file():
                        try:
                            mf = json.loads(mf_path.read_text(encoding="utf-8"))
                            if mf.get("entry"):
                                ep = (mf_path.parent / str(mf["entry"])).resolve()
                                if ep.is_file():
                                    resolved = ep
                        except Exception:
                            pass
        if resolved is None:
            cand = Path(s).expanduser()
            if not cand.is_absolute():
                roots = [r for r in (base_dir, ROOT_DIR) if r is not None]
                resolved = next(((r / cand).resolve() for r in roots if (r / cand).is_file()), None)
            else:
                resolved = cand.resolve() if cand.is_file() else None
        if resolved is None:
            return None
        if resolved not in cache:
            try:
                obj = json.loads(resolved.read_text(encoding="utf-8"))
                if isinstance(obj, dict):
                    cache[resolved] = obj
            except Exception:
                return None
        return cache.get(resolved)

    for sc in cloned.get("scenes") or []:
        if not isinstance(sc, dict):
            continue
        data = sc.get("data")
        if isinstance(data, dict) and not data.get("lottie_data"):
            src_ref = str(data.get("lottie_src") or "").strip()
            if not src_ref and data.get("lottie_id"):
                src_ref = f"hub:{str(data['lottie_id']).strip()}"
            if src_ref:
                loaded = _load_json(src_ref)
                if loaded is not None:
                    data["lottie_data"] = loaded
        for ov in sc.get("lottie_overlays") or []:
            if isinstance(ov, dict) and not ov.get("lottie_data"):
                ov_ref = str(ov.get("src") or "").strip()
                if not ov_ref and ov.get("lottie_id"):
                    ov_ref = f"hub:{str(ov['lottie_id']).strip()}"
                if ov_ref:
                    loaded = _load_json(ov_ref)
                    if loaded is not None:
                        ov["lottie_data"] = loaded
    return cloned


def _detect_manim_version() -> str | None:
    if importlib.util.find_spec("manim") is None:
        return None
    try:
        return importlib.metadata.version("manim")
    except Exception:
        return "installed"


def _scan_iart_skills(root: Path) -> list[str]:
    if not root.is_dir():
        return []
    found: list[str] = []
    for sk in sorted(root.rglob("SKILL.md")):
        if ".git" in sk.parts:
            continue
        found.append(sk.parent.name)
    return found


def list_external_engines() -> dict[str, Any]:
    """盘点本机已就绪的外部开源模板库（含 FredTalk）、Lottie 播放器、Manim 及其他本地 HTML 包。"""
    iart_dir = VENDOR_DIR / "iart-motion-skills"
    iart_skills = _scan_iart_skills(iart_dir)
    mm_dir = VENDOR_DIR / "motionmaxxing"
    vkv_dir = VENDOR_DIR / "vibe-knowledge-video"
    lf_dir = VENDOR_DIR / "human-video-knowledge" / "upstream" / "LottieFiles__motion-design-skill"
    ft_projects_dir = FREDTALK_DIR / "components" / "projects"
    ft_project_count = sum(1 for d in ft_projects_dir.iterdir() if d.is_dir()) if ft_projects_dir.is_dir() else 0
    ft_ready = (FREDTALK_DIR / "scripts" / "catalog.py").is_file() and (FREDTALK_DIR / "library" / "catalog.json").is_file()
    ft_skills = _scan_iart_skills(FREDTALK_DIR / "skills")

    manim_ver = _detect_manim_version()
    return {
        "lottie": {
            "ready": LOTTIE_PLAYER_PATH.is_file() and LOTTIE_PLUGIN_PATH.is_file(),
            "player_path": str(LOTTIE_PLAYER_PATH),
            "player_kb": round(LOTTIE_PLAYER_PATH.stat().st_size / 1024, 1) if LOTTIE_PLAYER_PATH.is_file() else 0.0,
            "license": "MIT (airbnb/lottie-web)",
        },
        "manim": {
            "ready": manim_ver is not None,
            "version": manim_ver,
            "license": "MIT (ManimCommunity/manim)",
            "python": sys.executable,
        },
        "libraries": [
            {
                "id": "fredtalk",
                "origin": "njrhts2kvv-star/FredTalk",
                "license": "MIT (public components)",
                "ready": ft_ready,
                "path": str(FREDTALK_DIR),
                "component_count": ft_project_count,
                "skill_count": len(ft_skills),
                "all_skills": ft_skills,
                "note": f"口播 Remotion 动效组件与视觉检索库（{ft_project_count} 套本地组件工程，支持 ext fredtalk 检索）",
            },
            {
                "id": "iart-motion-skills",
                "origin": "iart-ai/motion-skills",
                "license": "MIT",
                "ready": bool(iart_skills),
                "path": str(iart_dir),
                "skill_count": len(iart_skills),
                "sample_skills": iart_skills[:12],
                "all_skills": iart_skills,
                "note": "开源 AI 动效技能与风格配方库",
            },
            {
                "id": "motionmaxxing",
                "origin": "Tejashmakwana/motionmaxxing",
                "license": "Apache-2.0",
                "ready": mm_dir.is_dir(),
                "path": str(mm_dir),
                "skill_count": len(_scan_iart_skills(mm_dir)),
                "note": "高审美去廉价感/去 AI PPT 味动效指导与模式",
            },
            {
                "id": "vibe-knowledge-video",
                "origin": "LuZhong-Li/vibe-knowledge-video-skill",
                "license": "MIT",
                "ready": vkv_dir.is_dir(),
                "path": str(vkv_dir),
                "skill_count": len(_scan_iart_skills(vkv_dir)),
                "note": "中文 Vibe 知识大赏风格纯 HTML 科普工程模板",
            },
            {
                "id": "lottiefiles-motion-design",
                "origin": "LottieFiles/motion-design-skill",
                "license": "MIT",
                "ready": lf_dir.is_dir(),
                "path": str(lf_dir),
                "skill_count": len(_scan_iart_skills(lf_dir)),
                "note": "LottieFiles 官方动效编舞与缓动原则库",
            },
        ],
        "other_vendor_html_packs": [
            d.name
            for d in sorted(VENDOR_DIR.iterdir())
            if d.is_dir() and d.name in ("motiontemplates-385712",)
        ] if VENDOR_DIR.is_dir() else [],
        "vendor_fonts": sorted({
            f.name
            for ext in ("*.ttf", "*.otf", "*.woff2")
            for f in VENDOR_FONTS_DIR.rglob(ext)
            if f.is_file()
        }) if VENDOR_FONTS_DIR.is_dir() else [],
    }


def format_external_engines_report(*, verbose: bool = False) -> str:
    info = list_external_engines()
    lt = info["lottie"]
    mn = info["manim"]
    lines = [
        "=== 外部开源动效与渲染引擎就绪总览 ===",
        f"  [Lottie 矢量] {'已就绪' if lt['ready'] else '未就绪'} | {lt['player_kb']} KB | {lt['license']}",
        f"                用法: scene.template='lottie_showcase' 或任意镜头 scene.lottie_overlays[]",
        f"  [Manim  动画] {'已就绪 (' + str(mn['version']) + ')' if mn['ready'] else '未安装'} | {mn['license']}",
        f"                用法: make_video.py ext manim --script <文件.py> --scene <类名> --out <输出.mp4|.mov>",
        "  [HTML 锁帧渲染] 已就绪 (Python Playwright + 系统 Chrome + FFmpeg，免 npm)",
        "                用法: make_video.py ext html --html <页面.html> --out <输出.mp4> --start 0 --end 5",
        "--- 第三方开源模板与动效库 (vendor/) ---",
    ]
    for lib in info["libraries"]:
        flag = "OK" if lib["ready"] else "MISSING"
        extra_parts: list[str] = []
        if lib.get("component_count"):
            extra_parts.append(f"{lib['component_count']} 套组件")
        if lib.get("skill_count"):
            extra_parts.append(f"{lib['skill_count']} 项 SKILL")
        extra = f" ({', '.join(extra_parts)})" if extra_parts else ""
        lines.append(f"  [{flag:7s}] {lib['id']:26s} | {lib['license']:22s}{extra} | {lib['note']}")
        if verbose and lib.get("all_skills"):
            lines.append("            " + ", ".join(lib["all_skills"]))
    if info["other_vendor_html_packs"]:
        lines.append("  [备选 HTML 仓] " + ", ".join(info["other_vendor_html_packs"]) + "（亦可用 ext html 统一锁帧渲染）")
    if info["vendor_fonts"]:
        lines.append("  [本地随包 OFL 字体] " + ", ".join(info["vendor_fonts"]))
    return "\n".join(lines)


def render_external_html_clip(
    html_path: str | Path,
    out_mp4: str | Path,
    *,
    start: float = 0.0,
    end: float = 5.0,
    fps: int = 30,
    width: int = 1920,
    height: int = 1080,
    time_expr: str | None = None,
    query: str = "",
) -> dict[str, Any]:
    """用现有 Python Playwright + 系统 Chrome 对任意外部确定性 HTML 动画锁帧渲染并封装为 MP4。"""
    src_html = Path(html_path).expanduser().resolve()
    if not src_html.is_file():
        raise FileNotFoundError(f"未找到外部 HTML 页面: {src_html}")
    dst = Path(out_mp4).expanduser().resolve()
    dst.parent.mkdir(parents=True, exist_ok=True)
    dur = max(0.2, float(end) - float(start))
    n_frames = max(1, int(round(dur * int(fps))))
    ffmpeg_bin, _ = resolve_ffmpeg_binaries()

    from playwright.sync_api import sync_playwright
    import cv2
    import numpy as np

    uri = src_html.as_uri()
    if query:
        uri += ("&" if "?" in uri else "?") + query.lstrip("?")

    cmd = [
        ffmpeg_bin, "-y", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "bgr24",
        "-s", f"{int(width)}x{int(height)}",
        "-r", str(int(fps)),
        "-i", "pipe:0",
        "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        str(dst),
    ]
    seek_js = (
        f"([t, f]) => {{ {time_expr} }}"
        if time_expr
        else """([t, f]) => {
          if (typeof window.renderAt === 'function') { window.renderAt(t); return; }
          if (typeof window.seekTo === 'function') { window.seekTo(t); return; }
          if (typeof window.__setTime === 'function') { window.__setTime(t); return; }
          if (typeof window.setFrame === 'function') { window.setFrame(f); return; }
          if (typeof document.getAnimations === 'function') {
            for (const a of document.getAnimations({ subtree: true })) {
              try { a.pause(); a.currentTime = t * 1000; } catch (_) {}
            }
          }
        }"""
    )

    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    page_errors: list[str] = []
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                channel="chrome",
                headless=True,
                args=["--disable-gpu-sandbox", "--allow-file-access-from-files"],
            )
            try:
                page = browser.new_page(viewport={"width": int(width), "height": int(height)}, device_scale_factor=1)
                page.on("pageerror", lambda err: page_errors.append(str(err)))
                page.goto(uri, wait_until="load")
                page.evaluate("() => document.fonts ? document.fonts.ready : true")
                for i in range(n_frames):
                    t_cur = float(start) + i / float(fps)
                    page.evaluate(seek_js, [t_cur, i])
                    png = page.screenshot(type="png")
                    frame = cv2.imdecode(np.frombuffer(png, dtype=np.uint8), cv2.IMREAD_COLOR)
                    if frame is None:
                        raise RuntimeError(f"第 {i} 帧截图解码失败")
                    if frame.shape[1] != int(width) or frame.shape[0] != int(height):
                        frame = cv2.resize(frame, (int(width), int(height)), interpolation=cv2.INTER_AREA)
                    assert proc.stdin is not None
                    proc.stdin.write(frame.tobytes())
            finally:
                browser.close()
        if proc.stdin:
            proc.stdin.close()
        rc = proc.wait(timeout=120)
        if rc != 0:
            raise RuntimeError(f"FFmpeg 编码失败 (exit={rc})")
    except Exception:
        proc.kill()
        raise

    meta = probe_video(dst)
    return {
        "output": str(dst),
        "frames": n_frames,
        "width": meta.get("width", width),
        "height": meta.get("height", height),
        "fps": meta.get("fps", fps),
        "duration": meta.get("duration", dur),
        "page_errors": page_errors,
    }


def render_manim_clip(
    script_path: str | Path,
    scene_name: str,
    out_path: str | Path,
    *,
    quality: str = "1080p30",
    transparent: bool = False,
) -> dict[str, Any]:
    """调度当前 Python 环境中的 Manim Community 渲染高清 MP4 或透明底 MOV 镜头。"""
    if _detect_manim_version() is None:
        raise RuntimeError("当前虚拟环境尚未安装 manim，请先执行: .venv\\Scripts\\python.exe -m pip install manim")
    src = Path(script_path).expanduser().resolve()
    if not src.is_file():
        raise FileNotFoundError(f"未找到 Manim 脚本文本: {src}")
    q_flag, res_str, fps_val = _MANIM_QUALITY_MAP.get(str(quality).lower(), ("h", "1920,1080", 30))
    ext = ".mov" if transparent else ".mp4"
    dst = Path(out_path).expanduser().resolve()
    if dst.suffix.lower() not in (".mp4", ".mov", ".webm"):
        dst = dst.with_suffix(ext)
    dst.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="koubo_manim_") as td:
        media_dir = Path(td) / "media"
        out_name = f"clip{ext}"
        cmd = [
            sys.executable, "-m", "manim", "render",
            f"-q{q_flag}",
            "-r", res_str,
            "--fps", str(fps_val),
            "--media_dir", str(media_dir),
            "-o", out_name,
        ]
        if transparent:
            cmd.append("--transparent")
        cmd.extend([str(src), str(scene_name)])
        res = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=_utf8_python_env(),
        )
        if res.returncode != 0:
            tail = "\n".join((res.stderr or res.stdout or "").splitlines()[-20:])
            raise RuntimeError(f"Manim 渲染失败 (exit={res.returncode}):\n{tail}")
        matches = [p for p in media_dir.rglob(out_name) if p.is_file() and "partial_movie_files" not in p.parts]
        if not matches:
            matches = [
                p for p in media_dir.rglob(f"*{ext}")
                if p.is_file() and "partial_movie_files" not in p.parts
            ]
        if not matches:
            raise RuntimeError("Manim 渲染完成但未找到输出视频文件")
        shutil.copy2(matches[0], dst)

    meta = probe_video(dst)
    return {
        "output": str(dst),
        "scene": scene_name,
        "transparent": transparent,
        "width": meta.get("width"),
        "height": meta.get("height"),
        "fps": meta.get("fps"),
        "duration": meta.get("duration"),
    }


def search_fredtalk_catalog(
    query: str = "",
    *,
    limit: int = 5,
    access: str = "installed",
    kind: str | None = None,
    scene_type: str | None = None,
    use: str | None = None,
    ref_id: str | None = None,
) -> dict[str, Any]:
    """调用本地 FredTalk 语义检索脚本，返回可直接选型和定位源码的组件候选。"""
    catalog_py = FREDTALK_DIR / "scripts" / "catalog.py"
    if not catalog_py.is_file():
        raise FileNotFoundError(f"未找到 FredTalk 检索脚本: {catalog_py}")

    cmd = [
        sys.executable,
        str(catalog_py),
        "--access",
        access,
        "--limit",
        str(max(1, int(limit))),
    ]
    if query:
        cmd.extend(["--query", query])
    if kind:
        cmd.extend(["--kind", kind])
    if scene_type:
        cmd.extend(["--scene-type", scene_type])
    if use:
        cmd.extend(["--use", use])
    if ref_id:
        cmd.extend(["--id", ref_id])

    res = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=_utf8_python_env(),
    )
    if res.returncode != 0:
        err = (res.stderr or res.stdout or "").strip()
        raise RuntimeError(f"FredTalk 检索失败 (exit={res.returncode}): {err}")
    data = json.loads(res.stdout)
    for entry in data.get("entries") or []:
        src_files = entry.get("sourceFiles") or []
        entry["resolved_source_paths"] = [str((FREDTALK_DIR / sf["path"]).resolve()) for sf in src_files if sf.get("path")]
    return data


def format_fredtalk_search_report(
    query: str = "",
    *,
    limit: int = 5,
    access: str = "installed",
    kind: str | None = None,
    scene_type: str | None = None,
    use: str | None = None,
    ref_id: str | None = None,
) -> str:
    """将 FredTalk 检索结果格式化为中文选型报告。"""
    data = search_fredtalk_catalog(
        query,
        limit=limit,
        access=access,
        kind=kind,
        scene_type=scene_type,
        use=use,
        ref_id=ref_id,
    )
    entries = data.get("entries") or []
    lines = [
        f"=== FredTalk 组件与素材检索 (query={query!r}, access={access}, 命中 {data.get('count', 0)} / 返回 {len(entries)}) ==="
    ]
    if not entries:
        lines.append("  未找到匹配组件，可尝试换用中文关键词或放宽 --access all。")
        return "\n".join(lines)
    for idx, entry in enumerate(entries, start=1):
        m = entry.get("matching") or {}
        avail = entry.get("sourceAvailability") or {}
        status = "已就绪" if avail.get("available") else ("需会员" if avail.get("authRequired") else "未安装")
        reasons = "、".join(m.get("reasons") or []) or "关键词匹配"
        dur = m.get("nativeDurationSeconds")
        dur_str = f"{dur}s" if dur is not None else "未知"
        lines.append(
            f"  [{idx}] {entry.get('label') or entry.get('candidateId')} | {entry.get('title')} "
            f"({status} | 评分={m.get('score')} | 原生时长={dur_str})"
        )
        lines.append(f"      匹配依据: {reasons} | 场景角色: {m.get('segmentRole') or '-'} | 适配建议: {m.get('adaptation') or '-'}")
        src_paths = entry.get("resolved_source_paths") or []
        if src_paths:
            lines.append(f"      源码入口: {src_paths[0]}")
    return "\n".join(lines)
