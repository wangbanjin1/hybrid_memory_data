"""Aggregate locally. No model calls or utterance exports."""
from intent_trial import rows,jobs,OUT,STEPS,QUOTA,ROOT
import json,re
from collections import Counter

# Reviewed from text before reading these predictions. Score Q/A/P/U only.
REF30=['QP P U Q U QP QP QP QP QP','Q Q Q Q - A QP U A Q','Q Q - Q A Q Q Q Q -']
target={f'{s}-{i:04d}':v for s,seq in zip(QUOTA,REF30) for i,v in enumerate(seq.split(),101)}
RULES={'礼貌词':r'你好|您好|麻烦|谢谢|请问|请帮|能帮|劳驾|不好意思','疑问词':r'吗|么[？?]?$|咋|多少|怎么|怎样|如何|为何|为什么|为啥|什么|是否|能否|有没有|是不是|能不能|可不可以|几[点天时个张月]|多久|哪[里个儿天]','查一下类':r'查一下|查一查|查下|查询|查一哈','异常词':r'不了|不行|不能|失败|没收到|未收到|没到账|不到账|打不开|连不上|不见了|无法','催促词':r'尽快|赶紧|快点|抓紧|加急|马上给我|快一点'}
def signals(t):
    return {k for k,p in RULES.items() if re.search(p,t)}
def report(limit):
    data={'closed':{},'open':{}}
    for mode,part,path in jobs(limit):
        if not path.exists():raise ValueError(path)
        result=json.loads(path.read_bytes())['values']
        if set(result)!={r['id'] for r in part}:raise ValueError(path)
        data[mode].update(result)
    d,o=data.values()
    source={r['id']:r for r in rows}
    exact={k for k,(label,e) in o.items() if e.strip() and any(e in t for t in source[k]['turns'])}
    print('n',len(d),len(o),len(exact))
    print('audit',[(k,v,d.get(k)) for k,v in target.items() if set(v.replace('-',''))!=set(d.get(k,'')).intersection('QAPU')])
    metrics={}
    for c in 'QAPU':
        a={k for k,v in target.items() if c in v}
        b={k for k in target if c in d.get(k,'')}
        metrics[c]=[len(a&b),len(b-a),len(a-b)]
    print(metrics)
    stats={}
    for s in QUOTA:
        keys=[k for k in d if source[k]['source']==s and d[k]!='U']
        msg=[t for k in keys for t in source[k]['turns']]
        cnt=Counter()
        for k in keys:
            ts=source[k]['turns']
            flags=set.union(*(signals(t) for t in ts))
            if len(ts)>1:flags.add('多条')
            for f in flags:cnt[f]+=1
            for a in sorted(flags):
                for b in sorted(flags):
                    if a<b:cnt[a+'×'+b]+=1
            cnt.update(set(d[k]))
        stats[s]=dict(n=len(keys),messages=len(msg),counts=cnt,utterance=Counter(f for t in msg for f in signals(t)),open_verified=sum(source[k]['source']==s for k in exact))
        print(s,len(keys),len(msg),stats[s]['open_verified'])
    proxy=list(QUOTA)[:3]
    for f in ['礼貌词','疑问词','异常词','催促词','多条','疑问词×礼貌词','查一下类×礼貌词','异常词×疑问词','催促词×礼貌词','催促词×疑问词','Q','A','B','C']:
        x=[stats[s]['counts'][f] for s in proxy]
        y=[v/stats[s]['n'] for s,v in zip(proxy,x)]
        print(f,x,round(sum(x)*100/sum(stats[s]['n'] for s in proxy),2),round(100*sum(y)/3,2),[round(v*100,1) for v in y])
    if len(d)==limit and len(o)==min(limit,500):
        (OUT/f'stats_{limit}.json').write_text(json.dumps(dict(stats=stats,TP_FP_FN=metrics),ensure_ascii=False,indent=2),encoding='utf8')
if __name__=='__main__':report(3000)
