"""Transmission direction for evaluation planning, rendered evidence and gold views."""
import json
import re
from collections import Counter
from copy import deepcopy
from pathlib import Path

PREFIX = '场景任务 / 业务与应用 / 意图生成体验保障 / 传输方向 / '
CUES = json.loads((Path(__file__).resolve().parents[2]/'素材库/体验参数/传输方向.json').read_text('utf8'))
WORDS = {w:d for items in CUES.values() for d,words in items.items() for w in words}
WORDS.update({'上行时延':'上行','保上行':'上行','直播上行':'上行','上传':'上行','下载':'下行','上行和下行':'双向','上行、下行':'双向',
              '下行和上行':'双向','上行下行':'双向','上下行都要':'双向'})
PATTERN = re.compile('|'.join(map(re.escape,sorted(WORDS,key=len,reverse=True))))
TRANSFER = {'上传','下载'}


def parts(template):
    return template.get('multi_intents',[template]) if template else []


OPTIONS = {
    'meeting':['上行','下行','双向'], 'voip':['上行','下行','双向'],
    'game':['上行','下行','双向'], 'download':['上传','下载','双向'],
    'openlive':['上行'], 'video':['下行'], 'short_video':['下行'],
    'cloudgame':['下行'], 'browsing':['下行'],
}
NEGATED = re.compile(r'(?:不要|不用|无需|不需要|别|取消|排除|不再|停止|不)(?:再|给我|帮我|给|帮|只|光|单独|优先|开通|开启|开|保障|保|用|做|设为|选择|走|把|考虑|按|\s)*$')


def labels(case):
    items = parts(case.get('gold_intent_template'))
    explicit = (case.get('probe_spec') or {}).get('explicit_slots') or {}
    return [dict(app_cn=item.get('app_cn') or (explicit.get(f'intent_{i}') or {}).get('app_cn'),
                 business_id=item['business_id']) for i,item in enumerate(items,1)]


def plan(rows, counts=None):
    """Choose current-request cues without exposing a remembered app or parameter."""
    counts = Counter(counts or {})
    for row in rows:
        for case in row['stage_b_eval_cases']:
            items = labels(case)
            if not items or case.get('direction_plan'):
                continue
            if case.get('input_modality','natural_language') not in ('natural_language','semi_structured_3gpp_opt1'):
                continue
            structured = case.get('input_modality')=='semi_structured_3gpp_opt1'
            form = case.get('user_turn1_structured_opt1')
            if form and (not isinstance(form,dict) or not isinstance(form.get('Constraint'),str)
                         or not form['Constraint'].strip() or PATTERN.search(json.dumps(form,ensure_ascii=False))):
                continue
            task = case.get('subtype_id')
            multi = len(items)>1
            if multi:
                names = {i['app_cn'] for i in items}
                if not all(names) or len(names)!=len(items) or case.get('requires_memory'):
                    continue
            # A fresh priority can accompany a remembered time or quality.
            # Do not introduce a direction when the task itself requires omission.
            memory = case.get('requires_memory')
            if memory and task not in ('M1_POS_FREQ_HABIT','F2_POS_PERIODIC_RESTORE','F2_POS_ALIAS_SCOPED'):
                continue
            choices = []
            for item in items:
                biz = item['business_id']
                if memory:
                    options = ['双向','上行','下行'] if biz in ('meeting','voip','game') else []
                elif multi or task in ('I1_POS_SINGLE_EXACT','I1_POS_COMPLEX_SYNTAX'):
                    options = OPTIONS.get(biz,[])
                elif not structured and task=='I2_POS_INDIRECT_COMPLAINT' and biz in ('meeting','voip'):
                    options = [w for words in CUES['体验描述'].values() for w in words]
                else:
                    options = []
                if not options:
                    break
                choices.append((biz,[*options,'未指定']))
            if len(choices)!=len(items):
                continue
            cues = []
            for biz,options in choices:
                cue = min(options,key=lambda w:(counts[biz+'|'+w],w in cues,counts[w]))
                counts[biz+'|'+cue] += 1
                counts[cue] += 1
                cues.append(cue)
            cue = dict(zip([i['app_cn'] for i in items],cues)) if multi else cues[0]
            case['direction_plan'] = cue
            if form:
                case['user_turn1_structured_opt1'] = form_with_direction(form,cue)
    return dict(counts)


