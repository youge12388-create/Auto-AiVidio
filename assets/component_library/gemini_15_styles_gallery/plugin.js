/* ==========================================================================
   《我经常使用 Gemini 制作视频的 15 种风格》
   核心舞台框架（方案 A · 暗房随色画廊 · 左文右画）+ 片头/片尾 + 共享绘图工具
   ========================================================================== */
(function () {
  "use strict";

  const G15 = (window.__G15 = window.__G15 || {});
  G15.renderers = G15.renderers || {};

  // 15 种风格的完整策展元数据（供进度条配色、片头彩条、各幕共享）
  G15.STYLES = [
    {
      num: "01", id: "s01_handdrawn", title: "逐帧手绘", en: "FRAME-BY-FRAME SKETCH",
      accent: "#F59E0B", bgA: "#241910", bgB: "#100C08", orbA: "#D97706", orbB: "#92400E",
      desc: "保留纸本笔触与 12 帧微颤抖线，每一笔都带着手绘动画的呼吸与温度。",
      tags: ["12fps 抖动描边", "纸本铅笔质感"], work: "「灵感升空」", footer: "HAND-DRAWN BOILING LINE · 12FPS"
    },
    {
      num: "02", id: "s02_isometric", title: "等轴 2.5D", en: "ISOMETRIC 2.5D",
      accent: "#2DD4BF", bgA: "#0B1D24", bgB: "#060D12", orbA: "#0D9488", orbB: "#0284C7",
      desc: "精确 30° 轴测投影，三面光影分明，把复杂系统拆成一眼看懂的微缩工坊。",
      tags: ["30° 轴测投影", "脉冲能量导轨"], work: "「能量算力工坊」", footer: "PROCEDURAL ISOMETRIC ENGINE"
    },
    {
      num: "03", id: "s03_flat_vector", title: "扁平矢量", en: "FLAT VECTOR MOTION",
      accent: "#38BDF8", bgA: "#0F1D36", bgB: "#080E1C", orbA: "#2563EB", orbB: "#E11D48",
      desc: "剥离冗余材质，用高纯度几何色块与利落弹性缓动，演绎极致现代视觉节奏。",
      tags: ["几何色块编舞", "弹性过冲缓动"], work: "「几何节奏实验室」", footer: "PURE GEOMETRIC VECTOR MOTION"
    },
    {
      num: "04", id: "s04_render_3d", title: "3D 渲染", en: "3D RENDER",
      accent: "#F472B6", bgA: "#2D213B", bgB: "#15111F", orbA: "#C084FC", orbB: "#EC4899",
      desc: "真实三维材质、清漆高光与物理弹跳，软糯又有分量，铬球砸出阵阵波纹。",
      tags: ["Three.js 物理材质", "实时动态柱阵"], work: "「柔软着陆」", footer: "REALTIME PBR 3D RENDERER"
    },
    {
      num: "05", id: "s05_line_art", title: "线条动画", en: "PRECISION LINE ART",
      accent: "#60A5FA", bgA: "#0D1A30", bgB: "#060B17", orbA: "#3B82F6", orbB: "#06B6D4",
      desc: "一气呵成的单线弧长勾勒与精密工程标尺，在深蓝图面上长出未来城市骨架。",
      tags: ["弧长路径描边", "蓝图建筑美学"], work: "「单线未来建筑」", footer: "BLUEPRINT ARC-LENGTH STROKE"
    },
    {
      num: "06", id: "s06_morph_motion", title: "形变动画", en: "SEAMLESS MORPH",
      accent: "#FB923C", bgA: "#26140C", bgB: "#100805", orbA: "#EA580C", orbB: "#DB2777",
      desc: "点对点无缝拓扑形变，圆、星芒、沙漏与无限环如丝绸般流转，拖曳光影残影。",
      tags: ["120点拓扑插值", "多层光晕拖尾"], work: "「几何流变诗」", footer: "TOPOLOGICAL SHAPE MORPHING"
    },
    {
      num: "07", id: "s07_sticker_science", title: "贴纸风科普", en: "STICKER EXPLAINER",
      accent: "#FBBF24", bgA: "#271E12", bgB: "#120E09", orbA: "#D97706", orbB: "#EA580C",
      desc: "粗白刀模描边配手账点阵底，把硬核原理做成一张张「啪啪」贴出来的趣味图鉴。",
      tags: ["刀模白边贴纸", "手绘虚线标注"], work: "「一杯拿铁的物理密码」", footer: "DIE-CUT STICKER INFOGRAPHICS"
    },
    {
      num: "08", id: "s08_cyberpunk_hud", title: "赛博朋克 HUD", en: "CYBERPUNK TELEMETRY",
      accent: "#00F5D4", bgA: "#061C22", bgB: "#030A0F", orbA: "#00F5D4", orbB: "#F43F5E",
      desc: "旋转雷达、自动追踪洋红准星与高频示波，搭配短促故障闪帧，科幻座舱感拉满。",
      tags: ["实时战术雷达", "RGB 故障特效"], work: "「猎隼战术雷达」", footer: "TACTICAL HUD TELEMETRY OS"
    },
    {
      num: "09", id: "s09_collage_cutout", title: "拼剪贴纸", en: "MAGAZINE COLLAGE",
      accent: "#FB7185", bgA: "#281D1B", bgB: "#130E0D", orbA: "#E11D48", orbB: "#D97706",
      desc: "锯齿撕纸、美纹胶带与半调网点交叠，8 帧定格抽帧跳动，充满先锋杂志手作魂。",
      tags: ["8fps 定格抽帧", "锯齿撕纸拼贴"], work: "「复古视觉拼贴志」", footer: "STOP-MOTION PAPER COLLAGE"
    },
    {
      num: "10", id: "s10_mesh_glass", title: "弥散渐变玻璃拟态", en: "MESH GRADIENT & GLASS",
      accent: "#A78BFA", bgA: "#1A1436", bgB: "#0B081A", orbA: "#8B5CF6", orbB: "#38BDF8",
      desc: "暗幕下多层极光流体缓慢呼吸，悬浮磨砂玻璃掠过细腻流光边，通透高级。",
      tags: ["极光弥散流体", "光学磨砂高光"], work: "「极光折射体」", footer: "LIQUID AURORA GLASSMORPHISM",
      compactTitle: true
    },
    {
      num: "11", id: "s11_bauhaus_geo", title: "几何构成包豪斯", en: "BAUHAUS CONSTRUCTIVISM",
      accent: "#EF4444", bgA: "#221E1C", bgB: "#100E0D", orbA: "#DC2626", orbB: "#2563EB",
      desc: "红黄蓝三原色与严格模数网格，机械咬合旋转，致敬百年现代主义平面海报。",
      tags: ["瑞士模数网格", "三原色机械韵律"], work: "「形式追随功能 1919」", footer: "BAUHAUS MODULAR POSTER",
      compactTitle: true
    },
    {
      num: "12", id: "s12_retro_synthwave", title: "复古 Synthwave", en: "RETRO SYNTHWAVE 1984",
      accent: "#EC4899", bgA: "#260E33", bgB: "#100619", orbA: "#EC4899", orbB: "#06B6D4",
      desc: "80 年代镂空大夕阳与高速透视霓虹公路，配复古镀铬字与 CRT 扫描线，梦回 1984。",
      tags: ["3D 透视霓虹网", "复古镀铬光效"], work: "「1984 霓虹落日公路」", footer: "OUTRUN 1984 SYNTHWAVE",
      compactTitle: true
    },
    {
      num: "13", id: "s13_pixel_8bit", title: "像素风格", en: "8-BIT PIXEL ART",
      accent: "#4ADE80", bgA: "#14261E", bgB: "#09120E", orbA: "#22C55E", orbB: "#3B82F6",
      desc: "严格整数像素点阵零模糊放大，红帽勇者跑跳顶砖吃金币，瞬间唤醒红白机黄金记忆。",
      tags: ["240×135 整数像素", "最近邻锐利放大"], work: "「8-BIT 像素大冒险」", footer: "CRISP NEAREST-NEIGHBOR 8-BIT"
    },
    {
      num: "14", id: "s14_liquid_fluid", title: "液态流动", en: "LIQUID METABALL",
      accent: "#22D3EE", bgA: "#0B1D29", bgB: "#050B11", orbA: "#06B6D4", orbB: "#A855F7",
      desc: "实时光线步进液态融球，在表面张力下拉丝、分裂又重聚，折射出迷人彩虹水银光泽。",
      tags: ["GLSL 光线步进", "彩虹薄膜干涉"], work: "「水银幻彩融球」", footer: "RAYMARCHED LIQUID CHROME"
    },
    {
      num: "15", id: "s15_variety_typo", title: "综艺花字", en: "VARIETY POP TYPO",
      accent: "#FACC15", bgA: "#2E1512", bgB: "#150908", orbA: "#F97316", orbB: "#EAB308",
      desc: "放射光芒底纹配五层立体描边大字果冻砸屏，闪电星星乱飞，一秒点燃爆款情绪。",
      tags: ["五层立体描边", "果冻砸屏震动"], work: "「高能爆笑名场面」", footer: "HIGH-ENERGY VARIETY KINETIC"
    }
  ];

  // 确定性数学与缓动工具（严禁使用 Math.random / Date.now）
  const M = {
    clamp(v, lo, hi) { return v < lo ? lo : v > hi ? hi : v; },
    lerp(a, b, t) { return a + (b - a) * t; },
    invLerp(a, b, v) { return b === a ? 0 : M.clamp((v - a) / (b - a), 0, 1); },
    smooth(t) { t = M.clamp(t, 0, 1); return t * t * (3 - 2 * t); },
    easeOutCubic(t) { t = M.clamp(t, 0, 1); return 1 - Math.pow(1 - t, 3); },
    easeInOutCubic(t) { t = M.clamp(t, 0, 1); return t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2; },
    easeOutExpo(t) { t = M.clamp(t, 0, 1); return t >= 1 ? 1 : 1 - Math.pow(2, -10 * t); },
    easeOutBack(t, s) {
      t = M.clamp(t, 0, 1);
      const c1 = s == null ? 1.70158 : s;
      const c3 = c1 + 1;
      return 1 + c3 * Math.pow(t - 1, 3) + c1 * Math.pow(t - 1, 2);
    },
    easeOutElastic(t) {
      t = M.clamp(t, 0, 1);
      if (t <= 0 || t >= 1) return t;
      const c4 = (2 * Math.PI) / 3;
      return Math.pow(2, -10 * t) * Math.sin((t * 10 - 0.75) * c4) + 1;
    },
    easeOutBounce(t) {
      t = M.clamp(t, 0, 1);
      const n1 = 7.5625, d1 = 2.75;
      if (t < 1 / d1) return n1 * t * t;
      if (t < 2 / d1) { t -= 1.5 / d1; return n1 * t * t + 0.75; }
      if (t < 2.5 / d1) { t -= 2.25 / d1; return n1 * t * t + 0.9375; }
      t -= 2.625 / d1; return n1 * t * t + 0.984375;
    },
    hash(n) {
      const x = Math.sin(n * 127.1 + 311.7) * 43758.5453123;
      return x - Math.floor(x);
    },
    hash2(a, b) {
      const x = Math.sin(a * 127.1 + b * 311.7) * 43758.5453123;
      return x - Math.floor(x);
    },
    roundRect(c, x, y, w, h, r) {
      r = Math.min(r, w * 0.5, h * 0.5);
      c.beginPath();
      c.moveTo(x + r, y);
      c.lineTo(x + w - r, y);
      c.quadraticCurveTo(x + w, y, x + w, y + r);
      c.lineTo(x + w, y + h - r);
      c.quadraticCurveTo(x + w, y + h, x + w - r, y + h);
      c.lineTo(x + r, y + h);
      c.quadraticCurveTo(x, y + h, x, y + h - r);
      c.lineTo(x, y + r);
      c.quadraticCurveTo(x, y, x + r, y);
      c.closePath();
    },
    fmtTime(sec) {
      const s = Math.max(0, Math.floor(sec + 0.001));
      const mm = String(Math.floor(s / 60)).padStart(2, "0");
      const ss = String(s % 60).padStart(2, "0");
      return `${mm}:${ss}`;
    }
  };
  G15.M = M;

  // 全局唯一复用 2D 视窗画布（1200x675，零 DOM 重建开销、零内存增长）
  let _sharedCanvas = null;
  function getSharedCanvas() {
    if (!_sharedCanvas) {
      _sharedCanvas = document.createElement("canvas");
      _sharedCanvas.width = 1200;
      _sharedCanvas.height = 675;
    }
    return _sharedCanvas;
  }

  // 构建方案 A 暗房随色画廊框架，并调用具体风格绘制函数 drawFn(ctx2d, localT, dur, W, H)
  G15.renderGalleryFrame = function (styleIndex, ctx, drawFn) {
    const info = G15.STYLES[styleIndex];
    const localT = Math.max(0, ctx.localT);
    const dur = Math.max(0.1, ctx.duration);
    const prog = M.clamp(localT / dur, 0, 1);

    // 丝滑入场与尾端微淡出
    const enterP = M.easeOutCubic(M.clamp(localT / 0.45, 0, 1));
    const exitP = localT > dur - 0.25 ? M.easeOutCubic(M.clamp((dur - localT) / 0.25, 0, 1)) : 1;
    const visAlpha = Math.min(enterP, exitP);

    const orbDriftX = Math.sin(localT * 0.55 + styleIndex) * 42;
    const orbDriftY = Math.cos(localT * 0.42 + styleIndex * 1.7) * 28;
    const infoY = (1 - enterP) * 22;
    const vpScale = M.lerp(0.968, 1.0, enterP);
    const ruleW = Math.round(48 * M.easeOutCubic(M.clamp((localT - 0.08) / 0.42, 0, 1)));

    const root = document.createElement("div");
    root.className = "g15-stage";
    root.style.background = `radial-gradient(ellipse 110% 100% at 62% 45%, ${info.bgA} 0%, ${info.bgB} 72%, #05060a 100%)`;

    // 背景氛围光球
    const bg = document.createElement("div");
    bg.className = "g15-bg";
    bg.innerHTML = `
      <div class="g15-bg-orb-a" style="background:${info.orbA};transform:translate(${orbDriftX.toFixed(1)}px,${orbDriftY.toFixed(1)}px)"></div>
      <div class="g15-bg-orb-b" style="background:${info.orbB};transform:translate(${(-orbDriftX * 0.8).toFixed(1)}px,${(-orbDriftY * 0.9).toFixed(1)}px)"></div>
      <div class="g15-bg-vignette"></div>
    `;
    root.appendChild(bg);

    // 顶部系列栏
    const topbar = document.createElement("div");
    topbar.className = "g15-topbar";
    topbar.innerHTML = `
      <div class="g15-series">
        <span class="g15-series-dot" style="background:${info.accent};box-shadow:0 0 12px ${info.accent}"></span>
        <strong>Gemini</strong>
        <span>十五种视频风格 · 全片展映</span>
      </div>
      <div class="g15-series-right">ZERO-TEMPLATE FREE CANVAS · 1080P</div>
    `;
    root.appendChild(topbar);

    // 左侧策展信息栏
    const infoEl = document.createElement("div");
    infoEl.className = "g15-info";
    infoEl.style.opacity = visAlpha.toFixed(3);
    infoEl.style.transform = `translateY(${infoY.toFixed(2)}px)`;

    const tagsHtml = info.tags.map((t) => `<span class="g15-tag">${t}</span>`).join("");
    let segsHtml = "";
    for (let i = 0; i < 15; i++) {
      let fillPct = 0;
      let fillColor = info.accent;
      if (i < styleIndex) {
        fillPct = 100;
        fillColor = "rgba(255,255,255,0.52)";
      } else if (i === styleIndex) {
        fillPct = prog * 100;
        fillColor = info.accent;
      }
      segsHtml += `<div class="g15-seg"><div class="g15-seg-fill" style="width:${fillPct.toFixed(1)}%;background:${fillColor};${i === styleIndex ? `box-shadow:0 0 8px ${info.accent}` : ""}"></div></div>`;
    }

    const pulseAlpha = (0.55 + 0.45 * Math.sin(localT * 5.0)).toFixed(2);
    const showSec = Math.min(dur, localT);

    infoEl.innerHTML = `
      <div class="g15-info-top">
        <div class="g15-index">
          <span class="g15-index-num" style="color:${info.accent}">${info.num}</span>
          <span class="g15-index-total">/ 15</span>
        </div>
        <h1 class="g15-title${info.compactTitle ? " is-compact" : ""}">${info.title}</h1>
        <div class="g15-en">${info.en}</div>
        <div class="g15-rule" style="width:${ruleW}px;background:${info.accent}"></div>
        <p class="g15-desc">${info.desc}</p>
        <div class="g15-tags">${tagsHtml}</div>
      </div>
      <div class="g15-info-bottom">
        <div class="g15-work"><span>作品</span><strong>${info.work}</strong></div>
        <div class="g15-playback">
          <div class="g15-playing">
            <span class="g15-play-tri" style="color:${info.accent};opacity:${pulseAlpha}">▶</span>
            <span>正在播放</span>
          </div>
          <div class="g15-clock">${M.fmtTime(showSec)} / ${M.fmtTime(dur)}</div>
        </div>
        <div class="g15-progress-rail">${segsHtml}</div>
      </div>
    `;
    root.appendChild(infoEl);

    // 右侧 16:9 悬浮动画视窗
    const wrap = document.createElement("div");
    wrap.className = "g15-viewport-wrap";
    wrap.style.opacity = visAlpha.toFixed(3);
    wrap.style.transform = `scale(${vpScale.toFixed(4)})`;

    const glow = document.createElement("div");
    glow.className = "g15-viewport-glow";
    glow.style.background = `linear-gradient(135deg, ${info.accent}, ${info.orbB})`;
    wrap.appendChild(glow);

    const vp = document.createElement("div");
    vp.className = "g15-viewport";
    const cv = getSharedCanvas();
    const c2d = cv.getContext("2d");
    c2d.save();
    c2d.setTransform(1, 0, 0, 1, 0, 0);
    c2d.imageSmoothingEnabled = true;
    c2d.clearRect(0, 0, 1200, 675);
    drawFn(c2d, localT, dur, 1200, 675, info);
    c2d.restore();
    vp.appendChild(cv);
    wrap.appendChild(vp);

    const cap = document.createElement("div");
    cap.className = "g15-viewport-caption";
    cap.textContent = info.footer;
    wrap.appendChild(cap);

    root.appendChild(wrap);
    return root;
  };

  // ========================================================================
  // 片头：s00_intro（0.0s – 3.0s）
  // ========================================================================
  let _heroCanvas = null;
  function drawHeroBackdrop(t, isOutro) {
    if (!_heroCanvas) {
      _heroCanvas = document.createElement("canvas");
      _heroCanvas.width = 1920;
      _heroCanvas.height = 1080;
      _heroCanvas.style.cssText = "position:absolute;inset:0;width:1920px;height:1080px;pointer-events:none;";
    }
    const c = _heroCanvas.getContext("2d");
    c.clearRect(0, 0, 1920, 1080);

    // 动态星尘与微光波环
    const cx = 960, cy = 510;
    for (let r = 0; r < 3; r++) {
      const rad = 260 + r * 175 + Math.sin(t * 1.4 + r) * 18;
      c.save();
      c.strokeStyle = `rgba(165, 180, 252, ${(0.09 - r * 0.022).toFixed(3)})`;
      c.lineWidth = 1.5;
      c.setLineDash([8, 14]);
      c.lineDashOffset = -t * (30 + r * 15);
      c.beginPath();
      c.arc(cx, cy, rad, 0, Math.PI * 2);
      c.stroke();
      c.restore();
    }

    // 70 颗缓浮星点
    for (let i = 0; i < 70; i++) {
      const px = M.hash(i * 3.1) * 1920;
      const py = (M.hash(i * 7.3) * 1080 - t * (16 + M.hash(i) * 28) + 2160) % 1080;
      const rad = 1.2 + M.hash(i * 11.7) * 2.6;
      const a = 0.2 + 0.55 * (0.5 + 0.5 * Math.sin(t * 3.5 + i));
      const col = G15.STYLES[i % 15].accent;
      c.fillStyle = col;
      c.globalAlpha = a * (isOutro ? 0.65 : 0.85);
      c.beginPath();
      c.arc(px, py, rad, 0, Math.PI * 2);
      c.fill();
    }
    c.globalAlpha = 1;
    return _heroCanvas;
  }

  G15.renderers.s00_intro = function (ctx) {
    const t = Math.max(0, ctx.localT);
    const dur = Math.max(0.1, ctx.duration);
    const exitFade = t > dur - 0.32 ? M.easeOutCubic(M.clamp((dur - t) / 0.32, 0, 1)) : 1;

    const pKicker = M.easeOutCubic(M.clamp((t - 0.08) / 0.42, 0, 1));
    const pTitle = M.easeOutCubic(M.clamp((t - 0.25) / 0.55, 0, 1));
    const pSub = M.easeOutCubic(M.clamp((t - 0.55) / 0.48, 0, 1));

    const stage = document.createElement("div");
    stage.className = "g15-hero-stage";
    stage.appendChild(drawHeroBackdrop(t, false));

    const content = document.createElement("div");
    content.style.cssText = `position:relative;z-index:2;display:flex;flex-direction:column;align-items:center;opacity:${exitFade.toFixed(3)};transform:scale(${M.lerp(1.0, 1.03, t / dur).toFixed(4)})`;

    let swatches = "";
    for (let i = 0; i < 15; i++) {
      const st = G15.STYLES[i];
      const sp = M.easeOutBack(M.clamp((t - 0.85 - i * 0.06) / 0.32, 0, 1), 1.9);
      const glowPulse = Math.exp(-Math.pow((t - (1.05 + i * 0.06)) * 6, 2));
      const h = 10 + glowPulse * 14;
      swatches += `<div class="g15-swatch-pill" style="background:${st.accent};height:${h.toFixed(1)}px;opacity:${M.clamp(sp, 0, 1).toFixed(2)};transform:scaleY(${Math.max(0.1, sp).toFixed(3)});box-shadow:0 0 ${(8 + glowPulse * 18).toFixed(0)}px ${st.accent}"></div>`;
    }

    content.innerHTML = `
      <div class="g15-hero-kicker" style="opacity:${pKicker.toFixed(3)};transform:translateY(${((1 - pKicker) * 18).toFixed(1)}px)">GEMINI MOTION ANTHOLOGY · 15 STYLES</div>
      <div class="g15-hero-title" style="opacity:${pTitle.toFixed(3)};transform:translateY(${((1 - pTitle) * 28).toFixed(1)}px)">我经常使用 Gemini 制作视频的 15 种风格</div>
      <div class="g15-hero-sub" style="opacity:${pSub.toFixed(3)};transform:translateY(${((1 - pSub) * 18).toFixed(1)}px)">一幕一画 · 零模板自由画布原创动态展映</div>
      <div class="g15-swatch-row">${swatches}</div>
    `;
    stage.appendChild(content);
    return stage;
  };

  // ========================================================================
  // 片尾：s16_outro（138.0s – 140.0s）
  // ========================================================================
  G15.renderers.s16_outro = function (ctx) {
    const t = Math.max(0, ctx.localT);
    const dur = Math.max(0.1, ctx.duration);
    const enterP = M.easeOutCubic(M.clamp(t / 0.45, 0, 1));
    const fadeOut = t > dur - 0.35 ? M.easeOutCubic(M.clamp((dur - t) / 0.35, 0, 1)) : 1;

    const stage = document.createElement("div");
    stage.className = "g15-hero-stage";
    stage.appendChild(drawHeroBackdrop(t + 10, true));

    let dots = "";
    for (let i = 0; i < 15; i++) {
      const st = G15.STYLES[i];
      const dp = M.easeOutBack(M.clamp((t - 0.08 - i * 0.03) / 0.3, 0, 1), 1.8);
      dots += `<div style="width:14px;height:14px;border-radius:50%;background:${st.accent};box-shadow:0 0 14px ${st.accent};transform:scale(${Math.max(0.01, dp).toFixed(3)});opacity:${M.clamp(dp, 0, 1).toFixed(2)}"></div>`;
    }

    const content = document.createElement("div");
    content.style.cssText = `position:relative;z-index:2;display:flex;flex-direction:column;align-items:center;opacity:${(enterP * fadeOut).toFixed(3)};transform:translateY(${((1 - enterP) * 20).toFixed(1)}px)`;
    content.innerHTML = `
      <div style="display:flex;gap:18px;margin-bottom:38px;align-items:center">${dots}</div>
      <div class="g15-hero-title" style="font-size:66px;margin-bottom:18px">15 种视觉风格 · 全片展映完毕</div>
      <div class="g15-hero-sub" style="margin-bottom:0;font-size:22px;letter-spacing:0.18em;color:rgba(165,180,252,0.8)">ZERO-TEMPLATE FREE CANVAS · CREATED WITH GEMINI</div>
    `;
    stage.appendChild(content);
    return stage;
  };
})();


