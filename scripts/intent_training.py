"""Independent intent training pilot. Run python -m scripts.intent_training."""
import json
import re
from collections import Counter
from pathlib import Path

from scripts.rebuild_bench import ROOT, load_config, BusinessRuleEngine, load, rows
from src.pipeline.llm_client import DashScopeClient

WORK = ROOT / ".cache" / "intent-training"
OUT = ROOT / "data" / "intent_training"
# Bracketed surfaces are immutable. Owner numbers refer to intent instances in order.
PATTERNS = [
 ("共享日期", "新建 新建", "独立并列 共享槽位", "[日期12:D][开始时间1:T]给[应用1:A][操作1:开保障]，另一个是[开始时间2:U]给[应用2:B][操作2:开保障]。"),
 ("同一时间", "新建 新建", "独立并列 共享槽位", "[日期12:D][开始时间12:T]，[应用1:A]和[应用2:B]都[操作12:开保障]。"),
 ("分别指定", "新建 新建", "独立并列", "[日期1:D][开始时间1:T]给[应用1:A][操作1:开保障]，再给[应用2:B][操作2:预约保障]，时间是[日期2:后天][开始时间2:U]。"),
 ("先后办理", "撤销 新建", "顺序依赖", "先[操作1:取消][应用1:A]的保障，再给[应用2:B][操作2:预约保障]，定在[日期2:D][开始时间2:T]。"),
 ("先查后办", "查询 新建", "条件依赖 共享槽位", "先[操作1:查一下][应用12:A][日期12:D][开始时间12:T]有没预约，如果没有就[操作2:新建保障]。"),
 ("二选一", "新建 新建", "冲突互斥", "要么给[应用1:A][操作1:开保障]，要么给[应用2:B][操作2:开保障]，只能选一个。"),
 ("改口换应用", "新建 新建", "纠正替换", "给[应用1:A][操作1:开保障]，不对，改成给[应用2:B][操作2:开保障]。"),
 ("保留另一项", "修改 保持不变", "否定保护", "把[应用1:A]的保障[操作1:改到][日期1:D][开始时间1:T]，[应用2:B]的[操作2:别动]。"),
 ("沿用前项", "新建 新建", "指代依赖", "给[应用1:A][操作1:预约保障]，定在[日期1:D][开始时间1:T]，[应用2:B][操作2:也照这个时间安排]。"),
 ("多业务", "新建 撤销 查询", "独立并列", "给[应用1:A][操作1:预约保障]，时间是[日期1:D][开始时间1:T]，另外[操作2:取消][应用2:B]的保障，还要[操作3:查一下][应用3:C]的预约。"),
 ("口语直述", "新建", "", "[日期1:D][开始时间1:T]在[地点1:东区报告厅]给[应用1:A][操作1:开保障]，持续[时长1:H]。"),
 ("只问不办", "咨询", "", "[应用1:A]的网络保障[操作1:支持]时延不超过[时延上限1:L]吗？只咨询，别办理。"),
 ("时间省略", "新建", "", "帮我给[应用1:A][操作1:安排网络保障]。"),
 ("时间倒装", "修改", "", "[应用1:A]的预约帮我[操作1:改到][日期1:D][开始时间1:T]。"),
 ("查询安排", "查询", "", "[日期1:D]的[应用1:A]保障安排帮我[操作1:查一下]。"),
 ("撤销预约", "撤销", "", "我想[操作1:撤销][日期1:D][开始时间1:T]那场[应用1:A]的保障。"),
 ("域外请求", "拒识", "", "能帮我[操作1:预订][对象1:X]吗？"),
 ("限定画质", "新建", "", "用[应用1:A][业务1:开会]时帮我[操作1:开保障]，画质要[画质1:720P]，时延不超过[时延上限1:L]。"),
]
TAG = re.compile(r'\[([^\d:]+)(\d+):([^\]]+)\]')
APPS = ['tencentmeeting','douyin_live','youku_vod','wangzherongyao_game','weixin_voip',
        'dingtalk_meeting','huya_live','bilibili_vod','tencent_start_cloudgame','baidupan_file','sanjiaozhouxingdong_game']
