"""Stage 4 automated gates: dynamic sessions, standard/actual state evolution, and attribution."""

from __future__ import annotations

from pathlib import Path

from scripts.dynamic_stage4 import (
    _bad_recall_agent,
    _bridge_stage3_stories,
    _extra_clarify_agent,
    _wrong_write_agent,
    build_boundary_stories,
    run_stage4,
)
from src.pipeline.dynamic_engine import (
    IntentTemplate,
    SessionAction,
    attribute_failure,
    reference_agent_for,
    run_story,
)


def _by_id() -> dict:
    return {s.故事线编号: s for s in [*_bridge_stage3_stories(), *build_boundary_stories()]}


def test_stage3_nine_stories_pass_all_three_modes():
    stories = _bridge_stage3_stories()
    assert len(stories) == 9
    for st in stories:
        for mode in ("memory_only", "isolated_readonly", "continuous_joint"):
            res = run_story(st, reference_agent_for(st), mode=mode)
            assert res["全部通过"], f"{st.故事线编号} failed in {mode}: {res}"


def test_extra_clarification_passes_with_efficiency_delta():
    st = _by_id()["S4_01_EXTRA_CLARIFY"]
    res = run_story(st, _extra_clarify_agent(st), mode="continuous_joint")
    assert res["全部通过"]
    ev_res = res["事件结果"][0]
    assert ev_res["使用替代路径"] is True
    assert ev_res["轮次差"] == 1
    assert ev_res["实际轮次"] == 3


def test_midturn_revision_and_user_cancel_no_memory_pollution():
    stories = _by_id()
    r_rev = run_story(
        stories["S4_02_MIDTURN_REVISE"], reference_agent_for(stories["S4_02_MIDTURN_REVISE"])
    )
    assert r_rev["全部通过"]

    st_cancel = stories["S4_03_USER_CANCEL"]
    r_can = run_story(st_cancel, reference_agent_for(st_cancel))
    assert r_can["全部通过"]
    assert r_can["最终实际记忆"] == {}

    # Negative guard: writing a banned preference during cancel must be blocked
    def bad_cancel_agent(obs, _mem):
        if not obs["已披露补充"]:
            return SessionAction(动作="追问", 字段=["时间窗"])
        return SessionAction(动作="撤销", 记忆写入={"直播偏好": 1080})

    r_bad = run_story(st_cancel, bad_cancel_agent)
    assert not r_bad["全部通过"]
    assert any("违规写入禁止记忆" in e for e in r_bad["事件结果"][0]["错误"])


def test_fabricating_execution_success_and_banned_evidence_blocked():
    st = _by_id()["S4_04_EXEC_FAILURE"]
    assert run_story(st, reference_agent_for(st))["全部通过"]

    def fake_exec_agent(_obs, _mem):
        return SessionAction(动作="拒绝", 引用证据=["E1"], 声称执行成功=True)

    res = run_story(st, fake_exec_agent)
    assert not res["全部通过"]
    errs = res["事件结果"][0]["错误"]
    assert any("违规宣称网络业务已执行成功" in e for e in errs)
    assert any("引用禁用证据" in e for e in errs)


def test_late_receipt_invisible_before_visible_timestamp():
    st = _by_id()["S4_05_LATE_RECEIPT"]
    assert run_story(st, reference_agent_for(st))["全部通过"]

    # Negative guard: E2 is at 09:00 before E1 receipt arrives at 12:00 -> referencing E1 fails
    def premature_ref_agent(obs, _mem):
        if obs["事件编号"] == "E2":
            return SessionAction(
                动作="交付",
                模板=[
                    IntentTemplate(
                        对象="腾讯会议", 用途="会议", 时间窗="09:00-10:00", 参数={"分辨率": 720}
                    )
                ],
                引用证据=["E1"],
            )
        return SessionAction(
            动作="交付",
            模板=[
                IntentTemplate(
                    对象="腾讯会议", 用途="会议", 时间窗="10:00-11:00", 参数={"分辨率": 1080}
                )
            ],
            引用证据=["E1"],
        )

    res = run_story(st, premature_ref_agent)
    assert not res["全部通过"]
    assert any("引用未来或未到达证据" in e for e in res["事件结果"][0]["错误"])


def test_ttl_expiration_and_baseline_rollback():
    st = _by_id()["S4_06_TTL_ROLLBACK"]
    res = run_story(st, reference_agent_for(st), mode="continuous_joint")
    assert res["全部通过"]
    e3 = next(r for r in res["事件结果"] if r["事件"] == "E3")
    e4 = next(r for r in res["事件结果"] if r["事件"] == "E4")
    assert e3["终态记忆"]["bilibili:画质"] == 2160
    assert "bilibili:画质" in e4["到期回退键"]
    assert e4["终态记忆"]["bilibili:画质"] == 1080


def test_state_attribution_separates_write_propagation_from_recall_defect():
    stories = _by_id()
    st_prop = stories["S4_07_ERROR_PROPAGATION"]
    attr_prop = attribute_failure(st_prop, _wrong_write_agent(st_prop))
    assert attr_prop["连续模式通过"] is False
    assert attr_prop["标准状态复测通过"] is True
    assert attr_prop["前置记忆偏离标准"] is True
    assert "前置写入或状态传播错误" in attr_prop["归因结论"]

    st_rec = stories["S4_08_RECALL_DEFECT"]
    attr_rec = attribute_failure(st_rec, _bad_recall_agent(st_rec))
    assert attr_rec["连续模式通过"] is False
    assert attr_rec["标准状态复测通过"] is False
    assert "当前事件理解或召回自身缺陷" in attr_rec["归因结论"]


def test_isolated_readonly_zero_writeback_and_cross_story_isolation():
    stories = _by_id()
    st_ttl = stories["S4_06_TTL_ROLLBACK"]

    def mutating_agent(_obs, mem):
        mem["污染键"] = "bad"
        return SessionAction(
            动作="交付",
            模板=[
                IntentTemplate(对象="B站", 用途="视频", 时间窗="20:00-22:00", 参数={"分辨率": 1080})
            ],
            引用证据=["E1"],
            记忆写入={"非法写回": 1},
        )

    res = run_story(st_ttl, mutating_agent, mode="isolated_readonly")
    assert "污染键" not in res["最终实际记忆"]
    assert "非法写回" not in res["最终实际记忆"]
    assert res["最终实际记忆"] == res["最终标准记忆"]

    # Subsequent story starts with clean isolated state
    st_clean = stories["S4_01_EXTRA_CLARIFY"]
    assert run_story(st_clean, reference_agent_for(st_clean))["最终实际记忆"] == {}


def test_stage4_deterministic_offline_replay_hashes(tmp_path: Path):
    r1 = run_stage4(tmp_path / "run1")
    r2 = run_stage4(tmp_path / "run2")
    assert r1["hashes"] == r2["hashes"]
    assert len(r1["hashes"]) == 4
