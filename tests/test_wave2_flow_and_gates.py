"""里程碑 2（Wave 2）回归测试：单一真相流转、动静指纹解耦、Q1/Q2 统一门禁。"""

from __future__ import annotations

import json
import math
import struct
import subprocess
import sys
import tempfile
import unittest
import wave
from argparse import Namespace
from pathlib import Path
from unittest import mock

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from koubo import (  # noqa: E402
    acceptance_gate,
    audio,
    camera,
    compose,
    editorial,
    lexicon,
    lookdev,
    matcher,
    media,
    qa,
    roughcut,
    scaffold,
    speech_sync,
    stock,
    tts,
    visual_script,
)
from koubo.config import STAGE_HTML_PATH, resolve_ffmpeg_binaries  # noqa: E402


def _ffmpeg() -> str:
    ffmpeg_bin, _ = resolve_ffmpeg_binaries()
    return ffmpeg_bin


def _make_video(path: Path, dur: float = 2.0, w: int = 640, h: int = 360, *, color: str | None = None) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    src = f"color=c={color}:s={w}x{h}:r=30:d={dur}" if color else f"testsrc2=size={w}x{h}:rate=30:duration={dur}"
    subprocess.run(
        [
            _ffmpeg(), "-y", "-v", "error", "-f", "lavfi", "-i", src,
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-an", str(path),
        ],
        check=True,
    )
    return path


def _make_image(path: Path, size: tuple[int, int] = (1280, 720), color: tuple[int, int, int] = (30, 80, 140)) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, color).save(path, quality=92)
    return path


def _write_tone_wav(path: Path, total_sec: float = 4.0, sr: int = 16000) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    n = int(round(total_sec * sr))
    samples = [int(11000 * math.sin(2.0 * math.pi * 220.0 * i / sr)) for i in range(n)]
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(struct.pack(f"<{n}h", *samples))
    return path


def _write_srt(path: Path, entries: list[tuple[float, float, str]]) -> Path:
    def ts(t: float) -> str:
        ms = int(round(t * 1000))
        h, ms = divmod(ms, 3600000)
        m, ms = divmod(ms, 60000)
        s, ms = divmod(ms, 1000)
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

    blocks = []
    for idx, (a, b, text) in enumerate(entries, start=1):
        blocks.append(f"{idx}\n{ts(a)} --> {ts(b)}\n{text}\n")
    path.write_text("\n".join(blocks), encoding="utf-8")
    return path


