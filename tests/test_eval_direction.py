import json
from collections import Counter

from scripts.migrate_eval_direction import ROOT, BATCHES, EXPLICIT


def test_direction_matches_business_and_replay():
    counts = Counter()
    explicit = set()
    policies = {'meeting':'双向均衡','game':'双向均衡','voip':'双向均衡',
                'openlive':'上行优先','video':'下行优先','short_video':'下行优先',
                'cloudgame':'下行优先','browsing':'下行优先','download':'下行优先'}
    for name in BATCHES:
        for path in (ROOT/'runs'/name/'eval_ground_truth').glob('*.jsonl'):
            for line in path.read_text('utf8').splitlines():
                story = json.loads(line)
                cases = {c['case_id']:c for c in story['stage_b_eval_cases']}
                for cid,case in cases.items():
                    gt = case.get('gold_intent_template')
                    slots = case['expected_gt']['expected_slots']
                    if not gt:
                        assert 'direction' not in (slots or {})
                        counts['无模板'] += 1
                        continue
                    counts['会话'] += 1
                    for item,target in zip(gt.get('multi_intents',[gt]),slots.get('multi_intents',[slots]),strict=True):
                        d = item['direction']
                        assert d == target['direction']
                        assert d['effective_policy'] == policies[item['business_id']]
                        assert d['scorable'] is True
                        if d['source']=='用户指定':
                            assert d['evidence'] in case['user_turn1']
                            assert d['user_direction']=='上行'
                            explicit.add(cid)
                        else:
                            assert d['user_direction']=='未指定'
                        counts['子意图'] += 1
                for event in story.get('evaluation_stream',[]):
                    copy = event['payload']
                    if 'gold_intent_template' in copy:
                        for key in ('gold_intent_template','expected_gt'):
                            assert copy[key]==cases[copy['case_id']][key]
    assert explicit==set(EXPLICIT)
    assert counts=={'无模板':983,'会话':1061,'子意图':1074}
