/**
 * VibeKit — Lightweight 3D & Motion Runtime for Vibe Motion
 *
 * Design principles:
 *   1. Pure deterministic time: every visual is a pure function of (t, pass).
 *   2. Real analytical spring physics (never robotic linear easing).
 *   3. Building blocks, NOT rigid templates — AI authors bespoke scenes freely.
 *   4. Native AR Sandwich support: 3D objects auto-split across presenterZ
 *      (worldZ < 0 => "back" behind presenter, worldZ >= 0 => "front" in front).
 *   5. True 6-tap GPU temporal shutter blur for silky 60fps filmic motion.
 */
(function (global) {
  "use strict";

  function _resolveViewport() {
    const vp = global.__VIBE_VIEWPORT || {};
    const w = Number(vp.w) > 0 ? Number(vp.w) : 1920;
    const h = Number(vp.h) > 0 ? Number(vp.h) : 1080;
    return { w, h };
  }

  let _vpW = _resolveViewport().w;
  let _vpH = _resolveViewport().h;

  function setViewport(w, h) {
    if (Number(w) > 0) _vpW = Number(w);
    if (Number(h) > 0) _vpH = Number(h);
    global.__VIBE_VIEWPORT = { w: _vpW, h: _vpH };
    if (typeof document !== "undefined" && document.documentElement) {
      document.documentElement.style.setProperty("--vibe-w", _vpW + "px");
      document.documentElement.style.setProperty("--vibe-h", _vpH + "px");
    }
    return { w: _vpW, h: _vpH };
  }

  function getViewport() {
    const vp = _resolveViewport();
    _vpW = vp.w;
    _vpH = vp.h;
    return vp;
  }

  /* @@VIBE_THEME_TOKENS_BEGIN@@ */
  // AUTO-GENERATED from src/koubo/themes.py — DO NOT EDIT BY HAND. Run scripts/gen_theme_tokens.py
  const TOKENS = {
    "saas_violet": {
      "id": "saas_violet",
      "label": "白紫 SaaS 高定风",
      "light": {
        "bg": "#FFFFFF",
        "bg_2": "#F6F5FB",
        "ink": "#14131A",
        "muted": "#666375",
        "card": "#FFFFFF",
        "rim": "rgba(20, 19, 26, 0.11)",
        "accent": "#8554E8",
        "accent_2": "#6D28D9",
        "accent_tint": "#F5F1FF",
        "neg": "#DC2626",
        "shadow": "0 24px 68px rgba(20, 19, 26, 0.08), 0 4px 16px rgba(20, 19, 26, 0.03)",
        "scrim_rgb": "255, 255, 255"
      },
      "dark": {
        "bg": "#18171A",
        "bg_2": "#100F13",
        "ink": "#F8F7FC",
        "muted": "#A39EB5",
        "card": "rgba(31, 29, 38, 0.88)",
        "rim": "rgba(248, 247, 252, 0.14)",
        "accent": "#D6C2FF",
        "accent_2": "#9F7AEA",
        "accent_tint": "rgba(214, 194, 255, 0.15)",
        "neg": "#F87171",
        "shadow": "0 32px 84px rgba(0, 0, 0, 0.58)",
        "scrim_rgb": "24, 23, 26"
      },
      "surface": {
        "light": "clean",
        "dark": "soft_glow"
      },
      "type": {
        "display": "sans_cn",
        "body": "sans_cn",
        "numeric": "condensed",
        "mono": "mono"
      },
      "motion_feel": "snappy",
      "motion": {
        "dur_scale": 0.85,
        "overshoot": 1.07,
        "stagger_ms": 62.0
      },
      "radius": {
        "card": 18,
        "frame": 16,
        "pill": 999
      },
      "subtitle": "capsule_dark"
    },
    "editorial_mono": {
      "id": "editorial_mono",
      "label": "社论朱砂极简风",
      "light": {
        "bg": "#FAFAF7",
        "bg_2": "#F0EFE9",
        "ink": "#151514",
        "muted": "#696760",
        "card": "#FFFFFF",
        "rim": "rgba(21, 21, 20, 0.13)",
        "accent": "#CC2E36",
        "accent_2": "#E5464C",
        "accent_tint": "#FDF0F0",
        "neg": "#B91C1C",
        "shadow": "0 22px 58px rgba(21, 21, 20, 0.075), 0 3px 12px rgba(21, 21, 20, 0.04)",
        "scrim_rgb": "250, 250, 247"
      },
      "dark": {
        "bg": "#111111",
        "bg_2": "#080808",
        "ink": "#F6F5F0",
        "muted": "#A2A09A",
        "card": "rgba(26, 26, 26, 0.90)",
        "rim": "rgba(246, 245, 240, 0.15)",
        "accent": "#FF6B6B",
        "accent_2": "#E5464C",
        "accent_tint": "rgba(255, 107, 107, 0.16)",
        "neg": "#FF8080",
        "shadow": "0 30px 80px rgba(0, 0, 0, 0.65)",
        "scrim_rgb": "17, 17, 17"
      },
      "surface": {
        "light": "editorial_lines",
        "dark": "editorial_lines"
      },
      "type": {
        "display": "serif_cn",
        "body": "sans_cn",
        "numeric": "condensed",
        "mono": "mono"
      },
      "motion_feel": "editorial",
      "motion": {
        "dur_scale": 1.15,
        "overshoot": 1.04,
        "stagger_ms": 80.0
      },
      "radius": {
        "card": 12,
        "frame": 10,
        "pill": 999
      },
      "subtitle": "minimal_low"
    },
    "wallstreet_gold": {
      "id": "wallstreet_gold",
      "label": "黑金华尔街财经风",
      "light": {
        "bg": "#FAF8F4",
        "bg_2": "#F1ECE2",
        "ink": "#151417",
        "muted": "#6E685F",
        "card": "#FFFFFF",
        "rim": "rgba(21, 20, 23, 0.12)",
        "accent": "#946109",
        "accent_2": "#C88A1E",
        "accent_tint": "#FBF4E4",
        "neg": "#C83E2B",
        "shadow": "0 28px 76px rgba(20, 16, 10, 0.09), 0 4px 16px rgba(20, 16, 10, 0.04)",
        "scrim_rgb": "250, 248, 244"
      },
      "dark": {
        "bg": "#141316",
        "bg_2": "#0B0A0D",
        "ink": "#FAF8F5",
        "muted": "#A39C92",
        "card": "rgba(26, 24, 29, 0.88)",
        "rim": "rgba(250, 248, 245, 0.15)",
        "accent": "#E8B95B",
        "accent_2": "#C88A1E",
        "accent_tint": "rgba(232, 185, 91, 0.17)",
        "neg": "#F26B52",
        "shadow": "0 32px 86px rgba(0, 0, 0, 0.64)",
        "scrim_rgb": "20, 19, 22"
      },
      "surface": {
        "light": "clean",
        "dark": "vignette_warm"
      },
      "type": {
        "display": "sans_cn",
        "body": "sans_cn",
        "numeric": "condensed",
        "mono": "mono"
      },
      "motion_feel": "editorial",
      "motion": {
        "dur_scale": 1.15,
        "overshoot": 1.04,
        "stagger_ms": 80.0
      },
      "radius": {
        "card": 14,
        "frame": 12,
        "pill": 999
      },
      "subtitle": "capsule_dark"
    },
    "cinema_atelier": {
      "id": "cinema_atelier",
      "label": "曜石匠心电影风",
      "light": {
        "bg": "#F5F3EE",
        "bg_2": "#EAE5DB",
        "ink": "#161514",
        "muted": "#726C63",
        "card": "#FCFBF8",
        "rim": "rgba(22, 21, 20, 0.12)",
        "accent": "#8D5E16",
        "accent_2": "#B38032",
        "accent_tint": "#F8F0E0",
        "neg": "#B8432E",
        "shadow": "0 30px 80px rgba(18, 15, 10, 0.10)",
        "scrim_rgb": "245, 243, 238"
      },
      "dark": {
        "bg": "#0B0B0E",
        "bg_2": "#050507",
        "ink": "#F3F1EC",
        "muted": "#9E988E",
        "card": "rgba(21, 21, 26, 0.86)",
        "rim": "rgba(243, 241, 236, 0.14)",
        "accent": "#E9C47F",
        "accent_2": "#B38032",
        "accent_tint": "rgba(233, 196, 127, 0.16)",
        "neg": "#E26A54",
        "shadow": "0 36px 92px rgba(0, 0, 0, 0.72)",
        "scrim_rgb": "11, 11, 14"
      },
      "surface": {
        "light": "film_grain",
        "dark": "film_grain"
      },
      "type": {
        "display": "serif_cn",
        "body": "sans_cn",
        "numeric": "condensed",
        "mono": "mono"
      },
      "motion_feel": "cinematic",
      "motion": {
        "dur_scale": 1.3,
        "overshoot": 1.03,
        "stagger_ms": 95.0
      },
      "radius": {
        "card": 12,
        "frame": 10,
        "pill": 999
      },
      "subtitle": "minimal_low"
    },
    "cyber_prism": {
      "id": "cyber_prism",
      "label": "深海棱镜极客风",
      "light": {
        "bg": "#EFF4FB",
        "bg_2": "#E3ECF7",
        "ink": "#0C1424",
        "muted": "#52637C",
        "card": "#FFFFFF",
        "rim": "rgba(12, 20, 36, 0.12)",
        "accent": "#2563EB",
        "accent_2": "#0284C7",
        "accent_tint": "#E6F0FF",
        "neg": "#E11D48",
        "shadow": "0 26px 72px rgba(12, 20, 36, 0.085)",
        "scrim_rgb": "239, 244, 251"
      },
      "dark": {
        "bg": "#030917",
        "bg_2": "#01050E",
        "ink": "#F0F6FF",
        "muted": "#8FA6C7",
        "card": "rgba(11, 22, 44, 0.86)",
        "rim": "rgba(125, 211, 252, 0.20)",
        "accent": "#38BDF8",
        "accent_2": "#60A5FA",
        "accent_tint": "rgba(56, 189, 248, 0.16)",
        "neg": "#FB7185",
        "shadow": "0 32px 88px rgba(0, 4, 16, 0.72)",
        "scrim_rgb": "3, 9, 23"
      },
      "surface": {
        "light": "fine_grid",
        "dark": "deep_glow_grid"
      },
      "type": {
        "display": "sans_cn",
        "body": "sans_cn",
        "numeric": "condensed",
        "mono": "mono"
      },
      "motion_feel": "snappy",
      "motion": {
        "dur_scale": 0.85,
        "overshoot": 1.07,
        "stagger_ms": 62.0
      },
      "radius": {
        "card": 16,
        "frame": 14,
        "pill": 999
      },
      "subtitle": "capsule_dark"
    },
    "gallery_white": {
      "id": "gallery_white",
      "label": "瑞士画廊白蓝风",
      "light": {
        "bg": "#FFFFFF",
        "bg_2": "#F4F6FA",
        "ink": "#12151F",
        "muted": "#5D6475",
        "card": "#FFFFFF",
        "rim": "rgba(18, 21, 31, 0.11)",
        "accent": "#2155E7",
        "accent_2": "#1A42B8",
        "accent_tint": "#EDF2FF",
        "neg": "#DC2626",
        "shadow": "0 20px 56px rgba(18, 21, 31, 0.07), 0 2px 10px rgba(18, 21, 31, 0.03)",
        "scrim_rgb": "255, 255, 255"
      },
      "dark": {
        "bg": "#16171E",
        "bg_2": "#0E0F14",
        "ink": "#F5F7FC",
        "muted": "#9CA3B8",
        "card": "rgba(30, 32, 43, 0.90)",
        "rim": "rgba(245, 247, 252, 0.14)",
        "accent": "#7FA2FF",
        "accent_2": "#4D7CFE",
        "accent_tint": "rgba(127, 162, 255, 0.16)",
        "neg": "#F87171",
        "shadow": "0 30px 80px rgba(0, 0, 0, 0.62)",
        "scrim_rgb": "22, 23, 30"
      },
      "surface": {
        "light": "clean_hairline",
        "dark": "clean_hairline"
      },
      "type": {
        "display": "sans_cn",
        "body": "sans_cn",
        "numeric": "mono",
        "mono": "mono"
      },
      "motion_feel": "snappy",
      "motion": {
        "dur_scale": 0.85,
        "overshoot": 1.07,
        "stagger_ms": 62.0
      },
      "radius": {
        "card": 14,
        "frame": 12,
        "pill": 999
      },
      "subtitle": "capsule_light"
    },
    "archival_paper": {
      "id": "archival_paper",
      "label": "档案纸 / 浓缩咖啡馆",
      "light": {
        "bg": "#ECE6DA",
        "bg_2": "#E0D6C4",
        "ink": "#1F1D1A",
        "muted": "#665B4F",
        "card": "#F8F4EC",
        "rim": "rgba(58, 44, 30, 0.18)",
        "accent": "#B63319",
        "accent_2": "#DE4A2B",
        "accent_tint": "#F4DFD5",
        "neg": "#A83B1F",
        "shadow": "0 20px 52px rgba(48, 34, 18, 0.14)",
        "scrim_rgb": "236, 230, 218"
      },
      "dark": {
        "bg": "#1B1613",
        "bg_2": "#060405",
        "ink": "#ECE4D9",
        "muted": "#A69886",
        "card": "rgba(38, 31, 27, 0.88)",
        "rim": "rgba(236, 228, 217, 0.16)",
        "accent": "#C29445",
        "accent_2": "#D4503A",
        "accent_tint": "rgba(194, 148, 69, 0.17)",
        "neg": "#E0634D",
        "shadow": "0 32px 84px rgba(0, 0, 0, 0.64)",
        "scrim_rgb": "27, 22, 19"
      },
      "surface": {
        "light": "paper_grain",
        "dark": "vignette_warm"
      },
      "type": {
        "display": "serif_cn",
        "body": "sans_cn",
        "numeric": "condensed",
        "mono": "mono"
      },
      "motion_feel": "editorial",
      "motion": {
        "dur_scale": 1.15,
        "overshoot": 1.04,
        "stagger_ms": 80.0
      },
      "radius": {
        "card": 10,
        "frame": 8,
        "pill": 999
      },
      "subtitle": "minimal_low"
    },
    "midnight_blueprint": {
      "id": "midnight_blueprint",
      "label": "午夜蓝图工程风",
      "light": {
        "bg": "#E4EDF8",
        "bg_2": "#D5E2F4",
        "ink": "#0C1833",
        "muted": "#44587A",
        "card": "#F5F9FF",
        "rim": "rgba(29, 78, 216, 0.28)",
        "accent": "#1D4ED8",
        "accent_2": "#1846C7",
        "accent_tint": "#DBE8FF",
        "neg": "#D92D20",
        "shadow": "0 14px 36px rgba(12, 28, 72, 0.12)",
        "scrim_rgb": "228, 237, 248"
      },
      "dark": {
        "bg": "#00030E",
        "bg_2": "#050B1E",
        "ink": "#F2F5FF",
        "muted": "#8D9AB8",
        "card": "rgba(12, 19, 38, 0.88)",
        "rim": "rgba(130, 165, 255, 0.26)",
        "accent": "#F5C45A",
        "accent_2": "#4C82FF",
        "accent_tint": "rgba(245, 196, 90, 0.16)",
        "neg": "#FB7185",
        "shadow": "0 34px 92px rgba(0, 0, 0, 0.78)",
        "scrim_rgb": "0, 3, 14"
      },
      "surface": {
        "light": "blueprint_grid",
        "dark": "deep_glow_grid"
      },
      "type": {
        "display": "mono",
        "body": "sans_cn",
        "numeric": "mono",
        "mono": "mono"
      },
      "motion_feel": "snappy",
      "motion": {
        "dur_scale": 0.85,
        "overshoot": 1.07,
        "stagger_ms": 62.0
      },
      "radius": {
        "card": 4,
        "frame": 4,
        "pill": 6
      },
      "subtitle": "capsule_dark"
    },
    "porcelain_jade": {
      "id": "porcelain_jade",
      "label": "青瓷玉润开源风",
      "light": {
        "bg": "#E2F2EC",
        "bg_2": "#D0E9E0",
        "ink": "#0C211C",
        "muted": "#42635A",
        "card": "#F7FCFA",
        "rim": "rgba(0, 109, 84, 0.18)",
        "accent": "#006D54",
        "accent_2": "#03A27D",
        "accent_tint": "#CEF1E5",
        "neg": "#D9383A",
        "shadow": "0 26px 68px rgba(0, 82, 64, 0.12)",
        "scrim_rgb": "226, 242, 236"
      },
      "dark": {
        "bg": "#091020",
        "bg_2": "#050A14",
        "ink": "#EEF6F8",
        "muted": "#8BA4B4",
        "card": "rgba(16, 27, 46, 0.88)",
        "rim": "rgba(47, 212, 168, 0.22)",
        "accent": "#2FD4A8",
        "accent_2": "#0EA5A0",
        "accent_tint": "rgba(47, 212, 168, 0.16)",
        "neg": "#FB7185",
        "shadow": "0 32px 86px rgba(0, 6, 18, 0.70)",
        "scrim_rgb": "9, 16, 32"
      },
      "surface": {
        "light": "soft_radial",
        "dark": "soft_radial"
      },
      "type": {
        "display": "rounded_cn",
        "body": "rounded_cn",
        "numeric": "condensed",
        "mono": "mono"
      },
      "motion_feel": "playful",
      "motion": {
        "dur_scale": 1.0,
        "overshoot": 1.09,
        "stagger_ms": 72.0
      },
      "radius": {
        "card": 28,
        "frame": 24,
        "pill": 999
      },
      "subtitle": "capsule_light"
    },
    "warm_studio": {
      "id": "warm_studio",
      "label": "暖纸手账工作室",
      "light": {
        "bg": "#F3ECDF",
        "bg_2": "#E8DEC9",
        "ink": "#241D16",
        "muted": "#726456",
        "card": "#FBF7F0",
        "rim": "rgba(36, 29, 22, 0.12)",
        "accent": "#8A5605",
        "accent_2": "#B27717",
        "accent_tint": "#F5E7CF",
        "neg": "#BE3E2A",
        "shadow": "0 22px 58px rgba(52, 36, 18, 0.10)",
        "scrim_rgb": "243, 236, 223"
      },
      "dark": {
        "bg": "#1E1A16",
        "bg_2": "#13100D",
        "ink": "#F6EFE4",
        "muted": "#ABA091",
        "card": "rgba(41, 35, 29, 0.90)",
        "rim": "rgba(246, 239, 228, 0.15)",
        "accent": "#E3B25A",
        "accent_2": "#C98D2B",
        "accent_tint": "rgba(227, 178, 90, 0.17)",
        "neg": "#EC705B",
        "shadow": "0 30px 82px rgba(0, 0, 0, 0.64)",
        "scrim_rgb": "30, 26, 22"
      },
      "surface": {
        "light": "paper_soft",
        "dark": "paper_soft"
      },
      "type": {
        "display": "rounded_cn",
        "body": "sans_cn",
        "numeric": "condensed",
        "mono": "mono"
      },
      "motion_feel": "playful",
      "motion": {
        "dur_scale": 1.0,
        "overshoot": 1.09,
        "stagger_ms": 72.0
      },
      "radius": {
        "card": 20,
        "frame": 16,
        "pill": 999
      },
      "subtitle": "capsule_light"
    }
  };
  /* @@VIBE_THEME_TOKENS_END@@ */

  // ---------------------------------------------------------------------------
  // 1. Deterministic Math, Springs & Path Interpolation
  // ---------------------------------------------------------------------------
  const clamp = (x, lo, hi) => (x < lo ? lo : x > hi ? hi : x);
  const clamp01 = (x) => (x < 0 ? 0 : x > 1 ? 1 : x);
  const lerp = (a, b, t) => a + (b - a) * t;
  const smoothstep = (e0, e1, x) => {
    const t = clamp01((x - e0) / (e1 - e0 || 1e-6));
    return t * t * (3 - 2 * t);
  };
  const remap = (x, a0, a1, b0, b1, doClamp = true) => {
    let t = (x - a0) / (a1 - a0 || 1e-6);
    if (doClamp) t = clamp01(t);
    return b0 + (b1 - b0) * t;
  };
  const easeOutExpo = (x) => {
    const t = clamp01(x);
    return t >= 1 ? 1 : 1 - Math.pow(2, -10 * t);
  };
  const easeInExpo = (x) => {
    const t = clamp01(x);
    return t <= 0 ? 0 : Math.pow(2, 10 * (t - 1));
  };
  const easeInOutCubic = (x) => {
    const t = clamp01(x);
    return t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
  };
  const easeOutCubic = (x) => 1 - Math.pow(1 - clamp01(x), 3);
  const easeOutBack = (x, s = 1.45) => {
    const t = clamp01(x) - 1;
    return 1 + (s + 1) * t * t * t + s * t * t;
  };
  const easeInBack = (x, s = 1.45) => {
    const t = clamp01(x);
    return (s + 1) * t * t * t - s * t * t;
  };

  /**
   * Exact analytical damped spring solver (from 0 -> 1 starting at dt = 0).
   * Deterministic for any t, supports arbitrary scrubbing and sub-frame motion blur.
   */
  function spring(dt, opts) {
    if (dt <= 0) return 0;
    const o = opts || {};
    const k = o.stiffness != null ? o.stiffness : 200;
    const c = o.damping != null ? o.damping : 20;
    const m = o.mass != null ? o.mass : 1;
    const v0 = o.initialVelocity != null ? o.initialVelocity : 0;

    const w0 = Math.sqrt(k / m);
    const zeta = c / (2 * Math.sqrt(k * m));
    const x0 = -1; // displacement from target (1)

    let disp;
    if (zeta < 0.9999) {
      const wd = w0 * Math.sqrt(1 - zeta * zeta);
      const env = Math.exp(-zeta * w0 * dt);
      const B = (v0 + zeta * w0 * x0) / wd;
      disp = env * (x0 * Math.cos(wd * dt) + B * Math.sin(wd * dt));
    } else if (zeta > 1.0001) {
      const sq = Math.sqrt(zeta * zeta - 1);
      const r1 = -w0 * (zeta - sq);
      const r2 = -w0 * (zeta + sq);
      const c2 = (v0 - r1 * x0) / (r2 - r1);
      const c1 = x0 - c2;
      disp = c1 * Math.exp(r1 * dt) + c2 * Math.exp(r2 * dt);
    } else {
      const env = Math.exp(-w0 * dt);
      disp = env * (x0 + (v0 + w0 * x0) * dt);
    }
    const val = 1 + disp;
    if (o.clamp) return clamp01(val);
    return val;
  }

  function staggerSpring(t, start, idx, gap, opts) {
    return spring(t - (start + idx * gap), opts);
  }

  /**
   * Smoothly interpolate a timed path of keyframes [{t, x, y, ...}].
   */
  function samplePath(t, points) {
    if (!points || !points.length) return {};
    if (t <= points[0].t) return Object.assign({}, points[0]);
    const last = points[points.length - 1];
    if (t >= last.t) return Object.assign({}, last);
    let i = 0;
    while (i < points.length - 2 && points[i + 1].t < t) i++;
    const p0 = points[Math.max(0, i - 1)];
    const p1 = points[i];
    const p2 = points[i + 1];
    const p3 = points[Math.min(points.length - 1, i + 2)];
    const u = clamp01((t - p1.t) / (p2.t - p1.t || 1e-6));
    const u2 = u * u;
    const u3 = u2 * u;
    const out = { t };
    for (const key of Object.keys(p1)) {
      if (key === "t" || typeof p1[key] !== "number") continue;
      const v0 = p0[key] != null ? p0[key] : p1[key];
      const v1 = p1[key];
      const v2 = p2[key] != null ? p2[key] : v1;
      const v3 = p3[key] != null ? p3[key] : v2;
      // Catmull-Rom spline for silky physical trajectories
      out[key] =
        0.5 *
        (2 * v1 +
          (-v0 + v2) * u +
          (2 * v0 - 5 * v1 + 4 * v2 - v3) * u2 +
          (-v0 + 3 * v1 - 3 * v2 + v3) * u3);
    }
    return out;
  }

  // ---------------------------------------------------------------------------
  // 2. Studio Procedural Textures (Liquid Chrome, Iridescent Foil, Frosted UI)
  // ---------------------------------------------------------------------------
  function _makeCanvas(w, h) {
    const c = document.createElement("canvas");
    c.width = w;
    c.height = h;
    return c;
  }

  function _roundRectPath(ctx, x, y, w, h, r) {
    const rr = Math.min(r, w * 0.5, h * 0.5);
    ctx.beginPath();
    ctx.moveTo(x + rr, y);
    ctx.arcTo(x + w, y, x + w, y + h, rr);
    ctx.arcTo(x + w, y + h, x, y + h, rr);
    ctx.arcTo(x, y + h, x, y, rr);
    ctx.arcTo(x, y, x + w, y, rr);
    ctx.closePath();
  }

  /**
   * Generate studio-grade liquid-chrome / iridescent foil / obsidian glass textures
   * inspired by Apple keynote & Vibe Motion cards.
   */
  function createLiquidCardTexture(variant, meta) {
    const cw = 520;
    const ch = 680;
    const c = _makeCanvas(cw, ch);
    const g = c.getContext("2d");
    const m = meta || {};

    if (variant === "chrome") {
      // Liquid silver-mercury ribbon waves
      const bg = g.createLinearGradient(0, 0, cw, ch);
      bg.addColorStop(0, "#eef3fa");
      bg.addColorStop(0.5, "#cfd9e8");
      bg.addColorStop(1, "#9aa9c1");
      g.fillStyle = bg;
      g.fillRect(0, 0, cw, ch);

      for (let i = 0; i < 18; i++) {
        const yBase = (i / 17) * ch;
        const grad = g.createLinearGradient(0, yBase - 60, cw, yBase + 60);
        if (i % 3 === 0) {
          grad.addColorStop(0, "rgba(18,22,32,0.88)");
          grad.addColorStop(0.45, "rgba(255,255,255,0.95)");
          grad.addColorStop(0.75, "rgba(120,138,170,0.8)");
          grad.addColorStop(1, "rgba(22,28,40,0.85)");
        } else {
          grad.addColorStop(0, "rgba(255,255,255,0.92)");
          grad.addColorStop(0.5, "rgba(52,64,86,0.82)");
          grad.addColorStop(1, "rgba(235,244,255,0.94)");
        }
        g.strokeStyle = grad;
        g.lineWidth = 26 + (i % 4) * 9;
        g.beginPath();
        for (let x = -20; x <= cw + 20; x += 16) {
          const ph = (x / cw) * Math.PI * 2.4 + i * 0.48;
          const y = yBase + Math.sin(ph) * 44 + Math.cos(ph * 0.65 - i * 0.25) * 26;
          if (x === -20) g.moveTo(x, y);
          else g.lineTo(x, y);
        }
        g.stroke();
      }
    } else if (variant === "iridescent") {
      // Deep obsidian base with molten indigo/violet/amber-coral aurora ribbon
      const bg = g.createLinearGradient(0, 0, cw, ch);
      bg.addColorStop(0, "#0b1024");
      bg.addColorStop(0.5, "#151a36");
      bg.addColorStop(1, "#090d1c");
      g.fillStyle = bg;
      g.fillRect(0, 0, cw, ch);

      const blobs = [
        [cw * 0.22, ch * 0.28, 300, "rgba(79, 134, 255, 0.92)"],
        [cw * 0.78, ch * 0.42, 280, "rgba(255, 118, 64, 0.88)"],
        [cw * 0.45, ch * 0.78, 310, "rgba(139, 92, 246, 0.88)"],
        [cw * 0.72, ch * 0.16, 210, "rgba(56, 232, 255, 0.72)"],
      ];
      g.globalCompositeOperation = "screen";
      for (const [bx, by, br, col] of blobs) {
        const rg = g.createRadialGradient(bx, by, 10, bx, by, br);
        rg.addColorStop(0, col);
        rg.addColorStop(0.55, col.replace(/[\d.]+\)$/, "0.32)"));
        rg.addColorStop(1, "rgba(0,0,0,0)");
        g.fillStyle = rg;
        g.fillRect(0, 0, cw, ch);
      }
      g.globalCompositeOperation = "source-over";

      // Sleek folded glass light crease
      const sheen = g.createLinearGradient(0, ch * 0.1, cw, ch * 0.9);
      sheen.addColorStop(0, "rgba(255,255,255,0.22)");
      sheen.addColorStop(0.45, "rgba(255,255,255,0.0)");
      sheen.addColorStop(0.52, "rgba(255,255,255,0.16)");
      sheen.addColorStop(1, "rgba(255,255,255,0.03)");
      g.fillStyle = sheen;
      g.fillRect(0, 0, cw, ch);
    } else if (variant === "prism_cyan") {
      // Dark sapphire obsidian with cyan-emerald plasma ring
      const bg = g.createLinearGradient(0, 0, 0, ch);
      bg.addColorStop(0, "#070b18");
      bg.addColorStop(1, "#0d162c");
      g.fillStyle = bg;
      g.fillRect(0, 0, cw, ch);

      const cx = cw * 0.5;
      const cy = ch * 0.44;
      for (let r = 175; r >= 85; r -= 14) {
        g.strokeStyle =
          r > 135
            ? "rgba(56, 189, 248, 0.42)"
            : r > 110
            ? "rgba(129, 140, 248, 0.65)"
            : "rgba(52, 211, 153, 0.78)";
        g.lineWidth = 10;
        g.beginPath();
        g.arc(cx, cy, r, 0, Math.PI * 2);
        g.stroke();
      }
      const core = g.createRadialGradient(cx, cy, 40, cx, cy, 195);
      core.addColorStop(0, "rgba(7,11,24,0.92)");
      core.addColorStop(0.62, "rgba(7,11,24,0.15)");
      core.addColorStop(0.75, "rgba(56,232,255,0.55)");
      core.addColorStop(1, "rgba(0,0,0,0)");
      g.fillStyle = core;
      g.fillRect(0, 0, cw, ch);
    } else if (variant === "alabaster_ui") {
      // Crisp Apple-keynote alabaster glass UI card
      const bg = g.createLinearGradient(0, 0, cw, ch);
      bg.addColorStop(0, "#ffffff");
      bg.addColorStop(0.6, "#f3f6fc");
      bg.addColorStop(1, "#e5ecf7");
      g.fillStyle = bg;
      g.fillRect(0, 0, cw, ch);

      // Subtle violet-blue corner aura
      const aura = g.createRadialGradient(cw * 0.85, ch * 0.15, 10, cw * 0.85, ch * 0.15, 290);
      aura.addColorStop(0, "rgba(99, 102, 241, 0.22)");
      aura.addColorStop(1, "rgba(99, 102, 241, 0)");
      g.fillStyle = aura;
      g.fillRect(0, 0, cw, ch);
    } else {
      // Smoked Obsidian Glass UI card ("obsidian_ui")
      const bg = g.createLinearGradient(0, 0, cw, ch);
      bg.addColorStop(0, "#101628");
      bg.addColorStop(0.55, "#0b1020");
      bg.addColorStop(1, "#141d34");
      g.fillStyle = bg;
      g.fillRect(0, 0, cw, ch);

      const aura = g.createRadialGradient(cw * 0.2, ch * 0.18, 12, cw * 0.2, ch * 0.18, 320);
      aura.addColorStop(0, "rgba(99, 102, 241, 0.34)");
      aura.addColorStop(0.6, "rgba(56, 189, 248, 0.12)");
      aura.addColorStop(1, "rgba(0,0,0,0)");
      g.fillStyle = aura;
      g.fillRect(0, 0, cw, ch);
    }

    // Optional clean editorial metadata / micro-UI printed inside card
    const isLight = variant === "alabaster_ui" || variant === "chrome";
    if (m.tag || m.title || m.metric || m.bars) {
      if (variant === "chrome") {
        // Frosted footer plate for legibility over liquid chrome
        const plate = g.createLinearGradient(0, ch * 0.52, 0, ch);
        plate.addColorStop(0, "rgba(10,14,24,0)");
        plate.addColorStop(0.45, "rgba(10,14,24,0.74)");
        plate.addColorStop(1, "rgba(10,14,24,0.92)");
        g.fillStyle = plate;
        g.fillRect(0, ch * 0.52, cw, ch * 0.48);
      }
      const ink = variant === "alabaster_ui" ? "#0f172a" : "#f8fafc";
      const subInk = variant === "alabaster_ui" ? "#475569" : "rgba(226,232,240,0.72)";
      const accent = m.accent || (variant === "alabaster_ui" ? "#4f46e5" : "#60a5fa");

      if (m.tag) {
        g.fillStyle = variant === "alabaster_ui" ? "rgba(79,70,229,0.10)" : "rgba(255,255,255,0.12)";
        _roundRectPath(g, 38, 38, Math.min(cw - 76, m.tag.length * 14 + 42), 38, 19);
        g.fill();
        g.fillStyle = accent;
        g.font = "700 18px 'Inter', 'Microsoft YaHei', sans-serif";
        g.fillText(m.tag, 58, 63);
      }

      if (m.bars) {
        // Crisp live-style mini chart inside card
        const bx0 = 44;
        const byBase = ch - 190;
        const bw = (cw - 88 - (m.bars.length - 1) * 14) / m.bars.length;
        for (let i = 0; i < m.bars.length; i++) {
          const bh = Math.max(24, m.bars[i] * 210);
          const bgBar = g.createLinearGradient(0, byBase - bh, 0, byBase);
          bgBar.addColorStop(0, i === m.bars.length - 1 ? "#38bdf8" : "#6366f1");
          bgBar.addColorStop(1, "rgba(99,102,241,0.22)");
          g.fillStyle = bgBar;
          _roundRectPath(g, bx0 + i * (bw + 14), byBase - bh, bw, bh, 10);
          g.fill();
        }
      }

      if (m.metric) {
        g.fillStyle = ink;
        g.font = "800 84px 'Inter', 'SF Pro Display', sans-serif";
        g.fillText(m.metric, 40, ch * 0.44);
      }

      if (m.title) {
        g.fillStyle = ink;
        g.font = "700 34px 'PingFang SC', 'Microsoft YaHei', sans-serif";
        g.fillText(m.title, 40, ch - 92);
      }
      if (m.sub) {
        g.fillStyle = subInk;
        g.font = "500 22px 'Inter', 'Microsoft YaHei', sans-serif";
        g.fillText(m.sub, 40, ch - 48);
      }
    }

    // Crisp 1.5px glass inner highlight frame
    g.strokeStyle = isLight ? "rgba(255,255,255,0.85)" : "rgba(255,255,255,0.26)";
    g.lineWidth = 3;
    _roundRectPath(g, 4, 4, cw - 8, ch - 8, 28);
    g.stroke();

    const tex = new THREE.CanvasTexture(c);
    tex.colorSpace = THREE.SRGBColorSpace;
    tex.anisotropy = 8;
    tex.needsUpdate = true;
    return tex;
  }

  // ---------------------------------------------------------------------------
  // 3. Custom Shaders: Optical Rounded Glass Card + Luminous 3D Prism Bar
  // ---------------------------------------------------------------------------
  const CARD_VERT = /* glsl */ `
    varying vec2 vUv;
    varying vec3 vNormalView;
    varying vec3 vViewDir;
    void main() {
      vUv = uv;
      vec4 mvPos = modelViewMatrix * vec4(position, 1.0);
      vNormalView = normalize(normalMatrix * normal);
      vViewDir = normalize(-mvPos.xyz);
      gl_Position = projectionMatrix * mvPos;
    }
  `;

  const CARD_FRAG = /* glsl */ `
    uniform sampler2D uMap;
    uniform float uOpacity;
    uniform float uRadius;
    uniform float uAspect;
    uniform float uBlur;
    uniform float uSheen;
    uniform vec3 uRimColor;
    varying vec2 vUv;
    varying vec3 vNormalView;
    varying vec3 vViewDir;

    float sdRoundedBox(vec2 p, vec2 b, float r) {
      vec2 q = abs(p) - b + r;
      return min(max(q.x, q.y), 0.0) + length(max(q, 0.0)) - r;
    }

    vec4 sampleBokeh(sampler2D tex, vec2 uv, float blur) {
      if (blur < 0.0008) return texture2D(tex, uv);
      vec2 o = vec2(blur / uAspect, blur);
      vec4 acc = texture2D(tex, uv) * 0.24;
      acc += texture2D(tex, clamp(uv + vec2( o.x,  0.0), 0.01, 0.99)) * 0.11;
      acc += texture2D(tex, clamp(uv + vec2(-o.x,  0.0), 0.01, 0.99)) * 0.11;
      acc += texture2D(tex, clamp(uv + vec2( 0.0,  o.y), 0.01, 0.99)) * 0.11;
      acc += texture2D(tex, clamp(uv + vec2( 0.0, -o.y), 0.01, 0.99)) * 0.11;
      acc += texture2D(tex, clamp(uv + vec2( o.x,  o.y) * 0.72, 0.01, 0.99)) * 0.08;
      acc += texture2D(tex, clamp(uv + vec2(-o.x,  o.y) * 0.72, 0.01, 0.99)) * 0.08;
      acc += texture2D(tex, clamp(uv + vec2( o.x, -o.y) * 0.72, 0.01, 0.99)) * 0.08;
      acc += texture2D(tex, clamp(uv + vec2(-o.x, -o.y) * 0.72, 0.01, 0.99)) * 0.08;
      return acc;
    }

    void main() {
      vec2 p = (vUv - 0.5) * vec2(uAspect, 1.0);
      vec2 halfB = vec2(uAspect * 0.5, 0.5);
      float d = sdRoundedBox(p, halfB, uRadius);
      float aa = 0.004 + uBlur * 0.65;
      float shapeMask = 1.0 - smoothstep(-aa, aa, d);
      if (shapeMask < 0.004) discard;

      vec4 col = sampleBokeh(uMap, vUv, uBlur);

      // Physical Fresnel glass rim & diagonal specular sweep
      float ndotv = abs(dot(normalize(vNormalView), normalize(vViewDir)));
      float fresnel = pow(1.0 - clamp(ndotv, 0.0, 1.0), 2.4);
      float edgeGlow = smoothstep(-0.026, -0.002, d) * shapeMask;
      float sweep = exp(-pow((vUv.x * 0.75 + vUv.y * 0.55 - uSheen) * 5.2, 2.0)) * 0.24;

      vec3 finalRgb = col.rgb + uRimColor * (fresnel * 0.36 + edgeGlow * 0.34) + vec3(sweep);
      float alpha = shapeMask * col.a * uOpacity;
      gl_FragColor = vec4(finalRgb, alpha);
    }
  `;

  function createGlassCardMesh(width, height, texture, opts) {
    const o = opts || {};
    const geo = new THREE.PlaneGeometry(width, height, 1, 1);
    const mat = new THREE.ShaderMaterial({
      uniforms: {
        uMap: { value: texture },
        uOpacity: { value: o.opacity != null ? o.opacity : 0.96 },
        uRadius: { value: o.radius != null ? o.radius : 0.068 },
        uAspect: { value: width / height },
        uBlur: { value: 0.0 },
        uSheen: { value: 0.3 },
        uRimColor: { value: new THREE.Color(o.rimColor || 0xc7d8ff) },
      },
      vertexShader: CARD_VERT,
      fragmentShader: CARD_FRAG,
      transparent: true,
      side: THREE.DoubleSide,
      depthWrite: true,
    });
    const mesh = new THREE.Mesh(geo, mat);
    mesh.userData.cardMat = mat;
    return mesh;
  }

  // Glossy porcelain-bordered Photo Card Shader with Analytic 11-Tap Directional Velocity Motion Blur
  // + Optical Bokeh DOF + Far-Depth Atmospheric Mist (matches & beats cinema AR card-dealing shots!)
  const PHOTO_CARD_FRAG = /* glsl */ `
    uniform sampler2D uMap;
    uniform float uOpacity;
    uniform float uRadius;
    uniform float uAspect;
    uniform float uBorder;
    uniform float uBlur;
    uniform vec2 uVelBlur;
    uniform float uSheen;
    uniform float uFogAmt;
    uniform vec3 uFogColor;
    varying vec2 vUv;
    varying vec3 vNormalView;
    varying vec3 vViewDir;

    float sdRoundedBox(vec2 p, vec2 b, float r) {
      vec2 q = abs(p) - b + r;
      return min(max(q.x, q.y), 0.0) + length(max(q, 0.0)) - r;
    }

    vec4 evalCardAt(vec2 uv) {
      vec2 p = (uv - 0.5) * vec2(uAspect, 1.0);
      vec2 halfB = vec2(uAspect * 0.5, 0.5);
      float dOut = sdRoundedBox(p, halfB, uRadius);
      float aa = 0.0045 + uBlur * 0.55;
      float outerMask = 1.0 - smoothstep(-aa, aa, dOut);
      if (outerMask < 0.002) return vec4(0.0);

      // Crisp thin porcelain-white glossy photo border
      float dIn = sdRoundedBox(p, halfB - vec2(uBorder), max(0.008, uRadius - uBorder * 0.65));
      float photoMask = 1.0 - smoothstep(-0.004, 0.004, dIn);

      // Remap inner UV to fill photo window cleanly
      vec2 inset = vec2(uBorder / uAspect, uBorder);
      vec2 pUv = clamp((uv - inset) / max(vec2(0.001), 1.0 - inset * 2.0), 0.005, 0.995);

      vec3 photoRgb;
      if (uBlur > 0.0008) {
        vec2 o = vec2(uBlur / uAspect, uBlur);
        photoRgb = texture2D(uMap, pUv).rgb * 0.28
          + texture2D(uMap, clamp(pUv + vec2( o.x, 0.0), 0.01, 0.99)).rgb * 0.12
          + texture2D(uMap, clamp(pUv + vec2(-o.x, 0.0), 0.01, 0.99)).rgb * 0.12
          + texture2D(uMap, clamp(pUv + vec2(0.0,  o.y), 0.01, 0.99)).rgb * 0.12
          + texture2D(uMap, clamp(pUv + vec2(0.0, -o.y), 0.01, 0.99)).rgb * 0.12
          + texture2D(uMap, clamp(pUv + vec2( o.x,  o.y) * 0.7, 0.01, 0.99)).rgb * 0.06
          + texture2D(uMap, clamp(pUv + vec2(-o.x,  o.y) * 0.7, 0.01, 0.99)).rgb * 0.06
          + texture2D(uMap, clamp(pUv + vec2( o.x, -o.y) * 0.7, 0.01, 0.99)).rgb * 0.06
          + texture2D(uMap, clamp(pUv + vec2(-o.x, -o.y) * 0.7, 0.01, 0.99)).rgb * 0.06;
      } else {
        photoRgb = texture2D(uMap, pUv).rgb;
      }

      // Subtle paper sheen & crisp porcelain frame tint
      float ndotv = abs(dot(normalize(vNormalView), normalize(vViewDir)));
      float fresnel = pow(1.0 - clamp(ndotv, 0.0, 1.0), 2.5);
      float sweep = exp(-pow((uv.x * 0.8 + uv.y * 0.5 - uSheen) * 5.0, 2.0)) * 0.18;
      vec3 frameRgb = vec3(0.955, 0.962, 0.975) + vec3(fresnel * 0.06);
      vec3 rgb = mix(frameRgb, photoRgb + vec3(sweep + fresnel * 0.14), photoMask);
      rgb = mix(rgb, uFogColor, clamp(uFogAmt, 0.0, 0.65));
      return vec4(rgb, outerMask);
    }

    void main() {
      float vLen = length(uVelBlur);
      vec4 res;
      if (vLen < 0.003) {
        res = evalCardAt(vUv);
      } else {
        // 11-tap directional velocity streak for physical card-dealing whip blur!
        vec3 rgbAcc = vec3(0.0);
        float aAcc = 0.0;
        for (int i = -5; i <= 5; i++) {
          float f = float(i) / 5.0;
          vec4 s = evalCardAt(vUv - uVelBlur * f);
          rgbAcc += s.rgb * s.a;
          aAcc += s.a;
        }
        float aAvg = aAcc / 11.0;
        res = vec4(aAvg > 0.001 ? rgbAcc / aAcc : vec3(0.0), aAvg);
      }
      if (res.a * uOpacity < 0.004) discard;
      gl_FragColor = vec4(res.rgb, res.a * uOpacity);
    }
  `;

  function createPhotoCardMesh(width, height, texture, opts) {
    const o = opts || {};
    // Slightly padded plane so directional velocity streak never clips at plane boundary!
    const pad = o.blurPad != null ? o.blurPad : 1.0;
    const geo = new THREE.PlaneGeometry(width * pad, height * pad, 1, 1);
    const mat = new THREE.ShaderMaterial({
      uniforms: {
        uMap: { value: texture },
        uOpacity: { value: o.opacity != null ? o.opacity : 1.0 },
        uRadius: { value: o.radius != null ? o.radius : 0.042 },
        uAspect: { value: width / height },
        uBorder: { value: o.border != null ? o.border : 0.036 },
        uBlur: { value: 0.0 },
        uVelBlur: { value: new THREE.Vector2(0, 0) },
        uSheen: { value: 0.35 },
        uFogAmt: { value: 0.0 },
        uFogColor: { value: new THREE.Color(o.fogColor || 0x101c22) },
      },
      vertexShader: CARD_VERT,
      fragmentShader: PHOTO_CARD_FRAG,
      transparent: true,
      side: THREE.DoubleSide,
      depthWrite: true,
    });
    const mesh = new THREE.Mesh(geo, mat);
    mesh.userData.photoMat = mat;
    return mesh;
  }

  /**
   * 2D Anime Avatar Puppet inside Three.js:
   *   - Razor-sharp native RGBA (zero blurry video matting!)
   *   - Audio-driven cel-shaded lip-sync + periodic natural anime blink
   *   - True 3D Z-buffer occlusion with surrounding 3D cards in ONE pass!
   */
  function createAnimePuppet(imgEl, opts) {
    const o = opts || {};
    const size = o.texSize || 1024;
    const c = _makeCanvas(size, size);
    const g = c.getContext("2d");
    const tex = new THREE.CanvasTexture(c);
    tex.colorSpace = THREE.SRGBColorSpace;
    tex.anisotropy = 8;

    const mouth = o.mouth || { u: 0.502, v: 0.378, w: 0.062, h: 0.038 };
    const eyes = o.eyes || {
      lu: 0.440, ru: 0.562, v: 0.285, w: 0.072, h: 0.034,
    };
    const skinCol = o.skinColor || "#f4cdb0";
    const inkCol = o.inkColor || "#2a1d19";

    function redraw(t, audioAmp) {
      g.clearRect(0, 0, size, size);
      if (imgEl && imgEl.complete && imgEl.naturalWidth > 0) {
        g.drawImage(imgEl, 0, 0, size, size);
      }

      // 1. Audio-driven native cel-shaded anime lip-sync
      const open = clamp01((audioAmp - 0.08) * 1.45);
      if (open > 0.05) {
        const mx = mouth.u * size;
        const my = mouth.v * size;
        const mw = mouth.w * size * (0.72 + open * 0.28);
        const mh = mouth.h * size * (0.18 + open * 0.92);

        // Cover original closed smile line softly with exact matched cheek skin tone
        g.fillStyle = skinCol;
        g.beginPath();
        g.ellipse(mx, my + 2, mw * 0.72, mouth.h * size * 0.48, 0, 0, Math.PI * 2);
        g.fill();

        // Draw crisp anime open mouth (rounded D-shape with subtle teeth & coral tongue)
        g.save();
        g.beginPath();
        g.moveTo(mx - mw * 0.5, my - mh * 0.25);
        g.quadraticCurveTo(mx, my - mh * 0.42, mx + mw * 0.5, my - mh * 0.25);
        g.quadraticCurveTo(mx + mw * 0.44, my + mh * 0.78, mx, my + mh * 0.85);
        g.quadraticCurveTo(mx - mw * 0.44, my + mh * 0.78, mx - mw * 0.5, my - mh * 0.25);
        g.closePath();
        g.fillStyle = "#8a363c";
        g.fill();
        g.clip();
        // Upper subtle anime teeth strip
        g.fillStyle = "#fff8f4";
        g.fillRect(mx - mw * 0.5, my - mh * 0.45, mw, mh * 0.38);
        // Warm coral tongue arc
        g.fillStyle = "#de7578";
        g.beginPath();
        g.ellipse(mx, my + mh * 0.68, mw * 0.38, mh * 0.42, 0, 0, Math.PI * 2);
        g.fill();
        g.restore();

        // Crisp cel-shaded outline
        g.strokeStyle = inkCol;
        g.lineWidth = 2.6;
        g.beginPath();
        g.moveTo(mx - mw * 0.5, my - mh * 0.25);
        g.quadraticCurveTo(mx, my - mh * 0.42, mx + mw * 0.5, my - mh * 0.25);
        g.quadraticCurveTo(mx + mw * 0.44, my + mh * 0.78, mx, my + mh * 0.85);
        g.quadraticCurveTo(mx - mw * 0.44, my + mh * 0.78, mx - mw * 0.5, my - mh * 0.25);
        g.closePath();
        g.stroke();
      }

      // 2. Natural periodic anime eye blink (every 3.3s, 150ms crisp blink)
      const bCycle = (t + 1.1) % 3.35;
      let blink = 0;
      if (bCycle < 0.15) {
        blink = Math.sin((bCycle / 0.15) * Math.PI);
      }
      if (blink > 0.04) {
        const ew = eyes.w * size;
        const eh = eyes.h * size;
        const ey = eyes.v * size;
        [eyes.lu * size, eyes.ru * size].forEach((ex) => {
          const lidH = eh * 1.12 * blink;
          // Upper eyelid lowering in skin tone
          g.fillStyle = skinCol;
          g.beginPath();
          g.rect(ex - ew * 0.52, ey - eh * 0.58, ew * 1.04, lidH);
          g.fill();
          // Crisp curved closed-lash stroke
          g.strokeStyle = inkCol;
          g.lineWidth = 3.2;
          g.lineCap = "round";
          const yLash = ey - eh * 0.55 + lidH;
          g.beginPath();
          g.moveTo(ex - ew * 0.44, yLash);
          g.quadraticCurveTo(ex, yLash + 4.5 * blink, ex + ew * 0.44, yLash);
          g.stroke();
        });
      }

      tex.needsUpdate = true;
    }

    const planeW = o.width || 6.4;
    const planeH = o.height || 6.4;
    const geo = new THREE.PlaneGeometry(planeW, planeH, 1, 1);
    const mat = new THREE.MeshBasicMaterial({
      map: tex,
      transparent: true,
      alphaTest: 0.06,
      depthWrite: true,
      side: THREE.DoubleSide,
    });
    const mesh = new THREE.Mesh(geo, mat);
    redraw(0, 0);
    return { mesh, tex, redraw };
  }

  const PRISM_VERT = /* glsl */ `
    varying vec3 vLocalPos;
    varying vec3 vNormalView;
    varying vec3 vViewDir;
    void main() {
      vLocalPos = position;
      vec4 mvPos = modelViewMatrix * vec4(position, 1.0);
      vNormalView = normalize(normalMatrix * normal);
      vViewDir = normalize(-mvPos.xyz);
      gl_Position = projectionMatrix * mvPos;
    }
  `;

  const PRISM_FRAG = /* glsl */ `
    uniform vec3 uColorBot;
    uniform vec3 uColorTop;
    uniform vec3 uRimColor;
    uniform float uOpacity;
    uniform float uGlow;
    varying vec3 vLocalPos;
    varying vec3 vNormalView;
    varying vec3 vViewDir;
    void main() {
      float h = clamp(vLocalPos.y + 0.5, 0.0, 1.0);
      vec3 base = mix(uColorBot, uColorTop, pow(h, 0.78));
      float ndotv = abs(dot(normalize(vNormalView), normalize(vViewDir)));
      float fresnel = pow(1.0 - clamp(ndotv, 0.0, 1.0), 2.1);
      // Bright glossy specular crown on top cap & vertical glass edge
      float topCap = smoothstep(0.46, 0.50, vLocalPos.y);
      float edgeX = smoothstep(0.42, 0.50, abs(vLocalPos.x));
      float edgeZ = smoothstep(0.42, 0.50, abs(vLocalPos.z));
      float bevel = clamp(edgeX * edgeZ + topCap * 0.85, 0.0, 1.0);
      vec3 col = base * (0.82 + 0.38 * h) + uRimColor * (fresnel * 0.55 + bevel * 0.55) + uColorTop * (uGlow * 0.42);
      float alpha = clamp(mix(0.68, 0.96, h) + fresnel * 0.22 + topCap * 0.15, 0.0, 1.0) * uOpacity;
      gl_FragColor = vec4(col, alpha);
    }
  `;

  function createPrismBarMesh(colorBot, colorTop, rimColor) {
    // Unit box centered at y=+0.5 so scaling Y grows cleanly upward from base y=0!
    const geo = new THREE.BoxGeometry(1, 1, 1);
    geo.translate(0, 0.5, 0);
    const mat = new THREE.ShaderMaterial({
      uniforms: {
        uColorBot: { value: new THREE.Color(colorBot || 0x312e81) },
        uColorTop: { value: new THREE.Color(colorTop || 0x38bdf8) },
        uRimColor: { value: new THREE.Color(rimColor || 0xe0f2fe) },
        uOpacity: { value: 1.0 },
        uGlow: { value: 0.0 },
      },
      vertexShader: PRISM_VERT,
      fragmentShader: PRISM_FRAG,
      transparent: true,
      depthWrite: true,
    });
    const mesh = new THREE.Mesh(geo, mat);
    mesh.userData.prismMat = mat;
    return mesh;
  }

  // ---------------------------------------------------------------------------
  // 4. Unified 3D Studio Engine + 6-Tap GPU Shutter Blur + Depth-Pass Split
  // ---------------------------------------------------------------------------
  function createStudio3D(canvasEl, opts) {
    const o = opts || {};
    const width = o.width || getViewport().w;
    const height = o.height || getViewport().h;
    const renderer = new THREE.WebGLRenderer({
      canvas: canvasEl,
      alpha: true,
      antialias: true,
      premultipliedAlpha: false,
      preserveDrawingBuffer: true,
      powerPreference: "high-performance",
    });
    renderer.setPixelRatio(1);
    renderer.setSize(width, height, false);
    renderer.setClearColor(0x000000, 0);
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.08;

    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(o.fov || 38, width / height, 0.1, 200);
    camera.position.set(0, 0, o.camZ || 11.5);

    // Balanced studio 3-point lighting
    const hemi = new THREE.HemisphereLight(0xf1f5ff, 0x1e293b, 0.9);
    const key = new THREE.DirectionalLight(0xffffff, 1.35);
    key.position.set(5, 8, 10);
    const rim = new THREE.DirectionalLight(0x60a5fa, 0.85);
    rim.position.set(-7, 4, -5);
    scene.add(hemi, key, rim);

    // 4-tap GPU temporal shutter blur accumulator (transparent RGBA safe, ultra-fast without MSAA stall)
    const SHUTTER_N = 4;
    const rts = [];
    for (let i = 0; i < SHUTTER_N; i++) {
      rts.push(
        new THREE.WebGLRenderTarget(width, height, {
          minFilter: THREE.LinearFilter,
          magFilter: THREE.LinearFilter,
          format: THREE.RGBAFormat,
          type: THREE.UnsignedByteType,
          depthBuffer: true,
          samples: 0,
        })
      );
    }

    const accumScene = new THREE.Scene();
    const accumCam = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);
    const accumMat = new THREE.ShaderMaterial({
      uniforms: {
        uT0: { value: rts[0].texture },
        uT1: { value: rts[1].texture },
        uT2: { value: rts[2].texture },
        uT3: { value: rts[3].texture },
      },
      vertexShader: `varying vec2 vUv; void main(){ vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }`,
      fragmentShader: `
        uniform sampler2D uT0, uT1, uT2, uT3;
        varying vec2 vUv;
        void main() {
          vec4 s0 = texture2D(uT0, vUv);
          vec4 s1 = texture2D(uT1, vUv);
          vec4 s2 = texture2D(uT2, vUv);
          vec4 s3 = texture2D(uT3, vUv);
          // Premultiply before averaging to prevent dark halo fringes on transparent motion trails
          vec3 rgb = (s0.rgb*s0.a + s1.rgb*s1.a + s2.rgb*s2.a + s3.rgb*s3.a) * 0.25;
          float a = (s0.a + s1.a + s2.a + s3.a) * 0.25;
          vec3 unpremul = a > 0.001 ? rgb / a : vec3(0.0);
          gl_FragColor = vec4(unpremul, a);
        }
      `,
      transparent: true,
      depthTest: false,
      depthWrite: false,
    });
    accumScene.add(new THREE.Mesh(new THREE.PlaneGeometry(2, 2), accumMat));

    const _worldPos = new THREE.Vector3();

    /**
     * Filter scene meshes by pass ("all" | "back" | "front") before drawing.
     * Objects with userData.depthLayer === "back"|"front" force that pass;
     * objects with "auto" split automatically across worldZ < presenterZ ("back") vs >= ("front").
     */
    function applyPassMask(pass, presenterZ) {
      const saved = [];
      if (pass === "all") return saved;
      scene.updateMatrixWorld(true);
      const zSplit = presenterZ != null ? presenterZ : 0.0;
      scene.traverse((obj) => {
        if (!obj.isMesh && !obj.isLine && !obj.isPoints) return;
        const layer = obj.userData && obj.userData.depthLayer;
        if (!layer) return;
        let show = true;
        if (layer === "back") show = pass === "back";
        else if (layer === "front") show = pass === "front";
        else if (layer === "auto") {
          obj.getWorldPosition(_worldPos);
          show = pass === "back" ? _worldPos.z < zSplit : _worldPos.z >= zSplit;
        }
        if (obj.visible !== show) {
          saved.push([obj, obj.visible]);
          obj.visible = show;
        }
      });
      return saved;
    }

    function restoreMask(saved) {
      for (let i = 0; i < saved.length; i++) saved[i][0].visible = saved[i][1];
    }

    function renderPass(t, pass, updateFn, opts2) {
      const ro = opts2 || {};
      const shutter = ro.shutter || 0;
      const zSplit = ro.presenterZ != null ? ro.presenterZ : 0.0;

      if (shutter <= 0.0005) {
        updateFn(t, pass);
        const saved = applyPassMask(pass, zSplit);
        renderer.setRenderTarget(null);
        renderer.clear();
        renderer.render(scene, camera);
        restoreMask(saved);
        return;
      }

      // 6-tap temporal shutter accumulation
      for (let i = 0; i < SHUTTER_N; i++) {
        const frac = i / (SHUTTER_N - 1) - 0.5; // centered shutter [-0.5, +0.5]
        const tSub = Math.max(0, t + frac * shutter);
        updateFn(tSub, pass);
        const saved = applyPassMask(pass, zSplit);
        renderer.setRenderTarget(rts[i]);
        renderer.clear();
        renderer.render(scene, camera);
        restoreMask(saved);
      }
      // Re-apply exact center pose so DOM sync matches exact t
      updateFn(t, pass);
      renderer.setRenderTarget(null);
      renderer.clear();
      renderer.render(accumScene, accumCam);
    }

    /**
     * Project normalized screen coordinates (nx in [0..1], ny in [0..1])
     * onto a 3D world point at a given world Z plane!
     */
    function screenToWorld(nx, ny, worldZ) {
      const z = worldZ != null ? worldZ : 0;
      const dist = camera.position.z - z;
      const vH = 2 * Math.tan(THREE.MathUtils.degToRad(camera.fov * 0.5)) * dist;
      const vW = vH * camera.aspect;
      return new THREE.Vector3(
        camera.position.x + (nx - 0.5) * vW,
        camera.position.y + (0.5 - ny) * vH,
        z
      );
    }

    return {
      renderer,
      scene,
      camera,
      lights: { hemi, key, rim },
      renderPass,
      screenToWorld,
    };
  }

  // ---------------------------------------------------------------------------
  // 4.5 Theme Tokens Runtime, Framecache Video Resolver & New 3D Building Blocks (C-10)
  // ---------------------------------------------------------------------------
  let _activeTheme = { id: "saas_violet", polarity: "dark" };

  function applyTheme(themeId, polarity, overrides) {
    const isCustomObj = themeId && typeof themeId === "object";
    const tid = isCustomObj ? String(themeId.id || "custom") : ((themeId && TOKENS[themeId]) ? themeId : "saas_violet");
    const pol = String(polarity || "dark").toLowerCase() === "light" ? "light" : "dark";
    const th = isCustomObj ? themeId : (TOKENS[tid] || TOKENS.saas_violet);
    const basePal = (th[pol] || th.dark || TOKENS.saas_violet[pol]);
    const ov = overrides && typeof overrides === "object" ? overrides : {};
    const pal = Object.assign({}, basePal, (ov[pol] && typeof ov[pol] === "object") ? ov[pol] : {});
    _activeTheme = {
      id: tid,
      polarity: pol,
      label: th.label || tid,
      surface: (ov.surface && ov.surface[pol]) || (th.surface && th.surface[pol]) || "clean",
      type: Object.assign({}, th.type || {}, ov.type || {}),
      motion_feel: ov.motion_feel || th.motion_feel || "snappy",
      motion: Object.assign({ dur_scale: 1.0, overshoot: 1.06, stagger_ms: 70 }, th.motion || {}),
      radius: Object.assign({ card: 16, frame: 14, pill: 999 }, th.radius || {}, ov.radius || {}),
      subtitle: ov.subtitle || th.subtitle || "capsule_dark",
      ...pal,
    };
    if (typeof document !== "undefined" && document.documentElement) {
      const rs = document.documentElement.style;
      document.documentElement.setAttribute("data-vibe-theme", tid);
      document.documentElement.setAttribute("data-vibe-polarity", pol);
      Object.keys(pal).forEach((k) => {
        rs.setProperty("--t-" + k.replace(/_/g, "-"), String(pal[k]));
      });
    }
    return Object.assign({}, _activeTheme);
  }

  // ---------------------------------------------------------------------------
  // 4.6 Cinematic Camera Moves & Studio Lighting Presets (Motion Prompt Bridge)
  // ---------------------------------------------------------------------------
  const CAMERA_MOVES = [
    "pan",
    "tilt",
    "dolly_in",
    "dolly_out",
    "zoom_in",
    "tracking",
    "orbit",
    "crane_up",
    "dolly_zoom",
    "rack_focus",
    "handheld",
    "dutch_angle",
    "whip_pan",
    "arc_push",
  ];

  const LIGHTING_PRESETS = {
    studio_three_point: { hemi: [0xf1f5ff, 0x1e293b, 0.90], key: [0xffffff, 1.35, [5, 8, 10]], rim: [0x60a5fa, 0.85, [-7, 4, -5]], exposure: 1.08 },
    rembrandt: { hemi: [0x3b2f2a, 0x0b0908, 0.32], key: [0xffe4c4, 2.05, [6.5, 6.0, 5.5]], rim: [0x93c5fd, 0.45, [-6, 2.5, -6]], exposure: 1.02 },
    rim_neon: { hemi: [0x1b2238, 0x090b14, 0.45], key: [0xe2e8f0, 0.95, [3, 5, 9]], rim: ["accent", 2.15, [-6.5, 3.5, -5.5]], exposure: 1.12 },
    chiaroscuro: { hemi: [0x1e2028, 0x050507, 0.16], key: [0xfff8eb, 2.50, [8, 7, 3.5]], rim: [0x475569, 0.25, [-8, -2, -6]], exposure: 0.96 },
    golden_hour: { hemi: [0xffedd5, 0x2d1e15, 0.65], key: [0xffb454, 1.85, [9, 3.2, 6]], rim: [0xfde68a, 1.10, [-7, 2.2, -5]], exposure: 1.10 },
    blue_hour: { hemi: [0x93c5fd, 0x0f172a, 0.72], key: [0x60a5fa, 1.20, [4, 7, 8]], rim: [0xf97316, 0.95, [-7, 3, -5]], exposure: 1.06 },
    split_dramatic: { hemi: [0x1f2937, 0x090b10, 0.22], key: [0xffffff, 2.20, [10, 1.5, 2.5]], rim: ["accent", 1.35, [-9, 1.5, -2.5]], exposure: 1.00 },
    soft_editorial: { hemi: [0xffffff, 0xe2e8f0, 1.18], key: [0xffffff, 1.05, [2.5, 8.5, 11]], rim: [0xcbd5e1, 0.55, [-5, 5, -4]], exposure: 1.12 },
    backlight: { hemi: [0x334155, 0x090d16, 0.35], key: [0xcbd5e1, 0.55, [1.5, 3, 9]], rim: [0xffffff, 2.60, [0, 4.5, -9]], exposure: 1.08 },
  };

  /**
   * Apply a deterministic, frame-locked cinematic camera movement to a Three.js PerspectiveCamera.
   * @param {THREE.PerspectiveCamera} camera
   * @param {string} kind - one of CAMERA_MOVES (e.g. "dolly_zoom", "orbit", "dutch_angle", "handheld")
   * @param {number} u - normalized progress [0..1] (or continuous time seconds for "handheld")
   * @param {object} [opts] - { basePos:[x,y,z], target:[x,y,z], baseFov, amp, angleDeg, radius, t }
   */
  function applyCameraMove(camera, kind, u, opts) {
    if (!camera) return { kind: String(kind || ""), applied: false };
    const o = opts || {};
    const k = String(kind || "dolly_in").toLowerCase();
    const bp = o.basePos || [0, 0, 11.5];
    const tg = o.target || [0, 0, 0];
    const baseFov = Number(o.baseFov || 38);
    const amp = o.amp != null ? Number(o.amp) : 1.0;
    const p = clamp01(u);
    const e = easeInOutCubic(p);

    let cx = bp[0], cy = bp[1], cz = bp[2];
    let lx = tg[0], ly = tg[1], lz = tg[2];
    let fov = baseFov;
    let rollRad = 0;

    if (k === "pan") {
      lx = tg[0] + lerp(-2.4, 2.4, e) * amp;
    } else if (k === "tilt") {
      ly = tg[1] + lerp(-1.8, 1.8, e) * amp;
    } else if (k === "dolly_in") {
      cz = lerp(bp[2], Math.max(2.5, bp[2] - 3.6 * amp), easeOutCubic(p));
    } else if (k === "dolly_out") {
      cz = lerp(Math.max(2.5, bp[2] - 3.2 * amp), bp[2] + 1.2 * amp, easeOutCubic(p));
    } else if (k === "zoom_in") {
      fov = lerp(baseFov, Math.max(16, baseFov - 12 * amp), easeOutCubic(p));
    } else if (k === "tracking") {
      const dx = lerp(-2.2, 2.2, e) * amp;
      cx = bp[0] + dx;
      lx = tg[0] + dx;
    } else if (k === "orbit") {
      const r = o.radius != null ? Number(o.radius) : Math.hypot(bp[0] - tg[0], bp[2] - tg[2]);
      const sweep = (o.angleDeg != null ? Number(o.angleDeg) : 48) * (Math.PI / 180) * amp;
      const theta = lerp(-sweep * 0.5, sweep * 0.5, e);
      cx = tg[0] + Math.sin(theta) * r;
      cz = tg[2] + Math.cos(theta) * r;
    } else if (k === "arc_push") {
      const r0 = o.radius != null ? Number(o.radius) : Math.hypot(bp[0] - tg[0], bp[2] - tg[2]);
      const r = lerp(r0, Math.max(3.2, r0 - 2.8 * amp), e);
      const theta = lerp(-0.32, 0.28, e) * amp;
      cx = tg[0] + Math.sin(theta) * r;
      cz = tg[2] + Math.cos(theta) * r;
      cy = bp[1] + lerp(0.8, -0.2, e) * amp;
    } else if (k === "crane_up") {
      cy = bp[1] + lerp(-0.9, 2.8, e) * amp;
      cz = bp[2] + lerp(0, 1.4, e) * amp;
    } else if (k === "dolly_zoom") {
      // Classic Vertigo / Hitchcock: keep subject height constant while shifting FOV & distance
      const fovStart = baseFov;
      const fovEnd = clamp(baseFov + 18 * amp, 18, 72);
      fov = lerp(fovStart, fovEnd, e);
      const baseDist = Math.max(1.5, bp[2] - tg[2]);
      const halfH = Math.tan(THREE.MathUtils.degToRad(fovStart * 0.5)) * baseDist;
      const newDist = halfH / Math.tan(THREE.MathUtils.degToRad(fov * 0.5));
      cz = tg[2] + newDist;
    } else if (k === "dutch_angle") {
      const deg = o.angleDeg != null ? Number(o.angleDeg) : 13;
      rollRad = THREE.MathUtils.degToRad(deg * easeOutCubic(p) * amp);
    } else if (k === "handheld") {
      const tt = o.t != null ? Number(o.t) : u;
      cx = bp[0] + (Math.sin(tt * 2.1) * 0.085 + Math.sin(tt * 5.3) * 0.032) * amp;
      cy = bp[1] + (Math.cos(tt * 1.7) * 0.065 + Math.sin(tt * 4.1) * 0.025) * amp;
      rollRad = (Math.sin(tt * 1.9) * 0.012 + Math.cos(tt * 3.7) * 0.005) * amp;
    } else if (k === "whip_pan") {
      const fast = p < 0.5 ? 8 * Math.pow(p, 4) : 1 - 8 * Math.pow(1 - p, 4);
      lx = tg[0] + lerp(-7.5, 7.5, fast) * amp;
    } else if (k === "rack_focus") {
      // Subtle micro push paired with caller-readable focusPlane metadata
      cz = lerp(bp[2], bp[2] - 0.65 * amp, e);
    }

    camera.position.set(cx, cy, cz);
    camera.fov = fov;
    camera.lookAt(lx, ly, lz);
    if (Math.abs(rollRad) > 1e-5) {
      camera.rotation.z += rollRad;
    }
    camera.updateProjectionMatrix();
    return {
      kind: k,
      applied: true,
      fov,
      position: [cx, cy, cz],
      target: [lx, ly, lz],
      rollDeg: THREE.MathUtils.radToDeg(rollRad),
      focusDistance: lerp(4.0, 12.0, e),
    };
  }

  /**
   * Apply one of 9 studio/cinematic lighting presets to a VibeKit studio instance.
   */
  function applyLightingPreset(studio, presetName, opts) {
    const keyName = String(presetName || "studio_three_point").toLowerCase();
    const spec = LIGHTING_PRESETS[keyName] || LIGHTING_PRESETS.studio_three_point;
    const o = opts || {};
    const intensityScale = o.intensity != null ? Number(o.intensity) : 1.0;
    const th = getActiveTheme();

    function _resolveColor(c) {
      if (c === "accent") return new THREE.Color(o.accentColor || th.accent || "#8554E8");
      return new THREE.Color(c);
    }

    if (studio && studio.lights) {
      const { hemi, key, rim } = studio.lights;
      if (hemi) {
        hemi.color.copy(_resolveColor(spec.hemi[0]));
        hemi.groundColor.copy(_resolveColor(spec.hemi[1]));
        hemi.intensity = spec.hemi[2] * intensityScale;
      }
      if (key) {
        key.color.copy(_resolveColor(spec.key[0]));
        key.intensity = spec.key[1] * intensityScale;
        key.position.set(spec.key[2][0], spec.key[2][1], spec.key[2][2]);
      }
      if (rim) {
        rim.color.copy(_resolveColor(spec.rim[0]));
        rim.intensity = spec.rim[1] * intensityScale;
        rim.position.set(spec.rim[2][0], spec.rim[2][1], spec.rim[2][2]);
      }
    }
    if (studio && studio.renderer && spec.exposure) {
      studio.renderer.toneMappingExposure = spec.exposure;
    }
    return { preset: keyName, exposure: spec.exposure, applied: Boolean(studio && studio.lights) };
  }

  function getActiveTheme() {
    if (!_activeTheme.bg) return applyTheme("saas_violet", "dark");
    return Object.assign({}, _activeTheme);
  }

  function videoFrameSrc(src, localSec) {
    if (!src || typeof src !== "string") return "";
    const map = global.__VIBE_VIDEO_FRAMES || {};
    const norm = src.replace(/\\/g, "/").replace(/^\.\//, "");
    const info = map[src] || map[norm] || map["./" + norm];
    if (!info || !info.uri_pattern) return src;
    const fps = Math.max(1, Number(info.fps) || 60);
    const count = Math.max(1, Number(info.count) || 1);
    const sec = Math.max(0, Number(localSec) || 0);
    const frameNo = (Math.floor(sec * fps) % count) + 1;
    return String(info.uri_pattern).replace(/%0(\d+)d/g, (_, width) =>
      String(frameNo).padStart(Number(width), "0")
    );
  }

  /**
   * Authentic 2-sided 3D flip card mesh (independent front & back textures, never mirrored).
   * Front face sits at z = +thickness/2 (THREE.FrontSide); back face sits at z = -thickness/2
   * rotated PI around Y (THREE.FrontSide), with thin core edge slab and S-curve flipAt().
   */
  function createFlipCardMesh(frontTex, backTex, opts) {
    const o = opts || {};
    const cw = Number(o.w || o.width || 2.8);
    const ch = Number(o.h || o.height || 3.4);
    const radius = Number(o.radius != null ? o.radius : 0.08);
    const thickness = Math.max(0.01, Number(o.thickness != null ? o.thickness : 0.06));
    const aspect = cw / ch;

    const group = new THREE.Group();
    const mkFaceMat = (tex) =>
      new THREE.ShaderMaterial({
        uniforms: {
          uMap: { value: tex },
          uOpacity: { value: 1.0 },
          uRadius: { value: radius },
          uAspect: { value: aspect },
          uBlur: { value: 0.0 },
          uSheen: { value: 0.25 },
          uRimColor: { value: new THREE.Color(o.rimColor || getActiveTheme().accent || "#d6c2ff") },
        },
        vertexShader: CARD_VERT,
        fragmentShader: CARD_FRAG,
        transparent: true,
        side: THREE.FrontSide,
        depthWrite: true,
      });

    const planeGeo = new THREE.PlaneGeometry(cw, ch, 1, 1);
    const frontMat = mkFaceMat(frontTex);
    const backMat = mkFaceMat(backTex);

    const frontMesh = new THREE.Mesh(planeGeo, frontMat);
    frontMesh.position.z = thickness * 0.5;
    frontMesh.name = "flip_front";

    const backMesh = new THREE.Mesh(planeGeo, backMat);
    backMesh.position.z = -thickness * 0.5;
    backMesh.rotation.y = Math.PI;
    backMesh.name = "flip_back";

    const coreGeo = new THREE.BoxGeometry(cw * 0.985, ch * 0.985, thickness * 0.85);
    const coreMat = new THREE.MeshStandardMaterial({
      color: new THREE.Color(o.edgeColor || getActiveTheme().bg_2 || "#1a1f2e"),
      roughness: 0.35,
      metalness: 0.55,
    });
    const coreMesh = new THREE.Mesh(coreGeo, coreMat);
    coreMesh.name = "flip_core";

    group.add(coreMesh, frontMesh, backMesh);
    group.userData.frontMesh = frontMesh;
    group.userData.backMesh = backMesh;
    group.userData.frontTexture = frontTex;
    group.userData.backTexture = backTex;
    group.userData.frontMat = frontMat;
    group.userData.backMat = backMat;
    group.userData.thickness = thickness;

    /**
     * S-curve 3D flip around Y axis (0 -> PI), swapping faces cleanly at 90 deg midpoint.
     * Returns { progress, angleRad, showingBack }.
     */
    group.flipAt = function (t, t0, ms) {
      const durSec = Math.max(0.05, (Number(ms != null ? ms : 400) / 1000) * (getActiveTheme().motion.dur_scale || 1.0));
      const u = clamp01((t - Number(t0 || 0)) / durSec);
      const sCurve = 0.5 - 0.5 * Math.cos(Math.PI * u);
      const angle = Math.PI * sCurve;
      group.rotation.y = angle;
      return { progress: sCurve, angleRad: angle, showingBack: angle >= Math.PI * 0.5 };
    };

    return group;
  }

  /**
   * Per-glyph / per-token 3D kinetic typography driven by analytical staggerSpring().
   */
  function createKineticText(text, opts) {
    const o = opts || {};
    const th = getActiveTheme();
    const accentColor = o.accent || th.accent || "#d6c2ff";
    const inkColor = o.color || th.ink || "#f8f7fc";
    const staggerSec = (Number(o.stagger_ms != null ? o.stagger_ms : th.motion.stagger_ms || 70)) / 1000;
    const springCfg = o.spring || { stiffness: 260, damping: 14, mass: 0.8 };
    const startAt = Number(o.start_at != null ? o.start_at : 0);
    const glyphSize = Number(o.size || 0.72);
    const accentSet = new Set(Array.isArray(o.accent_words) ? o.accent_words.map(String) : []);

    let tokens;
    if (Array.isArray(o.tokens) && o.tokens.length) {
      tokens = o.tokens.map((tk, i) => ({
        text: String(tk.text || ""),
        at: tk.at != null ? Number(tk.at) : startAt + i * staggerSec,
        accent: Boolean(tk.accent),
      }));
    } else {
      const chars = Array.from(String(text || ""));
      tokens = chars.map((ch, i) => ({
        text: ch,
        at: startAt + i * staggerSec,
        accent: accentSet.has(ch),
      }));
    }

    const group = new THREE.Group();
    const items = [];
    let cursorX = 0;

    tokens.forEach((tk, idx) => {
      const chStr = tk.text || " ";
      const cw = Math.max(128, chStr.length * 104 + 48);
      const ch = 180;
      const c = _makeCanvas(cw, ch);
      const g = c.getContext("2d");
      g.clearRect(0, 0, cw, ch);
      g.fillStyle = tk.accent ? accentColor : inkColor;
      g.font = `900 116px "PingFang SC", "Microsoft YaHei", "Inter", sans-serif`;
      g.textAlign = "center";
      g.textBaseline = "middle";
      g.fillText(chStr, cw * 0.5, ch * 0.52);

      const tex = new THREE.CanvasTexture(c);
      tex.colorSpace = THREE.SRGBColorSpace;
      tex.needsUpdate = true;

      const worldW = glyphSize * (cw / ch);
      const mesh = new THREE.Mesh(
        new THREE.PlaneGeometry(worldW, glyphSize),
        new THREE.MeshBasicMaterial({ map: tex, transparent: true, opacity: 1, depthWrite: false })
      );
      const baseX = cursorX + worldW * 0.5;
      cursorX += worldW * 0.94;
      mesh.position.set(baseX, 0, 0);
      group.add(mesh);
      items.push({ mesh, baseX, at: tk.at, idx });
    });

    // Center horizontally around x = 0
    const halfW = cursorX * 0.5;
    items.forEach((it) => {
      it.baseX -= halfW;
      it.mesh.position.x = it.baseX;
    });

    group.userData.tokens = items;
    group.updateAt = function (t) {
      items.forEach((it) => {
        const dt = t - it.at;
        if (dt <= 0) {
          it.mesh.visible = false;
          return;
        }
        it.mesh.visible = true;
        const sp = staggerSpring(t, it.at, 0, 0, springCfg);
        const drop = (1 - sp) * 1.15;
        const sc = lerp(1.26, 1.0, clamp01(dt / 0.14));
        it.mesh.position.set(it.baseX, drop, 0);
        it.mesh.scale.setScalar(sc);
        it.mesh.material.opacity = clamp01(dt / 0.05);
      });
    };

    return group;
  }

  /**
   * Framed 3D media/video card with deterministic framecache frame stepping + outer DOM HUD.
   */
  function createFramedMediaCard(opts) {
    const o = opts || {};
    const th = getActiveTheme();
    const frameStyle = String(o.frame || "monitor").toLowerCase();
    const cw = Number(o.width || 4.8);
    const ch = Number(o.height || 2.7);
    const pad = frameStyle === "polaroid" ? 0.22 : (frameStyle === "glass" ? 0.14 : 0.16);
    const botExtra = frameStyle === "polaroid" ? 0.45 : 0.0;

    const group = new THREE.Group();

    // Frame bezel backing
    const bezelGeo = new THREE.BoxGeometry(cw + pad * 2, ch + pad * 2 + botExtra, 0.08);
    const bezelMat = new THREE.MeshStandardMaterial({
      color: new THREE.Color(frameStyle === "polaroid" ? "#f8f7f4" : (th.card && th.card.startsWith("#") ? th.card : th.bg_2 || "#1a1d28")),
      roughness: frameStyle === "glass" ? 0.12 : 0.42,
      metalness: frameStyle === "monitor" ? 0.45 : 0.08,
      transparent: frameStyle === "glass",
      opacity: frameStyle === "glass" ? 0.78 : 1.0,
    });
    const bezel = new THREE.Mesh(bezelGeo, bezelMat);
    bezel.position.set(0, -botExtra * 0.5, -0.05);
    group.add(bezel);

    // Media surface texture (static texture or frame-locked image sequence)
    const frames = Array.isArray(o.frames) ? o.frames : null;
    const videoSrc = o.video || null;
    const mediaCanvas = _makeCanvas(960, 540);
    const mediaCtx = mediaCanvas.getContext("2d");
    mediaCtx.fillStyle = th.bg_2 || "#11131a";
    mediaCtx.fillRect(0, 0, 960, 540);
    const activeTex = o.texture || new THREE.CanvasTexture(mediaCanvas);
    activeTex.colorSpace = THREE.SRGBColorSpace;

    const mediaMesh = new THREE.Mesh(
      new THREE.PlaneGeometry(cw, ch),
      new THREE.MeshBasicMaterial({ map: activeTex, side: THREE.DoubleSide })
    );
    mediaMesh.position.set(0, 0, 0.01);
    group.add(mediaMesh);

    const frameImgCache = new Map();
    function setFrameTime(localSec) {
      let uri = "";
      if (frames && frames.length) {
        const fps = Math.max(1, Number(o.fps) || 30);
        const idx = Math.floor(Math.max(0, Number(localSec) || 0) * fps) % frames.length;
        uri = frames[idx];
      } else if (videoSrc) {
        uri = videoFrameSrc(videoSrc, localSec);
      }
      if (!uri) return;
      let im = frameImgCache.get(uri);
      if (!im) {
        im = new Image();
        im.onload = () => {
          mediaCtx.fillStyle = th.bg_2 || "#11131a";
          mediaCtx.fillRect(0, 0, mediaCanvas.width, mediaCanvas.height);
          const scale = Math.min(mediaCanvas.width / im.naturalWidth, mediaCanvas.height / im.naturalHeight);
          const dw = im.naturalWidth * scale;
          const dh = im.naturalHeight * scale;
          mediaCtx.drawImage(im, (mediaCanvas.width - dw) * 0.5, (mediaCanvas.height - dh) * 0.5, dw, dh);
          activeTex.needsUpdate = true;
        };
        im.src = uri;
        frameImgCache.set(uri, im);
      } else if (im.complete && im.naturalWidth > 0) {
        mediaCtx.fillStyle = th.bg_2 || "#11131a";
        mediaCtx.fillRect(0, 0, mediaCanvas.width, mediaCanvas.height);
        const scale = Math.min(mediaCanvas.width / im.naturalWidth, mediaCanvas.height / im.naturalHeight);
        const dw = im.naturalWidth * scale;
        const dh = im.naturalHeight * scale;
        mediaCtx.drawImage(im, (mediaCanvas.width - dw) * 0.5, (mediaCanvas.height - dh) * 0.5, dw, dh);
        activeTex.needsUpdate = true;
      }
    }

    // Optional outer HUD typography panel mounted into DOM fg layer
    let hudEl = null;
    if (o.hud && o.hudContainer) {
      hudEl = document.createElement("div");
      hudEl.className = "vibe-framed-hud";
      hudEl.style.cssText =
        `position:absolute;right:5%;top:22%;width:34%;padding:28px 32px;border-radius:${th.radius.card || 16}px;` +
        `background:${th.card || "rgba(24,23,32,0.86)"};border:1px solid ${th.rim || "rgba(255,255,255,0.16)"};` +
        `color:${th.ink || "#f8f7fc"};display:flex;flex-direction:column;gap:14px;box-shadow:${th.shadow || "0 24px 64px rgba(0,0,0,0.45)"};`;
      if (o.hud.title) {
        const hTitle = document.createElement("div");
        hTitle.style.cssText = "font-size:38px;font-weight:900;line-height:1.18;";
        hTitle.textContent = String(o.hud.title);
        hudEl.appendChild(hTitle);
      }
      if (o.hud.kpi) {
        const kEl = document.createElement("div");
        kEl.style.cssText = `font-size:56px;font-weight:900;color:${th.accent || "#d6c2ff"};line-height:1.05;`;
        kEl.textContent = String(o.hud.kpi);
        hudEl.appendChild(kEl);
      }
      if (Array.isArray(o.hud.chips) && o.hud.chips.length) {
        const cRow = document.createElement("div");
        cRow.style.cssText = "display:flex;flex-wrap:wrap;gap:8px;";
        o.hud.chips.forEach((chTxt) => {
          const sp = document.createElement("span");
          sp.style.cssText =
            `padding:6px 14px;border-radius:999px;background:${th.accent_tint || "rgba(214,194,255,0.15)"};color:${th.accent || "#d6c2ff"};font-size:18px;font-weight:700;`;
          sp.textContent = String(chTxt);
          cRow.appendChild(sp);
        });
        hudEl.appendChild(cRow);
      }
      o.hudContainer.appendChild(hudEl);
    }

    group.userData.mediaMesh = mediaMesh;
    group.userData.bezelMesh = bezel;
    group.userData.hudEl = hudEl;
    group.setFrameTime = setFrameTime;
    return group;
  }

  /**
   * 3D Node Constellation / Timeline Graph with progressive edge growth & HUD projection.
   */
  function createNodeGraph(nodes, edges, opts) {
    const o = opts || {};
    const th = getActiveTheme();
    const accentHex = o.accent || th.accent || "#d6c2ff";
    const group = new THREE.Group();

    const nodeMap = {};
    const nodeObjs = [];
    const listNodes = Array.isArray(nodes) ? nodes : [];
    const listEdges = Array.isArray(edges) ? edges : [];

    listNodes.forEach((n, idx) => {
      const pos = new THREE.Vector3(
        n.x != null ? Number(n.x) : (idx - (listNodes.length - 1) * 0.5) * 1.8,
        n.y != null ? Number(n.y) : Math.sin(idx * 1.1) * 0.9,
        n.z != null ? Number(n.z) : 0
      );
      const geo = new THREE.SphereGeometry(Number(n.radius || 0.22), 24, 24);
      const mat = new THREE.MeshStandardMaterial({
        color: new THREE.Color(n.accent ? accentHex : (th.ink || "#f8f7fc")),
        emissive: new THREE.Color(accentHex),
        emissiveIntensity: n.accent ? 0.45 : 0.16,
        roughness: 0.25,
        metalness: 0.35,
      });
      const mesh = new THREE.Mesh(geo, mat);
      mesh.position.copy(pos);
      group.add(mesh);
      const rec = { id: n.id || String(idx), data: n, pos, mesh, at: Number(n.at || 0) };
      nodeMap[rec.id] = rec;
      nodeObjs.push(rec);
    });

    const edgeObjs = [];
    listEdges.forEach((e) => {
      const a = nodeMap[e.from];
      const b = nodeMap[e.to];
      if (!a || !b) return;
      const pts = [a.pos.clone(), b.pos.clone()];
      const geo = new THREE.BufferGeometry().setFromPoints(pts);
      const mat = new THREE.LineBasicMaterial({
        color: new THREE.Color(accentHex),
        transparent: true,
        opacity: 0.85,
      });
      const line = new THREE.Line(geo, mat);
      group.add(line);
      edgeObjs.push({ from: a, to: b, line, geo, at: Number(e.at || 0), drawMs: Number(e.draw_ms || 600) });
    });

    function updateAt(t, drawProgress) {
      nodeObjs.forEach((nd) => {
        const p = drawProgress != null ? clamp01(drawProgress) : clamp01((t - nd.at) / 0.32);
        nd.mesh.visible = p > 0.01;
        nd.mesh.scale.setScalar(Math.max(0.01, easeOutBack(p)));
      });
      edgeObjs.forEach((ed) => {
        const p = drawProgress != null ? clamp01(drawProgress) : clamp01((t - ed.at) / (ed.drawMs / 1000));
        ed.line.visible = p > 0.01;
        const curEnd = ed.from.pos.clone().lerp(ed.to.pos, p);
        ed.geo.setFromPoints([ed.from.pos, curEnd]);
        ed.geo.attributes.position.needsUpdate = true;
      });
    }

    function projectLabels(camera, hudContainer) {
      if (!camera || !hudContainer) return;
      const vp = getViewport();
      const projVec = new THREE.Vector3();
      hudContainer.innerHTML = "";
      nodeObjs.forEach((nd) => {
        if (!nd.mesh.visible || !nd.data.label) return;
        projVec.copy(nd.pos).project(camera);
        const sx = (projVec.x * 0.5 + 0.5) * vp.w;
        const sy = (-projVec.y * 0.5 + 0.5) * vp.h;
        const tag = document.createElement("div");
        tag.style.cssText =
          `position:absolute;left:${sx.toFixed(1)}px;top:${(sy - 36).toFixed(1)}px;transform:translate(-50%,-100%);` +
          `padding:6px 14px;border-radius:999px;background:${th.card || "rgba(24,23,32,0.88)"};` +
          `border:1px solid ${th.rim || "rgba(255,255,255,0.18)"};color:${th.ink || "#f8f7fc"};font-size:20px;font-weight:700;white-space:nowrap;`;
        tag.textContent = String(nd.data.label);
        hudContainer.appendChild(tag);
      });
    }

    if (o.drawProgress != null) updateAt(0, o.drawProgress);
    group.userData.nodes = nodeObjs;
    group.userData.edges = edgeObjs;
    group.updateAt = updateAt;
    group.projectLabels = projectLabels;
    return group;
  }

  // ---------------------------------------------------------------------------
  // 5. Film Registration Contract
  // ---------------------------------------------------------------------------
  let _activeFilm = null;
  function defineFilm(spec) {
    _activeFilm = spec;
    if (typeof global.__onVibeFilmRegistered === "function") {
      global.__onVibeFilmRegistered(spec);
    }
  }

  const _api = {
    get W() { return getViewport().w; },
    get H() { return getViewport().h; },
    setViewport,
    getViewport,
    TOKENS,
    applyTheme,
    getActiveTheme,
    videoFrameSrc,
    clamp,
    clamp01,
    lerp,
    smoothstep,
    remap,
    easeOutExpo,
    easeInExpo,
    easeInOutCubic,
    easeOutCubic,
    easeOutBack,
    easeInBack,
    spring,
    staggerSpring,
    samplePath,
    createLiquidCardTexture,
    createGlassCardMesh,
    createPhotoCardMesh,
    createFlipCardMesh,
    createKineticText,
    createFramedMediaCard,
    createNodeGraph,
    createAnimePuppet,
    createPrismBarMesh,
    createStudio3D,
    CAMERA_MOVES,
    LIGHTING_PRESETS,
    applyCameraMove,
    applyLightingPreset,
    defineFilm,
    getFilm: () => _activeFilm,
  };

  global.VibeKit = _api;
})(window);
