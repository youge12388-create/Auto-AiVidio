"""Monocular camera solve and foreground tracking for the Vibe AR compositor."""
from __future__ import annotations

import json
import shutil
import uuid
import warnings
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from scipy.optimize import least_squares
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation, Slerp


@dataclass
class _Solution:
    solver: str
    K: np.ndarray
    poses: dict  # sample index -> (R_cw, t_cw), before world alignment
    xyz: np.ndarray
    rgb: np.ndarray
    errors: np.ndarray
    error: float
    frame_errors: dict
    features: dict


def _features(uv, errors, size):
    uv = uv[np.argsort(errors)[:64]] / size
    return np.clip(uv, 0, 1).round(6).tolist()


def _colmap(images, K, work):
    import pycolmap as pc

    folder = work / "frames"
    folder.mkdir()
    for i, frame in enumerate(images):
        if not cv2.imwrite(str(folder / f"{i:06d}.jpg"), frame, [cv2.IMWRITE_JPEG_QUALITY, 95]):
            raise OSError("无法写入追踪关键帧")
    h, w = images[0].shape[:2]
    db = work / "features.db"
    model = "SIMPLE_PINHOLE" if len(images) <= 80 else "SIMPLE_RADIAL"
    params = f"{K[0,0]},{K[0,2]},{K[1,2]}" + (",0" if model == "SIMPLE_RADIAL" else "")
    reader = pc.ImageReaderOptions(camera_model=model, camera_params=params)
    extract = pc.FeatureExtractionOptions(num_threads=8)
    extract.sift.max_num_features = 4096
    match = pc.FeatureMatchingOptions(num_threads=8)
    opts = pc.IncrementalPipelineOptions(num_threads=8, min_model_size=min(6, len(images)), random_seed=42)
    opts.mapper.init_min_tri_angle = 4
    opts.mapper.init_min_num_inliers = 40
    opts.mapper.abs_pose_min_num_inliers = 15
    previous = pc.logging.minloglevel
    try:
        pc.logging.minloglevel = pc.logging.Level.WARNING
        pc.extract_features(db, folder, camera_mode=pc.CameraMode.SINGLE,
                            reader_options=reader, extraction_options=extract, device=pc.Device.cpu)
        pc.match_sequential(db, matching_options=match, device=pc.Device.cpu,
                            pairing_options=pc.SequentialPairingOptions(overlap=12, quadratic_overlap=True))
        models = []
        for attempt in range(2):
            if attempt:
                pc.match_exhaustive(db, matching_options=match, device=pc.Device.cpu)
            output = work / f"sparse{attempt}"
            output.mkdir()
            try:
                models.extend(pc.incremental_mapping(db, folder, output, options=opts).values())
            except RuntimeError:
                if attempt or len(images) > 80:
                    if not models:
                        raise
                    break
            if len(images) > 80 or any(m.num_reg_images() >= .6 * len(images) for m in models):
                break
    finally:
        pc.logging.minloglevel = previous
    if not models:
        raise RuntimeError("COLMAP 未收敛，请检查纹理和视差")
    recon = max(models, key=lambda m: m.num_reg_images())
    recon.update_point_3d_errors()
    cloud = recon.points3D
    if len(cloud) < 8:
        raise RuntimeError("COLMAP 有效三维点不足")
    xyz = np.array([p.xyz for p in cloud.values()])
    rgb = np.array([p.color for p in cloud.values()])
    errors = np.array([p.error for p in cloud.values()])
    poses, frame_errors, features = {}, {}, {}
    for img in recon.images.values():
        if not img.has_pose:
            continue
        i = int(Path(img.name).stem)
        pose = img.cam_from_world()
        R, t = pose.rotation.matrix(), pose.translation.copy()
        poses[i] = R, t
        camera = recon.cameras[img.camera_id]
        obs = [p for p in img.points2D if p.has_point3D()]
        uv = np.array([p.xy for p in obs])
        X = np.array([cloud[p.point3D_id].xyz for p in obs])
        err = np.linalg.norm(uv - camera.img_from_cam(X @ R.T + t), axis=1)
        features[i] = _features(uv, err, [w, h])
        frame_errors[i] = float(err.mean())
    intr = np.array([[camera.focal_length_x, 0, camera.principal_point_x],
                     [0, camera.focal_length_y, camera.principal_point_y], [0, 0, 1.]])
    return _Solution("colmap", intr, poses, xyz, rgb, errors, recon.compute_mean_reprojection_error(),
                     frame_errors, features)


