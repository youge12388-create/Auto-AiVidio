// T-041 PPT/PDF 课程转视频：腾讯 2026 Q3 业绩公告（50 页精读三步课，Canvas 2D 高速矢量与高清原页渲染）
// 4 幕结构：
// 幕1 (0.0-4.0s) 50 页公告扇形提取 → 3 步课程大纲重组
// 幕2 (4.0-13.15s) STEP 01 基本盘稳健（p.01 荧光高亮营收 2,073 亿 +8% → 翻页 p.06 锁定营销 +19% / 云服务 +35% + 分部柱图）
// 幕3 (13.15-20.2s) STEP 02 看穿利润背离（p.08 框选剔除新 AI 投入核心盈利 833 亿 +8% + 利润还原桥图 + p.03 Hy4/WorkBuddy 生态证据）
// 幕4 (20.2-29.0s) STEP 03 押注算力周期（p.12 高亮资本开支 814 亿 +527% 与自由现金流还原 → 三步课程总结卡）
scene({
  id: 'T-041',
  name: 'PPT/PDF 课程转视频',
  dur: 29.0,
  still: 16.8,
  fonts: ['Noto Sans SC', 'JetBrains Mono'],

  async init() {
    const A = await loadAssets();
    const [metaTxt, imgP01, imgP03, imgP06, imgP08, imgP12] = await Promise.all([
      loadText('pdf_meta.json'),
      loadImage('pdf_p01.jpg'),
      loadImage('pdf_p03.jpg'),
      loadImage('pdf_p06.jpg'),
      loadImage('pdf_p08.jpg'),
      loadImage('pdf_p12.jpg'),
    ]);
    const meta = JSON.parse(metaTxt);
    const vo = A.items.find(it => it.kind === '旁白') || {};
    const voAt = Number(vo.at || 0.35);
    const voLines = (vo.lines || []).map(l => ({ t0: voAt + l.t0, t1: voAt + l.t1, text: l.text }));
    const IMGS = { pdf_p01: imgP01, pdf_p03: imgP03, pdf_p06: imgP06, pdf_p08: imgP08, pdf_p12: imgP12 };
    return { meta, voLines, IMGS };
  },

  draw(ctx, t, s) {
    const sc = SHORT / 1080;
    const { meta, voLines, IMGS } = s;

    function box(x, y, w, h, r, fill, stroke, sw = 1.5) {
      ctx.save();
      rr(ctx, x, y, w, h, r);
      if (fill) { ctx.fillStyle = fill; ctx.fill(); }
      if (stroke) { ctx.strokeStyle = stroke; ctx.lineWidth = sw; ctx.stroke(); }
      ctx.restore();
    }

    // ── 0. 深蓝金融课程桌底 + 缓慢漂移点阵 ──
    const bg = ctx.createRadialGradient(W * 0.2, H * 0.14, 20, W * 0.5, H * 0.5, Math.max(W, H) * 0.9);
    bg.addColorStop(0, '#182848');
    bg.addColorStop(0.55, '#0B1325');
    bg.addColorStop(1, '#060A14');
    ctx.fillStyle = bg;
    ctx.fillRect(0, 0, W, H);

    ctx.save();
    ctx.fillStyle = 'rgba(148,163,184,0.18)';
    const gStep = 34 * sc;
    const gxOff = (Math.sin(t * 0.4) * 14 * sc + gStep) % gStep;
    const gyOff = (t * 8 * sc) % gStep;
    for (let gx = gxOff; gx < W; gx += gStep) {
      for (let gy = gyOff; gy < H; gy += gStep) {
        ctx.fillRect(gx, gy, 1.8 * sc, 1.8 * sc);
      }
    }
    ctx.restore();

    const padX = (LAND ? 46 : 30) * sc;
    const topY = (LAND ? 22 : 40) * sc;

    // ── 1. 顶部课程标识 + 三步导航胶囊 ──
    const badgeW = 190 * sc, badgeH = 34 * sc;
    const gB = ctx.createLinearGradient(padX, topY, padX + badgeW, topY + badgeH);
    gB.addColorStop(0, '#0052D9'); gB.addColorStop(1, '#1D7DFF');
    box(padX, topY, badgeW, badgeH, 8 * sc, gB, null);
    ctx.font = `900 ${13 * sc}px "JetBrains Mono", monospace`;
    ctx.fillStyle = '#FFFFFF'; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    ctx.fillText('0700.HK · PDF 精读课', padX + badgeW / 2, topY + badgeH / 2);

    ctx.textAlign = 'left';
    ctx.font = `900 ${(LAND ? 21 : 21) * sc}px "Noto Sans SC", sans-serif`;
    ctx.fillStyle = '#F8FAFC';
    ctx.fillText('腾讯控股 2026 Q3 业绩公告（50 页拆解）', padX + badgeW + 14 * sc, topY + badgeH / 2);

    const activeStep = t < 4.0 ? -1 : t < 13.15 ? 0 : t < 20.2 ? 1 : 2;
    const stepDefs = [
      { id: '01', name: '基本盘与高增' },
      { id: '02', name: '利润背离还原' },
      { id: '03', name: '算力周期开支' },
    ];
    const pillH = 34 * sc;
    const pillW = LAND ? 148 * sc : (W - padX * 2 - 18 * sc) / 3;
    const pillY = LAND ? topY : topY + badgeH + 14 * sc;
    const pillStartX = LAND ? W - padX - (pillW * 3 + 18 * sc) : padX;
    stepDefs.forEach((sd, i) => {
      const px = pillStartX + i * (pillW + 9 * sc);
      const isOn = i === activeStep;
      const isDone = activeStep > i || t >= 24.45;
      box(
        px, pillY, pillW, pillH, pillH / 2,
        isOn ? 'rgba(14,165,233,0.24)' : isDone ? 'rgba(34,197,94,0.16)' : 'rgba(15,23,42,0.75)',
        isOn ? '#38BDF8' : isDone ? 'rgba(34,197,94,0.62)' : 'rgba(148,163,184,0.26)',
        1.4 * sc,
      );
      ctx.font = `900 ${13 * sc}px "JetBrains Mono", monospace`;
      ctx.fillStyle = isOn ? '#38BDF8' : isDone ? '#4ADE80' : '#64748B';
      ctx.textAlign = 'left'; ctx.textBaseline = 'middle';
      ctx.fillText(sd.id, px + 14 * sc, pillY + pillH / 2);
      ctx.font = `800 ${13.5 * sc}px "Noto Sans SC", sans-serif`;
      ctx.fillStyle = isOn ? '#FFFFFF' : isDone ? '#DCFCE7' : '#94A3B8';
      ctx.fillText(sd.name, px + 40 * sc, pillY + pillH / 2);
    });

    // 主舞台边界
    const stX = padX;
    const stY = (LAND ? 78 : 138) * sc;
    const stW = W - padX * 2;
    const stH = H - stY - (LAND ? 106 : 168) * sc;

    // ════════════════════════════════════════════════════════
    // ACT 1 (0.00 - 4.15s): 5 页 PDF 扑克扇形展开 + 3 步重组大纲
    // ════════════════════════════════════════════════════════
    if (t < 4.18) {
      const introA = t < 3.70 ? 1 : 1 - eInOutCubic(clamp((t - 3.70) / 0.46, 0, 1));
      ctx.save();
      ctx.globalAlpha = introA;

      const fanOpen = eOutCubic(clamp(t / 1.45, 0, 1));
      const gather = eInOutCubic(clamp((t - 2.35) / 0.75, 0, 1));
      const fanCx = stX + (LAND ? stW * 0.25 : stW * 0.50);
      const fanCy = stY + (LAND ? stH * 0.52 : stH * 0.24);
      const cardW = (LAND ? 278 : 228) * sc;
      const cardH = cardW * (1754 / 1240);

      const fanSpecs = [
        { key: 'pdf_p01', pg: 'P.01 业绩摘要' },
        { key: 'pdf_p03', pg: 'P.03 AI 生态' },
        { key: 'pdf_p06', pg: 'P.06 分部营收' },
        { key: 'pdf_p08', pg: 'P.08 核心盈利' },
        { key: 'pdf_p12', pg: 'P.12 资本开支' },
      ];
      fanSpecs.forEach((sp, i) => {
        const idx = i - 2;
        const ang = (idx * 12.2 * fanOpen * (1 - 0.55 * gather)) * Math.PI / 180;
        const dx = idx * (LAND ? 46 : 38) * sc * fanOpen * (1 - 0.45 * gather);
        const dy = Math.abs(idx) * 14 * sc * fanOpen;
        const sC = 0.88 + 0.12 * fanOpen - Math.abs(idx) * 0.02;

        ctx.save();
        ctx.translate(fanCx + dx, fanCy + dy);
        ctx.rotate(ang);
        ctx.scale(sC, sC);
        ctx.shadowColor = 'rgba(0,0,0,0.58)';
        ctx.shadowBlur = 32 * sc;
        ctx.shadowOffsetY = 14 * sc;
        rr(ctx, -cardW / 2, -cardH / 2, cardW, cardH, 10 * sc);
        ctx.fillStyle = '#FFFFFF';
        ctx.fill();
        ctx.shadowBlur = 0; ctx.shadowOffsetY = 0;
        ctx.save();
        rr(ctx, -cardW / 2, -cardH / 2, cardW, cardH, 10 * sc);
        ctx.clip();
        ctx.drawImage(IMGS[sp.key], -cardW / 2, -cardH / 2, cardW, cardH);
        ctx.restore();
        box(-cardW / 2 + 10 * sc, -cardH / 2 + 10 * sc, 108 * sc, 24 * sc, 5 * sc, 'rgba(11,19,37,0.9)', 'rgba(56,189,248,0.6)', 1 * sc);
        ctx.font = `900 ${11.5 * sc}px "JetBrains Mono", monospace`;
        ctx.fillStyle = '#38BDF8'; ctx.textAlign = 'left'; ctx.textBaseline = 'middle';
        ctx.fillText(sp.pg, -cardW / 2 + 17 * sc, -cardH / 2 + 22 * sc);
        ctx.restore();
      });

      // 右侧（竖屏下方）三步重组大纲卡
      const rx = LAND ? stX + stW * 0.53 : stX + 8 * sc;
      const rw = LAND ? stW * 0.45 : stW - 16 * sc;
      const ry0 = LAND ? stY + stH * 0.11 : stY + stH * 0.48;
      const hIn = eOutCubic(clamp((t - 0.55) / 0.55, 0, 1));

      ctx.save();
      ctx.globalAlpha = introA * hIn;
      ctx.textAlign = 'left'; ctx.textBaseline = 'middle';
      ctx.font = `900 ${13.5 * sc}px "JetBrains Mono", monospace`;
      ctx.fillStyle = '#38BDF8';
      ctx.fillText('CONTENT EXTRACTION · 50 PAGES → 3 MODULES', rx, ry0 + (1 - hIn) * 18 * sc);
      ctx.font = `900 ${(LAND ? 38 : 34) * sc}px "Noto Sans SC", sans-serif`;
      ctx.fillStyle = '#FFFFFF';
      ctx.fillText('50 页财报浓缩为三步核心解析', rx, ry0 + 44 * sc + (1 - hIn) * 18 * sc);
      ctx.restore();

      const outlines = [
        { no: '01', col: '#38BDF8', pgs: 'P.01 · P.06', title: '基本盘与高增引擎', sub: '营收 2,073 亿 (+8%) · 营销 +19% · 云服务 +35%' },
        { no: '02', col: '#F59E0B', pgs: 'P.03 · P.08', title: '看穿利润表观背离', sub: '剔除新 AI 投入，核心经营盈利反增 +8% 至 833 亿' },
        { no: '03', col: '#22C55E', pgs: 'P.12',        title: '算力周期资本开支', sub: '单季 CapEx 814 亿 (+527%) · FCF 还原转正 +169 亿' },
      ];
      const oH = (LAND ? 104 : 112) * sc;
      const oGap = (LAND ? 18 : 14) * sc;
      outlines.forEach((it, i) => {
        const op = eOutCubic(clamp((t - (1.70 + i * 0.35)) / 0.45, 0, 1));
        if (op <= 0.01) return;
        const oy = ry0 + 96 * sc + i * (oH + oGap);
        const dx = (1 - op) * 36 * sc;
        ctx.save();
        ctx.globalAlpha = introA * op;
        box(rx + dx, oy, rw, oH, 16 * sc, 'rgba(15,23,42,0.86)', `${it.col}66`, 1.5 * sc);
        box(rx + dx + 18 * sc, oy + (oH - 48 * sc) / 2, 48 * sc, 48 * sc, 12 * sc, `${it.col}26`, it.col, 1.6 * sc);
        ctx.font = `900 ${19 * sc}px "JetBrains Mono", monospace`;
        ctx.fillStyle = it.col; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
        ctx.fillText(it.no, rx + dx + 42 * sc, oy + oH / 2);

        ctx.textAlign = 'left';
        ctx.font = `900 ${(LAND ? 22 : 23) * sc}px "Noto Sans SC", sans-serif`;
        ctx.fillStyle = '#FFFFFF';
        ctx.fillText(it.title, rx + dx + 82 * sc, oy + oH * 0.35);

        ctx.font = `700 ${(LAND ? 15.5 : 16.5) * sc}px "Noto Sans SC", sans-serif`;
        ctx.fillStyle = '#CBD5E1';
        ctx.fillText(it.sub, rx + dx + 82 * sc, oy + oH * 0.70);

        box(rx + dx + rw - 112 * sc, oy + 16 * sc, 94 * sc, 26 * sc, 13 * sc, 'rgba(148,163,184,0.16)', null);
        ctx.font = `800 ${12 * sc}px "JetBrains Mono", monospace`;
        ctx.fillStyle = '#CBD5E1'; ctx.textAlign = 'center';
        ctx.fillText(it.pgs, rx + dx + rw - 65 * sc, oy + 29 * sc);
        ctx.restore();
      });
      ctx.restore();
    }

    // ════════════════════════════════════════════════════════
    // ACT 2–4 主解析双栏区（3.75 - 29.0s）
    // ════════════════════════════════════════════════════════
    if (t >= 3.75) {
      const studyIn = eOutCubic(clamp((t - 3.75) / 0.45, 0, 1));
      const outroIn = eOutCubic(clamp((t - 24.45) / 0.55, 0, 1));
      const studyA = studyIn * (1 - outroIn * 0.85);

      // 左/上：高清 PDF 页面视口；右/下：动态数据解析面板
      const docX = stX;
      const docY = stY;
      const docW = LAND ? stW * 0.525 : stW;
      const docH = LAND ? stH : stH * 0.485;

      const panX = LAND ? stX + stW * 0.548 : stX;
      const panY = LAND ? stY : stY + stH * 0.508;
      const panW = LAND ? stW * 0.452 : stW;
      const panH = LAND ? stH : stH * 0.492;

      // 绘制高精度 PDF 单页 + 聚焦缩放 + multiply 荧光笔 + 红框标签
      function drawPdfViewport(pageKey, pgTitle, zoom, focusY, skewX, anns) {
        ctx.save();
        ctx.globalAlpha = studyA;
        box(docX, docY, docW, docH, 18 * sc, '#0D172B', 'rgba(148,163,184,0.28)', 1.5 * sc);

        ctx.save();
        rr(ctx, docX, docY, docW, docH, 18 * sc);
        ctx.clip();

        const img = IMGS[pageKey];
        const baseW = docW * (LAND ? 0.86 : 0.90);
        const baseH = baseW * (1754 / 1240);
        const pw = baseW * zoom;
        const ph = baseH * zoom;
        const px = docX + (docW - pw) / 2;
        const py = docY + docH / 2 - focusY * ph;

        ctx.save();
        // 轻微翻页透视水平缩放与倾斜
        const cx = docX + docW / 2, cy = docY + docH / 2;
        ctx.translate(cx, cy);
        ctx.transform(skewX, 0, 0, 1, 0, 0);
        ctx.translate(-cx, -cy);

        // 纸张立体阴影
        ctx.shadowColor = 'rgba(0,0,0,0.55)';
        ctx.shadowBlur = 38 * sc;
        ctx.shadowOffsetY = 14 * sc;
        rr(ctx, px, py, pw, ph, 8 * sc);
        ctx.fillStyle = '#FFFFFF';
        ctx.fill();
        ctx.shadowBlur = 0; ctx.shadowOffsetY = 0;

        ctx.save();
        rr(ctx, px, py, pw, ph, 8 * sc);
        ctx.clip();
        ctx.drawImage(img, px, py, pw, ph);

        // 基于 pdf_meta.json 精确归一化坐标绘制荧光黄涂抹与红框标注
        const boxes = meta.pages[pageKey].boxes;
        for (const a of anns) {
          const b = boxes[a.key];
          if (!b) continue;
          const bx = px + (b[0] - 0.008) * pw;
          const by = py + (b[1] - 0.004) * ph;
          const bw = (b[2] + 0.016) * pw;
          const bh = (b[3] + 0.008) * ph;

          const hp = clamp(a.hi, 0, 1);
          if (hp > 0.01) {
            ctx.save();
            ctx.globalCompositeOperation = 'multiply';
            ctx.fillStyle = a.hiCol || 'rgba(250, 204, 21, 0.42)';
            ctx.fillRect(bx, by, bw * hp, bh);
            ctx.restore();
          }

          const ba = clamp(a.box, 0, 1);
          if (ba > 0.01) {
            ctx.save();
            ctx.globalAlpha = studyA * ba;
            rr(ctx, bx - 2 * sc, by - 2 * sc, bw + 4 * sc, bh + 4 * sc, 5 * sc);
            ctx.strokeStyle = a.col || '#DC2626';
            ctx.lineWidth = 2.8 * sc;
            ctx.stroke();

            if (a.label) {
              ctx.font = `900 ${13 * sc}px "Noto Sans SC", sans-serif`;
              const lw = ctx.measureText(a.label).width + 20 * sc;
              const lh = 25 * sc;
              const lx = bx + bw - lw;
              const ly = Math.max(docY + 52 * sc, by - lh - 5 * sc);
              box(lx, ly, lw, lh, 5 * sc, a.col || '#DC2626', null);
              ctx.fillStyle = '#FFFFFF';
              ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
              ctx.fillText(a.label, lx + lw / 2, ly + lh / 2);
            }
            ctx.restore();
          }
        }
        ctx.restore();
        ctx.restore();

        // 左上角真实原页来源胶囊
        ctx.font = `800 ${12.5 * sc}px "JetBrains Mono", monospace`;
        const cw = ctx.measureText(pgTitle).width + 26 * sc;
        box(docX + 16 * sc, docY + 14 * sc, cw, 30 * sc, 15 * sc, 'rgba(11,19,37,0.92)', 'rgba(56,189,248,0.5)', 1.2 * sc);
        ctx.fillStyle = '#E0F2FE'; ctx.textAlign = 'left'; ctx.textBaseline = 'middle';
        ctx.fillText(pgTitle, docX + 29 * sc, docY + 29 * sc);

        ctx.restore();
        ctx.restore();
      }

      // 绘制右侧解析卡片外框与标题头
      function drawPanelFrame(accent, badgeTxt, titleTxt, alpha) {
        ctx.save();
        ctx.globalAlpha = alpha;
        const gP = ctx.createLinearGradient(panX, panY, panX, panY + panH);
        gP.addColorStop(0, 'rgba(17,28,50,0.96)');
        gP.addColorStop(1, 'rgba(10,17,32,0.98)');
        box(panX, panY, panW, panH, 18 * sc, gP, `${accent}55`, 1.5 * sc);

        const px0 = panX + 26 * sc;
        const py0 = panY + 24 * sc;
        ctx.font = `900 ${12.5 * sc}px "JetBrains Mono", monospace`;
        const bw = ctx.measureText(badgeTxt).width + 24 * sc;
        box(px0, py0, bw, 28 * sc, 7 * sc, `${accent}24`, `${accent}99`, 1.2 * sc);
        ctx.fillStyle = accent; ctx.textAlign = 'left'; ctx.textBaseline = 'middle';
        ctx.fillText(badgeTxt, px0 + 12 * sc, py0 + 14 * sc);

        ctx.font = `900 ${(LAND ? 26 : 25) * sc}px "Noto Sans SC", sans-serif`;
        ctx.fillStyle = '#FFFFFF';
        ctx.fillText(titleTxt, px0, py0 + 54 * sc);
        ctx.restore();
      }

      // ── STEP 01 (3.75 - 13.15s) ──
      if (t < 13.15) {
        const isP06 = t >= 8.85;
        if (!isP06) {
          const u = clamp((t - 4.0) / 4.85, 0, 1);
          const zoom = lerp(1.02, LAND ? 1.26 : 1.14, eOutCubic(clamp((t - 4.0) / 1.4, 0, 1))) + u * 0.06;
          const fy = lerp(0.45, 0.50, eOutCubic(clamp((t - 4.0) / 1.4, 0, 1))) + Math.sin(t * 0.9) * 0.005;
          drawPdfViewport('pdf_p01', 'SOURCE · P.01 业绩摘要表（2026 Q3）', zoom, fy, 0.98 + 0.02 * Math.cos(t * 0.8), [
            { key: 'rev_row', hi: (t - 5.25) / 0.85, box: (t - 5.55) / 0.35, label: '营收 ¥2,073 亿 · YoY +8%', col: '#DC2626' },
            { key: 'gp_row',  hi: (t - 6.95) / 0.75, box: (t - 7.25) / 0.35, label: '毛利 ¥1,159 亿 · 毛利率 56%', col: '#0284C7' },
          ]);
        } else {
          const u = clamp((t - 8.85) / 4.3, 0, 1);
          const flip = eOutCubic(clamp((t - 8.85) / 0.50, 0, 1));
          const zoom = lerp(1.10, LAND ? 1.26 : 1.15, flip) + u * 0.06;
          const fy = lerp(0.24, 0.34, eInOutCubic(clamp((t - 10.15) / 1.1, 0, 1)));
          const sx = 0.65 + 0.35 * flip;
          drawPdfViewport('pdf_p06', 'SOURCE · P.06 业务分部收入与云服务增速', zoom, fy, sx, [
            { key: 'mkt_row',    hi: (t - 8.95) / 0.65, box: (t - 9.10) / 0.30, label: '营销服务 +19%（AI 广告引擎）', col: '#16A34A' },
            { key: 'fbs_row',    hi: (t - 10.10) / 0.55, box: 0 },
            { key: 'cloud_desc', hi: (t - 10.55) / 0.75, box: (t - 10.85) / 0.30, label: '云服务收入飙升 +35%', col: '#0284C7' },
          ]);
        }

        // 右/下：STEP 01 KPI 与三大板块营收柱状图
        drawPanelFrame('#38BDF8', 'STEP 01 · REVENUE & GROWTH', '基本盘稳健，营销与云双引擎领跑', studyA);
        ctx.save();
        ctx.globalAlpha = studyA;
        const ix = panX + 26 * sc, iw = panW - 52 * sc;
        const kpiY = panY + 106 * sc;
        const kpiW = (iw - 14 * sc) / 2;
        const kpiH = (LAND ? 110 : 104) * sc;
        const kP = eOutCubic(clamp((t - 4.35) / 0.8, 0, 1));

        const kpis = [
          { lbl: '2026 Q3 总收入', val: `¥${Math.round(2073 * kP).toLocaleString()} 亿`, tag: '+8% YoY', col: '#38BDF8' },
          { lbl: '毛利 / 毛利率',  val: `¥${Math.round(1159 * kP).toLocaleString()} 亿`, tag: '56% 稳健', col: '#22C55E' },
        ];
        kpis.forEach((kp, i) => {
          const kx = ix + i * (kpiW + 14 * sc);
          box(kx, kpiY, kpiW, kpiH, 14 * sc, 'rgba(15,23,42,0.82)', `${kp.col}55`, 1.3 * sc);
          ctx.textAlign = 'left'; ctx.textBaseline = 'middle';
          ctx.font = `700 ${14 * sc}px "Noto Sans SC", sans-serif`;
          ctx.fillStyle = '#94A3B8';
          ctx.fillText(kp.lbl, kx + 18 * sc, kpiY + 28 * sc);
          ctx.font = `900 ${(LAND ? 34 : 31) * sc}px "JetBrains Mono", monospace`;
          ctx.fillStyle = '#FFFFFF';
          ctx.fillText(kp.val, kx + 18 * sc, kpiY + 69 * sc);
          box(kx + kpiW - 92 * sc, kpiY + 17 * sc, 76 * sc, 24 * sc, 12 * sc, `${kp.col}26`, null);
          ctx.font = `900 ${12 * sc}px "JetBrains Mono", monospace`;
          ctx.fillStyle = kp.col; ctx.textAlign = 'center';
          ctx.fillText(kp.tag, kx + kpiW - 54 * sc, kpiY + 29 * sc);
        });

        // 三大业务分部增速条
        const segY = kpiY + kpiH + 18 * sc;
        const segH = (LAND ? 268 : 238) * sc;
        box(ix, segY, iw, segH, 14 * sc, 'rgba(15,23,42,0.78)', 'rgba(148,163,184,0.22)', 1.2 * sc);
        ctx.textAlign = 'left'; ctx.textBaseline = 'middle';
        ctx.font = `800 ${14.5 * sc}px "Noto Sans SC", sans-serif`;
        ctx.fillStyle = '#CBD5E1';
        ctx.fillText('三大核心分部营收拆解（人民币亿元）', ix + 18 * sc, segY + 28 * sc);

        const segs = [
          { name: '增值服务（本土游戏 +11%）', right: '983 亿  +3%',             pct: 0.92, col1: '#475569', col2: '#94A3B8' },
          { name: '金融科技及企业服务',        right: '637 亿  +9% · 云 +35%',   pct: 0.62, col1: '#0284C7', col2: '#38BDF8' },
          { name: '营销服务（AI 广告引擎）',   right: '430 亿  +19%',            pct: 0.44, col1: '#16A34A', col2: '#4ADE80' },
        ];
        const rowStep = (segH - 56 * sc) / 3;
        segs.forEach((sg, i) => {
          const bp = eOutCubic(clamp((t - (5.6 + i * 0.28)) / 0.72, 0, 1));
          const ry = segY + 54 * sc + i * rowStep;
          ctx.textAlign = 'left';
          ctx.font = `800 ${15.5 * sc}px "Noto Sans SC", sans-serif`;
          ctx.fillStyle = '#F1F5F9';
          ctx.fillText(sg.name, ix + 18 * sc, ry + 14 * sc);
          ctx.textAlign = 'right';
          ctx.font = `900 ${15 * sc}px "JetBrains Mono", monospace`;
          ctx.fillStyle = sg.col2;
          ctx.fillText(sg.right, ix + iw - 18 * sc, ry + 14 * sc);

          const trX = ix + 18 * sc, trY = ry + 34 * sc, trW = iw - 36 * sc, trH = 12 * sc;
          box(trX, trY, trW, trH, 6 * sc, 'rgba(148,163,184,0.16)', null);
          const fw = Math.max(12 * sc, trW * sg.pct * bp);
          const fg = ctx.createLinearGradient(trX, trY, trX + fw, trY);
          fg.addColorStop(0, sg.col1); fg.addColorStop(1, sg.col2);
          box(trX, trY, fw, trH, 6 * sc, fg, null);
        });

        // 云服务 +35% 突出亮点条
        const ccP = isP06 ? eOutCubic(clamp((t - 10.55) / 0.48, 0, 1)) : 0.22;
        const ccY = segY + segH + 16 * sc;
        const ccH = Math.min(72 * sc, panY + panH - ccY - 20 * sc);
        if (ccH > 40 * sc) {
          ctx.save();
          ctx.globalAlpha = studyA * ccP;
          const cg = ctx.createLinearGradient(ix, ccY, ix + iw, ccY);
          cg.addColorStop(0, 'rgba(14,165,233,0.24)'); cg.addColorStop(1, 'rgba(34,197,94,0.20)');
          box(ix, ccY, iw, ccH, 12 * sc, cg, 'rgba(56,189,248,0.62)', 1.4 * sc);
          ctx.textAlign = 'left'; ctx.textBaseline = 'middle';
          ctx.font = `800 ${15.5 * sc}px "Noto Sans SC", sans-serif`;
          ctx.fillStyle = '#E0F2FE';
          ctx.fillText('AI 与 GPU 租用拉动企业服务提速', ix + 18 * sc, ccY + ccH / 2);
          ctx.textAlign = 'right';
          ctx.font = `900 ${24 * sc}px "JetBrains Mono", monospace`;
          ctx.fillStyle = '#38BDF8';
          ctx.fillText('云服务 +35%', ix + iw - 18 * sc, ccY + ccH / 2);
          ctx.restore();
        }
        ctx.restore();
      }

      // ── STEP 02 (13.15 - 20.20s): 看穿利润背离 ──
      else if (t < 20.20) {
        const u = clamp((t - 13.15) / 7.05, 0, 1);
        const flip = eOutCubic(clamp((t - 13.15) / 0.50, 0, 1));
        const zoom = lerp(1.10, LAND ? 1.28 : 1.15, flip) + u * 0.06;
        const fy = lerp(0.17, 0.22, eInOutCubic(clamp((t - 14.5) / 1.8, 0, 1)));
        const rdDim = 1 - 0.72 * eOutCubic(clamp((t - 15.95) / 0.45, 0, 1));
        drawPdfViewport('pdf_p08', 'SOURCE · P.08 研发投入与核心经营盈利还原', zoom, fy, 0.65 + 0.35 * flip, [
          { key: 'rd_para', hi: (t - 14.25) / 0.80, box: clamp((t - 14.55) / 0.35, 0, 1) * rdDim, label: '一般及行政 +29%（AI 研发加码）', col: '#F59E0B' },
          { key: 'op_para', hi: (t - 15.95) / 0.90, box: (t - 16.25) / 0.35, label: '剔除新 AI 投入：核心盈利 833 亿 (+8%)', col: '#DC2626' },
        ]);

        drawPanelFrame('#F59E0B', 'STEP 02 · PROFIT BRIDGE', '看穿利润表观背离：核心盈利反增 +8%', studyA * flip);
        ctx.save();
        ctx.globalAlpha = studyA * flip;
        const ix = panX + 26 * sc, iw = panW - 52 * sc;
        const brY = panY + 106 * sc;
        const brH = (LAND ? 298 : 254) * sc;
        box(ix, brY, iw, brH, 16 * sc, 'rgba(15,23,42,0.82)', 'rgba(245,158,11,0.36)', 1.3 * sc);

        const cols = [
          { title: '表观 Non-IFRS\n经营盈利', val: '¥681 亿', tag: 'YoY -6%', col: '#F87171', frac: 0.72, p: eOutCubic(clamp((t - 13.55) / 0.65, 0, 1)) },
          { title: '加回新 AI\n研发与运营',     val: '+152 亿', tag: '战略投入', col: '#F59E0B', frac: 0.36, p: eOutCubic(clamp((t - 14.70) / 0.65, 0, 1)) },
          { title: '剔除新 AI 后\n核心经营盈利', val: '¥833 亿', tag: '反增 +8%', col: '#22C55E', frac: 0.96, p: eOutCubic(clamp((t - 16.05) / 0.75, 0, 1)) },
        ];
        const colW = (iw - 36 * sc) / 3;
        const maxBarH = brH - 138 * sc;
        const baseLineY = brY + brH - 54 * sc;

        cols.forEach((c, i) => {
          const cx = ix + 18 * sc + i * colW + colW / 2;
          const bw = colW * 0.56;
          const bh = Math.max(6 * sc, maxBarH * c.frac * c.p);
          const by = baseLineY - bh;

          const bgC = ctx.createLinearGradient(cx, by, cx, baseLineY);
          bgC.addColorStop(0, c.col); bgC.addColorStop(1, `${c.col}44`);
          box(cx - bw / 2, by, bw, bh, 8 * sc, bgC, c.col, 1.4 * sc);

          ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
          ctx.font = `900 ${(LAND ? 23 : 21) * sc}px "JetBrains Mono", monospace`;
          ctx.fillStyle = c.col;
          ctx.fillText(c.val, cx, by - 36 * sc);

          box(cx - 42 * sc, by - 22 * sc, 84 * sc, 20 * sc, 10 * sc, `${c.col}26`, null);
          ctx.font = `900 ${11.5 * sc}px "Noto Sans SC", sans-serif`;
          ctx.fillStyle = c.col;
          ctx.fillText(c.tag, cx, by - 12 * sc);

          const lines = c.title.split('\n');
          ctx.font = `800 ${13 * sc}px "Noto Sans SC", sans-serif`;
          ctx.fillStyle = '#CBD5E1';
          ctx.fillText(lines[0], cx, baseLineY + 18 * sc);
          ctx.fillText(lines[1], cx, baseLineY + 36 * sc);
        });

        // 底部嵌入 P.03 AI 生态实锤卡
        const aiP = eOutCubic(clamp((t - 15.05) / 0.55, 0, 1));
        const aiY = brY + brH + 18 * sc;
        const aiH = Math.min(148 * sc, panY + panH - aiY - 22 * sc);
        if (aiP > 0.01 && aiH > 80 * sc) {
          ctx.save();
          ctx.globalAlpha = studyA * flip * aiP;
          box(ix, aiY, iw, aiH, 14 * sc, 'rgba(15,23,42,0.88)', 'rgba(56,189,248,0.45)', 1.3 * sc);
          const thW = (LAND ? 92 : 84) * sc, thH = aiH - 22 * sc;
          ctx.save();
          rr(ctx, ix + 14 * sc, aiY + 11 * sc, thW, thH, 8 * sc);
          ctx.clip();
          ctx.drawImage(IMGS.pdf_p03, 0, 1754 * 0.34, 1240, 1754 * 0.36, ix + 14 * sc, aiY + 11 * sc, thW, thH);
          ctx.restore();
          const tx = ix + 14 * sc + thW + 16 * sc;
          ctx.textAlign = 'left'; ctx.textBaseline = 'middle';
          ctx.font = `900 ${12 * sc}px "JetBrains Mono", monospace`;
          ctx.fillStyle = '#38BDF8';
          ctx.fillText('P.03 新 AI 投入去向实锤 · 单季研发费 323.6 亿', tx, aiY + aiH * 0.24);
          ctx.font = `800 ${(LAND ? 15 : 15.5) * sc}px "Noto Sans SC", sans-serif`;
          ctx.fillStyle = '#F8FAFC';
          ctx.fillText('• 混元 Hy4：Agent Arena 综合排名中国模型第一', tx, aiY + aiH * 0.53);
          ctx.fillStyle = '#E2E8F0';
          ctx.fillText('• WorkBuddy：DAU 破千万，日耗超 100 万亿 tokens', tx, aiY + aiH * 0.78);
          ctx.restore();
        }
        ctx.restore();
      }

      // ── STEP 03 (20.20 - 29.00s): 资本开支暴增超 5 倍 ──
      else {
        const u = clamp((t - 20.20) / 4.8, 0, 1);
        const flip = eOutCubic(clamp((t - 20.20) / 0.50, 0, 1));
        const zoom = lerp(1.10, LAND ? 1.28 : 1.15, flip) + u * 0.06;
        const fy = lerp(0.29, 0.35, eInOutCubic(clamp((t - 21.1) / 1.5, 0, 1)));
        drawPdfViewport('pdf_p12', 'SOURCE · P.12 资本开支与自由现金流', zoom, fy, 0.65 + 0.35 * flip, [
          { key: 'capex_row', hi: (t - 20.60) / 0.75, box: (t - 20.90) / 0.35, label: '单季资本开支 814 亿（YoY +527%）', col: '#DC2626' },
          { key: 'fcf_para',  hi: (t - 22.10) / 0.85, box: (t - 22.40) / 0.35, label: '剔除算力预付款：FCF 转正 +169 亿', col: '#16A34A' },
        ]);

        drawPanelFrame('#22C55E', 'STEP 03 · AI CAPEX CYCLE', '单季资本开支暴增超 5 倍，全力押注算力', studyA * flip);
        ctx.save();
        ctx.globalAlpha = studyA * flip;
        const ix = panX + 26 * sc, iw = panW - 52 * sc;
        const capY = panY + 106 * sc;
        const capH = (LAND ? 310 : 264) * sc;
        box(ix, capY, iw, capH, 16 * sc, 'rgba(15,23,42,0.82)', 'rgba(34,197,94,0.38)', 1.3 * sc);

        const caps = [
          { per: '2025 Q3', val: '¥130 亿', tag: '基期',     col: '#64748B', frac: 0.16, p: eOutCubic(clamp((t - 20.55) / 0.45, 0, 1)) },
          { per: '2026 Q2', val: '¥528 亿', tag: '加速建仓', col: '#38BDF8', frac: 0.65, p: eOutCubic(clamp((t - 20.90) / 0.55, 0, 1)) },
          { per: '2026 Q3', val: '¥814 亿', tag: '+527%',    col: '#FACC15', frac: 1.00, p: eOutCubic(clamp((t - 21.25) / 0.70, 0, 1)) },
        ];
        const colW = (iw - 36 * sc) / 3;
        const maxBarH = capH - 122 * sc;
        const baseY = capY + capH - 38 * sc;

        caps.forEach((c, i) => {
          const cx = ix + 18 * sc + i * colW + colW / 2;
          const bw = colW * 0.54;
          const bh = Math.max(8 * sc, maxBarH * c.frac * c.p);
          const by = baseY - bh;
          const gC = ctx.createLinearGradient(cx, by, cx, baseY);
          gC.addColorStop(0, c.col); gC.addColorStop(1, `${c.col}44`);
          box(cx - bw / 2, by, bw, bh, 8 * sc, gC, c.col, 1.5 * sc);

          ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
          ctx.font = `900 ${(LAND ? 25 : 22) * sc}px "JetBrains Mono", monospace`;
          ctx.fillStyle = c.col;
          ctx.fillText(c.val, cx, by - 36 * sc);

          box(cx - 42 * sc, by - 22 * sc, 84 * sc, 20 * sc, 10 * sc, `${c.col}26`, null);
          ctx.font = `900 ${11.5 * sc}px "JetBrains Mono", monospace`;
          ctx.fillStyle = c.col;
          ctx.fillText(c.tag, cx, by - 12 * sc);

          ctx.font = `800 ${14 * sc}px "JetBrains Mono", monospace`;
          ctx.fillStyle = '#CBD5E1';
          ctx.fillText(c.per, cx, baseY + 18 * sc);
        });

        // 自由现金流说明条
        const fY = capY + capH + 18 * sc;
        const fH = Math.min(92 * sc, panY + panH - fY - 22 * sc);
        if (fH > 50 * sc) {
          box(ix, fY, iw, fH, 14 * sc, 'rgba(15,23,42,0.88)', 'rgba(250,204,21,0.45)', 1.3 * sc);
          ctx.textAlign = 'left'; ctx.textBaseline = 'middle';
          ctx.font = `800 ${15 * sc}px "Noto Sans SC", sans-serif`;
          ctx.fillStyle = '#F1F5F9';
          ctx.fillText('自由现金流表观 -691 亿', ix + 18 * sc, fY + fH * 0.34);
          ctx.font = `700 ${13.5 * sc}px "Noto Sans SC", sans-serif`;
          ctx.fillStyle = '#94A3B8';
          ctx.fillText('主因大额算力采购预付款', ix + 18 * sc, fY + fH * 0.68);

          const pillW2 = (LAND ? 210 : 216) * sc;
          box(ix + iw - pillW2 - 14 * sc, fY + (fH - 42 * sc) / 2, pillW2, 42 * sc, 10 * sc, 'rgba(34,197,94,0.20)', '#22C55E', 1.4 * sc);
          ctx.font = `900 ${15 * sc}px "JetBrains Mono", monospace`;
          ctx.fillStyle = '#4ADE80'; ctx.textAlign = 'center';
          ctx.fillText('剔除预付款转正 +169 亿', ix + iw - pillW2 / 2 - 14 * sc, fY + fH / 2);
        }
        ctx.restore();
      }

      // ════════════════════════════════════════════════════════
      // ACT 4 结语三步课程总结卡（24.45 - 29.00s）
      // ════════════════════════════════════════════════════════
      if (outroIn > 0.01) {
        ctx.save();
        ctx.globalAlpha = outroIn;
        const og = ctx.createRadialGradient(W / 2, stY + stH * 0.38, 30, W / 2, stY + stH * 0.5, stW * 0.72);
        og.addColorStop(0, 'rgba(15,28,54,0.95)');
        og.addColorStop(1, 'rgba(7,12,24,0.98)');
        box(stX, stY, stW, stH, 18 * sc, og, 'rgba(56,189,248,0.40)', 1.5 * sc);

        const cy0 = stY + stH * (LAND ? 0.16 : 0.12);
        const pillW0 = 330 * sc;
        box(W / 2 - pillW0 / 2, cy0 - 16 * sc, pillW0, 32 * sc, 16 * sc, 'rgba(56,189,248,0.16)', 'rgba(56,189,248,0.55)', 1.2 * sc);
        ctx.font = `900 ${13 * sc}px "JetBrains Mono", monospace`;
        ctx.fillStyle = '#38BDF8'; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
        ctx.fillText('COURSE TAKEAWAY · 一句话读懂腾讯 2026 Q3', W / 2, cy0);

        ctx.font = `900 ${(LAND ? 46 : 42) * sc}px "Noto Sans SC", sans-serif`;
        ctx.fillStyle = '#FFFFFF';
        ctx.fillText('基本盘扎实，全力押注 AI 算力周期', W / 2, cy0 + (LAND ? 62 : 66) * sc);

        const sums = [
          { no: 'STEP 01 · 基本盘稳健', col: '#38BDF8', big: '¥2,073 亿', desc1: '营收 YoY +8%，毛利率 56%', desc2: '营销 +19% · 云服务飙升 +35%' },
          { no: 'STEP 02 · 盈利未失速', col: '#F59E0B', big: '¥833 亿',   desc1: '剔除新 AI 产品投入后',     desc2: '核心 Non-IFRS 盈利反增 +8%' },
          { no: 'STEP 03 · 算力强投入', col: '#FACC15', big: '¥814 亿',   desc1: '单季 CapEx 同比暴增 +527%', desc2: '剔除算力预付款 FCF +169 亿' },
        ];
        const sPad = (LAND ? 62 : 34) * sc;
        const sGap = (LAND ? 22 : 18) * sc;
        const sW = LAND ? (stW - sPad * 2 - sGap * 2) / 3 : (stW - sPad * 2);
        const sH = (LAND ? 268 : 226) * sc;
        const sY0 = cy0 + (LAND ? 124 : 132) * sc;

        sums.forEach((sm, i) => {
          const cp = eOutCubic(clamp((t - (24.65 + i * 0.25)) / 0.50, 0, 1));
          if (cp <= 0.01) return;
          const bob = Math.sin(t * 2.2 + i * 1.1) * 4 * sc * cp;
          const sx = LAND ? stX + sPad + i * (sW + sGap) : stX + sPad;
          const sy = (LAND ? sY0 : sY0 + i * (sH + sGap)) + (1 - cp) * 24 * sc + bob;
          ctx.save();
          ctx.globalAlpha = outroIn * cp;
          box(sx, sy, sW, sH, 18 * sc, 'rgba(15,23,42,0.92)', `${sm.col}66`, 1.6 * sc);
          ctx.fillStyle = sm.col;
          rr(ctx, sx + 22 * sc, sy + 20 * sc, 52 * sc, 5 * sc, 3 * sc); ctx.fill();

          ctx.textAlign = 'left'; ctx.textBaseline = 'middle';
          ctx.font = `900 ${14 * sc}px "JetBrains Mono", monospace`;
          ctx.fillStyle = sm.col;
          ctx.fillText(sm.no, sx + 22 * sc, sy + 48 * sc);

          ctx.font = `900 ${(LAND ? 46 : 44) * sc}px "JetBrains Mono", monospace`;
          ctx.fillStyle = '#FFFFFF';
          ctx.fillText(sm.big, sx + 22 * sc, sy + sH * 0.48);

          ctx.font = `700 ${(LAND ? 16 : 18) * sc}px "Noto Sans SC", sans-serif`;
          ctx.fillStyle = '#CBD5E1';
          ctx.fillText(sm.desc1, sx + 22 * sc, sy + sH * 0.74);
          ctx.fillStyle = '#94A3B8';
          ctx.fillText(sm.desc2, sx + 22 * sc, sy + sH * 0.87);
          ctx.restore();
        });

        ctx.font = `700 ${13.5 * sc}px "JetBrains Mono", monospace`;
        ctx.fillStyle = '#94A3B8'; ctx.textAlign = 'center';
        ctx.fillText('数据来源：腾讯控股有限公司（0700.HK）截至 2026 年 9 月 30 日止三季度业绩公布（全文 50 页提炼）', W / 2, stY + stH - 28 * sc);
        ctx.restore();
      }
    }

    // ── 底部高清课程字幕条 ──
    const curLine = voLines.find(l => t >= l.t0 - 0.08 && t <= l.t1 + 0.14);
    if (curLine) {
      const aIn = eOutCubic(clamp((t - (curLine.t0 - 0.08)) / 0.16, 0, 1));
      const aOut = 1 - clamp((t - (curLine.t1 - 0.04)) / 0.18, 0, 1);
      const a = aIn * aOut;
      if (a > 0.01) {
        ctx.save();
        ctx.globalAlpha = a;
        const fs = (LAND ? 24 : 26) * sc;
        ctx.font = `800 ${fs}px "Noto Sans SC", sans-serif`;
        const tw = ctx.measureText(curLine.text).width;
        const bw = Math.min(W - 64 * sc, tw + 52 * sc);
        const bh = (LAND ? 52 : 58) * sc;
        const bx = (W - bw) / 2;
        const by = H - (LAND ? 78 : 118) * sc;
        box(bx, by, bw, bh, 12 * sc, 'rgba(8,14,26,0.90)', 'rgba(56,189,248,0.42)', 1.3 * sc);
        ctx.fillStyle = '#F8FAFC'; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
        ctx.fillText(curLine.text, W / 2, by + bh / 2);
        ctx.restore();
      }
    }
  },
});
