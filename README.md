# Auto-AiVidio（koubo）— 零模板自由画布 AI 导演与全自动视频生产线

> **彻底拆除固定模板与色板束缚，释放 AI 极致审美与原创能力。**  
> 基于本机 **FFmpeg + faster-whisper + OpenCV YuNet + Playwright (Chrome Headless) + PIL + Three.js / Lottie + pyJianYingDraft**，打造**「真人出镜 / AR 景深夹心 + 自有实录 / 真实视频 / 2× DPI 网页证据 / 亚像素摄影 B-roll + AI 按文案从零原创自由画布（HTML/CSS/SVG/Canvas/WebGL/Manim/Cloud3D）」**三轨协同全自动视频生产线。  
> **默认产出 16:9 横屏（1920×1080 @ 30fps）**，按需支持 **9:16 竖屏（1080×1920）** 及 **Vibe 60fps 3D 卡点成片**，直出 **成片 MP4 + 剪映专业版可二次编辑多轨草稿 + 物理/视觉 QA 审片报告**。

---

## 核心架构与特性

### 1. 零模板自由画布与“注意力引擎”精工组件（彻底去模板化 & 去伪动态）
- **纯透明裸舞台（`templates/canvas_stage.html` + `canvas_kit.js`）**：彻底拆除旧固定模板与主题色板限制，默认无固定背景、无预设网格、无强制 72px 顶部栏，全画幅自由构图；并**彻底禁用无观察目标的整屏慢放大、自动画框呼吸缩放与 `Math.sin` 飘忽晃动**。
- **十大对标级“注意力引擎”组件与无过冲四曲线**：沉淀跨题材通用的导演级底层能力——无过冲平滑落定 `settle` / `glide` / `wipe` / `cameraEase` 与字宽自适应 `fitFontSize`，以及 `directedCamera`（定点推近停稳阅读）、`spotlight`（像素级圆角挖空局部压暗聚光）、`handoff` / `reflow`（跨幕与舞台内空间重排）、`materialVerdict`（实景柔焦退后→结论立住）、`strikeFlip`（红线一笔划穿 / 3D 翻牌破立）、`realUIStage`（高保真 Mac/手机交互窗）、`persistentLoopBar`（跨幕未闭合悬念条）、`montageGridDive`（蒙太奇→九宫格炸开→钻入单格）、`kineticHeadline`（100–180px 海报字阶与光缝破黑）与 `pullOut3D`（2D 破壁拉远进 3D 空间）。
- **随仓精工字体栈（彻底告别微软雅黑）**：内置 `templates/fonts/` 商用开源字体栈（`MiSans` 400/500/600/900、`锐字真言`、`SourceCodePro`、`得意黑`、`霞鹜文楷`），开启 `font-synthesis: none` 并同步升级底部精工暗胶囊字幕。
- **确定性时间铁律**：所有自由动画均为 `ctx.localT` / `ctx.t` 的纯函数（严禁 `Date.now`、`Math.random` 或定时器），确保多进程并行抽帧 100% 确定性不抖动。

### 2. 三轨协同制作引擎
1. **口播混合制 + 自由画布引擎（`make_video.py`）**：真人出镜（YuNet 自动人脸定位与平滑缩放/Push Zoom）+ 高清实录/网页证据/亚像素推镜 + AI 原创自由动态画面 + 剪映多轨草稿导出。
2. **Vibe Motion 3D 与音乐卡点引擎（`vibe.py` + `vibe/`）**：Three.js WebGL 2.0 60fps 锁帧自由 3D 空间、BGM 节拍网格自动分析与强拍卡点、AR 人物景深夹心合成。
3. **云端 GPU 电影级 Blender 光追引擎（`make_video.py cloud3d`）**：通过 `google-colab-cli` 调度云端 GPU 跑无头 Blender 4.2 Cycles OptiX 路径追踪中文 3D 镜头，支持全屏 MP4 与透明底 ProRes 4444 MOV 自动归档至 `projects/<name>/assets/own/`，渲染完自动关机释放算力。

