from scripts.semantic_training import OUT
from copy import deepcopy

import pytest

from scripts.routing_direction import bind, truth, DOMAIN, PREFIX
from scripts.routing_increment import current
from scripts.routing_physics import engine, check_row
from scripts.semantic_training import package, plans, TREE
from scripts.training_render import verify
from src.pipeline.traffic_direction import direction_policy


V2 = OUT / 'batch_20261230_152701'

@pytest.mark.parametrize("scene,default", [
    ("视频会议","双向均衡"), ("视频点播","下行优先"), ("直播","上行优先"),
    ("文件传输","下行优先"),
])

def test_default_is_not_evidence(scene,default):
    obj = truth(engine(),dict(id=1,scene=scene),[])
    assert obj['user_direction']=='未指定' and obj['evidence']==[]
    assert obj['effective_policy']==obj['default_policy']==default
    assert obj['considered_directions']==['上行','下行']


@pytest.mark.parametrize("phrase,direction,policy", [
    ('别人听我说话断断续续','上行','上行优先'),
    ('我听别人说话断断续续','下行','下行优先'),
    ('双方都听不清对方说话','双向','双向均衡'),
    ('上下行','双向','双向均衡'),
])
def test_ownership_and_priority(phrase,direction,policy):
    rules=engine()
    row=dict(factor_paths=[],intents=[dict(id=j,scene='视频会议',domain=DOMAIN) for j in [1,2]],
             slots=[dict(id=1,owners=[2],type='传输方向',value=phrase,canonical=direction)])
    bind(rules,row)
    one,two=row['intents']
    assert one['direction']['user_direction']=='未指定'
    assert two['direction']['user_direction']==direction
    assert two['direction']['effective_policy']==policy
    assert two['direction']['considered_directions']==['上行','下行']
    assert set(row['factor_paths'])=={PREFIX+'未指定',PREFIX+direction} <= TREE
    two['direction']['user_direction']='未指定'
    with pytest.raises(ValueError,match='真值'):
        bind(rules,row,validate=True)


def test_file_transfer_and_explicit_override():
    assert direction_policy('uplink_or_downlink','未指定')['effective_policy']=='下行优先'
    assert direction_policy('uplink_or_downlink','未指定','下载')['effective_policy']=='下行优先'
    assert direction_policy('uplink_or_downlink','未指定','上传')['effective_policy']=='上行优先'
    assert direction_policy('uplink_or_downlink','上行')['effective_policy']=='上行优先'
    assert direction_policy('uplink_or_downlink','双向')['effective_policy']=='双向均衡'
    assert direction_policy('uplink_dominant','双向')['effective_policy']=='双向均衡'


def test_planned_direction_bio_and_extraneous_render():
    draft = [package(i,p,p[2],'test') for i,p in enumerate(plans(1344))]
    assert any(t['bio']=='B-DIRECTION' for r in draft for t in r['tokens'])
    row = deepcopy(next(r for r in draft if any(s['type']=='传输方向' for s in r['slots'])))
    next(s for s in row['slots'] if s['type']=='传输方向')['canonical']='未指定'
    with pytest.raises(ValueError,match='传输方向'):
        check_row(engine(),row)
    row = deepcopy(next(r for r in current(V2)['samples'] if any(i['scene']=='视频会议' for i in r['intents'])))
    row['text']+='，再保障下行'
    with pytest.raises(ValueError,match='传输方向'):
        verify(0,row,row['text'])
