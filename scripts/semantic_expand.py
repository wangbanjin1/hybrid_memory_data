"""Bailian authoring and cross-model inspection of independent semantic examples."""
import json
from concurrent.futures import ThreadPoolExecutor
from scripts.intent_v3 import CFG, TREE, DashScopeClient, ROOT, save, load
from scripts.semantic_ablation import OUT, read
from src.pipeline.semantic_library import SemanticSample

WORK=ROOT/'.cache/semantic-library/bailian_01'
STYLES=['使用礼貌用语','委婉请求对方做事','明确催促','背景引出需求','受损后要求补救','碎片短语指令']


def plans():
    if not (OUT/'dedup.json').exists():
        raise ValueError('先生成去重快照')
    for i,item in enumerate(read(OUT/'plans.json')):
        style=STYLES[(i%12*5+i//12)%6]
        path,=[p for p in TREE if p.startswith('意图表达 / ') and p.endswith(' / '+style)]
        yield dict(item,style=path,id=f'BL-{i+1:03}')


def project(plan,text):
    def ev(t):
        start=text.index(t)
        return dict(text=t,start=start,end=start+len(t))
    slots=[dict(id=str(i),key=k,operator=op,value=v,unit=u,evidence=ev(w))
           for i,(k,w,op,v,u) in enumerate(plan['slots'],1)]
    return SemanticSample(sample_id=plan['id'],group_id=plan['id'],text=text,
        source='百炼 '+CFG['generator_model'],slots=slots,
        intents=[dict(id='1',domain=plan['domain'],action=plan['action'],goal=plan['goal'],
                      evidence=ev(text),slot_ids=[s['id'] for s in slots])]).model_dump()


def worker(plan):
    f=WORK/(plan['id']+'.json')
    if f.exists() and load(f)['plan']==plan and load(f)['text'] and load(f)['review']:
        return load(f)
    client=DashScopeClient(dict(CFG,max_retries=2),WORK)
    result=client.call_json_sync(model=CFG['generator_model'],
        system='按计划写一句自然的中文电信用户原话，遵守表达风格。只表达一个诉求，不添加其他需求、参数或具体数值。slots每项第二个元素必须逐字出现，其他标签不要照抄。域外只表达非保障诉求。请用真实日常口语，限55字，返回JSON {"text":"原话"}。',
        user=json.dumps(plan,ensure_ascii=False),max_tokens=300,bypass_cache=True)
    text=result.get('text','').strip()
    try:
        row=project(plan,text)
    except ValueError:
        row=None
    if row and 4<=len(text)<=55:
        verdict=client.call_json_sync(model=CFG['judge_model'],system='独立审核单条中文语义检索样例，检查原文是否自然且符合计划中的目标、场景、表达风格和参数，是否有文字歧义或额外诉求。域外包括非保障的电信服务；网络侧算力和推理由算网助端负责，低功耗与关键通知保留属于端网节能。返回JSON {"pass":true或false,"reason":"简短理由"}。',
          user=json.dumps(dict(plan=plan,text=text),ensure_ascii=False),temperature=0,max_tokens=400,bypass_cache=True)
    else:
        verdict=dict(reason='证据缺失或长度异常')
    record=dict(plan=plan,text=text,sample=row,review=verdict,usage=client.usage)
    save(f,record)
    return record


def main():
    WORK.mkdir(parents=True,exist_ok=True)
    with ThreadPoolExecutor(5) as pool:
        records=list(pool.map(worker,plans()))
    output=[]
    for r in records:
        models=r['usage']['calls_by_model']
        if not models.get(CFG['generator_model']) or (r['review'].get('pass') is True and not models.get(CFG['judge_model'])):
            raise ValueError('模型调用凭证缺失')
        output.append(dict(r,generator=CFG['generator_model'],judge=CFG['judge_model'],usage=dict(calls_by_model=models)))
        if r['review'].get('pass') is not True:
            print(r['plan']['id'],r['text'],str(r['review'])[:100])
    save(OUT/'candidates.json',output)


if __name__=='__main__':
    main()
