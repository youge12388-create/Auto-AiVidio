# auto-viedio（koubo）AI 口播混合制定制生产规范

本仓库不是“单一模板文字填充器”，也不是“纯 HTML/CSS 代码 PPT 工厂”。每接入一条新口播视频，必须采用**「真人出镜（含自动人脸定位与微推镜）+ 自有实录/原片视频/网页证据/亚像素摄影 B-roll 轨 + 轻量插件化透明叠层动态信息图」三层混合制**，按自有优先与 4 类语义路由配齐真实素材、登记审片防复用台账，并通过长/短片 8 维硬性自动 QA 门禁与接触表目视审片后方可交付。

## 1. 铁律：严禁纯代码刷屏、复制万行模板与特效大杂烩

1. **先用自有素材与真实画面，再用代码解释抽象概念**：
   - **自有素材优先原则（`match` 默认策略）**：用户提供了自己的实机录屏/实拍素材时，优先导入 `assets/own/` 并通过 `frame: "saas_window"` + `crop_pct` 精致封装呈现；`match` 默认关闭外网泛化空镜与百科截图，**严禁为了凑比例硬塞无关的敲键盘/城市车流/机械臂等空镜**。
   - **实体与实景（Entity）**：确需外部补充具体产品、品牌、城市、场景时 → `assets/broll_library/` 本地池 → Pexels/Pixabay → 免 Key Wikimedia/NASA/Archive 视频 → 可选 `yt-dlp`，真视频优先于静图。
   - **真实证据（Receipts）**：仅在确有必要佐证的少量场景用 `make_video.py capture`（Playwright `2× DPI`）实拍并精准裁切；全片网页截图建议 **≤ 22%**（硬上限 **35%**）。
   - **抽象概念（Concept）**：流程机制、对比逻辑、结构模型、大数字推演 → 优先组合 `templates/stage.html` 内置的 **51 套**高定原语；如需专属镜头，仅在项目目录新建几十行的 `custom_stage.js`（调用 `window.KouboStage.registerRenderer`）与可选 `custom_stage.css`，**严禁整份拷贝近万行的 `templates/stage.html`**。
2. **三层混合制目标配比与长/短片双梯度门禁（无 60 秒豁免）**：
   - 推荐画面构成：**真人出镜 20%–30% + 实拍视频/摄影与网页证据 40%–50% + 代码动态信息图 20%–30%**。
   - 长片（≥ 60s）纯代码硬上限 **≤ 55%**、真视频 B-roll 目标 **≥ 15%**；短片（20–59s）纯代码硬上限 **≤ 60%**（建议 ≤ 55%）、真视频 B-roll 建议 **≥ 12%**；非纯混剪片（未设 `meta.no_presenter: true`）严防全片 0% 真人露脸。
   - **短片视觉语言克制**：30–59s 短片建议收束在 **4–6 套同母版核心组件**，允许非相邻幕温和复用，拒绝为了凑种类在 40 秒内塞入 10+ 种割裂特效。
   - **默认一律 16:9 横屏（1920×1080）**：即使原片为竖屏拍摄，也默认采用 16:9 横屏高定构图（左侧人像立卡/主讲舱 + 右侧大信息图与实机录屏）；仅当用户明确要求竖屏时才启用 `meta.aspect: "9:16"`（1080×1920）。
3. **静图亚像素推镜 & 审片防复用台账（`footage-ledger.json`）**：
   - 静态配图严禁使用易抖动的 FFmpeg `zoompan`，一律走 `media.py` 的 **PIL 浮点 box 亚像素推镜**（默认 `1.5%/s`，硬上限 `2.0%/s`），严禁在 `media_type` 中冒充 `"video"`。
   - 在 `storyboard.meta.visual_reviews` 逐条登记 1–5 分审片评分与备注，`ledger.py` 自动读取并覆盖扫描 `assets/own/`，按 SHA-256 **硬性禁止同片重复复用同一图片或重叠视频区间**。
4. **高定白紫 SaaS 审美母版 + 自适应降噪人声 + 真实 BGM + 真实 CC0 Foley 微音效**：
   - 遵循 `docs/aesthetic-bible.md`：默认 **`saas_violet`**（纯白 `#FFFFFF` & 深炭暗底 `#111218` + 唯一电光紫 `#7C4DFF` / 亮紫 `#C4B5FD`），另支持 `editorial_mono`、`wallstreet_gold`、`cinema_atelier`、`cyber_prism`。
   - 人声采用“先降噪、后轻压”的自适应 STFT Wiener 降噪 + `-15.5 dBFS` 广播校准，混音总线 True Peak 锁定 `-1.1 dBFS` 安全余量杜绝 AAC 削波。
   - 5 套情绪 BGM（`assets/audio/custom/` 真实无版权器乐曲库 + Vocal Pocket EQ + 人声闪避）+ **36 类**微音效（其中 `assets/audio/custom/` 已接入 **23 类真实 CC0 Foley 物理/界面实录**，附 `sfx_manifest.json` 完整版权清单）。

## 2. 标准投喂-生产-自检验收闭环（SOP）

