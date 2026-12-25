"""Render reviewed decisions. A changed tree or measurement requires rechecking the evidence."""
import json
from collections import Counter
from .independent_evidence import root, OUT, measure

DOC = root/"docs"


def read(name):
    return (OUT/name).read_text(encoding="utf-8-sig").splitlines()


def main():
    stats=measure()
    assert json.dumps(stats,ensure_ascii=False)==json.dumps(json.loads((OUT/"统计.json").read_text(encoding="utf8")),ensure_ascii=False)
    tree=json.loads((root/"因子树/因子树.json").read_text(encoding="utf-8-sig"))
    factors=[(d["名称"],e["名称"],n["名称"],[v["名称"] for v in n["子项"]])
             for d in tree["维度"] for e in d["子项"] for n in e["子项"]]
    assert json.loads((OUT/"审核路径.json").read_text(encoding="utf8"))==json.loads(json.dumps(factors))
    opinions=[json.loads(x) for x in read("调用记录.jsonl")]
    lookup={(x["输入"]["要素"],r["名称"]):r["结论"] for x in opinions if x["有效"] for r in x["输出"]["结果"]}
    assert len(lookup)==len(factors)==91
    decisions=read("判定依据.txt")
    assert len(decisions)==len(factors)
    verdict={"直":"直接观测","间":"间接线索","-":"证据不足"}
    detail,table=[],[]
    summary=Counter()
    previous=None
    for i,((d,e,name,children),row) in enumerate(zip(factors,decisions,strict=True),1):
        item,codes,ev,con,action=row.split("|")
        assert name==item and len(codes)==max(1,len(children))
        if d!=previous:
            table.extend(["","## "+d,"","| 因子 | 实验依据 | 结论 | 修改建议 |","|---|---|---|---|"])
            previous=d
        level="直接" if "直" in codes else "间接" if "间" in codes else "待证"
        summary[level]+=1
        label=e+" · "+name if name in ("语用方式","边界表达") else name
        table.append(f"| {label} | {ev} | {level} · {con} | {action} |")
        for child,code in zip(children,codes):
            detail.append(dict(维度=d,基本要素=e,一级因子=name,二级节点=child,证据等级=verdict[code],
                               组内参考=ev,模型对一级集合初判=lookup[e,name]))
    assert len(detail)==284
    sub=Counter(x["证据等级"] for x in detail)
    print(summary,sub)
    top=["# 因子取值逐项评审","", "[返回重点结论](因子取值实证校准实验.md) · [记忆需求形态全分支](记忆需求形态实证.md) · [全部叶子](全树取值核查.md) · [二级取值明细](二级取值证据明细.md) · [统计口径](../experiments/因子取值校准/外部实证/说明.md)","",
         f"91 个一级因子中，{summary['直接']} 个至少有一个取值可直接观察，{summary['间接']} 个只有间接线索，{summary['待证']} 个缺少对应证据。直接观察不意味着整组选项完整。数字来自原始画像和外部基准，建议未写入因子树。","",
         "TACT 按用户轮标注计数。RUT 工具按 235 个来源任务统计，变体按 1,638 条记录统计。C3 行号从首条数据记为 1。检索命中只表示出现该措辞。","",
         "[故事线](#故事线) · [场景任务](#场景任务) · [交互过程](#交互过程) · [意图表达](#意图表达)"]
    (DOC/"因子取值逐项评审.md").write_text("\n".join(top+table)+"\n",encoding="utf8")
    lines=["# 二级取值证据明细","", f"284 个节点中，直接观测 {sub['直接观测']} 个，间接线索 {sub['间接线索']} 个，证据不足 {sub['证据不足']} 个。七个终端一级项只在[一级表](因子取值逐项评审.md)中统计。","",
           "按组查看实验依据请回到一级表。间接表示来源只支持相邻概念，不能确认该值实际发生。缺少证据不能据以删值。"]
    previous=None
    for x in detail:
        if x["维度"]!=previous:
            previous=x["维度"]
            lines.extend(["","## "+previous,"","| 基本要素 | 一级因子 | 二级取值或分组 | 证据等级 |","|---|---|---|---|"])
        lines.append("| "+" | ".join(list(x.values())[:5][1:])+" |")
    (DOC/"二级取值证据明细.md").write_text("\n".join(lines)+"\n",encoding="utf8")
    (OUT/"二级证据.json").write_text(json.dumps(detail,ensure_ascii=False,indent=2),encoding="utf8")


if __name__=="__main__":
    main()
