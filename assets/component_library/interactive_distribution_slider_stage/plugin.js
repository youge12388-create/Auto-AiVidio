KouboCanvas.defineScene("interactive_distribution_slider_stage", (ctx) => {
  const { data: d, style: s, el, duration, math: M } = ctx;
  const items = d.items ?? [
    { label: "早上", prob: .0812 }, { label: "是", prob: .0644 }, { label: "在", prob: .0533 },
    { label: "的", prob: .0298 }, { label: "喝了", prob: .0143 }, { label: "</s>", prob: .0026 }
  ];
  const zero = ctx.cueTime(d.zeroCue, duration*.14);
  const one = ctx.cueTime(d.oneCue, duration*.48);
  const high = ctx.cueTime(d.highCue, duration*.91);
  const warm = ctx.cueSpan(d.zeroCue, d.oneCue, { fallbackLocalT: zero, fallbackEndLocalT: one });
  const climb = ctx.cueRaw(d.highCue, { dur: Math.max(0, high-one)*.49, finishAt: true, fallbackLocalT: high });
  const temp = d.temperature ?? (M.smoothstep(0,1,warm) + ((d.highTemp ?? 2.5)-1)*M.smoothstep(0,1,climb));
  // 在 T=1 的平台期按候选权重抽样。每个拍点单独散列，跳帧与倒放保持同一结果。
  const sampling = ctx.cueSpan(d.oneCue, d.sampleCue, { fallbackLocalT: one, fallbackEndLocalT: one+(high-one)*.45 });
  let selected = d.selectedIndex ?? Math.min(1,items.length-1);
  if (sampling < 1) {
    let seed = (d.seed ?? 17) + Math.floor(sampling*9);
    seed = Math.imul(seed ^ (seed >>> 16), 0x45d9f3b);
    seed = Math.imul(seed ^ (seed >>> 16), 0x45d9f3b);
    const weights = items.map(item => M.clamp(Number(item.prob) || 0,0,1));
    let draw = (seed >>> 0)/4294967296 * weights.reduce((a,b) => a+b,0);
    selected = weights.findIndex(w => (draw -= w) < 0);
  }
  const caption = d.caption ?? (temp <= .03 ? "只选概率最高的词" : temp > 1 ? "温度升高，候选词的概率更接近" :
    warm < 1 ? "候选词逐渐展开" : sampling < 1 ? "按概率抽取下一个词" : `采样命中「${items[selected]?.label ?? "—"}」`);
  return el("div", { style: { position: "absolute", inset: 0, background: s.bg_dark,
    color: s.ink_dark, fontFamily: s.fontFamily, ...d.stageStyle } },
    ctx.opticalTiltStage({ tiltX: 2, tiltY: 1-2*warm, dofBlurPx: 2, focusBand: [.08,.92],
      style: { color: s.ink_dark, display: "grid", placeItems: "center" }, ...d.optics },
      el("div", { style: { width: ctx.isPortrait ? "86%" : "64%" } },
        el("div", { style: { fontSize: "3.5vmin", fontFamily: s.serif, marginBottom: ".85em" } },
          d.title ?? "「我」之后，下一个词是什么？"),
        ctx.distributionSliderChart(items, temp, { displayMode: d.displayMode ?? "raw_at_1",
          selectedIndex: temp === 1 ? selected : -1, caption, accentColor: d.accentColor,
          heatColor: d.heatColor, ...d.chart }))),
    ctx.editorialChrome({ sourceNote: d.sourceNote, brandTag: d.brandTag, ...d.chrome }));
});
