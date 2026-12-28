"""Verify and assemble the standalone 2,000-row training export."""
from collections import Counter, defaultdict
import json
import re
from scripts.network_scale import nt, WORK, APPS, dump
from scripts.intent_training import grams
from scripts.network_increment import history_row


class Index:
    def __init__(self, texts=()):
        self.postings = defaultdict(list)
        self.sizes = []
        for t in texts:
            self.add(t)

    def add(self,t):
        g = grams(t)
        for token in g:
            self.postings[token].append(len(self.sizes))
        self.sizes.append(len(g))

    def nearest(self,t):
        g = grams(t)
        hits = Counter(i for x in g for i in self.postings.get(x,()))
        return max(((v/(len(g)+self.sizes[i]-v),i) for i,v in hits.items()),default=(0,-1))


def clean(text,item):
    if item['plan'][1]==['拒识']:
        text=re.sub('，(?:另外|顺便|这个应该|这个不在|这块不是|我要找能).*|？我知道这属于.*','。',text)
        return text
    text=re.sub(r'，这个offline.*|，麻烦尽快，我这边挺高兴.*|。说实话这要求.*|？另外顺便问.*','。',text)
    return text.replace('先随便说一句，','').replace('从[每天]','[每天]')


def assemble(strict=True):
    data = nt.rows(nt.OUT/'network.jsonl')
    raw = nt.load(WORK/'business.json')
    rejects = nt.load(WORK/'reject.json')
    edits = nt.load(WORK/'edits.json') if (WORK/'edits.json').exists() else {}
    items = nt.load(WORK/'plans.json')+nt.load(WORK/'reject_plans.json')
    blockers=[]
    for j,item in enumerate(items):
        k=str(j)
        text=edits.get(k) or (raw.get(k) if j<1728 else rejects.get(str(j-1728)))
        if not text:
            blockers.append(j)
            continue
        text=clean(text,item)
        row=nt.package(j,item['plan'],item['bindings'],text,APPS)
        row.update(id=f'network-{j//144+1:03}-{j%144+1:03}',planned_paths=item['planned_paths'])
        data.append(row)
    print('rows',len(data),'missing',len(blockers),blockers[:12])
    if strict and blockers:
        raise ValueError(blockers)
    return data


def validate(data):
    assert len(set(r['id'] for r in data))==len(data)
    for r in data:
        assert ''.join(t['word'] for t in r['tokens'])==r['text']
        assert len(r['intents'])==r['intent_count']
        for t in r['tokens']:
            assert r['text'][t['start']:t['end']]==t['word']
            if not t['slot_id']:
                assert t['bio']=='O' and not t['owners']
        for s in r['slots']:
            assert r['text'][s['start']:s['end']]==s['value']
            assert [i['id'] for i in r['intents'] if s['id'] in i['slots']]==s['owners']
            parts=[t for t in r['tokens'] if t['slot_id']==s['id']]
            assert ''.join(t['word'] for t in parts)==s['value']
            for j,t in enumerate(parts):
                assert t['owners']==s['owners'] and t['bio']==('I-' if j else 'B-')+s['type']
    keys=[history_row(r)[0] for r in data if r['structure']!='域外拒识']
    assert len(keys)==len(set(keys))


def check(data):
    refs = [str(r['首轮输入']) for f in (nt.ROOT/'runs').glob('batch_*/session_inputs.jsonl') for r in nt.rows(f)]
    assert refs
    previous=[r['text'] for name in ('train.jsonl','slots.jsonl') for r in nt.rows(nt.OUT/name)]
    peaks={}
    bad=[]
    for name,src in [('训练集内部',[]),('评测集',refs),('历史训练集',previous)]:
        idx=Index(src)
        peak=0
        for i,row in enumerate(data):
            value,other=idx.nearest(row['text'])
            if value>=.80:
                bad.append([row['id'],name,other,value])
            peak=max(peak,value)
            if name=='训练集内部':
                idx.add(row['text'])
        peaks[name]=round(peak,4)
    dump(WORK/'similar.json',bad)
    print('similar',len(bad),peaks)
    return dict(reference_count=len(refs),threshold=.8,max_similarity=peaks),bad


def repair():
    from scripts.network_scale import render, SYSTEM
    items=nt.load(WORK/'plans.json')
    bad=nt.load(WORK/'similar.json')
    indices=[]
    for rid,*_ in bad:
        _,b,i=rid.split('-')
        j=(int(b)-1)*144+int(i)-1
        assert j<1728
        indices.append(j)
    if not indices:
        return
    path=WORK/f'rewrite_{len(indices)}_{indices[-1]}.json'
    render([items[j] for j in indices],path,SYSTEM+"""
重点改写各分句内部的非槽位措辞，禁止使用“有两件事”“帮我安排”“另外”“同时生效”“我想提前约一下”“麻烦啦”。可以使用分项短句、时间表、列举、问句、细说场景等不同表达，额外背景必须简短。要求明确每个时间的作用范围。""")
    edits=nt.load(WORK/'edits.json')
    for k,v in nt.load(path).items():
        edits[str(indices[int(k)])]=v
    dump(WORK/'edits.json',edits)


def release():
    data=assemble()
    validate(data)
    assert Counter(r['structure'] for r in data)=={
        '单场景单意图':624,'单场景多意图':624,'多场景多意图':624,'域外拒识':128}
    combined=set()
    for i in range(12):
        start=168+i*144
        cross={history_row(r)[2] for r in data[start:start+144] if r['intent_count']>1}
        print('增量批',i+1,'场景搭配 × 句式 × 时间归属',len(cross),'/ 84')
        combined.update(cross)
        assert len({c[1:] for c in cross})==12
    assert len(combined)==84
    isolation,bad=check(data)
    if bad:
        raise ValueError('仍有近重复样本，请先检查 similar.json')
    bundle=nt.load(nt.OUT/'network.json')
    bundle.update(samples=data,isolation=isolation)
    dest=nt.OUT/'network_2000.jsonl'
    tmp=dest.with_suffix('.jsonl.tmp')
    tmp.write_text(''.join(json.dumps(r,ensure_ascii=False,separators=(',',':'))+'\n' for r in data),encoding='utf8')
    if nt.rows(tmp)!=data:
        raise ValueError('导出文件与内存数据不一致')
    tmp.replace(dest)
    dump(nt.OUT/'network_2000.json',bundle)


if __name__=='__main__':
    release()
