// T-039 企业岗位 SOP 操作与纠错培训（5 镜高密度版）：
// 镜1 (0-2.2s) 全屏任务简报 + 四步门禁拓扑 → 镜2 (2.2-6.0s) 录屏微距 1.38× 聚焦步骤 1-2（快照+Diff白名单）→ 镜3 (6.0-8.6s) 灰度指标仪表放大 + 实时延迟曲线 → 镜4 (8.6-12.0s) 全屏红闪高危违规示范（--force 引发 502 4.82%）→ 镜5 (12.0-15.0s) 红绿正反双栏复盘 + JSON 一键重渲
scene({
  id: 'T-039',
  name: '企业岗位 SOP 操作与纠错培训',
  dur: 15,
  still: 10.2,
  dom: true,
  fonts: ['Noto Sans SC', 'JetBrains Mono'],

  async init() {
    const sc = SHORT / 1080;
    const A = await loadAssets();
    const [sopTxt, vid] = await Promise.all([
      loadText('sop_steps.json'),
      loadVideo('sop_console.mp4'),
    ]);
    const sop = JSON.parse(sopTxt);
    const vo = A.items.find(it => it.kind === '旁白') || {};
    const voAt = Number(vo.at || 0.35);
    const voLines = (vo.lines || []).map(l => ({ t0: voAt + l.t0, t1: voAt + l.t1, text: l.text }));

    STAGE.innerHTML = '';
    STAGE.style.background = 'radial-gradient(circle at 18% 15%, #162442 0%, #090e1a 56%, #050811 100%)';
    STAGE.style.fontFamily = '"Noto Sans SC", sans-serif';
    STAGE.style.color = '#f8fafc';
    STAGE.style.overflow = 'hidden';

    const padX = (LAND ? 50 : 32) * sc;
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
        background: '#10b981', color: '#052e16', fontFamily: '"JetBrains Mono", monospace',
        fontSize: `${13 * sc}px`, fontWeight: '900',
      },
    }, tl, 'SOP-OPS-204 · v2.4');
    el('div', { style: { fontSize: `${(LAND ? 23 : 21) * sc}px`, fontWeight: '900' } }, tl, sop.title);
    el('div', {
      style: {
        padding: `${5 * sc}px ${12 * sc}px`, borderRadius: '999px',
        background: 'rgba(56,189,248,0.14)', border: '1px solid rgba(56,189,248,0.4)',
        fontFamily: '"JetBrains Mono", monospace', fontSize: `${12 * sc}px`, color: '#7dd3fc', fontWeight: '800',
      },
    }, topBar, 'CONFIG-DRIVEN SOP');

    const stage = el('div', {
      style: {
        position: 'absolute', left: `${padX}px`, right: `${padX}px`,
        top: `${(LAND ? 88 : 148) * sc}px`, bottom: `${(LAND ? 120 : 196) * sc}px`,
        overflow: 'hidden',
      },
    });

    // ==================== 镜 1 (0-2.2s)：任务简报 + 四步门禁拓扑开场 ====================
    const s1 = el('div', {
      style: {
        position: 'absolute', inset: '0', borderRadius: `${20 * sc}px`,
        background: 'linear-gradient(155deg, rgba(16,25,46,0.96), rgba(8,12,24,0.98))',
        border: '1.5px solid rgba(16,185,129,0.45)', padding: `${(LAND ? 32 : 20) * sc}px`,
        display: 'flex', flexDirection: 'column', justifyContent: 'space-between', zIndex: '15',
      },
    }, stage);
    el('div', { style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${14 * sc}px`, color: '#34d399', fontWeight: '800' } }, s1, 'ENTERPRISE TRAINING · FOUR-GATE PRODUCTION RELEASE SOP');
    el('div', { style: { fontSize: `${(LAND ? 40 : 32) * sc}px`, fontWeight: '900', lineHeight: '1.25' } }, s1, '生产配置变更 4 步灰度核查标准流程');
    const gateRow = el('div', {
      style: { display: 'grid', gridTemplateColumns: LAND ? 'repeat(4, 1fr)' : 'repeat(2, 1fr)', gap: `${14 * sc}px` },
    }, s1);
    const gateCards = sop.steps.map(st => {
      const b = el('div', {
        style: { padding: `${16 * sc}px`, borderRadius: `${14 * sc}px`, background: 'rgba(15,23,42,0.9)', border: '1.5px solid rgba(56,189,248,0.35)' },
      }, gateRow);
      el('div', { style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${14 * sc}px`, fontWeight: '900', color: '#38bdf8' } }, b, `GATE ${st.n}`);
      el('div', { style: { fontSize: `${19 * sc}px`, fontWeight: '900', marginTop: `${6 * sc}px` } }, b, st.name);
      el('div', { style: { fontSize: `${12 * sc}px`, color: '#94a3b8', marginTop: `${6 * sc}px`, fontFamily: '"JetBrains Mono", monospace' } }, b, st.check);
      return b;
    });
    el('div', { style: { fontSize: `${14 * sc}px`, color: '#cbd5e1' } }, s1, '接下来进入真实 ReleaseGate 控制台录屏逐项实操 + 高危违规反例警示');

    // ==================== 镜 2 / 镜 3 / 镜 4 (2.2-12.0s)：录屏微距推镜 + 动态右侧辅助卡 ====================
    const sLive = el('div', {
      style: {
        position: 'absolute', inset: '0', display: 'grid',
        gridTemplateColumns: LAND ? '1.3fr 0.7fr' : '1fr', gridTemplateRows: LAND ? '1fr' : '1.05fr 0.95fr',
        gap: `${18 * sc}px`, opacity: '0',
      },
    }, stage);
    const scrCard = el('div', {
      style: {
        position: 'relative', borderRadius: `${18 * sc}px`, overflow: 'hidden',
        background: '#070b14', border: '2px solid rgba(56,189,248,0.45)',
        boxShadow: `0 ${24 * sc}px ${64 * sc}px rgba(0,0,0,0.6)`,
      },
    }, sLive);
    const vcan = el('canvas', { width: '960', height: '540', style: { width: '100%', height: '100%', objectFit: 'contain', background: '#0a0f1d', display: 'block' } }, scrCard);
    const vctx = vcan.getContext('2d');
    const recTag = el('div', {
      style: {
        position: 'absolute', right: `${14 * sc}px`, top: `${14 * sc}px`,
        padding: `${5 * sc}px ${12 * sc}px`, borderRadius: '999px',
        background: 'rgba(16,185,129,0.22)', border: '1px solid #10b981',
        fontFamily: '"JetBrains Mono", monospace', fontSize: `${12 * sc}px`, fontWeight: '900', color: '#6ee7b7',
      },
    }, scrCard, '● LIVE SCREEN RECORDING');
    const dangerStamp = el('div', {
      style: {
        position: 'absolute', left: '50%', top: '16%', transform: 'translateX(-50%) scale(1.6)',
        padding: `${10 * sc}px ${22 * sc}px`, borderRadius: `${10 * sc}px`,
        background: 'rgba(220,38,38,0.94)', color: '#fff', fontSize: `${(LAND ? 22 : 19) * sc}px`, fontWeight: '900',
        boxShadow: '0 12px 36px rgba(220,38,38,0.55)', opacity: '0', whiteSpace: 'nowrap',
      },
    }, scrCard, '⚠ 高危违规：跳过 Diff 直接 --force 推送');

    const sideBox = el('div', {
      style: {
        borderRadius: `${18 * sc}px`, background: 'linear-gradient(160deg, rgba(16,25,46,0.96), rgba(8,12,24,0.98))',
        border: '1.5px solid rgba(148,163,184,0.26)', padding: `${(LAND ? 20 : 14) * sc}px`,
        display: 'flex', flexDirection: 'column', justifyContent: 'space-between', gap: `${10 * sc}px`,
      },
    }, sLive);
    const stepList = el('div', { style: { display: 'flex', flexDirection: 'column', gap: `${8 * sc}px` } }, sideBox);
    const stepCards = sop.steps.map(st => {
      const c = el('div', {
        style: {
          padding: `${9 * sc}px ${12 * sc}px`, borderRadius: `${10 * sc}px`,
          background: 'rgba(15,23,42,0.82)', border: '1.5px solid rgba(148,163,184,0.22)',
          display: 'flex', alignItems: 'center', gap: `${10 * sc}px`,
        },
      }, stepList);
      const b = el('div', {
        style: {
          width: `${28 * sc}px`, height: `${28 * sc}px`, borderRadius: `${7 * sc}px`,
          background: '#1e293b', color: '#94a3b8', display: 'flex', alignItems: 'center', justifyContent: 'center',
          fontFamily: '"JetBrains Mono", monospace', fontSize: `${13 * sc}px`, fontWeight: '900', flexShrink: '0',
        },
      }, c, st.n);
      const tx = el('div', {}, c);
      el('div', { style: { fontSize: `${15 * sc}px`, fontWeight: '800' } }, tx, st.name);
      el('div', { style: { fontSize: `${11 * sc}px`, color: '#94a3b8', fontFamily: '"JetBrains Mono", monospace' } }, tx, st.check);
      return { c, b };
    });

    // 右下实时 5XX 错误率监控曲线 SVG（正常 0.01% 绿线 -> 镜 4 飙升至 4.82% 红峰！）
    const monBox = el('div', {
      style: { padding: `${10 * sc}px ${12 * sc}px`, borderRadius: `${12 * sc}px`, background: '#060a14', border: '1px solid #1e293b' },
    }, sideBox);
    const monH = el('div', { style: { display: 'flex', justifyContent: 'space-between', fontFamily: '"JetBrains Mono", monospace', fontSize: `${11 * sc}px`, marginBottom: `${4 * sc}px` } }, monBox);
    el('span', { style: { color: '#94a3b8' } }, monH, 'PROD 5XX ERROR MONITOR');
    const monVal = el('span', { style: { color: '#34d399', fontWeight: '900' } }, monH, '0.01% OK');
    const monSvg = el('svg:svg', { viewBox: '0 0 320 68', style: { width: '100%', height: `${54 * sc}px`, display: 'block' } }, monBox);
    const monPath = el('svg:path', { d: 'M 0 56 L 320 56', fill: 'none', stroke: '#10b981', 'stroke-width': '3' }, monSvg);

    // ==================== 镜 5 (12.0-15.0s)：全屏红绿双栏复盘 + JSON 一键重渲 ====================
    const s5 = el('div', {
      style: {
        position: 'absolute', inset: '0', display: 'grid',
        gridTemplateColumns: LAND ? '1fr 1fr' : '1fr', gridTemplateRows: LAND ? '1fr auto' : '1fr 1fr auto',
        gap: `${18 * sc}px`, opacity: '0', zIndex: '18',
      },
    }, stage);
    const wCard = el('div', {
      style: { borderRadius: `${18 * sc}px`, background: 'linear-gradient(155deg, rgba(127,29,29,0.45), rgba(15,23,42,0.96))', border: '2px solid #f43f5e', padding: `${(LAND ? 26 : 18) * sc}px`, display: 'flex', flexDirection: 'column', justifyContent: 'space-between' },
    }, s5);
    el('div', { style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${14 * sc}px`, fontWeight: '900', color: '#fda4af' } }, wCard, '✗ ANTI-PATTERN · 严禁违规操作');
    el('div', { style: { fontSize: `${(LAND ? 26 : 22) * sc}px`, fontWeight: '900' } }, wCard, sop.wrong_case.action);
    el('div', { style: { fontSize: `${16 * sc}px`, color: '#fecdd3', lineHeight: '1.5' } }, wCard, `直接后果：${sop.wrong_case.result}`);

    const rCard = el('div', {
      style: { borderRadius: `${18 * sc}px`, background: 'linear-gradient(155deg, rgba(6,78,59,0.5), rgba(15,23,42,0.96))', border: '2px solid #10b981', padding: `${(LAND ? 26 : 18) * sc}px`, display: 'flex', flexDirection: 'column', justifyContent: 'space-between' },
    }, s5);
    el('div', { style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${14 * sc}px`, fontWeight: '900', color: '#6ee7b7' } }, rCard, '✓ STANDARD SOP · 合规标准动作');
    el('div', { style: { fontSize: `${(LAND ? 26 : 22) * sc}px`, fontWeight: '900' } }, rCard, sop.right_case.action);
    el('div', { style: { fontSize: `${16 * sc}px`, color: '#a7f3d0', lineHeight: '1.5' } }, rCard, `验证结果：${sop.right_case.result}`);

    const foot5 = el('div', {
      style: {
        gridColumn: LAND ? 'span 2' : 'span 1', padding: `${12 * sc}px ${20 * sc}px`, borderRadius: `${12 * sc}px`,
        background: 'rgba(15,23,42,0.92)', border: '1px solid rgba(56,189,248,0.4)',
        display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: `${14 * sc}px`, color: '#bae6fd', fontWeight: '700',
      },
    }, s5);
    el('span', {}, foot5, '⚙ 制度或命令变更时，仅更新 sop_steps.json 即可一键重渲全员培训视频');
    el('span', { style: { fontFamily: '"JetBrains Mono", monospace', color: '#34d399' } }, foot5, 'SOP-OPS-204 v2.4');

    const capBar = el('div', {
      style: {
        position: 'absolute', left: `${padX}px`, right: `${padX}px`, bottom: `${(LAND ? 22 : 48) * sc}px`,
        padding: `${13 * sc}px ${22 * sc}px`, borderRadius: `${14 * sc}px`,
        background: 'rgba(9,14,28,0.92)', border: '1px solid rgba(148,163,184,0.28)',
        fontSize: `${(LAND ? 25 : 26) * sc}px`, fontWeight: '800', textAlign: 'center', color: '#f8fafc', zIndex: '30',
      },
    });

    this.ctx = { shotPill, s1, gateCards, sLive, scrCard, vcan, vctx, vid, recTag, dangerStamp, stepCards, monVal, monPath, s5, capBar, voLines };
  },

  async draw(ctx, t) {
    const s = this.ctx;
    const pLive = eInOutCubic(clamp((t - 2.0) / 0.45, 0, 1));
    const p5 = eInOutCubic(clamp((t - 11.8) / 0.45, 0, 1));

    s.s1.style.opacity = String(1 - pLive);
    s.s1.style.transform = `scale(${(1.0 + t * 0.014).toFixed(4)})`;
    s.sLive.style.opacity = String(pLive * (1 - p5));
    s.s5.style.opacity = String(p5);
    s.s5.style.transform = `scale(${(0.96 + p5 * 0.04 + Math.max(0, t - 12.0) * 0.008).toFixed(4)})`;

    if (t < 2.5) {
      s.gateCards.forEach((c, i) => {
        const gp = eOutCubic(clamp((t - (0.25 + i * 0.28)) / 0.4, 0, 1));
        c.style.opacity = String(gp);
        c.style.transform = `translateY(${((1 - gp) * 16).toFixed(1)}px)`;
      });
    }

    if (pLive > 0.01 && p5 < 0.99) {
      // 将 10s 真实录屏精确映射：2.2-6.0s 步1-2 | 6.0-8.6s 步3-4 | 8.6-12.0s 违规 --force
      const vt = t < 6.0 ? 0.8 + ((t - 2.2) / 3.8) * 3.4 : (t < 8.6 ? 4.2 + ((t - 6.0) / 2.6) * 3.2 : 7.8 + ((t - 8.6) / 3.4) * 2.1);
      const f = await videoAt(s.vid, Math.max(0, vt), { mode: 'clamp' });
      s.vctx.clearRect(0, 0, 960, 540);
      s.vctx.drawImage(f, 0, 0, 960, 540);

      // 动态局部微距运镜：镜2聚焦左上命令区，镜3聚焦底部指标，镜4全屏红框震荡聚焦违规告警
      if (t < 6.0) {
        const z = 1.12 + clamp((t - 2.2) / 3.8, 0, 1) * 0.16;
        s.vcan.style.transformOrigin = '58% 36%';
        s.vcan.style.transform = `scale(${z.toFixed(3)})`;
      } else if (t < 8.6) {
        const z = 1.16 + clamp((t - 6.0) / 2.6, 0, 1) * 0.18;
        s.vcan.style.transformOrigin = '64% 80%';
        s.vcan.style.transform = `scale(${z.toFixed(3)})`;
      } else {
        const z = 1.04 + 0.06 * Math.sin((t - 8.6) * 2.2);
        s.vcan.style.transformOrigin = '50% 50%';
        s.vcan.style.transform = `scale(${z.toFixed(3)})`;
      }

      const isErr = t >= 8.6;
      s.scrCard.style.borderColor = isErr ? '#f43f5e' : '#38bdf8';
      s.recTag.textContent = isErr ? '⚠ VIOLATION · 502 DRIFT SPIKE' : (t < 6.0 ? '● STEP 01-02 · DIFF CHECK' : '● STEP 03-04 · CANARY OK');
      s.recTag.style.background = isErr ? 'rgba(244,63,94,0.28)' : 'rgba(16,185,129,0.24)';
      s.recTag.style.borderColor = isErr ? '#f43f5e' : '#10b981';
      s.recTag.style.color = isErr ? '#fda4af' : '#6ee7b7';

      const dp = eOutCubic(clamp((t - 8.75) / 0.35, 0, 1));
      s.dangerStamp.style.opacity = String(dp);
      s.dangerStamp.style.transform = `translateX(-50%) scale(${(1.4 - dp * 0.4).toFixed(3)})`;

      s.stepCards.forEach((scard, idx) => {
        const done = t >= (2.8 + idx * 1.4);
        scard.c.style.borderColor = done ? '#10b981' : 'rgba(148,163,184,0.22)';
        scard.c.style.background = done ? 'rgba(16,185,129,0.14)' : 'rgba(15,23,42,0.82)';
        scard.b.style.background = done ? '#10b981' : '#1e293b';
        scard.b.style.color = done ? '#052e16' : '#94a3b8';
        scard.b.textContent = done ? '✓' : `0${idx + 1}`;
      });

      // 动态 5XX 错误率曲线
      let md = '';
      for (let x = 0; x <= 320; x += 10) {
        const spike = isErr && x > 180 ? Math.min(48, (x - 180) * 0.45) * (0.85 + 0.15 * Math.sin(t * 14 + x)) : 0;
        const y = 58 - spike - 2.5 * Math.abs(Math.sin(x * 0.08 + t * 4));
        md += (x === 0 ? `M ${x} ${y.toFixed(1)}` : ` L ${x} ${y.toFixed(1)}`);
      }
      s.monPath.setAttribute('d', md);
      s.monPath.setAttribute('stroke', isErr ? '#f43f5e' : '#10b981');
      s.monVal.textContent = isErr ? '4.82% ALERT!' : '0.01% OK';
      s.monVal.style.color = isErr ? '#fb7185' : '#34d399';
    }

    const pills = ['SHOT 01 · 四步拓扑', 'SHOT 02 · 快照与校验', 'SHOT 03 · 5% 灰度监测', 'SHOT 04 · 高危违规警示', 'SHOT 05 · 正反对照'];
    const bi = t < 2.2 ? 0 : t < 6.0 ? 1 : t < 8.6 ? 2 : t < 12.0 ? 3 : 4;
    s.shotPill.textContent = pills[bi];
    s.shotPill.style.background = bi === 3 ? '#f43f5e' : '#10b981';
    s.shotPill.style.color = bi === 3 ? '#fff' : '#052e16';

    const cur = s.voLines.find(l => t >= l.t0 - 0.1 && t <= l.t1 + 0.3) || s.voLines[s.voLines.length - 1];
    s.capBar.textContent = cur ? cur.text : '';
  },
});
