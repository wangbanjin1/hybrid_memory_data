"""Replay the archived five-method calibration. Run as python -m scripts.factor_justification."""
import json
import re
from collections import Counter, defaultdict
from itertools import combinations, product


from scripts.external_factor_evidence import rows, root
from scripts.full_tree_review import OUT, SEP, memory_check
from scripts.full_tree_evidence import walk
from src.assessment_plan.factors import DEFAULT, RULES
from src.assessment_plan.planner import thresholds, matches
from src.pipeline.memory_state_machine import (init_cold_memory_state, _upsert_preference,
    _expire_ttl_rules, classify_frequency_band)
from src.pipeline.rule_engine import BusinessRuleEngine

DEST = root / "experiments/因子取值校准/五类论证"


def read(p):
    return json.loads(p.read_text(encoding="utf-8-sig"))


# 同版回放五类论证。现树校验入口见 scripts.factor_transition。
ARCHIVE = read(root / "因子树/因子取值五类论证/因子树/因子树.json")
INDEX = {n["路径"]:n for d in ARCHIVE["维度"] for n in walk(d)}
LEAVES = [p for p,n in INDEX.items() if not n["子项"]]
TASKS = read(DEST / "历史任务条件.json")


def observations():
    users = read(root / "data/raw/user_profiles.json")["users"]
    weights = [sorted(u["dim_b_app_behavior"]["app_usage_profile"].values(), reverse=True) for u in users]
    assert len(set(u["user_id"] for u in users)) == len(users) == 300
    top = {str(p): [sum(sum(w[:k]) >= sum(w)*p/100 for w in weights) for k in range(1,5)]
           for p in (90,95,99)}
    noise, gaps = [], []
    for r in rows("B1_TACT/datasets/TACT_multiwoz/test.jsonl"):
        labels = [m["annotation"].lower() for m in r["generated_dialogue"] if m["speaker"] == "USER"]
        noise.append(labels.count("chitchat"))
        seen = {}
        for i, label in enumerate(labels):
            if " " in label:
                continue
            if label.startswith("find_"):
                seen[label[5:]] = i
            elif label.startswith("book_") and label[5:] in seen:
                gaps.append(i-seen[label[5:]]-1)
                break
    data = read(root / "data/cache/external_longmemeval_oracle.json")
    answerable = [x for x in data if not x["question_id"].endswith("_abs")]
    sessions = [len(set(x["answer_session_ids"])) for x in answerable]
    turns = [sum(bool(m.get("has_answer")) for s in x["haystack_sessions"] for m in s) for x in answerable]
    assert (len(noise),len(sessions)) == (680,470)
    def tails(values, cuts):
        return {str(n):sum(x>=n for x in values) for n in cuts}
    return {"画像累计达标":top, "闲聊":tails(noise,range(6)), "查找到预订间隔":tails(gaps,range(9)),
            "证据会话":tails(sessions,range(1,6)), "证据发言":tails(turns,range(1,6)),
            "三档换档":sum(min(a,3)!=min(b,3) for a,b in zip(sessions,turns))}


def probe(task, activity="medium", **changes):
    limits = thresholds({"activity":activity})
    vals = {">=H":limits["H"],">=C":limits["C"],"positive":1,"weak":1}
    f = {"P2":"P2_002","P3":"P3_001","交互模式":next(iter(task["modes"]),"")}
    f.update({k:vals.get(v,v.split("|")[0]) for k,v in task["conditions"].items()})
    if task["conditions"].get("复杂表达")=="是":
        f["P1"]="P1_001"
    if task["conditions"].get("降档例外")=="是":
        f["画质要求"]="坚持原画"
    return not list(matches({**f,**changes},task,limits))


def contrasts(tasks=TASKS, index=INDEX):
    hits = defaultdict(list)
    ok = 0
    for task in tasks.values():
        ok += probe(task)
        for path in task["检查路径"]:
            key = path.split(SEP)[-1]
            if path not in index or key not in task["conditions"]:
                continue
            options = [x["名称"] for x in index[path]["子项"] if not x["子项"]]
            if key == "有效重复次数":
                # 四档同时含叶子和组合，按各任务的数值区间另验。
                continue
            verdict = {x:probe(task, **{key:x}) for x in options}
            if len(set(verdict.values()))==2:
                for x,v in verdict.items():
                    other = next(y for y in options if verdict[y]!=v)
                    title = re.sub(r"（[A-Za-z][^）]*）","",task["title"])
                    hits[path+SEP+x].append(f"「{title}」条件匹配：{x}{'通过' if v else '未过'}，{other}{'未过' if v else '通过'}")
    return ok,dict(hits)


