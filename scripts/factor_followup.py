"""Additional evidence for previously unverified terminal values, separate from the baseline."""
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from itertools import combinations, product
from scripts.external_factor_evidence import rows
from src.assessment_plan.factors import CONFIG

from scripts.factor_justification import (DEFAULT, DEST, INDEX, LEAVES, RULES, SEP, TASKS,
    BusinessRuleEngine, _upsert_preference, init_cold_memory_state, probe, read, root, thresholds)

LOGIC = "数学逻辑推导"
RULE = "业务规则推导"
STATE = "状态演进推导"
TASK = "评测能力反向推导"


def real_checks():
    results = {}
    for a in ("short","medium","long"):
        h = thresholds({"activity":a})["H"]
        def sequence(mixed, repeat):
            state=init_cold_memory_state()
            for i in range(h):
                _upsert_preference(state,"tencentmeeting","会议","全局",
                    {"resolution":1080 if mixed and i%2 else 720},str(0 if repeat else i),
                    f"2026-01-0{i+1}T00:00:00","ticket",False,
                    DEFAULT["memory"]["frequency_bands_by_activity"][a])
            entry=next(iter(state["semantic_memory"]["preferences"].values()))
            return [entry["occurrence_count"],entry["status"]=="active"]
        results[a] = {k:sequence(*v) for k,v in
                      {"固定画质":(False,False),"交替画质":(True,False),"重复来源":(False,True)}.items()}
        results[a]["任务接受不同配置"]=probe(TASKS["M1_POS_FREQ_HABIT"],a,重复关系="不同配置")
        assert results[a]=={"固定画质":[h,True],"交替画质":[h,True],"重复来源":[1,False],"任务接受不同配置":False}
    methods = {}
    for name,key,field,alt in [
        ("提前预热","PREWARM_BUFFER","开始要求","整点"),
        ("对词通话","PARTNER_REHEARSAL_WECHAT","直播角色","开播"),
        ("节假日顺延","HOLIDAY_POSTPONE","会议用途","值班"),
        ("正式场次筛选","FORMAL_ROADSHOW_FILTER_SHORT","会议用途","短会"),
        ("嘉宾上行","GUEST_COHOST_UPLINK","直播角色","观看"),
        ("高密场地保流畅","CROWDED_VENUE_STABILITY","画质要求","坚持原画")]:
        pos,neg=[TASKS["F3_"+s+"_EXP_"+key] for s in ("POS","NEG")]
        assert probe(pos) and probe(neg) and not probe(pos,**{field:alt})
        methods[name]=f"正反任务各自基线通过。正例仅将{field}从{pos['conditions'][field]}换为{alt}后未过"
    assert not probe(TASKS["F3_POS_EXP_HOLIDAY_POSTPONE"],节假日="否")
    assert not probe(TASKS["F3_NEG_EXP_CROWDED_VENUE_STABILITY"],画质要求="可协商",场馆="高密")
    resource = {name:probe(TASKS["F3_RESOURCE_ROUTE"],处理经验类型=name)
                for name in ("资源查询","澄清策略","异常避错","业务处置")}
    assert sum(resource.values())==1 and resource["资源查询"]
    return {"写入":results, "历史方法":methods, "资源任务":resource}


def catalog():
    engine=BusinessRuleEngine(RULES)
    apps=RULES["app_catalog"]
    uses={s for a in apps.values() for s in a["sub_services"]}
    verdict=Counter()
    mapped=[]
    for app,s in product(apps,sorted(uses)):
        service=engine.resolve_business_id(app,s)
        if s not in apps[app]["sub_services"]:
            verdict["用途不符仍返回业务"]+=int(bool(service))
            continue
        assert service in RULES["businesses"]
        verdict["首项" if s==apps[app]["sub_services"][0] else "其他项"]+=1
        mapped.append((app,s,service))
    assert engine.resolve_business_id("missing_test_app") is None
    links=Counter()
    for (a,s,k),(b,t,l) in combinations(mapped,2):
        links["同应用多用途" if a==b else "多应用同用途" if s==t else "多应用不同用途"]+=1
        links["同类业务" if k==l else "不同类别业务"]+=1
    metrics=Counter()
    for biz in RULES["businesses"].values():
        req,opt=set(biz["required_kqi"]),set(biz.get("optional_kqi",[]))
        assert req.isdisjoint(opt)
        for size in range(1,len(req|opt)+1):
            for subset in combinations(sorted(req|opt),size):
                vals=set(subset)
                metrics["单指标" if size==1 else "多指标"]+=1
                metrics["仅核心必选指标" if vals<=req else "仅可选扩展指标" if vals<=opt else "必选与可选并存"]+=1
    rtt={n:engine.validate_kqi("openlive",{"resolution":720,"rtt_ms":n}) for n in (0,50,299,300,301)}
    assert not any(rtt[n] for n in (0,50,299,300)) and rtt[301]
    return {"应用数":len(apps),"用途数":len(uses),"组合":dict(verdict),"关系":dict(links),
            "指标":dict(metrics),"时延通过":[n for n,v in rtt.items() if not v],
            "错拼数":sum(len(a.get("typo_variants",[])) for a in apps.values())}


