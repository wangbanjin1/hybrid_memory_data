"""Evidence-only projection of the 40 new leaves, kept separate from benchmark inputs."""
import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / 'data/factor_alignment'


def load(file):
    return json.loads(file.read_text(encoding='utf-8-sig'))


def read_rows(file):
    with file.open(encoding='utf-8-sig') as f:
        yield from (json.loads(line) for line in f if line.strip())


def leaves(node):
    if not node['子项']:
        yield node['路径']
    for child in node['子项']:
        yield from leaves(child)


def catalogue():
    paths = [p for dim in load(ROOT/'因子树/因子树.json')['维度'] for p in leaves(dim)
             if p.startswith(('意图表达 / 信息呈现 / 槽位逻辑关系 / ',
                              '意图表达 / 诉求主干 / 是否附带执行前提条件 / 是 / 前提条件类型 / '))
             or p.endswith((' / 参数约束形式 / 近似值', ' / 参数约束形式 / 排除值'))]
    lookup = {p.split(' / ')[-1]:p for p in paths}
    if len(paths) != 40 or len(lookup) != len(paths):
        raise ValueError('新增因子范围已变化，请复核映射')
    return lookup


PATHS = catalogue()


def utterances(case):
    return [case['user_turn1']] + [t.get('user_reply','') for t in case.get('follow_up_turns') or []]


class Evidence:
    def __init__(self):
        self.hits = []
        self.review = []

    def add(self, name, text, turn=1, **context):
        if not text:
            raise ValueError(name)
        hit = dict(path=PATHS[name],quote=text,turn=turn,**context)
        if hit not in self.hits:
            self.hits.append(hit)

    def result(self, fallback=None):
        observed = list(dict.fromkeys(h['path'] for h in self.hits))
        return dict(observed_paths=observed, mapped_paths=observed or ([fallback['path']] if fallback else []),
                    fallback=None if observed else fallback,
                    evidence=self.hits, review=self.review)


def training(row):
    e = Evidence()
    if row['structure']=='域外拒识':
        return e.result(dict(path='意图表达 / 诉求主干 / 边界与语用特征 / 通用域外请求 / 是',
                             basis='训练样本类别为域外拒识'))
    slots = row['slots']
    for s in slots:
        v,kind = s['value'],s['type']
        assert row['text'][s['start']:s['end']]==v and s['owners']
        ctx = dict(owners=s['owners'],slot_ids=[s['id']])
        if kind in ('触发条件','触发电量'):
            condition = {'网络变差时':'网络状态条件','网络恢复后':'网络状态条件',
                         '接上充电器后':'终端状态条件','息屏后':'终端状态条件',
                         '降到20%或以下':'终端状态条件'}.get(v)
            if not condition:
                e.review.append('触发条件待核验')
                continue
            e.add(condition,v,**ctx)
            op = next(o for o in slots if o['type']=='操作' and o['owners']==s['owners'])
            a,b = sorted([s,op],key=lambda x:x['start'])
            e.add('满足条件才生效',row['text'][a['start']:b['end']],owners=s['owners'],
                  slot_ids=[s['id'],op['id']])
        if kind in ('日期','周期','开始时间') and len(s['owners'])>1:
            e.add('多个对象共同生效',v,**ctx)
        if s['group']=='体验参数' and kind not in ('授权范围','会话连续性','消息可达性','保留业务','恢复要求'):
            e.add('肯定指定',v,**ctx)
        if v=='不允许其他账号访问':
            e.add('明确否定',v,**ctx)
        if v=='仅限本人查看':
            e.add('单一对象生效',v,**ctx)
        if kind=='关键业务' and v=='工作群消息' and '白名单' in row['text'][s['end']:s['end']+12]:
            e.add('例外排除',row['text'][s['start']:s['end']+12].split('白名单')[0]+'白名单',**ctx)
        if kind in ('保留业务','会话连续性','消息可达性','恢复要求'):
            op=next(o for o in slots if o['type']=='操作' and o['owners']==s['owners'])
            e.add('并列满足',row['text'][op['start']:s['end']],owners=s['owners'],slot_ids=[op['id'],s['id']])
    times=[s for s in slots if s['type']=='开始时间']
    if len(times)>1 and len({s['value'] for s in times})==len(times):
        e.add('不同对象分别生效',row['text'][times[0]['start']:times[-1]['end']],
              slot_ids=[s['id'] for s in times],owners=[s['owners'][0] for s in times])
    return e.result()


