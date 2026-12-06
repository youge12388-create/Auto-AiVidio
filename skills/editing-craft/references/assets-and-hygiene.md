# 素材配方、双语检索、后期加工、MotionFace 与合规避坑手册

> 融合 `skJack/kelip-edit`（11,591 段头部素材统计与实战踩坑）与 `Auto-AiVidio`（自有优先 / 自适应画框 `≤1.25×` / SHA-256 台账 / 2× DPI 网页实拍）。

---

## 一、 核心认知：整屏素材“意思到了就行”，叠层素材“必须精确”

| 画面层 | 精确同一实体 (`MT.EXACT`) | 泛指相关场景 (`MT.SCENE`) | 同类示例 (`MT.INSTANCE`) | 比喻 / 玩梗 (`MT.METAPHOR`) | 实战结论 |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **整屏素材镜头**（小Lin / 何 / 飓风） | 29% / 36% / 21% | **41% / 22% / 39%** | 12% / 24% / 19% | 12% / 6% / 4% | 讲“消费者困惑”给商场货架空镜即可；**点名产品/人物/新闻才按名字找本尊**（仅占 16%–35%） |
| **叠加元素**（字/图/表/标） | **70% / 64% / 59%** | 9% / 8% / 5% | 9% / 15% / 9% | 8% / 9% / 12% | 叠上去的数字、名字、型号、图表、引文**必须 100% 精准对准口播原话** |

---

## 二、 素材来源与 `Auto-AiVidio` 获取路由表

| 需求类型 (`make`) | `Auto-AiVidio` 优先落地渠道 | 后期加工标配（绝不干放） | 注意事项 |
| :--- | :--- | :--- | :--- |
| **自有实拍/录屏** (`MK.SELF` / `MK.SCREEN`) | `make_video.py match --own-dir "<目录>"` 导入 `assets/own/` | `frame: "saas_window"` / `"monitor"` / `"device_phone"` + `crop_pct` 裁净任务栏 + `box_keys` 聚焦操作区 | **最高优先级**；竖屏录屏自动进 `device_phone` |
| **自制示意动画/图表** (`MK.MOTION` / `MK.CHART`) | 64 套共享舞台原语 + `custom_stage.js` 插件（仅读 `--t-*` 令牌） | `beats` / `reveal_at` 分步生长 + 末端打点标数值 + 左下角 `source_note` | 小Lin说叠加元素 78% 靠代码；严禁超过三层混合制纯代码红线（长片 ≤55%、短片 ≤60%） |
| **真实网页/社媒证据** (`MK.WEB` / `MK.SOCIAL`) | `make_video.py capture projects/<name> --url "<URL>" --highlight "<选择器>"`（2× DPI） | `framed_media_callout`（`browser` 框）+ 亚像素慢推 `0.8%/s` + 左下角 `source_note` | 全片网页证据建议 ≤22%（硬上限 35%）；陌生人头像昵称必打码 |
| **官方宣传片 / 新闻片** (`MK.OFFICIAL` / `MK.NEWS_VIDEO`) | `make_video.py stock projects/<name> --ytdlp-url "<URL>" --start-sec A --end-sec B` | 原样放进 `framed_center` / `monitor` 框（或原生 1080p `allow_fullbleed: true`）+ 左下 `source_note` | **写裁剪入出点前必须抽帧确认该秒画面内容**；严格控制短引用 |
| **免版权实拍空镜** (`MK.STOCK`) | 本地共享池 `assets/broll_library/` → Pexels/Pixabay → 免 Key Wikimedia/Openverse/NASA/Archive | `layout: "auto"`, `frame: "auto"`（`24%–46%` 面积带，放大 `≤ 1.25×`），静图自动 PIL 亚像素慢推 | 严禁静图冒充 `media_type: "video"`；SHA-256 台账拦截同片重复 |
| **3D 渲染与空间画面** (`MK.CG`) | `templates/koubo_3d.js` 6 套 WebGL 原语或整段走 **`vibe.py` + `vibe_kit.js`** | 60fps 确定性锁帧 + 主题令牌联动 | 何同学讲结构/零件高发利器 |
| **梗图 / AI 图 / 影视短片** (`MK.MEME` / `MK.AI` / `MK.FILM`) | 优先用 AI 出图或自制图形替代高版权风险影视片段 | AI 图标注「AI 生成」；梗图进 `editorial_float` 轻拍立得框，停留 1.2–2.0s | 影视切片版权风险最高，仅限 2–3s 极短引用，能换则换 |

### 中英双语检索词公式
- **点名实体（本尊）**：`名字 + 事件 + 年份 / 型号`，中英各一组（如 `特朗普 空军一号 采访 / Trump Air Force One interview`、`iPhone 17 发布会 / Apple iPhone 17 keynote`）；
- **泛指场景（空镜）**：`场景 + 景别或动作`（如 `工厂 流水线 近景 / factory assembly line close-up`、`城市 夜景 延时 / city night traffic aerial timelapse`）；
- **加质感词提纯**：`drone aerial`、`macro close-up`、`slow motion`、`studio lighting`、`file footage`。

---

## 三、 `edit_plan.json` 五层写法与 `assets-todo.md` 规范

执行 `make_video.py editplan resolve` 时，`edit_plan.json` 挂在**口播原话的词**上而非写死秒数（粗剪重跑即自动重对齐）：

