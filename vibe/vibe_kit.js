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

  // 极简中性默认色板（已彻底拆除固定模板皮肤，由 AI 在每个项目 film.js 中按文案与素材自由定制色彩/材质/光影）
  const NEUTRAL_PALETTE = {
    light: {
      bg: '#FAFAFA', bg_2: '#F1F1F3', ink: '#121215', muted: '#64646D',
      card: '#FFFFFF', rim: 'rgba(18, 18, 21, 0.12)',
      accent: '#18181B', accent_2: '#3F3F46', accent_tint: 'rgba(24, 24, 27, 0.08)',
      neg: '#DC2626', shadow: '0 24px 60px rgba(0, 0, 0, 0.10)', scrim_rgb: '250, 250, 250'
    },
    dark: {
      bg: '#09090B', bg_2: '#050507', ink: '#F8FAFC', muted: '#A1A1AA',
      card: 'rgba(24, 24, 27, 0.86)', rim: 'rgba(255, 255, 255, 0.16)',
      accent: '#F4F4F5', accent_2: '#D4D4D8', accent_tint: 'rgba(255, 255, 255, 0.12)',
      neg: '#F87171', shadow: '0 32px 84px rgba(0, 0, 0, 0.58)', scrim_rgb: '9, 9, 11'
    }
  };
  const TOKENS = {};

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

    // -------------------------------------------------------------------------
    // Cinema Optical Pipeline (Lazy-initialized on demand: HDR + DepthTexture +
    // Vogel-Spiral Optical Bokeh DOF + Soft Halation Bloom + N-Tap Ping-Pong
    // Physical Shutter Motion Blur + ACES Filmic + Linear->sRGB)
    // -------------------------------------------------------------------------
    let _opt = null;
    const _optDefaults = {
      aperture: 2.2,
      maxBlur: 18.0,
      bloom: 0.22,
      exposure: 1.04,
      vignette: 0.055,
      dofSamples: 24,
      focusDist: 6.0,
    };

    function _ensureOptical() {
      if (_opt) return _opt;
      const depthTex = new THREE.DepthTexture(width, height);
      depthTex.type = THREE.UnsignedIntType;
      const rtScene = new THREE.WebGLRenderTarget(width, height, {
        minFilter: THREE.LinearFilter,
        magFilter: THREE.LinearFilter,
        format: THREE.RGBAFormat,
        type: THREE.HalfFloatType,
        depthBuffer: true,
        depthTexture: depthTex,
      });
      const mkHdrRt = () =>
        new THREE.WebGLRenderTarget(width, height, {
          minFilter: THREE.LinearFilter,
          magFilter: THREE.LinearFilter,
          format: THREE.RGBAFormat,
          type: THREE.HalfFloatType,
          depthBuffer: false,
        });
      const rtDof = mkHdrRt();
      const rtAccA = mkHdrRt();
      const rtAccB = mkHdrRt();

      const quadGeo = new THREE.PlaneGeometry(2, 2);
      const quadCam = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);
      const quadVert = `varying vec2 vUv; void main(){ vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }`;

      const dofMat = new THREE.ShaderMaterial({
        uniforms: {
          uColor: { value: rtScene.texture },
          uDepth: { value: depthTex },
          uTexel: { value: new THREE.Vector2(1 / width, 1 / height) },
          uNear: { value: camera.near },
          uFar: { value: camera.far },
          uFocusDist: { value: 6.0 },
          uAperture: { value: 2.2 },
          uMaxBlur: { value: 18.0 },
          uBloom: { value: 0.22 },
          uSamples: { value: 24 },
          uApplyGrade: { value: 0 },
          uExposure: { value: 1.04 },
          uVignette: { value: 0.055 },
        },
        vertexShader: quadVert,
        fragmentShader: /* glsl */ `
          uniform sampler2D uColor;
          uniform sampler2D uDepth;
          uniform vec2 uTexel;
          uniform float uNear;
          uniform float uFar;
          uniform float uFocusDist;
          uniform float uAperture;
          uniform float uMaxBlur;
          uniform float uBloom;
          uniform int uSamples;
          uniform int uApplyGrade;
          uniform float uExposure;
          uniform float uVignette;
          varying vec2 vUv;

          float linearizeDepth(float d) {
            float z = d * 2.0 - 1.0;
            return (2.0 * uNear * uFar) / (uFar + uNear - z * (uFar - uNear));
          }

          float getCoC(vec2 uv) {
            float depth = linearizeDepth(texture2D(uDepth, uv).r);
            float diff = abs(depth - uFocusDist);
            float coc = clamp((diff / max(depth, 0.25)) * uAperture, 0.0, 1.0);
            return smoothstep(0.025, 1.0, coc) * uMaxBlur;
          }

          vec3 acesFilm(vec3 x) {
            const float a = 2.51;
            const float b = 0.03;
            const float c = 2.43;
            const float d = 0.59;
            const float e = 0.14;
            return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
          }

          vec3 linearToSrgb(vec3 c) {
            return mix(c * 12.92, 1.055 * pow(max(c, vec3(0.0)), vec3(1.0 / 2.4)) - 0.055, step(vec3(0.0031308), c));
          }

          void main() {
            vec3 centerCol = texture2D(uColor, vUv).rgb;
            float centerDepth = linearizeDepth(texture2D(uDepth, vUv).r);
            float centerCoC = getCoC(vUv);

            const float GOLDEN_ANGLE = 2.39996323;
            vec3 acc = centerCol;
            float totalW = 1.0;
            vec3 bloomAcc = vec3(0.0);

            int maxS = uSamples;
            for (int i = 1; i < 32; i++) {
              if (i >= maxS) break;
              float fi = float(i) / float(maxS);
              float r = sqrt(fi);
              float theta = float(i) * GOLDEN_ANGLE;
              vec2 dir = vec2(cos(theta), sin(theta));

              if (centerCoC > 0.15) {
                vec2 off = dir * r * centerCoC * uTexel;
                vec2 suv = clamp(vUv + off, vec2(0.001), vec2(0.999));
                vec3 sCol = texture2D(uColor, suv).rgb;
                float sDepth = linearizeDepth(texture2D(uDepth, suv).r);
                float sCoC = getCoC(suv);
                float w = 1.0;
                if (sDepth > centerDepth + 0.14) {
                  w = clamp(sCoC / max(centerCoC, 0.001), 0.15, 1.0);
                }
                acc += sCol * w;
                totalW += w;
              }

              if (uBloom > 0.001) {
                vec2 bUv = clamp(vUv + dir * r * 20.0 * uTexel, vec2(0.001), vec2(0.999));
                vec3 bCol = texture2D(uColor, bUv).rgb;
                float bLum = dot(bCol, vec3(0.2126, 0.7152, 0.0722));
                bloomAcc += max(bCol - vec3(0.95), vec3(0.0)) * smoothstep(0.90, 1.45, bLum);
              }
            }

            vec3 hdr = acc / totalW;
            if (uBloom > 0.001) {
              hdr += (bloomAcc / float(maxS)) * uBloom;
            }
            if (uApplyGrade == 1) {
              vec3 mapped = acesFilm(hdr * uExposure);
              float vig = 1.0 - dot((vUv - 0.5) * 1.05, (vUv - 0.5) * 1.05) * uVignette;
              gl_FragColor = vec4(linearToSrgb(mapped * vig), 1.0);
            } else {
              gl_FragColor = vec4(hdr, 1.0);
            }
          }
        `,
        depthTest: false,
        depthWrite: false,
      });
      const dofScene = new THREE.Scene();
      dofScene.add(new THREE.Mesh(quadGeo, dofMat));

      const addMat = new THREE.ShaderMaterial({
        uniforms: {
          uPrev: { value: rtAccA.texture },
          uCur: { value: rtDof.texture },
          uWeight: { value: 1.0 },
          uFirst: { value: 1 },
        },
        vertexShader: quadVert,
        fragmentShader: /* glsl */ `
          uniform sampler2D uPrev;
          uniform sampler2D uCur;
          uniform float uWeight;
          uniform int uFirst;
          varying vec2 vUv;
          void main() {
            vec3 cur = texture2D(uCur, vUv).rgb * uWeight;
            if (uFirst == 1) {
              gl_FragColor = vec4(cur, 1.0);
            } else {
              gl_FragColor = vec4(texture2D(uPrev, vUv).rgb + cur, 1.0);
            }
          }
        `,
        depthTest: false,
        depthWrite: false,
      });
      const addScene = new THREE.Scene();
      addScene.add(new THREE.Mesh(quadGeo, addMat));

      const gradeMat = new THREE.ShaderMaterial({
        uniforms: {
          uHdr: { value: rtAccA.texture },
          uExposure: { value: 1.04 },
          uVignette: { value: 0.055 },
        },
        vertexShader: quadVert,
        fragmentShader: /* glsl */ `
          uniform sampler2D uHdr;
          uniform float uExposure;
          uniform float uVignette;
          varying vec2 vUv;
          vec3 acesFilm(vec3 x) {
            const float a = 2.51;
            const float b = 0.03;
            const float c = 2.43;
            const float d = 0.59;
            const float e = 0.14;
            return clamp((x * (a * x + b)) / (x * (c * x + d) + e), 0.0, 1.0);
          }
          vec3 linearToSrgb(vec3 c) {
            return mix(c * 12.92, 1.055 * pow(max(c, vec3(0.0)), vec3(1.0 / 2.4)) - 0.055, step(vec3(0.0031308), c));
          }
          void main() {
            vec3 hdr = texture2D(uHdr, vUv).rgb * uExposure;
            vec3 mapped = acesFilm(hdr);
            float vig = 1.0 - dot((vUv - 0.5) * 1.05, (vUv - 0.5) * 1.05) * uVignette;
            gl_FragColor = vec4(linearToSrgb(mapped * vig), 1.0);
          }
        `,
        depthTest: false,
        depthWrite: false,
      });
      const gradeScene = new THREE.Scene();
      gradeScene.add(new THREE.Mesh(quadGeo, gradeMat));

      _opt = { rtScene, rtDof, rtAccA, rtAccB, dofMat, dofScene, addMat, addScene, gradeMat, gradeScene, quadCam };
      return _opt;
    }

    function configureOptical(cfg) {
      if (cfg && typeof cfg === "object") Object.assign(_optDefaults, cfg);
      return _ensureOptical();
    }

    function setShadowCenter(x, y, z, span) {
      const s = span != null ? Number(span) : 7.0;
      key.target.position.set(x, y, z);
      key.target.updateMatrixWorld();
      const off = key.userData.shadowOffset || [-3.8, 8.8, 4.6];
      key.position.set(x + off[0], y + off[1], z + off[2]);
      if (key.shadow && key.shadow.camera) {
        key.shadow.camera.left = -s;
        key.shadow.camera.right = s;
        key.shadow.camera.top = s;
        key.shadow.camera.bottom = -s;
        key.shadow.camera.updateProjectionMatrix();
      }
    }

    function renderPass(t, pass, updateFn, opts2) {
      const ro = opts2 || {};
      const shutter = ro.shutter || 0;
      const zSplit = ro.presenterZ != null ? ro.presenterZ : 0.0;
      const useOptical = Boolean(ro.optical || (_opt && ro.optical !== false));

      if (useOptical && pass === "all") {
        const op = _ensureOptical();
        const oCfg = Object.assign({}, _optDefaults, typeof ro.optical === "object" ? ro.optical : {});
        const nSamples = shutter > 0.0005 ? clamp(Math.round(ro.shutterSamples || 8), 2, 16) : 1;
        const prevTM = renderer.toneMapping;
        renderer.toneMapping = THREE.NoToneMapping;

        const applyDofUniforms = (subRes, isFinalSingle) => {
          const sr = subRes && typeof subRes === "object" ? subRes : {};
          let fDist = sr.focusDist != null ? sr.focusDist : oCfg.focusDist;
          if (sr.focusTarget && typeof sr.focusTarget.distanceTo === "function") {
            fDist = camera.position.distanceTo(sr.focusTarget);
          } else if (Array.isArray(sr.focusTarget) && sr.focusTarget.length >= 3) {
            fDist = camera.position.distanceTo(new THREE.Vector3(sr.focusTarget[0], sr.focusTarget[1], sr.focusTarget[2]));
          }
          op.dofMat.uniforms.uNear.value = camera.near;
          op.dofMat.uniforms.uFar.value = camera.far;
          op.dofMat.uniforms.uFocusDist.value = Math.max(0.25, Number(fDist) || 6.0);
          op.dofMat.uniforms.uAperture.value = sr.aperture != null ? sr.aperture : oCfg.aperture;
          op.dofMat.uniforms.uMaxBlur.value = sr.maxBlur != null ? sr.maxBlur : oCfg.maxBlur;
          op.dofMat.uniforms.uBloom.value = sr.bloom != null ? sr.bloom : oCfg.bloom;
          op.dofMat.uniforms.uSamples.value = nSamples > 1 ? Math.min(20, oCfg.dofSamples || 20) : (oCfg.dofSamples || 28);
          op.dofMat.uniforms.uApplyGrade.value = isFinalSingle ? 1 : 0;
          op.dofMat.uniforms.uExposure.value = sr.exposure != null ? sr.exposure : oCfg.exposure;
          op.dofMat.uniforms.uVignette.value = sr.vignette != null ? sr.vignette : oCfg.vignette;
        };

        if (nSamples === 1) {
          const subRes = updateFn(t, pass);
          applyDofUniforms(subRes, true);
          renderer.setRenderTarget(op.rtScene);
          renderer.clear();
          renderer.render(scene, camera);
          renderer.setRenderTarget(null);
          renderer.clear();
          renderer.render(op.dofScene, op.quadCam);
        } else {
          let readRt = op.rtAccA;
          let writeRt = op.rtAccB;
          const weight = 1.0 / nSamples;
          let lastExposure = oCfg.exposure;
          let lastVignette = oCfg.vignette;
          for (let i = 0; i < nSamples; i++) {
            const frac = (i + 0.5) / nSamples - 0.5;
            const tSub = Math.max(0, t + frac * shutter);
            const subRes = updateFn(tSub, pass);
            if (subRes && subRes.exposure != null) lastExposure = subRes.exposure;
            if (subRes && subRes.vignette != null) lastVignette = subRes.vignette;
            applyDofUniforms(subRes, false);

            renderer.setRenderTarget(op.rtScene);
            renderer.clear();
            renderer.render(scene, camera);

            renderer.setRenderTarget(op.rtDof);
            renderer.clear();
            renderer.render(op.dofScene, op.quadCam);

            op.addMat.uniforms.uPrev.value = readRt.texture;
            op.addMat.uniforms.uCur.value = op.rtDof.texture;
            op.addMat.uniforms.uWeight.value = weight;
            op.addMat.uniforms.uFirst.value = i === 0 ? 1 : 0;
            renderer.setRenderTarget(writeRt);
            renderer.clear();
            renderer.render(op.addScene, op.quadCam);

            const tmp = readRt;
            readRt = writeRt;
            writeRt = tmp;
          }
          // Restore exact center pose at t for DOM sync
          updateFn(t, pass);
          op.gradeMat.uniforms.uHdr.value = readRt.texture;
          op.gradeMat.uniforms.uExposure.value = lastExposure;
          op.gradeMat.uniforms.uVignette.value = lastVignette;
          renderer.setRenderTarget(null);
          renderer.clear();
          renderer.render(op.gradeScene, op.quadCam);
        }
        renderer.toneMapping = prevTM;
        return;
      }

      if (shutter <= 0.0005) {
        updateFn(t, pass);
        const saved = applyPassMask(pass, zSplit);
        renderer.setRenderTarget(null);
        renderer.clear();
        renderer.render(scene, camera);
        restoreMask(saved);
        return;
      }

      // 4-tap transparent RGBA temporal shutter accumulation (AR sandwich safe)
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

    const studioObj = {
      renderer,
      scene,
      camera,
      lights: { hemi, key, rim },
      renderPass,
      screenToWorld,
      configureOptical,
      setShadowCenter,
    };
    if (o.shadows) enableStudioShadows(studioObj, typeof o.shadows === "object" ? o.shadows : {});
    if (o.envMap) scene.environment = createStudioEnvMap(renderer, o.envMap);
    if (o.optical) configureOptical(typeof o.optical === "object" ? o.optical : {});
    return studioObj;
  }

  // ---------------------------------------------------------------------------
  // 4.2 Cinema Micro-3D Studio IBL, Soft Shadows, Beveled UI Geo & Physics Rigs
  // ---------------------------------------------------------------------------
  function createStudioEnvMap(renderer, presetOrOpts) {
    const pName = typeof presetOrOpts === "string" ? presetOrOpts : (presetOrOpts && presetOrOpts.preset) || "apple_softbox";
    const o = typeof presetOrOpts === "object" && presetOrOpts ? presetOrOpts : {};
    const presets = {
      apple_softbox: { bg: 0x8a95a8, top: 0xe6eefc, left: 0x9ec0f2, right: 0xd9a88e, floor: 0xba8b73, sigma: 0.04 },
      warm_editorial: { bg: 0x8d8277, top: 0xf7eee2, left: 0xdccab6, right: 0xcca88c, floor: 0x9d7f66, sigma: 0.045 },
      obsidian_studio: { bg: 0x111827, top: 0x94a3b8, left: 0x3b82f6, right: 0x8b5cf6, floor: 0x0f172a, sigma: 0.04 },
      neon_gallery: { bg: 0x0b0f1e, top: 0x67e8f9, left: 0x818cf8, right: 0xf472b6, floor: 0x111827, sigma: 0.035 },
    };
    const spec = Object.assign({}, presets[pName] || presets.apple_softbox, o);
    const pmrem = new THREE.PMREMGenerator(renderer);
    pmrem.compileEquirectangularShader();
    const envScene = new THREE.Scene();
    envScene.background = new THREE.Color(spec.bg);

    const addCard = (w, h, col, pos, rot) => {
      const m = new THREE.Mesh(
        new THREE.PlaneGeometry(w, h),
        new THREE.MeshBasicMaterial({ color: col, side: THREE.DoubleSide })
      );
      m.position.set(pos[0], pos[1], pos[2]);
      m.rotation.set(rot[0], rot[1], rot[2]);
      envScene.add(m);
    };
    addCard(14, 9, spec.top, [-2, 9, 3], [Math.PI / 2, 0, 0]);
    addCard(10, 8, spec.left, [-11, 3.5, 0], [0, Math.PI / 2, 0]);
    addCard(10, 8, spec.right, [11, 2.5, 1], [0, -Math.PI / 2, 0]);
    addCard(24, 24, spec.floor, [0, -6, 0], [-Math.PI / 2, 0, 0]);

    const envTex = pmrem.fromScene(envScene, spec.sigma || 0.04).texture;
    pmrem.dispose();
    return envTex;
  }

  function enableStudioShadows(studio, opts) {
    if (!studio || !studio.renderer || !studio.lights || !studio.lights.key) return studio;
    const o = opts || {};
    const ren = studio.renderer;
    const key = studio.lights.key;
    ren.shadowMap.enabled = true;
    ren.shadowMap.type = THREE.PCFSoftShadowMap;
    key.castShadow = true;
    const mapSize = Number(o.mapSize || 2048);
    key.shadow.mapSize.set(mapSize, mapSize);
    key.shadow.camera.near = Number(o.near || 1.0);
    key.shadow.camera.far = Number(o.far || 32.0);
    const span = Number(o.span || 7.0);
    key.shadow.camera.left = -span;
    key.shadow.camera.right = span;
    key.shadow.camera.top = span;
    key.shadow.camera.bottom = -span;
    key.shadow.bias = o.bias != null ? Number(o.bias) : -0.0004;
    key.shadow.normalBias = o.normalBias != null ? Number(o.normalBias) : 0.018;
    key.shadow.radius = o.radius != null ? Number(o.radius) : 4.2;
    key.userData.shadowOffset = o.offset || [-3.8, 8.8, 4.6];
    if (studio.scene && !key.target.parent) studio.scene.add(key.target);
    if (studio.setShadowCenter) studio.setShadowCenter(0, 0, 0, span);
    return studio;
  }

  // Industrial Beveled 3D UI & Micro-World Geometry Factory
  const Geo = (function () {
    function makeRoundedRectShape(w, h, r) {
      const s = new THREE.Shape();
      const x = -w / 2, y = -h / 2;
      const rr = Math.min(r, w * 0.49, h * 0.49);
      s.moveTo(x + rr, y);
      s.lineTo(x + w - rr, y);
      s.quadraticCurveTo(x + w, y, x + w, y + rr);
      s.lineTo(x + w, y + h - rr);
      s.quadraticCurveTo(x + w, y + h, x + w - rr, y + h);
      s.lineTo(x + rr, y + h);
      s.quadraticCurveTo(x, y + h, x, y + h - rr);
      s.lineTo(x, y + rr);
      s.quadraticCurveTo(x, y, x + rr, y);
      return s;
    }

    function makeBeveledSlabGeo(w, h, depth, radius, bevelSize, bevelThickness, curveSegs) {
      const bs = bevelSize != null ? bevelSize : 0.03;
      const bt = bevelThickness != null ? bevelThickness : bs;
      const shape = makeRoundedRectShape(
        Math.max(0.02, w - bs * 2),
        Math.max(0.02, h - bs * 2),
        Math.max(0.01, (radius != null ? radius : 0.16) - bs)
      );
      const geo = new THREE.ExtrudeGeometry(shape, {
        depth: Math.max(0.008, depth - bt * 2),
        bevelEnabled: true,
        bevelThickness: bt,
        bevelSize: bs,
        bevelSegments: 5,
        curveSegments: curveSegs || 18,
      });
      geo.rotateX(-Math.PI / 2);
      geo.computeBoundingBox();
      geo.translate(0, -geo.boundingBox.min.y, 0);
      return geo;
    }

    function makeRoundedCapGeo(w, h, r, curveSegs) {
      const shape = makeRoundedRectShape(w, h, r);
      const geo = new THREE.ShapeGeometry(shape, curveSegs || 16);
      const pos = geo.attributes.position;
      const uvs = new Float32Array(pos.count * 2);
      for (let i = 0; i < pos.count; i++) {
        uvs[i * 2] = pos.getX(i) / w + 0.5;
        uvs[i * 2 + 1] = pos.getY(i) / h + 0.5;
      }
      geo.setAttribute("uv", new THREE.BufferAttribute(uvs, 2));
      geo.rotateX(-Math.PI / 2);
      return geo;
    }

    function makeSparkleStarGeo(outerR, innerCtrl, depth, bevelSize, bevelThickness) {
      const R = outerR != null ? outerR : 0.40;
      const c = innerCtrl != null ? innerCtrl : R * 0.21;
      const s = new THREE.Shape();
      s.moveTo(0, R);
      s.quadraticCurveTo(c, c, R, 0);
      s.quadraticCurveTo(c, -c, 0, -R);
      s.quadraticCurveTo(-c, -c, -R, 0);
      s.quadraticCurveTo(-c, c, 0, R);
      const geo = new THREE.ExtrudeGeometry(s, {
        depth: depth != null ? depth : 0.14,
        bevelEnabled: true,
        bevelThickness: bevelThickness != null ? bevelThickness : 0.07,
        bevelSize: bevelSize != null ? bevelSize : 0.052,
        bevelSegments: 7,
        curveSegments: 24,
      });
      geo.center();
      return geo;
    }

    /**
     * Thick beveled porcelain macOS 3D window with 3D dome traffic lights, high-DPI
     * dynamic canvas surface, and macOS Genie pop-up / pinch-close helpers.
     */
    function createMacWindow3D(opts) {
      const o = opts || {};
      const w = Number(o.width || 4.8);
      const h = Number(o.height || 3.0);
      const depth = Number(o.depth || 0.09);
      const radius = Number(o.radius || 0.22);
      const cw = Number(o.canvasW || 1600);
      const ch = Number(o.canvasH || Math.round(cw * (h / w)));

      const group = new THREE.Group();
      const slabGeo = makeBeveledSlabGeo(w, h, depth, radius, 0.028, 0.028);
      const slabMat = new THREE.MeshPhysicalMaterial({
        color: o.bodyColor != null ? o.bodyColor : 0xfafaf8,
        roughness: 0.22,
        metalness: 0.0,
        clearcoat: 0.65,
        clearcoatRoughness: 0.16,
        envMapIntensity: 0.55,
      });
      const slab = new THREE.Mesh(slabGeo, slabMat);
      slab.castShadow = true;
      slab.receiveShadow = true;
      group.add(slab);

      const canvas = _makeCanvas(cw, ch);
      const g2d = canvas.getContext("2d");
      const tex = new THREE.CanvasTexture(canvas);
      tex.colorSpace = THREE.SRGBColorSpace;
      tex.anisotropy = 8;

      const capGeo = makeRoundedCapGeo(w - 0.06, h - 0.06, Math.max(0.05, radius - 0.03));
      const capMat = new THREE.MeshPhysicalMaterial({
        map: tex,
        roughness: 0.28,
        metalness: 0.0,
        clearcoat: 0.55,
        clearcoatRoughness: 0.20,
        envMapIntensity: 0.50,
      });
      const cap = new THREE.Mesh(capGeo, capMat);
      cap.position.y = depth + 0.002;
      cap.receiveShadow = true;
      group.add(cap);

      // True 3D glossy traffic light domes (Red / Yellow / Green)
      const dots = [];
      if (o.trafficLights !== false) {
        const dotR = Number(o.dotRadius || 0.072);
        const dotGeo = new THREE.SphereGeometry(dotR, 18, 14);
        dotGeo.scale(1.0, 0.48, 1.0);
        const dotCols = [0xff5f56, 0xffbd2e, 0x27c93f];
        const x0 = -w * 0.5 + 0.24;
        const z0 = -h * 0.5 + 0.19;
        dotCols.forEach((col, i) => {
          const dm = new THREE.MeshPhysicalMaterial({
            color: col,
            roughness: 0.14,
            metalness: 0.02,
            clearcoat: 1.0,
            clearcoatRoughness: 0.06,
            envMapIntensity: 0.85,
          });
          const dot = new THREE.Mesh(dotGeo, dm);
          dot.position.set(x0 + i * (dotR * 2.85), depth + dotR * 0.22, z0);
          dot.castShadow = true;
          group.add(dot);
          dots.push(dot);
        });
      }

      const restPos = new THREE.Vector3(
        o.x != null ? o.x : 0,
        o.y != null ? o.y : 0.01,
        o.z != null ? o.z : 0
      );
      group.position.copy(restPos);

      function setGenieState(openU, closeU, originVec) {
        const oU = clamp01(openU);
        const cU = clamp01(closeU);
        if (oU <= 0.002 || cU >= 0.998) {
          group.visible = false;
          return;
        }
        group.visible = true;
        const orig = originVec || new THREE.Vector3(restPos.x, 0.25, restPos.z + 2.5);
        if (cU > 0.001) {
          // Horizontal pinch-fold into Dock (matches macOS genie close!)
          const e = easeInExpo(cU);
          const pinchX = lerp(1.0, 0.06, clamp01(cU * 1.35));
          const shrinkZ = lerp(1.0, 0.18, e);
          group.scale.set(pinchX, lerp(1.0, 0.35, e), shrinkZ);
          group.position.lerpVectors(restPos, orig, e);
          group.rotation.y = Math.sin(cU * Math.PI) * 0.18;
        } else {
          const sp = oU < 1 ? easeOutBack(oU, 0.95) : 1.0;
          const posE = easeOutCubic(oU);
          group.scale.set(Math.max(0.02, sp), Math.max(0.05, lerp(0.25, 1.0, posE)), Math.max(0.02, sp));
          group.position.lerpVectors(orig, restPos, posE);
          group.rotation.y = 0;
        }
      }

      return {
        group,
        slab,
        cap,
        dots,
        canvas,
        ctx: g2d,
        tex,
        restPos,
        width: w,
        height: h,
        depth,
        redDotLocal: dots[0] ? dots[0].position.clone() : new THREE.Vector3(-w * 0.5 + 0.24, depth, -h * 0.5 + 0.19),
        setGenieState,
      };
    }

    /**
     * Thick glossy 3D pill button that physically depresses on character impact.
     */
    function createPillButton3D(opts) {
      const o = opts || {};
      const w = Number(o.width || 2.15);
      const h = Number(o.height || 0.62);
      const depth = Number(o.depth || 0.12);
      const group = new THREE.Group();

      const geo = makeBeveledSlabGeo(w, h, depth, h * 0.49, 0.032, 0.032, 22);
      const mat = new THREE.MeshPhysicalMaterial({
        color: o.color != null ? o.color : 0x1c75ff,
        emissive: o.emissive != null ? o.emissive : 0x0b3a99,
        emissiveIntensity: 0.12,
        roughness: 0.16,
        metalness: 0.02,
        clearcoat: 0.95,
        clearcoatRoughness: 0.08,
        envMapIntensity: 0.85,
      });
      const mesh = new THREE.Mesh(geo, mat);
      mesh.castShadow = true;
      mesh.receiveShadow = true;
      group.add(mesh);

      if (o.label) {
        const c = _makeCanvas(640, 200);
        const g = c.getContext("2d");
        g.clearRect(0, 0, 640, 200);
        g.fillStyle = o.textColor || "#ffffff";
        g.font = `600 ${o.fontSize || 74}px "SF Pro Display", "Inter", "Segoe UI", sans-serif`;
        g.textAlign = "center";
        g.textBaseline = "middle";
        g.fillText(String(o.label), 320, 104);
        const lTex = new THREE.CanvasTexture(c);
        lTex.colorSpace = THREE.SRGBColorSpace;
        lTex.anisotropy = 8;
        const lPlane = new THREE.Mesh(
          new THREE.PlaneGeometry(w * 0.86, h * 0.82),
          new THREE.MeshBasicMaterial({ map: lTex, transparent: true, depthWrite: false })
        );
        lPlane.rotation.x = -Math.PI / 2;
        lPlane.position.y = depth + 0.003;
        group.add(lPlane);
      }

      const baseY = Number(o.baseY || 0);
      group.position.y = baseY;
      function setPress(p) {
        const pr = clamp01(p);
        group.position.y = baseY - pr * (depth * 0.62);
        group.scale.set(1 + pr * 0.025, 1 - pr * 0.22, 1 + pr * 0.025);
        mat.emissiveIntensity = 0.12 + pr * 0.35;
      }

      return { group, mesh, mat, depth, setPress };
    }

    /**
     * Thick beveled 3D macOS notification toast card.
     */
    function createToast3D(opts) {
      const o = opts || {};
      const w = Number(o.width || 2.85);
      const h = Number(o.height || 0.78);
      const depth = Number(o.depth || 0.085);
      const group = new THREE.Group();

      const slab = new THREE.Mesh(
        makeBeveledSlabGeo(w, h, depth, 0.20, 0.026, 0.026),
        new THREE.MeshPhysicalMaterial({
          color: 0xfbfbfa,
          roughness: 0.22,
          clearcoat: 0.72,
          clearcoatRoughness: 0.15,
          envMapIntensity: 0.6,
        })
      );
      slab.castShadow = true;
      slab.receiveShadow = true;
      group.add(slab);

      const cw = 960, ch = Math.round(960 * (h / w));
      const c = _makeCanvas(cw, ch);
      const g = c.getContext("2d");
      g.fillStyle = "#fbfbfa";
      g.fillRect(0, 0, cw, ch);

      // Safari-like blue compass badge on left
      const icx = 128, icy = ch * 0.5, ir = 64;
      const ig = g.createLinearGradient(icx, icy - ir, icx, icy + ir);
      ig.addColorStop(0, "#43c5ff");
      ig.addColorStop(1, "#1a62e0");
      g.fillStyle = ig;
      g.beginPath(); g.arc(icx, icy, ir, 0, Math.PI * 2); g.fill();
      g.strokeStyle = "rgba(255,255,255,0.88)";
      g.lineWidth = 4;
      g.beginPath(); g.arc(icx, icy, ir - 8, 0, Math.PI * 2); g.stroke();
      g.save();
      g.translate(icx, icy);
      g.rotate(Math.PI / 4);
      g.fillStyle = "#ff453a";
      g.beginPath(); g.moveTo(0, -44); g.lineTo(11, 0); g.lineTo(-11, 0); g.closePath(); g.fill();
      g.fillStyle = "#ffffff";
      g.beginPath(); g.moveTo(0, 44); g.lineTo(11, 0); g.lineTo(-11, 0); g.closePath(); g.fill();
      g.restore();

      g.fillStyle = "#111827";
      g.font = `700 48px "SF Pro Display", "Inter", "Segoe UI", sans-serif`;
      g.textBaseline = "middle";
      g.fillText(String(o.title || "useless.html"), 228, ch * 0.37);

      g.fillStyle = "#374151";
      g.font = `500 40px "SF Pro Display", "Inter", "Segoe UI", sans-serif`;
      g.fillText(String(o.body || "Did nothing. ✓"), 228, ch * 0.67);

      g.fillStyle = "#9ca3af";
      g.font = `500 30px "SF Pro Display", "Inter", "Segoe UI", sans-serif`;
      g.textAlign = "right";
      g.fillText(String(o.timeLabel || "now"), cw - 44, ch * 0.34);

      const tex = new THREE.CanvasTexture(c);
      tex.colorSpace = THREE.SRGBColorSpace;
      tex.anisotropy = 8;
      const cap = new THREE.Mesh(
        makeRoundedCapGeo(w - 0.05, h - 0.05, 0.17),
        new THREE.MeshPhysicalMaterial({ map: tex, roughness: 0.26, clearcoat: 0.5, envMapIntensity: 0.5 })
      );
      cap.position.y = depth + 0.002;
      group.add(cap);

      return { group, slab, cap, width: w, height: h, depth };
    }

    /**
     * 3D folded-corner desktop document icon + crisp filename caption below.
     */
    function createFileIcon3D(opts) {
      const o = opts || {};
      const group = new THREE.Group();
      const w = Number(o.width || 0.56);
      const h = Number(o.height || 0.70);
      const fold = 0.16;

      // Document polygon with clipped upper-right corner
      const s = new THREE.Shape();
      const x0 = -w / 2, x1 = w / 2, y0 = -h / 2, y1 = h / 2;
      s.moveTo(x0, y0);
      s.lineTo(x1, y0);
      s.lineTo(x1, y1 - fold);
      s.lineTo(x1 - fold, y1);
      s.lineTo(x0, y1);
      s.closePath();

      const docGeo = new THREE.ExtrudeGeometry(s, {
        depth: 0.045,
        bevelEnabled: true,
        bevelThickness: 0.012,
        bevelSize: 0.012,
        bevelSegments: 3,
      });
      docGeo.rotateX(-Math.PI / 2);
      docGeo.computeBoundingBox();
      docGeo.translate(0, -docGeo.boundingBox.min.y, 0);
      const docMat = new THREE.MeshPhysicalMaterial({
        color: 0xffffff,
        roughness: 0.25,
        clearcoat: 0.65,
        envMapIntensity: 0.6,
      });
      const docMesh = new THREE.Mesh(docGeo, docMat);
      docMesh.castShadow = true;
      docMesh.receiveShadow = true;
      group.add(docMesh);

      // Folded corner flap
      const fShape = new THREE.Shape();
      fShape.moveTo(x1 - fold, y1);
      fShape.lineTo(x1, y1 - fold);
      fShape.lineTo(x1 - fold, y1 - fold);
      fShape.closePath();
      const flapGeo = new THREE.ExtrudeGeometry(fShape, { depth: 0.015, bevelEnabled: false });
      flapGeo.rotateX(-Math.PI / 2);
      const flap = new THREE.Mesh(
        flapGeo,
        new THREE.MeshPhysicalMaterial({ color: 0xe6ebf2, roughness: 0.35 })
      );
      flap.position.y = 0.068;
      group.add(flap);

      // Desktop filename caption directly under file icon
      if (o.label) {
        const c = _makeCanvas(512, 112);
        const g = c.getContext("2d");
        g.clearRect(0, 0, 512, 112);
        g.fillStyle = "#1e2430";
        g.font = `700 50px "SF Pro Display", "Inter", "Segoe UI", sans-serif`;
        g.textAlign = "center";
        g.textBaseline = "middle";
        g.fillText(String(o.label), 256, 56);
        const lTex = new THREE.CanvasTexture(c);
        lTex.colorSpace = THREE.SRGBColorSpace;
        lTex.anisotropy = 8;
        const capPlane = new THREE.Mesh(
          new THREE.PlaneGeometry(1.18, 0.26),
          new THREE.MeshBasicMaterial({ map: lTex, transparent: true, depthWrite: false })
        );
        capPlane.rotation.x = -Math.PI / 2;
        capPlane.position.set(0, 0.012, h * 0.5 + 0.19);
        group.add(capPlane);
      }

      return { group, docMesh };
    }

    return {
      makeRoundedRectShape,
      makeBeveledSlabGeo,
      makeRoundedCapGeo,
      makeSparkleStarGeo,
      createMacWindow3D,
      createPillButton3D,
      createToast3D,
      createFileIcon3D,
    };
  })();

  // Stage 1 already stores camera-to-world poses in Three.js axes and metres.
  const AR = (function () {
    function unitQuat(q) {
      const n = q && Math.hypot(...q);
      return n ? q.map(v => v / n) : [0, 0, 0, 1];
    }

    const quatDot = (a, b) => a.reduce((sum, v, i) => sum + v * b[i], 0);

    function slerp(a, b, u) {
      let dot = quatDot(a, b);
      if (dot < 0) {
        b = b.map(v => -v);
        dot = -dot;
      }
      if (typeof THREE !== "undefined" && THREE.Quaternion) {
        return new THREE.Quaternion(...a).slerp(new THREE.Quaternion(...b), u).normalize().toArray();
      }
      if (dot > 0.999999) return unitQuat(a.map((v, i) => lerp(v, b[i], u)));
      const theta = Math.acos(dot);
      const wa = Math.sin((1 - u) * theta), wb = Math.sin(u * theta);
      return unitQuat(a.map((v, i) => wa * v + wb * b[i]));
    }

    function sampleCamera(track, t) {
      const frames = track?.frames || [];
      const intr = track?.intrinsics || {};
      const fps = intr.fps || 30;
      const time = i => frames[i].t ?? (frames[i].frame ?? i) / fps;
      let lo = 0, hi = Math.max(0, frames.length - 1);
      while (hi - lo > 1) {
        const mid = (lo + hi) >> 1;
        if (time(mid) < t) lo = mid;
        else hi = mid;
      }
      const a = frames[lo] || {}, b = frames[hi] || a;
      const u = hi === lo ? 0 : clamp01(((Number(t) || 0) - time(lo)) / (time(hi) - time(lo) || 1));
      const frame = lerp(a.frame ?? lo, b.frame ?? hi, u);
      const pos = a.pos || [0, 0, 1];
      const fov = intr.fov_y_deg ?? 50;
      const err = track?.quality?.reprojection_error_px ?? 0;
      // Anchor signs and angle wraps to the first pose, never to the previous seek.
      const first = frames[0] || {};
      let qa = unitQuat(a.quat);
      if (first.quat && quatDot(qa, first.quat) < 0) qa = qa.map(v => -v);
      const eulerDeg = (a.euler_deg || [0, 0, 0]).map((v, i) => {
        const delta = (b.euler_deg?.[i] ?? v) - v;
        const start = v + 360 * Math.round(((first.euler_deg?.[i] ?? v) - v) / 360);
        return start + (delta - 360 * Math.round(delta / 360)) * u;
      });
      return {
        pos: pos.map((v, i) => lerp(v, b.pos?.[i] ?? v, u)),
        quat: slerp(qa, unitQuat(b.quat ?? a.quat), u),
        fovY: lerp(a.fov_y ?? fov, b.fov_y ?? fov, u),
        eulerDeg, reprojErrPx: lerp(a.reproj_err_px ?? err, b.reproj_err_px ?? err, u),
        frame, frameIndex: Math.round(frame), totalFrames: intr.total_frames ?? frames.length,
        features2d: ((u < 0.5 ? a : b).features2d || []).map(p => p.slice()),
      };
    }

    function aspectOf(track) {
      const intr = track?.intrinsics || {};
      return intr.width && intr.height ? intr.width / intr.height : intr.aspect || 16 / 9;
    }

    function applyTrackedCamera(camera, track, t, opts = {}) {
      const sample = sampleCamera(track, t);
      camera.position.set(...sample.pos);
      camera.quaternion.set(...sample.quat);
      camera.fov = sample.fovY;
      camera.zoom = 1;
      camera.filmOffset = 0;
      if (camera.view?.enabled) camera.clearViewOffset();
      camera.aspect = opts.aspect || aspectOf(track);
      camera.near = opts.near ?? 0.02;
      camera.far = opts.far ?? 50;
      camera.updateProjectionMatrix();
      camera.updateMatrixWorld(true);
      return sample;
    }

    function shadowMaterial(opts) {
      return new THREE.ShadowMaterial({
        color: opts.color ?? 0x0b0f19, opacity: opts.opacity ?? 0.38, depthWrite: false,
      });
    }

    function createShadowCatcher(opts = {}) {
      const w = opts.width ?? opts.size ?? 4, d = opts.depth ?? opts.size ?? 4;
      const h = opts.box || opts.type === "box" ? opts.height ?? 0.1 : 0;
      const material = shadowMaterial(opts);
      const mesh = new THREE.Mesh(h ? new THREE.BoxGeometry(w, h, d) : new THREE.PlaneGeometry(w, d), material);
      if (!h) mesh.rotation.x = -Math.PI / 2;
      mesh.receiveShadow = true;
      mesh.castShadow = false;
      mesh.renderOrder = opts.renderOrder ?? -10;
      function setY(y) { mesh.position.y = y - h / 2; } // y denotes the contact surface.
      setY(opts.y ?? 0);
      return { mesh, material, setY, setOpacity(v) { material.opacity = clamp01(v); } };
    }

    function proxyGeometry(spec) {
      if (spec.isBufferGeometry) return spec;
      const [w, h, d] = spec.size || [0.1, 0.1, 0.1];
      switch (spec.type) {
        case "roundedBox": {
          // Build at unit scale so the slab factory's minimum bevel never enlarges a small proxy.
          const r = clamp(spec.radius ?? 0.01, 0, Math.min(w, h, d) * 0.49);
          if (!r) return new THREE.BoxGeometry(w, h, d);
          const s = 1 / r;
          return Geo.makeBeveledSlabGeo(w * s, d * s, h * s, 1, 0.5, 1, 8)
            .scale(r, r, r).center();
        }
        case "cylinder":
          return new THREE.CylinderGeometry(spec.radiusTop ?? 0.05, spec.radiusBottom ?? 0.05, spec.height ?? h, 40);
        case "dome":
          return new THREE.SphereGeometry(spec.radius ?? 0.05, 40, 20, 0, Math.PI * 2, 0, Math.PI / 2)
            .scale(...(spec.scale || [1, 1, 1]));
        case "box":
        case undefined:
          return new THREE.BoxGeometry(w, h, d);
        default:
          throw new TypeError("Unknown AR occluder geometry: " + spec.type);
      }
    }

    function createDepthOccluder(geometryOrSpec = {}, opts = {}) {
      const geometry = proxyGeometry(geometryOrSpec);
      const group = new THREE.Group();
      const material = new THREE.MeshBasicMaterial({
        colorWrite: false, depthWrite: true, depthTest: true, side: THREE.FrontSide,
      });
      const mesh = new THREE.Mesh(geometry, material);
      mesh.renderOrder = opts.renderOrder ?? -20;
      group.add(mesh);
      let shadowMesh = null;
      if (opts.receiveShadow) {
        const shadow = shadowMaterial({ opacity: opts.shadowOpacity ?? opts.opacity, color: opts.shadowColor });
        shadow.polygonOffset = true;
        shadow.polygonOffsetFactor = -1;
        shadow.polygonOffsetUnits = -1;
        shadowMesh = new THREE.Mesh(geometry, shadow);
        shadowMesh.receiveShadow = true;
        shadowMesh.renderOrder = -15;
        mesh.add(shadowMesh);
      }
      const debugMesh = new THREE.Mesh(geometry, new THREE.MeshBasicMaterial({
        color: opts.debugColor ?? 0x40eaff, transparent: true, depthWrite: false,
        wireframe: true, toneMapped: false,
      }));
      debugMesh.renderOrder = 10;
      mesh.add(debugMesh);
      function setDebug(on, opacity = opts.debugOpacity ?? 0.45) {
        debugMesh.visible = Boolean(on);
        debugMesh.material.opacity = clamp01(opacity);
      }
      setDebug(opts.debug);
      return { group, mesh, material, shadowMesh, debugMesh, setDebug };
    }

    function createLightRigFromTrack(studio, track, opts = {}) {
      const source = { ...track?.lighting, ...opts.lighting };
      const lighting = {
        sun_dir: [-0.3, 0.8, 0.5], key_color: 0xfff8ee, key_intensity: 1.5,
        ambient_sky: 0xeef4ff, ambient_ground: 0x4b5563, ambient_intensity: 0.85,
        shadow_radius: 3.8, shadow_opacity: 0.38, ...source,
      };
      for (const k of Object.keys(lighting)) if (opts[k] != null) lighting[k] = opts[k];
      const { key, hemi } = studio.lights;
      key.color.set(lighting.key_color);
      key.intensity = lighting.key_intensity;
      hemi.color.set(lighting.ambient_sky);
      hemi.groundColor.set(lighting.ambient_ground);
      hemi.intensity = lighting.ambient_intensity;
      const xyz = p => p.isVector3 ? p.toArray() : p;
      const center = xyz(opts.target ?? track?.planes?.desk?.center ?? [0, 0, 0]);
      const span = opts.shadowSpan || 1.2;
      const offset = lighting.sun_dir.map(v => v * (opts.dist ?? 4.5));
      enableStudioShadows(studio, {
        mapSize: opts.mapSize ?? 2048, span, offset, near: 0.1, far: 18,
        bias: -0.0003, normalBias: 0.006, radius: lighting.shadow_radius,
      });
      function setShadowCenter(x, y, z, size = span) {
        studio.setShadowCenter(x, y, z, size);
      }
      function aimSun(pos, target = center) {
        const c = xyz(target);
        key.userData.shadowOffset = xyz(pos).map((v, i) => v - c[i]);
        setShadowCenter(...c);
      }
      const sunPos = opts.sun_pos ?? opts.lighting?.sun_pos ?? (opts.sun_dir || source.sun_dir ? null : source.sun_pos);
      if (sunPos) aimSun(sunPos);
      else setShadowCenter(...center);
      return { aimSun, setShadowCenter, lighting };
    }

    function createTrackedGridPlane(opts = {}) {
      const group = new THREE.Group();
      const uniforms = {
        tint: { value: new THREE.Color(opts.color ?? 0xffa54a) },
        opacity: { value: opts.opacity ?? 0.8 },
        divisions: { value: new THREE.Vector2() },
      };
      const material = new THREE.ShaderMaterial({
        uniforms, transparent: true, depthWrite: false, side: THREE.DoubleSide,
        extensions: { derivatives: true },
        vertexShader: `
          varying vec2 vUv;
          void main() {
            vUv = uv - 0.5;
            gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
          }`,
        fragmentShader: `
          varying vec2 vUv;
          uniform vec2 divisions;
          uniform vec3 tint;
          uniform float opacity;
          void main() {
            vec2 p = vUv * divisions;
            vec2 stepPx = max(fwidth(p), vec2(0.00001));
            vec2 dist = abs(fract(p + 0.5) - 0.5) / stepPx;
            float line = min(dist.x, dist.y);
            float glow = 0.7 * (1.0 - smoothstep(0.1, 1.1, line)) + 0.3 * exp(-line * 0.55);
            vec2 center = abs(p) / stepPx;
            float marker = (1.0 - smoothstep(1.0, 2.0, min(center.x, center.y)))
                         * (1.0 - smoothstep(0.25, 0.32, max(abs(p.x), abs(p.y))));
            float fade = 1.0 - smoothstep(0.34, 0.5, max(abs(vUv.x), abs(vUv.y)));
            gl_FragColor = vec4(mix(tint, vec3(1.0), marker * 0.8), opacity * fade * max(marker, glow));
            #include <colorspace_fragment>
          }`,
      });
      const mesh = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), material);
      mesh.rotation.x = -Math.PI / 2;
      group.position.y = opts.y ?? 0;
      group.add(mesh);
      function setSize(w, d = w) {
        mesh.scale.set(w, d, 1);
        const cell = opts.spacing || Math.max(w, d) / (opts.divisions || 16);
        uniforms.divisions.value.set(w / cell, d / cell);
      }
      setSize(opts.width ?? opts.size ?? 1, opts.depth ?? opts.size ?? 1);
      return { group, mesh, material, setSize, setOpacity(op) { uniforms.opacity.value = clamp01(op); } };
    }

    function createPointCloudViz(track, opts = {}) {
      const data = track?.points3d || [];
      const positions = [], colors = [];
      const start = new THREE.Color(opts.color ?? 0xffc278);
      const end = new THREE.Color(opts.endColor ?? (opts.color ?? 0x54e7ff));
      const color = new THREE.Color();
      data.forEach(([x, y, z, r, g, b], i) => {
        positions.push(x, y, z);
        if (r != null && opts.useRGB !== false && opts.color == null) {
          color.setRGB(r / 255, g / 255, b / 255).convertSRGBToLinear();
        } else {
          color.copy(start).lerp(end, i / Math.max(1, data.length - 1));
        }
        colors.push(color.r, color.g, color.b);
      });
      const geometry = new THREE.BufferGeometry();
      geometry.setAttribute("position", new THREE.Float32BufferAttribute(positions, 3));
      geometry.setAttribute("color", new THREE.Float32BufferAttribute(colors, 3));
      const pixels = new Uint8Array(32 * 32 * 4).fill(255);
      for (let i = 0; i < 1024; i++) {
        const radius = Math.hypot(i % 32 - 15.5, Math.floor(i / 32) - 15.5);
        pixels[4 * i + 3] = 255 * (1 - smoothstep(3, 16, radius));
      }
      const map = new THREE.DataTexture(pixels, 32, 32);
      map.magFilter = map.minFilter = THREE.LinearFilter;
      map.needsUpdate = true;
      const material = new THREE.PointsMaterial({
        map, size: opts.size ?? 0.008, vertexColors: true, transparent: true,
        opacity: opts.opacity ?? 1, depthWrite: false, toneMapped: false,
      });
      const points = new THREE.Points(geometry, material);
      const group = new THREE.Group();
      group.add(points);
      function setReveal(u) { geometry.setDrawRange(0, Math.round(data.length * clamp01(u))); }
      setReveal(opts.reveal ?? 1);
      return { group, points, material, setReveal, setOpacity(op) { material.opacity = clamp01(op); } };
    }

    function createCameraPathViz(track, opts = {}) {
      const frames = track?.frames || [];
      const group = new THREE.Group();
      const depth = opts.size ?? 0.055, aspect = aspectOf(track);
      const color = opts.color ?? 0x5ce4ff;
      function line(vertices, tint, opacity, segments) {
        const geometry = new THREE.BufferGeometry().setFromPoints(vertices);
        const material = new THREE.LineBasicMaterial({
          color: tint, transparent: true, opacity, depthWrite: false, toneMapped: false,
        });
        return segments ? new THREE.LineSegments(geometry, material) : new THREE.Line(geometry, material);
      }
      const path = line(frames.map(f => new THREE.Vector3(...f.pos)), color, 0.9, false);
      const origin = new THREE.Vector3();
      const corners = [[-1,-1], [1,-1], [1,1], [-1,1]].map(([x, y]) => new THREE.Vector3(x * aspect, y, -1));
      const edges = corners.flatMap((p, i) => [origin, p, p, corners[(i + 1) % 4]]);
      const scale = fov => depth * Math.tan(fov * Math.PI / 360);
      const step = Math.max(1, Math.round(opts.step || 12));
      // Batch all fixed frusta into one draw call. Only the active pose moves.
      const vertices = [];
      for (let i = 0; i < frames.length; i += step) {
        const f = frames[i];
        const pose = new THREE.Quaternion(...f.quat).normalize();
        const pos = new THREE.Vector3(...f.pos);
        const h = scale(f.fov_y ?? track.intrinsics?.fov_y_deg ?? 50);
        for (const v of edges) {
          vertices.push(new THREE.Vector3(v.x * h, v.y * h, v.z * depth).applyQuaternion(pose).add(pos));
        }
      }
      const frusta = line(vertices, color, 0.38, true);
      const active = line([...edges, origin, new THREE.Vector3(0, 0, -3)], opts.activeColor ?? 0xffb44a, 1, true);
      active.renderOrder = 2;
      active.visible = frames.length > 0;
      group.add(path, frusta, active);
      function setActiveTime(t) {
        const sample = sampleCamera(track, t);
        active.position.set(...sample.pos);
        active.quaternion.set(...sample.quat);
        const h = scale(sample.fovY);
        active.scale.set(h, h, depth);
      }
      setActiveTime(0);
      return { group, path, frusta, active, setActiveTime };
    }

    function createExplodedCompositeStack(opts = {}) {
      const width = opts.width ?? 1.6, height = opts.height ?? 0.9;
      const group = new THREE.Group();
      const layers = [new THREE.Group(), new THREE.Group(), new THREE.Group()];
      group.add(...layers);
      const plate = new THREE.Mesh(new THREE.PlaneGeometry(width, height), new THREE.MeshBasicMaterial({
        map: opts.footageTex ?? null, color: opts.footageTex ? 0xffffff : 0x1d2737,
        side: THREE.DoubleSide, toneMapped: false,
      }));
      layers[0].add(plate);
      const grid = createTrackedGridPlane({ ...opts.gridOpts, width, depth: height, y: 0 });
      grid.material.polygonOffset = true;
      grid.material.polygonOffsetUnits = -1;
      grid.group.rotation.x = Math.PI / 2;
      layers[1].add(grid.group);
      if (opts.actorMesh) layers[2].add(opts.actorMesh);
      function setSpread(u, tiltRad = -Math.PI / 5) {
        const k = smoothstep(0, 1, u);
        const spacing = k * (opts.maxSpread ?? height * 0.45);
        layers[0].position.z = -spacing;
        layers[2].position.z = spacing;
        group.rotation.set(tiltRad * k, -Math.PI / 4 * k, 0);
      }
      setSpread(0);
      return { group, layers, setSpread };
    }

    function createTrackerHud(container, opts = {}) {
      const root = document.createElement("div");
      root.style.cssText = "position:absolute;inset:0;pointer-events:none";
      const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
      svg.style.cssText = "position:absolute;inset:0;width:100%;height:100%";
      svg.setAttribute("preserveAspectRatio", "none");
      const crosses = document.createElementNS(svg.namespaceURI, "path");
      crosses.setAttribute("stroke", "#ffda55");
      crosses.setAttribute("stroke-width", "1.6");
      crosses.setAttribute("fill", "none");
      svg.appendChild(crosses);
      const panel = document.createElement("div");
      panel.style.cssText = `position:absolute;top:4%;left:3%;display:grid;justify-items:start;
        gap:.4em;color:#eef7ff;font:500 ${opts.fontSize ?? Math.max(12, Math.round(_vpW / 88))}px/1.4
        Consolas,"Microsoft YaHei",monospace;font-variant-numeric:tabular-nums`;
      const rows = Array.from({ length: 5 }, () => {
        const item = document.createElement("div");
        item.style.cssText = `background:rgba(8,17,30,.76);border:1px solid #ffffff30;border-radius:2em;
          backdrop-filter:blur(14px);padding:.32em .85em;white-space:pre`;
        panel.appendChild(item);
        return item;
      });
      root.append(svg, panel);
      container.appendChild(root);
      const signed = (n, digits, width) => (n < 0 ? "-" : "+") + Math.abs(n).toFixed(digits).padStart(width, "0");
      function update(sample, track, config = {}) {
        const count = track?.quality?.num_points_3d ?? track?.points3d?.length ?? 0;
        const passed = track?.quality?.passed !== false && sample.reprojErrPx < 1.5;
        rows[0].textContent = `帧 ${Math.min(sample.frameIndex + 1, sample.totalFrames)} / ${sample.totalFrames}`;
        rows[1].textContent = "位置 " + sample.pos.map(n => signed(n, 3, 5)).join(" ") + " m";
        rows[2].textContent = "朝向 " + sample.eulerDeg.map(n => signed(n, 1, 5) + "°").join(" ");
        rows[3].textContent = `重投影误差 ${sample.reprojErrPx.toFixed(2)} px ${passed ? "✓" : "!"}`;
        rows[3].style.color = passed ? "#83f5ce" : "#ffba71";
        rows[4].textContent = "三维点 " + count.toLocaleString("en-US");
        const show = config.showFeatures ?? opts.showFeatures;
        svg.style.display = show ? "block" : "none";
        const w = track?.intrinsics?.width || _vpW, h = track?.intrinsics?.height || _vpH;
        svg.setAttribute("viewBox", `0 0 ${w} ${h}`);
        // Stage 1 emits normalized UVs, independent of the feature detector resolution.
        crosses.setAttribute("d", show ? sample.features2d.map(([u, v]) =>
          `M${u*w-6} ${v*h}h4m4 0h4M${u*w} ${v*h-6}v4m0 4v4`).join("") : "");
      }
      return { root, update, dispose() { root.remove(); } };
    }

    return {
      sampleCamera, applyTrackedCamera, createShadowCatcher, createDepthOccluder, createLightRigFromTrack,
      createTrackedGridPlane, createPointCloudViz, createCameraPathViz, createExplodedCompositeStack, createTrackerHud,
    };
  })();

  // Disney Squash-Stretch Character Choreography, Coupled Dock Wave & One-Take Camera Rig
  const Physics = (function () {
    function _v3(arr) {
      if (Array.isArray(arr)) return [Number(arr[0] || 0), Number(arr[1] || 0), Number(arr[2] || 0)];
      if (arr && typeof arr === "object") return [Number(arr.x || 0), Number(arr.y || 0), Number(arr.z || 0)];
      return [0, 0, 0];
    }

    /**
     * Evaluate deterministic character pose across a timeline of segments:
     *   { t0, t1, type: "jump"|"idle"|"slide"|"levitate", from, to, apexH, yaw, yawTo, squashAmt, spinTurns, ... }
     * Returns { x, y, z, sx, sy, sz, pitch, yaw, roll, impactPulse, inAir, segIndex, u, seg }.
     */
    function evalJumpTrack(t, segments) {
      if (!segments || !segments.length) {
        return { x: 0, y: 0, z: 0, sx: 1, sy: 1, sz: 1, pitch: 0, yaw: 0, roll: 0, impactPulse: 0, inAir: false, segIndex: 0, u: 0, seg: null };
      }
      let idx = 0;
      for (let i = 0; i < segments.length; i++) {
        if (t >= segments[i].t0) idx = i;
        else break;
      }
      const seg = segments[idx];
      const dur = Math.max(1e-4, seg.t1 - seg.t0);
      const u = clamp01((t - seg.t0) / dur);
      const from = _v3(seg.from != null ? seg.from : seg.pos);
      const to = _v3(seg.to != null ? seg.to : from);

      let x = from[0], y = from[1], z = from[2];
      let sy = 1.0;
      let pitch = 0, roll = 0;
      let yaw = lerp(seg.yaw != null ? seg.yaw : 0, seg.yawTo != null ? seg.yawTo : (seg.yaw != null ? seg.yaw : 0), smoothstep(0, 1, u));
      let impactPulse = 0;
      let inAir = false;

      if (seg.type === "jump") {
        const apexH = seg.apexH != null ? Number(seg.apexH) : 0.85;
        const squashAmt = seg.squashAmt != null ? Number(seg.squashAmt) : 0.24;
        const crouchFrac = seg.crouchFrac != null ? Number(seg.crouchFrac) : 0.14;
        if (u < crouchFrac) {
          // Anticipation crouch before takeoff
          const cu = u / Math.max(0.01, crouchFrac);
          sy = 1.0 - Math.sin(cu * Math.PI) * (squashAmt * 0.95);
          pitch = Math.sin(cu * Math.PI) * 0.10;
        } else {
          inAir = true;
          const au = clamp01((u - crouchFrac) / Math.max(0.01, 1 - crouchFrac));
          x = lerp(from[0], to[0], au);
          z = lerp(from[2], to[2], au);
          const baseY = lerp(from[1], to[1], au);
          const arc = 4 * au * (1 - au) * apexH;
          y = baseY + arc;
          // Velocity-driven stretch (max stretch right after launch & right before landing)
          const velNorm = 1 - 2 * au; // +1 at takeoff, 0 at apex, -1 at landing
          const stretch = Math.abs(velNorm) * squashAmt * 0.95;
          sy = 1.0 + stretch;
          // Forward tilt toward velocity direction
          const dx = to[0] - from[0];
          const dz = to[2] - from[2];
          const horiz = Math.hypot(dx, dz);
          if (horiz > 0.05) {
            pitch = -velNorm * 0.24;
          }
          if (seg.spinTurns) {
            yaw += smoothstep(0.05, 0.95, au) * Math.PI * 2 * Number(seg.spinTurns);
          }
        }
      } else if (seg.type === "slide") {
        const eu = seg.ease === "linear" ? u : smoothstep(0, 1, u);
        x = lerp(from[0], to[0], eu);
        y = lerp(from[1], to[1], eu);
        z = lerp(from[2], to[2], eu);
        const hopHz = seg.hopCycles != null ? Number(seg.hopCycles) : 6;
        if (hopHz > 0) {
          const hop = Math.abs(Math.sin(u * Math.PI * hopHz));
          y += hop * Number(seg.hopH != null ? seg.hopH : 0.08);
          sy = 1.0 + (hop - 0.35) * 0.14;
          roll = Math.sin(u * Math.PI * hopHz) * 0.09;
        }
      } else if (seg.type === "levitate") {
        const liftH = seg.liftH != null ? Number(seg.liftH) : 0.62;
        const env = Math.sin(u * Math.PI);
        const smoothEnv = Math.pow(Math.max(0, env), 0.72);
        x = lerp(from[0], to[0], u);
        z = lerp(from[2], to[2], u);
        y = lerp(from[1], to[1], u) + smoothEnv * liftH + Math.sin(u * Math.PI * 3.0) * 0.04 * smoothEnv;
        sy = 1.0 + smoothEnv * 0.10;
        roll = Math.sin(u * Math.PI * 2.0) * 0.14 * smoothEnv;
        yaw += smoothstep(0.08, 0.92, u) * Math.PI * 2 * Number(seg.spinTurns != null ? seg.spinTurns : 1);
        inAir = smoothEnv > 0.12;
      } else {
        // idle on surface: damped landing squash recovery from immediately preceding jump!
        x = from[0]; y = from[1]; z = from[2];
        const prev = idx > 0 ? segments[idx - 1] : null;
        if (prev && prev.type === "jump") {
          const dtLand = Math.max(0, t - seg.t0);
          const sqAmt = prev.landSquash != null ? Number(prev.landSquash) : 0.28;
          const sp = spring(dtLand, { stiffness: 320, damping: 14, mass: 0.85 });
          sy = 1.0 - (1.0 - sp) * sqAmt;
          impactPulse = Math.exp(-dtLand * 14.0);
        }
        if (seg.wiggle) {
          roll = Math.sin((t - seg.t0) * 16.0) * Number(seg.wiggle);
        }
        if (seg.bob) {
          y += Math.abs(Math.sin((t - seg.t0) * 7.5)) * Number(seg.bob);
        }
      }

      // Check landing impact from current jump right near u=1
      if (seg.type === "jump" && u > 0.94) {
        impactPulse = Math.max(impactPulse, smoothstep(0.94, 1.0, u));
      }

      // Volume-preserving squash & stretch
      sy = clamp(sy, 0.62, 1.42);
      const sxz = 1.0 / Math.sqrt(sy);
      return { x, y, z, sx: sxz, sy, sz: sxz, pitch, yaw, roll, impactPulse, inAir, segIndex: idx, u, seg };
    }

    /**
     * Continuous macOS Dock proximity magnification wave + landing impact dip.
     */
    function evalDockWave(iconX, actorX, actorY, impactPulse, opts) {
      const o = opts || {};
      const sigma = Number(o.sigma || 1.25);
      const maxScale = Number(o.maxScale || 0.28);
      const maxLift = Number(o.maxLift || 0.14);
      const dockTopY = Number(o.dockTopY || 0.35);
      const maxAirY = Number(o.maxAirY || 2.1);
      const heightFade = 1.0 - smoothstep(dockTopY, dockTopY + maxAirY, actorY);
      const dist = Math.abs(iconX - actorX);
      const wave = Math.exp(-(dist * dist) / (sigma * sigma)) * heightFade;
      const directHit = Math.exp(-(dist * dist) / 0.22) * clamp01(impactPulse || 0) * heightFade;
      const scale = 1.0 + wave * maxScale - directHit * 0.04;
      const lift = wave * maxLift - directHit * 0.085;
      return { scale, lift, wave, directHit };
    }

    /**
     * Smooth C2-continuous one-take keyframed camera rig with autofocus distance output.
     * Keyframe shape: { t, pos:[x,y,z], target:[x,y,z], fov, roll, aperture, maxBlur, focusBias }
     */
    function evalCameraRig(t, keyframes, camera) {
      if (!keyframes || !keyframes.length) return null;
      const kfs = keyframes;
      let i = 0;
      while (i < kfs.length - 2 && kfs[i + 1].t < t) i++;
      const k0 = kfs[Math.max(0, i - 1)];
      const k1 = kfs[i];
      const k2 = kfs[Math.min(kfs.length - 1, i + 1)];
      const k3 = kfs[Math.min(kfs.length - 1, i + 2)];

      const rawU = k2.t > k1.t ? clamp01((t - k1.t) / (k2.t - k1.t)) : 0;
      const u = k1.ease === "linear" ? rawU : (k1.ease === "expo" ? easeOutExpo(rawU) : smoothstep(0, 1, rawU));

      const interpScalar = (key, defVal) => {
        const v1 = k1[key] != null ? Number(k1[key]) : defVal;
        const v2 = k2[key] != null ? Number(k2[key]) : v1;
        if (k1.catmull) {
          const v0 = k0[key] != null ? Number(k0[key]) : v1;
          const v3 = k3[key] != null ? Number(k3[key]) : v2;
          const u2 = rawU * rawU, u3 = u2 * rawU;
          return 0.5 * (2 * v1 + (-v0 + v2) * rawU + (2 * v0 - 5 * v1 + 4 * v2 - v3) * u2 + (-v0 + 3 * v1 - 3 * v2 + v3) * u3);
        }
        return lerp(v1, v2, u);
      };

      const interpVec = (key, defVec) => {
        const a1 = k1[key] || defVec;
        const a2 = k2[key] || a1;
        if (k1.catmull) {
          const a0 = k0[key] || a1;
          const a3 = k3[key] || a2;
          const u2 = rawU * rawU, u3 = u2 * rawU;
          return [0, 1, 2].map((c) =>
            0.5 * (2 * a1[c] + (-a0[c] + a2[c]) * rawU + (2 * a0[c] - 5 * a1[c] + 4 * a2[c] - a3[c]) * u2 + (-a0[c] + 3 * a1[c] - 3 * a2[c] + a3[c]) * u3)
          );
        }
        return [lerp(a1[0], a2[0], u), lerp(a1[1], a2[1], u), lerp(a1[2], a2[2], u)];
      };

      const pos = interpVec("pos", [0, 2, 6]);
      const target = interpVec("target", [0, 0.5, 0]);
      const fov = interpScalar("fov", 28);
      const roll = interpScalar("roll", 0);
      const aperture = interpScalar("aperture", 2.1);
      const maxBlur = interpScalar("maxBlur", 17.0);
      const focusBias = interpScalar("focusBias", 0.0);

      if (camera) {
        camera.position.set(pos[0], pos[1], pos[2]);
        camera.fov = fov;
        camera.lookAt(target[0], target[1], target[2]);
        if (Math.abs(roll) > 1e-5) camera.rotation.z += roll;
        camera.updateProjectionMatrix();
      }

      const focusDist = Math.max(0.3, Math.hypot(pos[0] - target[0], pos[1] - target[1], pos[2] - target[2]) + focusBias);
      return { pos, target, fov, roll, aperture, maxBlur, focusDist };
    }

    return {
      evalJumpTrack,
      evalDockWave,
      evalCameraRig,
    };
  })();

  // ---------------------------------------------------------------------------
  // 4.5 Free Palette Runtime, Framecache Video Resolver & 3D Building Blocks
  // ---------------------------------------------------------------------------
  let _activeTheme = { id: "free", polarity: "dark" };

  function applyTheme(paletteOrId, polarity, overrides) {
    const isObj = paletteOrId && typeof paletteOrId === "object";
    const tid = isObj ? String(paletteOrId.id || "free") : String(paletteOrId || "free");
    const pol = String(polarity || "dark").toLowerCase() === "light" ? "light" : "dark";
    const neutral = NEUTRAL_PALETTE[pol] || NEUTRAL_PALETTE.dark;
    const objPal = isObj ? (paletteOrId[pol] && typeof paletteOrId[pol] === "object" ? paletteOrId[pol] : paletteOrId) : {};
    const ov = overrides && typeof overrides === "object" ? overrides : {};
    const ovPol = (ov[pol] && typeof ov[pol] === "object") ? ov[pol] : ov;
    const pal = Object.assign({}, neutral, objPal, ovPol);
    _activeTheme = Object.assign(
      {
        id: tid,
        polarity: pol,
        label: (isObj && paletteOrId.label) || tid,
        motion: Object.assign({ dur_scale: 1.0, overshoot: 1.06, stagger_ms: 70 }, (isObj && paletteOrId.motion) || {}),
        radius: Object.assign({ card: 16, frame: 14, pill: 999 }, (isObj && paletteOrId.radius) || {}, ov.radius || {}),
        subtitle: ov.subtitle || (isObj && paletteOrId.subtitle) || "capsule_dark",
      },
      pal
    );
    if (typeof document !== "undefined" && document.documentElement) {
      const rs = document.documentElement.style;
      document.documentElement.setAttribute("data-vibe-theme", tid);
      document.documentElement.setAttribute("data-vibe-polarity", pol);
      Object.keys(pal).forEach((k) => {
        if (typeof pal[k] === "string" || typeof pal[k] === "number") {
          rs.setProperty("--t-" + k.replace(/_/g, "-"), String(pal[k]));
        }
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
    if (!_activeTheme.bg) return applyTheme("free", "dark");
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
  // 4b. Deterministic Speech-Skeleton Sync Controller (Word-Locked 3D Cues)
  // ---------------------------------------------------------------------------
  function _normSpeechKey(str) {
    return String(str || "")
      .replace(/[\s，,。.、！!？?：:；;“”"'‘’（）()…\-—《》<>【】\[\]]+/g, "")
      .toLowerCase();
  }

  function createSpeechController(speechData, subtitlesData) {
    const sp = (speechData && typeof speechData === "object") ? speechData : {};
    const words = Array.isArray(sp.words) ? sp.words : [];
    const pauses = Array.isArray(sp.pauses) ? sp.pauses : [];
    const emphasisPeaks = Array.isArray(sp.emphasis_peaks) ? sp.emphasis_peaks : [];
    const energyHz = Math.max(1, Number(sp.energy_hz || 20));
    const energyCurve = Array.isArray(sp.energy_curve) ? sp.energy_curve : [];
    const subtitles = Array.isArray(subtitlesData) && subtitlesData.length
      ? subtitlesData
      : (Array.isArray(sp.lines)
          ? sp.lines.map((ln) => ({ start: Number(ln.start || 0), end: Number(ln.end || 0), text: String(ln.text || "") }))
          : []);
    const lines = Array.isArray(sp.lines) && sp.lines.length
      ? sp.lines
      : subtitles.map((s, idx) => ({ index: idx + 1, start: Number(s.start || 0), end: Number(s.end || 0), text: String(s.text || "") }));

    // Build flat normalized char index over word list for exact CJK+EN phrase lookup
    const normWords = [];
    let flat = "";
    const charToWord = [];
    for (let i = 0; i < words.length; i++) {
      const w = words[i];
      if (!w) continue;
      const nk = _normSpeechKey(w.w != null ? w.w : w.word);
      if (!nk) continue;
      const s = Number(w.s != null ? w.s : (w.start != null ? w.start : 0));
      const e = Number(w.e != null ? w.e : (w.end != null ? w.end : s + 0.1));
      const idx = normWords.length;
      normWords.push({ norm: nk, raw: String(w.w != null ? w.w : (w.word || "")), start: s, end: e });
      for (let j = 0; j < nk.length; j++) {
        flat += nk[j];
        charToWord.push(idx);
      }
    }

    function wordTime(phrase, opts) {
      const o = opts || {};
      const target = _normSpeechKey(phrase);
      if (!target) {
        if (o.fallback != null) {
          const fb = Number(o.fallback);
          return { start: fb, end: fb + 0.25, t: fb, rawStart: fb, snappedToPause: false, isFallback: true };
        }
        return null;
      }

      const matches = [];
      let pos = 0;
      while (flat.length > 0) {
        const k = flat.indexOf(target, pos);
        if (k < 0) break;
        const w0 = normWords[charToWord[k]];
        const w1 = normWords[charToWord[k + target.length - 1]];
        matches.push({ start: w0.start, end: w1.end, rawStart: w0.start });
        pos = k + 1;
      }

      // Fallback search across subtitle lines if word-level list is empty
      if (!matches.length && lines.length) {
        for (let i = 0; i < lines.length; i++) {
          const ln = lines[i];
          const nl = _normSpeechKey(ln.text);
          const k = nl.indexOf(target);
          if (k >= 0) {
            const st = Number(ln.start || 0);
            const ed = Math.max(st + 0.08, Number(ln.end || st + 1.0));
            const frac0 = k / Math.max(1, nl.length);
            const frac1 = (k + target.length) / Math.max(1, nl.length);
            const rs = st + (ed - st) * frac0;
            const re = st + (ed - st) * frac1;
            matches.push({ start: rs, end: re, rawStart: rs });
          }
        }
      }

      let pool = matches;
      const snapPause = Boolean(o.snapPause);
      if (Array.isArray(o.window) && o.window.length >= 2) {
        const pad = snapPause ? 0.35 : 0.0;
        const lo = Number(o.window[0]) - pad;
        const hi = Number(o.window[1]) + pad;
        pool = matches.filter((m) => m.rawStart >= lo && m.rawStart <= hi);
      }

      if (!pool.length) {
        if (o.fallback != null) {
          const fb = Number(o.fallback);
          return { start: fb, end: fb + 0.25, t: fb, rawStart: fb, snappedToPause: false, isFallback: true };
        }
        return null;
      }

      let picked = pool[0];
      if (o.occurrence != null) {
        const idx = clamp(Math.floor(Number(o.occurrence)) - 1, 0, pool.length - 1);
        picked = pool[idx];
      }

      let tResolved = picked.rawStart;
      let snapped = false;
      if (snapPause && pauses.length) {
        for (let i = 0; i < pauses.length; i++) {
          const p = pauses[i];
          const pDur = Number(p.dur || (Number(p.end || 0) - Number(p.start || 0)));
          const pEnd = Number(p.end || 0);
          const pStart = Number(p.start || 0);
          if (pDur >= 0.12 && picked.rawStart - pEnd >= 0 && picked.rawStart - pEnd <= 0.35) {
            tResolved = Math.max(pStart + 0.02, pEnd - 0.12);
            snapped = true;
            break;
          }
        }
      }
      const offsetMs = Number(o.offsetMs || 0);
      tResolved = Math.max(0, tResolved + offsetMs / 1000);
      return {
        start: picked.start,
        end: picked.end,
        rawStart: picked.rawStart,
        t: Number(tResolved.toFixed(4)),
        snappedToPause: snapped,
        isFallback: false,
      };
    }

    function timeOf(phrase, opts) {
      const hit = wordTime(phrase, opts);
      if (hit) return hit.t;
      return (opts && opts.fallback != null) ? Number(opts.fallback) : 0;
    }

    function cue(t, phraseOrTime, dur, easeOrSpring, opts) {
      let t0;
      if (typeof phraseOrTime === "number") {
        t0 = phraseOrTime;
      } else {
        const hit = wordTime(phraseOrTime, opts);
        if (!hit) return 0;
        t0 = hit.t;
      }
      if (easeOrSpring && typeof easeOrSpring === "object") {
        return spring(Number(t) - t0, easeOrSpring);
      }
      const d = Math.max(0.01, Number(dur != null ? dur : 0.42));
      const u = clamp01((Number(t) - t0) / d);
      return typeof easeOrSpring === "function" ? easeOrSpring(u) : easeOutCubic(u);
    }

    function energy(t) {
      if (!energyCurve.length) return 0;
      const f = clamp(Number(t || 0) * energyHz, 0, energyCurve.length - 1);
      const i0 = Math.floor(f);
      const i1 = Math.min(energyCurve.length - 1, i0 + 1);
      return lerp(Number(energyCurve[i0] || 0), Number(energyCurve[i1] || 0), f - i0);
    }

    function activeLine(t) {
      const ts = Number(t || 0);
      for (let i = 0; i < lines.length; i++) {
        const ln = lines[i];
        if (ts >= Number(ln.start || 0) && ts <= Number(ln.end || 0)) return ln;
      }
      return null;
    }

    function isSpeaking(t, threshold) {
      if (energyCurve.length) {
        return energy(t) >= (threshold != null ? Number(threshold) : 0.08);
      }
      return Boolean(activeLine(t));
    }

    function emphasisNear(t, radius) {
      const rad = radius != null ? Number(radius) : 0.25;
      const ts = Number(t || 0);
      let best = null;
      for (let i = 0; i < emphasisPeaks.length; i++) {
        const e = emphasisPeaks[i];
        const dist = Math.abs(ts - Number(e.t || 0));
        if (dist <= rad && (!best || dist < best.dist)) {
          best = Object.assign({ dist }, e);
        }
      }
      return best;
    }

    return {
      hasData: normWords.length > 0 || lines.length > 0 || energyCurve.length > 0,
      duration: Number(sp.duration || 0),
      words: normWords,
      lines,
      pauses,
      emphasisPeaks,
      subtitles,
      wordTime,
      timeOf,
      cue,
      energy,
      isSpeaking,
      activeLine,
      emphasisNear,
    };
  }

  const Speech = {
    normText: _normSpeechKey,
    createController: createSpeechController,
  };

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
    createStudioEnvMap,
    enableStudioShadows,
    Geo,
    AR,
    Physics,
    Speech,
    CAMERA_MOVES,
    LIGHTING_PRESETS,
    applyCameraMove,
    applyLightingPreset,
    defineFilm,
    getFilm: () => _activeFilm,
  };

  global.VibeKit = _api;
})(window);
