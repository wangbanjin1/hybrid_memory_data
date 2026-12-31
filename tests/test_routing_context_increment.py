import json
from collections import defaultdict

from scripts.routing_context import DEFAULT, ROOT, read, digest, stats
from scripts.routing_context_increment import CONFIG, BASE


def load(batch):
    folder=BASE/batch
    data=folder/'samples.jsonl'
    manifest=read(folder/'manifest.json')
    assert digest(data)==manifest['samples_hash']
    return manifest,[json.loads(s) for s in data.read_text('utf8').splitlines()]


cfg=read(CONFIG)
meta,rows=load(cfg['batch_id'])
parent,original=load(cfg['parent'])
base=read(DEFAULT)
source=ROOT/'data/intent_training'/base['source_batch']/'network.json'
samples={s['id']:s for s in read(source)['samples']}


def test_increment_frozen_sources_and_uniqueness():
    assert meta['config_hash']==digest(CONFIG)
    assert meta['source_hash']==parent['source_hash']==digest(source)
    assert len(rows)==1000 and len(meta['provenance'])==714
    assert all(meta[k]==v for k,v in stats(rows).items())
    assert not set(parent['provenance']).intersection(meta['provenance'])
    assert len({r['id'] for r in rows+original})==1050
    assert len({json.dumps(r['input'],sort_keys=True) for r in rows+original})==1050
    excluded={x['id'] for x in meta['excluded']}
    assert len(excluded)==8 and all(x['subtasks']==2 for x in meta['excluded'])
    assert not excluded.intersection(meta['provenance'])


def test_rag_never_overrides_visible_history_or_source():
    scenes={'意图生成体验保障':'体验保障','算网助端(toC)':'算网助端','端网意图节能':'端网节能'}
    controls=defaultdict(set)
    for r in rows:
        s=samples[r['group_id']]
        inp=r['input']
        assert inp['text']==s['text']
        assert 'previous' not in inp and 'routing' not in inp
        for key in ('tokens','entities','slots','intent_labels','intent_count','slot_relations','entity_relations'):
            assert r['target'][key]==s[key]
        for t in r['target']['tokens']:
            assert inp['text'][t['start']:t['end']]==t['word']
        history=inp.get('history_candidates',[])
        assert bool(history)==('历史' in r['variant'])
        assert ('rag' in inp)==('检索' in r['variant'])
        route=r['target']['routing']
        links=r['target']['history_links']
        assert all(h['turn']<4 and h['start_time']<=inp['as_of']<h['end_time'] for h in history)
        controls[(r['group_id'],json.dumps(history))].add(json.dumps(r['target'],sort_keys=True))
        if s['scope']=='RESUME':
            valid=[h for h in history if h['business']=='视频会议' and h['status']=='生效中']
            if len(valid)==1:
                assert valid[0]['application']==s['input']['previous']['应用']
                assert route['decision']=='复用历史场景' and route['scene']=='体验保障'
                assert [l['task'] for l in links]==[route['task']]==[valid[0]['task_id']]
                continue
            assert route['decision']=='澄清' and not route['scene']
        elif s['scope']=='OOD':
            assert route['decision']=='域外拒识' and not route['scene']
        else:
            assert route['decision']=='确认场景' and route['scene']==scenes[s['domains'][0]]
        assert not links and route['task'] is None
    assert all(len(v)==1 for v in controls.values())


def test_retrieval_bank():
    library=read(ROOT/base['library'])
    bank={r['sample_id']:r['text'] for r in library['samples']}
    bank.update({f'extra-{i:02}':s for i,s in enumerate(read(ROOT/base['extra']))})
    for row in rows:
        hit=row['input'].get('rag')
        if hit:
            assert bank[hit['sample_id']]==hit['text']!=row['input']['text']
            assert -1<=hit['similarity']<=1 and hit['margin']>=0
