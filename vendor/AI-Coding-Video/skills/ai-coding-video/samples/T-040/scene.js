// T-040 长访谈多主题切片短视频（5 镜高密度版）：
// 镜1 (0-1.9s) 54s 长访谈波形自动扫描与 3 主题切片标记建立 → 镜2 (1.9-4.85s) CLIP 01 全幅特写 + 关键词高亮双语金句 → 镜3 (4.85-10.2s) CLIP 02 暖金切换 + 右/下大字编辑金句海报卡 → 镜4 (10.2-13.2s) 跨越 35 秒精准跳切至 45.2s（CLIP 03 紫调开放协作）→ 镜5 (13.2-15.0s) 三条独立成片矩阵预览卡
scene({
  id: 'T-040',
  name: '长访谈多主题切片短视频',
  dur: 15,
  still: 8.2,
  dom: true,
  fonts: ['Noto Sans SC', 'Noto Serif SC', 'JetBrains Mono'],

  async init() {
    const sc = SHORT / 1080;
    const [clipTxt, vid] = await Promise.all([
      loadText('clips.json'),
      loadVideo('talk.mp4'),
    ]);
    const data = JSON.parse(clipTxt);
    const colors = ['#38bdf8', '#f59e0b', '#a78bfa'];
    const bigQuotes = [
      { k: 'NEW VEHICLE', zh: '时隔数十年的全新载人飞船', sub: 'SRC 00:00.0 – 00:04.8 · 历史跨度' },
      { k: 'NEW ERA', zh: '人类太空探索的全新纪元', sub: 'SRC 00:05.0 – 00:10.3 · 时代转折' },
      { k: 'WIDER GROUP', zh: '汇聚更广泛的群体共同探索', sub: 'SRC 00:45.2 – 00:50.0 · 跨 35s 精准跳切' },
    ];

    STAGE.innerHTML = '';
    STAGE.style.background = 'radial-gradient(circle at 75% 15%, #1d2744 0%, #090e1b 56%, #04070f 100%)';
    STAGE.style.fontFamily = '"Noto Sans SC", sans-serif';
    STAGE.style.color = '#f8fafc';
    STAGE.style.overflow = 'hidden';

    const padX = (LAND ? 50 : 30) * sc;

    // 顶部：54s 长访谈波形全景切片导航条（带实时扫描波与 3 切片彩色高亮）
    const topBox = el('div', {
      style: {
        position: 'absolute', left: `${padX}px`, right: `${padX}px`, top: `${(LAND ? 22 : 40) * sc}px`,
        padding: `${10 * sc}px ${16 * sc}px`, borderRadius: `${14 * sc}px`,
        background: 'rgba(15, 23, 42, 0.88)', border: '1px solid rgba(148,163,184,0.28)', zIndex: '30',
      },
    });
    const tHead = el('div', { style: { display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: `${6 * sc}px` } }, topBox);
    const modeLbl = el('div', { style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${12 * sc}px`, fontWeight: '900', color: '#38bdf8' } }, tHead, 'INDEXING 54.0s NASA INTERVIEW → 3 CONTEXT-SAFE CLIPS');
    el('div', {
      style: { padding: `${3 * sc}px ${10 * sc}px`, borderRadius: '999px', background: 'rgba(16,185,129,0.2)', border: '1px solid #10b981', fontSize: `${11 * sc}px`, fontWeight: '800', color: '#6ee7b7' },
    }, tHead, '✓ 保留完整句义 · 不断章取义');

    const wfSvg = el('svg:svg', { viewBox: '0 0 1000 38', style: { width: '100%', height: `${32 * sc}px`, display: 'block' } }, topBox);
    for (let i = 0; i < 100; i++) {
      const h = 6 + Math.round(24 * Math.abs(Math.sin(i * 0.41) * Math.cos(i * 0.19)));
      el('svg:rect', { x: String(i * 10 + 2), y: String(19 - h / 2), width: '6', height: String(h), rx: '2', fill: 'rgba(100,116,139,0.45)' }, wfSvg);
    }
    const segRects = data.clips.map((c, idx) => {
      const x = (c.src_t0 / data.total_dur) * 1000;
      const w = ((c.src_t1 - c.src_t0) / data.total_dur) * 1000;
      const r = el('svg:rect', { x: x.toFixed(1), y: '2', width: w.toFixed(1), height: '34', rx: '5', fill: `${colors[idx]}33`, stroke: colors[idx], 'stroke-width': '2' }, wfSvg);
      el('svg:text', { x: (x + w / 2).toFixed(1), y: '23', fill: '#fff', 'font-size': '11', 'font-family': 'JetBrains Mono', 'font-weight': '900', 'text-anchor': 'middle' }, wfSvg, `#0${idx + 1}`);
      return r;
    });
    const jumpArc = el('svg:path', { d: 'M 192 2 Q 515 -22 838 2', fill: 'none', stroke: '#a78bfa', 'stroke-width': '2.5', 'stroke-dasharray': '6 4', opacity: '0' }, wfSvg);
    const playhead = el('svg:line', { x1: '0', y1: '0', x2: '0', y2: '38', stroke: '#ffffff', 'stroke-width': '3' }, wfSvg);

    // 主舞台容器（支持全幅特写 ↔ 分屏大字金句卡 ↔ 3 条矩阵收尾丝滑变形！）
    const stage = el('div', {
      style: {
        position: 'absolute', left: `${padX}px`, right: `${padX}px`,
        top: `${(LAND ? 112 : 148) * sc}px`, bottom: `${(LAND ? 118 : 194) * sc}px`,
        overflow: 'hidden',
      },
    });

    // 访谈实拍画面窗（开场 100% 全幅 -> 镜3/镜4收束至左侧 54% / 上方 52% 联动大字金句卡）
    const vidBox = el('div', {
      style: {
        position: 'absolute', left: '0', top: '0', width: '100%', height: '100%',
        borderRadius: `${20 * sc}px`, overflow: 'hidden', background: '#050811',
        border: '2px solid rgba(56,189,248,0.5)', boxShadow: `0 ${26 * sc}px ${70 * sc}px rgba(0,0,0,0.6)`, zIndex: '10',
      },
    }, stage);
    const cw = 1280, ch = 720;
    const vcan = el('canvas', { width: String(cw), height: String(ch), style: { width: '100%', height: '100%', objectFit: 'cover', display: 'block' } }, vidBox);
    const vctx = vcan.getContext('2d');

    const tcPill = el('div', {
      style: {
        position: 'absolute', left: `${16 * sc}px`, top: `${14 * sc}px`,
        padding: `${6 * sc}px ${14 * sc}px`, borderRadius: '999px',
        background: 'rgba(5,8,17,0.84)', border: '1px solid rgba(255,255,255,0.22)',
        fontFamily: '"JetBrains Mono", monospace', fontSize: `${13 * sc}px`, fontWeight: '900', color: '#f8fafc',
      },
    }, vidBox, 'CLIP 01 · SRC 00:00.0');

    // 实时动态声波均衡器（视频左下角）
    const eqBar = el('div', {
      style: {
        position: 'absolute', left: `${16 * sc}px`, bottom: `${16 * sc}px`,
        display: 'flex', alignItems: 'flex-end', gap: `${4 * sc}px`, height: `${28 * sc}px`,
        padding: `${6 * sc}px ${12 * sc}px`, borderRadius: `${10 * sc}px`,
        background: 'rgba(5,8,17,0.78)', border: '1px solid rgba(255,255,255,0.16)',
      },
    }, vidBox);
    const eqDots = Array.from({ length: 10 }, () => el('div', { style: { width: `${4 * sc}px`, height: '40%', borderRadius: '99px', background: '#38bdf8' } }, eqBar));

    // 右/下：编辑部大字金句海报卡 + 跳切信息（镜 3 / 镜 4 展开）
    const quoteCard = el('div', {
      style: {
        position: 'absolute', right: '0', bottom: '0',
        top: LAND ? '0' : 'auto', left: LAND ? 'auto' : '0',
        width: LAND ? '44%' : '100%', height: LAND ? '100%' : '45%',
        borderRadius: `${20 * sc}px`,
        background: 'linear-gradient(155deg, rgba(16,25,46,0.96), rgba(8,12,24,0.98))',
        border: '1.5px solid rgba(245,158,11,0.45)', padding: `${(LAND ? 26 : 16) * sc}px`,
        display: 'flex', flexDirection: 'column', justifyContent: 'space-between', opacity: '0', overflow: 'hidden',
      },
    }, stage);
    const qKicker = el('div', { style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${13 * sc}px`, fontWeight: '900', color: '#fbbf24', letterSpacing: '0.1em' } }, quoteCard, 'CLIP 02 · HIGHLIGHT QUOTE');
    const qBig = el('div', { style: { fontFamily: '"Noto Serif SC", serif', fontSize: `${(LAND ? 34 : 25) * sc}px`, fontWeight: '900', lineHeight: '1.3', color: '#ffffff' } }, quoteCard, '');
    const qEn = el('div', { style: { fontSize: `${(LAND ? 16 : 14) * sc}px`, color: '#94a3b8', fontStyle: 'italic', lineHeight: '1.5' } }, quoteCard, '');
    const qSub = el('div', {
      style: { padding: `${10 * sc}px ${14 * sc}px`, borderRadius: `${10 * sc}px`, background: 'rgba(15,23,42,0.85)', border: '1px solid rgba(148,163,184,0.25)', fontFamily: '"JetBrains Mono", monospace', fontSize: `${12 * sc}px`, color: '#cbd5e1' },
    }, quoteCard, '');

    // 镜 5 (13.2-15.0s)：右侧切换为 3 条成片矩阵导出预览卡
    const matrixBox = el('div', {
      style: {
        position: 'absolute', inset: `${(LAND ? 22 : 14) * sc}px`,
        background: 'rgba(9,14,26,0.98)', display: 'flex', flexDirection: 'column', justifyContent: 'space-between',
        gap: `${10 * sc}px`, opacity: '0',
      },
    }, quoteCard);
    el('div', { style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${13 * sc}px`, fontWeight: '900', color: '#34d399' } }, matrixBox, '✓ 3 SHORTS EXPORTED FROM 1 INTERVIEW');
    data.clips.forEach((c, i) => {
      const r = el('div', {
        style: { padding: `${10 * sc}px ${14 * sc}px`, borderRadius: `${10 * sc}px`, background: `${colors[i]}18`, border: `1.5px solid ${colors[i]}` },
      }, matrixBox);
      el('div', { style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${12 * sc}px`, fontWeight: '900', color: colors[i] } }, r, `${c.id} · ${c.src_t0.toFixed(1)}s–${c.src_t1.toFixed(1)}s · READY ✓`);
      el('div', { style: { fontSize: `${15 * sc}px`, fontWeight: '800', color: '#fff', marginTop: `${3 * sc}px` } }, r, c.topic);
    });

    // 底部双语金句字幕
    const capBar = el('div', {
      style: {
        position: 'absolute', left: `${padX}px`, right: `${padX}px`, bottom: `${(LAND ? 22 : 48) * sc}px`,
        padding: `${13 * sc}px ${22 * sc}px`, borderRadius: `${14 * sc}px`,
        background: 'rgba(9,14,28,0.92)', border: '1px solid rgba(148,163,184,0.28)',
        fontSize: `${(LAND ? 25 : 26) * sc}px`, fontWeight: '800', textAlign: 'center', color: '#f8fafc', zIndex: '30',
      },
    });

    this.ctx = {
      data, vid, vcan, vctx, colors, bigQuotes, modeLbl, segRects, jumpArc, playhead,
      vidBox, tcPill, eqDots, quoteCard, qKicker, qBig, qEn, qSub, matrixBox, capBar,
    };
  },

  async draw(ctx, t) {
    const s = this.ctx;
    const idx = t < 4.85 ? 0 : (t < 10.2 ? 1 : 2);
    const clip = s.data.clips[idx];
    const srcT = clip.src_t0 + (t - clip.out_t0);
    const col = s.colors[idx];

    // 1:1 严格实时播放对应原声视频帧
    const f = await videoAt(s.vid, srcT, { mode: 'clamp' });
    s.vctx.clearRect(0, 0, 1280, 720);
    s.vctx.drawImage(f, 0, 0, 1280, 720);
    const fIdx = Math.min(s.data.face.x.length - 1, Math.max(0, Math.floor(srcT / s.data.face.hop)));
    const fx = (s.data.face.x[fIdx] || 0.5) * 100;
    s.vcan.style.objectPosition = `${fx.toFixed(1)}% 20%`;
    const zoom = idx === 0 ? (1.02 + clamp(t / 4.85, 0, 1) * 0.08) : (1.04 + clamp((t - clip.out_t0) / 5.0, 0, 1) * 0.09);
    s.vcan.style.transform = `scale(${zoom.toFixed(4)})`;

    // 镜 1-2 (0-4.85s) 全幅特写；镜 3 (4.85s) 平滑收束为分屏联动大字金句卡
    const sp = eInOutCubic(clamp((t - 4.75) / 0.55, 0, 1));
    if (LAND) {
      s.vidBox.style.width = `${(100 - sp * 46).toFixed(2)}%`;
      s.vidBox.style.height = '100%';
    } else {
      s.vidBox.style.width = '100%';
      s.vidBox.style.height = `${(100 - sp * 47).toFixed(2)}%`;
    }
    s.vidBox.style.borderColor = `${col}aa`;
    s.quoteCard.style.opacity = String(sp);
    s.quoteCard.style.borderColor = `${col}88`;

    const matP = eInOutCubic(clamp((t - 13.15) / 0.45, 0, 1));
    s.matrixBox.style.opacity = String(matP);

    // 顶部波形扫描头（前 1.8s 快速扫描全景，随后锁定真实原片位置）
    const px = t < 1.6 ? (t / 1.6) * 1000 : clamp(srcT / s.data.total_dur, 0, 1) * 1000;
    s.playhead.setAttribute('x1', px.toFixed(1));
    s.playhead.setAttribute('x2', px.toFixed(1));
    s.jumpArc.setAttribute('opacity', idx === 2 ? '1' : '0');
    s.modeLbl.textContent = idx === 2 ? 'JUMP-CUT +35.0s → CLIP 03 (00:45.2–00:50.0)' : `54.0s LONG INTERVIEW → ${clip.id} (${clip.src_t0.toFixed(1)}s–${clip.src_t1.toFixed(1)}s)`;
    s.modeLbl.style.color = col;

    s.tcPill.textContent = `${clip.id} · SRC 00:${srcT.toFixed(1).padStart(4, '0')} / 00:54.0`;
    s.eqDots.forEach((d, i) => {
      d.style.height = `${(20 + 75 * Math.abs(Math.sin(t * (7 + i) + i))).toFixed(0)}%`;
      d.style.background = col;
    });

    const bq = s.bigQuotes[idx];
    s.qKicker.textContent = `${clip.id} · ${bq.k}`;
    s.qKicker.style.color = col;
    s.qBig.textContent = `“${bq.zh}”`;
    s.qEn.textContent = `“${clip.en}”`;
    s.qSub.textContent = bq.sub;

    s.capBar.textContent = `${clip.id}｜${clip.zh}`;
  },
});
