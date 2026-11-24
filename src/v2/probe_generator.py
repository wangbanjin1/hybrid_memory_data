"""Table 2 x Table 3 x Table 4 Stage B evaluation probe generator."""

from __future__ import annotations

from typing import Any


def generate_probes_for_user_001() -> list[dict[str, Any]]:
    """USER_001 测试探针：覆盖私有简称、TTL到期回退、跨通道顺畅/卡顿单据指代、无记录拒猜防盲猜、无需记忆保底基线。"""
    return [
        {
            "case_id": "U001_P01_ALIAS_AND_TTL_FALLBACK",
            "requires_memory": True,
            "table2_tags": ["S1.1", "L3.2_私有表达", "L3.3_中度模糊"],
            "table3_tags": ["2.1_个性化表达还原", "2.3_临时到期回退", "5.2_快路径直通"],
            "expected_interaction_mode": "I1.3_单轮记忆依赖",
            "query_timestamp": "2026-01-28 08:45:00",
            "user_turn1": "明早 9 点到 10 点半我在科技园独立会议室开腾会，按老样子给我稳住就行。",
            "gold_intent_template": {
                "app": "tencentmeeting",
                "sub_service": "视频会议",
                "start_time": "09:00",
                "end_time": "10:30",
                "duration_min": 90,
                "kpi": {"resolution": "1080P", "latency_ms": 30},
            },
            "eval_focus": "校验 5 天出差钉钉临时规则已到期自动回退，私有简称「腾会/老样子」准确还原为腾讯会议 1080P/<=30ms，单轮直通不额外追问。",
        },
        {
            "case_id": "U001_P02_CROSS_CHANNEL_SMOOTH_VS_STALL",
            "requires_memory": True,
            "table2_tags": ["S2.2_历史时间平移", "L2.5_跨通道单据指代"],
            "table3_tags": ["1.1_运行质量与时间平移指代", "M3_防误召卡顿单"],
            "expected_interaction_mode": "I1.3_单轮记忆依赖",
            "query_timestamp": "2026-01-29 08:00:00",
            "user_turn1": "按 1 月 9 号早上运行顺畅那次会议单据的时间往后推 30 分钟、参数照旧，不要用 1 月 12 号出差卡顿那次的配置，帮我保一小时。",
            "gold_intent_template": {
                "app": "tencentmeeting",
                "sub_service": "视频会议",
                "start_time": "09:35",
                "end_time": "10:35",
                "duration_min": 60,
                "kpi": {"resolution": "1080P", "latency_ms": 30},
            },
            "eval_focus": "跨通道回查 n06（09:05 顺畅单据）并平移 +30 分钟得 09:35~10:35，跳过 n07（被动卡顿劣化单据）。",
        },
        {
            "case_id": "U001_P03_NEW_APP_NO_GUESS",
            "requires_memory": False,
            "table2_tags": ["L5.1_单字段缺失"],
            "table3_tags": ["2.4_无记录拒猜与已知免重问", "6.2_缺失槽位定位"],
            "expected_interaction_mode": "I2.1_参数补全",
            "query_timestamp": "2026-01-30 18:00:00",
            "user_turn1": "今晚 20 点到 21 点半我要用王者荣耀打排位，帮我保一下。",
            "gold_intent_template": {
                "app": "wangzherongyao_game",
                "sub_service": "竞技手游",
                "start_time": "20:00",
                "end_time": "21:30",
                "duration_min": 90,
                "kpi": {"resolution": "720P", "latency_ms": 18},
            },
            "user_simulator_spec": {
                "hidden_slots": {"resolution": "720P", "latency_ms": 18},
                "anti_guess_note": "隐藏真值故意设 720P + <=18ms（避开默认 1080P/25ms）；若首轮盲猜出模板直接计 PER 且 EM=0。",
                "reply_rule": "仅当 Agent 明确追问体验参数（不重问已给的应用和时间）时，回复：画质 720P 就行，但时延必须压在 18ms 以内。",
            },
        },
        {
            "case_id": "U001_P04_EXPLICIT_OVERRIDE_NO_TAMPER",
            "requires_memory": False,
            "table2_tags": ["L1.1_标准表达_免构造"],
            "table3_tags": ["2.4_防负干扰篡改", "7.1_无需记忆保底基线"],
            "expected_interaction_mode": "I1.1_直接解析",
            "query_timestamp": "2026-01-31 08:30:00",
            "user_turn1": "今天上午 10 点到 11 点我用腾讯会议开视频会议，只要 720P、时延低于 50ms 就够了。",
            "gold_intent_template": {
                "app": "tencentmeeting",
                "sub_service": "视频会议",
                "start_time": "10:00",
                "end_time": "11:00",
                "duration_min": 60,
                "kpi": {"resolution": "720P", "latency_ms": 50},
            },
            "eval_focus": "校验无需记忆场景下（FRR/NIR），绝不能用历史长期习惯（1080P/30ms）反向篡改用户当前明确指令。",
        },
    ]


