"""因子变更定位与基线保护。仅使用临时目录。"""
import pytest
from scripts import usage_release as release
from src.assessment_plan.evidence_paths import FREQ_BRANCHES, REP


def test_booking_date_preserves_historical_reference():
    from scripts.publish_rebuilt import align_booking_day
    text = "明天准备用腾讯会议会议，帮我按02月28日那天的记录重新预约一单网络保障。"
    assert align_booking_day(text, {"day_word": "今天", "reference_date": "02月28日"}) == (
        "今天准备用腾讯会议开会，帮我按02月28日那天的记录重新预约一单网络保障。"
    )
    assert align_booking_day(text, {}) == text


def test_dynamic_case_exports_executable_steps():
    from scripts.publish_dynamic_batch5_to_studio import _to_stage_b_case
    from src.pipeline.capability_plan import validate_capability_plan
    event = dict(类型="当前会话", 编号="E1", 子线="主线", 评测能力=["意图理解"],
                 输入形态="自然语言", 内容="请保障视频会议", 参考轮次=1, 参考对话=[],
                 发生时刻="2026-12-28T10:00:00+08:00",
                 参考动作=[dict(动作="交付", 引用证据=[], 模板=[dict(app="tencentmeeting",
                              business_id="meeting", 用途="会议", 对象="腾讯会议")])])
    case = _to_stage_b_case("demo", {"事件": [event]}, event, [])
    plan = case["capability_plan"]
    assert plan["abilities"] == event["评测能力"]
    assert plan["steps"][0]["params"]["app"] == "tencentmeeting"
    assert not validate_capability_plan(plan)


@pytest.mark.parametrize("prefix", FREQ_BRANCHES)
def test_old_repeat_path(prefix):
    suffix = " / 刚达门槛 / 重复关系 / 同配置"
    target = REP + suffix
    before = {"节点": {prefix: "p", target: "v1"}}
    after = {"节点": {prefix: "p", target: "v2"}}
    assert release.affected(before, after, [prefix+" / 有效重复次数"+suffix]) == [target]


def test_unknown_path_cannot_pass_silently():
    ref = {"节点": {}}
    assert release.affected(ref, ref, ["不存在的路径"]) == ["未知路径 不存在的路径"]


def test_sibling_prefix_is_not_a_parent():
    before = {"节点": {"应用": 1, "应用名": 1}}
    after = {"节点": {"应用": 2, "应用名": 1}}
    assert not release.affected(before, after, ["应用名"])


def test_empty_or_incomplete_batch_never_gets_stamped(tmp_path):
    folder = tmp_path / "batch_demo"
    release.dump(folder / "user_plans.json", [])
    with pytest.raises(ValueError, match="缺少基线"):
        release.audit(tmp_path)
    with pytest.raises(ValueError, match="总数异常"):
        release.audit(tmp_path, stamp=True)
    assert not (folder / "usage_revision.json").exists()


def test_reinitialization_and_report_overwrite_blocked(tmp_path):
    folder = tmp_path / "batch_demo"
    release.dump(folder / "user_plans.json", [])
    stamp = folder / "usage_revision.json"
    release.dump(stamp, {"节点": {}})
    original = stamp.read_bytes()
    with pytest.raises(ValueError, match="禁止覆盖"):
        release.audit(tmp_path, stamp=True)
    with pytest.raises(ValueError, match="报告不能写入"):
        release.audit(tmp_path, report=stamp)
    assert stamp.read_bytes() == original
