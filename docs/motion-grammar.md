# Auto-AiVidio 五轴可组合动效语法与参考配方库（Motion Grammar）

> **定位**：本仓库视觉与节奏设计的**可组合语法手册**（非死板模板目录）。所有原语、画框、排版、转场与音效均解耦为 **5 条正交轴**，按需自由拼装与换肤，既达到棚拍级爆款质感，又彻底杜绝“千片一面”的 AI 模板疲劳。
> **关联真源**：主题令牌 [`src/koubo/themes.py`](../src/koubo/themes.py) · 审美标准 [`docs/aesthetic-bible.md`](aesthetic-bible.md) · 导演编排 [`docs/director-playbook.md`](director-playbook.md) · 音效细则 [`skills/sound/SKILL.md`](../skills/sound/SKILL.md)。
> **全量原语实时总数与精确字段**：永远以 `make_video.py catalog --count` 及 `make_video.py catalog --schema <id1,id2>` 为准（严禁在文档中写死原语总数，严禁整读 `templates/stage.html`）。

---

## 一、 五轴可组合设计语法（5-Axis Composable Grammar）

每一个镜头（`scene`）都可以拆解为以下 **5 条互相独立的设计轴**，每条轴各取一个值即可自由组合：

```mermaid
flowchart LR
  A1["轴① 主题 × 明暗令牌<br/>aesthetic / polarity / surface / type / motion_feel"] --> S["单镜 Scene"]
  A2["轴② 自适应画框<br/>layout / frame / area / upscale≤1.25× / media_sandwich"] --> S
  A3["轴③ 动态排版<br/>stamp / rise / blur_focus / mask_up / stagger"] --> S
  A4["轴④ 动效原语 + 转场<br/>核心原语 × variant + enter_transition"] --> S
  A5["轴⑤ 声音节奏编排<br/>peak align / lead_ms / burst / compound / ducking"] --> S
```

| 轴 | 控制维度 | `storyboard.json` 入口 | 允许取值概览 |
| :-: | :--- | :--- | :--- |
| **①** | **主题 × 明暗令牌** | `meta.aesthetic`、`meta.theme_overrides`、`meta.polarity_plan`、`scene.theme`（明暗）、`scene.aesthetic_override` | 10 套双极性主题（`src/koubo/themes.py`）× `light/dark` × 14 种 `surface` 底纹 × 4 种 `type` 字体系 × 4 种 `motion_feel` 手感 |
| **②** | **自适应画框** | `media_clips[].layout / frame / area / anchor / enter / exit / box_keys`、`scene.layer: "media_sandwich"` | `auto / framed_center / framed_left / framed_right / split_left / split_right / editorial_float / device_phone / pip_corner / ambient_bg` × `mat / glass / browser / monitor / polaroid / device_phone / saas_window` |
| **③** | **动态排版** | 原语 `data.variant / tokens / split / stagger_ms / spring / accent_words` | `stamp`（盖章下落弹簧）、`rise`（上浮）、`blur_focus`（焦外转锐）、`mask_up`（遮罩擦出）、滚轮焦点列表 |
| **④** | **动效原语 + 转场** | `scene.template`、`scene.data.variant`、`scene.enter_transition` | 全仓共享原语（含 `motion_grammar.js` 7 大新原语 + `stage.html` / `koubo_3d.js` 既有原语）× `radial_wipe / curtain_up / shared_morph / camera_pan / fade` |
| **⑤** | **声音节奏编排** | `meta.audio.master_profile`、`bgm_segments[]`、`sfx_cues[]`、`scene.sfx_silence` | 3 档 EBU R128 响度 + 8 大动效↔音效配方（`align:"peak"` + `lead_ms` `-5..-47ms`）+ 微爆发 `steps` + 复合层 `layers` |

### 轴① 令牌细目速查

- **画布底纹 `surface`（14 种）**：`clean`、`clean_hairline`、`soft_glow`、`dot_grid`、`fine_grid`、`blueprint_grid`、`paper_grain`、`paper_soft`、`film_grain`、`halftone`、`vignette_warm`、`deep_glow_grid`、`soft_radial`、`editorial_lines`（全部自动继承当前主题与明暗令牌，零硬编码色）。
- **字体情绪 `type`（5 种）**：`sans_cn`（现代几何黑体）、`serif_cn`（宋体/明朝编辑体）、`rounded_cn`（圆润现代 UI 字体，用于 `porcelain_jade` / `warm_studio`）、`condensed`（工业超窄体，专供核心大数字）、`mono`（等宽技术/源码标签）。
- **动效手感 `motion_feel`（4 种，全局时长倍率 `--m-dur-scale`）**：

