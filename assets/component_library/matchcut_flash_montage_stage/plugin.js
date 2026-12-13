KouboCanvas.defineScene("matchcut_flash_montage_stage", ctx => {
  const { data: d, style: s, el, svg, math: M, width, height } = ctx;
  const box = (style, ...children) => el("div", { style }, ...children);
  const center = { position: "absolute", top: "50%", left: "50%", transform: "translate(-50%,-50%)" };
  const at = (x,y,style,...children) => box({ ...center, marginLeft: x+"px", marginTop: y+"px", ...style }, ...children);
  const text = String(d.anchorText ?? "").trim() || "相遇";
  const size = Math.min(164, Math.min(width*.60, 840)/(Array.from(text).length+.45));
  const span = Math.max(540, size*(Array.from(text).length+.45)+110);
  const paper = "#ffefce";
  const hand = '"STKaiti","KaiTi",'+s.serif;
  const wood = "repeating-linear-gradient(4deg,#1b0d051a 0 3px,transparent 4px 17px),linear-gradient(110deg,#271713,#704431,#28170e)";
  const glow = "0 0 8px #ff83c9,0 0 24px #ff228c,0 0 65px #fe1269";
  const fine = { whiteSpace: "pre", fontSize: "33px", lineHeight: 1.65 };
  const panel = (w,h,style,...children) => at(0,0,{ width: w+"px", height: h+"px", ...style },...children);
  const dots = (n,fn) => Array.from({ length: n }, (_,i) => fn(i));
  // 道具与文字分层，装饰、尾巴、署名均不参与关键词的排版。
  const worlds = {
    wechat: (label,shot) => ({
      kind: "monitor", bg: "#e6e6e8", ink: "#101510",
      props: [
        at(0,-244,{ color: "#81858a", fontSize: "34px" },label || "09:41"),
        panel(span+50,342,{ background: "linear-gradient(#a4ee77,#92e562)", borderRadius: "34px",
          boxShadow: "0 8px 20px #15442118,inset 0 2px #fff6" },
          at(-span*.23,-115,{ ...fine, opacity: .57 },shot.prefixText ?? d.prefixText ?? "亲爱的，"),
          at(span*.23,115,{ ...fine, opacity: .72 },shot.suffixText ?? d.suffixText ?? "！🎂"),
          box({ position: "absolute", top: "34%", right: "-16px", width: "38px", height: "38px",
            background: "#94ed68", transform: "rotate(45deg)" })),
        at(span/2+128,-36,{ width: "144px", height: "144px", borderRadius: "26px",
          background: "radial-gradient(circle at 68% 33%,#fff9cb 0 11%,transparent 12%),linear-gradient(28deg,#205452 40%,#77d2cd 41%)" })
      ]
    }),
    card: (label,shot) => ({
      bg: wood, ink: "#792d21", type: { fontFamily: hand, fontWeight: 500 },
      props: panel(span+320,715,{ background: paper, boxShadow: "0 25px 51px #100200c9",
        outline: "3px double #b58b48", outlineOffset: "-35px" },
        at(-span*.26,-218,{ ...fine, fontFamily: hand, fontSize: "42px", color: "#926636" },label || "致老朋友"),
        at(span*.17,204,{ ...fine, fontFamily: hand, color: "#724835" },shot.signature ?? "惦念你的朋友  敬上"),
        at(span*.39,269,{ width: "55px", height: "55px", border: "6px double #ac4529", transform: "translate(-50%,-50%) rotate(-10deg)" }))
    }),
    ktv: label => ({
      bg: "radial-gradient(ellipse at 60% 70%,#922578,#341562 45%,#10051f 80%)", ink: "white",
      type: { textShadow: "0 6px #361056,0 0 23px #ff6ad8", WebkitTextStroke: "3px #f8e5ff" },
      props: [dots(27,i => at((i*311)%1560-780,(i*137)%850-425,{
        width: (54+i%5*33)+"px", aspectRatio: "1", borderRadius: "50%", filter: "blur(17px)",
        background: ["#ff68a9","#539aff","#ffb949"][i%3], opacity: .25+.09*(i%4) })),
        at(0,218,{ color: "#ffd4f0", fontSize: "44px", textShadow: glow },label)]
    }),
    book: (label,shot) => ({
      kind: "paper", bg: "linear-gradient(90deg,#9e8868,#fff8df 22%,#efe5ce 91%,#b39876)", ink: "#28231c",
      type: { fontFamily: s.serif },
      props: [at(0,-405,{ ...fine, fontFamily: s.serif, color: "#62553e" },label || "第七章　来信"),
        [shot.before ?? "　　傍晚，邮差把那封信放在窗台上。\n纸张的折痕已经发白，信封却仍然完好。\n　　他拆开信，熟悉的字迹映入眼帘。",
         shot.after ?? "　　只有这么短短的一行字。他把信纸\n沿着原来的折痕叠好，收进书页之间。\n窗外的路灯一盏接一盏地亮了起来。"]
          .map((para,i) => at(0,i ? 236 : -236,{ ...fine, fontFamily: s.serif,
            color: "#4c4236", letterSpacing: ".07em", filter: "blur(2.6px)" },para))]
    }),
    lockscreen: (label,shot) => ({
      kind: "dark_monitor", bg: "radial-gradient(ellipse at 84% 65%,#ffa071,#cb507e 32%,#4f4789 53%,#18284b)", ink: "#fff",
      props: [at(0,-315,{ color: "#fffb", fontSize: "120px", fontWeight: 300 },label || "09:41"),
        panel(span+65,348,{ background: "linear-gradient(130deg,#ffffff59,#33142555)", border: "2px solid #fff6",
          borderRadius: "64px", boxShadow: "0 23px 69px #330b283b,inset 0 1px #fff7" },
          at(0,-119,{ ...fine, width: "79%", display: "flex", gap: "17px", alignItems: "center", color: "#fffe" },
            box({ position: "relative", width: "48px", height: "48px", borderRadius: "13px", background: "#42d859" },
              panel(32,25,{ background: "white", borderRadius: "50%" })),
            shot.appName ?? "信息",box({ marginLeft: "auto", fontSize: "28px" },shot.time ?? "刚刚"))) ]
    }),
    led: () => ({
      bg: "#110d0b", ink: "#ff3820", type: { fontWeight: 900, textShadow: "0 0 12px #ff2700" },
      props: panel(span+340,400,{ border: "18px ridge #4a4140", background: "#340b05", boxShadow: "0 0 90px #ff30122b" }),
      front: panel(span+302,360,{ background: "radial-gradient(circle,transparent 0 4px,#120907 5px) 0 0 / 12px 12px" })
    }),
    code: (label,shot) => ({
      kind: "dark_monitor", bg: "#121726", ink: "#fbbd7e", type: { fontFamily: "Consolas,monospace" },
      props: [at(0,-216,{ ...fine, color: "#90bedc", fontFamily: "Consolas,monospace" },
          label || 'def greet(name):\n    print(name,'),
        panel(width*1.1,232,{ background: "#28354c", borderLeft: "6px solid #749bff" }),
        ...[-1,1].map(dir => at(dir*(span/2-29),0,{ color: "#8494ae", fontSize: "98px" },'"')),
        at(0,218,{ ...fine, color: "#ce92fc", fontFamily: "Consolas,monospace" },
          shot.after ?? '    )\n\ngreet("Alice")')]
    }),
    neon: () => ({
      bg: "#130c19", ink: "transparent", type: { WebkitTextStroke: "5px #ffdfef", textShadow: glow },
      props: [dots(14,i => box({ position: "absolute", top: (i*8)+"%", height: "8%", width: "100%",
        background: `repeating-linear-gradient(90deg,#402334 0 201px,#190d15 203px 211px) ${i%2*105}px 0`,
        borderBottom: "7px solid #180d13", boxShadow: "inset 0 5px #ffffff0a" })),
        panel(span+61,337,{ border: "7px solid #ffc6e5", borderRadius: "100px", boxShadow: glow })]
    }),
    banner: label => ({
      bg: "linear-gradient(#80a6b7,#f5dabe)", ink: "#ffe58b", type: { fontFamily: hand, textShadow: "0 4px #731415" },
      props: [svg("svg",{ viewBox: "0 0 1600 500", preserveAspectRatio: "none",
        style: { ...center, width: "100%", height: "570px", filter: "drop-shadow(0 29px 18px #48251c66)" } },
        svg("path",{ d:"M0 0 Q800 160 1600 0 V400 Q800 550 0 400Z", fill:"#ba101b", stroke:"#8f1018", "stroke-width":8 })),
        panel(span+100,298,{ background: "repeating-linear-gradient(97deg,transparent,#5c000024 81px,#ffdddd19 104px,transparent 138px)" }),
        at(0,368,{ fontSize: "36px", color: "#432c24" },label)]
    }),
    notice: (label,shot) => ({
      kind: "paper", bg: "#f6f6f3", ink: "#161616", type: { fontFamily: s.serif, fontWeight: 900 },
      props: [at(0,-239,{ width: "72%", textAlign: "center", fontSize: "54px", fontFamily: s.serif,
        paddingBottom: "26px", borderBottom: "9px double currentColor", color: "#b51f24" },label || "本周五团建通知"),
        at(-88,260,{ ...fine, fontFamily: s.serif, color: "#474444", fontSize: "29px" },
          shot.after ?? "一、请于下午三点在一楼集合。\n二、请各组提前确认参加人数。\n\n物业通知　·　周末设备检修"),
        at(span*.34,292,{ width: "206px", height: "206px", borderRadius: "50%", border: "10px double #b3161cc4",
          color: "#b3161cc4", fontSize: "108px", textAlign: "center", lineHeight: "182px" },"★")]
    }),
    imessage: label => ({
      kind: "monitor", bg: "#fafafa", ink: "#fff", type: { fontWeight: 500 },
      props: [panel(span+55,306,{ borderRadius: "146px", background: "linear-gradient(#369cff,#0573ef)" },
        box({ position: "absolute", bottom: 0, right: "-10px", width: "102px", height: "84px",
          background: "#0876ef", borderBottomLeftRadius: "100%", clipPath: "polygon(0 0,100% 100%,0 100%)" })),
        at(0,238,{ fontSize: "36px", color: "#76767e" },label)]
    }),
    vinyl: label => ({
      bg: "repeating-radial-gradient(circle,#131316 0 3px,#313137 4px,#101012 6px)", ink: "#ffefda",
      type: { fontFamily: s.serif },
      props: panel(span+318,span+318,{ borderRadius: "50%", background: "linear-gradient(35deg,#923825,#db6034)",
        border: "12px double #2a1617", boxShadow: "inset 0 0 0 20px #ca502f,inset 0 0 0 24px #f1af78" },
        at(0,-224,{ fontSize: "34px", letterSpacing: "7px", color: "#441e18" },label),
        at(0,176,{ width: "38px", height: "38px", borderRadius: "50%", background: "#191717" }))
    })
  };
  const names = Object.keys(worlds);
  const list = Array.isArray(d.shots) && d.shots.length ? d.shots : names;
  const shots = list.map((item,i) => {
    const shot = typeof item === "string" ? { kind: item } : item || {};
    const kind = Object.hasOwn(worlds,shot.kind) ? shot.kind : names[i%names.length];
    const dur = M.clamp(Number(shot.dur ?? d.shotDur) || .22,.2,.4);
    return { dur, render: ({ shotP }) => {
      const world = worlds[kind](String(shot.label ?? d.label ?? ""),shot);
      const full = ["wechat","lockscreen","imessage"].includes(kind);
      const sign = i%2 ? -1 : 1;
      // 世界原点、透视消失点和快闪微推的变换中心重合，切换材质不改变锚点。
      const cam = { rotX: 14+i%5*2+shotP, rotY: sign*(9+i%4*3), rotZ: sign*(i%5-2),
        zoom: full ? 1.32 : 1, perspective: 780, focusAngle: sign*4, focusBand: .23, dofPx: 16+i%4 };
      return ctx.cinemaCameraRig({ cam, worldW: width*(full ? 2.15 : 1.4), worldH: height*(full ? 2.15 : 1.42),
        worldStyle: full ? { border: "none", borderRadius: 0, boxShadow: "none" } : undefined,
        surfaceKind: world.kind || "bare", worldBg: world.bg, studioBg: world.bg,
        grainOpacity: s.optical_grain || .064, style: d.stageStyle }, world.props,
        el("div",{ dataset: { world: kind }, style: { ...center, whiteSpace: "pre", width: "max-content",
          fontSize: size+"px", lineHeight: 1, fontWeight: 700, color: world.ink, ...world.type } },text),
        world.front);
    }};
  });
  const t = Math.max(0,ctx.localT-ctx.cueTime(d.startCue,0));
  // 抵消累加 0.22 秒产生的浮点尾差，切点帧属于新镜头。
  return ctx.flashMontage(shots,t+1e-9,{ shutterFlash: d.shutterFlash, zoomTo: 1.048 });
});
