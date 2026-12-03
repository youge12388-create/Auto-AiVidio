---
name: auto-aividio
description: >-
  Use this skill when the user wants to edit, produce, polish, or automate a talking-head video
  (AI 口播剪辑 / 口播混合制剪辑 / 自动剪口播 / 给口播配 B-roll 和动态信息图 / 导出剪映多轨草稿 /
  口播人声降噪与克制音效混音). Orchestrates the Auto-AiVidio (koubo) three-layer hybrid production
  pipeline: talking-head with punch zoom + real stock video/2x DPI web receipts/subpixel photo B-roll +
  transparent HTML motion graphics + adaptive STFT Wiener voice denoising + mood-matched physical micro-SFX +
  8-dimension automated QA gate + CapCut/Jianying multi-track draft export.
---

# Auto-AiVidio · AI 口播三层混合制全自动剪辑 Skill

本技能适用于 **Antigravity、Claude Code、Codex、Cursor** 等支持终端命令与视觉审片的 AI Agent，将一段原始口播视频端到端精剪为 **1920×1080 @ 30fps 三层混合制高完播率成片 + 剪映专业版独立多轨可编辑草稿**。

---

## 0. 定位引擎目录与虚拟环境

执行命令前，按以下顺序定位 `Auto-AiVidio` 引擎根目录（记为 `<ENGINE_DIR>`）：
1. 若当前工作目录已存在 `make_video.py` 与 `src/koubo/`，直接使用当前目录；
2. 否则读取环境变量 `AUTO_AIVIDIO_HOME`；
3. 否则检查本技能文件所在仓库根目录（`../../make_video.py`）。

确定 Python 解释器（记为 `<PY>`）：
- Windows：`<ENGINE_DIR>\.venv\Scripts\python.exe`
- macOS / Linux：`<ENGINE_DIR>/.venv/bin/python`
- 若 `.venv` 尚未初始化，先在 `<ENGINE_DIR>` 执行 `setup.ps1`（Windows）或 `bash setup.sh`（macOS/Linux）。

---

## 1. 铁律：三层混合制，严禁纯代码刷屏与喧宾夺主音效

1. **三层混合制目标配比**：
   - 真人出镜 **20%–30%**（保留眼神与手势信任感，重音瞬间用 `zoom: 1.12~1.15` 瞬切 Punch Zoom，不硬塞文字卡）；
   - 实拍视频 / 高清摄影 / 2× DPI 网页证据 **40%–50%**；
   - 透明叠层动态信息图 **20%–30%**（长视频纯代码占比硬上限 **≤ 55%**，真视频 B-roll 目标 **≥ 15%**）。
2. **4 类语义路由筹备素材（先真素材，后代码）**：
   - **实体与实景（Entity）**：提到具体产品、品牌、城市、场景 → 优先真视频空镜（`assets/broll_library/` → Pexels/Pixabay → 免 Key Wikimedia 视频 → 可选 `yt-dlp`），其次高清摄影图；
   - **真实证据（Receipts）**：提到新闻、数据、定价、页面 → 用 `make_video.py capture`（Playwright `2× DPI`）实拍网页或元素高亮截图（全片占比 **≤ 60%**）；
   - **抽象概念（Concept）**：流程、对比、数字推演 → 编写项目专属 `projects/<name>/stage.html`（可叠在 `bg_dim` 暗化实拍视频之上）；
   - **定制隐喻（AI 生成）**：仅在确无实拍时使用，需逐张检查无水印、无乱码。
3. **静图亚像素推镜 & 防复用台账**：
   - 静图一律走 PIL 浮点亚像素慢推（默认 `1.5%/s`，硬上限 `2.0%/s`），严禁在 `media_type` 中用静图冒充 `"video"`；
   - 通过 `footage-ledger.json`（SHA-256 校验）严禁同片重复使用同一张图或同一重叠视频区间。
4. **广播级自适应降噪人声 + 内容驱动克制多材质音效（v3 标准）**：
   - 人声默认启用“先降噪、后轻压”的自适应 STFT Wiener 稳态降噪 + 温和 EQ/De-esser + `-15.5 dBFS` 广播响度校准（支持 `audio.voice_denoise`: `"auto" | "light" | "medium" | "off"`），彻底消除压缩抬高底噪产生的沙沙声；
   - 动效音效永远服务于人物，严禁比人声大声或机械刷屏：
     - 默认启用 `sfx_policy: "curated"` 与 `sfx_volume: 0.20~0.24`，混音时自动叠加人声活跃闪避与人声频段让位 EQ；
     - 17 类拟真物理材质（`wood_tap`、`soft_thud`、`paper_rustle`、`camera_shutter`、`ui_click`、`tick_roll`、`msg_pop`、`bumper_hit`、`strike_slash`、`riser_hit`、`highlight_chime`、`cash_chime`、`scan_ping`、`whoosh_cut`、`swoosh_reverse`、`warm_swell`、`pop_card`）自带 Round-Robin 物理微变体；
     - 温情/故事段（`warm_story`）禁止使用塑料电子音，Punch Zoom 与自然切回真人默认留白；
     - 可在 `assets/audio/custom/` 放入同名 `.wav/.mp3` 真实 Foley 录音自动覆盖内置合成音。