class Wave2FlowAndGatesTest(unittest.TestCase):
    def test_live_footage_defaults(self) -> None:
        subs = [{"start": i * 5, "end": i * 5 + 5, "text": line}
                for i, line in enumerate(["看现场。", "走进车间。", "只花5秒。", "看结果。"])]
        slots = matcher.analyze_content_slots(subs)
        self.assertEqual(slots[2]["visual_intent"]["intent"], "data_impact")
        for slot in slots:
            self.assertEqual(slot["recommended_broll"]["prefer_kind"], "video")
            self.assertEqual(slot["recommended_broll"]["prefer_layout"], "full")

    def test_scaffold_live_cut_and_still(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            proj = Path(td)
            _make_video(proj / "assets/own/a.mp4", w=1920, h=1080, color="orange")
            _make_image(proj / "assets/own/b.jpg", (1920, 1080))
            subs = [{"start": 0, "end": 5, "text": "走进车间。"}, {"start": 5, "end": 10, "text": "看细节。"}]
            (proj / "subtitles.json").write_text(json.dumps(subs), encoding="utf-8")
            sb = scaffold.generate_scaffold(proj, no_presenter=True, write=False)["storyboard"]
            video, still = media.normalize_media_clips(proj, sb, 10, topbar_h=0)
            self.assertEqual((video["layout"], video["frame"]), ("full", "none"))
            self.assertEqual(media._eval_enter_exit_transform(video, 0), (1, 0, 0, 1, 1))
            self.assertEqual((video["brightness"], video["dim"], video["blur_sigma"],
                              video["vignette"], video["desaturate"]), (1, 0, 0, False, 0))
            pixels = np.random.default_rng(1).integers(0, 256, (1080, 1920, 3), dtype=np.uint8)
            canvas = np.zeros_like(pixels)
            media.composite_media_clip(canvas, pixels, video, 1.0, media._RoundedMaskCache())
            np.testing.assert_array_equal(canvas, pixels)
            self.assertEqual(still["ken_burns_rate"], 0)
            self.assertEqual(compose._build_subtitle_renderer(1920, 1080, sb["meta"]).style, "minimal_low")

    def test_no_presenter_full_chain_tts_lookdev_visual_script(self) -> None:
        with tempfile.TemporaryDirectory(prefix="koubo_w2_np_") as td:
            proj = Path(td) / "np_proj"
            (proj / "output").mkdir(parents=True)
            # 暗色占位底片（旧逻辑会把它当出镜帧采样出 #0B0E17）
            dark_png = proj / "dark_frame.png"
            Image.new("RGB", (1280, 720), (11, 14, 23)).save(dark_png)
            subprocess.run(
                [
                    _ffmpeg(), "-y", "-v", "error", "-loop", "1", "-framerate", "30",
                    "-i", str(dark_png), "-t", "4", "-pix_fmt", "yuv420p",
                    "-c:v", "libx264", str(proj / "cut.mp4"),
                ],
                check=True,
            )

            def fake_synth(spoken_text, out_wav_path, *, out_srt_path=None, **kwargs):
                _write_tone_wav(Path(out_wav_path), total_sec=4.0)
                if out_srt_path is not None:
                    _write_srt(
                        Path(out_srt_path),
                        [(0.0, 1.8, "纯配音第一句测试"), (2.0, 3.8, "纯配音第二句收尾")],
                    )
                return {
                    "provider": "volcengine_ark",
                    "model": "mock-seed-audio",
                    "request_id": "mock",
                    "voice": "云舟 2.0",
                    "voice_ref": "speaker://mock",
                    "style": "blogger_sharp",
                    "speech_rate": 0,
                    "sample_rate": 16000,
                    "lead_trim_sec": 0.0,
                    "duration_sec": 4.0,
                    "has_srt": True,
                    "wav_path": str(out_wav_path),
                    "srt_path": str(out_srt_path),
                    "usage": {},
                }

            with mock.patch.object(tts, "synthesize_ark_seed_audio", side_effect=fake_synth):
                tts.generate_project_voiceover(
                    proj,
                    text="纯配音第一句测试\n纯配音第二句收尾",
                    no_presenter=True,
                    create_blank_video=False,
                    sync_storyboard=False,
                    backup_existing=False,
                )

            probe = json.loads((proj / "probe.json").read_text(encoding="utf-8"))
            timing = json.loads((proj / "tts_timing.json").read_text(encoding="utf-8"))
            self.assertIs(probe.get("no_presenter"), True)
            self.assertIs(timing.get("no_presenter"), True)

            brief = lookdev.extract_material_palette(proj)
            self.assertIsNone(brief.get("presenter_color_profile"))
            self.assertIn("纯配音无出镜", brief.get("presenter_color_profile_note", ""))
            self.assertNotIn("#0B0E17", json.dumps(brief, ensure_ascii=False))

            init_res = visual_script.init_visual_script(proj, overwrite=True)
            vs = init_res["visual_script"]
            self.assertIs(vs["meta"]["no_presenter"], True)
            self.assertEqual(vs["style_contract"]["subtitle_style"], "minimal_low")

            # 旧分镜仅为占位 full 时，compile 必须强制同步为 hidden
            old_sb = {
                "meta": {"width": 1280, "height": 720, "duration": 4.0},
                "person": [{"t": 0.0, "mode": "full"}],
                "scenes": [],
            }
            (proj / "storyboard.json").write_text(json.dumps(old_sb, ensure_ascii=False), encoding="utf-8")
            visual_script.compile_visual_script(proj, write_storyboard=True, strict=False)
            sb = json.loads((proj / "storyboard.json").read_text(encoding="utf-8"))
            self.assertEqual(sb["person"], [{"t": 0.0, "mode": "hidden"}])

    def test_visual_script_compile_merge_passthrough_palette_and_editplan(self) -> None:
        with tempfile.TemporaryDirectory(prefix="koubo_w2_comp_") as td:
            proj = Path(td) / "comp_proj"
            (proj / "output").mkdir(parents=True)
            _write_tone_wav(proj / "voice_master.wav", total_sec=8.0)
            subs = [
                {"start": 0.0, "end": 2.0, "text": "开场抛出核心问题"},
                {"start": 2.0, "end": 4.0, "text": "数据证明效率翻倍"},
                {"start": 4.0, "end": 6.0, "text": "机制拆解三个步骤"},
                {"start": 6.0, "end": 8.0, "text": "收尾金句留白呼吸"},
            ]
            (proj / "subtitles.json").write_text(json.dumps(subs, ensure_ascii=False), encoding="utf-8")

            vs = {
                "version": 1,
                "project": proj.name,
                "meta": {
                    "aspect": "16:9",
                    "duration": 8.0,
                    "production_mode": "hybrid_talking_head",
                    "no_presenter": False,
                    "editing_style": "xiaolin",
                    "broll_waiver": {"approved_by_user": True, "reason": "用户批准纯设计演示"},
                },
                "style_contract": {
                    "name": "new_look",
                    "bg_light": "#FFFFFF",
                    "bg_dark": "#0A0A0A",
                    "surface": "#F5F5F5",
                    "surface_dark": "#1A1A1A",
                    "ink": "#111111",
                    "ink_dark": "#FAFAFA",
                    "accent": "#FF5500",
                    "subtitle_style": "capsule_dark",
                },
                "art_direction": {
                    "concept": "黑白高对比编辑设计",
                    "material_and_lighting": "哑光纸面与硬朗侧光",
                    "film_style_refs": ["fh_08_bauhaus"],
                    "palette": {
                        "dominant_60": "#0A0A0A",
                        "structure_30": "#1A1A1A",
                        "accent_10": "#FF5500",
                    },
                },
                "audio_skeleton": {
                    "bgm_style": "clean_minimal",
                    "master_profile": "viral_explainer",
                    "silence_notes": "结尾金句留白呼吸",
                    "silence_scenes": ["s04"],
                },
                "no_edit": [
                    {"at": "收尾", "why": "留白呼吸"},
                    {"shot_id": "s02", "reason": "数据留白"},
                    {"scene_id": "s03", "reason": "机制留白"},
                    {"id": "s04", "reason": "收尾留白"},
                ],
                "shots": [
                    {
                        "id": "s01", "start": 0.0, "end": 2.0, "said": subs[0]["text"],
                        "polarity": "light", "director_note": "括号导演备注",
                        "visual_vision": "黑白大字开场居中砸落并快速稳定",
                        "camera_and_lighting": "硬切开场，侧逆光勾边",
                        "focus_zooms": [{"at": 0.5, "target": [0.54, 0.48], "zoom": 1.12}],
                        "lexicon_refs": ["#001"],
                        "attention": {
                            "expect": "问题是什么", "focus": "居中大字", "before": "空白画面",
                            "cue": "c1", "after": "大字落稳", "handoff": "切入数据",
                        },
                        "speech_cues": [{
                            "id": "c1", "at_word": "", "t": 1.0, "local_t": 1.0,
                            "duration": 0.4, "action": "大字盖章落定",
                        }],
                        "asset_needs": [{"kind": "free_canvas", "desc": "自由画布"}],
                    },
                    {
                        "id": "s02", "start": 2.0, "end": 4.0, "said": subs[1]["text"],
                        "polarity": "dark", "visual_vision": "暗底对比柱图与巨型数字翻倍",
                        "camera_and_lighting": "局部聚焦推近数字",
                        "lexicon_refs": ["#004"],
                        "attention": {
                            "expect": "涨了多少", "focus": "巨型数字", "before": "空柱图",
                            "cue": "c2", "after": "数字翻倍", "handoff": "转入机制",
                        },
                        "speech_cues": [{
                            "id": "c2", "at_word": "", "t": 3.0, "local_t": 1.0,
                            "duration": 0.4, "action": "数字滚动到位",
                        }],
                        "asset_needs": [{"kind": "free_canvas", "desc": "自由画布"}],
                    },
                    {
                        "id": "s03", "start": 4.0, "end": 6.0, "said": subs[2]["text"],
                        "polarity": "light", "visual_vision": "白底三步流程连线条逐段绘制",
                        "camera_and_lighting": "平稳构图清晰可读",
                        "lexicon_refs": ["#002"],
                        "attention": {
                            "expect": "怎么拆", "focus": "三步流程", "before": "空线稿",
                            "cue": "c3", "after": "三步连线完成", "handoff": "转入收尾",
                        },
                        "speech_cues": [{
                            "id": "c3", "at_word": "", "t": 5.0, "local_t": 1.0,
                            "duration": 0.4, "action": "流程连线推进",
                        }],
                        "asset_needs": [{"kind": "free_canvas", "desc": "自由画布"}],
                    },
                    {
                        "id": "s04", "start": 6.0, "end": 8.0, "said": subs[3]["text"],
                        "polarity": "dark", "visual_vision": "暗底金句收尾居中定格留白呼吸",
                        "camera_and_lighting": "静帧稳停阅读",
                        "lexicon_refs": ["#033"],
                        "asset_needs": [{"kind": "free_canvas", "desc": "自由画布"}],
                    },
                ],
            }
            (proj / "visual_script.json").write_text(json.dumps(vs, ensure_ascii=False), encoding="utf-8")
            old_sb = {
                "meta": {
                    "width": 1280, "height": 720, "duration": 8.0,
                    "style_contract": {
                        "name": "old", "bg_dark": "#000000", "custom_legacy": "keep",
                    },
                },
                "person": [{"t": 0.0, "mode": "full"}],
                "scenes": [{"id": "s01", "renderer": "s01", "start": 0.0, "end": 2.0, "data": {"keep": "yes"}}],
                "media_clips": [],
            }
            (proj / "storyboard.json").write_text(json.dumps(old_sb, ensure_ascii=False), encoding="utf-8")
            ep_resolved = {
                "events": [
                    {"id": "ev_ov", "layer": "overlay", "t": 2.5, "end": 3.2, "at": "", "show": "叠加数据卡", "why": "数据句"},
                    {"id": "ev_host", "layer": "host", "t": 3.0, "state": "side"},
                    {"id": "ev_cam", "layer": "camera", "t": 4.5, "end": 5.0, "zoom": 1.2, "target": [0.4, 0.5]},
                    {"id": "ev_stage", "layer": "camera", "t": 2.6, "camera_motion": {"kind": "directed",
                     "stops": [{"t": 0, "zoom": 1}, {"t": 0.6, "zoom": 1.1, "focusX": 650, "focusY": 420}]}},
                ],
                "no_edit": [{"t": 6.5, "at": "收尾", "why": "留白呼吸"}],
            }
            (proj / "edit_plan.resolved.json").write_text(json.dumps(ep_resolved, ensure_ascii=False), encoding="utf-8")

            visual_script.compile_visual_script(proj, write_storyboard=True, strict=False)
            sb = json.loads((proj / "storyboard.json").read_text(encoding="utf-8"))
            sc = sb["meta"]["style_contract"]
            self.assertEqual(sc["name"], "new_look")
            self.assertEqual(sc["bg_dark"], "#0A0A0A")
            self.assertEqual(sc["custom_legacy"], "keep")
            self.assertEqual(sc["subtitle_style"], "capsule_dark")
            self.assertTrue(sb["meta"]["broll_waiver"]["approved_by_user"])
            for key in ("bg", "ink", "card", "accent", "rim", "dominant_60", "structure_30", "accent_10"):
                self.assertTrue(sb["meta"]["palette"].get(key), f"缺失标准色板键 {key}: {sb['meta']['palette']}")
            self.assertEqual(sb["meta"]["palette"]["bg"], "#0A0A0A")
            self.assertEqual(sb["meta"]["palette"]["accent"], "#FF5500")
            self.assertEqual(len(sb["meta"].get("polarity_plan") or []), 4)
            self.assertEqual(sb["audio"].get("silence_notes"), "结尾金句留白呼吸")

            scenes_by_id = {s["id"]: s for s in sb["scenes"]}
            self.assertEqual(scenes_by_id["s01"]["theme"], "light")
            self.assertEqual(scenes_by_id["s02"]["theme"], "dark")
            self.assertEqual(scenes_by_id["s02"]["camera_motion"]["kind"], "directed")
            self.assertFalse(scenes_by_id["s02"].get("focus_zooms"))
            self.assertEqual(scenes_by_id["s01"]["polarity"], "light")
            self.assertEqual(scenes_by_id["s01"]["director_note"], "括号导演备注")
            self.assertEqual(scenes_by_id["s01"]["focus_zooms"][0]["target"], [0.54, 0.48])
            track = camera.normalize_camera_track(sb)
            self.assertEqual(camera.eval_camera_state(track, 0.4)["active"], 0)
            self.assertLess(camera.eval_camera_state(track, 0.6)["zoom"], 1.12)
            held = camera.eval_camera_state(track, 1.0)
            self.assertAlmostEqual(held["zoom"], 1.12)
            self.assertEqual(held, camera.eval_camera_state(track, 1.6))
            for bad in ({"at": 0.5}, {"at": 0.5, "target": [2, 0]}, {"at": 3, "target": [0.5, 0.5]}):
                vs["shots"][0]["focus_zooms"] = [bad]
                errors = visual_script.validate_visual_script(proj, script_data=vs)["errors"]
                self.assertTrue(any("实拍推近" in e for e in errors))
            self.assertTrue(scenes_by_id["s01"]["lexicon_resolved"]["motions"])
            self.assertTrue(scenes_by_id["s04"].get("sfx_silence"))
            self.assertTrue(scenes_by_id["s04"].get("no_edit"))
            # 顶层 no_edit 支持 shot_id / scene_id / id 三种幕号写法同步到对应幕
            self.assertTrue(scenes_by_id["s02"].get("no_edit"))
            self.assertTrue(scenes_by_id["s03"].get("no_edit"))
            self.assertTrue(sb["meta"]["no_edit"])
            self.assertEqual(qa._collect_meta_no_edit_scene_ids(sb), {"s02", "s03", "s04"})
            self.assertEqual(acceptance_gate._collect_meta_no_edit_scene_ids(sb), {"s02", "s03", "s04"})
            self.assertTrue(any(c.get("id") == "ev_ov" for c in scenes_by_id["s02"]["speech_cues"]))
            self.assertTrue(any(k.get("mode") == "panel" and abs(float(k.get("t", 0)) - 3.0) < 1e-6 for k in sb["person"]))
            self.assertTrue(any(fz.get("id") == "ev_cam" and abs(float(fz.get("zoom", 0)) - 1.2) < 1e-6 for fz in scenes_by_id["s03"].get("focus_zooms") or []))

            # compose 字幕样式兜底读取 style_contract.subtitle_style
            sub_r = compose._build_subtitle_renderer(
                1280, 720, {"style_contract": {"subtitle_style": "capsule_light"}}
            )
            self.assertEqual(sub_r.style, "capsule_light")

    def test_editorial_free_canvas_lexicon_and_numeral_matching(self) -> None:
        with tempfile.TemporaryDirectory(prefix="koubo_w2_ed_") as td:
            td_path = Path(td)
            script = td_path / "script.md"
            script.write_text(
                "---\n# 段落\n（推镜特写）今天用 20 倍效率(AI 工具)完成【开场备注】三件事。\n",
                encoding="utf-8",
            )
            cleaned = "".join(editorial.clean_script_lines(script))
            self.assertIn("今天用20倍效率完成三件事", cleaned.replace(" ", ""))
            for gone in ("推镜特写", "AI", "开场备注"):
                self.assertNotIn(gone, cleaned)

            entries = [
                {"spoken": "二十倍", "visual_notes": ["推镜特写"], "lexicon_ids": ["#001"]},
                {"spoken": "翻倍", "visual_notes": ["双柱对比图"], "lexicon_ids": ["#004"]},
            ]
            note1, _ = visual_script._match_director_notes_for_slot("效率做到20倍", entries)
            self.assertIn("推镜特写", note1)
            note2, _ = visual_script._match_director_notes_for_slot("效率直接翻倍", entries)
            self.assertIn("双柱对比图", note2)

            # 自由画布 speech_cues 计入叠层节拍 + 短幕停留检查不依赖旧 template
            (td_path / "subtitles.json").write_text(
                json.dumps([{"start": 0.0, "end": 4.0, "text": "自由画布节奏测试"}], ensure_ascii=False),
                encoding="utf-8",
            )
            sb = {
                "meta": {"aspect": "16:9", "no_presenter": True, "duration": 4.0, "editing_style": "xiaolin"},
                "audio": {"bgm_enabled": False, "sfx_cues": []},
                "person": [{"t": 0.0, "mode": "hidden"}],
                "scenes": [{
                    "id": "s01", "renderer": "s01", "start": 0.0, "end": 4.0, "data": {},
                    "speech_cues": [
                        {"id": "c1", "t": 1.2, "local_t": 1.2},
                        {"id": "c2", "t": 2.5, "local_t": 2.5},
                    ],
                }],
                "media_clips": [],
            }
            sb_path = td_path / "storyboard.json"
            sb_path.write_text(json.dumps(sb, ensure_ascii=False), encoding="utf-8")
            view = editorial._storyboard_to_resolved_view(sb_path, td_path)
            ovl_times = [float(e["t"]) for e in view["events"] if e.get("layer") == "overlay"]
            self.assertIn(1.2, ovl_times)
            self.assertIn(2.5, ovl_times)
            chk = editorial.check_edit_plan(sb_path, style="xiaolin", project_dir=td_path)
            overlays_row = next(r for r in chk["rows"] if "叠字叠图" in r["measure"])
            self.assertGreater(float(overlays_row["plan"] or 0.0), 0.0)

            sb_short = {
                "meta": {"aspect": "16:9", "no_presenter": True, "duration": 2.0},
                "audio": {"bgm_enabled": False, "sfx_cues": []},
                "person": [{"t": 0.0, "mode": "hidden"}],
                "scenes": [
                    {"id": "s1", "renderer": "s1", "start": 0.0, "end": 0.6, "data": {}},
                    {"id": "s2", "renderer": "s2", "start": 0.6, "end": 2.0, "data": {}},
                ],
                "media_clips": [],
            }
            sb_short_path = td_path / "short_sb.json"
            sb_short_path.write_text(json.dumps(sb_short, ensure_ascii=False), encoding="utf-8")
            (td_path / "scenes.js").write_text("// free canvas", encoding="utf-8")
            (td_path / "storyboard.json").write_text(json.dumps(sb_short, ensure_ascii=False), encoding="utf-8")
            rep = qa.run_qa_audit(td_path, mode="plan", strict=False)
            by_id = {c["id"]: c for c in rep["checks"]}
            self.assertEqual(by_id["editorial_text_dwell"]["severity"], "warn")

            # 词典缓存与建议/首 ID 剥离
            self.assertEqual(lexicon._load_json_cached.cache_info().maxsize, 8)
            sug = lexicon.suggest_for_speech("荷兰角倾斜镜头", limit=3)
            self.assertTrue(any(str(m.get("id") or "").startswith("cx") for m in sug["motions"]), sug["motions"])
            res = lexicon.resolve_lexicon_refs([
                "cx001 推镜", "fh_08_bauhaus 包豪斯", "C-001 极简",
            ])
            self.assertIn("cx001", [m["id"] for m in res["motions"]])
            self.assertIn("fh_08_bauhaus", [s["id"] for s in res["styles"]])
            self.assertIn("C-001", [s["id"] for s in res["styles"]])
            self.assertEqual(res["unresolved"], [])

    def test_visual_audio_hash_decouple_and_acceptance_staleness(self) -> None:
        import make_video

        with tempfile.TemporaryDirectory(prefix="koubo_w2_hash_") as td:
            proj = Path(td) / "hash_proj"
            (proj / "output").mkdir(parents=True)
            (proj / "scenes.js").write_text("window.KouboCanvas.defineScene('s01', () => null);", encoding="utf-8")
            (proj / "scenes.css").write_text(".scene-shell{}", encoding="utf-8")
            (proj / "subtitles.json").write_text("[]", encoding="utf-8")
            sb = {
                "meta": {"width": 1280, "height": 720, "duration": 2.0, "no_presenter": True},
                "audio": {"bgm_style": "clean_minimal", "sfx_cues": []},
                "person": [{"t": 0.0, "mode": "hidden"}],
                "scenes": [{"id": "s01", "renderer": "s01", "start": 0.0, "end": 2.0, "data": {}}],
                "media_clips": [],
            }
            sb_path = proj / "storyboard.json"
            sb_path.write_text(json.dumps(sb, ensure_ascii=False), encoding="utf-8")

            vh0 = qa.compute_visual_hash(proj, sb)
            ah0 = qa.compute_audio_hash(sb)
            # 写入引用当前 visual_hash 的 motion_audit（故意让后续 audio 修改刷新 storyboard mtime）
            ma_path = proj / "output" / "motion_audit.json"
            ma_path.write_text(json.dumps({
                "project": proj.name,
                "visual_hash": vh0,
                "scenes": [{
                    "scene_index": 0, "scene_id": "s01", "opening": True, "has_attention": False,
                    "pairs": [{"from": "OPEN", "to": "HOOK", "t": 0.4, "change_ratio": 0.03}],
                    "max_change_ratio": 0.03,
                }],
                "frozen_scenes": [],
            }), encoding="utf-8")

            sb_audio = json.loads(json.dumps(sb))
            sb_audio["audio"]["sfx_cues"] = [{"t": 0.5, "name": "wood_tap", "gain": 0.6}]
            sb_path.write_text(json.dumps(sb_audio, ensure_ascii=False), encoding="utf-8")
            self.assertEqual(qa.compute_visual_hash(proj, sb_audio), vh0)
            self.assertNotEqual(qa.compute_audio_hash(sb_audio), ah0)

            rep = qa.run_qa_audit(proj, mode="plan", strict=False)
            self.assertEqual((rep.get("metrics") or {}).get("motion_audit", {}).get("checked_scenes"), 1)
            self.assertEqual({c["id"]: c["severity"] for c in rep["checks"]}.get("attention_motion_alive"), "pass")

            # 改 scenes.js 立即使旧 visual_hash 失效
            (proj / "scenes.js").write_text("window.KouboCanvas.defineScene('s01', () => 'changed');", encoding="utf-8")
            self.assertNotEqual(qa.compute_visual_hash(proj, sb_audio), vh0)

            # 若 acceptance_audit.json 的 visual_hash 与当前画面一致且铁闸 3 实测 max_diff>=0.005，
            # qa 的 attention_motion_alive 应信任 4fps 真实光流证据，不误报静态 PPT。
            cur_vh = qa.compute_visual_hash(proj, sb_audio)
            (proj / "output" / "acceptance_audit.json").write_text(json.dumps({
                "status": "pass",
                "visual_hash": cur_vh,
                "gates": {
                    "gate3": {
                        "scene_verdicts": [{"scene_index": 0, "scene_id": "s01", "max_diff": 0.012}],
                    }
                },
            }, ensure_ascii=False), encoding="utf-8")
            ma_path.write_text(json.dumps({
                "project": proj.name,
                "visual_hash": cur_vh,
                "scenes": [{
                    "scene_index": 0, "scene_id": "s01", "opening": True, "has_attention": False,
                    "pairs": [{"from": "OPEN", "to": "HOOK", "t": 0.4, "change_ratio": 0.0}],
                    "max_change_ratio": 0.0,
                }],
                "frozen_scenes": ["s01"],
            }), encoding="utf-8")
            rep_conf = qa.run_qa_audit(proj, mode="plan", strict=False)
            self.assertEqual({c["id"]: c["severity"] for c in rep_conf["checks"]}.get("attention_motion_alive"), "pass")
            self.assertEqual(rep_conf["metrics"]["motion_audit"]["frozen_scenes"], [])
            self.assertEqual(rep_conf["metrics"]["motion_audit"]["gate3_motion_confirmed"], ["s01"])

            # acceptance_gate 写入 visual_hash
            fake_g1 = {"gate": "gate1_static_code", "status": "pass", "fail_count": 0, "warn_count": 0, "checks": []}
            fake_g2 = {"gate": "gate2_dom", "status": "pass", "fail_count": 0, "warn_count": 0, "checks": []}
            fake_g3 = {"gate": "gate3_motion", "status": "pass", "fail_count": 0, "warn_count": 0, "checks": []}
            fake_g4 = {"gate": "gate4_blind", "status": "pass", "fail_count": 0, "warn_count": 0, "checks": [], "total_score": 95}
            with mock.patch.object(acceptance_gate, "run_gate1_static_code_audit", return_value=fake_g1), \
                 mock.patch.object(acceptance_gate, "run_gates_2_and_3_runtime_audit", return_value=(fake_g2, fake_g3)), \
                 mock.patch.object(acceptance_gate, "evaluate_gate4_blind_review", return_value=fake_g4):
                acc = acceptance_gate.run_acceptance_gate(proj, write=True)
            audit_file = json.loads((proj / "output" / "acceptance_audit.json").read_text(encoding="utf-8"))
            self.assertEqual(audit_file.get("visual_hash"), qa.compute_visual_hash(proj, sb_audio))

            # cmd_render 检测到旧 acceptance_audit.visual_hash 过期会自动重跑验收，而 audio-only 修改不触发重跑
            (proj / "output" / "contact_sheet.jpg").write_bytes(b"fake")
            stale_audit = {**audit_file, "visual_hash": "stale-hash", "status": "pass", "blocking_reasons": []}
            (proj / "output" / "acceptance_audit.json").write_text(json.dumps(stale_audit), encoding="utf-8")
            fake_pass_report = {
                "status": "pass", "fail_count": 0, "warn_count": 0, "blocking_reasons": [],
                "visual_hash": qa.compute_visual_hash(proj, sb_audio),
                "gates": {
                    "gate1": fake_g1, "gate2": fake_g2, "gate3": fake_g3, "gate4": fake_g4,
                },
            }
            pass_qa = {
                "status": "pass", "score": 100, "fail_count": 0, "warn_count": 0, "pass_count": 1,
                "checks": [], "metrics": {}, "report_path": str(proj / "output" / "qa_report.json"),
            }
            fake_render = {
                "output_path": str(proj / "output" / "final.mp4"),
                "stage_clean_path": str(proj / "output" / "assets" / "stage_clean.mp4"),
                "stems": {}, "frames": 1, "elapsed_sec": 0.01, "broll_clips_count": 0,
                "probe": {"width": 1280, "height": 720, "fps": 30, "duration": 2.0},
            }
            args = Namespace(
                project=str(proj), skip_gate=False, approved=True, override_acceptance=False,
                verify=False, with_draft=False, draft_name="", no_cache=True, autofill_sfx=False,
            )
            with mock.patch.object(make_video, "run_acceptance_gate", return_value=fake_pass_report) as m_acc, \
                 mock.patch.object(make_video, "run_qa_audit", return_value=pass_qa), \
                 mock.patch.object(make_video, "render_final_video", return_value=fake_render):
                make_video.cmd_render(args)
                self.assertEqual(m_acc.call_count, 1)
                # 写入新 hash 后再跑不应重复验收
                (proj / "output" / "acceptance_audit.json").write_text(json.dumps({
                    **fake_pass_report,
                    "visual_hash": qa.compute_visual_hash(proj, sb_audio),
                }), encoding="utf-8")
                make_video.cmd_render(args)
                self.assertEqual(m_acc.call_count, 1)

    def test_q1_freshness_origin_ambient_and_software_explainer_grading(self) -> None:
        with tempfile.TemporaryDirectory(prefix="koubo_w2_q1_") as td:
            root = Path(td)
            proj = root / "q1_proj"
            (proj / "assets" / "stock").mkdir(parents=True)
            (proj / "output").mkdir(parents=True)
            (proj / "subtitles.json").write_text("[]", encoding="utf-8")
            (proj / "scenes.js").write_text("// scenes", encoding="utf-8")
            fresh_vid = _make_video(proj / "assets" / "stock" / "fresh_origin.mp4", dur=2.0, w=1280, h=720, color="0x336699")

            lib_dir = root / "broll_lib"
            lib_dir.mkdir()
            with mock.patch.object(stock, "ASSETS_BROLL_LIBRARY_DIR", lib_dir):
                rec = stock.promote_to_local_library(fresh_vid, tags=["gym"], origin_project=proj.name)
            self.assertEqual(rec.get("origin_project"), proj.name)
            idx_data = json.loads((lib_dir / "index.json").read_text(encoding="utf-8"))
            self.assertEqual(idx_data["assets"][0].get("origin_project"), proj.name)

            sb_fresh = {
                "meta": {"width": 1920, "height": 1080, "duration": 25.0, "no_presenter": True},
                "person": [{"t": 0.0, "mode": "hidden"}],
                "scenes": [
                    {"id": f"s{i + 1:02d}", "renderer": f"s{i + 1:02d}", "start": i * 6.25, "end": (i + 1) * 6.25, "data": {}}
                    for i in range(4)
                ],
                "media_clips": [{
                    "id": "c_fresh", "src": "assets/stock/fresh_origin.mp4", "media_type": "video",
                    "source": "stock", "layout": "full", "start": 0.0, "end": 8.0,
                }],
            }
            (proj / "storyboard.json").write_text(json.dumps(sb_fresh, ensure_ascii=False), encoding="utf-8")
            ledger_fp = root / "usage_ledger.json"
            rep = qa.run_qa_audit(proj, mode="plan", strict=False, broll_ledger_path=ledger_fp, library_dir=lib_dir)
            by_id = {c["id"]: c for c in rep["checks"]}
            self.assertIn("fresh_origin.mp4", rep["metrics"]["fresh_external_materials"])
            self.assertEqual(by_id["fresh_material_increment"]["severity"], "pass")

            # ambient_bg 不计入前景真视频占比、不打破空窗期，仅透明展示 ambient_bg_ratio
            ambient_proj = root / "ambient_proj"
            (ambient_proj / "assets" / "own").mkdir(parents=True)
            _make_video(ambient_proj / "assets" / "own" / "bg_loop.mp4", dur=5.0, w=1280, h=720, color="0x202020")
            sb_ambient = {
                "meta": {"width": 1920, "height": 1080, "duration": 10.0, "no_presenter": True},
                "person": [{"t": 0.0, "mode": "hidden"}],
                "scenes": [
                    {"id": "s1", "renderer": "s1", "start": 0.0, "end": 5.0, "data": {}},
                    {"id": "s2", "renderer": "s2", "start": 5.0, "end": 10.0, "data": {}},
                ],
                "media_clips": [{
                    "id": "bg", "src": "assets/own/bg_loop.mp4", "media_type": "video",
                    "source": "own", "layout": "ambient_bg", "start": 0.0, "end": 10.0,
                }],
            }
            norm = media.normalize_media_clips(ambient_proj, sb_ambient, duration=10.0)
            mix = qa.compute_visual_mix_metrics(ambient_proj, sb_ambient, 10.0, norm)
            dist = qa.compute_broll_distribution_metrics(norm, sb_ambient["person"], has_presenter=False, duration=10.0)
            self.assertEqual(mix["real_video_ratio"], 0.0)
            self.assertGreaterEqual(mix.get("ambient_bg_ratio", 0.0), 0.9)
            self.assertEqual(dist["real_video_segment_count"], 0)
            self.assertGreaterEqual(dist["max_real_drought_sec"], 9.5)

            # 软件/概念拆解片：零实拍纯代码硬阻断；达标真实素材 + 明暗切换则放宽外部通用空镜硬卡
            soft_zero = root / "soft_zero"
            (soft_zero / "output").mkdir(parents=True)
            (soft_zero / "subtitles.json").write_text("[]", encoding="utf-8")
            (soft_zero / "scenes.js").write_text("// scenes", encoding="utf-8")
            scenes_zero = [
                {"id": f"s{i + 1:02d}", "renderer": f"s{i + 1:02d}", "start": i * 7.5, "end": (i + 1) * 7.5,
                 "theme": "light" if i % 2 == 0 else "dark", "data": {}}
                for i in range(4)
            ]
            sb_zero = {
                "meta": {"width": 1920, "height": 1080, "duration": 30.0, "no_presenter": True,
                         "production_mode": "software_explainer"},
                "person": [{"t": 0.0, "mode": "hidden"}],
                "scenes": scenes_zero,
                "media_clips": [],
            }
            (soft_zero / "storyboard.json").write_text(json.dumps(sb_zero, ensure_ascii=False), encoding="utf-8")
            rep_zero = qa.run_qa_audit(soft_zero, mode="plan", strict=False)
            zero_by = {c["id"]: c for c in rep_zero["checks"]}
            self.assertEqual(zero_by["software_explainer_real_visual"]["severity"], "fail")
            self.assertEqual(rep_zero["status"], "fail")

            soft_ok = root / "soft_ok"
            (soft_ok / "assets" / "own").mkdir(parents=True)
            (soft_ok / "output").mkdir(parents=True)
            (soft_ok / "subtitles.json").write_text("[]", encoding="utf-8")
            (soft_ok / "scenes.js").write_text("// scenes", encoding="utf-8")
            _make_image(soft_ok / "assets" / "own" / "real_ui_1.jpg", (1920, 1080), (20, 60, 100))
            _make_image(soft_ok / "assets" / "own" / "real_ui_2.jpg", (1920, 1080), (100, 60, 20))
            sb_ok = {
                "meta": {"width": 1920, "height": 1080, "duration": 30.0, "no_presenter": True,
                         "production_mode": "software_explainer"},
                "person": [{"t": 0.0, "mode": "hidden"}],
                "scenes": scenes_zero,
                "media_clips": [
                    {"id": "m1", "src": "assets/own/real_ui_1.jpg", "media_type": "photo", "source": "own",
                     "layout": "full", "start": 0.0, "end": 5.0},
                    {"id": "m2", "src": "assets/own/real_ui_2.jpg", "media_type": "photo", "source": "own",
                     "layout": "full", "start": 8.0, "end": 13.0},
                ],
            }
            (soft_ok / "storyboard.json").write_text(json.dumps(sb_ok, ensure_ascii=False), encoding="utf-8")
            rep_ok = qa.run_qa_audit(soft_ok, mode="plan", strict=False)
            ok_by = {c["id"]: c for c in rep_ok["checks"]}
            self.assertGreaterEqual(rep_ok["metrics"]["visual_mix"]["real_visual_ratio"], 0.30)
            for cid in ("broll_presence", "pure_code_ratio", "real_video_broll_ratio", "broll_segment_count", "broll_max_drought_gap"):
                self.assertNotEqual(ok_by[cid]["severity"], "fail", f"{cid}: {ok_by[cid]}")

    def test_q2_half_open_stage_cue_opts_iframe_dom_gate3_and_white_luma(self) -> None:
        import copy
        from playwright.sync_api import sync_playwright

        # 1) _is_frozen_motion：干脆落定后进入稳态阅读窗不再被误判静态 PPT
        settled = {
            "pairs": [
                {"from": "OPEN", "to": "EVOLVE_25", "change_ratio": 0.03},
                {"from": "EVOLVE_25", "to": "EVOLVE_60", "change_ratio": 0.0},
            ],
            "max_change_ratio": 0.03, "opening": True, "has_attention": True,
        }
        self.assertFalse(qa._is_frozen_motion(copy.deepcopy(settled)))
        frozen = {
            "pairs": [{"from": "OPEN", "to": "EVOLVE_25", "change_ratio": 0.0005}],
            "max_change_ratio": 0.0005, "opening": True, "has_attention": True,
        }
        self.assertTrue(qa._is_frozen_motion(copy.deepcopy(frozen)))

        # 干脆落定 + 停稳阅读窗的 4s 自由画布场景：同时通过 attention_motion_alive 与铁闸 3
        with tempfile.TemporaryDirectory(prefix="koubo_w2_settle_") as td:
            proj = Path(td) / "settle_proj"
            (proj / "output").mkdir(parents=True)
            (proj / "subtitles.json").write_text(
                json.dumps([
                    {"start": 0.0, "end": 4.0, "text": "干脆落定后进入停稳阅读窗"},
                    {"start": 4.0, "end": 8.0, "text": "第二幕同样干脆落定停稳阅读"},
                ], ensure_ascii=False),
                encoding="utf-8",
            )
            (proj / "scenes.js").write_text(
                """
                (function(){
                  const KC = window.KouboCanvas;
                  function build(ctx, label){
                    const p = KC.settle(ctx.localT, 0.0, 0.35);
                    return ctx.el("div", {
                      style: {
                        position: "absolute", inset: "0", background: "#10141C",
                        color: "#FFFFFF", fontSize: "96px", fontWeight: "900",
                        display: "flex", alignItems: "center", justifyContent: "center",
                        opacity: p.toFixed(3),
                        transform: `translate3d(0, ${((1 - p) * 28).toFixed(1)}px, 0)`
                      }
                    }, label);
                  }
                  KC.defineScene("s01", ctx => build(ctx, "干脆落定停稳阅读"));
                  KC.defineScene("s02", ctx => build(ctx, "第二幕干脆落定停稳阅读"));
                })();
                """,
                encoding="utf-8",
            )
            sb_settle = {
                "meta": {"aspect": "16:9", "width": 1280, "height": 720, "duration": 8.0, "no_presenter": True},
                "person": [{"t": 0.0, "mode": "hidden"}],
                "scenes": [
                    {
                        "id": "s01", "renderer": "s01", "start": 0.0, "end": 4.0,
                        "attention": {"expect": "核心结论", "focus": "居中大字", "before": "空屏", "cue": "hit", "after": "大字落稳", "handoff": "结束"},
                        "speech_cues": [{"id": "hit", "at_word": "", "t": 0.35, "local_t": 0.35, "duration": 0.35, "action": "大字落定"}],
                    },
                    {
                        "id": "s02", "renderer": "s02", "start": 4.0, "end": 8.0,
                        "speech_cues": [{"id": "hit2", "at_word": "", "t": 4.2, "local_t": 0.2, "duration": 0.35, "action": "第二幕入场落定"}],
                    },
                ],
                "media_clips": [],
            }
            (proj / "storyboard.json").write_text(json.dumps(sb_settle, ensure_ascii=False), encoding="utf-8")
            cs = qa.generate_contact_sheet(proj, from_final=False, compact=True)
            self.assertEqual(cs["motion_audit"]["frozen_scenes"], [])
            audit_scenes = {it["scene_id"]: it for it in cs["motion_audit"]["scenes"]}
            self.assertEqual(set(audit_scenes), {"s01", "s02"})
            self.assertTrue(any(p.get("from") == "OPEN" for p in audit_scenes["s02"]["pairs"]))
            rep_settle = qa.run_qa_audit(proj, mode="plan", strict=False)
            settle_by = {c["id"]: c for c in rep_settle["checks"]}
            self.assertEqual(settle_by["attention_motion_alive"]["severity"], "pass")
            _g2s, g3_settle = acceptance_gate.run_gates_2_and_3_runtime_audit(proj, sb_settle, sample_fps=4.0)
            g3_settle_by = {c["id"]: c for c in g3_settle["checks"]}
            self.assertEqual(g3_settle_by["gate3_dead_ppt"]["severity"], "pass")
            self.assertEqual(g3_settle_by["gate3_reading_hold_cadence"]["severity"], "pass")

        # 2) 半开区间 [start, end)：精确接缝帧只渲染下一幕 + ctx.cue 第五参 opts
        errors: list[str] = []
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="chrome", headless=True, args=["--disable-gpu-sandbox", "--allow-file-access-from-files"])
            try:
                page = browser.new_page(viewport={"width": 1280, "height": 720})
                page.on("pageerror", lambda err: errors.append(str(err)))
                page.goto(STAGE_HTML_PATH.resolve().as_uri(), wait_until="load")
                page.add_script_tag(
                    content="""
                    (function(){
                      const KC = window.KouboCanvas;
                      const el = KC.el;
                      KC.defineScene("s1", function(ctx){
                        const p = ctx.cue("hit", 0.4, null, undefined, { finishAt: true });
                        return el("div", { style: { position: "absolute", inset: "0", background: "#111", color: "#fff", fontSize: "64px" } }, "SCENE_ONE|" + p.toFixed(3));
                      });
                      KC.defineScene("s2", function(ctx){
                        return KC.el("div", { style: { position: "absolute", inset: "0", background: "#222", color: "#fff", fontSize: "64px" } }, "SCENE_TWO");
                      });
                    })();
                    """
                )
                sb_stage = {
                    "meta": {"aspect": "16:9", "width": 1280, "height": 720, "duration": 2.0},
                    "scenes": [
                        {"id": "s1", "renderer": "s1", "start": 0.0, "end": 1.0,
                         "speech_cues": [{"id": "hit", "at_word": "", "t": 0.5, "local_t": 0.5, "duration": 0.4}]},
                        {"id": "s2", "renderer": "s2", "start": 1.0, "end": 2.0},
                    ],
                }
                page.evaluate("sb => window.loadStoryboard(sb)", sb_stage)
                seam_text = page.evaluate("() => { window.renderAt(1.0); return document.querySelector('#scenes-layer').innerText; }")
                self.assertIn("SCENE_TWO", seam_text)
                self.assertNotIn("SCENE_ONE", seam_text)
                last_text = page.evaluate("() => { window.renderAt(2.0); return document.querySelector('#scenes-layer').innerText; }")
                self.assertIn("SCENE_TWO", last_text)
                # finishAt=true：在触发词时刻进度已到 1；兼容旧 4 参调用（触发后才开始）
                page.evaluate("() => window.renderAt(0.5)")
                cue_text = page.evaluate("() => document.querySelector('#scenes-layer').innerText")
                self.assertIn("SCENE_ONE|1.000", cue_text)
                vals = page.evaluate("""() => {
                  const kc = window.KouboCanvas, sc = kc.getStoryboard().scenes[0];
                  return [
                    kc.evalCue(sc, 0.1, "hit", 0.4, null, undefined, { finishAt: true }),
                    kc.evalCue(sc, 0.5, "hit", 0.4),
                    kc.evalCue(sc, 0.35, "hit", 0.4, null, undefined, { leadSec: 0.3 }),
                  ];
                }""")
                self.assertAlmostEqual(float(vals[0]), 0.0, places=3)
                self.assertAlmostEqual(float(vals[1]), 0.0, places=3)
                self.assertGreater(float(vals[2]), 0.0)
                # 缺陷 3：finishAt=true 且 at=0 时，起跑钳位幕内 0：localT=0 -> 0.0、localT=dur -> 1.0
                vals_edge = page.evaluate("""() => {
                  const kc = window.KouboCanvas, sc = kc.getStoryboard().scenes[0];
                  const o = { finishAt: true, leadSec: 0.5 };
                  return [
                    kc.evalCue(sc, 0.0, "hit", 0.4, null, undefined, o),
                    kc.evalCue(sc, 0.4, "hit", 0.4, null, undefined, o),
                    kc.cueRaw(sc, 0.0, "hit", { dur: 0.4, finishAt: true, leadSec: 0.5 }),
                    kc.cueRaw(sc, 0.4, "hit", { dur: 0.4, finishAt: true, leadSec: 0.5 }),
                    kc.evalCue(sc, 0.0, "hit", 0.4, null, undefined, { finishAt: true, leadSec: 0.5, allowNegativeStart: true }),
                  ];
                }""")
                self.assertAlmostEqual(float(vals_edge[0]), 0.0, places=3)
                self.assertAlmostEqual(float(vals_edge[1]), 1.0, places=3)
                self.assertAlmostEqual(float(vals_edge[2]), 0.0, places=3)
                self.assertAlmostEqual(float(vals_edge[3]), 1.0, places=3)
                self.assertAlmostEqual(float(vals_edge[4]), 1.0, places=3)
            finally:
                browser.close()
        self.assertEqual(errors, [])

        # 3) 独立 HTML 场景的 DOM 体检真实覆盖（iframe contentDocument）
        with tempfile.TemporaryDirectory(prefix="koubo_w2_html_") as td:
            proj = Path(td) / "html_proj"
            (proj / "output").mkdir(parents=True)
            (proj / "scenes.js").write_text("// noop", encoding="utf-8")
            html_code = (
                "<html><body style='margin:0;background:#fff'>"
                "<div style='position:absolute;left:200px;top:180px;font-size:90px;color:#111'>独立HTML叠字甲</div>"
                "<div style='position:absolute;left:215px;top:190px;font-size:90px;color:#111'>独立HTML叠字乙</div>"
                "</body></html>"
            )
            sb_html = {
                "meta": {"aspect": "16:9", "width": 1280, "height": 720, "duration": 3.0, "no_presenter": True},
                "person": [{"t": 0.0, "mode": "hidden"}],
                "scenes": [{"id": "s1", "renderer": "s1", "start": 0.0, "end": 3.0, "html_code": html_code}],
            }
            (proj / "storyboard.json").write_text(json.dumps(sb_html, ensure_ascii=False), encoding="utf-8")
            g2, _g3 = acceptance_gate.run_gates_2_and_3_runtime_audit(proj, sb_html, sample_fps=2.0)
            g2_by = {c["id"]: c for c in g2["checks"]}
            self.assertEqual(g2_by["gate2_text_overlap"]["severity"], "fail")
            self.assertIn("独立HTML叠字", g2_by["gate2_text_overlap"]["detail"])

        # 4) 有实拍和主讲声明也要拦住纯色静帧，连续实拍仍豁免阅读窗。
        with tempfile.TemporaryDirectory(prefix="koubo_w2_g3_") as td:
            proj = Path(td) / "g3_proj"
            (proj / "output").mkdir(parents=True)
            (proj / "assets" / "own").mkdir(parents=True)
            static_vid = _make_video(proj / "assets" / "own" / "real_clip.mp4", dur=4.0, w=640, h=360, color="0x333333")
            final_vid = proj / "output" / "final.mp4"
            _make_video(final_vid, dur=4.0, w=640, h=360, color="0x333333")
            (proj / "scenes.js").write_text(
                "window.KouboCanvas.defineScene('s1', ctx => ctx.el('div',{style:{position:'absolute',inset:'0',background:'#222'}},'S1'));"
                "window.KouboCanvas.defineScene('s2', ctx => ctx.el('div',{style:{position:'absolute',inset:'0',background:'#222'}},'S2'));",
                encoding="utf-8",
            )
            sb_g3 = {
                "meta": {"aspect": "16:9", "width": 640, "height": 360, "duration": 4.0},
                "person": [{"t": 0.0, "mode": "full"}],
                "scenes": [
                    {"id": "s1", "renderer": "s1", "start": 0.0, "end": 2.0, "data": {}},
                    {"id": "s2", "renderer": "s2", "start": 2.0, "end": 4.0, "data": {}},
                ],
                "media_clips": [{
                    "id": "c1", "src": "assets/own/real_clip.mp4", "media_type": "video",
                    "source": "own", "layout": "full", "start": 0.0, "end": 2.0,
                }],
            }
            (proj / "storyboard.json").write_text(json.dumps(sb_g3, ensure_ascii=False), encoding="utf-8")
            _g2b, g3 = acceptance_gate.run_gates_2_and_3_runtime_audit(proj, sb_g3, video_path=final_vid, sample_fps=4.0)
            g3_by = {c["id"]: c for c in g3["checks"]}
            self.assertEqual(g3_by["gate3_dead_ppt"]["severity"], "fail")
            self.assertIn("s1", g3_by["gate3_dead_ppt"]["detail"])
            self.assertIn("s2", g3_by["gate3_dead_ppt"]["detail"])
            self.assertEqual(g3_by["gate3_reading_hold_cadence"]["severity"], "pass")

        # 5) 纯白极简深色大字帧不被 frame_luma 误杀；真正无内容纯白屏仍被拦截
        with tempfile.TemporaryDirectory(prefix="koubo_w2_white_") as td:
            wp = Path(td)
            arr = np.full((720, 1280, 3), 255, dtype=np.uint8)
            arr[100:160, 100:180] = 10  # 少量深色排版元素，平均亮度仍 > 252
            Image.fromarray(arr).save(wp / "swiss_white.png")
            Image.new("RGB", (1280, 720), (255, 255, 255)).save(wp / "pure_white.png")
            for name, src_png in (("swiss", wp / "swiss_white.png"), ("pure", wp / "pure_white.png")):
                subprocess.run(
                    [
                        _ffmpeg(), "-y", "-v", "error", "-loop", "1", "-framerate", "30",
                        "-i", str(src_png), "-t", "1",
                        "-vf", "scale=out_range=full,format=yuvj420p", "-color_range", "2",
                        "-pix_fmt", "yuv420p", "-c:v", "libx264", str(wp / f"{name}.mp4"),
                    ],
                    check=True,
                )
            swiss_map = qa._sample_frame_luma(wp / "swiss.mp4", 1.0)
            pure_map = qa._sample_frame_luma(wp / "pure.mp4", 1.0)
            self.assertTrue(swiss_map and all(v <= qa._WHITE_YAVG for v in swiss_map.values()), swiss_map)
            self.assertTrue(any(v > qa._WHITE_YAVG for v in pure_map.values()), pure_map)

    def test_scaffold_content_match_plan_speech_sync_staleness_and_roughcut_audio_remap(self) -> None:
        with tempfile.TemporaryDirectory(prefix="koubo_w2_pipe_") as td:
            root = Path(td)
            proj = root / "plan_proj"
            (proj / "assets" / "stock").mkdir(parents=True)
            (proj / "output").mkdir(parents=True)
            _make_image(proj / "assets" / "stock" / "a_ui.jpg", (1280, 720), (10, 20, 30))
            _make_image(proj / "assets" / "stock" / "b_chart.jpg", (1280, 720), (80, 40, 20))
            (proj / "subtitles.json").write_text(
                json.dumps([
                    {"start": 0.0, "end": 4.0, "text": "第一段看真实界面。"},
                    {"start": 4.0, "end": 8.0, "text": "第二段看数据图表"},
                ], ensure_ascii=False),
                encoding="utf-8",
            )
            plan = {
                "project": proj.name,
                "slots": [
                    {"slot_index": 0, "start": 0.0, "end": 4.0, "recommended_broll": {"prefer_kind": "image"},
                     "matched_candidates": {"own_hits": [], "videos": [], "images": ["assets/stock/a_ui.jpg"], "receipt": None}},
                    {"slot_index": 1, "start": 4.0, "end": 8.0, "recommended_broll": {"prefer_kind": "image"},
                     "matched_candidates": {"own_hits": [], "videos": [], "images": ["assets/stock/b_chart.jpg"], "receipt": None}},
                ],
            }
            (proj / "content_match_plan.json").write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
            sc = scaffold.generate_scaffold(proj, aspect="16:9", pacing="curated", no_presenter=True)
            sb = sc["storyboard"]
            self.assertEqual(len(sb["media_clips"]), 2)
            self.assertEqual(sb["media_clips"][0]["src"], "assets/stock/a_ui.jpg")
            self.assertEqual(sb["media_clips"][1]["src"], "assets/stock/b_chart.jpg")

            # speech_sync 读取过期骨架自动重算
            _write_tone_wav(proj / "voice_master.wav", total_sec=8.0)
            (proj / "subtitles.json").write_text(
                json.dumps([{"start": 0.0, "end": 8.0, "text": "语音骨架新鲜度测试"}], ensure_ascii=False),
                encoding="utf-8",
            )
            sk_path = proj / "output" / "speech_skeleton.json"
            sk_path.write_text(json.dumps({"duration": 1.0, "lines": [], "stale_marker": True}), encoding="utf-8")
            # 让 subtitles/voice 的 mtime 明确晚于旧骨架
            import os
            os.utime(sk_path, (1000, 1000))
            payload = speech_sync.build_stage_speech_payload(proj, sb)
            self.assertNotEqual(payload.get("duration"), 1.0)
            self.assertNotIn("stale_marker", json.loads(sk_path.read_text(encoding="utf-8")))

            # tts remap 同步 speech_cues 的 t 与 local_t
            sb_cues = {
                "meta": {"duration": 4.0},
                "scenes": [{
                    "id": "s1", "start": 1.0, "end": 4.0,
                    "speech_cues": [{"id": "c1", "t": 2.0, "local_t": 1.0, "duration": 0.4}],
                }],
            }
            old_subs = [{"start": 0.0, "end": 2.0, "text": "前半"}, {"start": 2.0, "end": 4.0, "text": "后半"}]
            new_subs = [{"start": 0.0, "end": 4.0, "text": "前半"}, {"start": 4.0, "end": 8.0, "text": "后半"}]
            remapped = tts.remap_storyboard_timings(sb_cues, old_subs, new_subs, old_duration=4.0, new_duration=8.0)
            cue_out = remapped["scenes"][0]["speech_cues"][0]
            self.assertAlmostEqual(float(remapped["scenes"][0]["start"]), 2.0, places=2)
            self.assertAlmostEqual(float(cue_out["t"]), 4.0, places=2)
            self.assertAlmostEqual(float(cue_out["local_t"]), 2.0, places=2)

            # roughcut 应用后自动刷新 speech_skeleton.json
            rc_proj = root / "rc_proj"
            (rc_proj / "output").mkdir(parents=True)
            subprocess.run(
                [
                    _ffmpeg(), "-y", "-v", "error",
                    "-f", "lavfi", "-i", "color=c=0x223344:s=640x360:r=30:d=6",
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=6",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-shortest", str(rc_proj / "cut.mp4"),
                ],
                check=True,
            )
            _write_tone_wav(rc_proj / "voice-cut.wav", total_sec=6.0)
            (rc_proj / "subtitles.json").write_text("[]", encoding="utf-8")
            (rc_proj / "transcript.json").write_text(json.dumps({
                "segments": [
                    {"start": 0.2, "end": 1.0, "text": "第一句", "words": [{"word": "第一句", "start": 0.2, "end": 1.0}]},
                    {"start": 1.4, "end": 2.4, "text": "第二句", "words": [{"word": "第二句", "start": 1.4, "end": 2.4}]},
                ],
            }, ensure_ascii=False), encoding="utf-8")
            (rc_proj / "roughcut_plan.json").write_text(json.dumps({
                "cuts": [{"start": 1.0, "end": 1.4, "action": "cut", "reason": "long_pause"}],
            }, ensure_ascii=False), encoding="utf-8")
            applied = roughcut.apply_roughcut(rc_proj)
            self.assertTrue(applied["applied"])
            self.assertTrue((rc_proj / "output" / "speech_skeleton.json").is_file())
            self.assertTrue(applied.get("speech_skeleton_path"))


if __name__ == "__main__":
    unittest.main()