0. **制作前轻量交互确认（先对齐再开剪）**：先探测原片分辨率/时长与自有素材；若用户未提前指定偏好，集中发出一组轻量多选确认 **画幅比例（默认推荐 16:9 横屏 1920×1080，按需 9:16 竖屏）**、**美学风格（`saas_violet` / `editorial_mono` / `wallstreet_gold` / `cinema_atelier` / `cyber_prism`）**、**节奏档位（`curated` / `rich` / `ultra`）** 与 **真人出镜策略**，避免擅自猜错方向返工。
1. **预处理、热词 ASR 与自动人脸定位**：拷贝至 `projects/<name>/input.mp4`，运行：
   ```powershell
   .venv\Scripts\python.exe make_video.py prep projects/<name> [--noise-db=-32dB] [--hotwords "品牌词,术语"]
   ```
   自动生成 `cut.mp4`、`subtitles.json`、`frame_mid.jpg` 与多帧 YuNet 自动定位的 `face_detect.json`（分镜缺省 `meta.face` 时自动继承）。
2. **（按需）文本级口播粗剪**：若原片含口癖（“呃/那个”）、卡壳 NG 重录句或超长停顿：
   ```powershell
   .venv\Scripts\python.exe make_video.py roughcut projects/<name>
   .venv\Scripts\python.exe make_video.py roughcut projects/<name> --apply   # 自动备份 cut_raw.mp4 并无损重算字幕，支持 --restore 回滚
   ```
3. **逐字稿精校与自有优先素材匹配**：修正 `subtitle_overrides`，优先用自有素材运行 `match`（确需外网补料或网页证据时再加 `--external-stock` / `--with-receipts` 或精准调 `stock` / `capture`）：
   ```powershell
   .venv\Scripts\python.exe make_video.py match projects/<name> --own-dir "<自有素材目录>" --pacing rich
   ```
   审阅全部候选素材并在 `meta.visual_reviews` 登记评分。
4. **10 行导演简案确认门禁（`director_brief.md`）**：写全量 `storyboard.json` 前，先落盘 10 行左右简案明确画幅（16:9/9:16）、母版、节奏、是否露脸与每段核心画面；涉及新风格或业务取舍时先与用户确认再推进。
5. **分镜编排、轻量插件扩展与台账校验**：调度 `templates/stage.html` 内置 **51 套**原语（`make_video.py catalog --verbose`）；如需专属组件，仅编写轻量 `projects/<name>/custom_stage.js` + `custom_stage.css`。随后运行：
   ```powershell
   .venv\Scripts\python.exe make_video.py ledger projects/<name> --strict
   ```
6. **Gate 1 渲染前预检与一屏审片**：
   ```powershell
   .venv\Scripts\python.exe make_video.py verify projects/<name> --mode plan --strict
   .venv\Scripts\python.exe make_video.py sheet projects/<name>
   ```
   亲自查看 `output/contact_sheet.jpg` 与重点静帧，确认无遮挡、无溢出、图文与口播同步后再渲染。
7. **Gate 2 完整渲染 + 剪映独立多轨草稿 + 8 维全量验收**：
   ```powershell
   .venv\Scripts\python.exe make_video.py render projects/<name> --with-draft --draft-name "<草稿名>" --verify
   ```
   验收门禁：`output/qa_report.json` 必须达到 `status == "pass"`（0 阻断且综合得分 ≥ 85/100），交付 `final.mp4`、`stage_clean.mp4`、剪映草稿、`footage-ledger.json` 与 `contact_sheet.html`。

## 3. 核心模块职责

- `src/koubo/face.py`：基于 OpenCV YuNet（及无模型 YCrCb 兜底）的多帧主讲人人脸构图自动定位（`face_detect.json`）。
- `src/koubo/asr.py`：支持 `--hotwords` / `hotwords.txt` 领域热词注入与轻量前置滤波降噪的本地 `faster-whisper` 词级转写。
- `src/koubo/roughcut.py`：基于词级时间戳识别口癖、NG 重录句与超长气口的文本级口播粗剪，无损重算字幕时间轴并自动备份 `cut_raw.mp4`。
- `src/koubo/media.py`：原生 `media_clips`（16:9 横屏 & 9:16 竖屏自适应）、静音高光切片、PIL 亚像素推镜与 `saas_window` 封装。
- `src/koubo/matcher.py`：自有素材优先拆解与 51 套特效 / 36 类音效智能排期推荐（`content_match_plan.json`）。
- `src/koubo/stock.py` / `src/koubo/receipts.py`：本地素材池与多源免费素材检索、Playwright 2× DPI 网页实拍取证。
- `src/koubo/ledger.py`：`footage-ledger.json` SHA-256 防复用、自有素材扫描与 `meta.visual_reviews` 审片评分台账。
- `src/koubo/audio.py`：自适应 STFT Wiener 先降噪后轻压人声母带、5 套真实 BGM（Vocal Pocket EQ + 动态闪避）、36 类微音效（含 23 类真实 CC0 Foley 覆盖）与 True Peak 防削波限幅。
- `src/koubo/graphics.py` / `compose.py` / `jianying.py`：共享 `stage.html` + 项目轻量 `custom_stage.js/css` 插件注入、透明叠层、横竖屏双画幅合成、Punch Zoom 与剪映独立多轨草稿导出。
- `src/koubo/qa.py`：长/短片双梯度 8 维自动化质量门禁（含短片防特效碎片化、动态分辨率校验）与审片接触表。

## 4. 本地模板库与知识库（`vendor/`，已加入 `.gitignore`）

制作新视频前，先检索内置 **51 套**高定原语（`templates/stage.html`）与本地参考库，再按需用轻量 `custom_stage.js/css` 扩展：
- **阿杜动效模板库与 Kinetic Tech 参考**：`vendor/adu-motion-video/` 与 `vendor/motiontemplates-385712/`。
- **人类视频创作知识库**：`vendor/human-video-knowledge/`（按需检索 `COLLECTION.json` 与 `upstream/`，禁止整库塞进上下文）。
