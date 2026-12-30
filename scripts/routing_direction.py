"""Intent-scoped evidence for routing labels. No free-text matching across intents."""
import json
from pathlib import Path

DOMAIN = '意图生成体验保障'
PREFIX = '场景任务 / 业务与应用 / 意图生成体验保障 / 传输方向 / '
POOL = json.loads((Path(__file__).resolve().parents[1]/'素材库/体验参数/传输方向.json').read_text('utf8'))
CUES = {word:(d,kind) for kind,items in POOL.items() for d,words in items.items() for word in words}
CALLS = ('视频会议','音视频通话')
VERSION = 'direction-v1'


def truth(rules, intent, slots):
    from scripts.routing_physics import SCENES
    scene = intent['scene']
    business_id = SCENES[scene][1]
    evidence = []
    transfer = None
    for slot in slots:
        if intent['id'] not in slot['owners']:
            continue
        name, value = slot['type'], slot['value']
        if name == '传输方向':
            direction, kind = CUES[value]
            if (slot['canonical'] != direction or slot['owners'] != [intent['id']]
                    or (kind == '体验描述' and scene not in CALLS)):
                raise ValueError('传输方向证据或归属错误')
        elif name == '操作' and ('上传' in value or '下载' in value):
            transfer = '上传' if '上传' in value else '下载'
            direction, kind = ('上行' if transfer == '上传' else '下行'), '传输操作'
        elif name == '操作' and '上行' in value:
            direction, kind = '上行', '显式'
        elif name in ('上行速率','下行速率'):
            direction, kind = name[:2], '速率参数'
        else:
            continue
        evidence.append(dict(slot_id=slot['id'],source=kind,direction=direction))
    values = {e['direction'] for e in evidence}
    if len(values)>1:
        raise ValueError('方向与操作或速率冲突，需独立标注')
    policy = rules.assurance_direction(business_id, next(iter(values),'未指定'), transfer)
    return dict(**policy, evidence=evidence)


def bind(rules, row, *, validate=False):
    paths = set()
    for intent in row['intents']:
        if intent['domain'] != DOMAIN:
            if 'direction' in intent:
                raise ValueError('非保障意图误绑方向')
            continue
        info = truth(rules,intent,row['slots'])
        if validate:
            if intent.get('direction') != info:
                raise ValueError('方向真值不一致')
        else:
            intent['direction'] = info
        paths.add(PREFIX+info['user_direction'])
    old = {p for p in row['factor_paths'] if p.startswith(PREFIX)}
    if validate:
        if paths != old:
            raise ValueError('方向因子不一致')
    elif paths:
        row['factor_paths'] = sorted((set(row['factor_paths'])-old)|paths)


if __name__ == '__main__':
    from scripts.routing_increment import current, OUT, validate_tokens
    from scripts.routing_physics import engine, check_row
    from scripts.routing_snapshot import publish_snapshot
    from scripts.training_time import TREE
    from collections import Counter
    bundle = current()
    rules = engine()
    if 'direction_schema' not in bundle:
        from scripts.semantic_training import plans, package
        offset = 0
        for meta in bundle['batches']:
            if not meta.get('plan_snapshot'):
                meta['plan_snapshot'] = list(plans(meta['seed'],bundle['samples'][:offset],directions=False))
            offset += meta['size']
        replay = (p for meta in bundle['batches'] for p in meta['plan_snapshot'])
    counts = Counter()
    for index,row in enumerate(bundle['samples']):
        bind(rules,row)
        if 'direction_schema' not in bundle:
            p = next(replay)
            if package(index,p,p[2],'test')['intents'] != row['intents']:
                raise ValueError('原计划无法复现 '+row['id'])
        bind(rules,row,validate=True)
        if set(row['factor_paths']) - TREE:
            raise ValueError(row['id'])
        check_row(rules,row)
        validate_tokens(row)
        counts.update(i['direction']['user_direction'] for i in row['intents'] if i['domain']==DOMAIN)
    if bundle.get('direction_schema') != VERSION:
        bundle['migrated_from'] = bundle['batch_id']
    bundle['direction_schema'] = VERSION
    print(counts, publish_snapshot(OUT,bundle))
