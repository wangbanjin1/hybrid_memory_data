"""Independent semantic training set. Generate plans before any language rendering."""
import hashlib
import json
from scripts.routing_snapshot import publish_snapshot
import re
import sys
from itertools import combinations, product
from random import Random

from scripts.network_training import (ROOT, WORK, DOMAINS, RULES, SPEC, MARK,
                                      tokenize, load_config, isolate, rows)
from src.pipeline.stock_factors import PATHS
from scripts.routing_physics import audit_batch, check_row, engine
from scripts.routing_pool import Planner
from scripts.routing_entities import links as network_links, relation, refusals, NEGATIVES, ENTITIES
from scripts.training_render import PROMPT, job, surface_plan, verify
from scripts.training_time import TREE, SHAPES, tagged_time, time_truth

OUT = ROOT / 'data/intent_training'
LIB = ROOT / '素材库'
PHYSICS = engine()


def material(name):
    return json.loads((LIB / name).read_text(encoding='utf8'))


EXPRESSION = material('意图表达/表达与分词.json')
MATERIAL = [
    (DOMAINS.index(m['场景']), m['业务'], m['片段'], m['关系'])
    for m in material('意图表达/语义片段.json')
]
STYLES = EXPRESSION['风格']
SLOT = re.compile(r'\{([^{}]+)\}')


def validate_material(domain, business, phrase, edges):
    if business not in SPEC['场景'][DOMAINS[domain]]['业务']:
        raise ValueError(f'业务与场景不匹配 {business}')
    slots = SLOT.findall(phrase)
    if not slots or re.search(r'[{}\[\]]', SLOT.sub('', phrase)):
        raise ValueError(f'片段标记错误 {business}')
    for slot in slots:
        fields = slot.split('|')
        if not 2 <= len(fields) <= 6 or fields[0] not in SLOT_SPEC or not fields[1].strip():
            raise ValueError(f'无效槽位 {slot}')
    for relation, a, b in edges:
        if relation not in PATHS or not (1 <= a <= len(slots) and 1 <= b <= len(slots)):
            raise ValueError(f'关系无效或越界 {business} {relation}')


