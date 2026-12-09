---
name: auto-aividio
description: >-
  Use this skill when the user wants to plan, design, edit, produce, or polish a video using either
  (1) the Auto-AiVidio (koubo) three-layer hybrid talking-head pipeline (`make_video.py`: AI 口播剪辑 /
  口播混合制剪辑 / 自动剪口播 / 像小Lin说、何同学、影视飓风那样剪 / 挂词卡点与节奏规划 / 录前出剪辑计划与素材清单 /
  给口播配 B-roll 和动态信息图 / 导出剪映多轨草稿 / 口播人声降噪与克制音效混音 / 9:16 竖屏短视频口播),
  OR (2) the Vibe Motion 3D & beat-synced video pipeline (`vibe.py`: 根据 BGM 做卡点视频 /
  纯音乐无口播动效片 / 3D 画面与 3D 动效宣传片 / AI 创意短片 / AR 景深夹心 60fps 渲染). Enforces mandatory
  pre-action human confirmation gates (plan & style sign-off before coding, preview contact-sheet sign-off
  before final rendering) and empirical editing-craft rules across both engines.
---

# Auto-AiVidio & Vibe Motion · AI 视频双引擎创作 Skill

适用于 **Antigravity、Claude Code、Codex、Cursor** 等支持终端命令与视觉审片的 AI Agent，覆盖两条生产线：
- **路线 A（口播三层混合制 · `make_video.py`）**：真人出镜 + 分辨率感知自适应画框媒体（自有实录/真视频/2× DPI 网页证据/亚像素静图）+ `stage_fg` 前景排版与可组合动态原语 + 峰值对齐微音效 + 剪映可编辑多轨草稿；
- **路线 B（3D 动效 / 纯 BGM 卡点 / AR 夹心 · `vibe.py`）**：Three.js WebGL 2.0 60fps 确定性锁帧、节拍网格卡点、双面 3D 翻牌/内嵌锁帧视频卡/3D 节点星座、多幅面自适应视口与峰值预滚微音效；
- **云端高定 3D 光追增强（`make_video.py cloud3d`）**：当片头钩子、核心数据大屏、重磅产品/概念特写需要真物理光影、拉丝金属倒角、折射水晶玻璃或透明底高定标题叠层（超越浏览器 WebGL 质感）时，通过 `make_video.py cloud3d preview` 在云端 Colab GPU 跑 Blender 4.2 Cycles OptiX 渲染 3 关键帧预览拼图交用户验收，获批后再用 `cloud3d render --approved` 输出全屏高清 MP4 或透明通道 ProRes 4444 MOV 自动归档至 `projects/<name>/assets/own/` 汇入路线 A/B 与剪映草稿（默认渲染结束自动关机释放算力）。

## 0. 前置强制交互红线（最高优先级 · 行动前必问 · 渲染前必审）

> **无论走 `make_video.py` 还是 `vibe.py`，以下两条硬停闸口默认强制生效，严禁跳过！**

1. **对用户沟通一律说大白话、交付极简无噪音**：
   - 本手册中的命令行、`storyboard.json` 字段、英文原语 ID、英文参数名，以及 `transcript.json`、`words_estimated.json`、`cut.mp4`、`projects/<name>/...` 等内部过程文件名和目录模板，仅供 AI 在后台自己执行；
   - **向用户讲解流程、呈报策划案、展示预览图或汇报进度时，必须用通俗易懂的中文大白话**，说清“画面长什么样、这里为什么这么剪、需要你决定什么”，**不要贴终端命令、参数标志、英文代号或一堆内部文件名**（除非用户主动索要）；
   - **文件路径只给核心交付物**：预览验收阶段只给预览图路径，最终出片默认只给成片视频路径（用户明确要进剪映二次编辑时再补剪映草稿路径）；分轨、纯净舞台轨、接触表、署名、JSON、HTML 等附属或过程文件留在目录备用，绝不主动刷屏罗列。
