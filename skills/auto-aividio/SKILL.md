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
- **云端高定 3D 光追增强（`make_video.py cloud3d`）**：当片头钩子、重磅概念特写需要电影级物理光影、折射玻璃或透明底高定标题叠层时，通过云端 Colab GPU 跑 Blender 4.2 Cycles OptiX 先出 3 帧预览审片，获批后输出全屏 MP4 或透明 ProRes 4444 MOV 自动归档至 `projects/<name>/assets/own/` 汇入路线 A/B 与剪映草稿（渲染后自动关机）。

---

## 0. 最高创作铁律：彻底告别模板，把审美与原创力拉满

> **本系统已彻底拆除旧固定模板与固定背景色体系。禁止任何“选固定皮肤、套固定卡片模板、强加顶部栏”的流水线思维！**

1. **第一性原理驱动、反样本过拟合（先诊断认知任务，再长出原生画面）**：
   - 画布 `templates/canvas_stage.html` 默认 100% 纯透明、无默认背景色、无顶栏、无主题色锁死；
   - 开工前必须先按 `docs/aesthetic-bible.md` §零执行**四步动态决策树**：① 剥离题材判定每幕认知任务（建共识 / 打反差 / 推因果 / 感尺度 / 换维度 / 留白）；② 从本片文案与真实素材（`make_video.py lookdev`）自带的现实生活里长出独一无二的**物理容器与观察者视点**（绝不挪用旧对标视频的壳子换皮）；③ 按**生成语法**匹配底层的 3D 虚拟摄影机连续飞行（`cinemaCameraRig` + `sampleCameraTrack`）、真实移轴浅景深、中心锚点锁死高频快闪（`flashMontage`）或物理机制动态演进；④ 反过拟合自检，凡是“换个行业就只是旧模板套壳”的构图立即重写。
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
- **路线选择（三轨矩阵，按片型选引擎，不再把文案锁死在 2D 混剪）**：
  - **路线 A1 · 口播三层混合制（`make_video.py`, `meta.production_mode: "hybrid_talking_head"` 默认）**：真人出镜 + 实拍/录屏素材 + AI 原创信息图/动效 + 剪映草稿（保留 55%/60% 混合比例护栏）；
  - **路线 A2 · 纯动态图形 / 自由视觉叙事（`make_video.py`, `meta.production_mode: "pure_motion"`）**：纯动画/信息图/概念可视化短片，**彻底免除纯代码占比上限与强制空镜要求（允许 100% 自由代码画面）**，改以实帧像素变化、开场钩子、动态运镜覆盖率（≥ 70%）与 9 项音频体检作为硬门禁；
  - **路线 B · 电影级微缩 3D / 一镜到底 / AR 夹心（`vibe.py`, `cinema_3d`）**：**同时原生支持“纯文案 AI 配音词级同步”与“纯 BGM 卡点 / 真人 AR 夹心”**——用 `vibe.py voice` 生成 Doubao 干声与词级语音骨架，直接进入 60fps Three.js WebGL 2.0 光学舞台（`VibeKit.Speech` 词级触发 + PMREM 棚拍光影 + 跟踪软阴影 + HDR 物理浅景深 + 倒角实体 3D + 挤压拉伸物理 + 浅色毛玻璃高透字幕 + 真实 BGM 自动闪避 + 0ms 峰值微音效）。
  - **文案创作闸口 1 默认策略**：当用户只提供文案且未指定具体表现形式时，在硬停闸口 1 出 2–3 套原创概念对比图（`output/style_preview.jpg`）时，**必须默认包含至少 1 套真实的电影级微缩 3D 光学概念方向**，供用户直观拍板。

---

## 2. 路线 A：口播三层混合制 × 自由画布 SOP（`make_video.py`）