def _flow(prev, curr, points):
    p = np.float32(points).reshape(-1, 2)
    q, ok, _ = cv2.calcOpticalFlowPyrLK(prev, curr, p, None)
    back, rev, _ = cv2.calcOpticalFlowPyrLK(curr, prev, q, None)
    valid = (ok.ravel() & rev.ravel()).astype(bool) & (np.linalg.norm(p - back, axis=1) < 1.)
    valid &= ((q >= 0) & (q < curr.shape[::-1])).all(axis=1)
    return q, valid


def _tracks(images):
    tracks = []
    next_id = 0
    active = {}
    for image in images:
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        if active:
            q, good = _flow(previous, gray, list(active.values()))
            active = {key: xy for key, xy, keep in zip(active, q, good) if keep}
        if len(active) < 650:
            mask = np.full_like(gray, 255)
            for xy in active.values():
                cv2.circle(mask, tuple(np.int32(xy)), 7, 0, -1)
            new = cv2.goodFeaturesToTrack(gray, 800 - len(active), .008, 7, mask=mask)
            if new is not None:
                for xy in new[:, 0]:
                    active[next_id] = xy
                    next_id += 1
        tracks.append(active)
        previous = gray
    return tracks


def _triangulate(K, pose_a, pose_b, a, b):
    def projection(pose):
        R, t = pose
        return K @ np.column_stack((R, t))

    A, B = projection(pose_a), projection(pose_b)
    hom = cv2.triangulatePoints(A, B, a.T, b.T).T
    X = hom[:, :3] / np.where(abs(hom[:, 3:]) > 1e-10, hom[:, 3:], 1e-10)
    good = np.ones(len(X), bool)
    rays = []
    for pose, P, uv in ((pose_a, A, a), (pose_b, B, b)):
        R, t = pose
        rays.append(X + R.T @ t)
        p = X @ P[:, :3].T + P[:, 3]
        good &= (p[:, 2] > 0) & (np.linalg.norm(p[:, :2] / p[:, 2:].clip(1e-9) - uv, axis=1) < 2.)
    cosine = (rays[0] * rays[1]).sum(1) / (np.linalg.norm(rays[0], axis=1) *
                                          np.linalg.norm(rays[1], axis=1)).clip(1e-12)
    return X, good & (cosine < np.cos(np.deg2rad(1.)))


def _initialize(tracks, K):
    n = len(tracks)
    candidates = []
    anchors = np.unique(np.linspace(0, n - 1, min(n, 12), dtype=int))
    for i in anchors:
        for j in range(i + 1, n):
            shared = sorted(tracks[i].keys() & tracks[j].keys())
            if len(shared) < 25:
                continue
            # Favor long, well-supported baselines; check actual ray angles below.
            candidates.append(((j - i) * np.sqrt(len(shared)), int(i), j))
    best = None
    for _, i, j in sorted(candidates, reverse=True)[:24]:
        ids = np.array(sorted(tracks[i].keys() & tracks[j].keys()))
        a, b = [np.float64([tracks[k][p] for p in ids]) for k in (i, j)]
        E, mask = cv2.findEssentialMat(a, b, K, method=cv2.RANSAC, prob=.999, threshold=1.)
        if E is None:
            continue
        _, R, t, mask = cv2.recoverPose(E, a, b, K, mask=mask)
        poses = {i: (np.eye(3), np.zeros(3)), j: (R, t.ravel())}
        X, good = _triangulate(K, poses[i], poses[j], a, b)
        good &= mask.ravel() != 0
        if good.sum() < 20:
            continue
        score = good.sum() * np.linalg.norm(t) / np.median(X[good, 2])
        if best is None or score > best[0]:
            best = score, poses, dict(zip(ids[good], X[good]))
    if best is None:
        raise RuntimeError("无法初始化相机，请使用有足够纹理和位移视差的镜头")
    return best[1:]


