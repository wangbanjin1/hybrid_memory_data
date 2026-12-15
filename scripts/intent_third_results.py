"""Third round evidence tables. Only independently elicited features enter coverage denominators."""
from intent_third_match import *
from collections import Counter,defaultdict
from itertools import combinations
from intent_second import QUOTA
results=folder/'结果'
results.mkdir(exist_ok=True)
fine='细粒度因子匹配'
coarse='仅父类匹配'
none='完全未匹配'
un='无法判断'
invalid='无效或重复'
new='本轮独立提取'
parentnames=set(parents.values())
byname={**aliases,**{v['label']:k for k,v in factors.items()}}
def fname(n):
    return factors[n]['group']+' → '+factors[n]['label'].replace('，输入含｜','').split('如请问')[0]
def judge(x,a,v):
    label,e,source=a
    v=str(v).strip()
    n=byname.get(v)
    if n is None:
        pieces=re.split(r'[:：=→]',v)
        possible={byname[z.strip()] for z in pieces if z.strip() in byname}
        if len(possible)==1:
            candidate=next(iter(possible))
            if all(byname.get(z.strip())==candidate or z.strip()==factors[candidate]['group'] for z in pieces):
                n=candidate
    if v=='无效':return invalid,'','','模型剔除'
    if source=='上轮闭集' and byname.get(label)!=n:
        return un,'','','与历史因子不一致'
    if v in parentnames:return coarse,v,'',''
    if v=='无匹配':return none,'','',''
    if n is None:return un,'','','模型待核' if v=='待核' else '字典外返回值'
    r=factors[n]
    if r['evidence']=='对照' or (r['evidence']=='上下文' and '｜' not in x['text']):
        return un,'','','缺少必要对照或上下文'
    if r['evidence']=='业务' and r['parent'] not in ['S2.1','S3.1','S3.2','S3.3']:
        return un,'','','需业务清单或规则'
    if r['id']=='X1-01' and '｜' not in x['text']:return un,'','','只有单条发言'
    if r['label'] in ['单独问候','单独告别'] and len(x['text'])>9:return un,'','','非单独寒暄'
    if r['label']=='提出实际办理或变更要求' and re.search('推荐|帮我查|查一下|帮我找|咨询|询问|查询|提问|能否|可否|怎么办',label+e) and not re.search('帮我取消|给我开通|帮我办理',e):
        return un,'','','查询与办理边界待核'
    return fine,r['group'],n,''
def status(s):
    kinds = {a['type'] for a in s} - {invalid}
    if fine in kinds:
        return '完全匹配' if kinds == {fine} else '部分匹配'
    if coarse in kinds:
        return '部分匹配' if none in kinds else coarse
    if none in kinds:
        return none
    return un
def supplemented(x):
    return status(x['orig']+[a for a in x['entries'] if a['source']!=new and a['type']==fine])
def collect(partial=False):
    cases=[]
    faults=[]
    for j,p in chunks():
        path=out/f'match_{j:04d}.json'
        redo=(out/f'redo_{j:04d}.json').exists()
        if redo:path=out/f'rematch_{j:04d}.json'
        if not path.exists() and partial:continue
        b=json.loads(path.read_bytes())
        assert b['ids']==[r['id'] for r in p]
        raw=json.loads((out/(('redo' if redo else 'discover')+f'_{j:04d}.json')).read_bytes())['data']
        it=prepare(j,p)
        flat=flatten(p,it)
        values=b['data']
        if set(values)!={str(i+1) for i in range(len(flat))}:faults.append((j,len(values),len(flat)))
        idx=0
        for i,r in enumerate(p,1):
            k=r['id'];x=prior[k];entries=[];seen=set()
            for a in it[k]:
                idx+=1
                v=values.get(str(idx),'')
                typ,g,n,why=judge(x,a,v)
                if (a[0],a[1]) in seen:typ,g,n,why=invalid,'','','同名同证据'
                seen.add((a[0],a[1]))
                entries.append(dict(label=a[0],e=a[1],source=a[2],type=typ,g=g,n=n,reason=why,v=v))
            orig=[e for e in entries if e['source']==new]
            pairs=normalize(raw.get(str(i)))
            missing=max(0,len(pairs)-len(orig))
            if not orig and not pairs:missing=1
            for _ in range(missing):
                e=dict(label='缺有效引文',e='',source=new,type=un,g='',n='',reason='独立提取缺项或原文未定位',v='')
                orig.append(e);entries.append(e)
            cases.append(dict(id=k,s=x['s'],text=x['text'],entries=entries,orig=orig,status=status(orig),old=bool(x['kept'])))
    return cases,faults
