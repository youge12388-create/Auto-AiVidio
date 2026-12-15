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

  // 旧片不强加主题，也不自动画背景。每次返回独立的样式对象。
  function getStyleContract() {
    const style = _storyboard?.meta?.style_contract || {};
    return {
      bg_light: "#fafafa", bg_dark: "#181818", surface: "#fff", surface_dark: "rgba(20,20,20,.8)",
      ink: "#181818", ink_dark: "#fff", muted: "#737373", accent: "#525252",
      radius: 16, shadow: "0 12px 36px rgba(0,0,0,.1)", optical_grain: 0,
      fontFamily: style.font_family || "inherit", ...style,
      serif: style.serif || style.font_serif || 'Georgia, "Songti SC", SimSun, serif',
      paper: style.paper || style.bg_light || "#f6eedc",
      amber: style.amber || "#e9ad53",
      vermilion: style.vermilion || style.accent || "#de4028",
      accent_soft: style.accent_soft ?? `color-mix(in srgb, ${style.accent || "#525252"} 14%, transparent)`,
    };
  }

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

  /* ── 1b. 精工四曲线与字宽自适应（对标 FredTalk kit v4：无过冲落定、绝不乱抖）── */
  function easeSettle(x) {
    return cubicBezier(0.22, 1, 0.36, 1, clamp(x, 0, 1));
  }
  function easeWipe(x) {
    return cubicBezier(0.65, 0, 0.2, 1, clamp(x, 0, 1));
  }
  function easeQuinticInOut(x) {
    const u = clamp(x, 0, 1);
    return u < 0.5 ? 16 * u * u * u * u * u : 1 - Math.pow(-2 * u + 2, 5) / 2;
  }
  function settle(t, delay, dur) {
    const d = Number(delay || 0);
    if (t <= d) return 0;
    return easeSettle(clamp((t - d) / Math.max(0.001, Number(dur || 0.38)), 0, 1));
  }
  function glide(t, delay, dur) {
    const d = Number(delay || 0);
    if (t <= d) return 0;
    const x = clamp((t - d) / Math.max(0.001, Number(dur || 0.44)), 0, 1);
    return x * x * (3 - 2 * x);
  }
  function wipe(t, delay, dur) {
    const d = Number(delay || 0);
    if (t <= d) return 0;
    return easeWipe(clamp((t - d) / Math.max(0.001, Number(dur || 0.50)), 0, 1));
  }
  function cameraEase(t, delay, dur) {
    const d = Number(delay || 0);
    if (t <= d) return 0;
    return easeQuinticInOut(clamp((t - d) / Math.max(0.001, Number(dur || 0.60)), 0, 1));
  }

  function estimateTextWidthEm(text) {
    let w = 0;
    for (const ch of String(text || "")) {
      if (/[\u4e00-\u9fff\u3000-\u303f\uff00-\uffef]/.test(ch)) w += 1.0;
      else if (/\s/.test(ch)) w += 0.32;
      else if (/[A-Z]/.test(ch)) w += 0.66;
      else w += 0.56;
    }
    return Math.max(0.5, w);
  }

  function fitFontSize(text, maxWidthPx, maxPx, minPx) {
    const em = estimateTextWidthEm(text);
    const upper = Number(maxPx || 140);
    const lower = Number(minPx || 32);
    const fitted = Math.floor(Number(maxWidthPx || 1400) / em);
    return clamp(fitted, lower, upper);
  }

  const _PRESET_CONTRACTS = {
    editorial_bw: {
      name: "editorial_bw",
      bg_light: "#FFFFFF",
      bg_dark: "#141519",
      surface: "#FFFFFF",
      surface_dark: "#212123",
      ink: "#19191C",
      ink_dark: "#FFFFFF",
      muted: "#6C6C72",
      muted_dark: "#A3A3AB",
      accent: "#8554E8",
      accent_dark: "#D6BEFF",
      danger: "#EF4444",
      success: "#10B981",
      radius: 24,
      shadow: "0 18px 42px rgba(0,0,0,0.133)",
      shadow_dark: "0 28px 72px rgba(0,0,0,0.52)",
      fontFamily: '"KouboSans", "PingFang SC", sans-serif',
      displayFont: '"KouboDisplay", "KouboSans", sans-serif',
      monoFont: '"KouboMono", monospace',
    },
    midnight_ui: {
      name: "midnight_ui",
      bg_light: "#FFFFFF",
      bg_dark: "#0B101D",
      surface: "#FFFFFF",
      surface_dark: "#131B2E",
      ink: "#111827",
      ink_dark: "#F8FAFC",
      muted: "#64748B",
      muted_dark: "#94A3B8",
      accent: "#F5C451",
      accent_dark: "#F5C451",
      danger: "#EF4444",
      success: "#10B981",
      radius: 22,
      shadow: "0 20px 50px rgba(0,0,0,0.14)",
      shadow_dark: "0 28px 72px rgba(0,0,0,0.55)",
      fontFamily: '"KouboSans", "PingFang SC", sans-serif',
      displayFont: '"KouboSans", sans-serif',
      monoFont: '"KouboMono", monospace',
    },
    swiss_kinetic: {
      name: "swiss_kinetic",
      bg_light: "#F4F3EE",
      bg_dark: "#09090B",
      surface: "#FFFFFF",
      surface_dark: "#18181B",
      ink: "#09090B",
      ink_dark: "#FAFAFA",
      muted: "#52525B",
      muted_dark: "#A1A1AA",
      accent: "#FF4D2E",
      accent_dark: "#E5FF00",
      danger: "#EF4444",
      success: "#22C55E",
      radius: 14,
      shadow: "0 16px 36px rgba(0,0,0,0.16)",
      shadow_dark: "0 24px 64px rgba(0,0,0,0.62)",
      fontFamily: '"KouboSans", "PingFang SC", sans-serif',
      displayFont: '"KouboDisplay", "KouboSans", sans-serif',
      monoFont: '"KouboMono", monospace',
    },
  };

  function getPresetContract(name) {
    const key = String(name || "editorial_bw").trim().toLowerCase();
    return Object.assign({}, _PRESET_CONTRACTS[key] || _PRESET_CONTRACTS.editorial_bw);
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

  function cueRaw(sc, localT, keyOrWord, opts = {}) {
    const at = getCueTime(sc, keyOrWord, opts.fallbackLocalT ?? NaN) - (opts.leadSec ?? 0);
    if (!Number.isFinite(at)) return 0;
    const dur = Math.max(0, opts.dur ?? 0.55);
    if (!dur) return Number(localT >= at);
    const p = (localT - at) / dur + (opts.finishAt ? 1 : 0);
    return Math.round(clamp(p, 0, 1) * 1e12) / 1e12;
  }

  function cueSpan(sc, localT, startWord, endWord, opts = {}) {
    const start = getCueTime(sc, startWord, opts.fallbackLocalT ?? NaN);
    const end = getCueTime(sc, endWord, opts.fallbackEndLocalT ?? NaN);
    if (!(end > start)) return 0;
    return _resolveEase(opts.ease || "linear")(invLerp(start, end, localT));
  }

  // 连续节拍以秒为单位，支持 [1, 2, 1] 或 [{id, dur}, ...]。
  function stagePhase(localT, beats = []) {
    let start = 0;
    for (let index = 0; index < beats.length; index++) {
      const beat = beats[index];
      const dur = Math.max(0, Number(beat?.dur ?? beat?.duration ?? beat) || 0);
      if (localT < start + dur || index === beats.length - 1) {
        const t = clamp(localT - start, 0, dur);
        return { index, localT: t, progress: dur ? t / dur : 1, id: beat?.id ?? index };
      }
      start += dur;
    }
    return { index: -1, localT: 0, progress: 0, id: null };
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

  /* ── 2c. 连续镜头推进、视差层、空间重排与动态排版原语（反 PPT 核心引擎）── */
  const _EASE_BY_NAME = {
    linear: (u) => clamp(u, 0, 1),
    settle: easeSettle,
    glide: (u) => { const x = clamp(u, 0, 1); return x * x * (3 - 2 * x); },
    wipe: easeWipe,
    quintic: easeQuinticInOut,
    camera: easeQuinticInOut,
    easeOutCubic,
    easeInCubic,
    easeInOutCubic,
    easeOutQuart,
    easeOutExpo,
    easeOutBack,
  };

  function _resolveEase(ease) {
    if (typeof ease === "function") return ease;
    if (typeof ease === "string" && _EASE_BY_NAME[ease]) return _EASE_BY_NAME[ease];
    return easeInOutCubic;
  }

  function _normalizeCamStop(raw) {
    const o = raw && typeof raw === "object" ? raw : {};
    const zoom = Number.isFinite(Number(o.zoom)) ? Math.max(0.2, Number(o.zoom)) : 1.0;
    let x = Number.isFinite(Number(o.x)) ? Number(o.x) : 0;
    let y = Number.isFinite(Number(o.y)) ? Number(o.y) : 0;
    // 若提供焦点坐标 focusX/focusY（0..1 归一化或像素），自动计算将焦点推至画面中心的镜头平移
    if (o.focusX != null || o.focusY != null) {
      const fxRaw = o.focusX != null ? Number(o.focusX) : 0.5;
      const fyRaw = o.focusY != null ? Number(o.focusY) : 0.5;
      const fx = Math.abs(fxRaw) <= 1.05 ? fxRaw * _stageW : fxRaw;
      const fy = Math.abs(fyRaw) <= 1.05 ? fyRaw * _stageH : fyRaw;
      x += (_stageW * 0.5 - fx) * zoom;
      y += (_stageH * 0.5 - fy) * zoom;
    }
    return {
      t: Number(o.t || 0),
      x,
      y,
      zoom,
      rotate: Number(o.rotate || 0),
      tiltX: Number(o.tiltX || 0),
      tiltY: Number(o.tiltY || 0),
      perspective: Number(o.perspective || 1400),
      ease: o.ease || "easeInOutCubic",
    };
  }

  /**
   * 多关键帧确定性镜头轨道（支持推进、拉远、平摇、页面漫游与 2.5D 透视偏转）
   */
  function evalCamera(stops, localT) {
    const arr = Array.isArray(stops) && stops.length
      ? stops.map(_normalizeCamStop).sort((a, b) => a.t - b.t)
      : [_normalizeCamStop({ t: 0 })];
    const t = Number(localT || 0);
    let a = arr[0];
    let b = arr[arr.length - 1];
    if (t <= arr[0].t) {
      b = arr[0];
    } else if (t >= arr[arr.length - 1].t) {
      a = arr[arr.length - 1];
    } else {
      for (let i = 0; i < arr.length - 1; i++) {
        if (t >= arr[i].t && t <= arr[i + 1].t) {
          a = arr[i];
          b = arr[i + 1];
          break;
        }
      }
    }
    const dt = b.t - a.t;
    const rawU = dt > 1e-6 ? clamp((t - a.t) / dt, 0, 1) : 1;
    const u = _resolveEase(b.ease)(rawU);
    const x = lerp(a.x, b.x, u);
    const y = lerp(a.y, b.y, u);
    const zoom = lerp(a.zoom, b.zoom, u);
    const rotate = lerp(a.rotate, b.rotate, u);
    const tiltX = lerp(a.tiltX, b.tiltX, u);
    const tiltY = lerp(a.tiltY, b.tiltY, u);
    const perspective = lerp(a.perspective, b.perspective, u);
    const parts = [];
    if (Math.abs(tiltX) > 1e-3 || Math.abs(tiltY) > 1e-3) {
      parts.push(`perspective(${perspective.toFixed(0)}px)`);
    }
    parts.push(`translate3d(${x.toFixed(2)}px, ${y.toFixed(2)}px, 0)`);
    parts.push(`scale(${zoom.toFixed(4)})`);
    if (Math.abs(rotate) > 1e-3) parts.push(`rotate(${rotate.toFixed(3)}deg)`);
    if (Math.abs(tiltX) > 1e-3) parts.push(`rotateX(${tiltX.toFixed(3)}deg)`);
    if (Math.abs(tiltY) > 1e-3) parts.push(`rotateY(${tiltY.toFixed(3)}deg)`);
    const transform = parts.join(" ");
    return {
      x,
      y,
      zoom,
      rotate,
      tiltX,
      tiltY,
      perspective,
      transform,
      style: {
        position: "absolute",
        inset: "0",
        transformOrigin: "50% 50%",
        transform,
      },
    };
  }

  /**
   * 镜头容器：直接包裹子节点并应用多关键帧镜头轨道
   */
  function cameraFrame(camOrStops, attrsOrT, ...rest) {
    let cam = camOrStops;
    let attrs = {};
    let children = rest;
    if (Array.isArray(camOrStops)) {
      cam = evalCamera(camOrStops, Number(attrsOrT || 0));
      if (rest.length && rest[0] && typeof rest[0] === "object" && !(rest[0] instanceof Node) && !Array.isArray(rest[0])) {
        attrs = rest[0];
        children = rest.slice(1);
      }
    } else if (attrsOrT && typeof attrsOrT === "object" && !(attrsOrT instanceof Node) && !Array.isArray(attrsOrT)) {
      attrs = attrsOrT;
    } else if (attrsOrT != null) {
      children = [attrsOrT, ...rest];
    }
    const mergedStyle = Object.assign({}, cam && cam.style ? cam.style : { position: "absolute", inset: "0" }, attrs.style || {});
    return el("div", Object.assign({}, attrs, { style: mergedStyle }), ...children);
  }

  /**
   * 多速层间视差容器：depth < 1 为远景慢移层，depth = 1 为主体层，depth > 1 为前景快移层
   */
  function parallaxLayer(depth, camState, attrs, ...children) {
    const d = Number.isFinite(Number(depth)) ? Number(depth) : 1.0;
    const cam = camState && typeof camState === "object" ? camState : { x: 0, y: 0, zoom: 1 };
    const delta = d - 1.0;
    const dx = delta * Number(cam.x || 0) * 0.55;
    const dy = delta * Number(cam.y || 0) * 0.55;
    const sc = 1.0 + delta * (Number(cam.zoom || 1) - 1.0) * 0.35;
    const a = attrs && typeof attrs === "object" && !(attrs instanceof Node) ? attrs : {};
    const kids = attrs instanceof Node || typeof attrs === "string" ? [attrs, ...children] : children;
    const baseStyle = {
      position: "absolute",
      inset: "0",
      transformOrigin: "50% 50%",
      transform: `translate3d(${dx.toFixed(2)}px, ${dy.toFixed(2)}px, 0) scale(${sc.toFixed(4)})`,
    };
    return el("div", Object.assign({}, a, { style: Object.assign(baseStyle, a.style || {}) }), ...kids);
  }

  /**
   * 舞台内空间重排（如 V13 开场：主主体平滑左移缩小让位，右侧滑入新证据卡片，避免生硬切 PPT）
   */
  function reflowSplit(progress, opts) {
    const o = opts || {};
    const k = clamp(Number(progress || 0), 0, 1);
    const eased = _resolveEase(o.ease || "easeOutCubic")(k);
    const shiftX = Number.isFinite(Number(o.shiftX)) ? Number(o.shiftX) : -24;
    const shiftY = Number.isFinite(Number(o.shiftY)) ? Number(o.shiftY) : 0;
    const heroScale = Number.isFinite(Number(o.heroScale)) ? Number(o.heroScale) : 0.78;
    const incomingFromX = Number.isFinite(Number(o.incomingFromX)) ? Number(o.incomingFromX) : 140;
    const incomingScaleFrom = Number.isFinite(Number(o.incomingScaleFrom)) ? Number(o.incomingScaleFrom) : 0.94;
    return {
      k: eased,
      heroStyle: {
        transformOrigin: "50% 50%",
        transform: `translate3d(${(shiftX * eased).toFixed(2)}%, ${(shiftY * eased).toFixed(2)}%, 0) scale(${lerp(1.0, heroScale, eased).toFixed(4)})`,
      },
      incomingStyle: {
        opacity: clamp(eased * 1.15, 0, 1).toFixed(3),
        transformOrigin: "50% 50%",
        transform: `translate3d(${((1 - eased) * incomingFromX).toFixed(2)}px, 0, 0) scale(${lerp(incomingScaleFrom, 1.0, eased).toFixed(4)})`,
      },
    };
  }

  /**
   * 30fps 实测盖章砸落动态字（Stamp-Drop Spring：高位放大砸入 + 阻尼过冲 + 关键词撞色与语素气口）
   */
  function stampText(tokens, localT, opts) {
    const o = opts || {};
    const items = Array.isArray(tokens) ? tokens : [tokens];
    const startAt = Number(o.startAt != null ? o.startAt : 0);
    const staggerSec = Number(o.staggerSec != null ? o.staggerSec : 0.085);
    const dropPx = Number(o.dropPx != null ? o.dropPx : 96);
    const startScale = Number(o.startScale != null ? o.startScale : 1.28);
    const accentScale = Number(o.accentScale != null ? o.accentScale : 1.14);
    const accentColor = o.accentColor || "#D6C2FF";
    const baseColor = o.color || "inherit";
    const gap = o.gap != null ? (typeof o.gap === "number" ? `${o.gap}px` : String(o.gap)) : "0.14em";
    const containerStyle = Object.assign({
      display: "inline-flex",
      flexWrap: "wrap",
      alignItems: "baseline",
      justifyContent: "center",
      gap,
      fontSize: o.fontSize != null ? (typeof o.fontSize === "number" ? `${o.fontSize}px` : String(o.fontSize)) : undefined,
      fontWeight: o.fontWeight != null ? String(o.fontWeight) : "800",
      lineHeight: o.lineHeight != null ? String(o.lineHeight) : "1.12",
      color: baseColor,
    }, o.style || {});

    let cursorT = startAt;
    const nodes = [];
    for (let i = 0; i < items.length; i++) {
      const raw = items[i];
      const tok = (raw && typeof raw === "object") ? raw : { text: String(raw == null ? "" : raw) };
      if (tok.pauseBefore) cursorT += Number(tok.pauseBefore);
      const tokenT = tok.at != null ? Number(tok.at) : cursorT;
      cursorT = tokenT + (tok.stepAfter != null ? Number(tok.stepAfter) : staggerSec);

      let sp;
      let op;
      if (o.progressOverride != null) {
        sp = clamp(Number(o.progressOverride), 0, 1.2);
        op = clamp(Number(o.progressOverride) * 1.4, 0, 1);
      } else {
        const dt = Number(localT || 0) - tokenT;
        if (dt <= 0) {
          sp = 0;
          op = 0;
        } else {
          sp = spring(dt, { stiffness: Number(o.stiffness || 280), damping: Number(o.damping || 16), mass: Number(o.mass || 0.85) });
          op = clamp(dt / 0.08, 0, 1);
        }
      }
      const isAcc = Boolean(tok.accent);
      const targetScale = Number(tok.scale != null ? tok.scale : (isAcc ? accentScale : 1.0));
      const curScale = lerp(startScale * targetScale, targetScale, sp);
      const curY = (1 - sp) * -dropPx;
      // 防止放大的关键词/数字与相邻字元发生视觉重叠，自动补水平呼吸留白
      const extraPadEm = targetScale > 1.0 ? ((targetScale - 1.0) * 0.42).toFixed(3) + "em" : "0";
      nodes.push(el("span", {
        className: isAcc ? "koubo-stamp-token is-accent" : "koubo-stamp-token",
        style: {
          display: "inline-block",
          marginLeft: extraPadEm,
          marginRight: extraPadEm,
          opacity: op.toFixed(3),
          color: tok.color || (isAcc ? accentColor : undefined),
          fontSize: tok.fontSize != null ? (typeof tok.fontSize === "number" ? `${tok.fontSize}px` : String(tok.fontSize)) : undefined,
          transformOrigin: "50% 65%",
          transform: `translate3d(0, ${curY.toFixed(2)}px, 0) scale(${curScale.toFixed(4)})`,
        },
      }, String(tok.text || "")));
    }
    return el("div", { className: o.className || "koubo-stamp-text", style: containerStyle }, ...nodes);
  }

  /**
   * 滚停数字默认接 cueRaw；若传入已缓动的 cue，须设 alreadyEased: true。
   */
  function rollingNumber(fromVal, toVal, progress, opts) {
    const o = opts || {};
    const rawP = clamp(Number(progress || 0), 0, 1);
    const eased = o.alreadyEased ? rawP : _resolveEase(o.ease || "easeOutCubic")(rawP);
    const val = lerp(Number(fromVal || 0), Number(toVal || 0), eased);
    const decimals = Math.max(0, Number(o.decimals || 0));
    const fixed = decimals > 0 ? val.toFixed(decimals) : String(Math.round(val));
    let formatted = fixed;
    if (o.comma !== false) {
      const parts = fixed.split(".");
      parts[0] = parts[0].replace(/\B(?=(\d{3})+(?!\d))/g, ",");
      formatted = parts.join(".");
    }
    const text = `${o.prefix || ""}${formatted}${o.suffix || ""}`;
    if (o.asString) return text;
    const settlePulse = rawP > 0.86 ? 1 + Math.sin(clamp((rawP - 0.86) / 0.14, 0, 1) * Math.PI) * Number(o.settlePop || 0.05) : 1;
    return el("span", {
      className: o.className || "koubo-rolling-number",
      style: Object.assign({
        display: "inline-block",
        fontVariantNumeric: "tabular-nums",
        transform: `scale(${settlePulse.toFixed(4)})`,
      }, o.style || {}),
    }, text);
  }

  /**
   * 声画联动动态字幕/重点词高亮（直接读 ctx.speech.words，随人声实时缩放提亮当前出口词与数字）
   */
  function kineticSubtitle(ctx, opts) {
    const o = opts || {};
    const words = (ctx && ctx.speech && Array.isArray(ctx.speech.words)) ? ctx.speech.words : [];
    const t = Number(ctx && ctx.t != null ? ctx.t : 0);
    const emphSet = new Set((Array.isArray(o.emphasisWords) ? o.emphasisWords : []).map((w) => _normCueKey(w)));
    const accentColor = o.accentColor || "#FACC15";
    const activeScale = Number(o.activeScale != null ? o.activeScale : 1.18);
    const emphScale = Number(o.emphasisScale != null ? o.emphasisScale : 1.24);
    const autoNumbers = o.autoNumbers !== false;
    const baseColor = o.color || "#F8FAFC";
    const dimmedColor = o.dimmedColor || "rgba(248,250,252,0.52)";
    const children = [];

    for (let i = 0; i < words.length; i++) {
      const w = words[i];
      const ws = Number(w.s || 0);
      const we = Number(w.e || ws + 0.2);
      const txt = String(w.w || "");
      const nk = _normCueKey(txt);
      const isSpoken = t >= ws - 0.02;
      const isCurrent = t >= ws - 0.02 && t <= we + 0.08;
      const isEmph = emphSet.has(nk) || (autoNumbers && /\d/.test(txt));
      const dt = t - ws;
      const pop = dt > 0 ? spring(dt, { stiffness: 320, damping: 18, mass: 0.75 }) : 0;
      let sc = 1.0;
      if (isCurrent) {
        sc = lerp(1.0, isEmph ? emphScale : activeScale, clamp(pop, 0, 1.15));
      } else if (isSpoken && isEmph) {
        sc = lerp(1.0, Math.min(emphScale, 1.14), clamp(pop, 0, 1));
      }
      const col = isCurrent || (isSpoken && isEmph) ? accentColor : (isSpoken ? baseColor : dimmedColor);
      children.push(el("span", {
        className: `koubo-ks-word${isCurrent ? " is-active" : ""}${isEmph ? " is-emph" : ""}`,
        style: {
          display: "inline-block",
          color: col,
          fontWeight: (isCurrent || isEmph) ? "900" : "700",
          transformOrigin: "50% 70%",
          transform: `scale(${sc.toFixed(4)})`,
          marginRight: o.wordGap || "0.06em",
        },
      }, txt));
    }

    return el("div", {
      className: o.className || "koubo-kinetic-subtitle",
      style: Object.assign({
        display: "inline-flex",
        flexWrap: "wrap",
        alignItems: "baseline",
        justifyContent: "center",
        fontSize: o.fontSize != null ? (typeof o.fontSize === "number" ? `${o.fontSize}px` : String(o.fontSize)) : "52px",
        lineHeight: "1.28",
      }, o.style || {}),
    }, ...children);
  }

  /**
   * 对话流上推退暗组件（如 V08 开场：新句在中心打出，历史句自动平滑上移降透明度形成视觉记忆链）
   */
  function dialogueStream(lines, localT, opts) {
    const o = opts || {};
    const list = Array.isArray(lines) ? lines : [];
    const t = Number(localT || 0);
    const stepY = Number(o.stepY != null ? o.stepY : 78);
    const dimOpacity = Number(o.dimOpacity != null ? o.dimOpacity : 0.28);
    const dimScale = Number(o.dimScale != null ? o.dimScale : 0.86);
    const cursorColor = o.cursorColor || "#E86A42";
    const accentColor = o.accentColor || "#E86A42";

    let activeIdx = -1;
    for (let i = 0; i < list.length; i++) {
      if (t >= Number(list[i].at || 0)) activeIdx = i;
    }
    const items = [];
    for (let i = 0; i <= activeIdx; i++) {
      const ln = list[i];
      const dt = Math.max(0, t - Number(ln.at || 0));
      const dur = Math.max(0.15, Number(ln.dur || 0.7));
      const text = String(ln.text || "");
      const charCount = i < activeIdx ? text.length : Math.max(1, Math.min(text.length, Math.floor(clamp(dt / dur, 0, 1) * text.length) + 1));
      const shown = text.slice(0, charCount);
      const age = activeIdx - i;
      const shiftProg = age === 0 ? 0 : easeOutCubic(clamp((t - Number(list[activeIdx].at || 0)) / 0.28, 0, 1));
      const visualAge = age === 0 ? 0 : (age - 1) + shiftProg;
      const y = -visualAge * stepY;
      const op = age === 0 ? 1.0 : lerp(1.0, Math.max(0.08, dimOpacity / Math.max(1, age * 0.7)), shiftProg);
      const sc = age === 0 ? 1.0 : lerp(1.0, dimScale, shiftProg);
      const acc = String(ln.accentWord || "");
      let contentNodes;
      if (acc && shown.includes(acc)) {
        const idxA = shown.indexOf(acc);
        contentNodes = [
          shown.slice(0, idxA),
          el("span", { style: { color: ln.accentColor || accentColor, fontWeight: "800" } }, acc),
          shown.slice(idxA + acc.length),
        ];
      } else {
        contentNodes = [shown];
      }
      if (i === activeIdx && o.showCursor !== false) {
        contentNodes.push(el("span", {
          style: {
            display: "inline-block",
            width: "0.45em",
            height: "0.95em",
            marginLeft: "6px",
            verticalAlign: "-0.12em",
            background: cursorColor,
            opacity: (Math.floor(t * 4) % 2 === 0 || charCount < text.length) ? "1" : "0.25",
          },
        }));
      }
      items.push(el("div", {
        className: `koubo-dialogue-line${age === 0 ? " is-active" : " is-past"}`,
        style: {
          position: "absolute",
          left: "0",
          right: "0",
          top: "50%",
          textAlign: "center",
          opacity: op.toFixed(3),
          transform: `translate3d(0, calc(-50% + ${y.toFixed(1)}px), 0) scale(${sc.toFixed(4)})`,
          whiteSpace: "nowrap",
        },
      }, ...contentNodes));
    }
    return el("div", {
      className: o.className || "koubo-dialogue-stream",
      style: Object.assign({
        position: "relative",
        width: "100%",
        height: o.height || "320px",
        fontSize: o.fontSize != null ? (typeof o.fontSize === "number" ? `${o.fontSize}px` : String(o.fontSize)) : "48px",
        fontWeight: "700",
        color: o.color || "#F4F4F5",
      }, o.style || {}),
    }, ...items);
  }

  /**
   * 跨幕常驻进度锚点条（如 V13 顶部 4 步累计账单条 / V09 任务清单进度，制造持续未闭合悬念）
   */
  function progressRail(steps, activeIndex, opts) {
    const o = opts || {};
    const list = Array.isArray(steps) ? steps : [];
    const active = Number(activeIndex != null ? activeIndex : 0);
    const activeBg = o.activeBg || "#18181B";
    const activeColor = o.activeColor || "#FFFFFF";
    const idleBg = o.idleBg || "rgba(148,163,184,0.16)";
    const idleColor = o.idleColor || "rgba(148,163,184,0.85)";
    const accentColor = o.accentColor || "#A78BFA";
    const pills = list.map((st, idx) => {
      const obj = (st && typeof st === "object") ? st : { label: String(st || "") };
      const isDone = idx < active;
      const isCur = idx === active;
      const num = obj.num || String(idx + 1).padStart(2, "0");
      return el("div", {
        className: `koubo-rail-step${isCur ? " is-active" : (isDone ? " is-done" : "")}`,
        style: {
          display: "inline-flex",
          alignItems: "center",
          gap: "8px",
          padding: "7px 14px",
          borderRadius: "999px",
          fontSize: o.fontSize || "18px",
          fontWeight: isCur ? "800" : "600",
          background: isCur ? activeBg : idleBg,
          color: isCur ? activeColor : idleColor,
          border: isCur ? `1px solid ${accentColor}` : "1px solid transparent",
        },
      },
        el("span", { style: { color: (isCur || isDone) ? accentColor : idleColor, fontWeight: "800" } }, isDone ? "✓" : num),
        el("span", null, String(obj.label || "")),
        obj.value != null ? el("span", { style: { color: isCur ? accentColor : idleColor, fontVariantNumeric: "tabular-nums" } }, String(obj.value)) : null,
      );
    });
    if (o.totalLabel != null) {
      pills.push(el("div", {
        className: "koubo-rail-total",
        style: {
          marginLeft: "8px",
          padding: "7px 16px",
          borderRadius: "999px",
          fontSize: o.fontSize || "18px",
          fontWeight: "900",
          color: accentColor,
          background: activeBg,
          fontVariantNumeric: "tabular-nums",
        },
      }, String(o.totalLabel)));
    }
    return el("div", {
      className: o.className || "koubo-progress-rail",
      style: Object.assign({
        display: "inline-flex",
        alignItems: "center",
        flexWrap: "wrap",
        gap: "10px",
      }, o.style || {}),
    }, ...pills);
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

  // 画面原语只消费当前帧。style 覆盖根节点 CSS，contract 用于局部改写审美决定表。
  const unit = p => clamp(Number(p) || 0, 0, 1);
  const px = v => typeof v === "number" ? v + "px" : v;
  const box = (style, ...children) => el("div", { style }, ...children);
  const fill = { position: "absolute", inset: 0 };
  const center = { display: "grid", placeItems: "center" };
  function theme(o) {
    return { ...getStyleContract(), ...o.contract };
  }
  function surface(o, s, css, ...children) {
    return box({ position: "relative", boxSizing: "border-box", fontFamily: o.fontFamily || s.fontFamily,
      color: s.ink, ...css, ...o.style }, ...children);
  }
  function cardContent(item) {
    if (typeof item !== "object" || item == null || item.nodeType) return item;
    if (item.content != null) return item.content;
    return [
      item.src && el("img", { src: resolveAsset(item.src), style: {
        ...fill, width: "100%", height: "100%", objectFit: item.fit || "cover" } }),
      box({ position: "relative", ...item.textStyle }, item.label ?? item.title ?? item.value),
    ];
  }

  function opticalTiltStage(o = {}, ...children) {
    const s = theme(o);
    const band = o.focusBand ?? [0.28, 0.72];
    const lo = unit(Array.isArray(band) ? band[0] : (1 - band) / 2) * 100;
    const hi = unit(Array.isArray(band) ? band[1] : (1 + band) / 2) * 100;
    const grain = unit(o.grainOpacity ?? s.optical_grain);
    const noise = '<svg xmlns="http://www.w3.org/2000/svg" width="160" height="160"><filter id="n"><feTurbulence type="fractalNoise" baseFrequency=".78" numOctaves="3" seed="17"/></filter><rect width="100%" height="100%" filter="url(#n)"/></svg>';
    return surface(o, s, {
      width: "100%", height: "100%", transformOrigin: o.origin || "center",
      transform: `perspective(${px(o.perspective ?? 1400)}) rotateX(${o.tiltX ?? 0}deg) rotateY(${o.tiltY ?? 0}deg)`,
    }, children,
    o.dofBlurPx > 0 && box({ ...fill, pointerEvents: "none", backdropFilter: `blur(${o.dofBlurPx}px)`,
      maskImage: `linear-gradient(black,transparent ${lo}%,transparent ${hi}%,black)` }),
    grain > 0 && box({ ...fill, pointerEvents: "none", opacity: grain,
      background: `url("data:image/svg+xml,${encodeURIComponent(noise)}") repeat`, mixBlendMode: o.grainBlend || "multiply" }));
  }

  /**
   * 多关键帧 3D 虚拟摄影机轨迹采样器（100% 确定性）
   * keyframes: [{ t, x, y, z, zoom, rotX, rotY, rotZ, perspective, focusY, focusBand, focusAngle, dofPx, ease }]
   */
  function sampleCameraTrack(keyframes, t) {
    const kfs = Array.isArray(keyframes) ? keyframes.slice().sort((a, b) => Number(a.t || 0) - Number(b.t || 0)) : [];
    const base = {
      x: 0, y: 0, z: 0, zoom: 1,
      rotX: 0, rotY: 0, rotZ: 0,
      perspective: 820,
      focusY: 0.5, focusBand: 0.24, focusAngle: 0, dofPx: 16,
      vx: 0, vy: 0,
    };
    if (!kfs.length) return base;
    const tt = Number(t || 0);
    const mergePose = (kf) => Object.assign({}, base, kf || {});
    if (tt <= Number(kfs[0].t || 0)) return mergePose(kfs[0]);
    if (tt >= Number(kfs[kfs.length - 1].t || 0)) return mergePose(kfs[kfs.length - 1]);
    let idx = 0;
    for (let i = 0; i < kfs.length - 1; i++) {
      if (tt >= Number(kfs[i].t || 0) && tt <= Number(kfs[i + 1].t || 0)) { idx = i; break; }
    }
    const a = mergePose(kfs[idx]);
    const b = mergePose(kfs[idx + 1]);
    const dt = Math.max(1e-4, Number(b.t || 0) - Number(a.t || 0));
    const u = clamp((tt - Number(a.t || 0)) / dt, 0, 1);
    const eFn = _resolveEase(b.ease || a.ease || "easeInOutCubic");
    const k = eFn(u);
    const numKeys = ["x", "y", "z", "zoom", "rotX", "rotY", "rotZ", "perspective", "focusY", "focusBand", "focusAngle", "dofPx"];
    const out = Object.assign({}, base);
    for (const nk of numKeys) out[nk] = lerp(Number(a[nk]), Number(b[nk]), k);
    // 瞬时速度估算（用于甩镜动态模糊）
    const eps = 0.016;
    const kNext = eFn(clamp((tt + eps - Number(a.t || 0)) / dt, 0, 1));
    out.vx = ((Number(b.x) - Number(a.x)) * (kNext - k)) / eps;
    out.vy = ((Number(b.y) - Number(a.y)) * (kNext - k)) / eps;
    return out;
  }

  /**
   * 电影级 3D 光学微距摄影机舞台：
   * - 超画幅真实物理平面（纸张/亮屏显示器/暗房显示器/裸空间）置于暗房影棚空间，大倾角时自然露出真实物理边缘/边框
   * - 支持子元素 preserve-3d + translateZ 真实立体视差与投射阴影
   * - 屏幕空间 4 层渐进移轴浅景深虚化（零断层鬼影）+ 影棚顶光/暗角/反光/胶片微粒
   */
  function cinemaCameraRig(o = {}, ...worldChildren) {
    const s = theme(o);
    const cam = o.cam || {};
    const persp = Number(o.perspective ?? cam.perspective ?? 820);
    const camX = Number(o.x ?? cam.x ?? 0);
    const camY = Number(o.y ?? cam.y ?? 0);
    const camZ = Number(o.z ?? cam.z ?? 0);
    const zoom = Number(o.zoom ?? cam.zoom ?? 1.0);
    const rotX = Number(o.rotX ?? o.tiltX ?? cam.rotX ?? 0);
    const rotY = Number(o.rotY ?? o.tiltY ?? cam.rotY ?? 0);
    const rotZ = Number(o.rotZ ?? o.rollZ ?? cam.rotZ ?? 0);
    const worldW = Number(o.worldW ?? 1440);
    const worldH = Number(o.worldH ?? 1920);
    const surfaceKind = String(o.surfaceKind || "bare");
    const dofPx = Math.max(0, Number(o.dofPx ?? cam.dofPx ?? 16));
    const focusY = clamp(Number(o.focusY ?? cam.focusY ?? 0.50), 0.05, 0.95);
    const focusBand = clamp(Number(o.focusBand ?? cam.focusBand ?? 0.24), 0.04, 0.85);
    const focusAngle = Number(o.focusAngle ?? cam.focusAngle ?? 0);
    const vignette = clamp(Number(o.vignette ?? 0.46), 0, 0.92);
    const glare = clamp(Number(o.glare ?? (surfaceKind.includes("monitor") ? 0.16 : 0.0)), 0, 0.65);
    const grain = unit(o.grainOpacity ?? 0.062);
    const mBlur = Math.max(0, Number(o.motionBlurPx ?? 0));

    // 物理平面外观
    let worldStyle = {
      position: "absolute",
      left: "50%",
      top: "50%",
      width: `${worldW}px`,
      height: `${worldH}px`,
      marginLeft: `${-worldW / 2}px`,
      marginTop: `${-worldH / 2}px`,
      transformStyle: "preserve-3d",
      boxSizing: "border-box",
    };
    if (surfaceKind === "paper") {
      Object.assign(worldStyle, {
        background: o.worldBg || "linear-gradient(108deg, #e7e3da 0%, #f3f0e8 36%, #f0ece3 70%, #e1dcd1 100%)",
        borderRadius: "4px",
        boxShadow: "0 46px 130px rgba(0,0,0,0.88), 0 8px 28px rgba(0,0,0,0.55), inset 0 0 0 1px rgba(255,255,255,0.65)",
      });
    } else if (surfaceKind === "monitor") {
      Object.assign(worldStyle, {
        background: o.worldBg || "linear-gradient(155deg, #f6f5f1 0%, #efeee9 58%, #e4e2dc 100%)",
        borderRadius: "28px",
        border: "18px solid #161619",
        boxShadow: "0 54px 140px rgba(0,0,0,0.92), 0 0 0 2px rgba(255,255,255,0.12), 0 0 85px rgba(255,248,235,0.14)",
      });
    } else if (surfaceKind === "dark_monitor") {
      Object.assign(worldStyle, {
        background: o.worldBg || "linear-gradient(155deg, #17171a 0%, #0f0f12 62%, #0a0a0d 100%)",
        borderRadius: "28px",
        border: "18px solid #1c1d21",
        boxShadow: "0 54px 140px rgba(0,0,0,0.95), 0 0 0 2px rgba(255,255,255,0.10), 0 0 95px rgba(120,160,255,0.08)",
      });
    } else {
      Object.assign(worldStyle, {
        background: o.worldBg || "transparent",
      });
    }
    if (o.worldStyle) Object.assign(worldStyle, o.worldStyle);

    // 物理平面内嵌的细微 LCD 像素纹 / 纸面顶光
    const surfaceExtras = [];
    if (surfaceKind === "monitor" || surfaceKind === "dark_monitor") {
      surfaceExtras.push(box({
        ...fill, pointerEvents: "none", borderRadius: "inherit",
        backgroundImage: "repeating-linear-gradient(0deg, rgba(0,0,0,0.03) 0px, rgba(0,0,0,0.03) 1px, transparent 1px, transparent 3px)",
        opacity: surfaceKind === "monitor" ? 0.55 : 0.45,
      }));
    }
    if (glare > 0) {
      surfaceExtras.push(box({
        ...fill, pointerEvents: "none", borderRadius: "inherit",
        background: `linear-gradient(125deg, rgba(255,255,255,${(glare * 0.85).toFixed(3)}) 0%, rgba(255,255,255,${(glare * 0.22).toFixed(3)}) 24%, transparent 52%, rgba(255,255,255,${(glare * 0.14).toFixed(3)}) 100%)`,
      }));
    }

    const worldNode = box(worldStyle, ...worldChildren, ...surfaceExtras);

    const camContainer = box({
      ...fill,
      transformStyle: "preserve-3d",
      perspective: `${persp.toFixed(1)}px`,
      perspectiveOrigin: `${Number(o.perspX ?? 50).toFixed(1)}% ${Number(o.perspY ?? 50).toFixed(1)}%`,
      filter: mBlur > 0.2 ? `blur(${mBlur.toFixed(2)}px)` : undefined,
    },
      box({
        ...fill,
        transformStyle: "preserve-3d",
        transformOrigin: "50% 50%",
        transform: `translate3d(${camX.toFixed(2)}px, ${camY.toFixed(2)}px, ${camZ.toFixed(2)}px) scale(${zoom.toFixed(4)}) rotateX(${rotX.toFixed(3)}deg) rotateY(${rotY.toFixed(3)}deg) rotateZ(${rotZ.toFixed(3)}deg)`,
      }, worldNode)
    );

    // 屏幕空间 4 层渐进移轴浅景深虚化（随 focusAngle 贴合倾斜焦平面）
    const dofLayers = [];
    if (dofPx > 0.3) {
      const half = focusBand * 0.5;
      const tiers = [
        { b: Math.max(1.8, dofPx * 0.16), pad: 0.00, feather: 0.13 },
        { b: Math.max(4.0, dofPx * 0.38), pad: 0.08, feather: 0.18 },
        { b: Math.max(8.0, dofPx * 0.70), pad: 0.18, feather: 0.20 },
        { b: dofPx,                       pad: 0.30, feather: 0.22 },
      ];
      for (const tr of tiers) {
        const topFull = clamp((focusY - half - tr.pad - tr.feather) * 100, -10, 100);
        const topClear = clamp((focusY - half - tr.pad) * 100, 0, 100);
        const botClear = clamp((focusY + half + tr.pad) * 100, 0, 100);
        const botFull = clamp((focusY + half + tr.pad + tr.feather) * 100, 0, 110);
        const grad = `linear-gradient(180deg, rgba(0,0,0,1) ${topFull.toFixed(1)}%, rgba(0,0,0,0) ${topClear.toFixed(1)}%, rgba(0,0,0,0) ${botClear.toFixed(1)}%, rgba(0,0,0,1) ${botFull.toFixed(1)}%)`;
        dofLayers.push(box({
          position: "absolute",
          left: "-22%", top: "-22%", width: "144%", height: "144%",
          pointerEvents: "none",
          transform: `rotate(${focusAngle.toFixed(2)}deg)`,
          backdropFilter: `blur(${tr.b.toFixed(2)}px)`,
          WebkitBackdropFilter: `blur(${tr.b.toFixed(2)}px)`,
          maskImage: grad,
          WebkitMaskImage: grad,
        }));
      }
    }

    // 影棚光学暗角与顶光层次
    const lampLayer = o.studioLight !== false && box({
      ...fill, pointerEvents: "none",
      background: `radial-gradient(ellipse 78% 66% at 50% ${(focusY * 100).toFixed(1)}%, rgba(255,250,240,${(o.lampStrength ?? 0.07).toFixed(3)}) 0%, transparent 56%, rgba(8,7,6,${vignette.toFixed(3)}) 100%)`,
    });

    const noiseSvg = '<svg xmlns="http://www.w3.org/2000/svg" width="180" height="180"><filter id="g"><feTurbulence type="fractalNoise" baseFrequency=".82" numOctaves="3" seed="29"/></filter><rect width="100%" height="100%" filter="url(#g)"/></svg>';
    const grainLayer = grain > 0 && box({
      ...fill, pointerEvents: "none", opacity: grain,
      background: `url("data:image/svg+xml,${encodeURIComponent(noiseSvg)}") repeat`,
      mixBlendMode: o.grainBlend || "overlay",
    });

    const rootNode = surface(o, s, {
      position: "absolute",
      inset: 0,
      overflow: "hidden",
      background: o.studioBg || "radial-gradient(ellipse 92% 84% at 50% 48%, #1d1a17 0%, #090807 100%)",
    }, camContainer, ...dofLayers, lampLayer, grainLayer, o.screenOverlay || null);
    if (rootNode && rootNode.dataset) rootNode.dataset.kouboOwnsCamera = "1";
    return rootNode;
  }

  /**
   * 极速匹配剪辑快闪蒙太奇原语（0.20s–0.40s/镜，锁定视觉锚点并自带微推镜/快门闪切）
   * shots: [{ dur, microZoom, microPanX, microPanY, rotZ, render(sCtx) }]
   */
  function flashMontage(shots, localT, o = {}) {
    const list = Array.isArray(shots) ? shots : [];
    if (!list.length) return box({ ...fill });
    const defaultDur = Math.max(0.06, Number(o.shotDur ?? 0.26));
    let acc = 0;
    let activeIdx = list.length - 1;
    let shotT = 0;
    let shotDur = defaultDur;
    const t = Math.max(0, Number(localT || 0));
    for (let i = 0; i < list.length; i++) {
      const d = Math.max(0.05, Number(list[i]?.dur ?? defaultDur));
      if (t < acc + d || i === list.length - 1) {
        activeIdx = i;
        shotT = clamp(t - acc, 0, d);
        shotDur = d;
        break;
      }
      acc += d;
    }
    const shot = list[activeIdx];
    const shotP = clamp(shotT / shotDur, 0, 1);
    const zStart = Number(shot?.zoomFrom ?? o.zoomFrom ?? 1.0);
    const zEnd = Number(shot?.zoomTo ?? o.zoomTo ?? 1.055);
    const sc = lerp(zStart, zEnd, shotP);
    const pxShift = lerp(Number(shot?.panFromX ?? 0), Number(shot?.panToX ?? 0), shotP);
    const pyShift = lerp(Number(shot?.panFromY ?? 0), Number(shot?.panToY ?? 0), shotP);
    const rot = lerp(Number(shot?.rotFrom ?? 0), Number(shot?.rotTo ?? 0), shotP);
    const shutterPop = (o.shutterFlash !== false && shotT < 0.045) ? (1 + (1 - shotT / 0.045) * 0.08) : 1.0;

    const content = typeof shot?.render === "function"
      ? shot.render({ idx: activeIdx, shotT, shotDur, shotP, total: list.length })
      : (shot?.node || null);

    return box({
      ...fill,
      overflow: "hidden",
      background: "#08080a",
    },
      box({
        ...fill,
        transformOrigin: "50% 50%",
        transform: `translate3d(${pxShift.toFixed(1)}px, ${pyShift.toFixed(1)}px, 0) scale(${sc.toFixed(4)}) rotate(${rot.toFixed(2)}deg)`,
        filter: shutterPop > 1.005 ? `brightness(${shutterPop.toFixed(3)})` : undefined,
      }, content)
    );
  }

  function spotlightDeck(items, activeIndexOrMix, o = {}) {
    const s = theme(o);
    const mix = clamp(Number(activeIndexOrMix ?? o.activeMix) || 0, 0, Math.max(0, items.length - 1));
    return surface(o, s, { display: "flex", gap: px(o.gap ?? 24), height: "100%",
      flexDirection: o.direction || "row" }, items.map((item, i) => {
      const k = smoothstep(0, 1, 1 - Math.abs(i - mix));
      return box({ ...center, overflow: "hidden", position: "relative", minWidth: 0, minHeight: 0,
        flex: `${lerp(1, o.weight ?? 2.2, k)} 1 0%`, borderRadius: px(s.radius), background: s.surface,
        opacity: lerp(o.dim ?? 0.55, 1, k), transform: `scale(${lerp(0.94, 1, k)})`,
        filter: `grayscale(${1 - k})`, boxShadow: s.shadow, ...o.cardStyle, ...item?.cardStyle },
      cardContent(item), box({ ...fill, borderRadius: "inherit", opacity: k, pointerEvents: "none",
        boxShadow: `inset 0 0 0 ${px(o.stroke ?? 3)} ${o.accent || s.accent}` }));
    }));
  }

  function radialRing(value, rawProgress, o = {}) {
    const s = theme(o);
    const p = _resolveEase(o.ease)(unit(rawProgress));
    const size = o.size ?? 340;
    const fraction = unit(value / (o.max || 100)) * p;
    const circle = { cx: 50, cy: 50, r: 44, fill: "none", "stroke-width": o.stroke ?? 6 };
    return surface(o, s, { ...center, width: px(size), gap: "0.5em", textAlign: "center" },
      box({ ...center, width: "100%", aspectRatio: "1", position: "relative" },
        svg("svg", { viewBox: "0 0 100 100", style: { ...fill, width: "100%", height: "100%" } },
          svg("circle", { ...circle, stroke: o.track || s.accent_soft }),
          svg("circle", { ...circle, stroke: o.accent || s.accent, pathLength: 1,
            "stroke-dasharray": `${fraction} 1`, "stroke-linecap": "round", opacity: fraction ? 1 : 0,
            transform: "rotate(-90 50 50)" })),
        box({ ...center, gap: "0.2em" },
          rollingNumber(0, value, p, { alreadyEased: true, decimals: o.decimals,
            suffix: o.suffix ?? "%", prefix: o.prefix, settlePop: 0,
            style: { fontSize: px(o.fontSize ?? size * 0.19), fontWeight: 700, ...o.numberStyle } }),
          o.subtitle && box({ color: s.muted, fontSize: px(size * 0.058), ...o.subtitleStyle }, o.subtitle))),
      o.note && box({ color: s.muted, fontSize: px(size * 0.05), ...o.noteStyle }, o.note));
  }

  function metricBarCompare(rows, rawProgress, o = {}) {
    const s = theme(o);
    const p = _resolveEase(o.ease)(unit(rawProgress));
    const max = o.max || Math.max(1, ...rows.map(row => Number(row.value ?? row) || 0));
    return surface(o, s, { display: "grid", gap: px(o.gap ?? 16), fontVariantNumeric: "tabular-nums" },
      rows.map((row, i) => {
        const value = Number(row.value ?? row) || 0;
        const high = row.highlight ?? (i === o.highlightIndex);
        const color = row.color || (high ? o.accent || s.accent : s.muted);
        return box({ display: "grid", gridTemplateColumns: o.columns || "1fr 4fr 1fr", alignItems: "center",
          gap: "0.7em", ...o.rowStyle }, row.label ?? "",
          box({ background: s.accent_soft, borderRadius: px(s.radius), overflow: "hidden" },
            box({ width: unit(value / max) * p * 100 + "%", height: px(o.height ?? 16), background: color })),
          rollingNumber(0, value, p, { alreadyEased: true, settlePop: 0, decimals: o.decimals,
            suffix: row.suffix ?? o.suffix ?? "%", style: { color, textAlign: "right" } }));
      }));
  }
  function odometerNumber(fromVal, toVal, rawProgress, o = {}) {
    const s = theme(o);
    const raw = unit(rawProgress);
    const ease = _resolveEase(o.ease);
    const p = ease(raw);
    const decimals = clamp(Math.trunc(o.decimals || 0), 0, 12);
    const scale = 10 ** decimals;
    const from = Math.round(fromVal * scale), to = Math.round(toVal * scale);
    const current = lerp(from, to, p);
    const value = Math.abs(current);
    const whole = Math.floor(value);
    const digits = Math.max(decimals + 1, o.minDigits || 1, String(whole).length);
    const velocity = raw > 0 && raw < 1 && from !== to
      ? Math.abs(ease(unit(raw + 0.001)) - ease(unit(raw - 0.001))) / 0.002 : 0;
    const blur = Math.round(unit(velocity / 2) * (o.blurY ?? 1.8) * 100) / 100;
    const filterId = o.filterId || "koubo-roll-" + Math.round(blur * 100);
    const wheels = [];
    // 高位只在低位即将进位时转动，倒放与负数也只由当前值决定。
    for (let i = digits - 1; i >= 0; i--) {
      const place = 10 ** i;
      const digit = Math.floor(whole / place) % 10;
      const offset = whole % place === place - 1 ? value - whole : 0;
      if (i === decimals - 1) wheels.push(".");
      else if (o.comma !== false && i < digits - 1 && (i + 1 - decimals) % 3 === 0 && i >= decimals) wheels.push(",");
      wheels.push(box({ overflow: "hidden", height: "1.2em", width: "1ch" },
        box({ transform: `translateY(${-1.2 * offset}em)`,
          filter: blur && offset ? `url(#${filterId})` : "none" },
        box({}, digit), box({}, (digit + 1) % 10))));
    }
    return surface(o, s, { display: "inline-flex", alignItems: "center", fontVariantNumeric: "tabular-nums",
      lineHeight: 1.2, fontWeight: 700, fontSize: px(o.fontSize ?? 96) },
    blur > 0 && svg("svg", { width: 0, height: 0, style: { position: "absolute" } },
      svg("defs", {}, svg("filter", { id: filterId }, svg("feGaussianBlur", { stdDeviation: "0 " + blur })))),
    o.prefix, current < 0 ? "−" : "", wheels, o.suffix);
  }

  function typedText(text, progress, t, color) {
    const chars = Array.from(text || "");
    return box({ whiteSpace: "pre-wrap", overflowWrap: "anywhere" },
      chars.slice(0, Math.floor(chars.length * unit(progress))).join(""),
      el("span", { style: { display: "inline-block", height: "1em", width: "0.08em",
        verticalAlign: "text-bottom", background: color, opacity: t % 0.9 < 0.52 ? 1 : 0 } }));
  }

  function livePromptCursor(o = {}) {
    const s = theme(o);
    const p = unit(o.progress);
    const t = o.localT ?? p * 5;
    const accent = o.accent || s.accent;
    const sent = p >= (o.clickAt ?? 0.84);
    const clickAt = o.clickAt ?? 0.84;
    const press = unit(1 - Math.abs(p - clickAt) / 0.055);
    const move = smoothstep(o.moveAt ?? 0.36, clickAt, p);
    const path = o.path || [[12, 15], [35, 98], [72, 12], [87, 72]];
    const coord = i => {
      const [a, b, c, d] = path.map(pt => pt[i]);
      const u = 1 - move;
      return u ** 3 * a + 3 * u ** 2 * move * b + 3 * u * move ** 2 * c + move ** 3 * d;
    };
    const fly = easeOutCubic(unit(o.fileProgress ?? p / 0.3));
    const bars = Array.from({ length: o.bars ?? 18 }, (_, i) => {
      const wave = o.waveform?.[i] ?? Math.abs(Math.sin(i * 1.72 + t * 6) * Math.cos(i * 0.3 - t * 4));
      return box({ width: "0.12em", height: (0.12 + unit(wave) * (sent ? 0.2 : 0.95)) + "em",
        borderRadius: "1em", background: accent });
    });
    return surface(o, s, { background: s.surface, boxShadow: s.shadow, borderRadius: px(s.radius),
      padding: "1em 26% 1em 1em", fontSize: px(o.fontSize ?? 30), display: "grid", gap: "0.6em" },
    o.file && box({ width: "fit-content", padding: ".18em .6em", background: s.accent_soft, fontSize: ".72em",
      borderRadius: px(s.radius), opacity: fly, transform: `translate(${(1 - fly) * -30}%,${(fly - 1) * 200}%)` }, o.file),
    typedText(o.text, o.typeProgress ?? p / 0.65, t, accent),
    box({ display: "flex", gap: "0.1em", alignItems: "center", height: "1.2em" }, bars),
    box({ ...center, position: "absolute", right: "3%", top: "55%", width: "20%", height: "34%",
      fontSize: ".78em", background: sent ? s.accent_soft : accent, color: sent ? s.ink : s.ink_dark,
      borderRadius: px(s.radius), transform: `scale(${1 - press * 0.1})`, ...o.buttonStyle },
      sent ? o.sentLabel ?? "已发送 ✓" : o.sendLabel ?? "发送"),
    svg("svg", { viewBox: "0 0 30 36", style: { position: "absolute", width: "1.1em",
      left: coord(0) + "%", top: coord(1) + "%", transform: `scale(${1 - press * 0.2})` } },
      svg("path", { d: "M2 2L26 21L15 22L10 33Z", fill: s.ink, stroke: s.surface, "stroke-width": 2 })));
  }

  function mediaHudOverlay(o = {}) {
    const s = theme(o);
    const p = unit(o.progress);
    const items = o.items || [];
    const active = o.activeIndex ?? p * items.length - 1;
    const accent = o.accent || s.accent;
    return surface(o, s, { position: "absolute", left: "8%", right: "8%", bottom: "14%",
      background: s.surface_dark, color: s.ink_dark, backdropFilter: `blur(${o.blur ?? 20}px)`,
      borderRadius: px(s.radius), padding: ".85em 1.2em", fontSize: px(o.fontSize ?? 32),
      boxShadow: s.shadow, display: "grid", gap: "0.7em" },
    items.length > 0 && box({ display: "flex", gap: "1.4em", flexWrap: "wrap", ...o.rowStyle },
      items.map((item, i) => box({ opacity: lerp(0.35, 1, unit(active + 1 - i)), fontVariantNumeric: "tabular-nums",
        display: "flex", gap: ".45em", alignItems: "baseline" },
      box({ width: ".28em", height: ".28em", background: accent, borderRadius: "50%", alignSelf: "center" }),
      el("span", { style: { fontWeight: 800 } }, typeof item === "object" ? item.label : item),
      typeof item === "object" && item.value != null && el("span", { style: { fontSize: ".72em", opacity: 0.78 } }, item.value)))),
    o.text && typedText(o.text, o.typeProgress ?? p, o.localT ?? p * 5, accent));
  }

  function perspectiveFilmstrip(cards, progress, o = {}) {
    const s = theme(o);
    const current = unit(progress) * Math.max(0, cards.length - 1);
    const width = o.widthPct ?? 40;
    return surface(o, s, { height: "100%", overflow: "hidden", perspective: px(o.perspective ?? 1200) },
      cards.map((item, i) => {
        const d = i - current;
        return box({ ...center, position: "absolute", left: (50 - width / 2) + "%", top: "6%",
          width: width + "%", height: "74%", overflow: "hidden", borderRadius: px(s.radius),
          background: s.surface, boxShadow: s.shadow, opacity: unit(1 - Math.abs(d) * 0.26),
          transform: `translateX(${d * (o.stepPct ?? 108)}%) rotateY(${clamp(-d, -1, 1) * (o.tilt ?? 18)}deg)`,
          ...o.cardStyle, ...item?.cardStyle }, cardContent(item));
      }),
      box({ position: "absolute", bottom: "4%", width: "100%", display: "flex", justifyContent: "center",
        gap: ".5em", ...o.rankStyle }, cards.map((card, i) => {
        const active = i === Math.round(current);
        return box({ padding: ".2em .65em", borderRadius: "2em", color: active ? s.ink_dark : s.muted,
          background: active ? o.accent || s.accent : s.surface }, card.rank ?? "#" + (i + 1));
      })));
  }

  function bentoRecapWall(items, progress, o = {}) {
    const s = theme(o);
    const cols = Math.max(1, o.columns ?? 3);
    const rows = Math.max(1, Math.ceil(items.length / cols));
    return surface(o, s, { display: "grid", height: "100%", gap: px(o.gap ?? 20),
      gridTemplateColumns: `repeat(${cols}, minmax(0,1fr))`, gridTemplateRows: `repeat(${rows}, minmax(0,1fr))` },
    items.map((item, i) => {
      const k = easeOutCubic(unit((unit(progress) - (i / Math.max(1, items.length - 1)) * 0.68) / 0.32));
      return box({ ...center, position: "relative", overflow: "hidden", background: s.surface,
        boxShadow: s.shadow, borderRadius: px(s.radius), opacity: k,
        transform: `translateY(${(1 - k) * 15}%) scale(${lerp(0.9, 1, k)})`,
        ...o.cardStyle, ...item?.cardStyle }, cardContent(item));
    }));
  }

  function editorialMark(text, rawProgress, o = {}) {
    const s = theme(o);
    const p = easeOutCubic(unit(rawProgress));
    return el("span", { style: { display: "inline-block", fontFamily: o.fontFamily || s.fontFamily,
      color: s.ink, padding: o.sticker ? ".14em .4em" : "0 .04em", boxShadow: o.sticker ? s.shadow : "none",
      background: `linear-gradient(${o.color || s.accent_soft} 0 0) left bottom / ${p * 100}% ${o.sticker ? 100 : o.heightPct ?? 42}% no-repeat`,
      transform: `rotate(${o.rotate ?? (o.sticker ? -3 : 0)}deg)`, ...o.style } }, text);
  }

  function editorialChrome(o = {}) {
    const s = theme(o);
    const at = o.sourcePosition || s.source_note_position || "bottom_left";
    const inset = o.inset ?? "4%";
    return surface(o, s, { ...fill, pointerEvents: "none", fontSize: px(o.fontSize ?? 18), color: s.muted },
      o.sourceNote && box({ position: "absolute", [at.includes("right") ? "right" : "left"]: inset,
        [at.includes("top") ? "top" : "bottom"]: inset, ...o.sourceStyle }, o.sourceNote),
      o.brandTag && box({ position: "absolute", top: inset, right: inset, letterSpacing: ".08em",
        ...o.brandStyle }, o.brandTag));
  }

  // 概率表的表头与数值格共用坐标系，光标可用小数行列跨格移动。
  function probabilityMatrix(rows, cols, values, o = {}) {
    const s = theme(o), dark = o.polarity === "dark";
    const ink = dark ? s.ink_dark : s.ink;
    const accent = o.accentColor || s.vermilion, heat = o.heatColor || s.amber;
    const n = cols.length, m = rows.length, head = 1.55;
    const scan = unit(o.scanProgress), reveal = unit(o.revealProgress ?? 1);
    const grid = { display: "grid", gridTemplateColumns: `${head}fr repeat(${Math.max(1,n)},minmax(0,1fr))`,
      position: "relative", minHeight: 0 };
    const cell = { ...center, position: "relative", minWidth: 0, textAlign: "center",
      borderBottom: "1px solid currentColor", borderColor: "color-mix(in srgb,currentColor 14%,transparent)" };
    const header = { ...cell, fontSize: ".91em", fontWeight: 600 };
    const [r, c] = o.cursorAt || [];
    const cursor = Number.isFinite(r) && Number.isFinite(c);
    return surface(o, s, {
      width: "100%", height: "100%", display: "grid", gridTemplateRows: `repeat(${m+1},1fr)`,
      background: dark ? s.bg_dark : s.paper, color: ink, fontVariantNumeric: "tabular-nums",
      fontSize: `${Math.min(3.25, 21/(n+head), 25/(m+1))}vmin`,
    }, box(grid, box({ ...header, fontSize: ".72em", padding: "0 .5em", color: s.muted },
      o.cornerLabel ?? "当前词 / 下一个词"), cols.map(col => box(header, col))),
    rows.map((row, i) => {
      const active = i === o.activeRow;
      const opacity = smoothstep(0, 1, reveal * (m + 1) - i);
      return box({ ...grid, opacity, transform: `translateY(${(1-opacity)*.45}em)` },
        box({ ...header, opacity: dark && !active ? .4 : 1, color: active ? (dark ? heat : accent) : ink }, row),
        cols.map((_, j) => {
          const p = unit(values?.[i]?.[j]);
          const hit = o.hitCell?.[0] === i && o.hitCell[1] === j;
          const x = scan * n - j;
          const glow = active && scan > 0 && scan < 1 ? 1 - unit(Math.abs(x - .5) / 1.5) : 0;
          const tint = dark ? 4 + 12 * p + 22 * glow : p ? 7 + 65 * Math.sqrt(p) : 0;
          return box({ ...cell, opacity: !dark || active || hit ? 1 : .27,
            background: hit && dark ? accent : `color-mix(in srgb,${heat} ${tint}%,transparent)`,
            boxShadow: hit ? `inset 0 0 0 .08em ${accent},0 0 .8em color-mix(in srgb,${accent} 35%,transparent)` : "none",
            color: hit && dark ? s.ink_dark : ink, fontWeight: hit ? 750 : 500,
          }, p.toFixed(o.decimals ?? 4));
        }),
        dark && active && scan > 0 && scan < 1 && box({ position: "absolute", top: 0, bottom: 0,
          left: `${100*(head + scan*n)/(n+head)}%`, width: ".065em", background: heat,
          boxShadow: `0 0 .6em .08em ${heat}` }));
    }),
    cursor && svg("svg", { viewBox: "0 0 24 28", style: { position: "absolute", width: "1.05em",
      left: `${100*(head+c+.85)/(n+head)}%`, top: `${100*(r+1.73)/(m+1)}%`,
      transform: `scale(${1-.18*unit(o.clickProgress)})`, transformOrigin: "top left",
      filter: "drop-shadow(0 .08em .09em #0005)" } },
      svg("path", { d: "M2 2L21 15L13 16L18 24L14 26L9 17L3 23Z", fill: s.ink,
        stroke: s.ink_dark, "stroke-width": 1.4, "stroke-linejoin": "round" })));
  }

  // 只生成视窗内的刻度。速度为每秒移动的数值，按可视跨度换算快门拖影。
  function precisionRuler(ticks, currentVal, o = {}) {
    const s = theme(o), accent = o.accentColor || s.vermilion;
    const { min = 0, max = 100, majorStep = 10, minorPerMajor = 5, highlights = [] } = ticks;
    const span = Math.max(.001, Number(o.span) || 80);
    const count = Math.max(1, Math.trunc(minorPerMajor) || 1);
    const step = majorStep > 0 ? majorStep / count : span / 10;
    const start = currentVal - span / 2;
    const blur = Math.min(5, Math.abs(o.velocity || 0) * 2 / span).toFixed(2);
    const id = "koubo-pan-" + blur.replace(".", "-");
    const filter = +blur ? `url(#${id})` : "none";
    const marks = [];
    function mark(value, major, special) {
      const x = (value - start) / span;
      if (x < 0 || x > 1 || value < min || value > max) return;
      marks.push(box({ position: "absolute", left: `${100*x}%`, top: 0,
        height: major ? "29%" : "16%", width: special ? ".08em" : "1px",
        background: special ? accent : "currentColor", opacity: major ? 1 : .48 },
      // 近邻年份分层，避免 1838 与 1840 的字面重叠。
      major && box({ position: "absolute", top: special ? "220%" : "115%", left: 0, transform: "translateX(-50%)",
        color: special ? accent : "inherit", fontFamily: s.serif, whiteSpace: "nowrap" },
      o.labelFormat ? o.labelFormat(value) : value)));
    }
    const first = Math.max(0, Math.ceil((start-min)/step));
    const last = Math.min(Math.floor((max-min)/step), Math.floor((start+span-min)/step));
    for (let i = first; i <= last && i-first < 2000; i++) {
      const val = +(min + i*step).toPrecision(12);
      if (highlights.includes(val)) continue;
      mark(val, i % count === 0, false);
    }
    highlights.forEach(h => mark(h, true, true));
    return surface(o, s, { width: `${o.widthPct ?? 100}%`, height: "13vmin", margin: "0 auto",
      color: o.polarity === "light" ? s.ink : s.ink_dark, fontSize: "3.1vmin", fontVariantNumeric: "tabular-nums" },
    +blur > 0 && svg("svg", { width: 0, height: 0, style: { position: "absolute" } },
      svg("defs", {}, svg("filter", { id }, svg("feGaussianBlur", { stdDeviation: blur + " 0" })))),
    box({ ...fill, maskImage: "linear-gradient(90deg,transparent,#000 14%,#000 86%,transparent)" },
      box({ ...fill, borderTop: "1px solid currentColor", filter }, marks)),
    box({ position: "absolute", left: "50%", top: "-15%", height: "46%", background: accent,
      width: ".06em", transform: "translateX(-50%)" },
    box({ position: "absolute", left: "50%", transform: "translateX(-50%)", width: ".29em", height: ".29em",
      borderRadius: "50%", background: accent, boxShadow: `0 0 .48em ${accent}` })),
    o.panel && box({ position: "absolute", top: "124%", width: "100%", filter }, o.panel));
  }

  function distributionSliderChart(items, temperature, o = {}) {
    const s = theme(o), accent = o.accentColor || s.vermilion, gold = o.heatColor || s.amber;
    const t = clamp(Number(temperature) || 0, 0, 3);
    const probs = items.map(item => unit(item.prob));
    const peak = Math.max(0, ...probs), winner = peak ? probs.indexOf(peak) : -1;
    // 除以最大值等价于在 log 空间减去最大 logit，低温下不会整行下溢。
    const weights = probs.map((p,i) => t <= .03 ? Number(i === winner) : peak ? (p / peak) ** (1 / t) : 0);
    const sum = weights.reduce((a, b) => a+b, 0);
    const normalized = weights.map(w => w / (sum || 1));
    // 候选列表可能截断。仅在显示层连续还原 T=1 时的概率质量。
    const raw = o.displayMode === "raw_at_1";
    const mass = raw ? lerp(probs.reduce((a,b) => a+b, 0), 1, smoothstep(0, .97, Math.abs(1-t))) : 1;
    const cold = 1 - smoothstep(.03, .6, t);
    const top = normalized[winner] || 1;
    const rows = items.map((item, i) => {
      const prob = normalized[i], displayed = raw && t === 1 ? probs[i] : prob * mass;
      const chosen = o.selectedIndex === i;
      const color = i === winner ? `color-mix(in srgb,${accent} ${100*cold}%,${gold})` : gold;
      return el("div", { dataset: { probability: prob, displayed, selected: chosen }, style: {
        display: "grid", alignItems: "center", gridTemplateColumns: "19% 1fr 5.6em", gap: "2%",
        padding: ".28em .55em", borderRadius: ".4em", border: `.055em solid ${chosen ? gold : "transparent"}`,
        boxShadow: chosen ? `0 0 .7em color-mix(in srgb,${gold} 35%,transparent)` : "none",
      } }, box({ whiteSpace: "nowrap" }, item.label,
        item.tag && el("small", { style: { fontSize: ".53em", marginLeft: ".5em", opacity: .68 } }, item.tag)),
      box({ position: "relative", height: ".84em", background: "#ffffff10", borderRadius: ".12em" },
        box({ background: color, width: `${100*prob/top}%`, height: "100%", minWidth: "1px", borderRadius: "inherit" }),
        i === winner && cold > 0 && box({ position: "absolute", top: "50%", left: ".5em", opacity: cold,
          transform: "translateY(-50%)", fontSize: ".68em", fontWeight: 700, color: s.ink_dark }, "argmax")),
      box({ textAlign: "right", fontWeight: 600 }, displayed.toFixed(o.decimals ?? 4)));
    });
    return surface(o, s, { color: s.ink_dark, fontSize: `${Math.min(3.3, 25/(rows.length+1))}vmin`,
      fontVariantNumeric: "tabular-nums", display: "grid", gap: ".4em" },
    rows, box({ display: "flex", justifyContent: "space-between", margin: ".7em .55em 0" },
      box({ fontSize: ".82em", letterSpacing: ".04em" }, o.sliderLabel ?? "温度 Temperature"),
      box({ color: gold }, t.toFixed(2))),
    box({ position: "relative", margin: ".2em .7em 1.45em", height: ".09em",
      background: `linear-gradient(90deg,${gold} ${100*t/3}%,#ffffff38 0)` },
      [0,1,2,3].map(i => box({ position: "absolute", left: `${100*i/3}%`, fontSize: ".7em",
        top: ".45em", transform: "translateX(-50%)", opacity: .75 }, i)),
      box({ position: "absolute", left: `${100*t/3}%`, top: "50%", transform: "translate(-50%,-50%)",
        borderRadius: "50%", background: s.ink_dark, width: ".56em", height: ".56em",
        boxShadow: `0 0 .48em ${gold},0 0 .08em .06em ${gold}` })),
    o.caption && box({ justifySelf: "center", borderRadius: "2em", padding: ".45em 1.2em",
      border: "1px solid #ffffff29", background: s.surface_dark, fontSize: ".76em" }, o.caption));
  }

  function vennOverlapDiagram(labelA, labelB, progress, o = {}) {
    const s = theme(o), accent = o.accentColor || s.vermilion;
    const p = unit(progress), hatch = unit(o.hatchProgress ?? smoothstep(.68, 1, p));
    // 对称圆交点 (300, 136 ± sqrt(116² − 72²))，两段圆弧构成精确透镜。
    const dy = Math.sqrt(116**2 - 72**2);
    const lens = `M300 ${136-dy}a116 116 0 0 1 0 ${2*dy}a116 116 0 0 1 0 ${-2*dy}Z`;
    const id = "koubo-hatch-" + (o.id || accent).replace(/[^a-z0-9_-]/gi, "");
    const label = (x, y, text, opacity, size) => svg("text", { x, y, opacity, fill: s.ink,
      "text-anchor": "middle", "font-family": s.serif, "font-size": size, "font-weight": 600 }, text);
    return surface(o, s, { width: "100%", height: "100%" },
      svg("svg", { viewBox: "0 0 600 320", width: "100%", height: "100%" },
        svg("defs", {}, svg("pattern", { id, patternUnits: "userSpaceOnUse", width: 10, height: 10 },
          svg("path", { d: "M0 0L10 10M10 0L0 10", stroke: accent, "stroke-width": 1.3 }))),
        svg("path", { d: lens, fill: `url(#${id})`, opacity: hatch }),
        [228,372].map((cx, i) => svg("circle", { cx, cy: 136, r: 116, stroke: s.ink,
          fill: accent, "fill-opacity": i ? 0 : .14*unit(o.focusA)*p, "stroke-width": 1.8,
          pathLength: 1, "stroke-dasharray": 1, "stroke-dashoffset": 1-smoothstep(.21*i,.5+.21*i,p),
          transform: `rotate(-90 ${cx} 136)` })),
        label(187, 143, labelA, smoothstep(.05,.35,p), 21),
        label(413, 143, labelB, smoothstep(.25,.55,p), 21),
        svg("path", { d: "M300 201V270", stroke: accent, opacity: hatch, "stroke-width": 1.4 }),
        label(300, 299, o.intersectionLabel ?? "P(AB)", hatch, 26)));
  }

  /* ── 3b. 十大对标级“注意力引擎”精工组件（100% 确定性，跨题材换皮不换工艺）── */

  /**
   * 1. DirectedCamera — 有明确观察目标的“推近→停稳阅读→横移/回全景”摄影机
   * stops: [{ t, moveDur: 0.58, focusX, focusY, zoom, x, y, rotate }]
   * 铁律：只在 moveDur 内用 quintic 平滑到位，停稳期 100% 纹丝不动，彻底杜绝全程慢缩放！
   */
  function directedCamera(stops, localT, opts) {
    const list = Array.isArray(stops) ? stops.slice().sort((a, b) => Number(a.t || 0) - Number(b.t || 0)) : [];
    const defaultMove = Number((opts && opts.moveDur) || 0.58);
    if (!list.length) return evalCamera([{ t: 0, zoom: 1, x: 0, y: 0 }], localT);
    const expanded = [];
    let prevNorm = _normalizeCamStop(Object.assign({ t: 0, zoom: 1, x: 0, y: 0 }, list[0]));
    expanded.push(Object.assign({}, prevNorm, { t: Number(list[0].t || 0), ease: "quintic" }));
    for (let i = 1; i < list.length; i++) {
      const raw = list[i];
      const startAt = Number(raw.t || 0);
      const md = Math.max(0.05, Number(raw.moveDur != null ? raw.moveDur : defaultMove));
      // 移动开始前锁死上一个停稳姿态（保证阅读窗 100% 静止）
      if (startAt > expanded[expanded.length - 1].t + 1e-4) {
        expanded.push(Object.assign({}, prevNorm, { t: startAt, ease: "linear" }));
      }
      const nextNorm = _normalizeCamStop(Object.assign({}, raw, { t: startAt + md, ease: raw.ease || "quintic" }));
      expanded.push(nextNorm);
      prevNorm = nextNorm;
    }
    return evalCamera(expanded, localT);
  }

  /**
   * 1b. CursorFocusZoom — 鼠标跟拍局部微距放大容器（帮横屏观众省力气看清软件界面/表格/按钮小字）
   * - 先给全局定位，随后真实光标提前滑向目标，镜头紧跟鼠标位置顺滑推近至 1.6x–2.6x 并自动边界防露白
   * - 支持到达点击按压 + 涟漪脉冲 + 周围非焦点 UI 柔和压暗聚光（spotRect）
   * - 100% 确定性纯函数：只在 moveDur 内干脆推近，到达后 100% 纹丝不动留足清晰阅读窗，零飘移
   * stops: [{ t, moveDur, focusX, focusY, zoom, cursorX, cursorY, cursorLead, cursorDur, clickAt, spotRect, dimAmount, ringColor }]
   */
  function cursorFocusZoom(content, localT, opts = {}) {
    const t = Number(localT || 0);
    const w = Math.max(1, Number(opts.width != null ? opts.width : (_stageW || 1920)));
    const h = Math.max(1, Number(opts.height != null ? opts.height : (_stageH || 1080)));
    const edgeClamp = opts.edgeClamp !== false;
    const defaultMove = Math.max(0.08, Number(opts.moveDur != null ? opts.moveDur : 0.48));
    const defaultLead = Math.max(0.0, Number(opts.cursorLead != null ? opts.cursorLead : 0.22));
    const defaultCursorDur = Math.max(0.08, Number(opts.cursorDur != null ? opts.cursorDur : 0.34));
    const showCursor = opts.showCursor !== false;

    const normCoord = (v, dim, fallback) => {
      if (v == null || Number.isNaN(Number(v))) return fallback;
      const num = Number(v);
      return Math.abs(num) <= 1.05 ? clamp(num, 0, 1) : clamp(num / dim, 0, 1);
    };

    const rawStops = Array.isArray(opts.stops) && opts.stops.length
      ? opts.stops.slice().sort((a, b) => Number(a.t || 0) - Number(b.t || 0))
      : [{ t: 0, zoom: 1, focusX: 0.5, focusY: 0.5 }];

    const startCursor = Array.isArray(opts.cursorFrom) && opts.cursorFrom.length >= 2
      ? [normCoord(opts.cursorFrom[0], w, 0.36), normCoord(opts.cursorFrom[1], h, 0.72)]
      : null;

    const stops = rawStops.map((st, idx) => {
      const fx = normCoord(st.focusX != null ? st.focusX : (Array.isArray(st.target) ? st.target[0] : null), w, 0.5);
      const fy = normCoord(st.focusY != null ? st.focusY : (Array.isArray(st.target) ? st.target[1] : null), h, 0.5);
      const z = Math.max(1.0, Number(st.zoom != null ? st.zoom : 1.0));
      const cxDefault = (idx === 0 && startCursor) ? startCursor[0] : fx;
      const cyDefault = (idx === 0 && startCursor) ? startCursor[1] : fy;
      const cx = normCoord(st.cursorX, w, cxDefault);
      const cy = normCoord(st.cursorY, h, cyDefault);
      const hasExplicitOp = st.cursorOpacity != null;
      const cOp = hasExplicitOp ? clamp(Number(st.cursorOpacity), 0, 1) : ((idx === 0 && z <= 1.02 && rawStops.length > 1) ? 0 : 1);
      return {
        t: Number(st.t || 0),
        moveDur: Math.max(0.08, Number(st.moveDur != null ? st.moveDur : defaultMove)),
        focusX: fx,
        focusY: fy,
        zoom: z,
        cursorX: cx,
        cursorY: cy,
        cursorOpacity: cOp,
        cursorLead: st.cursorLead != null ? Math.max(0, Number(st.cursorLead)) : defaultLead,
        cursorDur: st.cursorDur != null ? Math.max(0.08, Number(st.cursorDur)) : defaultCursorDur,
        clickAt: st.clickAt != null ? Number(st.clickAt) : null,
        spotRect: st.spotRect || null,
        dimAmount: clamp(Number(st.dimAmount != null ? st.dimAmount : (opts.dimAmount != null ? opts.dimAmount : 0.46)), 0, 0.88),
        ringColor: st.ringColor || opts.ringColor || "",
        ringWidth: Number(st.ringWidth != null ? st.ringWidth : (opts.ringWidth != null ? opts.ringWidth : 3)),
        feather: Number(st.feather != null ? st.feather : (opts.feather != null ? opts.feather : 8)),
      };
    });

    function poseForStop(st) {
      const z = st.zoom;
      let tx = w * (0.5 - st.focusX * z);
      let ty = h * (0.5 - st.focusY * z);
      if (edgeClamp && z >= 1.0) {
        tx = clamp(tx, w * (1 - z), 0);
        ty = clamp(ty, h * (1 - z), 0);
      }
      return { tx, ty, zoom: z };
    }

    // 1) 摄影机位插值（只在 [st.t, st.t + st.moveDur] 丝滑推近，停稳期 100% 静止）
    let cam = poseForStop(stops[0]);
    let activeSpot = stops[0].spotRect;
    let activeSpotStop = stops[0];
    let spotProg = stops[0].spotRect && stops[0].zoom > 1.05 ? 1 : 0;

    for (let i = 1; i < stops.length; i++) {
      const prev = stops[i - 1];
      const cur = stops[i];
      if (t < cur.t) break;
      const p0 = poseForStop(prev);
      const p1 = poseForStop(cur);
      const u = clamp((t - cur.t) / cur.moveDur, 0, 1);
      const k = easeQuinticInOut(u);
      cam = {
        tx: lerp(p0.tx, p1.tx, k),
        ty: lerp(p0.ty, p1.ty, k),
        zoom: lerp(p0.zoom, p1.zoom, k),
      };
      if (cur.spotRect) {
        activeSpot = cur.spotRect;
        activeSpotStop = cur;
        spotProg = k;
      } else if (prev.spotRect) {
        activeSpot = prev.spotRect;
        activeSpotStop = prev;
        spotProg = 1 - k;
      } else {
        activeSpot = null;
        spotProg = 0;
      }
    }

    // 2) 光标轨迹插值（略提前于镜头启动，先指过去、镜头紧跟放大）
    let curCx = stops[0].cursorX;
    let curCy = stops[0].cursorY;
    let curOp = stops[0].cursorOpacity;
    for (let i = 1; i < stops.length; i++) {
      const prev = stops[i - 1];
      const cur = stops[i];
      const moveStart = Math.max(0, cur.t - cur.cursorLead);
      if (t < moveStart) break;
      const cu = clamp((t - moveStart) / cur.cursorDur, 0, 1);
      const ck = easeSettle(cu);
      curCx = lerp(prev.cursorX, cur.cursorX, ck);
      curCy = lerp(prev.cursorY, cur.cursorY, ck);
      curOp = lerp(prev.cursorOpacity, cur.cursorOpacity, clamp(cu * 2.4, 0, 1));
    }

    // 3) 点击按压与涟漪状态
    let pressed = false;
    let rippleNode = null;
    for (let i = 0; i < stops.length; i++) {
      const ca = stops[i].clickAt;
      if (ca == null) continue;
      const dt = t - ca;
      if (dt >= 0 && dt <= 0.14) pressed = true;
      if (dt >= 0 && dt <= 0.44) {
        const rp = easeOutCubic(clamp(dt / 0.44, 0, 1));
        const invScale = 1 / Math.pow(Math.max(1, cam.zoom), 0.55);
        const rPx = lerp(6, 44, rp) * invScale;
        const rOp = (1 - rp) * 0.85;
        const rCol = stops[i].ringColor || opts.rippleColor || "#10B981";
        rippleNode = el("div", {
          style: {
            position: "absolute",
            left: `${(curCx * w - rPx).toFixed(1)}px`,
            top: `${(curCy * h - rPx).toFixed(1)}px`,
            width: `${(rPx * 2).toFixed(1)}px`,
            height: `${(rPx * 2).toFixed(1)}px`,
            borderRadius: "50%",
            border: `${(3 * invScale).toFixed(2)}px solid ${rCol}`,
            opacity: rOp.toFixed(3),
            pointerEvents: "none",
            zIndex: "88",
            boxSizing: "border-box",
          },
        });
      }
    }

    // 4) 内容坐标系内的局部聚光遮罩（非焦点 UI 柔和压暗，目标行清晰提亮）
    let spotOverlay = null;
    if (activeSpot && spotProg > 0.01 && activeSpotStop.dimAmount > 0.005) {
      const rc = activeSpot;
      const sx = Math.abs(rc.x) <= 1.05 && Math.abs(rc.w) <= 1.05 ? rc.x * w : Number(rc.x || 0);
      const sy = Math.abs(rc.y) <= 1.05 && Math.abs(rc.h) <= 1.05 ? rc.y * h : Number(rc.y || 0);
      const swR = Math.abs(rc.w) <= 1.05 ? rc.w * w : Number(rc.w || 220);
      const shR = Math.abs(rc.h) <= 1.05 ? rc.h * h : Number(rc.h || 80);
      const sr = Number(rc.r != null ? rc.r : 12);
      const maskId = "kb-cfz-" + String(opts.id || "m").replace(/[^a-zA-Z0-9_-]/g, "") + "-" + Math.round(sx) + "-" + Math.round(sy);
      const feather = activeSpotStop.feather;
      const effAlpha = activeSpotStop.dimAmount * spotProg;
      const invStroke = 1 / Math.pow(Math.max(1, cam.zoom), 0.45);
      spotOverlay = svg("svg", {
        viewBox: `0 0 ${w} ${h}`,
        width: String(w),
        height: String(h),
        style: { position: "absolute", inset: "0", pointerEvents: "none", zIndex: "60" },
      },
        svg("defs", {},
          feather > 0 ? svg("filter", { id: maskId + "-f" }, svg("feGaussianBlur", { stdDeviation: (feather * 0.45).toFixed(1) })) : null,
          svg("mask", { id: maskId },
            svg("rect", { x: 0, y: 0, width: w, height: h, fill: "#FFFFFF" }),
            svg("g", feather > 0 ? { filter: `url(#${maskId}-f)` } : {},
              svg("rect", { x: sx.toFixed(1), y: sy.toFixed(1), width: swR.toFixed(1), height: shR.toFixed(1), rx: sr, ry: sr, fill: "#000000" }),
            ),
          ),
        ),
        svg("rect", {
          x: 0, y: 0, width: w, height: h,
          fill: opts.veilColor || "#090C12",
          "fill-opacity": effAlpha.toFixed(3),
          mask: `url(#${maskId})`,
        }),
        activeSpotStop.ringColor ? svg("rect", {
          x: (sx - 1.5).toFixed(1), y: (sy - 1.5).toFixed(1),
          width: (swR + 3).toFixed(1), height: (shR + 3).toFixed(1),
          rx: sr + 1.5, ry: sr + 1.5,
          fill: "none",
          stroke: activeSpotStop.ringColor,
          "stroke-width": (activeSpotStop.ringWidth * invStroke).toFixed(2),
          opacity: spotProg.toFixed(3),
        }) : null,
      );
    }

    // 5) 矢量鼠标指针（在内容坐标系内与目标按钮 100% 像素锁定，并做倍率视觉补偿避免放大成巨型箭头）
    let cursorNode = null;
    if (showCursor && curOp > 0.01) {
      const baseSz = Number(opts.cursorSize != null ? opts.cursorSize : 40);
      const compScale = (1 / Math.pow(Math.max(1, cam.zoom), 0.55)) * (pressed ? 0.84 : 1.0);
      cursorNode = el("div", {
        className: "kb-focus-cursor",
        dataset: { kouboSyntheticCursor: "1" },
        style: {
          position: "absolute",
          left: `${(curCx * w).toFixed(1)}px`,
          top: `${(curCy * h).toFixed(1)}px`,
          width: `${baseSz}px`,
          height: `${baseSz}px`,
          pointerEvents: "none",
          zIndex: "92",
          opacity: curOp.toFixed(3),
          transform: `translate3d(-4px, -3px, 0) scale(${compScale.toFixed(4)})`,
          transformOrigin: "4px 3px",
          filter: "drop-shadow(0 6px 14px rgba(0,0,0,0.42))",
        },
      },
        svg("svg", { width: String(baseSz), height: String(baseSz), viewBox: "0 0 28 28", fill: "none" },
          svg("path", {
            d: "M4 2.5L4 23.2L9.4 18.0L13.3 25.5L16.7 23.8L12.8 16.3L20.6 16.3L4 2.5Z",
            fill: "#FFFFFF",
            stroke: "#0F172A",
            "stroke-width": "2.2",
            "stroke-linejoin": "round",
          }),
        ),
      );
    }

    return el("div", {
      className: opts.className || "kb-cursor-focus-zoom",
      dataset: {
        kouboCursorZoom: "1",
        kouboUiFocus: "cursor_zoom",
        kouboFocusZoom: cam.zoom.toFixed(3),
        kouboFocusStops: String(stops.length),
        kouboOwnsCamera: "1",
        zoom: cam.zoom.toFixed(3),
      },
      style: Object.assign({
        position: "relative",
        width: `${w}px`,
        height: `${h}px`,
        overflow: "hidden",
        borderRadius: opts.borderRadius != null ? px(opts.borderRadius) : undefined,
        background: opts.background || undefined,
        boxShadow: opts.boxShadow || undefined,
      }, opts.style || {}),
    },
      el("div", {
        className: "kb-cursor-focus-world",
        style: {
          position: "absolute",
          left: "0",
          top: "0",
          width: `${w}px`,
          height: `${h}px`,
          transformOrigin: "0 0",
          transform: `translate3d(${cam.tx.toFixed(2)}px, ${cam.ty.toFixed(2)}px, 0) scale(${cam.zoom.toFixed(5)})`,
          willChange: "transform",
        },
      },
        content,
        spotOverlay,
        rippleNode,
        cursorNode,
      ),
    );
  }

  /**
   * 1c. UICardPullout — 局部模块“剥离浮出”（苹果 / Linear 招牌聚焦招式）
   * - 保留完整横屏界面在后方柔和压暗虚化（证明真实出处），把目标面板/选项行/价格卡像立体卡片般剥离放大浮到正前方
   * - 零镜头推拉晕动感、手机小窗一眼看清、与 cursorFocusZoom 轮换避免变焦疲劳
   */
  function uiCardPullout(opts = {}) {
    const sw = Math.max(1, Number(opts.width != null ? opts.width : (_stageW || 1920)));
    const sh = Math.max(1, Number(opts.height != null ? opts.height : (_stageH || 1080)));
    const p = easeSettle(clamp(Number(opts.progress != null ? opts.progress : 1), 0, 1));
    const dark = String(opts.polarity || "light").toLowerCase() === "dark";
    const maxBlur = Number(opts.blurPx != null ? opts.blurPx : 9);
    const dimMax = clamp(Number(opts.dimOpacity != null ? opts.dimOpacity : (dark ? 0.62 : 0.46)), 0, 0.90);
    const cardW = Number(opts.cardWidth != null ? opts.cardWidth : 1200);
    const cardH = opts.cardHeight != null ? Number(opts.cardHeight) : null;
    const targetX = opts.cardX != null ? Number(opts.cardX) : (sw - cardW) * 0.5;
    const targetY = opts.cardY != null ? Number(opts.cardY) : (cardH != null ? Math.min(sh - cardH - 165, (sh - cardH) * 0.46) : 185);
    const accent = opts.accentColor || (dark ? "#34D399" : "#00B578");
    const radius = Number(opts.radius != null ? opts.radius : 26);

    // 可选出处高亮框（标明前景卡片是从原界面哪块剥离出来的）
    const fromRect = opts.fromRect || null;
    let originHighlight = null;
    let startOffsetX = 0;
    let startOffsetY = 42;
    let startScale = 0.84;
    if (fromRect && typeof fromRect === "object") {
      const fx = Math.abs(fromRect.x) <= 1.05 && Math.abs(fromRect.w) <= 1.05 ? fromRect.x * sw : Number(fromRect.x || 0);
      const fy = Math.abs(fromRect.y) <= 1.05 && Math.abs(fromRect.h) <= 1.05 ? fromRect.y * sh : Number(fromRect.y || 0);
      const fw = Math.abs(fromRect.w) <= 1.05 ? fromRect.w * sw : Number(fromRect.w || 260);
      const fh = Math.abs(fromRect.h) <= 1.05 ? fromRect.h * sh : Number(fromRect.h || 120);
      startOffsetX = (fx + fw * 0.5) - (targetX + cardW * 0.5);
      startOffsetY = (fy + fh * 0.5) - (targetY + (cardH || 420) * 0.5);
      startScale = clamp(fw / Math.max(1, cardW), 0.35, 0.92);
      originHighlight = el("div", {
        style: {
          position: "absolute",
          left: `${fx.toFixed(1)}px`,
          top: `${fy.toFixed(1)}px`,
          width: `${fw.toFixed(1)}px`,
          height: `${fh.toFixed(1)}px`,
          borderRadius: "14px",
          border: `3px dashed ${accent}`,
          background: "rgba(255,255,255,0.06)",
          opacity: (p * 0.72).toFixed(3),
          pointerEvents: "none",
        },
      });
    }

    const bgNode = typeof opts.background === "string"
      ? el("img", {
          src: resolveAsset(opts.background),
          style: { width: "100%", height: "100%", objectFit: opts.backgroundFit || "cover", objectPosition: opts.backgroundPos || "center top", display: "block" },
        })
      : (opts.background || null);

    let pulloutNode = null;
    if (opts.pullout && typeof opts.pullout === "object" && !opts.pullout.nodeType && opts.pullout.src) {
      pulloutNode = el("img", {
        src: resolveAsset(opts.pullout.src),
        style: Object.assign({ width: "100%", height: "100%", objectFit: opts.pullout.fit || "contain", display: "block" }, opts.pullout.imgStyle || {}),
      });
    } else {
      pulloutNode = opts.pullout || null;
    }

    const dx = lerp(startOffsetX, 0, p);
    const dy = lerp(startOffsetY, 0, p);
    const sc = lerp(startScale, 1.0, p);
    const blur = lerp(0, maxBlur, p);
    const bgSc = lerp(1.0, 0.97, p);

    return el("div", {
      className: opts.className || "kb-ui-card-pullout",
      dataset: {
        kouboUiFocus: "card_pullout",
        kouboFocusProgress: p.toFixed(3),
      },
      style: Object.assign({
        position: "relative",
        width: `${sw}px`,
        height: `${sh}px`,
        overflow: "hidden",
        background: opts.bg || (dark ? "#0D1117" : "#F7FAF9"),
      }, opts.style || {}),
    },
      // 后景原界面（柔和虚化退后，明确标为 backdrop 不被误判为未聚焦小字截图）
      el("div", {
        dataset: { kouboUiBackdrop: "1" },
        style: {
          position: "absolute",
          inset: "0",
          filter: blur > 0.2 ? `blur(${blur.toFixed(1)}px)` : "none",
          transform: `scale(${(blur > 0.2 ? Math.max(bgSc, 1.02) : bgSc).toFixed(4)})`,
          transformOrigin: "50% 50%",
        },
      }, bgNode, originHighlight),
      p > 0.01 ? el("div", {
        style: {
          position: "absolute",
          inset: "0",
          background: dark
            ? `rgba(8, 12, 20, ${(dimMax * p).toFixed(3)})`
            : `rgba(15, 23, 42, ${(dimMax * p).toFixed(3)})`,
          pointerEvents: "none",
        },
      }) : null,
      // 前景剥离浮出高清大卡
      p > 0.01 ? el("div", {
        className: dark ? "kb-surface-dark-bg" : "kb-surface",
        dataset: { kouboFocusBox: "1", kouboSubject: "1" },
        style: Object.assign({
          position: "absolute",
          left: `${targetX.toFixed(1)}px`,
          top: `${targetY.toFixed(1)}px`,
          width: `${cardW}px`,
          height: cardH != null ? `${cardH}px` : "auto",
          borderRadius: `${radius}px`,
          background: opts.cardBg || (dark ? "#161B26" : "#FFFFFF"),
          color: dark ? "#F8FAFC" : "#111827",
          boxShadow: opts.shadow || (dark
            ? "0 38px 110px rgba(0,0,0,0.68), 0 0 0 2px rgba(255,255,255,0.12)"
            : "0 34px 96px rgba(15,23,42,0.28), 0 0 0 2px rgba(15,23,42,0.06)"),
          border: opts.ringColor ? `3px solid ${opts.ringColor}` : undefined,
          padding: opts.padding != null ? px(opts.padding) : "0px",
          opacity: clamp(p * 1.45, 0, 1).toFixed(3),
          transform: `translate3d(${dx.toFixed(1)}px, ${dy.toFixed(1)}px, 0) scale(${sc.toFixed(4)})`,
          transformOrigin: "50% 50%",
          zIndex: "24",
          overflow: "hidden",
        }, opts.cardStyle || {}),
      },
        opts.badge ? el("div", {
          style: {
            position: "absolute",
            left: "28px",
            top: "24px",
            zIndex: "30",
            background: accent,
            color: "#FFFFFF",
            fontSize: "26px",
            fontWeight: "900",
            padding: "8px 22px",
            borderRadius: "999px",
            boxShadow: "0 10px 26px rgba(0,0,0,0.22)",
          },
        }, String(opts.badge)) : null,
        pulloutNode,
      ) : null,
      opts.overlay || null,
    );
  }

  /**
   * 1d. UICleanCloseup — 去噪特写重绘容器（Vercel / Apple Keynote 招牌招式）
   * - 砍掉杂乱浏览器边框、侧边栏与无关表格，只保留核心开关/菜单/参数行，以手机小窗一眼看清的大字阶呈现
   */
  function uiCleanCloseup(opts = {}, ...children) {
    const p = easeSettle(clamp(Number(opts.progress != null ? opts.progress : 1), 0, 1));
    const dark = String(opts.polarity || "light").toLowerCase() === "dark";
    const width = px(opts.width != null ? opts.width : 1260);
    const height = opts.height != null ? px(opts.height) : "auto";
    const accent = opts.accentColor || (dark ? "#34D399" : "#00B578");
    const bg = opts.bg || (dark ? "#131924" : "#FFFFFF");
    const ink = dark ? "#F8FAFC" : "#111827";
    const radius = Number(opts.radius != null ? opts.radius : 28);

    const headBar = (opts.title || opts.badge) ? el("div", {
      style: {
        display: "flex",
        alignItems: "center",
        justifyContent: "space-between",
        padding: "24px 36px",
        borderBottom: dark ? "1px solid rgba(255,255,255,0.08)" : "1px solid rgba(15,23,42,0.08)",
        background: dark ? "rgba(255,255,255,0.03)" : "rgba(15,23,42,0.02)",
      },
    },
      el("div", { style: { display: "flex", alignItems: "center", gap: "14px" } },
        el("span", { style: { width: "14px", height: "14px", borderRadius: "50%", background: accent } }),
        opts.title ? el("div", { style: { fontSize: "34px", fontWeight: "800", color: ink, letterSpacing: "-0.015em" } }, String(opts.title)) : null,
      ),
      opts.badge ? el("div", {
        style: {
          background: accent,
          color: "#FFFFFF",
          fontSize: "26px",
          fontWeight: "900",
          padding: "8px 22px",
          borderRadius: "999px",
        },
      }, String(opts.badge)) : null,
    ) : null;

    let cursorNode = null;
    if (opts.cursor && opts.cursor.opacity > 0.01) {
      const c = opts.cursor;
      cursorNode = el("div", {
        style: {
          position: "absolute",
          left: `${Number(c.x || 0).toFixed(1)}px`,
          top: `${Number(c.y || 0).toFixed(1)}px`,
          width: "42px",
          height: "42px",
          pointerEvents: "none",
          zIndex: "90",
          opacity: clamp(Number(c.opacity), 0, 1).toFixed(3),
          transform: `scale(${c.pressed ? 0.84 : 1})`,
          transformOrigin: "4px 4px",
          filter: "drop-shadow(0 8px 16px rgba(0,0,0,0.42))",
        },
      },
        svg("svg", { width: "42", height: "42", viewBox: "0 0 28 28", fill: "none" },
          svg("path", { d: "M4 2.5L4 23.2L9.4 18.0L13.3 25.5L16.7 23.8L12.8 16.3L20.6 16.3L4 2.5Z", fill: "#FFFFFF", stroke: "#0F172A", "stroke-width": "2.2", "stroke-linejoin": "round" }),
        ),
      );
    }

    return el("div", {
      className: opts.className || "kb-ui-clean-closeup",
      dataset: {
        kouboUiFocus: "clean_closeup",
        kouboFocusBox: "1",
        kouboSubject: "1",
      },
      style: Object.assign({
        position: "relative",
        width,
        height,
        background: bg,
        color: ink,
        borderRadius: `${radius}px`,
        boxShadow: opts.shadow || (dark ? "0 34px 96px rgba(0,0,0,0.58)" : "0 26px 76px rgba(15,23,42,0.16)"),
        border: dark ? "1px solid rgba(255,255,255,0.10)" : "1px solid rgba(15,23,42,0.08)",
        overflow: "hidden",
        opacity: clamp(p * 1.4, 0, 1).toFixed(3),
        transform: `translate3d(0, ${lerp(24, 0, p).toFixed(1)}px, 0) scale(${lerp(0.96, 1.0, p).toFixed(4)})`,
      }, opts.style || {}),
    },
      headBar,
      el("div", { style: Object.assign({ position: "relative", padding: opts.padding || "34px 40px" }, opts.bodyStyle || {}) }, ...children),
      cursorNode,
    );
  }

  /**
   * 1e. UISpotlightCrop — 局部大构图 + 聚光灯压暗容器（稳如磐石零变焦，适合展示区域与整体关系）
   * - 直接以足够清晰的大裁切倍率呈现真实界面（手机小窗清晰可读），随后平滑压暗其余 80% 区域只点亮目标区
   */
  function uiSpotlightCrop(opts = {}) {
    const w = Math.max(1, Number(opts.width != null ? opts.width : (_stageW || 1920)));
    const h = Math.max(1, Number(opts.height != null ? opts.height : (_stageH || 1080)));
    const cropScale = Math.max(1.0, Number(opts.cropScale != null ? opts.cropScale : 1.55));
    const fx = clamp(Number(opts.cropFocusX != null ? opts.cropFocusX : 0.5), 0, 1);
    const fy = clamp(Number(opts.cropFocusY != null ? opts.cropFocusY : 0.5), 0, 1);
    const p = easeSettle(clamp(Number(opts.progress != null ? opts.progress : 1), 0, 1));
    const dimAmount = clamp(Number(opts.dimAmount != null ? opts.dimAmount : 0.58), 0, 0.90);
    const edgeClamp = opts.edgeClamp !== false;

    let tx = w * (0.5 - fx * cropScale);
    let ty = h * (0.5 - fy * cropScale);
    if (edgeClamp && cropScale >= 1.0) {
      tx = clamp(tx, w * (1 - cropScale), 0);
      ty = clamp(ty, h * (1 - cropScale), 0);
    }

    const contentNode = opts.content || (opts.src ? el("img", {
      src: resolveAsset(opts.src),
      style: Object.assign({ width: "100%", height: "100%", objectFit: opts.fit || "contain", background: opts.imgBg || "#FFFFFF", display: "block" }, opts.imgStyle || {}),
    }) : null);

    let spotOverlay = null;
    if (opts.spotRect && p > 0.01 && dimAmount > 0.005) {
      const rc = opts.spotRect;
      const sx = Math.abs(rc.x) <= 1.05 && Math.abs(rc.w) <= 1.05 ? rc.x * w : Number(rc.x || 0);
      const sy = Math.abs(rc.y) <= 1.05 && Math.abs(rc.h) <= 1.05 ? rc.y * h : Number(rc.y || 0);
      const swR = Math.abs(rc.w) <= 1.05 ? rc.w * w : Number(rc.w || 260);
      const shR = Math.abs(rc.h) <= 1.05 ? rc.h * h : Number(rc.h || 100);
      const sr = Number(rc.r != null ? rc.r : 14);
      const maskId = "kb-usc-" + String(opts.id || "s").replace(/[^a-zA-Z0-9_-]/g, "") + "-" + Math.round(sx) + "-" + Math.round(sy);
      const feather = Number(opts.feather != null ? opts.feather : 6);
      const invStroke = 1 / Math.pow(Math.max(1, cropScale), 0.45);
      spotOverlay = svg("svg", {
        viewBox: `0 0 ${w} ${h}`,
        width: String(w),
        height: String(h),
        style: { position: "absolute", inset: "0", pointerEvents: "none", zIndex: "55" },
      },
        svg("defs", {},
          feather > 0 ? svg("filter", { id: maskId + "-f" }, svg("feGaussianBlur", { stdDeviation: (feather * 0.45).toFixed(1) })) : null,
          svg("mask", { id: maskId },
            svg("rect", { x: 0, y: 0, width: w, height: h, fill: "#FFFFFF" }),
            svg("g", feather > 0 ? { filter: `url(#${maskId}-f)` } : {},
              svg("rect", { x: sx.toFixed(1), y: sy.toFixed(1), width: swR.toFixed(1), height: shR.toFixed(1), rx: sr, ry: sr, fill: "#000000" }),
            ),
          ),
        ),
        svg("rect", {
          x: 0, y: 0, width: w, height: h,
          fill: opts.veilColor || "#090C12",
          "fill-opacity": (dimAmount * p).toFixed(3),
          mask: `url(#${maskId})`,
        }),
        opts.ringColor ? svg("rect", {
          x: (sx - 2).toFixed(1), y: (sy - 2).toFixed(1),
          width: (swR + 4).toFixed(1), height: (shR + 4).toFixed(1),
          rx: sr + 2, ry: sr + 2,
          fill: "none",
          stroke: opts.ringColor,
          "stroke-width": (Number(opts.ringWidth || 3.5) * invStroke).toFixed(2),
          opacity: p.toFixed(3),
        }) : null,
      );
    }

    return el("div", {
      className: opts.className || "kb-ui-spotlight-crop",
      dataset: {
        kouboUiFocus: "spotlight_crop",
        kouboFocusZoom: cropScale.toFixed(3),
        kouboFocusBox: "1",
        kouboSubject: "1",
        kouboOwnsCamera: "1",
      },
      style: Object.assign({
        position: "relative",
        width: `${w}px`,
        height: `${h}px`,
        overflow: "hidden",
        borderRadius: opts.borderRadius != null ? px(opts.borderRadius) : undefined,
        background: opts.background || "#0D1117",
        boxShadow: opts.boxShadow || undefined,
      }, opts.style || {}),
    },
      el("div", {
        style: {
          position: "absolute",
          left: "0",
          top: "0",
          width: `${w}px`,
          height: `${h}px`,
          transformOrigin: "0 0",
          transform: `translate3d(${tx.toFixed(2)}px, ${ty.toFixed(2)}px, 0) scale(${cropScale.toFixed(5)})`,
        },
      }, contentNode, spotOverlay),
      opts.overlay || null,
    );
  }

  /**
   * 1f. ChartTrackTour — 单次进局 · 轨道平移高亮漫游（横屏多组柱状图/长表格防晕神技）
   * - 仅在开局做 1 次干脆推近至手机一眼直读的大倍率（默认 2.25x），随后放大倍率 100% 锁死不动；
   * - 随口播各数据节点，镜头沿轨道平稳横移/竖移滑过每个 stop（提前 panDur 起跑，刚好在 stop.at 毫秒稳停落位）；
   * - 同步将像素级圆角聚光孔平滑过渡到当前柱组，并在安全高对比视区弹出大号落稳读数标签（绝不压底部字幕）。
   */
  function chartTrackTour(opts = {}) {
    const w = Math.max(1, Number(opts.width != null ? opts.width : (_stageW || 1920)));
    const h = Math.max(1, Number(opts.height != null ? opts.height : (_stageH || 1080)));
    const localT = Number(opts.localT != null ? opts.localT : 0);
    const overviewDur = Math.max(0, Number(opts.overviewDur != null ? opts.overviewDur : 0.45));
    const enterDur = Math.max(0.18, Number(opts.enterDur != null ? opts.enterDur : 0.42));
    const panDur = Math.max(0.16, Number(opts.panDur != null ? opts.panDur : 0.36));
    const targetZoom = Math.max(1.65, Number(opts.zoom != null ? opts.zoom : 2.25));
    const edgeClamp = opts.edgeClamp !== false;
    const stops = Array.isArray(opts.stops) && opts.stops.length
      ? opts.stops
      : [{ id: "s0", at: overviewDur + enterDur, focusX: 0.5, focusY: 0.5, spotRect: { x: 0.25, y: 0.2, w: 0.5, h: 0.6, r: 16 } }];

    const s0 = stops[0];
    const enterEnd = overviewDur + enterDur;
    let curZoom = 1.0;
    let curFx = 0.5;
    let curFy = 0.5;
    let curSpot = null;
    let spotAlpha = 0.0;
    let activeIdx = -1;
    let activeArriveP = 0.0;

    if (localT < overviewDur) {
      curZoom = 1.0;
      curFx = 0.5;
      curFy = 0.5;
      spotAlpha = 0.0;
      activeIdx = -1;
    } else if (localT < enterEnd) {
      const ep = cameraEase(localT, overviewDur, enterDur);
      curZoom = lerp(1.0, targetZoom, ep);
      curFx = lerp(0.5, clamp(Number(s0.focusX != null ? s0.focusX : 0.5), 0.05, 0.95), ep);
      curFy = lerp(0.5, clamp(Number(s0.focusY != null ? s0.focusY : 0.5), 0.05, 0.95), ep);
      curSpot = s0.spotRect || null;
      spotAlpha = clamp((ep - 0.15) / 0.85, 0, 1);
      activeIdx = 0;
      activeArriveP = ep;
    } else {
      // 倍率完全锁死，仅做平稳轨道平移，零来回缩放晕动
      curZoom = targetZoom;
      activeIdx = 0;
      let prev = s0;
      let next = s0;
      let segP = 1.0;

      for (let i = 1; i < stops.length; i++) {
        const stStop = stops[i];
        const landAt = Number(stStop.at != null ? stStop.at : (enterEnd + i * 2.2));
        const dur = Math.max(0.14, Number(stStop.panDur != null ? stStop.panDur : panDur));
        const startPan = Math.max(enterEnd, landAt - dur);
        if (localT >= landAt) {
          prev = stStop;
          next = stStop;
          segP = 1.0;
          activeIdx = i;
        } else if (localT > startPan) {
          prev = stops[i - 1];
          next = stStop;
          segP = easeSettle(clamp((localT - startPan) / Math.max(0.001, landAt - startPan), 0, 1));
          activeIdx = segP >= 0.45 ? i : i - 1;
          break;
        } else {
          break;
        }
      }

      curFx = lerp(
        clamp(Number(prev.focusX != null ? prev.focusX : 0.5), 0.05, 0.95),
        clamp(Number(next.focusX != null ? next.focusX : 0.5), 0.05, 0.95),
        segP,
      );
      curFy = lerp(
        clamp(Number(prev.focusY != null ? prev.focusY : 0.5), 0.05, 0.95),
        clamp(Number(next.focusY != null ? next.focusY : 0.5), 0.05, 0.95),
        segP,
      );
      if (prev.spotRect && next.spotRect) {
        curSpot = {
          x: lerp(Number(prev.spotRect.x || 0), Number(next.spotRect.x || 0), segP),
          y: lerp(Number(prev.spotRect.y || 0), Number(next.spotRect.y || 0), segP),
          w: lerp(Number(prev.spotRect.w || 0.2), Number(next.spotRect.w || 0.2), segP),
          h: lerp(Number(prev.spotRect.h || 0.5), Number(next.spotRect.h || 0.5), segP),
          r: lerp(Number(prev.spotRect.r != null ? prev.spotRect.r : 16), Number(next.spotRect.r != null ? next.spotRect.r : 16), segP),
        };
      } else {
        curSpot = next.spotRect || prev.spotRect || null;
      }
      spotAlpha = 1.0;
      activeArriveP = segP;
    }

    // 预留底部字幕安全区（将焦平面视觉中心轻微上提，保证图表横轴标签远离底部字幕）
    const safeCenterY = Number(opts.safeCenterY != null ? opts.safeCenterY : 0.44);
    let tx = w * (0.5 - curFx * curZoom);
    let ty = h * (safeCenterY - curFy * curZoom);
    if (edgeClamp && curZoom >= 1.0) {
      tx = clamp(tx, w * (1 - curZoom), 0);
      ty = clamp(ty, h * (1 - curZoom), 0);
    }

    const activeStop = activeIdx >= 0 ? stops[activeIdx] : null;
    const dimAmt = clamp(Number((activeStop && activeStop.dimAmount != null) ? activeStop.dimAmount : (opts.dimAmount != null ? opts.dimAmount : 0.56)), 0, 0.88);
    const ringColor = (activeStop && activeStop.ringColor) || opts.ringColor || "#2563EB";
    const veilColor = opts.veilColor || "#0B1120";

    const contentNode = opts.content || (opts.src ? el("img", {
      src: resolveAsset(opts.src),
      dataset: { kouboUiScreen: "1" },
      style: Object.assign({
        width: "100%",
        height: "100%",
        objectFit: opts.fit || "contain",
        background: opts.imgBg || "#FFFFFF",
        display: "block",
      }, opts.imgStyle || {}),
    }) : null);

    let spotOverlay = null;
    if (curSpot && spotAlpha > 0.01 && dimAmt > 0.005) {
      const sx = Math.abs(curSpot.x) <= 1.05 && Math.abs(curSpot.w) <= 1.05 ? curSpot.x * w : Number(curSpot.x || 0);
      const sy = Math.abs(curSpot.y) <= 1.05 && Math.abs(curSpot.h) <= 1.05 ? curSpot.y * h : Number(curSpot.y || 0);
      const swR = Math.abs(curSpot.w) <= 1.05 ? curSpot.w * w : Number(curSpot.w || 260);
      const shR = Math.abs(curSpot.h) <= 1.05 ? curSpot.h * h : Number(curSpot.h || 180);
      const sr = Number(curSpot.r != null ? curSpot.r : 14);
      const maskId = "kb-ctt-" + String(opts.id || "tour").replace(/[^a-zA-Z0-9_-]/g, "") + "-" + Math.round(sx) + "-" + Math.round(sy);
      const invStroke = 1 / Math.pow(Math.max(1, curZoom), 0.55);
      spotOverlay = svg("svg", {
        viewBox: `0 0 ${w} ${h}`,
        width: String(w),
        height: String(h),
        style: { position: "absolute", inset: "0", pointerEvents: "none", zIndex: "55" },
      },
        svg("defs", {},
          svg("mask", { id: maskId },
            svg("rect", { x: 0, y: 0, width: w, height: h, fill: "#FFFFFF" }),
            svg("rect", { x: sx.toFixed(1), y: sy.toFixed(1), width: swR.toFixed(1), height: shR.toFixed(1), rx: sr, ry: sr, fill: "#000000" }),
          ),
        ),
        svg("rect", {
          x: 0, y: 0, width: w, height: h,
          fill: veilColor,
          "fill-opacity": (dimAmt * spotAlpha).toFixed(3),
          mask: `url(#${maskId})`,
        }),
        ringColor ? svg("rect", {
          x: (sx - 2).toFixed(1), y: (sy - 2).toFixed(1),
          width: (swR + 4).toFixed(1), height: (shR + 4).toFixed(1),
          rx: sr + 2, ry: sr + 2,
          fill: "none",
          stroke: ringColor,
          "stroke-width": (Number(opts.ringWidth || 4.0) * invStroke).toFixed(2),
          opacity: spotAlpha.toFixed(3),
        }) : null,
      );
    }

    // 高清破屏读数卡（自动避开当前柱组与底部字幕，落稳即读）
    let calloutNode = null;
    if (activeStop && activeStop.callout && activeArriveP > 0.15) {
      const co = activeStop.callout;
      const coP = easeSettle(clamp((activeArriveP - 0.15) / 0.85, 0, 1));
      const accent = co.accent || ringColor || "#2563EB";
      const isDark = opts.theme === "dark";
      const side = (co.side && co.side !== "auto") ? co.side : (curFx <= 0.5 ? "right" : "left");
      const cardBg = isDark ? "rgba(15, 23, 42, 0.94)" : "rgba(255, 255, 255, 0.96)";
      const titleCol = isDark ? "#F8FAFC" : "#0F172A";
      const subCol = isDark ? "#94A3B8" : "#475569";

      // 若指定 numValue 则支持“提前起跑、开口落稳”滚数，确保到达 stop.at 时 100% 定格终值
      let displayVal = String(co.value != null ? co.value : "");
      if (co.numValue != null && Number.isFinite(Number(co.numValue))) {
        const dec = Number(co.decimals != null ? co.decimals : 1);
        const curNum = Number(co.numValue) * coP;
        displayVal = `${co.prefix || ""}${curNum.toFixed(dec)}${co.suffix || ""}`;
      }

      calloutNode = el("div", {
        dataset: { kouboFocusBox: "1", kouboSubject: "1" },
        style: Object.assign({
          position: "absolute",
          top: "52px",
          left: side === "left" ? "58px" : "auto",
          right: side === "left" ? "auto" : "58px",
          minWidth: "340px",
          maxWidth: "520px",
          padding: "24px 30px",
          borderRadius: "20px",
          background: cardBg,
          border: `1.5px solid ${isDark ? "rgba(148,163,184,0.24)" : "rgba(15,23,42,0.10)"}`,
          borderLeft: `7px solid ${accent}`,
          boxShadow: isDark ? "0 24px 60px rgba(0,0,0,0.55)" : "0 24px 60px rgba(15,23,42,0.18)",
          opacity: coP.toFixed(3),
          transform: `translate3d(0, ${lerp(18, 0, coP).toFixed(1)}px, 0)`,
          zIndex: "70",
          fontFamily: "var(--kb-font-sans)",
        }, co.style || {}),
      },
        co.eyebrow ? el("div", {
          style: { fontSize: "24px", fontWeight: "700", color: subCol, letterSpacing: "0.02em", marginBottom: "8px" },
        }, co.eyebrow) : null,
        el("div", {
          style: {
            display: "flex",
            alignItems: "baseline",
            gap: "16px",
            flexWrap: "wrap",
          },
        },
          displayVal ? el("div", {
            style: {
              fontSize: `${Number(co.valueSize || 84)}px`,
              fontWeight: "900",
              lineHeight: "1.02",
              color: accent,
              fontVariantNumeric: "tabular-nums",
            },
          }, displayVal) : null,
          co.unit ? el("div", {
            style: { fontSize: "28px", fontWeight: "700", color: titleCol },
          }, co.unit) : null,
        ),
        co.delta ? el("div", {
          style: {
            marginTop: "12px",
            display: "inline-block",
            padding: "6px 14px",
            borderRadius: "999px",
            background: isDark ? "rgba(37,99,235,0.22)" : "rgba(37,99,235,0.10)",
            color: accent,
            fontSize: "24px",
            fontWeight: "800",
          },
        }, co.delta) : null,
      );
    }

    // 顶部进度指示胶囊（无侵入交代 1/4 -> 4/4 当前漫游进度）
    let railNode = null;
    if (opts.showStopRail !== false && stops.length > 1 && activeIdx >= 0) {
      const isDark = opts.theme === "dark";
      railNode = el("div", {
        style: {
          position: "absolute",
          top: "52px",
          left: (activeStop && activeStop.callout && ((activeStop.callout.side === "left") || (activeStop.callout.side !== "right" && curFx > 0.5))) ? "auto" : "58px",
          right: (activeStop && activeStop.callout && ((activeStop.callout.side === "left") || (activeStop.callout.side !== "right" && curFx > 0.5))) ? "58px" : "auto",
          display: "flex",
          alignItems: "center",
          gap: "10px",
          padding: "10px 18px",
          borderRadius: "999px",
          background: isDark ? "rgba(15,23,42,0.86)" : "rgba(255,255,255,0.92)",
          border: `1px solid ${isDark ? "rgba(255,255,255,0.14)" : "rgba(15,23,42,0.10)"}`,
          boxShadow: "0 10px 28px rgba(0,0,0,0.14)",
          zIndex: "68",
          fontFamily: "var(--kb-font-sans)",
        },
      }, ...stops.map((stItem, idx) => {
        const isAct = idx === activeIdx;
        const isDone = idx < activeIdx;
        const lbl = stItem.shortLabel || stItem.id || `${idx + 1}`;
        return el("div", {
          style: {
            padding: isAct ? "5px 14px" : "4px 10px",
            borderRadius: "999px",
            fontSize: "22px",
            fontWeight: isAct ? "800" : "600",
            background: isAct ? ringColor : (isDone ? (isDark ? "rgba(148,163,184,0.22)" : "rgba(15,23,42,0.08)") : "transparent"),
            color: isAct ? "#FFFFFF" : (isDone ? (isDark ? "#E2E8F0" : "#334155") : (isDark ? "#64748B" : "#94A3B8")),
          },
        }, lbl);
      }));
    }

    return el("div", {
      className: opts.className || "kb-chart-track-tour",
      dataset: {
        kouboUiFocus: "chart_tour",
        kouboFocusZoom: curZoom.toFixed(3),
        kouboZoomTransitions: "1",
        kouboActiveStop: activeStop ? String(activeStop.id || activeIdx) : "overview",
        kouboFocusBox: "1",
        kouboSubject: "1",
        kouboOwnsCamera: "1",
      },
      style: Object.assign({
        position: "relative",
        width: `${w}px`,
        height: `${h}px`,
        overflow: "hidden",
        background: opts.background || "#FFFFFF",
      }, opts.style || {}),
    },
      el("div", {
        style: {
          position: "absolute",
          left: "0",
          top: "0",
          width: `${w}px`,
          height: `${h}px`,
          transformOrigin: "0 0",
          transform: `translate3d(${tx.toFixed(2)}px, ${ty.toFixed(2)}px, 0) scale(${curZoom.toFixed(5)})`,
        },
      }, contentNode, spotOverlay),
      railNode,
      calloutNode,
      opts.overlay || null,
    );
  }

  /**
   * 1g. UISliceRelay — 真界面底证 · 核心行破屏放大接力切片（0 缩放晕眩 × 100% 手机大字直读）
   * - 真实软件界面/录屏帧柔化压暗作底层出处证明（绝不让芝麻小字与主视觉抢焦点）；
   * - 嘴里说到哪个模型/参数/选项，对应行直接以 64-92px 高对比大字切片落位到画面黄金视觉走廊；
   * - 支持连续多行平滑接力（已讲行退暗收拢参考，当前行高亮放大立住）及下方对比扩展区平滑让位，彻底杜绝黑屏空洞干等。
   */
  function uiSliceRelay(opts = {}) {
    const w = Math.max(1, Number(opts.width != null ? opts.width : (_stageW || 1920)));
    const h = Math.max(1, Number(opts.height != null ? opts.height : (_stageH || 1080)));
    const isLight = opts.theme === "light";
    const bgSrc = opts.bgSrc || opts.src || "";
    const bgBlur = Number(opts.bgBlur != null ? opts.bgBlur : 6);
    const bgOpacity = clamp(Number(opts.bgOpacity != null ? opts.bgOpacity : 0.28), 0, 0.85);
    const bgScale = Number(opts.bgScale != null ? opts.bgScale : 1.06);
    const slices = Array.isArray(opts.slices) ? opts.slices : [];
    const footerNode = opts.footer || null;
    const footerProgress = clamp(Number(opts.footerProgress != null ? opts.footerProgress : (footerNode ? 1 : 0)), 0, 1);
    const corridorWidth = Math.min(w - 140, Number(opts.corridorWidth || 1380));

    // 底证层（显式标注 data-koubo-ui-backdrop='1'，提供真实软件环境感而不与前景大字切片竞争）
    const backdropEl = opts.bgNode || (bgSrc ? el("img", {
      src: resolveAsset(bgSrc),
      style: {
        width: "100%",
        height: "100%",
        objectFit: "cover",
        filter: `blur(${bgBlur.toFixed(1)}px) brightness(${(isLight ? 0.92 : 0.55).toFixed(2)})`,
        transform: `scale(${bgScale.toFixed(3)})`,
        opacity: bgOpacity.toFixed(3),
        display: "block",
      },
    }) : null);

    const visibleSlices = slices.filter((sl) => sl && Number(sl.progress != null ? sl.progress : 1) > 0.01);
    const sliceEls = visibleSlices.map((sl) => {
      const p = easeSettle(clamp(Number(sl.progress != null ? sl.progress : 1), 0, 1));
      const isAct = sl.active !== false;
      const accent = sl.accent || "#38BDF8";
      const bgCard = isLight
        ? (isAct ? "#FFFFFF" : "rgba(255,255,255,0.72)")
        : (isAct ? "rgba(17, 24, 39, 0.96)" : "rgba(17, 24, 39, 0.58)");
      const borderCol = isAct
        ? accent
        : (isLight ? "rgba(15,23,42,0.12)" : "rgba(148,163,184,0.18)");
      const titleCol = isLight ? "#0F172A" : "#F8FAFC";
      const subCol = isLight ? "#475569" : "#94A3B8";
      const rowScale = isAct ? lerp(0.94, 1.0, p) : 0.96;
      const rowOpacity = (isAct ? 1.0 : Number(sl.dimOpacity != null ? sl.dimOpacity : 0.44)) * p;

      return el("div", {
        dataset: isAct ? { kouboFocusBox: "1", kouboSubject: "1" } : undefined,
        style: {
          width: "100%",
          padding: isAct ? "28px 40px" : "18px 34px",
          borderRadius: "22px",
          background: bgCard,
          border: `${isAct ? 2.5 : 1}px solid ${borderCol}`,
          borderLeft: `${isAct ? 9 : 4}px solid ${accent}`,
          boxShadow: isAct
            ? (isLight ? "0 24px 64px rgba(15,23,42,0.16)" : "0 28px 72px rgba(0,0,0,0.58)")
            : "none",
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          gap: "28px",
          opacity: rowOpacity.toFixed(3),
          transform: `translate3d(0, ${lerp(22, 0, p).toFixed(1)}px, 0) scale(${rowScale.toFixed(4)})`,
          fontFamily: "var(--kb-font-sans)",
        },
      },
        el("div", { style: { display: "flex", flexDirection: "column", gap: "8px", minWidth: "0" } },
          el("div", { style: { display: "flex", alignItems: "center", gap: "16px", flexWrap: "wrap" } },
            el("div", {
              style: {
                fontSize: `${isAct ? Number(sl.titleSize || 50) : 34}px`,
                fontWeight: "900",
                color: titleCol,
                lineHeight: "1.12",
                letterSpacing: "-0.01em",
              },
            }, String(sl.title || "")),
            sl.badge ? el("span", {
              style: {
                padding: "6px 16px",
                borderRadius: "999px",
                background: isAct ? accent : (isLight ? "rgba(15,23,42,0.08)" : "rgba(148,163,184,0.18)"),
                color: isAct ? (sl.badgeTextColor || "#0B1120") : subCol,
                fontSize: isAct ? "22px" : "19px",
                fontWeight: "800",
              },
            }, String(sl.badge)) : null,
          ),
          sl.subtitle ? el("div", {
            style: {
              fontSize: isAct ? "26px" : "22px",
              fontWeight: "600",
              color: subCol,
              lineHeight: "1.25",
            },
          }, String(sl.subtitle)) : null,
        ),
        sl.value != null ? el("div", {
          style: {
            display: "flex",
            flexDirection: "column",
            alignItems: "flex-end",
            flexShrink: "0",
          },
        },
          el("div", {
            style: {
              fontSize: `${isAct ? Number(sl.valueSize || 74) : 44}px`,
              fontWeight: "900",
              color: isAct ? accent : subCol,
              lineHeight: "1.0",
              fontVariantNumeric: "tabular-nums",
            },
          }, String(sl.value)),
          sl.valueNote ? el("div", {
            style: {
              marginTop: "6px",
              fontSize: "22px",
              fontWeight: "700",
              color: subCol,
            },
          }, String(sl.valueNote)) : null,
        ) : null,
      );
    });

    // 黄金视觉走廊（严格停留在字幕上方安全区域，当下方出现对比扩展区时平滑上移让位，永不留大片黑洞）
    const shiftUp = footerNode ? lerp(0, Number(opts.footerLiftPx || 44), easeSettle(footerProgress)) : 0;

    return el("div", {
      className: opts.className || "kb-ui-slice-relay",
      dataset: {
        kouboUiFocus: "slice_relay",
        kouboFocusZoom: "2.400",
        kouboZoomTransitions: "0",
        kouboFocusBox: "1",
        kouboSubject: "1",
        kouboOwnsCamera: "1",
      },
      style: Object.assign({
        position: "relative",
        width: `${w}px`,
        height: `${h}px`,
        overflow: "hidden",
        background: opts.background || (isLight ? "#F8FAFC" : "#0B1120"),
        fontFamily: "var(--kb-font-sans)",
      }, opts.style || {}),
    },
      backdropEl ? el("div", {
        dataset: { kouboUiBackdrop: "1", kouboBgDeco: "1" },
        style: { position: "absolute", inset: "0", pointerEvents: "none", zIndex: "1" },
      }, backdropEl) : null,
      el("div", {
        style: {
          position: "absolute",
          inset: "0",
          background: isLight
            ? "radial-gradient(ellipse 90% 85% at 50% 44%, rgba(248,250,252,0.58) 0%, rgba(241,245,249,0.88) 100%)"
            : "radial-gradient(ellipse 90% 85% at 50% 44%, rgba(11,17,32,0.45) 0%, rgba(7,11,20,0.84) 100%)",
          pointerEvents: "none",
          zIndex: "2",
        },
      }),
      el("div", {
        style: {
          position: "absolute",
          left: "50%",
          top: "0",
          bottom: `${Number(opts.subtitleSafeBottom || 156)}px`,
          width: `${corridorWidth}px`,
          transform: `translate3d(-50%, ${(-shiftUp).toFixed(1)}px, 0)`,
          display: "flex",
          flexDirection: "column",
          justifyContent: "center",
          gap: "20px",
          zIndex: "10",
        },
      },
        opts.header ? el("div", {
          style: {
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            marginBottom: "4px",
          },
        },
          el("div", {
            style: {
              fontSize: "30px",
              fontWeight: "800",
              color: isLight ? "#334155" : "#CBD5E1",
              letterSpacing: "0.02em",
            },
          }, String(opts.header)),
          opts.provenance ? el("div", {
            style: {
              padding: "6px 16px",
              borderRadius: "999px",
              background: isLight ? "rgba(15,23,42,0.08)" : "rgba(148,163,184,0.16)",
              color: isLight ? "#475569" : "#CBD5E1",
              fontSize: "21px",
              fontWeight: "700",
            },
          }, String(opts.provenance)) : null,
        ) : null,
        ...sliceEls,
        footerNode && footerProgress > 0.02 ? el("div", {
          style: {
            marginTop: "8px",
            opacity: easeSettle(footerProgress).toFixed(3),
            transform: `translate3d(0, ${lerp(24, 0, easeSettle(footerProgress)).toFixed(1)}px, 0)`,
          },
        }, footerNode) : null,
      ),
      opts.overlay || null,
    );
  }

  /**
   * 2. Spotlight — 像素级圆角挖空局部聚光压暗（FredTalk kit v3：照亮目标行/按钮，绝不整屏糊白雾）
   * rects: [{ x, y, w, h, r: 16 }]（支持像素或 0..1 归一化坐标）
   */
  function spotlight(opts = {}) {
    const amount = clamp(Number(opts.amount != null ? opts.amount : 0.62), 0, 0.92);
    const p = clamp(Number(opts.progress != null ? opts.progress : 1), 0, 1);
    const effAlpha = amount * p;
    if (effAlpha <= 0.005) return null;
    const sw = _stageW || 1920;
    const sh = _stageH || 1080;
    const rawRects = Array.isArray(opts.rects) ? opts.rects : (opts.rect ? [opts.rect] : []);
    const maskId = "kb-spot-" + String(opts.id || "main").replace(/[^a-zA-Z0-9_-]/g, "");
    const blurPx = Number(opts.feather != null ? opts.feather : 8);
    const holes = [];
    const rings = [];
    for (let i = 0; i < rawRects.length; i++) {
      const rc = rawRects[i];
      if (!rc) continue;
      const x = Math.abs(rc.x) <= 1.05 && Math.abs(rc.w) <= 1.05 ? rc.x * sw : Number(rc.x || 0);
      const y = Math.abs(rc.y) <= 1.05 && Math.abs(rc.h) <= 1.05 ? rc.y * sh : Number(rc.y || 0);
      const w = Math.abs(rc.w) <= 1.05 ? rc.w * sw : Number(rc.w || 200);
      const h = Math.abs(rc.h) <= 1.05 ? rc.h * sh : Number(rc.h || 80);
      const r = Number(rc.r != null ? rc.r : 18);
      holes.push(svg("rect", { x: x.toFixed(1), y: y.toFixed(1), width: w.toFixed(1), height: h.toFixed(1), rx: r, ry: r, fill: "#000000" }));
      if (opts.ringColor) {
        rings.push(svg("rect", {
          x: (x - 2).toFixed(1), y: (y - 2).toFixed(1),
          width: (w + 4).toFixed(1), height: (h + 4).toFixed(1),
          rx: r + 2, ry: r + 2, fill: "none",
          stroke: opts.ringColor, "stroke-width": Number(opts.ringWidth || 3),
          "stroke-dasharray": opts.dashed ? "12 8" : undefined,
          opacity: p.toFixed(3),
        }));
      }
    }
    const defs = svg("defs", {},
      blurPx > 0 ? svg("filter", { id: maskId + "-f" }, svg("feGaussianBlur", { stdDeviation: (blurPx * 0.5).toFixed(1) })) : null,
      svg("mask", { id: maskId },
        svg("rect", { x: 0, y: 0, width: sw, height: sh, fill: "#FFFFFF" }),
        svg("g", blurPx > 0 ? { filter: `url(#${maskId}-f)` } : {}, ...holes),
      ),
    );
    return svg("svg", {
      viewBox: `0 0 ${sw} ${sh}`,
      width: String(sw),
      height: String(sh),
      style: {
        position: "absolute", inset: "0", pointerEvents: "none",
        zIndex: String(opts.zIndex != null ? opts.zIndex : 45),
      },
    },
      defs,
      svg("rect", { x: 0, y: 0, width: sw, height: sh, fill: opts.veilColor || "#090B10", "fill-opacity": effAlpha.toFixed(3), mask: `url(#${maskId})` }),
      ...rings,
    );
  }

  /**
   * 3. Handoff — 跨幕标准进出场容器（FredTalk kit v2：清晰建立、干净退场、绝不留残字叠字）
   */
  function handoff(node, localT, duration, opts = {}) {
    const enterKind = String(opts.enter || "settle").toLowerCase();
    const exitKind = String(opts.exit || "none").toLowerCase();
    const enterDur = Math.max(0.04, Number(opts.enterDur != null ? opts.enterDur : 0.36));
    const exitDur = Math.max(0.04, Number(opts.exitDur != null ? opts.exitDur : 0.28));
    const delay = Number(opts.delay || 0);
    const ep = enterKind === "cut" ? (localT >= delay ? 1 : 0) : settle(localT, delay, enterDur);
    const exitStart = Math.max(delay + enterDur, Number(duration || 4) - exitDur);
    const xp = exitKind === "none" ? 0 : glide(localT, exitStart, exitDur);

    let op = 1;
    let tx = 0;
    let ty = 0;
    let sc = 1;
    let clip = "";

    if (enterKind === "fade") {
      op *= ep;
    } else if (enterKind === "settle" || enterKind === "rise") {
      op *= clamp(ep * 1.35, 0, 1);
      ty += lerp(Number(opts.risePx || 28), 0, ep);
    } else if (enterKind === "grow") {
      op *= clamp(ep * 1.35, 0, 1);
      sc *= lerp(0.92, 1.0, ep);
    } else if (enterKind === "wipe_right") {
      const wp = wipe(localT, delay, enterDur);
      clip = `inset(0 ${((1 - wp) * 100).toFixed(2)}% 0 0)`;
    }

    if (xp > 0.001) {
      if (exitKind === "fade") op *= (1 - xp);
      else if (exitKind === "recede") { op *= (1 - xp); sc *= lerp(1.0, 0.94, xp); }
      else if (exitKind === "slide_left") { op *= (1 - xp); tx -= lerp(0, Number(opts.exitPx || 120), xp); }
      else if (exitKind === "slide_up") { op *= (1 - xp); ty -= lerp(0, Number(opts.exitPx || 80), xp); }
    }

    return el("div", {
      className: opts.className || "kb-handoff",
      style: Object.assign({
        position: "absolute", inset: "0",
        opacity: op.toFixed(3),
        transform: `translate3d(${tx.toFixed(1)}px, ${ty.toFixed(1)}px, 0) scale(${sc.toFixed(4)})`,
        transformOrigin: "50% 50%",
        clipPath: clip || undefined,
      }, opts.style || {}),
    }, node);
  }

  /**
   * 4. MaterialVerdict — “材料退后 → 结论立住”（背景素材平滑失焦压暗让位，前景结论字/白卡锐利无糊边）
   */
  function materialVerdict(opts = {}) {
    const p = easeSettle(clamp(Number(opts.progress != null ? opts.progress : 0), 0, 1));
    const polarity = String(opts.polarity || "dark").toLowerCase();
    const maxBlur = Number(opts.blurPx != null ? opts.blurPx : 14);
    const dimMax = Number(opts.dimOpacity != null ? opts.dimOpacity : (polarity === "light" ? 0.76 : 0.68));
    const blur = lerp(0, maxBlur, p);
    const sc = lerp(1.0, Number(opts.recedeScale != null ? opts.recedeScale : 0.97), p);
    const veilBg = polarity === "light"
      ? `rgba(255, 255, 255, ${(dimMax * p).toFixed(3)})`
      : `rgba(10, 12, 18, ${(dimMax * p).toFixed(3)})`;

    return el("div", {
      className: "kb-material-verdict",
      style: Object.assign({ position: "absolute", inset: "0", overflow: "hidden" }, opts.style || {}),
    },
      el("div", {
        style: {
          position: "absolute", inset: "0",
          filter: blur > 0.2 ? `blur(${blur.toFixed(1)}px)` : "none",
          transform: `scale(${(blur > 0.2 ? Math.max(sc, 1.03) : sc).toFixed(4)})`,
          transformOrigin: "50% 50%",
        },
      }, opts.material || null),
      p > 0.01 ? el("div", { style: { position: "absolute", inset: "0", background: veilBg, pointerEvents: "none" } }) : null,
      p > 0.01 && opts.verdict ? el("div", {
        style: {
          position: "absolute", inset: "0", zIndex: 20,
          display: "flex", alignItems: "center", justifyContent: "center",
          opacity: clamp(p * 1.25, 0, 1).toFixed(3),
          transform: `translate3d(0, ${lerp(24, 0, p).toFixed(1)}px, 0)`,
        },
      }, opts.verdict) : null,
    );
  }

  /**
   * 5. StrikeFlip — 痛点红线一笔划穿 / 3D 双面翻牌破立
   */
  function strikeFlip(opts = {}) {
    const mode = String(opts.mode || "strike").toLowerCase();
    const p = clamp(Number(opts.progress != null ? opts.progress : 0), 0, 1);
    if (mode === "flip3d") {
      const k = easeSettle(p);
      const deg = k * 180;
      const w = px(opts.width || 720);
      const h = px(opts.height || 440);
      return el("div", {
        style: Object.assign({ position: "relative", width: w, height: h, perspective: "1500px" }, opts.style || {}),
      },
        el("div", {
          style: {
            position: "relative", width: "100%", height: "100%",
            transformStyle: "preserve-3d",
            transform: `rotateY(${deg.toFixed(2)}deg)`,
          },
        },
          el("div", {
            className: "kb-surface",
            style: {
              position: "absolute", inset: "0", backfaceVisibility: "hidden",
              background: opts.frontBg || "#19191C", color: "#FFFFFF",
              display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", padding: "40px",
            },
          }, opts.front || null),
          el("div", {
            className: "kb-surface",
            style: {
              position: "absolute", inset: "0", backfaceVisibility: "hidden",
              transform: "rotateY(180deg)",
              background: opts.backBg || "#FFFFFF", color: "#19191C",
              display: "flex", flexDirection: "column", alignItems: "center", justifyContent: "center", padding: "40px",
            },
          }, opts.back || null),
        ),
      );
    }
    // 默认 strike 模式：锐利红线一笔划穿 + 旧项平滑退暗（直接插值终点坐标，杜绝 SVG non-scaling-stroke 虚线断节）
    const sk = easeSettle(p);
    const strokeCol = opts.strokeColor || "#EF4444";
    const strokeW = Number(opts.strokeWidth || 10);
    const dimOld = lerp(1.0, Number(opts.struckOpacity != null ? opts.struckOpacity : 0.36), sk);
    const x2 = lerp(0, 100, sk);
    const y2 = lerp(58, 42, sk);
    return el("div", {
      style: Object.assign({ position: "relative", display: "inline-flex", alignItems: "center", justifyContent: "center" }, opts.style || {}),
    },
      el("div", { style: { opacity: dimOld.toFixed(3) } }, opts.target || opts.label || ""),
      sk > 0.005 ? svg("svg", {
        viewBox: "0 0 100 100", preserveAspectRatio: "none",
        style: { position: "absolute", inset: "-8% -4%", width: "108%", height: "116%", pointerEvents: "none", overflow: "visible" },
      },
        svg("line", {
          x1: "0", y1: "58", x2: x2.toFixed(2), y2: y2.toFixed(2),
          stroke: strokeCol, "stroke-width": String(strokeW), "stroke-linecap": "round",
          "vector-effect": "non-scaling-stroke",
        }),
      ) : null,
    );
  }

  /**
   * 6. RealUIStage — 高保真 Mac 窗口 / 手机壳 / 真实光标点击与跨屏数据包容器（零塑料描边）
   */
  function realUIStage(opts = {}, ...children) {
    const kind = String(opts.kind || "mac_dark").toLowerCase();
    const isLight = kind === "mac_light" || kind === "phone_light";
    const isPhone = kind.startsWith("phone");
    const width = px(opts.width || (isPhone ? 430 : 1240));
    const height = opts.height ? px(opts.height) : "auto";
    const bg = opts.bg || (isLight ? "#FFFFFF" : "#212123");
    const barBg = opts.barBg || (isLight ? "#F4F4F6" : "#161618");
    const ink = isLight ? "#19191C" : "#F8FAFC";
    const radius = isPhone ? 46 : 28;
    const shadow = opts.shadow || (isLight ? "0 22px 54px rgba(0,0,0,0.14)" : "0 30px 76px rgba(0,0,0,0.52)");

    const header = isPhone
      ? el("div", {
          style: {
            height: "52px", display: "flex", alignItems: "center", justifyContent: "center",
            background: barBg, position: "relative", flexShrink: "0",
          },
        },
          el("div", { style: { width: "118px", height: "26px", borderRadius: "999px", background: "#0B0C0F" } }),
        )
      : el("div", {
          style: {
            height: "54px", padding: "0 24px", background: barBg,
            display: "flex", alignItems: "center", justifyContent: "space-between", flexShrink: "0",
          },
        },
          el("div", { style: { display: "flex", alignItems: "center", gap: "10px" } },
            el("span", { style: { width: "13px", height: "13px", borderRadius: "50%", background: opts.dot1 || "#8554E8" } }),
            el("span", { style: { width: "13px", height: "13px", borderRadius: "50%", background: opts.dot2 || "#A1A1AA" } }),
            el("span", { style: { width: "13px", height: "13px", borderRadius: "50%", background: opts.dot3 || "#E4E4E7" } }),
          ),
          opts.title ? el("div", { style: { fontSize: "20px", fontWeight: "600", color: isLight ? "#52525B" : "#A1A1AA" } }, String(opts.title)) : null,
          el("div", { style: { width: "54px" } }),
        );

    let cursorNode = null;
    if (opts.cursor && opts.cursor.opacity > 0.01) {
      const c = opts.cursor;
      cursorNode = el("div", {
        style: {
          position: "absolute", left: `${Number(c.x || 0).toFixed(1)}px`, top: `${Number(c.y || 0).toFixed(1)}px`,
          width: "38px", height: "38px", pointerEvents: "none", zIndex: 90,
          opacity: clamp(Number(c.opacity), 0, 1).toFixed(3),
          transform: `scale(${c.pressed ? 0.85 : 1})`, transformOrigin: "4px 4px",
          filter: "drop-shadow(0 8px 16px rgba(0,0,0,0.42))",
        },
      },
        svg("svg", { width: "38", height: "38", viewBox: "0 0 28 28", fill: "none" },
          svg("path", { d: "M4 2.5L4 23.2L9.4 18.0L13.3 25.5L16.7 23.8L12.8 16.3L20.6 16.3L4 2.5Z", fill: "#FFFFFF", stroke: "#111827", "stroke-width": "2.2", "stroke-linejoin": "round" }),
        ),
      );
    }

    return el("div", {
      dataset: { kouboSubject: "1" },
      style: Object.assign({
        position: "relative", width, height, background: bg, color: ink,
        borderRadius: `${radius}px`, boxShadow: shadow, overflow: "hidden",
        display: "flex", flexDirection: "column",
        border: isPhone ? "10px solid #19191C" : "none",
      }, opts.style || {}),
    },
      header,
      el("div", { style: Object.assign({ position: "relative", flex: "1", padding: opts.padding || "32px 38px" }, opts.bodyStyle || {}) }, ...children),
      cursorNode,
    );
  }

  /**
   * 7. PersistentLoopBar — 跨幕常驻未闭合悬念条（顶部累计胶囊 / 左侧实时打勾清单 / 左上角序号徽章）
   * 自带 data-koubo-loop-bar="1"，铁闸 2 精准识别为合法叙事悬念锚点而非 PPT 装饰页眉
   */
  function persistentLoopBar(items, activeIndex, opts = {}) {
    const variant = String(opts.variant || "top_rail").toLowerCase();
    const list = Array.isArray(items) ? items : [];
    const active = Number(activeIndex != null ? activeIndex : 0);
    const dark = opts.polarity === "dark";
    const accent = opts.accent || (dark ? "#D6BEFF" : "#8554E8");

    if (variant === "corner_badge") {
      const cur = list[clamp(active, 0, Math.max(0, list.length - 1))] || { num: String(active + 1), label: "" };
      return el("div", {
        dataset: { kouboLoopBar: "1" },
        style: Object.assign({
          position: "absolute", left: "56px", top: "40px", zIndex: 55,
          display: "inline-flex", alignItems: "center", gap: "14px",
          padding: "10px 26px 10px 12px", borderRadius: "999px",
          background: dark ? "#FFFFFF" : "#19191C", color: dark ? "#19191C" : "#FFFFFF",
          boxShadow: "0 12px 30px rgba(0,0,0,0.22)", fontSize: "26px", fontWeight: "800",
        }, opts.style || {}),
      },
        el("span", {
          style: {
            width: "38px", height: "38px", borderRadius: "50%", display: "inline-flex", alignItems: "center", justifyContent: "center",
            background: accent, color: dark ? "#19191C" : "#FFFFFF", fontWeight: "900", fontSize: "22px",
          },
        }, String(cur.num || (active + 1))),
        el("span", null, String(cur.label || cur)),
      );
    }

    if (variant === "checklist") {
      return el("div", {
        dataset: { kouboLoopBar: "1" },
        style: Object.assign({
          position: "absolute", left: "56px", top: "50%", transform: "translateY(-50%)", zIndex: 55,
          width: px(opts.width || 360), padding: "26px 28px", borderRadius: "22px",
          background: dark ? "rgba(18, 22, 32, 0.88)" : "rgba(255, 255, 255, 0.94)",
          color: dark ? "#F8FAFC" : "#19191C",
          boxShadow: "0 20px 50px rgba(0,0,0,0.28)", backdropFilter: "blur(14px)",
          display: "flex", flexDirection: "column", gap: "16px",
        }, opts.style || {}),
      },
        opts.title ? el("div", { style: { fontSize: "24px", fontWeight: "900", marginBottom: "4px" } }, String(opts.title)) : null,
        ...list.map((it, idx) => {
          const obj = typeof it === "object" ? it : { label: String(it) };
          const done = idx < active || Boolean(obj.done);
          const cur = idx === active;
          return el("div", {
            style: {
              display: "flex", alignItems: "center", gap: "14px",
              fontSize: "24px", fontWeight: cur ? "800" : "500",
              opacity: (done || cur) ? "1" : "0.42",
            },
          },
            el("span", {
              style: {
                width: "28px", height: "28px", borderRadius: "8px", flexShrink: "0",
                display: "inline-flex", alignItems: "center", justifyContent: "center",
                background: done ? "#10B981" : (cur ? accent : "transparent"),
                border: (done || cur) ? "none" : `2px solid ${dark ? "#64748B" : "#A1A1AA"}`,
                color: "#FFFFFF", fontSize: "18px", fontWeight: "900",
              },
            }, done ? "✓" : (cur ? "•" : "")),
            el("span", null, String(obj.label || "")),
          );
        }),
      );
    }

    // 默认 top_rail（V13 同款顶部累计进度胶囊）
    const rail = progressRail(list, active, Object.assign({
      activeBg: dark ? "#FFFFFF" : "#19191C",
      activeColor: dark ? "#19191C" : "#FFFFFF",
      idleBg: dark ? "rgba(255,255,255,0.10)" : "rgba(25,25,28,0.06)",
      idleColor: dark ? "rgba(255,255,255,0.58)" : "#6C6C72",
      accentColor: accent,
      fontSize: "22px",
    }, opts));
    rail.dataset.kouboLoopBar = "1";
    Object.assign(rail.style, { position: "absolute", left: "64px", top: "38px", zIndex: "55" }, opts.style || {});
    return rail;
  }

  /**
   * 8. MontageGridDive — 0.35s 蒙太奇锁中字 → 九宫格/四宫格炸开 → 镜头钻入目标格（V11 标志开场）
   */
  function montageGridDive(tiles, localT, opts = {}) {
    const list = Array.isArray(tiles) ? tiles : [];
    if (!list.length) return el("div", { style: { position: "absolute", inset: "0" } });
    const cols = Number(opts.cols || (list.length >= 9 ? 3 : 2));
    const rows = Math.ceil(list.length / cols);
    const montageEnd = Number(opts.montageEnd != null ? opts.montageEnd : 1.35);
    const gridHoldEnd = Number(opts.gridHoldEnd != null ? opts.gridHoldEnd : 2.15);
    const diveDur = Number(opts.diveDur != null ? opts.diveDur : 0.62);
    const targetIdx = clamp(Number(opts.targetIndex || 0), 0, list.length - 1);
    const shotDur = Math.max(0.22, Number(opts.shotDur || 0.34));

    if (localT < montageEnd) {
      const idx = Math.floor(localT / shotDur) % list.length;
      const tile = list[idx];
      return el("div", { style: { position: "absolute", inset: "0", background: "#0B0C10", overflow: "hidden" } },
        tile.render ? tile.render({ mode: "full", idx }) : (tile.src ? el("img", { src: resolveAsset(tile.src), style: { width: "100%", height: "100%", objectFit: "cover" } }) : null),
        opts.centerText ? el("div", {
          style: {
            position: "absolute", inset: "0", display: "flex", alignItems: "center", justifyContent: "center",
            background: "rgba(8,10,14,0.38)",
          },
        },
          el("div", {
            className: "kb-display",
            style: {
              fontSize: `${fitFontSize(opts.centerText, 1400, 148, 72)}px`,
              color: "#FFFFFF", textShadow: "0 14px 40px rgba(0,0,0,0.6)", letterSpacing: "-0.02em",
            },
          }, String(opts.centerText)),
        ) : null,
      );
    }

    const expandP = settle(localT, montageEnd, 0.36);
    const diveP = cameraEase(localT, gridHoldEnd, diveDur);
    const tCol = targetIdx % cols;
    const tRow = Math.floor(targetIdx / cols);
    const sw = _stageW || 1920;
    const sh = _stageH || 1080;
    const targetCx = ((tCol + 0.5) / cols) * sw;
    const targetCy = ((tRow + 0.5) / rows) * sh;
    const zoom = lerp(1.0, cols, diveP);
    const tx = lerp(0, (sw * 0.5 - targetCx) * zoom, diveP);
    const ty = lerp(0, (sh * 0.5 - targetCy) * zoom, diveP);
    const gap = lerp(24, 0, diveP);
    const pad = lerp(42, 0, diveP);

    return el("div", { style: { position: "absolute", inset: "0", background: opts.gridBg || "#FFFFFF", overflow: "hidden" } },
      el("div", {
        style: {
          position: "absolute", inset: "0", padding: `${pad.toFixed(1)}px`,
          display: "grid", gridTemplateColumns: `repeat(${cols}, 1fr)`, gridTemplateRows: `repeat(${rows}, 1fr)`,
          gap: `${gap.toFixed(1)}px`,
          transformOrigin: "50% 50%",
          transform: `translate3d(${tx.toFixed(1)}px, ${ty.toFixed(1)}px, 0) scale(${(lerp(0.86, 1.0, expandP) * zoom).toFixed(4)})`,
        },
      },
        ...list.map((tile, i) => el("div", {
          style: {
            position: "relative", overflow: "hidden",
            borderRadius: `${lerp(18, 0, diveP).toFixed(1)}px`,
            boxShadow: diveP < 0.8 ? "0 12px 28px rgba(0,0,0,0.14)" : "none",
            background: "#141519",
          },
        }, tile.render ? tile.render({ mode: "grid", idx: i, diveP }) : (tile.src ? el("img", { src: resolveAsset(tile.src), style: { width: "100%", height: "100%", objectFit: "cover" } }) : null))),
      ),
    );
  }

  /**
   * 9. KineticHeadline — 100-180px 海报级超大字阶主视觉（常规稳落 / 光缝破黑 / 实心大胶囊）
   */
  function kineticHeadline(localT, opts = {}) {
    const variant = String(opts.variant || "impact").toLowerCase();
    const delay = Number(opts.delay || 0);
    const dur = Number(opts.dur || 0.36);
    const p = settle(localT, delay, dur);
    const text = String(opts.text || "");
    const accent = String(opts.accentText || "");
    const accentColor = opts.accentColor || "#8554E8";
    const dark = opts.polarity === "dark";
    const color = opts.color || (dark ? "#FFFFFF" : "#19191C");
    const fs = opts.fontSize || fitFontSize(text, Number(opts.maxWidth || 1520), Number(opts.maxFontSize || 156), 64);

    function renderSpans() {
      if (!accent || !text.includes(accent)) return [text];
      const idx = text.indexOf(accent);
      return [
        text.slice(0, idx),
        el("span", { style: { color: accentColor } }, accent),
        text.slice(idx + accent.length),
      ];
    }

    if (variant === "light_slit") {
      const slitP = wipe(localT, delay, Number(opts.dur || 0.48));
      return el("div", {
        style: Object.assign({
          position: "relative", display: "inline-flex", flexDirection: "column", alignItems: "center", justifyContent: "center",
          padding: "24px 48px",
        }, opts.style || {}),
      },
        el("div", { style: { width: `${(slitP * 100).toFixed(1)}%`, height: "3px", background: accentColor, marginBottom: "22px" } }),
        el("div", {
          className: opts.display ? "kb-display" : "",
          style: {
            fontSize: `${fs}px`, fontWeight: opts.display ? "400" : "900", color, lineHeight: "1.08",
            letterSpacing: "-0.02em", clipPath: `inset(0 ${((1 - slitP) * 50).toFixed(2)}% 0 ${((1 - slitP) * 50).toFixed(2)}%)`,
          },
        }, ...renderSpans()),
        el("div", { style: { width: `${(slitP * 100).toFixed(1)}%`, height: "3px", background: accentColor, marginTop: "22px" } }),
      );
    }

    if (variant === "pill_slam") {
      return el("div", {
        className: "kb-pill",
        dataset: { kouboSubject: "1" },
        style: Object.assign({
          padding: opts.padding || "28px 64px",
          fontSize: `${fs}px`, lineHeight: "1.12",
          background: opts.pillBg || "#19191C", color: "#FFFFFF",
          opacity: clamp(p * 1.4, 0, 1).toFixed(3),
          transform: `translate3d(0, ${lerp(24, 0, p).toFixed(1)}px, 0) scale(${lerp(0.94, 1.0, p).toFixed(4)})`,
        }, opts.style || {}),
      }, ...renderSpans());
    }

    return el("div", {
      dataset: { kouboSubject: "1" },
      className: opts.display ? "kb-display" : "",
      style: Object.assign({
        fontSize: `${fs}px`, fontWeight: opts.display ? "400" : "900", color,
        lineHeight: "1.12", letterSpacing: "-0.02em", textAlign: opts.align || "center",
        opacity: clamp(p * 1.4, 0, 1).toFixed(3),
        transform: `translate3d(0, ${lerp(22, 0, p).toFixed(1)}px, 0)`,
      }, opts.style || {}),
    }, ...renderSpans());
  }

  /**
   * 10. PullOut3D — 2D 界面破壁拉远进 3D 物理空间（V09 经典转折，可无缝衔接 vibe.py 3D 舞台）
   */
  function pullOut3D(content, opts = {}) {
    const p = cameraEase(Number(opts.progress != null ? opts.progress : 0), 0, 1);
    const sc = lerp(1.0, Number(opts.endScale != null ? opts.endScale : 0.66), p);
    const rx = lerp(0, Number(opts.rotX != null ? opts.rotX : 12), p);
    const ry = lerp(0, Number(opts.rotY != null ? opts.rotY : -14), p);
    const tx = lerp(0, Number(opts.shiftX != null ? opts.shiftX : 120), p);
    const ty = lerp(0, Number(opts.shiftY != null ? opts.shiftY : -16), p);
    const bezel = lerp(0, 22, p);
    const rad = lerp(0, 28, p);

    return el("div", {
      dataset: { kouboOwnsCamera: "1" },
      style: Object.assign({
        position: "absolute", inset: "0", overflow: "hidden",
        background: opts.studioBg || "radial-gradient(ellipse 88% 80% at 55% 45%, #1E2436 0%, #090C14 100%)",
        perspective: "1500px",
      }, opts.style || {}),
    },
      el("div", {
        style: {
          position: "absolute", inset: "0", transformStyle: "preserve-3d",
          transform: `translate3d(${tx.toFixed(1)}px, ${ty.toFixed(1)}px, 0) scale(${sc.toFixed(4)}) rotateX(${rx.toFixed(2)}deg) rotateY(${ry.toFixed(2)}deg)`,
          borderRadius: `${rad.toFixed(1)}px`,
          border: bezel > 0.5 ? `${bezel.toFixed(1)}px solid #17191F` : "none",
          boxShadow: p > 0.05 ? `0 ${(48 * p).toFixed(0)}px ${(120 * p).toFixed(0)}px rgba(0,0,0,${(0.75 * p).toFixed(3)})` : "none",
          overflow: "hidden",
        },
      }, content),
      opts.hud && p > 0.25 ? el("div", {
        style: { position: "absolute", inset: "0", pointerEvents: "none", opacity: clamp((p - 0.25) / 0.45, 0, 1).toFixed(3) },
      }, opts.hud) : null,
    );
  }

  const editorial = {
    sampleCameraTrack, cinemaCameraRig, flashMontage,
    directedCamera, cursorFocusZoom, uiCardPullout, uiCleanCloseup, uiSpotlightCrop, chartTrackTour, uiSliceRelay,
    spotlight, handoff, materialVerdict, strikeFlip,
    realUIStage, persistentLoopBar, montageGridDive, kineticHeadline, pullOut3D,
    probabilityMatrix, precisionRuler, distributionSliderChart, vennOverlapDiagram,
    opticalTiltStage, spotlightDeck, radialRing, metricBarCompare, odometerNumber,
    livePromptCursor, mediaHudOverlay, perspectiveFilmstrip, bentoRecapWall, editorialMark, editorialChrome,
  };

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
    easeSettle,
    easeWipe,
    easeQuinticInOut,
    settle,
    glide,
    wipe,
    cameraEase,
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
    editorial,
    ...editorial,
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
    getStyleContract,
    getPresetContract,
    fitFontSize,
    estimateTextWidthEm,
    settle,
    glide,
    wipe,
    cameraEase,
    cueRaw, cueSpan, stagePhase,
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
    evalCamera,
    cameraFrame,
    parallaxLayer,
    reflowSplit,
    stampText,
    rollingNumber,
    kineticSubtitle,
    dialogueStream,
    progressRail,
    lottie: renderLottie,
  };

  global.KouboCanvas = KouboCanvas;
  global.defineScene ??= defineScene;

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
