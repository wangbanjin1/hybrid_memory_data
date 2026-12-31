import json
from pathlib import Path
import pytest
from scripts.routing_physics import check, engine
from src.pipeline.semantic_library import SemanticSample

ROOT = Path(__file__).resolve().parents[1] / '素材库'


def samples():
    return [SemanticSample.model_validate(d) for d in json.loads(
        (ROOT/'语义样本示例.json').read_text('utf8'))]


def test_two_views():
    assert SemanticSample.model_json_schema() == json.loads((ROOT/'语义样本.schema.json').read_text('utf8'))
    live, implicit, outside, mixed = samples()
    for row in [live, implicit, outside, mixed]:
        with pytest.raises(ValueError):
            row.views()
    assert outside.views(preview=True)['routing']['candidates'][0]['domain']=='域外'
    assert not any(s.key=='上行速率' for s in implicit.slots)
    views = mixed.views(preview=True)
    assert 'slots' not in views['routing']
    assert len(views['routing']['candidates']) == 2
    assert views['understanding_reference']['slot_relations'][0]['kind']=='替换'
    assert [s.value for s in mixed.slots if s.key=='时延' and s.status=='有效']==[50]


def test_stream_rate():
    slots = {s.key:s for s in samples()[0].slots}
    rate = slots['上行速率']
    for value in (rate.value,10):
        params = [(rate.key,rate.operator,value,rate.unit)]
        if value == 10:
            with pytest.raises(ValueError, match='BITRATE_OUT_OF_RANGE'):
                check(engine(),'直播',slots['应用'].value,params)
        else:
            check(engine(),'直播',slots['应用'].value,params)


@pytest.mark.parametrize('error',['span','owner','edge','missing'])
def test_invalid_graph(error):
    row = samples()[-1].model_dump()
    if error=='span':
        row['slots'][0]['evidence']['start']+=1
    elif error=='owner':
        row['intents'][0]['slot_ids'].append('999')
    elif error=='edge':
        row['slot_relations'][0]['target']='999'
    else:
        row['intents'][0]['missing']=['时延']
    with pytest.raises(ValueError):
        SemanticSample.model_validate(row)
