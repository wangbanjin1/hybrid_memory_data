"""生产规划、旧样本重投影与增量门禁。全程离线，不写现网。"""

from collections import Counter
from copy import deepcopy
import pytest

from scripts import intent_v3 as v
from scripts.routing_v3_batch import corrected, select, REVIEW
from scripts.routing_v3_planner import preview, history_key
from scripts.routing_pool import Planner
from scripts.routing_increment import current
from scripts.routing_snapshot import publish_snapshot


def test_reproject_all_and_preserve_text():
    plans, data = corrected()
    assert v.validate_v3(data, plans)["relation_types"] == 10
    assert [r["text"] for r in data] == [
        r["text"] for r in v.load(v.OUT / "batch_20261230_175908/network.json")["samples"]
    ]
    assert Counter(m for r in data for m in r["relation_masks"].values()) == {
        None: 449,
        0: 19,
        1: 32,
    }
    assert all(
        all(m is None for m in r["relation_masks"].values()) for r in data if len(r["intents"]) < 2
    )


def test_exclusion_is_not_an_effective_condition():
    row = corrected()[1][7]
    edges = row["entity_relations"]
    old, new = [next(e["id"] for e in row["entities"] if e["text"] == t) for t in ["1080P", "720P"]]
    assert {x["source"] for x in edges if x["type"] == "applies_to"} == {new}
    assert any(e["type"] == "none" and e["source"] == old and e["mask"] == 0 for e in edges)
    assert any(e["type"] == "replaces" and e["source"] == new and e["target"] == old for e in edges)
    assert any(e["type"] == "negates" and e["target"] == old for e in edges)
    excluded = row["intents"][0]["excluded_slots"]
    assert not any(
        x["source"] in excluded and x["type"] == "约束目标" for x in row["slot_relations"]
    )


@pytest.mark.parametrize("idx", [21, 31])
def test_reference_is_grounded_in_the_source_latency(idx):
    plans, data = corrected()
    row = data[idx]
    (link,) = [e for e in row["entity_relations"] if e["type"] == "refers_to"]
    src, tgt = [row["entities"][link[k] - 1] for k in ("source", "target")]
    assert src["type"] == "REFERENCE" and src["owners"] == [2]
    assert tgt["owners"] == [1] and tgt["slot_id"] in row["intents"][1]["inherited_slots"]
    with pytest.raises(ValueError):
        v.project(plans[idx], row["text"].replace(src["text"], ""))


def test_politeness_is_evidence_based():
    p, data = corrected()
    row = data[48]
    assert row["pattern"] == "直接说明" and not any("礼貌" in x for x in row["factor_paths"])
    assert v.project(p[48], "请" + row["text"])["pattern"] == "礼貌请求"
    assert not v.POLITE.search("申请解封，请求恢复邀请功能")


def test_schedule_calls_planner_and_replays(monkeypatch):
    old = Planner.choose
    visits = []

    def track(self, scene, *args, **kwargs):
        visits.append(scene)
        return old(self, scene, *args, **kwargs)

    monkeypatch.setattr(Planner, "choose", track)
    history = corrected()[1]
    plans, report = select(7, 77, history)
    assert len(visits) >= 3 * 11 and len(report["candidate_scores"]) == 3
    assert plans == list(v.cohort(7, report["selected_seed"], history))
    assert plans != list(v.cohort(7, 90, history))
    assert len({x["number"] for x in plans}) == 7 and min(x["number"] for x in plans) > len(history)
    assert history_key(("视频会议", [("业务", "视频会议"), ("操作", "保障")])) == history_key(
        ("视频会议", [("操作", "开网络保障")])
    )


@pytest.mark.parametrize("count,seed", [(1, 13), (17, 2026), (53, 12), (121, 312)])
def test_variable_size_reprojection(count, seed):
    plans = list(v.cohort(count, seed))
    assert len(plans) == count
    records = [v.project(p, preview(p)) for p in plans]
    v.validate_v3(records, plans)
    for p, row in zip(plans, records, strict=True):
        moved = dict(p, number=p["number"] + 987)
        assert v.prompt(p) == v.prompt(moved)
        assert dict(v.project(moved, row["text"]), id=row["id"]) == row


def test_reject_incorrect_range_and_scope():
    batch = v.load(REVIEW / "增量试跑.json")
    plan, row = next(
        (p, r) for p, r in zip(batch["plans"], batch["samples"]) if "且上行速率" in r["text"]
    )
    with pytest.raises(ValueError, match="速率上下界"):
        v.project(plan, row["text"].replace("且上行速率", "或上行速率"))


def test_staged_bundle_with_non_multiple_of_fifty(tmp_path):
    bundle = v.load(REVIEW / "合并验收版.json")
    data = bundle["samples"]
    assert len(data) == 57 and len(bundle["reviews"]) == 2 * len(data)
    assert all(e["result"]["pass"] for e in bundle["reviews"])
    assert v.validate_v3(data, bundle["plans"])["total_intents"] == 91
    publish_snapshot(tmp_path, bundle)
    assert current(tmp_path)["samples"] == data
    corrupted = deepcopy(data)
    corrupted[-1]["relation_masks"]["MUTEX"] = 1
    with pytest.raises(ValueError):
        v.validate_v3(corrupted, bundle["plans"])


def test_legacy_projection_does_not_invent_background():
    labels = set(v.SCHEMA["旧实体词表"])
    assert len(labels) == 19
    _, rows = corrected()
    for row in rows:
        for old, new in zip(v.legacy_entities(row), row["entities"], strict=True):
            assert old["type"] in labels or old["type"] is None and not old["entity_mask"]
            if new["type"] == "UNIT":
                assert not old["entity_mask"] and old["role"] == "unit"
            if new["status"] == "EXCLUDED":
                assert old["role"] == "excluded"


def test_another_increment_uses_the_full_staged_history():
    base = v.load(REVIEW / "合并验收版.json")
    plans, report = select(5, 29, base["samples"], candidates=2)
    assert report["history_size"] == 57 and report["delta"]["previous"] == 76
    assert [x["number"] for x in plans] == list(range(58, 63))
