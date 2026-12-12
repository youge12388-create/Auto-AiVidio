"""画后 Sound Skill 声音精修闭环（Post-Visual Sound Pass）专项单元测试。

覆盖：
1. 画前 visual_script.init 不再盲猜零碎音效，正确生成 audio_skeleton 并向下兼容显式 sfx；
2. build_sound_brief 精确抽取每幕画面材质、毫秒级 speech_cues、切回主讲留白点与 <1s 快切禁 Whoosh 点；
3. audio_qa 新增三项门禁（sfx_unresolved_queries / sfx_return_to_presenter_restraint / post_visual_sound_pass）及预混音 EBU R128 提前实测；
4. apply_sound_pass 端到端串联 Sound Skill 自动检索绑定（mock 外网）、预混音实测、状态落盘与中文摘要生成；
5. render_sound_preview(audio_only=True) 无需整片渲染即可生成完整混音预听轨；
6. make_video.py sound 子命令（brief / polish --dry-run）CLI 解析与执行验证。
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

ROOT_DIR = Path(__file__).resolve().parents[1]
SRC_DIR = ROOT_DIR / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from koubo import audio, audio_qa, sound_pass  # noqa: E402
from koubo.visual_script import compile_visual_script, init_visual_script  # noqa: E402


def _write_test_voice_wav(path: Path, duration: float = 6.0, sr: int = audio.SAMPLE_RATE) -> Path:
    n = int(round(duration * sr))
    t = np.arange(n, dtype=np.float64) / sr
    # 制造两段发声 + 中间 0.6s 气口停顿
    env = np.zeros(n, dtype=np.float64)
    for st, ed in ((0.2, 2.4), (3.0, 5.5)):
        i0, i1 = int(st * sr), int(ed * sr)
        env[i0:i1] = 1.0
    sig = (env * 0.24 * (0.65 * np.sin(2.0 * np.pi * 210.0 * t) + 0.35 * np.sin(2.0 * np.pi * 620.0 * t))).astype(
        np.float32
    )
    stereo = np.column_stack([sig, sig])
    audio._write_stereo_wav(path, stereo, sr)
    return path


def _write_short_sfx_wav(path: Path, peak_at: float = 0.08, dur: float = 0.35, sr: int = audio.SAMPLE_RATE) -> Path:
    n = int(round(dur * sr))
    arr = np.zeros((n, 2), dtype=np.float32)
    p = int(round(peak_at * sr))
    half = 120
    i0, i1 = max(0, p - half), min(n, p + half)
    tt = np.arange(i1 - i0, dtype=np.float64) / sr
    burst = (0.75 * np.hanning(i1 - i0) * np.sin(2.0 * np.pi * 1600.0 * tt)).astype(np.float32)
    arr[i0:i1, 0] = burst
    arr[i0:i1, 1] = burst * 0.85
    audio._write_stereo_wav(path, arr, sr)
    return path


def _find_check(checks: list[dict], check_id: str) -> dict:
    for c in checks:
        if c.get("id") == check_id:
            return c
    raise AssertionError(f"Missing audio QA check: {check_id}")


class PostVisualSoundPassTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="koubo_sound_pass_")
        self.tmp_dir = Path(self._tmp.name)
        self.proj = self.tmp_dir / "demo_proj"
        self.proj.mkdir(parents=True, exist_ok=True)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_visual_script_init_defers_sfx_and_sets_audio_skeleton(self) -> None:
        """画前 init_visual_script 不再盲猜零碎音效，而是写出 audio_skeleton 并在 compile 时无损同步。"""
        (self.proj / "subtitles.json").write_text(
            json.dumps(
                [
                    {"start": 0.0, "end": 2.8, "text": "为什么 90% 的团队都在做无用功"},
                    {"start": 3.1, "end": 5.8, "text": "核心拆解成三个步骤就能彻底翻倍"},
                ],
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        res = init_visual_script(self.proj, pacing="curated", editing_style="mediastorm", overwrite=True)
        vs = res["visual_script"]

        self.assertIn("audio_skeleton", vs)
        self.assertTrue(vs["audio_skeleton"]["post_visual_sound_pass"])
        self.assertEqual(vs["audio_skeleton"]["master_profile"], "editorial_cinema")
        for sh in vs["shots"]:
            for cue in sh.get("speech_cues") or []:
                self.assertEqual(cue.get("sfx", ""), "", "画前初始画面稿不应盲猜零碎音效")

        # 写入合法画面稿并自定义音乐骨架 + 显式兼容 sfx，验证 compile 同步且向下兼容
        vs["audio_skeleton"]["bgm_style"] = "warm_story"
        vs["art_direction"]["concept"] = "温暖胶片暗房质感"
        vs["art_direction"]["palette"] = {"dominant_60": "#1a1714", "structure_30": "#e7dfd3", "accent_10": "#d96b38"}
        vs["art_direction"]["material_and_lighting"] = "伦勃朗侧光与细胶片颗粒"
        vs["art_direction"]["typography"] = "大衬线标题配无衬线注释"
        vs["art_direction"]["motion_feel"] = "阻尼慢推与清脆落定"
        vs.pop("_draft", None)
        for sh in vs["shots"]:
            sh["visual_vision"] = "中心聚焦数据曲线与实体对比卡片，暗房柔光分层"
            sh["camera_and_lighting"] = "缓慢推进特写，柔和边缘轮廓光"
            sh["why"] = "按重音词切换视觉锚点"
            sh["asset_needs"] = [{"kind": "free_canvas", "desc": "纯自由画布信息可视化"}]
            for idx_c, cue in enumerate(sh.get("speech_cues") or []):
                cue["action"] = "主体卡片阻尼弹入并高亮核心数字"
                if idx_c == 0 and sh["id"] == "s01":
                    cue["sfx"] = "soft_thud"  # 显式填写仍应向下兼容
        (self.proj / "visual_script.json").write_text(json.dumps(vs, ensure_ascii=False, indent=2), encoding="utf-8")

        compile_visual_script(self.proj, strict=False)
        sb = json.loads((self.proj / "storyboard.json").read_text(encoding="utf-8"))
        self.assertEqual(sb["audio"]["bgm_style"], "warm_story")
        self.assertEqual(sb["audio"]["master_profile"], "editorial_cinema")
        self.assertTrue(any(c.get("sfx") == "soft_thud" for c in sb["audio"].get("sfx_cues") or []))

    def test_build_sound_brief_extracts_cues_and_silence_zones(self) -> None:
        """验证画后勘测单能准确汇总动作锚点、切回主讲留白点、no_edit 与 <1s 快切禁 Whoosh 点。"""
        sb = {
            "meta": {"duration": 10.0, "pacing": "curated"},
            "person": [
                {"t": 0.0, "mode": "full"},
                {"t": 2.0, "mode": "hidden"},
                {"t": 6.0, "mode": "full"},
            ],
            "media_clips": [
                {"id": "m1", "type": "image", "src": "assets/own/a.jpg", "start": 2.0, "end": 2.6, "layout": "auto"},
                {"id": "m2", "type": "image", "src": "assets/own/b.jpg", "start": 2.6, "end": 4.0, "layout": "auto"},
            ],
            "scenes": [
                {
                    "id": "s01",
                    "start": 0.0,
                    "end": 2.0,
                    "said": "开场先抛出核心问题",
                    "visual_vision": "纸张翻页展开标题卡片",
                    "speech_cues": [{"id": "c1", "at_word": "核心", "t": 1.15, "action": "卡片翻转出现"}],
                },
                {
                    "id": "s02",
                    "start": 2.0,
                    "end": 6.0,
                    "media_clip_id": "m1",
                    "said": "看这两张连续对比图",
                    "visual_vision": "左右快速对比两张实拍图",
                    "speech_cues": [{"id": "c2", "at_word": "对比", "t": 3.4, "action": "红色印章盖下"}],
                },
                {
                    "id": "s03",
                    "start": 6.0,
                    "end": 10.0,
                    "said": "记住这一句最关键的结论",
                    "no_edit": True,
                    "visual_vision": "切回真人主讲纯人声收口",
                    "speech_cues": [],
                },
            ],
            "audio": {
                "bgm_style": "clean_minimal",
                "master_profile": "viral_explainer",
                "sfx_cues": [
                    {"t": 3.4, "sfx_query": "heavy rubber stamp slam", "gain": 0.72, "align": "peak", "lead_ms": -18}
                ],
            },
        }
        (self.proj / "storyboard.json").write_text(json.dumps(sb, ensure_ascii=False, indent=2), encoding="utf-8")

        brief = sound_pass.build_sound_brief(self.proj, write=True)
        self.assertTrue(Path(brief["brief_json_path"]).is_file())
        self.assertTrue(Path(brief["brief_md_path"]).is_file())
        self.assertEqual(brief["stats"]["scenes_count"], 3)
        self.assertEqual(brief["stats"]["action_anchors_count"], 2)
        self.assertEqual(brief["restraint_summary"]["return_to_presenter_times"], [6.0])
        self.assertEqual(brief["restraint_summary"]["rapid_media_cut_times"], [2.6])
        self.assertIn("s03", brief["restraint_summary"]["silence_scenes"])
        self.assertEqual(len(brief["restraint_summary"]["unresolved_sfx_queries"]), 1)

        s02 = brief["scenes"][1]
        self.assertTrue(any("<1s" in f for f in s02["restraint_flags"]))
        s03 = brief["scenes"][2]
        self.assertTrue(any("切回真人主讲" in f for f in s03["restraint_flags"]))

    def test_audio_qa_new_checks(self) -> None:
        """验证 audio_qa 新增的三项画后声音门禁（悬空检索词 / 切回主讲留白 / 画后精修状态）。"""
        sb = {
            "meta": {"duration": 8.0},
            "person": [
                {"t": 0.0, "mode": "hidden"},
                {"t": 4.0, "mode": "full"},
            ],
            "scenes": [
                {"id": "s01", "start": 0.0, "end": 4.0},
                {"id": "s02", "start": 4.0, "end": 8.0},
            ],
            "audio": {
                "bgm_enabled": False,
                "sfx_enabled": True,
                "sfx_cues": [
                    {"t": 1.2, "sfx_query": "vintage camera shutter", "gain": 0.7, "align": "peak", "lead_ms": -20},
                    {"t": 4.0, "name": "whoosh_cut", "gain": 0.6, "align": "peak", "lead_ms": -20},
                ],
            },
        }
        checks = audio_qa.run_audio_checks(self.proj, sb, duration=8.0)

        chk_unres = _find_check(checks, "sfx_unresolved_queries")
        self.assertEqual(chk_unres["severity"], "fail")

        chk_ret = _find_check(checks, "sfx_return_to_presenter_restraint")
        self.assertEqual(chk_ret["severity"], "warn")

        chk_sp = _find_check(checks, "post_visual_sound_pass")
        self.assertEqual(chk_sp["severity"], "warn")

        # 修复后重测应全部转 pass
        sb["audio"]["sfx_cues"] = [{"t": 1.2, "name": "camera_shutter", "gain": 0.7, "align": "peak", "lead_ms": -20}]
        sb["audio"]["sound_pass"] = {"status": "passed", "mode": "local_first", "sfx_events_count": 1}
        checks_ok = audio_qa.run_audio_checks(self.proj, sb, duration=8.0)
        self.assertEqual(_find_check(checks_ok, "sfx_unresolved_queries")["severity"], "pass")
        self.assertEqual(_find_check(checks_ok, "sfx_return_to_presenter_restraint")["severity"], "pass")
        self.assertEqual(_find_check(checks_ok, "post_visual_sound_pass")["severity"], "pass")

    def test_apply_sound_pass_autofills_mixes_and_marks_passed(self) -> None:
        """端到端验证 apply_sound_pass（隔离外网 mock）：自动绑定实录 + 生成预混音 + 实测 EBU R128 + 写入 passed 状态与中文摘要。"""
        _write_test_voice_wav(self.proj / "voice_master.wav", duration=6.0)
        sb = {
            "meta": {"duration": 6.0, "no_presenter": True},
            "person": [{"t": 0.0, "mode": "hidden"}],
            "scenes": [
                {"id": "s01", "start": 0.0, "end": 3.0, "visual_vision": "印章重击盖下"},
                {"id": "s02", "start": 3.0, "end": 6.0, "sfx_silence": True, "visual_vision": "金句纯人声留白"},
            ],
            "audio": {
                "bgm_enabled": True,
                "bgm_style": "clean_minimal",
                "master_profile": "viral_explainer",
                "sfx_enabled": True,
                "sfx_cues": [
                    {"t": 1.5, "sfx_query": "heavy rubber stamp", "gain": 0.75, "align": "peak", "lead_ms": -18}
                ],
            },
        }
        sb_path = self.proj / "storyboard.json"
        sb_path.write_text(json.dumps(sb, ensure_ascii=False, indent=2), encoding="utf-8")

        def _fake_autofill(proj_dir, **kwargs):
            p = Path(proj_dir)
            wav = _write_short_sfx_wav(p / "assets" / "sfx" / "stamp_custom.wav", peak_at=0.06, dur=0.30)
            cur = json.loads((p / "storyboard.json").read_text(encoding="utf-8"))
            cur["audio"]["sfx_cues"][0]["path"] = "assets/sfx/stamp_custom.wav"
            cur["audio"]["sfx_cues"][0]["name"] = "stamp_custom"
            (p / "storyboard.json").write_text(json.dumps(cur, ensure_ascii=False, indent=2), encoding="utf-8")
            return {
                "project": p.name,
                "tasks_planned": 1,
                "resolved_count": 1,
                "storyboard_updated": True,
                "items": [{"raw_cue": "heavy rubber stamp", "title": "Heavy Stamp", "file": str(wav), "license": "CC0"}],
                "errors": [],
            }

        with mock.patch("koubo.sound_pass.autofill_project_sfx", side_effect=_fake_autofill):
            rep = sound_pass.apply_sound_pass(self.proj, render_preview_mix=True)

        self.assertEqual(rep["status"], "passed")
        self.assertEqual(rep["qa_fail"], 0)
        self.assertEqual(rep["resolved_external_count"], 1)
        self.assertTrue(Path(rep["preview_mix_path"]).is_file())
        self.assertTrue(Path(rep["summary_md_path"]).is_file())
        self.assertIsNotNone(rep["ebur128"].get("integrated_lufs"))
        self.assertIn("背景音乐", rep["summary_zh"])
        self.assertIn("实录音效", rep["summary_zh"])

        saved_sb = json.loads(sb_path.read_text(encoding="utf-8"))
        self.assertEqual(saved_sb["audio"]["sound_pass"]["status"], "passed")
        self.assertEqual(saved_sb["audio"]["sfx_cues"][0]["path"], "assets/sfx/stamp_custom.wav")

        # 验证 render_sound_preview(audio_only=True) 复用刚生成的预混音并返回实测响度
        prev = sound_pass.render_sound_preview(self.proj, audio_only=True)
        self.assertEqual(prev["mode"], "audio_only")
        self.assertTrue(Path(prev["audio_path"]).is_file())
        self.assertIsNotNone(prev["ebur128"].get("integrated_lufs"))

    def test_cli_sound_brief_and_polish_dry_run(self) -> None:
        """验证 make_video.py sound brief / polish --dry-run 命令行可正常解析执行。"""
        sb = {
            "meta": {"duration": 5.0, "no_presenter": True},
            "scenes": [{"id": "s01", "start": 0.0, "end": 5.0, "visual_vision": "极简数字增长"}],
            "audio": {
                "bgm_enabled": False,
                "sfx_enabled": True,
                "sfx_cues": [{"t": 1.0, "name": "soft_thud", "gain": 0.7, "align": "peak", "lead_ms": -18}],
            },
        }
        (self.proj / "storyboard.json").write_text(json.dumps(sb, ensure_ascii=False, indent=2), encoding="utf-8")

        r1 = subprocess.run(
            [sys.executable, str(ROOT_DIR / "make_video.py"), "sound", "brief", str(self.proj), "--json"],
            capture_output=True,
            text=True,
            check=True,
        )
        data1 = json.loads(r1.stdout)
        self.assertEqual(data1["stats"]["scenes_count"], 1)

        r2 = subprocess.run(
            [sys.executable, str(ROOT_DIR / "make_video.py"), "sound", "polish", str(self.proj), "--dry-run", "--no-mix", "--json"],
            capture_output=True,
            text=True,
            check=True,
        )
        data2 = json.loads(r2.stdout)
        self.assertEqual(data2["status"], "passed")
        self.assertEqual(data2["qa_fail"], 0)

    def test_vibe_project_bridges_sound_brief_and_polish_without_storyboard(self) -> None:
        """验证 Vibe 3D/卡点项目（无 storyboard.json）也能无缝走通画后 sound brief + sound polish。"""
        import vibe

        vibe_proj = Path(self._tmp.name) / "vibe_demo"
        (vibe_proj / "output").mkdir(parents=True, exist_ok=True)
        # 写入真实 Vibe BGM 源并通过 Vibe 母带链产出 -13 LUFS 预混音轨（无需 storyboard.json）
        bgm_src = _write_test_voice_wav(vibe_proj / "bgm.wav", duration=5.0)
        vibe_meta = {
            "audioMode": "bgm_direct",
            "bgmFile": "bgm.wav",
            "soundActions": [{"action": "输入首组", "name": "keyboard_burst", "start": 0.4, "end": 0.9}],
        }
        vibe_sfx = [{"t": 0.55, "name": "keyboard_burst", "gain": 0.72, "align": "peak"}]
        vibe._render_audio_master(
            bgm_src,
            5.0,
            vibe_meta,
            vibe_sfx,
            vibe_proj / "output" / "mixed_audio_preview.wav",
            proj=vibe_proj,
        )
        manifest = {
            "engine": "vibe",
            "project": "vibe_demo",
            "duration": 5.0,
            "has_video": False,
            "meta": vibe_meta,
            "sfx": vibe_sfx,
            "preview_sheet": "output/preview_sheet.jpg",
            "preview_mix_path": "output/mixed_audio_preview.wav",
        }
        (vibe_proj / "output" / "vibe_audio_manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        brief = sound_pass.build_sound_brief(vibe_proj, write=True)
        self.assertEqual(brief["engine"], "vibe")
        self.assertEqual(brief["stats"]["action_anchors_count"], 1)
        self.assertTrue((vibe_proj / "output" / "sound_pass_brief.md").is_file())

        rep = sound_pass.apply_sound_pass(vibe_proj, render_preview_mix=False, dry_run=False)
        self.assertEqual(rep["qa_fail"], 0, rep["checks"])
        self.assertTrue((vibe_proj / "output" / "vibe_sound_pass.json").is_file())
        self.assertIsNotNone(rep["ebur128"].get("integrated_lufs"))


if __name__ == "__main__":
    unittest.main()