### 3. 前置硬停双闸口 + 防劣质视频“四道铁闸”审核验收机制
- **动工与渲染双闸口**：先用 `make_video.py lookdev projects/<name> --concepts ...` 出 2–3 套原创概念对比样帧 `output/style_preview.jpg` 拍板方向（闸口 1）；画面完成后用 `make_video.py preflight projects/<name> --strict` 产出接触表与体检报告确认（闸口 2），获批准后才加 `--approved` 渲染。
- **防劣质视频四道铁闸（`src/koubo/acceptance_gate.py` + `make_video.py accept <project> --strict`）**：彻底废除作者自填 5 分混过关的假机制，任一铁闸阻断即拒绝 `render`：
  1. **铁闸 1 · 代码静态扫雷**：拦截无目标慢缩放、`dolly_drift`、`Math.sin` 飘忽特效、非确定性时间与微软雅黑硬编码；
  2. **铁闸 2 · 浏览器真渲染 DOM 体检**：在 Chrome 舞台实测每幕关键帧，拦截真实叠字残影、PPT 装饰页眉、满屏 `<24px` 小作文、文字溢出裁切与字体回退；
  3. **铁闸 3 · 4fps OpenCV 连续运动法医**：输出运动曲线图 `output/motion_profile.png`，精准抓出无目标全局慢放大、往复飘忽晃动、死静止 PPT、全程乱动缺少 ≥0.5s 稳态阅读窗与前 3 秒无钩子（不再误伤正常停稳阅读）；
  4. **铁闸 4 · 独立盲审官 6 维一票否决**：由未参与编写的独立审片视角对照接触表与运动曲线图出具 `output/blind_review.json` 举证打分，任一维 `<4/5` 或总分 `<85/100` 直接一票否决退回返修，并支持 `--from-final` 对渲染后的最终 MP4 二次验尸。

### 4. 口播剪辑节奏引擎与自适应画框
- **融合 `skJack/kelip-edit` 的口播剪辑决策（`skills/editing-craft/SKILL.md` + `make_video.py editplan`）**：整合 613 分钟 / 14,663 个头部口播剪辑统计基准（`xiaolin` / `hetongxue` / `mediastorm` / `koubo_pip`），支持录前估时（`estimate`）、挂词精确帧号解析（`resolve`）与节奏核查（`check`）。
- **清晰度护栏与聚焦运镜**：非 `ambient_bg` 媒体严禁放大超过 `1.25×`，静图一律走 PIL 浮点亚像素慢推（`≤ 2.0%/s`），按需支持 `camera_track` / `focus_zooms` 平移放大聚焦局部细节；`footage-ledger.json` 按 SHA-256 严防跨片与同片素材重复复用。
- **热词 ASR + 文本级粗剪 + 剪映 SRT 直通**：支持 `prep --srt` 零耗时直通剪映粗剪节奏，或热词降噪 ASR + `roughcut` 自动切除口癖/NG 句并无损重算字幕时间轴。

### 5. 可生长自建组件库 & FredTalk 生态（`make_video.py hub`）
- **自建组件库（`assets/component_library/`）**：支持将优秀原创场景沉淀为可跨项目检索复用的 `stage_plugin`、`html_clip`、`lottie`、`manim_scene`、`remotion_ref` 组件（已内置 **`gemini_15_styles_gallery`** 15 种视觉风格暗房画廊动效套件，覆盖逐帧手绘、等轴 2.5D、3D 渲染、赛博 HUD、包豪斯、Synthwave、8-bit 像素、GLSL 液态融球、综艺花字等）。
- **多源统一语义调度**：`hub search` / `hub plan` 融合自由画布自建库 + `vendor/FredTalk` 子模块组件库 + 本地实拍池同台竞选。

