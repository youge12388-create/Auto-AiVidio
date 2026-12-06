# 9 族 108 项剪辑手法原语 → `Auto-AiVidio` 精确实现手册

> **读法说明**：
> - **用量**：三位头部作者每 **10 分钟**出现次数（`小Lin说 / 何同学 / 影视飓风`，来自 `skJack/kelip-edit` 613 分钟统计）。一眼区分**日常主力（用量 ≥ 5）**与**点缀利器（用量 < 1）**——别把点缀当饭吃！
> - **Auto-AiVidio 落地写法**：直接对应 `storyboard.json`（`scenes[]`、`person[]`、`media_clips[]`、`audio`）、`make_video.py`、`vibe.py` 或项目级 `custom_stage.js`。

---

## 一、 `CUT` 切（默认主力，占换镜头 87%–95%）

| 原语 ID | 名称 | 每 10 分钟用量 (林/何/飓) | 何时用 | `Auto-AiVidio` 精确落地写法 |
| :--- | :--- | :---: | :--- | :--- |
| **`CUT.HARD`** | 硬切 | **206.2 / 173.2 / 143.3** | **绝对默认**（87–95% 换镜不加转场） | 相邻 `scenes[]` 首尾无缝衔接，**不写** `enter_transition`（或仅留极短硬切） |
| **`CUT.SCALE`** | 景别突变 | **13.7 / 9.3 / 14.2** | 转折、设问、抖包袱、**盖粗剪接缝** | `person[]` 在切点插入新关键帧切换 `zoom: 1.0 → 1.12..1.15`（或 `full ↔ panel`）；**静音不强加 Whoosh** |
| `CUT.ANGLE` | 换角度 | 0.1 / 1.0 / 2.0 | 多机位实拍切换 | 准备多路自有实拍放 `assets/own/`，用 `media_clips` 按时间码切入 |
| `CUT.JUMP` | 跳切 | 0.1 / 0.0 / 0.1 | 同机位删停顿/口误 | 由 `make_video.py roughcut --apply` 自动生成；若主讲在画面上，建议在接缝用 `CUT.SCALE` 或 B-roll 盖住跳帧 |
| `CUT.MATCH` / `CUT.ACTION` | 匹配/动作剪辑 | 0.0–0.2 | 视觉锚点/运动连续衔接 | 眼位锁死蒙太奇（多素材核心锚点同坐标对齐）或 `card_flip_reveal.zoom_handoff` / `media_clips[].box_keys` |

---

## 二、 `TRN` 转场（严格克制：仅占换镜 5%–13%）

> 优先级服从 `docs/motion-grammar.md`：`shared_morph`（P1）> `camera_pan`（P2）> `curtain_up` / `radial_wipe`（P3）> `fade`（P4）。严禁滥用！

