"""按口播视频内容语义自动拆解、自有素材优先匹配与自由画面视觉意图/音效建议模块。"""

from __future__ import annotations

import concurrent.futures
import hashlib
import json
import re
import shutil
from pathlib import Path
from typing import Any

from .audio import get_custom_audio_summary
from .config import resolve_canvas_size
from .media import IMAGE_EXTS, VIDEO_EXTS
from .receipts import capture_topic_receipt
from .sfx import get_sfx_sources_status, resolve_motion_cue_query
from .stock import (
    available_providers,
    fetch_stock_assets,
    list_local_library_assets,
    seed_local_library_from_workspace,
)

# 已彻底去除固定内置模板目录，改为按文案语义输出纯创意方向启发（无任何预设模板壳）
STAGE_EFFECT_CATALOG: list[dict[str, Any]] = []

# 39 类内置物理/科技/综艺节奏音效目录（与 assets/audio/custom 39 槽实录 100% 对齐）
SFX_CATALOG: list[dict[str, str]] = [
    {"id": "wood_tap", "group": "organic", "desc": "温润原木轻叩（卡片/要点浮出）"},
    {"id": "soft_thud", "group": "organic", "desc": "沉稳软垫低频落定（分屏/大卡到位）"},
    {"id": "paper_rustle", "group": "organic", "desc": "真实纸张舒展摩擦（证据/文档/杂志展开）"},
    {"id": "page_flip", "group": "organic", "desc": "利落书页/卡牌翻动（翻页/扑克洗牌）"},
    {"id": "marker_swipe", "group": "organic", "desc": "荧光马克笔纸面划重点（文档高亮/批注）"},
    {"id": "pen_click", "group": "organic", "desc": "圆珠笔清脆按动卡嗒（清单勾选/状态切换）"},
    {"id": "stamp_slam", "group": "impact", "desc": "厚重印章盖落震响（定性结论/盖章）"},
    {"id": "bumper_hit", "group": "impact", "desc": "电影感章节重音定音（章节扉页）"},
    {"id": "riser_hit", "group": "impact", "desc": "蓄力上扬汇聚撞击（粒子汇聚/反转高潮）"},
    {"id": "bass_drop", "group": "impact", "desc": "深沉超低频下潜冲击（大数字砸屏/核心转折）"},
    {"id": "strike_slash", "group": "impact", "desc": "凌厉刀锋红线划除（打破误区/否定痛点）"},
    {"id": "heartbeat_pulse", "group": "impact", "desc": "沉稳双拍心跳律动（悬念钩子/危机痛点）"},
    {"id": "whoosh_cut", "group": "transition", "desc": "轻盈空气切镜风声（机位/版式切换）"},
    {"id": "swoosh_reverse", "group": "transition", "desc": "反向吸气聚拢过渡（全屏空镜切入）"},
    {"id": "whip_pan", "group": "transition", "desc": "快节奏利落甩镜风声（微推镜/快切转场）"},
    {"id": "camera_shutter", "group": "capture", "desc": "单反机械快门定格（网页实拍/截图取证）"},
    {"id": "shutter_burst", "group": "capture", "desc": "新闻连拍快门组（多图瀑布流拼贴墙）"},
    {"id": "ui_click", "group": "tech_ui", "desc": "精密微动鼠标点击（浏览器光标/按钮触发）"},
    {"id": "keyboard_burst", "group": "tech_ui", "desc": "清脆机械键盘连敲（代码终端/自动输入）"},
    {"id": "scan_ping", "group": "tech_ui", "desc": "清透声呐雷达扫描（信息检索/探照揭秘）"},
    {"id": "digital_telemetry", "group": "tech_ui", "desc": "高频精密遥测脉冲（HUD 仪表/雷达图/漏斗）"},
    {"id": "laser_zap", "group": "tech_ui", "desc": "轻科技光束激发音（中枢光束矩阵/思维导图）"},
    {"id": "glitch_spark", "group": "tech_ui", "desc": "数字电流微闪故障音（赛博报错/风险警示）"},
    {"id": "tick_roll", "group": "rhythm", "desc": "精密齿轮数字滚动（计数器跳字/表格入库）"},
    {"id": "clock_tick", "group": "rhythm", "desc": "紧迫秒表走针滴答（时间竞速/倒计时）"},
    {"id": "msg_pop", "group": "rhythm", "desc": "水滴气泡消息弹出（聊天私信/评论秒回）"},
    {"id": "bubble_pop", "group": "rhythm", "desc": "圆润弹性连弹气泡（弹幕风暴/胶囊群亮起）"},
    {"id": "pop_card", "group": "rhythm", "desc": "轻快卡片微弹提示（多标签伴讲点睛）"},
    {"id": "highlight_chime", "group": "tonal", "desc": "明亮双音泛音点亮（金句高亮/胜出揭晓）"},
    {"id": "glass_ting", "group": "tonal", "desc": "水晶玻璃清脆轻碰（精致徽章/高光数字）"},
    {"id": "cash_chime", "group": "tonal", "desc": "清脆收银落锁叮声（降本增效/金额定格）"},
    {"id": "coin_cascade", "group": "tonal", "desc": "丰沛硬币入袋流淌（营收增长/商业变现）"},
    {"id": "success_chord", "group": "tonal", "desc": "温暖大三和弦通关（全自动闭环/验收通过）"},
    {"id": "error_buzz", "group": "tonal", "desc": "短促低沉报错否定（人工踩坑/错误路线）"},
    {"id": "warm_swell", "group": "tonal", "desc": "柔和暖弦呼吸铺底（温情叙事/人文共鸣）"},
    {"id": "magic_shimmer", "group": "tonal", "desc": "晶莹星尘闪烁揭秘（AI 魔法生成/惊艳亮相）"},
    {"id": "air_slide_soft", "group": "transition", "desc": "低通丝滑空气侧滑（画框/卡片轻柔入场与翻牌前导）"},
    {"id": "card_snap_crisp", "group": "organic", "desc": "清脆实体卡牌扣合音（3D 翻牌翻面瞬间定格）"},
    {"id": "micro_pop_soft", "group": "rhythm", "desc": "极轻柔微气泡连弹（逐字盖章爆发与胶囊级联点亮）"},
]

