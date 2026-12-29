"""Offline checks for the independent intent-training pilot."""
from collections import Counter
from itertools import combinations

import pytest

from scripts.intent_training import (
    ARCHIVE as OUT, BusinessRuleEngine, annotate, expand, features, isolate,
    load, load_config, plans, rows, tokenize,
)


def test_pilot_labels():
    bundle = load(OUT / 'pilot.json')
    data = rows(OUT / 'train.jsonl')
    assert bundle['samples'] == data
    assert len({r['id'] for r in data}) == len(data) == 146
    for row in data:
        text, slots = row['text'], row['slots']
        assert ''.join(t['word'] for t in row['tokens']) == text
        assert row['intent_count'] == len(row['intents'])
        assert set(row['intent_labels']) == {i['label'] for i in row['intents']}
        assert {(e['source'], e['target']) for e in row['relations']} == set(
            combinations(range(1, row['intent_count']+1), 2))
        for tok in row['tokens']:
            assert tok['word'] == text[tok['start']:tok['end']]
            if not tok['slot_id']:
                assert tok['bio'] == 'O' and tok['owners'] == []
        for s in slots:
            tokens = [t for t in row['tokens'] if t['slot_id'] == s['id']]
            assert ''.join(t['word'] for t in tokens) == text[s['start']:s['end']] == s['value']
            assert [t['bio'] for t in tokens] == ['B-'+s['type']] + ['I-'+s['type']]*(len(tokens)-1)
            assert all(t['owners'] == s['owners'] for t in tokens)
            assert s['owners'] == [i['id'] for i in row['intents'] if s['id'] in i['slots']]
    assert data[0]['slots'][0]['owners'] == [1, 2]
    assert data[0]['intent_count'] == 2 and data[0]['intent_labels'] == ['新建']


def test_selection_reproducible():
    apps = BusinessRuleEngine(load_config()['business_rules']).apps
    base = list(plans())
    selected, report = expand(base, apps)
    assert len(selected) == 36 and max(Counter(p[0] for p in selected).values()) <= 3
    assert len({frozenset(features(p, apps)) for p in selected}) == 36
    assert report == load(OUT / 'pilot.json')['planning']
    assert report['selected']['mean'] > report['baseline']['mean']
    assert report['selected']['minimum'] > report['baseline']['minimum']


def test_reject_leak_or_bad_span():
    with pytest.raises(ValueError):
        isolate([dict(id='one',text='帮我开保障。')],['帮我开保障'])
    with pytest.raises(ValueError):
        tokenize('腾讯会议',[dict(start=0,end=2)],['腾讯会议'])
    p = next(plans())
    with pytest.raises(ValueError):
        annotate(p, p[-1].replace('[明天]', ''), {})
    with pytest.raises(ValueError):
        annotate(p, p[-1].replace('[腾讯会议]', '[王者荣耀]'), {})


def test_domain_and_expression_coverage():
    from scripts.intent_domains import DOMAINS, STYLES

    data = rows(OUT / 'train.jsonl')
    assert Counter(r['structure'] for r in data) == {
        '单场景单意图': 48, '单场景多意图': 48, '多场景多意图': 48, '域外拒识': 2,
    }
    for r in data:
        assert r['domains'] == list(dict.fromkeys(i['domain'] for i in r['intents']))
        assert (len(r['domains']) > 1) == (r['structure'] == '多场景多意图')
        if r['structure'] == '单场景单意图':
            assert r['intent_count'] == 1
        if r['structure'] == '单场景多意图':
            assert r['intent_count'] > 1
    cross = [r for r in data if len(r['domains']) > 1]
    assert Counter(r['pattern'] for r in cross) == {style: 8 for style in STYLES}
    assert Counter(tuple(r['domains']) for r in cross) == {
        combo: total for size,total in ((2,6),(3,3)) for combo in combinations(DOMAINS,size)
    }
    for r in cross:
        if r['pattern'] == '时间前置':
            assert r['slots'][0]['owners'] == list(range(1, r['intent_count']+1))
        if r['pattern'] == '只问不办':
            assert all(i['label'] == '咨询' for i in r['intents'])
        if r['pattern'] == '先后安排':
            assert all('顺序依赖' in e['labels'] for e in r['relations'])


def test_cloud_compute_requires_evidence_in_same_intent():
    from scripts.intent_elements import evidence

    data = rows(OUT / 'train.jsonl')
    cloud = [(r,i) for r in data for i in r['intents'] if i['scene']=='云电脑']
    assert len(cloud)==5
    for row, intent in cloud:
        assert set(intent['evidence']) == {'终端','本地限制','算力','操作','对象'}
        assert evidence(intent,row['slots'],row['text']) == intent['evidence']
        wrong_owner = [dict(s,owners=[99]) if s['type']=='本地限制' else s for s in row['slots']]
        with pytest.raises(ValueError):
            evidence(intent,wrong_owner,row['text'])
    row,intent=next((r,i) for r,i in cloud if r['id']=='train-099')
    for action in ('打开','保障带宽'):
        wrong_action=[dict(s,value=action) if s['type']=='操作' and intent['id'] in s['owners']
                      else s for s in row['slots']]
        with pytest.raises(ValueError):
            evidence(intent,wrong_action,row['text'])
    with pytest.raises(ValueError):
        evidence(intent,row['slots'],row['text'].replace('帮我借用','不要借用'))
