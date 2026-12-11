"""本地轻量可视化微调工作台服务端（Studio Workbench）。

提供零第三方 Web 框架依赖的本机 HTTP 工作台（绑定 127.0.0.1）：
- 实时叠加预览：原片出镜视频（支持 HTTP Range 顺滑拖拽）+ 实时 stage.html 动态舞台（含项目 custom_stage.js/css）+ B-roll + 字幕层；
- 支持在线可视化微调：字幕位置/字号/样式与错别字改写、元素缩放与偏移、分镜起止时间（动效时长）、人像框位置与推镜、美学母版与主色调、BGM/SFX 音量；
- 保存直接回写 `storyboard.json`（自动留存备份）并支持一键触发后台导出完整成片 `final.mp4` + 独立三路音轨 `output/stems/` + 剪映多轨草稿。
"""

from __future__ import annotations

import json
import mimetypes
import re
import shutil
import threading
import time
import urllib.parse
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from .compose import _resolve_stage_html, export_stills, render_final_video
from .config import TEMPLATES_DIR, TOP_BAR_HEIGHT, resolve_canvas_size
from .face import load_project_face
from .graphics import prepare_storyboard_payload, resolve_stage_plugins
from .jianying import export_jianying_draft
from .matcher import SFX_CATALOG
from .planner import build_storyboard_plan
from .probe import probe_video
from .qa import generate_contact_sheet, run_qa_audit

STUDIO_HTML_PATH = TEMPLATES_DIR / "studio.html"
_BGM_STYLES = [
    "clean_minimal",
    "tech_groove",
    "business_pulse",
    "warm_story",
    "cinematic_epic",
    "indie_vibe",
    "phonk_showreel",
    "nudisco_ui",
    "lofi_editorial",
    "felt_piano",
    "silicon_minimal",
    "science_pulse",
    "chill_jazz",
    "investigative_doc",
    "humanist_hope",
    "deep_house_design",
    "deep_ambient",
]
_RANGE_RE = re.compile(r"bytes=(\d*)-(\d*)")


def _default_storyboard(proj: Path, duration: float) -> dict[str, Any]:
    return {
        "meta": {
            "mode": "free_canvas",
            "width": 1920,
            "height": 1080,
            "aspect": "16:9",
            "fps": 30,
            "topbar_height": 0,
            "brand": proj.name.upper(),
            "art_direction": "自由原创画布",
            "palette": {},
            "subtitle": {"style": "capsule_dark", "font_size": 41, "bottom_margin": 42, "y_offset": 0, "hidden": False},
        },
        "chapters": [{"name": "开场", "start": 0.0}],
        "audio": {
            "bgm_style": "clean_minimal",
            "bgm_volume": 0.14,
            "sfx_volume": 0.22,
            "sfx_policy": "curated",
            "voice_denoise": "auto",
            "sfx_cues": [],
        },
        "person": [{"t": 0.0, "mode": "full", "layout": "card", "align": "left"}],
        "media_clips": [],
        "scenes": [
            {
                "id": "s01",
                "renderer": "s01",
                "start": 0.0,
                "end": round(max(3.0, duration), 2),
                "scale": 1.0,
                "offset_x": 0,
                "offset_y": 0,
                "data": {"headline": proj.name},
            }
        ],
        "subtitle_overrides": {},
    }


def _safe_project_file(project_dir: Path, rel_path: str) -> Path | None:
    """严格将 /media/ 访问限制在当前项目目录内部，拦截路径穿越。"""
    clean = urllib.parse.unquote(rel_path).lstrip("/\\")
    if not clean:
        return None
    base = project_dir.resolve()
    try:
        candidate = (base / clean).resolve()
        candidate.relative_to(base)
    except Exception:
        return None
    if candidate.is_file():
        return candidate
    return None


