# 对标视频音频、音效与节奏工程深度法医拆解报告（V1–V7 vs `auto-AiViedio` 现状审计与升级方案）

> **研究范围**：完整法医级拆解 `C:\Users\w\Downloads\对标拆解视频` 下全部 7 条标杆视频（`V1`–`V7`），结合 **FFmpeg EBU R128 响度仪 + 48kHz STFT 多频段/Mid-Side 声学分解 + Faster-Whisper 词级时间戳语速测算 + 30fps OpenCV 视觉切镜/运动脉冲对齐 + 原始音频片段逐段实听**，并与 `d:\codex-all\auto-AiViedio` 现有双引擎（`make_video.py` / `vibe.py`）音频管线及 36 槽 SFX / 5 套 BGM 资产逐项对标。
>
> **配套可视化证据图表（位于 `d:\codex-all\auto-AiViedio\docs\research\audio_charts\`）**：
> - `d:\codex-all\auto-AiViedio\docs\research\audio_charts\01_macro_loudness_pacing_comparison.png`（全 7 片响度/动态/语速/BGM 比/闪避/切镜声画提前量对比）
> - `d:\codex-all\auto-AiViedio\docs\research\audio_charts\02_energy_arcs_and_bgm_switches.png`（全 7 片完整时间轴能量弧线、立体声宽与 BGM 段落切换点）
> - `d:\codex-all\auto-AiViedio\docs\research\audio_charts\03_v1_highlights_microscope.png`（V1 五大用户高亮动效时刻 5ms 频谱 + 30fps 画面运动 + 词级对齐显微镜）
> - `d:\codex-all\auto-AiViedio\docs\research\audio_charts\04_v2_highlights_and_repo_sfx_audit.png`（V2 两大用户高亮时刻显微镜 + 仓内 36 槽 SFX 峰值滞后与人声频段冲突审计）

---

## 1. 核心结论摘要（Executive Summary）

对全部 7 条对标视频的声学测量与逐段实听揭示：**高完播率、高级质感的“节奏爽感”并不来自把音效堆满，而是来自 4 套截然不同的音频原型（Archetype）以及 6 个决定生死的工程细节**。对照这 6 个细节，我们发现现有 `auto-AiViedio` 音频管线存在多处隐蔽但致命的结构性缺口：

1. **声画对齐方向完全反了（最关键的“AI 迟钝感”根因）**：
   - 在 7 条对标视频中，**5 条高能/卡点片（V1/V2/V5/V6/V7）的转场与音效瞬态中位数均领先画面切镜 `-5 ms` 至 `-47 ms`**（声音比画面提前 0.2–1.5 帧“拉动”视觉切换），V4 做到 `+3 ms` 零误差锁定。
   - 反观现有管线：`src/koubo/scaffold.py`（L542）硬编码在镜头起点 **`+80 ms` 之后** 才放 SFX；更严重的是 `src/koubo/audio.py`（L2454）与 `vibe.py`（L740）均按音频文件**起始点 `0 ms`** 对齐而非按**声学峰值 `peak_time_sec`** 对齐——经实测，`assets/audio/custom/riser_hit.wav` 峰值在 **`919 ms`**、`warm_swell.wav` 在 **`408 ms`**、`camera_shutter.wav` 在 **`258 ms`**、`bumper_hit.wav` 在 **`195 ms`**、`whoosh_cut.wav` 在 **`102 ms`**！这导致现有成片音效比视觉落点普遍 **晚了 `+180 ms` 到 `+999 ms`**！
2. **仓内“5 套真实无版权 BGM”实际上磁盘缺失，线上静默回退到了死闷合成器循环**：
   - `d:\codex-all\auto-AiViedio\assets\audio\custom\manifest.json` 登记了 5 首 Kevin MacLeod CC-BY 3.0 真曲目，但 `assets\audio\custom\` 目录下**没有任何 `bgm_*.wav` 文件**！
   - `audio.py`（L1333–L1350）自动静默回退到 `assets\audio\v3\bgm_*.wav`（仅 18–35 秒的纯 NumPy 正弦波合成循环，质心 `169–390 Hz`，**`>4 kHz` 高频能量 `0.00%–0.02%`**，毫无编曲起承转合）；而 `vibe.py`（L700）甚至硬编码只读 `ASSETS_AUDIO_V3_DIR`，永远不会加载真实定制 BGM！
   - 对比 V1/V2（同一首 110.5 BPM 高品质 Funk 曲目自带 `7s 进歌 → 41.5s 副歌铜管拉起 → 79.5s 间奏抽离 → 112.5s 二段高潮` 的天然编曲张力）与 V4（猫学长 3 幕配乐 + `单声道近场钢琴 → 宽立体声弦乐高潮 → 单声道钢琴收尾` 的声场宽度弧线），差距是指数级的。
3. **整体响度偏弱 4–7 LU、BGM 铺底过虚且闪避幅度不够**：
   - 7 条对标视频整体响度稳定落在 **`-9.6` 至 `-14.8 LUFS`**（口播爆款 V1/V2/V5 集中在 **`-9.6` 至 `-11.1 LUFS`**，LRA 紧致到 **`1.7–2.0 LU`**），在手机外放环境下瞬间抓住注意力。
   - 现有 `audio.py` 人声有效段校准到 `-15.5 dBFS`（整体约 `-17.0 LUFS`），BGM 经 `0.78×` 收敛 + Vocal Pocket 挖槽后有效低至人声下 **`-23 dB`**，停顿闪避释放（`idle_boost=1.32`）仅有 **`+2.4 dB`**——远不如 V1/V2/V5（`-9.0` 至 `-10.7 dB` 铺底、`+3.6` 至 `+11.0 dB` 气口抬升）与 V3/V4（气口/展示段 `+12` 至 `+14 dB` 自由呼吸）。
4. **核心基础槽位 `whoosh_cut` / `swoosh_reverse` 声学选材失真，且 25/36 槽为纯单声道**：
   - 对全部 36 个 `assets/audio/custom/*.wav` 做频谱审计发现：`whoosh_cut.wav`（`open_001.ogg`）与 `swoosh_reverse.wav`（`close_001.ogg`）质心竟高达 **`11,908 Hz` / `11,939 Hz`**（77% 能量在 8kHz 以上、纯单声道、时长仅 0.148s），再经过 `audio.py` 的 7kHz 柔和高切后几乎只剩微弱高频嘶声，完全不是对标片中丝滑宽厚的 `300–2500 Hz` 立体声空气感 Whoosh；且 `swoosh_reverse` 峰值在 `3 ms`（开端），根本不是“反向吸气”包络！
   - 此外，36 槽中有 **25 槽为 100% 纯单声道（`Side/Mid = 0.00`）**，且 **17 槽将 60%–100% 能量直接堆在 `200–3000 Hz` 人声核心共振峰带**。
5. **防撞冷却门禁误杀“连续微动效”与“复合二段音效”**：
   - `audio.py`（L2268–L2289）硬性规定 `min_gap = 0.65s`（curated）/ `0.38s`（rich）、`explicit_min_gap = 0.35s`、`same_cd = 4.5s`（显式 `1.4s`）。
   - 这导致像 **V1 `~0:03` 五字逐个弹出（每字间隔 130–180ms）**、**V1 `0:28–0:29` 3D 卡片翻转（`-117ms` 空气甩动 + `0ms` 清脆扣合 + `+400ms` 第二张卡片跟翻）**、**V1 `1:16–1:18` 计数滚动与时间线节点级联（100–200ms 步进）** 全部会被现有碰撞器强行砍成只剩 1 声！
6. **`scaffold.py` 存在隐性字段 Bug 且与 `audio.py` 语义映射互相打架**：
   - `scaffold.py`（L544）写入 `"volume": 0.68`，但 `audio.py`（L1918）读取的是 `cue.get("gain", 0.95)`，导致配置失效；同时 `scaffold.py` 在每个镜头 `start + 0.08s` 机械轮转 `_SFX_ROTATION` 并标记为 `explicit=True`，触发 `_near_explicit(st, 0.7)` 直接屏蔽了 `audio.py` 精心设计的 27 套模板专属材质音色映射（`tpl_enter_map`）！

---

## 2. 七条对标视频全景声学量化对比表

> **说明**：V6 与 V7 经实听与 Whisper 校验确认均为 **0% 旁白纯音乐 + 动效/产品演示片**；V1–V5 为中文口播片（均由 Faster-Whisper `small` 提取词级时间戳以精确区分真实说话段与真实气口停顿）。“视效耦合 SFX/分”统计与画面切镜/运动突刺在 `±220 ms` 内耦合的独立动效事件簇；“显著瞬态/分”包含独立于画面切镜的强声音点睛与乐句重音。

| 编号与视频 | 类型原型 | 时长 / 规格 | 音频编码 / 码率 | 集成响度 `I` (LUFS) | 动态范围 `LRA` (LU) | 真峰 `TP` (dBTP) | 说话占比 / 气口停顿 | 综合语速 / 有效语速 | BGM 风格与 BPM | BGM/人声比 (停顿差) | 气口闪避抬升 (Sub / Side) | 视效耦合 SFX/分 (显著瞬态/分) | 视觉切镜/分 | 切镜配 SFX 率 & **声画偏移中位数** |
| :--- | :--- | :--- | :--- | ---: | ---: | ---: | :--- | :--- | :--- | ---: | :--- | :--- | ---: | :--- |
| **V1** `one-video_400万播放的财经视频...` | **A. 爆款财经/AI 精讲**（Fred） | `167.4s`<br>1080p@30 | AAC 44.1k<br>55.4 kbps | **-11.1** | **2.0** | -1.6 | 92.7% / 7.3%<br>(26 停顿≥0.2s) | **311 字/分**<br>(5.59 字/秒) | 现代科技电音 Funk<br>**110.5 BPM**（4 段编曲） | **-9.6 dB** | `+1.1 dB` / **`+3.6 dB`** | **19.7/分**<br>(16.8/分) | 12.9/分 | 72.2%<br>**`-25 ms` (超前)** |
| **V2** `two-video_AI剪一期视频要多久...` | **A. AI 工作流拆解**（Fred） | `151.3s`<br>1080p@30 | AAC 44.1k<br>56.5 kbps | **-9.6** | **1.7** | 0.0 | 90.1% / 9.9%<br>(31 停顿≥0.2s) | **298 字/分**<br>(5.51 字/秒) | 同曲 110.5 BPM Funk<br>**110.5 BPM**（4 段编曲） | **-10.7 dB** | `+0.8 dB` / **`+3.6 dB`** | **13.5/分**<br>(15.1/分) | 5.9/分 | 66.7%<br>**`-5 ms` (超前)** |
| **V3** `three-video_Vibe Motion 实战...` | **B. 3D 动效教程+Showreel 间奏** | `123.5s`<br>720p@30 | AAC 44.1k<br>128.1 kbps | **-14.0** | **2.4** | -4.1 | 89.9% / 10.1%<br>(含 4.5s 展示间奏) | **267 字/分**<br>(4.94 字/秒) | 轻盈科技独立电子<br>**120.5 BPM** | -6.3 dB *(间奏拉满)*<br>*(口播段 -23.7 dB)* | **`+14.0 dB`** / **`+20.7 dB`** *(展示段释放)* | **21.4/分**<br>(36.4/分) | 13.6/分 | **89.3%**<br>`+70 ms` |
| **V4** `four-video_Vibe知识大赏...` | **C. 电影级科普叙事**（猫学长） | `191.7s`<br>1080×1440@30 | AAC 44.1k<br>51.9 kbps | **-13.1** | **2.8** | -1.1 | **80.4% / 19.6%**<br>(22 深度呼吸停顿) | **254 字/分**<br>(5.28 字/秒) | **3 幕定制配乐**：毛毡钢琴→宽立体声弦乐(110.5)→独奏钢琴 | -2.0 dB *(过渡乐段)*<br>*(口播段 -20.6 dB)* | **`+18.4 dB`** / **`+12.3 dB`** *(声场扩张弧)* | **7.8/分**<br>(31.9/分含拟音) | 11.6/分 | 40.5% *(重语义非机械切镜)*<br>**`+3 ms` (零误差)** |
| **V5** `five-video_本周AI大事...` | **A+. 快节奏资讯播报**（Fred） | `126.3s`<br>1080p@30 | AAC 44.1k<br>55.3 kbps | **-11.0** | **1.7** | -1.5 | 89.8% / 10.2%<br>(20 条目停顿) | **279 字/分**<br>(5.19 字/秒) | 弹性科技资讯 House-Funk<br>**112.5 BPM** | **-9.0 dB** | `+2.3 dB` / **`+5.7–11.0 dB`** *(新闻转场顶起)* | **17.1/分**<br>(33.7/分) | 14.3/分 | 73.3%<br>**`-33 ms` (超前)** |
| **V6** `six-video_不会AE，我复刻了68个...` | **D1. 零旁白高燃动效混剪** | `62.6s`<br>1080p@30 | AAC 44.1k<br>58.1 kbps | **-12.9** | **3.2** | -1.4 | **0% 旁白**<br>(纯人声切片+EDM) | 0 字/分 | 高燃 Phonk / Future Bass<br>**129.0 BPM** (Drop+Breakdown) | N/A（纯音乐） | N/A | **37.4/分**<br>(35.5/分) | **35.5/分** | **78.4%**<br>**`-10 ms`** (IQR `-20..+7ms`) |
| **V7** `seven-video_大一开源微信待办...` | **D2. 零旁白产品 UI 律动演示** | `40.0s`<br>1080p@30 | AAC 44.1k<br>61.8 kbps | **-14.8** | **3.0** | +0.2 | **0% 旁白**<br>(纯律动+UI Foley) | 0 字/分 | 法式 Nu-Disco / 律动 Funk<br>**119.5 BPM** (120 锁格) | N/A（纯音乐） | N/A | **13.5 切镜级**<br>**77.9 微交互/分** | 5.0/分 *(大幕内高频UI动画)* | **100.0%**<br>**`-47 ms` (超前)** |
| **对照：`koubo` 现状默认** | `make_video.py` 口播引擎 | 可变<br>1080p@30 | PCM 48k→AAC | **~-17.0** *(偏弱)* | ~4.5 | -1.1 | 随原片/TTS | 随原片/TTS | **5 套 NumPy 正弦合成循环** *(无编曲段落)* | **-23.0 dB** *(过虚)* | 仅 **`+2.4 dB`** *(无呼吸感)* | 18/分(curated) | 10–15/分 | **`+80` 至 `+999 ms` (严重滞后)** |
| **对照：`vibe.py` 现状** | 3D AR / 卡点引擎 | 可变<br>1080p@60 | PCM 48k→AAC | ~-15.5 *(voice)* / 原曲 *(direct)* | ~3.5 | -1.0 | 随模式 | 随模式 | 硬编码 `v3` 合成循环 *(voice)* / 原曲 *(direct)* | ~-18.0 dB | **`+9.6 dB`** *(但无 EQ 避让)* | 手工编写 | 手工编写 | 按文件起点放置 *(无峰值预滚)* |

![七片对标宏观响度、语速、闪避与声画偏移对比](file:///d:/codex-all/auto-AiViedio/docs/research/audio_charts/01_macro_loudness_pacing_comparison.png)

*图 1：7 条对标视频与现有 `koubo` / `vibe.py` 的核心声学指标对比。完整本地路径：`d:\codex-all\auto-AiViedio\docs\research\audio_charts\01_macro_loudness_pacing_comparison.png`。*

---

## 3. 能量弧线、BGM 切换与 7 条对标片逐片法医拆解

![七片完整时间轴能量弧线与BGM段落切换点](file:///d:/codex-all/auto-AiViedio/docs/research/audio_charts/02_energy_arcs_and_bgm_switches.png)

*图 2：7 条对标视频全片 Mid（人声/主混音）、Side（立体声 BGM 宽度）、Sub（低频）与检测到的 BGM 编曲/切歌节点（琥珀色虚线）及视觉切镜点（顶部黄绿刻度）。完整本地路径：`d:\codex-all\auto-AiViedio\docs\research\audio_charts\02_energy_arcs_and_bgm_switches.png`。*

### 3.1 Archetype A：高完播知识/商业/资讯 AI 自动化管线（V1、V2、V5 —— 均源自 Fred 体系）

- **V1（`one-video_400万播放的财经视频...`，167.4s）与 V2（`two-video_AI剪一期视频要多久...`，151.3s）**：
  - **惊人发现**：V1 与 V2 **使用了完全同一首 110.5 BPM 现代电音 Funk / Nu-Disco 精品商业配乐**，我们的频谱创新度（Novelty）检测器在两片中几乎分秒不差地捕获了相同的 4 个编曲切换点：**`7.0–7.5s`（极简低音钩子→加入吉他/Rhodes 律动）→ `41.5s`（主歌→宽立体声铜管与琶音副歌拉升，Side 能量骤增 `+8` 至 `+18 dB`）→ `79.5–80.0s`（副歌→干净抽离的间奏 Breakdown，给中段核心方法论留出专注听感）→ `112.5–113.0s`（二段副歌推向收尾高潮）**。
  - **人声母带**：极度贴耳、中高频（2.5–4 kHz）清晰度强、动态高度紧致（`LRA 1.7–2.0 LU`），整体推至 **`-9.6` 至 `-11.1 LUFS`**（V2 甚至触及 `0.0 dBTP` 极热响度），配速高达 **298–311 字/分**（有效说话语速 `5.51–5.59 字/秒`），几乎零废话。
  - **停顿与 BGM 互动**：每隔 5–8 秒在逻辑换段处留出 **0.4–0.7s 干净气口**（如 V1 `15.78–16.37s`、`31.24–31.96s`），BGM 在气口处迅速顶起 `+3.6 dB` 完成听觉“换页”，完全避免了“连珠炮念稿”的窒息感。
  - **SFX 克制哲学**：虽然底层 Funk 鼓点密集，但真正叠加的视效 SFX 非常克制（V1 `19.7 次/分`、V2 `13.5 次/分`），音量压在人声下 **`-12` 至 `-16 dB`**，绝大多数切镜使用 **提前 `-5` 至 `-25 ms` 的丝滑空气感过渡或极短微点按**，把舞台留给人声和 BGM 律动。
- **V5（`five-video_本周AI大事...`，126.3s）**：
  - 同样由 Fred 全自动剪辑输出，但针对“一分钟速览多条 AI 资讯”的快节奏题材切换为 **112.5 BPM 高弹性 House-Funk 资讯律动曲**（`I = -11.0 LUFS`，`LRA = 1.7 LU`）。
  - **核心亮点——新闻条目“章节顶起 Stinger”**：每条新闻之间（如 `2.4–3.0s`、`14.8–15.7s`、`34.6–35.5s`、`62s` 可灵、`72s` Suno）固定安排 **0.4–0.9s 真空停顿 + BGM 猛然抬升 `+5.7` 至 `+11.0 dB` + 一记清脆转场 Whoosh/Pop**。声音起到了“听觉分隔线”的作用，观众闭眼也能听出换了下一条新闻。切镜 SFX 中位数超前 **`-33 ms`**。

### 3.2 Archetype B：3D 动效实战教程 + Showreel 间奏（V3）

- **V3（`three-video_Vibe Motion 实战...`，123.5s）**：
  - **混音美学**：全 7 片中真峰余量最干净（`I = -14.0 LUFS`，`TP = -4.1 dBTP`），口播语速从容（`267 字/分`，有效 `4.94 字/秒`），120.5 BPM 轻盈科技独立电子 BGM 在说话期间深藏在 **`-23.7 dB`** 以下，极度透明不干扰技术教学。
  - **核心亮点——`1:39.5–1:44.0`（4.5 秒零口播 Showreel 间奏）**：在“全都是刚才这套流程跑出来的实录”说完后，人声完全停下 4.5 秒，**BGM 瞬间解放 `+14` 至 `+20.7 dB` 推至全音量**，配合紧凑的 3D 动效实录与清脆打击/拟音节拍完成视听高潮，随后再顺滑闪避回口播收尾！这完美印证了教程/演示类视频“**讲原理时极度克制，秀效果时音乐全开**”的黄金法则。
  - **SFX 特点**：`89.3%` 切镜配 SFX（全口播片最高），含大量精准贴合台词的界面点击、机械快门（“一张一张精准拍下来”）与轻快滑音，但其中位数略滞后 `+70 ms`，若前移 80ms 爽感会更炸裂。

### 3.3 Archetype C：电影级知识科普与有机拟音大师范本（V4 —— 浙大猫学长）

- **V4（`four-video_Vibe知识大赏｜没有LLM的时代...`，191.7s）**：
  - **最高级的设计——“3 幕定制配乐 + 立体声宽扩张弧（Stereo Width Arc）”**：
    1. **第一幕 · 引入与直觉建立（`0:00–1:03`）**：采用近场几乎单声道（`L ≈ R`）的**温暖毛毡钢琴/八音盒轻拨配乐**；开场 `0:00–0:03` 先给一段俏皮的**三连微弹跳音**引入，讲“生日快乐”配轻灵竖琴微响，讲“生日桌子”配一声**滑稽下坠木鱼/弹簧 Boing 喜剧拟音**，讲“条件概率”升起温暖大提琴/弦乐铺底！
    2. **第二幕 · 核心矩阵演示高潮（`1:03–1:47`）**：在 `63.5s` / `74.0s` 切换至**宽立体声电影感弦乐 + 110.5 BPM 电子钢琴驱动琶音**，Side 声道能量从几乎单声道猛然展开到 **`-3.9 dB`**，视听空间瞬间被撑大！在 `1:24`“只需要干一件事”处推入丝滑上升气浪 Riser。
    3. **第三幕 · 温度参数深度思考与收尾（`1:47–3:12`）**：在 `107s` 收束回**极简私密的独奏钢琴（再次回归近场单声道）**，并在“按概率投骰子”处精准触发**真实物理骰子摇晃落桌 Foley**！尾声用钢琴和弦与微钟声自然落定。
  - **呼吸感哲学**：V4 有效说话速度并不慢（`5.28 字/秒`），但全片刻意留出 **`19.6%` 停顿与音乐视觉消化时间**（综合 `254 字/分`），切镜配 SFX 仅 `40.5%`——**绝不为了切镜而机械配 Whoosh，而是把 100% 音效预算花在“语义具象化”（喜剧反转、投骰子、矩阵展开）上**，且同步精度高达 **`+3 ms`**！

### 3.4 Archetype D：零旁白纯音乐卡点动效与产品演示（V6、V7）

- **V6（`six-video_不会AE，我复刻了68个国外顶级...`，62.6s）**：
  - **0% 旁白**，以一首 **129.0 BPM 高燃 Phonk / Future-Bass** 作为绝对主轴：`0:00–0:16.5` 节奏人声切片（"ah-ah-ah"）蓄力爬坡 → `0:16.5` 重低音 Drop 全面爆发 → **`0:48.5–0:55.5` 电影级超低频 Boom 抽空断层（Breakdown）** → `0:55.5–1:02.6` 弦乐重拍收尾。
  - **帧级视觉卡点**：全片切镜高达 **`35.5 次/分`**（平均 1.69 秒一镜），**`78.4%` 切镜锁定在强音频瞬态上，偏移中位数 `-10 ms`（四分位距 IQR 仅为 `-20 ms` 至 `+7 ms`，误差小于 1 帧！）**。
- **V7（`seven-video_大一开源微信待办...`，40.0s）**：
  - **0% 旁白**，以极度稳固的 **119.5 BPM（120 BPM 锁格，`conf=0.64`）法式 Nu-Disco / Funk 贝斯律动** 为骨架（`I = -14.8 LUFS`），视觉大镜头仅 `5.0 次/分`，但画面内部充斥着**以 120 BPM 八分/十六分音符网格量化的高频 UI 交互拟音（`77.9 次/分`）**——轻脆气泡 Pop、玻璃微点、丝滑划动、数据展开时的上行音阶琶音！
  - **100% 视觉大转场锁定节拍网格与 SFX 瞬态**（中位数提前 `-47 ms`，即提前约 1.5 帧预热切入）。

---

## 4. 七大用户高亮动效时刻 5ms 显微镜拆解（V1 & V2）

> 我们对用户明确指出的 7 个高光视觉时刻进行了 **5ms STFT 频谱 + 30fps 逐帧运动量 + Faster-Whisper 词级时间戳 + 原始音频片段实听 + 关键帧核验** 五维交叉拆解。

![V1五大用户高亮时刻5ms音频频谱与画面运动同步显微镜](file:///d:/codex-all/auto-AiViedio/docs/research/audio_charts/03_v1_highlights_microscope.png)

*图 3：Video 1 五大高亮时刻的 5ms 频谱（0–10 kHz）、30fps 画面运动曲线（亮黄绿线）、立体声/SFX 瞬态线（青色虚线）与 ASR 词级时钟。完整本地路径：`d:\codex-all\auto-AiViedio\docs\research\audio_charts\03_v1_highlights_microscope.png`。*

| 高光时刻 | 画面与口播台词（精确时间轴） | 实测声学显微镜细节（5ms 精度） | 听感精髓与可复刻密码 |
| :--- | :--- | :--- | :--- |
| **1. V1 `~0:03`<br>五字逐个弹出** | `[2.32-3.58s]` “全·是·AI·剪·的”<br>`2.50s` 后台数字退暗 → 5 字在 `2.60 / 2.77 / 2.90 / 3.13 / 3.40s` 逐个弹性弹出（步距 **130–180ms**） | • `2.510s`（**提前 `-90 ms`**）：软立体声微浪引入（`side=-14.8 dB`，质心 `465 Hz`）<br>• `2.835 / 2.915 / 3.000 / 3.055s`：间隔 **55–85ms** 的极轻高频/上中频微点按（`2.2–2.5 kHz` 渐落至 `600 Hz` 温润收口），声压低至人声下 `-14` 至 `-16 dB` | **绝不用刺耳卡通“啵啵啵”轰炸！** 用极短（35–55ms）、极轻（-15 dB）、微升调的空气/木质微弹音贴着音节走，既给足弹性又不遮挡快语速字头 |
| **2. V1 `~0:15`<br>3D 叠层卡片特效** | `[14.16-15.92s]` “AI到底是怎么剪出这种质感的” → `[15.78-16.37s]` **0.59s 停顿** → `[16.63s]` 硬切白底<br>`14.20–14.60s` 平面卡翻转升维成 4 层 3D 等轴叠层 + 右侧 4 枚胶囊标签 | • `13.875–14.015s`（**提前 `-250 ms`**）：柔和宽立体声空气托举（`s/m=0.53`，质心 `510–1500 Hz`）配合卡片 3D 抬起<br>• `14.615–15.005s`：极轻微颗粒点按（`3.7–4.7 kHz`）对应右侧 4 胶囊依次亮起<br>• **`15.78–16.37s`**：0.59s 真空停顿放开 Funk BGM 抬升 `+3.6 dB`，在 `16.63s` 黑切白前完成听觉深呼吸 | **“提前空气托举 + 切白前留 0.5s BGM 呼吸”**，让视觉黑白主题剧烈反转丝毫不突兀 |
| **3. V1 `0:28–0:29`<br>3D 卡片翻转（字→图）** | `[27.62-29.70s]` “我这套东西，就专门治这两个毛病”<br>`27.97–28.20s` 左卡从黑底文字“画面是假的”3D Y轴翻转成实景图“01 真实画面”；`28.30–28.60s` 右卡接力翻转成“02 组件” | • **`27.850–27.930s`（提前 `-117 ms` 预滚！）**：温厚中低频立体声空气甩动（`side=-3.5 dB`，质心 `338–486 Hz`，`sub=8.9 dB`）<br>• **`28.055s`（翻转 90° 峰值前 `-45 ms`！）**：清脆高频翻面扣合（质心 **`4074 Hz`**，`hi=13.8 dB`）<br>• **`28.125–28.240s`**：温润低频落定（`410–491 Hz`）<br>• **`28.395 / 28.570s`**：右卡跟翻时采用更轻、略高音调的次级微扣声（`-3 dB` 退让） | **教科书级“二段式复合 3D 翻转音效”**：`-110ms` 温厚空气甩动 + `0ms` 4kHz 清脆翻面 Snap + 柔和低频落定；双卡连翻时第二张自动降 3dB + 升调 5% 避免机械复读 |
| **4. V1 `~0:36`<br>克制中幅框图+特效文字** | `[34.78-36.08s]` “发布会和工厂实拍” → `[36.08-39.86s]` “AI会自己去搜、去下载...”<br>深灰画布中央 ~45% 面积圆角中幅图快速切换 3 景（`35.03 / 35.83 / 36.60s`）+ 顶部浮标文字；`37.0s` 框图左移+右侧文件数滚到 `203 条` | • 3 次中幅图快切均只配**耳语级微点按**（`35.045s` `+12ms`、`35.850s` `+17ms`、`36.595s` `-5ms`），**彻底禁用吵闹大 Whoosh**！<br>• `36.595s` 布局从居中框图左移展开代码列表时，给出一记干脆的立体声微推音（`side=-6.0 dB`，`439 Hz`）<br>• **`41.5s`** 台词金句“同一个镜头全片只用一次”落地瞬间，**BGM 编曲跃升入副歌铜管高潮**！ | **短时高频切图（<1s/张）必须降级为极轻 Micro-Tick，严禁每张图都放 Whoosh**；把情绪奖励交给 `41.5s` 的音乐编曲爬升 |
| **5. V1 `1:16–1:18`<br>数字积木墙→时间线图谱** | `[75.35-79.29s]` “财经这一套积木现在有100多块，每期还会新做四成”<br>`75.73s` 切入倾斜 3D 积木墙 + 中央数字 `74→105→107` 高速跳动（`76.0–76.8s`）→ `78.40s` 镜头拉远为横向时间线节点图谱 | • `75.44–75.79s`（**提前 `-200 ms`**）：宽立体声滑入（`side=-1.2 dB`）+ 轻柔低频托底（`sub=12.7 dB`）开启 3D 墙<br>• `76.11 / 76.17 / 76.37 / 76.47 / 76.71s`：间隔 60–240ms 的极轻计数微答声，并在 `76.71s` 数字定格 `107` 时轻柔收锁<br>• **`79.5s`**：展开时间线节点逻辑讲解时，**BGM 主动抽离进入极简间奏 Breakdown（Side 降 `-3.3 dB`）** | 复杂图谱/时间线进入解析期时，**音乐做减法（Breakdown）比加音效更能拉高高级感与信息吸收率** |
| **6. V2 `0:01–0:03`<br>背景流动图片+标题弹出** | `[0.02-3.54s]` “最近一个月，我用AI全自动发了104条视频...”<br>`0.0–1.0s` 倾斜卡片墙在背景持续漂移+顶行小字淡入 → `1.43–1.50s` 紫色巨字 `104 条视频` 强弹锁定 → `3.40s` 右侧涨粉数据浮卡滑入 | • **`0.06–0.41s`**：零死寂瞬间推入宽立体声空气滑音（`s/m=0.53`，`1.5–4.2 kHz`）与弹性贝斯主律动<br>• `0.965s` / `1.43–1.50s` / `3.40s`：紧咬 `110.5 BPM` 节拍的克制柔弹重音，全程不炸耳低音炮，依靠 `-9.6 LUFS` 极紧实人声与弹性 Funk 律动建立“干练专业”的黄金 3 秒钩子 | 开场 0–3 秒靠 **“0ms 零前导空白 + 400ms 轻柔开屏 Whoosh + 立即进入紧凑律动”** 留人，而非吵闹爆炸音效 |
| **7. V2 `~1:23`<br>框内流动视频+框外排版文字** | `[80.32-85.60s]` “挑出节奏、画面或口径的问题，口述修改意见，比如，哎，这段太拖了，收紧一点”<br>`80.87s` 切入浅色高级分屏（左侧圆角框内视频持续流动，右侧纯白画布排版大字 `10 分钟`）→ `83.07s` 底部弹出深色语录气泡“哎，这段太拖了，收紧一点。” | • **`80.0s`**：BGM 恰好提前 1 秒切入**安静抽离的极简 Breakdown 间奏**（Side 从 `-7.4` 降至 `-19.2 dB`）<br>• **`80.78–81.03s`（提前 `-87 ms` 预滚！）**：温润空气侧滑（`257 Hz` 主体 + `4.7 kHz` 轻气尾）托入框内流动视频<br>• **`83.07s`** 语录气泡弹出仅配极微弱柔推，紧接着口语化模仿段 `83.64–85.60s` **100% 留白无 SFX**，让人声情绪变化成为绝对主角 | 演示“框内视频 + 框外精排文字”时，**视频框入场只给一次提前 `-80ms` 的温润空气滑音**，气泡浮现不抢戏，人声模仿/金句处必须完全留白 |

![V2两大高亮时刻显微镜与仓内36槽SFX声学缺陷审计](file:///d:/codex-all/auto-AiViedio/docs/research/audio_charts/04_v2_highlights_and_repo_sfx_audit.png)

*图 4：上方为 Video 2 两大高亮时刻的 5ms 频谱与运动同步显微镜；下方左图为仓内 36 槽 `assets/audio/custom/` SFX 峰值滞后排行（红柱 >100ms 严重滞后），右图为 36 槽 SFX 频谱质心与 `200–3000 Hz` 人声冲突带分布。完整本地路径：`d:\codex-all\auto-AiViedio\docs\research\audio_charts\04_v2_highlights_and_repo_sfx_audit.png`。*

---

## 5. `auto-AiViedio` 现有音频与 SFX 管线深度审计

我们全面审阅了以下文件与资产目录（只读审计，未修改任何源码）：
- `d:\codex-all\auto-AiViedio\src\koubo\audio.py`（L1–L2523）
- `d:\codex-all\auto-AiViedio\src\koubo\sfx.py`（L1–L1811）
- `d:\codex-all\auto-AiViedio\src\koubo\scaffold.py`（L69–L82, L513–L592）
- `d:\codex-all\auto-AiViedio\src\koubo\qa.py`（L841–L1012）
- `d:\codex-all\auto-AiViedio\vibe.py`（L82–L104, L610–L762）
- `d:\codex-all\auto-AiViedio\skills\sound\SKILL.md` & `d:\codex-all\auto-AiViedio\assets\audio\sfx_sources.json`
- `d:\codex-all\auto-AiViedio\assets\audio\custom\`（36 个 SFX WAV + `manifest.json` + `sfx_manifest.json`）与 `d:\codex-all\auto-AiViedio\assets\audio\v3\`（5 个合成 BGM WAV + 25 个旧合成 SFX WAV）

### 5.1 现有资产真实状态盘点

1. **BGM 资产（严重断层）**：
   - `assets\audio\custom\manifest.json` 声明了 5 首 Kevin MacLeod CC-BY 3.0 真人编曲 WAV（每首 ~18.4 MB），但**全部 5 个 WAV 文件在 `assets\audio\custom\` 磁盘中均不存在**！
   - 实际运行时生效的是 `assets\audio\v3\bgm_*.wav`（由 `audio.py` L285–L659 用纯 NumPy 正弦波临时合成）：
     - `bgm_groove_tech.wav`（`32.00s`，RMS `-17.1 dB`，质心 **`169 Hz`**，`>4kHz` 仅 `0.02%`，`Side-Mid = -25.8 dB`）
     - `bgm_business_pulse.wav`（`34.29s`，RMS `-15.9 dB`，质心 **`203 Hz`**，`>4kHz` **`0.00%`**，`Side-Mid = -24.5 dB`）
     - `bgm_cinematic_epic.wav`（`35.56s`，RMS `-15.9 dB`，质心 **`207 Hz`**，`>4kHz` **`0.00%`**，`Side-Mid = -3.5 dB`）
     - `bgm_warm_story.wav`（`22.86s`，RMS `-14.1 dB`，质心 **`250 Hz`**，`>4kHz` **`0.00%`**，`Side-Mid = -24.4 dB`）
     - `bgm_clean_minimal.wav`（`18.46s`，RMS `-15.4 dB`，质心 **`390 Hz`**，`>4kHz` **`0.00%`**，`Side-Mid = -10.5 dB`）
   - 结论：**5 套线上兜底 BGM 全是毫无高频空气感、毫无乐句起承转合的闷糊正弦波短循环**，与 V1–V7 真实编曲音乐有云泥之别。

2. **36 槽实录 SFX 资产（`assets\audio\custom\*.wav`）声学体检摘要**：
   - **覆盖率优秀**：36/36 全槽位均为真实 CC0 / Mixkit Free 录音（22 Kenney + 1 Wikimedia + 10 Freesound + 3 Mixkit），且 `sfx.py` 具备极佳的多源免 Key 口碑检索、防口技/低保真启发式筛选、12 格 ASCII 能量包络质检与自动版权台账。
   - **但存在 3 大硬伤**：
     1. **16 个槽位存在 `40 ms – 1173 ms` 峰值滞后（需预滚对齐）**：`shutter_burst (1173ms)`、`riser_hit (919ms)`、`warm_swell (408ms)`、`keyboard_burst (375ms)`、`camera_shutter (258ms)`、`magic_shimmer (257ms)`、`glitch_spark (252ms)`、`bumper_hit (195ms)`、`digital_telemetry (129ms)`、`scan_ping (122ms)`、`strike_slash (120ms)`、`pen_click (110ms)`、`coin_cascade (103ms)`、`whoosh_cut (102ms)`、`paper_rustle (97ms)`、`whip_pan (56ms)`。
     2. **两大高频核心转场槽位选材严重失真**：`whoosh_cut.wav`（`open_001.ogg`）与 `swoosh_reverse.wav`（`close_001.ogg`）均为 `0.148s` 纯单声道 **`11.9 kHz` 极高频细嘶声**（77% 能量 >8kHz、中频仅 1.8%），且 `swoosh_reverse` 峰值在 `3 ms`（并非反向吸气）！
     3. **立体声宽度严重匮乏且过半挤在人声核心带**：**25/36 槽为 100% 纯单声道（`s/m = 0.00`）**；**17/36 槽 >60% 能量压在 `200–3000 Hz`**（特别是 `pop_card 2361Hz`、`glass_ting 1932Hz`、`bubble_pop 1730Hz`、`ui_click 1513Hz` 直接与中文口播元音/辅音共振峰重叠）。

### 5.2 代码级 Bug 与架构短板清单（精确到行号）

| 编号 | 严重度 | 位置（文件与行号） | 现存问题 | 直接视听后果 |
| :---: | :---: | :--- | :--- | :--- |
| **G1** | **P0 阻断** | `assets/audio/custom/`<br>`src/koubo/audio.py` L1333–1350<br>`vibe.py` L700 | `manifest.json` 登记的 5 首真实 BGM 文件缺失；`audio.py` 静默回退到闷糊正弦波合成循环；`vibe.py` 硬编码只读 `ASSETS_AUDIO_V3_DIR` | 全片背景音塑料廉价、高频 0% 空气感、20–30s 机械死循环无情绪起伏 |
| **G2** | **P0 阻断** | `src/koubo/audio.py` L2454<br>`vibe.py` L740<br>`src/koubo/scaffold.py` L542 | 全部 SFX 按文件起始 `0ms` 放置，不支持按 `peak_time_sec` 反向预滚（pre-roll）与 `-15..-35ms` 视觉提前量；`scaffold.py` 反而加了 **`+80ms` 人为延迟** | Riser/Whoosh/快门比视觉切换晚 **`+180` 至 `+999 ms`**，节奏永远慢半拍 |
| **G3** | **P0 阻断** | `src/koubo/audio.py` L2268–2291 | 全局防撞间隔 `min_gap` (`0.65s`/`0.38s`) 与同音冷却 `same_cd` (`4.5s`/`1.4s`) 无“微爆发组（Burst Group）”豁免 | **无法实现** 5 字逐个弹出（130ms 步进）、时间线节点级联（150ms）、3D 翻转复合二段音（Whoosh+Snap） |
| **G4** | **P0 高优** | `src/koubo/scaffold.py` L539–547<br>`src/koubo/audio.py` L1918, L1936 | `scaffold.py` 写错字段 `"volume": 0.68`（`audio.py` 读 `"gain"`，默认值 0.95 生效）；且在每镜起点盲目轮转 `_SFX_ROTATION` 并标记 `explicit=True`，通过 `_near_explicit(st, 0.7)` 误杀了 `audio.py` 的 27 套场景语义音色表 `tpl_enter_map` | 动效音色与画面风马牛不相及（如无关镜头随机响 `success_chord` / `page_flip`），且丢失精细音量控制 |
| **G5** | **P1 高优** | `assets/audio/custom/whoosh_cut.wav`<br>`swoosh_reverse.wav`<br>`whip_pan.wav` | `whoosh_cut`/`swoosh_reverse` 为 12kHz 单声道 0.148s 细嘶声；`whip_pan` 为 689Hz 纯单声道；缺乏现代宽频（`300–2500Hz`）立体声轻柔空气滑音、卡片翻转 Snap、轻量微弹 Tick | 每次切镜/卡片进出听起来干瘪发虚或像电流杂音 |
| **G6** | **P1 高优** | `src/koubo/audio.py` L1710, L2428, L2439 | 人声目标 `-15.5 dBFS`（整体仅约 `-17 LUFS`）偏小；BGM 经 `0.78×` 收敛有效低至 `-23 dB` 且停顿闪避释放 `idle_boost=1.32` 仅 **`+2.4 dB`**（且无前瞻 look-ahead） | 手机外放比竞品低 5–6 LU；气口与转场缺少对标片 `+5` 至 `+14 dB` 的律动托起与呼吸感 |
| **G7** | **P1 中优** | `src/koubo/scaffold.py` L522–527<br>`src/koubo/audio.py` L2411 | BGM 仅在机械 `duration * 0.58` 处生硬 1.2s 交叉淡化，无节拍对齐、无章节点对齐、无 V3 展示段全开、无 V4 声场宽度弧与 V5 资讯停顿顶起 | 切歌像两段音乐硬拼，无法配合叙事章节推高情绪 |
| **G8** | **P1 中优** | `vibe.py` L82–103, L698–752 | `vibe.py` 的 `_compute_audio_peaks` 只有 100ms 粗 RMS 峰（无 BPM/节拍网/强拍/乐句边界检测）；混音链缺少人声频段挖槽 EQ、SFX 人声避让 EQ 与人声活跃 SFX 闪避 | `vibe.py` 无法自动对齐节拍，口播模式下 SFX 与 BGM 易与人声打架 |
| **G9** | **P2 中优** | `src/koubo/qa.py` L841–1012 | QA 音频门禁仅查 FFmpeg `volumedetect` mean/max dB，**未接入 EBU R128 集成 LUFS / LRA / True Peak 门禁**，也未检查“是否误回退至 `v3` 合成 BGM”及“SFX 峰值滞后告警” | 合成 BGM 退化、响度不达标、声画拖拍全部能轻松绕过 QA |

---

## 6. 可执行差距对照与升级技术规范（Actionable Upgrade Spec）

### 6.1 动效 ↔ 音效精准配对配方库（Exact SFX-to-Motion Pairing Recipes）

> **核心原则**：每一类高频动效升级为 **“语义动作配方（Motion Audio Recipe）”**，支持 **峰值预滚对齐（`align: "peak"`）**、**视觉提前量（`lead_ms`）**、**微爆发序列（`burst`）** 与 **二段复合层（`compound`）**。

| 动效原型（对应标杆） | 配方 ID | 结构与声学时间偏移（相对于视觉锚点 `t0`） | 频段与声像定位 | 相对人声增益（口播中 / 气口中） | 现有槽位改造 / 新增真实 Foley 检索词 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **1. 五字/短语逐个弹出**<br>*(V1 ~0:03)* | `kinetic_char_pop_burst` | `t0 - 60ms`：极轻空气预热（可选）<br>每字符 `t_i - 10ms`（步距 `90–180ms`，上限 6 声）：短微弹音（`35–55ms`），**步进升调 `+3%/字`**（末字回落温润木敲定音） | 避开 `800–2500 Hz`：选 `<500 Hz` 阻尼木敲或 `>3.2 kHz` 柔化气泡微滴；左右交替微声像 `pan: ±0.18` | **`-15 dB`（约 gain `0.10–0.13`）**<br>绝不喧宾夺主 | 新增槽位 `micro_pop_soft`（检索：`soft subtle wood marimba pop short --max-dur 0.25`），`audio.py` 新增 `burst_group` 豁免 `min_gap`/`same_cd` |
| **2. 3D/2.5D 卡片翻转（字→图）**<br>*(V1 0:28–0:29)* | `card_flip_3d_compound` | **三段复合**：<br>① `t_apex - 110ms`（对齐峰值至 `t_apex - 20ms`）：丝滑空气/硬卡甩动（`220ms`）<br>② `t_apex - 15ms`：清脆纸/塑扣合 Snap（`60ms`，`3.5–5.5 kHz`）<br>③ `t_settle`：极轻毡槌落定（`<180 Hz`）<br>*多卡连翻*：第 2 卡自动 `-3 dB`、`rate: 1.05`、`pan: +0.22` | ① 宽立体声 `300–1400 Hz`<br>② 轻脆 `3.5–5.5 kHz`<br>③ 极低频 `<180 Hz`<br>**三段完美错开人声核心带！** | ① `-13 dB`<br>② `-12 dB`<br>③ `-14 dB` | 升级 `whoosh_cut` 为宽频立体声柔风（`soft silky air whoosh transition --max-dur 0.6`），新增 `card_snap_crisp`（`playing card snap flick crisp --max-dur 0.3`），复用 `soft_thud` |
| **3. 3D 叠层展开 / 卡片升维**<br>*(V1 ~0:15)* | `card_3d_lift_stack` | ① `t0 - 180ms`（峰值对齐 `t0`）：上升感柔风托举（`swoosh_reverse` 真反向包络）<br>② 附属胶囊（最多 4 枚，间隔 `100–150ms`）：微弱 `ui_tick_soft` 渐轻连点<br>③ 若后接黑白反色切镜：前置 **`0.45–0.6s` 气口 + BGM 抬升 `+5 dB`** | ① 宽立体声 `400–2200 Hz`（中频挖 `-3 dB`）<br>② 轻脆 `3.5–6 kHz` | ① `-12 dB`<br>② `-16 dB` | 替换失真 `swoosh_reverse.wav` 为**真实反向吸气 Swell**（`reverse air whoosh swell short --max-dur 0.7`，peak 在 `75–85%` 处） |
| **4. 克制中幅框图 / 框内流动视频入场**<br>*(V1 ~0:36, V2 ~1:23)* | `framed_media_glide` | • **单框入场**：`t0 - 70ms`（峰值对齐 `t0 - 15ms`）一记低通丝滑空气侧滑（`lowpass 2.8 kHz`，宽立体声）<br>• **框内高频换图（<1s/张）**：**严禁 Whoosh！** 改用单声轻脆 `micro_tick`（`35ms`）在 `t_cut - 10ms`<br>• **框外语录气泡**：仅微弱 `bubble_soft`（`-16 dB`），后续金句人声留白 | 侧滑主能 `250–1200 Hz`（避开人声齿音）；微点按 `3.5–5 kHz` | 入场 `-13 dB`<br>快切图 `-16 dB`<br>气泡 `-17 dB` | 新增 `air_slide_soft`（`minimal soft air slide ui whoosh --max-dur 0.45`，低通柔化 + 立体声展宽 `±0.25`） |
| **5. 时间线 / 知识图谱节点级联 + 计数锁定**<br>*(V1 1:16–1:18)* | `timeline_node_cascade` | • **图谱展开**：`t0 - 150ms` 宽空气滑入 + 轻低频 `soft_thud`<br>• **节点/数字滚动**：每隔 `110–180ms` 触发极轻木质/玻璃微答（升调微阶 `1.00 → 1.04 → 1.08 → 1.12`），**单组上限 5 声**<br>• **定格收口**：末节点配一声清透和声微响（`highlight_chime` 低增益）<br>• **进入深度解析**：同步触发 BGM 切换至**轻简 Breakdown / 降 3 dB** | 微答 `<450 Hz` 或 `3.5–6 kHz`；定格音高通 `>500 Hz` 且宽立体声 | 节点 `-16 dB`<br>锁定 `-11 dB` | 复用 `clock_tick`（柔化 6kHz 低通）+ `wood_tap` + `highlight_chime`（施加立体声 Micro-Haas 展宽） |
| **6. 开场 0–3s 流动背景 + 英雄数字弹出**<br>*(V2 0:01–0:03)* | `hook_bg_drift_reveal` | • **`0.00–0.35s`**：零空白立即推入轻柔开屏立体声 Swell + BGM 立即进场（淡入缩至 `0.15s` 而非 `0.45s`）<br>• **英雄大数字弹出（`t_hero`）**：`t_hero - 20ms` 温厚低频 `soft_thud` + 极轻清脆瞬态叠加（不炸低音炮） | 低频 `60–140 Hz` + 高频空气 `4–7 kHz` 夹心，中间留空给开场钩子台词 | 开屏 `-12 dB`<br>大数 `-10 dB` | 优化 `audio.py` L2366（淡入可配 `bgm_fade_in_sec: 0.15`，适配 0 秒强钩子开场） |
| **7. 章节切换：Riser-to-Hit & 新闻停顿 Stinger**<br>*(V5, V6, V1 换段)* | `section_riser_hit`<br>`news_pause_stinger` | • **宏大转场**：`riser_hit` 必须按 `peak_t_s`（`0.919s`）对齐至 `t_cut - 15ms`（即文件从 **`t_cut - 0.934s`** 起播！）<br>• **资讯/分步换章（V5 法则）**：在句间保留 **`0.45–0.75s` 真空停顿**，BGM 迅速顶起 **`+6` 至 `+10 dB`** + `t_next - 35ms` 一记清脆 `whoosh_clean` | Riser `80–250 Hz` + 立体声空气扫频；BGM 停顿段释放 Vocal Pocket 挖槽深度 50% | Riser `-9 dB`（气口）<br>`-13 dB`（话中） | `audio.py` 实现自动 `peak_time_sec` 读取与预滚偏移；支持 `audio.pause_stingers` 自动在长停顿处放大闪避释放 |
| **8. 语义具象化 / 喜剧反转 Foley**<br>*(V4 猫学长法则)* | `semantic_foley_accent` | 仅在口播出现具体物理隐喻/反差笑点时（“投骰子 / 拍照 / 划掉 / 盖章 / 翻纸 / 报错”）触发 1 声高辨识度真实 Foley，其余普通切镜留白 | 尽量走立体声实录原声，高通 `>100 Hz`，在说话间隙触发 | 气口 `-7` 至 `-9 dB`<br>话中 `-12 dB` | 利用现有 `make_video.py sfx autofill --bespoke` 按需检索 Freesound CC0 真实物理录音，并在 `sfx_manifest.json` 缓存 `peak_time_sec` |

#### 推荐的 `storyboard.json` 扩展 Schema 示例（向后 100% 兼容）

```json
"sfx_cues": [
  {
    "t": 2.60,
    "recipe": "kinetic_char_pop_burst",
    "steps": [2.60, 2.77, 2.90, 3.13, 3.40],
    "name": "micro_pop_soft",
    "align": "peak",
    "lead_ms": -15,
    "gain": 0.42,
    "pitch_ramp_pct": 3.0,
    "pan_alt": 0.18,
    "group_id": "hook_5char"
  },
  {
    "t": 28.10,
    "recipe": "card_flip_3d_compound",
    "layers": [
      { "name": "air_slide_soft", "offset_ms": -110, "align": "peak", "gain": 0.65, "pan": -0.25 },
      { "name": "card_snap_crisp", "offset_ms": -15, "align": "peak", "gain": 0.58, "pan": -0.20 },
      { "name": "soft_thud", "offset_ms": 15, "align": "peak", "gain": 0.50, "pan": -0.20 }
    ]
  },
  {
    "t": 41.50,
    "name": "riser_hit",
    "align": "peak",
    "lead_ms": -15,
    "gain": 0.80
  }
]
```

---

### 6.2 人声母带、多情绪 BGM 编曲切换与动态闪避升级规范

1. **按视频原型分级设定 EBU R128 响度目标（替换单一 `-15.5 dBFS`）**：
   - 新增 `audio.master_profile` 配置与最终响度校准闭环（借助 FFmpeg `ebur128` 测量二次微调，避免盲目压缩）：
     - `viral_explainer`（默认，对标 V1/V2/V5）：目标集成响度 **`-11.5 LUFS`（±0.8）**，目标 LRA **`2.0–3.2 LU`**，True Peak **`≤ -1.0 dBTP`**；人声温和二次轻压（ratio `2.2:1`，threshold `-18 dB`，柔和软拐点）保证手机外放极具穿透力。
     - `editorial_cinema`（对标 V3/V4）：目标集成响度 **`-13.5 LUFS`（±0.8）**，目标 LRA **`2.5–4.0 LU`**，True Peak **`≤ -1.2 dBTP`**；保留更自然的人声呼吸动态与配乐起伏空间。
     - `music_showcase`（对标 V6/V7 零旁白纯音乐卡点）：目标集成响度 **`-13.0 LUFS`**，True Peak **`≤ -1.0 dBTP`**，完整保留原曲立体声动态与低频冲击力。
2. **彻底修复缺失的真实 BGM 资产并引入“多段落编曲/声场弧”**：
   - **P0 立即补齐**：下载并校验真实免版权高质量 BGM 至 `assets/audio/custom/bgm_*.wav`（不仅补齐现有 5 槽，建议扩充为 **8 套含自然编曲段落的 90–180s 完整曲目**：`funk_tech_groove (110 BPM)`、`news_house_pulse (112 BPM)`、`indie_vibe_clean (120 BPM)`、`editorial_felt_piano (88 BPM)`、`cinematic_strings_lift (110 BPM)`、`phonk_showreel_drop (129 BPM)`、`nudisco_ui_demo (120 BPM)`、`minimal_ambient_pad (96 BPM)`），并同步修复 `vibe.py` L700 让其优先读取 `ASSETS_AUDIO_CUSTOM_DIR`。
   - **智能 BGM 段落切换策略（取代 `duration * 0.58` 机械切分）**：
     - **节点对齐**：所有 `bgm_segments` 切换点必须自动吸附到 **章节边界（`chapters[].start`）或相邻 ≥ 0.35s 语段气口**，而非切在半句话中间。
     - **情绪三幕弧（对标 V4）**：支持在 `bgm_segments` 中声明 `stereo_width`（如引入段 `0.45` 贴耳私密 → 高潮段 `1.15` 宽阔立体声 → 收尾段 `0.60` 温暖收束）与 `section_energy`（`intro` / `body` / `breakdown` / `climax` / `showreel`）。
     - **Showreel 展示释放窗口（对标 V3 `1:39.5–1:44.0`）**：当连续 ≥ 2.0s 无旁白（纯 3D 动效/产品实录展示）时，允许 BGM 自动淡除 Vocal Pocket 挖槽 EQ 并平滑上推 `+10` 至 `+14 dB`，打造瞬间视听爽点！
3. **升级前瞻式非对称动态闪避（Look-Ahead Asymmetric Ducking）**：
   - 现有 `audio.py` 存在 2 大缺陷：BGM 基准音量压得过死（`-23 dB`），且 `idle_boost = 1.32`（仅 `+2.4 dB`）几乎听不出气口呼吸。
   - **升级算法**：
     - **基准配比**：口播活跃期 BGM 位于人声下 **`-15` 至 `-17 dB`**（`viral_explainer`）或 **`-18` 至 `-21 dB`**（`editorial_cinema`）。
     - **停顿动态抬升（Pause Swell）**：
       - 短句气口（`0.25–0.45s`）：抬升 **`+3.5` 至 `+4.5 dB`**（对标 V1/V2 `+3.6 dB`），丝滑衔接不抽搐。
       - 章节停顿（`0.45–1.0s`，如 V5 新闻换条）：抬升 **`+6.0` 至 `+9.5 dB`**，自然形成音乐 Stinger！
       - 纯展示间奏（`≥ 1.5s`，如 V3 实录段）：抬升 **`+10` 至 `+14 dB`** 并同步减弱 Vocal Pocket 中频挖槽。
     - **时间常数与前瞻**：引入 **`40 ms` 前瞻（Look-Ahead）** 提前压低 BGM，使人声开嘴第一个辅音字头永远干脆利落；起压时间（Attack）`35 ms`，短停顿释放 `180 ms`，长停顿释放 `280 ms`（避免微停顿引发泵浦呼吸声）。
4. **为 `vibe.py` 与 `make_video.py` 注入统一节拍与强拍分析器（Beat-Grid Engine）**：
   - 替换 `vibe.py` 简陋的 100ms RMS 峰检测，引入非人声频段（Sub `30–160 Hz` + Side 声道 + High-Hat `6.5–14 kHz`）自相关 + 梳状滤波 BPM 与节拍网格估计器，在 `timeline.json` 中输出 `bpm`、`phase_s`、`beats[]`、`downbeats[]`（每 4 拍强拍）与 `bgm_sections[]`（曲式切换点）。
   - 纯音乐模式（对标 V6/V7）视觉切镜与 UI 微动画直接吸附至 `beats[]` / 八分音符半拍，并将 SFX 峰值超前 **`-15` 至 `-35 ms`**。

---

### 6.3 防止音效过载与吵闹的铁律（Restraint & Frequency Separation Constitution）

通过对 V1–V7（尤其是极其克制的 V1/V2/V4 与高频却不吵的 V7）的声学逆向，提炼出 6 条可写入代码门禁与 `skills/sound/SKILL.md` 的硬约束：

1. **三段式频谱错峰隔离铁律（绝不与人声正面对撞）**：
   - 中文口播核心清晰度集中在 **单声道中央（Mid）`500 Hz – 3000 Hz`**。
   - 所有叠加在口播期内的 SFX 必须落在以下 3 个安全通道之一，严禁未雕琢的单声道中频硬撞：
     - **A. 低频温厚通道（`< 220 Hz`）**：`soft_thud`、`bass_drop`、`bumper_hit`（落定、卡片砸屏、转场锚点）；
     - **B. 上高频轻脆通道（`3.2 kHz – 7.5 kHz`，低通滚降 `> 8 kHz` 防刺耳）**：`clock_tick`、`card_snap_crisp`、`micro_pop_soft`、`page_flip`（文字弹出、翻面扣合、微交互）；
     - **C. 宽立体声侧翼通道（`Side / Mid ≥ 0.25`，配合 Mid 通道 `1.2–2.8 kHz` 挖 `-4 dB`）**：宽频空气 Whoosh、Riser、和声微响，让声音从左右两侧丝滑“绕过”中央人声！
   - 对现有 25 个纯单声道 SFX，在混音阶段对 `whoosh` / `chime` / `pop` 类施加 **极微幅立体声展宽（Haas 微延迟 `3–6 ms` + 互补全通滤波器）**，立刻消除与居中人声“粘在一团”的干瘪感。
2. **动态音量天花板（人声活跃期 vs 气口期双阈值）**：
   - **说话活跃期内**：普通装饰性微音效（字弹出、轻点、滑入）严格压制在人声有效 RMS 以下 **`-13` 至 `-17 dB`**；重语义/复合转场上限 **`-10` 至 `-12 dB`**。
   - **气口/停顿期内（`voice_activity < 0.2`）**：允许转场与语义 Foley 自然回升至 **`-7` 至 `-10 dB`**（现有 `audio.py` 仅做 `-4.2 dB` 退让，升级为按材质分级退让：装饰音 `-6.5 dB`、语义音 `-4.0 dB`）。
3. **分原型密度预算红线（防止“为配音而配音”）**：
   - **电影级科普/深度故事（对标 V4）**：视效切镜 SFX **`6–12 簇/分`**，50%+ 普通切镜主动留白，预算集中给语义具象 Foley 与乐句过渡。
   - **爆款商业/科技精讲（对标 V1/V2/V5）**：独立 SFX 簇 **`14–22 簇/分`**（单簇内允许最多 5 个低音量微爆发子音），切镜 SFX 覆盖率 `65–75%`；短时高频换图（`< 1s/张`）强制降级为 `-16 dB` 极轻微滴答或留白，严禁连发 Whoosh。
   - **3D 教程与纯音乐 UI 演示（对标 V3/V6/V7）**：口播段控制在 `18–25 簇/分`，纯音乐/零旁白展示段放开至 `35–80 次/分` 并强制量化到节拍/半拍网格。
4. **并发声道护栏（Max Concurrency ≤ 2）**：
   - 任意 `100 ms` 窗口内（同一复合配方 `compound` 内除外），最多同时存在 **1 个低频/中频过渡音 + 1 个高频微点按**；绝不允许两段长尾音（`tail > 0.6s` 的 `warm_swell` / `riser_hit` / `magic_shimmer`）相互叠糊。
5. **人声金句与口语反差“绝对留白区”**：
   - 对标 V2 `83.6–85.6s`（“哎，这段太拖了，收紧一点”）与 V1 结论金句：在核心情绪反转、模拟对话或核心观点收口句期间，主动静音装饰性 SFX，仅保留干声 + 简洁 BGM 铺底。
6. **QA 音频硬门禁扩容（升级 `src/koubo/qa.py`）**：
   - 新增 4 项自动化检测：① `bgm_real_asset`（若检测到回退至 `assets/audio/v3/bgm_*.wav` 合成循环直接 `warn/fail`）；② `ebur128_loudness`（校验成片 `I_lufs`、`LRA`、`true_peak_dbtp` 是否落入对应 `master_profile` 目标区间）；③ `sfx_peak_alignment`（检测 `peak_t_s > 60ms` 的 SFX 是否启用了 `align: "peak"` 预滚，防止拖拍）；④ `sfx_scaffold_bug`（校验 `sfx_cues` 不误用无效键 `volume` 替代 `gain`）。

---

## 7. 推荐落地优先级路线图（供总控架构师汇总）

| 阶段 | 改造目标 | 涉及文件 | 预期收益 |
| :---: | :--- | :--- | :--- |
| **P0（立竿见影）** | 1. 补齐 5–8 首真实多段编曲商用 BGM 至 `assets/audio/custom/` 并修复 `vibe.py` 硬编码 `v3` 路径<br>2. 替换失真 12kHz `whoosh_cut`/`swoosh_reverse`，新增 `micro_pop_soft`/`card_snap_crisp`/`air_slide_soft`<br>3. `audio.py` + `vibe.py` 支持 `peak_time_sec` 自动预滚对齐与 `-15..-30ms` 切镜提前量<br>4. 修复 `scaffold.py` 的 `"volume"` vs `"gain"` 字段 Bug 及 `+80ms` 人为延迟和覆盖 `tpl_enter_map` 问题 | `assets/audio/custom/`<br>`src/koubo/audio.py`<br>`src/koubo/sfx.py`<br>`src/koubo/scaffold.py`<br>`vibe.py` | 一次性消除“廉价合成背景音”“音效慢半拍”“乱响无关音效”三大最刺耳的 AI 味 |
| **P1（核心质变）** | 1. `audio.py` 实现 `burst_group`（微爆发序列，自动升调+交替声像）与 `compound`（复合层）配方引擎，完美支撑五字弹出、3D 翻转、时间线级联<br>2. 升级 EBU R128 分级响度母带（`-11.5` / `-13.5 LUFS`）+ `40ms` 前瞻动态闪避（停顿 `+4` 至 `+12 dB` + Showreel 间奏释放 + 立体声宽弧线） | `src/koubo/audio.py`<br>`skills/sound/SKILL.md` | 成片响度、节奏呼吸感与精细动效贴合度直接追平 V1/V2/V4/V5 |
| **P2（闭环保障）** | 1. 为 `vibe.py` & `make_video.py` 接入非人声频段 BPM/节拍网/曲式切换分析器<br>2. `src/koubo/qa.py` 新增 EBU R128、真实 BGM、峰值预滚对齐与单声道人声冲突检查 | `vibe.py`<br>`src/koubo/qa.py` | 纯音乐卡点片达到 V6/V7 帧级精度，且所有音频红线由 QA 门禁自动兜底 |
