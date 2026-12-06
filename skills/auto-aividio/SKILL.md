---
name: auto-aividio
description: >-
  Use this skill when the user wants to plan, design, edit, produce, or polish a video using either
  (1) the Auto-AiVidio (koubo) three-layer hybrid talking-head pipeline (`make_video.py`: AI 口播剪辑 /
  口播混合制剪辑 / 自动剪口播 / 给口播配 B-roll 和动态信息图 / 导出剪映多轨草稿 / 口播人声降噪与克制音效混音 /
  9:16 竖屏短视频口播), OR (2) the Vibe Motion 3D & beat-synced video pipeline (`vibe.py`: 根据 BGM 做卡点视频 /
  纯音乐无口播动效片 / 3D 画面与 3D 动效宣传片 / AI 创意短片 / AR 景深夹心 60fps 渲染). Enforces mandatory
  pre-action human confirmation gates (plan & style sign-off before coding, preview contact-sheet sign-off
  before final rendering) across both engines.
---

# Auto-AiVidio & Vibe Motion · AI 视频双引擎创作 Skill

适用于 **Antigravity、Claude Code、Codex、Cursor** 等支持终端命令与视觉审片的 AI Agent，覆盖两条生产线：
- **路线 A（口播三层混合制 · `make_video.py`）**：真人出镜 + 分辨率感知自适应画框媒体（自有实录/真视频/2× DPI 网页证据/亚像素静图）+ `stage_fg` 前景排版与可组合动态原语 + 峰值对齐微音效 + 剪映可编辑多轨草稿；
- **路线 B（3D 动效 / 纯 BGM 卡点 / AR 夹心 · `vibe.py`）**：Three.js WebGL 2.0 60fps 确定性锁帧、节拍网格卡点、双面 3D 翻牌/内嵌锁帧视频卡/3D 节点星座、多幅面自适应视口与峰值预滚微音效。

## 0. 前置强制交互红线（最高优先级 · 行动前必问 · 渲染前必审）

> **无论走 `make_video.py` 还是 `vibe.py`，以下两条硬停闸口默认强制生效，严禁跳过！**

1. **严防把“创意委托”误判为“免确认豁免”**：
   - 当用户说“**文案由你来设计**”“**动效你来安排**”“**其他你看着办/高级感拉满**”时，这只是委托你**先独立拟定策划提案**，**绝对不等于跳过确认直接写完并渲染**！
   - **唯一豁免条件**：只有用户原话明确说出“跳过确认 / 不要问我 / 不用发方案和预览图 / 直接渲染出片”时，才允许跳过交互并使用 `--skip-gate`。
2. **硬停闸口 1（动工编码 / 写分镜 JSON 之前 · STOP & WAIT）**：
   - 在生成 `storyboard.json` 或 `film.js` 之前，只做素材/音频/节拍分析（只读与预处理），**然后必须停下来向用户呈报完整策划方案**，内容必须包含：
     - **五轴总控与防锁死声明**（详见 `docs/motion-grammar.md`）：所选**双极性主题**（从 `src/koubo/themes.py` 10 套主题按题材择优，**勿无脑锁死 `saas_violet`**）、画幅比例、**明暗翻转规划（`polarity_plan`）**、所选**品类参考配方及至少 2 条轴的主动偏离说明**（口播线先跑 `lookdev` 并展示 `output/style_preview.jpg`）；
     - **声音与节拍规划**：音频/BGM 段落结构、BPM 与卡点表、EBU R128 响度档位（`viral_explainer` / `editorial_cinema` / `music_showcase`）与动效 SFX 配方计划；
     - **逐幕详细策划表**：每一幕的起止时间码、**五轴取值**（主题明暗 / 自适应画框预设 / 动态排版方式 / 动效原语或 3D 镜头与转场 / SFX 配方）、屏幕主标题文案与底部字幕安排；
   - 优先配合 `ask_question` 聚焦核心审美拍板项，**随后结束当前轮次等待用户回复确认或提出修改意见**。未获用户确认前，**严禁动手写 `film.js` / `storyboard.json` 或启动渲染**。
