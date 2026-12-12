KouboCanvas.defineScene("optical_probability_matrix_stage", (ctx) => {
  const { data: d, style: s, duration, el, math: M } = ctx;
  const box = (style, ...children) => el("div", { style }, ...children);
  const dark = d.polarity === "dark";
  const rows = d.rows ?? ["我","早上","喝了","咖啡"];
  const cols = d.cols ?? ["早上","是","喝了","咖啡","</s>"];
  const values = d.values ?? [
    [.0812,.0644,.0143,.0026,.0012], [.0142,.0854,.3126,.0211,.009],
    [.0014,.0026,.0002,.2418,.0323], [.0011,.023,.0047,.006,.2735]
  ];
  const ink = dark ? s.ink_dark : s.ink;
  const outro = dark && d.titleCue ? ctx.cueRaw(d.titleCue, { dur: duration*.11, fallbackLocalT: duration*.82 }) : 0;
  const endTime = duration*(d.titleCue ? .75 : .92);
  const moves = [];
  let row = d.startRow ?? d.activeRow ?? 0;
  // 每一步只看当前行，预测到终止符或未收录的词即停止。
  const limit = d.steps?.length || rows.length;
  for (let i = 0; i < limit && rows.length && cols.length; i++) {
    const step = d.steps?.[i] || {};
    row = step.row ?? row;
    const probs = values[row] || [];
    const peak = Math.max(...probs);
    const col = step.col ?? (peak > 0 ? probs.indexOf(peak) : -1);
    if (row < 0 || row >= rows.length || col < 0 || col >= cols.length) break;
    moves.push({ row, col, cue: step.cue || d.cues?.[i] || cols[col] });
    row = rows.indexOf(cols[col]);
    if (!d.steps && (row < 0 || cols[col] === (d.stopToken ?? "</s>"))) break;
  }
  let hit = null, scan = 0, active = moves[0]?.row ?? d.startRow ?? d.activeRow ?? 0;
  const chain = [rows[active]];
  let previous = 0;
  for (const [i, move] of moves.entries()) {
    const at = ctx.cueTime(move.cue, endTime*(i+1)/moves.length);
    const lead = Math.min(duration*.14, Math.max(0,at-previous)*.75);
    const p = ctx.cueRaw(move.cue, { dur: lead, finishAt: true, fallbackLocalT: at });
    if (!p) break;
    active = move.row;
    scan = p;
    hit = p === 1 ? [move.row,move.col] : null;
    if (hit) chain.push(cols[move.col]);
    previous = at;
  }
  const focus = M.smoothstep(0,1,ctx.cueSpan(d.startCue, d.hitCue || d.cue,
    { fallbackLocalT: 0, fallbackEndLocalT: duration*.73 }));
  const target = d.hitCell ?? [moves[0]?.row ?? active, moves[0]?.col ?? 0];
  const click = ctx.cueRaw(d.hitCue || d.cue, { dur: duration*.09, fallbackLocalT: duration*.73 });
  const zoom = dark ? 0 : focus*(d.zoom ?? .08);
  const dx = (50-(target[1]+2.05)*100/(cols.length+1.55)) * 0.45;
  const dy = (50-(target[0]+1.5)*100/(rows.length+1)) * 0.65;
  const matrix = ctx.probabilityMatrix(rows, cols, values, {
    polarity: d.polarity, activeRow: dark ? active : target[0], scanProgress: scan,
    hitCell: dark ? hit : click > .35 && (d.hitCell || moves.length) ? target : null,
    cursorAt: dark ? null : [target[0]*focus,target[1]*focus], clickProgress: Math.sin(Math.PI*click),
    revealProgress: M.smoothstep(0,.16,ctx.progress), accentColor: d.accentColor, heatColor: d.heatColor, ...d.matrix
  });
  return box({ position: "absolute", inset: 0, color: ink, background: dark ? s.bg_dark : s.paper,
    fontFamily: s.fontFamily, ...d.stageStyle },
    ctx.opticalTiltStage({ tiltX: dark ? 2 : 6, tiltY: dark ? 0 : -4+3*focus, dofBlurPx: 3,
      focusBand: [.16,.84], grainOpacity: dark ? 0 : s.optical_grain || .08,
      style: { color: ink, opacity: 1-outro }, ...d.optics },
      box({ position: "absolute", left: "6%", right: "6%", top: "13%", textAlign: "center",
        fontFamily: s.serif, fontSize: `${Math.min(5.6,80/(chain.join("").length + 2*chain.length))}vmin` },
        dark ? chain.join(" → ") : d.title ?? "Bigram · 条件概率表"),
      box({ position: "absolute", inset: "26% 6% 15%",
        transform: `translate(${dx*zoom}%,${dy*zoom}%) scale(${1+zoom})` }, matrix)),
    outro > 0 && box({ position: "absolute", inset: 0, display: "grid", placeContent: "center",
      opacity: outro, transform: `translateY(${(1-outro)*4}%)`, textAlign: "center", gap: "4vmin" },
      box({ fontFamily: s.serif, fontSize: "6.6vmin" }, d.endTitle ?? "自回归 · Auto-regressive"),
      box({ display: "flex", justifyContent: "center", gap: "1em", fontSize: "2.8vmin" },
        (d.badges ?? ["Bigram","GPT"]).map(label => box({ padding: ".35em 1em", border: "1px solid currentColor",
          borderRadius: "2em" }, label)))),
    ctx.editorialChrome({ sourceNote: d.sourceNote, brandTag: d.brandTag, ...d.chrome }));
});