| 原语 ID | 名称 | 每 10 分钟用量 (林/何/飓) | 何时用 | `Auto-AiVidio` 精确落地写法 |
| :--- | :--- | :---: | :--- | :--- |
| **`TRN.DISSOLVE`** | 叠化 | **6.3 / 5.3 / 1.2** | 舒缓过渡、历史回溯、柔和收尾 | `scene.enter_transition: {"kind": "fade", "dur_ms": 220}` |
| **`TRN.DIP`** | 过黑过白 | **0.9 / 5.7 / 2.8** | 大段落呼吸停顿（何同学常用） | `chapter_bumper`（暗/亮撞色扉页）或 `curtain_up` 明暗幕布翻转，前置 `0.45s` 气口 |
| **`TRN.ZOOM`** | 缩放穿越 | **1.5 / 5.3 / 1.1** | 进入机制深层、从界面推进细节 | `card_flip_reveal` 的 `zoom_handoff`、`media_clips[].box_keys`（`inout_cubic`）或 `vibe.py` 3D 摄像机穿越 |
| **`TRN.SLIDE`** | 推移 | **1.5 / 4.3 / 0.5** | 并列主题推进、同空间换页 | `scene.enter_transition: {"kind": "camera_pan", "dur_ms": 550}` 或 `curtain_up` |
| **`TRN.SCREEN`** | 屏中屏 | **0.6 / 4.5 / 0.8** | 推进设备屏幕变全屏，或从全屏拉出设备框 | `media_clips[].box_keys` 在 `framed_center(frame="monitor"/"device_phone")` 与大画框间平滑插值，或 `saas_window_stage` |
| `TRN.WIPE` | 划像 | 0.2 / 1.2 / 0.4 | 大章节明暗翻转、多皮肤切换 | `scene.enter_transition: {"kind": "radial_wipe", "origin": [0.82, 0.12], "dur_ms": 400}` 或 `before_after_wipe` |
| `TRN.MORPH` | 形变 | 0.1 / 1.6 / 0.1 | 共享卡片/比例焦点无缝切换 | `scene.enter_transition: {"kind": "shared_morph", "dur_ms": 380}`、`asymmetric_focus_morph` |
| `TRN.FLIP` | 翻转翻页 | 0.1 / 0.4 / 0.1 | 误区文字 → 真相实拍 3D 翻牌 | `card_flip_reveal`（`flip_ms: 400`）或 `deck_shuffle_3d` / `vibe_kit.createFlipCardMesh` |
| `TRN.BLUR` / `TRN.FLASH` / `TRN.WHIP` / `TRN.GLITCH` / `TRN.LIGHT` | 失焦/闪白/甩镜/故障/漏光 | 0.1–1.7 | 极低频高能点缀（全片高能 `≤ 0.3–0.8 次/分`） | `kinetic_stamp_pop(variant="blur_focus")`、`glitch_cyber_alert`、`shader_tyndall_reveal`；**严禁刺眼高频闪白与无意义震屏** |
| `TRN.SHAPE` / `TRN.BRIDGE` / `TRN.OCCLUDE` | 色块/符号桥接/遮挡 | 0.1–1.4 | 章节强视觉分割 | `chapter_bumper`、`curtain_up`、`custom_stage.js` 短符号桥接 |

---

## 三、 `CAM` 后期运镜（静图/截图绝不干放）

| 原语 ID | 名称 | 每 10 分钟用量 (林/何/飓) | 何时用 | `Auto-AiVidio` 精确落地写法 |
| :--- | :--- | :---: | :--- | :--- |
| **`CAM.PAN`** | 平移 | **2.7 / 7.5 / 0.8** | 长截图、宽图谱、时间轴横/纵巡游 | `timeline_graph_flow(camera={follow: true})`、`parallax_wall_hero`、或 `media_clips` 配合 `crop_pct` / `box_keys` 平移 |
| **`CAM.PUSH` / `CAM.PULL`** | 缓推 / 退开 | **0.5 / 2.3 / 0.4** | **所有静图/网页截图默认必须微推** | `media_clips` 静图自动启用 PIL 浮点亚像素推镜（默认 `kb_rate: 0.008`，上限 `0.02`，含推镜总放大硬限 `≤ 1.25×`） |
| **`CAM.FOCUS`** | 定点推近 | **1.2 / 2.2 / 0.6** | 证据截图高亮某行、录屏聚焦操作按钮 | `media_clips[].box_keys` + `crop_pct` 聚焦目标区，或 `highlighter_doc_extract`、`spotlight_x_ray` |
| **`CAM.PERSPECTIVE` / `CAM.ROTATE`** | 透视倾斜 / 旋转 | **1.4 / 0.8 / 0.2** | 网页截图卡片化、3D 架构斜置 | `card_stack_3d`（`rotateX 42–50°, rotateZ -22°`）、`parallax_wall_hero(kpi_card.tilt_deg: 1.2)`、`phone_mockup_reels`、`vision_curved_terminal_3d` |
| `CAM.TRACK` | 跟随 | 0.0 / 1.2 / 0.8 | 跟随光标操作或运动节点 | `browser_agent`（拟真光标点击）、`timeline_graph_flow.camera.follow` |
| `CAM.SHAKE` / `CAM.PULSE` / `CAM.PARALLAX` | 震屏 / 脉冲 / 2.5D 视差 | 0.0–0.1 | 极克制（禁止滥用震屏）；多层次视差开场 | `parallax_wall_hero`、`ar_spatial_orbit_3d`（AR 人像夹心）；震屏严格禁用无意义触发 |

