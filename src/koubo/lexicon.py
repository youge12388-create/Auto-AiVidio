"""零模板自由画布专用视觉黑话与影像流派词典（Visual Lexicon）。

直接打通仓内两大专业提示词资产，不绑定任何旧固定模板或固定主题色板：
1. `assets/visual_library/motion_prompt_catalog.json`（MIT · showheyohtaki/motion-prompt，264 条动效、
   镜头运动、UI 交互、摄影布光、画风与图解中英专业黑话，含精确物理参数 `spec_en`）；
2. `assets/visual_library/film_history_styles.json`（跨越 200 年影像史的 48 套高辨识度流派、色卡与中英提示词）。

核心用途：
- 让 AI 在写《声画同步导演画面稿》之前，能根据口播文案与语音情绪查到地道专业黑话、光学质感与物理公式；
- 在画面稿编译与 QA 阶段校验引用的专业词编号（如 `#001`、`#033`、`fh_08_bauhaus`），并把对应的 `spec_en`
  物理规格与中英提示词自动透传给后续自由画布编码（`scenes.js` / 独立 HTML / 文生图 / Vibe 3D / Cloud3D）。
"""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from .config import CINEMATIC_LEXICON_PATH, CODE_VIDEO_STYLES_PATH, FILM_HISTORY_STYLES_PATH, MOTION_PROMPT_CATALOG_PATH

_CJK_RE = re.compile(r"[\u4e00-\u9fff]+")
_WORD_RE = re.compile(r"[a-z0-9#\-_]+|[\u4e00-\u9fff]+")

# 口播语义/语音特征 -> 专业黑话词典优先启发池（仅做高质量启发推荐，不锁死创意）
_SPEECH_SEMANTIC_HINTS: list[dict[str, Any]] = [
    {
        "name": "opening_impact",
        "keywords": ["为什么", "千万别", "真相", "颠覆", "爆火", "终于", "揭秘", "彻底", "别再", "第一秒"],
        "ids": ["#001", "#008", "#010", "#033", "#105"],
        "styles": ["fh_44_anamorphic", "fh_07_german_expressionism", "fh_25_cyberpunk_neon"],
    },
    {
        "name": "data_metric",
        "keywords": ["%", "倍", "万", "亿", "增长", "翻倍", "腰斩", "下降", "数据", "统计", "指标", "跑分", "排名", "比例", "成本"],
        "ids": ["#007", "#004", "#002", "#228", "#235", "#226"],
        "styles": ["fh_08_bauhaus", "fh_18_swiss_typo", "fh_34_apple_keynote"],
    },
    {
        "name": "architecture_flow",
        "keywords": ["架构", "流程", "步骤", "闭环", "链路", "系统", "原理", "机制", "拆分", "拆解", "第一", "第二", "第三", "节点", "拓扑"],
        "ids": ["#004", "#002", "#219", "#221", "#222", "#239", "#143"],
        "styles": ["fh_02_cyanotype", "fh_08_bauhaus", "fh_33_linear_glass"],
    },
    {
        "name": "contrast_reversal",
        "keywords": ["但是", "其实", "不是", "而是", "误区", "反差", "对比", "以前", "现在", "取代", "vs", "反转", "错误", "报错", "修复"],
        "ids": ["#021", "#012", "#017", "#032", "#144", "#010"],
        "styles": ["fh_10_film_noir", "fh_07_german_expressionism", "fh_18_swiss_typo"],
    },
    {
        "name": "code_terminal_ai",
        "keywords": ["ai", "代码", "编程", "工程师", "agent", "终端", "测试", "全绿", "模型", "提示词", "算法", "芯片", "gpu", "算力", "自动"],
        "ids": ["#006", "#001", "#125", "#264", "#098", "#015"],
        "styles": ["fh_33_linear_glass", "fh_48_macro_phantom", "fh_25_cyberpunk_neon"],
    },
    {
        "name": "timeline_history",
        "keywords": ["历史", "年代", "演进", "趋势", "未来", "过去", "时代", "变化", "从", "到", "阶段"],
        "ids": ["#234", "#004", "#027", "#029", "#118"],
        "styles": ["fh_01_daguerreotype", "fh_15_kodachrome", "fh_45_tilt_shift"],
    },
    {
        "name": "evidence_interface",
        "keywords": ["实测", "案例", "界面", "官网", "网页", "截图", "演示", "打开", "点击", "证据", "来源", "报告", "论文"],
        "ids": ["#005", "#009", "#028", "#033", "#049", "#106"],
        "styles": ["fh_05_natural_history", "fh_18_swiss_typo", "fh_34_apple_keynote"],
    },
    {
        "name": "emotion_story",
        "keywords": ["故事", "感受", "其实我们", "坚持", "温暖", "焦虑", "人生", "世界", "城市", "深夜", "掌舵", "方向", "创造"],
        "ids": ["#027", "#033", "#101", "#103", "#104", "#262"],
        "styles": ["fh_24_wong_kar_wai", "fh_47_double_exposure", "fh_04_pictorialism"],
    },
]


