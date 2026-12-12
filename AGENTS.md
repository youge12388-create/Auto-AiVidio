# auto-viedio（koubo）仓库规范 · 零模板自由画布架构

本仓库是**零模板束缚的 AI 导演与自由画布视频生产线**，包含三轨协同引擎：
1. **口播三层混合制 + 零约束自由画布引擎**（`make_video.py` + `templates/canvas_stage.html` + `templates/canvas_kit.js`）：真人出镜/画中画/AR 夹心 + 高清自有实录/真视频/2× DPI 网页证据/亚像素推镜素材 + **AI 根据每片文案与素材从零原创的自由画面（HTML/CSS/SVG/Canvas/Three.js/单幕独立 HTML/Lottie/Manim/文生图）** + 剪映多轨草稿；
2. **Vibe Motion 3D 动效与文案直通电影级 3D 引擎**（`vibe.py` + `vibe/`）：Three.js WebGL 2.0 60fps 锁帧自由 3D 空间、BGM 节拍卡点、AR 景深夹心，原生支持**纯文案 AI 配音直通 60fps 3D 舞台**（`vibe.py voice` / `analyze --voice` + `VibeKit.Speech` 词级触发与 20Hz 人声能量响应 + 高透多风格字幕 `light_glass`/`cinema_clean`/`dark_pill` + 真实 BGM 自动闪避 + 自动归档 `finished_videos`），并内置 **Cinema Micro-3D 光学与物理管线**（棚拍软箱环境反射 `createStudioEnvMap`、动态追踪软阴影 `enableStudioShadows`、HDR + 深度图光学浅景深虚化 + 柔光泛光 + ACES Filmic + N 采样线性 HDR 物理快门模糊 `configureOptical`、倒角实体 3D UI 建模 `VibeKit.Geo.*`、挤压拉伸角色物理与一镜到底自动跟焦摄影机 `VibeKit.Physics.*`）；
3. **云端 GPU 电影级 Blender 光追引擎**（`make_video.py cloud3d`）：通过官方 `google-colab-cli` 调度云端 GPU 跑无头 Blender 4.2 Cycles OptiX 路径追踪中文 3D 镜头，支持全屏 MP4 与透明底 ProRes 4444 MOV 自动归档至 `projects/<name>/assets/own/` 汇入混剪与剪映，并强制渲染后自动关机释放算力。

> 端到端完整创作 SOP（含前置强制交互双闸口）见 `skills/auto-aividio/SKILL.md`；口播剪辑节奏与手法决策（融合 `kelip-edit` 613 分钟头部统计）见 `skills/editing-craft/SKILL.md`；多源峰值音效见 `skills/sound/SKILL.md`；原创美术指导原则见 `docs/aesthetic-bible.md`。

## 1. 核心创作哲学：彻底去模板化，释放 AI 极致审美

1. **零预设模板、零固定背景色、零强制顶栏**：
   - 本仓库已**彻底拆除旧 65 套固定模板与 8 套固定皮肤色板**；默认舞台 `templates/canvas_stage.html` 是纯透明裸画布（无默认 `#bg-light`/`#bg-dark`、无预设网格/渐变、无默认 72px 顶部栏、无固定 `--t-*` 主题锁死）。
   - **画面必须从本片的文案情绪与真实素材中生长出来**：先通读口播文案、观察真人出镜画面色温/服装/光影与实拍素材（可用 `make_video.py lookdev projects/<name>` 自动提取素材色温档案），再为本项目从零确立原创美术世界观——背景材质（电影暗房颗粒、实拍氛围虚化、流体光影、暖调纸张、拉丝金属、建筑留白、3D 景深空间或透明直叠实拍）、色彩体系、字体层级、构图秩序与动效物理手感。
   - **一幕一画，拒绝套壳卡片**：每一幕根据该句口播的视觉隐喻与叙事张力自由创作，在项目目录直接编写 `scenes.js` + `scenes.css`（通过 `window.KouboCanvas.defineScene(id, (ctx) => ...)`），或为单幕挂载独立 `scenes/sXX.html` 网页；自由运用原生 HTML/CSS、精细 SVG 矢量插画与路径绘制动画、Canvas 2D 粒子/波形、Three.js WebGL、离线 Lottie、Manim 原理动画、Cloud3D 光追与文生图定制主视觉。
   - **确定性时间铁律**：所有自由画面动画必须是 `ctx.localT` / `ctx.t` 的纯函数（配合 `KouboCanvas.math.spring` / 缓动函数），**严禁使用 `setTimeout`、`setInterval`、`requestAnimationFrame` 驱动状态或 `Date.now()`**，确保 30/60fps 任意抽帧与多进程渲染 100% 确定性不抖动。
   - 若项目中有特别惊艳的原创自由组件或独立 HTML，可按需通过 `make_video.py hub add / promote` 沉淀到个人自建库复用（仅作可选资产，绝不构成强制模板）。

