/* 单独入库时只需传 cards、title、rank。startWord/endWord 用于精确指定横移区间。 */
KouboCanvas.defineScene("optical_filmstrip_rank_stage", (ctx) => {
  const { el, style: s, data: d, math: M } = ctx;
  const box = (style, ...children) => el("div", { style }, ...children);
  const cards = d.cards || [];
  const rank = Math.max(1, Math.floor(d.rank || cards.length || 1));
  const count = Math.max(rank, d.rankCount || cards.length);
  const travel = d.startWord && d.endWord
    ? ctx.cueSpan(d.startWord, d.endWord)
    : ctx.progress;
  // 只在片头片尾减速，中段匀速，给每张图片近似相同的阅读时间。
  const ramp = 0.14;
  const edge = Math.min(travel, 1 - travel);
  const distance = (edge < ramp ? edge * edge / (2 * ramp) : edge - ramp / 2) / (1 - ramp);
  const slide = travel < 0.5 ? distance : 1 - distance;
  const finish = (key, dur, fallback) => key
    ? ctx.cueRaw(key, { dur, finishAt: true }) : fallback;
  const mark = finish(d.markCue, 0.72, M.clamp(travel * 3, 0, 1));
  const tag = M.smoothstep(0, 1, finish(d.tagCue, 0.55, mark));
  const lock = M.smoothstep(0, 1, finish(d.endWord, 0.55, M.clamp((travel - 0.88) / 0.12, 0, 1)));
  const portrait = ctx.isPortrait;

  const targetFrac = cards.length > 1 ? Math.min(1, (rank - 1) / (cards.length - 1)) : 1;
  const strip = ctx.perspectiveFilmstrip(cards, slide * targetFrac, {
    widthPct: portrait ? 76 : 35, stepPct: 107, tilt: 12,
    ...d.filmstrip, rankStyle: { display: "none" },
  });
  // 名次与样本数量无关。排名签置于焦面外层，避免上下缘的光学虚化。
  const ranks = Array.from({ length: count }, (_, i) => {
    const selected = i + 1 === rank;
    const k = selected ? lock : 0;
    return box({
      position: "relative", display: "grid", placeItems: "center",
      width: "2.7em", height: "1.55em", borderRadius: "2em",
      background: s.surface, color: s.muted, fontWeight: selected ? 700 : 400,
      transform: "translateY(" + (-0.18 * k) + "em)",
      boxShadow: selected ? s.shadow : "none",
    }, "#" + (i + 1), selected && box({
      position: "absolute", inset: 0, display: "grid", placeItems: "center",
      borderRadius: "inherit", color: s.ink_dark, background: s.accent, opacity: k,
    }, "#" + rank));
  });

  return box({ position: "absolute", inset: 0, overflow: "hidden",
    background: s.bg_light, fontFamily: s.fontFamily, color: s.ink },
    box({ position: "absolute", left: "10%", top: "10%", display: "flex",
      flexDirection: portrait ? "column" : "row", alignItems: portrait ? "start" : "center",
      gap: "3vmin", fontSize: "6.4vmin", fontWeight: 700 },
      ctx.editorialMark(d.title, mark, { heightPct: 38 }),
      d.tag && box({ fontSize: "2.65vmin", fontWeight: 400, color: s.accent,
        borderRadius: "2em", background: s.accent_soft, padding: ".35em .85em",
        opacity: tag, transform: "translateY(" + ((1 - tag) * 12) + "px)" }, d.tag)),
    box({ position: "absolute", top: "20%", width: "100%", height: "68%" },
      ctx.opticalTiltStage(d.optics || {}, strip)),
    box({ position: "absolute", left: "6%", right: "6%", bottom: "16%",
      display: "flex", justifyContent: "center", gap: ".55em",
      fontVariantNumeric: "tabular-nums", fontSize: "3vmin" }, ranks),
    ctx.editorialChrome({ sourceNote: d.sourceNote, brandTag: d.brandTag, fontSize: "2vmin", ...d.chrome }));
});