def _tokenize(text: str) -> set[str]:
    low = str(text or "").strip().lower()
    if not low:
        return set()
    tokens: set[str] = set()
    for m in _WORD_RE.findall(low):
        tokens.add(m)
        if _CJK_RE.fullmatch(m) and len(m) >= 3:
            for i in range(len(m) - 1):
                tokens.add(m[i : i + 2])
    return tokens


@lru_cache(maxsize=2)
def _load_json_cached(path_str: str) -> dict[str, Any]:
    p = Path(path_str)
    if not p.is_file():
        return {}
    return json.loads(p.read_text(encoding="utf-8"))


def load_motion_catalog(path: Path | None = None) -> dict[str, Any]:
    target = (path or MOTION_PROMPT_CATALOG_PATH).resolve()
    data = _load_json_cached(str(target))
    return data if isinstance(data, dict) else {}


def load_film_styles(path: Path | None = None) -> dict[str, Any]:
    target = (path or FILM_HISTORY_STYLES_PATH).resolve()
    data = _load_json_cached(str(target))
    return data if isinstance(data, dict) else {}


def load_cinematic_lexicon(path: Path | None = None) -> dict[str, Any]:
    """加载电影摄影与导演黑话图鉴（722 条，MIT · Rylaispirit/cinematic-video-prompt-skill）。"""
    target = (path or CINEMATIC_LEXICON_PATH).resolve()
    data = _load_json_cached(str(target))
    return data if isinstance(data, dict) else {}


def load_code_video_styles(path: Path | None = None) -> dict[str, Any]:
    """加载代码驱动视频风格库（299 条，MIT · Chans-gh/AI-Coding-Video）。"""
    target = (path or CODE_VIDEO_STYLES_PATH).resolve()
    data = _load_json_cached(str(target))
    return data if isinstance(data, dict) else {}


def get_lexicon_summary() -> dict[str, Any]:
    mp = load_motion_catalog()
    fh = load_film_styles()
    cx = load_cinematic_lexicon()
    cs = load_code_video_styles()
    return {
        "motion_prompt_count": len(mp.get("items") or []),
        "motion_packs_count": len(mp.get("packs") or []),
        "film_style_count": len(fh.get("styles") or []),
        "film_eras_count": len(fh.get("eras") or []),
        "cinematic_count": len(cx.get("items") or []),
        "cinematic_categories_count": len(cx.get("categories") or []),
        "code_style_count": len(cs.get("items") or []),
        "code_style_categories_count": len(cs.get("categories") or []),
        "motion_catalog_path": str(MOTION_PROMPT_CATALOG_PATH),
        "film_styles_path": str(FILM_HISTORY_STYLES_PATH),
        "cinematic_lexicon_path": str(CINEMATIC_LEXICON_PATH),
        "code_video_styles_path": str(CODE_VIDEO_STYLES_PATH),
    }


