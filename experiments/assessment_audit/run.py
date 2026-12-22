"""Reproducible symbolic planning audit. Run from repo root. See README.md."""
import sys, json, gzip, random, time, hashlib, math, itertools as it
from collections import defaultdict,Counter
from pathlib import Path
from cases import fixtures

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
BASE="--baseline" in sys.argv
OUT=HERE/("before" if BASE else "replay" if "--replay" in sys.argv else "after")
OUT.mkdir(exist_ok=True)
sys.path.insert(0,str(HERE/"baseline" if BASE else HERE/"snapshot" if "--replay" in sys.argv else ROOT))
from src.assessment_plan import planner as P
from src.assessment_plan.factors import DOMAINS as D, RULES,CONFIG,invalid,span_days
from src.assessment_plan.planner import TASKS
SET=json.loads((HERE/"settings.json").read_text(encoding="utf8"))
CODES=list(json.loads((HERE/"baseline/configs/assessment_plan/tasks.json").read_text(encoding="utf8")))
FIX=fixtures()
assert set(CODES)==set(TASKS)
R=CONFIG["review"]
APPS=[(k,s) for k,a in RULES["app_catalog"].items() for s in a["sub_services"]]
def norm(f):
    return {"P1":"P1_000","P4":"P4_000","P5":"P5_000"}|{k:v for k,v in f.items() if v is not None}
def dump(name,d):
    p=OUT/name
    tmp=p.with_suffix(".tmp")
    tmp.write_text(json.dumps(d,ensure_ascii=False,indent=1),encoding="utf8")
    tmp.replace(p)
def get(name):
    return json.loads((OUT/name).read_text(encoding="utf8"))
def line(x):
    return json.dumps(x,ensure_ascii=False,separators=(',',':'))+'\n'
def rows(p):
    with gzip.open(p,"rt",encoding="utf8") as file:
        for l in file: yield json.loads(l)
def profile(i,activity="medium"):
    return dict(activity=activity,pool="holdout" if CODES[i].startswith("E4") else "regular")
def match(f,i):
    errors=list(invalid(f,profile(i)))
    if errors:return False,errors
    audit={}
    good={x["id"] for x in P.candidates(f,profile(i),audit)}
    return CODES[i] in good,audit.get(CODES[i],[])
def check():
    results=[]
    for i,code in enumerate(CODES):
        f,delta=FIX[i]
        f=norm(f)
        a,why=match(f,i)
        b,why2=match(norm(f|delta),i)
        redundant=[]
        for key in TASKS[code]["conditions"]:
            if key in f and match({k:v for k,v in f.items() if k!=key},i)[0]:
                redundant.append(key)
        results.append(dict(id=code,positive=a,negative=not b,case=f,change=delta,reason=why+why2,removable=redundant))
    dump("cases.json",results)
    print("failed",[(i,x["reason"]) for i,x in enumerate(results) if not(x["positive"] and x["negative"])])
    probes=[]
    def test(label,actual,expected):
        probes.append([label,actual,expected,actual==expected])
    for label,i,extra in [
        ("咨询不构成独立新建",23,dict(P2="P2_006")),
        ("仅一条明确绑定前已存在同名约定",61,dict(初始个人约定="应用简称",简称对应对象数=2)),
        ("已办完的历史不能归为未办",2,dict(事件执行状态="已结束")),
        ("业务目标改为咨询后不应仍选缺参办理",27,dict(P2="P2_006")),
        ("冷启动已有目标记录",18,dict(有效重复次数=2)),
        ("历史指代不能做纯意图",23,dict(P3="P3_005")),
        ("只问规则不应入选时间平移",10,dict(P2="P2_005")),
        ("双源不同场次不能构成交叉印证",1,dict(跨源事件关联="不同场次")),
        ("仅单据不能建立按地点的两份明确约定",16,dict(事件证据来源="仅单据")),
        ("已停用的场馆经验不可迁移",36,dict(处理经验变更="停用"))]:
        test(label,match(norm(FIX[i][0]|extra),i)[0],False)
    for label,extra in [
      ("不可将未执行咨询计入实际运行",dict(事件执行状态="仅咨询",实际运行结果="卡顿")),
      ("空白历史不能安排偏好变更",dict(历史范围="空白",变更期限="限期")),
      ("限制无干扰时的事件数",dict(干扰事件数量=2,干扰事件类型="无")),
      ("不同场次至少需要两条事件",dict(跨源事件关联="不同场次")),
      ("个人约定不能来自仅有单据的历史",dict(事件证据来源="仅单据",简称对应对象数=1,初始个人约定="无")),
      ("单业务不能使用多业务共享",dict(参数适用范围="多业务共享")),
      ("纯问候不能按完整办理模式出题",dict(P2="P2_025"))]:
        f=norm(FIX[23][0]|extra)
        test(label, P.base_cost(f)[1] if '至少需要' in label else bool(list(invalid(f,{}))),2 if '至少需要' in label else True)
    for label,idx,expected in [("场所绑定与事实检查复用",[12,60],1),("临时生效与到期共用变更",[4,5],1),
      ("双源同一场次事实与质量定位",[60,9],2),("周期和稳定偏好同组自主选择",[0,17,62],5),
      ("相同历史的简称形成及复用",[15,61],1)]:
        f=norm({k:v for i in sorted(idx,key=lambda j:TASKS[CODES[j]]['cost']) for k,v in FIX[i][0].items()})
        found=[x for x in P.candidates(f,{}, {}) if x['id'] in [CODES[i] for i in idx]]
        r=P.solve(found,f,dict(days=365,events=30),{"依赖":5,"独立":5},{},1000)
        test(label,r["events"] if len(found)==len(idx) else -1,expected)
    print("probes", [x for x in probes if not x[-1]])
    dump("probes.json",probes)

