"""End-to-end temporary generation, split/view isolation, and four-category negative interception tests."""

from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path
from unittest.mock import Mock

import pytest

from experiments.end_to_end_planning.verify_hierarchical import combinations as grid
from src.assessment_plan.factors import read
from src.assessment_plan.hierarchical_planner import stage1_storyline_skeleton
from src.assessment_plan.planner import plan
from src.assessment_plan.rule_review import facts, review
from src.assessment_plan.scene_routes import compose
from src.pipeline.capability_plan import validate_capability_plan
from src.pipeline.config import load_config
from src.pipeline.material_pool import DEFAULT_DOMAIN_PACK, validate_3gpp_opt1_payload
from src.pipeline.qc_gate import (
    FORBIDDEN_AGENT_VIEW_KEYS,
    validate_sample_deterministic,
    verify_reverse_data_to_memory,
)
from src.pipeline.rule_engine import BusinessRuleEngine
from src.pipeline.runner import run_pipeline
from tests.L2_tree_structure.test_tree_structure import INDEX, check_node


def _collect_nested_keys(obj: object, *, skip_dialogue_turns: bool = True) -> set[str]:
    keys: set[str] = set()
    if isinstance(obj, dict):
        for k, v in obj.items():
            key_str = str(k)
            keys.add(key_str)
            if skip_dialogue_turns and key_str == "dialogue_turns":
                continue
            keys |= _collect_nested_keys(v, skip_dialogue_turns=skip_dialogue_turns)
    elif isinstance(obj, list):
        for item in obj:
            keys |= _collect_nested_keys(item, skip_dialogue_turns=skip_dialogue_turns)
    return keys


def _run_temp_minimal_pipeline(tmp_path: Path, run_id: str) -> tuple[dict, Path, dict, BusinessRuleEngine]:
    runs_dir = tmp_path / "runs"
    dash_root = tmp_path / "lavish"
    res = run_pipeline(
        preset_path="configs/presets/minimal_20.json",
        cli_overrides=[
            f"paths.runs_dir={json.dumps(str(runs_dir))}",
            f"paths.dashboard_root={json.dumps(str(dash_root))}",
        ],
        dry_run=True,
        run_id=run_id,
    )
    run_dir = Path(res["run_dir"])
    cfg = json.loads((run_dir / "resolved_config.json").read_text(encoding="utf-8"))
    eng = BusinessRuleEngine(cfg["business_rules"])
    return res, run_dir, cfg, eng


