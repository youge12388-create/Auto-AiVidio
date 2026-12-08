"""云端 GPU 3D 光追渲染调度模块行为测试（离线 Mock + 嵌入脚本 AST 语法校验）。"""

from __future__ import annotations

import ast
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import make_video  # noqa: E402
from koubo.cloud3d import (  # noqa: E402
    Cloud3DConfig,
    ColabGPUContext,
    _build_remote_bootstrap_script,
    _build_remote_driver_script,
    preview_cloud3d_shot,
    render_cloud3d_shot,
    run_colab_cmd,
)
from koubo.cloud3d_presets import (  # noqa: E402
    build_remote_blender_scene_script,
    build_remote_hud_builder_script,
    list_cloud3d_presets,
    merge_preset_spec,
)


class TestCloud3DIntegration(unittest.TestCase):
    def test_presets_and_embedded_scripts_valid_python_ast(self) -> None:
        presets = list_cloud3d_presets()
        ids = {p["id"] for p in presets}
        self.assertTrue({"obsidian_crystal_hud", "minimal_studio_monolith", "kinetic_title_glass"} <= ids)

        merged = merge_preset_spec("obsidian_crystal_hud", {"title": "测试标题", "metric": "4.2"})
        self.assertEqual(merged["title"], "测试标题")
        self.assertEqual(merged["metric"], "4.2")
        self.assertEqual(merged["preset_id"], "obsidian_crystal_hud")

        with self.assertRaises(ValueError):
            merge_preset_spec("nonexistent_preset")

        # 确保所有推送到云端执行的 Python 代码块均通过严格 AST 语法检查
        ast.parse(build_remote_hud_builder_script())
        ast.parse(build_remote_blender_scene_script())
        ast.parse(_build_remote_bootstrap_script(install_cjk_fonts=True))
        ast.parse(_build_remote_driver_script("preview", 24, False, "hero01", "/content/scene_render.py"))
        ast.parse(_build_remote_driver_script("render", 24, True, "hero01", "/content/scene_render.py"))

    def test_run_colab_cmd_retries_transient_ssl_errors(self) -> None:
        cfg = Cloud3DConfig(colab_bin="fake_colab.exe", proxy_url="http://127.0.0.1:7897")
        calls = {"n": 0}

        def fake_run(cmd, **kwargs):
            calls["n"] += 1
            self.assertEqual(kwargs["env"]["HTTPS_PROXY"], "http://127.0.0.1:7897")
            if calls["n"] < 3:
                return subprocess.CompletedProcess(
                    cmd, 1, stdout="", stderr="SSLEOFError: UNEXPECTED_EOF_WHILE_READING"
                )
            return subprocess.CompletedProcess(cmd, 0, stdout="OK", stderr="")

        with (
            mock.patch("koubo.cloud3d.resolve_colab_binary", return_value="fake_colab.exe"),
            mock.patch("koubo.cloud3d.subprocess.run", side_effect=fake_run),
            mock.patch("koubo.cloud3d.time.sleep"),
        ):
            res = run_colab_cmd(["sessions"], cfg, retries=3)
            self.assertEqual(res.returncode, 0)
            self.assertEqual(res.stdout, "OK")
            self.assertEqual(calls["n"], 3)

    def test_gpu_context_always_stops_session_on_exception(self) -> None:
        cfg = Cloud3DConfig(session_name="unit_test_gpu", keep_session=False)
        executed: list[list[str]] = []

        def fake_colab(args, _cfg, **kwargs):
            executed.append(list(args))
            if args[0] == "status":
                return subprocess.CompletedProcess(args, 1, stdout="", stderr="Session not found")
            return subprocess.CompletedProcess(args, 0, stdout="READY", stderr="")

        with mock.patch("koubo.cloud3d.run_colab_cmd", side_effect=fake_colab):
            with self.assertRaisesRegex(RuntimeError, "boom"):
                with ColabGPUContext(cfg):
                    raise RuntimeError("boom")

        self.assertIn(["new", "-s", "unit_test_gpu", "--gpu", "T4"], executed)
        self.assertIn(["stop", "-s", "unit_test_gpu"], executed)

    def test_preview_gate_and_render_archive_flow(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / "demo_topic"
            cfg = Cloud3DConfig(session_name="unit_shot", keep_session=False)

            # 1. 未预览直接渲染必须触发硬门禁拦截
            with self.assertRaisesRegex(RuntimeError, "硬停门禁拦截"):
                render_cloud3d_shot(proj, shot_name="hook01", approved=True, cfg=cfg)

            def fake_colab(args, _cfg, **kwargs):
                if args[0] == "status":
                    return subprocess.CompletedProcess(args, 1, stdout="", stderr="not found")
                if args[0] == "download":
                    dst = Path(args[-1])
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    dst.write_bytes(b"FAKE_MEDIA_BYTES")
                return subprocess.CompletedProcess(args, 0, stdout="OK", stderr="")

            with mock.patch("koubo.cloud3d.run_colab_cmd", side_effect=fake_colab):
                # 2. 先跑预览抽帧
                prev = preview_cloud3d_shot(
                    proj,
                    shot_name="hook01",
                    preset_id="kinetic_title_glass",
                    user_spec={"title": "测试标题"},
                    transparent=True,
                    cfg=cfg,
                )
                self.assertTrue(Path(prev["preview_sheet"]).is_file())
                self.assertTrue(Path(prev["preview_hero"]).is_file())
                self.assertTrue((proj / "cloud3d_state.json").is_file())

                # 3. 已有预览但未传 approved=True 依然必须拦截
                with self.assertRaisesRegex(RuntimeError, "硬停门禁拦截"):
                    render_cloud3d_shot(proj, shot_name="hook01", approved=False, cfg=cfg)

                # 4. 获批后执行透明通道渲染并自动归档至 assets/own/ + 写清单
                ren = render_cloud3d_shot(
                    proj,
                    shot_name="hook01",
                    preset_id="kinetic_title_glass",
                    user_spec={"title": "测试标题"},
                    transparent=True,
                    approved=True,
                    cfg=cfg,
                )
                vid = Path(ren["video_path"])
                self.assertTrue(vid.is_file())
                self.assertEqual(vid.name, "cloud3d_hook01_alpha.mov")
                self.assertEqual(vid.parent, proj / "assets" / "own")
                manifest = json.loads((proj / "cloud3d_manifest.json").read_text(encoding="utf-8"))
                self.assertTrue(manifest["clips"]["hook01"]["transparent"])
                self.assertEqual(manifest["clips"]["hook01"]["path"], "assets/own/cloud3d_hook01_alpha.mov")

    def test_make_video_cli_parses_cloud3d_subcommands(self) -> None:
        parser = make_video.build_parser()
        ns_status = parser.parse_args(["cloud3d", "status", "--json"])
        self.assertEqual(ns_status.command, "cloud3d")
        self.assertEqual(ns_status.cloud3d_action, "status")

        ns_prev = parser.parse_args(
            [
                "cloud3d",
                "preview",
                "projects/demo",
                "--shot",
                "open01",
                "--preset",
                "obsidian_crystal_hud",
                "--title",
                "测试主标题",
                "--aspect",
                "16:9",
            ]
        )
        self.assertEqual(ns_prev.shot, "open01")
        self.assertEqual(ns_prev.title, "测试主标题")

        ns_ren = parser.parse_args(
            ["cloud3d", "render", "projects/demo", "--shot", "open01", "--transparent", "--approved"]
        )
        self.assertTrue(ns_ren.transparent)
        self.assertTrue(ns_ren.approved)


if __name__ == "__main__":
    unittest.main()
