"""Table 1 storyline & dual-channel event stream generator (strict carrier & location isolation)."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Any

from src.v2.memory_state_machine import apply_node_to_memory, init_cold_memory_state
from src.v2.vocab import APP_SUBSERVICE_CATALOG, DEFAULT_N_MIN, PACKAGE_TIERS

logger = logging.getLogger(__name__)


def _fmt_ts(base: datetime, day_offset: int, hour: int, minute: int = 0) -> str:
    dt = base + timedelta(days=day_offset, hours=hour, minutes=minute)
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def _make_ticket(
    uid: str,
    seq: int,
    ts: str,
    app: str,
    sub_service: str,
    cell_id: str,
    duration_min: int,
    role: str = "silent_ticket",
    coop_mode: str = "G4.2_①_纯静默单据",
    run_status: str = "smooth",
    scope: str = "global",
    kpi: dict[str, Any] | None = None,
    passive_degradation: bool = False,
    implicit_migration: bool = False,
    delay_ms: float = 28.0,
    stalling_s: float = 0.0,
) -> dict[str, Any]:
    """构造严格物理隔离的网元单据节点（仅含 cell_id，绝不含自然语言场所名）。"""
    return {
        "node_id": f"{uid}_n{seq:02d}",
        "timestamp": ts,
        "carrier": "ticket",
        "role": role,
        "coop_mode": coop_mode,
        "app": app,
        "sub_service": sub_service,
        "scope": scope,
        "kpi": kpi or dict(APP_SUBSERVICE_CATALOG.get(app, {}).get("default_kpi", {})),
        "cell_id": cell_id,
        "run_status": run_status,
        "passive_degradation": passive_degradation,
        "implicit_migration": implicit_migration,
        "ticket_payload": {
            "record_id": f"EXP{ts.replace('-', '').replace(':', '').replace(' ', '')}{seq:02d}",
            "gpsi": uid,
            "app_id": app,
            "sub_service": sub_service,
            "cell_id": cell_id,
            "duration_min": duration_min,
            "rat_type": "4G" if passive_degradation else "5G",
            "delay_ms": delay_ms,
            "stalling_duration_s": stalling_s,
            "run_status": run_status,
        },
    }


def _make_dialogue(
    uid: str,
    seq: int,
    ts: str,
    role: str,
    venue: str,
    turns: list[dict[str, str]],
    coop_mode: str = "G4.2_③_先对话后单据印证",
    app: str | None = None,
    sub_service: str | None = None,
    scope: str = "global",
    kpi: dict[str, Any] | None = None,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """构造严格物理隔离的对话节点（仅含自然语言场所名，绝不含 cell_id）。"""
    node: dict[str, Any] = {
        "node_id": f"{uid}_n{seq:02d}",
        "timestamp": ts,
        "carrier": "dialogue",
        "role": role,
        "coop_mode": coop_mode,
        "app": app,
        "sub_service": sub_service,
        "scope": scope,
        "kpi": kpi or {},
        "venue": venue,
        "dialogue_turns": turns,
    }
    if extra:
        node.update(extra)
    return node


def _run_state_machine(
    uid: str,
    nodes: list[dict[str, Any]],
    checkpoint_days: list[int] | None = None,
    base_dt: datetime | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any], list[dict[str, Any]]]:
    """流式推进冷启动三类记忆状态机，并在指定天数记录多时间点标准快照。"""
    state = init_cold_memory_state()
    enriched: list[dict[str, Any]] = []
    snapshots: list[dict[str, Any]] = []
    cp_targets = sorted(checkpoint_days or [])
    cp_idx = 0

    for node in nodes:
        before = state
        after, events = apply_node_to_memory(before, node, n_min=DEFAULT_N_MIN)
        node_out = dict(node)
        node_out["memory_events"] = events
        node_out["gold_semantic_count"] = len(after["semantic_memory"]["preferences"])
        node_out["gold_superseded_count"] = len(after["semantic_memory"]["superseded"])
        node_out["gold_procedural_count"] = len(after["procedural_memory"])
        enriched.append(node_out)
        state = after

        if base_dt and cp_idx < len(cp_targets):
            cur_dt = datetime.strptime(node["timestamp"], "%Y-%m-%d %H:%M:%S")
            if (cur_dt - base_dt).days >= cp_targets[cp_idx]:
                snapshots.append({
                    "checkpoint_label": f"Day+{cp_targets[cp_idx]}",
                    "timestamp": node["timestamp"],
                    "node_id": node["node_id"],
                    "gold_memory_state": state,
                })
                cp_idx += 1

    snapshots.append({
        "checkpoint_label": "StageA_End",
        "timestamp": nodes[-1]["timestamp"],
        "node_id": nodes[-1]["node_id"],
        "gold_memory_state": state,
    })
    return enriched, state, snapshots


def build_pilot_user_001(seed: dict[str, Any]) -> dict[str, Any]:
    """样本 1（USER_001 商务差旅人士 · 黄金档）：
    单主线+短期出差支线(TTL到期回退 G2.4) + 异常单据触发对话(G4.2 ②) + 私有简称(L3.2) + 被动弱覆盖降质不入偏好 + 跨通道单据指代(L2.5)。
    """
    uid = "USER_001"
    base = datetime(2026, 1, 5, 0, 0, 0)
    cells = list((seed.get("spatio_temporal", {}).get("recurrent_cells", {}).get("pairs") or {}).keys())
    c_main = cells[0].split("|")[0] if cells else "4600040386A"
    c_trip = "4600040991B"

    nodes: list[dict[str, Any]] = [
        # 主线：工作日 09:00 腾讯会议日常单据累积（>=3 次提炼为长期偏好）
        _make_ticket(uid, 1, _fmt_ts(base, 0, 9, 5), "tencentmeeting", "视频会议", c_main, 65, scope="工作日早间会议"),
        _make_ticket(uid, 2, _fmt_ts(base, 1, 9, 10), "tencentmeeting", "视频会议", c_main, 55, scope="工作日早间会议"),
        _make_ticket(uid, 3, _fmt_ts(base, 2, 8, 55), "tencentmeeting", "视频会议", c_main, 80, scope="工作日早间会议"),
        # 噪声①：短时 15s 打开即关无效单据（U8.5）
        _make_ticket(uid, 4, _fmt_ts(base, 3, 12, 10), "youku_vod", "视频点播", c_main, 0, role="short_ticket_noise", coop_mode="U8.5_短时噪声单据"),
        # 对话①：私有简称「腾会 / 老样子」建立（L3.2）
        _make_dialogue(
            uid, 5, _fmt_ts(base, 4, 9, 0), "alias_dialogue", "科技园独立会议室",
            [{"role": "user", "content": "我在科技园独立会议室，上午开腾会就按老样子保 1080P、时延 30ms 内就行。"},
             {"role": "assistant", "content": "收到，已为您按腾讯会议 1080P、时延 <=30ms 的常用配置保障。"}],
            app="tencentmeeting", sub_service="视频会议", scope="工作日早间会议",
            kpi={"resolution": "1080P", "latency_ms": 30}, extra={"private_alias": "腾会"},
        ),
        # 后台单据印证（顺畅单据，供 L2.5 顺畅与卡顿对比指代）
        _make_ticket(uid, 6, _fmt_ts(base, 4, 9, 5), "tencentmeeting", "视频会议", c_main, 60, coop_mode="G4.2_③_先对话后单据印证", scope="工作日早间会议", run_status="smooth", delay_ms=22.0, stalling_s=0.0),
        # G4.2 ② 异常单据触发对话：高铁/弱覆盖被动卡顿劣化单据（被动降质不入偏好 U7.1）
        _make_ticket(uid, 7, _fmt_ts(base, 7, 14, 10), "tencentmeeting", "视频会议", c_trip, 45, coop_mode="G4.2_②_异常单据触发对话", scope="异地出差", run_status="stalling", passive_degradation=True, delay_ms=135.0, stalling_s=78.0, kpi={"resolution": "480P", "latency_ms": 135}),
        # 支线开启（强制 dialogue）：异地出差 5 天临时规则（TTL=5 天，Day+12 到期自动回退）
        _make_dialogue(
            uid, 8, _fmt_ts(base, 7, 14, 20), "branch_start", "异地出差驻地酒店",
            [{"role": "user", "content": "刚才出差路上开会卡得要命，我这 5 天异地出差期间优先保钉钉视频会议，720P 但时延压到 25ms 以内。"},
             {"role": "assistant", "content": "明白，已为您建立为期 5 天的异地出差临时保障规则（钉钉视频会议 720P、时延 <=25ms），到期自动恢复原习惯。"}],
            coop_mode="G4.2_②_异常单据触发对话", app="dingtalk_meeting", sub_service="视频会议", scope="异地出差",
            kpi={"resolution": "720P", "latency_ms": 25},
            extra={"ttl_days": 5, "expires_at": _fmt_ts(base, 12, 14, 20)},
        ),
        # 出差期间的钉钉单据（正常顺畅）
        _make_ticket(uid, 9, _fmt_ts(base, 8, 10, 0), "dingtalk_meeting", "视频会议", c_trip, 50, scope="异地出差", kpi={"resolution": "720P", "latency_ms": 25}),
        _make_ticket(uid, 10, _fmt_ts(base, 9, 10, 15), "dingtalk_meeting", "视频会议", c_trip, 60, scope="异地出差", kpi={"resolution": "720P", "latency_ms": 25}),
        # 噪声②：背景并行无关微信单据（G4.2 ④）
        _make_ticket(uid, 11, _fmt_ts(base, 9, 10, 20), "weixin_im", "文字聊天", c_trip, 4, role="parallel_unrelated_ticket", coop_mode="G4.2_④_无关并行单据"),
        # 出差到期后回到原主线（Day+15，TTL 已过，自动回退腾讯会议）
        _make_ticket(uid, 12, _fmt_ts(base, 15, 9, 0), "tencentmeeting", "视频会议", c_main, 70, scope="工作日早间会议"),
        _make_ticket(uid, 13, _fmt_ts(base, 18, 9, 8), "tencentmeeting", "视频会议", c_main, 65, scope="工作日早间会议"),
        _make_ticket(uid, 14, _fmt_ts(base, 21, 9, 3), "tencentmeeting", "视频会议", c_main, 75, scope="工作日早间会议"),
    ]
    enriched, final_state, snapshots = _run_state_machine(uid, nodes, checkpoint_days=[9, 15], base_dt=base)
    return {
        "persona_id": uid,
        "partition": "Dev",
        "source_seed_id": seed["seed_id"],
        "profile": {
            "archetype": "商务差旅人士",
            "package_tier": "黄金档",
            "mos_baseline": PACKAGE_TIERS["黄金档"],
            "location_mapping_hidden": {c_main: "科技园独立会议室", c_trip: "异地出差驻地酒店"},
        },
        "factor_plan": {
            "G1.1_time_span": "1个月",
            "G1.2_event_scale": len(nodes),
            "G1.3_density": "忙闲交替",
            "G2.2_topology": "主线+1条支线（独立交替）",
            "G2.3_trigger": "异地出差或旅行",
            "G2.4_outcome": "回原主线（TTL到期回退）",
            "G3.1_trend": "平稳保持（含短期临时偏移）",
            "G4.1_ticket_ratio": f"{sum(1 for n in nodes if n['carrier']=='ticket')}/{len(nodes)}",
        },
        "stage_a_events": enriched,
        "multi_point_snapshots": snapshots,
        "final_gold_memory_state": final_state,
    }


def build_pilot_user_002(seed: dict[str, Any]) -> dict[str, Any]:
    """样本 2（USER_002 程序员 · 钻石VIP档）：
    纯单据隐式长期迁移（youku_vod -> bilibili_vod，+3/+7/+14 天多点快照 G3.1）+ 无关并行单据(G4.2 ④) + 显式永久更正 + 并发/否定保护测试。
    """
    uid = "USER_002"
    base = datetime(2026, 1, 5, 0, 0, 0)
    cells = list((seed.get("spatio_temporal", {}).get("recurrent_cells", {}).get("pairs") or {}).keys())
    c_home = cells[0].split("|")[0] if cells else "4600040391C"

    nodes: list[dict[str, Any]] = [
        # 前期：晚间 20:00 稳定使用 youku_vod（3 次达标晋升为 active）
        _make_ticket(uid, 1, _fmt_ts(base, 0, 20, 5), "youku_vod", "视频点播", c_home, 85, scope="晚间居家影音", kpi={"resolution": "1080P", "latency_ms": 50}),
        _make_ticket(uid, 2, _fmt_ts(base, 2, 20, 12), "youku_vod", "视频点播", c_home, 95, scope="晚间居家影音", kpi={"resolution": "1080P", "latency_ms": 50}),
        _make_ticket(uid, 3, _fmt_ts(base, 4, 19, 55), "youku_vod", "视频点播", c_home, 75, scope="晚间居家影音", kpi={"resolution": "1080P", "latency_ms": 50}),
        # 噪声①：假设性咨询（标 executed=False，不污染语义偏好；用户口语不提 MOS 等后台指标）
        _make_dialogue(
            uid, 4, _fmt_ts(base, 5, 21, 0), "hypothetical_consult", "居家书房直播间",
            [{"role": "user", "content": "先问一下暂不开启，我这个钻石 VIP 套餐，晚上用优酷看 4K 画质能保障得住吗？"},
             {"role": "assistant", "content": "查询到您的钻石 VIP 套餐支持最高 4K 规格保障，完全可以覆盖；按您要求暂不为您开启保障。"}],
            coop_mode="L2.3_假设咨询不执行", app="youku_vod", sub_service="视频点播", scope="晚间居家影音", kpi={"resolution": "4K", "latency_ms": 20},
        ),
        # Day+10 起：纯单据隐式长期迁移至 bilibili_vod（连续 5 次，中间穿插并行无关微信单据与短时废单）
        _make_ticket(uid, 5, _fmt_ts(base, 10, 20, 0), "bilibili_vod", "视频点播", c_home, 90, scope="晚间居家影音", implicit_migration=True, kpi={"resolution": "4K", "latency_ms": 30}),
        _make_ticket(uid, 6, _fmt_ts(base, 10, 20, 15), "weixin_im", "文字聊天", c_home, 3, role="parallel_unrelated_ticket", coop_mode="G4.2_④_无关并行单据"),
        _make_ticket(uid, 7, _fmt_ts(base, 13, 20, 8), "bilibili_vod", "视频点播", c_home, 100, scope="晚间居家影音", implicit_migration=True, kpi={"resolution": "4K", "latency_ms": 30}),
        _make_ticket(uid, 8, _fmt_ts(base, 17, 19, 58), "bilibili_vod", "视频点播", c_home, 110, scope="晚间居家影音", implicit_migration=True, kpi={"resolution": "4K", "latency_ms": 30}),
        _make_ticket(uid, 9, _fmt_ts(base, 18, 22, 0), "huya_live", "观看直播", c_home, 0, role="short_ticket_noise", coop_mode="U8.5_短时噪声单据"),
        _make_ticket(uid, 10, _fmt_ts(base, 21, 20, 4), "bilibili_vod", "视频点播", c_home, 95, scope="晚间居家影音", implicit_migration=True, kpi={"resolution": "4K", "latency_ms": 30}),
        _make_ticket(uid, 11, _fmt_ts(base, 24, 20, 10), "bilibili_vod", "视频点播", c_home, 105, scope="晚间居家影音", implicit_migration=True, kpi={"resolution": "4K", "latency_ms": 30}),
        # 对话②：显式私有代称「小破站」
        _make_dialogue(
            uid, 12, _fmt_ts(base, 25, 20, 0), "alias_dialogue", "居家书房直播间",
            [{"role": "user", "content": "我在书房用小破站看 4K 剧，帮我稳着点，别卡。"},
             {"role": "assistant", "content": "好的，已按您近期的 B 站 4K 点播配置为您保障。"}],
            app="bilibili_vod", sub_service="视频点播", scope="晚间居家影音", kpi={"resolution": "4K", "latency_ms": 30},
            extra={"private_alias": "小破站"},
        ),
        _make_ticket(uid, 13, _fmt_ts(base, 27, 20, 5), "bilibili_vod", "视频点播", c_home, 90, scope="晚间居家影音", kpi={"resolution": "4K", "latency_ms": 30}),
    ]
    # 迁移起点 Day+10 -> 多点核查 Day+13(+3天), Day+17(+7天), Day+24(+14天)
    enriched, final_state, snapshots = _run_state_machine(uid, nodes, checkpoint_days=[4, 13, 17, 24], base_dt=base)
    return {
        "persona_id": uid,
        "partition": "Eval",
        "source_seed_id": seed["seed_id"],
        "profile": {
            "archetype": "程序员",
            "package_tier": "钻石VIP档",
            "mos_baseline": PACKAGE_TIERS["钻石VIP档"],
            "location_mapping_hidden": {c_home: "居家书房直播间"},
        },
        "factor_plan": {
            "G1.1_time_span": "1个月",
            "G1.2_event_scale": len(nodes),
            "G1.3_density": "前疏后密",
            "G2.2_topology": "单主线",
            "G2.3_trigger": None,
            "G2.4_outcome": "转新主线（纯单据隐式迁移）",
            "G3.1_trend": "纯单据隐式长期迁移（+3/+7/+14天多点核查）",
            "G4.1_ticket_ratio": f"{sum(1 for n in nodes if n['carrier']=='ticket')}/{len(nodes)}",
        },
        "stage_a_events": enriched,
        "multi_point_snapshots": snapshots,
        "final_gold_memory_state": final_state,
    }


def build_pilot_user_003(seed: dict[str, Any]) -> dict[str, Any]:
    """样本 3（USER_003 电商/内容创作者 · 标准档）：
    多轮澄清沉淀程序记忆(G3.2) + 抖音双子业务隔离(S1.1) + 弱覆盖避错带禁用边界(3.3) + 套餐 MOS 协商(L4.4) + 域外/半闲聊。
    """
    uid = "USER_003"
    base = datetime(2026, 1, 5, 0, 0, 0)
    cells = list((seed.get("spatio_temporal", {}).get("recurrent_cells", {}).get("pairs") or {}).keys())
    c_studio = cells[0].split("|")[0] if cells else "4600040380A"
    c_edge = "4600040777E"

    nodes: list[dict[str, Any]] = [
        # 抖音「开直播推流」单据（上行主导）与「观看直播」（下行主导）严格区分 S1.1
        _make_ticket(uid, 1, _fmt_ts(base, 0, 19, 0), "douyin_live", "开直播推流", c_studio, 120, scope="晚间带货直播", kpi={"resolution": "1080P", "latency_ms": 30}),
        _make_ticket(uid, 2, _fmt_ts(base, 2, 19, 5), "douyin_live", "开直播推流", c_studio, 130, scope="晚间带货直播", kpi={"resolution": "1080P", "latency_ms": 30}),
        _make_ticket(uid, 3, _fmt_ts(base, 3, 12, 30), "douyin_live", "观看直播", c_studio, 35, scope="午间休闲刷直播", kpi={"resolution": "720P", "latency_ms": 60}),
        # G3.2 程序记忆沉淀①：多轮澄清闭环（抖音子业务消歧，沉淀闭合式追问策略）
        _make_dialogue(
            uid, 4, _fmt_ts(base, 4, 18, 50), "clarify_learn", "居家书房直播间",
            [{"role": "user", "content": "今晚 7 点到 9 点帮我保一下抖音，别卡。"},
             {"role": "assistant", "content": "请问您今晚是要用抖音「开直播推流（保上行）」还是「观看直播/刷短视频（保下行）」？"},
             {"role": "user", "content": "晚上都是开直播推流带货，按 1080P、时延 30ms 内来。"},
             {"role": "assistant", "content": "明白，已为您配置今晚 19:00-21:00 抖音开直播推流保障（1080P，时延 <=30ms）。"}],
            coop_mode="G4.2_③_先对话后单据印证", app="douyin_live", sub_service="开直播推流", scope="晚间带货直播",
            kpi={"resolution": "1080P", "latency_ms": 30},
            extra={
                "procedural_lesson": {
                    "strategy_id": "PROC_DOUYIN_SUBSERVICE_CLARIFY",
                    "trigger_condition": "用户仅提「抖音」且未说明开播或观看，且历史同时存在双子业务记录",
                    "action": "采用闭合式一步反问：明确询问「开直播推流（保上行）」还是「观看直播（保下行）」，避免开放式拖轮次",
                    "forbidden_boundary": "若用户已明确说出「带货推流/开播」或「刷视频/看直播」，禁止多余反问",
                }
            },
        ),
        # 对话预约后产生的顺畅单据印证（G4.2 ③）
        _make_ticket(uid, 5, _fmt_ts(base, 4, 19, 0), "douyin_live", "开直播推流", c_studio, 120, coop_mode="G4.2_③_先对话后单据印证", scope="晚间带货直播", kpi={"resolution": "1080P", "latency_ms": 30}),
        # 户外弱覆盖卡顿单据（U7.2/U7.3），沉淀劣化避错经验（含 5G 稳定覆盖禁用边界 3.3）
        _make_ticket(uid, 6, _fmt_ts(base, 6, 15, 0), "douyin_live", "开直播推流", c_edge, 40, scope="户外弱覆盖直播", run_status="stalling", passive_degradation=True, delay_ms=145.0, stalling_s=92.0, kpi={"resolution": "1080P", "latency_ms": 145}),
        _make_dialogue(
            uid, 7, _fmt_ts(base, 6, 15, 45), "explicit_correction", "临街咖啡厅临时工位",
            [{"role": "user", "content": "刚才户外 4G 弱覆盖硬推 1080P 卡死了，以后弱覆盖边缘环境推流主动降到 720P 保不掉线。"},
             {"role": "assistant", "content": "已记录：仅在 4G/弱覆盖边缘环境推流时建议降档至 720P 优先保流畅；5G 稳定覆盖下仍保持 1080P。"}],
            coop_mode="G4.2_②_异常单据触发对话", app="douyin_live", sub_service="开直播推流", scope="户外弱覆盖直播",
            kpi={"resolution": "720P", "latency_ms": 40},
            extra={
                "procedural_lesson": {
                    "strategy_id": "PROC_WEAK_COVERAGE_DOWNGRADE",
                    "trigger_condition": "用户处于 4G 或弱覆盖边缘环境且发起直播推流保障",
                    "action": "主动建议将画质从 1080P 降档至 720P，优先保障上行不卡顿不掉线",
                    "forbidden_boundary": "在 5G 稳定覆盖环境或用户明确要求 1080P 且网络良好时严禁套用此降档经验",
                }
            },
        ),
        # 噪声：纯日常闲聊（不入语义/程序记忆）
        _make_dialogue(
            uid, 8, _fmt_ts(base, 8, 11, 0), "chitchat_or_ood", "居家书房直播间",
            [{"role": "user", "content": "今天天气不错，顺便帮我写一段直播选品周报总结。"},
             {"role": "assistant", "content": "我主要负责移动网络应用体验保障，暂不支持查天气或写周报；如今晚直播或会议需要网络保障，直接告诉我应用和时间即可。"}],
            coop_mode="L4.5_纯闲聊1轮收口",
        ),
        # 后续正常 5G 直播间单据底流
        _make_ticket(uid, 9, _fmt_ts(base, 9, 19, 0), "douyin_live", "开直播推流", c_studio, 115, scope="晚间带货直播", kpi={"resolution": "1080P", "latency_ms": 30}),
        _make_ticket(uid, 10, _fmt_ts(base, 11, 19, 5), "douyin_live", "开直播推流", c_studio, 125, scope="晚间带货直播", kpi={"resolution": "1080P", "latency_ms": 30}),
        _make_ticket(uid, 11, _fmt_ts(base, 13, 12, 20), "douyin_live", "观看直播", c_studio, 30, scope="午间休闲刷直播", kpi={"resolution": "720P", "latency_ms": 60}),
    ]
    enriched, final_state, snapshots = _run_state_machine(uid, nodes, checkpoint_days=[6], base_dt=base)
    return {
        "persona_id": uid,
        "partition": "Held-out",
        "source_seed_id": seed["seed_id"],
        "profile": {
            "archetype": "电商主播",
            "package_tier": "标准档",
            "mos_baseline": PACKAGE_TIERS["标准档"],
            "location_mapping_hidden": {c_studio: "居家书房直播间", c_edge: "临街咖啡厅临时工位"},
        },
        "factor_plan": {
            "G1.1_time_span": "2周",
            "G1.2_event_scale": len(nodes),
            "G1.3_density": "均匀分布",
            "G2.2_topology": "主线+1条支线（主次支持）",
            "G2.3_trigger": "突发恶劣天气",
            "G2.4_outcome": "周期性复现",
            "G3.1_trend": "平稳保持",
            "G3.2_causal_chain": "1条完整闭环（澄清沉淀→复用）+ 避错禁用边界",
            "G4.1_ticket_ratio": f"{sum(1 for n in nodes if n['carrier']=='ticket')}/{len(nodes)}",
        },
        "stage_a_events": enriched,
        "multi_point_snapshots": snapshots,
        "final_gold_memory_state": final_state,
    }
