"""One shared scene contract, without copying eval text to training."""
import json

import pytest

from scripts.intent_domains import DOMAINS, TASKS
from scripts.intent_elements import instruction
from scripts.rebuild_bench import restore_materials
from src.pipeline.intent_constraints import bind_evaluation, catalogue, lookup_material, scene_rule
from src.pipeline.rolling_qc import run_gate2_semantic_audit


def case_for(mid):
    return dict(case_id=mid, subtype_id="I3_NEG_OOD_REFUSAL",
                probe_spec=dict(explicit_slots=lookup_material(mid),expression_guidance="过期主题"),
                expected_gt=dict(expected_action="no_exec",check_rule="旧检查规则"))


def test_all_materials_and_shared_rules():
    spec, materials, index = catalogue()
    assert len(index)==30
    for domain, tasks in zip(DOMAINS[1:],TASKS[1:],strict=True):
        assert len(tasks)==10
        for scene,_ in tasks:
            mid, = [key for key,(d,item) in index.items()
                    if domain==d and scene==item['业务类型']]
            case=case_for(mid)
            bind_evaluation(case)
            rule=scene_rule(domain,scene)
            assert rule in instruction([dict(scene=scene,domain=domain)])
            assert rule in case["probe_spec"]["expression_guidance"]
            if domain == "网内意图":
                assert "routing" not in case["expected_gt"]
            else:
                assert case["expected_gt"]["routing"]["routing_only_domains"] == [domain]
                assert rule not in case["expected_gt"]["check_rule"]
            assert case["expected_gt"]["expected_action"]=="no_exec"
    for mid,domains in spec['跨场景组合'].items():
        case=case_for(mid)
        bind_evaluation(case)
        for domain in domains:
            assert scene_rule(domain) in case['probe_spec']['expression_guidance']
        if "网内意图" not in domains:
            assert case['expected_gt']['routing']['domains'] == domains
            assert case['expected_gt']['routing']['is_cross_scene']
            assert case['expected_gt']['routing']['intent_count'] == len(domains)
    for group,category in spec['域外分类'].items():
        for item in materials[group]:
            case=case_for(item['id'])
            bind_evaluation(case)
            assert category in case['expected_gt']['check_rule']
            assert item['domain'] in case['probe_spec']['expression_guidance']


def test_rebuild_uses_id_and_rejects_mismatch():
    first,second=case_for("CS_COMPUTE_02"),case_for("OOD_ADJ_01")
    tasks=[dict(task_id=c['case_id'],scene_material_id=c['case_id']) for c in [first,second]]
    first['probe_spec']['explicit_slots']={}
    restore_materials([second,first],tasks)
    bind_evaluation(first)
    assert '本地设备' in first['probe_spec']['expression_guidance']
    assert '过期主题' not in first['probe_spec']['expression_guidance']
    with pytest.raises(ValueError,match='未绑定'):
        restore_materials([second],tasks)
    first['probe_spec']['explicit_slots']['ood_domain']='网内意图'
    with pytest.raises(ValueError,match='不匹配'):
        bind_evaluation(first)


def test_assurance_preserves_missing_slots():
    case = dict(probe_spec=dict(explicit_slots={'app_cn':'钉钉'},expression_guidance='只说应用，不说时间'),
                expected_gt=dict(check_rule='需澄清时间',expected_action='clarify'))
    bind_evaluation(case)
    assert case['probe_spec']['explicit_slots']=={'app_cn':'钉钉'}
    assert '不补齐' in case['probe_spec']['expression_guidance']
    assert case['expected_gt']['check_rule'].startswith('需澄清时间')


def test_real_judge_payload_uses_cloud_constraint():
    class Capture:
        def call_json_sync(self, **kwargs):
            payload=json.loads(kwargs['user'])
            assert '云电脑' in payload['expression_guidance']
            assert '本地设备' in payload['expression_guidance']
            assert '仅考查路由' in payload['check_rule']
            return {'passed':True}
    case=case_for('CS_COMPUTE_02')
    bind_evaluation(case)
    result=run_gate2_semantic_audit([dict(stage_b_eval_cases=[case])],Capture(),
                                    {'llm':{'judge_model':'judge-fixture','generator_model':'generator-fixture'}})
    assert result['passed_cases']==1