2. **按片型分级适用画面比例护栏（混剪保底真实影像，纯动效/3D 免除纯代码占比上限）**：
   - **`hybrid_talking_head`（真人出镜/实拍混剪默认）**：推荐构成真人出镜 20%–30% + 自有实拍/真视频/高清摄影/少量网页证据 40%–50% + AI 原创动态视觉/信息图 20%–30%；纯代码画面硬上限长片（≥ 60s）**≤ 55%**、真视频 B-roll 目标 **≥ 15%**；短片（20–59s）**≤ 60%**（建议 ≤ 55%）、真视频 B-roll 建议 **≥ 12%**；非纯配音片严防 0% 真人露脸（纯配音片设 `meta.no_presenter: true`）；网页证据建议 **≤ 22%**（硬上限 **35%**）。
   - **`pure_motion` / `cinema_3d` / `motion_graphics`（纯动画/纯动态图形/电影级 3D 片型）**：在 `meta.production_mode`（或 `script init --mode`）显式声明后，**彻底免除纯代码占比上限、真视频空镜占比与最低 B-roll 数量门槛（允许高达 100% 原创自由代码/3D 画面）**，改以实帧像素变化（反静态 PPT）、动态运镜覆盖率（≥ 70%）、开场注意力钩子与 9 项音频体检作为核心硬门禁；同时纯文案未指定风格时，硬停闸口 1 必提供至少 1 套真实电影级微缩 3D 光学方向供选。
   - **自有素材优先与无贴题素材路由**：用户提供实拍/录屏优先导入 `projects/<name>/assets/own/`；`match` / `stock` 默认过滤已停用条目与近 **4 片**跨片冷却素材；**无贴题高清真视频时优先用文生图生成专属定制视觉图（配合亚像素慢推）或 AI 原创自由画面/微缩 3D/Cloud3D，严禁拿通用老空镜硬凑时长**。

3. **画幅自由、清晰度护栏与聚焦运镜**：
   - 默认 `1920×1080` 横屏（仅用户明确要求竖屏时设 `meta.aspect: "9:16"`），默认 `topbar_height: 0` 全画幅自由构图。
   - **清晰度护栏 ≠ 强行套框**：非 `ambient_bg` 媒体严禁放大超过 **`1.25×`**（低清/跨幅面/截图默认 `layout: "auto"`, `frame: "auto"` 落在 `24%–46%` 面积带，竖图进横屏路由 `device_phone`）；画框与字幕颜色完全尊重 AI 在 `meta.palette` / `meta.subtitle` / `clip.palette` 中的自由设定（默认中性无色偏）；当剪辑风格为 `hetongxue` / `mediastorm` 且实拍为原生 ≥ 1080p 高清时，允许原生裸全屏直出（`layout: "full"`, `allow_fullbleed: true`, `frame: "none"`）。
   - 静图一律走 PIL 浮点亚像素推镜（画框内默认 **`1.5%/s`**，上限 `2.0%/s`，含推镜总放大仍 `≤ 1.25×`），严禁冒充真视频；需要把画面突然平移放大聚焦到小字、按钮、代码行等局部细节时，按需使用 `camera_track` / `scene.focus_zooms`。
   - 自由画布可通过 `ctx.mediaBox` 精确读取 Python 求解好的媒体框坐标，围绕实拍做无遮挡的高定标注、前景排版与 `layer: "media_sandwich"` / `"over_person"` / `"ar_sandwich"` 透明叠合。

