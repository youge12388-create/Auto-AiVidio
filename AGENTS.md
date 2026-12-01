# auto-viedio（koubo）AI 口播混合制定制生产规范

本仓库不是“单一模板文字填充器”，也不是“纯 HTML/CSS 代码 PPT 工厂”。每接入一条新口播视频，必须采用**「真人出镜（含微推镜）+ 原生实拍视频/网页证据/亚像素摄影 B-roll 轨 + 透明叠层动态信息图」三层混合制**，按 4 类语义路由先配齐真实素材、登记防复用台账，再以代码动效补充抽象概念，并通过 8 维硬性自动 QA 门禁与接触表目视审片后方可交付。

## 1. 铁律：严禁纯代码刷屏与跨视频同质化套壳

1. **先按 4 类语义路由找真实素材，再用代码解释抽象概念**：
   通读全片逐字稿后，逐句按以下 4 类路由筹备画面：
   - **实体与实景（Entity）**：提到具体产品、品牌、城市、场景 → 优先用真视频空镜（`assets/broll_library/` 本地素材池 → Pexels/Pixabay → 免 Key Wikimedia 视频 → 可选 `yt-dlp`），其次用高清摄影图；**能找到真实画面就绝不用代码文字卡代替，真视频优先于静图**。
   - **真实证据（Receipts）**：提到新闻、数据、评论、定价、软件界面 → 用 `make_video.py capture`（Playwright `device_scale_factor=2`）实拍真实网页或元素裁切；真实截图可信度远高于伪造金句卡，但全片网页截图不得超过 **60%**。
   - **抽象概念（Concept）**：流程机制、对比逻辑、结构模型、大数字推演 → 使用项目专属 `projects/<name>/stage.html` 的代码动效（可叠加在 `bg_dim` 暗化动态视频底纹之上，拒绝纯白底堆字）。
   - **定制/无实拍场景（AI 生成）**：真实拍不到的隐喻或前后对比 → 仅在确无实拍时使用 AI 定制图，需逐张检查无水印、无乱码文字，严禁冒充真实新闻照片。
2. **三层混合制目标配比与原生 `media_clips` 轨**：
   - 推荐画面构成：**真人出镜 20%–30% + 实拍视频/摄影与网页证据 40%–50% + 代码动态信息图 20%–30%**。
   - `storyboard.json` 必须通过原生 `media_clips` 编排真实视频与图片融合：
     - `full`：全屏静音高光空镜（切最精彩的 2–4 秒，砍掉前摇收尾，绝不定格静止尾帧）；
     - `overlay`：避人脸侧翼悬浮（宽度 40%–55%，同片固定单侧不左右乱跳，带轻量渐入渐出，持续 3–6 秒，主讲人不消失）；
     - `right_panel`：配合左侧 9:16 竖屏带手势主讲舱（`person.mode="panel"`）的右侧实拍画中画；
     - `bg_dim`：暗化动态视频底纹（`graphics.py` 自动输出透明叠层让 HTML 信息图飘在真实视频上）。
   - 静态配图严禁使用易抖动的 FFmpeg `zoompan`，一律走 `media.py` 的 **PIL 浮点 box 亚像素推镜**（默认 `1.5%/s`，硬上限 `2.0%/s`，只推不拉）。
   - 静态图加推镜属于摄影图层，**严禁在 `media_type` 中冒充真视频 `"video"`**。
3. **防复用台账与视觉审片打分（`footage-ledger.json`）**：
   - 按“来源”批量拉取并缓存在 `assets/raw/`，外部渠道失败 1 次立刻切源、连续失败 2 次快速跳过不死磕。
   - 候选素材必须逐张/逐段目视审片打 1–5 分；通过 `footage-ledger.json`（SHA-256 校验）**硬性禁止同一条视频里重复复用同一张图片或同一段重叠视频区间**。
4. **机位自然呼吸 + 真人微推镜（Punch Zoom）+ 视觉提前入画**：
   - 遵循 `docs/director-playbook.md`，交替使用 `full`（`layout:"card"`）、`panel`、`hidden` 与 `pip`；纯口播强调句可在 `person` 关键帧加 `zoom: 1.12~1.15`（瞬切切景别）打破单调，无需硬塞文字卡片。
   - 切入关键 B-roll 或证据图时可通过 `lead_sec: 0.2`（约提前 6 帧）建立画面结构，让关键事实踩在原话落音上。
5. **专属动态舞台 + 自适应降噪人声 + 多情绪 BGM + 17 类拟真克制 SFX**：
   - 每条新视频须在 `projects/<name>/stage.html` 编写匹配本片题材的专属视觉体系与场景化图解组件。
   - 人声母带遵循“先降噪、后轻压”顺序（自适应 STFT Wiener 稳态降噪 + 温和去浊/去齿音 + 轻压缩 + `-15.5 dBFS` 广播校准），严禁过度压缩抬高底噪。
   - 按视频情绪配置 `audio.bgm_segments`（5 套曲库交叉淡化 + Vocal Pocket EQ 人声挖槽），动效配音坚持**人声绝对主角、克制留白、材质多样化与情绪适配**（默认 `sfx_volume: 0.20~0.24`、实时人声闪避、17 类物理材质 + Round-Robin 微变体、温情段禁用电子弹出音）；实拍 B-roll 视频默认强制静音（`-an`），确保口播人声全程连贯。

## 2. 标准投喂-生产-自检验收闭环（SOP）

当用户丢入一条新视频时，按以下 6 步端到端执行：