3. **硬停闸口 2（整片渲染之前 · STOP & WAIT）**：
   - 拿到闸口 1 确认并完成制作后，只运行预览抽帧（`make_video.py preflight` 或 `vibe.py preview`）；
   - 先做 Agent 内部目视自检，修复明显的文字重叠、溢出、配色失衡、低清放大或 3D 穿帮；
   - **必须将最终版预览拼图（`output/contact_sheet.jpg` 或 `output/preview_sheet.jpg`，附关键单帧与 `preview.html` 路径）展示给用户验收，并结束当前轮次等待用户确认**；
   - 严禁在同一轮顺手执行 `render`。两个 CLI 的 `render` 均已内置代码门禁，**只有收到用户明确批准后，才允许加 `--approved` 渲染整片**。

## 1. 定位引擎、解释器与路线选择

- **定位引擎目录 `<ENGINE_DIR>`**：当前目录含 `make_video.py` → 环境变量 `AUTO_AIVIDIO_HOME` → 本技能相对根目录 `../../`。
- **Python 解释器 `<PY>`**：Windows 用 `<ENGINE_DIR>\.venv\Scripts\python.exe`，macOS/Linux 用 `<ENGINE_DIR>/.venv/bin/python`（未初始化先跑 `setup.ps1` / `bash setup.sh`）。
- **路线选择**：
  - 有口播原片/TTS 配音、需要自适应画框 B-roll / 网页取证 / 可组合动态原语 / 剪映多轨草稿 → 走 **路线 A（`make_video.py`）**；
  - 纯 BGM 卡点、无口播动效片、强 3D 画面/WebGL 动效、或 60fps AR 人物景深夹心 → 走 **路线 B（`vibe.py`）**。

---

## 2. 路线 A：口播三层混合制端到端 SOP（`make_video.py`）

### 质量红线与低耗铁律
1. **三层混合制配比（无 60 秒豁免）**：真人出镜 20%–30%（纯配音设 `meta.no_presenter: true`）+ 自有实录/真视频/高清摄影/少量网页证据 40%–50% + 动态信息图 20%–30%；纯代码硬上限：长片 ≥ 60s ≤ 55%（真视频 ≥ 15%），短片 20–59s ≤ 60%（建议 ≤ 55%，真视频 ≥ 12%）；网页证据建议 ≤ 22%（硬上限 35%）；30–59s 聚焦 4–6 套核心组件（非相邻复用，单一原语占比 ≤ 30%）。
2. **分辨率感知自适应画框（彻底告别低清全屏糊图）**：
   - 所有媒体默认设 `layout: "auto"`、`frame: "auto"`（自动落在 `24%–46%` 面积带，放大硬上限 **`≤ 1.25×`**，竖屏自动路由 `device_phone`）；
   - 需要“框内流动视频/实拍 + 框内胶囊或框外精细排版”时，使用 `scene.layer: "media_sandwich"` + `framed_media_callout`（通过 `stage_fg` 通道将文字清晰叠于前景）；
   - 仅原生高分实拍（显式 `allow_fullbleed: true`）或显式降权的背景氛围层（`layout: "ambient_bg"`，`blur ≥ 10`）才允许铺满全屏；
   - 画框内静图走 PIL 亚像素推镜（默认 `0.8%/s`，含推镜放大仍 `≤ 1.25×`）。
3. **反锁死 + 防复用 + 轻量插件**：按 `docs/motion-grammar.md` 从 10 套双极性主题择优选型并规划明暗翻转（≥ 45s 至少 1 次，≥ 100s 至少 2 次）；`meta.visual_reviews` 逐条填真实 1–5 分；定制镜头仅写轻量 `custom_stage.js`（`window.KouboStage.registerRenderer`，仅读 `--t-*` 令牌），严禁拷贝 `templates/stage.html`。
4. **声音先于画面 + 真实 BGM**：SFX 交给 12 项 `audio.RECIPES` 自动按原语锚点推导或使用 `align: "peak"` + `lead_ms: -5..-47ms`（字段用 `gain` 而非 `volume`，依托 39 槽实录 CC0/Mixkit Foley）；确认 `assets/audio/custom/` 8 首真实多段编曲 BGM 就位（详见 `skills/sound/SKILL.md`）。
5. **低耗防呆铁律**：**禁止整读 `templates/stage.html`**（查总数用 `catalog --count`，查字段用 `catalog --schema <id1,id2>`）；**禁止整读 `transcript.json`**（用 `brief`）；审素材先看 `output/assets_sheet.jpg`，审镜先看 `output/contact_sheet.jpg`。