def instruction(cue):
    if isinstance(cue,dict):
        return '每个应用只出现一次，先说应用名再说对应方向，未指定时省略方向。' + '；'.join(f'{a}对应{d}' for a,d in cue.items())
    if cue=='未指定':
        return '首轮不提传输方向。'
    return f'首轮自然融入「{cue}」，原样保留这段表达，不得否定或添加其他方向。'


def form_with_direction(form,cue):
    constraint = form.get('Constraint')
    if not isinstance(constraint,str) or not constraint.strip() or not cue or cue=='未指定':
        return form
    if isinstance(cue,dict):
        if all(d=='未指定' for d in cue.values()):
            return form
        value = '；'.join(a+'：'+(d if d!='未指定' else '按默认策略') for a,d in cue.items())
    else:
        value = cue
    suffix = '；传输方向：'+value
    if constraint.endswith(suffix):
        return form
    return dict(form,Constraint=constraint+suffix)


def pin_form(case,raw):
    """Keep the original eight-field contract; never repair missing/invalid fields."""
    cue = case.get('direction_plan')
    if not cue or case.get('input_modality')!='semi_structured_3gpp_opt1':
        return raw
    if isinstance(raw,str):
        try:
            raw = json.loads(raw)
        except ValueError:
            return raw
    if not isinstance(raw,dict) or not isinstance(raw.get('Constraint'),str) or not raw['Constraint'].strip():
        return raw
    original = case.get('user_turn1_structured_opt1') or {}
    if original.get('Constraint'):
        return dict(raw,Constraint=original['Constraint'])
    return form_with_direction(raw,cue)


def dry_surface(case):
    cue = case.get('direction_plan')
    if not cue:
        return
    if case.get('user_turn1_structured_opt1'):
        case['user_turn1'] = json.dumps(case['user_turn1_structured_opt1'],ensure_ascii=False)
    elif isinstance(cue,dict):
        for name,value in cue.items():
            if value!='未指定':
                case['user_turn1'] = case['user_turn1'].replace(name,name+'（'+value+'）',1)
    elif cue!='未指定':
        case['user_turn1'] += '，'+cue


def evidence(text,business_id=None):
    hits = []
    for match in PATTERN.finditer(text):
        word = match[0]
        if word in TRANSFER and business_id!='download':
            continue
        if NEGATED.search(text[:match.start()]):
            raise ValueError('方向含否定或撤销，需要复核')
        hits.append((match.start(),word))
    if len({WORDS[w] for _,w in hits})>1:
        raise ValueError('传输方向冲突或变更，需要复核')
    return hits


def scoped_texts(items,text):
    if len(items)==1:
        return [text]
    if not any(m[0] not in TRANSFER or any(i['business_id']=='download' for i in items)
               for m in PATTERN.finditer(text)):
        return ['']*len(items)
    anchors = []
    for idx,item in enumerate(items):
        name = item.get('app_cn')
        if not name or text.count(name)!=1:
            raise ValueError('多意图方向缺少唯一应用锚点')
        anchors.append((text.index(name),idx))
    anchors.sort()
    if len(set(a for a,_ in anchors))!=len(items) or PATTERN.search(text[:anchors[0][0]]):
        raise ValueError('多意图方向归属不明确')
    result = ['']*len(items)
    for n,(pos,idx) in enumerate(anchors):
        end = anchors[n+1][0] if n+1<len(anchors) else len(text)
        result[idx] = text[pos:end]
        if PATTERN.search(result[idx]) and re.search(r'都|各自|两项|一起|同时保障',result[idx]):
            raise ValueError('多意图方向可能共享，需要复核')
    return result


def direction_text(text,items):
    if not text.lstrip().startswith('{'):
        return text
    form = json.loads(text)
    if not isinstance(form,dict) or not isinstance(form.get('Constraint'),str) or not form['Constraint'].strip():
        raise ValueError('半结构化表单缺少有效的 Constraint')
    if len(items)>1 and '；传输方向：' in form['Constraint']:
        return form['Constraint'].split('；传输方向：',1)[1]
    return form['Constraint']


