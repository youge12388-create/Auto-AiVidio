"""按口播视频内容语义自动拆解、自有素材优先匹配与全量可组合动效原语/音效智能适配模块。"""

from __future__ import annotations

import concurrent.futures
import hashlib
import json
import re
import shutil
from pathlib import Path
from typing import Any

from .audio import get_custom_audio_summary
from .media import IMAGE_EXTS, VIDEO_EXTS
from .receipts import capture_topic_receipt
from .sfx import get_sfx_sources_status, resolve_motion_cue_query
from .stock import (
    available_providers,
    fetch_stock_assets,
    list_local_library_assets,
    seed_local_library_from_workspace,
)

# 开箱即用动态舞台特效原语全景目录（含语义分类与适用场景；按品类与配方加权，不锁死单一母版）
STAGE_EFFECT_CATALOG: list[dict[str, Any]] = [
    # --- 0. 5 轴可组合核心语法原语（7 套 · 全令牌驱动，亮暗双极性自适应） ---
    {"id": "kinetic_stamp_pop", "category": "grammar", "title": "语素分组盖章弹簧动效字与数字滚动", "fit": ["hook", "emphasis", "statement", "number"]},
    {"id": "card_stack_3d", "category": "grammar", "title": "3D 轴测磨砂玻璃叠层与浮动图例", "fit": ["architecture", "layers", "workflow", "stack"]},
    {"id": "card_flip_reveal", "category": "grammar", "title": "真 3D 双面翻牌揭示（文字→画面与角标）", "fit": ["myth", "reversal", "compare", "reveal"]},
    {"id": "framed_media_callout", "category": "grammar", "title": "自适应画框媒体伴讲与内外多级排版", "fit": ["evidence", "media", "showcase", "demo"]},
    {"id": "parallax_wall_hero", "category": "grammar", "title": "斜向视差卡片墙钩子与倾斜 KPI 看板", "fit": ["hook", "gallery", "multi_media", "growth"]},
    {"id": "timeline_graph_flow", "category": "grammar", "title": "时间轴/刻度图谱/节点树/流向弧与路径对比", "fit": ["history", "framework", "workflow", "roadmap"]},
    {"id": "asymmetric_focus_morph", "category": "grammar", "title": "双卡/三卡不对称焦点宽幅形变对比", "fit": ["compare", "tradeoff", "options", "ranking"]},
    # --- S. 极简 SaaS 组件（6 套 · 与其他品类平等竞争） ---
    {"id": "saas_hero_metric", "category": "saas_premium", "title": "白紫 SaaS 极致留白巨物数字宣言页", "fit": ["hook", "number", "brand", "statement"]},
    {"id": "saas_compare_flow", "category": "saas_premium", "title": "白紫 SaaS 左右范式演进对比流转卡", "fit": ["compare", "before_after", "upgrade", "myth"]},
    {"id": "saas_receipt_verdict", "category": "saas_premium", "title": "白紫 SaaS 实测清单一览小票与巨字定论", "fit": ["summary", "verdict", "list", "roi"]},
    {"id": "saas_sidebar_showcase", "category": "saas_premium", "title": "暗场侧边高对比互动目录与实拍双卡展陈", "fit": ["multi_entity", "showcase", "workflow", "cases"]},
    {"id": "saas_curve_flow", "category": "saas_premium", "title": "纯白贝塞尔曲线悬浮节点自动化工作流", "fit": ["workflow", "automation", "steps", "agent"]},
    {"id": "saas_window_stage", "category": "saas_premium", "title": "左文巨字 + 右侧高定 macOS 实时执行窗口", "fit": ["software", "agent", "web", "plugin"]},
    # --- A. 人物伴讲与开场/章节仪式（5 套） ---
    {"id": "person_callout", "category": "presenter", "title": "真人立卡大字呼出", "fit": ["hook", "cta", "question"]},
    {"id": "floating_wing_badges", "category": "presenter", "title": "真人伴讲侧翼毛玻璃胶囊群", "fit": ["talking", "points", "hook"]},
    {"id": "chapter_bumper", "category": "transition", "title": "全屏撞色章节扉页", "fit": ["chapter"]},
    {"id": "kinetic_hero", "category": "typography", "title": "暗场高冲击动态宣言海报", "fit": ["statement", "summary"]},
    {"id": "kinetic_typo_stomp", "category": "typography", "title": "节拍重音巨字弹簧砸屏", "fit": ["emphasis", "hook", "fast"]},
    # --- B. 3D 空间与粒子/光束/纸面物理（10 套） ---
    {"id": "orbit_3d_ring", "category": "spatial_3d", "title": "3D 环形轨道实景卡片旋转", "fit": ["multi_entity", "showcase"]},
    {"id": "scroll_converge", "category": "spatial_3d", "title": "多路信息流向心汇聚核心", "fit": ["converge", "summary"]},
    {"id": "stage_wall_3d", "category": "spatial_3d", "title": "3D 纵深多屏曲面展陈墙", "fit": ["gallery", "multi_entity"]},
    {"id": "particle_converge", "category": "spatial_3d", "title": "星云粒子聚合成巨型数字", "fit": ["number", "scale"]},
    {"id": "deck_shuffle_3d", "category": "spatial_3d", "title": "3D 扑克扇形展开与王牌翻转", "fit": ["options", "trump_card"]},
    {"id": "beam_hub_matrix", "category": "spatial_3d", "title": "中枢全息光束连接矩阵", "fit": ["architecture", "ecosystem"]},
    {"id": "paper_balance_scale", "category": "spatial_3d", "title": "纸面透视阻尼天平摇摆对比", "fit": ["compare", "tradeoff"]},
    {"id": "sticker_relay_handoff", "category": "spatial_3d", "title": "鲜色贴纸抛物线接力传递", "fit": ["workflow", "handoff"]},
    {"id": "masonry_media_collage", "category": "spatial_3d", "title": "多素材瀑布流立体拼贴快切墙", "fit": ["multi_media", "evidence"]},
    {"id": "spotlight_x_ray", "category": "spatial_3d", "title": "暗场聚光灯探照寻踪揭秘", "fit": ["reveal", "secret"]},
    # --- C. 拟真软件界面、终端、手机与文档实操（8 套） ---
    {"id": "browser_agent", "category": "ui_sim", "title": "外置浏览器光标自动接管看板", "fit": ["web", "agent", "software"]},
    {"id": "social_feed_sim", "category": "ui_sim", "title": "社媒图文帖与评论私信秒回模拟", "fit": ["social", "operation"]},
    {"id": "radar_to_sheet", "category": "ui_sim", "title": "雷达扫描采集并自动入库填表", "fit": ["data_collect", "spreadsheet"]},
    {"id": "console_hud_telemetry", "category": "ui_sim", "title": "深色科技仪器台示波遥测面板", "fit": ["tech", "monitoring", "hardware"]},
    {"id": "terminal_code_matrix", "category": "ui_sim", "title": "黑客终端实时敲代码与执行通过", "fit": ["code", "cli", "automation"]},
    {"id": "highlighter_doc_extract", "category": "ui_sim", "title": "拟真报告荧光笔横扫划重点提取", "fit": ["document", "policy", "paper"]},
    {"id": "phone_mockup_reels", "category": "ui_sim", "title": "立体微倾手机壳短视频交互框", "fit": ["mobile", "app", "video"]},
    {"id": "danmaku_barrage_storm", "category": "ui_sim", "title": "高密度痛点弹幕风暴与破屏反转", "fit": ["pain_points", "crowd", "myth"]},
    # --- D. 破立反转、警示盖章与前后对比（6 套） ---
    {"id": "myth_buster", "category": "contrast", "title": "破立三段式红线划除与霓虹定论", "fit": ["myth", "reversal"]},
    {"id": "speed_race", "category": "contrast", "title": "人工慢速与 AI 极速双轨进度碾压", "fit": ["efficiency", "speed", "compare"]},
    {"id": "before_after_wipe", "category": "contrast", "title": "前后状态发光分割线动态横扫", "fit": ["before_after", "compare"]},
    {"id": "glitch_cyber_alert", "category": "contrast", "title": "赛博色差故障抖动红灯风险警报", "fit": ["warning", "risk", "pain_points"]},
    {"id": "stamp_verdict_seal", "category": "contrast", "title": "重磅结论巨型印章砸屏盖章定性", "fit": ["verdict", "conclusion"]},
    {"id": "compare", "category": "contrast", "title": "旧模式与新模式双栏对决卡", "fit": ["compare"]},
    # --- E. 数据推演、图表增长与结构模型（8 套） ---
    {"id": "counter_equation", "category": "data_viz", "title": "巨型数字滚动跳字与公式拆解", "fit": ["number", "roi"]},
    {"id": "funnel_conversion", "category": "data_viz", "title": "多层流光转化漏斗与留存跳字", "fit": ["funnel", "business", "conversion"]},
    {"id": "radar_pentagon_chart", "category": "data_viz", "title": "五维能力雷达多边形弹性撑开", "fit": ["capability", "evaluation"]},
    {"id": "bar_race_leaderboard", "category": "data_viz", "title": "动态条形图变速超车排位榜", "fit": ["ranking", "growth", "number"]},
    {"id": "timeline_evolution", "category": "data_viz", "title": "流光轨道时间轴里程碑演进", "fit": ["history", "steps", "roadmap"]},
    {"id": "mindmap_burst", "category": "data_viz", "title": "中心核脉冲放射思维导图生长", "fit": ["framework", "taxonomy"]},
    {"id": "pipeline", "category": "data_viz", "title": "多节点流光串联自动化流水线", "fit": ["workflow", "steps"]},
    {"id": "metrics", "category": "data_viz", "title": "三联核心量化指标仪表矩阵", "fit": ["metrics", "number"]},
    # --- F. 画报排版、高定电影叙事与金句卡片（8 套） ---
    {"id": "editorial_stat_sheet", "category": "editorial", "title": "白金研报巨物数字算账与弥散实证卡", "fit": ["number", "roi", "evidence"]},
    {"id": "cinema_stage_chart", "category": "editorial", "title": "实拍透底烟熏磨砂黑金数据柱与倍增弧线", "fit": ["number", "compare", "growth"]},
    {"id": "atelier_title_plate", "category": "editorial", "title": "曜石微雕饰线电影扉页与破立金句镜", "fit": ["chapter", "reversal", "statement"]},
    {"id": "magazine_editorial_split", "category": "editorial", "title": "杂志画报刊头分屏与视窗裁切", "fit": ["story", "editorial", "entity"]},
    {"id": "split_showcase", "category": "editorial", "title": "多标签规则风控切换陈列柜", "fit": ["rules", "list"]},
    {"id": "bullets", "category": "editorial", "title": "序号高亮逐行生长清单卡", "fit": ["list", "steps"]},
    {"id": "quote", "category": "editorial", "title": "高对比核心金句沉淀卡", "fit": ["quote", "summary"]},
    {"id": "title_card", "category": "editorial", "title": "极简主题聚焦标牌", "fit": ["title"]},
    # --- G. 真 3D WebGL PBR 与 GLSL Shader 旗舰引擎（6 套） ---
    {"id": "ar_spatial_orbit_3d", "category": "webgl_3d", "title": "真人深度夹层 3D 环绕相片云与 AR 胶囊", "fit": ["hook", "gallery", "skill", "multi_media"]},
    {"id": "vision_curved_terminal_3d", "category": "webgl_3d", "title": "VisionOS 空间曲面磨砂玻璃 3D 终端", "fit": ["code", "cli", "agent", "skill", "workflow"]},
    {"id": "shader_tyndall_reveal", "category": "webgl_3d", "title": "GLSL 丁达尔旋焦流光显影与原理预览画廊", "fit": ["render", "visual", "before_after", "colorize"]},
    {"id": "bento_glass_stack_3d", "category": "webgl_3d", "title": "3D 磨砂玻璃等轴测分层架构台", "fit": ["architecture", "workflow", "layers", "agent"]},
    {"id": "prism_metric_monolith_3d", "category": "webgl_3d", "title": "3D 光学棱柱巨物数据碑", "fit": ["number", "roi", "benchmark", "growth"]},
    {"id": "spatial_carousel_deck_3d", "category": "webgl_3d", "title": "VisionOS 空间景深曲面卡片流", "fit": ["multi_entity", "showcase", "compare", "cases"]},
]