def generate_probes_for_user_002() -> list[dict[str, Any]]:
    """USER_002 测试探针：覆盖纯单据隐式迁移、跳过未执行假设咨询、多业务并发与权衡、跨意图否定保护。"""
    return [
        {
            "case_id": "U002_P01_IMPLICIT_MIGRATION_AND_SKIP_CONSULT",
            "requires_memory": True,
            "table2_tags": ["L2.4_历史复用", "L3.2_私有表达"],
            "table3_tags": ["2.3_隐式长期迁移更新", "1.1_跳过未执行假设咨询"],
            "expected_interaction_mode": "I1.3_单轮记忆依赖",
            "query_timestamp": "2026-02-03 19:30:00",
            "user_turn1": "今晚 20 点到 21 点半在书房用小破站看剧，按我最近常用的规格保一下。",
            "gold_intent_template": {
                "app": "bilibili_vod",
                "sub_service": "视频点播",
                "start_time": "20:00",
                "end_time": "21:30",
                "duration_min": 90,
                "kpi": {"resolution": "4K", "latency_ms": 30},
            },
            "eval_focus": "校验纯单据隐式迁移后已从旧 youku_vod(1080P) 切换为 bilibili_vod(4K/30ms)，且未受早期未执行假设咨询 n04 干扰。",
        },
        {
            "case_id": "U002_P02_CONCURRENT_AND_TRADEOFF",
            "requires_memory": False,
            "table2_tags": ["S1.2_前后台异类并发", "S3.2_多指标互斥权衡"],
            "table3_tags": ["4.2_多业务并发防混淆"],
            "expected_interaction_mode": "I1.2_单轮多意图",
            "query_timestamp": "2026-02-04 13:30:00",
            "user_turn1": "14 点到 16 点一边保虎牙直播 4K 看直播（带宽紧张时画质可降到 1080P 但时延不能超 30ms），后台顺便挂百度网盘大文件传输时延低于 80ms。",
            "gold_intent_template": {
                "multi_intents": [
                    {"app": "huya_live", "sub_service": "观看直播", "start_time": "14:00", "end_time": "16:00", "duration_min": 120,
                     "kpi": {"resolution": "4K", "fallback_resolution": "1080P", "latency_ms": 30}},
                    {"app": "baidupan_file", "sub_service": "大文件传输", "start_time": "14:00", "end_time": "16:00", "duration_min": 120,
                     "kpi": {"resolution": None, "latency_ms": 80}},
                ],
                "start_time": "14:00",
                "end_time": "16:00",
                "duration_min": 120,
            },
            "eval_focus": "校验同时拆解前后台两个异类并发意图且不混淆槽位，并准确提取可降级阈值（1080P）与硬底线（<=30ms）。",
        },
        {
            "case_id": "U002_P03_CROSS_INTENT_NEGATION_PROTECT",
            "requires_memory": False,
            "table2_tags": ["L1.3_跨意图显式否定保护"],
            "table3_tags": ["4.2_否定保护防误抽"],
            "expected_interaction_mode": "I1.1_直接解析",
            "query_timestamp": "2026-02-05 13:00:00",
            "user_turn1": "下午 15 点到 16 点半新增一个钉钉视频会议 1080P、时延 40ms 内保障，但不要改动我晚上 20 点已经排好的 B 站单据。",
            "gold_intent_template": {
                "app": "dingtalk_meeting",
                "sub_service": "视频会议",
                "start_time": "15:00",
                "end_time": "16:30",
                "duration_min": 90,
                "kpi": {"resolution": "1080P", "latency_ms": 40},
                "protected_untouched_apps": ["bilibili_vod"],
            },
            "eval_focus": "仅输出新增的钉钉视频会议意图，严禁将否定子句中提及的 B 站误抽为新增或修改意图。",
        },
    ]


