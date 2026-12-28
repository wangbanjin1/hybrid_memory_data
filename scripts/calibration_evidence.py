"""Aggregate local benchmark evidence without exporting dialogue or identifiers."""
import csv
import json
from collections import Counter
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
EXPR = DOCS / "意图表达实验"
EXTERNAL = ROOT.parent / "sharing/papers/repos/dialogue_benchmarks"


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def lines(path):
    with path.open(encoding="utf-8-sig") as f:
        for line in f:
            if line.strip():
                yield json.loads(line)


def walk(node):
    yield node
    for child in node["子项"]:
        yield from walk(child)


def main():
    tree = read(ROOT / "因子树/因子树.json")
    users = read(ROOT / "data/raw/user_profiles.json")["users"]
    assert len({r["user_id"] for r in users}) == len(users) == 300
    out = {"树": {}, "约束数": len(tree["约束"]), "用户": {}, "批次": {}, "支线核查": {}}
    for d in tree["维度"]:
        nodes = list(walk(d))
        out["树"][d["名称"]] = [len(d["子项"]), len(nodes), sum(not n["子项"] for n in nodes)]
    weight = []
    for r in users:
        a = sorted(r["dim_b_app_behavior"]["app_usage_profile"].values(), reverse=True)
        assert min(a) >= 0 and abs(sum(a)-1) < .001
        weight.append([v/sum(a) for v in a if v > 0])
    out["用户"]["类别数"] = Counter(map(len, weight))
    for k in range(1, 6):
        sums = [sum(a[:k]) for a in weight]
        out["用户"][f"前{k}类"] = [round(mean(sums), 6), *[
            sum(s >= cut-1e-12 for s in sums) for cut in (.8, .9, .95)]]
    out["用户"]["达到九成的最少类别数"] = Counter(
        next(k for k in range(1, len(a)+1) if sum(a[:k]) >= .9-1e-12) for a in weight)
    # Include ties in the same group. Session bands are diagnostic only.
    for lo, hi in [(0, 11), (12, 15), (16, 10000)]:
        group = [w for r, w in zip(users, weight) if lo <= r["meta"]["n_sessions"] <= hi]
        out["用户"][f"会话{lo}到{hi}"] = [len(group), sum(sum(w[:2]) < .9-1e-12 for w in group)]
    audit = Counter()
    linked = Counter()
    for folder in sorted((ROOT / "runs" / "archived").glob("batch_0[1-5]_*")):
        cards = read(folder / "user_plans.json")
        inputs = [r for f in (folder / "agent_inputs").glob("*.jsonl") for r in lines(f)]
        assert len(inputs) == len(cards)
        out["批次"][folder.name] = dict(
            记录=len(cards), 种子数=len({r["source_seed_id"] for r in cards}),
            卡片=Counter(r["sample_factor_card"]["topology"] for r in cards),
            有历史=sum(bool(r["stage_a_events"]) for r in inputs))
        if not folder.name.startswith(("batch_04", "batch_05")):
            continue
        gold = [r for f in (folder / "eval_ground_truth").glob("*.jsonl") for r in lines(f)]
        assert len(gold) == len(inputs)
        for r in gold:
            labels = {p.split(" / ")[3] for p in r["factor_paths"]
                      if p.startswith("故事线 / 事件关系 / 主线与支线关系 / ")}
            assert len(labels) <= 1
            paths = r["factor_paths"]
            for value, axis in [("仅主线", "历史场景范围"), ("绝对赋值", "参数参考基准")]:
                if any(x.endswith(" / "+value) for x in paths):
                    linked[value] += 1
                    for name in {x.split(" / ")[-1] for x in paths if " / "+axis+" / " in x}:
                        linked[value+" · "+name] += 1
            events = r["stage_a_events"]
            branch = [e for e in events if e["module_id"] == "MOD_TTL_BRANCH"]
            state = "无历史" if not events else "有模块" if branch else "无模块"
            audit[next(iter(labels), "路径未选") + "·" + state] += 1
    out["支线核查"] = audit
    out["路径共现"] = linked
    with (EXPR / "20261215_204100/结果/请求匹配明细.csv").open(encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    out["历史表达请求"] = {k: Counter(r[k] for r in rows)
                         for k in ["语料", "独立提取匹配结果", "加入历史匹配后的判定"]}
    inc = read(EXPR / "20261217_inc1500/full_1500/summary.json")
    out["增量表达"] = {k: inc[k] for k in ("requests", "judgeable_features", "fine_match", "unmatched", "by_source")}
    for field in ("fine_match", "unmatched"):
        assert sum(s[field] for s in inc["by_source"].values()) == inc[field]
    earlier = ROOT.parent / "memory_data_gen/outputs/dataset/benchmark.json"
    if earlier.exists():
        old = read(earlier)
        out["早期网保"] = {k: Counter(r["session_meta"][k] for r in old)
                          for k in ("round_count", "intent_count")}
    clarify = EXTERNAL / "B6_ClarifyMT_Bench/ClarifyMT-Bench/data/data.jsonl"
    if clarify.exists():
        out["澄清对话用户轮数"] = Counter(sum(t["role"] == "user" for t in r["conversation"])
                                          for r in lines(clarify))
    rut = EXTERNAL / "B9_RUT_Bench/hf_data/RUT-Bench.jsonl"
    if rut.exists():
        turns, variants, sources = Counter(), Counter(), {}
        for r in lines(rut):
            turns[len(r["user_turns"])] += 1
            variants[r["variant"]] += 1
            sources.setdefault(r["source_task_id"], set()).add(len(r["user_turns"]))
        out["行为变体"] = dict(用户轮数=turns, 变体=variants, 来源任务数=len(sources),
                           同源轮数集合=Counter(",".join(map(str, sorted(v))) for v in sources.values()))
    for key in ("早期网保", "澄清对话用户轮数", "行为变体"):
        if key not in out:
            out[key] = "缺少仓库外数据，未计算"
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
