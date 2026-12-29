"""阶段一和阶段二独立验收，故意破坏证据、状态与路由以验证门禁。"""

import json
from collections import Counter

import pytest

from scripts import dynamic_pilot as d
from scripts import phase_audit as a

cases = list(d.fixtures())


def pick(name):
    return next(s for s in cases if s.故事线 == name).model_copy(deep=True)


def test_tree_scope():
    idx = a.INDEX
    assert (len(idx), sum(not v["子项"] for v in idx.values())) == (921, 622)
    assert Counter(p.count(a.SEP) for p in idx)[1] == 16
    assert len([p for p in idx if a.SEP not in p]) == 4
    rows = [a.scope(p, v) for p, v in idx.items()]
    assert all(x[4] and x[5] and x[7] for x in rows)
    assert sum(x[9] != "—" for x in rows) == 0
    assert len({x[6] for x in rows}) == 7


def test_profiles():
    users = a.profiles()[1:]
    assert len(users) == 300
    assert sum(x[7] is not None for x in users) == 147
    assert sum(x[8] is not None for x in users) == 276
    assert sum(x[1] > 1 for x in users) == 224
    assert sum(x[6] > 1 for x in users) == 1


def test_snapshot(tmp_path, monkeypatch):
    saved = a.read(a.OUT / "联合审核" / "审核底表.json")
    gate = a.read(a.OUT / "联合审核" / "门禁基线.json")
    monkeypatch.setattr(a, "OUT", tmp_path)
    a.save("门禁基线.json", gate)
    a.build()
    assert a.read(tmp_path / "审核底表.json") == saved
    rules = saved["约束核对"][1:]
    assert len(rules) == 32 and all(x[6] == "一致" for x in rules)
    rows = saved["任务能力"][1:]
    assert (len(rows), sum(x[3] > 0 for x in rows), sum(x[7] > 0 for x in rows)) == (65, 30, 0)
    batches = saved["批次复核"][1:]
    assert [sum(x[i] for x in batches) for i in [1, 2, 3, 5, 6, 9, 10]] == [
        80,
        16,
        326,
        303,
        23,
        0,
        0,
    ]


def test_archives():
    assert d.Story.model_json_schema() == a.read(a.OUT / "动态评测样本结构.json")
    assert [s.model_dump(by_alias=True) for s in cases] == a.read(a.OUT / "评测端样本.json")
    assert len({s.故事线 for s in cases}) == 10
    assert len({(s.故事线, s.变体) for s in cases}) == len(cases) == 12
    for row in a.read(a.OUT / "离线验证轨迹.json"):
        case = cases[row["序号"] - 1]
        assert row["轨迹"] == d.replay(
            case, lambda log, m: d.stub(log, m, row["实际轮次"] > row["参考轮次"])
        )


@pytest.mark.parametrize("s", cases, ids=[s.故事线 + s.变体 for s in cases])
def test_replay(s):
    def spy(log, m):
        assert not any(
            k in json.dumps(log, ensure_ascii=False)
            for k in ("参考动作", "评测点", "可按需披露", "禁用证据", "因子路径")
        )
        return d.stub(log, m)

    assert d.replay(d.Story.model_validate_json(s.model_dump_json(by_alias=True)), spy)


def test_equivalent():
    assert len({str(d.replay(s, d.stub)[0]["实际动作"]) for s in cases[:3]}) == 1


def test_split():
    s = pick("按需澄清")
    t = d.replay(s, lambda log, m: d.stub(log, m, True))
    assert len(t) == 3 and t[0]["披露"] == {"结束": "15:00"} and t[1]["披露"] == {"开始": "14:00"}


@pytest.mark.parametrize(
    "case,bad",
    [
        ("主支线隔离", d.deliver(d.intent(分辨率=1080), evidence=["2"])),
        ("混合证据", d.deliver(d.intent(分辨率=1080, 共享屏幕=True), evidence=["2"])),
        ("混合证据", d.deliver(d.intent(分辨率=720, 共享屏幕=True), evidence=["1", "3"])),
        ("偏好形成", d.Action(动作="记录偏好", 写入={"腾讯会议": 1080})),
        ("同场景双意图", d.deliver(d.intent(流畅=True), d.intent("直播", 共享屏幕=True))),
        ("跨场景分发", d.deliver(d.intent(共享屏幕=True), d.intent("终端", scene=d.POWER))),
        ("跨场景分发", d.deliver(d.intent(共享屏幕=True))),
        ("域外拒绝", d.deliver(d.intent())),
        ("按需澄清", d.deliver(d.intent())),
        ("按需澄清", d.Action(动作="追问", 字段=["地点"])),
        ("按需澄清", d.Action(动作="追问", 字段=["开始"])),
        ("更正结束时间", d.deliver(d.intent())),
        ("追问后撤销", d.deliver(d.intent())),
        ("高铁会议", d.Action(动作="交付", 声称执行成功=True)),
    ],
    ids=[
        "串线",
        "漏会话证据",
        "申请冒充执行",
        "误写",
        "错绑",
        "漏依赖",
        "漏分发",
        "域外办理",
        "未问先填",
        "无关追问",
        "重复追问",
        "沿用旧值",
        "撤销后交付",
        "捏造执行",
    ],
)
def test_reject(case, bad):
    def wrong(log, m):
        actual = d.stub(log, m)
        if actual.动作 == "记录偏好" and case != "偏好形成":
            return actual
        if case in ("更正结束时间", "追问后撤销") and actual.动作 == "追问":
            return actual
        return bad

    with pytest.raises(ValueError):
        d.replay(pick(case), wrong)


@pytest.mark.parametrize("field", ["参考动作", "标准答案", "记忆状态"])
def test_leak(field):
    with pytest.raises(ValueError):
        d.Form(**d.FORM, **{field: "泄漏"})


def test_future():
    s = pick("混合证据").model_dump(by_alias=True)
    s["评测点"][0]["参考动作"][0]["证据"] = ["2"]
    with pytest.raises(ValueError, match="越界证据"):
        d.Story.model_validate(s)


def test_wrong_time():
    with pytest.raises(ValueError):
        d.Window(dayOffset=0, start="14:00", end="13:59")
