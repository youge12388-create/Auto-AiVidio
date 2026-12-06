# Auto-AiVidio 总体升级蓝图（Master Upgrade Blueprint）

> **作者**：架构师（Lead Architect）· **日期**：2026-12-06 · **状态**：可直接分派施工（Track A–D）
> **输入**（Phase 1 四份法医报告，均位于 `d:\codex-all\auto-AiViedio\docs\research\`）：
> `benchmark_videos_1_3.md`（V1–V3 + 8 个用户高亮时刻）· `benchmark_videos_4_7.md`（V4–V7、68 个动效、4 个品类）· `benchmark_audio_rhythm.md`（响度 / BGM / SFX / 声画提前量 + 音频管线 Bug）· `repo_gap_audit.md`（全屏糊图 7 环节根因、57 个原语盘点、Bug 与测试基线）。
> 本文是 4 条并行施工线的**唯一接口真源**。凡与本文冲突的旧文档措辞，以本文为准，由 Track A 同步更新。

---

## 0. 一页结论（TL;DR）

1. 7 条对标视频好看，**并不是因为某套模板**，而是同一套**可组合的设计语法**在起作用：克制的画框构图、明暗翻转节奏、有物理重量感的动态文字、空间上连续的转场，加上声音比画面略早到 5–47ms 的音效与真正有段落起伏的配乐。V3 `01:28–01:45` 里同一条管线跑出 3 种完全不同的画风，就是直接证据。
2. 我们最丑的问题（低清图被铺满全屏）不是一个 Bug，而是 **7 个环节叠加出来的**（stock 入库标准太松 → scaffold 不看图片尺寸 → 写死大画框 → media 强制 cover 放大 → stage 内嵌图一律 cover → 合成层顺序导致字压不到图上 → QA 不检查放大倍率）。只修一处没用，必须**整条链路一起改**（Track B）。
3. **防模板锁死**：本次不做任何“整片复刻模板”。全部能力拆成 **5 条互相独立的轴**：主题/明暗令牌 × 自适应画框 × 动态排版 × 可组合动效原语 × 声音节奏编排。对标片只作为参考配方库存在：每条配方都写明可以改哪些参数、往哪个方向偏离（Track A 写入 `docs/motion-grammar.md`）。
4. 新增 1 个合成层（`stage_fg` 前景排版通道）、1 套主题令牌真源（`src/koubo/themes.py`）、1 个分辨率感知的画框求解器（`resolve_adaptive_frame`）、7 个新原语 + 1 套通用转场语法、1 套“峰值对齐 + 微爆发 + 复合层”的 SFX 配方引擎。
5. 已有硬规则一条不放松：Gate 1 / Gate 2 两道人工确认闸口、三层混合配比、插件化（禁止复制 `stage.html`）、SHA-256 防素材复用、审片打分与 `_needs_polish` 精修门禁。

---

## 1. 爆款与“棚拍级”质感的 Top-10 根因 vs 我们的差距

| # | 对标片为什么好看（证据） | 我们当前的差距（证据） | 由哪条轴 / Track 解决 |
|:-:|:--|:--|:--|
| 1 | **画框克制 + 超采样锐度**：媒体只占画面 4%–38% 面积（V1 `0:36` 实拍框 33.8%；V2 `1:23` 27.1%；V5 分栏 28–37%；V7 软件窗 29–46%）。720p 素材缩进小框里显示，反而比原片更锐利。只有经过显式模糊 + 压暗的氛围底图才允许铺满全屏。 | `scaffold.py:428` 写死 `1600×760` 大框；`media.py` 默认 `full + cover`，放大 2.4–3.5 倍；`stage.html` 内嵌图全部 `object-fit:cover`；`qa.py` 完全不检查放大倍率。 | 轴②，Track B（+ Track C 的 stage 内嵌图） |
| 2 | **四层语义分离**：画布 → 容器 → 媒体 → 标注。文字要么写在容器外侧，要么写在实底胶囊上（V1 白胶囊浮在画框内侧上沿；V2 右侧四级外部排版 + 气泡卡）。 | `compose.py:1016-1035` 让媒体层压住舞台文字；`scaffold.py:459` 只要有媒体就跳过舞台文字。结果画面上只有一张裸图。 | 轴②④，Track B 新增 `stage_fg` 通道 + Track C 的 `framed_media_callout` |
| 3 | **明暗节奏 + 随明暗自动换强调色**：每 2 分钟做 3–4 次全画布明暗翻转（V1–V5 全部如此，V4 在 90 秒疲劳点切换）。暗底用浅色强调（`#D6C2FF`、`#38BDF8`），亮底用深色强调（`#8554E8`、`#2563EB`）。 | 深浅按 `idx % 3 == 2` 机械轮换；强调色不分明暗；`saas_violet` 与 `editorial_mono` 的 CSS 完全相同；43 处霓虹色写死在代码里。 | 轴①，Track C 令牌系统 + Track B scaffold 的明暗规划 |
| 4 | **有物理重量的动态文字**：盖章式下落弹簧（位移 `-180→+12→0px`，缩放 `1.27→1`，每字主体下落 100–133ms），按语素分组、间隔不等（67 / 133 / 67 / 100 / 67ms，关键词前多留一拍），整句 533ms，咬住口播重音。 | `kinetic_typo_stomp` 只能整行砸下，没有逐字拆分，还写死了霓虹渐变色。 | 轴③，Track C `kinetic_stamp_pop` |
| 5 | **空间连续的转场**：共享元素放大接管（V1 `0:30`）、画框变位让出空间（V1 `0:37`）、摄影机连续平移 10 秒不硬切（V3）、从点击位置展开的圆形擦除换肤（V7）、明暗幕布上滑（V2 `0:18`）。 | 媒体只有线性淡入淡出；原语的退场几乎都是 `opacity` 淡出；没有转场语法。 | 轴④，Track C 转场语法 + Track B 的 `box_keys` 画框变位 |
| 6 | **真正的 3D 卡片编排**：翻牌 400ms S 曲线，过 90° 时换面，背面是正在播放的画面，角标溢出卡框，第二张晚 200ms 接力；轴测叠层，顶层是磨砂玻璃。 | `deck_shuffle_3d` 背面写死、不支持 image；VibeKit 的卡片两面只是镜像，没有独立的正反贴图。 | 轴④，Track C `card_flip_reveal` / `card_stack_3d` / VibeKit |
| 7 | **渐进式信息揭示**：节点树按“锚点 → 描边连线 → 子节点绽放 → 挂标签”四步生长；时间线配摄影机推进；每 3–6 秒画面刷新一次，同一镜内按 1 卡 → 2 卡 → 3 卡逐个出现。 | `timeline_evolution` 卡宽固定 380px，超过 4 个节点就重叠；`mindmap_burst` 只有一层；没有摄影机跟随。 | 轴④，Track C `timeline_graph_flow` |
| 8 | **留存工程**：0–3 秒三段钩子；中段用 A/B 问答、视线锁定的快速蒙太奇；结尾用首尾呼应或下期预告；靠来源标注、在实拍上叠活图表建立信任。 | scaffold 首镜固定 `floating_wing_badges`、尾镜固定 `saas_receipt_verdict`，没有钩子语法。 | Track A 导演手册 + Track B scaffold 规划 |
| 9 | **声音先于画面**：转场 SFX 中位数比画面提前 5–47ms；按声学峰值对齐；翻牌用三段复合声（空气甩动 → 4kHz 扣合 → 低频落定）；逐字弹出配 55–85ms 间隔的微点按。 | `scaffold.py:542` 人为加了 +80ms；`audio.py` 和 `vibe.py` 按文件起点对齐，不按峰值，导致音效晚到 180–999ms；碰撞冷却门禁把连发微音效全部砍掉。 | 轴⑤，Track D |
| 10 | **克制 + 真实音乐结构**：成片 -9.6 到 -11 LUFS、动态范围约 2 LU；BGM 段落与叙事章节对齐；口播停顿处 BGM 抬升 3.6–11dB；纯展示段音乐全开；SFX 压在人声下 12–16dB；金句处完全不放音效。 | 真实 BGM 文件 5 首全缺失，静默回退到正弦合成音；成片约 -17 LUFS；停顿只抬升 2.4dB；`whoosh_cut` / `swoosh_reverse` 两个素材选错（12kHz 单声道细嘶声）。 | 轴⑤，Track D |

> **元发现（防锁死的依据）**：V1 和 V2 是同一位作者用同一套组件拼出的两种不同叙事；V4–V7 分属 4 个完全不同的视觉世界，但底层是同一套原则。所以我们要建的是**语法和积木**，不是母版。

---

## 2. 防锁死架构：5 轴可组合设计语法

### 2.1 五条正交轴（每个镜头 = 每条轴各取一个值，自由组合）

```mermaid
flowchart LR
  A1["轴① 主题 × 明暗令牌<br/>theme / polarity / surface / type / motion_feel"] --> S["一个镜头 Scene"]
  A2["轴② 自适应画框<br/>layout preset / frame / area / upscale cap"] --> S
  A3["轴③ 动态排版<br/>stamp / rise / blur_focus / mask / wheel"] --> S
  A4["轴④ 动效原语 + 转场<br/>7 个新原语 + 57 个旧原语 + 转场语法"] --> S
  A5["轴⑤ 声音节奏编排<br/>recipe / peak align / burst / compound / ducking"] --> S
```

