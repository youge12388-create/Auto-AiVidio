KouboCanvas.defineScene("optical_probability_matrix_stage", (ctx) => {
  const { data: d, style: s, duration, el, math: M } = ctx;
  const box = (style, ...children) => el("div", { style }, ...children);
  const dark = d.polarity === "dark";
  // 扩充内置例表，调用方传入的小表仍按原行列索引查值。
  const demo = !d.rows && !d.cols && !d.values;
  const rows = d.rows ?? ["我","早上","喝了","咖啡"];
  const cols = d.cols ?? ["早上","是","喝了","咖啡","</s>"];
  const values = d.values ?? [
    [.0812,.0644,.0143,.0026,.0012], [.0142,.0854,.3126,.0211,.009],
    [.0014,.0026,.0002,.2418,.0323], [.0011,.023,.0047,.006,.2735]
  ];
  if (demo) {
    rows.push("下午","买了","一杯","茶","今天","他");
    cols.push("下午","买了","一杯","茶","今天");
    values.forEach((r,i) => r.push(...[.013,.0021,.0015,.0007,.011].map(p => p/(i+1))));
    values.push(
      [.002,.01,.12,.04,.003,.001,.29,.06,.007,.04],
      [.001,.003,.001,.117,.003,.004,.002,.36,.14,.002],
      [.003,.023,.005,.234,.009,.007,.001,.017,.17,.05],
      [.003,.02,.01,.001,.27,.07,.01,.004,.003,.015],
      [.18,.15,.03,.02,.01,.22,.07,.005,.006,.004],
      [.08,.02,.17,.01,.002,.09,.16,.002,.07,.03]);
  }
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
  let cell = [active,0];
  for (const [i, move] of moves.entries()) {
    const at = ctx.cueTime(move.cue, endTime*(i+1)/moves.length);
    const lead = Math.min(duration*.14, Math.max(0,at-previous)*.75);
    const p = ctx.cueRaw(move.cue, { dur: lead, finishAt: true, fallbackLocalT: at });
    if (!p) break;
    const k = M.smoothstep(0,1,p);
    cell = [M.lerp(cell[0],move.row,k), M.lerp(cell[1],move.col,k)];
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
  const cam = ctx.sampleCameraTrack([
    { t: 0, zoom: .96, rotX: 20, rotY: -10, rotZ: 3, perspective: 780, dofPx: 19 },
    { t: .5, zoom: 1.04, rotX: 17, rotY: -6, rotZ: 2, perspective: 804, dofPx: 17 },
    { t: 1, zoom: 1, rotX: 14, rotY: 5, rotZ: -1.5, perspective: 826, dofPx: 16 }
  ], ctx.progress);
  if (!dark) {
    cam.zoom *= 1+focus*(d.zoom ?? .08);
    // 从邻近表区推向目标。默认命中左上首格时也有跨格移动。
    cell = [M.lerp(Math.min(1.25,Math.max(0,rows.length-1)),target[0],focus),
      M.lerp(Math.min(1.75,Math.max(0,cols.length-1)),target[1],focus)];
  }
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
  // 按镜头三轴旋转后的投影反求行头位置，焦点行的行头中心落在画宽 16%。
  const [rx,ry,rz] = [optics.rotX,optics.rotY,optics.rotZ].map(a => a*Math.PI/180);
  const depth = Math.sin(rx)*Math.sin(rz)-Math.cos(rx)*Math.sin(ry)*Math.cos(rz);
  const left = ctx.width*.34;
  const distance = left/(cam.zoom*Math.cos(ry)*Math.cos(rz)-left*depth/optics.perspective);
  const cellW = ctx.width*(ctx.isPortrait ? .122 : .094);
  const gridW = cellW*(cols.length+1.55);
  const gridH = Math.max(ctx.height*.86, (rows.length+1)*115);
  const tx = gridW/2-distance-.775*cellW;
  const ty = gridH*(.5-(cell[0]+1.5)/(rows.length+1));
  const visible = ctx.isPortrait ? 4 : 6;
  const slide = cellW*M.clamp(cell[1]-Math.floor((visible-1)/2),0,Math.max(0,cols.length-visible));
  const heading = dark ? chain.join(" → ") : String(d.title ?? "Bigram · 条件概率表");
  const matrix = ctx.probabilityMatrix(rows, cols, values, {
    polarity: d.polarity, activeRow: dark ? active : target[0], scanProgress: scan,
    hitCell: dark ? hit : click > .35 && (d.hitCell || moves.length) ? target : null,
    cursorAt: dark ? null : cell, clickProgress: Math.sin(Math.PI*click),
    revealProgress: M.smoothstep(0,.16,ctx.progress), accentColor: d.accentColor, heatColor: d.heatColor,
    ...d.matrix, style: { fontSize: Math.min(36,cellW*.237)+"px", ...d.matrix?.style }
  });
  // 保留原始列顺序、命中坐标与光标。整表滑动，表头和每行首格等量反移。
  for (let i=0; i<=rows.length; i++) {
    const header = matrix.children[i].children[0];
    Object.assign(header.style, { transform: `translateX(${slide}px)`, zIndex: 1, opacity: 1,
      background: dark ? s.bg_dark : s.paper, boxShadow: "1px 0 #8884" });
  }
  return box({ position: "absolute", inset: 0, color: ink, background: dark ? s.bg_dark : s.paper,
    fontFamily: s.fontFamily, ...d.stageStyle },
    ctx.cinemaCameraRig({ surfaceKind: dark ? "dark_monitor" : "monitor",
      worldW: gridW+218, worldH: gridH+252, glare: .19, focusAngle: cam.rotZ,
      grainOpacity: dark ? .04 : s.optical_grain || .08, ...optics,
      worldStyle: { transform: `translate3d(${tx}px,${ty}px,0)`, ...o.worldStyle },
      style: { color: ink, opacity: 1-outro, transformOrigin: o.origin, ...o.style } },
      box({ position: "absolute", inset: "108px 91px", overflow: "hidden",
        boxShadow: dark ? "0 0 54px #738bff45" : "0 0 48px #fff" },
        box({ height: "100%", transform: `translateX(${-slide}px)` }, matrix))),
    box({ position: "absolute", top: "9%", left: "50%", transform: "translateX(-50%)", opacity: 1-outro,
      fontFamily: s.serif, color: s.ink_dark, textShadow: "0 3px 12px #0009", whiteSpace: "nowrap",
      background: "#14161dd9", border: "1px solid #fff3", borderRadius: ".42em", padding: ".34em .7em",
      fontSize: Math.min(54,ctx.width*.78/(heading.length+2))+"px" }, heading),
    outro > 0 && box({ position: "absolute", inset: 0, display: "grid", placeContent: "center",
      opacity: outro, transform: `translateY(${(1-outro)*4}%)`, textAlign: "center", gap: "4vmin" },
      box({ fontFamily: s.serif, fontSize: "6.6vmin" }, d.endTitle ?? "自回归 · Auto-regressive"),
      box({ display: "flex", justifyContent: "center", gap: "1em", fontSize: "2.8vmin" },
        (d.badges ?? ["Bigram","GPT"]).map(label => box({ padding: ".35em 1em", border: "1px solid currentColor",
          borderRadius: "2em" }, label)))),
    ctx.editorialChrome({ sourceNote: d.sourceNote, brandTag: d.brandTag, ...d.chrome }));
});
