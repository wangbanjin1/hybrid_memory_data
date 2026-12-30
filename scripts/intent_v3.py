"""Pilot release: plan -> Bailian surface -> spans and semantic graph -> independent audit."""
import json, re, hashlib, sys
from collections import Counter
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
from scripts.routing_physics import engine, SCENES, DOMAIN, check
from scripts.routing_entities import ENTITIES, NEGATIVES
from scripts.routing_pool import POOL
from scripts.routing_direction import bind
from scripts.routing_increment import validate_tokens
from scripts.semantic_training import SPEC, TREE, OUT, ROOT, isolate, rows, load_config
from src.pipeline.llm_client import DashScopeClient

WORK = ROOT/'.cache/intent-training/semantic-v3-pilot'
RULES=engine()
CFG=load_config()['llm']
NET=ENTITIES['网络保障']
BIZ=list(NET)
SCENES_CN={'开直播':'直播','视频会议':'视频会议','视频通话':'音视频通话','看点播':'视频点播','手游':'手机游戏','传文件':'文件传输'}
CLOUD='算网助端(toC)'
POWER='端网意图节能'
REL={'BEFORE':'先后','SIMULTANEOUS':'同时开始','DURING':'期间执行','OVERLAP':'部分重叠','SHARE':'共享','INHERIT':'继承','DEPENDS_ON':'依赖','MUTEX':'互斥备选','PRIORITY_OVER':'优先','INDEPENDENT':'独立'}
SIGN={'BEFORE':'先','SIMULTANEOUS':'同时开始','DURING':'期间','OVERLAP':'重叠','SHARE':'都','INHERIT':'沿用','DEPENDS_ON':'成功后才','MUTEX':'二选一','PRIORITY_OVER':'优先','INDEPENDENT':'互不影响'}
SYSTEM="""你是中文电信用户语料撰写者。返回JSON {"text":"用户本轮原话"}。仅写一条自然、简洁、真实的用户请求。输入是语义计划，不是原句。逐字使用每项给定词组，各一次，尤其不要替换业务名、参数、触发条件、意图关系词。参数短语整体照写。可自由调整语序、加入必要的口语连接词和标点，不额外添加未给出的时间、业务、设备、数值、网络动作、方向、限制、条件或承诺。不写解释、编号、括号、标签。两项请求各说清业务归属；按给定意图次序。不要把先后理解成依赖。历史只用来理解，当前只说本轮变更。不写先说业务、共同要求等指导语。若有表单，应用名填应用，活动填业务，保障填操作。"""
def load(p):
    return json.loads(p.read_text('utf8'))