def _register(tracks, poses, cloud, K):
    i, j = sorted(poses)
    pending = [*range(i + 1, j), *range(j + 1, len(tracks)), *range(i - 1, -1, -1)]
    while pending:
        failed = []
        for k in pending:
            row = tracks[k]
            ids = sorted(row.keys() & cloud.keys())
            if len(ids) < 8:
                failed.append(k)
                continue
            X = np.float64([cloud[p] for p in ids])
            uv = np.float64([row[p] for p in ids])
            ok, r, t, inliers = cv2.solvePnPRansac(X, uv, K, None, reprojectionError=3.,
                                                   iterationsCount=200, confidence=.999)
            if not ok or len(inliers) < 8:
                failed.append(k)
                continue
            valid = inliers.ravel()
            r, t = cv2.solvePnPRefineLM(X[valid], uv[valid], K, None, r, t)
            poses[k] = cv2.Rodrigues(r)[0], t.ravel()
            if abs(k - i) % 4 and len(valid) > 200 and k not in (0, len(tracks) - 1):
                continue
            # Longest available baseline first, then progressively closer keyframes.
            unseen = row.keys() - cloud.keys()
            for other in sorted(poses, key=lambda f: -abs(k - f)):
                if not unseen or other == k:
                    break
                ids = sorted(unseen & tracks[other].keys())
                if not ids:
                    continue
                a, b = [np.float64([tracks[f][p] for p in ids]) for f in (other, k)]
                X, valid = _triangulate(K, poses[other], poses[k], a, b)
                cloud.update(zip(np.array(ids)[valid], X[valid]))
                unseen.difference_update(ids)
        if len(failed) == len(pending):
            break
        pending = failed


def _bundle_adjust(images, tracks, poses, cloud, K):
    keys, ids = sorted(poses), sorted(cloud)
    index = {p: i for i, p in enumerate(ids)}
    cams = np.stack([np.r_[cv2.Rodrigues(poses[k][0])[0].ravel(), poses[k][1]] for k in keys])
    X = np.stack([cloud[p] for p in ids])
    obs = [(i, index[p], u, v) for i, k in enumerate(keys)
           for p, (u, v) in tracks[k].items() if p in cloud]
    ci, pi, u, v = np.array(obs).T
    ci, pi = ci.astype(int), pi.astype(int)
    uv = np.column_stack((u, v))

    def residual(params):
        cams_now = params[:cams.size].reshape(-1, 6)
        pts = params[cams.size:-1].reshape(-1, 3)
        R = Rotation.from_rotvec(cams_now[:, :3]).as_matrix()
        pc = np.einsum("nij,nj->ni", R[ci], pts[pi]) + cams_now[ci, 3:]
        return (pc[:, :2] * params[-1] / pc[:, 2:].clip(1e-8) + K[:2, 2] - uv).ravel()

    x = np.r_[cams.ravel(), X.ravel(), K[0, 0]]
    good = np.linalg.norm(residual(x).reshape(-1, 2), axis=1) < 5
    ci, pi, uv = ci[good], pi[good], uv[good]
    # Every residual touches one camera, one landmark and the common focal length.
    cols = np.column_stack((ci[:, None] * 6 + np.arange(6), cams.size + pi[:, None] * 3 + np.arange(3),
                            np.full(len(ci), len(x) - 1)))
    rows = np.repeat(np.arange(2 * len(ci)), cols.shape[1])
    sparsity = coo_matrix((np.ones(len(rows)), (rows, np.repeat(cols, 2, axis=0).ravel())),
                          shape=(2 * len(ci), len(x))).tocsr()
    lower, upper = np.full_like(x, -np.inf), np.full_like(x, np.inf)
    lower[-1], upper[-1] = .5 * x[-1], 2 * x[-1]
    result = least_squares(residual, x, method="trf", loss="soft_l1", jac_sparsity=sparsity,
                           x_scale="jac", bounds=(lower, upper), ftol=1e-5, max_nfev=30,
                           tr_options={"maxiter": 35})
    K = K.copy()
    K[0, 0] = K[1, 1] = result.x[-1]
    X = result.x[cams.size:-1].reshape(-1, 3)
    err = np.linalg.norm(result.fun.reshape(-1, 2), axis=1)
    counts = np.bincount(pi, minlength=len(X))
    keep = counts >= 2
    errors = np.bincount(pi, weights=err, minlength=len(X)) / counts.clip(1)
    poses, features, frame_errors = {}, {}, {}
    h, w = images[0].shape[:2]
    rgb = np.zeros_like(X, dtype=np.uint8)
    for i, cam in enumerate(result.x[:cams.size].reshape(-1, 6)):
        sel = (ci == i) & keep[pi]
        if sel.sum() < 6:
            continue
        k = keys[i]
        poses[k] = cv2.Rodrigues(cam[:3])[0], cam[3:]
        features[k] = _features(uv[sel], err[sel], [w, h])
        frame_errors[k] = float(err[sel].mean())
        xpix, ypix = uv[sel].astype(int).T
        rgb[pi[sel]] = images[k][ypix, xpix, ::-1]
    if len(poses) < 2 or keep.sum() < 8:
        raise RuntimeError("有效相机或三维点不足")
    return _Solution("opencv", K, poses, X[keep], rgb[keep], errors[keep], float(err[keep[pi]].mean()),
                     frame_errors, features)