def sample(rng,j):
    pick=rng.choice
    i=rng.randrange(65)
    # Four separately reported strata. The final two don't use any task fixture.
    f=norm(FIX[i][0] if j%4<2 else FIX[23][0])
    f.update(P1=pick(list(D["P1"])),P4=pick(list(D["P4"])),背景事件分布=pick(D["背景事件分布"]),
        时间跨度=pick(D["时间跨度"]),网络限制=pick(D["网络限制"]),历史回溯距离=pick(D["历史回溯距离"]))
    if j%4==1:
        for k in rng.sample(list(FIX[i][0]),2):f[k]=pick(list(D[k]))
    if j%4>=2:
        app,sub=pick(APPS)
        f.update(目标应用=app,子业务类型=sub,交互模式=pick(list(D["交互模式"])))
        for k in ("P2","P3","P5"):f[k]=pick(list(D[k]))
        for k in rng.sample(CONFIG["story"],6):f[k]=pick(list(D[k]))
    if j%4==3:
        for k in rng.sample(list(D),8):f[k]=pick(list(D[k]))
    return f

def matched(f,pr):
    # Both pools independently matched. No combining the selected sets.
    return [CODES.index(x['id']) for pool in ("regular","holdout")
            for x in P.candidates(f,pr|dict(pool=pool),{})]

def batch(seed):
    n=SET["sample"]
    seen=set()
    tic=time.perf_counter()
    for start in range(0,n,SET["batch"]):
        path=OUT/f"s{seed}_{start:06d}.gz"
        if path.exists():
            seen.update(x[0] for x in rows(path))
            continue
        tmp=path.with_suffix(".tmp")
        rng=random.Random(seed*1000000+start)
        with gzip.open(tmp,"wt",encoding="utf8",compresslevel=2) as out:
            for j in range(start,min(n,start+SET["batch"])):
                while True:
                    f=sample(rng,j)
                    h=P.key_for(f)
                    if h not in seen:break
                seen.add(h)
                pr=dict(activity=rng.choice(SET["activities"]))
                errors=list(invalid(f,pr))
                ids=[] if errors else matched(f,pr)
                out.write(line([h,j%4,pr["activity"],f,errors,ids]))
        tmp.replace(path)
        print(seed,start+SET["batch"],round(time.perf_counter()-tic,2),flush=True)
    elapsed=time.perf_counter()-tic
    if not (OUT/f"time{seed}.json").exists():dump(f"time{seed}.json",elapsed)

if "check" in sys.argv:check()
if "sample" in sys.argv:
    for seed in SET["seeds"]:batch(seed)

