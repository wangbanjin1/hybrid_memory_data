"""Independent routing entities and refusal evidence. No surface sentence templates."""
import json
from pathlib import Path
from itertools import combinations, permutations

LIB = Path(__file__).resolve().parents[1]/'素材库/业务与应用'
ENTITIES = json.loads((LIB/'路由实体池.json').read_text('utf8'))
NEG = json.loads((LIB/'ood_and_cross_scene_materials.json').read_text('utf8'))
LAYERS = {'ood_general':'通用域外','ood_adjacent':'电信相邻越界','ood_hard':'高混淆硬负例'}
NEGATIVES = {item['id']:dict(item,layer=layer) for k,layer in LAYERS.items() for item in NEG[k]}


def refusals(history):
    used = [r.get('negative_id') for r in history]
    for k in ('ood_adjacent' if len(history)//50%2 else 'ood_general','ood_hard'):
        yield min(NEG[k],key=lambda item:used.count(item['id']))['id']


def variations(scene,mode,pool):
    rate = scene in ('直播','文件传输')
    if not rate and mode in ('区间','单下限','上行增量'):
        raise ValueError(f'{scene}的时延只接受上限，区间和下限仅用于速率')
    key,unit,suffix = ('上行速率','Mbps','兆') if rate else ('时延','ms','毫秒')
    values = pool['参数']['文件速率' if scene=='文件传输' else key]
    def number(v,op,role='指定'):
        return f'{key}|{v}{suffix}|{op}|{v}|{unit}|{role}'
    if mode=='无体验参数':
        yield ()
    elif mode in ('单上限','单下限'):
        for v in values:
            for op in (pool['时延上界'] if mode=='单上限' else ['>=','>']):
                yield (number(v,op),)
    elif mode=='区间':
        for x,y in combinations(sorted(values),2):
            for lo,hi in pool['速率区间']:
                yield (number(x,lo),number(y,hi))
    elif mode=='改口纠正':
        op = '>=' if rate else '<='
        for x,y in permutations(values,2):
            yield (number(x,op,'已纠正'),number(y,op))
    elif mode=='上行增量':
        for x in pool['参数']['上行增量']:
            yield (number(x,'+','相对上次'),)
    else:
        a,b = {'排除替换':('排除','指定'),'优先降级':('首选','备选'),'任选':('候选','候选')}[mode]
        for x,y in permutations(pool['参数']['分辨率'],2):
            if mode=='优先降级' and int(x[:-1])<=int(y[:-1]):
                continue
            yield (f'分辨率|{x}|{"!=" if a=="排除" else "="}|{x}||{a}',f'分辨率|{y}|=|{y}||{b}')


def relation(fields):
    params=[f.split('|') for f in fields if f.split('|')[0] not in ('应用','操作','传输方向')]
    if not params:
        return '无体验参数'
    if len(params)==1:
        return {'+':'上行增量','<=':'单上限','<':'单上限','>':'单下限','>=':'单下限'}[params[0][2]]
    return {'排除':'排除替换','首选':'优先降级','候选':'任选','已纠正':'改口纠正','指定':'区间'}[params[0][5]]


def links(fields):
    mode=relation(fields)
    n=len(fields)
    if mode=='上行增量':
        return [['差量关联',n-1,n]]
    names={'任选':['任一满足'],'优先降级':['优先选择','降级备选'],'排除替换':['新值替换旧值'],
           '改口纠正':['新值替换旧值'],'区间':['区间上下界关联']}.get(mode,[])
    return [[name,n-1,n] for name in names]