def _opencv(images, K):
    tracks = _tracks(images)
    poses, cloud = _initialize(tracks, K)
    _register(tracks, poses, cloud, K)
    return _bundle_adjust(images, tracks, poses, cloud, K)


def _unit(v):
    norm = np.linalg.norm(v)
    if norm < 1e-10:
        raise ValueError("无法从退化向量建立坐标系")
    return v / norm


def fit_dominant_plane(points, *, threshold=None, horizontal=False):
    """Return unit normal, centroid on the plane, and a boolean inlier mask."""
    pts = np.asarray(points, dtype=float)
    if len(pts) < 3:
        raise ValueError("平面拟合至少需要三个点")
    if threshold is None:
        extent = np.ptp(np.percentile(pts, [10, 90], axis=0), axis=0)
        threshold = max(1e-9, .012 * np.linalg.norm(extent))
    rng = np.random.default_rng(17)
    best = np.zeros(len(pts), bool)
    limit = np.cos(np.deg2rad(15)) if horizontal else 0.
    for _ in range(400):
        a, b, c = pts[rng.choice(len(pts), 3, replace=False)]
        n = np.cross(b - a, c - a)
        if np.linalg.norm(n) < 1e-10:
            continue
        n = _unit(n)
        if abs(n[1]) < limit:
            continue
        inliers = abs(pts @ n - a @ n) < threshold
        if inliers.sum() > best.sum():
            best = inliers
    for _ in range(3):
        if best.sum() < 3:
            raise ValueError("未找到有效支撑平面")
        center = pts[best].mean(0)
        _, s, axes = np.linalg.svd(pts[best] - center, full_matrices=False)
        n = axes[-1]
        if s[1] < 1e-10 or abs(n[1]) < limit:
            raise ValueError("平面退化或倾角过大")
        refined = abs((pts - center) @ n) < threshold
        if np.array_equal(refined, best):
            break
        best = refined
    return n, center, best


def _span(points):
    return np.ptp(np.percentile(points[:, [0, 2]], [10, 90], axis=0), axis=0)


def _align(sol, plane_span_m):
    good = sol.xyz[sol.errors <= max(1., np.percentile(sol.errors, 80))]
    n, origin, mask = fit_dominant_plane(good)
    avg = np.mean([R.T for R, _ in sol.poses.values()], axis=0)
    if n @ -avg[:, 1] < 0:
        n = -n
    x = avg[:, 0] - n * (n @ avg[:, 0])
    if np.linalg.norm(x) < 1e-8:
        x = np.cross(n, np.eye(3)[np.argmin(abs(n))])
    x = _unit(x)
    align = np.stack([x, n, np.cross(x, n)])
    desk_pts = (good[mask] - origin) @ align.T
    span = _span(desk_pts)
    scale = plane_span_m / span.max()
    sx, sz = span * scale
    desk = dict(y=0., normal=[0, 1, 0], center=[0., 0., 0.], span_x=float(sx),
                span_z=float(sz), inliers=int(mask.sum()))
    remaining = (good[~mask] - origin) @ align.T * scale
    above = remaining[remaining[:, 1] > .03]
    surfaces = []
    if len(above) >= 12:
        try:
            _, _, hit = fit_dominant_plane(above, threshold=.005, horizontal=True)
        except ValueError:
            pass  # No elevated horizontal support.
        else:
            # Exclude disconnected cross-sections of walls at the same height.
            support = above[hit]
            tree = cKDTree(support[:, [0, 2]])
            graph = tree.sparse_distance_matrix(tree, .04, output_type="coo_matrix")
            _, labels = connected_components(graph, directed=False)
            support = support[labels == np.bincount(labels).argmax()]
            size = _span(support)
            center = support.mean(0)
            if len(support) >= 12 and size.min() > .02:
                surfaces.append(dict(name="surface_1", y=float(center[1]), center=center.tolist(),
                                     size_xz=size.tolist(), inlier_count=len(support)))
    return align, origin, scale, dict(desk=desk, surfaces=surfaces)


