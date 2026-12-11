// T-036 个性化年度报告批量生成（5 镜高密度版）：
// 镜1 (0-2.4s) 1→N 批量参数管线总览 → 镜2 (2.4-6.2s) USER-A 林微热力图 + 10 月峰值微距放大与环形覆率 → 镜3 (6.2-7.4s) JSON 参数热替换闪切 → 镜4 (7.4-11.8s) USER-B 陈默热力图 + 24 小时深夜柱图 + 徽章解锁 → 镜5 (11.8-15.0s) 双人年报同屏对照墙与隐私边界
scene({
  id: 'T-036',
  name: '个性化年度报告批量生成',
  dur: 15,
  still: 13.4,
  dom: true,
  fonts: ['Noto Sans SC', 'JetBrains Mono'],

  async init() {
    const sc = SHORT / 1080;
    const A = await loadAssets();
    const data = JSON.parse(await loadText('users_annual.json'));
    const vo = A.items.find(it => it.kind === '旁白') || {};
    const voAt = Number(vo.at || 0.4);
    const voLines = (vo.lines || []).map(l => ({ t0: voAt + l.t0, t1: voAt + l.t1, text: l.text }));

    STAGE.innerHTML = '';
    STAGE.style.background = '#070b15';
    STAGE.style.fontFamily = '"Noto Sans SC", sans-serif';
    STAGE.style.color = '#f8fafc';
    STAGE.style.overflow = 'hidden';

    const bgGlow = el('div', { style: { position: 'absolute', inset: '0', pointerEvents: 'none' } });
    const padX = (LAND ? 52 : 32) * sc;

    // 顶栏（常驻 5 镜进度 + 用户切换状态）
    const topBar = el('div', {
      style: {
        position: 'absolute', left: `${padX}px`, right: `${padX}px`, top: `${(LAND ? 24 : 42) * sc}px`,
        display: 'flex', flexDirection: LAND ? 'row' : 'column',
        justifyContent: 'space-between', alignItems: LAND ? 'center' : 'flex-start',
        gap: `${8 * sc}px`, zIndex: '30',
      },
    });
    const tl = el('div', { style: { display: 'flex', alignItems: 'center', gap: `${10 * sc}px` } }, topBar);
    const shotPill = el('div', {
      style: {
        padding: `${5 * sc}px ${12 * sc}px`, borderRadius: `${7 * sc}px`,
        background: '#f97316', color: '#090e1a', fontFamily: '"JetBrains Mono", monospace',
        fontSize: `${13 * sc}px`, fontWeight: '900',
      },
    }, tl, 'SHOT 01 · PIPELINE');
    el('div', { style: { fontSize: `${(LAND ? 23 : 22) * sc}px`, fontWeight: '900' } }, tl, '个性化年度报告批量生成');

    const stepStrip = el('div', { style: { display: 'flex', gap: `${6 * sc}px` } }, topBar);
    const beatNames = ['模板管线', 'USER-A', '参数热换', 'USER-B', '双人对照'];
    const beatEls = beatNames.map(n => el('div', {
      style: {
        padding: `${4 * sc}px ${10 * sc}px`, borderRadius: '999px',
        background: 'rgba(15,23,42,0.8)', border: '1px solid rgba(148,163,184,0.28)',
        fontSize: `${12 * sc}px`, fontWeight: '800', color: '#94a3b8',
      },
    }, stepStrip, n));

    // 主舞台容器
    const stage = el('div', {
      style: {
        position: 'absolute', left: `${padX}px`, right: `${padX}px`,
        top: `${(LAND ? 88 : 148) * sc}px`, bottom: `${(LAND ? 122 : 198) * sc}px`,
        perspective: '1400px', overflow: 'hidden',
      },
    });

    // ==================== 镜 1 (0-2.4s)：1 套模板 → N 份年报批量管线总览 ====================
    const s1 = el('div', {
      style: {
        position: 'absolute', inset: '0', borderRadius: `${22 * sc}px`,
        background: 'linear-gradient(155deg, rgba(16,25,46,0.96), rgba(8,12,24,0.98))',
        border: '1.5px solid rgba(56,189,248,0.4)', padding: `${(LAND ? 32 : 22) * sc}px`,
        display: 'flex', flexDirection: 'column', justifyContent: 'space-between',
      },
    }, stage);
    el('div', { style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${14 * sc}px`, color: '#38bdf8', fontWeight: '800' } }, s1, 'PARAMETRIC BATCH ENGINE · 1 TEMPLATE → N PERSONALIZED VIDEOS');
    const pipeSvg = el('svg:svg', { viewBox: '0 0 960 360', style: { width: '100%', flex: '1', minHeight: '0' } }, s1);
    // 左：单一代码模板框
    el('svg:rect', { x: '24', y: '86', width: '270', height: '188', rx: '16', fill: 'rgba(30,41,59,0.92)', stroke: '#38bdf8', 'stroke-width': '2.5' }, pipeSvg);
    el('svg:text', { x: '159', y: '124', fill: '#7dd3fc', 'font-size': '15', 'font-weight': '800', 'font-family': 'JetBrains Mono', 'text-anchor': 'middle' }, pipeSvg, 'annual-wrap-v2.1');
    el('svg:text', { x: '159', y: '160', fill: '#ffffff', 'font-size': '22', 'font-weight': '900', 'text-anchor': 'middle' }, pipeSvg, '1 套代码视频模板');
    el('svg:text', { x: '159', y: '196', fill: '#cbd5e1', 'font-size': '14', 'text-anchor': 'middle' }, pipeSvg, '52×7 热力图 · 指标卡 · 徽章规则');
    el('svg:text', { x: '159', y: '234', fill: '#34d399', 'font-size': '13', 'font-family': 'JetBrains Mono', 'font-weight': '800', 'text-anchor': 'middle' }, pipeSvg, 'input: users_annual.json');
    // 连线到右侧 3 个用户节点
    const pipePaths = [
      { d: 'M 294 148 C 390 148, 430 68, 540 68', col: '#f97316' },
      { d: 'M 294 180 C 390 180, 430 180, 540 180', col: '#10b981' },
      { d: 'M 294 212 C 390 212, 430 292, 540 292', col: '#a78bfa' },
    ].map(o => el('svg:path', {
      d: o.d, fill: 'none', stroke: o.col, 'stroke-width': '4.5', 'stroke-dasharray': '360', 'stroke-dashoffset': '360', 'stroke-linecap': 'round',
    }, pipeSvg));
    const nodes = [
      { y: 24, col: '#f97316', tag: 'USER-A · 林微（晨光读者）', sub: '312 天 · 48 本 · 深读领航者' },
      { y: 136, col: '#10b981', tag: 'USER-B · 陈默（代码夜行者）', sub: '286 天 · 1,420 次提交 · 全栈马拉松' },
      { y: 248, col: '#a78bfa', tag: 'USER-N · 批量队列自动扩展', sub: '匿名脱敏渲染 · 隐私明文不落库' },
    ];
    const nodeGs = nodes.map(nd => {
      const g = el('svg:g', { opacity: '0' }, pipeSvg);
      el('svg:rect', { x: '540', y: String(nd.y), width: '396', height: '88', rx: '14', fill: 'rgba(15,23,42,0.9)', stroke: nd.col, 'stroke-width': '2' }, g);
      el('svg:text', { x: '566', y: String(nd.y + 36), fill: '#ffffff', 'font-size': '19', 'font-weight': '900' }, g, nd.tag);
      el('svg:text', { x: '566', y: String(nd.y + 66), fill: '#cbd5e1', 'font-size': '14', 'font-family': 'JetBrains Mono' }, g, nd.sub);
      return g;
    });
    el('div', { style: { fontSize: `${15 * sc}px`, color: '#94a3b8', display: 'flex', justifyContent: 'space-between' } }, s1, '🔒 全程采用脱敏数据渲染，严守隐私合规边界');

    // ==================== 镜 2 & 镜 4：单人深度年报视图（含热力图 + 峰值微距放大镜 + 副图表） ====================
    const sProfile = el('div', {
      style: {
        position: 'absolute', inset: '0', borderRadius: `${22 * sc}px`,
        background: 'linear-gradient(155deg, rgba(19,27,46,0.96), rgba(8,12,24,0.98))',
        border: '1.5px solid rgba(249,115,22,0.5)', padding: `${(LAND ? 26 : 20) * sc}px`,
        display: 'flex', flexDirection: 'column', justifyContent: 'space-between', opacity: '0',
      },
    }, stage);
    const pHead = el('div', { style: { display: 'flex', flexDirection: LAND ? 'row' : 'column', justifyContent: 'space-between', alignItems: LAND ? 'center' : 'flex-start', gap: `${10 * sc}px` } }, sProfile);
    const pIdBox = el('div', {}, pHead);
    const pTag = el('div', { style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${13 * sc}px`, fontWeight: '800', color: '#fb923c' } }, pIdBox, '');
    const pName = el('div', { style: { fontSize: `${(LAND ? 36 : 30) * sc}px`, fontWeight: '900', marginTop: `${2 * sc}px` } }, pIdBox, '');
    const pBadge = el('div', {
      style: { padding: `${10 * sc}px ${18 * sc}px`, borderRadius: `${12 * sc}px`, border: '1.5px solid #f97316', background: 'rgba(249,115,22,0.16)' },
    }, pHead);
    const pBadgeT = el('div', { style: { fontSize: `${20 * sc}px`, fontWeight: '900', color: '#fde68a' } }, pBadge, '');
    const pBadgeR = el('div', { style: { fontSize: `${12 * sc}px`, color: '#cbd5e1', marginTop: `${2 * sc}px` } }, pBadge, '');

    // 中间双栏：左 3 张 KPI + 52×7 热力图（带动态推镜高亮框）；右 专属深度洞察副图（A：覆率环+10月峰值；B：24h 时段分布柱图）
    const pMid = el('div', {
      style: {
        display: 'grid', gridTemplateColumns: LAND ? '1.35fr 0.65fr' : '1fr',
        gap: `${18 * sc}px`, flex: '1', margin: `${12 * sc}px 0`, minHeight: '0',
      },
    }, sProfile);

    const pLeft = el('div', { style: { display: 'flex', flexDirection: 'column', justifyContent: 'space-between', gap: `${12 * sc}px` } }, pMid);
    const kpiRow = el('div', { style: { display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: `${12 * sc}px` } }, pLeft);
    function mkK() {
      const b = el('div', { style: { padding: `${12 * sc}px ${14 * sc}px`, borderRadius: `${12 * sc}px`, background: 'rgba(15,23,42,0.78)', border: '1px solid rgba(148,163,184,0.2)' } }, kpiRow);
      const l = el('div', { style: { fontSize: `${12 * sc}px`, color: '#94a3b8', fontWeight: '700' } }, b, '');
      const v = el('div', { style: { fontSize: `${(LAND ? 28 : 23) * sc}px`, fontWeight: '900', fontFamily: '"JetBrains Mono", monospace', marginTop: `${4 * sc}px` } }, b, '');
      const sub = el('div', { style: { fontSize: `${11 * sc}px`, color: '#cbd5e1', marginTop: `${2 * sc}px` } }, b, '');
      return { l, v, sub };
    }
    const k1 = mkK(), k2 = mkK(), k3 = mkK();

    const hmBox = el('div', {
      style: {
        position: 'relative', padding: `${14 * sc}px ${16 * sc}px`, borderRadius: `${14 * sc}px`,
        background: 'rgba(7,11,22,0.84)', border: '1px solid rgba(148,163,184,0.2)', overflow: 'hidden', flex: '1',
        display: 'flex', flexDirection: 'column', justifyContent: 'center',
      },
    }, pLeft);
    const hmHead = el('div', { style: { display: 'flex', justifyContent: 'space-between', marginBottom: `${8 * sc}px`, fontSize: `${12 * sc}px`, fontFamily: '"JetBrains Mono", monospace' } }, hmBox);
    el('span', { style: { color: '#94a3b8', fontWeight: '700' } }, hmHead, '52W × 7D ACTIVITY MATRIX');
    const hmPeak = el('span', { style: { color: '#fbbf24', fontWeight: '800' } }, hmHead, '');
    const hmSvg = el('svg:svg', { viewBox: '0 0 832 118', style: { width: '100%', height: 'auto', transformOrigin: '80% 50%' } }, hmBox);
    const cells = [];
    for (let w = 0; w < 52; w++) {
      for (let d = 0; d < 7; d++) {
        cells.push({ rect: el('svg:rect', { x: String(w * 16 + 1), y: String(d * 16 + 2), width: '13', height: '13', rx: '3', fill: 'rgba(30,41,59,0.5)' }, hmSvg), w, idx: w * 7 + d });
      }
    }
    const peakBoxSvg = el('svg:rect', { x: '620', y: '0', width: '98', height: '116', rx: '8', fill: 'none', stroke: '#fde047', 'stroke-width': '3', 'stroke-dasharray': '6 4', opacity: '0' }, hmSvg);

    // 右侧深度副图盒（A：圆形日历覆盖率 85% 环；B：24h 夜间提交分布柱图）
    const pRight = el('div', {
      style: {
        padding: `${16 * sc}px`, borderRadius: `${14 * sc}px`,
        background: 'rgba(12,19,36,0.88)', border: '1px solid rgba(148,163,184,0.22)',
        display: 'flex', flexDirection: 'column', justifyContent: 'space-between',
      },
    }, pMid);
    const rTitle = el('div', { style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${12 * sc}px`, fontWeight: '800', color: '#fbbf24' } }, pRight, 'DEEP INSIGHT · 峰值剖析');
    const subSvg = el('svg:svg', { viewBox: '0 0 280 210', style: { width: '100%', flex: '1', minHeight: '0' } }, pRight);
    // Ring chart for User A
    const ringG = el('svg:g', {}, subSvg);
    el('svg:circle', { cx: '140', cy: '102', r: '68', fill: 'none', stroke: 'rgba(51,65,85,0.65)', 'stroke-width': '16' }, ringG);
    const ringArc = el('svg:circle', { cx: '140', cy: '102', r: '68', fill: 'none', stroke: '#f97316', 'stroke-width': '16', 'stroke-linecap': 'round', 'stroke-dasharray': '427', 'stroke-dashoffset': '427', transform: 'rotate(-90 140 102)' }, ringG);
    el('svg:text', { x: '140', y: '98', fill: '#ffffff', 'font-size': '30', 'font-weight': '900', 'font-family': 'JetBrains Mono', 'text-anchor': 'middle' }, ringG, '85.5%');
    el('svg:text', { x: '140', y: '124', fill: '#fdba74', 'font-size': '13', 'font-weight': '700', 'text-anchor': 'middle' }, ringG, '全年日历覆盖率');
    el('svg:text', { x: '140', y: '196', fill: '#cbd5e1', 'font-size': '13', 'text-anchor': 'middle' }, ringG, '10 月峰值：7 册 · 连续 31 天');

    // 24h bar chart for User B
    const barsG = el('svg:g', { opacity: '0' }, subSvg);
    const hrs = [18, 10, 6, 12, 26, 42, 34, 48, 65, 92, 118, 86];
    const hrRects = hrs.map((hv, i) => el('svg:rect', {
      x: String(16 + i * 21), y: String(168 - hv), width: '14', height: String(hv), rx: '4',
      fill: i >= 9 ? '#38bdf8' : '#10b981',
    }, barsG));
    el('svg:text', { x: '140', y: '192', fill: '#7dd3fc', 'font-size': '13', 'font-weight': '800', 'font-family': 'JetBrains Mono', 'text-anchor': 'middle' }, barsG, '夜间峰值 22:00–01:00 (+46 天连击)');
    const rFoot = el('div', { style: { fontSize: `${12 * sc}px`, color: '#94a3b8' } }, pRight, '同一模板组件按用户 JSON 动态切换视觉与图表');

    // ==================== 镜 3 (6.2-7.4s)：参数热替换闪切卡片 ====================
    const sSwap = el('div', {
      style: {
        position: 'absolute', inset: '0', borderRadius: `${22 * sc}px`,
        background: 'linear-gradient(135deg, #111827, #0b1324)', border: '2px solid #38bdf8',
        display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center',
        gap: `${14 * sc}px`, padding: `${28 * sc}px`, opacity: '0', zIndex: '12',
      },
    }, stage);
    el('div', { style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${15 * sc}px`, fontWeight: '900', color: '#38bdf8', letterSpacing: '0.12em' } }, sSwap, 'HOT-SWAPPING JSON PAYLOAD · 模板零改代码');
    const diffCode = el('div', {
      style: {
        width: LAND ? '72%' : '96%', padding: `${20 * sc}px ${26 * sc}px`, borderRadius: `${14 * sc}px`,
        background: '#050811', border: '1px solid #334155', fontFamily: '"JetBrains Mono", monospace',
        fontSize: `${(LAND ? 20 : 16) * sc}px`, lineHeight: '1.85',
      },
    }, sSwap);
    el('div', { style: { color: '#fda4af' } }, diffCode, '- "alias": "林微 · 晨光读者", "accent": "#f97316", "books": 48');
    el('div', { style: { color: '#6ee7b7', fontWeight: '800' } }, diffCode, '+ "alias": "陈默 · 代码夜行者", "accent": "#10b981", "commits": 1420');

    // ==================== 镜 5 (11.8-15.0s)：双人年报同屏对比墙 + 隐私合规落版 ====================
    const sDual = el('div', {
      style: {
        position: 'absolute', inset: '0', display: 'grid',
        gridTemplateColumns: LAND ? '1fr 1fr' : '1fr', gridTemplateRows: LAND ? '1fr auto' : '1fr 1fr auto',
        gap: `${18 * sc}px`, opacity: '0', zIndex: '14',
      },
    }, stage);
    data.profiles.forEach((pf, idx) => {
      const col = pf.theme.accent;
      const c = el('div', {
        style: {
          borderRadius: `${20 * sc}px`, background: 'linear-gradient(155deg, rgba(19,27,46,0.96), rgba(8,12,24,0.98))',
          border: `2px solid ${col}99`, padding: `${(LAND ? 24 : 16) * sc}px`,
          display: 'flex', flexDirection: 'column', justifyContent: 'space-between',
        },
      }, sDual);
      el('div', { style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${13 * sc}px`, fontWeight: '900', color: col } }, c, `OUTPUT #0${idx + 1} · ${pf.id} · RENDERED ✓`);
      el('div', { style: { fontSize: `${(LAND ? 30 : 24) * sc}px`, fontWeight: '900', marginTop: `${4 * sc}px` } }, c, pf.alias);
      const row = el('div', { style: { display: 'flex', gap: `${16 * sc}px`, margin: `${10 * sc}px 0` } }, c);
      el('div', { style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${22 * sc}px`, fontWeight: '900', color: pf.theme.accent2 } }, row, `${pf.active_days} 天`);
      el('div', { style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${22 * sc}px`, fontWeight: '900', color: '#fff' } }, row, pf.primary_metric.value);
      el('div', {
        style: { padding: `${8 * sc}px ${14 * sc}px`, borderRadius: `${10 * sc}px`, background: `${col}22`, border: `1px solid ${col}`, fontSize: `${15 * sc}px`, fontWeight: '800', color: '#fde68a' },
      }, c, `★ 徽章：${pf.badge} · 峰值 ${pf.peak_month}`);
    });
    const privBanner = el('div', {
      style: {
        gridColumn: LAND ? 'span 2' : 'span 1', padding: `${12 * sc}px ${20 * sc}px`, borderRadius: `${12 * sc}px`,
        background: 'rgba(15,23,42,0.9)', border: '1px solid rgba(56,189,248,0.35)',
        display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: `${14 * sc}px`, color: '#bae6fd', fontWeight: '700',
      },
    }, sDual);
    el('span', {}, privBanner, '✓ 1 套代码模板批量产出 2 份完全差异化成片');
    el('span', { style: { fontFamily: '"JetBrains Mono", monospace', color: '#94a3b8' } }, privBanner, '🔒 脱敏渲染 · 隐私不落库');

    // 底部字幕条
    const capBar = el('div', {
      style: {
        position: 'absolute', left: `${padX}px`, right: `${padX}px`, bottom: `${(LAND ? 22 : 48) * sc}px`,
        padding: `${13 * sc}px ${22 * sc}px`, borderRadius: `${14 * sc}px`,
        background: 'rgba(9,14,28,0.92)', border: '1px solid rgba(148,163,184,0.28)',
        fontSize: `${(LAND ? 25 : 26) * sc}px`, fontWeight: '800', textAlign: 'center', color: '#f8fafc', zIndex: '30',
      },
    });

    this.ctx = {
      data, bgGlow, shotPill, beatEls, s1, pipePaths, nodeGs,
      sProfile, pTag, pName, pBadge, pBadgeT, pBadgeR, k1, k2, k3, hmPeak, hmSvg, cells, peakBoxSvg,
      rTitle, ringG, ringArc, barsG, hrRects, sSwap, sDual, capBar, voLines,
    };
  },

  async draw(ctx, t) {
    const s = this.ctx;
    // 5 镜精确时间划分：
    // 0.0-2.4s : 镜1 批量管线总览
    // 2.4-6.2s : 镜2 USER-A 深度剖析 + 4.3s 峰值区推镜
    // 6.2-7.4s : 镜3 JSON 参数热替换闪切
    // 7.4-11.8s: 镜4 USER-B 深度剖析 + 夜间时段分布
    // 11.8-15s : 镜5 双人并排对照墙
    const beat = t < 2.4 ? 0 : t < 6.2 ? 1 : t < 7.4 ? 2 : t < 11.8 ? 3 : 4;
    const pillTxt = ['SHOT 01 · 1→N 管线', 'SHOT 02 · USER-A 林微', 'SHOT 03 · JSON 热换', 'SHOT 04 · USER-B 陈默', 'SHOT 05 · 双人对照'];
    const pillCol = ['#38bdf8', '#f97316', '#38bdf8', '#10b981', '#a78bfa'];
    s.shotPill.textContent = pillTxt[beat];
    s.shotPill.style.background = pillCol[beat];
    s.beatEls.forEach((b, i) => {
      b.style.background = i === beat ? pillCol[i] : 'rgba(15,23,42,0.8)';
      b.style.color = i === beat ? '#090e1a' : '#94a3b8';
    });

    s.bgGlow.style.background = beat === 1
      ? 'radial-gradient(circle at 20% 20%, rgba(249,115,22,0.28), transparent 55%)'
      : beat === 3
        ? 'radial-gradient(circle at 80% 20%, rgba(16,185,129,0.28), transparent 55%)'
        : 'radial-gradient(circle at 50% 20%, rgba(56,189,248,0.22), transparent 60%)';

    const pToProf = eInOutCubic(clamp((t - 2.2) / 0.4, 0, 1));
    const pSwapIn = eInOutCubic(clamp((t - 6.05) / 0.3, 0, 1)) * (1 - eInOutCubic(clamp((t - 7.15) / 0.3, 0, 1)));
    const pDualIn = eInOutCubic(clamp((t - 11.65) / 0.45, 0, 1));

    s.s1.style.opacity = String(1 - pToProf);
    s.s1.style.transform = `scale(${(1.0 + t * 0.015).toFixed(4)})`;
    s.sProfile.style.opacity = String(pToProf * (1 - pSwapIn) * (1 - pDualIn));
    s.sSwap.style.opacity = String(pSwapIn);
    s.sSwap.style.transform = `scale(${(0.94 + pSwapIn * 0.06).toFixed(3)})`;
    s.sDual.style.opacity = String(pDualIn);
    s.sDual.style.transform = `scale(${(0.96 + pDualIn * 0.04 + Math.max(0, t - 11.8) * 0.008).toFixed(4)})`;

    // 镜 1 管线动画
    if (t < 2.7) {
      const lp = eOutCubic(clamp((t - 0.3) / 1.1, 0, 1));
      s.pipePaths.forEach(pt => pt.setAttribute('stroke-dashoffset', ((1 - lp) * 360).toFixed(1)));
      s.nodeGs.forEach((g, i) => g.setAttribute('opacity', String(eOutCubic(clamp((t - (0.7 + i * 0.35)) / 0.45, 0, 1)))));
    }

    // 镜 2 / 镜 4 个人深度年报
    if (pToProf > 0.01 && pDualIn < 0.99) {
      const isB = t >= 6.8;
      const pf = s.data.profiles[isB ? 1 : 0];
      const lt = isB ? Math.max(0, t - 7.3) : Math.max(0, t - 2.4);
      s.sProfile.style.borderColor = `${pf.theme.accent}88`;
      s.sProfile.style.transform = `rotateY(${(Math.sin(t * 0.7) * 2.4).toFixed(2)}deg) scale(${(1.0 + 0.015 * Math.sin(t * 0.6)).toFixed(4)})`;
      s.pTag.textContent = `${pf.id} · SAME TEMPLATE RENDERING`;
      s.pTag.style.color = pf.theme.accent;
      s.pName.textContent = pf.alias;
      s.pBadge.style.borderColor = pf.theme.accent;
      s.pBadge.style.background = `${pf.theme.accent}24`;
      s.pBadgeT.textContent = `★ ${pf.badge}`;
      s.pBadgeR.textContent = pf.badge_rule;

      const cp = eOutCubic(clamp(lt / 1.0, 0, 1));
      s.k1.l.textContent = '全年活跃天数'; s.k1.v.textContent = `${Math.round(pf.active_days * cp)} 天`; s.k1.v.style.color = pf.theme.accent2; s.k1.sub.textContent = `覆率 ${Math.round(pf.active_days / 3.65)}%`;
      s.k2.l.textContent = pf.primary_metric.label; s.k2.v.textContent = pf.primary_metric.value; s.k2.v.style.color = '#fff'; s.k2.sub.textContent = pf.primary_metric.sub;
      s.k3.l.textContent = pf.secondary_metric.label; s.k3.v.textContent = pf.secondary_metric.value; s.k3.v.style.color = pf.theme.accent; s.k3.sub.textContent = pf.secondary_metric.sub;
      s.hmPeak.textContent = `峰值：${pf.peak_month}`;

      const wave = clamp(lt / 1.4, 0, 1) * 56;
      const pal = isB
        ? ['rgba(30,41,59,0.55)', '#064e3b', '#047857', '#10b981', '#38bdf8']
        : ['rgba(30,41,59,0.55)', '#431407', '#9a3412', '#f97316', '#fbbf24'];
      for (const c of s.cells) {
        c.rect.setAttribute('fill', c.w <= wave ? pal[pf.weekly_heatmap[c.idx] || 0] : 'rgba(30,41,59,0.3)');
      }

      // 局部微距推镜高亮峰值周
      const zm = eInOutCubic(clamp((lt - 1.5) / 0.8, 0, 1));
      s.hmSvg.style.transform = `scale(${(1.0 + zm * 0.24).toFixed(3)})`;
      s.peakBoxSvg.setAttribute('x', isB ? '690' : '615');
      s.peakBoxSvg.setAttribute('opacity', String(zm));

      // 右侧副图切换
      s.ringG.setAttribute('opacity', isB ? '0' : '1');
      s.barsG.setAttribute('opacity', isB ? '1' : '0');
      s.rTitle.textContent = isB ? 'DEEP INSIGHT · 24H 提交分布' : 'DEEP INSIGHT · 年度覆率与峰值';
      if (!isB) {
        const rp = eOutCubic(clamp((lt - 0.5) / 1.2, 0, 1));
        s.ringArc.setAttribute('stroke-dashoffset', (427 * (1 - 0.855 * rp)).toFixed(1));
      } else {
        const bp = eOutCubic(clamp((lt - 0.4) / 1.0, 0, 1));
        const hrs = [18, 10, 6, 12, 26, 42, 34, 48, 65, 92, 118, 86];
        s.hrRects.forEach((r, i) => {
          const h = hrs[i] * bp;
          r.setAttribute('y', (168 - h).toFixed(1));
          r.setAttribute('height', h.toFixed(1));
        });
      }
    }

    const cur = s.voLines.find(l => t >= l.t0 - 0.1 && t <= l.t1 + 0.3) || s.voLines[s.voLines.length - 1];
    s.capBar.textContent = cur ? cur.text : '';
  },
});