### 质量与工程底线（最高总原则：强抓注意力 × 最低完播门槛）
1. **实拍空镜三道硬红线与防绕过铁律**：
   - **默认全片型强制实拍保底（废除 `pure_motion` / `cinema_3d` 静默免死金牌）**：长片（≥50s）真实动态实拍 B-roll 硬底线 **≥ 25%**（含真人出镜时真视频 ≥ 20% 且真人+真视频 ≥ 35%）、独立实拍 **≥ 4 段**；中短片（25–49s）真视频 **≥ 20%**（含真人 ≥ 15%）、**≥ 2–3 段**；短视频（18–24s）真视频 **≥ 15%**、**≥ 1 段**；全片**最大无实拍空窗期 ≤ 22.0s**（建议 ≤ 18s）；纯代码硬上限长片 ≤ 55%、短片 ≤ 60%；网页证据建议 ≤ 22%（硬上限 35%）。
   - **仅限用户显式豁免**：只有用户本人明确要求纯 3D/纯抽象片并在 `meta.broll_waiver` 写入 `approved_by_user: true` 与 `>=6` 字理由时方可豁免实拍红线（`vibe.py` 对配音解说长片同样校验 `brollWaiver`）。
   - **宁缺毋滥防凑数**：若策划阶段发现缺少高度贴题的实拍空镜，必须立即向用户预警（补素材或调整讲法），严禁塞入无关的敲键盘/航拍老空镜凑数。
2. **横屏界面四招聚焦与冷却防重红线**：
   - 凡展示软件界面、菜单、设置项或价格表且口播点名细节，必须在 `ACTION`/`HOLD` 通过四招聚焦之一确保手机小窗一眼看清：`ctx.cursorFocusZoom`（鼠标跟焦推近 ≥1.5×）、`ctx.uiCardPullout`（局部卡片剥离浮出）、`ctx.uiCleanCloseup`（去噪特写重绘）、`ctx.uiSpotlightCrop`（局部大构图聚光）。
   - **防机械重复冷却锁**：禁止相邻两幕界面连续使用 `cursor_zoom`，全片界面幕 ≥4 幕时 `cursor_zoom` 占比 ≤ 50%，避免满片缩放引发晕动与疲劳。
2. **清晰度护栏 × 自由叠合**：非 `ambient_bg` 媒体放大硬上限 **`≤ 1.25×`**（低清/跨幅面/截图用 `layout: "auto"`, `frame: "auto"`，竖图进横屏路由 `device_phone`）；原生透明通道素材（Blender ProRes 4444 `.mov` / Manim `.mov` / 透明 `.png`）自动保留 Alpha；`hetongxue`/`mediastorm` 拿到原生 ≥ 1080p 实拍允许裸全屏直出（`layout: "full"`, `allow_fullbleed: true`, `frame: "none"`）；画框与字幕配色由 `meta.palette` / `meta.subtitle` / `clip.palette` 自由设定；自由画布代码可用 `ctx.mediaBox` 精确对齐实拍边框做 `layer: "media_sandwich"` / `"over_person"` / `"ar_sandwich"` 透明前景排版；需要把画面突然平移放大看清细节时，按需调用 `camera_track` / `scene.focus_zooms`。
3. **剪辑节奏铁律（详见 `skills/editing-craft/SKILL.md`）**：先定节奏基准（`xiaolin` / `hetongxue` / `mediastorm` / `koubo_pip`）；72%–91% 的剪辑挂在具体实体词/数字/转折词上，严禁每行字幕翻页 PPT；停顿后词早 `~120ms` 切进停顿、句中词卡 Whisper 开口 `~0ms`；换镜 87%–95% 用硬切、80%–90% 低能量；字/图停留 `≥ 1.0s`，最后动作离下一刀 `≥ 0.5s`；登记 `no_edit` 留白句与每刀 `why`；粗剪接缝帧级掩盖；口播提速（1.03–1.10×）只能前置加速人声与时间轴。
4. **声音与画后 Sound Skill 精修**：前期只定音乐骨架（17 首真实 BGM 风格、响度档位与金句留白），**不在画面未画完前盲猜零碎音效**；等全片画面定型出接触表后，独立运行画后 Sound Skill 精修（`make_video.py sound brief` → 对照接触表材质与精确毫秒动作点编排 → `make_video.py sound polish` 联动 44 槽实录 + 按需联网 Sound Skill 搜选 + 预混音 9 项体检，**切回主讲默认不加音效**，详见 `skills/sound/SKILL.md`）。

