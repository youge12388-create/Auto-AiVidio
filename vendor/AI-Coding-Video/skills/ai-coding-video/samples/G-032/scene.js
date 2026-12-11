// G-032 MG 科学原理动画：Kurzgesagt 风格反渗透净水原理，以手写 SVG 装置底图叠加确定性分子物理运动、0.6 MPa 液压活塞推压、1000× 圆形微观放大镜纳米筛分剖面与三步机制总结
// 素材：生图（手写 SVG 装置底图）；语音合成（青水温润男声公开音色）；配乐 CC0
scene({
  id: 'G-032',
  name: 'MG 科学原理动画',
  dur: 15,
  still: 9.2,
  dom: true,
  fonts: ['Noto Sans SC', 'JetBrains Mono'],

  async init() {
    const sc = SHORT / 1080;
    const A = await loadAssets();

    STAGE.innerHTML = '';
    STAGE.style.background = 'radial-gradient(circle at 50% 35%, #0e2444 0%, #071326 58%, #040a16 100%)';
    STAGE.style.fontFamily = '"Noto Sans SC", sans-serif';
    STAGE.style.color = '#f8fafc';
    STAGE.style.overflow = 'hidden';

    const glow = el('div', {
      style: {
        position: 'absolute', inset: '-15%', pointerEvents: 'none',
        background: 'radial-gradient(circle at 50% 45%, rgba(34,211,238,0.16) 0%, rgba(52,211,153,0.08) 42%, transparent 70%)',
      },
    });

    const padX = (LAND ? 70 : 40) * sc;
    const topBar = el('div', {
      style: {
        position: 'absolute', left: `${padX}px`, right: `${padX}px`, top: `${(LAND ? 34 : 60) * sc}px`,
        display: 'flex', justifyContent: 'space-between', alignItems: 'center', zIndex: '30',
      },
    });
    const hl = el('div', {}, topBar);
    el('div', { style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${14 * sc}px`, color: '#22d3ee', letterSpacing: '0.12em', fontWeight: '800' } }, hl, 'SCIENCE MECHANISM · REVERSE OSMOSIS');
    el('div', { style: { fontSize: `${(LAND ? 34 : 34) * sc}px`, fontWeight: '900', marginTop: `${3 * sc}px` } }, hl, '反渗透净水：盐水如何变直饮纯水？');

    const gaugePill = el('div', {
      style: {
        padding: `${8 * sc}px ${18 * sc}px`, borderRadius: '999px',
        background: 'rgba(34,211,238,0.14)', border: '1.5px solid rgba(34,211,238,0.45)',
        fontFamily: '"JetBrains Mono", monospace', fontSize: `${18 * sc}px`, fontWeight: '800', color: '#67e8f9',
      },
    }, topBar, 'P = 0.00 MPa');

    // 主 MG 装置舞台（手写 ro_diagram.svg 底图 + 同步动态粒子与活塞 SVG 叠加层）
    const diagW = (LAND ? 1420 : 980) * sc;
    const diagH = diagW * 0.5;
    const stageBox = el('div', {
      style: {
        position: 'absolute', left: `${(W - diagW) / 2}px`,
        top: `${LAND ? 132 * sc : 270 * sc}px`,
        width: `${diagW}px`, height: `${diagH}px`,
        borderRadius: `${24 * sc}px`, overflow: 'visible',
      },
    });

    // 载入原创手写矢量底图
    el('img', {
      src: asset('ro_diagram.svg'),
      style: { position: 'absolute', inset: '0', width: '100%', height: '100%', objectFit: 'contain', filter: 'drop-shadow(0 28px 60px rgba(0,0,0,0.55))' },
    }, stageBox);

    // 同步 960x480 坐标系动态 SVG 层（活塞、水位、水分子/盐离子粒子、压力箭头）
    const svg = el('svg:svg', {
      viewBox: '0 0 960 480',
      style: { position: 'absolute', inset: '0', width: '100%', height: '100%', overflow: 'visible' },
    }, stageBox);

    // 右侧动态纯水水位抬升
    const pureLevel = el('svg:rect', { x: '496', y: '390', width: '392', height: '10', rx: '10', fill: '#10b981', opacity: '0.28' }, svg);

    // 左侧高压活塞与向下推力箭头
    const pistonG = el('svg:g', {}, svg);
    el('svg:rect', { x: '246', y: '2', width: '44', height: '112', rx: '8', fill: '#94a3b8' }, pistonG);
    el('svg:rect', { x: '74', y: '106', width: '388', height: '26', rx: '8', fill: '#e2e8f0', stroke: '#38bdf8', 'stroke-width': '3' }, pistonG);
    const arrowG = el('svg:g', { opacity: '0' }, pistonG);
    [150, 268, 386].forEach(ax => {
      el('svg:path', { d: `M ${ax} 142 L ${ax} 184 M ${ax - 12} 170 L ${ax} 186 L ${ax + 12} 170`, stroke: '#fbbf24', 'stroke-width': '5', 'stroke-linecap': 'round', 'stroke-linejoin': 'round', fill: 'none' }, arrowG);
    });

    // 腔室与半透膜标签
    const mkLbl = (x, y, txt, col, sz = 18) => el('svg:text', {
      x, y, fill: col, 'font-size': sz, 'font-weight': '800', 'font-family': 'Noto Sans SC', 'text-anchor': 'middle',
    }, svg, txt);
    mkLbl(268, 438, '原水高压腔（盐水 + 杂质）', '#7dd3fc', 19);
    mkLbl(692, 438, '纯水渗透腔（直饮纯水）', '#6ee7b7', 19);
    mkLbl(480, 56, 'RO 半透膜 · 孔径 0.0001 μm', '#22d3ee', 20);

    // 确定性分子粒子池
    const R = mulberry32(2026032);
    const waters = Array.from({ length: 28 }, (_, i) => {
      const c = el('svg:circle', { r: '7', fill: '#38bdf8', stroke: '#e0f2fe', 'stroke-width': '2' }, svg);
      return { el: c, x0: 95 + R() * 340, y0: 155 + R() * 225, spd: 0.25 + R() * 0.45, phase: R() * 6.28, passAt: 3.4 + (i / 28) * 5.2 };
    });
    const salts = Array.from({ length: 14 }, (_, i) => {
      const g = el('svg:g', {}, svg);
      el('svg:circle', { r: '14', fill: '#f97316', stroke: '#ffedd5', 'stroke-width': '2.5' }, g);
      el('svg:text', { y: '5', fill: '#fff', 'font-size': '11', 'font-weight': '800', 'font-family': 'JetBrains Mono', 'text-anchor': 'middle' }, g, i % 2 ? 'Cl⁻' : 'Na⁺');
      return { el: g, x0: 110 + R() * 310, y0: 165 + R() * 205, phase: R() * 6.28, bounceAt: 4.0 + R() * 3.5 };
    });
    const impurities = Array.from({ length: 5 }, () => {
      const c = el('svg:circle', { r: '18', fill: '#a855f7', stroke: '#f3e8ff', 'stroke-width': '2.5', opacity: '0.9' }, svg);
      return { el: c, x0: 115 + R() * 280, y0: 180 + R() * 175, phase: R() * 6.28 };
    });

    // ================= 1000× 圆形微观纳米放大镜（7.4-11.5s 浮现） =================
    const lensSz = (LAND ? 460 : 470) * sc;
    const lens = el('div', {
      style: {
        position: 'absolute', left: '50%', top: LAND ? '51%' : '54%',
        width: `${lensSz}px`, height: `${lensSz}px`, marginLeft: `${-lensSz / 2}px`, marginTop: `${-lensSz / 2}px`,
        borderRadius: '50%', background: 'radial-gradient(circle, #0c2240 0%, #061224 100%)',
        border: `${5 * sc}px solid #22d3ee`,
        boxShadow: `0 0 0 ${10 * sc}px rgba(34,211,238,0.14), 0 ${30 * sc}px ${90 * sc}px rgba(0,0,0,0.8)`,
        overflow: 'hidden', zIndex: '28', opacity: '0', transform: 'scale(0.5)',
      },
    });
    const lensSvg = el('svg:svg', { viewBox: '0 0 400 400', style: { width: '100%', height: '100%' } }, lens);
    // 纳米膜壁与精确孔道
    el('svg:rect', { x: '184', y: '0', width: '32', height: '150', fill: '#155e75', stroke: '#22d3ee', 'stroke-width': '3' }, lensSvg);
    el('svg:rect', { x: '184', y: '250', width: '32', height: '150', fill: '#155e75', stroke: '#22d3ee', 'stroke-width': '3' }, lensSvg);
    el('svg:text', { x: '200', y: '44', fill: '#67e8f9', 'font-size': '18', 'font-weight': '800', 'font-family': 'JetBrains Mono', 'text-anchor': 'middle' }, lensSvg, '1000× NANO ZOOM');
    el('svg:text', { x: '200', y: '138', fill: '#a5f3fc', 'font-size': '14', 'font-weight': '700', 'font-family': 'JetBrains Mono', 'text-anchor': 'middle' }, lensSvg, '0.0001 μm 孔道');

    const lensH2O = [0, 1, 2].map(i => {
      const g = el('svg:g', {}, lensSvg);
      el('svg:circle', { r: '17', fill: '#38bdf8', stroke: '#e0f2fe', 'stroke-width': '3' }, g);
      el('svg:text', { y: '5', fill: '#082f49', 'font-size': '12', 'font-weight': '900', 'font-family': 'JetBrains Mono', 'text-anchor': 'middle' }, g, 'H₂O');
      return g;
    });
    const lensSalt = el('svg:g', {}, lensSvg);
    el('svg:circle', { r: '36', fill: '#f97316', stroke: '#ffedd5', 'stroke-width': '4' }, lensSalt);
    el('svg:text', { y: '6', fill: '#fff', 'font-size': '16', 'font-weight': '900', 'font-family': 'JetBrains Mono', 'text-anchor': 'middle' }, lensSalt, 'Na⁺ 截留');
    el('svg:text', { x: '200', y: '312', fill: '#6ee7b7', 'font-size': '15', 'font-weight': '800', 'font-family': 'Noto Sans SC', 'text-anchor': 'middle' }, lensSvg, 'H₂O 0.28 nm 穿过 ✓');
    el('svg:text', { x: '200', y: '338', fill: '#fcd34d', 'font-size': '15', 'font-weight': '800', 'font-family': 'Noto Sans SC', 'text-anchor': 'middle' }, lensSvg, '水合盐离子 0.72 nm 拦截 ✕');

    // ================= 末段三步总结 + 简化边界卡（11.5-15.0s） =================
    const endBar = el('div', {
      style: {
        position: 'absolute', left: `${padX}px`, right: `${padX}px`,
        bottom: `${(LAND ? 100 : 184) * sc}px`, zIndex: '32', opacity: '0',
        display: 'flex', flexDirection: 'column', gap: `${12 * sc}px`,
      },
    });
    const stepRow = el('div', { style: { display: 'grid', gridTemplateColumns: LAND ? 'repeat(3, 1fr)' : '1fr', gap: `${14 * sc}px` } }, endBar);
    [
      ['01 高压驱动', '0.6 MPa 克服自然渗透压', '#fbbf24'],
      ['02 纳米筛分', '仅水分子穿过 0.0001 μm 孔道', '#22d3ee'],
      ['03 浓水排出', '拦截盐离子与杂质冲走防堵', '#f97316'],
    ].forEach(([hd, bd, col]) => {
      const c = el('div', {
        style: {
          padding: `${16 * sc}px ${20 * sc}px`, borderRadius: `${14 * sc}px`,
          background: 'rgba(11,23,42,0.94)', border: `1.5px solid ${col}66`,
          boxShadow: `0 ${14 * sc}px ${36 * sc}px rgba(0,0,0,0.55)`,
        },
      }, stepRow);
      el('div', { style: { fontSize: `${21 * sc}px`, fontWeight: '900', color: col } }, c, hd);
      el('div', { style: { fontSize: `${17 * sc}px`, color: '#cbd5e1', marginTop: `${4 * sc}px` } }, c, bd);
    });
    el('div', {
      style: {
        padding: `${8 * sc}px ${18 * sc}px`, borderRadius: `${8 * sc}px`,
        background: 'rgba(15,23,42,0.85)', border: '1px solid rgba(148,163,184,0.22)',
        fontSize: `${15 * sc}px`, color: '#94a3b8', textAlign: 'center',
      },
    }, endBar, '科学简化边界：分子尺寸与膜孔比例为教学放大示意，实际净水伴随废水比、回收率与膜通量衰减。');

    // 字幕与署名
    const subWrap = el('div', {
      style: { position: 'absolute', left: `${padX}px`, right: `${padX}px`, bottom: `${(LAND ? 26 : 64) * sc}px`, display: 'flex', justifyContent: 'center', zIndex: '40' },
    });
    const subPill = el('div', {
      style: {
        padding: `${11 * sc}px ${26 * sc}px`, borderRadius: `${12 * sc}px`,
        background: 'rgba(4,10,22,0.9)', border: '1px solid rgba(34,211,238,0.28)',
        fontSize: `${(LAND ? 29 : 33) * sc}px`, fontWeight: '700', color: '#f8fafc', textAlign: 'center',
      },
    }, subWrap);
    el('div', { style: { position: 'absolute', right: `${24 * sc}px`, bottom: `${10 * sc}px`, fontSize: `${14 * sc}px`, color: 'rgba(148,163,184,0.62)' } }, STAGE, credits(A));

    return { A, sc, glow, stageBox, gaugePill, pistonG, arrowG, pureLevel, waters, salts, impurities, lens, lensH2O, lensSalt, endBar, subPill };
  },

  draw(ctx, t, s) {
    const { sc, glow, stageBox, gaugePill, pistonG, arrowG, pureLevel, waters, salts, impurities, lens, lensH2O, lensSalt, endBar, subPill } = s;

    glow.style.transform = `translate3d(${Math.sin(t * 0.5) * 45 * sc}px, ${Math.cos(t * 0.4) * 28 * sc}px, 0)`;

    // 活塞下压与实时压力表读数 (2.4s -> 6.8s: 0.00 -> 0.60 MPa)
    const pressP = eInOutCubic(inv(2.2, 6.8, t));
    const mpa = (0.60 * pressP).toFixed(2);
    gaugePill.textContent = `P = ${mpa} MPa${pressP > 0.5 ? ' · 克服渗透压' : ''}`;
    gaugePill.style.borderColor = pressP > 0.5 ? '#fbbf24' : 'rgba(34,211,238,0.45)';
    gaugePill.style.color = pressP > 0.5 ? '#fde68a' : '#67e8f9';

    pistonG.setAttribute('transform', `translate(0, ${(pressP * 44).toFixed(1)})`);
    arrowG.setAttribute('opacity', (pressP * (0.6 + 0.4 * Math.sin(t * 9))).toFixed(2));

    // 右侧纯水水位抬升
    const fillP = eInOutCubic(inv(3.5, 11.2, t));
    const ph = 18 + 235 * fillP;
    pureLevel.setAttribute('y', (398 - ph).toFixed(1));
    pureLevel.setAttribute('height', ph.toFixed(1));

    // 水分子穿越 RO 膜动画（确定性）
    waters.forEach(w => {
      const pass = eInOutCubic(inv(w.passAt, w.passAt + 1.5, t));
      const x = lerp(w.x0, 520 + ((w.x0 * 1.7) % 340), pass) + Math.sin(t * 3 + w.phase) * 9;
      const y = clamp(w.y0 + pressP * 26 + Math.cos(t * 2.6 + w.phase) * 11, 165, 385);
      w.el.setAttribute('cx', x.toFixed(1));
      w.el.setAttribute('cy', y.toFixed(1));
      w.el.setAttribute('fill', pass > 0.55 ? '#34d399' : '#38bdf8');
    });

    // 橙色盐离子撞膜弹回并向浓水排口汇流
    salts.forEach(st => {
      const hit = Math.sin(clamp(inv(st.bounceAt, st.bounceAt + 1.4, t)) * Math.PI);
      const drain = eInOutCubic(inv(7.0, 12.5, t));
      const bx = lerp(st.x0, 444, hit * 0.85);
      const x = lerp(bx, 95 + (st.x0 % 140), drain) + Math.sin(t * 2.5 + st.phase) * 8;
      const y = clamp(lerp(st.y0 + pressP * 28, 355, drain * 0.72) + Math.cos(t * 2.2 + st.phase) * 10, 175, 382);
      st.el.setAttribute('transform', `translate(${x.toFixed(1)}, ${y.toFixed(1)})`);
    });

    // 紫色大分子杂质截留
    impurities.forEach(im => {
      const x = clamp(im.x0 + Math.sin(t * 1.8 + im.phase) * 26, 100, 425);
      const y = clamp(im.y0 + pressP * 32 + Math.cos(t * 1.5 + im.phase) * 14, 185, 372);
      im.el.setAttribute('cx', x.toFixed(1));
      im.el.setAttribute('cy', y.toFixed(1));
    });

    // 1000× 圆形纳米放大镜 (7.3s 弹出 -> 11.4s 收回)
    const lIn = eOutBack(inv(7.3, 8.1, t), 1.2);
    const lOut = 1 - smooth(11.1, 11.7, t);
    const lv = clamp(lIn) * lOut;
    lens.style.opacity = clamp(inv(7.3, 7.7, t) * lOut).toFixed(3);
    lens.style.transform = `scale(${lerp(0.45, 1.0, lv).toFixed(3)})`;
    stageBox.style.filter = lv > 0.1 ? `brightness(${lerp(1, 0.48, lv).toFixed(2)})` : 'none';

    // 放大镜内分子动画
    lensH2O.forEach((g, i) => {
      const p = ((t * 0.55 + i * 0.33) % 1);
      const lx = lerp(55, 345, p);
      const ly = 200 + Math.sin(p * Math.PI * 2 + i) * 16;
      g.setAttribute('transform', `translate(${lx.toFixed(1)}, ${ly.toFixed(1)})`);
    });
    const bounce = Math.abs(Math.sin(t * 3.4));
    const sx = lerp(142, 92, bounce);
    lensSalt.setAttribute('transform', `translate(${sx.toFixed(1)}, ${(200 + Math.sin(t * 2.2) * 24).toFixed(1)})`);

    // 末段总结卡（同时将上方装置优雅微缩上移，避免任何文字重叠）
    const eb = eOutCubic(inv(11.6, 12.3, t));
    endBar.style.opacity = eb.toFixed(3);
    endBar.style.transform = `translate3d(0, ${(1 - eb) * 32 * sc}px, 0)`;
    if (LAND) {
      stageBox.style.transform = `translate3d(0, ${(-68 * eb * sc).toFixed(1)}px, 0) scale(${lerp(1, 0.84, eb).toFixed(3)})`;
    } else {
      stageBox.style.transform = `translate3d(0, ${(-55 * eb * sc).toFixed(1)}px, 0) scale(${lerp(1, 0.92, eb).toFixed(3)})`;
    }

    const cue = cueAt(s.A, t);
    subPill.style.opacity = cue ? '1' : '0';
    if (cue) subPill.textContent = cue.text;
  },
});