def existing_factor(case):
    text = case['user_turn1']
    app = (case.get('gold_intent_template') or {}).get('app_cn')
    consult = re.search('先问问|先不开|只是想了解|先别开通', text)
    time = re.search(r'今天|明天|今晚|明晚|周[一二三四五六日末]|每天|早上|晚上|上午|下午|中午|\d+小时|\d+分钟|点半|月\d+日|时段|老时间|时间|以后|现在|\d+:\d+', text)
    if consult:
        return dict(path='意图表达 / 诉求主干 / 是否仅咨询不办理 / 是', basis='首轮原文含「'+consult[0]+'」')
    if '域外诉求拒识' in case.get('task_title','') and not case.get('requires_memory'):
        return dict(path='意图表达 / 诉求主干 / 边界与语用特征 / 通用域外请求 / 是', basis='评测任务归类为域外诉求拒识')
    if app and app in text:
        return dict(path='意图表达 / 信息呈现 / 业务对象 / 是否提及应用 / 是', basis='首轮原文提及「'+app+'」')
    if time:
        return dict(path='意图表达 / 信息呈现 / 保障时间 / 是否提及时间 / 是', basis='首轮原文含「'+time[0]+'」')
    if case.get('requires_memory') is False:
        return dict(path='意图表达 / 信息呈现 / 记忆需求形态 / 无需记忆', basis='会话标注为无需召回记忆')


