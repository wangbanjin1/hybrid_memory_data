"""Contracts for the four-block router, evidence checks and blind review."""
from copy import deepcopy
from itertools import product
import json
from unittest.mock import Mock

import pytest

from experiments.end_to_end_planning.verify_hierarchical import combinations
from experiments.end_to_end_planning.review_grid import audit
from src.assessment_plan.hierarchical_planner import (
    plan_hierarchical_sample, validate_hierarchical_sample, stage1_storyline_skeleton,
)
from src.assessment_plan.rule_review import evidence_gaps, facts, prompt, review
from src.assessment_plan.scene_routes import ASSURANCE, active_fields, compose, domains


@pytest.mark.parametrize("spec", list(combinations()), ids=lambda s: s["sample_id"])
def test_grid(spec):
    original = deepcopy(spec)
    s = spec["storyline"]
    changes = s["change_term"] != "保持"
    low = s["main_repeats"] < (5 if s["period"] == "无固定周期" else 4)
    ticket = s["evidence_source"] == "仅单据"
    record = audit(spec)
    assert spec == original
    assert record["原目标通过"] == (not changes or not (low or ticket))
    assert record["规则"] == record["缺口"]
    assert len(record["规则"]) == (int(low) + int(ticket) if changes else 0)
    assert record["状态"] == "待盲审"
    assert record["对照通过"] and record["对照入选"]
    assert record["请求缺额"] == int(ticket and not s["has_side_track"] and
                              (s["period"] == "无固定周期" or s["main_repeats"] == 1))
    assert ("反事实" in record["处理"]) == (not record["原目标通过"])


@pytest.mark.parametrize("activity,h", [("short", 4), ("medium", 5), ("long", 7)])
@pytest.mark.parametrize("period", ["日", "周", "月", "无固定周期"])
@pytest.mark.parametrize("delta", [-1, 0, 1])
@pytest.mark.parametrize("source", ["仅单据", "对话与单据"])
def test_thresholds(activity, h, period, delta, source):
    s = next(combinations())
    s["profile"]["activity"] = activity
    s["capacity"]["days"] = 500
    s["storyline"].update(period=period, main_repeats=(h if period=="无固定周期" else 4)+delta,
                           change_mode="明确修改", change_term="长期", evidence_source=source,
                           span_days=500)
    _, errors = stage1_storyline_skeleton(s, s["profile"], s["capacity"])
    assert errors == evidence_gaps(facts(s))
    assert len(errors) == int(delta < 0) + int(source=="仅单据")


def item(name=ASSURANCE):
    return {"大场景":name,"应用标识":"示例应用","子业务类型":"示例用途","时间":{"时段":"上午"},"参数":{"目标":"流畅"}}


@pytest.mark.parametrize("first,second", list(product(domains(), repeat=2)))
def test_domain_pairs(first,second):
    rows=[item(first),item(second)]
    result=compose(rows,preview=True)
    assert result["关系"]["场景跨度"] == ("同大场景多业务" if first==second else "跨大场景多业务")
    assert result["含预留场景"] == (first!=ASSURANCE or second!=ASSURANCE)
    if result["含预留场景"]:
        with pytest.raises(ValueError,match="预留"): compose(rows)
    else:
        assert compose(rows)==result


@pytest.mark.parametrize("time_mode",["直接指定","相对调整"])
@pytest.mark.parametrize("param",["未指定","绝对赋值","增量调整","相对比例调整","档位调整"])
@pytest.mark.parametrize("count",[0,1,2,5])
def test_gates(time_mode,param,count):
    if (param=="未指定") != (count==0):
        with pytest.raises(ValueError):active_fields(time_mode,param,count)
        return
    fields=active_fields(time_mode,param,count)
    assert ("时间调整方式" in fields)==(time_mode=="相对调整")
    assert ("参数参考基准" in fields)==(param not in ["绝对赋值","未指定"])
    assert ("多指标关系" in fields)==(count>1)


@pytest.mark.parametrize("field",["参数","时间"])
def test_share(field):
    a=item();b=item();c=item()
    assert compose([a])["关系"]=={}
    assert compose([a,b])["关系"]["业务×"+field]=="独立"
    a[field+"组"]=b[field+"组"]="共享组"
    assert compose([a,b])["关系"]["业务×"+field]=="共享"
    assert compose([a,b,c])["关系"]["业务×"+field]=="部分共享"
    b[field]={}
    with pytest.raises(ValueError,match="冲突"):compose([a,b])


