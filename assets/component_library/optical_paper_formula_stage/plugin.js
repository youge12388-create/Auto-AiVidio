KouboCanvas.defineScene("optical_paper_formula_stage", (ctx) => {
  const { data: d, style: s, el, math: M, duration } = ctx;
  const box = (style, ...children) => el("div", { style }, ...children);
  const red = d.accentColor || s.vermilion;
  const direct = d.mode === "venn_derivation";
  const start = ctx.cueTime(d.vennCue, direct ? 0 : duration*.44);
  const turn = direct ? 1 : d.vennCue ? ctx.cueRaw(d.vennCue, {
    dur: duration*.09, fallbackLocalT: start }) : 0;
  const page = { position: "absolute", top: "50%", left: "50%", width: "820px", height: "800px", margin: "-400px -410px", display: "flex", flexDirection: "column",
    alignItems: "center", justifyContent: "center", fontFamily: s.serif };
  const first = ctx.cueSpan(d.startCue, d.imeCue, { fallbackLocalT: 0,
    fallbackEndLocalT: (d.vennCue ? start : duration)*.85 });
  const mark = M.smoothstep(.16,.48,first);
  const ime = M.smoothstep(.7,1,first);
  const candidates = d.candidates ?? ["生日", "圣日", "胜日"];
  const fit = (text, max) => Math.min(max, 704/Math.max(1,Array.from(String(text)).length))+"px";
  const example = turn < 1 && box({ ...page, gap: "7%", fontSize: "52px",
    transform: `translateY(${-12*turn}%)`, opacity: 1-turn },
    box({ fontSize: fit(d.example ?? "",40), opacity: M.smoothstep(0,.15,first) },
      d.example ?? "祝你生日快乐", el("span", { style: { color: red, marginLeft: ".65em" } }, "✓")),
    box({ position: "relative", fontSize: fit(d.formula ?? "P(快乐 | 生日)",78), fontWeight: 600, letterSpacing: ".01em" },
      d.formula ?? "P(快乐 | 生日)",
      ctx.svg("svg", { viewBox: "0 0 380 16", preserveAspectRatio: "none",
        style: { position: "absolute", width: "104%", height: ".26em", left: "-2%", top: "99%" } },
        ctx.svg("path", { d: "M3 13 Q114 -3 377 7 Q245 4 51 14", fill: "none", stroke: red,
          "stroke-width": 3, "stroke-linecap": "round", pathLength: 1, "stroke-dasharray": 1, "stroke-dashoffset": 1-mark })),
      box({ position: "absolute", right: "-3%", bottom: "102%", whiteSpace: "nowrap", opacity: mark,
        color: red, fontSize: ".39em", transform: "rotate(-7deg)" }, d.note ?? "高频常见")),
    box({ opacity: M.smoothstep(.45,.7,first), fontSize: fit(d.comparison ?? "",44) }, d.comparison ?? "≫ P(桌子 | she)"),
    box({ display: "flex", borderRadius: s.radius+"px", fontFamily: s.fontFamily, padding: ".3em",
      background: s.surface_dark, color: s.ink_dark, boxShadow: s.shadow, backdropFilter: "blur(1em)",
      fontSize: fit(candidates.join("    "),36), opacity: ime, transform: `translateY(${(1-ime)*.6}em)` },
      candidates.map((text,i) => box({ padding: ".45em .72em", borderRadius: ".28em",
        background: i === (d.candidateIndex ?? 0) ? red : "transparent" }, `${i+1}  ${text}`))));
  const derive = ctx.cueSpan(d.vennCue, d.endCue, { fallbackLocalT: start, fallbackEndLocalT: M.lerp(start,duration,.94) });
  const lines = d.lines ?? ["P(AB) = P(A) · P(B|A)", "P(B|A) = P(AB) / P(A)", "P(快乐 | 生日) = P(生日快乐) / P(生日)"];
  const textbook = turn > 0 && box({ ...page, opacity: turn, transform: `translateY(${(1-turn)*12}%)`,
    gap: "2%", fontSize: "40px" },
    box({ borderBottom: "1px solid currentColor", paddingBottom: ".36em", width: "90%", fontWeight: 700, textAlign: "center", fontSize: fit(d.title ?? "",42) },
      d.title ?? "联合概率与条件概率"),
    box({ width: "100%", height: "52%" }, ctx.vennOverlapDiagram(d.labelA ?? "A「生日」", d.labelB ?? "B「快乐」",
      M.invLerp(0,.6,derive), { accentColor: red, focusA: M.smoothstep(.58,.8,derive), ...d.venn })),
    lines.map((text,i) => {
      const p = ctx.cueRaw(d.lineCues?.[i], { dur: (duration-start)*.09,
        fallbackLocalT: M.lerp(start,duration,.43+.47*i/lines.length) });
      return box({ opacity: p, color: i === lines.length-1 ? red : s.ink,
        transform: `translateY(${(1-p)*.45}em)`, fontSize: fit(text,i === lines.length-1 ? 38 : 43) }, text);
    }));
  const intro = ctx.sampleCameraTrack([
    { t: 0, y: 163, zoom: 1.07, rotX: 23, rotY: -18, rotZ: 4, perspective: 760, dofPx: 19 },
    { t: .48, y: 71, zoom: 1.12, rotX: 18, rotY: -12, rotZ: 2, perspective: 800, dofPx: 17 },
    { t: 1, y: -172, zoom: 1, rotX: 14, rotY: -7, rotZ: 1, perspective: 825, dofPx: 15 }
  ], first);
  const flight = ctx.sampleCameraTrack([
    { t: 0, y: 292, zoom: 1.04, rotX: 21, rotY: 16, rotZ: -5, perspective: 780, dofPx: 18 },
    { t: .37, y: 86, zoom: 1.13, rotX: 16, rotY: 8, rotZ: -2, perspective: 810, dofPx: 16 },
    { t: .72, y: -137, zoom: 1, rotX: 14, rotY: -6, rotZ: 2, perspective: 830, dofPx: 15 },
    { t: 1, y: -275, zoom: .94, rotX: 13, rotY: -9, rotZ: 1, perspective: 820, dofPx: 17 }
  ], derive);
  const cam = ctx.sampleCameraTrack([{ ...intro, t: 0 }, { ...flight, t: 1 }], turn);
  // 旧景深端点转为中心与宽度。独立插件也接受旧倾角、透视和虚化参数。
  const o = d.optics || {};
  const band = o.focusBand;
  const optics = { ...o, cam,
    rotX: M.clamp(o.rotX ?? o.tiltX ?? cam.rotX,12,26),
    rotY: M.clamp(o.rotY ?? o.tiltY ?? cam.rotY,-26,26),
    rotZ: M.clamp(o.rotZ ?? cam.rotZ,-8,8),
    perspective: M.clamp(parseFloat(o.perspective ?? cam.perspective),700,840),
    dofPx: M.clamp(o.dofPx ?? o.dofBlurPx ?? cam.dofPx,14,20),
    focusY: o.focusY ?? (Array.isArray(band) ? (band[0]+band[1])/2 : cam.focusY),
    focusBand: Array.isArray(band) ? band[1]-band[0] : band ?? cam.focusBand };
  return box({ position: "absolute", inset: 0, background: s.paper, ...d.stageStyle },
    ctx.cinemaCameraRig({ surfaceKind: "paper", worldW: ctx.isPortrait ? 1150 : 1470, worldH: 1640,
      studioBg: "repeating-linear-gradient(5deg,#18090220 0 3px,transparent 4px 17px),linear-gradient(115deg,#513223,#201611)",
      worldBg: `linear-gradient(98deg,#6c491c35,transparent 15%,#fff4 50%,#67471b12),${s.paper}`,
      grainOpacity: s.optical_grain || .095, grainBlend: "multiply", focusAngle: cam.rotZ,
      ...optics, style: { transformOrigin: o.origin, ...o.style } },
      box({ position: "absolute", inset: "6% 7%", borderBlock: "3px double #261b1244",
        background: "repeating-linear-gradient(#4a2f191f 0 2px,transparent 2px 31px)",
        maskImage: "linear-gradient(black,transparent 20% 80%,black)" }),
      example, textbook),
    ctx.editorialChrome({ sourceNote: d.sourceNote, brandTag: d.brandTag, ...d.chrome }));
});