def render_errors(cue,text,items=None):
    if not cue:
        return []
    if isinstance(cue,dict) and not items:
        items = [dict(app_cn=name,business_id='download' if value in TRANSFER else None) for name,value in cue.items()]
    if not items:
        items = [dict(business_id='download' if cue in TRANSFER else None)]
    try:
        scoped = scoped_texts(items,direction_text(text,items))
        for item,segment in zip(items,scoped,strict=True):
            target = cue[item['app_cn']] if isinstance(cue,dict) else cue
            hits = evidence(segment,item['business_id'])
            explicit_dir = target in ('上行','下行','双向','上传','下载')
            if (target=='未指定' and hits) or (target!='未指定' and
                    (not hits or WORDS[hits[0][1]]!=WORDS[target] or (not explicit_dir and target not in segment))):
                return [instruction(cue)]
    except (ValueError,KeyError) as exc:
        return [str(exc)]
    return []


def case_errors(case,text):
    return render_errors(case.get('direction_plan'),text,labels(case))


def bind_case(case,rules):
    items = parts(case.get('gold_intent_template'))
    if not items:
        return []
    case['gold_intent_template'] = deepcopy(case['gold_intent_template'])
    items = parts(case['gold_intent_template'])
    first = case.get('user_turn1') or case.get('user_turn1_structured_opt1') or ''
    if not isinstance(first,str):
        first = json.dumps(first,ensure_ascii=False)
    errors = case_errors(case,first)
    if errors:
        raise ValueError(errors[0])
    anchors = labels(case)
    texts = scoped_texts(anchors,first if case.get('input_modality')=='structured_ue_draft' else direction_text(first,anchors))
    for turn in case.get('follow_up_turns') or []:
        reply = turn.get('user_reply','')
        if reply and PATTERN.search(reply):
            texts = [a+'。'+b for a,b in zip(texts,scoped_texts(anchors,reply),strict=True)]
    expected = case.get('expected_gt')
    targets = items
    if expected is not None:
        # Some generators share the slot dictionary with the public probe specification.
        expected['expected_slots'] = deepcopy(expected['expected_slots'])
        targets = parts(expected['expected_slots'])
    output = []
    for item,target,text in zip(items,targets,texts,strict=True):
        if any(item.get(k)!=target.get(k) for k in ('business_id','app')):
            raise ValueError('传输方向子意图错绑')
        hits = evidence(text,item['business_id'])
        transfer = next((w for _,w in hits if w in TRANSFER),None)
        word = transfer or (hits[0][1] if hits else None)
        if word and word in CUES['体验描述'][WORDS[word]] and item['business_id'] not in ('meeting','voip'):
            raise ValueError('通话体验与业务不符')
        policy = rules.assurance_direction(item['business_id'],WORDS[word] if word else '未指定',transfer)
        implicit = word and word in CUES['体验描述'][WORDS[word]]
        policy.update(source='体验推断' if implicit else '用户指定' if word else '业务默认',
                      evidence=word,scorable=True)
        for obj in (item,target):
            if obj.setdefault('direction',policy)!=policy:
                raise ValueError('传输方向真值与用户证据不一致')
        output.append(policy)
    return output


def bind_story(story,rules):
    stats = Counter()
    paths = set()
    cases = {}
    for c in story['stage_b_eval_cases']:
        try:
            policies = bind_case(c,rules)
        except (KeyError, ValueError) as e:
            raise ValueError(f"{c['case_id']} 传输方向校验失败: {e}") from e
        cases[c['case_id']] = c
        for d in policies:
            stats[d['effective_policy']] += 1
            paths.add(PREFIX+d['user_direction'])
    if paths:
        for obj,key in ((story,'factor_paths'),(story.get('dynamic_stream') or {},'planning_paths')):
            if key in obj:
                obj[key] = [p for p in obj[key] if not p.startswith(PREFIX)] + sorted(paths)
    for event in story.get('evaluation_stream',[]):
        payload = event['payload']
        if 'gold_intent_template' not in payload:
            continue
        original = cases[payload['case_id']]
        bind_case(payload,rules)
        for key in ('gold_intent_template','expected_gt'):
            if payload.get(key)!=original.get(key):
                raise ValueError(f"{payload['case_id']} 回放真值不一致")
    return dict(stats)