def list_packs() -> list[dict[str, Any]]:
    mp = load_motion_catalog()
    items = mp.get("items") or []
    counts: dict[str, int] = {}
    for it in items:
        pk = str(it.get("pack") or "")
        counts[pk] = counts.get(pk, 0) + 1
    out: list[dict[str, Any]] = []
    for p in mp.get("packs") or []:
        pk = str(p.get("pack") or "")
        out.append({
            "pack": pk,
            "title_zh": p.get("title_zh", ""),
            "title_en": p.get("title_en", ""),
            "count": counts.get(pk, 0),
            "categories": p.get("categories") or [],
        })
    return out


def list_eras() -> list[dict[str, Any]]:
    fh = load_film_styles()
    styles = fh.get("styles") or []
    counts: dict[str, int] = {}
    for st in styles:
        era = str(st.get("era") or "")
        counts[era] = counts.get(era, 0) + 1
    return [
        {"id": e.get("id", ""), "label": e.get("label", ""), "count": counts.get(str(e.get("id") or ""), 0)}
        for e in (fh.get("eras") or [])
    ]


def normalize_motion_id(raw: str) -> str | None:
    s = str(raw or "").strip()
    if not s:
        return None
    m = re.fullmatch(r"#?(\d{1,3})", s)
    if m:
        return f"#{int(m.group(1)):03d}"
    return None


def get_motion_prompt(ref: str) -> dict[str, Any] | None:
    """按编号（#001 / 001 / 1）、slug（pop-in）或中英文名称精确查词。"""
    items = load_motion_catalog().get("items") or []
    raw = str(ref or "").strip()
    if not raw:
        return None
    norm_id = normalize_motion_id(raw)
    low = raw.lower()
    for it in items:
        if norm_id and str(it.get("id") or "").upper() == norm_id:
            return dict(it)
        if str(it.get("slug") or "").lower() == low:
            return dict(it)
        if str(it.get("name_zh") or "").lower() == low or str(it.get("name_en") or "").lower() == low:
            return dict(it)
    return None


def get_film_style(ref: str) -> dict[str, Any] | None:
    """按风格 ID（fh_08_bauhaus）或中英文流派名精确查风格。"""
    styles = load_film_styles().get("styles") or []
    raw = str(ref or "").strip()
    if not raw:
        return None
    low = raw.lower()
    for st in styles:
        if (
            str(st.get("id") or "").lower() == low
            or str(st.get("name_zh") or "").lower() == low
            or str(st.get("name_en") or "").lower() == low
        ):
            return dict(st)
    return None


def search_motion_prompts(
    query: str = "",
    *,
    pack: str | None = None,
    category: str | None = None,
    limit: int = 8,
) -> list[dict[str, Any]]:
    """中英语义检索 264 条动效/镜头/UI/布光/画风/图解黑话，返回含 spec_en 的精确条目。"""
    items = load_motion_catalog().get("items") or []
    pk_filter = str(pack or "").strip().lower()
    cat_filter = str(category or "").strip().lower()
    q_raw = str(query or "").strip()
    q_low = q_raw.lower()
    q_id = normalize_motion_id(q_raw)
    q_toks = _tokenize(q_raw)

    scored: list[tuple[float, int, dict[str, Any]]] = []
    for idx, it in enumerate(items):
        if pk_filter and str(it.get("pack") or "").lower() != pk_filter:
            continue
        if cat_filter:
            c_blob = " ".join([
                str(it.get("category") or ""),
                str(it.get("category_zh") or ""),
                str(it.get("category_en") or ""),
            ]).lower()
            if cat_filter not in c_blob:
                continue

        if not q_raw:
            scored.append((1.0, idx, dict(it)))
            continue

        score = 0.0
        item_id = str(it.get("id") or "")
        slug = str(it.get("slug") or "").lower()
        name_zh = str(it.get("name_zh") or "").lower()
        name_en = str(it.get("name_en") or "").lower()
        meaning = f"{it.get('meaning_zh', '')} {it.get('meaning_en', '')}".lower()
        prompts = f"{it.get('prompt_zh', '')} {it.get('prompt_en', '')} {it.get('summary_en', '')}".lower()
        cat_txt = f"{it.get('category_zh', '')} {it.get('category_en', '')} {it.get('pack', '')}".lower()

        if q_id and item_id.upper() == q_id:
            score += 100.0
        if q_low in (slug, name_zh, name_en):
            score += 60.0
        if q_low in name_zh or q_low in name_en or q_low in slug:
            score += 24.0
        if q_low in meaning:
            score += 14.0
        if q_low in prompts:
            score += 8.0
        if q_low in cat_txt:
            score += 6.0

        blob_toks = _tokenize(f"{name_zh} {name_en} {slug} {meaning} {prompts} {cat_txt}")
        overlap = q_toks & blob_toks
        if overlap:
            for tok in overlap:
                if tok in name_zh or tok in name_en or tok in slug:
                    score += 7.0
                elif tok in meaning:
                    score += 4.5
                else:
                    score += 2.2

        if score > 0.0:
            scored.append((score, idx, dict(it)))

    scored.sort(key=lambda x: (-x[0], x[1]))
    out: list[dict[str, Any]] = []
    for sc, _, item in scored[: max(1, int(limit))]:
        item["_score"] = round(sc, 2)
        out.append(item)
    return out


