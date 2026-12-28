"""默认只读核查 Bench。--stage 核查隔离版，--init-baseline 仅初始化无指纹的新构建。"""
from pathlib import Path
from datetime import datetime
from collections import Counter
import argparse, hashlib, json
from src.assessment_plan.evidence_paths import canonical
from scripts.rebuild_bench import ROOT, WORK, rows, load, dump
from scripts.service_usage import CONFIG, STAGE, FREQ, USE, band
from scripts.migrate_review_batches import require

STAGING = WORK / "publish"
LIVE = ROOT / "runs"


def digest(obj):
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def revision(tree=None):
    if tree is None:
        tree = load(ROOT / "因子树/因子树.json")
    nodes = {}
    def visit(n):
        require(n["路径"] not in nodes, "重复因子路径 " + n["路径"])
        nodes[n["路径"]] = digest({**n, "子项":[x["名称"] for x in n["子项"]]})
        for child in n["子项"]:
            visit(child)
    for root in tree["维度"]:
        visit(root)
    return dict(节点=nodes, 约束=digest([tree[x] for x in ("约束","派生","业务目录","任务审核","交互路径","记忆模式")]),
                模拟配置=digest(CONFIG), 业务配置=digest(load(ROOT/"configs/default.json")))


def affected(before, after, paths):
    reasons = [k for k in after if k!="节点" and before.get(k)!=after[k]]
    a,b=before["节点"], after["节点"]
    changed={k for k in a.keys()|b.keys() if a.get(k)!=b.get(k)}
    paths = canonical(paths)
    unknown = set(paths) - a.keys() - b.keys()
    reasons.extend("未知路径 " + k for k in sorted(unknown))
    return reasons+sorted(k for k in changed if any(p==k or p.startswith(k+" / ") for p in paths))


def check_story(s, plan, inputs, agent):
    uid = s["persona_id"]
    stream = s["dynamic_stream"]
    events = stream["events"]
    usage = stream["service_usage"]
    indexed = {x["编号"]:x for x in events}
    require(len(events)==len(indexed), uid+" 事件编号重复")
    demo = uid.startswith("REAL_")
    hist = s["stage_a_events"]
    count = sum(x["carrier"]=="ticket" for x in hist)
    require(count == plan["计划历史单据"] and usage["初始记录数"]==len(hist),uid+" 历史预算")
    if hist:
        dates = [datetime.fromisoformat(x["timestamp"]).date() for x in hist]
        days = ((datetime.fromisoformat(next(x for x in events if x["类型"]=="当前会话")["发生时刻"]).date()-min(dates)).days
                if demo else (max(dates)-min(dates)).days+1)
        require(days==plan["历史天数"] and band(count,days)==plan["频率"],uid+" 使用频率")
        require(plan["阶段"]!="首次使用",uid+" 初态")
    for key,prefix in (("阶段",STAGE),("频率",FREQ)):
        require(usage[key]==plan[key] and prefix+plan[key] in s["factor_paths"], uid+key)
    if not demo:
        dates=sorted(e["timestamp"][:10] for e in hist if e.get("usage_origin"))
        require(dates==plan["补充使用日期"], uid+" 使用日期")
    tickets = set()
    linked = set()
    scheduled = {}
    for ev in events:
        eid = ev["编号"]
        if ev.get("单据"):
            payload=ev["内容"]
            start,end,upload=[datetime.fromisoformat(payload[k]) for k in ("start_time","end_time","uploaded_at")]
            require(start<end<upload and ev["可见时刻"]==payload["uploaded_at"] and
                    60<=(upload-end).total_seconds()<=1200,uid+eid+" 上报")
            tickets.add(eid)
            continue
        cid=stream["session_cases"][eid]
        row=inputs[uid,eid]
        visible=[x["编号"] for x in row["可见历史"]]
        if ev.get("执行方式")=="阶段快照":
            require(len(row["分阶段历史"])==2 and all(x["可见时刻"]<=row["时间"]
                for part in row["分阶段历史"].values() for x in part),cid+" 阶段隔离")
            continue
        expected={x["编号"] for x in events if x.get("执行方式")!="阶段快照" and x["可见时刻"]<row["时间"]}
        require(set(visible)==expected and len(visible)==len(expected),cid+" 连续历史")
        scheduled[cid]=row["首轮输入"]
        if not demo:
            require(plan["运行安排"][cid]==ev["运行情况"],cid+" 运行计划")
        for r,t in zip(ev["运行情况"],ev["参考动作"][-1]["模板"],strict=True):
            require(USE+r["状态"] in s["factor_paths"],cid+" 叶子")
            if demo:
                choice=plan["运行安排"][eid]
                require(choice==r["状态"] or choice==r.get("单据"),cid+" 指定运行")
            if r["状态"] in ("未采纳","采纳后未使用"):
                require("单据" not in r,cid)
                continue
            key=r["单据"]
            x=indexed[key]
            data=x["内容"]
            require(key not in linked and x["来源会话"]==eid and data["app_id"]==t["app"]
                    and data["sub_service"]==t["用途"] and x["子线"]==ev["子线"],cid+" 应用关联")
            require(data["start_time"][:10]==t["target_date"] and data["start_time"][11:16]==t["start_time"]
                    and data["duration_min"]==t["duration_min"] and x["发生时刻"]>=ev["发生时刻"],cid+" 运行时间")
            changed=any(data["params"].get(k)!=v for k,v in t["参数"].items() if v is not None)
            require(changed==(r["状态"]=="调整后运行"),cid+" 运行参数")
            linked.add(key)
    require(len(tickets)==stream["ticket_count"] and len(linked)==usage["会话后单据"]
            and linked=={e["编号"] for e in events if e.get("来源会话")},uid+" 单据总数")
    chain=agent["continuous_stream"]
    require(len(chain)==len(scheduled)+len(tickets) and chain==sorted(chain,key=lambda x:x["时间"]),uid+" 串行输入")
    actual={e["内容"]["case_id"]:e["内容"]["user_turn1"] for e in chain if e["类型"]=="会话"}
    for cid,value in scheduled.items():
        if isinstance(value,dict) and isinstance(actual.get(cid),str):
            actual[cid]=json.loads(actual[cid])
    require(actual==scheduled,uid+" 会话输入")
    return Counter(故事线=1,会话=len(stream["session_cases"]),连续会话=len(scheduled),历史单据=count,
                   单据=len(tickets),会话关联=len(linked),**{plan["频率"]:1})


