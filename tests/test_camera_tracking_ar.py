"""Camera solving, deterministic AR primitives and host-only Chromium pixel regressions."""
from __future__ import annotations

import json
import shutil
import subprocess
import uuid
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import cv2
import numpy as np
from scipy.spatial.transform import Rotation

import vibe
from koubo import camera_track as track


def _texture(rng, tint):
    # Fixed world-space grain, alternating tiles and printed markings at several scales.
    y, x = np.indices((640, 960))
    value = 118 + 32 * ((x // 60 + y // 60) % 2) + rng.normal(0, 18, x.shape)
    img = np.clip(value[..., None] * tint, 0, 255).astype(np.uint8)
    for i in range(1150):
        a, b = map(int, rng.integers([0, 0], [960, 640]))
        color = tuple(map(int, rng.integers(10, 246, 3)))
        cv2.circle(img, (a, b), int(rng.integers(2, 10)), color, -1, cv2.LINE_AA)
        if i % 18 == 0:
            cv2.putText(img, str(i), (a, b), cv2.FONT_HERSHEY_SIMPLEX, .65, color, 2, cv2.LINE_AA)
    return img


def _desktop(path):
    rng = np.random.default_rng(719)
    faces = []

    def face(a, b, c, d, color):
        faces.append((np.float64([a, b, c, d]), _texture(rng, color)))

    z = -.48
    face([-.95, .72, z], [.95, .72, z], [.95, 0, z], [-.95, 0, z], [.88, .76, .69])
    face([-.95, 0, z], [.95, 0, z], [.95, 0, .58], [-.95, 0, .58], [.78, .99, 1.13])
    left, right, far, near, top = -.12, .12, -.14, .06, .12
    for x in (left, right):
        face([x, top, far], [x, top, near], [x, 0, near], [x, 0, far], [.66, .55, .43])
    face([left, top, near], [right, top, near], [right, 0, near], [left, 0, near], [1, .74, .52])
    face([left, top, far], [right, top, far], [right, top, near], [left, top, near], [1.24, .98, .72])

    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 24, (640, 360))
    assert writer.isOpened()
    centers, rotations = [], []
    # Project all faces independently at 2x resolution before filtering to video pixels.
    k = np.float64([[1536, 0, 640], [0, 1536, 360], [0, 0, 1]])
    try:
        for u in np.linspace(0, 1, 48):
            theta = .46 * (u - .5)
            eye = np.array([.93 * np.sin(theta), .45 + .034 * np.sin(5 * u),
                            .93 * np.cos(theta) + .034 * np.sin(7 * u)])
            aim = np.array([.015 * np.sin(9 * u), .028 + .009 * np.cos(12 * u), 0])
            forward = aim - eye
            forward /= np.linalg.norm(forward)
            right_vec = np.cross(forward, [0, 1, 0])
            right_vec /= np.linalg.norm(right_vec)
            R = Rotation.from_euler("z", .022 * np.sin(11 * u)).as_matrix() @ np.stack(
                [right_vec, np.cross(forward, right_vec), forward])
            centers.append(eye)
            rotations.append(R)
            img = np.zeros((720, 1280, 3), np.uint8)
            for corners, texture in faces:
                xy = (corners - eye) @ R.T @ k.T
                dst = np.float32(xy[:, :2] / xy[:, 2:])
                src = np.float32([[0, 0], [959, 0], [959, 639], [0, 639]])
                H = cv2.getPerspectiveTransform(src, dst)
                cv2.warpPerspective(texture, H, (1280, 720), dst=img, borderMode=cv2.BORDER_TRANSPARENT)
            writer.write(cv2.resize(img, (640, 360), interpolation=cv2.INTER_AREA))
    finally:
        writer.release()
    return np.array(centers), np.array(rotations)


class CameraTests(unittest.TestCase):
    def setUp(self):
        self.root = vibe.ROOT / "projects" / ("_tmp_track_test_" + uuid.uuid4().hex)
        self.root.mkdir(parents=True)
        self.addCleanup(shutil.rmtree, self.root)

    def test_desktop(self):
        video = self.root / "input.mp4"
        centers, rotations = _desktop(video)
        for solver in ("colmap", "opencv"):
            with self.subTest(solver=solver):
                out = self.root / solver
                start = time.perf_counter()
                data = track.track_video_camera(video, out, solver=solver)
                elapsed = time.perf_counter() - start
                quality = data["quality"]
                print(f"{solver} {quality} {elapsed:.2f}s", flush=True)
                self.assertEqual(data["solver"], solver)
                self.assertEqual(quality["sampled_frames"], 48)
                self.assertGreaterEqual(quality["registration_ratio"], .85)
                self.assertLess(quality["reprojection_error_px"], 1.5)
                self.assertTrue(quality["passed"])
                self.assertEqual(json.loads((out / "cache/camera_track.json").read_text("utf8")), data)
                self.assertEqual(data["version"], 1)
                self.assertTrue(data["created_at"])
                self.assertEqual(data["video_file"], video.name)
                self.assertIsNone(data["occluder_matte"])
                intr = data["intrinsics"]
                self.assertEqual([intr[k] for k in ("width", "height", "fps", "total_frames")],
                                 [640, 360, 24, 48])
                self.assertLess(abs(intr["fy"] / 768 - 1), .1)
                self.assertEqual(len(data["points3d"]), min(2500, quality["num_points_3d"]))
                self.assertEqual(len(data["points3d"][0]), 6)
                sheet = cv2.imread(str(out / "output/track_diagnostics.jpg"))
                self.assertEqual(sheet.shape[:2], (1080, 1920))
                desk = data["planes"]["desk"]
                self.assertEqual(desk["normal"], [0, 1, 0])
                self.assertEqual(desk["center"][1], 0)
                self.assertEqual(desk["y"], 0)
                self.assertAlmostEqual(max(desk["span_x"], desk["span_z"]), .65)
                frames = data["frames"]
                self.assertEqual(len(frames), 48)
                self.assertEqual(sum(not f["interpolated"] for f in frames), quality["registered_frames"])
                self.assertTrue(all(0 < len(f["features2d"]) <= 64 for f in frames if not f["interpolated"]))
                # Monocular gauge is unknown. Compare motion in the first camera's axes
                # with just one scale factor, and compare gravity in EVERY camera.
                q = np.array([f["quat"] for f in frames])
                self.assertTrue(np.all((q[:-1] * q[1:]).sum(1) >= 0))
                Rwc = Rotation.from_quat(q).as_matrix() @ np.diag([1, -1, -1])
                pos = np.array([f["pos"] for f in frames])
                actual = (pos - pos[0]) @ Rwc[0]
                expected = (centers - centers[0]) @ rotations[0].T
                actual *= np.linalg.norm(expected) / np.linalg.norm(actual)
                self.assertLess(np.max(np.linalg.norm(actual - expected, axis=1)), .045)
                self.assertGreater(np.min((Rwc[:, 1, :] * rotations[:, :, 1]).sum(1)), .99)
                self.assertGreater(pos[:, 1].min(), 0)
                light = data["lighting"]
                self.assertAlmostEqual(np.linalg.norm(light["sun_dir"]), 1)
                self.assertGreaterEqual(light["sun_dir"][1], .45)
                np.testing.assert_allclose(light["sun_pos"], np.array(light["sun_dir"]) * 4.5)
                for key in ("key_color", "ambient_sky", "ambient_ground"):
                    self.assertRegex(light[key], "^#[0-9a-fA-F]{6}$")
                for key, lo, hi in (("shadow_opacity", .28, .52), ("shadow_radius", 2.5, 5.5)):
                    self.assertTrue(lo <= light[key] <= hi)

                self.assertTrue(data["planes"]["surfaces"])
                surface = data["planes"]["surfaces"][0]
                # Scale the physical 12 cm box by the recovered camera height.
                self.assertAlmostEqual(surface["y"] * centers[0, 1] / pos[0, 1], .12, delta=.025)
                self.assertLess(max(surface["size_xz"]), .32)
                self.assertTrue(light["ambient_intensity"] > 0 and light["key_intensity"] > 0)

    def test_projection(self):
        rng = np.random.default_rng(12)
        w, h = 1920, 1080
        for _ in range(40):
            R, align = Rotation.random(2, random_state=rng).as_matrix()
            t, origin = rng.normal(size=(2, 3))
            scale = rng.uniform(.01, 10)
            f = rng.uniform(500, 1800)
            K = np.array([[f, 0., w/2], [0., f, h/2], [0., 0., 1.]])
            xyz = (rng.uniform([-1, -.5, 2], [1, .5, 5], (32, 3)) - t) @ R
            expected = cv2.projectPoints(xyz, cv2.Rodrigues(R)[0], t, K, None)[0][:, 0]
            pos, q = track._three_pose(R, t, align, origin, scale)
            rot = Rotation.from_quat(q).as_matrix()
            self.assertAlmostEqual(np.linalg.det(rot), 1.)
            pts = (xyz - origin) @ align.T * scale
            cam = (pts - pos) @ rot
            projection = np.array([[2*f/w, 0, 0, 0], [0, 2*f/h, 0, 0],
                                   [0, 0, -1.002, -.2002], [0, 0, -1, 0]])
            clip = np.column_stack((cam, np.ones(len(cam)))) @ projection.T
            pixels = (clip[:, :2] / clip[:, 3:] * [1, -1] + 1) * [w/2, h/2]
            fov = np.degrees(2 * np.arctan(h / (2 * f)))
            helper = [track.project_three_point(pt, pos, q, fov, w, h) for pt in pts]
            for result in (pixels, helper):
                self.assertLess(np.linalg.norm(result - expected, axis=1).max(), .01)

    def test_matte(self):
        video = self.root / "moving.mp4"
        out = self.root / "cache/occluder_matte.mp4"
        writer = cv2.VideoWriter(str(video), cv2.VideoWriter_fourcc(*"mp4v"), 24, (240, 160))
        self.assertTrue(writer.isOpened())
        try:
            for i in range(18):
                img = np.full((160, 240, 3), (90, 54, 24), np.uint8)
                x = 24 + i * 6
                cv2.rectangle(img, (x, 43), (x + 52, 115), (25, 64, 235), -1)
                cv2.putText(img, "A", (x+7, 90), cv2.FONT_HERSHEY_SIMPLEX, 1, (50, 180, 238), 3)
                writer.write(img)
        finally:
            writer.release()
        track.track_occluder_matte(video, out, (64/240, 35/160, 68/240, 88/160), 8)
        cap = cv2.VideoCapture(str(out))
        try:
            self.assertEqual(cap.get(cv2.CAP_PROP_FRAME_COUNT), 18)
            self.assertAlmostEqual(cap.get(cv2.CAP_PROP_FPS), 24)
            for i in range(18):
                ok, mask = cap.read()
                self.assertTrue(ok)
                self.assertEqual(mask.shape[:2], (160, 240))
                x = 24 + i * 6
                truth = np.zeros(mask.shape[:2], bool)
                truth[43:116, x:x + 53] = True
                found = mask[:, :, 0] > 127
                self.assertGreater((truth & found).sum() / (truth | found).sum(), .9)
        finally:
            cap.release()
        with self.assertRaises(ValueError):
            track.track_occluder_matte(video, out, (.5, .4, .6, .3))

        person = out.with_name("matte.mp4")
        shutil.copy2(video, person)
        reader = vibe._MatteReader(person)
        try:
            self.assertIsNone(reader.read(0, "ar_tracked"))
            self.assertGreater(reader.read(0, "sandwich")[0, 0], 25)
            self.assertLess(reader.read(0, "ar_occluded")[0, 0], 5)
            self.assertGreater(reader.read(14, "ar_occluded")[60, 124], 240)
            self.assertGreater(reader.read(14, "sandwich")[0, 0], 25)
            self.assertGreater(reader.read(1, "ar_occluded")[60, 50], 240)
        finally:
            reader.release()
        reader = vibe._MatteReader(out.with_name("missing.mp4"))
        try:
            self.assertGreater(reader.read(2, "sandwich")[60, 60], 240)
        finally:
            reader.release()

    def test_compositing(self):
        pres = np.full((2, 4, 3), 200, np.uint8)
        mask = np.array([[0, 255, 0, 255]] * 2, np.uint8)
        shadow = np.zeros((2, 4, 4), np.uint8)
        shadow[:, :, 3] = 128
        front = np.zeros_like(shadow)
        front[:, 2:] = (14, 33, 81, 255)
        page = Mock()
        for mode in ("ar_tracked", "ar_occluded", "sandwich"):
            page.reset_mock()
            with patch.object(vibe, "_capture_alpha_bgra", side_effect=[shadow, front]):
                back, fg, full = vibe._capture_passes(page, None, .5, mode)
            plan = dict(passMode=mode, bgDim=.8 if mode == "ar_tracked" else 0)
            result = vibe._compose_ar_frame(pres, mask, out_w=4, out_h=2, plan=plan,
                                            vignette=np.ones((2, 4, 1)), back_bgra=back,
                                            front_bgra=fg, full_bgr=full)
            if mode == "ar_tracked":
                page.evaluate.assert_called_once_with("(t) => window.__vibeRender(t, 'all')", .5)
                np.testing.assert_array_equal(result, np.full_like(pres, 100))
            else:
                self.assertEqual(page.evaluate.call_count, 2)
                expected = [[[100]*3, [200]*3, [14, 33, 81], [14, 33, 81]]] * 2
                np.testing.assert_array_equal(result, expected)

    def test_cli_and_interpolation(self):
        video = self.root / "source.mp4"
        _desktop(video)
        project = self.root / "project"
        argv = ["vibe.py", "track", str(project), "--input", str(video), "--solver", "opencv",
                "--max-size", "512", "--max-frames", "24", "--plane-span", ".8",
                "--fov", str(np.degrees(2 * np.arctan(180/768)))]
        with patch("sys.argv", argv):
            vibe.main()
        self.assertEqual((project / "input.mp4").stat().st_size, video.stat().st_size)
        payload = (project / "cache/camera_track.json").read_text(encoding="utf8")
        script = (project / "cache/camera_track_data.js").read_text(encoding="utf8")
        self.assertEqual(script, "window.__VIBE_CAMERA_TRACK = " + payload + ";\n")
        self.assertIn("&trackData=", (project / "preview.html").read_text(encoding="utf8"))
        data = json.loads(payload)
        self.assertEqual(data["quality"]["sampled_frames"], 24)
        self.assertAlmostEqual(data["intrinsics"]["fx"], 768., delta=70)
        self.assertAlmostEqual(max(data["planes"]["desk"][k] for k in ("span_x", "span_z")), .8)
        frames = data["frames"]
        self.assertEqual(len(frames), 48)
        self.assertEqual(sum(f["interpolated"] for f in frames), 24)
        np.testing.assert_allclose(frames[1]["pos"], np.mean([frames[0]["pos"], frames[2]["pos"]], 0))
        self.assertAlmostEqual(np.linalg.norm(frames[1]["quat"]), 1.)
        self.assertEqual(frames[-1]["t"], 47/24)
        # Exercise init-script delivery with a test double. No Chromium process.
        (project / "film.js").touch()
        pw = Mock()
        with patch.object(vibe, "_prepare_vibe_video_frames", return_value={}):
            vibe._open_stage_page(pw, project, 640, 360)
        context = pw.chromium.launch.return_value.new_context.return_value
        self.assertIn(script, context.add_init_script.call_args.args[0])

    def test_auto_recovery(self):
        K = np.eye(3)
        cv = Mock(poses=range(9), error=.4)
        poor = Mock(poses=range(5), error=.7)
        with patch.object(track, "_colmap", return_value=poor), patch.object(track, "_opencv", return_value=cv):
            self.assertIs(track._solve("auto", range(10), K, self.root), cv)
            poor.poses = range(6)
            self.assertIs(track._solve("auto", range(10), K, self.root), poor)
        with patch.object(track, "_colmap", side_effect=ImportError), patch.object(track, "_opencv", return_value=cv):
            with self.assertWarns(UserWarning):
                self.assertIs(track._solve("auto", range(10), K, self.root), cv)
        self.assertFalse(list(self.root.iterdir()))


_NODE_AR_TESTS = r"""
const { test } = require("node:test");
const assert = require("node:assert/strict");
global.window = global;
require("./vibe/vibe_kit.js");
const AR = VibeKit.AR;
const close = (a, b) => assert.ok(Math.abs(a - b) < 1e-8, a + " != " + b);
const track = {
  intrinsics: { width: 1080, height: 1440, total_frames: 12, fps: 10 },
  frames: [
    { frame: 0, t: 0, pos: [1, 2, 3], quat: [0, 0, 0, 1], euler_deg: [179, 0, 0],
      fov_y: 40, reproj_err_px: .25, features2d: [[.2, .3]] },
    { frame: 6, t: .6, pos: [5, -2, 1], quat: [0, -Math.sqrt(.75), 0, -.5],
      euler_deg: [-179, 120, 0], fov_y: 60, reproj_err_px: .75, features2d: [[.4, .7]] },
    { frame: 11, t: 1.1, pos: [6, 2, 1], quat: [0, 1, 0, 0],
      euler_deg: [-178, 180, 0], fov_y: 62, reproj_err_px: .5, features2d: [] },
  ],
};
const initial = JSON.stringify(track);

test("empty and single-frame tracks, both time clamps", () => {
  for (const data of [null, undefined, {}, {frames: []}]) {
    const s = AR.sampleCamera(data, 2);
    assert.deepEqual(s.quat, [0, 0, 0, 1]);
    assert.deepEqual(s.features2d, []);
    assert.ok(s.pos.every(Number.isFinite) && s.fovY > 0);
    assert.equal(s.totalFrames, 0);
  }
  assert.equal(AR.sampleCamera({frames: [track.frames[1]]}, -1).frame, 6);
  assert.deepEqual(AR.sampleCamera(track, -1), AR.sampleCamera(track, 0));
  assert.deepEqual(AR.sampleCamera(track, 100), AR.sampleCamera(track, 1.1));
});

test("binary search, fractional frame, nearest features and shortest angular arc", () => {
  const s = AR.sampleCamera(track, .15);
  assert.equal(s.frame, 1.5);
  assert.equal(s.frameIndex, 2);
  assert.equal(s.totalFrames, 12);
  assert.deepEqual(s.pos, [2, 1, 2.5]);
  assert.equal(s.fovY, 45);
  assert.equal(s.reprojErrPx, .375);
  assert.deepEqual(s.eulerDeg, [179.5, 30, 0]);
  assert.deepEqual(s.features2d, [[.2, .3]]);
  assert.deepEqual(AR.sampleCamera(track, .59).features2d, [[.4, .7]]);
  close(AR.sampleCamera(track, .85).frame, 8.5);
  assert.deepEqual(AR.sampleCamera(track, .15), s);
  assert.equal(JSON.stringify(track), initial);
});

test("pure math SLERP keeps angular speed and handles antipodal quaternions", () => {
  assert.equal(typeof global.THREE, "undefined");
  for (const t of [0, .15, .3, .45, .6]) {
    const q = AR.sampleCamera(track, t).quat;
    close(Math.hypot(...q), 1);
    close(q[1], Math.sin(t / .6 * Math.PI / 3));
    close(q[3], Math.cos(t / .6 * Math.PI / 3));
  }
  const same = {frames: [{t: 0, quat: [0,0,0,1]}, {t: 1, quat: [0,0,0,-1]}]};
  for (const t of [0, .499, .5, .501, 1]) close(AR.sampleCamera(same, t).quat[3], 1);
  const before = AR.sampleCamera(track, .599999).quat;
  const after = AR.sampleCamera(track, .600001).quat;
  assert.ok(before.reduce((n, v, i) => n + v * after[i], 0) > .9999999);
  close(AR.sampleCamera(track, .600001).eulerDeg[0], 181.000002);
});

test("Three.js camera, proxy geometry and deterministic visualization controls without WebGL", () => {
  const expected = AR.sampleCamera(track, .15);
  global.THREE = require("./templates/vendor/three.min.js");
  const camera = new THREE.PerspectiveCamera();
  camera.zoom = 2;
  camera.setViewOffset(1080, 1440, 0, 0, 540, 720);
  const s = AR.applyTrackedCamera(camera, track, .15);
  s.quat.forEach((v, i) => close(v, expected.quat[i]));
  assert.deepEqual(camera.position.toArray(), expected.pos);
  assert.deepEqual(camera.quaternion.toArray(), s.quat);
  assert.deepEqual(camera.matrixWorld.elements.slice(12, 15), expected.pos);
  assert.equal(camera.zoom, 1);
  assert.equal(camera.view.enabled, false);
  assert.deepEqual([camera.fov, camera.aspect, camera.near, camera.far], [45, .75, .02, 50]);
  AR.applyTrackedCamera(camera, track, 0, {aspect: 2, near: .1, far: 100});
  assert.deepEqual([camera.aspect, camera.near, camera.far], [2, .1, 100]);
  const catcher = AR.createShadowCatcher({box: true, height: .1, opacity: 0});
  catcher.setY(.2);
  close(catcher.mesh.position.y, .15);
  assert.equal(catcher.material.opacity, 0);
  const geo = new THREE.BoxGeometry();
  for (const spec of [geo, {type:"roundedBox", size:[.12,.04,.06], radius:.008},
                      {type:"dome", scale:[2,1,1]}, {type:"cylinder"}]) {
    const o = AR.createDepthOccluder(spec, {receiveShadow:true});
    if (spec === geo) assert.equal(o.mesh.geometry, spec);
    assert.equal(o.shadowMesh.geometry, o.mesh.geometry);
    assert.ok(o.material.depthWrite && !o.material.colorWrite && !o.debugMesh.visible);
    o.setDebug(true, .25);
    assert.ok(o.debugMesh.visible && o.debugMesh.material.opacity === .25);
    o.setDebug(false);
    assert.equal(o.debugMesh.visible, false);
  }
  const path = AR.createCameraPathViz(track, {step:1});
  path.setActiveTime(.9);
  path.setActiveTime(.15);
  assert.deepEqual(path.active.position.toArray(), expected.pos);
  const cloud = AR.createPointCloudViz({points3d:[[1,2,3,255,0,0],[0,1,2,0,255,0]]});
  cloud.setReveal(0);
  assert.equal(cloud.points.geometry.drawRange.count, 0);
  cloud.setReveal(.5);
  assert.equal(cloud.points.geometry.drawRange.count, 1);
  const stack = AR.createExplodedCompositeStack({maxSpread:.4});
  const grid = AR.createTrackedGridPlane();
  for (const [, name] of grid.material.fragmentShader.matchAll(/#include <(\w+)>/g)) {
    assert.ok(THREE.ShaderChunk[name], "Missing shader chunk " + name);
  }
  stack.setSpread(1);
  stack.setSpread(0);
  assert.ok(stack.layers.every(layer => layer.position.z === 0));
  assert.equal(JSON.stringify(track), initial);
});

test("tracked key light, shadow bounds and repeated absolute aiming", () => {
  const key = new THREE.DirectionalLight(), hemi = new THREE.HemisphereLight();
  const studio = {
    scene: new THREE.Scene(), renderer: {shadowMap: {}}, lights: {key, hemi},
    setShadowCenter(x,y,z,span) {
      key.target.position.set(x,y,z);
      key.position.fromArray(key.userData.shadowOffset).add(key.target.position);
      key.shadow.camera.right = span;
    },
  };
  const lighting = {sun_dir:[-.6,.8,0], ambient_intensity:.7, key_intensity:1.1, shadow_radius:3.2};
  const rig = AR.createLightRigFromTrack(studio, {lighting}, {dist:5, target:[1,0,0], key_intensity:2});
  assert.deepEqual(key.position.toArray(), [-2,4,0]);
  assert.deepEqual([key.intensity, hemi.intensity, key.shadow.radius], [2,.7,3.2]);
  assert.equal(lighting.key_intensity, 1.1);
  assert.ok(key.castShadow && studio.renderer.shadowMap.enabled);
  assert.equal(key.shadow.mapSize.x, 2048);
  assert.equal(key.shadow.camera.right, 1.2);
  rig.aimSun(new THREE.Vector3(2,3,4), [1,1,1]);
  rig.setShadowCenter(2,2,2,.6);
  rig.setShadowCenter(2,2,2,.6);
  assert.deepEqual(key.position.toArray(), [3,4,5]);
  assert.equal(key.shadow.camera.right, .6);
});

test("stage waits for both scripts, refreshes injected tracks and restores the AR video on scrub", async () => {
  const html = require("node:fs").readFileSync("./vibe/stage.html", "utf8");
  const script = [...html.matchAll(/<script>([\s\S]*?)<\/script>/g)].at(-1)[1];
  const elements = new Map(), loaded = [];
  const document = {
    getElementById(id) {
      if (!elements.has(id)) elements.set(id, {
        style: {}, addEventListener(name, fn) { this[name] = fn; }, pause() {},
      });
      return elements.get(id);
    },
    createElement() { return {}; },
    head: {appendChild(script) { loaded.push(script); }},
    body: {classList: {add() {}}, appendChild(script) { loaded.push(script); }},
  };
  const window = {
    location: {search: "?film=film.js&video=input.mp4&speechData=speech.js&trackData=track.js"},
    addEventListener() {}, innerWidth: 1280, innerHeight: 720,
  };
  const kit = {clamp: VibeKit.clamp, Speech: VibeKit.Speech, createStudio3D: () => ({})};
  require("node:vm").runInNewContext(script, {window, document, URLSearchParams, VibeKit: kit});
  assert.deepEqual(loaded.map(s => s.src), ["speech.js", "track.js"]);
  loaded[0].onload();
  await new Promise(setImmediate);
  assert.equal(loaded.length, 2);
  window.__VIBE_CAMERA_TRACK = track;
  loaded[1].onload();
  await new Promise(setImmediate);
  assert.equal(loaded[2].src, "film.js");
  let context;
  window.__onVibeFilmRegistered({
    setup(ctx) { context = ctx; }, render() {},
    passMode(t) { return t < 1 ? "full" : t < 2 ? "ar_tracked" : "ar_occluded"; },
    cameraMotion() { return {scale:.8, tx:8}; },
  });
  await new Promise(setImmediate);
  assert.equal(context.track, track);
  const video = elements.get("preview-video"), scrub = elements.get("scrub");
  assert.equal(video.style.opacity, "0");
  for (const t of [1, 2, 1]) {
    scrub.value = t;
    scrub.input();
    assert.equal(video.currentTime, t);
    assert.equal(video.style.opacity, "1");
    assert.equal(video.style.transform, "translate(8px, 0px) scale(1)");
  }
  window.__VIBE_CAMERA_TRACK = null;
  assert.equal(window.__vibeRefreshTrack(), null);
  assert.equal(context.track, null);
});
"""


class TestVibeARNode(unittest.TestCase):
    def test_ar_primitives(self):
        subprocess.run(["node", "-e", _NODE_AR_TESTS], cwd=vibe.ROOT, check=True)


class TestVibeARWebGL(unittest.TestCase):
    """Run on the host with Chromium. Read the transparent WebGL canvas, without the DOM."""

    width, height = 480, 320

    @classmethod
    def setUpClass(cls):
        from playwright.sync_api import sync_playwright

        pw = sync_playwright().start()
        cls.addClassCleanup(pw.stop)
        cls.browser = pw.chromium.launch(headless=True, args=[
            "--allow-file-access-from-files", "--enable-webgl", "--ignore-gpu-blocklist",
            "--enable-unsafe-swiftshader",
        ])
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        self.errors = []
        self.page = self.browser.new_page(viewport={"width": self.width, "height": self.height})
        self.addCleanup(self.page.close)
        self.page.on("pageerror", lambda exc: self.errors.append(str(exc)))
        self.page.on("console", lambda msg: self.errors.append(msg.text) if msg.type == "error" else None)

    def tearDown(self):
        self.assertEqual(self.errors, [])

    def _stage(self, data=None, *, url_track=False):
        from urllib.parse import urlencode

        payload = "window.__VIBE_CAMERA_TRACK = " + json.dumps(data) + ";"
        params = {"mode": "render", "w": self.width, "h": self.height}
        if url_track:
            params["trackData"] = "data:text/javascript," + payload
        else:
            self.page.add_init_script(script=payload)
        params["film"] = """data:text/javascript,
            window.filmTrack = window.__VIBE_CAMERA_TRACK;
            VibeKit.defineFilm({
              setup(ctx) { window.arCtx = ctx; },
              render(ctx) { ctx.renderer.render(ctx.scene, ctx.camera); }
            });
        """
        self.page.goto(vibe.STAGE_HTML.as_uri() + "?" + urlencode(params))
        self.page.wait_for_function("window.__vibeReady === true", timeout=15000)
        self.assertEqual(self.page.evaluate("window.filmTrack"), data)
        self.assertEqual(self.page.evaluate("window.arCtx.track"), data)

    def _frame(self):
        png = self.page.evaluate("""async () => {
            window.__vibeRender(0, 'all');
            const blob = await new Promise(resolve => arCtx.renderer.domElement.toBlob(resolve, 'image/png'));
            return Array.from(new Uint8Array(await blob.arrayBuffer()));
        }""")
        bgra = cv2.imdecode(np.asarray(png, dtype=np.uint8), cv2.IMREAD_UNCHANGED)
        self.assertEqual(bgra.shape, (self.height, self.width, 4))
        return bgra

    def test_shadow_only_on_transparent_plate(self):
        self._stage({"lighting": {"sun_dir": [0.70710678, 0.70710678, 0], "shadow_opacity": .5}})
        self.page.evaluate("""() => {
            const {scene, camera, studio, track} = arCtx;
            const AR = VibeKit.AR;
            camera.position.set(0, 2, 0);
            camera.up.set(0, 0, -1);
            camera.lookAt(0, 0, 0);
            camera.fov = 50;
            camera.updateProjectionMatrix();
            const rig = AR.createLightRigFromTrack(studio, track);
            const catcher = AR.createShadowCatcher({opacity: rig.lighting.shadow_opacity});
            const cube = new THREE.Mesh(new THREE.BoxGeometry(.2,.2,.2), new THREE.MeshBasicMaterial());
            cube.position.y = .25;
            cube.castShadow = true;
            cube.name = 'caster';
            scene.add(catcher.mesh, cube);
        }""")
        # Looking straight down, the elevated cube casts towards -X at x = -.25 m.
        shadow = np.s_[155:165, 192:202]
        image = self._frame()
        self.assertTrue(np.all(image[shadow][:, :, 3] > 30))
        self.assertLess(image[shadow][:, :, :3].max(), 120)
        self.assertEqual(image[140:180, 310:360, 3].max(), 0)
        self.page.evaluate("arCtx.scene.getObjectByName('caster').castShadow = false")
        self.assertEqual(self._frame()[shadow][:, :, 3].max(), 0)

    def test_depth_only_occludes_left_half(self):
        self._stage()
        self.page.evaluate("""() => {
            const {scene, camera} = arCtx;
            camera.position.set(0, 0, 2);
            camera.fov = 50;
            camera.updateProjectionMatrix();
            const red = new THREE.Mesh(new THREE.BoxGeometry(.8,.8,.2),
              new THREE.MeshBasicMaterial({color: 0xff0000, toneMapped: false}));
            const proxy = VibeKit.AR.createDepthOccluder({type: 'box', size: [.5,1,.1]});
            proxy.group.position.set(-.25, 0, .6);
            proxy.group.name = 'proxy';
            proxy.group.visible = false;
            scene.add(red, proxy.group);
        }""")
        left = np.s_[130:190, 190:230]
        right = np.s_[130:190, 250:290]
        baseline = self._frame()
        self.assertTrue(np.all(baseline[left][:, :, 2:] > 200))
        self.page.evaluate("arCtx.scene.getObjectByName('proxy').visible = true")
        image = self._frame()
        self.assertEqual(image[left][:, :, 3].max(), 0)
        self.assertTrue(np.all(image[right][:, :, 2:] > 200))
        self.assertLess(image[right][:, :, :2].max(), 40)

    def test_tracked_projection(self):
        pos = [.36, .25, 1.4]
        quat = Rotation.from_euler("XYZ", [-.06, .09, .12]).as_quat().tolist()
        fov = 51.
        self._stage({"intrinsics": {"width": self.width, "height": self.height},
                     "frames": [{"t": 0, "pos": pos, "quat": quat, "fov_y": fov}]}, url_track=True)
        self.page.evaluate("""() => {
            const {scene, camera, track} = arCtx;
            VibeKit.AR.applyTrackedCamera(camera, track, 0);
            const geo = new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(0,0,0)]);
            scene.add(new THREE.Points(geo, new THREE.PointsMaterial({
              size: 13, sizeAttenuation: false, color: 0x00ff00, toneMapped: false
            })));
        }""")
        image = self._frame()
        y, x = np.nonzero((image[:, :, 1] > 200) & (image[:, :, 3] > 200))
        self.assertGreater(x.size, 50)
        expected = track.project_three_point([0, 0, 0], pos, quat, fov, self.width, self.height)
        centroid = np.array([x.mean(), y.mean()]) + .5
        self.assertLess(np.linalg.norm(centroid - expected), 2.)

    def test_visualization_suite(self):
        self._stage({"intrinsics": {"width": self.width, "height": self.height, "total_frames": 2},
                     "frames": [{"frame": i, "t": i, "pos": [i * .3, .1, .4], "quat": [0, 0, 0, 1],
                                 "fov_y": 55, "features2d": [[.5, .5]]} for i in range(2)],
                     "points3d": [[0, 0, 0, 255, 80, 0], [.1, .2, .3, 30, 255, 90]],
                     "quality": {"num_points_3d": 5230, "passed": True}}, url_track=True)
        self.page.evaluate("""() => {
            const {scene, camera, track, fgDom} = arCtx;
            const AR = VibeKit.AR;
            camera.position.set(.2, .65, 2);
            camera.lookAt(0, 0, 0);
            const grid = AR.createTrackedGridPlane({color: 0x44eeff});
            grid.setSize(1.5, 1.2);
            grid.setOpacity(.7);
            const cloud = AR.createPointCloudViz(track);
            cloud.setReveal(.6);
            cloud.setOpacity(.85);
            const path = AR.createCameraPathViz(track, {step: 1});
            path.setActiveTime(.4);
            const actor = new THREE.Mesh(new THREE.SphereGeometry(.06), new THREE.MeshBasicMaterial());
            const stack = AR.createExplodedCompositeStack({actorMesh: actor, width:.6, height:.4});
            stack.group.position.x = -.4;
            stack.setSpread(.8, -.4);
            const proxy = AR.createDepthOccluder({type:'dome'}, {receiveShadow:true, debug:true});
            scene.add(grid.group, cloud.group, path.group, stack.group, proxy.group);
            const hud = AR.createTrackerHud(fgDom, {showFeatures:true});
            hud.update(AR.sampleCamera(track,.4), track);
        }""")
        self.assertGreater(np.count_nonzero(self._frame()[:, :, 3]), 500)
        self.assertIn("三维点 5,230", self.page.locator("#vibe-fg-dom").text_content())
        self.assertIn("M234 160", self.page.locator("#vibe-fg-dom svg path").get_attribute("d"))
        self.assertTrue(self.page.evaluate("""() => {
            window.__VIBE_CAMERA_TRACK = null;
            return arCtx.refreshTrack() === null && arCtx.track === null;
        }"""))


if __name__ == "__main__":
    unittest.main()
