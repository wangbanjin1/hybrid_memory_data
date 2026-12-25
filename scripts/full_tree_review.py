"""Materialize a traceable full-path inventory. Evidence never propagates from parent to child."""
from collections import Counter
from itertools import product
from .full_tree_evidence import (BASE, INDEX, LEAVES, OUT, MEM, SEP, TREE, json, memory, records, jobs, SYS, root)


def check_rules():
    for r in TREE["约束"]:
        source=INDEX[r["前项"]]
        assert r["作用于"] in INDEX and r["命中任一"]
        assert set(r["命中任一"]) <= {c["名称"] for c in source["子项"]}
    for path,node in INDEX.items():
        count=len(node["子项"])
        low,high=node.get("下限"),node.get("上限")
        errors=[]
        if None in (low,high):
            errors.append("缺少上下限")
        elif not 0<=low<=high<=count:
            errors.append(f"范围 {low}–{high} 与 {count} 个子项不符")
        elif node["类型"] in ("单选","互斥选择") and (low,high)!=(1,1):
            errors.append("单选数量异常")
        elif node["类型"]=="组合" and (low,high)!=(count,count):
            errors.append("组合数量不符")
        if len(set(c["名称"] for c in node["子项"]))!=count:
            errors.append("同层重名")
        if bool(count)==(node["类型"] in ("叶子","取值")):
            errors.append("节点类型与子项不符")
        if errors:
            yield path,"、".join(errors)


def valid_memory(path,counts,*,history=True,placeholder=False,cross=False,evidence=True):
    # Test the five restrictions for this subtree. Counts are ordered by episodic, semantic, procedural.
    if path not in LEAVES or not path.startswith(MEM+SEP):
        return False
    if len(counts)!=3 or any(type(c)!=int or c<0 for c in counts):
        return False
    total=sum(counts)
    if path==MEM+SEP+"无需记忆":
        return total==0
    if not history or placeholder or cross or not evidence or not total:
        return False
    tier=path.split(SEP)[5]
    if tier!=["","单条记忆（1条）","双条记忆（2条）","多条记忆（≥3条）"][min(total,3)]:
        return False
    kind=path.split(SEP)[7]
    want={"仅情景记忆":(1,0,0),"仅语义记忆":(0,1,0),"仅程序记忆":(0,0,1),
          "情景与语义":(1,1,0),"情景与程序":(1,0,1),"语义与程序":(0,1,1),"三类记忆协同":(1,1,1)}
    if tuple(int(v>0) for v in counts)!=want[kind]:
        return False
    active=[x for x in counts if x]
    return not path.endswith("要求各类数量配比均衡") or max(active)-min(active)<=1


def memory_check():
    paths=[p for p in LEAVES if p.startswith(MEM+SEP)]
    assert len(paths)==21
    results={}
    for p in paths:
        cases=[v for v in product(range(7),repeat=3) if sum(v)<=6 and valid_memory(p,v)]
        assert cases
        best=min(cases,key=lambda v:(sum(v),v))
        for flag,value in [("history",False),("placeholder",True),("cross",True),("evidence",False)]:
            assert valid_memory(p,best,**{flag:value})==p.endswith("无需记忆")
        results[p]=dict(合法例=best,通过向量数=len(cases))
    for types in ("情景与语义","情景与程序","语义与程序","三类记忆协同"):
        group=[p for p in paths if types in p and "召回配比要求" in p]
        coverage,balanced=sorted(group,key=lambda p:p.endswith("配比均衡"))
        for amount in range(3,7):
            sets=[{x for x in product(range(amount+1),repeat=3) if sum(x)==amount and valid_memory(p,x)}
                  for p in (coverage,balanced)]
            assert sets[1] <= sets[0]
            assert (sets[0]==sets[1])==(amount==3 or (types=="三类记忆协同" and amount==4))
    return results


