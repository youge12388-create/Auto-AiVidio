KouboCanvas.defineScene("bento_recap_stage", (ctx) => {
  const { data: d, style: s, el } = ctx;
  const p = d.startWord && d.endWord ? ctx.cueSpan(d.startWord, d.endWord) : ctx.progress;
  return el("div", { style: { position: "absolute", inset: 0, background: s.bg_light, padding: "6%",
    fontSize: "2.5vmin", fontFamily: s.fontFamily, ...d.stageStyle } },
    ctx.opticalTiltStage(d.optics, ctx.bentoRecapWall(d.items || d.cards || [], p, d)));
});
