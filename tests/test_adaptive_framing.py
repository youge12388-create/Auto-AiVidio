"""Track B 全面单元测试：自适应画框、放大护栏、stage_fg 夹心合成、契约 X1/X3/X4、scaffold/stock/QA/CLI。"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import cv2
import numpy as np
from PIL import Image

ROOT_DIR = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from koubo import compose, framecache, graphics, media, qa, scaffold, schema, stock, tts  # noqa: E402
from koubo.config import resolve_ffmpeg_binaries  # noqa: E402


def _make_test_video(path: Path, dur: float = 2.0, w: int = 1280, h: int = 720, with_audio: bool = False) -> None:
    ffmpeg_bin, _ = resolve_ffmpeg_binaries()
    path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        ffmpeg_bin,
        "-y",
        "-v",
        "error",
        "-f",
        "lavfi",
        "-i",
        f"testsrc=duration={dur:.2f}:size={w}x{h}:rate=30",
    ]
    if with_audio:
        cmd += ["-f", "lavfi", "-i", f"sine=frequency=440:duration={dur:.2f}"]
    cmd += ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p"]
    if with_audio:
        cmd += ["-c:a", "aac", "-b:a", "128k"]
    cmd += ["-shortest", str(path)]
    subprocess.run(cmd, check=True)


def _make_test_image(path: Path, size: tuple[int, int] = (1280, 720), color: tuple[int, int, int] = (40, 120, 210)) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, color).save(path, quality=92)


class AdaptiveFramingAndPipelineTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.proj = Path(self._tmp.name) / "demo_proj"
        self.proj.mkdir(parents=True, exist_ok=True)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    # 1. 低清图 800x600 绝不放大超过 1.25x
    def test_lowres_800x600_never_upscaled_beyond_1_25(self) -> None:
        for layout in ("auto", "framed_center", "framed_left", "split_right", "overlay", "full"):
            res = media.resolve_adaptive_frame(
                800,
                600,
                None,
                1920,
                1080,
                layout=layout,
                area=0.45 if layout != "full" else None,
            )
            self.assertLessEqual(res["upscale"], 1.25 + 1e-4, f"layout={layout} exceeded 1.25x: {res}")
            ix0, iy0, ix1, iy1 = res["inner"]
            self.assertLessEqual(ix1 - ix0, int(800 * 1.25) + 1)
            self.assertLessEqual(iy1 - iy0, int(600 * 1.25) + 1)

    # 2. 低清图或非高清图请求 full 时必须自动降级为 framed_center
    def test_full_demoted_to_framed_when_lowres(self) -> None:
        res_img = media.resolve_adaptive_frame(
            1280,
            720,
            None,
            1920,
            1080,
            layout="full",
            actual_kind="photo",
            allow_fullbleed=False,
        )
        self.assertEqual(res_img["layout"], "framed_center")
        self.assertEqual(res_img["demoted_from"], "full")
        self.assertIn("demoted_from_full", res_img["flags"])
        self.assertLessEqual(res_img["upscale"], 1.25 + 1e-4)

        # 1080p 真视频允许保留 full
        res_vid_hd = media.resolve_adaptive_frame(
            1920,
            1080,
            None,
            1920,
            1080,
            layout="full",
            actual_kind="video",
        )
        self.assertEqual(res_vid_hd["layout"], "full")
        self.assertIsNone(res_vid_hd["demoted_from"])

    # 3. 竖图 / 手机录屏 (ar < 0.9) 在 layout="auto" 下路由至 device_phone，且 fit="contain" 零裁切
    def test_portrait_routes_to_device_phone_no_cover_crop(self) -> None:
        res = media.resolve_adaptive_frame(1080, 1920, None, 1920, 1080, layout="auto")
        self.assertEqual(res["layout"], "device_phone")
        self.assertEqual(res["frame"], "device_phone")
        self.assertEqual(res["fit"], "contain")
        self.assertEqual(res["crop_loss"], 0.0)
        self.assertLessEqual(res["upscale"], 1.25 + 1e-4)
        ix0, iy0, ix1, iy1 = res["inner"]
        self.assertLess(ix1 - ix0, iy1 - iy0)

    # 4. framed_center 面积落在 [0.24, 0.46] 带内
    def test_area_band_framed_center_24_46(self) -> None:
        res = media.resolve_adaptive_frame(1920, 1080, None, 1920, 1080, layout="framed_center")
        self.assertGreaterEqual(res["area_ratio"], 0.24)
        self.assertLessEqual(res["area_ratio"], 0.46)
        self.assertEqual(res["fit"], "contain")
        # 居中锚点接近画布水平中线
        bx0, _, bx1, _ = res["box"]
        cx = (bx0 + bx1) * 0.5
        self.assertAlmostEqual(cx, 960.0, delta=12.0)

    # 5. Ken Burns 推镜计入总放大倍率上限（<= 1.25x）
    def test_ken_burns_counts_toward_upscale_cap(self) -> None:
        img = self.proj / "assets" / "broll" / "med_800.jpg"
        _make_test_image(img, (800, 600))
        sb = {
            "meta": {"width": 1920, "height": 1080, "fps": 30},
            "media_clips": [
                {
                    "id": "kb_cap",
                    "src": "assets/broll/med_800.jpg",
                    "start": 0.0,
                    "end": 10.0,
                    "layout": "framed_center",
                    "area": 0.45,  # 触发 1.25x 上限钳位
                    "ken_burns": {"rate_per_sec": 0.018, "focus": [0.5, 0.5]},
                }
            ],
        }
        clips = media.normalize_media_clips(self.proj, sb, duration=12.0)
        self.assertEqual(len(clips), 1)
        c = clips[0]
        total_up = c["upscale"] * (1.0 + c["ken_burns_rate"] * c["duration"])
        self.assertLessEqual(total_up, media.MAX_UPSCALE_CRISP + 1e-3)
        self.assertLessEqual(c["effective_upscale"], media.MAX_UPSCALE_CRISP + 1e-3)

    # 6. ambient_bg 强制 blur >= 10 且暗场 brightness <= 0.42 / 亮场 light_frost
    def test_ambient_bg_requires_blur_and_dim(self) -> None:
        img = self.proj / "assets" / "broll" / "bg_city.jpg"
        _make_test_image(img, (1280, 720))
        sb_dark = {
            "meta": {"width": 1920, "height": 1080},
            "scenes": [{"start": 0.0, "end": 5.0, "theme": "dark", "template": "title_card"}],
            "media_clips": [
                {
                    "id": "amb_dark",
                    "src": "assets/broll/bg_city.jpg",
                    "start": 0.0,
                    "end": 5.0,
                    "layout": "ambient_bg",
                    "blur": 2.0,  # 故意给太小，应被强制抬升至 >= 10
                    "brightness": 0.90,  # 故意给太亮，暗场应钳位至 <= 0.42
                    "pan_vec": [12.0, -6.0],
                }
            ],
        }
        c_dark = media.normalize_media_clips(self.proj, sb_dark, duration=5.0)[0]
        self.assertEqual(c_dark["layout"], "ambient_bg")
        self.assertEqual(c_dark["z_layer"], "under_stage")
        self.assertGreaterEqual(c_dark["blur_sigma"], 10.0)
        self.assertLessEqual(c_dark["brightness"], 0.42)
        self.assertEqual(c_dark["pan_vec"], (12.0, -6.0))
        self.assertEqual(media.collect_bg_dim_intervals([c_dark]), [(0.0, 5.0)])

        sb_light = {
            "meta": {"width": 1920, "height": 1080},
            "scenes": [{"start": 0.0, "end": 5.0, "theme": "light", "template": "title_card"}],
            "media_clips": [
                {
                    "id": "amb_light",
                    "src": "assets/broll/bg_city.jpg",
                    "start": 0.0,
                    "end": 5.0,
                    "layout": "ambient_bg",
                    "blur": 4.0,
                }
            ],
        }
        c_light = media.normalize_media_clips(self.proj, sb_light, duration=5.0)[0]
        self.assertGreaterEqual(c_light["blur_sigma"], 10.0)
        self.assertEqual(c_light["tint_mode"], "light_frost")
        self.assertAlmostEqual(c_light["frost_opacity"], 0.72, delta=0.05)

    # 7. 用户显式 box 默认受 1.25x 约束，仅 allow_upscale=True 可放宽至 1.5x 并带 flag
    def test_explicit_box_capped_unless_allow_upscale(self) -> None:
        res_capped = media.resolve_adaptive_frame(
            800,
            600,
            None,
            1920,
            1080,
            layout="framed_center",
            frame="none",
            explicit_box=[100, 50, 1700, 1050],  # 1600x1000 -> 要求 ~1.67x-2.0x
            allow_upscale=False,
        )
        self.assertLessEqual(res_capped["upscale"], 1.25 + 1e-4)
        self.assertIn("explicit_box_capped", res_capped["flags"])

        res_override = media.resolve_adaptive_frame(
            800,
            600,
            None,
            1920,
            1080,
            layout="framed_center",
            frame="none",
            explicit_box=[100, 50, 1700, 1050],
            allow_upscale=True,
        )
        self.assertGreater(res_override["upscale"], 1.25)
        self.assertLessEqual(res_override["upscale"], 1.50 + 1e-4)
        self.assertIn("upscale_override", res_override["flags"])

        # P1-C 护栏：allow_upscale=False 时即使强传 max_upscale=3.0 也硬钳位在 1.25x
        res_bypass_framed = media.resolve_adaptive_frame(
            640, 360, None, 1920, 1080, layout="framed_center", area=0.60, max_upscale=3.0, allow_upscale=False
        )
        self.assertLessEqual(res_bypass_framed["upscale"], 1.25 + 1e-4)
        res_bypass_full = media.resolve_adaptive_frame(
            640, 360, None, 1920, 1080, layout="full", allow_fullbleed=True, max_upscale=3.0, allow_upscale=False
        )
        self.assertEqual(res_bypass_full["layout"], "framed_center")
        self.assertLessEqual(res_bypass_full["upscale"], 1.25 + 1e-4)
        # allow_upscale=True 且 max_upscale=3.0 亦受 1.50x 硬顶保护
        res_bypass_override = media.resolve_adaptive_frame(
            640, 360, None, 1920, 1080, layout="framed_center", area=0.60, max_upscale=3.0, allow_upscale=True
        )
        self.assertLessEqual(res_bypass_override["upscale"], 1.50 + 1e-4)

    # 8. scaffold._discover_project_media 必须用 PIL 探测图片真实像素（非 0x0）
    def test_scaffold_probes_image_dims(self) -> None:
        img = self.proj / "assets" / "own" / "screen_1440.jpg"
        _make_test_image(img, (1440, 900))
        discovered = scaffold._discover_project_media(self.proj)
        self.assertEqual(len(discovered), 1)
        self.assertEqual(discovered[0]["width"], 1440)
        self.assertEqual(discovered[0]["height"], 900)

    # 9. scaffold 输出的 ken_burns 键名为 rate_per_sec / focus，且默认 layout/frame 为 auto 并保留 framed_media_callout
    def test_scaffold_ken_burns_keys_rate_per_sec_focus(self) -> None:
        _make_test_image(self.proj / "assets" / "own" / "ui_shot.jpg", (1440, 900))
        subs = [
            {"start": 0.0, "end": 5.0, "text": "先看真实效果对比"},
            {"start": 5.0, "end": 10.0, "text": "实机界面非常清晰流畅"},
            {"start": 10.0, "end": 15.0, "text": "三步拆解核心原理架构"},
            {"start": 15.0, "end": 20.0, "text": "记住这个关键结论"},
        ]
        (self.proj / "subtitles.json").write_text(json.dumps(subs, ensure_ascii=False), encoding="utf-8")
        scaffold.generate_storyboard_scaffold(self.proj, aesthetic="gallery_white", overwrite=True)
        sb = json.loads((self.proj / "storyboard.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(sb["media_clips"]), 1)
        mc = sb["media_clips"][0]
        self.assertEqual(mc["layout"], "auto")
        self.assertEqual(mc["frame"], "auto")
        self.assertNotIn("box", mc)
        kb = mc["ken_burns"]
        self.assertIn("rate_per_sec", kb)
        self.assertIn("focus", kb)
        self.assertNotIn("zoom_rate", kb)
        self.assertNotIn("pan", kb)
        # 有媒体时不再跳过舞台文字，必须生成 media_sandwich 夹心镜头
        sandwich_scenes = [s for s in sb["scenes"] if s.get("layer") == "media_sandwich"]
        self.assertGreaterEqual(len(sandwich_scenes), 1)
        self.assertEqual(sandwich_scenes[0]["template"], "framed_media_callout")
        self.assertEqual(sandwich_scenes[0]["data"]["clip_id"], mc["id"])

    # 10. scaffold 不再输出 sfx_cues 的 volume 键和盲目 _SFX_ROTATION 音效
    def test_scaffold_emits_no_volume_key_and_no_rotation_sfx(self) -> None:
        self.assertFalse(hasattr(scaffold, "_SFX_ROTATION"))
        subs = [
            {"start": 0.0, "end": 12.0, "text": "开场抛出一个反常识数据"},
            {"start": 12.0, "end": 25.0, "text": "传统做法为什么会彻底失效"},
            {"start": 25.0, "end": 38.0, "text": "看清底层结构以后效率提升十倍"},
            {"start": 38.0, "end": 50.0, "text": "最后总结三条可执行行动建议"},
        ]
        (self.proj / "subtitles.json").write_text(json.dumps(subs, ensure_ascii=False), encoding="utf-8")
        scaffold.generate_storyboard_scaffold(self.proj, aesthetic="archival_paper", overwrite=True)
        sb = json.loads((self.proj / "storyboard.json").read_text(encoding="utf-8"))
        self.assertEqual(sb["audio"]["sfx_cues"], [])
        self.assertEqual(sb["meta"]["audio"]["sfx_mode"], "auto")
        self.assertEqual(sb["audio"]["sfx_mode"], "auto")
        # 50s 应至少规划 1 次明暗翻转
        plan = sb["meta"]["polarity_plan"]
        self.assertGreaterEqual(len(plan), 2)
        # bgm_segments 保留合法 volume 键
        for seg in sb["audio"]["bgm_segments"]:
            self.assertIn("volume", seg)

    # 11. compose._compose_frame 必须将 stage_fg 前景像素绘制在画框媒体之上
    def test_compose_stage_fg_drawn_above_media(self) -> None:
        cw, ch = 640, 360
        img_path = self.proj / "assets" / "broll" / "blue_panel.jpg"
        # 纯蓝色媒体图（BGR = 220, 40, 20）
        _make_test_image(img_path, (640, 360), color=(20, 40, 220))
        sb = {
            "meta": {"width": cw, "height": ch, "fps": 30, "no_presenter": True},
            "person": [{"t": 0.0, "mode": "hidden"}],
            "media_clips": [
                {
                    "id": "m1",
                    "src": "assets/broll/blue_panel.jpg",
                    "start": 0.0,
                    "end": 4.0,
                    "layout": "framed_center",
                    "frame": "none",
                }
            ],
        }
        track = media.MediaClipTrack(self.proj, sb, duration=4.0, canvas_w=cw, canvas_h=ch, prepare_videos=False)
        try:
            bx0, by0, bx1, by1 = track.clips[0]["box_xyxy"]
            cx, cy = (bx0 + bx1) // 2, (by0 + by1) // 2

            # stage_bg 绿色底板
            stage_bg = np.full((ch, cw, 3), (30, 140, 30), dtype=np.uint8)
            src_frame = np.zeros((ch, cw, 3), dtype=np.uint8)
            # stage_fg 透明层：在媒体框中心绘制亮红色前景胶囊 (BGR = 10, 20, 250, A = 255)
            stage_fg = np.zeros((ch, cw, 4), dtype=np.uint8)
            stage_fg[cy - 12 : cy + 12, cx - 24 : cx + 24] = (10, 20, 250, 255)

            tl = compose._build_person_timeline(sb, cw, ch, cw, ch)
            st = compose._eval_person_state(tl, 1.5)
            sub_r = compose._SubtitleRenderer(cw, ch, hidden=True)
            final, _ = compose._compose_frame(
                stage_bg,
                src_frame,
                st,
                compose._MaskCache(),
                sub_r,
                None,
                {"cx": 0.5, "cy": 0.4, "size": 0.5},
                topbar_h=0,
                media_track=track,
                t=1.5,
                sequential=False,
                fg_frame=stage_fg,
            )
            # 前景胶囊中心必须为红色（压在蓝色媒体图之上！）
            center_px = final[cy, cx]
            self.assertGreater(int(center_px[2]), 220, f"前景红像素应压在媒体之上，实测 BGR={center_px}")
            self.assertLess(int(center_px[0]), 40)
            # 媒体框内非胶囊区域应为蓝色媒体图
            media_px = final[by0 + 20, bx0 + 20]
            self.assertGreater(int(media_px[0]), 180, f"媒体框内其余区域应显示蓝色媒体，实测 BGR={media_px}")
        finally:
            track.close()

    # 12. graphics.prepare_storyboard_payload 注入契约 X3 _media_layout 与契约 X4 _stage_video
    def test_media_layout_injection_shape(self) -> None:
        img = self.proj / "assets" / "broll" / "demo_hd.jpg"
        _make_test_image(img, (1280, 720))
        sb = {
            "meta": {"width": 1920, "height": 1080, "fps": 30},
            "scenes": [
                {
                    "start": 0.0,
                    "end": 6.0,
                    "layer": "media_sandwich",
                    "template": "framed_media_callout",
                    "data": {"clip_id": "clip_03"},
                }
            ],
            "media_clips": [
                {
                    "id": "clip_03",
                    "src": "assets/broll/demo_hd.jpg",
                    "start": 1.0,
                    "end": 5.0,
                    "layout": "framed_center",
                    "frame": "monitor",
                    "box_keys": [
                        {"t": 3.5, "layout": "framed_left", "area": 0.24, "dur_ms": 333, "ease": "inout_cubic"}
                    ],
                }
            ],
        }
        payload, _ = graphics.prepare_storyboard_payload(sb, base_dir=self.proj, extract_stage_videos=False)
        self.assertIn("_media_layout", payload)
        self.assertIn("clip_03", payload["_media_layout"])
        entry = payload["_media_layout"]["clip_03"]
        for req_key in ("start", "end", "layout", "frame", "radius", "keys", "src_w", "src_h", "upscale"):
            self.assertIn(req_key, entry)
        self.assertEqual(entry["src_w"], 1280)
        self.assertEqual(entry["src_h"], 720)
        self.assertEqual(len(entry["keys"]), 2)
        k0, k1 = entry["keys"]
        self.assertEqual(len(k0["box"]), 4)
        self.assertEqual(len(k0["inner"]), 4)
        self.assertGreater(k0["box"][2], k0["box"][0])
        self.assertEqual(k1["dur_ms"], 333)
        self.assertEqual(k1["ease"], "inout_cubic")
        # 变位后应向左侧移动
        c0_x = (k0["box"][0] + k0["box"][2]) * 0.5
        c1_x = (k1["box"][0] + k1["box"][2]) * 0.5
        self.assertLess(c1_x, c0_x)

    # 13. Contract X1：tts.remap_storyboard_timings 递归重映射全部时间锚点并与 schema._TIME_FIELD_HINTS 一致
    def test_tts_remap_all_time_anchors_regex(self) -> None:
        # 交叉校验：schema._TIME_FIELD_HINTS 的每个键都必须被 tts.TIME_ANCHOR_KEY_RE 匹配
        for field in schema._TIME_FIELD_HINTS:
            self.assertIsNotNone(
                tts.TIME_ANCHOR_KEY_RE.match(field),
                f"schema._TIME_FIELD_HINTS 中的 '{field}' 未匹配 tts.TIME_ANCHOR_KEY_RE",
            )
        if hasattr(schema, "TIME_FIELD_PATTERN"):
            self.assertEqual(tts.TIME_ANCHOR_KEY_RE.pattern, schema.TIME_FIELD_PATTERN.pattern)

        old_subs = [
            {"start": 0.0, "end": 5.0, "text": "前半段测试台词内容"},
            {"start": 5.0, "end": 10.0, "text": "后半段测试台词内容"},
        ]
        # 新配音统一拉长 2 倍（10s -> 20s）
        new_subs = [
            {"start": 0.0, "end": 10.0, "text": "前半段测试台词内容"},
            {"start": 10.0, "end": 20.0, "text": "后半段测试台词内容"},
        ]
        sb = {
            "meta": {"polarity_plan": [{"start": 0.0, "end": 5.0, "polarity": "dark"}, {"start": 5.0, "end": 10.0, "polarity": "light"}]},
            "media_clips": [
                {
                    "id": "c1",
                    "src": "a.jpg",
                    "start": 1.0,
                    "end": 6.0,
                    "box_keys": [{"t": 4.0, "layout": "framed_left", "dur_ms": 333}],
                }
            ],
            "scenes": [
                {
                    "start": 0.0,
                    "end": 10.0,
                    "template": "kinetic_stamp_pop",
                    "data": {
                        "start_at": 1.0,
                        "eyebrow_at": 1.5,
                        "subline_at": 4.0,
                        "stagger_ms": 75,  # 时长不重映射
                        "dur": 0.5,  # 时长不重映射
                        "tokens": [{"text": "AI", "at": 2.0}, {"text": "剪辑", "at": 3.0}],
                        "counter": {"from": 0, "to": 100, "at": 1.0, "dur_ms": 1100, "exit_at": 5.0},
                        "nodes": [{"id": "a", "at": 2.5}],
                        "edges": [{"from": "a", "to": "b", "at": 3.5, "draw_ms": 800}],
                        "camera": {"keys": [{"t": 4.5, "zoom": 1.4}]},
                        "focus_keys": [{"t": 6.0, "focus": 1}],
                        "beats": [1.0, 2.0, 3.0],
                        "clicks": [2.0],
                        "roll_start": 4.0,
                    },
                }
            ],
            "audio": {
                "sfx_cues": [
                    {
                        "t": 3.0,
                        "name": "card_snap_crisp",
                        "steps": [2.0, 2.5, 3.0],
                        "layers": [{"name": "air_slide_soft", "offset_ms": -110, "gain": 0.6}],
                    }
                ]
            },
        }
        remapped = tts.remap_storyboard_timings(sb, old_subs, new_subs, old_duration=10.0, new_duration=20.0)
        d = remapped["scenes"][0]["data"]
        self.assertAlmostEqual(d["start_at"], 2.0, delta=0.35)
        self.assertAlmostEqual(d["eyebrow_at"], 3.0, delta=0.35)
        self.assertAlmostEqual(d["subline_at"], 8.0, delta=0.35)
        self.assertAlmostEqual(d["tokens"][0]["at"], 4.0, delta=0.35)
        self.assertAlmostEqual(d["tokens"][1]["at"], 6.0, delta=0.35)
        self.assertAlmostEqual(d["counter"]["exit_at"], 10.0, delta=0.35)
        self.assertAlmostEqual(d["nodes"][0]["at"], 5.0, delta=0.35)
        self.assertAlmostEqual(d["edges"][0]["at"], 7.0, delta=0.35)
        self.assertAlmostEqual(d["camera"]["keys"][0]["t"], 9.0, delta=0.35)
        self.assertAlmostEqual(d["focus_keys"][0]["t"], 12.0, delta=0.35)
        self.assertAlmostEqual(d["roll_start"], 8.0, delta=0.35)
        # 时长字段严格保持原值不重映射
        self.assertEqual(d["stagger_ms"], 75)
        self.assertEqual(d["dur"], 0.5)
        self.assertEqual(d["counter"]["dur_ms"], 1100)
        self.assertEqual(d["edges"][0]["draw_ms"], 800)
        # media_clips[].box_keys[].t 重映射，dur_ms 不动
        bk = remapped["media_clips"][0]["box_keys"][0]
        self.assertAlmostEqual(bk["t"], 8.0, delta=0.35)
        self.assertEqual(bk["dur_ms"], 333)
        # sfx_cues[].t 与 steps[] 重映射，layers[].offset_ms 相对偏移不动
        cue = remapped["audio"]["sfx_cues"][0]
        self.assertAlmostEqual(cue["t"], 6.0, delta=0.35)
        self.assertAlmostEqual(cue["steps"][0], 4.0, delta=0.35)
        self.assertEqual(cue["layers"][0]["offset_ms"], -110)

    # 14. stock 严格拒绝 < 960px 与无宽度小图，960-1279 标记 framed_only
    def test_stock_rejects_sub_960(self) -> None:
        small_img = self.proj / "tiny_800.jpg"
        mid_img = self.proj / "mid_1080.jpg"
        hd_img = self.proj / "hd_1600.jpg"
        _make_test_image(small_img, (800, 600))
        _make_test_image(mid_img, (1080, 720))
        _make_test_image(hd_img, (1600, 900))

        ok_s, _, _, _ = stock.validate_downloaded_image(small_img)
        self.assertFalse(ok_s)
        self.assertFalse(small_img.exists(), "不达标小图下载后必须自动删除")

        ok_m, mw, _, m_framed = stock.validate_downloaded_image(mid_img)
        self.assertTrue(ok_m)
        self.assertEqual(mw, 1080)
        self.assertTrue(m_framed)

        ok_h, hw, _, h_framed = stock.validate_downloaded_image(hd_img)
        self.assertTrue(ok_h)
        self.assertEqual(hw, 1600)
        self.assertFalse(h_framed)

        # Openverse mock：width=None 且真实图只有 640x480 必须被拦截并删档
        out_dir = self.proj / "ov_out"
        out_dir.mkdir(parents=True, exist_ok=True)
        fake_resp = {
            "results": [
                {"url": "https://example.com/tiny.jpg", "width": None, "height": None, "license": "cc0"},
                {"url": "https://example.com/ok.jpg", "width": 0, "height": 0, "license": "cc0"},
            ]
        }

        def _fake_dl(url, d, stem, **kw):
            p = d / f"{stem}.jpg"
            _make_test_image(p, (640, 480) if "tiny" in url else (1024, 680))
            return p

        with mock.patch.object(stock, "_get_json", return_value=fake_resp), mock.patch.object(stock, "_download", side_effect=_fake_dl):
            items = stock._fetch_openverse("test", "image", 2, out_dir)
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["width"], 1024)
        self.assertTrue(items[0]["framed_only"])

    # 15. QA media_upscale_guard：>1.30 warn、>1.50 fail，ambient_bg 豁免
    def test_qa_media_upscale_guard_warn_fail(self) -> None:
        # 1.20x -> pass
        c_ok = qa.evaluate_media_framing_checks([
            {"id": "c1", "layout": "framed_center", "upscale": 1.20, "effective_upscale": 1.22, "area_ratio": 0.34, "fit": "contain", "crop_loss": 0.0, "src_width": 1280, "flags": []}
        ])
        by_id = {c["id"]: c for c in c_ok}
        self.assertEqual(by_id["media_upscale_guard"]["severity"], "pass")

        # 1.27x (> 1.25 清晰红线) -> warn
        c_warn_127 = qa.evaluate_media_framing_checks([
            {"id": "c2a", "layout": "framed_center", "upscale": 1.27, "effective_upscale": 1.27, "area_ratio": 0.34, "fit": "contain", "crop_loss": 0.0, "src_width": 960, "flags": ["upscale_override"]}
        ])
        self.assertEqual({c["id"]: c for c in c_warn_127}["media_upscale_guard"]["severity"], "warn")

        # 1.38x -> warn
        c_warn = qa.evaluate_media_framing_checks([
            {"id": "c2", "layout": "framed_center", "upscale": 1.38, "effective_upscale": 1.38, "area_ratio": 0.34, "fit": "contain", "crop_loss": 0.0, "src_width": 960, "flags": ["upscale_override"]}
        ])
        self.assertEqual({c["id"]: c for c in c_warn}["media_upscale_guard"]["severity"], "warn")

        # 1.65x -> fail
        c_fail = qa.evaluate_media_framing_checks([
            {"id": "c3", "layout": "framed_center", "upscale": 1.65, "effective_upscale": 1.65, "area_ratio": 0.34, "fit": "contain", "crop_loss": 0.0, "src_width": 640, "flags": []}
        ])
        self.assertEqual({c["id"]: c for c in c_fail}["media_upscale_guard"]["severity"], "fail")

        # ambient_bg 即使 2.5x 也豁免
        c_amb = qa.evaluate_media_framing_checks([
            {"id": "bg1", "layout": "ambient_bg", "upscale": 2.5, "effective_upscale": 2.5, "area_ratio": 1.0, "fit": "cover", "crop_loss": 0.0, "src_width": 800, "flags": ["ambient_bg"]}
        ])
        self.assertEqual({c["id"]: c for c in c_amb}["media_upscale_guard"]["severity"], "pass")

    # 16. QA 视觉配比口径：面积 >= 0.12 的画框媒体计入真实影像占比，不误判为纯代码
    def test_qa_framed_media_counts_toward_mix(self) -> None:
        img = self.proj / "assets" / "broll" / "framed_pic.jpg"
        _make_test_image(img, (1280, 720))
        sb = {
            "meta": {"width": 1920, "height": 1080, "no_presenter": True},
            "person": [{"t": 0.0, "mode": "hidden"}],
            "scenes": [
                {"start": 0.0, "end": 5.0, "layer": "media_sandwich", "template": "framed_media_callout", "data": {"clip_id": "c1"}},
                {"start": 5.0, "end": 10.0, "template": "kinetic_stamp_pop", "data": {}},
            ],
            "media_clips": [
                {"id": "c1", "src": "assets/broll/framed_pic.jpg", "start": 0.0, "end": 5.0, "layout": "framed_center"}
            ],
        }
        norm = media.normalize_media_clips(self.proj, sb, duration=10.0)
        self.assertGreaterEqual(norm[0]["area_ratio"], 0.24)
        mix = qa.compute_visual_mix_metrics(self.proj, sb, duration=10.0, norm_clips=norm)
        self.assertAlmostEqual(mix["photo_or_receipt_ratio"], 0.5, delta=0.05)
        self.assertAlmostEqual(mix["pure_code_ratio"], 0.5, delta=0.05)

    # 17. framecache 抽帧与二次命中复用（Contract X4）
    def test_framecache_extract_and_reuse(self) -> None:
        vid = self.proj / "sample_stage.mp4"
        _make_test_video(vid, dur=1.0, w=1280, h=720, with_audio=False)
        cache_root = self.proj / "cache_stage_video"

        info1 = framecache.extract_video_frames(vid, fps=10, max_w=640, cache_root=cache_root)
        self.assertEqual(info1["fps"], 10)
        self.assertEqual(info1["pattern"], "frame_%05d.jpg")
        self.assertGreaterEqual(info1["count"], 8)
        self.assertLessEqual(info1["w"], 640)
        self.assertTrue((info1["dir"] / "frame_00001.jpg").is_file())
        self.assertTrue(framecache.frame_uri_pattern(info1).startswith("file:///"))

        # 第二次调用应直接命中缓存（不再触发 subprocess.run）
        with mock.patch("koubo.framecache.subprocess.run", side_effect=AssertionError("应命中缓存而非重抽")):
            info2 = framecache.extract_video_frames(vid, fps=10, max_w=640, cache_root=cache_root)
        self.assertEqual(info2["dir"], info1["dir"])
        self.assertEqual(info2["count"], info1["count"])

    # 18. 契约 X3 冻结缓动与 box_keys 插值精确性
    def test_box_keys_easing_formulas_match_contract_x3(self) -> None:
        for name in ("linear", "out_cubic", "inout_cubic", "out_quart", "out_back"):
            self.assertAlmostEqual(media.eval_easing(name, 0.0), 0.0, places=5)
            self.assertAlmostEqual(media.eval_easing(name, 1.0), 1.0, places=5)
        self.assertAlmostEqual(media.eval_easing("linear", 0.5), 0.5, places=6)
        self.assertAlmostEqual(media.eval_easing("out_cubic", 0.5), 1.0 - 0.5**3, places=6)
        self.assertAlmostEqual(media.eval_easing("inout_cubic", 0.25), 4 * (0.25**3), places=6)
        self.assertAlmostEqual(media.eval_easing("out_quart", 0.5), 1.0 - 0.5**4, places=6)
        # out_back 在中后段过冲 > 1.0
        self.assertGreater(media.eval_easing("out_back", 0.65), 1.0)

        keys = [
            {"t": 0.0, "box": [400, 200, 1400, 800], "inner": [400, 200, 1400, 800]},
            {"t": 2.0, "box": [100, 200, 700, 600], "inner": [100, 200, 700, 600], "dur_ms": 400, "ease": "linear"},
        ]
        b_pre, _ = media.eval_clip_box_at(keys, 1.0)
        b_mid, _ = media.eval_clip_box_at(keys, 2.2)
        b_end, _ = media.eval_clip_box_at(keys, 3.0)
        self.assertEqual(b_pre, [400.0, 200.0, 1400.0, 800.0])
        self.assertAlmostEqual(b_mid[0], 250.0, places=3)
        self.assertEqual(b_end, [100.0, 200.0, 700.0, 600.0])

    # 19. 6 种新令牌化框体全链路渲染无报错
    def test_six_frame_styles_render_without_error(self) -> None:
        img = self.proj / "assets" / "broll" / "frame_test.jpg"
        _make_test_image(img, (1280, 720), (80, 140, 200))
        for frame_style in ("mat", "glass", "browser", "monitor", "polaroid", "device_phone"):
            sb = {
                "meta": {"width": 960, "height": 540, "aesthetic": "archival_paper"},
                "scenes": [{"start": 0.0, "end": 3.0, "theme": "light", "template": "title_card"}],
                "media_clips": [
                    {
                        "id": f"f_{frame_style}",
                        "src": "assets/broll/frame_test.jpg",
                        "start": 0.0,
                        "end": 3.0,
                        "layout": "device_phone" if frame_style == "device_phone" else "framed_center",
                        "frame": frame_style,
                        "window_title": "demo.app",
                        "status_badge": "LIVE",
                        "caption": "档案实拍",
                    }
                ],
            }
            track = media.MediaClipTrack(self.proj, sb, duration=3.0, canvas_w=960, canvas_h=540, prepare_videos=False)
            try:
                canvas = np.full((540, 960, 3), 240, dtype=np.uint8)
                ok = track.render_layer(canvas, 1.5, "over_stage", sequential=False)
                self.assertTrue(ok, f"frame_style={frame_style} should render on over_stage")
                self.assertGreater(float(np.std(canvas)), 5.0)
            finally:
                track.close()

    # 20. QA too_small / crop_loss / fullbleed_lowres / polarity_flip_count 门禁校验
    def test_qa_framing_too_small_crop_loss_and_fullbleed_lowres(self) -> None:
        # 250px 超小图：250 * 1.25 = 312.5 < 0.22 * 1920 = 422.4 -> too_small fail
        res_tiny = media.resolve_adaptive_frame(250, 200, None, 1920, 1080, layout="framed_center")
        self.assertIn("too_small", res_tiny["flags"])

        checks = qa.evaluate_media_framing_checks([
            {
                "id": "tiny",
                "layout": "framed_center",
                "upscale": 1.25,
                "effective_upscale": 1.25,
                "area_ratio": 0.03,
                "fit": "cover",
                "crop_loss": 0.55,
                "src_width": 250,
                "flags": ["too_small"],
            },
            {
                "id": "low_full",
                "layout": "full",
                "upscale": 1.2,
                "effective_upscale": 1.2,
                "area_ratio": 1.0,
                "fit": "cover",
                "crop_loss": 0.0,
                "src_width": 1280,
                "flags": [],
            },
        ])
        by_id = {c["id"]: c for c in checks}
        self.assertEqual(by_id["media_too_small"]["severity"], "fail")
        self.assertEqual(by_id["media_crop_loss_guard"]["severity"], "warn")
        self.assertEqual(by_id["media_area_band"]["severity"], "warn")
        self.assertEqual(by_id["fullbleed_lowres"]["severity"], "fail")

    # 21. CLI catalog --count 返回实时整数 & inline storyboard subtitles 兜底读取
    def test_cli_catalog_count_outputs_integer(self) -> None:
        proc = subprocess.run(
            [sys.executable, str(ROOT_DIR / "make_video.py"), "catalog", "--count"],
            cwd=str(ROOT_DIR),
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )
        val = int(proc.stdout.strip())
        self.assertGreaterEqual(val, 57)

        # 验证无 subtitles.json 时，_load_project_inputs 能读取 storyboard 内联 subtitles
        sb_inline = {
            "meta": {"no_presenter": True, "duration": 6.0},
            "subtitles": [{"start": 0.0, "end": 3.0, "text": "内联字幕读取验证"}],
            "scenes": [],
        }
        (self.proj / "storyboard.json").write_text(json.dumps(sb_inline, ensure_ascii=False), encoding="utf-8")
        _, subs_loaded, cut_p = compose._load_project_inputs(self.proj, allow_missing_cut_if_no_presenter=True)
        self.assertIsNone(cut_p)
        self.assertEqual(len(subs_loaded), 1)
        self.assertEqual(subs_loaded[0]["text"], "内联字幕读取验证")

    # 22. 回归测试：render_final_video 必须将 stage_fg 前景透明通道合成在 media_sandwich 媒体之上
    def test_render_final_video_composites_stage_fg_over_media_sandwich(self) -> None:
        cw, ch, fps, dur = 320, 180, 15, 0.4
        cut_mp4 = self.proj / "cut.mp4"
        _make_test_video(cut_mp4, dur=dur, w=cw, h=ch, with_audio=True)
        media_img = self.proj / "assets" / "own" / "blue_panel.png"
        _make_test_image(media_img, (320, 180), color=(20, 40, 220))  # RGB -> BGR=(220,40,20)

        sb = {
            "meta": {"width": cw, "height": ch, "fps": fps, "no_presenter": True, "aesthetic": "editorial_mono", "topbar_height": 0},
            "person": [{"t": 0.0, "mode": "hidden"}],
            "media_clips": [
                {
                    "id": "c_mid",
                    "src": "assets/own/blue_panel.png",
                    "start": 0.0,
                    "end": dur,
                    "layout": "framed_center",
                    "frame": "none",
                    "area": 0.40,
                    "anchor": [0.5, 0.5],
                    "fade_in": 0.0,
                    "fade_out": 0.0,
                    "ken_burns": False,
                }
            ],
            "scenes": [
                {
                    "id": "s_sand",
                    "start": 0.0,
                    "end": dur,
                    "theme": "dark",
                    "layer": "media_sandwich",
                    "template": "framed_media_callout",
                    "data": {"clip_id": "c_mid", "pills": [{"text": "FG", "at": 0.0}]},
                }
            ],
        }
        (self.proj / "storyboard.json").write_text(json.dumps(sb, ensure_ascii=False), encoding="utf-8")
        (self.proj / "subtitles.json").write_text("[]", encoding="utf-8")

        def _fake_gfx_iter(_sb, times, **_kw):
            bg = np.full((ch, cw, 3), 18, dtype=np.uint8)
            for _t in times:
                yield bg.copy()

        def _fake_fg_frames(_sb, times, intervals, **_kw):
            fg = np.zeros((ch, cw, 4), dtype=np.uint8)
            # 在画布正中（完全位于 framed_center 蓝色媒体框内）绘制不透明纯绿前景块
            fg[ch // 2 - 20 : ch // 2 + 20, cw // 2 - 30 : cw // 2 + 30] = (0, 255, 0, 255)
            return {round(float(t), 4): fg.copy() for t in times}

        def _fake_audio(_cut_p, _sb, out_wav, **_kw):
            import wave

            wav_p = Path(out_wav)
            wav_p.parent.mkdir(parents=True, exist_ok=True)
            with wave.open(str(wav_p), "wb") as wf:
                wf.setnchannels(2)
                wf.setsampwidth(2)
                wf.setframerate(48000)
                wf.writeframes(b"\x00\x00\x00\x00" * int(48000 * dur))
            return {
                "audio_path": str(wav_p),
                "stems": {},
                "bgm_enabled": False,
                "sfx_count": 0,
                "sfx_types_used": 0,
                "sfx_peak_level": 0.0,
                "peak_level": 0.0,
            }

        with (
            mock.patch.object(compose, "render_graphics_frames", side_effect=_fake_gfx_iter),
            mock.patch.object(compose, "render_stage_fg_frames", side_effect=_fake_fg_frames),
            mock.patch.object(compose, "render_ar_depth_pass_frames", return_value={}),
            mock.patch.object(compose, "render_mixed_audio", side_effect=_fake_audio),
        ):
            res = compose.render_final_video(self.proj, use_cache=False)

        out_mp4 = Path(res["output_path"])
        self.assertTrue(out_mp4.is_file())
        cap = cv2.VideoCapture(str(out_mp4))
        ok, frame = cap.read()
        cap.release()
        self.assertTrue(ok and frame is not None)
        # 画布正中必须为前景绿色（而非被蓝色媒体框盖住）
        cb, cg, cr = [int(v) for v in frame[ch // 2, cw // 2]]
        self.assertGreater(cg, 180, f"expected stage_fg green above framed media, got BGR=({cb},{cg},{cr})")
        self.assertLess(cb, 80, f"expected stage_fg green not blue media, got BGR=({cb},{cg},{cr})")


if __name__ == "__main__":
    unittest.main(verbosity=2)
