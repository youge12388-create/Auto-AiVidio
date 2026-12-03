# Auto-AiVidio（koubo）— AI 口播三层混合制全自动剪辑引擎 & Agent Skill

> 告别“纯代码 PPT 刷屏”、告别“沙沙底噪”与“喧宾夺主电子音效”。  
> 基于本机 **FFmpeg + faster-whisper + Playwright (Chrome Headless) + OpenCV/PIL + pyJianYingDraft**，打造**「真人出镜（含微推镜）+ 原生实拍视频 / 2× DPI 网页证据 / 亚像素摄影 B-roll + 透明叠层动态信息图」三层混合制** 16:9 口播全自动生产流水线，直出 **1080p 成片 + 剪映专业版可二次编辑多轨草稿**。

---

## 核心特性

- **三层混合制画面架构（Anti-PPT）**：
  - 按 **4 类语义路由**（实体实景 / 真实网页证据 / 抽象概念 / 定制隐喻）编排画面，推荐构成 **真人 20–30% + 真实影像与证据 40–50% + 动态信息图 20–30%**；
  - 原生 `media_clips` 媒体轨支持 4 种导演构图：`full` 全屏静音高光空镜、`overlay` 避人脸单侧悬浮、`right_panel` 配合左侧 9:16 主讲舱画中画、`bg_dim` 暗化动态视频底纹叠透明信息图；
  - 静态摄影图统一采用 **PIL 浮点 box 亚像素慢推**（默认 `1.5%/s`，硬上限 `2.0%/s`），彻底消除 FFmpeg `zoompan` 锯齿抖动；
  - 支持真人 **Punch Zoom 微推镜**（`1.12x–1.15x` 瞬切景别）与 `lead_sec: 0.2` 视觉提前 6 帧入画。
- **广播级自适应降噪人声母带（v3）**：
  - 遵循“**先降噪、后轻压**”的声学顺序：85Hz 高通 → **自适应时频双平滑 STFT Wiener 稳态底噪抑制**（精准跟踪真实房间空调/风扇与 48kbps 压缩嘶声，无水声伪影）→ 温和去浊/去齿音 → 轻度软拐点压缩 + 柔和停顿扩展器 → `-15.5 dBFS` 广播级响度校准与透明真峰限幅；
  - 实测可将室内手机/微信口播原声信噪比净提升 **+3.5 ~ +4.5 dB**（对比错误过度压缩链干净 **16~19 dB**），完全无需克隆声音即可获得自然通透人声。
- **17 类拟真多材质克制微音效 + 5 套多情绪 BGM（v3）**：
  - 告别廉价正弦波“啵啵嘀嘀”刷屏：内置 6 大物理材质家族 17 类微音效（阻尼马林巴木敲 `wood_tap`、低沉毡槌 `soft_thud`、多颗粒翻纸 `paper_rustle`、三段式单反 `camera_shutter`、微动开关 `ui_click`、机械拨盘 `tick_roll`、清润水滴 `msg_pop`、胸腔 Sub `bumper_hit`、毛笔划除 `strike_slash`、温暖电钢 `highlight_chime`、温情暖弦 `warm_swell` 等），并自动附加 **Round-Robin 物理微变体**；
  - **人声绝对主角机制**：混音时实时按人声活跃度对 SFX 施加 `-4.2 dB` 动态避让 + `2.4kHz` 人声清晰区让位 EQ + 峰值硬护栏；支持在 `assets/audio/custom/` 放入同名真实录制 Foley 自动覆盖；
  - 5 套多情绪循环 BGM（`business_pulse` / `warm_story` / `cinematic_epic` / `tech_groove` / `clean_minimal`）支持分段交叉淡化与 Vocal Pocket EQ 挖槽。
- **多源无版权素材检索 + 2× DPI 网页实拍 + SHA-256 防复用台账**：
  - 优先检索本地共享空镜池 `assets/broll_library/`，依次回退 Pexels / Pixabay（`.env` 免费 Key）、免 Key Wikimedia 视频 / Openverse，内置失败熔断并预留可选 `yt-dlp` 入口；
  - `make_video.py capture` 使用 Playwright `device_scale_factor=2` 实拍网页证据与高亮框选；
  - `footage-ledger.json` 基于 SHA-256 与区间检测，硬性禁止同片重复复用同一图片或重叠视频段。
- **8 维自动化 QA 门禁 + 审片接触表 + 剪映原生多轨草稿**：
  - 覆盖画面混合比例、真视频占比、防复用、推镜限速、字幕错别字、人声底噪 SNR、音效密度/多样化/音量平衡、帧亮度与剪映多轨素材路径校验；
  - 自动生成 `contact_sheet.jpg` 与带四类画面占比仪表盘的 `contact_sheet.html` 一屏审片；
  - 一键同步导出含**独立 B-roll 轨、静音人像轨、纯净舞台轨、可编辑字幕轨、降噪人声轨、BGM 轨、双路动效轨**的剪映专业版草稿。

---

## 快速安装

### 前置依赖
- Python **3.10+**
- **FFmpeg / FFprobe**（Windows 可执行 `winget install Gyan.FFmpeg`；macOS 可执行 `brew install ffmpeg`；Linux 可执行 `sudo apt install ffmpeg`）

### 一键初始化