def states():
    result = {}
    for activity,bands in DEFAULT["memory"]["frequency_bands_by_activity"].items():
        lim = thresholds({"activity":activity})
        h,c = lim["H"],lim["C"]
        def run(ids, explicit=False, clock=None):
            state = init_cold_memory_state()
            for i in ids:
                _upsert_preference(state,"tencentmeeting","会议","全局",{"resolution":720},str(i),
                    "2026-01-01T00:00:00","ticket",explicit,bands,expires_at="2026-01-02T00:00:00")
            if clock:
                _expire_ttl_rules(state,clock)
            p = next(iter(state["semantic_memory"]["preferences"].values()),{})
            return [p.get("occurrence_count",0),p.get("status","expired")]
        result[activity] = {"习惯":h,"周期":c,"频次":[classify_frequency_band(n,bands) for n in range(h+2)],
            "连续写入":[run(range(n)) for n in range(1,h+2)], "重复来源":run([1,1]), "直接约定":run([1],True),
            "到期":[run([1],True,t)[1] for t in ("2026-01-01T23:59:59","2026-01-02T00:00:00","2026-01-02T00:00:01")],
            "任务对照":[[probe(TASKS[t],activity,有效重复次数=n) for t in ("M1_POS_FREQ_HABIT","M1_PERIODIC")] for n in range(9)]}
    return result


def business():
    engine = BusinessRuleEngine(RULES)
    names = {b["cn"]:k for k,b in RULES["businesses"].items()}
    names.update({"看直播":"video","语音通话":"voip","视频通话":"voip"})
    out = {}
    for p in LEAVES:
        if p.split(SEP)[-2]!="业务类型":
            continue
        name = INDEX[p]["名称"]
        key = names[name]
        b = RULES["businesses"][key]
        out[name] = {"映射":b["cn"], "空参数检查":engine.validate_kqi(key,{})}
    res = RULES["businesses"]["openlive"]["resolutions"]
    check = {str(x):engine.validate_kqi("openlive",{"resolution":x,"rtt_ms":50}) for x in res+[max(res)+1]}
    caps = {b["cn"]:b["max_resolution_by_business"]["openlive"] for b in RULES["packages"].values()}
    return {"业务":out,"开直播":check,"套餐上限":caps}

def logic():
    intervals = list(combinations(range(5),2))
    events, periods = Counter(),Counter()
    for (a,b),(c,d) in product(intervals,repeat=2):
        same = (a,b)==(c,d)
        inside = (a<=c and b>=d) or (c<=a and d>=b)
        gap = max(a,c)-min(b,d)
        events["同时发生" if same else "完全包含" if inside else "先后发生" if gap>=0 else "部分重叠"]+=1
        periods["包含" if inside else "连续" if gap==0 else "间隔" if gap>0 else "重叠"]+=1
    names = {("始","终"):"起止时间",("始","长"):"开始时间与时长",("终","长"):"结束时间与时长",
             ("始","终","长"):"三项齐全"}
    spans = [(a,b,b-a) for a,b in intervals]
    for i,j in combinations(range(3),2):
        assert len({(s[i],s[j]) for s in spans})==len(spans)
    assert {k for n in (2,3) for k in combinations("始终长",n)}==set(names)
    moods = {"显式正面情绪","显式负面情绪","中性无情绪色彩"}
    lang = INDEX["意图表达 / 句式修饰 / 语言变体"]
    options = [x["名称"] for x in lang["子项"]]
    assert moods<=set(options)
    variants = Counter(len(moods.intersection(c)) for n in range(lang["下限"],lang["上限"]+1)
                       for c in combinations(options,n))
    domains = [x["名称"] for x in INDEX["场景任务 / 业务与应用"]["子项"]]
    missing = [list(pair) for pair in combinations(domains,2) if "意图生成体验保障" not in pair]
    return {"事件时间关系":events,"时间段关系":periods,"时间要素组合":list(names.values()),
            "情绪选中数量":dict(variants),"不含体验保障的双场景":missing,
            "记忆类型数":[len({tuple(x>0 for x in v) for v in product(range(n+1),repeat=3) if sum(v)==n}) for n in range(1,7)]}


