"""Scene-stratified training extension. No evaluation text enters rendering."""
from itertools import combinations, product
import random
import re
from scripts.intent_training import TAG, ROOT, load, distance
from scripts.intent_elements import cloud_task
from src.pipeline.intent_constraints import catalogue

DOMAINS = ('意图生成体验保障','算网助端(toC)','端网意图节能','网内意图')
# Business and concrete action phrases, independent of the evaluation cases.
TASKS = [
    [('视频会议','给[应用:钉钉]的会议[操作:开网络保障]'),
     ('直播','给[应用:虎牙直播][操作:做上行保障]'),
     ('文件传输','给[应用:百度网盘]的传输[操作:保障带宽]'),
     ('手机游戏','给[应用:王者荣耀][操作:做低时延保障]'),
     ('音视频通话','给[应用:微信]视频通话[操作:保流畅]'),
     ('视频点播','给[应用:优酷][操作:开高清播放保障]')],
    *[[(item["业务类型"],item["表达骨架"]) for item in catalogue()[0]["场景"][domain]["业务组合"]]
      for domain in DOMAINS[1:]],
]


def pilot_tasks():
    """Keep the released pilot's seeded choices stable as the catalogue grows."""
    result = [TASKS[0]]
    for domain in DOMAINS[1:]:
        rows = catalogue()[0]["场景"][domain]["业务组合"]
        pilot = sorted((x for x in rows if "首版训练序号" in x), key=lambda x: x["首版训练序号"])
        result.append([(x["业务类型"],x["表达骨架"]) for x in pilot])
    return result


STYLES=('直接陈述','委婉请求','背景铺垫','时间前置','先后安排','只问不办')
def strata():
    for d,n in [(1,7),(2,6),(3,6)]:
        for j in range(n):
            yield (d,),j%6 if j!=4 else 0
    for j,d in enumerate([1,2,3,1,2,3,1]):
        yield (d,d),j%6
    for pair in combinations(range(4),2):
        for j in range(6):
            yield pair,j
    for i,triple in enumerate(combinations(range(4),3)):
        for j in range(3):
            yield triple,(i*3+j)%6


def plan_extension(*, pilot=False):
    tasks = pilot_tasks() if pilot else TASKS
    tree=load(ROOT/'因子树/因子树.json')
    scene=next(x for x in tree['维度'] if x['名称']=='场景任务')
    assert set(DOMAINS)=={n['名称'] for n in next(x for x in scene['子项'] if x['名称']=='业务与应用')['子项']}
    rng=random.Random(731)
    history=[]
    from collections import Counter
    seen=Counter()
    for index,(ds,j) in enumerate(strata()):
        candidates=[]
        for group in product(*(tasks[d] for d in ds)):
            if len(set(group))!=len(group):
                continue
            # Score the original business dimensions, then add supporting evidence.
            fs={'表达='+STYLES[j],*(f'场景={DOMAINS[d]}' for d in ds),
                *(f'业务={x[0]}' for x in group),*(f'槽位={m}' for _,t in group for m in re.findall(r'\[(.+?):',t) if m not in ('终端','本地限制'))}
            candidates.append((min((distance(fs,old) for old in history),default=1),rng.random(),group,fs))
        _,_,group,fs=max(candidates)
        history.append(fs)
        if any(name=='云电脑' for name,_ in group):
            group=[(name,cloud_task(seen['云电脑']) if name=='云电脑' else s) for name,s in group]
            seen['云电脑']+=1
            fs=fs|{'槽位=终端','槽位=本地限制'}
        pieces=[s.replace(':',str(i)+':') for i,(_,s) in enumerate(group,1)]
        n=len(ds)
        owners=''.join(str(x+1) for x in range(n))
        variant=seen[j]
        seen[j]+=1
        choices=[
          ['请直接','帮我','麻烦','现在就','请帮忙','我要你','请','我需要你'],
          ['方便的话能否','能不能麻烦你','劳驾帮我','有空能帮我','能否请你','可以帮忙','拜托你帮我','不知道可不可以'],
          ['相册里好多照片都褪色了，想','一路上电量掉得特别快，能帮我','换乘客流一下子上来了，麻烦','最近切换总会断一下，帮我','本地显卡跑不动了，帮我','我在外面跑业务，得','我们在做园区网络测试，请','手里这台设备烫得厉害，帮我','校内在做压力测试，麻烦','展会这边人越来越多了，得','出差设备带得少，想请你','要做现场演示了，请'],
          ['明天','周五','后天'],
          ['先','第一步先','先麻烦你','优先','排个顺序，先','先帮忙','首先','麻烦先'],
          ['我只问下，不用办，能不能','先别操作，我想知道能不能','只了解一下，支持','不下单，能否','我先了解功能，别执行，能不能','只是咨询，能否','先别开，我就问问能不能','先不用办理，可以']
        ][j]
        prefix=choices[variant%len(choices)]
        if group[0][0]=='云电脑' and j!=3:
            prefix='只问能否做到，不需要实际执行。我的' if j==5 else '我的'
        if j==3:
            prefix=f'[日期{owners}:{prefix}]'
        links=(['，再','，之后','，接下来','，然后再'] if j==4 else
               ['，另外','；同时','。还有，','，顺便','，还要','，以及','。另一件事是','，也请'])
        sentence=prefix+pieces[0]+''.join(links[(variant+i)%len(links)]+part for i,part in enumerate(pieces[1:]))
        sentence+=('？' if j in (1,5) else '。')
        rel=['顺序依赖'] if j==4 else ['独立并列']
        if j==3 and n>1:
            rel.append('共享槽位')
        marked=TAG.sub(lambda m:'['+m[3]+']',sentence)
        plan=(STYLES[j],['咨询' if j==5 else '新建']*n,rel,sentence,{},marked)
        yield plan,[dict(domain=DOMAINS[d],scene=t[0]) for d,t in zip(ds,group)],sorted(fs)