def search_film_styles(
    query: str = "",
    *,
    era: str | None = None,
    limit: int = 6,
) -> list[dict[str, Any]]:
    """检索 48 套跨越 200 年影像艺术史与当代视觉流派。"""
    styles = load_film_styles().get("styles") or []
    era_filter = str(era or "").strip().lower()
    q_raw = str(query or "").strip()
    q_low = q_raw.lower()
    q_toks = _tokenize(q_raw)

    scored: list[tuple[float, int, dict[str, Any]]] = []
    for idx, st in enumerate(styles):
        if era_filter and str(st.get("era") or "").lower() != era_filter:
            continue
        if not q_raw:
            scored.append((1.0, idx, dict(st)))
            continue

        score = 0.0
        sid = str(st.get("id") or "").lower()
        nzh = str(st.get("name_zh") or "").lower()
        nen = str(st.get("name_en") or "").lower()
        tags = " ".join(str(t) for t in (st.get("tags") or [])).lower()
        desc = f"{st.get('desc_zh', '')} {st.get('prompt_zh', '')} {st.get('prompt_en', '')}".lower()

        if q_low in (sid, nzh, nen):
            score += 70.0
        if q_low in nzh or q_low in nen:
            score += 25.0
        if q_low in tags:
            score += 18.0
        if q_low in desc:
            score += 10.0

        blob_toks = _tokenize(f"{nzh} {nen} {tags} {desc}")
        for tok in q_toks & blob_toks:
            if tok in tags or tok in nzh or tok in nen:
                score += 6.0
            else:
                score += 2.5

        if score > 0.0:
            scored.append((score, idx, dict(st)))

    scored.sort(key=lambda x: (-x[0], x[1]))
    out: list[dict[str, Any]] = []
    for sc, _, item in scored[: max(1, int(limit))]:
        item["_score"] = round(sc, 2)
        out.append(item)
    return out


