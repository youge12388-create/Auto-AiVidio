# 9 族 108 项剪辑手法原语 → `Auto-AiVidio` 精确实现手册

> **读法说明**：
> - **用量**：三位头部作者每 **10 分钟**出现次数（`小Lin说 / 何同学 / 影视飓风`，来自 `skJack/kelip-edit` 613 分钟统计）。一眼区分**日常主力（用量 ≥ 5）**与**点缀利器（用量 < 1）**——别把点缀当饭吃！
> - **Auto-AiVidio 落地写法**：当前为零模板自由画布引擎，所有画面都在 `storyboard.json`（`scenes[]`、`person[]`、`media_clips[]`、`audio`）与项目级 `scenes.js` 中用 `templates/canvas_kit.js` 实存 API 实现（实存签名只查 `skills/visual-attention/references/canvas-api.md`）；不使用固定模板名、旧版 3D 引擎或未实现的 CSS 令牌。

---

## 一、 `CUT` 切（默认主力，占换镜头 87%–95%）

| 原语 ID | 名称 | 每 10 分钟用量 (林/何/飓) | 何时用 | `Auto-AiVidio` 精确落地写法 |
| :--- | :--- | :---: | :--- | :--- |
| **`CUT.HARD`** | 硬切 | **206.2 / 173.2 / 143.3** | **绝对默认**（87–95% 换镜不加转场） | 相邻 `scenes[]` 首尾无缝衔接，**不写** `enter_transition`（或仅留极短硬切） |
| **`CUT.SCALE`** | 景别突变 | **13.7 / 9.3 / 14.2** | 转折、设问、抖包袱、**盖粗剪接缝** | `person[]` 在切点插入新关键帧切换 `zoom: 1.0 → 1.12..1.15`（或 `full ↔ panel`）；**静音不强加 Whoosh** |
| `CUT.ANGLE` | 换角度 | 0.1 / 1.0 / 2.0 | 多机位实拍切换 | 准备多路自有实拍放 `assets/own/`，用 `media_clips` 按时间码切入 |
| `CUT.JUMP` | 跳切 | 0.1 / 0.0 / 0.1 | 同机位删停顿/口误 | 由 `make_video.py roughcut --apply` 自动生成；若主讲在画面上，建议在接缝用 `CUT.SCALE` 或 B-roll 盖住跳帧 |
| `CUT.MATCH` / `CUT.ACTION` | 匹配/动作剪辑 | 0.0–0.2 | 视觉锚点/运动连续衔接 | 眼位锁死蒙太奇（多素材核心锚点同坐标对齐），或在 `scenes.js` 里让共享锚点图形跨幕保持同一屏幕坐标；`media_clips` 可按 `box_keys` 对齐 |

---

## 二、 `TRN` 转场（严格克制：仅占换镜 5%–13%）

> 优先级服从 `docs/motion-grammar.md`：自由画布内部空间无缝变形（P1）> `camera_pan`（P2）> `curtain_up` / `radial_wipe`（P3）> `fade`（P4）。严禁滥用！

