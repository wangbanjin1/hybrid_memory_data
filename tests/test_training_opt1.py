import json
from scripts.training_opt1 import SOURCE, OUT, attach, form
from src.pipeline.material_pool import REQUIRED_3GPP_OPT1_KEYS, validate_3gpp_opt1_payload


def test_opt1_alignment():
    samples=json.loads(SOURCE.read_text('utf8'))['samples']
    forms=json.loads(OUT.read_text('utf8'))
    assert {r['id'] for r in samples if r['pattern']=='半结构化表单'}==set(forms)
    for row in samples:
        if row['id'] not in forms:
            assert attach(row,forms) is row
            continue
        payload=forms[row['id']]
        assert payload==form(row)
        assert list(payload)==list(REQUIRED_3GPP_OPT1_KEYS)
        assert not validate_3gpp_opt1_payload(json.dumps(payload,ensure_ascii=False))
        assert all(isinstance(v,str) and v.strip() for v in payload.values())
        for idx,intent in enumerate(row['intents']):
            values=[payload[k].splitlines()[idx] for k in ['Object','Constraint','target']]
            for s in row['slots']:
                if intent['id'] in s['owners']:
                    assert any(s['value'] in v for v in values)
                assert payload['Intent Description'][s['start']:s['end']]==s['value']


def test_training_exports():
    forms=json.loads(OUT.read_text('utf8'))
    for name,count in [('routing',398),('context',194),('understanding',11)]:
        rows=[json.loads(line) for line in (OUT.parent/(name+'.jsonl')).read_text('utf8').splitlines()]
        assert len(rows)==count
        for r in rows:
            key=r.get('group_id',r['id'])
            assert r['input']['user_turn1_structured_opt1']==forms[key]
            assert r['input']['text']==forms[key]['Intent Description']
            assert r['input']['input_modality']=='semi_structured_3gpp_opt1'