# Extend a pair only in the connected components of the validator that require
# extra fields. Missing optional fields are wildcards, never task completions.
def complete(pair):
    f=dict(pair)
    if f.get('参数适用范围') in ('多业务共享','各业务独立') or '业务组合' in f:f.setdefault('业务数量','多业务')
    if f.get('参数适用范围')=='分时段配置':f.setdefault('时间段数量','多时间段')
    if f.get('时间合法性')=='时长矛盾':f.setdefault('时间要素组合','三项齐全')
    if f.get('临时变更叠加','无叠加')!='无叠加':f.setdefault('变更期限','限期')
    if any(k in f for k in ('周期缺失','周期适用日期','周期内时间浮动')):f.setdefault('周期粒度','日')
    if '干扰事件类型' in f:f.setdefault('干扰事件数量',int(f["干扰事件类型"]!="无"))
    if f.get("事件证据来源")=="仅单据" and f.get("简称对应对象数"):f.setdefault("初始个人约定","应用简称")
    f.setdefault("P2","P2_027" if f.get("业务合法性")=="白名单外" else "P2_002")
    f.setdefault("P3","P3_004")
    length=f.get("会话长度","1")[0]
    default_mode="I1.1"
    if f["P2"] in ("P2_025","P2_026","P2_027","P2_033"):default_mode="I1.4"
    elif f["P2"]=="P2_006":default_mode="I1.5"
    elif f["P3"] in ("P3_005","P3_011","P3_012"):default_mode="I1.3"
    f.setdefault("交互模式",{"1":default_mode,"2":"I2.11","3":"I3.1"}[length])
    if f['交互模式']=='I1.3' and f['P3'] in ('P3_002','P3_003'):f.setdefault("P5","P5_009")
    f=norm(f)
    profile={"allow_review":True}
    a=f.get('目标应用')
    sub=f.get('子业务类型')
    reason="无可用应用"
    for k in ([a] if a else D['目标应用']):
        app=RULES['app_catalog'][k]
        opts=[sub] if sub else list(app["sub_services"])+[s for s in D["子业务类型"] if s not in app['sub_services']]
        for s in opts:
            wrong=s not in app['sub_services']
            if wrong and not (a and sub or f.get('业务合法性')=="应用与用途不匹配" or '参数类型' in f):continue
            x=f|dict(目标应用=k,子业务类型=s)
            if wrong:x.setdefault('业务合法性','应用与用途不匹配')
            if "参数类型" in f and "参数合法性" not in f:
                from src.assessment_plan.factors import business_constraints, METRICS
                b=business_constraints(x,profile)
                if METRICS[f["参数类型"]] not in b['required']+b['optional']:x["参数合法性"]="业务不支持"
            errors=list(invalid(x,profile))
            if not errors:return x,""
            reason=errors[0]
            if not any(y in reason for y in ("应用","指标","用途")):return None,reason
    return None,reason

def factors(f):
    return {INDEX[k,v] for k,v in f.items() if (k,v) in INDEX}
INDEX={v:i for i,v in enumerate((k,x) for k,vs in D.items() for x in vs)}
TOK=list(INDEX)
def links(f):
    return set(it.combinations(sorted(factors(f)),2))

def enumeration():
    start=time.perf_counter()
    legal=set()
    p=OUT/"pairs.gz"
    with gzip.open(p,'wt',encoding='utf8') as fh:
        for a,b in it.combinations(range(len(TOK)),2):
            if TOK[a][0]==TOK[b][0]:continue
            f,reason=complete([TOK[a],TOK[b]])
            prod=bool(f) and not set(f.values()).intersection(R)
            ids=matched(f,{"allow_review":True}) if f else []
            fh.write(line([a,b,reason,prod,f,ids]))
            if prod:legal.add((a,b))
    seen=set(it.chain.from_iterable(legal))
    print("production",len(seen),len(legal), "excluded", [x for i,x in enumerate(TOK) if i not in seen],flush=True)
    stats=[]
    with gzip.open(OUT/"focused.gz",'wt',encoding="utf8") as fh:
        for title,i,axes in [
          ("周期规律",17,["周期粒度","周期缺失","周期内时间浮动","有效重复次数"]),
          ("偏好更新",5,["初始偏好","偏好变化方式","变更期限","临时变更叠加"]),
          ("多源冲突",1,["事件证据来源","跨源事件关联","多源证据关系","事件执行状态"]),
          ("历史指代",10,["参照方式","时间调整方式","交互模式","P3"])]:
            counts=Counter()
            for vals in it.product(*(D[k] for k in axes)):
                f=norm(FIX[i][0]|dict(zip(axes,vals)))
                reasons=list(invalid(f,{}))
                ids=matched(f,{}) if not reasons else []
                fh.write(line([title,f,reasons,ids]))
                counts["n"]+=1
                counts["legal"]+=int(not reasons)
                counts["any"]+=int(bool(ids))
                counts["target"]+=int(i in ids)
            stats.append([title,axes,counts])
    dump("focused.json",stats)
    print("enumerated",time.perf_counter()-start)
if "pairs" in sys.argv:enumeration()

def options(fs,pr):
    story=None
    cand={}
    for f in fs:
        if list(invalid(f,pr)):continue
        s={k:v for k,v in f.items() if k in P.HISTORY_KEYS}
        if story is None:story=s
        assert story==s
        for x in P.candidates(f,pr,{}):
            cand[x['id'],x['combo']]=x
    return story,list(cand.values())