| 原语 ID | 名称 | 每 10 分钟用量 (林/何/飓) | 何时用 | `Auto-AiVidio` 精确落地写法 |
| :--- | :--- | :---: | :--- | :--- |
| **`TRN.DISSOLVE`** | 叠化 | **6.3 / 5.3 / 1.2** | 舒缓过渡、历史回溯、柔和收尾 | `scene.enter_transition: {"kind": "fade", "dur_ms": 220}` |
| **`TRN.DIP`** | 过黑过白 | **0.9 / 5.7 / 2.8** | 大段落呼吸停顿（何同学常用） | `scenes.js` 自绘暗/亮撞色章节扉页 + `curtain_up` 明暗幕布翻转，前置 `0.45s` 气口 |
| **`TRN.ZOOM`** | 缩放穿越 | **1.5 / 5.3 / 1.1** | 进入机制深层、从界面推进细节 | `scenes.js` 内自由画布空间推进（按 `ctx.cueRaw` 卡词停稳），或 `media_clips[].box_keys`（`inout_cubic`）聚焦到细节；真 3D 用原生 Canvas/WebGL 自建 |
| **`TRN.SLIDE`** | 推移 | **1.5 / 4.3 / 0.5** | 并列主题推进、同空间换页 | `scene.enter_transition: {"kind": "camera_pan", "dur_ms": 550}` 或 `curtain_up` |
| **`TRN.SCREEN`** | 屏中屏 | **0.6 / 4.5 / 0.8** | 推进设备屏幕变全屏，或从全屏拉出设备框 | `media_clips[].box_keys` 在 `device_phone` / `monitor` 画框与大画框间平滑插值，或 `ctx.uiCleanCloseup` / `ctx.realUIStage` 自绘设备框 |
| `TRN.WIPE` | 划像 | 0.2 / 1.2 / 0.4 | 大章节明暗翻转、多皮肤切换 | `scene.enter_transition: {"kind": "radial_wipe", "origin": [0.82, 0.12], "dur_ms": 400}` |
| `TRN.MORPH` | 形变 | 0.1 / 1.6 / 0.1 | 共享卡片/比例焦点无缝切换 | `scene.enter_transition: {"kind": "shared_morph", "dur_ms": 380}`，或 `scenes.js` 在同一坐标系内连续变形 |
| `TRN.FLIP` | 翻转翻页 | 0.1 / 0.4 / 0.1 | 误区文字 → 真相实拍 3D 翻牌 | `ctx.strikeFlip({ mode: "flip3d", progress, front, back })`（`progress` 挂词走 `ctx.cueRaw`） |
| `TRN.BLUR` / `TRN.FLASH` / `TRN.WHIP` / `TRN.GLITCH` / `TRN.LIGHT` | 失焦/闪白/甩镜/故障/漏光 | 0.1–1.7 | 极低频高能点缀（全片高能 `≤ 0.3–0.8 次/分`） | `scenes.js` 用 CSS filter / clip-path / SVG 自绘克制的失焦、甩镜或故障闪动；**严禁刺眼高频闪白与无意义震屏** |
| `TRN.SHAPE` / `TRN.BRIDGE` / `TRN.OCCLUDE` | 色块/符号桥接/遮挡 | 0.1–1.4 | 章节强视觉分割 | `scenes.js` 自绘剪影/符号桥接层，配合 `curtain_up` 或硬切 |

---

## 三、 `CAM` 后期运镜（静图/截图绝不干放）

| 原语 ID | 名称 | 每 10 分钟用量 (林/何/飓) | 何时用 | `Auto-AiVidio` 精确落地写法 |
| :--- | :--- | :---: | :--- | :--- |
| **`CAM.PAN`** | 平移 | **2.7 / 7.5 / 0.8** | 长截图、宽图谱、时间轴横/纵巡游 | `scenes.js` 超画幅内容配合 `ctx.directedCamera` 平移到位停稳，或 `media_clips` 的 `box_keys` / `crop_pct` 平移；长柱图用 `ctx.chartTrackTour` |
| **`CAM.PUSH` / `CAM.PULL`** | 缓推 / 退开 | **0.5 / 2.3 / 0.4** | **所有静图/网页截图默认必须微推** | `media_clips` 静图自动启用 PIL 浮点亚像素推镜（默认 `kb_rate: 0.008`，上限 `0.02`，含推镜总放大硬限 `≤ 1.25×`）；自由画布内不加无目标慢推 |
| **`CAM.FOCUS`** | 定点推近 | **1.2 / 2.2 / 0.6** | 证据截图高亮某行、录屏聚焦操作按钮 | `ctx.cursorFocusZoom` / `ctx.uiSpotlightCrop` / `ctx.uiSliceRelay`（真放大到手机直读），或 `media_clips[].box_keys` + `crop_pct` |
| **`CAM.PERSPECTIVE` / `CAM.ROTATE`** | 透视倾斜 / 旋转 | **1.4 / 0.8 / 0.2** | 网页截图卡片化、3D 架构斜置 | `scenes.js` 自绘 CSS 3D 透视层或倾斜材质卡（`transform: perspective(...) rotateX/rotateZ(...)`）；`ctx.camera` 支持 `tiltX`/`tiltY`/`rotate` |
| `CAM.TRACK` | 跟随 | 0.0 / 1.2 / 0.8 | 跟随光标操作或运动节点 | 横屏界面用 `ctx.cursorFocusZoom` 紧跟光标与聚焦区；自由画布节点可用 `ctx.directedCamera` 沿节点坐标停稳 |
| `CAM.SHAKE` / `CAM.PULSE` / `CAM.PARALLAX` | 震屏 / 脉冲 / 2.5D 视差 | 0.0–0.1 | 极克制（禁止滥用震屏）；多层次视差开场 | `scenes.js` 用 `ctx.el` 分层绘制远中近景并按 `ctx.localT` 确定位移差；震屏严格禁用无意义触发 |

