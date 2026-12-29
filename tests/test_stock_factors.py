from src.pipeline.stock_factors import (
    ROOT, OUT, PATHS, evaluation, read_rows, training, utterances,
)


def test_alignment_is_reproducible_and_evidenced():
    from src.pipeline.stock_factors import leaves, load
    valid = {p for dim in load(ROOT/'因子树/因子树.json')['维度'] for p in leaves(dim)}
    assert len(PATHS)==40
    for split,total in [('train',2000),('eval',2044)]:
        folder = ROOT/'data/archive/intent_training_v1/alignment' if split=='train' else OUT
        records={r['id']:r for r in read_rows(folder/f'{split}.jsonl')}
        assert len(records)==total
        if split=='train':
            source=read_rows(ROOT/'data/archive/intent_training_v1/network_2000.jsonl')
        else:
            source=(c for f in sorted((ROOT/'runs').glob('batch_*/eval_ground_truth/*.jsonl'))
                    for story in read_rows(f) for c in story['stage_b_eval_cases'])
        for row in source:
            k=row['id'] if split=='train' else row['case_id']
            turns=[row['text']] if split=='train' else utterances(row)
            expected=training(row) if split=='train' else evaluation(row)
            record=records.pop(k)
            assert all(record[key]==v for key,v in expected.items())
            assert record['mapped_paths'] and set(record['mapped_paths']) <= valid
            assert record['mapped_paths'] == (record['observed_paths'] or [record['fallback']['path']])
            assert bool(record['fallback']) != bool(record['observed_paths'])
            for h in record['evidence']:
                assert h['quote'] in turns[h['turn']-1]
                assert h['path'] in PATHS.values()
                for sid in h.get('slot_ids',[]):
                    slot=row['slots'][sid-1]
                    assert slot['value'] in h['quote']
                    assert set(slot['owners'])<=set(h['owners'])
        assert not records


def test_no_inference_from_plan_or_title():
    r=evaluation(dict(user_turn1='给王者荣耀开保障。', task_title='跨意图显式否定保护',
                      gold_intent_template={'protected_untouched_apps':['other']}))
    assert not r['observed_paths'] and r['review']
    r=evaluation(dict(user_turn1='今天九点到十点，千万不要提前30分钟预热。'))
    assert PATHS['明确否定'] in r['observed_paths']
    assert PATHS['差量关联'] not in r['observed_paths']
    assert PATHS['区间上下界关联'] not in r['observed_paths']
    r=evaluation(dict(user_turn1='请帮我预约会议。',follow_up_turns=[dict(user_reply='时间改到明天九点。')]))
    assert any(e['path']==PATHS['新值替换旧值'] and e['turn']==2 for e in r['evidence'])

def test_story_alignment_preserves_source_and_links_every_case():
    cases = {r['id']: r for r in read_rows(OUT/'eval.jsonl')}
    stories = {(r['run_id'], r['persona_id']): r for r in read_rows(OUT/'stories.jsonl')}
    assert len(stories) == 177
    for f in sorted((ROOT/'runs').glob('batch_*/eval_ground_truth/*.jsonl')):
        for source in read_rows(f):
            key = (f.parents[1].name, source['persona_id'])
            story = stories.pop(key)
            assert story['case_ids'] == [c['case_id'] for c in source['stage_b_eval_cases']]
            observed = set()
            mapped = set()
            for case_id in story['case_ids']:
                case = cases.pop(case_id)
                assert (case['run_id'], case['persona_id']) == key
                mapped.update(case['mapped_paths'])
                observed.update(case['observed_paths'])
            assert sorted(observed) == story['observed_paths']
            assert sorted(mapped) == story['mapped_paths']
            assert sorted(mapped.union(source.get('factor_paths', []))) == story['factor_paths']
            assert story['unresolved_precondition'] == (
                story['planned_precondition'] and not any('前提条件类型' in p for p in observed)
            )
    assert not stories and not cases
