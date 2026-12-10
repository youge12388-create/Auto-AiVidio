---
name: auto-aividio
description: >-
  Use this skill when the user wants to plan, design, edit, produce, or polish a video using either
  (1) the Auto-AiVidio (koubo) template-free free-canvas hybrid talking-head pipeline (`make_video.py`: AI 口播剪辑 /
  口播混合制剪辑 / 自动剪口播 / 像小Lin说、何同学、影视飓风那样剪 / 挂词卡点与节奏规划 / 录前出剪辑计划与素材清单 /
  AI 按文案和素材自由原创设计画面与动效 / 给口播配实拍 B-roll 和定制可视化 / 导出剪映多轨草稿 / 9:16 竖屏口播),
  OR (2) the Vibe Motion 3D & beat-synced video pipeline (`vibe.py`: 根据 BGM 做卡点视频 /
  纯音乐无口播动效片 / 3D 画面与 3D 动效宣传片 / AI 创意短片 / AR 景深夹心 60fps 渲染). Enforces mandatory
  pre-action human confirmation gates (concept & storyboard sign-off before production, preview contact-sheet sign-off
  before final rendering) and empirical editing-craft rules across both engines.
---

# Auto-AiVidio & Vibe Motion · 零模板自由画布 AI 视频创作 Skill

适用于 **Antigravity、Claude Code、Codex、Cursor** 等支持终端命令与视觉审片的 AI Agent，覆盖三条协同生产线：
- **路线 A（口播三层混合制 × 零模板自由画布 · `make_video.py`）**：真人出镜/画中画/AR 夹心 + 高清自有实录/真视频/2× DPI 网页证据/亚像素推镜素材 + **AI 根据每片文案与素材从零原创的自由画布画面（HTML/CSS/SVG/Canvas/Three.js/单幕独立 HTML/Lottie/Manim/文生图）** + 峰值对齐实录音效 + 剪映多轨草稿；
- **路线 B（3D 动效 / 纯 BGM 卡点 / AR 夹心 · `vibe.py`）**：Three.js WebGL 2.0 60fps 确定性锁帧、自由光影材质与节拍网格卡点、AR 人物景深夹心；
- **云端高定 3D 光追增强（`make_video.py cloud3d`）**：当片头钩子、重磅概念特写需要电影级物理光影、折射玻璃或透明底高定标题叠层时，通过云端 Colab GPU 跑 Blender 4.2 Cycles OptiX 先出 3 帧预览审片，获批后输出全屏 MP4 或透明 ProRes 4444 MOV 自动归档至 `assets/own/` 汇入路线 A/B 与剪映草稿（渲染后自动关机）。

---

## 0. 最高创作铁律：彻底告别模板，把审美与原创力拉满

> **本系统已彻底拆除旧固定模板与固定背景色体系。禁止任何“选固定皮肤、套固定卡片模板、强加顶部栏”的流水线思维！**

1. **从文案与真实素材里“长出”画面**：
   - 画布 `templates/canvas_stage.html` 默认 100% 纯透明、无默认背景色、无顶栏、无主题色锁死；
   - 开工前先通读文案、观察出镜人物画面与实拍素材色温（跑 `make_video.py lookdev projects/<name>` 拿素材色温档案），为本片量身原创一套独一无二的**美术世界观**：背景氛围与材质（实拍虚化、电影颗粒、纸张肌理、光影梯度、深空微粒、建筑留白、拟真交互空间或纯透明叠在实拍上）、色彩配比、字阶反差、构图秩序与动效物理手感。
2. **一幕一画，拒绝千篇一律的方块卡片**：
   - 根据每一句口播的**视觉隐喻**（对比、递进、拆解、时间、因果、反差、数据冲击、真实界面还原）自由作画：
     - **主力载体**：在项目目录直接编写 `scenes.js` + `scenes.css`（用 `KouboCanvas.defineScene("s01", (ctx) => ...)`），或为单幕挂载独立 `scenes/sXX.html`；
     - **自由技术栈**：原生 HTML/CSS、精细手绘感/几何感 SVG 矢量图与路径生长动画、Canvas 2D 流体/粒子/声波、Three.js 3D 空间、离线 Lottie、Manim 原理动画、文生图定制主视觉、Cloud3D 光追；
     - **确定性时间铁律**：每一帧画面都必须是 `ctx.localT` / `ctx.t` 的纯函数（搭配 `KouboCanvas.math.spring` / 缓动函数），**严禁使用 `setTimeout` / `requestAnimationFrame` 累加状态 / `Date.now()`**。
