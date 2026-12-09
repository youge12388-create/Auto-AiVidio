"""云端 GPU 3D 光追渲染调度与项目集成模块（Colab CLI 首选，预留 SSH 4090 扩展接口）。

核心能力：
1. 自动识别本机 `colab` CLI 与代理端口（解决 Windows 下直连 Google 偶发 SSL 断流），内置 3 次网络重试；
2. 铁律级算力防泄漏：`finally` 强制自动关机释放云端 GPU，绝不白烧额度（除非显式 `--keep-session`）；
3. 云端按需 10 秒拉起免安装 Blender 4.2 LTS + 思源黑体（Noto Sans CJK）中文字库；
4. 严格对齐 `auto-viedio` 双硬停闸口：
   - `preview_cloud3d_shot`：仅渲 3 个关键帧（起/中/终）拼图审片（低成本几十秒验材质与构图）；
   - `render_cloud3d_shot`：内置审批门禁，仅在预览通过并显式 `approved=True` 后渲染整段动画，云端 FFmpeg 封装高清 MP4（或透明通道 ProRes 4444 MOV）后回传并自动归档至 `projects/<name>/assets/own/`。
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import socket
import subprocess
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .cloud3d_presets import (
    CLOUD3D_PRESETS,
    build_remote_blender_scene_script,
    build_remote_hud_builder_script,
    list_cloud3d_presets,
    merge_preset_spec,
)
from .config import resolve_canvas_size

BLENDER_VERSION = "4.2.0"
BLENDER_DOWNLOAD_URL = (
    "https://download.blender.org/release/Blender4.2/blender-4.2.0-linux-x64.tar.xz"
)

TRANSIENT_NET_MARKERS = (
    "SSLEOFError",
    "UNEXPECTED_EOF_WHILE_READING",
    "ConnectionAbortedError",
    "RemoteDisconnected",
    "ConnectionResetError",
    "Max retries exceeded",
)


@dataclass
class Cloud3DConfig:
    backend: str = "colab"  # "colab" | "ssh"
    gpu: str = "T4"  # "T4" | "L4" | "A100" | "H100"
    session_name: str = "koubo_blender3d"
    colab_bin: str = ""
    proxy_url: str = ""
    keep_session: bool = False
    clear_orphans: bool = False
    # 预留给后续自租 RTX 4090/A100 云主机的 SSH 扩展参数
    ssh_host: str = ""
    ssh_port: int = 22
    ssh_user: str = "root"
    ssh_key: str = ""
    extra_env: dict[str, str] = field(default_factory=dict)


def resolve_colab_binary(explicit: str = "") -> str:
    """定位本机 google-colab-cli 可执行文件路径。"""
    candidates: list[str] = []
    if explicit:
        candidates.append(explicit)
    env_bin = os.environ.get("KOUBO_COLAB_BIN", "").strip()
    if env_bin:
        candidates.append(env_bin)
    which_bin = shutil.which("colab")
    if which_bin:
        candidates.append(which_bin)
    home = Path.home()
    candidates.extend(
        [
            str(home / ".local" / "bin" / ("colab.exe" if os.name == "nt" else "colab")),
            str(home / ".local" / "bin" / "colab"),
        ]
    )
    for c in candidates:
        if c and Path(c).is_file():
            return str(Path(c))
    return ""


def _tcp_port_open(host: str, port: int, timeout: float = 0.35) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def detect_local_proxy(explicit: str = "") -> str:
    """自动识别可用本机代理，优先环境变量，其次探测 Windows 注册表常见本地代理端口。"""
    if explicit:
        return explicit.strip()
    for env_key in ("KOUBO_COLAB_PROXY", "HTTPS_PROXY", "https_proxy", "HTTP_PROXY", "http_proxy"):
        val = os.environ.get(env_key, "").strip()
        if val:
            return val

    if os.name == "nt":
        try:
            import winreg  # type: ignore

            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Internet Settings",
            ) as key:
                val, _ = winreg.QueryValueEx(key, "ProxyServer")
                raw = str(val).strip()
                if raw:
                    # 处理 "127.0.0.1:7897" 或 "http=127.0.0.1:7897;https=127.0.0.1:7897"
                    target = raw
                    if "=" in raw:
                        parts = dict(p.split("=", 1) for p in raw.split(";") if "=" in p)
                        target = parts.get("https") or parts.get("http") or ""
                    target = target.replace("http://", "").replace("https://", "").strip()
                    if ":" in target:
                        host, port_s = target.rsplit(":", 1)
                        if port_s.isdigit() and _tcp_port_open(host, int(port_s)):
                            return f"http://{host}:{port_s}"
        except Exception:
            pass
    return ""


def build_colab_env(cfg: Cloud3DConfig) -> dict[str, str]:
    env = dict(os.environ)
    proxy = detect_local_proxy(cfg.proxy_url)
    if proxy:
        env["HTTP_PROXY"] = proxy
        env["HTTPS_PROXY"] = proxy
    env.update(cfg.extra_env)
    return env


def run_colab_cmd(
    args: list[str],
    cfg: Cloud3DConfig,
    *,
    timeout: int = 180,
    retries: int = 3,
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    """带偶发网络/SSL 抖动自动重试的 Colab CLI 调用封装。"""
    colab_bin = resolve_colab_binary(cfg.colab_bin)
    if not colab_bin:
        raise FileNotFoundError(
            "未检测到 `google-colab-cli`（colab 可执行文件）。"
            "请先安装 `uv tool install google-colab-cli` 并完成一次 Google 授权。"
        )
    env = build_colab_env(cfg)
    cmd = [colab_bin, *args]
    last_res: subprocess.CompletedProcess[str] | None = None

    for attempt in range(1, max(1, retries) + 1):
        try:
            res = subprocess.run(
                cmd,
                env=env,
                text=True,
                encoding="utf-8",
                errors="replace",
                capture_output=True,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired as exc:
            out_s = (exc.stdout.decode("utf-8", "replace") if isinstance(exc.stdout, bytes) else (exc.stdout or ""))
            err_s = (exc.stderr.decode("utf-8", "replace") if isinstance(exc.stderr, bytes) else (exc.stderr or ""))
            last_res = subprocess.CompletedProcess(cmd, 124, stdout=out_s, stderr=f"Timeout after {timeout}s\n{err_s}")
            if attempt < retries:
                time.sleep(2.0 * attempt)
                continue
            break
        last_res = res
        if res.returncode == 0:
            return res
        combined = (res.stdout or "") + "\n" + (res.stderr or "")
        is_transient = any(m in combined for m in TRANSIENT_NET_MARKERS)
        if is_transient and attempt < retries:
            time.sleep(1.5 * attempt)
            continue
        break

    assert last_res is not None
    if check and last_res.returncode != 0:
        msg = (last_res.stderr or last_res.stdout or "").strip()
        raise RuntimeError(f"Colab 命令执行失败 (exit={last_res.returncode}): {' '.join(args)}\n{msg[-1200:]}")
    return last_res


def get_cloud3d_status(cfg: Cloud3DConfig | None = None) -> dict[str, Any]:
    """探测本机 Colab CLI、代理、算力余额与活跃 GPU 会话状态。"""
    c = cfg or Cloud3DConfig()
    colab_bin = resolve_colab_binary(c.colab_bin)
    proxy = detect_local_proxy(c.proxy_url)
    status: dict[str, Any] = {
        "backend": c.backend,
        "colab_bin": colab_bin or None,
        "installed": bool(colab_bin),
        "proxy_detected": proxy or None,
        "presets": list_cloud3d_presets(),
        "usage": None,
        "sessions": [],
        "error": None,
    }
    if not colab_bin:
        status["error"] = "colab CLI 未安装"
        return status

    try:
        u_res = run_colab_cmd(["usage"], c, timeout=30, retries=2, check=False)
        if u_res.returncode == 0:
            status["usage"] = u_res.stdout.strip()
        s_res = run_colab_cmd(["sessions"], c, timeout=30, retries=2, check=False)
        if s_res.returncode == 0:
            lines = [ln.strip() for ln in s_res.stdout.splitlines() if ln.strip()]
            status["sessions"] = [ln for ln in lines if not ln.startswith("[colab] No active")]
        else:
            status["error"] = (s_res.stderr or s_res.stdout).strip()[-400:]
    except Exception as exc:
        status["error"] = str(exc)
    return status


def stop_all_colab_sessions(cfg: Cloud3DConfig | None = None) -> dict[str, Any]:
    """安全停止所有活跃 Colab 会话（按 endpoint 逐个清理兜底，防 --all 遇抖动遗漏）。"""
    c = cfg or Cloud3DConfig()
    res = run_colab_cmd(["sessions"], c, timeout=30, retries=3, check=False)
    stopped: list[str] = []
    if res.returncode == 0:
        for line in res.stdout.splitlines():
            ln = line.strip()
            if not ln or ln.startswith("[colab]"):
                continue
            # 格式如: "[?] gpu-t4-s-... | Hardware: T4 ..." 或 "blender3d | ..."
            head = ln.split("|", 1)[0].strip()
            if head.startswith("[?]"):
                head = head[3:].strip()
            if head:
                r_stop = run_colab_cmd(["stop", "-s", head], c, timeout=30, retries=2, check=False)
                if r_stop.returncode == 0:
                    stopped.append(head)
    if not stopped:
        run_colab_cmd(["stop", "--all"], c, timeout=30, retries=2, check=False)
    return {"stopped": stopped}


def _build_remote_bootstrap_script(install_cjk_fonts: bool = True) -> str:
    return f'''import os
import subprocess
import sys

def run(cmd, check=True):
    res = subprocess.run(cmd, shell=True, text=True, capture_output=True)
    if res.stdout:
        print(res.stdout[-1500:], flush=True)
    if res.stderr and res.returncode != 0:
        print(res.stderr[-1000:], file=sys.stderr, flush=True)
    if check and res.returncode != 0:
        raise RuntimeError(f"Command failed ({{res.returncode}}): {{cmd}}")
    return res

run("nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv")

blender_dir = "/content/blender"
blender_bin = os.path.join(blender_dir, "blender")
if not os.path.exists(blender_bin):
    tar_path = "/content/blender-{BLENDER_VERSION}-linux-x64.tar.xz"
    run("curl -L --fail --retry 3 -sS -o " + tar_path + " {BLENDER_DOWNLOAD_URL}")
    os.makedirs(blender_dir, exist_ok=True)
    run("tar -xf " + tar_path + " -C " + blender_dir + " --strip-components=1")
    os.remove(tar_path)

ldd = run(f"ldd {{blender_bin}} | grep 'not found' || true", check=False)
need_libs = bool(ldd.stdout.strip())

need_cjk = {str(bool(install_cjk_fonts))}
cjk_paths = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/noto-cjk/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
]
has_cjk = any(os.path.exists(p) for p in cjk_paths)

pkgs = []
if need_libs:
    pkgs.extend(["libxi6", "libxxf86vm1", "libxfixes3", "libxrender1", "libgl1", "libxkbcommon0", "libsm6", "libegl1"])
if need_cjk and not has_cjk:
    pkgs.append("fonts-noto-cjk")

if pkgs:
    print("[BOOTSTRAP] Installing apt packages:", " ".join(pkgs), flush=True)
    run("DEBIAN_FRONTEND=noninteractive apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq " + " ".join(pkgs))

run(f"{{blender_bin}} --version | head -n 1")
print("[BOOTSTRAP_OK]", flush=True)
'''


def _build_remote_driver_script(mode: str, fps: int, transparent: bool, shot_name: str, scene_script_remote: str) -> str:
    """在云端串联：生成 2K 中文 HUD 贴图 -> Blender Cycles 渲染 -> 拼预览图或 FFmpeg 打包成视频。"""
    return f'''import glob
import json
import os
import subprocess
import sys
import time
from PIL import Image, ImageDraw, ImageFont

mode = {mode!r}
fps = {int(fps)}
transparent = {bool(transparent)}
shot_name = {shot_name!r}
scene_script_remote = {scene_script_remote!r}

t0 = time.time()
if os.path.exists("/content/hud_builder.py"):
    r_hud = subprocess.run([sys.executable, "/content/hud_builder.py", "/content/job_spec.json"], text=True, capture_output=True)
    print(r_hud.stdout, flush=True)
    if r_hud.returncode != 0:
        print(r_hud.stderr, file=sys.stderr, flush=True)
        raise RuntimeError("HUD generation failed")

out_dir = "/content/render_frames"
if os.path.exists(out_dir):
    for p in glob.glob(os.path.join(out_dir, "*.png")):
        os.remove(p)
os.makedirs(out_dir, exist_ok=True)

cmd = ["/content/blender/blender", "-b", "--python", scene_script_remote, "--", "/content/job_spec.json"]
print("[BLENDER_RUN]", " ".join(cmd), flush=True)
proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
tail_lines = []
assert proc.stdout is not None
for line in proc.stdout:
    s = line.rstrip()
    tail_lines.append(s)
    if len(tail_lines) > 80:
        tail_lines.pop(0)
    if any(k in s for k in ("[CYCLES]", "[FRAME]", "Saved:", "[RENDER_COMPLETE]", "Error:", "Traceback")):
        print(s, flush=True)
rc = proc.wait()
if rc != 0:
    print("\\n".join(tail_lines[-40:]), file=sys.stderr, flush=True)
    raise RuntimeError(f"Blender render failed ({{rc}})")

frames = sorted(glob.glob(os.path.join(out_dir, "frame_*.png")))
if not frames:
    raise RuntimeError("No rendered PNG frames found in " + out_dir)

if mode == "preview":
    # 合成横向三联预览审片接触表 + 复制中帧作为高清 hero 单帧
    imgs = [Image.open(p).convert("RGBA") for p in frames]
    # 透明模式铺深灰棋盘格底便于审片看清 Alpha 边缘
    if transparent:
        checked = []
        for im in imgs:
            bg = Image.new("RGBA", im.size, (26, 30, 38, 255))
            d = ImageDraw.Draw(bg)
            step = 32
            for y in range(0, im.height, step):
                for x in range(0, im.width, step):
                    if ((x // step) + (y // step)) % 2 == 0:
                        d.rectangle([x, y, x + step - 1, y + step - 1], fill=(38, 44, 54, 255))
            bg.alpha_composite(im)
            checked.append(bg.convert("RGB"))
        rgb_imgs = checked
    else:
        rgb_imgs = [im.convert("RGB") for im in imgs]

    n = len(rgb_imgs)
    tile_w = 640 if rgb_imgs[0].width >= rgb_imgs[0].height else 360
    tile_h = int(round(tile_w * rgb_imgs[0].height / rgb_imgs[0].width))
    pad = 24
    header_h = 64
    sheet_w = pad + n * (tile_w + pad)
    sheet_h = header_h + tile_h + pad + 42
    sheet = Image.new("RGB", (sheet_w, sheet_h), (14, 17, 23))
    draw = ImageDraw.Draw(sheet)

    font_path = next((p for p in (
        "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    ) if os.path.exists(p)), None)
    f_hdr = ImageFont.truetype(font_path, 24) if font_path else ImageFont.load_default()
    f_lbl = ImageFont.truetype(font_path, 18) if font_path else ImageFont.load_default()

    draw.text((pad, 18), f"Cloud 3D Preview | Shot: {{shot_name}} | Frames: {{n}} | Alpha: {{transparent}}", fill=(242, 224, 182), font=f_hdr)
    for idx, (fp, im) in enumerate(zip(frames, rgb_imgs)):
        resized = im.resize((tile_w, tile_h), Image.Resampling.LANCZOS)
        x = pad + idx * (tile_w + pad)
        y = header_h
        sheet.paste(resized, (x, y))
        draw.rectangle([x, y, x + tile_w - 1, y + tile_h - 1], outline=(90, 104, 128), width=2)
        fname = os.path.basename(fp)
        draw.text((x + 8, y + tile_h + 10), f"#{{idx + 1}}  {{fname}}", fill=(195, 208, 226), font=f_lbl)

    sheet.save("/content/cloud3d_preview_sheet.jpg", quality=92)
    hero_src = frames[len(frames) // 2]
    Image.open(hero_src).save("/content/cloud3d_preview_hero.png")
    print(f"[PREVIEW_READY] frames={{n}} elapsed={{time.time()-t0:.1f}}s", flush=True)
else:
    if transparent:
        out_vid = "/content/cloud3d_output_alpha.mov"
        ff_cmd = [
            "ffmpeg", "-y", "-v", "error",
            "-framerate", str(fps),
            "-i", os.path.join(out_dir, "frame_%04d.png"),
            "-c:v", "prores_ks", "-profile:v", "4444",
            "-pix_fmt", "yuva444p10le",
            out_vid,
        ]
    else:
        out_vid = "/content/cloud3d_output.mp4"
        ff_cmd = [
            "ffmpeg", "-y", "-v", "error",
            "-framerate", str(fps),
            "-i", os.path.join(out_dir, "frame_%04d.png"),
            "-c:v", "libx264", "-preset", "slow", "-crf", "16",
            "-pix_fmt", "yuv420p", "-movflags", "+faststart",
            out_vid,
        ]
    print("[FFMPEG_PACK]", " ".join(ff_cmd), flush=True)
    subprocess.run(ff_cmd, check=True)
    size_mb = os.path.getsize(out_vid) / (1024 * 1024)
    print(f"[VIDEO_READY] path={{out_vid}} size={{size_mb:.2f}}MB frames={{len(frames)}} elapsed={{time.time()-t0:.1f}}s", flush=True)
'''


class ColabGPUContext:
    """安全管理 Colab GPU 会话生命周期，退出时默认强制关机防白烧算力。"""

    def __init__(self, cfg: Cloud3DConfig):
        self.cfg = cfg
        self.created_here = False
        self.active = False

    def __enter__(self) -> "ColabGPUContext":
        if self.cfg.backend != "colab":
            raise NotImplementedError(
                f"当前后端 '{self.cfg.backend}' 仅预留接口。如需接入自租 RTX 4090 SSH 主机，可按此协议补齐 SSH 执行器。"
            )
        def _try_attach_existing() -> bool:
            st0 = run_colab_cmd(["status", "-s", self.cfg.session_name], self.cfg, timeout=30, retries=2, check=False)
            return st0.returncode == 0 and "not found" not in (st0.stdout + st0.stderr).lower()

        if _try_attach_existing():
            self.active = True
            return self

        res = run_colab_cmd(
            ["new", "-s", self.cfg.session_name, "--gpu", self.cfg.gpu],
            self.cfg,
            timeout=120,
            retries=1,
            check=False,
        )
        if res.returncode != 0 and _try_attach_existing():
            self.created_here = True
            self.active = True
            return self
        if res.returncode != 0 and self.cfg.clear_orphans:
            stop_all_colab_sessions(self.cfg)
            time.sleep(8.0)
            res = run_colab_cmd(
                ["new", "-s", self.cfg.session_name, "--gpu", self.cfg.gpu],
                self.cfg,
                timeout=120,
                retries=1,
                check=False,
            )
            if res.returncode != 0 and _try_attach_existing():
                self.created_here = True
                self.active = True
                return self
        if res.returncode != 0:
            err_text = (res.stderr or res.stdout).strip()
            raise RuntimeError(
                f"无法申请 Colab {self.cfg.gpu} GPU 会话 '{self.cfg.session_name}'。"
                f"若旧会话占坑，可先执行 `make_video.py cloud3d stop` 或加 `--clear-orphans`。\n{err_text[-800:]}"
            )
        self.created_here = True
        self.active = True
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        if self.active and not self.cfg.keep_session:
            try:
                run_colab_cmd(["stop", "-s", self.cfg.session_name], self.cfg, timeout=45, retries=2, check=False)
            finally:
                self.active = False


def run_remote_python_task(
    script_path: Path,
    cfg: Cloud3DConfig,
    *,
    uploads: list[tuple[Path, str]] | None = None,
    downloads: list[tuple[str, Path]] | None = None,
    exec_timeout: int = 360,
) -> dict[str, Any]:
    """通用云端 GPU Python 任务调度口（可复用于 Blender 光追、高精度人物抠像等 GPU 视觉任务）。"""
    with ColabGPUContext(cfg):
        for local_p, remote_p in uploads or []:
            run_colab_cmd(
                ["upload", "-s", cfg.session_name, str(local_p), remote_p],
                cfg,
                timeout=120,
                retries=3,
            )
        exec_res = run_colab_cmd(
            ["exec", "-s", cfg.session_name, "--timeout", str(exec_timeout), "-f", str(script_path)],
            cfg,
            timeout=exec_timeout + 60,
            retries=1,
        )
        for remote_p, local_p in downloads or []:
            local_p.parent.mkdir(parents=True, exist_ok=True)
            run_colab_cmd(
                ["download", "-s", cfg.session_name, remote_p, str(local_p)],
                cfg,
                timeout=180,
                retries=3,
            )
    return {
        "stdout": exec_res.stdout,
        "stderr": exec_res.stderr,
        "session_kept": bool(cfg.keep_session),
    }


def _spec_fingerprint(payload: dict[str, Any]) -> str:
    clean = {k: v for k, v in payload.items() if k not in ("frames", "out_dir")}
    raw = json.dumps(clean, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def _load_json(path: Path) -> dict[str, Any]:
    if path.is_file():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def _save_json(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _prepare_job_spec(
    *,
    preset_id: str | None,
    custom_script: Path | None,
    user_spec: dict[str, Any] | None,
    aspect: str,
    width: int | None,
    height: int | None,
    fps: int,
    duration: float | None,
    samples: int,
    transparent: bool,
) -> dict[str, Any]:
    if not preset_id and not custom_script:
        preset_id = "obsidian_crystal_hud"

    if preset_id:
        spec = merge_preset_spec(preset_id, user_spec)
        default_dur = float(CLOUD3D_PRESETS[preset_id]["default_duration"])
    else:
        spec = dict(user_spec or {})
        spec["preset_id"] = "custom"
        default_dur = 3.0

    w_res, h_res, _ = resolve_canvas_size({"aspect": aspect, "width": width, "height": height})
    spec["width"] = int(w_res)
    spec["height"] = int(h_res)
    spec["fps"] = int(fps)
    spec["duration"] = float(duration if duration is not None else default_dur)
    spec["samples"] = int(samples)
    spec["transparent"] = bool(transparent)
    spec["out_dir"] = "/content/render_frames"
    return spec


def preview_cloud3d_shot(
    project_dir: Path,
    *,
    shot_name: str = "hero01",
    preset_id: str | None = "obsidian_crystal_hud",
    custom_script: Path | None = None,
    user_spec: dict[str, Any] | None = None,
    aspect: str = "16:9",
    width: int | None = None,
    height: int | None = None,
    fps: int = 24,
    duration: float | None = None,
    samples: int = 64,
    transparent: bool = False,
    preview_frames: list[int] | None = None,
    cfg: Cloud3DConfig | None = None,
) -> dict[str, Any]:
    """在云端 GPU 渲染 3 关键帧预览拼图并下载到本地，作为整段动画渲染前的审片依据。"""
    proj = Path(project_dir).resolve()
    proj.mkdir(parents=True, exist_ok=True)
    out_dir = proj / "output"
    out_dir.mkdir(parents=True, exist_ok=True)
    c = cfg or Cloud3DConfig()

    spec = _prepare_job_spec(
        preset_id=preset_id,
        custom_script=custom_script,
        user_spec=user_spec,
        aspect=aspect,
        width=width,
        height=height,
        fps=fps,
        duration=duration,
        samples=samples,
        transparent=transparent,
    )
    total_frames = max(2, int(round(spec["fps"] * spec["duration"])))
    if preview_frames:
        frames = [max(1, min(total_frames, int(f))) for f in preview_frames]
    else:
        frames = sorted({1, max(1, total_frames // 2), total_frames})
    spec["frames"] = frames

    preview_sheet_local = out_dir / f"cloud3d_{shot_name}_preview.jpg"
    preview_hero_local = out_dir / f"cloud3d_{shot_name}_hero.png"
    spec_fp = _spec_fingerprint(spec)

    with tempfile.TemporaryDirectory(prefix="koubo_cloud3d_") as tmp:
        tmp_dir = Path(tmp)
        bootstrap_py = tmp_dir / "bootstrap.py"
        spec_json = tmp_dir / "job_spec.json"
        hud_py = tmp_dir / "hud_builder.py"
        scene_py = tmp_dir / "scene_render.py"
        driver_py = tmp_dir / "driver.py"

        bootstrap_py.write_text(_build_remote_bootstrap_script(install_cjk_fonts=True), encoding="utf-8")
        spec_json.write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8")
        hud_py.write_text(build_remote_hud_builder_script(), encoding="utf-8")
        if custom_script is not None:
            scene_py.write_text(Path(custom_script).read_text(encoding="utf-8"), encoding="utf-8")
        else:
            scene_py.write_text(build_remote_blender_scene_script(), encoding="utf-8")
        driver_py.write_text(
            _build_remote_driver_script("preview", spec["fps"], spec["transparent"], shot_name, "/content/scene_render.py"),
            encoding="utf-8",
        )

        with ColabGPUContext(c):
            run_colab_cmd(["exec", "-s", c.session_name, "--timeout", "300", "-f", str(bootstrap_py)], c, timeout=360, retries=1)
            for local_p, remote_p in [
                (spec_json, "/content/job_spec.json"),
                (hud_py, "/content/hud_builder.py"),
                (scene_py, "/content/scene_render.py"),
            ]:
                run_colab_cmd(["upload", "-s", c.session_name, str(local_p), remote_p], c, timeout=90, retries=3)
            run_colab_cmd(["exec", "-s", c.session_name, "--timeout", "360", "-f", str(driver_py)], c, timeout=420, retries=1)
            run_colab_cmd(["download", "-s", c.session_name, "/content/cloud3d_preview_sheet.jpg", str(preview_sheet_local)], c, timeout=120, retries=3)
            run_colab_cmd(["download", "-s", c.session_name, "/content/cloud3d_preview_hero.png", str(preview_hero_local)], c, timeout=120, retries=3)

    state_path = proj / "cloud3d_state.json"
    state = _load_json(state_path)
    shots = state.setdefault("shots", {})
    shots[shot_name] = {
        "shot_name": shot_name,
        "preset_id": spec["preset_id"],
        "spec_fingerprint": spec_fp,
        "preview_sheet": str(preview_sheet_local),
        "preview_hero": str(preview_hero_local),
        "frames": frames,
        "width": spec["width"],
        "height": spec["height"],
        "fps": spec["fps"],
        "duration": spec["duration"],
        "transparent": spec["transparent"],
        "previewed_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    _save_json(state_path, state)

    return {
        "shot_name": shot_name,
        "preview_sheet": str(preview_sheet_local),
        "preview_hero": str(preview_hero_local),
        "frames": frames,
        "spec_fingerprint": spec_fp,
        "session_kept": bool(c.keep_session),
    }


def render_cloud3d_shot(
    project_dir: Path,
    *,
    shot_name: str = "hero01",
    preset_id: str | None = "obsidian_crystal_hud",
    custom_script: Path | None = None,
    user_spec: dict[str, Any] | None = None,
    aspect: str = "16:9",
    width: int | None = None,
    height: int | None = None,
    fps: int = 24,
    duration: float | None = None,
    samples: int = 64,
    transparent: bool = False,
    approved: bool = False,
    skip_gate: bool = False,
    cfg: Cloud3DConfig | None = None,
) -> dict[str, Any]:
    """整段动画云端渲染（含前置预览与人工审批硬门禁），成片自动归档至 projects/<name>/assets/own/。"""
    proj = Path(project_dir).resolve()
    state_path = proj / "cloud3d_state.json"
    state = _load_json(state_path)
    shot_state = (state.get("shots") or {}).get(shot_name)

    if not skip_gate:
        if not shot_state or not Path(str(shot_state.get("preview_sheet", ""))).is_file():
            raise RuntimeError(
                f"[硬停门禁拦截] 镜头 '{shot_name}' 尚未生成预览拼图。"
                f"请先运行 `make_video.py cloud3d preview {proj.name} --shot {shot_name}` 审片后再渲染整段动画。"
            )
        if not approved:
            raise RuntimeError(
                f"[硬停门禁拦截] 镜头 '{shot_name}' 预览图已生成 ({shot_state['preview_sheet']})，"
                "必须展示给用户验收并在获批后附加 `--approved` 才允许执行整段云端渲染！"
            )

    c = cfg or Cloud3DConfig()
    spec = _prepare_job_spec(
        preset_id=preset_id,
        custom_script=custom_script,
        user_spec=user_spec,
        aspect=aspect,
        width=width,
        height=height,
        fps=fps,
        duration=duration,
        samples=samples,
        transparent=transparent,
    )
    spec["frames"] = None  # full animation sequence

    own_dir = proj / "assets" / "own"
    own_dir.mkdir(parents=True, exist_ok=True)
    if transparent:
        remote_vid = "/content/cloud3d_output_alpha.mov"
        local_vid = own_dir / f"cloud3d_{shot_name}_alpha.mov"
    else:
        remote_vid = "/content/cloud3d_output.mp4"
        local_vid = own_dir / f"cloud3d_{shot_name}.mp4"

    with tempfile.TemporaryDirectory(prefix="koubo_cloud3d_") as tmp:
        tmp_dir = Path(tmp)
        bootstrap_py = tmp_dir / "bootstrap.py"
        spec_json = tmp_dir / "job_spec.json"
        hud_py = tmp_dir / "hud_builder.py"
        scene_py = tmp_dir / "scene_render.py"
        driver_py = tmp_dir / "driver.py"

        bootstrap_py.write_text(_build_remote_bootstrap_script(install_cjk_fonts=True), encoding="utf-8")
        spec_json.write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8")
        hud_py.write_text(build_remote_hud_builder_script(), encoding="utf-8")
        if custom_script is not None:
            scene_py.write_text(Path(custom_script).read_text(encoding="utf-8"), encoding="utf-8")
        else:
            scene_py.write_text(build_remote_blender_scene_script(), encoding="utf-8")
        driver_py.write_text(
            _build_remote_driver_script("render", spec["fps"], spec["transparent"], shot_name, "/content/scene_render.py"),
            encoding="utf-8",
        )

        # 动画整段估算超时：按每帧上限 ~40s 给足余量（最低 600s）
        total_frames = max(2, int(round(spec["fps"] * spec["duration"])))
        render_timeout = max(600, total_frames * 45)

        with ColabGPUContext(c):
            run_colab_cmd(["exec", "-s", c.session_name, "--timeout", "300", "-f", str(bootstrap_py)], c, timeout=360, retries=1)
            for local_p, remote_p in [
                (spec_json, "/content/job_spec.json"),
                (hud_py, "/content/hud_builder.py"),
                (scene_py, "/content/scene_render.py"),
            ]:
                run_colab_cmd(["upload", "-s", c.session_name, str(local_p), remote_p], c, timeout=90, retries=3)
            run_colab_cmd(["exec", "-s", c.session_name, "--timeout", str(render_timeout), "-f", str(driver_py)], c, timeout=render_timeout + 120, retries=1)
            run_colab_cmd(["download", "-s", c.session_name, remote_vid, str(local_vid)], c, timeout=240, retries=3)

    # 登记到项目级 cloud3d_manifest.json 以便 match / scaffold / 剪映无缝感知
    manifest_path = proj / "cloud3d_manifest.json"
    manifest = _load_json(manifest_path)
    items = manifest.setdefault("clips", {})
    rel_path = str(local_vid.relative_to(proj)).replace("\\", "/")
    items[shot_name] = {
        "shot_name": shot_name,
        "path": rel_path,
        "abs_path": str(local_vid),
        "preset_id": spec["preset_id"],
        "width": spec["width"],
        "height": spec["height"],
        "fps": spec["fps"],
        "duration": spec["duration"],
        "transparent": spec["transparent"],
        "samples": spec["samples"],
        "rendered_at": time.strftime("%Y-%m-%d %H:%M:%S"),
    }
    _save_json(manifest_path, manifest)

    return {
        "shot_name": shot_name,
        "video_path": str(local_vid),
        "relative_path": rel_path,
        "transparent": spec["transparent"],
        "manifest_path": str(manifest_path),
        "session_kept": bool(c.keep_session),
    }
