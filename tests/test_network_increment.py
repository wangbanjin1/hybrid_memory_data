from collections import Counter
from scripts.intent_training import ARCHIVE
from scripts.network_increment import nt, plan, staged, history_row, make_requests, PATHS


def test_two_independent_training_increments():
    history = nt.rows(ARCHIVE/'network.jsonl')
    keys = {history_row(r)[0] for r in history if r['structure']!='域外拒识'}
    counts = Counter()
    for r in history:
        if r['structure']!='域外拒识':
            counts.update(history_row(r)[1])
    assert len({(r['expression'],history_row(r)[2][-1]) for r in history if r['intent_count']>1})==6
    for seed in (410,411):
        items = plan(history,seed)
        requests = make_requests(items)
        batch = staged(items,{k:v['原句'] for k,v in requests.items()},seed)
        assert Counter(r['structure'] for r in batch)==dict.fromkeys(
            ['单场景单意图','单场景多意图','多场景多意图'],48)
        for item,row in zip(items,batch,strict=True):
            key,units,cross = history_row(row)
            assert key not in keys
            keys.add(key)
            assert item['new_units']==len(units-counts.keys())
            counts.update(units)
            assert set(item['planned_paths']).issubset(PATHS.values())
            assert item['time_mode']==cross[-1]
            if row['intent_count']==1:
                assert not any('多意图归属' in p for p in item['planned_paths'])
        by_domain = Counter(history_row(r)[2] for r in batch if r['intent_count']>1)
        assert len(by_domain)==7*6*2
        history.extend(batch)