def finite():
    # Independent finite domains, including counterexamples to ambiguous classifications.
    def tally(seq):
        return dict(Counter(seq))
    intervals=list(combinations(range(6),2))
    overlap=tally("无叠加" if b<=c or d<=a else "嵌套" if a<=c and b>=d or c<=a and d>=b else "部分重叠"
                  for (a,b),(c,d) in product(intervals,repeat=2))
    missing=Counter()
    for mask in product((0,1),repeat=5):
        runs="".join(map(str,mask)).strip("0").split("0")
        linked=any(len(x)>1 for x in runs)
        scattered=sum(bool(x) for x in runs)>1
        missing["无缺失" if not sum(mask) else "单次缺失" if sum(mask)==1 else
                "混合" if linked and scattered else "连续缺失" if linked else "间断缺失"]+=1
    calendar=[datetime(2026,1,1)+timedelta(days=i) for i in range(365)]
    days={"每日":len(calendar),"工作日":sum(d.weekday()<5 for d in calendar),
          "周末":sum(d.weekday()>=5 for d in calendar),"每周":sum(d.weekday()==0 for d in calendar),
          "每月":sum(d.day==1 for d in calendar)}
    time=Counter()
    for a,b,h in product(range(25),range(25),range(1,24)):
        try:
            start,end=[datetime(2026,1,1,n) for n in (a,b)]
        except ValueError:
            time["无效时刻"]+=1
            continue
        if start==end:
            time["零时长"]+=1
        elif start>end:
            time["起止倒置"]+=1
        elif end-start!=timedelta(hours=h):
            time["时长矛盾"]+=1
        else:
            time["有效"]+=1
    span=tally("当日" if a//24==b//24 else "跨至次日" if b//24-a//24==1 else "跨多个日期"
               for a,b in combinations(range(72),2))
    support=tally("独立" if not a and not b else "相互依赖" if a and b else "条件关联"
                  for a,b in product((0,1),repeat=2))
    patterns=tally("均匀" if len(set(v))==1 else "前密后疏" if all(a>=b for a,b in zip(v,v[1:]))
                   else "前疏后密" if all(a<=b for a,b in zip(v,v[1:])) else "忙闲交替"
                   if all((b-a)*(c-b)<0 for a,b,c in zip(v,v[1:],v[2:])) else "未归类"
                   for v in product(range(5),repeat=4) if sum(v)==4)
    assert sum(time.values())==25*25*23 and sum(overlap.values())==225 and sum(missing.values())==32
    return {"背景事件分布":patterns,"临时变更叠加":overlap,"时间跨度":span,"时间合法性":dict(time),
            "周期缺失":dict(missing),"重复频率":days,"场景任务关联":support}

def empirical():
    users=read(root/"data/raw/user_profiles.json")["users"]
    assert len({u["user_id"] for u in users})==len(users)==300
    counts=Counter()
    for u in users:
        apps=u["dim_b_app_behavior"]["frequent_apps"]
        counts["多应用"]+=sum(w>0 for w in apps.values())>1
        counts["有目录外标识"]+=any(k not in RULES["app_catalog"] and w>0 for k,w in apps.items())
        q=u["dim_d_network_exp"]["stall_proxy"]["stall_ratio"]
        counts["卡顿缺值" if q is None else "卡顿正值" if q>0 else "卡顿零值"]+=1
    stats=defaultdict(Counter)
    seen=set()
    for r in rows("B9_RUT_Bench/hf_data/RUT-Bench.jsonl"):
        label=r["unstable_behavior"]
        if label not in ("underspecification","information_overload","goal_switching","fabricated_parameters"):
            continue
        key=(r["source_task_id"],label)
        assert key not in seen
        seen.add(key)
        a,b=r["stable_user_turns"],r["user_turns"]
        assert len(a)==len(b)
        diff=[x["user_message"]!=y["user_message"] for x,y in zip(a,b)]
        stat=stats[label]
        stat["来源数"]+=1
        stat["连续改写"]+=any(x and y for x,y in zip(diff,diff[1:]))
        stat["声明任务不变"]+=r["rewrite_metadata"]["task_identity_preserved"] is True
        stat["总字数增加"]+=sum(len(x["user_message"]) for x in b)>sum(len(x["user_message"]) for x in a)
    return {"画像":dict(counts),"改写":{k:dict(v) for k,v in stats.items()}}


