"""Project rendered value spans onto slot and component BIO labels."""
import re

DOMAIN = '意图生成体验保障'
KEYS = {
    '分辨率': '分辨率|画质', '时延': '时延|延迟', '上行速率': '上行速率|上传速率',
    '日期': '日期|时间', '开始时间': '开始时间', '结束时间': '结束时间',
    '持续时长': '持续时长|持续时间|时长', '应用': '应用|软件',
}
PREFIX = {
    '分辨率': '不要|不用|优先用|优先|改成|改用|要|首选|或者|不行就降级到|不行就降到|不行再用|不行就退到|不行的话再用|不行的话|选|用',
    '时延': '不超过|不低于|高于|小于|低于|少于|不得超过|不高于',
    '上行速率': '比上次提高|不低于|不高于|不超过|高于|低于|至少|至多',
    '开始时间': '从|自', '结束时间': '到|截至|至', '持续时长': '持续|总共|共',
    '日期': '从|定在',
}
SUFFIX = {'开始时间': '开始|起', '结束时间': '结束', '上行速率': '以上|以下', '持续时长': '以内|内'}
UNITS = {'持续时长': '小时|分钟|秒', '上行速率': '兆|Mbps', '时延': '毫秒|ms'}


def label_roles(row, codes):
    text = row['text']
    network = {i['id'] for i in row['intents'] if i['domain'] == DOMAIN}
    spans = []
    prev = 0
    for s in sorted(row['slots'], key=lambda x: x['start']):
        a, b, name = s['start'], s['end'], s['type']
        if not network.intersection(s['owners']):
            spans.append((a,b,'VALUE',s))
            prev = b
            continue
        left = text[prev:a]
        if name in KEYS:
            keys = list(re.finditer(KEYS[name], left))
            if keys and not re.search('[，。；！？、]', left[keys[-1].end():]):
                k = keys[-1]
                spans.append((prev+k.start(),prev+k.end(),'KEY',s))
                left = left[k.end():]
        if name in PREFIX and (op := re.search('(' + PREFIX[name] + ')$', left)):
            spans.append((a-len(op[0]),a,'OPERATOR',s))
        if name in UNITS and (unit := re.search('(' + UNITS[name] + ')$', s['value'])):
            split = b-len(unit[0])
            spans.extend([(a,split,'VALUE',s),(split,b,'UNIT',s)])
        else:
            spans.append((a,b,'VALUE',s))
        prev = b
        if name in SUFFIX and (op := re.match(SUFFIX[name], text[b:])):
            prev += len(op[0])
            spans.append((b,prev,'OPERATOR',s))

    # Preserve dictionary boundaries for values and outside words. Split at
    # semantic boundaries and keep explicit keys, operators and units atomic.
    cuts = {t['start'] for t in row['tokens']} | {len(text)}
    parts = {}
    for a,b,role,s in spans:
        if a>=b or any(p in parts for p in range(a,b)):
            raise ValueError(f'角色边界冲突 {text[a:b]}')
        cuts.update((a,b))
        if role != 'VALUE' or s['type'] in ('分辨率','持续时长'):
            cuts.difference_update(range(a+1,b))
        for p in range(a,b):
            parts[p] = (a,role,s)
    result = []
    points = sorted(cuts)
    for a,b in zip(points,points[1:]):
        t = dict(start=a,end=b,word=text[a:b],bio='O',value_bio='O',role_bio='O',
                 owners=[],slot_id=None,role_bio_by_intent={})
        if a in parts:
            start,role,s = parts[a]
            inside = s['start'] <= a < s['end']
            owners = [i for i in s['owners'] if inside or i in network]
            code = codes[s['type']]
            if inside:
                t['value_bio'] = ('B-' if a==s['start'] else 'I-') + code
            same = result and result[-1]['slot_id']==s['id']
            tag = ('B-' if start==a else 'I-') + role
            t.update(bio=('I-' if same else 'B-')+code,role_bio=tag,
                     owners=owners,slot_id=s['id'],role_bio_by_intent={
                         str(i): tag if i in network else ('B-' if a==s['start'] else 'I-')+'VALUE'
                         for i in owners})
        result.append(t)
    return result
