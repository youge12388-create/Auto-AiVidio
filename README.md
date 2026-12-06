# Auto-AiVidio（koubo）— AI 口播三层混合制全自动剪辑引擎 & Agent Skill

> 告别“纯代码 PPT 刷屏”、告别“复制万行模板”、告别“沙沙底噪与塑料电子音”。  
> 基于本机 **FFmpeg + faster-whisper + OpenCV YuNet + Playwright (Chrome Headless) + PIL + pyJianYingDraft**，打造**「真人出镜（自动人脸定位与微推镜）+ 自有实录 / 真实视频 / 2× DPI 网页证据 / 亚像素摄影 B-roll + 轻量插件化透明叠层动态信息图」三层混合制**全自动口播生产流水线。  
> **默认产出 16:9 横屏（1920×1080 @ 30fps）**，按需支持 **9:16 竖屏（1080×1920）**，直出 **成片 MP4 + 剪映专业版可二次编辑多轨草稿 + 8 维 QA 审片报告**。

---

## 核心特性一览

- **前置三闸口防返工交互（看图定风格 · 先定分镜 · 可视化微调工作台）**：
  - **剪映粗剪 + SRT 直通快车道**：`prep --srt "<字幕.srt>"` 自动锁定人工粗剪节奏（跳过静音切除与 Whisper），几秒零错字建基；未剪毛坯片仍保留热词 ASR 与 `roughcut` 自动粗剪；
  - **Gate A · 真实内容风格定调预演图（`lookdev`）**：用当前视频的真实出镜帧与真实口播金句，3–5 秒合成 4 套美学母版对比拼图 `output/style_preview.jpg`；支持 `--ref <对标视频或截图>` 自动抽帧提取明暗基调与主强调色生成复刻方案，告别文字盲猜与盲渲返工；
  - **Gate B · 逐镜可读分镜确认表（`plan`）**：先导出 `storyboard_plan.md` 明列每镜时间戳、原话台词、人像/自有实录层、动效组件与音效点，支持按镜号点菜调整；
  - **Gate C · 本地浏览器微调工作台（`studio`）**：启动 `127.0.0.1` 轻量可视化工作台，实时拖拽字幕 Y 轴、调整字号/错别字、元素缩放、动效时长、人像推镜与主强调色，满意后一键导出成片、三路独立音轨（`output/stems/{voice,bgm,sfx}.wav`）与剪映草稿。
- **融合 `skJack/kelip-edit` 的口播剪辑决策引擎（Editing Craft Skill + `make_video.py editplan`）**：
  - 将小Lin说、何同学、影视飓风 613 分钟 / 14,663 个剪辑点的量化统计（27 类句子语义 × 7 类画面需求 × 9 族 108 项剪辑手法）完整映射到 `Auto-AiVidio` 的 64 套舞台原语、四态人像机位、自适应画框与峰值音效配方（详见 [skills/editing-craft/SKILL.md](skills/editing-craft/SKILL.md)）；
  - 原生集成 `make_video.py editplan` 四大子命令：`estimate`（录前按稿估算逐字时间轴）、`resolve`（挂词精确帧号解析、人声音量门限修正 Whisper 开口、停顿后 120ms / 句中 0ms 双口径提前量、整屏吸进停顿、停留/收尾/语义依据/粗剪接缝帧级核查）、`check`（一键对标 `xiaolin`/`hetongxue`/`mediastorm`/`koubo_pip`，同时支持 `edit_plan.resolved.json` 与原生 `storyboard.json`）与 `guide`（低耗按需速查）。
- **热词 ASR + 文本级口播粗剪 + 自动人脸构图**：
  - `prep --hotwords`（及项目 `hotwords.txt`）注入品牌词与术语，前置轻量滤波降噪大幅降低中英混杂错字；
  - `roughcut` 基于词级时间戳自动识别独立口癖、NG 卡壳重录句与超长气口，审定后一键重剪并无损重算字幕时间轴（自动备份 `cut_raw.mp4` 支持 `--restore` 一键回滚）；
  - 内置 232KB OpenCV **YuNet** 深度学习人脸模型（`assets/models/face_detection_yunet_2023mar.onnx` + 零依赖 YCrCb 兜底），多帧采样自动定位 `face_detect.json`。
