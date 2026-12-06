# Auto-AiVidio 代码库、Skill 与能力缺口深度审计报告

> **审计日期**：2026-12-06  
> **审计范围**：`d:\codex-all\auto-AiViedio` 全仓代码（`make_video.py`、`vibe.py`、`src/koubo/*`、`vibe/*`、`templates/koubo_3d.js`、`templates/stage.html` 精确切片）、技能与规范文档（`AGENTS.md`、`skills/auto-aividio/SKILL.md`、`docs/aesthetic-bible.md`、`docs/director-playbook.md`、`vibe/README.md`）、自动化测试套件及本机 `.env`/运行环境基线。  
> **核心结论**：当前双引擎具备较强的工程底座（30/30 单元测试全过、NVENC 硬件加速、豆包 Seed Audio 1.5 已配置、36/36 实录 Foley、57 套内置舞台原语 + WebGL 3D），但在**媒体分辨率自适应构图与防盲目全屏放大（用户头号痛点）**、**合成栈 Z-Layer（无法在实拍图/视频前景叠加动态排版）**、**高阶动效原子能力（逐字弹入、正反图文 3D 翻牌、可缩放知识图谱/时间线、视频内嵌UI框+外置文字）**、**设计系统 Token 一致性（43 处硬编码霓虹色绕过 `--aes-*`）**以及 **BGM 真实曲库落地与文档/Schema 同步** 上存在明确结构性缺口。

---

## 一、 Skill、规范与文档审计：哪里“过死（模板锁死）” vs 哪里“过虚（动效与构图缺标准）”

### 1.1 过度僵化 / 模板锁死的问题（Overly Rigid & Template-Locked）

| 问题领域 | 证据路径与行号 | 具体表现与负面影响 |
| :--- | :--- | :--- |
| **单一“白紫 SaaS”审美倾斜** | `AGENTS.md:17`、`docs/aesthetic-bible.md:3,47,51`、`src/koubo/matcher.py:26-32`、`src/koubo/scaffold.py:26-67` | 全仓默认锁定 `saas_violet`；`matcher.py` 将 6 套 `saas_*` 置顶为“最高审美优先级”；`stage.html:2966-2986` 中 `saas_violet` 与 `editorial_mono` **共用完全相同的 CSS 变量块**（两者并无真正区分）。缺乏暖纸编辑部（Editorial Print）、高对比黑白杂志、科技新闻红黑、柔和播客浅暖色等跨品类母版。 |
| **Scaffold 机械化套壳编排** | `src/koubo/scaffold.py:26-67,229-258,373-409,424-460,469-475` | `_AESTHETIC_PALETTES` 将每个母版锁死在固定 6 套模板池内；首镜强制 `floating_wing_badges`、尾镜强制 `saas_receipt_verdict`；深浅色温按 `idx % 3 == 2` 机械轮换；人像机位按 `idx % 3 == 2` / `idx % 2 == 1` 固定切分。容易产出“一看就是同一套模板”的 AI 同质化观感。 |
| **QA 指标偏向“配比形式主义”而非画面美感** | `src/koubo/qa.py:447-473,630-686` | `qa.py` 强制校验纯代码占比（长片 ≤55%、短片 ≤60%）与真视频 B-roll 占比，却**完全不检测图片低清放大、裁切失真、构图留白率或排版层次**。结果：把 800px 模糊网图全屏拉伸铺满能拿 100 分，而精致的编辑风信息动效+克制小框配图反而可能因“纯代码占比偏高”或“模板数超限”被拦截。 |
| **双引擎完全割裂，缺少协同路由** | `skills/auto-aividio/SKILL.md:42-44`、`vibe/README.md:7-8` | `SKILL.md` 将工作流二分为 `make_video.py`（JSON 填表）与 `vibe.py`（纯手写 `film.js`）。当口播视频同时需要“高定剪映多轨/字幕/B-roll 管理”和“对标级自由动效（逐字弹入、3D翻牌、动态图谱、视频画框）”时，缺少中间层组件化组合语法。 |
| **文档与代码事实多处漂移（Doc Drift）** | `AGENTS.md:20,25`、`make_video.py:1119,1134,1137`、`src/koubo/schema.py:1`、`src/koubo/matcher.py:1,24,307`、`docs/director-playbook.md:3,34`、`docs/aesthetic-bible.md:62`、`templates/stage.html:7683,7710,8058` | ① 多处仍写“51 套原语”，实际 `RENDERERS` 与 `STAGE_EFFECT_CATALOG` 已扩充至 **57 套**（含 6 套 WebGL 3D）；`stage.html` 部分默认文案甚至仍残留“42套”；<br>② `director-playbook.md:3,34` 仍写“四大审美母版”“17 类微音效”，实际为 5 大母版、36 类音效；<br>③ `aesthetic-bible.md:62` 宣称“已内置 5 套经 `-16 LUFS` 校准的真实曲目”，但本机 `assets/audio/custom/` 实际为 **0 首真实 BGM**（见第四节）。 |

### 1.2 严重欠规范 / 缺失指导的领域（Under-Specified Craft）