# 口播高频中文语义簇 -> 多组英文实拍视频词 / 高清图片词 / 权威百科证据词映射
SEMANTIC_CLUSTERS: list[dict[str, Any]] = [
    {
        "name": "ai_agent_llm",
        "keywords": ["ai", "人工智能", "大模型", "智能体", "agent", "gpt", "claude", "deepseek", "gemini", "提示词", "神经网络", "机器学习", "算法", "muse", "豆包"],
        "video_queries": ["artificial intelligence server", "futuristic technology data", "robotic arm technology"],
        "image_queries": ["artificial intelligence chip", "neural network visualization", "modern data center"],
        "receipt_topic": "人工智能",
        "templates": ["bento_glass_stack_3d", "vision_curved_terminal_3d", "saas_hero_metric", "saas_curve_flow"],
        "sfx": "glass_ting",
    },
    {
        "name": "coding_software",
        "keywords": ["代码", "编程", "程序员", "开发", "脚本", "python", "github", "开源", "部署", "终端", "命令行", "api", "软件", "插件", "工程", "skill", "shader"],
        "video_queries": ["programmer typing code", "computer screen code", "mechanical keyboard typing"],
        "image_queries": ["software developer workspace", "programming code screen", "server rack"],
        "receipt_topic": "软件工程",
        "templates": ["vision_curved_terminal_3d", "ar_spatial_orbit_3d", "saas_window_stage", "shader_tyndall_reveal"],
        "sfx": "ui_click",
    },
    {
        "name": "browser_web_search",
        "keywords": ["浏览器", "网页", "网站", "chrome", "搜索", "抓取", "爬虫", "采集", "链接", "页面", "点击", "登录", "接管", "操作"],
        "video_queries": ["using laptop browser", "close up computer mouse", "typing on laptop"],
        "image_queries": ["web browser laptop screen", "person searching internet", "digital workspace desk"],
        "receipt_topic": "网页浏览器",
        "templates": ["saas_window_stage", "saas_curve_flow", "saas_sidebar_showcase", "browser_agent"],
        "sfx": "ui_click",
    },
    {
        "name": "social_short_video",
        "keywords": ["小红书", "抖音", "视频号", "快手", "b站", "公众号", "社交媒体", "短视频", "直播", "博主", "粉丝", "点赞", "评论", "私信", "流量", "爆款", "完播率", "口播", "剪辑", "获客", "运营"],
        "video_queries": ["smartphone scrolling social media", "video editing studio", "camera filming studio"],
        "image_queries": ["smartphone social media app", "content creator filming", "video editing timeline"],
        "receipt_topic": "社交媒体",
        "templates": ["saas_sidebar_showcase", "saas_receipt_verdict", "social_feed_sim", "phone_mockup_reels"],
        "sfx": "msg_pop",
    },
    {
        "name": "business_money_finance",
        "keywords": ["赚钱", "营收", "利润", "成本", "省钱", "降本", "预算", "价格", "报价", "融资", "股票", "金融", "投资", "银行", "变现", "商业", "老板", "公司", "团队", "创业", "客户", "销售", "订单", "简历", "boss"],
        "video_queries": ["skyscraper business district timelapse", "stock market trading screen", "business team meeting"],
        "image_queries": ["modern financial district", "business analytics chart", "handshake office"],
        "receipt_topic": "投资回报率",
        "templates": ["saas_receipt_verdict", "saas_hero_metric", "editorial_stat_sheet", "cinema_stage_chart"],
        "sfx": "highlight_chime",
    },
    {
        "name": "office_work_efficiency",
        "keywords": ["效率", "办公", "上班", "加班", "熬夜", "打工人", "职场", "会议", "汇报", "周报", "ppt", "表格", "excel", "文档", "人工", "手动", "重复"],
        "video_queries": ["busy office timelapse", "person working laptop coffee", "late night office work"],
        "image_queries": ["modern minimalist desk setup", "busy office coworkers", "coffee laptop morning"],
        "receipt_topic": "自动化技术",
        "templates": ["speed_race", "radar_to_sheet", "before_after_wipe"],
        "sfx": "clock_tick",
    },
    {
        "name": "data_analytics",
        "keywords": ["数据", "统计", "报表", "看板", "增长", "翻倍", "提升", "下降", "百分比", "指标", "评测", "跑分", "排名", "第一", "榜单"],
        "video_queries": ["data visualization screen", "digital network globe", "scientist analyzing data"],
        "image_queries": ["analytics dashboard monitor", "big data visualization", "infographic screen"],
        "receipt_topic": "数据分析",
        "templates": ["prism_metric_monolith_3d", "bar_race_leaderboard", "radar_pentagon_chart"],
        "sfx": "tick_roll",
    },
    {
        "name": "hardware_chip_robot",
        "keywords": ["芯片", "显卡", "gpu", "算力", "服务器", "机器人", "机械臂", "硬件", "手机", "电脑", "新能源汽车", "自动驾驶", "无人机", "工厂", "制造", "3d", "渲染", "特效"],
        "video_queries": ["industrial robot arm factory", "circuit board close up", "automated warehouse"],
        "image_queries": ["semiconductor silicon wafer", "industrial robotics", "modern electric car"],
        "receipt_topic": "集成电路",
        "templates": ["bento_glass_stack_3d", "spatial_carousel_deck_3d", "shader_tyndall_reveal"],
        "sfx": "laser_zap",
    },
    {
        "name": "city_travel_world",
        "keywords": ["城市", "北京", "上海", "深圳", "杭州", "广州", "纽约", "硅谷", "全球", "世界", "时代", "未来", "趋势", "街头", "地铁", "高铁", "飞机"],
        "video_queries": ["city night traffic timelapse", "earth from space", "high speed train"],
        "image_queries": ["modern city skyline dusk", "aerial city highway", "earth horizon space"],
        "receipt_topic": None,
        "templates": ["magazine_editorial_split", "timeline_evolution", "kinetic_hero"],
        "sfx": "swoosh_reverse",
    },
    {
        "name": "education_research",
        "keywords": ["大学", "高校", "留学", "招生", "考试", "学习", "读书", "论文", "科研", "知识", "课程", "学生", "老师", "认知"],
        "video_queries": ["university library studying", "turning book pages", "laboratory research"],
        "image_queries": ["university campus library", "open book warm light", "researcher microscope"],
        "receipt_topic": "高等教育",
        "templates": ["highlighter_doc_extract", "mindmap_burst", "timeline_evolution"],
        "sfx": "page_flip",
    },
    {
        "name": "health_fitness_life",
        "keywords": ["健康", "健身", "运动", "跑步", "减肥", "睡眠", "大脑", "医疗", "医生", "饮食", "咖啡", "生活", "情绪", "焦虑"],
        "video_queries": ["runner morning sunlight", "pouring coffee slow motion", "medical laboratory"],
        "image_queries": ["fitness workout gym", "healthy lifestyle morning", "human brain illustration"],
        "receipt_topic": None,
        "templates": ["paper_balance_scale", "before_after_wipe", "floating_wing_badges"],
        "sfx": "warm_swell",
    },
]

