"""L7 Sample Semantics contracts: differential blind review, no silent pass, anti-leakage, and conflict handling."""

from __future__ import annotations

import json
from itertools import product
from unittest.mock import Mock

import pytest

from experiments.end_to_end_planning.verify_hierarchical import combinations
from src.assessment_plan.rule_review import facts, prompt, review


def answer(ok):
    return {"content": {"场景合理": True, "证据充分": ok, "依据": "观察", "反例": "对照", "建议": "复核"}}


@pytest.mark.parametrize("passed,ok", list(product([True, False], repeat=2)))
def test_blind(passed, ok):
    row = facts(next(combinations()))
    validation = {"passed": passed, "errors": [] if passed else ["机密判定"]}
    client = Mock()
    client.call_json_sync.side_effect = [answer(ok), answer(True)]
    record = review(row, validation, client, "主审", "复核")
    prompts = client.call_json_sync.call_args_list
    assert len(prompts) == 1 + int(passed != ok)
    assert json.loads(prompts[0].kwargs["user"]) == {"事实": row}
    assert prompts[0].kwargs["bypass_cache"]
    assert "机密判定" not in prompts[0].kwargs["user"]
    if passed != ok:
        assert prompts[1].kwargs["model"] == "复核"
        assert record["状态"] in ("潜在漏判", "潜在误杀")
    assert validation["passed"] == passed


@pytest.mark.parametrize("bad", [{}, None, {"content": []}, {"content": {"场景合理": "是"}}, TimeoutError()])
def test_no_silent_pass(bad):
    c = Mock()
    c.call_json_sync.side_effect = [bad]
    result = review(facts(next(combinations())), {"passed": True, "errors": []}, c, "主审")
    assert result["状态"] == "审核失败，待人工复核"


def test_no_model_leakage():
    spec = next(combinations())
    spec.update(sample_id="不可泄露", answer="不可泄露", validation="不可泄露")
    assert "不可泄露" not in prompt(facts(spec))[1]
    with pytest.raises(ValueError):
        review(facts(spec), {"errors": []}, Mock(), "同一模型", "同一模型")


def test_conflicting_review_does_not_release():
    client = Mock()
    bad = answer(True)
    bad["content"]["场景合理"] = False
    client.call_json_sync.side_effect = [bad, answer(False)]
    verdict = {"passed": False, "errors": ["证据不足"]}
    result = review(facts(next(combinations())), verdict, client, "主审", "复核")
    assert result["状态"] == "判断矛盾，待复核"
    assert result["复核"]["证据充分"] is False
    assert not verdict["passed"]