/* ==========================================================================
   风格 01 – 05 独立原创动画引擎
   01 逐帧手绘 | 02 等轴 2.5D | 03 扁平矢量 | 04 3D 渲染(Three.js) | 05 线条动画
   ========================================================================== */
(function () {
  "use strict";

  const G15 = window.__G15;
  const M = G15.M;

  // ========================================================================
  // 01 逐帧手绘 — 12fps 颤抖描边引擎 · 纸本爱迪生灯泡点亮 + 手绘涂鸦火箭升空
  // ========================================================================
  G15.renderers.s01_handdrawn = function (ctx) {
    return G15.renderGalleryFrame(0, ctx, function (c, t, dur, W, H) {
      const f12 = Math.floor(t * 12); // 严格 12fps 逐帧沸腾线时钟

      // 1. 暖米色素描纸 + 淡蓝笔记本方格 + 左侧装订线圈
      c.fillStyle = "#FAF3E3";
      c.fillRect(0, 0, W, H);

      // 纸纹微斑点（确定性）
      c.fillStyle = "rgba(139, 108, 66, 0.055)";
      for (let i = 0; i < 240; i++) {
        const rx = M.hash(i * 1.9) * W;
        const ry = M.hash(i * 4.7) * H;
        c.fillRect(rx, ry, 2 + M.hash(i * 9.1) * 3, 2);
      }
      // 淡蓝草图格线
      c.strokeStyle = "rgba(96, 165, 250, 0.16)";
      c.lineWidth = 1;
      for (let x = 80; x < W; x += 40) {
        c.beginPath(); c.moveTo(x, 0); c.lineTo(x, H); c.stroke();
      }
      for (let y = 0; y < H; y += 40) {
        c.beginPath(); c.moveTo(80, y); c.lineTo(W, y); c.stroke();
      }
      // 左侧红边线 + 装订螺旋孔
      c.strokeStyle = "rgba(239, 68, 68, 0.34)";
      c.lineWidth = 2;
      c.beginPath(); c.moveTo(84, 0); c.lineTo(84, H); c.stroke();
      for (let y = 46; y < H - 20; y += 54) {
        c.fillStyle = "#241910";
        c.beginPath(); c.arc(36, y, 10, 0, Math.PI * 2); c.fill();
        c.strokeStyle = "#4B5563";
        c.lineWidth = 4;
        c.beginPath(); c.arc(16, y, 22, -0.7, 0.7); c.stroke();
      }

      // 颤抖手绘辅助函数
      function jitter(seed, amp) {
        return (M.hash2(seed, f12 * 1.37) - 0.5) * 2 * (amp || 2.8);
      }
      function wobblePoly(pts, progress, color, lw, close) {
        if (progress <= 0 || pts.length < 2) return pts[0];
        const totalSegs = close ? pts.length : pts.length - 1;
        const drawSegs = totalSegs * M.clamp(progress, 0, 1);
        c.save();
        c.strokeStyle = color;
        c.lineWidth = lw;
        c.lineCap = "round";
        c.lineJoin = "round";
        let tip = pts[0];
        for (let pass = 0; pass < 2; pass++) {
          c.globalAlpha = pass === 0 ? 0.94 : 0.38;
          c.beginPath();
          const p0x = pts[0][0] + jitter(pass * 99 + 1, 2.2);
          const p0y = pts[0][1] + jitter(pass * 99 + 2, 2.2);
          c.moveTo(p0x, p0y);
          for (let i = 0; i < Math.ceil(drawSegs); i++) {
            const a = pts[i % pts.length];
            const b = pts[(i + 1) % pts.length];
            const segP = M.clamp(drawSegs - i, 0, 1);
            const tx = M.lerp(a[0], b[0], segP);
            const ty = M.lerp(a[1], b[1], segP);
            const mx = (a[0] + tx) * 0.5 + jitter(i * 17 + pass * 53, 2.5);
            const my = (a[1] + ty) * 0.5 + jitter(i * 31 + pass * 71, 2.5);
            c.quadraticCurveTo(mx, my, tx + jitter(i * 7 + pass * 19, 1.8), ty + jitter(i * 11 + pass * 29, 1.8));
            if (pass === 0) tip = [tx, ty];
          }
          c.stroke();
        }
        c.restore();
        return tip;
      }

      // 2. 灯泡坐标构造（左侧偏中）
      const bx = 430, by = 325;
      const bulbPts = [];
      for (let i = 0; i <= 26; i++) {
        const ang = (Math.PI * 0.72) + (i / 26) * (Math.PI * 1.56);
        const r = 118;
        bulbPts.push([bx + Math.cos(ang) * r, by - 30 + Math.sin(ang) * r]);
      }
      bulbPts.push([bx + 54, by + 115], [bx + 46, by + 152], [bx - 46, by + 152], [bx - 54, by + 115], bulbPts[0]);

      const pBulb = M.easeInOutCubic(M.clamp(t / 2.4, 0, 1));
      const pLit = M.easeOutBack(M.clamp((t - 2.8) / 0.45, 0, 1), 1.8);
      const pRocket = M.clamp((t - 5.4) / 3.4, 0, 1);

      // 点亮后的手绘金黄斜线填充与光芒射线
      if (pLit > 0.01) {
        c.save();
        // 手绘涂鸦黄光晕
        const g = c.createRadialGradient(bx, by - 25, 16, bx, by - 25, 220 * pLit);
        g.addColorStop(0, "rgba(251, 191, 36, 0.55)");
        g.addColorStop(0.6, "rgba(245, 158, 11, 0.22)");
        g.addColorStop(1, "rgba(251, 191, 36, 0)");
        c.fillStyle = g;
        c.beginPath(); c.arc(bx, by - 25, 220 * pLit, 0, Math.PI * 2); c.fill();

        // 灯泡内部马克笔斜线排线涂色
        c.beginPath();
        c.arc(bx, by - 30, 108, 0, Math.PI * 2);
        c.clip();
        c.strokeStyle = "rgba(251, 191, 36, 0.72)";
        c.lineWidth = 10;
        c.lineCap = "round";
        for (let k = -140; k <= 140; k += 18) {
          c.beginPath();
          c.moveTo(bx + k - 65 + jitter(k, 3), by - 140 + jitter(k + 3, 3));
          c.lineTo(bx + k + 75 + jitter(k + 5, 3), by + 95 + jitter(k + 7, 3));
          c.stroke();
        }
        c.restore();

        // 12 道逐帧抖动放射光芒
        for (let i = 0; i < 12; i++) {
          const ang = (i / 12) * Math.PI * 2 + (f12 % 2) * 0.04;
          const r1 = 148 + jitter(i * 13, 5);
          const r2 = 148 + (42 + (i % 2) * 26) * M.clamp(pLit, 0, 1.2) + jitter(i * 23, 8);
          wobblePoly(
            [[bx + Math.cos(ang) * r1, by - 30 + Math.sin(ang) * r1],
             [bx + Math.cos(ang) * r2, by - 30 + Math.sin(ang) * r2]],
            1, "#EA580C", 4.5, false
          );
        }
      }

      // 灯泡轮廓 + 底座螺纹 + 钨丝
      const pencilTip = wobblePoly(bulbPts, pBulb, "#1E293B", 5.2, false);
      if (t > 1.7) {
        const baseP = M.clamp((t - 1.7) / 0.7, 0, 1);
        wobblePoly([[bx - 42, by + 168], [bx + 42, by + 168]], baseP, "#1E293B", 4.5, false);
        wobblePoly([[bx - 38, by + 184], [bx + 38, by + 184]], baseP, "#1E293B", 4.5, false);
        wobblePoly([[bx - 24, by + 200], [bx + 24, by + 200]], baseP, "#1E293B", 5.0, false);
        // 钨丝螺旋
        const fil = [
          [bx - 24, by + 110], [bx - 26, by + 12], [bx - 12, by - 14],
          [bx, by + 8], [bx + 12, by - 14], [bx + 26, by + 12], [bx + 24, by + 110]
        ];
        wobblePoly(fil, baseP, pLit > 0.1 ? "#DC2626" : "#475569", 3.6, false);
      }

      // 正在勾勒灯泡时画出一支活灵活现的手绘黄杆铅笔
      if (t < 2.65) {
        const px = pencilTip[0], py = pencilTip[1];
        c.save();
        c.translate(px, py);
        c.rotate(-0.62 + Math.sin(t * 22) * 0.05);
        // 笔尖木头与笔芯
        c.fillStyle = "#FDE68A";
        c.beginPath(); c.moveTo(0, 0); c.lineTo(28, -11); c.lineTo(28, 11); c.closePath(); c.fill();
        c.fillStyle = "#1E293B";
        c.beginPath(); c.moveTo(0, 0); c.lineTo(10, -4); c.lineTo(10, 4); c.closePath(); c.fill();
        // 黄色笔杆
        c.fillStyle = "#F59E0B";
        c.fillRect(28, -11, 130, 22);
        c.strokeStyle = "#1E293B"; c.lineWidth = 3;
        c.strokeRect(28, -11, 130, 22);
        // 粉红橡皮头
        c.fillStyle = "#FB7185";
        c.fillRect(158, -11, 24, 22);
        c.strokeRect(158, -11, 24, 22);
        c.restore();
      }

      // 3. 右侧互动涂鸦：手绘涂鸦标注 + 5.4s 手绘小火箭点火冲天！
      if (t > 3.2) {
        const stP = M.easeOutBack(M.clamp((t - 3.2) / 0.45, 0, 1), 1.8);
        // 涂鸦小星星（4 颗）
        const stars = [[220, 140, 22], [655, 165, 26], [230, 470, 18], [670, 495, 22]];
        stars.forEach((s, idx) => {
          const sp = M.easeOutBack(M.clamp((t - 3.1 - idx * 0.14) / 0.35, 0, 1), 1.9);
          if (sp <= 0.01) return;
          c.save();
          c.translate(s[0] + jitter(idx * 41, 2.5), s[1] + jitter(idx * 43, 2.5));
          c.scale(sp, sp);
          c.rotate(Math.sin(f12 * 0.5 + idx) * 0.14);
          c.fillStyle = idx % 2 === 0 ? "#FBBF24" : "#F43F5E";
          c.strokeStyle = "#1E293B";
          c.lineWidth = 3;
          c.beginPath();
          for (let k = 0; k < 10; k++) {
            const rr = k % 2 === 0 ? s[2] : s[2] * 0.44;
            const aa = (k / 10) * Math.PI * 2 - Math.PI / 2;
            if (k === 0) c.moveTo(Math.cos(aa) * rr, Math.sin(aa) * rr);
            else c.lineTo(Math.cos(aa) * rr, Math.sin(aa) * rr);
          }
          c.closePath(); c.fill(); c.stroke();
          c.restore();
        });

        // 手绘虚线指向右区 + 大号手绘 "IDEA!" 标签框
        wobblePoly([[575, 250], [685, 200], [780, 188]], M.clamp((t - 3.5) / 0.6, 0, 1), "#EA580C", 3.5, false);
        c.save();
        c.translate(935, 178);
        c.rotate(-0.07 + jitter(99, 0.015));
        c.scale(stP, stP);
        c.fillStyle = "#FEF08A";
        c.strokeStyle = "#1E293B";
        c.lineWidth = 4.5;
        M.roundRect(c, -125, -48, 250, 96, 18);
        c.fill(); c.stroke();
        c.fillStyle = "#1E293B";
        c.font = "900 54px 'Comic Sans MS', 'KouboSans', sans-serif";
        c.textAlign = "center"; c.textBaseline = "middle";
        c.fillText("IDEA!", jitter(12, 1.5), 3 + jitter(13, 1.5));
        c.restore();
      }

      // 4. 5.4s 起手绘涂鸦小火箭从右下点火升空，带涂鸦云烟轨迹
      if (pRocket > 0) {
        const fly = M.easeInOutCubic(M.clamp((pRocket - 0.16) / 0.84, 0, 1));
        const rx = M.lerp(760, 1020, fly) + jitter(77, 2.2);
        const ry = M.lerp(565, 265, fly) + jitter(78, 2.2);
        const ang = -0.68 + Math.sin(f12 * 0.8) * 0.04;

        // 涂鸦卷曲云烟尾迹
        for (let k = 0; k < 10; k++) {
          const kt = fly - k * 0.07;
          if (kt < 0) continue;
          const sx = M.lerp(760, 1020, kt) - 38 + jitter(k * 19, 6);
          const sy = M.lerp(565, 265, kt) + 46 + jitter(k * 23, 6);
          const sr = (14 + k * 3.8) * (1 - k * 0.06);
          c.save();
          c.fillStyle = "rgba(255,255,255,0.88)";
          c.strokeStyle = "#475569";
          c.lineWidth = 2.8;
          c.beginPath(); c.arc(sx, sy, sr, 0, Math.PI * 2); c.fill(); c.stroke();
          c.restore();
        }

        // 手绘涂鸦火箭本体
        const rScale = M.easeOutBack(M.clamp(pRocket / 0.18, 0, 1), 1.8);
        c.save();
        c.translate(rx, ry);
        c.rotate(ang);
        c.scale(rScale, rScale);

        // 噼啪火焰（逐帧缩放）
        const fl = 1.0 + 0.25 * ((f12 % 3) - 1);
        c.fillStyle = "#F97316";
        c.strokeStyle = "#1E293B"; c.lineWidth = 3.2;
        c.beginPath();
        c.moveTo(-18, 52); c.lineTo(0, 52 + 52 * fl); c.lineTo(18, 52);
        c.closePath(); c.fill(); c.stroke();
        c.fillStyle = "#FDE047";
        c.beginPath();
        c.moveTo(-10, 52); c.lineTo(0, 52 + 30 * fl); c.lineTo(10, 52);
        c.closePath(); c.fill();

        // 尾翼
        c.fillStyle = "#EF4444";
        c.beginPath(); c.moveTo(-26, 20); c.lineTo(-50, 56); c.lineTo(-22, 48); c.closePath(); c.fill(); c.stroke();
        c.beginPath(); c.moveTo(26, 20); c.lineTo(50, 56); c.lineTo(22, 48); c.closePath(); c.fill(); c.stroke();

        // 机身
        c.fillStyle = "#FFFFFF";
        c.beginPath();
        c.moveTo(0, -68);
        c.quadraticCurveTo(36, -24, 28, 52);
        c.lineTo(-28, 52);
        c.quadraticCurveTo(-36, -24, 0, -68);
        c.closePath(); c.fill(); c.stroke();

        // 红色鼻锥
        c.fillStyle = "#EF4444";
        c.beginPath(); c.moveTo(0, -68); c.quadraticCurveTo(18, -46, 22, -26); c.lineTo(-22, -26); c.quadraticCurveTo(-18, -46, 0, -68); c.closePath(); c.fill(); c.stroke();

        // 舷窗
        c.fillStyle = "#38BDF8";
        c.beginPath(); c.arc(0, 6, 15, 0, Math.PI * 2); c.fill(); c.stroke();
        c.fillStyle = "#FFFFFF";
        c.beginPath(); c.arc(-5, 1, 4, 0, Math.PI * 2); c.fill();
        c.restore();
      }

      // 底部手绘帧号角标
      c.fillStyle = "rgba(30, 41, 59, 0.56)";
      c.font = "700 18px Consolas, monospace";
      c.fillText(`SKETCH FRAME #${String(f12 + 1).padStart(3, "0")}  //  12 FPS ON TWOS`, 112, H - 28);
    });
  };

  // ========================================================================
  // 02 等轴 2.5D — 精密 30° 轴测投影 · 能量算力工坊 + 能量导轨 + 悬浮核心
  // ========================================================================
  G15.renderers.s02_isometric = function (ctx) {
    return G15.renderGalleryFrame(1, ctx, function (c, t, dur, W, H) {
      // 深海科技暗青背景
      const bg = c.createRadialGradient(W * 0.52, H * 0.48, 30, W * 0.52, H * 0.48, W * 0.72);
      bg.addColorStop(0, "#0E2733");
      bg.addColorStop(0.6, "#08161F");
      bg.addColorStop(1, "#040A0F");
      c.fillStyle = bg;
      c.fillRect(0, 0, W, H);

      const OX = W * 0.51;
      const OY = H * 0.57;
      const U = 44; // 单位网格尺寸
      const COS30 = Math.cos(Math.PI / 6);
      const SIN30 = 0.5;

      function iso(x, y, z) {
        return [
          OX + (x - y) * U * COS30,
          OY + (x + y) * U * SIN30 - z * U
        ];
      }

      // 1. 精密等轴地板网格（随入场扩散）
      const gridP = M.easeOutCubic(M.clamp(t / 0.85, 0, 1));
      c.save();
      c.globalAlpha = gridP;
      const G = 5;
      // 地板底座厚度板
      const pA = iso(-G, -G, 0), pB = iso(G, -G, 0), pC = iso(G, G, 0), pD = iso(-G, G, 0);
      c.fillStyle = "rgba(15, 42, 56, 0.58)";
      c.beginPath();
      c.moveTo(pA[0], pA[1]); c.lineTo(pB[0], pB[1]); c.lineTo(pC[0], pC[1]); c.lineTo(pD[0], pD[1]);
      c.closePath(); c.fill();
      c.strokeStyle = "rgba(45, 212, 191, 0.34)";
      c.lineWidth = 1.6;
      c.stroke();

      c.strokeStyle = "rgba(45, 212, 191, 0.14)";
      c.lineWidth = 1;
      for (let i = -G; i <= G; i++) {
        const a1 = iso(i, -G, 0), a2 = iso(i, G, 0);
        c.beginPath(); c.moveTo(a1[0], a1[1]); c.lineTo(a2[0], a2[1]); c.stroke();
        const b1 = iso(-G, i, 0), b2 = iso(G, i, 0);
        c.beginPath(); c.moveTo(b1[0], b1[1]); c.lineTo(b2[0], b2[1]); c.stroke();
      }
      c.restore();

      // 2. 四条发光能量导轨（2.5s 起点亮并奔流数据脉冲）
      const rails = [
        [[-3.5, 0], [-1.2, 0]],
        [[3.5, 0], [1.2, 0]],
        [[0, -3.5], [0, -1.2]],
        [[0, 3.5], [0, 1.2]]
      ];
      const railP = M.easeOutCubic(M.clamp((t - 2.3) / 1.1, 0, 1));
      if (railP > 0) {
        rails.forEach((seg, idx) => {
          const p0 = iso(seg[0][0], seg[0][1], 0.03);
          const p1 = iso(
            M.lerp(seg[0][0], seg[1][0], railP),
            M.lerp(seg[0][1], seg[1][1], railP),
            0.03
          );
          c.save();
          c.strokeStyle = idx % 2 === 0 ? "#2DD4BF" : "#F59E0B";
          c.shadowColor = c.strokeStyle;
          c.shadowBlur = 14;
          c.lineWidth = 4;
          c.beginPath(); c.moveTo(p0[0], p0[1]); c.lineTo(p1[0], p1[1]); c.stroke();
          // 奔流数据包
          if (t > 2.8) {
            for (let k = 0; k < 2; k++) {
              const u = ((t - 2.8) * 0.95 + k * 0.5 + idx * 0.17) % 1;
              const px = M.lerp(seg[0][0], seg[1][0], u);
              const py = M.lerp(seg[0][1], seg[1][1], u);
              const pt = iso(px, py, 0.08);
              c.fillStyle = "#FFFFFF";
              c.beginPath(); c.arc(pt[0], pt[1], 5, 0, Math.PI * 2); c.fill();
            }
          }
          c.restore();
        });
      }

      // 通用 3D 等轴长方体绘制（带高光棱边）
      function drawIsoBox(x, y, z, w, d, h, topC, leftC, rightC, glowCol) {
        const p000 = iso(x, y, z);
        const p100 = iso(x + w, y, z);
        const p110 = iso(x + w, y + d, z);
        const p010 = iso(x, y + d, z);
        const p001 = iso(x, y, z + h);
        const p101 = iso(x + w, y, z + h);
        const p111 = iso(x + w, y + d, z + h);
        const p011 = iso(x, y + d, z + h);

        c.save();
        if (glowCol) {
          c.shadowColor = glowCol;
          c.shadowBlur = 24;
        }
        // 左面 (y = y+d)
        c.fillStyle = leftC;
        c.beginPath();
        c.moveTo(p010[0], p010[1]); c.lineTo(p110[0], p110[1]);
        c.lineTo(p111[0], p111[1]); c.lineTo(p011[0], p011[1]);
        c.closePath(); c.fill();

        // 右面 (x = x+w)
        c.fillStyle = rightC;
        c.beginPath();
        c.moveTo(p100[0], p100[1]); c.lineTo(p110[0], p110[1]);
        c.lineTo(p111[0], p111[1]); c.lineTo(p101[0], p101[1]);
        c.closePath(); c.fill();

        // 顶面 (z = z+h)
        c.fillStyle = topC;
        c.beginPath();
        c.moveTo(p001[0], p001[1]); c.lineTo(p101[0], p101[1]);
        c.lineTo(p111[0], p111[1]); c.lineTo(p011[0], p011[1]);
        c.closePath(); c.fill();

        // 精细顶面亮棱线
        c.shadowBlur = 0;
        c.strokeStyle = "rgba(255,255,255,0.38)";
        c.lineWidth = 1.2;
        c.beginPath();
        c.moveTo(p011[0], p011[1]); c.lineTo(p111[0], p111[1]); c.lineTo(p101[0], p101[1]);
        c.moveTo(p111[0], p111[1]); c.lineTo(p110[0], p110[1]);
        c.stroke();
        c.restore();
      }

      // 3. 场景中全部模块按深度 (x+y) 排序绘制，确保 100% 真实遮挡！
      const coreLift = M.easeOutElastic(M.clamp((t - 5.6) / 1.4, 0, 1));
      const coreHover = t > 5.6 ? 0.55 * coreLift + Math.sin((t - 5.6) * 3.0) * 0.14 : 0;

      const blocks = [
        // 远端服务器塔
        { x: -3.6, y: -3.2, w: 1.4, d: 1.4, h: 2.2, delay: 0.45, top: "#38BDF8", left: "#0284C7", right: "#0C4A6E" },
        { x: 0.0, y: -4.1, w: 1.5, d: 1.2, h: 1.5, delay: 0.75, top: "#2DD4BF", left: "#0D9488", right: "#115E59" },
        { x: -4.1, y: -0.6, w: 1.2, d: 1.5, h: 1.6, delay: 1.05, top: "#A78BFA", left: "#7C3AED", right: "#4C1D95" },
        { x: 2.5, y: -3.4, w: 1.3, d: 1.3, h: 2.5, delay: 1.35, top: "#FDE047", left: "#CA8A04", right: "#713F12" },
        // 中央底座 + 悬浮能量核心
        { x: -1.1, y: -1.1, w: 2.2, d: 2.2, h: 0.42, delay: 0.2, top: "#1E3A4C", left: "#102533", right: "#081721" },
        { x: -0.82, y: -0.82, w: 1.64, d: 1.64, h: 1.64, zAdd: 0.55 + coreHover, delay: 0.9,
          top: "#A7F3D0", left: "#2DD4BF", right: "#0F766E", glow: "#2DD4BF", isCore: true },
        // 近景能量电容与金色输出模块
        { x: -3.3, y: 2.2, w: 1.4, d: 1.3, h: 1.25, delay: 1.65, top: "#67E8F9", left: "#0891B2", right: "#164E63" },
        { x: 2.6, y: -0.6, w: 1.4, d: 1.4, h: 1.75, delay: 1.95, top: "#FBBF24", left: "#D97706", right: "#78350F", glow: "rgba(251,191,36,0.4)" },
        { x: -0.6, y: 2.7, w: 1.4, d: 1.3, h: 1.1, delay: 2.15, top: "#FB7185", left: "#E11D48", right: "#881337" }
      ];

      blocks.sort((a, b) => (a.x + a.y) - (b.x + b.y));
      blocks.forEach((b) => {
        const dropP = M.easeOutBounce(M.clamp((t - b.delay) / 0.72, 0, 1));
        if (t < b.delay) return;
        const zFall = (1 - dropP) * 4.5 + (b.zAdd || 0);
        // 落地冲击菱形光波
        const impactT = t - (b.delay + 0.3);
        if (impactT > 0 && impactT < 0.7 && !b.isCore) {
          const impP = impactT / 0.7;
          const pad = impP * 0.9;
          const r1 = iso(b.x - pad, b.y - pad, 0.02);
          const r2 = iso(b.x + b.w + pad, b.y - pad, 0.02);
          const r3 = iso(b.x + b.w + pad, b.y + b.d + pad, 0.02);
          const r4 = iso(b.x - pad, b.y + b.d + pad, 0.02);
          c.save();
          c.strokeStyle = b.top;
          c.globalAlpha = (1 - impP) * 0.55;
          c.lineWidth = 2;
          c.beginPath();
          c.moveTo(r1[0], r1[1]); c.lineTo(r2[0], r2[1]); c.lineTo(r3[0], r3[1]); c.lineTo(r4[0], r4[1]);
          c.closePath(); c.stroke();
          c.restore();
        }
        drawIsoBox(b.x, b.y, zFall, b.w, b.d, b.h, b.top, b.left, b.right, b.glow);
      });

      // 4. 5.6s 起：中央核心升空外围等轴能量线框护盾 + 悬浮数据卫星
      if (t > 5.6) {
        const sp = M.easeOutCubic(M.clamp((t - 5.6) / 0.8, 0, 1));
        const sR = 1.35 + Math.sin(t * 2.6) * 0.08;
        const zMid = 1.6 + coreHover;
        // 悬浮卫星小立方体绕中心旋转
        for (let k = 0; k < 3; k++) {
          const ang = t * 1.4 + (k * Math.PI * 2) / 3;
          const sx = Math.cos(ang) * 2.15 - 0.16;
          const sy = Math.sin(ang) * 2.15 - 0.16;
          const sz = zMid + Math.sin(t * 3 + k * 2) * 0.25;
          drawIsoBox(sx, sy, sz, 0.34, 0.34, 0.34, "#FFFFFF", "#5EEAD4", "#0D9488", "#2DD4BF");
        }
        // 能量光环框
        const q1 = iso(-sR, -sR, zMid), q2 = iso(sR, -sR, zMid), q3 = iso(sR, sR, zMid), q4 = iso(-sR, sR, zMid);
        c.save();
        c.strokeStyle = "#5EEAD4";
        c.globalAlpha = sp * 0.65;
        c.lineWidth = 2;
        c.setLineDash([8, 6]);
        c.lineDashOffset = -t * 36;
        c.beginPath();
        c.moveTo(q1[0], q1[1]); c.lineTo(q2[0], q2[1]); c.lineTo(q3[0], q3[1]); c.lineTo(q4[0], q4[1]);
        c.closePath(); c.stroke();
        c.restore();

        // 顶部全息状态铭牌
        c.save();
        c.globalAlpha = sp;
        const badgePos = iso(0, 0, 4.1 + coreHover * 0.4);
        M.roundRect(c, badgePos[0] - 122, badgePos[1] - 20, 244, 38, 19);
        c.fillStyle = "rgba(13, 148, 136, 0.28)";
        c.fill();
        c.strokeStyle = "#2DD4BF"; c.lineWidth = 1.5; c.stroke();
        c.fillStyle = "#CCFBF1";
        c.font = "700 15px Consolas, monospace";
        c.textAlign = "center"; c.textBaseline = "middle";
        c.fillText("CORE ONLINE // 99.8%", badgePos[0], badgePos[1]);
        c.restore();
      }
    });
  };

  // ========================================================================
  // 03 扁平矢量 — 现代饱和四色几何动态编舞 + 品牌太阳徽标重组
  // ========================================================================
  G15.renderers.s03_flat_vector = function (ctx) {
    return G15.renderGalleryFrame(2, ctx, function (c, t, dur, W, H) {
      // 干净浅灰蓝底 + 极简波点矩阵
      c.fillStyle = "#EFF5FB";
      c.fillRect(0, 0, W, H);
      c.fillStyle = "rgba(15, 23, 42, 0.08)";
      for (let gx = 48; gx < W; gx += 48) {
        for (let gy = 48; gy < H; gy += 48) {
          c.beginPath(); c.arc(gx, gy, 2.2, 0, Math.PI * 2); c.fill();
        }
      }

      const cx = W * 0.5, cy = H * 0.5;
      const COL = { blue: "#2563EB", coral: "#F43F5E", yellow: "#FACC15", mint: "#10B981", ink: "#0F172A" };

      // 三幕时间阶段：0–2.85 弹球分裂 | 2.65–5.75 几何编舞三联面板 | 5.45–9.0 太阳徽标无缝叠化绽放（彻底零空帧）
      if (t < 2.95) {
        const drop = M.easeOutBounce(M.clamp(t / 1.05, 0, 1));
        const split = M.easeOutBack(M.clamp((t - 1.25) / 0.95, 0, 1), 1.6);
        const exit0 = t > 2.60 ? 1 - M.easeInOutCubic((t - 2.60) / 0.35) : 1;
        c.save();
        c.globalAlpha = exit0;

        // 底部弹性色条被撞弯
        const bend = Math.exp(-Math.pow((t - 0.38) * 9, 2)) * 28;
        c.strokeStyle = COL.ink; c.lineWidth = 10; c.lineCap = "round";
        c.beginPath();
        c.moveTo(240, 500);
        c.quadraticCurveTo(cx, 500 + bend, W - 240, 500);
        c.stroke();

        // 中央主球 → 裂变出四大扁平矢量模块
        const ballY = M.lerp(90, 420, drop) - split * 95;
        const r = M.lerp(70, 52, split);

        // 四散模块
        if (split > 0.01) {
          // 左上钴蓝半圆拱
          c.save();
          c.translate(M.lerp(cx, 310, split), M.lerp(ballY, 225, split));
          c.rotate(split * 0.45);
          c.fillStyle = COL.blue;
          c.beginPath(); c.arc(0, 0, 88 * split, Math.PI, 0); c.closePath(); c.fill();
          c.restore();

          // 右上明黄斜切三角
          c.save();
          c.translate(M.lerp(cx, 890, split), M.lerp(ballY, 220, split));
          c.rotate(-split * 0.55);
          c.fillStyle = COL.yellow;
          c.beginPath(); c.moveTo(0, -82 * split); c.lineTo(86 * split, 68 * split); c.lineTo(-86 * split, 68 * split); c.closePath(); c.fill();
          c.restore();

          // 左下翡翠胶囊
          c.save();
          c.translate(M.lerp(cx, 330, split), M.lerp(ballY, 435, split));
          c.rotate(-0.22 * split);
          c.fillStyle = COL.mint;
          M.roundRect(c, -96 * split, -34 * split, 192 * split, 68 * split, 34 * split);
          c.fill();
          c.restore();

          // 右下墨黑环
          c.save();
          c.translate(M.lerp(cx, 875, split), M.lerp(ballY, 430, split));
          c.strokeStyle = COL.ink; c.lineWidth = 26 * split;
          c.beginPath(); c.arc(0, 0, 62 * split, 0, Math.PI * 2); c.stroke();
          c.restore();
        }

        // 核心珊瑚红圆球
        c.fillStyle = COL.coral;
        c.beginPath(); c.arc(cx, ballY, r, 0, Math.PI * 2); c.fill();
        c.fillStyle = "#FFFFFF";
        c.beginPath(); c.arc(cx - r * 0.28, ballY - r * 0.28, r * 0.16, 0, Math.PI * 2); c.fill();
        c.restore();
      }
      if (t >= 2.65 && t < 5.85) {
        // 中段：三列现代瑞士矢量模块化动态图形面板
        const lt = t - 2.65;
        const pIn = M.easeOutBack(M.clamp(lt / 0.52, 0, 1), 1.4);
        const pOut = t > 5.45 ? 1 - M.easeInOutCubic((t - 5.45) / 0.40) : 1;
        const sc = pIn * pOut;

        // 面板 1（左）：动态互咬双几何齿轮 + 钴蓝圆底
        c.save();
        c.translate(285, cy);
        c.scale(sc, sc);
        c.fillStyle = COL.blue;
        M.roundRect(c, -155, -205, 310, 410, 28); c.fill();
        // 大黄圆扇形转盘
        c.save();
        c.translate(0, -45);
        c.rotate(lt * 2.2);
        c.fillStyle = COL.yellow;
        c.beginPath(); c.moveTo(0, 0); c.arc(0, 0, 96, 0, Math.PI * 1.5); c.closePath(); c.fill();
        c.fillStyle = COL.ink;
        c.beginPath(); c.arc(0, 0, 28, 0, Math.PI * 2); c.fill();
        c.restore();
        // 下方 3 条弹跳横条
        for (let i = 0; i < 3; i++) {
          const bw = 90 + 115 * (0.5 + 0.5 * Math.sin(lt * 4.5 + i * 1.4));
          c.fillStyle = i === 1 ? "#FFFFFF" : COL.coral;
          M.roundRect(c, -110, 88 + i * 32, bw, 18, 9); c.fill();
        }
        c.restore();

        // 面板 2（中）：珊瑚撞色动态条形图 + 悬浮白圆
        c.save();
        c.translate(cx, cy);
        c.scale(sc, sc);
        c.fillStyle = COL.ink;
        M.roundRect(c, -145, -205, 290, 410, 28); c.fill();
        const barColors = [COL.coral, COL.yellow, COL.mint, COL.blue];
        for (let i = 0; i < 4; i++) {
          const bh = 70 + 160 * (0.5 + 0.5 * Math.sin(lt * 5.2 - i * 0.9));
          c.fillStyle = barColors[i];
          M.roundRect(c, -104 + i * 56, 155 - bh, 38, bh, 19); c.fill();
        }
        // 顶部漂浮双色半圆
        c.fillStyle = "#FFFFFF";
        c.beginPath(); c.arc(0, -115 + Math.sin(lt * 4) * 10, 42, Math.PI, 0); c.fill();
        c.fillStyle = COL.coral;
        c.beginPath(); c.arc(0, -115 + Math.sin(lt * 4) * 10, 42, 0, Math.PI); c.fill();
        c.restore();

        // 面板 3（右）：翡翠底几何波形 + 旋转菱形
        c.save();
        c.translate(W - 285, cy);
        c.scale(sc, sc);
        c.fillStyle = COL.mint;
        M.roundRect(c, -155, -205, 310, 410, 28); c.fill();
        c.save();
        c.translate(0, -35);
        c.rotate(-lt * 1.8);
        c.fillStyle = "#FFFFFF";
        M.roundRect(c, -70, -70, 140, 140, 22); c.fill();
        c.fillStyle = COL.coral;
        c.beginPath(); c.arc(0, 0, 38, 0, Math.PI * 2); c.fill();
        c.restore();
        // 矢量正弦波
        c.strokeStyle = COL.ink; c.lineWidth = 10; c.lineCap = "round";
        c.beginPath();
        for (let x = -110; x <= 110; x += 6) {
          const y = 115 + Math.sin((x * 0.045) + lt * 7) * 26;
          if (x === -110) c.moveTo(x, y); else c.lineTo(x, y);
        }
        c.stroke();
        c.restore();
      }
      if (t >= 5.35) {
        // 后段：收束绽放高定扁平矢量品牌太阳徽标（5.35s 即启幕与中段无缝交叉，绝无空白！）
        const lt = t - 5.35;
        const pPop = M.easeOutElastic(M.clamp(lt / 0.85, 0, 1));

        // 旋转外虚线矢量环
        c.save();
        c.translate(cx, cy);
        c.rotate(lt * 0.65);
        c.strokeStyle = COL.blue; c.lineWidth = 6; c.setLineDash([20, 18]);
        c.beginPath(); c.arc(0, 0, 232 * M.clamp(pPop, 0, 1.15), 0, Math.PI * 2); c.stroke();
        c.restore();

        // 12 片扁平胶囊花瓣放射
        c.save();
        c.translate(cx, cy);
        c.rotate(-lt * 0.45);
        const pal = [COL.blue, COL.coral, COL.yellow, COL.mint];
        for (let i = 0; i < 12; i++) {
          const ang = (i / 12) * Math.PI * 2;
          const pr = M.easeOutBack(M.clamp((lt - i * 0.025) / 0.42, 0, 1), 1.8);
          c.save();
          c.rotate(ang);
          c.fillStyle = pal[i % 4];
          M.roundRect(c, 128 * pr, -18, 66 * pr, 36, 18);
          c.fill();
          c.restore();
        }
        c.restore();

        // 中心几何双环主体
        c.save();
        c.translate(cx, cy);
        c.scale(pPop, pPop);
        c.fillStyle = COL.ink;
        c.beginPath(); c.arc(0, 0, 114, 0, Math.PI * 2); c.fill();
        c.fillStyle = COL.yellow;
        c.beginPath(); c.arc(0, 0, 74, -Math.PI * 0.75, Math.PI * 0.25); c.closePath(); c.fill();
        c.fillStyle = COL.coral;
        c.beginPath(); c.arc(0, 0, 74, Math.PI * 0.25, Math.PI * 1.25); c.closePath(); c.fill();
        c.fillStyle = "#FFFFFF";
        c.beginPath(); c.arc(0, 0, 30, 0, Math.PI * 2); c.fill();
        c.restore();
      }
    });
  };

  // ========================================================================
  // 04 3D 渲染 — 真 Three.js WebGL 物理材质（468 根动态波浪柱阵 + 清漆充气软糖 + 镜面铬球）
  // ========================================================================
  let _three3D = null;
  function initThree3D() {
    if (_three3D !== null) return _three3D;
    if (!window.THREE) { _three3D = false; return false; }
    try {
      const THREE = window.THREE;
      const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false, preserveDrawingBuffer: true });
      renderer.setSize(1200, 675, false);
      renderer.setPixelRatio(1);
      renderer.toneMapping = THREE.ACESFilmicToneMapping;
      renderer.toneMappingExposure = 1.18;
      renderer.shadowMap.enabled = true;
      renderer.shadowMap.type = THREE.PCFSoftShadowMap;

      const scene = new THREE.Scene();
      scene.background = new THREE.Color(0xdfd5f5);
      scene.fog = new THREE.Fog(0xdfd5f5, 16, 36);

      const camera = new THREE.PerspectiveCamera(34, 1200 / 675, 0.1, 100);
      camera.position.set(0, 6.2, 13.8);
      camera.lookAt(0, 0.7, 0);

      // 程序化摄影棚软箱环境贴图（给铬球和软糖提供极其逼真的高光反射窗！）
      const pmrem = new THREE.PMREMGenerator(renderer);
      const envScene = new THREE.Scene();
      envScene.background = new THREE.Color(0x524075);
      const box1 = new THREE.Mesh(new THREE.PlaneGeometry(14, 10), new THREE.MeshBasicMaterial({ color: 0xffffff, side: THREE.DoubleSide }));
      box1.position.set(0, 9, 4); box1.rotation.x = Math.PI / 2; envScene.add(box1);
      const box2 = new THREE.Mesh(new THREE.PlaneGeometry(10, 10), new THREE.MeshBasicMaterial({ color: 0xffb3d9, side: THREE.DoubleSide }));
      box2.position.set(-10, 4, 2); box2.rotation.y = Math.PI / 2; envScene.add(box2);
      const box3 = new THREE.Mesh(new THREE.PlaneGeometry(10, 10), new THREE.MeshBasicMaterial({ color: 0xa5f3fc, side: THREE.DoubleSide }));
      box3.position.set(10, 4, 2); box3.rotation.y = -Math.PI / 2; envScene.add(box3);
      scene.environment = pmrem.fromScene(envScene, 0.04).texture;
      pmrem.dispose();

      // 三点柔和摄影棚打光
      scene.add(new THREE.AmbientLight(0xede9fe, 0.85));
      const key = new THREE.DirectionalLight(0xfff5fb, 1.55);
      key.position.set(6, 12, 8);
      key.castShadow = true;
      key.shadow.mapSize.set(1024, 1024);
      key.shadow.camera.near = 2; key.shadow.camera.far = 35;
      key.shadow.camera.left = -9; key.shadow.camera.right = 9;
      key.shadow.camera.top = 9; key.shadow.camera.bottom = -9;
      scene.add(key);

      const rim = new THREE.PointLight(0xff77c2, 1.6, 26);
      rim.position.set(-7, 5, -5);
      scene.add(rim);

      // 704 根密实圆顶薰衣草紫胶囊柱阵（InstancedMesh · 绒毯般紧致无白缝）
      const COLS = 32, ROWS = 22;
      const capGeo = typeof THREE.CapsuleGeometry === "function"
        ? new THREE.CapsuleGeometry(0.24, 1.5, 8, 16)
        : new THREE.CylinderGeometry(0.25, 0.25, 2.0, 16);
      const capMat = new THREE.MeshStandardMaterial({ color: 0xa78bfa, roughness: 0.34, metalness: 0.08 });
      const inst = new THREE.InstancedMesh(capGeo, capMat, COLS * ROWS);
      inst.receiveShadow = true;
      inst.castShadow = true;
      scene.add(inst);

      // 4 枚高光泽樱粉充气软糖 3D 造型（致敬 soft. 软糯材质感！）
      const softMat = new THREE.MeshPhysicalMaterial({
        color: 0xff5fa8,
        roughness: 0.14,
        metalness: 0.04,
        clearcoat: 1.0,
        clearcoatRoughness: 0.06,
        reflectivity: 0.95
      });

      const s1 = new THREE.Mesh(new THREE.TorusKnotGeometry(0.68, 0.25, 80, 18, 2, 3), softMat);
      const s2 = new THREE.Mesh(new THREE.TorusGeometry(0.82, 0.34, 24, 48), softMat);
      const s3 = new THREE.Mesh(new THREE.OctahedronGeometry(0.95, 3), softMat);
      const s4 = new THREE.Mesh(new THREE.TorusGeometry(0.76, 0.32, 24, 48, Math.PI * 1.45), softMat);
      const softPieces = [
        { mesh: s1, x: -3.2, z: 0.2, delay: 0.45, baseY: 1.25 },
        { mesh: s2, x: -1.1, z: -0.1, delay: 1.05, baseY: 1.25 },
        { mesh: s3, x: 1.0, z: 0.15, delay: 1.65, baseY: 1.22 },
        { mesh: s4, x: 2.9, z: -0.1, delay: 2.15, baseY: 1.28 }
      ];
      softPieces.forEach((p) => { p.mesh.castShadow = true; p.mesh.receiveShadow = true; scene.add(p.mesh); });

      // 右侧重磅镜面镀铬金属球（「句号」撞击波源）
      const chromeMat = new THREE.MeshPhysicalMaterial({
        color: 0xf4f6ff,
        metalness: 0.98,
        roughness: 0.03,
        clearcoat: 1.0,
        clearcoatRoughness: 0.02
      });
      const chromeBall = new THREE.Mesh(new THREE.SphereGeometry(0.86, 48, 48), chromeMat);
      chromeBall.castShadow = true;
      scene.add(chromeBall);

      _three3D = { THREE, renderer, scene, camera, inst, COLS, ROWS, softPieces, chromeBall, dummy: new THREE.Object3D() };
      return _three3D;
    } catch (e) {
      _three3D = false;
      return false;
    }
  }

  G15.renderers.s04_render_3d = function (ctx) {
    return G15.renderGalleryFrame(3, ctx, function (c, t, dur, W, H) {
      const ctx3 = initThree3D();
      if (ctx3) {
        const { renderer, scene, camera, inst, COLS, ROWS, softPieces, chromeBall, dummy } = ctx3;

        // 镜面铬球 3.0s 从右上抛物线砸落，压出物理同心冲击波
        const ballStart = 2.95;
        const ballP = M.clamp((t - ballStart) / 1.15, 0, 1);
        const ballDrop = M.easeOutBounce(ballP);
        const bx = M.lerp(6.8, 4.7, M.easeOutCubic(ballP));
        const by = t < ballStart ? 10 : M.lerp(7.5, 1.02, ballDrop);
        const bz = 0.45;
        chromeBall.position.set(bx, by, bz);
        chromeBall.visible = t >= ballStart;
        chromeBall.rotation.y = t * 0.8;

        // 冲击波传播时间
        const waveT = Math.max(0, t - (ballStart + 0.42));

        // 4 枚软糖物理落地 + 果冻挤压回弹
        softPieces.forEach((p, idx) => {
          const lp = M.clamp((t - p.delay) / 0.95, 0, 1);
          const b = M.easeOutBounce(lp);
          const impact = Math.exp(-Math.pow((t - (p.delay + 0.35)) * 7, 2));
          p.mesh.visible = t >= p.delay;
          p.mesh.position.set(p.x, M.lerp(6.8, p.baseY, b) + Math.sin(t * 2.2 + idx) * 0.06, p.z);
          p.mesh.scale.set(1 + impact * 0.22, 1 - impact * 0.24, 1 + impact * 0.22);
          p.mesh.rotation.set(Math.sin(t * 0.9 + idx) * 0.25, t * 0.65 + idx * 1.1, Math.cos(t * 0.7 + idx) * 0.15);
        });

        // 更新 704 根密实圆顶薰衣草柱阵高度（柔波 + 软糖压痕 + 铬球冲击波）
        let id = 0;
        for (let r = 0; r < ROWS; r++) {
          for (let col = 0; col < COLS; col++) {
            const wx = (col - (COLS - 1) * 0.5) * 0.51;
            const wz = (r - (ROWS - 1) * 0.5) * 0.51;
            let wy = -0.78 + Math.sin(wx * 0.55 + t * 2.0) * 0.12 + Math.cos(wz * 0.65 - t * 1.5) * 0.08;

            // 软糖压痕
            for (let k = 0; k < softPieces.length; k++) {
              const sp = softPieces[k];
              if (t > sp.delay + 0.32) {
                const dist = Math.hypot(wx - sp.x, wz - sp.z);
                if (dist < 1.35) wy -= (1.35 - dist) * 0.24;
              }
            }
            // 铬球砸落扩散冲击波
            if (waveT > 0) {
              const distB = Math.hypot(wx - 4.7, wz - 0.45);
              const front = waveT * 6.8;
              const ring = Math.exp(-Math.pow((distB - front) * 0.85, 2)) * Math.exp(-waveT * 0.75);
              wy += Math.sin((distB - front) * 3.8) * ring * 0.52;
              if (distB < 1.4) wy -= (1.4 - distB) * 0.38 * M.clamp(waveT * 3, 0, 1);
            }

            dummy.position.set(wx, wy, wz);
            dummy.updateMatrix();
            inst.setMatrixAt(id++, dummy.matrix);
          }
        }
        inst.instanceMatrix.needsUpdate = true;

        // 电影级平滑轨道推进运镜
        const camOrbit = M.easeInOutCubic(M.clamp((t - 4.8) / 4.0, 0, 1));
        const ang = (camOrbit - 0.15) * 0.42;
        const radius = M.lerp(13.6, 11.4, M.easeOutCubic(t / dur));
        camera.position.set(Math.sin(ang) * radius, M.lerp(6.4, 4.9, t / dur), Math.cos(ang) * radius);
        camera.lookAt(0.3, 0.8, 0);

        renderer.render(scene, camera);
        c.drawImage(renderer.domElement, 0, 0, W, H);
      } else {
        // 备用高质感 2D 软糖渐变保底（仅当无 WebGL 时触发）
        const bg = c.createLinearGradient(0, 0, 0, H);
        bg.addColorStop(0, "#EDE9FE"); bg.addColorStop(1, "#C4B5FD");
        c.fillStyle = bg; c.fillRect(0, 0, W, H);
      }

      // 电影级前景微光字标（克制宽距，居中精致）
      const capP = M.easeOutCubic(M.clamp((t - 5.0) / 0.8, 0, 1));
      if (capP > 0.01) {
        c.save();
        c.globalAlpha = capP * 0.86;
        M.roundRect(c, W * 0.5 - 230, H - 82, 460, 42, 21);
        c.fillStyle = "rgba(255, 255, 255, 0.42)";
        c.fill();
        c.fillStyle = "#3B2856";
        c.font = "700 17px Consolas, 'KouboSans', sans-serif";
        c.textAlign = "center";
        c.textBaseline = "middle";
        c.fillText("S O F T N E S S   C A R R I E S   W E I G H T", W * 0.5, H - 61);
        c.restore();
      }
    });
  };

  // ========================================================================
  // 05 线条动画 — 建筑蓝图单线弧长勾勒 + CAD 尺寸标尺 + 冰蓝扫描光幕
  // ========================================================================
  G15.renderers.s05_line_art = function (ctx) {
    return G15.renderGalleryFrame(4, ctx, function (c, t, dur, W, H) {
      // 深邃蓝图墨蓝底
      const bg = c.createLinearGradient(0, 0, W, H);
      bg.addColorStop(0, "#0A1529");
      bg.addColorStop(1, "#050B16");
      c.fillStyle = bg;
      c.fillRect(0, 0, W, H);

      // 蓝图精密坐标网 + 四角十字准星
      c.strokeStyle = "rgba(96, 165, 250, 0.09)";
      c.lineWidth = 1;
      for (let x = 60; x < W; x += 60) { c.beginPath(); c.moveTo(x, 0); c.lineTo(x, H); c.stroke(); }
      for (let y = 60; y < H; y += 60) { c.beginPath(); c.moveTo(0, y); c.lineTo(W, y); c.stroke(); }

      // 精确按弧长比例绘制折线并输出发光笔尖坐标
      function drawArcPath(pts, progress, color, lw, glowTip) {
        if (progress <= 0 || pts.length < 2) return null;
        const lens = [];
        let total = 0;
        for (let i = 0; i < pts.length - 1; i++) {
          const d = Math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]);
          lens.push(d); total += d;
        }
        let remain = total * M.clamp(progress, 0, 1);
        let tip = pts[0];
        c.save();
        c.strokeStyle = color;
        c.lineWidth = lw;
        c.lineCap = "round";
        c.lineJoin = "round";
        c.beginPath();
        c.moveTo(pts[0][0], pts[0][1]);
        for (let i = 0; i < lens.length && remain > 0; i++) {
          const L = lens[i];
          if (remain >= L) {
            c.lineTo(pts[i + 1][0], pts[i + 1][1]);
            tip = pts[i + 1];
            remain -= L;
          } else {
            const f = remain / Math.max(1e-5, L);
            const nx = M.lerp(pts[i][0], pts[i + 1][0], f);
            const ny = M.lerp(pts[i][1], pts[i + 1][1], f);
            c.lineTo(nx, ny);
            tip = [nx, ny];
            remain = 0;
          }
        }
        c.stroke();

        // 笔尖炽白星芒
        if (glowTip && progress > 0.01 && progress < 0.995) {
          c.shadowColor = "#93C5FD";
          c.shadowBlur = 18;
          c.fillStyle = "#FFFFFF";
          c.beginPath(); c.arc(tip[0], tip[1], 5.5, 0, Math.PI * 2); c.fill();
        }
        c.restore();
        return tip;
      }

      // 1. 主线一笔画未来滨海城市建筑轮廓（0–3.2s）
      const skyline = [
        [90, 480], [180, 480], [210, 380], [265, 380], [265, 290], [315, 250], [365, 290],
        [365, 480], [410, 480], [440, 210], [490, 140], [540, 210], [565, 480],
        // 未来穹顶音乐厅弧线
        [610, 480], [635, 395], [685, 335], [755, 310], [825, 335], [875, 395], [900, 480],
        // 悬索斜拉桥
        [940, 480], [990, 225], [1035, 480], [1115, 480]
      ];
      drawArcPath(skyline, M.easeInOutCubic(M.clamp(t / 3.2, 0, 1)), "#E0F2FE", 3.2, true);

      // 2. 建筑内部精细结构线 & 斜拉索（2.2–4.8s）
      const pDetail = M.easeOutCubic(M.clamp((t - 2.2) / 2.2, 0, 1));
      if (pDetail > 0) {
        // 摩天塔立面网格与天线
        drawArcPath([[490, 140], [490, 86]], pDetail, "#60A5FA", 2.4, true);
        for (let y = 240; y <= 440; y += 36) {
          drawArcPath([[442, y], [548, y]], pDetail, "rgba(96, 165, 250, 0.55)", 1.6, false);
        }
        // 穹顶双层肋骨弧线
        const rib = [[635, 480], [670, 380], [755, 345], [840, 380], [875, 480]];
        drawArcPath(rib, pDetail, "#38BDF8", 2.0, false);
        // 斜拉桥拉索（6 根）
        for (let k = 0; k < 6; k++) {
          const ty = 250 + k * 30;
          const bx1 = 910 - k * 24;
          const bx2 = 1045 + k * 14;
          drawArcPath([[990, ty], [bx1, 480]], pDetail, "rgba(147, 197, 253, 0.65)", 1.5, false);
          drawArcPath([[990, ty], [bx2, 480]], pDetail, "rgba(147, 197, 253, 0.65)", 1.5, false);
        }
        // 水面倒影虚线波纹
        for (let w = 0; w < 5; w++) {
          const wy = 512 + w * 24;
          const pad = w * 38;
          drawArcPath([[140 + pad, wy], [W - 140 - pad, wy]], pDetail, `rgba(96, 165, 250, ${(0.38 - w * 0.06).toFixed(2)})`, 1.4, false);
        }
      }

      // 3. CAD 精密工程标注标尺（3.4–6.0s）
      const pCad = M.easeOutCubic(M.clamp((t - 3.4) / 1.4, 0, 1));
      if (pCad > 0) {
        c.save();
        c.globalAlpha = pCad;
        // 高度标尺
        drawArcPath([[490, 86], [620, 86], [620, 124]], pCad, "#38BDF8", 1.5, false);
        c.fillStyle = "#93C5FD";
        c.font = "600 16px Consolas, monospace";
        c.fillText("ELEV. +420.0M", 632, 92);

        // 穹顶半径圆弧标注
        c.strokeStyle = "rgba(56, 189, 248, 0.72)";
        c.lineWidth = 1.4;
        c.setLineDash([5, 5]);
        c.beginPath(); c.arc(755, 480, 190, Math.PI * 1.12, Math.PI * 1.88); c.stroke();
        c.setLineDash([]);
        c.fillText("ARC R = 148M  //  ∠30°", 790, 268);

        // 右上角建筑平面缩略图框
        c.strokeStyle = "rgba(96, 165, 250, 0.45)";
        c.strokeRect(930, 56, 200, 108);
        c.beginPath(); c.arc(1030, 110, 34, 0, Math.PI * 2); c.stroke();
        c.beginPath(); c.moveTo(960, 110); c.lineTo(1100, 110); c.stroke();
        c.fillStyle = "rgba(147, 197, 253, 0.72)";
        c.font = "600 12px Consolas, monospace";
        c.fillText("PLAN VIEW · SCALE 1:500", 942, 74);
        c.restore();
      }

      // 4. 6.0s 起：冰蓝透明光幕从左向右扫过并点亮结构交点呼吸星
      if (t > 5.8) {
        const scanU = M.easeInOutCubic(M.clamp((t - 5.8) / 2.2, 0, 1));
        const scanX = M.lerp(-80, W + 120, scanU);
        const sg = c.createLinearGradient(scanX - 150, 0, scanX + 20, 0);
        sg.addColorStop(0, "rgba(56, 189, 248, 0)");
        sg.addColorStop(0.85, "rgba(56, 189, 248, 0.22)");
        sg.addColorStop(1, "rgba(224, 242, 254, 0.85)");
        c.fillStyle = sg;
        c.fillRect(scanX - 150, 40, 170, H - 80);

        const nodes = [[315, 250], [490, 140], [755, 310], [990, 225]];
        nodes.forEach((n, idx) => {
          if (scanX < n[0]) return;
          const pulse = 7 + Math.sin(t * 6 + idx) * 3;
          c.save();
          c.strokeStyle = "#38BDF8"; c.lineWidth = 2;
          c.beginPath(); c.arc(n[0], n[1], pulse + 6, 0, Math.PI * 2); c.stroke();
          c.fillStyle = "#FFFFFF";
          c.beginPath(); c.arc(n[0], n[1], 4.5, 0, Math.PI * 2); c.fill();
          c.restore();
        });
      }
    });
  };
})();


