# 27 类口播句子语义 × 7 类画面需求 → `Auto-AiVidio` 剪辑手法映射全表

> **数据来源**：融合 `skJack/kelip-edit` 对小Lin说（284 分钟）、何同学（158 分钟）、影视飓风（171 分钟）共 613 分钟、7,698 句话、14,663 个剪辑的实测统计（`↑` = 高于该作者全片均值 ≥1.3×，`↓` = 低于均值 ≤0.7×）。
> **使用方式**：平时无需整读本文件；按句查阅或直接运行 `<PY> make_video.py editplan guide --sentence 数据,转折,对比` 秒级提取对应条目。

---

## 一、 决策总闸：先判权重、可画度与情绪（决定“剪不剪、剪多密”）

| 句级属性 | 有剪辑（小Lin / 何 / 飓风） | 换素材 | 切回主讲 | 出字 / 出图 | `Auto-AiVidio` 决策法则 |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **主句 (`WT.MAIN`)**：承载新信息/核心观点 | **84% / 84% / 75%** | 63% / 60% / 52% | 31% / 20% / 21% | 小Lin 49%/45% · 何 28%/31% · 飓风 15%/12% | **重点配置区**：优先挂名词/数字/模型名，配主舞台原语或画框实拍 |
| **陪衬句 (`WT.SUB`)**：铺垫/过渡/重复 | **57% / 56% / 40%↓** | 38%↓ / 38%↓ / 22%↓ | 19%↓ / 12%↓ / 10%↓ | 均 `↓`（明显减少字图） | **主动留白区**：大胆写进 `no_edit`，延续上一镜画面或人像呼吸 |
| **可画度低 (1–2 分)**：抽象概念/过渡废话 | **54%↓ / 45%↓ / 21%↓** | 33%↓ / 9%↓ / 14%↓ | 16%↓ / 9%↓ / 7%↓ | 几乎不出字不出图（飓风 3%/0%） | **严禁硬配图 PPT 化**：切回主讲或保静默延续，只给轻景别变化 |
| **可画度高 (4–5 分)**：具象物品/界面/动作 | 57% / 83% / 69% | 35%↓ / 54% / 43% | 8%↓ / 14% / 18% | 75%–82% 直接展示所说实物 | 优先调用 `assets/own/` 实拍/录屏或真视频进 `framed_media_callout` |
| **情绪强 (4–5 分)**：反问/震撼/吐槽/定论 | 78% / 82% / 73% | 63% / 66% / 44% | **小Lin 46%↑ / 飓风 26%↑** | 景别/运镜全员 `↑`（34%/26%/19%） | 切回 `person(mode="full", zoom=1.14)` 景别突变，或给高对比金句镜 |

---

## 二、 7 类画面需求（`NEED.*`）→ 引擎路由总纲

| 画面需求 | 核心任务 | 头部高频手法（小Lin / 何 / 飓风） | `Auto-AiVidio` 黄金技术落点 |
| :--- | :--- | :--- | :--- |
| **`NEED.EVIDENCE` 证据** | 拿出原始出处、新闻、网页、报告 | 剪辑率 89%/100%/83%；**运镜/出字/出图全员 `↑`**；何同学 40% 网页截图 + 26% 静图推拉 + 标记强调 | `make_video.py capture --highlight` 2× DPI 实拍 → `framed_media_callout`（`browser` 框 + `media_sandwich` + 0.8%/s 亚像素推镜 + 左下 `source_note`）或 `highlighter_doc_extract` |
| **`NEED.IDENTITY` 身份** | 交代人物、账号、品牌是谁 | 换素材 70%/57%/63%↑；人名条 + 人物本尊画面（同一实体 64%–66%） | 人物清晰图/片进 `framed_center`（`mat`/`polaroid`）+ 前景人名条胶囊（`framed_media_callout`）或 `magazine_editorial_split` |
| **`NEED.QUANTITY` 量化** | 把数字、涨跌、比例、趋势画出来 | **出字 61%↑/56%↑/21%↑；出图 57%↑/55%↑/19%↑**；图表 + 数字强调 + 标注文字 | `counter_equation` / `prism_metric_monolith_3d` / `editorial_stat_sheet` / `cinema_stage_chart` / `bar_race_leaderboard` + `counter_roll_ticks` |
| **`NEED.CONTRAST` 对比** | 两样东西并排、前后、优劣对比 | 换版式 `↑` + **切回主讲↑（小Lin 39% / 飓风 33%）**；并排/标注/图表 | `asymmetric_focus_morph` / `card_flip_reveal` / `saas_compare_flow` / `speed_race` / `before_after_wipe` / `paper_balance_scale` / `compare` |
| **`NEED.STRUCTURE` 结构** | 关系、流程、层级、多步骤拆解 | 剪辑率 87%/91%/88%；小Lin 分步揭示 198/示意图 127；何 3D 模型 40/运镜 29%↑ | `card_stack_3d` / `timeline_graph_flow`（`tree`/`flow`）/ `bento_glass_stack_3d` / `pipeline` / `saas_curve_flow` / `mindmap_burst` + `vibe.py` 3D |
| **`NEED.EMPHASIS` 强调** | 指哪看哪、把词打在屏幕上、划重点 | 景别突变 + 标记强调 + 名词解释卡 + 关键词强调 | `kinetic_stamp_pop`（语素错峰盖章）/ `kinetic_typo_stomp` / `highlighter_doc_extract` / `spotlight_x_ray` |
| **`NEED.NONE` 无专门需求** | 纯口播推进、过渡衔接 | 剪辑率最低（63%/71%/60%），**出字出图全员 `↓`** | 优先写入 `no_edit`；必要时只做极简 `person` 景别微变或延续当前实拍 |