### 执行步骤
0. **Step 0 · 纯文本起步时的「完整句首括号行话逐字稿」前置确认（硬要求）**
   - 当用户直接发来**纯文本口播文案**时，**严禁跳过本步直接生成视频，也严禁只返回提纲或分镜摘要**！
   - AI 第一步必须**原样保留用户全部口播逐字稿（一句不漏）**，在**每一句话前面**加上括号动画指令，且每条括号必须写齐 **3 个硬要素**（并用影视/动效专业行话 + 动画 12 法则手感描述，可附黑话编号如 `#012`）：
     1. **动画先行（Lead-in）**：句子刚开口时画面怎么提前跑铺垫，绝不等嘴里说到关键词才慢吞吞进场；
     2. **视觉中心落点（Center Focal Payoff）**：嘴里吐出关键词的那一瞬间，唯一核心主角/大字（100–160px）**提前起跑、刚好砸落在屏幕正中央视觉中心区**；
     3. **落点清场（Staging）+ 行话手感**：核心落点砸中正中央瞬间，**其余铺垫文字/干扰项立即消失或强退暗**，全屏只留唯一焦点，并用行话写明物理手感（如预备蓄力、3帧盖章砸落弹簧、快出慢停、黑白极性硬切、前景失焦让位、落定后纹丝不动留阅读窗）。
   - 标准返回格式示例：
     ```markdown
     （动画先行：开局“最贵”与“最便宜”文字从左到右依次错峰落下、快出慢停；说到「二十倍」瞬间，超大字“20×”提前起跑、以3帧盖章砸落弹簧精准砸落屏幕正中央，同时其余铺垫文字瞬间清场消失，落定后纹丝不动留阅读窗）WorkBuddy 里最贵的模型和最便宜的，消耗差了二十倍，该怎么用才最有性价比？
     ```
   - 先把这份**完整带句首括号的逐字稿**直接返回给用户确认或修改；用户拍板后保存为 `projects/<name>/script.md`。
   - 后续流水线已原生打通：`tts generate` 会自动剔除句首/整行/行内导演括号只读纯口播，`script init` 会自动将括号里的动画先行、中心落点与行话提取进对应幕的 `director_note`、`visual_vision` 与 `lexicon_refs` 作为最高视觉指令。
1. **Step 1 · 建基 + 字幕对齐 + 素材盘点**
   ```bash
   <PY> make_video.py prep projects/<name> --srt "<字幕.srt>"
   # 或毛坯原片：<PY> make_video.py prep projects/<name> --noise-db=-32dB --hotwords "品牌词,术语"
   # 纯文案配音：<PY> make_video.py tts generate projects/<name> --script projects/<name>/script.md --voice yunzhou --no-presenter
   <PY> make_video.py match projects/<name> --own-dir "<自有素材目录>" --pacing curated
   <PY> make_video.py brief projects/<name>
   <PY> make_video.py lookdev projects/<name>
   ```
   读 `brief` 的字幕与语音骨架简报（prep/tts 已自动生成 `output/speech_skeleton.json`：词级时间戳、气口停顿、人声重音峰与粗剪接缝），以及 `output/lookdev/material_brief.json` 的真实素材色温档案，并目视检查 `output/assets_sheet.jpg` 剔除低质或不贴题素材。