---

## 2. 标准 6 步端到端执行 SOP

收到用户丢入的原始口播视频后，按以下 6 步端到端执行：

### Step 1：预处理、静音切除与 ASR 逐字稿
拷贝原片至 `<ENGINE_DIR>/projects/<name>/input.mp4`，按原片底噪选择阈值（室内录音常用 `-35dB` ~ `-28dB`）运行：
```bash
<PY> make_video.py prep projects/<name> --noise-db=-32dB
```
- 检查 `cut_report.json` 确认无误切人声；
- **必须查看 `frame_mid.jpg`**，目视估算人脸构图参数 `meta.face: {cx, cy, size}`。

### Step 2：逐字稿精校与内容驱动多源海量素材扩召回
- 通读 `subtitles.json`，规划 `storyboard.json` 的 `subtitle_overrides` 修正全部 ASR 同音错别字（单条建议 ≤ 15 汉字）；
- **优先运行 `match` 按视频内容全自动拆解槽位并跨多源并发拉取海量真视频、高清图与 2× DPI 权威百科证据**（自动沉淀合格素材至 `assets/broll_library/`，越用越多）：
```bash
<PY> make_video.py match projects/<name> --pacing rich
<PY> make_video.py stock projects/<name> --query "modern office workspace" --kind video --count 4 --aggregate --promote
<PY> make_video.py capture projects/<name> --topic "人工智能"
```
- 逐张/逐段审阅下载素材并打分（1–5 分），剔除有水印、低清或主题不符的文件。

### Step 3：定制高定审美舞台与高密度三层混合分镜
遵循 `docs/aesthetic-bible.md`（60-30-10 单强调色收束、无界页眉、奶油柔焦实拍底纹、4.5:1 巨物字体极差），参考 `content_match_plan.json` 及 `<PY> make_video.py catalog --verbose` 列出的 **45 套内置动态特效原语**与 **36 类微音效**，编写 `projects/<name>/stage.html`（或直接启用内置 45 套原语）和 `projects/<name>/storyboard.json`：
- `meta`（含 `aesthetic`：`"editorial_mono"` 白金研报风 | `"wallstreet_gold"` 百万财经黑金风 | `"cinema_atelier"` 曜石电影无框风 | `"cyber_prism"`、`brand`、`face`、`overlay_side`）；
- `audio`（多段 `bgm_segments`、`sfx_volume: 0.22`、`voice_denoise: "auto"` 与贴合台词关键动作的精准 `sfx_cues`）；
- `person`（交替使用 `full(layout="card")` + 重音 `zoom: 1.12~1.15`、`panel` 左侧竖屏主讲舱、`hidden`）；
- `media_clips`（`full` / `overlay` / `right_panel` / `bg_dim`，关键切入可加 `lead_sec: 0.2` 提前 6 帧入画）；
- `scenes` 与 `subtitle_overrides`。

校验素材台账零复用：
```bash
<PY> make_video.py ledger projects/<name> --strict
```

### Step 4：渲染前 QA 预检与一屏审片（Gate 1）
```bash
<PY> make_video.py verify projects/<name> --mode plan --strict
<PY> make_video.py sheet projects/<name>
```
**必须目视检查 `output/contact_sheet.jpg`**（以及重点静帧），确认无文字溢出、无遮挡人脸/字幕、四类画面比例健康后再进入最终渲染。

### Step 5：完整渲染 + 剪映独立多轨草稿 + 成片 QA 验收（Gate 2）
```bash
<PY> make_video.py render projects/<name> --with-draft --draft-name "<草稿名>" --verify
```

### Step 6：验收交付门禁
确认 `output/qa_report.json` 达到 `status == "pass"`（0 阻断且综合得分 ≥ 85/100），检查全部维度通过：
- 反纯代码刷屏、真视频 B-roll 达标、网页证据 ≤ 60%、SHA-256 零复用、静图推镜 ≤ 2%/s；
- 人声底噪与信噪比健康（`voice_noise_floor`）、动效克制不喧宾夺主（`sfx_balance`）、音色多样（`sfx_diversity`）、密度舒适（`sfx_density`）、无削波；
- 帧解码与亮度正常、字幕零黑名单错字、剪映独立 B-roll 与双路音频草稿路径完整。

向用户清晰交付 `output/final.mp4`、`output/contact_sheet.html`、剪映草稿名称与 `output/qa_report.json` 摘要。

---

## 3. 深入参考文档

- 导演编排法则与 16 大叙事/3D 空间镜头原语：`docs/director-playbook.md`
- 6 大高阶 3D 与滚动聚合组件交互式预览画廊：`templates/showcase_3d.html`
- 引擎核心架构与 CLI 全量参数：`README.md`
- 本地共享空镜素材池规范：`assets/broll_library/README.md`
