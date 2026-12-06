# auto-viedio（koubo）仓库规范

本仓库包含双引擎 AI 视频生产线：① **口播三层混合制引擎**（`make_video.py`：真人出镜 + 自有实录/真实视频/2× DPI 网页证据/亚像素静图 B-roll + 插件化透明叠层动态信息图 + 剪映多轨草稿）；② **Vibe Motion 3D 动效与音乐卡点引擎**（`vibe.py` + `vibe/`：Three.js WebGL 2.0 60fps 锁帧 3D 画面、BGM 节拍卡点、AR 景深夹心）。

> 端到端完整执行 SOP（含双路线与前置强制交互闸口）见 `skills/auto-aividio/SKILL.md`（此处不重复展开）。

## 1. 不可妥协的质量红线

1. **三层混合制配比（无 60 秒豁免）**：
   - 推荐构成：真人出镜 20%–30% + 实拍/摄影/网页证据 40%–50% + 动态信息图 20%–30%；
   - 纯代码硬上限：长片（≥ 60s）**≤ 55%**、真视频 B-roll 目标 **≥ 15%**；短片（20–59s）**≤ 60%**（建议 ≤ 55%）、真视频 B-roll 建议 **≥ 12%**；非纯配音片严防 0% 真人露脸；
   - **自有素材优先**：用户提供实拍/录屏时优先导入 `assets/own/` 并用 `frame: "saas_window"` + `crop_pct` 封装；`match` 默认不乱拉无关外网空镜与百科截图；网页证据建议 **≤ 22%**（硬上限 **35%**）。
2. **默认 16:9 横屏、多主题反锁死 & 短片视觉克制**：
   - 默认 `1920×1080` 横屏（仅用户明确要求竖屏时设 `meta.aspect: "9:16"`）；
   - 按题材从 `src/koubo/themes.py` 内置 10 套双极性主题令牌择优选型（无明确偏好时兜底 `saas_violet`），按 `docs/motion-grammar.md` 五轴可组合语法自由搭配（参考配方至少偏离 ≥ 2 条轴，严禁模板锁死），中长片主动规划明暗翻转（≥ 45s 至少 1 次、≥ 100s 至少 2 次）；30–59s 短片聚焦 **4–6 套核心组件**，允许非相邻复用（单一原语占比 ≤ 30%），严禁特效大杂烩。
3. **共享舞台插件化，严禁复制万行模板**：
   - 全局共享舞台（`templates/stage.html` + `templates/koubo_3d.js` + `templates/motion_grammar.js`）已内置 **64 套**可组合原语（实时总数以 `make_video.py catalog --count` 为准）；需定制镜头时仅在项目目录新建轻量 `custom_stage.js`（调用 `window.KouboStage.registerRenderer`，仅读 `--t-*` 令牌）与可选 `custom_stage.css`。
4. **自适应清晰画框、防复用、亚像素推镜与审片门禁**：
   - **分辨率感知自适应画框**：非 `ambient_bg` 媒体严禁放大超过 **`1.25×`**（默认 `layout: "auto"`、`frame: "auto"` 落在 `24%–46%` 面积带，竖图进横屏路由 `device_phone`）；全屏铺满必须原生高分并显式 `allow_fullbleed: true`（或显式降权为 `ambient_bg`），严禁低清图硬拉全屏；
   - 静图一律走 PIL 浮点亚像素推镜（画框内默认 `0.8%/s`，常规硬上限 `2.0%/s`，且含推镜在内的总放大倍率仍受 `≤ 1.25×` 约束），严禁冒充 `media_type: "video"`；
   - 必须在 `meta.visual_reviews` 登记真实 1–5 分审片评分与评语，`footage-ledger.json` 按 SHA-256 硬拦截同片素材重复；
   - 经 `scaffold` 生成的底稿带有 `meta._needs_polish: true`，必须完成审片打分与文案精修并删除该标记方可通过 QA。
5. **人声、真实 BGM 与峰值对齐音效标准**：
   - 自适应 STFT Wiener 先降噪后轻压 + EBU R128 分级响度母带（`viral_explainer` `-11.5 LUFS` / `editorial_cinema` `-13.5 LUFS` / `music_showcase` `-13.0 LUFS`）+ True Peak 安全余量；
   - 优先使用 `assets/audio/custom/` **8 首**真实无版权多段编曲 BGM（前瞻停顿闪避 + Vocal Pocket EQ，严防静默回退 `v3` 合成循环）+ **39 槽**全实录 CC0/Mixkit Foley 微音效（`align: "peak"` + `lead_ms` `-5..-47ms` 提前量 + **12 项 `audio.RECIPES`** 微爆发/复合配方，融合 `make_video.py sfx` 多源检索质检，详参 `skills/sound/SKILL.md`）。
