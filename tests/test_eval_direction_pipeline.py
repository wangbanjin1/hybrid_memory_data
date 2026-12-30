from copy import deepcopy
import json

import pytest

from scripts.rebuild_dialogue import quality
from src.pipeline.config import load_config
from src.pipeline.eval_direction import bind_story, plan, PREFIX, render_errors
from src.pipeline.exporter import build_unidirectional_eval_stream
from src.pipeline.rule_engine import BusinessRuleEngine

RULES = BusinessRuleEngine(load_config()['business_rules'])


def story(text, biz='meeting'):
    gold = dict(app='test',business_id=biz,app_cn='腾讯会议')
    case = dict(case_id='new-id',query_timestamp='2026-12-30 20:00:00',user_turn1=text,
                subtype_id='I1_POS_SINGLE_EXACT',gold_intent_template=gold,
                expected_gt={'expected_slots':gold},probe_spec={'explicit_slots':gold})
    return dict(stage_b_eval_cases=[case],stage_a_events=[],factor_paths=[])


@pytest.mark.parametrize('text,biz,user,policy',[
    ('开个会','meeting','未指定','双向均衡'),
    ('开直播','openlive','未指定','上行优先'),
    ('看直播','video','未指定','下行优先'),
    ('我听别人说话断断续续','meeting','下行','下行优先'),
    ('别人听我说话断断续续','voip','上行','上行优先'),
    ('上下行都要保障','meeting','双向','双向均衡'),
    ('下载文件','download','下行','下行优先'),
    ('上传文件','download','上行','上行优先'),
    ('大文件传输','download','未指定','下行优先'),
])
def test_direction_in_gold_only(text,biz,user,policy):
    s=story(text,biz)
    assert bind_story(s,RULES)=={policy:1}
    c=s['stage_b_eval_cases'][0]
    assert 'direction' not in c['probe_spec']['explicit_slots']
    assert s['factor_paths']==[PREFIX+user]
    d=c['gold_intent_template']['direction']
    assert d==c['expected_gt']['expected_slots']['direction']
    assert d['scorable'] is True
    assert d['user_direction']==user
    assert 'direction' not in json.dumps(build_unidirectional_eval_stream(s,agent_view=True))
    s['evaluation_stream']=deepcopy(build_unidirectional_eval_stream(s,agent_view=False))
    bind_story(s,RULES)
    s['evaluation_stream'][0]['payload']['gold_intent_template']['direction']['effective_policy']='错误'
    with pytest.raises(ValueError):
        bind_story(s,RULES)


def test_separate_targets():
    s=story('抖音优先上行，腾讯会议优先下行')
    c=s['stage_b_eval_cases'][0]
    g=dict(multi_intents=[c['gold_intent_template'],dict(app='douyin',app_cn='抖音',business_id='openlive')])
    c['gold_intent_template']=g
    c['expected_gt']['expected_slots']=deepcopy(g)
    bind_story(s,RULES)
    assert [i['direction']['user_direction'] for i in c['gold_intent_template']['multi_intents']]==['下行','上行']
    c['user_turn1']='抖音和腾讯会议都优先下行'
    with pytest.raises(ValueError):
        bind_story(s,RULES)


def test_plan_continues_and_rejects_rewrites():
    batch = [story('') for _ in range(4)]
    counts=plan(batch[:2])
    plan(batch[2:],counts)
    assert {s['stage_b_eval_cases'][0]['direction_plan'] for s in batch}=={'上行','下行','双向','未指定'}
    for text in ['优先上行','开个会','不要下行','上下行都要']:
        assert render_errors('下行',text)
        assert not quality({'传输方向':'下行','发言顺序':['用户']},[text])
    s=story('腾讯会议优先上行')
    s['stage_b_eval_cases'][0]['follow_up_turns']=[{'user_reply':'改成下行'}]
    with pytest.raises(ValueError):
        bind_story(s,RULES)


def test_structured_constraint_and_repeated_planning():
    s=story('')
    c=s['stage_b_eval_cases'][0]
    c.update(input_modality='semi_structured_3gpp_opt1',
             user_turn1_structured_opt1={'Constraint':'今天十点','Object':'腾讯会议'})
    plan([s])
    plan([s])
    form=c['user_turn1_structured_opt1']
    assert form['Constraint']=='今天十点；传输方向：上行'
    assert set(form)=={'Constraint','Object'}
    assert render_errors('上行',json.dumps({'Constraint':'今天十点','Object':'上行'},ensure_ascii=False))
    assert bind_story(s,RULES)=={'上行优先':1}


@pytest.mark.parametrize('text,biz',[
    ('开会时要上传PPT','meeting'),('刚下载完安装包，打游戏','game'),('边下载边看','video'),
])
def test_transfer_words_are_local(text,biz):
    from src.pipeline.eval_direction import case_errors
    s=story(text,biz)
    c=s['stage_b_eval_cases'][0]
    c['direction_plan']='未指定'
    assert not case_errors(c,text)
    bind_story(s,RULES)
    assert c['gold_intent_template']['direction']['user_direction']=='未指定'
    assert case_errors(dict(c,gold_intent_template={'business_id':'download'}),text)


@pytest.mark.parametrize('text',['别给我保上行','不要只开下行','不用优先保障上行','别帮我开下行'])
def test_negation_blocks_positive_direction(text):
    with pytest.raises(ValueError,match='否定'):
        bind_story(story(text),RULES)


def test_file_rotation_and_memory_scope():
    batch=[story('','download') for _ in range(4)]
    plan(batch)
    assert {s['stage_b_eval_cases'][0]['direction_plan'] for s in batch}=={'上传','下载','双向','未指定'}
    s=story('像往常一样，今天优先双向')
    c=s['stage_b_eval_cases'][0]
    c.update(requires_memory=True,subtype_id='M1_POS_FREQ_HABIT')
    plan([s])
    assert c['direction_plan']=='双向'
    assert 'direction' not in c['probe_spec']['explicit_slots']
    bind_story(s,RULES)
    assert c['gold_intent_template']['direction']['source']=='用户指定'


def test_multi_direction_planning_and_form_pin():
    from src.pipeline.eval_direction import case_errors, pin_form, dry_surface
    s=story('腾讯会议和网盘')
    c=s['stage_b_eval_cases'][0]
    c['gold_intent_template']=dict(multi_intents=[c['gold_intent_template'],
                                               dict(app='disk',app_cn='网盘',business_id='download')])
    c['expected_gt']['expected_slots']=deepcopy(c['gold_intent_template'])
    plan([s])
    assert c['direction_plan']=={'腾讯会议':'上行','网盘':'上传'}
    dry_surface(c)
    assert not case_errors(c,c['user_turn1'])
    assert case_errors(c,'腾讯会议上传，网盘上行')
    bind_story(s,RULES)
    s=story('')
    c=s['stage_b_eval_cases'][0]
    c.update(input_modality='semi_structured_3gpp_opt1',user_turn1_structured_opt1={'Constraint':'明天十点'})
    plan([s])
    for raw in [{'Constraint':'漏写方向'},'{"Constraint":"错误下行"}']:
        assert pin_form(c,raw)['Constraint']=='明天十点；传输方向：上行'
    for invalid in [None,{},[],'']:
        assert pin_form(c,{'Constraint':invalid})['Constraint']==invalid
