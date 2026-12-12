KouboCanvas.defineScene("split_gauge_stage", (ctx) => {
  const { data: d, style: s, el } = ctx;
  const src = d.src || d.media || d.video;
  const key = d.cue || d.word || ctx.scene?.attention?.cue || ctx.scene?.speech_cues?.[0]?.id;
  const p = ctx.cueRaw(key, { dur: d.dur ?? Math.min(ctx.duration, 1.6), finishAt: true,
    fallbackLocalT: ctx.duration * 0.88 });
  return el("div", { style: { position: "absolute", inset: 0, padding: "7%", display: "flex", gap: "6%",
    flexDirection: ctx.isPortrait ? "column" : "row", alignItems: "center", background: s.bg_light,
    color: s.ink, fontFamily: s.fontFamily, fontSize: "3vmin", ...d.stageStyle } },
    el("div", { style: { flex: "1", alignSelf: "stretch", position: "relative", overflow: "hidden",
      display: "grid", placeItems: "center", borderRadius: s.radius + "px", boxShadow: s.shadow,
      background: s.surface, ...d.mediaStyle } },
      src ? el("img", { src: ctx.getVideoFrame(src, ctx.t) || ctx.resolveAsset(src),
        style: { position: "absolute", width: "100%", height: "100%", objectFit: d.fit || "contain" } }) : d.evidence),
    ctx.radialRing(d.value ?? 0, p, { size: Math.min(ctx.width, ctx.height) * 0.46, ...d, ...d.ring }),
    ctx.editorialChrome({ sourceNote: d.sourceNote, brandTag: d.brandTag, ...d.chrome }));
});
