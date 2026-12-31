import json
from copy import deepcopy
from datetime import datetime
import pytest

from scripts.assurance_understanding import OUT, ROOT, SOURCE, CONTEXTS, digest, read, project, schedule

rows=[json.loads(s) for s in (OUT/'samples.jsonl').read_text('utf8').splitlines()]
source={r['id']:r for r in read(SOURCE)['samples']}
ctx={item['id']:item for batch in CONTEXTS for item in map(json.loads,
     (ROOT/'data/routing_context'/batch/'samples.jsonl').read_text('utf8').splitlines())}


def test_provenance_and_no_rag_label_leak():
    meta=read(OUT/'manifest.json')
    assert meta['samples_hash']==digest(OUT/'samples.jsonl')
    assert meta['source_hash']==digest(SOURCE)
    assert len({r['input']['text'] for r in rows})==len(rows)==50
    assert len({r['target']['state']['业务'] for r in rows})==6
    for r in rows:
        s=source[r['group_id']]
        c=deepcopy(ctx[r['context_id']])
        assert project(s,c)==r
        c['input']['rag']={'scene':'端网节能','text':'取消全部任务'}
        assert project(s,c)['target']==r['target']
        assert 'target' not in r['input'] and 'changes' not in r['input']
        for slot in r['target']['slots']:
            assert r['input']['text'][slot['start']:slot['end']]==slot['value']


def test_state_replay_and_clarification():
    assert sum(bool(r['input']['linked_task']) for r in rows)==11
    assert sum(bool(r['target']['missing_any_of']) for r in rows)==6
    for r in rows:
        inp,t=r['input'],r['target']
        state=inp['previous_state'].copy()
        if not inp['linked_task']:
            assert not state and t['action']=='新建'
        for delta in t['changes']:
            key=delta['field']
            assert state.get(key)==delta['before']
            if delta['operation']=='继承':
                assert state[key]==delta['after']
            if delta['after'] is None:
                assert key=='时延'
                del state[key]
            else:
                state[key]=delta['after']
        assert state==t['state']
        if t['decision']=='需澄清':
            assert t['missing_any_of']==[['结束时间','持续时长']]
            assert '结束时间' not in state and '持续时长' not in state
        else:
            minutes=(datetime.fromisoformat(state['结束时间'])-datetime.fromisoformat(state['开始时间'])).total_seconds()/60
            assert minutes==state['持续时长']>0
        if t['excluded_slots']:
            excluded=[s['canonical'] for s in t['slots'] if s['id'] in t['excluded_slots']]
            assert all(c['value'] not in excluded for c in state['分辨率'])


def test_updates_preserve_other_fields():
    for r in rows:
        state=r['target']['state']
        op=r['target']['action']
        if op in ('延长','缩短'):
            assert state['持续时长']==(90 if op=='延长' else 45)
            assert state['传输方向']=='下行'
        if op=='修改方向':
            assert state['传输方向']=='双向'
        if op=='解除限制':
            assert '时延' not in state and state['业务']=='视频会议'


def test_wrong_task_rejected():
    c=deepcopy(ctx[rows[0]['context_id']])
    c['target']['routing']['task']='unknown'
    with pytest.raises(ValueError,match='关联任务'):
        project(source[rows[0]['group_id']],c)


def test_impossible_window_rejected():
    with pytest.raises(ValueError,match='冲突'):
        schedule(dict(日期='+1天',开始时间='08:00',结束时间='09:30',持续时长=60),datetime.fromisoformat(rows[0]['input']['as_of']))
