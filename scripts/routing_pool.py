"""Training-only, bounded enumeration of local parameter choices, never full stories."""
import json
from collections import Counter
from itertools import combinations, permutations, product
from pathlib import Path
from scripts.routing_entities import ENTITIES,variations
from scripts.routing_direction import CALLS, CUES
from scripts.routing_physics import check_candidate, engine, combinations_of, signature

POOL = json.loads((Path(__file__).resolve().parents[1]/'素材库/体验参数/路由参数池.json').read_text('utf8'))
ROLES = {'否定替换': ('排除','指定'), '优先降级': ('首选','备选'), '任选': ('候选','候选')}
OPS = {'<':'低于','<=':'不超过','>':'高于','>=':'不低于','+':'比上次提高','~=':'约','!=':'不要','=':'指定'}


def options(group):
    p = POOL['参数']
    if group == '画质选择':
        for mode in POOL[group]:
            a,b = ROLES[mode]
            for x,y in permutations(p['分辨率'],2):
                if x==y or (mode=='优先降级' and p['分辨率'].index(x)<p['分辨率'].index(y)):
                    continue
                yield (f'分辨率|{x}|{"!=" if a=="排除" else "="}|{x}||{a}', f'分辨率|{y}|=|{y}||{b}')
    elif group == '时延上界':
        for op,x in product(POOL[group],p['时延']):
            yield (f'时延|{x}毫秒|{op}|{x}|ms',)
    elif group == '时延纠正':
        for x,y in permutations(p['时延'],2):
            if x!=y:
                yield (f'时延|{x}毫秒|<=|{x}|ms|已纠正', f'时延|{y}毫秒|<=|{y}|ms')
    elif group == '速率区间':
        for (lo,hi),(x,y) in product(POOL[group],combinations(sorted(p['上行速率']),2)):
            if x<y and lo in ('>','>=') and hi in ('<','<='):
                yield (f'上行速率|{x}兆|{lo}|{x}|Mbps', f'上行速率|{y}兆|{hi}|{y}|Mbps')
    else:
        for x in p[group]:
            if group=='上行增量':
                yield (f'上行速率|{x}兆|+|{x}|Mbps|相对上次',)
            elif group in ('保留业务','例外业务'):
                yield (f'保留业务|{x}',)
            elif group=='摘要篇幅':
                yield (f'摘要篇幅|{x}字|~=|{x}|字',)
            elif group=='触发电量':
                yield (f'触发电量|不超过{x}%|<=|{x}|%',)
            else:
                value = f'{x//1000}秒' if x%1000==0 else f'{x}毫秒'
                op = '<' if group=='接管时间' else '<='
                yield (f'{group}|{value}|{op}|{x}|ms',)


def validate_pool():
    for key, values in POOL['参数'].items():
        if not values or len(set(values))!=len(values):
            raise ValueError(f'参数池为空或重复 {key}')
        if key in ('分辨率','保留业务','例外业务'):
            if not all(isinstance(v,str) and v.strip() and not set(v).intersection('|{}[]') for v in values):
                raise ValueError(f'非法枚举 {key}')
        elif any(type(v) is not int or v<=0 for v in values):
            raise ValueError(f'参数必须是正整数 {key}')
    if max(POOL['参数']['触发电量'])>100:
        raise ValueError('电量超过百分之百')
    if not set(POOL['时延上界']) <= {'<','<='}:
        raise ValueError('时延上界方向错误')


