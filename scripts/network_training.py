"""Generate the active training cohort. Legacy cohorts are read only."""
import json
import re
from collections import Counter
from itertools import combinations, product
from random import Random
from scripts.intent_training import (ROOT, OUT, WORK, TAG, MARK, CLOCKS, BusinessRuleEngine,
    load_config, load, rows, annotate, tokenize, distance, isolate, DashScopeClient)
from src.pipeline.intent_constraints import catalogue

SPEC=load(ROOT/'素材库/业务与应用/网侧意图训练.json')
DOMAINS=list(SPEC['场景'])
RULES={d:s['规则'] for d,s in SPEC['场景'].items()}
RULES['域外']='明确表达域外需求，不添加网络保障或网内智能助手请求。'
PARAMS=SPEC['参数']
BUSINESS={k:v for s in SPEC['场景'].values() for k,v in s['业务'].items()}
STYLES=['直接请求','委婉请求','只问不办','先说条件','口语短句','补充要求']
TIME={'开始时间','日期','周期','持续时长'}
OOD=[
('话费账单','查询','上月的通话扣费明细'),('增值服务','退订','彩铃服务'),('出行天气','查查','南京周末的天气'),
('酒店预订','订','一间靠近车站的双床房'),('周边餐饮','推荐','附近的面馆'),('快递物流','查一下','包裹到哪了'),
('理财咨询','介绍','定期存款和活期存款的区别'),('写作','写','一封会议邀请函'),('生活缴费','缴纳','这个月的水费'),
('电影购票','买','两张电影票'),('旅游计划','规划','杭州两天的行程'),('常识问答','解释','潮汐形成的原因'),
('宽带报修','报修','家里的光猫'),('路由器设置','修改','家里路由器的密码'),('补换卡','补办','丢失的电话卡'),
('携号转网','办理','携号转网'),('设备维修','更换','摔坏的手机屏幕'),('国际漫游','开通','国际漫游'),
('亲情网','添加','亲情网成员'),('宽带移机','预约','宽带移机'),('电视故障','检修','电视机顶盒'),
('号码过户','办理','手机号过户'),('企业专线','报修','公司的宽带专线'),('物联卡','续费','物联网卡')]


def strata():
    for n in (1,2):
        for j in range(16):
            for d in range(3):
                yield (d,)*n,j
    for j in range(12):
        for ds in (*combinations(range(3),2),(0,1,2)):
            yield ds,j


def plans(*, seed=409, schedule=None):
    rng=Random(seed)
    history=[]
    used=Counter()
    for idx,(ds,j) in enumerate(strata() if schedule is None else schedule):
        names=[SPEC['场景'][DOMAINS[d]]['业务'] for d in ds]
        n=len(ds)
        if schedule is None:  # Preserve the archived batch exactly.
            pattern=STYLES[j%len(STYLES)]
            shared=n>1 and j%2==0
            day='周期' if j%4==3 else '日期'
        else:
            pattern,shared,day=j
        date=rng.choice(['每天','每周三','每周五'] if day=='周期' else ['明天','后天','周五','下周一'])
        choices=[]
        for group in product(*names):
            if len(set(group))<n:
                continue
            if '策略恢复' in group and n>1:
                continue
            if '网络恢复回切' in group and '弱网本地接管' in group:
                continue
            if '白名单保护' in group and '关键消息可达' in group:
                continue
            if shared and '低电量触发' in group and '息屏信令节能' in group:
                continue
            features={pattern,day,*group,*(DOMAINS[d] for d in ds),'共享时间' if shared else '分别指定'}
            value=min((distance(features,s) for s in history),default=1) if schedule is None else 1
            choices.append((value-.04*sum(used[g] for g in group),rng.random(),group,features))
        _,_,group,features=max(choices)
        history.append(features)
        owners=''.join(str(i+1) for i in range(n))
        clocks=sorted(rng.sample(list(CLOCKS),n),key=CLOCKS.get)
        prefix=f'[{day}{owners}:{date}]'
        if shared:
            prefix+=f'[开始时间{owners}:{clocks[0]}]起，以下要求同时生效：'
        elif n>1:
            prefix+='有'+('两' if n==2 else '三')+'件事：'
        parts=[]
        bindings=[]
        vals=set()
        for i,(scene,d) in enumerate(zip(group,ds),1):
            phrase,*options=BUSINESS[scene]
            phrase=phrase.replace(':',str(i)+':')
            if ds==(2,2):
                device=('主力手机','备用手机')[i-1]
                phrase=phrase.replace(':手机]',f':{device}]')
            used[scene]+=1
            typ=min(options,key=lambda x:used[scene,x])
            used[scene,typ]+=1
            left,*values=PARAMS[typ]
            v=min((v for v in values if v not in vals),key=lambda x:used[typ,x])
            vals.add(v)
            used[typ,v]+=1
            start='' if shared else f'[开始时间{i}:{clocks[i-1]}]起，'
            parts.append(start+phrase+'，'+left+f'[{typ}{i}:{v}]')
            bindings.append(dict(domain=DOMAINS[d],scene=scene))
        intro=['请帮我安排，','能帮忙这样安排吗？','我只咨询，先不要执行，','有个要求，','麻烦啦，','我想提前约一下，'][STYLES.index(pattern)]
        sentence=intro+prefix+'；另外，'.join(parts)+('？' if pattern=='只问不办' else '。')
        yield (pattern,['咨询' if pattern=='只问不办' else '新建']*n,
               ['独立并列','共享槽位'] if n>1 else [],sentence,{},TAG.sub(lambda m:'['+m[3]+']',sentence)),bindings
    if schedule is not None:
        return
    for i,(topic,action,obj) in enumerate(OOD):
        sentence=f'能不能帮我[操作1:{action}][对象1:{obj}]？'
        yield ('通用域外请求' if i<12 else '相邻业务越界',['拒识'],[],sentence,{},TAG.sub(lambda m:'['+m[3]+']',sentence)),[dict(domain='域外',scene=topic)]


