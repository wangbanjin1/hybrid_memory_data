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


def plan(rows, counts=None):
    """Only add evidence to compatible new requests; never reveal a hidden memory."""
    counts = Counter(counts or {})
    for row in rows:
        for case in row['stage_b_eval_cases']:
            items = parts(case.get('gold_intent_template'))
            if (len(items)!=1 or case.get('requires_memory') or case.get('user_turn1_structured_opt1')
                    or case.get('input_modality','natural_language')!='natural_language'):
                continue
            biz = items[0]['business_id']
            task = case.get('subtype_id')
            if task in ('I1_POS_SINGLE_EXACT','I1_POS_COMPLEX_SYNTAX'):
                options = {'meeting':['上行','下行','双向'], 'voip':['上行','下行','双向'],
                           'game':['上行','下行','双向'], 'download':['上传','下载'],
                           'openlive':['上行'], 'video':['下行'], 'short_video':['下行'],
                           'cloudgame':['下行'], 'browsing':['下行']}.get(biz,[])
            elif task=='I2_POS_INDIRECT_COMPLAINT' and biz in ('meeting','voip'):
                options = [w for words in CUES['体验描述'].values() for w in words]
            else:
                continue
            if not options:
                continue
            options = [*options,'未指定']
            cue = min(options,key=lambda w:(counts.get(biz+'|'+w,0),counts.get(w,0)))
            counts[biz+'|'+cue] += 1
            counts[cue] += 1
            case['direction_plan'] = cue
    return dict(counts)


def instruction(cue):
    if cue=='未指定':
        return '首轮不提传输方向，也不补充上传或下载。'
    return f'首轮自然融入「{cue}」，原样保留这段表达，不得否定或添加其他方向。'


def evidence(text):
    hits = []
    for match in PATTERN.finditer(text):
        word = match[0]
        if re.search(r'(不要|不用|无需|不需要|别|取消|排除|不再|停止)(优先|保障|优先保障)?$',text[:match.start()]):
            raise ValueError('方向含否定或撤销，需要复核')
        hits.append((match.start(),word))
    if len({WORDS[w] for _,w in hits})>1:
        raise ValueError('传输方向冲突或变更，需要复核')
    return hits


def render_errors(cue,text):
    if not cue:
        return []
    try:
        hits = evidence(text)
    except ValueError as exc:
        return [str(exc)]
    if (cue=='未指定' and hits) or (cue!='未指定' and (cue not in text or not hits or WORDS[hits[0][1]]!=WORDS[cue])):
        return [instruction(cue)]
    return []


def scoped_texts(items,text):
    if len(items)==1:
        return [text]
    if not PATTERN.search(text):
        return ['']*len(items)
    # Require distinct, unambiguous anchors. Do not broadcast a cue across siblings.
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


def bind_case(case,rules):
    items = parts(case.get('gold_intent_template'))
    if not items:
        return []
    case['gold_intent_template'] = deepcopy(case['gold_intent_template'])
    items = parts(case['gold_intent_template'])
    first = case.get('user_turn1') or case.get('user_turn1_structured_opt1') or ''
    if not isinstance(first,str):
        first = json.dumps(first,ensure_ascii=False)
    errors = render_errors(case.get('direction_plan'),first)
    if errors:
        raise ValueError(errors[0])
    texts = scoped_texts(items,first)
    for turn in case.get('follow_up_turns') or []:
        reply = turn.get('user_reply','')
        if reply and PATTERN.search(reply):
            texts = [a+'。'+b for a,b in zip(texts,scoped_texts(items,reply),strict=True)]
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
        hits = evidence(text)
        transfer = next((w for _,w in hits if w in TRANSFER),None)
        if transfer and item['business_id']!='download':
            raise ValueError('上传或下载不能作为其他业务的方向依据')
        word = transfer or (hits[0][1] if hits else None)
        if word and word in CUES['体验描述'][WORDS[word]] and item['business_id'] not in ('meeting','voip'):
            raise ValueError('通话体验与业务不符')
        policy = rules.assurance_direction(item['business_id'],WORDS[word] if word else '未指定',transfer)
        pending = policy['effective_policy']=='按传输任务确定'
        implicit = word and word in CUES['体验描述'][WORDS[word]]
        policy.update(source='体验推断' if implicit else '用户指定' if word else '方向待定' if pending else '业务默认',
                      evidence=word,scorable=not pending)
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
