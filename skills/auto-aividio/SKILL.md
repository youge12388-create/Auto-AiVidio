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

# Auto-AiVidio · AI 口播三层混合制剪辑 Skill

适用于 **Antigravity、Claude Code、Codex、Cursor** 等支持终端命令与视觉审片的 AI Agent，端到端产出 **16:9 横屏（1920×1080 @ 30fps，仅用户要求时切 9:16）三层混合制高定成片 + 三路独立音轨 + 剪映专业版可编辑多轨草稿**。

## 0. 定位引擎与解释器

按顺序定位引擎目录 `<ENGINE_DIR>`：当前目录含 `make_video.py` → 环境变量 `AUTO_AIVIDIO_HOME` → 本技能相对根目录 `../../` → 默认 `e:\codex-all\auto-viedio`。
Python 解释器 `<PY>`：Windows 用 `<ENGINE_DIR>\.venv\Scripts\python.exe`，macOS/Linux 用 `<ENGINE_DIR>/.venv/bin/python`（未初始化先跑 `setup.ps1` / `bash setup.sh`）。

## 1. 质量红线与低耗铁律

1. **三层混合制与配比门禁（无 60 秒豁免）**：
   - 真人出镜 20%–30%（重音配 `zoom: 1.12~1.15` Punch Zoom；纯配音需设 `meta.no_presenter: true`）+ 自有实录/真视频/高清摄影/少量网页证据 40%–50% + 动态信息图 20%–30%；
   - 纯代码硬上限：长片 ≥ 60s **≤ 55%**（真视频 B-roll ≥ 15%）；短片 20–59s **≤ 60%**（建议 ≤ 55%，真视频 ≥ 12%）；网页证据建议 ≤ 22%（硬上限 35%）；
   - **短片克制**：30–59s 聚焦 **4–6 套同母版核心组件**（默认 `saas_violet`，另支持 `editorial_mono` / `wallstreet_gold` / `cinema_atelier` / `cyber_prism`），允许非相邻温和复用。
2. **自有素材优先 + 防复用 + 轻量插件**：
   - 自有录屏/实拍导入 `assets/own/` 并封装 `frame: "saas_window"` + `crop_pct`；`match` 默认不乱拉无关外网空镜与百科整页截图；
   - 静图走 PIL 亚像素推镜（≤ 2%/s），严禁冒充 `video`；`meta.visual_reviews` 逐条登记真实 1–5 分审片评分与评语，`footage-ledger.json` 按 SHA-256 禁止复用；
   - 共享舞台 `templates/stage.html` 内置 51 套原语；需专属镜头仅写几十行 `custom_stage.js`（`window.KouboStage.registerRenderer`）+ 可选 `custom_stage.css`，**严禁整份拷贝 `stage.html`**。
3. **声音与音效质感**：自适应 STFT Wiener 降噪人声 + `-15.5 dBFS` 校准 + True Peak 防削波；5 套真实 BGM 动态闪避；36/36 全实录 CC0 Foley 微音效（定制差异化音效用 `make_video.py sfx`，详参 `skills/sound/SKILL.md`）。
4. **低耗防呆铁律（省 Token 不降质）**：
   - **禁止整读 `templates/stage.html`**（9,251 行）：查组件参数一律运行 `<PY> make_video.py catalog --schema <tpl1,tpl2>`；
   - **禁止整读词级 `transcript.json`**：看项目全貌、素材列表与带时间码字幕一律运行 `<PY> make_video.py brief projects/<name>`；
   - **先看拼图再定向抽查**：看 `output/assets_sheet.jpg` 一图审完候选素材；看 `output/contact_sheet.jpg` 一图审完所有镜号，仅对疑似遮挡/溢出的个别镜号再看单张 `stills` 原图。

## 2. 前置三闸口端到端 SOP

> 除非用户明确要求“全部按默认全自动直出”，**严禁跳过 Gate A 风格预演图和 Gate B 分镜确认表直接渲染整片**。

### Step 1：极速建基 + 单屏速览
拷贝原片至 `projects/<name>/input.mp4`：
- **快车道（推荐 · 剪映粗剪 + `.srt` 直通，零耗时保真气口与字幕）**：
  ```bash
  <PY> make_video.py prep projects/<name> --srt "<字幕.srt>"
  ```
- **全自动道（未剪毛坯原片）**：
  ```bash
  <PY> make_video.py prep projects/<name> --noise-db=-32dB --hotwords "品牌词,术语"
  # 有明显口癖/NG 重录句时按需粗剪（自动备份 cut_raw.mp4，支持 --restore 回滚）：
  <PY> make_video.py roughcut projects/<name>
  <PY> make_video.py roughcut projects/<name> --apply
  ```