| `motion_feel` | 时长倍率 | 典型气质 | 适用场景 |
| :--- | :-: | :--- | :--- |
| `snappy` | `0.85×` | 利落干脆、低余震 | 快节奏资讯、工具测评、开场 3 秒钩子 |
| `playful` | `1.00×` | 轻弹性、适度过冲 | 产品交互演示、生活教程、轻科普 |
| `editorial` | `1.15×` | 舒缓克制、长尾减速 | 深度科普、商业研报、历史档案 |
| `cinematic` | `1.30×` | 沉稳宏大、空间呼吸 | 纪录叙事、品牌发布、大幕收尾 |

---

## 二、 反模板锁死宪章（Anti-Lock-In Constitution）

以下 6 条规则同时作为策划审片准则与自动化 QA 校验依据：

1. **全量 64 套平等竞选 + 跨片防撞脸账本（Equal Casting & Cross-Project Freshness）**：所有内置舞台原语（包含旧版经典原语、SaaS 组件、3D 引擎与 `motion_grammar.js` 7 套原语）都在 `src/koubo/primitives.py` 拥有统一能力卡，按内容句意、题材、画幅、能量配额与跨片使用记录（`cache/primitive_usage_ledger.json`）**平等打分竞选**，**任何对标复刻原语均零特权**；拆解优质参考片只沉淀可复用的**动作招式（`moves`）**，不制造常驻特权模板。
2. **配方至少偏离 2 条轴（Mandatory ≥2-Axis Deviation）**：第六节的 6 条品类参考配方仅是设计起点。任意一条成片**最多原样沿用某条参考配方的 3 条轴，必须至少在 2 条轴上主动偏离**（例如沿用 `news_swiss` 的画框与声音结构，但改用 `archival_paper` 主题 + `camera_pan` 转场；或自定义 `meta.theme_overrides`）。
3. **原语与视觉风格完全解耦**：所有原语严禁硬编码绑死主题，统一读取 `--t-*` 运行时令牌；10 套双极性主题只管服化道（色板/字体系/底纹/手感），**绝不与某几个原语绑定**。
4. **严禁抄袭对标作者品牌印记**：严禁复刻外部创作者水印、固定角标文案、标志性开场台词或整片分镜结构；对标色板仅作为 10 套主题中的若干可选项，**不强制设为全仓默认**。
5. **结构多样性与温和明暗呼吸护栏**：
   - 相邻镜头禁止复用同一个 `template`（QA `primitive_diversity` 告警）；
   - 任一原语在全片中的镜头占比 **≤ 30%**；
   - 明暗切换按大幕节奏自然服务叙事：**中长片 ≥ 75s 建议 ≥ 1 次、长片 ≥ 150s 建议 ≥ 2 次**；短片（`< 60s`）不强制频繁明暗翻转，若刻意追求全片统一暗调或亮调可设 `meta.single_polarity: true`。
6. **动态口径不写死总数**：任何文档、策划案、脚本提示中涉及原语数量，统一调用 `make_video.py catalog --count` 获取；按句意检索推荐候选统一调用 `make_video.py catalog --recommend "<文案>"`。

---

## 三、 动效物理参数与缓动宪法（Physics & Easing Constitution）

彻底告别匀速线性运动（`linear` 仅允许用于无尽视差背景漂移与匀速滚动条）。

### 3.1 四大核心物理曲线

