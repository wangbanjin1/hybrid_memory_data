"""Local-only measurements. No generated batches, customer messages or tree in measurement."""
import ast
import csv
import json
import re
from collections import Counter
from statistics import mean
from .external_factor_evidence import bench, root, rows, summarize

OUT = root / "experiments/因子取值校准/外部实证"
OUT.mkdir(exist_ok=True, parents=True)


def measure():
    stats = summarize()
    users = json.loads((root / "data/raw/user_profiles.json").read_text(encoding="utf-8-sig"))["users"]
    stats["画像"]["类别人数"] = Counter(k for u in users for k in u["dim_b_app_behavior"]["app_usage_profile"])
    stats["画像"]["活跃小时数"] = Counter(len(u["dim_c_spatio_temporal"]["active_hours"]) for u in users)
    stats["画像"]["类别跨应用"] = sum(len(u["dim_b_app_behavior"]["app_usage_profile"])==1
                               and len(u["dim_b_app_behavior"]["frequent_apps"])>1 for u in users)
    tact = list(rows("B1_TACT/datasets/TACT_multiwoz/test.jsonl"))
    assert len(tact)==len({r["dialogue_id"] for r in tact})
    seq = [[x["annotation"].lower() for x in r["generated_dialogue"] if x["speaker"]=="USER"] for r in tact]
    tasks = [[{a.split("_",1)[1] for a in s.split(" | ") if a.startswith(("book_", "find_"))}
              for s in row] for row in seq]
    stats["TACT"] = dict(用户轮数=Counter(map(len,seq)),总轮数=sum(map(len,seq)),
        业务域数=Counter(len(set().union(*r)) for r in tasks),
        单轮多个域=sum(len(x)>1 for r in tasks for x in r),
        单轮多标注=sum(" | " in x for r in seq for x in r),
        闲聊轮=sum(s=="chitchat" for r in seq for s in r),
        任务闲聊任务=sum(any(s=="chitchat" and any(t[:i]) and any(t[i+1:])
                           for i,s in enumerate(r)) for r,t in zip(seq,tasks)),
        查找后预订=sum(any(s.startswith("book_") and s.replace("book_","find_",1) in r[:i]
                         for i,s in enumerate(r)) for r in seq))
    stable = [r for r in rows("B9_RUT_Bench/hf_data/RUT-Bench.jsonl") if r["variant"]=="stable"]
    assert len(stable)==len({r["source_task_id"] for r in stable})==235
    stats["RUT-Bench"]["工具前缀任务数"] = Counter(k for r in stable for k in
        sorted({s["tool_name"].split("_")[0] for s in r["gold_tool_trace"]}))
    stats["RUT-Bench"]["子任务数"] = Counter(len(r["micro_tasks"]) for r in stable)
    for mode in ["appended","prepended"]:
        items = json.loads((bench / f"B2_FusedChat/data/fusedchat_{mode}.json").read_text(encoding="utf8"))
        stats["FusedChat-"+mode] = [sum(mode in r["types"] and "original" in r["types"]
                                      for r in items.values()),len(items)]
    indirect=list(rows("B5_IndirectRequests/test_target_slot_value.jsonl"))
    stats["IndirectRequests"] = [sum(bool(r["utterance"] and r["target_slot_value"]) for r in indirect),len(indirect)]
    with next(bench.rglob("C3-Bench.csv")).open(encoding="utf-8-sig") as f:
        texts = [[m["content"] for m in ast.literal_eval(x["messages"])
                  if isinstance(m,dict) and m["role"]=="user"] for x in csv.DictReader(f)]
    patterns = ["如果","谢谢","请","你好","改为|改成","保持.*不变","取消|撤销","第[一二三四五六七八九十0-9]+个",
                "明天|下周|上周|昨天","先.{0,16}再","为什么","另外|还想","能否|可不可以","尽快","我说错|不对|搞错",
                "小时|分钟","[一二三四五六七八九十0-9]+点","每周|每天|每月","以前|之前|上次","[a-zA-Z]{2,}"]
    stats["C3-Bench"]["逐句检索命中记录数"] = {p:sum(any(re.search(p,s) for s in group) for group in texts) for p in patterns}
    return stats


if __name__ == "__main__":
    stats = measure()
    (OUT/"统计.json").write_text(json.dumps(stats,ensure_ascii=False,indent=2),encoding="utf8")
    print(stats["TACT"], stats["C3-Bench"]["逐句检索命中记录数"])
    print(stats["RUT-Bench"]["工具前缀任务数"].most_common(20),stats["RUT-Bench"]["子任务数"])
    print(stats["画像"]["类别人数"],stats["画像"]["类别跨应用"])
    print(list(stats.items())[-3:])
