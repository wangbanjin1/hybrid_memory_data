import hashlib
from collections import Counter

import pytest
from scripts.intent_training import ARCHIVE
from scripts.semantic_training import BIO_TYPES, OUT as LIVE, build, export, package, plans, rows

# Frozen v2 cohort for the original generator and its physical coverage contract.
OUT = LIVE / 'batch_20261230_152701'
from src.pipeline.stock_factors import load


def test_archive_and_v2_cohort():
    for name, digest in load(ARCHIVE/'sha256.json').items():
        assert hashlib.sha256((ARCHIVE/name).read_bytes()).hexdigest() == digest
    assert len(rows(ARCHIVE/'network_2000.jsonl')) == 2000
    assert {p.name for p in LIVE.glob('*.json*')} == {'network.json','network.jsonl'}
    bundle = load(OUT/'network.json')
    data = rows(OUT/'network.jsonl')
    assert data == bundle['samples'] and bundle['version'] == 2
    assert len({r['id'] for r in data}) == len({r['text'] for r in data}) == len(data)
    assert len(data)>=50 and len(data)%50==0
    from scripts.routing_increment import delta, validate_tokens
    from scripts.routing_physics import audit_batch
    for start in range(0,len(data),50):
        batch=data[start:start+50]
        quality=audit_batch(batch)
        if 'batches' in bundle:
            meta=bundle['batches'][start//50]
            assert meta['quality']==quality
            assert all(meta[k]==v for k,v in delta(data[:start],batch).items())
        for r in batch:
            validate_tokens(r)
    data=data[:50]
    assert Counter(r['structure'] for r in data) == {
        '单场景单意图':16,'单场景多意图':16,'多场景多意图':16,'域外拒识':2}
    assert {r['render_source'] for r in data} == {bundle['model']} == {'deepseek-v4.1-flash'}
    fresh = build(cloud=False)
    with pytest.raises(ValueError, match='只允许百炼'):
        export(fresh)
    assert fresh['isolation']['reference_count'] == 2044
    original_rows=[]
    data=bundle['samples']
    for start in range(0,len(data),50):
        meta=bundle['batches'][start//50]
        source=meta.get('plan_snapshot') or plans(meta['seed'],data[:start])
        original_rows.extend(package(start+i,p,p[2],'test') for i,p in enumerate(source))
    for r, original in zip(data,original_rows,strict=True):
        assert r['intents'] == original['intents']
        assert r['slot_relations'] == original['slot_relations']
        assert ''.join(t['word'] for t in r['tokens']) == r['text']
        for s, planned in zip(r['slots'], original['slots'],strict=True):
            assert r['text'][s['start']:s['end']] == s['value']
            assert dict(s,start=planned['start'],end=planned['end']) == planned
            tokens = [t for t in r['tokens'] if t['slot_id']==s['id'] and t['value_bio']!='O']
            assert ''.join(t['word'] for t in tokens) == s['value']
            for n,t in enumerate(tokens):
                assert t['value_bio']==('I-' if n else 'B-')+BIO_TYPES[s['type']]
                assert t['owners']==s['owners']
        assert all(t['bio']=='O' for t in r['tokens'] if t['slot_id'] is None)
        for edge in r['slot_relations']:
            a,b = [r['slots'][edge[k]-1] for k in ('source','target')]
            assert set(a['owners']) & set(b['owners'])
        for i in r['intents']:
            assert i['execution_allowed'] == (r['pattern']!='只问不办')
            assert i['slots']==[s['id'] for s in r['slots'] if i['id'] in s['owners']]
            for k in i['effective_slots']:
                assert r['slots'][k-1]['role'] not in ('已纠正','排除','备选','候选')


def test_english_bio_vocabulary():
    assert len(set(BIO_TYPES.values())) == len(BIO_TYPES)
    assert all(v.isascii() and v.isupper() for v in BIO_TYPES.values())
    assert [BIO_TYPES[k] for k in ('日期','开始时间','应用','分辨率','时延')] == [
        'DATE','START_TIME','APP','RESOLUTION','LATENCY']


def test_semantic_boundaries():
    data = rows(OUT/'network.jsonl')
    case = next(r for r in data if any(s['role']=='排除' for s in r['slots']))
    reject = next(s for s in case['slots'] if s['role']=='排除')
    edge = next(e for e in case['slot_relations'] if e['source']==reject['id'] and e['type']=='新值替换旧值')
    select = case['slots'][edge['target']-1]
    assert reject['operator']=='!=' and select['operator']=='='
    assert reject['value']!=select['value'] and select['owners']==reject['owners']
    limits = [s for r in data for s in r['slots'] if s['type']=='时延']
    assert {s['operator'] for s in limits}=={'<','<='}
    ranges=[]
    for row in data:
        for edge in row['slot_relations']:
            if edge['type']!='区间上下界关联':
                continue
            low,high=[row['slots'][edge[k]-1] for k in ('source','target')]
            assert high['owners']==low['owners'] and high['type']==low['type']=='上行速率'
            assert low['operator'] in ('>','>=') and high['operator'] in ('<','<=')
            assert high['canonical']>low['canonical']
            ranges.append(row['intents'][low['owners'][0]-1]['scene'])
    assert set(ranges)=={'直播','文件传输'}
    assert all(s['unit']=='ms' and s['value']==str(s['canonical'])+'毫秒' for s in limits)
    p=next(p for p in plans() if p[1]=='只问不办')
    for wrong in [p[2].replace('[','',1),p[2].replace('[','[额外',1),p[2]+'不要补参数']:
        with pytest.raises(ValueError):
            package(0,p,wrong,'test')


def test_time_evidence_and_shared_ownership():
    from scripts.training_time import TREE, START, END, LENGTH, minutes
    rows_ = rows(OUT/'network.jsonl')
    counts = Counter()
    for row in rows_:
        assert set(row['factor_paths']) <= TREE
        ts = [s for s in row['slots'] if s['group'] == '时间']
        truth = row['time_truth']
        if not row['intent_count']:
            assert not ts and truth is None
            continue
        explicit = {s['type']:s['canonical'] for s in ts}
        assert truth['explicit'] == explicit
        assert all(s['owners'] == list(range(1,row['intent_count']+1)) for s in ts)
        assert all(('共享时间' in rel['labels']) == bool(ts) for rel in row['relations'])
        mask = tuple(k in explicit for k in (START, END, LENGTH))
        counts[row['structure'], mask] += 1
        assert not explicit.keys() & truth['derived'].keys()
        if sum(mask) >= 2:
            merged = explicit | truth['derived']
            assert not truth['unresolved']
            assert minutes(merged[END])-minutes(merged[START]) == merged[LENGTH] > 0
        else:
            assert not truth['derived']
            assert set(truth['unresolved']) == {START, END, LENGTH} - explicit.keys()
    assert len(counts) == 24 and set(counts.values()) == {2*(len(rows_)//50)}


def test_contradictory_times_and_changed_date_fail():
    from scripts.training_time import time_truth
    with pytest.raises(ValueError, match='矛盾'):
        time_truth([dict(group='时间',type=k,canonical=v) for k,v in
                    [('开始时间','09:00'),('结束时间','10:00'),('持续时长',90)]])
    p = next(p for p in plans() if '[下周一' in p[2])
    with pytest.raises(ValueError):
        package(0,p,p[2].replace('[下周一','下[下周一'),'test')


def test_routing_roles_by_owner():
    observed = set()
    shared_unit = False
    for row in rows(OUT/'network.jsonl'):
        domains = {i['id']:i['domain'] for i in row['intents']}
        previous = None
        for t in row['tokens']:
            assert row['text'][t['start']:t['end']] == t['word']
            assert set(t['role_bio_by_intent']) == set(map(str,t['owners']))
            if not t['owners']:
                assert t['role_bio'] == t['bio'] == 'O'
            for i in t['owners']:
                tag = t['role_bio_by_intent'][str(i)]
                if domains[i]=='意图生成体验保障':
                    assert tag == t['role_bio']
                    observed.add(tag.split('-')[1])
                else:
                    assert tag in {'B-VALUE','I-VALUE'}
                    shared_unit |= t['role_bio']=='B-UNIT' and tag=='I-VALUE'
            for field in ('bio','role_bio'):
                if t[field].startswith('I-'):
                    assert previous and previous['slot_id']==t['slot_id']
                    assert previous[field][2:]==t[field][2:]
            previous = t
    assert observed == {'KEY','OPERATOR','VALUE','UNIT'}
    assert shared_unit


def test_latency_components():
    from scripts.routing_roles import label_roles
    row = dict(text='时延不超过50毫秒',intents=[dict(id=1,domain='意图生成体验保障')],
               slots=[dict(type='时延',id=1,owners=[1],start=5,end=9,value='50毫秒')],
               tokens=[dict(start=i) for i in (0,2,5,7)])
    tokens = label_roles(row,BIO_TYPES)
    assert [t['word'] for t in tokens] == ['时延','不超过','50','毫秒']
    assert [t['bio'] for t in tokens] == ['B-LATENCY'] + ['I-LATENCY']*3
    assert [t['role_bio'] for t in tokens] == ['B-KEY','B-OPERATOR','B-VALUE','B-UNIT']


def test_operator_change_rejected_even_when_values_match():
    from scripts.training_render import verify
    for index,row in enumerate(rows(OUT/'network.jsonl')):
        strict = next((s for s in row['slots'] if s['type']=='时延' and s['operator']=='<'),None)
        if not strict:
            continue
        marked = row['text']
        for slot in sorted(row['slots'],key=lambda x:-x['start']):
            a,b = slot['start'],slot['end']
            marked = marked[:a]+'['+marked[a:b]+']'+marked[b:]
        verify(index,row,marked)
        bad = marked.replace('低于['+strict['value']+']','不超过['+strict['value']+']')
        assert bad != marked
        with pytest.raises(ValueError,match='必须紧贴低于'):
            verify(index,dict(row,text=bad.replace('[','').replace(']','')),bad)
        return
    pytest.fail('未覆盖严格时延上界')