def resolve_lexicon_refs(refs: list[str] | tuple[str, ...]) -> dict[str, Any]:
    """批量解析画面稿引用的专业词编号/名称（兼容 264 词典与 48 套影像史流派）。"""
    resolved_motions: list[dict[str, Any]] = []
    resolved_styles: list[dict[str, Any]] = []
    unresolved: list[str] = []
    seen_ids: set[str] = set()

    for raw in refs or []:
        token = str(raw or "").strip()
        if not token:
            continue
        # 允许写作 "#001 Pop-in" 或 "#001 弹性入场" 的人读友好格式
        head = token.split()[0] if token.startswith("#") else token
        mp = get_motion_prompt(head) or get_motion_prompt(token)
        if mp is not None:
            mid = str(mp.get("id") or "")
            if mid not in seen_ids:
                seen_ids.add(mid)
                resolved_motions.append({
                    "id": mid,
                    "pack": mp.get("pack", ""),
                    "slug": mp.get("slug", ""),
                    "name_zh": mp.get("name_zh", ""),
                    "name_en": mp.get("name_en", ""),
                    "meaning_zh": mp.get("meaning_zh", ""),
                    "prompt_zh": mp.get("prompt_zh", ""),
                    "prompt_en": mp.get("prompt_en", ""),
                    "spec_en": mp.get("spec_en") or [],
                })
            continue

        fs = get_film_style(token)
        if fs is not None:
            fid = str(fs.get("id") or "")
            if fid not in seen_ids:
                seen_ids.add(fid)
                resolved_styles.append({
                    "id": fid,
                    "era": fs.get("era", ""),
                    "year": fs.get("year", ""),
                    "name_zh": fs.get("name_zh", ""),
                    "name_en": fs.get("name_en", ""),
                    "palette": fs.get("palette") or [],
                    "desc_zh": fs.get("desc_zh", ""),
                    "prompt_zh": fs.get("prompt_zh", ""),
                    "prompt_en": fs.get("prompt_en", ""),
                })
            continue

        cs_item = get_code_style(token)
        if cs_item is not None:
            csid = str(cs_item.get("id") or "")
            if csid not in seen_ids:
                seen_ids.add(csid)
                resolved_styles.append({
                    "id": csid,
                    "era": "code_video",
                    "year": "",
                    "name_zh": cs_item.get("name_zh", ""),
                    "name_en": cs_item.get("base_id", ""),
                    "palette": [],
                    "desc_zh": cs_item.get("suitable", ""),
                    "prompt_zh": cs_item.get("prompt_zh", ""),
                    "prompt_en": "",
                })
            continue

        cx_item = get_cinematic_item(token)
        if cx_item is not None:
            cid = str(cx_item.get("id") or "")
            if cid not in seen_ids:
                seen_ids.add(cid)
                resolved_motions.append({
                    "id": cid,
                    "pack": f"cinematic/{cx_item.get('category', '')}",
                    "slug": str(cx_item.get("name_en") or "").lower().replace(" ", "-")[:40],
                    "name_zh": cx_item.get("name_zh", ""),
                    "name_en": cx_item.get("name_en", ""),
                    "meaning_zh": cx_item.get("meaning_zh", ""),
                    "prompt_zh": cx_item.get("prompt_zh", ""),
                    "prompt_en": cx_item.get("prompt_en", ""),
                    "spec_en": [],
                })
            continue

        unresolved.append(token)

    return {
        "motions": resolved_motions,
        "styles": resolved_styles,
        "unresolved": unresolved,
    }


def suggest_for_speech(
    text: str,
    *,
    has_emphasis: bool = False,
    has_pause_before: bool = False,
    limit: int = 4,
) -> dict[str, Any]:
    """根据一句口播文案及语音重音/气口特征，自动推荐最贴切的专业黑话与影像流派。"""
    low = str(text or "").strip().lower()
    picked_ids: list[str] = []
    picked_styles: list[str] = []
    matched_themes: list[str] = []

    for rule in _SPEECH_SEMANTIC_HINTS:
        hits = sum(1 for kw in rule["keywords"] if kw in low)
        if hits > 0:
            matched_themes.append(rule["name"])
            for mid in rule["ids"]:
                if mid not in picked_ids:
                    picked_ids.append(mid)
            for sid in rule["styles"]:
                if sid not in picked_styles:
                    picked_styles.append(sid)

    if has_emphasis:
        for mid in ("#001", "#010", "#028"):
            if mid not in picked_ids:
                picked_ids.insert(0, mid)
    if has_pause_before:
        for mid in ("#005", "#017", "#033"):
            if mid not in picked_ids:
                picked_ids.append(mid)

    # 补充自由全文检索命中，提升领域专有名词覆盖
    for hit in search_motion_prompts(text, limit=limit):
        hid = str(hit.get("id") or "")
        if hid and hid not in picked_ids:
            picked_ids.append(hid)

    # 电影摄影黑话补充推荐（运镜/布光优先，直接返回在 motions 后段的电影条目）
    cinematic_extra: list[dict[str, Any]] = []
    for ch in search_cinematic(text, limit=max(2, int(limit))):
        chid = str(ch.get("id") or "")
        if chid not in picked_ids:
            picked_ids.append(chid)
            cinematic_extra.append({
                "id": chid,
                "pack": f"cinematic/{ch.get('category', '')}",
                "name_zh": ch.get("name_zh", ""),
                "name_en": ch.get("name_en", ""),
                "meaning_zh": ch.get("meaning_zh", ""),
                "prompt_zh": ch.get("prompt_zh", ""),
                "spec_en": [],
            })
        if len(cinematic_extra) >= 2:
            break

    motions: list[dict[str, Any]] = []
    for mid in picked_ids:
        item = get_motion_prompt(mid)
        if item is not None:
            motions.append({
                "id": item["id"],
                "pack": item.get("pack", ""),
                "name_zh": item.get("name_zh", ""),
                "name_en": item.get("name_en", ""),
                "meaning_zh": item.get("meaning_zh", ""),
                "prompt_zh": item.get("prompt_zh", ""),
                "spec_en": (item.get("spec_en") or [])[:3],
            })
        if len(motions) >= max(1, int(limit)):
            break

    styles: list[dict[str, Any]] = []
    for sid in picked_styles[:2]:
        st = get_film_style(sid)
        if st is not None:
            styles.append({
                "id": st["id"],
                "name_zh": st.get("name_zh", ""),
                "name_en": st.get("name_en", ""),
                "palette": st.get("palette") or [],
                "prompt_zh": st.get("prompt_zh", ""),
                "prompt_en": st.get("prompt_en", ""),
            })
    if not styles:
        for st in search_film_styles(text, limit=2):
            styles.append({
                "id": st["id"],
                "name_zh": st.get("name_zh", ""),
                "name_en": st.get("name_en", ""),
                "palette": st.get("palette") or [],
                "prompt_zh": st.get("prompt_zh", ""),
                "prompt_en": st.get("prompt_en", ""),
            })

    return {
        "query": text,
        "themes": matched_themes,
        "motions": motions,
        "styles": styles,
    }