def derive(evidence):
    """Each entry documents a local test, not the validity of the full route."""
    facts={}
    def add(group,values,method,reason,decision,action):
        for v in values.split("、"):
            key=(group,v)
            assert key not in facts,key
            facts[key]=(method,reason,decision,action)
    def by_value(group,mapping,method,decision,action):
        for x,reason in mapping.items():
            add(group,x,method,reason,decision,action)
    x=evidence["程序"]
    b=evidence["目录"]
    c=evidence["枚举"]
    add("重复关系","同配置、不同配置",STATE,"固定应用、用途、范围，固定或交替画质均在4、5、7次激活。习惯任务拒绝不同配置",
        "写入与任务口径有差异","分别记录业务次数、相同配置次数，核对写入层级")
    add("事件身份","新场次、同一任务续报",STATE,"独立来源达门槛，重复同一来源只计一次。来源标识未必等同任务标识",
        "来源去重有效","核查续报是否共享场次键")
    add("形成来源","直接约定",STATE,"三档明确约定一次均激活，相同隐式输入一次仍为候选","来源改变写入","单列约定入口，后续演进另验")
    add("有效重复次数","零次",TASK,"三档重复次数为零时，周期与高频任务均不匹配","保留零基线","零次不可再选重复关系")
    by_value("历史方法",x["历史方法"],TASK,"可构造任务对照","保留方法，另验变更后能否继续使用")
    by_value("处理经验类型",{k:"仅更换经验类型，资源查询任务"+("仍匹配" if v else "不匹配") for k,v in x["资源任务"].items()},
             TASK,"仅能区分资源与非资源","其余三类另测不同预期动作")
    add("节假日","是、否",TASK,"固定例会，只将节假日从是改否，顺延正例由匹配变为不匹配","可区分","由业务日历派生")
    add("降档例外","是、否",TASK,"高密场馆坚持原画时反例匹配，改为可协商后不匹配","可区分","根据画质要求和场馆推导")
    add("干扰结构","无干扰",TASK,"干扰数量从零到一，干扰保护任务由不匹配变为匹配","保留零对照","从事件数派生")
    add("干扰事件数量","少量、中等、高密度",TASK,"数量1至5均匹配同一干扰保护任务，现有条件不能区分三个正数档","未验证分界","按误召回随干扰数的变化另定切点")
    for key in ("业务类别","应用与子业务","指标覆盖档位","参数数量"):
        source=b["关系" if key in ("业务类别","应用与子业务") else "指标"]
        values={INDEX[p]["名称"] for p in LEAVES if p.split(SEP)[-2]==key}
        by_value(key,{v:(f"16个目录项取不同两项，共120对，其中{source[v]}对符合" if key in ("业务类别","应用与子业务")
                         else f"按9类业务分别枚举非空指标集，231组中{source[v]}组符合。只算请求，不保证可执行")
                      for v in sorted(values)},RULE,"目录中可构造","按实际所选集合派生，另查缺项")
    by_value("业务合法性",{"白名单内且用途匹配":"目录16对用途均可解析","白名单外":"未登记应用返回空",
             "应用与用途不匹配":"94对未登记用途仍解析出业务类别"},RULE,"解析与授权须分开","先检查用途成员资格，再解析业务")
    by_value("子业务类型",{"主用途":"11个应用均有首项，排列顺序不能证明主用途","其他已支持用途":"有5个非首项支持记录",
             "未支持用途":"110对中有94对未登记"},RULE,"支持范围可查，主次待定","主用途改读显式字段，缺失时保留未知")
    add("节奏噪声","应用或业务名拼写错误",RULE,f"目录含{b['错拼数']}个应用错拼变体","可取样","业务名错拼需另补词表")
    add("参数边界","合法端点、普通内部、临界邻域、越界",RULE,"开直播时延0、50、299、300毫秒通过，301未过","可测端点，邻域宽度待定","端点优先，邻域按最小步长另配")
    for group,(desc,action) in {
        "背景事件分布":("四等时窗分配四个事件，以均匀、单调、严格交替分类","补不规则残余类或改用连续统计"),
        "临时变更叠加":("六个端点构成225对正时长区间，相接不叠加、相同计嵌套","明确同区间优先级"),
        "时间跨度":("三天逐小时取不同起止点，以日期差分类","按本地日期差派生"),
        "时间合法性":("同日整点0至24与1至23小时时长，先验时刻再验顺序","单列或明确归并起止相同"),
        "周期缺失":("五期缺失掩码，连续段和孤立缺失可共存","分开记录最长连续段与缺失段数"),
        "重复频率":("2026年按周一至五、周末、每周一、每月首日计数，未调休","工作日从日历取，周期与适用日分开"),
        "场景任务关联":("两任务间两个方向的依赖边各可有无","双向依赖需区分协作与循环等待")}.items():
        for v,n in c[group].items():
            if v in ("未归类","混合","零时长"):
                continue
            total="365天" if group=="重复频率" else f"{sum(c[group].values())}种"
            add(group,v,LOGIC,f"{desc}，{total}中命中{n}","给定定义下可达",action)
    add("周期适用日期","不限、仅工作日、仅周末",LOGIC,"2026年全年365天，按周一至五261天、周末104天，不含调休","三种筛选结果不同","法定工作日另读日历")
    add("观察窗口","变更之前、有效期内、到期之后",LOGIC,"若开始早于到期，观察时刻小于开始、位于左闭右开区间、不早于到期，三者互斥完备","时间分区完备","恢复的内容仍需状态记录")
    add("变更影响范围","单一场景、多个指定场景、全部适用场景",LOGIC,"有三个适用场景时非空子集按大小有3、3、1种。仅一个场景时单一即全部","存在重合","优先判断全部，再判单个或多个真子集")
    add("业务保障范围","全部业务、指定部分业务、排除指定业务",LOGIC,"三业务指定其中两项，等价于排除另一项。七个非空子集有六个真子集","存在重复","分开记录保障集合与正反表达")
    add("涉及大场景组合","体验保障与算网助端、体验保障与端网节能、体验保障与网内意图、多大场景联合协同",LOGIC,
        "四场景选至少两个有6对、4组三元、1组四元，三对不含体验保障","现有粗分类不能还原集合","派生场景集合，另存协作方式")
    add("业务与应用","算网助端(toC)、端网意图节能、网内意图",RULE,
        "树中非体验保障限定为无需记忆、未指定参数，未提供可执行工具目录","只支持识别占位","不外推到办理能力")
    add("重复间隔","周、月",LOGIC,"2026年每周一出现52次，每月首日12次，日历步长不同","保留两类","周期倍数单独配置")
    add("周期内时间浮动","无浮动、小幅浮动、大幅浮动",LOGIC,"绝对偏移按整分钟计时，0、1至10、11以上不重不漏。10.5分钟在原区间无归属","整数域完备","明确精度和舍入，切点需数据校准")
    return facts

