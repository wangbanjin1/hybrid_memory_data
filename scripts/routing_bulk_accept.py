"""Check incremental renderings against frozen plans and atomically switch Bench."""
import argparse
import json
from scripts.routing_snapshot import publish_snapshot
import re
from collections import Counter

from scripts.routing_bulk import (ROOT,WORK,OUT,current,rows,package,audit_batch,engine,check_row,
    validate_tokens,load_config,delta,combinations_of,SCENES,write)
from scripts.routing_bulk_render import Similarity


def additional_checks(row):
    text=row['text']
    if re.search('主要诉求|对象说诉求|委婉问|共用时间|额外要求|先说|先交代|口语|要求如下|提出请求|给定|纠正为旧|时间信息|三项时间|表达要求|这个对象|接管时间低于低于|参与意图|明确提出|约束条件|重复提及|省略应用|指定终端|网侧的网侧|开直播开直播|用户原话|不要执行并|额外添加|两个时段|任务编号|【|】',text):
        raise ValueError('去掉指导语及重复措辞')
    if not row['intents'] and re.search(r'(.{12,}).{0,5}\1',text):
        raise ValueError('域外话语重复')
    if not row['intents']:
        if any(t['bio']!='O' or t['role_bio']!='O' for t in row['tokens']):
            raise ValueError('域外错误绑定')
        return
    for intent in row['intents']:
        own=[s for s in row['slots'] if intent['id'] in s['owners'] and s['group']!='时间']
        if intent.get('constraint_mode')=='无体验参数' and any(s['group']=='体验参数' for s in own):
            raise ValueError('无参数请求被补值')
        for s in own:
            if s['type']=='时延' and s['operator'] not in ('<','<='):
                raise ValueError('时延必须为上限')
            if s['type'] in ('上行速率','时延'):
                tags={t['role_bio'] for t in row['tokens'] if t['slot_id']==s['id']}
                if not {'B-UNIT','B-OPERATOR','B-VALUE'}<=tags:
                    raise ValueError('缺少指标角色')
    if not any(s['type']=='时延' for s in row['slots']) and re.search('不超过.{0,3}毫秒',text) and not any(s['unit']=='ms' for s in row['slots']):
        raise ValueError('额外时延')


def assemble(folder,count):
    base=json.loads((folder/'baseline.json').read_text('utf8'))
    history=base['samples'][:]
    model=load_config()['llm']['generator_model']
    refs=Similarity()
    train=Similarity()
    for f in sorted((ROOT/'runs').glob('batch_*/session_inputs.jsonl')):
        for r in rows(f):
            refs.add(str(r['首轮输入']))
    if not refs.lengths:
        raise ValueError('缺少评测参照')
    high={'评测集':0.,'训练集内部':0.}
    original={r['id'] for r in history}
    def add(row):
        for kind,index in [('评测集',refs),('训练集内部',train)]:
            score=index.score(row['text'])
            if score>=.8 or (kind=='评测集' and not row['intents'] and score>=.4 and row['id'] not in original):
                raise ValueError(f'{kind}文本过于相似 {score:.4f}')
            high[kind]=max(high[kind],score)
        train.add(row['text'])
    for r in history:
        add(r)
    batches=base['batches'][:]
    fixes=folder/'fixed.json'
    fixed=json.loads(fixes.read_text('utf8')) if fixes.exists() else {}
    failed={}
    rules=engine()
    for offset in range(len(history),len(history)+count,50):
        seed,pp=json.loads((folder/f'plan_{offset}.json').read_text('utf8'))
        accepted=json.loads((folder/f'accepted_{offset}.json').read_text('utf8'))
        batch=[]
        for i,p in enumerate(pp):
            idx=offset+i
            text=fixed.get(str(idx),accepted.get(str(i)))
            if not text:
                failed[idx]='未渲染'
                continue
            try:
                row=package(idx,p,text,model)
                check_row(rules,row)
                validate_tokens(row)
                additional_checks(row)
                add(row)
            except (ValueError,KeyError,IndexError) as exc:
                failed[idx]=str(exc)
                continue
            batch.append(row)
        if len(batch)!=50:
            continue
        q=audit_batch(batch)
        draft=[package(offset+i,p,p[2],'test') for i,p in enumerate(pp)]
        if list(combinations_of(batch))!=list(combinations_of(draft)):
            raise ValueError('计划不符')
        if not failed:
            batches.append(dict(number=len(batches)+1,size=50,seed=seed,quality=q,**delta(history,batch)))
            history.extend(batch)
    write(folder/'rejected.json',failed)
    if failed:
        raise ValueError(f'尚有 {len(failed)} 条未通过 {Counter(failed.values()).most_common(8)}')
    if len({r['id'] for r in history})!=len(history) or len(history)!=len(base['samples'])+count:
        raise ValueError('数量或编号异常')
    keys=set(combinations_of(history))
    quality=dict(total_intents=sum(r['intent_count'] for r in history),unique_combinations=len(keys),
        assurance_intents=sum(k in SCENES for k,_ in combinations_of(history)),
        unique_by_scene=dict(sorted(Counter(k for k,_ in keys).items())),physical_scope=q['physical_scope'])
    isolation=dict(reference_count=len(refs.lengths),threshold=.8,extra_ood_threshold=.4,max_similarity={k:round(v,4) for k,v in high.items()})
    return dict(base,batches=batches,samples=history,quality=quality,isolation=isolation)


def stage(folder,count,publish):
    if count<=0 or count%50 or count>2000:
        raise ValueError('需要完整批次')
    bundle=assemble(folder,count)
    data=bundle['samples']
    target=folder/f'staged_{len(data)}'
    target.mkdir(exist_ok=True)
    print(len(data),bundle['quality'],bundle['isolation'])
    contents={'network.json':json.dumps(bundle,ensure_ascii=False)+'\n',
              'network.jsonl':''.join(json.dumps(row,ensure_ascii=False)+'\n' for row in data)}
    if not publish:
        for name,content in contents.items():
            (target/name).write_text(content,encoding='utf8')
        return
    if any((target/n).read_text('utf8')!=content for n,content in contents.items()):
        raise ValueError('暂存验收内容发生变化')
    live=current()
    if live['samples']!=data[:len(live['samples'])] or len(live['samples'])>len(data):
        raise ValueError('原区历史不一致')
    for name in contents:
        (target/('previous_'+name)).write_bytes((OUT/name).read_bytes())
    print('训练批次',publish_snapshot(OUT,bundle))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--count',type=int,default=2000)
    parser.add_argument('--publish',action='store_true')
    opts=parser.parse_args()
    stage(WORK/'plus2000',opts.count,opts.publish)
