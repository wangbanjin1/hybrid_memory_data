"""Apply the shared business rule engine to every assurance branch, including alternatives."""
import re
from itertools import product
from collections import Counter, defaultdict

from scripts.routing_entities import ENTITIES, relation, links
from src.pipeline.config import load_config
from src.pipeline.rule_engine import BusinessRuleEngine

# Training scene -> catalog sub-service, expected business.
SCENES = {
    '视频会议': ('会议','meeting'),
    '视频点播': ('视频','video'),
    '音视频通话': ('视频通话','voip'),
    '直播': ('开直播','openlive'),
    '手机游戏': ('游戏','game'),
    '文件传输': ('大文件传输','download'),
}
DOMAIN = '意图生成体验保障'


def engine():
    return BusinessRuleEngine(load_config()['business_rules'])


def check(rules,scene,app,params):
    """Check all explicit values. Defaults complete the validator input only, never slot truth."""
    if scene not in SCENES:
        raise ValueError(f'未登记的保障业务 {scene}')
    sub,bid = SCENES[scene]
    allowed = ENTITIES['网络保障'][scene]['应用']
    if app is None:
        # A generic request must be possible without assigning a made-up application label.
        if not allowed:
            raise ValueError('泛称业务缺少可核验应用')
        for name in allowed:
            check(rules,scene,name,params)
        return
    matches = [v for k,v in rules.apps.items() if v['cn']==app and sub in v['sub_services']
               and rules.resolve_business_id(k,sub)==bid]
    if app not in allowed or len(matches)!=1:
        raise ValueError(f'应用与业务不匹配 {app}/{scene}')
    base = matches[0]['default_kqi']
    groups = defaultdict(list)
    for key,op,value,unit in params:
        if key not in ('分辨率','时延','上行速率') or (key=='上行速率' and bid not in ('openlive','download')):
            raise ValueError(f'业务不允许该参数 {scene}/{key}')
        groups[key].append((op,value,unit))
    if any(len(items)>2 for items in groups.values()):
        raise ValueError(f'参数数量不匹配 {scene}')
    branches = {}
    for key,items in groups.items():
        ops = [item[0] for item in items]
        if key=='分辨率':
            if ops not in (['!=','='],['=','=']) or any(u or not re.fullmatch(r'[1-9]\d*P',str(v)) for _,v,u in items):
                raise ValueError('分辨率格式或约束不合法')
            vals = [int(v[:-1]) for _,v,_ in items]
            if len(set(vals))!=2:
                raise ValueError('画质取值重复')
            branches['resolution'] = vals
            continue
        required_unit = 'ms' if key=='时延' else 'Mbps'
        if any(type(v) is not int or v<=0 or u!=required_unit for _,v,u in items):
            raise ValueError(f'{key}必须为正整数，单位为{required_unit}')
        vals = [v for _,v,_ in items]
        if key=='时延' and any(op not in ('<','<=') for op in ops):
            raise ValueError('时延只接受上限，禁止下限和区间')
        if ops==['+'] and bid=='download':
            branches['bitrate_kbps'] = [base['bitrate_kbps'] + vals[0]*1000]
            continue
        if any(op not in ('<','<=','>','>=') for op in ops):
            raise ValueError('未知数值约束')
        if len(vals)==2:
            if ops[0]==ops[1]:
                if vals[0]==vals[1]:
                    raise ValueError('改口前后取值相同')
            elif ops[0] not in ('>','>=') or ops[1] not in ('<','<=') or vals[0]>=vals[1]:
                raise ValueError('区间方向或顺序错误')
        if key=='时延':
            branches['rtt_ms']=vals
        else:
            cap=rules.businesses[bid]['bitrate_max_kbps']
            if any(op=='>' and v*1000>=cap for op,v in zip(ops,vals)):
                raise ValueError('严格下界没有可行速率')
            branches['bitrate_kbps']=[v*1000 for v in vals]
    for values in product(*branches.values()):
        kqi = {**base, **dict(zip(branches,values,strict=True))}
        errors = rules.validate_kqi(bid,kqi,sub)
        if errors:
            raise ValueError(f'{app}/{scene}: {errors}')


def check_candidate(rules,scene,fields):
    records = [f.split('|') for f in fields]
    if scene not in SCENES and not any(r[0]=='应用' for r in records):
        return
    apps = [r[1] for r in records if r[0]=='应用']
    if len(apps)>1:
        raise ValueError('必须明确一个保障应用')
    params = []
    for r in records:
        if r[0] in ('应用','操作','传输方向'):
            continue
        key,_,op,v,u = r[:5]
        params.append((key,op,int(v) if v.isdigit() else v,u))
    check(rules,scene,apps[0] if apps else None,params)