| 轴 | 控制的东西 | storyboard 里的入口 | 实现方 |
|:--|:--|:--|:--|
| ① 主题 × 明暗 | 颜色、画布材质、字体、动效手感、圆角、字幕样式 | `meta.aesthetic`、`meta.theme_overrides`、`scene.theme`（= 明暗）、`scene.aesthetic_override` | Track C（`themes.py` + CSS/VibeKit 令牌）、Track B（Python 画框和字幕读取令牌） |
| ② 自适应画框 | 媒体放多大、放哪里、用什么框、能否铺满全屏 | `media_clips[].layout / frame / area / box_keys / enter` | Track B |
| ③ 动态排版 | 文字怎么出现：分组、错峰、弹簧、焦外转锐、遮罩擦出 | 原语 `data.tokens / style / stagger_ms / spring` | Track C |
| ④ 动效原语 + 转场 | 镜头的视觉句式（翻牌、叠层、图谱、焦点形变……）和镜头之间怎么衔接 | `scene.template`、`scene.enter_transition`、`scene.layer` | Track C（+ Track B 的合成支持） |
| ⑤ 声音节奏 | 音效配方、提前量、微爆发、复合层、响度档位、闪避、BGM 段落 | `sfx_cues[]`、`meta.audio`、`bgm_segments[]`，以及从原语时间锚点自动推导的音效 | Track D |

### 2.2 防锁死机制（写进代码和文档，不只是口号）

1. **原语与风格解耦**：新原语只读 `--t-*` 运行时令牌，**渲染函数里不允许写任何 hex 颜色**（有测试 lint）。每个原语至少提供 2 种版式变体，并且亮暗两种明暗都能用。
2. **配方 + 变异**：`docs/motion-grammar.md` 里的“品类参考配方”只是起点。规则：任何一条成片最多原样沿用某条配方的 3 条轴，**至少要在 2 条轴上偏离**（例如换主题、换画框预设、换转场）。scaffold 按项目名作为种子，对 1–2 条轴做变异。
3. **不抄品牌**：不复刻对标作者的品牌标识、角标文案、原句台词；对标色板只在主题库里作为几个选项之一，**不能成为默认值**。
4. **多样性约束**：同一个原语相邻镜头不能重复；任一原语在一条片子里占比 ≤ 30%；时长 ≥ 45s 的片子至少有 1 次明暗翻转，≥ 100s 至少 2 次（QA 给 warn）。
5. **文档不再写死原语数量**：原语总数一律引用 `make_video.py catalog --count` 的实时结果，彻底消除 “51 / 57 / 42” 这类数字漂移。

### 2.3 主题令牌系统（修复 `saas_violet == editorial_mono` 和 43 处写死颜色）

**唯一真源**：`src/koubo/themes.py`（Track C 负责，**第一个里程碑交付**，见 §3.0）。CSS 令牌块、VibeKit `TOKENS`、Python 画框和字幕取色**全部从这里生成或读取**。

```python
# src/koubo/themes.py  —— 公开 API（签名冻结）
THEMES: dict[str, dict]                     # 主题 id -> 令牌定义
POLARITY_KEYS = ("bg","bg_2","ink","muted","card","rim","accent","accent_2",
                 "accent_tint","neg","shadow","scrim_rgb")
def list_themes() -> list[str]
def get_theme(theme_id: str, overrides: dict | None = None) -> dict   # 合并 meta.theme_overrides；未知 id 回退 saas_violet
def get_tokens(theme_id: str, polarity: str, overrides: dict | None = None) -> dict  # polarity ∈ {"light","dark"}，返回 POLARITY_KEYS + surface/type/motion/radius
def render_css_block() -> str               # 供 scripts/gen_theme_tokens.py 写入 stage.html 标记区
def render_js_tokens() -> str               # 供 scripts/gen_theme_tokens.py 写入 vibe_kit.js 标记区
```

单个主题的结构：

```python
"archival_paper": {
  "label": "档案纸 / 浓缩咖啡馆", "genre_refs": ["science_explainer", "history", "culture"],
  "light": {"bg":"#ECEBE8","bg_2":"#E5DFD4","ink":"#1F1E1E","muted":"#796E63","card":"#F7F4EE",
            "rim":"rgba(31,30,30,0.12)","accent":"#DE4A2B","accent_2":"#BCA571","accent_tint":"#F4E2D9",
            "neg":"#BB5831","shadow":"0 24px 60px rgba(40,30,20,0.12)","scrim_rgb":"236,235,232"},
  "dark":  {"bg":"#1B1613","bg_2":"#060405","ink":"#ECE4D9","muted":"#A69886","card":"rgba(38,31,27,0.86)",
            "rim":"rgba(236,228,217,0.16)","accent":"#C29445","accent_2":"#D4503A","accent_tint":"rgba(194,148,69,0.16)",
            "neg":"#D4503A","shadow":"0 32px 84px rgba(0,0,0,0.60)","scrim_rgb":"27,22,19"},
  "surface": {"light":"paper_grain","dark":"vignette_warm"},
  "type": {"display":"serif_cn","body":"sans_cn","numeric":"condensed","mono":"mono"},
  "motion_feel": "editorial",              # snappy | editorial | playful | cinematic
  "radius": {"card":16,"frame":14,"pill":999},
  "subtitle": "minimal_low"                # capsule_dark | capsule_light | minimal_low
}
```

**主题库（10 套：5 套保留并修正 + 5 套新增）**。每套都同时带 `light` 和 `dark` 两组值，因此明暗翻转是每个主题的原生能力，不需要另做一套主题。

| id | 亮 / 暗画布 | 亮底强调 / 暗底强调 | 画布材质 | 字体情绪 | 典型品类 |
|:--|:--|:--|:--|:--|:--|
| `saas_violet`（修正） | `#FFFFFF` / `#18171A` | `#8554E8` / `#D6C2FF` | clean / soft_glow | 几何黑体 + 窄体数字 | AI 工具、方法论 |
| `editorial_mono`（**重写，与紫色彻底区分**） | `#FAFAF7` / `#111111` | `#E5464C` / `#FF6B6B` | editorial_lines | 衬线标题 + 无衬线正文 | 评论、观点、新闻杂志 |
| `wallstreet_gold`（保留） | `#FAF8F4` / `#141316` | `#C88A1E` / `#E8B95B` | clean / vignette | 窄体数字 | 财经 |
| `cinema_atelier`（保留） | `#F5F3EE` / `#0B0B0E` | `#B38032` / `#E9C47F` | film_grain | 衬线 | 故事、人物 |
| `cyber_prism`（按 V3 调整） | `#EFF4FB` / `#030917` | `#2563EB` / `#38BDF8` | fine_grid / deep_glow | 现代无衬线 | 3D、开发者 |
| `gallery_white`（新增，V5 风格） | `#FFFFFF` / `#16171E` | `#2155E7` / `#7FA2FF` | clean_hairline | 瑞士无衬线 + 等宽标签 | 资讯周报 |
| `archival_paper`（新增，V4 风格） | `#ECEBE8` / `#1B1613` | `#DE4A2B` / `#C29445` | paper_grain / vignette_warm | 宋体 / 明朝体 + 学术斜体 | 科普、历史 |
| `midnight_blueprint`（新增，V6 风格） | `#F2F1F1` / `#00030E` | `#235CFA` / `#F5C45A` | blueprint_grid / deep_glow_grid | 几何粗黑 + 等宽读数 | 极客炫技、架构 |
| `porcelain_jade`（新增，V7 风格） | `#F2F6F8` / `#091020` | `#03A27D` / `#2FD4A8` | soft_radial | 圆润 UI 无衬线 | 开源、SaaS 发布 |
| `warm_studio`（新增，V7 暖纸手账） | `#F3ECDF` / `#1E1A16` | `#B27717` / `#E3B25A` | paper_soft | 圆体 + 手账 | 生活方式、教程 |

**CSS 落地（Track C）**：

- `stage.html` 中新增标记区 `/* @@THEME_TOKENS_BEGIN@@ */ … /* @@THEME_TOKENS_END@@ */`，内容由 `scripts/gen_theme_tokens.py` 从 `themes.py` 生成，**不允许手改**。
- 选择器同时匹配 `html[data-aesthetic="id"]` 和 `.koubo-scene[data-aesthetic="id"]`，这样单个镜头也可以局部换肤。
- 每个主题导出 `--th-light-*` 和 `--th-dark-*`。运行时明暗作用域：`.pol-light{--t-bg:var(--th-light-bg);--t-ink:…}`，`.pol-dark{…}`。镜头根节点按 `scene.theme` 自动加上 `pol-light` 或 `pol-dark`。
- 旧变量保留为别名，保证 57 个旧原语零回归：`--aes-bg-light = --th-light-bg`，`--aes-accent = --th-light-accent`，`--aes-accent-text = --th-dark-accent`，……
- 动效手感令牌：`--m-dur-scale`（snappy 0.85 / editorial 1.15 / playful 1.0 / cinematic 1.3），以及 `--m-overshoot`、`--m-stagger-ms`。JS 侧通过 `KouboStage.motion()` 读取。
- 画布材质（`surface`）共 10 种：`clean | clean_hairline | soft_glow | dot_grid | fine_grid | blueprint_grid | paper_grain | paper_soft | film_grain | halftone | vignette_warm | deep_glow_grid | soft_radial | editorial_lines`。它们是作用在 `#bg-light` / `#bg-dark` 上的 CSS 类，全部用令牌颜色绘制。
- 清理写死颜色：`kinetic_typo_stomp`、`timeline_evolution`、`mindmap_burst`、`magazine_editorial_split`、`spotlight_x_ray`、`console_hud_telemetry`、`phone_mockup_reels`、`deck_shuffle_3d` 等原语中的 43 处 `#22D3EE / #34D399 / #0EA5E9 / #6366F1 / #EC4899` 全部改为令牌变量。