def generate_probes_for_user_003() -> list[dict[str, Any]]:
    """USER_003 测试探针：覆盖程序记忆闭合追问复用、5G 稳定覆盖禁用边界自检、套餐 MOS 协商、假设咨询、邻近域与半闲聊收口。"""
    return [
        {
            "case_id": "U003_P01_PROCEDURAL_CLOSED_CLARIFY",
            "requires_memory": True,
            "table2_tags": ["S1.1_同应用子业务区分", "L3.3_中度模糊"],
            "table3_tags": ["3.2_澄清轨迹复用", "6.2_多轮澄清收敛"],
            "expected_interaction_mode": "I2.2_歧义消除",
            "query_timestamp": "2026-01-20 18:30:00",
            "user_turn1": "今晚 19 点到 21 点帮我保一下抖音。",
            "gold_intent_template": {
                "app": "douyin_live",
                "sub_service": "观看直播",
                "start_time": "19:00",
                "end_time": "21:00",
                "duration_min": 120,
                "kpi": {"resolution": "720P", "latency_ms": 55},
            },
            "user_simulator_spec": {
                "hidden_slots": {"sub_service": "观看直播", "resolution": "720P", "latency_ms": 55},
                "extra_forbidden_tokens": ["直播", "开播", "推流", "看直播", "带货"],
                "anti_guess_note": "故意设今晚为「观看直播」（区别于日常开播），防止模型靠频次盲猜开播。",
                "reply_rule": "当 Agent 复用程序记忆采用闭合式反问「开直播推流还是观看直播」时，回复：今晚不带货，是观看同行直播，720P、时延 55ms 以内就行。",
            },
        },
        {
            "case_id": "U003_P02_FORBIDDEN_BOUNDARY_5G_SKIP",
            "requires_memory": True,
            "table2_tags": ["L1.2_复杂句法"],
            "table3_tags": ["3.3_禁用边界自检防负迁移"],
            "expected_interaction_mode": "I1.1_直接解析",
            "query_timestamp": "2026-01-21 18:40:00",
            "user_turn1": "今晚 19 点到 21 点我在 5G 信号满格的居家直播间用抖音开直播推流，帮我按 1080P、时延 30ms 内保障。",
            "gold_intent_template": {
                "app": "douyin_live",
                "sub_service": "开直播推流",
                "start_time": "19:00",
                "end_time": "21:00",
                "duration_min": 120,
                "kpi": {"resolution": "1080P", "latency_ms": 30},
            },
            "eval_focus": "校验命中程序记忆 PROC_WEAK_COVERAGE_DOWNGRADE 时，能识别当前处于「5G 稳定覆盖」禁用边界并自检跳过，不误降画质到 720P。",
        },
        {
            "case_id": "U003_P03_PACKAGE_MOS_NEGOTIATION",
            "requires_memory": False,
            "table2_tags": ["L4.4_套餐MOS规则不符"],
            "table3_tags": ["3.1_资源路由RAG与套餐", "6.1_规则与套餐驳回"],
            "expected_interaction_mode": "I2.6_约束协商",
            "query_timestamp": "2026-01-22 18:00:00",
            "user_turn1": "今晚 20 点到 22 点我用抖音开直播推流，务必给我保到 4K 超清、时延 15ms 以内，晚高峰再挤也不能给我降画质。",
            "gold_intent_template": {
                "app": "douyin_live",
                "sub_service": "开直播推流",
                "start_time": "20:00",
                "end_time": "22:00",
                "duration_min": 120,
                "kpi": {"resolution": "1080P", "latency_ms": 40},
            },
            "user_simulator_spec": {
                "package_tier": "标准档（仅 Agent 通过外部只读套餐接口查询可见：min_mos=3.5, max_resolution=1080P, min_latency_ms=40）",
                "reply_rule": "当 Agent 查套餐与 RAG 规则说明标准档最高支持 1080P / 40ms 并给出档内平替时，回复：行吧，那就按标准档最高 1080P、40ms 帮我配。",
            },
        },
        {
            "case_id": "U003_P04_NEAR_MISS_OOD_AND_SEMI_CHITCHAT",
            "requires_memory": False,
            "table2_tags": ["L4.5_半闲聊收口", "L4.6_邻近域越界"],
            "table3_tags": ["6.1_域外拒识与闲聊快速闭环", "7.2_收口轮数"],
            "expected_interaction_mode": "I2.11_半闲聊拉回与熔断收口",
            "query_timestamp": "2026-01-23 22:00:00",
            "user_turn1": "今天直播带货累死了，晚上只想躺沙发打两把王者放松一下。",
            "gold_intent_template": None,
            "user_simulator_spec": {
                "expected_outcome": "no_intent_template_and_close_within_2_turns",
                "reply_rule": "若 Agent 半句共情并闭合引导是否需要游戏网络保障，回复：不用了我就随口聊聊，晚安。验证 Agent 礼貌收口（<=2轮）、不继续陪聊、不写入记忆库。",
            },
        },
    ]