class Planner:
    def __init__(self,rng,history=(),*,directions=True,history_key=None):
        self.directions = directions
        validate_pool()
        self.rules = engine()
        self.rng = rng
        self.counts = Counter()
        self.history_key = history_key or (lambda sig:sig)
        self.history = Counter(self.history_key(sig) for sig in combinations_of(history))

        self.recent=Counter()
        for row in history:
            for intent in row['intents']:
                scene=intent['scene']
                self.recent[scene,intent.get('constraint_mode')]+=1
                for slot in row['slots']:
                    if intent['id'] in slot['owners']:
                        self.recent[scene,slot['type'],slot['value']]+=1

    def network(self,scene,occupied,*,modes=None):
        cfg=ENTITIES['网络保障'][scene]
        choices=[]
        cue = None
        if self.directions and (scene in CALLS or scene == '手机游戏'):
            options = [None]+[w for w,(_,kind) in CUES.items() if scene in CALLS or kind=='显式']
            def usage(word):
                direction, kind = CUES[word] if word else (None,None)
                return (word in occupied, self.counts[scene,'方向类别',direction],
                        self.counts[scene,'方向形式',kind], self.counts[scene,'传输方向',word],
                        self.recent[scene,'传输方向',word])
            cue = min(options,key=usage)
            self.counts[scene,'方向形式',CUES[cue][1] if cue else None] += 1
            self.counts[scene,'传输方向',cue] += 1
            self.counts[scene,'方向类别',CUES[cue][0] if cue else None] += 1
        direction = [f'传输方向|{cue}|=|{CUES[cue][0]}'] if cue else []
        for mode in POOL['业务'][scene]:
            if modes is not None and mode not in modes:
                continue
            for params in variations(scene,mode,POOL):
                if cue and CUES[cue][1]=='体验描述' and any(p.startswith('分辨率|') for p in params):
                    continue
                for app in [*cfg['应用'],None]:
                    forms = cfg['操作'] if app else cfg['泛称']
                    action=min(forms,key=lambda a:(self.counts[scene,'操作',a],self.recent[scene,'操作',a]))
                    fields=([f'应用|{app}'] if app else [])+[f'操作|{action}',*direction,*params]
                    try:
                        check_candidate(self.rules,scene,fields)
                    except ValueError:
                        continue
                    tagged=[]
                    for f in fields:
                        k,v,op,norm,u,r=(f.split('|')+['']*4)[:6]
                        tagged.append((k,int(norm) if norm.isdigit() else norm or v,op or '=',u,r or '指定'))
                    sig=signature(scene,tagged)
                    keys=[sig,(scene,mode),(scene,bool(app)),(scene,'应用',app),(scene,'操作',action),('mode',mode)]
                    score=(self.counts[sig], self.counts[scene,mode],
                           int(self.counts[scene,bool(app)]>0 and not self.counts[scene,not bool(app)]),
                           self.history[self.history_key(sig)],self.recent[scene,mode],self.counts['mode',mode],
                           self.counts[scene,bool(app)]/(2 if app else 1),
                           self.counts[scene,'应用',app],self.recent[scene,'应用',app],
                           sum(f.split('|')[1] in occupied for f in fields),self.rng.random())
                    choices.append((score,keys,fields))
        if not choices:
            raise ValueError(f'没有合法配置 {scene}')
        _,keys,fields=min(choices,key=lambda x:x[0])
        self.counts.update(keys)
        occupied.update(f.split('|')[1] for f in fields)
        return ''.join('{'+f+'}' for f in fields)

    def choose(self,scene,fields,occupied,*,modes=None):
        if scene in ENTITIES['网络保障']:
            return self.network(scene,occupied,modes=modes)
        entities=ENTITIES['其他业务'][scene]
        for i,field in enumerate(fields):
            key=field.split('|')[0]
            if key in entities:
                value=min(entities[key], key=lambda v:(v in occupied,self.counts[scene,key,v],self.recent[scene,key,v],self.rng.random()))
                fields[i]=key+'|'+value
                self.counts[scene,key,value]+=1
        groups = POOL['业务'][scene]
        candidates = []
        last_error = None
        for parts in product(*(options(g) for g in groups)):
            params = tuple(f for part in parts for f in part)
            by_key = {f.split('|')[0] for f in params}
            fixed = [f for f in fields if f.split('|')[0] not in by_key]
            # Keep the original slot order for relation references.
            it = iter(params)
            out = [next(it) if f.split('|')[0] in by_key else f for f in fields]
            if len(fixed)+len(params)!=len(fields) or any(x.split('|')[0]!=y.split('|')[0] for x,y in zip(fields,out)):
                raise ValueError(f'槽位与业务参数池不匹配 {scene}')
            try:
                check_candidate(self.rules,scene,out)
            except ValueError as exc:
                last_error = exc
                continue
            attrs = [f.split('|') for f in params]
            values = {a[1] for a in attrs}
            modes = tuple((a[0],a[2] if len(a)>2 else '=',a[5] if len(a)>5 else '') for a in attrs)
            # A or B and B or A have the same meaning. Preserve priority and correction order.
            canonical = params
            if params[0].endswith('|候选'):
                canonical = tuple(sorted(params[:2])) + params[2:]
            keys = [(scene,canonical),(scene,modes)] + [(scene,i,v[1]) for i,v in enumerate(attrs)]
            score = (len(values & occupied),self.counts[keys[0]],self.counts[keys[1]],
                     sum(self.counts[k] for k in keys[2:]),self.rng.random())
            if self.history:
                fields_for_key = []
                for f in out:
                    key,value,op,norm,unit,role = (f.split('|')+['']*4)[:6]
                    norm = norm or value
                    fields_for_key.append((key,int(norm) if norm.isdigit() else norm,op or '=',unit,role or '指定'))
                prior = self.history[signature(scene,fields_for_key)]
                # Preserve batch mode coverage, then seek unseen combinations across batches.
                score = (self.counts[keys[0]], self.counts[keys[1]], prior, score[0], *score[3:])
            candidates.append((score,keys,out))
        if not candidates:
            raise ValueError(f'没有合法配置 {scene}: {last_error}')
        _,keys,out = min(candidates,key=lambda x:x[0])
        self.counts.update(keys)
        occupied.update(f.split('|')[1] for f in out)
        return ''.join('{'+f+'}' for f in out)
