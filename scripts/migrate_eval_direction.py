"""Add intent-scoped direction to the reviewed 2026-12 evaluation snapshots only."""
import argparse
import json
import re
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

from src.pipeline.config import load_config
from src.pipeline.rule_engine import BusinessRuleEngine

ROOT = Path(__file__).resolve().parents[1]
BATCHES = (
    'batch_01_03_20261228_071344', 'batch_04_20261228_071347',
    'batch_05_20261228_071349', 'batch_06_20261228_071350',
    'batch_07_20261228_071353', 'batch_08_20261228_120002',
    'batch_09_20261228_145829', 'batch_10_20261228_145829',
    'batch_dyn_multiline_20261227',
)
EXPLICIT = {
    'REAL_004_TH_E10_UNMAPPED': '上行时延',
    'REAL_004_TH_E12_UNMAPPED': '保上行',
    'REAL_004_T01_I3_POS_MIDTURN_REVISE': '直播上行',
}


def annotate(case, rules, stats):
    template = case.get('gold_intent_template')
    if not template:
        stats['无保障模板'] += 1
        return
    cid = case['case_id']
    slots = case['expected_gt']['expected_slots']
    intents = template.get('multi_intents', [template])
    targets = slots.get('multi_intents', [slots])
    cue = EXPLICIT.get(cid)
    if cue:
        if len(intents)!=1 or cue not in case['user_turn1'] or intents[0]['sub_service']!='开直播':
            raise ValueError(f'方向证据变化 {cid}')
    elif re.search('上行|下行|双向|上传|下载',case['user_turn1']+str(case.get('follow_up_turns'))):
        raise ValueError(f'应按子意图复核方向 {cid}')
    stats['有保障模板'] += 1
    for intent, target in zip(intents, targets, strict=True):
        if any(intent[k]!=target[k] for k in ('app','business_id')):
            raise ValueError(f'子意图错绑 {cid}')
        policy = rules.assurance_direction(intent['business_id'],'上行' if cue else '未指定')
        unresolved = policy['effective_policy']=='按传输任务确定'
        policy.update(source='用户指定' if cue else '方向待定' if unresolved else '业务默认',
                      evidence=cue, scorable=not unresolved)
        for obj in (intent, target):
            obj['direction'] = policy
        stats[policy['effective_policy']] += 1
        stats[policy['source']] += 1


def migrate(story, rules, stats):
    cases = {}
    for case in story['stage_b_eval_cases']:
        annotate(case,rules,stats)
        cases[case['case_id']] = case
    for event in story.get('evaluation_stream',[]):
        item = event['payload']
        if 'gold_intent_template' in item:
            annotate(item,rules,Counter())
            source = cases[item['case_id']]
            for key in ('gold_intent_template','expected_gt'):
                if item[key]!=source[key]:
                    raise ValueError(f"回放真值不一致 {item['case_id']}")


def run(apply=False):
    rules = BusinessRuleEngine(load_config()['business_rules'])
    stats = Counter()
    changes = {}
    for batch in BATCHES:
        for path in sorted((ROOT/'runs'/batch/'eval_ground_truth').glob('*.jsonl')):
            raw = path.read_bytes()
            lines = []
            for line in raw.decode('utf8').splitlines(keepends=True):
                story = json.loads(line)
                migrate(story,rules,stats)
                lines.append(json.dumps(story,ensure_ascii=False)+line[len(line.rstrip('\r\n')):])
            new = ''.join(lines).encode('utf8')
            if new!=raw:
                changes[path]=(raw,new)
    if (stats['有保障模板'],stats['无保障模板'],stats['用户指定'],stats['方向待定'],stats['业务默认'])!=(1061,983,3,0,1071):
        raise ValueError(stats)
    print(stats,'变更文件',len(changes))
    if not apply:
        return
    with TemporaryDirectory(dir=ROOT/'.cache') as folder:
        written = []
        try:
            for i,(path,(old,new)) in enumerate(changes.items()):
                tmp = Path(folder)/str(i)
                tmp.write_bytes(new)
                if path.read_bytes()!=old:
                    raise ValueError(f'文件已变化 {path}')
                tmp.replace(path)
                written.append(path)
        except Exception:
            for path in written:
                path.write_bytes(changes[path][0])
            raise


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--apply',action='store_true')
    run(parser.parse_args().apply)
