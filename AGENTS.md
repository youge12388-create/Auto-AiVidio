# auto-viedio（koubo）全局协作与路由总纲

本仓库是**零模板自由画布口播视频生产线**，当前唯一活跃主引擎为 [make_video.py](make_video.py)（23 个子命令，运行 `.venv\Scripts\python.exe make_video.py -h` 查全表；运行时舞台为 `templates/canvas_stage.html` + `templates/canvas_kit.js`）。

> **单一真相源原则（Single Source of Truth）**
> 1. 实存能力与参数以代码及 CLI 帮助为准，严禁凭记忆调用不存在的引擎、子命令或 `ctx.*` 方法。
> 2. 数值红线与机械校验（实拍占比/段数/22s 空窗、放大 ≤1.25×、防复用、禁伪动态、DOM 叠字/裁切/手机可读性、4fps 光流法医、9 项音频门禁）已下沉到 `preflight`、`accept`、`sound polish`——**不背诵数值，以门禁报错为准，报错即修**。
> 3. 全片型默认强制实拍保底（含 `pure_motion`）；**仅当用户本人明确批准**并写入 `meta.broll_waiver: {approved_by_user: true, reason: ">=6字"}` 时方可豁免。

---

## 一、核心哲学：注意力获取与留存（Attention First）

一切视听与剪辑决策服从两个第一性判据：
1. **持续降低观看认知门槛**：消除视觉寻址成本（手机端直读聚焦、单一中心落点与清场、稳态阅读窗）与心理脑补成本（强制贴题实拍 B-roll 落地、具象物理转译、声画词级同步与动画先行）。
2. **持续消除审美疲劳与枯燥感**：拒绝模板化卡片墙、机械翻页 PPT 与重复招式轰炸；通过构图变奏、明暗极性切换、真实画面换气、新素材增量与克制的峰值音效维持观看趣味与推进感。

> 所有工程门禁与制作技法均为上述两项判据的执行手段，而非形式指标。

---

## 二、两条不可妥协的人机协作边界

### 1. 双硬停人工拍板（严禁偷跑）
| 阶段 | 必须停下交给用户什么 | 绝不允许的偷跑行为 |
| :--- | :--- | :--- |
| **Step 0（仅纯文案起步）** | 100% 原样保留逐字稿 + 每句句首加括号动画指令（动画先行 / 中心落点 / 清场手感） | 跳过直接生成分镜或只给提纲 |
| **闸口 1（动工制作前）** | 已校验的导演画面稿 + 2–3 套风格迥异的原创概念样图（`output/style_preview.jpg`）+ 剪辑与音乐方向，用 `ask_question` 停下等拍板 | 未获确认直接写全片 `scenes.js` 或开始渲染 |
| **闸口 2（正式渲染前）** | 通过 `preflight --strict`、`accept --strict` 与画后 `sound polish --strict` 后的 `output/contact_sheet.jpg` + 3–5 行大白话声音摘要，停下等批准 | 同一轮顺手调 `render` |

- **豁免判定**：“文案/画面你自由发挥、高级感拉满” = 创意委托，**必须走完上述停顿**；仅用户原话明确写“跳过确认 / 不用发预览 / 直接渲染出片”时，才允许免停并加 `--skip-gate`。

### 2. 对用户说大白话、极简路径交付
- **面向用户**：用直白中文解释“画面长什么样、为什么这么切、声音怎么配”，绝不输出终端命令、参数开关、英文代号或内部过程文件名（除非用户主动索要）。
- **交付路径只给核心文件**：定调只给 `output/style_preview.jpg`；验收只给 `output/contact_sheet.jpg`；成片默认只给 `output/final.mp4`（引擎自动归档到 `output/finished_videos/`；用户要进剪映二次精修时再补草稿路径）。

---

## 三、铁律级工程底线（3 条代码防踩坑）
1. **100% 确定性渲染**：`scenes.js` 必须是 `ctx.localT` / `ctx.t` 的纯函数，禁用 `setTimeout`、`setInterval`、`requestAnimationFrame` 累加状态与 `Date.now()`。
2. **纯配音无出镜双开关**：无真人出镜项目必须同时设 `meta.no_presenter: true` 且 `person: [{t: 0, mode: "hidden"}]`（漏其一会导致黑色底片遮盖舞台）。
3. **读口播用轻量入口**：看文案用 `make_video.py brief` 或 `subtitles.json`，不整读大体积词级 `transcript.json`。

---

## 四、技能按需路由（Progressive Disclosure）

按当前任务阶段只加载对应 Skill，不跨职责重复猜规则：

| 当前要做什么 | 立即读取的 Skill |
| :--- | :--- |
| 从零做一条完整口播片（建基 → 画面稿 → 概念图 → 制作 → 预审 → 渲染交付） | `skills/auto-aividio/SKILL.md` |
| 决定什么时候切、挂哪个词、选哪套头部节奏、留白句或掩盖粗剪接缝 | `skills/editing-craft/SKILL.md` |
| 构思反 PPT 画面、动画先行与中心落点、横屏界面六招聚焦、或编写 `scenes.js` | `skills/visual-attention/SKILL.md` |
| 画面定型后配音效、选真实 BGM、排查音频门禁或抽听局部混音 | `skills/sound/SKILL.md` |
| 快速验证规则/审美改动（6–9s 带声小样，不碰主仓） | 本机全局 `koubo-quicktest` |