6. **双引擎前置硬停交互红线（严禁偷跑，覆盖 `make_video.py` 与 `vibe.py`）**：
   - **硬停闸口 1（动工前 · 先出策划方案问用户确认）**：分析完原片/BGM 后，**严禁直接编写 `storyboard.json` 或 `film.js`**；必须先向用户呈报完整策划案（整体调性配色、时间轴卡点结构、逐幕文案与字幕、每一幕的画面/页面动画/3D 镜头设计；口播线附 `lookdev` 风格预演图 `output/style_preview.jpg`），并**用 `ask_question` 或结束当前轮次等待用户确认**后再动工；
   - **硬停闸口 2（渲染前 · 必发预览图给用户验收）**：生成预览拼图（`output/contact_sheet.jpg` 或 `output/preview_sheet.jpg`）并完成自检修复后，**必须展示给用户验收并结束当前轮次等待确认**，严禁在同一轮顺手调用 `render`；两个引擎的 `render` 命令均已内置代码硬门禁，仅在用户拍板后才允许附加 `--approved` 渲染；
   - **极窄豁免条款（严防误判）**：“文案你来设计 / 动效你安排 / 自由发挥 / 高级感拉满”仅代表**创意委托**，**绝不等于跳过确认**；只有用户原话明确写出“跳过确认 / 不要问我 / 不用发预览 / 直接渲染出片”时，才允许免停并加 `--skip-gate`。

## 2. 高效低耗操作规范（省 Token 不降质）

- **严禁整读超大文件**：查内置原语字段一律用 `make_video.py catalog --schema <id1,id2>`，**严禁整读超万行的 `templates/stage.html`**；读口播内容用 `make_video.py brief` 或 `subtitles.json`，**严禁整读词级 `transcript.json`**。
- **机械活交脚本、创意活留人脑**：先跑 `make_video.py scaffold` 生成合规三层配比底稿并附带所选原语 Schema，再集中精修标题金句、审片评分与定制镜头。
- **合并预检与一次看拼图**：审素材看单张 `output/assets_sheet.jpg`；渲染前一步运行 `make_video.py preflight projects/<name> --strict`（串联 `ledger` + 紧凑 `verify` + 紧凑 `contact_sheet.jpg`）；仅对接触表中发现疑似遮挡/溢出的个别镜号，再抽看单张 `stills` 原图。

## 3. 核心模块速查

- **预处理与粗剪**：`src/koubo/{probe,silence,asr,face,roughcut}.py`（支持 `--srt` 剪映快车道、`--hotwords` 热词、YuNet 自动人脸定位）
- **策划与低耗骨架**：`src/koubo/{themes,lookdev,matcher,planner,schema,scaffold}.py`（10 套双极性主题令牌、风格预演、自有优先匹配、分镜表、全量原语精确 Schema、合规底稿生成）
- **视觉与剪映合成**：`src/koubo/{media,framecache,stock,receipts,graphics,compose,jianying,studio}.py`、`templates/{stage.html,koubo_3d.js,motion_grammar.js}`（分辨率感知自适应画框、舞台视频抽帧缓存、2× DPI 网页取证、`stage_fg` 前景排版与共享舞台插件渲染、多轨草稿、本地工作台）
- **音频与配音音效**：`src/koubo/{tts,audio,sfx,audio_qa}.py`（豆包 Seed Audio 1.5 纯人声配音与全锚点时间轴同步、自适应降噪/EBU R128 分级母带、前瞻闪避、峰值对齐微音效配方、Sound Skill 多源检索质检、三路独立音轨 `stems/`）
- **台账与全维 QA**：`src/koubo/{ledger,qa,audio_qa}.py`（SHA-256 防复用、精修门禁、分辨率放大/画框/多样性/音频多维 QA、`assets_sheet.jpg` 与 `contact_sheet.jpg/html`）
- **Vibe Motion 3D / 卡点引擎**：`vibe.py`、`vibe/{stage.html,vibe_kit.js,README.md}`（Three.js 60fps 锁帧 3D 画面、多幅面视口与主题令牌、纯 BGM 直通与节拍网格、AR 人物夹心、前置预览硬门禁）
- **参考库（按需检索，禁止整库读入）**：`docs/{motion-grammar,aesthetic-bible,director-playbook}.md`、`skills/sound/SKILL.md`、`vendor/`（已 `.gitignore`）
