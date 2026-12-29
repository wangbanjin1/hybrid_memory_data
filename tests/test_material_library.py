import pytest

from scripts.expand_materials import candidates
from scripts.semantic_training import (
    MATERIAL, SLOT, package, plans, validate_material,
)
from src.pipeline.intent_constraints import catalogue


def test_shared_library_and_training_bindings():
    spec, materials, index = catalogue()
    assert spec['素材来源'].startswith('素材库/')
    assert index and materials['cross_scene']
    for entry in MATERIAL:
        validate_material(*entry)


def test_invalid_binding_is_rejected():
    d, business, phrase, _ = MATERIAL[0]
    with pytest.raises(ValueError, match='关系无效或越界'):
        validate_material(d, business, phrase, [('并列满足', 1, 999)])
    with pytest.raises(ValueError, match='无效槽位'):
        validate_material(d, business, '{应用|}', [])
    with pytest.raises(ValueError, match='业务与场景不匹配'):
        validate_material(d, '不存在的子业务', phrase, [])


def test_expansion_keeps_slots_and_edges():
    active = {m[2]: m[3] for m in MATERIAL}
    seen = set(active)
    for row in candidates():
        original, new = row['原片段'], row['候选']
        assert row['状态'] == '待审核'
        assert new['片段'] not in seen
        assert SLOT.findall(original) == SLOT.findall(new['片段'])
        assert active[original] == new['关系']
        seen.add(new['片段'])


def test_ood_is_a_user_request():
    plan = next(p for p in plans() if not p[0])
    for text in (plan[2] + '这件事我没法处理。', '先别执行，' + plan[2]):
        with pytest.raises(ValueError, match='域外请求'):
            package(0, plan, text, 'test')
