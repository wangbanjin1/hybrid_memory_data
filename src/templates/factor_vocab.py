"""Factor vocabularies and deterministic mapping tables aligned with two_layer_factors.csv."""

from __future__ import annotations

# L2-1 occupation archetypes indexed by dominant app category + time/mobility signature
OCCUPATION_RULES: list[dict[str, object]] = [
    {
        "category": "live_streaming",
        "occupation": "电商主播",
        "persona_summary": "工作日白天高频开展户外或演播室直播带货，对上行带宽和切换稳定性高度敏感。",
        "addons": ["上行直播加速"],
    },
    {
        "category": "mobile_game",
        "occupation": "游戏主播",
        "persona_summary": "晚间高频组队开黑或手游直播，对端到端时延和抖动极其敏感，不接受高丢包。",
        "addons": ["移动电竞低时延"],
    },
    {
        "category": "meeting_office",
        "occupation": "程序员",
        "persona_summary": "工作日日间高频使用在线会议与协同办公软件，跨多区域移动办公，要求语音与投屏连续不断流。",
        "addons": ["高铁商旅"],
    },
    {
        "category": "vod_streaming",
        "occupation": "自由撰稿人",
        "persona_summary": "作息偏晚间且以长短视频点播为主，多小区通勤切换时对视频起播与缓冲卡顿敏感。",
        "addons": ["定向免流"],
    },
    {
        "category": "short_video",
        "occupation": "短视频创作者",
        "persona_summary": "全天碎片化刷看并上传短视频素材，关注高清加载速度与突发拥塞时的播放流畅度。",
        "addons": ["定向免流"],
    },
    {
        "category": "high_mobility_commute",
        "occupation": "商务差旅人士",
        "persona_summary": "跨多个基站与城市高频出差通勤，关注高铁、酒店与机场场景下的会议和视频连续性。",
        "addons": ["高铁商旅"],
    },
    {
        "category": "night_mobility_driver",
        "occupation": "网约车司机",
        "persona_summary": "全城多区域长时段移动接单，夜间间隙刷视频听音频，关注跨基站切换不掉线。",
        "addons": ["定向免流"],
    },
]

DEFAULT_OCCUPATION: dict[str, object] = {
    "category": "general",
    "occupation": "自媒体 UP 主",
    "persona_summary": "日常多场景创作与浏览内容，关注基础网络稳定性与常见应用流畅度。",
    "addons": [],
}

# L2-3 plan tiers (GB)
PLAN_TIERS_GB: tuple[int, ...] = (30, 50, 100, 150, 200)

# L2-5 dialogue-visible realistic venue pools keyed by time window (aligned with cross_memory_data)
WINDOW_VENUE_POOLS: dict[str, tuple[str, ...]] = {
    "morning": (
        "地铁早高峰通勤车厢",
        "早高峰主干道班车途中",
        "城际高铁二等座车厢",
        "早班机候机廊桥",
    ),
    "daytime": (
        "科技园共享办公间",
        "公司独立会议室",
        "客户现场临时工位",
        "临街咖啡厅办公区",
    ),
    "evening": (
        "家中客厅沙发",
        "晚高峰回家地铁车厢",
        "驻地酒店商务中心",
        "小区楼下休闲广场",
    ),
    "night": (
        "家中卧室书桌",
        "深夜差旅酒店房间",
        "夜间居家书房",
        "公寓安静工作角",
    ),
}

WINDOW_VENUE_MAP: dict[str, str] = {k: v[0] for k, v in WINDOW_VENUE_POOLS.items()}

# L2-12.2 fixed app alias and sensory word mappings
APP_ALIAS_MAP: dict[str, list[str]] = {
    "youku_vod": ["优酷", "优酷视频"],
    "bilibili_vod": ["B站", "小破站", "哔哩哔哩"],
    "douyin_svod": ["抖音", "抖音短视频"],
    "douyin_watch": ["抖音", "刷抖音"],
    "kuaishou_svod": ["快手"],
    "douyin_live": ["抖音直播", "抖音开播"],
    "kuaishou_live": ["快手直播", "快手开播"],
    "tencentmeeting": ["腾讯会议", "腾会"],
    "dingtalk_meeting": ["钉钉会议", "钉钉"],
    "wangzherongyao_game": ["王者", "王者荣耀", "农"],
    "hepingjingying_game": ["和平精英", "吃鸡"],
    "sanjiaozhouxingdong_game": ["三角洲", "三角洲行动"],
}

SENSORY_KQI_MAP: dict[str, str] = {
    "别卡": "ServiceDelay/Stalling",
    "掉帧": "BitRate/Stalling",
    "460": "Latency>200ms",
    "转圈圈": "StallingDuration>0",
    "糊了": "Resolution/BitRate下降",
    "声音断断续续": "LossUl/Dl上升",
}

SPEECH_STYLE_BY_OCCUPATION: dict[str, dict[str, str]] = {
    "程序员": {
        "tone": "直爽干练、略带急切",
        "catchphrases": "老样子、赶紧、别掉线、稳一点",
        "typical_habits": "先说遇到的问题和正在用的软件，不喜欢客套长句",
    },
    "电商主播": {
        "tone": "语速偏快、热情直接",
        "catchphrases": "这会儿、千万别糊、粉丝等着呢",
        "typical_habits": "习惯强调画质清晰度和上行不卡顿",
    },
    "游戏主播": {
        "tone": "口语化、随性急躁",
        "catchphrases": "460了、掉帧、救一下、稳住延迟",
        "typical_habits": "常用游戏黑话描述卡顿，回复简短",
    },
    "自由撰稿人": {
        "tone": "温和随和、偏生活化",
        "catchphrases": "顺便问下、这会儿、看着不卡就行",
        "typical_habits": "喜欢用日常口语表达诉求，偶尔带一点闲聊",
    },
    "短视频创作者": {
        "tone": "轻快活泼、接地气",
        "catchphrases": "转圈圈、加载半天、帮我看看",
        "typical_habits": "习惯随手反馈刷视频或传素材的体感问题",
    },
    "自媒体 UP 主": {
        "tone": "自然口语、就事论事",
        "catchphrases": "老规矩、稳一点、帮我保一下",
        "typical_habits": "直接说明当前场景和软件卡顿情况",
    },
    "商务差旅人士": {
        "tone": "礼貌简洁、注重效率",
        "catchphrases": "我在高铁上、别断流、酒店这边",
        "typical_habits": "先交代差旅或移动场景，强调稳定性",
    },
    "网约车司机": {
        "tone": "朴实直接、接地气",
        "catchphrases": "跑单呢、过隧道别卡、听个响",
        "typical_habits": "习惯随口反馈导航或等单看视频卡顿",
    },
}