PURPOSE = {
"时间轴":"辨别历史可见范围和检索间隔","初始状态":"区分已有记忆与本次新形成的记忆",
"历史事件与证据":"判断历史记录能否作为独立依据","事件关系":"区分同一事实、不同事件及其关联",
"状态演进":"检查写入、变更或失效会不会改变可用记忆","业务与应用":"确定业务适用范围和支持目录",
"时间":"判断能否确定执行窗口","任务/工具参数":"判断目标能否落到可执行参数",
"业务约束":"区分合法请求、越界请求与多任务冲突","交互轮数":"区分直接完成和跨轮依赖",
"单轮交互行为":"核对每轮对需求或对话状态的改变","话语铺垫":"检验背景是否干扰需求定位",
"诉求主干":"区分操作、咨询与禁止执行的条件","信息呈现":"判断哪些信息需补全、消歧或检索",
"句式修饰":"固定业务事实，检验改写是否改变理解","节奏噪声":"检验噪声、改口或跨消息时的槽位恢复"}
FOLLOW = {
"时间轴":"按真实场次标注目标位置和时间戳","初始状态":"补会话开始前的状态快照",
"历史事件与证据":"核对来源、执行回执与场次标识","事件关系":"对同一组事件双人独立标注关系",
"状态演进":"补变更前后状态及触发记录","业务与应用":"补对应场景的工具契约和支持清单",
"时间":"补边界时刻及预期窗口","任务/工具参数":"补合法参数和相邻越界对照",
"业务约束":"用同一请求逐项切换约束重检","交互轮数":"按完整会话核对轮数及任务状态",
"单轮交互行为":"核对前后两轮的操作对象及字段变化","话语铺垫":"对照删除铺垫前后的操作标注",
"诉求主干":"核对操作对象和是否获准执行","信息呈现":"补独立标注的必要槽位和最小证据集",
"句式修饰":"补同一意图的改写对照及等义标注","节奏噪声":"核对去噪前后最终生效的槽位"}


