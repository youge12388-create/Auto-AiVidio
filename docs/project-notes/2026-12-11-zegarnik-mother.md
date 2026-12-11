# 情绪散文片《最痛的爱，都有时差》制作记录

> 日期：2026-12-11 · 项目：`projects/zegarnik_mother`（按仓库规则不入库，仅记录方法）
> 成片：180.47s / 1920×1080 / 30fps / H.264，QA PASS 85 分、0 阻断

## 1. 结构

- 文案 1100 余字，纯配音无出镜（`meta.no_presenter: true`）。
- 34 幕，按语义分幕（不是按句切），每幕 3–9s；换镜 90% 硬切。
- 情绪曲线：符号（缺口圆环）→ 真实质感（雨夜窗、旧书、地坛树影）→ 痛感物件（凉汤、挂断的电话、站台背影）→ 冷雨 → 夕阳回暖 → 落笔成圆。

## 2. 开场钩子（0–7.5s）

四段式，全部为 `ctx.localT` 的纯函数：

| 时间 | 画面 | 技法 |
| :-- | :-- | :-- |
| 0–0.45s | 黑场正中一颗白点心跳 | 亮度按 `sin(t)` 脉冲 |
| 0.45–1.45s | 白点放大成水滴砸向镜头 | `scale` 走 `pow(t,2.6)`，纵向拉伸 |
| 1.45–2.35s | 白闪 + 6px 震动 + 20 道玻璃裂纹 + 150 颗水花 | 裂纹用极坐标伪随机分叉；震动 `exp(-t*7)` 衰减 |
| 2.05–4.6s | 「未完成」砸入，副标“的事，会被记得更久” | 1.18→1 缩放，12px 过冲 |
| 4.3–7.5s | 字碎成 70 颗粒子向上飘散，重组成缺口圆环 | 粒子位置 = 起点 + 方向 × `easeOut` |

要点：钩子必须和第一句语音同义（“未完成”对应“蔡格尼克效应”），不能为了抓人硬塞无关大字。

## 3. 声音链路（豆包不稳定时的可复用流程）

1. 豆包 Seed Audio 对长文本会挂起或返回 `OutputAudioSensitiveContentDetected`，**不要整段一次请求**。
2. 按句切 40–50 字微段，`ThreadPoolExecutor(3)` 并发；单段超时 300s。
3. 音频下载经常 `IncompleteRead`，必须实现**断点续传**：记录已下载字节，下一次带 `Range: bytes=N-`，服务端返回 206 则追加。
4. 段间插 0.26–0.32s 静音，SRT 按累计时长平移后合并。
5. 换配音后不要重做画面：用 `remap_storyboard_timings(old_sb, old_subs, new_subs, ...)` 按字符对齐曲线重映射全部 scene / speech_cues / sfx / media_clips 时间。
6. 切分算法必须**保序去重**：超长句进入逗号级切分前要先清空缓冲区，否则会把同一句重复成两段（本次踩到，p003/p010/p012/p023 重复）。

## 4. 素材策略

- 环境：文生图后端不可用（`no image generation models available`），改为 **Openverse/Wikimedia 真实摄影底图 + 自由画布**。
- 29 张唯一摄影图压在场景下层（`scene.data.bg_photo`，`blur 12–28px`、`brightness .28–.50`），5 幕用真实夜景延时视频（`layout: full` + `z_layer: under_stage`）。
- 摄影底图只提供色块与光影，主体一律由自由画布绘制，避免素材内容不可控。
- 质检口径：真视频 17% / 摄影 83% / 纯代码 0%，符合长片配比。

## 5. 踩坑清单

| 现象 | 根因 | 处理 |
| :-- | :-- | :-- |
| 所有静帧几乎全黑 | `meta.no_presenter` 缺失 + `person` 仍是 `mode: full`，黑色基准视频覆盖舞台 | 同时设置 `meta.no_presenter=true` 与 `person=[{t:0,mode:hidden}]` |
| 某幕不渲染、整屏白 | `M.easeInQuad` 不存在（`KouboCanvas.math` 只有 easeInCubic/easeInOutCubic/easeOutCubic/easeOutExpo/easeOutQuart/easeOutBack） | 换成 `M.easeInCubic` |
| 全身剪影像“只有脚” | 人物组件只画了躯干与双腿，缺手臂 | 重画：头/颈/肩线/躯干/双臂+手掌/分开的双腿+鞋 |
| ambient_bg 让整片发黑 | `ambient_bg` 触发透明舞台，与合成链冲突 | 改用 `scene.data.bg_photo` 内嵌，不用 media_clips |
| edge-tts `--write-subtitles` 输出 0 字节 | CLI 在 `--file` 模式下不写字幕 | 改用 `--text` 或 Python `SubMaker` |
| 静帧亮度普遍 13/255 | 暗房基调 + 多重暗角叠加 | 逐幕测量亮度，纸面场景压 `brightness(.68–.82)`，全片均值控制在 20–45 |

## 6. 质检

- 逐幕自检脚本：每幕中点 `renderAt`，收集 `window.__kouboErrors`、DOM 子节点数、平均亮度，34 幕 0 报错。
- `preflight --strict`：88 分 pass；渲染后 `verify`：85 分 pass，0 阻断。
- 剩余提醒均为审美选择（节奏 11.3 刀/分、SFX 密度 17.3 簇/分）。
