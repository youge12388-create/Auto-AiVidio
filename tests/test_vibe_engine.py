"""Lightweight unit tests for the Vibe Motion core (vibe.py + vibe/vibe_kit.js + vibe/stage.html)."""
from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
VIBE_DIR = ROOT / "vibe"
STAGE_HTML = VIBE_DIR / "stage.html"


class TestVibeMotionCore(unittest.TestCase):
    def test_music_preview_action_peaks_and_launcher(self) -> None:
        import vibe

        with tempfile.TemporaryDirectory(dir=ROOT) as td:
            proj = Path(td)
            mix = proj / "output" / "mixed_audio_preview.wav"
            meta = {"audioMode": "bgm_direct", "skipLoudness": True, "soundActions": [
                {"action": "输入", "name": "keyboard_burst", "start": .3, "end": .6}
            ]}
            key = {"name": "keyboard_burst", "t": .45, "align": "peak"}

            def preview(cues):
                return vibe._render_audio_master(proj / "input.mp4", 1.5, meta, cues, mix, proj)

            for cues in ([], [dict(key, gain=0)], [dict(key, t=1.1)], [dict(key, name="ui_click")]):
                with self.subTest(cues=cues), self.assertRaisesRegex(ValueError, "输入"):
                    preview(cues)
            self.assertFalse(mix.exists())
            launcher = vibe._write_preview_launcher(proj, media=preview([key]))
            self.assertIn("output/mixed_audio_preview.wav", launcher.read_text(encoding="utf8"))
            self.assertGreater(abs(vibe._load_wav_stereo(mix)[14400:28800]).max(), .01)

    def test_vibe_cli_help(self) -> None:
        res = subprocess.run(
            [sys.executable, str(ROOT / "vibe.py"), "--help"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=True,
        )
        for cmd in ("analyze", "voice", "preview", "render"):
            self.assertIn(cmd, res.stdout)

    def test_vibe_kit_deterministic_springs_and_webgl_stage(self) -> None:
        demo_film = ROOT / "projects" / "vibe_user_demo" / "film.js"
        if not demo_film.is_file():
            self.skipTest("Local demo project projects/vibe_user_demo/film.js not present")
        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                headless=True,
                args=[
                    "--allow-file-access-from-files",
                    "--enable-webgl",
                    "--ignore-gpu-blocklist",
                ],
            )
            page = browser.new_page(viewport={"width": 1920, "height": 1080})
            url = f"{STAGE_HTML.as_uri()}?mode=render&film=../projects/vibe_user_demo/film.js"
            page.goto(url, wait_until="load")
            page.wait_for_function("() => window.__vibeReady === true", timeout=15000)

            res = page.evaluate(
                """() => {
                    const K = window.VibeKit;
                    const s0 = K.spring(0);
                    const sMid = K.spring(0.25, { stiffness: 200, damping: 16 });
                    const sEnd = K.spring(3.0, { stiffness: 200, damping: 16 });
                    const p1 = window.__vibeFramePlan(1.5);
                    const p4 = window.__vibeFramePlan(11.0);
                    const meta = window.__vibeMeta();
                    window.__vibeRender(3.55, 'back');
                    window.__vibeRender(3.55, 'front');
                    return {
                        s0, sMid, sEnd,
                        p1Mode: p1.passMode,
                        p4Mode: p4.passMode,
                        sfxCount: (meta.sfx || []).length,
                        subCount: (meta.subtitles || []).length,
                    };
                }"""
            )
            browser.close()

        self.assertEqual(res["s0"], 0)
        self.assertGreater(res["sMid"], 0.6)
        self.assertAlmostEqual(res["sEnd"], 1.0, places=3)
        self.assertEqual(res["p1Mode"], "sandwich")
        self.assertEqual(res["p4Mode"], "full")
        self.assertGreaterEqual(res["sfxCount"], 20)
        self.assertGreaterEqual(res["subCount"], 5)

    def test_vibe_anime_route_a_single_pass_stage(self) -> None:
        anime_film = ROOT / "projects" / "vibe_anime_demo" / "film.js"
        if not anime_film.is_file():
            self.skipTest("Local demo project projects/vibe_anime_demo/film.js not present")
        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                headless=True,
                args=[
                    "--allow-file-access-from-files",
                    "--enable-webgl",
                    "--ignore-gpu-blocklist",
                ],
            )
            page = browser.new_page(viewport={"width": 1920, "height": 1080})
            url = f"{STAGE_HTML.as_uri()}?mode=render&film=../projects/vibe_anime_demo/film.js"
            page.goto(url, wait_until="load")
            page.wait_for_function("() => window.__vibeReady === true", timeout=15000)

            res = page.evaluate(
                """() => {
                    const p1 = window.__vibeFramePlan(1.45);
                    const meta = window.__vibeMeta();
                    window.__vibeRender(1.45, 'all');
                    const cardCues = (meta.sfx || []).filter(s => String(s.name).startsWith('card_deal_'));
                    return {
                        p1Mode: p1.passMode,
                        totalSfx: (meta.sfx || []).length,
                        cardDeals: cardCues.length,
                        hasStereoPan: cardCues.some(s => Math.abs(s.pan || 0) > 0.3),
                    };
                }"""
            )
            browser.close()

        self.assertEqual(res["p1Mode"], "full")
        self.assertGreaterEqual(res["cardDeals"], 14)
        self.assertTrue(res["hasStereoPan"])

    def test_render_cli_hard_gates_block_without_preview_or_approval(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / "gate_proj"
            out_dir = proj / "output"
            out_dir.mkdir(parents=True, exist_ok=True)

            # 1) vibe.py render blocks when preview_sheet.jpg is missing
            r1 = subprocess.run(
                [sys.executable, str(ROOT / "vibe.py"), "render", str(proj)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            self.assertEqual(r1.returncode, 2)
            self.assertIn("[GATE BLOCKED]", r1.stderr)

            # 2) vibe.py render STILL blocks when preview_sheet.jpg exists but --approved is missing
            (out_dir / "preview_sheet.jpg").write_bytes(b"\xff\xd8\xff")
            r2 = subprocess.run(
                [sys.executable, str(ROOT / "vibe.py"), "render", str(proj)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            self.assertEqual(r2.returncode, 2)
            self.assertIn("[GATE BLOCKED]", r2.stderr)
            self.assertIn("--approved", r2.stderr)

            # 3) make_video.py render blocks when contact_sheet.jpg is missing
            r3 = subprocess.run(
                [sys.executable, str(ROOT / "make_video.py"), "render", str(proj)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            self.assertEqual(r3.returncode, 2)
            self.assertIn("[GATE BLOCKED]", r3.stderr)

            # 4) make_video.py render STILL blocks when contact_sheet.jpg exists but --approved is missing
            (out_dir / "contact_sheet.jpg").write_bytes(b"\xff\xd8\xff")
            r4 = subprocess.run(
                [sys.executable, str(ROOT / "make_video.py"), "render", str(proj)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            self.assertEqual(r4.returncode, 2)
            self.assertIn("[GATE BLOCKED]", r4.stderr)
            self.assertIn("--approved", r4.stderr)

    def test_cinema_micro3d_optical_geo_and_physics(self) -> None:
        """Verify VibeKit Cinema Micro-3D upgrades: PMREM IBL, PCF shadows, optical DOF+HDR shutter, Geo.* & Physics.*."""
        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                headless=True,
                args=[
                    "--allow-file-access-from-files",
                    "--enable-webgl",
                    "--ignore-gpu-blocklist",
                ],
            )
            page = browser.new_page(viewport={"width": 640, "height": 360})
            errors: list[str] = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.goto(f"{STAGE_HTML.as_uri()}?mode=render&w=640&h=360", wait_until="load")

            res = page.evaluate(
                """() => {
                    const K = window.VibeKit;
                    const cv = document.createElement('canvas');
                    cv.width = 640; cv.height = 360;
                    const studio = K.createStudio3D(cv, { width: 640, height: 360, shadows: true, envMap: 'apple_softbox', optical: true });
                    studio.scene.background = new THREE.Color(0xf2d4c2);

                    const win = K.Geo.createMacWindow3D({ width: 4.0, height: 2.5, x: 0, y: 0, z: 0 });
                    const btn = K.Geo.createPillButton3D({ label: 'do nothing', baseY: 0.1 });
                    btn.setPress(0.8);
                    win.group.add(btn.group);
                    const toast = K.Geo.createToast3D({ title: 'test.html', body: 'ok' });
                    const file = K.Geo.createFileIcon3D({ label: 'test.html' });
                    const star = new THREE.Mesh(
                      K.Geo.makeSparkleStarGeo(0.4, 0.09, 0.14),
                      new THREE.MeshPhysicalMaterial({ color: 0x3b82f6, clearcoat: 0.9 })
                    );
                    star.castShadow = true;
                    studio.scene.add(win.group, toast.group, file.group, star);

                    const segs = [
                      { t0: 0.0, t1: 0.5, type: 'jump', from: [-1, 0, 0], to: [1, 0, 0], apexH: 0.8 },
                      { t0: 0.5, t1: 1.0, type: 'idle', pos: [1, 0, 0] },
                    ];
                    const midPose = K.Physics.evalJumpTrack(0.28, segs);
                    const landPose = K.Physics.evalJumpTrack(0.52, segs);
                    const dockW = K.Physics.evalDockWave(1.0, 1.0, 0.4, 0.8);
                    const camRes = K.Physics.evalCameraRig(0.3, [
                      { t: 0, pos: [0, 3, 6], target: [0, 0, 0], fov: 28, aperture: 2.0 },
                      { t: 1, pos: [2, 3, 6], target: [0, 0, 0], fov: 28, aperture: 1.5 },
                    ], studio.camera);

                    studio.renderPass(0.28, 'all', (ts) => {
                      const p = K.Physics.evalJumpTrack(ts, segs);
                      star.position.set(p.x, p.y + 0.4, p.z);
                      studio.setShadowCenter(p.x, 0, p.z, 6.0);
                      return { focusDist: camRes.focusDist, aperture: 2.0, maxBlur: 14.0 };
                    }, { optical: true, shutter: 0.016, shutterSamples: 4 });

                    // Sample center pixel from rendered WebGL canvas to confirm non-blank optical output
                    const gl = studio.renderer.getContext();
                    const px = new Uint8Array(4);
                    gl.readPixels(320, 180, 1, 1, gl.RGBA, gl.UNSIGNED_BYTE, px);
                    return {
                      hasEnv: Boolean(studio.scene.environment),
                      shadowsOn: Boolean(studio.renderer.shadowMap.enabled),
                      winDots: win.dots.length,
                      midY: midPose.y,
                      midStretch: midPose.sy,
                      landSquash: landPose.sy,
                      volPreserve: midPose.sx * midPose.sy * midPose.sz,
                      dockScale: dockW.scale,
                      focusDist: camRes.focusDist,
                      centerLuma: px[0] + px[1] + px[2],
                    };
                }"""
            )
            browser.close()

        self.assertEqual(errors, [])
        self.assertTrue(res["hasEnv"])
        self.assertTrue(res["shadowsOn"])
        self.assertEqual(res["winDots"], 3)
        self.assertGreater(res["midY"], 0.45)
        self.assertLess(res["landSquash"], 0.96)
        self.assertAlmostEqual(res["volPreserve"], 1.0, places=2)
        self.assertGreater(res["dockScale"], 1.05)
        self.assertGreater(res["focusDist"], 4.0)
        self.assertGreater(res["centerLuma"], 30)

    def test_vibe_standalone_voiceover_speech_sync_and_light_subtitles(self) -> None:
        """Verify standalone voiceover (no input.mp4) -> BGM ducked mix -> VibeKit.Speech cues -> light_glass subtitles -> sound_pass."""
        import json
        import wave
        import numpy as np
        import vibe

        sys.path.insert(0, str(ROOT / "src"))
        from koubo.speech_sync import build_speech_skeleton
        from koubo.sound_pass import apply_sound_pass, build_sound_brief

        with tempfile.TemporaryDirectory(dir=ROOT) as td:
            proj = Path(td)
            sr = 48000
            dur = 3.2
            t_arr = np.linspace(0.0, dur, int(sr * dur), endpoint=False, dtype=np.float32)
            # Speech-like harmonic bursts at 0.25..1.40s and 1.75..2.95s
            env = np.zeros_like(t_arr)
            env[(t_arr >= 0.25) & (t_arr <= 1.40)] = 0.42
            env[(t_arr >= 1.75) & (t_arr <= 2.95)] = 0.48
            sig = env * (0.65 * np.sin(2 * np.pi * 220 * t_arr) + 0.35 * np.sin(2 * np.pi * 660 * t_arr))
            pcm = np.clip(sig * 32767.0, -32768, 32767).astype(np.int16)
            voice_wav = proj / "voice_master.wav"
            with wave.open(str(voice_wav), "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(sr)
                wf.writeframes(pcm.tobytes())

            subs = [
                {"start": 0.20, "end": 1.45, "text": "谁说纯动画做不出电影质感"},
                {"start": 1.70, "end": 3.00, "text": "现在直接词级驱动 3D 镜头"},
            ]
            (proj / "subtitles.json").write_text(json.dumps(subs, ensure_ascii=False), encoding="utf-8")

            # 1) Build word-level speech skeleton & standalone voice timeline
            sk = build_speech_skeleton(proj, write=True)
            self.assertGreaterEqual(sk["summary"]["word_count"], 12)
            sp_js = vibe._write_speech_stage_data(proj)
            self.assertIsNotNone(sp_js)
            self.assertTrue(sp_js.is_file())

            # 2) Render standalone voiceover + ducked real BGM + peak SFX (no input.mp4!)
            meta = {
                "audioMode": "voice",
                "bgm": "bgm_groove_tech",
                "bgmSilenceRanges": [[1.45, 1.70]],
                "masterProfile": "viral_explainer",
                "subtitleStyle": "light_glass",
            }
            sfx_cues = [{"t": 1.75, "name": "ui_click", "gain": 0.35, "align": "peak"}]
            out_mix = proj / "output" / "mixed_audio_preview.wav"
            vibe._render_audio_master(proj / "input.mp4", dur, meta, sfx_cues, out_mix, proj=proj)
            self.assertTrue(out_mix.is_file())
            mixed = vibe._load_wav_stereo(out_mix)
            self.assertGreater(float(np.max(np.abs(mixed))), 0.1)

            # 3) Write minimal film.js using ctx.speech.cue + subtitles:"auto" + light_glass subtitleStyle
            (proj / "film.js").write_text(
                """
                VibeKit.defineFilm({
                  meta: { duration: 3.2, audioMode: 'voice', bgm: 'bgm_groove_tech', subtitleStyle: 'light_glass' },
                  subtitles: 'auto',
                  sfx: [{ t: 1.75, name: 'ui_click', gain: 0.35, align: 'peak' }],
                  passMode: () => 'full',
                  setup(ctx) { ctx.scene.background = new THREE.Color(0xf6e6dc); },
                  render(ctx, t, pass) { ctx.studio.renderer.render(ctx.scene, ctx.camera); }
                });
                """,
                encoding="utf-8",
            )
            with sync_playwright() as pw:
                browser, page, cdp, film_meta = vibe._open_stage_page(pw, proj, 640, 360, external_sub=False)
                try:
                    check = page.evaluate(
                        """() => {
                            const K = window.VibeKit;
                            const sp = K.Speech.createController(window.__VIBE_SPEECH, window.__VIBE_SUBTITLES);
                            const hit = sp.wordTime('电影质感');
                            const hitSnap = sp.wordTime('现在', { snapPause: true });
                            const before = sp.cue(hit.t - 0.15, '电影质感', 0.35);
                            const after = sp.cue(hit.t + 0.40, '电影质感', 0.35);
                            const enSpeak = sp.energy(0.8);
                            const enPause = sp.energy(1.58);
                            const pill = document.getElementById('sub-pill');
                            const hasLightClass = pill.classList.contains('sub-light-glass');
                            window.__vibeApplySubtitleStyle('cinema_clean');
                            const hasCleanClass = pill.classList.contains('sub-cinema-clean');
                            window.__vibeApplySubtitleStyle('light_glass');
                            return {
                                hasData: sp.hasData,
                                hitT: hit.t,
                                hitSnapT: hitSnap.t,
                                snapped: hitSnap.snappedToPause,
                                before,
                                after,
                                enSpeak,
                                enPause,
                                hasLightClass,
                                hasCleanClass,
                            };
                        }"""
                    )
                finally:
                    browser.close()

            self.assertTrue(check["hasData"])
            self.assertGreater(check["hitT"], 0.4)
            self.assertLess(check["hitT"], 1.5)
            self.assertEqual(check["before"], 0)
            self.assertAlmostEqual(check["after"], 1.0, places=3)
            self.assertGreater(check["enSpeak"], check["enPause"])
            self.assertTrue(check["hasLightClass"])
            self.assertTrue(check["hasCleanClass"])
            self.assertEqual(len(film_meta.get("subtitles") or []), 2)

            # 4) Verify sound_pass bridge picks up voice mode, BGM style, and speech lines
            (proj / "output" / "vibe_audio_manifest.json").write_text(
                json.dumps({
                    "engine": "vibe",
                    "project": proj.name,
                    "duration": dur,
                    "has_video": False,
                    "audio_mode": "voice",
                    "voice_file": "voice_master.wav",
                    "meta": meta,
                    "sfx": sfx_cues,
                    "preview_mix_path": "output/mixed_audio_preview.wav",
                }, ensure_ascii=False),
                encoding="utf-8",
            )
            brief = build_sound_brief(proj, write=True)
            self.assertEqual(brief["audio_skeleton"]["bgm_style"], "groove_tech")
            self.assertEqual(brief["audio_skeleton"]["master_profile"], "viral_explainer")
            self.assertGreaterEqual(len(brief["scenes"]), 2)
            polish = apply_sound_pass(proj, render_preview_mix=False)
            self.assertEqual(polish["qa_fail"], 0)


if __name__ == "__main__":
    unittest.main()