**storyboard 入口**（全部向后兼容）：

```json
"meta": {
  "aesthetic": "archival_paper",
  "theme_overrides": {"dark": {"accent": "#E0A44A"}, "surface": {"dark": "halftone"}, "motion_feel": "snappy"},
  "palette": {"accent": "#..."},
  "polarity_plan": "auto"
}
```

- `meta.palette` 是旧接口，继续生效，优先级最高。
- `meta.polarity_plan` 取 `"auto"` 时由 scaffold 规划；也可以显式写成 `[{"start":0,"end":16.5,"polarity":"dark"}, …]`。
- 镜头里的 `scene.theme` 仍然表示**明暗**（`"light" | "dark" | "split"`），保持旧语义不变。
- `scene.aesthetic_override` 用于局部换肤，例如配合 V7 式的径向换肤擦除。

---

## 3. 4 条施工线：文件归属与接口契约

### 3.0 文件归属矩阵（每个文件只有一个负责方 = 零合并冲突）

| 文件 / 目录 | 负责方 | 其他 Track 能否改动 |
|:--|:-:|:--|
| `skills/auto-aividio/SKILL.md`、`AGENTS.md`、`docs/aesthetic-bible.md`、`docs/director-playbook.md`、`docs/motion-grammar.md`（新建） | **A** | 不能。需要改动请在看板上 @architect |
| `src/koubo/media.py`、`compose.py`、`graphics.py`、`scaffold.py`、`tts.py`、`qa.py`、`stock.py`、`jianying.py`、`ledger.py`、`make_video.py`、`src/koubo/framecache.py`（新建） | **B** | 不能 |
| `templates/stage.html`、`templates/motion_grammar.js`（新建）、`templates/koubo_3d.js`、`src/koubo/schema.py`、`matcher.py`、`lookdev.py`、`src/koubo/themes.py`（新建）、`scripts/gen_theme_tokens.py`（新建）、`vibe/vibe_kit.js`、`vibe/stage.html`、`vibe/README.md`、`tests/fixtures/grammar_smoke/`（新建） | **C** | 不能 |
| `vibe.py` | **C 与 D 按函数划分** | **D 只能改**：`_compute_audio_peaks`、`_load_wav_stereo`、`_resolve_sfx_file`、`_extract_stereo_audio`、`_render_audio_master`（以及新增的 `_audio_*` 辅助函数）。**C 只能改**其余函数（视口、取帧、`cmd_preview`、`_open_stage_page`、`cmd_render` 的画面部分）。`cmd_render` 调用 `_render_audio_master(...)` 的那一行由 D 维护，并且签名必须向后兼容 |
| `src/koubo/audio.py`、`sfx.py`、`src/koubo/audio_qa.py`（新建）、`skills/sound/SKILL.md`、`assets/audio/**`、`scripts/fetch_bgm.py` | **D** | 不能 |
| 测试文件 | B：`tests/test_adaptive_framing.py`；C：`tests/test_motion_primitives.py`、`tests/test_theme_tokens.py`；D：`tests/test_audio_rhythm.py` | `tests/test_hybrid_engine.py` 和 `tests/test_vibe_engine.py` **只允许修改与自己契约变更直接相关的单个测试方法**（例如 C 修改原语计数断言、D 修改 SFX 策略断言），改前要在看板上声明方法名 |

**里程碑 M0（各线最先交付、互相解除阻塞，目标在开工后第一个提交内完成）**：

- **C**：`themes.py`（API 冻结）、`stage.html` 的深度通道 CSS 与 `KouboStage.mediaBox()` / `videoFrameSrc()` 辅助函数、`motion_grammar.js` 空壳及其 `<script>` 加载。
- **B**：`framecache.py`（API 冻结），以及 `graphics.py` 把 `_media_layout` / `_stage_video` 注入到 storyboard 载荷中。
- **D**：`audio.RECIPES` 配方表与 `sfx_cues` 解析器（向后兼容）。

依赖缺失时的兜底：B 用 `try: from .themes import get_tokens` 做导入保护，导入失败时回退到内置的 saas_violet 值；C 的 `mediaBox()` 在拿不到 `_media_layout` 时回退到 `data.frame_box`。

### 3.1 跨线共享契约（冻结）

**契约 X1：时间锚点规则（tts 重映射 / schema / audio 共用）**

- `scene.data` 里所有满足以下条件的键都是**主时间轴上的绝对秒数**，换声重配时需要重映射：键名匹配正则 `^(at|t|.*_at|beats|clicks|steps|roll_start)$`，取值为数字或数字数组；或者位于嵌套数组中，例如 `tokens[].at`、`nodes[].at`、`edges[].at`、`pills[].at`、`keys[].t`、`focus_keys[].t`、`box_keys[].t`。
- 以 `_ms`、`_sec` 结尾的键以及 `dur`、`duration` 都是**时长**，**不做重映射**。
- 新原语必须遵守这条规则。`schema._TIME_FIELD_HINTS` 由 C 按此规则更新；`tts.py` 中由 B 用同一条正则做递归重映射；B 的测试会交叉校验两边是否一致。

**契约 X2：深度通道（`stage_fg` 前景排版层）**

- 新的镜头层级 `scene.layer = "media_sandwich"`。旧值 `over_person` 和 `ar_sandwich` 的行为不变。
- 在 `media_sandwich` 区间内，graphics 渲染两遍：
  - `stage_bg`：不透明，包含画布背景和所有**不带** `.koubo-fg` 类的 DOM；
  - `stage_fg`：透明 BGRA，**只包含** `.koubo-fg` 元素及其子孙。
- `stage.html` 必备 CSS（C 负责）：

```css
html[data-koubo-depth-pass="stage_bg"] .koubo-fg { visibility: hidden !important; }
html[data-koubo-depth-pass="stage_fg"] #scenes-layer *,
html[data-koubo-depth-pass="stage_fg"] #topbar { visibility: hidden !important; }
html[data-koubo-depth-pass="stage_fg"] #scenes-layer .koubo-fg,
html[data-koubo-depth-pass="stage_fg"] #scenes-layer .koubo-fg * { visibility: visible !important; }
```

- `KouboStage.setDepthPass(mode)` 必须自己写入 `document.documentElement.dataset.kouboDepthPass = mode`。只有 `back` / `front` 才转发给 `Koubo3D`；`stage_bg` / `stage_fg` 模式下，3D 画布按 `.koubo-fg` 规则处理。
- 透明背景沿用已有的 `koubo-bg-transparent` 类。

**契约 X3：媒体布局注入（Python 是权威，JS 只镜像）**

graphics 在 `loadStoryboard` 之前把 `media.normalize_media_clips()` 的结果写进载荷：

```json
"_media_layout": {
  "clip_03": {
    "start": 34.30, "end": 37.20, "layout": "framed_center", "frame": "monitor", "radius": 18,
    "keys": [
      {"t": 34.30, "box": [401, 190, 1519, 818], "inner": [401, 190, 1519, 818]},
      {"t": 36.83, "box": [96, 260, 768, 638], "inner": [96, 260, 768, 638], "dur_ms": 333, "ease": "inout_cubic"}
    ],
    "src_w": 1280, "src_h": 720, "upscale": 0.873
  }
}
```

- 坐标一律是 `[x0, y0, x1, y1]` 画布像素。`inner` 是去掉窗口顶栏等框体装饰后的内容区。
- JS 辅助函数 `KouboStage.mediaBox(id, t)` 返回 `{x, y, w, h, inner:{x,y,w,h}, radius, visible}`，在关键帧之间按 `ease` 插值。
- 缓动公式冻结，Python 和 JS 必须逐字一致：

| 名称 | 公式 |
|:--|:--|
| `linear` | `u` |
| `out_cubic` | `1-(1-u)^3` |
| `inout_cubic` | `u<.5 ? 4u³ : 1-(-2u+2)³/2` |
| `out_quart` | `1-(1-u)^4` |
| `out_back` | `1+2.70158(u-1)³+1.70158(u-1)²` |

**契约 X4：舞台内嵌视频取帧通道（3D 卡背面、叠层板、墙面贴片、VibeKit 共用）**

