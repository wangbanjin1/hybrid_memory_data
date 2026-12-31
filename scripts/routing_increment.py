"""Plan, stage, then explicitly accept one 50-row incremental routing batch."""
import argparse
import hashlib
import json
from scripts.routing_snapshot import publish_snapshot
from collections import Counter

from scripts.semantic_training import (build, OUT, WORK, MATERIAL, ROOT, schedule, plans, package,
    cache_path, complete_cloud, rows, isolate, load_config, audit_batch, engine, check_row)
from scripts.routing_physics import combinations_of, SCENES
from scripts.routing_entities import ENTITIES
from scripts.routing_pool import POOL


def pairs(data):
    return {tuple(sorted(i['scene'] for i in r['intents'])) for r in data if len(r['intents'])>1}


def delta(history, batch):
    before, current = set(combinations_of(history)), set(combinations_of(batch))
    new = current - before
    return dict(previous=len(before),distinct=len(current),added=len(new),reused=len(current & before),
                cumulative=len(current | before),new_pairs=len(pairs(batch)-pairs(history)),
                added_by_scene=dict(sorted(Counter(scene for scene,_ in new).items())),
                assurance_added=sum(scene in SCENES for scene,_ in new))


def select(history):
    start = 1291 + len(history)//50
    options = []
    for seed in range(start,start+160):
        counts = Counter(MATERIAL[j][1] for ids,_,_ in schedule(seed,history) for j in ids)
        if len(counts)!=14 or min(counts[s] for s in SCENES)<3:
            continue
        candidate = list(plans(seed,history))
        draft = [package(len(history)+i,p,p[2],'test') for i,p in enumerate(candidate)]
        try:
            audit_batch(draft)
        except ValueError:
            continue
        diff = delta(history,draft)
        score = (diff['added'],diff['new_pairs'],diff['distinct'],-max(counts.values()),-seed)
        modes={(i['scene'],i['constraint_mode']) for r in history+draft for i in r['intents'] if 'constraint_mode' in i}
        if {s for s,m in modes if m=='区间'}!={'直播','文件传输'}:
            continue
        score=(len({s for s,m in modes if m=='无体验参数'}),len(modes),*score)
        options.append((score,seed,candidate,diff))
        if len(options)>=8:
            break
    if not options:
        raise ValueError('未找到满足分层、去重及业务约束的计划')
    _,seed,chosen,diff = max(options)
    print('候选批次',len(options),'种子',seed,'计划增量',diff,flush=True)
    return seed,chosen


def current(root=OUT):
    active = json.loads((root/'network.json').read_text('utf8'))
    h = active['samples']
    if not h or (active.get("version")!=3 and len(h)%50) or h!=rows(root/'network.jsonl'):
        raise ValueError('历史训练文件不一致')
    if active.get('version')==3:
        from scripts.intent_v3 import validate_v3
        if active['routing_schema']=='semantic-v3-pilot':
            # 冻结的旧版只核对发布快照，不能按已修正规范认定旧标签合格。
            original=json.loads((root/active['batch_id']/'network.json').read_text('utf8'))
            if active!=original:raise ValueError('试点快照被修改')
        else:
            validate_v3(h,active['plans'])
        return active
    if active.get('direction_schema'):
        from scripts.routing_direction import bind
        rules = engine()
        for row in h:
            bind(rules,row,validate=True)
    for start in range(0,len(h),50):
        audit_batch(h[start:start+50])
    return active


def validate_tokens(row):
    pos = 0
    slots = {s['id']:s for s in row['slots']}
    prior = None
    for t in row['tokens']:
        if t['start']!=pos or t['end']<=pos or row['text'][pos:t['end']]!=t['word']:
            raise ValueError('标签与原文位置不一致')
        pos=t['end']
        if t['slot_id'] is not None:
            slot=slots[t['slot_id']]
            if not t['owners'] or not set(t['owners'])<=set(slot['owners']):
                raise ValueError('标签归属不一致')
        if set(t['role_bio_by_intent'])!=set(map(str,t['owners'])):
            raise ValueError('角色归属不一致')
        for field in ('bio','role_bio','value_bio'):
            if t[field].startswith('I-') and (not prior or prior['slot_id']!=t['slot_id']
                                             or prior[field][2:]!=t[field][2:]):
                raise ValueError('非法 BIO 连续标签')
        prior=t
    if pos!=len(row['text']):
        raise ValueError('标签未覆盖完整原文')
    for s in slots.values():
        words = [t for t in row['tokens'] if t['slot_id']==s['id'] and t['value_bio']!='O']
        if ''.join(t['word'] for t in words)!=s['value'] or any(t['owners']!=s['owners'] for t in words):
            raise ValueError('槽位取值或归属不可还原')