2. **Step 2 · 语音+文案驱动写《声画同步导演画面稿》→ 【硬停闸口 1】概念样帧 + 完整策划案拍板**
   - 先读 [视觉注意力导演指南](../visual-attention/SKILL.md)。原声复核开场、转折、回收，关键幕填写 `attention` 里的预期、焦点、前态、触发动作 id、结果与下一镜衔接，避免提前亮答案。纯配音在画面稿 `meta` 标记 `no_presenter: true`。
   - **先查专业黑话再动笔**：`<PY> make_video.py lexicon --suggest-for "<开篇句>"` 与 `lexicon "<关键词>" --show-spec` 检索 264 条动效/运镜/布光/画风黑话与 48 套影像史流派（含精确到毫秒/像素/弹簧公式的物理参数）；
   - **生成带语音锚点的初始画面稿**：`<PY> make_video.py script init projects/<name> --pacing curated --editing-style <节奏预设>`（产出 `visual_script.json` + 人读审阅版 `visual_script.md`）；
   - **严禁直接开写全片 scenes.js！** AI 必须先把《声画同步导演画面稿》逐幕写实：
     - 按《美学圣经》五条底层公理与四步动态决策树逐幕推导物理容器、摄影机轨迹与视觉节奏，再改写审美决定表 `style_contract`，用 `ctx.style` 继承色彩、字体（`font_family`）、圆角和光影。禁用无意义震屏、闪白、砸字轰炸。**优先组合跨题材通用物理原语（`cinemaCameraRig`、`sampleCameraTrack`、`flashMontage`），绝不为凑比例套用不贴题的旧组件壳子**（`hub_candidates` 仅作可选工艺参考，0%–100% 完全由本片最优视觉解法决定）。
     - 数字和圆环用 `ctx.cueRaw("词", {dur: 1.2, finishAt: true})` 先演后收束，出口时落稳。两词间用 `ctx.cueSpan`，已缓动进度传给滚数时设 `alreadyEased: true`。4–6 秒舞台可用 `ctx.stagePhase([{id, dur}, …])` 分节拍推进。
     - `art_direction`：整片美术世界观（60-30-10 色彩、材质与布光黑话、字阶、动效物理手感）+ 参考影像流派编号；
     - 每幕 `visual_vision`：按该句语音原话写清画面主体、构图分层（Z0 底面/Z1 信息层/Z2 主体/Z3 前景）、材质光影，直接翻译该句逻辑；
     - 每幕 `anchor_word`（换镜挂靠词）与 `speech_cues`（念到「某词」瞬间的幕内画面动作 + 黑话编号；`sfx` 字段前期留空，仅在 `audio_skeleton` 定好 BGM 曲风、响度档位与金句留白原则，具体逐幕音效留到画面定型后的画后 Sound Skill 阶段再精准编排）；
     - 每幕 `asset_needs`：本幕究竟需要纯自由画布 / 自有实拍 / 定向新拉素材 / 文生图（写清中英提示词）/ 3D，明确组建计划；
     - 填写真实 `why`（每刀剪辑与画面语义依据），登记 `no_edit` 留白句，删除 `_draft`，运行 `<PY> make_video.py script validate projects/<name>` 直到 0 错误；
   - 根据本片文案语境、情绪与真实素材主色，**AI 独立创作 2–3 套风格迥异的原创概念样帧 HTML**（写入 `projects/<name>/lookdev_concepts/dir_a.html`, `dir_b.html`, `dir_c.html`——切忌敷衍换色，要真正拉开构图秩序、光影材质、排版气质与空间层次差距！）；
   - 渲染对比预演图：
     ```bash
     <PY> make_video.py lookdev projects/<name> --concepts lookdev_concepts/dir_a.html,lookdev_concepts/dir_b.html,lookdev_concepts/dir_c.html --aspect 16:9
     ```
   - 先自己目视检查 `output/style_preview.jpg` 与 `visual_script.md` 确保概念样帧品质惊艳、画面稿无占位空壳；再用通俗大白话向用户呈报 `output/style_preview.jpg`、原创美术方向、剪辑节奏、音乐音效和逐幕画面构思，并用 `ask_question` 请用户拍板。**STOP 并等待用户回复！**
