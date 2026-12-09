# auto-viedio（koubo）仓库规范

本仓库包含三轨协同 AI 视频生产线：① **口播三层混合制引擎**（`make_video.py`：真人出镜 + 自有实录/真实视频/2× DPI 网页证据/亚像素静图 B-roll + 插件化透明叠层动态信息图 + 剪映多轨草稿）；② **Vibe Motion 3D 动效与音乐卡点引擎**（`vibe.py` + `vibe/`：Three.js WebGL 2.0 60fps 锁帧 3D 画面、BGM 节拍卡点、AR 景深夹心）；③ **云端 GPU 电影级 Blender 光追引擎**（`make_video.py cloud3d` + `src/koubo/{cloud3d,cloud3d_presets}.py`：通过官方 `google-colab-cli` 调度云端 Tesla T4/L4/A100 跑无头 Blender 4.2 Cycles OptiX 路径追踪与思源黑体中文 3D 镜头，支持全屏 MP4 与透明底 ProRes 4444 MOV 自动归档至 `assets/own/` 汇入口播混剪与剪映，并强制渲染后自动关机释放算力）。

> 端到端完整执行 SOP（含双路线与前置强制交互闸口）见 `skills/auto-aividio/SKILL.md`；口播剪辑决策与手法运用（融合 `kelip-edit` 613 分钟头部统计）见 `skills/editing-craft/SKILL.md`；多源峰值音效见 `skills/sound/SKILL.md`。

## 1. 不可妥协的质量红线

1. **三层混合制配比与注意力动效配合（无 60 秒豁免）**：
   - 推荐构成：真人出镜 20%–30% + 实拍/摄影/网页证据 40%–50% + 动态信息图 20%–30%；
   - 纯代码硬上限：长片（≥ 60s）**≤ 55%**、真视频 B-roll 目标 **≥ 15%**；短片（20–59s）**≤ 60%**（建议 ≤ 55%）、真视频 B-roll 建议 **≥ 12%**；非纯配音片严防 0% 真人露脸；
   - **三层混合制基本达标下鼓励“多加动效配合吸睛”**：在真实影像/真人出镜占比基本达标后，可启用 `meta.motion_boost: "engaging"`（或 `"high"`），在画框媒体上叠加挂词胶囊、圈选/箭头标注与克制转场，并在开场钩子、中段转折与核心金句适度提高中/高动感原语配比，增强视觉抓人度与完播留存；
   - **自有素材优先与无贴题素材路由**：用户提供实拍/录屏时优先导入 `assets/own/` 并用 `frame: "saas_window"` + `crop_pct` 封装；`match` / `stock` 默认过滤 `assets/broll_library/index.json` 已标记停用（`retired: true`）与近 **4 片**冷却期内的本地素材，且拒绝负分弱相关兜底；**无贴题高清真视频时优先用文生图生成专属定制视觉图（配合推拉运镜）或云端/定制画面，严禁拿通用键盘、航拍等老空镜硬凑时长**；网页证据建议 **≤ 22%**（硬上限 **35%**）。
2. **默认 16:9 横屏、三层零冲突分工与平等选角反锁死**：
   - 默认 `1920×1080` 横屏（仅用户明确要求竖屏时设 `meta.aspect: "9:16"`）；
   - **三层零冲突边界**：① `skills/editing-craft/` 是唯一剪辑与画面导演（管何时切、切实拍还是信息图、节奏密度与留白）；② `src/koubo/primitives.py` 让全部 **64 套**舞台原语按内容语义/题材/画幅/能量/跨片防撞脸账本（`cache/primitive_usage_ledger.json`）**平等竞选**（7 套新语法原语零特权，默认返回首选 + 2 备选 + `why`，可用 `make_video.py catalog --recommend "<文案>"` 秒查）；③ `src/koubo/themes.py` 10 套双极性主题与自适应画框仅做“服化道 + 清晰度护栏”，**严禁主题绑定特定动效**；
   - 中长片按大幕温和切换明暗（≥ 75s 建议 ≥ 1 次、≥ 150s 建议 ≥ 2 次；短片不硬翻，刻意统一明暗基调可设 `meta.single_polarity: true`）；短片注重视觉质感统一（防碎片化大杂烩，必要时可设 `meta.visual_restraint: "free"` 放开），严禁相邻重复与单一原语占比 > 30%。