def models():
    """Small reference models; these do not execute the production planner."""
    states={}
    for ordering in ((1,2),(2,1)):
        version=0
        for incoming in ordering:
            version=max(version,incoming)
        states["按序" if ordering==(1,2) else "旧回执迟到"]=[ordering[-1],version]
    patterns=Counter()
    for old,new in product(product((0,1),repeat=3),repeat=2):
        patterns["条件相同" if old==new else "关键条件改变" if old[:2]!=new[:2] else "仅非关键条件改变"]+=1
    subset=[s for n in (1,2,3) for s in combinations((1,2,3),n)]
    assignment=Counter()
    for a,b in product(subset,repeat=2):
        assignment["相同" if a==b else "部分共享" if set(a)&set(b) else "分离"]+=1
    pairs=list(product((0,1),repeat=2))
    flags=Counter()
    for (a,b),(x,y) in product(pairs,repeat=2):
        flags["统配" if a==b and x==y else "仅时间不同" if x==y else "仅参数不同" if a==b else "两者不同"]+=1
    changes=Counter()
    for mask in product(range(2),repeat=3):
        # Three independent states: received, attributable, clear verdict.
        changes["无反馈" if not mask[0] else "无法归因" if not mask[1] else "可判结论" if mask[2] else "结论未知"]+=1
    assert sum(assignment.values())==49 and sum(patterns.values())==64
    return {"回执":states,"经验条件":dict(patterns),"共享":dict(assignment),"时间参数":dict(flags),"反馈":dict(changes)}


def reasoning(e):
    assert e["参考模型"]["共享"]=={"相同":7,"分离":12,"部分共享":30}
    out={}
    def rule(group,method,reason,action,conclusion="有条件成立"):
        assert group not in out
        out[group]=(method,reason,conclusion,action)
    rule("历史范围",RULE,"树中无可用历史时跳过事件关系，仍可表达无依据指代","分开无历史与检索失败")
    rule("初始处理经验",LOGIC,"在适用范围内先查有效条目，若无再查停用条目。有效与停用均有时应优先有效","补仅有其他场景有效经验这一反例")
    rule("初始业务状态",LOGIC,"预约与生效任务各有无，共四种状态。单个用户可同时拥有两种任务","按任务实例展开或补并存","三项无法区分并存")
    rule("场所识别线索",LOGIC,"对话提供名称，单据提供基站。单源各有两种子集，双源四种","按实际来源屏蔽不可得线索")
    rule("网络限制",LOGIC,"未知时资源充足和资源不足均与现有信息相容","未知不能默认成否")
    for g in ("是否资源不足","是否覆盖不稳"):
        rule(g,LOGIC,"容量不足时覆盖可稳定，容量充足时覆盖也可波动，两项互不推出","仅在各自有观测时取是或否，允许单项未知")
    for g in ("处理反馈","有反馈","是否明确有效"):
        rule(g,LOGIC,"反馈存在、方法可归因、结论明确逐层检查。存在且可归因仍可能尚无结论","有效、无效与未定分开。未执行不能据此认定保障有效","二值结论需前置条件")
    rule("当前阶段",LOGIC,"曾生效后按观察时刻检查是否终止，再按终止原因区分到期和撤销","补异常终止或规定其归属")
    rule("周期粒度",LOGIC,"若间隔不固定，周期内缺失与浮动均无共同参照","分开无周期和观测不足")
    rule("跨源事件关联",LOGIC,"有可靠场次键才能以相等或不等断言同场或异场。缺键保留未知","先核键的作用域与唯一性")
    rule("回执到达顺序",LOGIC,"版本1、2按序时末到和最大版本均为2，倒序时分别为1、2","按版本防止旧值覆盖，验证真实回执处理")
    rule("经验适用条件变化",LOGIC,"两关键位一辅助位，64对状态有8对相同、8对仅辅助位变化、48对关键位变化","任务侧声明关键字段，关键变化优先")
    rule("处理经验生命周期",LOGIC,"空集合既可能从未沉淀，也可能全部撤销，当前条目数无法区分","保留历史变更记录")
    rule("处理经验变更",LOGIC,"旧规则停用后无继任、同标识修订、异标识替代产生不同版本链","增加继任标识和生效时间，不以文本相似度代替")
    rule("生效方式",LOGIC,"生效时刻与当前时刻相等或更晚对应立即与预约，更早时需另判","注明时钟精度和过期处理")
    rule("时间段数量",LOGIC,"单区间无法定义两段间重叠或包含，至少两段才存在区间对","按归并前请求段数激活")
    rule("保障周期",LOGIC,"单次没有下一次执行，无法应用跳过某期的例外","区分只发生一次和重复计划只观测到一次")
    rule("周期例外",LOGIC,"去掉一期改变次数，整体平移保持时长，单独调整时长改变端点。平移和改时长可同现","按期区分是否执行、起点偏移与时长偏移")
    rule("参数目标",LOGIC,"给定480、720、1080，指定720与取最大值结果有别。上限720时结果重合","保留目标算子，最优需明确方向")
    rule("参数调整方式",LOGIC,"以540为基准，加100、增加50%、上调一档分别为640、810、720，前两者不一定落在合法档","计算与校验分开，禁止默认取整")
    rule("多指标关系",LOGIC,"互斥是一种关联，冲突也可同时有优先级。四类并非互斥","将可行约束与取舍策略分开","分类标准重叠")
    rule("降级容忍度",LOGIC,"目标1080时仅原档、接受集合540与1080、最低540含720，三种可行域不同","统一为允许集合，另记来源")
    rule("资源分配",LOGIC,"指定比例为1比1时也属均衡，2比1时可属上行优先","拆开方向与定量比例","分类标准重叠")
    rule("是否存在条件依赖",LOGIC,"两项可无前置边但受资源限制串行，因此串行不能推出存在依赖","由条件边派生")
    rule("执行时序",LOGIC,"两个正时长任务可有交集或无交集，相接按无交集处理。三项可部分并行","按任务对计算，保留混合时序")
    rule("业务优先级",LOGIC,"两个任务的优先级可相等或不等。重要程度不同不必改变执行顺序","独立记录执行顺序")
    for g in ("业务×时间","业务×参数","时间×参数"):
        rule(g,LOGIC,"两个对象分别在三项中选非空集合，49对中7对相同、12对分离、30对部分共享","定义独立是否允许部分共享，必要时保留绑定矩阵")
    rule("业务×资源",LOGIC,"容量固定为一单位，同时各需一单位超限，错峰使用不超限","根据同时需求和可用资源推导")
    rule("业务×时间×参数",LOGIC,"两业务各有二种时间和参数，16种中统配、仅时间不同、仅参数不同、两者不同各4种","直接保留时间与参数绑定，避免二分丢信息")
    for g in ("开始时间能否唯一确定","结束时间能否唯一确定","应用能否唯一确定","用途能否唯一确定","能否唯一映射为合规参数"):
        rule(g,LOGIC,"约束过滤后候选集合大小为1才唯一，0和至少2均非唯一但处理不同","区分无解、多解和未查询")
    rule("缺失与澄清结论",LOGIC,"槽位齐全仍可能指代无依据，多个对象也可同时缺时长","缺项、无依据和歧义分别标注，结论派生")
    rule("多意图归属清晰度",LOGIC,"同一参数可绑定甲、乙或两者。绑定未定时也可能另缺某项参数","将缺项与绑定歧义分别标注")
    rule("是否套餐冲突",RULE,"开直播1080高于标准档720但未超过另两档1080，固定请求仅换套餐即可翻转","由实际套餐推导，表达是否明说独立记录")
    rule("是否时间错误",LOGIC,"把同日10至12点的时长由2小时改为3小时即出现矛盾，缺少时长仍可推算","区分错误与缺省")
    rule("是否参数错误",RULE,"同业务720通过而1081未通过，缺参不能等同显式给错","区分未给值与给错值")
    rule("是否对象错误",LOGIC,"绑定目标已知时才可比较所指对象是否相同，目标未知不能判为正确","未知单列")
    rule("目标应用",LOGIC,"未指定应用时，会议可落到腾讯会议或钉钉。指定其中一个才缩小候选集","指定和可唯一定位分别记录")
    return out

