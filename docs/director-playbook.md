# AI 视频高完播率导演逻辑手册（Director Playbook）

> **定位**：指导从口播稿/字幕（`subtitles.json`）或纯音乐节拍（`timeline.json`）到高完播率成片分镜（`storyboard.json` / `film.js`）的叙事编排、视觉留存与声画同步逻辑。
> **必须联动阅读**：口播剪辑决策、词锚点时机与 27 类语义手法映射见 [`skills/editing-craft/SKILL.md`](../skills/editing-craft/SKILL.md)；原创电影级与平面视觉审美指导见 [`docs/aesthetic-bible.md`](aesthetic-bible.md)；自由画布动效与镜头语法见 [`docs/motion-grammar.md`](motion-grammar.md)；峰值对齐与微音效克制细则见 [`skills/sound/SKILL.md`](../skills/sound/SKILL.md)；**专业视觉黑话词典（264 条动效/运镜/布光/画风 + 48 套影像史流派）用 `make_video.py lexicon` 检索，声画同步导演画面稿工作流见 `make_video.py script init/validate/compile` + `output/speech_skeleton.json` 语音骨架**。
>
> **零模板自由画布实现路径**：画面实现 100% 由 AI 按《声画同步导演画面稿》在 `scenes.js`（原生 HTML/CSS/SVG/Canvas/WebGL 或独立 HTML 场景页）从零原创；实存运行时 API 一律以 `templates/canvas_kit.js` 与 `skills/visual-attention/references/canvas-api.md` 为准，不套用固定模板或旧模板 ID。

---

## 〇、 语音与文案驱动的声画同步创作总则（Voice-First）

先读[视觉注意力导演指南](../skills/visual-attention/SKILL.md)，用同一主体的变化解释文案。开场和转折先复听，预审对照动作前中后，读得清结果再切镜。

口播视频的语音永远先于画面存在，画面必须**跟着语音与文案走**，而不是按文案硬凑秒数：
1. **先听骨架再写画面**：`make_video.py speech projects/<name>` 提取语音骨架（词级时间戳、气口停顿、人声重音峰、粗剪接缝），`brief` 已自动附带骨架简报；
2. **先写画面稿再动工**：`make_video.py script init projects/<name>` 生成《声画同步导演画面稿》，AI 逐幕写实 `art_direction`（整片美术世界观）/ `visual_vision`（该句语音的画面主体与构图分层）/ `anchor_word`（换镜挂靠词）/ `speech_cues`（念到「某词」瞬间的幕内动作 + 黑话编号）/ `asset_needs`（本幕组建需求），`script validate` 校验通过后才 `script compile` 编译组建；
3. **卡词不卡句**：换镜挂靠词用 `speech --locate "<词>" --snap` 精确解析（停顿前早 ~120ms 吸进气口）；幕内动画在 `scenes.js` 里一律 `ctx.cue("触发词", 0.38, M.easeOutCubic)` 绑定人声出口点（或读 `ctx.speech.energy` 做人声能量响应），严禁盲猜动画秒数；
4. **专业黑话写画面**：动笔前用 `make_video.py lexicon` 检索 264 条动效/运镜/布光/画风黑话（如 `#001 Pop-in`、`#032 Dolly zoom`、`#033 Rack focus`、`#105 Chiaroscuro`，含精确到毫秒/像素/弹簧公式的物理参数 `spec_en`）与 48 套影像史流派（如 `fh_08_bauhaus`、`fh_24_wong_kar_wai`），把画面写成内行人看得懂的专业分镜，再按物理参数落代码。

---

## 一、 九大高完播率导演法则

