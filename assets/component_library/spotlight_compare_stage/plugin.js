KouboCanvas.defineScene("spotlight_compare_stage", (ctx) => {
  const { data: d, style: s, el } = ctx;
  const items = d.items || d.cards || [];
  const p = d.cue ? ctx.cueRaw(d.cue, { dur: d.dur }) : ctx.progress;
  const mix = d.activeMix ?? p * Math.max(0, items.length - 1);
  return el("div", { style: { position: "absolute", inset: 0, padding: "8%", display: "grid",
    gridTemplateRows: "minmax(0,1fr) auto", gap: "6%", background: s.bg_light, fontFamily: s.fontFamily,
    fontSize: "2.8vmin", ...d.stageStyle } },
    ctx.spotlightDeck(items, mix, { direction: ctx.isPortrait ? "column" : "row", ...d.deck }),
    d.rows?.length > 0 && ctx.metricBarCompare(d.rows,
      d.barCue ? ctx.cueRaw(d.barCue, { dur: d.barDur }) : p, { highlightIndex: d.highlightIndex, ...d.bars }));
});