# 36 类内置物理/科技/综艺节奏音效目录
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
    """汇总当前引擎全量视觉特效、音效、BGM 与多源素材池库存状态。"""
    local_vids = list_local_library_assets(kind="video")
    local_imgs = list_local_library_assets(kind="image")
    custom_audio = get_custom_audio_summary()
    sfx_sources = get_sfx_sources_status()
    from .themes import list_themes
    return {
        "stage_effects_count": len(STAGE_EFFECT_CATALOG),
        "stage_effects": STAGE_EFFECT_CATALOG,
        "themes_count": len(list_themes()),
        "themes": list_themes(),
        "sfx_count": len(SFX_CATALOG),
        "sfx_catalog": SFX_CATALOG,
        "custom_audio": custom_audio,
        "sfx_sources": sfx_sources,
        "bgm_styles": ["tech_groove", "business_pulse", "warm_story", "cinematic_epic", "clean_minimal"],
        "pacing_modes": {
            "rich": "丰沛快节奏（每 3.5-5s 切换素材/特效，高频语义点睛微音效 + 人声自动闪避）",
            "ultra": "极致拉满（每 2.2-3.5s 密集切换素材/浮层/3D动效，全节拍微音效响应 + 人声护航）",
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


def _pick_template_for_text(
    text: str,
    slot_idx: int,
    total_slots: int,
    matched_clusters: list[dict[str, Any]],
    used_recent: list[str],
    pacing: str,
) -> tuple[str, str]:
    """结合台词句式特征与领域簇，从全量舞台原语目录中智能挑选不重样的视觉原语与音效。"""
    t = text.strip()
    candidates: list[tuple[str, str]] = []

    if slot_idx == 0:
        if re.search(r"(照片|图片|案例|作品|skill|技能|拍了|一组|条视频|发了)", t, re.I):
            candidates.extend([("parallax_wall_hero", "magic_shimmer"), ("ar_spatial_orbit_3d", "magic_shimmer")])
        candidates.extend([("kinetic_stamp_pop", "bass_drop"), ("person_callout", "whip_pan")])
    elif slot_idx == total_slots - 1 and total_slots >= 4:
        candidates.extend([("kinetic_stamp_pop", "stamp_slam"), ("stamp_verdict_seal", "stamp_slam"), ("person_callout", "success_chord")])

    # 可组合语法原语与 3D 强视觉语义联想
    if re.search(r"(照片|相册|画廊|案例集|一组|拍了|加上这个\s*skill|环绕)", t, re.I):
        candidates.extend([("parallax_wall_hero", "magic_shimmer"), ("ar_spatial_orbit_3d", "magic_shimmer")])
    if re.search(r"(命令行|终端|提示词|输入|安装|运行|一键|skill|agent|claude|codex)", t, re.I):
        candidates.append(("vision_curved_terminal_3d", "keyboard_burst"))
    if re.search(r"(上色|调色|显影|光影|旋焦|丁达尔|原理|模糊|高清|画质|特效|shader)", t, re.I):
        candidates.append(("shader_tyndall_reveal", "riser_hit"))
    if re.search(r"(架构|分层|底层|工作流|模块|管线|引擎|三层)", t, re.I):
        candidates.extend([("card_stack_3d", "laser_zap"), ("bento_glass_stack_3d", "laser_zap")])
    if re.search(r"(对比|盘点|方案|矩阵|多维|卡组|挑选)", t, re.I):
        candidates.extend([("asymmetric_focus_morph", "page_flip"), ("spatial_carousel_deck_3d", "page_flip")])

    # 句式结构强信号优先
    if re.search(r"(不是|误区|以为|其实|恰恰相反|错了|别再|淘汰)", t):
        candidates.extend([
            ("card_flip_reveal", "page_flip"),
            ("myth_buster", "strike_slash"),
            ("danmaku_barrage_storm", "bubble_pop"),
            ("before_after_wipe", "whip_pan"),
        ])
    if re.search(r"(警告|风险|踩坑|封号|崩溃|报错|小心|红线|漏洞)", t):
        candidates.extend([
            ("glitch_cyber_alert", "glitch_spark"),
            ("spotlight_x_ray", "scan_ping"),
            ("split_showcase", "error_buzz"),
        ])
    if re.search(r"(\d+\s*[%倍万亿秒小时天元块]|\d{2,})", t):
        candidates.extend([
            ("kinetic_stamp_pop", "riser_hit"),
            ("prism_metric_monolith_3d", "riser_hit"),
            ("counter_equation", "cash_chime"),
            ("particle_converge", "riser_hit"),
            ("bar_race_leaderboard", "tick_roll"),
            ("metrics", "glass_ting"),
        ])
    if re.search(r"(对比|相比|碾压|差距|以前|现在|传统|vs|VS|天平|权衡)", t):
        candidates.extend([
            ("asymmetric_focus_morph", "soft_thud"),
            ("card_flip_reveal", "page_flip"),
            ("paper_balance_scale", "soft_thud"),
            ("speed_race", "clock_tick"),
            ("before_after_wipe", "whip_pan"),
            ("compare", "wood_tap"),
        ])
    if re.search(r"(第一步|第二步|首先|接着|然后|最后|流程|闭环|交接|全自动|流水线|时间线|演进|历史|脉络)", t):
        candidates.extend([
            ("timeline_graph_flow", "pen_click"),
            ("sticker_relay_handoff", "pop_card"),
            ("pipeline", "digital_telemetry"),
            ("timeline_evolution", "pen_click"),
        ])
    if re.search(r"(漏斗|转化|筛选|留存|成交)", t):
        candidates.append(("funnel_conversion", "coin_cascade"))
    if re.search(r"(维度|全面|能力|评测|六边形|雷达)", t):
        candidates.append(("radar_pentagon_chart", "digital_telemetry"))
    if re.search(r"(报告|论文|文件|规定|指南|简章|划重点)", t):
        candidates.append(("highlighter_doc_extract", "marker_swipe"))
    if re.search(r"(结论|总结|记住|一句话|核心就是|答案)", t):
        candidates.extend([
            ("stamp_verdict_seal", "stamp_slam"),
            ("kinetic_typo_stomp", "bass_drop"),
            ("quote", "highlight_chime"),
        ])

    # 领域簇推荐模板
    for cl in matched_clusters:
        for tpl in cl.get("templates", []):
            candidates.append((tpl, cl.get("sfx", "wood_tap")))

    # 高质感丰富度轮换池（平衡 5 轴语法原语与 3D/信息图原语，避免模板锁死）
    rich_rotation = [
        ("kinetic_stamp_pop", "glass_ting"),
        ("card_flip_reveal", "page_flip"),
        ("card_stack_3d", "laser_zap"),
        ("timeline_graph_flow", "pen_click"),
        ("asymmetric_focus_morph", "soft_thud"),
        ("parallax_wall_hero", "magic_shimmer"),
        ("floating_wing_badges", "glass_ting"),
        ("vision_curved_terminal_3d", "ui_click"),
        ("bento_glass_stack_3d", "laser_zap"),
        ("spatial_carousel_deck_3d", "page_flip"),
        ("prism_metric_monolith_3d", "riser_hit"),
        ("magazine_editorial_split", "paper_rustle"),
    ]
    offset = (slot_idx * 3) % len(rich_rotation)
    candidates.extend(rich_rotation[offset:] + rich_rotation[:offset])

    recent_window = 4 if pacing in ("rich", "ultra") else 2
    blocked = set(used_recent[-recent_window:])
    for tpl, sfx in candidates:
        if tpl not in blocked:
            return tpl, sfx
    return candidates[0]


def analyze_content_slots(
    subtitles: list[dict[str, Any]],
    pacing: str = "rich",
) -> list[dict[str, Any]]:
    """将口播字幕流按内容密度切分为高密度视觉槽位，并生成每个槽位的多路素材检索词与特效编排建议。"""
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
                "start": round(slot_start, 2),
                "end": round(float(cur_subs[-1].get("end", st)), 2),
                "text": " ".join(str(x.get("text", "")).strip() for x in cur_subs),
            })
            cur_subs = [sub]
        else:
            cur_subs.append(sub)

    if cur_subs:
        raw_slots.append({
            "start": round(float(cur_subs[0].get("start", 0.0)), 2),
            "end": round(float(cur_subs[-1].get("end", 0.0)), 2),
            "text": " ".join(str(x.get("text", "")).strip() for x in cur_subs),
        })

    # 2. 为每一槽匹配多维中英检索词、素材形态（full/overlay/right_panel/bg_dim）与 42 套特效
    layout_cycle = ["full", "overlay", "right_panel", "bg_dim"]
    used_templates: list[str] = []
    custom_sfx_set = set(get_custom_audio_summary().get("custom_sfx") or [])
    enriched: list[dict[str, Any]] = []

    for idx, slot in enumerate(raw_slots):
        txt = slot["text"]
        low = txt.lower()
        hit_clusters = [cl for cl in SEMANTIC_CLUSTERS if any(kw in low for kw in cl["keywords"])]
        active_clusters = hit_clusters if hit_clusters else global_clusters

        vid_queries: list[str] = []
        img_queries: list[str] = []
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

        tpl, sfx = _pick_template_for_text(
            txt,
            slot_idx=idx,
            total_slots=len(raw_slots),
            matched_clusters=active_clusters,
            used_recent=used_templates,
            pacing=pacing_norm,
        )
        used_templates.append(tpl)

        # 决定该槽优先融合哪种 B-roll 轨形态
        if receipt_topic and idx % 3 == 1:
            prefer_kind = "receipt"
            prefer_layout = "overlay"
        elif idx % 2 == 0:
            prefer_kind = "video"
            prefer_layout = "bg_dim" if tpl in ("counter_equation", "myth_buster", "kinetic_typo_stomp", "particle_converge") else layout_cycle[idx % len(layout_cycle)]
        else:
            prefer_kind = "image"
            prefer_layout = "overlay" if tpl in ("person_callout", "floating_wing_badges") else "right_panel"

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
            "recommended_effect": {
                "template": tpl,
                "theme": "dark" if idx % 3 != 1 else "light",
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

    own_assets = _discover_own_assets(proj, own_dir=own_dir)
    seed_stats = seed_local_library_from_workspace() if external_stock else {"videos": 0, "images": 0}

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
    assigned_sha: set[str] = set()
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

        if not slot_vids and all_videos:
            ordered_v = [*(video_pool.get(primary_vq) or []), *all_videos]
            for v in ordered_v:
                sha = str(v.get("sha256") or v.get("file"))
                if sha not in assigned_sha and len(slot_vids) < 1:
                    assigned_sha.add(sha)
                    slot_vids.append(v["file"])
                elif len(slot_vids) < 2 and v["file"] not in slot_vids:
                    slot_vids.append(v["file"])

        if not slot_imgs and all_images:
            ordered_i = [*(image_pool.get(primary_iq) or []), *all_images]
            for im in ordered_i:
                sha = str(im.get("sha256") or im.get("file"))
                if sha not in assigned_sha and len(slot_imgs) < 1:
                    assigned_sha.add(sha)
                    slot_imgs.append(im["file"])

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
        "strategy": "own_first_saas_hybrid" if own_first else "multi_source_aggregate",
        "own_assets": own_assets,
        "summary": {
            "slots_count": len(slots),
            "own_assets_count": len(own_assets),
            "unique_videos_fetched": unique_videos,
            "unique_images_fetched": unique_images,
            "receipts_captured": len(receipt_pool),
            "total_unique_assets_ready": unique_videos + unique_images + len(receipt_pool),
            "distinct_effects_planned": len({s["recommended_effect"]["template"] for s in slots}),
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