### 1. 黄金 0–3 秒三段式强钩子（Hook Engineering）
- **开头直入正文**：严禁加独立封面片头、静音字卡、空白等待或慢吞吞自我介绍（封面单独导出，不进时间线）！0–3 秒必须完成 **“感官冲击 → 反常识/痛点揭秘 → 利他承诺”** 三拍动作：
  - **战绩/数字型**：`0.0–1.1s` 极速数字滚停（`easeOutQuart`）→ `1.2–2.8s` 中心大字卡词盖章落定（`ctx.cueRaw(..., { finishAt: true })` + `KC.settle`）→ `3.3s` 标题左让 + 实体证据卡飞入；
  - **体量/热点型**：`0.0–1.5s` `scenes.js` 分层双向视差贴片墙或极速 4–5 镜预告闪切 → 镜头直推进入第一条核心内容；
  - **第一视角共鸣型**：用真实高频场景交互（打字候选、通知刷屏、传统工作流痛点）在 0.5 秒内唤起肌肉记忆，紧接一键解药反转。
- 声音配合：`0ms` 零前导空白推入轻柔立体声开屏 Swell（`bgm_fade_in_sec: 0.15`）+ 紧实人声立即进场。

### 2. 词锚点卡点、主动留白与同镜渐进（Anti-PPT Rule · 融合 `kelip-edit` 实测规律）
- **挂在具体词上，严禁每行字幕翻页**：头部作者 72%–91% 的剪辑挂在具体词（名词/地名/型号/数字 > 转折连词），在字幕行起点切镜仅占 26%–43%；按词性挑挂靠词而非主观“重要性”（纯靠文字猜重点一致率仅 15%）；
- **双口径提前量与停顿吸附**：停顿后的词画面早 **~120ms** 落进停顿，句中的词直接卡 Whisper 开口 **~0ms**（Whisper 原生比发声早约 140ms，勿盲减）；整屏切换若距停顿 `≤ 0.35s` 自动吸进停顿（落进停顿为随机的 1.8–3.4×），叠字叠图跟词走；
- **硬切默认 + 吸睛动效分级 + 停留与收尾双门槛**：换镜头默认干脆硬切（常规 87%–95%），但当**三层混合制（真人 + 真实素材 + 动态信息图）已基本达标**时，可启用 **`meta.motion_boost: "engaging"`**（或 `"high"`），在画框素材上叠加挂词胶囊、圈选/指向标注与物理微动效（`KouboMotion` 预备/过冲/挤压拉伸），并在开场钩子、中段转折与核心金句适度增加中/高动感原语配合抓取注意力；字/图停留 **`≥ 1.0s`**（中位 `3.1–3.4s`），镜头内最后动作离下一刀 **`≥ 0.5s`**；
- **主动留白（`no_edit`）与同镜生长**：主句 75–84% 剪、陪衬句 40–57% 剪、难画句仅 21–54% 且不出字图；单个高密信息图停留 4–8s 时必须按 **“1 卡 → 2 卡 → 3 卡”** 挂词渐进出场（每 1.5–2.5s 局部生长一次），绝不一口气把整屏拍死；每刀必写语义依据 `why`，可用 `make_video.py editplan resolve/check` 量化把关。

### 3. 明暗极性节奏波浪（Light/Dark Pacing Wave · 服务大幕不硬翻）
- 中长片按大幕转折温和安排明暗切换（`≥ 75s` 建议 ≥ 1 次、`≥ 150s` 建议 ≥ 2 次），短片（`< 60s`）或刻意统一沉浸氛围的片子（`meta.single_polarity: true`）不必机械频繁翻转：
  - **`dark`（暗场）**：开场钩子、痛点揭露、硬核架构、3D 空间演示、强沉浸实拍；
  - **`light`（亮场）**：方法论拆解、双卡翻牌破立、软件工作台、数据对比表与清透总结；
- 翻转优先用 `curtain_up`（明暗幕布抽离）、`radial_wipe`（原点圆形擦除）或 1.1s `chapter_bumper` 衔接，前置 **`0.45–0.60s` 干净气口让 BGM 自然顶起**，让黑白转换丝滑无突兀。