SCENES = dict(meeting="视频会议",video="视频点播",openlive="直播",game="手机游戏",cloudgame="云游戏",voip="音视频通话",download="文件传输")
CLOCKS = {'上午八点半':'08:30','上午十点一刻':'10:15','早上七点':'07:00','上午十一点':'11:00',
          '晚上七点半':'19:30','下午三点':'15:00','傍晚六点':'18:00','晚上八点一刻':'20:15'}
def plans():
    apps = BusinessRuleEngine(load_config()['business_rules']).apps
    tree = load(ROOT/'因子树/因子树.json')
    dims = {n['名称']:{x['名称'] for x in n['子项']} for n in tree['维度']}
    assert '业务与应用' in dims['场景任务'] and '信息呈现' in dims['意图表达']
    for i in range(2*len(PATTERNS)):
        j, k = divmod(i,len(PATTERNS))
        name, labels, rel, template = PATTERNS[k]
        ix = (k+5*j)%len(APPS)
        ids = [APPS[(ix+q)%len(APPS)] for q in (0,3,7)]
        if name=='限定画质': ids[0]=APPS[j*5]
        values = {key:apps[a]['cn'] for key,a in zip('ABC',ids)}
        values.update(D=['明天','周五'][j],T=list(CLOCKS)[i%4],U=list(CLOCKS)[4+i%4],
                      L=['50毫秒','40ms'][j],H=['一个半小时','45分钟'][j],X=['鲜花礼盒','高铁票'][j])
        source = TAG.sub(lambda m:'['+values.get(m[3],m[3])+']',template)
        yield name, labels.split(), rel.split(), template, values, source

SYSTEM = """将每个独立中文请求改写成自然、多样的口语。返回同键JSON对象，每个值是单个字符串。原样保留所有方括号及其中的词，顺序和次数不变。不要重复括号内的内容。保持每项操作和所属时间、应用、条件、否定、纠错、并列关系完全一致。不要补充任何业务、时间、地点、参数或动作。可以变换语气、句式和连接词。"""
def features(plan,apps):
    name, labels, rel, template, values, _ = plan
    by_cn = {x['cn']:x['business_id'] for x in apps.values()}
    traits = {'结构='+name,'数量='+str(len(labels))}
    traits.update('关系='+r for r in rel)
    for typ,owners,key in TAG.findall(template):
        traits.add('槽位='+typ)
        for owner in owners:
            label=labels[int(owner)-1]
            traits.add('操作='+label)
            if typ=='应用':
                app=values[key]
                traits.update(['场景='+by_cn[app],'应用='+app,'业务操作='+by_cn[app]+'/'+label])
    return traits


def distance(a,b):
    return 1-len(a&b)/len(a|b)


def expand(base,apps):
    import random
    rng=random.Random(20261228)
    used=[features(p,apps) for p in base]
    pool={}
    for i in range(18):
        name,labels,rel,template,_,_=base[i]
        for _ in range(80):
            values=base[i+18*rng.randrange(2)][4].copy()
            for key,app in zip('ABC',rng.sample(APPS,3)):
                values[key]=apps[app]['cn']
            if name=='限定画质':
                continue
            if name=='域外请求':
                continue
            source=TAG.sub(lambda m:'['+values.get(m[3],m[3])+']',template)
            p=(name,labels,rel,template,values,source)
            fs=frozenset(features(p,apps))
            if fs not in used:
                pool.setdefault(fs,p)
    candidates=list(pool)
    rng.shuffle(candidates)
    def compare(order):
        seen=used.copy()
        scores=[]
        for fs in order:
            scores.append(min(distance(fs,s) for s in seen))
            seen.append(fs)
        return dict(mean=round(sum(scores)/len(scores),4),minimum=round(min(scores),4),
                    business_ops=len({v for s in seen for v in s if v.startswith('业务操作=')}))
    control=[]
    cap=Counter()
    for f in candidates:
        name=pool[f][0]
        if cap[name]<3:
            control.append(f)
            cap[name]+=1
        if len(control)==36:
            break
    baseline=compare(control)
    nearest={f:min(distance(f,s) for s in used) for f in candidates}
    chosen=[]
    counts=Counter()
    while len(chosen)<36:
        pick=max((f for f in nearest if counts[pool[f][0]]<3),key=nearest.get)
        counts[pool[pick][0]]+=1
        chosen.append(pick)
        del nearest[pick]
        for f in nearest:
            nearest[f]=min(nearest[f],distance(f,pick))
    return [pool[f] for f in chosen],dict(candidates=len(pool),baseline=baseline,selected=compare(chosen))