1. **媒体画框比例与分辨率自律（完全空白）**：
   - `AGENTS.md`、`SKILL.md`、`aesthetic-bible.md`、`director-playbook.md` 对“配图/B-roll 应占画布多大面积”“低分辨率素材如何降级展示”“竖图进 16:9 横屏如何避免腰斩裁切”**无任何量化规范**。
   - `director-playbook.md:19` 仅提到“网页证据用 `overlay` 宽 40%–55%”，但对普通图片/摄影图默认鼓励 `full`（全屏）或 `right_panel`（占据右侧 62% 面积）。
2. **微动效物理与节奏语法（过于笼统）**：
   - `aesthetic-bible.md:30-32` 仅用一句话概括“前快后缓长尾减速，过冲 ≤ 3%”，缺少：
     - **字级/词级错峰节奏**（如 5 字逐个弹出：每字 stagger `60–90ms`、spring 弹性微过冲 `1.08–1.15`、轻微 Y 轴上弹 + 旋转归正）；
     - **卡片入场与翻转物理**（`perspective` 景深、背面内容切换的 `90°` 换面时机、翻面瞬间的镜面扫光与阴影缩放）；
     - **离场动效**（`templates/stage.html` 中绝大部分原语离场仅有简单线性 `opacity` 淡出，无收束/推走/遮罩擦除）；
     - **镜头级信息密度切换**（0–3s Hook 视觉破冰结构、每 8–12s 切换视觉句式，而非机械换模板）。
3. **跨层视觉叙事语法（背景-媒体-前景文字三明治）**：
   - 现有文档默认“有 B-roll 就不叠舞台文字，或只能把图塞进某套固定模板里”，缺乏**“丰富画布底纹（纸纹/细网格/柔焦光晕）+ 克制中尺寸画框（占画布 32%–58%）+ 环绕/压边动态文字（大字标题、角标、箭头批注、高亮词）”**的通用组合规范。

---

## 二、 用户头号痛点根因追踪：为何配图/B-roll 会“铺满全屏且低清发虚”？

通过对 `stock.py` → `scaffold.py` → `media.py` → `compose.py` → `stage.html` → `qa.py` 全链路逐行排查，**“低清图片占满全屏发虚”并非单一 Bug，而是 7 个环节叠加造成的系统性根因**：

### 2.1 全链路代码级根因剖析

```text
[1. stock.py 宽松入库] ──► [2. scaffold.py 不读图片尺寸] ──► [3. scaffold.py 硬编码超大 box 且仅 own 加框]
         │                                                                   │
         ▼                                                                   ▼
[7. qa.py 零分辨率/放大门禁] ◄── [6. compose.py Z 轴压死文字] ◄── [4. media.py 忽略源尺寸强制 cover 放大]
                                                                             │
                                                                             ▼
                                                          [5. stage.html 内嵌图全员 object-fit:cover]
```

1. **环节 1 — 无 Key 素材源放行中低分辨率图片（`src/koubo/stock.py`）**
   - 常量 `_MIN_WIDTH = 1280`（`stock.py:30`）实际**仅用于 Pexels 视频筛选**（`stock.py:151-155,467`）。
   - 当前环境 `PEXELS_API_KEY` 与 `PIXABAY_API_KEY` 均为空，实际走免 Key 源：
     - **Openverse**（`stock.py:293-295`）：`if w and w < 800: continue` — 允许 `800px` 宽度，且**当 API 返回 `width=0/None` 时直接放行任意小图**；
     - **Wikimedia 图片**（`stock.py:348`）：`if w < 800 or h < 450: continue` — 放行 `800×450` 小图；
     - **Wikimedia/Archive 视频**（`stock.py:406,759`）：放行 `640px` 标清视频。

2. **环节 2 — `scaffold.py` 发现素材时根本不探测图片分辨率（`src/koubo/scaffold.py:125-134`）**
   - `_discover_project_media` 仅在 `if is_vid:` 分支调用 `probe_video(fp)` 获取 `w, h`，**所有图片（`photo` / `receipt`）的 `width` 与 `height` 永远保持 `0, 0`**。后续分配布局时对图片原始分辨率与横竖比完全“失明”。

3. **环节 3 — `scaffold.py` 硬编码超大画框、非自有素材剥夺窗口框架、且隐藏配套舞台文案（`src/koubo/scaffold.py:424-460`）**
   - **硬编码巨幅 `box`**（`scaffold.py:428-429`）：
     ```python
     clip_layout = "right_panel" if p_mode == "panel" else "full"
     clip_box = [452, 200, 1412, 712] if clip_layout == "right_panel" else [160, 150, 1600, 760]
     ```
     无论源图是 `600×800` 竖图还是 `800×500` 低清网图，横屏下都被强塞进 **`1600×760`（占屏宽 83.3%，宽高比 2.11:1）** 或 **`1412×712`（占屏宽 73.5%，宽高比 1.98:1）**！
   - **仅 `source == "own"` 才套框架与圆角**（`scaffold.py:448-453`）：所有 `stock`、`broll`、`receipt` 素材均被赋予 `frame: "none"`；若落入 `layout: "full"`，则连圆角与阴影也归零（`media.py:280,791`），裸图直接贴在画面上。
   - **有媒体就跳过舞台文字层**（`scaffold.py:459-460`）：
     ```python
     if clip_added and (is_portrait or p_mode in ("hidden", "panel")):
         continue
     ```
     导致画面上除了一张巨大裸图（和可选左侧人像）外，**完全没有画布标题、语义标签或动态排版文字**。
   - **附带 Schema 键名 Bug**（`scaffold.py:447` vs `media.py:265-266`）：`scaffold.py` 写入 `{"zoom_rate": 0.015, "pan": "center"}`，但 `media.py` 读取的是 `rate_per_sec` 与 `focus`，导致 `scaffold` 生成的 `ken_burns` 参数实际被静默忽略。

