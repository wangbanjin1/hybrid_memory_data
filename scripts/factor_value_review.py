"""Offline preparation and opt-in, resumable factor value audit."""
import argparse
import json
import random
from collections import Counter, defaultdict
from pathlib import Path

from src.pipeline.config import load_config
from src.pipeline.llm_client import DashScopeClient, COST_PER_1M_RMB

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "experiments/因子取值校准"
SYS = """你是核心网联接Agent评测因子树审核员。本质实验只核查现有因子取值，至少保证一级和二级合理，不做额外扩充。固定四维与基本要素。一级指要素的直接子项，二级指其子项。检查分类标准、互斥完备、激活与从属、选取数量、取值是否可区分。叶子无需再分。只看给定树和证据，未展示的深层与约束不可断言缺失。业务类别数不等于独立目标数，基准频率不等于真实分布。区分分类合理与频率可证。对每个一级及其二级集合输出一条。仅返回JSON对象 {"结果":[{"名称":"照抄一级名","结论":"保留或复核或待证三选一","理由":"40字内给具体依据或反例","核查":"35字内给最小验证条件"}]}。复核须有具体结构风险，待证指证据不足以判定分类。不得杜撰数字。"""


def read(p):
    return json.loads(p.read_text(encoding="utf-8-sig"))


def encode(v):
    return json.dumps(v, ensure_ascii=False, sort_keys=True)


def batches():
    tree = read(ROOT / "因子树/因子树.json")
    data = read(ROOT / "docs/因子校准证据汇总.json")
    users = read(ROOT / "data/raw/user_profiles.json")["users"]
    strata = defaultdict(list)
    for u in users:
        a = sorted(u["dim_b_app_behavior"]["app_usage_profile"].values(), reverse=True)
        strata[len(a)].append(a)
    rng = random.Random(61225)
    sample = {k: [list(map(lambda v: round(v, 3), row)) for row in rng.sample(v, min(3, len(v)))]
              for k,v in sorted(strata.items())}
    evidence = {
        "故事线": {"用户画像": data["用户"], "按类别数分层抽样权重，仅检验边界": sample,
                "说明":"300人均3个活跃日，只有聚合值。下表为40条合成记录的路径和临时支线模块，模块还可能来自临时修改。",
                "支线核查":data["支线核查"]},
        "场景任务": {"目录":[[r["业务类型"],r["必填指标"],r["可选指标"]] for r in tree["业务目录"]],
                 "早期网保":data["早期网保"],"说明":"目录只限体验保障，早期网保是合成模板。"},
        "交互过程": {k:data[k] for k in ["早期网保","澄清对话用户轮数","行为变体"]},
        "意图表达":{"请求":data["历史表达请求"]["独立提取匹配结果"],
                 "可判特征":data["增量表达"]["judgeable_features"],"旧标签未匹配":data["增量表达"]["unmatched"],
                 "说明":"旧版汇总只能证明存在残差，不代表现树单项命中率。"},
    }

    def compact(n, depth):
        info = [n["名称"],n["类型"], n.get("下限"),n.get("上限")]
        if n.get("状态"):
            info.append(n["状态"])
        if depth and n["子项"]:
            info.append([compact(c, depth-1) for c in n["子项"]])
        return info

    for d in tree["维度"]:
        for e in d["子项"]:
            names = [n["名称"] for n in e["子项"]]
            for i in range(0,len(names),6):
                targets = names[i:i+6]
                msg = dict(维度=d["名称"],要素=e["名称"],要素类型=e["类型"],同级全貌=names,
                           待审一级=targets,编码="名称、类型、下限、上限、可选状态、下级",
                           结构=[compact(n,2) for n in e["子项"][i:i+6]],
                           证据=evidence[d["名称"]])
                yield msg


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=1)
    ap.add_argument("--model",default="qwen3.8-flash",choices=["qwen3.8-flash","qwen3.7-plus"])
    args = ap.parse_args()
    OUT.mkdir(exist_ok=True, parents=True)
    cfg = load_config()["llm"]
    client = DashScopeClient({**cfg,"max_retries":1,"enable_cache":False},ROOT/"data/cache")
    all_jobs = sorted(batches(),key=lambda x:x["要素"]!="交互轮数")
    path = OUT/"调用记录.jsonl"
    logs = [json.loads(s) for s in path.read_text(encoding="utf8").splitlines()] if path.exists() else []
    cost = sum(x["费用"] for x in logs)
    print(len(all_jobs),sum(len(x["待审一级"]) for x in all_jobs),flush=True)
    for j,job in enumerate(all_jobs[:args.limit]):
        model = args.model
        if any(x["模型"]==model and x["输入"]==json.loads(encode(job)) and x["提示"]==SYS and x["有效"] for x in logs):
            continue
        if cost > 2.85:
            raise SystemExit("费用保护")
        before = client.usage.copy()
        ans = {}
        try:
            ans=client.call_json_sync(model,SYS,encode(job),max_tokens=1800,temperature=0,tag="factor_check")
            rows = ans["结果"]
            valid = Counter(r["名称"] for r in rows)==Counter(job["待审一级"]) and all(
                r["结论"] in ("保留","复核","待证") and r["理由"] and r["核查"] for r in rows)
        except Exception as err:
            print(type(err).__name__,str(err)[:130],flush=True)
            valid=False
        p,c=[client.usage[k]-before[k] for k in ("prompt_tokens","completion_tokens")]
        a,b=COST_PER_1M_RMB[model]
        fee=(p*a+c*b)/1000000
        cost+=fee
        if not p:
            raise SystemExit("无计量结果，停止")
        with path.open("a",encoding="utf8") as f:
            f.write(encode(dict(模型=model,提示=SYS,输入=job,输出=ans,有效=bool(valid),输入量=p,输出量=c,费用=fee))+"\n")
        print(j,job["要素"],bool(valid),p,c,round(cost,5),flush=True)
        if not valid:
            break


if __name__=="__main__":
    main()