4. **口播剪辑决策与反 PPT 铁律（融合 `kelip-edit` 头部统计，详参 `skills/editing-craft/SKILL.md`）**：
   - 先从 `xiaolin`（27.5 刀/分）/ `hetongxue`（24.2 刀/分）/ `mediastorm`（17.7 刀/分）/ `koubo_pip` 选定剪辑节奏基准，再按文案与素材自由设计画面；
   - **挂在具体词上，不做机械翻页 PPT**：优先挂名词/地名/型号/数字与转折连词；停顿后词早 `~120ms` 切进停顿、句中词卡 Whisper 开口 `~0ms`，整屏 `≤ 0.35s` 吸进停顿；换镜 **87%–95% 用硬切**（转场 5%–13%），低能量占 80%–90%；字/图停留 **`≥ 1.0s`**，最后动作离下一刀 **`≥ 0.5s`**；主动登记 `no_edit` 留白句与每刀 `why`；粗剪接缝处主讲可见须帧级掩盖；
   - 截图数字与口播严格一致、隐私信息打码、外部素材标 `source_note`、口播提速（1.03–1.10×）只能在规划前只加速人声与时间轴；
   - **语音先导与声画同步铁律（语音先出来，画面永远跟着语音与文案走）**：先提取语音骨架（词级时间戳/气口停顿/人声重音峰/粗剪接缝，`make_video.py speech`），再写《声画同步导演画面稿》（`make_video.py script init/validate/compile`），逐幕画面描写（美术世界观、构图分层、专业黑话编号、挂靠词与幕内触发词）全部写实校验通过后才允许动工组建；换镜挂在具体词上（停顿前早 ~120ms 吸进气口、句中 0ms），幕内动画用 `ctx.cue`、`ctx.cueRaw` 或 `ctx.cueSpan` 绑定人声出口点（或读 `ctx.speech.energy` 做人声能量响应），**严禁盲猜动画秒数**。

5. **人声、真实 BGM 与画后 Sound Skill 声音精修标准**：
   - 自适应 STFT Wiener 先降噪后轻压 + EBU R128 分级响度母带（`viral_explainer` `-11.5 LUFS` / `editorial_cinema` `-13.5 LUFS` / `music_showcase` `-13.0 LUFS`）；
   - **前期只定音乐骨架，画后独立跑 Sound Skill 精修**：策划阶段只在 `audio_skeleton` 定 BGM 风格、响度档位与金句留白，不盲猜零碎音效；等全片画面定型出接触表后，运行 `make_video.py sound brief` 对照接触表材质与精确毫秒动作点编排音效，再用 `make_video.py sound polish` 联动本地 **44 槽**实录 + 按需联网 Sound Skill 选材 + 快速预混音完成 **9 项**声学体检（优先使用 **17 首**真实无版权多段 BGM、`align: "peak"` + `lead_ms` `-5..-47ms` 提前量 + **12 项 `audio.RECIPES`**，**切回主讲默认不加音效**，按需用 `make_video.py sound preview --at <秒>` 抽听带完整混音的小样，详参 `skills/sound/SKILL.md`）。

6. **审片与物理质量硬门禁**：
   - 必须在 `meta.visual_reviews` 登记真实 1–5 分审片评分与评语，完成自由画面精修并删除 `meta._needs_polish`；
   - `qa.py` 聚焦**结果与物理品质**（自由画布实现完整性、渲染无 JS 报错、无死黑/全白/闪帧、清晰度放大上限、跨片素材 SHA-256 防复用、三层真实混合比例、EBU R128 响度与字幕可读性），不再用固定模板条框束缚创意。

7. **双引擎前置硬停交互红线（严禁偷跑，覆盖 `make_video.py` 与 `vibe.py`）**：
   - **硬停闸口 1（动工前 · 先出《声画同步导演画面稿》与分镜策划问用户确认）**：分析完原片/素材/BGM 后，**严禁直接写完一整片 `storyboard.json` / `scenes.js` / `film.js`**；必须先写实并校验《声画同步导演画面稿》（`visual_script.json`：整片美术世界观、逐幕语音驱动的画面描写、专业黑话编号、换镜挂靠词与幕内触发词），再向用户呈报完整策划案（原创美术方向、基于素材提炼的色彩/材质/字体/空间感、2–3 套原创概念方向对比样帧 `output/style_preview.jpg`、剪辑节奏预设、音乐与音效规划、逐幕构图与文案安排），并**用 `ask_question` 或结束当前轮次等待用户拍板**后再动工；
   - **硬停闸口 2（渲染前 · 必发预览接触表与声音摘要给用户验收）**：生成全片预览拼图（`output/contact_sheet.jpg` 或 `output/preview_sheet.jpg`）并完成 AI 画面自检 + 画后 Sound Skill 声音精修（`make_video.py sound brief / polish`）后，**必须将预览图连同简短声音编排摘要展示给用户验收并结束当前轮次等待确认**，严禁在同一轮顺手调用 `render`；仅在用户明确批准后才允许附加 `--approved` 渲染；
   - **极窄豁免条款**：“文案你来设计 / 画面你自由发挥 / 高级感拉满”仅代表**创意委托**，**绝不等于跳过确认**；只有用户原话明确写出“跳过确认 / 不要问我 / 不用发预览 / 直接渲染出片”时，才允许免停并加 `--skip-gate`。