2. **严防把“创意委托”误判为“免确认豁免”**：
   - 当用户说“**文案由你来设计**”“**动效你来安排**”“**其他你看着办/高级感拉满**”时，这只是委托你**先独立拟定策划提案**，**绝对不等于跳过确认直接写完并渲染**！
   - **唯一豁免条件**：只有用户原话明确说出“跳过确认 / 不要问我 / 不用发方案和预览图 / 直接渲染出片”时，才允许跳过交互并使用 `--skip-gate`。
3. **硬停闸口 1（动工编码 / 写分镜 JSON 之前 · STOP & WAIT）**：
   - 在生成 `storyboard.json` 或 `film.js` 之前，只做素材/音频/节拍分析（只读与预处理），**然后必须停下来向用户呈报完整策划方案**，内容必须包含：
     - **五轴总控与防锁死声明**（详见 `docs/motion-grammar.md`）：所选**双极性主题**（从 `src/koubo/themes.py` 10 套主题按题材择优，**勿无脑锁死 `saas_violet`**）、画幅比例、**明暗翻转规划（`polarity_plan`）**、所选**品类参考配方及至少 2 条轴的主动偏离说明**（口播线先跑 `lookdev` 并展示 `output/style_preview.jpg`）；
     - **剪辑节奏预设（口播线必填 · 节奏 ≠ 主题）**（详见 `skills/editing-craft/SKILL.md`）：选定量化节奏基准（`xiaolin` 小Lin说 / `hetongxue` 何同学 / `mediastorm` 影视飓风 / `koubo_pip` 常驻伴讲），明确主讲人回归策略、故意不剪的留白句（`no_edit`）与粗剪接缝掩盖方案；
     - **声音与节拍规划**：音频/BGM 段落结构、BPM 与卡点表、EBU R128 响度档位（`viral_explainer` / `editorial_cinema` / `music_showcase`）与动效 SFX 配方计划；
     - **逐幕详细策划表**：每一幕的起止时间码（口播线标注**挂靠词 `anchor_word` 与剪辑依据 `why`**）、**五轴取值**（主题明暗 / 自适应画框预设 / 动态排版方式 / 动效原语或 3D 镜头与转场 / SFX 配方）、屏幕主标题文案与底部字幕安排；
   - 优先配合 `ask_question` 聚焦核心审美拍板项，**随后结束当前轮次等待用户回复确认或提出修改意见**。未获用户确认前，**严禁动手写 `film.js` / `storyboard.json` 或启动渲染**。
4. **硬停闸口 2（整片渲染之前 · STOP & WAIT）**：
   - 拿到闸口 1 确认并完成制作后，只运行预览抽帧（`make_video.py preflight` 或 `vibe.py preview`）；
   - 先做 Agent 内部目视自检，修复明显的文字重叠、溢出、配色失衡、低清放大或 3D 穿帮；
   - **必须将最终版预览拼图（`output/contact_sheet.jpg` 或 `output/preview_sheet.jpg`）展示给用户验收，并结束当前轮次等待用户确认**（默认只给这 1 个预览图完整路径；个别单帧或 `preview.html` 仅在用户要求放大细看时再提供）；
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
1. **三层混合制配比、注意力动效配合与平等选角（无 60 秒豁免）**：真人出镜 20%–30%（纯配音设 `meta.no_presenter: true`）+ 自有实录/真视频/高清摄影/少量网页证据 40%–50% + 动态信息图 20%–30%；纯代码硬上限：长片 ≥ 60s ≤ 55%（真视频 ≥ 15%），短片 20–59s ≤ 60%（建议 ≤ 55%，真视频 ≥ 12%）；网页证据建议 ≤ 22%（硬上限 35%）；**三层混合制做到基本达标的前提下，优先推荐 `meta.motion_boost: "engaging"` 在实拍画框和关键语义节点多加精致动效配合吸睛**；全量 **64 套**舞台原语经 `src/koubo/primitives.py` 平等竞选（7 套新原语零特权，默认附跨片防撞脸账本与 Top-2 备选），不相邻复用且单一原语占比 ≤ 30%（短片保持视觉统一，必要时可设 `meta.visual_restraint: "free"` 放开）。
2. **分辨率感知自适应画框 × 导演风格全屏许可（护清晰、不强套框）**：
   - 低清素材、截图、跨幅面图片与需要外侧图文标注的镜头默认设 `layout: "auto"`、`frame: "auto"`（自动落在 `24%–46%` 面积带，放大硬上限 **`≤ 1.25×`**，竖图进横屏自动路由 `device_phone`）；
   - 需要“框内流动视频/实拍 + 框内胶囊或框外精细排版”时，使用 `scene.layer: "media_sandwich"` + `framed_media_callout`（通过 `stage_fg` 通道将文字清晰叠于前景）；
   - **尊重导演全屏实拍**：`hetongxue` / `mediastorm` 风格遇到对应画幅的原生 `≥ 1080p` 高清实拍视频（横屏 `≥ 1920×1080`、竖屏 `≥ 1080×1600`）允许裸全屏直出（`layout: "full"`, `allow_fullbleed: true`, `frame: "none"`）；背景氛围层用 `layout: "ambient_bg"`（`blur ≥ 10`）；
   - 画框内静图走 PIL 亚像素推镜（默认 **`1.5%/s`**，含推镜放大仍 `≤ 1.25×`），未手写 `box_keys` 且时长 ≥ 1.5s 的画框默认交替施加轻度推近/拉远；舞台容器原生支持 `scene.camera_motion`（`push_in / pull_out / settle_push / macro_focus`）；**当画面内容需要突然平移放大聚焦到某个局部重点（界面小字、输入框、错处、代码行，含两点链式甩镜）时，按需调用 `camera_track` / `scene.focus_zooms`（作用于字幕之前，内容需要再用）**；`stock` 默认过滤 `retired` 停用条目与近 4 片冷却素材，无贴题真视频时优先用文生图生成专属 16:9 定制视觉图配推拉运镜，严禁拿通用老空镜硬凑时长。
