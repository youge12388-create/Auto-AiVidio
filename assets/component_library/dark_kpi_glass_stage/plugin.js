KouboCanvas.defineScene("dark_kpi_glass_stage", (ctx) => {
  const { data: d, style: s, el } = ctx;
  const src = d.src || d.media || d.video;
  const p = d.cue ? ctx.cueRaw(d.cue, { dur: d.dur, finishAt: true }) : ctx.progress;
  const steps = d.steps || [];
  const glass = { background: s.surface_dark, backdropFilter: "blur(24px)", boxShadow: s.shadow,
    border: "1px solid rgba(255,255,255,0.12)", borderRadius: s.radius + "px" };
  return el("div", { style: { position: "absolute", inset: 0, display: "grid", placeItems: "center",
    background: s.bg_dark, color: s.ink_dark, fontFamily: s.fontFamily, fontSize: "2.4vmin", ...d.stageStyle } },
    el("div", { style: { position: "absolute", inset: "-6%", filter: "blur(30px)", opacity: 0.55,
      background: `radial-gradient(ellipse at ${25 + p * 50}% 40%, ${s.accent}, transparent 68%)`, ...d.bgStyle } },
      src && el("img", { src: ctx.getVideoFrame(src, ctx.t) || ctx.resolveAsset(src),
        style: { width: "100%", height: "100%", objectFit: "cover" } })),
    el("div", { style: { ...glass, padding: "1em", ...d.outerStyle } },
      el("div", { style: { ...glass, display: "grid", justifyItems: "center", gap: "1em",
        padding: "2em", ...d.innerStyle } }, d.title,
        ctx.odometerNumber(d.from ?? 0, d.value ?? d.to ?? 0, p, { ...d, fontSize: d.fontSize ?? "10vmin",
          style: { color: s.ink_dark, gap: "0.06em" }, ...d.number }),
        el("div", { style: { display: "flex", gap: ".5em", ...d.stepsStyle } },
          steps.map((step, i) => el("span", { style: { borderRadius: "2em", padding: ".3em .9em",
            background: i <= p * steps.length ? s.accent : s.surface_dark } }, step.label ?? step))))));
});