### 执行步骤
1. **Step 1 · 极速建基 + 单屏速览**
   ```bash
   <PY> make_video.py prep projects/<name> --srt "<字幕.srt>"
   # 或毛坯原片：<PY> make_video.py prep projects/<name> --noise-db=-32dB --hotwords "品牌词,术语"
   <PY> make_video.py brief projects/<name>
   ```
2. **Step 2 · 【硬停闸口 1A】真实内容风格预演图 + 五轴总控拍板**
   ```bash
   <PY> make_video.py lookdev projects/<name> [--aspect 16:9|9:16] [--themes <t1,t2,t3>] [--ref "<对标视频或截图>"]
   ```
   展示 `output/style_preview.jpg`，呈报五轴总控（推荐主题、明暗翻转规划、参考配方及 ≥2 轴偏离方案、画幅、响度档位与露脸策略），用 `ask_question` 确认。**STOP 并等待用户回复后再进下一步。**
3. **Step 3 · 【硬停闸口 1B】素材匹配 + 分镜方案确认**
   ```bash
   <PY> make_video.py match projects/<name> --own-dir "<自有素材目录>" --pacing curated
   <PY> make_video.py plan projects/<name> --pacing curated --aesthetic <已选主题>
   ```
   先目视检查 `output/assets_sheet.jpg` 剔除劣质/低清素材，再将含五轴安排与 SFX 配方的可读分镜方案 `storyboard_plan.md` 与 `assets_sheet.jpg` 发给用户确认或按镜号增删改。**STOP 并等待用户拍板。**
4. **Step 4 · 一键合规底稿 + 导演级精修**
   ```bash
   <PY> make_video.py scaffold projects/<name> --aesthetic <已选主题> --aspect <16:9|9:16> --pacing <档位> --brand "<品牌>"
   ```
   用 `catalog --schema <id1,id2>` 核对所选原语（含 7 大新原语 `kinetic_stamp_pop`、`card_stack_3d`、`card_flip_reveal`、`framed_media_callout`、`parallax_wall_hero`、`timeline_graph_flow`、`asymmetric_focus_morph`）精确字段；在 `projects/<name>/storyboard.json` 完成 `meta.visual_reviews` 真实打分、精炼 `scenes[].data`、转场与 `sfx_cues` 并删除 `meta._needs_polish` / `meta._polish_checklist`。
5. **Step 5 · 【硬停闸口 2】一键预审 + 多主题抗锁死自检 + 预览接触表交用户验收**
   ```bash
   <PY> make_video.py preflight projects/<name> --strict
   # 可选多主题验证（确认无硬编码色与模板锁死）：
   # <PY> make_video.py preflight projects/<name> --themes <主题1>,<主题2>,<主题3>
   ```
   先目视检查 `output/contact_sheet.jpg` 并修复遮挡、溢出或媒体放大告警，随后**向用户展示 `output/contact_sheet.jpg`（可选启动 `studio` 微调）并 STOP 等待用户明确批准渲染**。
6. **Step 6 · 获批后完整渲染 + 剪映草稿 + 全维验收交付**
   ```bash
   <PY> make_video.py render projects/<name> --with-draft --draft-name "<草稿名>" --verify --approved
   ```
   确认 `output/qa_report.json` 达到 `status == "pass"`（综合得分 ≥ 85/100，且媒体清晰度与音频门禁无 fail），交付成片、纯净舞台轨、三路音轨 `stems/`、接触表、署名文件 `output/credits.txt` 与剪映草稿完整路径。