---

## 四、 `LAY` 版式（分辨率感知自适应画框 × 四态人像）

| 原语 ID | 名称 | `Auto-AiVidio` 精确落地写法 |
| :--- | :--- | :--- |
| **`LAY.FULL`** | 回到全屏 | `person(mode="full")`（主讲整屏）或原生 `≥1080p` 实拍 `media_clips(allow_fullbleed=true)` |
| **`LAY.PIP`** | 画中画 / 侧舱伴讲 | `person(mode="panel")`（左侧高定主讲舱，适合深度伴讲）或 `person(mode="pip")`（固定单角不乱跳，小Lin说留窗率 ~24%） |
| **`LAY.SPLIT`** | 并排对比 | `asymmetric_focus_morph`、`saas_compare_flow`、`compare`、`before_after_wipe`、`media_clips(layout="split_left"/"split_right")` |
| **`LAY.GRID`** | 宫格 / 贴片墙 | `parallax_wall_hero`、`masonry_media_collage`、`stage_wall_3d`、`bento_glass_stack_3d`（注意反限流：勿堆砌他人视频截图墙） |
| **`LAY.CARD`** | 卡片浮层 | **`framed_media_callout` + `scene.layer: "media_sandwich"`**（画框 `24%–46%` 面积带 + `stage_fg` 前景批注/胶囊，放大 `≤ 1.25×`） |
| **`LAY.RECEDE`** | 退位让位 | `parallax_wall_hero` 标题左让飞入 KPI 卡、`media_clips[].box_keys` 画框缩移让位给右侧清单 |
| **`LAY.DEVICE`** | 设备框 | `media_clips(frame="monitor"|"saas_window"|"browser"|"device_phone")`（**竖屏录屏/竖图自动路由 `device_phone`**，禁用左右模糊充数） |
| **`LAY.CUTOUT`** | 抠像合成 / 字在人后 | `ar_spatial_orbit_3d`（ONNX 人像抠图夹心）或 `vibe.py` AR 景深夹心管线（`vibe/vibe_kit.js`） |

---

## 五、 `TXT` 文字（区分画面自带字 vs 独立词锚点叠字）

> **核心纪律**：后期叠字必须挂具体词且停留 **`≥ 1.0s`（中位 `3.1–3.4s`）**；画面自带字与左下角 `source_note` 算 `base` 画面本身，不占叠字配额；底部字幕严禁原样抄进主舞台大框！