3. **Step 3 · 编译画面稿 + 生成纯时间轴骨架 + 逐幕自由原创画面制作**
   - 用户拍板后先编译画面稿（解析挂靠词精确帧号与幕内 ctx.cue 语音锚点、透传黑话物理参数、产出定向组建清单）：`<PY> make_video.py script compile projects/<name> --strict`；
   - 如为精剪长片，可先用 `editplan resolve` 精确解析挂词帧号与停顿吸附：
     ```bash
     <PY> make_video.py editplan resolve projects/<name> --plan projects/<name>/edit_plan.json
     ```
   - 保留编译后的分镜，仅补缺失的画布入口，按组建清单将素材轨绑定到已确认的分镜：
     ```bash
     <PY> make_video.py scaffold projects/<name> --aspect 16:9 --pacing curated --editing-style <节奏预设>
     ```
   - **核心创作阶段**：基于用户拍板的视觉方向，在 `projects/<name>/scenes.js` & `scenes.css`（或单幕独立 `scenes/sXX.html`）中**为每一幕量身编写高质量自由画面代码**（充分利用 `KouboCanvas` 的连续镜头推进 `ctx.camera` / `ctx.cameraFrame`、层间视差 `ctx.parallax`、空间重排 `ctx.reflow`、盖章砸落大字 `ctx.stampText`、声画联动动态字幕 `ctx.kineticSubtitle`、滚停数字 `ctx.rollingNumber`、对话流 `ctx.dialogueStream`、常驻进度条 `ctx.progressRail`、跨幕共享进度 `ctx.beat`、跨幕共享道具 `ctx.prop`、`ctx.mediaBox` 实拍坐标对齐、SVG/Canvas/Three.js/Lottie/Manim/文生图与 Cloud3D）；**严禁盲猜动画秒数**——幕内动画用 `ctx.cueRaw`、`ctx.cueSpan` 或 `ctx.cue("动作id")`（自动沿用画面稿时长）绑定人声出口点，并对照 `visual_script.resolved.json` 中该幕 `lexicon_resolved` 的物理参数落动画曲线；同时在 `storyboard.json` 中完善 `meta.art_direction`、`meta.palette`、`meta.subtitle`（按需开启 `emphasis_scale` / `auto_numbers` 重点词温和放大提亮）与 `meta.visual_reviews` 真实审片打分，完成后删除 `_needs_polish`（本阶段聚焦把画面做到极致，具体实录音效留待 Step 4B 画面定型后统一精修）。
4. **Step 4 · 画面预审 + 画后 Sound Skill 声音精修 → 【硬停闸口 2】接触表与声音摘要交用户验收**
   - **4A · 画面物理预审、动态抽帧与接触表自检**：
     ```bash
     <PY> make_video.py preflight projects/<name> --strict
     # 重点转折/开场动作可附加 --motion-at <秒> 导出至多 3 秒原声动态短片复核：
     # <PY> make_video.py preflight projects/<name> --motion-at 3.5 --strict
     <PY> make_video.py editplan check projects/<name> --style <节奏预设>
     ```
     核对 `output/contact_sheet.jpg` 的开场与主动作前中后帧（确认每格下方 `d=xx.x%` 实测变化正常、无 `STATIC 0.0%!` 静态 PPT 阻断，无抢跑、穿帮、裁切、文字溢出或对比度不足；有问题立即修代码重跑 `preflight`），确保全片画面全部定型。非留白长幕（≥3 秒）另查 25%、60%、88% 三帧，防止只动入场。完片后将优秀组件独立为 `custom_stage.js`（或单组件 `scenes.js`），用 `<PY> make_video.py hub promote projects/<name>` 回流。
   - **4B · 画后 Sound Skill 独立声音精修（对照已定型预览图 + 毫秒级动作点）**：
     ```bash
     <PY> make_video.py sound brief projects/<name>
     # 对照 output/contact_sheet.jpg 材质质感与 output/sound_pass_brief.md 的精确毫秒动作点、留白禁区，
     # 在 storyboard.json 的 audio.sfx_cues 中精准编排音效（常规优先本地 44 槽实录，特色材质/物理动作写 sfx_query 交 Sound Skill 联网搜选）
     <PY> make_video.py sound polish projects/<name> --strict
     # 可选：全片重点槽位定制专属外网实录可加 --bespoke；想抽听重点转场可切 3-4 秒带完整最终混音的小样：
     # <PY> make_video.py sound preview projects/<name> --at <秒>
     ```
     确认 9 项音频门禁（含预混音真实 EBU R128 响度、未解析占位拦截、切回主讲留白与峰值对齐）全过、画面与声音均达发布级品质后，**将 `output/contact_sheet.jpg` 连同 3–5 行大白话声音编排摘要一并呈报用户验收，并 STOP 等待用户明确批准渲染**。