4. **环节 4 — `media.py` 布局求解器无视源分辨率，默认 `full` + `cover` 暴力裁切与 LANCZOS 放大（`src/koubo/media.py`）**
   - **仅有 4 种布局**（`media.py:39`）：`{"full", "overlay", "right_panel", "bg_dim"}`，默认回退 `"full"`（`media.py:240-242`）。**缺少克制居中画框（`framed_card` / `editorial_mat` / `split_media`）**。
   - **`_resolve_clip_box` 完全不接收 `src_width`/`src_height`**（`media.py:101-187`）：
     - `full`（`:124-126`）：直接输出 `(0, topbar_h, 1920, 1008)` 或 `(0, 0, 1920, 1080)`；
     - `right_panel`（`:140-146`）：横屏固定输出 `1408×842`（62% 画面面积），**甚至不参考 `src_ar`**；
     - `overlay`（`:165-187`）：横屏宽占 `34%–56%`（`653–1075px`），虽估算了 `src_ar`，仍不检查 `src_width`，一张 `400×300` 小图照样被拉大到 `883×662`（2.2× 糊化）。
   - **默认 `fit="cover"` + Ken Burns 二次放大**（`media.py:328,420-433`）：
     - `render_photo_subpixel` 先按目标框做 `cover` 裁切（若 3:4 竖图塞进 16:9 或 2.11:1 框，**先裁掉 55%–64% 的垂直像素**），再叠乘 `zoom = 1.0 + rate * elapsed_sec`，最后 `pil_img.resize((target_w, target_h), Image.Resampling.LANCZOS)` 强行放大。一张 `800×600` 的普通配图在 `1920×1008` `full` 模式下被放大 **2.4×–2.6×**；一张 `600×800` 竖图被放大 **3.2×–3.5×**，画面必然发糊发虚。
   - **现有框体与动效极贫乏**（`media.py:293-295,699-710,791-815`）：
     - `frame` 仅支持 `none` / `saas_window` / `saas_window_dark` 3 种（无杂志画框、玻璃浮卡、拍立得白瓷框、浏览器地址栏、手机/平板设备壳）；
     - 入场仅做线性透明度 `smoothstep` 淡入淡出（`_clip_envelope_alpha`），**无位移/缩放弹簧入场**；
     - `layout == "full"` 时跳过圆角遮罩、2px 玻璃细边和双层悬浮阴影（`:791,806,814`）。

5. **环节 5 — `stage.html` 内嵌图原语全员硬写 `object-fit: cover`（`templates/stage.html`）**
   - `magazine_editorial_split`（`:8159`）：`width:100%;height:100%;object-fit:cover` 塞入 `~779×730` 半屏；
   - `editorial_stat_sheet`（`:8238`）与 `saas_window_stage`（`:9006`）：`width:100%;height:410px/430px;object-fit:cover`；
   - `orbit_3d_ring`（`:1832`）、`scroll_converge`（`:1952`）、`masonry_media_collage`（`:2961`）、`saas_sidebar_showcase`（`:4604,5037`）：一律 `object-fit: cover`，均无 `naturalWidth` 质量检测，也无按原图尺寸自适应缩放。

6. **环节 6 — `compose.py` 合成栈 Z 轴结构性限制，阻断“克制画框 + 前景/环绕动态文字”（`src/koubo/compose.py:916-925,1003-1036`）**
   - 当前合成顺序（常规模式 `compose.py:1016-1035`）：
     1. `bg_dim`（`under_stage`，仅限 `layout == "bg_dim"` 强制全屏模糊暗化，`:916`）
     2. `gfx_frame`（HTML 舞台层）
     3. `media_clips[z_layer="over_stage"]`（`right_panel` — **盖在舞台文字之上**）
     4. `person`（真人出镜层）
     5. `media_clips[z_layer="over_person"]`（`full` / `overlay` — **盖在人像与舞台文字之上**）
     6. `subtitles`（底部字幕）
   - 即使场景设 `layer: "over_person"`（`compose.py:1003-1014`），`gfx_frame`（`:1009`）仍先于 `over_person` 媒体轨（`:1012`）绘制！
   - **实证案例**：项目 `projects/abt_test01/storyboard.json:177-258` 与 `projects/abt_test01/custom_stage.js:6-118` 中，作者为了实现“居中高定窗口视频 + 外部标题文字”，不得不手工推算像素坐标 `box: [376, 148, 1168, 776]` 并手写插件 `saas_demo_backdrop` 把标题硬挤到顶部 `16px` 缝隙中，**仍无法让任何动态文字叠加在视频/图片画框的边缘或角部之上**。