def state(xs,s):
    # Independent reconstruction of episode costs, locks and quotas.
    counts=Counter(x["track"] for x in xs)
    occupied=[x["combo"] for x in xs if x['requests']]
    locks=defaultdict(set)
    packs=Counter()
    for x in xs:
        for k,v in x['locks'].items():locks[k].add(v)
        for k,n in x['packs'].items():packs[k]=max(packs[k],n)
    conflicts=int(any(len(v)>1 for v in locks.values()) or len(occupied)!=len(set(occupied)))
    repeat='自主选择' if s.get('配置选择方式')=='用户自主选择' else '重复记录'
    packs[repeat]=max(packs[repeat],s.get('有效重复次数',0))
    packs['干扰']=max(packs['干扰'],s.get('干扰事件数量',0))
    if "变更期限" in s:packs["变更"]=max(packs["变更"],1+int(s.get("临时变更叠加","无叠加")!="无叠加"))
    if any(packs[k] for k in ('同日两场','子业务对照','场所关联','目标场次','使用印证')):packs.pop('已执行事实',None)
    e=max(sum(packs.values()),s.get('历史回溯距离',-1)+1,int('事件执行状态' in s),
          2 if '事件时间关系' in s or s.get('目标时段覆盖')=='跨时段' or (not BASE and s.get("跨源事件关联")=="不同场次") else 0)
    return counts,e,max([span_days(s)]+[x['days'] for x in xs]),conflicts

def rank(xs,used,events):
    ids={x['id'] for x in xs}
    return (sum(x["requests"] for x in xs),sum(not used[k] for k in ids),len(ids),len(xs),-sum(used[x['id']] for x in xs),-events)
def feasible(st,spec,q):
    counts,e,d,c=st
    return not c and e<=spec['events'] and d<=spec['days'] and all(counts[k]<=q[k] for k in q)

def pools(activity):
    count={"short":4,"medium":5,"long":7}[activity]
    # A compact candidate set with real shared-history opportunities.
    for family,keys,extra in [
        ('周期',[17,19,23,27,29],dict(周期粒度='月',有效重复次数=count,周期适用日期="不限",变更对比="不同")),
        ('场次',[9,10,13,23,27,34],dict(目标时段覆盖="跨时段",事件执行状态="已结束",事件证据来源="对话与单据")),
        ('变更',[16,23,27,29,33],dict(偏好适用范围="地点",变更影响范围="单一场景",初始偏好="无",偏好变化方式="明确修改",变更期限="限期",事件证据来源="仅对话"))]:
        seed={k:v for k,v in FIX[keys[0]][0].items() if k in P.HISTORY_KEYS}|extra
        fs=[norm({k:v for k,v in FIX[i][0].items() if k not in P.HISTORY_KEYS}|seed) for i in keys]
        story,items=options(fs,dict(activity=activity))
        yield family,story,items,fs

def cost_separate(xs,s):
    initial=state([],s)[1]
    return initial+sum(state([x],s)[1]-initial for x in xs)

def capacity():
    rng=random.Random(SET["seeds"][0])
    specs=list(it.product(SET['events'],SET['requests'],SET['ratios'],SET['days']))
    for act in SET["activities"]:
        for family,s,items,fs in pools(act):
            name=OUT/f"cap_{act}_{family}.gz"
            assert 4<=len(items)<=12,(family,len(items))
            used=Counter({k:(i%4) for i,k in enumerate(CODES)})
            stats=[]
            for m in range(1<<len(items)):
                xs=[x for j,x in enumerate(items) if (m>>j)&1]
                st=state(xs,s)
                if not st[-1]:stats.append((st,rank(xs,used,st[1])))
            temp=name.with_suffix('.tmp')
            with gzip.open(temp,'wt',encoding='utf8',compresslevel=2) as out:
                for e,n,r,d in specs:
                    spec=dict(events=e,requests=n,ratio=r,days=d)
                    q=P.budget(spec)
                    allowed=feasible(state([],s),spec,q)
                    oracle=max((rank0 for st,rank0 in stats if feasible(st,spec,q)),default=None)
                    for method in 'ABC':
                        if not allowed:
                            xs=[]
                            why={'故事线容量不足':1}
                        elif method=='C':
                            result=P.solve(items,s,spec,q,dict(tasks=used),100000)
                            xs=result['selected']
                            why=Counter(x["reason"] for x in result["rejected"])
                            assert not result['truncated'] and result['events']==state(xs,s)[1]
                            assert result['initial_events']+sum(x["added_events"] for x in xs)==result['events']
                        else:
                            xs=[]
                            why=Counter()
                            seq=items.copy()
                            if method=='A':rng.shuffle(seq)
                            else:seq.sort(key=lambda x:(used[x['id']],x['id']))
                            for x in seq:
                                trial=xs+[x]
                                st=state(trial,s)
                                if not feasible(st,spec,q):why['配额或约束不符']+=1
                                elif method=='B' and cost_separate(trial,s)>e:why['独立计费不足']+=1
                                else:xs=trial
                        counts,cost,days,conflict=state(xs,s)
                        if not allowed:cost=days=0
                        split=cost_separate(xs,s) if allowed else 0
                        charged=split if method=='B' else cost
                        questions=counts['独立']+counts['依赖']
                        score=rank(xs,used,cost)
                        out.write(line(dict(activity=act,family=family,method=method,**spec,available=allowed,
                            chosen=[x["id"] for x in xs],tasks=len(xs),distinct=score[2],new=score[1],questions=questions,
                            dep=counts["依赖"],target=q["依赖"],actual=charged,split=split,conflict=conflict,
                            over=int(charged>e or days>d or questions>n or any(counts[k]>q[k] for k in q)),
                            gap=None if oracle is None else int(score!=oracle),loss=None if oracle is None else oracle[0]-questions,
                            reasons=why if questions<n else {})))
            temp.replace(name)
            dump(name.stem+'.json',dict(grid=fs,story=s,items=items,subsets=len(stats)))
            print(act,family,len(items),len(stats),flush=True)