### 6. 广播级人声、真实 BGM 与峰值对齐实录音效
- **人声母带与 EBU R128 闭环校准**：自适应 STFT Wiener 先降噪后轻压 + 分级响度母带（`viral_explainer` `-11.5 LUFS` / `editorial_cinema` `-13.5 LUFS` / `music_showcase` `-13.0 LUFS`）+ True Peak 限幅。
- **17 首无版权多段编曲 BGM + 44 槽随仓实录 Foley 音效**：含 39 槽基础界面/物理/转场音效 + 5 槽风格拓展音效（铅笔书写、8-bit 跳跃与金币、水滴、卡通弹簧），支持 `align: "peak"` + `lead_ms`（`-5..-47ms`）提前量与 12 项 `audio.RECIPES`；并集成 **Sound Skill**（`Kenney -> Freesound -> Mixkit -> Pixabay`）支持按需检索并晋升新音效。

---

## 素材获取途径全景指南

| 资产类型 | 默认优先级与来源 | 是否需要 Key | 获取与生效方式 |
| --- | --- | --- | --- |
| **自有实拍 / 录屏** | `projects/<name>/assets/own/`（默认最优先） | 无需 | `make_video.py match --own-dir "<目录>"` 自动排除原片导入，支持 `crop_pct` 裁切 |
| **本地共享空镜池** | `assets/broll_library/` | 无需 | 跨项目去重共享，`stock --promote` / `catalog --seed` 持续沉淀 |
| **免 Key 开源图库/视频** | Wikimedia Commons / Openverse / NASA / Internet Archive | **免 Key** | `make_video.py stock` 自动静音转码并校验分辨率（≥ 960px） |
| **商业免版权图库** | Pexels / Pixabay（`.env` 配置免费 Key） | 免费 Key | 在 `.env` 填入 `PEXELS_API_KEY` / `PIXABAY_API_KEY` |
| **2× DPI 网页实拍证据** | Playwright Headless Chrome（`src/koubo/receipts.py`） | 无需 | `make_video.py capture projects/<name> --url "<URL>"` 或 `--topic "<词>"` |
| **44 槽实录 Foley 音效** | Kenney CC0 + Wikimedia CC0 + Freesound CC0 + Mixkit Free | 无需 | 已随仓保存在 `assets/audio/custom/*.wav`，详见 [sfx_manifest.json](assets/audio/custom/sfx_manifest.json)；可用 `sfx search/get/autofill` 按需扩展 |
| **17 首多段编曲 BGM** | Archive.org · Kevin MacLeod（CC-BY 3.0） | 无需 | 执行 `.venv\Scripts\python.exe scripts\fetch_bgm.py` 一键拉取，清单见 [manifest.json](assets/audio/custom/manifest.json) |

---

## 快速安装

### 前置依赖
- Python **3.10+**
- **FFmpeg / FFprobe**（Windows：`winget install Gyan.FFmpeg`；macOS：`brew install ffmpeg`；Linux：`sudo apt install ffmpeg`）

### 一键初始化

```powershell
# Windows (PowerShell) —— 附带 --recursive 同步拉取 vendor/FredTalk 子模块
git clone --recursive https://github.com/youge12388-create/Auto-AiVidio.git
cd Auto-AiVidio
powershell -ExecutionPolicy Bypass -File .\setup.ps1
```

```bash
# macOS / Linux
git clone --recursive https://github.com/youge12388-create/Auto-AiVidio.git
cd Auto-AiVidio
bash ./setup.sh
```

*(若克隆时忘记加 `--recursive`，进入目录执行 `git submodule update --init --recursive` 即可补齐 `vendor/FredTalk`。)*

### 可选素材资源包（按需自选下载，不强制拖慢克隆）

为了保持仓库轻量，代码仓内仅随仓自带 **44 槽轻量 CC0 Foley 音效（~3.8 MB）**、**16 套可复用动效组件**、**视觉黑话词典**与 **YuNet 人脸模型**；**API 密钥（`.env`）、个人口播项目（`projects/`）、渲染成片（`output/`）以及大体积配乐/空镜视频包**均已列入 `.gitignore` 忽略清单。