| 原语 ID | 名称 | 每 10 分钟用量 (林/何/飓) | `Auto-AiVidio` 精确落地写法 |
| :--- | :--- | :---: | :--- |
| **`TXT.DEFINE`** | 名词解释卡 | **12.4 / 0.4 / 0.2** | `title_card` / `floating_wing_badges`（主讲旁浮卡）/ `kinetic_stamp_pop`（词条 + 英文小字 + 一行释义） |
| **`TXT.LABEL`** | 标注文字 | **8.5 / 7.0 / 2.1** | `framed_media_callout`（`pills_inside` 框内自动居中胶囊 / `outer_editorial` 框外四级标注 + 跨框引线） |
| **`TXT.TITLE`** | 标题章节卡 | **7.0 / 0.8 / 1.2** | `chapter_bumper`、`atelier_title_plate`、`title_card`（配 `curtain_up` / `radial_wipe`） |
| **`TXT.NUMBER`** | 数字强调 | **6.4 / 7.7 / 1.5** | `kinetic_stamp_pop(counter=...)`、`counter_equation`、`saas_hero_metric`、`prism_metric_monolith_3d`、`particle_converge`（用 `easeOutQuart` 滚停 + 超粗窄体 `condensed`） |
| **`TXT.LIST`** | 要点逐条 | **6.3 / 0.8 / 0.0** | `bullets`、`split_showcase`、`saas_receipt_verdict`（用 `reveal_at` / `beats` 按词逐条浮现） |
| **`TXT.KEYWORD`** | 关键词强调 | **5.6 / 1.9 / 0.2** | `kinetic_stamp_pop`（语素错峰盖章 `60–90ms` + 核心词前 `+60ms` 气口）、`kinetic_typo_stomp`、`meta.subtitle.accent_words` 字幕单字染色 |
| **`TXT.BIGTYPE`** | 背景巨字 | **3.6 / 1.3 / 0.3** | `kinetic_hero`、`atelier_title_plate`、`ar_spatial_orbit_3d`（字在人后夹心） |
| **`TXT.LOWER_THIRD`** | 人名条 | **1.2 / 0.4 / 1.6** | `person_callout`、`framed_media_callout` 底部身份条、`magazine_editorial_split` |
| **`TXT.QUOTE`** | 引语卡 | **0.5 / 1.3 / 0.2** | `quote`、`social_feed_sim`、`framed_media_callout` 配 `browser` 原文框 |
| **`TXT.SOURCE`** | 来源注释 | **0.0 / 2.1 / 1.8** | 所有外部实拍/截图/数据镜在 `scene.data.source_note`（或 `media_clips` 标注）左下角灰色标注「素材源于网络 / xx 官方」 |
| `TXT.ASIDE` / `TXT.SUBTITLE` | 吐槽小字 / 字幕样式 | 0.1–0.3 | `meta.subtitle.style`（`capsule_dark` / `capsule_light` / `minimal_low`，随主题自动适配）；吐槽气泡配 `bubble_soft` |

---

## 六、 `GFX` 图形（64 套舞台原语 + `vibe.py` 3D 主战场）