def external(path,old,stats):
    d,e,name,*rest=path.split(SEP)
    last=rest[-1] if rest else name
    parent=path.split(SEP)[-2]
    no="证据不足"
    weak="间接线索"
    yes="直接观测"
    if path.startswith(MEM+SEP):
        if last=="无需记忆":
            return no,"30 道不可答题仍可能要求查历史，不能当作无需记忆"
        if "召回配比要求" in path:
            return no,"未标目标记忆的逐类条数，不能检验配比"
        if "程序" in last:
            return no,"未标可复用的操作经验及条数"
        if last=="仅语义记忆" and "单条记忆" in path:
            return weak,"30 道偏好题中 19 道只有一条标注发言，不能证明单条语义记忆"
        if last=="仅情景记忆":
            counts={"单条记忆（1条）":20,"双条记忆（2条）":82,"多条记忆（≥3条）":25}
            return weak,f"时间推理题中 {counts[rest[2]]} 道落在此证据会话档，未标纯情景记忆"
        return no,"证据会话数不能证明记忆类别、数量或跨类联合"
    if len(rest)<=1:
        return old[path]
    if parent=="业务类型":
        key={"游戏":"mobile_game","开直播":"live_streaming","看直播":"watch_live","会议":"meeting",
             "短视频":"short_video","视频":"vod_streaming"}.get(last)
        if key:
            return weak,f"画像中 {stats['画像']['类别人数'][key]}/300 人有相应使用记录，未标保障请求"
        if last in ("语音通话","视频通话"):
            return weak,"84 人有网络通话记录，聚合类别未拆语音和视频"
    if parent=="直播角色" and last in ("开播","观看"):
        return weak,"画像有 72 人开播、74 人观看直播，缺少保障目标绑定"
    if parent=="历史输入形态" and last=="自然语言" and "仅对话" in path:
        return yes,"LongMemEval 的 470 道可答题以历史对话为证据"
    if parent=="干扰事件类型" and last=="闲聊":
        return weak,"TACT 有 563 段任务中穿插闲聊，未标记忆干扰因果"
    if parent=="历史回溯距离":
        return weak,"C3 第 25 条引用第一轮第二篇，缺统一距离阈值及单据时间"
    if parent=="目标时段覆盖" and last=="跨时段":
        return weak,"画像各有 2–5 个活跃小时条目，未绑定同一目标"
    if parent=="应用与子业务" and last=="多应用同用途":
        return weak,"76 人单类别多应用，未标同请求相同用途"
    if parent=="业务优先级" and last=="指定顺序":
        return weak,"C3 第 114 条指定处理顺序，未标多项保障优先级"
    if parent=="是否存在条件依赖" and last=="是":
        return weak,"C3 第 102 条有条件触发查询，未标网保多任务"
    if parent=="参数合法性" and last=="约束冲突":
        return weak,"RUT 有 235 条约束矛盾变体，不限定保障参数"
    if parent=="参数调整方式" and last=="绝对赋值":
        return weak,"C3 第 3 条给出明确数值，属跨域对照"
    if parent=="变化轨迹" and last=="明确修改":
        return weak,"LongMemEval 有 72 道可答知识更新题，未标长期偏好修改"
    if parent=="是否引用外部或历史信息" and last=="是":
        return yes,"C3 第 25 条明确引用第一轮结果"
    if parent=="是否提及时间" and last=="是":
        return weak,"C3 第 202 条提到明天，非保障时间"
    if parent=="是否对象错误" and last=="是":
        return yes,"C3 第 174 条用户承认地点记错"
    if parent=="是否参数错误" and last=="是":
        return weak,"RUT 有 232 条虚构参数变体，未标网保参数"
    if parent=="是否给出数值或档位" and last=="是":
        return weak,"C3 第 3 条修改金额，未标体验参数"
    if parent=="同时表达互不依赖的多个任务" and last=="是":
        return weak,"TACT 有 64 个跨域用户轮，独立性未标"
    if parent=="历史依据是否存在" and last=="是":
        return yes,"LongMemEval 470 道可答题有指定证据会话"
    if parent=="历史依据是否存在" and last=="否":
        return weak,"30 道不可答题中 21 道无标注发言，未必属于指代"
    if parent=="合法候选数" and last=="≥2":
        return weak,"澄清基准有实体歧义题，未提供可执行候选数"
    if name=="事件执行状态":
        return no,"缺少同一网保办理事件的状态、回执及反馈归因"
    if e=="状态演进":
        return no,"缺少同一用户的形成、延续和变更标注，不能判定该轨迹"
    if e=="事件关系" and "存在支线" in path:
        return no,"用户涉及多类业务不能证明独立支线、触发原因或依赖关系"
    if "固定周期" in path:
        return no,"300 人均仅有三个活跃日，缺少连续同目标发生序列"
    if e=="业务约束":
        return no,"未取得同一请求的业务对象、权益与时段联合标注"
    if d=="场景任务":
        return no,"缺少绑定该业务目标的具体网保请求及执行参数"
    if d=="意图表达":
        return no,"现有标签和抽样片段不足以判该条件，未标注不能推断否定值"
    return no,"缺少同时满足这条路径前提的事件级标注"



