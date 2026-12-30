from copy import deepcopy

import pytest

from scripts.routing_physics import audit_batch, check, check_row, engine
from scripts.semantic_training import OUT as LIVE, build, export, rows

# Frozen v2 cohort for the original generator and its physical coverage contract.
OUT = LIVE / 'batch_20261230_152701'
from scripts.routing_pool import POOL


@pytest.fixture(scope="module")
def rules():
    return engine()


def test_boundary_and_unit_conversion(rules):
    def live(low=2, high=6, unit='Mbps'):
        check(rules, '直播', '抖音', [('上行速率','>=',low,unit), ('上行速率','<=',high,unit)])
    live()
    with pytest.raises(ValueError,match='BITRATE_OUT_OF_RANGE'):
        live(high=7)
    with pytest.raises(ValueError,match='顺序'):
        live(low=6)
    with pytest.raises(ValueError,match='单位'):
        live(unit='kbps')
    with pytest.raises(ValueError,match='正整数'):
        live(low=0)


def test_relative_increment_is_not_an_absolute_rate(rules):
    check(rules,'文件传输','百度网盘',[('上行速率','+',28,'Mbps')])
    with pytest.raises(ValueError,match='BITRATE_OUT_OF_RANGE'):
        check(rules,'文件传输','百度网盘',[('上行速率','+',29,'Mbps')])


@pytest.mark.parametrize('app,first,second,latency,why',[
    ('优酷','360P','720P',30,'不匹配'),
    ('腾讯会议','1080P','720P',30,'INVALID_RESOLUTION'),
    ('腾讯会议','360P','1080P',30,'INVALID_RESOLUTION'),
    ('腾讯会议','360P','720P',301,'RTT_OUT_OF_RANGE'),
    ('腾讯会议','360P','720P',0,'正整数'),
])
def test_bad_application_or_either_branch(rules,app,first,second,latency,why):
    with pytest.raises(ValueError,match=why):
        check(rules,'视频会议',app,[('分辨率','=',first,''),('分辨率','=',second,''),('时延','<=',latency,'ms')])


def test_no_legal_pool_is_a_hard_failure(monkeypatch):
    monkeypatch.setitem(POOL['参数'],'分辨率',['1080P','2160P'])
    monkeypatch.setitem(POOL['业务'],'视频会议',['任选'])
    with pytest.raises(ValueError,match='没有合法配置 视频会议'):
        build(False)


def test_v2_cohort_and_export_tamper(rules):
    data = rows(OUT/'network.jsonl')
    for r in data:
        check_row(rules,r)
    q = audit_batch(data[:50])
    assert q['total_intents']==80 and q['assurance_intents']==29
    r = next(r for r in data if any(s['type']=='时延' for s in r['slots']))
    s = next(s for s in r['slots'] if s['type']=='时延')
    s['canonical'] += 1
    with pytest.raises(ValueError,match='原文与标准值不一致'):
        export({'samples':data})


def test_duplicate_semantic_intent_is_rejected():
    data = rows(OUT/'network.jsonl')[:50]
    # Preserve the structure and time buckets while repeating the business slots.
    one,two = [r for r in data if r['structure']=='单场景单意图' and r['intents'][0]['domain']=='意图生成体验保障'][:2]
    two['slots'] = deepcopy(one['slots'])
    two['intents'] = deepcopy(one['intents'])
    with pytest.raises(ValueError,match='保障参数组合重复'):
        audit_batch(data)


def test_invalid_training_claims_cannot_reuse_other_intent_evidence():
    from scripts.semantic_training import package, plans
    from scripts.training_render import verify
    for n,p in enumerate(plans()):
        if '[生成实时字幕]' in p[2] and '[接管]' in p[2]:
            row=package(n,p,p[2],'test')
            row['text']='网侧语音识别生成实时字幕，网络变差时本地小模型接管语音对话'
            with pytest.raises(ValueError,match='接管网侧的指定语音对象'):
                verify(n,row,row['text'])
            return
    pytest.fail('缺少字幕与接管组合')


def test_mixed_intent_interleaving_rejected():
    from scripts.semantic_training import package, plans
    p=next(p for p in plans() if len(p[0])==2)
    import re
    tokens=re.findall(r'\[[^]]+\]',p[2])
    with pytest.raises(ValueError,match='不同意图的槽位交叉'):
        package(1,p,''.join(reversed(tokens)),'cloud')