| 原语 ID | 名称 | 每 10 分钟用量 (林/何/飓) | `Auto-AiVidio` 精确落地写法 |
| :--- | :--- | :---: | :--- |
| **`GFX.BUILD`** | 分步揭示 | **12.0 / 3.2 / 0.4** | **最核心防 PPT 招式！** 任意信息图原语通过 `beats` / `reveal_at` / `steps` / `edges[].at` 按挂靠词逐步生长（每 1.5–2.5s 生长一步，保留前面元素） |
| **`GFX.CHART`** | 图表 | **11.5 / 7.6 / 1.1** | `bar_race_leaderboard`、`cinema_stage_chart`、`editorial_stat_sheet`、`funnel_conversion`、`radar_pentagon_chart`、`parallax_wall_hero(kpi_card)` |
| **`GFX.HIGHLIGHT`** | 标记强调 | **5.8 / 11.1 / 2.0** | `make_video.py capture --highlight "<CSS选择器>"`、`highlighter_doc_extract`、`framed_media_callout` 跨框高亮批注、`myth_buster`（红线划除） |
| **`GFX.DIAGRAM`** | 示意图 | **7.3 / 1.3 / 0.2** | `timeline_graph_flow`（`tree` / `flow` / `path_compare`）、`card_stack_3d`、`mindmap_burst`、`pipeline`、`saas_curve_flow`、`beam_hub_matrix` |
| **`GFX.MAP`** | 地图 | **4.6 / 0.8 / 0.0** | `timeline_graph_flow(mode="atlas")` 或轻量 `custom_stage.js` SVG 地图路径（仅读 `--t-*` 令牌） |
| **`GFX.SPEC`** | 参数信息卡 | **4.1 / 2.6 / 1.7** | `metrics`、`saas_receipt_verdict`、`editorial_stat_sheet`、`split_showcase`、`console_hud_telemetry` |
| **`GFX.DIM`** | 压暗旁支 | **3.1 / 0.4 / 0.1** | `asymmetric_focus_morph`（非焦点卡自动 `side_opacity: 0.35–0.45`）、`spotlight_x_ray`、`bullets` 当前项高亮其余降透明度 |
| **`GFX.TIMELINE`** | 时间轴 | **2.6 / 0.3 / 0.1** | `timeline_graph_flow(mode="rail"|"atlas")`、`timeline_evolution`（配历史刻度尺与 `timeline_node_cascade` 音效） |
| **`GFX.UI`** | 界面演示 | **1.4 / 3.5 / 1.6** | `saas_window_stage`、`browser_agent`、`terminal_code_matrix`、`social_feed_sim`、`radar_to_sheet`、`phone_mockup_reels`、`vision_curved_terminal_3d` |
| **`GFX.ICON`** | 图标贴纸 | **1.9 / 2.7 / 1.2** | `floating_wing_badges`、`sticker_relay_handoff`、SVG 矢量图标（**禁用系统 emoji 当图标**，无头 Chrome 易缩水失调） |
| **`GFX.3D`** | 3D 模型 | **0.4 / 4.4 / 0.3** | 口播内嵌：`bento_glass_stack_3d` / `prism_metric_monolith_3d` / `spatial_carousel_deck_3d` / `orbit_3d_ring`；整段强 3D 走 **`vibe.py` + `vibe_kit.js`** |
| `GFX.MAGNIFY` / `GFX.PROGRESS` / `GFX.SILHOUETTE` | 局部放大 / 进度导航 / 剪影 | 0.1–0.8 | `spotlight_x_ray` / `media_clips` 裁切特写；无界步骤点胶囊页眉（禁用整条网页顶栏）；悬念剪影可写轻量 `custom_stage.js` |

---

## 七、 `TIME` / `FX` / `AUD` 时间、质感与声音

- **`TIME`（时间）**：
  - 口播整体提速（1.03–1.10×）：**必须在规划前**只对人声（`atempo`）、原片与时间轴提速，严禁成品渲染后再变速；
  - B-roll `media_clips` 支持通过 `trim_start` / `trim_end` 精准截取高光片段（先抽帧确认画面再定入出点）。
- **`FX`（画面效果，用量 `FX.GRADE 7.1` / `FX.RETRO 5.9` / `FX.BLUR 2.3` / `FX.VIGNETTE 2.2` / `FX.LIGHT 4.9`）**：
  - 历史/复古回溯：单镜设置 `scene.aesthetic_override: "archival_paper"` 或 `"cinema_atelier"` + `surface: "paper_grain"` / `"film_grain"`；
  - 聚焦虚化氛围底：`media_clips(layout="ambient_bg")` 强制 `blur ≥ 10` + 极性压暗/白纱；
  - 光效与暗角：`shader_tyndall_reveal`、`surface: "vignette_warm"` / `"soft_glow"`；全片严格遵守 60-30-10 单强调色，零硬编码霓虹杂色。
- **`AUD`（声音节奏，完整细则见 `skills/sound/SKILL.md`）**：
  - 39 槽全实录 Foley + 12 项峰值对齐 `audio.RECIPES`（`align: "peak"`, `lead_ms: -5..-47ms`）+ 8 首真实多段 BGM + 40ms 前瞻气口闪避；
  - **剪辑微法则**：① **切回主讲人默认不加音效**；② **从主讲切出进重磅证据/图表给清晰引导音**；③ **金句与模仿对白设 `scene.sfx_silence: true`**；④ **框内 `<1s` 快切禁用 Whoosh，强制降级 `micro_tick`**。
