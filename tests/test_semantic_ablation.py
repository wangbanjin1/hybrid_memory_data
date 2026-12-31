import numpy as np
from scripts.semantic_ablation import DATA, OUT, dedup, read
from src.pipeline.semantic_library import SemanticSample


def test_dedup_only_collapses_same_goal_and_group():
    rows=[dict(scene_id='OOD',group_id='g' if i!=3 else 'h',sample_id=str(i),text=str(i)) for i in range(5)]
    refs={str(i):dict(intents=[dict(goal='a' if i!=2 else 'b')],slots=[]) for i in range(4)}
    kept,dropped=dedup(rows,refs,np.ones((5,1)))
    assert kept==[0,2,3,4]
    assert dropped[0]['kept']=='0'


def test_bailian_sources_and_archive():
    records=read(OUT/'candidates.json')
    assert len(records)==len(read(OUT/'plans.json'))==48
    accepted=read(OUT/'accepted.json')['samples']
    for item in accepted:
        row,=[r for r in records if r['plan']['id']==item['sample_id']]
        assert row['review']['pass'] is True
        assert row['text']==item['text']
        assert all(row['usage']['calls_by_model'][row[k]] for k in ['generator','judge'])
    library=read(OUT/'guarded.json')
    ids={r['sample_id'] for r in library['samples']}
    assert len(ids)==len(library['samples'])
    assert set(library['restored'])<=ids
    assert all(SemanticSample.model_validate(r).sample_id in ids for r in library['references'])
    original=read(DATA/'release/samples.json')['samples']
    assert {r['group_id'] for r in original}<={r['group_id'] for r in library['samples']}


def test_result_counts():
    report=read(OUT/'report.json')
    results=read(OUT/'results.json')
    for arm,records in results.items():
        assert len(records)==292
        assert all(r['id']==b['id'] for r,b in zip(records,results['original'],strict=True))
        for group,sub in [('dev',records[:170]),('probes',records[170:182]),('validation',records[182:])]:
            assert sum(r['correct'] for r in sub)==report[group][arm]['correct']
            assert sum(report[group][arm]['actions'].values())==len(sub)
