# auto-viedio（koubo）仓库规范

本仓库是 AI 口播**三层混合制**剪辑引擎（真人出镜 + 自有实录/真实视频/2× DPI 网页证据/亚像素静图 B-roll + 插件化透明叠层动态信息图），通过本地 Python + FFmpeg + Whisper + Playwright 生产成片、三路独立音轨与剪映专业版多轨草稿。

> 端到端剪片完整执行 SOP 见 `skills/auto-aividio/SKILL.md`（此处不重复展开）。

## 1. 不可妥协的质量红线

1. **三层混合制配比（无 60 秒豁免）**：
   - 推荐构成：真人出镜 20%–30% + 实拍/摄影/网页证据 40%–50% + 动态信息图 20%–30%；
   - 纯代码硬上限：长片（≥ 60s）**≤ 55%**、真视频 B-roll 目标 **≥ 15%**；短片（20–59s）**≤ 60%**（建议 ≤ 55%）、真视频 B-roll 建议 **≥ 12%**；非纯配音片严防 0% 真人露脸；
   - **自有素材优先**：用户提供实拍/录屏时优先导入 `assets/own/` 并用 `frame: "saas_window"` + `crop_pct` 封装；`match` 默认不乱拉无关外网空镜与百科截图；网页证据建议 **≤ 22%**（硬上限 **35%**）。
2. **默认 16:9 横屏 & 短片视觉克制**：
   - 默认 `1920×1080` 横屏（仅用户明确要求竖屏时设 `meta.aspect: "9:16"`）；
   - 默认美学母版 `saas_violet`（另支持 `editorial_mono` / `wallstreet_gold` / `cinema_atelier` / `cyber_prism`）；30–59s 短片聚焦 **4–6 套同母版核心组件**，允许非相邻复用，严禁特效大杂烩。
3. **共享舞台插件化，严禁复制万行模板**：
   - 全局 `templates/stage.html` 已内置 **51 套**原语；需定制镜头时仅在项目目录新建轻量 `custom_stage.js`（调用 `window.KouboStage.registerRenderer`）与可选 `custom_stage.css`。
4. **防复用、亚像素推镜与审片门禁**：
   - 静图一律走 PIL 浮点亚像素推镜（默认 `1.5%/s`，硬上限 `2.0%/s`），严禁冒充 `media_type: "video"`；
   - 必须在 `meta.visual_reviews` 登记真实 1–5 分审片评分与评语，`footage-ledger.json` 按 SHA-256 硬拦截同片素材重复；
   - 经 `scaffold` 生成的底稿带有 `meta._needs_polish: true`，必须完成审片打分与文案精修并删除该标记方可通过 QA。
5. **人声与音效标准**：
   - 自适应 STFT Wiener 先降噪后轻压 + `-15.5 dBFS` 广播校准 + True Peak 安全余量；
   - 5 套真实无版权 BGM（Vocal Pocket EQ + 动态闪避）+ 36/36 全实录 CC0 Foley 微音效（并融合 `make_video.py sfx` 多源检索质检，详参 `skills/sound/SKILL.md`）。
6. **前置三闸口防返工**：除非用户明确要求全自动直出，禁止跳过 **Gate A 风格预演图 (`lookdev`)**、**Gate B 可读分镜表 (`plan`)** 与 **Gate C 审片接触表 (`preflight`)** 直接整片渲染。

## 2. 高效低耗操作规范（省 Token 不降质）

- **严禁整读超大文件**：查内置原语字段一律用 `make_video.py catalog --schema <id1,id2>`，**严禁翻阅 9,251 行的 `templates/stage.html`**；读口播内容用 `make_video.py brief` 或 `subtitles.json`，**严禁整读词级 `transcript.json`**。
- **机械活交脚本、创意活留人脑**：先跑 `make_video.py scaffold` 生成合规三层配比底稿并附带所选原语 Schema，再集中精修标题金句、审片评分与定制镜头。
- **合并预检与一次看拼图**：审素材看单张 `output/assets_sheet.jpg`；渲染前一步运行 `make_video.py preflight projects/<name> --strict`（串联 `ledger` + 紧凑 `verify` + 紧凑 `contact_sheet.jpg`）；仅对接触表中发现疑似遮挡/溢出的个别镜号，再抽看单张 `stills` 原图。

## 3. 核心模块速查

- **预处理与粗剪**：`src/koubo/{probe,silence,asr,face,roughcut}.py`（支持 `--srt` 剪映快车道、`--hotwords` 热词、YuNet 自动人脸定位）
- **策划与低耗骨架**：`src/koubo/{lookdev,matcher,planner,schema,scaffold}.py`（风格预演、自有优先匹配、分镜表、51 套原语精确 Schema、合规底稿生成）
- **视觉与剪映合成**：`src/koubo/{media,stock,receipts,graphics,compose,jianying,studio}.py`（亚像素推镜、2× DPI 网页取证、共享舞台+插件渲染、多轨草稿、本地工作台）
- **音频与配音音效**：`src/koubo/{tts,audio,sfx}.py`（豆包 Seed Audio 1.5 纯人声配音与分镜时间轴同步、自适应降噪/纯净干声母带、BGM 闪避、36 槽实录、Sound Skill 多源检索质检、三路独立音轨 `stems/`）
- **台账与 8 维 QA**：`src/koubo/{ledger,qa}.py`（SHA-256 防复用、精修门禁、8 维长/短片 QA、`assets_sheet.jpg` 与 `contact_sheet.jpg/html`）
- **参考库（按需检索，禁止整库读入）**：`docs/{aesthetic-bible,director-playbook}.md`、`skills/sound/SKILL.md`、`vendor/`（已 `.gitignore`）