def _three_pose(R_cw, t_cw, align, origin, scale):
    R_wc = R_cw.T
    center = -R_wc @ np.asarray(t_cw).reshape(3)
    pos = scale * (align @ (center - origin))
    rot = align @ R_wc @ np.diag([1., -1., -1.])
    return pos, Rotation.from_matrix(rot).as_quat()


def project_three_point(pt_world3, pos_three, quat_xyzw, fov_y_deg, width, height):
    """Project a Three.js world point with a centered perspective camera."""
    x, y, z = Rotation.from_quat(quat_xyzw).inv().apply(np.asarray(pt_world3) - pos_three)
    if z >= -1e-8:
        return None
    f = height / (2 * np.tan(np.deg2rad(fov_y_deg) / 2))
    return width / 2 - f * x / z, height / 2 + f * y / z


def _frames(sol, indices, intr, transform, pixel_scale):
    keys = sorted(sol.poses)
    times = indices[keys]
    registered = dict(zip(times, keys))
    positions, quats = zip(*[_three_pose(*sol.poses[k], *transform) for k in keys])
    numbers = np.arange(intr["total_frames"])
    pos = np.column_stack([np.interp(numbers, times, axis) for axis in np.array(positions).T])
    rotations = Slerp(times, Rotation.from_quat(quats))(numbers.clip(times[0], times[-1]))
    q = rotations.as_quat()
    euler = rotations.as_euler("XYZ", degrees=True)
    errors = np.interp(numbers, times, [sol.frame_errors[k] * pixel_scale for k in keys])
    frames = []
    for i in range(len(numbers)):
        if i and q[i] @ q[i - 1] < 0:
            q[i] *= -1
        key = registered.get(i)
        frames.append(dict(frame=i, t=i / intr["fps"], pos=pos[i].tolist(), quat=q[i].tolist(),
                           euler_deg=euler[i].tolist(), fov_y=intr["fov_y_deg"],
                           reproj_err_px=float(errors[i]), interpolated=key is None,
                           features2d=sol.features.get(key, [])))
    return frames


def estimate_scene_lighting(images, rotations=None):
    """Approximate a key light from highlights and broad luminance gradients."""
    def color(rgb):
        return "#" + "".join(f"{c:02x}" for c in np.clip(np.round(rgb), 0, 255).astype(int))

    directions, keys, sky, ground, means, contrasts = [], [], [], [], [], []
    yy, xx = np.mgrid[1:-1:72j, -1:1:128j]
    for i in np.linspace(0, len(images) - 1, 8).round().astype(int):
        rgb = cv2.resize(images[i], (128, 72), interpolation=cv2.INTER_AREA)[:, :, ::-1].astype(float)
        lum = rgb @ [.2126, .7152, .0722] / 255.
        bright = np.maximum(0., lum - np.percentile(lum, 90))
        weight = bright / max(1e-8, bright.sum())
        dy, dx = np.gradient(cv2.GaussianBlur(lum, (0, 0), 5))
        ray = np.array([(weight * xx).sum() + dx.mean() * 128,
                        (weight * yy).sum() - dy.mean() * 72, .45])
        directions.append(ray if rotations is None else rotations[i].apply(ray))
        keys.append((rgb * weight[..., None]).sum((0, 1)) if bright.any() else rgb.mean((0, 1)))
        sky.append(rgb[:24].mean((0, 1)))
        ground.append(rgb[-24:].mean((0, 1)))
        means.append(lum.mean())
        contrasts.append(lum.std())
    sun = np.mean(directions, axis=0)
    sun[1] = max(.6, sun[1], .51 * np.linalg.norm(sun[[0, 2]]))
    sun = _unit(sun)
    contrast = float(np.clip(np.mean(contrasts) * 3, 0, 1))
    key = np.mean(keys, axis=0)
    return dict(sun_dir=sun.tolist(), sun_pos=(sun * 4.5).tolist(),
                key_color=color(key * 255 / max(1., key.max())), key_intensity=1.1 + 2 * contrast,
                ambient_sky=color(np.mean(sky, axis=0)), ambient_ground=color(np.mean(ground, axis=0)),
                ambient_intensity=.35 + float(np.mean(means)), shadow_opacity=.28 + .24 * contrast,
                shadow_radius=5.5 - 3 * contrast)