3. **对用户沟通一律说大白话、交付极简无噪音**：
   - 本手册中的命令行、JSON 字段、脚本名仅供 AI 在后台执行；
   - **向用户讲解创意、呈报策划、展示预览或汇报进度时，必须用直白生动的中文**，讲清“画面打算长什么样、颜色和氛围为什么这样定、这里为什么切镜头”，**绝不贴终端命令、参数名或一堆过程文件路径**（除非用户主动索要）；
   - **路径只给核心交付物**：定调阶段只给概念预演图路径，审片阶段只给接触表预览图路径，最终出片默认只给成片视频完整路径（用户明确要进剪映二次编辑时再补剪映草稿路径）。
4. **双硬停人工确认红线（严禁偷跑，覆盖 `make_video.py` 与 `vibe.py`）**：
   - **严防把“创意委托”误判为“免确认豁免”**：“文案你设计 / 画面你自由发挥 / 高级感拉满”只是委托你**先拟定原创提案**，绝不等于跳过确认！只有用户原话明确说出“跳过确认 / 不要问我 / 不用发预览 / 直接渲染出片”时，才允许免停并加 `--skip-gate`。
   - **硬停闸口 1（动工制作整片前 · STOP & WAIT）**：分析完原片/素材/BGM 后，先设计 2–3 套截然不同的**原创视觉概念样帧**（渲染拼成 `output/style_preview.jpg`），并呈报完整策划方案（原创美术方向、剪辑节奏预设、音乐与音效规划、逐幕构图与文案设想，标注挂靠词与留白句），用 `ask_question` 请用户拍板，**随后立刻结束当前轮次等待确认**。未获确认前，严禁开始制作全片 `scenes.js` / `film.js` 或渲染。
   - **硬停闸口 2（渲染整片前 · STOP & WAIT）**：完成全部自由画面编写后，先运行 `preflight` / `preview` 产出接触表并做 AI 内部目视自检，修完所有文字溢出、遮挡、对比度失衡、JS 报错或素材放大告警；随后**将最终预览图（`output/contact_sheet.jpg` 或 `output/preview_sheet.jpg`）发给用户验收并 STOP 等待明确批准**。收到批准后才允许加 `--approved` 渲染整片。

---

## 1. 定位引擎、解释器与路线选择

- **定位引擎目录 `<ENGINE_DIR>`**：当前目录含 `make_video.py` → 环境变量 `AUTO_AIVIDIO_HOME` → 本技能相对根目录 `../../`。
- **Python 解释器 `<PY>`**：Windows 用 `<ENGINE_DIR>\.venv\Scripts\python.exe`，macOS/Linux 用 `<ENGINE_DIR>/.venv/bin/python`。
- **路线选择**：
  - 有口播原片 / TTS 配音、需要真人出镜 + 实拍 B-roll + AI 原创自由动态画面 + 剪映草稿 → **路线 A（`make_video.py`）**；
  - 纯 BGM 卡点、强 3D WebGL 动效短片或 60fps AR 人物景深夹心 → **路线 B（`vibe.py`）**。

---

## 2. 路线 A：口播三层混合制 × 自由画布 SOP（`make_video.py`）

