// G-038 同脚本三画风独立对照演绎（6 镜导演剪辑版）：
// 镜1 (0-1.8s) 统一事实脚本锁定宣言 → 镜2 (1.8-6.0s) 风格01 扁平信息图（前2s剖面下渗 + 后2s对比柱状图推镜 -65%）→ 镜3 (6.0-8.2s) 风格02 分层纸艺全景展开 → 镜4 (8.2-10.3s) 风格02 地下根系与砾石渗水层 1.45× 微距推镜 + 双手写标注 → 镜5 (10.3-13.0s) 风格03 写实生态视频 + 玻璃遥测 HUD → 镜6 (13.0-15.0s) 三画风同框三联屏终极对照
scene({
  id: 'G-038',
  name: '同脚本三画风独立对照演绎',
  dur: 15,
  still: 13.8,
  dom: true,
  fonts: ['Noto Sans SC', 'Noto Serif SC', 'JetBrains Mono'],

  async init() {
    const sc = SHORT / 1080;
    const A = await loadAssets();
    const [imgPaper, vidCinema] = await Promise.all([
      loadImage('style_paper.jpg'),
      loadVideo('style_cinema.mp4'),
    ]);
    const vo = A.items.find(it => it.kind === '语音合成') || {};
    const voAt = Number(vo.at || 0.35);
    const voLines = (vo.lines || []).map(l => ({ t0: voAt + l.t0, t1: voAt + l.t1, text: l.text }));

    function drawCover(ctx, src, cw, ch, zoom, dx, dy) {
      const sw = src.videoWidth || src.naturalWidth || 1280;
      const sh = src.videoHeight || src.naturalHeight || 720;
      const scale = Math.max(cw / sw, ch / sh) * zoom;
      const dw = sw * scale, dh = sh * scale;
      ctx.drawImage(src, (cw - dw) / 2 + dx, (ch - dh) / 2 + dy, dw, dh);
    }

    STAGE.innerHTML = '';
    STAGE.style.background = '#07151f';
    STAGE.style.fontFamily = '"Noto Sans SC", sans-serif';
    STAGE.style.color = '#f8fafc';
    STAGE.style.overflow = 'hidden';

    const padX = (LAND ? 52 : 32) * sc;

    // 顶部三画风对照导航栏
    const topBar = el('div', {
      style: {
        position: 'absolute', left: `${padX}px`, right: `${padX}px`, top: `${(LAND ? 24 : 42) * sc}px`,
        display: 'flex', flexDirection: LAND ? 'row' : 'column',
        justifyContent: 'space-between', alignItems: LAND ? 'center' : 'flex-start',
        gap: `${8 * sc}px`, zIndex: '40',
      },
    });
    const styleTabs = el('div', {
      style: { display: 'flex', gap: `${6 * sc}px`, padding: `${4 * sc}px`, borderRadius: '999px', background: 'rgba(8,16,28,0.88)', border: '1px solid rgba(255,255,255,0.2)' },
    }, topBar);
    const sMeta = [
      { id: '01 扁平信息图', col: '#0ea5e9' },
      { id: '02 分层纸艺', col: '#d97706' },
      { id: '03 写实影像', col: '#10b981' },
      { id: '三联对照', col: '#8b5cf6' },
    ];
    const tabEls = sMeta.map(m => el('div', {
      style: { padding: `${4 * sc}px ${12 * sc}px`, borderRadius: '999px', fontSize: `${12 * sc}px`, fontWeight: '900', color: '#94a3b8' },
    }, styleTabs, m.id));

    el('div', {
      style: { padding: `${5 * sc}px ${13 * sc}px`, borderRadius: '999px', background: 'rgba(8,16,28,0.86)', border: '1px solid rgba(56,189,248,0.45)', fontFamily: '"JetBrains Mono", monospace', fontSize: `${12 * sc}px`, fontWeight: '800', color: '#7dd3fc' },
    }, topBar, 'LOCKED SCRIPT · 雨水花园削减 65% 地表径流');

    const stageBox = el('div', {
      style: {
        position: 'absolute', left: `${padX}px`, right: `${padX}px`,
        top: `${(LAND ? 88 : 148) * sc}px`, bottom: `${(LAND ? 120 : 196) * sc}px`,
        borderRadius: `${22 * sc}px`, overflow: 'hidden',
        boxShadow: `0 ${28 * sc}px ${76 * sc}px rgba(0,0,0,0.58)`, border: '1.5px solid rgba(255,255,255,0.22)',
      },
    });

    // ==================== 镜 1 (0-1.8s)：同脚本锁定开场宣言 ====================
    const layer0 = el('div', {
      style: {
        position: 'absolute', inset: '0', background: 'radial-gradient(circle at 50% 35%, #11344d, #07151f 72%)',
        display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center',
        textAlign: 'center', padding: `${30 * sc}px`, zIndex: '25',
      },
    }, stageBox);
    el('div', { style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${14 * sc}px`, fontWeight: '900', color: '#38bdf8', letterSpacing: '0.18em' } }, layer0, 'ONE FACTUAL SCRIPT · THREE INDEPENDENT VISUAL STYLES');
    el('div', { style: { fontSize: `${(LAND ? 44 : 34) * sc}px`, fontWeight: '900', marginTop: `${12 * sc}px`, lineHeight: '1.28' } }, layer0, '「城市雨水花园借植被与砾石下渗，\n削减 65% 地表径流」');
    const prePills = el('div', { style: { display: 'flex', gap: `${14 * sc}px`, marginTop: `${22 * sc}px`, flexWrap: 'wrap', justifyContent: 'center' } }, layer0);
    [['01 扁平信息图', '#0ea5e9'], ['02 分层纸艺', '#d97706'], ['03 写实影像', '#10b981']].forEach(([t, c]) => {
      el('div', { style: { padding: `${8 * sc}px ${18 * sc}px`, borderRadius: `${10 * sc}px`, background: `${c}26`, border: `1.5px solid ${c}`, fontSize: `${16 * sc}px`, fontWeight: '900', color: '#fff' } }, prePills, t);
    });

    // ==================== 镜 2 (1.8-6.0s)：风格 01 纯矢量扁平信息图（两段推镜聚焦） ====================
    const layer1 = el('div', {
      style: {
        position: 'absolute', inset: '0', background: 'linear-gradient(155deg, #0b2434 0%, #081722 100%)',
        padding: `${(LAND ? 26 : 18) * sc}px`, display: 'flex', flexDirection: 'column', justifyContent: 'space-between', opacity: '0',
      },
    }, stageBox);
    const l1Head = el('div', { style: { display: 'flex', justifyContent: 'space-between', alignItems: 'center' } }, layer1);
    const l1T = el('div', {}, l1Head);
    el('div', { style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${12 * sc}px`, color: '#38bdf8', fontWeight: '900' } }, l1T, 'STYLE 01 · FLAT VECTOR INFOGRAPHIC');
    el('div', { style: { fontSize: `${(LAND ? 30 : 24) * sc}px`, fontWeight: '900', marginTop: `${2 * sc}px` } }, l1T, '四层剖面下渗机制 × 地表径流对比');
    el('div', { style: { padding: `${8 * sc}px ${16 * sc}px`, borderRadius: `${12 * sc}px`, background: 'rgba(14,165,233,0.2)', border: '1.5px solid #38bdf8', fontFamily: '"JetBrains Mono", monospace', fontSize: `${(LAND ? 28 : 22) * sc}px`, fontWeight: '900', color: '#7dd3fc' } }, l1Head, '-65%');

    const infSvg = el('svg:svg', { viewBox: '0 0 960 350', style: { width: '100%', flex: '1', minHeight: '0', transformOrigin: '50% 50%' } }, layer1);
    el('svg:rect', { x: '24', y: '126', width: '158', height: '30', rx: '6', fill: '#475569' }, infSvg);
    el('svg:text', { x: '103', y: '146', fill: '#e2e8f0', 'font-size': '14', 'font-weight': '800', 'text-anchor': 'middle' }, infSvg, '硬质路面 100%');
    el('svg:path', { d: 'M 182 126 Q 232 180 310 180 L 474 180 Q 534 180 564 126 L 564 210 L 182 210 Z', fill: '#15803d' }, infSvg);
    el('svg:rect', { x: '182', y: '210', width: '382', height: '46', fill: '#78350f' }, infSvg);
    el('svg:rect', { x: '182', y: '256', width: '382', height: '44', fill: '#b45309' }, infSvg);
    el('svg:rect', { x: '182', y: '300', width: '382', height: '36', rx: '8', fill: '#0369a1' }, infSvg);
    el('svg:text', { x: '373', y: '200', fill: '#dcfce7', 'font-size': '14', 'font-weight': '800', 'text-anchor': 'middle' }, infSvg, '① 30cm 乡土植被蓄水滞留层');
    el('svg:text', { x: '373', y: '239', fill: '#fef3c7', 'font-size': '14', 'font-weight': '800', 'text-anchor': 'middle' }, infSvg, '② 45cm 种植土有机过滤层');
    el('svg:text', { x: '373', y: '284', fill: '#ffedd5', 'font-size': '14', 'font-weight': '800', 'text-anchor': 'middle' }, infSvg, '③ 40cm 级配砾石渗透储水层');
    el('svg:text', { x: '373', y: '323', fill: '#e0f2fe', 'font-size': '14', 'font-weight': '800', 'text-anchor': 'middle' }, infSvg, '④ 洁净补给地下水');
    const rainDots = Array.from({ length: 16 }, (_, i) => ({
      c: el('svg:circle', { cx: String(210 + (i % 8) * 44), cy: '30', r: '5', fill: '#38bdf8' }, infSvg),
      y0: 24 + Math.floor(i / 8) * 65, sp: 115 + (i % 3) * 35,
    }));
    const chartG = el('svg:g', {}, infSvg);
    el('svg:rect', { x: '612', y: '52', width: '324', height: '284', rx: '16', fill: 'rgba(15,23,42,0.8)', stroke: '#38bdf8', 'stroke-width': '1.8' }, chartG);
    el('svg:text', { x: '774', y: '88', fill: '#bae6fd', 'font-size': '16', 'font-weight': '900', 'text-anchor': 'middle' }, chartG, '同降雨量地表径流实测对照');
    el('svg:rect', { x: '668', y: '122', width: '76', height: '154', rx: '8', fill: '#f43f5e' }, chartG);
    el('svg:text', { x: '706', y: '112', fill: '#fda4af', 'font-size': '19', 'font-weight': '900', 'font-family': 'JetBrains Mono', 'text-anchor': 'middle' }, chartG, '100%');
    el('svg:text', { x: '706', y: '302', fill: '#cbd5e1', 'font-size': '14', 'font-weight': '700', 'text-anchor': 'middle' }, chartG, '硬质路面');
    const barGarden = el('svg:rect', { x: '802', y: '222', width: '76', height: '54', rx: '8', fill: '#10b981' }, chartG);
    el('svg:text', { x: '840', y: '210', fill: '#6ee7b7', 'font-size': '19', 'font-weight': '900', 'font-family': 'JetBrains Mono', 'text-anchor': 'middle' }, chartG, '35%');
    el('svg:text', { x: '840', y: '302', fill: '#cbd5e1', 'font-size': '14', 'font-weight': '700', 'text-anchor': 'middle' }, chartG, '雨水花园');

    const l1Footer = el('div', { style: { display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: `${10 * sc}px` } }, layer1);
    [['01 植被滞留', '减缓暴雨冲刷'], ['02 砾石过滤', '截留泥沙净水'], ['03 径流 -65%', '缓解城市内涝']].forEach(([a, b]) => {
      const box = el('div', { style: { padding: `${8 * sc}px ${12 * sc}px`, borderRadius: `${10 * sc}px`, background: 'rgba(15,23,42,0.75)', border: '1px solid rgba(56,189,248,0.3)' } }, l1Footer);
      el('div', { style: { fontSize: `${14 * sc}px`, fontWeight: '900', color: '#7dd3fc' } }, box, a);
      el('div', { style: { fontSize: `${12 * sc}px`, color: '#cbd5e1' } }, box, b);
    });

    // ==================== 镜 3 & 镜 4 (6.0-10.3s)：风格 02 分层纸艺（全景 → 1.45× 根系渗水微距） ====================
    const layer2 = el('div', { style: { position: 'absolute', inset: '0', background: '#f5ede0', opacity: '0', overflow: 'hidden' } }, stageBox);
    const pcan = el('canvas', { width: '1280', height: '720', style: { width: '100%', height: '100%', objectFit: 'cover', display: 'block' } }, layer2);
    const pctx = pcan.getContext('2d');
    const paperCard = el('div', {
      style: {
        position: 'absolute', left: `${(LAND ? 28 : 18) * sc}px`, bottom: `${(LAND ? 24 : 18) * sc}px`,
        padding: `${14 * sc}px ${20 * sc}px`, borderRadius: `${14 * sc}px`,
        background: 'rgba(255,251,244,0.94)', border: '2px solid #d97706',
        boxShadow: `0 ${14 * sc}px ${36 * sc}px rgba(120,53,15,0.28)`, color: '#451a03',
      },
    }, layer2);
    const paperSub = el('div', { style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${12 * sc}px`, fontWeight: '900', color: '#b45309' } }, paperCard, 'STYLE 02 · LAYERED PAPER-CRAFT DIORAMA');
    const paperH = el('div', { style: { fontFamily: '"Noto Serif SC", serif', fontSize: `${(LAND ? 24 : 20) * sc}px`, fontWeight: '900', marginTop: `${3 * sc}px` } }, paperCard, '分层纸艺版：植被根系与砾石自然过滤下渗');

    // 镜 4 纸艺微距手写标牌（8.2s 弹出）
    const macroPin = el('div', {
      style: {
        position: 'absolute', right: `${(LAND ? 34 : 18) * sc}px`, top: `${(LAND ? 30 : 18) * sc}px`,
        padding: `${10 * sc}px ${16 * sc}px`, borderRadius: `${12 * sc}px`,
        background: 'rgba(120,53,15,0.88)', border: '1.5px solid #fbbf24', color: '#fef3c7',
        fontSize: `${15 * sc}px`, fontWeight: '800', opacity: '0',
      },
    }, layer2, '🔍 微距细节：根系固土 + 砾石净化下渗（-65% 径流）');

    // ==================== 镜 5 (10.3-13.0s)：风格 03 写实建筑生态影像 + 遥测 HUD ====================
    const layer3 = el('div', { style: { position: 'absolute', inset: '0', background: '#071412', opacity: '0', overflow: 'hidden' } }, stageBox);
    const ccan = el('canvas', { width: '1280', height: '720', style: { width: '100%', height: '100%', objectFit: 'cover', display: 'block' } }, layer3);
    const cctx = ccan.getContext('2d');
    const hudCard = el('div', {
      style: {
        position: 'absolute', right: `${(LAND ? 28 : 18) * sc}px`, bottom: `${(LAND ? 24 : 18) * sc}px`,
        padding: `${14 * sc}px ${20 * sc}px`, borderRadius: `${16 * sc}px`,
        background: 'rgba(6,20,18,0.82)', backdropFilter: 'blur(12px)', border: '1.5px solid rgba(52,211,153,0.6)', color: '#ecfdf5',
      },
    }, layer3);
    el('div', { style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${12 * sc}px`, fontWeight: '900', color: '#34d399' } }, hudCard, 'STYLE 03 · PHOTOREAL ARCHITECTURAL FILM');
    el('div', { style: { fontSize: `${(LAND ? 24 : 20) * sc}px`, fontWeight: '900', marginTop: `${3 * sc}px` } }, hudCard, '写实影像版：同一核心事实 · 削减 65% 地表径流');

    // ==================== 镜 6 (13.0-15.0s)：三画风同框三联屏终极对照 ====================
    const layerTri = el('div', {
      style: {
        position: 'absolute', inset: '0', background: '#061019', padding: `${(LAND ? 18 : 14) * sc}px`,
        display: 'grid', gridTemplateColumns: LAND ? 'repeat(3, 1fr)' : '1fr', gridTemplateRows: LAND ? '1fr auto' : 'repeat(3, 1fr) auto',
        gap: `${12 * sc}px`, opacity: '0', zIndex: '30',
      },
    }, stageBox);

    function makeTriCard(num, name, col) {
      const box = el('div', { style: { position: 'relative', borderRadius: `${14 * sc}px`, overflow: 'hidden', border: `2px solid ${col}`, background: '#0b2230' } }, layerTri);
      el('div', {
        style: { position: 'absolute', left: `${10 * sc}px`, top: `${10 * sc}px`, padding: `${4 * sc}px ${10 * sc}px`, borderRadius: `${7 * sc}px`, background: col, color: '#fff', fontSize: `${13 * sc}px`, fontWeight: '900', zIndex: '5' },
      }, box, `${num} · ${name}`);
      return box;
    }
    const tri1 = makeTriCard('01', '扁平信息图', '#0ea5e9');
    const tri1Svg = el('svg:svg', { viewBox: '0 0 320 220', style: { width: '100%', height: '100%', display: 'block' } }, tri1);
    el('svg:rect', { x: '20', y: '88', width: '280', height: '30', fill: '#15803d' }, tri1Svg);
    el('svg:rect', { x: '20', y: '118', width: '280', height: '28', fill: '#78350f' }, tri1Svg);
    el('svg:rect', { x: '20', y: '146', width: '280', height: '28', fill: '#b45309' }, tri1Svg);
    el('svg:rect', { x: '20', y: '174', width: '280', height: '28', rx: '6', fill: '#0369a1' }, tri1Svg);
    el('svg:text', { x: '160', y: '68', fill: '#7dd3fc', 'font-size': '28', 'font-weight': '900', 'font-family': 'JetBrains Mono', 'text-anchor': 'middle' }, tri1Svg, '-65% RUNOFF');

    const tri2 = makeTriCard('02', '分层纸艺插画', '#d97706');
    el('img', { src: asset('style_paper.jpg'), style: { width: '100%', height: '100%', objectFit: 'cover', display: 'block' } }, tri2);

    const tri3 = makeTriCard('03', '写实生态影像', '#10b981');
    const tri3Can = el('canvas', { width: '640', height: '360', style: { width: '100%', height: '100%', objectFit: 'cover', display: 'block' } }, tri3);
    const tri3Ctx = tri3Can.getContext('2d');

    el('div', {
      style: {
        gridColumn: LAND ? 'span 3' : 'span 1', padding: `${10 * sc}px ${18 * sc}px`, borderRadius: `${10 * sc}px`,
        background: 'rgba(139,92,246,0.2)', border: '1.5px solid #8b5cf6',
        fontSize: `${(LAND ? 17 : 15) * sc}px`, fontWeight: '900', color: '#ede9fe', textAlign: 'center',
      },
    }, layerTri, '同事实脚本（削减 65% 地表径流）· 零改写事实 · 三种独立视觉表达对照');

    const capBar = el('div', {
      style: {
        position: 'absolute', left: `${padX}px`, right: `${padX}px`, bottom: `${(LAND ? 22 : 48) * sc}px`,
        padding: `${13 * sc}px ${22 * sc}px`, borderRadius: `${14 * sc}px`,
        background: 'rgba(8,16,28,0.92)', border: '1px solid rgba(148,163,184,0.28)',
        fontSize: `${(LAND ? 25 : 26) * sc}px`, fontWeight: '800', textAlign: 'center', color: '#f8fafc', zIndex: '40',
      },
    });

    this.ctx = {
      imgPaper, vidCinema, pctx, cctx, tri3Ctx, drawCover, tabEls, sMeta,
      layer0, layer1, infSvg, rainDots, barGarden, layer2, paperSub, paperH, macroPin, layer3, layerTri, capBar, voLines,
    };
  },

  async draw(ctx, t) {
    const s = this.ctx;
    const p1 = eInOutCubic(clamp((t - 1.65) / 0.38, 0, 1));
    const p2 = eInOutCubic(clamp((t - 5.95) / 0.42, 0, 1));
    const p3 = eInOutCubic(clamp((t - 10.15) / 0.42, 0, 1));
    const pTri = eInOutCubic(clamp((t - 12.85) / 0.45, 0, 1));

    const tabIdx = t < 6.1 ? 0 : (t < 10.3 ? 1 : (t < 13.0 ? 2 : 3));
    s.tabEls.forEach((elTab, i) => {
      const on = i === tabIdx;
      elTab.style.background = on ? s.sMeta[i].col : 'transparent';
      elTab.style.color = on ? '#fff' : '#94a3b8';
    });

    s.layer0.style.opacity = String(1 - p1);
    s.layer0.style.transform = `scale(${(1.0 + t * 0.03).toFixed(4)})`;
    s.layer1.style.opacity = String(p1 * (1 - p2));
    s.layer2.style.opacity = String(p2 * (1 - p3));
    s.layer3.style.opacity = String(p3 * (1 - pTri));
    s.layerTri.style.opacity = String(pTri);
    s.layerTri.style.transform = `scale(${(0.96 + pTri * 0.04 + Math.max(0, t - 13.0) * 0.008).toFixed(4)})`;

    // 镜 2：扁平信息图动态雨滴 + 4.0s 轻微推向右柱图
    if (p1 > 0.01 && p2 < 0.99) {
      for (const rd of s.rainDots) {
        rd.c.setAttribute('cy', (20 + ((rd.y0 + t * rd.sp) % 295)).toFixed(1));
      }
      const bp = eOutCubic(clamp((t - 2.3) / 1.2, 0, 1));
      const h = 154 - 100 * bp;
      s.barGarden.setAttribute('y', (276 - h).toFixed(1));
      s.barGarden.setAttribute('height', h.toFixed(1));
      const zm = eInOutCubic(clamp((t - 3.9) / 0.8, 0, 1));
      s.infSvg.style.transformOrigin = '58% 50%';
      s.infSvg.style.transform = `scale(${(1.0 + zm * 0.07).toFixed(3)})`;
    }

    // 镜 3 & 4：纸艺全景 -> 8.2s 微距 1.45× 推至根系与砾石渗水层
    if (p2 > 0.01 && p3 < 0.99) {
      const macroP = eInOutCubic(clamp((t - 8.1) / 0.85, 0, 1));
      const z = 1.02 + clamp((t - 6.0) / 2.2, 0, 1) * 0.06 + macroP * 0.42;
      const dy = -macroP * 145;
      s.pctx.clearRect(0, 0, 1280, 720);
      s.drawCover(s.pctx, s.imgPaper, 1280, 720, z, -macroP * 30, dy);
      s.macroPin.style.opacity = String(macroP);
      s.paperSub.textContent = macroP > 0.4 ? 'STYLE 02 · MACRO DETAIL · 地下过滤剖面' : 'STYLE 02 · LAYERED PAPER-CRAFT DIORAMA';
    }

    // 镜 5 & 6：写实生态影像视频（持续播放至镜 6 三联屏右侧）
    if (p3 > 0.01) {
      const lt = Math.max(0, t - 10.3);
      const f = await videoAt(s.vidCinema, lt, { mode: 'clamp' });
      s.cctx.clearRect(0, 0, 1280, 720);
      s.drawCover(s.cctx, f, 1280, 720, 1.02 + clamp(lt / 3.0, 0, 1) * 0.06, 0, 0);
      if (pTri > 0.01) {
        s.tri3Ctx.clearRect(0, 0, 640, 360);
        s.tri3Ctx.drawImage(f, 0, 0, 640, 360);
      }
    }

    const cur = s.voLines.find(l => t >= l.t0 - 0.1 && t <= l.t1 + 0.3) || s.voLines[s.voLines.length - 1];
    s.capBar.textContent = cur ? cur.text : '';
  },
});
