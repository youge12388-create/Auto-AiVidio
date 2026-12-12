# Vibe Motion Core (`vibe/`)

极简、高上限、零模板锁死的 AI-Native 3D 口播动效引擎（仅 3 个核心文件，彻底告别臃肿模板墙）。

## 为什么重构为 4 节点流程？

旧版 `make_video.py` 适合多轨口播与信息图混剪，而 **Vibe Motion** 采用 AI-Native 3D/物理编导范式：**音频与手势做主时钟 → AI 直接用 3D/物理积木写专属 `film.js` → 浏览器锁帧 60fps 渲染 → FFmpeg 硬件直出**。

## 3 个核心文件

- `vibe/vibe_kit.js` — 轻量级 3D 与物理积木库（自适应非 1080p 画幅 `VibeKit.W/H`、自由主题令牌 `applyTheme()`、解析阻尼弹簧 `spring()`、手势路径样条 `samplePath()`、真双面 3D 翻牌 `createFlipCardMesh()`、逐字 3D 动态文字 `createKineticText()`、画框媒体/锁帧视频卡与外部 HUD `createFramedMediaCard()`、3D 节点星座图谱 `createNodeGraph()`、液态铬/虹彩/磨砂玻璃 Shader、3D 挤出棱柱条、4 采样透明快门模糊、`depthLayer: "auto"` 自动前后景人物夹心分层；**Cinema Micro-3D 光学与实体物理管线**：棚拍软箱环境反射 `createStudioEnvMap()`、动态跟随软阴影 `enableStudioShadows()` + `studio.setShadowCenter()`、HDR + `DepthTexture` 32-tap Vogel 螺旋光学浅景深虚化 + 柔光泛光 + ACES Filmic + N 采样线性 HDR 物理快门动态模糊 `studio.configureOptical()`、倒角实体 3D 桌面/窗口/按钮/通知条/文件图标工厂 `VibeKit.Geo.*`、挤压拉伸跳跃物理 + 程序坞连带波浪 + 一镜到底自动跟焦机位 `VibeKit.Physics.*`、以及**词级语音同步控制器 `VibeKit.Speech`**）。
- `vibe/stage.html` — 通用多幅面双模舞台（读取 `window.__VIBE_VIEWPORT`、`window.__VIBE_SPEECH`、`window.__VIBE_SUBTITLES` 与 URL `?w=&h=&speechData=`，原生支持 16:9 与 9:16 竖屏，内置 `dark_pill` / `light_glass` / `cinema_clean` / `none` 多风格适配字幕）：双击项目内 `preview.html` 可在浏览器 60fps 实时拖动预览；无头渲染模式下按 `window.__vibeRender(t, pass)` 绝对锁帧，数学上 0 掉帧。
- `vibe.py` — 极简 CLI（`voice` / `analyze` / `preview` / `render`，原生打通 Doubao Seed Audio 1.5 配音、词级语音骨架、本机 Whisper、ONNX 人物抠图、`koubo.framecache` 确定性视频抽帧、RTX WebGL 2.0、NVENC 硬件编码、STFT 降噪、真实 BGM 自动闪避、0ms 峰值对齐微音效与自动归档）。

**实拍 3D 相机追踪**。运行 `vibe.py track projects/<name> --input "<原片.mp4>"`，先看诊断图确认桌面贴合。预览通过 `?trackData=` 加载轨迹，渲染直接注入，两者均从 `ctx.track` 读取。用 `VibeKit.AR.createLightRigFromTrack` 布光，将 `createShadowCatcher(...).mesh` 和 `createDepthOccluder(...).group` 加入场景，角色开启 `castShadow`。每帧调用 `VibeKit.AR.applyTrackedCamera(ctx.camera, ctx.track, t)`，用 `ar_tracked` 合成。移动前景可在追踪时加 `--occluder-box x,y,w,h`（归一化）和 `--occluder-frame N`，用 `ar_occluded` 让物体遮罩在最终合成时挡住后层。

## 端到端 5 步人机协同工作流（含双硬停交互闸口）

> **强制前置交互原则**：严禁未经用户确认方案与预览图就偷跑 `render`（即使需求说“文案/动效你来安排”，也只是创意委托而非跳过确认）。`vibe.py render` 已内置门禁校验，必须先生成 `output/preview_sheet.jpg` 并获用户批准后传 `--approved` 方可渲染。

### 1. 分析原片或 BGM（只读分析，不写视频代码）
```powershell
.venv\Scripts\python.exe vibe.py analyze projects/<name> --input "<原片.mp4>"
```
产出 `timeline.json`（词级时间轴 + 重音峰值）、`cues_sheet.jpg`（带空间网格的手势帧图）、`cache/matte.mp4`（防闪烁时域平滑 ONNX 抠图）与一键实时预览入口 `preview.html`。纯 BGM 卡点片则提取干净 BGM 区间、BPM 与频谱包络。