5. **Step 5 · 获批后完整渲染 + 剪映草稿 + 极简交付**
   ```bash
   <PY> make_video.py render projects/<name> --with-draft --draft-name "<草稿名>" --verify --approved
   ```
   确认 `output/qa_report.json` 通过后，**默认只向用户交付最终成片视频的完整本地路径**（用户明确要求进剪映二次编辑时再补剪映草稿路径）。

---

## 3. 路线 B：电影级微缩 3D / 纯文案配音 3D / 纯 BGM 卡点 / AR 夹心 SOP（`vibe.py`）

1. **Step 1 · 语音 / 原片 / BGM 深度分析（只读或配音建基，不写整片代码）**
   - **纯文案 / 配音驱动 3D（推荐用于纯动画展示、产品概念片、知识可视化短片）**：
     ```bash
     <PY> vibe.py voice projects/<name> --script projects/<name>/script.md --voice yunzhou --style blogger_sharp
     # 或已有外部配音干声 WAV：
     # <PY> vibe.py analyze projects/<name> --voice "<配音.wav>"
     ```
     自动生成 Doubao Seed Audio 1.5 纯人声干声 `voice_master.wav` + 字幕 `subtitles.json` + 词级语音骨架 `output/speech_skeleton.json` + `output/speech_stage_data.js`（零黑屏视频、零无效抠像），供 3D 舞台通过 `ctx.speech.cue(t, "关键词", ...)` 实现毫秒级声画同步；
   - **真人 AR 夹心 / 纯 BGM 卡点**：运行 `<PY> vibe.py analyze projects/<name> --input "<原片.mp4 或 音乐.mp3/.wav>"`，分析词级时间轴 / BPM、节拍与乐段结构。
   - **实拍 3D 相机追踪**。用 `<PY> vibe.py track projects/<name> --input "<原片.mp4>"` 反求相机，核对诊断图和桌面尺度。方案确认后用 `VibeKit.AR` 逐帧跟随 `ctx.track`，为桌面加透明接影面，为固定物体加深度代理（`ar_tracked`）。需要移动前景遮挡时，追踪时用 `--occluder-box x,y,w,h` 框选物体，采用 `ar_occluded`，将需被遮挡的网格标为 `userData.depthLayer = "back"`，检查合成帧的遮罩边缘。
2. **Step 2 · 【硬停闸口 1】原创美术与 3D 镜头策划确认（严禁套皮）**
   - 严禁把上一部片的主题世界（例如 macOS 桌面/终端套壳）直接换贴图套皮复用！必须围绕本片文案情绪从零设计专属 3D 空间世界观、主角/道具隐喻、材质色板与镜头动线；
   - 从 `docs/research/benchmark_videos_1_3.md`、`benchmark_videos_4_7.md`、`benchmark_videos_8_14.md` 与同目录 `benchmark_audio_rhythm.md` 中实读相似片段。按关键动作在项目画面稿记录「来源时间或帧号 → 观察到的手法 → 本片怎么变 → 连续画面里看什么」；没有匹配项时说明原创依据；
   - 渲染 2–3 套真正拉开空间与材质差距的真实 3D 光学概念样帧（`output/style_preview.jpg`），连同构图、文案/旁白、镜头节拍及声音计划一并呈报，按 §0 **STOP 等待用户拍板**。
