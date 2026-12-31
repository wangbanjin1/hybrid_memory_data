"""Build the first reviewed, single-intent assurance cohort from frozen routing records."""
from collections import Counter
from datetime import datetime, timedelta
import json
from scripts.routing_context import ROOT, read, digest
from scripts.routing_direction import bind
from scripts.routing_increment import validate_tokens
from scripts.routing_physics import engine, check, DOMAIN

BATCH='batch_20261231_155331'
OUT=ROOT/'data/intent_understanding'/BATCH
SOURCE=ROOT/'data/intent_training/batch_20261231_083744/network.json'
CONTEXTS=['batch_20261231_153250','batch_20261231_154653']
# Reviewed request IDs. Retain one input per utterance, including both forms and speech.
IDS=[9,10,11,238,458,548,1378,1428,1981,2124,2151]+[1,1634,1827,782,835,1075,1591,2,1766,1693,185,676,92,388,819,1028,167,1236,1547,316,6,1299,875,631,1476,1084,773,2027,1745,432,1921,692,101,2139,1701,1973,1626,362,2036]
RULES=engine()


def stamp(dt):
    return dt.isoformat(timespec='minutes')


def schedule(slots, now):
    raw=slots['日期']
    offset={'+1天':1,'+2天':2,'星期五':(4-now.weekday())%7,'下周一':7-now.weekday()}[raw]
    day=now.replace(hour=0,minute=0,second=0,microsecond=0)+timedelta(days=offset)
    def clock(key):
        if key in slots:
            h,m=map(int,slots[key].split(':'))
            return day.replace(hour=h,minute=m)
    start,end=clock('开始时间'),clock('结束时间')
    minutes=int(str(slots['持续时长']).removesuffix('分钟')) if '持续时长' in slots else None
    if start and end:
        delta=int((end-start).total_seconds()/60)
        if delta<=0 or minutes not in (None,delta):
            raise ValueError('起止时间与时长冲突')
        minutes=delta
    elif end and minutes:
        start=end-timedelta(minutes=minutes)
    elif start and minutes:
        end=start+timedelta(minutes=minutes)
    if not start or start<=now or (end and end<=start):
        raise ValueError('未支持的时间组合')
    result={'开始时间':stamp(start)}
    if end:
        result.update(结束时间=stamp(end),持续时长=minutes)
    return result


def previous_state(prior):
    return dict(业务=prior['business'],应用=prior['application'],传输方向=prior['direction'],
                开始时间=stamp(datetime.fromisoformat(prior['start_time'])),
                结束时间=stamp(datetime.fromisoformat(prior['end_time'])),
                持续时长=prior['duration_minutes'],时延=[dict(operator='<=',value=prior['latency_ms'],unit='ms')])