_FALLBACK_VIDEO_POOL = [
    "city night traffic timelapse",
    "modern office workspace",
    "typing on laptop close up",
    "technology data network",
    "earth from space",
    "coffee cup desk work",
]

_FALLBACK_IMAGE_POOL = [
    "modern workspace laptop",
    "futuristic technology abstract",
    "city skyline architecture",
    "creative studio desk",
    "digital network light",
    "minimalist notebook pen",
]


def get_engine_capabilities() -> dict[str, Any]:
    """汇总当前引擎自由画布能力、音效、BGM 与多源素材池库存状态。"""
    local_vids = list_local_library_assets(kind="video")
    local_imgs = list_local_library_assets(kind="image")
    custom_audio = get_custom_audio_summary()
    sfx_sources = get_sfx_sources_status()
    return {
        "mode": "free_canvas",
        "sfx_count": len(SFX_CATALOG),
        "sfx_catalog": SFX_CATALOG,
        "custom_audio": custom_audio,
        "sfx_sources": sfx_sources,
        "bgm_styles": [
            "clean_minimal",
            "tech_groove",
            "business_pulse",
            "warm_story",
            "cinematic_epic",
            "indie_vibe",
            "phonk_showreel",
            "nudisco_ui",
            "lofi_editorial",
            "felt_piano",
            "silicon_minimal",
            "science_pulse",
            "chill_jazz",
            "investigative_doc",
            "humanist_hope",
            "deep_house_design",
            "deep_ambient",
        ],
        "pacing_modes": {
            "rich": "丰沛快节奏（每 3.5-5s 切换素材/视觉演进，高频语义点睛微音效 + 人声自动闪避）",
            "ultra": "极致拉满（每 2.2-3.5s 密集切换素材/自由画面动效，全节拍微音效响应 + 人声护航）",
            "curated": "克制留白（适合严肃深度访谈或温情慢叙事）",
        },
        "providers_ready": {
            "video": available_providers(kind="video"),
            "image": available_providers(kind="image"),
            "sfx": available_providers(kind="sfx"),
            "web_receipt": ["playwright_2x_dpi_url", "wikipedia_auto_topic_card"],
        },
        "local_library": {
            "videos": len(local_vids),
            "images": len(local_imgs),
            "total": len(local_vids) + len(local_imgs),
        },
    }


