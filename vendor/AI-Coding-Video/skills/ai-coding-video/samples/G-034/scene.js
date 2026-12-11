// G-034 原创二维动漫连续叙事：《海风信使》——先展示原创角色三视图与表情设定表，再连续切入海滨石阶远景、海岸木桥追拍动漫视频与落日近景特写
// 素材：生图（角色设定表 + 远景帧 + 夕阳近景帧）；生视频（参考图生视频中景奔跑动画）；语音合成（少女公开音色独白）；配乐 CC0
scene({
  id: 'G-034',
  name: '原创二维动漫连续叙事',
  dur: 15,
  still: 6.8,
  dom: true,
  fonts: ['Noto Sans SC', 'Noto Serif SC', 'JetBrains Mono'],

  async init() {
    const sc = SHORT / 1080;
    const A = await loadAssets();
    const [imgSheet, imgWide, vidMid, imgClose] = await Promise.all([
      loadImage('char_sheet.jpg'),
      loadImage('shot1_wide.jpg'),
      loadVideo('shot2_mid.mp4'),
      loadImage('shot3_close.jpg'),
    ]);

    const voItem = A.items.find(it => it.kind === '语音合成') || {};
    const voAt = Number(voItem.at || 0.45);
    const voLines = (voItem.lines && voItem.lines.length)
      ? voItem.lines.map(l => ({ t0: voAt + l.t0, t1: voAt + l.t1, text: l.text }))
      : [
          { t0: 0.4, t1: 2.9, text: '系紧珊瑚红围巾，海风信使出发！' },
          { t0: 2.9, t1: 6.2, text: '沿着海滨石阶一路向下' },
          { t0: 6.2, t1: 10.6, text: '跃过洒满阳光的海岸木桥' },
          { t0: 10.6, t1: 14.6, text: '在日落之前，把这封迟到的约定送到你手里' },
        ];

    function drawCover(ctx, src, cw, ch, zoom, dx, dy) {
      const sw = src.videoWidth || src.naturalWidth || src.width || 1280;
      const sh = src.videoHeight || src.naturalHeight || src.height || 720;
      const scale = Math.max(cw / sw, ch / sh) * zoom;
      const dw = sw * scale, dh = sh * scale;
      ctx.drawImage(src, (cw - dw) / 2 + dx, (ch - dh) / 2 + dy, dw, dh);
    }

    STAGE.innerHTML = '';
    STAGE.style.background = 'linear-gradient(155deg, #10192c 0%, #1c2841 52%, #131c2e 100%)';
    STAGE.style.fontFamily = '"Noto Sans SC", sans-serif';
    STAGE.style.color = '#f8fafc';
    STAGE.style.overflow = 'hidden';

    // 主动漫视口（横屏全幅影院；竖屏上部 64% 居中大画框 + 上下编辑信息栏）
    const viewBox = el('div', {
      style: {
        position: 'absolute',
        left: LAND ? '0' : `${26 * sc}px`,
        right: LAND ? '0' : `${26 * sc}px`,
        top: LAND ? '0' : `${164 * sc}px`,
        bottom: LAND ? '0' : `${310 * sc}px`,
        borderRadius: LAND ? '0' : `${22 * sc}px`,
        overflow: 'hidden',
        background: '#f5efe3',
        boxShadow: LAND ? 'none' : `0 ${26 * sc}px ${72 * sc}px rgba(0,0,0,0.58)`,
        border: LAND ? 'none' : '2px solid rgba(255,255,255,0.22)',
      },
    });

    const cw = LAND ? 1280 : 720, ch = LAND ? 720 : 940;
    const can = el('canvas', {
      width: String(cw), height: String(ch),
      style: { width: '100%', height: '100%', display: 'block' },
    }, viewBox);
    const ctx = can.getContext('2d');

    // 开场设定卡装饰标签（0-2.7s 显示色卡与角色名，切镜后淡出）
    const sheetOverlay = el('div', {
      style: {
        position: 'absolute',
        left: `${(LAND ? 40 : 20) * sc}px`,
        bottom: `${(LAND ? 112 : 18) * sc}px`,
        padding: `${10 * sc}px ${16 * sc}px`,
        borderRadius: `${12 * sc}px`,
        background: 'rgba(20, 31, 56, 0.86)',
        backdropFilter: 'blur(10px)',
        border: '1px solid rgba(255,255,255,0.2)',
        display: 'flex', alignItems: 'center', gap: `${14 * sc}px`,
      },
    }, viewBox);
    const sTxt = el('div', {}, sheetOverlay);
    el('div', {
      style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${12 * sc}px`, fontWeight: '800', color: '#fb7185', letterSpacing: '0.08em' },
    }, sTxt, 'CHARACTER SHEET · 角色定妆设定');
    el('div', {
      style: { fontSize: `${21 * sc}px`, fontWeight: '900', color: '#fff', marginTop: `${2 * sc}px` },
    }, sTxt, '海风信使 · 凪 (NAGI)');
    const swatches = el('div', { style: { display: 'flex', gap: `${6 * sc}px` } }, sheetOverlay);
    ['#1E325C', '#F05D4E', '#F6EFE2', '#38BDF8'].forEach(hex => {
      el('div', {
        style: {
          width: `${18 * sc}px`, height: `${18 * sc}px`, borderRadius: '999px',
          background: hex, border: '2px solid rgba(255,255,255,0.85)',
        },
      }, swatches);
    });

    // 中景漫画速度线 SVG（6.1-10.8s 奔跑跳跃镜头叠入）
    const speedSvg = el('svg:svg', {
      viewBox: '0 0 1280 720', preserveAspectRatio: 'none',
      style: { position: 'absolute', inset: '0', width: '100%', height: '100%', pointerEvents: 'none', opacity: '0' },
    }, viewBox);
    const speedLines = Array.from({ length: 22 }, (_, i) => {
      const ang = (i / 22) * Math.PI * 2;
      const r1 = 440 + (i % 3) * 55;
      const r2 = 860;
      const ln = el('svg:line', {
        x1: String(640 + Math.cos(ang) * r1), y1: String(360 + Math.sin(ang) * r1 * 0.62),
        x2: String(640 + Math.cos(ang) * r2), y2: String(360 + Math.sin(ang) * r2 * 0.62),
        stroke: 'rgba(255,255,255,0.72)', 'stroke-width': i % 3 === 0 ? '3.5' : '1.8', 'stroke-linecap': 'round',
      }, speedSvg);
      return { ln, ang, r1, r2, phase: i * 0.9 };
    });

    // 落日特写飘落光斑与花瓣 SVG（10.8-15.0s）
    const petalSvg = el('svg:svg', {
      viewBox: '0 0 1280 720', preserveAspectRatio: 'none',
      style: { position: 'absolute', inset: '0', width: '100%', height: '100%', pointerEvents: 'none', opacity: '0' },
    }, viewBox);
    const petals = Array.from({ length: 20 }, (_, i) => {
      const cx0 = (i * 173 + 90) % 1280;
      const cy0 = (i * 97) % 720;
      const isBokeh = i % 3 === 0;
      const node = el('svg:ellipse', {
        cx: String(cx0), cy: String(cy0),
        rx: isBokeh ? String(10 + (i % 4) * 5) : '9',
        ry: isBokeh ? String(10 + (i % 4) * 5) : '5',
        fill: isBokeh ? 'rgba(255, 224, 150, 0.42)' : 'rgba(255, 198, 186, 0.78)',
      }, petalSvg);
      return { node, cx0, cy0, sx: -52 - (i % 4) * 18, sy: 34 + (i % 5) * 14, rot: i * 25 };
    });

    // 切镜白闪层
    const flash = el('div', {
      style: { position: 'absolute', inset: '0', background: '#fff7eb', opacity: '0', pointerEvents: 'none' },
    }, viewBox);

    // 片尾番剧落版印章（12.4-15.0s 浮现）
    const titleStamp = el('div', {
      style: {
        position: 'absolute',
        right: `${(LAND ? 46 : 24) * sc}px`,
        top: `${(LAND ? 42 : 24) * sc}px`,
        padding: `${14 * sc}px ${22 * sc}px`,
        borderRadius: `${14 * sc}px`,
        background: 'rgba(18, 25, 44, 0.78)',
        backdropFilter: 'blur(12px)',
        border: '1px solid rgba(251, 191, 36, 0.5)',
        textAlign: 'right',
        opacity: '0',
      },
    }, viewBox);
    el('div', {
      style: { fontFamily: '"Noto Serif SC", serif', fontSize: `${(LAND ? 30 : 26) * sc}px`, fontWeight: '900', color: '#fef3c7', letterSpacing: '0.12em' },
    }, titleStamp, '《海风信使》');
    el('div', {
      style: { fontSize: `${13 * sc}px`, fontWeight: '600', color: '#fcd34d', marginTop: `${4 * sc}px`, letterSpacing: '0.06em' },
    }, titleStamp, '原创二维动漫 · 角色连续叙事');

    // 顶部/右上分镜指示条
    const hudBar = el('div', {
      style: {
        position: 'absolute',
        left: `${(LAND ? 40 : 28) * sc}px`,
        right: `${(LAND ? 40 : 28) * sc}px`,
        top: `${(LAND ? 34 : 46) * sc}px`,
        display: 'flex', justifyContent: 'space-between', alignItems: 'center',
        zIndex: '20', pointerEvents: 'none',
      },
    });
    const hudPill = el('div', {
      style: {
        padding: `${7 * sc}px ${16 * sc}px`, borderRadius: '999px',
        background: 'rgba(15, 23, 42, 0.78)', backdropFilter: 'blur(10px)',
        border: '1px solid rgba(255,255,255,0.2)',
        fontFamily: '"JetBrains Mono", monospace', fontSize: `${(LAND ? 15 : 16) * sc}px`, fontWeight: '800', color: '#f8fafc',
      },
    }, hudBar, 'SHEET · 角色设定表');
    const beatDots = el('div', {
      style: {
        display: 'flex', gap: `${8 * sc}px`, padding: `${7 * sc}px ${14 * sc}px`,
        borderRadius: '999px', background: 'rgba(15,23,42,0.72)', border: '1px solid rgba(255,255,255,0.16)',
      },
    }, hudBar);
    const stepLabels = ['设定', '远景', '中景', '近景'];
    const stepEls = stepLabels.map(lb => el('div', {
      style: {
        padding: `${2 * sc}px ${10 * sc}px`, borderRadius: '999px',
        fontSize: `${13 * sc}px`, fontWeight: '800', color: '#94a3b8',
      },
    }, beatDots, lb));

    // 底部动漫字幕条
    const capWrap = el('div', {
      style: {
        position: 'absolute',
        left: `${(LAND ? 88 : 34) * sc}px`,
        right: `${(LAND ? 88 : 34) * sc}px`,
        bottom: `${(LAND ? 36 : 74) * sc}px`,
        display: 'flex', flexDirection: 'column', alignItems: 'center', gap: `${12 * sc}px`,
        zIndex: '20',
      },
    });
    const capPill = el('div', {
      style: {
        padding: `${12 * sc}px ${26 * sc}px`,
        borderRadius: `${14 * sc}px`,
        background: 'rgba(12, 18, 34, 0.80)',
        backdropFilter: 'blur(12px)',
        border: '1px solid rgba(255,255,255,0.18)',
        fontSize: `${(LAND ? 28 : 30) * sc}px`, fontWeight: '800',
        lineHeight: '1.38', textAlign: 'center', color: '#ffffff',
        boxShadow: `0 ${12 * sc}px ${32 * sc}px rgba(0,0,0,0.45)`,
      },
    }, capWrap, '');
    if (!LAND) {
      el('div', {
        style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${13 * sc}px`, color: '#94a3b8', letterSpacing: '0.06em' },
      }, capWrap, 'SAME CHARACTER SHEET · 3-SHOT CONTINUITY');
    }

    this.ctx = {
      imgSheet, imgWide, vidMid, imgClose, ctx, cw, ch, drawCover,
      sheetOverlay, speedSvg, speedLines, petalSvg, petals, flash,
      titleStamp, hudPill, stepEls, capPill, voLines,
    };
  },

  async draw(ctx, t) {
    const s = this.ctx;
    // 4 段分镜节拍：
    // 0.0 - 2.75s : 角色三视图设定表（慢推与轻平移）
    // 2.75 - 6.15s: Cut 01 远景建立（海滨石阶）
    // 6.15 - 10.8s: Cut 02 中景追拍（海岸木桥奔跑视频 + 漫画速度线）
    // 10.8 - 15.0s: Cut 03 近景特写（落日微笑 + 飘落光斑与落版）
    const t1 = 2.85, t2 = 5.05, t3 = 8.95;
    s.ctx.clearRect(0, 0, s.cw, s.ch);

    let stageIdx = 0;
    if (t < t1) {
      stageIdx = 0;
      const p = clamp(t / t1, 0, 1);
      // 横屏完整呈现三视图留出干净纸边，竖屏从全身缓慢平移至表情三联特写
      s.ctx.fillStyle = '#f5efe3';
      s.ctx.fillRect(0, 0, s.cw, s.ch);
      if (LAND) {
        const z = 0.94 + p * 0.055;
        const dw = s.cw * z, dh = s.ch * z;
        s.ctx.drawImage(s.imgSheet, (s.cw - dw) / 2, (s.ch - dh) / 2 - 8, dw, dh);
      } else {
        s.drawCover(s.ctx, s.imgSheet, s.cw, s.ch, 0.96 + p * 0.06, (0.35 - p) * 240, 0);
      }
      s.sheetOverlay.style.opacity = String(1 - clamp((t - (t1 - 0.35)) / 0.35, 0, 1));
      s.speedSvg.style.opacity = '0';
      s.petalSvg.style.opacity = '0';
      s.hudPill.textContent = 'SHEET · 角色三视图锚定';
    } else if (t < t2) {
      stageIdx = 1;
      const p = clamp((t - t1) / (t2 - t1), 0, 1);
      s.drawCover(s.ctx, s.imgWide, s.cw, s.ch, 1.02 + p * 0.10, -p * 26, -p * 16);
      s.sheetOverlay.style.opacity = '0';
      s.speedSvg.style.opacity = '0';
      s.petalSvg.style.opacity = '0';
      s.hudPill.textContent = 'CUT 01 · 远景建立 · 海滨石阶';
    } else if (t < t3) {
      stageIdx = 2;
      const lt = t - t2;
      const p = clamp(lt / (t3 - t2), 0, 1);
      const f = await videoAt(s.vidMid, lt, { speed: 1.2 });
      s.drawCover(s.ctx, f, s.cw, s.ch, 1.03 + p * 0.06, (p - 0.5) * 18, 0);
      s.sheetOverlay.style.opacity = '0';
      s.speedSvg.style.opacity = String(0.32 + 0.16 * Math.sin(t * 14));
      for (const sl of s.speedLines) {
        const pulse = ((t * 4.5 + sl.phase) % 1);
        const rStart = sl.r1 + pulse * 60;
        sl.ln.setAttribute('x1', (640 + Math.cos(sl.ang) * rStart).toFixed(1));
        sl.ln.setAttribute('y1', (360 + Math.sin(sl.ang) * rStart * 0.62).toFixed(1));
      }
      s.petalSvg.style.opacity = '0';
      s.hudPill.textContent = 'CUT 02 · 中景追拍 · 海岸木桥';
    } else {
      stageIdx = 3;
      const lt = t - t3;
      const p = clamp(lt / (15 - t3), 0, 1);
      s.drawCover(s.ctx, s.imgClose, s.cw, s.ch, 1.01 + p * 0.09, -p * 14, -p * 8);
      s.sheetOverlay.style.opacity = '0';
      s.speedSvg.style.opacity = '0';
      s.petalSvg.style.opacity = String(clamp(lt / 0.6, 0, 1));
      for (const pt of s.petals) {
        const x = ((pt.cx0 + lt * pt.sx) % 1340 + 1340) % 1340 - 30;
        const y = ((pt.cy0 + lt * pt.sy) % 780 + 780) % 780 - 30;
        const ang = pt.rot + lt * 45;
        pt.node.setAttribute('cx', x.toFixed(1));
        pt.node.setAttribute('cy', y.toFixed(1));
        pt.node.setAttribute('transform', `rotate(${ang.toFixed(1)} ${x.toFixed(1)} ${y.toFixed(1)})`);
      }
      s.hudPill.textContent = 'CUT 03 · 近景特写 · 落日收束';
    }

    // 镜头切换瞬间的柔和动漫闪白
    let fl = 0;
    for (const cut of [t1, t2, t3]) {
      const dist = Math.abs(t - cut);
      if (dist < 0.18) fl = Math.max(fl, (1 - dist / 0.18) * 0.55);
    }
    s.flash.style.opacity = String(fl);

    // 顶部四阶段指示灯
    s.stepEls.forEach((node, idx) => {
      const on = idx === stageIdx;
      node.style.background = on ? '#f05d4e' : 'transparent';
      node.style.color = on ? '#ffffff' : (idx < stageIdx ? '#cbd5e1' : '#64748b');
    });

    // 片尾落版印章（11.6s 淡入）
    s.titleStamp.style.opacity = String(eInOutCubic(clamp((t - 11.6) / 0.65, 0, 1)));

    // 同步独白字幕
    const cur = s.voLines.find(l => t >= l.t0 - 0.1 && t <= l.t1 + 0.35) || s.voLines[s.voLines.length - 1];
    s.capPill.textContent = cur ? cur.text : '';
    s.capPill.style.opacity = (cur && t >= 0.25) ? '1' : '0';
  },
});
