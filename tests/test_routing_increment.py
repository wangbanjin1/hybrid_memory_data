from scripts.semantic_training import OUT
from copy import deepcopy

import pytest

from scripts.routing_increment import delta, validate_tokens, current
from scripts.routing_physics import signature, combinations_of
from scripts.semantic_training import plans, package


V2 = OUT / 'batch_20261230_152701'

def test_order_only_matters_when_semantic():
    a=('分辨率','360P','=','', '候选')
    b=('分辨率','720P','=','', '候选')
    assert signature('视频会议',[a,b])==signature('视频会议',[b,a])
    assert signature('视频会议',[a[:-1]+('首选',),b[:-1]+('备选',)]) != signature(
        '视频会议',[b[:-1]+('首选',),a[:-1]+('备选',)])


def test_frozen_history_and_gain():
    h=current(V2)['samples'][:50]
    draft=[package(i+50,p,p[2],'test') for i,p in enumerate(plans(1451,h))]
    assert delta(h,h)['added']==0
    inc=delta(h,draft)
    assert inc['distinct']==inc['added']+inc['reused']
    assert inc['cumulative']==len(set(combinations_of(h+draft)))
    assert inc['previous']==len(set(combinations_of(h))) and inc['added']>=25 and inc['assurance_added']>=20
    again=[package(i+50,p,p[2],'test') for i,p in enumerate(plans(1451,()))]
    assert inc['added']>delta(h,again)['added']


def test_bad_token_does_not_pass():
    r=deepcopy(current(V2)['samples'][0])
    r['tokens'][0]['word']='错误'
    with pytest.raises(ValueError,match='位置不一致'):
        validate_tokens(r)
