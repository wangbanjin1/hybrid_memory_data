"""Independent semantic training set. Generate plans before any language rendering."""
import hashlib
import json
import re
import sys
from itertools import combinations, product
from random import Random

from scripts.network_training import (ROOT, WORK, DOMAINS, RULES, SPEC, MARK,
                                      tokenize, load_config, isolate, rows)
from src.pipeline.stock_factors import PATHS
from scripts.training_time import TREE, SHAPES, tagged_time, time_truth

OUT = ROOT / 'data/intent_training'
LIB = ROOT / '素材库'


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


def plans():
    for entry in MATERIAL:
        validate_material(*entry)
    rng = Random(1236)
    groups = [[i for i,m in enumerate(MATERIAL) if m[0]==d] for d in range(3)]
    pairs = [list(combinations(g,2)) for g in groups]
    cross = [list(product(a,b)) for a,b in combinations(groups,2)]
    for pool in pairs+cross+groups:
        rng.shuffle(pool)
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
        time = tagged_time(time_shape, rng)
        clauses = [MATERIAL[j][2] for j in indexes]
        style = STYLES[(k+shape+k//6)%len(STYLES)]
        if not time and style == '先说时间':
            style = '直接请求'
        lead = '只咨询，先别执行。' if style=='只问不办' else ''
        def marked(phrase):
            return '[' + SLOT.sub(lambda m: m[1].split('|')[1], phrase) + ']'
        sentence = lead + (marked(time)+'，' if time else '') + '；另外，'.join(map(marked, clauses)) + '。'
        yield indexes, style, sentence, time, clauses
    for phrase in EXPRESSION['域外请求']:
        yield [],'域外拒识','['+phrase+']。','',[]


def requests():
    return {str(i):dict(原句=p[2],风格=p[1],约束=[RULES[DOMAINS[MATERIAL[j][0]]] for j in p[0]] or [RULES['域外']])
            for i,p in enumerate(plans())}


def restore_markers(value, raw):
    """Restore annotation delimiters only when every locked phrase is intact."""
    if isinstance(value, list) and all(isinstance(v, str) for v in value):
        value = ''.join(value)
    if not isinstance(value, str):
        raise ValueError('返回格式错误')
    text = re.sub(r'[\[\]【】]', '', value)
    cursor = 0
    result = []
    for phrase in MARK.findall(raw):
        start = text.find(phrase, cursor)
        if start < 0:
            raise ValueError('语义片段被改动')
        result.extend([text[cursor:start], '[', phrase, ']'])
        cursor = start + len(phrase)
    return ''.join(result) + text[cursor:]


def cache_path():
    payload = json.dumps([load_config()['llm']['generator_model'], requests()], ensure_ascii=False)
    return WORK / ('semantic_' + hashlib.sha256(payload.encode()).hexdigest()[:20] + '.json')


def complete_cloud(*, fresh=False):
    """Resume a partial cohort, keeping every accepted model rendering intact."""
    from scripts.network_training import DashScopeClient
    cfg = load_config()['llm']
    model = cfg['generator_model']
    WORK.mkdir(parents=True, exist_ok=True)
    cache = cache_path()
    prior = {r['text'] for r in rows(OUT/'network.jsonl')} if (OUT/'network.jsonl').exists() else set()
    staged = json.loads(cache.read_text(encoding='utf8')) if not fresh and cache.exists() else {}
    plan_list = list(plans())
    accepted = {}

    def validate_new(i, text, *, resumed=False):
        row = package(i,plan_list[i],text,model)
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
    jobs = requests()
    prompt = ('请逐条改写成通顺自然的中文用户请求。原样保留【】内文字以及【】本身。不要改变片段顺序、不要删掉括号。'
              '原话中有只咨询的必须保留“先别执行”，其余代表希望办理。用不同的自然口语和衔接方式，避免重复。'
              '不增删任何时间信息；没写时间就保持没写。不要把两个意图改成先后执行。不要引入额外信息。只写用户请求，域外请求只在开头添加“你好，”或“麻烦你，”等礼貌用语，严禁回答或附加办理条件。按给定风格调整语气，不输出风格名。返回同键JSON对象，值是字符串。')
    for size in (4,2,1,1):
        pending = [k for k in jobs if k not in accepted]
        if not pending:
            break
        packs = [{k:dict(风格=jobs[k]['风格'], 原句=jobs[k]['原句'].replace('[','【').replace(']','】')) for k in pending[n:n+size]}
                 for n in range(0,len(pending),size)]
        for start in range(0,len(packs),4):
            batch = packs[start:start+4]
            results = client.batch_call_json([dict(model=model,system=prompt,user=json.dumps(pack,ensure_ascii=False),
                                                   temperature=.75,max_tokens=420*len(pack),bypass_cache=True)
                                              for pack in batch])
            for pack,result in zip(batch,results,strict=True):
                for k in pack:
                    try:
                        text = restore_markers(result.get(k),jobs[k]['原句'])
                        validate_new(int(k),text)
                    except ValueError as exc:
                        print(k,exc,flush=True)
                        continue
                    accepted[k] = text
            tmp = cache.with_suffix('.tmp')
            tmp.write_text(json.dumps(accepted,ensure_ascii=False,indent=2),encoding='utf8')
            tmp.replace(cache)
            print('通过',len(accepted),flush=True)
    if len(accepted)!=len(jobs):
        raise ValueError(sorted(jobs.keys()-accepted.keys()))

VOCAB = set(EXPRESSION['词典'])
SLOT_SPEC = json.loads((ROOT / 'configs/semantic_slots.json').read_text(encoding='utf8'))
BIO_TYPES = {name: spec['code'] for name, spec in SLOT_SPEC.items()}


def bio_tokens(text, slots):
    # Only the BIO vocabulary changes. Semantic slots keep their Chinese names.
    tagged = [dict(slot, type=BIO_TYPES[slot['type']]) for slot in slots]
    return tokenize(text, tagged, VOCAB)


def package(index, plan, rendered, source):
    ids, style, raw, time, clauses = plan
    if MARK.findall(rendered)!=MARK.findall(raw) or rendered.count('[')!=len(MARK.findall(raw)) or rendered.count(']')!=rendered.count('['):
        raise ValueError('语义片段被改动')
    if not ids and not re.fullmatch(r'(?:请问|请|麻烦你?|你好|能不能|想问一下|我想问问|我想知道|一下|吧|呢|呀|啊|吗|谢谢|[，。？！、,.?!\s])*', MARK.sub('',rendered)):
        raise ValueError('域外请求混入额外语义')
    consult = style=='只问不办'
    if ids and consult != bool(re.search('别办|不办|别执行|不执行|咨询|只问|不开通|先别', MARK.sub('',rendered))):
        raise ValueError('办理边界被改动')
    if re.search(r'明天|今天|后天|早上|晚上|上午|下午|小时|分钟|点钟|现在|立刻|马上|参数|应用|规则|约束|[0-9]|网络体验|不要补|别的|条件是|只改写|槽位|场景',MARK.sub('',rendered)):
        raise ValueError('语义片段外出现额外说明')
    text = rendered.replace('[','').replace(']','')
    if re.search('下下周|麻烦你这次持续|想请你到下周|麻烦你到明天', text):
        raise ValueError('时间与衔接词产生歧义')
    slots,links,intents = [],[],[]
    cursor=0
    def scan(tagged, owners):
        nonlocal cursor
        phrase=SLOT.sub(lambda m:m[1].split('|')[1],tagged)
        offset=text.index(phrase,cursor)
        cursor=offset+len(phrase)
        for m in SLOT.finditer(tagged):
            key,value,op,norm,unit,role = (m[1].split('|')+['']*4)[:6]
            norm=norm or value
            start=offset+m.start()
            offset+=len(value)-len(m[0])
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
                prefix += ' / 业务类型 / ' + SPEC['保障业务因子'][intent['scene']]
            paths.add(prefix)
    else:
        paths = {'意图表达 / 诉求主干 / 边界与语用特征 / 通用域外请求 / 是'}
    if paths - TREE:
        raise ValueError(paths - TREE)
    return dict(id=f'semantic-time-{index+1:03}',text=text,structure=shape,domains=domains,pattern=style,
                intent_count=len(ids),intent_labels=list(dict.fromkeys(i['label'] for i in intents)) or ['拒识'],
                intents=intents,slots=slots,tokens=bio_tokens(text,slots),
                relations=[dict(source=1,target=2,labels=['独立并列'] + (['共享时间'] if time else []))] if len(ids)>1 else [],
                slot_relations=links, factor_paths=sorted(paths), time_truth=truth if ids else None,
                render_source=source)


def build(cloud=True):
    # Offline checks use unrendered plans only. Export requires validated model output.
    staged = json.loads(cache_path().read_text(encoding='utf8')) if cloud else {}
    model = load_config()['llm']['generator_model'] if cloud else '未渲染的质检计划'
    data = [package(i,p,staged[str(i)] if cloud else p[2],model) for i,p in enumerate(plans())]
    refs=[str(r['首轮输入']) for f in sorted((ROOT/'runs').glob('batch_*/session_inputs.jsonl')) for r in rows(f)]
    if not refs or len(data)!=50:
        raise ValueError('评测隔离参照或样本数异常')
    checks = isolate(data,refs)
    bundle = dict(version=2,stage='待验收',model=model,tokenizer='词典最长匹配',samples=data,
                  isolation=checks,rules=RULES)
    return bundle


def export(bundle):
    model = load_config()['llm']['generator_model']
    if bundle['model'] != model or any(row['render_source'] != model for row in bundle['samples']):
        raise ValueError('正式训练集只允许百炼渲染样本')
    OUT.mkdir(parents=True,exist_ok=True)
    dest=OUT/'network.json'
    if dest.exists() and json.loads(dest.read_text(encoding='utf8')).get('version')!=2:
        raise ValueError('请先归档旧版')
    for f,content in [(OUT/'network.jsonl',''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in bundle['samples'])),
                      (dest,json.dumps(bundle,ensure_ascii=False,indent=2)+'\n')]:
        tmp=f.with_suffix(f.suffix+'.tmp')
        tmp.write_text(content,encoding='utf8')
        tmp.replace(f)


if __name__=='__main__':
    if '--resume' in sys.argv:
        complete_cloud()
    elif '--render' in sys.argv:
        complete_cloud(fresh=True)
    if '--build' in sys.argv:
        export(build(cloud=True))