- `framecache.extract_video_frames(src, fps, max_w=960, trim_start=0.0, max_sec=None) -> {"dir": Path, "pattern": "frame_%05d.jpg", "fps": int, "count": int, "w": int, "h": int}`
- 缓存目录：`cache/stage_video/<sha256[:16]>_<fps>_<max_w>/`。
- graphics 会扫描 `scene.data` 里媒体类键（`media`、`src`、`video`、`back.media`、`layers[].media`、`tiles[].src`）引用的视频文件，抽帧后注入：`"_stage_video": {"<原始 src 字符串>": {"uri_pattern": "file:///…/frame_%05d.jpg", "fps": 30, "count": 412}}`。
- JS 辅助函数 `KouboStage.videoFrameSrc(src, localSec)` 返回 `<img>` 可用的单帧 URI，越界时循环。
- graphics 在含舞台视频的区间内，每次 `renderAt` 之后都要等待 `document.images` 全部加载完成再截图。
- `vibe.py` 复用同一个 `framecache`（由 C 接入）。

**契约 X5：原语时间锚点 → SFX 配方（C 产出锚点，D 消费；scaffold 不再生成轮转音效）**

| 原语 / 转场 | 锚点字段 | 自动配方（`audio.RECIPES`） |
|:--|:--|:--|
| `kinetic_stamp_pop` | `tokens[].at`（或 `start_at` + `stagger_ms`）、`counter.at`、`subline_at` | `kinetic_char_pop_burst`、`counter_roll_ticks` |
| `card_stack_3d` | `tilt_at`、`separate_at`、`pills_at` + `pill_stagger_ms` | `card_3d_lift_stack` |
| `card_flip_reveal` | `flip_at` + `flip_ms` + `stagger_ms`、`zoom_handoff.at` | `card_flip_3d_compound`（第 2 张起自动降 3dB、`rate` 1.05、声像偏移） |
| `framed_media_callout` | `_media_layout[clip_id].start`、`pills[].at`、`outer.callout.at` | `framed_media_glide`、`micro_tick`（框内换图）、`bubble_soft` |
| `parallax_wall_hero` | `eyebrow_at`、`title.tokens[].at`、`shift.at`、`kpi_card.at` | `hook_bg_drift_reveal` + `kinetic_char_pop_burst` |
| `timeline_graph_flow` | `nodes[].at`、`edges[].at`、`groups[].at` | `timeline_node_cascade` |
| `asymmetric_focus_morph` | `focus_keys[].t` | `framed_media_glide`（低增益） |
| `enter_transition` 中 `kind ∈ {radial_wipe, curtain_up}` 的明暗翻转 | `scene.start` | `section_riser_hit` 或 `news_pause_stinger`（取决于前一段是否有 ≥ 0.45s 的停顿） |

### 3.2 Track A：Skill 与导演手册（架构师负责，蓝图发布后立即开工）

| 文件 | 精确改动 |
|:--|:--|
| `docs/motion-grammar.md`（**新建，核心**） | ① 5 轴语法定义和取值表（即 §2 的落地版）。② 每个新原语的“何时用 / 不该用 / 参数区间 / 推荐搭配的 SFX 配方”。③ **品类参考配方库**，共 6 条：`explainer_bipolar`（V1/V2）、`science_archive`（V4）、`news_swiss`（V5）、`showcase_spatial`（V3/V6）、`product_launch`（V7）、`story_cinema`。每条配方写明 5 条轴的取值、指纹特征、可偏离的旋钮、反例。④ 动效物理参数表：盖章弹簧 `stiffness 240–280 / damping 14–18 / 过冲 5–8%`；数字滚动 `easeOutQuart 700–1100ms`；3D 翻转 / 镜头 `cubic-bezier(.45,.05,.55,.95) 350–650ms`；语素错峰 `60–90ms`，关键词前加 `+60ms` 气口。⑤ 转场优先级：共享元素 > 摄影机平移 > 明暗幕布 / 径向擦除 > 160–250ms 淡切；禁用震屏、闪白、轰炸式动效。⑥ 动效 ↔ SFX 的 8 条配方及克制上限（与 D 的配方表互相引用，数值以 D 的代码为准）。⑦ 防锁死规则（§2.2）。 |
| `docs/aesthetic-bible.md` | 替换“单一白紫”倾向：加入 10 主题对照表、明暗强调色规则、画布材质与字体令牌、**媒体构图铁律**（下方 B-1 的面积带和放大上限、`ambient_bg` 的使用条件、竖图进横屏的路由规则）、底部字幕胶囊和关键词染色规则；修正“5 套已校准真实曲目”这一与事实不符的描述。 |
| `docs/director-playbook.md` | 0–3 秒三段钩子语法；每 3–6 秒画面刷新一次、同镜内逐步递进；明暗翻转节奏（15–40 秒一幕，45 秒以上至少 1 次）；留存结构（视线锁定蒙太奇、A/B 问答、首尾呼应、开放式结尾）；信任锚点（来源角标、在实拍上叠活图表）；“讲原理时克制，展示时音乐全开”；修正“四大母版 / 17 类音效”等漂移表述。 |
| `skills/auto-aividio/SKILL.md` | 第 1 道闸口的策划案中**新增必填项**：所选主题、明暗规划、每一幕的“5 轴取值”、所用参考配方及偏离点、SFX 配方计划。工作流中加入 `layout:"auto"` 默认值和 `media_sandwich` 用法；指引通过 `catalog --schema` 查询新原语字段；加入多主题自检（`preflight --themes`）；两道闸口措辞**原样保留**。 |
| `AGENTS.md`（**只做外科手术式修改**） | ① 原语数量改为“57+（以 `catalog --count` 为准）”。② 红线第 2 条：“默认美学母版按题材从主题库选择，无偏好时兜底用 `saas_violet`”；主题列表改为引用 `themes.py`。③ 红线第 4 条：静图推镜补充“画框内静图 0.6–1.0%/s，且含推镜在内的总放大倍率 ≤ 1.25×”。④ 新增 1 行媒体构图红线：“非 `ambient_bg` 媒体禁止放大超过 1.25×；全屏铺满必须显式 opt-in”。⑤ 模块速查表补上 `themes.py / framecache.py / audio_qa.py / motion_grammar.js / motion-grammar.md`。**Gate 1、Gate 2、三层配比、插件化、SHA-256 等条文一字不改。** |

完成标准（DoD）：上述 5 个文件全部落盘；全仓文档 grep 不再出现“51 套”“42 套”“四大母版”“17 类”；在 C、D 合并后，再做一次数值终校（原语名称、配方 id）。

### 3.3 Track B：自适应画框、合成分层与管线修复

#### B-1　`media.py`：分辨率感知画框求解器

```python
VALID_LAYOUTS = {"auto","framed_center","framed_left","framed_right","split_left","split_right",
                 "editorial_float","device_phone","pip_corner","ambient_bg",
                 # 旧值保留，但全部经过求解器的护栏
                 "full","overlay","right_panel","bg_dim"}
VALID_FRAMES  = {"auto","none","mat","glass","browser","monitor","polaroid","device_phone",
                 "saas_window","saas_window_dark"}
MAX_UPSCALE_CRISP = 1.25   # 求解器硬上限（ambient_bg / bg_dim 除外）

def resolve_adaptive_frame(src_w, src_h, crop_pct, canvas_w, canvas_h, *, layout="auto",
        area=None, anchor=None, max_upscale=1.25, topbar_h=0, bottom_safe=150,
        portrait_canvas=False) -> dict:
    """返回 {"layout","box":[x0,y0,x1,y1],"inner":[...],"fit","upscale","area_ratio",
             "demoted_from":str|None,"flags":[...]}。纯函数，不做 IO，必须有单元测试。"""
```

求解规则（冻结）：

1. 有效像素：`eff_w = src_w × (1 - cl - cr)`，`eff_h = src_h × (1 - ct - cb)`，`ar = eff_w / eff_h`。画框的宽高比**默认等于媒体宽高比**，即 `fit = "contain"`，不裁切。
2. 各预设的目标面积（占画布面积）与锚点：

| 预设 | 目标面积 | 面积带 | 锚点 / 宽度约束 |
|:--|:-:|:-:|:--|
| `framed_center` | 0.34 | 0.24–0.46 | (0.50, 0.52) |
| `framed_left` / `framed_right` | 0.28 | 0.22–0.38 | 宽 ≤ 0.56W，另一侧留给外部排版 |
| `split_left` / `split_right` | 0.32 | — | — |
| `editorial_float` | 0.22 | — | 倾斜 ±1.5°，配 `polaroid` 框 |
| `device_phone` | — | — | 高 0.62–0.78 × 安全区高度 |
| `pip_corner` | 0.04–0.08 | — | — |

   竖屏画布（9:16、3:4）的面积带改为 0.28–0.50，宽度上限 0.86W。
3. 计算过程：`w = sqrt(area × A × ar)`，然后依次钳位到 ① 安全区（中心预设宽 ≤ 0.62W，高 ≤ 0.72 × 安全区高度）、② **`w ≤ eff_w × max_upscale`**。
   - 被放大上限钳住后面积 < 面积带下限：保持原尺寸，**不放大**，并标记 `undersized`；
   - `eff_w × 1.25 < 0.22 × canvas_w`：标记 `too_small`，QA 判定 fail。
4. `layout = "auto"` 的路由：
   - `ar < 0.9`（竖图 / 手机录屏）→ `device_phone`，**禁止 cover 裁切，也禁止用模糊放大补边**；
   - 截图 / 证据 → `framed_center` 配 `browser` 框；
   - 自有素材 → `framed_left` 配 `monitor` 框；
   - 其余 → `framed_center` 配 `glass` 或 `mat` 框（按明暗选择）。
