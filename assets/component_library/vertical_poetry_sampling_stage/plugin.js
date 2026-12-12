/* 暗房竖排古诗语料墙与概率采样收束舞台（支持独立入库 hub promote） */
KouboCanvas.defineScene("vertical_poetry_sampling_stage", (ctx) => {
  const { el, style: s, data: d, math: M, duration } = ctx;
  const box = (style, ...children) => el("div", { style }, ...children);
  const red = d.accentColor || s.vermilion || "#C95238";
  const amber = d.heatColor || s.amber || "#D6A358";
  const ink = s.ink_dark || "#F2EFE8";
  const bg = s.bg_dark || "#12110F";

  const poems = d.poems?.length ? d.poems : [
    ["千山鸟飞尽", "万径人踪灭", "孤舟蓑笠翁", "独钓寒江雪"],
    ["床前明月光", "疑是地上霜", "举头望明月", "低头思故乡"],
    ["春眠不觉晓", "处处闻啼鸟", "夜来风雨声", "花落知多少"],
    ["白日依山尽", "黄河入海流", "欲穷千里目", "更上一层楼"],
    ["空山不见人", "但闻人语响", "返景入深林", "复照青苔上"],
    ["独坐幽篁里", "弹琴复长啸", "深林人不知", "明月来相照"],
    ["松下问童子", "言师采药去", "只在此山中", "云深不知处"],
    ["红豆生南国", "春来发几枝", "愿君多采撷", "此物最相思"],
  ];
  const sampledLines = d.sampledLines?.length ? d.sampledLines : ["千山鸟飞尽", "明月照孤舟"];
  const highlightTokens = d.highlightTokens?.length ? d.highlightTokens : ["千", "山", "鸟", "飞", "尽", "明", "月", "孤", "舟"];

  const wallIn = M.smoothstep(0, 0.22, ctx.progress);
  const drift = ctx.progress;
  const line1P = ctx.cueRaw(d.line1Cue, { dur: 1.6, finishAt: false, fallbackLocalT: duration * 0.36 });
  const line2P = ctx.cueRaw(d.line2Cue, { dur: 1.8, finishAt: false, fallbackLocalT: duration * 0.56 });
  const footP = ctx.cueRaw(d.footerCue, { dur: 1.2, finishAt: false, fallbackLocalT: duration * 0.78 });

  // Build classical vertical typesetting columns
  const cols = [];
  poems.forEach((poem, pIdx) => {
    poem.forEach((line, lIdx) => {
      const colIdx = pIdx * 4 + lIdx;
      const chars = Array.from(line);
      const colNode = box({
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        gap: "0.42em",
        opacity: 0.38 + 0.18 * Math.sin(drift * 4.2 + colIdx * 0.75),
      }, chars.map((ch, cIdx) => {
        const tokIdx = highlightTokens.indexOf(ch);
        const phase = tokIdx >= 0 ? M.clamp((drift - 0.04 - tokIdx * 0.05) / 0.18, 0, 1) : 0;
        const glow = tokIdx >= 0 && phase > 0 && phase < 1 ? Math.sin(phase * Math.PI) : (tokIdx >= 0 && drift > 0.20 ? 0.72 : 0);
        return el("span", {
          style: {
            display: "inline-grid",
            placeItems: "center",
            width: "1.45em",
            height: "1.45em",
            borderRadius: "0.18em",
            color: glow > 0.30 ? amber : ink,
            border: glow > 0.40 ? `1.2px solid ${amber}` : "1px solid transparent",
            background: glow > 0.40 ? `rgba(214, 163, 88, ${(glow * 0.28).toFixed(3)})` : "transparent",
            boxShadow: glow > 0.50 ? `0 0 22px rgba(214, 163, 88, ${(glow * 0.42).toFixed(3)})` : "none",
          },
        }, ch);
      }));
      cols.push(colNode);
    });
  });

  const wall = box({
    position: "absolute",
    inset: "6% -8% 28% -8%",
    display: "flex",
    flexDirection: "row-reverse",
    justifyContent: "center",
    alignItems: "flex-start",
    gap: "1.35em",
    fontFamily: s.serif,
    fontSize: ctx.isPortrait ? "3.0vmin" : "2.6vmin",
    opacity: wallIn * 0.92,
    transform: `translateX(${((drift - 0.5) * 3.8).toFixed(2)}%) translateY(${((0.5 - drift) * 2.2).toFixed(2)}%)`,
    maskImage: "radial-gradient(ellipse 78% 72% at 50% 42%, #000 32%, transparent 96%)",
    WebkitMaskImage: "radial-gradient(ellipse 78% 72% at 50% 42%, #000 32%, transparent 96%)",
  }, cols);

  const renderCalligraphyLine = (text, prog, sizeVmin) => {
    const chars = Array.from(text);
    return box({
      display: "flex",
      justifyContent: "center",
      gap: "0.16em",
      fontFamily: s.serif,
      fontSize: `${sizeVmin}vmin`,
      fontWeight: 600,
      letterSpacing: "0.08em",
      color: ink,
      textShadow: "0 6px 28px rgba(0,0,0,0.72)",
    }, chars.map((ch, i) => {
      const cp = M.smoothstep(0, 1, M.clamp((prog * chars.length - i * 0.72) / 1.15, 0, 1));
      return el("span", {
        style: {
          display: "inline-block",
          opacity: cp,
          transform: `translateY(${((1 - cp) * 18).toFixed(1)}px)`,
          filter: cp < 0.98 ? `blur(${((1 - cp) * 4).toFixed(1)}px)` : "none",
        },
      }, ch);
    }));
  };

  return box({
    position: "absolute",
    inset: 0,
    overflow: "hidden",
    background: `radial-gradient(ellipse 70% 55% at 50% 42%, #1d1a16 0%, ${bg} 78%)`,
    color: ink,
    fontFamily: s.fontFamily,
    ...d.stageStyle,
  },
    ctx.opticalTiltStage({
      tiltX: 4,
      tiltY: -2.2 + drift * 4.4,
      dofBlurPx: 3.5,
      focusBand: [0.18, 0.80],
      grainOpacity: 0.06,
      style: { color: ink },
      ...d.optics,
    }, wall),
    // Subtle dark gradient vignette to anchor foreground calligraphy
    box({
      position: "absolute",
      inset: 0,
      background: "linear-gradient(180deg, rgba(18,17,15,0.22) 0%, rgba(18,17,15,0.08) 44%, rgba(18,17,15,0.88) 76%, rgba(18,17,15,0.96) 100%)",
      pointerEvents: "none",
    }),
    // Top subtle badge
    box({
      position: "absolute",
      top: "9%",
      left: 0,
      right: 0,
      display: "flex",
      justifyContent: "center",
      opacity: wallIn * 0.88,
    }, box({
      padding: "0.42em 1.15em",
      borderRadius: "2em",
      background: "rgba(255,255,255,0.06)",
      border: "1px solid rgba(255,255,255,0.16)",
      fontSize: "2.35vmin",
      letterSpacing: "0.12em",
      color: amber,
    }, d.badge || "五言绝句语料 · 统计概率采样")),
    // Foreground sampled couplet
    box({
      position: "absolute",
      left: "8%",
      right: "8%",
      bottom: "24%",
      display: "flex",
      flexDirection: "column",
      alignItems: "center",
      gap: "2.2vmin",
    },
      renderCalligraphyLine(sampledLines[0] || "", line1P, ctx.isPortrait ? 7.6 : 6.4),
      sampledLines[1] && renderCalligraphyLine(sampledLines[1], line2P, ctx.isPortrait ? 7.6 : 6.4),
      box({
        marginTop: "1.6vmin",
        width: `${(footP * 24).toFixed(1)}%`,
        height: "1.5px",
        background: `linear-gradient(90deg, transparent, ${red}, transparent)`,
        opacity: footP,
      }),
      box({
        fontSize: "2.55vmin",
        letterSpacing: "0.14em",
        color: "rgba(242,239,232,0.74)",
        fontFamily: s.serif,
        opacity: footP,
        transform: `translateY(${((1 - footP) * 12).toFixed(1)}px)`,
      }, d.footer || "统计查表 → 自回归采样 · 大语言模型的起点")
    ),
    ctx.editorialChrome({ sourceNote: d.sourceNote, brandTag: d.brandTag, ...d.chrome })
  );
});
