from copy import deepcopy

import pytest

from scripts.intent_v3 import OUT, load, validate_v3
from scripts.routing_increment import current, accept


def test_release_and_word_roles():
    bundle = current()
    assert bundle['version'] == 3
    data = bundle['samples']
    assert bundle == load(OUT / bundle['batch_id'] / 'network.json')
    assert bundle['quality']['semantic_passed'] == bundle['quality']['annotation_passed'] == len(data)
    assert bundle['isolation']['max_similarity']['评测集'] < bundle['isolation']['threshold']
    tags = {t['word']: (t['bio'], t['role_bio']) for t in data[0]['tokens'] if t['mask']}
    assert tags['虎牙直播'][0] == 'B-APP'
    assert tags['开直播'][0] == 'B-SERVICE'
    assert tags['保障'][0] == 'B-ACTION'
    assert tags['上行'][0] == 'B-DIRECTION'
    assert [tags[w][1] for w in ('上行速率','不低于','5','兆')] == ['B-KEY','B-OPERATOR','B-VALUE','B-UNIT']
    assert any(t['word']=='首包响应不超过800毫秒' and t['role_bio']=='B-VALUE' for t in data[34]['tokens'])
    with pytest.raises(ValueError,match='旧版增量'):
        accept(bundle,0,[],False)


@pytest.mark.parametrize('part', ['owners','span','state','bio','unit','mask'])
def test_corrupted_label_blocked(part):
    from scripts.routing_v3_batch import corrected
    plans, data = corrected()
    validate_v3(data,plans)
    row = data[0]
    if part == 'owners':
        data[32]['entities'][0]['owners'] = [99]
    elif part == 'span':
        row['entities'][0]['end'] += 1
    elif part == 'state':
        data[8]['understanding'][0]['expected_state'].clear()
    elif part == 'unit':
        row['slots'][-1]['unit'] = 'ms'
    else:
        t = next(t for t in row['tokens'] if t['word']=='开直播')
        t[part] = 'O' if part == 'bio' else False
    with pytest.raises(ValueError):
        validate_v3(data)
