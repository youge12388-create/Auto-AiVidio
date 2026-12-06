---
name: editing-craft
description: >-
  口播与知识类视频的剪辑决策与手法运用大师技能（融合 skJack/kelip-edit 613 分钟 / 14,663 刀头部作者逐帧统计规则
  与 Auto-AiVidio 64 套舞台原语 / 自适应画框 / 人像机位 / 峰值音效 / Vibe 3D 引擎）。解决“引擎渲染能力够了但不知道
  什么时候剪、挂哪个词、哪些句子不该剪、该用哪套剪辑手法与素材配方、怎么避免 PPT 化翻页”的核心痛点。任何涉及
  「把口播剪成片 / 像小Lin说（何同学、影视飓风）那样剪 / 这里怎么切 / 节奏太平了 / 配什么素材和手法 / 录前先出剪辑计划
  与素材清单 / 粗剪接缝怎么盖 / 怎么把 64 套原语用到剪辑里」的请求都应调用本技能。
---

# Editing Craft · 口播剪辑决策与手法运用大师技能

> **核心理念**：`Auto-AiVidio` 已经具备 64 套舞台原语、10 套双极性主题、分辨率感知自适应画框、39 槽峰值对齐音效与 60fps 3D 引擎；真正决定一条片子像**头部创作者成片**还是**机械翻页 AI PPT**的，是**剪辑决策层**：
> 1. **什么时候剪**（挂在具体词上、区分停顿后与句中提前量、整屏吸附停顿、停留与收尾硬门槛、何时主动不剪）；
> 2. **剪成什么手法**（按 27 类口播句子语义 × 7 类画面需求 × 主/陪衬句，从 9 族剪辑原语精准路由到我们的舞台原语、人像机位、自适应画框与运镜）；
> 3. **配什么素材、对得多准、怎么防限流与穿帮**（整屏泛指场景 vs 叠层精确实体、截图数字一致性、接缝帧级掩盖、前置口播变速）。
>
> **统计基准来源**：融合 [`skJack/kelip-edit`](https://github.com/skJack/kelip-edit)（MIT）对**小Lin说、何同学、影视飓风**各 10 条片子（共 613 分钟、14,663 个剪辑点、7,698 句话、11,591 段素材）的量化标注统计，并与 `Auto-AiVidio` 视觉/画框/音频工程体系完整融合。

---

## 0. 三层零冲突分工 + 对用户说大白话

- **对用户沟通必须说人话、不报过程文件**：本技能里的英文代号（如 `M.DATA`、`CUT.SCALE`、`GFX.BUILD`）、后台命令以及内部过程文件名/目录（如 `edit_plan.json`、`words_estimated.json`、`transcript.json`、`cut.mp4`、`projects/<name>`）仅供 AI 自己查询与执行；向用户解释剪辑方案、讲解为什么这里切镜头或这里不剪时，**一律翻译成直白的中文**（如“讲到数字就配增长图表”“转折处切回真人拉近镜头”“这句是过渡废话，画面不动让观众喘口气”），不要在回复里贴命令、英文编号或一堆过程文件路径。
- **第 1 层 · 唯一剪辑与画面导演（本技能管）**：选定剪辑风格预设（`xiaolin` / `hetongxue` / `mediastorm` / `koubo_pip`），全权决定**何时切、挂哪个词、哪些句留白、切真人还是切高清全屏实拍还是叠动态图、转场与高能动作配额**；系统不再另起第二套互相打架的画面决策层。
- **第 2 层 · 64 套舞台组件平等选角池（`src/koubo/primitives.py` 管）**：当本技能决定“这句需要动态信息图/图表/对比/时间线”时，全部 **64 套**内置舞台原语按内容句意、题材、画幅、能量配额与跨片防撞脸账本**平等打分竞选**（7 套新语法原语零特权，默认返回首选 + 2 备选 + `why`，可用 `make_video.py catalog --recommend "<文案>"` 秒查）。
- **第 3 层 · 服化道与清晰度安全网（`themes.py` + `media.py` 管）**：10 套双极性主题只管配色/字体/底纹/动效手感，**绝不绑定特定动效**；自适应画框只负责兜底防低清糊图（放大 `≤ 1.25×`、竖图进横屏走 `device_phone`），当 `hetongxue` / `mediastorm` 风格拿到对应画幅的原生 `≥ 1080p` 高清实拍视频时，直接放行干净全屏不强行套框。
- **切忌踩坑**：哪怕节奏 0 告警，若反复只用那几个固定模板，依然会有“AI 模板味”；反过来，哪怕主题再高级，如果**每行字幕切一刀、每刀加转场、文字闪一下不到 1 秒**，依然是“精装 PPT”。

---

## 1. 四套量化剪辑节奏预设（先定节奏基准）

| 维度 | `xiaolin`（小Lin说） | `hetongxue`（何同学） | `mediastorm`（影视飓风） | `koubo_pip`（常驻伴讲） |
| :--- | :---: | :---: | :---: | :---: |
| **一句话气质** | 高密信息图 + 网上实拍，主讲常在侧舱/小窗，标注与卡片最密 | 科技产品纪录片：官方片 + 实拍 + 3D，素材占 85%，偶有过黑呼吸 | 数码测评实拍：实拍 + 素材库 + 少量梗片，最稀、字最少 | 沿用小Lin说节奏/提前量/停留，主讲人通过 `panel`/`pip` 高频伴讲 |
| **每分钟总剪辑（同刻合算 1 刀）** | **27.5** | **24.2** | **17.7** | **27.5**（阅读放宽） |
| **每分钟换镜头 / 换版式** | 22.4 | 19.8 | 16.1 | 22.4 |
| **每分钟独立叠字叠图** | 3.0 | 2.4 | 0.6 | 3.0 |
| **相邻剪辑间隔中位** | 1.5 s | 1.8 s | 2.6 s | 1.5–2.9 s |
| **素材镜头中位时长** | 1.5 s | 2.0 s | 2.8 s | 1.5–3.2 s |
| **换素材带转场占比** | **5%** | **13%** | **6%** | **5%** |
| **低 / 中 / 高能量占比** | 87% / 10% / 4% | 80% / 16% / 4% | 90% / 7% / 3% | 87% / 10% / 4% |
| **高冲击（震屏/闪白/急推）/ 分** | ≤ 0.79 | ≤ 0.68 | ≤ 0.30 | ≤ 0.79 |
| **放素材留小窗 / 每次离开中位** | 24% / 4.3 s | 0% / 11.8 s | 0% / 9.4 s | 常驻伴讲（不比） |
| **有剪辑句子（全 / 主 / 陪衬）** | 77% / 84% / 57% | 79% / 84% / 56% | 68% / 75% / 40% | 77% / 84% / 57% |
| **适合我们的什么片子** | 财经/商业/AI 工具与方法论拆解、知识科普 | 有产品实录/3D 模型/硬件演示的科技片 | 实拍测评、访谈、体验、克制纪录叙事 | 全程伴讲型工具教程、高信息密度口播 |

> 完整 JSON 基准参数位于 `skills/editing-craft/data/presets.json`，可随时用 `<PY> make_video.py editplan check` 自动比对。

---

## 2. 八大时机铁律（什么时候剪 · 精确到帧）

1. **挂在具体词上，严禁按字幕行机械翻页（Anti-PPT）**：
   - 头部作者 **72%–91%** 的剪辑挂在一个具体的词上，而在字幕行起点产生变化的只有 **26%–43%**；
   - **挑词按词性，别凭主观“重要性”**（纯看文字挑“重点词”与剪辑师实操一致率仅 15%！）：
     - **第一优先级（实体/东西）**：普通名词（21%–28%）、地名（小Lin说 10%）、英文型号/产品名（何同学 7%/影视飓风 6%）、数字/人名；
     - **第二优先级（逻辑翻转）**：转折连词（8%–9%，如「但是」「所以」「其实」）；
     - **低优先级**：动词、副词（出现比例低于随机）。
   - 写 `edit_plan.json` 的 `at` 时，**照 `transcript.json` 里 ASR 的实际字面抄**（含同音错字），遇到重复词优先多带 1–2 个相邻字构成唯一短语（比硬写 `after` 秒数更稳）。

2. **Whisper 双口径提前量 + 音量门限纠偏**：
   - **停顿后的词**（前方人声静音 `≥ 0.12s`）：画面提前 **~120 ms**（实测中位 `117 / 123 / 128 ms`），剪辑点自然落进停顿里；
   - **句中的词**（连续说话中）：画面直接卡 **Whisper 开口时刻（`~0 ms`，实测 `+37 / -19 / -18 ms`）**——因为 Whisper 时间戳本身就比真实发声早约 `140 ms`，**切忌一刀切全减 120ms**；
   - Whisper 常把词的起点拉长吞进前面的停顿，`make_video.py editplan resolve` 会用人声能量门限 `max(p99 - 38 dB, p5 + 6 dB)` 自动纠正开口时刻。

3. **整屏切优先吸进停顿，叠字叠图跟词走**：
   - 整屏切换（换素材/换版式/切回主讲）落在停顿里的比例是 **31%–53%**（为随机的 **1.8–3.4 倍**）；当整屏挂靠词距前一个停顿结束 `≤ 0.35s` 时，`editplan resolve` 自动将其吸进停顿末尾前 `~120ms`（不需要吸附时显式标 `"snap": false`）；
   - 叠字叠图只有 **13%–14%** 在停顿里，它们严格跟着关键词出现，**不要为了进停顿而改挂别的词**。

4. **字和图停留 ≥ 1.0 秒（中位 3.1–3.4 秒）& 动作做完再切（≥ 0.5 秒）**：
   - 91%–93% 的叠字/信息图至少停留 **1.0 秒**（中位 `3.1–3.4 s`），绝不让大字和卡片一闪而过；
   - 97%–98% 的镜头内最后一个动作（运镜、卡片弹入、胶囊亮起）距离下一刀 **`≥ 0.5 秒`**，严禁动作刚起一半就硬切走。

5. **默认硬切（87%–95%）+ 默认低能量（80%–90%）**：
   - 换素材带可见转场（`enter_transition`）仅占 **5%–13%**，绝大多数镜头间用干脆的硬切（`CUT.HARD`）；
   - 80%–90% 的画面动作是低能量平稳呈现；高能量冲击（震屏、闪白、急推、全屏砸屏）克制在 **每分钟 0.3–0.8 次**；
   - **声音配合**：切回主讲人默认**不加音效**（留白呼吸）；从主讲人切出到重磅证据/信息图时给清晰峰值引导音（衔接 `skills/sound/SKILL.md`）。

6. **主动留白（`no_edit`）+ 每刀写 `why`（根除“为剪而剪”）**：
   - **主句**（承载新信息/核心观点）：75%–84% 有剪辑；
   - **陪衬句**（铺垫、过渡、重复强调）：仅 40%–57% 有剪辑，大胆保持画面不动；
   - **难配画面的抽象句**（可画度 1–2 分）：仅 21%–54% 有剪辑，且几乎不出字不出图；
   - 在策划阶段把故意不剪的句子写进 `no_edit`，每条剪辑事件必须写清 `why`（句子语义类型 + 依据），写不出依据的镜头直接删掉。

7. **主讲人何时回来 + 粗剪接缝帧级掩盖**：
   - **切回主讲人（`person.mode: "full"`）的 4 大高发点**：**设问**（何同学 31%↑）、**转折**（小Lin说 43%↑）、**章节/转场**（小Lin说 46–47%↑）、**强情绪/吐槽/总结**（小Lin说 46%↑）；
   - **开头纪律**：口播短视频直接进入口播或强钩子正文，**不加独立封面片头、静音字卡或空白等待**；首镜出主讲时中位 `3–5s` 第一次切走；
   - **粗剪接缝必盖**：凡 `roughcut` 或静音切除产生的接缝处，只要主讲人在画面上（`full`/`panel`/`pip`），摄像头必跳帧！必须**对齐到接缝那一帧**（`at_time`）执行换素材、景别突变（`person.zoom: 1.12–1.15`）或切换 `hidden`，不可差几帧靠挂词蒙混。

8. **口播整体加速必须前置（1.03–1.10×，常用 1.05×）**：
   - 只能在**做剪辑计划之前**只加速口播人声（`atempo` 不变调）、摄像头画面与逐字时间轴；
   - **严禁成片渲染完再整片加速**（否则动画曲线失真、官方素材变快、还会丢帧）；加速后需重跑 `editplan resolve` 核查是否有字卡跌破 1 秒。

---

## 3. 句子语义 → 剪辑手法 → `Auto-AiVidio` 精确落地速查

> 下表为最高频 14 类（**完整 27 类语义 + 7 类画面需求 + 主/陪衬统计**见 `skills/editing-craft/references/sentence-to-koubo.md`，也可用 `<PY> make_video.py editplan guide --sentence 数据,转折` 按需秒查）。

| 句子在做什么 | 头部作者核心剪法（统计特征） | `Auto-AiVidio` 精确技术落地（原语 / 画框 / 机位 / 音效） |
| :--- | :--- | :--- |
| **数据 / 量化** (`M.DATA`) | 小Lin说 61%↑出字/58%↑出图；何同学 53%↑；约一半是“把数字画成图” | `counter_equation` / `prism_metric_monolith_3d` / `editorial_stat_sheet` / `cinema_stage_chart` / `bar_race_leaderboard` + `counter_roll_ticks`；评测实拍向可切 `framed_media_callout` 实物+角标 |
| **定义 / 术语** (`M.DEFINE`) | 小Lin说 71%↑出字，名词解释卡高发 | `title_card` / `floating_wing_badges`（主讲 `panel` 旁浮术语卡）或 `kinetic_stamp_pop`（词条+小字释义）；停留 `≥ 2.5s` |
| **列举 / 步骤** (`M.LIST` / `M.STEP`) | 分步揭示（小Lin说 137 次）、要点逐条、换版式↑ | `bullets` / `pipeline` / `saas_curve_flow` / `split_showcase` / `card_stack_3d`（按挂靠词设 `reveal_at` / `beats` 逐条点亮，忌整屏拍死） |
| **机制 / 结构** (`M.MECHANISM`) | 示意图 + 分步揭示（小Lin说）；3D 模型 + 缩放穿越（何同学） | `timeline_graph_flow`（`tree`/`flow`）/ `card_stack_3d` / `bento_glass_stack_3d` / `mindmap_burst` / `beam_hub_matrix`；强 3D 段落可联动 `vibe.py` |
| **证据 / 引用** (`M.QUOTE` / `NEED.EVIDENCE`) | 网页截图 + 框选高亮 + 缓推（何同学证据句 40% 截图、48% 运镜↑）+ 角标出处 | `make_video.py capture --highlight` 2× DPI 实拍 → `framed_media_callout`（`browser` 框 + `layer: "media_sandwich"` + 亚像素慢推 `0.8%/s` + 左下角 `source_note`）或 `highlighter_doc_extract` / `quote` |
| **例证 / 案例** (`M.EXAMPLE`) | 直接展示所说对象（约 80%）；素材库实拍或官方片 | 自有实录 `assets/own/` 或高清真视频 → `media_clips`（`layout: "auto"`, `frame: "auto"`, 面积 `24%–46%`）配 `framed_media_callout` 或原生 1080p `allow_fullbleed: true` |
| **对比 / 反转** (`M.COMPARE`) | 并排对比 + 标注文字 + 切回主讲（小Lin说 39%↑） | `asymmetric_focus_morph`（零硬切焦点伸缩）/ `card_flip_reveal`（3D 误区→真相翻牌）/ `myth_buster` / `saas_compare_flow` / `speed_race` / `before_after_wipe` |
| **身份 / 介绍他人** (`M.INTRO_OTHER`) | 该人物实拍/新闻图 + 下三分之一人名条 | 人物高清图/视频进 `framed_center`（`mat`/`polaroid`）+ `framed_media_callout` 人名身份胶囊（或 `magazine_editorial_split`），附 `source_note` |
| **时间 / 地点** (`M.TIMEPLACE`) | 时间轴、地图、旧影像复古质感；地名是高频挂靠词 | `timeline_graph_flow`（`rail`/`atlas`）/ `timeline_evolution`；历史旧照放 `polaroid`/`mat` 画框配 `archival_paper` 局部 `aesthetic_override` |
| **设问 / 转折** (`M.QUESTION` / `M.TURN`) | **切回主讲**（设问何同学 31%↑、转折小Lin说 43%↑）+ 景别突变 | `person` 切回 `mode: "full"`（`layout: "card"`）+ 在转折词上给 Punch Zoom（`zoom: 1.12–1.15`）+ 静默（不强加 Whoosh）或 `person_callout` |
| **抖包袱 / 吐槽** (`M.JOKE`) | 比喻/玩梗画面、景别突变、暗角聚光 | `person` Punch Zoom / `danmaku_barrage_storm` / 轻梗图进 `editorial_float` + `semantic_foley_accent` 单声拟音（后接冷场金句设 `sfx_silence: true`） |
| **过程演示 / 操作** (`M.DEMO`) | 界面录屏 + 定点推近高亮操作区（93%–95% 直接展示） | 自有录屏进 `saas_window_stage` / `framed_media_callout`（`saas_window`/`device_phone` + `crop_pct` 裁任务栏 + `box_keys` 聚焦）或 `browser_agent` / `terminal_code_matrix` |
| **章节 / 转场** (`M.CHAPTER` / `M.TRANSITION`) | 切回主讲（46%–47%↑）+ 标题章节卡 / 明暗翻转 | `chapter_bumper` / `atelier_title_plate` + 全画布明暗极性翻转（`curtain_up` / `radial_wipe`）+ 前置 `0.45–0.6s` 气口 `news_pause_stinger` |
| **陪衬句 / 难画句** (`WT.SUB` / 可画度 1–2) | **克制少剪或不剪**（不出字不出图，维持当前画面或人像） | 写入 `no_edit`，延续上一镜 `media_clips` 或 `person(mode="full")` 自然口播，不强塞特效 |

---

## 4. 9 族剪辑手法 → `Auto-AiVidio` 引擎运用全景

> 完整 108 项原语用量与 `storyboard.json` 写法见 `skills/editing-craft/references/techniques-to-engine.md`。

- **`CUT`（切）**：默认 `CUT.HARD`（场景首尾无缝衔接，占 87–95%）；`CUT.SCALE` 景别突变用 `person` 关键帧 `zoom: 1.0 → 1.14`（专治设问/转折/盖粗剪接缝）。
- **`TRN`（转场）**：严控在 5%–13%！优先级严格服从 `docs/motion-grammar.md`：`shared_morph` / `box_keys`（P1）> `camera_pan`（P2）> `curtain_up` / `radial_wipe` 章节明暗翻转（P3）> `fade`（P4）。
- **`CAM`（后期运镜）**：静图与截图**绝不干放**！画框内自动走 PIL 浮点亚像素慢推（`kb_rate: 0.008`，上限 `0.02`，含推镜总放大 `≤ 1.25×`）；画框位移聚焦用 `media_clips[].box_keys`；长图谱漫游用 `timeline_graph_flow.camera.follow: true`。
- **`LAY`（版式）**：`person` 四态（`full` / `panel` / `pip` / `hidden`）× `media_clips` 自适应布局（`framed_center` / `framed_left` / `framed_right` / `split_left` / `editorial_float` / `device_phone`）× `scene.layer: "media_sandwich"`（文字在 `stage_fg` 前景清晰排布）。
- **`TXT` & `GFX`（字与图形）**：区分两类字——① 画面自带字与左下角出处 `source_note`（算 `base` 画面本身）；② 跟着关键词跳出的大字/数字/标签/分步要点（必须有独立挂靠词时间锚点，确保停留 `≥ 1.0s` 且支持 `tts` 重映射）。
- **`FX`（质感）**：通过 `meta.aesthetic` + `scene.theme`（`light`/`dark`）+ `surface`（`paper_grain` / `film_grain` / `blueprint_grid` 等 14 种）+ 单镜 `scene.aesthetic_override` 实现，零硬编码杂色。
- **`AUD`（声音）**：走 `skills/sound/SKILL.md` 39 槽实录 Foley + 12 项峰值对齐 `audio.RECIPES` + 8 首真实 BGM + **“切出给引导、切回主讲静默留白”**原则。

---

## 5. 素材精度、后期加工、MotionFace 借动作与避坑红线

> 详见 `skills/editing-craft/references/assets-and-hygiene.md`。

1. **整屏“意思到了就行”，叠层“必须精确同一实体”**：
   - 整屏空镜素材有 39%–41% 是“泛指场景”（说“消费疲软”配商场货架空镜即可）；
   - 叠上去的字、数字、图表、型号有 **59%–70%** 必须精确对准口播原话实体。
2. **中英双语检索词 + 先抽帧验内容**：
   - 点名实体：`名字 + 事件 + 年份/型号`（中英各一组）；泛指场景：`场景 + 景别/动作`（如 `aerial / close-up / macro`）；
   - 截选外部视频入出点前，先看 `assets_sheet.jpg` 或抽帧确认那一秒画面里到底是什么（防止画面数字滚动错位或误截）。
3. **截图数字一致性 & 隐私脱敏 & 外部角标**：
   - 截图、看板上露出的数字（天数、金额、分数）必须与口播一致，对不上就裁切/打码或在画面说明；
   - 私人信息（陌生人头像昵称、聊天记录、个人健康/分数、内部涉密界面）一律裁净或打码；
   - 外部素材统一配左下角 `source_note`（如「素材来源：xx 官方 / 网络」），算画面本身不占叠字配额。
4. **反平台限流（原创度铁律）**：
   - 外部他人视频只做**短引用**；整段播放他人视频、大图连放或几十张截图墙极易被平台判「复制他人素材」限流（实测他人画面占全片 ~1/3 即可能触发限流）；
   - 讲解他人视频或案例时，优先用我们的 64 套舞台原语或轻量 `custom_stage.js` **结构化重绘**（名字和数据照写）。
5. **借鉴对标视频 / MotionFace 动效的正确姿势（沉淀招式，不造特权模板）**：
   - 按“这句口播要讲清什么”（拆分类/显倍数/破误区/沿线巡游/追踪榜单行）找动作逻辑参考；
   - **只提炼可复用的动作招式（写入 `primitives.py` 能力卡 `moves`）与物理手感，不抄配色排版、绝不把复刻模块设为特权常驻默认**——让它在 64 套全池里按内容适配度平等竞选，卡点严格取本期 `edit_plan.resolved.json` 的帧号。

---

## 6. 实操工作流与 `make_video.py editplan` 命令速查

本引擎已将 `kelip-edit` 核心算法原生集成到 `src/koubo/editorial.py`（直接读项目 `transcript.json`、`cut.mp4`、`roughcut_plan.json` / `cut_report.json` 与 `storyboard.json`）：

```powershell
# 场景 A · 还没录视频：先按口播稿估算逐字时间轴，提前做剪辑计划与素材清单
<PY> make_video.py editplan estimate projects/<name>/script.md --out projects/<name>/words_estimated.json --adlib 1.18

# 场景 B · 已粗剪/转写：把挂在口播原话上的 edit_plan.json 解析成精确帧号 + 可读审片表 edit_plan.md
# （自动执行：分字插值 + 人声音量门限修正 Whisper 开口 + 停顿后 120ms/句中 0ms 提前量 + 整屏吸进停顿 + 停留/收尾/why/接缝全检）
<PY> make_video.py editplan resolve projects/<name> --plan projects/<name>/edit_plan.json [--script projects/<name>/script.md]

# 场景 C · 头部对标体检：一键对比 xiaolin / hetongxue / mediastorm / koubo_pip 基准
# 同时支持检查 edit_plan.resolved.json（规划期）和 storyboard.json（成片分镜期）！
<PY> make_video.py editplan check projects/<name> --style xiaolin
<PY> make_video.py editplan check projects/<name>/edit_plan.resolved.json --style hetongxue

# 场景 D · 低耗按需查询：按句子类型、原语族或风格秒查统计与 Auto-AiVidio 落地招式
<PY> make_video.py editplan guide --sentence 数据,转折,对比
<PY> make_video.py editplan guide --prim CAM,GFX
<PY> make_video.py editplan guide --style mediastorm
```

### 在 `auto-aividio` 双闸口流程中的无缝衔接
1. **Gate 1A（定调前）**：向用户同时确认 **视觉外观（10 主题 + 五轴偏离）** 与 **剪辑节奏预设（`xiaolin` / `hetongxue` / `mediastorm` / `koubo_pip`）**；
2. **Gate 1B（分镜策划前）**：通读全稿给每句定性（主/陪衬 + 27 类语义 + 7 类画面需求），优先产出**挂在具体词上、带 `no_edit` 与 `why`** 的剪辑计划（必要时跑 `editplan resolve` + `editplan check` 校验节奏、停顿吸附与粗剪接缝）+ 素材清单，再映射落地到 `storyboard.json`（保留 `meta.editing_style` 及镜头 `anchor_word`/`why`）；
3. **Gate 2（渲染前预审）**：在 `preflight --strict` 之外跑 `editplan check projects/<name>` 复核节奏、转场克制度、停留时长与接缝掩盖，再发 `contact_sheet.jpg` 给用户拍板。

---

## 7. 按需深入查阅（省 Token，平时无需通读）

- 完整 **27 类句子语义 + 7 类画面需求 + 主/陪衬/可画度/情绪** 统计与 `Auto-AiVidio` 原语映射：`skills/editing-craft/references/sentence-to-koubo.md`
- 完整 **9 族 108 项剪辑手法原语** 头部用量与 `Auto-AiVidio` 实现手册：`skills/editing-craft/references/techniques-to-engine.md`
- **素材配方、双语检索词、后期加工、MotionFace 借动作与合规避坑**：`skills/editing-craft/references/assets-and-hygiene.md`
- **量化风格基准数据与术语词典**：`skills/editing-craft/data/presets.json`、`skills/editing-craft/data/names.json`