def schedule(seed, history):
    for entry in MATERIAL:
        validate_material(*entry)
    rng = Random(seed)
    groups = [[i for i,m in enumerate(MATERIAL) if m[0]==d] for d in range(3)]
    pairs = [list(combinations(g,2)) for g in groups]
    cross = [list(product(a,b)) for a,b in combinations(groups,2)]
    for pool in pairs+cross+groups:
        rng.shuffle(pool)
    time_rng = Random(seed+len(history)) if history else rng
    for i in range(48):
        shape = i%3
        k = i//3
        g = k%3
        shape_keys = list(SHAPES)
        time_shape = shape_keys[(k + 3*shape) % len(shape_keys)]
        candidates = ([(j,) for j in groups[g]] if not shape else
                      (pairs if shape == 1 else cross)[g])
        # A single summary is a one-off action, not a continuous service.
        if '结束时间' in time_shape or '持续时长' in time_shape:
            candidates = [c for c in candidates if all(MATERIAL[j][1] != '智能摘要' for j in c)]
        indexes = list(candidates[(k//3) % len(candidates)])
        time = tagged_time(time_shape, time_rng)
        yield indexes, time, time_shape


def plans(seed=1291, history=(), *, directions=True):
    planner = Planner(Random(seed),history,directions=directions)
    for i,(indexes,time,_) in enumerate(schedule(seed,history)):
        shape, k = i%3, i//3
        occupied = set()
        clauses = [planner.choose(MATERIAL[j][1], SLOT.findall(MATERIAL[j][2]), occupied) for j in indexes]
        style = STYLES[(k+shape+k//6+len(history)//50)%len(STYLES)]
        if not time and style == '先说时间':
            style = '直接请求'
        # Offline validation uses a slot ledger, never a draft user utterance.
        ledger = ' '.join('[' + field.split('|')[1] + ']'
                          for part in [time,*clauses] for field in SLOT.findall(part))
        yield indexes, style, ledger, time, clauses
    for phrase in refusals(history):
        yield [],'域外拒识','['+phrase+']。','',[]


def requests(plan_list=None,offset=0):
    jobs = {}
    for i, plan in enumerate(plans() if plan_list is None else plan_list):
        row = package(offset+i, plan, plan[2], '未渲染的质检计划')
        jobs[str(i)] = job(offset+i, row)
        if not row['intents']:
            jobs[str(i)]['要求'] = [row['negative_hint']+'，务必包含：'+'、'.join(NEGATIVES[row['negative_id']]['anchors'])]
    return jobs


def restore_markers(value, job_spec):
    if not isinstance(value, str):
        raise ValueError('返回格式错误')
    plain = re.sub(r'[【】\[\]]', '', value)
    spans = []
    # Bind the longest mentions first, e.g. 微信消息 before 微信.
    for spec in sorted(job_spec['值'],key=lambda s: -len(s['原样保留'])):
        word = spec['原样保留'][1:-1]
        pos = next((m.start() for m in re.finditer(re.escape(word), plain)
                    if all(m.end()<=a or m.start()>=b for a,b in spans)), None)
        if pos is None:
            raise ValueError('按清单逐字保留，缺少' + word)
        spans.append((pos, pos+len(word)))
    if re.search(r'[【】\[\]]', value):
        marked = re.findall(r'[【\[]([^【】\[\]]+)[】\]]',value)
        if any(marked.count(w)>sum(spec['原样保留'][1:-1]==w for spec in job_spec['值']) for w in marked):
            raise ValueError('出现重复或额外的槽位标记')
    for a,b in sorted(spans,reverse=True):
        plain=plain[:a]+'['+plain[a:b]+']'+plain[b:]
    return plain


def cache_path(plan_list=None, offset=0):
    payload = json.dumps([PROMPT, load_config()['llm']['generator_model'], requests(plan_list,offset)], ensure_ascii=False)
    return WORK / ('semantic_' + hashlib.sha256(payload.encode()).hexdigest()[:20] + '.json')


def complete_cloud(*, fresh=False, plan_list=None, history=()):
    """Resume a partial cohort, keeping every accepted model rendering intact."""
    from scripts.network_training import DashScopeClient
    cfg = load_config()['llm']
    model = cfg['generator_model']
    WORK.mkdir(parents=True, exist_ok=True)
    offset = len(history)
    cache = cache_path(plan_list,offset)
    prior = {r['text'] for r in rows(OUT/'network.jsonl')} if (OUT/'network.jsonl').exists() else set()
    staged = json.loads(cache.read_text(encoding='utf8')) if not fresh and cache.exists() else {}
    plan_list = list(plans()) if plan_list is None else plan_list
    accepted = {}

    def validate_new(i, text, *, resumed=False):
        row = package(offset+i,plan_list[i],text,model)
        if history:
            isolate([row],[r["text"] for r in history])
        if (not resumed and row['text'] in prior) or re.search(r'先说时间|帮给|起开始|（|先说条件|先说一下时间|时间定在.*起|起，先给', row['text']):
            raise ValueError('重复或不自然的衔接')
    for i in range(len(plan_list)):
        key = str(i)
        if key in staged:
            try:
                validate_new(i,staged[key],resumed=True)
            except ValueError:
                continue
            accepted[key] = staged[key]
    client = DashScopeClient(dict(cfg,concurrency=4,max_retries=2),WORK)
    jobs,prompt = render_jobs(plan_list,offset)
    for size in (2,1,1,1,1):
        pending = [k for k in jobs if k not in accepted]
        if not pending:
            break
        packs = [{k:jobs[k] for k in pending[n:n+size]}
                 for n in range(0,len(pending),size)]
        for start in range(0,len(packs),4):
            batch = packs[start:start+4]
            results = client.batch_call_json([dict(model=model,system=prompt,user=json.dumps(pack,ensure_ascii=False),
                                                   temperature=.75,max_tokens=420*len(pack),bypass_cache=True)
                                              for pack in batch])
            if not any(results) and client.usage.get('errors'):
                raise RuntimeError('百炼未返回结果，本次已通过的片段保留，使用 --resume 继续')
            for pack,result in zip(batch,results,strict=True):
                for k in pack:
                    try:
                        text = restore_markers(result.get(k),jobs[k])
                        validate_new(int(k),text)
                    except ValueError as exc:
                        jobs[k]['上次错误'] = str(exc)
                        print(k,exc,flush=True)
                        continue
                    accepted[k] = text
            tmp = cache.with_suffix('.tmp')
            tmp.write_text(json.dumps(accepted,ensure_ascii=False,indent=2),encoding='utf8')
            tmp.replace(cache)
            print('通过',len(accepted),flush=True)
    if len(accepted)!=len(jobs):
        raise ValueError(sorted(jobs.keys()-accepted.keys()))

def render_jobs(plan_list,offset):
    jobs = requests(plan_list,offset)
    prompt = PROMPT + '输出前核实清单中的每一个值都逐字出现，可调整语序。每个值只写一次，不要在括号外重复单位，不可使用先后关系。开播说明开直播，后台联网、息屏和消息节能要提网络配合省电。不得输出闭区间、任一满足等术语。不要输出因子路径，弱网只说一次指定算力接管网侧的指定对象，不能添加网络变好条件。应用名后不要加的字，直接用动词。每个应用只提一次，按意图顺序分别说完再说下一项。只给结束时间要明确结束，不能改成开始前的截止要求。'
    for item in jobs.values():
        item['必检'] = ['一次性说明共享时间，不要重复时间。', '只咨询，先别执行' if item['风格']=='只问不办' else '明确提出请求，禁止提及咨询或不执行。']
        for intent in item['要求']:
            if isinstance(intent,dict):
                hint = {
                    '音视频通话':'明确写视频通话，仅给定画质时才说画质',
                    '低电量触发':'微信消息必须写不能漏或必须收到，不能只写保留',
                    '弱网本地接管':'接管网侧的指定对象，接管时间直接用低于，不能用以内',
                    '后台通信节能':'写指定终端和网络协同省电，指明保留业务除外',
                    '直播':'注明开直播，不补额外参数',
                    '文件传输':'明确上传，仅给出差量时写比上次提高',
                }.get(intent['业务'])
                if hint:
                    item['必检'].append(hint)
        item['必检'].extend(item['表达']['表达要求'])
        item['表达'].pop('路径',None)
        for f in item['值']:
            if f['类型']=='对象' and any(v['原样保留']=='【接管】' and v['归属']==f['归属'] for v in item['值']):
                item['必检'].append('接管的内容必须逐字写成【接管】网侧的'+f['原样保留']+'，只提一次。')
            if f['类型']=='保留业务':
                if f['角色']=='例外' or any(a['原样保留']=='【减少后台联网唤醒】' and a['归属']==f['归属'] for a in item['值']):
                    item['必检'].append('写网络配合四个字，明确写'+f['原样保留']+'除外。未给息屏条件则禁止提息屏。')
                else:
                    item['必检'].append('提到网络配合，明确保留'+f['原样保留'])
        if any(v['类型']=='终端' for v in item['值']):
            item['必检'].append('终端按各自归属逐个写出，平板与手机同时列出时必须分别保留。')
        for n,intent in enumerate(item['要求'],1):
            own=[v for v in item['值'] if n in v['归属']]
            if any(v['角色']=='已纠正' for v in own):
                numbers=[v for v in own if v['类型'] in ('时延','上行速率')]
                op='不超过' if numbers[0]['类型']=='时延' else '不低于'
                item['必检'].append('改口写成'+op+numbers[0]['原样保留']+'，不对，改成'+op+numbers[1]['原样保留'])
            if any(v['类型']=='关键业务' for v in own):
                item['必检'].append('明确写网络配合，保证微信消息可达，额外延迟不超过给出的秒数。')
        if any(f['原样保留']=='【钉钉】' for f in item['值']):
            item['必检'].append('请明确说钉钉视频会议')
        if any(f['类型']=='分辨率' for f in item['值']):
            item['必检'].append('逐个意图说完再说下一个。分辨率前写分辨率二字，不念要求本身。')
        if '有礼貌的请求' in item['必检']:
            item['必检'].append('必须有您好或麻烦，不允许写礼貌二字。用时、就等自然口语，不说才生效。')
        for n,intent in enumerate(item['要求'],1):
            values = [v for v in item['值'] if v['类型']=='分辨率' and n in v['归属']]
            if values and values[0]['角色']=='首选':
                item['必检'].append(intent['业务']+'的两个画质按此顺序逐字保留：分辨率优先'+values[0]['原样保留']+'，不行再用'+values[1]['原样保留'])
            if values and values[0]['角色']=='排除':
                item['必检'].append(intent['业务']+'的指标必须是分辨率不要'+values[0]['原样保留']+'，改用'+values[1]['原样保留'])
            if values and values[0]['角色']=='候选':
                item['必检'].append(intent['业务']+'先写分辨率，再写'+values[0]['原样保留']+'或者'+values[1]['原样保留']+'。这两个画质平等任选，严禁表达优先顺序或退让。')
            if values:
                item['必检'].append(intent['业务']+'的分辨率按以下次序表达，两个意图重复的值分别写出：'+
                    '、'.join(v['角色']+v['原样保留'] for v in values))
        if '以询问形式委婉提出请求' in item['必检']:
            item['必检'].append('使用能不能或能否等委婉问句')

        item['必检'].append('每项给出的词按出现次数逐字保留，不要重复添加手机这个词。')
        if '先简短问候再进入正题' in item['必检']:
            item['必检'].append('以你好或您好等真实问候开头，不能写先打个招呼。')
        if item['风格']=='先说时间':
            item['风格']='如有问候先问候，之后直接给出时间数字和要求，不说先说时间四个字'
        if item['时间'] in ('仅结束','结束时间与时长'):
            item['必检'].append('结束时刻之后直接写结束，不能写结束前。')
        if item['时间']=='仅时长':
            item['必检'].append('只说持续多久，不说接下来或现在。')
    return jobs,prompt


VOCAB = set(EXPRESSION['词典']) | {v for group in ENTITIES.values() for spec in group.values() for values in spec.values() for v in values}
SLOT_SPEC = json.loads((ROOT / 'configs/semantic_slots.json').read_text(encoding='utf8'))
BIO_TYPES = {name: spec['code'] for name, spec in SLOT_SPEC.items()}


def bio_tokens(text, slots):
    # Only the BIO vocabulary changes. Semantic slots keep their Chinese names.
    tagged = [dict(slot, type=BIO_TYPES[slot['type']]) for slot in slots]
    return tokenize(text, tagged, VOCAB)


def package(index, plan, rendered, source):
    offline = source in {'未渲染的质检计划', 'test'}
    ids, style, raw, time, clauses = plan
    tagged = [time, *clauses]
    expected = MARK.findall(raw) if offline and not ids else [v.split('|')[1] for t in tagged for v in SLOT.findall(t)]
    if sorted(MARK.findall(rendered)) != sorted(expected) or rendered.count('[') != len(expected) or rendered.count(']') != len(expected):
        raise ValueError('语义片段被改动')
    if not ids and re.search(r'没法|不能处理|无法|先别|抱歉|不支持|为您|帮您', rendered):
        raise ValueError('域外请求混入额外语义')
    consult = style=='只问不办'
    if offline and rendered != raw:
        raise ValueError('离线计划被改动')
    text = rendered.replace('[','').replace(']','')
    if re.search('下下周|麻烦你这次持续|想请你到下周|麻烦你到明天', text):
        raise ValueError('时间与衔接词产生歧义')
    slots,links,intents = [],[],[]
    offsets = {}
    for n, match in enumerate(MARK.finditer(rendered)):
        offsets.setdefault(match[1], []).append(match.start() - 2*n)
    def scan(tagged, owners):
        for m in SLOT.finditer(tagged):
            key,value,op,norm,unit,role = (m[1].split('|')+['']*4)[:6]
            norm=norm or value
            start=offsets[value].pop(0)
            if text[start:start+len(value)] != value:
                raise ValueError("槽位位置不匹配")
            group=SLOT_SPEC[key]['group']
            slots.append(dict(id=len(slots)+1,type=key,value=value,start=start,end=start+len(value),
                              owners=owners,group=group,normalized=norm+unit,operator=op or '=',
                              canonical=int(norm) if norm.isdigit() else norm,unit=unit,role=role or '指定'))
    def link(name,a,b):
        links.append(dict(type=name,source=a,target=b))
    if time:
        scan(time,list(range(1,len(ids)+1)))
    for owner,j in enumerate(ids,1):
        d,scene,_,edges=MATERIAL[j]
        fields = SLOT.findall(clauses[owner-1])
        if d==0:
            edges = network_links(fields)
        base=len(slots)
        scan(clauses[owner-1],[owner])
        for name,a,b in edges:
            link(name,base+a,base+b)
        own=[s for s in slots if owner in s['owners']]
        intents.append(dict(id=owner,domain=DOMAINS[d],scene=scene,label='咨询' if consult else '新建',
                            status='仅咨询' if consult else '请求办理',slots=[s['id'] for s in own],
                            effective_slots=[s['id'] for s in own if s['role'] not in ('已纠正','排除','备选','候选')],
                            alternative_slots=[s['id'] for s in own if s['role'] in ('备选','候选')],
                            execution_allowed=not consult,
                            excluded_slots=[s['id'] for s in own if s['role']=='排除'],
                            evidence={s['type']:s['value'] for s in own if s['group']=='业务与应用'}))
        if d==0:
            intents[-1].update(entity_form='显式应用' if fields[0].startswith('应用|') else '省略应用',
                               constraint_mode=relation(fields))
    domains=list(dict.fromkeys(i['domain'] for i in intents)) or ['域外']
    shape=('域外拒识' if not ids else '多场景多意图' if len(domains)>1 else
           '单场景多意图' if len(ids)>1 else '单场景单意图')
    factors={x['type'] for x in links}
    if len(ids)>1 and time:
        factors.add('多个对象共同生效')
    for s in slots:
        if s['role']=='排除':
            factors.update(['明确否定','排除值'])
        if s['type']=='触发电量' or s['value']=='息屏后':
            factors.add('终端状态条件')
        if s['value']=='网络变差时':
            factors.add('网络状态条件')
    truth, paths = time_truth(slots)
    if ids:
        paths.update(PATHS[f] for f in factors)
        paths.add('意图表达 / 诉求主干 / 是否仅咨询不办理 / ' + ('是' if consult else '否'))
        for intent in intents:
            domain = intent['domain']
            prefix = '场景任务 / 业务与应用 / ' + domain
            if domain == '意图生成体验保障':
                forms = {'<':'上限','<=':'上限','>':'下限','>=':'下限','!=':'排除值','=':'精确值'}
                own = [s for s in slots if intent['id'] in s['owners'] and s['group']=='体验参数']
                constraints = {forms[s['operator']] for s in own if s['operator'] in forms}
                if intent['constraint_mode']=='区间':
                    constraints = {'双向区间'}
                paths.update('场景任务 / 任务/工具参数 / 已指定参数 / 参数约束形式 / '+v for v in constraints)
                if not own:
                    paths.add('场景任务 / 任务/工具参数 / 未指定参数')
                prefix += ' / 业务类型 / ' + SPEC['保障业务因子'][intent['scene']]
            paths.add(prefix)
    else:
        negative=NEGATIVES[MARK.findall(raw)[0]]
        kind='通用域外请求' if negative['layer']=='通用域外' else '相邻业务越界'
        paths = {f'意图表达 / 诉求主干 / 边界与语用特征 / {kind} / 是'}
    if paths - TREE:
        raise ValueError(paths - TREE)
    row = dict(id=f'routing-entities-{index+1:03}',text=text,structure=shape,domains=domains,pattern=style,
                intent_count=len(ids),intent_labels=list(dict.fromkeys(i['label'] for i in intents)) or ['拒识'],
                intents=intents,slots=slots,tokens=bio_tokens(text,slots),
                relations=[dict(source=1,target=2,labels=['独立并列'] + (['共享时间'] if time else []))] if len(ids)>1 else [],
                slot_relations=links, factor_paths=sorted(paths), time_truth=truth if ids else None,
                render_source=source)
    if not ids:
        row.update(negative_id=negative['id'],negative_layer=negative['layer'],negative_hint=negative['hint'])
    from scripts.routing_direction import bind
    bind(PHYSICS,row)
    check_row(PHYSICS,row)
    row['expression_plan'] = surface_plan(index, row)
    row['factor_paths'] = sorted(set(row['factor_paths']) | set(row['expression_plan']['路径']))
    if not offline:
        verify(index, row, rendered)
        from scripts.routing_roles import label_roles
        row["tokens"] = label_roles(row, BIO_TYPES)
    return row


def build(cloud=True):
    # Offline checks use unrendered plans only. Export requires validated model output.
    staged = json.loads(cache_path().read_text(encoding='utf8')) if cloud else {}
    model = load_config()['llm']['generator_model'] if cloud else '未渲染的质检计划'
    data = [package(i,p,staged[str(i)] if cloud else p[2],model) for i,p in enumerate(plans())]
    refs=[str(r['首轮输入']) for f in sorted((ROOT/'runs').glob('batch_*/session_inputs.jsonl')) for r in rows(f)]
    if not refs or len(data)!=50 or len({r['text'] for r in data}) != len(data):
        raise ValueError('评测隔离参照或样本数异常')
    if cloud:
        checks = isolate(data,refs)
    else:
        checks = dict(reference_count=len(refs), checked=False)
    bundle = dict(version=2,stage='待验收',model=model,tokenizer='词典最长匹配',samples=data,
                  isolation=checks,rules=RULES,quality=audit_batch(data))
    return bundle


def export(bundle):
    rules = engine()
    for row in bundle["samples"]:
        check_row(rules,row)
    model = load_config()['llm']['generator_model']
    if bundle['model'] != model or any(row['render_source'] != model for row in bundle['samples']):
        raise ValueError('正式训练集只允许百炼渲染样本')
    if bundle != build(cloud=True):
        raise ValueError('训练集与本次已校验渲染不一致')
    OUT.mkdir(parents=True,exist_ok=True)
    dest=OUT/'network.json'
    if dest.exists() and len(json.loads(dest.read_text(encoding='utf8'))['samples'])>len(bundle['samples']):
        raise ValueError('禁止单批重建覆盖增量历史')
    if dest.exists() and json.loads(dest.read_text(encoding='utf8')).get('version')!=2:
        raise ValueError('请先归档旧版')
    print('训练批次',publish_snapshot(OUT,bundle))


if __name__=='__main__':
    if '--resume' in sys.argv:
        complete_cloud()
    elif '--render' in sys.argv:
        complete_cloud(fresh=True)
    if '--build' in sys.argv:
        export(build(cloud=True))