def audit(root, stamp=False, *, now=None, report=None, expected=None):
    if now is None:
        now=revision()
    stats=Counter()
    drift={}
    folders=[f for f in sorted(root.glob("batch_*")) if (f/"user_plans.json").exists()]
    require(bool(folders),"没有可核验的批次")
    stamps=[f/"usage_revision.json" for f in folders]
    if report is not None:
        require(not any(report.resolve().is_relative_to(p.resolve()) for p in (root, STAGING, LIVE)),
                "报告不能写入批次目录")
        require(not report.exists(), "报告已存在，请指定新路径")
    if stamp:
        require(root.resolve()!=LIVE.resolve(), "禁止在线上初始化基线")
        require(not any(f.exists() for f in stamps),"已有基线，禁止覆盖")
    else:
        require(all(f.is_file() for f in stamps),"缺少基线，不能核验")
    all_ids=set()
    for folder in folders:
        records=load(folder/"user_plans.json")
        plans={p["persona_id"]:p for p in records}
        require(len(records)==len(plans) and all_ids.isdisjoint(plans),folder.name+" 故事线编号重复")
        all_ids.update(plans)
        inputs={(r["故事线"],r["会话"]):r for r in rows(folder/"session_inputs.jsonl")}
        old=load(folder/"usage_revision.json") if not stamp else now
        seen=set()
        for f in (folder/"eval_ground_truth").glob("*.jsonl"):
            agents={a["persona_id"]:a for a in rows(folder/"agent_inputs"/f.name)}
            for s in rows(f):
                uid=s["persona_id"]
                p=plans[uid]
                require(uid not in seen,uid)
                seen.add(uid)
                reasons=affected(old,now,s["factor_paths"]+p.get("factor_paths",[]))
                if reasons:
                    drift[uid]=reasons
                else:
                    stats.update(check_story(s,p["service_usage_plan"],inputs,agents[uid]))
        require(seen==plans.keys(),folder.name)
    if report is not None:
        dump(report,drift)
    print(dict(stats), "需重新审核",len(drift))
    require(not drift,"查看受影响故事线清单")
    if expected is None:
        expected = (177, 2044) if root.resolve() == LIVE.resolve() else (117, 1380)
    require((stats["故事线"], stats["会话"]) == expected,"故事线或会话总数异常")
    if stamp:
        for f in stamps:
            with f.open("x", encoding="utf8") as out:
                json.dump(now,out,ensure_ascii=False,indent=2)
    return stats


if __name__=="__main__":
    arg=argparse.ArgumentParser()
    arg.add_argument("--stage",action="store_true")
    arg.add_argument("--init-baseline",action="store_true")
    arg.add_argument("--report",type=Path)
    arg.add_argument("--tree",type=Path)
    args=arg.parse_args()
    if args.init_baseline and (not args.stage or args.tree):
        arg.error("新建基线只允许 --stage 且不能指定因子副本")
    audit(STAGING if args.stage else LIVE,args.init_baseline,
          now=revision(load(args.tree)) if args.tree else None,report=args.report)

