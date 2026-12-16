---
name: sound
description: >-
  画后声音精修闭环、峰值对齐微音效（44 槽本地实录 + Kenney/Freesound/Mixkit/Pixabay 多源检索）、
  12 条内置音效配方（audio.RECIPES）与 17 首真实无版权多段 BGM 编排。
  适用于画面定型出接触表后执行 sound brief/polish/preview、检索特色 Foley 实录或排查 9 项音频门禁。
---

# Sound · 画后声音精修与峰值对齐音效

> **核心工作哲学：画前只定音乐骨架，画面定型出接触表后再看图配音。**
> 机械参数（频谱避让、闪避曲线、EBU R128 响度目标、并发 ≤2、密度预算、旧 `volume` 键拦截）已固化在 `audio.py` 与 9 项 `audio_qa` 门禁中，以 `sound polish --strict` 实测报错为准。
> 画后 `sound brief` 已接入 **4fps 真实画面运动峰**（`acceptance_audit.json` 铁闸 3 / `motion_audit.json` 的每幕峰值 `peak_t`、`diff_score` 与稳态落定 `settle_t`）和 **`scenes.js` 脚本语音锚点**（`ctx.cueRaw` / `ctx.cue` / `ctx.cueSpan` / `KC.cueRaw` 的 `at_sec`、`finishAt`、`dur`），写入 `sound_pass_brief.json` 的 `visual_motion_peaks` 与 `script_cue_anchors` 并汇总在 `sound_pass_brief.md`，配音时优先把音效峰值砸在真实视觉落点与稳态落定时刻。

---

## 一、画后声音精修三步闭环

- **画前（画面稿阶段）**：只在 `audio_skeleton` 定好 `bgm_style`、`master_profile`（`viral_explainer` 默认 / `editorial_cinema` / `music_showcase`）与金句留白，不提前盲猜零碎音效。
- **画后（`preflight` 出 `output/contact_sheet.jpg` 且画面定型后、正式 `render` 之前）**：

```powershell
# 1) 勘测已定型画面材质、毫秒动作锚点、真实画面运动峰、scenes.js 脚本锚点与留白禁区
<PY> make_video.py sound brief projects/<name>

# 2) 对照 output/contact_sheet.jpg 与 sound_pass_brief.md 编写 storyboard.json 的 audio.sfx_cues
#    随后一键选材落地、声学体检、全片预混音与 9 项音频门禁验收（全片定制外网实录可加 --bespoke）
<PY> make_video.py sound polish projects/<name> --strict

# 3) 按需抽听重点转场（4 秒含人声降噪 + BGM 闪避 + 峰值 SFX 真实混音小样）
<PY> make_video.py sound preview projects/<name> --at <秒>
```

---

## 二、编排 `sfx_cues` 的 4 条关键写法（附正反例）

1. **峰值预滚拉动画面**：声学峰值（`peak_time_sec`）比视觉锚点略早 `5–47 ms`（默认 `align: "peak", lead_ms: -20`），绝不按音频开头 `0ms` 对齐或人为加正延迟。
2. **字段防踩坑**：`sfx_cues` 音量字段必须是 **`"gain"`**（禁写旧键 `"volume"`；`bgm_segments` 才用 `"volume"`）。
3. **两条最高听感克制**：
   - **切回主讲 & 金句默认留白**（`scene.sfx_silence: true`），只从主讲切出进重磅证据/反转时给清晰引导音；
   - **连续 `<1s` 快切禁用 Whoosh**，改用极轻 `micro_tick` 或留白。
4. **选材分层**：常规动效优先本地 **44 槽实录**或下方 **12 条 `audio.RECIPES`**；遇到特殊物理材质动作（如盖橡皮章、敲陶瓷杯、撕纸）写 `sfx_query: "heavy rubber stamp"` 交 Sound Skill 联网挑实录。

> **正例（峰值预滚 + 配方复用 + 正确 `gain` 字段）**
> ```json
> [
>   { "t": 3.12, "name": "riser_hit", "align": "peak", "lead_ms": -18, "gain": 0.78 },
>   { "t": 12.40, "recipe": "card_flip_3d_compound", "gain": 0.62 },
>   { "t": 24.80, "sfx_query": "heavy mechanical stamp", "align": "peak", "lead_ms": -15, "gain": 0.65 }
> ]
> ```
>
> **错例**
> `{ "t": 3.12, "name": "whoosh_cut", "volume": 0.8 }`（误用无效 `"volume"` 键、未按峰值对齐、且每幕切镜盲目重复 `whoosh_cut`）。

---

## 三、实存音频资产与 12 条内置配方速查

- **12 条实存 `audio.RECIPES`**（可在 `sfx_cues[].recipe` 直接选用，对应真实动效意图而非旧模板）：
  - 逐字/短语弹出：`kinetic_char_pop_burst`
  - 3D 翻牌三段复合（吸气+扣合+落定）：`card_flip_3d_compound`
  - 立体叠层抬升：`card_3d_lift_stack`
  - 媒体画框/聚焦滑入：`framed_media_glide`
  - 节点树/时间线级联：`timeline_node_cascade`
  - 0–3s 开场钩子底景推入：`hook_bg_drift_reveal`
  - 宏大章节翻转 / 气口停顿抬升：`section_riser_hit` / `news_pause_stinger`
  - 物理隐喻单点拟音：`semantic_foley_accent`
  - 三条微点缀：`counter_roll_ticks`（滚数滴答）、`micro_tick`（快切微点）、`bubble_soft`（轻气泡）
- **17 首真实 CC-BY 3.0 多段 BGM**（位于 `assets/audio/custom/bgm_*.wav`，`scripts/fetch_bgm.py` 管理）：`clean_minimal` / `groove_tech` / `business_pulse` / `warm_story` / `cinematic_epic` / `indie_vibe` / `phonk_showreel` / `nudisco_ui` / `lofi_editorial` / `felt_piano` / `silicon_minimal` / `science_pulse` / `chill_jazz` / `investigative_doc` / `humanist_hope` / `deep_house_design` / `deep_ambient`。

---

## 四、多源实录检索命令与选材信号

```powershell
<PY> make_video.py sfx sources
<PY> make_video.py sfx search "soft silky air whoosh" --license cc0 --max-dur 0.8 --urls
<PY> make_video.py sfx match "盖章" --external --license cc0 --urls
<PY> make_video.py sfx get projects/<name> fs:<id> mk:<id>
<PY> make_video.py sfx inspect projects/<name>/assets/sfx/*.wav
<PY> make_video.py sfx autofill projects/<name> --license cc0
```

**选材四信号**：下载量+评分数优先于孤立高分；剔除 `phone mic`/`mouth` 优先专业录材；只用 `CC0`/`Mixkit Free`/`BY`（禁 `BY-NC`）；必看 `peak_time_sec`/`centroid_hz`/`stereo_width` 剔除细嘶伪 Whoosh。