---

## 三、 完整 27 类句子语义（`M.*`）精确打法字典

| # | 语义 ID & 名称 | 定义与识别特征 | 头部作者核心统计与高频手法 | `Auto-AiVidio` 精确落地组合（原语 / 机位 / 画框 / 音效） |
| :-: | :--- | :--- | :--- | :--- |
| 1 | **`M.HOOK` 钩子** | 开场用反常识、痛点、大数字或问题抓人 | 有剪辑 79%/83%/78%；**切回主讲↑**（何 29%/飓风 29%）+ **景别运镜↑**（小Lin 18%/飓风 22%）；开场零空白等待 | `kinetic_stamp_pop`（带 `counter` 滚停）/ `parallax_wall_hero` / `person_callout` + `hook_bg_drift_reveal`（`bgm_fade_in_sec: 0.15`） |
| 2 | **`M.DATA` 数据** | 出现数字、百分比、金额、增速、倍数 | **小Lin 61%↑出字/58%↑出图；何 53%↑/53%↑**；数字强调 + 图表 + 参数卡；约一半是把数字画成图（同一实体 50–64%） | `counter_equation` / `editorial_stat_sheet` / `cinema_stage_chart` / `prism_metric_monolith_3d` / `metrics` / `funnel_conversion`；配 `counter_roll_ticks` + `highlight_chime` |
| 3 | **`M.DEFINE` 定义** | 解释一个术语、概念或工具是什么 | **小Lin 92% 剪、71%↑出字、67%↑出图**，名词解释卡 77 次；何 3D 模型/分步揭示 | `person(mode="panel")` + 侧翼术语解释卡（`title_card` / `floating_wing_badges`）或 `kinetic_stamp_pop`（词条 + 英文小字 + 一行释义），停留 `≥ 2.5s` |
| 4 | **`M.LIST` 列举** | 并列几项要点、清单、盘点（无严格先后） | **剪辑率最高之一 91%/94%/88%**；小Lin 分步揭示 137/要点逐条 98/换版式 48%↑；何 40% 用官方片 | `bullets` / `split_showcase` / `saas_sidebar_showcase` / `saas_receipt_verdict` / `spatial_carousel_deck_3d`（按挂靠词设 `reveal_at` 逐项点亮） |
| 5 | **`M.STEP` 步骤** | 有先后顺序的流程、SOP、操作步骤 | 小Lin 62%↑出字/57%↑出图，代码示意动画 62%；何 37% 自己实拍 + 推移 | `pipeline` / `saas_curve_flow` / `sticker_relay_handoff` / `card_stack_3d`（有实录时 `framed_media_callout` 分步胶囊） |
| 6 | **`M.MECHANISM` 机制** | 讲原理、因果、多对一、系统怎么运作 | 86%/89%/83% 剪；小Lin 分步揭示 90/示意图 76；何 **3D 模型 31/缩放穿越 20/运镜 22%↑** | `timeline_graph_flow`（`tree`/`flow`）/ `card_stack_3d` / `bento_glass_stack_3d` / `beam_hub_matrix` / `mindmap_burst`；高维机制切 `vibe.py` WebGL 3D |
| 7 | **`M.EXAMPLE` 例证** | 举具体例子、案例、实证支撑上句 | 88%/89%/82% 剪；**约 80% 直接展示所说对象**；素材库实拍 + 官方片 + 标注/来源 | 优先 `assets/own/` 实录或高分真视频 → `media_clips(layout="auto", frame="auto")` + `framed_media_callout`（`source_note` 标出处） |
| 8 | **`M.COMPARE` 对比** | A vs B、前后对比、优劣权衡 | **切回主讲↑**（小Lin 39%/飓风 33%）+ 出字出图↑；图表/标注/并排/参数表 | `asymmetric_focus_morph` / `card_flip_reveal`（3D 误区→真相）/ `myth_buster` / `saas_compare_flow` / `speed_race` / `before_after_wipe` / `paper_balance_scale` |
| 9 | **`M.TURN` 转折** | 「但是、然而、其实」推翻或修正前文 | **切回主讲最强信号之一（小Lin 43%↑、何 29%↑、飓风 26%↑）** + 景别突变；挂靠在连词上 | `person(mode="full", zoom=1.14)` 景别突变 + 极性翻转（`light ↔ dark`）或 `myth_buster`（`strike_at` 挂在转折词）；切回主讲**不加音效** |
| 10 | **`M.QUESTION` 设问** | 抛出核心问题、悬念、不立刻回答 | **切回主讲↑（何 31%↑、飓风 25%↑）** + 景别突变；飓风 33% 配短梗/影视切片 | `person(mode="full", layout="card")` + Punch Zoom `1.12×` + `person_callout`（简短问句大字）或停顿留白 `0.35s` |
| 11 | **`M.EMPHASIS` 强调** | 指哪看哪、划重点、把关键概念拍实 | 景别运镜↑；标记强调（圈/框/荧光笔）+ 关键词打屏 + 压暗旁支 | `kinetic_stamp_pop` / `highlighter_doc_extract` / `spotlight_x_ray` / `framed_media_callout` 跨框批注 |
| 12 | **`M.CLAIM` 论点** | 给出一般主张或判断（无更具体类型时兜底） | 81%/84%/76% 剪；景别突变 + 直接展示泛指场景或回到主讲（50%–61% 直接展示，27%–48% 主讲） | 实拍泛指场景进 `framed_center` + 简洁主标，或 `person(mode="panel")` + `floating_wing_badges`；**禁止连续堆叠重型特效** |
| 13 | **`M.QUOTE` 引用** | 引某人原话、公告、推文、论文原文 | **运镜↑（21%/20%/29%）+ 出字↑**；引语卡 + 网页截图 + 框选高亮 + 出处（小Lin 83% 同一实体） | `quote` / `social_feed_sim` / `framed_media_callout`（`browser` 框 + `capture --highlight` + `source_note`） |
| 14 | **`M.TIMEPLACE` 时间地点** | 交代年份、时间线、地理位置、事件坐标 | 89%/90%/88%↑ 剪；小Lin **时间轴 31/复古质感 19**，地名占比 10%（3× 随机）；何 24% 出处证据 | `timeline_graph_flow`（`rail`/`atlas`）/ `timeline_evolution`；历史影像配 `polaroid`/`mat` 画框 + `archival_paper` 单镜换肤 |
| 15 | **`M.JOKE` 抖包袱** | 吐槽、反讽、夸张、制造笑点 | **小Lin 切回主讲 40%↑、运镜 22%↑、比喻玩梗 48%**；景别突变、暗角聚光、短梗图/剪影 | `person(mode="full", zoom=1.15)` 突然推近 + `danmaku_barrage_storm` 或 `editorial_float` 轻梗图 + 单声 `semantic_foley_accent`（后接模仿台词 `sfx_silence: true`） |
| 16 | **`M.PUNCHLINE` 金句** | 可单独摘录的深刻总结或名言 | **切回主讲↑（小Lin 37%/何 25%）**；把核心词打屏 / 暗场高对比沉淀；飓风 9%↓ 少字 | `atelier_title_plate` / `kinetic_hero` / `quote` / `stamp_verdict_seal`；**金句人声段设 `sfx_silence: true` 绝对留白** |
| 17 | **`M.CHAPTER` 章节** | 大板块分章、目录翻页、进度推进 | **小Lin 46%↑ 切回主讲 + 66%↑ 出字（标题章节卡 19、进度导航 4）**；何/飓风克制少字 | `chapter_bumper` / `atelier_title_plate` + 明暗极性翻转（`curtain_up` / `radial_wipe`）+ `0.45–0.6s` 气口 `news_pause_stinger` |
| 18 | **`M.TRANSITION` 转场句** | 口播承上启下（“说完 A，再看 B”） | **全员切回主讲↑（47%/31%/29%）**；小Lin 景别突变/章节卡；何 偶有过黑过白（`TRN.DIP`） | 切回 `person(mode="full")` 承上启下，或在气口处用 `curtain_up` 切换画布明暗极性 |
| 19 | **`M.CHOICE` 选择** | N 选一、排除法、做决定、避坑筛选 | 小Lin 79% 代码示意图 + 压暗旁支 6 + 分步揭示 7 + 框选高亮 38%；何 35%↑ 切回主讲 | `deck_shuffle_3d` / `asymmetric_focus_morph` / `myth_buster`（红线划除排除项，留高亮赢家） |
| 20 | **`M.DEMO` 过程演示** | 软件界面、App、代码或实机一步步操作 | **93%–95% 直接展示，出字出图 `↓`**；景别突变 + 界面演示 + 定点推近操作区 | 自有录屏进 `saas_window_stage` / `framed_media_callout`（`saas_window` / `device_phone` + `crop_pct` 裁边 + `box_keys` 聚焦），或 `browser_agent` / `terminal_code_matrix` / `phone_mockup_reels` |
| 21 | **`M.INTRO_OTHER` 介绍他人** | 介绍嘉宾、创始人、KOL、账号 | **93%/82%/91%↑ 剪**；人名条（`TXT.LOWER_THIRD`）+ 本尊画面（61%–93% 直接展示） | 人物高清照/片进 `framed_center` + `framed_media_callout` 人名条胶囊或 `magazine_editorial_split` |
| 22 | **`M.TITLE` 标题** | 题眼、核心大标题、主题亮相 | 小Lin 71%↑出字/67%↑出图（标题章节卡 82）；注意**不放独立静音封面片头** | `kinetic_stamp_pop` / `atelier_title_plate` / `title_card` / `shader_tyndall_reveal`（紧贴口播正句直接进场） |
| 23 | **`M.CALL` 号召 (CTA)** | 点赞、收藏、关注、试用、评论区互动 | 小Lin 57%↑出字出图（界面演示/屏中屏）；何 33%↑ 切回主讲、5%↓ 少字 | `person(mode="full", layout="card")` + `person_callout` 轻量 CTA 胶囊或 `social_feed_sim` 互动提示 |
| 24 | **`M.ENDING` 结尾** | 全片收束、首尾呼应、谢幕 | **切回主讲↑（小Lin 41%/何 30%）**；何 过黑过白 + 划像收尾；避免戛然而止 | 首尾呼应拉回 `parallax_wall_hero` / `bullets` 复盘清单 + `person_callout` 开放预告 + `success_chord` / BGM 柔和淡出 |
| 25 | **`M.AMBIENCE` 氛围** | 铺垫情绪、叙事停顿、环境渲染 | **剪辑率最低（69%/76%/53%），出字出图全员 `↓`** | `media_clips(layout="ambient_bg", blur≥10)` 或原生 1080p 柔缓实拍 + `warm_swell` 氛围铺底，少字不打扰 |
| 26 | **`M.SELF` 自我介绍** | 讲者报名字或身份 | 影视飓风 69% 剪、**0% 出字出图**、31%↑ 轻景别运镜 | 保持 `person(mode="full")` 自然口播，最多在右下/左下角配极轻 `person_callout` 身份小条，切忌花哨打断 |
| 27 | **`M.SPATIAL` 空间叙事** | 在一张连续画布/地图/架构空间中边移边讲 | 连续空间推拉平移，减少割裂硬切 | `timeline_graph_flow`（`camera.follow: true`）/ `orbit_3d_ring` / `stage_wall_3d` / `ar_spatial_orbit_3d` / `vibe.py` 3D 摄像机巡航 |
