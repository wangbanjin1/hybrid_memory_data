import json

import pytest

from scripts.rebuild_dialogue import quality, key
from scripts.semantic_training import requests, restore_markers, package, plans
from src.pipeline.expression_render import expression_plan, expression_errors, expression_paths


def test_training_job_has_values_and_factors_but_no_finished_sentence():
    for job in requests().values():
        assert '原句' not in job
        assert set(job['表达']['路径']) <= expression_paths()
        assert job['表达']['表达要求']
        assert not any('片段' in v for v in job['值'])
    assert '给腾讯会议开网络保障，不要' not in json.dumps(requests(),ensure_ascii=False)


def test_missing_or_crossed_words_cannot_be_silently_filled():
    spec = dict(值=[dict(原样保留='【微信】'),dict(原样保留='【微信消息】')])
    with pytest.raises(ValueError):
        restore_markers('保留微信消息',spec)
    assert restore_markers('保留微信消息，微信开视频',spec) == '保留[微信消息]，[微信]开视频'
    p = next(plans())
    with pytest.raises(ValueError):
        package(0,p,p[2],'model')


def test_expression_choices_and_cache_invalidation():
    polite = '意图表达 / 句式修饰 / 标准用词与句法 / 使用礼貌用语'
    a = expression_plan('sample',[polite])
    b = expression_plan('sample',['意图表达 / 话语铺垫 / 语用方式 / 寒暄过渡到任务'])
    assert key(a) != key(b)
    assert expression_errors(a,'给我开保障')
    assert not expression_errors(a,'麻烦给我开保障')
    assert expression_errors(b,'给我开保障。你好。')
    assert not expression_errors(b,'你好，给我开保障')
    assert expression_errors(a,'麻烦你，只限这个用途，今天不用安排。')


def test_branch_recall_does_not_leak_parameters():
    job = dict(发言顺序=['用户','助手'],专项偏好=True,首轮要求=dict(应用='钉钉',用途='培训'),
               助手目标=dict(指标='720P、时延不超过30毫秒'))
    assert not quality(job,['钉钉培训照旧，720P。','720P、30毫秒'])
    assert not quality(job,['培训照旧。','720P、30毫秒'])
    assert not quality(job,['钉钉培训照旧。','已开通720P、30毫秒'])
    assert quality(job,['钉钉培训照旧。','方案为720P、时延不超过30毫秒。'])
