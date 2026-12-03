---
name: auto-aividio
description: >-
  Use this skill when the user wants to edit, produce, polish, or automate a talking-head video
  (AI 口播剪辑 / 口播混合制剪辑 / 自动剪口播 / 给口播配 B-roll 和动态信息图 / 导出剪映多轨草稿 /
  口播人声降噪与克制音效混音 / 9:16 竖屏短视频口播). Orchestrates the Auto-AiVidio (koubo) three-layer
  hybrid production pipeline: talking-head with auto face framing & punch zoom + own footage / real stock video /
  2x DPI web receipts / subpixel photo B-roll + modular plugin HTML motion graphics + adaptive STFT Wiener voice
  denoising + real CC0 Foley micro-SFX + 8-dimension short/long QA gate + CapCut/Jianying multi-track draft export.
---

# Auto-AiVidio · AI 口播三层混合制全自动剪辑 Skill

本技能适用于 **Antigravity、Claude Code、Codex、Cursor** 等支持终端命令与视觉审片的 AI Agent，默认将原始口播视频端到端精剪为 **16:9 横屏（1920×1080 @ 30fps）三层混合制高完播率成片 + 剪映专业版独立多轨可编辑草稿**（仅当用户明确要求竖屏时再切 9:16）。

---

## 0. 定位引擎目录与虚拟环境

执行命令前，按以下顺序定位 `Auto-AiVidio` 引擎根目录（记为 `<ENGINE_DIR>`）：
1. 若当前工作目录已存在 `make_video.py` 与 `src/koubo/`，直接使用当前目录；
2. 否则读取环境变量 `AUTO_AIVIDIO_HOME`；
3. 否则检查本技能文件所在仓库根目录（`../../make_video.py`）；
4. 否则使用本机默认引擎目录 `e:\codex-all\auto-viedio`。

确定 Python 解释器（记为 `<PY>`）：
- Windows：`<ENGINE_DIR>\.venv\Scripts\python.exe`
- macOS / Linux：`<ENGINE_DIR>/.venv/bin/python`
- 若 `.venv` 尚未初始化，先在 `<ENGINE_DIR>` 执行 `setup.ps1`（Windows）或 `bash setup.sh`（macOS/Linux）。

---

## 1. 铁律：三层混合制、自有素材优先、视觉克制与声音质感

1. **三层混合制目标配比（长片与短片均受 QA 硬门禁约束，无 60 秒豁免）**：
   - **真人出镜 20%–30%**：保留眼神与手势信任感，重音瞬间用 `zoom: 1.12~1.15` 瞬切 Punch Zoom；无真人纯混剪片必须显式声明 `meta.no_presenter: true`；
   - **自有实拍 / 真实视频 / 高清摄影与少量 2× DPI 网页证据 40%–50%**：用户提供了自有录屏/实拍素材时，优先导入 `assets/own/`（`match` 默认即自有素材优先，**不自动乱抓外网空镜和维基整页截图**）；网页证据建议 **≤ 22%**（硬上限 **35%**）；
   - **透明叠层动态信息图 20%–30%**：长片（≥ 60s）纯代码硬上限 **≤ 55%**、真视频 B-roll 目标 **≥ 15%**；短片（20–59s）纯代码硬上限 **≤ 60%**（建议 ≤ 55%）、真视频 B-roll 建议 **≥ 12%**。
2. **严禁复制整份万行 `stage.html`，强制采用轻量插件扩展**：
   - 全局共享舞台 `templates/stage.html` 已内置 **51 套开箱高定动态原语**（默认美学母版 **`saas_violet`**，另支持 `editorial_mono`、`wallstreet_gold`、`cinema_atelier`、`cyber_prism`）；
   - 若仅使用内置 51 套原语 + 品牌定制（`meta.brand` + `meta.aesthetic`），**无需创建项目 `stage.html`**（QA 直接通过）；
   - 若需要新增项目专属视觉镜头，仅在项目目录新建几十行的 `custom_stage.js`（调用 `window.KouboStage.registerRenderer("my_tpl", (scene, t) => ...)`）与可选 `custom_stage.css`，引擎渲染时自动注入共享舞台。
