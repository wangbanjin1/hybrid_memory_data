"""Read only raw profiles and external benchmark files. Output aggregates only."""
import ast
import csv
import json
from collections import Counter
from pathlib import Path
from statistics import mean

root = Path(__file__).resolve().parents[1]
bench = root.parent / "sharing/papers/repos/dialogue_benchmarks"


def rows(path):
    with (bench / path).open(encoding="utf-8-sig") as f:
        for line in f:
            if line.strip():
                yield json.loads(line)


def summarize():
    users = json.loads((root / "data/raw/user_profiles.json").read_text(encoding="utf-8-sig"))["users"]
    assert len(users) == len({u["user_id"] for u in users}) == 300
    weights = []
    for user in users:
        w = sorted(user["dim_b_app_behavior"]["app_usage_profile"].values(), reverse=True)
        assert min(w) >= 0 and abs(sum(w) - 1) <= .001
        weights.append([v / sum(w) for v in w if v > 0])
    profiles = {"类别数": Counter(map(len, weights)),
                "活跃日": Counter(u["dim_c_spatio_temporal"]["dependency"]["active_days"] for u in users)}
    for k in (2, 3):
        sums = [sum(w[:k]) for w in weights]
        profiles[f"前{k}类"] = {"平均权重": round(mean(sums), 6),
                               "覆盖九成人数": sum(v >= .9 - 1e-12 for v in sums)}
    turns, labels = Counter(), Counter()
    for r in rows("B6_ClarifyMT_Bench/ClarifyMT-Bench/data/data.jsonl"):
        turns[sum(t["role"] == "user" for t in r["conversation"])] += 1
        labels[r["category"]] += 1
    sources, behaviors = {}, Counter()
    for r in rows("B9_RUT_Bench/hf_data/RUT-Bench.jsonl"):
        sources.setdefault(r["source_task_id"], set()).add(len(r["user_turns"]))
        behaviors[r["unstable_behavior"] or "稳定对照"] += 1
    assert all(len(v) == 1 for v in sources.values())
    files = list((bench / "Bonus_C3_Bench_ZH_EN").rglob("C3-Bench.csv"))
    assert len(files) == 1
    messages, tags = Counter(), Counter()
    with files[0].open(encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            seq = ast.literal_eval(r["messages"])
            messages[sum(isinstance(m, dict) and m.get("role") == "user" for m in seq)] += 1
            tags.update(set(ast.literal_eval(r["turn_subtypes"])))
    return {"画像": profiles, "ClarifyMT-Bench": {"用户轮数": turns, "类型": labels},
            "RUT-Bench": {"按来源任务去重的轮数": Counter(next(iter(v)) for v in sources.values()),
                          "按记录统计的行为": behaviors},
            "C3-Bench": {"整条记录用户发言数": messages, "含标签记录数": tags}}


if __name__ == "__main__":
    print(json.dumps(summarize(), ensure_ascii=False, indent=2))
