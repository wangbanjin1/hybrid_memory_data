"""Rolling requests must earn coverage through real, scoped procedural evidence."""
from copy import deepcopy

from src.pipeline.rolling_adapter import adapt_route
from src.pipeline.rolling_diversity import TASKS, proposals, similarity
from src.pipeline.rolling_procedures import PROCEDURES, ROUTE, STOP, validate_procedure
from src.pipeline.rolling_qc import run_gate1_deterministic
from src.pipeline.evidence_consistency import audit_case


def test_proposals_realize_both_procedures_without_changing_task_tags():
    pool = list(proposals(42, 100, {}))
    assert [s.fingerprint for s in pool] == [s.fingerprint for s in proposals(42, 100, {})]
    for task in PROCEDURES:
        candidates = [s for s in pool if s.tasks & (1 << TASKS.index(task))]
        assert len({s.plan["f"]["目标应用"] for s in candidates}) > 1
        for count in (0, 1):
            row = adapt_route(candidates[count], "R101", "test", task_counts={task: count}, max_cases=1)
            case = row["stage_b_eval_cases"][0]
            assert case["task_id"] == task and case["task_origin"] == "规划命中"
            assert case["expected_interaction_mode"] == "I1.3"
            assert audit_case(row, case)["结论"] == "结构检查通过"
            assert run_gate1_deterministic([row])["passed"]
            broken = deepcopy(case)
            if task == ROUTE:
                assert case["read_only_sources_needed"] == [["rag_rules"], ["user_packages"]][count]
                broken["read_only_sources_needed"] = ["user_packages", "rag_rules"]
            else:
                broken["gold_intent_template"]["expected_strategy_applied"] = STOP + "_R101"
                old = next(e for e in row["stage_a_events"] if e.get("procedural_lesson"))
                assert old["node_id"] in case["forbidden_evidence_node_ids"]
                old["memory_events"] = []
                assert validate_procedure(row, case)
            assert validate_procedure(row, broken)


def test_nearest_neighbor_penalizes_clones():
    assert similarity(0b111, []) == 0
    assert similarity(0b111, [0b111, 0b001]) == 1
    assert similarity(0b111, [0b101, 0b001]) == 2 / 3
