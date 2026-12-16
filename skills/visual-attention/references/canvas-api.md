# 自由画布实存运行时 API 速查（单一真相源）

> 本文档直接核对自 `templates/canvas_kit.js` 与 `templates/canvas_stage.html`。
> **严禁调用未列于此处的虚构方法**（如历史上文档误写但实际不存在的 `ctx.stampText`、`ctx.rollingNumber`、`ctx.reflow`、`ctx.progressRail`、`ctx.dialogueStream`、`ctx.kineticHeadline`、`ctx.montageGridDive`、`ctx.pullOut3D`、`M.easeInQuad`）。

## 1. 场景注册入口（`KouboCanvas` / `window.KC`）
- `KouboCanvas.defineScene("s01", (ctx) => nodeOrHtml)`（也支持 `defineBackdrop`、`defineOverlay`、`setFrameRenderer`）
- 样式与字号：`KC.getStyleContract()`、`KC.getPresetContract("editorial_bw" | "midnight_ui" | "swiss_kinetic")`、`KC.fitFontSize(text, maxWidthPx, maxPx, minPx)`
- 内置离线字体（已由 `canvas_stage.html` 自动加载，优先选用避免系统回退宋体/雅黑）：`"KouboSans"`（正文）、`"KouboDisplay"`（海报大字/数字）、`"KouboMono"`（等宽数字/代码）、`"KouboKai"`（楷体点缀）

## 2. `ctx` 注入属性与时间/语音锚点
- **基础几何与状态**：`ctx.t`、`ctx.localT`、`ctx.start`、`ctx.end`、`ctx.duration`、`ctx.progress`、`ctx.fps`、`ctx.width`、`ctx.height`、`ctx.isPortrait`、`ctx.scene`、`ctx.data`、`ctx.style`、`ctx.meta`、`ctx.storyboard`、`ctx.root`、`ctx.pass`、`ctx.isTransparent`、`ctx.mediaBox`、`ctx.safeArea`
- **语音驱动（核心）**：
  - `ctx.speech`（含 `energy`, `activeWord`, `words`, `pauses`, `emphasisPeaks`, `cues`）
  - `ctx.cueRaw(wordOrId, { dur: 0.55, finishAt: true, leadSec: 0, fallbackLocalT })` → 返回 `0..1` 线性进度（**动画先行首选**）
  - `ctx.cue(wordOrId, durSec, easeFn, fallbackLocalT, { finishAt, leadSec })` → 自动沿用画面稿 `duration` 返回缓动进度（后两参可选，完全兼容原 4 参调用）
  - `ctx.cueSpan(startWord, endWord, { ease: "linear", fallbackLocalT, fallbackEndLocalT })` → 两词之间连续进度
  - `ctx.stagePhase([{ id, dur }, ...])` → 返回 `{ index, localT, progress, id }`
  - `ctx.beat(sceneId, cueId, easeFn)` → 跨幕共享进度
  - `ctx.cueTime(wordOrId, fallbackLocalT)` → 返回幕内触发秒数
- **DOM 与资源辅助**：`ctx.el(tag, attrs, ...children)`、`ctx.svg(tag, attrs, ...children)`、`ctx.resolveAsset(relPath)`、`ctx.prop(sceneId, name)`、`ctx.getVideoFrame(src, tSec)`、`ctx.fitFontSize(...)`、`ctx.presetContract(name)`
- **底层绑定对照**：`ctx.cueRaw(word, opts)` 自动绑定当前 `scene` 与 `localT`；对应底层为 `KC.cueRaw(scene, localT, word, opts)`，无 `ctx` 时需显式传场景与时间。

## 3. 确定性数学与精工曲线（`ctx.math` / `KC` / `KC.math`）
- **`window.KC` 即 `KouboCanvas`**，下列数学函数同时挂载在 `KC.*`、`KC.math.*` 与 `ctx.math.*`（向后兼容）。
- 基础：`clamp(v, lo, hi)`、`lerp(a, b, k)`、`invLerp(a, b, v)`、`remap(...)`、`smoothstep(e0, e1, x)`
- 缓动（**注意无 `easeInQuad`**，用 `easeInCubic`）：`easeInCubic`、`easeOutCubic`、`easeInOutCubic`、`easeOutQuart`、`easeOutExpo`、`easeOutBack(x, overshoot)`、`cubicBezier(x1,y1,x2,y2,x)`、`easeSettle`、`easeWipe`、`easeQuinticInOut`
- 物理与错峰：`spring(dtSec, opts)`、`stagger(localT, index, stepSec, durSec, easeFn)`、`stepProgress(localT, startSec, durSec, easeFn)`
- 四大精工快捷曲线（`KC.*`）：`KC.settle(t, delay, dur)`（无过冲落定）、`KC.glide(t, delay, dur)`（对象搬移）、`KC.wipe(t, delay, dur)`（擦出）、`KC.cameraEase(t, delay, dur)`

## 4. 14 个实存内置视觉组件（挂在 `ctx.*` 与 `KC.*`）
- **横屏界面六招聚焦**：
  1. `ctx.chartTrackTour({ overviewDur, enterDur, ... })`（自动注入 `localT`）；底层 `KC.chartTrackTour({ localT, ... })` 需显式传 `localT`
  2. `ctx.uiSliceRelay({ bgSrc, theme, bgBlur, bgOpacity, ... })`（等价 `KC.uiSliceRelay(opts)`）
  3. `ctx.cursorFocusZoom(contentNode, { stops, moveDur, edgeClamp, ... })`（自动绑 `localT`）；底层 `KC.cursorFocusZoom(contentNode, localT, opts)`
  4. `ctx.uiCardPullout({ polarity, blurPx, progress, ... })`（等价 `KC.uiCardPullout(opts)`）
  5. `ctx.uiCleanCloseup({ polarity, width, height, accentColor, progress, ... }, ...children)`（等价 `KC.uiCleanCloseup(opts, ...children)`）
  6. `ctx.uiSpotlightCrop({ cropScale, cropFocusX, cropFocusY, ... })`（等价 `KC.uiSpotlightCrop(opts)`）
- **构图、运镜与注意力组件**：
  7. `ctx.camera(stops)`（自动绑 `localT`，等价 `KC.evalCamera(stops, localT)`）/ `ctx.directedCamera(stops, { moveDur })`（自动绑 `localT`；底层 `KC.directedCamera(stops, localT, opts)` 需显式传时间）/ `ctx.cameraFrame(camOrStops, attrsOrT, ...children)`（等价 `KC.cameraFrame`）
  8. `ctx.spotlight({ rects, amount, progress })`（像素级圆角挖空局部压暗）
  9. `ctx.handoff(node, { enter, exit, enterDur, exitDur, delay })`（自动绑 `localT` 与当前幕时长；底层 `KC.handoff(node, localT, duration, opts)` 需显式传时间与时长）
  10. `ctx.materialVerdict({ material, verdict, polarity, blurPx, dimOpacity, progress })`（材料退后 → 结论立住）
  11. `ctx.strikeFlip({ mode: "strike" | "flip3d", progress, width, height, ... })`
  12. `ctx.realUIStage({ kind: "mac_dark" | "mac_light" | "phone_dark" | "phone_light", width, ... }, ...children)`
  13. `ctx.persistentLoopBar(items, activeIndex, { variant: "top_rail" | "checklist" | "corner_badge", polarity, accent })`
  14. `ctx.typedText(text, progress, t, color)`（与 `KC.typedText` 同签名，需显式传 `t` 用于光标闪烁；`progress` 为 0..1 显示进度）