---

## 四、 `LAY` 版式（分辨率感知自适应画框 × 四态人像）

| 原语 ID | 名称 | `Auto-AiVidio` 精确落地写法 |
| :--- | :--- | :--- |
| **`LAY.FULL`** | 回到全屏 | `person(mode="full")`（主讲整屏）或原生 `≥1080p` 实拍 `media_clips(allow_fullbleed=true)` |
| **`LAY.PIP`** | 画中画 / 侧舱伴讲 | `person(mode="panel")`（左侧高定主讲舱，适合深度伴讲）或 `person(mode="pip")`（固定单角不乱跳，小Lin说留窗率 ~24%） |
| **`LAY.SPLIT`** | 并排对比 | `scenes.js` 自绘双栏自由构图，或 `media_clips(layout="split_left"/"split_right")`；真界面逐行对比用 `ctx.uiSliceRelay` |
| **`LAY.GRID`** | 宫格 / 贴片墙 | `scenes.js` 自绘网格/贴片墙，真实图片/视频用 `media_clips` 接入（注意反限流：勿堆砌他人视频截图墙） |
| **`LAY.CARD`** | 卡片浮层 | **`media_clips` + `scene.layer: "media_sandwich"`**（画框 `24%–46%` 面积带 + `stage_fg` 前景批注/胶囊，放大 `≤ 1.25×`） |
| **`LAY.RECEDE`** | 退位让位 | `media_clips[].box_keys` 画框缩移让位给右侧清单，或 `scenes.js` 自绘布局按词位移 |
| **`LAY.DEVICE`** | 设备框 | `media_clips(frame="monitor"|"saas_window"|"browser"|"device_phone")`（**竖屏录屏/竖图自动路由 `device_phone`**，禁用左右模糊充数），或 `ctx.realUIStage` 自绘设备壳 |
| **`LAY.CUTOUT`** | 抠像合成 / 字在人后 | `scene.layer: "ar_sandwich"` 配合 `ctx.pass === "back"/"front"` 在真人前后分层绘制；无人物时可用透明 PNG 素材层叠 |

---

## 五、 `TXT` 文字（区分画面自带字 vs 独立词锚点叠字）

> **核心纪律**：后期叠字必须挂具体词且停留 **`≥ 1.0s`（中位 `3.1–3.4s`）**；画面自带字与左下角 `source_note` 算 `base` 画面本身，不占叠字配额；底部字幕严禁原样抄进主舞台大框！