- **64 套可组合高定动态特效原语 + 五轴反锁死语法 + 轻量项目插件扩展**：
  - 内置 **10 套双极性设计主题令牌**（`src/koubo/themes.py`：`saas_violet`、`editorial_mono`、`wallstreet_gold`、`cinema_atelier`、`cyber_prism`、`gallery_white`、`archival_paper`、`midnight_blueprint`、`porcelain_jade`、`warm_studio`，均自带 `light` / `dark` 极性自适应强调色），按 `docs/motion-grammar.md` 五轴可组合语法自由搭配，彻底告别单模板锁死；
  - 共享舞台（`templates/stage.html` + `templates/koubo_3d.js` + `templates/motion_grammar.js`）暴露 `window.KouboStage.registerRenderer()`，项目只需写几十行 `custom_stage.js` / `custom_stage.css` 即可扩展专属镜头，**彻底告别整份复制超万行 HTML**。
- **分辨率感知自适应画框 + 自有素材优先 + SHA-256 防复用台账**：
  - 非 `ambient_bg` 媒体硬性限幅 **`≤ 1.25×`**（默认 `layout: "auto"`、`frame: "auto"` 落在 `24%–46%` 面积带，竖图进横屏自动路由 `device_phone`，配合 `stage_fg` 前景透明通道实现框内胶囊与框外多级排版），彻底根除低清图硬拉全屏发虚；
  - `match` 默认开启自有素材优先（`--own-dir` + `crop_pct` 裁切 + 高定画框封装），不乱塞无关外网空镜；静图一律走 **PIL 浮点 box 亚像素慢推**（画框内默认 `0.8%/s`，硬上限 `2.0%/s` 且总放大仍 `≤ 1.25×`），`footage-ledger.json` 自动汇总 `meta.visual_reviews` 审片打分并按 SHA-256 严禁同片素材重复复用。
