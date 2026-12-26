"""Replay the follow-up offline using the saved aggregate benchmark counters."""
from collections import Counter

from scripts import factor_followup as f


def saved():
    return f.read(f.DEST/"补充结果.json")


def test_exact_scope_and_levels():
    original=f.read(f.DEST/"结果.json")["终端"]
    expected={r["路径"] for r in original if r["外部等级"]=="证据不足" and not r["补充核验"]}
    result=saved()
    current=f.classify(original,result)
    assert current==result["逐项"]
    assert len(expected)==len(current)==354
    assert {r["路径"] for r in current}==expected<=set(f.LEAVES)
    assert Counter(r["层次"] for r in current)=={"局部核验":89,"条件推导":132,"待实测对照":133}
    assert all(r["结论"]=="待验证" for r in current if r["层次"]=="待实测对照")


def test_source_identity_and_contrasting_tasks():
    checks=f.real_checks()
    assert checks==saved()["程序"]
    assert len(checks["历史方法"])==6
    for group in checks["写入"].values():
        assert group["固定画质"]==group["交替画质"]
        assert group["重复来源"]==[1,False]
        assert not group["任务接受不同配置"]


def test_catalog():
    result=f.catalog()
    assert result==saved()["目录"]
    assert sum(result["组合"].values())==result["应用数"]*result["用途数"]==110
    assert result["关系"]["同类业务"]+result["关系"]["不同类别业务"]==120


def test_counterexamples_are_counted():
    groups=f.finite()
    assert groups==saved()["枚举"]
    assert sum(groups["背景事件分布"].values())==35
    assert groups["背景事件分布"]["未归类"]==18
    assert groups["周期缺失"]["混合"]==9
    assert groups["时间合法性"]["零时长"]==24*23
    assert f.models()==saved()["参考模型"]


def test_legacy_comparison():
    result=saved()
    scans=f.task_scan(result["逐项"])
    assert scans==result["任务对照"]
    assert len(scans)==181 and sum(bool(x["差异"]) for x in scans.values())==76
    assert all(item["本项匹配"]!=item["对照匹配"] for v in scans.values() for item in v["差异"])


def test_review_matches_results():
    brief,detail=f.report(saved())
    assert brief==(f.root/"docs/因子取值补充评审.md").read_text(encoding="utf8")
    assert detail==(f.root/"docs/因子取值补充明细.md").read_text(encoding="utf8")
    assert detail.count("\n| ")-detail.count("\n| 因子取值")==354
