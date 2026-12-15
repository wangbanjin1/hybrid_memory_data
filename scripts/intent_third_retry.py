from intent_third_results import *
import time
full='\n'.join(g+'：'+'；'.join(f['label'] for f in factors.values() if f['group']==g) for g in parents.values())
retry_prompt="""复核每条未对齐的表达特征。输入是[特征短名,原文摘录,用户完整发言]，只做文本分析。请在字典里查找精确匹配。返回JSON对象，逐项以输入编号为键，值只允许下列内容之一：精确匹配返回字典原样完整子类名称；只有父类匹配返回冒号左边父类全名；明确超出父类范围返回“无匹配”；缺乏证据、需要对照或不确定时返回“待核”。严禁将业务内容当成表达方式，不要复述候选短语。\n"""+full
def eligible(cases):
    return [(x,a) for x in cases for a in x['orig'] if a['reason']=='字典外返回值']
def chunks_retry(cs):
    items=eligible(cs)
    for i in range(0,len(items),25):
        part=items[i:i+25]
        inp={str(k):[a['label'],a['e'],x['text']] for k,(x,a) in enumerate(part,1)}
        yield i,part,inp
def rerun(job):
    i,part,inp=job
    call('review',i,[dict(id=x['id'],turns=[x['text']]) for x,a in part],models['open'],retry_prompt,inp)
def apply_retry(cs):
    mapped=0
    for j,part,inp in chunks_retry(cs):
        path=out/f'review_{j:04d}.json'
        if not path.exists():continue
        b=json.loads(path.read_bytes())
        assert b['ids']==[x['id'] for x,a in part]
        for i,(x,a) in enumerate(part,1):
            v=b['data'].get(str(i),'')
            typ,g,n,why=judge(x,[a['label'],a['e'],new],v)
            a.update(type=typ,g=g,n=n,reason=why,v=a['v']+' → 复核：'+str(v))
            if typ in [fine,coarse,none]:mapped+=1
    for x in cs:x['status']=status(x['orig'])
    return mapped
if __name__=='__main__':
    for _ in range(200):
        cs,bad=collect(True)
        assert not bad,bad
        prefix=[]
        for i,x in enumerate(cs):
            if x['id']!=ordered[i]['id']:break
            prefix.append(x)
        jobs=[j for j in chunks_retry(prefix) if (len(j[1])==25 or len(prefix)==3000) and not (out/f'review_{j[0]:04d}.json').exists()]
        with ThreadPoolExecutor(2) as pool:list(pool.map(rerun,jobs))
        if len(prefix)==3000:break
        time.sleep(6)