def check_row(rules,row):
    if any('direction' in i for i in row['intents']) or any(s['type']=='传输方向' for s in row['slots']):
        from scripts.routing_direction import bind
        bind(rules,row,validate=True)
    for intent in row['intents']:
        scene = intent['scene']
        if intent['domain']!=DOMAIN:
            if scene in SCENES:
                raise ValueError('保障业务与所属场景不一致')
            spec=ENTITIES['其他业务'].get(scene)
            if not spec:
                raise ValueError('未知业务')
            for key,values in spec.items():
                actual=[s for s in row['slots'] if s['type']==key and intent['id'] in s['owners']]
                if len(actual)!=1 or actual[0]['value'] not in values:
                    raise ValueError(f'{scene}的{key}与实体池不匹配')
            continue
        own = [s for s in row['slots'] if intent['id'] in s['owners'] and s['group']!='时间']
        apps = [s['value'] for s in own if s['type']=='应用']
        if len(apps)>1:
            raise ValueError('必须明确一个保障应用')
        if 'constraint_mode' in intent:
            spec = ENTITIES['网络保障'][scene]
            actions = [s['value'] for s in own if s['type']=='操作']
            if len(actions)!=1 or actions[0] not in spec['操作' if apps else '泛称']:
                raise ValueError('应用显隐与业务诉求不匹配')
            fields = ['|'.join([s['type'],s['value'],s['operator'],str(s['canonical']),s['unit'],s['role']]) for s in own]
            if relation(fields)!=intent['constraint_mode'] or bool(apps)!=(intent['entity_form']=='显式应用'):
                raise ValueError('约束或实体与计划不符')
            expected={(name,own[a-1]['id'],own[b-1]['id']) for name,a,b in links(fields)}
            actual={(e['type'],e['source'],e['target']) for e in row['slot_relations'] if e['source'] in intent['slots']}
            if expected!=actual:
                raise ValueError('关系与槽位错绑')
        resolution = [s for s in own if s['type']=='分辨率']
        if resolution:
            roles = tuple(s['role'] for s in resolution)
            if roles not in {('候选','候选'),('排除','指定'),('首选','备选')}:
                raise ValueError('画质关系错误')
            if roles[0]=='首选' and int(resolution[0]['value'][:-1])<=int(resolution[1]['value'][:-1]):
                raise ValueError('降级备选必须低于首选')
        params = []
        for s in own:
            if row['text'][s['start']:s['end']]!=s['value']:
                raise ValueError('保障槽位原文错绑')
            if s['type'] in ('应用','操作','传输方向'):
                continue
            v = s['canonical']
            suffix = {'ms':'毫秒','Mbps':'兆','':''}.get(s['unit'])
            if suffix is None or s['value']!=str(v)+suffix or row['text'][s['start']:s['end']]!=s['value']:
                raise ValueError('参数原文与标准值不一致')
            params.append((s['type'],s['operator'],v,s['unit']))
        check(rules,scene,apps[0] if apps else None,params)


def signature(scene,fields):
    fixed = tuple(v for v in fields if v[-1]!='候选')
    candidates = tuple(sorted(v for v in fields if v[-1]=='候选'))
    return (scene, fixed+candidates)


def combinations_of(rows):
    for row in rows:
        for intent in row['intents']:
            fields = [(s['type'],s['canonical'],s['operator'],s['unit'],s['role'])
                      for s in row['slots'] if intent['id'] in s['owners'] and s['group']!='时间']
            yield signature(intent['scene'],fields)


def audit_batch(rows):
    """Acceptance contract for the 50-row routing cohort, independent of surface wording."""
    buckets = Counter(r['structure'] for r in rows)
    if buckets != {'单场景单意图':16,'单场景多意图':16,'多场景多意图':16,'域外拒识':2}:
        raise ValueError('路由样本分层不完整')
    times = Counter((r['structure'],r['time_truth']['form']) for r in rows if r['intents'])
    if len(times)!=24 or set(times.values())!={2}:
        raise ValueError('时间呈现分布不完整')
    seen = defaultdict(set)
    kinds = defaultdict(set)
    counts = Counter()
    for r in rows:
        for i in r['intents']:
            scene = i['scene']
            counts[scene] += 1
            owned = [s for s in r['slots'] if i['id'] in s['owners'] and s['group']!='时间']
            fields = [(s['type'],s['canonical'],s['operator'],s['unit'],s['role']) for s in owned]
            seen[scene].add(signature(scene,fields))
            kinds[scene].add(tuple((s['operator'],s['role']) for s in owned if s['group']=='体验参数'))
    if len(counts)!=14 or any(len(seen[k])!=counts[k] for k in SCENES):
        raise ValueError('业务缺失或保障参数组合重复')
    intents=[i for r in rows for i in r['intents'] if i['scene'] in SCENES]
    if any('constraint_mode' in i for i in intents):
        for scene in SCENES:
            local=[i for i in intents if i['scene']==scene]
            if len({i['constraint_mode'] for i in local})<2 or len({i['entity_form'] for i in local})<2:
                raise ValueError(f'实体或约束覆盖不足 {scene}')
        if not {'无体验参数','单上限','改口纠正','排除替换','优先降级'} <= {i['constraint_mode'] for i in intents}:
            raise ValueError('约束类型缺失')
    else:
        for scene,minimum in {'视频会议':6,'视频点播':3,'音视频通话':3,'直播':4}.items():
            if len(kinds[scene])<minimum:
                raise ValueError(f'缺少业务约束组合 {scene}')
    return dict(total_intents=sum(counts.values()),unique_combinations=sum(map(len,seen.values())),
                assurance_intents=sum(counts[k] for k in SCENES),
                unique_by_scene={k:len(v) for k,v in seen.items()},
                physical_scope='应用与子业务、分辨率、时延、上行业务码率。相对增量按应用默认码率试算，未验证实际历史和套餐。')
