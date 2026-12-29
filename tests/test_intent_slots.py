"""Training-only slot contracts and distribution of the three-domain batch."""
from collections import Counter
from copy import deepcopy
from itertools import combinations

import pytest
from scripts.intent_training import ARCHIVE as OUT
from scripts.intent_slots import ACTIVE, load, rows, validate_slots


def test_slot_batch():
    samples = rows(OUT/'slots.jsonl')
    assert samples == load(OUT/'slots.json')['samples']
    assert Counter(r['structure'] for r in samples) == {
        '单场景单意图':12, '单场景多意图':12, '多场景多意图':12}
    assert Counter(i['domain'] for r in samples for i in r['intents']) == dict.fromkeys(ACTIVE,21)
    assert Counter(tuple(r['domains']) for r in samples if len(r['domains'])>1) == {
        x:3 for n in (2,3) for x in combinations(ACTIVE,n)}
    assert len({i['scene'] for r in samples for i in r['intents']}) == 26
    for r in samples:
        assert ''.join(t['word'] for t in r['tokens']) == r['text']
        for s in r['slots']:
            assert r['text'][s['start']:s['end']] == s['value']
            tokens = [t for t in r['tokens'] if t['slot_id']==s['id']]
            assert ''.join(t['word'] for t in tokens)==s['value']
            assert tokens[0]['bio']=='B-'+s['type']
            assert all(t['bio']=='I-'+s['type'] for t in tokens[1:])
            assert all(t['owners']==s['owners'] for t in tokens)
            assert s['owners']==[i['id'] for i in r['intents'] if s['id'] in i['slots']]
        for i in r['intents']:
            copy=deepcopy(i)
            validate_slots(copy,r['slots'])
            assert copy==i
            assert all(i['slot_groups'].values())
            assert sorted(sum(i['slot_groups'].values(),[]))==i['slots']


def test_bad_params_or_time_rejected():
    row = rows(OUT/'slots.jsonl')[0]
    for kind,patch in [('结束时间',dict(value='上午十一点',normalized='01:00')),
                      ('画质',dict(type='显存下限',value='至少8GB')),
                      ('画质',dict(value='1000秒'))]:
        slots=[{**s,**patch} if s['type']==kind else s for s in row['slots']]
        with pytest.raises(ValueError):
            validate_slots(row['intents'][0],slots)