```powershell
# Windows (PowerShell)
git clone https://github.com/youge12388-create/Auto-AiVidio.git
cd Auto-AiVidio
powershell -ExecutionPolicy Bypass -File .\setup.ps1
```

```bash
# macOS / Linux
git clone https://github.com/youge12388-create/Auto-AiVidio.git
cd Auto-AiVidio
bash ./setup.sh
```

可选配置免费无版权素材库 Key（不配置也可直接使用本地空镜池 + 免 Key Wikimedia / Openverse）：
```bash
cp .env.example .env
# 按需填入 PEXELS_API_KEY / PIXABAY_API_KEY
```

---

## 两种使用方式

### 方式一：作为标准 Agent Skill 使用（推荐）

本仓库内置标准跨 Agent Skill：[skills/auto-aividio/SKILL.md](skills/auto-aividio/SKILL.md)，兼容 **Antigravity、Claude Code、Codex、Cursor**：

1. **自动发现（仓库内使用）**：直接在本仓库目录启动 AI 编程/任务助手，丢入一条原始视频路径并说「用三层混合制帮我把这条口播剪成成片和剪映草稿」即可自动按 6 步 SOP 执行；
2. **全局安装（跨项目随时触发）**：
   - 将 `skills/auto-aividio/` 复制到 `~/.agents/skills/auto-aividio/`（或 `~/.claude/skills/` / `~/.gemini/config/skills/`），并设置环境变量 `AUTO_AIVIDIO_HOME=<本仓库绝对路径>`；
   - 或使用社区 CLI 安装：`npx skills add youge12388-create/Auto-AiVidio`。

### 方式二：作为独立 CLI 引擎直接运行

将原始口播视频放到 `projects/my_video/input.mp4`，按以下流水线运行：

```powershell
# 1. 预处理：探测原片、切除长静音气口、faster-whisper ASR 转写、抽取中间帧
.venv\Scripts\python.exe make_video.py prep projects/my_video --noise-db=-32dB

# 2. 按 4 类语义路由拉取真实视频空镜与 2× DPI 网页证据
.venv\Scripts\python.exe make_video.py stock projects/my_video --query "modern office team" --kind video --count 3
.venv\Scripts\python.exe make_video.py capture projects/my_video --url "https://example.com" --name official_evidence

# 3. 编写 projects/my_video/stage.html 与 storyboard.json 后校验防复用台账
.venv\Scripts\python.exe make_video.py ledger projects/my_video --strict

# 4. 渲染前 QA 预检 + 一屏审片接触表（Gate 1）
.venv\Scripts\python.exe make_video.py verify projects/my_video --mode plan --strict
.venv\Scripts\python.exe make_video.py sheet projects/my_video

# 5. 完整渲染成片 + 导出剪映独立多轨草稿 + 自动全量验收（Gate 2）
.venv\Scripts\python.exe make_video.py render projects/my_video --with-draft --draft-name my_video_draft --verify
```

---

## 仓库目录结构

```text
Auto-AiVidio/
├── skills/auto-aividio/SKILL.md   # 标准跨 Agent Skill 定义
├── make_video.py                  # 统一命令行入口
├── AGENTS.md                      # 混合制生产铁律与 6 步 SOP
├── docs/
│   ├── aesthetic-bible.md         # 高阶视频审美圣经（7 大克制定律 + 4 大高定母版）
│   └── director-playbook.md       # 7 大导演法则与叙事/3D 空间镜头原语
├── templates/
│   ├── stage.html                 # 高定动态舞台模板（45 套原语 + 4 大电影审美母版）
│   └── showcase_3d.html           # 高定审美母版与 3D 原语交互式预览画廊
├── assets/broll_library/          # 本地共享免版权空镜素材池模板
├── src/koubo/
│   ├── audio.py                   # v3 自适应降噪母带、5 套情绪 BGM、17 类拟真多材质微音效
│   ├── media.py                   # 原生 media_clips 4 态布局与 PIL 浮点亚像素推镜
│   ├── stock.py                   # 本地优先 + 多渠道无版权视频/图片检索与熔断
│   ├── receipts.py                # Playwright 2× DPI 真实网页证据实拍与高亮
│   ├── ledger.py                  # SHA-256 防复用台账与视觉审片评分
│   ├── graphics.py / compose.py   # 透明叠层 HTML 渲染、四层合成与 Punch Zoom
│   ├── jianying.py                # 剪映专业版独立 B-roll + 双路音效多轨草稿导出
│   └── qa.py                      # 8 维自动化 QA 门禁与审片接触表
└── tests/test_hybrid_engine.py    # 全链路自动化单元测试套件
```

---

## 运行测试

```powershell
.venv\Scripts\python.exe -m unittest discover -s tests -v
```

---

## 开源参考与致谢

本引擎的多源语义路由、亚像素推镜、防复用台账、人声挖槽混音、阻断式成片 QC 门禁与审片接触表设计融合借鉴了以下优秀开源思路：
- [louisedesadeleer/b-roll-finder](https://github.com/louisedesadeleer/b-roll-finder)
- [ArtCog/chatmonteur](https://github.com/ArtCog/chatmonteur)（MIT）
- [iart-ai/b-roll-skills](https://github.com/iart-ai/b-roll-skills)
- [nateherkai/herk-edit-kit](https://github.com/nateherkai/herk-edit-kit)

## License

[MIT License](LICENSE)