3. **短片视觉语言收束，拒绝“特效大杂烩”**：
   - 30–59 秒短片应聚焦 **4–6 套同母版核心组件**（允许非相邻幕温和复用，保持统一视觉呼吸感），严禁为了“不重复”在 40 秒内塞入 10+ 种割裂特效。
4. **默认 16:9 横屏（1920×1080），按需支持 9:16 竖屏**：
   - **默认一律产出 16:9 横屏（`1920×1080`）**，即使口播原片为竖屏拍摄，也默认以 16:9 横屏高定左人右景 / 居中圆角立卡构图制作；
   - 仅当用户明确指定要竖屏版本时，才在 `storyboard.meta` 设置 `"aspect": "9:16"`（启用 `1080×1920` 画布与底部 310–330px 交互安全区）。
5. **静图亚像素推镜 & 防复用审片台账**：
   - 静图一律走 PIL 浮点亚像素慢推（默认 `1.5%/s`，硬上限 `2.0%/s`），严禁在 `media_type` 中用静图冒充 `"video"`；
   - 逐条在 `storyboard.meta.visual_reviews` 登记 1–5 分视觉审片评分与备注，经 `footage-ledger.json`（SHA-256 校验，覆盖 `assets/own/`）硬性禁止素材重复复用。
6. **广播级降噪人声 + 真实曲库 BGM + 真实 CC0 Foley 与 Sound Skill 多源音效**：
   - 人声默认启用自适应 STFT Wiener 先降噪后轻压 + `-15.5 dBFS` 广播校准，混音总线 True Peak 锁定安全余量杜绝 AAC 削波；
   - 5 套情绪 BGM（`assets/audio/custom/` 真实无版权器乐曲库 + Vocal Pocket EQ 挖槽 + 人声动态闪避）；
   - 36 类多材质微音效（`assets/audio/custom/` 已实现 **36/36 全槽位真实商用 Foley 实录覆盖**：Kenney CC0 + Wikimedia CC0 + Freesound CC0 + Mixkit Free，自带 Round-Robin 变体与人声活跃避让；温情段禁止塑料电子音，Punch Zoom 默认留白）；
   - **融合 `vibe-motion/sound` Sound Skill（`make_video.py sfx`）**：需要为特定动效定制差异化音效时，支持在 `storyboard.json` 中直接写 `sfx_query` / `"search:<关键词>"`，或执行 `make_video.py sfx autofill projects/<name> [--bespoke]`（亦可在 `match` / `render` 时加 `--autofill-sfx`），自动按 `Kenney -> Freesound -> Mixkit -> Pixabay` 优先级检索、声学质检、去静音标准化并绑定至 `projects/<name>/assets/sfx/`（详参 `skills/sound/SKILL.md`）。

---

## 2. 标准前置三闸口端到端执行 SOP（先看图定风格、先定分镜表、微调后再出片）

> **核心铁律（做什么 & 不能做什么）**：
> - **必须做**：拿到素材后先极速建基 → 用真实出镜帧与真实文案跑 `lookdev` 出**风格预演图（Gate A）** → 出逐镜可读**分镜确认表（Gate B）** → 审片或打开本地**可视化微调工作台（Gate C）** → 最终渲染并同步交付成片、三路独立音轨（`voice/bgm/sfx`）与剪映多轨草稿。
> - **禁止做**：除非用户明确要求“全部按默认全自动直出”，**严禁在未确认风格预演图和分镜表前直接蒙头编写完整 `storyboard.json` 或跑完长耗时整片渲染**，避免风格跑偏导致推倒重来。

收到用户丢入的口播视频（及可选的剪映 `.srt` 字幕、自有素材、对标参考视频/截图）后，按以下闭环执行：

### Step 1：极速建基（双轨预处理：剪映 SRT 直通快车道 / 全自动热词 ASR）
拷贝原片至 `<ENGINE_DIR>/projects/<name>/input.mp4`，快速探测时长、分辨率与自有素材清单：
- **快车道（推荐 · 人工粗剪 + 剪映 SRT 直通）**：若用户已在剪映中手动剪好气口（保留自然停顿与留白）、校对完字幕并导出了干净粗剪成片 + `.srt` 字幕，直接传入 `--srt`（或将字幕保存为 `projects/<name>/input.srt`）：
  ```bash
  <PY> make_video.py prep projects/<name> --srt "<字幕路径.srt>"
  ```
  引擎自动锁定原片时间轴（跳过静音切除与 Whisper 转写），几秒完成零错字字幕导入、抽帧与多帧 YuNet 自动人脸定位。