3. **三层零冲突分工 + 防复用 + 轻量插件**：`editing-craft` 管剪辑与画面决策、`primitives.py` 管 64 套平等选角、`themes.py` 10 套双极性主题只管服化道（绝不绑定动效）；中长片按大幕温和切换明暗（≥ 75s 建议 ≥ 1 次，≥ 150s 建议 ≥ 2 次；短片不硬翻，刻意统一明暗基调设 `meta.single_polarity: true`）；`meta.visual_reviews` 逐条填真实 1–5 分；定制镜头仅写轻量 `custom_stage.js`（`window.KouboStage.registerRenderer`，仅读 `--t-*` 令牌），严禁拷贝 `templates/stage.html`。
4. **剪辑决策与手法铁律（融合 Editing Craft / `kelip-edit` 613 分钟头部统计，详见 `skills/editing-craft/SKILL.md`）**：
   - **节奏预设 ≠ 视觉主题**：先选节奏基准（`xiaolin` 27.5 刀/分 / `hetongxue` 24.2 刀/分 / `mediastorm` 17.7 刀/分 / `koubo_pip`），再从 10 套双极性主题选画风；
   - **挂在具体词上，严禁每行字幕翻页 PPT**：72%–91% 的剪辑挂在具体词上（名词/地名/型号/数字 > 转折连词），字幕行起点仅 26%–43% 有变化；停顿后词画面早 `~120ms` 切进停顿，句中词卡 Whisper 开口 `~0ms`（切忌一刀切全减 120ms），整屏切距停顿 `≤ 0.35s` 自动吸进停顿；
   - **硬切默认 + 低能克制 + 停留与收尾双门槛**：换镜头 **87%–95% 用硬切**（可见转场仅 5%–13%），80%–90% 低能量动作（高冲击 `≤ 0.3–0.8` 次/分）；字/图停留 **`≥ 1.0s`**（中位 `3.1–3.4s`），镜头内最后动作离下一刀 **`≥ 0.5s`**；
   - **主动留白与接缝掩盖**：主句 75–84% 剪、陪衬句 40–57% 剪、难画句仅 21–54% 且不出字图（登记 `no_edit` + 每刀必写 `why`）；设问/转折/章节/强情绪切回主讲；粗剪接缝处主讲人可见时必须**对齐接缝帧**换素材/Punch Zoom/隐人像；口播提速（1.03–1.10×）只能在规划前只加速人声与时间轴；
   - **素材精度、数字一致与反限流**：整屏空镜“意思到了就行”（泛指场景 41%），叠层字图“必须精确同一实体”（59–70%）；截图数字须与口播一致、隐私打码、外部素材加 `source_note`；外部他人视频严控短引用（防 >1/3 被判搬运限流），讲他人案例优先用舞台原语结构化重绘。
