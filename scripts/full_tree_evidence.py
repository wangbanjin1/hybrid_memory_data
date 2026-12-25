"""Audit each terminal path against external aggregates. Network use only with --review."""
import argparse
from collections import Counter
from pathlib import Path
import json
from .independent_evidence import OUT as BASE, root, measure

OUT = BASE / "完整树"
OUT.mkdir(parents=True, exist_ok=True)
TREE = json.loads((root/"因子树/因子树.json").read_text(encoding="utf-8-sig"))
SEP = " / "
MEM = "意图表达 / 信息呈现 / 记忆需求形态"
LOG = OUT / "叶子复核.jsonl"
SYS = """中国核心网联接评测。只判断外部证据能否支持每条完整路径的终端取值。路径带层级和条件。按每条编号返回一个字符：直=外部数据直接展示相同语义，间=有相关观测但缺关键条件，缺=没有对应证据。不能用树内条件、自身逻辑或生成样本当作外部证据。未观测到正例不能证明反例。严格区分记忆条数与证据会话、发言、类型和配比。工具名、关键词只作线索。每个编号必须覆盖，按顺序输出JSON对象，格式为 {"逐项":"直间缺","主要缺口":"一句具体的共同局限"}，逐项字符串长度等于本批条数，不含空格或序号。"""


def walk(node, prefix=()):
    path=(*prefix,node["名称"])
    assert node["路径"]==SEP.join(path)
    yield node
    for child in node["子项"]:
        yield from walk(child,path)


INDEX={n["路径"]:n for d in TREE["维度"] for n in walk(d)}
assert len(INDEX)==sum(1 for d in TREE["维度"] for n in walk(d))
LEAVES=[p for p,n in INDEX.items() if not n["子项"]]


def memory():
    src = root/"data/cache/external_longmemeval_oracle.json"
    data=json.loads(src.read_text(encoding="utf8"))
    assert len(data)==len({r["question_id"] for r in data})==500
    cross=Counter()
    by_type=Counter()
    abstain=Counter()
    for r in data:
        ids=set(r["answer_session_ids"])
        assert ids.issubset(r["haystack_session_ids"])
        turns=sum(x.get("has_answer") is True for s in r["haystack_sessions"] for x in s)
        if r["question_id"].endswith("_abs"):
            abstain[turns]+=1
            continue
        a,b=min(3,len(ids)),min(3,turns)
        cross[f"{a}会话·{b}发言"]+=1
        by_type[r["question_type"]]+=1
    return dict(证据会话数与标注发言数交叉表=dict(cross),三代表三及以上=True,
                可答题型=dict(by_type),不可答题标注发言数=dict(abstain))


def jobs(stats):
    for d in TREE["维度"]:
        paths=[p for p in LEAVES if p.startswith(d["名称"]+SEP)]
        for i in range(0,len(paths),18):
            block=paths[i:i+18]
            cond={}
            for p in block:
                prefix=p.split(SEP)
                for j in range(3,len(prefix)+1):
                    key=SEP.join(prefix[:j])
                    n=INDEX[key]
                    if n.get("条件") not in (None,"随父项激活","父项激活"):
                        cond[key]=n["条件"]
            related=[r["说明"] for r in TREE["约束"] if any(
                p.startswith(r[k]+SEP) or p==r[k] for p in block for k in ("前项","作用于"))]
            yield dict(路径=block,条件=cond,关联规则=related,外部统计=stats)


def records():
    return [json.loads(s) for s in LOG.read_text(encoding="utf8").splitlines()] if LOG.exists() else []


def review(stats):
    from src.pipeline.config import load_config
    from src.pipeline.llm_client import DashScopeClient, COST_PER_1M_RMB
    model="qwen3.8-flash"
    cfg=load_config()["llm"]
    client=DashScopeClient({**cfg,"max_retries":1,"enable_cache":False},root/"data/cache")
    old=records()
    cost=sum(r["费用"] for r in old)
    for i,job in enumerate(jobs(stats)):
        if any(r["有效"] and r["批次"]==job and r.get("提示")==SYS for r in old):
            continue
        if cost>2.70:
            raise SystemExit("预算保护")
        before=client.usage.copy()
        res=client.call_json_sync(model,SYS,json.dumps(job,ensure_ascii=False),max_tokens=900,temperature=0,tag="leaf_audit")
        p,c=[client.usage[k]-before[k] for k in ("prompt_tokens","completion_tokens")]
        if not p:
            raise SystemExit("用量未知，停止")
        a,b=COST_PER_1M_RMB[model]
        fee=(p*a+c*b)/1e6
        cost+=fee
        flags=res.get("逐项","")
        valid=isinstance(flags,str) and len(flags)==len(job["路径"]) and set(flags)<=set("直间缺")
        with LOG.open("a",encoding="utf8") as f:
            f.write(json.dumps(dict(批次=job,提示=SYS,模型=model,输出=res,输入量=p,输出量=c,费用=fee,有效=valid),ensure_ascii=False)+"\n")
        print(i,len(flags),valid,round(cost,5),flush=True)
        if i==0 and not valid:
            break


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--review",action="store_true")
    args=ap.parse_args()
    stats=measure()
    stats["LongMemEval"]=memory()
    stats=json.loads(json.dumps(stats,ensure_ascii=False))
    (OUT/"外部统计.json").write_text(json.dumps(stats,ensure_ascii=False,indent=2),encoding="utf8")
    print(len(INDEX),len(LEAVES),len(list(jobs(stats))),stats["LongMemEval"])
    if args.review:
        review(stats)


if __name__=="__main__":
    main()
