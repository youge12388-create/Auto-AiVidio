---
name: auto-aividio
description: >-
  使用 make_video.py 端到端规划、制作、质检并交付零模板自由画布口播视频（涵盖纯文案配音起步、
  真人实拍/录屏混剪、概念样图定调、声画同步导演画面稿、四道铁闸验收、导出剪映草稿）。
  仅在推进完整制片流程或调度各阶段时加载；细粒度剪辑节奏、自由画布编码与画后声音精修分别路由至对应专项技能。
---

# Auto-AiVidio · 端到端制片总控 SOP

本技能只负责**6 步制片主流程与闸口衔接**。各阶段专业决策分别委托给：
- 剪辑节奏与挂词 → `skills/editing-craft/SKILL.md`
- 画面构图、聚焦与 `scenes.js` 编写 → `skills/visual-attention/SKILL.md`（真实 API 查 `skills/visual-attention/references/canvas-api.md`）
- 画后声音精修 → `skills/sound/SKILL.md`

Python 解释器 `<PY>`：Windows 用 `.venv\Scripts\python.exe`，macOS/Linux 用 `.venv/bin/python`。

---

## Step 0 · 纯文本起步：先交「句首括号逐字稿」（停下确认）

当用户直接给纯口播文本时，**禁止直接跳过做分镜或只给提纲**：
1. **原样保留用户全部逐字稿（一字不漏）**；
2. 在**每一句开头**加括号写齐 3 要素（可用黑话编号）：
   - **动画先行**：句子刚开口画面怎么提前铺垫；
   - **视觉中心落点**：核心词/数字提前起跑，在吐字毫秒精准落到屏幕正中央；
   - **落点清场 + 手感**：核心砸落瞬间其余铺垫退暗/消失，写明物理手感（如快出慢停、3 帧盖章弹簧、落定纹丝不动）。

> **正例**
> `（动画先行：“最贵”与“最便宜”两项依次从左到右错峰滑入；说到「二十倍」瞬间，超大字“20×”提前起跑、以3帧盖章弹簧精准砸落正中央，其余铺垫瞬间清场消失，落定后纹丝不动留阅读窗）WorkBuddy 里最贵的模型和最便宜的，消耗差了二十倍，该怎么用才最有性价比？`
>
> **错例**
> `【第1幕：对比模型价格差异，弹出20倍大字】`（漏掉原话、无动画先行、无落点清场）。

等用户确认或改顺后，原样存为 `projects/<name>/script.md`（`tts generate` 会自动剔除括号只读纯口播，`script init` 会自动提取括号意图）。

---

## Step 1 · 建基 + 语音骨架 + 素材盘点

```powershell
# A. 已有原片（配 SRT 或热词转写）
<PY> make_video.py prep projects/<name> --srt "<字幕.srt>"
# 或毛坯原片：<PY> make_video.py prep projects/<name> --noise-db=-32dB --hotwords "品牌词,术语"

# B. 纯文案配音（自动产 voice_master.wav + subtitles.json + speech_skeleton.json）
<PY> make_video.py tts generate projects/<name> --script projects/<name>/script.md --voice yunzhou --no-presenter

# 素材匹配、轻量速览与色温档案
<PY> make_video.py match projects/<name> --own-dir "<自有素材目录>" --pacing curated
<PY> make_video.py brief projects/<name>
<PY> make_video.py lookdev projects/<name>
```

- 目视核查 `output/assets_sheet.jpg` 剔除糊图与不贴题素材。
- **宁缺毋滥**：全片默认有实拍空镜与新素材增量门禁。若发现缺高度贴题的实拍空镜，**立刻在此阶段向用户预警**（补素材、调讲法，或经用户明确同意后再设 `meta.broll_waiver`），严禁塞无关的敲键盘/航拍旧空镜凑数。

---

## Step 2 · 写《声画同步导演画面稿》+ 原创概念样图 →【硬停闸口 1】