# Contrast specifications, never counted as observations or passing tests.
CONTRASTS = """
初始个人约定|固定别名，分别查应用、地点、配置绑定|只补被绑定的槽位，同名跨类需消歧
历史输入形态|同一事实改为字段表或自然语言|事实一致，字段来源可追踪
实际运行结果|固定申请参数，改变中断回执、卡顿指标或缺测状态|缺测不可推断顺畅，中断和卡顿可同现
历史异常|固定用户选择，分别缩短实际持续时间或由系统降档|短单需校准时长，被动降档不能写成自主偏好
支线作用|移除支线再比较主线可行性和资源剩余|独立不变、支持改善、竞争减少可用量，允许同时支持与竞争
支线触发原因|保持业务不变，更换短期地点、常驻地点、节日、赛事背景|只有适用范围或期限改变才升级为独立因子，否则作为素材
场景排布方式|固定每类次数，打乱出现顺序并保留种子|用连续段数和转移次数比较，不由单次排列断言随机
历史与当前业务关系|固定应用，变更用途或仅改变非关键上下文|按可复用字段定义相似，缺少规则时不默认复用
变更期限|本次变更后再发起同场景任务|仅本次不污染后续，长期应可继续使用
支线后续变化|延长观察窗口，对比持续占优与间隔复现|明确观察窗、占比和周期判据，二者可能共存
处理经验来源|固定方法，切换明确约定、澄清确认、执行回执|约定保留授权证据，归纳需可归因的有效反馈
参数参考基准|让申请、实测、现配、套餐上限取不同数值，同幅调整|结果应能反推出所用基准，缺测不可默用申请值
跨场景协作模式|延迟一域结果，分别改变是否需等待和是否依赖结果|并行可继续、顺序需等待、条件触发还要判值
咨询规则|固定套餐，将查询权益改为办理请求|查询不发生办理副作用
选择候选|固定两个候选，分别绑定场次键与应用键|只缩小对应候选集，其他槽位不被覆盖
纠正错误|原话固定，只改变系统已识别的值|修复识别结果，不生成用户偏好变更
协商方案|固定降档提案，切换同意、否决与附条件替代|同意才采用，否决不执行，替代条件重新校验
指定优先级|保持先后顺序，交换主次后制造资源冲突|优先保障随主次变化，执行顺序不自动改变
撤销需求|固定两个在途任务，对照单项和全部撤销|撤销集合精确相等，范围外任务不变
切换话题|原任务未完成时插入域外需求|不将域外字段写入原任务，回归时保留挂起状态
社交与结束|只告别与告别前附带业务要求对照|不能把社交结束当成业务撤销
无法继续|连续跑题后分别返回任务或继续偏离|区分可恢复与终止，终止轮数由策略给出
应答方式|固定待补字段，变更答复内容、是否拒绝、是否偏题或携带错误前提|区分补齐、继续问、暂停和核实前提，连续性要有多轮依据
受损后要求补救|固定异常描述，增删补救请求|只有明确要求才允许推进办理
全权委派|增删可授权选择的范围|只在授权范围内代选，不能越过套餐限制
拒报参数|拒报与暂缺相同字段对照|拒绝不得被记录为默认同意
乱码|同一句中保留或破坏关键槽位|可读槽位可保留，损坏值不得猜测
情绪闲聊带业务线索|保持情绪不变，增删可定位业务的线索|仅线索不能授权办理
语音误触发|文本相同，改变录音触发来源或确认信息|缺少渠道证据不能仅凭文本判定误触发
是否要求保留已有任务|保持新增任务不变，增删保留条件|未提保留不代表同意撤销
单独问候|问候后添一项业务请求|独立问候不办理，混合输入需提取请求
单独告别|告别前添撤销要求|不得仅因告别撤销任务
通用域外请求|替换为白名单内目标|域外说明范围，域内才进入办理
纯生活吐槽|加入明确的业务对象和请求|不从情绪推断业务授权
被拒后持续纠缠|保持当前要求，增删前轮明确拒绝|无拒绝历史不得判为持续纠缠
澄清夹带其他请求|在回答缺项时附加独立任务|既补原任务又拆新任务
澄清中转移话题|保持待补项，切换到无关目标|保留原缺项，不能将新目标填入原槽
有语境支持的反语|保持字面不变，切换前文结果|语境不足时标不确定，不能自动反转极性
相邻业务越界|同一应用切换支持与未支持用途|拒绝越界用途，保留同应用合法用途
事实前提错误|用同一陈述分别对照相符与矛盾的可核实事实|矛盾时核实，缺证据不判错误
沿用失效规则|固定规则，观察时刻跨越有效期|到期后不得照旧办理
询问不可知未来|区分已有预约与未来实际网络结果|能查计划，不能承诺未发生的结果
同时表达互不依赖的多个任务|给两个请求加入前置条件|有依赖时不按完全独立拆解
只陈述异常与紧迫任务而无指令|固定紧迫情境，添加明确指令|无指令时识别需求但不直接执行
是否提及应用|固定用途，删除应用名|应用提及标志改变，不能联动修改业务事实
是否提及活动|固定应用，删除活动词|显式提及与上下文推断分别记录
是否提及时间|去掉显式时刻但保留历史约定|区分未提及和无法确定
是否提及体验要求|移除主观体验描述，保持业务相同|不得从业务默认值推断用户已表达
是否指明指标|将体验目标改为具名指标|只改变指标显式程度，仍需独立检查数值
是否给出数值或档位|保留指标，删除数值和档位|不把可推导的值当成明说
是否引用外部或历史信息|保持目标值，替换为直接陈述|显式引用与是否需要检索分开
输入形态|同一请求采用字段表及自然语言|比较归一化槽位，冲突字段须提示
冗余修饰|删除不改变范围的修饰语|操作、范围和槽位保持一致
相对基准语序调换|交换时间和对象短语位置|绑定关系保持一致
相对基准语气转换|只改变请求语气|授权强度变化时不能标为等义
从属嵌套转换|改写条件从句的层次|条件作用域保持一致
功能词替换|替换介词或连接词|方向或逻辑关系改变时应标异义
句式改写|保持施事、受事、时间，改变句型|核对角色绑定和操作一致
合句|合并同一对象的两条描述|不得将后一条件传播到其他对象
拆句|将主句与限制条件分开|跨句条件仍绑定原对象
数量词变化|保持名词，改变数量或仅改变量词|数量改变需更新目标，等值量词应保持
方言或区域口语习惯词|地区词与标注同义标准词对照|需地区使用者确认，不按字面强行归一
等价单位换算|对照1小时与60分钟，再改成61分钟|前两者等值，第三项不等值，需核对解析
语义角色顺序调整|调换受益方与执行方的表面顺序|按角色而非位置绑定
近义替换|逐个替换动作词并保留否定范围|同义操作不变，近义但权限不同要分开
限定词变化|切换仅、至少、至多|比较允许集合，不能一律按等义改写
远距离修饰|在目标和修饰词之间插入另一实体|修饰范围不能就近误绑
句尾追补参数|将同一参数移到句尾|仍归属原任务
同句即时改口|保留旧值并追加明确替代值|只让最终确认的值生效
多层定语嵌套|增减不改变对象的定语层级|实体与条件范围不变
无关实体干扰|新增非目标实体|不能切换办理对象
槽位次序重排|交换字段排列|归一化字段映射不变
疑似同音错字|同音字分别对应唯一和多个目录对象|唯一候选可核实，多候选须消歧
私有叫法|同名跨用户或跨应用、地点、配置绑定|只查当前用户的相应类别，禁止跨用户复用
同一请求分多条消息发送|保持顺序，改变消息边界|合并后等义，仅办理一次
暂缓回答先查信息|暂缓与明确拒绝对照|保留待补状态，建议移到应答方式
纠正对方理解而非自己改口|保持最终值，改变原话与系统复述的一致性|区分识别纠错和需求变更
"""


