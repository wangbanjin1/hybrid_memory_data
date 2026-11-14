"""Unit tests for Step 3 longitudinal timeline planner."""

import json
from pathlib import Path

from src.timeline_planner import plan_persona_timeline, plan_timelines_file


def test_plan_persona_timeline_invariants() -> None:
    sk_path = Path(__file__).resolve().parent.parent / "data" / "processed" / "persona_skeletons.json"
    personas = json.loads(sk_path.read_text(encoding="utf-8"))["personas"]

    for p in personas[:5]:
        tl = plan_persona_timeline(p)
        nodes = tl["timeline"]
        timestamps = [n["timestamp"] for n in nodes]
        assert timestamps == sorted(timestamps), "Timestamps must be monotonic"
        for n in nodes:
            if n["carrier"] == "ticket":
                assert "cell_id" in n["location"] and "venue" not in n["location"]
            else:
                assert "venue" in n["location"] and "cell_id" not in n["location"]
            if n["role"] == "noise":
                assert 1 <= n["duration_min"] <= 8
                assert n["memory_snapshot_before"] == n["gold_memory_state_after"]
            for dim in p["unobserved_dims"]:
                assert n["gold_memory_state_after"]["unobserved_dims"][dim] is None


def test_plan_timelines_file_end_to_end(tmp_path: Path) -> None:
    in_path = Path(__file__).resolve().parent.parent / "data" / "processed" / "persona_skeletons.json"
    out_path = tmp_path / "timelines.json"
    res = plan_timelines_file(in_path, out_path)
    assert res["persona_count"] == 20
    assert res["total_nodes"] >= 200
    assert out_path.exists()