def _diagnostics(path, data, images, indices):
    tiles = []
    desk = data["planes"]["desk"]
    xs, zs = [np.linspace(-desk["span_" + axis] / 2, desk["span_" + axis] / 2, 13)
              for axis in ("x", "z")]
    grid = [((x, 0, zs[0]), (x, 0, zs[-1])) for x in xs]
    grid += [((xs[0], 0, z), (xs[-1], 0, z)) for z in zs]
    h, w = images[0].shape[:2]
    scale = min(960 / w, 540 / h)
    tw, th = round(w * scale), round(h * scale)
    for i in np.linspace(0, len(images) - 1, 4).round().astype(int):
        tile = cv2.resize(images[i], (tw, th))
        f = data["frames"][indices[i]]
        for line in grid:
            pts = [project_three_point(p, f["pos"], f["quat"], f["fov_y"], tw, th) for p in line]
            if None not in pts:
                a, b = np.int32(np.clip(np.round(pts), -1e6, 1e6))
                cv2.line(tile, a, b, (70, 244, 158), 1, cv2.LINE_AA)
        for u, v in f["features2d"]:
            cv2.drawMarker(tile, (round(u * tw), round(v * th)), (10, 194, 255),
                           cv2.MARKER_CROSS, 11, 1, cv2.LINE_AA)
        canvas = np.zeros((540, 960, 3), np.uint8)
        x, y = (960 - tw) // 2, (540 - th) // 2
        canvas[y:y+th, x:x+tw] = tile
        label = (f"{data['solver']}   {f['reproj_err_px']:.3f} px   "
                 f"{data['quality']['num_points_3d']} points   frame {f['frame']}")
        cv2.rectangle(canvas, (0, 0), (600, 44), (23, 23, 23), -1)
        cv2.putText(canvas, label, (14, 30), cv2.FONT_HERSHEY_SIMPLEX, .72, (248, 248, 248), 1, cv2.LINE_AA)
        tiles.append(canvas)
    sheet = np.vstack((np.hstack(tiles[:2]), np.hstack(tiles[2:])))
    if not cv2.imwrite(str(path), sheet, [cv2.IMWRITE_JPEG_QUALITY, 95]):
        raise OSError("无法保存追踪诊断图")


def _video_info(cap):
    w, h, count = (int(cap.get(prop)) for prop in
                   (cv2.CAP_PROP_FRAME_WIDTH, cv2.CAP_PROP_FRAME_HEIGHT, cv2.CAP_PROP_FRAME_COUNT))
    fps = cap.get(cv2.CAP_PROP_FPS)
    if not cap.isOpened() or min(w, h, count) <= 0 or not np.isfinite(fps) or fps <= 0:
        raise ValueError("视频无法读取或缺少有效帧率、尺寸或帧数")
    return w, h, fps, count


def _sample(video, sample_fps, max_frames, max_size):
    cap = cv2.VideoCapture(str(video))
    try:
        w, h, fps, total = _video_info(cap)
        n = min(total, max_frames, max(2, round(total * (sample_fps or fps) / fps)))
        if n < 2:
            raise ValueError("至少需要两个关键帧")
        indices = np.linspace(0, total - 1, n).round().astype(int)
        ratio = min(1., max_size / max(w, h))
        size = (round(w * ratio), round(h * ratio))
        images = []
        for i in range(total):
            if not cap.grab():
                raise ValueError(f"无法解码视频第 {i} 帧")
            if i == indices[len(images)]:
                ok, img = cap.retrieve()
                if not ok:
                    raise ValueError(f"无法读取视频第 {i} 帧")
                if ratio < 1:
                    img = cv2.resize(img, size, interpolation=cv2.INTER_AREA)
                images.append(img)
        return images, indices, (w, h, fps, total)
    finally:
        cap.release()


def _solve(solver, images, K, cache):
    if solver == "opencv":
        return _opencv(images, K)
    work = cache / ("solve_" + uuid.uuid4().hex)
    work.mkdir()
    colmap = None
    try:
        colmap = _colmap(images, K, work)
    except (ImportError, RuntimeError, ValueError, OSError) as exc:
        if solver == "colmap":
            raise
        warnings.warn(f"COLMAP 求解失败，尝试 OpenCV：{exc}", stacklevel=2)
    finally:
        shutil.rmtree(work)
    if colmap and (solver == "colmap" or len(colmap.poses) >= .6 * len(images)):
        return colmap
    try:
        cv = _opencv(images, K)
    except (RuntimeError, ValueError, cv2.error):
        if colmap is None:
            raise
        return colmap
    if colmap is None:
        return cv
    return max((cv, colmap), key=lambda s: len(s.poses) / (1 + s.error))


