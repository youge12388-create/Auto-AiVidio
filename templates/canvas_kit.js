/**
 * KouboCanvas — 零模板束缚的自由画面创作工具箱
 *
 * 设计原则：
 * 1. 零预设视觉（不注入任何固定背景色、主题色板、顶栏或固定版式卡片）。
 * 2. 确定性时间驱动：任意画面都是时间 t（以及深度通道 pass）的纯函数，严禁依赖 setTimeout / Date.now。
 * 3. 提供数学/物理缓动、安全区与媒体坐标读取、资产路径解析、锁帧视频与 Lottie 挂载等纯粹底层工具，
 *    让 AI 根据每一部视频的文案、情绪与实拍素材完全自由地创作画面。
 */
(function (global) {
  "use strict";

  const _renderers = Object.create(null);
  let _backdropRenderer = null;
  let _overlayRenderer = null;
  let _frameRenderer = null;
  let _storyboard = { meta: {}, chapters: [], scenes: [] };
  let _stageW = 1920;
  let _stageH = 1080;
  let _depthPass = "all";

  /* ── 1. 纯数学与物理缓动工具 ─────────────────────────────────────── */
  function clamp(v, lo, hi) {
    return v < lo ? lo : v > hi ? hi : v;
  }

  function lerp(a, b, k) {
    return a + (b - a) * k;
  }

  function invLerp(a, b, v) {
    if (Math.abs(b - a) < 1e-9) return 0;
    return clamp((v - a) / (b - a), 0, 1);
  }

  function remap(inMin, inMax, outMin, outMax, v) {
    return lerp(outMin, outMax, invLerp(inMin, inMax, v));
  }

  function smoothstep(edge0, edge1, x) {
    const u = invLerp(edge0, edge1, x);
    return u * u * (3 - 2 * u);
  }

  function easeOutCubic(x) {
    const u = clamp(x, 0, 1);
    return 1 - Math.pow(1 - u, 3);
  }

  function easeInCubic(x) {
    const u = clamp(x, 0, 1);
    return u * u * u;
  }

  function easeInOutCubic(x) {
    const u = clamp(x, 0, 1);
    return u < 0.5 ? 4 * u * u * u : 1 - Math.pow(-2 * u + 2, 3) / 2;
  }

  function easeOutQuart(x) {
    const u = clamp(x, 0, 1);
    return 1 - Math.pow(1 - u, 4);
  }

  function easeOutExpo(x) {
    const u = clamp(x, 0, 1);
    return u >= 1 ? 1 : 1 - Math.pow(2, -10 * u);
  }

  function easeOutBack(x, overshoot) {
    const u = clamp(x, 0, 1);
    const c1 = overshoot != null ? Number(overshoot) : 1.70158;
    const c3 = c1 + 1;
    return 1 + c3 * Math.pow(u - 1, 3) + c1 * Math.pow(u - 1, 2);
  }

  function cubicBezier(x1, y1, x2, y2, x) {
    const u = clamp(x, 0, 1);
    if (u <= 0) return 0;
    if (u >= 1) return 1;
    let t = u;
    for (let i = 0; i < 6; i++) {
      const mt = 1 - t;
      const cx = 3 * mt * mt * t * x1 + 3 * mt * t * t * x2 + t * t * t;
      const dx = 3 * mt * mt * x1 + 6 * mt * t * (x2 - x1) + 3 * t * t * (1 - x2);
      if (Math.abs(dx) < 1e-6) break;
      t = clamp(t - (cx - u) / dx, 0, 1);
    }
    const mt = 1 - t;
    return 3 * mt * mt * t * y1 + 3 * mt * t * t * y2 + t * t * t;
  }

  /**
   * 精确解析弹簧物理（无逐帧积分漂移，任意跳转时间 t 结果完全一致）
   */
  function spring(dtSec, opts) {
    if (dtSec <= 0) return 0;
    const o = opts || {};
    const k = Number(o.stiffness || 260);
    const c = Number(o.damping || 20);
    const m = Math.max(0.05, Number(o.mass || 1.0));
    const w0 = Math.sqrt(k / m);
    const zeta = c / (2 * Math.sqrt(k * m));
    if (zeta < 0.999) {
      const wd = w0 * Math.sqrt(1 - zeta * zeta);
      const env = Math.exp(-zeta * w0 * dtSec);
      return 1 - env * (Math.cos(wd * dtSec) + ((zeta * w0) / wd) * Math.sin(wd * dtSec));
    }
    if (zeta > 1.001) {
      const s = Math.sqrt(zeta * zeta - 1);
      const r1 = -w0 * (zeta - s);
      const r2 = -w0 * (zeta + s);
      const c2 = r1 / (r1 - r2);
      const c1 = 1 - c2;
      return 1 - (c1 * Math.exp(r1 * dtSec) + c2 * Math.exp(r2 * dtSec));
    }
    const env = Math.exp(-w0 * dtSec);
    return 1 - env * (1 + w0 * dtSec);
  }

  function stagger(localT, index, stepSec, durSec, easeFn) {
    const start = Math.max(0, Number(index || 0)) * Number(stepSec != null ? stepSec : 0.08);
    const dur = Math.max(0.01, Number(durSec != null ? durSec : 0.36));
    const raw = clamp((localT - start) / dur, 0, 1);
    return typeof easeFn === "function" ? easeFn(raw) : easeOutCubic(raw);
  }

  function stepProgress(localT, startSec, durSec, easeFn) {
    const raw = clamp((localT - Number(startSec || 0)) / Math.max(0.01, Number(durSec || 0.35)), 0, 1);
    return typeof easeFn === "function" ? easeFn(raw) : easeOutCubic(raw);
  }

  /* ── 2. 路径、媒体框与视频抽帧辅助 ──────────────────────────────── */
  function resolveAsset(relPath) {
    const raw = String(relPath || "").trim();
    if (!raw) return "";
    if (/^(https?:|file:|data:|blob:)/i.test(raw)) return raw;
    const base = String((_storyboard.meta && _storyboard.meta.base_uri) || "").replace(/\/+$/, "");
    if (!base) return raw;
    const clean = raw.replace(/\\/g, "/").replace(/^\.\/+/, "").replace(/^\/+/, "");
    return base + "/" + clean;
  }

  // 跨幕道具只在首次出场的 data.props 中登记一次，其他幕引用同一对象。
  function prop(sceneId, name) {
    const owner = (_storyboard?.scenes || []).find(sc => sc.id === sceneId);
    const path = owner?.data?.props?.[name];
    if (typeof path !== "string" || !path) throw new Error("Unknown prop: " + sceneId + "/" + name);
    return resolveAsset(path);
  }

  function getStageVideoFrame(src, tSec) {
    const svMap = _storyboard && _storyboard._stage_video;
    if (!svMap || !src) return null;
    const key = String(src).trim().replace(/\\/g, "/");
    const info = svMap[key] || svMap[src];
    if (!info || !info.pattern) return null;
    const fps = Number(info.fps || 30);
    const count = Math.max(1, Number(info.count || 1));
    const start = Number(info.start || 0);
    const local = Math.max(0, Number(tSec || 0) - start);
    const idx = clamp(Math.floor(local * fps) + 1, 1, count);
    const pad = String(idx).padStart(Number(info.pad || 5), "0");
    return String(info.pattern).replace("{idx}", pad);
  }

  function _evalLayoutKeys(keys, tSec) {
    if (!Array.isArray(keys) || !keys.length) return null;
    let prev = keys[0];
    let next = keys[keys.length - 1];
    for (let i = 0; i < keys.length; i++) {
      if (Number(keys[i].t || 0) <= tSec) prev = keys[i];
      if (Number(keys[i].t || 0) >= tSec) {
        next = keys[i];
        break;
      }
    }
    const b0 = prev.box || prev.inner;
    const b1 = next.box || next.inner;
    if (!Array.isArray(b0) || b0.length < 4) return null;
    const dt = Number(next.t || 0) - Number(prev.t || 0);
    const k = dt > 1e-6 ? clamp((tSec - Number(prev.t || 0)) / dt, 0, 1) : 0;
    const box = (Array.isArray(b1) && b1.length >= 4)
      ? [lerp(b0[0], b1[0], k), lerp(b0[1], b1[1], k), lerp(b0[2], b1[2], k), lerp(b0[3], b1[3], k)]
      : b0.slice(0, 4);
    const x0 = box[0], y0 = box[1], x1 = box[2], y1 = box[3];
    return { x: x0, y: y0, w: Math.max(0, x1 - x0), h: Math.max(0, y1 - y0), x0, y0, x1, y1 };
  }

  function getMediaBox(tSec, clipId) {
    const layoutMap = _storyboard && _storyboard._media_layout;
    if (!layoutMap || typeof layoutMap !== "object") return null;
    if (clipId && layoutMap[clipId]) {
      return _evalLayoutKeys(layoutMap[clipId].keys, tSec);
    }
    const ids = Object.keys(layoutMap);
    for (let i = 0; i < ids.length; i++) {
      const item = layoutMap[ids[i]];
      if (!item) continue;
      if (tSec >= Number(item.start || 0) - 1e-4 && tSec <= Number(item.end || 0) + 1e-4) {
        if (String(item.layout || "") === "ambient_bg") continue;
        const box = _evalLayoutKeys(item.keys, tSec);
        if (box) return Object.assign({ id: ids[i], layout: item.layout, frame: item.frame }, box);
      }
    }
    return null;
  }

  function getSafeArea() {
    const isPortrait = _stageH > _stageW;
    const top = isPortrait ? 120 : 56;
    const bottom = isPortrait ? 340 : 148;
    const left = isPortrait ? 64 : 80;
    const right = isPortrait ? 140 : 80;
    return {
      top,
      right,
      bottom,
      left,
      width: Math.max(0, _stageW - left - right),
      height: Math.max(0, _stageH - top - bottom),
    };
  }

  /* ── 2b. 语音骨架与声画锚点确定性读取（契约 X5） ──────────────────── */
  function _normCueKey(s) {
    return String(s || "").replace(/[\s，,。.、！!？?：:；;“”"'‘’（）()…\-—《》<>【】\[\]]+/g, "").toLowerCase();
  }

  function getSpeechEnergy(tSec) {
    const sp = _storyboard && _storyboard._speech;
    if (!sp || !Array.isArray(sp.energy_curve) || !sp.energy_curve.length) return 0;
    const hz = Math.max(1, Number(sp.energy_hz || 20));
    const f = clamp(Number(tSec || 0) * hz, 0, sp.energy_curve.length - 1);
    const i0 = Math.floor(f);
    const i1 = Math.min(sp.energy_curve.length - 1, i0 + 1);
    return lerp(Number(sp.energy_curve[i0] || 0), Number(sp.energy_curve[i1] || 0), f - i0);
  }

  function getSceneCues(sc) {
    const out = Object.create(null);
    if (!sc || typeof sc !== "object") return out;
    const st = Number(sc.start || 0);
    const sp = _storyboard && _storyboard._speech;
    const sid = String(sc.id || sc.renderer || "").trim();
    if (sp && sp.scene_cues && sid && sp.scene_cues[sid]) {
      Object.assign(out, sp.scene_cues[sid]);
    }
    if (Array.isArray(sc.speech_cues)) {
      for (let i = 0; i < sc.speech_cues.length; i++) {
        const c = sc.speech_cues[i];
        if (!c || typeof c !== "object") continue;
        const lt = c.local_t != null
          ? Number(c.local_t)
          : (c.t != null ? Number(c.t) - st : null);
        if (lt == null || Number.isNaN(lt)) continue;
        if (c.id) out[String(c.id)] = lt;
        if (c.at_word && out[c.at_word] == null) out[c.at_word] = lt;
        if (c.word && out[c.word] == null) out[c.word] = lt;
      }
    }
    return out;
  }

  function _findWordLocalTime(sc, phrase) {
    const target = _normCueKey(phrase);
    if (!target) return null;
    const sp = _storyboard && _storyboard._speech;
    if (!sp || !Array.isArray(sp.words) || !sp.words.length) return null;
    const st = Number(sc ? sc.start : 0) || 0;
    const ed = Number(sc ? sc.end : st + 9999) || (st + 9999);
    const pool = sp.words.filter((w) => Number(w.s) >= st && Number(w.s) < ed);
    let flat = "";
    const charToIdx = [];
    for (let i = 0; i < pool.length; i++) {
      const nk = _normCueKey(pool[i].w);
      for (let j = 0; j < nk.length; j++) {
        flat += nk[j];
        charToIdx.push(i);
      }
    }
    const pos = flat.indexOf(target);
    if (pos < 0) return null;
    const w0 = pool[charToIdx[pos]];
    return Math.max(0, Number(w0.s || 0) - st);
  }

  function getCueTime(sc, keyOrWord, fallbackLocalT) {
    const cues = getSceneCues(sc);
    const raw = String(keyOrWord || "").trim();
    if (raw && Object.prototype.hasOwnProperty.call(cues, raw)) {
      return Number(cues[raw]);
    }
    const norm = _normCueKey(raw);
    if (norm) {
      const keys = Object.keys(cues);
      for (let i = 0; i < keys.length; i++) {
        if (_normCueKey(keys[i]) === norm) return Number(cues[keys[i]]);
      }
      const fromWords = _findWordLocalTime(sc, raw);
      if (fromWords != null) return fromWords;
    }
    return fallbackLocalT != null ? Number(fallbackLocalT) : 0;
  }

  function evalCue(sc, localT, keyOrWord, durSec, easeFn, fallbackLocalT) {
    const at = getCueTime(sc, keyOrWord, fallbackLocalT ?? NaN);
    if (!Number.isFinite(at)) return 0;
    const list = Array.isArray(sc?.speech_cues) ? sc.speech_cues : [];
    const cue = list.find(c => c.id === keyOrWord) || list.find(c => c.at_word === keyOrWord);
    return stepProgress(localT, at, durSec ?? cue?.duration ?? 0.38, easeFn);
  }

  // 共享同一次动作的全片进度。跨幕时仍用原始词的时间，随机抽帧不依赖上一帧。
  function beat(t, sceneId, cueId, easeFn) {
    const scene = (_storyboard?.scenes || []).find(sc => sc.id === sceneId);
    const cue = Array.isArray(scene?.speech_cues) && scene.speech_cues.find(c => c.id === cueId);
    if (!cue) throw new Error("Unknown speech cue: " + sceneId + "/" + cueId);
    const at = getCueTime(scene, cueId, NaN);
    if (!Number.isFinite(at)) throw new Error("Missing cue time: " + sceneId + "/" + cueId);
    return stepProgress(t - Number(scene.start || 0), at, cue.duration ?? 0.38, easeFn);
  }

  function getSpeechAt(tSec, sc) {
    const sp = (_storyboard && _storyboard._speech) || {};
    const wordsAll = Array.isArray(sp.words) ? sp.words : [];
    const st = Number(sc ? sc.start : 0) || 0;
    const ed = Number(sc ? sc.end : st + 1) || (st + 1);
    const sceneWords = sc
      ? wordsAll.filter((w) => Number(w.e || 0) >= st - 0.05 && Number(w.s || 0) <= ed + 0.05)
      : wordsAll;
    let activeWord = null;
    for (let i = 0; i < sceneWords.length; i++) {
      const w = sceneWords[i];
      if (tSec >= Number(w.s || 0) - 0.02 && tSec <= Number(w.e || 0) + 0.04) {
        activeWord = w.w;
        break;
      }
    }
    return {
      energy: getSpeechEnergy(tSec),
      activeWord,
      words: sceneWords,
      pauses: Array.isArray(sp.pauses) ? sp.pauses : [],
      emphasisPeaks: Array.isArray(sp.emphasis_peaks) ? sp.emphasis_peaks : [],
      cues: getSceneCues(sc),
    };
  }

  /* ── 3. 轻量 DOM / SVG 构造助手 ─────────────────────────────────── */
  function el(tag, attrs, ...children) {
    const node = document.createElement(tag);
    if (attrs && typeof attrs === "object") {
      for (const [k, v] of Object.entries(attrs)) {
        if (v == null || v === false) continue;
        if (k === "style" && typeof v === "object") {
          Object.assign(node.style, v);
        } else if (k === "class" || k === "className") {
          node.className = String(v);
        } else if (k === "html") {
          node.innerHTML = String(v);
        } else if (k === "text") {
          node.textContent = String(v);
        } else if (k === "dataset" && typeof v === "object") {
          for (const [dk, dv] of Object.entries(v)) node.dataset[dk] = String(dv);
        } else {
          node.setAttribute(k, String(v));
        }
      }
    }
    for (const ch of children.flat(Infinity)) {
      if (ch == null || ch === false) continue;
      node.appendChild(typeof ch === "string" || typeof ch === "number" ? document.createTextNode(String(ch)) : ch);
    }
    return node;
  }

  const SVG_NS = "http://www.w3.org/2000/svg";
  function svg(tag, attrs, ...children) {
    const node = document.createElementNS(SVG_NS, tag);
    if (attrs && typeof attrs === "object") {
      for (const [k, v] of Object.entries(attrs)) {
        if (v == null || v === false) continue;
        if (k === "style" && typeof v === "object") {
          Object.assign(node.style, v);
        } else if (k === "text") {
          node.textContent = String(v);
        } else {
          node.setAttribute(k, String(v));
        }
      }
    }
    for (const ch of children.flat(Infinity)) {
      if (ch == null || ch === false) continue;
      node.appendChild(typeof ch === "string" || typeof ch === "number" ? document.createTextNode(String(ch)) : ch);
    }
    return node;
  }

  /* ── 4. 注册与状态管理 API ──────────────────────────────────────── */
  function defineScene(name, fn) {
    const key = String(name || "").trim();
    if (!key || typeof fn !== "function") return;
    _renderers[key] = fn;
  }

  function hasScene(name) {
    return Boolean(_renderers[String(name || "").trim()]);
  }

  function getSceneRenderer(name) {
    return _renderers[String(name || "").trim()] || null;
  }

  function listScenes() {
    return Object.keys(_renderers);
  }

  function defineBackdrop(fn) {
    _backdropRenderer = typeof fn === "function" ? fn : null;
  }

  function defineOverlay(fn) {
    _overlayRenderer = typeof fn === "function" ? fn : null;
  }

  function setFrameRenderer(fn) {
    _frameRenderer = typeof fn === "function" ? fn : null;
  }

  function setStageSize(w, h) {
    _stageW = Math.max(1, Number(w) || 1920);
    _stageH = Math.max(1, Number(h) || 1080);
  }

  function getStageSize() {
    return { w: _stageW, h: _stageH, isPortrait: _stageH > _stageW };
  }

  function setDepthPass(pass) {
    _depthPass = String(pass || "all").trim().toLowerCase() || "all";
    if (document.documentElement) {
      document.documentElement.dataset.kouboDepthPass = _depthPass;
    }
  }

  function getDepthPass() {
    return _depthPass;
  }

  function _setStoryboard(sb) {
    _storyboard = sb && typeof sb === "object" ? sb : { meta: {}, chapters: [], scenes: [] };
  }

  function getStoryboard() {
    return _storyboard;
  }

  function renderLottie(key, animData, localSec, opts) {
    if (global.KouboLottie && typeof global.KouboLottie.renderLottieNode === "function") {
      return global.KouboLottie.renderLottieNode(key, animData, localSec, opts);
    }
    return null;
  }

  const math = {
    clamp,
    lerp,
    invLerp,
    remap,
    smoothstep,
    easeOutCubic,
    easeInCubic,
    easeInOutCubic,
    easeOutQuart,
    easeOutExpo,
    easeOutBack,
    cubicBezier,
    spring,
    stagger,
    stepProgress,
  };

  const helpers = {
    pr: (t, a, b) => invLerp(Number(a || 0), Number(b || 1), Number(t || 0)),
    clamp,
    lerp,
    invLerp,
    remap,
    smoothstep,
    easeOutCubic,
    easeInCubic,
    easeInOutCubic,
    easeOutQuart,
    easeOutExpo,
    easeOutBack,
    cubicBezier,
    spring,
    stagger,
    stepProgress,
  };

  const KouboCanvas = {
    version: "3.0-free-canvas",
    math,
    helpers,
    el,
    svg,
    defineScene,
    hasScene,
    getSceneRenderer,
    listScenes,
    defineBackdrop,
    defineOverlay,
    setFrameRenderer,
    getBackdropRenderer: () => _backdropRenderer,
    getOverlayRenderer: () => _overlayRenderer,
    getFrameRenderer: () => _frameRenderer,
    setStageSize,
    getStageSize,
    setDepthPass,
    getDepthPass,
    getStoryboard,
    _setStoryboard,
    resolveAsset,
    prop,
    getStageVideoFrame,
    getMediaBox,
    getSafeArea,
    getSpeechEnergy,
    getSpeechAt,
    getSceneCues,
    getCueTime,
    evalCue,
    beat,
    lottie: renderLottie,
  };

  global.KouboCanvas = KouboCanvas;

  // 轻量兼容别名（仅用于项目自建组件脚本的注册，不再携带固定主题/模板预设）
  global.KouboStage = {
    registerRenderer: defineScene,
    hasRenderer: hasScene,
    listRenderers: listScenes,
    setDepthPass,
    getDepthPass,
    getStageSize,
    resolveAsset,
    getStageVideoFrame,
    getMediaBox,
    getSafeArea,
    math,
    helpers,
    el,
    svg,
  };
})(window);
