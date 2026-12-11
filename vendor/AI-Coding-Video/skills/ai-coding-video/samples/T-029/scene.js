// T-029 企业经营汇报：Bloomberg / 发布会质感深色玻璃看板，由模拟季度经营 CSV 驱动 3D 镜头推进、巨型营收钩子、SVG 柱状与项目进度双盘、Q3 毛利悬崖红框预警与下季三阶行动卡
// 素材：数据（模拟企业经营集）；旁白（青水公开播音音色）；配乐 CC0
scene({
  id: 'T-029',
  name: '企业经营汇报',
  dur: 15,
  still: 9.2,
  dom: true,
  fonts: ['Noto Sans SC', 'JetBrains Mono'],

  async init() {
    const sc = SHORT / 1080;
    const A = await loadAssets();
    const rows = parseCSV(await loadText('quarterly_ops.csv'));
    const totalRev = rows.reduce((a, r) => a + r.revenue_m, 0);
    const avgMargin = rows.reduce((a, r) => a + r.margin_pct, 0) / rows.length;
    const q4Ret = rows[rows.length - 1].retention_pct;
    const q4Del = rows[rows.length - 1].delivery_pct;

    STAGE.innerHTML = '';
    STAGE.style.background = 'radial-gradient(circle at 78% 18%, #1a2342 0%, #090e1c 52%, #05070f 100%)';
    STAGE.style.fontFamily = '"Noto Sans SC", sans-serif';
    STAGE.style.color = '#f8fafc';
    STAGE.style.overflow = 'hidden';

    // 氛围动态光斑与极细建筑网格
    const glow = el('div', {
      style: {
        position: 'absolute', inset: '-20%', pointerEvents: 'none',
        background: 'radial-gradient(circle at 50% 45%, rgba(245,158,11,0.14) 0%, rgba(45,212,191,0.08) 38%, transparent 70%)',
      },
    });
    el('div', {
      style: {
        position: 'absolute', inset: '0', pointerEvents: 'none',
        backgroundImage: `linear-gradient(rgba(148,163,184,0.055) 1px, transparent 1px), linear-gradient(90deg, rgba(148,163,184,0.055) 1px, transparent 1px)`,
        backgroundSize: `${64 * sc}px ${64 * sc}px`,
      },
    });

    // 顶栏（极克制发布会风）
    const padX = (LAND ? 76 : 48) * sc;
    const topBar = el('div', {
      style: {
        position: 'absolute', left: `${padX}px`, right: `${padX}px`, top: `${(LAND ? 42 : 68) * sc}px`,
        display: 'flex', justifyContent: 'space-between', alignItems: 'center', zIndex: '30',
      },
    });
    const brandBox = el('div', {}, topBar);
    el('div', {
      style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${15 * sc}px`, color: '#fbbf24', letterSpacing: '0.12em', fontWeight: '700' },
    }, brandBox, 'FY2025 EXECUTIVE BRIEFING · ANNUAL REVIEW');
    el('div', {
      style: { fontSize: `${(LAND ? 34 : 36) * sc}px`, fontWeight: '900', marginTop: `${4 * sc}px`, letterSpacing: '-0.01em' },
    }, brandBox, '星云智造 · 年度经营复盘');

    const stepBadge = el('div', {
      style: {
        padding: `${8 * sc}px ${18 * sc}px`, borderRadius: '999px',
        background: 'rgba(245,158,11,0.14)', border: '1px solid rgba(251,191,36,0.45)',
        fontFamily: '"JetBrains Mono", monospace', fontSize: `${15 * sc}px`, color: '#fcd34d', fontWeight: '700',
      },
    }, topBar, '01 / 04 · KPI 总览');

    // 3D 摄像机舞台
    const vp = el('div', {
      style: {
        position: 'absolute', inset: '0', perspective: `${1450 * sc}px`, perspectiveOrigin: '50% 50%',
      },
    });
    const cam = el('div', {
      style: { position: 'absolute', inset: '0', transformStyle: 'preserve-3d' },
    }, vp);

    const stageTop = (LAND ? 148 : 210) * sc;
    const stageBot = (LAND ? 132 : 210) * sc;
    const mkLayer = () => el('div', {
      style: {
        position: 'absolute', left: `${padX}px`, right: `${padX}px`,
        top: `${stageTop}px`, bottom: `${stageBot}px`,
        display: 'flex', flexDirection: 'column', justifyContent: 'center',
        willChange: 'transform, opacity, filter',
      },
    }, cam);

    // ================= 场景 1：巨型营收数字 + 3 枚左色条 KPI 玻璃卡 =================
    const L1 = mkLayer();
    const heroBox = el('div', {
      style: {
        display: 'flex', flexDirection: LAND ? 'row' : 'column', alignItems: LAND ? 'center' : 'stretch',
        justifyContent: 'space-between', gap: `${(LAND ? 44 : 28) * sc}px`,
        padding: `${(LAND ? 46 : 36) * sc}px`, borderRadius: `${24 * sc}px`,
        background: 'linear-gradient(135deg, rgba(18,28,52,0.88), rgba(11,17,32,0.82))',
        border: '1px solid rgba(251,191,36,0.28)',
        boxShadow: `0 ${32 * sc}px ${90 * sc}px rgba(0,0,0,0.55), inset 0 1px 0 rgba(255,255,255,0.08)`,
      },
    }, L1);
    const heroLeft = el('div', {}, heroBox);
    el('div', { style: { fontSize: `${22 * sc}px`, color: '#94a3b8', fontWeight: '700', letterSpacing: '0.04em' } }, heroLeft, '2025 全年总营收');
    const heroNum = el('div', {
      style: {
        fontFamily: '"JetBrains Mono", monospace', fontSize: `${(LAND ? 128 : 112) * sc}px`, fontWeight: '800',
        lineHeight: '1.05', marginTop: `${10 * sc}px`, letterSpacing: '-0.03em',
        background: 'linear-gradient(180deg, #fffbeb 0%, #fbbf24 62%, #d97706 100%)',
        webkitBackgroundClip: 'text', backgroundClip: 'text', color: 'transparent',
      },
    }, heroLeft, '¥9,800万');
    el('div', {
      style: {
        display: 'inline-block', marginTop: `${14 * sc}px`, padding: `${6 * sc}px ${16 * sc}px`, borderRadius: '999px',
        background: 'rgba(16,185,129,0.16)', border: '1px solid rgba(52,211,153,0.45)',
        color: '#6ee7b7', fontFamily: '"JetBrains Mono", monospace', fontSize: `${20 * sc}px`, fontWeight: '700',
      },
    }, heroLeft, '▲ +24.8% YoY · 四季度连续爬坡');

    const kpiGrid = el('div', {
      style: {
        display: 'grid', gridTemplateColumns: LAND ? '1fr' : '1fr', gap: `${18 * sc}px`,
        width: LAND ? `${520 * sc}px` : '100%',
      },
    }, heroBox);
    const kpiDefs = [
      { lab: '综合毛利率', val: '34.0%', sub: 'Q4 回升至 36.5%', col: '#2dd4bf' },
      { lab: 'Q4 客户留存', val: '96.4%', sub: '全年净升 +2.9pp', col: '#38bdf8' },
      { lab: '准时交付率', val: '95.1%', sub: '核心项目按期推进', col: '#a78bfa' },
    ];
    const kpiVals = [];
    const kpiCards = kpiDefs.map(k => {
      const c = el('div', {
        style: {
          position: 'relative', padding: `${20 * sc}px ${24 * sc}px ${20 * sc}px ${30 * sc}px`,
          borderRadius: `${16 * sc}px`, background: 'rgba(15,23,42,0.84)',
          border: '1px solid rgba(148,163,184,0.18)', display: 'flex', justifyContent: 'space-between', alignItems: 'center',
        },
      }, kpiGrid);
      el('div', {
        style: { position: 'absolute', left: '0', top: `${14 * sc}px`, bottom: `${14 * sc}px`, width: `${4.5 * sc}px`, borderRadius: `${4 * sc}px`, background: k.col },
      }, c);
      const l = el('div', {}, c);
      el('div', { style: { fontSize: `${18 * sc}px`, color: '#94a3b8', fontWeight: '600' } }, l, k.lab);
      el('div', { style: { fontSize: `${15 * sc}px`, color: '#cbd5e1', marginTop: `${4 * sc}px` } }, l, k.sub);
      const v = el('div', {
        style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${40 * sc}px`, fontWeight: '800', color: k.col },
      }, c, k.val);
      kpiVals.push(v);
      return c;
    });

    // ================= 场景 2：季度营收柱 + 项目进度甘特双盘 =================
    const L2 = mkLayer();
    const dual = el('div', {
      style: {
        display: 'grid', gridTemplateColumns: LAND ? '1.05fr 1fr' : '1fr', gap: `${24 * sc}px`,
        height: '100%',
      },
    }, L2);
    const mkPanel = (title, tag) => {
      const p = el('div', {
        style: {
          background: 'rgba(15,23,42,0.86)', border: '1px solid rgba(148,163,184,0.2)',
          borderRadius: `${20 * sc}px`, padding: `${28 * sc}px`, display: 'flex', flexDirection: 'column',
          boxShadow: `0 ${26 * sc}px ${70 * sc}px rgba(0,0,0,0.5)`,
        },
      }, dual);
      const hdr = el('div', { style: { display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: `${18 * sc}px` } }, p);
      el('div', { style: { fontSize: `${24 * sc}px`, fontWeight: '800', color: '#f8fafc' } }, hdr, title);
      el('div', { style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${14 * sc}px`, color: '#5eead4' } }, hdr, tag);
      return p;
    };

    const pRev = mkPanel('季度营收推进', 'UNIT · RMB MILLION');
    const barWrap = el('div', {
      style: { flex: '1', display: 'flex', alignItems: 'flex-end', justifyContent: 'space-around', padding: `${16 * sc}px ${8 * sc}px ${8 * sc}px` },
    }, pRev);
    const barEls = rows.map((r, i) => {
      const col = el('div', { style: { display: 'flex', flexDirection: 'column', alignItems: 'center', width: '20%', height: '100%', justifyContent: 'flex-end' } }, barWrap);
      const num = el('div', { style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${22 * sc}px`, fontWeight: '800', color: i === 3 ? '#fbbf24' : '#e2e8f0', marginBottom: `${10 * sc}px` } }, col, `${r.revenue_m}`);
      const fill = el('div', {
        style: {
          width: '72%', height: '0%', borderRadius: `${10 * sc}px ${10 * sc}px ${4 * sc}px ${4 * sc}px`,
          background: i === 3 ? 'linear-gradient(180deg, #fbbf24, #b45309)' : 'linear-gradient(180deg, #2dd4bf, #0f766e)',
          boxShadow: i === 3 ? '0 0 28px rgba(251,191,36,0.35)' : '0 0 22px rgba(45,212,191,0.22)',
        },
      }, col);
      el('div', { style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${18 * sc}px`, color: '#94a3b8', marginTop: `${12 * sc}px`, fontWeight: '700' } }, col, r.quarter);
      return { fill, num, r };
    });

    const pProj = mkPanel('重点项目进度与风险状态', 'Q4 交付率 95.1%');
    const projList = el('div', { style: { flex: '1', display: 'flex', flexDirection: 'column', justifyContent: 'space-around', gap: `${12 * sc}px` } }, pProj);
    const projEls = rows.map(r => {
      const item = el('div', {}, projList);
      const stCol = r.risk === '正常' ? '#34d399' : r.risk === '成本偏高' ? '#fb7185' : '#fbbf24';
      const top = el('div', { style: { display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: `${8 * sc}px` } }, item);
      el('div', { style: { fontSize: `${21 * sc}px`, fontWeight: '700', color: '#f1f5f9' } }, top, `${r.quarter} · ${r.project}`);
      const pct = el('div', { style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${18 * sc}px`, fontWeight: '700', color: stCol } }, top, `${r.risk} · ${r.progress_pct}%`);
      const track = el('div', { style: { height: `${14 * sc}px`, borderRadius: '999px', background: '#1e293b', overflow: 'hidden' } }, item);
      const bar = el('div', { style: { height: '100%', width: '0%', borderRadius: '999px', background: stCol, boxShadow: `0 0 16px ${stCol}66` } }, track);
      return { bar, pct, r };
    });

    // ================= 场景 3：Q3 毛利悬崖 SVG 折线预警（3D 推近聚焦） =================
    const L3 = mkLayer();
    const dipCard = el('div', {
      style: {
        position: 'relative', height: '100%', borderRadius: `${24 * sc}px`,
        background: 'linear-gradient(160deg, rgba(22,28,48,0.92), rgba(15,12,24,0.92))',
        border: '1.5px solid rgba(244,63,94,0.45)', padding: `${30 * sc}px`,
        display: 'flex', flexDirection: 'column', justifyContent: 'space-between',
        boxShadow: `0 ${32 * sc}px ${90 * sc}px rgba(0,0,0,0.6)`,
      },
    }, L3);
    const dipHdr = el('div', { style: { display: 'flex', justifyContent: 'space-between', alignItems: 'center' } }, dipCard);
    el('div', { style: { fontSize: `${28 * sc}px`, fontWeight: '900', color: '#fff1f2' } }, dipHdr, '毛利率季度波动追踪 · Q3 异常回落');
    el('div', {
      style: {
        padding: `${6 * sc}px ${16 * sc}px`, borderRadius: `${8 * sc}px`,
        background: 'rgba(244,63,94,0.2)', border: '1px solid #fb7185',
        color: '#fda4af', fontFamily: '"JetBrains Mono", monospace', fontSize: `${18 * sc}px`, fontWeight: '800',
      },
    }, dipHdr, 'ALERT · -6.4pp');

    const chartSvg = el('svg:svg', { viewBox: '0 0 1000 380', style: { width: '100%', height: LAND ? '56%' : '48%', overflow: 'visible' } }, dipCard);
    const defs = el('svg:defs', {}, chartSvg);
    const lg = el('svg:linearGradient', { id: 'mGrad', x1: '0', y1: '0', x2: '0', y2: '1' }, defs);
    el('svg:stop', { offset: '0%', 'stop-color': '#38bdf8', 'stop-opacity': '0.35' }, lg);
    el('svg:stop', { offset: '100%', 'stop-color': '#38bdf8', 'stop-opacity': '0' }, lg);

    // 基准网格线
    [28, 32, 36].forEach(v => {
      const y = 330 - ((v - 26) / 13) * 280;
      el('svg:line', { x1: '70', y1: y, x2: '940', y2: y, stroke: 'rgba(148,163,184,0.16)', 'stroke-dasharray': '6 6' }, chartSvg);
      el('svg:text', { x: '52', y: y + 6, fill: '#64748b', 'font-size': '18', 'font-family': 'JetBrains Mono', 'text-anchor': 'end' }, chartSvg, `${v}%`);
    });
    const mPts = rows.map((r, i) => [120 + i * 260, 330 - ((r.margin_pct - 26) / 13) * 280]);
    const polyStr = mPts.map(p => p.join(',')).join(' ');
    const areaStr = `${mPts[0][0]},340 ${polyStr} ${mPts[3][0]},340`;
    const mArea = el('svg:polygon', { points: areaStr, fill: 'url(#mGrad)', opacity: '0' }, chartSvg);
    const mLine = el('svg:polyline', {
      points: polyStr, fill: 'none', stroke: '#38bdf8', 'stroke-width': '6',
      'stroke-linecap': 'round', 'stroke-linejoin': 'round', 'stroke-dasharray': '1200', 'stroke-dashoffset': '1200',
    }, chartSvg);
    const dipRing = el('svg:circle', { cx: mPts[2][0], cy: mPts[2][1], r: '24', fill: 'none', stroke: '#f43f5e', 'stroke-width': '4', opacity: '0' }, chartSvg);
    const dotEls = mPts.map((pt, i) => {
      const isDip = i === 2;
      const g = el('svg:g', { opacity: '0' }, chartSvg);
      el('svg:circle', { cx: pt[0], cy: pt[1], r: isDip ? '12' : '8', fill: isDip ? '#f43f5e' : '#38bdf8', stroke: '#0f172a', 'stroke-width': '3' }, g);
      el('svg:text', { x: pt[0], y: pt[1] + (isDip ? 42 : -22), fill: isDip ? '#fda4af' : '#e2e8f0', 'font-size': isDip ? '28' : '22', 'font-weight': '800', 'font-family': 'JetBrains Mono', 'text-anchor': 'middle' }, g, `${rows[i].margin_pct}%`);
      el('svg:text', { x: pt[0], y: '368', fill: '#94a3b8', 'font-size': '20', 'font-weight': '700', 'font-family': 'JetBrains Mono', 'text-anchor': 'middle' }, g, rows[i].quarter);
      return g;
    });

    const alertBox = el('div', {
      style: {
        display: 'flex', flexDirection: LAND ? 'row' : 'column', alignItems: LAND ? 'center' : 'flex-start',
        justifyContent: 'space-between', gap: `${14 * sc}px`, padding: `${20 * sc}px ${26 * sc}px`,
        borderRadius: `${16 * sc}px`, background: 'rgba(244,63,94,0.14)', border: '1px solid rgba(251,113,133,0.55)',
      },
    }, dipCard);
    el('div', { style: { fontSize: `${(LAND ? 24 : 23) * sc}px`, fontWeight: '800', color: '#ffe4e6' } }, alertBox, 'Q3 毛利跌至 29.4% · 归因：多云调度引擎算力与交付成本偏高');
    el('div', { style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${18 * sc}px`, color: '#6ee7b7', fontWeight: '700' } }, alertBox, 'Q4 已修复至 36.5% ✓');

    // ================= 场景 4：下季度三阶行动路线卡 =================
    const L4 = mkLayer();
    const roadGrid = el('div', {
      style: {
        display: 'grid', gridTemplateColumns: LAND ? 'repeat(3, 1fr)' : '1fr', gap: `${22 * sc}px`,
      },
    }, L4);
    const roadItems = [
      { no: '01', title: '降本增效', desc: '压缩多云算力冗余与现场交付开销，毛利率稳固 ≥ 37%', badge: '成本 -5%', col: '#f59e0b' },
      { no: '02', title: '闭环收尾', desc: '企业智算套件从 94% 推进至 100% 全量上线并验收', badge: 'Q1 W2 结项', col: '#2dd4bf' },
      { no: '03', title: '守住留存', desc: '高风险工单 24 小时闭环，确保客户留存 ≥ 96%', badge: '交付 ≥ 96%', col: '#38bdf8' },
    ];
    const roadEls = roadItems.map(it => {
      const c = el('div', {
        style: {
          position: 'relative', borderRadius: `${20 * sc}px`, padding: `${30 * sc}px ${26 * sc}px`,
          background: 'linear-gradient(180deg, rgba(20,30,54,0.92), rgba(11,17,32,0.88))',
          border: `1px solid ${it.col}55`, boxShadow: `0 ${26 * sc}px ${70 * sc}px rgba(0,0,0,0.5)`,
          display: 'flex', flexDirection: 'column', justifyContent: 'space-between', minHeight: `${(LAND ? 360 : 210) * sc}px`,
          overflow: 'hidden',
        },
      }, roadGrid);
      el('div', { style: { position: 'absolute', top: '0', left: '0', right: '0', height: `${5 * sc}px`, background: it.col } }, c);
      const top = el('div', { style: { display: 'flex', justifyContent: 'space-between', alignItems: 'center' } }, c);
      el('div', { style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${44 * sc}px`, fontWeight: '800', color: it.col } }, top, it.no);
      el('div', { style: { padding: `${5 * sc}px ${12 * sc}px`, borderRadius: '999px', background: `${it.col}22`, color: it.col, fontFamily: '"JetBrains Mono", monospace', fontSize: `${15 * sc}px`, fontWeight: '700' } }, top, it.badge);
      el('div', { style: { fontSize: `${30 * sc}px`, fontWeight: '900', color: '#f8fafc', marginTop: `${14 * sc}px` } }, c, it.title);
      el('div', { style: { fontSize: `${20 * sc}px`, color: '#cbd5e1', lineHeight: '1.55', marginTop: `${10 * sc}px` } }, c, it.desc);
      return c;
    });

    // 底部广播级玻璃字幕与署名
    const subWrap = el('div', {
      style: {
        position: 'absolute', left: `${padX}px`, right: `${padX}px`, bottom: `${(LAND ? 34 : 74) * sc}px`,
        display: 'flex', justifyContent: 'center', zIndex: '40', pointerEvents: 'none',
      },
    });
    const subPill = el('div', {
      style: {
        padding: `${11 * sc}px ${26 * sc}px`, borderRadius: `${12 * sc}px`,
        background: 'rgba(7,11,20,0.84)', border: '1px solid rgba(148,163,184,0.22)',
        backdropFilter: 'blur(12px)', fontSize: `${(LAND ? 30 : 34) * sc}px`, fontWeight: '700',
        color: '#f8fafc', textAlign: 'center', maxWidth: '92%', boxShadow: `0 ${12 * sc}px ${32 * sc}px rgba(0,0,0,0.45)`,
      },
    }, subWrap);
    el('div', {
      style: {
        position: 'absolute', right: `${26 * sc}px`, bottom: `${12 * sc}px`, zIndex: '35',
        fontSize: `${14 * sc}px`, color: 'rgba(148,163,184,0.6)',
      },
    }, STAGE, credits(A));

    return { A, sc, glow, cam, stepBadge, L1, L2, L3, L4, heroNum, kpiVals, kpiCards, barEls, projEls, mArea, mLine, dipRing, dotEls, roadEls, subPill, totalRev, avgMargin, q4Ret, q4Del };
  },

  draw(ctx, t, s) {
    const { sc, glow, cam, stepBadge, L1, L2, L3, L4, heroNum, kpiVals, kpiCards, barEls, projEls, mArea, mLine, dipRing, dotEls, roadEls, subPill, totalRev, avgMargin, q4Ret, q4Del } = s;

    // 连续背景光斑漂移
    glow.style.transform = `translate3d(${Math.sin(t * 0.45) * 60 * sc}px, ${Math.cos(t * 0.35) * 36 * sc}px, 0)`;

    // 3D 连续相机调度（全片无静止帧）
    const camState = keyAt([
      [0.0,  { sc: 1.07, rx: 5.5, ry: -3.5, tx: 0, ty: 10 }],
      [3.4,  { sc: 1.00, rx: 0.8, ry: 0.5,  tx: 0, ty: 0 }],
      [4.2,  { sc: 1.02, rx: 2.2, ry: 2.5,  tx: -8, ty: 0 }],
      [7.2,  { sc: 1.00, rx: 0.0, ry: -1.0, tx: 4, ty: 0 }],
      [8.2,  { sc: 1.09, rx: 3.5, ry: -2.2, tx: 0, ty: -10 }],
      [11.0, { sc: 1.05, rx: 1.2, ry: 1.5,  tx: 0, ty: -4 }],
      [12.0, { sc: 1.00, rx: 2.5, ry: -1.5, tx: 0, ty: 4 }],
      [15.0, { sc: 1.04, rx: 0.0, ry: 1.2,  tx: 0, ty: 0 }],
    ], t);
    cam.style.transform = `translate3d(${camState.tx * sc}px, ${camState.ty * sc}px, 0) scale(${camState.sc}) rotateX(${camState.rx}deg) rotateY(${camState.ry}deg)`;

    // 4 幕平滑交叠转场（opacity + slide + subtle blur）
    const vis = (a, b, c, d) => {
      const i = eOutCubic(inv(a, b, t));
      const o = 1 - smooth(c, d, t);
      return i * o;
    };
    const v1 = vis(0.0, 0.55, 3.4, 4.0);
    const v2 = vis(3.5, 4.15, 7.2, 7.8);
    const v3 = vis(7.3, 7.95, 11.1, 11.7);
    const v4 = eOutCubic(inv(11.3, 12.0, t));

    const applyLayer = (el_, v, enterOff, exitOff) => {
      el_.style.opacity = v.toFixed(3);
      el_.style.pointerEvents = v > 0.05 ? 'auto' : 'none';
      const shift = (1 - v) * (t < enterOff ? 48 : -38) * sc;
      el_.style.transform = `translate3d(${shift}px, 0, 0)`;
    };
    applyLayer(L1, v1, 2.0, 3.8);
    applyLayer(L2, v2, 5.5, 7.5);
    applyLayer(L3, v3, 9.5, 11.4);
    L4.style.opacity = v4.toFixed(3);
    L4.style.transform = `translate3d(0, ${(1 - v4) * 34 * sc}px, 0)`;

    const act = t < 3.7 ? 0 : t < 7.5 ? 1 : t < 11.4 ? 2 : 3;
    const stepNames = ['01 / 04 · KPI 总览', '02 / 04 · 季度与项目', '03 / 04 · 毛利预警', '04 / 04 · 下季路线'];
    stepBadge.textContent = stepNames[act];

    // 场景 1 数值滚入
    const p1 = eOutCubic(inv(0.1, 1.8, t));
    heroNum.textContent = `¥${Math.round(totalRev * 100 * p1).toLocaleString()}万`;
    kpiVals[0].textContent = `${(avgMargin * p1).toFixed(1)}%`;
    kpiVals[1].textContent = `${(q4Ret * p1).toFixed(1)}%`;
    kpiVals[2].textContent = `${(q4Del * p1).toFixed(1)}%`;
    kpiCards.forEach((c, i) => {
      const cp = eOutCubic(inv(0.2 + i * 0.16, 0.9 + i * 0.16, t));
      c.style.transform = `translate3d(${(1 - cp) * 40 * sc}px, 0, 0)`;
      c.style.opacity = cp.toFixed(3);
    });

    // 场景 2 柱状图与进度条推进
    barEls.forEach(({ fill, num, r }, i) => {
      const bp = eOutCubic(inv(3.75 + i * 0.18, 4.9 + i * 0.18, t));
      fill.style.height = `${(r.revenue_m / 36) * 82 * bp}%`;
      num.textContent = (r.revenue_m * bp).toFixed(1);
    });
    projEls.forEach(({ bar, pct, r }, i) => {
      const pp = eOutCubic(inv(3.9 + i * 0.2, 5.1 + i * 0.2, t));
      bar.style.width = `${r.progress_pct * pp}%`;
      pct.textContent = `${r.risk} · ${Math.round(r.progress_pct * pp)}%`;
    });

    // 场景 3 毛利折线绘制与 Q3 脉冲
    const p3 = eOutCubic(inv(7.6, 9.4, t));
    mLine.setAttribute('stroke-dashoffset', String(Math.round(1200 * (1 - p3))));
    mArea.setAttribute('opacity', (p3 * 0.9).toFixed(3));
    dotEls.forEach((g, i) => {
      const dp = clamp(inv(7.8 + i * 0.32, 8.3 + i * 0.32, t));
      g.setAttribute('opacity', dp.toFixed(3));
    });
    const pulse = 1 + 0.35 * Math.sin(t * 7);
    dipRing.setAttribute('r', (22 * pulse).toFixed(1));
    dipRing.setAttribute('opacity', (clamp(inv(8.6, 9.1, t)) * (0.45 + 0.35 * Math.cos(t * 7))).toFixed(3));

    // 场景 4 行动卡逐一弹簧入场
    roadEls.forEach((c, i) => {
      const rp = eOutBack(inv(11.45 + i * 0.22, 12.35 + i * 0.22, t), 1.25);
      c.style.transform = `translate3d(0, ${(1 - rp) * 44 * sc}px, 0) scale(${lerp(0.95, 1, clamp(rp))})`;
      c.style.opacity = clamp(inv(11.45 + i * 0.22, 11.9 + i * 0.22, t)).toFixed(3);
    });

    // 字幕更新
    const cue = cueAt(s.A, t);
    subPill.style.opacity = cue ? '1' : '0';
    if (cue) subPill.textContent = cue.text;
  },
});