大体积无版权配乐与精选空镜已单独打包托管在 [GitHub Releases](https://github.com/youge12388-create/Auto-AiVidio/releases)，使用者可完全按需自选下载：

```powershell
# 查看可选资源包清单
.venv\Scripts\python.exe scripts\download_assets.py --list

# 按需自选下载（可只下 BGM、只下空镜，或 --all 全下）
.venv\Scripts\python.exe scripts\download_assets.py --bgm
.venv\Scripts\python.exe scripts\download_assets.py --broll
# 或直接使用内置原源脚本拉取全部 17 首 CC-BY 3.0 真实多段 BGM：
.venv\Scripts\python.exe scripts\fetch_bgm.py
```

---

## 两种使用方式

### 方式一：作为交互式 Agent Skill 使用（推荐）

仓库内置标准跨 Agent Skill：[skills/auto-aividio/SKILL.md](skills/auto-aividio/SKILL.md)，兼容 **Antigravity、Claude Code、Codex、Cursor**：
- 只需向 Agent 发出选题或丢入一段口播视频，Agent 会先做素材色温分析与原创概念预演并请你确认方向（闸口 1），完成自由画布编写后生成一屏接触表给你验收（闸口 2），确认后再渲染最终成片与剪映草稿。
- 全局安装：`npx skills add youge12388-create/Auto-AiVidio`，或将 `skills/{auto-aividio,editing-craft,sound}` 复制到 `~/.agents/skills/` 并配置 `AUTO_AIVIDIO_HOME`。

### 方式二：作为独立 CLI 引擎运行

```powershell
# 1. 预处理（剪映粗剪 SRT 直通，或热词 ASR + 自动粗剪）
.venv\Scripts\python.exe make_video.py prep projects/my_video --srt "D:\path\to\cut.srt"
# .venv\Scripts\python.exe make_video.py roughcut projects/my_video --apply

# 2. 匹配素材，按口播生成可编辑的动作。先核对画面稿与原创概念图，等待定调。
.venv\Scripts\python.exe make_video.py match projects/my_video --own-dir "<自有素材目录>"
.venv\Scripts\python.exe make_video.py script init projects/my_video --direct
.venv\Scripts\python.exe make_video.py script validate projects/my_video
.venv\Scripts\python.exe make_video.py lookdev projects/my_video --concepts "lookdev_concepts/dir_a.html,lookdev_concepts/dir_b.html"

# 3. 定调通过后编译。已有手工场景脚本会保留。
.venv\Scripts\python.exe make_video.py script compile projects/my_video --strict
.venv\Scripts\python.exe make_video.py sfx autofill projects/my_video --license cc0
.venv\Scripts\python.exe make_video.py scaffold projects/my_video

# 4. 复核素材和画面。动作由 speech_cues[].visual 的 kind、label 和可选 target 控制。
#    target 使用相对画幅的 [x, y]。edit 的 change 可指定 [旧内容, 新内容]。
#    word 为文字兜底，验收单独统计。未识别的重点应补充动作、真实画面或自定义场景。

# 5. 闸口 2 + 防劣质四道铁闸：一键预检 + 独立盲审门禁 + 画后声音精修
.venv\Scripts\python.exe make_video.py preflight projects/my_video --strict
.venv\Scripts\python.exe make_video.py sound polish projects/my_video --strict
.venv\Scripts\python.exe make_video.py accept projects/my_video --strict
# .venv\Scripts\python.exe make_video.py studio projects/my_video

# 6. 四道铁闸全绿并获用户批准后，渲染输出 1080p 成片 + 三路音轨 + 剪映草稿 + 成片二次运动法医验尸
.venv\Scripts\python.exe make_video.py render projects/my_video --approved --with-draft --verify
.venv\Scripts\python.exe make_video.py accept projects/my_video --from-final --strict
```

---

## 仓库目录结构

```text
Auto-AiVidio/
├── skills/
│   ├── auto-aividio/SKILL.md      # 零模板自由画布与 Vibe 3D 双引擎端到端 SOP
│   ├── editing-craft/SKILL.md     # 融合 kelip-edit 的口播剪辑决策与手法运用大师 Skill
│   ├── visual-attention/SKILL.md  # 反 PPT 视觉注意力导演指南与四拍结构规范
│   └── sound/SKILL.md             # 多源峰值对齐微音效检索与声学质检 Skill
├── make_video.py                  # 口播 / 自由画布 / Cloud3D 统一命令行入口
├── vibe.py                        # Vibe Motion 3D 与 BGM 节拍卡点引擎入口
├── AGENTS.md                      # 零模板自由画布架构规范与前置硬停红线
├── scripts/
│   └── fetch_bgm.py               # 一键拉取并校验 17 首 CC-BY 3.0 真实多段编曲 BGM
├── docs/
│   ├── aesthetic-bible.md         # 零模板原创美术指导与清晰度/构图护栏
│   ├── motion-grammar.md          # 自由画布动效物理手感、弹簧缓动与确定性规范
│   └── director-playbook.md       # 导演编排法则与留存工程
├── templates/
│   ├── canvas_stage.html          # 纯透明零约束自由画布舞台（内置精工字体栈、去毒运镜与 DOM 体检探针）
│   ├── canvas_kit.js              # KouboCanvas 十大注意力引擎组件、无过冲四曲线与语音锚点 API
│   ├── fonts/                     # 随仓精工商用开源字体包（MiSans / 锐字真言 / SourceCodePro / 得意黑 / 霞鹜文楷）
│   ├── lottie_plugin.js           # 离线 Lottie 确定性帧同步插件
│   ├── studio.html                # 本地浏览器可视化微调工作台 UI
│   └── vendor/                    # 本地离线 three.min.js / lottie.min.js
├── vibe/
│   ├── stage.html / vibe_kit.js   # Three.js WebGL 2.0 60fps 自由 3D 动效与 AR 景深舞台
├── assets/
│   ├── models/                    # 232KB OpenCV YuNet 人脸定位与人像抠图 ONNX 模型
│   ├── audio/sfx_sources.json     # Sound Skill 多源音效优先级配置
│   ├── audio/custom/              # 44 槽真实商用 Foley WAV + 清单（含 BGM 拉取配置）
│   ├── component_library/         # 可生长自建动效组件库（内置 gemini_15_styles_gallery 15 套风格）
│   └── broll_library/             # 本地共享免版权空镜素材池规范
├── vendor/
│   └── FredTalk/                  # Git 子模块：FredTalk Remotion 组件与参考库
├── src/koubo/                     # 核心 Python 引擎模块（acceptance_gate/lookdev/editorial/scaffold/compose/audio/qa/cloud3d 等）
└── tests/                         # 全链路自动化单元测试套件（含防劣质四道铁闸与反面验毒单测）
```

---

## 运行测试

```powershell
.venv\Scripts\python.exe -m unittest discover -s tests -p "test_*.py" -v
```

---

## 开源参考与致谢

- [skJack/kelip-edit](https://github.com/skJack/kelip-edit)（MIT · 613 分钟头部口播剪辑量化统计、词锚点时机、27 类句子语义与 9 族手法分类体系）
- [vibe-motion/sound](https://github.com/vibe-motion/sound)（浙大猫学长 · Sound Skill 动效音效检索与人类反馈选材方法论）
- [njrhts2kvv-star/FredTalk](https://github.com/njrhts2kvv-star/FredTalk)（Remotion 高定动效组件参考库）
- [louisedesadeleer/b-roll-finder](https://github.com/louisedesadeleer/b-roll-finder) · [ArtCog/chatmonteur](https://github.com/ArtCog/chatmonteur) · [iart-ai/b-roll-skills](https://github.com/iart-ai/b-roll-skills) · [nateherkai/herk-edit-kit](https://github.com/nateherkai/herk-edit-kit)
- [Kenney.nl](https://kenney.nl/)（CC0 1.0 真实 Foley 音效包）· [Kevin MacLeod](https://incompetech.com/)（CC-BY 3.0 背景音乐）· [OpenCV Zoo · YuNet](https://github.com/opencv/opencv_zoo)

## License

[MIT License](LICENSE)
