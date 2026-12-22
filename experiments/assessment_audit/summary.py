from run import *
from inventory import axis
def hashraw(p):
    return hashlib.sha256(gzip.decompress(p.read_bytes())).hexdigest()
def pct(n,m):
    return round(100*n/m,3) if m else None

def run():
    replay={p.name:hashraw(p)==hashraw(HERE/'replay'/p.name) for p in OUT.glob("*.gz")}
    assert all(replay.values())
    dump('replay-check.json',replay)
    legal=set()
    invalidpairs=Counter()
    allpairs=0
    approved=0
    review=0
    witnesses=set()
    for a,b,why,prod,f,ids in rows(OUT/"pairs.gz"):
        allpairs+=1
        if not why:witnesses.update([a,b])
        if prod:legal.add((a,b))
        if TOK[a][1] in R or TOK[b][1] in R:
            review+=int(not why)
        else:
            approved+=1
            if why:invalidpairs[why]+=1
    single=set(it.chain.from_iterable(legal))
    print("pairs",allpairs,approved,len(legal),len(witnesses),review,flush=True)
    sample=[]
    strata=[]
    pervalue=Counter()
    percode=[]
    combos=[]
    examples=[]
    for seed in SET['seeds']:
        stats=defaultdict(Counter)
        matched_counts=Counter()
        pairs=set()
        exclusions=Counter()
        unmatched=Counter()
        n=0
        miss=0
        previous=Counter()
        multiplicity=Counter()
        for p in sorted(OUT.glob(f's{seed}_*.gz')):
            for row,prev in zip(rows(p),rows(HERE/'before'/p.name),strict=True):
                h,g,activity,f,errors,ids=row
                assert h==prev[0]
                n+=1
                previous['legal']+=int(not prev[-2])
                previous['match']+=int(bool(prev[-1]))
                for st in (stats[g],stats['all']):st["n"]+=1
                if errors:
                    exclusions.update(set(errors))
                    continue
                for st in (stats[g],stats['all']):
                    st["legal"]+=1
                    st["hit"]+=int(bool(ids))
                    st["any_request"]+=int(any(TASKS[CODES[i]]['cost'] for i in ids))
                    st["total"]+=len(ids)
                    st['one']+=int(len(ids)==1)
                if not ids:
                    unmatched[f['交互模式']]+=1
                    if miss<5:
                        examples.append([seed,h,activity,line(f).strip()])
                        miss+=1
                multiplicity[len(ids)]+=1
                pervalue.update(factors(f))
                matched_counts.update(ids)
                pairs.update(links(f))
        assert n==SET["sample"]
        print('unexpected',[(TOK[a],TOK[b]) for a,b in list(pairs-legal)[:10]],flush=True)
        assert pairs<=legal
        for k,c in stats.items():
            name='合计' if k=='all' else ['任务锚点','锚点扰动','稀疏随机','扩展随机'][k]
            strata.append([seed,name,c['n'],c['legal'],pct(c['legal'],c['n']),c['hit'],pct(c['hit'],c['legal']),c['legal']-c['hit'],c['one'],round(c['total']/c['legal'],3),c['any_request']])
        sample.append(dict(seed=seed,stats=stats['all'],previous=previous,pairs=len(pairs),time=get(f'time{seed}.json'),reasons=exclusions,miss_modes=unmatched,hist=multiplicity))
        percode.append(matched_counts)
    steps=[]
    selected=[]
    ever=Counter()
    cumulative=[]
    for seed in SET['seeds']:
        t=Counter()
        hits=set()
        pos=Counter()
        values=set()
        combos=set()
        pairs=set()
        elapsed=0
        previous=[0]*4
        empty=0
        for p in sorted(OUT.glob(f'c{seed}_*.gz')):
            elapsed+=get(p.stem+'.json')
            for j,act,pool,cap,events,opts,chosen in rows(p):
                hits.update(opts)
                empty+=not bool(chosen)
                for idx,h,v in chosen:
                    t[idx]+=1
                    pos['负' if '_NEG_' in CODES[idx] or CODES[idx]=='F3_STOP_OLD' else '正']+=1
                    values.update(v)
                    ever.update(v)
                    pairs.update(it.combinations(v,2))
                    combos.add(h)
                if j in SET['steps']:
                    now=[len(t),len(values),len(pairs),len(combos)]
                    inc=[a-b for a,b in zip(now,previous)]
                    assert pairs<=legal
                    steps.append([seed,j,len(t),inc[0],len(values),inc[1],len(pairs),pct(len(pairs),len(legal)),inc[2],len(combos),inc[3],pos["正"],pos["负"],len(hits-set(t)),empty])
                    previous=now
                    cumulative.append(dict(seed=seed,j=j,selected={k:t[i] for i,k in enumerate(CODES)},never=[k for i,k in enumerate(CODES) if not t[i]],missed=[CODES[i] for i in sorted(hits-set(t))]))
        selected.append(t)
        print("end",steps[-1],flush=True)
        sample[len(selected)-1]["planning_time"]=elapsed
    dump("trajectory.json",cumulative)
    metrics=[]
    reasons=Counter()
    for method in "ABC":
        data=[x for path in sorted(OUT.glob("cap*.gz")) for x in rows(path) if x["method"]==method]
        def metric(label,arr):
            sums=Counter()
            for row in arr:
                sums.update({k:v for k,v in row.items() if isinstance(v,(int,float))})
                if row['questions']<row['requests']:sums["short"]+=1
                if row['questions']:
                    sums['deviation']+=abs(row['dep']/row['questions']-row['ratio'])
                    sums['nonempty']+=1
            total=len(arr)
            return [method,label,total,sums['available'],sums['tasks'],sums['distinct'],sums['new'],sums['actual'],sums['split'],pct(sums['split']-sums['actual'],sums['split']),pct(sums['actual'],sums['events']),pct(sums['questions'],sums['requests']),pct(sums['deviation'],sums['nonempty']),pct(sums['short'],total),round(sums['tasks']/sums['actual'],4),sums['gap'],sums['over'],sums['conflict'],sums['questions'],sums['loss']]
        m=metric('全部',data)
        print(m,flush=True)
        metrics.append(m)
        for k in ['family','activity','events','requests','ratio','days']:
            for value in sorted({r[k] for r in data}):
                metrics.append(metric(k+'='+str(value),[r for r in data if r[k]==value]))
        for r in data:reasons.update(r['reasons'])
    print('unselected',[(k,v) for i,(k,v) in enumerate(TOK) if i in single and not ever[i]])
    summary=dict(pairs=[allpairs,approved,len(legal),len(witnesses),review],invalidpairs=invalidpairs,comparisons=reasons,
       samples=sample,strata=strata,steps=steps,metrics=metrics,examples=examples,replay=len(replay),
       values=[[axis(k),k,str(v),D[k][v] if isinstance(D[k],dict) else '',"默认" if i in single else "待审核",pervalue[i],ever[i]] for i,(k,v) in enumerate(TOK)],
       tasks=[[k,TASKS[k]['title'],TASKS[k]['group'],percode[0][i],percode[1][i],selected[0][i],selected[1][i]] for i,k in enumerate(CODES)])
    dump("summary.json",summary)
if __name__=="__main__":run()