| 动效意图 | 推荐物理模型 / 曲线 | 标准时长 | 关键指标与视觉特征 |
| :--- | :--- | :-: | :--- |
| **数值滚动 / 进度冲刺** | `easeOutQuart`: `1 - (1 - u)^4` | `700–1100 ms` | 前 30% 时间冲过 75% 数值，尾段优雅滑停，赋予数据权威感 |
| **文字盖章 / 卡片弹出 / 角标点亮** | 轻阻尼弹簧 `spring(stiffness: 240–280, damping: 14–18, mass: 0.8)` | 主体 `100–133 ms`<br>余震 `~150 ms` | 产生 **`5%–8%`** 极克制微过冲（如盖章下落 `Δy: -180px → +12px → 0px`，`scale: 1.28 → 1.00`） |
| **3D 翻牌 / 空间镜头平移 / 双卡形变** | 对称柔顺 S 曲线 `cubic-bezier(0.45, 0.05, 0.55, 0.95)` | `350–750 ms` | 过 `90°` 换面点角速度最高（~`570°/s`），起止平缓无机械撞墙 |
| **径向换肤擦除 / 幕布抽离** | `cubic-bezier(0.4, 0, 0.2, 1)` | `350–450 ms` | 从点击原点 `(cx, cy)` 流畅扩至 `150%` 覆盖全屏 |

### 3.2 Python / JS 冻结共享缓动表（`box_keys` 与 `mediaBox()` 像素级同步）

| 名称 | 数学公式（`u ∈ [0, 1]`） | 用途 |
| :--- | :--- | :--- |
| `linear` | `u` | 背景视差漂移、时间轴匀速滚动 |
| `out_cubic` | `1 - (1 - u)^3` | 卡片滑入、轴测抽屉展开 |
| `inout_cubic` | `u < 0.5 ? 4u^3 : 1 - (-2u + 2)^3 / 2` | `box_keys` 画框变位让位、双卡焦点形变 |
| `out_quart` | `1 - (1 - u)^4` | 英雄数字滚停、进度条冲刺 |
| `out_back` | `1 + 2.70158(u - 1)^3 + 1.70158(u - 1)^2` | 破框角标点亮、胶囊弹出 |

### 3.3 非等距语素错峰规则（Phrase-Grouped Stagger）

- 禁止机械等间隔打字机！中文标题按**语素/词块**分组触发：
  - 常规相邻字元间隔 **`60–90 ms`**（30fps 下 2–3 帧）；
  - 核心高亮关键词前刻意预留 **`+60 ms`（总计 `120–150 ms`）语义气口**，制造 `哒哒 — 哒哒 — 哒哒` 的节奏呼吸；
  - 整句 4–8 字总落定耗时控制在 **`350–600 ms`**，紧密咬合口播重音音节。

---

## 四、 转场层级优先级与禁用清单

所有转场通过场景级通用字段 `scene.enter_transition` 统一声明，无需原语重复造轮子：

```json
"enter_transition": {
  "kind": "radial_wipe | curtain_up | shared_morph | camera_pan | fade",
  "origin": [0.82, 0.12],
  "dur_ms": 400,
  "from_scene": "auto"
}
```

| 优先级 | 转场方式 | 时长 | 最佳使用时机 |
| :-: | :--- | :-: | :--- |
| **P1（最高级）** | **共享元素变形**（`shared_morph` / `card_flip_reveal.zoom_handoff` / 媒体 `box_keys`） | `330–450 ms` | 翻牌后主卡放大接管全屏；居中画框缩移让位给右侧清单；章节条跨幕原地变色 |
| **P2** | **连续空间摄影机平移**（`camera_pan` / `timeline_graph_flow.camera`） | `500–800 ms` | 同一逻辑空间内的多节点演进、局部微距聚焦（Macro Zoom `1.8×–2.4×`） |
| **P3** | **极性幕布抽离（`curtain_up`） & 原点径向擦除（`radial_wipe`）** | `350–450 ms` | 大章节明暗翻转；多主题/多皮肤展示（配合 `scene.aesthetic_override`） |
| **P4（保底）** | **极简干净淡切**（`fade`） | `160–250 ms` | 普通语义句节拍切换 |

> **严格禁用清单**：无意义全屏震屏、刺眼高频全屏闪白、过度果冻弹跳、彩虹描边轰炸、低清图强拉全屏并用高斯模糊粗边凑数。

---

## 五、 扩展语法原语速查（`templates/motion_grammar.js`，与其余 57 套原语平等竞选）

