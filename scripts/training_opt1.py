"""Materialize Option-1 inputs without changing the text used for span supervision."""
import json
from pathlib import Path
from src.pipeline.material_pool import NetworkAssuranceMaterialPack

ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/'data/intent_training/network.json'
OUT=ROOT/'data/training_forms/opt1.json'
PACK=NetworkAssuranceMaterialPack()
OBJECT={'业务','应用','终端','算力','对象'}
LIMIT={'日期','开始时间','结束时间','持续时长','传输方向','触发条件','触发电量','指代'}
LABELS={'保留业务':'保留','关键业务':'保障','开始时间':'开始','结束时间':'结束','持续时长':'持续'}


def form(row):
    if row['pattern']!='半结构化表单':
        return None
    # Copy only verbatim mentions, never resolved scene IDs, defaults or computed state.
    text=row['text']
    objects=[]
    conditions=[]
    goals=[]
    for intent in row['intents']:
        fields=[s for s in row['slots'] if intent['id'] in s['owners']]
        obj=[]
        limits=[]
        targets=[]
        for slot in fields:
            raw=text[slot['start']:slot['end']]
            if raw!=slot['value']:
                raise ValueError('原文位置不一致 '+row['id'])
            kind=slot['type']
            value=LABELS[kind]+' '+raw if kind in LABELS else raw
            if kind in OBJECT:
                obj.append(value)
            elif kind in LIMIT:
                limits.append(value)
            else:
                targets.append(value)
        name=' · '.join(obj)
        if not name or not targets:
            raise ValueError('对象或目标缺失 '+row['id'])
        objects.append(name)
        prefix=name+'：' if len(row['intents'])>1 else ''
        conditions.append(prefix+('，'.join(limits) or '未指定时间或触发条件'))
        goals.append(prefix+'，'.join(targets))
    # The description preserves untagged dependency, negation and ordering cues.
    result=PACK.build_3gpp_opt1_form(intent_id='UE_'+row['id'],intent_type='用户服务请求',
        intent_description=text,target_object='\n'.join(objects),
        constraint='\n'.join(conditions),target='\n'.join(goals))
    if not all(isinstance(v,str) and v.strip() for v in result.values()):
        raise ValueError(row['id'])
    return result


def attach(row, forms):
    payload=forms.get(row.get("group_id",row["id"]))
    if not payload:
        return row
    if row["input"]["text"]!=payload["Intent Description"]:
        raise ValueError("原文与表单不匹配 "+row["id"])
    return dict(row,input=dict(row["input"],input_modality="semi_structured_3gpp_opt1",
                               user_turn1_structured_opt1=payload))


def build():
    samples=json.loads(SOURCE.read_text('utf-8-sig'))['samples']
    forms={r['id']:payload for r in samples if (payload:=form(r))}
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_bytes((json.dumps(forms,ensure_ascii=False,indent=2)+'\n').encode())
    # Preserve source hashes and release only the converted records alongside the form bank.
    paths=[ROOT/'data/routing_context'/json.loads((ROOT/'configs'/config).read_text('utf8'))['batch_id']/'samples.jsonl'
           for config in ['routing_context.json','routing_context_increment.json']]
    def records(files):
        for path in files:
            for line in path.read_text('utf8').splitlines():
                yield json.loads(line)
    for name,source in [('routing',samples),('context',records(paths)),
                        ('understanding',records([max((ROOT/'data/intent_understanding').glob('batch_*/samples.jsonl'))]))]:
        converted=[attach(r,forms) for r in source if r.get('group_id',r['id']) in forms]
        (OUT.parent/(name+'.jsonl')).write_bytes(''.join(json.dumps(r,ensure_ascii=False,separators=(',',':'))+'\n'
                                                         for r in converted).encode())
        print(name,len(converted))


if __name__=='__main__':
    build()
