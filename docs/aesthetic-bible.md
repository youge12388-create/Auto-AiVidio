# Auto-AiVidio 高阶视频审美圣经（Aesthetic Bible · 多品类双极性令牌与自适应画框标准）

> **定位**：定义 `Auto-AiVidio` 双引擎（`make_video.py` & `vibe.py`）的跨品类视觉审美宪章。本规范不绑定任何单一网红风格或“白紫 SaaS 唯一解”，而是以 **10 套双极性设计令牌（`src/koubo/themes.py`）+ 分辨率感知自适应画框 + 四层语义分离合成栈** 为底座，根除“低清图铺满全屏发虚 / 五彩杂色拼贴 / 网页监控顶栏 / 模板锁死”四大顽疾。
> 配套可组合语法与 6 大品类参考配方见 [`docs/motion-grammar.md`](motion-grammar.md)；导演节拍与留存编排见 [`docs/director-playbook.md`](director-playbook.md)。

---

## 一、 八大铁血审美定律（What Separates Studio-Grade from AI Slop）

### 1. 铁律一：60-30-10 单强调色 + 极性自适应收束（严禁彩虹杂色）
- **核心原则**：全片 90%–95% 面积永远是克制的中性底色与墨色（严禁刺眼死黑 `#000000` 作主背景，改用暖炭黑 `#18171A`、深海子夜蓝 `#030917`、暗炭棕 `#1B1613` 等带温度的暗底），全片只锁定 **1 个主强调色（占画幅 1%–5%）**，仅在表达警示/划除/亏损时引入低占比语义辅色（`< 8%`）。
- **极性自适应强调色**：暗底与亮底绝不共用同一套死板色值！暗底自动提亮柔化（如 `#D6C2FF` / `#38BDF8` / `#C29445`），亮底自动加深提纯（如 `#8554E8` / `#2563EB` / `#B63319`），全部 10 套主题均通过 **WCAG ≥ 4.68** 对比度实测。
- **零硬编码色铁律**：舞台原语严禁绕过主题令牌写死霓虹色（如 `#22D3EE` / `#EC4899`），统一读取 `--t-*` 运行时变量。

### 2. 铁律二：分辨率感知自适应画框与四层语义分离（终结低清全屏糊图）
- **核心病根的终结**：720p/压缩网图强撑 1080p 全屏必然发糊发廉价；反之，将素材约束在 **`24%–46%` 画布面积**的精致容器中呈现，反而获得 `1.5×–2.5×` 视觉超采样锐度红利。
- **硬性清晰度红线（`src/koubo/media.py` 求解器 + `qa.py` 双重兜底）**：
  - **放大硬上限 `≤ 1.25×`**（含静图亚像素推镜在内）：非氛围背景素材禁止放大超过原生有效像素的 `1.25×`（除非显式 `allow_upscale: true` 上限 `1.50×`；QA `> 1.25×` 告警，`> 1.50×` 阻断）；
  - **画框面积带**：横屏默认 `framed_center` 目标 `34%`（`24%–46%` 面积带）、`framed_left/right` 目标 `28%`（`22%–38%` 面积带，另一侧留给精细外部排版）、`editorial_float` `22%`、`pip_corner` `4%–8%`；竖屏画布面积带 `28%–50%`；
  - **竖图 / 9:16 手机录屏进 16:9 横屏**：**永久废除“左右拉糊模糊充数”与暴力腰斩裁切**，自动路由至 `device_phone`（高占安全区 `62%–78%`，可单机配右侧信息卡或多机暗场陈列）；
  - **全屏铺满的合法放行条件（护清晰 ≠ 强套框）**：① 对应画幅的原生 `≥ 1080p` 高画质实拍/3D 视频（横屏 `≥ 1920×1080`，竖屏 9:16 `≥ 1080×1600`）且满足放大 `≤ 1.25×`（`hetongxue` / `mediastorm` 风格实拍直接允许干净全屏直出，或显式声明 `allow_fullbleed: true`；若在全屏实拍上叠字则走克制高对比前景）；② 显式降权为氛围底层的 **`ambient_bg`**（强制 `blur ≥ 10`，暗场 `brightness ≤ 0.42` / 亮场 `tint_mode: "light_frost"` 白纱 `0.72`）。
- **四层语义分离（Canvas → Container → Media → Foreground Annotation）**：
  - 干净材质画布打底 → 精致画框（`mat / glass / browser / monitor / polaroid / device_phone / saas_window`，统一圆角 + 1px 细亮边 + 双层柔光阴影）承载媒体 → 通过 `layer: "media_sandwich"` 与 `stage_fg` 前景透明通道，把动态标题、自动居中重排胶囊、跨框批注与同宽章节条清晰排布在画框外侧或高对比前景层。

