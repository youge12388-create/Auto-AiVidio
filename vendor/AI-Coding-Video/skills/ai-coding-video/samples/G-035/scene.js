// G-035 数字人口播与知识图解：原创写实数字人讲师两段首尾衔接音画同生口播（0-8s + 8-15s），直接使用视频原声对白实现完全口型同步，开场全屏钩子并常驻 AI 数字人合成标识，随后优雅收束为双分屏展开 Transformer 自注意力机制（Q/K/V 词元矩阵与加权贝塞尔连线）动态 SVG 图解与三步总结卡
// 素材：生图（数字人形象参考图）；生视频（两段首尾衔接音画同生口播）；原声（直接抽自生成视频）；配乐 CC0
scene({
  id: 'G-035',
  name: '数字人口播与知识图解',
  dur: 15,
  still: 10.6,
  dom: true,
  fonts: ['Noto Sans SC', 'JetBrains Mono'],

  async init() {
    const sc = SHORT / 1080;
    const [vid1, vid2] = await Promise.all([
      loadVideo('avatar_p1.mp4'),
      loadVideo('avatar_p2.mp4'),
    ]);

    // 按两段原声音轨实测语音波形谷值精确对齐的字幕节拍
    const voLines = [
      { t0: 0.35, t1: 2.8, text: '大模型如何抓准句子重点？' },
      { t0: 2.8, t1: 7.8, text: '自注意力机制会为每个词生成 Q / K / V 三个向量' },
      { t0: 8.0, t1: 10.75, text: '再用点积加权把高分连线锁定到“街道”' },
      { t0: 10.75, t1: 12.5, text: '瞬间完成语义消歧' },
      { t0: 12.5, t1: 14.95, text: '本讲师由 AI 数字人合成' },
    ];

    const keywords = ['自注意力', 'Q / K / V', '点积', '权重', '街道', '语义消歧', 'AI 数字人', '人工智能'];
    function highlightLine(text) {
      let out = text.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
      for (const kw of keywords) {
        out = out.split(kw).join(`<span style="color:#ffc21a;font-weight:900;">${kw}</span>`);
      }
      return out;
    }

    function drawCover(ctx, src, cw, ch, zoom) {
      const sw = src.videoWidth || src.naturalWidth || 960;
      const sh = src.videoHeight || src.naturalHeight || 540;
      const scale = Math.max(cw / sw, ch / sh) * zoom;
      const dw = sw * scale, dh = sh * scale;
      // 稍微偏向中上部保留头部完整构图
      ctx.drawImage(src, (cw - dw) / 2, (ch - dh) * 0.34, dw, dh);
    }

    STAGE.innerHTML = '';
    STAGE.style.background = 'radial-gradient(circle at 82% 16%, #182a4e 0%, #0a1020 55%, #050812 100%)';
    STAGE.style.fontFamily = '"Noto Sans SC", sans-serif';
    STAGE.style.color = '#f8fafc';
    STAGE.style.overflow = 'hidden';

    const padX = (LAND ? 52 : 34) * sc;

    // 顶栏：黄色核心问题钩子
    const topBar = el('div', {
      style: {
        position: 'absolute', left: `${padX}px`, right: `${padX}px`, top: `${(LAND ? 28 : 46) * sc}px`,
        display: 'flex', flexDirection: 'row',
        justifyContent: 'flex-start', alignItems: 'center',
        gap: `${10 * sc}px`, zIndex: '30',
      },
    });
    el('div', {
      style: {
        padding: `${8 * sc}px ${18 * sc}px`, borderRadius: `${10 * sc}px`,
        background: 'linear-gradient(90deg, #ffc21a, #fbbf24)', color: '#090e1a',
        fontSize: `${(LAND ? 24 : 25) * sc}px`, fontWeight: '900',
        boxShadow: `0 ${10 * sc}px ${28 * sc}px rgba(255,194,26,0.28)`,
      },
    }, topBar, '大模型如何抓准句子重点？');

    // 主分屏舞台
    const mainTop = (LAND ? 98 : 124) * sc;
    const mainBot = (LAND ? 132 : 206) * sc;
    const stageWrap = el('div', {
      style: {
        position: 'absolute', left: `${padX}px`, right: `${padX}px`,
        top: `${mainTop}px`, bottom: `${mainBot}px`, overflow: 'hidden',
      },
    });

    // 数字人口播窗（开场 100% 全屏 -> 2.3s 丝滑收束到左侧 44% / 上方 42%）
    const avCard = el('div', {
      style: {
        position: 'absolute', left: '0', top: '0', width: '100%', height: '100%',
        borderRadius: `${20 * sc}px`, overflow: 'hidden',
        border: '1.5px solid rgba(148,163,184,0.3)',
        boxShadow: `0 ${24 * sc}px ${64 * sc}px rgba(0,0,0,0.55)`,
        background: '#080d1a', zIndex: '10',
      },
    }, stageWrap);
    const vcan = el('canvas', {
      width: '1280', height: '720',
      style: { width: '100%', height: '100%', objectFit: 'cover', objectPosition: '50% 16%', display: 'block', transformOrigin: '50% 24%' },
    }, avCard);
    const vctx = vcan.getContext('2d');

    // 数字人讲师铭牌 + 动态声波
    const spkBar = el('div', {
      style: {
        position: 'absolute', left: `${16 * sc}px`, right: `${16 * sc}px`, bottom: `${16 * sc}px`,
        display: 'flex', justifyContent: 'space-between', alignItems: 'center',
        padding: `${9 * sc}px ${16 * sc}px`, borderRadius: `${12 * sc}px`,
        background: 'rgba(6, 10, 22, 0.78)', backdropFilter: 'blur(10px)',
        border: '1px solid rgba(255,255,255,0.14)',
      },
    }, avCard);
    el('div', { style: { fontSize: `${16 * sc}px`, fontWeight: '700', color: '#f1f5f9' } }, spkBar, 'AI 讲师 · 顾晚（数字人）');
    const waveBox = el('div', { style: { display: 'flex', alignItems: 'center', gap: `${4 * sc}px`, height: `${20 * sc}px` } }, spkBar);
    const waveBars = Array.from({ length: 7 }, () => el('div', {
      style: { width: `${4 * sc}px`, height: '35%', borderRadius: '99px', background: '#38bdf8' },
    }, waveBox));

    // 右侧 / 下方知识图解白板（2.3s 展开）
    const diagCard = el('div', {
      style: {
        position: 'absolute',
        right: '0', bottom: '0',
        top: LAND ? '0' : 'auto', left: LAND ? 'auto' : '0',
        width: LAND ? '53.5%' : '100%', height: LAND ? '100%' : '55.5%',
        borderRadius: `${20 * sc}px`,
        background: 'linear-gradient(155deg, rgba(16, 27, 52, 0.96), rgba(9, 14, 28, 0.96))',
        border: '1.5px solid rgba(56, 189, 248, 0.36)',
        padding: `${(LAND ? 24 : 20) * sc}px`,
        boxShadow: `0 ${24 * sc}px ${64 * sc}px rgba(0,0,0,0.5)`,
        overflow: 'hidden', opacity: '0',
      },
    }, stageWrap);

    // ---- 图解 A (2.3-12.1s)：Transformer Self-Attention 动态 SVG ----
    const diagA = el('div', {
      style: { position: 'absolute', inset: `${(LAND ? 24 : 20) * sc}px`, display: 'flex', flexDirection: 'column', justifyContent: 'space-between' },
    }, diagCard);
    const dHead = el('div', {}, diagA);
    el('div', {
      style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${13 * sc}px`, fontWeight: '800', color: '#38bdf8', letterSpacing: '0.06em' },
    }, dHead, 'DIAGRAM · SELF-ATTENTION MECHANISM');
    el('div', {
      style: { fontSize: `${(LAND ? 26 : 24) * sc}px`, fontWeight: '900', color: '#ffffff', marginTop: `${4 * sc}px` },
    }, dHead, '自注意力：用 Q / K / V 权重锁定“它”指代谁');

    // SVG 画布：6 个词元 + Q/K/V 芯片 + 加权贝塞尔连线 + 底部融合结果条
    const svg = el('svg:svg', {
      viewBox: '0 0 600 320',
      style: { width: '100%', flex: '1', minHeight: '0', margin: `${4 * sc}px 0` },
    }, diagA);
    const defs = el('svg:defs', {}, svg);
    const grad = el('svg:linearGradient', { id: 'attHot', x1: '0%', y1: '0%', x2: '100%', y2: '0%' }, defs);
    el('svg:stop', { offset: '0%', 'stop-color': '#38bdf8' }, grad);
    el('svg:stop', { offset: '100%', 'stop-color': '#ffc21a' }, grad);

    const tokens = [
      { word: '它', x: 64, role: 'Query', w: 0.04, hot: false, isQ: true },
      { word: '没能', x: 162, role: 'Key', w: 0.02, hot: false },
      { word: '穿过', x: 260, role: 'Key', w: 0.02, hot: false },
      { word: '街道', x: 358, role: 'Key★', w: 0.78, hot: true },
      { word: '因为', x: 456, role: 'Key', w: 0.02, hot: false },
      { word: '太窄', x: 546, role: 'Key', w: 0.12, hot: false },
    ];

    // 贝塞尔注意力弧线（从“它”连向其余 5 个词）
    const arcs = [];
    const scoreLabels = [];
    tokens.forEach((tk, i) => {
      if (i === 0) return;
      const mx = (tokens[0].x + tk.x) / 2;
      const archY = tk.hot ? 22 : (64 + (i % 2) * 20);
      const dStr = `M ${tokens[0].x} 138 Q ${mx} ${archY} ${tk.x} 138`;
      const path = el('svg:path', {
        d: dStr, fill: 'none',
        stroke: tk.hot ? 'url(#attHot)' : (tk.w > 0.1 ? '#38bdf8' : 'rgba(148,163,184,0.4)'),
        'stroke-width': tk.hot ? '6.5' : (tk.w > 0.1 ? '3.2' : '1.6'),
        'stroke-linecap': 'round',
        'stroke-dasharray': '520', 'stroke-dashoffset': '520',
      }, svg);
      arcs.push({ path, tk });
      if (tk.hot || tk.w >= 0.12) {
        const lbl = el('svg:text', {
          x: String(mx), y: String(tk.hot ? 54 : 88),
          fill: tk.hot ? '#ffc21a' : '#7dd3fc',
          'font-size': tk.hot ? '22' : '16', 'font-weight': '900',
          'font-family': 'JetBrains Mono', 'text-anchor': 'middle', opacity: '0',
        }, svg, tk.w.toFixed(2));
        scoreLabels.push({ lbl, tk });
      }
    });

    // 沿主注意力弧线（它 -> 街道）流动的亮光脉冲珠，保证画面持续有生命力
    const pulseDot = el('svg:circle', {
      cx: '64', cy: '138', r: '7', fill: '#ffffff', stroke: '#ffc21a', 'stroke-width': '3', opacity: '0',
    }, svg);

    // 词元方框 + Q/K/V 向量芯片 + Softmax 柱条
    const tokenBoxes = [];
    const qkvGroup = el('svg:g', { opacity: '0' }, svg);
    const barFills = [];
    tokens.forEach((tk) => {
      const g = el('svg:g', {}, svg);
      const rect = el('svg:rect', {
        x: String(tk.x - 38), y: '138', width: '76', height: '48', rx: '10',
        fill: tk.isQ ? 'rgba(56,189,248,0.22)' : 'rgba(30,41,59,0.9)',
        stroke: tk.isQ ? '#38bdf8' : 'rgba(148,163,184,0.38)', 'stroke-width': tk.isQ ? '2.5' : '1.5',
      }, g);
      el('svg:text', {
        x: String(tk.x), y: '169', fill: '#ffffff', 'font-size': '21', 'font-weight': '800', 'text-anchor': 'middle',
      }, g, tk.word);
      tokenBoxes.push({ rect, tk });

      // Q/K/V 芯片（为 Q·K·V 留出充足左右内边距）
      const chipColor = tk.isQ ? '#38bdf8' : (tk.hot ? '#ffc21a' : '#94a3b8');
      const chipW = tk.isQ ? 76 : 62;
      el('svg:rect', {
        x: String(tk.x - chipW / 2), y: '198', width: String(chipW), height: '24', rx: '6',
        fill: 'rgba(15,23,42,0.9)', stroke: chipColor, 'stroke-width': '1.2',
      }, qkvGroup);
      el('svg:text', {
        x: String(tk.x), y: '214', fill: chipColor, 'font-size': '12', 'font-weight': '800',
        'font-family': 'JetBrains Mono', 'text-anchor': 'middle',
      }, qkvGroup, tk.isQ ? 'Q·K·V' : 'K · V');

      // Softmax 权重柱背景 & 填充
      el('svg:rect', { x: String(tk.x - 24), y: '234', width: '48', height: '10', rx: '5', fill: 'rgba(51,65,85,0.65)' }, svg);
      const bf = el('svg:rect', {
        x: String(tk.x - 24), y: '234', width: '0', height: '10', rx: '5',
        fill: tk.hot ? '#ffc21a' : '#38bdf8',
      }, svg);
      barFills.push({ bf, w: tk.w });
    });

    // 语义消歧融合结果条（9.2s 亮起）
    const fusionG = el('svg:g', { opacity: '0' }, svg);
    el('svg:rect', {
      x: '26', y: '262', width: '548', height: '48', rx: '12',
      fill: 'rgba(255, 194, 26, 0.14)', stroke: '#ffc21a', 'stroke-width': '1.8',
    }, fusionG);
    el('svg:text', {
      x: '300', y: '293', fill: '#fef08a', 'font-size': '19', 'font-weight': '900', 'text-anchor': 'middle',
    }, fusionG, '加权融合结果：“它” → 0.78 锁定「街道」（语义消歧完成）');

    // 公式底栏
    el('div', {
      style: {
        padding: `${8 * sc}px ${14 * sc}px`, borderRadius: `${10 * sc}px`,
        background: 'rgba(15, 23, 42, 0.78)', border: '1px solid rgba(148,163,184,0.2)',
        fontFamily: '"JetBrains Mono", monospace', fontSize: `${14 * sc}px`, color: '#cbd5e1', textAlign: 'center',
      },
    }, diagA, 'Attention(Q, K, V) = softmax( Q·Kᵀ / √d ) · V');

    // ---- 图解 B (12.1-15.0s)：三步总结清单 ----
    const diagB = el('div', {
      style: {
        position: 'absolute', inset: `${(LAND ? 26 : 20) * sc}px`,
        display: 'flex', flexDirection: 'column', justifyContent: 'center', gap: `${14 * sc}px`,
        opacity: '0', pointerEvents: 'none',
      },
    }, diagCard);
    el('div', {
      style: { fontFamily: '"JetBrains Mono", monospace', fontSize: `${14 * sc}px`, fontWeight: '800', color: '#ffc21a' },
    }, diagB, 'KEY TAKEAWAYS · 三步记住自注意力');
    const summarySteps = [
      { n: '01', t: '词元映射 Q / K / V', d: '每个词同时具备“提问者、索引键与信息值”三种向量' },
      { n: '02', t: '点积计算关联权重', d: 'Softmax 归一化高分锁定关键上下文（如“街道 0.78”）' },
      { n: '03', t: '加权融合消除歧义', d: '按权重汇总 Value 向量，精准理解代词与长距离依赖' },
    ];
    const sumCards = summarySteps.map(st => {
      const c = el('div', {
        style: {
          display: 'flex', alignItems: 'center', gap: `${14 * sc}px`,
          padding: `${14 * sc}px ${16 * sc}px`, borderRadius: `${14 * sc}px`,
          background: 'rgba(30, 41, 59, 0.78)', border: '1px solid rgba(56,189,248,0.28)',
          opacity: '0', transform: 'translateX(18px)',
        },
      }, diagB);
      el('div', {
        style: {
          width: `${38 * sc}px`, height: `${38 * sc}px`, borderRadius: `${10 * sc}px`,
          background: 'rgba(56,189,248,0.18)', border: '1px solid rgba(56,189,248,0.5)',
          display: 'flex', alignItems: 'center', justifyContent: 'center',
          fontFamily: '"JetBrains Mono", monospace', fontSize: `${16 * sc}px`, fontWeight: '900', color: '#7dd3fc', flexShrink: '0',
        },
      }, c, st.n);
      const tx = el('div', {}, c);
      el('div', { style: { fontSize: `${19 * sc}px`, fontWeight: '800', color: '#ffffff' } }, tx, st.t);
      el('div', { style: { fontSize: `${14 * sc}px`, color: '#cbd5e1', marginTop: `${3 * sc}px` } }, tx, st.d);
      return c;
    });

    // 底部静音可读高亮字幕条
    const capBar = el('div', {
      style: {
        position: 'absolute', left: `${padX}px`, right: `${padX}px`, bottom: `${(LAND ? 26 : 52) * sc}px`,
        padding: `${14 * sc}px ${24 * sc}px`, borderRadius: `${14 * sc}px`,
        background: 'rgba(9, 14, 28, 0.88)', backdropFilter: 'blur(12px)',
        border: '1px solid rgba(148,163,184,0.25)',
        fontSize: `${(LAND ? 27 : 29) * sc}px`, fontWeight: '800',
        lineHeight: '1.36', textAlign: 'center', color: '#f8fafc',
        boxShadow: `0 ${14 * sc}px ${36 * sc}px rgba(0,0,0,0.45)`, zIndex: '30',
      },
    });

    this.ctx = {
      vid1, vid2, vcan, vctx, avCard, diagCard, diagA, diagB,
      waveBars, qkvGroup, arcs, scoreLabels, pulseDot, tokenBoxes, barFills, fusionG,
      sumCards, capBar, voLines, highlightLine,
    };
  },

  async draw(ctx, t) {
    const s = this.ctx;
    // 严格 1:1 播放两段首尾衔接音画同生视频（0-8s 与 8-15s），与原生音频毫秒同步
    const f = t < 8.0
      ? await videoAt(s.vid1, t, { mode: 'clamp' })
      : await videoAt(s.vid2, t - 8.0, { mode: 'clamp' });
    s.vctx.clearRect(0, 0, 1280, 720);
    s.vctx.drawImage(f, 0, 0, 1280, 720);
    const z = 1.02 + 0.035 * Math.sin(t * 0.65);
    s.vcan.style.transform = `scale(${z.toFixed(4)})`;

    // 动态声波条
    s.waveBars.forEach((b, i) => {
      const h = 24 + 68 * Math.abs(Math.sin(t * (7.2 + i * 1.15) + i));
      b.style.height = `${h.toFixed(0)}%`;
    });

    // 2.2s - 3.0s 丝滑分屏过渡
    const sp = eInOutCubic(clamp((t - 2.2) / 0.75, 0, 1));
    if (LAND) {
      s.avCard.style.width = `${100 - sp * 56}%`;
      s.avCard.style.height = '100%';
    } else {
      s.avCard.style.width = '100%';
      s.avCard.style.height = `${100 - sp * 58}%`;
    }
    s.diagCard.style.opacity = String(sp);
    s.diagCard.style.transform = LAND
      ? `translateX(${(1 - sp) * 44}px)`
      : `translateY(${(1 - sp) * 44}px)`;

    // 图解 A -> B 切换（12.45s，卡在“语义消歧”与“本讲师由 AI 数字人合成”之间的停顿谷值）
    const sw = eInOutCubic(clamp((t - 12.45) / 0.45, 0, 1));
    s.diagA.style.opacity = String(1 - sw);
    s.diagB.style.opacity = String(sw);

    // Step 1: Q/K/V 向量芯片展开（3.2-4.6s，配合前半段讲 Q/K/V）
    s.qkvGroup.setAttribute('opacity', String(eInOutCubic(clamp((t - 3.2) / 0.7, 0, 1))));

    // Step 2: 加权贝塞尔连线与 Softmax 权重柱（8.1-9.8s，配合后半段讲点积加权锁定“街道”）
    const ap = eInOutCubic(clamp((t - 8.1) / 1.35, 0, 1));
    for (const a of s.arcs) {
      a.path.setAttribute('stroke-dashoffset', String((1 - ap) * 520));
    }
    const lp = eInOutCubic(clamp((t - 9.0) / 0.55, 0, 1));
    for (const sl of s.scoreLabels) {
      sl.lbl.setAttribute('opacity', String(lp));
    }
    for (const b of s.barFills) {
      b.bf.setAttribute('width', (48 * b.w * ap).toFixed(1));
    }
    // 锁定高分词元“街道”高亮边框
    const lockP = eInOutCubic(clamp((t - 9.1) / 0.5, 0, 1));
    const hotBox = s.tokenBoxes.find(x => x.tk.hot);
    if (hotBox) {
      hotBox.rect.setAttribute('fill', lockP > 0.2 ? `rgba(255,194,26,${(0.28 * lockP).toFixed(2)})` : 'rgba(30,41,59,0.9)');
      hotBox.rect.setAttribute('stroke', lockP > 0.2 ? '#ffc21a' : 'rgba(148,163,184,0.38)');
      hotBox.rect.setAttribute('stroke-width', lockP > 0.2 ? '3' : '1.5');
    }

    // Step 3: 融合消歧结果条（10.3s 亮起）+ 主注意力弧脉冲光珠持续流动
    s.fusionG.setAttribute('opacity', String(eInOutCubic(clamp((t - 10.3) / 0.55, 0, 1))));
    if (t >= 8.9 && t < 12.2) {
      const u = ((t - 8.9) * 0.72) % 1;
      const x0 = 64, y0 = 138, cx = 211, cy = 22, x1 = 358, y1 = 138;
      const px = (1 - u) * (1 - u) * x0 + 2 * (1 - u) * u * cx + u * u * x1;
      const py = (1 - u) * (1 - u) * y0 + 2 * (1 - u) * u * cy + u * u * y1;
      s.pulseDot.setAttribute('cx', px.toFixed(1));
      s.pulseDot.setAttribute('cy', py.toFixed(1));
      s.pulseDot.setAttribute('opacity', String(Math.sin(u * Math.PI)));
    } else {
      s.pulseDot.setAttribute('opacity', '0');
    }

    // 结尾三步总结卡依次滑入（12.55s 起）
    s.sumCards.forEach((c, idx) => {
      const p = eInOutCubic(clamp((t - (12.55 + idx * 0.35)) / 0.45, 0, 1));
      c.style.opacity = String(p);
      c.style.transform = `translateX(${(1 - p) * 20}px)`;
    });

    // 静音可读高亮字幕
    const cur = s.voLines.find(l => t >= l.t0 - 0.1 && t <= l.t1 + 0.3) || s.voLines[s.voLines.length - 1];
    s.capBar.innerHTML = cur ? s.highlightLine(cur.text) : '';
  },
});
