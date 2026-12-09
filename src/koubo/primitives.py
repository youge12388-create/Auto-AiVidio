"""全量 64 套舞台动效原语统一能力名片、内容驱动平等打分器与跨片防撞脸账本。

核心设计原则（三层零冲突架构 · 演员选角层）：
1. 剪辑技能（editorial.py / skills/editing-craft）作为唯一总导演，决定每句话剪不剪、何时切、
   用实拍还是图文、以及语义与画面需求（M.* / NEED.*）；
2. 本模块为全部 64 套动效建立平等的“能力名片”（PRIMITIVE_CAPABILITIES），彻底取消任何
   “新拆解模块默认排第一”或“画风暗绑招牌动效”的特权；
3. 按【贴题度 + 题材亲和 + 实拍协同 + 画幅适配 + 能量配额 + 片内/跨片新鲜度】打分，
   输出首选 + 备选列表与人话入选理由，并自动维护跨片使用账本防止连发撞脸。
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import ROOT_DIR

DEFAULT_USAGE_LEDGER_PATH = ROOT_DIR / "cache" / "primitive_usage_ledger.json"
DEFAULT_PRIMITIVE_COOLDOWN_PROJECTS = 2
DEFAULT_PRIMITIVE_OVERLAP_FAIL_RATIO = 0.30
CONTAINER_TEMPLATES = frozenset({"framed_media_callout", "chapter_bumper", "person_callout"})


def _card(
    semantics: list[str],
    needs: list[str],
    domains: list[str],
    *,
    aspects: str = "both",
    density: str = "medium",
    energy: str = "low",
    media_role: str = "none",
    min_hold_s: float = 2.0,
    moves: list[str] | None = None,
    sfx: str = "wood_tap",
) -> dict[str, Any]:
    return {
        "semantics": list(semantics),
        "needs": list(needs),
        "domains": list(domains),
        "aspects": aspects,          # "both" | "16:9" | "9:16"
        "density": density,          # "low" | "medium" | "high"
        "energy": energy,            # "low" | "mid" | "high"
        "media_role": media_role,    # "none" | "optional" | "embedded" | "sandwich"
        "min_hold_s": float(min_hold_s),
        "moves": list(moves or []),
        "sfx": sfx,
    }


# 全部 64 套内置原语的平等能力名片（键集合严格 1:1 覆盖 matcher.STAGE_EFFECT_CATALOG）
PRIMITIVE_CAPABILITIES: dict[str, dict[str, Any]] = {
    # --- 0. 可组合动效语法原语（7 套 · 与其余 57 套完全平等竞选） ---
    "kinetic_stamp_pop": _card(
        ["M.HOOK", "M.EMPHASIS", "M.PUNCHLINE", "M.DATA", "M.TURN"],
        ["NEED.EMPHASIS", "NEED.QUANTITY"],
        ["general", "finance", "ai", "social", "life"],
        aspects="both", density="low", energy="mid", media_role="optional", min_hold_s=1.8,
        moves=["语素错峰盖章", "数字滚停落定", "开场悬念定帧"], sfx="micro_pop_soft",
    ),
    "card_stack_3d": _card(
        ["M.MECHANISM", "M.STEP", "M.LIST"],
        ["NEED.STRUCTURE"],
        ["ai", "coding", "hardware", "efficiency"],
        aspects="both", density="medium", energy="low", media_role="optional", min_hold_s=3.0,
        moves=["轴测分层展开", "顶板磨砂透视底层"], sfx="swoosh_reverse",
    ),
    "card_flip_reveal": _card(
        ["M.COMPARE", "M.TURN", "M.CHOICE"],
        ["NEED.CONTRAST", "NEED.EVIDENCE"],
        ["general", "finance", "life", "ai", "social"],
        aspects="both", density="medium", energy="mid", media_role="embedded", min_hold_s=3.2,
        moves=["误区翻面揭真相", "双卡3D反转对比"], sfx="card_snap_crisp",
    ),
    "framed_media_callout": _card(
        ["M.EXAMPLE", "M.DEMO", "M.QUOTE", "M.MECHANISM", "M.HOOK"],
        ["NEED.EVIDENCE", "NEED.IDENTITY", "NEED.EMPHASIS"],
        ["general", "social", "browser", "life", "finance", "hardware"],
        aspects="both", density="medium", energy="low", media_role="sandwich", min_hold_s=2.4,
        moves=["画框实拍配浮标胶囊", "框外多级排版批注"], sfx="air_slide_soft",
    ),
    "parallax_wall_hero": _card(
        ["M.HOOK", "M.EXAMPLE", "M.ENDING"],
        ["NEED.EVIDENCE", "NEED.QUANTITY"],
        ["social", "ai", "finance", "city"],
        aspects="both", density="high", energy="mid", media_role="embedded", min_hold_s=2.6,
        moves=["多案例视差贴片墙", "标题左让飞入KPI卡"], sfx="air_slide_soft",
    ),
    "timeline_graph_flow": _card(
        ["M.TIMEPLACE", "M.MECHANISM", "M.STEP", "M.SPATIAL"],
        ["NEED.STRUCTURE"],
        ["education", "finance", "ai", "city", "coding"],
        aspects="both", density="high", energy="low", media_role="optional", min_hold_s=3.2,
        moves=["沿线节点巡游", "单锚点描边抽线", "迂回与直线路径对比"], sfx="clock_tick",
    ),
    "asymmetric_focus_morph": _card(
        ["M.COMPARE", "M.CHOICE", "M.LIST"],
        ["NEED.CONTRAST"],
        ["ai", "hardware", "finance", "efficiency"],
        aspects="both", density="medium", energy="low", media_role="optional", min_hold_s=3.2,
        moves=["不对称双卡无缝变焦", "同屏焦点平滑切换"], sfx="air_slide_soft",
    ),

    # --- S. 现代软件 / SaaS 极简组件（6 套） ---
    "saas_hero_metric": _card(
        ["M.HOOK", "M.DATA", "M.CLAIM", "M.TITLE"],
        ["NEED.QUANTITY", "NEED.EMPHASIS"],
        ["ai", "coding", "efficiency", "finance"],
        aspects="both", density="low", energy="low", media_role="none", min_hold_s=2.2,
        moves=["极简留白巨物数字宣言"], sfx="glass_ting",
    ),
    "saas_compare_flow": _card(
        ["M.COMPARE", "M.TURN", "M.MECHANISM"],
        ["NEED.CONTRAST", "NEED.STRUCTURE"],
        ["ai", "efficiency", "browser", "coding"],
        aspects="both", density="medium", energy="low", media_role="none", min_hold_s=3.0,
        moves=["旧方式到新范式演进对照"], sfx="soft_thud",
    ),
    "saas_receipt_verdict": _card(
        ["M.LIST", "M.DATA", "M.PUNCHLINE", "M.ENDING"],
        ["NEED.QUANTITY", "NEED.EVIDENCE"],
        ["finance", "efficiency", "social", "life"],
        aspects="both", density="high", energy="low", media_role="none", min_hold_s=3.2,
        moves=["小票清单算账汇总定论"], sfx="cash_chime",
    ),
    "saas_sidebar_showcase": _card(
        ["M.LIST", "M.DEMO", "M.EXAMPLE"],
        ["NEED.STRUCTURE", "NEED.EVIDENCE"],
        ["browser", "social", "ai", "coding"],
        aspects="both", density="high", energy="low", media_role="embedded", min_hold_s=3.2,
        moves=["侧边目录联动双卡展陈"], sfx="ui_click",
    ),
    "saas_curve_flow": _card(
        ["M.STEP", "M.MECHANISM"],
        ["NEED.STRUCTURE"],
        ["ai", "browser", "efficiency", "coding"],
        aspects="both", density="medium", energy="low", media_role="none", min_hold_s=3.0,
        moves=["贝塞尔曲线自动化节点串联"], sfx="pen_click",
    ),
    "saas_window_stage": _card(
        ["M.DEMO", "M.EXAMPLE", "M.MECHANISM"],
        ["NEED.EVIDENCE"],
        ["coding", "browser", "ai", "efficiency"],
        aspects="both", density="medium", energy="low", media_role="optional", min_hold_s=3.0,
        moves=["左文说明配右侧软件窗口实操"], sfx="ui_click",
    ),

    # --- A. 人物伴讲与开场 / 章节仪式（5 套） ---
    "person_callout": _card(
        ["M.HOOK", "M.QUESTION", "M.CALL", "M.INTRO_OTHER", "M.SELF"],
        ["NEED.IDENTITY", "NEED.EMPHASIS"],
        ["general", "social", "life", "education"],
        aspects="both", density="low", energy="low", media_role="none", min_hold_s=2.0,
        moves=["真人立卡呼出大字提问与号召"], sfx="pop_card",
    ),
    "floating_wing_badges": _card(
        ["M.DEFINE", "M.LIST", "M.CLAIM", "M.HOOK"],
        ["NEED.EMPHASIS", "NEED.STRUCTURE"],
        ["general", "social", "life", "education"],
        aspects="both", density="low", energy="low", media_role="none", min_hold_s=2.4,
        moves=["侧翼毛玻璃胶囊逐枚点亮"], sfx="bubble_pop",
    ),
    "chapter_bumper": _card(
        ["M.CHAPTER", "M.TRANSITION", "M.TITLE"],
        ["NEED.EMPHASIS"],
        ["general", "education", "finance", "city"],
        aspects="both", density="low", energy="mid", media_role="none", min_hold_s=1.4,
        moves=["撞色扉页干净切章"], sfx="bumper_hit",
    ),
    "kinetic_hero": _card(
        ["M.PUNCHLINE", "M.CLAIM", "M.TITLE", "M.ENDING"],
        ["NEED.EMPHASIS"],
        ["general", "city", "education", "finance"],
        aspects="both", density="low", energy="mid", media_role="none", min_hold_s=2.2,
        moves=["背景巨字与核心宣言定帧"], sfx="soft_thud",
    ),
    "kinetic_typo_stomp": _card(
        ["M.HOOK", "M.EMPHASIS", "M.TURN", "M.JOKE"],
        ["NEED.EMPHASIS"],
        ["social", "general", "efficiency"],
        aspects="both", density="low", energy="high", media_role="none", min_hold_s=1.8,
        moves=["三拍重音巨字弹簧砸屏"], sfx="bass_drop",
    ),

    # --- B. 3D 空间与粒子 / 光束 / 纸面物理（10 套） ---
    "orbit_3d_ring": _card(
        ["M.EXAMPLE", "M.LIST", "M.SPATIAL"],
        ["NEED.EVIDENCE", "NEED.STRUCTURE"],
        ["social", "hardware", "city", "ai"],
        aspects="16:9", density="medium", energy="mid", media_role="embedded", min_hold_s=3.2,
        moves=["多案例环形3D轨道旋转定焦"], sfx="swoosh_reverse",
    ),
    "scroll_converge": _card(
        ["M.PUNCHLINE", "M.MECHANISM", "M.ENDING"],
        ["NEED.STRUCTURE"],
        ["ai", "data", "browser", "efficiency"],
        aspects="both", density="medium", energy="mid", media_role="none", min_hold_s=2.8,
        moves=["多路信息流向心汇聚核心"], sfx="riser_hit",
    ),
    "stage_wall_3d": _card(
        ["M.EXAMPLE", "M.SPATIAL", "M.HOOK"],
        ["NEED.EVIDENCE"],
        ["hardware", "social", "city", "ai"],
        aspects="16:9", density="high", energy="mid", media_role="embedded", min_hold_s=3.0,
        moves=["纵深曲面多屏产品画廊墙"], sfx="swoosh_reverse",
    ),
    "particle_converge": _card(
        ["M.DATA", "M.HOOK", "M.EMPHASIS"],
        ["NEED.QUANTITY"],
        ["ai", "hardware", "data", "finance"],
        aspects="both", density="low", energy="high", media_role="none", min_hold_s=2.4,
        moves=["星云粒子聚合揭晓里程碑大数"], sfx="riser_hit",
    ),
    "deck_shuffle_3d": _card(
        ["M.CHOICE", "M.COMPARE", "M.LIST"],
        ["NEED.CONTRAST", "NEED.STRUCTURE"],
        ["finance", "life", "social", "general"],
        aspects="both", density="medium", energy="mid", media_role="none", min_hold_s=3.0,
        moves=["扇形多方案展开亮出王牌底牌"], sfx="page_flip",
    ),
    "beam_hub_matrix": _card(
        ["M.MECHANISM", "M.SPATIAL"],
        ["NEED.STRUCTURE"],
        ["ai", "coding", "hardware", "data"],
        aspects="16:9", density="high", energy="mid", media_role="none", min_hold_s=3.2,
        moves=["中枢光束多端生态连接矩阵"], sfx="laser_zap",
    ),
    "paper_balance_scale": _card(
        ["M.COMPARE", "M.CHOICE"],
        ["NEED.CONTRAST"],
        ["finance", "life", "education", "general"],
        aspects="both", density="low", energy="low", media_role="none", min_hold_s=2.8,
        moves=["纸面阻尼天平摇摆权衡利弊"], sfx="paper_rustle",
    ),
    "sticker_relay_handoff": _card(
        ["M.STEP", "M.MECHANISM"],
        ["NEED.STRUCTURE"],
        ["efficiency", "life", "social", "education"],
        aspects="both", density="medium", energy="low", media_role="none", min_hold_s=2.8,
        moves=["多角色贴纸抛物线接力流转"], sfx="pop_card",
    ),
    "masonry_media_collage": _card(
        ["M.EXAMPLE", "M.HOOK"],
        ["NEED.EVIDENCE"],
        ["social", "city", "life", "finance"],
        aspects="both", density="high", energy="mid", media_role="embedded", min_hold_s=2.6,
        moves=["多素材立体瀑布流拼贴快切"], sfx="shutter_burst",
    ),
    "spotlight_x_ray": _card(
        ["M.EMPHASIS", "M.TURN", "M.MECHANISM"],
        ["NEED.EMPHASIS", "NEED.EVIDENCE"],
        ["education", "finance", "hardware", "general"],
        aspects="both", density="low", energy="mid", media_role="optional", min_hold_s=2.6,
        moves=["暗场聚光灯探照扫出隐藏细节"], sfx="scan_ping",
    ),

    # --- C. 拟真软件界面、终端、手机与文档实操（8 套） ---
    "browser_agent": _card(
        ["M.DEMO", "M.STEP", "M.MECHANISM"],
        ["NEED.EVIDENCE", "NEED.STRUCTURE"],
        ["browser", "ai", "efficiency"],
        aspects="16:9", density="medium", energy="low", media_role="none", min_hold_s=3.0,
        moves=["拟真浏览器光标接管点击操作"], sfx="ui_click",
    ),
    "social_feed_sim": _card(
        ["M.QUOTE", "M.DEMO", "M.CALL", "M.EXAMPLE"],
        ["NEED.EVIDENCE", "NEED.IDENTITY"],
        ["social", "life", "browser"],
        aspects="both", density="medium", energy="low", media_role="none", min_hold_s=2.8,
        moves=["社媒帖文评论私信互动模拟"], sfx="msg_pop",
    ),
    "radar_to_sheet": _card(
        ["M.MECHANISM", "M.STEP", "M.DATA"],
        ["NEED.STRUCTURE", "NEED.QUANTITY"],
        ["data", "efficiency", "browser", "ai"],
        aspects="16:9", density="high", energy="low", media_role="none", min_hold_s=3.2,
        moves=["雷达扫描自动提取入表"], sfx="scan_ping",
    ),
    "console_hud_telemetry": _card(
        ["M.DATA", "M.MECHANISM", "M.DEMO"],
        ["NEED.QUANTITY", "NEED.EVIDENCE"],
        ["hardware", "coding", "data", "ai"],
        aspects="16:9", density="high", energy="low", media_role="none", min_hold_s=3.0,
        moves=["深色科技仪器台示波参数遥测"], sfx="digital_telemetry",
    ),
    "terminal_code_matrix": _card(
        ["M.DEMO", "M.STEP"],
        ["NEED.EVIDENCE", "NEED.STRUCTURE"],
        ["coding", "ai", "hardware"],
        aspects="both", density="medium", energy="low", media_role="none", min_hold_s=2.8,
        moves=["终端逐行敲命令与执行通过"], sfx="keyboard_burst",
    ),
    "highlighter_doc_extract": _card(
        ["M.QUOTE", "M.EMPHASIS", "M.DEFINE"],
        ["NEED.EVIDENCE", "NEED.EMPHASIS"],
        ["education", "finance", "general", "efficiency"],
        aspects="both", density="medium", energy="low", media_role="none", min_hold_s=2.8,
        moves=["报告原文荧光笔横扫划重点"], sfx="marker_swipe",
    ),
    "phone_mockup_reels": _card(
        ["M.DEMO", "M.EXAMPLE"],
        ["NEED.EVIDENCE"],
        ["social", "life", "browser", "hardware"],
        aspects="both", density="low", energy="low", media_role="optional", min_hold_s=2.6,
        moves=["微倾手机框展示移动端实操"], sfx="ui_click",
    ),
    "danmaku_barrage_storm": _card(
        ["M.JOKE", "M.HOOK", "M.TURN"],
        ["NEED.EMPHASIS"],
        ["social", "life", "general"],
        aspects="both", density="high", energy="high", media_role="none", min_hold_s=2.2,
        moves=["高密痛点吐槽弹幕风暴反转"], sfx="bubble_pop",
    ),

    # --- D. 破立反转、警示盖章与前后对比（6 套） ---
    "myth_buster": _card(
        ["M.TURN", "M.COMPARE", "M.CHOICE"],
        ["NEED.CONTRAST", "NEED.EMPHASIS"],
        ["general", "finance", "education", "life", "ai"],
        aspects="both", density="medium", energy="mid", media_role="none", min_hold_s=2.8,
        moves=["先亮误区再红线划除砸结论"], sfx="strike_slash",
    ),
    "speed_race": _card(
        ["M.COMPARE", "M.DATA"],
        ["NEED.CONTRAST", "NEED.QUANTITY"],
        ["efficiency", "ai", "hardware", "coding"],
        aspects="both", density="medium", energy="mid", media_role="none", min_hold_s=2.8,
        moves=["人工慢轨与新方案极速进度碾压"], sfx="clock_tick",
    ),
    "before_after_wipe": _card(
        ["M.COMPARE", "M.EXAMPLE"],
        ["NEED.CONTRAST"],
        ["efficiency", "life", "hardware", "ai"],
        aspects="both", density="medium", energy="low", media_role="optional", min_hold_s=2.8,
        moves=["发光分割线横扫前后状态对比"], sfx="whoosh_cut",
    ),
    "glitch_cyber_alert": _card(
        ["M.TURN", "M.EMPHASIS", "M.HOOK"],
        ["NEED.EMPHASIS"],
        ["coding", "hardware", "finance", "ai"],
        aspects="both", density="low", energy="high", media_role="none", min_hold_s=2.0,
        moves=["红灯警报与微色差提示避坑风险"], sfx="glitch_spark",
    ),
    "stamp_verdict_seal": _card(
        ["M.PUNCHLINE", "M.ENDING", "M.EMPHASIS"],
        ["NEED.EMPHASIS"],
        ["finance", "education", "general", "life"],
        aspects="both", density="low", energy="high", media_role="none", min_hold_s=2.2,
        moves=["重磅结论巨型红章砸屏定性"], sfx="stamp_slam",
    ),
    "compare": _card(
        ["M.COMPARE", "M.CHOICE"],
        ["NEED.CONTRAST"],
        ["general", "education", "finance", "efficiency", "life"],
        aspects="both", density="medium", energy="low", media_role="none", min_hold_s=2.8,
        moves=["经典双栏旧新结构清晰对照"], sfx="wood_tap",
    ),

    # --- E. 数据推演、图表增长与结构模型（8 套） ---
    "counter_equation": _card(
        ["M.DATA", "M.CLAIM"],
        ["NEED.QUANTITY"],
        ["finance", "data", "efficiency", "life"],
        aspects="both", density="low", energy="mid", media_role="none", min_hold_s=2.4,
        moves=["大数字滚停配公式算账拆解"], sfx="cash_chime",
    ),
    "funnel_conversion": _card(
        ["M.DATA", "M.MECHANISM"],
        ["NEED.QUANTITY", "NEED.STRUCTURE"],
        ["finance", "social", "data", "efficiency"],
        aspects="both", density="medium", energy="low", media_role="none", min_hold_s=3.0,
        moves=["多层转化漏斗逐级衰减留存"], sfx="coin_cascade",
    ),
    "radar_pentagon_chart": _card(
        ["M.DATA", "M.COMPARE"],
        ["NEED.QUANTITY", "NEED.CONTRAST"],
        ["hardware", "data", "ai"],
        aspects="both", density="medium", energy="low", media_role="none", min_hold_s=3.0,
        moves=["五维能力雷达多边形撑开评测"], sfx="digital_telemetry",
    ),
    "bar_race_leaderboard": _card(
        ["M.DATA", "M.COMPARE", "M.LIST"],
        ["NEED.QUANTITY", "NEED.CONTRAST"],
        ["data", "finance", "hardware", "social"],
        aspects="both", density="high", energy="mid", media_role="none", min_hold_s=3.0,
        moves=["动态条形排位榜变速超车"], sfx="tick_roll",
    ),
    "timeline_evolution": _card(
        ["M.TIMEPLACE", "M.STEP"],
        ["NEED.STRUCTURE"],
        ["education", "city", "hardware", "finance"],
        aspects="both", density="medium", energy="low", media_role="none", min_hold_s=3.0,
        moves=["里程碑时间轨道节点依次亮起"], sfx="pen_click",
    ),
    "mindmap_burst": _card(
        ["M.MECHANISM", "M.DEFINE", "M.LIST"],
        ["NEED.STRUCTURE"],
        ["education", "ai", "general", "efficiency"],
        aspects="both", density="high", energy="low", media_role="none", min_hold_s=3.0,
        moves=["中心核放射生长知识框架图"], sfx="laser_zap",
    ),
    "pipeline": _card(
        ["M.STEP", "M.MECHANISM"],
        ["NEED.STRUCTURE"],
        ["coding", "efficiency", "ai", "hardware"],
        aspects="both", density="medium", energy="low", media_role="none", min_hold_s=2.8,
        moves=["多节点流光串联SOP流水线"], sfx="digital_telemetry",
    ),
    "metrics": _card(
        ["M.DATA", "M.LIST"],
        ["NEED.QUANTITY"],
        ["finance", "data", "hardware", "efficiency"],
        aspects="both", density="medium", energy="low", media_role="none", min_hold_s=2.6,
        moves=["三联核心量化KPI仪表速览"], sfx="glass_ting",
    ),

    # --- F. 画报排版、高定电影叙事与金句卡片（8 套） ---
    "editorial_stat_sheet": _card(
        ["M.DATA", "M.DEFINE", "M.EXAMPLE"],
        ["NEED.QUANTITY", "NEED.EVIDENCE"],
        ["finance", "education", "general", "life"],
        aspects="both", density="high", energy="low", media_role="optional", min_hold_s=3.2,
        moves=["白金研报大数算账配实证明细"], sfx="paper_rustle",
    ),
    "cinema_stage_chart": _card(
        ["M.DATA", "M.COMPARE"],
        ["NEED.QUANTITY", "NEED.CONTRAST"],
        ["finance", "data", "education", "general"],
        aspects="both", density="medium", energy="low", media_role="optional", min_hold_s=3.0,
        moves=["数据柱增长与倍增弧线对比"], sfx="highlight_chime",
    ),
    "atelier_title_plate": _card(
        ["M.CHAPTER", "M.PUNCHLINE", "M.TURN", "M.TITLE"],
        ["NEED.EMPHASIS"],
        ["education", "city", "finance", "general"],
        aspects="both", density="low", energy="low", media_role="none", min_hold_s=2.4,
        moves=["微雕饰线电影扉页与三要素收拢"], sfx="bumper_hit",
    ),
    "magazine_editorial_split": _card(
        ["M.INTRO_OTHER", "M.TIMEPLACE", "M.EXAMPLE", "M.CLAIM"],
        ["NEED.IDENTITY", "NEED.EVIDENCE"],
        ["city", "education", "life", "finance"],
        aspects="both", density="medium", energy="low", media_role="optional", min_hold_s=2.8,
        moves=["杂志刊头分屏人物城市故事页"], sfx="paper_rustle",
    ),
    "split_showcase": _card(
        ["M.LIST", "M.STEP", "M.DEFINE"],
        ["NEED.STRUCTURE"],
        ["finance", "efficiency", "education", "coding"],
        aspects="both", density="high", energy="low", media_role="none", min_hold_s=3.0,
        moves=["多标签风控规则分项陈列柜"], sfx="pen_click",
    ),
    "bullets": _card(
        ["M.LIST", "M.STEP", "M.ENDING", "M.CALL"],
        ["NEED.STRUCTURE"],
        ["general", "education", "life", "efficiency", "finance"],
        aspects="both", density="medium", energy="low", media_role="none", min_hold_s=2.8,
        moves=["序号高亮逐行生长总结清单"], sfx="micro_pop_soft",
    ),
    "quote": _card(
        ["M.QUOTE", "M.PUNCHLINE", "M.ENDING"],
        ["NEED.EVIDENCE", "NEED.EMPHASIS"],
        ["education", "general", "finance", "life"],
        aspects="both", density="low", energy="low", media_role="none", min_hold_s=2.4,
        moves=["高对比原话引用与金句沉淀卡"], sfx="warm_swell",
    ),
    "title_card": _card(
        ["M.DEFINE", "M.TITLE", "M.CHAPTER"],
        ["NEED.EMPHASIS"],
        ["general", "education", "life", "finance"],
        aspects="both", density="low", energy="low", media_role="none", min_hold_s=2.0,
        moves=["极简术语释义与主题聚焦标牌"], sfx="pop_card",
    ),

    # --- G. 真 3D WebGL PBR 与 GLSL Shader 旗舰引擎（6 套） ---
    "ar_spatial_orbit_3d": _card(
        ["M.HOOK", "M.EXAMPLE", "M.SPATIAL"],
        ["NEED.EVIDENCE"],
        ["ai", "hardware", "social", "city"],
        aspects="16:9", density="medium", energy="mid", media_role="embedded", min_hold_s=3.0,
        moves=["真人深度夹层3D环绕相片云"], sfx="magic_shimmer",
    ),
    "vision_curved_terminal_3d": _card(
        ["M.DEMO", "M.MECHANISM", "M.EXAMPLE"],
        ["NEED.EVIDENCE", "NEED.STRUCTURE"],
        ["coding", "ai", "hardware"],
        aspects="16:9", density="medium", energy="low", media_role="optional", min_hold_s=3.0,
        moves=["空间曲面磨砂玻璃3D终端看板"], sfx="keyboard_burst",
    ),
    "shader_tyndall_reveal": _card(
        ["M.HOOK", "M.TITLE", "M.COMPARE"],
        ["NEED.EMPHASIS"],
        ["hardware", "ai", "city", "education"],
        aspects="both", density="low", energy="mid", media_role="optional", min_hold_s=2.6,
        moves=["丁达尔光束旋焦显影揭晓"], sfx="magic_shimmer",
    ),
    "bento_glass_stack_3d": _card(
        ["M.MECHANISM", "M.LIST", "M.DATA"],
        ["NEED.STRUCTURE", "NEED.QUANTITY"],
        ["ai", "hardware", "coding", "data"],
        aspects="both", density="high", energy="low", media_role="none", min_hold_s=3.2,
        moves=["3D磨砂玻璃等轴测分层架构台"], sfx="laser_zap",
    ),
    "prism_metric_monolith_3d": _card(
        ["M.DATA", "M.HOOK"],
        ["NEED.QUANTITY"],
        ["finance", "hardware", "data", "ai"],
        aspects="both", density="low", energy="mid", media_role="none", min_hold_s=2.6,
        moves=["3D光学棱柱巨物数据里程碑"], sfx="riser_hit",
    ),
    "spatial_carousel_deck_3d": _card(
        ["M.EXAMPLE", "M.COMPARE", "M.LIST"],
        ["NEED.EVIDENCE", "NEED.CONTRAST"],
        ["social", "hardware", "ai", "city"],
        aspects="16:9", density="medium", energy="low", media_role="embedded", min_hold_s=3.2,
        moves=["空间景深曲面多案例卡片轮播"], sfx="page_flip",
    ),
}

# 领域关键词映射（让不同题材自然收敛到契合该领域的视觉表达）
_DOMAIN_RULES: list[tuple[str, tuple[str, ...]]] = [
    ("ai", ("ai", "大模型", "智能体", "agent", "gpt", "claude", "deepseek", "gemini", "提示词", "算法", "模型", "skill", "生图", "改图", "文生图", "重抽", "多模态", "谷歌", "google", "openai", "banana", "sora")),
    ("coding", ("代码", "编程", "程序员", "脚本", "python", "github", "开源", "部署", "终端", "命令行", "api", "sdk", "svg", "矢量", "接口", "调用", "json", "html", "css", "插件", "工程")),
    ("browser", ("浏览器", "网页", "网站", "chrome", "搜索", "抓取", "采集", "链接", "点击", "自动接管")),
    ("social", ("小红书", "抖音", "视频号", "b站", "公众号", "短视频", "博主", "粉丝", "点赞", "评论", "流量", "爆款", "完播")),
    ("finance", ("赚钱", "营收", "利润", "成本", "省钱", "价格", "定价", "调用价", "持平", "涨价", "不加价", "降价", "免费", "收费", "1k", "token", "融资", "金融", "投资", "商业", "买单", "消费", "客单", "销售额", "毛利", "roi", "套餐", "超市", "咖啡")),
    ("efficiency", ("效率", "办公", "上班", "加班", "流程", "表格", "文档", "人工", "手动", "自动化", "提速", "清单", "步骤", "抠图", "返工", "图层", "拆层", "透明底", "美工", "设计", "海报", "排版", "字体", "色值", "局部调")),
    ("data", ("数据", "统计", "报表", "增长", "翻倍", "提升", "下降", "百分比", "指标", "评测", "跑分", "排名", "榜单", "漏斗", "转化")),
    ("hardware", ("芯片", "显卡", "gpu", "算力", "服务器", "机器人", "硬件", "手机", "电脑", "汽车", "自动驾驶", "无人机", "3d", "渲染")),
    ("city", ("城市", "北京", "上海", "深圳", "杭州", "纽约", "硅谷", "全球", "世界", "时代", "历史", "年代", "国家", "地图", "街头")),
    ("education", ("实验", "论文", "科研", "研究", "心理", "认知", "大脑", "效应", "原理", "历史", "古代", "大学", "mit", "教授", "定律", "书", "报告", "政策")),
    ("life", ("生活", "饮食", "咖啡", "睡眠", "健康", "情绪", "焦虑", "逛街", "购物", "习惯", "日常")),
]

_CLUSTER_TO_DOMAIN: dict[str, str] = {
    "ai_agent_llm": "ai",
    "coding_software": "coding",
    "browser_web_search": "browser",
    "social_short_video": "social",
    "business_money_finance": "finance",
    "office_work_efficiency": "efficiency",
    "data_analytics": "data",
    "hardware_chip_robot": "hardware",
    "city_travel_world": "city",
    "education_research": "education",
    "health_fitness_life": "life",
}


def infer_sentence_intent(
    text: str,
    *,
    slot_idx: int = 0,
    total_slots: int = 1,
    cluster: str | None = None,
    global_text: str | None = None,
) -> dict[str, Any]:
    """将一句口播文本解析为剪辑语义（M.*）、画面需求（NEED.*）、领域标签与能量意图。"""
    t = (text or "").strip()
    low = t.lower()
    semantics: list[str] = []
    needs: list[str] = []

    # 仅在全片第一句（且非单句独立试查）或有明显钩子词时附 M.HOOK
    if slot_idx == 0 and total_slots > 1:
        semantics.append("M.HOOK")
    elif re.search(r"(为什么|惊人|揭秘|千万别|真相|必看|震撼|天塌了|刚刚|刚发布|重磅|炸裂|王炸|彻底变了|别再用)", t):
        semantics.append("M.HOOK")
    if total_slots >= 3 and slot_idx == total_slots - 1:
        semantics.append("M.ENDING")

    if re.search(r"(\d+(?:\.\d+)?\s*[%倍万亿秒小时天元块毛折]|(?<!\d)\d+[kKmM](?![a-zA-Z])|(?<!\d)\d{2,}(?!\s*年|\s*世纪)|飙到|大涨|翻倍|占比|单价|调用价|持平|涨价|降价|免费|成本|收益)", t):
        semantics.append("M.DATA")
        needs.append("NEED.QUANTITY")
    if re.search(r"(对比|相比|vs|VS|还是|不如|差距|以前|现在|传统|前后|优劣|权衡|天平|只差|更划算|而\s*不是|不是.{1,8}是|告别|不用再|不用手动|省掉)", t):
        semantics.append("M.COMPARE")
        needs.append("NEED.CONTRAST")
    if re.search(r"(但是|然而|其实|恰恰相反|误区|错觉|以为|错了|别再|陷阱|套路|真相|反常识|[，,。；;]\s*但)", t):
        semantics.append("M.TURN")
        needs.append("NEED.CONTRAST")
    if re.search(r"(第一步|第二步|第三步|步骤|流程|流水线|首先|接着|然后|最后|闭环|SOP|管线)", t, re.I):
        semantics.append("M.STEP")
        needs.append("NEED.STRUCTURE")
    if re.search(r"(三招|三点|几个|清单|要点|盘点|分别|也支持|还支持|同时支持|而且|看单价|列清单|第一[,，、]|第二[,，、]|第三[,，、])", t):
        semantics.append("M.LIST")
        needs.append("NEED.STRUCTURE")
    if re.search(r"(原理|机制|架构|分层|底层|系统|怎么运作|为什么会|因为|导致|因果|生态|网络|图层|拆层|拆分|分开|补全|透明底|透明通道|免抠|无损|分离)", t):
        semantics.append("M.MECHANISM")
        needs.append("NEED.STRUCTURE")
    if re.search(r"(什么叫|叫做|所谓|效应|定律|概念|定义|指的是|本质是)", t):
        semantics.append("M.DEFINE")
        needs.append("NEED.EMPHASIS")
    if re.search(r"(实验|证明|发现|论文|报告|原话|公告|官方更新|数据显示|研究|引述|来源|据)", t):
        semantics.append("M.QUOTE")
        needs.append("NEED.EVIDENCE")
    if re.search(r"(比如|例如|案例|举个例子|你看|像.+一样|实拍|实测|发布了|新模型|上线了|正式推出)", t):
        semantics.append("M.EXAMPLE")
        needs.append("NEED.EVIDENCE")
    if re.search(r"(操作|演示|打开|输入|点击|终端|命令行|界面|录屏|软件|工具|运行|安装|改图|改字|抠图|局部调|色值|字体|导出|可改|可编辑|svg)", t, re.I):
        semantics.append("M.DEMO")
        needs.append("NEED.EVIDENCE")
    if re.search(r"(\d{4}\s*年|世纪|年代|历史|演进|路线|里程碑|起源|当时|古|北京|上海|美国|欧洲|日本|全球|地图)", t):
        semantics.append("M.TIMEPLACE")
        needs.append("NEED.STRUCTURE")
    if re.search(r"([?？]|为什么|怎么|难道|有没有|换成你|你会|你觉得|哪种)", t):
        semantics.append("M.QUESTION")
        needs.append("NEED.EMPHASIS")
    if re.search(r"(吐槽|搞笑|离谱|扎心|笑死|坑爹|冤大头|智商税)", t):
        semantics.append("M.JOKE")
        needs.append("NEED.EMPHASIS")
    if re.search(r"(记住|收藏|关注|点赞|评论|下次|立省|试试|赶紧)", t):
        semantics.append("M.CALL")
        needs.append("NEED.EMPHASIS")
    if re.search(r"(一句话|核心就是|本质上|归根结底|悄悄|决定|答案|定论|还得靠|说到底|终究|关键在于|核心在于|省掉的主要)", t):
        semantics.append("M.PUNCHLINE")
        needs.append("NEED.EMPHASIS")
    if re.search(r"(选哪|二选一|三选一|排除|筛选|挑)", t):
        semantics.append("M.CHOICE")
        needs.append("NEED.CONTRAST")
    if re.search(r"(创始人|教授|大师|作者|科学家|学者|他叫|名叫)", t):
        semantics.append("M.INTRO_OTHER")
        needs.append("NEED.IDENTITY")

    if not semantics:
        semantics.append("M.CLAIM")
    if not needs:
        needs.append("NEED.EMPHASIS" if len(t) <= 14 else "NEED.NONE")

    # 领域识别（本句优先，全稿兜底）
    domains: list[str] = []
    for dom, kws in _DOMAIN_RULES:
        if any(kw in low for kw in kws):
            domains.append(dom)
    if cluster and cluster in _CLUSTER_TO_DOMAIN:
        mapped = _CLUSTER_TO_DOMAIN[cluster]
        if mapped not in domains:
            domains.append(mapped)
    if not domains and global_text:
        glow = global_text.lower()
        scored_dom = [
            (sum(glow.count(kw) for kw in kws), dom)
            for dom, kws in _DOMAIN_RULES
        ]
        scored_dom.sort(key=lambda x: -x[0])
        for cnt, dom in scored_dom[:2]:
            if cnt > 0:
                domains.append(dom)
    if not domains:
        domains.append("general")

    # 能量意图：默认遵循头部作者 80–90% 低能量克制基线
    if any(w in t for w in ("警告", "封号", "崩溃", "暴跌", "飙到", "碾压", "彻底")):
        energy_pref = "high"
    elif any(s in semantics for s in ("M.HOOK", "M.TURN", "M.COMPARE", "M.JOKE")):
        energy_pref = "mid"
    else:
        energy_pref = "low"

    return {
        "semantics": list(dict.fromkeys(semantics)),
        "needs": list(dict.fromkeys(needs)),
        "domains": list(dict.fromkeys(domains)),
        "energy_pref": energy_pref,
    }


def load_primitive_usage_history(
    *,
    ledger_path: str | Path | None = None,
    window_projects: int = 6,
    exclude_project: str | None = None,
) -> dict[str, float]:
    """读取最近 N 个项目的跨片动效使用频次（越近的项目权重越高，用于防止连发撞脸）。"""
    path = Path(ledger_path) if ledger_path else DEFAULT_USAGE_LEDGER_PATH
    if not path.is_file():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    entries = raw.get("projects") if isinstance(raw, dict) else []
    if not isinstance(entries, list):
        return {}

    filtered = [
        e for e in entries
        if isinstance(e, dict) and (not exclude_project or str(e.get("project")) != str(exclude_project))
    ]
    recent = filtered[-max(1, int(window_projects)) :]
    weights: dict[str, float] = {}
    total = len(recent)
    for rank, item in enumerate(recent):
        # 最近一条权重 1.0，再往前线性衰减至 0.45
        recency = 0.45 + 0.55 * ((rank + 1) / max(1, total))
        tpls = item.get("templates") or []
        for tpl in set(str(x) for x in tpls if x):
            weights[tpl] = round(weights.get(tpl, 0.0) + recency, 3)
    return weights


def get_recent_primitive_usage(
    *,
    recent_n: int = DEFAULT_PRIMITIVE_COOLDOWN_PROJECTS,
    ledger_path: str | Path | None = None,
    exclude_project: str | None = None,
    include_containers: bool = False,
) -> dict[str, Any]:
    """返回最近 N 个非当前项目使用过的内置动效原语明细（供跨片防撞脸门禁复用）。"""
    empty: dict[str, Any] = {"projects": [], "by_template": {}}
    if recent_n <= 0:
        return empty
    path = Path(ledger_path) if ledger_path else DEFAULT_USAGE_LEDGER_PATH
    if not path.is_file():
        return empty
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return empty
    entries = raw.get("projects") if isinstance(raw, dict) else []
    if not isinstance(entries, list):
        return empty
    filtered = [
        e for e in entries
        if isinstance(e, dict) and (not exclude_project or str(e.get("project")) != str(exclude_project))
    ]
    recent = list(reversed(filtered[-int(recent_n) :]))
    proj_records: list[dict[str, Any]] = []
    by_tpl: dict[str, list[str]] = {}
    for item in recent:
        pname = str(item.get("project") or "").strip() or "unknown"
        tpl_set = {
            str(x).strip()
            for x in (item.get("templates") or [])
            if str(x).strip() in PRIMITIVE_CAPABILITIES
            and (include_containers or str(x).strip() not in CONTAINER_TEMPLATES)
        }
        if not tpl_set:
            continue
        proj_records.append({"project": pname, "templates": tpl_set})
        for tpl in sorted(tpl_set):
            by_tpl.setdefault(tpl, []).append(pname)
    return {"projects": proj_records, "by_template": by_tpl}


def record_project_primitives(
    project_name: str,
    templates: list[str],
    *,
    ledger_path: str | Path | None = None,
    aesthetic: str = "",
    editing_style: str = "",
    aspect: str = "16:9",
    max_entries: int = 30,
) -> Path:
    """将本项目选用的动效组件登记到跨片防撞脸账本（同项目名幂等更新）。"""
    path = Path(ledger_path) if ledger_path else DEFAULT_USAGE_LEDGER_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    data: dict[str, Any] = {"version": 1, "projects": []}
    if path.is_file():
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict) and isinstance(loaded.get("projects"), list):
                data = loaded
        except Exception:
            pass

    clean_tpls = [str(t) for t in templates if str(t).strip()]
    entries = [e for e in data["projects"] if isinstance(e, dict) and str(e.get("project")) != str(project_name)]
    entries.append({
        "project": str(project_name),
        "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "aesthetic": str(aesthetic),
        "editing_style": str(editing_style),
        "aspect": str(aspect),
        "templates": sorted(set(clean_tpls)),
    })
    data["projects"] = entries[-max(1, int(max_entries)) :]
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def backfill_primitive_usage_ledger(
    projects_dir: str | Path | None = None,
    *,
    ledger_path: str | Path | None = None,
    max_entries: int = 30,
) -> dict[str, Any]:
    """扫描历史项目的 storyboard.json（按修改时间顺序），一次性回填跨片防撞脸动效账本。"""
    proj_root = Path(projects_dir) if projects_dir is not None else (ROOT_DIR / "projects")
    path = Path(ledger_path) if ledger_path else DEFAULT_USAGE_LEDGER_PATH
    if not proj_root.is_dir():
        return {"ledger_path": str(path), "scanned": 0, "recorded": 0, "projects": []}

    sb_files: list[tuple[float, Path]] = []
    for sb_fp in proj_root.glob("*/storyboard.json"):
        try:
            sb_files.append((sb_fp.stat().st_mtime, sb_fp))
        except Exception:
            continue
    sb_files.sort(key=lambda x: (x[0], x[1].parent.name))

    recorded_names: list[str] = []
    for _, sb_fp in sb_files:
        try:
            sb = json.loads(sb_fp.read_text(encoding="utf-8"))
        except Exception:
            continue
        scenes = sb.get("scenes") or []
        tpls = [
            str(s.get("template") or "").strip()
            for s in scenes
            if isinstance(s, dict)
            and str(s.get("template") or "").strip()
            and str(s.get("template") or "").strip() != "framed_media_callout"
        ]
        if not tpls:
            continue
        meta = sb.get("meta") or {}
        record_project_primitives(
            sb_fp.parent.name,
            tpls,
            ledger_path=path,
            aesthetic=str(meta.get("style_id") or meta.get("aesthetic") or ""),
            editing_style=str(meta.get("editing_style") or ""),
            aspect=str(meta.get("aspect") or "16:9"),
            max_entries=max_entries,
        )
        recorded_names.append(sb_fp.parent.name)

    return {
        "ledger_path": str(path),
        "scanned": len(sb_files),
        "recorded": len(recorded_names),
        "projects": recorded_names,
    }


def _tie_jitter(seed_key: str, tpl_id: str) -> float:
    digest = hashlib.sha256(f"{seed_key}|{tpl_id}".encode("utf-8")).digest()
    val = int.from_bytes(digest[:2], "big") / 65535.0
    return (val - 0.5) * 4.0  # ±2.0 轻扰动，仅打破同分平局


def rank_primitives_for_slot(
    text: str,
    *,
    slot_idx: int = 0,
    total_slots: int = 1,
    duration: float = 4.0,
    aspect: str = "16:9",
    cluster: str | None = None,
    global_text: str | None = None,
    has_media: bool = False,
    allow_sandwich: bool = False,
    prev_tpl: str = "",
    used_in_video: dict[str, int] | None = None,
    high_energy_used: int = 0,
    cross_project_usage: dict[str, float] | None = None,
    seed_key: str = "default",
    top_k: int = 3,
    allowed_ids: set[str] | None = None,
    catalog_titles: dict[str, str] | None = None,
    motion_boost: str = "standard",
) -> dict[str, Any]:
    """在全部 64 套动效里平等打分选角，返回语义意图 + Top-K 排序候选与人话理由。"""
    intent = infer_sentence_intent(
        text,
        slot_idx=slot_idx,
        total_slots=total_slots,
        cluster=cluster,
        global_text=global_text,
    )
    sem_set = set(intent["semantics"])
    need_set = set(intent["needs"])
    dom_set = set(intent["domains"])
    energy_pref = intent["energy_pref"]
    used_map = used_in_video or {}
    hist_map = cross_project_usage or {}
    is_portrait = str(aspect).strip() == "9:16"
    max_per_tpl = max(1, int(total_slots * 0.30)) if total_slots >= 4 else max(1, total_slots - 1)
    boost = str(motion_boost or "standard").strip().lower()
    if boost == "high":
        high_energy_cap = max(3, int(round(total_slots * 0.42)))
    elif boost == "engaging":
        high_energy_cap = max(2, int(round(total_slots * 0.30)))
    else:
        high_energy_cap = max(1, int(round(total_slots * 0.16)))

    # 若外部未传标题映射，惰性读取 STAGE_EFFECT_CATALOG
    titles = catalog_titles
    if titles is None:
        from .matcher import STAGE_EFFECT_CATALOG

        titles = {item["id"]: item["title"] for item in STAGE_EFFECT_CATALOG}

    scored: list[dict[str, Any]] = []
    for pid, card in PRIMITIVE_CAPABILITIES.items():
        if allowed_ids is not None and pid not in allowed_ids:
            continue
        if card["media_role"] == "sandwich" and not allow_sandwich:
            continue
        if pid == prev_tpl:
            continue

        score = 0.0
        reasons: list[str] = []

        # 1. 语义与画面需求贴合度（核心权重，最高 ~46 分）
        sem_hits = [s for s in card["semantics"] if s in sem_set]
        if sem_hits:
            score += min(30.0, 18.0 + (len(sem_hits) - 1) * 8.0)
            reasons.append(f"贴合句意({','.join(sem_hits[:2])})")
        need_hits = [n for n in card["needs"] if n in need_set]
        if need_hits:
            score += min(16.0, 11.0 + (len(need_hits) - 1) * 5.0)
            reasons.append(f"满足画面需求({need_hits[0]})")

        # 2. 题材领域亲和度（让金融、AI工具、历史科普自然选出不同组件，最高 +18 分）
        specific_dom_hits = [d for d in card["domains"] if d in dom_set and d != "general"]
        if specific_dom_hits:
            score += min(18.0, 12.0 + (len(specific_dom_hits) - 1) * 4.0)
            reasons.append(f"契合题材({','.join(specific_dom_hits[:2])})")
        elif "general" in card["domains"]:
            score += 4.0

        # 3. 实拍素材协同
        if has_media:
            if card["media_role"] in ("embedded", "optional"):
                score += 10.0
                reasons.append("适配实拍素材")
            elif card["media_role"] == "sandwich":
                score += 12.0
        else:
            if card["media_role"] == "embedded":
                score -= 10.0

        # 4. 画幅适配度（竖屏优先选竖屏友好组件，不封杀但明显降权）
        if is_portrait:
            if card["aspects"] in ("both", "9:16"):
                score += 10.0
            else:
                score -= 22.0
        else:
            if card["aspects"] in ("both", "16:9"):
                score += 4.0

        # 5. 时长与能量配额（默认守住 80–90% 低能量基线；开启 motion_boost='engaging'/'high' 时在三层混合制前提下鼓励多加吸睛动效）
        if duration < card["min_hold_s"] - 0.3:
            score -= 10.0
        if boost in ("engaging", "high"):
            if card["energy"] == "mid":
                score += 7.5 if boost == "engaging" else 9.0
                reasons.append("增强动效吸睛")
            elif card["energy"] == "high":
                if high_energy_used < high_energy_cap:
                    score += 6.0 if boost == "engaging" else 10.0
                    reasons.append("高能抓注意力")
                else:
                    score -= 16.0
            elif card["energy"] == energy_pref:
                score += 4.0
        else:
            if card["energy"] == energy_pref:
                score += 6.0
            elif card["energy"] == "high":
                if high_energy_used >= high_energy_cap:
                    score -= 22.0
                elif energy_pref == "low":
                    score -= 12.0

        # 6. 新鲜度：片内复用与跨片撞脸扣分 + 未用高定原语新鲜度加分
        in_vid_cnt = int(used_map.get(pid, 0))
        if in_vid_cnt >= max_per_tpl:
            score -= 45.0
        elif in_vid_cnt > 0:
            score -= 24.0 * in_vid_cnt

        hist_w = float(hist_map.get(pid, 0.0))
        if hist_w > 0:
            score -= min(34.0, hist_w * 15.0)
        elif hist_map and in_vid_cnt == 0:
            # 有跨片历史账本时，给近期未用过的冷门/高定原语清晰新鲜度加分，防止老面孔霸榜
            score += 5.5
            reasons.append("跨片新鲜优先")

        # 7. 极轻确定性扰动打破同分平局（不同项目种子自然分化）
        score += _tie_jitter(f"{seed_key}:{slot_idx}", pid)

        scored.append({
            "id": pid,
            "title": titles.get(pid, pid),
            "score": round(score, 2),
            "why": "；".join(reasons) if reasons else "通用视觉承接",
            "moves": card["moves"],
            "energy": card["energy"],
            "aspects": card["aspects"],
            "min_hold_s": card["min_hold_s"],
            "sfx": card["sfx"],
        })

    scored.sort(key=lambda x: (-x["score"], x["id"]))
    chosen = scored[: max(1, int(top_k))]
    return {
        "intent": intent,
        "selected": chosen[0] if chosen else None,
        "alternatives": chosen[1:],
        "candidates": chosen,
    }


def format_primitive_recommendations(
    text: str,
    *,
    aspect: str = "16:9",
    project_name: str = "preview",
    top_k: int = 5,
    ledger_path: str | Path | None = None,
    motion_boost: str = "standard",
    seed_key: str | None = None,
    exclude_ids: set[str] | list[str] | tuple[str, ...] | None = None,
    slot_idx: int = 0,
    total_slots: int = 1,
) -> str:
    """输出紧凑可读的动效选角推荐（首选 + 备选 + 入选理由），支持项目种子与已选排除。"""
    hist = load_primitive_usage_history(ledger_path=ledger_path, exclude_project=project_name)
    excl = {str(x).strip() for x in (exclude_ids or []) if str(x).strip()}
    allowed = (set(PRIMITIVE_CAPABILITIES.keys()) - excl) if excl else None
    eff_seed = seed_key if seed_key else f"{project_name}:{text.strip()[:32]}"
    res = rank_primitives_for_slot(
        text,
        slot_idx=slot_idx,
        total_slots=total_slots,
        aspect=aspect,
        allowed_ids=allowed,
        cross_project_usage=hist,
        seed_key=eff_seed,
        top_k=top_k,
        motion_boost=motion_boost,
    )
    intent = res["intent"]
    boost_tag = f" | 动效档位:{motion_boost}" if motion_boost != "standard" else ""
    lines = [
        f"=== {len(PRIMITIVE_CAPABILITIES)} 套平等选角推荐（画幅 {aspect}{boost_tag} | 项目:{project_name}）===",
        f"  句意判定: 语义={','.join(intent['semantics'])} | 画面需求={','.join(intent['needs'])} | 题材={','.join(intent['domains'])} | 能量={intent['energy_pref']}",
    ]
    for rank, item in enumerate(res["candidates"], start=1):
        tag = "首选" if rank == 1 else f"备选{rank - 1}"
        moves = " / ".join(item["moves"][:2])
        lines.append(
            f"  [{tag}] {item['id']}（{item['title']}）| 分数 {item['score']:.1f} | {item['aspects']} | 能量:{item['energy']}"
            f"\n         理由: {item['why']}" + (f" | 招式: {moves}" if moves else "")
        )
    return "\n".join(lines)


def recommend_primitives_for_script(
    sentences: list[str],
    *,
    aspect: str = "16:9",
    project_name: str = "preview",
    ledger_path: str | Path | None = None,
    motion_boost: str = "standard",
    seed_key: str | None = None,
    exclude_ids: set[str] | list[str] | tuple[str, ...] | None = None,
    top_k: int = 3,
) -> list[dict[str, Any]]:
    """对整稿多句文案串联选角，自动累计片内已用次数与上一镜模板，避免连续撞脸。"""
    clean_lines = [str(s).strip() for s in sentences if str(s).strip()]
    if not clean_lines:
        return []
    hist = load_primitive_usage_history(ledger_path=ledger_path, exclude_project=project_name)
    global_text = " ".join(clean_lines)
    excl = {str(x).strip() for x in (exclude_ids or []) if str(x).strip()}
    allowed = (set(PRIMITIVE_CAPABILITIES.keys()) - excl) if excl else None
    used_in_video: dict[str, int] = {}
    prev_tpl: str | None = None
    high_energy_used = 0
    eff_seed = seed_key or project_name
    results: list[dict[str, Any]] = []
    for idx, line in enumerate(clean_lines):
        res = rank_primitives_for_slot(
            line,
            slot_idx=idx,
            total_slots=len(clean_lines),
            aspect=aspect,
            allowed_ids=allowed,
            used_in_video=used_in_video,
            prev_tpl=prev_tpl,
            cross_project_usage=hist,
            high_energy_used=high_energy_used,
            seed_key=eff_seed,
            top_k=top_k,
            global_text=global_text,
            motion_boost=motion_boost,
        )
        sel = res.get("selected")
        if sel:
            pid = str(sel["id"])
            used_in_video[pid] = used_in_video.get(pid, 0) + 1
            prev_tpl = pid
            if sel.get("energy") == "high":
                high_energy_used += 1
        results.append({"index": idx + 1, "text": line, **res})
    return results


def format_script_recommendations(
    sentences: list[str],
    *,
    aspect: str = "16:9",
    project_name: str = "preview",
    ledger_path: str | Path | None = None,
    motion_boost: str = "standard",
    seed_key: str | None = None,
    exclude_ids: set[str] | list[str] | tuple[str, ...] | None = None,
    top_k: int = 3,
) -> str:
    """将整稿逐句去重选角结果格式化为紧凑清单。"""
    items = recommend_primitives_for_script(
        sentences,
        aspect=aspect,
        project_name=project_name,
        ledger_path=ledger_path,
        motion_boost=motion_boost,
        seed_key=seed_key,
        exclude_ids=exclude_ids,
        top_k=top_k,
    )
    if not items:
        return "=== 整稿选角推荐：未检测到有效文案句 ==="
    out = [f"=== 整稿平等去重选角（共 {len(items)} 句 | 画幅 {aspect} | 项目:{project_name} | 档位:{motion_boost}）==="]
    for it in items:
        sel = it.get("selected") or {}
        alts = ", ".join(str(a["id"]) for a in (it.get("alternatives") or [])[:2])
        sem = ",".join(it["intent"]["semantics"][:2])
        out.append(
            f"  [{it['index']:02d}] {it['text'][:28]}\n"
            f"       首选: {sel.get('id', '-')}（{sel.get('title', '')}）| 句意:{sem} | 理由:{sel.get('why', '')}"
            + (f"\n       备选: {alts}" if alts else "")
        )
    return "\n".join(out)
