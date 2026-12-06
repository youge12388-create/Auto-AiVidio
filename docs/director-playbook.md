# AI 视频高完播率导演逻辑手册（Director Playbook）

> **定位**：指导从口播稿/字幕（`subtitles.json`）或纯音乐节拍（`timeline.json`）到高完播率成片分镜（`storyboard.json` / `film.js`）的叙事编排、视觉留存与声画同步逻辑。
> **必须联动阅读**：十套双极性主题与画框红线见 [`docs/aesthetic-bible.md`](aesthetic-bible.md)；五轴可组合语法、物理缓动与 6 大参考配方见 [`docs/motion-grammar.md`](motion-grammar.md)；峰值对齐与微音效克制细则见 [`skills/sound/SKILL.md`](../skills/sound/SKILL.md)。

---

## 一、 九大高完播率导演法则

### 1. 黄金 0–3 秒三段式强钩子（Hook Engineering）
- 严禁慢吞吞自我介绍或静态标题挂屏 3 秒！0–3 秒必须完成 **“感官冲击 → 反常识/痛点揭秘 → 利他承诺”** 三拍动作：
  - **战绩/数字型**：`0.0–1.1s` 极速数字滚停（`easeOutQuart`）→ `1.2–2.8s` `kinetic_stamp_pop` 语素盖章砸屏 → `3.3s` 标题左让 + 实体证据卡飞入；
  - **体量/热点型**：`0.0–1.5s` `parallax_wall_hero` 双向视差贴片墙或极速 4–5 镜预告闪切 → 镜头直推进入第一条核心内容；
  - **第一视角共鸣型**：用真实高频场景交互（打字候选、通知刷屏、传统工作流痛点）在 0.5 秒内唤起肌肉记忆，紧接一键解药反转。
- 声音配合：`0ms` 零前导空白推入轻柔立体声开屏 Swell（`bgm_fade_in_sec: 0.15`）+ 紧实人声立即进场。

### 2. 每 3–6 秒视觉刷新 & 同镜渐进递进（Anti-PPT Rule）
- 单个 `scene` 时长控制在 **3.5s–7.5s**；即使高密场景停留 8–10s，也必须按 **“1 卡 → 2 卡 → 3 卡”** 或 **“中心锚点 → 描边抽线 → 子节点绽放 → 挂边标签”** 渐进出场，每 **1.5s–2.5s** 有一次与口播重音咬合的局部生长，绝不一口气把整屏元素拍死在屏幕上。

### 3. 明暗极性翻转节律（Light/Dark Pacing Wave）
- 每 **15–40 秒** 安排一次全画布明暗翻转（`≥ 45s` 至少 1 次、`≥ 100s` 至少 2 次），将其作为观众注意力的生理重置开关：
  - **`dark`（暗场）**：开场钩子、痛点揭露、硬核架构、3D 空间演示、强沉浸实拍；
  - **`light`（亮场）**：方法论拆解、双卡翻牌破立、软件工作台、数据对比表与清透总结；
- 翻转优先用 `curtain_up`（明暗幕布抽离）、`radial_wipe`（原点圆形擦除）或 1.1s `chapter_bumper` 衔接，前置 **`0.45–0.60s` 干净气口让 BGM 自然顶起**，让黑白转换丝滑无突兀。

### 4. 中段留存钩子与开放式闭环结尾（Retention & Conversion）
- **中段防跳出**：在 30–90 秒注意力低谷前穿插高频交互感句式——① **眼位锁死快速蒙太奇（Eyeline Match-Cut）**（多媒介 `0.20–0.30s` 快切但核心词锁死屏幕同一点）；② **A/B 互动发问**（双屏对比停顿 1.5s 再砸落答案）；③ **双卡不对称焦点形变（`asymmetric_focus_morph`）**同屏切换主角。
- **双信任锚点**：把“AI 做得假”的疑虑转化为信任溢价——① 资讯与数据一律附左下角灰色 **`source_note` 来源标注**；② 在压暗播放中的实拍视频之上叠半透明“活图表”或真实代码/工作台窗口。
- **高转化收尾（绝不戛然而止）**：采用 **首尾呼应复盘**（拉回开场贴片墙/九宫格总结）或 **开放闭环预告**（下一期直观演示/开源进度槽），把最后 5 秒变成收藏与关注转化高地。