| 原语 ID | 名称 | 每 10 分钟用量 (林/何/飓) | `Auto-AiVidio` 精确落地写法 |
| :--- | :--- | :---: | :--- |
| **`TXT.DEFINE`** | 名词解释卡 | **12.4 / 0.4 / 0.2** | `scenes.js` 自绘词条 + 英文小字 + 一行释义（`ctx.el` + `ctx.cueRaw(..., { finishAt: true })` 卡词落定） |
| **`TXT.LABEL`** | 标注文字 | **8.5 / 7.0 / 2.1** | `media_sandwich` 前景层按 `ctx.mediaBox` 精确避让画框，自绘框内胶囊或框外引线标注 |
| **`TXT.TITLE`** | 标题章节卡 | **7.0 / 0.8 / 1.2** | `scenes.js` 中心大标题或暗/亮章节扉页 + `enter_transition` 明暗翻转 |
| **`TXT.NUMBER`** | 数字强调 | **6.4 / 7.7 / 1.5** | `scenes.js` 大数字按 `ctx.cueRaw` 滚停到终值（`font-variant-numeric: tabular-nums` + 超粗字阶），配 `KC.settle` 无过冲落定 |
| **`TXT.LIST`** | 要点逐条 | **6.3 / 0.8 / 0.0** | `scenes.js` 清单纯净排版，按 `ctx.cueRaw` 或 `ctx.stagePhase` 逐条高亮；参数行用 `ctx.uiSliceRelay` |
| **`TXT.KEYWORD`** | 关键词强调 | **5.6 / 1.9 / 0.2** | 中心大字卡词落定（`ctx.el` + `ctx.cueRaw` + `KC.settle`）；字幕单字染色用 `meta.subtitle.accent_words` |
| **`TXT.BIGTYPE`** | 背景巨字 | **3.6 / 1.3 / 0.3** | `scenes.js` 用超大低对比排版字或 SVG 文字作为底层气氛，主体信息保持独立清晰层 |
| **`TXT.LOWER_THIRD`** | 人名条 | **1.2 / 0.4 / 1.6** | `scenes.js` 自绘底部身份条胶囊，按 `ctx.mediaBox` 避开主体与底部字幕 |
| **`TXT.QUOTE`** | 引语卡 | **0.5 / 1.3 / 0.2** | `scenes.js` 自绘引语卡，或真网页证据截图 + 画框与 `source_note` |
| **`TXT.SOURCE`** | 来源注释 | **0.0 / 2.1 / 1.8** | 所有外部实拍/截图/数据镜在 `scenes.js` 或 `media_clips` 标注左下角灰色来源注释（`scene.data.source_note` 或自绘节点） |
| `TXT.ASIDE` / `TXT.SUBTITLE` | 吐槽小字 / 字幕样式 | 0.1–0.3 | `meta.subtitle.style`（`capsule_dark` / `capsule_light` / `minimal_low`）；吐槽气泡用 `scenes.js` 自绘气泡胶囊 |

---

## 六、 `GFX` 图形（自由画布自绘 + 原生 Canvas/WebGL）