def format_motion_item(item: dict[str, Any], *, include_spec: bool = True) -> str:
    lines = [
        f"{item.get('id', '')} {item.get('name_zh', '')} ({item.get('name_en', '')}) [{item.get('pack', '')}/{item.get('category_zh', '')}]",
        f"  含义: {item.get('meaning_zh', '')}",
        f"  中文黑话: {item.get('prompt_zh', '')}",
        f"  英文黑话: {item.get('prompt_en', '')}",
    ]
    specs = item.get("spec_en") or []
    if include_spec and specs:
        lines.append("  物理参数 spec_en:")
        for sp in specs[:6]:
            lines.append(f"    - {sp}")
    return "\n".join(lines)


def format_film_style(style: dict[str, Any]) -> str:
    pal = ", ".join(style.get("palette") or [])
    tags = "/".join(style.get("tags") or [])
    return "\n".join([
        f"{style.get('id', '')} {style.get('name_zh', '')} ({style.get('name_en', '')}, {style.get('year', '')}) [{tags}]",
        f"  色卡: {pal}",
        f"  特征: {style.get('desc_zh', '')}",
        f"  中文提示词: {style.get('prompt_zh', '')}",
        f"  英文提示词: {style.get('prompt_en', '')}",
    ])


# ── 电影摄影与导演黑话图鉴（cinematic_lexicon.json · 722 条 · MIT） ──

_CINEMATIC_CAT_ALIASES = {
    "机位": "camera_angle", "景别": "camera_angle", "机位景别": "camera_angle",
    "运镜": "camera_movement", "镜头运动": "camera_movement",
    "布光": "lighting", "灯光": "lighting", "打光": "lighting",
    "构图": "composition",
    "镜头技术": "lens_technical", "胶片": "lens_technical", "镜头": "lens_technical",
    "风格": "style_color_mood", "色彩": "style_color_mood", "情绪": "style_color_mood", "画风": "style_color_mood",
    "材质": "material_weather_pose", "天气": "material_weather_pose", "姿态": "material_weather_pose",
}


def list_cinematic_categories() -> list[dict[str, Any]]:
    cx = load_cinematic_lexicon()
    counts: dict[str, int] = {}
    for it in cx.get("items") or []:
        c = str(it.get("category") or "")
        counts[c] = counts.get(c, 0) + 1
    return [
        {"id": c["id"], "zh": c.get("zh", ""), "en": c.get("en", ""), "count": counts.get(c["id"], 0)}
        for c in (cx.get("categories") or [])
    ]