7. **环节 7 — `qa.py` 对低清放大与裁切失真完全零校验（`src/koubo/qa.py`）**
   - 全文仅 `:956` 检查成片 `final.mp4` 分辨率，**完全不读取 `norm_clips` 中已探测好的 `src_width` / `src_height`**，既不计算放大倍率 `scale_factor`，也不检查宽高比裁切损失率。

### 2.2 建议新增的“分辨率感知自适应画框呈现层”架构设计

1. **分辨率感知自适应布局求解器（`media.py`）**：
   - 将 `src_width`、`src_height`、有效裁切后像素 `(eff_w, eff_h)` 传入 `_resolve_clip_box`；
   - 定义**硬放大红线** `MAX_UPSCALE_CRISP = 1.35`（`bg_dim` 柔焦背景除外）：
     - 若目标框导致 `max(tw/eff_w, th/eff_h) > 1.35`，自动将布局从 `full` 降级为 `framed_card` / `editorial_mat`（将画框尺寸钳位在 `min(canvas_max, eff_w * 1.35)`，典型占屏宽 `38%–60%`，四周留出高级材质画布与动态文字空间）；
     - 若源图极小（`< 640px`），强制切入**双层画廊卡模式**（底层柔和模糊自衬托 + 中心 1:1 锐利原图 + 外框与阴影），或直接由 QA 阻断换图；
     - 若源图与目标框宽高比差异 `max(src_ar/box_ar, box_ar/src_ar) > 1.45`（例如竖图进横屏），自动切换 `fit="contain_matte"`（自取主色/毛玻璃衬底）或收缩画框匹配原图纵横比，杜绝暴力腰斩。
2. **新增画框布局与材质原语（`media.py`）**：
   - 扩展 `VALID_LAYOUTS`：新增 `framed_center`（居中克制画框 42%–58% 宽）、`framed_left` / `framed_right`（黄金分割 48%/52% 配文分栏）、`editorial_float`（带轻微倾斜/投影的画报卡）；
   - 扩展 `frame` 样式：新增 `editorial_mat`（画廊白/炭黑留白卡纸边）、`glass_bezel`（磨砂玻璃窄边框 + 高光细边）、`browser_clean`（极简地址栏浏览器壳）、`device_phone` / `device_laptop`（立体设备壳）；
   - 为 `media_clips` 增加入场/离场物理曲线参数（`enter_anim: "spring_up" | "scale_pop" | "clip_reveal" | "fade"`），告别单调淡入淡出。
3. **升级 `compose.py` 合成栈支持“前景排版层（`fg_overlay`）”**：
   - 演进合成顺序为：  
     `[0. bg_dim / 舞台背景画布]` → `[1. stage_bg]` → `[2. media_clips (stage_media / framed)]` → `[3. person]` → `[4. media_clips (over_person)]` → **`[5. stage_fg（前景动态排版文字/高亮角标/箭头批注，透明 PNG 通道）]`** → `[6. subtitles]`。
   - 这样无论 `media_clips` 是静图还是 30/60fps 流动实拍视频，动态文字都可以自由排布在画框外侧、跨框压边、或叠加在画框之上。
4. **新增 QA 门禁项（`qa.py`）**：
   - 新增 `media_upscale_guard`：非 `bg_dim` 片段若有效像素放大倍率 `> 1.45×` 触发 `warn`，`> 1.85×` 触发 `fail`；
   - 新增 `media_crop_loss_guard`：`cover` 模式裁掉原图面积 `> 45%` 时触发 `warn` 并提示改用自适应画框。

---

## 三、 57 套内置原语（文档称 51 套）与 `VibeKit` 能力盘点及缺口矩阵

### 3.1 当前资产全景统计