def review(data):
    old = {r["路径"]:r for r in read(OUT/"递归核查.json")["节点"] if "证据等级" in r}
    assert set(old)==set(LEAVES)
    records = []
    for p in LEAVES:
        parts = p.split(SEP)
        e,group,x = parts[1],parts[-2],parts[-1]
        original = old[p]
        checks = {}
        action = FOLLOW[e]
        verdict = {"直接观测":"有观测，保留该值","间接线索":"有相关线索，暂留","证据不足":"待验证"}[original["证据等级"]]
        if p in data["任务差分"]:
            checks["评测能力反向推导"] = data["任务差分"][p][0]
            verdict,action = "任务条件可区分","保留该对照，另验完整路径"
        if p in data["记忆"]:
            case = data["记忆"][p]
            checks["数学逻辑推导"] = f"情景、语义、程序的最小条数向量为{tuple(case['合法例'])}，总数不超过6时有{case['通过向量数']}种可行向量"
            verdict,action = "结构可达","按最小必要条目计数，等价配比去重"
        if group=="业务类型":
            rule = data["配置"]["业务"][x]
            checks["业务规则推导"] = f"映射至{rule['映射']}，空参触发{len(rule['空参数检查'])}项检查"
            verdict,action = "有业务映射","保留用途差异，共享底层校验"
        if group=="参数合法性" and x in ("合法","业务不支持","套餐超限"):
            checks["业务规则推导"] = {"合法":"开直播720符合业务档位和标准档上限","业务不支持":"开直播1081未通过分辨率校验",
                                 "套餐超限":"开直播1080通过业务校验，超过标准档720上限"}[x]
            verdict,action = "有边界对照","按业务、套餐分别判断，保留负例"
        if group in ("事件时间关系","时间段关系"):
            n = data["逻辑"][group][x]
            checks["数学逻辑推导"] = f"五个时间点构成100对有序区间，按建议定义有{n}对属于此项"
            verdict,action = "建议定义下可区分","明确同起同止、相接及包含边界"
        if group=="时间要素组合":
            assert x in data["逻辑"][group]
            checks["数学逻辑推导"] = "开始、结束、时长已知至少两项，共四个子集。十个区间逐对投影均唯一"
            verdict,action = "足量信息下完备","三项时验一致性，缺项另判"
        if group in ("合法候选数","简称对应对象数"):
            bins = ("0","1","≥2") if group=="合法候选数" else ("无绑定","唯一指向","多义冲突")
            checks["数学逻辑推导"] = "非负整数按零、唯一、多个划分，此项对应"+("无可用对象","可唯一定位","仍需消歧")[bins.index(x)]
            verdict,action = "按唯一性完备","由候选集合派生，未知另记"
        if group=="观察窗口" and "明确修改" in parts and x in ("有效期内","到期之后"):
            checks["状态演进推导"] = "限期偏好到期前一秒可用，到期当秒和后一秒已移除。只测失效，未测旧值恢复"
            verdict,action = "到期边界可区分","明确到期时刻归入失效侧"
        if "有效重复次数" in parts and x=="同配置" and "已形成后演进" not in parts:
            checks["状态演进推导"] = "同配置不同来源，三档分别第4、5、7次激活。重复同一来源仅计一次"
            verdict,action = "计数改变状态","未达门槛补中等确认，保留来源去重"
        if "有效重复次数" in parts and x=="不同配置":
            action = "先定义配置等价键，再验证可否累计"
        if group=="涉及大场景组合":
            action = "按实例集合派生，补不含体验保障的组合"
        if group=="语言变体" and x in ("显式负面情绪","显式正面情绪","中性无情绪色彩"):
            checks["数学逻辑推导"] = "同片段三种情绪至多选一，穷举15项非空子集后排除16384种冲突"
            verdict,action = "有互斥依据","执行现有互斥规则，跨片段分别判断"
        if group=="历史回溯距离":
            action = "补跨场次指代标注，轮距不能替代场距"
        if group=="干扰事件数量":
            action = "保留可调档位，按真实干扰事件重估"
        if group=="周期内时间浮动":
            action = "按同周期实际偏移验证10分钟边界"
        if group=="修改需求":
            action = "核实五项同改是否可能，单列时长与时间重叠"
        if original["结构问题"]:
            action += "。先核对"+str(original["结构问题"])
        records.append(dict(路径=p,目的=PURPOSE[e],外部等级=original["证据等级"],外部依据=original["依据"],
                            补充核验=checks,结论=verdict,建议=action))
    return records

def run():
    ok,hits = contrasts()
    tiers = read(root/"configs/assessment_plan/tier_value_mapping.json")["qualitative_tiers"]
    raw = {"观测":observations(),"逻辑":logic(),"任务基线":ok,"任务差分":hits,"状态":states(),
           "配置":business(),"记忆":memory_check(),"档位":tiers,
           "干扰任务":[probe(TASKS["F1_NEG_UNEXECUTED_OR_PARALLEL_GUARD"],干扰事件数量=i) for i in range(6)],
           "必召类别数":dict(Counter(len(t["必须召回类别"]) for t in TASKS.values()))}
    raw["终端"] = review(raw)
    return raw