def normalize_cinematic_id(raw: str) -> str | None:
    s = str(raw or "").strip()
    if not s:
        return None
    m = re.fullmatch(r"(?:cx)?(\d{1,4})", s, flags=re.IGNORECASE)
    if m:
        return f"cx{int(m.group(1)):03d}"
    return None


def get_cinematic_item(ref: str) -> dict[str, Any] | None:
    """按编号（cx001）、英文术语或中文译名精确查电影黑话。"""
    items = load_cinematic_lexicon().get("items") or []
    raw = str(ref or "").strip()
    if not raw:
        return None
    norm_id = normalize_cinematic_id(raw)
    low = raw.lower()
    for it in items:
        if norm_id and str(it.get("id") or "").lower() == norm_id:
            return dict(it)
        if str(it.get("name_en") or "").lower() == low or str(it.get("name_zh") or "").lower() == low:
            return dict(it)
    return None


def search_cinematic(
    query: str = "",
    *,
    category: str | None = None,
    limit: int = 6,
) -> list[dict[str, Any]]:
    """中英双语检索 722 条电影摄影黑话（机位/运镜/布光/构图/镜头技术/风格色彩情绪/材质天气姿态）。"""
    items = load_cinematic_lexicon().get("items") or []
    cat_filter_raw = str(category or "").strip()
    cat_filter = _CINEMATIC_CAT_ALIASES.get(cat_filter_raw, cat_filter_raw.lower()) if cat_filter_raw else ""
    q_raw = str(query or "").strip()
    q_low = q_raw.lower()
    q_id = normalize_cinematic_id(q_raw)
    q_toks = _tokenize(q_raw)

    scored: list[tuple[float, int, dict[str, Any]]] = []
    for idx, it in enumerate(items):
        if cat_filter and str(it.get("category") or "") != cat_filter:
            continue
        if not q_raw:
            scored.append((1.0, idx, dict(it)))
            continue

        score = 0.0
        item_id = str(it.get("id") or "").lower()
        n_en = str(it.get("name_en") or "").lower()
        n_zh = str(it.get("name_zh") or "").lower()
        meaning = str(it.get("meaning_zh") or "").lower()
        prompts = f"{it.get('prompt_zh', '')} {it.get('prompt_en', '')}".lower()

        if q_id and item_id == q_id:
            score += 100.0
        if q_low in (n_en, n_zh):
            score += 60.0
        if q_low in n_en or q_low in n_zh:
            score += 24.0
        if q_low in meaning:
            score += 14.0
        if q_low in prompts:
            score += 8.0

        blob_toks = _tokenize(f"{n_zh} {n_en} {meaning} {prompts}")
        for tok in q_toks & blob_toks:
            if tok in n_zh or tok in n_en:
                score += 7.0
            elif tok in meaning:
                score += 4.5
            else:
                score += 2.2

        if score > 0.0:
            scored.append((score, idx, dict(it)))

    scored.sort(key=lambda x: (-x[0], x[1]))
    out: list[dict[str, Any]] = []
    for sc, _, item in scored[: max(1, int(limit))]:
        item["_score"] = round(sc, 2)
        out.append(item)
    return out


def format_cinematic_item(item: dict[str, Any]) -> str:
    cat_zh = ""
    for c in (load_cinematic_lexicon().get("categories") or []):
        if c.get("id") == item.get("category"):
            cat_zh = str(c.get("zh") or "")
            break
    return "\n".join([
        f"{item.get('id', '')} {item.get('name_zh', '')} ({item.get('name_en', '')}) [{cat_zh}]",
        f"  释义: {item.get('meaning_zh', '')}",
        f"  中文黑话: {item.get('prompt_zh', '')}",
        f"  英文黑话: {item.get('prompt_en', '')}",
    ])


# ── 代码驱动视频风格库（code_video_styles.json · 299 条 · MIT） ──

