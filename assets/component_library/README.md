# 可生长自建组件库 (`assets/component_library/`)

本目录用于持久化沉淀后续新生成或改造的高品质视频动效组件，入库后立即纳入统一语义检索（`make_video.py hub search` / `hub plan`），并与内置 64 套原语、`FredTalk` 组件、本地实拍素材库同台平等竞选。

## 支持的 5 类组件形态

| `kind` | 说明 | 使用方式 |
| :--- | :--- | :--- |
| `stage_plugin` | 基于 `window.KouboStage.registerRenderer` 编写的轻量 JS (+ 可选 CSS) | **全局直出**：任意项目在 `storyboard.json` 写 `template: "<template_id>"` 自动注入渲染，无需拷贝 |
| `html_clip` | 独立确定性 HTML 动效页 | 通过 `make_video.py ext html` 锁帧渲染成 MP4 |
| `lottie` | Lottie 矢量动效 JSON | 直接在分镜中用于 `lottie_showcase` 或 `lottie_overlays` |
| `manim_scene` | Manim Python 场景脚本 | 通过 `make_video.py ext manim` 导出 MP4 或透明 MOV |
| `remotion_ref` | Remotion TSX 组件源码工程 | 替换文案与素材后用 Remotion 渲染或提炼为 `stage_plugin` |

## 常用操作

- 查看全资产池库存：`make_video.py hub list`
- 按一句画面描写搜全库：`make_video.py hub search "两个工具价格对比，旧价划掉"`
- 整篇纯文案自动分幕配料：`make_video.py hub plan script.txt --mode pure_copy`
- 新组件入库：`make_video.py hub add --id <id> --kind stage_plugin --title "<标题>" --entry <plugin.js> --css <plugin.css>`
- 从已完成项目抽提沉淀：`make_video.py hub promote projects/<项目名> --title "<标题>"`