1. **`templates/stage.html` + `templates/koubo_3d.js` 共 57 套内置舞台原语**（`src/koubo/matcher.py:25-91`、`templates/stage.html:9041-9099`）：
   - **SaaS 高定类 (`saas_premium`, 6 套)**：`saas_hero_metric`、`saas_compare_flow`、`saas_receipt_verdict`、`saas_sidebar_showcase`、`saas_curve_flow`、`saas_window_stage`
   - **人物/转场/排版 (`presenter`/`transition`/`typography`, 5 套)**：`person_callout`、`floating_wing_badges`、`chapter_bumper`、`kinetic_hero`、`kinetic_typo_stomp`
   - **2.5D/CSS 空间与视觉 (`spatial_3d`, 10 套)**：`orbit_3d_ring`、`scroll_converge`、`stage_wall_3d`、`particle_converge`、`deck_shuffle_3d`、`beam_hub_matrix`、`paper_balance_scale`、`sticker_relay_handoff`、`masonry_media_collage`、`spotlight_x_ray`
   - **拟真 UI 模拟 (`ui_sim`, 8 套)**：`browser_agent`、`social_feed_sim`、`radar_to_sheet`、`console_hud_telemetry`、`terminal_code_matrix`、`highlighter_doc_extract`、`phone_mockup_reels`、`danmaku_barrage_storm`
   - **破立/对比/警报 (`contrast`, 6 套)**：`myth_buster`、`speed_race`、`before_after_wipe`、`glitch_cyber_alert`、`stamp_verdict_seal`、`compare`
   - **数据可视化 (`data_viz`, 8 套)**：`counter_equation`、`funnel_conversion`、`radar_pentagon_chart`、`bar_race_leaderboard`、`timeline_evolution`、`mindmap_burst`、`pipeline`、`metrics`
   - **编辑排版 (`editorial`, 8 套)**：`editorial_stat_sheet`、`cinema_stage_chart`、`atelier_title_plate`、`magazine_editorial_split`、`split_showcase`、`bullets`、`quote`、`title_card`
   - **真 WebGL 3D & Shader (`webgl_3d`, 6 套，位于 `templates/koubo_3d.js`)**：`ar_spatial_orbit_3d`（`:501`）、`vision_curved_terminal_3d`（`:868`）、`shader_tyndall_reveal`（`:1265`）、`bento_glass_stack_3d`（`:1373`）、`prism_metric_monolith_3d`（`:1564`）、`spatial_carousel_deck_3d`（`:1695`）

2. **`vibe/vibe_kit.js` 现有积木清单（967 行，共 4 类 API）**：
   - **数学与物理**（`:21-130`）：`spring()` 解析阻尼弹簧、`staggerSpring()`、`samplePath()` Catmull-Rom 样条、常用缓动函数；
   - **程序化卡片贴图**（`:157-362`）：`createLiquidCardTexture()`（5 种皮肤：`chrome`、`iridescent`、`prism_cyan`、`alabaster_ui`、`obsidian_ui`）；
   - **3D Mesh 工厂**（`:434-754`）：`createGlassCardMesh()`（SDF 圆角玻璃面）、`createPhotoCardMesh()`（白瓷边照片卡 + 11-tap 速度拖影模糊）、`createAnimePuppet()`（2D 角色口型+眨眼）、`createPrismBarMesh()`（3D 挤出棱柱）；
   - **渲染与深度分层**（`:759-928`）：`createStudio3D()`（4-tap GPU 快门累加 + `depthLayer: "auto"|"back"|"front"` + `screenToWorld()`）。

### 3.2 面向 7 大对标核心动效/设计能力的缺口映射矩阵