_CODE_CAT_ALIASES = {
    "canvas": "canvas", "canvas2d": "canvas", "2d": "canvas", "代码动画": "canvas",
    "footage": "footage", "实拍": "footage", "素材编排": "footage",
    "generated": "generated", "ai生成": "generated", "生图": "generated",
    "webgl": "webgl", "3d": "webgl",
    "svg": "svg_html", "svg_html": "svg_html", "svg/html": "svg_html", "html": "svg_html",
    "framework": "framework", "框架": "framework", "主题": "framework",
    "external": "external", "外部": "external",
    "terminal": "terminal", "终端": "terminal",
}


def list_code_style_categories() -> list[dict[str, Any]]:
    cs = load_code_video_styles()
    counts: dict[str, int] = {}
    for it in cs.get("items") or []:
        c = str(it.get("category") or "")
        counts[c] = counts.get(c, 0) + 1
    return [
        {"id": c["id"], "zh": c.get("zh", ""), "count": counts.get(c["id"], 0)}
        for c in (cs.get("categories") or [])
    ]


def get_code_style(ref: str) -> dict[str, Any] | None:
    """按编号（C-001 / C-008-2）、中文名或（去重后的）英文基础编号精确查代码风格。"""
    items = load_code_video_styles().get("items") or []
    raw = str(ref or "").strip()
    if not raw:
        return None
    low = raw.lower()
    for it in items:
        if str(it.get("id") or "").lower() == low or str(it.get("base_id") or "").lower() == low:
            return dict(it)
        if str(it.get("name_zh") or "").lower() == low:
            return dict(it)
    return None


def search_code_styles(
    query: str = "",
    *,
    category: str | None = None,
    limit: int = 6,
) -> list[dict[str, Any]]:
    """检索 299 条代码驱动视频风格（含可直接复制的风格提示词与适合题材）。"""
    items = load_code_video_styles().get("items") or []
    cat_raw = str(category or "").strip()
    cat_filter = _CODE_CAT_ALIASES.get(cat_raw.lower(), cat_raw.lower()) if cat_raw else ""
    q_raw = str(query or "").strip()
    q_low = q_raw.lower()
    q_toks = _tokenize(q_raw)

    scored: list[tuple[float, int, dict[str, Any]]] = []
    for idx, it in enumerate(items):
        if cat_filter and str(it.get("category") or "") != cat_filter:
            continue
        if not q_raw:
            scored.append((1.0, idx, dict(it)))
            continue

        score = 0.0
        iid = str(it.get("id") or "").lower()
        base_id = str(it.get("base_id") or "").lower()
        n_zh = str(it.get("name_zh") or "").lower()
        blob = " ".join([
            str(it.get("prompt_zh") or ""),
            str(it.get("content_type") or ""),
            str(it.get("material") or ""),
            str(it.get("tech_type") or ""),
            str(it.get("suitable") or ""),
            str(it.get("tech") or ""),
            str(it.get("category_zh") or ""),
        ]).lower()

        if q_low in (iid, base_id):
            score += 80.0
        if q_low in n_zh:
            score += 30.0
        if q_low in blob:
            score += 10.0
        blob_toks = _tokenize(n_zh + " " + blob)
        for tok in q_toks & blob_toks:
            if tok in n_zh:
                score += 6.0
            else:
                score += 2.0

        if score > 0.0:
            scored.append((score, idx, dict(it)))

    scored.sort(key=lambda x: (-x[0], x[1]))
    out: list[dict[str, Any]] = []
    for sc, _, item in scored[: max(1, int(limit))]:
        item["_score"] = round(sc, 2)
        out.append(item)
    return out


def format_code_style(item: dict[str, Any]) -> str:
    lines = [
        f"{item.get('id', '')} {item.get('name_zh', '')} [{item.get('category_zh', '')}]",
    ]
    if item.get("suitable"):
        lines.append(f"  适合: {item['suitable']}")
    if item.get("tech"):
        lines.append(f"  技术: {item['tech']}")
    prompt = str(item.get("prompt_zh") or "").strip()
    if prompt:
        lines.append(f"  风格提示词: {prompt[:220]}{'…' if len(prompt) > 220 else ''}")
    return "\n".join(lines)