3. **共享舞台插件化，严禁复制万行模板**：
   - 全局共享舞台（`templates/stage.html` + `templates/koubo_3d.js` + `templates/motion_grammar.js`）已内置 **64 套**可组合原语（实时总数以 `make_video.py catalog --count` 为准，核心旧原语已补齐 9:16 竖屏响应式排版）；需定制镜头时仅在项目目录新建轻量 `custom_stage.js`（调用 `window.KouboStage.registerRenderer`，仅读 `--t-*` 令牌）与可选 `custom_stage.css`；拆解对标片只提炼可复用的**动作招式（`moves`）**，不制造特权常驻模板。
4. **自适应清晰画框、尊重导演全屏实拍、防复用与审片门禁**：
   - **清晰度护栏 ≠ 强行套框**：非 `ambient_bg` 媒体严禁放大超过 **`1.25×`**（低清/跨幅面/图文标注默认 `layout: "auto"`、`frame: "auto"` 落在 `24%–46%` 面积带，竖图进横屏路由 `device_phone`）；**当剪辑导演风格为 `hetongxue` / `mediastorm` 且实拍视频为对应画幅原生 ≥ 1080p 高清（横屏 `≥ 1920×1080`、竖屏 `≥ 1080×1600`）时，允许原生裸全屏（`layout: "full"`, `allow_fullbleed: true`）直出**，严禁低清图硬拉全屏；
   - 静图一律走 PIL 浮点亚像素推镜（画框内默认 **`1.5%/s`**，常规硬上限 `2.0%/s`，且含推镜在内的总放大倍率仍受 `≤ 1.25×` 约束），严禁冒充 `media_type: "video"`；未手写 `box_keys` 且时长 ≥ 1.5s 的画框默认交替施加轻度推近/拉远呼吸，舞台容器统一支持 `scene.camera_motion`（`push_in / pull_out / settle_push / macro_focus / none`），`qa.py` 自动巡检运镜覆盖率（`< 60%` 提醒）；需要把画面突然平移放大到具体局部（小字、按钮、错处、代码行等）时，按需在 `camera_track` 或 `scene.focus_zooms` 调用 `src/koubo/camera.py` 字幕前全画布焦点急推（内容确实需要看清细节时再用，不为炫技每幕乱推）；
   - 必须在 `meta.visual_reviews` 登记真实 1–5 分审片评分与评语；除片内 `footage-ledger.json` SHA-256 防复用外，`qa.py` 同步执行**跨片双账本硬门禁**：非自有素材命中已停用条目或近 **4 片** `cache/broll_usage_ledger.json` 直接 `fail`（`assets/own/` 与 `source: "own"` 自动豁免）；内置非容器动效原语命中近 **2 片** `cache/primitive_usage_ledger.json` 触发 `warn`，且单片非容器内置原语 ≥ 3 个、与任一近期项目重叠 `> 30%` 时直接 `fail`；
   - 经 `scaffold` 生成的底稿带有 `meta._needs_polish: true`，必须完成审片打分与文案精修并删除该标记方可通过 QA。
5. **口播剪辑决策与反 PPT 铁律（融合 `kelip-edit` 头部统计，详参 `skills/editing-craft/SKILL.md`）**：
   - **节奏预设 ≠ 视觉主题**：从 `xiaolin`（27.5 刀/分）/ `hetongxue`（24.2 刀/分）/ `mediastorm`（17.7 刀/分）/ `koubo_pip` 选定剪辑节奏基准，再独立从 10 套双极性主题选画风；
   - **挂在具体词上，不做机械翻页 PPT**：优先挂名词/地名/型号/数字与转折连词；停顿后词早 `~120ms` 切进停顿、句中词卡 Whisper 开口 `~0ms`，整屏 `≤ 0.35s` 吸进停顿；换镜 **87%–95% 用硬切**（转场 5%–13%），低能量占 80%–90%；字/图停留 **`≥ 1.0s`**，最后动作离下一刀 **`≥ 0.5s`**；主动登记 `no_edit` 留白句与每刀 `why`；粗剪接缝处主讲可见须帧级掩盖；
   - **素材精度、数字一致与反限流**：整屏空镜“意思到了就行”，叠层字图“必须精确同一实体”；截图数字与口播严格一致、私人信息打码、外部素材标 `source_note`、严控他人视频占比防搬运限流（优先用舞台原语重绘）；口播提速（1.03–1.10×）只能在规划前只加速人声与时间轴。
