"""语音+文案驱动的声画同步链路专项测试。

覆盖本次升级的四大能力：
1. 专业视觉黑话词典（264 条动效/运镜/布光黑话 + 48 套影像史流派）检索与编号解析；
2. 语音骨架提取（词级插值对齐、气口停顿、重音峰、能量包络）与词级开口定位（含停顿吸附）；
3. 《声画同步导演画面稿》init/validate/compile 全闭环（含 storyboard 语音锚点同步）；
4. 跨片素材防绕过硬拦截（assets/own/ 伪装、scene.data 内嵌、无理由豁免）+ 画布 ctx.cue 声画锚点。
"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
import wave
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from koubo.lexicon import (  # noqa: E402
    get_cinematic_item,
    get_code_style,
    get_film_style,
    get_lexicon_summary,
    get_motion_prompt,
    resolve_lexicon_refs,
    search_cinematic,
    search_code_styles,
    search_film_styles,
    search_motion_prompts,
    suggest_for_speech,
)
from koubo.qa import _motion_samples, run_qa_audit  # noqa: E402
from koubo.speech_sync import build_speech_skeleton, locate_phrase_time  # noqa: E402
from koubo.stock import _sha256_path, record_project_broll_usage  # noqa: E402
from koubo.visual_script import (  # noqa: E402
    compile_visual_script,
    init_visual_script,
    validate_visual_script,
)


def _write_tone_wav(path: Path, segs: list[tuple[float, float, float]], sr: int = 16000) -> Path:
    """按 (start, dur, freq) 生成发声段，中间留静音制造气口。"""
    total = max((s + d) for s, d, _ in segs)
    n = int(total * sr)
    audio = np.zeros(n, dtype=np.float32)
    rng = np.random.default_rng(7)
    for st, dur, freq in segs:
        i0 = int(st * sr)
        i1 = int((st + dur) * sr)
        t = np.arange(i1 - i0) / sr
        audio[i0:i1] = 0.6 * np.sin(2 * np.pi * freq * t) + 0.05 * rng.standard_normal(i1 - i0)
    pcm = (audio * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())
    return path


def _write_img(path: Path, color: tuple[int, int, int], w: int = 1280, h: int = 720) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(path), np.full((h, w, 3), color, dtype=np.uint8))
    return path


def _make_minimal_project(root: Path, name: str, storyboard: dict, subtitles: list[dict] | None = None) -> Path:
    proj = root / "projects" / name
    proj.mkdir(parents=True, exist_ok=True)
    (proj / "storyboard.json").write_text(json.dumps(storyboard, ensure_ascii=False, indent=2), encoding="utf-8")
    (proj / "subtitles.json").write_text(
        json.dumps(subtitles or [{"start": 0.0, "end": 4.0, "text": "测试字幕内容"}], ensure_ascii=False),
        encoding="utf-8",
    )
    return proj


def _find_check(report: dict, check_id: str) -> dict:
    for item in report.get("checks", []):
        if item.get("id") == check_id:
            return item
    raise AssertionError(f"Missing QA check: {check_id}")


class AttentionTests(unittest.TestCase):
    def test_repeated_word_half_open_scene(self):
        sk = {"lines": [{"words": [{"word": "再", "start": t, "end": t + .1} for t in (.9, 1., 2., 3.)]}]}
        def find(n):
            return locate_phrase_time(sk, "再", window_start=1., window_end=3., occurrence=n)
        self.assertEqual(find(None)["t"], 1.)
        self.assertEqual(find(2)["t"], 2.)
        self.assertIsNone(find(3))
        self.assertIsNone(find(0))

    def test_script_sync_and_idempotent_scaffold(self):
        from koubo.scaffold import generate_scaffold
        with tempfile.TemporaryDirectory() as td:
            p = _make_minimal_project(Path(td), "case", {"audio": {"sfx_cues": [{"sfx": "ui_click", "t": .1}]},
                "scenes": [{"id": "demo", "media_clip_id": "clip", "data": {"x": 2}}]},
                [{"start": 0., "end": 5., "text": "打开门再打开窗"}])
            cue = {"id": "second", "at_word": "打开", "occurrence": 2, "action": "窗户打开", "sfx": "wood_tap"}
            shot = {"id": "demo", "start": 0., "end": 5., "speech_cues": [cue],
                    "attention": dict(expect="能看见谁", focus="窗户", before="合拢", after="看到人", handoff="来人", cue="second"),
                    "lexicon_refs": ["#001"], "visual_vision": "左侧门扉依次打开，右侧的窗户打开露出来人"}
            vs = {"art_direction": {"concept": "日光下实景"}, "shots": [shot]}
            def compile_case():
                (p / "visual_script.json").write_text(json.dumps(vs), encoding="utf-8")
                compile_visual_script(p, strict=True)
                return json.loads((p / "storyboard.json").read_text(encoding="utf-8"))
            sb = compile_case()
            (p / "scenes.js").write_text("// custom")
            generate_scaffold(p)
            self.assertEqual((p / "scenes.js").read_text(), "// custom")
            self.assertEqual(sb, json.loads((p / "storyboard.json").read_text(encoding="utf-8")))
            self.assertEqual(sb["scenes"][0]["media_clip_id"], "clip")
            self.assertTrue(validate_visual_script(p, storyboard=sb)["ok"])
            sb["scenes"][0]["speech_cues"].clear()
            self.assertFalse(validate_visual_script(p, storyboard=sb)["ok"])
            t = sb["audio"]["sfx_cues"][-1]["t"]
            cue["occurrence"] = 1
            sb = compile_case()
            self.assertLess(sb["audio"]["sfx_cues"][-1]["t"], t)
            self.assertEqual(len(sb["audio"]["sfx_cues"]), 2)
            for patch in (dict(occurrence=3), dict(at_word="错词", t=1), dict(offset_ms=9999)):
                original = cue.copy()
                cue.update(patch)
                with self.assertRaises(ValueError):
                    compile_case()
                cue.clear()
                cue.update(original)
            shot["attention"]["cue"] = "missing"
            self.assertFalse(validate_visual_script(p, script_data=vs)["ok"])

    def test_shared_prop_keeps_audit_trail_and_rejects_duplicate(self):
        from koubo.ledger import build_footage_ledger
        with tempfile.TemporaryDirectory() as td:
            src = "assets/own/prop.png"
            sb = {"meta": {"duration": 4, "no_presenter": True}, "scenes": [
                dict(id="a", start=0, end=2, data={"props": {"lens": src}}),
                dict(id="b", start=2, end=4, prop_refs=["a/lens"])]}
            p = _make_minimal_project(Path(td), "prop", sb)
            _write_img(p / src, (30, 60, 70))
            ledger = build_footage_ledger(p)
            self.assertEqual(ledger["assets"][0]["usages"][0]["continuations"][0]["scene"], "b")
            sb["scenes"][1]["data"] = {"image": src}
            (p / "storyboard.json").write_text(json.dumps(sb))
            self.assertEqual(build_footage_ledger(p)["summary"]["reuse_violation_count"], 1)
            sb["scenes"][1]["prop_refs"] = ["missing/ref"]
            (p / "storyboard.json").write_text(json.dumps(sb))
            with self.assertRaises(ValueError):
                build_footage_ledger(p)

    def test_dynamic_sampling_and_camera_coverage(self):
        sc = dict(id="x", renderer="x", start=0., end=4., attention={"cue": "cut"},
                  speech_cues=[dict(id="cut", t=1., duration=.6)])
        self.assertEqual(_motion_samples({**sc, "end": 2.9}, False, 30),
                         [(.9, "BEFORE"), (1.27, "ACTION"), (1.68, "AFTER")])
        self.assertEqual(_motion_samples(sc, False, 30),
                         [(.9, "BEFORE"), (1., "EVOLVE_25"), (1.27, "ACTION"),
                          (2.4, "EVOLVE_60"), (3.52, "EVOLVE_88")])
        self.assertEqual(_motion_samples(sc, True, 30)[0], (0., "OPEN"))
        with tempfile.TemporaryDirectory() as td:
            sb = {"meta": {"duration": 4, "no_presenter": True}, "scenes": [sc]}
            p = _make_minimal_project(Path(td), "check", sb)
            (p / "scenes.js").write_text("// scale(1)")
            report = run_qa_audit(p, mode="plan")
            self.assertEqual(report["metrics"]["camera_motion_coverage"], 0)
            sc["no_edit"] = True
            self.assertEqual(_motion_samples(sc, True, 30), [])
            (p / "storyboard.json").write_text(json.dumps(sb))
            report = run_qa_audit(p, mode="plan")
            self.assertIsNone(report["metrics"]["camera_motion_coverage"])


class LexiconTests(unittest.TestCase):
    def test_catalog_loaded_with_expected_counts(self) -> None:
        summ = get_lexicon_summary()
        self.assertEqual(summ["motion_prompt_count"], 264)
        self.assertEqual(summ["film_style_count"], 48)
        self.assertEqual(summ["cinematic_count"], 722)
        self.assertEqual(summ["code_style_count"], 299)
        self.assertGreaterEqual(summ["motion_packs_count"], 8)
        self.assertEqual(summ["cinematic_categories_count"], 7)

    def test_cinematic_lexicon_search_and_lookup(self) -> None:
        item = get_cinematic_item("cx029")
        self.assertEqual(item["name_zh"], "荷兰角（倾斜镜头）")
        self.assertIn("Dutch Tilt", item["name_en"])
        self.assertTrue(item["meaning_zh"])
        hits = search_cinematic("布光", category="lighting", limit=5)
        self.assertTrue(hits)
        self.assertTrue(all(h["category"] == "lighting" for h in hits))
        # 中文检索能力
        self.assertTrue(search_cinematic("伦勃朗"))
        res = resolve_lexicon_refs(["cx029", "cx411"])
        self.assertEqual([m["id"] for m in res["motions"]], ["cx029", "cx411"])

    def test_code_video_styles_search_and_lookup(self) -> None:
        item = get_code_style("C-001")
        self.assertIn("水墨", item["name_zh"])
        self.assertTrue(item["prompt_zh"])
        self.assertTrue(item["suitable"])
        hits = search_code_styles("水墨", limit=5)
        self.assertTrue(hits)
        self.assertTrue(any("水墨" in h["name_zh"] for h in hits))
        cat_hits = search_code_styles("", category="webgl", limit=50)
        self.assertTrue(cat_hits)
        self.assertTrue(all(h["category"] == "webgl" for h in cat_hits))
        res = resolve_lexicon_refs(["C-001"])
        self.assertEqual([s["id"] for s in res["styles"]], ["C-001"])

    def test_lexicon_summary_includes_all_four_libraries(self) -> None:
        summ = get_lexicon_summary()
        for key in ("cinematic_lexicon_path", "code_video_styles_path"):
            self.assertIn(key, summ)
        total = summ["motion_prompt_count"] + summ["film_style_count"] + summ["cinematic_count"] + summ["code_style_count"]
        self.assertEqual(total, 264 + 48 + 722 + 299)

    def test_exact_lookup_by_id_slug_and_names(self) -> None:
        mp = get_motion_prompt("#001")
        self.assertEqual(mp["slug"], "pop-in")
        self.assertEqual(mp["name_zh"], "弹性入场")
        self.assertTrue(mp.get("spec_en"), "词条必须携带物理参数 spec_en")
        self.assertEqual(get_motion_prompt("pop-in")["id"], "#001")
        self.assertEqual(get_motion_prompt("弹性入场")["id"], "#001")
        fs = get_film_style("fh_08_bauhaus")
        self.assertEqual(fs["name_en"], "Bauhaus Geometric Modernism")
        self.assertTrue(fs.get("palette"))

    def test_search_and_resolve_refs(self) -> None:
        hits = search_motion_prompts("Dolly zoom", limit=3)
        self.assertTrue(any(h["id"] == "#032" for h in hits))
        styles = search_film_styles("暗房 复古", limit=3)
        self.assertTrue(styles)
        res = resolve_lexicon_refs(["#001 Pop-in", "fh_08_bauhaus", "#00000000"])
        self.assertEqual([m["id"] for m in res["motions"]], ["#001"])
        self.assertEqual([s["id"] for s in res["styles"]], ["fh_08_bauhaus"])
        self.assertIn("#00000000", res["unresolved"])

    def test_suggest_for_speech_matches_semantic_theme(self) -> None:
        res = suggest_for_speech("成本直接腰斩 50%，效率翻倍")
        self.assertIn("data_metric", res["themes"])
        self.assertTrue(res["motions"])
        res2 = suggest_for_speech("但是真相恰恰相反", has_emphasis=True, has_pause_before=True)
        self.assertIn("contrast_reversal", res2["themes"])


class SpeechSyncTests(unittest.TestCase):
    def test_build_skeleton_interpolates_words_and_locates_phrase_with_snap(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            proj = Path(td) / "p"
            (proj / "output").mkdir(parents=True)
            # 四句语音：句间留 0.5s 以上气口，最后一句内部也有小停顿
            segs = [
                (0.10, 1.60, 220.0),
                (2.30, 1.50, 210.0),
                (4.10, 1.70, 225.0),
                (6.30, 1.20, 215.0),
                (7.70, 1.60, 205.0),
            ]
            _write_tone_wav(proj / "voice_master.wav", segs)
            subs = [
                {"start": 0.10, "end": 1.70, "text": "为什么现在的 AI 写代码"},
                {"start": 2.30, "end": 3.80, "text": "越来越像一个真正的高级工程师"},
                {"start": 4.10, "end": 5.80, "text": "因为它学会了工程闭环"},
                {"start": 6.30, "end": 9.30, "text": "看到报错就回溯定位 直到全绿通过"},
            ]
            (proj / "subtitles.json").write_text(json.dumps(subs, ensure_ascii=False), encoding="utf-8")

            sk = build_speech_skeleton(proj, write=True)
            self.assertEqual(sk["word_timing_source"], "audio_aligned_interp")
            self.assertGreaterEqual(len(sk["lines"]), 4)
            self.assertTrue(all(ln["words"] for ln in sk["lines"]), "每句都必须有词级时间戳")
            self.assertGreaterEqual(sk["summary"]["significant_pause_count"], 1)
            self.assertTrue(sk["energy_curve"])

            # 词级定位：命中最后一句内的短语
            hit = locate_phrase_time(sk, "全绿通过", window_start=6.0, window_end=9.5)
            self.assertIsNotNone(hit)
            self.assertGreaterEqual(hit["t"], 6.3)
            self.assertLessEqual(hit["t"], 9.5)
            # 窗口过滤：窗口外不命中
            self.assertIsNone(locate_phrase_time(sk, "全绿通过", window_start=0.0, window_end=2.0))
            # snap_pause：目标词前 0.35s 内有气口时提前
            hit_snap = locate_phrase_time(sk, "全绿通过", window_start=6.0, window_end=9.5, snap_pause=True)
            self.assertIsNotNone(hit_snap)


class VisualScriptTests(unittest.TestCase):
    def test_init_validate_compile_full_loop(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            proj = Path(td) / "loop"
            (proj / "output").mkdir(parents=True)
            _write_tone_wav(proj / "voice_master.wav", [(0.10, 1.60, 220.0), (2.20, 1.40, 210.0), (4.00, 1.60, 225.0)])
            subs = [
                {"start": 0.10, "end": 1.70, "text": "为什么现在的 AI 写代码"},
                {"start": 2.20, "end": 3.60, "text": "越来越像高级工程师"},
                {"start": 4.00, "end": 5.60, "text": "因为它学会了工程闭环"},
            ]
            (proj / "subtitles.json").write_text(json.dumps(subs, ensure_ascii=False), encoding="utf-8")

            res = init_visual_script(proj, pacing="ultra", aspect="16:9")
            self.assertTrue(res["created"])
            vs = json.loads((proj / "visual_script.json").read_text(encoding="utf-8"))
            self.assertTrue(vs["_draft"])
            self.assertGreaterEqual(len(vs["shots"]), 2)
            # 初始画面稿带语音锚点候选（每个触发词都解析到了 local_t）
            for sh in vs["shots"]:
                for cue in sh["speech_cues"]:
                    self.assertIsNotNone(cue.get("local_t"))

            # 草稿校验应失败（占位画面描写）
            val_draft = validate_visual_script(proj)
            self.assertFalse(val_draft["ok"])

            # 若开场第一幕未填写 attention，必须硬拦截（禁止静态 PPT 开屏）
            vs["_draft"] = False
            vs["art_direction"]["concept"] = "暗夜极客终端风，深炭底+冷蓝点缀，磨砂玻璃信息层"
            vs["art_direction"]["material_and_lighting"] = "深炭底电影颗粒 + 边缘青蓝轮廓光（Rim light）"
            vs["art_direction"]["film_style_refs"] = ["fh_08_bauhaus"]
            for sh in vs["shots"]:
                sh["visual_vision"] = "左侧大标题砸落，右侧终端逐行输入，底栏进度条随人声能量呼吸"
                sh["camera_and_lighting"] = "开场 0.4s 推镜贴近主体，句末轻拉出"
                sh["lexicon_refs"] = ["#001", "#006"]
                sh["why"] = "开场钩子砸屏，终端隐喻 AI 自主执行"
                for cue in sh["speech_cues"]:
                    cue["action"] = f"念到「{cue['at_word']}」瞬间卡片弹入并过冲回弹"
            (proj / "visual_script.json").write_text(json.dumps(vs, ensure_ascii=False, indent=2), encoding="utf-8")
            val_missing_att = validate_visual_script(proj)
            self.assertFalse(val_missing_att["ok"], "开场第一幕留空 attention 必须被硬拦截")
            self.assertTrue(any("开场第一幕" in e for e in val_missing_att["errors"]), val_missing_att["errors"])

            # 补齐开场与转折幕 attention 后，应全部通过校验
            for sh in vs["shots"]:
                first_id = sh["speech_cues"][0]["id"] if sh["speech_cues"] else ""
                if first_id:
                    sh["attention"] = {
                        "expect": "代码能否自己修完报错",
                        "focus": "右侧终端执行窗口",
                        "before": "终端静止等待指令",
                        "cue": first_id,
                        "after": "关键词砸落并左移重排，右侧滑入全绿日志卡",
                        "handoff": "保留全绿标记衔接下一幕工程闭环",
                    }
            (proj / "visual_script.json").write_text(json.dumps(vs, ensure_ascii=False, indent=2), encoding="utf-8")

            val = validate_visual_script(proj)
            self.assertTrue(val["ok"], f"写实画面稿应通过校验: {val['errors']}")

            comp = compile_visual_script(proj, write_storyboard=True, strict=True)
            self.assertTrue(comp["validation"]["ok"])
            self.assertTrue((proj / "visual_script.resolved.json").is_file())
            self.assertTrue((proj / "asset_build_list.json").is_file())
            sb = json.loads((proj / "storyboard.json").read_text(encoding="utf-8"))
            self.assertEqual(len(sb["scenes"]), len(vs["shots"]))
            # 验证重新编译无 sfx 的画面稿不会冲掉已精修的画后音效
            sb["audio"]["sfx_cues"] = [{"t": 0.8, "name": "ui_click", "gain": 0.7, "visual_cue": "s01/cue_1"}]
            (proj / "storyboard.json").write_text(json.dumps(sb, ensure_ascii=False, indent=2), encoding="utf-8")
            compile_visual_script(proj, write_storyboard=True, strict=True)
            sb_after = json.loads((proj / "storyboard.json").read_text(encoding="utf-8"))
            self.assertEqual(len(sb_after["audio"]["sfx_cues"]), 1, "画后精修音效在画前留空重编译时不应被清空")
            # 每幕语音锚点必须已解析为 local_t
            for sc in sb["scenes"]:
                self.assertTrue(sc.get("speech_cues"))
                for cue in sc["speech_cues"]:
                    self.assertIsNotNone(cue.get("local_t"))
                    self.assertTrue(cue.get("matched_speech") or cue.get("t") is not None)
            self.assertIn("art_direction", sb["meta"])
            # 起手 scenes.js 含注意力闭环注释、不硬编码 cue 时长，并引导推进/视差/砸落原语
            comp2 = compile_visual_script(proj, write_scenes_js=True, overwrite_scenes_js=True)
            js_text = (proj / "scenes.js").read_text(encoding="utf-8")
            self.assertIn("ctx.cue", js_text)
            self.assertIn("注意力闭环", js_text)
            self.assertIn("KC.evalCamera", js_text)
            self.assertIn("KC.stampText", js_text)


class AntiDisguiseQaTests(unittest.TestCase):
    def test_retired_asset_disguised_inside_own_is_blocked(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            lib = root / "lib"
            ret_src = _write_img(lib / "images" / "kbd.jpg", (11, 22, 33))
            (lib / "index.json").write_text(
                json.dumps({"assets": [{"file": "images/kbd.jpg", "sha256": _sha256_path(ret_src), "retired": True, "retired_reason": "停用键盘"}]}),
                encoding="utf-8",
            )
            b_ledger = root / "broll_ledger.json"

            # 把已停用共享库素材拷贝进 assets/own/ 伪装自有素材 —— 必须被硬拦截
            proj = _make_minimal_project(root, "disguise_own", {
                "meta": {"aspect": "16:9", "no_presenter": True},
                "media_clips": [{"id": "c1", "src": "assets/own/kbd.jpg", "media_type": "image", "source": "own", "start": 0.0, "end": 4.0}],
                "scenes": [{"start": 0.0, "end": 4.0, "theme": "light", "template": "framed_media_callout", "data": {"clip_id": "c1"}}],
            })
            (proj / "assets" / "own").mkdir(parents=True, exist_ok=True)
            shutil.copy2(ret_src, proj / "assets" / "own" / "kbd.jpg")
            rep = run_qa_audit(proj, mode="plan", broll_ledger_path=b_ledger, primitive_ledger_path=root / "p.json", library_dir=lib)
            self.assertEqual(_find_check(rep, "cross_project_broll_reuse")["severity"], "fail")

    def test_recent_library_asset_disguised_inside_own_is_blocked(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            lib = root / "lib"
            rec_src = _write_img(lib / "images" / "rec.jpg", (44, 55, 66))
            (lib / "index.json").write_text(
                json.dumps({"assets": [{"file": "images/rec.jpg", "sha256": _sha256_path(rec_src)}]}),
                encoding="utf-8",
            )
            b_ledger = root / "broll_ledger.json"
            record_project_broll_usage("prev_1", [rec_src], ledger_path=b_ledger)

            proj = _make_minimal_project(root, "disguise_recent", {
                "meta": {"aspect": "16:9", "no_presenter": True},
                "media_clips": [{"id": "c1", "src": "assets/own/rec.jpg", "media_type": "image", "source": "own", "start": 0.0, "end": 4.0}],
                "scenes": [{"start": 0.0, "end": 4.0, "theme": "light", "template": "framed_media_callout", "data": {"clip_id": "c1"}}],
            })
            (proj / "assets" / "own").mkdir(parents=True, exist_ok=True)
            shutil.copy2(rec_src, proj / "assets" / "own" / "rec.jpg")
            rep = run_qa_audit(proj, mode="plan", broll_ledger_path=b_ledger, primitive_ledger_path=root / "p.json", library_dir=lib)
            self.assertEqual(_find_check(rep, "cross_project_broll_reuse")["severity"], "fail")

    def test_scene_embedded_media_is_scanned_and_blocked(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            lib = root / "lib"
            ret_src = _write_img(lib / "images" / "kbd2.jpg", (77, 88, 99))
            (lib / "index.json").write_text(
                json.dumps({"assets": [{"file": "images/kbd2.jpg", "sha256": _sha256_path(ret_src), "retired": True, "retired_reason": "停用键盘二"}]}),
                encoding="utf-8",
            )
            # media_clips 为空，旧素材塞在 scene.data 里
            proj = _make_minimal_project(root, "scene_embed", {
                "meta": {"aspect": "16:9", "no_presenter": True},
                "media_clips": [],
                "scenes": [{"start": 0.0, "end": 4.0, "data": {"img": "assets/stock/kbd2.jpg"}}],
            })
            (proj / "assets" / "stock").mkdir(parents=True, exist_ok=True)
            shutil.copy2(ret_src, proj / "assets" / "stock" / "kbd2.jpg")
            rep = run_qa_audit(proj, mode="plan", broll_ledger_path=root / "b.json", primitive_ledger_path=root / "p.json", library_dir=lib)
            self.assertEqual(_find_check(rep, "cross_project_broll_reuse")["severity"], "fail")

    def test_allow_cross_project_reuse_requires_reason(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            lib = root / "lib"
            rec_src = _write_img(lib / "images" / "rec2.jpg", (10, 30, 50))
            (lib / "index.json").write_text(json.dumps({"assets": [{"file": "images/rec2.jpg", "sha256": _sha256_path(rec_src)}]}), encoding="utf-8")
            b_ledger = root / "broll_ledger.json"
            record_project_broll_usage("prev_x", [rec_src], ledger_path=b_ledger)

            proj = _make_minimal_project(root, "bypass_no_reason", {
                "meta": {"aspect": "16:9", "no_presenter": True},
                "media_clips": [{"id": "c1", "src": "assets/stock/rec2.jpg", "media_type": "image", "source": "stock", "start": 0.0, "end": 4.0, "allow_cross_project_reuse": True}],
                "scenes": [{"start": 0.0, "end": 4.0, "theme": "light", "template": "framed_media_callout", "data": {"clip_id": "c1"}}],
            })
            (proj / "assets" / "stock").mkdir(parents=True, exist_ok=True)
            shutil.copy2(rec_src, proj / "assets" / "stock" / "rec2.jpg")
            rep = run_qa_audit(proj, mode="plan", broll_ledger_path=b_ledger, primitive_ledger_path=root / "p.json", library_dir=lib)
            self.assertEqual(_find_check(rep, "cross_project_broll_reuse")["severity"], "fail")

            # 写了理由的豁免应降级为告警
            proj2 = _make_minimal_project(root, "bypass_with_reason", {
                "meta": {"aspect": "16:9", "no_presenter": True},
                "media_clips": [{"id": "c1", "src": "assets/stock/rec2.jpg", "media_type": "image", "source": "stock", "start": 0.0, "end": 4.0, "allow_cross_project_reuse": True, "reuse_reason": "系列续集强连贯场景"}],
                "scenes": [{"start": 0.0, "end": 4.0, "theme": "light", "template": "framed_media_callout", "data": {"clip_id": "c1"}}],
            })
            (proj2 / "assets" / "stock").mkdir(parents=True, exist_ok=True)
            shutil.copy2(rec_src, proj2 / "assets" / "stock" / "rec2.jpg")
            rep2 = run_qa_audit(proj2, mode="plan", broll_ledger_path=b_ledger, primitive_ledger_path=root / "p.json", library_dir=lib)
            self.assertEqual(_find_check(rep2, "cross_project_broll_reuse")["severity"], "warn")


class CanvasCueApiTests(unittest.TestCase):
    def test_canvas_cue_api_binds_speech_anchor_in_chrome(self) -> None:
        from playwright.sync_api import sync_playwright
        from koubo.config import STAGE_HTML_PATH

        errors: list[str] = []
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="chrome", headless=True, args=["--disable-gpu-sandbox"])
            try:
                page = browser.new_page(viewport={"width": 1280, "height": 720})
                page.on("pageerror", lambda err: errors.append(str(err)))
                page.goto(STAGE_HTML_PATH.resolve().as_uri(), wait_until="load")
                page.add_script_tag(
                    content="""
                    window.KouboCanvas.defineScene("cue_scene", function (ctx) {
                      const p = ctx.cue("全绿通过", 0.35, ctx.math.easeOutCubic);
                      const energy = ctx.speech ? ctx.speech.energy : -1;
                      const active = ctx.speech && ctx.speech.activeWord;
                      return ctx.el("div", {
                        style: { position: "absolute", inset: "0", background: "#101418" },
                        text: [p.toFixed(3), energy.toFixed(3), active || ""].join("|"),
                      });
                    });
                    """
                )
                sb = {
                    "meta": {"aspect": "16:9", "width": 1280, "height": 720},
                    "_speech": {
                        "duration": 10.0,
                        "words": [
                            {"w": "全", "s": 4.0, "e": 4.3},
                            {"w": "绿", "s": 4.3, "e": 4.6},
                            {"w": "通", "s": 4.6, "e": 4.9},
                            {"w": "过", "s": 4.9, "e": 5.2},
                        ],
                        "pauses": [{"start": 3.2, "end": 3.85, "dur": 0.65}],
                        "emphasis_peaks": [{"w": "绿", "t": 4.3, "db": 4.2}],
                        "energy_hz": 20,
                        "energy_curve": [0.0] * 80 + [0.9] * 80 + [0.1] * 40,
                        "scene_cues": {},
                    },
                    "scenes": [
                        {"id": "s1", "renderer": "cue_scene", "start": 3.5, "end": 6.0,
                         "speech_cues": [{"id": "cue_1", "at_word": "全绿通过", "t": 4.0, "local_t": 0.5}]},
                    ],
                }
                page.evaluate("sb => window.loadStoryboard(sb)", sb)
                sequence = page.evaluate("""() => {
                    const kc = window.KouboCanvas, sc = kc.getStoryboard().scenes[0];
                    sc.data = {props:{lens:"lens.png"}};
                    if (!kc.prop("s1","lens").endsWith("lens.png")) throw new Error("missing lens");
                    sc.speech_cues.push({id:"again", at_word:"全绿通过", local_t:1.5, duration:.6});
                    return [kc.getCueTime(sc, "全绿通过"), kc.evalCue(sc, 2, "missing"),
                            ...[6.2, 4, 5.3, 6.2].map(t => kc.beat(t, "s1", "again", x => x))];
                }""")
                np.testing.assert_allclose(sequence, [.5, 0, 1, 0, .5, 1])
                before = page.evaluate("t => { window.renderAt(t); return document.querySelector('#scenes-layer').innerText; }", 3.9)
                after = page.evaluate("t => { window.renderAt(t); return document.querySelector('#scenes-layer').innerText; }", 5.0)
            finally:
                browser.close()

        self.assertEqual(errors, [])
        # 词出口前 cue 进度=0，出口后=1；speech.energy 在发声段 > 0
        self.assertTrue(before.split("|")[0].startswith("0.0"), before)
        self.assertTrue(after.split("|")[0].startswith("1.0"), after)
        self.assertGreater(float(after.split("|")[1]), 0.0)

    def test_anti_ppt_canvas_primitives_and_frozen_motion_gate(self) -> None:
        from playwright.sync_api import sync_playwright
        from koubo.compose import _build_subtitle_renderer
        from koubo.config import STAGE_HTML_PATH
        from koubo.qa import generate_contact_sheet

        # 1. 验证底部字幕重点词动态字号与 **标记** + auto_numbers 正常渲染且不崩溃
        sub_r = _build_subtitle_renderer(
            1920,
            1080,
            {
                "subtitle": {
                    "style": "capsule_dark",
                    "emphasis_scale": 1.22,
                    "auto_numbers": True,
                    "accent_words": ["AI"],
                    "accent_color": "#D6C2FF",
                }
            },
        )
        self.assertGreater(sub_r.accent_font_size, sub_r.font_size)
        spans = sub_r._split_accent_spans("用 **AI** 自动发了 104 条视频")
        self.assertIn(("AI", True), spans)
        self.assertTrue(any(seg.startswith("104") and acc for seg, acc in spans), spans)
        frame = np.zeros((1080, 1920, 3), dtype=np.uint8)
        sub_r.render_overlay(frame, "用 **AI** 自动发了 104 条视频")
        self.assertGreater(int(frame[900:].sum()), 0)

        # 2. 验证新画布原语（camera/parallax/reflow/stampText/rollingNumber/kineticSubtitle/dialogueStream/progressRail）在真实 Chrome 零报错运行
        errors: list[str] = []
        with sync_playwright() as pw:
            browser = pw.chromium.launch(channel="chrome", headless=True, args=["--disable-gpu-sandbox"])
            try:
                page = browser.new_page(viewport={"width": 1280, "height": 720})
                page.on("pageerror", lambda err: errors.append(str(err)))
                page.goto(STAGE_HTML_PATH.resolve().as_uri(), wait_until="load")
                page.add_script_tag(
                    content="""
                    window.KouboCanvas.defineScene("rich_motion", function (ctx) {
                      const k = ctx.cue("hit");
                      const cam = ctx.camera([
                        { t: 0, zoom: 1.0, x: 0, y: 0 },
                        { t: 1.6, focusX: 0.7, focusY: 0.45, zoom: 1.28, rotate: -1.2 },
                      ]);
                      const rf = ctx.reflow(k);
                      return ctx.cameraFrame(cam, { style: { background: "#14161D" } },
                        ctx.parallax(0.35, cam, { style: { background: "radial-gradient(circle at 30% 30%, #2B2450, #111319)" } }),
                        ctx.parallax(1.0, cam, {},
                          ctx.el("div", { style: Object.assign({ position: "absolute", left: "120px", top: "140px" }, rf.heroStyle) },
                            ctx.stampText(["全自动发了", { text: "104", accent: true, scale: 1.25 }, "条"], { fontSize: 64 }),
                            ctx.rollingNumber(0, 52666, k, { prefix: "+", style: { fontSize: "40px", color: "#D6C2FF" } })
                          ),
                          ctx.el("div", { style: Object.assign({ position: "absolute", right: "100px", top: "180px", padding: "24px", background: "#fff", color: "#111" }, rf.incomingStyle) },
                            ctx.dialogueStream([{ at: 0, text: "旧句上推" }, { at: 0.6, text: "但是我会写代码", accentWord: "写代码" }], { height: "140px", fontSize: 28, color: "#111" })
                          )
                        ),
                        ctx.parallax(1.3, cam, {},
                          ctx.progressRail([{ label: "订阅", value: "¥13.8" }, { label: "渲染", value: "¥1.1" }], 1, { totalLabel: "累计 ¥14.9", style: { position: "absolute", top: "28px", left: "40px" } }),
                          ctx.kineticSubtitle({ emphasisWords: ["自动"], style: { position: "absolute", bottom: "40px", left: "80px", right: "80px" } })
                        )
                      );
                    });
                    """
                )
                sb = {
                    "meta": {"aspect": "16:9", "width": 1280, "height": 720},
                    "_speech": {
                        "duration": 4.0,
                        "words": [
                            {"w": "全", "s": 0.2, "e": 0.4},
                            {"w": "自动", "s": 0.4, "e": 0.9},
                            {"w": "104", "s": 0.9, "e": 1.4},
                        ],
                        "pauses": [],
                        "emphasis_peaks": [],
                        "energy_hz": 20,
                        "energy_curve": [0.5] * 80,
                        "scene_cues": {},
                    },
                    "scenes": [
                        {
                            "id": "s01",
                            "renderer": "rich_motion",
                            "start": 0.0,
                            "end": 3.0,
                            "camera_motion": {"kind": "pan_push", "from": 1.0, "to": 1.08, "dx": -30, "dy": -10},
                            "speech_cues": [{"id": "hit", "at_word": "104", "t": 0.9, "local_t": 0.9, "duration": 0.5}],
                        }
                    ],
                }
                page.evaluate("sb => window.loadStoryboard(sb)", sb)
                t0_html = page.evaluate("() => { window.renderAt(0.2); return document.querySelector('#scenes-layer').innerHTML; }")
                t1_html = page.evaluate("() => { window.renderAt(1.5); return document.querySelector('#scenes-layer').innerHTML; }")
                self.assertIn("koubo-stamp-text", t1_html)
                self.assertIn("koubo-progress-rail", t1_html)
                self.assertIn("koubo-kinetic-subtitle", t1_html)
                self.assertIn("52,666", t1_html)
                self.assertNotEqual(t0_html, t1_html)
            finally:
                browser.close()
        self.assertEqual(errors, [])

        # 3. 验证静止 PPT 画面在 contact_sheet + QA 门禁中被硬拦截（attention_motion_alive == fail）
        with tempfile.TemporaryDirectory() as td:
            sb_frozen = {
                "meta": {"duration": 3.5, "no_presenter": True, "aspect": "16:9", "width": 1280, "height": 720},
                "scenes": [{
                    "id": "s01",
                    "renderer": "s01",
                    "start": 0.0,
                    "end": 3.5,
                    "attention": {"expect": "是否变化", "focus": "居中文字", "before": "静止", "cue": "hit", "after": "变大", "handoff": "结束"},
                    "speech_cues": [{"id": "hit", "at_word": "变化", "t": 1.2, "local_t": 1.2, "duration": 0.5}],
                }],
            }
            p_frz = _make_minimal_project(Path(td), "frozen_case", sb_frozen)
            (p_frz / "scenes.js").write_text(
                'window.KouboCanvas.defineScene("s01", function(ctx){ return ctx.el("div",{style:{position:"absolute",inset:"0",background:"#20242c",color:"#fff",fontSize:"60px",display:"flex",alignItems:"center",justifyContent:"center"}},"完全静止的PPT"); });',
                encoding="utf-8",
            )
            cs = generate_contact_sheet(p_frz, from_final=False, compact=True)
            self.assertIn("s01", cs["motion_audit"]["frozen_scenes"])
            rep = run_qa_audit(p_frz, mode="plan")
            self.assertEqual(_find_check(rep, "attention_motion_alive")["severity"], "fail")


if __name__ == "__main__":
    unittest.main()