| # | 目标能力（对标用户核心诉求） | 现有最接近资产 & 代码位置 | 覆盖度 | 精确缺失与缺陷诊断 | 推荐补齐形态 |
| :-: | :--- | :--- | :-: | :--- | :--- |
| **1** | **逐字错峰弹出动态排版**（如 5 字弹簧逐个 pop-in） | `stage.html:7456` `kinetic_typo_stomp`；`:5441` `kinetic_hero`；`vibe_kit.js:93` `staggerSpring` | **缺失** | ① `kinetic_typo_stomp` 仅支持**整行砸屏**（`lines.slice(0,4)`，scale `1.85→1.0` 砸落），无字符拆分、无错峰弹簧上弹、且硬编码 `#22D3EE/#34D399` 霓虹渐变；<br>② `kinetic_hero` 整段标题静态缩放无逐字动效；<br>③ `vibe_kit.js` 完全无文字排版/逐字动画构建器。 | 新增 `kinetic_char_pop`（可配置 `stagger_ms`、弹簧过冲、单字高亮/底色、方向 `up/scale/flip`、支持叠在画面上）+ `VibeKit.createKineticText()`。 |
| **2** | **卡片聚焦动效 + 3D/2.5D 双面翻牌（正面文字 → 背面图片）** | `stage.html:7082` `deck_shuffle_3d`；`koubo_3d.js:1695` `spatial_carousel_deck_3d`；`vibe_kit.js:434,545` | **缺失** | ① `deck_shuffle_3d`（`:7101-7117`）背面写死了静态 `"AI / CARD 01"` 徽章，正面纯文字，**不支持 `image` 字段**，方向是“扑克背→文字”而非“**文字卡→翻转揭示实图**”；<br>② `spatial_carousel_deck_3d` 与 `orbit_3d_ring` 均无 180° 翻转；<br>③ `vibe_kit.js` 的 `createGlassCardMesh` / `createPhotoCardMesh` 均用单 `uMap` + `THREE.DoubleSide`（背面只是正面的镜像），无双面独立贴图翻转卡。 | 新增 `card_flip_reveal_3d`（单卡/多卡聚光入场 + `flip_at` 180° 3D 翻面：正面排版文案/数据卡 → 背面高清图片/实拍，带镜面扫光与自适应宽高比）+ `VibeKit.createFlipCardMesh(frontTex, backTex)`。 |
| **3** | **克制中尺寸画框配图 + 质感画布 + 环绕/压边动态文字** | `stage.html:8128` `magazine_editorial_split`；`:8174` `editorial_stat_sheet`；`:8786` `saas_sidebar_showcase`；`media.py:165` `overlay` | **薄弱 / 受阻** | ① `compose.py:1016-1035` Z 轴把 `media_clips` 压在 HTML 舞台上方，**动态文字无法叠加在配图之上/边缘**；<br>② 现有内嵌图模板均固定死板网格 + `object-fit: cover` 满铺，缺乏自由留白画布纹理（细网格/纸纹/径向聚光）与跨框压边大字；<br>③ `media.py` 缺少分辨率感知限宽与画廊相框材质。 | 改造 `compose.py` 增加 `stage_fg` 前景排版层 + `media.py` 分辨率感知 `framed_center`/`editorial_float` + 新增 `framed_media_callout` 原语（支持画框位置/比例 + 角标/跨边动态字/指向引线）。 |
| **4** | **动态时间线 / 知识图谱 / 树状节点演进** | `stage.html:8049` `timeline_evolution`；`:8092` `mindmap_burst`；`:8869` `saas_curve_flow`；`vibe_kit.js` 无 | **薄弱** | ① `timeline_evolution`（`:8060-8087`）仅一条静态直线 + 固定 `380px` 卡片（超过 4 节点即横向重叠！），硬编码 `#22D3EE`，无镜头推进跟随、无时间刻度尺、无节点配图；<br>② `mindmap_burst`（`:8092-8125`）仅 1 层放射 6 个叶节点，无多级树/图拓扑、无连线生长动画、硬编码霓虹色；<br>③ `saas_curve_flow` 锁死 4 个固定坐标点。 | 新增 `knowledge_graph_timeline`（支持相机沿时间轴/节点图平滑平移+缩放聚焦、SVG 曲线渐进绘制、多层级父子节点/分支、节点可嵌缩略图与年份徽章）+ `VibeKit.createNodeGraph()`。 |
| **5** | **背景动态运镜底图（视差/漂移）+ 风格化开场大字揭晓** | `media.py:121` `bg_dim` + `stage.html:5441` `kinetic_hero` / `:8386` `atelier_title_plate` | **半覆盖 / 偏弱** | ① `bg_dim` 仅支持单层慢推（`ken_burns` 中心缩放），无横向/斜向视差漂移、无多层前景暗角/光斑视差、无浅色压白/杂志纸感底图模式（`media.py:655` 仅支持向纯黑压暗）；<br>② `kinetic_hero` / `atelier_title_plate` 无遮罩裁切滑出（clip-path reveal）、逐字弹出或双层描边大字效果。 | 扩展 `bg_dim` 支持 `pan_vec` / `parallax` / `tint_mode: "dark"|"light_frost"` + 新增 `hero_parallax_title`（背景动态图 + 景深渐变 + 遮罩/逐字动态主标题与副标）。 |
| **6** | ** Sleek UI/浏览器/设备框内嵌流动视频 + 框外/压边动态排版** | `media.py:463-551` `saas_window`；`stage.html:8960` `saas_window_stage`；`:7769` `phone_mockup_reels`；`vibe.py` 无 | **半覆盖 / 割裂** | ① `stage.html` 所有窗口原语（`saas_window_stage`、`phone_mockup_reels`、`browser_agent`）**只能贴静态图或假色块，完全无法播放真视频**（`stage.html:9110` 显式排除了视频后缀）；<br>② `media.py` 虽可给视频套 `saas_window` 顶栏，但仅支持 macOS 一种静态顶栏、无弹性入场动画、无画框内局部缩放焦点、且受 `compose.py` Z 轴限制无法叠前景字（`projects/abt_test01` 只能手写 `custom_stage.js` 绕行）；<br>③ `vibe.py` 完全不支持外部视频流嵌入 3D/UI 画框（`vibe/stage.html:223` 同步渲染无法等待 `<video>` seek）。 | 打通 `media_clips`（支持 `browser_clean`/`device_frame`/`glass_bezel` + 弹簧入场 + 框内镜头平滑聚焦）与 `stage_fg` 前景外部排版层的联动协议；在 `vibe.py` 增加预抽帧/Canvas 视频贴图通道以支持 60fps 锁帧内嵌视频。 |
| **7** | **灵活设计系统 Token（抗模板锁死的主题/材质/排版语法）** | `stage.html:2965-3046`（5 母版 CSS 变量）& `:9207-9236`（`meta.palette`）；`lookdev.py:227-248` | **部分覆盖 / 严重漏风** | ① 经扫描，`templates/stage.html` 中存在 **43 处硬编码霓虹色**（`#22D3EE`、`#34D399`、`#0EA5E9`、`#6366F1`、`#EC4899`），大量原语（`kinetic_typo_stomp`、`timeline_evolution`、`mindmap_burst`、`magazine_editorial_split`、`spotlight_x_ray`、`console_hud_telemetry`、`phone_mockup_reels`、`deck_shuffle_3d`）**完全绕过 `--aes-accent`**；<br>② `saas_violet` 与 `editorial_mono` CSS 定义完全重复（`:2966-2986`）；<br>③ `meta.palette` 仅覆盖颜色，缺少**画布材质 Token**（`surface: "clean"|"dot_grid"|"paper_grain"|"editorial_lines"|"radial_studio"`）、**字体系 Token**（衬线杂志/现代无衬线/等宽代码）与**动效气质 Token**（`motion_feel: "snappy"|"editorial"|"playful"`）；<br>④ `vibe/vibe_kit.js` 完全无 Token 系统。 | 清理 `stage.html` 中 43 处硬编码色并统一迁移至 `--aes-*` 语义 Token；新增多品类设计 Token 预设（暖纸编辑、黑金财经、冷白科技、深海极简、高能新闻等）与表面纹理/字距/动效曲线 Token，同步沉淀到 `VibeKit.TOKENS`。 |

