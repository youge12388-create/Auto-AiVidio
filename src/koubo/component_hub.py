"""统一视觉组件资产库（可生长沉淀）与全资产池融合语义检索引擎。

核心能力（面向纯文案成片 + 口播混合制双场景）：
1. **可生长自建组件库 (`assets/component_library/`)**：
   统一纳管后续新生成的 5 类组件：
   - ``stage_plugin``：共享舞台插件（JS + 可选 CSS），入库即与 64 套内置原语平权，
     全仓库任意新项目在 storyboard.json 中写上模板名即可免复制直出渲染；
   - ``html_clip``：独立确定性 HTML 动效页（配合 ``ext html`` 锁帧导出 MP4）；
   - ``lottie``：Lottie 矢量动效 JSON（直接用于 ``lottie_showcase`` / ``lottie_overlays``）；
   - ``manim_scene``：Manim 数学/原理动画 Python 场景脚本（配合 ``ext manim``）；
   - ``remotion_ref``：Remotion 组件源码工程参考（如自建或二次改写的 TSX 组件）。
   支持一条命令新建入库，或从已完成项目的 ``custom_stage.js`` 一键抽提沉淀。
2. **五大资产池融合语义检索**：
   同时覆盖「内置 64 套舞台原语 + 自建沉淀组件库 + FredTalk 本地组件 + 本地实拍/自有素材库 + 第三方开源动效配方」，
   融合 FredTalk 的概念稀缺度（IDF）+ 用途词典 + 中文二字词（bigram）整句匹配 + 跨源轮询，
   以及本引擎的画幅兼容、动效能量档位、跨片防撞脸与素材冷却账本。
3. **整篇文案一键分幕配料**：
   不拘泥于口播原片，输入纯文案文本 / .txt / .md / .srt / subtitles.json 即可自动拆幕，
   逐幕跨源防撞脸串联选型，输出可读配料表或下游 Agent 可直接消费的结构化 JSON。
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import (
    ASSETS_BROLL_LIBRARY_DIR,
    ASSETS_COMPONENT_LIBRARY_DIR,
    ROOT_DIR,
)
from .ext_engines import FREDTALK_DIR, VENDOR_DIR
from .media import IMAGE_EXTS, VIDEO_EXTS
from .stock import get_recent_broll_usage, list_local_library_assets

CUSTOM_COMPONENT_KINDS: tuple[str, ...] = (
    "stage_plugin",
    "html_clip",
    "lottie",
    "manim_scene",
    "remotion_ref",
)

ALL_SOURCES: tuple[str, ...] = (
    "custom",
    "fredtalk",
    "broll",
    "ext_skill",
)

SOURCE_LABELS: dict[str, str] = {
    "custom": "自建原创组件",
    "fredtalk": "FredTalk参考组件",
    "broll": "本地实拍素材",
    "ext_skill": "开源动效参考",
}

RENDER_MODE_LABELS: dict[str, str] = {
    "direct_stage": "舞台直出",
    "direct_lottie": "Lottie直出",
    "direct_media": "素材直用",
    "ext_html": "HTML锁帧导出",
    "ext_manim": "Manim导出",
    "adapt_remotion": "源码适配/移植",
    "guide_ref": "配方参考",
}

_SAFE_ID_RE = re.compile(r"^[a-z][a-z0-9_]{1,63}$")
_CJK_RUN_RE = re.compile(r"[\u4e00-\u9fff]+")
_REGISTER_RENDERER_RE = re.compile(
    r"""\b(?:registerRenderer|defineScene)\s*\(\s*['"]([a-zA-Z0-9_\-]+)['"]"""
)

# 16 类统一视觉概念词典（兼容 FredTalk 14 类并扩展纯文案/破立/开场场景）
UNIFIED_CONCEPTS: dict[str, tuple[str, tuple[str, ...]]] = {
    "text": (
        "文字呈现",
        (
            "文字", "标题", "逐字", "刷出", "滚动", "短句", "遮罩", "typing",
            "关键词", "金句", "一句话", "大字", "新闻", "引用", "口号", "宣言", "文案", "排版",
        ),
    ),
    "input": (
        "输入与终端",
        (
            "输入", "提示词", "发送", "对话", "聊天", "打字", "prompt", "input",
            "回复", "提问", "消息", "微信", "终端", "命令", "代码", "cli", "terminal", "agent",
        ),
    ),
    "process": (
        "流程与架构",
        (
            "流程", "步骤", "阶段", "协作", "分工", "判断", "分支", "汇聚", "关系",
            "时间线", "演进", "先后", "第一步", "链路", "结构", "架构", "连接", "流水线",
            "分层", "原理", "机制", "工作流", "自动化", "节点", "pipeline", "workflow",
        ),
    ),
    "media": (
        "媒体与界面",
        (
            "媒体", "录屏", "横竖", "横屏", "竖屏", "图片", "视频", "作品", "手机", "电脑", "窗口",
            "media", "界面", "网页", "浏览器", "截图", "演示", "软件", "应用", "app", "实拍", "案例", "展陈",
        ),
    ),
    "handoff": (
        "过渡与交接",
        (
            "接力", "交接", "让位", "接管", "转场", "交换", "转入", "替换", "切换", "handoff",
            "过渡", "下一段", "引出", "章节", "扉页", "片头", "转折",
        ),
    ),
    "focus": (
        "聚焦与标注",
        (
            "聚焦", "高亮", "放大", "特写", "重点", "阅读", "全貌", "局部", "荧光笔", "focus",
            "标注", "圈出", "强调", "细节", "揭秘", "探照", "特写", "划重点",
        ),
    ),
    "data": (
        "数值与图表",
        (
            "数字", "数值", "图表", "百分比", "指标", "余量", "数量", "metric",
            "数据", "增长", "下降", "统计", "柱状", "曲线", "价格", "费用", "成本", "多少钱",
            "倍", "涨", "排名", "额度", "token", "roi", "漏斗", "雷达", "营收", "省钱", "翻倍", "美元", "块",
        ),
    ),
    "people": (
        "人物与社媒",
        (
            "人物", "头像", "情绪", "角色", "手势", "character", "表情", "反应", "用户",
            "真人", "主讲", "评论", "弹幕", "社媒", "粉丝", "观众", "点赞",
        ),
    ),
    "comparison": (
        "比较与对照",
        (
            "比较", "对比", "版本", "双列", "并列", "comparison", "区别", "差别", "差异",
            "优缺点", "以前", "前后对比", "前后变化", "vs", "旧模式", "新模式", "天平", "取舍", "快慢", "碾压", "降到", "降价",
        ),
    ),
    "summary": (
        "结论与收束",
        (
            "总结", "收束", "结论", "概括", "summary", "回顾", "总之", "收尾", "定论", "印章",
            "盖章", "小票", "清单", "核心", "一句话总结", "记住",
        ),
    ),
    "orientation": (
        "横竖画幅交接",
        ("横竖", "横屏", "竖屏", "横转竖", "landscape", "portrait"),
    ),
    "cards": (
        "卡片与清单",
        (
            "卡片", "胶囊", "卡组", "信息卡", "card", "pill", "要点", "列表", "清单", "条目",
            "几个", "三个", "四个", "分类", "标签", "扑克", "翻牌", "画廊", "矩阵",
        ),
    ),
    "send": (
        "发送与提交",
        ("发送", "提交", "send", "submit", "发布", "推送", "导出"),
    ),
    "document": (
        "文档与报告",
        (
            "全文", "长文", "文档", "原文", "报告", "document", "配置", "文件",
            "说明书", "网页文章", ".env", "markdown", "论文", "研报", "政策", "表格", "excel",
        ),
    ),
    "reversal": (
        "破立与警示",
        (
            "误区", "谣言", "真相", "反转", "划掉", "打假", "错觉", "警报", "警告", "风险",
            "痛点", "踩坑", "别再", "错了", "颠覆", "打破", "不是而是", "旧价划掉",
        ),
    ),
    "hook": (
        "钩子与悬念",
        (
            "开场", "钩子", "震撼", "炸裂", "居然", "没想到", "为什么", "真相是", "揭晓",
            "重磅", "爆款", "第一眼", "吸睛", "hook", "intro", "hero",
        ),
    ),
}

UNIFIED_USES: dict[str, tuple[str, tuple[str, ...]]] = {
    "explain": ("讲解展开", ("讲解", "解释", "拆解", "原理", "机制", "段落", "介绍", "说明")),
    "recording-focus": ("录屏聚焦", ("录屏", "界面", "操作", "蒙版", "遮罩", "高亮", "标注", "演示", "浏览器")),
    "images": ("图文作品", ("图片", "作品", "海报", "画廊", "作品墙", "案例", "截图", "参考图")),
    "video-entry": ("实拍与视频", ("实拍", "空镜", "视频", "素材", "镜头", "航拍", "街头", "办公", "设备画面")),
    "handoff": ("章节与过渡", ("交接", "转场", "过渡", "接力", "下一段", "下一步", "章节", "切换")),
    "data": ("数据与算账", ("图表", "柱状图", "饼图", "曲线", "数值", "百分比", "价格", "成本", "roi", "排名")),
    "hook": ("开场钩子", ("开场", "钩子", "悬念", "片头", "震撼", "吸睛", "引入")),
    "verdict": ("总结定论", ("总结", "结论", "定论", "盖章", "清单", "收尾", "回顾", "建议")),
}

_STOP_TERMS = frozenset({
    "the", "and", "for", "with", "two", "one", "task", "tasks", "rows", "row",
    "from", "into", "this", "that", "are", "you", "your", "how", "use", "can",
})

_STOP_BIGRAMS = frozenset({
    "我们", "你们", "他们", "一下", "这个", "那个", "一个", "就是", "然后", "因为", "所以", "可以",
    "什么", "怎么", "没有", "不是", "还是", "已经", "大家", "其实", "时候", "的话", "一样", "这样",
    "来看", "看一", "现在", "这里", "那么", "如果", "自己", "非常", "真的", "需要", "直接", "开始",
})

# 将内置 primitives 的 M.* / NEED.* 映射到统一概念/用途
_SEMANTIC_TO_CONCEPTS: dict[str, list[str]] = {
    "M.HOOK": ["hook", "text"],
    "M.EMPHASIS": ["text", "focus"],
    "M.PUNCHLINE": ["text", "summary"],
    "M.DATA": ["data"],
    "M.TURN": ["reversal", "handoff"],
    "M.MECHANISM": ["process"],
    "M.STEP": ["process", "cards"],
    "M.LIST": ["cards"],
    "M.COMPARE": ["comparison"],
    "M.CHOICE": ["comparison", "cards"],
    "M.EXAMPLE": ["media", "cards"],
    "M.DEMO": ["media", "input"],
    "M.QUOTE": ["text", "document"],
    "M.ENDING": ["summary"],
    "M.TIMEPLACE": ["process"],
    "M.SPATIAL": ["process", "media"],
    "M.CHAPTER": ["handoff", "text"],
    "M.WARNING": ["reversal"],
    "M.MYTH": ["reversal", "comparison"],
}

_NEED_TO_USES: dict[str, list[str]] = {
    "NEED.EMPHASIS": ["hook", "verdict"],
    "NEED.QUANTITY": ["data"],
    "NEED.STRUCTURE": ["explain"],
    "NEED.CONTRAST": ["explain", "verdict"],
    "NEED.EVIDENCE": ["images", "recording-focus"],
    "NEED.IDENTITY": ["images"],
    "NEED.TRANSITION": ["handoff"],
}


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _extract_bigrams(text: str) -> set[str]:
    grams: set[str] = set()
    for run in _CJK_RUN_RE.findall(str(text or "")):
        for i in range(len(run) - 1):
            bg = run[i : i + 2]
            if bg not in _STOP_BIGRAMS:
                grams.add(bg)
    return grams


def _extract_terms(text: str) -> list[str]:
    raw_terms = re.split(r"[\s,，、/。；;：:！!？?（）()\[\]【】\"'“”‘’|\-]+", str(text or ""))
    out: list[str] = []
    seen: set[str] = set()
    for t in raw_terms:
        low = t.strip().casefold()
        if not low or low in _STOP_TERMS or low in seen:
            continue
        if _CJK_RUN_RE.search(low) or len(low) >= 2:
            seen.add(low)
            out.append(low)
    return out


def infer_concepts(text: str) -> list[str]:
    folded = str(text or "").casefold()
    return [cid for cid, (_, words) in UNIFIED_CONCEPTS.items() if any(w in folded for w in words)]


def infer_uses(text: str) -> list[str]:
    folded = str(text or "").casefold()
    return [uid for uid, (_, words) in UNIFIED_USES.items() if any(w in folded for w in words)]


def sanitize_component_id(raw: str) -> str:
    cleaned = re.sub(r"[^a-z0-9_]+", "_", str(raw or "").strip().lower()).strip("_")
    if not cleaned:
        raise ValueError("组件 ID 不能为空，请使用小写字母/数字/下划线（如 price_drop_card）")
    if cleaned[0].isdigit():
        cleaned = "c_" + cleaned
    if not _SAFE_ID_RE.match(cleaned):
        raise ValueError(f"组件 ID 不合法: {raw!r} -> {cleaned!r}（需 2-64 位小写字母、数字或下划线）")
    return cleaned


def _detect_stage_template_id(js_text: str, fallback_id: str) -> str:
    m = _REGISTER_RENDERER_RE.search(js_text or "")
    return m.group(1) if m else fallback_id


def _rebuild_custom_index(library_dir: Path) -> dict[str, Any]:
    items: list[dict[str, Any]] = []
    if library_dir.is_dir():
        for mf in sorted(library_dir.glob("*/manifest.json")):
            try:
                data = json.loads(mf.read_text(encoding="utf-8"))
                if isinstance(data, dict) and data.get("id"):
                    items.append({
                        "id": data["id"],
                        "kind": data.get("kind"),
                        "template_id": data.get("template_id") or data["id"],
                        "title": data.get("title", data["id"]),
                        "aspects": data.get("aspects", "both"),
                        "concepts": data.get("concepts", []),
                        "uses": data.get("uses", []),
                        "tags": data.get("tags", []),
                        "updated_at": data.get("updated_at") or data.get("created_at"),
                    })
            except Exception:
                continue
    index_obj = {
        "schema_version": 1,
        "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "count": len(items),
        "components": items,
    }
    library_dir.mkdir(parents=True, exist_ok=True)
    (library_dir / "index.json").write_text(
        json.dumps(index_obj, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return index_obj


def register_component(
    *,
    component_id: str,
    kind: str,
    title: str,
    entry_path: str | Path,
    description: str = "",
    tags: list[str] | tuple[str, ...] | None = None,
    concepts: list[str] | tuple[str, ...] | None = None,
    uses: list[str] | tuple[str, ...] | None = None,
    aspects: str = "both",
    energy: str = "mid",
    native_duration_s: float | None = None,
    template_id: str | None = None,
    css_path: str | Path | None = None,
    scene_name: str | None = None,
    extra_files: list[str | Path] | None = None,
    preview_path: str | Path | None = None,
    sample_data: dict[str, Any] | None = None,
    adaptation: str = "",
    source_origin: str = "custom",
    overwrite: bool = False,
    component_library_dir: Path | None = None,
) -> dict[str, Any]:
    """将新生成的组件规范化登记并持久化入库到 assets/component_library/<id>/。"""
    cid = sanitize_component_id(component_id)
    if kind not in CUSTOM_COMPONENT_KINDS:
        raise ValueError(f"不支持的组件形态: {kind!r}，可选: {', '.join(CUSTOM_COMPONENT_KINDS)}")
    if aspects not in ("both", "16:9", "9:16"):
        raise ValueError(f"不支持的画幅配置: {aspects!r}，可选: both / 16:9 / 9:16")
    if energy not in ("low", "mid", "high"):
        raise ValueError(f"不支持的能量档位: {energy!r}，可选: low / mid / high")

    src_entry = Path(entry_path).expanduser().resolve()
    if not src_entry.exists():
        raise FileNotFoundError(f"未找到组件入口文件或目录: {src_entry}")

    lib_dir = Path(component_library_dir).resolve() if component_library_dir else ASSETS_COMPONENT_LIBRARY_DIR.resolve()
    target_dir = lib_dir / cid
    if target_dir.exists():
        if not overwrite:
            raise FileExistsError(f"组件 {cid!r} 已存在（{target_dir}），如需更新请传入 overwrite=True / --overwrite")
        shutil.rmtree(target_dir)
    target_dir.mkdir(parents=True, exist_ok=True)

    copied_files: list[dict[str, Any]] = []
    entry_rel = ""
    css_rel = ""
    preview_rel = ""

    def _copy_single(src: Path, dst_name: str | None = None) -> str:
        name = dst_name or src.name
        dst = target_dir / name
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        rel = dst.relative_to(target_dir).as_posix()
        copied_files.append({
            "path": rel,
            "size": dst.stat().st_size,
            "sha256": _sha256_file(dst),
        })
        return rel

    if src_entry.is_dir():
        if kind != "remotion_ref":
            raise ValueError(f"仅 remotion_ref 支持目录入口，当前 kind={kind!r} 请提供具体入口文件")
        dst_sub = target_dir / "project"
        shutil.copytree(
            src_entry,
            dst_sub,
            ignore=shutil.ignore_patterns("node_modules", ".git", "__pycache__", ".DS_Store"),
        )
        for fp in sorted(dst_sub.rglob("*")):
            if fp.is_file():
                rel = fp.relative_to(target_dir).as_posix()
                copied_files.append({
                    "path": rel,
                    "size": fp.stat().st_size,
                    "sha256": _sha256_file(fp),
                })
        # 优先挑一个 tsx/ts/jsx/js 源码文件作为展示入口
        tsx_candidates = [
            f["path"] for f in copied_files
            if Path(f["path"]).suffix.lower() in (".tsx", ".ts", ".jsx", ".js")
        ]
        entry_rel = tsx_candidates[0] if tsx_candidates else "project"
    else:
        if kind == "lottie":
            # 校验为有效 JSON
            parsed_lottie = json.loads(src_entry.read_text(encoding="utf-8"))
            if not isinstance(parsed_lottie, dict):
                raise ValueError("Lottie 文件必须是合法的 JSON 对象")
        default_name = {
            "stage_plugin": "plugin.js",
            "html_clip": "index.html",
            "lottie": "animation.json",
            "manim_scene": "scene.py",
            "remotion_ref": src_entry.name,
        }[kind]
        entry_rel = _copy_single(src_entry, default_name)

    resolved_tpl_id = cid
    if kind == "stage_plugin":
        js_content = (target_dir / entry_rel).read_text(encoding="utf-8")
        detected = _detect_stage_template_id(js_content, cid)
        resolved_tpl_id = sanitize_component_id(template_id) if template_id else detected
        if css_path is not None:
            src_css = Path(css_path).expanduser().resolve()
            if not src_css.is_file():
                shutil.rmtree(target_dir, ignore_errors=True)
                raise FileNotFoundError(f"未找到配套 CSS 文件: {src_css}")
            css_rel = _copy_single(src_css, "plugin.css")

    if preview_path is not None:
        src_prev = Path(preview_path).expanduser().resolve()
        if not src_prev.is_file():
            shutil.rmtree(target_dir, ignore_errors=True)
            raise FileNotFoundError(f"未找到预览图文件: {src_prev}")
        preview_rel = _copy_single(src_prev, f"preview{src_prev.suffix.lower() or '.jpg'}")

    for ef in extra_files or []:
        ef_path = Path(ef).expanduser().resolve()
        if ef_path.is_file():
            _copy_single(ef_path, f"assets/{ef_path.name}")

    clean_tags = [str(t).strip() for t in (tags or []) if str(t).strip()]
    basis_text = " ".join([cid, resolved_tpl_id, title, description, " ".join(clean_tags)])
    final_concepts = list(dict.fromkeys([c for c in (concepts or []) if c in UNIFIED_CONCEPTS] or infer_concepts(basis_text)))
    final_uses = list(dict.fromkeys([u for u in (uses or []) if u in UNIFIED_USES] or infer_uses(basis_text)))

    if not adaptation:
        adaptation = {
            "stage_plugin": f"在 storyboard.json 场景中直接设置 template='{resolved_tpl_id}'，无需拷贝 JS/CSS 即可全局直出渲染。",
            "html_clip": "通过 make_video.py ext html 锁帧导出 MP4，放入项目 assets/own/ 后在分镜中引用。",
            "lottie": "在 storyboard.json 中设置 template='lottie_showcase'（或任意场景 lottie_overlays）并指向该 JSON。",
            "manim_scene": f"通过 make_video.py ext manim --script <入口> --scene {scene_name or '<场景类名>'} 渲染 MP4/透明 MOV。",
            "remotion_ref": "复制源码工程到工作目录替换文案与素材后用 Remotion 渲染，或提炼动效为 stage_plugin。",
        }[kind]

    now_iso = datetime.now(timezone.utc).isoformat(timespec="seconds")
    manifest: dict[str, Any] = {
        "schema_version": 1,
        "id": cid,
        "kind": kind,
        "template_id": resolved_tpl_id if kind == "stage_plugin" else cid,
        "title": str(title).strip() or cid,
        "description": str(description).strip(),
        "concepts": final_concepts,
        "uses": final_uses,
        "tags": clean_tags,
        "aspects": aspects,
        "energy": energy,
        "native_duration_s": float(native_duration_s) if native_duration_s is not None else None,
        "entry": entry_rel,
        "entry_css": css_rel or None,
        "scene_name": str(scene_name).strip() if scene_name else None,
        "preview": preview_rel or None,
        "sample_data": sample_data if isinstance(sample_data, dict) else None,
        "adaptation": adaptation,
        "source_origin": str(source_origin or "custom").strip(),
        "files": copied_files,
        "created_at": now_iso,
        "updated_at": now_iso,
    }
    (target_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    _rebuild_custom_index(lib_dir)
    manifest["library_dir"] = str(target_dir)
    return manifest


def promote_project_stage_plugin(
    project_dir: str | Path,
    *,
    component_id: str | None = None,
    title: str = "",
    description: str = "",
    tags: list[str] | tuple[str, ...] | None = None,
    aspects: str = "both",
    energy: str = "mid",
    template_id: str | None = None,
    overwrite: bool = False,
    component_library_dir: Path | None = None,
) -> dict[str, Any]:
    """优先沉淀独立插件，兼容只含单个自由组件的 v3 项目。"""
    proj = Path(project_dir).expanduser().resolve()
    js_path = proj / "custom_stage.js"
    if not js_path.is_file():
        js_path = proj / "scenes.js"
    css_path = js_path.with_suffix(".css")
    js_text = js_path.read_text(encoding="utf-8")
    if js_path.name == "scenes.js" and len(_REGISTER_RENDERER_RE.findall(js_text)) != 1:
        raise ValueError("请将要沉淀的单个场景独立为 custom_stage.js，避免带入整片逻辑")
    detected_tpl = _detect_stage_template_id(js_text, proj.name)
    cid = sanitize_component_id(component_id or template_id or detected_tpl)
    # 文件夹 ID 需要规范化，JS 注册名则区分大小写且允许连字符。
    final_tpl = sanitize_component_id(template_id) if template_id else detected_tpl
    return register_component(
        component_id=cid,
        kind="stage_plugin",
        title=title or f"{final_tpl}（沉淀自 {proj.name}）",
        entry_path=js_path,
        css_path=css_path if css_path.is_file() else None,
        description=description or f"从项目 {proj.name} 沉淀的共享舞台插件组件。",
        tags=tags,
        aspects=aspects,
        energy=energy,
        template_id=template_id,
        source_origin=f"project:{proj.name}",
        overwrite=overwrite,
        component_library_dir=component_library_dir,
    )


def remove_component(component_id: str, *, component_library_dir: Path | None = None) -> bool:
    """从自建组件库中移除指定组件并刷新索引。"""
    cid = sanitize_component_id(component_id)
    lib_dir = Path(component_library_dir).resolve() if component_library_dir else ASSETS_COMPONENT_LIBRARY_DIR.resolve()
    target_dir = lib_dir / cid
    if not target_dir.is_dir():
        return False
    shutil.rmtree(target_dir)
    _rebuild_custom_index(lib_dir)
    return True


def resolve_library_stage_plugins(
    storyboard: dict[str, Any],
    *,
    component_library_dir: Path | None = None,
) -> tuple[list[Path], list[Path]]:
    """按项目声明及场景渲染器按需加载舞台插件，保留旧 template 入口。"""
    lib_dir = Path(component_library_dir).resolve() if component_library_dir else ASSETS_COMPONENT_LIBRARY_DIR.resolve()
    if not lib_dir.is_dir():
        return [], []

    needed: list[str] = []
    seen_needed: set[str] = set()

    def _add_need(val: Any) -> None:
        s = str(val or "").strip()
        if s and s not in seen_needed:
            seen_needed.add(s)
            needed.append(s)

    meta = storyboard.get("meta") if isinstance(storyboard, dict) else None
    if isinstance(meta, dict):
        comps = meta.get("components")
        if isinstance(comps, str):
            _add_need(comps)
        elif isinstance(comps, list):
            for c in comps:
                _add_need(c)

    scenes = storyboard.get("scenes") if isinstance(storyboard, dict) else None
    if isinstance(scenes, list):
        for sc in scenes:
            if isinstance(sc, dict):
                for field in ("template", "renderer", "scene", "component"):
                    _add_need(sc.get(field))

    if not needed:
        return [], []

    # 扫描全局自建库中的 stage_plugin，建立 id / template_id -> manifest 映射
    by_key: dict[str, tuple[Path, dict[str, Any]]] = {}
    for mf in sorted(lib_dir.glob("*/manifest.json")):
        try:
            data = json.loads(mf.read_text(encoding="utf-8"))
        except Exception:
            continue
        if not isinstance(data, dict) or data.get("kind") != "stage_plugin":
            continue
        comp_dir = mf.parent
        cid = str(data.get("id") or "").strip()
        tid = str(data.get("template_id") or cid).strip()
        if cid:
            by_key[cid] = (comp_dir, data)
        if tid:
            by_key[tid] = (comp_dir, data)

    css_out: list[Path] = []
    js_out: list[Path] = []
    seen_css: set[Path] = set()
    seen_js: set[Path] = set()

    for key in needed:
        hit = by_key.get(key)
        if not hit:
            continue
        comp_dir, data = hit
        if data.get("entry_css"):
            cp = (comp_dir / str(data["entry_css"])).resolve()
            if cp.is_file() and cp not in seen_css:
                seen_css.add(cp)
                css_out.append(cp)
        if data.get("entry"):
            jp = (comp_dir / str(data["entry"])).resolve()
            if jp.is_file() and jp not in seen_js:
                seen_js.add(jp)
                js_out.append(jp)

    return css_out, js_out


# ---------------------------------------------------------------------------
# 自由资产池统一加载器（已彻底去除内置 65 套固定模板池）
# ---------------------------------------------------------------------------

def _load_builtin_items() -> list[dict[str, Any]]:
    return []


def _load_custom_items(component_library_dir: Path | None = None) -> list[dict[str, Any]]:
    lib_dir = Path(component_library_dir).resolve() if component_library_dir else ASSETS_COMPONENT_LIBRARY_DIR.resolve()
    if not lib_dir.is_dir():
        return []
    items: list[dict[str, Any]] = []
    mode_map = {
        "stage_plugin": "direct_stage",
        "html_clip": "ext_html",
        "lottie": "direct_lottie",
        "manim_scene": "ext_manim",
        "remotion_ref": "adapt_remotion",
    }
    for mf in sorted(lib_dir.glob("*/manifest.json")):
        try:
            data = json.loads(mf.read_text(encoding="utf-8"))
        except Exception:
            continue
        if not isinstance(data, dict) or not data.get("id"):
            continue
        cid = str(data["id"])
        kind = str(data.get("kind") or "stage_plugin")
        comp_dir = mf.parent
        entry_paths: list[str] = []
        if data.get("entry"):
            ep = (comp_dir / str(data["entry"])).resolve()
            if ep.exists():
                entry_paths.append(str(ep))
        if data.get("entry_css"):
            cp = (comp_dir / str(data["entry_css"])).resolve()
            if cp.exists():
                entry_paths.append(str(cp))
        title = str(data.get("title") or cid)
        desc = str(data.get("description") or "")
        tags = [str(t) for t in (data.get("tags") or [])]
        tpl_id = str(data.get("template_id") or cid)
        search_text = " ".join([cid, tpl_id, title, desc, " ".join(tags), str(data.get("adaptation") or "")])
        concepts = list(dict.fromkeys([str(c) for c in (data.get("concepts") or [])] + infer_concepts(search_text)))
        uses = list(dict.fromkeys([str(u) for u in (data.get("uses") or [])] + infer_uses(search_text)))

        items.append({
            "uid": f"custom:{cid}",
            "id": tpl_id if kind == "stage_plugin" else cid,
            "component_id": cid,
            "source": "custom",
            "source_label": SOURCE_LABELS["custom"],
            "kind": kind,
            "render_mode": mode_map.get(kind, "direct_stage"),
            "title": title,
            "description": desc or title,
            "category": kind,
            "aspects": str(data.get("aspects") or "both"),
            "energy": str(data.get("energy") or "mid"),
            "concepts": concepts,
            "uses": uses,
            "tags": tags,
            "native_duration_s": data.get("native_duration_s"),
            "entry_paths": entry_paths,
            "adaptation": str(data.get("adaptation") or ""),
            "sample_data": data.get("sample_data"),
            "source_origin": data.get("source_origin"),
            "available": bool(entry_paths),
            "search_text": search_text,
        })
    return items


def _load_fredtalk_items(
    *,
    fredtalk_dir: Path | None = None,
    access: str = "installed",
) -> list[dict[str, Any]]:
    ft_root = Path(fredtalk_dir).resolve() if fredtalk_dir else FREDTALK_DIR.resolve()
    scripts_dir = ft_root / "skills" / "fred-remotion-output" / "scripts"
    catalog_json = ft_root / "library" / "catalog.json"
    if not (scripts_dir.is_dir() and catalog_json.is_file()):
        return []

    # 优先纯 Python 内存复用 FredTalk 自带的归一化与元数据逻辑（快且准）
    added_path = False
    if str(scripts_dir) not in sys.path:
        sys.path.insert(0, str(scripts_dir))
        added_path = True
    # FredTalk 脚本内部大量使用 Path.read_text() 的默认编码；中文 Windows 下会按 GBK
    # 解码 UTF-8 JSON 而抛错，导致整个 FredTalk 组件池静默归零。此处仅在该调用期间
    # 把未显式指定 encoding 的读取补成 UTF-8，显式 encoding 的调用不受影响。
    _orig_read_text = Path.read_text

    def _read_text_utf8(self: Path, encoding: str | None = None, errors: str | None = None):  # type: ignore[no-untyped-def]
        return _orig_read_text(self, encoding=encoding or "utf-8", errors=errors)

    Path.read_text = _read_text_utf8  # type: ignore[method-assign]
    try:
        from common import load_references  # type: ignore
        from library_matching import match_metadata  # type: ignore

        _, normalized = load_references(ft_root)
        raw_rows = list(normalized.get("components") or []) + list(normalized.get("clips") or [])
        cat_data = json.loads(catalog_json.read_text(encoding="utf-8"))
        by_id = {(e.get("referenceId") or e["id"]): e for e in (cat_data.get("items") or [])}

        items: list[dict[str, Any]] = []
        for row in raw_rows:
            if row.get("libraryDisposition") or row.get("status", "keep") != "keep":
                continue
            avail_obj = row.get("sourceAvailability") or {}
            is_avail = bool(avail_obj.get("available", True))
            auth_req = bool(avail_obj.get("authRequired", False))
            if access == "installed" and not is_avail:
                continue
            if access == "public" and auth_req:
                continue

            meta = match_metadata(ft_root, row)
            cat_item = by_id.get(row["id"], {})
            label = str(meta.get("label") or cat_item.get("label") or row["id"])
            title = str(cat_item.get("title") or row.get("title") or label)
            action = str(meta.get("action") or "")
            seg_role = str(meta.get("segmentRole") or "")
            adaptation = str(meta.get("adaptation") or "复制源码工程到工作目录替换文案与素材后渲染，或提炼为 stage_plugin。")
            tags = [str(t) for t in (meta.get("tags") or [])]
            src_files = row.get("sourceFiles") or []
            entry_paths = [
                str((ft_root / sf["path"]).resolve())
                for sf in src_files
                if isinstance(sf, dict) and sf.get("path") and (ft_root / sf["path"]).exists()
            ]
            search_text = str(meta.get("searchText") or " ".join([row["id"], label, title, action, " ".join(tags)]))
            # 尊重 FredTalk 人工审核过的 conceptIds / useIds，仅在缺失时才由标题+动作推导，防止被通用话术污染
            raw_concepts = [c for c in (meta.get("conceptIds") or []) if c in UNIFIED_CONCEPTS]
            concepts = list(dict.fromkeys(raw_concepts)) if raw_concepts else infer_concepts(f"{title} {action} {' '.join(tags)}")
            raw_uses = [u for u in (meta.get("useIds") or []) if u in UNIFIED_USES]
            uses = list(dict.fromkeys(raw_uses)) if raw_uses else infer_uses(f"{title} {action} {' '.join(tags)}")

            items.append({
                "uid": f"fredtalk:{row['id']}",
                "id": label,
                "candidate_id": row["id"],
                "source": "fredtalk",
                "source_label": SOURCE_LABELS["fredtalk"],
                "kind": str(row.get("recordType") or "component"),
                "render_mode": "adapt_remotion",
                "title": title,
                "description": action or title,
                "segment_role": seg_role,
                "category": str(meta.get("category") or "FredTalk"),
                "aspects": "both",
                "energy": "mid",
                "concepts": concepts,
                "uses": uses,
                "tags": tags,
                "native_duration_s": meta.get("nativeDurationSeconds"),
                "entry_paths": entry_paths,
                "adaptation": adaptation,
                "sample_data": None,
                "available": is_avail,
                "auth_required": auth_req,
                "search_text": search_text,
            })
        return items
    except Exception:
        return []
    finally:
        Path.read_text = _orig_read_text  # type: ignore[method-assign]
        if added_path and str(scripts_dir) in sys.path:
            try:
                sys.path.remove(str(scripts_dir))
            except ValueError:
                pass


def _load_broll_items(
    *,
    project_dir: Path | None = None,
    exclude_project: str | None = None,
    include_cooling: bool = False,
) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    recent_broll = get_recent_broll_usage(exclude_project=exclude_project)

    # 1. 项目自有实拍/录屏素材（assets/own/）优先且免冷却
    if project_dir is not None:
        own_dir = Path(project_dir).expanduser().resolve() / "assets" / "own"
        if own_dir.is_dir():
            for fp in sorted(own_dir.rglob("*")):
                if not fp.is_file():
                    continue
                ext = fp.suffix.lower()
                if ext in VIDEO_EXTS:
                    mkind = "video"
                elif ext in IMAGE_EXTS:
                    mkind = "image"
                else:
                    continue
                rel = fp.relative_to(own_dir).as_posix()
                stem = fp.stem.replace("_", " ").replace("-", " ")
                search_text = f"自有素材 实拍 录屏 {rel} {stem}"
                items.append({
                    "uid": f"broll:own/{rel}",
                    "id": fp.name,
                    "source": "broll",
                    "source_label": "项目自有素材",
                    "kind": mkind,
                    "render_mode": "direct_media",
                    "title": f"[自有] {fp.stem}",
                    "description": f"项目自有 {mkind} 素材 ({rel})，优先使用且免冷却。",
                    "category": "own_media",
                    "aspects": "both",
                    "energy": "low",
                    "concepts": list(dict.fromkeys(["media"] + infer_concepts(search_text))),
                    "uses": list(dict.fromkeys(["video-entry", "images", "recording-focus"] + infer_uses(search_text))),
                    "tags": ["自有素材", "实拍", mkind] + _extract_terms(stem),
                    "native_duration_s": None,
                    "entry_paths": [str(fp.resolve())],
                    "adaptation": f"在 storyboard.json 中用 framed_media_callout 或 media_clips 直接引用 {fp.name}。",
                    "sample_data": None,
                    "is_own": True,
                    "cooling_projects": [],
                    "available": True,
                    "search_text": search_text,
                })

    # 2. 全局共享实拍/摄影素材池（assets/broll_library/）
    for row in list_local_library_assets("all", include_retired=False):
        fp = Path(str(row.get("path") or ""))
        if not fp.is_file():
            continue
        sha = str(row.get("sha256") or "")
        cooling_projs = list(recent_broll.get(sha, [])) if sha else []
        if cooling_projs and not include_cooling:
            continue
        mkind = str(row.get("type") or "video")
        tags = [str(t) for t in (row.get("tags") or [])]
        title = str(row.get("title") or fp.stem)
        w = int(row.get("width") or 0)
        h = int(row.get("height") or 0)
        aspect = "9:16" if (h > w and w > 0) else ("16:9" if (w > h and h > 0) else "both")
        search_text = " ".join([fp.stem, title, " ".join(tags), mkind, "实拍 空镜 视频 素材"])
        items.append({
            "uid": f"broll:{row.get('rel_path') or fp.name}",
            "id": fp.name,
            "source": "broll",
            "source_label": SOURCE_LABELS["broll"],
            "kind": mkind,
            "render_mode": "direct_media",
            "title": title,
            "description": f"共享库 {mkind} ({w}x{h})" if w and h else f"共享库 {mkind}",
            "category": "shared_broll",
            "aspects": aspect,
            "energy": "low",
            "concepts": list(dict.fromkeys(["media"] + infer_concepts(search_text))),
            "uses": list(dict.fromkeys((["video-entry"] if mkind == "video" else ["images"]) + infer_uses(search_text))),
            "tags": tags,
            "native_duration_s": row.get("duration"),
            "entry_paths": [str(fp.resolve())],
            "adaptation": "以 framed_media_callout（自适应清晰画框）或高清原生全屏（符合风格时）嵌入分镜。",
            "sample_data": None,
            "sha256": sha,
            "is_own": False,
            "cooling_projects": cooling_projs,
            "available": True,
            "search_text": search_text,
        })
    return items


def _parse_skill_md_header(md_path: Path) -> tuple[str, str]:
    try:
        text = md_path.read_text(encoding="utf-8", errors="replace")[:2500]
    except Exception:
        return md_path.parent.name, ""
    name = md_path.parent.name
    desc = ""
    if text.startswith("---"):
        parts = text.split("---", 2)
        if len(parts) >= 3:
            fm = parts[1]
            m_name = re.search(r"^name:\s*(.+)$", fm, re.MULTILINE)
            m_desc = re.search(r"^description:\s*(.+)$", fm, re.MULTILINE)
            if m_name:
                name = m_name.group(1).strip().strip("'\"")
            if m_desc:
                desc = m_desc.group(1).strip().strip("'\"")
            body = parts[2].strip()
        else:
            body = text
    else:
        body = text
    if not desc:
        for line in body.splitlines():
            clean = line.strip().lstrip("#").strip()
            if clean and len(clean) >= 6:
                desc = clean[:160]
                break
    return name, desc


def _load_ext_skill_items(vendor_dir: Path | None = None) -> list[dict[str, Any]]:
    vdir = Path(vendor_dir).resolve() if vendor_dir else VENDOR_DIR.resolve()
    if not vdir.is_dir():
        return []
    roots = [
        ("iart-motion-skills", vdir / "iart-motion-skills"),
        ("motionmaxxing", vdir / "motionmaxxing"),
        ("vibe-knowledge-video", vdir / "vibe-knowledge-video"),
        ("lottiefiles-motion-design", vdir / "human-video-knowledge" / "upstream" / "LottieFiles__motion-design-skill"),
    ]
    items: list[dict[str, Any]] = []
    for pack_id, root in roots:
        if not root.is_dir():
            continue
        for sk in sorted(root.rglob("SKILL.md")):
            if ".git" in sk.parts:
                continue
            sk_name, sk_desc = _parse_skill_md_header(sk)
            search_text = f"{pack_id} {sk.parent.name} {sk_name} {sk_desc}"
            items.append({
                "uid": f"ext_skill:{pack_id}/{sk.parent.name}",
                "id": sk.parent.name,
                "source": "ext_skill",
                "source_label": SOURCE_LABELS["ext_skill"],
                "kind": "skill_guide",
                "render_mode": "guide_ref",
                "title": f"[{pack_id}] {sk_name}",
                "description": sk_desc or f"{pack_id} 动效配方指南",
                "category": pack_id,
                "aspects": "both",
                "energy": "mid",
                "concepts": infer_concepts(search_text),
                "uses": infer_uses(search_text),
                "tags": [pack_id, sk.parent.name] + _extract_terms(sk_name),
                "native_duration_s": None,
                "entry_paths": [str(sk.resolve())],
                "adaptation": "阅读该 SKILL.md 配方编写新组件后，用 make_video.py hub add 沉淀到自建组件库即可反复复用。",
                "sample_data": None,
                "available": True,
                "search_text": search_text,
            })
    return items


def load_all_hub_assets(
    *,
    sources: list[str] | tuple[str, ...] | None = None,
    fredtalk_access: str = "installed",
    project_dir: Path | None = None,
    exclude_project: str | None = None,
    include_cooling_broll: bool = False,
    component_library_dir: Path | None = None,
    fredtalk_dir: Path | None = None,
    vendor_dir: Path | None = None,
) -> list[dict[str, Any]]:
    """按需汇聚全部五大资产池条目并归一化为统一结构。"""
    wanted = set(sources) if sources else set(ALL_SOURCES)
    items: list[dict[str, Any]] = []
    if "builtin" in wanted:
        items.extend(_load_builtin_items())
    if "custom" in wanted:
        items.extend(_load_custom_items(component_library_dir=component_library_dir))
    if "fredtalk" in wanted:
        items.extend(_load_fredtalk_items(fredtalk_dir=fredtalk_dir, access=fredtalk_access))
    if "broll" in wanted:
        items.extend(
            _load_broll_items(
                project_dir=project_dir,
                exclude_project=exclude_project,
                include_cooling=include_cooling_broll,
            )
        )
    if "ext_skill" in wanted:
        items.extend(_load_ext_skill_items(vendor_dir=vendor_dir))
    return items


# ---------------------------------------------------------------------------
# 融合语义检索引擎
# ---------------------------------------------------------------------------

def _spread_across_sources(scored: list[tuple[float, dict[str, Any]]], bucket_span: float = 8.0) -> list[dict[str, Any]]:
    """相近得分桶内跨资产池轮询（Round-Robin），避免单一资产库垄断前几名。"""
    if not scored:
        return []
    ordered: list[dict[str, Any]] = []
    idx = 0
    n = len(scored)
    while idx < n:
        top_score = scored[idx][0]
        end = idx + 1
        while end < n and (top_score - scored[end][0]) <= bucket_span:
            end += 1
        chunk = [row for _, row in scored[idx:end]]
        buckets: dict[str, list[dict[str, Any]]] = {}
        for item in chunk:
            buckets.setdefault(item["source"], []).append(item)
        # 按每个桶内最高分先后顺序轮流取出
        src_order = sorted(buckets.keys(), key=lambda s: -float(buckets[s][0].get("score", 0.0)))
        while any(buckets[s] for s in src_order):
            for s in src_order:
                if buckets[s]:
                    ordered.append(buckets[s].pop(0))
        idx = end
    return ordered


def _rank_items(
    items: list[dict[str, Any]],
    query: str,
    *,
    aspect: str = "16:9",
    motion_boost: str = "standard",
    usage_history: dict[str, float] | None = None,
    used_counts: dict[str, int] | None = None,
    prev_uid: str | None = None,
    exclude_uids: set[str] | None = None,
    prefer_direct: bool = True,
) -> list[dict[str, Any]]:
    q = str(query or "").strip()
    folded_q = q.casefold()
    wanted_concepts = infer_concepts(q)
    wanted_uses = infer_uses(q)
    q_terms = _extract_terms(q)
    q_bigrams = _extract_bigrams(q)
    q_concept_words = list(dict.fromkeys(
        w
        for c in wanted_concepts
        for w in UNIFIED_CONCEPTS[c][1]
        if w in folded_q
    ))
    q_use_words = list(dict.fromkeys(
        w
        for u in wanted_uses
        for w in UNIFIED_USES[u][1]
        if w in folded_q
    ))
    wanted_sems: set[str] = set()
    wanted_needs: set[str] = set()
    wanted_domains: set[str] = set()

    total = max(len(items), 1)
    concept_freq = {
        c: sum(1 for it in items if c in (it.get("concepts") or []))
        for c in wanted_concepts
    }
    hist = usage_history or {}
    used = used_counts or {}
    excl = exclude_uids or set()

    scored: list[tuple[float, dict[str, Any]]] = []
    for it in items:
        uid = it["uid"]
        short_id = it["id"]
        if uid in excl or short_id in excl:
            continue

        text_low = str(it.get("search_text") or "").casefold()
        title_low = str(it.get("title") or "").casefold()
        id_low = short_id.casefold()
        it_concepts = set(it.get("concepts") or [])
        it_uses = set(it.get("uses") or [])

        matched_concepts = [c for c in wanted_concepts if c in it_concepts]
        matched_uses = [u for u in wanted_uses if u in it_uses]
        literal_terms = [t for t in q_terms if t in text_low]
        matched_kw = [w for w in dict.fromkeys(q_concept_words + q_use_words) if w in text_low]
        matched_grams = sorted(q_bigrams & _extract_bigrams(text_low))

        # 针对内置原语（或带语义标注的自建组件）的意图匹配
        it_sems = set(it.get("semantics") or [])
        it_needs = set(it.get("needs") or [])
        it_domains = set(it.get("domains") or [])
        sem_hits = wanted_sems & it_sems
        need_hits = wanted_needs & it_needs
        dom_hits = wanted_domains & it_domains

        if q and not (
            matched_concepts
            or matched_uses
            or literal_terms
            or matched_kw
            or len(matched_grams) >= 2
            or sem_hits
            or need_hits
        ):
            continue

        score = 0.0
        reasons: list[str] = []

        # 1. ID / 标题精确命中
        if folded_q and (folded_q == id_low or folded_q in title_low):
            score += 90.0
            reasons.append("标题/ID精准命中")

        # 2. 原词与概念关键词直接命中（对所有资产池完全平等）
        kw_hits = list(dict.fromkeys(literal_terms + matched_kw))
        if kw_hits:
            score += min(len(kw_hits), 5) * 22.0
            # 标题直接命中具体关键词额外加分
            title_kw = [w for w in kw_hits if w in title_low]
            if title_kw:
                score += min(len(title_kw), 3) * 14.0
            reasons.append("关键词命中:" + "、".join(kw_hits[:4]))

        # 3. 视觉概念稀缺度加权（IDF）
        if matched_concepts:
            c_score = sum(12.0 + 28.0 * (1.0 - concept_freq[c] / total) for c in matched_concepts)
            if len(matched_concepts) == len(wanted_concepts) and len(wanted_concepts) >= 2:
                c_score += 20.0
            score += c_score
            reasons.append("视觉概念:" + "、".join(UNIFIED_CONCEPTS[c][0] for c in matched_concepts[:3]))

        # 4. 任务用途匹配
        if matched_uses:
            u_score = 18.0 * len(matched_uses)
            if len(matched_uses) == len(wanted_uses) and len(wanted_uses) >= 2:
                u_score += 12.0
            score += u_score
            reasons.append("用途:" + "、".join(UNIFIED_USES[u][0] for u in matched_uses[:2]))

        # 5. 中文二字词模糊匹配
        if matched_grams:
            score += 5.0 * min(len(matched_grams), 8)
            if not kw_hits:
                reasons.append("语义词组:" + "、".join(matched_grams[:4]))

        # 6. 内置原语语义与题材亲和（封顶 16 分，避免单方面碾压 FredTalk 与自建库）
        if sem_hits or need_hits:
            score += min(16.0, 6.0 * len(sem_hits) + 5.0 * len(need_hits) + 4.0 * len(dom_hits))

        # 7. 画幅兼容
        it_aspect = str(it.get("aspects") or "both")
        if aspect == "9:16" and it_aspect == "16:9":
            score -= 35.0
            reasons.append("需适配竖屏")
        elif aspect == "16:9" and it_aspect == "9:16":
            score -= 22.0
            reasons.append("竖屏素材建议入手机画框")

        # 8. 动效能量档位亲和
        energy = str(it.get("energy") or "mid")
        if motion_boost == "high" and energy in ("mid", "high"):
            score += 8.0
        elif motion_boost == "engaging" and energy == "mid":
            score += 5.0

        # 9. 自有素材与直出可执行轻微加分
        if it.get("is_own"):
            score += 25.0
            reasons.append("项目自有素材优先")
        if prefer_direct and it.get("render_mode") in ("direct_stage", "direct_lottie", "direct_media"):
            score += 6.0
        if it.get("source") == "custom":
            score += 4.0  # 鼓励团队沉淀的新组件被平等看见

        # 10. 跨片防撞脸与片内防重复
        hist_penalty = float(hist.get(short_id, 0.0))
        if hist_penalty > 0:
            score -= min(28.0, hist_penalty * 14.0)
            reasons.append("近期项目用过(已降权)")
        if used.get(uid, 0) > 0:
            score -= 40.0 * used[uid]
        if prev_uid and uid == prev_uid:
            score -= 80.0
        if it.get("cooling_projects"):
            score -= 45.0
            reasons.append("素材处于冷却期")

        if not q:
            score += 10.0

        enriched = dict(it)
        enriched.pop("search_text", None)
        enriched["score"] = round(score, 1)
        enriched["reasons"] = reasons or ["通用匹配"]
        scored.append((enriched["score"], enriched))

    scored.sort(key=lambda pair: (-pair[0], pair[1]["uid"]))
    return _spread_across_sources(scored)


def recommend_hub_for_shots(
    shots: list[dict[str, Any]], *, component_library_dir: Path | None = None, top_k: int = 2,
) -> dict[str, Any]:
    """只推荐可直出的自建插件。沿用统一词典和排序，不用无关候选凑比例。"""
    plugins = [
        item for item in _load_custom_items(component_library_dir)
        if item["kind"] == "stage_plugin" and any(p.endswith(".js") for p in item["entry_paths"])
    ]
    results = []
    for shot in shots:
        vision = str(shot.get("visual_vision") or "").strip()
        query = " ".join((str(shot.get("said") or ""), "" if vision.startswith("待 AI") else vision)).strip()
        ranked = _rank_items(plugins, query) if query else []
        candidates = [
            {"id": item["id"], "title": item["title"], "score": item["score"],
             "reason": "；".join(item["reasons"])}
            for item in ranked[:max(0, top_k)]
        ]
        results.append({"id": shot.get("id"), "hub_candidates": candidates})
    eligible = sum(bool(r["hub_candidates"]) for r in results)
    remix = min(eligible, round(len(results) * 0.6))
    return {"shots": results, "reuse_plan": {
        "target_ratio": 0.6, "total": len(results), "eligible": eligible,
        "remix": remix, "original": len(results) - remix,
    }}


def search_hub(
    query: str = "",
    *,
    sources: list[str] | tuple[str, ...] | None = None,
    aspect: str = "16:9",
    motion_boost: str = "standard",
    top_k: int = 8,
    per_source_k: int = 3,
    project_name: str | None = None,
    project_dir: Path | None = None,
    exclude_ids: list[str] | tuple[str, ...] | None = None,
    fredtalk_access: str = "installed",
    include_cooling_broll: bool = False,
    component_library_dir: Path | None = None,
    fredtalk_dir: Path | None = None,
    vendor_dir: Path | None = None,
) -> dict[str, Any]:
    """统一语义检索：一次召回五大资产池并给出综合混排 Top-K 与分池最优推荐。"""
    items = load_all_hub_assets(
        sources=sources,
        fredtalk_access=fredtalk_access,
        project_dir=project_dir,
        exclude_project=project_name,
        include_cooling_broll=include_cooling_broll,
        component_library_dir=component_library_dir,
        fredtalk_dir=fredtalk_dir,
        vendor_dir=vendor_dir,
    )
    hist: dict[str, float] = {}
    ranked = _rank_items(
        items,
        query,
        aspect=aspect,
        motion_boost=motion_boost,
        usage_history=hist,
        exclude_uids=set(exclude_ids or []),
    )

    by_source: dict[str, list[dict[str, Any]]] = {}
    for row in ranked:
        s = row["source"]
        bucket = by_source.setdefault(s, [])
        if len(bucket) < max(1, int(per_source_k)):
            bucket.append(row)

    pool_counts: dict[str, int] = {}
    for it in items:
        pool_counts[it["source"]] = pool_counts.get(it["source"], 0) + 1

    return {
        "query": query,
        "aspect": aspect,
        "motion_boost": motion_boost,
        "detected_concepts": [UNIFIED_CONCEPTS[c][0] for c in infer_concepts(query)],
        "detected_uses": [UNIFIED_USES[u][0] for u in infer_uses(query)],
        "pool_counts": pool_counts,
        "total_matched": len(ranked),
        "results": ranked[: max(1, int(top_k))],
        "by_source": by_source,
    }


# ---------------------------------------------------------------------------
# 整篇文案一键分幕配料（纯文案 / 口播双模式）
# ---------------------------------------------------------------------------

def _parse_srt_segments(raw_text: str) -> list[dict[str, Any]]:
    blocks = re.split(r"\r?\n\s*\r?\n", raw_text.strip())
    segs: list[dict[str, Any]] = []
    time_re = re.compile(r"(\d+:\d+:\d+[,.]\d+)\s*-->\s*(\d+:\d+:\d+[,.]\d+)")
    for b in blocks:
        lines = [ln.strip() for ln in b.splitlines() if ln.strip()]
        if not lines:
            continue
        ts_idx = next((i for i, ln in enumerate(lines) if time_re.search(ln)), -1)
        if ts_idx >= 0 and ts_idx + 1 < len(lines):
            text = " ".join(lines[ts_idx + 1 :]).strip()
            if text:
                segs.append({"text": text, "timecode": lines[ts_idx]})
    return segs


def split_script_into_segments(raw_text_or_path: str | Path) -> list[dict[str, Any]]:
    """将纯文案文本、.txt/.md/.srt 或 subtitles.json 自动拆分为逐幕片段。"""
    p = Path(str(raw_text_or_path))
    if len(str(raw_text_or_path)) < 260 and p.is_file():
        suffix = p.suffix.lower()
        content = p.read_text(encoding="utf-8", errors="replace")
        if suffix == ".json":
            obj = json.loads(content)
            rows = obj if isinstance(obj, list) else (obj.get("subtitles") or obj.get("segments") or [])
            out: list[dict[str, Any]] = []
            for r in rows:
                if isinstance(r, dict) and str(r.get("text") or "").strip():
                    out.append({
                        "text": str(r["text"]).strip(),
                        "start": r.get("start"),
                        "end": r.get("end"),
                    })
                elif isinstance(r, str) and r.strip():
                    out.append({"text": r.strip()})
            return out
        if suffix == ".srt":
            return _parse_srt_segments(content)
        raw_text = content
    else:
        raw_text = str(raw_text_or_path or "")

    # 按空行 / 分隔线 / 标题初步分段，过长段落再按句末标点细分
    blocks = re.split(r"(?:\r?\n\s*---\s*\r?\n|\r?\n\s*\r?\n)", raw_text.strip())
    segments: list[dict[str, Any]] = []
    for blk in blocks:
        cleaned_lines = [
            re.sub(r"^#+\s*", "", ln.strip())
            for ln in blk.splitlines()
            if ln.strip() and not ln.strip().startswith("<!--")
        ]
        para = " ".join(cleaned_lines).strip()
        if not para:
            continue
        if len(para) <= 68:
            segments.append({"text": para})
            continue
        # 按句末标点切分并合并为 20-65 字的自然一幕
        sentences = [s.strip() for s in re.split(r"(?<=[。！？!?；;])", para) if s.strip()]
        buf = ""
        for sent in sentences:
            if not buf:
                buf = sent
            elif len(buf) + len(sent) <= 62:
                buf += sent
            else:
                segments.append({"text": buf})
                buf = sent
        if buf:
            segments.append({"text": buf})
    return segments


def _infer_segment_role(idx: int, total: int, text: str) -> str:
    if idx == 0:
        return "开场钩子"
    if idx == total - 1 and total >= 3:
        return "收束定论"
    concepts = set(infer_concepts(text))
    if "comparison" in concepts:
        return "对比论证"
    if "process" in concepts:
        return "流程拆解"
    if "data" in concepts:
        return "数据实证"
    if "reversal" in concepts:
        return "破立反转"
    if "media" in concepts or "input" in concepts:
        return "案例演示"
    return "要点展开"


def plan_script_assets(
    script_input: str | Path,
    *,
    mode: str = "pure_copy",
    sources: list[str] | tuple[str, ...] | None = None,
    aspect: str = "16:9",
    motion_boost: str = "standard",
    top_k: int = 3,
    project_name: str = "preview",
    project_dir: Path | None = None,
    fredtalk_access: str = "installed",
    component_library_dir: Path | None = None,
    fredtalk_dir: Path | None = None,
    vendor_dir: Path | None = None,
) -> dict[str, Any]:
    """整篇文案逐幕串联配料：跨幕防撞脸 + 跨源轮换，输出可直接用于策划与写分镜的结构化方案。"""
    segments = split_script_into_segments(script_input)
    items = load_all_hub_assets(
        sources=sources,
        fredtalk_access=fredtalk_access,
        project_dir=project_dir,
        exclude_project=project_name,
        component_library_dir=component_library_dir,
        fredtalk_dir=fredtalk_dir,
        vendor_dir=vendor_dir,
    )
    hist: dict[str, float] = {}
    used_counts: dict[str, int] = {}
    prev_uid: str | None = None
    planned: list[dict[str, Any]] = []

    total = len(segments)
    for i, seg in enumerate(segments):
        text = seg["text"]
        role = _infer_segment_role(i, total, text)
        # 首尾幕适当补充语义提示词，帮助开场和收尾搜出更有仪式感的组件
        enriched_q = text
        if i == 0:
            enriched_q = f"{text} 开场 钩子"
        elif i == total - 1 and total >= 3:
            enriched_q = f"{text} 总结 结论"

        ranked = _rank_items(
            items,
            enriched_q,
            aspect=aspect,
            motion_boost="engaging" if (i == 0 and motion_boost == "standard") else motion_boost,
            usage_history=hist,
            used_counts=used_counts,
            prev_uid=prev_uid,
            prefer_direct=True,
        )
        # 如果文案特别抽象导致零命中，回退为不限关键词的全库新鲜度排序
        if not ranked:
            ranked = _rank_items(
                items,
                "",
                aspect=aspect,
                motion_boost=motion_boost,
                usage_history=hist,
                used_counts=used_counts,
                prev_uid=prev_uid,
                prefer_direct=True,
            )

        primary = ranked[0] if ranked else None
        if primary:
            used_counts[primary["uid"]] = used_counts.get(primary["uid"], 0) + 1
            prev_uid = primary["uid"]

        by_source: dict[str, dict[str, Any]] = {}
        for cand in ranked:
            if cand["source"] not in by_source:
                by_source[cand["source"]] = cand

        # 备选尽量覆盖不同来源，提供多元视野
        alts: list[dict[str, Any]] = []
        seen_uids = {primary["uid"]} if primary else set()
        for s_key in ("custom", "fredtalk", "builtin", "broll", "ext_skill"):
            c = by_source.get(s_key)
            if c and c["uid"] not in seen_uids and len(alts) < max(1, int(top_k) - 1):
                seen_uids.add(c["uid"])
                alts.append(c)
        for cand in ranked:
            if len(alts) >= max(1, int(top_k) - 1):
                break
            if cand["uid"] not in seen_uids:
                seen_uids.add(cand["uid"])
                alts.append(cand)

        row_out: dict[str, Any] = {
            "index": i + 1,
            "role": role,
            "text": text,
            "primary": primary,
            "alternatives": alts,
            "by_source": by_source,
        }
        if seg.get("start") is not None:
            row_out["start"] = seg["start"]
            row_out["end"] = seg.get("end")
        elif seg.get("timecode"):
            row_out["timecode"] = seg["timecode"]
        if mode == "talking_head":
            row_out["layer_hint"] = (
                "可保留真人出镜/画框伴讲"
                if role in ("开场钩子", "收束定论", "要点展开")
                else "建议切满屏动效或画框实拍"
            )
        planned.append(row_out)

    source_dist: dict[str, int] = {}
    for s in planned:
        p_item = s.get("primary")
        if p_item:
            source_dist[p_item["source"]] = source_dist.get(p_item["source"], 0) + 1

    return {
        "mode": mode,
        "aspect": aspect,
        "motion_boost": motion_boost,
        "project": project_name,
        "segment_count": len(planned),
        "primary_source_distribution": source_dist,
        "segments": planned,
    }


def get_hub_inventory(
    *,
    component_library_dir: Path | None = None,
    fredtalk_dir: Path | None = None,
    vendor_dir: Path | None = None,
    project_dir: Path | None = None,
) -> dict[str, Any]:
    """盘点五大资产池实时库存与自建组件库明细。"""
    all_items = load_all_hub_assets(
        project_dir=project_dir,
        component_library_dir=component_library_dir,
        fredtalk_dir=fredtalk_dir,
        vendor_dir=vendor_dir,
    )
    counts: dict[str, int] = {s: 0 for s in ALL_SOURCES}
    for it in all_items:
        counts[it["source"]] = counts.get(it["source"], 0) + 1
    custom_items = [it for it in all_items if it["source"] == "custom"]
    return {
        "total": len(all_items),
        "counts": counts,
        "component_library_dir": str(
            Path(component_library_dir).resolve() if component_library_dir else ASSETS_COMPONENT_LIBRARY_DIR.resolve()
        ),
        "custom_components": custom_items,
    }


def inspect_hub_item(
    key: str,
    *,
    component_library_dir: Path | None = None,
    fredtalk_dir: Path | None = None,
    vendor_dir: Path | None = None,
    project_dir: Path | None = None,
) -> dict[str, Any] | None:
    """按 uid 或 id 精确查找任意资产池中的组件/素材详情。"""
    target = str(key or "").strip()
    if not target:
        return None
    target_low = target.casefold()
    items = load_all_hub_assets(
        fredtalk_access="all",
        include_cooling_broll=True,
        project_dir=project_dir,
        component_library_dir=component_library_dir,
        fredtalk_dir=fredtalk_dir,
        vendor_dir=vendor_dir,
    )
    for it in items:
        candidates = {
            str(it.get("uid") or "").casefold(),
            str(it.get("id") or "").casefold(),
            str(it.get("component_id") or "").casefold(),
            str(it.get("candidate_id") or "").casefold(),
        }
        if target_low in candidates:
            res = dict(it)
            res.pop("search_text", None)
            return res
    return None


# ---------------------------------------------------------------------------
# 中文可读报表格式化
# ---------------------------------------------------------------------------

def format_hub_search_report(data: dict[str, Any]) -> str:
    lines = [
        f"=== 统一视觉组件与素材检索 (query={data.get('query')!r} | 画幅={data.get('aspect')} | 命中 {data.get('total_matched', 0)}) ===",
    ]
    if data.get("detected_concepts") or data.get("detected_uses"):
        c_str = "、".join(data.get("detected_concepts") or []) or "无"
        u_str = "、".join(data.get("detected_uses") or []) or "无"
        lines.append(f"  识别意图 -> 概念: [{c_str}] | 用途: [{u_str}]")

    results = data.get("results") or []
    if not results:
        lines.append("  未检索到匹配组件或素材，可尝试更换描述词或增加新组件后入库。")
        return "\n".join(lines)

    lines.append("--- 综合推荐 Top 榜（已跨资产池均衡轮询） ---")
    for idx, it in enumerate(results, start=1):
        mode_lbl = RENDER_MODE_LABELS.get(it.get("render_mode", ""), it.get("render_mode", ""))
        reasons = "；".join(it.get("reasons") or [])
        lines.append(
            f"  [{idx}] [{it['source_label']}] {it['id']} | {it['title']} "
            f"(得分={it['score']} | {mode_lbl} | 画幅={it.get('aspects')})"
        )
        lines.append(f"      入选理由: {reasons}")
        lines.append(f"      用法建议: {it.get('adaptation') or '-'}")
        if it.get("entry_paths") and it["source"] != "builtin":
            lines.append(f"      资源路径: {it['entry_paths'][0]}")

    by_source = data.get("by_source") or {}
    if len(by_source) > 1:
        lines.append("--- 各资产池最佳候选速览 ---")
        for src in ALL_SOURCES:
            bucket = by_source.get(src)
            if not bucket:
                continue
            brief = " / ".join(f"{x['id']}({x['title'][:18]})" for x in bucket[:2])
            lines.append(f"  · {SOURCE_LABELS[src]:8s}: {brief}")
    return "\n".join(lines)


def format_script_plan_report(plan: dict[str, Any]) -> str:
    mode_lbl = "纯文案成片" if plan.get("mode") == "pure_copy" else "口播混合制"
    dist = plan.get("primary_source_distribution") or {}
    dist_str = " / ".join(f"{SOURCE_LABELS.get(k, k)}:{v}" for k, v in dist.items()) or "无"
    lines = [
        f"=== 整篇文案自动分幕配料方案 ({mode_lbl} | 画幅={plan.get('aspect')} | 共 {plan.get('segment_count', 0)} 幕) ===",
        f"  主力来源分布: {dist_str}",
    ]
    for seg in plan.get("segments") or []:
        p = seg.get("primary")
        lines.append(f"\n[第 {seg['index']} 幕 · {seg['role']}] {seg['text']}")
        if p:
            mode_tag = RENDER_MODE_LABELS.get(p.get("render_mode", ""), "")
            lines.append(
                f"  ★ 首选: [{p['source_label']}] {p['id']} — {p['title']} ({mode_tag}, 得分={p['score']})"
            )
            lines.append(f"    理由: {'；'.join(p.get('reasons') or [])}")
            if p.get("entry_paths") and p["source"] != "builtin":
                lines.append(f"    路径: {p['entry_paths'][0]}")
        alts = seg.get("alternatives") or []
        if alts:
            alt_str = " | ".join(f"[{a['source_label']}] {a['id']}({a['title'][:16]})" for a in alts)
            lines.append(f"  ☆ 备选: {alt_str}")
        if seg.get("layer_hint"):
            lines.append(f"  · 混合制建议: {seg['layer_hint']}")
    return "\n".join(lines)


def format_hub_inventory_report(inv: dict[str, Any]) -> str:
    counts = inv.get("counts") or {}
    lines = [
        f"=== 统一组件与素材资产中枢总览（合计 {inv.get('total', 0)} 项可用资产） ===",
        f"  [1] 内置舞台原语 (builtin)    : {counts.get('builtin', 0):4d} 套（直接写 template 直出）",
        f"  [2] 自建组件库   (custom)     : {counts.get('custom', 0):4d} 套（目录: {inv.get('component_library_dir')}）",
        f"  [3] FredTalk组件 (fredtalk)   : {counts.get('fredtalk', 0):4d} 套（本地已就绪源码工程）",
        f"  [4] 本地实拍素材 (broll)      : {counts.get('broll', 0):4d} 项（已过滤停用与冷却期）",
        f"  [5] 开源动效配方 (ext_skill)  : {counts.get('ext_skill', 0):4d} 项（第三方 SKILL 指南）",
    ]
    custom_list = inv.get("custom_components") or []
    if custom_list:
        lines.append("--- 自建沉淀组件明细 ---")
        for c in custom_list:
            mode_lbl = RENDER_MODE_LABELS.get(c.get("render_mode", ""), c.get("kind", ""))
            lines.append(f"  · {c['id']:26s} | {mode_lbl:10s} | {c['title']}")
    else:
        lines.append("  提示: 尚无自建沉淀组件，可用 `make_video.py hub add` 或 `hub promote` 把新组件入库。")
    return "\n".join(lines)


def render_custom_component(
    component_id: str,
    out_path: str | Path,
    *,
    start: float = 0.0,
    end: float | None = None,
    fps: int = 30,
    width: int = 1920,
    height: int = 1080,
    quality: str = "1080p30",
    transparent: bool = False,
    query: str = "",
    time_expr: str | None = None,
    scene_name: str | None = None,
    component_library_dir: Path | None = None,
) -> dict[str, Any]:
    """统一执行自建组件库中的可渲染组件（html_clip / manim_scene），闭环导出 MP4 或透明 MOV。"""
    cid = sanitize_component_id(component_id)
    lib_dir = Path(component_library_dir).resolve() if component_library_dir else ASSETS_COMPONENT_LIBRARY_DIR
    comp_dir = lib_dir / cid
    mf_path = comp_dir / "manifest.json"
    if not mf_path.is_file():
        raise FileNotFoundError(f"自建组件库中未找到组件 {cid!r}（{mf_path}）")

    mf = json.loads(mf_path.read_text(encoding="utf-8"))
    kind = str(mf.get("kind") or "").strip().lower()
    entry_rel = str(mf.get("entry") or "").strip()
    entry_path = (comp_dir / entry_rel).resolve() if entry_rel else comp_dir
    if not entry_path.exists():
        raise FileNotFoundError(f"组件 {cid!r} 入口文件不存在: {entry_path}")

    from .ext_engines import render_external_html_clip, render_manim_clip

    if kind == "html_clip":
        dur_hint = float(mf.get("native_duration_s") or 5.0)
        eff_end = float(end) if end is not None else round(float(start) + max(0.5, dur_hint), 3)
        res = render_external_html_clip(
            entry_path,
            out_path,
            start=float(start),
            end=eff_end,
            fps=int(fps),
            width=int(width),
            height=int(height),
            time_expr=time_expr,
            query=query,
        )
        res["component_id"] = cid
        res["kind"] = kind
        return res

    if kind == "manim_scene":
        sc_name = str(scene_name or mf.get("scene_name") or "").strip()
        if not sc_name:
            raise ValueError(f"Manim 组件 {cid!r} 未配置 scene_name，请通过 --scene-name 指定场景类名。")
        res = render_manim_clip(
            entry_path,
            sc_name,
            out_path,
            quality=quality,
            transparent=bool(transparent),
        )
        res["component_id"] = cid
        res["kind"] = kind
        return res

    if kind == "stage_plugin":
        tpl = str(mf.get("template_id") or cid)
        raise ValueError(f"组件 {cid!r} 是舞台插件，无需单独离线渲染，直接在分镜场景中设置 template='{tpl}' 即可直出。")
    if kind == "lottie":
        raise ValueError(
            f"组件 {cid!r} 是 Lottie 矢量动画，无需离线渲染，直接在分镜中使用 template='lottie_showcase' "
            f"并设 data.lottie_src='hub:{cid}'（或在任意场景 lottie_overlays 中引用）即可实时渲染。"
        )
    raise ValueError(f"组件 {cid!r} 类型 {kind!r} 暂不支持直接 hub render（{mf.get('adaptation') or '请参考组件说明'}）。")
