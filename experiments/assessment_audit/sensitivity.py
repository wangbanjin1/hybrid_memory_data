"""One-factor perturbations in the 65 semantic cases, no parameter generation."""
from run import *
def audit():
    totals=defaultdict(Counter)
    perturbations=defaultdict(list)
    valid=[]
    for i,(f,_) in FIX.items():
        f=norm(f)
        def sign(g):
            if list(invalid(g,{})):return None
            return (tuple(matched(g,{})),span_days(g),P.base_cost(g))
        base=sign(f)
        assert base
        for k in D:
            change=totals[k]
            for v in list(D[k])+([None] if k in f else []):
                if v==f.get(k) or v in R:continue
                test=sign(f|{k:v}) if v is not None else sign(norm({a:b for a,b in f.items() if a!=k}))
                change['trials']+=1
                if test is None:change['filter']+=1
                else:
                    change['match']+=int(base[0]!=test[0])
                    change['cost']+=int(base[1:]!=test[1:])
        for field in TASKS[CODES[i]]['conditions']:
            if field in f:
                h={k:v for k,v in f.items() if k!=field}
                ok,why=match(h,i)
                perturbations[CODES[i]].append([field,ok,why])
    dump("ablation.json",perturbations)
    for k in D:
        c=totals[k]
        label="任务匹配" if c['match'] else "容量或跨度" if c['cost'] else "合法性筛选" if c["filter"] else "未观察到独立影响"
        valid.append([k,c["trials"],c["filter"],c["match"],c["cost"],label])
    dump("sensitivity.json",valid)
    print(Counter(row[-1] for row in valid),sum(map(len,perturbations.values())))
if __name__=="__main__":audit()
