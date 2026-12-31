"""Build routing-only inputs from preprocessed turns. Never read story or label fields."""
from datetime import datetime

FIELDS = ('task_id', 'session_id', 'turn', 'confirmed_scene', 'application',
          'business', 'start_time', 'end_time', 'status', 'duration_minutes',
          'direction', 'latency_ms')


def routing_input(text, *, source, user, session, turn, as_of, candidates=()):
    """The caller supplies only the upstream recall for this turn."""
    cutoff = datetime.fromisoformat(as_of)
    result = dict(text=text, source=source)
    latest = {}
    for item in candidates:
        if item['user_id'] != user:
            continue
        timestamp = datetime.fromisoformat(item['ingested_at'])
        if timestamp > cutoff:
            continue
        sid = item['session_id']
        if not sid or not item['task_id']:
            raise ValueError('历史候选缺少会话或任务标识')
        if sid == session and item['turn'] >= turn:
            continue
        candidate = {k: item[k] for k in FIELDS if k in item}
        candidate['scope'] = '本会话前轮' if sid == session else '历史会话'
        key = item['task_id']
        if key in latest:
            old_time, old = latest[key]
            if timestamp < old_time:
                continue
            if timestamp == old_time and candidate != old:
                raise ValueError('同一任务同一时刻存在冲突快照')
        latest[key] = timestamp, candidate
    if latest:
        result['history_candidates'] = [latest[k][1] for k in sorted(latest)]
    return result


def training_example(row, context=None):
    """Keep task linkage and routing targets outside the model input."""
    request = row['input']
    if context is None:
        inputs = dict(text=request['text'], source=request['source'])
        # Earlier releases only recorded a structured prior, without dialogue IDs.
        ids = request.get('history_candidates', [])
        if ids:
            if len(ids) != 1 or not request.get('previous'):
                raise ValueError('缺少上游候选快照，不能凭标注补造历史')
            inputs['history_candidates'] = [dict(task_id=ids[0], state=request['previous'])]
    else:
        inputs = routing_input(context.get('normalized_text', request['text']),
                               source=request['source'],
                               **{k: context[k] for k in ('user','session','turn','as_of','candidates')})
    links = row.get('history_links', [])
    visible = {c['task_id'] for c in inputs.get('history_candidates', [])}
    if any(link['task'] not in visible for link in links):
        raise ValueError('目标任务在当前轮不可见，须重新审核路由真值')
    if any(r.get('history') == '唯一有效候选' for r in row['routing']) and len(visible) != 1:
        raise ValueError('候选集合已变化，不能沿用唯一候选标签')
    if context and links:
        prior = request.get('previous') or {}
        for candidate in inputs.get('history_candidates', []):
            if candidate['task_id'] not in {link['task'] for link in links}:
                continue
            if candidate.get('status') in {'已撤销','已取消','已过期','已结束','失效'}:
                raise ValueError('目标任务已经失效，须重新审核历史关联')
            if any(key in candidate and field in prior and candidate[key] != prior[field]
                   for key,field in [('application','应用'),('business','业务'),
                                     ('duration_minutes','持续时间'),('direction','传输方向'),
                                     ('latency_ms','时延')]):
                raise ValueError('候选与原任务前态不一致')
    return dict(input=inputs, target=dict(routing=row['routing'], history_links=links))



def build_examples(samples, contexts=None):
    """Join upstream candidates by sample ID, without changing the source rows."""
    contexts = contexts or {}
    if set(contexts) - {r['id'] for r in samples}:
        raise ValueError('上下文与样本编号不匹配')
    return [dict(id=r['id'], **training_example(r, contexts.get(r['id']))) for r in samples]


if __name__ == '__main__':
    import argparse
    import json
    from pathlib import Path
    parser = argparse.ArgumentParser(description='预览路由训练输入，按样本编号关联上游候选')
    parser.add_argument('--contexts', type=Path)
    parser.add_argument('--sample')
    args = parser.parse_args()
    path = Path(__file__).resolve().parents[1] / 'data/intent_training/network.json'
    rows = json.loads(path.read_text('utf8'))['samples']
    contexts = json.loads(args.contexts.read_text('utf8')) if args.contexts else {}
    for example in build_examples(rows, contexts):
        if not args.sample or example['id'] == args.sample:
            print(json.dumps(example, ensure_ascii=False))