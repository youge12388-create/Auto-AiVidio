---
name: visual-attention
description: 为 Auto-AiVidio 口播片设计开场悬念、镜头推进与页面漫游、双层动态字幕、跨镜头视线衔接与反静态 PPT 声画验收。适用于已有文案和素材，需要解决高级 PPT 翻页感、开场前几秒抓不住人、答案抢跑、字幕抢焦点或动作没有信息增量的场景。
---

# 用画面把口播讲出来（反 PPT 视觉注意力导演指南）

先读字幕，听开场、转折、结尾原声，核对真实素材。仅有字幕插值时标清估算，对照气口复听关键字。保留用户确认的文案与语速。遵守项目两次确认、素材防复用和画后声音精修规则。

## 导演决策（六条反 PPT 与省力完播铁律）

> **最高统领原则：强抓注意力 × 最低完播门槛（替观众省力气）**。绝不让观众在手机小窗里眯眼找字，也绝不把全片做成机械重复的单一鼠标缩放。

1. **开场 0–5 秒硬钩子（严禁静态开屏）**：从第一个问题往回找观众能立即辨认的**活态底景 + 清晰主体 + 正在发生的动作**。首帧就必须动起来（滚动证据墙、对话上推、微距推进、0.5s 蒙太奇或 2D 破壁拉远）。试一次静音观看，观众能否在 3 秒内看懂“接下来要揭晓什么”？反转题先建立可信预期，等转折词出口瞬间改写画面；结果先行题留出“怎么做到”的缺口。
2. **用强因果互动、具象画面与黑白极性切换代替翻页（严禁伪动态）**：名词决定拍什么，动词决定同一对象发生什么，转折决定何时改变观众的判断。不要一页一页硬切居中卡片，也**严禁为了应付静态检测而给整屏叠加无观察目标的慢放大（如全场 `dolly_drift` / `scale 1→1.07`）、`Math.sin` 飘忽晃动或斜角悬浮特效**！画布平时稳如磐石、落定后给足稳定阅读窗；真正锁死注意力靠的是：**定制具象视觉画面（替代暗黑后台网页小作文与装饰页眉）、100–160px 级超大字阶焦点、黑白极性硬切、背景柔焦让位（材料退后→实体白卡立住）、以及强因果视觉演进**（红线一笔划穿痛点、真实光标点击、气泡跨屏弧线飞入设备、数字与柱图实时算完直传结果）。只有缓慢居中缩放或变色时，必须重写这一拍的结果。
3. **跨幕视线连续与未闭合悬念锚点**：比较时固定尺度与端点，操作时保留被操作对象，从上个镜头的终点接下一镜。长逻辑/多步拆解时，用顶部累计进度胶囊或左侧实时打勾清单（`progressRail`）持续制造“最终结果是多少”的未闭合悬念。允许在观众计算、辨认、消化反转时主动留白（标 `no_edit: true` 并写理由）。
4. **双层字幕与极大字阶反差**：底部口播字幕保持稳定居底（遇到关键数字或重音词时，可开启 `meta.subtitle.emphasis_scale` 如 `1.16–1.22` + `auto_numbers: true` 或 `**重点词**` 温和提亮放大，绝不跳行晃动）；画内主视觉大字（占画高 12%–22%，与说明正文拉开 2.8×–4.5× 字阶）只在信息落点用**3–4 帧盖章砸落弹簧**（`stampText`）、**声画联动高亮**（`kineticSubtitle`）或**滚停数字**（`rollingNumber`）砸出。场景内数字或界面已讲清结果时，撤掉重复大标题。
5. **横屏界面与图表“100% 关键点全兑现 × 零晕眩”六招聚焦工具箱 + 活水增量防偷懒**：
   - **结果硬标准（手机竖屏直读 + 关键台词秒级验货）**：横屏教程中每一个关键名词、数字、对比与界面位置都必须准时、足够大地落位黄金视线走廊（提前起跑、吐词毫秒定格），绝不允许 1.0× 套蓝框假聚焦、数字滞后停 `0.0`、下半屏空黑干等、双鼠标打架或聚焦框压字幕（`gate2_ui_focus_readability`、`gate2_double_cursor_and_subtitle_safe` 与 `gate2_key_payoff_delivery` 联合拦截，产出 360px `output/mobile_thumb_check.jpg` 与 `output/payoff_audit_sheet.jpg`）。
   - **六招轮换（高兑现但不靠来回推拉镜头晕屏）**：
     - 招式 A `ctx.chartTrackTour`（`ui_focus_mode: "chart_tour"`）：多组柱状图/长表格开局仅推近 1 次至 `≥2.0×` 大特写，随后锁死倍率平稳横扫逐组高亮 + 破屏大数标签；
     - 招式 B `ctx.uiSliceRelay`（`ui_focus_mode: "slice_relay"`）：真实界面柔化压暗作底证，嘴里说到哪一行直接破屏放大落位视野黄金走廊，0 次镜头缩放；
     - 招式 C `ctx.cursorFocusZoom`（`ui_focus_mode: "cursor_zoom"`）：仅限首次指位置（原录屏自带鼠标时必须关闭假光标）；
     - 招式 D `ctx.uiCardPullout`（`ui_focus_mode: "card_pullout"`）：保留虚化原界面出处，核心卡片立体剥离放大；
     - 招式 E `ctx.uiCleanCloseup`（`ui_focus_mode: "clean_closeup"`）：去噪大字阶清爽重绘特写；
     - 招式 F `ctx.uiSpotlightCrop`（`ui_focus_mode: "spotlight_crop"`）：必须带真实大裁切倍率（`≥1.48×`）+ 像素级圆角挖空聚光。
   - **防重冷却 + 活水增量**：禁止相邻幕连续 `cursor_zoom`（占比 ≤ 50%）；允许自由搭配好用的老素材与成熟旧组件，但每片必须实打实带入全新网搜/新造素材（`fresh_material_increment` + `output/fresh_assets_audit.jpg`）并实装 ≥1 个新组件（`gate1_new_component_increment`）。
