"""逐会话迁移。以原批次为独立基准，含跨阶段与越界反例。"""

from copy import deepcopy

import pytest

from scripts.migrate_review_batches import RUNS, SPLITS, build, convert, rows, verify


def source(i):
    return next(RUNS.glob(f"batch_0{i}_*"))


@pytest.mark.parametrize(
    "parts,n,original,dialogues,history",
    [
        ((4,), 20, 119, 38, 311),
        ((5,), 20, 71, 44, 301),
        ((6,), 20, 40, 40, 296),
        ((7,), 20, 96, 43, 345),
        ((1, 2, 3), 32, 329, 159, 946),
    ],
)
def test_inventory(tmp_path, parts, n, original, dialogues, history):
    out = tmp_path / "review"
    report = build([source(i) for i in parts], out)
    assert report["review_only"] and not report["all_passed"]
    assert report["total_users"] == n
    assert report["history_count"] == history
    assert report["original_cases"] == original
    assert report["added_history_sessions"] == dialogues
    inputs = rows(out / "session_inputs.jsonl")
    assert len(inputs) == len({x["题号"] for x in inputs}) == original + dialogues
    assert all(x["规则来源"] in report["source_runs"] for x in inputs)
    assert all(
        (out / "read_only_env/source_rules" / (x["规则来源"] + ".json")).is_file() for x in inputs
    )
    assert len(report["evidence_repairs"]) == (6 if len(parts) > 1 else 0)
    assert sum(len(x["剔除不可见记录"]) for x in report["evidence_repairs"]) == (
        14 if len(parts) > 1 else 0
    )
    for sp in SPLITS:
        data = rows(out / f"eval_ground_truth/{sp}.jsonl")
        assert len(data) == sum(
            len(rows(source(i) / f"eval_ground_truth/{sp}.jsonl")) for i in parts
        )
        for s in data:
            assert s["factor_paths"] and s["partition"] == sp
            origin = s["dynamic_stream"]["legacy_source"]
            if len(parts) > 1:
                assert s["persona_id"].startswith("B" + origin.split("_")[1] + "_")
            for c in s["stage_b_eval_cases"]:
                assert set(c["gold_evidence_node_ids"]) <= set(c["visible_history_ids"])
                if c.get("e4_stage_pair"):
                    before, after = c["visible_history_by_stage"].values()
                    assert set(before) <= set(after)


@pytest.fixture
def sample():
    s = rows(source(7) / "eval_ground_truth/Eval.jsonl")[0]
    return s, convert(s, source(7).name, [])


def test_same_app_different_services(sample):
    s, _ = sample
    main, side, *_ = s["dynamic_stream"]["story_overview"]
    assert main["应用"] == "微信 · 视频通话"
    assert side["应用"] == "微信 · 语音通话"
    assert main["依据"] == ["R061_n08", "R061_n09", "R061_n10", "R061_n11"]
    assert not side["依据"]


@pytest.mark.parametrize("bad", ["future", "answer", "cross_case", "missing", "turn"])
def test_reject_drift(sample, bad):
    s, inputs = deepcopy(sample)
    row = inputs[0]
    if bad == "future":
        row["可见历史"].append(inputs[-1]["可见历史"][-1])
    elif bad == "answer":
        row["参考动作"] = []
    elif bad == "cross_case":
        row["可见历史"][0]["编号"] = inputs[-1]["会话"]
    elif bad == "missing":
        inputs.pop()
    else:
        next(e for e in s["dynamic_stream"]["events"] if e["编号"] == row["会话"])["参考轮次"] += 1
    with pytest.raises(ValueError):
        verify(s, inputs)