### 5. 破立反差三段式（Setup → Strike → Punchline）
- 遇到“以前以为 vs 真实情况”的反转逻辑，禁止平铺文字对比：
  - 路线 A（经典破立）：`myth_buster` 亮痛点（`setup_at`）→ 否定瞬间红线划除 + 印章（`strike_at`）→ 弹出结论横幅（`punch_at`）；
  - 路线 B（高级 3D 翻转）：`card_flip_reveal` 正面炭黑写误区 + 破框 `×` → 400ms 真 3D 翻转至背面**活体实拍视频/动态组件** + 破框 `✓` → 主卡放大接管下一幕（`zoom_handoff`）。

### 6. 克制画框语义路由（Show, Don't Tell + Zero Low-Res Fullbleed）
- 底部字幕负责逐字原话，主画面提炼结构，绝不抄字幕进大框。
- 四类素材全部走 **分辨率感知自适应画框（默认 `layout: "auto"`、`frame: "auto"`，硬放大上限 `≤ 1.25×`）**：
  - **自有录屏 / 实拍（Own）**：优先 `framed_left` / `framed_center`（面积 `24%–46%`）+ `monitor` / `saas_window` 框，配合 `layer: "media_sandwich"` 与 `framed_media_callout` 在框外排版标题、KPI 与批注气泡，或在框内上沿排布自动居中重排胶囊；
  - **普通摄影 / 新闻图（Photo）**：走 `framed_center`（`mat` / `glass` 框）或 `editorial_float`（`polaroid` 拍立得插卡），画框内亚像素推镜默认 `0.8%/s`（含推镜放大仍 `≤ 1.25×`）；
  - **竖屏录屏 / 竖图（Portrait `ar < 0.9`）**：自动路由至 `device_phone`（严禁左右模糊拉边充数）；
  - **真实网页证据（Receipts）**：`capture` 2× DPI 截取后装入 `browser` 框（全片 `≤ 22%`，上限 `35%`）；
  - **全屏氛围底图（`ambient_bg`）**：仅在明确作为背景氛围垫底时显式启用（强制 `blur ≥ 10` + 暗场压暗 / 亮场白纱）；纯全屏实拍仅限原生 `≥ 1080p` 高分真视频且显式 `allow_fullbleed: true`。

### 7. 真人信任锚点与机位调度（非纯配音片 20%–30% 露脸）
- `full`（`layout: "card"`）：开场钩子、关键反问转折、结尾行动号召，重音词配 Punch Zoom（`1.12–1.15×`，静默不强加风声）；
- `panel`（左侧主讲舱）：搭配右侧自适应画框或信息图，保留手势与目光交流；
- `hidden`：高密度图表、3D 叠层、全画布视差墙段落完全隐藏人像，释放 100% 舞台空间；
- `pip`：仅在必须实时伴讲界面操作时启用，固定单角不乱跳。

### 8. 声音先于画面 + 讲原理克制 / 秀效果全开（Audio Rhythm & Restraint）
- **峰值预滚提前**：转场与动效 SFX 一律 `align: "peak"` + `lead_ms: -5..-47ms`（声音比画面略早 0.2–1.5 帧拉动切换），告别“慢半拍”AI 味；
- **EBU R128 分级母带**：人声先自适应 STFT Wiener 降噪再轻压，按原型选择 `meta.audio.master_profile`（`viral_explainer` `-11.5 LUFS` / `editorial_cinema` `-13.5 LUFS` / `music_showcase` `-13.0 LUFS`）；
- **前瞻闪避与 Showreel 释放**：BGM 在 `0.25–0.45s` 气口自动抬升 `+3.5..+4.5dB`，`0.45–1.0s` 章节停顿抬升 `+6..+9.5dB`；连续 `≥ 1.5s` 无旁白的 3D/产品展示间奏自动撤除 Vocal Pocket 挖槽并推起 `+10..+14dB`，实现 **“讲原理时透明克制，秀效果时音乐全开”**；
- **全实录克制微音效**：仓内已落盘 **39 槽实录 CC0/Mixkit Foley** 与 **8 首真实多段编曲 BGM**，由 **12 项 `audio.RECIPES`** 按原语锚点自动推导（含微爆发与复合层），严禁框内快切图连发 Whoosh，核心金句/口语模仿设 `scene.sfx_silence: true` 留白。

