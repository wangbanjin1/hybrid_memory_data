"""Build a data-only domain retrieval snapshot and structured references."""
import hashlib
import json
import re
import unicodedata
from pathlib import Path

from src.pipeline.semantic_library import SemanticSample

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data/semantic_library'
DOMAINS = {'体验保障':'experience_assurance', '算网助端':'computing_network_assistance',
           '端网节能':'network_device_energy_saving', '域外':'OOD'}


def read(path):
    return json.loads(path.read_text('utf-8-sig'))


def key(text):
    return re.sub(r'[\W_]', '', unicodedata.normalize('NFKC',text).casefold())


def assemble(base, extra, additions, excluded=()):
    rows=list(base)
    for item in additions:
        sample=SemanticSample.model_validate(item)
        if sample.review_status=='已拒绝':
            continue
        if len(sample.intents)!=1:
            raise ValueError('多意图必须先按原文证据拆分')
        domain=DOMAINS[sample.intents[0].domain]
        ood=domain=='OOD'
        rows.append(dict(sample_id=sample.sample_id,group_id=sample.group_id,
                         text=sample.text,scene_id=domain,domain_id=None if ood else domain,
                         role='ood_reference' if ood else 'domain_positive',
                         scope='OOD' if ood else 'ID',template_id='structured',
                         source_id=sample.sample_id,review_status='pending' if sample.review_status=='待审核' else 'approved',
                         label_status='eligible'))
    ids=set()
    texts={key(t) for t in extra}
    groups={}
    denied={key(t) for t in excluded}
    for i,r in enumerate(rows):
        norm=key(r['text'])
        if not norm or norm in texts or r['sample_id'] in ids:
            raise ValueError('重复或空样例 '+r['sample_id'])
        if i>=len(base) and norm in denied:
            raise ValueError('增量与隔离集重合 '+r['sample_id'])
        if groups.setdefault(r['group_id'],r['scene_id'])!=r['scene_id']:
            raise ValueError('语义组跨场景')
        ids.add(r['sample_id'])
        texts.add(norm)
    return rows


def baseline_reference(row, labels):
    """Project group annotations onto the exact words of each surface form."""
    text = row['text']
    group = row['group_id']
    if row['template_id'] == 'legacy':
        app, service, _ = group.split('/')
        spec = dict(goal=text, action='申请保障', slots={'应用':app, '业务':service})
    else:
        spec = labels[group]
    def evidence(value, start=0):
        pos = text.index(value, start)
        return dict(start=pos, end=pos+len(value), text=value)
    slots = []
    for k,v in spec['slots'].items():
        # In 腾讯视频视频 the second occurrence is the business, not the app suffix.
        start = slots[0]['evidence']['end'] if k=='业务' and '应用' in spec['slots'] else 0
        slots.append(dict(id=str(len(slots)+1),key=k,value=v,
                          operator='定性' if k=='体验要求' else '=', evidence=evidence(v,start)))
    domain = next(k for k,v in DOMAINS.items() if v==row['scene_id'])
    intent = dict(id='1',domain=domain,action=spec['action'],goal=spec['goal'],
                  evidence=evidence(spec['goal']),slot_ids=[s['id'] for s in slots])
    return SemanticSample(sample_id=row['sample_id'], group_id=group, source='domain-v1',
                          text=text, slots=slots, intents=[intent]).model_dump()


def build():
    source=DATA/'source'
    base=read(source/'domain.json')
    extra=read(source/'extra.json')
    additions=read(source/'increment.json')
    excluded=[r['text'] for r in read(source/'probes.json')]
    excluded.extend(r['text'] for r in read(ROOT/'data/intent_training/network.json')['samples'])
    for path in sorted((ROOT/'runs').glob('batch_*/session_inputs.jsonl')):
        for line in path.read_text('utf-8-sig').splitlines():
            turn=json.loads(line)['首轮输入']
            if isinstance(turn,str):
                excluded.append(turn)
    rows=assemble(base,extra,additions,excluded)
    keep={r['sample_id'] for r in rows[len(base):]}
    labels=read(source/'group_labels.json')
    records=[baseline_reference(r,labels) for r in base if r['scene_id']!='in_network_intent']
    records.extend(SemanticSample.model_validate(r).model_dump() for r in additions if r['sample_id'] in keep)
    if [(r['sample_id'],r['text']) for r in records] != [
        (r['sample_id'],r['text']) for r in rows if r['scene_id']!='in_network_intent']:
        raise ValueError('检索与标注记录错位')
    folder=DATA/'release'
    folder.mkdir(exist_ok=True)
    manifest=dict(version='domain-extension-20261231',experimental=True,
                  baseline=len(base),added=len(keep),structured=len(records),indexed_rows=len(rows),
                  extra_ood=len(extra),sha256={})
    for name,obj in [('samples.json',dict(samples=rows)),('references.json',records),('ood_extra.json',extra),
                     ('manifest.json',manifest)]:
        content=(json.dumps(obj,ensure_ascii=False,indent=2)+'\n').encode()
        (folder/name).write_bytes(content)
        if name!='manifest.json':
            manifest['sha256'][name]=hashlib.sha256(content).hexdigest()
    print(manifest)


if __name__=='__main__':
    build()
