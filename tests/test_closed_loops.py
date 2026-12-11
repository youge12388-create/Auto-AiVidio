"""全链路闭环回归测试：验证透明叠加、纯 BGM 卡点、自定义/影像史换肤、Lottie 防冻结、剪辑计划与组件库联动、个人指纹 5 字段、剪映补轨、工作台与技能同步。"""

from __future__ import annotations

import hashlib
import json
import math
import subprocess
import sys
import tempfile
import unittest
import wave
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

ROOT_DIR = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))


def _write_sine_wav(path: Path, duration_s: float = 4.0, sr: int = 44100, freq: float = 220.0) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    n = int(round(duration_s * sr))
    t = np.arange(n, dtype=np.float64) / sr
    # 加入每 0.5 秒一次（120 BPM）的脉冲以便节拍检测有明显起音
    env = 0.25 + 0.55 * np.exp(-((t % 0.5) * 18.0))
    sig = (env * np.sin(2.0 * math.pi * freq * t)).astype(np.float32)
    stereo = np.stack([sig, sig], axis=1)
    pcm = (np.clip(stereo, -1.0, 1.0) * 32767.0).astype("<i2")
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


class ClosedLoopsRegressionTests(unittest.TestCase):
    def test_all_8_bgm_39_sfx_and_free_canvas_stage(self) -> None:
        from koubo import audio, matcher
        from koubo.config import ASSETS_AUDIO_CUSTOM_DIR, STAGE_HTML_PATH

        # 1. 8 首核心真实 BGM 全部就位（另 9 首扩展曲目见 manifest.json）
        expected_bgms = [
            "bgm_clean_minimal.wav",
            "bgm_groove_tech.wav",
            "bgm_business_pulse.wav",
            "bgm_warm_story.wav",
            "bgm_cinematic_epic.wav",
            "bgm_indie_vibe.wav",
            "bgm_phonk_showreel.wav",
            "bgm_nudisco_ui.wav",
        ]
        for fname in expected_bgms:
            fp = ASSETS_AUDIO_CUSTOM_DIR / fname
            self.assertTrue(fp.is_file() and fp.stat().st_size > 100_000, f"缺失真实 BGM: {fname}")

        # 2. 39 槽实录音效在目录、音频优先级与磁盘完全对齐
        sfx_ids = {item["id"] for item in matcher.SFX_CATALOG}
        self.assertEqual(len(sfx_ids), 39)
        self.assertEqual(sfx_ids, set(audio._SFX_PRIORITY.keys()))
        for sid in ("air_slide_soft", "card_snap_crisp", "micro_pop_soft"):
            self.assertIn(sid, sfx_ids)
            self.assertTrue((ASSETS_AUDIO_CUSTOM_DIR / f"{sid}.wav").is_file())

        # 3. 零模板自由画布舞台就位，旧固定模板 stage.html 已彻底移除
        self.assertEqual(STAGE_HTML_PATH.name, "canvas_stage.html")
        self.assertTrue(STAGE_HTML_PATH.is_file())
        self.assertFalse((ROOT_DIR / "templates" / "stage.html").exists())
        self.assertFalse((ROOT_DIR / "templates" / "showcase_3d.html").exists())

    def test_transparent_png_and_alpha_mov_compositing_and_source_note(self) -> None:
        from koubo.config import resolve_ffmpeg_binaries
        from koubo.media import MediaClipTrack

        ffmpeg_bin, _ = resolve_ffmpeg_binaries()
        with tempfile.TemporaryDirectory(prefix="koubo_alpha_") as td:
            proj = Path(td)
            own_dir = proj / "assets" / "own"
            own_dir.mkdir(parents=True, exist_ok=True)

            # 创建透明底 PNG（四周完全透明，中央绘制纯绿色块）
            png_path = own_dir / "badge_alpha.png"
            rgba = np.zeros((320, 320, 4), dtype=np.uint8)
            rgba[100:220, 100:220] = [30, 220, 40, 255]  # RGBA 绿色
            Image.fromarray(rgba, mode="RGBA").save(png_path)

            # 创建透明底 .mov（PNG RGBA 编码，模拟云端 Blender / Manim 透明底输出）
            mov_path = own_dir / "cloud3d_alpha.mov"
            subprocess.run(
                [
                    ffmpeg_bin,
                    "-y",
                    "-v",
                    "error",
                    "-loop",
                    "1",
                    "-i",
                    str(png_path),
                    "-t",
                    "1.2",
                    "-r",
                    "15",
                    "-c:v",
                    "png",
                    "-pix_fmt",
                    "rgba",
                    str(mov_path),
                ],
                check=True,
            )

            # 同时创建一张带 source_note 的不透明横图测试全屏/独立来源角标渲染
            photo_path = own_dir / "evidence.jpg"
            Image.new("RGB", (1280, 720), (40, 60, 110)).save(photo_path)

            sb = {
                "meta": {"width": 1280, "height": 720, "fps": 15, "aesthetic": "saas_violet"},
                "scenes": [],
                "media_clips": [
                    {
                        "id": "png_alpha",
                        "src": "assets/own/badge_alpha.png",
                        "media_type": "photo",
                        "source": "own",
                        "layout": "overlay",
                        "box": [480, 200, 320, 320],
                        "frame": "auto",
                        "start": 0.0,
                        "end": 1.0,
                    },
                    {
                        "id": "mov_alpha",
                        "src": "assets/own/cloud3d_alpha.mov",
                        "media_type": "video",
                        "source": "own",
                        "layout": "overlay",
                        "box": [480, 200, 320, 320],
                        "frame": "auto",
                        "start": 1.0,
                        "end": 2.0,
                    },
                    {
                        "id": "src_note_clip",
                        "src": "assets/own/evidence.jpg",
                        "media_type": "photo",
                        "source": "own",
                        "layout": "full",
                        "allow_fullbleed": True,
                        "frame": "none",
                        "source_note": "来源：实测数据集 2026",
                        "start": 2.0,
                        "end": 3.0,
                    },
                ],
            }

            track = MediaClipTrack(
                proj,
                sb,
                duration=3.0,
                canvas_w=1280,
                canvas_h=720,
                fps=15,
                topbar_h=0,
                prepare_videos=True,
            )
            try:
                # 校验两个透明素材均自动进入 preserve_alpha 且默认去框
                c_png = next(c for c in track.clips if c["id"] == "png_alpha")
                c_mov = next(c for c in track.clips if c["id"] == "mov_alpha")
                c_note = next(c for c in track.clips if c["id"] == "src_note_clip")
                self.assertTrue(c_png["preserve_alpha"])
                self.assertEqual(c_png["frame"], "none")
                self.assertTrue(c_mov["preserve_alpha"])
                self.assertEqual(c_mov["frame"], "none")
                self.assertTrue(c_note["render_source_note"])

                # 亮橙色纯背景（BGR: 40, 150, 240），验证透明角落不被压成黑色
                bg_bgr = np.array([40, 150, 240], dtype=np.uint8)
                for sample_t in (0.5, 1.5):
                    canvas = np.tile(bg_bgr, (720, 1280, 1))
                    track.render_layer(canvas, sample_t, "over_stage", sequential=False)
                    track.render_layer(canvas, sample_t, "over_person", sequential=False)
                    # 框内左上角透明区 (y=210, x=490) 应保持原背景橙色
                    corner_px = canvas[210, 490].astype(int)
                    self.assertLess(
                        int(np.abs(corner_px - bg_bgr.astype(int)).max()),
                        6,
                        f"t={sample_t} 透明角被污染为 {corner_px.tolist()}",
                    )
                    # 框中央不透明区 (y=360, x=640) 应呈纯绿色 (BGR ~ [40, 220, 30])
                    center_px = canvas[360, 640].astype(int)
                    self.assertGreater(center_px[1], 190, f"t={sample_t} 透明前景未绘制: {center_px.tolist()}")
                    self.assertLess(center_px[2], 70, f"t={sample_t} 透明前景红色分量异常: {center_px.tolist()}")

                # 验证独立媒体 source_note 角标真实绘制在左下安全区（与纯色背景图存在明显像素差异）
                canvas_note = np.zeros((720, 1280, 3), dtype=np.uint8)
                track.render_layer(canvas_note, 2.5, "over_stage", sequential=False)
                track.render_layer(canvas_note, 2.5, "over_person", sequential=False)
                bl_roi = canvas_note[540:640, 20:420]
                # 纯色图像素是 BGR (110, 60, 40)，绘制暗色胶囊+白字后该区域应有高对比度亮像素
                self.assertGreater(int(bl_roi.max()), 190, "左下角 source_note 角标未渲染")
            finally:
                track.close()

    def test_pure_bgm_vibe_analyze_and_preview_without_input_mp4(self) -> None:
        with tempfile.TemporaryDirectory(prefix="koubo_vibe_bgm_") as td:
            proj = Path(td)
            bgm_wav = proj / "track.wav"
            _write_sine_wav(bgm_wav, duration_s=3.0)

            # 1. 无视频仅传 WAV 跑 analyze
            p1 = subprocess.run(
                [sys.executable, str(ROOT_DIR / "vibe.py"), "analyze", str(proj), "--input", str(bgm_wav)],
                cwd=str(ROOT_DIR),
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(p1.returncode, 0, msg=p1.stdout + "\n" + p1.stderr)
            tl = json.loads((proj / "timeline.json").read_text(encoding="utf-8"))
            self.assertEqual(tl["audio_mode"], "bgm_direct")
            self.assertAlmostEqual(float(tl["duration"]), 3.0, delta=0.2)
            self.assertFalse((proj / "input.mp4").exists())

            # 2. 写极简纯 3D film.js 跑 preview（全程没有 input.mp4）
            film_js = """
window.VibeKit.defineFilm({
  meta: {
    width: 640,
    height: 360,
    fps: 24,
    duration: 3.0,
    audioMode: "bgm_direct",
    bgmFile: "track.wav"
  },
  passMode() { return "full"; },
  setup(ctx) {
    const { scene, camera } = ctx;
    camera.position.set(0, 0, 5);
    scene.background = new THREE.Color(0x14182a);
    const mesh = new THREE.Mesh(
      new THREE.BoxGeometry(1.6, 1.6, 1.6),
      new THREE.MeshNormalMaterial()
    );
    scene.add(mesh);
    this._mesh = mesh;
  },
  render(ctx, t) {
    if (this._mesh) {
      this._mesh.rotation.x = t * 1.2;
      this._mesh.rotation.y = t * 1.6;
    }
    ctx.renderer.render(ctx.scene, ctx.camera);
  }
});
"""
            (proj / "film.js").write_text(film_js, encoding="utf-8")
            p2 = subprocess.run(
                [sys.executable, str(ROOT_DIR / "vibe.py"), "preview", str(proj), "--times", "0.5,2.0"],
                cwd=str(ROOT_DIR),
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertEqual(p2.returncode, 0, msg=p2.stdout + "\n" + p2.stderr)
            sheet = proj / "output" / "preview_sheet.jpg"
            self.assertTrue(sheet.is_file() and sheet.stat().st_size > 5000)

    def test_free_canvas_multi_mood_scenes_and_overlay(self) -> None:
        from koubo.graphics import render_graphics_frames

        with tempfile.TemporaryDirectory(prefix="koubo_free_mood_") as td:
            proj = Path(td)
            (proj / "scenes.js").write_text(
                """
                const KC = window.KouboCanvas;
                KC.defineScene("scene_noir", (ctx) =>
                  ctx.el("div", {
                    style: { position: "absolute", inset: "0", background: "#0A0E17", color: "#F59E0B",
                             display: "flex", alignItems: "center", justifyContent: "center", fontSize: "72px", fontWeight: "900" },
                    text: "暗房电影情绪"
                  })
                );
                KC.defineScene("scene_paper", (ctx) =>
                  ctx.el("div", {
                    style: { position: "absolute", inset: "0", background: "#F6F1E7", color: "#1C1917",
                             display: "flex", alignItems: "center", justifyContent: "center", fontSize: "72px", fontWeight: "900" },
                    text: "暖调纸张反转"
                  })
                );
                KC.defineOverlay((ctx) => {
                  if (ctx.t < 4.5) return null;
                  return ctx.el("div", {
                    style: { position: "absolute", left: "440px", top: "540px", width: "400px", height: "72px",
                             borderRadius: "999px", background: "#111827", color: "#FFF", fontSize: "28px",
                             display: "flex", alignItems: "center", justifyContent: "center" },
                    text: "自定义片尾引导"
                  });
                });
                """,
                encoding="utf-8",
            )
            sb = {
                "meta": {"width": 1280, "height": 720, "fps": 30},
                "scenes": [
                    {"id": "s1", "renderer": "scene_noir", "start": 0.0, "end": 3.0},
                    {"id": "s2", "renderer": "scene_paper", "start": 3.0, "end": 6.0},
                ],
            }
            frames = list(render_graphics_frames(sb, [1.5, 3.6, 5.4], use_cache=False, base_dir=proj))
            self.assertEqual(len(frames), 3)
            diff_12 = float(np.abs(frames[0].astype(np.float32) - frames[1].astype(np.float32)).mean())
            self.assertGreater(diff_12, 80.0, f"两幕原创氛围切换未生效，帧差={diff_12:.2f}")
            roi_a = frames[1][500:640, 400:880].astype(np.float32)
            roi_b = frames[2][500:640, 400:880].astype(np.float32)
            self.assertGreater(float(np.abs(roi_a - roi_b).mean()), 10.0, "自由前景层 defineOverlay 未在尾段显示")

    def test_lottie_overlay_anti_freeze_hub_loader_and_tts_remap(self) -> None:
        from koubo.component_hub import register_component
        from koubo.ext_engines import inline_storyboard_lottie_assets
        from koubo.graphics import _collect_animated_intervals
        from koubo.tts import remap_storyboard_timings

        sample_lottie = {
            "v": "5.12.2",
            "fr": 30,
            "ip": 0,
            "op": 60,
            "w": 200,
            "h": 200,
            "nm": "HubSpin",
            "ddd": 0,
            "assets": [],
            "layers": [],
        }

        with tempfile.TemporaryDirectory(prefix="koubo_lot_hub_") as td:
            tmp = Path(td)
            lib_dir = tmp / "comp_lib"
            lot_file = tmp / "spin.json"
            lot_file.write_text(json.dumps(sample_lottie), encoding="utf-8")
            register_component(
                component_id="demo_hub_lot",
                kind="lottie",
                title="测试矢量图标",
                entry_path=lot_file,
                component_library_dir=lib_dir,
            )

            sb = {
                "meta": {"width": 1280, "height": 720},
                "scenes": [
                    {
                        "start": 0.0,
                        "end": 4.0,
                        "template": "title_card",
                        "data": {"title": "挂矢量叠加"},
                        "lottie_overlays": [
                            {"src": "hub:demo_hub_lot", "start": 1.0, "end": 3.0, "x": 0.8, "y": 0.2}
                        ],
                    }
                ],
            }
            # 1. 静态帧缓存必须把含 lottie_overlays 的场景标记为动态区间（不冻结）
            anim_ivs = _collect_animated_intervals(sb)
            self.assertTrue(any(s <= 1.0 and e >= 3.0 for s, e in anim_ivs), f"未标记动画区间: {anim_ivs}")

            # 2. hub:<id> 能被正确内联进 lottie_data
            inlined = inline_storyboard_lottie_assets(sb, tmp, component_library_dir=lib_dir)
            self.assertIsInstance(inlined["scenes"][0]["lottie_overlays"][0].get("lottie_data"), dict)
            self.assertEqual(inlined["scenes"][0]["lottie_overlays"][0]["lottie_data"]["nm"], "HubSpin")

            # 3. TTS 重映射同步缩放 lottie_overlays 的起止时间
            old_subs = [{"start": 0.0, "end": 4.0, "text": "测试矢量叠加效果"}]
            new_subs = [{"start": 0.0, "end": 8.0, "text": "测试矢量叠加效果"}]
            remapped = remap_storyboard_timings(sb, old_subs, new_subs, old_duration=4.0, new_duration=8.0)
            ov0 = remapped["scenes"][0]["lottie_overlays"][0]
            self.assertGreater(float(ov0["end"]), 5.0)
            self.assertAlmostEqual(float(ov0["start"]), 2.0, delta=0.35)

    def test_edit_plan_scaffold_planner_qa_and_ip_overlay_end_to_end(self) -> None:
        from koubo import compose, editorial, planner, qa, scaffold

        with tempfile.TemporaryDirectory(prefix="koubo_pipe_loop_") as td:
            proj = Path(td) / "demo_loop"
            proj.mkdir(parents=True, exist_ok=True)

            subs = [
                {"start": 0.0, "end": 4.0, "text": "今天实测三款AI工具的真实价格对比"},
                {"start": 4.0, "end": 8.0, "text": "第二部分直接看核心数据增长曲线"},
                {"start": 8.0, "end": 12.0, "text": "最后总结一句最省钱的落地方案"},
            ]
            (proj / "subtitles.json").write_text(json.dumps(subs, ensure_ascii=False), encoding="utf-8")

            ip_png = proj / "ip_mascot.png"
            rgba = np.zeros((160, 160, 4), dtype=np.uint8)
            rgba[20:140, 20:140] = [240, 40, 180, 255]
            Image.fromarray(rgba, mode="RGBA").save(ip_png)

            resolved_ep = {
                "style": "xiaolin",
                "fps": 30,
                "duration": 12.0,
                "no_edit": [{"at": "过渡一下", "t": 7.8, "why": "呼吸留白"}],
                "events": [
                    {"id": "e1", "t": 0.0, "end": 4.0, "layer": "base", "at": "价格对比", "sentence_text": subs[0]["text"], "prim": "GFX", "show": "三款工具价格横向对比", "why": "开场直接抛价格差异"},
                    {"id": "e2", "t": 4.0, "end": 8.0, "layer": "base", "at": "增长曲线", "sentence_text": subs[1]["text"], "prim": "GFX", "show": "核心数据增长", "why": "中段用曲线兑现结论"},
                    {"id": "e3", "t": 8.0, "end": 12.0, "layer": "base", "at": "落地方案", "sentence_text": subs[2]["text"], "prim": "GFX", "show": "省钱结论卡", "why": "收尾给可执行结论"},
                ],
            }
            (proj / "edit_plan.resolved.json").write_text(json.dumps(resolved_ep, ensure_ascii=False), encoding="utf-8")

            # 1. planner 自动消费 edit_plan.resolved.json
            plan_res = planner.build_storyboard_plan(proj, write=True)
            self.assertEqual(plan_res["source_mode"], "edit_plan_resolved")
            self.assertIn("**价格对比**", (proj / "storyboard_plan.md").read_text(encoding="utf-8"))

            # 2. 新版零模板 scaffold 生成纯时间轴与空白 scenes.js/css
            sc_res = scaffold.generate_scaffold(proj, no_presenter=True, overwrite_scenes_js=True)
            self.assertEqual(sc_res["scenes_count"], 3)
            self.assertTrue((proj / "scenes.js").is_file())
            sb = json.loads((proj / "storyboard.json").read_text(encoding="utf-8"))
            self.assertEqual(sb["meta"]["editing_style"], "xiaolin")
            self.assertTrue(sb["meta"].get("no_edit"))
            self.assertEqual(sb["scenes"][0].get("anchor_word"), "价格对比")
            self.assertNotIn("template", sb["scenes"][0])

            # 3. IP 角色透明叠层在合成器中真实生效
            meta_with_ip = {**sb["meta"], "creator_profile": {"ip_character_path": str(ip_png)}}
            ov = compose._CreatorOverlayRenderer(meta_with_ip, 1280, 720, proj, topbar_h=0)
            self.assertTrue(ov.enabled)
            canvas = np.full((720, 1280, 3), 25, dtype=np.uint8)
            ov.render_overlay(canvas)
            px, py = ov._pos
            cx = px + ov._overlay_bgr.shape[1] // 2
            cy = py + ov._overlay_bgr.shape[0] // 2
            self.assertGreater(int(canvas[cy, cx, 2]), 180)
            self.assertLess(int(canvas[cy, cx, 1]), 80)

            # 4. editplan check & QA 产出 editorial_rhythm 与 free_canvas_authoring
            chk = editorial.check_edit_plan(proj)
            self.assertEqual(chk["source_kind"], "storyboard")
            qa_res = qa.run_qa_audit(proj, mode="plan", strict=False)
            chk_ids = {c.get("id") or c.get("name") for c in qa_res["checks"]}
            self.assertIn("editorial_rhythm", chk_ids)
            self.assertIn("free_canvas_authoring", chk_ids)

    def test_hub_render_html_clip_and_studio_payload(self) -> None:
        from koubo.component_hub import register_component, render_custom_component
        from koubo.studio import _StudioState

        with tempfile.TemporaryDirectory(prefix="koubo_hub_render_") as td:
            tmp = Path(td)
            lib_dir = tmp / "lib"
            html_fp = tmp / "anim.html"
            html_fp.write_text(
                """<!DOCTYPE html><html><body style="margin:0;background:#111;color:#fff;font:700 48px sans-serif">
<div id="box" style="width:120px;height:120px;background:#7c4dff;position:absolute;top:100px;left:0;"></div>
<script>window.renderAt = function(t){ document.getElementById('box').style.left = Math.round(t * 200) + 'px'; };</script>
</body></html>""",
                encoding="utf-8",
            )
            register_component(
                component_id="ut_slide_box",
                kind="html_clip",
                title="滑动色块测试",
                entry_path=html_fp,
                native_duration_s=0.6,
                component_library_dir=lib_dir,
            )
            out_mp4 = tmp / "out.mp4"
            res = render_custom_component(
                "ut_slide_box",
                out_mp4,
                start=0.0,
                end=0.5,
                fps=10,
                width=640,
                height=360,
                component_library_dir=lib_dir,
            )
            self.assertEqual(res["kind"], "html_clip")
            self.assertTrue(out_mp4.is_file() and out_mp4.stat().st_size > 1000)

            # studio load_state_payload 闭环：8 首 BGM + 自由画布 + stage_payload
            proj = tmp / "st_proj"
            proj.mkdir()
            st = _StudioState(proj)
            payload = st.load_state_payload()
            self.assertEqual(len(payload["catalog"]["bgm_styles"]), 17)
            self.assertEqual(payload["storyboard"]["meta"]["subtitle"]["style"], "capsule_dark")
            self.assertEqual(payload["canvas"]["topbar_height"], 0)
            self.assertIn("stage_payload", payload)

    def test_global_installed_skills_in_sync_with_repo(self) -> None:
        global_root = Path.home() / ".agents" / "skills"
        if not global_root.is_dir():
            self.skipTest("Global .agents/skills directory not present")
        for skill_name in ("auto-aividio", "editing-craft", "sound"):
            repo_md = ROOT_DIR / "skills" / skill_name / "SKILL.md"
            glob_md = global_root / skill_name / "SKILL.md"
            self.assertTrue(glob_md.is_file(), f"全局技能缺失: {glob_md}")
            h_repo = hashlib.sha256(repo_md.read_bytes()).hexdigest()
            h_glob = hashlib.sha256(glob_md.read_bytes()).hexdigest()
            self.assertEqual(h_repo, h_glob, f"全局技能 {skill_name} 未与仓库保持同步")

    def test_jianying_stage_fg_camera_and_sfx_trim(self) -> None:
        from koubo import jianying
        from koubo.config import resolve_ffmpeg_binaries

        ffmpeg_bin, _ = resolve_ffmpeg_binaries()
        with tempfile.TemporaryDirectory(prefix="koubo_jy_loop_") as td:
            proj = Path(td)
            own_dir = proj / "assets" / "own"
            own_dir.mkdir(parents=True, exist_ok=True)
            img_path = own_dir / "shot.png"
            Image.new("RGB", (1280, 720), (60, 110, 180)).save(img_path)

            cut_mp4 = proj / "cut.mp4"
            subprocess.run(
                [
                    ffmpeg_bin,
                    "-y",
                    "-v",
                    "error",
                    "-f",
                    "lavfi",
                    "-i",
                    "color=c=0x1e2230:s=1280x720:d=3.0:r=15",
                    "-f",
                    "lavfi",
                    "-i",
                    "anullsrc=r=44100:cl=stereo",
                    "-t",
                    "3.0",
                    "-c:v",
                    "libx264",
                    "-pix_fmt",
                    "yuv420p",
                    "-c:a",
                    "aac",
                    str(cut_mp4),
                ],
                check=True,
            )
            (proj / "subtitles.json").write_text(
                json.dumps([{"start": 0.2, "end": 2.8, "text": "剪映前景叠层与音效修剪闭环验证"}], ensure_ascii=False),
                encoding="utf-8",
            )
            (proj / "scenes.js").write_text(
                """
                window.KouboCanvas.defineScene("jy_fg_badge", function (ctx) {
                  if (ctx.pass !== "stage_fg") {
                    return ctx.el("div", { style: { position: "absolute", inset: "0", background: "#0F172A" } });
                  }
                  return ctx.el("div", {
                    style: { position: "absolute", left: "80px", top: "64px", padding: "14px 28px",
                             borderRadius: "999px", background: "#F59E0B", color: "#111", fontSize: "30px", fontWeight: "800" },
                    text: "前景胶囊验证"
                  });
                });
                """,
                encoding="utf-8",
            )
            sb = {
                "meta": {"width": 1280, "height": 720, "fps": 15, "brand": "JY"},
                "chapters": [{"name": "01", "start": 0.0}],
                "audio": {
                    "bgm_segments": [{"start": 0.0, "end": 3.0, "style": "clean_minimal", "volume": 0.12}],
                    "sfx_cues": [{"t": 0.02, "sfx": "whoosh_cut", "gain": 0.25, "align": "peak"}],
                },
                "person": [{"t": 0.0, "mode": "hidden"}],
                "camera_track": [{"start": 0.8, "end": 2.2, "focus": [0.65, 0.42], "zoom": 1.35}],
                "media_clips": [
                    {
                        "id": "clip_framed",
                        "src": "assets/own/shot.png",
                        "media_type": "photo",
                        "source": "own",
                        "layout": "auto",
                        "frame": "browser",
                        "start": 0.0,
                        "end": 3.0,
                    }
                ],
                "scenes": [
                    {
                        "id": "s1",
                        "renderer": "jy_fg_badge",
                        "start": 0.0,
                        "end": 3.0,
                        "layer": "media_sandwich",
                        "data": {"clip_id": "clip_framed"},
                    }
                ],
            }
            (proj / "storyboard.json").write_text(json.dumps(sb, ensure_ascii=False), encoding="utf-8")

            res = jianying.export_jianying_draft(proj, draft_name="ut_jy_closed_loop", copy_to_jianying=False)
            self.assertGreaterEqual(res["stage_fg_segments"], 1)
            self.assertGreaterEqual(res["broll_segments"], 1)
            draft_json = Path(res["local_draft_dir"]) / "draft_content.json"
            self.assertTrue(draft_json.is_file())
            content = json.loads(draft_json.read_text(encoding="utf-8"))
            track_names = [t.get("name", "") for t in content.get("tracks", [])]
            self.assertIn("前景排版叠层轨", track_names)
            # 确认带框静图已预烘焙成 _framed.png
            broll_cache = proj / "output" / "assets" / "broll_clips"
            self.assertTrue(any(p.name.endswith("_framed.png") for p in broll_cache.glob("*.png")))


if __name__ == "__main__":
    unittest.main()