def extend():
    cfg=load_config()
    apps=BusinessRuleEngine(cfg['business_rules']).apps
    extra,stats=expand(list(plans()),apps)
    print(stats)
    render(extra,36,'extra.json')

def render(items=None,offset=0,filename='render.json',*,bindings=None,previous=None):
    from scripts.intent_elements import RULES, instruction
    cfg = load_config()['llm']
    WORK.mkdir(exist_ok=True,parents=True)
    client = DashScopeClient(dict(cfg,concurrency=3),WORK)
    pending = {str(i):p for i,p in enumerate(items or plans(),offset)}
    result = dict(previous or {})
    src = {k:p[-1] for k,p in pending.items() if k not in result}
    def packet(k):
        rule=instruction(bindings[k]) if bindings else RULES['域外' if '拒识' in pending[k][1] else '意图生成体验保障']
        return dict(原句=src[k],必须表达=rule,表达形式=pending[k][0])
    request={k:packet(k) for k in src}
    system=SYSTEM+'每项输入含原句和约束，只输出改写后的原句。不能输出说明。每项意图独立满足约束，不得借用其他意图的条件。时间前置时日期必须在句首。'
    packs = [dict(list(request.items())[i:i+6]) for i in range(0,len(request),6)]
    for pack,resp in zip(packs,client.batch_call_json([
        dict(model=cfg['generator_model'],system=system,user=json.dumps(p,ensure_ascii=False),
             max_tokens=1300,temperature=.72) for p in packs]),strict=True):
        for key in pack:
            result[key]=resp.get(key,'')
    for attempt in range(2):
        invalid=[k for k,v in result.items() if k in src and (not isinstance(v,str) or
                 Counter(MARK.findall(v))!=Counter(MARK.findall(src[k])))]
        if not invalid:
            break
        retries=client.batch_call_json([
            dict(model=cfg['generator_model'],system=system+'确保方括号内所有内容逐字照抄，尤其是操作词。',
                 user=json.dumps({k:packet(k)},ensure_ascii=False),max_tokens=500,temperature=.3,bypass_cache=True)
            for k in invalid])
        for k,r in zip(invalid,retries,strict=True):
            result[k]=r.get(k,'')
    (WORK/filename).write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')
    print(cfg['generator_model'],len(result))


MARK = re.compile(r'\[([^\[\]]+)\]')
WORDS = """云电脑 算力 旧笔记本 显存 不够 内存 不足 平板 轻薄本 旧电脑 办公 跑不动 带不动 大型 制图 软件 三维 建模 工程 设计 借用 运行
明天 后天 周五 上午 下午 晚上 早上 傍晚 八点半 十点 一刻 七点 七点半 十一点 三点 六点
开保障 开会 网络 保障 安排 预约 取消 新建 改到 别动 支持 查一下 预订 撤销 也 照 这个 时间
东区 报告厅 一个半 小时 分钟 毫秒 高铁票 鲜花 礼盒 另外 然后 要么 只能 一个 再给
帮我 先给 麻烦 时延 不超过 别超过 画质 咨询 办理 时候 不对 改成 要是 有没有 没有 那个 那场
持续 定在 只要 问问 能不能""".split()