if "capacity" in sys.argv:capacity()

def one_round(seed,j,used,pairs):
    rng=random.Random(seed*1000000+j)
    i=rng.randrange(len(CODES))
    act=rng.choice(SET["activities"])
    pr=profile(i,act)
    # Deliberately mix fixtures with non-targeted strata. A history is fixed across offers.
    f=norm(FIX[i][0] if j%3 else sample(rng,2))
    if j%3==2:
        for k in rng.sample(list(D),6):f[k]=rng.choice(list(D[k]))
    f.update(背景事件分布=rng.choice(D["背景事件分布"]),网络限制=rng.choice(D["网络限制"]),
             时间跨度=rng.choice(D["时间跨度"]),时间要素组合=rng.choice(D["时间要素组合"]))
    fs=[f]
    for z in range(2):
        alt=FIX[rng.choice([10,13,17,23,26,27,29,31,33,34])][0]
        g=norm({k:v for k,v in f.items() if k in P.HISTORY_KEYS}|{k:v for k,v in alt.items() if k not in P.HISTORY_KEYS})
        for k in ("P1","P4","P5"):g[k]=rng.choice(list(D[k]))
        fs.append(g)
    s,items=options(fs,pr)
    cap=dict(events=rng.choice(SET["events"]),days=rng.choice(SET["days"]),requests=rng.choice([1,3,5]),ratio=rng.choice(SET["ratios"]))
    q=P.budget(cap)
    bykey={P.key_for(x):x for x in fs}
    selected=[]
    actual=0
    if s and feasible(state([],s),cap,q):
        r=P.solve(items,s,cap,q,dict(tasks=used,pairs=pairs),20000)
        assert not r["truncated"]
        st=state(r["selected"],s)
        assert feasible(st,cap,q) and st[1]==r["events"]
        actual=r["events"]
        for x in r["selected"]:
            feature=s if not x["requests"] else bykey[x['combo']]
            selected.append([CODES.index(x['id']),x['combo'],sorted(factors(feature))])
    return [j,act,pr['pool'],cap,actual,sorted({CODES.index(x["id"]) for x in items}),selected]

def converge(seed):
    used=Counter()
    pairs=Counter()
    def credit(row):
        for idx,combo,_ in row[-1]:
            used[CODES[idx]]+=1
            pairs[CODES[idx]+"@"+combo]+=1
    total=0
    for start in range(0,max(SET["steps"]),1000):
        name=OUT/f"c{seed}_{start:05d}.gz"
        clock=name.stem+'.json'
        if name.exists() and (OUT/clock).exists():
            for row in rows(name):credit(row)
        else:
            temp=name.with_suffix('.tmp')
            tic=time.perf_counter()
            with gzip.open(temp,'wt',encoding='utf8',compresslevel=2) as file:
                for j in range(start+1,start+1001):
                    row=one_round(seed,j,used,pairs)
                    credit(row)
                    file.write(line(row))
            temp.replace(name)
            dump(clock,time.perf_counter()-tic)
        total+=get(clock)
    print(seed,"convergence",round(total,3),len(used),set(CODES)-set(used),flush=True)
if "converge" in sys.argv:
    for seed in SET["seeds"]:converge(seed)