- **EBU R128 分级响度母带 + 8 首真实多段编曲 BGM + 39/39 全槽位实录 Foley + 12 项峰值对齐微音效配方**：
  - 自适应 STFT Wiener 先降噪后轻压 + EBU R128 分级响度校准（`viral_explainer` `-11.5 LUFS` / `editorial_cinema` `-13.5 LUFS` / `music_showcase` `-13.0 LUFS`）+ True Peak 安全限幅杜绝 AAC 削波；
  - 内置 **39 槽**微音效已实现 **39/39 全实录覆盖**（`assets/audio/custom/*.wav`：Kenney CC0 + Wikimedia CC0 + Freesound CC0 + Mixkit Free，0 合成音兜底），支持 `align: "peak"` + `lead_ms`（`-5..-47ms`）提前量、微爆发 `steps` 与复合层 `layers`（12 项 `audio.RECIPES`）+ **8 首**真实无版权多段编曲 BGM（`40ms` 前瞻停顿闪避与 Vocal Pocket EQ 挖槽）；
  - 融合 [`vibe-motion/sound`](https://github.com/vibe-motion/sound)（浙大猫学长）Sound Skill：内置可配置多源音效库优先级（`assets/audio/sfx_sources.json`：`Kenney -> Freesound -> Mixkit -> Pixabay`）、免 Key Freesound 并发口碑检索（下载量 / 评分人数 / 上传者描述 / 商用许可）、FFmpeg 声学包络质检（前导静音 / 峰值 / 尾音 / 12 格 ASCII 能量条）、`sfx autofill` / `--autofill-sfx` 一键自动解析分镜 `sfx_query` 并绑定至项目 `assets/sfx/`，以及 `--promote-slot` 全局槽位升级。
- **长/短片双梯度 8 维 QA 门禁 + 接触表 + 剪映多轨草稿**：
  - 取消 60 秒短片豁免漏洞，新增短片防特效碎片化（`visual_restraint`）与动态分辨率校验；
  - 自动生成自适应横/竖屏比例的 `contact_sheet.jpg` / `contact_sheet.html` 一屏审片，并同步导出含独立 B-roll 轨、人像轨、纯净舞台轨、可编辑字幕轨、降噪人声轨、BGM 轨、双路 SFX 轨的剪映草稿。

---

## 素材获取途径全景指南

本引擎遵循**「自有实录优先 → 本地共享池 → 免费无版权多渠道 → 2× DPI 网页取证 → 代码动态信息图」**的素材路由顺序，全部素材来源透明、合法且可追溯：

### 1. 视频与摄影图片 B-roll 获取途径（`src/koubo/stock.py` / `matcher.py`）

| 优先级 | 来源渠道 | 资产类型 | 是否需要 Key | 使用方式与特点 |
| --- | --- | --- | --- | --- |
| **1（默认优先）** | **自有实拍 / 实机录屏**（`assets/own/`） | 视频 / 截图 | 无需 | `make_video.py match projects/<name> --own-dir "<目录>"` 自动排除口播原片并导入；支持 `crop_pct` 去任务栏/标签栏 + `frame: "saas_window"` 精致封装 |
| **2** | **本地跨项目共享池**（`assets/broll_library/`） | 视频 / 图片 | 无需 | 零网络耗时、人工审核沉淀；运行 `stock --promote` 或 `catalog --seed` 自动去重入库，越用越富 |
| **3** | **Pexels / Pixabay** | 高清实拍视频 / 图片 | 免费 Key（`.env`） | 在 `.env` 填入 `PEXELS_API_KEY` / `PIXABAY_API_KEY` 即可自动优先接入高质量商业免版权实拍 |
| **4（免 Key）** | **Wikimedia Commons** | 开源视频 / 摄影图 | **免 Key** | `stock --provider wikimedia`；开源 WebM/OGV 视频自动经 FFmpeg 静音转码为标准 H.264 MP4 |
| **5（免 Key）** | **Openverse** | CC 商业可用图片 | **免 Key** | `stock --provider openverse`；聚合 Flickr/Wikimedia 等 CC0/CC-BY 高清图 |
| **6（免 Key）** | **NASA Image & Video Library** | 科技/航天实拍视频与图 | **免 Key** | `stock --provider nasa`；美国联邦公版高清科技、地球、硬件与实验室实拍 |
| **7（免 Key）** | **Internet Archive** | 公版/开源历史与实景视频 | **免 Key** | `stock --provider archive`；自动静音转码为标准短片 |
| **按需可选** | **公开视频源（`yt-dlp`）** | 公开实拍高光片段 | 需本机安装 `yt-dlp` | `make_video.py stock projects/<name> --ytdlp-url "<URL>" --start-sec 10 --end-sec 16` |

### 2. 真实网页证据取证（`src/koubo/receipts.py`）

- **指定官方页面 2× DPI 实拍**：使用 Playwright Headless Chrome（`device_scale_factor=2`）高清截取官网、定价页、报告页或文档页，支持 `--selector` 精准裁切元素与 `--highlight` 框选重点：
  ```powershell
  .venv\Scripts\python.exe make_video.py capture projects/my_video --url "https://example.com" --name pricing --highlight "#plan"
  ```
- **主题词自动百科证据卡片**：免 URL 直接按口播术语抓取权威百科摘要页并高亮实拍（默认克制，全片网页证据建议 ≤ 22%，硬上限 35%）：
  ```powershell
  .venv\Scripts\python.exe make_video.py capture projects/my_video --topic "人工智能"
  ```

### 3. 真实音频素材获取途径（BGM + Foley 实录音效）

| 音频类型 | 覆盖规模 | 实际来源与版权许可 | 获取与生效方式 |
| --- | --- | --- | --- |
| **真实 Foley 物理/界面/转场微音效** | **39/39 全槽位实录**（已随仓自带，含 12 项峰值对齐动效配方） | **Kenney.nl CC0 1.0** + **Wikimedia Commons CC0** + **Freesound CC0** + **Mixkit Free**，全量免署名商用 | 已统一去静音、48kHz 标准化、实测 `peak_time_sec` 并随仓保存在 `assets/audio/custom/*.wav`；完整来源与声学参数见 [sfx_manifest.json](assets/audio/custom/sfx_manifest.json) |
| **Sound Skill 多源实录音效与自动配音闭环** | 百万级按需动态匹配 + 一键自动绑定 | **Kenney → Freesound（免 Key 口碑榜）→ Mixkit（免 Key 商用）→ Pixabay（本地池）**，融合 `vibe-motion/sound` 选材启发式 | 优先级与选材规则见 [sfx_sources.json](assets/audio/sfx_sources.json) 与 [skills/sound/SKILL.md](skills/sound/SKILL.md)；支持 `make_video.py sfx autofill projects/<name> [--bespoke]`、`match --autofill-sfx` 与 `render --autofill-sfx` 自动解析分镜 `sfx_query` / `"search:..."` 并绑定 |
| **8 首真实多段编曲 BGM** | **8 首**（`clean_minimal` / `groove_tech` / `business_pulse` / `warm_story` / `cinematic_epic` / `indie_vibe` / `phonk_showreel` / `nudisco_ui`） | **Archive.org · Kevin MacLeod (incompetech.com)**，**CC-BY 3.0** 免费商用器乐曲库 | 完整来源直链登记在 [manifest.json](assets/audio/custom/manifest.json)；执行 `python scripts/fetch_bgm.py`（及 `--verify-only` 声学核验）一键拉取至 `assets/audio/custom/`，渲染自动输出 `output/credits.txt` |

---

## 主要特效组件全景（64 套内置原语 + 轻量插件系统）

全部 **64 套**组件（实时总数以 `make_video.py catalog --count` 为准）内置在共享舞台（[templates/stage.html](templates/stage.html) + [templates/koubo_3d.js](templates/koubo_3d.js) + [templates/motion_grammar.js](templates/motion_grammar.js)）中（运行 `make_video.py catalog --verbose` 可在终端实时查看），支持 **10 套双极性设计主题令牌**（`src/koubo/themes.py`）自动换肤。

### S. 现代 SaaS 极简组件（6 套）

| 组件 ID | 名称 | 适用语义与典型镜头 |
| --- | --- | --- |
| `saas_hero_metric` | 白紫 SaaS 极致留白巨物数字宣言页 | 开场钩子、巨型数据爆发（如 `24H`、`10×`）、品牌宣言 |
| `saas_compare_flow` | 白紫 SaaS 左右范式演进对比流转卡 | 旧方式 vs 新工具、痛点破局、前后代际升级对比 |
| `saas_receipt_verdict` | 白紫 SaaS 实测清单一览小票与巨字定论 | 多项实测结果汇总、ROI 算账、重磅一句话定论 |
| `saas_sidebar_showcase` | 暗场侧边高对比互动目录与实拍双卡展陈 | 多平台能力切换、双案例/实拍图并列展陈 |
| `saas_curve_flow` | 纯白贝塞尔曲线悬浮节点自动化工作流 | 3–4 步自动化链路、Agent 执行流程原理拆解 |
| `saas_window_stage` | 左文巨字 + 右侧高定 macOS 实时执行窗口 | 软件/插件/网页工具实机展示、实时运行日志窗口 |

### A. 人物伴讲与开场 / 章节仪式（5 套）

| 组件 ID | 名称 | 适用场景 |
| --- | --- | --- |
| `person_callout` | 真人立卡大字呼出 | 钩子提问、行动号召 CTA、金句伴讲 |
| `floating_wing_badges` | 真人伴讲侧翼毛玻璃胶囊群 | 真人立卡旁 2–3 条核心卖点伴讲浮出 |
| `chapter_bumper` | 全屏撞色章节扉页 | 板块转场、章节大标题分隔 |
| `kinetic_hero` | 暗场高冲击动态宣言海报 | 核心主张、重磅观点总结 |
| `kinetic_typo_stomp` | 节拍重音巨字弹簧砸屏 | 强节奏痛点强调、爆款三拍重音砸屏 |

### B. 3D 空间与粒子 / 光束 / 纸面物理（10 套）

| 组件 ID | 名称 | 适用场景 |
| --- | --- | --- |
| `orbit_3d_ring` | 3D 环形轨道实景卡片旋转 | 多案例 / 多平台截图环绕展陈与减速定焦 |
| `scroll_converge` | 多路信息流向心汇聚核心 | 多源信息、多渠道任务汇聚到统一中枢 |
| `stage_wall_3d` | 3D 纵深多屏曲面展陈墙 | 产品矩阵、多页面画廊展示 |
| `particle_converge` | 星云粒子聚合成巨型数字 | 大规模数据量级、里程碑数字揭晓 |
| `deck_shuffle_3d` | 3D 扑克扇形展开与王牌翻转 | 多方案对比与亮出王牌底牌 |
| `beam_hub_matrix` | 中枢全息光束连接矩阵 | 系统架构、生态集成与多端联动 |
| `paper_balance_scale` | 纸面透视阻尼天平摇摆对比 | 投入产出权衡、方案利弊对比 |
| `sticker_relay_handoff` | 鲜色贴纸抛物线接力传递 | 多角色接力协作、任务流转 |
| `masonry_media_collage` | 多素材瀑布流立体拼贴快切墙 | 多图证据墙、密集战绩展示 |
| `spotlight_x_ray` | 暗场聚光灯探照寻踪揭秘 | 底层真相揭秘、隐藏细节探照 |

### C. 拟真软件界面、终端、手机与文档实操（8 套）

| 组件 ID | 名称 | 适用场景 |
| --- | --- | --- |
| `browser_agent` | 外置浏览器光标自动接管看板 | 模拟 AI 操控网页与自动点击 |
| `social_feed_sim` | 社媒图文帖与评论私信秒回模拟 | 抖音/小红书运营、自动回复场景 |
| `radar_to_sheet` | 雷达扫描采集并自动入库填表 | 数据采集、自动整理入表流程 |
| `console_hud_telemetry` | 深色科技仪器台示波遥测面板 | 硬件/性能监控/硬核技术参数 |
| `terminal_code_matrix` | 黑客终端实时敲代码与执行通过 | CLI 脚本、代码开发与自动部署 |
| `highlighter_doc_extract` | 拟真报告荧光笔横扫划重点提取 | 政策文件、论文、白皮书重点摘录 |
| `phone_mockup_reels` | 立体微倾手机壳短视频交互框 | 移动端 App / 短视频实操演示 |
| `danmaku_barrage_storm` | 高密度痛点弹幕风暴与破屏反转 | 群众吐槽、高频痛点密集呈现 |

### D. 破立反转、警示盖章与前后对比（6 套）

| 组件 ID | 名称 | 适用场景 |
| --- | --- | --- |
| `myth_buster` | 破立三段式红线划除与霓虹定论 | 打破常见误区、观点强反转 |
| `speed_race` | 人工慢速与 AI 极速双轨进度碾压 | 效率提速对比、耗时碾压 |
| `before_after_wipe` | 前后状态发光分割线动态横扫 | 优化前后对比、改造效果展示 |
| `glitch_cyber_alert` | 赛博色差故障抖动红灯风险警报 | 避坑警示、系统报错/风险提醒 |
| `stamp_verdict_seal` | 重磅结论巨型印章砸屏盖章定性 | 最终定性结论、强力背书盖章 |
| `compare` | 旧模式与新模式双栏对决卡 | 经典双栏结构对比 |

### E. 数据推演、图表增长与结构模型（8 套）

| 组件 ID | 名称 | 适用场景 |
| --- | --- | --- |
| `counter_equation` | 巨型数字滚动跳字与公式拆解 | 成本公式、ROI 算账与跳字推演 |
| `funnel_conversion` | 多层流光转化漏斗与留存跳字 | 获客转化漏斗、增长模型 |
| `radar_pentagon_chart` | 五维能力雷达多边形弹性撑开 | 多维度评测、能力画像 |
| `bar_race_leaderboard` | 动态条形图变速超车排位榜 | 榜单排位、指标超车增长 |
| `timeline_evolution` | 流光轨道时间轴里程碑演进 | 发展历程、路线图与阶段演进 |
| `mindmap_burst` | 中心核脉冲放射思维导图生长 | 知识框架、方法论分类拆解 |
| `pipeline` | 多节点流光串联自动化流水线 | 工程流水线、SOP 步骤展示 |
| `metrics` | 三联核心量化指标仪表矩阵 | 三核心 KPI 卡片速览 |

### F. 画报排版、高定电影叙事与金句卡片（8 套）

| 组件 ID | 名称 | 适用场景 |
| --- | --- | --- |
| `editorial_stat_sheet` | 白金研报巨物数字算账与弥散实证卡 | 深度商业/科普研报风格数据页 |
| `cinema_stage_chart` | 实拍透底烟熏磨砂黑金数据柱与倍增弧线 | 实拍视频底纹叠半透明黑金图表 |
| `atelier_title_plate` | 曜石微雕饰线电影扉页与破立金句镜 | 电影级极简章节扉页与金句 |
| `magazine_editorial_split` | 杂志画报刊头分屏与视窗裁切 | 人物/城市/品牌画报叙事分屏 |
| `split_showcase` | 多标签规则风控切换陈列柜 | 规则清单、风控策略分项展示 |
| `bullets` | 序号高亮逐行生长清单卡 | 3–4 条要点总结与收尾清单 |
| `quote` | 高对比核心金句沉淀卡 | 人物语录、核心洞察定格 |
| `title_card` | 极简主题聚焦标牌 | 干净主题过渡卡 |

### G. 五轴可组合动效语法原语（7 套 · `templates/motion_grammar.js`）

| 组件 ID | 名称 | 适用场景 |
| --- | --- | --- |
| `kinetic_stamp_pop` | 语素分组盖章弹簧排字 | 0–3s 反常识钩子、金句砸屏（可选滚停计数器与活背景条） |
| `card_stack_3d` | 3D 轴测立体叠层与磨砂顶板 | 架构分层、管线拆解、联动右侧图例胶囊 |
| `card_flip_reveal` | 真 3D 双面翻牌反转揭示 | 误区文字翻为背面实拍/视频/组件 + 破框角标 + 放大接管 |
| `framed_media_callout` | 自适应画框媒体 + 前景/外部排版 | 配合 `media_sandwich` 与 `stage_fg`，实现框内胶囊与框外四级排版 |
| `parallax_wall_hero` | 斜向双向视差卡片墙与 KPI 卡 | 体量冲击开场、标题左让 + 微倾折线数据卡 |
| `timeline_graph_flow` | 动态时间线 / 节点树 / 流向与路径对比 | 历史刻度图谱、关系网渐进抽线、迂回 vs 最短路径对比 |
| `asymmetric_focus_morph` | 双卡不对称焦点形变舞台 | 双方案/双模型同屏无硬切 `63% ↔ 26%` 焦点切换 |

### H. 真 WebGL 3D & Shader 原语（6 套 · `templates/koubo_3d.js`）

| 组件 ID | 名称 | 适用场景 |
| --- | --- | --- |
| `ar_spatial_orbit_3d` | AR 空间 3D 环绕轨道 | 人物景深夹心与多节点 3D 空间环绕 |
| `vision_curved_terminal_3d` | 空间曲面 3D 终端看板 | 代码/日志/系统状态空间投影 |
| `shader_tyndall_reveal` | 丁达尔光束着色器揭晓 | 重磅概念开场与光影质感呈现 |
| `bento_glass_stack_3d` | 3D 磨砂玻璃 Bento 叠层 | 多指标/多模块空间玻璃矩阵 |
| `prism_metric_monolith_3d` | 3D 棱柱巨物指标方碑 | 标志性数字里程碑三维雕塑 |
| `spatial_carousel_deck_3d` | 3D 空间弧形卡片轮播 | 案例/作品集空间翻阅展陈 |

### 轻量级项目插件扩展（替代复制超万行 `stage.html`）

需要定制单条视频专属视觉镜头时，只需在项目目录下新建几十行的 `custom_stage.js`（与可选 `custom_stage.css`），引擎渲染时自动注入共享舞台：

```javascript
// projects/<name>/custom_stage.js
window.KouboStage.registerRenderer("my_custom_hook", function (scene, t) {
  const { pr, easeOutQuint } = window.KouboStage.helpers;
  const p = easeOutQuint(pr(t, scene.start, scene.start + 0.45));
  const el = document.createElement("div");
  el.className = "my-hook-card";
  el.style.opacity = p.toFixed(3);
  el.textContent = (scene.data && scene.data.title) || "专属定制组件";
  return el;
});
```

---

## 快速安装

### 前置依赖
- Python **3.10+**
- **FFmpeg / FFprobe**（Windows：`winget install Gyan.FFmpeg`；macOS：`brew install ffmpeg`；Linux：`sudo apt install ffmpeg`）

### 一键初始化

```powershell
# Windows (PowerShell)
git clone https://github.com/youge12388-create/Auto-AiVidio.git
cd Auto-AiVidio
powershell -ExecutionPolicy Bypass -File .\setup.ps1

# 可选：一键拉取 8 首 CC-BY 3.0 真实多段编曲 BGM（39 槽真实 CC0/Mixkit Foley 音效与人脸模型已随仓自带）
.venv\Scripts\python.exe scripts\fetch_bgm.py
```

```bash
# macOS / Linux
git clone https://github.com/youge12388-create/Auto-AiVidio.git
cd Auto-AiVidio
bash ./setup.sh
.venv/bin/python scripts/fetch_bgm.py
```

可选配置免费无版权素材库 Key（不配置也可直接使用自有素材 + 本地池 + 免 Key Wikimedia / Openverse / NASA / Archive）：
```bash
cp .env.example .env
# 按需填入 PEXELS_API_KEY / PIXABAY_API_KEY
```

---

## 两种使用方式

### 方式一：作为交互式 Agent Skill 使用（推荐）

本仓库内置标准跨 Agent Skill：[skills/auto-aividio/SKILL.md](skills/auto-aividio/SKILL.md)，兼容 **Antigravity、Claude Code、Codex、Cursor**：

1. **交互式偏好确认**：丢入一条原始口播视频路径后，Agent 会先弹出轻量选项卡片与你确认 **画幅（默认 16:9 横屏 / 按需 9:16 竖屏）**、**美学风格**、**节奏档位** 与 **露脸策略**，确认后走完 8 步闭环出片；
2. **全局安装（跨项目随时触发）**：
   - 将 `skills/auto-aividio/` 复制到 `~/.agents/skills/auto-aividio/`（或 `~/.claude/skills/` / `~/.gemini/config/skills/`），并设置环境变量 `AUTO_AIVIDIO_HOME=<本仓库绝对路径>`；
   - 或使用 CLI 安装：`npx skills add youge12388-create/Auto-AiVidio`。

### 方式二：作为独立 CLI 引擎直接运行

将原始口播视频放到 `projects/my_video/input.mp4`，按以下流水线运行：

```powershell
# 0. 查看全量 64 套特效（`catalog --count`）、39 槽实录 Foley 音效、渠道与共享池库存
.venv\Scripts\python.exe make_video.py catalog --verbose

# 1. 预处理（方式 A：剪映粗剪 + SRT 直通，保留人情味气口与零错字；方式 B：原始毛坯热词 ASR）
.venv\Scripts\python.exe make_video.py prep projects/my_video --srt "D:\path\to\cut.srt"
# 或未粗剪毛坯素材：
.venv\Scripts\python.exe make_video.py prep projects/my_video --noise-db=-32dB --hotwords "品牌词,术语"
.venv\Scripts\python.exe make_video.py roughcut projects/my_video
.venv\Scripts\python.exe make_video.py roughcut projects/my_video --apply

# 2. Gate A：3-5 秒生成真实内容风格预演图（支持 --ref 拖入对标视频/截图反推配色）
.venv\Scripts\python.exe make_video.py lookdev projects/my_video --ref "D:\path\to\reference.mp4"

# 3. Gate B：词锚点剪辑决策 + 自有优先内容匹配 + 导出逐镜可读分镜确认表
.venv\Scripts\python.exe make_video.py editplan guide --style xiaolin --sentence 数据,转折,对比
# 可选（精剪或录前规划）：estimate / resolve / check
# .venv\Scripts\python.exe make_video.py editplan resolve projects/my_video --plan projects/my_video/edit_plan.json
.venv\Scripts\python.exe make_video.py match projects/my_video --own-dir "<自有素材目录>" --pacing curated
.venv\Scripts\python.exe make_video.py sfx autofill projects/my_video --license cc0
.venv\Scripts\python.exe make_video.py plan projects/my_video --pacing curated --aesthetic saas_violet

# 4. 编写 storyboard.json（及可选轻量 custom_stage.js/css）后校验 SHA-256 防复用与头部节奏对标
.venv\Scripts\python.exe make_video.py ledger projects/my_video --strict
.venv\Scripts\python.exe make_video.py editplan check projects/my_video --style xiaolin

# 5. Gate C：渲染前 QA 预检 + 一屏审片接触表 + 可选本地浏览器可视化微调工作台
.venv\Scripts\python.exe make_video.py verify projects/my_video --mode plan --strict
.venv\Scripts\python.exe make_video.py sheet projects/my_video
.venv\Scripts\python.exe make_video.py studio projects/my_video

# 6. 最终导出：成片 MP4 + 三路独立音轨 (output/stems/) + 剪映独立多轨草稿 + 8 维全量 QA 验收
.venv\Scripts\python.exe make_video.py render projects/my_video --with-draft --draft-name my_video_draft --verify
```

---

## 仓库目录结构

```text
Auto-AiVidio/
├── skills/
│   ├── auto-aividio/SKILL.md      # 标准跨 Agent Skill（前置双闸口交互与双引擎 SOP）
│   ├── editing-craft/             # 融合 skJack/kelip-edit 的口播剪辑决策与手法运用大师 Skill（含 27 类语义/9 族手法映射与量化基准）
│   └── sound/SKILL.md             # 融合 vibe-motion/sound 的多源动效音效选材与质检 Skill
├── make_video.py                  # 统一命令行入口（17 个子命令，含 editplan 剪辑决策与 sfx 多源音效子命令组）
├── AGENTS.md                      # 混合制生产铁律与前置三闸口闭环 SOP
├── scripts/
│   ├── fetch_bgm.py               # 一键拉取并校验 8 首 CC-BY 3.0 真实多段编曲 BGM
│   └── gen_theme_tokens.py        # 从 themes.py 同步生成 stage.html 与 vibe_kit.js 主题令牌块
├── docs/
│   ├── motion-grammar.md          # 五轴可组合动效语法、物理缓动与 6 大品类参考配方库
│   ├── aesthetic-bible.md         # 高定视频审美圣经（10 套双极性主题与自适应画框红线）
│   └── director-playbook.md       # 导演编排法则、留存工程与核心原语路由
├── templates/
│   ├── stage.html                 # 共享高定动态舞台（64 套原语入口 + stage_fg 通道 + 10 主题令牌 + 转场引擎）
│   ├── motion_grammar.js          # 7 套五轴可组合高定原语（零硬编码色）
│   ├── koubo_3d.js                # 6 套 WebGL 3D & Shader 原语
│   ├── studio.html                # 本地浏览器可视化微调工作台 UI
│   └── showcase_3d.html           # 高定主题与 3D 原语交互式预览画廊
├── assets/
│   ├── models/                    # 232KB OpenCV YuNet 人脸定位 ONNX 模型
│   ├── audio/sfx_sources.json     # Sound Skill 多源音效库优先级（Kenney/Freesound/Mixkit/Pixabay）与选材规则
│   ├── audio/custom/              # 39/39 全槽位真实商用 Foley WAV + 8 首真实 BGM WAV + 清单台账
│   └── broll_library/             # 本地共享免版权空镜素材池规范
├── src/koubo/
│   ├── themes.py                  # 10 套双极性设计主题令牌真源（WCAG 对比度校验）
│   ├── face.py                    # OpenCV YuNet（及 YCrCb 兜底）多帧自动人脸构图定位
│   ├── asr.py                     # 剪映/人工 SRT 零耗时直通导入 + 热词降噪本地转写
│   ├── roughcut.py                # 基于词级时间戳的文本级口播粗剪与无损字幕重算
│   ├── lookdev.py                 # 前置真实内容风格定调预演图（支持 10 主题与 --themes）+ 对标抽色
│   ├── editorial.py               # 融合 skJack/kelip-edit 的录前估时、词锚点解析、停顿纠偏、接缝核查与头部节奏对标引擎
│   ├── planner.py                 # 逐镜可读分镜确认表 storyboard_plan.md/json 生成器（支持挂词/why/no_edit 呈现）
│   ├── studio.py                  # 本地 127.0.0.1 可视化微调工作台服务端（Range 视频流 + 在线保存 + 一键导出）
│   ├── matcher.py                 # 自有素材优先拆解与 64 套特效 / 39 槽音效排期推荐
│   ├── sfx.py                     # 融合 vibe-motion/sound 的多源动效音效检索、峰值/频谱质检与标准化安装
│   ├── audio.py / audio_qa.py     # STFT Wiener 降噪、EBU R128 分级母带、8 首 BGM 前瞻闪避、39 槽峰值对齐微音效与 12 项配方、音频 QA
│   ├── media.py / framecache.py   # 分辨率感知自适应画框（≤1.25×）、6 套令牌画框、PIL 亚像素推镜与舞台视频抽帧缓存
│   ├── stock.py / receipts.py     # 多渠道高分无版权视频/图检索（≥960px 门槛）与 Playwright 2× DPI 网页实拍
│   ├── ledger.py                  # SHA-256 防复用台账、assets/own 扫描与 visual_reviews 汇总
│   ├── graphics.py / compose.py   # 插件注入、`stage_bg/stage_fg` 双通道前景排版、横竖屏合成与 Punch Zoom
│   ├── jianying.py                # 剪映专业版独立多轨草稿导出
│   └── qa.py                      # 全维自动化 QA 门禁（含分辨率放大/多样性/明暗翻转/音频）与多主题接触表
└── tests/                         # 全链路自动化单元测试套件（94 项）
```

---

## 运行测试

```powershell
.venv\Scripts\python.exe -m unittest discover -s tests -v
```

---

## 开源参考与致谢

- [louisedesadeleer/b-roll-finder](https://github.com/louisedesadeleer/b-roll-finder)
- [ArtCog/chatmonteur](https://github.com/ArtCog/chatmonteur)（MIT）
- [iart-ai/b-roll-skills](https://github.com/iart-ai/b-roll-skills)
- [nateherkai/herk-edit-kit](https://github.com/nateherkai/herk-edit-kit)
- [skJack/kelip-edit](https://github.com/skJack/kelip-edit)（MIT · 613 分钟头部口播剪辑量化统计、词锚点时机、27 类句子语义与 9 族手法分类体系）
- [vibe-motion/sound](https://github.com/vibe-motion/sound)（浙大猫学长 · Sound Skill 动效音效检索与人类反馈选材方法论）
- [Kenney.nl](https://kenney.nl/)（CC0 1.0 真实物理/界面 Foley 音效包）
- [Kevin MacLeod / incompetech.com](https://incompetech.com/)（CC-BY 3.0 情绪背景音乐）
- [OpenCV Zoo · YuNet](https://github.com/opencv/opencv_zoo)（MIT 人脸检测模型）

## License

[MIT License](LICENSE)