def test_e2e_generation_and_export_split_isolation(tmp_path: Path) -> None:
    """端到端临时生成与导出分区隔离验证（Dev/Eval/Held-out 互斥 + Agent 视角零真值泄露 + 篡改拦截）。"""
    res, run_dir, _, _ = _run_temp_minimal_pipeline(tmp_path, "e2e_split_isolation")
    summary = res["summary"]
    assert summary["all_passed"] is True
    assert summary["total_users"] == 20
    assert summary["split_user_counts"] == {"Dev": 4, "Eval": 10, "Held-out": 6}
    assert summary["deterministic_errors"] == 0
    assert summary["reload_isolation_errors"] == 0

    splits = ("Dev", "Eval", "Held-out")
    gt_ids_by_split: dict[str, set[str]] = {}
    ai_ids_by_split: dict[str, set[str]] = {}
    sample_ai_record: dict | None = None

    for sp in splits:
        gt_rows = [
            json.loads(line)
            for line in (run_dir / "eval_ground_truth" / f"{sp}.jsonl").read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        ai_rows = [
            json.loads(line)
            for line in (run_dir / "agent_inputs" / f"{sp}.jsonl").read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        gt_ids_by_split[sp] = {r["persona_id"] for r in gt_rows}
        ai_ids_by_split[sp] = {r["persona_id"] for r in ai_rows}
        assert gt_ids_by_split[sp] == ai_ids_by_split[sp]
        for ai_row in ai_rows:
            if sample_ai_record is None:
                sample_ai_record = ai_row
            leaked = _collect_nested_keys(ai_row) & FORBIDDEN_AGENT_VIEW_KEYS
            assert leaked == set(), f"{sp} agent_inputs 泄露真值字段：{leaked}"
            if sp != "Held-out":
                for case in ai_row.get("stage_b_eval_cases", []):
                    assert not case.get("is_e4_heldout"), f"E4 Held-out 案例泄露至 {sp}"

    # Three splits must be pairwise disjoint and union to all 20 users
    assert gt_ids_by_split["Dev"].isdisjoint(gt_ids_by_split["Eval"])
    assert gt_ids_by_split["Dev"].isdisjoint(gt_ids_by_split["Held-out"])
    assert gt_ids_by_split["Eval"].isdisjoint(gt_ids_by_split["Held-out"])
    assert len(set().union(*gt_ids_by_split.values())) == 20

    # Tamper negative: injecting a forbidden GT key into an agent_input record must be caught
    assert sample_ai_record is not None
    tampered_ai = deepcopy(sample_ai_record)
    tampered_ai["final_gold_memory_state"] = {"leaked": True}
    assert "final_gold_memory_state" in (_collect_nested_keys(tampered_ai) & FORBIDDEN_AGENT_VIEW_KEYS)


def test_negative_null_and_empty_inputs(tmp_path: Path) -> None:
    """空值负例：空对话轮次、3GPP 表单空白字段、空场景列表/空应用标识均必须被拦截。"""
    _, run_dir, cfg, eng = _run_temp_minimal_pipeline(tmp_path, "neg_null")
    first_gt = json.loads(
        (run_dir / "eval_ground_truth" / "Dev.jsonl").read_text(encoding="utf-8").splitlines()[0]
    )

    # 1. Empty dialogue_turns intercepted by deterministic QC
    bad_empty_dialogue = deepcopy(first_gt)
    dlg_ev = next(e for e in bad_empty_dialogue["stage_a_events"] if e["carrier"] == "dialogue")
    dlg_ev["dialogue_turns"] = []
    qc_res = validate_sample_deterministic(bad_empty_dialogue, cfg, eng)
    assert any("EMPTY_DIALOGUE_TURNS" in err for err in qc_res["errors"])

    # 2. Blank 3GPP Option-1 field intercepted by payload validator
    form = DEFAULT_DOMAIN_PACK.build_3gpp_opt1_form(
        intent_id="INT-NEG-NULL",
        intent_type="体验保障申请",
        intent_description="会议保障",
        target_object="腾讯会议",
        constraint="2026-07-24 10:00-11:00",
        target="分辨率1080P",
    )
    form["Constraint"] = "   "
    assert any("empty_values" in err for err in validate_3gpp_opt1_payload(json.dumps(form, ensure_ascii=False)))

    # 3. Empty scene list and empty app identifier intercepted by scene_routes.compose
    with pytest.raises(ValueError):
        compose([])
    with pytest.raises(ValueError):
        compose([{"大场景": "意图生成体验保障", "应用标识": "", "子业务类型": "会议", "时间": {"时段": "上午"}, "参数": {"目标": "流畅"}}])


def test_negative_type_errors(tmp_path: Path) -> None:
    """类型负例：布尔字段传字符串、3GPP 表单传数组、因子树上下限传浮点、比例越界均必须被拦截。"""
    # 1. Non-boolean judgment field in blind review -> rejected as 审核失败，待人工复核
    client = Mock()
    client.call_json_sync.return_value = {
        "content": {"场景合理": "是", "证据充分": True, "依据": "x", "反例": "y", "建议": "z"}
    }
    res = review(facts(next(grid())), {"passed": True, "errors": []}, client, "主审")
    assert res["状态"] == "审核失败，待人工复核"

    # 2. Non-object JSON list in Stage A 3GPP Option-1 dialogue -> intercepted by reverse QC
    bad_sample = {
        "stage_a_events": [
            {
                "node_id": "neg_type_1",
                "carrier": "dialogue",
                "input_modality": "semi_structured_3gpp_opt1",
                "dialogue_turns": [{"role": "user", "content": '["not", "an", "object"]'}],
            }
        ],
        "final_gold_memory_state": {},
    }
    assert any("STAGE_A_OPT1_NOT_OBJECT" in err for err in verify_reverse_data_to_memory(bad_sample))

    # 3. Float bound in factor tree node -> intercepted by check_node
    node = deepcopy(INDEX["故事线 / 时间轴 / 历史范围"])
    node["下限"] = 1.5
    with pytest.raises(AssertionError, match="数量越界"):
        check_node(node, ["故事线", "时间轴"])

    # 4. Out-of-range ratio in planner -> intercepted by ValueError
    job = read("assessment_plan/example.json")
    job["capacity"]["ratio"] = 1.5
    with pytest.raises(ValueError):
        plan(job)


def test_negative_temporal_violations(tmp_path: Path) -> None:
    """时序负例：Stage A 时间倒流、同应用单据时间窗重叠、不可行压缩跨度均必须被拦截。"""
    _, run_dir, cfg, eng = _run_temp_minimal_pipeline(tmp_path, "neg_time")
    first_gt = json.loads(
        (run_dir / "eval_ground_truth" / "Dev.jsonl").read_text(encoding="utf-8").splitlines()[0]
    )

    # 1. Non-monotonic Stage A timestamp
    bad_order = deepcopy(first_gt)
    assert len(bad_order["stage_a_events"]) >= 2
    bad_order["stage_a_events"][1]["timestamp"] = "2020-01-01 00:00:00"
    res_order = validate_sample_deterministic(bad_order, cfg, eng)
    assert any("NON_MONOTONIC_STAGE_A" in err for err in res_order["errors"])

    # 2. Same-app ticket time window overlap
    bad_overlap = deepcopy(first_gt)
    tickets = [e for e in bad_overlap["stage_a_events"] if e["carrier"] == "ticket"]
    assert len(tickets) >= 2
    t0, t1 = tickets[0], tickets[1]
    t1["app"] = t0["app"]
    t1["ticket_payload"]["app_id"] = t0["ticket_payload"].get("app_id", t0["app"])
    t1["ticket_payload"]["start_time"] = t0["ticket_payload"]["start_time"]
    res_overlap = validate_sample_deterministic(bad_overlap, cfg, eng)
    assert any("STAGE_A_TICKET_OVERLAP" in err for err in res_overlap["errors"])

    # 3. Impossible 1-day span for monthly cadence -> rejected by stage1_storyline_skeleton
    spec = next(grid())
    spec["storyline"].update(period="月", main_repeats=4, span_days=1)
    spec["capacity"]["days"] = 1
    _, errs = stage1_storyline_skeleton(spec, spec["profile"], spec["capacity"])
    assert errs, "1 天跨度排 4 次月周期必须被时序预检拦截"


def test_negative_business_mismatches(tmp_path: Path) -> None:
    """业务错配负例：晚间娱乐混入非娱乐/白天、语音通话错配分辨率、应用错配子业务、未知能力域均必须被拦截。"""
    _, run_dir, cfg, eng = _run_temp_minimal_pipeline(tmp_path, "neg_biz")
    first_gt = json.loads(
        (run_dir / "eval_ground_truth" / "Dev.jsonl").read_text(encoding="utf-8").splitlines()[0]
    )

    # 1. Evening entertainment scope given non-entertainment app & morning hour
    bad_evening = deepcopy(first_gt)
    t_ev = next(e for e in bad_evening["stage_a_events"] if e["carrier"] == "ticket")
    t_ev["scope"] = "晚间固定娱乐"
    t_ev["app"] = "tencentmeeting"
    t_ev["timestamp"] = t_ev["timestamp"][:11] + "10:00:00"
    res_ev = validate_sample_deterministic(bad_evening, cfg, eng)
    assert any("EVENING_SCOPE_NON_ENTERTAINMENT" in err for err in res_ev["errors"])
    assert any("EVENING_SCOPE_BAD_HOUR" in err for err in res_ev["errors"])

    # 2. Voice call mismatched with resolution parameter -> planner rejects
    voice_job = {
        "profile": {"pool": "regular"},
        "capacity": {"events": 40, "days": 400, "requests": 2, "ratio": 0.5},
        "grids": [{
            "目标应用": ["weixin_voip"],
            "子业务类型": ["语音通话"],
            "交互模式": ["I1.1"],
            "P2": ["P2_002"],
            "P3": ["P3_003"],
            "参数类型": ["分辨率"],
            "业务数量": ["单业务"],
        }],
    }
    assert plan(voice_job)["result"] is None

    # 3. Meeting app mismatched with live-streaming sub-service -> planner rejects
    app_mismatch_job = read("assessment_plan/example.json")
    app_mismatch_job["grids"][0]["子业务类型"] = ["开直播"]
    assert plan(app_mismatch_job)["result"] is None

    # 4. Unknown domain in capability plan DAG -> capability validator intercepts
    cap_reg = load_config()["capability_registry"]
    bad_cap_plan = {
        "schema_version": "1.0",
        "plan_type": "single_capability",
        "domains_involved": ["unknown_domain"],
        "steps": [
            {
                "step_id": "s1",
                "domain": "unknown_domain",
                "capability_id": "unknown_domain.op",
                "execution_mode": "single",
                "depends_on": [],
                "params": {},
            }
        ],
    }
    assert any("CAP_STEP_UNKNOWN_DOMAIN" in err for err in validate_capability_plan(bad_cap_plan, cap_reg))