def build():
    old={}
    levels={"-":"证据不足","间":"间接线索","直":"直接观测"}
    paths=json.loads((BASE/"审核路径.json").read_text(encoding="utf8"))
    for (d,e,name,opts),line in zip(paths,(BASE/"判定依据.txt").read_text(encoding="utf-8-sig").splitlines(),strict=True):
        key,codes,note,*_=line.split("|")
        assert name==key
        for opt,code in zip(opts or [None],codes,strict=True):
            p=SEP.join([d,e,name]+([opt] if opt else []))
            assert p in INDEX
            if p in LEAVES:
                old[p]=(levels[code],note)
    assert len(old)==220
    issues=dict(check_rules())
    checks=memory_check()
    stats=json.loads((OUT/"外部统计.json").read_text(encoding="utf8"))
    if (root/"data/cache/external_longmemeval_oracle.json").exists():
        assert json.loads(json.dumps(memory()))==stats["LongMemEval"]
    valid_jobs=list(jobs(stats))
    models={}
    for r in records():
        if r["有效"] and r["批次"] in valid_jobs and r["提示"]==SYS:
            models.update(zip(r["批次"]["路径"],r["输出"]["逐项"],strict=True))
    assert not models or set(models)<=set(LEAVES)
    rows=[]
    for path, node in INDEX.items():
        prefix=path.split(SEP)
        chain=[INDEX[SEP.join(prefix[:j])] for j in range(1,len(prefix)+1)]
        relevant=[r["编号"] for r in TREE["约束"] if any(path==r[k] or path.startswith(r[k]+SEP)
                  for k in ("作用于","前项"))]
        row=dict(路径=path,类型=node["类型"],状态=node.get("状态"),条件=node.get("条件"),
                 下限=node.get("下限"),上限=node.get("上限"),子项=[x["名称"] for x in node["子项"]],
                 关联规则=relevant,结构问题=issues.get(path,""))
        if not node["子项"]:
            level,note=external(path,old,stats)
            row.update(证据等级=level,依据=note,沿途条件=[n["名称"]+" · "+n["条件"] for n in chain if n.get("条件")],
                       模型初审=models.get(path))
        rows.append(row)
    out=dict(节点=rows,约束=TREE["约束"],记忆边界验证=checks)
    (OUT/"递归核查.json").write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding="utf8")
    leaves=[r for r in rows if "依据" in r]
    print(len(rows),len(leaves),len(models),Counter(r["证据等级"] for r in leaves))
    assert len({r["路径"] for r in leaves})==len(LEAVES)
    lines=["# 全树取值核查","", "[重点结论](因子取值实证校准实验.md) · [记忆需求形态](记忆需求形态实证.md) · [完整路径与激活条件](../experiments/因子取值校准/外部实证/完整树/递归核查.json)","",
           "每条叶子按完整父路径判定。同名取值分别计数。直接观测仅指该现象在外部数据出现过，不能证明整条路径联合命中。较深分支不继承父节点的证据。未观测不代表不合理。","",
           "| 维度 | 节点 | 终端路径 | 直接观测 | 间接线索 | 证据不足 |","|---|---|---|---|---|---|"]
    for d in TREE["维度"]:
        key=d["名称"]
        a=[r for r in rows if r["路径"].split(SEP)[0]==key]
        c=Counter(r["证据等级"] for r in a if "证据等级" in r)
        lines.append(f"| [{key}](#{key}) | {len(a)} | {sum(c.values())} | {c['直接观测']} | {c['间接线索']} | {c['证据不足']} |")
    lines.extend(["","## 结构检查","","共核对 31 条约束的前项、目标和触发值引用。引用全部存在。仅记忆子树的五条关联规则另做局部行为测试，未执行全树联合求解。","","| 位置 | 发现 |","|---|---|"])
    lines.extend(f"| {p} | {v} |" for p,v in issues.items())
    prev=()
    for row in leaves:
        d,e,*rest=row["路径"].split(SEP)
        if not prev or prev[0]!=d:
            lines.extend(["","## "+d])
        if prev!=(d,e):
            lines.extend(["","### "+e,"","| 相对路径 | 证据 | 依据或缺口 |","|---|---|---|"])
        prev=(d,e)
        lines.append("| "+" → ".join(rest)+" | "+row["证据等级"]+" | "+row["依据"]+" |")
    (root/"docs/全树取值核查.md").write_text("\n".join(lines)+"\n",encoding="utf8")
    mem=["","## 21 条完整路径的结构验证","","下表用（情景、语义、程序）表示数量。向量只是边界测试输入，不能算作外部实证。枚举总数 0 至 6 的 84 个非负整数向量。每条路径至少命中一个向量，表中只列一个最小例。","","| 路径 | 合法例 | 合法向量数 | 外部证据 |","|---|---|---|---|"]
    for p,x in checks.items():
        short=p.removeprefix(MEM+SEP).replace("需要记忆 / 记忆需求数量 / ","").replace("记忆类型组合 / ","").replace("召回配比要求 / ","")
        mem.append(f"| {short} | {x['合法例']} | {x['通过向量数']} | {external(p,old,stats)[0]} |")
    target=root/"docs/记忆需求形态实证.md"
    if target.exists():
        top=target.read_text(encoding="utf-8-sig").split("## 21 条完整路径")[0].rstrip()
        target.write_text(top+"\n"+"\n".join(mem)+"\n",encoding="utf8")


if __name__=="__main__":
    build()