5. `full` 降级规则：只有 `eff 放大倍率 ≤ 1.25`，**并且**（视频源 ≥ 1080p 或显式 `allow_fullbleed: true`）时才保留；否则降级为 `framed_center`，并记录 `demoted_from: "full"`。`overlay` / `right_panel` 保留原有锚点语义，但同样执行放大上限并按需缩框。用户显式给出的 `box` 也受上限约束，除非写 `allow_upscale: true`（最高到 1.5，QA 给 warn）。
6. `ambient_bg`（新）/ `bg_dim`（旧）是**唯一的显式全屏氛围层**，强制满足 `blur ≥ 10`，并且：暗场 `brightness ≤ 0.42`；亮场改为 `tint_mode: "light_frost"`（白纱 0.72）。新增 `pan_vec`（斜向漂移，px/s）参数。
7. 推镜也计入放大倍率：`base_scale × (1 + rate × dur) ≤ max_upscale`，超出时自动下调 `rate`。画框内静图的默认推镜速率为 `0.008/s`。
8. 缩放质量：缩小用 `INTER_AREA`；放大（1.0 < s ≤ 1.25）用 LANCZOS，再加轻度 USM 锐化（amount 0.3）。
9. 框体渲染全部读取 `themes.get_tokens(meta.aesthetic, 当前镜头明暗)`。新增 `mat / glass / browser / monitor / polaroid / device_phone` 6 种框，统一具备圆角遮罩、1px 细亮边和双层阴影（**任何布局都不再跳过这些效果**）。
10. 入场 / 退场：`enter: {"kind": "fade|spring_up|scale_pop|clip_reveal|glide_left|glide_right", "dur_ms": 420}`，`exit` 同理。`box_keys` 实现画框变位（共享元素式让位），插值使用契约 X3 的缓动公式。
11. `normalize_media_clips` 输出新增字段：`upscale`、`area_ratio`、`crop_loss`、`demoted_from`、`flags`、`keys`。

media_clips 完整写法：

```json
{"id":"clip_03","src":"assets/own/demo.mp4","start":34.3,"end":37.2,
 "layout":"auto","frame":"auto","area":0.34,"anchor":[0.5,0.52],"fit":"contain",
 "enter":{"kind":"spring_up","dur_ms":420},"exit":{"kind":"fade","dur_ms":200},
 "box_keys":[{"t":36.83,"layout":"framed_left","area":0.20,"dur_ms":333,"ease":"inout_cubic"}],
 "ken_burns":{"rate_per_sec":0.008,"focus":[0.5,0.45]}}
```

#### B-2　`compose.py` + `graphics.py`：新合成栈

```text
[0] 画布 / ambient_bg(under_stage) → [1] stage_bg 通道 → [2] media over_stage（画框媒体）
→ [3] person（真人） → [4] media over_person → [5] stage_fg 通道（透明，仅 .koubo-fg） → [6] 字幕
```

- 画框类布局默认 `z_layer = "over_stage"`；`pip_corner` 默认 `over_person`。
- `graphics.collect_overlay_scene_intervals` 扩展为返回 `media_sandwich_iv`。新增 `render_stage_fg_frames(storyboard, times, intervals, …)`，写法参照 `render_ar_depth_pass_frames`，使用 `force_depth_pass = "stage_fg"`。主渲染流程在这些区间内使用 `stage_bg` 通道。
- `_compose_frame(..., fg_frame=None)`：在 over_person 媒体之后、字幕之前，用 alpha 混合叠上前景帧。预览静帧（`export_stills`）和成片渲染两条路径都要接入。
- 注入 `_media_layout`（契约 X3）和 `_stage_video`（契约 X4）。含舞台视频的区间在每次 `renderAt` 后等待图片加载完成。
- 字幕：新增 `meta.subtitle.style` 取值 `capsule_dark | capsule_light | minimal_low`（默认读主题令牌），以及 `meta.subtitle.accent_words` 关键词按令牌强调色染色。

#### B-3　`scaffold.py`：用语法规划取代机械套壳

1. `_discover_project_media`：用 PIL 读取图片尺寸（修复图片宽高恒为 0 的问题）。
2. 删除写死的 `clip_box`。所有来源统一写 `layout: "auto"`、`frame: "auto"`。**有媒体时不再跳过舞台文字**，改为生成 `framed_media_callout` 镜头（`layer: "media_sandwich"`，`data.clip_id` 指向媒体）。
3. 修复 `ken_burns` 键名：`{"rate_per_sec": 0.008, "focus": [0.5, 0.45]}`。
4. 明暗规划：按叙事节拍生成 `meta.polarity_plan`（钩子 → 痛点 → 干货 → 收尾），满足 §2.2 第 4 条的翻转次数；删除 `idx % 3` 轮换。
5. 模板选择：删除首镜 / 尾镜的强制模板和固定模板池；改为按“视觉句式”（钩子 / 证据 / 对比 / 结构 / 数据 / 金句）从原语库中加权选择，以项目名为种子做 1–2 轴变异，并执行多样性约束。参考配方的取值从 `docs/motion-grammar.md` 的配方表同步到 `scaffold._GENRE_RECIPES`（只作为参考字典）。
6. **SFX**：删除 `_SFX_ROTATION` 轮转、`+0.08s` 延迟和 `explicit=True`。scaffold 只写 `sfx_cues: []` 和 `meta.audio.sfx_mode: "auto"`，音效交给 D 的配方引擎按契约 X5 推导。如需写显式 cue，一律用 `gain`（**不再出现 `volume`**）。`bgm_segments` 保留 `volume` 键（`audio.py:1405` 读取的就是它，属于合法用法）。

#### B-4　`tts.py`

`remap_storyboard_timings` 改为按契约 X1 递归重映射 `scene.data`，补齐目前遗漏的 14 类时间锚点和所有新原语字段；同时重映射 `media_clips[].box_keys[].t`、`sfx_cues[].steps`、`sfx_cues[].layers`（layers 是相对偏移，不映射，只移动 `t`）。

#### B-5　`stock.py`

- 图片宽度 ≥ 1280 为首选；960–1279 打上 `framed_only` 标记后可入库；**< 960 拒收**。
- API 返回 `width = 0 / None` 时，下载后用 PIL 探测尺寸，不达标就删除。
- 视频 ≥ 1280 为首选；960–1279 标记 `framed_only`；低于 960 拒收（Openverse / Wikimedia / Archive 的 640 和 800 阈值全部上调）。

#### B-6　`qa.py`（同时接入 D 的音频门禁）

| check_id | 规则 |
|:--|:--|
| `media_upscale_guard` | 非 ambient 媒体：`upscale > 1.25` 给 warn，`> 1.50` 给 fail（且 per-clip `max_upscale` 默认硬钳 `<= 1.25`，仅 `allow_upscale: true` 放宽至 `<= 1.50`） |
| `media_crop_loss_guard` | cover 模式下 `crop_loss > 0.45` 给 warn |
| `media_area_band` | 画框面积 < 0.12 或 > 0.60 给 warn；被降级的 `full` 写入 info |
| `fullbleed_lowres` | 非 ambient 媒体全屏且源宽 < 1600：fail |
| `primitive_diversity` | 相邻镜头重复同一原语、或单一原语占比 > 30%：warn |
| `polarity_flip_count` | 时长 ≥ 45s 少于 1 次翻转、≥ 100s 少于 2 次：warn |
| 视觉配比口径修正 | 画框媒体（面积 ≥ 0.12、可见时长）计入“实拍 / 证据”占比，**让克制的小框不再因为“纯代码占比偏高”被误判** |
| `audio_qa.run_audio_checks(...)` | 由 D 实现，B 在 `run_qa_audit` 里调用一次并合并结果 |

`generate_contact_sheet` 在每格下方标注 `layout / upscale / 主题 / 明暗`。

#### B-7　`make_video.py` / `jianying.py` / `framecache.py`

- `make_video.py`：
  - 新增 `catalog --count`；
  - 新增 `preflight --themes a,b,c`：同一份 storyboard 按多个主题各渲染一张接触表，输出到 `output/theme_check/<theme>.jpg`；
  - CLI 文案中的“51 套”改为动态数字；
  - `render` 的 `--approved` 门禁保持不变。
- `jianying.py`：导出剪映草稿时，媒体变换使用求解后的 `box`。
- `framecache.py`：见契约 X4。

**B 的完成标准**：`tests/test_adaptive_framing.py` 全部通过；30 个旧测试零回归；示例项目在 `preflight` 中没有 `media_upscale_guard` fail。

### 3.4 Track C：可组合视觉原语、主题令牌与 VibeKit 3D

**代码组织**：

- 7 个新原语全部写在 `templates/motion_grammar.js`，参照 `koubo_3d.js` 的先例，在 `stage.html` 中 `koubo_3d.js` 之后加一行 `<script src="./motion_grammar.js">`；通过 `KouboStage.registerRenderers({...})` 注册。
- `stage.html` 只做外科手术式改动：令牌标记区、明暗作用域、深度通道 CSS、`mediaBox` / `videoFrameSrc` / `motion()` 辅助函数、`enter_transition` 转场引擎、43 处写死颜色迁移、内嵌图从 `object-fit: cover` 改为 `contain`（带令牌底色衬底）、“42 套”等计数字符串清理。
- `schema.py` 的 `_load_stage_schemas_cached` 在解析 `koubo_3d.js` 的基础上，再解析 `motion_grammar.js`。
- `matcher.STAGE_EFFECT_CATALOG` 登记 7 个新原语，新增分类 `grammar`。`matcher` 不再把 `saas_*` 设为最高优先级，改为按品类和配方加权。