6. **画后 Sound Skill 统一精修（画前不盲猜音效）**：写画面稿时把 `speech_cues[].sfx` 留空，只在 `audio_skeleton` 定好 BGM 曲风、响度档位与金句留白区；等全片画面定型出接触表后，再运行画后声音精修（`sound brief` → 对照预览图材质与精确毫秒动作锚点编排 → `sound polish --strict`），切回主讲与需要听清的句尾默认留白。

## 动画 12 法则（口播克制版 · 与注意力机制协同）

> **分工明确、绝不冲突**：上方六条“注意力机制”管**导演级（看哪里、何时揭晓、手机直读与停稳阅读窗）**；迪士尼《生命的幻象》动画 12 法则管**动作物理手感（让唯一主角动得有重量、告别匀速死飘 PPT）**。

- **核心必用法则（含动画先行与中心落点清场铁律）**：
  1. **动画先行（Lead-in，吐词即定格）**：画面永远比嘴快半拍！严禁“等嘴里念到关键词才从 0% 开始慢吞吞淡入”。句子开头立刻启动铺垫动画，核心落点必须**提前 `0.35s–0.75s` 起跑**（代码层强制使用 `ctx.cueRaw("关键词", { dur: 0.45~0.85, finishAt: true })`），做到嘴里吐出关键词的那一毫秒刚好砸落定格；
  2. **演出布局与正中央唯一落点清场（Staging + Center Focal Clear）**：同一瞬间画面只允许有一个绝对视觉重心（与注意力机制完全同源）。每句的核心数字/关键结论必须砸落在**屏幕正中央黄金视觉中心区**（超大字阶 100–160px 或核心主体居中，严禁缩在角落或平均铺满屏），且砸落瞬间**主动清场**——其余铺垫文字/干扰元素立即消失或强退暗失焦；
  3. **预备动作（Anticipation）**：大动作或核心反转前给 2–4 帧极短反向蓄力/微收束，再干脆出击，自然牵引视线；
  4. **慢入慢出（Slow In & Out）**：一切位移动效走真实阻尼曲线（快出慢停 `KC.settle` / `KC.glide`），**严禁线性匀速死飘**；
  5. **跟随与重叠（Follow Through & Overlapping Action）**：主体落定瞬间，附属标签、指针或光影顺势晚 60–120ms 轻收束，避免整组元素像铁板一块同时死停；
  6. **节奏与时间（Timing）与弧线运动（Arc）**：快切/蓄力与停稳留白拉开对比，跨屏飞入/抛物交互走自然微弧线而非僵硬折线。