def save(p,v):
    p.parent.mkdir(parents=True,exist_ok=True)
    temp=p.with_suffix('.tmp')
    temp.write_text(json.dumps(v,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
    temp.replace(p)
def field(kind,value,**kw):
    return dict(kind=kind,value=value,**kw)
def metric(k,v,op):
    unit='毫秒' if k=='时延' else '兆' if k=='上行速率' else ''
    return field(k,k+op+str(v)+unit,key=k,op=op,num=str(v),unit=unit)
def net(service,app,action='保障',d='',param=None):
    scene=SCENES_CN[service]
    f=([field('应用',app)] if app else [])+[field('业务',service),field('操作',action)]
    if d:f.append(field('传输方向',d))
    if param:f.append(param)
    return dict(scene=scene,domain=DOMAIN,fields=f,label='新建')
def make(i,j=0):
    service=list(SCENES_CN)[i%6]
    scene=SCENES_CN[service]
    apps=NET[scene]['应用']
    app=apps[(i//6+j)%len(apps)]
    rate=scene in ('文件传输','直播')
    values=POOL['参数']['文件速率' if scene=='文件传输' else '上行速率' if rate else '时延']
    v=values[(i//6+2*j)%len(values)]
    param=metric('上行速率' if rate else '时延',v,'不低于' if rate else '不超过')
    return net(service,app,'保障' if not j else '加速',param=param)
def other(i):
    scene=list(ENTITIES['其他业务'])[i%8]
    pool=ENTITIES['其他业务'][scene]
    fields=[field(k,v[(i//8)%len(v)]) for k,v in pool.items()]
    extras=[
     [('操作','生成实时字幕'),('字幕首字时延','300毫秒')],
     [('触发条件','网络变差时'),('操作','接管'),('接管时间','800毫秒')],
     [('操作','语音对话'),('首包响应','800毫秒')],
     [('操作','生成摘要'),('摘要篇幅','100字')],
     [('触发电量','电量低于20%'),('操作','端网协同省电'),('保留业务','微信消息')],
     [('触发条件','息屏后'),('操作','端网协同省电'),('保留业务','来电提醒')],
     [('操作','联网省电'),('关键业务','微信消息'),('额外延迟','2秒')],
     [('操作','减少后台联网唤醒'),('保留业务','来电提醒')]]
    return dict(scene=scene,domain=CLOUD if i%8<4 else POWER,fields=fields+[field(*x) for x in extras[i%8]],label='新建')
def physical(intent):
    if intent['domain']!=DOMAIN:return
    f=intent['fields']
    app=next((s['value'] for s in f if s['kind']=='应用'),None)
    scene=intent['scene']
    if intent.get('prior'):app=intent['prior']['应用']
    params=[]
    for s in f:
        if s['kind'] in ('上行速率','时延'):
            params.append((s['kind'],OPS[s['op']],int(s['num']),'ms' if s['kind']=='时延' else 'Mbps'))
        if s['kind']=='分辨率':
            if int(s['num'][:-1]) not in RULES.businesses[SCENES[scene][1]]['resolutions']:raise ValueError(s)
    check(RULES,scene,app,params)
OPS={'不超过':'<=','不低于':'>=','用':'=','改成':'=','不要':'!='}
def cohort():
    singles=[net('开直播','虎牙直播',d='上行',param=metric('上行速率',5,'不低于')),
             net('视频会议','腾讯会议',d='下行',param=metric('时延',50,'不超过')),
             net('视频通话','微信',d='双向'),net('开直播','抖音',param=metric('分辨率','1080P','用')),
             net('视频会议',None,param=metric('时延',40,'不超过')),
             net('手游','王者荣耀',param=metric('时延',35,'不超过')),
             net('传文件','百度网盘',d='下行'),net('看点播','优酷',param=metric('分辨率','720P','用'))]
    singles[7]['fields'][-1:]=[metric('分辨率','1080P','不要'),metric('分辨率','720P','改成')]
    for i in range(4):
        prev=dict(应用='腾讯会议',业务='视频会议',持续时间=60,时延=50,传输方向='下行')
        items=[[('指代','这场会'),('操作','延长'),('持续时长','半小时')],
               [('指代','刚才的会议'),('操作','缩短'),('持续时长','15分钟')],
               [('指代','原来的会议'),('操作','取消'),('指标','时延限制')],
               [('指代','这次会议'),('操作','改成'),('传输方向','双向')]][i]
        singles.append(dict(scene='视频会议',domain=DOMAIN,fields=[field(*x) for x in items],prior=prev,label='修改',change=['INCREASE','DECREASE','DELETE','REPLACE'][i]))
    singles.extend(other(i) for i in (0,3,4,7))
    for i in range(50):
        shared=[]; rel=None
        if i<16:group=[singles[i]]
        elif i<32:
            k=i-16
            group=[make(k),make(k+1,1)]
            rel=list(REL)[k%10]
            if rel in ('SHARE','INHERIT'):
                group[0]=net('视频会议','腾讯会议',param=metric('时延',50,'不超过'))
                group[1]=net('视频通话','微信','加速')
                if rel=='SHARE': shared=[group[0]['fields'].pop()]
            if rel=='DURING':group=[make(5 if k==2 else 11),make(1 if k==2 else 7,1)]
            if k in (14,15):
                group[0]=net('视频会议','钉钉',param=metric('时延',40,'不超过') if k==15 else None)
                if k==14:shared=[metric('时延',40,'不超过')]
        elif i<48:
            k=i-32
            group=[make(k+3),other(k)]
            rel=['INDEPENDENT','BEFORE','SIMULTANEOUS','PRIORITY_OVER'][k%4]
        else: group=[]
        if i in (1,2,4,5,6,12,13,14,15):
            shared=[field('日期',['明天','后天','下周一'][i%3])]
        if i==0:shared=[field('日期','后天'),field('开始时间','上午八点半')]
        if i in (2,4):shared.extend([field('开始时间','晚上八点'),field('持续时长','一小时')])
        if i==5:shared.extend([field('开始时间','下午三点'),field('结束时间','下午四点'),field('持续时长','一小时')])
        for g in group:physical(g)
        style=['礼貌请求','直接说明','简短口语','委婉请求','先说业务','简洁分句'][i%6]
        if i in (3,6):style='半结构化表单'
        if i in (12,13):style='半结构化表单，字段名依照业务限制'
        if i==1:shared.append(field('开始时间','早上九点'))
        needs={4:'应用填抖音、业务填开直播、操作填保障、体验要求填给定分辨率短语。',5:'自然描述时间窗，不要提共同要求或先说业务。',6:'只写游戏保障。',7:'应用填百度网盘、业务填传文件、操作填保障、方向填下行、时间填明天。',11:'只要求取消原来会议的时延限制，不取消会议，不提业务二字。',12:'明确是改传输方向。',13:'设备是智能眼镜，算力是网侧语音识别，要求首字时延不超过300毫秒。',14:'对象是会议录音，摘要约100字。',16:'明确网络侧配合，来电提醒正常送达，直接下达请求，不是询问。',19:'百度网盘传文件必须在钉钉视频会议期间进行。',29:'网盘传文件必须在会议期间执行，先说会议再说传文件。',33:'实时字幕首字时延不超过300毫秒。',34:'先游戏保障，再在网络变差时由本地小模型接管网侧的语音对话，用时小于800毫秒。接管二字只出现一次。',35:'网侧语音对话首包响应不超过800毫秒。',38:'先安排视频通话，再安排息屏后的节能，不能用先说明。',40:'明确网络侧配合省电、来电提醒不漏。',41:'网侧实时字幕首字时延不超过300毫秒。',42:'先开播保障，然后网络变差时由端侧小模型接管网侧的语音助手会话，用时小于800毫秒。接管二字只出现一次。',43:'语音对话首包响应不超过800毫秒。',47:'网络侧配合省电，微信消息额外延迟不超过2秒。',48:'明确网络侧配合省电、来电提醒不漏。',50:'只查话费扣费明细，不查询其他业务。'}
        needs.update({2:'下行是保障方向，时延为独立往返指标，用逗号分开，不能写下行时延。',11:'仅说请把原来的会议对应的时延限制取消，取消只出现一次，不提其他事。',12:'必须有方向二字，不能省略。',13:'表单只使用设备、能力、操作、首字时延、日期这五个字段，首字时延不超过300毫秒。',14:'表单字段仅限算力服务、处理对象、操作、篇幅、日期，处理对象是会议录音，篇幅约100字。',16:'手机上需要网络侧配合减少后台联网唤醒，保证来电提醒不漏。',19:'先写钉钉视频会议加速，紧邻时延要求，再写在会议期间保障百度网盘传文件和速率。',29:'先写腾讯会议视频会议加速和时延要求，网盘传文件的上行保障在会议期间进行。',38:'先微信视频通话，接着息屏后开启端网协同省电，明确保留来电提醒。',42:'保证有网侧二字，网络变差时端侧小模型接管网侧的语音助手会话，只写一次接管，耗时小于800毫秒。',47:'百度网盘上行速率和保障连着写；平板联网省电由网络侧配合，微信消息额外延迟不超过2秒。两项同时开始。',50:'想查本月话费明细，一句话即可，话费二字只出现一次。'})
        needs.update({12:'先说这次会议，再说把保障方向改成双向，禁止写双向方向。',13:'标签为设备、能力、操作、首字时延、日期，首字时延值逐字写不超过300毫秒。',14:'字段仅限算力服务、处理对象、操作、篇幅、日期，篇幅值逐字写约100字。',39:'两项同时开始，手机联网省电由网络侧配合，微信消息的额外延迟不超过2秒，2秒是省电导致的增量时延。',42:'先保障开直播，再让端侧小模型在网络变差时接管网侧的语音助手会话，耗时小于800毫秒。网侧二字必须出现。'})
        yield dict(number=i+1,group=group,shared=shared,relation=rel,style=style,require=needs.get(i+1,''))
def prompt(p):
    if not p['group']:
        item=NEGATIVES['OOD_HARD_01' if p['number']==49 else 'OOD_GEN_01']
        return dict(仅限域外诉求=p.get('require') or item['hint'],必须出现=item['anchors'],措辞='用自己的话转述')
    job=dict(表达=p['style'],需求=[[s['value'] for s in g['fields']] for g in p['group']],
             共同要求只说一次=[s['value'] for s in p['shared']])
    if p['style'].startswith('半结构化表单'):job['格式']='分号分隔的简短中文字段表单，使用适用字段名，勿用JSON。'
    if p['group'][0].get('prior'):job['说明']='只修改指代的已有会议，不说明旧配置，取消时延限制不取消会议。'
    if p['relation']:
        job.update(关系=REL[p['relation']],必须使用=SIGN[p['relation']],说明='第一项先于第二项。' if p['relation']=='BEFORE' else {
          'DURING':'第一项在第二项期间执行。','DEPENDS_ON':'第一项成功才进行第二项。','SHARE':'时延同时约束两个业务。','INHERIT':'第二项明确沿用第一项的时延。','PRIORITY_OVER':'第一项优先于第二项。'}.get(p['relation'],''))
    if 33<=p['number']<=48 or 13<=p['number']<=16:
        job['业务限制']='网侧服务完成计算；接管时本地小模型接管网侧任务，接管时间小于800毫秒；首字或首包不得超过给定值；摘要约100字；省电须明确网络侧配合且消息或来电及时可达，额外延迟不超过2秒。只写本题涉及的要求。'
    if p.get('require'): job['业务限制']=p['require']
    return job
def aligned(p,text):
    found=[]
    for j,g in enumerate(p['group']+[dict(fields=p['shared'])],1):
        owners=[j] if j<=len(p['group']) else list(range(1,j))
        for f in g['fields']:
            v=f['value']
            matches=list(re.finditer(re.escape(v)+('(?!速率)' if f['kind']=='传输方向' else ''),text))
            if len(matches)!=1:raise ValueError(v)
            start=matches[0].start()
            found.append(dict(f,start=start,end=start+len(v),owners=owners))
    found.sort(key=lambda s:s['start'])
    if any(a['end']>b['start'] for a,b in zip(found,found[1:])):raise ValueError('重叠')
    for word in {12:['方向改成双向'],13:['不超过300毫秒'],14:['约100字'],39:['额外延迟不超过2秒'],42:['网侧']}.get(p['number'],[]):
        if word not in text:raise ValueError(word)
    if p['relation'] and SIGN[p['relation']] not in text:raise ValueError('关系')
    if p['style']=='半结构化表单' and '：' not in text:raise ValueError('表单')
    if not p['group'] and not all(w in text for w in prompt(p)['必须出现']):raise ValueError('域外')
    return found
def render(p):
    path=WORK/f"{p['number']:02}.json"
    job=prompt(p)
    if path.exists():
        old=load(path)['plan']
        if dict(old,require=old.get('require',''))==p:return
    client=DashScopeClient(dict(CFG,max_retries=2),WORK)
    for attempt in range(6):
        res=client.call_json_sync(model=CFG['generator_model'],system=SYSTEM,user=json.dumps(job,ensure_ascii=False),max_tokens=360,tag=f"v3:{p['number']}",bypass_cache=True)
        text=res.get('text','')
        try: aligned(p,text)
        except ValueError as e:
            job['修正提示']='未逐字保留一次或发生重复，请重新表达：'+str(e)
            continue
        save(path,dict(plan=p,text=text,usage=client.usage,model=CFG['generator_model']))
        return
    raise ValueError((p['number'],job['修正提示']))
def parallel(fn,plans):
    with ThreadPoolExecutor(5) as ex:
        tasks={ex.submit(fn,p):p['number'] for p in plans}
        for task in as_completed(tasks):
            try:task.result()
            except Exception as exc:print(tasks[task],type(exc).__name__,str(exc)[:130],flush=True)
if __name__=='__main__':
    batch=list(cohort())
    if 'render' in sys.argv: parallel(render,batch)

def audit(p):
    n=p['number']
    path=WORK/f'{n:02}.json'
    record=load(path)
    assert dict(record['plan'],require=record['plan'].get('require',''))==p
    job=dict(计划=prompt(p),原文=record['text'])
    target=WORK/f'audit-{n:02}.json'
    if target.exists() and load(target)['input']==job:return
    client=DashScopeClient(dict(CFG,max_retries=2),WORK)
    res=client.call_json_sync(model=CFG['judge_model'],system="""独立审查中文训练语料。计划的需求数组分组对应意图，原文允许换序和合理省略连接词。核查所有参数及归属、实体、操作、意图间关系方向、时间和触发条件，识别写作指导泄漏、错误表单字段、业务矛盾和明显病句。自然的省略、简短祈使、口语和表单可接受。跨场景业务限制只核对题中涉及的业务。只返回JSON {"pass":true或false,"reason":"具体简短原因"}。""",user=json.dumps(job,ensure_ascii=False),max_tokens=320,temperature=0.05,bypass_cache=True)
    save(target,dict(input=job,result=res,model=CFG['judge_model'],usage=client.usage))
    if res.get('pass') is not True:print(n,res,flush=True)
if __name__=='__main__' and 'audit' in sys.argv:parallel(audit,batch)

CODES={k:v['code'] for k,v in load(ROOT/'configs/semantic_slots.json').items()}
CODES.update(业务='SERVICE',指代='REFERENCE',指标='METRIC')
TIME={'日期':'DATE','开始时间':'START_TIME','结束时间':'END_TIME','持续时长':'DURATION'}
NORMAL={'上午八点半':'08:30','早上九点':'09:00','晚上八点':'20:00','下午三点':'15:00','下午四点':'16:00','一小时':'60分钟','半小时':'30分钟','明天':'+1天','后天':'+2天'}
def add_edge(edges,source,kind,target):
    if source and target:
        edges.append(dict(source=source,type=kind,target=target))
def project(p,text):
    n=p['number']
    group=p['group']
    fields=aligned(p,text)
    slots=[]; entities=[];tokens=[];edges=[];links=[]
    paths=set()
    cursor=0
    def token(word,code,role,owners,sid,mask=True):
        nonlocal cursor
        assert text[cursor:cursor+len(word)]==word
        tokens.append(dict(word=word,bio=code,value_bio=code,role_bio=role,mask=mask,role_mask=mask,
            role_bio_by_intent={str(x):role for x in owners},owners=owners,slot_id=sid,start=cursor,end=cursor+len(word)))
        cursor+=len(word)
    def gap(end):
        # Unassigned lexical items remain unscored until reviewed, never forced negatives.
        for w in re.findall(r'请问|请帮我|麻烦|帮我|同时开始|互不影响|二选一|沿用|优先|然后|另外|接着|期间|重叠|成功后才|不超过|小于|网络侧|网侧|时延|省电|。|.',text[cursor:end]):
            token(w,'O','O',[],None,not bool(re.search(r'[一-龥a-zA-Z0-9]',w)) or w in ('请问','请帮我','麻烦','帮我','的','我','请','给','把','用','在','为','要','了','吗','和','再','一下','想','从','到','也','让','并','然后','接着','另外'))
    for sid,f in enumerate(fields,1):
        k,v=f['kind'],f['value']
        raw_value=v
        prefixes={'字幕首字时延':r'首字时延：?不超过','接管时间':r'[用耗]时小于','首包响应':'首包响应不超过','额外延迟':'额外延迟不超过','摘要篇幅':r'(?:篇幅：)?约'}
        if k in prefixes:
            match=re.search(prefixes[k]+'$',text[:f['start']])
            if not match:raise ValueError(('非保障参数缺少原文依据',k))
            f=dict(f,start=match.start())
            v=text[f['start']:f['end']]
        gap(f['start'])
        own=f['owners']; excluded=f.get('op')=='不要'
        category='时间' if k in TIME else '体验参数' if 'num' in f or k in ('指标','字幕首字时延','接管时间','首包响应','额外延迟','摘要篇幅') else '业务与应用'
        norm=NORMAL.get(raw_value,raw_value)
        unit={'毫秒':'ms','兆':'Mbps'}.get(f.get('unit'),'')
        canon=f.get('num',norm)
        if str(canon).isdigit():canon=int(canon)
        comparison=OPS.get(f.get('op'),'=')
        if k in ('字幕首字时延','首包响应','额外延迟','接管时间','摘要篇幅'):
            comparison={'接管时间':'<','摘要篇幅':'~='}.get(k,'<=')
        if k=='持续时长' and n in (9,10): comparison='+' if n==9 else '-'
        slots.append(dict(id=sid,type=k,value=v,canonical=canon,operator=comparison,unit=unit,normalized=str(canon)+unit,
             role='排除' if excluded else '变化量' if comparison in ('+','-') else '指定',owners=own,group=category,start=f['start'],end=f['end']))
        components=[(v,CODES[k],'VALUE')]
        if 'num' in f:
            components=[(k,'METRIC','KEY'),(f['op'],'NEGATION' if excluded else 'ACTION' if f['op'] in ('用','改成') else 'COMPARATOR','OPERATOR'),
                        (f['num'],'RESOLUTION' if k=='分辨率' else 'QUANTITY','VALUE'),(f['unit'],'UNIT','UNIT')]
        atoms={}
        for a,(word,kind,role) in enumerate(components):
            if not word:continue
            eid=len(entities)+1
            atoms[role]=eid
            entities.append(dict(id=eid,text=word,start=cursor,end=cursor+len(word),type=kind,role=role,slot_id=sid,
                owners=own,status='EXCLUDED' if excluded and role!='KEY' else 'ACTIVE'))
            token(word,('I-' if a else 'B-')+CODES[k],'B-'+role,own,sid)
        if 'KEY' in atoms:
            add_edge(edges,atoms['VALUE'],'value_of',atoms['KEY'])
            add_edge(edges,atoms['OPERATOR'],'negates' if excluded else 'operator_of',atoms['VALUE'])
            add_edge(edges,atoms.get('UNIT'),'unit_of',atoms['VALUE'])
    gap(len(text))
    intents=[]; groups=[]; targets=[]; routes=[]; understanding=[]
    for j,g in enumerate(group,1):
        own=[s for s in slots if j in s['owners']]
        by={s['type']:s for s in own}
        def atom(slot):
            if slot:return next(e['id'] for e in entities if e['slot_id']==slot['id'] and e['role']=='VALUE')
        def first(*keys):
            return next((by[k] for k in keys if k in by),None)
        obj=first('业务','指代','算力','终端')
        action=first('操作')
        add_edge(edges,atom(first('业务')),'service_of',atom(first('应用')))
        add_edge(edges,atom(obj),'object_of',atom(action))
        add_edge(links,obj['id'],'作用于操作',action['id'])
        if '应用' in by:add_edge(links,obj['id'],'业务所属应用',by['应用']['id'])
        for s in own:
            if s['group']!='业务与应用' or s['type'] in ('传输方向','触发条件','触发电量','保留业务','关键业务','对象'):
                add_edge(edges,atom(s),'shared_by' if len(s['owners'])>1 else 'applies_to',atom(obj))
                add_edge(links,s['id'],'共同生效' if len(s['owners'])>1 else '约束目标',obj['id'])
            if s['role']=='排除':
                add_edge(edges,atom(by[s['type']]),'replaces',atom(s))
                add_edge(links,by[s['type']]['id'],'新值替换旧值',s['id'])
        ids=[s['id'] for s in own]
        excluded=[s['id'] for s in own if s['role']=='排除']
        intent=dict(id=j,domain=g['domain'],scene=g['scene'],label=g['label'],status='请求办理',slots=ids,
           effective_slots=[i for i in ids if i not in excluded],excluded_slots=excluded,alternative_slots=[],
           evidence={s['type']:s['value'] for s in own if s['group']=='业务与应用'})
        if p['relation']=='INHERIT' and j==2:
            intent['inherited_slots']=[next(s['id'] for s in slots if s['type']=='时延')]
        intents.append(intent)
        tid='T'+str(j);gid='G'+str(j)
        targets.append(dict(id=tid,members=[atom(s) for s in own if s==obj or s['type']=='应用']))
        groups.append(dict(id=gid,targets=[tid],members=[e['id'] for e in entities if j in e['owners']],task='prior-1' if g.get('prior') else gid))
        routes.append(dict(group=gid,scene=g['domain'],history='唯一有效候选' if g.get('prior') else '无需历史',decision='复用历史场景' if g.get('prior') else '确认场景'))
        if g['domain']==DOMAIN:
            paths.add('场景任务 / 业务与应用 / '+DOMAIN+' / 业务类型 / '+SPEC['保障业务因子'][g['scene']])
            paths.add('意图表达 / 信息呈现 / 业务对象 / 是否提及应用 / '+('是' if '应用' in by else '否'))
            if g.get('prior'):
                before=g['prior']
                after=dict(before)
                k=['持续时间','持续时间','时延','传输方向'][n-9]
                val=[90,45,None,'双向'][n-9]
                if val is None:del after[k]
                else:after[k]=val
                change=dict(task='prior-1',field=k,operation=g['change'],before=before[k],after=val,evidence=ids)
                understanding.append(dict(group=gid,template='tencentmeeting/meeting',state_change=[change],expected_state=after,undo={k:before[k]}))
        else:paths.add('场景任务 / 业务与应用 / '+g['domain'])
    rel=p['relation']
    relation=[];human=[]
    if rel:
        a,b=(2,1) if rel in ('DEPENDS_ON','INHERIT') else (1,2)
        marker=SIGN[rel]
        pos=text.index(marker)
        relation=[dict(source='G'+str(a),target='G'+str(b),type=rel,start=pos,end=pos+len(marker),evidence=marker)]
        human=[dict(source=a,target=b,labels=[REL[rel]])]
    shape=['域外拒识','单场景单意图','单场景多意图'][len(group)] if n<=32 or not group else '多场景多意图'
    form='半结构化表单' if p['style'].startswith('半结构化') else '自然语言'
    paths.add('意图表达 / 信息呈现 / 输入形态 / '+form)
    paths.add('意图表达 / 诉求主干 / 核心操作 / '+('修改' if understanding else '新建' if group else '无业务操作'))
    if re.search('麻烦|请',text):paths.add('意图表达 / 句式修饰 / 标准用词与句法 / 使用礼貌用语')
    row=dict(id=f'v3-routing-{n:03}',text=text,input=dict(text=text,source='UE',form=form,previous=group[0].get('prior') if group else None,
        history_candidates=['prior-1'] if understanding else []),scope='RESUME' if understanding else 'ID' if group else 'OOD',count_mask=bool(group),
        intents=intents,domains=list(dict.fromkeys(i['domain'] for i in intents)) or ['域外'],intent_count=len(group),structure=shape,
        pattern=form if form=='半结构化表单' else p['style'],intent_labels=list(dict.fromkeys(i['label'] for i in intents)) or ['拒识'],
        tokens=tokens,slots=slots,entities=entities,entity_complete=all(t['mask'] for t in tokens),slot_relations=links,entity_relations=edges,
        candidate_targets=targets,target_pairs=[dict(source='T1',target='T2',label='DIFFERENT_GROUP')] if rel else [],
        intent_groups=groups,slot_assignments=[dict(entity=e['id'],groups=['G'+str(j) for j in e['owners']],status='EXCLUDED' if e['status']=='EXCLUDED' else 'SHARED' if len(e['owners'])>1 else 'SINGLE',mask=True) for e in entities],
        intent_relations=relation,relations=human,relation_masks={k:1 if rel==k else None for k in REL},unlisted_pair_mask=False,
        routing=routes or [dict(decision='域外拒识')],understanding=understanding,factor_paths=sorted(paths),render_source=CFG['generator_model'])
    if not group:
        mid='OOD_HARD_01' if n==49 else 'OOD_GEN_01'
        row.update(negative_id=mid,negative_layer=NEGATIVES[mid]['layer'])
    if understanding:
        row['history_links']=[dict(entity=next(e['id'] for e in entities if e['type']=='REFERENCE'),task='prior-1',relation='refers_to')]
    if n in (19,29):
        # The first logical group is the file transfer inside the meeting.
        assert group[0]['scene']=='文件传输'
    bind(RULES,row)
    if set(row['factor_paths'])-TREE:raise ValueError(set(row['factor_paths'])-TREE)
    validate_tokens(row)
    return row

def record(p):
    n=p['number']
    r=load(WORK/f'{n:02}.json')
    assert dict(r['plan'],require=r['plan'].get('require',''))==p
    assert r['model']==CFG['generator_model'] and r['usage']['calls_by_model'][r['model']]>0
    return project(p,r['text'])
def label_job(row):
    groups=[]
    for i in row['intents']:
        spans=[]
        for sid in i['slots']:
            slot=row['slots'][sid-1]
            spans.append(dict(原文=slot['value'],类型=slot['type'],运算=slot['operator'],规范值=slot['normalized'],
                              角色=slot['role'],共享=len(slot['owners'])>1,
                              分词=[t['word']+' / '+t['bio']+' / '+t['role_bio'] for t in row['tokens'] if t['slot_id']==sid]))
        groups.append(dict(需求编号='G'+str(i['id']),领域='网络保障' if i['domain']==DOMAIN else i['domain'],
                           业务=i['scene'],操作=i['label'],实体及参数=spans,
                           继承=[row['slots'][sid-1]['value'] for sid in i.get('inherited_slots',[])]))
    return dict(用户原文=row['text'],前态=row['input']['previous'],需求=groups,需求关系=row['intent_relations'],
                路由=row['routing'],变化=row['understanding'])
def review_job(p):
    job=label_job(record(p))
    # Mixed requests must carry the annotation convention for each individual metric.
    for group in job['需求']:
        for span in group['实体及参数']:
            if span['类型'] in ('接管时间','额外延迟','首包响应','字幕首字时延','摘要篇幅'):
                span['适用规范']='算网助端或端网节能，仅整段B-VALUE，规范值含单位，运算符单列，无需拆词。'
            elif any(g['领域']!= '网络保障' for g in job['需求']) and span['类型'] in ('时延','上行速率','分辨率') and len(span['分词'])>1:
                span['适用规范']='网络保障，外层为同一指标的B/I，成分层分别核查KEY、OPERATOR、VALUE、UNIT（如有）。'
    return job
def review_prefix(job):
    return 'scoped' if any('适用规范' in s for g in job['需求'] for s in g['实体及参数']) else 'checked'
def label_review(p):
    n=p['number']
    job=review_job(p)
    path=WORK/f'{review_prefix(job)}-{n:02}.json'
    if path.exists() and load(path)['input']==job:return
    client=DashScopeClient(dict(CFG,max_retries=2),WORK)
    res=client.call_json_sync(model=CFG['judge_model'],system="""你是独立标注复核员，按原文与给定标注核对每项需求。核查业务和应用的实体边界、参数对应的需求、数值比较与单位、否定、方向、时序、继承与状态变化。不要按实体出现先后猜需求编号，按给定G编号。DURING从被包含者指向外层，INHERIT和DEPENDS_ON指向来源，SHARE只在原文提一次。分词记录为原文 / 外层BIO / 成分BIO。网络保障的整段指标是一个外层跨度，内部拆成KEY、OPERATOR、VALUE、UNIT，如“时延不超过40毫秒”分为时延/不超过/40/毫秒。应用用APP，开直播、视频会议、手游等为SERVICE，保障和加速为ACTION，单独方向为DIRECTION。端网节能与网侧算力场景用整段VALUE，保留单位，不拆比较符；网络协同和消息保留是同一节能目标。域外只判拒识。对照具体文字指出实质矛盾，无矛盾则通过。只返回JSON {"pass":布尔值,"reason":"简短依据"}。""",user=json.dumps(job,ensure_ascii=False),max_tokens=750,temperature=0.0,bypass_cache=True)
    save(path,dict(input=job,result=res,model=CFG['judge_model'],usage=client.usage))
    if res.get('pass') is not True:print(n,res,flush=True)
if __name__=='__main__' and 'labels' in sys.argv:parallel(label_review,batch)

def validate_v3(data):
    if len(data)!=50 or len({r['id'] for r in data})!=50 or len({r['text'] for r in data})!=50:
        raise ValueError('批次不完整或重复')
    if Counter(r['structure'] for r in data)!=dict(单场景单意图=16,单场景多意图=16,多场景多意图=16,域外拒识=2):
        raise ValueError('分层异常')
    for r,p in zip(data,cohort(),strict=True):
        validate_tokens(r)
        bind(RULES,r,validate=True)
        if project(p,r['text'])!=r:raise ValueError('与独立计划重投影不一致 '+r['id'])
        for e in r['entities']:
            if r['text'][e['start']:e['end']]!=e['text']:raise ValueError('实体跨度错误')
        for link in r['entity_relations']:
            a,b=[r['entities'][link[key]-1] for key in ('source','target')]
            if not set(a['owners'])&set(b['owners']):raise ValueError('跨意图错绑')
        for g in r['intents']:
            owned=[e for e in r['entities'] if g['id'] in e['owners']]
            if g['domain']==DOMAIN and r['scope']=='ID':
                for key in ['SERVICE','ACTION']:
                    if not any(e['type']==key for e in owned):raise ValueError('缺失业务或操作')
        for ch in r['understanding']:
            state=dict(r['input']['previous'])
            for op in ch['state_change']:
                k=op['field']
                if state[k]!=op['before']:raise ValueError('历史状态错绑')
                if op['operation']=='DELETE':del state[k]
                else:state[k]=op['after']
            if state!=ch['expected_state']:raise ValueError('后态不符')
    if {e['type'] for r in data for e in r['intent_relations']}!=set(REL):raise ValueError('需求关系缺项')
    from scripts.routing_physics import combinations_of
    return dict(total_intents=sum(r['intent_count'] for r in data),unique_combinations=len(set(combinations_of(data))),
        relation_types=len(REL),entity_count=sum(len(r['entities']) for r in data),
        supervised_tokens=sum(t['mask'] for r in data for t in r['tokens']),total_tokens=sum(len(r['tokens']) for r in data))
def stage(publish=False):
    from scripts.routing_snapshot import publish_snapshot
    baseline='batch_20261230_152701'
    archive=ROOT/'data/archive/intent_training'/baseline
    for f,h in load(archive/'manifest.json')['sha256'].items():
        if hashlib.sha256((archive/f).read_bytes()).hexdigest()!=h:raise ValueError('归档异常')
    data=[]; reviews=[]
    for p in cohort():
        r=record(p)
        for prefix,job in [('audit',dict(计划=prompt(p),原文=r['text'])),(review_prefix(review_job(p)),review_job(p))]:
            result=load(WORK/f"{prefix}-{p['number']:02}.json")
            if (result['input']!=job or result['model']!=CFG['judge_model'] or result['result'].get('pass') is not True
                or not result['usage']['calls_by_model'].get(CFG['judge_model'])):raise ValueError((r['id'],prefix))
            reviews.append(dict(id=r['id'],audit=prefix,model=result['model'],result=result['result']))
        data.append(r)
    quality=validate_v3(data)
    refs=[str(r['首轮输入']) for f in sorted((ROOT/'runs').glob('batch_*/session_inputs.jsonl')) for r in rows(f)]
    if not refs:raise ValueError('无隔离参照')
    isolation=isolate(data,refs)
    print(quality,isolation)
    bundle=dict(version=3,routing_schema='semantic-v3-pilot',direction_schema='direction-v1',
        stage='双模型质检通过',model=CFG['generator_model'],tokenizer='实体跨度对齐',samples=data,
        quality=dict(quality,judge_model=CFG['judge_model'],semantic_passed=50,annotation_passed=50),
        isolation=isolation,batches=[dict(number=1,size=50,added=quality['unique_combinations'],distinct=quality['unique_combinations'],
                                        cumulative=quality['unique_combinations'])])
    if not publish:
        save(WORK/'staged.json',bundle)
        save(WORK/'reviews.json',reviews)
        return
    if load(WORK/'staged.json')!=bundle or load(WORK/'reviews.json')!=reviews:raise ValueError('暂存验收内容变化')
    if (OUT/'network.json').read_bytes()!=(archive/'network.json').read_bytes() or (OUT/'network.jsonl').read_bytes()!=(archive/'network.jsonl').read_bytes():raise ValueError('基线已变更')
    print(publish_snapshot(OUT,bundle))
if __name__=='__main__' and ('stage' in sys.argv or 'publish' in sys.argv):stage('publish' in sys.argv)