def _detect_dominant_clusters(full_text: str) -> list[dict[str, Any]]:
    low = full_text.lower()
    scored: list[tuple[int, dict[str, Any]]] = []
    for cl in SEMANTIC_CLUSTERS:
        hits = sum(low.count(kw) for kw in cl["keywords"])
        if hits > 0:
            scored.append((hits, cl))
    scored.sort(key=lambda x: -x[0])
    return [c for _, c in scored[:3]]


def _suggest_visual_intent(
    text: str,
    slot_idx: int,
    total_slots: int,
    matched_clusters: list[dict[str, Any]],
) -> tuple[str, str, str]:
    """根据口播文案语义输出纯创意方向提示与推荐音效（绝不绑定固定模板 ID）。"""
    low = text.lower()
    cluster_sfx = str(matched_clusters[0].get("sfx") or "wood_tap") if matched_clusters else "wood_tap"

    if slot_idx == 0:
        return "opening_hook", "开场让贴题实拍动作直接提出问题，主体清晰，必要时只在空处标一处细节", "riser_hit"
    if slot_idx == total_slots - 1 and total_slots >= 3:
        return "closing_takeaway", "收尾记忆锚点：凝练核心金句与行动印记，与开场呼应", "success_chord"
    if re.search(r"\d+(?:\.\d+)?\s*(?:%|倍|万|亿|小时|分钟|秒|元|块|刀|x|×)", low):
        return "data_impact", "数据冲击：把关键数字与比例关系做成定制化图形/动态标尺，避免普通纯文字卡片", "glass_ting"
    if any(k in low for k in ("但是", "其实", "误区", "不要", "错", "反差", "对比", "vs", "以前", "现在")):
        return "contrast_reversal", "反差与对比：用空间割裂、明暗或前后演进隐喻呈现新旧/正反碰撞", "strike_slash"
    if any(k in low for k in ("步骤", "流程", "第一", "第二", "第三", "架构", "原理", "链路", "系统", "自动")):
        return "mechanism_diagram", "机制拆解：绘制贴合当前业务语境的动态连线图/分层结构/真实操作过程", "ui_click"
    if any(k in low for k in ("历史", "演进", "趋势", "未来", "变化", "几年", "年代")):
        return "timeline_arc", "时间弧线：设计连续推进的时空坐标或演化轨迹", "whoosh_cut"
    if any(k in low for k in ("案例", "实测", "演示", "界面", "打开", "截图", "效果")):
        return "evidence_showcase", "实证展示：突出真实画面/录屏/截图细节，配合精准局部聚焦或轻巧标注", "camera_shutter"
    return "narrative_metaphor", "概念隐喻：围绕本句意象自由构图、融合实拍氛围或定制 SVG/3D/排版视觉", cluster_sfx