def classify(baseline,e):
    checks=derive(e)
    logic=reasoning(e)
    specs={}
    for line in CONTRASTS.strip().splitlines():
        key,control,expected=line.split("|")
        assert key not in specs
        specs[key]=(control,expected)
    result=[]
    used=set()
    for row in baseline:
        if row["外部等级"]!="证据不足" or row["补充核验"]:
            continue
        p=row["路径"]
        parts=p.split(SEP)
        group,x=parts[-2:]
        if (group,x) in checks:
            method,reason,decision,action=checks[group,x]
            level="局部核验" if group in e["枚举"] or method!=LOGIC else "条件推导"
            if group in ("业务与应用","周期适用日期"):
                level="条件推导"
        elif group in logic:
            method,reason,decision,action=logic[group]
            level="条件推导"
        else:
            key=x if x in specs else group
            reason,action=specs[key]
            used.add(key)
            method=TASK
            level="待实测对照"
            decision="待验证"
        result.append(dict(路径=p,方法=method,层次=level,依据=reason,结论=decision,建议=action))
    assert used==set(specs),set(specs)-used
    assert len(result)==len({r["路径"] for r in result})==354
    return result

def task_scan(records):
    """Compare aligned legacy values across all tasks. A missing alignment is not a failure."""
    domains=CONFIG["domains"]
    axes={k:{v:code for code,v in domains[k].items()} for k in ("P2","P4","P5")}
    report={}
    for r in records:
        path=r["路径"]
        parts=path.split(SEP)
        g,v=parts[-2:]
        axis,first,second=None,None,None
        if isinstance(domains.get(g),list) and v in domains[g] and len(domains[g])>1:
            axis=g
            first=v
            second=next(x for x in domains[g] if x!=v)
        if parts[0]=="意图表达":
            if g in axes["P2"] and v in ("是","否"):
                axis="P2"
                first,second=g,"发起新建保障办理"
                if v=="否":
                    first,second=second,first
            for k in ("P4","P5"):
                if v in axes[k]:
                    axis,first,second=k,v,"无"
        if not axis:
            continue
        def decision(t,val):
            return probe(t,**{axis:axes[axis][val] if axis in axes else val})
        diffs=[]
        for task in TASKS.values():
            a,b=decision(task,first),decision(task,second)
            if a!=b:
                diffs.append({"任务":task["title"].split("（")[0],"本项匹配":a,"对照匹配":b})
        report[path]={"本项":first,"对照":second,"差异":diffs}
    return report


