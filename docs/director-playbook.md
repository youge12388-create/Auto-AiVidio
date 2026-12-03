# AI 口播高完播率导演逻辑手册（Director Playbook）

本手册提炼自高完播率爆款 AI 科普/财经商业/造物实测长短视频的底层编排逻辑，用于指导后续所有口播成片从 `subtitles.json` 到 `storyboard.json` 的衍生设计。**关于色彩收束（60-30-10 单强调色）、消灭网页监控顶栏、奶油柔焦实拍底纹、4.5:1 巨物字体极差与四大高定审美母版（`editorial_mono` / `wallstreet_gold` / `cinema_atelier` / `cyber_prism`），须同时遵守 [aesthetic-bible.md](aesthetic-bible.md)。**

---

## 一、7 大核心导演法则

1. **3~5 秒信息增量法则（Anti-PPT Rule）**
   - 单个镜头（`scene`）时长控制在 **3.5s ~ 7.5s** 之间。
   - 同一画面内，每说半句或遇关键重音词（每隔 **1.5s ~ 2.5s**），必须通过 `beats` / `setup_at` / `strike_at` / `clicks` / `rows_at` 触发一次可见的局部生长（数字跳字、卡片弹入、光标点击、行高亮、进度推进），绝不允许静止死帧超过 2.5 秒。
2. **破立反差三段式（Setup -> Strike -> Punchline）**
   - 当文案出现「以前/很多人以为/传统做法 vs 现在/其实/颠覆」转折时，禁止直接平铺对比文字：
     1. `setup_at`：先亮出旧观点/痛点卡片；
     2. `strike_at`：在否定词落音瞬间，动态扫过粗红线划除 + `✕` 否定印章，同时压暗旧卡片；
     3. `punch_at`：立刻弹出高亮度霓虹结论横幅定格反差。
3. **拒绝图文同义重复与纯代码刷屏（Show, Don't Tell + 4 类语义路由）**
   - 底部字幕负责精确传达逐字原话，主画面**禁止只把字幕放大抄进方框里**，更禁止全片 100% 用 HTML 色块堆成“高级 PPT”。
   - 按 4 类语义路由配画面：**实体与实景（Entity）**优先上真视频空镜（`media_clips`：`full` 切 2–4s 高光 / `right_panel` / `bg_dim` 暗化动态底纹），**真实证据（Receipts）**用 `capture` 2× DPI 实拍网页并以避人脸侧翼 `overlay`（宽 40%–55%，固定单侧不乱跳）悬浮呈现，**抽象概念（Concept）**才用代码动态图解叠在实景之上，**AI 生成图**仅用于拍不到的隐喻或前后对比。
   - 静图一律走 PIL 亚像素慢推（`1.5%/s`，上限 `2.0%/s`），切入核心 B-roll/证据图可设 `lead_sec: 0.2` 提前约 6 帧入画。
4. **深浅色温呼吸与章节扉页仪式感**
   - 全片通过 `"theme": "dark" | "light"` 交替形成视觉呼吸：
     - **`dark`（深空暗场）**：用于强情绪冲击、数字海报、痛点否定、AI 黑科技操作演示、终极结论；
     - **`light`（极简白底）**：用于高密度结构化拆解、双轨对比、电子表格入库、规则目录联动。
   - 每进入一个核心大板块，插入 **1.1s ~ 1.3s 全屏撞色分屏章节扉页（`chapter_bumper`）**（左黑巨字序号 `PART 0X` + 右白超粗标题，短暂隐藏顶栏），给观众明确的“章节翻页重置注意力”信号。
5. **真人信任锚点与微推镜调度（20%–30% 露脸 + 40%–50% 真实影像 + 20%–30% 信息图）**
   - `full`（`layout: "card", align: "left"`）：用于**开场钩子、关键反问转折、结尾行动号召**，配合重音词 `zoom: 1.12~1.15`（Punch Zoom 瞬切微推镜）打破纯口播单调，无需硬塞文字卡片；
   - `panel`（左侧 9:16 竖屏主讲舱）：搭配右侧 `right_panel` 实拍视频/证据图或定制图解，保留手势表达与信任感；
   - `hidden`：在全屏空镜与高密度数据拆解段落隐藏人像，100% 释放 `1920x1080` 画布；
   - `pip`：仅在极少数确实需要真人实时口型伴讲特定画面时启用，且固定单点不乱移动。
6. **人声绝对主角母带标准（Clean Voice First & Curated Physical SFX）**
   - 口播干声先执行自适应 STFT Wiener 稳态底噪抑制，再施加温和音色清理、去齿音、轻压缩与 `-15.5 dBFS` 广播级响度校准，确保干净通透不抬爆室内沙沙底噪；
   - BGM 选用匹配情绪的分段循环轨，配合 Vocal Pocket EQ 人声挖槽与温和自适应闪避；
   - 17 类拟真多材质微音效坚持**克制留白、内容驱动、不喧宾夺主**（峰值稳稳低于人声、说话时自动闪避、温情段禁用电子弹出音、Punch Zoom 静默不强加风声、同类自动 Round-Robin 物理微变体）。
