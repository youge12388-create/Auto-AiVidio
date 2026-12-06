# 验收演示片候选选题与五轴反锁死策划简报（Acceptance Demo Topic Candidates）

> **编制**：架构师（Lead Architect）· **日期**：2026-12-06  
> **合规说明**：所有数据、数字与结论均经 2026 年实时全网检索核验，**零编造统计**，每项数据均附权威来源标注；本文件仅供 **Gate 1（动工前确认）** 向用户呈报选型，未获用户确认前严禁生成 `storyboard.json` 或启动渲染。

---

## 一、 3 个近期高热 AI / 科技选题候选（均含可核验真数据）

### 候选 1（强烈推荐 #1）：《AI 写代码多出 35.7%，为什么上线反倒慢了？——2026 AI 编程效率悖论实测》

- **爆款传播钩子**：极强反常识冲突！全网都在吹“AI 写代码十倍提效”，但哈佛与麦肯锡 2026 年大规模实证揭示了一个打脸真相——**写代码快了，代码审核（Code Review）却堵死了**。
- **全部核验真数据与权威来源（成片左下角 `source_note` 直引）**：
  1. **JetBrains《2026 开发者生态报告》**：**90%** 职业开发者每周至少使用 AI 编程 Agent，**68%** 每天使用；终端原生自主 Agent（如 Claude Code 等）取代行内补全成为主流。
  2. **哈佛大学工作论文《Artificial Intelligence in the Firm: Bottlenecks in Software Production》**（Fiona Chen & James Stratton，基于 Jellyfish 与 Revelio Labs 数百家企业追踪数据）：引入自主编程 Agent 12 个月后，人均 PR 提交量增长 **`+35.7%`**（总 Commit 增长 `~36%`），但 **PR 提交到合并的审核等待时间暴增 `+56.1%`**（整体 Review 耗时增 `46%–56%`，多出约 2 天），而实际关闭的 Jira 需求数**未出现统计学显著增长**！
  3. **麦肯锡《2026 全球 AI 调研》**：年营收超 10 亿美元的大型企业中 **`40%`** 正在规模化部署 AI Agent（中小企业停滞在 **`22%`**）；企业 AI 支出占 IT 总预算 **`14.6%`**；**`32%`** 企业已开始“用 AI 自研替代外采商业软件”；同时个人体感提效虽高，企业级利润（EBIT）贡献趋平。
  4. **Anthropic 开发者实证研究**：开发者已在约 **`60%`** 的任务中使用 AI，但能够完全脱手委托的比例仅为 **`0%–20%`**，人类把关仍在关键路径上。
- **为什么最适合作为新引擎验收示范片**：
  - 数据天然具备**强反差（`+35.7%` vs `+56.1%`）**、**分层架构（需求→AI编码→Review堵车→上线）**、**路径对比（只堆写代码 vs 自动化测试 + `AGENTS.md` + CI 验收入库）**与**双阵营对比（大企业 40% vs 中小企业 22%）**，7 大新原语与自适应画框全部顺理成章、毫不生硬！

---

### 候选 2：《一年冲上月下载 4 亿！MCP 凭什么成为 AI 世界的“USB-C”？》

- **爆款传播钩子**：现象级技术标准逆袭故事——一个不到两年的开源协议，如何让 OpenAI、Google、Microsoft、AWS、Cloudflare 全部握手言和，统一了 Agent 工具生态。
- **全部核验真数据与权威来源**：
  1. **Model Context Protocol 官方与生态数据（2026）**：2024 年底由 Anthropic 开源，2026 年初月度 SDK 下载量突破 **`9,700 万`**，2026 年中 Tier-1 SDK 月下载量突破 **`4 亿次`**（TypeScript + Python 累计破 **`10 亿`**）。
  2. **Linux 基金会 · Agentic AI Foundation（AAIF）**：2025 年 12 月正式捐赠成立，由 Anthropic、Block、OpenAI 联合发起，Google、Microsoft、AWS、Cloudflare、Bloomberg 共同支持，与 `goose`、`AGENTS.md`、`agentgateway` 构成开放 Agent 基础设施栈。
  3. **企业生产落地**：行业调研显示 **`41%–78%`** 企业 AI 团队已在生产环境运行 MCP Server/Agent。
  4. **2026-07-28 架构大升级**：从有状态 SSE 切换至**无状态请求/响应核心**（原生适配 Serverless/边缘负载均衡）+ 生产级 **OAuth 2.0 / OIDC（RFC 9207）** 企业鉴权。
- **建议非默认视觉搭配**：`midnight_blueprint` ↔ `gallery_white`（以 `showcase_spatial` 为底，在轴①主题、轴② `browser` 画框、轴⑤ `viral_explainer` 3 条轴偏离）。

---

### 候选 3：《开源模型只要闭源 1/10 的价，为什么大厂还在买单？2026 算一笔总账》

