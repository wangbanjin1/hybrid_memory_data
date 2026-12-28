"""Required semantic evidence per intent for generation and release checks."""
import re

from src.pipeline.intent_constraints import rules, scene_rule

RULES = rules()
CLOUD_CASES = [
    ('旧笔记本','显存不够','大型制图软件'),
    ('平板','跑不动','大型制图软件'),
    ('轻薄本','内存不足','三维建模软件'),
    ('办公平板','算力不够','工程制图软件'),
    ('旧电脑','带不动','三维设计软件'),
]


def cloud_task(index):
    device, limit, software = CLOUD_CASES[index % len(CLOUD_CASES)]
    resource = '云电脑的算力'
    if limit in ('跑不动','带不动'):
        return f'[终端:{device}][本地限制:{limit}][对象:{software}]，帮我借用[算力:{resource}][操作:运行]它'
    return f'[终端:{device}][本地限制:{limit}]，想借用[算力:{resource}][操作:运行][对象:{software}]'


def instruction(bindings):
    return " ".join(f"意图{i}（{b['scene']}）" + scene_rule(b['domain'],b['scene'])
                    for i,b in enumerate(bindings,1))


def evidence(intent, slots, text):
    """Use only spans owned by this instance, including explicitly shared slots."""
    values={s['type']:s['value'] for s in slots if intent['id'] in s['owners']}
    domain=intent['domain']
    action=values.get('操作','')
    if not action:
        raise ValueError('缺少操作')
    if domain=='算网助端(toC)':
        required=['算力','操作','对象']
        if intent['scene']=='云电脑':
            required=['终端','本地限制',*required]
            if not re.search('跑不动|带不动|不足|不够',values.get('本地限制','')) or '算力' not in values.get('算力',''):
                raise ValueError('云电脑缺少本地限制或云端算力诉求')
        if '云' not in values.get('算力','') or action not in {'运行','渲染','修复','分析','实时处理','编译','后台运行','生成'}:
            raise ValueError('没有明确云端计算动作')
        if intent['scene']=='云电脑':
            owned=[s for s in slots if intent['id'] in s['owners'] and s['type'] in required]
            part=text[min(s['start'] for s in owned):max(s['end'] for s in owned)]
            if not re.search('借用|借云|调用|借助|用上|使用|用云|交给|靠云|通过云',part) or re.search('不想|不用|不需要|别用|无需|不要|不必|不能用',part):
                raise ValueError('未明确请求云端代算')
    elif domain=='意图生成体验保障':
        required=['应用','操作']
        if not re.search('保障|带宽|保流畅|预约|支持|改到|别动|安排|查一下|撤销|取消',action):
            raise ValueError('缺少业务操作')
    elif domain=='端网意图节能':
        required=['对象','操作']
        phrase=values.get('对象','')+action
        if not re.search('联网|搜网|信令|射频',phrase) or not re.search('节能|省电|低功耗|减少|降下来',phrase):
            raise ValueError('缺少联网节能目标')
    elif domain=='网内意图':
        required=['地点' if '地点' in values else '对象','操作']
        if not re.search('负载均衡|调度|分流|归并|分到相邻小区|重配切片|平衡高低频载波|疏导回传',action):
            if action!='优化' or '邻区切换' not in text:
                raise ValueError('缺少网络侧调度动作')
    else:
        required=['对象','操作']
    if any(not values.get(t) for t in required):
        raise ValueError(f'{domain} 关键要素不完整')
    return {t:values[t] for t in required}
