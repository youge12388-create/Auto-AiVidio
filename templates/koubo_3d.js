/**
 * Auto-AiVidio 真 3D (Three.js WebGL 2.0 PBR + GLSL Shader + 帧内快门运动模糊) 舞台子系统 V2
 * ------------------------------------------------------------------------------------
 * 核心升级：
 * 1. GPU 6 重子帧快门运动模糊累加器（WebGLRenderTarget 池复用），彻底消除高速运动频闪；
 * 2. 光学景深散景 + SDF 圆角拍立得着色器 + 迪士尼错峰空气阻尼物理 + 护脸马鞍轨道；
 * 3. 真实 WebGL 桶形鱼眼畸变 + 屏幕摩尔纹 + 径向色散 + 滑动荧光笔 + 半透毛玻璃终端着色器；
 * 4. 丁达尔旋焦全时域持续微推镜与光束呼吸，消除尾段冻结死帧。
 */
(function (global) {
  "use strict";

  const getK = () => global.KouboStage || {};
  const getH = () => (getK().helpers || {});
  function clamp(v, lo, hi) { return v < lo ? lo : v > hi ? hi : v; }
  function pr(t, t0, t1) { return clamp((t - t0) / Math.max(0.0001, t1 - t0), 0, 1); }
  function easeOutCubic(x) { x = clamp(x, 0, 1); return 1 - Math.pow(1 - x, 3); }
  function easeInOutCubic(x) { x = clamp(x, 0, 1); return x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2; }
  function easeOutBack(x) { x = clamp(x, 0, 1); const c1 = 1.70158; const c3 = c1 + 1; return 1 + c3 * Math.pow(x - 1, 3) + c1 * Math.pow(x - 1, 2); }
  function easeOutExpo(x) { x = clamp(x, 0, 1); return x >= 1 ? 1 : 1 - Math.pow(2, -10 * x); }
  function easeOutQuint(x) { x = clamp(x, 0, 1); return 1 - Math.pow(1 - x, 5); }
  function easeInQuint(x) { x = clamp(x, 0, 1); return x * x * x * x * x; }
  function easeSpringSoft(x) {
    x = clamp(x, 0, 1);
    return x >= 1 ? 1 : 1 - Math.exp(-6.8 * x) * Math.cos(8.2 * x) * (1 - x * 0.2);
  }
  function lerp(a, b, u) { return a + (b - a) * u; }

  let _depthPass = "all"; // 'all' | 'back' | 'front'
  function setDepthPass(mode) {
    _depthPass = (mode === "back" || mode === "front") ? mode : "all";
    document.documentElement.dataset.kouboDepthPass = _depthPass;
  }
  function getDepthPass() {
    return _depthPass;
  }

  function resolveUrl(raw) {
    if (!raw || typeof raw !== "string") return "";
    const H = getH();
    if (typeof H.resolveAssetSrc === "function") return H.resolveAssetSrc(raw);
    const s = raw.trim();
    if (/^(data:|https?:|file:|blob:)/i.test(s)) return s;
    if (/^[a-zA-Z]:[\\/]/.test(s)) return "file:///" + s.replace(/\\/g, "/");
    const K = getK();
    const sb = typeof K.getStoryboard === "function" ? K.getStoryboard() : null;
    const base = sb && sb.meta && sb.meta.base_uri ? String(sb.meta.base_uri) : "";
    if (base) return (base.endsWith("/") ? base : base + "/") + s.replace(/^\.?[\\/]/, "").replace(/\\/g, "/");
    return s;
  }

  function getStageSize() {
    const layer = document.getElementById("scenes-layer");
    if (layer && layer.clientWidth > 0 && layer.clientHeight > 0) {
      const w = layer.clientWidth;
      const h = layer.clientHeight;
      return { w, h, isPortrait: h > w };
    }
    const cs = getComputedStyle(document.documentElement);
    const w = parseInt(cs.getPropertyValue("--stage-w"), 10) || 1920;
    const h = parseInt(cs.getPropertyValue("--stage-h"), 10) || 1080;
    return { w, h, isPortrait: h > w };
  }

  function disposeTransientScene(threeScene) {
    if (!threeScene || typeof threeScene.traverse !== "function") return;
    threeScene.traverse((obj) => {
      if (obj.geometry && typeof obj.geometry.dispose === "function") {
        obj.geometry.dispose();
      }
      if (obj.material) {
        const mats = Array.isArray(obj.material) ? obj.material : [obj.material];
        mats.forEach((m) => {
          if (!m) return;
          if (m.map && m.map.__transient && typeof m.map.dispose === "function") {
            m.map.dispose();
          }
          if (typeof m.dispose === "function") {
            m.dispose();
          }
        });
      }
    });
  }

  function getAestheticColors() {
    const K = getK();
    const sb = typeof K.getStoryboard === "function" ? K.getStoryboard() : {};
    const aes = String((sb && sb.meta && sb.meta.aesthetic) || document.documentElement.getAttribute("data-aesthetic") || "saas_violet").toLowerCase();
    const cs = getComputedStyle(document.documentElement);
    const readHex = (varName, fallback) => {
      const v = (cs.getPropertyValue(varName) || "").trim();
      return /^#[0-9a-fA-F]{3,8}$/.test(v) ? v : fallback;
    };
    const defaults = {
      saas_violet: { accent: "#8554E8", accent2: "#D6C2FF", warm: "#EAB308", bgDark: "#18171A", bgLight: "#FFFFFF" },
      editorial_mono: { accent: "#CC2E36", accent2: "#FF6B6B", warm: "#D4A857", bgDark: "#111111", bgLight: "#FAFAF7" },
      wallstreet_gold: { accent: "#E8B95B", accent2: "#C88A1E", warm: "#E8B95B", bgDark: "#141316", bgLight: "#FAF8F4" },
      cinema_atelier: { accent: "#E9C47F", accent2: "#B38032", warm: "#E9C47F", bgDark: "#0B0B0E", bgLight: "#F5F3EE" },
      cyber_prism: { accent: "#38BDF8", accent2: "#60A5FA", warm: "#F59E0B", bgDark: "#030917", bgLight: "#EFF4FB" },
      gallery_white: { accent: "#2155E7", accent2: "#7FA2FF", warm: "#7FA2FF", bgDark: "#16171E", bgLight: "#FFFFFF" },
      archival_paper: { accent: "#C29445", accent2: "#DE4A2B", warm: "#C29445", bgDark: "#1B1613", bgLight: "#ECEBE8" },
      midnight_blueprint: { accent: "#F5C45A", accent2: "#4C82FF", warm: "#F5C45A", bgDark: "#00030E", bgLight: "#F2F1F1" },
      porcelain_jade: { accent: "#2FD4A8", accent2: "#03A27D", warm: "#2FD4A8", bgDark: "#091020", bgLight: "#F2F6F8" },
      warm_studio: { accent: "#E3B25A", accent2: "#B27717", warm: "#E3B25A", bgDark: "#1E1A16", bgLight: "#F3ECDF" },
    };
    const base = Object.assign({}, defaults[aes] || defaults.saas_violet);
    base.accent = readHex("--th-dark-accent", readHex("--aes-accent", base.accent));
    base.accent2 = readHex("--th-light-accent", base.accent2);
    base.bgDark = readHex("--th-dark-bg", base.bgDark);
    base.bgLight = readHex("--th-light-bg", base.bgLight);
    return base;
  }

  function isTransparentMode() {
    return document.documentElement.classList.contains("koubo-bg-transparent") || _depthPass !== "all";
  }

  /* ==================== 全局双槽 WebGLRenderer + 6 重快门累加池 ==================== */
  const _rendererPool = [null, null];
  let _studioEnvMap = null;
  const _texCache = new Map();
  const _procCache = new Map();
  const _SHUTTER_SAMPLES = 6;

  function getRendererSlot(slotIdx) {
    const idx = slotIdx ? 1 : 0;
    const { w, h } = getStageSize();
    let entry = _rendererPool[idx];
    if (!entry && typeof global.THREE !== "undefined") {
      const THREE = global.THREE;
      const canvas = document.createElement("canvas");
      canvas.className = "koubo-webgl-canvas";
      canvas.style.cssText = "position:absolute;inset:0;width:100%;height:100%;display:block;pointer-events:none;";
      const renderer = new THREE.WebGLRenderer({
        canvas,
        antialias: true,
        alpha: true,
        premultipliedAlpha: true,
        powerPreference: "high-performance",
        preserveDrawingBuffer: true,
      });
      renderer.setPixelRatio(1);
      renderer.setSize(w, h, false);
      renderer.outputColorSpace = THREE.SRGBColorSpace;
      renderer.toneMapping = THREE.ACESFilmicToneMapping;
      renderer.toneMappingExposure = 1.06;
      entry = { renderer, canvas, w, h, shutter: null };
      _rendererPool[idx] = entry;
    }
    if (entry && (entry.w !== w || entry.h !== h)) {
      entry.renderer.setSize(w, h, false);
      entry.w = w;
      entry.h = h;
      if (entry.shutter) {
        entry.shutter.rts.forEach((rt) => rt.setSize(w, h));
      }
    }
    return entry;
  }

  function ensureShutterPipeline(slot) {
    const THREE = global.THREE;
    const { w, h } = slot;
    if (!slot.shutter) {
      const rts = [];
      for (let i = 0; i < _SHUTTER_SAMPLES; i++) {
        rts.push(new THREE.WebGLRenderTarget(w, h, {
          minFilter: THREE.LinearFilter,
          magFilter: THREE.LinearFilter,
          format: THREE.RGBAFormat,
          type: THREE.UnsignedByteType,
          depthBuffer: true,
          stencilBuffer: false,
        }));
      }
      const accumMat = new THREE.ShaderMaterial({
        uniforms: {
          uSub0: { value: rts[0].texture },
          uSub1: { value: rts[1].texture },
          uSub2: { value: rts[2].texture },
          uSub3: { value: rts[3].texture },
          uSub4: { value: rts[4].texture },
          uSub5: { value: rts[5].texture },
        },
        vertexShader: `
          varying vec2 vUv;
          void main() { vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }
        `,
        fragmentShader: `
          uniform sampler2D uSub0;
          uniform sampler2D uSub1;
          uniform sampler2D uSub2;
          uniform sampler2D uSub3;
          uniform sampler2D uSub4;
          uniform sampler2D uSub5;
          varying vec2 vUv;
          void main() {
            vec4 sum =
              texture2D(uSub0, vUv) * 0.14 +
              texture2D(uSub1, vUv) * 0.15 +
              texture2D(uSub2, vUv) * 0.16 +
              texture2D(uSub3, vUv) * 0.17 +
              texture2D(uSub4, vUv) * 0.18 +
              texture2D(uSub5, vUv) * 0.20;
            gl_FragColor = sum;
          }
        `,
        transparent: true,
        blending: THREE.NoBlending,
        depthTest: false,
        depthWrite: false,
      });
      const accumScene = new THREE.Scene();
      const accumCam = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);
      const quad = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), accumMat);
      accumScene.add(quad);
      slot.shutter = { rts, accumScene, accumCam, accumMat };
    }
    return slot.shutter;
  }

  /**
   * 在 [t - shutterSec, t] 时间窗口内渲染 6 个子帧并做加权快门运动模糊累加输出。
   */
  function renderWithShutterBlur(slot, threeScene, camera, updatePoseFn, t, shutterSec) {
    const { renderer } = slot;
    const span = shutterSec != null ? Number(shutterSec) : 0.022;
    if (span <= 0.001) {
      updatePoseFn(t);
      renderer.setRenderTarget(null);
      renderer.setClearColor(0x000000, 0);
      renderer.clear();
      renderer.render(threeScene, camera);
      return;
    }
    const sh = ensureShutterPipeline(slot);
    for (let s = 0; s < _SHUTTER_SAMPLES; s++) {
      const frac = s / (_SHUTTER_SAMPLES - 1); // 0 .. 1
      const tSub = Math.max(0, t - span * (1.0 - frac));
      updatePoseFn(tSub);
      renderer.setRenderTarget(sh.rts[s]);
      renderer.setClearColor(0x000000, 0);
      renderer.clear();
      renderer.render(threeScene, camera);
    }
    renderer.setRenderTarget(null);
    renderer.setClearColor(0x000000, 0);
    renderer.clear();
    renderer.render(sh.accumScene, sh.accumCam);
  }

  function getStudioEnvMap(renderer) {
    if (_studioEnvMap || typeof global.THREE === "undefined") return _studioEnvMap;
    const THREE = global.THREE;
    const pmrem = new THREE.PMREMGenerator(renderer);
    pmrem.compileEquirectangularShader();
    const envScene = new THREE.Scene();
    envScene.background = new THREE.Color(0x0c0f16);

    const topBox = new THREE.Mesh(
      new THREE.PlaneGeometry(14, 14),
      new THREE.MeshBasicMaterial({ color: new THREE.Color(2.4, 2.35, 2.25), side: THREE.DoubleSide })
    );
    topBox.position.set(0, 6.5, 1.5);
    topBox.rotation.x = Math.PI * 0.5;
    envScene.add(topBox);

    const leftRim = new THREE.Mesh(
      new THREE.PlaneGeometry(10, 8),
      new THREE.MeshBasicMaterial({ color: new THREE.Color(0.85, 1.35, 2.3), side: THREE.DoubleSide })
    );
    leftRim.position.set(-7.5, 1.8, 1.0);
    leftRim.rotation.y = Math.PI * 0.5;
    envScene.add(leftRim);

    const rightFill = new THREE.Mesh(
      new THREE.PlaneGeometry(10, 8),
      new THREE.MeshBasicMaterial({ color: new THREE.Color(1.45, 1.05, 2.15), side: THREE.DoubleSide })
    );
    rightFill.position.set(7.5, 1.2, 2.0);
    rightFill.rotation.y = -Math.PI * 0.5;
    envScene.add(rightFill);

    const floorBounce = new THREE.Mesh(
      new THREE.PlaneGeometry(18, 18),
      new THREE.MeshBasicMaterial({ color: new THREE.Color(0.22, 0.24, 0.30), side: THREE.DoubleSide })
    );
    floorBounce.position.set(0, -5.5, 0);
    floorBounce.rotation.x = -Math.PI * 0.5;
    envScene.add(floorBounce);

    _studioEnvMap = pmrem.fromScene(envScene, 0.04).texture;
    pmrem.dispose();
    return _studioEnvMap;
  }

  /* ==================== 同步贴图与程序化质感纹理工厂 ==================== */
  function createFallbackPhotoTexture(seed, accentHex) {
    const key = `art:${seed}:${accentHex || ""}`;
    if (_procCache.has(key)) return _procCache.get(key);
    const THREE = global.THREE;
    const cv = document.createElement("canvas");
    cv.width = 720;
    cv.height = 460;
    const ctx = cv.getContext("2d");

    const palettes = [
      ["#1B3B2B", "#6BA368", "#F4D58D"],
      ["#1D2B44", "#5B84B1", "#E5C185"],
      ["#2C223B", "#7C4DFF", "#C4B5FD"],
      ["#1F362C", "#4E8D69", "#DDE7C7"],
      ["#2E261C", "#A47E4F", "#F3DDA2"],
      ["#192338", "#38BDF8", "#BAE6FD"],
    ];
    const pal = palettes[Math.abs(seed) % palettes.length];
    const g = ctx.createLinearGradient(0, 0, cv.width, cv.height);
    g.addColorStop(0, pal[0]);
    g.addColorStop(0.55, pal[1]);
    g.addColorStop(1, pal[2]);
    ctx.fillStyle = g;
    ctx.fillRect(0, 0, cv.width, cv.height);

    for (let i = 0; i < 14; i++) {
      const rx = ((Math.sin(seed * 17.3 + i * 9.1) * 0.5 + 0.5)) * cv.width;
      const ry = ((Math.cos(seed * 11.7 + i * 5.3) * 0.5 + 0.5)) * cv.height;
      const rr = 60 + ((seed * 31 + i * 47) % 140);
      const rg = ctx.createRadialGradient(rx, ry, 0, rx, ry, rr);
      rg.addColorStop(0, "rgba(255, 248, 225, 0.34)");
      rg.addColorStop(1, "rgba(255, 248, 225, 0)");
      ctx.fillStyle = rg;
      ctx.beginPath();
      ctx.arc(rx, ry, rr, 0, Math.PI * 2);
      ctx.fill();
    }
    ctx.fillStyle = "rgba(8, 12, 10, 0.38)";
    ctx.beginPath();
    ctx.moveTo(0, cv.height);
    ctx.lineTo(0, cv.height * 0.68);
    ctx.quadraticCurveTo(cv.width * 0.35, cv.height * 0.50, cv.width * 0.65, cv.height * 0.72);
    ctx.lineTo(cv.width, cv.height * 0.56);
    ctx.lineTo(cv.width, cv.height);
    ctx.closePath();
    ctx.fill();

    const tex = new THREE.CanvasTexture(cv);
    tex.colorSpace = THREE.SRGBColorSpace;
    tex.anisotropy = 8;
    tex.needsUpdate = true;
    _procCache.set(key, tex);
    return tex;
  }

  function getTextureForUrl(rawUrl, fallbackSeed) {
    const THREE = global.THREE;
    const url = resolveUrl(rawUrl);
    if (!url) return createFallbackPhotoTexture(fallbackSeed || 0);
    if (_texCache.has(url)) {
      const cached = _texCache.get(url);
      if (cached && cached.image && cached.image.complete && cached.image.naturalWidth > 0 && !cached.__uploaded) {
        cached.needsUpdate = true;
        cached.__uploaded = true;
      }
      return cached;
    }

    const preMap = global.__KOUBO_PRELOADED_IMGS || {};
    let img = preMap[url];
    if (!img) {
      const allImgs = Array.from(document.images || []);
      img = allImgs.find((im) => im.src === url);
    }
    if (!img) {
      img = new Image();
      img.src = url;
      const bin = document.getElementById("koubo-preload-bin");
      if (bin) bin.appendChild(img);
    }
    if (img.complete && img.naturalWidth > 0) {
      const tex = new THREE.Texture(img);
      tex.colorSpace = THREE.SRGBColorSpace;
      tex.anisotropy = 8;
      tex.needsUpdate = true;
      tex.__uploaded = true;
      _texCache.set(url, tex);
      return tex;
    }
    const tex = createFallbackPhotoTexture(fallbackSeed || 0);
    img.addEventListener("load", () => {
      const realTex = new THREE.Texture(img);
      realTex.colorSpace = THREE.SRGBColorSpace;
      realTex.anisotropy = 8;
      realTex.needsUpdate = true;
      realTex.__uploaded = true;
      _texCache.set(url, realTex);
    }, { once: true });
    return tex;
  }

  function makeRoundedRectPath(ctx, x, y, w, h, r) {
    const rad = Math.min(r, w * 0.5, h * 0.5);
    ctx.beginPath();
    ctx.moveTo(x + rad, y);
    ctx.lineTo(x + w - rad, y);
    ctx.quadraticCurveTo(x + w, y, x + w, y + rad);
    ctx.lineTo(x + w, y + h - rad);
    ctx.quadraticCurveTo(x + w, y + h, x + w - rad, y + h);
    ctx.lineTo(x + rad, y + h);
    ctx.quadraticCurveTo(x, y + h, x, y + h - rad);
    ctx.lineTo(x, y + rad);
    ctx.quadraticCurveTo(x, y, x + rad, y);
    ctx.closePath();
  }

  function wrapSceneNode(scene, t, extraClass, renderFn) {
    const root = document.createElement("div");
    const isLight = scene.theme === "light";
    const d = scene.data || {};
    root.className =
      "scene-node koubo-3d-root " +
      (isLight ? "is-light-scene" : "is-dark-scene") +
      (d.layout === "right" ? " is-right-stage" : "") +
      (extraClass ? " " + extraClass : "");
    root.style.cssText = "position:absolute;inset:0;pointer-events:none;overflow:hidden;";

    const dur = Math.max(0.2, scene.end - scene.start);
    const fadeIn = scene.template === "ar_spatial_orbit_3d" ? 0.06 : Math.min(0.16, dur * 0.14);
    const noFadeOut = Boolean(d.no_fade_out) || (scene.template === "ar_spatial_orbit_3d" && Boolean(d.portal_out));
    const fadeOut = noFadeOut ? 0.0 : Math.min(0.14, dur * 0.12);
    let op = 1.0;
    if (t < scene.start + fadeIn) op = clamp((t - scene.start) / Math.max(0.01, fadeIn), 0, 1);
    else if (fadeOut > 0.001 && t > scene.end - fadeOut) op = clamp((scene.end - t) / Math.max(0.01, fadeOut), 0, 1);
    root.style.opacity = op.toFixed(3);

    renderFn(root);
    return root;
  }

  /* ==================== 1. ar_spatial_orbit_3d ==================== */
  /* 对标复刻 0-4.8s：GPU 6重快门模糊 + GLSL光学散景圆角拍立得 + 迪士尼错峰阻尼物理 + 护脸轨道 */
  const _POLAROID_VERT = `
    varying vec2 vUv;
    void main() {
      vUv = uv;
      gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
    }
  `;

  const _POLAROID_FRAG = `
    uniform sampler2D uTex;
    uniform float uBlur;
    uniform float uShade;
    uniform float uOpacity;
    uniform float uSheen;
    varying vec2 vUv;

    float sdRoundBox(vec2 p, vec2 b, float r) {
      vec2 q = abs(p) - b + r;
      return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - r;
    }

    vec3 sampleBokeh(vec2 uv, float radius) {
      if (radius <= 0.0005) return texture2D(uTex, uv).rgb;
      vec3 acc = texture2D(uTex, uv).rgb * 0.20;
      for (int k = 0; k < 8; k++) {
        float ang = float(k) * 0.78539816;
        vec2 off = vec2(cos(ang), sin(ang)) * radius;
        acc += texture2D(uTex, clamp(uv + off, 0.004, 0.996)).rgb * 0.10;
      }
      return acc;
    }

    void main() {
      vec2 p = vUv - 0.5;
      float dOuter = sdRoundBox(p, vec2(0.495, 0.495), 0.042);
      float frameAlpha = 1.0 - smoothstep(-0.008, 0.008, dOuter);
      if (frameAlpha < 0.01) discard;

      // 内嵌相片区（白瓷拍立得边框）
      float dInner = sdRoundBox(p, vec2(0.440, 0.415), 0.020);
      float photoMask = 1.0 - smoothstep(-0.006, 0.006, dInner);

      vec2 pUv = clamp((vUv - vec2(0.060, 0.085)) / vec2(0.880, 0.830), 0.002, 0.998);
      vec3 photoCol = sampleBokeh(pUv, uBlur * 0.022);

      // 瓷白边框微高光与内阴影
      float innerEdge = smoothstep(0.0, 0.018, dInner);
      vec3 frameCol = mix(vec3(0.84, 0.85, 0.87), vec3(0.96, 0.965, 0.975), innerEdge);
      float sheenBand = exp(-pow((vUv.x + vUv.y - 1.0 - uSheen) * 3.8, 2.0)) * 0.08;
      frameCol += sheenBand;

      vec3 col = mix(frameCol, photoCol, photoMask) * uShade;
      float alpha = frameAlpha * uOpacity;
      gl_FragColor = vec4(col * alpha, alpha);
    }
  `;

  function buildCurvedPolaroidGeo(w, h, bend) {
    const geo = new THREE.PlaneGeometry(w, h, 14, 8);
    const pos = geo.attributes.position;
    for (let i = 0; i < pos.count; i++) {
      const x = pos.getX(i);
      const nx = x / (w * 0.5);
      pos.setZ(i, bend * (1.0 - nx * nx));
    }
    geo.computeVertexNormals();
    return geo;
  }

  function renderArSpatialOrbit3d(scene, t) {
    const d = scene.data || {};
    const slot = getRendererSlot(0);
    if (!slot || typeof global.THREE === "undefined") {
      return document.createElement("div");
    }
    const THREE = global.THREE;
    const { canvas } = slot;
    const { w, h, isPortrait } = getStageSize();

    return wrapSceneNode(scene, t, "koubo-3d-ar-orbit", (root) => {
      const dt = Math.max(0, t - scene.start);
      const dur = Math.max(0.6, scene.end - scene.start);
      const pass = getDepthPass(); // 'all' | 'back' | 'front'

      const threeScene = new THREE.Scene();
      const camera = new THREE.PerspectiveCamera(isPortrait ? 46 : 38, w / h, 0.1, 60);
      camera.position.set(0, 0.02, isPortrait ? 6.8 : 5.6);
      camera.lookAt(0, -0.06, 0);

      const rawCards = Array.isArray(d.cards) && d.cards.length ? d.cards : [];
      const rawImgs = Array.isArray(d.images) && d.images.length ? d.images : [];
      const count = clamp(Number(d.card_count) || Math.max(8, rawCards.length || rawImgs.length || 9), 6, 12);
      const textures = [];
      for (let i = 0; i < count; i++) {
        const cItem = rawCards.length ? rawCards[i % rawCards.length] : null;
        const imgUrl = (cItem && (cItem.image || cItem.src)) || (rawImgs.length ? rawImgs[i % rawImgs.length] : "") || d.image || "";
        textures.push(getTextureForUrl(imgUrl, i + 1));
      }

      const rx = Number(d.orbit_radius) || (isPortrait ? 1.88 : 2.86);
      const rz = rx * 0.58;
      const burstOriginY = d.burst_origin_y != null ? Number(d.burst_origin_y) : -0.44;
      const portalEnabled = Boolean(d.portal_out);
      const portalStart = Math.max(1.2, dur - 0.58);

      const cardGeo = buildCurvedPolaroidGeo(0.84, 0.56, 0.028);
      const cardEntries = [];

      for (let i = 0; i < count; i++) {
        const mat = new THREE.ShaderMaterial({
          vertexShader: _POLAROID_VERT,
          fragmentShader: _POLAROID_FRAG,
          uniforms: {
            uTex: { value: textures[i] },
            uBlur: { value: 0.0 },
            uShade: { value: 1.0 },
            uOpacity: { value: 1.0 },
            uSheen: { value: 0.0 },
          },
          transparent: true,
          side: THREE.DoubleSide,
          depthWrite: true,
        });
        const mesh = new THREE.Mesh(cardGeo, mat);
        threeScene.add(mesh);
        cardEntries.push({ i, mesh, mat });
      }

      // 3D AR 胶囊标牌（仅在 'all' 或 'front' 通道绘制）
      const badgeText = String(d.badge_text || "").trim();
      const badgeAtRel = d.badge_at != null ? (Number(d.badge_at) >= scene.start ? Number(d.badge_at) - scene.start : Number(d.badge_at)) : Math.min(2.5, dur * 0.52);
      let badgeMesh = null;
      let badgeMat = null;
      if (badgeText && (pass === "all" || pass === "front")) {
        const bCv = document.createElement("canvas");
        bCv.width = 1024;
        bCv.height = 224;
        const bCtx = bCv.getContext("2d");
        bCtx.clearRect(0, 0, bCv.width, bCv.height);

        bCtx.save();
        bCtx.shadowColor = "rgba(0, 0, 0, 0.34)";
        bCtx.shadowBlur = 26;
        bCtx.shadowOffsetY = 10;
        makeRoundedRectPath(bCtx, 28, 28, 968, 160, 80);
        bCtx.fillStyle = "rgba(252, 253, 255, 0.97)";
        bCtx.fill();
        bCtx.restore();

        // 左侧深色圆徽 + 高精矢量星芒/分支符号
        bCtx.fillStyle = "#16181E";
        bCtx.beginPath();
        bCtx.arc(108, 108, 46, 0, Math.PI * 2);
        bCtx.fill();

        bCtx.strokeStyle = "#FFFFFF";
        bCtx.fillStyle = "#FFFFFF";
        bCtx.lineWidth = 6;
        bCtx.lineCap = "round";
        // 绘制简洁 Git 分支 / 终端徽章矢量图
        bCtx.beginPath();
        bCtx.arc(96, 94, 7, 0, Math.PI * 2);
        bCtx.arc(96, 124, 7, 0, Math.PI * 2);
        bCtx.arc(122, 108, 7, 0, Math.PI * 2);
        bCtx.fill();
        bCtx.beginPath();
        bCtx.moveTo(96, 94);
        bCtx.lineTo(96, 124);
        bCtx.moveTo(96, 120);
        bCtx.quadraticCurveTo(116, 120, 122, 108);
        bCtx.stroke();

        const slashIdx = badgeText.indexOf("/");
        bCtx.textAlign = "left";
        bCtx.textBaseline = "middle";
        let tx = 186;
        if (slashIdx > 0) {
          const leftPart = badgeText.slice(0, slashIdx + 1);
          const rightPart = badgeText.slice(slashIdx + 1);
          bCtx.font = "500 48px 'Segoe UI', 'Microsoft YaHei', sans-serif";
          bCtx.fillStyle = "#6B7280";
          bCtx.fillText(leftPart, tx, 110);
          tx += bCtx.measureText(leftPart).width + 2;
          bCtx.font = "800 50px 'Segoe UI', 'Microsoft YaHei', sans-serif";
          bCtx.fillStyle = "#0F172A";
          bCtx.fillText(rightPart, tx, 110);
        } else {
          bCtx.font = "800 50px 'Segoe UI', 'Microsoft YaHei', sans-serif";
          bCtx.fillStyle = "#0F172A";
          bCtx.fillText(badgeText, tx, 110);
        }

        const bTex = new THREE.CanvasTexture(bCv);
        bTex.__transient = true;
        bTex.colorSpace = THREE.SRGBColorSpace;
        bTex.anisotropy = 8;
        bTex.needsUpdate = true;

        badgeMat = new THREE.MeshBasicMaterial({
          map: bTex,
          transparent: true,
          opacity: 0.0,
          depthTest: false,
        });
        badgeMesh = new THREE.Mesh(new THREE.PlaneGeometry(1.66, 0.36), badgeMat);
        badgeMesh.renderOrder = 200;
        threeScene.add(badgeMesh);
      }

      function evalOrbitPose(tSub) {
        const subPortalP = portalEnabled ? pr(tSub, portalStart, Math.max(portalStart + 0.15, dur - 0.05)) : 0;
        const listWithZ = [];

        cardEntries.forEach(({ i, mesh, mat }) => {
          // 错峰发车 + 指数空气阻尼旋转（爆发迅猛 → 丝滑刹停入轨慢漂）
          const delay = i * 0.036;
          const tau = Math.max(0, tSub - delay);
          const burstR = 1.0 - Math.exp(-5.4 * tau);
          const phase0 = (i / count) * Math.PI * 2 + 0.42;
          const theta = phase0 + 1.55 * (1.0 - Math.exp(-2.15 * tau)) + 0.24 * tau;
          const omega = 1.55 * 2.15 * Math.exp(-2.15 * tau) + 0.24;

          const sinT = Math.sin(theta);
          const cosT = Math.cos(theta);
          // 护脸马鞍轨道：前方(sinT>0)下沉至胸口手部高度，两侧扬起，后方肩后掠过，绝不遮脸
          const frontDrop = Math.max(0, sinT) * -0.58;
          const waveY = Math.sin(phase0 * 2.0 + tSub * 0.95) * 0.16;
          const targetX = cosT * rx;
          const targetZ = sinT * rz - 0.10;
          const targetY = -0.16 + frontDrop + waveY;

          let cx = lerp(0.0, targetX, burstR);
          let cy = lerp(burstOriginY, targetY, burstR);
          let cz = lerp(0.45, targetZ, burstR);

          let rotY = -cosT * 0.42 + Math.sin(phase0) * 0.14;
          let rotX = sinT * 0.12;
          let rotZ = Math.cos(phase0 + tSub * 0.8) * 0.08 + cosT * Math.min(0.28, omega * 0.10);
          let scale = lerp(0.16, 1.0, burstR);

          // 第 0 张在末尾做“微后撤蓄力 -> 穿屏推进”转场，末尾 0.05s 彻底铺满全屏
          if (i === 0 && subPortalP > 0.001) {
            if (subPortalP < 0.18) {
              const anti = easeInOutCubic(subPortalP / 0.18);
              scale = lerp(scale, 0.88, anti);
              cz = lerp(cz, cz - 0.22, anti);
            } else {
              const rush = easeInOutCubic((subPortalP - 0.18) / 0.82);
              cx = lerp(cx, 0.0, rush);
              cy = lerp(cy, 0.02, rush);
              cz = lerp(cz, 5.06, rush);
              rotX = lerp(rotX, 0.0, rush);
              rotY = lerp(rotY, 0.0, rush);
              rotZ = lerp(rotZ, 0.0, rush);
              scale = lerp(0.88, isPortrait ? 3.2 : 3.6, rush);
            }
          }

          const isBehind = cz < -0.02;
          if ((pass === "back" && !isBehind) || (pass === "front" && isBehind)) {
            mesh.visible = false;
            return;
          }
          mesh.visible = true;
          mesh.position.set(cx, cy, cz);
          mesh.rotation.set(rotX, rotY, rotZ);
          mesh.scale.setScalar(scale);

          const focalDist = Math.abs(cz - 0.85);
          const bokeh = (i === 0 && subPortalP > 0.18)
            ? lerp(clamp(focalDist * 0.26, 0, 1.0), 0.0, easeOutCubic((subPortalP - 0.18) / 0.5))
            : clamp(focalDist * 0.26, 0.0, 1.0);
          const shade = isBehind ? clamp(0.86 + cz * 0.06, 0.58, 0.90) : 1.0;

          mat.uniforms.uBlur.value = bokeh;
          mat.uniforms.uShade.value = shade;
          mat.uniforms.uOpacity.value = clamp(burstR * 2.5, 0, 1);
          mat.uniforms.uSheen.value = Math.sin(tSub * 1.6 + i) * 0.45;
          listWithZ.push({ mesh, cz });
        });

        // 严格按 Z 轴从远到近排序，避免圆角透明卡片互遮错序
        listWithZ.sort((a, b) => a.cz - b.cz);
        listWithZ.forEach((item, orderIdx) => { item.mesh.renderOrder = orderIdx + 1; });

        if (badgeMesh && badgeMat) {
          if (tSub >= badgeAtRel && subPortalP < 0.35) {
            const bp = easeOutBack(pr(tSub, badgeAtRel, badgeAtRel + 0.34));
            const bFadeOut = 1.0 - pr(subPortalP, 0.05, 0.28);
            const bx = d.badge_x != null ? Number(d.badge_x) : (isPortrait ? -0.35 : -1.04);
            const by = d.badge_y != null ? Number(d.badge_y) : (isPortrait ? 0.85 : 0.66);
            badgeMesh.visible = true;
            badgeMesh.position.set(bx, by + Math.sin(tSub * 2.2) * 0.022, 1.58);
            badgeMesh.rotation.set(-0.03, 0.14, 0.05);
            badgeMesh.scale.setScalar(bp * (isPortrait ? 0.78 : 0.92));
            badgeMat.opacity = clamp(bp * bFadeOut, 0, 1);
          } else {
            badgeMesh.visible = false;
          }
        }
      }

      // 6 重快门采样模糊渲染（穿屏推进极速段收窄快门角避免离散条纹）
      const orbitShutter = portalEnabled && dt >= portalStart ? 0.005 : 0.024;
      renderWithShutterBlur(slot, threeScene, camera, evalOrbitPose, dt, orbitShutter);

      const copyCanvas = document.createElement("canvas");
      copyCanvas.width = w;
      copyCanvas.height = h;
      copyCanvas.style.cssText = "position:absolute;inset:0;width:100%;height:100%;display:block;";
      copyCanvas.getContext("2d").drawImage(canvas, 0, 0);
      disposeTransientScene(threeScene);
      root.appendChild(copyCanvas);
    });
  }

  /* ==================== 2. vision_curved_terminal_3d ==================== */
  /* 对标复刻 22.6-28.5s：WebGL 桶形鱼眼畸变 + 屏幕摩尔纹 + 径向色散 + 滑动荧光笔 + 半透毛玻璃 */
  const _FISHEYE_TERM_VERT = `
    varying vec2 vUv;
    void main() {
      vUv = uv;
      gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
    }
  `;

  const _FISHEYE_TERM_FRAG = `
    uniform sampler2D uTex;
    uniform sampler2D uBgTex;
    uniform float uHasBg;
    uniform float uTransparent;
    uniform float uAspect;
    uniform vec2 uFocus;
    uniform float uZoom;
    uniform float uStrength;
    uniform float uMoireIntensity;
    uniform float uFlash;
    uniform float uTime;
    varying vec2 vUv;

    void main() {
      // 1. 桶形鱼眼畸变 + 动态焦点推轨（对标 vibe-motion/fisheye-motion）
      vec2 p = vUv - uFocus;
      p.x *= uAspect;
      float r2 = dot(p, p);
      vec2 pd = p * (1.0 + uStrength * r2) / uZoom;
      pd.x /= uAspect;
      vec2 suv = uFocus + pd;

      bool inside = suv.x >= 0.001 && suv.x <= 0.999 && suv.y >= 0.001 && suv.y <= 0.999;
      vec4 term = vec4(0.0);
      if (inside) {
        // 边缘光学色散 (Chromatic Aberration) + 移轴浅景深轻微柔焦
        float edgeDist = clamp(r2 * 1.45, 0.0, 1.0);
        vec2 caOff = (suv - 0.5) * edgeDist * 0.0042;
        vec4 sC = texture2D(uTex, suv);
        float sR = texture2D(uTex, clamp(suv + caOff, 0.001, 0.999)).r;
        float sB = texture2D(uTex, clamp(suv - caOff, 0.001, 0.999)).b;
        term = vec4(sR, sC.g, sB, sC.a);

        // 屏幕像素干涉摩尔纹
        float ang = 0.24;
        float s = sin(ang), c = cos(ang);
        float srcCoord = -s * suv.x * uAspect + c * suv.y;
        float scrCoord = -s * vUv.x * uAspect + c * vUv.y;
        float l1 = sin(srcCoord * 240.0);
        float l2 = sin(scrCoord * 250.8 + 1.3);
        float moire = mix(0.5 + 0.5 * l1, 0.5 + 0.5 * l1 * l2, 0.65);
        term.rgb *= 1.0 - uMoireIntensity * moire;
      }

      // 边缘光学暗角
      vec2 q = (vUv - 0.5) * vec2(uAspect, 1.0);
      float vig = 1.0 - smoothstep(0.45, 1.05, length(q)) * 0.42;

      if (uTransparent > 0.5) {
        // 半透明毛玻璃叠层模式：直接透出底层 bg_dim 真实动态视频
        vec3 col = term.rgb * vig;
        float a = term.a;
        if (uFlash > 0.005) {
          vec3 sunGlow = vec3(1.0, 0.94, 0.78) * uFlash * 0.82;
          col = 1.0 - (1.0 - col) * (1.0 - sunGlow);
          a = max(a, uFlash * 0.72);
        }
        gl_FragColor = vec4(col, a);
        return;
      }

      // 独立渲染模式：将半透终端叠在流动暖阳树影散景层上
      vec3 bgCol = vec3(0.06, 0.07, 0.05);
      if (uHasBg > 0.5) {
        vec2 bUv = (vUv - 0.5) * 0.92 + 0.5 + vec2(sin(uTime * 0.25) * 0.015, cos(uTime * 0.20) * 0.010);
        bgCol = texture2D(uBgTex, clamp(bUv, 0.002, 0.998)).rgb * 0.65;
      }
      vec3 comp = mix(bgCol, term.rgb, term.a) * vig;
      if (uFlash > 0.005) {
        vec3 sunGlow = vec3(1.0, 0.94, 0.78) * uFlash * 0.85;
        comp = 1.0 - (1.0 - comp) * (1.0 - sunGlow);
      }
      gl_FragColor = vec4(comp, 1.0);
    }
  `;

  function createDynamicBokehBackdropTex(dt) {
    const THREE = global.THREE;
    const cv = document.createElement("canvas");
    cv.width = 640;
    cv.height = 360;
    const bctx = cv.getContext("2d");
    bctx.fillStyle = "#11130C";
    bctx.fillRect(0, 0, 640, 360);
    const g = bctx.createRadialGradient(320 + Math.sin(dt * 0.4) * 28, 130, 20, 320, 180, 420);
    g.addColorStop(0, "rgba(196, 174, 98, 0.56)");
    g.addColorStop(0.45, "rgba(74, 88, 48, 0.46)");
    g.addColorStop(1, "rgba(10, 12, 10, 0.96)");
    bctx.fillStyle = g;
    bctx.fillRect(0, 0, 640, 360);
    for (let i = 0; i < 16; i++) {
      const bx = (Math.sin(i * 4.7 + dt * 0.35) * 0.42 + 0.5) * 640;
      const by = (Math.cos(i * 3.1 + dt * 0.26) * 0.38 + 0.46) * 360;
      const br = 32 + (i % 5) * 20;
      const rg = bctx.createRadialGradient(bx, by, 0, bx, by, br);
      rg.addColorStop(0, "rgba(255, 234, 165, 0.30)");
      rg.addColorStop(1, "rgba(255, 234, 165, 0)");
      bctx.fillStyle = rg;
      bctx.beginPath();
      bctx.arc(bx, by, br, 0, Math.PI * 2);
      bctx.fill();
    }
    const tex = new THREE.CanvasTexture(cv);
    tex.__transient = true;
    tex.colorSpace = THREE.SRGBColorSpace;
    tex.needsUpdate = true;
    return tex;
  }

  function renderVisionCurvedTerminal3d(scene, t) {
    const d = scene.data || {};
    const slot = getRendererSlot(0);
    if (!slot || typeof global.THREE === "undefined") return document.createElement("div");
    const THREE = global.THREE;
    const { canvas } = slot;
    const { w, h, isPortrait } = getStageSize();
    const pal = getAestheticColors();

    return wrapSceneNode(scene, t, "koubo-3d-vision-term", (root) => {
      const dt = Math.max(0, t - scene.start);
      const dur = Math.max(1.0, scene.end - scene.start);
      const transparentBg = isTransparentMode();

      // 构建 2400x1350 超清透明边缘终端 UI 画布（外围 alpha=0 透出底层实拍视频）
      const texCv = document.createElement("canvas");
      texCv.width = 2400;
      texCv.height = 1350;
      const ctx = texCv.getContext("2d");
      ctx.clearRect(0, 0, 2400, 1350);

      const wx = 170;
      const wy = 115;
      const ww = 2060;
      const wh = 1120;

      // 半透明烟熏磨砂玻璃终端底板（让底层树影视频隐约透出）
      ctx.save();
      ctx.shadowColor = "rgba(0, 0, 0, 0.55)";
      ctx.shadowBlur = 46;
      ctx.shadowOffsetY = 20;
      makeRoundedRectPath(ctx, wx, wy, ww, wh, 42);
      const bgGrad = ctx.createLinearGradient(wx, wy, wx + ww, wy + wh);
      bgGrad.addColorStop(0, "rgba(26, 26, 22, 0.72)");
      bgGrad.addColorStop(0.55, "rgba(18, 19, 16, 0.68)");
      bgGrad.addColorStop(1, "rgba(14, 15, 14, 0.76)");
      ctx.fillStyle = bgGrad;
      ctx.fill();
      ctx.restore();

      // 顶部柔和玻璃高光细边
      makeRoundedRectPath(ctx, wx, wy, ww, wh, 42);
      const rimGrad = ctx.createLinearGradient(wx, wy, wx + ww, wy);
      rimGrad.addColorStop(0, "rgba(255,255,255,0.20)");
      rimGrad.addColorStop(0.5, "rgba(255,246,214,0.44)");
      rimGrad.addColorStop(1, "rgba(255,255,255,0.12)");
      ctx.strokeStyle = rimGrad;
      ctx.lineWidth = 3.5;
      ctx.stroke();

      // macOS 红黄绿圆点 + 居中路径名
      ["#FF5F56", "#FFBD2E", "#27C93F"].forEach((col, i) => {
        ctx.fillStyle = col;
        ctx.beginPath();
        ctx.arc(wx + 66 + i * 38, wy + 54, 12.5, 0, Math.PI * 2);
        ctx.fill();
      });

      const winTitle = String(d.window_title || "~/workspace");
      ctx.fillStyle = "rgba(232, 236, 230, 0.72)";
      ctx.font = "500 30px 'Consolas', 'Microsoft YaHei', sans-serif";
      ctx.textAlign = "center";
      ctx.textBaseline = "middle";
      ctx.fillText(winTitle, wx + ww * 0.5, wy + 54);

      ctx.strokeStyle = "rgba(255,255,255,0.08)";
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.moveTo(wx + 28, wy + 106);
      ctx.lineTo(wx + ww - 28, wy + 106);
      ctx.stroke();

      const ctxInfo = String(d.context_info || "Ready · Live Agent");
      ctx.textAlign = "left";
      ctx.fillStyle = "rgba(220, 224, 218, 0.56)";
      ctx.font = "500 38px 'Consolas', 'Microsoft YaHei', sans-serif";
      ctx.fillText(`${winTitle}   ·   ${ctxInfo}`, wx + 64, wy + 178);

      // 输入框
      makeRoundedRectPath(ctx, wx + 54, wy + 242, ww - 108, 134, 18);
      ctx.fillStyle = "rgba(8, 9, 8, 0.38)";
      ctx.fill();
      ctx.strokeStyle = "rgba(255, 255, 255, 0.24)";
      ctx.lineWidth = 2.5;
      ctx.stroke();

      // 打字机 + 荧光笔从左向右丝滑刷过（对标原片 24.2s）
      const pfx = String(d.prompt_prefix != null ? d.prompt_prefix : "用 ");
      const skillTag = String(d.skill_tag || d.command || "auto-aividio/stage-3d");
      const sfx = String(d.prompt_suffix != null ? d.prompt_suffix : " 执行当前任务");
      const fullCmd = pfx + skillTag + sfx;
      const typeStart = 0.22;
      const typeDur = Math.min(dur * 0.44, 2.25);
      const typedFloat = clamp((dt - typeStart) / Math.max(0.2, typeDur), 0, 1) * fullCmd.length;
      const typedLen = Math.floor(typedFloat);

      const pfxShown = fullCmd.slice(0, Math.min(typedLen, pfx.length));
      const tagEndIdx = pfx.length + skillTag.length;
      const tagShown = typedLen > pfx.length ? fullCmd.slice(pfx.length, Math.min(typedLen, tagEndIdx)) : "";
      const sfxShown = typedLen > tagEndIdx ? fullCmd.slice(tagEndIdx, typedLen) : "";
      const tagDoneAt = typeStart + (tagEndIdx / Math.max(1, fullCmd.length)) * typeDur;
      const hlSwipeP = easeOutQuint(pr(dt, tagDoneAt, tagDoneAt + 0.34));

      ctx.font = "600 48px 'Consolas', 'Microsoft YaHei', sans-serif";
      ctx.textBaseline = "middle";
      let cxPos = wx + 92;
      const cyPos = wy + 309;
      ctx.fillStyle = "rgba(255,255,255,0.52)";
      ctx.fillText(">", cxPos, cyPos);
      cxPos += 46;

      if (pfxShown) {
        ctx.fillStyle = "#F1F5F9";
        ctx.fillText(pfxShown, cxPos, cyPos);
        cxPos += ctx.measureText(pfxShown).width + 6;
      }

      if (tagShown) {
        ctx.font = "700 46px 'Consolas', monospace";
        const tagW = ctx.measureText(tagShown).width;
        if (hlSwipeP > 0.01) {
          const pillColor = String(d.highlight_color || pal.warm || "#EAB308");
          const pillW = (tagW + 24) * hlSwipeP;
          ctx.save();
          makeRoundedRectPath(ctx, cxPos - 10, cyPos - 36, pillW, 72, 12);
          ctx.fillStyle = pillColor;
          ctx.fill();
          ctx.restore();

          // 未涂到部分黄字、已涂到部分深黑字
          ctx.fillStyle = "#FDE047";
          ctx.fillText(tagShown, cxPos + 2, cyPos + 1);
          ctx.save();
          ctx.beginPath();
          ctx.rect(cxPos - 10, cyPos - 40, pillW, 80);
          ctx.clip();
          ctx.fillStyle = "#111318";
          ctx.fillText(tagShown, cxPos + 2, cyPos + 1);
          ctx.restore();
          cxPos += tagW + 24;
        } else {
          ctx.fillStyle = "#FDE047";
          ctx.fillText(tagShown, cxPos, cyPos);
          cxPos += tagW + 4;
        }
      }

      if (sfxShown) {
        ctx.font = "600 48px 'Microsoft YaHei', sans-serif";
        ctx.fillStyle = "#F4F4F5";
        ctx.fillText(sfxShown, cxPos, cyPos);
        cxPos += ctx.measureText(sfxShown).width + 6;
      }

      if (dt >= typeStart && typedLen < fullCmd.length + 6 && Math.floor(dt * 3.2) % 2 === 0) {
        ctx.fillStyle = "#F8FAFC";
        ctx.fillRect(cxPos + 4, cyPos - 30, 4, 60);
      }

      // 步骤行平滑上浮滑入 + 60fps 连续进度条
      const steps = Array.isArray(d.steps) && d.steps.length
        ? d.steps
        : [
            { text: `安装 ${skillTag}`, status: "done" },
            { text: "渲染 3D 物理材质与光影通道", status: "progress", progress_total: 10 },
            { text: "完成 → 输出高定成片", status: "done" },
          ];
      const stepsBaseT = typeStart + typeDur + 0.08;
      const stepSpan = Math.max(0.42, (dur - stepsBaseT - 0.25) / Math.max(1, steps.length));

      steps.forEach((stItem, idx) => {
        const stAt = stepsBaseT + idx * stepSpan;
        const sp = easeOutQuint(pr(dt, stAt, stAt + 0.38));
        if (sp <= 0.01) return;
        const rowY = wy + 485 + idx * 132 + (1.0 - sp) * 24;
        ctx.save();
        ctx.globalAlpha = sp;

        const isDone = stItem.status === "done" || dt >= stAt + stepSpan * 0.72;
        ctx.fillStyle = isDone ? "#84CC16" : (pal.warm || "#EAB308");
        ctx.beginPath();
        ctx.arc(wx + 94, rowY, 9.5, 0, Math.PI * 2);
        ctx.fill();

        const labelStr = typeof stItem === "string" ? stItem : String(stItem.text || "");
        ctx.font = "500 42px 'Microsoft YaHei', 'Consolas', sans-serif";
        ctx.fillStyle = "#E5E7EB";
        ctx.fillText(labelStr, wx + 132, rowY);

        if (stItem && stItem.progress_total) {
          const total = Math.max(1, Number(stItem.progress_total));
          const prog = easeInOutCubic(pr(dt, stAt + 0.06, stAt + stepSpan * 0.94));
          const curNum = Math.max(1, Math.min(total, Math.round(prog * total)));
          const barX = wx + 920;
          const barW = 540;
          makeRoundedRectPath(ctx, barX, rowY - 9, barW, 18, 9);
          ctx.fillStyle = "rgba(255,255,255,0.14)";
          ctx.fill();
          makeRoundedRectPath(ctx, barX, rowY - 9, Math.max(22, barW * prog), 18, 9);
          ctx.fillStyle = pal.warm || "#EAB308";
          ctx.fill();
          ctx.font = "600 36px 'Consolas', monospace";
          ctx.fillStyle = "rgba(229,231,235,0.82)";
          ctx.fillText(`${curNum}/${total}`, barX + barW + 32, rowY + 2);
        } else if (isDone) {
          const textW = ctx.measureText(labelStr).width;
          ctx.font = "700 40px 'Segoe UI Symbol', sans-serif";
          ctx.fillStyle = "#A3E635";
          ctx.fillText("✓", wx + 132 + textW + 24, rowY + 2);
        }
        ctx.restore();
      });

      ctx.strokeStyle = "rgba(255,255,255,0.10)";
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.moveTo(wx + 54, wy + 960);
      ctx.lineTo(wx + ww - 54, wy + 960);
      ctx.stroke();
      ctx.font = "500 32px 'Consolas', monospace";
      ctx.fillStyle = "rgba(255,255,255,0.34)";
      ctx.fillText("> _", wx + 68, wy + 1024);

      const termTex = new THREE.CanvasTexture(texCv);
      termTex.__transient = true;
      termTex.colorSpace = THREE.SRGBColorSpace;
      termTex.anisotropy = 8;
      termTex.needsUpdate = true;

      const bgTex = transparentBg
        ? createFallbackPhotoTexture(0)
        : (d.bg_image ? getTextureForUrl(d.bg_image, 0) : createDynamicBokehBackdropTex(dt));

      // 动态焦点推轨（先对准输入行打字，随后丝滑拉远到全局进度，带微呼吸摇移）
      const trackU = easeInOutCubic(pr(dt, 0.15, dur * 0.88));
      const focusX = lerp(0.37, 0.50, trackU) + Math.sin(dt * 0.72) * 0.008;
      const focusY = lerp(0.58, 0.49, trackU) + Math.cos(dt * 0.58) * 0.006;
      const zoomVal = lerp(1.22, 1.03, trackU) + (dt / dur) * 0.025;
      const flashVal = d.flash_in !== false ? (1.0 - easeOutCubic(pr(dt, 0.0, 0.48))) : 0.0;

      const threeScene = new THREE.Scene();
      const orthoCam = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 10);
      orthoCam.position.z = 1;
      const fisheyeMat = new THREE.ShaderMaterial({
        vertexShader: _FISHEYE_TERM_VERT,
        fragmentShader: _FISHEYE_TERM_FRAG,
        uniforms: {
          uTex: { value: termTex },
          uBgTex: { value: bgTex },
          uHasBg: { value: transparentBg ? 0.0 : 1.0 },
          uTransparent: { value: transparentBg ? 1.0 : 0.0 },
          uAspect: { value: w / h },
          uFocus: { value: new THREE.Vector2(focusX, focusY) },
          uZoom: { value: zoomVal },
          uStrength: { value: 0.34 },
          uMoireIntensity: { value: 0.065 },
          uFlash: { value: flashVal },
          uTime: { value: dt },
        },
        transparent: true,
        blending: THREE.NoBlending,
      });
      threeScene.add(new THREE.Mesh(new THREE.PlaneGeometry(2, 2), fisheyeMat));

      slot.renderer.setRenderTarget(null);
      slot.renderer.setClearColor(0x000000, 0);
      slot.renderer.clear();
      slot.renderer.render(threeScene, orthoCam);

      const copyCanvas = document.createElement("canvas");
      copyCanvas.width = w;
      copyCanvas.height = h;
      copyCanvas.style.cssText = "position:absolute;inset:0;width:100%;height:100%;display:block;";
      copyCanvas.getContext("2d").drawImage(canvas, 0, 0);
      disposeTransientScene(threeScene);
      root.appendChild(copyCanvas);
    });
  }

  /* ==================== 3. shader_tyndall_reveal ==================== */
  /* 对标复刻 19.0-22.5s & 29-37s：GLSL 径向旋焦回正 + 动感残影 + 丁达尔光束流光上色 */
  const _TYNDALL_VERT = `
    varying vec2 vUv;
    void main() {
      vUv = uv;
      gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
    }
  `;

  const _TYNDALL_FRAG = `
    uniform sampler2D uTex;
    uniform float uProgress;
    uniform float uSceneProgress;
    uniform float uTime;
    varying vec2 vUv;

    vec2 rotate2D(vec2 p, float a) {
      float c = cos(a);
      float s = sin(a);
      return mat2(c, -s, s, c) * p;
    }

    void main() {
      vec2 uv = vUv;
      // 贯穿整段时长的连续缓推镜（杜绝扫光完成后画面冻结）
      float zoom = 1.0 + 0.085 * uSceneProgress;
      vec2 zUv = (uv - 0.5) / zoom + 0.5;

      float front = mix(-0.18, 1.24, uProgress);
      float reveal = smoothstep(front - 0.28, front + 0.14, uv.x);
      float q = 1.0 - reveal;

      vec2 centered = zUv - 0.5;
      float dist = length(centered);
      float swirlBase = (1.0 - q) * (0.28 * dist + 0.05);
      vec3 acc = vec3(0.0);
      float wSum = 0.0;
      for (int i = -4; i <= 4; i++) {
        float fi = float(i) / 4.0;
        vec2 rUv = rotate2D(centered, swirlBase * fi) + 0.5;
        rUv.x += (1.0 - q) * fi * 0.022;
        rUv = clamp(rUv, 0.002, 0.998);
        float w = 1.0 - abs(fi) * 0.45;
        acc += texture2D(uTex, rUv).rgb * w;
        wSum += w;
      }
      vec3 blurCol = acc / max(wSum, 0.001);
      vec3 sharpCol = texture2D(uTex, clamp(zUv, 0.002, 0.998)).rgb;
      vec3 baseCol = mix(blurCol, sharpCol, smoothstep(0.15, 0.95, q));

      float luma = dot(baseCol, vec3(0.299, 0.587, 0.114));
      vec3 monoCol = vec3(pow(clamp(luma * 1.05, 0.0, 1.0), 1.18));
      vec3 col = mix(monoCol, baseCol, smoothstep(0.05, 0.88, q));

      vec2 sunPos = vec2(0.46, 0.66);
      vec2 rayDir = (zUv - sunPos);
      vec3 rays = vec3(0.0);
      for (int s = 0; s < 10; s++) {
        float fs = float(s) / 10.0;
        vec2 sUv = clamp(sunPos + rayDir * (1.0 - fs * 0.42), 0.002, 0.998);
        vec3 smp = texture2D(uTex, sUv).rgb;
        float hl = smoothstep(0.58, 0.96, dot(smp, vec3(0.333)));
        rays += smp * hl * (1.0 - fs * 0.65);
      }
      rays /= 10.0;

      float waveBand = exp(-pow((uv.x - front) / 0.22, 2.0));
      float rayBreath = 0.88 + 0.14 * sin(uTime * 1.45);
      float rayStrength = (0.38 * q + 0.85 * waveBand) * smoothstep(0.04, 0.55, uProgress) * rayBreath;
      vec3 tyndallTint = rays * vec3(1.18, 1.04, 0.76) * rayStrength * 0.95;

      vec3 finalCol = 1.0 - (1.0 - clamp(col, 0.0, 1.0)) * (1.0 - clamp(tyndallTint, 0.0, 0.85));

      float vig = 1.0 - smoothstep(0.42, 0.92, length((uv - 0.5) * vec2(1.15, 1.0)));
      finalCol *= mix(0.76, 1.0, vig);

      gl_FragColor = vec4(finalCol, 1.0);
    }
  `;

  function createArchitecturalSunTexture() {
    const key = "tyndall_default_arch";
    if (_procCache.has(key)) return _procCache.get(key);
    const THREE = global.THREE;
    const cv = document.createElement("canvas");
    cv.width = 1280;
    cv.height = 720;
    const ctx = cv.getContext("2d");

    const sky = ctx.createRadialGradient(610, 220, 20, 610, 260, 760);
    sky.addColorStop(0, "#FFF9E2");
    sky.addColorStop(0.28, "#D4C97A");
    sky.addColorStop(0.62, "#46642D");
    sky.addColorStop(1, "#0D150B");
    ctx.fillStyle = sky;
    ctx.fillRect(0, 0, 1280, 720);

    ctx.fillStyle = "#10160E";
    ctx.beginPath();
    ctx.moveTo(220, 470);
    ctx.quadraticCurveTo(440, 440, 620, 310);
    ctx.quadraticCurveTo(800, 440, 1040, 465);
    ctx.lineTo(940, 500);
    ctx.lineTo(310, 500);
    ctx.closePath();
    ctx.fill();
    [390, 510, 740, 860].forEach((px) => {
      ctx.fillRect(px, 495, 22, 225);
    });

    const tex = new THREE.CanvasTexture(cv);
    tex.colorSpace = THREE.SRGBColorSpace;
    tex.needsUpdate = true;
    _procCache.set(key, tex);
    return tex;
  }

  function renderShaderTyndallReveal(scene, t) {
    const d = scene.data || {};
    const slot = getRendererSlot(0);
    if (!slot || typeof global.THREE === "undefined") return document.createElement("div");
    const THREE = global.THREE;
    const { renderer, canvas } = slot;
    const { w, h, isPortrait } = getStageSize();

    return wrapSceneNode(scene, t, "koubo-3d-shader-tyndall", (root) => {
      const dt = Math.max(0, t - scene.start);
      const dur = Math.max(0.8, scene.end - scene.start);
      const mode = String(d.mode || "full").toLowerCase();

      const swStart = d.sweep_start != null ? Number(d.sweep_start) : 0.12;
      const swDur = d.sweep_dur != null ? Number(d.sweep_dur) : Math.max(1.2, dur * 0.78);
      const sweepP = easeInOutCubic(pr(dt, swStart, swStart + swDur));
      const sceneP = clamp(dt / dur, 0, 1);

      const tex = d.image ? getTextureForUrl(d.image, 7) : createArchitecturalSunTexture();

      const threeScene = new THREE.Scene();
      const orthoCam = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 10);
      orthoCam.position.z = 1;
      const shaderMat = new THREE.ShaderMaterial({
        vertexShader: _TYNDALL_VERT,
        fragmentShader: _TYNDALL_FRAG,
        uniforms: {
          uTex: { value: tex },
          uProgress: { value: sweepP },
          uSceneProgress: { value: sceneP },
          uTime: { value: dt },
        },
      });
      threeScene.add(new THREE.Mesh(new THREE.PlaneGeometry(2, 2), shaderMat));

      if (mode !== "breakdown") {
        renderer.setRenderTarget(null);
        renderer.setClearColor(0x000000, 1);
        renderer.render(threeScene, orthoCam);
        const copyCv = document.createElement("canvas");
        copyCv.width = w;
        copyCv.height = h;
        copyCv.style.cssText = "position:absolute;inset:0;width:100%;height:100%;display:block;";
        copyCv.getContext("2d").drawImage(canvas, 0, 0);
        disposeTransientScene(threeScene);
        root.appendChild(copyCv);
        return;
      }

      root.style.background =
        "radial-gradient(circle at 30% 25%, rgba(164, 132, 66, 0.24), transparent 55%), linear-gradient(135deg, #171612 0%, #0D0D0F 100%)";
      const enterP = easeOutQuint(pr(dt, 0.0, 0.55));
      const padL = isPortrait ? 64 : (d.layout === "right" ? 450 : 120);

      const grid = document.createElement("div");
      grid.style.cssText = isPortrait
        ? `position:absolute;inset:120px 60px 260px 60px;display:flex;flex-direction:column;gap:42px;justify-content:center;`
        : `position:absolute;left:${padL}px;right:96px;top:96px;bottom:96px;display:grid;grid-template-columns:1fr 1.48fr;gap:56px;align-items:center;`;

      const leftCol = document.createElement("div");
      leftCol.style.cssText = `display:flex;flex-direction:column;gap:20px;opacity:${enterP.toFixed(3)};transform:translateY(${((1 - enterP) * 24).toFixed(1)}px);`;
      leftCol.innerHTML = `
        <div style="font-size:24px;color:rgba(244,240,226,0.52);letter-spacing:0.04em;font-weight:500;">${d.kicker || "Shader 实时光学原理"}</div>
        <div style="font-size:84px;line-height:0.95;font-weight:300;color:rgba(244,240,226,0.34);font-family:Consolas,sans-serif;margin-top:12px;">${d.step_no || "03"}</div>
        <div style="font-size:${isPortrait ? 52 : 60}px;font-weight:700;color:#F8F6F0;letter-spacing:-0.01em;">${d.title || "丁达尔旋焦"}</div>
        <div style="font-size:24px;line-height:1.55;color:rgba(244,240,226,0.58);max-width:440px;">${d.subtitle || "旋转从中心回正，光晕慢慢亮起"}</div>
        <div style="display:flex;gap:10px;margin-top:26px;">
          <span style="width:10px;height:10px;border-radius:5px;background:rgba(255,255,255,0.22);"></span>
          <span style="width:10px;height:10px;border-radius:5px;background:rgba(255,255,255,0.22);"></span>
          <span style="width:22px;height:10px;border-radius:5px;background:rgba(248,246,240,0.88);"></span>
        </div>
      `;

      const rightCol = document.createElement("div");
      rightCol.style.cssText = `display:flex;flex-direction:column;align-items:center;gap:26px;opacity:${enterP.toFixed(3)};transform:translateY(${((1 - enterP) * 30).toFixed(1)}px);`;

      const frame = document.createElement("div");
      frame.style.cssText =
        "width:100%;aspect-ratio:16/10;padding:18px;background:#F6F6F2;border-radius:4px;box-shadow:0 36px 90px rgba(0,0,0,0.65);";

      renderer.setRenderTarget(null);
      renderer.setClearColor(0x000000, 1);
      renderer.render(threeScene, orthoCam);
      const previewCv = document.createElement("canvas");
      previewCv.width = 1280;
      previewCv.height = 800;
      previewCv.style.cssText = "width:100%;height:100%;display:block;object-fit:cover;";
      previewCv.getContext("2d").drawImage(canvas, 0, 0, previewCv.width, previewCv.height);
      disposeTransientScene(threeScene);
      frame.appendChild(previewCv);
      rightCol.appendChild(frame);

      if (d.code_pill) {
        const pill = document.createElement("div");
        pill.style.cssText =
          "padding:12px 26px;border-radius:12px;background:rgba(14,15,18,0.72);border:1px solid rgba(255,255,255,0.12);font-family:Consolas,monospace;font-size:20px;color:rgba(244,240,226,0.72);letter-spacing:0.02em;";
        pill.textContent = String(d.code_pill);
        rightCol.appendChild(pill);
      }

      grid.appendChild(leftCol);
      grid.appendChild(rightCol);
      root.appendChild(grid);
    });
  }

  /* ==================== 4. bento_glass_stack_3d ==================== */
  /* Pinterest 高赞硅谷风：3D 磨砂玻璃等轴测分层架构台（含快门运动模糊） */
  function renderBentoGlassStack3d(scene, t) {
    const d = scene.data || {};
    const slot = getRendererSlot(0);
    if (!slot || typeof global.THREE === "undefined") return document.createElement("div");
    const THREE = global.THREE;
    const { canvas } = slot;
    const { w, h, isPortrait } = getStageSize();
    const pal = getAestheticColors();
    const isLight = scene.theme === "light";

    return wrapSceneNode(scene, t, "koubo-3d-bento-stack", (root) => {
      const dt = Math.max(0, t - scene.start);
      const dur = Math.max(1.0, scene.end - scene.start);
      const layers = Array.isArray(d.layers) && d.layers.length
        ? d.layers.slice(0, 4)
        : [
            { badge: "L1", title: "多源语义感知层", sub: "字幕关键词与节奏解析", metric: "0.2s" },
            { badge: "L2", title: "WebGL PBR 引擎层", sub: "摄影棚反射与玻璃倒角", metric: "60fps" },
            { badge: "L3", title: "人像深度合成层", sub: "ONNX 前景抠像夹层", metric: "1080P" },
          ];
      const nLayers = layers.length;
      const beats = Array.isArray(d.beats) && d.beats.length ? d.beats : null;
      let activeIdx = Math.min(nLayers - 1, Math.floor((dt / dur) * nLayers));
      if (beats) {
        activeIdx = 0;
        beats.forEach((bt, idx) => {
          const relBt = Number(bt) >= scene.start ? Number(bt) - scene.start : Number(bt);
          if (dt >= relBt) activeIdx = Math.min(nLayers - 1, idx);
        });
      }

      const threeScene = new THREE.Scene();
      threeScene.environment = getStudioEnvMap(slot.renderer);
      const camera = new THREE.PerspectiveCamera(34, w / h, 0.1, 60);
      const stackShiftX = isPortrait ? 0.0 : (d.layout === "right" ? 1.55 : 1.05);

      threeScene.add(new THREE.AmbientLight(0xffffff, isLight ? 1.1 : 0.75));
      const keyL = new THREE.DirectionalLight(0xffffff, 1.5);
      keyL.position.set(3.5, 6.0, 4.5);
      threeScene.add(keyL);
      const accentL = new THREE.PointLight(new THREE.Color(pal.accent), 2.4, 12);
      accentL.position.set(stackShiftX + 0.4, 0.4, 2.0);
      threeScene.add(accentL);

      const slabGeo = new THREE.BoxGeometry(2.50, 0.11, 1.62);
      const rimGeo = new THREE.BoxGeometry(2.54, 0.035, 1.66);
      const beamGeo = new THREE.CylinderGeometry(0.032, 0.032, nLayers * 0.92 + 0.6, 16);
      const beamMat = new THREE.MeshBasicMaterial({
        color: new THREE.Color(pal.accent),
        transparent: true,
        opacity: 0.45,
      });
      const beam = new THREE.Mesh(beamGeo, beamMat);
      beam.position.set(stackShiftX, 0, 0);
      threeScene.add(beam);

      const layerMeshes = [];
      layers.forEach((ly, idx) => {
        const isActive = idx === activeIdx;
        const lCv = document.createElement("canvas");
        lCv.width = 1024;
        lCv.height = 660;
        const lCtx = lCv.getContext("2d");
        lCtx.fillStyle = isLight ? "#FFFFFF" : "#151925";
        lCtx.fillRect(0, 0, 1024, 660);

        lCtx.fillStyle = isLight ? "rgba(15,23,42,0.06)" : "rgba(255,255,255,0.07)";
        for (let gx = 48; gx < 980; gx += 48) {
          for (let gy = 48; gy < 620; gy += 48) lCtx.fillRect(gx, gy, 4, 4);
        }

        makeRoundedRectPath(lCtx, 52, 52, 138, 60, 16);
        lCtx.fillStyle = isActive ? pal.accent : (isLight ? "#EEF2FF" : "rgba(255,255,255,0.12)");
        lCtx.fill();
        lCtx.fillStyle = isActive ? "#FFFFFF" : (isLight ? pal.accent : "#E2E8F0");
        lCtx.font = "800 34px 'Consolas', sans-serif";
        lCtx.textAlign = "center";
        lCtx.textBaseline = "middle";
        lCtx.fillText(String(ly.badge || `0${idx + 1}`), 121, 83);

        lCtx.textAlign = "right";
        lCtx.fillStyle = isActive ? pal.accent : (isLight ? "#64748B" : "#94A3B8");
        lCtx.font = "800 54px 'Bahnschrift', 'Consolas', sans-serif";
        lCtx.fillText(String(ly.metric || ""), 968, 86);

        lCtx.textAlign = "left";
        lCtx.fillStyle = isLight ? "#0F172A" : "#F8FAFC";
        lCtx.font = "800 62px 'Microsoft YaHei', sans-serif";
        lCtx.fillText(String(ly.title || ""), 54, 340);

        lCtx.fillStyle = isLight ? "#475569" : "#94A3B8";
        lCtx.font = "500 36px 'Microsoft YaHei', sans-serif";
        lCtx.fillText(String(ly.sub || ""), 54, 430);

        makeRoundedRectPath(lCtx, 54, 540, isActive ? 916 : 360, 14, 7);
        lCtx.fillStyle = isActive ? pal.accent : (isLight ? "rgba(15,23,42,0.12)" : "rgba(255,255,255,0.16)");
        lCtx.fill();

        const lTex = new THREE.CanvasTexture(lCv);
        lTex.__transient = true;
        lTex.colorSpace = THREE.SRGBColorSpace;
        lTex.anisotropy = 8;
        lTex.needsUpdate = true;

        const grp = new THREE.Group();
        const glassMat = new THREE.MeshPhysicalMaterial({
          color: isLight ? 0xeef2ff : 0x1e2536,
          roughness: 0.14,
          metalness: 0.1,
          clearcoat: 1.0,
          clearcoatRoughness: 0.08,
          transparent: true,
          opacity: isActive ? 0.96 : 0.84,
        });
        const topFaceMat = new THREE.MeshPhysicalMaterial({
          map: lTex,
          roughness: 0.20,
          clearcoat: 0.65,
          transparent: true,
          opacity: isActive ? 0.99 : 0.90,
        });
        grp.add(new THREE.Mesh(slabGeo, [glassMat, glassMat, topFaceMat, glassMat, glassMat, glassMat]));
        if (isActive) {
          grp.add(new THREE.Mesh(rimGeo, new THREE.MeshBasicMaterial({
            color: new THREE.Color(pal.accent),
            transparent: true,
            opacity: 0.52,
          })));
        }
        threeScene.add(grp);
        layerMeshes.push({ grp, idx, isActive });
      });

      function updateBentoPose(tSub) {
        const camU = easeOutCubic(pr(tSub, 0, dur));
        const enterSub = easeOutQuint(pr(tSub, 0, 0.85));
        const spacing = lerp(0.16, 0.86, enterSub);
        camera.position.set(
          lerp(2.65, 1.98, camU),
          lerp(2.50, 1.92, camU),
          lerp(6.30, 5.45, camU)
        );
        camera.lookAt(0.0, 0.05, 0);
        beamMat.opacity = 0.45 * enterSub;
        layerMeshes.forEach(({ grp, idx, isActive }) => {
          const yPos = (idx - (nLayers - 1) * 0.5) * spacing + Math.sin(tSub * 1.8 + idx) * 0.020;
          grp.position.set(stackShiftX + (isActive ? 0.12 : 0.0), yPos, isActive ? 0.12 : 0.0);
          grp.rotation.y = Math.sin(tSub * 0.48) * 0.05;
        });
      }

      renderWithShutterBlur(slot, threeScene, camera, updateBentoPose, dt, 0.020);

      const copyCv = document.createElement("canvas");
      copyCv.width = w;
      copyCv.height = h;
      copyCv.style.cssText = "position:absolute;inset:0;width:100%;height:100%;display:block;";
      copyCv.getContext("2d").drawImage(canvas, 0, 0);
      disposeTransientScene(threeScene);
      root.appendChild(copyCv);

      const enterP = easeOutQuint(pr(dt, 0, 0.85));
      const infoX = isPortrait ? 64 : (d.layout === "right" ? 446 : 96);
      const infoTop = isPortrait ? 116 : 165;
      const infoW = isPortrait ? 940 : (d.layout === "right" ? 480 : 540);
      const inkCol = isLight ? "#0F172A" : "#F8FAFC";
      const subCol = isLight ? "#475569" : "#94A3B8";
      const txtBox = document.createElement("div");
      txtBox.style.cssText = `position:absolute;left:${infoX}px;top:${infoTop}px;width:${infoW}px;display:flex;flex-direction:column;gap:20px;opacity:${enterP.toFixed(3)};`;
      txtBox.innerHTML = `
        <div style="display:inline-flex;align-self:flex-start;padding:7px 16px;border-radius:999px;background:${pal.accent}1F;border:1px solid ${pal.accent}55;color:${pal.accent};font-size:18px;font-weight:800;letter-spacing:0.10em;">${d.eyebrow || "3D ARCHITECTURE"}</div>
        <div style="font-size:${isPortrait ? 58 : 66}px;font-weight:800;line-height:1.12;color:${inkCol};letter-spacing:-0.02em;">${d.title || "三维分层架构引擎"}</div>
        <div style="font-size:22px;line-height:1.55;color:${subCol};">${d.subtitle || ""}</div>
        <div style="margin-top:16px;display:flex;flex-direction:column;gap:12px;">
          ${layers.map((ly, i) => `
            <div style="padding:14px 18px;border-radius:14px;border:1px solid ${i === activeIdx ? pal.accent : (isLight ? "rgba(15,23,42,0.08)" : "rgba(255,255,255,0.08)")};background:${i === activeIdx ? (isLight ? "#FFFFFF" : "rgba(255,255,255,0.07)") : "transparent"};box-shadow:${i === activeIdx ? "0 16px 38px rgba(0,0,0,0.10)" : "none"};display:flex;align-items:center;justify-content:space-between;">
              <div>
                <div style="font-size:21px;font-weight:700;color:${inkCol};">${ly.badge || `0${i + 1}`} · ${ly.title || ""}</div>
                <div style="font-size:16px;color:${subCol};margin-top:3px;">${ly.sub || ""}</div>
              </div>
              <div style="font-family:Consolas,sans-serif;font-size:24px;font-weight:800;color:${i === activeIdx ? pal.accent : subCol};">${ly.metric || ""}</div>
            </div>
          `).join("")}
        </div>
      `;
      root.appendChild(txtBox);
    });
  }

  /* ==================== 5. prism_metric_monolith_3d ==================== */
  /* Apple / Pinterest 风：3D 光学棱柱巨物数据碑（含快门运动模糊） */
  function renderPrismMetricMonolith3d(scene, t) {
    const d = scene.data || {};
    const slot = getRendererSlot(0);
    if (!slot || typeof global.THREE === "undefined") return document.createElement("div");
    const THREE = global.THREE;
    const { canvas } = slot;
    const { w, h, isPortrait } = getStageSize();
    const pal = getAestheticColors();
    const isLight = scene.theme === "light";

    return wrapSceneNode(scene, t, "koubo-3d-prism-monolith", (root) => {
      const dt = Math.max(0, t - scene.start);
      const dur = Math.max(1.0, scene.end - scene.start);
      const bars = Array.isArray(d.bars) && d.bars.length
        ? d.bars.slice(0, 5)
        : [
            { label: "传统剪辑", value: 22, display: "22%", highlight: false },
            { label: "纯代码PPT", value: 38, display: "38%", highlight: false },
            { label: "三层真3D", value: 94, display: "94%", highlight: true },
          ];
      const maxVal = Math.max(1, ...bars.map((b) => Number(b.value) || 1));

      const threeScene = new THREE.Scene();
      threeScene.environment = getStudioEnvMap(slot.renderer);
      const camera = new THREE.PerspectiveCamera(34, w / h, 0.1, 60);
      const shiftX = isPortrait ? 0 : (d.layout === "right" ? -1.1 : -0.7);

      threeScene.add(new THREE.AmbientLight(0xffffff, isLight ? 1.15 : 0.72));
      const keyL = new THREE.DirectionalLight(0xffffff, 1.6);
      keyL.position.set(3, 6, 4);
      threeScene.add(keyL);

      const gridHelper = new THREE.GridHelper(12, 24, new THREE.Color(pal.accent), isLight ? 0xdbe2ef : 0x262c3d);
      gridHelper.position.y = -0.02;
      if (Array.isArray(gridHelper.material)) {
        gridHelper.material.forEach((m) => { m.transparent = true; m.opacity = 0.28; });
      } else {
        gridHelper.material.transparent = true;
        gridHelper.material.opacity = 0.28;
      }
      threeScene.add(gridHelper);

      const n = bars.length;
      const gap = 0.92;
      const startX = -((n - 1) * gap) * 0.5 + (isPortrait ? 0 : 0.55);
      const unitGeo = new THREE.BoxGeometry(0.56, 1.0, 0.56);
      const barEntries = [];

      bars.forEach((b, idx) => {
        const isHi = Boolean(b.highlight);
        const prismMat = new THREE.MeshPhysicalMaterial({
          color: isHi ? new THREE.Color(pal.accent) : (isLight ? new THREE.Color(0xe2e8f0) : new THREE.Color(0x23293a)),
          emissive: isHi ? new THREE.Color(pal.accent) : new THREE.Color(0x000000),
          emissiveIntensity: isHi ? 0.35 : 0.0,
          roughness: isHi ? 0.10 : 0.26,
          metalness: isHi ? 0.15 : 0.35,
          clearcoat: 1.0,
          clearcoatRoughness: 0.06,
          transparent: true,
          opacity: isHi ? 0.92 : 0.86,
        });
        const mesh = new THREE.Mesh(unitGeo, prismMat);
        threeScene.add(mesh);

        const tagCv = document.createElement("canvas");
        tagCv.width = 512;
        tagCv.height = 240;
        const tCtx = tagCv.getContext("2d");
        tCtx.textAlign = "center";
        tCtx.textBaseline = "middle";
        tCtx.fillStyle = isHi ? pal.accent : (isLight ? "#0F172A" : "#F8FAFC");
        tCtx.font = "900 84px 'Bahnschrift', 'Impact', sans-serif";
        tCtx.fillText(String(b.display || b.value), 256, 92);
        tCtx.fillStyle = isLight ? "#475569" : "#94A3B8";
        tCtx.font = "600 36px 'Microsoft YaHei', sans-serif";
        tCtx.fillText(String(b.label || ""), 256, 178);

        const tagTex = new THREE.CanvasTexture(tagCv);
        tagTex.__transient = true;
        tagTex.colorSpace = THREE.SRGBColorSpace;
        tagTex.needsUpdate = true;
        const tagMat = new THREE.MeshBasicMaterial({ map: tagTex, transparent: true, opacity: 1.0 });
        const tagMesh = new THREE.Mesh(new THREE.PlaneGeometry(0.88, 0.41), tagMat);
        tagMesh.rotation.y = -0.16;
        threeScene.add(tagMesh);

        barEntries.push({ b, idx, mesh, tagMesh, tagMat });
      });

      function updatePrismPose(tSub) {
        const camU = easeOutCubic(pr(tSub, 0, dur));
        camera.position.set(lerp(-1.95, -0.98, camU) + shiftX * 0.4, lerp(1.52, 1.88, camU), lerp(5.75, 5.05, camU));
        camera.lookAt(shiftX, 0.85, 0);
        barEntries.forEach(({ b, idx, mesh, tagMesh, tagMat }) => {
          const riseP = easeSpringSoft(pr(tSub, idx * 0.14, idx * 0.14 + 0.72));
          const normH = Math.max(0.28, (Number(b.value) / maxVal) * 2.55) * riseP;
          const px = startX + idx * gap;
          mesh.scale.set(1.0, normH, 1.0);
          mesh.position.set(px, normH * 0.5, 0);
          tagMesh.position.set(px, normH + 0.32, 0.12);
          tagMat.opacity = clamp(riseP * 1.4, 0, 1);
        });
      }

      renderWithShutterBlur(slot, threeScene, camera, updatePrismPose, dt, 0.020);

      const copyCv = document.createElement("canvas");
      copyCv.width = w;
      copyCv.height = h;
      copyCv.style.cssText = "position:absolute;inset:0;width:100%;height:100%;display:block;";
      copyCv.getContext("2d").drawImage(canvas, 0, 0);
      disposeTransientScene(threeScene);
      root.appendChild(copyCv);

      const enterP = easeOutQuint(pr(dt, 0, 0.5));
      const inkCol = isLight ? "#0F172A" : "#F8FAFC";
      const leftX = isPortrait ? 64 : (d.layout === "right" ? 446 : 96);
      const head = document.createElement("div");
      head.style.cssText = `position:absolute;left:${leftX}px;top:145px;max-width:520px;opacity:${enterP.toFixed(3)};`;
      head.innerHTML = `
        <div style="font-size:18px;font-weight:800;letter-spacing:0.12em;color:${pal.accent};margin-bottom:12px;">${d.eyebrow || "QUANTITATIVE IMPACT"}</div>
        <div style="font-size:${isPortrait ? 52 : 60}px;font-weight:800;line-height:1.12;color:${inkCol};">${d.title || "核心量化跃迁"}</div>
        ${d.hero_metric ? `<div style="margin-top:26px;font-family:Bahnschrift,Impact,sans-serif;font-size:146px;line-height:0.92;font-weight:900;color:${pal.accent};letter-spacing:-0.03em;">${d.hero_metric}</div>` : ""}
        ${d.unit ? `<div style="margin-top:10px;font-size:21px;color:${isLight ? "#64748B" : "#94A3B8"};">${d.unit}</div>` : ""}
      `;
      root.appendChild(head);
    });
  }

  /* ==================== 6. spatial_carousel_deck_3d ==================== */
  /* VisionOS 空间景深曲面卡片流（含快门运动模糊与平滑聚焦） */
  function renderSpatialCarouselDeck3d(scene, t) {
    const d = scene.data || {};
    const slot = getRendererSlot(0);
    if (!slot || typeof global.THREE === "undefined") return document.createElement("div");
    const THREE = global.THREE;
    const { canvas } = slot;
    const { w, h, isPortrait } = getStageSize();
    const pal = getAestheticColors();
    const isLight = scene.theme === "light";

    return wrapSceneNode(scene, t, "koubo-3d-spatial-deck", (root) => {
      const dt = Math.max(0, t - scene.start);
      const dur = Math.max(1.0, scene.end - scene.start);
      const cards = Array.isArray(d.cards) && d.cards.length
        ? d.cards
        : [
            { tag: "01", title: "空间材质", stat: "PBR", desc: "物理高光与环境反射" },
            { tag: "02", title: "实时光线", stat: "GLSL", desc: "丁达尔体积光晕显影" },
            { tag: "03", title: "前景融合", stat: "AR", desc: "ONNX 人像深度夹层" },
          ];
      const n = cards.length;
      const threeScene = new THREE.Scene();
      threeScene.environment = getStudioEnvMap(slot.renderer);
      const camera = new THREE.PerspectiveCamera(isPortrait ? 44 : 36, w / h, 0.1, 50);
      const offsetX = isPortrait ? 0 : (d.layout === "right" ? -0.55 : 0.0);
      camera.position.set(offsetX, 0.18, isPortrait ? 6.0 : 4.9);
      camera.lookAt(offsetX, -0.05, 0);

      threeScene.add(new THREE.AmbientLight(0xffffff, isLight ? 1.1 : 0.8));
      const keyL = new THREE.DirectionalLight(0xffffff, 1.45);
      keyL.position.set(2.5, 4.5, 4.5);
      threeScene.add(keyL);

      const cardGeo = new THREE.BoxGeometry(1.75, 2.15, 0.055);
      const activeFloatNow = clamp((dt / Math.max(0.5, dur * 0.85)) * (n - 1), 0, Math.max(0, n - 1));
      const cardMeshes = [];

      cards.forEach((c, idx) => {
        const diffNow = Math.abs(idx - activeFloatNow);
        const cCv = document.createElement("canvas");
        cCv.width = 700;
        cCv.height = 860;
        const ctx = cCv.getContext("2d");
        ctx.fillStyle = isLight ? "#FFFFFF" : "#151924";
        ctx.fillRect(0, 0, 700, 860);

        let drewImg = false;
        if (c.image) {
          const imgTex = getTextureForUrl(c.image, idx + 3);
          if (imgTex && imgTex.image && imgTex.image.naturalWidth > 0) {
            const im = imgTex.image;
            const dw = 644, dh = 380, dx = 28, dy = 28;
            const arSrc = im.naturalWidth / im.naturalHeight;
            const arDst = dw / dh;
            let sx = 0, sy = 0, sw = im.naturalWidth, sh = im.naturalHeight;
            if (arSrc > arDst) { sw = sh * arDst; sx = (im.naturalWidth - sw) * 0.5; }
            else { sh = sw / arDst; sy = (im.naturalHeight - sh) * 0.5; }
            ctx.save();
            makeRoundedRectPath(ctx, dx, dy, dw, dh, 24);
            ctx.clip();
            ctx.drawImage(im, sx, sy, sw, sh, dx, dy, dw, dh);
            ctx.restore();
            drewImg = true;
          }
        }
        if (!drewImg) {
          const g = ctx.createLinearGradient(28, 28, 672, 408);
          g.addColorStop(0, pal.accent);
          g.addColorStop(1, isLight ? "#EEF2FF" : "#1E293B");
          ctx.fillStyle = g;
          makeRoundedRectPath(ctx, 28, 28, 644, 380, 24);
          ctx.fill();
        }

        makeRoundedRectPath(ctx, 48, 442, 148, 52, 26);
        ctx.fillStyle = diffNow < 0.45 ? pal.accent : (isLight ? "#F1F5F9" : "rgba(255,255,255,0.12)");
        ctx.fill();
        ctx.fillStyle = diffNow < 0.45 ? "#FFFFFF" : (isLight ? "#0F172A" : "#E2E8F0");
        ctx.font = "800 28px 'Consolas', sans-serif";
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        ctx.fillText(String(c.tag || `0${idx + 1}`), 122, 469);

        ctx.textAlign = "left";
        ctx.fillStyle = pal.accent;
        ctx.font = "900 88px 'Bahnschrift', 'Impact', sans-serif";
        ctx.fillText(String(c.stat || ""), 48, 578);

        ctx.fillStyle = isLight ? "#0F172A" : "#F8FAFC";
        ctx.font = "800 46px 'Microsoft YaHei', sans-serif";
        ctx.fillText(String(c.title || ""), 48, 678);

        ctx.fillStyle = isLight ? "#475569" : "#94A3B8";
        ctx.font = "500 30px 'Microsoft YaHei', sans-serif";
        ctx.fillText(String(c.desc || "").slice(0, 18), 48, 748);

        const cTex = new THREE.CanvasTexture(cCv);
        cTex.__transient = true;
        cTex.colorSpace = THREE.SRGBColorSpace;
        cTex.anisotropy = 8;
        cTex.needsUpdate = true;

        const dim = clamp(1.0 - diffNow * 0.22, 0.45, 1.0);
        const bodyMat = new THREE.MeshPhysicalMaterial({
          color: isLight ? 0xf8fafc : 0x1b2130,
          roughness: 0.16,
          metalness: 0.12,
          clearcoat: 1.0,
        });
        const faceMat = new THREE.MeshBasicMaterial({
          map: cTex,
          color: new THREE.Color(dim, dim, dim),
        });
        const mesh = new THREE.Mesh(cardGeo, [bodyMat, bodyMat, bodyMat, bodyMat, faceMat, bodyMat]);
        threeScene.add(mesh);
        cardMeshes.push({ idx, mesh });
      });

      function updateDeckPose(tSub) {
        const enterSub = easeOutQuint(pr(tSub, 0, 0.6));
        const activeF = clamp((tSub / Math.max(0.5, dur * 0.85)) * (n - 1), 0, Math.max(0, n - 1));
        cardMeshes.forEach(({ idx, mesh }) => {
          const diff = idx - activeF;
          const absDiff = Math.abs(diff);
          const cx = diff * 1.62 + (isPortrait ? 0 : (d.layout === "right" ? 0.55 : 0));
          const cz = 0.85 - absDiff * 0.95;
          const ry = -diff * 0.34;
          const sc = lerp(0.5, 1.0, enterSub) * Math.max(0.72, 1.0 - absDiff * 0.12);
          mesh.position.set(cx, -0.18 + Math.sin(tSub * 1.6 + idx) * 0.02, cz);
          mesh.rotation.y = ry;
          mesh.scale.setScalar(sc);
        });
      }

      renderWithShutterBlur(slot, threeScene, camera, updateDeckPose, dt, 0.022);

      const copyCv = document.createElement("canvas");
      copyCv.width = w;
      copyCv.height = h;
      copyCv.style.cssText = "position:absolute;inset:0;width:100%;height:100%;display:block;";
      copyCv.getContext("2d").drawImage(canvas, 0, 0);
      disposeTransientScene(threeScene);
      root.appendChild(copyCv);

      const enterP = easeOutQuint(pr(dt, 0, 0.6));
      const inkCol = isLight ? "#0F172A" : "#F8FAFC";
      const hdX = isPortrait ? 64 : (d.layout === "right" ? 450 : 96);
      const hd = document.createElement("div");
      hd.style.cssText = `position:absolute;left:${hdX}px;top:112px;opacity:${enterP.toFixed(3)};`;
      hd.innerHTML = `
        <div style="font-size:16px;font-weight:800;letter-spacing:0.14em;color:${pal.accent};margin-bottom:6px;">${d.eyebrow || "SPATIAL CAROUSEL"}</div>
        <div style="font-size:${isPortrait ? 44 : 50}px;font-weight:800;color:${inkCol};">${d.title || "多维空间卡组"}</div>
      `;
      root.appendChild(hd);
    });
  }

  global.Koubo3D = {
    renderArSpatialOrbit3d,
    renderVisionCurvedTerminal3d,
    renderShaderTyndallReveal,
    renderBentoGlassStack3d,
    renderPrismMetricMonolith3d,
    renderSpatialCarouselDeck3d,
    setDepthPass,
    getDepthPass,
  };
})(window);