def evaluation(case):
    e=Evidence()
    gold=case.get('gold_intent_template') or {}
    turns=utterances(case)
    for number,text in enumerate(turns,1):
        def match(pattern,*names):
            m=re.search(pattern,text)
            if m:
                for name in names:
                    e.add(name,m[0],number)
        match(r'(?:只限这个用途|只对这个用途|只限于这个用途|只给[^，。；]{1,10}保障)','单一对象生效')
        match(r'(?:参数|画质|保障要求|配置|时长|结束时间|时间|时刻和时长)(?:保持)?(?:照旧|不变|不动|保持原样)|还按原来的(?:配置|标准|参数)','保持原值')
        match(r'(?<!不要)(?<!不用)(?<!禁止)(?<!别)(?:往后推|往前挪|往前提|提前|推迟|往后挪|相应加|顺延)(?:\d+分钟|半小时)','差量关联')
        match(r'以后改成[^。；]{1,65}之前那套就不用了|(?:时间|画质|清晰度)(?:改成|改到|降到)[^。；]{1,60}|临时(?:改用|换成|换)[^，。；]{1,24}','新值替换旧值')
        match(r'(?:到期|期满)[^。；]{0,12}(?:回归|回到|恢复|回)原(?:来的)?(?:习惯|配置|设置)','满足条件则失效')
        match(r'不要提前(?:\d+分钟)?预热','明确否定')
        match(r'按平时老样子来|按之前提过的老规格来|之前那档就行|照旧来|按之前的来|按平时工作日老时间|按刚才临时约定的那套规格|规格(?:直接|就)?按我?上次[^。；，]{1,30}来','同值引用')
        match(r'高画质和低时延','并列满足')
        match(r'别给我套开直播那套|别机械拿最近那笔20分钟临时短单','例外排除')
        match(r'按上周正式路演单的90分钟来[^。]{0,36}按短单时长办','不同条件对应不同取值')
        match(r'按咱们上次定的规格来|其他设置都(?:跟原来一样|照旧)|配置不改|设置别改|参数按上次|(?:配置|规格|时长)按上次[^。；，]{1,20}','同值引用')
        match(r'(?:排除|别选|别拿|略过)[^，。；]{1,14}卡|卡顿那回别算|卡的那次略过','例外排除')
        match(r'(?:到期|期满)[^。；]{0,12}(?:回归|回到|恢复|回)原(?:来的)?(?:习惯|配置|设置)','时间条件')
        match(r'(?:如果|要是)?晚高峰带宽(?:受限|紧张)[^。]{0,60}底线[^。]{1,48}','资源可用性条件','满足条件才生效')
        match(r'只有(?:在)?同时满足[^。；]{1,62}才帮我开','满足条件才生效','并列满足')
        match(r'到节后首个工作日[^。]{0,50}除非[^。]{1,32}','不同条件对应不同取值','例外排除')
        match(r'(?:撞上|碰上)法定节假日[^。]{0,55}顺延','时间条件')
        match(r'微信视频通话保障[^。]{0,30}正式公开开播[^。]{0,23}按抖音开直播办|按开直播来[^。]{0,50}才按看直播办','不同条件对应不同取值')
        match(r'别选看直播[^。；]{0,16}按开直播','明确否定')
        match(r'只有(?:在)?同时满足[^。；]{1,62}才帮我开','资源可用性条件')
        match(r'(?:画质|分辨率|时延|码率)(?:大约|约为|约)\d+(?:P|毫秒|Mbps)|\d+(?:P|毫秒|Mbps)左右','近似值')
        match(r'(?:不要|排除|不用)(?:画质)?\d+(?:P|K)','排除值','明确否定')
        if gold.get('protected_untouched_apps'):
            match(r'[^。；，、"：]{0,20}(?:不要改动|别改动|别去改动|不要动|别动|不要改|别改|不动)[^，。；"！]{0,20}','局部否定','保持原值')
            match(r'[^。；，、"：]{1,15}(?:安排保留|设置请保留|请保持原样)','保持原值')
        if gold.get('multi_intents') and number==1:
            if text.startswith('{'):
                match(r'"target"\s*:\s*"[^"]+：[^"]+；[^"]+：[^"]+"','不同对象分别生效')
            elif '；' in text:
                e.add('不同对象分别生效',text,number)
            if gold.get('multi_intent_relation')=='concurrent_parallel':
                match(r'"Constraint"\s*:\s*"[^"]*\d\d:\d\d-\d\d:\d\d[^"]*"','多个对象共同生效')
        # Only concrete values from the user's utterance count. Ignore clock intervals.
        if '拒识' not in case.get('task_title','') and not re.search(r'(?:不要|不用|排除)(?:画质)?\d+(?:P|K)',text):
            match(r'(?:\d{3,4}P|[24]K)(?:高清|超清|标清|极清)?[、，；和且][^。；]{0,10}时延(?:不超过|低于|压到)\d+毫秒|时延不超过\d+毫秒[、；](?:抖动|丢包率|码率)不[低超][于过]\d+','并列满足')
            match(r'(?<!不要)(?<!不用)(?<!排除)(?<!\d)(?:\d{3,4}P|[24]K)|(?:时延|码率|传输速率)(?:不超过|不低于|压到|至少保)\d+(?:毫秒|Mbps)','肯定指定')
        if re.search('优先|备选|否则|除非|确认后|同时满足|不行就|降档|底线|撤回|临时|条件不满足',re.sub(r'"Intent Priority": "[^"]*"','',text)):
            e.review.append(f'第{number}轮含条件、偏好或例外，需复核作用范围')
    if gold.get('protected_untouched_apps') and not any(h['path']==PATHS['局部否定'] or
            re.search('安排保留|设置请保留|请保持原样',h['quote']) for h in e.hits):
        e.review.append('真值存在受保护应用，未找到对应的保留或否定表达')
    return e.result(None if e.hits else existing_factor(case))