# 先找可拍到的动作，再用主题扩展同义检索，避免泛词挤掉具体操作。
_ACTION_SEARCH = (
    (r"调试|报错|单元测试|测试失败|运行测试|测试通过|大于号|小于号|修复.{0,5}(代码|错误|漏洞)", "developer debugging code on screen"),
    (r"写代码|编程|敲代码|代码编辑器", "programmer typing code close up"),
    (r"提示词|输入框", "typing text in chat window"),
    (r"订单|运费|免邮", "online shopping checkout cart"),
    (r"表格|excel|电子表单", "spreadsheet data entry screen"),
    (r"群聊|群消息|微信|私信|收件箱|发消息", "reading messages on smartphone"),
    (r"剪辑|时间线|剪视频", "video editor timeline close up"),
    (r"扫码|支付|付款|结账", "mobile payment checkout"),
    (r"会议记录|开会|会议纪要", "taking meeting notes"),
    (r"搜索|搜一下|查资料", "typing search query browser"),
    (r"充电|电量", "phone battery charging close up"),
    (r"成本|利润|营收|预算|账单", "analyzing financial reports"),
    (r"跑步|晨跑", "runner feet close up"),
)


def analyze_content_slots(
    subtitles: list[dict[str, Any]],
    pacing: str = "rich",
    *,
    aspect: str = "16:9",
    project_name: str = "matcher",
    usage_ledger_path: str | Path | None = None,
) -> list[dict[str, Any]]:
    """将口播字幕流按内容密度切分为高密度视觉槽位，并生成每个槽位的多路素材检索词与 64 套平等选角建议。"""
    if not subtitles:
        return []

    pacing_norm = pacing.lower().strip()
    target_slot_sec = 2.8 if pacing_norm == "ultra" else (4.2 if pacing_norm == "rich" else 6.2)
    max_slot_sec = 4.5 if pacing_norm == "ultra" else (6.5 if pacing_norm == "rich" else 9.0)

    full_text = " ".join(str(s.get("text", "")) for s in subtitles)
    global_clusters = _detect_dominant_clusters(full_text)

    # 1. 聚合相邻短句为节奏舒适的视觉槽位
    raw_slots: list[dict[str, Any]] = []
    cur_subs: list[dict[str, Any]] = []
    for sub in subtitles:
        st = float(sub.get("start", 0.0))
        ed = float(sub.get("end", st + 1.5))
        if not cur_subs:
            cur_subs = [sub]
            continue
        slot_start = float(cur_subs[0].get("start", 0.0))
        cur_dur = ed - slot_start
        prev_txt = str(cur_subs[-1].get("text", ""))
        sentence_break = prev_txt.endswith(("。", "！", "？", "!", "?", "；"))
        if cur_dur >= max_slot_sec or (cur_dur >= target_slot_sec and (sentence_break or len(cur_subs) >= 2)):
            raw_slots.append({
                "start": round(slot_start, 3),
                "end": round(float(cur_subs[-1].get("end", st)), 3),
                "text": " ".join(str(x.get("text", "")).strip() for x in cur_subs),
            })
            cur_subs = [sub]
        else:
            cur_subs.append(sub)

    if cur_subs:
        raw_slots.append({
            "start": round(float(cur_subs[0].get("start", 0.0)), 3),
            "end": round(float(cur_subs[-1].get("end", 0.0)), 3),
            "text": " ".join(str(x.get("text", "")).strip() for x in cur_subs),
        })

    # 2. 为每一槽匹配多维中英检索词、素材形态与纯自由画面意图建议（零固定模板）
    custom_sfx_set = set(get_custom_audio_summary().get("custom_sfx") or [])
    enriched: list[dict[str, Any]] = []

    for idx, slot in enumerate(raw_slots):
        txt = slot["text"]
        low = txt.lower()
        hit_clusters = [cl for cl in SEMANTIC_CLUSTERS if any(kw in low for kw in cl["keywords"])]
        active_clusters = hit_clusters if hit_clusters else global_clusters
        actions = [query for pattern, query in _ACTION_SEARCH if re.search(pattern, low)]
        if actions or len(active_clusters) > 1:
            active_clusters = [cl for cl in active_clusters if cl["name"] != "ai_agent_llm"]

        vid_queries = list(actions)
        img_queries = list(actions)
        receipt_topic: str | None = None
        cn_tags = re.findall(r"[\u4e00-\u9fff]{2,5}|[a-zA-Z0-9]{2,15}", txt)[:6]

        for cl in active_clusters:
            for vq in cl["video_queries"]:
                if vq not in vid_queries:
                    vid_queries.append(vq)
            for iq in cl["image_queries"]:
                if iq not in img_queries:
                    img_queries.append(iq)
            if not receipt_topic and cl.get("receipt_topic") and cl in hit_clusters:
                receipt_topic = cl["receipt_topic"]

        vid_queries.append(_FALLBACK_VIDEO_POOL[idx % len(_FALLBACK_VIDEO_POOL)])
        img_queries.append(_FALLBACK_IMAGE_POOL[idx % len(_FALLBACK_IMAGE_POOL)])

        intent_id, intent_brief, sfx = _suggest_visual_intent(
            txt,
            slot_idx=idx,
            total_slots=len(raw_slots),
            matched_clusters=active_clusters,
        )

        # 决定该槽优先融合哪种 B-roll 轨形态
        if receipt_topic and re.search(r"官网|原文|据报道|来源|截图|官方发布", txt):
            prefer_kind = "receipt"
            prefer_layout = "overlay"
        else:
            prefer_kind = "video"
            prefer_layout = "full"

        sfx_hint = resolve_motion_cue_query(sfx)
        enriched.append({
            "slot_index": idx,
            "start": slot["start"],
            "end": slot["end"],
            "duration": round(slot["end"] - slot["start"], 2),
            "text": txt,
            "semantic_clusters": [c["name"] for c in active_clusters],
            "cn_tags": cn_tags,
            "video_queries": vid_queries[:3],
            "image_queries": img_queries[:3],
            "receipt_topic": receipt_topic,
            "recommended_broll": {
                "prefer_kind": prefer_kind,
                "prefer_layout": prefer_layout,
                "lead_sec": 0.2,
            },
            "visual_intent": {
                "intent": intent_id,
                "brief": intent_brief,
                "sfx": sfx,
                "sfx_source": "custom_cc0_foley" if sfx in custom_sfx_set else "synth_fallback",
                "sfx_search_hint": {
                    "query": sfx_hint["query"],
                    "max_dur": sfx_hint["max_dur"],
                },
            },
        })

    return enriched


