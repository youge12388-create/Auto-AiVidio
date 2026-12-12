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
  const feed = box({ ...glass, position: "absolute", inset: "8% 5%", display: "flex", flexDirection: "column" },
    box({ padding: ".8em 1.4em", borderBottom: "1px solid #ffffff22", letterSpacing: ".09em" }, d.title ?? "txt · 草稿"),
    box({ overflow: "hidden", flex: 1, maskImage: "linear-gradient(transparent,#000 13%,#000 87%,transparent)" },
      box({ lineHeight: 1.85, transform: `translateY(${-scroll*18.5}em)`, opacity: .8-.57*fade },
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
  const card = cut < .21 && box({ ...glass, gridArea: "1 / 1", textAlign: "center", padding: "1.2em 2.4em", backdropFilter: "blur(1em)",
    transform: `translateY(${1-rise-fade}em)`, opacity: rise*(1-fade) },
    box({ color: amber, letterSpacing: ".1em" }, d.caption ?? `「${keyword}」出现次数`),
    ctx.odometerNumber(d.from ?? 0, d.value ?? 4389, roll, { fontSize: d.fontSize ?? "12vmin",
      blurY: 3, style: { color: s.ink_dark }, ...d.number }));
  const sliced = cut > 0 && box({ gridArea: "1 / 1", display: "flex", flexDirection: "column", alignItems: "center", gap: "1.2em",
    opacity: fade, fontSize: `${Math.min(5,75/(tokens.join("").length+tokens.length*1.1))}vmin` },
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
    ctx.opticalTiltStage({ tiltX: 6, tiltY: 3-scroll*5, dofBlurPx: 4, style: { color: s.ink_dark }, ...d.optics }, feed),
    box({ position: "absolute", inset: 0, display: "grid", placeItems: "center" }, card, sliced),
    ctx.editorialChrome({ sourceNote: d.sourceNote, brandTag: d.brandTag, ...d.chrome }));
});
