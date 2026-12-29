"""Three-domain slot training pilot. No evaluation records are sent to the model."""
import json
import re
from collections import Counter
from itertools import combinations
from random import Random

from scripts.intent_domains import DOMAINS, TASKS
from scripts.intent_elements import evidence, RULES
from scripts.intent_training import (
    ROOT, WORK, OUT, TAG, CLOCKS, BusinessRuleEngine, load_config, load, rows,
    render, annotate, isolate, distance,
)

SPEC = load(ROOT / '素材库/体验参数/意图训练槽位.json')
TIME = SPEC['时间']
PARAMS = SPEC['体验参数']
BUSINESSES = SPEC['业务参数']
STYLES = ['直接请求', '委婉请求', '口语表达', '只问不办']
ACTIVE = DOMAINS[:3]


def schedule():
    # 12 per structure. All three pairs and the triple have their own quotas.
    for n in (1, 2):
        for d in range(3):
            for j in range(4):
                yield (d,)*n, j
    for i, ds in enumerate([*combinations(range(3),2), (0,1,2)]):
        for j in range(3):
            yield ds, (i+j)%4


def choose_tasks():
    rng = Random(215)
    hits = Counter()
    recent = []
    for ds, style in schedule():
        selected = []
        for d in ds:
            candidates = [x for x in TASKS[d] if x not in selected]
            rng.shuffle(candidates)
            def score(candidate):
                scene = candidate[0]
                fs = {scene, *BUSINESSES[scene], *(name for name,_ in selected)}
                return (-hits[scene], min((distance(fs,s) for s in recent),default=1))
            task = max(candidates,key=score)
            hits[task[0]] += 1
            selected.append(task)
        recent.append({t[0] for t in selected} | {k for t in selected for k in BUSINESSES[t[0]]})
        yield ds,style,selected


def tag(kind, owners, text):
    return f'[{kind}{owners}:{text}]'