### 4. 中段留存钩子与开放式闭环结尾（Retention & Conversion）
- **中段防跳出**：在 30–90 秒注意力低谷前穿插高频交互感句式——① **眼位锁死快速蒙太奇（Eyeline Match-Cut）**（多媒介 `0.20–0.30s` 快切但核心词锁死屏幕同一点）；② **A/B 互动发问**（双屏对比停顿 1.5s 再砸落答案）；③ **双卡不对称焦点切换**（`scenes.js` 自绘同屏双栏按词切换主角）。
- **双信任锚点**：把“AI 做得假”的疑虑转化为信任溢价——① 资讯与数据一律附左下角灰色 **`source_note` 来源标注**；② 在压暗播放中的实拍视频之上叠半透明“活图表”或真实代码/工作台窗口。
- **高转化收尾（绝不戛然而止）**：采用 **首尾呼应复盘**（拉回开场贴片墙/九宫格总结）或 **开放闭环预告**（下一期直观演示/开源进度槽），把最后 5 秒变成收藏与关注转化高地。

### 5. 破立反差三段式（Setup → Strike → Punchline）
- 遇到“以前以为 vs 真实情况”的反转逻辑，禁止平铺文字对比：
  - 路线 A（经典破立）：`scenes.js` 先立旧结论痛点 → `ctx.cueRaw` 卡词触发 `ctx.strikeFlip` 红线划除/盖章 → 结论横幅落稳；
  - 路线 B（高级 3D 翻转）：`ctx.strikeFlip({ mode: "flip3d" })` 正面炭黑写误区 + 破框 `×` → 400ms 真 3D 翻转至背面**活体实拍视频/动态组件** + 破框 `✓` → 主卡放大接管下一幕。

### 6. 克制画框语义路由与素材精度铁律（Show, Don't Tell + Zero Low-Res Fullbleed）
- **整屏“意思到了就行”，叠层“必须精确”**：整屏空镜 39%–41% 用泛指场景即可（点名人物/产品/新闻才按名找本尊），但叠上去的字/数字/图表/引文须 100% 精准对应口播原话；底部字幕负责逐字原话，主画面提炼结构，绝不抄字幕进大框。
- **反平台限流与截图洁癖**：外部他人视频只做极短引用（防止占比接近 ~1/3 被判搬运限流），讲别人案例优先用舞台原语结构化重绘；截图/看板上露出的数字须与口播严格一致（对不上就裁掉/打码/说明），陌生人头像昵称与私人数据一律打码，定视频裁剪入出点前必须抽帧验画面。
- 四类素材全部走 **分辨率感知自适应画框（默认 `layout: "auto"`、`frame: "auto"`，硬放大上限 `≤ 1.25×`）**：
  - **自有录屏 / 实拍（Own）**：优先 `media_clips(layout="auto")`（面积 `24%–46%`）+ `monitor` / `saas_window` 框，配合 `layer: "media_sandwich"` 与 `stage_fg` 前景层在框外按 `ctx.mediaBox` 排版标题、KPI 与批注气泡，或在框内上沿排布胶囊；
  - **普通摄影 / 新闻图（Photo）**：走 `framed_center`（`mat` / `glass` 框）或 `editorial_float`（`polaroid` 拍立得插卡），画框内亚像素推镜默认 `0.8%/s`（含推镜放大仍 `≤ 1.25×`）；
  - **竖屏录屏 / 竖图（Portrait `ar < 0.9`）**：自动路由至 `device_phone`（严禁左右模糊拉边充数）；
  - **真实网页证据（Receipts）**：`capture` 2× DPI 截取后装入 `browser` 框（全片 `≤ 22%`，上限 `35%`，左下角附 `source_note`）；
  - **全屏实拍与全屏氛围底图**：当剪辑导演风格为 `hetongxue` / `mediastorm` 且拿到对应画幅的原生 `≥ 1080p` 高清实拍视频（横屏 `≥ 1920×1080`、竖屏 `≥ 1080×1600`）时，允许原生裸全屏（`layout: "full"`, `allow_fullbleed: true`, `frame: "none"`）直出；仅在背景氛围垫底时显式启用 `ambient_bg`（强制 `blur ≥ 10` + 暗场压暗 / 亮场白纱）。