- **两条防冲突硬红线（避免与四道铁闸打架）**：
  - **克制夸张与挤压拉伸（Squash & Stretch / Exaggeration）**：仅用于**瞬间落点微反馈**（如大字盖章砸落瞬间的 3–4 帧微压缩回弹、图标点击微按压），**落定后必须立刻 100% 纹丝不动**，绝不破坏 `≥0.6s` 停稳阅读窗，严禁持续弹跳或 `Math.sin` 漂浮呼吸；
  - **次要动作（Secondary Action）严禁抢戏**：配角元素（如进度条微涨、旧卡片退暗让位）只服务于衬托唯一主角，严禁多处同时大动作分散视线。

## 在画面稿与自由画布里落实

在开场第一幕（硬门禁必填，除非 `no_edit: true`）以及全片至少 30% 的转折、证据、回收幕填实 `attention`：

```json
{
  "attention": {
    "expect": "第二次勾选会影响总进度吗",
    "focus": "清单中间的空圈",
    "before": "三项只完成一项",
    "cue": "check2",
    "after": "第二项打勾，进度变为 2/3，旧标题左移让出右侧曲线卡",
    "handoff": "留下最后一个空圈引出未完成项"
  },
  "speech_cues": [
    {"id":"check2","at_word":"勾选","occurrence":2,"duration":0.32,"action":"画出第二个勾，同步左移重排并滑入数据卡","sfx":""}
  ]
}
```

- **硬门禁规则**：
  - 开场第一幕（非 `no_edit`）未填实 `attention` 或全片注意力覆盖低于 30%（≥3 幕时），`script validate` / `compile --strict` 与 `preflight --strict` 直接阻断；
  - 重复词按幕内出现顺序从 1 计数，优先唯一短语与独立 id；不要给未命中的词编秒数；
  - 纯配音片在画面稿 `meta` 标明 `no_presenter: true`；重新编译画面稿不会冲掉已精修好的画后音效。
- **自由画布反 PPT 引擎原语（零模板、100% 确定性，对齐 13 支对标片）**：
  - **精工四曲线与字宽自适应**：默认使用无过冲平滑落定 `KC.settle(t, delay, dur)`、对象搬移 `KC.glide`、章节擦出 `KC.wipe`、镜头推拉 `KC.cameraEase`，字号用 `KC.fitFontSize(text, maxW, maxPx, minPx)` 防裁切；三套画风基础契约 `ctx.presetContract("editorial_bw" | "midnight_ui" | "swiss_kinetic")`。
  - **十大对标级注意力组件 + 四招横屏界面聚焦工具箱**：
    1. `ctx.directedCamera(stops)`（只为看清细节才推近，停稳期 100% 静止，严禁无目标慢放大）；
    1b. `ctx.cursorFocusZoom(content, opts)`（招式 A · 鼠标跟焦微距推近 + 点击涟漪 + 聚光遮罩）；
    1c. `ctx.uiCardPullout(opts)`（招式 B · 局部模块剥离浮出，保留虚化原界面出处）；
    1d. `ctx.uiCleanCloseup(opts, ...children)`（招式 C · 去噪特写重绘，大字阶清爽交互）；
    1e. `ctx.uiSpotlightCrop(opts)`（招式 D · 局部大构图 + 像素级聚光灯压暗）；
    2. `ctx.spotlight({ rects, amount: 0.62 })`（像素级圆角挖空局部压暗聚光，替代模糊白雾与发光框）；
    3. `ctx.handoff(node, { enter, exit })` + `ctx.reflow(progress)`（跨幕与舞台内空间重排，保证旧字退净零叠字）；
    4. `ctx.materialVerdict({ material, verdict, progress })`（材料失焦退后→前景结论大字/白卡立住）；
    5. `ctx.strikeFlip({ mode: "strike" | "flip3d", ... })`（红线一笔划穿痛点 / 3D 翻牌破立）；
    6. `ctx.realUIStage({ kind: "mac_dark" | "mac_light" | "phone_dark", cursor, ... })`（高保真设备窗+真光标点击）；
    7. `ctx.persistentLoopBar(items, activeIdx, { variant: "top_rail" | "checklist" | "corner_badge" })`（跨幕未闭合悬念条）；
    8. `ctx.montageGridDive(tiles, opts)`（0.35s 蒙太奇锁中字→九宫格炸开→镜头钻入单格）；
    9. `ctx.kineticHeadline({ variant: "impact" | "light_slit" | "pill_slam", text, accentText })`（100–180px 海报字阶与光缝破黑）；
    10. `ctx.pullOut3D(content, { progress, hud })`（2D 界面破壁拉远进 3D 空间）。
  - `ctx.cue("check2")` 自动沿用画面稿 `duration`（勿硬编码秒长覆盖）；跨幕共享同一动作进度用 `ctx.beat("s02", "check2")`；跨幕共享同一透明道具在首幕登记 `data.props.lens`，接续幕写 `prop_refs: ["s01/lens"]` 并用 `ctx.prop("s01", "lens")` 取址。