@pytest.mark.parametrize("bad",[[],[item("不存在")],[item()|{"应用标识":""}],
    [item()|{"参数组":""}],[item()|{"时间调整方式":"提前"}],[item()|{"参数参考基准":"历史实测值"}]])
def test_malformed(bad):
    with pytest.raises(ValueError):compose(bad)


@pytest.mark.parametrize("field",["任务数","关系","任务实例","涉及场景","含预留场景","全部"])
def test_tamper(field):
    spec=next(combinations())
    x=plan_hierarchical_sample(spec)
    scene=next(r["business_scene"] for r in x["eval_samples"]["independent_requests"]
               if r["business_scene"]["任务规划"]["任务数"]==2)
    assert scene["任务规划"]["关系"]["业务×时间"]=="共享"
    assert scene["任务规划"]["关系"]["业务×参数"]=="独立"
    if field=="全部":del scene["任务规划"]
    else:scene["任务规划"][field]=None
    assert not validate_hierarchical_sample(x)["passed"]


def answer(ok):
    return {"content":{"场景合理":True,"证据充分":ok,"依据":"观察","反例":"对照","建议":"复核"}}


@pytest.mark.parametrize("passed,ok",list(product([True,False],repeat=2)))
def test_blind(passed,ok):
    row=facts(next(combinations()))
    validation={"passed":passed,"errors":[] if passed else ["机密判定"]}
    client=Mock()
    client.call_json_sync.side_effect=[answer(ok),answer(True)]
    record=review(row,validation,client,"主审","复核")
    prompts=client.call_json_sync.call_args_list
    assert len(prompts)==1+int(passed!=ok)
    assert json.loads(prompts[0].kwargs["user"])=={"事实":row}
    assert prompts[0].kwargs["bypass_cache"]
    assert "机密判定" not in prompts[0].kwargs["user"]
    if passed!=ok:
        assert prompts[1].kwargs["model"]=="复核"
        assert record["状态"] in ("潜在漏判","潜在误杀")
    assert validation["passed"]==passed


@pytest.mark.parametrize("bad",[{},None,{"content":[]},{"content":{"场景合理":"是"}},TimeoutError()])
def test_no_silent_pass(bad):
    c=Mock()
    c.call_json_sync.side_effect=[bad]
    result=review(facts(next(combinations())),{"passed":True,"errors":[]},c,"主审")
    assert result["状态"]=="审核失败，待人工复核"


def test_no_model_leakage():
    spec=next(combinations())
    spec.update(sample_id="不可泄露", answer="不可泄露",validation="不可泄露")
    assert "不可泄露" not in prompt(facts(spec))[1]
    with pytest.raises(ValueError):review(facts(spec),{"errors":[]},Mock(),"同一模型","同一模型")


def test_counterfactuals_add_no_new_conditions():
    unchanged, rejected = set(), []
    for spec in combinations():
        s = spec["storyline"]
        key = (s["period"], s["main_repeats"], s["has_side_track"], s["evidence_source"])
        if s["change_term"] == "保持":
            unchanged.add(key)
        elif evidence_gaps(facts(spec)):
            rejected.append(key)
    assert len(rejected) == 68
    assert len(set(rejected)) == 34
    assert set(rejected) <= unchanged


def test_relative_time_is_local():
    base = item()
    shifted = dict(base, 时间方式="相对调整", 时间参考基准="上次保障", 时间调整方式="提前")
    tasks = compose([base, shifted])["任务实例"]
    assert tasks[0]["激活字段"] == []
    assert tasks[1]["激活字段"] == ["时间参考基准", "时间调整方式"]
    tasks[1]["时间"].clear()
    assert tasks[0]["时间"] == base["时间"] == {"时段":"上午"}


def test_conflicting_review_does_not_release():
    client = Mock()
    bad = answer(True)
    bad["content"]["场景合理"] = False
    client.call_json_sync.side_effect = [bad, answer(False)]
    verdict = {"passed":False, "errors":["证据不足"]}
    result = review(facts(next(combinations())), verdict, client, "主审", "复核")
    assert result["状态"] == "判断矛盾，待复核"
    assert result["复核"]["证据充分"] is False
    assert not verdict["passed"]

