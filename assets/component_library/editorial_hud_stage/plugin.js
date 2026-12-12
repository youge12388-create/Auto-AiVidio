KouboCanvas.defineScene("editorial_hud_stage", (ctx) => {
  const { data: d, style: s, el } = ctx;
  const src = d.src || d.media || d.video;
  const p = d.startWord && d.endWord ? ctx.cueSpan(d.startWord, d.endWord)
    : d.cue ? ctx.cueRaw(d.cue, { dur: d.dur }) : ctx.progress;
  return el("div", { style: { position: "absolute", inset: 0, fontFamily: s.fontFamily, ...d.stageStyle } },
    src && el("img", { src: ctx.getVideoFrame(src, ctx.t) || ctx.resolveAsset(src),
      style: { width: "100%", height: "100%", objectFit: d.fit || "cover", ...d.mediaStyle } }),
    ctx.mediaHudOverlay({ ...d, localT: ctx.localT, progress: p }),
    ctx.editorialChrome({ sourceNote: d.sourceNote, brandTag: d.brandTag, style: { color: s.ink_dark }, ...d.chrome }));
});
