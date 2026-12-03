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
6. **广播级降噪人声 + 真实曲库 BGM + 真实 CC0 Foley 微音效**：
   - 人声默认启用自适应 STFT Wiener 先降噪后轻压 + `-15.5 dBFS` 广播校准，混音总线 True Peak 锁定安全余量杜绝 AAC 削波；
   - 5 套情绪 BGM（`assets/audio/custom/` 真实无版权器乐曲库 + Vocal Pocket EQ 挖槽 + 人声动态闪避）；
   - 36 类多材质微音效（`assets/audio/custom/` 已内置覆盖 23 类真实 CC0 Foley 物理/界面实录，自带 Round-Robin 变体与人声活跃避让；温情段禁止塑料电子音，Punch Zoom 默认留白）。

---

## 2. 标准 8 步端到端执行 SOP（含交互式偏好确认）

收到用户丢入的原始口播视频后，按以下流程执行：

### Step 0：制作前轻量交互确认（先对齐偏好，再动手剪辑）
先快速探测源视频时长、分辨率与附带的自有素材清单。**只要用户未在首条消息中明确指定以下偏好（且未要求“全部按默认直接跑”），必须先集中发出一组轻量多选交互（优先调用多选提问工具 `ask_question`；无该工具时以编号选项给出，每项标注推荐默认）确认 4 项核心制作偏好**：
1. **画幅比例**：`16:9 横屏 1920×1080 (Recommended)` | `9:16 竖屏 1080×1920（抖音/小红书安全区）`
2. **视觉美学风格**：
   - `saas_violet`：白紫极简 SaaS 高定风 `(Recommended)`（纯白 + 深炭暗底 + 唯一电光紫）
   - `editorial_mono`：白金研报极简风（深度科普 / 商业分析）
   - `wallstreet_gold`：黑金华尔街财经风（金融 / 商业大盘）
   - `cinema_atelier`：曜石电影无框风（叙事 / 电影感）
   - `cyber_prism`：赛博光棱科技风（极客 / 硬件）
3. **剪辑节奏与音效密度**：
   - `curated`：克制高定呼吸感 `(Recommended)`（4–6 套统一组件 + 精准克制 CC0 Foley 点睛）
   - `rich`：丰沛快节奏（每 3.5–5s 切换画面与动效）
   - `ultra`：极致拉满（每 2.2–3.5s 高密度爆款快切）
4. **真人出镜与粗剪策略**：
   - `标准三层混合出镜 (Recommended)`（开场/定论/收尾真人立卡 + 实录侧伴讲主讲舱）
   - `重实录与图解（少量真人露脸）`
   - `纯配音无露脸（meta.no_presenter: true）`
   - （若视频含品牌专有名词或较多口癖 NG，一并确认热词清单与是否自动执行 `roughcut` 文本粗剪）

> 注意：等待用户点选偏好期间，可同步先执行不依赖画幅/风格的只读探测或素材拷贝；拿到确认后再锁定 `storyboard.json` 与渲染。

### Step 1：预处理、热词 ASR 转写与自动人脸构图定位
拷贝原片至 `<ENGINE_DIR>/projects/<name>/input.mp4`，若涉及品牌名/英文/行业术语，先传入 `--hotwords`（或写入 `projects/<name>/hotwords.txt`）：
```bash
<PY> make_video.py prep projects/<name> --noise-db=-32dB --hotwords "品牌词1,术语2"
```
- 检查 `cut_report.json` 确认无误切人声；
- `prep` 已自动用多帧 YuNet 深度学习检测生成 `face_detect.json` 并写入 `probe.json.detected_face`（无需肉眼瞎猜坐标，仍可快速抽看 `frame_mid.jpg` 确认手势与构图）。

### Step 1.5（按需）：文本级口播粗剪（切除口癖 / NG 重录句 / 长气口）
若原始口播含“呃/那个”口癖、说错卡壳重录句或过长停顿，运行文本粗剪分析并审定 `roughcut_plan.json` 后执行（自动备份 `cut_raw.mp4` 并无损重算字幕时间轴，支持 `--restore` 一键回滚）：
```bash
<PY> make_video.py roughcut projects/<name>
# 审定 roughcut_plan.json 中每条的 action ("cut" | "keep") 后执行：
<PY> make_video.py roughcut projects/<name> --apply
```