def validate(raw):
    assert len(raw["配置"]["业务"])==11
    assert len({x["映射"] for x in raw["配置"]["业务"].values()})==9
    assert not raw["配置"]["开直播"]["720"]
    assert len(raw["逻辑"]["不含体验保障的双场景"])==3
    assert sum("干扰事件数量" in task["conditions"] for task in TASKS.values())==1
    assert raw["档位"]["周期内时间浮动"]["tiers"]["小幅浮动"]["range"]=="1～10分钟"
    assert raw["档位"]["历史回溯距离"]["tiers"]["远距回溯"]["range"]=="≥7场"
    assert raw["档位"]["干扰事件数量"]["tiers"]["高密度干扰"]["range"]=="≥4条"
    assert raw["任务基线"]==len(TASKS)==65 and raw["必召类别数"]=={0:43,1:22}
    assert raw["逻辑"]["记忆类型数"]==[3,6,7,7,7,7]
    assert raw["逻辑"]["情绪选中数量"]=={0:4095,1:12288,2:12288,3:4096}
    assert raw["配置"]["开直播"]["1080"]==[] and raw["配置"]["开直播"]["1081"]
    assert raw["配置"]["套餐上限"]["标准档"]==720
    assert raw["干扰任务"]==[False]+[True]*5
    for a,h in zip(("short","medium","long"),(4,5,7)):
        s=raw["状态"][a]
        assert (s["习惯"],s["周期"])==(h,4)
        assert raw["档位"]["有效重复次数"]["tiers"]["偶发未达门槛"][a]==1
        weak = 2 if h==7 else 1
        assert s["频次"]==["cold_start"]+["weak_confirm"]*weak+["moderate_confirm"]*(h-weak-1)+["high_freq_fastpath"]*2
        assert s["连续写入"]==[[n,"candidate" if n<h else "active"] for n in range(1,h+2)]
        assert s["到期"]==["active","expired","expired"] and s["重复来源"]==[1,"candidate"]
        assert s["直接约定"]==[1,"active"]
        assert s["任务对照"]==[[n>=h,n>=4] for n in range(9)]
    assert Counter(r["外部等级"] for r in raw["终端"])=={"直接观测":36,"间接线索":93,"证据不足":444}