5. **声音先于画面 + 真实 BGM**：SFX 交给 12 项 `audio.RECIPES` 自动按原语锚点推导或使用 `align: "peak"` + `lead_ms: -5..-47ms`（字段用 `gain` 而非 `volume`，依托 39 槽实录 CC0/Mixkit Foley）；**切回主讲默认不加音效，切出进重磅证据/图表给引导音**；确认 `assets/audio/custom/` 8 首真实多段编曲 BGM 就位（详见 `skills/sound/SKILL.md`）。
6. **低耗防呆铁律**：**禁止整读 `templates/stage.html`**（查总数用 `catalog --count`，查字段用 `catalog --schema <id1,id2>`，按句意从 64 套平等选角用 `catalog --recommend "<文案>" --project <name> --exclude <已选> --aspect 16:9|9:16` 或 `--recommend-script <脚本> --project <name>` 一键整稿去重）；**禁止整读 `transcript.json`**（用 `brief`）；查 27 类句子剪法与 9 族原语用 `make_video.py editplan guide --sentence ... --prim ...`；审素材先看 `output/assets_sheet.jpg`，审镜先看 `output/contact_sheet.jpg`。

### 执行步骤
1. **Step 1 · 极速建基 + 单屏速览（支持录前规划）**
   ```bash
   <PY> make_video.py prep projects/<name> --srt "<字幕.srt>"
   # 或毛坯原片：<PY> make_video.py prep projects/<name> --noise-db=-32dB --hotwords "品牌词,术语"
   # 若尚未录制口播，可先估算逐字时间轴提前做剪辑计划与素材清单：
   # <PY> make_video.py editplan estimate projects/<name>/script.md --out projects/<name>/words_estimated.json --adlib 1.18
   <PY> make_video.py brief projects/<name>
   ```
2. **Step 2 · 【硬停闸口 1A】真实内容风格预演图 + 私人风格混搭/个人指纹与五轴拍板**
   ```bash
   <PY> make_video.py lookdev projects/<name> [--aspect 16:9|9:16] [--styles <t1,t2,t3>] [--remix-from <s1,s2,s3>] [--profile <个人指纹id>] [--ref "<对标视频或截图>" --save-style "<新风格id>"]
   # 需要可视化挑皮肤、试穿 64 套白模动效、或查 264 项运镜/光影/物理词典时，可生成离线交互图鉴：
   # <PY> make_video.py atlas --open
   ```
   展示 `output/style_preview.jpg`，呈报五轴总控（推荐主题、明暗翻转规划、参考配方及 ≥2 轴偏离方案、画幅、响度档位）与**剪辑节奏预设**（`xiaolin` / `hetongxue` / `mediastorm` / `koubo_pip` + 露脸策略），用 `ask_question` 确认。**STOP 并等待用户回复后再进下一步。**
3. **Step 3 · 【硬停闸口 1B】词锚点剪辑决策 + 素材匹配 + 分镜方案确认**
   ```bash
   # 先通读全稿给每句定性（主/陪衬 + 27 类语义 + 7 类画面需求），按需秒查头部手法：
   <PY> make_video.py editplan guide --style <节奏预设> --sentence 数据,转折,对比
   # 可选（推荐精剪长片）：编写挂靠口播原话的 edit_plan.json，自动解析帧号、吸进停顿并核查接缝/停留/why：
   <PY> make_video.py editplan resolve projects/<name> --plan projects/<name>/edit_plan.json [--script projects/<name>/script.md]
   <PY> make_video.py editplan check projects/<name>/edit_plan.resolved.json --style <节奏预设>
   <PY> make_video.py match projects/<name> --own-dir "<自有素材目录>" --pacing curated
   <PY> make_video.py plan projects/<name> --pacing curated --aesthetic <已选主题>
   ```
   先目视检查 `output/assets_sheet.jpg` 剔除劣质/低清素材（核对截图数字一致性与隐私打码），再用通俗易懂的中文大白话向用户呈现核心分镜方案与 `assets_sheet.jpg`（不要在回复里堆砌内部 JSON 文件名、英文代号或过程文件路径），等待用户确认或按镜号增删改。**STOP 并等待用户拍板。**