def accept(active,seed,candidate,publish,baseline=None,revision=None):
    if any(x and x.get('version')==3 for x in (active,baseline)):
        raise ValueError('旧版增量不可混入新版训练集')
    history = active['samples']
    offset = len(history)
    model = load_config()['llm']['generator_model']
    cache = json.loads(cache_path(candidate,offset).read_text('utf8'))
    if set(cache)!=set(map(str,range(50))):
        raise ValueError('渲染不完整')
    batch = [package(offset+i,p,cache[str(i)],model) for i,p in enumerate(candidate)]
    expected = [package(offset+i,p,p[2],'test') for i,p in enumerate(candidate)]
    if list(combinations_of(batch))!=list(combinations_of(expected)):
        raise ValueError('实际参数与计划不一致')
    merged = history + batch
    if len({r['id'] for r in merged})!=len(merged) or len({r['text'] for r in merged})!=len(merged):
        raise ValueError('重复编号或文本')
    rules=engine()
    for r in merged:
        if r['render_source']!=model:
            raise ValueError('渲染来源与配置不符')
        check_row(rules,r)
        validate_tokens(r)
    q=audit_batch(batch)
    diff=delta(history,batch)
    refs=[str(r['首轮输入']) for f in sorted((ROOT/'runs').glob('batch_*/session_inputs.jsonl')) for r in rows(f)]
    if not refs:
        raise ValueError('评测隔离参照缺失')
    isolation=isolate(merged,refs)
    batches=active.get('batches') or [dict(number=1,seed=1291,size=50,quality=audit_batch(history),**delta([],history))]
    batches=batches+[dict(number=len(batches)+1,seed=seed,size=50,quality=q,**diff)]
    if revision:
        for meta,snapshot in zip(batches,revision,strict=True):
            meta['plan_snapshot']=snapshot
            meta['revision']='latency-upper-only'
    all_keys=set(combinations_of(merged))
    quality=dict(total_intents=sum(r['intent_count'] for r in merged), unique_combinations=len(all_keys),
                 assurance_intents=sum(k in SCENES for k,_ in combinations_of(merged)),
                 unique_by_scene=dict(sorted(Counter(k for k,_ in all_keys).items())),physical_scope=q['physical_scope'])
    bundle=dict(active,samples=merged,batches=batches,stage='自动质检通过',quality=quality,isolation=isolation)
    key=hashlib.sha256(json.dumps(history,ensure_ascii=False,sort_keys=True).encode()).hexdigest()[:16]
    if baseline is not None:
        if len(merged)!=len(baseline['samples']):
            raise ValueError('重建规模与原数据不符')
        if {r.get('negative_layer') for r in merged if not r['intents']}!={'通用域外','电信相邻越界','高混淆硬负例'}:
            raise ValueError('域外分层未覆盖')
        no_params={i['scene'] for r in merged for i in r['intents'] if i.get('constraint_mode')=='无体验参数'}
        if no_params!=set(SCENES):
            raise ValueError('部分业务缺少无参数正例')
        for scene,cfg in ENTITIES['网络保障'].items():
            own=[i for r in merged for i in r['intents'] if i['scene']==scene]
            apps={i['evidence'].get('应用') for i in own}
            if apps!=set(cfg['应用'])|{None}:
                raise ValueError(f'{scene}实体覆盖不足')
            if {i['constraint_mode'] for i in own}!=set(POOL['业务'][scene]):
                raise ValueError(f'{scene}约束类型覆盖不足')
        bundle['routing_schema']='entity-pool-v1'
    staging=WORK/(f'rebuild_entities_{key}' if baseline is not None else f'increment_{offset//50+1}_{key}')
    staging.mkdir(parents=True,exist_ok=True)
    files={'network.json':json.dumps(bundle,ensure_ascii=False,indent=2)+'\n',
           'network.jsonl':''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in merged)}
    print('实际增量',diff,'隔离检查',isolation,'暂存',staging)
    if not publish:
        for name,text in files.items():
            (staging/name).write_text(text,encoding='utf8')
        return
    if any((staging/name).read_text('utf8')!=text for name,text in files.items()):
        raise ValueError('暂存质检结果已变化，须重新验收')
    if current()!=(baseline if baseline is not None else active):
        raise ValueError('历史基线已变化，请重做规划')
    if baseline is not None:
        archive=ROOT/'data/archive/intent_training'/(('before_latency_' if revision else 'before_entities_')+hashlib.sha256((OUT/'network.json').read_bytes()).hexdigest()[:16])
        archive.mkdir(parents=True,exist_ok=True)
        for name in files:
            prev=(OUT/name).read_bytes()
            if (archive/name).exists() and (archive/name).read_bytes()!=prev:
                raise ValueError('备份冲突')
            (archive/name).write_bytes(prev)
    for name in files:
        (staging/('previous_'+name)).write_bytes((OUT/name).read_bytes())
    print('训练批次',publish_snapshot(OUT,bundle))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--render',action='store_true')
    parser.add_argument('--stage',action='store_true')
    parser.add_argument('--publish',action='store_true')
    parser.add_argument('--rebuild-two',action='store_true',help='从独立实体池重建两批并归档先前版本')
    parser.add_argument('--count',type=int,default=50)
    parser.add_argument('--seed',type=int,default=1291)
    args = parser.parse_args()
    active = current()
    if active.get('version')==3:
        if args.rebuild_two:raise ValueError('新版不支持旧版两批重建')
        from scripts.routing_v3_batch import run
        for mode,enabled in [('plan',not any((args.render,args.stage,args.publish))),('render',args.render),('review',args.render),('stage',args.stage),('publish',args.publish)]:
            if enabled:run(mode,args.count,args.seed)
        return
    baseline=None
    if args.rebuild_two:
        baseline=active
        if args.render:
            complete_cloud()
        active=build()
    history = active['samples']
    seed,candidate = select(history)
    if args.render:
        complete_cloud(plan_list=candidate,history=history)
    if args.stage or args.publish:
        accept(active,seed,candidate,args.publish,baseline)


if __name__=='__main__':
    main()