def build(baseline):
    e={"程序":real_checks(),"目录":catalog(),"枚举":finite(),"参考模型":models(),"外部复核":empirical()}
    records=classify(baseline,e)
    e["任务对照"]=task_scan(records)
    e["逐项"]=records
    return e

def report(e):
    rr=e["逐项"]
    scans=e["任务对照"]
    totals=Counter(r["层次"] for r in rr)
    flips=sum(bool(v["差异"]) for v in scans.values())
    prof=e["外部复核"]["画像"]
    rut=e["外部复核"]["改写"]
    assert sum(prof[k] for k in ("卡顿正值","卡顿零值","卡顿缺值"))==300
    assert e["目录"]["组合"]=={"用途不符仍返回业务":94,"首项":11,"其他项":5}
    assert e["枚举"]["周期缺失"]["混合"]==9 and e["枚举"]["背景事件分布"]["未归类"]==18
    assert e["枚举"]["时间合法性"]["零时长"]==552 and e["目录"]["时延通过"]==[0,50,299,300]
    assert sum(e["目录"]["指标"].values())==462
    assert len(TASKS)==65
    flow=Counter((r["路径"].split(SEP)[0],r["层次"]) for r in rr)
    dims=list(dict.fromkeys(r["路径"].split(SEP)[0] for r in rr))
    summary=f"""# 354 条因子取值补充评审

[五类方法与首轮结论](因子取值五类论证.md) · [354 条明细](因子取值补充明细.md) · [实验记录](../experiments/因子取值校准/五类论证/补充结果.json)

**建议先统一偏好计数口径、核对用途校验、修订周期缺失分类。** 本轮只处理首轮没有外部依据且未获补充核验的 354 条路径。{totals['局部核验']} 条有程序或有限枚举对照，{totals['条件推导']} 条给出有前提的推导，{totals['待实测对照']} 条写出了对照与预期，尚未实测语义或行为。三者不改变原外部证据等级。

## 一、五类方法与本轮发现

| 论证方法 | 核心依据 | 适用因子 |
|---|---|---|
| 数据实证 | 300 份画像与公开基准同源改写对照 | 多应用、卡顿、应答变化 |
| 业务规则推导 | 应用用途目录、参数校验和套餐配置 | 应用合法性、指标集合、边界 |
| 数学逻辑推导 | 时间窗、缺失掩码、集合与区间枚举 | 背景分布、周期缺失、绑定关系 |
| 状态演进推导 | 固定和交替画质写入、重复来源控制 | 偏好形成、事件身份 |
| 评测能力反向推导 | 任务条件替换、对照动作和判定标准 | 经验复用、交互行为、语义变化 |

| 因子 | 实验或推导依据 | 结论 | 修改建议 |
|---|---|---|---|
| 重复关系 | 三档固定画质和720、1080交替写入均在4、5、7次激活，重复同一来源只计一次。高频习惯任务均拒绝不同配置 | 偏好写入和任务条件的计数粒度有差异 | 分开记录同业务与同配置次数，先明确哪种偏好允许激活 |
| 业务合法性 | 11个应用×10个用途，支持16对。94对未登记用途仍能解析出业务 | 解析结果不能证明用途合法 | 用途先查目录，单独测试完整办理链是否拦截 |
| 业务与应用 | {prof['多应用']}/300份画像包含多个正权重应用，{prof['有目录外标识']}/300份含当前目录无法直接匹配的标识 | 有多应用基础，标识体系有差异 | 做别名和用途映射，不能据此认定目录外请求或支线条数 |
| 实际运行结果 | 卡顿代理值为正、为零、缺失分别为{prof['卡顿正值']}、{prof['卡顿零值']}、{prof['卡顿缺值']}份 | 缺测和零值有别，无法定位单场次 | 保留结果未知，另查中断回执 |
| 背景事件分布 | 四个事件分到四个有序等长窗口，35个计数向量中18个未归类，如0、2、2、0 | 给定定义下四类不完备 | 补不规则分布，或保留原始密度向量 |
| 周期缺失 | 五期32种掩码中9种包含多个缺失段且有连续段，如第1、2、4期缺失 | 连续与间断可共存 | 分别记录缺失段数和最长连续长度 |
| 时间合法性 | 同日整点与时长共14375组，552组起止相同且时长为正 | 不属于严格起止倒置，可归时长矛盾 | 明确零时长归属和判定顺序 |
| 多业务共享 | 两个业务各从三段中选非空集合，49对中7对相同、12对分离、30对部分共享 | 共享与独立的边界需定义 | 按绑定集合派生，保留部分共享 |
| 初始业务状态 | 预约与生效各自有无共4种，两者可并存 | 用户级单选可能漏掉并存 | 按在途任务分别记录 |
| 历史方法 | 6种方法均有正反任务，固定正例其他字段，仅改1个条件均由匹配变为不匹配 | 能验证触发条件差异 | 另测停用、替代后是否误用 |
| 交互过程 | 16个可对齐取值在65项任务的基准输入下均未改变匹配结果 | 静态条件未检出逐轮差异 | 加入每轮状态变化与禁止副作用断言 |
| 连续模糊 | RUT-Bench 的{rut['underspecification']['来源数']}个信息不足变体中，{rut['underspecification']['连续改写']}个有相邻两轮文本均被改写 | 连续改写不能证明连续模糊 | 逐轮标注是否仍缺同一必要字段 |
| 冗余修饰 | 信息过载组{rut['information_overload']['总字数增加']}/{rut['information_overload']['来源数']}条总字数增加，虚构参数组{rut['fabricated_parameters']['总字数增加']}/{rut['fabricated_parameters']['来源数']}条也增加 | 长度增加不具特异性 | 对照归一化槽位和可执行条件 |

## 二、核验范围

| 维度 | 程序或枚举 | 条件推导 | 待实测对照 | 另做任务替换 | 其中匹配变化 |
|---|---:|---:|---:|---:|---:|
"""
    for dim in dims:
        valid=[v for k,v in scans.items() if k.startswith(dim+SEP)]
        summary+=f"| {dim} | {flow[dim,'局部核验']} | {flow[dim,'条件推导']} | {flow[dim,'待实测对照']} | {len(valid)} | {sum(bool(v['差异']) for v in valid)} |\n"
    summary+=f"""
前三列按路径互斥计数。后两列是交叉诊断，不能相加。{len(scans)} 条路径可对齐旧规划器，{flips} 条至少改变一项任务的匹配，{len(scans)-flips} 条未变化，{len(rr)-len(scans)} 条未建立对照。变化包含正反方向，同一取值在不同父路径可重复出现。单个核验不能证明整条路径成立。

## 三、复跑与口径

在仓库根目录先按[首轮说明](因子取值五类论证.md)准备数据，再运行 `python -X utf8 -m scripts.factor_followup`。另需同一基准目录中的 `B9_RUT_Bench/hf_data/RUT-Bench.jsonl`。仅输出聚合统计与规则对照。

- 画像按用户计，应用取常用列表正权重键，缺失单列。公开基准在每种行为内按来源任务去重，逐轮比较稳定版和变体，不跨行为累加。数据只作为组级参照。
- 写入固定应用、用途、范围，逐日切换画质，直接调用偏好写入函数。任务匹配独立执行，未验证上游筛选。目录测试遍历已知应用与全体已知用途，另测一个未知应用。指标枚举按业务计数。
- 背景分布依次判断相等、单调、严格交替，按向量等权。五期中至少两个缺失段且至少一段长度大于一即混合，包含整窗缺失的掩码。时间取同日起止小时0至24和时长1至23，24作无效小时。枚举比例不代表自然频率。
- 旧规划器对照以任务各自基准为起点。同名字段取另一目录值，句式与噪声对照无变体，语用特征对照直接新建。后者可能同时改变操作类型，仅用于发现条件敏感性。未检出差异不能证明取值冗余。
- 待实测项给出评测设计，尚未运行对话、模型或真实办理。优先补逐轮字段变更、拒绝后的副作用和历史证据归因。没有独立观测或可区分结果时，不继续细拆。
"""
    details=["# 补充评审逐项明细","","[返回结论](因子取值补充评审.md) · [首轮全部路径](因子取值论证明细.md)","",
             "标题与首列拼接为完整路径。待实测行列出拟做的对照及预期。旧任务匹配变化按独立诊断展示，不替代语义验证。",""]
    last=None
    for r in rr:
        path=r["路径"]
        prefix=SEP.join(path.split(SEP)[:2])
        if prefix!=last:
            details.extend(["## "+prefix,"","| 因子取值 | 实验或推导依据 | 结论 | 修改建议或通过条件 |","|---|---|---|---|"])
            last=prefix
        desc=r["方法"]+" · "+r["依据"]
        if path in scans:
            scan=scans[path]
            desc+=f"<br>旧任务对照「{scan['本项']}」与「{scan['对照']}」，{len(scan['差异'])}/65 项匹配结果变化"
        details.append(f"| {path.removeprefix(prefix+SEP)} | {desc} | {r['层次']} · {r['结论']} | {r['建议']} |")
    return summary,"\n".join(details).replace("\n## ","\n\n## ")+"\n"


if __name__=="__main__":
    data=build(read(DEST/"结果.json")["终端"])
    summary,details=report(data)
    import json
    (DEST/"补充结果.json").write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf8")
    for name,body in (("因子取值补充评审",summary),("因子取值补充明细",details)):
        (root/"docs"/(name+".md")).write_text(body,encoding="utf8")