/* ==========================================================================
   风格 06 – 10 独立原创动画引擎
   06 形变动画 | 07 贴纸风科普 | 08 赛博朋克HUD | 09 拼剪贴纸 | 10 弥散渐变玻璃拟态
   ========================================================================== */
(function () {
  "use strict";

  const G15 = window.__G15;
  const M = G15.M;

  // ========================================================================
  // 06 形变动画 — 120 点无缝拓扑形变（圆→圆角三角→八角星芒→沙漏→无限环）+ 8 层熔岩残影
  // ========================================================================
  G15.renderers.s06_morph_motion = function (ctx) {
    return G15.renderGalleryFrame(5, ctx, function (c, t, dur, W, H) {
      // 深暖曜石黑背景 + 呼吸暗橙中心光晕
      const bg = c.createRadialGradient(W * 0.5, H * 0.5, 40, W * 0.5, H * 0.5, W * 0.65);
      bg.addColorStop(0, "#2B150B");
      bg.addColorStop(0.55, "#140A06");
      bg.addColorStop(1, "#090504");
      c.fillStyle = bg;
      c.fillRect(0, 0, W, H);

      const cx = W * 0.5, cy = H * 0.5;
      const N = 120;

      // 5 种闭环几何形态参数生成器（全部返回归一化 [-1, 1] 120 点）
      function shapePoint(kind, u) {
        const a = u * Math.PI * 2;
        if (kind === 0) { // 正圆
          return [Math.cos(a) * 185, Math.sin(a) * 185];
        }
        if (kind === 1) { // 圆角等边三角（超椭圆/三瓣调制）
          const r = 185 * (1.0 + 0.28 * Math.cos(3 * a - Math.PI / 2) + 0.06 * Math.cos(6 * a));
          return [Math.cos(a) * r, Math.sin(a) * r];
        }
        if (kind === 2) { // 八角锐利星芒
          const r = 165 + 78 * Math.cos(8 * a);
          return [Math.cos(a) * r, Math.sin(a) * r];
        }
        if (kind === 3) { // 优雅对称沙漏
          const rx = Math.cos(a) * (150 + 68 * Math.cos(2 * a));
          const ry = Math.sin(a) * 210;
          return [rx * (0.48 + 0.52 * Math.abs(Math.sin(a))), ry];
        }
        // kind === 4: 莫比乌斯/无限环 ∞ (Lemniscate)
        const s = Math.sin(a);
        const co = Math.cos(a);
        const denom = 1 + s * s;
        return [(285 * co) / denom, (240 * s * co) / denom];
      }

      // 根据给定时间计算形变后点集
      function evalShapeAt(time) {
        const segDur = 2.05;
        const clampedT = Math.max(0, time);
        const idx = Math.min(3, Math.floor(clampedT / segDur));
        const local = (clampedT - idx * segDur) / segDur;
        // 0..0.38 停留微呼吸，0.38..1.0 带弹性过冲丝滑形变
        const morphU = M.easeOutBack(M.clamp((local - 0.32) / 0.62, 0, 1), 1.35);
        const rot = clampedT * 0.42 + idx * 0.25;
        const breathe = 1 + Math.sin(clampedT * 3.2) * 0.03;
        const pts = [];
        const cr = Math.cos(rot), sr = Math.sin(rot);
        for (let i = 0; i < N; i++) {
          const u = i / N;
          const pA = shapePoint(idx, u);
          const pB = shapePoint(idx + 1, u);
          const x = M.lerp(pA[0], pB[0], morphU) * breathe;
          const y = M.lerp(pA[1], pB[1], morphU) * breathe;
          pts.push([cx + x * cr - y * sr, cy + x * sr + y * cr]);
        }
        return pts;
      }

      // 极细校准辅助轨道圈
      c.save();
      c.strokeStyle = "rgba(251, 146, 60, 0.14)";
      c.lineWidth = 1.2;
      c.beginPath(); c.arc(cx, cy, 245, 0, Math.PI * 2); c.stroke();
      c.setLineDash([4, 10]);
      c.beginPath(); c.arc(cx, cy, 290, 0, Math.PI * 2); c.stroke();
      c.restore();

      // 8 层时间偏移霓虹残影（熔岩橙 → 金黄 → 炽品红）
      const trailColors = [
        "rgba(219, 39, 119, 0.14)",
        "rgba(234, 88, 12, 0.18)",
        "rgba(249, 115, 22, 0.24)",
        "rgba(251, 146, 60, 0.34)",
        "rgba(251, 191, 36, 0.48)",
        "rgba(253, 224, 71, 0.68)",
        "rgba(255, 247, 237, 0.96)"
      ];

      c.save();
      c.globalCompositeOperation = "lighter";
      for (let layer = 0; layer < trailColors.length; layer++) {
        const dt = (trailColors.length - 1 - layer) * 0.055;
        const pts = evalShapeAt(t - dt);
        c.beginPath();
        c.moveTo(pts[0][0], pts[0][1]);
        for (let i = 1; i < N; i++) c.lineTo(pts[i][0], pts[i][1]);
        c.closePath();

        if (layer === trailColors.length - 1) {
          // 顶层核心带柔和渐变内核填充 + 炽亮轮廓
          const grad = c.createLinearGradient(cx - 220, cy - 220, cx + 220, cy + 220);
          grad.addColorStop(0, "rgba(251, 191, 36, 0.28)");
          grad.addColorStop(0.5, "rgba(249, 115, 22, 0.22)");
          grad.addColorStop(1, "rgba(236, 72, 153, 0.28)");
          c.fillStyle = grad;
          c.fill();
          c.shadowColor = "#FB923C";
          c.shadowBlur = 24;
          c.lineWidth = 4.5;
        } else {
          c.shadowBlur = 0;
          c.lineWidth = 2.6;
        }
        c.strokeStyle = trailColors[layer];
        c.stroke();
      }
      c.restore();

      // 沿当前曲线高速游走的两颗炽亮光珠
      const curPts = evalShapeAt(t);
      for (let b = 0; b < 2; b++) {
        const idxP = Math.floor(((t * 0.55 + b * 0.5) % 1) * N);
        const pt = curPts[idxP];
        c.save();
        c.shadowColor = "#FDE047"; c.shadowBlur = 20;
        c.fillStyle = "#FFFFFF";
        c.beginPath(); c.arc(pt[0], pt[1], 7, 0, Math.PI * 2); c.fill();
        c.restore();
      }

      // 底部形态进度标签栏
      const names = ["CIRCLE", "TRIANGLE", "STARBURST", "HOURGLASS", "INFINITY"];
      const activeStage = Math.min(4, Math.floor((t + 0.5) / 2.05));
      c.save();
      c.font = "700 14px Consolas, monospace";
      c.textAlign = "center";
      names.forEach((nm, i) => {
        const tx = 240 + i * 180;
        const isOn = i === activeStage;
        c.fillStyle = isOn ? "#FDBA74" : "rgba(255,255,255,0.28)";
        c.fillText(nm, tx, H - 38);
        if (isOn) {
          c.fillStyle = "#FB923C";
          c.fillRect(tx - 24, H - 26, 48, 3);
        }
      });
      c.restore();
    });
  };

  // ========================================================================
  // 07 贴纸风科普 — 暖奶油手账点阵底 + 粗白刀模描边拿铁分层科普图鉴 + 虚线箭头 + 盖章
  // ========================================================================
  G15.renderers.s07_sticker_science = function (ctx) {
    return G15.renderGalleryFrame(6, ctx, function (c, t, dur, W, H) {
      // 暖奶油手账纸 + 圆点底纹
      c.fillStyle = "#FFF8EA";
      c.fillRect(0, 0, W, H);
      c.fillStyle = "rgba(180, 130, 70, 0.17)";
      for (let x = 32; x < W; x += 32) {
        for (let y = 32; y < H; y += 32) {
          c.beginPath(); c.arc(x, y, 2, 0, Math.PI * 2); c.fill();
        }
      }

      // 顶部彩条手账纸胶带装饰
      c.save();
      c.fillStyle = "rgba(251, 191, 36, 0.45)";
      c.translate(150, 42); c.rotate(-0.08);
      c.fillRect(-90, -16, 180, 32);
      c.restore();
      c.save();
      c.fillStyle = "rgba(56, 189, 248, 0.35)";
      c.translate(W - 150, 46); c.rotate(0.06);
      c.fillRect(-90, -16, 180, 32);
      c.restore();

      // 通用贴纸「啪！」砸贴动画缩放
      function stickerPop(startT) {
        if (t < startT) return 0;
        return M.easeOutBack(M.clamp((t - startT) / 0.42, 0, 1), 2.1);
      }

      // 1. 中央主角：粗白刀模描边剖面玻璃拿铁咖啡杯贴纸（0.35s 贴入）
      const pCup = stickerPop(0.35);
      const cupX = 600, cupY = 360;
      if (pCup > 0) {
        c.save();
        c.translate(cupX, cupY);
        c.rotate(-0.03 + Math.sin(t * 2.2) * 0.015);
        c.scale(pCup, pCup);

        // 刀模纯白厚描边 + 悬空柔和纸片阴影
        c.save();
        c.shadowColor = "rgba(74, 48, 22, 0.22)";
        c.shadowBlur = 22; c.shadowOffsetY = 12;
        c.fillStyle = "#FFFFFF";
        M.roundRect(c, -138, -168, 276, 324, 46);
        c.fill();
        // 右侧白边杯耳
        c.beginPath(); c.arc(136, -10, 62, -Math.PI * 0.5, Math.PI * 0.5); c.lineWidth = 34; c.strokeStyle = "#FFFFFF"; c.stroke();
        c.restore();

        // 杯耳内圈
        c.beginPath(); c.arc(132, -10, 46, -Math.PI * 0.48, Math.PI * 0.48);
        c.lineWidth = 18; c.strokeStyle = "#1E293B"; c.stroke();
        c.lineWidth = 10; c.strokeStyle = "#E2E8F0"; c.stroke();

        // 玻璃杯剖面分层剪裁
        c.save();
        M.roundRect(c, -114, -138, 228, 272, 30);
        c.clip();
        // 底层：浓郁意式浓缩 Espresso
        c.fillStyle = "#5C2D16";
        c.fillRect(-120, 46, 240, 100);
        // 中层：丝滑热牛奶 Steamed Milk
        c.fillStyle = "#E9C79B";
        c.fillRect(-120, -48, 240, 96);
        // 顶层：蓬松微奶泡 Microfoam
        c.fillStyle = "#FFF5E4";
        c.fillRect(-120, -145, 240, 100);
        // 波浪分层线
        c.strokeStyle = "#3E1F0D"; c.lineWidth = 3;
        c.beginPath(); c.moveTo(-120, 46); c.quadraticCurveTo(0, 34, 120, 46); c.stroke();
        c.strokeStyle = "#C79A66";
        c.beginPath(); c.moveTo(-120, -48); c.quadraticCurveTo(0, -60, 120, -48); c.stroke();
        // 左侧玻璃高光反光条
        c.fillStyle = "rgba(255,255,255,0.45)";
        M.roundRect(c, -94, -120, 22, 232, 11); c.fill();
        c.restore();

        // 粗黑插画杯身轮廓
        c.strokeStyle = "#1E293B"; c.lineWidth = 6;
        M.roundRect(c, -114, -138, 228, 272, 30); c.stroke();

        // 呆萌小表情（贴纸灵魂！）
        c.fillStyle = "#1E293B";
        c.beginPath(); c.arc(-34, -4, 8, 0, Math.PI * 2); c.fill();
        c.beginPath(); c.arc(34, -4, 8, 0, Math.PI * 2); c.fill();
        c.fillStyle = "#FDA4AF";
        c.beginPath(); c.ellipse(-52, 10, 11, 6, 0, 0, Math.PI * 2); c.fill();
        c.beginPath(); c.ellipse(52, 10, 11, 6, 0, 0, Math.PI * 2); c.fill();
        c.strokeStyle = "#1E293B"; c.lineWidth = 4.5; c.lineCap = "round";
        c.beginPath(); c.arc(0, 4, 14, 0.15 * Math.PI, 0.85 * Math.PI); c.stroke();

        // 飘动可爱热气涂鸦
        c.strokeStyle = "#D97706"; c.lineWidth = 5; c.lineCap = "round";
        for (let s = -1; s <= 1; s++) {
          const sx = s * 44;
          const phase = t * 4 + s * 1.3;
          c.beginPath();
          c.moveTo(sx, -172);
          c.bezierCurveTo(sx - 16, -196 + Math.sin(phase) * 8, sx + 16, -218 + Math.cos(phase) * 8, sx, -242);
          c.stroke();
        }
        c.restore();
      }

      // 2. 下方荧光黄科普主标题贴纸条（1.15s）
      const pBanner = stickerPop(1.15);
      if (pBanner > 0) {
        c.save();
        c.translate(cupX, 578);
        c.rotate(0.015);
        c.scale(pBanner, pBanner);
        c.shadowColor = "rgba(0,0,0,0.16)"; c.shadowBlur = 16; c.shadowOffsetY = 6;
        c.fillStyle = "#FFFFFF";
        M.roundRect(c, -238, -42, 476, 84, 22); c.fill();
        c.shadowBlur = 0; c.shadowOffsetY = 0;
        c.fillStyle = "#FACC15";
        c.strokeStyle = "#1E293B"; c.lineWidth = 4.5;
        M.roundRect(c, -226, -32, 452, 64, 16); c.fill(); c.stroke();
        c.fillStyle = "#1E293B";
        c.font = "900 30px 'KouboSans', sans-serif";
        c.textAlign = "center"; c.textBaseline = "middle";
        c.fillText("一杯拿铁的三层物理密码", 0, 2);
        c.restore();
      }

      // 通用科普卡片贴纸 + 弯虚线箭头绘制器
      function drawCalloutSticker(startT, x, y, rot, bgCol, badgeTxt, titleTxt, subTxt, arrowPts) {
        const p = stickerPop(startT);
        if (p <= 0) return;
        // 虚线弯箭头
        const ap = M.easeOutCubic(M.clamp((t - startT - 0.15) / 0.45, 0, 1));
        if (ap > 0) {
          c.save();
          c.strokeStyle = "#1E293B"; c.lineWidth = 3.5; c.setLineDash([8, 7]);
          c.beginPath();
          c.moveTo(arrowPts[0][0], arrowPts[0][1]);
          c.quadraticCurveTo(
            arrowPts[1][0], arrowPts[1][1],
            M.lerp(arrowPts[0][0], arrowPts[2][0], ap),
            M.lerp(arrowPts[0][1], arrowPts[2][1], ap)
          );
          c.stroke();
          if (ap > 0.85) {
            c.setLineDash([]);
            c.fillStyle = "#EF4444";
            c.beginPath(); c.arc(arrowPts[2][0], arrowPts[2][1], 7, 0, Math.PI * 2); c.fill();
          }
          c.restore();
        }
        // 贴纸本体（纯白厚刀模边 + 彩色贴纸）
        c.save();
        c.translate(x, y);
        c.rotate(rot);
        c.scale(p, p);
        c.shadowColor = "rgba(50,35,15,0.18)"; c.shadowBlur = 18; c.shadowOffsetY = 8;
        c.fillStyle = "#FFFFFF";
        M.roundRect(c, -158, -68, 316, 136, 26); c.fill();
        c.shadowBlur = 0; c.shadowOffsetY = 0;
        c.fillStyle = bgCol;
        c.strokeStyle = "#1E293B"; c.lineWidth = 4;
        M.roundRect(c, -146, -56, 292, 112, 18); c.fill(); c.stroke();

        // 顶部小胶囊标
        c.fillStyle = "#1E293B";
        M.roundRect(c, -128, -42, 108, 28, 14); c.fill();
        c.fillStyle = "#FFFFFF";
        c.font = "800 14px Consolas, 'KouboSans', sans-serif";
        c.textAlign = "center"; c.textBaseline = "middle";
        c.fillText(badgeTxt, -74, -27);

        c.fillStyle = "#1E293B";
        c.font = "900 28px 'KouboSans', sans-serif";
        c.textAlign = "left";
        c.fillText(titleTxt, -128, 14);
        c.fillStyle = "rgba(30, 41, 59, 0.76)";
        c.font = "600 16px 'KouboSans', sans-serif";
        c.fillText(subTxt, -128, 42);
        c.restore();
      }

      // 3 张科普贴纸依次「啪！啪！啪！」贴出
      drawCalloutSticker(2.55, 222, 468, -0.05, "#FDE68A", "LAYER 01", "9 Bar 黄金萃取", "高压逼出醇厚咖啡油脂", [[372, 468], [426, 468], [472, 442]]);
      drawCalloutSticker(3.70, 224, 212, 0.04, "#BAE6FD", "LAYER 02", "65°C 丝滑牛奶", "乳糖甜感达到最佳平衡", [[372, 232], [430, 265], [474, 345]]);
      drawCalloutSticker(4.80, 976, 305, 0.045, "#FBCFE8", "LAYER 03", "微米级绵密奶泡", "蒸汽打发锁住浓郁香气", [[824, 285], [772, 240], [724, 260]]);

      // 4. 5.85s 右上角盖上复古红色印章贴纸「学废了 ✓」
      const pStamp = stickerPop(5.85);
      if (pStamp > 0) {
        c.save();
        c.translate(1015, 128);
        c.rotate(0.18);
        c.scale(pStamp, pStamp);
        c.shadowColor = "rgba(0,0,0,0.2)"; c.shadowBlur = 14; c.shadowOffsetY = 6;
        c.fillStyle = "#FFFFFF";
        c.beginPath(); c.arc(0, 0, 74, 0, Math.PI * 2); c.fill();
        c.shadowBlur = 0; c.shadowOffsetY = 0;
        c.fillStyle = "#EF4444";
        c.strokeStyle = "#1E293B"; c.lineWidth = 4.5;
        c.beginPath(); c.arc(0, 0, 62, 0, Math.PI * 2); c.fill(); c.stroke();
        c.strokeStyle = "rgba(255,255,255,0.65)"; c.lineWidth = 2; c.setLineDash([5, 4]);
        c.beginPath(); c.arc(0, 0, 50, 0, Math.PI * 2); c.stroke();
        c.setLineDash([]);
        c.fillStyle = "#FFFFFF";
        c.font = "900 24px 'KouboSans', sans-serif";
        c.textAlign = "center"; c.textBaseline = "middle";
        c.fillText("学废了 ✓", 0, 2);
        c.restore();
      }
    });
  };

  // ========================================================================
  // 08 赛博朋克 HUD — 战术扫描雷达 + 自动锁定洋红准星 + 频谱示波 + RGB 故障闪
  // ========================================================================
  G15.renderers.s08_cyberpunk_hud = function (ctx) {
    return G15.renderGalleryFrame(7, ctx, function (c, t, dur, W, H) {
      // 故障闪烁窗口（5.82s – 6.22s）
      const isGlitch = (t > 5.82 && t < 6.22) || (t > 7.42 && t < 7.56);
      const gxOff = isGlitch ? (M.hash(Math.floor(t * 60)) - 0.5) * 18 : 0;

      // 深空矩阵夜黑底
      c.fillStyle = "#040A11";
      c.fillRect(0, 0, W, H);

      // 细青色战术网格
      c.strokeStyle = "rgba(0, 245, 212, 0.08)";
      c.lineWidth = 1;
      for (let x = 0; x < W; x += 48) { c.beginPath(); c.moveTo(x, 0); c.lineTo(x, H); c.stroke(); }
      for (let y = 0; y < H; y += 48) { c.beginPath(); c.moveTo(0, y); c.lineTo(W, y); c.stroke(); }

      const locked = t >= 2.85;
      const lockP = M.easeOutBack(M.clamp((t - 2.85) / 0.45, 0, 1), 1.6);
      const CYAN = "#00F5D4";
      const MAG = "#FF2A85";
      const mainCol = locked ? MAG : CYAN;

      // 1. 中央精密战术雷达盘
      const rx = W * 0.5 + gxOff * 0.5, ry = H * 0.47;
      const R = 215;

      c.save();
      // 3 层同心精密刻度圈
      [R, R * 0.68, R * 0.36].forEach((rad, i) => {
        c.strokeStyle = i === 0 ? "rgba(0, 245, 212, 0.38)" : "rgba(0, 245, 212, 0.22)";
        c.lineWidth = i === 0 ? 2 : 1.3;
        c.setLineDash(i === 1 ? [10, 8] : []);
        c.beginPath(); c.arc(rx, ry, rad, 0, Math.PI * 2); c.stroke();
      });
      c.setLineDash([]);

      // 外圈 36 道动态旋转刻度齿
      c.save();
      c.translate(rx, ry);
      c.rotate(t * 0.25);
      for (let i = 0; i < 36; i++) {
        const a = (i / 36) * Math.PI * 2;
        const len = i % 3 === 0 ? 14 : 6;
        c.strokeStyle = i % 3 === 0 ? "rgba(0,245,212,0.7)" : "rgba(0,245,212,0.28)";
        c.lineWidth = 1.6;
        c.beginPath();
        c.moveTo(Math.cos(a) * (R + 6), Math.sin(a) * (R + 6));
        c.lineTo(Math.cos(a) * (R + 6 + len), Math.sin(a) * (R + 6 + len));
        c.stroke();
      }
      c.restore();

      // 十字瞄准基线
      c.strokeStyle = "rgba(0, 245, 212, 0.24)";
      c.beginPath();
      c.moveTo(rx - R - 40, ry); c.lineTo(rx + R + 40, ry);
      c.moveTo(rx, ry - R - 26); c.lineTo(rx, ry + R + 26);
      c.stroke();

      // 旋转激光扫描扇面余辉
      const sweepA = t * 2.1 - Math.PI * 0.5;
      for (let k = 0; k < 18; k++) {
        const a0 = sweepA - k * 0.045;
        const a1 = a0 - 0.045;
        c.fillStyle = `rgba(0, 245, 212, ${(0.22 * (1 - k / 18)).toFixed(3)})`;
        c.beginPath();
        c.moveTo(rx, ry);
        c.arc(rx, ry, R, a1, a0);
        c.closePath(); c.fill();
      }
      c.strokeStyle = CYAN; c.lineWidth = 2.4;
      c.beginPath(); c.moveTo(rx, ry); c.lineTo(rx + Math.cos(sweepA) * R, ry + Math.sin(sweepA) * R); c.stroke();

      // 移动目标点 + 自动收紧追踪洋红准星
      const tgtAngle = 0.35 + Math.sin(t * 0.7) * 0.55;
      const tgtDist = 112 + Math.cos(t * 1.1) * 26;
      const tx = rx + Math.cos(tgtAngle) * tgtDist;
      const ty = ry + Math.sin(tgtAngle) * tgtDist;

      // 目标发光点
      c.shadowColor = MAG; c.shadowBlur = 16;
      c.fillStyle = MAG;
      c.beginPath(); c.arc(tx, ty, 6.5, 0, Math.PI * 2); c.fill();
      c.shadowBlur = 0;

      // 追踪锁定准星方框（从外框平滑吸附至目标）
      const retX = M.lerp(rx, tx, locked ? M.clamp(lockP, 0, 1) : 0.35);
      const retY = M.lerp(ry, ty, locked ? M.clamp(lockP, 0, 1) : 0.35);
      const boxS = locked ? M.lerp(64, 30, M.clamp(lockP, 0, 1)) : 56;
      c.save();
      c.translate(retX, retY);
      c.rotate(locked ? lockP * Math.PI * 0.25 : t * 0.8);
      c.strokeStyle = mainCol; c.lineWidth = 2.6;
      const br = 12;
      [[-1, -1], [1, -1], [1, 1], [-1, 1]].forEach(([sx, sy]) => {
        c.beginPath();
        c.moveTo(sx * boxS, sy * (boxS - br));
        c.lineTo(sx * boxS, sy * boxS);
        c.lineTo(sx * (boxS - br), sy * boxS);
        c.stroke();
      });
      c.restore();

      // 锁定后拉出洋红数据告警引线与状态牌
      if (locked) {
        c.save();
        c.globalAlpha = M.clamp(lockP, 0, 1);
        c.strokeStyle = MAG; c.lineWidth = 2;
        c.beginPath(); c.moveTo(tx + 28, ty - 16); c.lineTo(tx + 76, ty - 52); c.lineTo(tx + 250, ty - 52); c.stroke();
        c.fillStyle = "rgba(255, 42, 133, 0.2)";
        c.fillRect(tx + 76, ty - 84, 212, 32);
        c.strokeRect(tx + 76, ty - 84, 212, 32);
        c.fillStyle = "#FFE4EF";
        c.font = "700 15px Consolas, monospace";
        const conf = (96.2 + Math.sin(t * 7) * 2.4).toFixed(1);
        c.fillText(`LOCKED // ${conf}%`, tx + 88, ty - 63);
        c.restore();
      }
      c.restore();

      // 2. 左上角遥测频率 + 左侧实时音频/信号柱状频谱
      c.fillStyle = CYAN;
      c.font = "700 13px Consolas, monospace";
      c.fillText(locked ? "SYS.TELEMETRY // TARGET ENGAGED" : "SYS.TELEMETRY // SCANNING", 42, 48);
      c.font = "800 38px Consolas, monospace";
      const hz = (242.4 + Math.sin(t * 5.2) * 18.6).toFixed(1);
      c.fillStyle = locked ? "#FFE4EF" : "#E0FFFA";
      c.fillText(`${hz} Hz`, 42, 92);

      // 左侧 14 条战术信号频谱条
      for (let i = 0; i < 14; i++) {
        const wBar = 28 + 108 * (0.5 + 0.5 * Math.sin(t * (4 + (i % 5)) + i * 0.9));
        c.fillStyle = i > 10 && locked ? MAG : "rgba(0, 245, 212, 0.65)";
        c.fillRect(42, 138 + i * 24, wBar, 12);
      }

      // 3. 右侧实时滚动十六进制遥测日志 + 状态框
      c.fillStyle = "rgba(0, 245, 212, 0.68)";
      c.font = "600 13px Consolas, monospace";
      const tick = Math.floor(t * 6);
      for (let r = 0; r < 12; r++) {
        const hex = Math.floor(M.hash(tick + r * 17) * 0xFFFFFF).toString(16).toUpperCase().padStart(6, "0");
        const val = (M.hash(tick + r * 31) * 99.9).toFixed(2);
        c.fillText(`0x${hex} :: Δ${val}ms`, W - 240, 120 + r * 26);
      }
      // 右上告警状态胶囊
      c.fillStyle = locked ? "rgba(255,42,133,0.22)" : "rgba(0,245,212,0.14)";
      c.strokeStyle = mainCol; c.lineWidth = 1.6;
      M.roundRect(c, W - 246, 36, 204, 38, 6); c.fill(); c.stroke();
      c.fillStyle = mainCol;
      c.font = "700 14px Consolas, monospace";
      c.textAlign = "center";
      c.fillText(t > 5.9 ? "ENGAGE READY" : (locked ? "TARGET LOCKED" : "PATROL ACTIVE"), W - 144, 60);
      c.textAlign = "left";

      // 4. 底部宽幅高频实时示波器
      c.save();
      c.strokeStyle = locked ? MAG : CYAN;
      c.shadowColor = c.strokeStyle; c.shadowBlur = 12;
      c.lineWidth = 2.6;
      c.beginPath();
      const waveY = H - 72;
      for (let x = 42; x <= W - 42; x += 6) {
        const nx = (x - 42) / (W - 84);
        const env = Math.sin(nx * Math.PI);
        const amp = (locked ? 34 : 22) * (isGlitch ? 1.7 : 1.0);
        const y = waveY + (Math.sin(nx * 28 + t * 11) * 0.55 + Math.sin(nx * 64 - t * 17) * 0.45) * amp * env;
        if (x === 42) c.moveTo(x, y); else c.lineTo(x, y);
      }
      c.stroke();
      c.restore();

      // 5. RGB 色差分离故障条带 + CRT 细扫描线
      if (isGlitch) {
        for (let g = 0; g < 6; g++) {
          const gy = M.hash(g * 19 + Math.floor(t * 30)) * H;
          const gh = 8 + M.hash(g * 43) * 28;
          c.fillStyle = g % 2 === 0 ? "rgba(255, 42, 133, 0.24)" : "rgba(0, 245, 212, 0.24)";
          c.fillRect(0, gy, W, gh);
        }
      }
      c.fillStyle = "rgba(0, 0, 0, 0.22)";
      for (let y = 0; y < H; y += 4) c.fillRect(0, y, W, 1.5);
    });
  };

  // ========================================================================
  // 09 拼剪贴纸 — 8fps 定格复古杂志拼贴（锯齿撕纸 + 美纹胶带 + 半调黑胶 + 勒索信剪字 CREATE）
  // ========================================================================
  G15.renderers.s09_collage_cutout = function (ctx) {
    return G15.renderGalleryFrame(8, ctx, function (c, t, dur, W, H) {
      const f8 = Math.floor(t * 8); // 严格 8fps 手工定格抽帧！
      const wiggle = (seed, amp) => (M.hash2(seed, f8) - 0.5) * 2 * (amp || 0.04);

      // 1. 复古牛皮纸底 + 半调印刷网点纹理
      c.fillStyle = "#E8DFCE";
      c.fillRect(0, 0, W, H);
      c.fillStyle = "rgba(68, 52, 38, 0.085)";
      for (let x = 18; x < W; x += 22) {
        for (let y = 18; y < H; y += 22) {
          c.beginPath(); c.arc(x + ((y / 22) % 2) * 11, y, 2.2, 0, Math.PI * 2); c.fill();
        }
      }

      // 锯齿撕纸矩形绘制器
      function drawTornPaper(x, y, w, h, fillCol, seed) {
        c.save();
        c.shadowColor = "rgba(30,20,10,0.24)"; c.shadowBlur = 14; c.shadowOffsetY = 7;
        c.fillStyle = fillCol;
        c.beginPath();
        const step = 14;
        c.moveTo(x, y);
        for (let px = x; px <= x + w; px += step) c.lineTo(px, y + (M.hash(seed + px) - 0.5) * 9);
        for (let py = y; py <= y + h; py += step) c.lineTo(x + w + (M.hash(seed + 99 + py) - 0.5) * 9, py);
        for (let px = x + w; px >= x; px -= step) c.lineTo(px, y + h + (M.hash(seed + 199 + px) - 0.5) * 9);
        for (let py = y + h; py >= y; py -= step) c.lineTo(x + (M.hash(seed + 299 + py) - 0.5) * 9, py);
        c.closePath(); c.fill();
        c.restore();
      }

      // 半透明米黄美纹纸胶带
      function drawTape(x, y, w, ang) {
        c.save();
        c.translate(x, y); c.rotate(ang);
        c.fillStyle = "rgba(245, 222, 162, 0.72)";
        c.fillRect(-w / 2, -16, w, 32);
        c.strokeStyle = "rgba(180, 145, 85, 0.35)";
        c.strokeRect(-w / 2, -16, w, 32);
        c.restore();
      }

      // 2. 旧报剪块（0.35s 咔嚓贴入左下）
      if (t >= 0.35) {
        c.save();
        c.translate(290, 415);
        c.rotate(-0.07 + wiggle(1, 0.02));
        drawTornPaper(-210, -185, 420, 370, "#F8F4EC", 11);
        // 模拟报纸分栏排版线
        c.fillStyle = "#1F2937";
        c.font = "900 30px Georgia, serif";
        c.fillText("THE DAILY ART", -180, -132);
        c.fillRect(-180, -118, 360, 4);
        c.fillStyle = "rgba(31, 41, 55, 0.28)";
        for (let r = 0; r < 10; r++) {
          c.fillRect(-180, -96 + r * 24, 165, 9);
          c.fillRect(10, -96 + r * 24, 168, 9);
        }
        drawTape(-155, -172, 118, -0.58);
        drawTape(165, 165, 112, -0.45);
        c.restore();
      }

      // 3. 复古黑白半调黑胶唱片（1.25s 贴入右侧并 8fps 定格旋转）
      if (t >= 1.25) {
        c.save();
        c.translate(875, 395);
        c.rotate((f8 * 0.22) % (Math.PI * 2));
        c.shadowColor = "rgba(0,0,0,0.28)"; c.shadowBlur = 18; c.shadowOffsetY = 8;
        c.fillStyle = "#18181B";
        c.beginPath(); c.arc(0, 0, 185, 0, Math.PI * 2); c.fill();
        c.shadowBlur = 0;
        // 细密唱纹圈
        c.strokeStyle = "rgba(255,255,255,0.14)"; c.lineWidth = 1.6;
        for (let rr = 78; rr < 174; rr += 12) {
          c.beginPath(); c.arc(0, 0, rr, 0, Math.PI * 2); c.stroke();
        }
        // 中心胭脂红唱片标
        c.fillStyle = "#E11D48";
        c.beginPath(); c.arc(0, 0, 62, 0, Math.PI * 2); c.fill();
        c.fillStyle = "#FEF3C7";
        c.font = "900 16px Consolas, monospace";
        c.textAlign = "center";
        c.fillText("SIDE A · 45RPM", 0, -24);
        c.fillStyle = "#18181B";
        c.beginPath(); c.arc(0, 0, 14, 0, Math.PI * 2); c.fill();
        c.restore();
      }

      // 4. 胶片齿孔长条（2.1s 斜穿画面）
      if (t >= 2.1) {
        c.save();
        c.translate(610, 485);
        c.rotate(0.11 + wiggle(5, 0.015));
        c.shadowColor = "rgba(0,0,0,0.28)"; c.shadowBlur = 16;
        c.fillStyle = "#18181B";
        c.fillRect(-360, -68, 720, 136);
        c.fillStyle = "#E8DFCE";
        for (let fx = -336; fx < 340; fx += 34) {
          c.fillRect(fx, -58, 18, 12);
          c.fillRect(fx, 46, 18, 12);
        }
        const frameCols = ["#F43F5E", "#F59E0B", "#0EA5E9", "#10B981"];
        for (let k = 0; k < 4; k++) {
          c.fillStyle = frameCols[k];
          c.fillRect(-310 + k * 162, -36, 138, 72);
          c.fillStyle = "rgba(255,255,255,0.35)";
          c.beginPath(); c.arc(-241 + k * 162, 0, 22, 0, Math.PI * 2); c.fill();
        }
        c.restore();
      }

      // 5. 波普剪贴大眼睛贴片（2.85s 贴入正中偏左 + 眨眼定格）
      if (t >= 2.85) {
        c.save();
        c.translate(495, 290);
        c.rotate(-0.05 + wiggle(9, 0.035));
        // 锯齿剪纸白边
        c.fillStyle = "#FFFFFF";
        c.shadowColor = "rgba(0,0,0,0.22)"; c.shadowBlur = 12; c.shadowOffsetY = 6;
        c.beginPath(); c.ellipse(0, 0, 124, 74, 0, 0, Math.PI * 2); c.fill();
        c.shadowBlur = 0;
        // 眼睛轮廓
        c.fillStyle = "#FFF1F2"; c.strokeStyle = "#111827"; c.lineWidth = 6;
        c.beginPath();
        c.moveTo(-104, 0);
        c.quadraticCurveTo(0, -64, 104, 0);
        c.quadraticCurveTo(0, 64, -104, 0);
        c.closePath(); c.fill(); c.stroke();
        // 虹膜与瞳孔随 8fps 跳动左右张望
        const lookX = Math.sin(f8 * 0.65) * 18;
        c.fillStyle = "#0284C7";
        c.beginPath(); c.arc(lookX, 0, 34, 0, Math.PI * 2); c.fill();
        c.fillStyle = "#0F172A";
        c.beginPath(); c.arc(lookX, 0, 17, 0, Math.PI * 2); c.fill();
        c.fillStyle = "#FFFFFF";
        c.beginPath(); c.arc(lookX - 10, -10, 7, 0, Math.PI * 2); c.fill();
        c.restore();
      }

      // 6. 杂志勒索信拼贴大字「C-R-E-A-T-E」逐字咔嚓贴出（3.3s – 5.2s）
      const letters = [
        { ch: "C", bg: "#E11D48", fg: "#FFF", rot: -0.11, fnt: "900 72px Georgia, serif" },
        { ch: "R", bg: "#111827", fg: "#FDE047", rot: 0.08, fnt: "900 74px Impact, sans-serif" },
        { ch: "E", bg: "#FACC15", fg: "#111827", rot: -0.06, fnt: "900 70px 'Courier New', monospace" },
        { ch: "A", bg: "#2563EB", fg: "#FFF", rot: 0.10, fnt: "900 76px 'KouboSans', sans-serif" },
        { ch: "T", bg: "#FFFFFF", fg: "#E11D48", rot: -0.09, fnt: "900 72px Georgia, serif" },
        { ch: "E", bg: "#10B981", fg: "#111827", rot: 0.07, fnt: "900 74px Impact, sans-serif" }
      ];
      letters.forEach((lt, idx) => {
        const showT = 3.3 + idx * 0.28;
        if (t < showT) return;
        const sc = M.easeOutBack(M.clamp((t - showT) / 0.25, 0, 1), 1.8);
        const lx = 268 + idx * 132;
        const ly = 136 + (idx % 2 === 0 ? -8 : 10);
        c.save();
        c.translate(lx, ly);
        c.rotate(lt.rot + wiggle(20 + idx, 0.03));
        c.scale(sc, sc);
        drawTornPaper(-48, -54, 96, 108, lt.bg, 50 + idx * 7);
        c.fillStyle = lt.fg;
        c.font = lt.fnt;
        c.textAlign = "center"; c.textBaseline = "middle";
        c.fillText(lt.ch, 0, 4);
        c.restore();
      });

      // 7. 5.9s 红马克笔手绘圆圈圈出视觉焦点 + 复古太阳邮票贴片
      if (t >= 5.9) {
        const mp = M.clamp((t - 5.9) / 0.7, 0, 1);
        c.save();
        c.strokeStyle = "#E11D48"; c.lineWidth = 7; c.lineCap = "round";
        c.beginPath();
        c.ellipse(495, 290, 152, 98, -0.08, 0, Math.PI * 2.08 * mp);
        c.stroke();
        c.restore();

        // 右下复古波普星标
        c.save();
        c.translate(1035, 195);
        c.rotate(f8 * 0.18);
        c.fillStyle = "#FACC15"; c.strokeStyle = "#111827"; c.lineWidth = 4;
        c.beginPath();
        for (let k = 0; k < 16; k++) {
          const rr = k % 2 === 0 ? 58 : 34;
          const aa = (k / 16) * Math.PI * 2;
          if (k === 0) c.moveTo(Math.cos(aa) * rr, Math.sin(aa) * rr);
          else c.lineTo(Math.cos(aa) * rr, Math.sin(aa) * rr);
        }
        c.closePath(); c.fill(); c.stroke();
        c.fillStyle = "#111827"; c.font = "900 18px Consolas, monospace";
        c.textAlign = "center"; c.textBaseline = "middle";
        c.fillText("CUT!", 0, 1);
        c.restore();
      }
    });
  };

  // ========================================================================
  // 10 弥散渐变玻璃拟态 — 多层极光流体色团 + 双层光学磨砂高光玻璃卡
  // ========================================================================
  G15.renderers.s10_mesh_glass = function (ctx) {
    return G15.renderGalleryFrame(9, ctx, function (c, t, dur, W, H) {
      // 深靛宇宙基色
      c.fillStyle = "#0E0A24";
      c.fillRect(0, 0, W, H);

      // 1. 五团大型高羽化弥散极光流体色团（丝滑李萨如游走 + 紫粉→极光青蓝情绪流转）
      const colorShift = M.smooth(M.clamp((t - 3.0) / 3.8, 0, 1));
      const blobs = [
        { x: 0.28 + Math.sin(t * 0.55) * 0.14, y: 0.34 + Math.cos(t * 0.45) * 0.14, r: 420,
          col: colorShift < 0.5 ? "rgba(236, 72, 153, 0.78)" : "rgba(56, 189, 248, 0.78)" },
        { x: 0.72 + Math.cos(t * 0.48) * 0.15, y: 0.62 + Math.sin(t * 0.52) * 0.15, r: 460,
          col: "rgba(59, 130, 246, 0.72)" },
        { x: 0.52 + Math.sin(t * 0.62 + 1.8) * 0.18, y: 0.26 + Math.cos(t * 0.58) * 0.16, r: 380,
          col: "rgba(139, 92, 246, 0.82)" },
        { x: 0.25 + Math.cos(t * 0.42 + 2.4) * 0.12, y: 0.74 + Math.sin(t * 0.38) * 0.12, r: 360,
          col: "rgba(45, 212, 191, 0.62)" },
        { x: 0.78 + Math.sin(t * 0.36 + 0.9) * 0.10, y: 0.24 + Math.cos(t * 0.44) * 0.12, r: 340,
          col: "rgba(244, 114, 182, 0.62)" }
      ];

      c.save();
      c.globalCompositeOperation = "screen";
      blobs.forEach((b) => {
        const bx = b.x * W, by = b.y * H;
        const g = c.createRadialGradient(bx, by, 10, bx, by, b.r);
        g.addColorStop(0, b.col);
        g.addColorStop(0.55, b.col.replace(/0\.\d+\)/, "0.26)"));
        g.addColorStop(1, "rgba(0,0,0,0)");
        c.fillStyle = g;
        c.beginPath(); c.arc(bx, by, b.r, 0, Math.PI * 2); c.fill();
      });
      c.restore();

      // 装饰飘浮柔光玻璃小球（制造空间景深）
      const floatOrbs = [
        [156, 154, 42, 0.8], [1038, 540, 56, 1.4], [218, 565, 28, 2.2]
      ];
      floatOrbs.forEach(([ox, oy, rad, ph]) => {
        const dy = Math.sin(t * 1.4 + ph) * 16;
        const g = c.createRadialGradient(ox - rad * 0.3, oy + dy - rad * 0.3, 4, ox, oy + dy, rad);
        g.addColorStop(0, "rgba(255,255,255,0.68)");
        g.addColorStop(0.5, "rgba(196,181,253,0.22)");
        g.addColorStop(1, "rgba(255,255,255,0.04)");
        c.fillStyle = g;
        c.beginPath(); c.arc(ox, oy + dy, rad, 0, Math.PI * 2); c.fill();
        c.strokeStyle = "rgba(255,255,255,0.34)"; c.lineWidth = 1.5; c.stroke();
      });

      // 2. 主磨砂玻璃卡片（带真实光学高光掠边与内折射阴影）
      const pMain = M.easeOutCubic(M.clamp(t / 0.85, 0, 1));
      const shiftX = M.easeInOutCubic(M.clamp((t - 3.0) / 0.9, 0, 1)) * -105;
      const cardX = 240 + shiftX;
      const cardY = 148 + (1 - pMain) * 32 + Math.sin(t * 1.3) * 7;
      const cardW = 660, cardH = 380;

      c.save();
      c.globalAlpha = pMain;
      // 多层柔和通透阴影
      c.shadowColor = "rgba(7, 4, 28, 0.45)"; c.shadowBlur = 50; c.shadowOffsetY = 24;
      M.roundRect(c, cardX, cardY, cardW, cardH, 32);
      const glassFill = c.createLinearGradient(cardX, cardY, cardX + cardW, cardY + cardH);
      glassFill.addColorStop(0, "rgba(255, 255, 255, 0.24)");
      glassFill.addColorStop(0.5, "rgba(255, 255, 255, 0.09)");
      glassFill.addColorStop(1, "rgba(255, 255, 255, 0.16)");
      c.fillStyle = glassFill;
      c.fill();
      c.shadowBlur = 0; c.shadowOffsetY = 0;

      // 玻璃内部 45° 流动光泽高光扫过
      c.save();
      M.roundRect(c, cardX, cardY, cardW, cardH, 32);
      c.clip();
      const sweepPos = ((t * 0.45) % 1.4) - 0.2;
      const sx = cardX + sweepPos * (cardW + 300) - 150;
      const shine = c.createLinearGradient(sx - 90, cardY, sx + 90, cardY + cardH);
      shine.addColorStop(0, "rgba(255,255,255,0)");
      shine.addColorStop(0.5, "rgba(255,255,255,0.22)");
      shine.addColorStop(1, "rgba(255,255,255,0)");
      c.fillStyle = shine;
      c.fillRect(cardX, cardY, cardW, cardH);

      // 细微磨砂玻璃颗粒
      c.fillStyle = "rgba(255,255,255,0.035)";
      for (let i = 0; i < 160; i++) {
        c.fillRect(cardX + M.hash(i * 3.7) * cardW, cardY + M.hash(i * 7.1) * cardH, 2, 2);
      }
      c.restore();

      // 光学高光描边（左上亮白 → 右下淡紫）
      const rimG = c.createLinearGradient(cardX, cardY, cardX + cardW, cardY + cardH);
      rimG.addColorStop(0, "rgba(255, 255, 255, 0.78)");
      rimG.addColorStop(0.45, "rgba(255, 255, 255, 0.18)");
      rimG.addColorStop(1, "rgba(196, 181, 253, 0.56)");
      M.roundRect(c, cardX, cardY, cardW, cardH, 32);
      c.strokeStyle = rimG; c.lineWidth = 2.2; c.stroke();

      // 主卡内部高定排版
      // 胶囊小标
      M.roundRect(c, cardX + 46, cardY + 42, 238, 34, 17);
      c.fillStyle = "rgba(255,255,255,0.16)"; c.fill();
      c.strokeStyle = "rgba(255,255,255,0.34)"; c.lineWidth = 1; c.stroke();
      c.fillStyle = "#FFFFFF";
      c.font = "700 13px Consolas, monospace";
      c.fillText("● LIQUID AURORA GLASS", cardX + 66, cardY + 64);

      c.fillStyle = "#FFFFFF";
      c.font = "800 62px 'KouboSans', sans-serif";
      c.fillText("光晕呼吸", cardX + 46, cardY + 162);
      c.fillText("通透折射", cardX + 46, cardY + 236);

      c.fillStyle = "rgba(255,255,255,0.74)";
      c.font = "400 20px 'KouboSans', sans-serif";
      c.fillText("多层弥散流体光斑 × 物理磨砂光学边缘", cardX + 46, cardY + 292);

      // 底部精致实时玻璃呼吸声波条
      for (let i = 0; i < 24; i++) {
        const bh = 10 + 26 * (0.5 + 0.5 * Math.sin(t * 4.2 + i * 0.55));
        c.fillStyle = i % 3 === 0 ? "rgba(255,255,255,0.78)" : "rgba(196,181,253,0.45)";
        M.roundRect(c, cardX + 46 + i * 16, cardY + 344 - bh, 8, bh, 4); c.fill();
      }
      c.restore();

      // 3. 右侧副玻璃悬浮微卡片（3.1s 丝滑滑出，形成层次视差）
      const pSub = M.easeOutBack(M.clamp((t - 3.1) / 0.72, 0, 1), 1.35);
      if (pSub > 0.01) {
        const sx = M.lerp(920, 822, pSub);
        const sy = 205 - Math.sin(t * 1.3 + 0.8) * 9;
        const sw = 276, sh = 290;
        c.save();
        c.globalAlpha = M.clamp(pSub, 0, 1);
        c.shadowColor = "rgba(7,4,28,0.42)"; c.shadowBlur = 38; c.shadowOffsetY = 18;
        M.roundRect(c, sx, sy, sw, sh, 28);
        c.fillStyle = "rgba(255, 255, 255, 0.16)"; c.fill();
        c.shadowBlur = 0; c.shadowOffsetY = 0;
        c.strokeStyle = "rgba(255, 255, 255, 0.62)"; c.lineWidth = 1.8; c.stroke();

        // 内部悬浮光学棱镜球
        const px = sx + sw * 0.5, py = sy + 114;
        const pg = c.createRadialGradient(px - 20, py - 20, 6, px, py, 58);
        pg.addColorStop(0, "rgba(255,255,255,0.95)");
        pg.addColorStop(0.45, "rgba(167,139,250,0.65)");
        pg.addColorStop(1, "rgba(56,189,248,0.35)");
        c.fillStyle = pg;
        c.beginPath(); c.arc(px, py, 54 + Math.sin(t * 2.5) * 4, 0, Math.PI * 2); c.fill();

        c.fillStyle = "#FFFFFF";
        c.font = "700 18px Consolas, monospace";
        c.textAlign = "center";
        c.fillText("IOR 1.48", px, sy + 216);
        c.fillStyle = "rgba(255,255,255,0.62)";
        c.font = "500 13px Consolas, monospace";
        c.fillText("GAUSSIAN BLUR 42PX", px, sy + 244);
        c.restore();
      }
    });
  };
})();