### 3. 铁律三：明暗极性节奏波浪（Light/Dark Polarity Wave · 服务叙事不硬翻）
- 中长片为缓解单一底色疲劳，建议按叙事大幕温和切换明暗（`≥ 75s` 建议至少 1 次、`≥ 150s` 建议至少 2 次），配合 `curtain_up` 幕布抽离或 `radial_wipe` 径向擦除作为章节重置开关。
- **短片（`< 60s`）与统一氛围片不强行翻转**：如果一条片子本身适合一以贯之的电影暗调或纸面亮调，可显式设 `meta.single_polarity: true` 保持统一沉浸感。
- 暗场适合悬念钩子、数据震撼、黑科技操作与沉浸实拍；亮场适合痛点拆解、双轨对比、产品工作台与方法论总结。

### 4. 铁律四：消灭“网页监控顶栏”与假骨架墙（Anti-Page-Chrome）
- 彻底禁用横贯全屏的实心网页导航条、`● REC` 假时间码与歪斜假 UI 骨架条纹。
- 改用**无界悬浮轻量页眉**：极简步骤点胶囊（如 `• • • ▬ • 04`）、机械双位翻牌序号（`01 画面`）、或完全隐藏顶栏的电影无框态（`chrome: "none"`）；科技资讯与证据画面在左下角克制标注小号灰色**来源角标（`source_note`）**建立公信力。

### 5. 铁律五：4.5:1 巨物字体极差与 ≥ 45% 奢侈留白
- **三层字重与字宽对比**：① 核心锚点数字用超粗窄体（`condensed`）放大至 `116–168px`（字高极差 `≥ 4.5:1`）；② 中文主标用紧字距（`-0.02em`）厚重黑体或文化衬线体，关键词用唯一主强调色单色直切；③ 元信息/英文副标收敛至 `12–20px` 宽字距中性灰。
- **单帧视觉团块 ≤ 3 个**，留白率 `≥ 45%`，卡片靠大半径弥散环境阴影 + `1px` 细亮边建立物理景深，拒绝粗硬黑框。

### 6. 铁律六：克制物理动效与连续空间感（Measured Physics, No Bombing）
- 严禁震屏、刺眼闪白、乱晃果冻弹跳；全部动效服从 [`docs/motion-grammar.md`](motion-grammar.md) 冻结的四大物理曲线（盖章弹簧过冲 `5%–8%`、数字 `easeOutQuart` 缓停、3D 翻转对称 S 曲线、径向擦除 `0.35–0.45s`），优先用共享元素变形与虚拟镜头平移替代生硬黑切。

### 7. 铁律七：真人光学融合画框 + 高定胶囊字幕（Presenter & Subtitle Craft）
- **真人画框**：采用大半径高斯弥散投影 + `1.5px` 半透明玻璃高光细边，与当前画布明暗自然融合。
- **底部字幕（`meta.subtitle`）**：严禁把底部逐字字幕原样抄进主舞台大框；提供 3 套高定样式（默认随主题令牌自动匹配，也可显式覆盖）：
  - `capsule_dark`：深炭/深海圆角胶囊底 + 紧凑白字；
  - `capsule_light`：柔白/浅灰圆角胶囊底 + 深墨字（适配暗场呼吸）；
  - `minimal_low`：底部微渐变暗角托底的无框轻盈电影字幕；
  - 支持 `meta.subtitle.accent_words` 对字幕内核心关键词按当前主题强调色实时染色。

### 8. 铁律八：出片前光学、清晰度与音频硬门禁（Zero-Defect Gate）
- `make_video.py preflight --strict` 强制校验：**闪帧 = 0、异常黑场 = 0、媒体放大倍率 `≤ 1.25×`（`> 1.50×` 阻断）、cover 裁切损失告警、无低清全屏铺满、原语多样性与明暗翻转达标、无回退合成 BGM、EBU R128 响度达标**；并支持 `preflight --themes t1,t2,t3` 一键生成多主题接触表验证零锁死。

---

## 二、 十套内置双极性设计主题令牌（`src/koubo/themes.py` 真源）

> **选型纪律**：禁止无脑全片锁死 `saas_violet`，也严禁把主题与某几个动效原语绑死！10 套双极性主题只管服化道（色板、字体、底纹、手感），全部 64 套舞台原语按内容平等竞选，均能无缝适配任意主题与单镜 `scene.aesthetic_override` 换肤。