| 原语 ID | 名称 | 每 10 分钟用量 (林/何/飓) | `Auto-AiVidio` 精确落地写法 |
| :--- | :--- | :---: | :--- |
| **`GFX.BUILD`** | 分步揭示 | **12.0 / 3.2 / 0.4** | **最核心防 PPT 招式！** 在 `scenes.js` 中用 `ctx.cueRaw` / `ctx.stagePhase` 让同一张图按挂靠词逐步生长（每 1.5–2.5s 生长一步，保留前面元素） |
| **`GFX.CHART`** | 图表 | **11.5 / 7.6 / 1.1** | `scenes.js` 用 SVG/Canvas/HTML 自绘柱图、折线、对比条；多组柱图/长表逐项讲解用 `ctx.chartTrackTour` |
| **`GFX.HIGHLIGHT`** | 标记强调 | **5.8 / 11.1 / 2.0** | `make_video.py capture --highlight "<CSS选择器>"` 拍真网页高亮；自由画布用 `ctx.uiSpotlightCrop` / `ctx.strikeFlip` 自绘圈选高亮或红线 |
| **`GFX.DIAGRAM`** | 示意图 | **7.3 / 1.3 / 0.2** | `scenes.js` 自绘流程图、树状图、剖面、关系网；超画幅用 `ctx.directedCamera` 按词聚焦 |
| **`GFX.MAP`** | 地图 | **4.6 / 0.8 / 0.0** | `scenes.js` 用 SVG path 绘制地图/航线/节点，按 `ctx.localT` 与 `ctx.cueRaw` 确定性推进（无外部令牌） |
| **`GFX.SPEC`** | 参数信息卡 | **4.1 / 2.6 / 1.7** | `scenes.js` 自绘参数卡/三列指标，数字与口播严格一致；真界面对比用 `ctx.uiSliceRelay` |
| **`GFX.DIM`** | 压暗旁支 | **3.1 / 0.4 / 0.1** | `scenes.js` 根据当前焦点给非焦点项降透明度；局部压暗用 `ctx.spotlight` 或 `ctx.chartTrackTour` 遮罩 |
| **`GFX.TIMELINE`** | 时间轴 | **2.6 / 0.3 / 0.1** | `scenes.js` 自绘时间轴刻度与节点，按词逐个点亮并配短音效 |
| **`GFX.UI`** | 界面演示 | **1.4 / 3.5 / 1.6** | 真界面走横屏六招聚焦：`ctx.uiSliceRelay` / `ctx.cursorFocusZoom` / `ctx.uiCardPullout` / `ctx.uiCleanCloseup` / `ctx.uiSpotlightCrop` / `ctx.chartTrackTour` |
| **`GFX.ICON`** | 图标贴纸 | **1.9 / 2.7 / 1.2** | `scenes.js` 用 `ctx.svg` 自绘矢量图标（**禁用系统 emoji 当图标**，无头 Chrome 易缩水失调） |
| **`GFX.3D`** | 3D 模型 | **0.4 / 4.4 / 0.3** | `scenes.js` 用原生 Canvas/WebGL/Three.js 自建 3D 场景，或接入外部预渲染 3D 素材进 `media_clips` |
| `GFX.MAGNIFY` / `GFX.PROGRESS` / `GFX.SILHOUETTE` | 局部放大 / 进度导航 / 剪影 | 0.1–0.8 | 局部放大用 `ctx.uiSpotlightCrop` / `ctx.cursorFocusZoom` / `media_clips` 裁切特写；进度用 `ctx.persistentLoopBar`；剪影用 `ctx.svg` 自绘 |

---

## 七、 `TIME` / `FX` / `AUD` 时间、质感与声音

- **`TIME`（时间）**：
  - 口播整体提速（1.03–1.10×）：**必须在规划前**只对人声（`atempo`）、原片与时间轴提速，严禁成品渲染后再变速；
  - B-roll `media_clips` 支持通过 `trim_start` / `trim_end` 精准截取高光片段（先抽帧确认画面再定入出点）。
- **`FX`（画面效果，用量 `FX.GRADE 7.1` / `FX.RETRO 5.9` / `FX.BLUR 2.3` / `FX.VIGNETTE 2.2` / `FX.LIGHT 4.9`）**：
  - 历史/复古回溯：在 `scenes.js` 里自由设定纸张纹理、胶片颗粒、低饱和色阶或暗角（静态纹理烤图，禁逐帧 `feTurbulence`）；
  - 聚焦虚化氛围底：`media_clips(layout="ambient_bg")` 强制 `blur ≥ 10` + 极性压暗/白纱；
  - 光效与暗角：`scenes.js` 用 SVG 渐变/遮罩自绘丁达尔光、柔光或暗角；全片严格遵守 60-30-10 单强调色，零硬编码霓虹杂色。
- **`AUD`（声音节奏，完整细则见 `skills/sound/SKILL.md`）**：
  - 44 槽全实录 Foley + 12 项峰值对齐 `audio.RECIPES`（`align: "peak"`, `lead_ms: -5..-47ms`）+ 17 首真实多段 BGM + 40ms 前瞻气口闪避；
  - **剪辑微法则**：① **切回主讲人默认不加音效**；② **从主讲切出进重磅证据/图表给清晰引导音**；③ **金句与模仿对白设 `scene.sfx_silence: true`**；④ **框内 `<1s` 快切禁用 Whoosh，强制降级 `micro_tick`**。