### 质量与工程底线
1. **三层混合制与真实影像优先**：真人出镜 20%–30%（纯配音设 `meta.no_presenter: true`）+ 自有实录/高清真视频/摄影/少量网页证据 40%–50% + AI 原创动态画面 20%–30%；纯代码硬上限：长片 ≥ 60s ≤ 55%（真视频 ≥ 15%），短片 20–59s ≤ 60%（建议 ≤ 55%，真视频 ≥ 12%）；网页证据建议 ≤ 22%（硬上限 35%）；无贴题高清真视频时优先用文生图生成专属定制视觉图（配亚像素缓推）或自由原创画面/Cloud3D，严禁老空镜硬凑。
2. **清晰度护栏 × 自由叠合**：非 `ambient_bg` 媒体放大硬上限 **`≤ 1.25×`**（低清/跨幅面/截图用 `layout: "auto"`, `frame: "auto"`，竖图进横屏路由 `device_phone`）；原生透明通道素材（Blender ProRes 4444 `.mov` / Manim `.mov` / 透明 `.png`）自动保留 Alpha；`hetongxue`/`mediastorm` 拿到原生 ≥ 1080p 实拍允许裸全屏直出（`layout: "full"`, `allow_fullbleed: true`, `frame: "none"`）；画框与字幕配色由 `meta.palette` / `meta.subtitle` / `clip.palette` 自由设定；自由画布代码可用 `ctx.mediaBox` 精确对齐实拍边框做 `layer: "media_sandwich"` / `"over_person"` / `"ar_sandwich"` 透明前景排版；需要把画面突然平移放大看清细节时，按需调用 `camera_track` / `scene.focus_zooms`。
3. **剪辑节奏铁律（详见 `skills/editing-craft/SKILL.md`）**：先定节奏基准（`xiaolin` / `hetongxue` / `mediastorm` / `koubo_pip`）；72%–91% 的剪辑挂在具体实体词/数字/转折词上，严禁每行字幕翻页 PPT；停顿后词早 `~120ms` 切进停顿、句中词卡 Whisper 开口 `~0ms`；换镜 87%–95% 用硬切、80%–90% 低能量；字/图停留 `≥ 1.0s`，最后动作离下一刀 `≥ 0.5s`；登记 `no_edit` 留白句与每刀 `why`；粗剪接缝帧级掩盖；口播提速（1.03–1.10×）只能前置加速人声与时间轴。
4. **声音与峰值对齐微音效**：优先用 `assets/audio/custom/` 8 首真实 BGM + 39 槽实录 Foley 微音效（`align: "peak"` + `lead_ms`，字段用 `gain`）+ EBU R128 母带，**切回主讲默认不加音效**（详见 `skills/sound/SKILL.md`）。

### 执行步骤
1. **Step 1 · 建基 + 字幕对齐 + 素材盘点**
   ```bash
   <PY> make_video.py prep projects/<name> --srt "<字幕.srt>"
   # 或毛坯原片：<PY> make_video.py prep projects/<name> --noise-db=-32dB --hotwords "品牌词,术语"
   # 纯文案配音：<PY> make_video.py tts generate projects/<name> --script projects/<name>/script.md --voice yunzhou --no-presenter
   <PY> make_video.py match projects/<name> --own-dir "<自有素材目录>" --pacing curated
   <PY> make_video.py brief projects/<name>
   <PY> make_video.py lookdev projects/<name>
   ```
   读 `brief` 的字幕与 `output/lookdev/material_brief.json` 的真实素材色温档案，并目视检查 `output/assets_sheet.jpg` 剔除低质或不贴题素材。
2. **Step 2 · 【硬停闸口 1】原创视觉概念样帧对比 + 完整策划案拍板**
   - 根据本片文案语境、情绪与真实素材主色，**AI 独立创作 2–3 套风格迥异的原创概念样帧 HTML**（写入 `projects/<name>/lookdev_concepts/dir_a.html`, `dir_b.html`, `dir_c.html`——切忌敷衍换色，要真正拉开构图秩序、光影材质、排版气质与空间层次差距！）；
   - 渲染对比预演图：
     ```bash
     <PY> make_video.py lookdev projects/<name> --concepts lookdev_concepts/dir_a.html,lookdev_concepts/dir_b.html,lookdev_concepts/dir_c.html --aspect 16:9
     ```
   - 先自己目视检查 `output/style_preview.jpg` 确保概念样帧品质惊艳、无溢出；再用通俗大白话向用户呈报 `output/style_preview.jpg`、原创美术方向、剪辑节奏、音乐音效和逐幕画面构思，并用 `ask_question` 请用户拍板。**STOP 并等待用户回复！**