**通用约定**：

- 所有新原语的根节点都带 `koubo-scene` 类，以及 `pol-light` 或 `pol-dark` 类（由 `scene.theme` 决定）；如果设置了 `scene.aesthetic_override`，再加 `data-aesthetic` 属性。
- 需要叠在媒体之上的元素加 `koubo-fg` 类。
- 只允许使用 `var(--t-*)` 令牌颜色。动画时长统一乘以 `--m-dur-scale`。
- 每个原语提供 `data.variant` 至少 2 种取值。时间字段遵守契约 X1。

#### C-1　`kinetic_stamp_pop`（语素分组盖章弹簧，可选滚动计数器和背景条）

```json
{"template":"kinetic_stamp_pop","theme":"dark","data":{
  "variant":"stamp|rise|blur_focus|mask_up",
  "tokens":[{"text":"全是","at":2.70},{"text":"AI","at":2.90,"accent":true},{"text":"剪的","at":3.07}],
  "text":"全是AI剪的","accent_words":["AI"],"start_at":2.70,"stagger_ms":null,"split":"char|word|token",
  "drop_px":180,"scale_from":1.28,"overshoot_px":12,"spring":{"stiffness":260,"damping":14,"mass":0.8},
  "eyebrow":"","eyebrow_at":null,"subline":"看完这期，你也能会","subline_at":3.9,"subline_accent":["你也能会"],
  "counter":{"from":0,"to":3853264,"at":0.0,"dur_ms":1100,"label":"播放","exit_at":2.6},
  "bg_strip":{"kind":"none|media|timeline","src":"","opacity":0.24,"drift_px_s":40},
  "align":"center|left","size":"xl|l|m","fg":false}}
```

- 优先使用 `tokens`。没有 `tokens` 时按 `text` 加 `stagger_ms` 自动生成：默认每个语素间隔 60–90ms，关键词前额外加 60ms 气口。
- 单字动画：`translateY(-drop → +overshoot → 0)`、`scale(scale_from → 1)`、`opacity(0 → 1)`，主体下落 100–133ms，余震约 150ms。
- 关键词使用 `--t-accent`。

#### C-2　`card_stack_3d`（2.5D / 3D 轴测叠层 + 磨砂顶板 + 浮动胶囊）

```json
{"data":{"variant":"isometric|exploded_side",
  "layers":[{"index":"01","label":"画面","kind":"media|chart|graph|text","media":"assets/x.mp4","title":"","lines":[]}],
  "top_frosted":true,"tilt":{"rotateX":46,"rotateZ":-22,"scale":0.86,"perspective":1400},"z_gap_px":72,
  "inherit_from":"flat|none","tilt_at":14.0,"separate_at":14.33,"pills_at":14.5,"pill_stagger_ms":90,
  "legend":{"pos":"right|left|none"},"hover_px":4}}
```

- 支持 2–5 层，顺序从下到上。磨砂顶板使用 `--t-card` 加 `--t-rim`，可以透过它看到下层。
- 层内媒体：图片走 `contain`；视频走 `videoFrameSrc`（契约 X4）。

#### C-3　`card_flip_reveal`（真 3D 翻牌：正面文字 → 背面画面，角标，可选放大接管）

```json
{"data":{"variant":"pair|single|triple",
  "title_pill":{"text":"一眼就能看出是AI做的","accent":["AI"]},
  "cards":[{"front":{"index":"01","title":"画面是假的","sub":""},
            "back":{"media":"assets/factory.mp4","media_kind":"image|video|component","label":"真实画面","index":"01"},
            "badge_front":"×","badge_back":"✓"}],
  "flip_at":27.8,"flip_ms":400,"stagger_ms":200,"perspective":1100,"ease":"sine_s","badge_overhang":0.35,
  "zoom_handoff":{"card":0,"at":30.1,"dur_ms":400}}}
```

- 实现要求：`preserve-3d`；正反两面都设 `backface-visibility: hidden`；背面预旋转 180°。
- 背面要叠一层暗渐变护字罩，`component` 类型可以内嵌一个子原语的数据。
- 角标在翻面后单独做 `scale 0.5 → 1` 弹出。
- `zoom_handoff`：指定的卡片放大接管全画布（共享元素转场）。

#### C-4　`framed_media_callout`（画框媒体 + 框内胶囊 / 框外多级排版 / 章节条，配合 B 的 `media_sandwich`）

```json
{"template":"framed_media_callout","layer":"media_sandwich","data":{
  "clip_id":"clip_03","frame_box":null,
  "variant":"pills_inside|outer_editorial|monitor_split|ratio_bar",
  "pills":[{"text":"新闻","at":34.5},{"text":"发布会","at":35.17}],
  "outer":{"side":"right|left|below","eyebrow":"","title_parts":[{"t":"全流程"},{"t":"最关键","accent":true}],
           "kpi":{"pre":"我介入","value":"10","unit":"分钟","at":81.2},"chips":["控节奏","挑画面"],
           "callout":{"label":"我发一段修改意见","quote":"这一段太拖了，帮我收紧一点。","accent":["帮我收紧一点。"],"at":83.0}},
  "chapter_rail":{"segments":[{"label":"开头"},{"label":"这段太拖","state":"alert"}],"align":"frame"},
  "ratio_bar":{"pct":0.55,"left":"实拍 50-60%","right":"其余是图表","at":35.0},
  "chapter_tag":"01 画面","source_note":"来源：……",
  "annotations":[{"kind":"arrow|circle|underline","target":[0.62,0.40],"label":"","at":36.0}]}}
```

- 每一帧都从 `KouboStage.mediaBox(clip_id, t)` 读取画框位置。
- 框内胶囊和压边标注加 `koubo-fg` 类，并在增减时以 flex 布局自动重新居中。
- 章节条、配比条与画框严格左右等宽对齐。`annotations` 的坐标是相对画框的归一化坐标。

#### C-5　`parallax_wall_hero`（斜向运动卡片墙 + 遮罩 + 盖章标题 + 可选倾斜 KPI 卡）

```json
{"data":{"variant":"marquee|grid_drift",
  "tiles":[{"src":"assets/a.jpg"},{"kind":"stat","text":"+52,666"}],"rows":3,"angle_deg":-11,
  "row_speeds_px_s":[180,-150,170],"tile_ar":1.78,"gap_px":20,
  "scrim":{"opacity":0.68,"radial":true,"brightness":0.45},
  "eyebrow":"最近一个月 · AI 全自动发了","eyebrow_at":0.2,
  "title":{"tokens":[{"text":"104","at":1.2,"accent":true},{"text":"条视频","at":1.4}]},
  "shift":{"at":3.3,"title_to_x":0.29,"dur_ms":300},
  "kpi_card":{"title":"近 30 天账号数据","tag":"日均 3-4 期","kpis":[{"label":"净增粉丝","value":52666,"prefix":"+"}],
              "sparkline":[3,5,4,8,12,18],"tilt_deg":1.2,"at":3.3}}}
```

- 墙面贴片同样执行放大上限：贴片尺寸由 `tile_ar` 和行高决定，`img` 一律用 `contain` 或 `cover` 时裁切损失不超过 0.25。
- 亮场使用 `scrim_rgb` 做白纱遮罩。

#### C-6　`timeline_graph_flow`（时间线轨道 / 滚动刻度图谱 / 节点树 / 贝塞尔流向弧 / 路径对比）

```json
{"data":{"mode":"rail|atlas|tree|flow|path_compare",
  "nodes":[{"id":"a","label":"梁文锋","sub":"","year":"2015","media":null,"parent":null,"at":66.5,"x":null,"y":null}],
  "edges":[{"from":"a","to":"b","label":"2015 创立","at":67.17,"draw_ms":1100,"style":"line|bezier_flow","weight":1}],
  "groups":[{"ids":["a","b"],"label":"现成 六成","tone":"muted|accent","at":78.8}],
  "camera":{"follow":true,"keys":[{"t":68.0,"focus":"b","zoom":1.4}]},
  "ruler":{"from":-3200,"to":2026,"pointer_keys":[{"t":86.0,"value":1913}]},
  "layout":"auto|manual","max_visible":6}}
```

- 节点按“锚点 → `stroke-dashoffset` 连线 → 子节点 `scale 0 → 1.06 → 1` 绽放 → 挂标签”的顺序出现。
- 自动布局保证节点**互不重叠**；节点数超过 `max_visible` 时由摄影机平移跟随。
- `path_compare` 模式：先画出迂回路径，再把它压暗到 0.22 透明度，最后用一条直线一箭穿心。

#### C-7　`asymmetric_focus_morph`（双卡不对称焦点形变）

```json
{"data":{"variant":"duo|trio","panels":[{"title":"Qwen4-Max","sub":"","media":"","kpis":[]},{"title":"混元","media":""}],
  "focus_keys":[{"t":81.0,"focus":0},{"t":87.3,"focus":1}],"focus_w":0.63,"side_w":0.26,"side_opacity":0.38,
  "morph_ms":750,"gap_px":40}}
```

