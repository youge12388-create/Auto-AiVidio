KouboCanvas.defineScene("dark_corpus_odometer_stage", (ctx) => {
  const { data: d, style: s, el, math: M, duration } = ctx;
  const box = (style, ...children) => el("div", { style }, ...children);
  const sources = d.lines?.length ? d.lines : [
    "我早上喝了一杯咖啡，窗外刚刚开始下雨。", "车站的钟慢了五分钟，几位乘客撑着伞。", "咖啡店在街角，门口挂着一串风铃。",
    "今天早上的报纸还放在木桌上。", "朋友写信说，家乡的桂花已经开了。", "她将两杯咖啡放在靠窗的位置。",
    "清晨的河面上有一层薄雾。", "火车经过隧道，座位旁的书页轻轻翻动。", "昨晚读到的那段话，我早上又读了一遍。",
    "一杯热茶，一份刚刚出炉的面包。", "他习惯在早餐后散步，顺路买杯咖啡。", "等到日落时，广场上响起了音乐。",
    "窗边的植物又长出了两片新叶。", "路灯下的自行车座上落满了水珠。", "我早上在书店遇到一位老朋友。",
    "如果你也喜欢咖啡，下次来尝尝这家店。", "电梯门开了，楼道里传来脚步声。", "我们沿着河岸走到桥的另一端。",
    "那只橘猫又躺在了收银台旁。", "他端着咖啡，低头看了看手表。", "我把那张车票夹在了书里。",
    "附近的市场早上六点开门。", "这班车只在周末停靠小镇。", "她把咖啡豆倒进一只玻璃罐。",
    "等雨停了，我们再去寄信。", "沿路的梧桐树已经开始落叶。", "一杯咖啡还没喝完，电话就响了。",
    "今天的晚霞像一幅水彩画。", "远处的轮船慢慢驶出了港口。", "我早上出门时忘了带钥匙。"
  ];
  const keyword = d.keyword ?? "咖啡";
  const amber = d.heatColor || s.amber;
  const scroll = ctx.cueSpan(d.startCue, d.endCue, { fallbackLocalT: 0, fallbackEndLocalT: duration });
  const roll = ctx.cueRaw(d.countCue || d.cue, { dur: d.dur ?? duration*.36, finishAt: true,
    fallbackLocalT: duration*(d.tokenizeCue ? .46 : .82) });
  const cut = d.tokenizeCue ? ctx.cueRaw(d.tokenizeCue, { dur: d.tokenizeDur ?? duration*.34,
    fallbackLocalT: duration*.55 }) : 0;
  const fade = M.smoothstep(0,.21,cut);
  const tokens = d.tokens ?? ["我","早上","喝了","一杯","咖啡"];
  const pair = Math.floor(M.smoothstep(.62,1,cut)*Math.max(0,tokens.length-2));
  const glass = { borderRadius: s.radius+"px", border: "1px solid #ffffff2b",
    boxShadow: s.shadow, background: s.surface_dark, overflow: "hidden" };
  const cam = ctx.sampleCameraTrack([
    { t: 0, x: 47, y: 102, zoom: .93, rotX: 23, rotY: 18, rotZ: -5, perspective: 742, dofPx: 19 },
    { t: .44, x: -28, y: 14, zoom: 1.06, rotX: 19, rotY: 11, rotZ: -2, perspective: 790, dofPx: 17 },
    { t: .78, x: 12, y: -16, zoom: 1.08, rotX: 15, rotY: -10, rotZ: 4, perspective: 814, dofPx: 16 },
    { t: 1, x: 0, y: 0, zoom: 1, rotX: 13, rotY: -14, rotZ: 3, perspective: 830, dofPx: 18 }
  ], ctx.progress);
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
  const travel = ctx.cueTime(d.endCue,duration)-ctx.cueTime(d.startCue,0);
  const blur = scroll > 0 && scroll < 1 ? Math.min(3.8, 7/travel + Math.abs(cam.vy)*.002) : 0;
  const feed = box({ ...glass, position: "absolute", inset: "1.5%", display: "flex", flexDirection: "column" },
    box({ padding: ".7em 1em", display: "flex", alignItems: "center", gap: ".42em",
      background: "#353539", borderBottom: "1px solid #ffffff22", letterSpacing: ".09em" },
      ["#ff6058","#ffbd44","#28c840"].map(background => box({ background, width: ".6em", height: ".6em", borderRadius: "50%" })),
      box({ width: ".6em" }), d.title ?? "txt · 草稿"),
    box({ overflow: "hidden", flex: 1, maskImage: "linear-gradient(transparent,#000 13%,#000 87%,transparent)" },
      box({ lineHeight: 1.85, filter: `blur(${blur.toFixed(2)}px)`, transform: `translateY(${-scroll*18.5}em)`, opacity: .8-.57*fade },
        Array.from({ length: 46 }, (_, i) => {
          const line = String(sources[i % sources.length]);
          return box({ whiteSpace: "nowrap", paddingLeft: "1em" },
            el("span", { style: { fontFamily: "monospace", marginRight: "1.4em", opacity: .45 } },
              String((d.firstLine ?? 1)+i).padStart(4,"0")),
            (keyword ? line.split(keyword) : [line]).map((part,j) => [
              j > 0 && el("span", { style: { color: amber, border: "1px solid currentColor", padding: "0 .13em",
                background: `color-mix(in srgb,${amber} 19%,transparent)`, borderRadius: ".18em" } }, keyword), part]));
        }))));
  const rise = M.smoothstep(0,.22,roll);
  const card = cut < .21 && box({ ...glass, position: "absolute", top: "50%", left: "50%",
    textAlign: "center", width: "max-content", padding: "1em 1.7em", backdropFilter: "blur(19px)",
    boxShadow: `0 44px 68px #0009,inset 0 1px #fff5,0 0 54px color-mix(in srgb,${amber} 19%,transparent)`,
    transform: `translate(-50%,-50%) translateZ(56px) translateY(${1-rise-fade}em)`, opacity: rise*(1-fade) },
    box({ color: amber, letterSpacing: ".1em", fontSize: Math.min(32,460/(d.caption?.length || keyword.length+6))+"px" }, d.caption ?? `「${keyword}」出现次数`),
    ctx.odometerNumber(d.from ?? 0, d.value ?? 4389, roll, { fontSize: d.fontSize ?? Math.min(132, 720/Math.max(5,String(d.value ?? 4389).length+1)),
      blurY: 3, style: { color: s.ink_dark, textShadow: `0 0 .4em color-mix(in srgb,${amber} 40%,transparent)` }, ...d.number }));
  const sliced = cut > 0 && box({ position: "absolute", left: "50%", top: "50%", width: "max-content",
    transform: "translate(-50%,-50%) translateZ(38px)", display: "flex", flexDirection: "column", alignItems: "center", gap: "1.2em",
    opacity: fade, fontSize: `${Math.min(5,59/Math.max(1,tokens.join("").length+tokens.length*1.1))}vmin` },
    box({ display: "flex", gap: `${.22*cut}em` }, tokens.map((text,i) => {
      const p = M.smoothstep(.12,.3,cut-.34*i/tokens.length);
      return box({ padding: `.22em ${.32*p}em`, borderRadius: ".18em", background: s.surface_dark,
        border: `.04em solid rgba(255,255,255,${p})`,
        color: cut > .62 && (i === pair || i === pair+1) ? amber : s.ink_dark }, text);
    })),
    tokens.length > 1 && box({ opacity: M.smoothstep(.59,.72,cut), color: amber, fontFamily: s.serif },
      tokens[pair], " → ", tokens[pair+1]));
  return box({ position: "absolute", inset: 0, color: s.ink_dark, background: s.bg_dark,
    fontFamily: s.fontFamily, fontSize: "2.65vmin", ...d.stageStyle },
    ctx.cinemaCameraRig({ surfaceKind: "dark_monitor", worldW: ctx.width*1.08, worldH: ctx.height*1.06,
      glare: .13, focusAngle: cam.rotZ, ...optics,
      style: { color: s.ink_dark, transformOrigin: o.origin, ...o.style } }, feed, card, sliced),
    ctx.editorialChrome({ sourceNote: d.sourceNote, brandTag: d.brandTag, ...d.chrome }));
});
