from collections import Counter
from scripts.intent_training import ARCHIVE as OUT
from scripts.network_training import DOMAINS, TAG, rows, load, plans

DATA = rows(OUT / 'network.jsonl')


def test_training_scope():
    assert DATA == load(OUT / 'network.json')['samples']
    assert len({r['text'] for r in DATA}) == 168
    assert Counter(r['structure'] for r in DATA) == {
        '单场景单意图':48, '单场景多意图':48, '多场景多意图':48, '域外拒识':24}
    intents = [i for r in DATA for i in r['intents'] if i['domain'] != '域外']
    assert Counter(i['domain'] for i in intents) == dict.fromkeys(DOMAINS,84)
    assert len({i['scene'] for i in intents}) == 19


def test_slot_alignment():
    for r,(plan,bindings) in zip(DATA,plans(),strict=True):
        assert r['intent_count'] == len(bindings)
        assert [(s['type'],s['owners'],s['value']) for s in r['slots']] == [
            (k,list(map(int,owners)),v) for k,owners,v in TAG.findall(plan[3])]
        assert ''.join(t['word'] for t in r['tokens']) == r['text']
        for s in r['slots']:
            assert r['text'][s['start']:s['end']] == s['value']
            tokens = [t for t in r['tokens'] if t['slot_id']==s['id']]
            assert ''.join(t['word'] for t in tokens) == s['value']
            for j,t in enumerate(tokens):
                assert t['bio'] == ('I-' if j else 'B-') + s['type']
                assert t['owners'] == s['owners']


def test_network_evidence():
    for r in DATA:
        text = r['text']
        assert not any(w in text for w in ('权益营销','提速包','流量包','云电脑','网内智能服务这边'))
        if [i['domain'] for i in r['intents']] == ['端网意图节能']*2:
            assert [i['evidence']['终端'] for i in r['intents']] == ['主力手机','备用手机']
        for i in r['intents']:
            if i['scene']=='授权跨端记忆共享':
                assert '授权' in text and '我自己的眼镜' in text
            if i['scene']=='弱网本地接管':
                assert '网络变差时' in text and '手机本地小模型' in text
            if i['scene']=='网络恢复回切':
                assert '网络恢复后' in text and '切回网侧大模型' in text