### 7. 真人信任锚点、回归高发点与粗剪接缝掩盖（非纯配音片 20%–30% 露脸）
- **4 大切回主讲高发点（头部统计）**：**设问**（何同学 31%↑）、**转折**（小Lin说 43%↑）、**章节/转场**（小Lin说 46%–47%↑）、**强情绪/金句/抖包袱**（小Lin说 40%–46%↑），回到 `full`（`layout: "card"`）并可在重音词配 Punch Zoom（`1.12–1.15×`，**切回主讲默认不加音效**）；
- **粗剪接缝必盖**：`roughcut` 或切静音留下的接缝帧上只要主讲人可见，摄像头必跳帧——必须对齐该接缝帧放换素材、`CUT.SCALE`（Punch Zoom）或切 `hidden` 盖住；
- **四态调度**：`panel`（左侧主讲舱伴讲画框/信息图）、`hidden`（高密图表/3D 叠层/视差墙全幅让位）、`pip`（固定单角伴讲，小Lin说素材期留窗约 24%，何同学/影视飓风基本不留小窗）。

### 8. 声音先于画面 + 前置口播提速 + 讲原理克制 / 秀效果全开（Audio Rhythm & Restraint）
- **口播整体加速必须前置**：若需 `1.03–1.10×`（常用 `1.05×`）紧凑语速，必须在规划前只加速人声（`atempo`）与逐字时间轴，严禁成品渲染后再整片变速；
- **峰值预滚提前 + 切回主讲留白**：转场与动效 SFX 一律 `align: "peak"` + `lead_ms: -5..-47ms`（声音比画面略早 0.2–1.5 帧拉动切换）；**切回主讲人默认不加音效**，从主讲切出进核心证据/图表给清晰引导音；
- **EBU R128 分级母带**：人声先自适应 STFT Wiener 降噪再轻压，按原型选择 `meta.audio.master_profile`（`viral_explainer` `-11.5 LUFS` / `editorial_cinema` `-13.5 LUFS` / `music_showcase` `-13.0 LUFS`）；
- **前瞻闪避与 Showreel 释放**：BGM 在 `0.25–0.45s` 气口自动抬升 `+3.5..+4.5dB`，`0.45–1.0s` 章节停顿抬升 `+6..+9.5dB`；连续 `≥ 1.5s` 无旁白的 3D/产品展示间奏自动撤除 Vocal Pocket 挖槽并推起 `+10..+14dB`，实现 **“讲原理时透明克制，秀效果时音乐全开”**；
- **全实录克制微音效**：仓内已落盘 **44 槽实录 CC0/Mixkit Foley** 与 **17 首真实多段编曲 BGM**，由 **12 项 `audio.RECIPES`** 按原语锚点自动推导（含微爆发与复合层），严禁框内快切图连发 Whoosh，核心金句/口语模仿设 `scene.sfx_silence: true` 留白。

### 9. 可二次编辑工程闭环
- 同一份 `storyboard.json` 同步产出直出 `final.mp4`、纯净舞台轨、三路独立音轨 `stems/` 与剪映专业版原生多轨草稿（媒体变换坐标与自适应画框严格一致）。

---

## 二、 叙事语义 → 自由画布实现路径（零模板）

> 当前引擎无固定模板表：所有画面都在 `scenes.js` 里用 `templates/canvas_kit.js` 实存 API 从零搭建，或通过 `storyboard.json` 的 `media_clips` / `person` / `camera_track` / `focus_zooms` / `enter_transition` 调度真实素材与相机。实存 API 与签名只查 `skills/visual-attention/references/canvas-api.md` 与 `templates/canvas_kit.js`。

