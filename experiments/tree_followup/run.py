"""From repo root: python experiments/tree_followup/run.py"""
import collections
import json
import random
import sys
from pathlib import Path
from unittest.mock import patch

OUT=Path(__file__).resolve().parent
sys.path.insert(0,str(OUT.parents[1]/"因子组合实验"))
import routing as r

codes=list(r.tasks)
seeds=r.policies()["随机种子"]
cases={
9:"跨时段 运行质量 仅单据 P3_012",
10:"相对时间 提前 P3_006",
12:"场所 对话与单据 同一场次 两者都有 P3_011",
13:"同日 跨时段 P3_011",
19:"用户自主选择 稳定高频 同配置 P3_002",
30:"开直播 分辨率 P2_007 P3_002",
31:"开直播 分辨率 P2_023 P3_002"
}
for j,(a,b) in enumerate([
 ("开直播 大型 按惯例","开直播 大型 整点"),
 ("视频通话 对词","开直播 开播"),
 ("会议 例会 假日","会议 值班 假日"),
 ("会议 路演","会议 短会"),
 ("开直播 上麦","看直播 观看"),
 ("开直播 高密 可协商 分辨率","开直播 高密 不可降低 分辨率")]):
    for offset in (0,2):
        cases[36+4*j+offset]=a+" P3_005"
        cases[37+4*j+offset]=b+" P3_002"

def anchors(i):
    x=cases[i].split()+["单业务"]
    if i not in [30,31]:
        x+=["已有","已结束","P2_002"]
    if i>=36:
        x+=[r.tree["任务审核"][i]["证据"],"业务处置","仅对话","明确约定","条件相同","无反馈"]
    def locate(v):
        if v=='假日':return r.paths["业务场景 / 时间要求 / 节假日 / 是"]
        if v.startswith('P'):v=r.domain[v[:2]][v]
        return r.by[v]
    z={locate(v) for v in x}
    if i>=36:z.add(r.at("处理经验变更","保持"))
    return z

def candidate(i,rng):
    # Fix only explicit input branches before expanding the tree. No edits to results.
    force=anchors(i)
    full=r.full
    def driver(rand,prior):
        return full(rand,force)
    mode=list(r.tasks.values())[i]["modes"][0]
    with patch.object(r,"full",driver):
        p=r.plan(rng,r.modes.index(mode))
    if not p or not force.issubset({a for leaf in p["z"] for a in r.chain[leaf]}):return None
    if i in (30,31) and p["f"].get("参数合法性")!="套餐超限":return None
    if i>=36 and p["f"].get("历史方法")!=r.tree["任务审核"][i]["证据"]:return None
    return p

def select(p,pool):
    f=p['f']
    ids=[k for k in r.match(p) if (codes[k].startswith("E4_"))==(pool=="holdout")]
    options=[x for x in r.planner.candidates(f,dict(activity=p["act"],pool=pool),{}) if codes.index(x["id"]) in ids]
    story={k:v for k,v in f.items() if k in r.planner.HISTORY_KEYS}
    cap=dict(events=20,days=365,requests=1,ratio=int(any(x["track"]=="依赖" for x in options)))
    initial,minimum=r.planner.base_cost(story)
    if r.planner.event_count(initial,minimum)>20 or r.planner.span_days(story)>365:return ids,[],None
    result=r.planner.solve(options,story,cap,r.planner.budget(cap),{},10000)
    chosen=[codes.index(x["id"]) for x in result["selected"]]
    assert sum(result["actual"][k] for k in ["独立","依赖"])<=1
    assert result["events"]<=20 and not result["truncated"]
    return ids,chosen,result['events']

def run():
    raw=r.read("因子组合实验/规划记录.json")
    added=r.read("因子组合实验/引导补充.json")
    original=set()
    for p in raw:
        assert r.match(p)==p['tasks']
        original.update(p['tasks'])
    allhits=original.union(*(p["tasks"] for p in added))
    assert set(cases)==set(range(len(codes)))-allhits
    natural=[]
    for seed in seeds:
        rng=random.Random(20000+seed)
        for j in range(512):
            p=r.plan(rng,j)
            if p is None:continue
            ids,selected,cost=select(p,'regular')
            hids,hselected,hcost=select(p,'holdout')
            natural.append([seed,j,ids,selected,cost,hids,hselected,hcost])
    (OUT/'independent.json').write_text(json.dumps(natural),encoding='utf8')
    rows=[]
    for i in sorted(cases):
        pool="holdout" if codes[i].startswith("E4_") else "regular"
        for seed in seeds:
            rng=random.Random(seed*10000+i)
            count=hit=offered=0
            first=None
            for j in range(32):
                p=candidate(i,rng)
                if not p:continue
                count+=1
                ids,selected,cost=select(p,pool)
                offered+=int(i in ids)
                if i in selected:
                    hit+=1
                    if first is None:first=dict(attempt=j+1,leaves=p['z'],activity=p['act'],ids=ids,selected=selected,cost=cost)
            rows.append(dict(task=codes[i],i=i,seed=seed,pool=pool,attempts=32,retained=count,matched=offered,selected=hit,first=first))
        print(i,count,offered,hit,flush=True)
    (OUT/'directed.json').write_text(json.dumps(rows,ensure_ascii=False,indent=1),encoding="utf8")
