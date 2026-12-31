import pytest
from scripts.routing_history import build_examples, routing_input

CTX = dict(user='u', session='s', turn=3, as_of='2026-01-01 10:00')
TASK = dict(user_id='u', session_id='s', turn=1, task_id='a', status='生效',
            ingested_at='2026-01-01 09:00', gold=True, application='腾讯会议')


def inputs(*items):
    return routing_input('延长半小时', source='UE', candidates=items, **CTX)


def test_single_turn_and_invisible_history():
    assert inputs(dict(TASK,user_id='x'),dict(TASK,turn=3),
                  dict(TASK,ingested_at='2026-01-01 10:01')) == inputs() == dict(text='延长半小时',source='UE')


def test_across_turns_and_sessions():
    result = inputs(TASK,dict(TASK,session_id='old',task_id='b',turn=5))
    assert [c['scope'] for c in result['history_candidates']] == ['本会话前轮','历史会话']
    assert all('gold' not in c and 'user_id' not in c for c in result['history_candidates'])
    assert inputs(dict(TASK,session_id='old'))['history_candidates'][0]['scope']=='历史会话'


def test_status_change():
    changed = dict(TASK,turn=2,status='已撤销',ingested_at='2026-01-01 09:45')
    assert inputs(changed,TASK)['history_candidates'][0]['status']=='已撤销'


def test_ambiguous_history_requires_own_label():
    row = dict(id='1',input=dict(text='延长半小时',source='UE'),routing=[dict(history='唯一有效候选')])
    ctx = {'1':dict(CTX,candidates=[TASK,dict(TASK,task_id='b',application='钉钉')])}
    with pytest.raises(ValueError,match='唯一候选'):
        build_examples([row],ctx)
    row['routing'] = [dict(history='多候选不可消歧',decision='澄清')]
    example, = build_examples([row],ctx)
    assert 'decision' not in str(example['input'])
    assert example['target']['routing'][0]['decision']=='澄清'
    assert len(example['input']['history_candidates'])==2