3. **Step 3 · 自由编写 `projects/<name>/film.js` + 渲染关键帧预览拼图**
   - 直接按确认的原创配色与光影配方调用 `VibeKit` 3D 积木编写 `film.js`：
     - 配音驱动 3D 在 `meta` 中设 `audioMode: "voice"`、`bgm: "bgm_groove_tech"`（可选 `bgmSilenceRanges: [[t0, t1]]` 金句留白）、`masterProfile: "viral_explainer"`、`subtitleStyle: "light_glass"`（亮调微缩场景）或 `"cinema_clean"` / `"dark_pill"` / `"none"`，省略 `subtitles` 或写 `subtitles: "auto"` 即可自动挂接精准字幕；
     - 幕内 3D 镜位、角色弹跳、实体卡片出现一律优先用 `ctx.speech.cue(t, "关键触发词", 0.42, { stiffness: 260, damping: 18 })` 与 `ctx.speech.energy(t)` 绑定人声，严禁盲猜秒数；
   - **微缩 3D / 一镜到底 / 实体 UI 电影质感四项默认硬门槛（Cinema Micro-3D）**：当片子走电影级微缩 3D / 纯动画展示时，**严禁只摆无阴影的平贴片（`PlaneGeometry`）和无虚化死锐镜头**！必须完整启用：
     1. 棚拍柔光箱反射 + 动态软接触阴影：`scene.environment = VibeKit.createStudioEnvMap(renderer, ...)` + `VibeKit.enableStudioShadows(studio)` & 逐帧 `studio.setShadowCenter(...)`；
     2. 光学浅景深 + 泛光 + ACES + 线性快门拖影：`studio.configureOptical({ aperture, maxBlur, bloom, exposure })` + `renderPass(..., { optical: true, shutter, shutterSamples: 8 })`；
     3. 真厚度倒角实体建模：`VibeKit.Geo.*` 或自定义 `ExtrudeGeometry`（斜角倒角 + PBR `MeshPhysicalMaterial` clearcoat / roughness 分层材质）；
     4. 体积守恒挤压拉伸物理 + 自动跟焦一镜到底机位：`VibeKit.Physics.*`（`evalJumpTrack` / `evalCameraRig`）+ 词级语音触发同步（配音片）；
   - 运行 `<PY> vibe.py preview projects/<name> --times "<动作前、触点、离开及各幕关键时刻>"`；对照画面稿逐项检查近远景视差、实体厚度、阴影跟随、文字可读性与字幕遮挡。
4. **Step 4 · 【硬停闸口 2】动作与混音一起验收**
   - 跑 `make_video.py sound brief projects/<name>` 核对逐句旁白与 3D 物理动作窗口；将需验收的核心动作写入 `film.meta.soundActions`；
   - 重跑 `vibe.py preview` 生成带完整最终混音的 `output/mixed_audio_preview.wav` 并刷新有声交互预览 `preview.html`；再跑 `make_video.py sound polish projects/<name> --strict` 确认 9 项音频体检全通过；
   - 将 `output/preview_sheet.jpg`、有声预览与简短声音摘要一并呈报用户。**STOP 等待明确批准**。
5. **Step 5 · 获用户明确批准后，60fps 锁帧渲染交付**
   ```bash
   <PY> vibe.py render projects/<name> --fps 60 --workers 4 --approved
   ```
   引擎会自动完成 `output/final.mp4` 封装并同步归档至 `output/finished_videos/`；默认只向用户交付最终成片 `output/final.mp4` 完整路径。

---

## 4. 按需参考

- 口播剪辑决策与节奏统计：`skills/editing-craft/SKILL.md`
- 原创电影级与平面视觉审美指导：`docs/aesthetic-bible.md`
- 导演叙事与留存编排：`docs/director-playbook.md`
- 3D 引擎积木参考：`vibe/README.md`、`vibe/vibe_kit.js`
- 峰值对齐音效与多源检索：`skills/sound/SKILL.md`
- 专业视觉黑话词典（共 1333 条）：用 `make_video.py lexicon` 检索 `assets/visual_library/` 四大词库——
  264 条动效/运镜/布光/UI/画风/图解黑话（motion_prompt_catalog）· 48 套影像史流派（film_history_styles）· 722 条电影摄影与导演黑话（cinematic_lexicon，机位/运镜/布光/构图/镜头技术/风格色彩情绪/材质天气姿态）· 299 条代码驱动视频风格（code_video_styles，含可直接复制的风格提示词）
- 声画同步导演画面稿工作流：`make_video.py script init/validate/compile` + `output/speech_skeleton.json` 语音骨架（词级时间戳/气口/重音峰）
