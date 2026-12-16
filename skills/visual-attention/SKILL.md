---
name: visual-attention
description: >-
  为口播视频设计开场悬念、反 PPT 构图、动画先行与中心落点清场、横屏界面六招零晕眩聚焦，
  以及在 templates/canvas_kit.js 零模板自由画布中编写 scenes.js / scenes.css。
  适用于构思画面稿 attention 字段、解决 PPT 翻页感/卡片墙/小字看不清、或动手写自由画布动画代码。
---

# Visual Attention · 反 PPT 导演构图与自由画布制作

> 最高目标：**强抓注意力 × 最低完播门槛**——手机竖屏不眯眼直读、每帧单一视觉重心、不靠无意义晃动凑动态。
> 所有真实可调用的 `ctx.*`、`window.KC` / `KouboCanvas` / `KouboCanvas.math.*` 与 14 个内置组件签名见 **[references/canvas-api.md](references/canvas-api.md)**（写 `scenes.js` 前必查，严禁凭记忆调用不存在的 API）。

---

## 一、五条反 PPT 核心创作原则（附真实踩坑正反例）

### 1. 开场 0–5 秒活态钩子（禁止冷启动空屏）
- 首帧就必须有清晰主体和正在发生的视觉变化，静音看 3 秒就能懂“马上要揭晓什么”；反转题先建预期，绝不抢跑亮答案。
- `wb_cost_1215` 踩坑教训：切幕首帧留空屏或主体只占画幅 5%，会直接触发空洞告警并丢人。

### 2. 动画先行 + 正中央唯一落点清场
- **画面永远比嘴快半拍**：核心数字/结论提前 `0.35–0.75s` 起跑，在吐出关键词的毫秒精准落定在屏幕正中央（字阶 100–160px），同时其余铺垫文字/干扰项**立即清场或强退暗**，落定后保持 **`≥0.6s` 纹丝不动阅读窗**。
- 代码强制走 `ctx.cueRaw("关键词", { dur: 0.55, finishAt: true })` 或 `ctx.cue("动作id")`，配合阻尼曲线 `KC.settle` / `KC.glide`（`window.KC` 即 `KouboCanvas`，`KC.clamp` / `KC.easeOutBack` 等数学函数已挂顶层；禁止线性匀速死飘，也禁止用 1 处 `ctx.cue` 敷衍整片）。

> **正例（动画先行 + 中心清场）**
> ```js
> const pLead = KC.settle(ctx.localT, 0.05, 0.38);          // 开口即铺垫两项对照
> const pHit = KC.easeOutBack(ctx.cueRaw("二十倍", { dur: 0.48, finishAt: true }), 1.2);
> const clearOp = 1 - KC.clamp(pHit * 1.4, 0, 1);           // 砸中正中央瞬间清场旧项
> ```
>
> **错例（拖拍 + 伪动态 + 堆砌）**
> 等说到“二十倍”才开始慢淡入、旧卡片留在旁边抢眼、再给整屏套 `Math.sin(t)` 飘浮或 `dolly_drift` 慢放大。

### 3. 反连续居中卡片墙（一幕一画，构图变奏）
- `workbuddy_wechat_remote` 与 `wb_cost_1215` 盲审核心教训：即使去掉了伪动态，如果后半程连续 6–8 幕都是“暗底 + 居中圆角卡片 + 16px 小字”，依然是高配 PPT。
- **破局四法**：
  1. **定制具象画面/真实实拍打底** + `ctx.materialVerdict`（背景柔焦退暗 → 前景无描边白卡/大字立住）；
  2. **黑白极性硬切**（暗房数据幕直接硬切 `#FFFFFF` 极简纯白金句/对比幕）；
  3. **强因果视觉动作**（`ctx.strikeFlip` 红线划穿痛点/3D 翻牌、跨屏弧线传递、真实光标点击、柱图实时演算）；
  4. **跨幕视线连续**：长拆解用 `ctx.persistentLoopBar` 挂未闭合悬念，上下幕衔接同一参照锚点。

### 4. 横屏界面与图表：六招零晕眩聚焦（按场景选，忌重复缩放）
凡展示软件界面、设置项、价格表或长图表且口播点名细节，必须确保 360px 手机竖屏零眯眼直读（由 `mobile_thumb_check.jpg` 与 `payoff_audit_sheet.jpg` 实帧验货）：

| 场景需求 | 选用招式（均为 `canvas_kit.js` 实存组件） | `ui_focus_mode` | 要点 |
| :--- | :--- | :---: | :--- |
| 多组柱图/长表逐项讲解 | `ctx.chartTrackTour(opts)` | `chart_tour` | 开局推近 1 次至 `≥2.0×`，后锁倍率平稳横扫，零来回缩放 |
| 软件界面逐行讲多项参数 | `ctx.uiSliceRelay(opts)` | `slice_relay` | 真界面柔化作底证，说到哪行破屏放大落黄金视线，0 缩放 |
| 首次指出“去哪点按钮” | `ctx.cursorFocusZoom(node, opts)` | `cursor_zoom` | 禁相邻幕连用（占比 ≤50%）；原录屏自带鼠标时必须关假光标 |
| 保留原界面出处突出某模块 | `ctx.uiCardPullout(opts)` | `card_pullout` | 虚化原界面打底，核心模块立体剥离放大 |
| 原图信息过杂/字太糊 | `ctx.uiCleanCloseup(opts, ...)` | `clean_closeup` | 去噪大字阶清爽重绘特写 |
| 强调整张截图中一块区域 | `ctx.uiSpotlightCrop(opts)` | `spotlight_crop` | 必须真大裁切 `cropScale ≥ 1.55`，堵死 1.0× 套假框 |

### 5. 画面稿 `attention` 与每幕四拍
- 开场首幕（非 `no_edit`）及全片 `≥30%` 的转折/证据/回收幕必须填实 `attention`（`expect` / `focus` / `before` / `cue` / `after` / `handoff`）。
- 每幕结构：**建立 → 唯一核心变化（卡词）→ 停稳阅读窗（≥0.6s）→ 视线交接**；`camera_motion` 默认 `"none"`，仅在需要观察真实细节时使用 `directed` / `keyframes`。

---

## 二、预审与自查要点
- 跑 `make_video.py preflight projects/<name> --strict` 后核对：接触表每格实测像素变化 `d=xx.x%`（无 `STATIC 0.0%!`）、360px 手机缩略图 `output/mobile_thumb_check.jpg` 与关键点验货单 `output/payoff_audit_sheet.jpg`。
- 非留白长幕（≥3s）核查 25% / 60% / 88% 三帧，避免只在入场 0.5s 动完后死停 5 秒。
- 更深层的第一性原理构图与美学决策树参考：`docs/aesthetic-bible.md`、`docs/director-playbook.md`。