def output(name,head,rs):
    with (results/(name+'.csv')).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f);w.writerow(head)
        for row in rs:w.writerow([("'"+x if isinstance(x,str) and x.lstrip().startswith(('=','-','+','@')) else x) for x in row])
def ratio(x,y):return f'{100*x/y:.2f}%' if y else '—'
def overview(cases):
    c=Counter(a['type'] for x in cases for a in x['orig'])
    d=c[fine]+c[coarse]+c[none]
    return [len(cases),d,c[fine],c[coarse],c[none],c[un],ratio(c[fine]+c[coarse],d),ratio(c[fine],d)]
def tables(cases):
    sources=list(QUOTA)
    main=[x for x in cases if x['s'] in sources[:3]]
    output('逐特征证据',['请求编号','语料','原文','特征来自','提取的表达特征','原文证据','判断','父类','细粒度因子','说明','模型原始返回'],([x['id'],x['s'],x['text'],a['source'],a['label'],a['e'],a['type'],a['g'],factors[a['n']]['label'] if a['n'] else '',a['reason'],a['v']] for x in cases for a in x['entries']))
    def show(a):return fname(a['n']) if a['n'] else (a['g']+' → ' if a['g'] else '')+a['label']
    output('请求匹配明细',['请求编号','语料','原文','独立提取匹配结果','加入历史匹配后的判定',fine,coarse,none,un,'历史复核补充'],([x['id'],x['s'],x['text'],x['status'],supplemented(x)]+['；'.join(show(a) for a in x['orig'] if a['type']==t) for t in [fine,coarse,none,un]]+['；'.join(sorted({show(a) for a in x['entries'] if a['type']==fine}-{show(a) for a in x['orig'] if a['type']==fine}))] for x in cases))
    output('特征覆盖',['语料','请求数','可判断特征数',fine,coarse,none,un,'父类匹配率','细粒度匹配率'],[[s]+overview(xs) for s,xs in [('全部来源',cases),('中文三来源',main)]+[(s,[x for x in cases if x['s']==s]) for s in sources]])
    for t in [coarse,none]:
        output(t,['请求编号','语料','父类','待核特征','原文证据','原文'],([x['id'],x['s'],a['g'],a['label'],a['e'],x['text']] for x in cases for a in x['orig'] if a['type']==t))
    freqs=[]
    for use_old in (False,True):
        count=defaultdict(Counter)
        for g in parentnames:count['父类',g]
        for n in factors:count['细粒度因子',fname(n)]
        for x in cases:
            items=x['entries'] if use_old else x['orig']
            for dim,tags in [('父类',{a['g'] for a in items if a['g']}),('细粒度因子',{fname(a['n']) for a in items if a['n']})]:
                for tag in tags:count[dim,tag][x['s']]+=1
                for a,b in combinations(sorted(tags),2):count[dim+'组合',a+' × '+b][x['s']]+=1
        for (dim,tag),c in count.items():
            total=sum(c[s] for s in sources[:3])
            freqs.append(['加入历史复核' if use_old else '仅独立提取',dim,tag,total,ratio(total,len(main)),sum(c.values()),ratio(sum(c.values()),len(cases))]+[c[s] for s in sources])
    freqs.sort(key=lambda r:(r[0],r[1],-r[3],r[2]))
    output('父类与细粒度因子组合分布',['口径','层级','名称','三来源命中','三来源占比','全部命中','全部占比']+sources,freqs)
    return freqs
if __name__=='__main__':
    from intent_third_retry import apply_retry
    cases,faults=collect()
    assert len(cases)==3000 and not faults,faults
    apply_retry(cases)
    tables(cases)