> **零特权说明**：以下 7 套原语是全仓 **64 套**舞台原语的组成部分，在 `src/koubo/primitives.py` 中与旧版数据、对比、图解、3D 原语完全平等竞选，**绝非每片必用的常驻默认**。精确字段随时用 `make_video.py catalog --schema <id>` 查阅；所有绝对时间字段均遵守 **X1 时间锚点规则**（`^(at|t|.*_at|beats|clicks|steps|roll_start)$`），支持 `tts generate` 自动重映射。

| 原语 ID | 核心能力与适用场景（何时用） | 不该用（避坑） | 关键参数区间与变体 | 自动配对 SFX 配方（X5） |
| :--- | :--- | :--- | :--- | :--- |
| `kinetic_stamp_pop` | 0–3s 反常识钩子、核心金句砸屏、带前奏滚停数字与低明度活背景条 | 长段落说明（>14 字）；无重点的平淡过渡句 | `variant`: `stamp \| rise \| blur_focus \| mask_up`；`drop_px: 140–200`；`scale_from: 1.22–1.32`；`overshoot_px: 8–14`；`counter` 滚停 `700–1100ms` | `kinetic_char_pop_burst` + `counter_roll_ticks` |
| `card_stack_3d` | 技术架构分层、工作流管线拆解、多维要素并列展示（支持顶层磨砂透视下层） | 超过 5 层会遮挡；单层内塞大段正文 | `variant`: `isometric \| exploded_side`；`layers`: 2–5 层（支持 `media` 视频抽帧播放）；`tilt`: `rotateX 42–50°, rotateZ -18..-26°`；`z_gap_px: 60–84` | `card_3d_lift_stack` |
| `card_flip_reveal` | 痛点误解 → 真相实拍/活组件反转对比（真 3D `rotateY(0→180°)` + 破框角标 `×→✓` + 可选主卡放大接管） | 单纯平铺罗列无正反因果；超过 3 张同屏卡片 | `variant`: `pair \| single \| triple`；`flip_ms: 360–450`；`stagger_ms: 180–240`；`perspective: 1050–1250`；`badge_overhang: 0.30–0.40` | `card_flip_3d_compound`（第 2 张起自动 `-3dB` + `rate 1.05`） |
| `framed_media_callout` | **核心主力容器**：配合 `layer: "media_sandwich"` 与 `media_clips`（面积 `24%–46%`），实现“框内流畅实拍/图片 + 框内顶部自动居中胶囊 / 框外四级排版 / 同宽章节诊断条与配比条” | 严禁用于 `ambient_bg` 全屏氛围层；框外文案切忌超过 4 个视觉层级 | `variant`: `pills_inside \| outer_editorial \| monitor_split \| ratio_bar`；`clip_id` 实时绑定 `KouboStage.mediaBox(id, t)`；跨框标注坐标归一化 `[0..1]` | `framed_media_glide` + `micro_tick`（框内快切）+ `bubble_soft` |
| `parallax_wall_hero` | 开场体量冲击（海量案例/工具/作品斜向双向视差墙）+ 护字径向遮罩 + 盖章标题 + 可选标题左让 & 微倾 KPI 折线卡飞入 | 静态单一概念讲解；遮罩过薄导致白字发糊（暗场 `scrim.opacity` 不低于 `0.62`） | `variant`: `marquee \| grid_drift`；`angle_deg: -9..-13`；`rows: 3`；`row_speeds_px_s: [180, -150, 170]`；`kpi_card.tilt_deg: 1.0–1.5` | `hook_bg_drift_reveal` + `kinetic_char_pop_burst` |
| `timeline_graph_flow` | 历史里程碑推进、人物/资本关系节点树（单锚点→描边抽线→子节点绽放→挂标签）、资金流向贝塞尔弧、迂回 vs 直线路径对比 | 单屏塞入 >6 个无层级杂乱节点（超过 `max_visible` 必须开启 `camera.follow: true`） | `mode`: `rail \| atlas \| tree \| flow \| path_compare`；`edges[].draw_ms: 600–1200`；`max_visible: 4–6`；`ruler` 历史刻度尺 | `timeline_node_cascade`（进入深度解析时配合 BGM `breakdown`） |
| `asymmetric_focus_morph` | 双方案/双模型/双版本同屏动态对比，镜头焦点在左右卡片间丝滑伸缩切换（零硬切） | 单一对象展示；频繁抖动切换（每次聚焦停留建议 ≥ 3.5s） | `variant`: `duo \| trio`；`focus_w: 0.60–0.65`；`side_w: 0.24–0.28`；`side_opacity: 0.35–0.45`；`morph_ms: 650–850` | `framed_media_glide`（低增益） |