#### C-8　转场语法（满足 `radial_theme_wipe` 需求，适用于任意镜头）

```json
"enter_transition":{"kind":"radial_wipe|curtain_up|shared_morph|camera_pan|fade","origin":[0.82,0.12],"dur_ms":400,"from_scene":"auto"}
```

- `radial_wipe`：在前后两个镜头的重叠窗口内，对新镜头根节点插值 `clip-path: circle(r at cx cy)`，从触发点扩展到覆盖全屏的 150%，曲线为 `cubic-bezier(.4,0,.2,1)`。如果两个镜头的 `scene.aesthetic_override` 或明暗不同，就得到 V7 式的换肤效果。
- `curtain_up`：明暗幕布上滑。
- `shared_morph`：配合 `card_flip_reveal.zoom_handoff` 或 B 的 `box_keys` 使用。
- 渲染引擎在 `renderAt` 中统一处理，原语本身不需要感知。

#### C-9　`themes.py` / `gen_theme_tokens.py` / `lookdev.py`

- 交付 §2.3 的 API 和 10 套主题。
- `lookdev` 的风格预演图支持 `--themes`，同时输出亮暗两种明暗。
- `scripts/gen_theme_tokens.py --check` 返回非 0 表示令牌不同步，测试会调用它。

#### C-10　VibeKit 3D（`vibe/vibe_kit.js`、`vibe/stage.html`、`vibe.py` 的非音频部分、`vibe/README.md`）

1. **视口自适应**：`VibeKit.W / H` 从 `window.__VIBE_VIEWPORT = {w, h}`（由 `vibe.py` 注入）读取；`stage.html` 和 `vibe_kit.js` 里所有写死的 `1920 / 1080` 全部改为变量，并加入 9:16 测试。
2. `VibeKit.TOKENS` 与 `applyTheme(id, polarity)`：内容写在 `vibe_kit.js` 的标记区，由 `gen_theme_tokens.py` 生成。
3. `createFlipCardMesh(frontTex, backTex, {w, h, radius, thickness})`：真双面卡（两片背靠背的面片，或用 `gl_FrontFacing` 着色器），配合 `flipAt(t, t0, ms)` 实现 S 曲线翻转和 90° 换面。
4. `createKineticText(text, {tokens, stagger_ms, spring, accent})`：逐字形生成画布贴图，用 `staggerSpring` 驱动。
5. `createFramedMediaCard({frames | texture, frame: "monitor|glass|polaroid", hud: {title, chips, kpi}})`：视频贴图走 `framecache` 抽出的帧序列，保证 60fps 锁帧；外部 HUD 文字写在 DOM 覆盖层。
6. `createNodeGraph(nodes, edges, {drawProgress, camera})`：3D 节点星座，连线按进度生长，配合 `screenToWorld` 做 HUD 标签挂靠。

**C 的完成标准**：`tests/test_motion_primitives.py` 和 `tests/test_theme_tokens.py` 全部通过；`catalog --schema <新原语>` 能输出完整字段；多主题冒烟测试通过（见 §4）。

### 3.5 Track D：音频、峰值对齐 SFX 与 BGM 引擎

1. **`sfx_cues` 结构**（向后兼容，`audio.py` 解析）：

```json
{"t":28.10,"name":"card_snap_crisp","gain":0.58,"align":"peak|start","lead_ms":-20,"pan":-0.2,"rate":1.0,
 "recipe":"card_flip_3d_compound","steps":[2.60,2.77,2.90],"pitch_ramp_pct":3.0,"pan_alt":0.18,
 "layers":[{"name":"air_slide_soft","offset_ms":-110,"align":"peak","gain":0.65}],"group_id":"hook_5char","explicit":true}
```

   - `align` 默认值：只要素材清单里的 `peak_time_sec > 0.04`，就默认用 `peak`；`lead_ms` 默认 `-20`（取值范围 -5 到 -47）。
   - 实际放置时刻 = `t + lead_ms/1000 - peak_time_sec`。
   - `steps` 表示微爆发序列：每组最多 6 声，豁免 `min_gap` / `same_cd` 冷却；每一步升调 3%，左右交替声像。
   - `layers` 表示复合层：组内豁免并发上限。
   - 兼容旧数据：遇到 `volume` 键时读作 `gain`，并给出 warning。
2. **`audio.RECIPES`**：实现 8 条配方，即 `kinetic_char_pop_burst / card_flip_3d_compound / card_3d_lift_stack / framed_media_glide / timeline_node_cascade / hook_bg_drift_reveal / section_riser_hit + news_pause_stinger / semantic_foley_accent`，外加 `counter_roll_ticks`、`micro_tick`、`bubble_soft`。数值取自音频报告 §6.1。另有自动推导器 `derive_motion_cues(storyboard)`，按契约 X5 读取原语锚点，与 `tpl_enter_map` 合并，**以显式 cue 优先，避免重复**。
3. **素材**：
   - 用真正宽频（300–2500Hz）的立体声空气滑音替换 `whoosh_cut`；
   - 用真正的反向吸气（峰值位于 75–85% 处）替换 `swoosh_reverse`；
   - 新增 `micro_pop_soft`、`card_snap_crisp`、`air_slide_soft`；
   - `sfx_manifest.json` 为每条素材补充 `peak_time_sec / centroid_hz / stereo_width / band(low|air|side)`；
   - 25 条单声道素材在混音阶段施加 Haas 微展宽（3–6ms）；
   - 所有素材都要通过 `sfx.py` 的多源检索和 CC0 台账。
4. **BGM**：
   - 运行 `scripts/fetch_bgm.py` 把真实曲目放到 `assets/audio/custom/bgm_*.wav`，目标扩充到 8 首，每首 90–180 秒，带完整编曲段落；保留 CC-BY 署名台账，渲染时输出 `output/credits.txt`。
   - 查找顺序：`custom` → `v3` 合成音。回退到合成音时打印醒目警告，并由 QA 给出 `bgm_real_asset` warn。
   - `vibe.py` 的 `_render_audio_master` 改为优先读取 `ASSETS_AUDIO_CUSTOM_DIR`。
5. **响度档位** `meta.audio.master_profile`：

| 档位 | 集成响度 | LRA | True Peak | 对标 |
|:--|:-:|:-:|:-:|:--|
| `viral_explainer`（默认） | -11.5 ±0.8 LUFS | 2.0–3.2 LU | ≤ -1.0 dBTP | V1 / V2 / V5 |
| `editorial_cinema` | -13.5 LUFS | 2.5–4.0 LU | ≤ -1.2 dBTP | V3 / V4 |
| `music_showcase` | -13.0 LUFS | — | ≤ -1.0 dBTP | V6 / V7 |

   用 `ebur128` 测量后闭环微调。保留现有的“先降噪、后轻压”顺序。
6. **前瞻式闪避**：
   - 口播时 BGM 位于人声下 15–17dB（`viral_explainer`）或 18–21dB（`editorial_cinema`）；
   - 停顿抬升按时长分档：0.25–0.45s 抬 `+3.5~4.5dB`；0.45–1.0s 抬 `+6~9.5dB`；≥ 1.5s 的纯展示段抬 `+10~14dB`，同时撤掉人声频段挖槽；
   - 前瞻 40ms，起压 35ms，释放 180 / 280ms。
7. **BGM 段落**：
   - `bgm_segments[].section_energy` 取 `intro | body | breakdown | climax | showreel`，`stereo_width` 取 0.45–1.15；
   - 切换点自动吸附到 `chapters[].start` 或附近 ≥ 0.35s 的停顿；
   - 删除 `duration × 0.58` 的机械切分；
   - `bgm_fade_in_sec` 默认 0.15。
8. **节拍网格**：`analyze_beat_grid(wav) -> {bpm, phase_s, beats, downbeats, sections}`。`vibe.py` 的 `_compute_audio_peaks` 返回值保持原有键名，并在此基础上增加 beats；纯音乐模式下视觉锚点吸附到节拍，SFX 提前 15–35ms。
9. **克制上限**（写入代码作为默认值，同时写入 `skills/sound/SKILL.md`）：
   - 频段只走三条安全通道：低频 < 220Hz、上高频 3.2–7.5kHz、宽立体声侧翼；
   - 口播期装饰音 -13 到 -17dB，语义音 -10 到 -12dB；
   - 密度预算：`editorial` 6–12 簇/分，`explainer` 14–22 簇/分，showcase 段 35–80 次/分；
   - 任意 100ms 窗口内并发 ≤ 2（复合层除外）；不允许两条长尾音互相叠加；
   - `scene.sfx_silence: true` 或金句 / 模仿对白区间内，静音全部装饰音；
   - 框内快速换图（< 1s/张）只允许 `micro_tick`，**禁止使用 Whoosh**。
10. **`audio_qa.py`**：`run_audio_checks(project_dir, storyboard, final_path) -> list[check_item]`，返回结构与 `qa._check_item` 相同（`check_id / category / severity / detail / fix_hint`）。包含以下检查：`bgm_real_asset`、`ebur128_loudness`、`sfx_peak_alignment`、`sfx_legacy_volume_key`、`sfx_density_budget`、`sfx_concurrency`。