6. **人声、真实 BGM 与峰值对齐音效标准**：
   - 自适应 STFT Wiener 先降噪后轻压 + EBU R128 分级响度母带（`viral_explainer` `-11.5 LUFS` / `editorial_cinema` `-13.5 LUFS` / `music_showcase` `-13.0 LUFS`）+ True Peak 安全余量；
   - 优先使用 `assets/audio/custom/` **8 首**真实无版权多段编曲 BGM（前瞻停顿闪避 + Vocal Pocket EQ，严防静默回退 `v3` 合成循环）+ **39 槽**全实录 CC0/Mixkit Foley 微音效（`align: "peak"` + `lead_ms` `-5..-47ms` 提前量 + **12 项 `audio.RECIPES`** 微爆发/复合配方，**切回主讲默认不加音效**，融合 `make_video.py sfx` 多源检索质检，详参 `skills/sound/SKILL.md`）。
7. **双引擎前置硬停交互红线（严禁偷跑，覆盖 `make_video.py` 与 `vibe.py`）**：
   - **硬停闸口 1（动工前 · 先出策划方案问用户确认）**：分析完原片/BGM 后，**严禁直接编写 `storyboard.json` 或 `film.js`**；必须先向用户呈报完整策划案（整体调性配色、时间轴卡点结构、逐幕文案与字幕、每一幕的画面/页面动画/3D 镜头设计；口播线附 `lookdev` 风格预演图 `output/style_preview.jpg`），并**用 `ask_question` 或结束当前轮次等待用户确认**后再动工；
   - **硬停闸口 2（渲染前 · 必发预览图给用户验收）**：生成预览拼图（`output/contact_sheet.jpg` 或 `output/preview_sheet.jpg`）并完成自检修复后，**必须展示给用户验收并结束当前轮次等待确认**，严禁在同一轮顺手调用 `render`；两个引擎的 `render` 命令均已内置代码硬门禁，仅在用户拍板后才允许附加 `--approved` 渲染；
   - **极窄豁免条款（严防误判）**：“文案你来设计 / 动效你安排 / 自由发挥 / 高级感拉满”仅代表**创意委托**，**绝不等于跳过确认**；只有用户原话明确写出“跳过确认 / 不要问我 / 不用发预览 / 直接渲染出片”时，才允许免停并加 `--skip-gate`。
8. **对用户沟通说大白话、只交付核心成品路径**：
   - 向用户讲解流程、呈报策划案、展示预览或汇报进度时，一律用通俗简洁的中文大白话，**严禁在回复中堆砌后台命令、参数开关、英文代号或内部过程文件名**（除非用户主动索要）；
   - **只交付用户真正要打开的核心文件**：最终出片默认只给成片视频完整路径（用户明确要进剪映二次编辑时再补剪映草稿路径），预览验收阶段只给预览图路径；脚本、JSON、分轨、接触表、署名、HTML 等过程与附属文件留在目录备用，不主动刷屏罗列。

## 2. 高效低耗操作规范（省 Token 不降质）

