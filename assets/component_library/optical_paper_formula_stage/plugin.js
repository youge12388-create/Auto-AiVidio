KouboCanvas.defineScene("optical_paper_formula_stage", (ctx) => {
  const { data: d, style: s, el, math: M, duration } = ctx;
  const box = (style, ...children) => el("div", { style }, ...children);
  const red = d.accentColor || s.vermilion;
  const direct = d.mode === "venn_derivation";
  const start = ctx.cueTime(d.vennCue, direct ? 0 : duration*.44);
  const turn = direct ? 1 : d.vennCue ? ctx.cueRaw(d.vennCue, {
    dur: duration*.09, fallbackLocalT: start }) : 0;
  const page = { position: "absolute", inset: "9% 7%", display: "flex", flexDirection: "column",
    alignItems: "center", justifyContent: "center", fontFamily: s.serif };
  const first = ctx.cueSpan(d.startCue, d.imeCue, { fallbackLocalT: 0,
    fallbackEndLocalT: (d.vennCue ? start : duration)*.85 });
  const mark = M.smoothstep(.16,.48,first);
  const ime = M.smoothstep(.7,1,first);
  const candidates = d.candidates ?? ["生日", "圣日", "胜日"];
  const example = turn < 1 && box({ ...page, gap: "7%", fontSize: "5vmin",
    transform: `translateY(${-12*turn}%)`, opacity: 1-turn },
    box({ fontSize: ".74em", opacity: M.smoothstep(0,.15,first) },
      d.example ?? "祝你生日快乐", el("span", { style: { color: red, marginLeft: ".65em" } }, "✓")),
    box({ position: "relative", fontSize: "1.42em", fontWeight: 600, letterSpacing: ".01em" },
      d.formula ?? "P(快乐 | 生日)",
      ctx.svg("svg", { viewBox: "0 0 380 16", preserveAspectRatio: "none",
        style: { position: "absolute", width: "104%", height: ".26em", left: "-2%", top: "99%" } },
        ctx.svg("path", { d: "M3 13 Q114 -3 377 7 Q245 4 51 14", fill: "none", stroke: red,
          "stroke-width": 3, "stroke-linecap": "round", pathLength: 1, "stroke-dasharray": 1, "stroke-dashoffset": 1-mark })),
      box({ position: "absolute", left: "100%", bottom: "90%", whiteSpace: "nowrap", opacity: mark,
        color: red, fontSize: ".39em", transform: "rotate(-7deg)" }, d.note ?? "高频常见")),
    box({ opacity: M.smoothstep(.45,.7,first), fontSize: ".86em" }, d.comparison ?? "≫ P(桌子 | she)"),
    box({ display: "flex", borderRadius: s.radius+"px", fontFamily: s.fontFamily, padding: ".3em",
      background: s.surface_dark, color: s.ink_dark, boxShadow: s.shadow, backdropFilter: "blur(1em)",
      fontSize: ".69em", opacity: ime, transform: `translateY(${(1-ime)*.6}em)` },
      candidates.map((text,i) => box({ padding: ".45em .72em", borderRadius: ".28em",
        background: i === (d.candidateIndex ?? 0) ? red : "transparent" }, `${i+1}  ${text}`))));
  const derive = ctx.cueSpan(d.vennCue, d.endCue, { fallbackLocalT: start, fallbackEndLocalT: M.lerp(start,duration,.94) });
  const lines = d.lines ?? ["P(AB) = P(A) · P(B|A)", "P(B|A) = P(AB) / P(A)", "P(快乐 | 生日) = P(生日快乐) / P(生日)"];
  const textbook = turn > 0 && box({ ...page, opacity: turn, transform: `translateY(${(1-turn)*12}%)`,
    gap: "2%", fontSize: "3.6vmin" },
    box({ borderBottom: "1px solid currentColor", paddingBottom: ".36em", width: "90%", fontWeight: 700 },
      d.title ?? "联合概率与条件概率"),
    box({ width: "100%", height: "54%" }, ctx.vennOverlapDiagram(d.labelA ?? "A「生日」", d.labelB ?? "B「快乐」",
      M.invLerp(0,.6,derive), { accentColor: red, focusA: M.smoothstep(.58,.8,derive), ...d.venn })),
    lines.map((text,i) => {
      const p = ctx.cueRaw(d.lineCues?.[i], { dur: (duration-start)*.09,
        fallbackLocalT: M.lerp(start,duration,.43+.47*i/lines.length) });
      return box({ opacity: p, color: i === lines.length-1 ? red : s.ink,
        transform: `translateY(${(1-p)*.45}em)`, fontSize: i === lines.length-1 ? ".92em" : "1.1em" }, text);
    }));
  return box({ position: "absolute", inset: 0, background: s.paper, ...d.stageStyle },
    ctx.opticalTiltStage({ tiltX: 5, tiltY: -3+ctx.progress*2, dofBlurPx: 4, focusBand: [.19,.81],
      grainOpacity: s.optical_grain || .095, style: { background: `linear-gradient(115deg,#fff5,transparent 55%,#7139070c),${s.paper}` },
      ...d.optics }, example, textbook),
    ctx.editorialChrome({ sourceNote: d.sourceNote, brandTag: d.brandTag, ...d.chrome }));
});