SYSTEM="""你负责口语化改写中文用户请求，返回同键JSON对象，每个值为一句用户原话。每项独立。方括号是锁定的槽位，必须逐字保留，顺序和次数不变。只改写括号外的表达。可以变换开头、语气、连接和标点，避免统一套话。时间指策略开始生效的时间，条件是生效后的触发条件。多个事项的归属不能互换，共享时间须明确。只问不办必须明确说只咨询不执行，其他是请求办理。授权范围、触发条件、消息可达性不能改变。不要添加数字、业务、实施方案或承诺。不要输出意图名称、说明或编号。"""


def generate():
    requests={str(i):dict(原句=p[-1],风格=p[0],约束=list(dict.fromkeys(RULES[b['domain']] for b in bs))) for i,(p,bs) in enumerate(plans())}
    render(requests, WORK/'network_render.json')


def render(requests, output_path):
    cfg=load_config()['llm']
    WORK.mkdir(exist_ok=True,parents=True)
    client=DashScopeClient(dict(cfg,concurrency=4),WORK)
    output={}
    for attempt,size in enumerate([4,2,1]):
        pending=[k for k in requests if k not in output]
        if not pending:break
        packs=[{k:requests[k] for k in pending[i:i+size]} for i in range(0,len(pending),size)]
        for offset in range(0,len(packs),8):
            chunk=packs[offset:offset+8]
            replies=client.batch_call_json([dict(model=cfg['generator_model'],system=SYSTEM,user=json.dumps(pack,ensure_ascii=False),
                    temperature=.65,max_tokens=420*len(pack),bypass_cache=bool(attempt)) for pack in chunk])
            for pack,reply in zip(chunk,replies,strict=True):
                for k in pack:
                    text=reply.get(k)
                    if isinstance(text,str) and MARK.findall(text)==MARK.findall(requests[k]['原句']):
                        output[k]=text
            output_path.write_text(json.dumps(output,ensure_ascii=False,indent=2),encoding='utf8')
            print(len(output),len(requests),flush=True)
    if len(output)!=len(requests):
        raise ValueError(set(requests)-output.keys())


def normalized(value):
    if value in CLOCKS:
        return CLOCKS[value]
    if value in ('明天','后天','下周一','周五','每天','每周三','每周五'):
        return {'明天':'+1天','后天':'+2天','下周一':'下周一','周五':'星期五','每天':'每天','每周三':'每周三','每周五':'每周五'}[value]
    if value=='降到20%或以下':
        return '≤20%'
    if value.startswith('最多比平时晚'):
        return '增量≤'+value.removeprefix('最多比平时晚').replace('秒','s')
    if re.match('至少|不超过|小于',value):
        return (value.replace('至少','≥').replace('不超过','≤').replace('小于','<')
                .replace('毫秒','ms').replace('半秒','500ms').replace('秒','s'))
    return value