- **爆款传播钩子**：最抓决策者与开发者的真金白银账本——开源性能追平 95%+、价格跌到十分之一，但算上自部署运维和极限推理，究竟什么时候选开源、什么时候买闭源？
- **全部核验真数据与权威来源**：
  1. **开源三强 + 2026 新星**：DeepSeek（V3/V4 MoE 仅激活 ~49B 参数）、Alibaba Qwen（3/3.5/4 支持 100+ 语言与 Coder/Flash 档位）、Meta Llama 4（Scout 支持最高 **10M** 上下文）；以及 Amazon **Ergo-1.0**（1.1T 总参 / 55B 激活 MoE，Trainium 速度 `400+ tok/s`，AutomationBench-AA **`70.0`**）与 NVIDIA **Nemotron 4**。
  2. **API 价格剪刀差（每百万 Token，美元）**：开源 Flash 档约 **`$0.14–$0.35` 输入 / `$1.20–$1.50` 输出**（Pro 档 `$0.32–$1.32` / `$1.28–$3.96`）；闭源旗舰约 **`$2.50–$5.00` 输入 / `$10–$15` 输出**——开源 Flash 成本仅为闭源旗舰的 **`1/10` 至 `1/20`**。
  3. **能力边界实测**：通用知识与常规编码（MMLU-pro / Terminal-Bench）差距已缩至 **`< 2%–5%`** 甚至开源局部反超；但在极难推理（如 Humanity's Last Exam / ARC-AGI-2）闭源旗舰仍保持 **`15–25 分`** 领先，且免除 vLLM/集群量化运维成本。
- **建议非默认视觉搭配**：`archival_paper` ↔ `wallstreet_gold`（以 `science_archive` 为底，在轴② `mat`/`polaroid` 画框、轴③ `stamp` 盖章数字、轴⑤ `viral_explainer` 3 条轴偏离）。

---

## 二、 推荐 #1 选题完整五轴反锁死策划草案（供 Gate 1 用户拍板）

> **片名暂定**：《AI 写代码多出 35.7%，为什么上线反而慢了？》  
> **技术规格**：`1920×1080`（16:9 横屏）· 时长 **`78–85 秒`** · 豆包 Seed Audio 1.5 纯人声配音（`meta.no_presenter: true`）· 严守三层混合制（纯代码 ≤ 55%，真视频 B-roll ≥ 15%，网页证据 ≤ 22%，所有非 `ambient_bg` 媒体放大 `≤ 1.25×`）。

### 五轴总控与反模板锁死声明（严禁使用默认 `saas_violet`！）

- **参考配方起点**：`explainer_bipolar`（商业/科技效率拆解）
- **主动偏离 4 条轴（远超 ≥ 2 轴底线）**：
  - **轴① 主题 × 明暗（偏离！）**：**禁用 `saas_violet`**！主主题采用全新重写的 **`editorial_mono`**（亮底暖白纸 `#FAFAF7` + 杂志朱红 `#CC2E36` / 暗底炭黑 `#111111` + 珊瑚红 `#FF6B6B`，`editorial_lines` 细线底纹，衬线主标 + 窄体数字，`minimal_low` 电影感轻盈字幕），并在收尾解决方案幕通过 **`scene.aesthetic_override: "porcelain_jade"` + `radial_wipe`** 实现一次清透翡翠换肤高潮！全片规划 **4 次全画布明暗/主题翻转**（暗 → 亮 → 暗 → 亮 → 翡翠换肤）。
  - **轴② 自适应画框（偏离！）**：不沿用默认 `monitor` 单一窗口，改用 **`mat` 画廊卡纸框 + `editorial_float` 拍立得论文证据卡 + `device_phone` 竖屏移动端数据卡**，严控所有媒体面积在 `24%–44%`、放大倍率 `≤ 1.25×`，关键段落启用 `layer: "media_sandwich"` + `stage_fg` 前景胶囊与跨框批注。
  - **轴③ 动态排版（沿用核心优势）**：`kinetic_stamp_pop`（语素错峰盖章下落 + `easeOutQuart` 滚停大数字）+ `blur_focus` 焦外转锐金句。
  - **轴④ 动效原语与转场（偏离！）**：完整串联 7 大新原语；转场从默认的纯 `curtain_up` 改为 **`shared_morph`（`zoom_handoff`）+ `camera_pan` + 点击原点 `radial_wipe`** 组合。
  - **轴⑤ 声音节奏（偏离！）**：改用 **`editorial_cinema`（`-13.5 LUFS`、`LRA 2.5–4.0 LU`、`TP ≤ -1.2 dBTP`）** 替代 `viral_explainer`，配合 `bgm_business_pulse.wav` → `bgm_indie_vibe.wav`（真实 CC-BY 曲目），在核心反常识金句与模拟吐槽段设 `scene.sfx_silence: true` 留白，峰值预滚对齐 `lead_ms: -15..-35ms`。

### 逐幕五轴时间轴结构草案（共 8 幕 · ~82 秒）