- **每幕四拍结构铁律 + 防劣质四道铁闸**：
  - 每幕必须走 **“建立 → 唯一核心变化（卡词）→ 停稳阅读窗（≥ 0.6s 纹丝不动）→ 视线交接”** 四拍；`camera_motion` 默认 `"none"`，引擎已禁用 `dolly_drift`、`settle_push` 与无目标全屏 `push_in`；
  - `preflight --strict` 与 `make_video.py accept <proj> --strict` 自动执行**防劣质四道铁闸**（静态扫雷 + Chrome DOM 叠字/页眉/小作文体检 + 4fps OpenCV 光流运动法医 + 独立盲审官 6 维一票否决），任一铁闸未过直接阻断 `render`！
- **动态预审与静态 PPT 拦截**：
  - `preflight` 会自动在开场与主动作的 `OPEN / BEFORE / ACTION / AFTER / HOOK` 抽帧，并在接触表每格底部直接标出实测像素变化 `d=xx.x%`（薄荷绿）或 `STATIC 0.0%!`（亮红），同时写入 `output/motion_audit.json`；若开场或主动作幕实测像素变化 `< 0.5%`，`attention_motion_alive` 硬门禁会直接阻断 `preflight --strict`！
  - 重点转折用 `make_video.py preflight projects/<name> --motion-at 3.5` 抽看至多 3 秒原声动态短片，确认无抢跑、节奏贴词后再进画后声音精修（`sound brief` / `sound polish`）。

## 成片复查

- 实拍全屏硬切检查每段首尾，明确硬切时在对应素材将 `fade_in`、`fade_out` 设为 0。
- 复测压缩后 MP4 真峰值；若母带合格而 AAC 超标，按实测在 `audio.aac_peak_limit`（0.0625–1）设最小限峰并复听。

## 对标片迁移线索（完整覆盖 14 支样本，详参 `docs/research/benchmark_videos_1_3.md`、`4_7.md`、`8_14.md`）

- **活态底墙 + 巨字砸落 + 空间重排**（V13 `0–5.5s`）：斜角滚动作品墙打底，`104 条视频` 砸出后不切页，直接左移缩小让位，右侧滑入实时曲线后台卡并滚停涨粉数字；全片顶部常驻 `01→04` 累计账单进度条（`progressRail`）。
- **对话流上推退暗 + 转折唤醒底层**（V08 `0–5.5s`）：每说一句旧句上移退暗（`dialogueStream`），念到「但是」瞬间底面浮现高速滚动代码流，反转词高亮。
- **2D 界面破壁拉远进 3D 空间**（V09 `0–5.5s` & `22–46s`）：终端对话落定后 `pull_reveal` 拉远成真实桌面显示器；左侧常驻实时打勾清单 + 右上角倍增计数（`×4 → ×128`）。
- **一镜到底跟拍 + 俯冲微距聚焦**（V10 `0–5.5s`）：镜头持续跟随主体跳踩图标，关键操作点俯冲推近到输入框（`evalCamera` `focusX/focusY`）。
- **0.5s 蒙太奇 → 白底九宫格炸开 → 钻入单格 + 9 次明暗翻转**（V11 全片）：快切锁中字 → 纯白九宫格展开 → 钻入全屏实拍叠超大动态字标，左上角常驻序号胶囊。
- **光缝破黑 + 高对比色块/粒子/隧道快切**（V14 `0–29s`）：0.5s 光缝横撑字标 + 极性骤翻，用几何/隧道透视推进消除静态疲劳。
- **操作因果、抽象动词与比较参照**（旧批 V1–V7）：微信待办勾选与 67% 共用进度；Vibe Motion 掉帧直接掉出画面；生日预测选出词成为下轮输入；400 万财经案例 `全是 AI 剪的` 30fps 盖章弹簧 + 旧路线变淡留作对比参照。

这些是导演选镜与动效积木思路，具体视觉世界观与节奏仍由本片人声、信息密度与真实素材决定。