def package(idx,p,bindings,text,apps):
    if MARK.findall(text)!=MARK.findall(p[-1]):
        raise ValueError('槽位顺序或取值变化')
    text=re.sub(r'^先[说讲](?:一下|下)?(?:触发)?条件[啊哈]?[，：]','',text)
    text=text.replace('做个[保流畅]','[保流畅]').replace('做[保流畅]','[保流畅]')
    if re.search('权益营销|提速包|流量包|云电脑|[0-9]|注意是|网内智能服务',MARK.sub('',text)):
        raise ValueError('出现计划外业务、数字或提示词')
    if p[0]=='只问不办' and not re.search('别执行|不执行|不要执行|不办理|咨询|不用办|先别|不操作',text):
        raise ValueError('咨询边界不清')
    if p[1]==['拒识']:
        r=annotate(p,text,apps)
        r['intents'][0].update(bindings[0])
    else:
        r=annotate(p,text,apps,bindings)
    vocabulary='下周一 每周三 每周五 周五 工作群 主力 备用 手机 智能 眼镜 耳机 网侧 网内 语音 识别 实时 字幕 会议 录音 摘要 授权 本人 账号 运营商 边缘 模型 小模型 大模型 网络 恢复 接管 接替 切回 本地 助手 对话 上下文 延迟 翻译 推理 电量 充电器 联网 省电 后台 唤醒 信令 白名单 非必要 非关键 息屏 消息 提醒 延后 关键 来电 同步 设备 非必要 开启 接入 退出 模式 列入 终端 毫秒 不超过 至少'.split()
    r['tokens']=tokenize(r['text'],r['slots'],set(apps)|set(vocabulary))
    for s in r['slots']:
        kind=s['type']
        s['group']='时间' if kind in TIME else '体验参数' if kind in PARAMS else '业务与应用'
        if kind!='应用':
            s['normalized']=normalized(s['value'])
    for intent in r['intents']:
        own=[s for s in r['slots'] if intent['id'] in s['owners']]
        fields={s['type']:s['value'] for s in own}
        intent['slot_groups']={g:[s['id'] for s in own if s['group']==g] for g in ('业务与应用','时间','体验参数')}
        intent['evidence']={s['type']:s['value'] for s in own if s['group']=='业务与应用'}
        if intent['domain']=='域外':
            continue
        scene=intent['scene']
        template,*choices=SPEC['场景'][intent['domain']]['业务'][scene]
        if [b['domain'] for b in bindings]==[DOMAINS[2]]*2:
            device=('主力手机','备用手机')[intent['id']-1]
            template=template.replace('[终端:手机]',f'[终端:{device}]')
        if not all(fields.get(k)==v for k,v in re.findall(r'\[([^:]+):([^\]]+)\]',template)):
            raise ValueError('缺少业务要素')
        if '开始时间' not in fields or len(set(fields)&{'日期','周期'})!=1:
            raise ValueError('时间归属不完整')
        metrics=set(fields)&PARAMS.keys()
        if len(metrics)!=1 or not metrics.issubset(choices):
            raise ValueError('业务与体验参数不匹配')
        if scene=='授权跨端记忆共享' and not re.search('授权|允许|同意',text):
            raise ValueError('缺少授权')
    ds=list(dict.fromkeys(i['domain'] for i in r['intents']))
    shape=('域外拒识' if ds==['域外'] else '多场景多意图' if len(ds)>1 else
           '单场景多意图' if r['intent_count']>1 else '单场景单意图')
    return dict(id=f'network-{idx+1:03}',structure=shape,domains=ds,expression=p[0],**r)


def build():
    cfg=load_config()
    apps=BusinessRuleEngine(cfg['business_rules']).apps
    raw=load(WORK/'network_render.json')
    data=[]
    errors=[]
    for idx,(p,b) in enumerate(plans()):
        try:
            data.append(package(idx,p,b,raw[str(idx)],apps))
        except ValueError as e:
            errors.append((idx,str(e),raw[str(idx)]))
    if errors:
        raise ValueError(errors)
    refs=[str(r['首轮输入']) for f in sorted((ROOT/'runs').glob('batch_*/session_inputs.jsonl')) for r in rows(f)]
    if not refs:raise ValueError('评测集参照为空')
    check=isolate(data,refs)
    previous=[r['text'] for name in ('train.jsonl','slots.jsonl') for r in rows(OUT/name)]
    check['previous_max']=isolate(data,previous)['max_similarity']['评测集']
    bundle=dict(split='train',model=cfg['llm']['generator_model'],tokenizer='业务词典最长匹配',
                isolation=check,samples=data,rules=RULES,scope=SPEC['口径'])
    for name,value in [('network.json',json.dumps(bundle,ensure_ascii=False,indent=2)),
                       ('network.jsonl',''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in data))]:
        tmp=OUT/(name+'.tmp')
        tmp.write_text(value,encoding='utf8')
        tmp.replace(OUT/name)
    print(check,Counter(r['structure'] for r in data))


if __name__=='__main__':
    # Normal runs always advance from the archived cohort without replacing it.
    from scripts.network_increment import main
    main()