---

## 四、 流水线、TTS、环境配置与自动化测试基线

### 4.1 自动化测试基线（只读验证）

- **测试框架说明**：`.venv` 中**未安装 `pytest`**（执行 `.venv\Scripts\python.exe -m pytest` 返回 `No module named pytest`），仓库测试全部基于 Python 标准库 `unittest`。
- **实测结果**：执行 `.venv\Scripts\python.exe -m unittest discover -s tests -v`：
  - **总计**：`Ran 30 tests in 118.518s — OK`（**30/30 通过，0 失败，0 跳过**）
  - `tests/test_hybrid_engine.py`：**26 项全过**（覆盖亚像素推镜、B-roll 预裁切循环、Punch Zoom、2× DPI 网页取证、SHA-256 防复用台账、QA 门禁、剪映多轨导出、人声降噪与 SFX 策略、57 套原语 Schema 同步、6 套 WebGL 3D、9:16 竖屏、Lookdev、Studio 工作台、Sound Skill 检索与 autofill、Scaffold 精修门禁、TTS 辅助函数）。
  - `tests/test_vibe_engine.py`：**4 项全过**（CLI 帮助、`VibeKit` 弹簧与 WebGL 渲染、二次元单通道路由、双引擎渲染硬门禁拦截）。
- **测试覆盖盲区**：
  1. 无任何针对“低分辨率图片放大倍率限制 / 纵横比裁切保护 / 自适应画框降级”的测试；
  2. 无 `compose.py` 前景文字叠加在 `media_clips` 之上的 Z 轴合成测试；
  3. 无 `tts.py` 重映射 `beats` / `flip_at` / `active_at` 等完整时间字段的测试；
  4. 无 `vibe.py` 非 16:9 画幅（如 9:16）或内嵌视频帧渲染测试。

### 4.2 本机 `.env` 与多源运行能力核查（严格脱敏，零密钥泄露）

| 能力模块 | `.env` 变量 / 环境状态 | 实测可用性结论 |
| :--- | :--- | :--- |
| **高拟真 AI 配音（TTS）** | `ARK_API_KEY`: **SET** / `ARK_BASE_URL`: **SET** / `ARK_AUDIO_MODEL`: **SET** | **就绪**。`src/koubo/tts.py`（Doubao Seed Audio 1.5，6 套预置 2.0 音色 + 声音复刻 + 原生 SRT + 前导静音裁剪）配置完整。 |
| **视频/编码硬件加速** | FFmpeg `9.0.2` (WinGet) + **`h264_nvenc`** 探测通过 | **就绪**。`compose.py` 与 `vibe.py` 均自动命中 NVIDIA NVENC 硬件编码；Playwright + Chrome WebGL 2.0 实测稳定运行。 |
| **实录微音效（SFX）** | `FREESOUND_API_KEY`: **EMPTY** | **基本就绪（36/36 全实录）**。`assets/audio/custom/` 已落地全部 36 类 CC0 实录 WAV；在线检索支持免 Key 的 `kenney` + `freesound` 网页抓取 + `mixkit`。 |
| **情绪背景音乐（BGM）** | `assets/audio/custom/bgm_*.wav`：**0/5 缺失** | **存在重大落差！** `assets/audio/custom/manifest.json` 虽登记了 5 首 Kevin MacLeod CC-BY 真实曲目，但 `.gitignore:25` 排除了 `bgm_*.wav` 且本机未运行 `scripts/fetch_bgm.py`。当前所有成片均**静默降级为 `assets/audio/v3/` 的 Python 合成波形 BGM**！ |
| **外部免费素材检索（Stock）** | `PEXELS_API_KEY`: **EMPTY** / `PIXABAY_API_KEY`: **EMPTY** / `yt-dlp`: **未安装** / `assets/broll_library/`: **0 份** | **仅免 Key 低保真源可用**。视频仅 `wikimedia, nasa, archive`（`ready_for_strict_video: False`），图片仅 `openverse, wikimedia, nasa`——易拉回中低分辨率/风格不一素材，进一步放大“全屏拉伸发虚”痛点。 |

### 4.3 审计顺带发现的 6 个具体代码缺陷（可直接列入首批修复清单）

