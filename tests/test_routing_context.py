import json

from scripts.routing_context import DEFAULT, ROOT, assemble, digest, read, stats
from scripts.routing_context_view import render


def batch():
    config=read(DEFAULT)
    dest=ROOT/'data/routing_context'/config['batch_id']
    rows=list(map(json.loads,(dest/'samples.jsonl').read_text('utf8').splitlines()))
    return config,dest,rows


def test_batch_integrity():
    config,dest,rows=batch()
    meta=read(dest/'manifest.json')
    assert all(meta[k]==v for k,v in stats(rows).items())
    assert len({r['id'] for r in rows})==len(rows)==50
    assert len({json.dumps(r['input'],sort_keys=True) for r in rows})==50
    assert len({r['group_id'] for r in rows})==19
    assert meta['samples_hash']==digest(dest/'samples.jsonl')
    assert meta['config_hash']==digest(DEFAULT)
    assert meta['source_hash']==digest(ROOT/'data/intent_training'/config['source_batch']/'network.json')
    for row in rows:
        inp=row['input']
        assert 'previous' not in inp and 'target' not in inp
        assert ('历史' in row['variant'])==bool(inp.get('history_candidates'))
        assert ('检索' in row['variant'])==bool(inp.get('rag'))
        for token in row['target']['tokens']:
            assert token['word']==inp['text'][token['start']:token['end']]


def test_reference_from_real_bank():
    config,dest,rows=batch()
    meta=read(dest/'manifest.json')
    assert meta['index_hash']==digest(ROOT/config['library'])
    assert meta['extra_hash']==digest(ROOT/config['extra'])
    bank={r['sample_id']:r['text'] for r in read(ROOT/config['library'])['samples']}
    bank.update({f'extra-{i:02}':t for i,t in enumerate(read(ROOT/config['extra']))})
    for row in rows:
        hit=row['input'].get('rag')
        if hit:
            assert hit['text']==bank[hit['sample_id']]
            assert -1<=hit['similarity']<=1 and hit['margin']>=0


def test_swap_retrieval_never_changes_answer():
    config,_,rows=batch()
    base={r['id']:r for r in read(ROOT/'data/intent_training'/config['source_batch']/'network.json')['samples']}
    prepared={r['group_id']:r['input']['preprocessing'] for r in rows}
    selected=[base[k] for k in prepared]
    swapped=assemble(selected,config,prepared,{k:dict(scene='域外',text='无关') for k in prepared})
    assert [r['target'] for r in swapped]==[r['target'] for r in rows]


def test_task_visibility_and_ambiguity():
    _,_,rows=batch()
    for row in rows:
        route=row['target']['routing']
        links=row['target']['history_links']
        candidates=row['input'].get('history_candidates',[])
        valid=[t for t in candidates if t['business']=='视频会议' and t['status']=='生效中']
        if route['task']:
            assert [t['task_id'] for t in valid]==[route['task']]
            assert [l['task'] for l in links]==[route['task']]
        else:
            assert not links
    assert [r['target']['routing']['decision'] for r in rows[:4]]==['澄清','复用历史场景']*2
    assert rows[15]['target']['routing']['reason']=='多个有效任务'
    assert rows[25]['target']['routing']['reason']=='关联已失效'
    assert rows[23]['target']['routing']['decision']=='域外拒识'


def test_view(tmp_path):
    _,_,rows=batch()
    render(tmp_path,rows)
    html=(tmp_path/'查看样本.html').read_text('utf8')
    assert html.count('<article ')==50 and html.count('<section ')==19
    assert html.count('<b>场景不一致</b>')==2