- **全自动道（原始未剪毛坯素材）**：若用户仅提供未粗剪的原片，执行热词降噪 ASR + 按需文本粗剪：
  ```bash
  <PY> make_video.py prep projects/<name> --noise-db=-32dB --hotwords "品牌词1,术语2"
  # 若原片含“呃/那个”口癖、NG 卡壳重录句或超长气口，按需审定 roughcut_plan.json 后执行（支持 --restore 回滚）：
  <PY> make_video.py roughcut projects/<name>
  <PY> make_video.py roughcut projects/<name> --apply
  ```

### Step 2（Gate A · 不可跳过）：真实内容「风格定调预演图」确认（支持拖入对标参考）
告别“纯文字盲猜风格名称”！用当前视频的**真实出镜帧 + 真实口播金句/核心数字**，3–5 秒生成多套美学母版的实景对比拼图（若用户提供了对标参考视频或截图，必须加上 `--ref` 自动抽帧抽色并生成复刻预演方案）：
```bash
<PY> make_video.py lookdev projects/<name> [--aspect 16:9|9:16] [--ref "<对标视频或截图路径>"]
```
- 产出 `output/style_preview.jpg`（单屏看图拍板拼图）与 `output/style_preview.html`（含色卡、对标分析与 `meta` 片段）；
- 将预演图展示给用户，并集中确认 4 项核心偏好（优先用 `ask_question` 或编号列表）：
  1. **选定风格方案**：`方案 A (saas_violet 白紫高定 Recommended)` / `方案 B (editorial_mono 白金研报)` / `方案 C (wallstreet_gold 黑金财经)` / `方案 D (cinema_atelier 曜石电影)` / `方案 E (对标复刻风)`（或用户提出配色/字号/字幕样式调整，亦支持临时再拖入对标视频重跑 `lookdev --ref`）
  2. **画幅比例**：`16:9 横屏 1920×1080 (Recommended)` | `9:16 竖屏 1080×1920`
  3. **剪辑节奏档位**：`curated`（克制高定 4–6 套统一组件，Recommended）| `rich`（丰沛快节奏）| `ultra`（爆款高密度快切）
  4. **真人出镜策略**：`标准三层混合出镜 (Recommended)` | `重实录少量露脸` | `纯配音无露脸 (meta.no_presenter: true)`
- **门禁**：拿到用户对风格的明确拍板后，才进入下一步！

### Step 3（Gate B · 不可跳过）：自有优先素材匹配 + 可读分镜表确认
- 通读 `subtitles.json`，优先用用户自有录屏/实拍素材运行 `match`（默认克制，不乱抓无关外网空镜与维基整页截图；确需外部补料或官网证据时再加 `--external-stock` / `--with-receipts` 或精准调 `stock` / `capture`）：
  ```bash
  <PY> make_video.py match projects/<name> --own-dir "<自有素材目录>" --pacing curated
  # 仅在确实缺少对应实景/证据时按需补充：
  <PY> make_video.py stock projects/<name> --query "modern office workspace" --kind video --count 3 --aggregate --promote
  <PY> make_video.py capture projects/<name> --url "<官方页面URL>" --name "evidence_01"
  ```
- 逐张/逐段目视审阅候选素材并在 `meta.visual_reviews` 登记 1–5 分评分，剔除水印、低清或跑题文件。
- 生成人眼可直接批注的**逐镜分镜确认表 `projects/<name>/storyboard_plan.md`**（含精确时间戳、原话台词、真人/自有实录层、动效组件与触发音效）：
  ```bash
  <PY> make_video.py plan projects/<name> --pacing curated --aesthetic <已选母版>
  ```
- 将 `storyboard_plan.md` 展示给用户确认（允许按镜号直接增删改，例如“#03 换左右对比卡、#05 去掉动效保留真人全屏”）。**确认分镜表后再正式编写全量 `storyboard.json`**。