def slot_plans():
    used = Counter()
    for idx,(ds,j,tasks) in enumerate(choose_tasks()):
        n = len(ds)
        all_ids = ''.join(str(i+1) for i in range(n))
        shared_start = n>1 and j in (0,2)
        period = '周期' if idx%5==4 else '日期'
        date = TIME[period][idx%len(TIME[period])]
        prefix = tag(period,all_ids,date)
        night = any(scene=='信令节能' for scene,_ in tasks)
        if shared_start:
            prefix += tag('开始时间',all_ids,TIME['开始时间'][3 if night else idx%4])
            prefix += ('这两件事' if n==2 else '这三件事')+'都同时开始，'
        elif n>1:
            prefix += ('有两件事，' if n==2 else '有三件事，')
        parts,bindings,seen = [],[],set()
        for i,((scene,phrase),d) in enumerate(zip(tasks,ds,strict=True),1):
            bindings.append(dict(domain=DOMAINS[d],scene=scene))
            piece = phrase.replace(':',str(i)+':')
            start = 3 if scene=='信令节能' else ((idx+i-1)%4 if n==1 else i-1)
            if not shared_start:
                when = tag('开始时间',i,TIME['开始时间'][start])
                if scene in SPEC['允许完成期限'] and not any('完成期限' in part for part in parts):
                    deadline = TIME['完成期限'][int(start==3)]
                    piece += '，'+tag('完成期限',i,deadline)+'完成'
                elif scene in SPEC['允许持续时长'] and ((idx+i)%2==0 or (n==3 and i==2)):
                    piece += '，持续'+tag('持续时长',i,TIME['持续时长'][(idx+i)%3])
                elif scene in SPEC['允许持续时长']:
                    when += '到'+tag('结束时间',i,TIME['结束时间'][start])
                if scene=='云电脑':
                    reason,request=piece.split('，',1)
                    piece=reason+'，'+when+request
                else:
                    piece = when+piece
            choices = BUSINESSES[scene]
            typ = min(choices,key=lambda k:(used[scene,k],used[k]))
            vals = PARAMS[typ]
            val = next((v for v in vals if v not in seen and not used[typ,v]),None)
            if val is None:
                val = min((v for v in vals if v not in seen),key=lambda v:used[typ,v])
            seen.add(val)
            used[typ,val]+=1
            used[typ]+=1
            used[scene,typ]+=1
            parts.append(piece+'，'+choices[typ].format(tag(typ,i,val)))
        intros = [
            ['','需要你帮忙，','就按这个来，','我想预约一下，','请帮我处理，','把这些一起安排一下，'],
            ['方便帮我安排吗？','可以麻烦你吗？','帮我看看这样行不行，','劳驾，','能帮我办一下吗？','方便的话帮个忙，'],
            ['对了，','帮个忙哈，','我想好了，','那就这样吧，','麻烦啦，','这么弄吧，'],
            ['只问问，不用办，能否','先别开，我想了解能不能','暂时不要操作，我想问一下，','先不办理，下面的要求能满足吗？','只咨询一下，','不执行，只想确认，'],
        ]
        intro=intros[j][(idx//4)%6]
        joins=['；另外，','，还有，','；','。另一件事，','。还有个事，','；还需要']
        sentence=intro+prefix+parts[0]+''.join(joins[(idx+k)%len(joins)]+s for k,s in enumerate(parts[1:]))+('？' if j in (1,3) else '。')
        marked=TAG.sub(lambda m:'['+m[3]+']',sentence)
        yield (STYLES[j],['咨询' if j==3 else '新建']*n,
               ['独立并列','共享槽位'] if n>1 else [],sentence,{},marked),bindings


def generate():
    plans=list(slot_plans())
    render([p for p,_ in plans],filename='slot_final.json',
           bindings={str(i):b for i,(_,b) in enumerate(plans)})


def normalize(kind,value):
    if kind in ('开始时间','结束时间','完成期限'):
        return CLOCKS[value.removesuffix('前')] if value!='下午五点前' and value!='晚上九点前' else {'下午五点前':'17:00','晚上九点前':'21:00'}[value]
    if kind=='持续时长':
        return {'半小时':'30min','一小时':'60min','两小时':'120min'}[value]
    return (value.replace('不超过','≤').replace('至少','≥').replace('低于','<')
            .replace('小时','h').replace('毫秒','ms').replace('分钟','min').replace('帧每秒','fps'))


def validate_slots(intent, slots):
    scene=intent['scene']
    fields={s['type']:s for s in slots if intent['id'] in s['owners']}
    if scene not in BUSINESSES or intent['domain'] not in ACTIVE:
        raise ValueError('未启用的业务')
    if scene not in dict(TASKS[ACTIVE.index(intent['domain'])]):
        raise ValueError('业务与一级场景不匹配')
    if not (fields.keys() & PARAMS.keys()) or '开始时间' not in fields:
        raise ValueError('本批要求开始时间和体验参数')
    if len(fields.keys() & {'日期','周期'})!=1:
        raise ValueError('本批需要一个日期或周期')
    for kind,s in fields.items():
        if kind in PARAMS and (kind not in BUSINESSES[scene] or s['value'] not in PARAMS[kind]):
            raise ValueError('业务与参数不匹配')
        if kind in TIME and s['value'] not in TIME[kind]:
            raise ValueError('时间取值错误')
        if kind in {'完成期限','持续时长','结束时间'}:
            if scene not in SPEC['允许完成期限' if kind=='完成期限' else '允许持续时长']:
                raise ValueError('时间类型与业务不匹配')
        if kind in ('结束时间','完成期限') and s['normalized']<=fields['开始时间']['normalized']:
            raise ValueError('同日时间顺序错误')
    if scene=='信令节能' and fields['开始时间']['normalized']<'18:00':
        raise ValueError('夜间节能需使用晚间时间')
    intent['slot_groups']={g:[s['id'] for s in fields.values() if s['group']==g]
                           for g in ('业务与应用','时间','体验参数')}


def package(i,plan,bindings,marked,apps):
    r=annotate(plan,marked,apps,bindings)
    if plan[0]=='只问不办' and not re.search('问问|咨询|别开|不用办|不办理|不要操作|不执行|先不|不用操作|不实际|暂不|别操作',r['text']):
        raise ValueError('咨询边界丢失')
    expected=Counter((kind, tuple(map(int,owners)),value) for kind,owners,value in TAG.findall(plan[3]))
    actual=Counter((s['type'],tuple(s['owners']),s['value']) for s in r['slots'])
    if not expected or expected!=actual:
        raise ValueError('槽位或意图归属错误')
    for s in r['slots']:
        kind=s['type']
        s['group']='时间' if kind in TIME else '体验参数' if kind in PARAMS else '业务与应用'
        if kind in PARAMS or kind in TIME and kind!='日期':
            s['normalized']=normalize(kind,s['value'])
    for intent in r['intents']:
        intent['evidence']=evidence(intent,r['slots'],r['text'])
        validate_slots(intent,r['slots'])
    ds=list(dict.fromkeys(x['domain'] for x in r['intents']))
    structure='多场景多意图' if len(ds)>1 else '单场景多意图' if r['intent_count']>1 else '单场景单意图'
    return dict(id=f'slot-{i+1:03}',domains=ds,structure=structure,expression=plan[0],**r)


def build():
    cfg=load_config()
    apps=BusinessRuleEngine(cfg['business_rules']).apps
    raw=load(WORK/'slot_final.json')
    data=[]
    for i,(p,b) in enumerate(slot_plans()):
        try:
            data.append(package(i,p,b,raw[str(i)],apps))
        except ValueError as e:
            raise ValueError(f'第{i+1}条 {e}') from e
    refs=[str(r['首轮输入']) for f in sorted((ROOT/'runs').glob('batch_*/session_inputs.jsonl')) for r in rows(f)]
    if not refs:
        raise ValueError('缺少评测集隔离参照')
    check=isolate(data,refs)
    previous=rows(OUT/'train.jsonl')
    check['previous_max']=isolate(data,[r['text'] for r in previous])['max_similarity']['评测集']
    bundle=dict(split='train',model=cfg['llm']['generator_model'],tokenizer='业务词典最长匹配',
                isolation=check,samples=data,rules=RULES,scope=SPEC['用途'])
    OUT.mkdir(parents=True,exist_ok=True)
    for name,value in [('slots.json',json.dumps(bundle,ensure_ascii=False,indent=2)),
                       ('slots.jsonl',''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in data))]:
        tmp=OUT/(name+'.tmp')
        tmp.write_text(value,encoding='utf8')
        tmp.replace(OUT/name)
    print(check,Counter(r['structure'] for r in data))


if __name__=='__main__':
    generate()
    build()
