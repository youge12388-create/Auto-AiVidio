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

  const W = 1920;
  const H = 1080;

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
    const width = o.width || W;
    const height = o.height || H;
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
      renderPass,
      screenToWorld,
    };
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

  global.VibeKit = {
    W,
    H,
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
    createAnimePuppet,
    createPrismBarMesh,
    createStudio3D,
    defineFilm,
    getFilm: () => _activeFilm,
  };
})(window);