1. **`scaffold.py` 与 `media.py` 的 `ken_burns` 键名不匹配**  
   - `src/koubo/scaffold.py:447` 输出 `{"zoom_rate": 0.015, "pan": "center"}`；  
   - `src/koubo/media.py:265-266` 读取的是 `rate_per_sec` 与 `focus`。导致底稿中的推镜配置全部静默失效。
2. **`tts.py` 时间轴重映射漏掉 14 个场景动画时间键**  
   - `src/koubo/tts.py:518-523` 的 `remap_storyboard_timings` 仅重映射 `setup_at`、`strike_at`、`punch_at`；  
   - 对比 `src/koubo/schema.py:46-63`（及 `koubo_3d.js:562` 的 `badge_at`），共漏掉 `beats`、`reveal_at`、`active_at`、`anim_at`、`clicks`、`rows_at`、`stamp_at`、`turn_at`、`fan_at`、`flip_at`、`focus_at`、`converge_at`、`roll_start`、`badge_at` **14 类时间锚点**。使用 `make_video.py tts generate` 换声重配时，这些原语的内部卡点动画全部错位！
3. **`vibe/stage.html` 与 `vibe/vibe_kit.js` 硬编码 `1920×1080` 画布**  
   - `vibe.py:1023-1031` 暴露了 `--width` / `--height` 参数，但 `vibe/stage.html:26-27,35-36,44-45,52-53,60-61,131,165-168,278` 与 `vibe/vibe_kit.js:15-16` 全部写死 `1920` / `1080`，导致 `vibe.py` 传入 9:16 竖屏分辨率时画面会被截断或比例错乱。
4. **`vibe.py` 音频混音硬编码 `ASSETS_AUDIO_V3_DIR`（跳过真实 BGM）**  
   - `vibe.py:700` 写死 `bgm_path = ASSETS_AUDIO_V3_DIR / f"{bgm_name}.wav"`，即使运行 `scripts/fetch_bgm.py` 将 5 首真实 BGM 下载到 `assets/audio/custom/`，`vibe.py` 仍会跳过它们继续播放合成音。
5. **文档与 CLI 模板计数漂移（51 vs 57 / 42）**  
   - `AGENTS.md:20`、`make_video.py:1119,1134,1137`、`src/koubo/schema.py:1`、`src/koubo/matcher.py:1,24,307` 仍写“51 套”，实际已为 **57 套**；`templates/stage.html:7683,7710,8058` 仍残留“42 套”。
6. **`vibe.py` 缺少自动化 QA 校验与低清图片/视频帧检查**  
   - `vibe.py` 仅有 `analyze` / `preview` / `render`，无类似 `make_video.py verify` 的闪帧、黑场、响度、饱和度、分辨率放大检测。

---

## 五、 优先级行动建议（供总控统筹升级路线图）

| 优先级 | 升级方向 | 核心改动文件（规划参考） | 直接解决的痛点 |
| :-: | :--- | :--- | :--- |
| **P0** | **分辨率感知自适应画框 + 合成栈前景排版层 (`stage_fg`)** | `src/koubo/media.py`、`src/koubo/compose.py`、`src/koubo/scaffold.py`、`src/koubo/qa.py` | 彻底终结“低清配图铺满全屏发虚”；原生支持“克制画框图/视频 + 前景/环绕动态文字”；加入放大倍率 QA 门禁。 |
| **P0** | **6 大高 ROI 动效原语 + `VibeKit` 积木补齐** | `templates/stage.html` / 新增模块化 `templates/motion_kit.js`、`vibe/vibe_kit.js`、`src/koubo/schema.py`、`src/koubo/matcher.py` | 补齐：逐字弹簧 pop-in、正反图文 3D 翻牌、克制画框+叠字、可推进时间线/知识图谱、背景动态视差+标题揭晓、多样式 UI 框内嵌流动视频。 |
| **P1** | **设计系统 Token 统一化 & 抗模板锁死重构** | `templates/stage.html`（清理 43 处硬编码霓虹色）、`src/koubo/lookdev.py`、`vibe/vibe_kit.js`、`docs/aesthetic-bible.md` | 让所有原语严格服从 `--aes-*` + 新增画布纹理/字体/动效曲线 Token，真正实现“一套积木、多种高定视觉语言”。 |
| **P1** | **6 项基础 Bug 修复 & 真实 BGM 落地** | `src/koubo/scaffold.py`、`src/koubo/tts.py`、`vibe.py`、`vibe/stage.html`、`scripts/fetch_bgm.py` | 修复 `ken_burns` 键名、补全 TTS 14 个时间键重映射、修复 `vibe` 非 16:9 画布与 BGM 目录查找、拉取 5 首真实 BGM 落地并扩充 `unittest`。 |
| **P2** | **Skill 与导演手册升级** | `skills/auto-aividio/SKILL.md`、`AGENTS.md`、`docs/director-playbook.md` | 写入媒体构图占比与清晰度铁律、微动效节奏/错峰参数表、跨引擎选型指南，并统一全仓“57 套→新总数”文档口径。 |
