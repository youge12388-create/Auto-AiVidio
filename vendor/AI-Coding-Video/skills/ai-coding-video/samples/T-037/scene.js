// T-037 研究报告与制度文档转视频（5 镜高密度版）：
// 镜1 (0-2.5s) 全幅三维文档扫描建立 → 镜2 (2.5-5.6s) p.1 §1.1 关键结论微距 1.7× 推镜与荧光划词 → 镜3 (5.6-8.8s) 3D 翻页至 p.2 表 3-1 + 阶段拦截柱图联动 → 镜4 (8.8-12.2s) 原文 v1.0(-28%)→v1.1(-34%) 修订同步特写 → 镜5 (12.2-15.0s) 结构化三点简报与局限边界卡
scene({
  id: 'T-037',
  name: '研究报告与制度文档转视频',
  dur: 15,
  still: 10.6,
  dom: true,
  fonts: ['Noto Sans SC', 'Noto Serif SC', 'JetBrains Mono'],

  async init() {
    const sc = SHORT / 1080;
    const A = await loadAssets();
    const [metaTxt] = await Promise.all([
      loadText('report_meta.json'),
      loadImage('report_p1.jpg'),
      loadImage('report_p2.jpg'),
    ]);
    const meta = JSON.parse(metaTxt);
    const vo = A.items.find(it => it.kind === '旁白') || {};
    const voAt = Number(vo.at || 0.35);
    const voLines = (vo.lines || []).map(l => ({ t0: voAt + l.t0, t1: voAt + l.t1, text: l.text }));

    STAGE.innerHTML = '';
    STAGE.style.background = 'radial-gradient(circle at 22% 18%, #1d2a44 0%, #0d1322 56%, #060912 100%)';
    STAGE.style.fontFamily = '"Noto Sans SC", sans-serif';
    STAGE.style.color = '#f8fafc';
    STAGE.style.overflow = 'hidden';

    const padX = (LAND ? 52 : 32) * sc;

    // 顶栏
    const topBar = el('div', {
      style: {
        position: 'absolute', left: `${padX}px`, right: `${padX}px`, top: `${(LAND ? 24 : 42) * sc}px`,
        display: 'flex', flexDirection: LAND ? 'row' : 'column',
        justifyContent: 'space-between', alignItems: LAND ? 'center' : 'flex-start',
        gap: `${8 * sc}px`, zIndex: '30',
      },
    });
    const tl = el('div', { style: { display: 'flex', alignItems: 'center', gap: `${10 * sc}px` } }, topBar);
    const pgBadge = el('div', {
      style: {
        padding: `${5 * sc}px ${12 * sc}px`, borderRadius: `${7 * sc}px`,
        background: '#2563eb', color: '#fff', fontFamily: '"JetBrains Mono", monospace',
        fontSize: `${13 * sc}px`, fontWeight: '900',
      },
    }, tl, 'SHOT 01 · DOC SCAN');
    el('div', { style: { fontSize: `${(LAND ? 22 : 20) * sc}px`, fontWeight: '900' } }, tl, meta.title);
    const verBadge = el('div', {
      style: {
        padding: `${5 * sc}px ${12 * sc}px`, borderRadius: '999px',
        background: 'rgba(15,23,42,0.88)', border: '1px solid rgba(148,163,184,0.35)',
        fontFamily: '"JetBrains Mono", monospace', fontSize: `${12 * sc}px`, fontWeight: '800', color: '#cbd5e1',
      },
    }, topBar, 'ORB-2026-012 · v1.0');

    // 主舞台容器
    const stage = el('div', {
      style: {
        position: 'absolute', left: `${padX}px`, right: `${padX}px`,
        top: `${(LAND ? 88 : 148) * sc}px`, bottom: `${(LAND ? 122 : 198) * sc}px`,
        overflow: 'hidden',
      },
    });

    // 左侧/上方文档 3D 视窗（开场 100% 全幅扫描 -> 2.5s 平滑收束至左侧 54% / 上方 54% 并微距推镜至高亮区域）
    const docStage = el('div', {
      style: {
        position: 'absolute', left: '0', top: '0', width: '100%', height: '100%',
        borderRadius: `${20 * sc}px`, overflow: 'hidden',
        background: 'linear-gradient(145deg, #162238, #0a101e)',
        border: '1.5px solid rgba(148,163,184,0.28)', perspective: '1400px',
        display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: '10',
      },
    }, stage);

    const paper = el('div', {
      style: {
        position: 'relative', height: '92%', aspectRatio: '3 / 4',
        borderRadius: `${8 * sc}px`, overflow: 'hidden',
        boxShadow: `0 ${26 * sc}px ${66 * sc}px rgba(0,0,0,0.68)`, background: '#fffdf9',
        transformOrigin: '50% 42%',
      },
    }, docStage);
    const imgP1 = el('img', { src: asset('report_p1.jpg'), style: { position: 'absolute', inset: '0', width: '100%', height: '100%', objectFit: 'cover' } }, paper);
    const imgP2 = el('img', { src: asset('report_p2.jpg'), style: { position: 'absolute', inset: '0', width: '100%', height: '100%', objectFit: 'cover', opacity: '0' } }, paper);

    // 扫描激光线（镜 1 专属）
    const scanBeam = el('div', {
      style: {
        position: 'absolute', left: '0', right: '0', top: '0%', height: '6px',
        background: 'linear-gradient(90deg, transparent, #38bdf8, #ffffff, #38bdf8, transparent)',
        boxShadow: '0 0 22px #38bdf8', opacity: '0.9',
      },
    }, paper);

    function makeHL(b, bg, bd) {
      return el('div', {
        style: {
          position: 'absolute', left: `${b.x * 100}%`, top: `${b.y * 100}%`,
          width: `${b.w * 100}%`, height: `${b.h * 100}%`,
          background: bg, border: `3px solid ${bd}`, borderRadius: '6px',
          boxShadow: `0 0 26px ${bd}88`, transformOrigin: 'left center', transform: 'scaleX(0)', opacity: '0',
        },
      }, paper);
    }
    const hlP1 = makeHL(meta.boxes.p1_key, 'rgba(250,204,21,0.28)', '#f59e0b');
    const hlP2 = makeHL(meta.boxes.p2_row, 'rgba(16,185,129,0.28)', '#10b981');

    // 右/下 动态信息解读面板（随镜 2/3/4/5 切换 4 套完全不同的高密度卡片！）
    const side = el('div', {
      style: {
        position: 'absolute', right: '0', bottom: '0',
        top: LAND ? '0' : 'auto', left: LAND ? 'auto' : '0',
        width: LAND ? '44%' : '100%', height: LAND ? '100%' : '44%',
        borderRadius: `${20 * sc}px`,
        background: 'linear-gradient(160deg, rgba(16,25,46,0.96), rgba(8,12,24,0.98))',
        border: '1.5px solid rgba(56,189,248,0.34)', padding: `${(LAND ? 24 : 16) * sc}px`,
        overflow: 'hidden', opacity: '0',
      },
    }, stage);

    // 面板 2 (2.5-5.6s)：p.1 §1.1 核心结论摘录 + 关键数字卡片
    const pan2 = el('div', { style: { position: 'absolute', inset: `${(LAND ? 24 : 16) * sc}px`, display: 'flex', flexDirection: 'column', justifyContent: 'space-between' } }, side);
    el('div', { style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${13 * sc}px`, color: '#fbbf24', fontWeight: '800' } }, pan2, 'CITATION · P.1 §1.1 关键结论摘录');
    el('div', { style: { fontFamily: '"Noto Serif SC", serif', fontSize: `${(LAND ? 26 : 21) * sc}px`, fontWeight: '900', lineHeight: '1.42', color: '#fff' } }, pan2, '“自动化 Diff 门禁 + 5% 灰度基线，显著压缩线上回滚与恢复耗时。”');
    const p2Stats = el('div', { style: { display: 'grid', gridTemplateColumns: '1fr 1fr', gap: `${12 * sc}px` } }, pan2);
    [['42 团队', '12 个月流水线基线'], ['11 分钟', '中位故障恢复 MTTR (-62%)']].forEach(([v, k]) => {
      const b = el('div', { style: { padding: `${12 * sc}px`, borderRadius: `${12 * sc}px`, background: 'rgba(30,41,59,0.8)', border: '1px solid rgba(148,163,184,0.22)' } }, p2Stats);
      el('div', { style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${(LAND ? 26 : 22) * sc}px`, fontWeight: '900', color: '#38bdf8' } }, b, v);
      el('div', { style: { fontSize: `${12 * sc}px`, color: '#cbd5e1', marginTop: `${3 * sc}px` } }, b, k);
    });

    // 面板 3 (5.6-8.8s)：p.2 §3.2 缺陷拦截占比动态柱图
    const pan3 = el('div', { style: { position: 'absolute', inset: `${(LAND ? 24 : 16) * sc}px`, display: 'flex', flexDirection: 'column', justifyContent: 'space-between', opacity: '0' } }, side);
    el('div', { style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${13 * sc}px`, color: '#38bdf8', fontWeight: '800' } }, pan3, 'EVIDENCE · P.2 表 3-1 与 §3.2 拦截漏斗');
    el('div', { style: { fontSize: `${(LAND ? 24 : 20) * sc}px`, fontWeight: '900' } }, pan3, '95% 风险在全量发布前已被自动拦截');
    const bList = el('div', { style: { display: 'flex', flexDirection: 'column', gap: `${12 * sc}px` } }, pan3);
    const barFills = [
      { n: '提交前静态门禁', pct: 74, col: '#38bdf8' },
      { n: '5% 灰度观测窗', pct: 21, col: '#10b981' },
      { n: '全量后告警兜底', pct: 5, col: '#f59e0b' },
    ].map(item => {
      const r = el('div', {}, bList);
      const rh = el('div', { style: { display: 'flex', justifyContent: 'space-between', fontSize: `${14 * sc}px`, fontWeight: '700', marginBottom: `${5 * sc}px` } }, r);
      el('span', {}, rh, item.n);
      el('span', { style: { fontFamily: '"JetBrains Mono", monospace', color: item.col } }, rh, `${item.pct}%`);
      const tr = el('div', { style: { height: `${14 * sc}px`, borderRadius: '999px', background: '#1e293b', overflow: 'hidden' } }, r);
      const fl = el('div', { style: { width: '0%', height: '100%', background: item.col, borderRadius: '999px' } }, tr);
      return { fl, pct: item.pct };
    });
    el('div', { style: { fontSize: `${13 * sc}px`, color: '#94a3b8' } }, pan3, '数据来源：ORB-2026-012 第 2 页表 3-1');

    // 面板 4 (8.8-12.2s)：v1.0 → v1.1 原文修订自动同步大卡
    const pan4 = el('div', { style: { position: 'absolute', inset: `${(LAND ? 24 : 16) * sc}px`, display: 'flex', flexDirection: 'column', justifyContent: 'center', gap: `${16 * sc}px`, opacity: '0' } }, side);
    el('div', { style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${13 * sc}px`, color: '#fbbf24', fontWeight: '800' } }, pan4, 'LIVE REVISION SYNC · 原文修订联动');
    const revOld = el('div', {
      style: { padding: `${14 * sc}px ${18 * sc}px`, borderRadius: `${12 * sc}px`, background: 'rgba(244,63,94,0.16)', border: '1.5px solid #f43f5e' },
    }, pan4);
    el('div', { style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${12 * sc}px`, color: '#fda4af', fontWeight: '800' } }, revOld, 'v1.0 初稿（剔除大促窗口）');
    el('div', { style: { fontSize: `${(LAND ? 28 : 22) * sc}px`, fontWeight: '900', textDecoration: 'line-through', color: '#fecdd3', marginTop: `${4 * sc}px` } }, revOld, '回滚率下降 -28.0%');
    const revNew = el('div', {
      style: { padding: `${16 * sc}px ${18 * sc}px`, borderRadius: `${12 * sc}px`, background: 'rgba(16,185,129,0.2)', border: '2px solid #10b981' },
    }, pan4);
    el('div', { style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${12 * sc}px`, color: '#6ee7b7', fontWeight: '800' } }, revNew, 'v1.1 复核（补全 12 个月全量口径）');
    el('div', { style: { fontSize: `${(LAND ? 32 : 25) * sc}px`, fontWeight: '900', color: '#ecfdf5', marginTop: `${4 * sc}px` } }, revNew, '回滚率下降 -34.0% ✓');

    // ==================== 镜 5 (12.2-15.0s)：全屏三点简报 + 适用边界收尾 ====================
    const endWall = el('div', {
      style: {
        position: 'absolute', inset: '0', borderRadius: `${20 * sc}px`,
        background: 'linear-gradient(155deg, rgba(14,22,42,0.98), rgba(7,11,22,0.99))',
        border: '1.5px solid rgba(56,189,248,0.45)', padding: `${(LAND ? 30 : 20) * sc}px`,
        display: 'flex', flexDirection: 'column', justifyContent: 'space-between', opacity: '0', zIndex: '20',
      },
    }, stage);
    el('div', { style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${14 * sc}px`, color: '#38bdf8', fontWeight: '800' } }, endWall, 'EXECUTIVE BRIEFING · 文档转视频核心摘要与边界');
    const sumGrid = el('div', { style: { display: 'grid', gridTemplateColumns: LAND ? 'repeat(3, 1fr)' : '1fr', gap: `${14 * sc}px`, margin: `${10 * sc}px 0` } }, endWall);
    [
      ['01 逐页可溯源', '高亮框直接绑定文档真实页码与坐标，杜绝脱离原文臆造'],
      ['02 修订即同步', '表 3-1 数值从 -28% 修订为 -34% 后，标注与结论一键刷新'],
      ['03 明确局限边界', '标注样本口径与高合规双签前提，保障汇报严谨可信'],
    ].forEach(([h, d]) => {
      const c = el('div', { style: { padding: `${16 * sc}px`, borderRadius: `${14 * sc}px`, background: 'rgba(30,41,59,0.75)', border: '1px solid rgba(148,163,184,0.24)' } }, sumGrid);
      el('div', { style: { fontSize: `${20 * sc}px`, fontWeight: '900', color: '#fde047' } }, c, h);
      el('div', { style: { fontSize: `${14 * sc}px`, color: '#cbd5e1', marginTop: `${6 * sc}px`, lineHeight: '1.5' } }, c, d);
    });
    el('div', {
      style: { padding: `${12 * sc}px ${16 * sc}px`, borderRadius: `${10 * sc}px`, background: 'rgba(15,23,42,0.8)', border: '1px dashed rgba(148,163,184,0.4)', fontSize: `${13 * sc}px`, color: '#94a3b8' },
    }, endWall, '⚠ 适用边界：ORB-2026-012 基于 2026 基准测试口径统计，不构成具体企业 SLA 承诺；金融/医疗核心变更须叠加人工双签。');

    // 底部字幕
    const capBar = el('div', {
      style: {
        position: 'absolute', left: `${padX}px`, right: `${padX}px`, bottom: `${(LAND ? 22 : 48) * sc}px`,
        padding: `${13 * sc}px ${22 * sc}px`, borderRadius: `${14 * sc}px`,
        background: 'rgba(9,14,28,0.92)', border: '1px solid rgba(148,163,184,0.28)',
        fontSize: `${(LAND ? 25 : 26) * sc}px`, fontWeight: '800', textAlign: 'center', color: '#f8fafc', zIndex: '30',
      },
    });

    this.ctx = { pgBadge, verBadge, docStage, side, paper, imgP1, imgP2, scanBeam, hlP1, hlP2, pan2, pan3, pan4, barFills, endWall, capBar, voLines };
  },

  async draw(ctx, t) {
    const s = this.ctx;
    // 5 镜切分：0-2.5s 全幅扫描 | 2.5-5.6s p.1 推镜 | 5.6-8.8s p.2 翻页与漏斗 | 8.8-12.2s v1.1 修订同步 | 12.2-15s 总结墙
    const splitP = eInOutCubic(clamp((t - 2.15) / 0.65, 0, 1));
    const flipP = eInOutCubic(clamp((t - 5.35) / 0.65, 0, 1));
    const revP = eInOutCubic(clamp((t - 8.65) / 0.55, 0, 1));
    const endP = eInOutCubic(clamp((t - 12.1) / 0.55, 0, 1));

    if (LAND) {
      s.docStage.style.width = `${(100 - splitP * 46).toFixed(2)}%`;
      s.docStage.style.height = '100%';
    } else {
      s.docStage.style.width = '100%';
      s.docStage.style.height = `${(100 - splitP * 46).toFixed(2)}%`;
    }
    s.side.style.opacity = String(splitP * (1 - endP));
    s.endWall.style.opacity = String(endP);
    s.endWall.style.transform = `scale(${(0.96 + endP * 0.04 + Math.max(0, t - 12.2) * 0.008).toFixed(4)})`;

    // 纸面 3D 运镜：镜1全览 -> 镜2推近 p.1 中部结论 -> 镜3翻页推近 p.2 表3-1
    let zoom = 1.0, ty = 0;
    if (t < 2.5) {
      zoom = 0.96 + clamp(t / 2.5, 0, 1) * 0.08;
      ty = 0;
    } else if (t < 5.6) {
      const p = eInOutCubic(clamp((t - 2.5) / 1.0, 0, 1));
      zoom = 1.04 + p * 0.42;
      ty = -p * 10;
    } else {
      const p = eInOutCubic(clamp((t - 5.9) / 1.0, 0, 1));
      zoom = 1.04 + p * 0.48 + clamp((t - 8.8) / 3.4, 0, 1) * 0.14;
      ty = p * 18;
    }
    const ry = -5 + Math.sin(t * 0.65) * 3.5 + Math.sin(flipP * Math.PI) * 32;
    s.paper.style.transform = `translateY(${ty.toFixed(1)}%) scale(${zoom.toFixed(4)}) rotateY(${ry.toFixed(2)}deg)`;

    // 扫描激光（仅镜 1）
    s.scanBeam.style.opacity = t < 2.4 ? '0.9' : '0';
    s.scanBeam.style.top = `${((t / 2.3) * 96).toFixed(1)}%`;

    s.imgP1.style.opacity = String(1 - flipP);
    s.imgP2.style.opacity = String(flipP);

    // 荧光高亮
    const h1 = eOutCubic(clamp((t - 2.9) / 0.55, 0, 1)) * (1 - flipP);
    s.hlP1.style.opacity = h1 > 0.02 ? '1' : '0';
    s.hlP1.style.transform = `scaleX(${h1.toFixed(3)})`;
    const h2 = eOutCubic(clamp((t - 6.1) / 0.55, 0, 1)) * flipP;
    s.hlP2.style.opacity = h2 > 0.02 ? '1' : '0';
    s.hlP2.style.transform = `scaleX(${h2.toFixed(3)})`;

    // 右侧三阶段面板切换
    s.pan2.style.opacity = String(1 - flipP);
    s.pan3.style.opacity = String(flipP * (1 - revP));
    s.pan4.style.opacity = String(revP);

    if (flipP > 0.05) {
      const bp = eOutCubic(clamp((t - 6.0) / 1.1, 0, 1));
      s.barFills.forEach(b => { b.fl.style.width = `${(b.pct * bp).toFixed(1)}%`; });
    }

    const tags = ['SHOT 01 · 全幅扫描', 'SHOT 02 · P.1 微距摘录', 'SHOT 03 · P.2 表 3-1 依据', 'SHOT 04 · v1.1 修订同步', 'SHOT 05 · 结论与边界'];
    const bi = t < 2.5 ? 0 : t < 5.6 ? 1 : t < 8.8 ? 2 : t < 12.2 ? 3 : 4;
    s.pgBadge.textContent = tags[bi];
    s.verBadge.textContent = revP > 0.4 ? 'ORB-2026-012 · v1.1 SYNCED ✓' : 'ORB-2026-012 · v1.0';
    s.verBadge.style.borderColor = revP > 0.4 ? '#10b981' : 'rgba(148,163,184,0.35)';
    s.verBadge.style.color = revP > 0.4 ? '#6ee7b7' : '#cbd5e1';

    const cur = s.voLines.find(l => t >= l.t0 - 0.1 && t <= l.t1 + 0.3) || s.voLines[s.voLines.length - 1];
    s.capBar.textContent = cur ? cur.text : '';
  },
});