> **3D 引擎协同（`vibe.py` + `vibe/vibe_kit.js`）**：纯 BGM 卡点、60fps AR 景深夹心或强 3D 空间段落可调用 `VibeKit.applyTheme(id, polarity)`、`createFlipCardMesh`、`createKineticText`、`createFramedMediaCard`（经 `framecache` 锁帧播放视频）、`createNodeGraph`，与口播引擎共享同一套主题令牌真源。

---

## 六、 六大跨品类参考配方库（Genre Reference Recipes）

> **使用规则**：以下 6 条配方是经过爆款验证的基准组合。规划任意新视频时，请选一条最贴近题材的作为起点，并**至少修改其中 2 条轴**（见“推荐偏离旋钮”），严禁照单全抄。

| 配方 ID | 适用题材 | 轴① 基准主题与明暗 | 轴② 基准画框 | 轴③ 基准排版 | 轴④ 常用原语与转场 | 轴⑤ 声音档位与 BGM | 推荐偏离旋钮（任选 ≥2 轴） | 反例避坑 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `explainer_bipolar` | 商业拆解、AI 方法论、效率算账 | `saas_violet` 或 `wallstreet_gold`；每 25–40s 明暗翻转（暗→亮→暗→亮） | `framed_center`(34%) + `framed_left`(28%) + `monitor` 框 | `stamp` 盖章 + 超窄体大数字 | `kinetic_stamp_pop`、`card_flip_reveal`、`card_stack_3d`、`framed_media_callout`；转场 `shared_morph` + `curtain_up` | `viral_explainer` (-11.5 LUFS)；110 BPM Funk/Groove；气口抬 `+3.6–6dB` | ① 换 `editorial_mono` 或 `gallery_white`；② 改 `mat` 画廊框；④ 转场改 `radial_wipe`；⑤ 换 `editorial_cinema` 留更多呼吸 | 避免从头黑到尾；避免每张快切图都放 Whoosh |
| `science_archive` | 深度原理科普、历史沿革、文化考据 | `archival_paper`；上半暖纸 `light` ↔ 下半炭棕 `dark`（约 60–90s 翻篇）；`editorial` 手感 | `editorial_float` + `polaroid` 肖像插卡 + 居中展陈卡 | 衬线体标题 + `rise` / 焦外转锐 | `timeline_graph_flow`（`atlas/tree`）、`framed_media_callout`；转场 `camera_pan` | `editorial_cinema` (-13.5 LUFS)；声场宽度弧（近场单声道钢琴→宽立体声弦乐→独奏钢琴）；SFX 6–12 簇/分 | ① 换 `warm_studio` 或 `cinema_atelier`；② 加 `device_phone` 呈现当下实操；③ 改无衬线现代科普风；④ 混入 `asymmetric_focus_morph` | 严禁把历史黑白肖像铺满 1080p 全屏；严禁机械每切镜配 Whoosh |
| `news_swiss` | 科技周报、多条 AI 热点速览 | `gallery_white` 主亮白（间隔穿插暗场实拍/暗底手机墙）；`snappy` 手感 | `framed_left`(28–37%) + `device_phone` 竖屏陈列 + 左下来源角标 | 瑞士无衬线 + 等宽标签 + `mask_up` | `parallax_wall_hero`、`asymmetric_focus_morph`、`framed_media_callout`；转场 `shared_morph` + 章节快切 | `viral_explainer` (-11.5 LUFS)；112 BPM 资讯律动；条目间 0.5s 真空停顿 + `news_pause_stinger`（`+6–10dB`） | ① 换 `porcelain_jade` 或 `editorial_mono`；② 改 `editorial_float` 错落排布；④ 转场改 `camera_pan`；⑤ 中段加 3 秒 Showreel 纯音乐展示窗 | 严禁白底 PPT 连续刷超过 40s 不切暗场；严禁竖屏录屏用左右高斯糊边 |
| `showcase_spatial` | 3D 动效秀、硬核架构、极客炫技 | `cyber_prism` 或 `midnight_blueprint`；`fine_grid` / `deep_glow_grid`；`snappy` | `glass` 磨砂浮框 + 居中点阵衬底小图（30%） | `blur_focus` 焦外转锐 + 等宽遥测读数 | `card_stack_3d`、`parallax_wall_hero`、`timeline_graph_flow` + `vibe.py` 3D 段落；转场 `camera_pan` | `music_showcase` (-13.0 LUFS) 或 `editorial_cinema`；120–129 BPM 节拍锁格；展示段音乐全开 `+10–14dB` | ① 换 `gallery_white` 明亮展厅风；② 混入 `polaroid` 实体对比；③ 改 `stamp` 强重音；⑤ 讲原理段压低 BGM 至 `-20dB` | 严禁在技术讲解时让 BGM 盖过人声；严禁暗底滥用 4 种以上高饱和霓虹色 |
| `product_launch` | 开源工具发布、App/SaaS 产品演示 | `porcelain_jade`（配 `warm_studio` / `cyber_prism` 局部 `aesthetic_override`）；`playful` | `monitor` / `browser` 悬浮软窗（面积 29%–46%）+ 局部微距聚焦 | 圆润现代无衬线 + 状态胶囊 | `framed_media_callout`（`outer_editorial`）、`timeline_graph_flow`（`flow`）；转场 `radial_wipe` | `music_showcase` (-13.0 LUFS) 或 `viral_explainer`；120 BPM Nu-Disco / 律动电子 + 轻脆微交互 Foley | ① 换 `saas_violet` 或 `warm_studio` 主基调；② 加 `card_flip_reveal` 展示前后对比；④ 转场改 `shared_morph`；⑤ 配真人解说走 `viral_explainer` | 严禁直接塞粗糙全屏 OBS 桌面录屏；严禁在 5 秒内不给出核心价值钩子 |
| `story_cinema` | 造物纪录、人物专访、深度观点长片 | `cinema_atelier`；`film_grain` 微颗粒；`cinematic` 手感；零顶栏无框字幕 | `ambient_bg` 柔焦实拍底 + `framed_center` `mat` 宽留白画框 | 衬线大字 + 宽字距英文副标 + `rise` | `kinetic_stamp_pop`（`rise`）、`framed_media_callout`、`timeline_graph_flow`；转场 `fade` + `curtain_up` | `editorial_cinema` (-13.5 LUFS)；极简氛围/器乐配乐；重语义 Foley、普通切镜留白 | ① 换 `archival_paper`；② 改 `split_right` 杂志分栏；③ 混入窄体数字强化数据转折；④ 加一次 `card_flip_reveal` 制造认知反转 | 严禁高频卡通气泡音破坏电影沉浸感；严禁花哨边框遮挡实拍氛围 |

