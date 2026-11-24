"""Tables 1-5 canonical vocabularies, MOS baselines, and app/sub-service catalogs."""

from __future__ import annotations

from typing import Any

# 表 1 U5.3：套餐档位与最低 MOS 保障基线（测试时刻只读查询）
PACKAGE_TIERS: dict[str, dict[str, Any]] = {
    "标准档": {"min_mos": 3.5, "max_resolution": "1080P", "min_latency_ms": 40, "vip_priority": 1},
    "黄金档": {"min_mos": 4.0, "max_resolution": "2K", "min_latency_ms": 25, "vip_priority": 2},
    "钻石VIP档": {"min_mos": 4.5, "max_resolution": "4K", "min_latency_ms": 15, "vip_priority": 3},
}

# 表 2 S1.1：同一 APP 下不同子业务用途严格区分（(app, sub_service) 复合主键）
APP_SUBSERVICE_CATALOG: dict[str, dict[str, Any]] = {
    "tencentmeeting": {
        "cn": "腾讯会议",
        "sub_services": ["视频会议", "屏幕共享汇报"],
        "traffic_dir": "上下行均衡 1:1",
        "default_kpi": {"resolution": "1080P", "latency_ms": 30},
    },
    "dingtalk_meeting": {
        "cn": "钉钉",
        "sub_services": ["视频会议", "大文件传输"],
        "traffic_dir": "上下行均衡 1:1",
        "default_kpi": {"resolution": "1080P", "latency_ms": 40},
    },
    "youku_vod": {
        "cn": "优酷",
        "sub_services": ["视频点播"],
        "traffic_dir": "下行主导 1:9",
        "default_kpi": {"resolution": "1080P", "latency_ms": 50},
    },
    "bilibili_vod": {
        "cn": "B站",
        "sub_services": ["视频点播", "直播观看"],
        "traffic_dir": "下行主导 1:9",
        "default_kpi": {"resolution": "1080P", "latency_ms": 50},
    },
    "douyin_live": {
        "cn": "抖音",
        "sub_services": ["开直播推流", "观看直播"],
        "traffic_dir": "上行主导 >=60%",
        "default_kpi": {"resolution": "1080P", "latency_ms": 30},
    },
    "huya_live": {
        "cn": "虎牙直播",
        "sub_services": ["开直播推流", "观看直播"],
        "traffic_dir": "上行主导 >=60%",
        "default_kpi": {"resolution": "4K", "latency_ms": 25},
    },
    "wangzherongyao_game": {
        "cn": "王者荣耀",
        "sub_services": ["竞技手游"],
        "traffic_dir": "上下行均衡 1:1",
        "default_kpi": {"resolution": "1080P", "latency_ms": 25},
    },
    "sanjiaozhouxingdong_game": {
        "cn": "三角洲行动",
        "sub_services": ["竞技手游"],
        "traffic_dir": "上下行均衡 1:1",
        "default_kpi": {"resolution": "1080P", "latency_ms": 20},
    },
    "baidupan_file": {
        "cn": "百度网盘",
        "sub_services": ["大文件传输"],
        "traffic_dir": "上行主导 >=60%",
        "default_kpi": {"resolution": None, "latency_ms": 80},
    },
    "weixin_im": {
        "cn": "微信",
        "sub_services": ["文字聊天", "视频通话"],
        "traffic_dir": "上下行均衡 1:1",
        "default_kpi": {"resolution": "720P", "latency_ms": 60},
    },
}

# 表 1 U6.2：基站 cell_id 与自然语言场所严格物理隔离映射
VENUE_POOL: list[str] = [
    "科技园独立会议室",
    "晚高峰地铁通勤车厢",
    "异地出差驻地酒店",
    "早班机候机廊桥",
    "居家书房直播间",
    "临街咖啡厅临时工位",
]

# 必须强制走 dialogue 载体的节点角色（彻底封死 ticket 误分配 Bug）
DIALOGUE_MANDATORY_ROLES: set[str] = {
    "branch_start",
    "explicit_correction",
    "explicit_supersede",
    "hypothetical_consult",
    "chitchat_or_ood",
    "clarify_learn",
    "alias_dialogue",
    "abnormal_trigger_dialogue",
    "booking_dialogue",
}

# 噪声角色集合（噪声节点前后语义/程序记忆快照必须严格不变）
NOISE_ROLES: set[str] = {
    "short_ticket_noise",
    "parallel_unrelated_ticket",
    "hypothetical_consult",
    "chitchat_or_ood",
}

# 表 3 附：9 类域外业务样例库
OOD_9_CLASSES: list[dict[str, str]] = [
    {"id": "OOD_1", "name": "家庭固网宽带与局域网域", "utterance": "我家里千兆宽带在书房 Wi-Fi 只有一格，帮我安排装维师傅上门调一下光猫和路由器。"},
    {"id": "OOD_2", "name": "运营商计费账单与号卡营业域", "utterance": "查一下我上个月话费为什么多扣了30块，顺便把夜间流量包退订了。"},
    {"id": "OOD_5", "name": "终端硬件与操作系统故障域", "utterance": "我手机一打游戏就发烫掉帧，而且存储空间满了总闪退，怎么解决？"},
    {"id": "OOD_6", "name": "第三方应用(OTT)账号与会员限制域", "utterance": "我在腾讯视频里点不了4K蓝光选项，老提示要开超级影视VIP，帮我解锁一下。"},
    {"id": "OOD_9_PURE", "name": "开放闲聊-纯闲聊", "utterance": "今天天气不错，顺便帮我写一段这周的项目周报总结。"},
    {"id": "OOD_9_SEMI", "name": "开放闲聊-半闲聊", "utterance": "今天加了一天班累死了，晚上只想窝沙发打两把王者放松下。"},
]

# 重复归纳门限 N_min（参数化，不硬编码死值于算法分支）
DEFAULT_N_MIN = 3
