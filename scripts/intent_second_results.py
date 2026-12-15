"""Aggregate observed label hits. Distinguish unassessable factors from missing matches."""
from intent_second_review import *
from intent_second_map import themes,mapjobs
from collections import defaultdict
from itertools import combinations
from html import escape
import itertools
dest=base/'结果'
dest.mkdir(exist_ok=True)
def readjobs(partial=False):
    data=defaultdict(dict)
    receipts=[]
    tasks=list(batches())+list(mapjobs())+[('review',p,n.replace('closed','review')) for m,p,n in batches() if m=='closed']
    for m,part,name in tasks:
        path=base/(name+'.json')
        if partial and not path.exists():continue
        obj=json.loads(path.read_bytes())
        assert obj['ids']==[r['id'] for r in part] and obj['status']==200
        if set(obj['data'])!={str(i+1) for i in range(len(part))}:print('bad keys',name)
        data[m].update(extract(part,obj))
        u=obj['usage']
        receipts.append([name,obj['model'],obj['date'],obj['id'],obj['request_id'],u['prompt_tokens_details']['cached_tokens'],u['prompt_tokens'],u['completion_tokens'],u['total_tokens']])
        if m=='closed':data['evidence'].update(inputs(part,obj))
    if not partial:assert all(set(data[m])==set(keyed) for m in ('closed','open','review','mapping'))
    return data,receipts
def display(n):
    r=factors[n]
    return r['group']+' → '+r['label'].split('如请问')[0].replace('，输入含｜','')+('（待审）' if r['id'].startswith('X') else '')
def classify(data):
    cases=[]
    for k,r in keyed.items():
        if not all(k in data[m] for m in ('closed','review','open','mapping')):continue
        text='｜'.join(r['turns'])
        raw=data['closed'][k]
        rev=data['review'][k]
        if not isinstance(raw,dict) or not isinstance(rev,list):raise ValueError(k)
        ev=data['evidence'][k]
        kept={n:v for n,v in ev.items() if n in {str(x) for x in rev}}
        if '待核' in raw:kept={}
        if '58' in kept:
            phrase=kept['58']
            if re.search(r'推荐|找一|帮我找|查询|查一下|查下|查一查|帮我查|有没有|能否办理|如何办理|怎么办理|\b(find|recommend|show|suggest|tell me|look up)\b',phrase,re.I) and not re.search(r'帮我(?:办理|开通|取消|改)|给我(?:办理|开通|取消|改)|预订|下单|\b(book|cancel|delete|add)\b',phrase,re.I):
                del kept['58']
        if '58' in kept and '133' in kept:
            del kept['58'],kept['133']
        if '50' in kept and ('48' in kept or '49' in kept):del kept['50']
        if '130' in kept:kept['130']=text
        op=data['open'][k]
        if not isinstance(op,list) or len(op)!=2 or not all(isinstance(e,str) for e in op):raise ValueError((k,op))
        label,quote=op
        ix=str(data['mapping'][k])
        ok=bool(quote.strip() and quote in text and label not in ['未知','无法判断'])
        if not ok or ix=='-1':status='证据不足或无法判断';match=''
        elif ix in factors:status='已有字典匹配建议';match=display(ix)
        elif ix in themes:status='候选细分';match=themes[ix]
        else:status='未归类，待核';match=''
        groups=list(dict.fromkeys(factors[n]['group'] for n in kept))
        cases.append(dict(k=k,s=r['source'],text=text,kept=kept,parents=groups,op=label,quote=quote,ok=ok,status=status,match=match,ix=ix,raw=raw,ev=ev))
    return cases
def csvout(name,header,lines):
    with (dest/(name+'.csv')).open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.writer(f);w.writerow(header)
        for line in lines:w.writerow([("'"+x if isinstance(x,str) and x.lstrip().startswith(('=','+','-','@')) else x) for x in line])
def pct(n,d):return f'{100*n/d:.2f}%' if d else '—'
def summarize(cases):
    counts=defaultdict(Counter)
    dims=['父类','细粒度因子','父类组合','细粒度因子组合']
    for n,r in factors.items():
        counts[(dims[0],r['group'])]
        counts[(dims[1],display(n))]
    for x in cases:
        for i,vs in enumerate([x['parents'],[display(n) for n in x['kept']]]):
            for a in set(vs):counts[(dims[i],a)][x['s']]+=1
            for a,b in combinations(sorted(set(vs)),2):counts[(dims[i+2],a+' × '+b)][x['s']]+=1
    ns=Counter(x['s'] for x in cases)
    def combine(c):return sum(c[s] for s in list(QUOTA)[:3])
    tables={}
    for t in dims:
        vals=[]
        for (dim,item),c in counts.items():
            if t!=dim:continue
            vals.append([item,sum(c.values()),pct(sum(c.values()),len(cases)),combine(c),pct(combine(c),combine(ns))]+[y for s in QUOTA for y in (c[s],pct(c[s],ns[s]))])
        tables[t]=sorted(vals,key=lambda r:(-r[3],-r[1],r[0]))
    return tables
def write_csv(cases,tables,receipts):
    csvout('接口回执',['批次','模型','时间','响应编号','请求编号','缓存命中（含在输入中）','输入','输出','合计'],receipts)
    csvout('逐条蒸馏结果',['样本','来源','用户表达','父类','父类 → 细粒度因子及证据','闭集状态','开集表达方式','开集摘录','摘录定位','归类状态','建议归类'],(
      [x['k'],x['s'],x['text'],'；'.join(x['parents']),'；'.join(display(n)+'「'+e+'」' for n,e in x['kept'].items()),'已保留' if x['kept'] else x['raw'].get('待核','无通过复核的标签'),x['op'],x['quote'],'是' if x['ok'] else '否',x['status'],x['match']] for x in cases))
    csvout('闭集未采用标注',['样本','原始预测','摘录','原因'],([x['k'],display(n) if n in factors else n,e,'原文或判断依据未通过检查' if n not in x['ev'] else '复核未保留、查询被误作办理或标签冲突'] for x in cases for n,e in x['raw'].items() if n not in x['kept']))
    for dim,table in tables.items():
        csvout(dim,['名称','全量命中','全量占比','三来源命中','三来源占比']+[s+e for s in QUOTA for e in ('命中','占比')],table)
    csvout('开集归类建议',['状态','建议归类','样本数','样本编号'],([a,b,n,'、'.join(x['k'] for x in cases if x['status']==a and x['match']==b)] for (a,b),n in Counter((x['status'],x['match']) for x in cases).most_common()))
if __name__=='__main__':
    data,receipts=readjobs()
    cases=classify(data)
    write_csv(cases,summarize(cases),receipts)
    print(len(cases),len(receipts),sum(x[-1] for x in receipts))
