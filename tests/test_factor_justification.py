"""Offline regression checks. Raw benchmark downloads are not required."""
from collections import Counter
import json

from scripts import factor_justification as audit


def saved():
    return audit.read(audit.DEST/"结果.json")


def test_terminal_evidence_preserved():
    old = {x["路径"]:(x["证据等级"], x["依据"]) for x in
           audit.read(audit.OUT/"递归核查.json")["节点"] if "证据等级" in x}
    current = saved()["终端"]
    assert len(current)==len(old)==573
    assert {x["路径"]:(x["外部等级"], x["外部依据"]) for x in current}==old
    assert Counter(audit.INDEX[x["路径"]]["类型"] for x in current)=={"取值":292,"叶子":281}
    assert sum(bool(x["补充核验"]) for x in current if x["外部等级"]=="证据不足")==90


def test_task_contrasts_are_reproducible():
    count,hits = audit.contrasts()
    assert count==65 and len(hits)==68
    assert hits==saved()["任务差分"]
    assert set(hits)<=set(audit.LEAVES)


def test_frequency_time_and_business_boundaries():
    raw = saved()
    raw["逻辑"]=audit.logic()
    raw["必召类别数"]={int(k):v for k,v in raw["必召类别数"].items()}
    raw["状态"]=audit.states()
    raw["配置"]=audit.business()
    audit.validate(raw)
    assert raw["状态"]==saved()["状态"]
    assert raw["配置"]==saved()["配置"]


def test_partitions_and_memory():
    logic = audit.logic()
    for name in ("事件时间关系","时间段关系"):
        assert len(logic[name])==4 and sum(logic[name].values())==100
    assert len(logic["不含体验保障的双场景"])==3
    assert json.loads(json.dumps(audit.memory_check()))==saved()["记忆"]
    assert len(saved()["记忆"])==21


def test_report_corresponds_to_snapshot():
    raw = saved()
    brief,detail = audit.render(raw)
    assert detail.count("\n## ")==91
    assert detail.count("\n| ")-91==573
    assert brief==(audit.root/"docs/因子取值五类论证.md").read_text(encoding="utf8")
    assert detail==(audit.root/"docs/因子取值论证明细.md").read_text(encoding="utf8")
