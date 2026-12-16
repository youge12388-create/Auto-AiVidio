# 自由画布动效与镜头语法指南（Motion Grammar · Free Canvas Edition）

> **关联真源**：自由画布运行时 [`templates/canvas_stage.html`](../templates/canvas_stage.html) · 工具箱 [`templates/canvas_kit.js`](../templates/canvas_kit.js) · 原创美学圣经 [`docs/aesthetic-bible.md`](./aesthetic-bible.md) · 剪辑决策 [`skills/editing-craft/SKILL.md`](../skills/editing-craft/SKILL.md)

本引擎已彻底去除旧版 65 套固定模板与 8 套固定皮肤。AI 创作每一幕画面时，直接操作零样式裸画布，遵循以下 4 条核心工程与动效语法：

## 1. 自由画布三种创作模式（同片可自由混用）

1. **项目自由脚本（主力：`scenes.js` + `scenes.css`）**：
   ```js
   KouboCanvas.defineScene("s01_hook", (ctx) => {
     const { localT, width, height, safeArea, mediaBox, math, el, svg, resolveAsset } = ctx;
     const enter = math.spring(localT, { stiffness: 280, damping: 22 });
     // 返回任意 DOM / SVG / Canvas / WebGL 节点，背景、材质、配色、排版 100% 自由定义
   });
   ```
   - 可选 `KouboCanvas.defineBackdrop(ctx => ...)` 绘制贯穿全片的自由动态背景；
   - 可选 `KouboCanvas.defineOverlay(ctx => ...)` 绘制自由前景装饰；
   - 可选 `KouboCanvas.setFrameRenderer((t, ctx) => ...)` 彻底接管整片逐帧渲染。
2. **单幕独立 HTML 自由页面**：在 `storyboard.json` 的某幕写 `"html": "scenes/s03_arch.html"`（或内联 `"html_code"`），该页面暴露 `window.renderAt(localT, globalT, scene, ctx)` 或 `window.renderScene(ctx)` 即可 100% 独立样式锁帧渲染。
3. **多源视觉混排**：结合高清自有实拍 `media_clips`（通过 `ctx.mediaBox` 精确避让与前景标注）、文生图定制视觉图、独立 HTML/Canvas/WebGL 场景页与外部生成的 Manim 等动态素材。

## 2. 确定性物理与缓动铁律

- **严禁**使用 `Date.now()`、`performance.now()`、`setTimeout` 或 `requestAnimationFrame` 累加动画状态；
- 一律使用 `ctx.localT` / `ctx.progress` 结合 `KouboCanvas.math`（`spring` / `easeOutCubic` / `easeOutQuart` / `easeOutExpo` / `easeOutBack` / `cubicBezier` / `stagger` / `stepProgress`）做确定性计算。

## 3. 转场与相机运镜语法

- 换镜 **87%–95% 使用硬切**；大章节或强空间反转可使用 `scene.enter_transition`（`fade` / `radial_wipe` / `curtain_up` / `camera_pan` / `shared_zoom`）；
- 舞台级 `scene.camera_motion` 默认 `"none"` 稳态；确需观察具体细节时使用聚焦式 `{"kind": "directed", "stops": [...]}`（只在 `moveDur` 内干脆到位，停稳后纹丝不动），严禁无观察目标的整屏慢推与无聚焦点的盲目推拉；
- 需要字幕前焦点急推/链式漫游（小字、按钮、代码行、柱图细节）时，在 `storyboard.camera_track` 或 `scene.focus_zooms` 配置（`src/koubo/camera.py`，输出 `at` / `in_s` / `t_in_end` / `t_hold_end` / `t_out_end` / `tx` / `ty` / `ax` / `ay`）。

## 4. 层级与透明叠合契约

- 常规全画布自由场景：`layer: "stage"`（默认）；
- 透明叠加在真人出镜之上：`layer: "over_person"`（`ctx.isTransparent === true`，只画前景元素，不涂背景）；
- 实拍画框三层夹心：`layer: "media_sandwich"`（`ctx.pass === "stage_bg"` 画底面，`ctx.pass === "stage_fg"` 用 `ctx.mediaBox` 在实拍前景画精准标注与排版）；
- 真人深度夹心：`layer: "ar_sandwich"`（`ctx.pass === "back"` 在真人身后，`ctx.pass === "front"` 在真人身前）。