1. 查词典定位视觉黑话与流派：`<PY> make_video.py lexicon --suggest-for "<开篇句>"`。
2. 生成带语音锚点的画面稿初稿：`<PY> make_video.py script init projects/<name> --pacing curated --editing-style <xiaolin|hetongxue|mediastorm|koubo_pip>`。
3. 逐幕写实 `visual_script.json`：
   - 先走审美世界观与四步动态决策树（详见 `docs/aesthetic-bible.md`），写清 `art_direction`、`style_contract`、每幕 `visual_vision`、`anchor_word`、`speech_cues`、`asset_needs`、`why` 与 `no_edit`；
   - 按 `skills/visual-attention/SKILL.md` 为开场幕及 ≥30% 关键幕填实 `attention`；纯配音设 `meta.no_presenter: true`；
   - 此时只在 `audio_skeleton` 定 BGM 风格、响度档位与金句留白，`speech_cues[].sfx` 留空（画后再精修）；
   - 删除 `_draft`，跑 `<PY> make_video.py script validate projects/<name>` 至 **0 错**。
4. 独立创作 **2–3 套构图、光影、材质真正拉开差距**的概念样帧 HTML（写入 `projects/<name>/lookdev_concepts/dir_a.html` 等，忌同版式换色），渲染对比图：
   ```powershell
   <PY> make_video.py lookdev projects/<name> --concepts lookdev_concepts/dir_a.html,lookdev_concepts/dir_b.html,lookdev_concepts/dir_c.html --aspect 16:9
   ```
5. 自己先看 `output/style_preview.jpg` 确认品质，再用**大白话**呈报样图、美术方向、剪辑节奏、实拍缺口（如有）与逐幕构想，用 `ask_question` 请用户拍板。**立即停止当前轮次等待回复。**

---

## Step 3 · 编译骨架 + 逐幕自由作画

用户拍板后执行：
```powershell
# 先解算挂词帧号、粗剪接缝与 overlay/host/camera/no_edit，再编译画面稿融合进 storyboard
<PY> make_video.py editplan resolve projects/<name> --plan projects/<name>/edit_plan.json
<PY> make_video.py script compile projects/<name> --strict
<PY> make_video.py scaffold projects/<name> --aspect 16:9 --pacing curated --editing-style <节奏预设>
```

- 按 `skills/visual-attention/SKILL.md` 与 `skills/visual-attention/references/canvas-api.md` 在 `scenes.js` / `scenes.css`（或单幕独立 HTML）中逐幕编写原创画面。
- **关键防呆**：
  - 幕内每个核心变化都要绑 `ctx.cueRaw` / `ctx.cue` / `ctx.cueSpan`，严禁全片只放 1 处敷衍门禁；
  - 纯配音片同时确认 `meta.no_presenter: true` 与 `person: [{t: 0, mode: "hidden"}]`；
  - 完成后删除 `storyboard.json` 中的 `_needs_polish`。

---

## Step 4 · 物理预审 + 四道铁闸 + 画后声音精修 →【硬停闸口 2】

### 4A · 画面预审与独立盲审（全绿后画面定型）
```powershell
<PY> make_video.py preflight projects/<name> --strict
# 重点开场/转折可抽 3 秒原声动态短片复核：
# <PY> make_video.py preflight projects/<name> --motion-at 3.5 --strict
<PY> make_video.py editplan check projects/<name> --style <节奏预设>
```
- 先看 `output/contact_sheet.jpg`、`output/mobile_thumb_check.jpg`、`output/payoff_audit_sheet.jpg` 排查叠字、空洞、滞后与连续同构卡片，修完重跑 `preflight`。
- **独立盲审（防自评作弊）**：派**独立审片子 Agent**（或严格切换独立批评视角，仅基于实帧接触表、手机缩略图、验货单与 `motion_profile.png` 逐帧举证打分）产出 `output/blind_review.json`，随后跑：
  ```powershell
  <PY> make_video.py accept projects/<name> --strict
  ```
  任一铁闸阻断必须改代码复验至全过。

### 4B · 画后声音精修（详见 `skills/sound/SKILL.md`）
```powershell
<PY> make_video.py sound brief projects/<name>
# 看图配 storyboard.json 的 audio.sfx_cues 后运行：
<PY> make_video.py sound polish projects/<name> --strict
```
- 9 项音频门禁全绿后，将 `output/contact_sheet.jpg` 与 3–5 行大白话声音摘要呈报用户。**立即停止当前轮次等待批准。**

---

## Step 5 · 获批渲染与极简交付

```powershell
<PY> make_video.py render projects/<name> --with-draft --draft-name "<草稿名>" --verify --approved
```
- 核对 `output/qa_report.json` 无阻断后，默认**只向用户交付 `output/final.mp4` 完整路径**（用户要进剪映二次编辑时再补剪映草稿路径）。