/* ==========================================================================
   风格 11 – 15 独立原创动画引擎
   11 包豪斯几何 | 12 复古Synthwave | 13 像素8-bit | 14 液态流动(GLSL) | 15 综艺花字
   ========================================================================== */
(function () {
  "use strict";

  const G15 = window.__G15;
  const M = G15.M;

  // ========================================================================
  // 11 几何构成包豪斯 — 1919 复古瑞士印纸 + 模数黑网格 + 三原色机械扇盘动态海报
  // ========================================================================
  G15.renderers.s11_bauhaus_geo = function (ctx) {
    return G15.renderGalleryFrame(10, ctx, function (c, t, dur, W, H) {
      // 暖米白复古印刷纸
      c.fillStyle = "#F4EFE4";
      c.fillRect(0, 0, W, H);
      // 微妙复古印刷纤维颗粒
      c.fillStyle = "rgba(28, 25, 23, 0.045)";
      for (let i = 0; i < 200; i++) {
        c.fillRect(M.hash(i * 2.3) * W, M.hash(i * 5.7) * H, 2.5, 1.5);
      }

      const RED = "#D93829", YEL = "#EAB308", BLU = "#1D4ED8", INK = "#141413";
      // 严格 4×3 模数网格线（前 0.9s 精准切开纸面）
      const pGrid = M.easeOutExpo(M.clamp(t / 0.85, 0, 1));
      const cols = [0, 300, 600, 900, 1200];
      const rows = [0, 225, 450, 675];

      // 1. 单元格三原色动态几何模块
      // 左上 (0,0)-(300,225)：大黄阶梯斜切 + 黑圆
      const p1 = M.easeOutBack(M.clamp((t - 0.35) / 0.55, 0, 1), 1.3);
      if (p1 > 0) {
        c.save();
        c.beginPath(); c.rect(0, 0, 300, 225); c.clip();
        c.fillStyle = YEL;
        c.beginPath();
        c.moveTo(0, 225); c.lineTo(300 * p1, 225); c.lineTo(0, 225 - 225 * p1);
        c.closePath(); c.fill();
        c.fillStyle = INK;
        c.beginPath(); c.arc(215, 78, 46 * p1, 0, Math.PI * 2); c.fill();
        c.restore();
      }

      // 中上 (300,0)-(600,225)：蓝底同心靶环 + 机械摆动小黄点
      const p2 = M.easeOutCubic(M.clamp((t - 0.65) / 0.55, 0, 1));
      if (p2 > 0) {
        c.save();
        c.beginPath(); c.rect(300, 0, 300, 225); c.clip();
        c.fillStyle = BLU;
        c.fillRect(300, 0, 300 * p2, 225);
        c.strokeStyle = "#F4EFE4"; c.lineWidth = 10;
        c.beginPath(); c.arc(450, 112.5, 76 * p2, 0, Math.PI * 2); c.stroke();
        c.fillStyle = RED;
        c.beginPath(); c.arc(450, 112.5, 36 * p2, 0, Math.PI * 2); c.fill();
        const dotA = t * 2.2;
        c.fillStyle = YEL;
        c.beginPath(); c.arc(450 + Math.cos(dotA) * 76, 112.5 + Math.sin(dotA) * 76, 14, 0, Math.PI * 2); c.fill();
        c.restore();
      }

      // 右上 (600,0)-(1200,225)：包豪斯经典粗字块区（5.5s 砸落） + 机械平行黑条
      const pBars = M.easeOutCubic(M.clamp((t - 1.1) / 0.7, 0, 1));
      if (pBars > 0) {
        for (let i = 0; i < 6; i++) {
          const swing = Math.sin(t * 2.4 + i * 0.55) * 28;
          c.fillStyle = i % 2 === 0 ? INK : RED;
          c.fillRect(924 + i * 44, 24, 24, (135 + swing) * pBars);
        }
      }

      // 左下大核心区 (0,225)-(600,675)：包豪斯标志性旋转红黑四分之一机械大扇盘！
      const pWheel = M.easeOutCubic(M.clamp((t - 0.95) / 0.85, 0, 1));
      if (pWheel > 0) {
        // 机械步进 90° 旋转（2.7s / 3.5s / 4.3s 像钟表一样精准咬合！）
        const step1 = M.easeInOutCubic(M.clamp((t - 2.75) / 0.55, 0, 1));
        const step2 = M.easeInOutCubic(M.clamp((t - 3.55) / 0.55, 0, 1));
        const step3 = M.easeInOutCubic(M.clamp((t - 4.35) / 0.55, 0, 1));
        const wheelAngle = (step1 + step2 + step3) * (Math.PI * 0.5);

        c.save();
        c.beginPath(); c.rect(0, 225, 600, 450); c.clip();
        c.translate(300, 450);
        c.rotate(wheelAngle);
        const R = 196 * pWheel;
        // 四象限构成
        c.fillStyle = RED;
        c.beginPath(); c.moveTo(0, 0); c.arc(0, 0, R, 0, Math.PI * 0.5); c.closePath(); c.fill();
        c.fillStyle = INK;
        c.beginPath(); c.moveTo(0, 0); c.arc(0, 0, R, Math.PI * 0.5, Math.PI); c.closePath(); c.fill();
        c.fillStyle = YEL;
        c.beginPath(); c.moveTo(0, 0); c.arc(0, 0, R, Math.PI, Math.PI * 1.5); c.closePath(); c.fill();
        c.fillStyle = BLU;
        c.beginPath(); c.moveTo(0, 0); c.arc(0, 0, R * 0.65, Math.PI * 1.5, Math.PI * 2); c.closePath(); c.fill();
        // 中心白轴眼
        c.fillStyle = "#F4EFE4";
        c.beginPath(); c.arc(0, 0, 42 * pWheel, 0, Math.PI * 2); c.fill();
        c.fillStyle = INK;
        c.beginPath(); c.arc(0, 0, 14 * pWheel, 0, Math.PI * 2); c.fill();
        c.restore();
      }

      // 中右 (600,225)-(900,450)：复古斜条百叶窗错位推拉
      const pSlats = M.easeOutCubic(M.clamp((t - 1.45) / 0.65, 0, 1));
      if (pSlats > 0) {
        c.save();
        c.beginPath(); c.rect(600, 225, 300, 225); c.clip();
        c.fillStyle = YEL; c.fillRect(600, 225, 300, 225 * pSlats);
        for (let i = 0; i < 5; i++) {
          const shift = Math.sin(t * 2.8 + i) * 32;
          c.fillStyle = INK;
          c.fillRect(600 + shift, 240 + i * 42, 220 * pSlats, 20);
        }
        c.restore();
      }

      // 右中 (900,225)-(1200,450)：大红圆 + 滚动轨道黑球
      const pOrb = M.easeOutBack(M.clamp((t - 1.8) / 0.6, 0, 1), 1.4);
      if (pOrb > 0) {
        c.save();
        c.fillStyle = RED;
        c.beginPath(); c.arc(1050, 337.5, 86 * pOrb, 0, Math.PI * 2); c.fill();
        const ballA = t * 2.6;
        c.fillStyle = INK;
        c.beginPath(); c.arc(1050 + Math.cos(ballA) * 86, 337.5 + Math.sin(ballA) * 86, 20, 0, Math.PI * 2); c.fill();
        c.restore();
      }

      // 底部右侧 (600,450)-(1200,675)：包豪斯经典大师海报排版块（5.7s 稳重砸落）
      const pTypo = M.easeOutExpo(M.clamp((t - 5.65) / 0.65, 0, 1));
      c.save();
      c.fillStyle = INK;
      c.fillRect(600, 450, 600 * Math.max(pTypo, M.clamp((t - 2.1) / 0.8, 0, 1) * 0.2), 225);
      if (pTypo > 0.02) {
        c.globalAlpha = pTypo;
        c.fillStyle = "#F4EFE4";
        c.font = "900 84px 'Arial Black', 'KouboSans', sans-serif";
        c.fillText("BAUHAUS", 638, 558 + (1 - pTypo) * 30);
        c.fillStyle = YEL;
        c.font = "800 22px Consolas, monospace";
        c.fillText("WEIMAR · 1919  //  FORM FOLLOWS FUNCTION", 642, 616);
      }
      c.restore();

      // 中上右格小标（600,0)-(900,225)
      if (t > 2.4) {
        const pt2 = M.easeOutCubic(M.clamp((t - 2.4) / 0.6, 0, 1));
        c.save();
        c.globalAlpha = pt2;
        c.fillStyle = INK;
        c.font = "900 54px 'Arial Black', sans-serif";
        c.fillText("1919", 646, 108);
        c.fillStyle = BLU;
        c.fillRect(646, 128, 170 * pt2, 16);
        c.fillStyle = RED;
        c.fillRect(646, 156, 110 * pt2, 16);
        c.restore();
      }

      // 瑞士模数黑色粗分割线（最后绘制压住边缘，如刀锋般锐利！）
      c.strokeStyle = INK;
      c.lineWidth = 6;
      cols.forEach((x) => { c.beginPath(); c.moveTo(x, 0); c.lineTo(x, H * pGrid); c.stroke(); });
      rows.forEach((y) => { c.beginPath(); c.moveTo(0, y); c.lineTo(W * pGrid, y); c.stroke(); });
    });
  };

  // ========================================================================
  // 12 复古 Synthwave — 1984 镂空大夕阳 + 3D 高速透视霓虹公路 + 线框山脉 + 镀铬标志
  // ========================================================================
  G15.renderers.s12_retro_synthwave = function (ctx) {
    return G15.renderGalleryFrame(11, ctx, function (c, t, dur, W, H) {
      const HORIZON = H * 0.56;

      // 1. 80 年代蒸汽霓虹夜空渐变
      const sky = c.createLinearGradient(0, 0, 0, HORIZON);
      sky.addColorStop(0, "#0A021D");
      sky.addColorStop(0.5, "#23074D");
      sky.addColorStop(0.85, "#6D105A");
      sky.addColorStop(1, "#DB2777");
      c.fillStyle = sky;
      c.fillRect(0, 0, W, HORIZON);

      // 闪烁星空 + 划过流星
      for (let i = 0; i < 85; i++) {
        const sx = M.hash(i * 3.9) * W;
        const sy = M.hash(i * 7.7) * (HORIZON - 40);
        const tw = 0.35 + 0.65 * (0.5 + 0.5 * Math.sin(t * (2.5 + M.hash(i) * 4) + i));
        c.fillStyle = `rgba(255, 255, 255, ${tw.toFixed(2)})`;
        c.fillRect(sx, sy, i % 5 === 0 ? 3 : 2, i % 5 === 0 ? 3 : 2);
      }
      // 流星（6.2s 划过夜空）
      if (t > 5.8 && t < 7.4) {
        const mp = (t - 5.8) / 1.6;
        const mx = M.lerp(180, 960, mp), my = M.lerp(60, 170, mp);
        const mg = c.createLinearGradient(mx, my, mx - 160, my - 24);
        mg.addColorStop(0, "rgba(255,255,255,0.95)");
        mg.addColorStop(1, "rgba(56,189,248,0)");
        c.strokeStyle = mg; c.lineWidth = 3;
        c.beginPath(); c.moveTo(mx, my); c.lineTo(mx - 160, my - 24); c.stroke();
      }

      // 2. 经典横条镂空渐变大夕阳（带低音脉动）
      const sunRise = M.easeOutCubic(M.clamp(t / 1.8, 0, 1));
      const beat = 1 + Math.pow(Math.max(0, Math.sin(t * Math.PI * 2.0)), 6) * 0.035;
      const sunR = 162 * beat;
      const sunX = W * 0.5, sunY = M.lerp(HORIZON + 80, HORIZON - 56, sunRise);

      c.save();
      c.beginPath(); c.rect(0, 0, W, HORIZON); c.clip();
      // 夕阳大气晕光
      const sunGlow = c.createRadialGradient(sunX, sunY, sunR * 0.5, sunX, sunY, sunR * 2.1);
      sunGlow.addColorStop(0, "rgba(251, 146, 60, 0.55)");
      sunGlow.addColorStop(0.5, "rgba(236, 72, 153, 0.25)");
      sunGlow.addColorStop(1, "rgba(236, 72, 153, 0)");
      c.fillStyle = sunGlow;
      c.beginPath(); c.arc(sunX, sunY, sunR * 2.1, 0, Math.PI * 2); c.fill();

      // 夕阳本体
      c.save();
      c.beginPath(); c.arc(sunX, sunY, sunR, 0, Math.PI * 2); c.clip();
      const sg = c.createLinearGradient(0, sunY - sunR, 0, sunY + sunR);
      sg.addColorStop(0, "#FEF08A");
      sg.addColorStop(0.42, "#FB923C");
      sg.addColorStop(0.75, "#EC4899");
      sg.addColorStop(1, "#A21CAF");
      c.fillStyle = sg;
      c.fillRect(sunX - sunR, sunY - sunR, sunR * 2, sunR * 2);
      // 经典 80 年代水平百叶窗镂空条
      c.fillStyle = "#3B0A59";
      for (let k = 0; k < 7; k++) {
        const yCut = sunY + 12 + k * 22;
        const hCut = 3 + k * 2.4;
        c.fillRect(sunX - sunR - 10, yCut, sunR * 2 + 20, hCut);
      }
      c.restore();
      c.restore();

      // 3. 远景锯齿线框霓虹山脉剪影
      function drawMountain(pts, fillCol, strokeCol) {
        c.save();
        c.fillStyle = fillCol;
        c.strokeStyle = strokeCol;
        c.lineWidth = 2.4;
        c.shadowColor = strokeCol; c.shadowBlur = 12;
        c.beginPath();
        c.moveTo(0, HORIZON);
        pts.forEach((p) => c.lineTo(p[0], p[1]));
        c.lineTo(W, HORIZON);
        c.closePath(); c.fill(); c.stroke();
        c.restore();
      }
      drawMountain(
        [[0, HORIZON - 24], [110, HORIZON - 108], [210, HORIZON - 46], [330, HORIZON - 135], [440, HORIZON - 36],
         [560, HORIZON - 20], [720, HORIZON - 30], [840, HORIZON - 122], [960, HORIZON - 52], [1085, HORIZON - 118], [1200, HORIZON - 28]],
        "#12042B", "#00F5D4"
      );

      // 4. 下半屏：真 3D 透视高速前冲电光洋红/荧光青网格公路
      const gnd = c.createLinearGradient(0, HORIZON, 0, H);
      gnd.addColorStop(0, "#1C0436");
      gnd.addColorStop(1, "#070112");
      c.fillStyle = gnd;
      c.fillRect(0, HORIZON, W, H - HORIZON);

      c.save();
      c.beginPath(); c.rect(0, HORIZON, W, H - HORIZON); c.clip();
      const vpX = W * 0.5, vpY = HORIZON;
      // 纵向透视放射线
      c.strokeStyle = "rgba(236, 72, 153, 0.72)";
      c.shadowColor = "#EC4899"; c.shadowBlur = 8;
      c.lineWidth = 2;
      for (let i = -14; i <= 14; i++) {
        c.beginPath();
        c.moveTo(vpX + i * 24, vpY);
        c.lineTo(vpX + i * 175, H + 40);
        c.stroke();
      }
      // 横向透视加速飞驰线（按 z 深度非线性透视投影！）
      const speed = 1.65;
      for (let j = 0; j < 18; j++) {
        const z = ((j - (t * speed) % 1) + 18) % 18;
        const persp = Math.pow(z / 18, 2.55);
        const y = vpY + persp * (H - vpY + 25);
        c.strokeStyle = j % 3 === 0 ? "rgba(34, 211, 238, 0.85)" : "rgba(236, 72, 153, 0.72)";
        c.lineWidth = 1.2 + persp * 2.6;
        c.beginPath(); c.moveTo(0, y); c.lineTo(W, y); c.stroke();
      }
      // 地平线炽白激光高光线
      c.strokeStyle = "#F472B6"; c.shadowColor = "#EC4899"; c.shadowBlur = 18; c.lineWidth = 3.5;
      c.beginPath(); c.moveTo(0, HORIZON); c.lineTo(W, HORIZON); c.stroke();
      c.restore();

      // 5. 前景极简复古跑车剪影与炽红双尾灯
      const carSway = Math.sin(t * 2.2) * 28;
      const carX = W * 0.5 + carSway, carY = H - 72;
      c.save();
      c.translate(carX, carY);
      // 车体黑影轮廓
      c.fillStyle = "#090214";
      c.strokeStyle = "#22D3EE"; c.lineWidth = 2;
      c.beginPath();
      c.moveTo(-116, 22); c.lineTo(-96, -24); c.lineTo(-56, -54); c.lineTo(56, -54);
      c.lineTo(96, -24); c.lineTo(116, 22); c.closePath();
      c.fill(); c.stroke();
      // 后挡风百叶反光
      c.strokeStyle = "rgba(236, 72, 153, 0.55)"; c.lineWidth = 2;
      for (let k = -42; k <= -26; k += 8) { c.beginPath(); c.moveTo(-48, k); c.lineTo(48, k); c.stroke(); }
      // 炽红霓虹双尾灯
      c.shadowColor = "#FF1E56"; c.shadowBlur = 24;
      c.fillStyle = "#FF2A6D";
      c.fillRect(-92, -12, 52, 14);
      c.fillRect(40, -12, 52, 14);
      c.fillStyle = "#FFE4E6";
      c.fillRect(-84, -8, 36, 6);
      c.fillRect(48, -8, 36, 6);
      c.restore();

      // 6. 3.0s 浮现 80 年代复古镀铬霓虹大标志「OUTRUN '84」
      const pLogo = M.easeOutBack(M.clamp((t - 3.0) / 0.72, 0, 1), 1.5);
      if (pLogo > 0.01) {
        c.save();
        c.translate(W * 0.5, 198);
        c.scale(pLogo, pLogo);
        c.transform(1, 0, -0.18, 1, 0, 0); // 复古斜体切变
        c.font = "900 108px 'Arial Black', Impact, sans-serif";
        c.textAlign = "center"; c.textBaseline = "middle";
        // 外霓虹洋红光晕描边
        c.shadowColor = "#EC4899"; c.shadowBlur = 26;
        c.strokeStyle = "#F472B6"; c.lineWidth = 8;
        c.strokeText("OUTRUN '84", 0, 0);
        // 镀铬金属天际线渐变填充
        const chrome = c.createLinearGradient(0, -50, 0, 50);
        chrome.addColorStop(0, "#FFFFFF");
        chrome.addColorStop(0.45, "#67E8F9");
        chrome.addColorStop(0.5, "#1E1B4B");
        chrome.addColorStop(0.62, "#F472B6");
        chrome.addColorStop(1, "#FEF08A");
        c.shadowBlur = 0;
        c.fillStyle = chrome;
        c.fillText("OUTRUN '84", 0, 0);
        c.restore();
      }

      // 细微 CRT 电视扫描线
      c.fillStyle = "rgba(0,0,0,0.2)";
      for (let y = 0; y < H; y += 4) c.fillRect(0, y, W, 1.4);
    });
  };

  // ========================================================================
  // 13 像素风格 — 严格 240×135 整数点阵 5× 最近邻放大（零抗锯齿！真 8-bit 复古冒险）
  // ========================================================================
  let _pxCanvas = null;
  G15.renderers.s13_pixel_8bit = function (ctx) {
    return G15.renderGalleryFrame(12, ctx, function (c, t, dur, W, H) {
      if (!_pxCanvas) {
        _pxCanvas = document.createElement("canvas");
        _pxCanvas.width = 240;
        _pxCanvas.height = 135;
      }
      const p = _pxCanvas.getContext("2d");
      p.imageSmoothingEnabled = false;
      const PW = 240, PH = 135;

      // 整数像素矩形工具
      function px(x, y, w, h, col) {
        p.fillStyle = col;
        p.fillRect(Math.round(x), Math.round(y), Math.round(w), Math.round(h));
      }

      // 1. 经典 8-bit 蓝天色带 + 像素白云 + 远山
      px(0, 0, PW, 44, "#1D4ED8");
      px(0, 44, PW, 36, "#2563EB");
      px(0, 80, PW, 35, "#3B82F6");

      // 滚动像素白云
      const cloudShift = Math.floor(t * 14);
      [26, 118, 204].forEach((bx, idx) => {
        const cx = ((bx - cloudShift) % (PW + 40) + PW + 40) % (PW + 40) - 20;
        const cy = 22 + (idx % 2) * 14;
        px(cx, cy + 4, 28, 8, "#FFFFFF");
        px(cx + 4, cy, 20, 6, "#FFFFFF");
        px(cx + 8, cy - 3, 10, 4, "#FFFFFF");
        px(cx + 2, cy + 10, 24, 2, "#BFDBFE");
      });

      // 远景像素绿山丘
      const hillShift = Math.floor(t * 8);
      for (let h = 0; h < 4; h++) {
        const hx = ((h * 84 - hillShift) % (PW + 84) + PW + 84) % (PW + 84) - 42;
        px(hx, 94, 48, 20, "#15803D");
        px(hx + 6, 86, 36, 10, "#16A34A");
        px(hx + 14, 80, 20, 8, "#22C55E");
      }

      // 2. 像素草皮与砖块地面
      const GND = 112;
      px(0, GND, PW, 5, "#22C55E");
      px(0, GND + 5, PW, 2, "#15803D");
      px(0, GND + 7, PW, PH - GND - 7, "#92400E");
      // 砖块格子线
      for (let bx = 0; bx < PW; bx += 16) {
        px(bx, GND + 7, 1, 20, "#78350F");
        px(bx + 8, GND + 15, 1, 14, "#78350F");
      }
      px(0, GND + 15, PW, 1, "#78350F");

      // 3. 悬浮「?」金砖块组（x=96..136, y=62）
      const hit1 = t > 2.85 && t < 3.15 ? -Math.sin(((t - 2.85) / 0.3) * Math.PI) * 7 : 0;
      const hit2 = t > 4.05 && t < 4.35 ? -Math.sin(((t - 4.05) / 0.3) * Math.PI) * 7 : 0;
      const qBlink = Math.floor(t * 5) % 2 === 0;
      function drawQBlock(x, y, used) {
        px(x, y, 16, 16, "#1E293B");
        px(x + 1, y + 1, 14, 14, used ? "#78716C" : (qBlink ? "#FACC15" : "#F59E0B"));
        px(x + 2, y + 2, 12, 2, used ? "#A8A29E" : "#FEF08A");
        if (!used) {
          // 像素问号 '?'
          px(x + 6, y + 4, 4, 2, "#78350F");
          px(x + 9, y + 5, 2, 3, "#78350F");
          px(x + 7, y + 8, 2, 2, "#78350F");
          px(x + 7, y + 11, 2, 2, "#78350F");
        }
      }
      drawQBlock(84, 64, false);
      drawQBlock(102, 64 + hit1, t > 3.15);
      drawQBlock(120, 64 + hit2, t > 4.35);

      // 4. 弹出旋转像素金币（2.9s / 4.1s / 4.9s）
      const coins = [
        { st: 2.90, x: 106 },
        { st: 4.10, x: 124 },
        { st: 4.90, x: 146 }
      ];
      let score = 0;
      let coinCount = 0;
      coins.forEach((cn) => {
        if (t >= cn.st) {
          const ct = t - cn.st;
          if (ct < 0.72) {
            const cy = 54 - Math.sin((ct / 0.72) * Math.PI) * 32;
            const cw = Math.floor(ct * 16) % 2 === 0 ? 8 : 4;
            px(cn.x + (8 - cw) / 2, cy, cw, 11, "#FACC15");
            px(cn.x + (8 - cw) / 2 + 1, cy + 2, Math.max(1, cw - 2), 7, "#FEF08A");
          } else {
            score += 100;
            coinCount += 1;
          }
        }
      });

      // 5. 右侧像素宝箱（x=184, y=96，5.95s 顶开爆星！）
      const chestOpen = t >= 5.95;
      if (chestOpen) score += 500;
      px(184, 96, 22, 16, "#1E293B");
      px(186, 98, 18, 12, "#B45309");
      px(186, 102, 18, 2, "#FACC15");
      px(193, 101, 4, 5, "#FEF08A");
      if (chestOpen) {
        // 打开盖子 + 爆出像素彩星雨
        px(184, 88, 22, 6, "#92400E");
        px(186, 89, 18, 2, "#FACC15");
        const stT = t - 5.95;
        const starCols = ["#FACC15", "#4ADE80", "#F43F5E", "#38BDF8", "#FFFFFF"];
        for (let k = 0; k < 14; k++) {
          const ang = -Math.PI * 0.15 - M.hash(k * 7) * Math.PI * 0.7;
          const spd = 28 + M.hash(k * 13) * 44;
          const sx = 195 + Math.cos(ang) * spd * stT;
          const sy = 94 + Math.sin(ang) * spd * stT + 26 * stT * stT;
          if (sy < GND) px(sx, sy, 3, 3, starCols[k % starCols.length]);
        }
      }

      // 6. 像素小红帽勇者完整跑跳路径（0–9s）
      let hx = 24, hy = GND - 18, jumping = false;
      if (t < 2.6) {
        hx = M.lerp(18, 104, t / 2.6);
      } else if (t < 3.4) {
        hx = M.lerp(104, 110, (t - 2.6) / 0.8);
        hy = GND - 18 - Math.sin(((t - 2.6) / 0.8) * Math.PI) * 32;
        jumping = true;
      } else if (t < 3.85) {
        hx = M.lerp(110, 122, (t - 3.4) / 0.45);
      } else if (t < 4.55) {
        hx = M.lerp(122, 134, (t - 3.85) / 0.7);
        hy = GND - 18 - Math.sin(((t - 3.85) / 0.7) * Math.PI) * 32;
        jumping = true;
      } else if (t < 5.95) {
        hx = M.lerp(134, 170, (t - 4.55) / 1.4);
        if (t > 4.75 && t < 5.25) {
          hy = GND - 18 - Math.sin(((t - 4.75) / 0.5) * Math.PI) * 24;
          jumping = true;
        }
      } else {
        hx = 170;
        hy = GND - 18 - Math.abs(Math.sin((t - 5.95) * 6)) * 6;
      }

      // 逐像素绘制可爱红帽勇者（12×18）
      const stepFrame = Math.floor(t * 10) % 2;
      const rx = Math.round(hx), ry = Math.round(hy);
      // 红帽
      px(rx + 2, ry, 8, 3, "#EF4444");
      px(rx + 1, ry + 2, 11, 2, "#DC2626");
      // 脸部与像素眼睛
      px(rx + 2, ry + 4, 8, 5, "#FDE68A");
      px(rx + 7, ry + 5, 2, 2, "#0F172A");
      // 蓝背带衣 + 红袖
      px(rx + 2, ry + 9, 8, 5, "#2563EB");
      px(rx + 1, ry + 9, 2, 4, "#EF4444");
      px(rx + 9, ry + (jumping || chestOpen ? 6 : 9), 2, 4, "#EF4444");
      // 双腿（2 帧交替迈步）
      if (jumping) {
        px(rx + 1, ry + 14, 4, 3, "#78350F");
        px(rx + 7, ry + 13, 4, 3, "#78350F");
      } else if (stepFrame === 0) {
        px(rx + 2, ry + 14, 3, 4, "#78350F");
        px(rx + 7, ry + 14, 3, 4, "#78350F");
      } else {
        px(rx + 1, ry + 14, 3, 4, "#78350F");
        px(rx + 8, ry + 14, 3, 4, "#78350F");
      }

      // 7. 顶部像素 HUD（红心 + 金币 + 分数）
      px(6, 5, 228, 12, "rgba(15, 23, 42, 0.55)");
      // 3 颗像素红心
      for (let k = 0; k < 3; k++) {
        const hx0 = 12 + k * 11;
        px(hx0, 8, 3, 3, "#F43F5E"); px(hx0 + 4, 8, 3, 3, "#F43F5E");
        px(hx0 + 1, 10, 5, 3, "#F43F5E"); px(hx0 + 2, 12, 3, 2, "#F43F5E");
      }

      // 严格最近邻 5× 放大至 1200×675（100% 刀锋锐利像素块！）
      c.save();
      c.imageSmoothingEnabled = false;
      c.drawImage(_pxCanvas, 0, 0, W, H);
      c.restore();

      // 顶部锐利像素等宽数字 HUD + 6.1s 弹出复古横幅「★ LEVEL UP! ★」
      c.save();
      c.fillStyle = "#FEF08A";
      c.font = "900 28px Consolas, monospace";
      c.fillText(`COIN ×${String(coinCount).padStart(2, "0")}`, 520, 62);
      c.fillStyle = "#FFFFFF";
      c.textAlign = "right";
      c.fillText(`SCORE ${String(score).padStart(4, "0")}`, W - 54, 62);

      if (t >= 6.1) {
        const lp = M.easeOutBack(M.clamp((t - 6.1) / 0.4, 0, 1), 1.8);
        c.translate(W * 0.5, 248);
        c.scale(lp, lp);
        // 像素双层硬边框（无圆角！）
        c.fillStyle = "#0F172A"; c.fillRect(-260, -56, 520, 112);
        c.fillStyle = "#4ADE80"; c.fillRect(-252, -48, 504, 96);
        c.fillStyle = "#0F172A"; c.fillRect(-244, -40, 488, 80);
        c.fillStyle = "#FEF08A";
        c.font = "900 48px Consolas, monospace";
        c.textAlign = "center"; c.textBaseline = "middle";
        c.fillText("★ LEVEL UP! ★", 0, 2);
      }
      c.restore();
    });
  };

  // ========================================================================
  // 14 液态流动 — 真 Three.js WebGL 实时 GLSL Raymarched 3D 液态水银 Metaball + 彩虹薄膜干涉
  // ========================================================================
  let _fluidGL = null;
  function initFluidGL() {
    if (_fluidGL !== null) return _fluidGL;
    if (!window.THREE) { _fluidGL = false; return false; }
    try {
      const THREE = window.THREE;
      const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: false, preserveDrawingBuffer: true });
      renderer.setSize(1200, 675, false);
      renderer.setPixelRatio(1);

      const scene = new THREE.Scene();
      const camera = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);

      const uniforms = {
        uTime: { value: 0 },
        uRes: { value: new THREE.Vector2(1200, 675) }
      };

      const frag = `
        precision highp float;
        uniform float uTime;
        uniform vec2 uRes;

        float smin(float a, float b, float k) {
          float h = clamp(0.5 + 0.5 * (b - a) / k, 0.0, 1.0);
          return mix(b, a, h) - k * h * (1.0 - h);
        }

        float mapScene(vec3 p, float t) {
          // 0..3s 凝聚搏动 -> 3..6s 表面张力拉丝分裂为 5 颗液珠 -> 6..9s 重新融聚回弹
          float splitPhase = smoothstep(1.8, 3.8, t) * (1.0 - smoothstep(6.2, 8.2, t));
          float spread = mix(0.28, 1.42, splitPhase);

          // 中心主液核（微上移留出底部呼吸空间，绝不压字）
          vec3 q = p - vec3(0.0, 0.16, 0.0);
          float d = length(q - vec3(0.0, sin(t * 1.8) * 0.11, 0.0)) - mix(0.92, 0.65, splitPhase);

          // 5 颗公转拉丝融合水银液珠
          for (int i = 0; i < 5; i++) {
            float fi = float(i);
            float ang = t * (0.85 + fi * 0.14) + fi * 1.2566;
            vec3 c = vec3(
              cos(ang) * spread * (0.88 + 0.22 * sin(t * 1.4 + fi)),
              sin(ang * 1.2 + fi) * spread * 0.54,
              sin(ang * 0.8) * 0.52
            );
            float rad = 0.42 + 0.08 * sin(t * 2.5 + fi * 2.0);
            d = smin(d, length(q - c) - rad, 0.56);
          }
          // 细微表面液态涟漪
          d += sin(p.x * 5.0 + t * 2.5) * sin(p.y * 5.0 - t * 2.0) * 0.018;
          return d;
        }

        vec3 calcNormal(vec3 p, float t) {
          vec2 e = vec2(0.0025, 0.0);
          return normalize(vec3(
            mapScene(p + e.xyy, t) - mapScene(p - e.xyy, t),
            mapScene(p + e.yxy, t) - mapScene(p - e.yxy, t),
            mapScene(p + e.yyx, t) - mapScene(p - e.yyx, t)
          ));
        }

        // 薄膜彩虹干涉光泽（液态水银的顶级美学！）
        vec3 iridescent(float cosTheta, float t) {
          vec3 a = vec3(0.55, 0.58, 0.72);
          vec3 b = vec3(0.45, 0.42, 0.50);
          vec3 c = vec3(1.0, 1.0, 1.0);
          vec3 d = vec3(0.05, 0.35, 0.68) + t * 0.06;
          return a + b * cos(6.28318 * (c * cosTheta * 1.35 + d));
        }

        void main() {
          vec2 uv = (gl_FragCoord.xy - 0.5 * uRes) / uRes.y;
          float t = uTime;

          // 深空玄黑水银氛围底
          vec3 bg = mix(vec3(0.02, 0.04, 0.08), vec3(0.06, 0.12, 0.18), 1.0 - length(uv) * 0.85);
          bg += vec3(0.04, 0.18, 0.24) * exp(-length(uv) * 2.2);

          vec3 ro = vec3(0.0, 0.0, 4.55);
          vec3 rd = normalize(vec3(uv, -1.68));

          float dist = 0.0;
          bool hit = false;
          vec3 p = ro;
          for (int i = 0; i < 72; i++) {
            p = ro + rd * dist;
            float h = mapScene(p, t);
            if (h < 0.002) { hit = true; break; }
            if (dist > 9.0) break;
            dist += h * 0.88;
          }

          vec3 col = bg;
          if (hit) {
            vec3 n = calcNormal(p, t);
            vec3 v = -rd;
            vec3 r = reflect(rd, n);
            float fresnel = pow(1.0 - max(dot(n, v), 0.0), 3.2);

            // 模拟双柔光灯带反射
            float spec1 = pow(max(dot(r, normalize(vec3(0.6, 0.8, 0.5))), 0.0), 28.0);
            float spec2 = pow(max(dot(r, normalize(vec3(-0.7, -0.4, 0.6))), 0.0), 16.0);
            float envBand = smoothstep(-0.2, 0.55, r.y);

            vec3 chromeBase = mix(vec3(0.08, 0.12, 0.20), vec3(0.75, 0.92, 1.0), envBand);
            vec3 irid = iridescent(dot(n, v), t);
            col = mix(chromeBase, irid, 0.42 + fresnel * 0.52);
            col += vec3(0.95, 0.98, 1.0) * spec1 * 1.25;
            col += vec3(0.35, 0.88, 1.0) * spec2 * 0.55;
            col += irid * fresnel * 0.65;
          }

          // 柔和色调映射与微暗角
          col = col / (col + vec3(0.85));
          col = pow(col, vec3(0.92));
          gl_FragColor = vec4(col, 1.0);
        }
      `;

      const mat = new THREE.ShaderMaterial({
        uniforms,
        vertexShader: "void main(){ gl_Position = vec4(position, 1.0); }",
        fragmentShader: frag
      });
      scene.add(new THREE.Mesh(new THREE.PlaneGeometry(2, 2), mat));
      _fluidGL = { renderer, scene, camera, uniforms };
      return _fluidGL;
    } catch (e) {
      _fluidGL = false;
      return false;
    }
  }

  G15.renderers.s14_liquid_fluid = function (ctx) {
    return G15.renderGalleryFrame(13, ctx, function (c, t, dur, W, H) {
      const gl = initFluidGL();
      if (gl) {
        gl.uniforms.uTime.value = t;
        gl.renderer.render(gl.scene, gl.camera);
        c.drawImage(gl.renderer.domElement, 0, 0, W, H);
      } else {
        c.fillStyle = "#060B14";
        c.fillRect(0, 0, W, H);
      }

      // 极简液态光学微标注（安全置底，绝不碰触水银液珠）
      const pCap = M.easeOutCubic(M.clamp((t - 0.6) / 0.8, 0, 1));
      c.save();
      c.globalAlpha = pCap * 0.72;
      c.fillStyle = "#CFFAFE";
      c.font = "600 15px Consolas, monospace";
      c.textAlign = "center";
      c.fillText("L I Q U I D   M E T A B A L L   //   T H I N - F I L M   I N T E R F E R E N C E", W * 0.5, H - 30);
      c.restore();
    });
  };

  // ========================================================================
  // 15 综艺花字 — 旋转阳光放射底 + 5 层立体描边果冻砸屏大字 + 闪电贴图礼花狂飙
  // ========================================================================
  G15.renderers.s15_variety_typo = function (ctx) {
    return G15.renderGalleryFrame(14, ctx, function (c, t, dur, W, H) {
      // 砸屏震动偏移（在 0.45s 与 5.20s 两次高能砸屏触发短促微震！）
      const shake1 = Math.exp(-Math.pow((t - 0.48) * 14, 2)) * 14;
      const shake2 = Math.exp(-Math.pow((t - 5.22) * 14, 2)) * 18;
      const shakeAmp = shake1 + shake2;
      const sx = Math.sin(t * 95) * shakeAmp;
      const sy = Math.cos(t * 115) * shakeAmp;

      c.save();
      c.translate(sx, sy);

      // 1. 高饱和暖橙红旋转阳光放射射线底纹
      const cx = W * 0.5, cy = H * 0.5;
      c.fillStyle = "#FF5722";
      c.fillRect(-40, -40, W + 80, H + 80);

      c.save();
      c.translate(cx, cy);
      c.rotate(t * 0.42);
      const RAYS = 24;
      for (let i = 0; i < RAYS; i++) {
        if (i % 2 !== 0) continue;
        const a0 = (i / RAYS) * Math.PI * 2;
        const a1 = ((i + 1) / RAYS) * Math.PI * 2;
        c.fillStyle = "#FF8F00";
        c.beginPath();
        c.moveTo(0, 0);
        c.arc(0, 0, 960, a0, a1);
        c.closePath(); c.fill();
      }
      c.restore();

      // 中心爆光柔和光晕 + 四角漫画波点
      const cg = c.createRadialGradient(cx, cy, 40, cx, cy, 520);
      cg.addColorStop(0, "rgba(255, 241, 118, 0.52)");
      cg.addColorStop(1, "rgba(255, 87, 34, 0)");
      c.fillStyle = cg;
      c.fillRect(0, 0, W, H);

      // 漫画速度冲击线（边缘向内射入）
      c.save();
      c.translate(cx, cy);
      c.strokeStyle = "rgba(255, 255, 255, 0.42)";
      for (let i = 0; i < 32; i++) {
        const a = (i / 32) * Math.PI * 2 + Math.floor(t * 12) * 0.02;
        const rIn = 340 + M.hash(i * 19 + Math.floor(t * 12)) * 130;
        c.lineWidth = 3 + (i % 3) * 2;
        c.beginPath();
        c.moveTo(Math.cos(a) * rIn, Math.sin(a) * rIn);
        c.lineTo(Math.cos(a) * 760, Math.sin(a) * 760);
        c.stroke();
      }
      c.restore();

      // 5 层综艺爆款立体花字绘制器（深紫红硬3D厚度 + 粗黑漫边 + 宽白描边 + 明黄渐变内芯 + 亮白高光）
      function drawVarietyText(text, x, y, fontSize, rot, scale, fillTop, fillBot, shadowCol) {
        if (scale <= 0.01) return;
        c.save();
        c.translate(x, y);
        c.rotate(rot);
        c.scale(scale, scale);
        c.font = `900 ${fontSize}px 'KouboSans', 'Microsoft YaHei', sans-serif`;
        c.textAlign = "center";
        c.textBaseline = "middle";
        c.lineJoin = "round";

        // 第 1 层：立体 3D 硬挤压厚度阴影
        c.fillStyle = shadowCol || "#7C0A02";
        c.strokeStyle = shadowCol || "#7C0A02";
        c.lineWidth = fontSize * 0.24;
        for (let d = 14; d >= 2; d -= 3) {
          c.strokeText(text, d * 0.7, d);
          c.fillText(text, d * 0.7, d);
        }
        // 第 2 层：粗黑漫画外框
        c.strokeStyle = "#111827";
        c.lineWidth = fontSize * 0.22;
        c.strokeText(text, 0, 0);
        // 第 3 层：宽亮白贴纸描边
        c.strokeStyle = "#FFFFFF";
        c.lineWidth = fontSize * 0.13;
        c.strokeText(text, 0, 0);
        // 第 4 层：高饱和渐变字芯
        const tg = c.createLinearGradient(0, -fontSize * 0.5, 0, fontSize * 0.5);
        tg.addColorStop(0, fillTop || "#FFFDE7");
        tg.addColorStop(0.45, "#FDE047");
        tg.addColorStop(1, fillBot || "#F59E0B");
        c.fillStyle = tg;
        c.fillText(text, 0, 0);
        // 第 5 层：细内黑线勾勒清晰度
        c.strokeStyle = "rgba(17,24,39,0.35)";
        c.lineWidth = 2;
        c.strokeText(text, 0, 0);
        c.restore();
      }

      // 2. 第一阶段（0.35s – 5.15s）：「这也太卷了吧!!」果冻砸屏 + 上方撞色副标贴片
      if (t < 5.15) {
        const p1 = M.easeOutElastic(M.clamp((t - 0.35) / 0.85, 0, 1));
        const exit1 = t > 4.82 ? 1 - M.easeInOutCubic((t - 4.82) / 0.33) : 1;
        const jiggle = Math.sin(t * 14) * 0.025;
        drawVarietyText("这也太卷了吧!!", cx, cy + 28, 128, -0.055 + jiggle, p1 * exit1, "#FFFDE7", "#FB923C", "#7C0A02");

        // 2.55s 顶部滑入粉蓝撞色斜切贴片副标题
        const p2 = M.easeOutBack(M.clamp((t - 2.55) / 0.42, 0, 1), 1.9);
        if (p2 > 0.01) {
          c.save();
          c.translate(cx, 166);
          c.rotate(0.035);
          c.scale(p2 * exit1, p2 * exit1);
          c.fillStyle = "#111827";
          M.roundRect(c, -310, -42, 620, 84, 42); c.fill();
          c.fillStyle = "#EC4899";
          c.strokeStyle = "#FFFFFF"; c.lineWidth = 6;
          M.roundRect(c, -316, -48, 620, 84, 42); c.fill(); c.stroke();
          c.fillStyle = "#FFFFFF";
          c.font = "900 40px 'KouboSans', sans-serif";
          c.textAlign = "center"; c.textBaseline = "middle";
          c.fillText("★ 15 种风格全部拿捏 ★", -6, -4);
          c.restore();
        }

        // 左右两侧弹跳卡通闪电与惊叹号贴图
        const pDeco = M.easeOutBack(M.clamp((t - 1.1) / 0.45, 0, 1), 2.0) * exit1;
        if (pDeco > 0.01) {
          // 左侧闪电
          c.save();
          c.translate(154, 240 + Math.sin(t * 9) * 10);
          c.rotate(-0.22); c.scale(pDeco, pDeco);
          c.fillStyle = "#38BDF8"; c.strokeStyle = "#111827"; c.lineWidth = 8; c.lineJoin = "round";
          c.beginPath();
          c.moveTo(14, -68); c.lineTo(-42, 6); c.lineTo(-4, 6); c.lineTo(-22, 68); c.lineTo(42, -10); c.lineTo(4, -10);
          c.closePath(); c.fill(); c.stroke();
          c.restore();
          // 右侧爆款大红心/星星
          c.save();
          c.translate(W - 148, 495 + Math.cos(t * 9) * 10);
          c.rotate(0.18 + Math.sin(t * 7) * 0.12); c.scale(pDeco, pDeco);
          c.fillStyle = "#FDE047"; c.strokeStyle = "#111827"; c.lineWidth = 7;
          c.beginPath();
          for (let k = 0; k < 10; k++) {
            const rr = k % 2 === 0 ? 58 : 26;
            const aa = (k / 10) * Math.PI * 2 - Math.PI / 2;
            if (k === 0) c.moveTo(Math.cos(aa) * rr, Math.sin(aa) * rr);
            else c.lineTo(Math.cos(aa) * rr, Math.sin(aa) * rr);
          }
          c.closePath(); c.fill(); c.stroke();
          c.restore();
        }
      } else {
        // 3. 压轴终极爆款（5.15s – 9.0s）：「直接封神!!」+ 双圈冲击波 + 漫天彩色礼花狂飙！
        const lt = t - 5.15;
        const p3 = M.easeOutBack(M.clamp(lt / 0.38, 0, 1), 1.9);

        // 扩散白黄冲击光环
        if (lt < 1.1) {
          const wp = lt / 1.1;
          c.save();
          c.strokeStyle = "#FFFDE7"; c.lineWidth = 18 * (1 - wp);
          c.globalAlpha = 1 - wp;
          c.beginPath(); c.arc(cx, cy, 80 + wp * 520, 0, Math.PI * 2); c.stroke();
          c.restore();
        }

        // 36 片狂飙彩色礼花纸屑
        const confCols = ["#FDE047", "#38BDF8", "#EC4899", "#4ADE80", "#FFFFFF"];
        for (let k = 0; k < 36; k++) {
          const ang = (k / 36) * Math.PI * 2 + M.hash(k) * 0.4;
          const spd = 220 + M.hash(k * 9) * 440;
          const px = cx + Math.cos(ang) * spd * Math.min(lt, 1.8);
          const py = cy + Math.sin(ang) * spd * Math.min(lt, 1.8) + 120 * lt * lt * 0.35;
          c.save();
          c.translate(px, py);
          c.rotate(lt * 8 + k);
          c.fillStyle = confCols[k % confCols.length];
          c.strokeStyle = "#111827"; c.lineWidth = 2;
          c.fillRect(-12, -7, 24, 14); c.strokeRect(-12, -7, 24, 14);
          c.restore();
        }

        drawVarietyText("直接封神!!", cx, cy - 16, 152, -0.04 + Math.sin(t * 16) * 0.03, p3, "#FFFFFF", "#F43F5E", "#4C0519");
        drawVarietyText("太秀了！一键三连走起", cx, cy + 148, 48, 0.02, M.easeOutBack(M.clamp((lt - 0.35) / 0.42, 0, 1), 1.8), "#E0F2FE", "#38BDF8", "#0F172A");
      }

      c.restore();
    });
  };
})();


/* ==========================================================================
   《我经常使用 Gemini 制作视频的 15 种风格》
   零模板自由画布入口注册器（将全部 17 幕注册至 window.KouboCanvas）
   ========================================================================== */
(function () {
  "use strict";

  const KC = window.KouboCanvas;
  const G15 = window.__G15;
  if (!KC || !G15 || !G15.renderers) return;

  Object.keys(G15.renderers).forEach(function (sceneId) {
    KC.defineScene(sceneId, G15.renderers[sceneId]);
  });
})();