class _StudioState:
    def __init__(self, project_dir: Path) -> None:
        self.project_dir = project_dir.resolve()
        self.lock = threading.Lock()
        self.render_job: dict[str, Any] = {
            "state": "idle",  # idle | running | done | error
            "phase": "",
            "started_at": None,
            "finished_at": None,
            "result": None,
            "error": None,
        }

    def load_state_payload(self) -> dict[str, Any]:
        proj = self.project_dir
        cut_path = proj / "cut.mp4"
        if not cut_path.is_file():
            cut_path = proj / "input.mp4"
        video_info: dict[str, Any] = {"width": 1920, "height": 1080, "fps": 30.0, "duration": 10.0}
        video_rel = ""
        if cut_path.is_file():
            video_info = probe_video(cut_path)
            video_rel = cut_path.name

        sb_path = proj / "storyboard.json"
        if sb_path.is_file():
            storyboard = json.loads(sb_path.read_text(encoding="utf-8"))
        else:
            storyboard = _default_storyboard(proj, float(video_info["duration"]))

        sub_path = proj / "subtitles.json"
        subtitles = json.loads(sub_path.read_text(encoding="utf-8")) if sub_path.is_file() else []

        meta = storyboard.get("meta") or {}
        cw, ch, is_portrait = resolve_canvas_size(meta)
        topbar_h = int(meta.get("topbar_height", TOP_BAR_HEIGHT) or 0)
        face = load_project_face(proj, storyboard)
        aesthetics_catalog: dict[str, Any] = {
            "free_canvas": {"label": "自由原创画布", "tagline": "按文案与素材自由设计", "accent": "#E4E4E7"}
        }
        try:
            stage_payload, _ = prepare_storyboard_payload(
                storyboard,
                base_dir=proj,
                extract_stage_videos=True,
            )
            stage_payload.setdefault("meta", {})["base_uri"] = "/media/"
        except Exception:
            stage_payload = storyboard

        return {
            "project": proj.name,
            "project_dir": str(proj),
            "video_rel": video_rel,
            "video_probe": video_info,
            "duration": float(video_info["duration"]),
            "canvas": {
                "width": cw,
                "height": ch,
                "is_portrait": is_portrait,
                "aspect": "9:16" if is_portrait else "16:9",
                "topbar_height": topbar_h,
            },
            "face": face,
            "storyboard": storyboard,
            "stage_payload": stage_payload,
            "subtitles": subtitles,
            "catalog": {
                "effects": [],
                "sfx": SFX_CATALOG,
                "aesthetics": aesthetics_catalog,
                "bgm_styles": _BGM_STYLES,
            },
            "render_job": dict(self.render_job),
        }

    def save_storyboard(self, sb: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(sb, dict):
            raise ValueError("storyboard 必须是 JSON 对象")
        cleaned = json.loads(json.dumps(sb, ensure_ascii=False))
        meta = cleaned.get("meta")
        if isinstance(meta, dict):
            meta.pop("base_uri", None)

        sb_path = self.project_dir / "storyboard.json"
        with self.lock:
            if sb_path.is_file():
                first_bak = self.project_dir / "storyboard.orig.bak.json"
                if not first_bak.is_file():
                    shutil.copy2(sb_path, first_bak)
                shutil.copy2(sb_path, self.project_dir / "storyboard.studio.bak.json")
            sb_path.write_text(json.dumps(cleaned, ensure_ascii=False, indent=2), encoding="utf-8")

        plan_info: dict[str, Any] | None = None
        try:
            plan_info = build_storyboard_plan(self.project_dir, write=True)
        except Exception:
            plan_info = None

        return {
            "ok": True,
            "storyboard_path": str(sb_path),
            "plan_md_path": plan_info["plan_md_path"] if plan_info else None,
        }

    def build_stage_html(self) -> str:
        sb_path = self.project_dir / "storyboard.json"
        sb = json.loads(sb_path.read_text(encoding="utf-8")) if sb_path.is_file() else {}
        stage_path = _resolve_stage_html(self.project_dir, sb)
        raw_html = stage_path.read_text(encoding="utf-8")

        css_paths, js_paths = resolve_stage_plugins(self.project_dir, sb)
        inject_parts: list[str] = []
        for cp in css_paths:
            inject_parts.append(f"<style data-koubo-plugin='{cp.name}'>\n{cp.read_text(encoding='utf-8')}\n</style>")
        for jp in js_paths:
            inject_parts.append(f"<script data-koubo-plugin='{jp.name}'>\n{jp.read_text(encoding='utf-8')}\n</script>")

        if inject_parts:
            block = "\n".join(inject_parts) + "\n</body>"
            if "</body>" in raw_html:
                raw_html = raw_html.replace("</body>", block, 1)
            else:
                raw_html += "\n" + block
        return raw_html

    def start_render_job(
        self,
        *,
        with_draft: bool = True,
        draft_name: str | None = None,
        with_verify: bool = True,
    ) -> dict[str, Any]:
        with self.lock:
            if self.render_job["state"] == "running":
                return {"ok": False, "error": "已有导出任务正在执行，请稍候完成后再试。", "render_job": dict(self.render_job)}
            self.render_job = {
                "state": "running",
                "phase": "正在渲染成片与三路独立音轨...",
                "started_at": time.time(),
                "finished_at": None,
                "result": None,
                "error": None,
            }

        def _worker() -> None:
            try:
                res = render_final_video(self.project_dir, use_cache=True)
                out: dict[str, Any] = {
                    "final_mp4": res["output_path"],
                    "stage_clean_mp4": res["stage_clean_path"],
                    "stems": res.get("stems") or {},
                    "elapsed_sec": res["elapsed_sec"],
                }
                if with_draft:
                    with self.lock:
                        self.render_job["phase"] = "正在同步导出剪映独立多轨草稿..."
                    d_res = export_jianying_draft(self.project_dir, draft_name=draft_name, copy_to_jianying=True)
                    out["draft_name"] = d_res["draft_name"]
                    out["jianying_draft_dir"] = d_res.get("jianying_draft_dir")
                    out["local_draft_dir"] = d_res.get("local_draft_dir")
                if with_verify:
                    with self.lock:
                        self.render_job["phase"] = "正在执行 8 维 QA 自动验收与审片接触表..."
                    qa_res = run_qa_audit(self.project_dir, mode="full", strict=False)
                    cs_res = generate_contact_sheet(self.project_dir, from_final=True)
                    out["qa_status"] = qa_res["status"]
                    out["qa_score"] = qa_res["score"]
                    out["qa_report_path"] = qa_res["report_path"]
                    out["contact_sheet_html"] = cs_res["contact_sheet_html"]

                with self.lock:
                    self.render_job["state"] = "done"
                    self.render_job["phase"] = "导出完成"
                    self.render_job["finished_at"] = time.time()
                    self.render_job["result"] = out
            except Exception as exc:
                with self.lock:
                    self.render_job["state"] = "error"
                    self.render_job["phase"] = "导出失败"
                    self.render_job["finished_at"] = time.time()
                    self.render_job["error"] = str(exc)

        th = threading.Thread(target=_worker, daemon=True)
        th.start()
        return {"ok": True, "render_job": dict(self.render_job)}


def _make_handler(state: _StudioState) -> type[BaseHTTPRequestHandler]:
    class StudioHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            return

        def _send_bytes(
            self,
            data: bytes,
            content_type: str,
            status: int = 200,
            extra_headers: dict[str, str] | None = None,
        ) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            if extra_headers:
                for k, v in extra_headers.items():
                    self.send_header(k, v)
            self.end_headers()
            self.wfile.write(data)

        def _send_json(self, obj: Any, status: int = 200) -> None:
            raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self._send_bytes(raw, "application/json; charset=utf-8", status=status)

        def _read_json_body(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length") or "0")
            if length <= 0 or length > 20 * 1024 * 1024:
                return {}
            body = self.rfile.read(length)
            return json.loads(body.decode("utf-8"))

        def _serve_media_file(self, file_path: Path) -> None:
            size = file_path.stat().st_size
            ctype, _ = mimetypes.guess_type(str(file_path))
            if not ctype:
                ctype = "application/octet-stream"
            range_hdr = self.headers.get("Range")
            if range_hdr:
                m = _RANGE_RE.match(range_hdr.strip())
                if m:
                    s_raw, e_raw = m.groups()
                    start = int(s_raw) if s_raw else 0
                    end = int(e_raw) if e_raw else size - 1
                    start = max(0, min(start, size - 1))
                    end = max(start, min(end, size - 1))
                    chunk_len = end - start + 1
                    self.send_response(HTTPStatus.PARTIAL_CONTENT)
                    self.send_header("Content-Type", ctype)
                    self.send_header("Accept-Ranges", "bytes")
                    self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
                    self.send_header("Content-Length", str(chunk_len))
                    self.end_headers()
                    with open(file_path, "rb") as f:
                        f.seek(start)
                        remain = chunk_len
                        while remain > 0:
                            buf = f.read(min(65536, remain))
                            if not buf:
                                break
                            self.wfile.write(buf)
                            remain -= len(buf)
                    return

            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", ctype)
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(size))
            self.end_headers()
            with open(file_path, "rb") as f:
                shutil.copyfileobj(f, self.wfile, length=65536)

        def do_GET(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlsplit(self.path)
            path = parsed.path

            if path in ("/", "/index.html"):
                if not STUDIO_HTML_PATH.is_file():
                    self._send_bytes(b"Missing templates/studio.html", "text/plain; charset=utf-8", status=500)
                    return
                self._send_bytes(STUDIO_HTML_PATH.read_bytes(), "text/html; charset=utf-8")
                return

            if path == "/stage":
                try:
                    html_str = state.build_stage_html()
                    self._send_bytes(html_str.encode("utf-8"), "text/html; charset=utf-8")
                except Exception as exc:
                    self._send_bytes(str(exc).encode("utf-8"), "text/plain; charset=utf-8", status=500)
                return

            if path == "/api/state":
                try:
                    self._send_json(state.load_state_payload())
                except Exception as exc:
                    self._send_json({"ok": False, "error": str(exc)}, status=500)
                return

            if path == "/api/render/status":
                with state.lock:
                    self._send_json({"ok": True, "render_job": dict(state.render_job)})
                return

            if path.startswith("/media/"):
                rel = path[len("/media/") :]
                target = _safe_project_file(state.project_dir, rel)
                if target is None:
                    self._send_bytes(b"Not Found", "text/plain; charset=utf-8", status=404)
                    return
                self._serve_media_file(target)
                return

            self._send_bytes(b"Not Found", "text/plain; charset=utf-8", status=404)

        def do_POST(self) -> None:  # noqa: N802
            parsed = urllib.parse.urlsplit(self.path)
            path = parsed.path

            if path == "/api/save":
                try:
                    body = self._read_json_body()
                    sb = body.get("storyboard", body)
                    res = state.save_storyboard(sb)
                    self._send_json(res)
                except Exception as exc:
                    self._send_json({"ok": False, "error": str(exc)}, status=400)
                return

            if path == "/api/still":
                try:
                    body = self._read_json_body()
                    t_val = float(body.get("t", 0.0))
                    if isinstance(body.get("storyboard"), dict):
                        state.save_storyboard(body["storyboard"])
                    saved = export_stills(state.project_dir, [t_val], use_cache=False)
                    rel = saved[0].resolve().relative_to(state.project_dir).as_posix()
                    self._send_json({"ok": True, "still_path": str(saved[0]), "still_url": f"/media/{rel}?ts={int(time.time()*1000)}"})
                except Exception as exc:
                    self._send_json({"ok": False, "error": str(exc)}, status=500)
                return

            if path == "/api/render":
                try:
                    body = self._read_json_body()
                    if isinstance(body.get("storyboard"), dict):
                        state.save_storyboard(body["storyboard"])
                    res = state.start_render_job(
                        with_draft=bool(body.get("with_draft", True)),
                        draft_name=body.get("draft_name"),
                        with_verify=bool(body.get("with_verify", True)),
                    )
                    self._send_json(res, status=200 if res.get("ok") else 409)
                except Exception as exc:
                    self._send_json({"ok": False, "error": str(exc)}, status=500)
                return

            self._send_json({"ok": False, "error": "Unknown endpoint"}, status=404)

    return StudioHandler


def create_studio_server(
    project_dir: str | Path,
    *,
    host: str = "127.0.0.1",
    port: int = 8765,
) -> tuple[ThreadingHTTPServer, str]:
    """创建本地工作台 HTTP 服务（port=0 或指定端口占用时自动挑选可用空闲端口）。"""
    proj = Path(project_dir).resolve()
    if not proj.is_dir():
        raise FileNotFoundError(f"找不到项目目录: {proj}")
    state = _StudioState(proj)
    handler_cls = _make_handler(state)

    try:
        server = ThreadingHTTPServer((host, port), handler_cls)
    except OSError:
        server = ThreadingHTTPServer((host, 0), handler_cls)
    actual_port = server.server_address[1]
    url = f"http://{host}:{actual_port}/"
    return server, url


def run_studio_server(
    project_dir: str | Path,
    *,
    host: str = "127.0.0.1",
    port: int = 8765,
    open_browser: bool = True,
) -> None:
    """启动本地可视化微调工作台并阻塞监听，按 Ctrl+C 安全退出。"""
    server, url = create_studio_server(project_dir, host=host, port=port)
    print(f"[studio] 本地可视化微调工作台已启动: {url}")
    print(f"         项目目录: {Path(project_dir).resolve()}")
    print("         支持实时微调字幕位置/字号/错别字、元素缩放、动效时长、人像构图、配色，并一键导出成片+分轨音轨+剪映草稿。")
    print("         按 Ctrl+C 结束工作台服务。")
    if open_browser:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[studio] 工作台服务已安全停止。")
    finally:
        server.server_close()