1. **预处理与静音适配**：拷贝至 `projects/<name>/input.mp4`，探测音量后运行：
   ```powershell
   .venv\Scripts\python.exe make_video.py prep projects/<name> [--noise-db=-28dB]
   ```
   检查 `cut_report.json` 并目视查看 `frame_mid.jpg` 确认人脸 `(cx, cy, size)` 与手势构图。
2. **逐字稿精校与 4 类路由素材筹备**：
   - 通读 `subtitles.json`，在 `storyboard.json` 的 `subtitle_overrides` 修正全部错别字（单条 ≤ 15 汉字）。
   - 按 4 类语义路由拉取真实视频、实景图与网页证据：
     ```powershell
     .venv\Scripts\python.exe make_video.py stock projects/<name> --query "modern fitness gym" --kind video --count 3
     .venv\Scripts\python.exe make_video.py capture projects/<name> --url "https://example.com" --name official_page
     ```
   - 目视审阅全部候选图/视频抽帧并记录评分，确保无水印、无错乱、无版权问题。
3. **定制舞台与混合分镜编排**：
   编写 `projects/<name>/stage.html` 与 `projects/<name>/storyboard.json`（含 `media_clips`、`person` 机位与 Punch Zoom、`scenes`、多段情绪 BGM 与精准 `sfx_cues`），并运行台账自检：
   ```powershell
   .venv\Scripts\python.exe make_video.py ledger projects/<name> --strict
   ```
4. **渲染前自动预检与一屏审片（Gate 1）**：
   ```powershell
   .venv\Scripts\python.exe make_video.py verify projects/<name> --mode plan --strict
   .venv\Scripts\python.exe make_video.py sheet projects/<name>
   ```
   必须亲自查看 `output/contact_sheet.jpg` 与重点静帧，确认无遮挡、无文字溢出、四类画面构成健康后再进入渲染。
5. **完整渲染 + 剪映独立多轨草稿 + 全量自动验收（Gate 2）**：
   ```powershell
   .venv\Scripts\python.exe make_video.py render projects/<name> --with-draft --draft-name "<草稿名>" --verify
   ```
6. **验收交付门禁**：`output/qa_report.json` 必须达到 `status == "pass"`（0 阻断项且综合得分 ≥ 85/100），覆盖反同质化、SHA-256 零复用、纯代码占比 ≤ 55%（≥60s）、网页证据 ≤ 60%、静图推镜 ≤ 2%/s、真视频 B-roll 达标（≥15%，有视频源时硬阻断）、字幕零黑名单错字、广播级响度防削波、无崩坏帧及剪映独立 B-roll 轨路径完整；同时交付 `final.mp4`、`stage_clean.mp4`、剪映草稿、`footage-ledger.json` 与 `contact_sheet.html`。

## 3. 核心模块职责

- `src/koubo/media.py`：原生 `media_clips` 规范化、FFmpeg 静音高光切片缓存、PIL 浮点亚像素推镜与 4 态布局合成器（`full` / `overlay` / `right_panel` / `bg_dim`）。
- `src/koubo/stock.py`：本地素材池 `assets/broll_library/` 优先匹配、Pexels / Pixabay（`.env` Key）、免 Key Wikimedia 视频/图片与 Openverse、失败熔断与可选 `yt-dlp` 预留接口。
- `src/koubo/receipts.py`：Playwright 2× DPI 真实网页证据实拍、元素裁切与高亮框选。
- `src/koubo/ledger.py`：`footage-ledger.json` SHA-256 防复用与视觉审片评分台账。
- `src/koubo/audio.py`：先降噪后轻压的自适应 STFT Wiener 人声母带、5 套情绪 BGM 与多段交叉淡化、Vocal Pocket EQ 挖槽、17 类物理材质拟真微音效（含 Round-Robin 微变体与人声活跃动态避让，支持 `assets/audio/custom/` 真实 Foley 覆盖）。
- `src/koubo/graphics.py` / `compose.py` / `jianying.py`：项目专属 `stage.html` 优先加载、按需透明背景叠层、四层混合合成 + Punch Zoom 微推镜与剪映独立 B-roll 多轨草稿导出。
- `src/koubo/qa.py`：8 维自动化质量门禁（`qa_report.json`）与带四类画面占比仪表盘的审片接触表（`contact_sheet.jpg` / `contact_sheet.html`）。

## 4. 本地模板库与知识库（`vendor/`，已加入 `.gitignore`）

制作新视频前，**先检索本地现成模板库，再按需扩展定制**，禁止无视现有模板盲目重造简陋页面，也**严禁在用户未提供实拍素材时为了凑比例硬塞不相干的照片或空镜（不矫枉过正，一切服务内容表达）**：

- **内置通用模板库**：`templates/stage.html`（16 套开箱动效原语：`person_callout`、`kinetic_hero`、`chapter_bumper`、`myth_buster`、`browser_agent`、`social_feed_sim`、`speed_race`、`radar_to_sheet`、`split_showcase`、`counter_equation`、`pipeline`、`compare`、`metrics` 等）。
- **阿杜动效模板库**：`vendor/adu-motion-video/`（6 大类 11 种风格、13 套现成模板包 `packs/` + 机器目录 `references/template-catalog.json` + 本地可视化画廊 `examples/gallery/index.html`，底层同样采用 `window.renderAt(t)` + Playwright）。
- **人类视频创作知识库**：`vendor/human-video-knowledge/`（收录 3,567 份清单 / 449 个上游开源剪辑与动效项目资料，按需检索 `COLLECTION.json` 与 `upstream/` 作为节奏与分镜参考，禁止整库塞进上下文）。