3. **Step 3 · 生成纯时间轴骨架 + 逐幕自由原创画面制作**
   - 如为精剪长片，可先用 `editplan resolve` 精确解析挂词帧号与停顿吸附：
     ```bash
     <PY> make_video.py editplan resolve projects/<name> --plan projects/<name>/edit_plan.json
     ```
   - 生成纯时间轴与高清素材占位底稿及空白 `scenes.js` / `scenes.css`：
     ```bash
     <PY> make_video.py scaffold projects/<name> --aspect 16:9 --pacing curated --editing-style <节奏预设>
     ```
   - **核心创作阶段**：基于用户拍板的视觉方向，在 `projects/<name>/scenes.js` & `scenes.css`（或单幕独立 `scenes/sXX.html`）中**为每一幕量身编写高质量自由画面代码**（充分利用 `KouboCanvas` 的数学弹簧、SVG 路径动画、Canvas/Three.js、`ctx.mediaBox` 实拍坐标对齐、Lottie、Manim、文生图与 Cloud3D），同时在 `storyboard.json` 中完善 `meta.art_direction`、`meta.palette`、`meta.subtitle` 自由配色、`meta.visual_reviews` 真实审片打分与 `sfx_cues`，完成后删除 `_needs_polish`。
4. **Step 4 · 【硬停闸口 2】一键物理预审 + 全片接触表交用户验收**
   ```bash
   <PY> make_video.py preflight projects/<name> --strict
   <PY> make_video.py editplan check projects/<name> --style <节奏预设>
   ```
   先 AI 内部目视检查 `output/contact_sheet.jpg`（发现疑似穿帮、裁切、文字溢出、对比度不足或色彩杂乱立即修代码重跑 `preflight`），确认达到发布级审美后再**展示 `output/contact_sheet.jpg` 并 STOP 等待用户明确批准渲染**。
5. **Step 5 · 获批后完整渲染 + 剪映草稿 + 极简交付**
   ```bash
   <PY> make_video.py render projects/<name> --with-draft --draft-name "<草稿名>" --verify --approved
   ```
   确认 `output/qa_report.json` 通过后，**默认只向用户交付最终成片视频的完整本地路径**（用户明确要求进剪映二次编辑时再补剪映草稿路径）。

---

## 3. 路线 B：3D 动效 / 纯 BGM 卡点 / AR 夹心 SOP（`vibe.py`）

1. **Step 1 · 音频/BGM/素材深度分析（只读，不写视频代码）**
   - 运行 `<PY> vibe.py analyze projects/<name> --input "<原片.mp4 或 音乐.mp3/.wav>"`，分析 BPM、节拍与乐段结构。
2. **Step 2 · 【硬停闸口 1】原创美术与 3D 镜头策划确认**
   - 输出完整原创视觉方向（自由色彩光影方案、绝不套固定主题包）、音乐卡点分段与逐幕 3D 镜头/文案设计，用 `ask_question` 确认，**STOP 等待用户拍板**。
3. **Step 3 · 自由编写 `projects/<name>/film.js` + 渲染关键帧预览拼图**
   - 直接按确认的原创配色与光影配方调用 `VibeKit` 3D 积木（如 `applyTheme({ bg, ink, accent, ... })`、`applyCameraMove`、`applyLightingPreset`、自定义 Three.js 几何与着色器）编写 `film.js`；
   - 运行 `<PY> vibe.py preview projects/<name> --times "<覆盖各幕关键时间点>"`。
4. **Step 4 · 【硬停闸口 2】AI 目视自检精修 + 发 `output/preview_sheet.jpg` 给用户验收并 STOP**。
5. **Step 5 · 获用户明确批准后，60fps 锁帧渲染交付**
   ```bash
   <PY> vibe.py render projects/<name> --fps 60 --workers 4 --approved
   ```
   默认只向用户交付最终成片 `output/final.mp4` 完整路径。

---

## 4. 按需参考

- 口播剪辑决策与节奏统计：`skills/editing-craft/SKILL.md`
- 原创电影级与平面视觉审美指导：`docs/aesthetic-bible.md`
- 导演叙事与留存编排：`docs/director-playbook.md`
- 3D 引擎积木参考：`vibe/README.md`、`vibe/vibe_kit.js`
- 峰值对齐音效与多源检索：`skills/sound/SKILL.md`