4. **Step 4 · 一键合规底稿 + 导演级精修**
   ```bash
   <PY> make_video.py scaffold projects/<name> --aesthetic <已选主题或私人风格> --aspect <16:9|9:16> --pacing <档位> --editing-style <节奏预设> --motion-boost engaging [--profile <个人指纹id>] [--single-polarity] --brand "<品牌>"
   ```
   用 `catalog --schema <id1,id2>` 核对所选原语精确字段；依据确认后的 `edit_plan.resolved.json` 帧号/秒数在 `projects/<name>/storyboard.json` 写入 `meta.editing_style`、`meta.no_edit`、镜头 `anchor_word`/`sentence_type`/`why`、`meta.visual_reviews` 真实打分、精炼 `scenes[].data`、克制转场与 `sfx_cues`，并删除 `meta._needs_polish` / `meta._polish_checklist`。
5. **Step 5 · 【硬停闸口 2】一键预审 + 头部节奏体检 + 预览接触表交用户验收**
   ```bash
   <PY> make_video.py preflight projects/<name> --strict
   <PY> make_video.py editplan check projects/<name> --style <节奏预设>
   # 可选多主题验证（确认无硬编码色与模板锁死）：
   # <PY> make_video.py preflight projects/<name> --themes <主题1>,<主题2>,<主题3>
   ```
   先目视检查 `output/contact_sheet.jpg` 并修复遮挡、溢出、接缝裸露或媒体放大告警，随后**向用户展示 `output/contact_sheet.jpg`（可选启动 `studio` 微调）并 STOP 等待用户明确批准渲染**。
6. **Step 6 · 获批后完整渲染 + 剪映草稿 + 全维验收交付**
   ```bash
   <PY> make_video.py render projects/<name> --with-draft --draft-name "<草稿名>" --verify --approved
   ```
   确认 `output/qa_report.json` 达到 `status == "pass"`（综合得分 ≥ 85/100，且媒体清晰度与音频门禁无 fail），**默认只向用户交付最终成片视频的完整本地路径**（仅当用户明确要求进剪映二次编辑时，再补充剪映草稿路径）；纯净舞台轨、三路音轨 `stems/`、接触表、署名文件 `output/credits.txt` 等附属产物留在项目目录备用，除非用户主动索要，否则不要一并刷屏列出。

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
   - **必须将最新 `output/preview_sheet.jpg` 展示给用户，并 STOP 等待用户确认是否修改或批准渲染**（默认只给这 1 个预览图完整路径；高清单帧或 `preview.html` 仅在用户要求细看时再补充）。
5. **Step 5 · 获用户明确批准后，60fps 锁帧渲染交付**
   ```bash
   <PY> vibe.py render projects/<name> --fps 60 --workers 4 --approved
   ```
   渲染完成后校验成片规格（分辨率/帧率/时长/响度），**默认只向用户交付最终成片 `output/final.mp4` 的完整本地路径**（独立音轨 `output/master_audio.wav`、预览图与 `preview.html` 留在目录备用，仅在用户主动索要时再提供）。

## 4. 按需参考（平时无需通读）

- **口播剪辑决策与手法运用大师技能（27 类语义 / 9 族手法 / 四套节奏基准）**：`skills/editing-craft/SKILL.md`（及 `references/{sentence-to-koubo,techniques-to-engine,assets-and-hygiene}.md`）
- 五轴动效语法与 6 大参考配方：`docs/motion-grammar.md`
- 审美标准与 10 套双极性主题：`docs/aesthetic-bible.md`、`src/koubo/themes.py`
- 导演逻辑与留存编排：`docs/director-playbook.md`
- 3D 引擎积木说明：`vibe/README.md`、`vibe/vibe_kit.js`
- 峰值对齐音效、多源检索与声学质检：`skills/sound/SKILL.md`
- 全量 CLI 参数：`README.md`
