// T-035 真人口播与知识图解：公共领域 NASA 专家实拍口播与同步动态 SVG 知识图解 B-roll 分屏协同，开场核心问题钩子、火箭发射过载曲线、深空全向宇宙辐射屏蔽剖面与静音可读关键词高亮字幕
// 素材：录像（NASA 公共领域专家口播）；数据（同步知识图解要点）；原声（NASA 实录）；配乐 CC0
scene({
  id: 'T-035',
  name: '真人口播与知识图解',
  dur: 15,
  still: 9.8,
  dom: true,
  fonts: ['Noto Sans SC', 'JetBrains Mono'],

  async init() {
    const sc = SHORT / 1080;
    const A = await loadAssets();
    const [briefTxt, vid] = await Promise.all([
      loadText('briefing_points.json'),
      loadVideo('talk.mp4'),
    ]);
    const brief = JSON.parse(briefTxt);

    STAGE.innerHTML = '';
    STAGE.style.background = 'radial-gradient(circle at 80% 20%, #172542 0%, #090e1a 55%, #050810 100%)';
    STAGE.style.fontFamily = '"Noto Sans SC", sans-serif';
    STAGE.style.color = '#f8fafc';
    STAGE.style.overflow = 'hidden';

    const padX = (LAND ? 58 : 38) * sc;

    // 顶栏（知识口播栏目头 + 静音可读徽标）
    const topBar = el('div', {
      style: {
        position: 'absolute', left: `${padX}px`, right: `${padX}px`, top: `${(LAND ? 32 : 54) * sc}px`,
        display: 'flex', justifyContent: 'space-between', alignItems: 'center', zIndex: '35',
      },
    });
    const hookPill = el('div', {
      style: {
        padding: `${8 * sc}px ${18 * sc}px`, borderRadius: `${10 * sc}px`,
        background: '#ffc21a', color: '#0b0e14',
        fontSize: `${(LAND ? 24 : 24) * sc}px`, fontWeight: '900',
        boxShadow: `0 ${10 * sc}px ${28 * sc}px rgba(255,194,26,0.32)`,
      },
    }, topBar, brief.hook);
    if (LAND) {
      el('div', {
        style: {
          padding: `${6 * sc}px ${14 * sc}px`, borderRadius: '999px',
          background: 'rgba(15,23,42,0.82)', border: '1px solid rgba(148,163,184,0.3)',
          fontFamily: '"JetBrains Mono", monospace', fontSize: `${14 * sc}px`, color: '#cbd5e1',
        },
      }, topBar, 'PUBLIC DOMAIN FOOTAGE · SOUND-OFF READY');
    }

    // 主舞台容器（口播窗平滑收缩分屏 + 右/下知识图解 B-roll 展开）
    const mainTop = (LAND ? 104 : 132) * sc;
    const mainBot = (LAND ? 136 : 210) * sc;
    const stageWrap = el('div', {
      style: {
        position: 'absolute', left: `${padX}px`, right: `${padX}px`,
        top: `${mainTop}px`, bottom: `${mainBot}px`, overflow: 'hidden',
      },
    });

    // 口播视频窗（开场 100% 全幅 -> 2.2s 平滑收束至左侧 47% / 上方 44%）
    const talkCard = el('div', {
      style: {
        position: 'absolute', left: '0', top: '0', width: '100%', height: '100%',
        borderRadius: `${20 * sc}px`, overflow: 'hidden',
        border: '1.5px solid rgba(148,163,184,0.28)',
        boxShadow: `0 ${26 * sc}px ${70 * sc}px rgba(0,0,0,0.6)`,
        background: '#050810', zIndex: '10',
      },
    }, stageWrap);
    const vcan = el('canvas', { width: '1280', height: '720', style: { width: '100%', height: '100%', objectFit: 'cover', display: 'block' } }, talkCard);
    const vctx = vcan.getContext('2d');
    // 左下人名条 + 动态声波
    const spkBar = el('div', {
      style: {
        position: 'absolute', left: `${18 * sc}px`, right: `${18 * sc}px`, bottom: `${16 * sc}px`,
        display: 'flex', justifyContent: 'space-between', alignItems: 'center',
        padding: `${9 * sc}px ${16 * sc}px`, borderRadius: `${10 * sc}px`,
        background: 'rgba(5,8,16,0.78)', backdropFilter: 'blur(10px)', border: '1px solid rgba(255,255,255,0.14)',
      },
    }, talkCard);
    el('div', { style: { fontSize: `${16 * sc}px`, fontWeight: '700', color: '#e2e8f0' } }, spkBar, brief.speaker);
    const waveBox = el('div', { style: { display: 'flex', alignItems: 'center', gap: `${4 * sc}px`, height: `${22 * sc}px` } }, spkBar);
    const waveBars = Array.from({ length: 7 }, () => el('div', { style: { width: `${4 * sc}px`, height: '40%', borderRadius: '99px', background: '#ffc21a' } }, waveBox));

    // 右侧/下方知识图解 B-roll 面板（2.2s 滑入）
    const diagPanel = el('div', {
      style: {
        position: 'absolute',
        right: '0', bottom: '0',
        top: LAND ? '0' : 'auto', left: LAND ? 'auto' : '0',
        width: LAND ? '50%' : '100%', height: LAND ? '100%' : '53%',
        borderRadius: `${20 * sc}px`, background: 'linear-gradient(160deg, rgba(16,25,46,0.95), rgba(9,14,26,0.94))',
        border: '1.5px solid rgba(56,189,248,0.35)', padding: `${24 * sc}px`,
        boxShadow: `0 ${26 * sc}px ${70 * sc}px rgba(0,0,0,0.55)`,
        overflow: 'hidden', opacity: '0',
      },
    }, stageWrap);

    // ---- 图解 1 (2.2-7.5s)：火箭发射过载与 7.8 km/s 曲线 ----
    const D1 = el('div', { style: { position: 'absolute', inset: `${24 * sc}px`, display: 'flex', flexDirection: 'column', justifyContent: 'space-between' } }, diagPanel);
    el('div', { style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${14 * sc}px`, color: '#38bdf8', fontWeight: '800' } }, D1, 'DIAGRAM 01 · LAUNCH G-LOAD');
    el('div', { style: { fontSize: `${28 * sc}px`, fontWeight: '900', marginTop: `${4 * sc}px` } }, D1, '火箭发射高过载：3.0–4.0 G 峰值');
    const rSvg = el('svg:svg', { viewBox: '0 0 560 270', style: { width: '100%', flex: '1', margin: `${10 * sc}px 0` } }, D1);
    el('svg:line', { x1: '40', y1: '230', x2: '520', y2: '230', stroke: '#334155', 'stroke-width': '2' }, rSvg);
    el('svg:line', { x1: '40', y1: '30', x2: '40', y2: '230', stroke: '#334155', 'stroke-width': '2' }, rSvg);
    const gPath = el('svg:path', {
      d: 'M 44 215 Q 160 190 250 110 T 410 52 L 505 145',
      fill: 'none', stroke: '#ffc21a', 'stroke-width': '6', 'stroke-linecap': 'round',
      'stroke-dasharray': '700', 'stroke-dashoffset': '700',
    }, rSvg);
    const rDot = el('svg:circle', { cx: '410', cy: '52', r: '10', fill: '#f43f5e', stroke: '#fff', 'stroke-width': '3', opacity: '0' }, rSvg);
    el('svg:text', { x: '410', y: '30', fill: '#fda4af', 'font-size': '18', 'font-weight': '800', 'font-family': 'JetBrains Mono', 'text-anchor': 'middle' }, rSvg, 'MAX 3.8G · MECO');
    el('svg:text', { x: '480', y: '254', fill: '#94a3b8', 'font-size': '16', 'font-family': 'JetBrains Mono', 'text-anchor': 'middle' }, rSvg, 'T+8.5 min (7.8 km/s)');
    const d1List = el('div', { style: { display: 'flex', flexDirection: 'column', gap: `${6 * sc}px` } }, D1);
    brief.chapters[0].points.forEach(pt => el('div', { style: { fontSize: `${18 * sc}px`, color: '#cbd5e1' } }, d1List, `▸ ${pt}`));

    // ---- 图解 2 (7.5-12.5s)：深空 360° 宇宙辐射与多层屏蔽剖面 ----
    const D2 = el('div', { style: { position: 'absolute', inset: `${24 * sc}px`, display: 'flex', flexDirection: 'column', justifyContent: 'space-between', opacity: '0' } }, diagPanel);
    el('div', { style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${14 * sc}px`, color: '#fb7185', fontWeight: '800' } }, D2, 'DIAGRAM 02 · OMNIDIRECTIONAL RADIATION');
    el('div', { style: { fontSize: `${28 * sc}px`, fontWeight: '900', marginTop: `${4 * sc}px` } }, D2, '深空 360° 宇宙射线与复合舱壁屏蔽');
    const radSvg = el('svg:svg', { viewBox: '0 0 560 270', style: { width: '100%', flex: '1', margin: `${8 * sc}px 0` } }, D2);
    // 多层航天器屏蔽舱（铝外壳 + 高氢水墙 + 乘员舱）
    el('svg:circle', { cx: '280', cy: '135', r: '78', fill: 'rgba(56,189,248,0.14)', stroke: '#38bdf8', 'stroke-width': '5', 'stroke-dasharray': '10 6' }, radSvg);
    el('svg:circle', { cx: '280', cy: '135', r: '56', fill: 'rgba(16,185,129,0.2)', stroke: '#34d399', 'stroke-width': '6' }, radSvg);
    el('svg:circle', { cx: '280', cy: '135', r: '34', fill: '#0f172a', stroke: '#e2e8f0', 'stroke-width': '2' }, radSvg);
    el('svg:text', { x: '280', y: '140', fill: '#f8fafc', 'font-size': '15', 'font-weight': '800', 'font-family': 'Noto Sans SC', 'text-anchor': 'middle' }, radSvg, '乘员舱');
    el('svg:text', { x: '435', y: '102', fill: '#38bdf8', 'font-size': '14', 'font-weight': '700', 'font-family': 'Noto Sans SC' }, radSvg, '外层复合铝壳');
    el('svg:text', { x: '435', y: '136', fill: '#34d399', 'font-size': '14', 'font-weight': '700', 'font-family': 'Noto Sans SC' }, radSvg, '高氢水墙屏蔽');
    const rays = Array.from({ length: 12 }, (_, i) => {
      const ang = (i / 12) * Math.PI * 2;
      const ln = el('svg:line', { stroke: '#fb7185', 'stroke-width': '3.5', 'stroke-linecap': 'round' }, radSvg);
      return { ln, ang };
    });
    const d2List = el('div', { style: { display: 'flex', flexDirection: 'column', gap: `${6 * sc}px` } }, D2);
    brief.chapters[1].points.forEach(pt => el('div', { style: { fontSize: `${18 * sc}px`, color: '#cbd5e1' } }, d2List, `▸ ${pt}`));

    // ---- 图解 3 (12.5-15.0s)：静音可读三点总结清单 ----
    const D3 = el('div', { style: { position: 'absolute', inset: `${24 * sc}px`, display: 'flex', flexDirection: 'column', justifyContent: 'center', gap: `${16 * sc}px`, opacity: '0' } }, diagPanel);
    el('div', { style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${15 * sc}px`, color: '#ffc21a', fontWeight: '800' } }, D3, 'KEY TAKEAWAYS · 静音可读总结');
    brief.summary.forEach((line, i) => {
      const row = el('div', {
        style: {
          padding: `${16 * sc}px ${20 * sc}px`, borderRadius: `${14 * sc}px`,
          background: 'rgba(255,255,255,0.06)', borderLeft: `${5 * sc}px solid #ffc21a`,
          fontSize: `${21 * sc}px`, fontWeight: '800', color: '#f8fafc',
        },
      }, D3, `0${i + 1} · ${line}`);
    });

    // 底部静音优先大字幕（含亮黄关键词块高亮！）
    const subWrap = el('div', {
      style: { position: 'absolute', left: `${padX}px`, right: `${padX}px`, bottom: `${(LAND ? 30 : 72) * sc}px`, display: 'flex', justifyContent: 'center', zIndex: '40' },
    });
    const subPill = el('div', {
      style: {
        padding: `${12 * sc}px ${26 * sc}px`, borderRadius: `${12 * sc}px`,
        background: 'rgba(5,8,16,0.9)', border: '1.5px solid rgba(255,194,26,0.45)',
        fontSize: `${(LAND ? 32 : 35) * sc}px`, fontWeight: '900', color: '#f8fafc', textAlign: 'center',
      },
    }, subWrap);
    el('div', { style: { position: 'absolute', right: `${24 * sc}px`, bottom: `${10 * sc}px`, fontSize: `${14 * sc}px`, color: 'rgba(148,163,184,0.62)' } }, STAGE, credits(A));

    return { A, sc, vid, vctx, talkCard, diagPanel, D1, D2, D3, gPath, rDot, rays, waveBars, subPill };
  },

  async draw(ctx, t, s) {
    const { sc, vid, vctx, talkCard, diagPanel, D1, D2, D3, gPath, rDot, rays, waveBars, subPill } = s;

    // 确定性映射两段真实口播原片时刻（与 assets.json 两段 talk.mp3 精确对齐）
    const vt = t < 7.5 ? clamp(0.05 + Math.max(0, t - 0.4), 0, 7.05) : clamp(14.25 + Math.max(0, t - 7.6), 14.25, 19.6);
    await vid.at(vt);
    vctx.drawImage(vid.el, 0, 0, 1280, 720);

    // 动态声波条随说话时刻起伏
    const talking = (t >= 0.4 && t <= 7.4) || (t >= 7.6 && t <= 12.95);
    waveBars.forEach((b, i) => {
      const h = talking ? 28 + 65 * Math.abs(Math.sin(t * 11 + i * 1.15)) : 18;
      b.style.height = `${h.toFixed(0)}%`;
    });

    // 2.0s-2.8s 平滑从全屏口播收束为「口播 + 知识图解」双分屏
    const split = eInOutCubic(inv(2.0, 2.8, t));
    if (LAND) {
      talkCard.style.width = `${(100 - 52 * split).toFixed(2)}%`;
      diagPanel.style.transform = `translate3d(${((1 - split) * 108).toFixed(2)}%, 0, 0)`;
    } else {
      talkCard.style.height = `${(100 - 55 * split).toFixed(2)}%`;
      diagPanel.style.transform = `translate3d(0, ${((1 - split) * 108).toFixed(2)}%, 0)`;
    }
    diagPanel.style.opacity = clamp(split * 1.4).toFixed(3);

    // 图解 1 / 图解 2 / 总结平滑交叠切换
    const v1 = eOutCubic(inv(2.3, 2.9, t)) * (1 - smooth(7.2, 7.7, t));
    const v2 = eOutCubic(inv(7.4, 7.9, t)) * (1 - smooth(12.2, 12.7, t));
    const v3 = eOutCubic(inv(12.4, 13.0, t));
    D1.style.opacity = v1.toFixed(3);
    D2.style.opacity = v2.toFixed(3);
    D3.style.opacity = v3.toFixed(3);

    // 图解 1 火箭过载曲线绘制
    const p1 = eOutCubic(inv(2.6, 5.2, t));
    gPath.setAttribute('stroke-dashoffset', String(Math.round(700 * (1 - p1))));
    rDot.setAttribute('opacity', clamp(inv(4.4, 4.9, t)).toFixed(2));

    // 图解 2 全向宇宙辐射粒子动态撞击屏蔽层弹开
    rays.forEach((r, i) => {
      const cyc = ((t * 0.9 + i * 0.17) % 1);
      const r0 = lerp(132, 82, cyc);
      const r1 = r0 + 26;
      r.ln.setAttribute('x1', (280 + Math.cos(r.ang) * r0).toFixed(1));
      r.ln.setAttribute('y1', (135 + Math.sin(r.ang) * r0).toFixed(1));
      r.ln.setAttribute('x2', (280 + Math.cos(r.ang) * r1).toFixed(1));
      r.ln.setAttribute('y2', (135 + Math.sin(r.ang) * r1).toFixed(1));
      r.ln.setAttribute('opacity', (1 - cyc * 0.6).toFixed(2));
    });

    // 静音可读关键词高亮字幕
    const cue = cueAt(s.A, t);
    subPill.style.opacity = cue ? '1' : '0';
    if (cue) {
      let html = cue.text;
      for (const kw of ['火箭', '宇宙辐射', '四面八方', '最大危险']) {
        html = html.replace(kw, `<span style="background:#ffc21a;color:#0b0e14;padding:1px 8px;border-radius:6px;margin:0 3px">${kw}</span>`);
      }
      subPill.innerHTML = html;
    }
  },
});