| 主题 ID (`meta.aesthetic`) | 亮 / 暗画布底色 | 亮底 / 暗底主强调色 | 默认画布材质 (`surface`) | 字体情绪 (`type`) | 动效手感 / 字幕默认 | 典型适用题材 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `saas_violet` | `#FFFFFF` / `#18171A` | `#8554E8` / `#D6C2FF` | `clean` / `soft_glow` | 几何黑体 + 窄体数字 | `snappy` / `capsule_dark` | AI 工具测评、自动化方法论、效率拆解 |
| `editorial_mono` | `#FAFAF7` / `#111111` | `#CC2E36` / `#FF6B6B` | `editorial_lines` | 衬线标题 + 无衬线正文 | `editorial` / `minimal_low` | 深度评论、新闻杂志、硬核观点拆解 |
| `wallstreet_gold` | `#FAF8F4` / `#141316` | `#946109` / `#E8B95B` | `clean` / `vignette_warm` | 几何黑体 + 窄体数字 | `editorial` / `capsule_dark` | 商业认知、财经研报、ROI 与成本对比 |
| `cinema_atelier` | `#F5F3EE` / `#0B0B0E` | `#8D5E16` / `#E9C47F` | `film_grain` | 衬线体 + 宽字距副标 | `cinematic` / `minimal_low` | 造物纪录、人物故事、电影感叙事 |
| `cyber_prism` | `#EFF4FB` / `#030917` | `#2563EB` / `#38BDF8` | `fine_grid` / `deep_glow_grid` | 现代无衬线 + 等宽标签 | `snappy` / `capsule_dark` | 3D 空间演示、开发者教程、系统原理 |
| `gallery_white` | `#FFFFFF` / `#16171E` | `#2155E7` / `#7FA2FF` | `clean_hairline` | 瑞士无衬线 + 等宽数字 | `snappy` / `capsule_light` | 极速科技资讯周报、多条目对比清单 |
| `archival_paper` | `#ECEBE8` / `#1B1613` | `#B63319` / `#C29445` | `paper_grain` / `vignette_warm` | 宋体/明朝体 + 学术斜体 | `editorial` / `minimal_low` | 原理科普、历史时间线、知识大赏 |
| `midnight_blueprint` | `#F2F1F1` / `#00030E` | `#235CFA` / `#F5C45A` | `blueprint_grid` / `deep_glow_grid` | 几何粗黑 + 等宽遥测 | `snappy` / `capsule_dark` | 极客炫技、逆向工程、高密 3D 动效秀 |
| `porcelain_jade` | `#F2F6F8` / `#091020` | `#007A5E` / `#2FD4A8` | `soft_radial` | 圆润 UI 字体 (`rounded_cn`) | `playful` / `capsule_light` | 开源软件发布、清透 SaaS 产品 Demo |
| `warm_studio` | `#F3ECDF` / `#1E1A16` | `#8A5605` / `#E3B25A` | `paper_soft` | 圆润标题 + 温润无衬线 | `playful` / `capsule_light` | 手账风教程、生活效率、轻量知识分享 |

---

## 三、 素材占比、实拍封装与真实配乐纪律

1. **自有素材优先 + 克制封装**：用户提供产品实录/实拍时优先导入 `assets/own/`，默认走 `layout: "auto"` + `frame: "auto"`（自动路由 `monitor` / `saas_window` / `browser` + `crop_pct` 裁净任务栏），把外部空间留给精炼标题与批注；严禁为凑时长乱拉无关外网空镜。
2. **外部网页证据克制**：全片 `receipt_ratio` 建议 **≤ 22%**（硬上限 **35%**），优先以 `framed_center` + `browser` 框或局部裁切聚焦核心段落，禁止整页密密麻麻百科铺满屏幕。
3. **真实多段编曲 BGM（严防合成回退）**：
   - 仓内已通过 `scripts/fetch_bgm.py` 在 `assets/audio/custom/` 落盘 **8 首真实 CC-BY 3.0 多段编曲 48kHz 立体声 WAV**（`bgm_clean_minimal` / `bgm_groove_tech` / `bgm_business_pulse` / `bgm_warm_story` / `bgm_cinematic_epic` / `bgm_indie_vibe` / `bgm_phonk_showreel` / `bgm_nudisco_ui`，支持 `--verify-only` 声学校验，渲染时自动输出署名文件 `output/credits.txt`）；
   - 双引擎（`audio.py` 与 `vibe.py`）均优先加载 `assets/audio/custom/`；若本地缺失被迫回退至 `assets/audio/v3/` 合成循环，QA `bgm_real_asset` 将显式告警，交付正式成片前必须补齐真实曲目。