---

## 七、 动效 ↔ 音效 12 项配对配方与克制红线（对齐 Contract X5 & `audio.RECIPES`）

> 所有音效均按声学峰值 `peak_time_sec` 反向预滚并提前 **`lead_ms = -5..-47 ms`** 落位（声音先于画面 0.2–1.5 帧拉动切换），彻底根治滞后拖拍。仓内现已落盘 **39 槽实录 Foley**（含修复后的宽频立体声 `whoosh_cut`、真反向吸气 `swoosh_reverse` 与新增 `micro_pop_soft` / `card_snap_crisp` / `air_slide_soft`）及 **8 首真实多段编曲 CC-BY BGM**（`assets/audio/custom/bgm_*.wav`）。完整声学参数与检索命令见 [`skills/sound/SKILL.md`](../skills/sound/SKILL.md)。

| # | 配方 ID（`audio.RECIPES` 共 12 项） | 对应动效原型 | 时间对齐与结构 | 口播期相对人声增益 | 克制要点 |
| :-: | :--- | :--- | :--- | :-: | :--- |
| 1 | `kinetic_char_pop_burst` | 逐字/短语盖章弹出 | `steps[]` 步距 `90–180ms`（上限 6 声），`align:"peak"`、`lead_ms:-15`，升调 `+3%/步` + 左右交替微声像 `±0.18` | `-15 dB` | 绝不用刺耳卡通“啵啵啵”；微爆发组自动豁免 `min_gap` |
| 2 | `card_flip_3d_compound` | 3D 双面翻牌（字→图） | 三段复合：`air_slide_soft (-110ms)` + `card_snap_crisp (-15ms)` + `soft_thud (+15ms)`；第 2 张起自动 `-3dB`、`rate 1.05`、`pan +0.22` | `-12` ~ `-14 dB` | 三段分别落在侧翼/高频/低频，完美错开人声 `500–3000Hz` |
| 3 | `card_3d_lift_stack` | 3D 轴测叠层展开 | `swoosh_reverse`（峰值在 `74%` 处）提前 `-180ms` 托举 + 胶囊轻点（最多 4 枚） | `-12` ~ `-16 dB` | 若后接明暗硬切，前置 `0.45–0.6s` 气口抬升 BGM |
| 4 | `framed_media_glide` | 克制画框图/流动视频入场 | 单框入场 `air_slide_soft (-70ms)`（宽频柔风侧滑） | `-13 dB` | 仅在画框入场/变位触发，避免重复铺噪 |
| 5 | `timeline_node_cascade` | 时间线/图谱级联 | 展开 `air_slide_soft` + `soft_thud`；节点微答（上限 5 声，升调 `1.00→1.12`）+ 末位定格微响 | `-16` / 定格 `-11 dB` | 进入复杂图谱解析期时，BGM 主动切 `breakdown` 做减法 |
| 6 | `hook_bg_drift_reveal` | 0–3s 流动背景墙 + 英雄大数 | `0ms` 零前导空白推入轻柔立体声 Swell（`bgm_fade_in_sec: 0.15`）+ 英雄数字 `-20ms` 温厚低频 | `-10` ~ `-12 dB` | 绝不用炸耳低音炮，靠紧凑人声与律动立住黄金 3 秒 |
| 7 | `section_riser_hit` | 大章节宏大转场 | `riser_hit` 按实测 `peak_time_sec`（`0.919s`）预滚对齐至 `t_cut - 15ms`（提前 `0.934s` 起播） | 气口 `-9 dB` / 话中 `-13 dB` | 严禁两条长尾音叠加 |
| 8 | `news_pause_stinger` | 资讯/分步换章停顿顶起 | 句间留 `0.45–0.75s` 真空停顿自动顶起 BGM `+6–9.5dB` + `t_next - 35ms` 清脆滑音 | 气口 `-9 dB` | 切歌点自动吸附章节边界或 `≥ 0.35s` 气口，告别机械 `0.58×时长` 切分 |
| 9 | `semantic_foley_accent` | 语义具象 / 喜剧反转 Foley | 仅在物理隐喻/反差笑点（投骰子、快门、划除、盖章、翻纸）触发 1 声实录原声 | 气口 `-7..-9 dB` / 话中 `-12 dB` | 其余普通切镜主动留白，避免“为配音而配音” |
| 10 | `counter_roll_ticks` | 大数字滚停（辅助配方） | `steps[]` 极轻木/表针微答 + 末位定格锁音 | `-15` ~ `-16 dB` | 紧随 `kinetic_stamp_pop.counter` 自动推导 |
| 11 | `micro_tick` | 框内高频换图（`<1s/张`，辅助配方） | 单声耳语级极短微点按（`t_cut - 10ms`） | `-16 dB` | **框内快切严禁连发 Whoosh**，强制降级至此配方 |
| 12 | `bubble_soft` | 框外批注/语录气泡弹出（辅助配方） | 极轻柔气泡弹出，不抢戏 | `-17 dB` | 紧随其后的口语模仿/金句人声段必须完全留白 |

**防吵闹 5 条硬护栏**：① 频谱三通道错峰（低频 `<220Hz` / 上高频 `3.2–7.5kHz` / 宽立体声侧翼），避开单声道人声核心带；② 密度上限（`editorial` 6–12 簇/分、`explainer` 14–22 簇/分、纯音乐 showcase 35–80 次/分且锁节拍）；③ 任意 `100ms` 窗口并发 `≤ 2`（复合配方内除外），严禁双长尾音叠糊；④ 金句/模仿对白区间设 `scene.sfx_silence: true` 静音全部装饰音；⑤ 严防静默回退 `v3` 合成 BGM（QA `bgm_real_asset` 拦截）。
