// T-031 软件功能发布录屏：Apple / Linear 级产品发布片，3D 透视俯仰飞入 Playwright 真实录制的高颜值 PulseBoard v2.4 工作台，智能 1.7x 光标聚焦与双环点击涟漪，收尾呈现双栏玻璃结果与能力边界
// 素材：录屏（Playwright 真实操作自建高颜值演示页）；数据（版本边界清单）；旁白（青水公开女声）；配乐 CC0
scene({
  id: 'T-031',
  name: '软件功能发布录屏',
  dur: 15,
  still: 6.8,
  dom: true,
  fonts: ['Noto Sans SC', 'JetBrains Mono'],

  async init() {
    const sc = SHORT / 1080;
    const A = await loadAssets();
    const rec = A.items.find(i => i.kind === '录屏');
    const clicks = rec.cursor.filter(p => p[3]).map(p => p[0]);
    const [notesTxt, v] = await Promise.all([
      loadText('release_notes.json'),
      loadVideo('screen.mp4'),
    ]);
    const notes = JSON.parse(notesTxt);

    STAGE.innerHTML = '';
    STAGE.style.background = 'radial-gradient(circle at 75% 18%, #1e1b4b 0%, #090e1c 52%, #04060d 100%)';
    STAGE.style.fontFamily = '"Noto Sans SC", sans-serif';
    STAGE.style.color = '#f8fafc';
    STAGE.style.overflow = 'hidden';

    const glow = el('div', {
      style: {
        position: 'absolute', inset: '-15%', pointerEvents: 'none',
        background: 'radial-gradient(circle at 50% 42%, rgba(99,102,241,0.22) 0%, rgba(34,211,238,0.08) 40%, transparent 70%)',
      },
    });
    el('div', {
      style: {
        position: 'absolute', inset: '0', pointerEvents: 'none',
        backgroundImage: `linear-gradient(rgba(99,102,241,0.065) 1px, transparent 1px), linear-gradient(90deg, rgba(99,102,241,0.065) 1px, transparent 1px)`,
        backgroundSize: `${58 * sc}px ${58 * sc}px`,
      },
    });

    const padX = (LAND ? 72 : 42) * sc;

    // 顶栏（步骤胶囊）
    const topBar = el('div', {
      style: {
        position: 'absolute', left: `${padX}px`, right: `${padX}px`, top: `${(LAND ? 36 : 66) * sc}px`,
        display: 'flex', justifyContent: 'space-between', alignItems: 'center', zIndex: '30',
      },
    });
    const stepBox = el('div', { style: { display: 'flex', alignItems: 'center', gap: `${14 * sc}px`, opacity: '0' } }, topBar);
    const stepNo = el('div', {
      style: {
        width: `${40 * sc}px`, height: `${40 * sc}px`, borderRadius: '50%',
        background: 'linear-gradient(135deg, #6366f1, #22d3ee)',
        display: 'flex', alignItems: 'center', justifyContent: 'center',
        fontFamily: '"JetBrains Mono", monospace', fontSize: `${20 * sc}px`, fontWeight: '800',
        boxShadow: '0 0 24px rgba(99,102,241,0.55)',
      },
    }, stepBox, '01');
    const stepTxt = el('div', { style: { fontSize: `${(LAND ? 28 : 30) * sc}px`, fontWeight: '900' } }, stepBox, '切换延迟诊断视图');

    if (LAND) {
      el('div', {
        style: {
          padding: `${7 * sc}px ${16 * sc}px`, borderRadius: '999px',
          background: 'rgba(99,102,241,0.18)', border: '1px solid rgba(129,140,248,0.45)',
          fontFamily: '"JetBrains Mono", monospace', fontSize: `${14 * sc}px`, color: '#c7d2fe', fontWeight: '700',
        },
      }, topBar, 'LIVE SCREENCAST · PULSEBOARD v2.4');
    }

    // ================= 1. 开场 Keynote 标题层 =================
    const hero = el('div', {
      style: {
        position: 'absolute', inset: '0', display: 'flex', flexDirection: 'column',
        alignItems: 'center', justifyContent: 'center', textAlign: 'center', zIndex: '25',
        padding: `0 ${padX}px`,
      },
    });
    el('div', {
      style: {
        padding: `${8 * sc}px ${20 * sc}px`, borderRadius: '999px',
        background: 'rgba(16,185,129,0.16)', border: '1px solid rgba(52,211,153,0.45)',
        fontFamily: '"JetBrains Mono", monospace', fontSize: `${18 * sc}px`, color: '#6ee7b7', fontWeight: '700', letterSpacing: '0.08em',
      },
    }, hero, `RELEASE ${notes.version} · PRODUCT DEMO`);
    el('div', {
      style: {
        fontSize: `${(LAND ? 92 : 76) * sc}px`, fontWeight: '900', marginTop: `${18 * sc}px`, letterSpacing: '-0.03em',
        background: 'linear-gradient(135deg, #ffffff 0%, #c7d2fe 55%, #38bdf8 100%)',
        webkitBackgroundClip: 'text', backgroundClip: 'text', color: 'transparent',
      },
    }, hero, 'PulseBoard 延迟诊断台');
    el('div', {
      style: { fontSize: `${(LAND ? 28 : 26) * sc}px`, color: '#94a3b8', marginTop: `${16 * sc}px`, fontWeight: '500' },
    }, hero, '真实功能录屏 · 分位数慢查询定位 · 本地诊断快照导出');

    // ================= 2. 3D 浏览器录屏舞台 =================
    const vp = el('div', {
      style: { position: 'absolute', inset: '0', perspective: `${1500 * sc}px`, perspectiveOrigin: '50% 48%' },
    });
    const winW = (LAND ? 1560 : 990) * sc;
    const barH = 44 * sc;
    const vidH = winW * 9 / 16;
    const win = el('div', {
      style: {
        position: 'absolute', left: `${(W - winW) / 2}px`,
        top: `${LAND ? (H - vidH - barH) / 2 + 12 * sc : H * 0.27}px`,
        width: `${winW}px`, height: `${vidH + barH}px`,
        borderRadius: `${20 * sc}px`, background: '#0f172a',
        border: '1.5px solid rgba(148,163,184,0.28)',
        boxShadow: `0 ${44 * sc}px ${110 * sc}px rgba(0,0,0,0.72), 0 0 0 1px rgba(99,102,241,0.18)`,
        overflow: 'hidden', display: 'flex', flexDirection: 'column', opacity: '0',
      },
    }, vp);

    const bbar = el('div', {
      style: {
        height: `${barH}px`, background: '#162035', borderBottom: '1px solid rgba(148,163,184,0.14)',
        display: 'flex', alignItems: 'center', padding: `0 ${18 * sc}px`, position: 'relative',
      },
    }, win);
    ['#ff5f57', '#febc2e', '#28c840'].forEach(c => el('span', { style: { width: `${12 * sc}px`, height: `${12 * sc}px`, borderRadius: '50%', background: c, marginRight: `${9 * sc}px` } }, bbar));
    el('div', {
      style: {
        position: 'absolute', left: '50%', transform: 'translateX(-50%)',
        padding: `${5 * sc}px ${28 * sc}px`, borderRadius: `${8 * sc}px`,
        background: '#0a101f', border: '1px solid rgba(148,163,184,0.14)',
        fontFamily: '"JetBrains Mono", monospace', fontSize: `${14 * sc}px`, color: '#94a3b8',
      },
    }, bbar, 'app.pulseboard.local/diagnostics · v2.4.0');

    // 确定性视频画面画布（逐帧 drawImage 裁切放大）+ 矢量光标层
    const screenBox = el('div', { style: { position: 'relative', width: `${winW}px`, height: `${vidH}px`, overflow: 'hidden', background: '#050811' } }, win);
    const vcan = el('canvas', { width: '1280', height: '720', style: { width: '100%', height: '100%', display: 'block' } }, screenBox);
    const vctx = vcan.getContext('2d');

    const ripple1 = el('div', {
      style: { position: 'absolute', borderRadius: '50%', border: `${3 * sc}px solid #38bdf8`, pointerEvents: 'none', opacity: '0', transform: 'translate(-50%,-50%)' },
    }, screenBox);
    const ripple2 = el('div', {
      style: { position: 'absolute', borderRadius: '50%', border: `${2 * sc}px solid #a78bfa`, pointerEvents: 'none', opacity: '0', transform: 'translate(-50%,-50%)' },
    }, screenBox);

    const cursorEl = el('div', {
      style: { position: 'absolute', pointerEvents: 'none', zIndex: '10', filter: 'drop-shadow(0 6px 12px rgba(0,0,0,0.65))' },
    }, screenBox);
    cursorEl.innerHTML = `<svg width="${32 * sc}" height="${36 * sc}" viewBox="0 0 24 28"><path d="M2 2L2 23L8 17.5L12.5 26L16 24L11.5 15.5L19.5 15.5Z" fill="#ffffff" stroke="#0f172a" stroke-width="2" stroke-linejoin="round"/></svg>`;

    // ================= 3. 收尾双栏毛玻璃结果与能力边界卡 =================
    const endOverlay = el('div', {
      style: {
        position: 'absolute', left: `${padX}px`, right: `${padX}px`,
        top: `${(LAND ? 150 : 240) * sc}px`, bottom: `${(LAND ? 140 : 230) * sc}px`,
        display: 'grid', gridTemplateColumns: LAND ? '1fr 1fr' : '1fr', gap: `${24 * sc}px`,
        alignContent: 'center', zIndex: '28', opacity: '0',
      },
    });
    const resCard = el('div', {
      style: {
        padding: `${32 * sc}px`, borderRadius: `${22 * sc}px`,
        background: 'rgba(15,23,42,0.92)', border: '1.5px solid rgba(52,211,153,0.5)',
        boxShadow: `0 ${30 * sc}px ${80 * sc}px rgba(0,0,0,0.65)`,
      },
    }, endOverlay);
    el('div', { style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${15 * sc}px`, color: '#34d399', fontWeight: '700' } }, resCard, 'VERIFIED OUTPUT · 实测扫描结果');
    el('div', { style: { fontSize: `${32 * sc}px`, fontWeight: '900', marginTop: `${10 * sc}px`, color: '#f8fafc' } }, resCard, '24,800 行日志巡检完成');
    el('div', { style: { fontSize: `${21 * sc}px`, color: '#fda4af', marginTop: `${16 * sc}px`, fontWeight: '700' } }, resCard, '• 定位 1 处慢查询：report-agg-03 (P95 = 142 ms)');
    el('div', { style: { fontSize: `${20 * sc}px`, color: '#cbd5e1', marginTop: `${10 * sc}px` } }, resCard, '• 其余 3 个服务节点延迟均在基线 ≤ 60 ms 内');
    el('div', { style: { fontSize: `${20 * sc}px`, color: '#6ee7b7', marginTop: `${10 * sc}px` } }, resCard, '• 已导出离线快照 pulseboard-v2.4.0-diag.json');

    const bndCard = el('div', {
      style: {
        padding: `${32 * sc}px`, borderRadius: `${22 * sc}px`,
        background: 'rgba(15,23,42,0.92)', border: '1.5px solid rgba(251,191,36,0.55)',
        boxShadow: `0 ${30 * sc}px ${80 * sc}px rgba(0,0,0,0.65)`,
      },
    }, endOverlay);
    el('div', { style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${15 * sc}px`, color: '#fbbf24', fontWeight: '700' } }, bndCard, 'EXPLICIT BOUNDARIES · 能力边界声明');
    el('div', { style: { fontSize: `${32 * sc}px`, fontWeight: '900', marginTop: `${10 * sc}px`, color: '#fef3c7' } }, bndCard, '透明边界 · 不编造压测指标');
    notes.boundaries.forEach(bd => {
      el('div', { style: { fontSize: `${20 * sc}px`, color: '#e2e8f0', marginTop: `${12 * sc}px`, lineHeight: '1.45' } }, bndCard, `• ${bd}`);
    });

    // 字幕与署名
    const subWrap = el('div', {
      style: { position: 'absolute', left: `${padX}px`, right: `${padX}px`, bottom: `${(LAND ? 30 : 70) * sc}px`, display: 'flex', justifyContent: 'center', zIndex: '40' },
    });
    const subPill = el('div', {
      style: {
        padding: `${11 * sc}px ${26 * sc}px`, borderRadius: `${12 * sc}px`,
        background: 'rgba(7,11,22,0.88)', border: '1px solid rgba(148,163,184,0.24)',
        fontSize: `${(LAND ? 30 : 34) * sc}px`, fontWeight: '700', color: '#f8fafc', textAlign: 'center',
      },
    }, subWrap);
    el('div', { style: { position: 'absolute', right: `${26 * sc}px`, bottom: `${12 * sc}px`, fontSize: `${14 * sc}px`, color: 'rgba(148,163,184,0.6)' } }, STAGE, credits(A));

    return { A, sc, cur: rec.cursor, clicks, v, vctx, winW, vidH, glow, hero, win, stepBox, stepNo, stepTxt, cursorEl, ripple1, ripple2, endOverlay, subPill };
  },

  async draw(ctx, t, s) {
    const { sc, cur, clicks, v, vctx, winW, vidH, glow, hero, win, stepBox, stepNo, stepTxt, cursorEl, ripple1, ripple2, endOverlay, subPill } = s;

    glow.style.transform = `translate3d(${Math.sin(t * 0.5) * 55 * sc}px, ${Math.cos(t * 0.4) * 35 * sc}px, 0)`;

    // 1. 开场标题缩放淡出
    const hIn = eOutCubic(inv(0, 0.55, t));
    const hOut = 1 - smooth(1.45, 2.05, t);
    hero.style.opacity = (hIn * hOut).toFixed(3);
    hero.style.transform = `scale(${lerp(0.94, 1.06, inv(0, 2.05, t))})`;

    // 2. 浏览器窗口 3D 俯仰入场 -> 聚焦 -> 退后虚化
    const wIn = eOutCubic(inv(1.6, 2.4, t));
    const wEnd = smooth(11.8, 12.5, t);
    const rx = lerp(11, 0, wIn) + lerp(0, 7.5, wEnd) + Math.sin(t * 0.7) * 0.6;
    const ry = lerp(-7, 0, wIn) + lerp(0, 3.0, wEnd) + Math.cos(t * 0.5) * 0.8;
    const wScale = lerp(0.9, 1.0, wIn) * lerp(1.0, 0.90, wEnd);
    win.style.opacity = wIn.toFixed(3);
    win.style.transform = `scale(${wScale.toFixed(4)}) rotateX(${rx.toFixed(2)}deg) rotateY(${ry.toFixed(2)}deg)`;
    win.style.filter = wEnd > 0.01 ? `brightness(${lerp(1, 0.36, wEnd).toFixed(2)}) blur(${(wEnd * 4).toFixed(1)}px)` : 'none';

    // 3. 录屏确定性取帧 + 智能 1.7x 聚焦缩放
    const rt = clamp(t - 1.85, 0, v.dur - 0.05);
    await v.at(rt);
    let idx = cur.findIndex(p => p[0] > rt);
    if (idx < 1) idx = idx < 0 ? cur.length - 1 : 1;
    const a = cur[idx - 1], b = cur[idx];
    const k = clamp((rt - a[0]) / Math.max(1e-3, b[0] - a[0]));
    const mx = lerp(a[1], b[1], k), my = lerp(a[2], b[2], k);

    const near = Math.max(0, ...clicks.map(c => 1 - smooth(0.25, 1.2, Math.abs(rt - c))));
    const z = 1 + 0.70 * near;
    const cx = clamp(mx, 0.5 / z, 1 - 0.5 / z);
    const cy = clamp(my, 0.5 / z, 1 - 0.5 / z);
    const sw = v.w / z, sh = v.h / z;
    vctx.clearRect(0, 0, 1280, 720);
    vctx.drawImage(v.el, (cx - 0.5 / z) * v.w, (cy - 0.5 / z) * v.h, sw, sh, 0, 0, 1280, 720);

    // 光标与双环点击涟漪
    const px = ((mx - cx) * z + 0.5) * winW;
    const py = ((my - cy) * z + 0.5) * vidH;
    cursorEl.style.left = `${px}px`;
    cursorEl.style.top = `${py}px`;
    let activeRipple = -1;
    for (const c of clicks) {
      const d = rt - c;
      if (d >= 0 && d < 0.75) { activeRipple = d / 0.75; break; }
    }
    if (activeRipple >= 0) {
      const r1 = (16 + 110 * activeRipple) * sc;
      const r2 = (8 + 75 * activeRipple) * sc;
      ripple1.style.left = `${px}px`; ripple1.style.top = `${py}px`;
      ripple1.style.width = `${r1}px`; ripple1.style.height = `${r1}px`;
      ripple1.style.opacity = (1 - activeRipple).toFixed(3);
      ripple2.style.left = `${px}px`; ripple2.style.top = `${py}px`;
      ripple2.style.width = `${r2}px`; ripple2.style.height = `${r2}px`;
      ripple2.style.opacity = (0.85 * (1 - activeRipple)).toFixed(3);
    } else {
      ripple1.style.opacity = '0'; ripple2.style.opacity = '0';
    }

    // 步骤胶囊
    const STEPS = ['切换「延迟诊断」视图', '一键巡检定位慢查询', '导出本地诊断快照'];
    const doneCnt = clicks.filter(c => rt >= c - 0.55).length;
    const st = Math.min(STEPS.length - 1, doneCnt);
    stepBox.style.opacity = (wIn * (1 - wEnd)).toFixed(3);
    stepNo.textContent = `0${st + 1}`;
    stepTxt.textContent = STEPS[st];

    // 4. 收尾双栏毛玻璃卡
    const eo = eOutBack(inv(12.0, 12.8, t), 1.15);
    endOverlay.style.opacity = clamp(inv(12.0, 12.5, t)).toFixed(3);
    endOverlay.style.transform = `translate3d(0, ${(1 - clamp(eo)) * 36 * sc}px, 0)`;

    const cue = cueAt(s.A, t);
    subPill.style.opacity = cue ? '1' : '0';
    if (cue) subPill.textContent = cue.text;
  },
});
