// T-033 实物使用与对比测评：暗铝双机展台对峙，导入无标轻薄本与平板手写笔多视角去底图与微距图，通过 CSS 3D 镜头推拉呈现展台对峙、激光卡尺厚度实测、CSV 客观五维横评与双栏适用人群/局限建议
// 素材：照片（维护者自有实物多视角图）；数据（同条件模拟实测参数）；旁白（青水精英青年公开音色）；配乐 CC0
scene({
  id: 'T-033',
  name: '实物使用与对比测评',
  dur: 15,
  still: 5.4,
  dom: true,
  fonts: ['Noto Sans SC', 'JetBrains Mono'],

  async init() {
    const sc = SHORT / 1080;
    const A = await loadAssets();
    const specs = parseCSV(await loadText('compare_specs.csv'));

    STAGE.innerHTML = '';
    STAGE.style.background = 'radial-gradient(circle at 22% 35%, #231d19 0%, #0d1118 46%, #070a10 100%)';
    STAGE.style.fontFamily = '"Noto Sans SC", sans-serif';
    STAGE.style.color = '#f8fafc';
    STAGE.style.overflow = 'hidden';

    // 左右双色影棚氛围光（左香槟暖金 / 右冷灰冰蓝）
    const glowL = el('div', {
      style: {
        position: 'absolute', left: '-10%', top: '10%', width: '55%', height: '80%', pointerEvents: 'none',
        background: 'radial-gradient(circle, rgba(217,170,115,0.18) 0%, transparent 65%)',
      },
    });
    const glowR = el('div', {
      style: {
        position: 'absolute', right: '-10%', top: '10%', width: '55%', height: '80%', pointerEvents: 'none',
        background: 'radial-gradient(circle, rgba(56,189,248,0.16) 0%, transparent 65%)',
      },
    });

    const padX = (LAND ? 72 : 42) * sc;
    const topBar = el('div', {
      style: {
        position: 'absolute', left: `${padX}px`, right: `${padX}px`, top: `${(LAND ? 36 : 62) * sc}px`,
        display: 'flex', justifyContent: 'space-between', alignItems: 'center', zIndex: '30',
      },
    });
    const hLeft = el('div', {}, topBar);
    el('div', { style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${14 * sc}px`, color: '#d4a373', letterSpacing: '0.12em', fontWeight: '700' } }, hLeft, 'HARDWARE COMPARISON · SAME-CONDITION BENCH');
    el('div', { style: { fontSize: `${(LAND ? 34 : 34) * sc}px`, fontWeight: '900', marginTop: `${3 * sc}px` } }, hLeft, '轻薄本 vs 平板+手写笔 · 实物横评');

    const phaseTag = el('div', {
      style: {
        padding: `${7 * sc}px ${16 * sc}px`, borderRadius: '999px',
        background: 'rgba(255,255,255,0.08)', border: '1px solid rgba(255,255,255,0.2)',
        fontFamily: '"JetBrains Mono", monospace', fontSize: `${14 * sc}px`, color: '#e2e8f0', fontWeight: '700',
      },
    }, topBar, '01 / 04 · 外观对峙');

    // 3D 摄像机舞台
    const vp = el('div', { style: { position: 'absolute', inset: '0', perspective: `${1500 * sc}px` } });
    const cam = el('div', { style: { position: 'absolute', inset: '0', transformStyle: 'preserve-3d' } }, vp);
    const stageTop = (LAND ? 132 : 182) * sc;
    const stageBot = (LAND ? 124 : 194) * sc;
    const mkL = () => el('div', {
      style: {
        position: 'absolute', left: `${padX}px`, right: `${padX}px`,
        top: `${stageTop}px`, bottom: `${stageBot}px`,
        display: 'flex', flexDirection: 'column', justifyContent: 'center',
      },
    }, cam);

    // ================= 1. 双机 3D 展台对峙 =================
    const L1 = mkL();
    const vsGrid = el('div', {
      style: {
        position: 'relative', display: 'grid', gridTemplateColumns: LAND ? '1fr 1fr' : '1fr',
        gap: `${26 * sc}px`, height: '100%', alignItems: 'center',
      },
    }, L1);
    const mkStageCard = (title, sub, imgFile, accent, tag) => {
      const c = el('div', {
        style: {
          height: '100%', borderRadius: `${24 * sc}px`, padding: `${28 * sc}px`,
          background: 'linear-gradient(160deg, rgba(22,27,38,0.92), rgba(11,14,22,0.88))',
          border: `1.5px solid ${accent}44`, boxShadow: `0 ${30 * sc}px ${80 * sc}px rgba(0,0,0,0.6)`,
          display: 'flex', flexDirection: 'column', justifyContent: 'space-between', alignItems: 'center',
          position: 'relative', overflow: 'hidden',
        },
      }, vsGrid);
      const top = el('div', { style: { width: '100%', display: 'flex', justifyContent: 'space-between', alignItems: 'center' } }, c);
      el('div', { style: { fontSize: `${26 * sc}px`, fontWeight: '900', color: '#f8fafc' } }, top, title);
      el('div', { style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${15 * sc}px`, color: accent, padding: `${4 * sc}px ${12 * sc}px`, borderRadius: '999px', background: `${accent}1c`, border: `1px solid ${accent}55`, fontWeight: '700' } }, top, tag);
      const img = el('img', {
        src: asset(imgFile),
        style: {
          maxWidth: '82%', maxHeight: LAND ? '68%' : '58%', objectFit: 'contain',
          filter: `drop-shadow(0 ${28 * sc}px ${36 * sc}px rgba(0,0,0,0.75))`,
        },
      }, c);
      el('div', { style: { fontSize: `${19 * sc}px`, color: '#cbd5e1', fontWeight: '600' } }, c, sub);
      return { c, img };
    };
    const pLap = mkStageCard('轻薄金属本 Pro', '1,240 g · 11.3 mm · 14.5 h 续航', 'laptop_34.png', '#e5b887', 'A · LAPTOP');
    const pTab = mkStageCard('平板 + 压感手写笔', '615 g · 5.3 mm · 10.2 h 续航', 'tablet_front.png', '#38bdf8', 'B · TABLET');
    const vsBadge = el('div', {
      style: {
        position: 'absolute', left: '50%', top: '50%', transform: 'translate(-50%,-50%)',
        width: `${76 * sc}px`, height: `${76 * sc}px`, borderRadius: '50%',
        background: 'linear-gradient(135deg, #f8fafc, #94a3b8)', color: '#090d16',
        fontFamily: '"JetBrains Mono", monospace', fontSize: `${28 * sc}px`, fontWeight: '900',
        display: 'flex', alignItems: 'center', justifyContent: 'center',
        boxShadow: `0 0 0 ${6 * sc}px #0b0e14, 0 ${16 * sc}px ${40 * sc}px rgba(0,0,0,0.75)`, zIndex: '10',
      },
    }, vsGrid, 'VS');

    // ================= 2. 侧面激光卡尺厚度实测 + 微距工艺特写 =================
    const L2 = mkL();
    const detGrid = el('div', {
      style: {
        display: 'grid', gridTemplateColumns: LAND ? '1fr 1fr' : '1fr', gap: `${24 * sc}px`, height: '100%',
      },
    }, L2);
    const mkDetailCol = (name, sideFile, macroFile, mmTxt, ratioPct, accent) => {
      const col = el('div', {
        style: {
          borderRadius: `${22 * sc}px`, background: 'rgba(16,20,30,0.92)',
          border: `1.5px solid ${accent}44`, padding: `${22 * sc}px`,
          display: 'grid', gridTemplateRows: 'auto minmax(0, 1fr) minmax(0, 1.15fr)', gap: `${14 * sc}px`,
          boxShadow: `0 ${26 * sc}px ${70 * sc}px rgba(0,0,0,0.55)`, overflow: 'hidden', minHeight: '0',
        },
      }, detGrid);
      const hdr = el('div', { style: { display: 'flex', justifyContent: 'space-between', alignItems: 'baseline' } }, col);
      el('div', { style: { fontSize: `${24 * sc}px`, fontWeight: '900' } }, hdr, name);
      el('div', { style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${28 * sc}px`, fontWeight: '800', color: accent } }, hdr, mmTxt);

      // 侧面轮廓 + 激光卡尺线
      const sideBox = el('div', {
        style: {
          position: 'relative', borderRadius: `${14 * sc}px`, background: 'rgba(255,255,255,0.04)',
          border: '1px solid rgba(148,163,184,0.16)', display: 'flex', alignItems: 'center', justifyContent: 'center',
          padding: `${14 * sc}px`, overflow: 'hidden', minHeight: '0',
        },
      }, col);
      el('img', { src: asset(sideFile), style: { maxWidth: '84%', maxHeight: '78%', objectFit: 'contain', filter: 'drop-shadow(0 12px 24px rgba(0,0,0,0.7))' } }, sideBox);
      const calBar = el('div', {
        style: {
          position: 'absolute', left: `${18 * sc}px`, bottom: `${12 * sc}px`, right: `${18 * sc}px`,
          height: `${6 * sc}px`, background: 'rgba(148,163,184,0.2)', borderRadius: '99px', overflow: 'hidden',
        },
      }, sideBox);
      const calFill = el('div', { style: { height: '100%', width: '0%', background: accent, borderRadius: '99px' } }, calBar);

      // 微距特写
      const macBox = el('div', {
        style: {
          position: 'relative', borderRadius: `${14 * sc}px`, overflow: 'hidden',
          border: `1px solid ${accent}44`, minHeight: '0',
        },
      }, col);
      const macImg = el('img', { src: asset(macroFile), style: { width: '100%', height: '100%', objectFit: 'cover' } }, macBox);
      el('div', {
        style: {
          position: 'absolute', left: `${14 * sc}px`, bottom: `${12 * sc}px`,
          padding: `${5 * sc}px ${12 * sc}px`, borderRadius: `${8 * sc}px`,
          background: 'rgba(7,10,16,0.82)', fontFamily: '"JetBrains Mono", monospace',
          fontSize: `${14 * sc}px`, color: '#e2e8f0',
        },
      }, macBox, 'MACRO · 机身与接口工艺微距');
      return { calFill, macImg, ratioPct };
    };
    const dLap = mkDetailCol('轻薄本 · 实测厚度', 'laptop_side.png', 'laptop_macro.jpg', '11.3 mm', 100, '#e5b887');
    const dTab = mkDetailCol('平板+笔 · 实测厚度', 'tablet_side.png', 'tablet_macro.jpg', '5.3 mm (-53%)', 47, '#38bdf8');

    // ================= 3. CSV 驱动客观六维对比表 =================
    const L3 = mkL();
    const specCard = el('div', {
      style: {
        borderRadius: `${22 * sc}px`, background: 'rgba(16,20,30,0.94)',
        border: '1px solid rgba(148,163,184,0.22)', padding: `${28 * sc}px ${32 * sc}px`,
        boxShadow: `0 ${30 * sc}px ${80 * sc}px rgba(0,0,0,0.6)`,
        display: 'flex', flexDirection: 'column', gap: `${14 * sc}px`,
      },
    }, L3);
    const shdr = el('div', { style: { display: 'grid', gridTemplateColumns: '1.1fr 1.1fr 1.1fr 1.2fr', paddingBottom: `${10 * sc}px`, borderBottom: '1px solid rgba(148,163,184,0.2)', fontSize: `${17 * sc}px`, color: '#94a3b8', fontWeight: '700' } }, specCard);
    ['测评维度', '轻薄金属本', '平板 + 手写笔', '同条件测试说明'].forEach(t => el('div', {}, shdr, t));

    const specRows = specs.map(r => {
      const row = el('div', {
        style: {
          display: 'grid', gridTemplateColumns: '1.1fr 1.1fr 1.1fr 1.2fr', alignItems: 'center',
          padding: `${13 * sc}px ${14 * sc}px`, borderRadius: `${12 * sc}px`,
          background: 'rgba(255,255,255,0.03)', border: '1px solid rgba(148,163,184,0.1)',
          opacity: '0',
        },
      }, specCard);
      el('div', { style: { fontSize: `${20 * sc}px`, fontWeight: '800', color: '#f8fafc' } }, row, r.metric);
      const lapWin = r.winner === 'laptop';
      el('div', { style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${20 * sc}px`, fontWeight: lapWin ? '800' : '500', color: lapWin ? '#fcd34d' : '#94a3b8' } }, row, `${lapWin ? '✓ ' : ''}${r.laptop}`);
      el('div', { style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${20 * sc}px`, fontWeight: !lapWin ? '800' : '500', color: !lapWin ? '#38bdf8' : '#94a3b8' } }, row, `${!lapWin ? '✓ ' : ''}${r.tablet}`);
      el('div', { style: { fontSize: `${16 * sc}px`, color: '#cbd5e1' } }, row, r.note);
      return row;
    });

    // ================= 4. 双栏适用人群与局限建议卡 =================
    const L4 = mkL();
    const verdGrid = el('div', {
      style: { display: 'grid', gridTemplateColumns: LAND ? '1fr 1fr' : '1fr', gap: `${24 * sc}px` },
    }, L4);
    const mkVerd = (title, accent, fitList, limTxt) => {
      const c = el('div', {
        style: {
          borderRadius: `${22 * sc}px`, padding: `${30 * sc}px`,
          background: 'linear-gradient(180deg, rgba(22,27,38,0.95), rgba(12,16,24,0.92))',
          border: `1.5px solid ${accent}66`, boxShadow: `0 ${28 * sc}px ${80 * sc}px rgba(0,0,0,0.6)`,
        },
      }, verdGrid);
      el('div', { style: { fontSize: `${28 * sc}px`, fontWeight: '900', color: accent } }, c, title);
      fitList.forEach(f => el('div', { style: { fontSize: `${21 * sc}px`, color: '#f1f5f9', marginTop: `${14 * sc}px`, fontWeight: '600' } }, c, `✓ ${f}`));
      el('div', {
        style: {
          marginTop: `${22 * sc}px`, padding: `${12 * sc}px ${16 * sc}px`, borderRadius: `${10 * sc}px`,
          background: 'rgba(244,63,94,0.14)', border: '1px solid rgba(244,63,94,0.4)',
          fontSize: `${18 * sc}px`, color: '#fecdd3', fontWeight: '600',
        },
      }, c, `局限提示：${limTxt}`);
      return c;
    };
    const vLap = mkVerd('选轻薄本 Pro · 生产力优先', '#fcd34d', ['重度代码编译、多窗口办公与双外接屏', '14.5 小时本地长续航，无需外配键盘套'], '整机 1,240 g，手持阅览与手绘批注不如平板灵活');
    const vTab = mkVerd('选平板 + 手写笔 · 轻便创作', '#38bdf8', ['5.3 mm 超薄与 615 g 极轻随身携带', '低延迟压感笔，开箱适合手绘、PDF 批注'], '多任务桌面生态与物理接口受限，加键盘后重量接近轻薄本');

    // 字幕与署名
    const subWrap = el('div', {
      style: { position: 'absolute', left: `${padX}px`, right: `${padX}px`, bottom: `${(LAND ? 28 : 66) * sc}px`, display: 'flex', justifyContent: 'center', zIndex: '40' },
    });
    const subPill = el('div', {
      style: {
        padding: `${11 * sc}px ${26 * sc}px`, borderRadius: `${12 * sc}px`,
        background: 'rgba(7,10,16,0.88)', border: '1px solid rgba(148,163,184,0.24)',
        fontSize: `${(LAND ? 29 : 33) * sc}px`, fontWeight: '700', color: '#f8fafc', textAlign: 'center',
      },
    }, subWrap);
    el('div', { style: { position: 'absolute', right: `${24 * sc}px`, bottom: `${10 * sc}px`, fontSize: `${14 * sc}px`, color: 'rgba(148,163,184,0.6)' } }, STAGE, credits(A));

    return { A, sc, glowL, glowR, cam, phaseTag, L1, L2, L3, L4, pLap, pTab, vsBadge, dLap, dTab, specRows, vLap, vTab, subPill };
  },

  draw(ctx, t, s) {
    const { sc, glowL, glowR, cam, phaseTag, L1, L2, L3, L4, pLap, pTab, vsBadge, dLap, dTab, specRows, vLap, vTab, subPill } = s;

    glowL.style.transform = `translate3d(${Math.sin(t * 0.6) * 34 * sc}px, ${Math.cos(t * 0.5) * 20 * sc}px, 0)`;
    glowR.style.transform = `translate3d(${-Math.sin(t * 0.6) * 34 * sc}px, ${-Math.cos(t * 0.5) * 20 * sc}px, 0)`;

    const cs = keyAt([
      [0.0,  { s: 1.06, rx: 5.0, ry: -3.0 }],
      [3.5,  { s: 1.00, rx: 0.0, ry: 1.0 }],
      [4.4,  { s: 1.04, rx: 2.5, ry: -2.0 }],
      [7.4,  { s: 1.00, rx: 0.0, ry: 0.5 }],
      [8.2,  { s: 1.03, rx: 1.8, ry: 1.5 }],
      [11.4, { s: 1.00, rx: 0.0, ry: -0.8 }],
      [12.2, { s: 1.04, rx: 2.0, ry: 0.8 }],
      [15.0, { s: 1.00, rx: 0.0, ry: 0.0 }],
    ], t);
    cam.style.transform = `scale(${cs.s}) rotateX(${cs.rx}deg) rotateY(${cs.ry}deg)`;

    const vis = (a, b, c, d) => eOutCubic(inv(a, b, t)) * (1 - smooth(c, d, t));
    const v1 = vis(0.0, 0.55, 3.5, 4.1);
    const v2 = vis(3.6, 4.2, 7.3, 7.9);
    const v3 = vis(7.4, 8.0, 11.3, 11.9);
    const v4 = eOutCubic(inv(11.4, 12.1, t));

    [L1, L2, L3, L4].forEach((L, idx) => {
      const v = [v1, v2, v3, v4][idx];
      L.style.opacity = v.toFixed(3);
      L.style.transform = `translate3d(0, ${(1 - v) * 30 * sc}px, 0)`;
    });

    const act = t < 3.8 ? 0 : t < 7.6 ? 1 : t < 11.6 ? 2 : 3;
    phaseTag.textContent = ['01 / 04 · 外观对峙', '02 / 04 · 厚度与微距', '03 / 04 · 客观参数表', '04 / 04 · 选购建议与局限'][act];

    // 1. 实物悬浮微动
    const bob = Math.sin(t * 2.4) * 9 * sc;
    pLap.img.style.transform = `translate3d(0, ${bob}px, 0) scale(${lerp(0.92, 1.0, eOutCubic(inv(0, 1.0, t)))})`;
    pTab.img.style.transform = `translate3d(0, ${-bob}px, 0) scale(${lerp(0.92, 1.0, eOutCubic(inv(0.15, 1.15, t)))})`;
    const vsP = eOutBack(inv(0.35, 0.95, t), 1.5);
    vsBadge.style.transform = `translate(-50%,-50%) scale(${clamp(vsP)})`;

    // 2. 卡尺厚度进度与微距缓慢推镜
    const p2 = eOutCubic(inv(4.0, 5.4, t));
    dLap.calFill.style.width = `${dLap.ratioPct * p2}%`;
    dTab.calFill.style.width = `${dTab.ratioPct * p2}%`;
    const mz = lerp(1.0, 1.14, clamp(inv(3.8, 7.6, t)));
    dLap.macImg.style.transform = `scale(${mz.toFixed(4)})`;
    dTab.macImg.style.transform = `scale(${mz.toFixed(4)})`;

    // 3. 参数表逐行滑入
    specRows.forEach((r, i) => {
      const rp = eOutCubic(inv(7.7 + i * 0.22, 8.35 + i * 0.22, t));
      r.style.opacity = rp.toFixed(3);
      r.style.transform = `translate3d(${(1 - rp) * 32 * sc}px, 0, 0)`;
    });

    // 4. 双栏建议卡入场
    const vp1 = eOutBack(inv(11.6, 12.4, t), 1.15);
    const vp2 = eOutBack(inv(11.85, 12.65, t), 1.15);
    vLap.style.transform = `translate3d(${(1 - clamp(vp1)) * -36 * sc}px, 0, 0)`;
    vTab.style.transform = `translate3d(${(1 - clamp(vp2)) * 36 * sc}px, 0, 0)`;

    const cue = cueAt(s.A, t);
    subPill.style.opacity = cue ? '1' : '0';
    if (cue) subPill.textContent = cue.text;
  },
});