### Step 4：分镜正式落盘、轻量插件扩展与防复用台账校验
根据用户确认过的风格（含可选 `meta.palette`）与分镜表，参考 `<PY> make_video.py catalog --verbose`（51 套原语 + 36 类音效），编写 `projects/<name>/storyboard.json`（如需定制专属镜头，仅写几十行的 `projects/<name>/custom_stage.js` + `custom_stage.css`，**严禁复制万行 `stage.html`**）：
- `meta`（`aspect`、`aesthetic`、可选 `palette`、`brand`、`status_pill`、`subtitle`（`style`/`font_size`/`bottom_margin`/`y_offset`）、`visual_reviews`；`face` 自动继承 `face_detect.json`）；
- `audio`（多段 `bgm_segments`、`sfx_volume: 0.20~0.24`、`voice_denoise: "auto"`、克制精准的 `sfx_cues`，支持直接引用 `projects/<name>/assets/sfx/*.wav` 项目定制音效；需要额外真实动效音效时运行 `<PY> make_video.py sfx match "<动作描述>" --license cc0 --urls` 与 `sfx get projects/<name> <key>...`）；
- `person`（交替使用 `full(layout="card")` + 重音 `zoom: 1.12~1.15`、`panel`、`hidden`）；
- `media_clips`（`full` / `overlay` / `right_panel` / `bg_dim`，自有软件录屏建议配 `frame: "saas_window"` 与 `crop_pct`）；
- `scenes`（支持 `scale` / `offset_x` / `offset_y` 精细缩放定位）与 `subtitle_overrides`。

同步刷新最终分镜表并校验素材台账零复用与审片覆盖率：
```bash
<PY> make_video.py plan projects/<name>
<PY> make_video.py ledger projects/<name> --strict
```

### Step 5（Gate C）：渲染前 QA 预检、一屏审片与可选本地可视化工作台微调
```bash
<PY> make_video.py verify projects/<name> --mode plan --strict
<PY> make_video.py sheet projects/<name>
```
- **必须目视检查 `output/contact_sheet.jpg`**（以及重点静帧 `stills`），确认无文字溢出、无遮挡人脸/字幕、画面与口播语义对齐；
- **按需交付可交互微调工作台**：若用户希望自己动手细调字幕位置/字号/错别字、元素缩放、动效时长、人像构图或主强调色，启动本地浏览器工作台（也可在工作台内直接一键触发导出）：
  ```bash
  <PY> make_video.py studio projects/<name>
  ```

### Step 6：完整渲染 + 三路独立音轨 + 剪映独立多轨草稿 + 8 维 QA 验收
```bash
<PY> make_video.py render projects/<name> --with-draft --draft-name "<草稿名>" --verify
```
确认 `output/qa_report.json` 达到 `status == "pass"`（0 阻断且综合得分 ≥ 85/100），覆盖全部 8 维门禁：
- 视觉统一克制（含短片防特效碎片化）、反同质化、SHA-256 零复用、审片台账完整；
- 长/短片纯代码占比达标、真视频 B-roll 达标、网页证据 ≤ 35%（推荐 ≤ 22%）、静图推镜 ≤ 2%/s；
- 人声底噪健康、动效克制多样、True Peak 无削波；
- 画幅分辨率（1920×1080 或 1080×1920）与时长精确对齐、无黑屏/闪帧、字幕零黑名单错字、剪映草稿多轨路径完整。

向用户交付完整成果路径：`output/final.mp4`、`output/assets/stage_clean.mp4`、三路独立同步音轨 `output/stems/{voice,bgm,sfx}.wav`、`output/contact_sheet.html`、剪映草稿目录与 `output/qa_report.json` 摘要（以及可随时二次微调的 `make_video.py studio` 命令）。

---

## 3. 深入参考文档

- 美学规范与 `saas_violet` 高定母版：`docs/aesthetic-bible.md`
- 导演编排法则与镜头原语：`docs/director-playbook.md`
- 融合 Sound Skill 音效检索与声学质检指南：`skills/sound/SKILL.md`（配置：`assets/audio/sfx_sources.json`）
- 引擎架构与 CLI 参数：`README.md`
- 本地共享空镜素材池：`assets/broll_library/README.md`
