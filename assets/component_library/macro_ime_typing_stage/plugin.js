KouboCanvas.defineScene("macro_ime_typing_stage", ctx => {
  const { data: d, style: s, el, math: M, duration, localT, width, height } = ctx;
  const box = (style, ...children) => el("div", { style }, ...children);
  const text = value => typeof value === "string" || typeof value === "number" ? String(value) : "";
  const keys = Array.from(text(d.pinyin ?? "shiguang"));
  const items = Array.isArray(d.candidates) ? d.candidates : ["时光", "拾光", "试光"];
  const candidates = items.map(item => ({
    word: text(item) || text(item?.word) || text(item?.text) || text(item?.label),
    tag: text(item?.tag) || text(item?.badge) || text(item?.note)
  })).filter(item => item.word);
  const label = text(d.label) || text(d.label?.text);
  const target = text(d.label?.target), subtext = text(d.label?.subtext);
  const start = ctx.cueTime(d.startCue, 0);
  const finish = ctx.cueTime(d.imeCue, M.lerp(start, duration, .55));
  // 键位可单独挂语音词。未指定的键在起止词之间均匀落下，乱序时间不会跳字。
  let count = 0;
  while (count < keys.length) {
    const at = d.keyTimes?.[count] ?? M.lerp(start, finish, (count+1)/keys.length);
    if (!ctx.cueRaw(d.keyCues?.[count], { dur: 0, fallbackLocalT: at })) break;
    count++;
  }
  const selectAt = ctx.cueTime(d.selectCue, M.lerp(finish, duration, .36));
  const selected = localT >= selectAt ? d.candidateIndex ?? 0 : d.initialIndex ?? Math.min(1, candidates.length-1);
  const index = M.clamp(Math.trunc(selected) || 0, 0, Math.max(0, candidates.length-1));
  const checked = count === keys.length && localT >= selectAt;
  const committed = checked && candidates.length > 0 && d.commitCue &&
    ctx.cueRaw(d.commitCue, { dur: 0, fallbackLocalT: M.lerp(selectAt, duration, .7) });
  const show = (count > 0 || !keys.length) && candidates.length > 0 && !committed;
  const horizontal = d.layout === "horizontal";
  const accent = text(d.accentColor) || "#dc4a2e";
  const paper = d.surfaceKind === "paper";
  const portrait = ctx.isPortrait;
  const cam = ctx.sampleCameraTrack([
    { t: 0, x: 58, y: portrait ? 54 : 42, zoom: portrait ? 1.38 : 1.15, rotX: 15, rotY: 21, rotZ: 5, perspective: 760,
      focusY: .45, focusBand: .32, focusAngle: 8, dofPx: 18 },
    { t: .55, x: 32, y: 15, zoom: portrait ? 1.19 : 1.1, rotX: 17, rotY: 17, rotZ: 4, perspective: 795,
      focusY: .49, focusBand: .37, focusAngle: 8, dofPx: 16 },
    { t: 1, x: 5, y: portrait ? -18 : 5, zoom: portrait ? 1.12 : 1.07, rotX: 14, rotY: 12, rotZ: 3, perspective: 820,
      focusY: .53, focusBand: .34, focusAngle: 6, dofPx: 17 }
  ], ctx.progress);
  const center = { position: "absolute", left: "50%", top: "50%", width: "max-content",
    whiteSpace: "pre", lineHeight: 1.2, transform: "translate(-50%,-50%)" };
  const prefix = text(d.prefix);
  const typed = keys.slice(0,count).join("");
  const value = committed ? candidates[index].word : typed;
  const units = str => Array.from(str).reduce((n,c) => n+(/[a-z0-9']/i.test(c) ? .62 : 1),0);
  const maxW = Math.min(width*.59,880);
  const font = M.clamp(maxW/(units(prefix)+Math.max(units(keys.join("")),...candidates.map(c=>units(c.word)))+.2),84,100);
  const scale = Math.min(1,maxW/((units(prefix+value)+.2)*font));
  const line = box({ ...center, marginTop: "-170px", fontSize: font+"px",
    transform: `translate(-50%,-50%) scaleX(${scale})`, fontFamily: paper ? s.serif : s.fontFamily, fontWeight: 550 },
    el("span",{ style: { opacity: committed ? 1 : .72 } },prefix),
    el("span",{ style: { borderBottom: committed ? "none" : "4px solid #19171355" } },value),
    el("span",{ style: { display: "inline-block", verticalAlign: "-.13em", width: "7px", marginLeft: "5px",
      height: "1.1em", borderRadius: "4px", background: accent, opacity: localT % .9 < .58 ? 1 : .55 } }));

  // 固定窗口位置，超过四个候选时按选中项翻页，避免下沿出画。
  const pageSize = horizontal ? 3 : 4;
  const first = Math.floor(index/pageSize)*pageSize;
  const visible = candidates.slice(first,first+pageSize);
  const header = d.showPinyin === false ? "" : text(d.pinyinHeader) || typed;
  const menu = show && box({ ...center, marginTop: "-68px", marginLeft: horizontal ? "0" : "38px",
    width: horizontal ? "594px" : "500px", padding: "10px", transform: "translate(-50%,0) translateZ(38px)",
    color: "#fff", background: "linear-gradient(160deg,#1e1e20fc,#0a0a0bfa)", border: "1px solid #ffffff45",
    borderRadius: "23px", boxShadow: "24px 38px 64px #160c0666,5px 12px 22px #08060952,inset 0 1px #ffffff30" },
    header && box({ padding: "6px 18px 12px", marginBottom: "6px", fontSize: "29px", opacity: .76,
      borderBottom: "1px solid #ffffff36", overflow: "hidden", textOverflow: "ellipsis" },header),
    box({ display: "flex", flexDirection: horizontal ? "row" : "column", gap: "4px" },
      visible.map(({word,tag},j) => {
        const i = first+j, active = i === index;
        return el("div",{ dataset: { selected: active }, style: {
          display: "flex", alignItems: "center", gap: horizontal ? "8px" : "17px",
          flex: horizontal ? "1 1 0" : "none", minWidth: 0, height: horizontal ? "100px" : "76px",
          padding: horizontal ? "0 10px" : "0 21px", borderRadius: "16px",
          background: active ? `linear-gradient(95deg,${accent},#e55b35)` : "transparent",
          boxShadow: active ? "0 6px 18px #dc4a2e55" : "none" } },
          el("span",{ style: { fontSize: "25px", opacity: active ? 1 : .45, fontFamily: "monospace" } },
            checked && active ? "✓" : String(i+1)),
          box({ display: "flex", flex: 1, minWidth: 0, flexDirection: horizontal ? "column" : "row",
            alignItems: "center", justifyContent: "space-between" },
            el("span",{ style: { fontSize: horizontal ? "44px" : "52px", fontWeight: active ? 700 : 500,
              maxWidth: "100%", overflow: "hidden", textOverflow: "ellipsis" } },word),
            tag && el("span",{ style: { fontSize: "23px", fontWeight: 550, opacity: active ? .95 : .62 } },tag)));
      })));
  const bubble = show && (label || target || subtext);
  const kicker = text(d.kicker), subtitle = text(d.subtitle);
  const headingY = bubble ? (portrait ? -440 : -402) : -322;
  return ctx.cinemaCameraRig({ surfaceKind: paper ? "paper" : "monitor", cam,
    worldW: Math.max(1580,width*1.24), worldH: Math.max(1760,height*1.46), grainOpacity: s.optical_grain || .055,
    style: d.stageStyle },
    box({ position: "absolute", inset: "9% 8%", borderTop: "2px solid #252a3522",
      background: "repeating-linear-gradient(transparent 0 159px,#47547415 159px 161px)" }),
    kicker && box({ ...center, marginTop: (headingY-56)+"px", color: accent,
      fontSize: Math.min(25,560/(units(kicker)*1.2+2))+"px",
      fontWeight: 700, letterSpacing: ".12em" }, "● ",kicker),
    subtitle && box({ ...center, marginTop: headingY+"px", opacity: .55,
      fontSize: Math.min(46,630/units(subtitle))+"px" },subtitle),
    line, menu,
    bubble && box({ ...center, marginTop: "-316px", padding: "14px 26px", textAlign: "center",
      borderRadius: "18px", background: "#111114", color: "white", transform: "translate(-50%,-50%) translateZ(24px)",
      fontSize: "36px", boxShadow: "0 14px 22px #0003" },
      target && el("span",{ style: { color: "#ff9978", marginRight: label ? ".5em" : 0 } },target),label,
      subtext && box({ fontSize: "23px", opacity: .7, marginTop: "5px" },subtext),
      box({ position: "absolute", width: ".5em", height: ".5em", left: "50%", bottom: 0,
        background: "#111114", transform: "translate(-50%,45%) rotate(45deg)" })));
});