### 9. 可二次编辑工程闭环
- 同一份 `storyboard.json` 同步产出直出 `final.mp4`、纯净舞台轨、三路独立音轨 `stems/` 与剪映专业版原生多轨草稿（媒体变换坐标与自适应画框严格一致）。

---

## 二、 叙事语义 → 核心原语路由表（新语法原语 + 既有主力原语）

> 全仓内置全量原语清单与精确字段请随时运行 `make_video.py catalog --count` 与 `make_video.py catalog --schema <id1,id2>` 查询；所有新原语均支持 `light` / `dark` 双极性及 10 套主题自动换肤。

| 文案语义场景 | 首选原语 (`template`) | 典型变体 / 模式 | 自动配对 SFX 配方（X5） |
| :--- | :--- | :--- | :--- |
| **开场强钩子 / 反常识金句砸屏** | `kinetic_stamp_pop` | `stamp` / `blur_focus` / `mask_up`（可选 `counter` + 低明度 `bg_strip`） | `kinetic_char_pop_burst` + `counter_roll_ticks` |
| **体量冲击开场 / 作品墙 + 战绩 KPI 卡** | `parallax_wall_hero` | `marquee` / `grid_drift` + `shift` 左让 + 微倾 `kpi_card` | `hook_bg_drift_reveal` + `kinetic_char_pop_burst` |
| **克制画框实拍/流动视频 + 框内胶囊或框外排版** | `framed_media_callout`（配 `layer: "media_sandwich"`） | `pills_inside` / `outer_editorial` / `monitor_split` / `ratio_bar` | `framed_media_glide` + `micro_tick` + `bubble_soft` |
| **误区文字 → 真相画面 3D 双面翻牌反转** | `card_flip_reveal` | `pair` / `single` / `triple` + 破框角标 + `zoom_handoff` | `card_flip_3d_compound` |
| **架构分层 / 渲染管线 3D 轴测叠层** | `card_stack_3d` | `isometric` / `exploded_side` + 磨砂顶板透视 | `card_3d_lift_stack` |
| **历史时间线 / 节点关系树 / 资金流 / 路径对比** | `timeline_graph_flow` | `rail` / `atlas` / `tree` / `flow` / `path_compare` + 跟随镜头 | `timeline_node_cascade` |
| **双方案 / 双模型同屏动态焦点切换对比** | `asymmetric_focus_morph` | `duo` / `trio`（`63% ↔ 26%` 平滑伸缩） | `framed_media_glide`（低增益） |
| **大章节明暗翻转 / 多皮肤热切换** | 任意原语 + `enter_transition` / `chapter_bumper` | `radial_wipe`（原点径向擦除）/ `curtain_up`（幕布上滑） | `section_riser_hit` / `news_pause_stinger` |
| **痛点划除三段式反转** | `myth_buster` | `setup_at` → `strike_at` → `punch_at` | `pop_card` → `strike_slash` → `highlight_chime` |
| **真人露脸呼出 / 结尾 CTA** | `person_callout` + `person(layout="card")` | 配合重音词微推镜（Punch Zoom） | `framed_media_glide`（克制） |
| **浏览器自动化 / 社媒互动 / 扫描入表** | `browser_agent` / `social_feed_sim` / `radar_to_sheet` | 拟真界面交互与光标点击 | `ui_click` + `scan_ping` |
| **效率赛跑 / 量化大数 / 多原则拆解** | `speed_race` / `counter_equation` / `split_showcase` | 数据可视化与节奏对照 | `counter_roll_ticks` + `highlight_chime` |
| **WebGL 3D 空间奇观（口播内嵌）** | `ar_spatial_orbit_3d` / `bento_glass_stack_3d` / `spatial_carousel_deck_3d` | 60fps / AR 景深夹心（位于 `templates/koubo_3d.js`） | 随段落节奏自动匹配 |

> **本地交互式预览**：口播舞台可启动 `make_video.py studio projects/<name>` 实时微调；6 大经典 3D/聚合组件可打开 `templates/showcase_3d.html` 预览。
