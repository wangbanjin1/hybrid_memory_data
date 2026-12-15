from intent_trial import OUT,jobs,rows,json,hashlib,PROMPTS,QUOTA
from collections import Counter
from itertools import combinations
import csv,re
cache=OUT/'cache'/'llm_cache'
def audit(mode,part,path):
    saved=json.loads(path.read_bytes())
    m=saved['model']
    user=json.dumps({str(i):r['turns'] for i,r in enumerate(part,1)},ensure_ascii=False)
    assert saved['uid']==hashlib.sha256((m+PROMPTS[mode]+user).encode()).hexdigest()
    body=dict(model=m,messages=[dict(role='system',content=PROMPTS[mode]),dict(role='user',content=user)],temperature=0.0,max_tokens=2200,response_format={'type':'json_object'},enable_thinking=False)
    h=hashlib.sha256(json.dumps(body,sort_keys=True,ensure_ascii=False).encode()).hexdigest()[:24]
    raw=json.loads((cache/f'chat_{h}.json').read_bytes())
    bad=[]
    for i,r in enumerate(part,1):
        v=raw.get(str(i))
        ok=isinstance(v,str) and re.fullmatch(r'U|N|[QABCPDE]+',v) if mode=='closed' else isinstance(v,list) and len(v)==2 and all(isinstance(x,str) for x in v)
        if not ok:bad.append(r)
        else:assert v==saved['values'][r['id']]
    checks.append([mode,path.name,m,h,len(part),len(bad)])
    step=5 if len(part)>5 else 1
    for j in range(0,len(bad),step):
        sub=path.with_name('fix'+path.stem+'_'+str(j)+'.json')
        for k,v in audit(mode,bad[j:j+step],sub).items():assert saved['values'][k]==v
    return saved['values']
checks=[]
d,o={},{}
for mode,part,path in jobs(3000):
    (d if mode=='closed' else o).update(audit(mode,part,path))
print(len(d),len(o),Counter(x[0] for x in checks),sum(x[-1] for x in checks))
with (OUT/'batch_audit.csv').open('w',encoding='utf-8-sig',newline='') as f:
    w=csv.writer(f);w.writerow(['模式','批次文件','模型','请求缓存哈希','条数','需重试条数']);w.writerows(checks)
labels=dict(Q='咨询查询',A='要求办理',B='先讲背景',C='描述异常',P='礼貌表达',D='明确催促',E='指代或对象缺失',N='未匹配',U='待判断')
def explain(v):return '、'.join(t for k,t in labels.items() if k in v)
with (OUT/'逐条结果.csv').open('w',encoding='utf-8-sig',newline='') as f:
    w=csv.writer(f);w.writerow(['编号','来源','累计批次','用户表达','闭集模型标签','开集自由标签','模型摘录','摘录逐字匹配'])
    for r in rows:
        k=r['id'];a,e=o.get(k,('',''))
        w.writerow([("'"+s if isinstance(s,str) and s.lstrip().startswith(('=','-','+','@')) else s) for s in [k,r['source'],r['stage'],'｜'.join(r['turns']),explain(d[k]),a,e,('是' if e and any(e in t for t in r['turns']) else '否') if k in o else '']])
for s in [*QUOTA,'三源','全量']:
    vs=[v for k,v in d.items() if (s=='全量' or k.startswith(tuple(list(QUOTA)[:3]) if s=='三源' else s)) and v!='U']
    c=Counter(t for v in vs for t in set(v))
    pairs=Counter(''.join(p) for v in vs for p in combinations(sorted(set(v)),2))
    print(s,len(vs),[c[t] for t in labels],pairs.most_common(5),pairs['DP'],pairs['DQ'])
print(len(set(v[0] for v in o.values())),Counter(v[0] for v in o.values()).most_common(10))
sources=[*QUOTA,'三来源合并','全量']
with (OUT/'模型因子与组合.csv').open('w',encoding='utf-8-sig',newline='') as f:
    w=csv.writer(f)
    w.writerow(['模型预测']+[s+x for s in sources for x in ('命中','占比')])
    groups=[[set(v) for k,v in d.items() if v!='U' and (s=='全量' or k.startswith(tuple(list(QUOTA)[:3]) if s=='三来源合并' else s))] for s in sources]
    assert list(map(len,groups))==[584,892,581,300,300,150,143,2057,2950]
    for size in (1,2):
        for combo in sorted(combinations('QABCPDE',size),key=lambda c:-sum(set(c)<=v for v in groups[-2])):
            line=[' × '.join(labels[t] for t in combo)]
            for g in groups:
                n=sum(set(combo)<=v for v in g)
                line.extend([n,f'{n/len(g):.2%}'])
            w.writerow(line)
with (OUT/'开集标签.csv').open('w',encoding='utf-8-sig',newline='') as f:
    w=csv.writer(f)
    w.writerow(['模型原始标签（未合并同义词）','条数','样本编号'])
    for a,n in Counter(v[0] for v in o.values()).most_common():
        w.writerow([a,n,'、'.join(k for k,v in o.items() if v[0]==a)])
