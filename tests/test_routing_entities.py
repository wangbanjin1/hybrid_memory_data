from scripts.semantic_training import OUT
from collections import Counter
from copy import deepcopy

import pytest

from scripts.routing_entities import ENTITIES, NEGATIVES
from scripts.routing_increment import current
from scripts.routing_physics import check, check_row, engine
from scripts.routing_pool import POOL
from scripts.training_render import verify


V2 = OUT / 'batch_20261230_152701'

def test_entity_and_constraint_coverage():
    data=current(V2)['samples'][:100]
    for scene,spec in ENTITIES['网络保障'].items():
        own=[(r,i) for r in data for i in r['intents'] if i['scene']==scene]
        assert {i['constraint_mode'] for _,i in own}==set(POOL['业务'][scene])
        assert {i['evidence'].get('应用') for _,i in own}==set(spec['应用'])|{None}
        for r,i in own:
            slots=[s for s in r['slots'] if i['id'] in s['owners']]
            assert (i['entity_form']=='省略应用') == (not any(s['type']=='应用' for s in slots))
            assert (i['constraint_mode']=='无体验参数') == (not any(s['group']=='体验参数' for s in slots))
    for scene,spec in ENTITIES['其他业务'].items():
        for key,values in spec.items():
            actual={s['value'] for r in data for i in r['intents'] if i['scene']==scene
                    for s in r['slots'] if i['id'] in s['owners'] and s['type']==key}
            assert actual <= set(values) and len(actual)>1


def test_ood_evidence_and_rejection():
    data=current(V2)['samples'][:100]
    neg=[r for r in data if not r['intents']]
    assert Counter(r['negative_layer'] for r in neg)=={'通用域外':1,'电信相邻越界':1,'高混淆硬负例':2}
    for n,r in enumerate(data):
        if r['intents']:
            continue
        assert not r['slots'] and all(t['bio']==t['role_bio']=='O' for t in r['tokens'])
        anchors=NEGATIVES[r['negative_id']]['anchors']
        assert all(a in r['text'] for a in anchors)
        for bad in (r['text'].replace(anchors[-1],''),r['text']+'另外给我开网络保障'):
            with pytest.raises(ValueError,match='域外请求'):
                verify(n,dict(r,text=bad),bad)


def test_generic_and_multiservice_physics():
    rules=engine()
    check(rules,'视频会议',None,[])
    pair=[('分辨率','=','720P',''),('分辨率','=','2160P','')]
    check(rules,'视频点播','B站',pair)
    for scene,app in [('直播','B站'),('视频会议',None)]:
        with pytest.raises(ValueError,match='INVALID_RESOLUTION'):
            check(rules,scene,app,pair)
    with pytest.raises(ValueError,match='不匹配'):
        check(rules,'直播','钉钉',[])


def test_false_entity_and_link_rejected():
    rules=engine()
    data=current(V2)['samples']
    r=deepcopy(next(r for r in data if any(i.get('constraint_mode')=='改口纠正' for i in r['intents'])))
    r['slot_relations']=[]
    with pytest.raises(ValueError,match='错绑'):
        check_row(rules,r)
    r=deepcopy(next(r for r in data if any(i['scene']=='实时字幕' for i in r['intents'])))
    next(s for s in r['slots'] if s['type']=='算力')['value']='本地小模型'
    with pytest.raises(ValueError,match='实体池'):
        check_row(rules,r)


@pytest.mark.parametrize('scene',['视频会议','视频点播','音视频通话','手机游戏'])
def test_latency_rejects_lower_bound_even_if_pool_changes(scene):
    from scripts.routing_entities import variations
    assert '区间' not in POOL['业务'][scene]
    for mode in ('区间','单下限'):
        with pytest.raises(ValueError,match='只接受上限'):
            list(variations(scene,mode,POOL))
    for op in ('>','>='):
        with pytest.raises(ValueError,match='只接受上限'):
            check(engine(),scene,None,[('时延',op,35,'ms'),('时延','<',50,'ms')])
    check(engine(),scene,None,[('时延','<=',50,'ms'),('时延','<=',40,'ms')])


def test_adjacent_classification_uses_list_not_prefix():
    for mid in ('OOD_GEN_01','OOD_GEN_02'):
        assert NEGATIVES[mid]['layer']=='电信相邻越界'