def render(raw):
    records = raw["终端"]
    obs = raw["观测"]
    def fmt(key,*ks):
        return "、".join(str(obs[key][str(k)]) for k in ks)
    def counts(group):
        return sum(bool(r["补充核验"]) for r in group)
    weak = [r for r in records if r["外部等级"]=="证据不足"]
    passed = counts(weak)
    kinds = Counter(k for r in records for k in r["补充核验"])
    rows_by_factor = defaultdict(list)
    for r in records:
        rows_by_factor[SEP.join(r["路径"].split(SEP)[:3])].append(r)
    detailed = ["# 因子取值论证明细", "", "[重点结论](因子取值五类论证.md) · [外部证据来源](../experiments/因子取值校准/外部实证/说明.md)",
                "", "各节标题与第一列拼接为完整路径。原判列在依据中，补充核验只说明局部性质。任务条件可区分表示至少有一对选项在特定任务中结果不同。", ""]
    paths = read(OUT.parent/"审核路径.json")
    notes = (OUT.parent/"判定依据.txt").read_text(encoding="utf-8-sig").splitlines()
    assert len(paths)==len(notes)==len(rows_by_factor)==91
    for (d,e,f,_),line in zip(paths,notes):
        name,_,basis,conclusion,tip=line.split("|")
        assert name==f
        prefix=SEP.join([d,e,f])
        group=rows_by_factor[prefix]
        assert group
        detailed.extend([f"## {prefix}", "", f"目的：{PURPOSE[e]}。原一级结论：{conclusion}。原建议：{tip}。",
                         "", "| 因子取值 | 实验或推导依据 | 结论 | 修改建议 |","|---|---|---|---|"])
        for r in group:
            val = "本项即终端" if r["路径"]==prefix else r["路径"].removeprefix(prefix+SEP)
            evidence = "数据实证 · "+r["外部等级"]+" · "+r["外部依据"]
            for kind,check in r["补充核验"].items():
                evidence += "<br>"+kind+" · "+check
            detailed.append("| "+" | ".join(str(x).replace("|","｜").replace("\n"," ") for x in
                         [val,evidence,r["结论"],r["建议"]])+" |")
        detailed.append("")
    brief=f"""# 因子取值五类论证

[第二轮补充评审 · 首轮剩余 354 条](因子取值补充评审.md) · [补充明细](因子取值补充明细.md)

[逐项查看 91 个一级因子与 573 条终端路径](因子取值论证明细.md) · [原外部实证](因子取值实证校准实验.md) · [复核数据](../experiments/因子取值校准/五类论证/结果.json)

## 一、五类因子取值论证方法

| 论证方法 | 核心依据 | 适用因子 |
|---|---|---|
| 数据实证 | 用户画像、公开 Benchmark、统计分布 | 活跃规律、业务偏好、交互轮数 |
| 业务规则推导 | 业务白名单、套餐配置、接口规范 | 业务类型、参数范围、合法性 |
| 数学逻辑推导 | 集合、排列组合、区间划分、互斥完备性 | 记忆类型组合、数量关系、时间关系 |
| 状态演进推导 | 生命周期、状态机、事件因果关系 | 偏好形成、更新、失效、恢复 |
| 评测能力反向推导 | 能力要求、错误模式、正负例及反事实实验 | 干扰、冲突、误召回、异常场景 |

同一因子可以采用多种方法。以高频习惯为例，状态演进推导能验证第几次触发偏好写入，数据实证才能判断这个门槛是否符合用户行为分布。

## 二、逐因子实验结论

**优先补中等确认档，分开计算习惯与周期门槛。** 支线条数、干扰密度、回溯距离仍需保留为可调参数。以下均为评审建议，未修改因子树及生成流程。

| 因子 | 实验或推导依据 | 结论 | 修改建议 |
|---|---|---|---|
| 主支线数量 | 300 份画像中，前两类业务累计权重达到 90%、95%、99% 的分别有 {'、'.join(str(obs['画像累计达标'][p][1]) for p in ('90','95','99'))} 份。按 95% 标准，前三类达到 {obs['画像累计达标']['95'][2]} 份 | 两类能概括多数画像，类别数不能推出故事线条数 | 保留仅主线与存在支线，允许多支线，不固定一主一支 |
| 偶发未达门槛 | 三档代表值都是 1 次，只进入弱确认。低、中、高活跃档的中等确认分别为 2～3、2～4、3～6 次 | 当前代表值漏测中等确认 | 未达门槛下按确认强度取值，避免新增独立轴 |
| 高频习惯与周期规律 | 低、中、高活跃档习惯分别在 4、5、7 次通过，周期均在 4 次通过。中活跃 4 次只通过周期 | 两项门槛不可通用，最佳阈值待证 | 分设可调参数，分别测门槛前、当次和后一次 |
| 刚达门槛与稳定高频 | 三档在门槛当次和后一次均已激活 | 适合做边界对照，不能据此证明长期稳定 | 保留门槛边界，稳定性另查跨期持续记录 |
| 形成来源与事件身份 | 同来源重复写入两次仅计一次，直接约定一次就能激活 | 直接约定不走次数门槛 | 先按来源去重，再按形成来源分流 |
| 限期变更 | 到期前一秒可用，到期当秒与后一秒均已移除 | 到期时刻归失效侧 | 补到期当秒用例，另验旧偏好恢复 |
| 干扰事件数量 | 680 段 TACT 对话中，闲聊达到 3、4、5 轮的分别有 {fmt('闲聊',3,4,5)} 段。唯一显式使用干扰数量的任务只区分零与正数 | 4 条分界敏感，闲聊轮数不能验证干扰事件数 | 保留强度分层，阈值可调 |
| 历史回溯距离 | 680 段中 {fmt('查找到预订间隔',0)} 段有同域查找后预订，间隔至少 3、4、7 个用户轮的分别有 {fmt('查找到预订间隔',3,4,7)} 段 | 样本过短，且轮次与场次不同 | 用跨场次指代数据验证远距边界 |
| 周期内时间浮动 | 配置把 10 分钟归小幅、11 分钟归大幅，当前对照没有同用户同周期偏移标注 | 只能确认配置边界 | 保留原值作实验参数，补时间戳 |
| 记忆需求数量 | LongMemEval 的 470 道可答题中，证据会话至少 3、4、5 个的分别有 {fmt('证据会话',3,4,5)} 道。改按发言数分三档有 {obs['三档换档']} 道换档 | 三档有参照，证据数不能直接充当记忆数 | 按最少必要事实计数，同一事实去重 |
| 记忆类型与配比 | 单条、双条、至少三条可覆盖的类型子集分别有 3、6、7 种。21 条终端均有可行向量，65 项任务中 22 项必召一类，0 项显式必召多类 | 三条起类型集合饱和，多类联合召回缺任务约束 | 保留三档，等价配比去重，单列联合召回验收 |
| 业务类型 | 11 个业务名称映射到 9 项业务配置。看直播与视频、两种通话分别共用规则 | 名称粒度细于配置 | 保留用途差异，复用参数校验 |
| 参数合法性 | 开直播 1080 通过业务校验但超标准档 720 上限，1081 不在支持档位 | 套餐超限与业务不支持可区分 | 保留两种负例，分别记录原因 |
| 跨大场景组合 | 四大场景两两共 6 对，具名双场景仅列出含体验保障的 3 对 | 其余三对缺少单独标识，业务可用性待核 | 从各任务选择派生场景集合，保留占位限制 |
| 时间要素组合 | 起点、终点、时长至少给两项有 4 种子集，10 个区间逐对反推均唯一 | 完整时间需求下四项足够 | 三项齐全检查一致性，表达缺项另判 |
| 修改需求 | 五项中最多选四项，排除五项同改。修改时间和修改时长可能重合 | 上限依据待核 | 明确时间是否仅指起止时刻，再定上限 |
| 语言变体 | 15 项非空子集 32767 种，仅按同片段三种情绪互斥就排除 16384 种 | 互斥规则必要，其余组合仍需语义复核 | 检查同片段互斥，跨片段分别标注 |

## 三、证据边界

外部数据仍为直接观测 36、间接线索 93、证据不足 444。后者中 **{passed} 条** 有额外局部核验，**{len(weak)-passed} 条** 仍缺具体对照。没有调整外部等级，也没有把父节点的证据传给所有子项。

| 维度 | 终端数 | 外部不足 | 其中有补充核验 | 其中仍待补证 |
|---|---:|---:|---:|---:|
"""
    for dim in dict.fromkeys(p.split(SEP)[0] for p in LEAVES):
        group=[r for r in records if r["路径"].startswith(dim+SEP)]
        unknown=[r for r in group if r["外部等级"]=="证据不足"]
        brief+=f"| {dim} | {len(group)} | {len(unknown)} | {counts(unknown)} | {len(unknown)-counts(unknown)} |\n"
    brief+=f"""
除外部数据外，业务规则推导涉及 {kinds['业务规则推导']} 条，数学逻辑推导 {kinds['数学逻辑推导']} 条，状态演进推导 {kinds['状态演进推导']} 条，评测能力反向推导 {kinds['评测能力反向推导']} 条，去重后 {counts(records)}/573 条。只统计能对应具体终端的检查。集合层面的发现单列于上表。

**拆分与停止原则**　改变取值会改变可执行动作、合法性、状态或所需证据时保留区分。只改变实例或措辞的细节留到实例化。缺少对照时暂留待核，不根据未观测到的结果删项。

## 四、复核方法

- 数据沿用[外部统计口径](../experiments/因子取值校准/外部实证/说明.md)。画像权重逐人归一化。TACT 只计单标签用户轮，每段取首个可配对预订与最近同域查找。LongMemEval 排除拒答题，按不同证据会话和带答案标注发言分别计数。以上仅为描述统计。
- 任务匹配器的 65 个基准输入均通过。只对任务检查路径和条件键都吻合的同组终端逐项替换，固定其余输入，记录判定翻转。负向结果只能说明和某个兄弟选项有差异，不能证明所有兄弟项互异。这不是自动组合覆盖率。
- 状态机对照固定业务、用途、配置及时间，独立改变来源、重复次数和显式约定。任务次数扫描为 0～8。业务配置按当前目录及路由别名核对，套餐上限单独比较。
- 区间测试取五个时间点，排除零时长，共 100 对有序区间。建议同起同止优先归同时发生，其余含端点包含归完全包含，相接归先后。业务时间段另把相接归连续、完全相同归包含。分类规则是建议定义。记忆向量枚举总数 0～6，三类均出现至少要三条，增加条数无法新增类型子集。
- 复跑命令为 `python -X utf8 -m scripts.factor_justification`。需要仓库原始画像、完整树递归核查及同目录外部实证底稿、仓库上一级的 `sharing/papers/repos/dialogue_benchmarks/B1_TACT/datasets/TACT_multiwoz/test.jsonl` 和 `data/cache/external_longmemeval_oracle.json`。不发起网络请求。
"""
    return brief,"\n".join(detailed)


if __name__=="__main__":
    result=run()
    validate(result)
    summary,details=render(result)
    DEST.mkdir(exist_ok=True,parents=True)
    (DEST/"结果.json").write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
    for name,text in [("因子取值五类论证",summary),("因子取值论证明细",details)]:
        (root/"docs"/(name+".md")).write_text(text, encoding="utf8")