随后运行单屏速览（一次拿齐时长/人脸/素材/压缩字幕，无需连读多个 JSON）：
```bash
<PY> make_video.py brief projects/<name>
```

### Step 2（Gate A）：真实内容风格预演图拍板
用真实出镜帧与真实口播金句 3–5 秒生成对比拼图 `output/style_preview.jpg`（用户给了对标视频/截图时必加 `--ref` 自动反推配色）：
```bash
<PY> make_video.py lookdev projects/<name> [--aspect 16:9|9:16] [--ref "<对标视频或截图>"]
```
向用户展示 `style_preview.jpg`，集中确认（优先用 `ask_question`）：**风格方案（含可选对标复刻）**、**画幅（默认 16:9）**、**节奏档位（`curated` 推荐 / `rich` / `ultra`）**、**露脸策略**。拿到拍板再进下一步。

### Step 3（Gate B）：自有优先素材匹配 + 一图审素材 + 分镜表确认
```bash
<PY> make_video.py match projects/<name> --own-dir "<自有素材目录>" --pacing curated
# 确需外网补料或网页取证时再按需调用：
# <PY> make_video.py stock projects/<name> --query "<英文关键词>" --kind video --count 3 --aggregate --promote
# <PY> make_video.py capture projects/<name> --url "<官方URL>" --name "evidence_01"
<PY> make_video.py plan projects/<name> --pacing curated --aesthetic <已选母版>
```
- `match` 自动生成候选素材总览拼图 **`output/assets_sheet.jpg`**，看这 1 张图完成全部候选素材的质量判断（剔除水印、低清、跑题素材）；
- 将 `storyboard_plan.md` 展示给用户确认或按镜号点菜增删改。

### Step 4：一键合规底稿 + 导演级文案精修
用户确认分镜方向后，先由引擎生成时间轴严丝合缝、三层配比合规、自动附带所选原语精确 Schema 的底稿（若需换其他原语，用 `catalog --schema <id1,id2>` 查精确字段）：
```bash
<PY> make_video.py scaffold projects/<name> --aesthetic <已选母版> --aspect <16:9|9:16> --pacing <档位> --brand "<品牌>"
```
随后在 `projects/<name>/storyboard.json` 中完成**必须的导演级精修**（底稿含 `meta._needs_polish: true`，不精修会被 QA 阻断）：
1. 对照 `output/assets_sheet.jpg`，把 `meta.visual_reviews` 逐条改为真实 1–5 分与画面评语；
2. 精炼每一幕 `scenes[].data` 的标题、金句、对比项、数据与 `chapters`（杜绝照抄整句字幕）；按需微调 `person`、`media_clips`、`subtitle_overrides` 与 `sfx_cues`（需定制外部实录音效可跑 `sfx autofill`）；
3. 若需专属高定镜头，仅新建几十行 `custom_stage.js` + `custom_stage.css`；
4. 全部精修完成后**删除 `meta._needs_polish` 与 `meta._polish_checklist`**。

### Step 5（Gate C）：一键三检预审 + 视觉把关 + 可选 Studio 微调
```bash
<PY> make_video.py preflight projects/<name> --strict
```
- 一步串联 `ledger` + 紧凑 `verify --mode plan`（默认只打印未通过项与画面占比）+ 紧凑 `contact_sheet.jpg`；
- **必须目视检查 `output/contact_sheet.jpg`**：核对排版、遮挡、文字溢出与图文语义同步；仅对疑似问题镜号单独抽看 `output/stills/` 原图；
- 若用户要自行拖动微调字幕/缩放/配色，启动本地可视化工作台：`<PY> make_video.py studio projects/<name>`。

### Step 6：完整渲染 + 剪映草稿 + 8 维验收交付
```bash
<PY> make_video.py render projects/<name> --with-draft --draft-name "<草稿名>" --verify
```
确认 `output/qa_report.json` 达到 `status == "pass"`（0 阻断且综合得分 ≥ 85/100），向用户交付：`output/final.mp4`、`output/assets/stage_clean.mp4`、三路独立音轨 `output/stems/{voice,bgm,sfx}.wav`、`output/contact_sheet.html`、剪映草稿目录与 QA 摘要。

## 3. 按需参考（平时无需通读）

- 美学与导演细节：`docs/aesthetic-bible.md`、`docs/director-playbook.md`
- 多源音效检索与声学质检：`skills/sound/SKILL.md`
- 全量 CLI 参数：`README.md`