def annotate(plan, marked, apps, bindings=None):
    name, labels, rel, template, values, _ = plan
    pool = {}
    for typ, owners, key in TAG.findall(template):
        pool.setdefault(values.get(key,key),[]).append((typ,list(map(int,owners))))
    if not marked or Counter(MARK.findall(marked)) != Counter({x:len(v) for x,v in pool.items()}):
        raise ValueError(f'{name} 槽位增删或改写')
    def groups(sentence):
        from itertools import groupby
        owners = (pool[v][0][1] for v in MARK.findall(sentence) if len(pool[v]) == 1)
        return [owner for owner,_ in groupby(owners)]
    if groups(marked) != groups(plan[-1]):
        raise ValueError(f'{name} 业务或时间顺序改变，需复核归属')
    clean = MARK.sub('',marked)
    if '[' in clean or ']' in clean or any(v in clean for v in pool):
        raise ValueError(f'{name} 未标注重复')
    intents = [dict(id=i,label=label,slots=[],scene='域外' if label=='拒识' else '') for i,label in enumerate(labels,1)]
    app_codes = {v['cn']:k for k,v in apps.items()}
    normalized = {**CLOCKS, **app_codes, '明天':'+1天','后天':'+2天','周五':'星期五',
                  '一个半小时':'90分钟','50毫秒':'50ms','720P':'720p'}
    text = ''
    slots = []
    pos = 0
    for m in MARK.finditer(marked):
        text += marked[pos:m.start()]
        val = m[1]
        typ, owners = pool[val].pop(0)
        sid = len(slots)+1
        slots.append(dict(id=sid,type=typ,value=val,start=len(text),end=len(text)+len(val),
                          normalized=normalized.get(val,val),owners=owners))
        for owner in owners:
            intent = intents[owner-1]
            intent['slots'].append(sid)
            if typ=='应用':
                intent['scene']=SCENES[apps[app_codes[val]]['business_id']]
        text += val
        pos=m.end()
    text += marked[pos:]
    if bindings:
        for intent,binding in zip(intents,bindings,strict=True):
            if intent['scene'] and intent['scene']!=binding['scene']:
                raise ValueError('应用业务与规划不符')
            intent.update(binding)
    if not all(i['scene'] for i in intents):
        raise ValueError('缺少业务绑定')
    edges = [dict(source=i,target=j,labels=rel) for i in range(1,len(labels)) for j in range(i+1,len(labels)+1)]
    if '纠正替换' in rel:
        intents[0]['status']='已被替换'
    if '指代依赖' in rel:
        intents[1]['inherited_slots']=[s['id'] for s in slots if s['type'] in ('日期','开始时间')]
    return dict(text=text,pattern=name,intent_count=len(labels),intent_labels=sorted(set(labels)),
                intents=intents,relations=edges,slots=slots,tokens=tokenize(text,slots,app_codes))


def tokenize(text, slots, app_codes):
    # The dictionary is independent of this example's gold boundaries.
    vocab = sorted(set(WORDS).union(app_codes), key=lambda w:(-len(w),w))
    tokenizer = re.compile('|'.join(map(re.escape,vocab))+r'|[0-9]+|[A-Za-z]+|[\s\S]')
    tokens=[]
    for m in tokenizer.finditer(text):
        tag, owners, sid = 'O', [], None
        for s in slots:
            if m.start()<s['end'] and m.end()>s['start']:
                if m.start()<s['start'] or m.end()>s['end']:
                    raise ValueError('分词越过槽位边界')
                tag=('B-' if m.start()==s['start'] else 'I-')+s['type']
                owners, sid=s['owners'],s['id']
        tokens.append(dict(word=m[0],start=m.start(),end=m.end(),bio=tag,owners=owners,slot_id=sid))
    return tokens


def grams(text):
    t = re.sub(r'[\W_]','',text.lower())
    return {t[i:i+2] for i in range(len(t)-1)} or {t}


def isolate(data, refs, threshold=.80):
    lookup = {}
    for group, texts in [('评测集',refs),('训练集内部',[r['text'] for r in data])]:
        highest=0
        history=[grams(x) for x in texts] if group=='评测集' else []
        for row in data:
            a=grams(row['text'])
            score=max((len(a&b)/len(a|b) for b in history),default=0)
            if score>=threshold:
                raise ValueError(f"{group} 与 {row['id']} 字面相似度 {score:.3f}")
            highest=max(highest,score)
            if group!='评测集':
                history.append(a)
        lookup[group]=round(highest,4)
    return dict(reference_count=len(refs),threshold=threshold,max_similarity=lookup)


