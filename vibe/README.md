# Vibe Motion Core (`vibe/`)

极简、高上限、零模板锁死的 AI-Native 3D 口播动效引擎（仅 3 个核心文件，彻底告别臃肿模板墙）。

## 为什么重构为 4 节点流程？

旧版 `make_video.py` 依赖 9,251 行 `stage.html` + 57 套 JSON 固定模板 + 多层 Python 规则中间件，容易把 AI 锁死在“填 JSON 表单”里。  
**Vibe Motion** 采用完全不同的范式：**音频与手势做主时钟 → AI 直接用 3D/物理积木写专属 `film.js` → 浏览器锁帧 60fps 渲染 → FFmpeg 硬件直出**。

## 3 个核心文件

- `vibe/vibe_kit.js` — 轻量级 3D 与物理积木库（解析阻尼弹簧 `spring()`、手势路径样条 `samplePath()`、液态铬/虹彩/磨砂玻璃 Shader、3D 挤出棱柱条、6 采样 GPU 快门动态模糊、`depthLayer: "auto"` 自动前后景人物夹心分层）。
- `vibe/stage.html` — 通用双模舞台：双击项目内 `preview.html` 可在浏览器 60fps 实时拖动预览；无头渲染模式下按 `window.__vibeRender(t, pass)` 绝对锁帧，数学上 0 掉帧。
- `vibe.py` — 3 命令极简 CLI（复用本机 Whisper、ONNX 人物抠图、RTX WebGL 2.0、NVENC 硬件编码、STFT 降噪与 36 槽 CC0 实录微音效）。

## 端到端 4 步工作流

### 1. 分析原片（音频主时钟 + 手势线索 + 时域平滑人物遮罩）
```powershell
.venv\Scripts\python.exe vibe.py analyze projects/<name> --input "<原片.mp4>"
```
产出 `timeline.json`（词级时间轴 + 重音峰值）、`cues_sheet.jpg`（带空间网格的手势帧图）、`cache/matte.mp4`（防闪烁时域平滑 ONNX 抠图）与一键实时预览入口 `preview.html`。

### 2. AI 编导专属 `projects/<name>/film.js`
AI 对照 `timeline.json` 与 `cues_sheet.jpg`，调用 `VibeKit.defineFilm({...})` 自由编写本片专属 3D 镜头与 0ms 精确同步的 `sfx[]` 列表——不受固定模板限制。

### 3. 5 秒实时/关键帧验收
- **实时拖动**：直接用 Chrome 打开 `projects/<name>/preview.html`（空格播放 / 左右键逐帧微调）。
- **合成抽帧**：运行下面命令 10 秒产出真实抠图合成拼图 `output/preview_sheet.jpg`：
```powershell
.venv\Scripts\python.exe vibe.py preview projects/<name> --times "1.3,2.0,3.5,8.5,12.2"
```

### 4. 60fps 锁帧渲染 + 0ms 音效母带直出
```powershell
.venv\Scripts\python.exe vibe.py render projects/<name> --fps 60 --workers 4
```
输出 `projects/<name>/output/final.mp4`（1920×1080 @ 60fps，`h264_nvenc` + STFT 降噪人声 + 自动闪避 BGM + 0ms 立体声采样级微音效）。

## Route A：2D 二次元 / 随机虚拟角色模式（零抠图毛边 + 提速 3–4×）

- 将任意透明底 PNG 角色图放入 `projects/<name>/assets/char_main.png`（配合 `assets/studio_bg.jpg` 与 `assets/cards/card_01..14.jpg`）；
- 在 `film.js` 中调用 `VibeKit.createAnimePuppet(charImg, {...})` 直接将角色放进 Three.js `z = 0` 平面（自动驱动音频口型、周期眨眼、发牌弹性后坐力，并与周围 3D 卡片共享真实硬件 Z-Buffer 遮挡）；
- `passMode()` 返回 `"full"` 时全程单通道 CDP JPEG 抓帧，**彻底告别视频抠图发虚，渲染提速 3–4 倍**；更换角色只需替换 PNG 文件即可实现“随机人物”。