def track_video_camera(
    video_path: str | Path, out_dir: str | Path, *, solver: str = "auto",
    sample_fps: float | None = None, max_frames: int = 180, max_image_size: int = 1280,
    fov_deg: float | None = None, plane_span_m: float = .65,
    occluder_box: tuple[float, float, float, float] | None = None,
    occluder_frame: int = 0, write_diagnostics: bool = True,
) -> dict[str, Any]:
    """Solve into a project's cache/ and output/. Frame numbers are zero-based."""
    if solver not in ("auto", "opencv", "colmap"):
        raise ValueError(f"未知求解器 {solver}")
    if max_frames < 2 or max_image_size < 16 or not 0 < plane_span_m < np.inf:
        raise ValueError("请检查关键帧数量、图像长边和桌面跨度")
    if sample_fps is not None and not 0 < sample_fps < np.inf:
        raise ValueError("采样帧率必须为正数")
    if fov_deg is not None and not 0 < fov_deg < 180:
        raise ValueError("垂直视场角须在 0 到 180 度之间")
    video, project = Path(video_path), Path(out_dir)
    cache = project / "cache"
    images, indices, (w, h, fps, total) = _sample(video, sample_fps, max_frames, max_image_size)
    if occluder_box is not None:
        _rect(occluder_box, occluder_frame, w, h, total)
    cache.mkdir(exist_ok=True, parents=True)
    sh, sw = images[0].shape[:2]
    f = sh / (2 * np.tan(np.deg2rad(fov_deg) / 2)) if fov_deg else 1.2 * max(sw, sh)
    sol = _solve(solver, images, np.array([[f, 0., sw / 2], [0., f, sh / 2], [0., 0., 1.]]), cache)
    K = np.diag([w / sw, h / sh, 1.]) @ sol.K
    intr = dict(width=w, height=h, fps=fps, total_frames=total, fx=float(K[0, 0]), fy=float(K[1, 1]),
                cx=float(K[0, 2]), cy=float(K[1, 2]), aspect=w / h,
                fov_y_deg=float(np.degrees(2 * np.arctan(h / (2 * K[1, 1])))))
    align, origin, scale, planes = _align(sol, plane_span_m)
    pixel_scale = max(w / sw, h / sh)
    frames = _frames(sol, indices, intr, (align, origin, scale), pixel_scale)
    orientations = Rotation.from_quat([frames[i]["quat"] for i in indices])
    lighting = estimate_scene_lighting(images, orientations)
    error = float(sol.error * pixel_scale)
    ratio = len(sol.poses) / len(indices)
    quality = dict(reprojection_error_px=error, num_points_3d=len(sol.xyz), registered_frames=len(sol.poses),
                   sampled_frames=len(indices), total_frames=total, registration_ratio=ratio,
                   passed=ratio >= .85 and error < 1.5)
    sample = np.linspace(0, len(sol.xyz) - 1, min(2500, len(sol.xyz)), dtype=int)
    xyz = (sol.xyz[sample] - origin) @ align.T * scale
    points = [p + rgb for p, rgb in zip(xyz.tolist(), sol.rgb[sample].tolist())]
    matte = cache / "occluder_matte.mp4"
    if occluder_box is not None:
        track_occluder_matte(video, matte, occluder_box, occluder_frame)
    data = dict(version=1, video_file=video.name, solver=sol.solver,
                created_at=datetime.now(timezone.utc).isoformat(), intrinsics=intr, quality=quality,
                planes=planes, lighting=lighting, frames=frames, points3d=points,
                occluder_matte="cache/occluder_matte.mp4" if occluder_box is not None else None)
    if write_diagnostics:
        output = project / "output"
        output.mkdir(exist_ok=True)
        _diagnostics(output / "track_diagnostics.jpg", data, images, indices)
    payload = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    (cache / "camera_track.json").write_text(payload, encoding="utf-8")
    return data


def _rect(box, frame, w, h, total):
    if not 0 <= frame < total or len(box) != 4:
        raise ValueError("遮罩起始帧越界或框选参数数量不正确")
    x, y, bw, bh = box
    if not (0 <= x < x + bw <= 1 and 0 <= y < y + bh <= 1):
        raise ValueError("遮罩框须位于归一化图像范围内")
    rect = round(x * w), round(y * h), round(bw * w), round(bh * h)
    if min(rect[2:]) < 3 or rect[2:] == (w, h):
        raise ValueError("遮罩框过小或未保留背景")
    return rect