| 幕次 | 时间段 | 明暗 / 主题 | 核心信息与口播大意 | 原语与画框（轴②③④） | 转场与音效配方（轴④⑤） |
| :-: | :-: | :-: | :--- | :--- | :--- |
| **M1 钩子** | `0–6s` | `dark`<br>`editorial_mono` | “90% 程序员每周用 AI 写代码，人均 PR 涨了 35.7%——但哈佛刚测出来，上线反而慢了。” | `parallax_wall_hero`（真实代码/论文贴片斜墙 + 护字遮罩）+ `kinetic_stamp_pop`（`90%` 滚停 + `上线反而慢了` 语素盖章） | `0ms` 零前导 `hook_bg_drift_reveal` + `kinetic_char_pop_burst` |
| **M2 证据** | `6–18s` | `dark`<br>`editorial_mono` | 展开 JetBrains（90% 周用 / 68% 日用）与哈佛研究（Jellyfish + Revelio Labs 数百家企业追踪）。 | `framed_media_callout`（`layer: "media_sandwich"`，`framed_center` 34% 真视频实拍/报告取证 + 框内顶部 3 枚自动居中胶囊 `[JetBrains]` `[Harvard]` `[McKinsey]` + 左下角 `source_note`） | `framed_media_glide` + 框内切图仅用 `micro_tick`（禁用 Whoosh） |
| **M3 翻牌破立** | `18–30s` | **→ `light`**<br>`editorial_mono` | 打破两大幻想：① “写代码翻倍” → 实测 PR 审核等待暴增 `+56.1%`；② “全交给 AI 干” → 仅 `0–20%` 任务可完全脱手。 | `card_flip_reveal`（`pair` 双卡 3D 翻牌：正面炭黑误区 `×` → 背面活体数据/实拍画面 `✓` + `zoom_handoff` 主卡放大接管） | `curtain_up`（前置 0.5s 气口 `news_pause_stinger`）→ `card_flip_3d_compound`（第 2 卡自动 `-3dB`） |
| **M4 分层拆解** | `30–42s` | `light`<br>`editorial_mono` | 拆解软件交付 4 层管线：AI 只把第 2 层“写代码”提速，第 3 层“人工 Review”被海量 PR 彻底堵死。 | `card_stack_3d`（`isometric` 4 层轴测叠层：`01 需求` / `02 AI编码 +35.7%` / `03 审核堵车 +56.1%` / `04 线上交付`，顶层磨砂透视） | `card_3d_lift_stack`（真反向 `swoosh_reverse` 预滚托举） |
| **M5 双阵营对比** | `42–55s` | **→ `dark`**<br>`editorial_mono` | 麦肯锡 2026 分化：大企业 `40%` 规模化推进、`32%` 开始自研替代买软件；中小企业卡在 `22%` 治理门槛。 | `asymmetric_focus_morph`（`duo` `63% ↔ 26%` 焦点形变对比大企 vs 中小企）+ 穿插竖屏数据卡自动走 `device_phone` | `section_riser_hit`（提前 `0.934s` 峰值预滚）→ 低增益 `framed_media_glide` |
| **M6 破局路径** | `55–69s` | **→ `light`**<br>`editorial_mono` | 真正的瓶颈不是“写得慢”而是“验得慢”：对比「狂堆代码 → 人工扯皮」迂回路 vs「`AGENTS.md` 规范 + 自动化测试 + CI 门禁」最短直线。 | `timeline_graph_flow`（`path_compare` 模式：先画弯路后压暗 `0.22`，再由高亮直线一箭穿心；配 `camera` 跟随） | `camera_pan` + `timeline_node_cascade`（BGM 切 `breakdown` 留专注空间） |
| **M7 翡翠换肤高潮** | `69–77s` | **→ `porcelain_jade`**<br>(`aesthetic_override`) | 点出结论：下一代高产团队拼的不是“谁让 AI 写得多”，而是“谁把验证管线建得稳”。 | `framed_media_callout`（`outer_editorial` 左置 32% 真实自动化测试跑通流动视频 + 右侧大字结论与语录气泡卡，`sfx_silence: true` 人声金句留白） | 点击原点 **`radial_wipe`** 圆形擦除换肤为清透翡翠绿 + `bubble_soft` |
| **M8 首尾呼应收尾** | `77–83s` | `dark`<br>`editorial_mono` | “你的团队现在卡在写代码，还是卡在 Code Review？评论区聊聊。”回拉开场贴片墙形成首尾闭环。 | `kinetic_stamp_pop`（`blur_focus` 焦外转锐收束）+ 回拉 `parallax_wall_hero` 缩略闭环 + 来源汇总角标 | `editorial_cinema` 结尾音乐自然展开收束 |

---

## 三、 Gate 1 下一步动作提示

向用户呈报以上 **3 个候选选题 + #1 推荐方案的五轴策划表**（并按需先跑 `lookdev --themes editorial_mono,porcelain_jade,midnight_blueprint,archival_paper` 输出风格预演图 `output/style_preview.jpg`），**STOP 并等待用户选定选题与风格后**，再进入素材收集、TTS 配音、`scaffold` 与精修阶段！
