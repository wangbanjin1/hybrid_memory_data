import hashlib
from collections import Counter

import pytest
from scripts.intent_training import ARCHIVE
from scripts.semantic_training import BIO_TYPES, OUT, build, export, package, plans, rows
from src.pipeline.stock_factors import load


def test_archive_and_active_cohort():
    for name, digest in load(ARCHIVE/'sha256.json').items():
        assert hashlib.sha256((ARCHIVE/name).read_bytes()).hexdigest() == digest
    assert len(rows(ARCHIVE/'network_2000.jsonl')) == 2000
    assert {p.name for p in OUT.glob('*.json*')} == {'network.json','network.jsonl'}
    bundle = load(OUT/'network.json')
    data = rows(OUT/'network.jsonl')
    assert data == bundle['samples'] and bundle['version'] == 2
    assert len({r['id'] for r in data}) == len({r['text'] for r in data}) == 50
    assert Counter(r['structure'] for r in data) == {
        '单场景单意图':16,'单场景多意图':16,'多场景多意图':16,'域外拒识':2}
    assert {r['render_source'] for r in data} == {bundle['model']} == {'deepseek-v4.1-flash'}
    fresh = build(cloud=False)
    with pytest.raises(ValueError, match='只允许百炼'):
        export(fresh)
    assert fresh['isolation']['reference_count'] == 2044
    for r, original in zip(data,fresh['samples'],strict=True):
        assert r['intents'] == original['intents']
        assert r['slot_relations'] == original['slot_relations']
        assert ''.join(t['word'] for t in r['tokens']) == r['text']
        for s, planned in zip(r['slots'], original['slots'],strict=True):
            assert r['text'][s['start']:s['end']] == s['value']
            assert dict(s,start=planned['start'],end=planned['end']) == planned
            tokens = [t for t in r['tokens'] if t['slot_id']==s['id']]
            assert ''.join(t['word'] for t in tokens) == s['value']
            for n,t in enumerate(tokens):
                assert t['bio']==('I-' if n else 'B-')+BIO_TYPES[s['type']]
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
    case=next(r for r in data if '不要1080P' in r['text'])
    reject, select, limit = [s for s in case['slots'] if s['type'] in ('分辨率','时延')][:3]
    assert reject['operator']=='!=' and reject['value']=='1080P'
    assert select['canonical']=='2K'
    assert (limit['operator'],limit['canonical'],limit['unit'])==('<',50,'ms')
    p=next(p for p in plans() if p[1]=='只问不办')
    for wrong in [p[2].replace('只咨询，先别执行。',''),p[2].replace('[','[额外',1),p[2]+'不要补参数']:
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
    assert len(counts) == 24 and set(counts.values()) == {2}


def test_contradictory_times_and_changed_date_fail():
    from scripts.training_time import time_truth
    with pytest.raises(ValueError, match='矛盾'):
        time_truth([dict(group='时间',type=k,canonical=v) for k,v in
                    [('开始时间','09:00'),('结束时间','10:00'),('持续时长',90)]])
    p = next(p for p in plans() if '[下周一' in p[2])
    with pytest.raises(ValueError):
        package(0,p,p[2].replace('[下周一','下[下周一'),'test')