### 2. 【硬停闸口 1】先出策划方案问用户确认（动工前必停）
在编写 `film.js` 之前，先向用户呈报完整策划案（写入 `projects/<name>/plan.md`）：
- 视觉调性、配色板、画幅与字幕样式；
- 音乐/口播卡点节拍结构与分段；
- 逐幕文案、字幕、页面动画与 3D 镜头设计。

等待用户拍板或给出修改意见后，再进入下一步编码。

### 3. 按确认方案编导专属 `projects/<name>/film.js` + 生成预览拼图
AI 对照确认后的方案与时间轴，调用 `VibeKit.defineFilm({...})` 编写本片专属 3D 镜头与 0ms 精确同步的 `sfx[]`（纯 BGM 无口播片在 `meta` 中设 `audioMode: "bgm_direct"` 与 `bgmFile` 保留立体声母带），随后运行关键帧预览抽帧：
```powershell
.venv\Scripts\python.exe vibe.py preview projects/<name> --times "1.3,2.0,3.5,8.5,12.2"
```

### 4. 【硬停闸口 2】发预览图给用户验收（渲染前必停）
- **实时拖动**：用户可直接用 Chrome 打开 `projects/<name>/preview.html`（空格播放 / 左右键逐帧微调）；
- **合成抽帧拼图**：先自检修复溢出/遮挡，再将 `projects/<name>/output/preview_sheet.jpg` 展示给用户验收；收到用户明确批准后，才能进入整片渲染。

### 5. 60fps 锁帧渲染 + 0ms 音效母带直出
```powershell
.venv\Scripts\python.exe vibe.py render projects/<name> --fps 60 --workers 4 --approved
```
输出 `projects/<name>/output/final.mp4`（1920×1080 @ 60fps，`h264_nvenc` + 降噪人声或直通立体声 BGM + 0ms 采样级微音效）。仅当用户原话明确要求“跳过确认直接渲染出片”时，才允许使用 `--skip-gate`。

## 纯文案配音直通 60fps 电影级 3D（Script-Driven Voiceover 3D）

无需拍摄真人视频原片，直接用文案生成高质量纯人声干声 + 词级语音骨架，驱动 60fps 电影级微缩 3D 动画：

```powershell
# 1) 一键生成豆包纯人声干声 + 字幕 + 词级语音骨架（零黑屏视频、零无效抠像）
.venv\Scripts\python.exe vibe.py voice projects/<name> --script projects/<name>/script.md --voice yunzhou --style blogger_sharp
# 或导入已有外部配音 WAV：
# .venv\Scripts\python.exe vibe.py analyze projects/<name> --voice "<配音.wav>"
```

在 `projects/<name>/film.js` 中即可直接调用：
- `meta`: `{ audioMode: "voice", bgm: "bgm_groove_tech", bgmSilenceRanges: [[10.5, 12.2]], masterProfile: "viral_explainer", subtitleStyle: "light_glass" }`（省略 `subtitles` 或设 `"auto"` 即自动载入 `subtitles.json`）；
- `ctx.speech.cue(t, "关键词", 0.42, { stiffness: 260, damping: 18 })`：念到该词瞬间确定性触发 3D 镜头/物理动画；
- `ctx.speech.wordTime("关键词", { snapPause: true })`：读取精确起止秒数（可选提前 120ms 吸进气口停顿）；
- `ctx.speech.energy(t)`：读取 20Hz 人声能量（`0..1`）驱动 3D 主角说话弹跳、波形或呼吸光效；
- `subtitleStyle` 支持 `"dark_pill"`（默认深色胶囊）、`"light_glass"`（适合亮调苹果/皮克斯微缩 3D 的瓷白毛玻璃）、`"cinema_clean"`（极简电影无框字）、`"none"` 及自定义对象覆写。

## Route A：2D 二次元 / 随机虚拟角色模式（零抠图毛边 + 提速 3–4×）

- 将任意透明底 PNG 角色图放入 `projects/<name>/assets/char_main.png`（配合 `assets/studio_bg.jpg` 与 `assets/cards/card_01..14.jpg`）；
- 在 `film.js` 中调用 `VibeKit.createAnimePuppet(charImg, {...})` 直接将角色放进 Three.js `z = 0` 平面（自动驱动音频口型、周期眨眼、发牌弹性后坐力，并与周围 3D 卡片共享真实硬件 Z-Buffer 遮挡）；
- `passMode()` 返回 `"full"` 时全程单通道 CDP JPEG 抓帧，**彻底告别视频抠图发虚，渲染提速 3–4 倍**；更换角色只需替换 PNG 文件即可实现“随机人物”。

