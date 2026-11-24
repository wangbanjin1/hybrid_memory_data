"""Table 5 E1.2 automated deterministic QC gate for V2 dataset."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from src.v2.memory_state_machine import apply_node_to_memory, init_cold_memory_state
from src.v2.vocab import DIALOGUE_MANDATORY_ROLES, NOISE_ROLES, VENUE_POOL


def validate_sample(sample: dict[str, Any]) -> dict[str, Any]:
    """对单个用户样本执行 6 项确定性硬校验，任何一项不通过即标记失败原因。"""
    errors: list[str] = []
    uid = sample["persona_id"]
    events = sample["stage_a_events"]

    # 1) G4.1 后台网元单据占比必须 > 50%（推荐 70%~100%）
    n_ticket = sum(1 for e in events if e["carrier"] == "ticket")
    ticket_ratio = n_ticket / max(len(events), 1)
    if ticket_ratio < 0.65:
        errors.append(f"G4.1_TICKET_RATIO_LOW: {ticket_ratio:.2%} < 65%")

    # 2) 载体合法性：显式规则/纠错/撤销/咨询/闲聊强制为 dialogue
    for e in events:
        if e["role"] in DIALOGUE_MANDATORY_ROLES and e["carrier"] != "dialogue":
            errors.append(f"CARRIER_VIOLATION: {e['node_id']} role={e['role']} assigned to {e['carrier']}")

    # 3) U6.2 位置物理隔离 & 禁止用户话术出现后台内部术语（如 MOS、46000 基站编码）
    for e in events:
        if e["carrier"] == "ticket":
            payload_str = str(e.get("ticket_payload", {}))
            if any(v in payload_str for v in VENUE_POOL):
                errors.append(f"U6.2_LEAK_VENUE_IN_TICKET: {e['node_id']}")
        else:
            turns_str = str(e.get("dialogue_turns", []))
            if "46000" in turns_str:
                errors.append(f"U6.2_LEAK_CELL_IN_DIALOGUE: {e['node_id']}")
            for t in e.get("dialogue_turns", []):
                if t.get("role") == "user" and "mos" in t.get("content", "").lower():
                    errors.append(f"USER_JARGON_MOS_LEAK: {e['node_id']}")

    # 4) U8.5 噪声前后语义记忆与程序记忆快照严格不变
    state = init_cold_memory_state()
    for e in events:
        after, _ = apply_node_to_memory(state, e)
        if e["role"] in NOISE_ROLES:
            if state["semantic_memory"] != after["semantic_memory"]:
                errors.append(f"U8.5_NOISE_POLLUTED_SEMANTIC: {e['node_id']}")
            if state["procedural_memory"] != after["procedural_memory"]:
                errors.append(f"U8.5_NOISE_POLLUTED_PROCEDURAL: {e['node_id']}")
        state = after

    # 5) 测试探针时间算术自洽（end - start == duration）、防内部术语泄露与防盲猜检查
    for case in sample.get("stage_b_eval_cases", []):
        if "mos" in (case.get("user_turn1") or "").lower():
            errors.append(f"USER_JARGON_MOS_LEAK_PROBE: {case['case_id']}")
        tpl = case.get("gold_intent_template") or {}
        st, et, dur = tpl.get("start_time"), tpl.get("end_time"), tpl.get("duration_min")
        if st and et and dur is not None:
            t1 = datetime.strptime(st, "%H:%M")
            t2 = datetime.strptime(et, "%H:%M")
            diff = int((t2 - t1).total_seconds() // 60)
            if diff != dur:
                errors.append(f"TIME_ARITHMETIC_MISMATCH: {case['case_id']} {st}-{et} != {dur}m")
        if case.get("expected_interaction_mode", "").startswith(("I2.", "I3.")):
            if not case.get("user_simulator_spec"):
                errors.append(f"MISSING_USER_SIMULATOR_SPEC: {case['case_id']}")

    return {
        "persona_id": uid,
        "partition": sample["partition"],
        "passed": len(errors) == 0,
        "ticket_ratio": round(ticket_ratio, 3),
        "stage_a_count": len(events),
        "stage_b_count": len(sample.get("stage_b_eval_cases", [])),
        "error_count": len(errors),
        "errors": errors,
    }