def _quick_md5(path: Path) -> str:
    h = hashlib.md5()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(1 << 20)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _discover_own_assets(proj: Path, own_dir: str | Path | None = None) -> list[dict[str, Any]]:
    """扫描并导入项目自有实拍/实机录屏素材（assets/own、assets/broll 及 --own-dir），自动跳过主口播原片。"""
    own_target = proj / "assets" / "own"
    input_mp4 = proj / "input.mp4"
    input_md5 = _quick_md5(input_mp4) if input_mp4.is_file() else ""
    input_size = input_mp4.stat().st_size if input_mp4.is_file() else -1

    if own_dir is not None:
        src_root = Path(own_dir).resolve()
        if src_root.is_dir():
            own_target.mkdir(parents=True, exist_ok=True)
            for p in sorted(src_root.iterdir()):
                if not p.is_file():
                    continue
                ext = p.suffix.lower()
                if ext not in VIDEO_EXTS and ext not in IMAGE_EXTS:
                    continue
                if input_md5 and p.stat().st_size == input_size and _quick_md5(p) == input_md5:
                    continue
                if "出镜" in p.stem and ext in VIDEO_EXTS:
                    continue
                dst = own_target / p.name
                if not dst.is_file() or dst.stat().st_size != p.stat().st_size:
                    shutil.copy2(p, dst)

    found: list[dict[str, Any]] = []
    seen_paths: set[Path] = set()
    for folder in (own_target, proj / "assets" / "broll"):
        if not folder.is_dir():
            continue
        for p in sorted(folder.iterdir()):
            if not p.is_file():
                continue
            rp = p.resolve()
            if rp in seen_paths:
                continue
            ext = p.suffix.lower()
            if ext not in VIDEO_EXTS and ext not in IMAGE_EXTS:
                continue
            seen_paths.add(rp)
            rel = str(rp.relative_to(proj)).replace("\\", "/")
            kind = "video" if ext in VIDEO_EXTS else "image"
            tokens = [tok.lower() for tok in re.findall(r"[A-Za-z0-9]+|[\u4e00-\u9fff]{2,}", p.stem)]
            found.append({
                "file": rel,
                "kind": kind,
                "source": "own" if folder == own_target else "project_broll",
                "stem": p.stem,
                "tokens": tokens,
                "sha256": hashlib.sha256(p.read_bytes()[:65536]).hexdigest()[:16],
            })
    return found


