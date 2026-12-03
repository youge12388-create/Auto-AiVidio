---
name: sound
description: >-
  Studio-grade motion-graphics sound effect matcher & downloader fused from vibe-motion/sound into Auto-AiVidio (koubo).
  Searches Kenney (local CC0 pack), Freesound (keyless multi-page human-feedback ranked), Mixkit (keyless free SFX),
  and Pixabay (local drop pool) using configurable source priority, evaluates download counts, rating vote counts,
  uploader mic/source descriptions, licenses, and FFmpeg acoustic energy/tail envelopes before binding SFX to video scenes.
---

# Sound Skill · 多源动效音效智能检索与声学质检（融合 `vibe-motion/sound`）

本技能融合了开源项目 [`vibe-motion/sound`](https://github.com/vibe-motion/sound)（浙大猫学长）的演播级动效音效选材方法论与 `Auto-AiVidio (koubo)` 多源混音引擎，为 AI Agent 提供**免耳朵也能选出精准实录音效**的完整工作流。

## 1. 音效库搜索优先级配置

全局默认检索优先级配置在 `assets/audio/sfx_sources.json`（可通过 `--sources` 或环境变量 `KOUBO_SFX_SOURCES` 临时覆盖）：

1. **`kenney`（默认第 1 顺位 · 零网络 36/36 全实录包）**：随仓 `assets/audio/custom/` 已实现 **36/36 全槽位真实商用 Foley 实录 WAV**（22 Kenney CC0 + 1 Wikimedia CC0 + 10 Freesound CC0 + 3 Mixkit Free，均已去静音 48kHz 标准化），零延迟免署名开箱即用。
2. **`freesound`（默认第 2 顺位 · 免 Key 社区口碑榜）**：融合 `vibe-motion/sound` 核心机制——免 API Key 并发抓取 3 页相关度搜索结果并按下载量重排（防止无关爆款环境音抢榜），同时提取下载量（`↓downloads`）、评分与投票人数（`★rating(votes)`）、上传者设备/音源原话描述与许可证，自动拉取 ~190kbps HQ MP3（若 `.env` 配了 `FREESOUND_API_KEY` 亦自动兼容兜底）。
3. **`mixkit`（默认第 3 顺位 · 免 Key 商用短音效）**：免费商用 Mixkit 动效库（免署名），多词自动核心词回退，适合利落的 Whoosh / Click / Paper Slide。
4. **`pixabay`（默认第 4 顺位 · 本地投放池）**：恪守 Pixabay Cloudflare 403 反爬边界，不绕过挑战；自动索引用户手动存放于 `assets/audio/pixabay/` 的音效。

查看当前优先级、可用源与 36 槽位实录覆盖率：
```bash
<PY> make_video.py sfx sources
```

## 2. 核心命令速查

```bash
# 1) 按英文关键词跨多源搜索（默认许可 --license by：CC0 + 署名；可切 --license cc0 仅免署名）
<PY> make_video.py sfx search "soft whoosh" --license cc0 --max-dur 1.0 --urls

# 2) 按中文动效动作或 36 类槽位名自动转英文词 + 推荐时长上限直接匹配
<PY> make_video.py sfx match "卡片飞入 0.3秒" --license cc0 --urls
<PY> make_video.py sfx match camera_shutter --external --license cc0 --urls

# 3) 指定源优先级（例如仅搜 Freesound + Mixkit）
<PY> make_video.py sfx search "paper slide" --sources freesound,mixkit --license by -n 6 --urls

# 4) 6 路并发下载（传入项目目录自动落盘至 projects/<name>/assets/sfx/，默认去静音标准化为 48kHz WAV 并输出 12 格能量包络）
<PY> make_video.py sfx get projects/<name> fs:71852 mk:1492

# 5) 一键将精选 CC0 实录音效升级覆盖到全局 36 槽位（写入 assets/audio/custom/<slot>.wav + sfx_manifest.json）
<PY> make_video.py sfx get projects/<name> fs:<id> --promote-slot camera_shutter

# 6) 声学质检本地音效（查看时长、前导静音、峰值时刻、尾音长度、波峰因数与 12 格 ASCII 能量包络条）
<PY> make_video.py sfx inspect projects/<name>/assets/sfx/*.wav

# 7) 项目级一键自动配音闭环：自动解析 storyboard.json 中的 sfx_query / "search:<关键词>"，或加 --bespoke 为项目拉取外部专属实录并自动绑定
<PY> make_video.py sfx autofill projects/<name> --license cc0
<PY> make_video.py sfx autofill projects/<name> --bespoke --max-clips 4 --license cc0
```

> **支持声明式 `sfx_query` 自动绑定**：编写 `storyboard.json` 时，可直接写 `{"t": 4.2, "sfx_query": "卡片飞入 0.3秒"}` 或在 scene 中写 `"sfx": "search:paper slide"`，随后运行 `make_video.py sfx autofill projects/<name>`（或在渲染时附加 `make_video.py render projects/<name> --autofill-sfx`），引擎会自动搜索、去静音标准化并回写绑定相对路径到 `storyboard.json`（保留 `.sfx_autofill.bak.json` 备份）。

## 3. 选材铁律（Reading the Signals · 源自 `vibe-motion/sound`）

AI Agent 无法直接“听见”音频，必须综合人类留下的反馈信号与 FFmpeg 声学测量结果决策：

1. **下载数 + 评分人数优先于小样本满分**：
   - 优先选择贴合画面动作且下载量高的候选，向用户推荐时直接引用数据（如 `↓7775 ★4.5(61)`）。
   - **高评分人数远胜高平均分**：`★4.4(380)` 的可信度远高于 `★4.9(6)`。
2. **精读上传者描述（最接近“试听”的文本证据）**：
   - 警惕并剔除带 `built-in mic`、`phone mic`、`made with my mouth`、`vocal imitation` 等低保真/口技标记的候选（引擎已自动打 `[!lofi_desc:...]` 告警）；
   - 优先选择标注具体录音设备（`Zoom H/F`、`Sound Devices`、`Tascam`、`Sennheiser`、`Rode`）或明确物理发声体（如 `"cork from a wine bottle"`、`"cardboard sliding on desk"`）的实录。
3. **严格把关商业许可证**：
   - `CC0`、`Mixkit Free`、`Pixabay Content License` 均免署名可商用；
   - `BY`（Attribution）可商用但需保留署名，`sfx get` 会自动写入 `sfx_credits.json`；
   - 商用成片严禁使用 `BY-NC`（引擎默认 `--license by` 已过滤，QA 门禁也会巡检 `sfx_credits.json` 告警）。
4. **绝不盲信高热度，必查时长与声学包络**：
   - 热门 `"thud"` 可能是 3 秒电影低频轰鸣，热门 `"whoosh"` 可能是 8 秒火焰燃烧！搜索时务必加 `--max-dur`（UI/卡片建议 `<= 0.8s`，转场建议 `<= 1.5s`）。
   - 下载后检查 `sfx get` / `sfx inspect` 输出的 `onset`（前导静音）、`peak`（能量峰值时刻）、`tail`（衰减尾音）与 12 格包络 `env=[▁█▆▃▂▁▁▁▁▁▁▁]`；默认去静音标准化可自动裁掉拖拍前导静音。
5. **批量一次并发下载**：
   - Freesound 单连接限速约 `~80 KB/s`，务必把全部选中的 `fs:<id>` 合并到同一条 `sfx get` 命令中走 6 路并发拉取。

## 4. 在 `storyboard.json` 中使用项目专属音效

下载到 `projects/<name>/assets/sfx/` 的音效可立即在当前项目分镜中生效（同步进入 `final.mp4`、`output/stems/sfx.wav` 与剪映双路动效轨，并自动享受人声闪避、Vocal Pocket 让位 EQ 与安全峰值护栏）：

- **方式 A（在 `audio.sfx_cues` 显式指定路径或文件名）**：
  ```json
  "sfx_cues": [
    { "t": 4.2, "name": "card_whoosh", "path": "assets/sfx/fs_71852_digital_whoosh_soft.wav", "gain": 0.9 }
  ]
  ```
- **方式 B（在 `scenes[i].sfx` 直接引用相对路径或 stem）**：
  ```json
  { "start": 4.0, "end": 8.0, "template": "saas_compare_flow", "sfx": "assets/sfx/mk_1492_cinematic_whoosh.wav" }
  ```
- **方式 C（项目级覆盖内置槽位）**：将文件命名为 `projects/<name>/assets/sfx/whoosh_cut.wav`，即可仅在当前项目覆盖 `whoosh_cut` 槽位。
- **方式 D（全局升级 36 槽位）**：下载时附加 `--promote-slot <slot>`，直接写入 `assets/audio/custom/<slot>.wav` 并更新 `sfx_manifest.json`，所有后续项目自动受益。
