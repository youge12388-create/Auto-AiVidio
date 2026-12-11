// G-037 活动宣传与会后回顾双版联展（6 镜快节奏双阶段版）：
// 镜1 (0-2.4s) 会前大字日期海报 + 动态倒计时环 → 镜2 (2.4-5.2s) 三轨议程瀑布流卡片 → 镜3 (5.2-7.4s) 报名行动号召 + SVG 模拟二维码席位卡 → 镜4 (7.4-10.0s) 章节闪切进入会后主会场回顾 → 镜5 (10.0-12.4s) 工作坊+开源展台快节奏双联切镜 → 镜6 (12.4-15.0s) 三图拼贴总结墙 + 参会数据落版，全程标注「AI 示意画面 · 非真实拍摄现场」
scene({
  id: 'G-037',
  name: '活动宣传与会后回顾双版联展',
  dur: 15,
  still: 13.4,
  dom: true,
  fonts: ['Noto Sans SC', 'JetBrains Mono'],

  async init() {
    const sc = SHORT / 1080;
    const A = await loadAssets();
    const [imgStage, imgWork, imgDemo] = await Promise.all([
      loadImage('recap_stage.jpg'),
      loadImage('recap_workshop.jpg'),
      loadImage('recap_demo.jpg'),
    ]);
    const vo = A.items.find(it => it.kind === '语音合成') || {};
    const voAt = Number(vo.at || 0.35);
    const voLines = (vo.lines || []).map(l => ({ t0: voAt + l.t0, t1: voAt + l.t1, text: l.text }));

    function drawCover(ctx, src, cw, ch, zoom, dx, dy) {
      const sw = src.naturalWidth || 1280, sh = src.naturalHeight || 720;
      const scale = Math.max(cw / sw, ch / sh) * zoom;
      const dw = sw * scale, dh = sh * scale;
      ctx.drawImage(src, (cw - dw) / 2 + dx, (ch - dh) / 2 + dy, dw, dh);
    }

    STAGE.innerHTML = '';
    STAGE.style.background = 'radial-gradient(circle at 80% 15%, #2d1e66 0%, #0e1024 55%, #060712 100%)';
    STAGE.style.fontFamily = '"Noto Sans SC", sans-serif';
    STAGE.style.color = '#f8fafc';
    STAGE.style.overflow = 'hidden';

    const padX = (LAND ? 52 : 32) * sc;

    // 顶部双阶段指示
    const topBar = el('div', {
      style: {
        position: 'absolute', left: `${padX}px`, right: `${padX}px`, top: `${(LAND ? 24 : 42) * sc}px`,
        display: 'flex', flexDirection: 'row',
        justifyContent: 'flex-start', alignItems: 'center',
        gap: `${8 * sc}px`, zIndex: '35',
      },
    });
    const tabs = el('div', { style: { display: 'flex', gap: `${8 * sc}px` } }, topBar);
    const tabA = el('div', { style: { padding: `${5 * sc}px ${14 * sc}px`, borderRadius: '999px', background: '#7c3aed', color: '#fff', fontFamily: '"JetBrains Mono", monospace', fontSize: `${13 * sc}px`, fontWeight: '900' } }, tabs, 'PART A · 会前报名宣传');
    const tabB = el('div', { style: { padding: `${5 * sc}px ${14 * sc}px`, borderRadius: '999px', background: 'rgba(15,23,42,0.8)', border: '1px solid rgba(148,163,184,0.3)', color: '#94a3b8', fontFamily: '"JetBrains Mono", monospace', fontSize: `${13 * sc}px`, fontWeight: '900' } }, tabs, 'PART B · 会后现场回顾');

    const stage = el('div', {
      style: {
        position: 'absolute', left: `${padX}px`, right: `${padX}px`,
        top: `${(LAND ? 82 : 104) * sc}px`, bottom: `${(LAND ? 120 : 196) * sc}px`,
        overflow: 'hidden',
      },
    });

    // ==================== 镜 1 (0-2.4s)：会前巨型日期海报钩子 ====================
    const s1 = el('div', {
      style: {
        position: 'absolute', inset: '0', borderRadius: `${22 * sc}px`,
        background: 'radial-gradient(circle at 30% 40%, rgba(124,58,237,0.38), rgba(10,12,28,0.95) 68%)',
        border: '1.5px solid rgba(167,139,250,0.45)', display: 'flex', flexDirection: 'column',
        alignItems: 'center', justifyContent: 'center', textAlign: 'center', padding: `${28 * sc}px`,
      },
    }, stage);
    el('div', { style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${(LAND ? 20 : 16) * sc}px`, fontWeight: '900', color: '#38bdf8', letterSpacing: '0.2em' } }, s1, 'SHANGHAI · 2026.10.18 · OPEN REGISTRATION');
    el('div', { style: { fontSize: `${(LAND ? 68 : 48) * sc}px`, fontWeight: '900', marginTop: `${10 * sc}px`, background: 'linear-gradient(90deg, #fff, #c4b5fd, #38bdf8)', WebkitBackgroundClip: 'text', WebkitTextFillColor: 'transparent' } }, s1, '开放代码影像日');
    el('div', { style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${(LAND ? 26 : 20) * sc}px`, fontWeight: '800', color: '#e2e8f0', marginTop: `${6 * sc}px`, letterSpacing: '0.1em' } }, s1, 'OPEN CODE VIDEO DAY 2026');
    const cdPill = el('div', {
      style: { marginTop: `${22 * sc}px`, padding: `${10 * sc}px ${22 * sc}px`, borderRadius: '999px', background: 'rgba(124,58,237,0.28)', border: '1.5px solid #a78bfa', fontFamily: '"JetBrains Mono", monospace', fontSize: `${16 * sc}px`, fontWeight: '900', color: '#fde047' },
    }, s1, '● 免费报名开启 · 3 大主题赛道 + 实战工作坊');

    // ==================== 镜 2 (2.4-5.2s)：三轨议程瀑布流卡片 ====================
    const s2 = el('div', {
      style: {
        position: 'absolute', inset: '0', borderRadius: `${22 * sc}px`,
        background: 'linear-gradient(155deg, rgba(16,22,46,0.96), rgba(8,10,22,0.98))',
        border: '1.5px solid rgba(56,189,248,0.4)', padding: `${(LAND ? 28 : 18) * sc}px`,
        display: 'flex', flexDirection: 'column', justifyContent: 'space-between', opacity: '0',
      },
    }, stage);
    el('div', { style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${14 * sc}px`, fontWeight: '900', color: '#38bdf8' } }, s2, 'FULL-DAY SCHEDULE · 三轨硬核议程一览');
    const trGrid = el('div', { style: { display: 'grid', gridTemplateColumns: LAND ? 'repeat(3, 1fr)' : '1fr', gap: `${16 * sc}px`, flex: '1', margin: `${14 * sc}px 0` } }, s2);
    const tracks = [
      { tm: '09:30 · TRACK A', col: '#a78bfa', t: '主会场 Keynote', d: '代码驱动视频生产管线、多画幅自适应与确定性渲染实践' },
      { tm: '13:30 · TRACK B', col: '#38bdf8', t: '实战工作坊', d: '现场 15 分钟写出 CSV 热更新数据短片与自动化质检脚本' },
      { tm: '16:00 · TRACK C', col: '#34d399', t: '开源作品展', d: '40+ 创作者短剧、二维动漫与三维引擎作品沉浸体验' },
    ];
    const trCards = tracks.map(tr => {
      const c = el('div', {
        style: { padding: `${18 * sc}px`, borderRadius: `${16 * sc}px`, background: 'rgba(15,23,42,0.88)', border: `1.5px solid ${tr.col}88`, display: 'flex', flexDirection: 'column', justifyContent: 'space-between' },
      }, trGrid);
      el('div', { style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${13 * sc}px`, fontWeight: '900', color: tr.col } }, c, tr.tm);
      el('div', { style: { fontSize: `${(LAND ? 24 : 20) * sc}px`, fontWeight: '900', marginTop: `${6 * sc}px` } }, c, tr.t);
      el('div', { style: { fontSize: `${14 * sc}px`, color: '#cbd5e1', lineHeight: '1.55', marginTop: `${6 * sc}px` } }, c, tr.d);
      return c;
    });
    el('div', { style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${13 * sc}px`, color: '#94a3b8' } }, s2, 'VENUE: 上海开源影像中心 · 免费向社区开发者与创作者开放');

    // ==================== 镜 3 (5.2-7.4s)：报名行动号召 + 矢量模拟二维码席位卡 ====================
    const s3 = el('div', {
      style: {
        position: 'absolute', inset: '0', borderRadius: `${22 * sc}px`,
        background: 'linear-gradient(135deg, #1e1b4b, #0f172a)', border: '2px solid #8b5cf6',
        display: 'flex', flexDirection: LAND ? 'row' : 'column', alignItems: 'center', justifyContent: 'center',
        gap: `${(LAND ? 48 : 22) * sc}px`, padding: `${28 * sc}px`, opacity: '0',
      },
    }, stage);
    const qrSvg = el('svg:svg', { viewBox: '0 0 120 120', style: { width: `${(LAND ? 190 : 150) * sc}px`, height: `${(LAND ? 190 : 150) * sc}px`, background: '#fff', padding: '10px', borderRadius: `${14 * sc}px`, flexShrink: '0' } }, s3);
    // 确定性装饰模拟二维码块
    for (let r = 0; r < 10; r++) for (let c = 0; c < 10; c++) {
      const corner = (r < 3 && c < 3) || (r < 3 && c > 6) || (r > 6 && c < 3);
      if (corner || ((r * 7 + c * 13) % 3 === 0)) {
        el('svg:rect', { x: String(c * 12 + 1), y: String(r * 12 + 1), width: '10', height: '10', rx: '2', fill: '#0f172a' }, qrSvg);
      }
    }
    const ctaR = el('div', { style: { textAlign: LAND ? 'left' : 'center' } }, s3);
    el('div', { style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${14 * sc}px`, fontWeight: '900', color: '#fde047' } }, ctaR, 'LIMITED 500 SEATS · 扫码快速预约');
    el('div', { style: { fontSize: `${(LAND ? 40 : 32) * sc}px`, fontWeight: '900', marginTop: `${6 * sc}px` } }, ctaR, '立即锁定 10 月 18 日席位');
    el('div', { style: { fontSize: `${16 * sc}px`, color: '#cbd5e1', marginTop: `${8 * sc}px` } }, ctaR, '扫码登记即可获取全套开源课程代码模板与工作坊资料');

    // ==================== 镜 4 & 镜 5 (7.4-12.4s)：会后回顾单镜 + 工作坊/展台快节奏双联画廊 ====================
    const sRecap = el('div', {
      style: {
        position: 'absolute', inset: '0', borderRadius: `${22 * sc}px`, overflow: 'hidden',
        border: '1.5px solid rgba(56,189,248,0.5)', opacity: '0', zIndex: '18',
      },
    }, stage);
    const cw = LAND ? 1280 : 720, ch = LAND ? 680 : 940;
    const rcan = el('canvas', { width: String(cw), height: String(ch), style: { width: '100%', height: '100%', display: 'block' } }, sRecap);
    const rctx = rcan.getContext('2d');
    el('div', { style: { position: 'absolute', inset: '0', background: 'linear-gradient(180deg, rgba(6,7,18,0.12) 0%, rgba(6,7,18,0.82) 100%)', pointerEvents: 'none' } }, sRecap);
    const rCap = el('div', { style: { position: 'absolute', left: `${26 * sc}px`, right: `${26 * sc}px`, bottom: `${22 * sc}px`, display: 'flex', justifyContent: 'space-between', alignItems: 'flex-end' } }, sRecap);
    const rLeft = el('div', {}, rCap);
    const rTag = el('div', { style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${13 * sc}px`, fontWeight: '900', color: '#38bdf8' } }, rLeft, 'RECAP 01 · MAIN KEYNOTE');
    const rTitle = el('div', { style: { fontSize: `${(LAND ? 34 : 26) * sc}px`, fontWeight: '900', marginTop: `${4 * sc}px` } }, rLeft, '主会场主题分享 · 满座开讲');

    // ==================== 镜 6 (12.4-15.0s)：三图拼贴总结墙 + 参会数据落版 ====================
    const sWall = el('div', {
      style: {
        position: 'absolute', inset: '0', borderRadius: `${22 * sc}px`,
        background: 'linear-gradient(155deg, rgba(12,18,38,0.98), rgba(6,8,18,0.99))',
        border: '1.5px solid rgba(56,189,248,0.45)', padding: `${(LAND ? 24 : 16) * sc}px`,
        display: 'flex', flexDirection: 'column', justifyContent: 'space-between', gap: `${14 * sc}px`, opacity: '0', zIndex: '22',
      },
    }, stage);
    el('div', { style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${14 * sc}px`, fontWeight: '900', color: '#38bdf8' } }, sWall, 'POST-EVENT RECAP SUMMARY · 会后回顾全景墙');
    const col3 = el('div', { style: { display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: `${12 * sc}px`, flex: '1', minHeight: '0' } }, sWall);
    [
      { src: asset('recap_stage.jpg'), lb: '主会场 Keynote' },
      { src: asset('recap_workshop.jpg'), lb: '实战工作坊' },
      { src: asset('recap_demo.jpg'), lb: '开源作品展台' },
    ].forEach(it => {
      const f = el('div', { style: { position: 'relative', borderRadius: `${14 * sc}px`, overflow: 'hidden', border: '1px solid rgba(255,255,255,0.2)' } }, col3);
      el('img', { src: it.src, style: { width: '100%', height: '100%', objectFit: 'cover', display: 'block' } }, f);
      el('div', { style: { position: 'absolute', left: `${10 * sc}px`, bottom: `${10 * sc}px`, padding: `${4 * sc}px ${10 * sc}px`, borderRadius: `${6 * sc}px`, background: 'rgba(6,8,18,0.82)', fontSize: `${13 * sc}px`, fontWeight: '800' } }, f, it.lb);
    });
    const stats = el('div', { style: { display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: `${12 * sc}px` } }, sWall);
    [['520+ 人', '参会开发者与创作者'], ['46 件', '现场共创开源影像作品'], ['98%', '工作坊综合满意度']].forEach(([v, k]) => {
      const b = el('div', { style: { padding: `${12 * sc}px ${16 * sc}px`, borderRadius: `${12 * sc}px`, background: 'rgba(30,41,59,0.75)', border: '1px solid rgba(56,189,248,0.3)', textAlign: 'center' } }, stats);
      el('div', { style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${(LAND ? 28 : 22) * sc}px`, fontWeight: '900', color: '#fde047' } }, b, v);
      el('div', { style: { fontSize: `${12 * sc}px`, color: '#cbd5e1', marginTop: `${2 * sc}px` } }, b, k);
    });

    const capBar = el('div', {
      style: {
        position: 'absolute', left: `${padX}px`, right: `${padX}px`, bottom: `${(LAND ? 22 : 48) * sc}px`,
        padding: `${13 * sc}px ${22 * sc}px`, borderRadius: `${14 * sc}px`,
        background: 'rgba(9,14,28,0.92)', border: '1px solid rgba(148,163,184,0.28)',
        fontSize: `${(LAND ? 25 : 26) * sc}px`, fontWeight: '800', textAlign: 'center', color: '#f8fafc', zIndex: '35',
      },
    });

    this.ctx = { imgStage, imgWork, imgDemo, rctx, cw, ch, drawCover, tabA, tabB, s1, s2, trCards, s3, sRecap, rTag, rTitle, sWall, capBar, voLines };
  },

  async draw(ctx, t) {
    const s = this.ctx;
    const isB = t >= 7.4;
    s.tabA.style.background = isB ? 'rgba(15,23,42,0.8)' : '#7c3aed';
    s.tabA.style.color = isB ? '#94a3b8' : '#fff';
    s.tabB.style.background = isB ? '#0284c7' : 'rgba(15,23,42,0.8)';
    s.tabB.style.color = isB ? '#fff' : '#94a3b8';

    const p2 = eInOutCubic(clamp((t - 2.2) / 0.4, 0, 1));
    const p3 = eInOutCubic(clamp((t - 5.0) / 0.4, 0, 1));
    const p4 = eInOutCubic(clamp((t - 7.25) / 0.4, 0, 1));
    const p6 = eInOutCubic(clamp((t - 12.25) / 0.45, 0, 1));

    s.s1.style.opacity = String(1 - p2);
    s.s1.style.transform = `scale(${(1.0 + t * 0.025).toFixed(4)})`;
    s.s2.style.opacity = String(p2 * (1 - p3));
    s.s3.style.opacity = String(p3 * (1 - p4));
    s.s3.style.transform = `scale(${(0.96 + p3 * 0.04 + Math.max(0, t - 5.2) * 0.015).toFixed(4)})`;
    s.sRecap.style.opacity = String(p4 * (1 - p6));
    s.sWall.style.opacity = String(p6);
    s.sWall.style.transform = `scale(${(0.96 + p6 * 0.04 + Math.max(0, t - 12.4) * 0.008).toFixed(4)})`;

    if (p2 > 0.01 && p3 < 0.99) {
      s.trCards.forEach((c, i) => {
        const tp = eOutCubic(clamp((t - (2.45 + i * 0.35)) / 0.45, 0, 1));
        c.style.opacity = String(tp);
        c.style.transform = `translateY(${((1 - tp) * 20).toFixed(1)}px)`;
      });
    }

    if (p4 > 0.01 && p6 < 0.99) {
      s.rctx.clearRect(0, 0, s.cw, s.ch);
      if (t < 10.0) {
        const p = clamp((t - 7.4) / 2.6, 0, 1);
        s.drawCover(s.rctx, s.imgStage, s.cw, s.ch, 1.03 + p * 0.10, -p * 24, 0);
        s.rTag.textContent = 'RECAP 01 · MAIN KEYNOTE';
        s.rTitle.textContent = '主会场主题分享 · 520 位开发者齐聚';
      } else {
        // 镜 5：工作坊 + 展台双联分屏动感剪辑
        const p = clamp((t - 10.0) / 2.4, 0, 1);
        const halfW = s.cw / 2;
        s.rctx.save(); s.rctx.beginPath(); s.rctx.rect(0, 0, halfW - 4, s.ch); s.rctx.clip();
        s.drawCover(s.rctx, s.imgWork, halfW, s.ch, 1.05 + p * 0.10, -p * 18, 0);
        s.rctx.restore();
        s.rctx.save(); s.rctx.beginPath(); s.rctx.rect(halfW + 4, 0, halfW - 4, s.ch); s.rctx.clip();
        s.rctx.translate(halfW, 0);
        s.drawCover(s.rctx, s.imgDemo, halfW, s.ch, 1.05 + p * 0.10, p * 18, 0);
        s.rctx.restore();
        s.rTag.textContent = 'RECAP 02 & 03 · WORKSHOP + DEMO GALLERY';
        s.rTitle.textContent = '实战工作坊 × 46 件开源影像作品互动展';
      }
    }

    const cur = s.voLines.find(l => t >= l.t0 - 0.1 && t <= l.t1 + 0.5) || s.voLines[s.voLines.length - 1];
    s.capBar.textContent = cur ? cur.text : '';
  },
});