**D 的完成标准**：`tests/test_audio_rhythm.py` 全部通过；示例成片中 `sfx_peak_alignment` 测得的偏移中位数落在 [-47, 0]ms 区间；响度落在所选档位的容差内；没有 BGM 回退警告。

---

## 4. 验证与验收

### 4.1 自动化测试（`unittest` 标准库，`.venv\Scripts\python.exe -m unittest discover -s tests -v`）

| 文件（负责方） | 用例 |
|:--|:--|
| `test_adaptive_framing.py`（B） | `test_lowres_800x600_never_upscaled_beyond_1_25`；`test_full_demoted_to_framed_when_lowres`；`test_portrait_routes_to_device_phone_no_cover_crop`；`test_area_band_framed_center_24_46`；`test_ken_burns_counts_toward_upscale_cap`；`test_ambient_bg_requires_blur_and_dim`；`test_explicit_box_capped_unless_allow_upscale`；`test_scaffold_probes_image_dims`；`test_scaffold_ken_burns_keys_rate_per_sec_focus`；`test_scaffold_emits_no_volume_key_and_no_rotation_sfx`；`test_compose_stage_fg_drawn_above_media`（用合成帧验证前景像素压在媒体之上）；`test_media_layout_injection_shape`；`test_tts_remap_all_time_anchors_regex`（与 `schema._TIME_FIELD_HINTS` 交叉校验）；`test_stock_rejects_sub_960`；`test_qa_media_upscale_guard_warn_fail`；`test_qa_framed_media_counts_toward_mix`；`test_framecache_extract_and_reuse` |
| `test_theme_tokens.py`（C） | `test_ten_themes_have_light_dark_all_keys`；`test_saas_violet_differs_from_editorial_mono`；`test_gen_theme_tokens_check_in_sync`（`stage.html` 与 `vibe_kit.js` 的标记区）；`test_no_hardcoded_neon_hex_outside_token_block`；`test_polarity_accent_contrast_wcag_ge_4_5`（强调色对画布对比度 ≥ 4.5，大字号场景 ≥ 3.0） |
| `test_motion_primitives.py`（C） | `test_catalog_registers_7_new_primitives`；`test_schema_extracts_new_fields_from_motion_grammar_js`；`test_new_renderers_have_no_hex_literals`；`test_render_each_new_primitive_light_and_dark`（Playwright 截图，画面非空、无异常）；`test_stage_fg_pass_only_fg_visible`（`stage_fg` 通道里非 fg 区域 alpha 为 0）；`test_media_box_interpolation_matches_python_easing`；`test_radial_wipe_transition_midpoint`；`test_timeline_auto_layout_no_overlap_10_nodes`；`test_vibe_viewport_9x16`；`test_vibekit_flip_card_two_textures` |
| `test_audio_rhythm.py`（D） | `test_peak_align_places_riser_hit_0_934s_early`；`test_burst_group_bypasses_min_gap`；`test_compound_layers_offsets`；`test_second_flip_card_minus_3db`；`test_legacy_volume_key_read_as_gain`；`test_derive_motion_cues_from_card_flip_anchor`；`test_bgm_lookup_prefers_custom_dir`（`audio.py` 与 `vibe.py` 两条路径）；`test_ducking_pause_swell_tiers`；`test_master_profile_loudness_within_tolerance`；`test_beat_grid_on_click_track`；`test_audio_qa_items_shape` |

### 4.2 多主题视觉冒烟测试（证明没有被模板锁死，并且画框清晰）

- **夹具**（C 负责）：`tests/fixtures/grammar_smoke/storyboard.json`，约 24 秒，包含 7 个新原语、1 张 800×600 低清图、1 张 1080×1920 竖图、1 段 720p 视频，以及 2 次明暗翻转和 1 次径向擦除。
- **命令**（B 负责）：`make_video.py preflight tests/fixtures/grammar_smoke --themes saas_violet,archival_paper,midnight_blueprint,porcelain_jade`，输出到 `output/theme_check/*.jpg`。
- **断言**：

| 断言 | 说明 |
|:--|:--|
| ① 主题之间确实不同 | 4 张接触表两两之间，平均 ΔE（Lab 色差）≥ 12 |
| ② 画框清晰 | 所有画框媒体的 `upscale ≤ 1.25`；低清图面积 ≤ 0.46；竖图走 `device_phone` |
| ③ 前景层生效 | `framed_media_callout` 的胶囊像素位于媒体框之内，并且未被媒体遮挡 |
| ④ QA 干净 | `media_*` 系列门禁零 fail |
| ⑤ 人工复核 | 由 Track A 人工过目 4 张接触表，并在看板上给出 1–5 分评分 |

### 4.3 验收演示片（严格走 Gate 1 和 Gate 2）

- **选题**：开工前联网检索当周 AI 热点，给出 3 个候选供用户在 Gate 1 选择。示例方向：“AI 智能体开始自己操作电脑：靠谱吗？”“一个人 + AI 一周做出一个 App 的真实成本”“开源模型追平闭源之后，普通人该用哪个”。**不预设结论，不编造数据**，所有事实都要有来源角标。
- **规格**：16:9，1920×1080，75–90 秒，豆包 TTS 纯配音（属于纯配音片，允许 0% 真人出镜）；遵守短片配比上限（纯代码 ≤ 60%，建议 ≤ 55%）；真视频 B-roll ≥ 12%；网页证据 ≤ 22%。
- **刻意不用默认 `saas_violet`**，以证明防锁死：建议主题 `gallery_white`（亮）↔ `midnight_blueprint`（暗），并做 1 次局部径向换肤。配方采用 `news_swiss`，同时在 2 条轴上偏离（转场改用摄影机平移，画框改用 `editorial_float`）。

| 节拍 | 时间 | 明暗 | 视觉（轴②③④） | 声音（轴⑤） |
|:--|:--|:-:|:--|:--|
| 钩子 | 0–3s | 暗 | `parallax_wall_hero`（真实新闻截图贴片墙）+ `kinetic_stamp_pop` 抛出反常识数字 | `hook_bg_drift_reveal` + 微爆发；0ms 零前导 |
| 问题 | 3–15s | 暗 | `framed_media_callout`（720p 实录，`framed_center` 约 0.34 面积 + 框内胶囊重排） | `framed_media_glide`；框内换图配 `micro_tick` |
| 翻转 | 15–17s | → 亮 | `curtain_up` 明暗幕布，停顿 0.5s | `news_pause_stinger` + BGM 抬升 +6dB |
| 拆解 | 17–40s | 亮 | `card_flip_reveal`（误解 → 真实画面）→ `card_stack_3d`（技术栈分层） | `card_flip_3d_compound` / `card_3d_lift_stack` |
| 结构 | 40–58s | 暗 | `timeline_graph_flow`（`tree` 或 `flow` 模式，摄影机跟随） | `timeline_node_cascade`，解析期 BGM 进入 breakdown |
| 对比 | 58–72s | 亮 | `asymmetric_focus_morph`（两种方案）+ 竖屏素材走 `device_phone` | 低增益滑音；金句处留白 |
| 收尾 | 72–85s | 径向换肤 | `radial_wipe` 换肤后，用 `kinetic_stamp_pop` 抛出金句，并用首尾呼应回到片头的贴片墙 | `section_riser_hit`（峰值对齐）→ 结尾 BGM 展开 |

- **闸口流程**：先 Gate 1（策划案、5 轴表、配方偏离说明、风格预演图 `output/style_preview.jpg`）→ 等用户确认 → 再 `scaffold` 并精修 → `preflight --strict` 和 `--themes` 自检 → Gate 2（`output/contact_sheet.jpg`）→ 等用户确认 → 最后 `render --approved`。
- **验收指标**：

| 维度 | 指标 |
|:--|:--|
| 画框 | QA 所有媒体门禁通过，放大倍率 ≤ 1.25 |
| 声画同步 | 偏移中位数 ≤ 0ms |
| 响度 | -11.5 ±0.8 LUFS |
| 节奏 | 至少 3 次明暗翻转 |
| 多样性 | 原语多样性门禁通过 |
| 审片 | `visual_reviews` 平均分 ≥ 4 |
| 资产 | 没有 BGM 回退 |

---

## 5. 施工顺序与合并策略

```mermaid
flowchart LR
  M0["M0 解除阻塞：C 交 themes.py + 深度通道 CSS + mediaBox 空壳；B 交 framecache + 布局注入；D 交配方表"] --> B1["B 画框求解器 + 合成栈 + scaffold/tts/stock/qa"]
  M0 --> C1["C 7 个原语 + 转场 + 令牌迁移 + VibeKit"]
  M0 --> D1["D 峰值对齐 / 微爆发 / 复合层 / BGM / 响度 / audio_qa"]
  M0 --> A1["A 手册与 Skill 初版"]
  B1 --> I["集成：B 合并 → C 合并 → D 合并 → A 终校数值"]
  C1 --> I
  D1 --> I
  A1 --> I
  I --> V["§4.2 多主题冒烟 → §4.3 验收片（Gate 1 / Gate 2）"]
```

- 每条线合并前：30 个旧测试加本线新测试全部通过；在看板上贴出“改了哪些契约 / 新增了哪些字段”。
- 契约 X1–X5 一旦冻结，如需修改，**必须在看板上 @architect 并取得同意**，再由 Track A 同步本文。