def _score_own_asset_for_slot(asset: dict[str, Any], slot_text: str) -> int:
    low = slot_text.lower()
    score = 0
    for tok in asset.get("tokens", []):
        if len(tok) >= 2 and tok in low:
            score += 10
        elif len(tok) >= 2:
            for i in range(len(tok) - 1):
                bi = tok[i : i + 2]
                if bi in low:
                    score += 4
    if asset.get("source") == "own":
        score += 2
    return score


def match_project_assets(
    project_dir: str | Path,
    pacing: str = "rich",
    per_query_count: int = 3,
    max_video_themes: int = 4,
    max_image_themes: int = 4,
    with_receipts: bool = False,
    max_receipts: int = 1,
    auto_promote: bool = True,
    text_override: str | None = None,
    own_dir: str | Path | None = None,
    own_first: bool = True,
    external_stock: bool = False,
) -> dict[str, Any]:
    """按视频逐字稿语义优先匹配自有实拍素材与 51 套高定 SaaS 组件，仅按需克制补充外部素材与网页截图。"""
    proj = Path(project_dir).resolve()
    proj.mkdir(parents=True, exist_ok=True)

    is_portrait_project = False
    sb_path = proj / "storyboard.json"
    if sb_path.is_file():
        try:
            sb_meta = json.loads(sb_path.read_text(encoding="utf-8")).get("meta") or {}
            _, _, is_portrait_project = resolve_canvas_size(sb_meta if isinstance(sb_meta, dict) else {})
        except Exception:
            is_portrait_project = False

    own_assets = _discover_own_assets(proj, own_dir=own_dir)
    seed_stats = seed_local_library_from_workspace() if external_stock and auto_promote else {"videos": 0, "images": 0}

    subtitles: list[dict[str, Any]] = []
    sub_file = proj / "subtitles.json"
    if text_override and text_override.strip():
        parts = [p.strip() for p in re.split(r"[。！？!?；;\n]+", text_override) if p.strip()]
        t_cur = 0.0
        for p in parts:
            dur = max(2.4, min(5.0, len(p) * 0.24))
            subtitles.append({"start": round(t_cur, 2), "end": round(t_cur + dur, 2), "text": p})
            t_cur += dur
    elif sub_file.is_file():
        subtitles = json.loads(sub_file.read_text(encoding="utf-8"))
    else:
        raise FileNotFoundError(
            f"未找到 {sub_file}；请先运行 prep 提取字幕，或通过 --text 传入测试文案。"
        )

    slots = analyze_content_slots(subtitles, pacing=pacing)

    need_external = bool(external_stock or (not own_first))

    vid_tasks: list[tuple[str, list[str], list[str]]] = []
    img_tasks: list[tuple[str, list[str], list[str]]] = []
    receipt_topics: list[str] = []
    seen_vq: set[str] = set()
    seen_iq: set[str] = set()

    for sl in slots:
        if need_external:
            vqs = sl["video_queries"]
            if vqs and vqs[0] not in seen_vq and len(vid_tasks) < max_video_themes:
                seen_vq.add(vqs[0])
                vid_tasks.append((vqs[0], vqs[1:], sl["cn_tags"]))
            iqs = sl["image_queries"]
            if iqs and iqs[0] not in seen_iq and len(img_tasks) < max_image_themes:
                seen_iq.add(iqs[0])
                img_tasks.append((iqs[0], iqs[1:], sl["cn_tags"]))
        if with_receipts:
            rt = sl.get("receipt_topic")
            if rt and rt not in receipt_topics and len(receipt_topics) < max_receipts:
                receipt_topics.append(rt)

    video_pool: dict[str, list[dict[str, Any]]] = {}
    image_pool: dict[str, list[dict[str, Any]]] = {}
    receipt_pool: dict[str, dict[str, Any]] = {}
    fetch_errors: list[str] = []

    if need_external and (vid_tasks or img_tasks):
        def _run_stock_job(kind: str, primary_q: str, alts: list[str], cn_tags: list[str]) -> tuple[str, str, dict[str, Any]]:
            res = fetch_stock_assets(
                proj,
                query=primary_q,
                kind=kind,
                count=per_query_count,
                aggregate=True,
                extra_queries=[*alts, *cn_tags[:2]],
                auto_promote=auto_promote,
                tags=[*cn_tags, primary_q],
                origin_project=proj.name,
                orientation="portrait" if is_portrait_project else "landscape",
                is_portrait=is_portrait_project,
            )
            return kind, primary_q, res

        with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
            futs = []
            for pq, alts, tags in vid_tasks:
                futs.append(pool.submit(_run_stock_job, "video", pq, alts, tags))
            for pq, alts, tags in img_tasks:
                futs.append(pool.submit(_run_stock_job, "image", pq, alts, tags))
            for fut in concurrent.futures.as_completed(futs):
                try:
                    kind, pq, res = fut.result()
                    if kind == "video":
                        video_pool[pq] = res.get("candidates", [])
                    else:
                        image_pool[pq] = res.get("candidates", [])
                except Exception as exc:
                    fetch_errors.append(str(exc))

    if with_receipts and receipt_topics:
        for topic in receipt_topics[:max_receipts]:
            try:
                rec = capture_topic_receipt(proj, topic=topic)
                receipt_pool[topic] = rec
            except Exception as exc:
                fetch_errors.append(f"receipt({topic}): {exc}")

    # 将拉取到的海量不重复候选分配绑定到每一个时间槽位（严格防同 SHA-256 重复分配）
    from .stock import get_recent_broll_usage, get_retired_broll_hashes
    assigned_sha = set(get_recent_broll_usage(exclude_project=proj.name)) | set(get_retired_broll_hashes())
    all_videos = [item for batch in video_pool.values() for item in batch]
    all_images = [item for batch in image_pool.values() for item in batch]

    for sl in slots:
        slot_vids: list[str] = []
        slot_imgs: list[str] = []
        own_hits: list[dict[str, Any]] = []

        if own_assets:
            scored = sorted(
                ((_score_own_asset_for_slot(a, sl["text"]), a) for a in own_assets),
                key=lambda x: x[0],
                reverse=True,
            )
            for sc, asset in scored:
                if sc >= 6:
                    own_hits.append({"file": asset["file"], "kind": asset["kind"], "score": sc})
                    if asset["kind"] == "video" and asset["file"] not in slot_vids:
                        slot_vids.append(asset["file"])
                    elif asset["kind"] == "image" and asset["file"] not in slot_imgs:
                        slot_imgs.append(asset["file"])

        primary_vq = sl["video_queries"][0] if sl["video_queries"] else ""
        primary_iq = sl["image_queries"][0] if sl["image_queries"] else ""

        if not slot_vids:
            for v in video_pool.get(primary_vq, []):
                sha = str(v.get("sha256") or v.get("file"))
                if sha not in assigned_sha and len(slot_vids) < 1:
                    assigned_sha.add(sha)
                    slot_vids.append(v["file"])
                    break

        if not slot_imgs:
            for im in image_pool.get(primary_iq, []):
                sha = str(im.get("sha256") or im.get("file"))
                if sha not in assigned_sha and len(slot_imgs) < 1:
                    assigned_sha.add(sha)
                    slot_imgs.append(im["file"])

        if not slot_vids:
            fetch_errors.append(f"{sl['start']:.2f}s 未命中可用实拍，请补充：{primary_vq}")
        r_topic = sl.get("receipt_topic")
        r_file = receipt_pool[r_topic]["file"] if (r_topic and r_topic in receipt_pool) else None
        sl["matched_candidates"] = {
            "own_hits": own_hits,
            "videos": slot_vids,
            "images": slot_imgs,
            "receipt": r_file,
        }

    unique_videos = len({v.get("sha256") or v["file"] for v in all_videos}) + sum(1 for a in own_assets if a["kind"] == "video")
    unique_images = len({i.get("sha256") or i["file"] for i in all_images}) + sum(1 for a in own_assets if a["kind"] == "image")
    lib_total = len(list_local_library_assets(kind="all"))

    plan = {
        "project": proj.name,
        "pacing": pacing,
        "strategy": "own_first_free_canvas" if own_first else "multi_source_aggregate",
        "own_assets": own_assets,
        "summary": {
            "slots_count": len(slots),
            "own_assets_count": len(own_assets),
            "unique_videos_fetched": unique_videos,
            "unique_images_fetched": unique_images,
            "receipts_captured": len(receipt_pool),
            "total_unique_assets_ready": unique_videos + unique_images + len(receipt_pool),
            "distinct_intents_planned": len({(s.get("visual_intent") or {}).get("intent", "free") for s in slots}),
            "local_library_total_after_promote": lib_total,
            "workspace_seeded": seed_stats,
        },
        "slots": slots,
        "warnings": fetch_errors,
    }
    out_plan = proj / "content_match_plan.json"
    out_plan.write_text(json.dumps(plan, ensure_ascii=False, indent=2), encoding="utf-8")
    plan["plan_path"] = str(out_plan)
    return plan