def project(row,ctx):
    intent=row['intents'][0]
    route=ctx['target']['routing']
    inp=ctx['input']
    if (intent['domain']!=DOMAIN or row['intent_count']!=1 or route['scene']!='体验保障'
        or row['id']!=ctx['group_id'] or row['text']!=inp['text'] or row['slots']!=ctx['target']['slots']):
        raise ValueError('来源或场景不一致')
    validate_tokens(row)
    bind(RULES,row,validate=True)
    now=datetime.fromisoformat(inp['as_of'])
    slots=row['slots']
    values={s['type']:s['canonical'] for s in slots if s['id'] in intent['effective_slots']}
    before={}
    operations={}
    params=[]
    direction=intent['direction']
    if row['scope']=='RESUME':
        valid=[t for t in inp['history_candidates'] if t['business']==intent['scene'] and t['status']=='生效中'
               and datetime.fromisoformat(t['start_time'])<=now<datetime.fromisoformat(t['end_time'])]
        if len(valid)!=1 or valid[0]['task_id']!=route['task']:
            raise ValueError('关联任务不唯一')
        before=previous_state(valid[0])
        after=before.copy()
        delta=row['understanding'][0]['state_change'][0]
        action=delta['operation']
        if action in ('INCREASE','DECREASE'):
            diff=int(str(values['持续时长']).removesuffix('分钟'))*(1 if action=='INCREASE' else -1)
            after['持续时长']+=diff
            end=datetime.fromisoformat(before['结束时间'])+timedelta(minutes=diff)
            if end<=now:
                raise ValueError('变更后已到期')
            after['结束时间']=stamp(end)
            operations.update(持续时长='延长' if diff>0 else '缩短',结束时间='重算')
        elif action=='DELETE' and delta['field']=='时延':
            del after['时延']
            operations['时延']='解除限制'
        elif action=='REPLACE' and delta['field']=='传输方向':
            after['传输方向']=values['传输方向']
            operations['传输方向']='替换'
        else:
            raise ValueError(delta)
        expected=dict(row['understanding'][0]['expected_state'])
        expected['持续时长']=expected.pop('持续时间')
        if '时延' in expected:
            expected['时延']=[dict(operator='<=',value=expected['时延'],unit='ms')]
        if expected!={k:v for k,v in after.items() if k not in ('开始时间','结束时间')}:
            raise ValueError('状态与原变更记录冲突')
        params=[('时延','<=',valid[0]['latency_ms'],'ms')]
        kind=operations.get('持续时长') or operations.get('时延') or '修改方向'
    else:
        if route['task'] or route['decision']!='确认场景':
            raise ValueError('新建请求误关联历史')
        after=dict(业务=intent['scene'],应用=values['应用'])
        after.update(schedule(values,now))
        for key in ('开始时间','结束时间','持续时长'):
            if key in after and key not in values:
                operations[key]='推算'
        if direction['user_direction']=='未指定':
            after['传输方向']={'上行优先':'上行','下行优先':'下行','双向均衡':'双向'}[direction['effective_policy']]
            operations['传输方向']='业务默认'
        else:
            after['传输方向']=direction['user_direction']
        for s in slots:
            if s['group']=='体验参数':
                params.append((s['type'],s['operator'],s['canonical'],s['unit']))
                if s['id'] in intent['effective_slots']:
                    after.setdefault(s['type'],[]).append(dict(operator=s['operator'],value=s['canonical'],unit=s['unit']))
        kind='新建'
    check(RULES,after['业务'],after['应用'],params)
    missing=[] if '结束时间' in after else [['结束时间','持续时长']]
    changes=[dict(field=k,operation=operations.get(k,'继承' if k in before else '提取'),
                  before=before.get(k),after=after.get(k)) for k in dict.fromkeys([*before,*after])]
    return dict(id=f"understand-{row['id'].split('-')[-1]}",group_id=row['id'],context_id=ctx['id'],
                input=dict(**inp,scene=route['scene'],linked_task=route['task'],previous_state=before),
                target=dict(action=kind,slots=slots,entities=row['entities'],excluded_slots=intent['excluded_slots'],
                            slot_relations=row['slot_relations'],direction_evidence=direction['evidence'],
                            changes=changes,state=after,missing_any_of=missing,
                            decision='需澄清' if missing else '信息完整'))


def build():
    source={r['id']:r for r in read(SOURCE)['samples']}
    contexts=[]
    hashes={}
    for batch in CONTEXTS:
        folder=ROOT/'data/routing_context'/batch
        path=folder/'samples.jsonl'
        meta=read(folder/'manifest.json')
        hashes[batch]=digest(path)
        if hashes[batch]!=meta['samples_hash'] or digest(SOURCE)!=meta['source_hash']:
            raise ValueError('路由来源已变化')
        contexts.extend(json.loads(s) for s in path.read_text('utf8').splitlines())
    samples=[]
    for idx,n in enumerate(IDS):
        row=source[f'v3-routing-{n:03}']
        options=[c for c in contexts if c['group_id']==row['id'] and c['target']['routing']['scene']=='体验保障']
        samples.append(project(row,options[(idx*3+1)%len(options)]))
    if len(samples)!=50 or len({r['input']['text'] for r in samples})!=50:
        raise ValueError('样本数量或去重错误')
    summary=dict(actions=Counter(r['target']['action'] for r in samples),
                 business=Counter(r['target']['state']['业务'] for r in samples),
                 decisions=Counter(r['target']['decision'] for r in samples))
    OUT.mkdir(parents=True,exist_ok=True)
    data=OUT/'samples.jsonl'
    data.write_bytes(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in samples).encode())
    manifest=dict(batch=BATCH,source_hash=digest(SOURCE),contexts=hashes,samples_hash=digest(data),**summary)
    (OUT/'manifest.json').write_bytes(json.dumps(manifest,ensure_ascii=False,indent=2).encode())
    print(summary)


if __name__=='__main__':
    build()
