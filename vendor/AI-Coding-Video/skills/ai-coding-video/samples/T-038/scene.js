// T-038 新闻更正与持续事件追踪（5 镜高密度版）：
// 镜1 (0-2.6s) 深空突发快讯（旅行者一号 SVG 飞船发回乱码数据包）→ 镜2 (2.6-5.2s) v1 初报档案与遥测乱码波形 → 镜3 (5.2-7.6s) 红色 UPDATED 重击盖章 + 3 节点官方时间轴 → 镜4 (7.6-12.0s) FDS 3% 损坏芯片重映射动画 + 三行新旧事实 Diff 表 → 镜5 (12.0-15.0s) 新闻更正透明审计卡
scene({
  id: 'T-038',
  name: '新闻更正与持续事件追踪',
  dur: 15,
  still: 9.8,
  dom: true,
  fonts: ['Noto Sans SC', 'Noto Serif SC', 'JetBrains Mono'],

  async init() {
    const sc = SHORT / 1080;
    const A = await loadAssets();
    const data = JSON.parse(await loadText('voyager_updates.json'));
    const vo = A.items.find(it => it.kind === '旁白') || {};
    const voAt = Number(vo.at || 0.35);
    const voLines = (vo.lines || []).map(l => ({ t0: voAt + l.t0, t1: voAt + l.t1, text: l.text }));

    STAGE.innerHTML = '';
    STAGE.style.background = '#f4f1ea';
    STAGE.style.fontFamily = '"Noto Sans SC", sans-serif';
    STAGE.style.color = '#0f172a';
    STAGE.style.overflow = 'hidden';

    const padX = (LAND ? 52 : 32) * sc;

    // 报刊顶部通栏
    const mast = el('div', {
      style: {
        position: 'absolute', left: `${padX}px`, right: `${padX}px`, top: `${(LAND ? 22 : 40) * sc}px`,
        paddingBottom: `${10 * sc}px`, borderBottom: `${3 * sc}px solid #0f172a`,
        display: 'flex', justifyContent: 'space-between', alignItems: 'flex-end', zIndex: '30',
      },
    });
    const mLeft = el('div', {}, mast);
    const mSub = el('div', { style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${12 * sc}px`, fontWeight: '900', color: '#dc2626', letterSpacing: '0.1em' } }, mLeft, 'SHOT 01 · BREAKING TELEMETRY ALERT');
    el('div', { style: { fontFamily: '"Noto Serif SC", serif', fontSize: `${(LAND ? 28 : 24) * sc}px`, fontWeight: '900', marginTop: `${2 * sc}px` } }, mLeft, data.event);
    el('div', { style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${12 * sc}px`, color: '#475569', fontWeight: '800' } }, mast, 'VERIFIED: NASA JPL');

    const stage = el('div', {
      style: {
        position: 'absolute', left: `${padX}px`, right: `${padX}px`,
        top: `${(LAND ? 104 : 150) * sc}px`, bottom: `${(LAND ? 120 : 196) * sc}px`,
        overflow: 'hidden',
      },
    });

    // ==================== 镜 1 (0-2.6s)：深空突发快讯 + 旅行者一号 SVG 信号图 ====================
    const s1 = el('div', {
      style: {
        position: 'absolute', inset: '0', borderRadius: `${18 * sc}px`,
        background: 'radial-gradient(circle at 72% 45%, #1e293b 0%, #090e1a 70%)', color: '#f8fafc',
        padding: `${(LAND ? 28 : 20) * sc}px`, display: 'flex', flexDirection: 'column', justifyContent: 'space-between',
      },
    }, stage);
    const s1Top = el('div', { style: { display: 'flex', justifyContent: 'space-between', alignItems: 'center' } }, s1);
    el('div', { style: { padding: `${5 * sc}px ${12 * sc}px`, borderRadius: `${6 * sc}px`, background: '#dc2626', color: '#fff', fontFamily: '"JetBrains Mono", monospace', fontSize: `${13 * sc}px`, fontWeight: '900' } }, s1Top, '2023-11-14 · v1.0 初报');
    el('div', { style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${13 * sc}px`, color: '#fda4af' } }, s1Top, 'DISTANCE: 24.4 BILLION KM · LIGHT-TIME 22.5H');

    const spSvg = el('svg:svg', { viewBox: '0 0 960 300', style: { width: '100%', flex: '1', minHeight: '0' } }, s1);
    // 地球深空网接收站（左）
    el('svg:circle', { cx: '110', cy: '150', r: '46', fill: '#1d4ed8', stroke: '#60a5fa', 'stroke-width': '3' }, spSvg);
    el('svg:text', { x: '110', y: '156', fill: '#fff', 'font-size': '17', 'font-weight': '900', 'text-anchor': 'middle' }, spSvg, 'EARTH DSN');
    // 旅行者一号高增益天线简图（右）
    const voyG = el('svg:g', { transform: 'translate(810,150)' }, spSvg);
    el('svg:ellipse', { cx: '0', cy: '0', rx: '22', ry: '52', fill: '#e2e8f0', stroke: '#94a3b8', 'stroke-width': '3' }, voyG);
    el('svg:line', { x1: '0', y1: '0', x2: '-42', y2: '0', stroke: '#fbbf24', 'stroke-width': '4' }, voyG);
    el('svg:line', { x1: '18', y1: '-26', x2: '82', y2: '-68', stroke: '#cbd5e1', 'stroke-width': '2.5' }, voyG);
    el('svg:text', { x: '0', y: '82', fill: '#fde68a', 'font-size': '15', 'font-weight': '800', 'font-family': 'JetBrains Mono', 'text-anchor': 'middle' }, voyG, 'VOYAGER 1');
    // 传输中的乱码二进制包
    const pktTexts = Array.from({ length: 5 }, (_, i) => el('svg:text', {
      x: String(220 + i * 115), y: '146', fill: '#fb7185', 'font-size': '18',
      'font-family': 'JetBrains Mono', 'font-weight': '900', 'text-anchor': 'middle',
    }, spSvg, i % 2 === 0 ? '01011011' : 'ERR#FDS'));
    el('svg:line', { x1: '175', y1: '166', x2: '750', y2: '166', stroke: 'rgba(244,63,94,0.55)', 'stroke-width': '2', 'stroke-dasharray': '8 8' }, spSvg);
    el('div', { style: { fontSize: `${(LAND ? 26 : 21) * sc}px`, fontWeight: '900' } }, s1, '突发：46 岁旅行者一号回传重复二进制乱码，科学遥测中断');

    // ==================== 镜 2 & 镜 3 (2.6-7.6s)：v1 初报卡 + 红色重击印章 + 3 节点时间轴 ====================
    const s23 = el('div', {
      style: {
        position: 'absolute', inset: '0', display: 'flex', flexDirection: 'column',
        justifyContent: 'space-between', gap: `${16 * sc}px`, opacity: '0',
      },
    }, stage);
    const v1Card = el('div', {
      style: {
        position: 'relative', flex: '1', borderRadius: `${16 * sc}px`, background: '#ffffff',
        border: '1.5px solid #cbd5e1', padding: `${(LAND ? 24 : 18) * sc}px`,
        boxShadow: `0 ${14 * sc}px ${40 * sc}px rgba(15,23,42,0.09)`,
        display: 'flex', flexDirection: 'column', justifyContent: 'space-between', overflow: 'hidden',
      },
    }, s23);
    const v1Row = el('div', { style: { display: 'flex', justifyContent: 'space-between', alignItems: 'center' } }, v1Card);
    el('div', { style: { padding: `${4 * sc}px ${12 * sc}px`, borderRadius: `${6 * sc}px`, background: '#0f172a', color: '#fff', fontFamily: '"JetBrains Mono", monospace', fontSize: `${13 * sc}px`, fontWeight: '800' } }, v1Row, 'v1.0 初报档案 · 2023-11-14');
    const v1St = el('div', { style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${13 * sc}px`, fontWeight: '900', color: '#dc2626' } }, v1Row, 'STATUS: UNREADABLE');
    const v1H = el('div', { style: { fontFamily: '"Noto Serif SC", serif', fontSize: `${(LAND ? 30 : 24) * sc}px`, fontWeight: '900', color: '#0f172a' } }, v1Card, data.v1_initial.headline);
    el('div', { style: { fontSize: `${16 * sc}px`, color: '#475569' } }, v1Card, `初报研判：${data.v1_initial.status}；${data.v1_initial.risk}。`);
    const wSvg = el('svg:svg', { viewBox: '0 0 800 72', style: { width: '100%', height: `${64 * sc}px`, background: '#0f172a', borderRadius: `${10 * sc}px` } }, v1Card);
    const wPath = el('svg:path', { d: 'M 0 36 L 800 36', fill: 'none', stroke: '#f43f5e', 'stroke-width': '3' }, wSvg);
    const stamp = el('div', {
      style: {
        position: 'absolute', right: `${28 * sc}px`, top: `${48 * sc}px`,
        padding: `${10 * sc}px ${20 * sc}px`, borderRadius: `${8 * sc}px`,
        border: `${4 * sc}px solid #dc2626`, color: '#dc2626', background: 'rgba(255,255,255,0.94)',
        fontFamily: '"JetBrains Mono", monospace', fontSize: `${(LAND ? 24 : 20) * sc}px`, fontWeight: '900',
        transform: 'rotate(-10deg) scale(2.2)', opacity: '0',
      },
    }, v1Card, 'UPDATED · 官方已更正');

    // 底部 3 节点官方进展时间轴（镜 3 5.2s 滑入）
    const tlStrip = el('div', {
      style: {
        display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: `${12 * sc}px`, opacity: '0',
      },
    }, s23);
    [
      { d: '2023-11-14', t: '初报：遥测乱码', c: '#f43f5e' },
      { d: '2024-04-20', t: '更正：定位 3% 芯片并恢复工程遥测', c: '#f59e0b' },
      { d: '2024-06-13', t: '终报：四台科学仪器全部恢复回传', c: '#10b981' },
    ].forEach(nd => {
      const b = el('div', { style: { padding: `${12 * sc}px ${14 * sc}px`, borderRadius: `${12 * sc}px`, background: '#0f172a', color: '#fff', borderTop: `4px solid ${nd.c}` } }, tlStrip);
      el('div', { style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${13 * sc}px`, fontWeight: '900', color: nd.c } }, b, nd.d);
      el('div', { style: { fontSize: `${15 * sc}px`, fontWeight: '800', marginTop: `${4 * sc}px` } }, b, nd.t);
    });

    // ==================== 镜 4 (7.6-12.0s)：FDS 芯片 3% 重映射示意 + 三行事实 Diff 表 ====================
    const s4 = el('div', {
      style: {
        position: 'absolute', inset: '0', display: 'grid',
        gridTemplateColumns: LAND ? '0.86fr 1.14fr' : '1fr', gridTemplateRows: LAND ? '1fr' : '0.85fr 1.15fr',
        gap: `${18 * sc}px`, opacity: '0',
      },
    }, stage);
    // 左：FDS 内存芯片阵 SVG（红色 3% 损坏区 -> 动态箭头重映射到绿色可用单元）
    const chipCard = el('div', {
      style: {
        borderRadius: `${16 * sc}px`, background: '#0f172a', color: '#f8fafc', padding: `${(LAND ? 22 : 16) * sc}px`,
        display: 'flex', flexDirection: 'column', justifyContent: 'space-between',
      },
    }, s4);
    el('div', { style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${12 * sc}px`, color: '#38bdf8', fontWeight: '800' } }, chipCard, 'NASA JPL ROOT CAUSE · FDS 内存重映射');
    const chipSvg = el('svg:svg', { viewBox: '0 0 360 220', style: { width: '100%', flex: '1', minHeight: '0' } }, chipCard);
    const chipCells = [];
    for (let r = 0; r < 4; r++) {
      for (let c = 0; c < 8; c++) {
        const idx = r * 8 + c;
        const bad = idx === 9; // 1/32 ≈ 3% 损坏芯片
        const target = idx === 21 || idx === 22;
        const rect = el('svg:rect', {
          x: String(22 + c * 40), y: String(18 + r * 44), width: '32', height: '32', rx: '6',
          fill: bad ? '#dc2626' : '#1e293b', stroke: bad ? '#fca5a5' : '#334155', 'stroke-width': '1.5',
        }, chipSvg);
        chipCells.push({ rect, bad, target });
      }
    }
    const remapArc = el('svg:path', { d: 'M 78 78 Q 160 155 238 122', fill: 'none', stroke: '#34d399', 'stroke-width': '4', 'stroke-dasharray': '220', 'stroke-dashoffset': '220', 'stroke-linecap': 'round' }, chipSvg);
    el('div', { style: { fontSize: `${13 * sc}px`, color: '#cbd5e1' } }, chipCard, '红格为损坏 3% 存储区，JPL 拆分代码重映射至绿色健康扇区');

    // 右：三行新旧事实 Diff 表
    const diffPanel = el('div', {
      style: {
        borderRadius: `${16 * sc}px`, background: '#ffffff', border: '1.5px solid #cbd5e1',
        padding: `${(LAND ? 22 : 16) * sc}px`, display: 'flex', flexDirection: 'column', justifyContent: 'space-between',
      },
    }, s4);
    el('div', { style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${13 * sc}px`, color: '#059669', fontWeight: '900' } }, diffPanel, 'SOURCE-TO-SOURCE FACT DIFF · 新旧口径逐项核对');
    const dRows = data.v2_correction.diff_rows.map(r => {
      const box = el('div', { style: { padding: `${11 * sc}px ${14 * sc}px`, borderRadius: `${10 * sc}px`, background: '#f8fafc', border: '1px solid #e2e8f0' } }, diffPanel);
      el('div', { style: { fontSize: `${12 * sc}px`, fontWeight: '900', color: '#2563eb', fontFamily: '"JetBrains Mono", monospace' } }, box, r.field);
      const ln = el('div', { style: { display: 'flex', gap: `${10 * sc}px`, alignItems: 'center', marginTop: `${4 * sc}px`, fontSize: `${(LAND ? 16 : 15) * sc}px`, flexWrap: 'wrap' } }, box);
      el('span', { style: { color: '#dc2626', textDecoration: 'line-through', fontWeight: '700' } }, ln, r.old);
      el('span', { style: { color: '#d97706', fontWeight: '900' } }, ln, '→');
      el('span', { style: { color: '#059669', fontWeight: '900' } }, ln, r.new);
      return box;
    });

    // ==================== 镜 5 (12.0-15.0s)：新闻更正透明审计卡 ====================
    const s5 = el('div', {
      style: {
        position: 'absolute', inset: '0', borderRadius: `${18 * sc}px`,
        background: '#0f172a', color: '#f8fafc', padding: `${(LAND ? 30 : 20) * sc}px`,
        display: 'flex', flexDirection: 'column', justifyContent: 'space-between', opacity: '0', zIndex: '18',
      },
    }, stage);
    el('div', { style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${14 * sc}px`, color: '#34d399', fontWeight: '800' } }, s5, 'EDITORIAL TRANSPARENCY · 负责任的更正与改片留痕');
    const aGrid = el('div', { style: { display: 'grid', gridTemplateColumns: LAND ? 'repeat(3, 1fr)' : '1fr', gap: `${14 * sc}px` } }, s5);
    [
      ['① 保留初报快照', '不静默删改旧闻，清楚标注 2023-11-14 v1 初报口径与时间'],
      ['② 绑定官方来源', '依据 NASA JPL 2024-04-20 与 06-13 两轮官方通稿更新事实'],
      ['③ 留存改片日志', '同步替换镜 2 状态卡与结论总结，全链路变更可核验复查'],
    ].forEach(([h, d]) => {
      const c = el('div', { style: { padding: `${16 * sc}px`, borderRadius: `${12 * sc}px`, background: 'rgba(30,41,59,0.85)', border: '1px solid rgba(52,211,153,0.35)' } }, aGrid);
      el('div', { style: { fontSize: `${19 * sc}px`, fontWeight: '900', color: '#6ee7b7' } }, c, h);
      el('div', { style: { fontSize: `${14 * sc}px`, color: '#cbd5e1', marginTop: `${6 * sc}px`, lineHeight: '1.5' } }, c, d);
    });
    el('div', { style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${13 * sc}px`, color: '#94a3b8' } }, s5, 'REF: jpl.nasa.gov/news/nasas-voyager-1-resumes-sending-engineering-updates-to-earth/');

    // 底部字幕
    const capBar = el('div', {
      style: {
        position: 'absolute', left: `${padX}px`, right: `${padX}px`, bottom: `${(LAND ? 22 : 48) * sc}px`,
        padding: `${13 * sc}px ${22 * sc}px`, borderRadius: `${14 * sc}px`,
        background: '#0f172a', color: '#f8fafc',
        fontSize: `${(LAND ? 25 : 26) * sc}px`, fontWeight: '800', textAlign: 'center', zIndex: '30',
      },
    });

    this.ctx = { mSub, s1, pktTexts, s23, v1St, v1H, wPath, stamp, tlStrip, s4, chipCells, remapArc, dRows, s5, capBar, voLines };
  },

  async draw(ctx, t) {
    const s = this.ctx;
    const labels = ['SHOT 01 · BREAKING v1.0', 'SHOT 02 · INITIAL ARCHIVE', 'SHOT 03 · OFFICIAL UPDATE STAMP', 'SHOT 04 · FDS REMAP & FACT DIFF', 'SHOT 05 · CORRECTION AUDIT TRAIL'];
    const bi = t < 2.6 ? 0 : t < 5.2 ? 1 : t < 7.6 ? 2 : t < 12.0 ? 3 : 4;
    s.mSub.textContent = labels[bi];

    const p2 = eInOutCubic(clamp((t - 2.4) / 0.4, 0, 1));
    const p4 = eInOutCubic(clamp((t - 7.4) / 0.45, 0, 1));
    const p5 = eInOutCubic(clamp((t - 11.8) / 0.45, 0, 1));

    s.s1.style.opacity = String(1 - p2);
    s.s1.style.transform = `scale(${(1.0 + t * 0.015).toFixed(4)})`;
    s.s23.style.opacity = String(p2 * (1 - p4));
    s.s4.style.opacity = String(p4 * (1 - p5));
    s.s4.style.transform = `scale(${(0.98 + p4 * 0.02 + Math.max(0, t - 7.6) * 0.006).toFixed(4)})`;
    s.s5.style.opacity = String(p5);
    s.s5.style.transform = `scale(${(0.96 + p5 * 0.04 + Math.max(0, t - 12.0) * 0.008).toFixed(4)})`;

    // 镜 1 数据包左移动画
    if (t < 2.9) {
      s.pktTexts.forEach((pt, i) => {
        const x = 740 - ((t * 210 + i * 115) % 560);
        pt.setAttribute('x', x.toFixed(1));
      });
    }

    // 镜 2 & 3 波形 + 红色盖章 + 时间轴
    if (p2 > 0.01 && p4 < 0.99) {
      const upd = t >= 5.2;
      let d = '';
      for (let x = 0; x <= 800; x += 16) {
        const y = upd ? 36 + Math.sin(x * 0.04 - t * 7) * 20 : 36 + (Math.sin(x * 0.35 + t * 18) > 0 ? 22 : -22);
        d += (x === 0 ? `M ${x} ${y.toFixed(1)}` : ` L ${x} ${y.toFixed(1)}`);
      }
      s.wPath.setAttribute('d', d);
      s.wPath.setAttribute('stroke', upd ? '#34d399' : '#f43f5e');

      const sp = eOutCubic(clamp((t - 5.15) / 0.35, 0, 1));
      s.stamp.style.opacity = String(sp);
      s.stamp.style.transform = `rotate(-10deg) scale(${(2.1 - sp * 1.1).toFixed(3)})`;
      s.v1H.style.textDecoration = sp > 0.4 ? 'line-through' : 'none';
      s.v1H.style.opacity = String(1 - sp * 0.4);
      s.v1St.textContent = sp > 0.4 ? 'SUPERSEDED BY v2.0' : 'STATUS: UNREADABLE';
      s.tlStrip.style.opacity = String(eOutCubic(clamp((t - 5.4) / 0.5, 0, 1)));
    }

    // 镜 4 芯片重映射 + Diff 逐行亮起
    if (p4 > 0.01 && p5 < 0.99) {
      const rp = eOutCubic(clamp((t - 8.0) / 1.1, 0, 1));
      s.remapArc.setAttribute('stroke-dashoffset', ((1 - rp) * 220).toFixed(1));
      s.chipCells.forEach(c => {
        if (c.target) {
          c.rect.setAttribute('fill', rp > 0.55 ? '#10b981' : '#1e293b');
          c.rect.setAttribute('stroke', rp > 0.55 ? '#6ee7b7' : '#334155');
        }
      });
      s.dRows.forEach((row, i) => {
        const dp = eOutCubic(clamp((t - (8.1 + i * 0.85)) / 0.45, 0, 1));
        row.style.opacity = String(dp);
        row.style.transform = `translateX(${((1 - dp) * 18).toFixed(1)}px)`;
      });
    }

    const cur = s.voLines.find(l => t >= l.t0 - 0.1 && t <= l.t1 + 0.3) || s.voLines[s.voLines.length - 1];
    s.capBar.textContent = cur ? cur.text : '';
  },
});