def report():
    records=json.loads((OUT/"directed.json").read_text())
    independent=json.loads((OUT/"independent.json").read_text())
    archive=[]
    for name in ("规划记录","引导补充"):
        for p in r.read("因子组合实验/"+name+".json"):
            ids,selected,cost=select(p,"regular")
            archive.append([name,p["seed"],p["index"],ids,selected,cost])
    (OUT/"archive_selection.json").write_text(json.dumps(archive,ensure_ascii=False),encoding="utf8")
    original={i for x in archive for i in x[3]}
    chosen={i for x in archive for i in x[4]}
    hit={i for x in independent for i in x[2]+x[5]}
    taken={i for x in independent for i in x[3]+x[6]}
    targeted={x["i"] for x in records if x["selected"]}
    selected_all=chosen|targeted
    assert not original&targeted
    assert all(r["first"]["cost"]<=20 for r in records if r["first"])
    assert all((r["pool"]=="holdout")==codes[i].startswith("E4") for r in records if r["first"] for i in r["first"]["selected"])
    sums=lambda rows,key:sum(x[key] for x in rows)
    lines=["# 因子树任务缺口补测","",
        f"原主池及引导补充共命中 {len(original)}/65 项，单条容量筛选后保留 {len(chosen)} 项。定向补测使另外 {len(targeted)} 项至少入选一次。合并后 {len(selected_all)}/65 项在规则层有入选记录。",
        "", "## 自然流和定向流分开统计","",
        "| 来源 | 尝试或输入 | 可继续检查 | 候选种类 | 入选种类 |",
        "|---|---:|---:|---:|---:|",
        f"| 归档主池与引导补充 | {len(archive)} | {len(archive)} | {len(original)} | {len(chosen)} |",
        f"| 新增独立流 | 2560 | {len(independent)} | {len(hit)} | {len(taken)} |",
        f"| 定向流，仅计目标 | {len(records)*32} | {sums(records,'retained')} | {len({x['i'] for x in records if x['matched']})} | {len(targeted)} |",
        "",f"独立流相对归档新增 {len(hit-original)} 项，留出对照命中 {len({t for x in independent for t in x[5]})}/12。定向流共有 {sums(records,'matched')} 条目标匹配、{sums(records,'selected')} 条目标入选。定向试验只检验可达性，不能代表自然采样频率或模型能力。",
        "", "## 逐项检查","",
        "| 编号 | 目标任务 | 池 | 保留 | 匹配 | 入选 | 入选种子数 / 5 |",
        "|---|---|---|---:|---:|---:|---:|"]
    for i in sorted(cases):
        sub=[x for x in records if x["i"]==i]
        lines.append(f"| {i} | {list(r.tasks.values())[i]['title']} | {sub[0]['pool']} | {sums(sub,'retained')} | {sums(sub,'matched')} | {sums(sub,'selected')} | {sum(bool(x['selected']) for x in sub)} |")
    lines += ["","## 复核口径","",
        "- 在仓库根目录执行 python experiments/tree_followup/run.py。沿用归档五个种子，新增独立流各 512 次，用原种子加 20000。定向流按原种子乘 10000 加任务序号分流，每项每种子 32 次，常规与留出分别核算。",
        "- 定向流只替换树展开前的分支选择。原有剪枝、业务校验、历史方法核对和任务匹配仍执行。父节点通过后代路径确认。首轮误把“同一场次”当成叶子，首轮结果只用于排错。",
        "- 单条历史容量按 20 个事件、365 天、最多 1 道请求设置。有依赖候选优先给依赖题，否则给独立题。节点检查不占题量。这里只核对规划下界，未验证实际重复事件、证据内容、跨用户去重或模型行为。",
        "- archive_selection.json 依次记录来源、种子、归档序号、候选、入选、事件下界。independent.json 依次为种子、从零计的尝试序号、常规候选、入选、事件下界、留出候选、入选、事件下界。directed.json 按任务、种子汇总并记录首条入选的树节点编号。任务和节点编号均沿用原归档，从零起算。"]
    (OUT/"补测报告.md").write_text("\n".join(lines)+"\n",encoding="utf8")

if __name__=="__main__":
    run()
    report()
