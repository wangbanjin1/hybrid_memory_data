from itertools import product

from experiments.end_to_end_planning.run_hierarchical_demo import FLAGSHIP_SPEC
from experiments.end_to_end_planning.static_space import catalogue, experiment
from src.assessment_plan.hierarchical_planner import plan_hierarchical_sample


def test_static_factors_and_live_cases():
    factors = catalogue()
    assert [len(d["children"]) for d in factors] == [4, 4, 2, 5]
    assert [c["name"] for c in factors[1]["children"]] == [
        "业务与应用",
        "时间",
        "任务/工具参数",
        "业务约束",
    ]
    assert all(x["name"] != "初始状态" for x in factors[0]["children"])
    sample = plan_hierarchical_sample(FLAGSHIP_SPEC)
    cases = experiment(FLAGSHIP_SPEC, sample)
    values = {tuple(c["values"]) for c in cases}
    assert len(values) == len(cases) == 24
    assert values == set(product(*(set(axis) for axis in zip(*values))))
    assert sum(c["valid"] for c in cases) == 16
    assert sum(bool(c["decision"]) for c in cases) == 6
    current = [c for c in cases if c["current"]]
    assert {c["slot"] for c in current} == {2, 3}
    assert all(c["decision"] in sample["stage3_matching_selection"]["decisions"] for c in current)
    assert all(c["reasons"] for c in cases if not c["decision"])

    for c in cases:
        assert bool(c["trace"]) == c["valid"]
        if c["valid"]:
            trace = c["trace"]
            assert bool(trace["interaction"]) == bool(c["decision"])
            assert all(e["target_biz"].replace(" · ", "").startswith(c["values"][1])
                       for e in trace["events"] if e["track_role"] == "主线")
            if c["decision"]:
                assert set(c["decision"]["evidence_nodes"]) <= {e["seq"] for e in trace["events"]}


def test_expanded_cases_and_boundary():
    sample = plan_hierarchical_sample(FLAGSHIP_SPEC)
    rows = experiment(FLAGSHIP_SPEC, sample, expanded=True, vary_side=True)
    assert len(rows) == len({tuple(c["values"]) for c in rows}) == 432
    assert all(c["plan"] == sample for c in rows if c["current"])
    for c in rows:
        count, app, mode, expression, term, period, side = c["values"]
        if count == "3 次" and term != "保持":
            assert not c["valid"] and c["plan"] is None and c["reasons"]
            continue
        assert c["valid"]
        result = c["plan"]
        assert result["stage1_storyline"]["事件关系"]["主线周期粒度"] == period
        assert result["stage1_storyline"]["时间轴"]["规划跨度天数"] == (180 if period == "月" else 35)
        assert result["stage2_history_tracks"][1]["template"]["app_cn"] == (
            "抖音" if side == "抖音直播" else "百度网盘"
        )
        selected = result["stage3_matching_selection"]
        assert all(d["id"] in next(m for m in selected["slot_matches"]
                   if m["slot_no"] == d["slot_no"])["feasible_ids"] for d in selected["decisions"])
        if count == "3 次":
            assert not c["decision"]
            assert result["eval_samples"]["memory_state_checks"]

def test_session_scopes_and_turn_independence():
    from copy import deepcopy
    from src.assessment_plan.hierarchical_planner import validate_hierarchical_sample

    spec = deepcopy(FLAGSHIP_SPEC)
    spec["history_sessions"] = {
        "TRACK_MAIN:1": {"mode": "I2.1", "expressions": [{"P1": "P1_004"}, {"P4": "P4_004"}]},
        "TRACK_SIDE:1": {"mode": "I1.1", "expressions": [{"P4": "P4_005"}]},
    }
    req = spec["candidate_request_slots"][-1]
    req["expression"] = {"P1": "P1_004"}
    req["followup_expression"] = {"P4": "P4_004"}
    plan = plan_hierarchical_sample(spec)
    assert plan["validation"]["passed"]
    main, side = [e["interaction"] for e in plan["stage4_history_events"]
                  if e["interaction"]][:2]
    assert side["交互轮数"] == "单轮"
    assert "近义替换" in side["轮次明细"][0]["五槽位表达"]["句式修饰"]
    followup = next(r["interaction"] for r in plan["eval_samples"]["independent_requests"]
                    if r["slot_no"] == 5)
    for interaction in (main, followup):
        first, second = [t["五槽位表达"] for t in interaction["轮次明细"]]
        assert "P1_004" in first["话语铺垫"] and "P1_000" in second["话语铺垫"]
        assert "P4_004" in second["句式修饰"] and "P4_000" in first["句式修饰"]
    assert plan["stage4_memory_truth"]["final_by_track"] == (
        plan_hierarchical_sample(FLAGSHIP_SPEC)["stage4_memory_truth"]["final_by_track"]
    )
    main["轮次明细"].pop()
    assert not validate_hierarchical_sample(plan)["passed"]
    spec["history_sessions"]["TRACK_MAIN:2"] = {}
    assert "仅有单据" in str(plan_hierarchical_sample(spec)["validation"]["errors"])