| 文案语义场景 | 自由画布构图思路 | 实存能力落点（`scenes.js` / 舞台） | 声音配合 |
| :--- | :--- | :--- | :--- |
| **开场强钩子 / 反常识金句砸屏** | 首帧即出现单一中心大字或数字，提前起跑、卡词落定后停稳阅读 | `ctx.el` + `KC.settle` + `ctx.cueRaw(..., { finishAt: true })`；`camera_motion` 默认 `"none"` | 显式 `sfx_cues` 或画后 Sound Skill 精修 |
| **体量冲击开场 / 作品墙 + 战绩 KPI** | 真实作品墙或实拍贴片 + 中心 KPI 大数字，锁定单一焦点后停稳 | `media_clips` + `scenes.js` 自绘 KPI 层 | 由 `audio.RECIPES` / 显式 cue 配对 |
| **克制画框实拍/流动视频 + 框内胶囊或框外排版** | 实拍进 `media_sandwich` 画框，`stage_fg` 前景按 `ctx.mediaBox` 精确避让排版 | `media_clips` + `scene.layer: "media_sandwich"` + `ctx.mediaBox` | 峰值对齐短音效，切回主讲默认留白 |
| **误区文字 → 真相画面反转** | 痛点旧项被红线划穿或 3D 双面翻牌，真相当场立住 | `ctx.strikeFlip({ mode: "strike" / "flip3d", progress })` | 划穿瞬间峰值对齐 `strike_slash` / `soft_thud` |
| **架构分层 / 渲染管线轴测叠层** | 自由 CSS 3D / SVG 轴测分层，逐层按词揭示 | `ctx.el` / `ctx.svg` + `ctx.cueRaw` 分步进度 | 按揭示节点显式编排轻音效 |
| **历史时间线 / 节点关系树 / 资金流 / 路径对比** | 超画幅连续空间，相机按观察目标平移或聚焦 | `ctx.el` / `ctx.svg` + `ctx.directedCamera`（聚焦停稳）或 `camera_track` | 节点到点短音效，避免全程铺满 |
| **双方案 / 双模型同屏动态焦点切换对比** | 同屏双栏比例切换或焦点交替，单帧只留一个高亮主角 | `scenes.js` 自绘布局 + `ctx.directedCamera` / `ctx.cueRaw` | 切换点轻提示，禁用连续重复缩放 |
| **大章节明暗翻转 / 章节切换** | 明暗极性硬切或径向擦除，给清晰翻章信号 | `enter_transition`（`radial_wipe` / `curtain_up`）+ `scenes.js` 换色 | 气口处章节引导音 |
| **痛点划除三段式反转** | 建立 → 红线划除/盖章 → 结论横幅依次落稳 | `ctx.strikeFlip` + `ctx.cueRaw` 分拍 | `strike_slash` / `highlight_chime` 峰值对齐 |
| **真人露脸呼出 / 结尾 CTA** | 切回 `person(mode="full")` 或左侧主讲舱，重音词克制微推 | `person[]` 关键帧（`full` / `panel` / `pip` / `hidden`） | 切回主讲默认不加音效 |
| **浏览器自动化 / 社媒互动 / 扫描入表** | 真界面截图/录屏走横屏六招聚焦，光标动作与口播同拍 | `ctx.uiSliceRelay` / `ctx.cursorFocusZoom` / `ctx.uiCleanCloseup` | `ui_click` / `scan_ping` 等克制提示 |
| **效率赛跑 / 量化大数 / 多原则拆解** | 数字在语义锚点滚停到终值，配柱图/进度对比 | `ctx.el` + `ctx.cueRaw` + `ctx.chartTrackTour` | `highlight_chime` 等点睛音效 |
| **WebGL / 3D 空间演示** | 用 `scenes.js` 原生 Canvas/WebGL/Three.js 自建空间或 SVG 透视层，外部渲染素材按 `media_clips` 接入 | `scenes.js` 原生绘制 + `ctx.directedCamera`；无固定 3D 模板 | 按段落显式编排，留足停稳阅读窗 |

> **本地预览与交付**：不做旧版交互式舞台预览；用 `make_video.py sheet` / `preflight` / `accept` / `sound preview` 检查接触表、手机缩略图、关键点验货单与局部带声小样；需要剪映二次精修时用 `make_video.py draft` 导出多轨草稿。