def build():
    from scripts.intent_elements import evidence, RULES
    cfg=load_config()
    apps=BusinessRuleEngine(cfg['business_rules']).apps
    result=load(WORK/'render.json')
    extra,stats=expand(list(plans()),apps)
    result.update(load(WORK/'extra.json'))
    data=[dict(id=f'train-{i+1:03}',**annotate(p,result[str(i)],apps)) for i,p in enumerate(list(plans())+extra)]
    refs=[r for f in sorted((ROOT/'runs').glob('batch_*/session_inputs.jsonl')) for r in rows(f)]
    if not refs or len({(r['故事线'],r['会话']) for r in refs})!=len(refs):
        raise ValueError('评测索引缺失或重复')
    for item,p in zip(data,list(plans())+extra,strict=True):
        item['factors']=sorted(features(p,apps))
    from scripts.intent_domains import DOMAINS, plan_extension
    for row in data:
        for intent in row['intents']:
            intent['domain']='域外' if intent['label']=='拒识' else DOMAINS[0]
    rendered=load(WORK/'domains2.json')
    for i,(plan,bindings,factors) in enumerate(plan_extension(pilot=True),72):
        marked=rendered[str(i)]
        # Make the scope of a shared date or non-execution instruction explicit.
        if plan[0]=='时间前置' and len(bindings)>1:
            day=MARK.findall(plan[-1])[0]
            if not marked.startswith('['+day+']'):
                raise ValueError('时间前置样本需复核')
            marked='['+day+']'+{2:'这两件事都要办，',3:'这三件事都要办，'}[len(bindings)]+marked[len(day)+2:]
        if plan[0]=='只问不办' and len(bindings)>1:
            if not any(x in marked for x in ('别执行','不用办','先别开','先别动','只是咨询','我就是问问')):
                marked=marked.rstrip('？。')+'？这些都只咨询，不用办理。'
        row=annotate(plan,marked,apps,bindings)
        data.append(dict(id=f'train-{i+1:03}',factors=factors,**row))
    previous=load(OUT/'pilot.json') if (OUT/'pilot.json').exists() else {}
    original={r['id']:r['text'] for r in previous.get('samples',[]) if '用云电脑打开制图软件' in r['text']}
    original.update(previous.get('before_cloud',{}))
    for row in data:
        for intent in row['intents']:
            intent['evidence']=evidence(intent,row['slots'],row['text'])
        ds=list(dict.fromkeys(i['domain'] for i in row['intents']))
        row['domains']=ds
        row['structure']=('域外拒识' if ds==['域外'] else '多场景多意图' if len(ds)>1
                          else '单场景单意图' if row['intent_count']==1 else '单场景多意图')
        row['expression']=row['pattern']
        row['factors']=sorted(set(row['factors'])|{'一级场景='+x for x in ds})
    check=isolate(data,[str(r['首轮输入']) for r in refs])
    bundle=dict(split='train',model=cfg['llm']['generator_model'],tokenizer='业务词典最长匹配',
                isolation=check,planning=stats,samples=data,rules=RULES,before_cloud=original)
    OUT.mkdir(exist_ok=True,parents=True)
    for filename,content in [('pilot.json',json.dumps(bundle,ensure_ascii=False,indent=2)),
                             ('train.jsonl',''.join(json.dumps(d,ensure_ascii=False)+'\n' for d in data))]:
        tmp=OUT/(filename+'.tmp')
        tmp.write_text(content,encoding='utf8')
        tmp.replace(OUT/filename)
    print(check,Counter(r['intent_count'] for r in data))


def render_domains(previous=None):
    from scripts.intent_domains import plan_extension
    candidates=list(plan_extension(pilot=True))
    render([p for p,_,_ in candidates],72,'domains2.json',
           bindings={str(i):b for i,(_,b,_) in enumerate(candidates,72)},previous=previous)


if __name__=='__main__':
    render()
    extend()
    render_domains()
    build()