---

## 3. 路线 B：3D 动效 / 纯 BGM 卡点 / AR 夹心 SOP（`vibe.py`）

1. **Step 1 · 音频/BGM/素材深度分析（只读分析，不写视频代码）**
   - 若有真人原片：运行 `<PY> vibe.py analyze projects/<name> --input "<原片.mp4>"`，读取 `timeline.json`（含 `bpm` / `beats` / `downbeats` / `bgm_sections`）与 `cues_sheet.jpg`。
   - 若为纯 BGM 卡点片（无口播）：先分析音频起止边界、BPM、强弱拍网格与情绪段落，**暂不编写 `film.js`**。
2. **Step 2 · 【硬停闸口 1】输出完整五轴策划方案，先问用户确认再动工！**
   将完整策划案写入 `projects/<name>/plan.md` 并直接呈现给用户，内容必须清晰包含：
   - **视觉总控与防锁死声明**：画幅（默认 16:9，支持 9:16 / 3:4 自适应视口）、所选 `VibeKit` 双极性主题与明暗翻转规划、参考配方及 ≥2 轴偏离说明、字体体系与字幕样式；
   - **音乐与卡点结构**：音频裁剪区间、BPM 与小节分段表（Intro / Verse / Breakdown / Chorus / Outro）；
   - **逐幕分镜与 3D 动效策划表**：每一幕的时间码、五轴取值（含核心 3D 积木如 `createFlipCardMesh` / `createFramedMediaCard` / `createKineticText` / `createNodeGraph`）、屏幕文案、底部字幕与峰值对齐微音效点。
   - **动作要求**：用 `ask_question`（或明确选项）请用户确认视觉方向、文案语气、3D 镜头密度与增删项，**立即结束本轮等待用户拍板**。未收到确认前，**严禁创建 `film.js` 或开始渲染**。
3. **Step 3 · 按确认方案制作 `film.js` + 渲染关键帧预览拼图**
   - 收到用户确认后，调用 `VibeKit.applyTheme(id, polarity)` 与共享积木编写 `projects/<name>/film.js`（纯 BGM 片设 `audioMode: "bgm_direct"` 与 `bgmFile`，SFX 支持 `align: "peak"` + `lead_ms`）；
   - 运行关键帧预览抽帧覆盖全片所有重要幕与转场点：
     ```bash
     <PY> vibe.py preview projects/<name> --times "<覆盖全片各幕的关键时间点>"
     ```
4. **Step 4 · 【硬停闸口 2】自检精修 + 发预览拼图给用户验收**
   - Agent 先目视检查 `output/preview_sheet.jpg` 及关键单帧 `output/stills/*.png`，修完明显排版重叠、文字对比度、边距穿帮问题并重新跑 `preview`；
   - **必须将最新 `output/preview_sheet.jpg`（及典型高清单帧、可实时拖动预览的 `projects/<name>/preview.html` 路径）展示给用户，并 STOP 等待用户确认是否修改或批准渲染**。
5. **Step 5 · 获用户明确批准后，60fps 锁帧渲染交付**
   ```bash
   <PY> vibe.py render projects/<name> --fps 60 --workers 4 --approved
   ```
   渲染完成后校验成片规格（分辨率/帧率/时长/响度），交付 `output/final.mp4`、`output/master_audio.wav`、`output/preview_sheet.jpg` 与 `preview.html` 完整路径。

## 4. 按需参考（平时无需通读）

- 五轴动效语法与 6 大参考配方：`docs/motion-grammar.md`
- 审美标准与 10 套双极性主题：`docs/aesthetic-bible.md`、`src/koubo/themes.py`
- 导演逻辑与留存编排：`docs/director-playbook.md`
- 3D 引擎积木说明：`vibe/README.md`、`vibe/vibe_kit.js`
- 峰值对齐音效、多源检索与声学质检：`skills/sound/SKILL.md`
- 全量 CLI 参数：`README.md`