### Step 2：逐字稿精校与自有优先素材筹备
- 通读 `subtitles.json`，在 `storyboard.json` 的 `subtitle_overrides` 修正残余同音错字（单条建议 ≤ 15 汉字）；
- 若用户有自有录屏/实拍素材，优先通过 `--own-dir` 导入（默认不拉外网泛化空镜与维基整页截图）；确需外部补素材或网页证据时再按需加 `--external-stock` / `--with-receipts` 或精准调用 `stock` / `capture`：
```bash
<PY> make_video.py match projects/<name> --own-dir "<自有素材目录>" --pacing rich
# 仅在确实缺少对应实景/证据时按需补充：
<PY> make_video.py stock projects/<name> --query "modern office workspace" --kind video --count 3 --aggregate --promote
<PY> make_video.py capture projects/<name> --url "<官方页面URL>" --name "evidence_01"
```
- 逐张/逐段目视审阅候选素材并在 `meta.visual_reviews` 登记 1–5 分评分，剔除水印、低清或跑题文件。

### Step 2.5：10 行导演简案确认门禁（防大范围返工）
在动手写几百行 `storyboard.json` 之前，先拟定一份简短导演简案（`projects/<name>/director_brief.md`）：
- 明确 4 项关键设定：**画幅（16:9 / 9:16）**、**美学母版（默认 `saas_violet`）**、**节奏档位（`curated` / `rich` / `ultra`）**、**是否真人出镜**；
- 用 8–12 行表格列出分段时间戳、口播核心卖点、对应画面（真人 / 自有实录 / 选用的 4–6 套主组件）。
- 若是首次尝试新风格或存在业务取舍，先发简案给用户拍板；若用户已明确要求全自动直接出片，落盘简案后直接继续。

### Step 3：分镜编排、轻量插件扩展与防复用台账校验
参考 `content_match_plan.json` 及 `<PY> make_video.py catalog --verbose`（51 套原语 + 36 类音效），编写 `projects/<name>/storyboard.json`（如需定制专属镜头，仅写轻量 `projects/<name>/custom_stage.js` + `custom_stage.css`，**不要复制万行 `stage.html`**）：
- `meta`（`aspect`、`aesthetic`、`brand`、`status_pill`、`visual_reviews`；`face` 可省略自动继承 `face_detect.json`）；
- `audio`（多段 `bgm_segments`、`sfx_volume: 0.20~0.24`、`voice_denoise: "auto"`、克制精准的 `sfx_cues`）；
- `person`（交替使用 `full(layout="card")` + 重音 `zoom: 1.12~1.15`、`panel`、`hidden`）；
- `media_clips`（`full` / `overlay` / `right_panel` / `bg_dim`，自有软件录屏建议配 `frame: "saas_window"` 与 `crop_pct`）；
- `scenes` 与 `subtitle_overrides`。

校验素材台账零复用与审片覆盖率：
```bash
<PY> make_video.py ledger projects/<name> --strict
```

### Step 4：渲染前 QA 预检与一屏审片（Gate 1）
```bash
<PY> make_video.py verify projects/<name> --mode plan --strict
<PY> make_video.py sheet projects/<name>
```
**必须目视检查 `output/contact_sheet.jpg`**（以及重点静帧 `stills`），确认无文字溢出、无遮挡人脸/字幕、画面与口播语义对齐后再进入最终渲染。

### Step 5：完整渲染 + 剪映独立多轨草稿 + 成片 QA 验收（Gate 2）
```bash
<PY> make_video.py render projects/<name> --with-draft --draft-name "<草稿名>" --verify
```

### Step 6：验收交付门禁
确认 `output/qa_report.json` 达到 `status == "pass"`（0 阻断且综合得分 ≥ 85/100），覆盖全部 8 维门禁：
- 视觉统一克制（含短片防特效碎片化）、反同质化、SHA-256 零复用、审片台账完整；
- 长/短片纯代码占比达标、真视频 B-roll 达标、网页证据 ≤ 35%（推荐 ≤ 22%）、静图推镜 ≤ 2%/s；
- 人声底噪健康、动效克制多样、True Peak 无削波；
- 画幅分辨率（1920×1080 或 1080×1920）与时长精确对齐、无黑屏/闪帧、字幕零黑名单错字、剪映草稿多轨路径完整。

向用户交付 `output/final.mp4`、`output/contact_sheet.html`、剪映草稿名称与 `output/qa_report.json` 摘要。

---

## 3. 深入参考文档

- 美学规范与 `saas_violet` 高定母版：`docs/aesthetic-bible.md`
- 导演编排法则与镜头原语：`docs/director-playbook.md`
- 引擎架构与 CLI 参数：`README.md`
- 本地共享空镜素材池：`assets/broll_library/README.md`