- **严禁整读超大文件**：查内置原语字段一律用 `make_video.py catalog --schema <id1,id2>`，按句意从 64 套平等选角用 `make_video.py catalog --recommend "<文案>" --project <name> --exclude <已选> --aspect 16:9|9:16`（或用 `--recommend-script <脚本或字幕> --project <name>` 一键整稿去重推荐），**严禁整读超万行的 `templates/stage.html`**；读口播内容用 `make_video.py brief` 或 `subtitles.json`，**严禁整读词级 `transcript.json`**；查 27 类句子剪法、9 族手法用量或头部节奏基准一律用 `make_video.py editplan guide --sentence ... --prim ... --style ...`。
- **机械活交脚本、创意活留人脑**：先跑 `make_video.py scaffold --editing-style <风格>` 生成合规三层配比底稿并附带所选原语 Schema 与 Top-2 备选，再集中精修标题金句、审片评分与定制镜头。
- **合并预检与一次看拼图**：审素材看单张 `output/assets_sheet.jpg`；渲染前一步运行 `make_video.py preflight projects/<name> --strict`（串联 `ledger` + 紧凑 `verify` + 紧凑 `contact_sheet.jpg`）；仅对接触表中发现疑似遮挡/溢出的个别镜号，再抽看单张 `stills` 原图。

## 3. 核心模块速查

- **预处理与粗剪**：`src/koubo/{probe,silence,asr,face,roughcut}.py`（支持 `--srt` 剪映快车道、`--hotwords` 热词、YuNet 自动人脸定位）
- **策划、视觉资产库、剪辑决策与低耗骨架**：`src/koubo/{themes,visual_library,atlas,lookdev,editorial,primitives,matcher,planner,schema,scaffold}.py`（10 套双极性主题 + 私人收藏/5 轴基因混搭扩展库、创作者个人指纹档案、MIT `motion-prompt` 264 项运镜/光影/物理词典、200 年影像艺术史 48 套风格库、离线交互图鉴 `output/visual_atlas.html` 含 64 套白模实时换肤剧场、风格预演、`motion_boost` 注意力动效配合与合规底稿）
- **视觉与剪映合成**：`src/koubo/{media,framecache,stock,receipts,graphics,compose,jianying,studio}.py`、`templates/{stage.html,koubo_3d.js,motion_grammar.js}`（分辨率感知自适应画框、舞台视频抽帧缓存、2× DPI 网页取证、`stage_fg` 前景排版与共享舞台插件渲染、多轨草稿、本地工作台）
- **音频与配音音效**：`src/koubo/{tts,audio,sfx,audio_qa}.py`（豆包 Seed Audio 1.5 纯人声配音与全锚点时间轴同步、自适应降噪/EBU R128 分级母带、前瞻闪避、峰值对齐微音效配方、Sound Skill 多源检索质检、三路独立音轨 `stems/`）
- **台账与全维 QA**：`src/koubo/{ledger,qa,audio_qa}.py`（SHA-256 防复用、精修门禁、分辨率放大/画框/多样性/音频多维 QA、`assets_sheet.jpg` 与 `contact_sheet.jpg/html`）
- **云端 GPU 光追 3D 渲染**：`src/koubo/{cloud3d,cloud3d_presets}.py`（官方 Colab CLI 自动调度 T4/L4/A100 + 本机代理探测重试 + 异常强制关机防泄漏 + Blender 4.2 Cycles OptiX + 思源黑体中文 3 套动态高定预设 `obsidian_crystal_hud / minimal_studio_monolith / kinetic_title_glass` + 先 3 帧预览审片后 `--approved` 渲染整段 + 全屏 MP4/透明 Alpha MOV 自动归档 `assets/own/` + 预留 SSH 4090 与云端 GPU 人物视觉任务扩展口）
- **Vibe Motion 3D / 卡点引擎**：`vibe.py`、`vibe/{stage.html,vibe_kit.js,README.md}`（Three.js 60fps 锁帧 3D 画面、14 种电影运镜积木 `applyCameraMove` + 9 套电影打光配方 `applyLightingPreset`、多幅面视口与自定义/双极性主题令牌、纯 BGM 直通与节拍网格、AR 人物夹心、前置预览硬门禁）
- **参考库（按需检索，禁止整库读入）**：`skills/editing-craft/{SKILL.md,references/}`、`docs/{motion-grammar,aesthetic-bible,director-playbook}.md`、`skills/sound/SKILL.md`、`vendor/`（已 `.gitignore`）
