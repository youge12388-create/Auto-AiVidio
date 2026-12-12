---
name: sound
description: >-
  Studio-grade motion-graphics sound effect matcher, peak-aligned anticipation engine, 8-recipe SFX choreographer,
  and real multi-section BGM provisioning workflow for Auto-AiVidio (koubo & vibe.py).
  Searches Kenney (local CC0 pack), Freesound (keyless multi-page human-feedback ranked), Mixkit (keyless free SFX),
  and Pixabay (local drop pool), inspects peak_time_sec / centroid_hz / stereo_width, and enforces 6 anti-annoyance
  restraint rules plus EBU R128 loudness mastering.
---

# Sound Skill · 画后声音精修、峰值对齐微音效与真实多段 BGM 工程规范

本技能融合 [`vibe-motion/sound`](https://github.com/vibe-motion/sound)（浙大猫学长）的演播级选材方法论与 `Auto-AiVidio` 双引擎（`make_video.py` / `vibe.py`）音频节奏架构，核心解决 **画前盲猜音效、声画滞后（拖拍）、闷糊合成 BGM、高频单声道嘶声与音效过载吵闹** 五大顽疾。

---

## 0. 画后 Sound Skill 声音精修标准工作流（Post-Visual Sound Pass）

**黄金原则：画前只定音乐骨架与留白，画面定型出接触表后再独立精修声音。**

- **画前（导演画面稿阶段）**：只在 `audio_skeleton` 定好 `bgm_style`、`master_profile` 与金句留白原则，不在画面未画完前盲猜零碎音效。
- **画后（`preflight` 生成 `contact_sheet.jpg` 并完成画面自检后、正式 `render` 之前）**，按三步完成独立声音精修：
  1. **勘测已定型画面与精确毫秒动作点**：
     ```bash
     <PY> make_video.py sound brief projects/<name>
     ```
     产出 `output/sound_pass_brief.md/.json`，自动汇集每幕画面材质、`speech_cues` 毫秒锚点、Sound Skill 本地/外网选材建议，以及三类声音禁区（`no_edit`/`sfx_silence`、切回真人主讲留白点、`<1s` 快切禁 Whoosh 点）。
  2. **看图配音 + 一键执行 Sound Skill 选材、预混音与 9 项声学体检**：
     - 对照 `output/contact_sheet.jpg` 的真实画面质感与 `sound_pass_brief.md` 编写 `storyboard.json` 的 `audio.sfx_cues`：常规高频动作优先复用本地 44 槽实录，特色物理材质/强语义动作写 `sfx_query`（如 `"ceramic cup click"` / `"heavy rubber stamp"`）交给 Sound Skill 联网挑实录；
     - 执行闭环精修与快速全片预混音（提前解锁真实 EBU R128 响度实测，并登记 `audio.sound_pass` 状态）：
       ```bash
       <PY> make_video.py sound polish projects/<name> --strict
       # 若希望全片重点动作强制从外部库定制全新差异化实录，附加 --bespoke
       ```
  3. **按需局部带完整混音抽听 + 随接触表呈报摘要**：
     ```bash
     # 无需整片渲染，切 4 秒含人声降噪 + BGM 闪避 + 峰值对齐 SFX 的真实混音抽听小样
     <PY> make_video.py sound preview projects/<name> --at <秒>
     ```
     最终将 `output/contact_sheet.jpg` 连同 `output/sound_pass_summary.md` 的 3–5 行中文摘要一并交用户验收。

> **9 项自动化音频门禁（`audio_qa.py`）**：在原有 6 项（`bgm_real_asset` / `ebur128_loudness` / `sfx_legacy_volume_key` / `sfx_peak_alignment` / `sfx_density_budget` / `sfx_concurrency`）基础上，新增 `sfx_unresolved_queries`（拦截悬空未解析检索词）、`sfx_return_to_presenter_restraint`（守护切回真人主讲留白）与 `post_visual_sound_pass`（校验画后声音精修状态）。

---

## 1. 声画同步铁律：峰值预滚（`align: "peak"`）与视觉提前量（`lead_ms`）

高完播率爆款视频的“丝滑爽感”来自 **声音比画面略早 `5–47 ms` 拉动视觉切换**，且按声学能量峰值（`peak_time_sec`）而非文件开头 `0ms` 对齐：

- **实际起播时刻公式**：
  $$\text{placement\_t} = t_{\text{visual}} + \frac{\text{lead\_ms}}{1000} - \frac{\text{peak\_time\_sec}}{\text{rate}}$$
- **引擎默认规则（`audio.py` & `vibe.py` 共用）**：
  - 凡 `sfx_manifest.json` 登记（或实测）的 `peak_time_sec > 0.04s` 的素材（如 `riser_hit: 0.919s`、`warm_swell: 0.408s`、`camera_shutter: 0.258s`、`bumper_hit: 0.195s`、`swoosh_reverse`），引擎自动启用 `align: "peak"`；
  - 默认视觉提前量 `lead_ms = -20`（合理区间 **`-5` 至 `-47 ms`**；纯音乐卡点 `-15` 至 `-35 ms`）；
  - 示例：`riser_hit` 在 `t = 4.00s`、设 `lead_ms = -15` 时，文件自动从 **`3.066s`（提前 `0.934s`）** 起播，声学高潮峰值精准落在 `3.985s`！
- **禁止旧版写法**：
  - 严禁在 `sfx_cues` 中使用无效旧键 `"volume"`（必须用 **`"gain"`**；`bgm_segments` 仍用 `"volume"`）；
  - 严禁人为在镜头起点加 `+80ms` 延迟，也严禁机械轮转无关音效覆盖 `derive_motion_cues` 与 `tpl_enter_map`。

---

## 2. 8 大动效 ↔ 音效标准配方（`audio.RECIPES` 单一代码真源）

`src/koubo/audio.py` 内置 `RECIPES` 与契约 X5 自动推导器 `derive_motion_cues(storyboard)`，可自动读取 7 大新原语锚点，也支持在 `sfx_cues` 中显式指定 `recipe` / `steps` / `layers`：

| # | 配方 ID（`audio.RECIPES`） | 对应动效原语 / 场景 | 结构与声学偏移（相对视觉锚点 `t0`） | 安全频段与声像 |
|:-:|:--|:--|:--|:--|
| 1 | `kinetic_char_pop_burst` | `kinetic_stamp_pop` 五字/短语逐字弹出 | `steps[]` 微爆发（≤6 声，豁免 `min_gap`/`same_cd`），`micro_pop_soft`，`lead_ms: -10`，每步升调 `+3%`，左右交替 `pan: ±0.18` | `air`（避开 800–2500Hz），`-15 dB` |
| 2 | `card_flip_3d_compound` | `card_flip_reveal` 3D 翻牌（字→图） | **三段复合层（`layers`）**：① `-110ms` `air_slide_soft` ② `-15ms` `card_snap_crisp` ③ `+15ms` `soft_thud`；**第 2 张起自动 `-3 dB`、`rate: 1.05`、`pan: +0.22`** | 宽立体声侧翼 + `3.5–5.5kHz` 扣合 + `<180Hz` 落定 |
| 3 | `card_3d_lift_stack` | `card_stack_3d` 2.5D/3D 轴测叠层 | `swoosh_reverse` 真反向吸气峰值对齐 `tilt_at/separate_at` + 附属胶囊 `micro_pop_soft` 渐轻连点（≤4 枚） | `side` 宽空气托举 + `air` 微点 |
| 4 | `framed_media_glide` | `framed_media_callout` / `asymmetric_focus_morph` | 单框入场 `air_slide_soft`（`lead_ms: -15`）；框内 `<1s` 快切强制降级 `micro_tick`（**禁用 Whoosh**）；语录气泡配极轻 `bubble_soft` | `side` 低通丝滑侧滑（250–2500Hz） |
| 5 | `timeline_node_cascade` | `timeline_graph_flow` 节点树/时间线级联 | 展开 `air_slide_soft` + 最多 5 声升调微答（`clock_tick`，`+4%/步`）+ 末节点 `highlight_chime` 定格收口 | `air` + 宽立体声和声定格 |
| 6 | `hook_bg_drift_reveal` | `parallax_wall_hero` 0–3s 开场钩子 | 0ms 零前导立即推入 `air_slide_soft` + `bgm_fade_in_sec: 0.15`；英雄数字 `-20ms` 叠 `soft_thud` | `low` + `side` 夹心，中频留给人声 |
| 7 | `section_riser_hit` / `news_pause_stinger` | `radial_wipe` / `curtain_up` 章节翻转 | 宏大转场用 `riser_hit`（`align:"peak", lead_ms:-15`）；前方存在 `≥0.45s` 真空停顿时切 `news_pause_stinger`（`whoosh_cut`, `-35ms`）+ BGM 抬升 `+6~9.5 dB` | `side` 扫频 + BGM 气口释放 |
| 8 | `semantic_foley_accent` | 物理隐喻 / 喜剧反转（投骰子/拍照/盖章） | 仅在强语义动作触发 1 声高辨识度真实 Foley（可配 `sfx autofill --bespoke`），普通切镜主动留白 | 实录立体声，气口 `-7..-9dB` |

> 另附 3 条轻量微配方：`counter_roll_ticks`（数字滚动滴答）、`micro_tick`（框内快切极轻点按）、`bubble_soft`（轻量气泡/副标题浮现）。

### `storyboard.json` 扩展 `sfx_cues` 写法（100% 向后兼容）

```json
"sfx_cues": [
  {
    "t": 2.60,
    "recipe": "kinetic_char_pop_burst",
    "steps": [2.60, 2.77, 2.90, 3.13, 3.40],
    "name": "micro_pop_soft",
    "align": "peak",
    "lead_ms": -10,
    "gain": 0.42,
    "pitch_ramp_pct": 3.0,
    "pan_alt": 0.18,
    "group_id": "hook_5char"
  },
  {
    "t": 28.10,
    "recipe": "card_flip_3d_compound",
    "layers": [
      { "name": "air_slide_soft", "offset_ms": -110, "align": "peak", "gain": 0.65, "pan": -0.25 },
      { "name": "card_snap_crisp", "offset_ms": -15, "align": "peak", "gain": 0.58, "pan": -0.20 },
      { "name": "soft_thud", "offset_ms": 15, "align": "peak", "gain": 0.50, "pan": -0.20 }
    ]
  },
  {
    "t": 41.50,
    "name": "riser_hit",
    "align": "peak",
    "lead_ms": -15,
    "gain": 0.80
  }
]
```

---

## 3. 防音效过载与吵闹的 6 条硬红线（Restraint Constitution）

以下 6 条规则已固化为 `audio.py` 默认护栏与 `audio_qa.py` 自动化门禁：

1. **三通道频谱隔离 + 单声道 Haas 微展宽**：口播期 SFX 严格走 `<220Hz` 低频、`3.2–7.5kHz` 上高频或 `Side/Mid ≥ 0.25` 宽立体声侧翼（Mid `1.2–2.8kHz` 挖 `-4dB`），绝不与单声道居中人声正面硬撞；纯单声道素材在混音阶段自动施加 `3–6ms` Haas 微展宽。
2. **说话期 vs 气口期双音量天花板**：人声活跃期装饰音退让 `-6.5 dB`（落在人声下 `-13` 至 `-17 dB`）、重语义/转场退让 `-4.0 dB`（`-10` 至 `-12 dB`）；气口停顿期自然回升至 `-7` 至 `-10 dB`。
3. **分原型簇密度预算（Burst / Compound 组计作 1 簇）**：`editorial_cinema` `6–12` 簇/分；`viral_explainer` `14–22` 簇/分；`music_showcase` 纯音乐展示段放开至 `35–80` 次/分并吸附节拍网格。
4. **并发声道 ≤ 2 且禁止长尾叠糊**：任意 `100 ms` 窗口内（同一 `compound` 组除外）并发 ≤ 2；禁止两段长尾音（`riser_hit` / `warm_swell` / `magic_shimmer` / `bumper_hit`）在 `0.65s` 内相互叠加。
5. **金句、口语反差与切回主讲留白**：在核心观点收口、模仿对话镜头上标注 `scene.sfx_silence: true` 静音全部装饰音；按 `skills/editing-craft/SKILL.md` 剪辑习惯，**切回主讲人默认不加音效**，仅在从主讲切出进重磅证据/图表时给清晰引导音。
6. **框内高频快切（`< 1s/张`）禁用 Whoosh**：连续媒体切图间隔 `< 1.0s` 时强制降级为极轻 `micro_tick` 或留白，严禁连发 `whoosh_cut` / `swoosh_reverse`。

---

## 4. 真实多段 BGM、EBU R128 分级响度与前瞻闪避

- **17 首真实 CC-BY 3.0 多段编曲 BGM（90–180s）**：使用 `python scripts/fetch_bgm.py` 一键拉取并声学质检至 `assets/audio/custom/bgm_*.wav`（`clean_minimal` / `groove_tech` / `business_pulse` / `warm_story` / `cinematic_epic` / `indie_vibe` / `phonk_showreel` / `nudisco_ui` / `lofi_editorial` / `felt_piano` / `silicon_minimal` / `science_pulse` / `chill_jazz` / `investigative_doc` / `humanist_hope` / `deep_house_design` / `deep_ambient`），渲染时自动输出署名台账 `output/credits.txt`。严禁静默回退至 `v3` 闷糊正弦循环（回退会触发醒目告警与 `audio_qa` 的 `bgm_real_asset` warn）。
- **EBU R128 分级响度档位（`audio.master_profile`）**：
  - `viral_explainer`（默认，对标 V1/V2/V5）：`-11.5 ±0.8 LUFS`，`LRA 2.0–3.2 LU`，`True Peak ≤ -1.0 dBTP`；
  - `editorial_cinema`（对标 V3/V4）：`-13.5 ±0.8 LUFS`，`LRA 2.5–4.0 LU`，`True Peak ≤ -1.2 dBTP`；
  - `music_showcase`（对标 V6/V7 纯音乐卡点）：`-13.0 ±0.8 LUFS`，`True Peak ≤ -1.0 dBTP`。
- **40ms 前瞻分档闪避与 BGM 段落控制**：
  - 前瞻 `40ms`、起压 `35ms`、释放 `180/280ms`；停顿抬升按时长分档：`0.25–0.45s` 抬 `+4 dB`、`0.45–1.0s` 抬 `+7.5 dB`、`≥1.5s` 纯展示段抬 `+12 dB` 并平滑淡除 Vocal Pocket 挖槽；
  - `bgm_segments[]` 支持 `section_energy`（`intro|body|breakdown|climax|showreel`）、`stereo_width`（`0.45–1.15`），切换点自动吸附 `chapters[].start` 或 `≥0.35s` 停顿，`bgm_fade_in_sec` 默认 `0.15s`。

---

## 5. 多源实录检索优先级与常用命令速查

全局优先级配置在 `assets/audio/sfx_sources.json`（`kenney -> freesound -> mixkit -> pixabay`），随仓 `assets/audio/custom/` 已预置 **44 槽真实商用 Foley 实录**（含宽频立体声 `whoosh_cut`、真反向吸气 `swoosh_reverse` 及 `micro_pop_soft` / `card_snap_crisp` / `air_slide_soft`，`sfx_manifest.json` 缓存每槽实测 `peak_time_sec` / `centroid_hz` / `stereo_width` / `band`）。

```bash
# 1) 一键拉取并质检全部 8 套真实多段 BGM
<PY> scripts/fetch_bgm.py
<PY> scripts/fetch_bgm.py --verify-only

# 2) 查看 SFX 源优先级与实录覆盖率
<PY> make_video.py sfx sources

# 3) 跨多源检索 / 按中文动作匹配（默认 --license by，可选 --license cc0）
<PY> make_video.py sfx search "soft silky air whoosh" --license cc0 --max-dur 0.8 --urls
<PY> make_video.py sfx match "卡片翻转" --external --license cc0 --urls

# 4) 6 路并发下载去静音标准化并查声学包络/质心/峰值/立体声宽
<PY> make_video.py sfx get projects/<name> fs:71852 mk:1492
<PY> make_video.py sfx get projects/<name> fs:<id> --promote-slot card_snap_crisp
<PY> make_video.py sfx inspect projects/<name>/assets/sfx/*.wav

# 5) 项目级一键自动配音闭环（解析 sfx_query / search: 或 --bespoke 专属定制）
<PY> make_video.py sfx autofill projects/<name> --license cc0
```

### 选材铁律（Reading the Signals）
1. **下载数 + 评分人数优先**：`★4.4(380)` 远胜 `★4.9(6)`；
2. **精读上传者描述**：剔除 `built-in mic` / `phone mic` / `made with my mouth`，优先 `Zoom H/F`、`Sennheiser`、`Rode`、`foley`；
3. **严格把关商业许可**：`CC0` / `Mixkit Free` 免署名商用；`BY` 需保留署名（自动记入 `sfx_credits.json`）；严禁 `BY-NC`；
4. **必查 `peak_time_sec` / `centroid_hz` / `stereo_width`**：拒绝 12kHz 单声道细嘶伪 Whoosh，确保反向 Swell 峰值落在 `70–90%` 处。