| 层 (`layer`) | 职责 | 关键字段 | 映射到 `storyboard.json` |
| :--- | :--- | :--- | :--- |
| **`base`** | 整屏画面（主讲整屏 `host: true` / 整屏素材 / 主舞台原语） | `at`（或 `at_time`）、`prim`（默认 `CUT.HARD`）、`content[]`、`template`（可选）、`show`、`has_text`、`asset`、`why` | `scenes[]` + `media_clips[]` + `person(mode="full")` |
| **`overlay`** | 不换整屏时跟词出现的字、数字、标注、高亮、分步新元素 | `at`、`prim`（`TXT.*`/`GFX.*`）、`until`（`"cut"` / 词）或 `hold`、`keep_over_cut`、`why` | 原语内时间锚点（`beats` / `reveal_at` / `counter`）或 `framed_media_callout` 前景胶囊 |
| **`host`** | 主讲人小窗/侧舱状态变化（状态持续到下次 `host` 事件） | `at`（或 `with`）、`state`（`pip` / `side` / `hidden`） | `person[]` 关键帧（`pip` / `panel` / `hidden`） |
| **`camera`** | 对当前画面的推拉摇聚焦（运镜结束须离下一刀 ≥ 0.5s） | `at`、`prim`（`CAM.*`）、`dur`（默认 0.8s） | `person[].zoom`（Punch Zoom）或 `media_clips[].box_keys` / `kb_rate` |
| **`sound`** | 跟随某刀的微音效（切回主讲默认不写） | `with`（目标事件 ID）、`offset_ms`、`sfx_recipe` / `show` | `audio.sfx_cues[]`（走 `align: "peak"` + `lead_ms`） |

- **必写项**：
  1. **开头第一镜**：挂在第一个词上（或 `at_time: 0`），不加静音片头；
  2. **故意不剪的句子 `no_edit`**：`[{"at": "原话片段", "why": "陪衬句，重复上一句"}]`，让克制留白可审阅；
  3. **每刀必写 `why`**：写明句子语义类型与依据（如「转折句：切回主讲（小Lin说转折 43%↑）」），杜绝为剪而剪；
  4. **粗剪接缝对齐**：`editplan resolve` 提示的裸露接缝，用 `"at_time": <接缝秒数>` 精准对齐那一帧。

---

## 四、 借鉴 MotionFace 动效的 4 步实操法

1. **按“叙事用途”找动作，不按长相找**：到 [Motion Face 广场](https://motionface.cc/?view=plaza) 按口播功能搜索（如“一分为二拆分类”“先报两数再显倍数”“破除误读盖红章”“沿线节点巡游”“追踪榜单行排名”“工程目录展开”“局部推近操作界面”）；
2. **只学动作编排，不搬画面与配色**：用一句动作脚本写入 `asset.recipe`（如“字幕不动，画框推向右侧参数滑轨后停住供阅读”），彻底弃用原作品配色；
3. **落到 `Auto-AiVidio` 令牌与原语**：优先复用 7 大五轴语法原语，确需定制时写轻量 `custom_stage.js`（100% 读 `--t-*` 令牌），入场/停留/退场帧号严格取本期 `edit_plan.resolved.json`；
4. **审片必看三帧**：挂靠词到来帧、动作到位定格帧、切往下一刀衔接帧。

---

## 五、 上线前 8 条血泪避坑与合规自查清单

1. **反平台“复制他人素材”限流**：他人视频只做极短引用；整段搬运、大图连放或几十张截图墙（占比接近 ~1/3）极易触发平台限流——讲别人案例时**优先用我们的舞台原语结构化重绘**（名字、结论与数据照写）；
2. **截图数字与口播严格一致**：截图/看板/仪表盘上露出的数字（天数、金额、排名、百分比）若与口播对不上，立即裁掉、打码或在画面注明口径差异；
3. **隐私与内部信息零泄露**：陌生人头像昵称、聊天记录、个人健康/成绩、未公开内部后台与同事画面一律打码或裁净；
4. **开头直入正文**：不加独立封面片头、不加静音字卡、不加空白等待（封面单独导出，不进成片时间线）；
5. **排版与渲染物理防呆**：
   - 标题/印章/徽标加防折行与 `minWidth` 校验，严禁文字冲出卡片或红章折成两行；
   - 大字号标题留足行高，避免上下行笔画碰撞；浅底一律深字，白字仅放深色标签/暗场；
   - 背景材质颗粒烤成静态纹理，严禁逐帧 `feTurbulence` 拖垮渲染；
   - 严禁使用系统 emoji 充当核心图标（无头 Chrome 渲染易缩水失调），统一用 SVG/字母/数字；
   - 字幕中英之间留空格、按语义与停顿断行不拆词、指代 AI 模型用「它」不用「他」；
6. **主讲人画质与接缝**：非必要不把主讲摄像头放大超清上限（Punch Zoom 克制在 `1.12–1.15×`），粗剪接缝处严格在接缝帧覆盖，不差帧露跳；
7. **放大与画框红线（融合 Auto-AiVidio 铁律）**：非 `ambient_bg` 媒体严禁放大超过 `1.25×`；竖图/竖屏进横屏一律进 `device_phone`，严禁左右拉糊模糊充数；
8. **先出 1 分钟样片 / 接触表确认**：长片先渲染预览接触表（`preflight --strict` + `editplan check`）确认节奏与画风无误，再批准渲染全片。