def _cut(img, labels, rect=None):
    mode = cv2.GC_INIT_WITH_RECT if rect else cv2.GC_INIT_WITH_MASK
    cv2.grabCut(img, labels, rect, None, None, 5 if rect else 1, mode)
    mask = (labels & 1) * 255
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
    return cv2.GaussianBlur(mask, (5, 5), .95)


def _propagate(prev, curr, alpha):
    gray = cv2.cvtColor(curr, cv2.COLOR_BGR2GRAY)
    region = cv2.dilate(alpha, np.ones((7, 7), np.uint8))
    pts = cv2.goodFeaturesToTrack(prev, 300, .005, 4, mask=region)
    warped = alpha
    if pts is not None:
        q, valid = _flow(prev, gray, pts)
        a, b = pts[valid, 0], q[valid]
        affine = None
        if len(a) >= 3:
            affine, _ = cv2.estimateAffinePartial2D(a, b, method=cv2.RANSAC, ransacReprojThreshold=2.)
        if len(a) and (affine is None or not .8 < np.linalg.norm(affine[0, :2]) < 1.25):
            affine = np.column_stack((np.eye(2), np.median(b - a, axis=0)))
        if affine is not None:
            warped = cv2.warpAffine(alpha, affine, gray.shape[::-1])
    # Refit colors only around the moving contour. Keep confident interior seeds.
    x, y, w, h = cv2.boundingRect(warped)
    roi = np.s_[max(0, y - 12):y + h + 12, max(0, x - 12):x + w + 12]
    old = warped[roi]
    labels = np.where(old >= 128, cv2.GC_PR_FGD, cv2.GC_PR_BGD).astype(np.uint8)
    kernel = np.ones((7, 7), np.uint8)
    labels[cv2.erode(old, kernel) > 235] = cv2.GC_FGD
    labels[cv2.dilate(old, kernel) < 10] = cv2.GC_BGD
    if (labels == cv2.GC_FGD).any() and (labels == cv2.GC_BGD).any():
        refined = _cut(curr[roi], labels)
        warped = warped.copy()
        warped[roi] = cv2.addWeighted(old, .35, refined, .65, 0)
    return gray, warped


def track_occluder_matte(video_path: str | Path, output_path: str | Path,
                         occluder_box: tuple[float, float, float, float], occluder_frame: int = 0) -> Path:
    """Track in both directions, buffering only the reverse pass as lossless masks."""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    work = path.parent / ("matte_" + uuid.uuid4().hex)
    work.mkdir()
    cap = cv2.VideoCapture(str(video_path))
    writer = None

    def read():
        ok, image = cap.read()
        if not ok:
            raise ValueError("遮罩追踪时视频解码失败")
        return image

    try:
        w, h, fps, total = _video_info(cap)
        rect = _rect(occluder_box, occluder_frame, w, h, total)
        cap.set(cv2.CAP_PROP_POS_FRAMES, occluder_frame)
        anchor = read()
        seed = _cut(anchor, np.zeros((h, w), np.uint8), rect)
        if not seed.any():
            raise ValueError("未分离出前景，请重新框选物体并留少量背景")
        gray = cv2.cvtColor(anchor, cv2.COLOR_BGR2GRAY)
        prev, alpha = gray, seed
        for i in range(occluder_frame - 1, -1, -1):
            cap.set(cv2.CAP_PROP_POS_FRAMES, i)
            prev, alpha = _propagate(prev, read(), alpha)
            if not cv2.imwrite(str(work / f"{i}.png"), alpha):
                raise OSError("无法暂存反向遮罩")
        target = work / "matte.mp4"
        writer = cv2.VideoWriter(str(target), cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h), False)
        if not writer.isOpened():
            raise OSError("无法创建灰度 MP4 遮罩")
        for i in range(occluder_frame):
            writer.write(cv2.imread(str(work / f"{i}.png"), cv2.IMREAD_GRAYSCALE))
        writer.write(seed)
        prev, alpha = gray, seed
        if occluder_frame:
            cap.set(cv2.CAP_PROP_POS_FRAMES, occluder_frame + 1)
        for _ in range(occluder_frame + 1, total):
            prev, alpha = _propagate(prev, read(), alpha)
            writer.write(alpha)
        writer.release()
        target.replace(path)
        return path
    finally:
        cap.release()
        if writer is not None:
            writer.release()
        shutil.rmtree(work)
