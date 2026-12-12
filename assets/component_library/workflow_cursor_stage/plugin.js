KouboCanvas.defineScene("workflow_cursor_stage", (ctx) => {
  const { data: d, style: s, el } = ctx;
  const steps = d.steps || d.items || [];
  const p = d.startWord && d.endWord ? ctx.cueSpan(d.startWord, d.endWord) : ctx.progress;
  const stepMix = p * steps.length;
  return el("div", { style: { position: "absolute", inset: 0, background: s.bg_light,
    fontFamily: s.fontFamily, padding: "10%", display: "grid", alignContent: "center", gap: "10%",
    fontSize: "2.4vmin", ...d.stageStyle } },
    el("div", { style: { display: "flex", gap: "1.5em", flexDirection: ctx.isPortrait ? "column" : "row",
      ...d.stepsStyle } }, steps.map((step, i) => {
      const k = step.cue ? ctx.cueRaw(step.cue, { dur: step.dur }) : ctx.math.clamp(stepMix - i, 0, 1);
      return el("div", { style: { position: "relative", flex: "1", padding: "1.5em", textAlign: "center",
        background: s.surface, color: k ? s.accent : s.muted, boxShadow: s.shadow, overflow: "hidden",
        borderRadius: s.radius + "px", transform: `translateY(${-0.3 * k}em)`, ...d.stepStyle } },
        step.label ?? step, el("div", { style: { position: "absolute", bottom: 0, left: 0, height: "0.18em",
          width: k * 100 + "%", background: s.accent } }));
    })),
    ctx.livePromptCursor({ ...d, progress: p, localT: ctx.localT }));
});
