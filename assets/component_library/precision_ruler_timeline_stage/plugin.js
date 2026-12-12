KouboCanvas.defineScene("precision_ruler_timeline_stage", (ctx) => {
  const { data: d, style: s, el, math: M, duration } = ctx;
  const box = (style, ...children) => el("div", { style }, ...children);
  const stops = d.milestones?.length ? d.milestones : [
    { year: 1838, title: "摩尔斯电码", columns: [{ label: "常用短码", code: "E  ·" }, { label: "罕见长码", code: "Q  −−·−" }] },
    { year: 1948, title: "信息论", text: "H(X) = −∑ p(x) log₂ p(x)" },
    { year: 2020, title: "GPT-3", mode: "hero" }
  ];
  let current = stops[0].year, velocity = 0, index = 0, mix = 0;
  let previous = ctx.cueTime(stops[0].cue || String(current), 0);
  for (let i = 1; i < stops.length; i++) {
    const stop = stops[i], key = stop.cue || String(stop.year);
    const at = ctx.cueTime(key, duration*.87*i/(stops.length-1));
    const dur = Math.min(d.travelDur ?? duration*.22, Math.max(0,at-previous)*.7);
    const p = ctx.cueRaw(key, { dur, finishAt: true, fallbackLocalT: at });
    if (!p) break;
    // 光滑插值的一阶导数给出刻度每秒位移，不依赖上一次抽帧。
    const delta = stop.year-stops[i-1].year;
    mix = M.smoothstep(0,1,p);
    velocity = dur ? delta*6*p*(1-p)/dur : 0;
    current = stops[i-1].year+delta*mix;
    previous = at;
    index = i;
  }
  const drift = ctx.cueSpan(stops[0].cue, d.endCue, { fallbackLocalT: 0, fallbackEndLocalT: duration });
  const panel = box({ position: "relative", height: ctx.isPortrait ? "47vh" : "46vmin" },
    stops.map((stop,i) => {
      const opacity = !index && !i ? 1 : i === index ? mix : i === index-1 ? 1-mix : 0;
      if (!opacity) return null;
      const hero = stop.mode === "hero";
      return box({ position: "absolute", inset: "0 6%", display: "grid", placeContent: "center",
        textAlign: "center", gap: "3vmin", color: hero ? s.ink_dark : s.ink, opacity,
        transform: `translateX(${(i === index ? 1 : -1)*(1-opacity)*15}%)`,
        background: hero ? "transparent" : s.paper, borderRadius: s.radius+"px",
        boxShadow: hero ? "none" : s.shadow, fontFamily: s.serif, fontSize: "3.5vmin", ...stop.style },
        box({ fontSize: ".72em", letterSpacing: ".2em", color: hero ? s.amber : s.muted }, stop.year),
        box({ fontFamily: hero ? s.fontFamily : s.serif, fontSize: hero ? "17vmin" : "6vmin",
          letterSpacing: hero ? "-.045em" : ".08em", fontWeight: 700 }, stop.title),
        stop.text && box({}, stop.text),
        stop.columns && box({ display: "flex", gap: "3em" }, stop.columns.map(col =>
          box({ display: "grid", gap: ".4em", borderTop: "1px solid currentColor", paddingTop: ".5em" },
            box({ fontSize: ".78em" }, col.label),
            box({ fontFamily: "monospace", fontSize: "1.42em", whiteSpace: "pre" }, col.code)))));
    }));
  return box({ position: "absolute", inset: 0, background: s.bg_dark, color: s.ink_dark,
    fontFamily: s.fontFamily, ...d.stageStyle },
    box({ position: "absolute", top: "8%", width: "100%", display: "flex", justifyContent: "center" },
      box({ background: s.surface_dark, border: "1px solid #ffffff33", borderRadius: "2em",
        padding: ".5em 1.25em", fontSize: "2.65vmin" }, d.title ?? "语言预测演变史 · 从统计频次到大语言模型")),
    box({ position: "absolute", top: "24%", width: "100%" },
      ctx.precisionRuler({ min: 1500, max: 2040, majorStep: 20, minorPerMajor: 4,
        highlights: stops.map(stop => stop.year), ...d.ticks }, current, {
        widthPct: 96, span: d.span ?? 80, velocity, accentColor: d.accentColor, ...d.ruler,
        panel: ctx.opticalTiltStage({ tiltX: 2, tiltY: 1.4-2.8*drift, ...d.optics }, panel)
      })),
    ctx.editorialChrome({ sourceNote: d.sourceNote, brandTag: d.brandTag, ...d.chrome }));
});