7. **可二次编辑工程闭环**
   - 同一份 `storyboard.json` 既可渲染成直出 `final.mp4`，也可同步输出带独立增强人声轨、分段静音露脸轨、纯净舞台轨、可编辑字幕轨与双路 SFX 音轨的**剪映专业版原生草稿**。

---

## 二、16 大可衍生叙事镜头原语映射表（2D 叙事 + 高阶 3D 空间与聚合）

| 文案语义场景 | 推荐模板 (`template`) | 推荐色温 (`theme`) | 核心动效参数 | 典型配对微音效 |
| :--- | :--- | :--- | :--- | :--- |
| 开场钩子 / 关键转折提问 / 结尾 CTA | `person_callout` + `person(layout="card")` | `dark` / `light` | `badge`, `title`, `highlight`, `cards`, `beats` | `whoosh_cut` + `pop_card` |
| 全屏高冲击声明 / 关键能力亮点 / 短平快总结 | `kinetic_hero` | `dark` | `eyebrow`, `title`, `highlight`, `pills`, `beats` | `pop_card` + `highlight_chime` |
| 新板块转折开篇 | `chapter_bumper` | `split`（自动隐藏顶栏） | `no`, `part_label`, `title`, `subtitle` | `bumper_hit` |
| 打破旧观念 / 对比反差反转 | `myth_buster` | `dark` | `question`, `myths`, `setup_at`, `strike_at`, `punchline`, `punch_at` | `pop_card` -> `strike_slash` -> `highlight_chime` |
| 软件/浏览器自动化接管 / BI 空间看板 | `browser_agent` | `dark` | `mode("workspace"\|"dashboard")`, `tab_title`, `url`, `cursor_waypoints`, `clicks` / `bars` | `ui_click` + `scan_ping` |
| 社媒发帖 + 评论区/私信自动回复 | `social_feed_sim` | `light` | `platform`, `post_title`, `tags`, `messages`, `beats` | `pop_card` + `scan_ping` |
| 人工效率 vs AI 24h 并行碾压 | `speed_race` | `light` | `old_label`, `old_stat`, `new_label`, `new_stat`, `verdict`, `beats` | `pop_card` + `tick_roll` + `highlight_chime` |
| 扫描采集 -> 结构化入库填表 | `radar_to_sheet` | `light` | `source_title`, `comments`, `scan_at`, `sheet_title`, `headers`, `rows`, `rows_at` | `scan_ping` + `tick_roll` |
| 多条原则 / 多类人群 / 风控清单 | `split_showcase` | `light` / `dark` | `heading`, `tabs: [{tag,title,status,desc}]`, `beats` | `pop_card` + `ui_click` |
| 核心量化成果 / 大数字滚动对比 | `counter_equation` | `dark` | `eyebrow`, `prefix`, `target_num`, `suffix`, `roll_dur`, `chips`, `beats` | `tick_roll`×N + `highlight_chime` |
| **3D 环绕星环 / 多智能体或产品矩阵** | `orbit_3d_ring` | `dark` / `light` | `core_label`, `cards[{tag,title,stat,image}]`, `focus_index`, `focus_at`, `layout("full"\|"right")` | `scan_ping` + `highlight_chime` |
| **海量碎片素材高速滚动 -> 中心光爆聚合** | `scroll_converge` | `dark` / `light` | `tiles[{tag,title,meta,image}]`, `converge_at`, `hero{title,metric_num,tags,image}` | `swoosh_reverse` + `riser_hit` |
| **3D 纵深悬浮素材墙 / 全景能力巡礼** | `stage_wall_3d` | `dark` / `light` | `cols(2\|3)`, `items[{code,tag,stat,title,image}]`, `focus_at`, `focus_indices`, `counter_val` | `soft_thud` |
| **3D 粒子流光形变（球体->双螺旋->巨字凝聚）** | `particle_converge` | `dark` / `light` | `converge_at`, `target_num` / `hero_text`, `suffix`, `subtitle`, `chips` | `riser_hit` |
| **3D 立体洗牌 / 扇形展开逐张翻牌揭晓** | `deck_shuffle_3d` | `dark` / `light` | `cards[{no,badge,stat,title,desc}]`, `fan_at`, `flip_at` | `paper_rustle` -> `wood_tap` -> `highlight_chime` |
| **多源光束汇入 3D 棱镜核心 -> 成品裂变矩阵** | `beam_hub_matrix` | `dark` / `light` | `sources[{icon,name,sub}]`, `hub{name,metric}`, `outputs[{tag,title,badge}]`, `beats` | `scan_ping` + `highlight_chime` |

> **本地交互式预览画廊**：直接打开 `templates/showcase_3d.html`，可实时切换上述 6 大 3D 与滚动聚合原语、预览深浅色温/右侧真人分屏/透明叠层效果并一键复制 `storyboard.json` 配置。