8. **对用户沟通说大白话、只交付核心成品路径**：
   - 向用户讲解方案、展示预览或汇报进度时，一律用通俗简洁的中文大白话，**严禁在回复中堆砌后台命令、参数开关、英文代号或内部过程文件名**（除非用户主动索要）；
   - **只交付用户真正要打开的核心文件**：定调阶段只给概念预演图路径，预览验收阶段只给接触表预览图路径，最终出片默认只给成片视频完整路径（用户明确要进剪映二次编辑时再补剪映草稿路径）；每次渲染 `projects/<name>/output/final.mp4` 后引擎会自动归档一份至 `output/finished_videos/` 并刷新中文备注总清单 `output/finished_videos/README.md`。

## 2. 高效操作规范

- **实拍 3D 相机追踪**。先跑 `vibe.py track projects/<name> --input "<原片.mp4>"` 并检查诊断图。按原片画幅用 `VibeKit.AR.applyTrackedCamera` 直接应用 `ctx.track`，不重复翻转坐标。桌面用 `createShadowCatcher` 透明接影，固定物体用 `createDepthOccluder` 只写深度（`ar_tracked`）。通用前景物体遮罩用 `--occluder-box x,y,w,h` 生成，切到 `ar_occluded` 并明确前后层。

- **创作与回流**：按片改写审美决定表 `style_contract`，由 `ctx.style` 统一色彩、字体与材质。参考 `hub_candidates`，约 60% 用沉淀组件按片改编、40% 原创，比例不设门槛。用 `ctx.cueRaw("词", {finishAt: true})` 先演后收束，数字只缓动一次。4–6 秒舞台保持幕内演进，预审检查 25% / 60% / 88% 实帧，禁用无意义震屏、闪白、砸字轰炸。完片后用 `hub promote` 回流独立优秀组件。

- **读口播内容用 `make_video.py brief` 或 `subtitles.json`**，严禁整读词级 `transcript.json`；
- **机械活交脚本、创意与审美留给 AI**：先跑 `make_video.py lookdev projects/<name>` 拿素材色温档案，`make_video.py lexicon` 查专业黑话（264 条动效/运镜/布光 + 48 套影像史流派），`make_video.py script init projects/<name>` 生成带语音锚点的《声画同步导演画面稿》并逐幕写实、`script validate/compile` 校验编译 → 原创 2–3 套概念样帧 HTML 跑 `--concepts` 给用户选方向 → 跑 `make_video.py scaffold projects/<name>` 生成纯时间轴与高清素材占位骨架 + 空白 `scenes.js/css` → **把全部精力倾注在每一幕的原创视觉设计与自由代码实现上**（幕内动画用 `ctx.cue("词")` 卡人声出口点，严禁盲猜秒数）；
- **一步预审 + 画后声音精修**：画面写完后先跑 `make_video.py preflight projects/<name> --strict`（串联 `ledger` + `verify` + `contact_sheet.jpg`）肉眼审接触表定型画面；再跑 `make_video.py sound brief` 对照接触表材质与精确动作点配音，跑 `make_video.py sound polish --strict` 完成 Sound Skill 选材、预混音实测与 9 项体检（需要抽听重点转场可跑 `make_video.py sound preview --at <秒>`）。

## 3. 核心模块速查

- **零约束自由画布运行时**：`templates/{canvas_stage.html,canvas_kit.js,lottie_plugin.js}`、`templates/vendor/{three.min.js,lottie.min.js}`
- **预处理与粗剪**：`src/koubo/{probe,silence,asr,face,roughcut}.py`
- **素材色温分析、原创概念预演、剪辑决策与纯时间轴骨架**：`src/koubo/{lookdev,editorial,matcher,planner,scaffold,component_hub,ext_engines}.py`
- **语音骨架、专业黑话词典与声画同步导演画面稿**：`src/koubo/{speech_sync,lexicon,visual_script}.py` + `assets/visual_library/{motion_prompt_catalog,film_history_styles,cinematic_lexicon,code_video_styles}.json`（四库共 1333 条）+ 参考组件 `vendor/AI-Coding-Video/`
- **多轨合成、清晰度画框、虚拟镜头与剪映导出**：`src/koubo/{graphics,media,framecache,camera,stock,receipts,compose,jianying,studio}.py`
- **人声配音、真实 BGM、峰值对齐音效与画后声音精修**：`src/koubo/{tts,audio,sfx,sound_pass,audio_qa}.py`
- **防复用台账与物理/视觉 QA**：`src/koubo/{ledger,qa}.py`
- **云端 GPU Blender 光追 3D**：`src/koubo/{cloud3d,cloud3d_presets}.py`
- **Vibe Motion 3D / 卡点引擎**：`vibe.py`、`vibe/{stage.html,vibe_kit.js,README.md}`
