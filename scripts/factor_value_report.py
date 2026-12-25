"""Produce the first two levels review and reconcile actual model outputs."""
from collections import Counter
from .factor_value_review import ROOT, OUT, SYS, batches, read
import json


def main():
    tree=read(ROOT/"因子树/因子树.json")
    records=OUT/"调用记录.jsonl"
    logs=[json.loads(s) for s in records.read_text(encoding="utf8").splitlines()] if records.exists() else []
    jobs=json.loads(json.dumps(list(batches()), ensure_ascii=False))
    votes={}
    for row in logs:
        if row["有效"] and row["提示"]==SYS and row["输入"] in jobs:
            for v in row["输出"]["结果"]:
                votes[row["输入"]["要素"],v["名称"]]=v
    n1=n2=0
    issues=[]
    results=[]
    for d in tree["维度"]:
        results.extend(["", "## "+d["名称"],"","|基本要素|一级及类型|二级取值或分组|结构检查|模型初审|依据和复核建议|","|---|---|---|---|---|---|"])
        for e in d["子项"]:
            for n in e["子项"]:
                n1+=1
                n2+=len(n["子项"])
                flags=[]
                for z in [n,*n["子项"]]:
                    kids=z["子项"]
                    names=[c["名称"] for c in kids]
                    if len(set(names))!=len(names):
                        flags.append(z["名称"]+"同级重复")
                    if ("下限" not in z or "上限" not in z):
                        flags.append(z["名称"]+"缺数量边界")
                        continue
                    pair=z["下限"],z["上限"]
                    if not 0<=pair[0]<=pair[1]<=len(kids):
                        flags.append(z["名称"]+"越界")
                    required={"单选":(1,1),"互斥选择":(1,1),"组合":(len(kids),len(kids)),
                              "叶子":(0,0),"取值":(0,0),"可选":(0,1)}
                    if z["类型"] in required and pair!=required[z["类型"]]:
                        flags.append(z["名称"]+"选取数异常")
                issues+=flags
                v=votes.get((e["名称"],n["名称"]),{})
                fields=[e["名称"],n["名称"]+"（"+n["类型"]+"）",
                        "、".join(c["名称"] for c in n["子项"]) or "已是叶子",
                        "、".join(flags) or "未见数量或重名异常",v.get("结论","未运行"),
                        "。".join([v.get("理由",""),v.get("核查","")]).strip("。")]
                results.append("|"+"|".join(s.replace("|","／").replace("\n"," ") for s in fields)+"|")
    prompt=sum(r["输入量"] for r in logs)
    completion=sum(r["输出量"] for r in logs)
    cost=sum(r["费用"] for r in logs)
    counts=Counter(r["结论"] for r in votes.values())
    summary=["# 一级与二级取值逐项审核","",
             f"共 {n1} 个一级、{n2} 个二级节点，按一级汇总二级集合。结构检查发现 {len(issues)} 处异常。模型返回 {len(votes)}/{n1} 个集合，保留 {counts['保留']}、复核 {counts['复核']}、待证 {counts['待证']}。",
             f"累计计量 {len(logs)} 次，输入 {prompt}、输出 {completion} 个 token。按项目估价约 {cost:.5f} 元。",
             "","结构列仅检查选取数量及同级重名。模型列是初筛意见，未提供完整跨树约束及节点条件，不能直接作为改树结论。按一级集合给意见不代表逐个二级取值都经过独立实证。"]
    OUT.mkdir(exist_ok=True,parents=True)
    (OUT/"逐项审核.md").write_text("\n".join(summary+results)+"\n",encoding="utf8")
    print(summary[2:4],issues)


if __name__=="__main__":
    main()

