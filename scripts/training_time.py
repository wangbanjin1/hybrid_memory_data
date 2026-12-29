"""Single-turn time expressions and evidence-only ground truth."""
from itertools import product

from src.pipeline.stock_factors import ROOT, leaves, load

TREE = {p for dim in load(ROOT / '因子树/因子树.json')['维度'] for p in leaves(dim)}
TIME = load(ROOT / '素材库/时间/日期与时刻.json')
COMBO = '场景任务 / 时间 / 时间要素组合 / '
PRESENCE = '意图表达 / 信息呈现 / 保障时间 / '
START, END, LENGTH = '开始时间', '结束时间', '持续时长'
SHAPES = {(): '未提及', (START,): '仅开始', (END,): '仅结束', (LENGTH,): '仅时长',
          (START, END): '起止时间', (START, LENGTH): '开始时间与时长',
          (END, LENGTH): '结束时间与时长', (START, END, LENGTH): '三项齐全'}


def minutes(clock):
    h, m = map(int, clock.split(':'))
    return h * 60 + m


def clock(n):
    if not 0 <= n < 1440:
        raise ValueError('当日时间越界')
    return f'{n//60:02}:{n%60:02}'


def tagged_time(shape, rng):
    if not shape:
        return ''
    form = SHAPES[shape]
    if len(shape) >= 2 and COMBO + form not in TREE:
        raise ValueError(form)
    # Pick compatible endpoints together. Never sample an independent third value.
    options = []
    for start, end, duration in product(TIME[START], TIME[END], TIME[LENGTH]):
        if minutes(TIME[END][end]) - minutes(TIME[START][start]) == TIME[LENGTH][duration]:
            options.append((start, end, duration))
    words = dict(zip((START, END, LENGTH), rng.choice(options)))
    words['日期'] = rng.choice(list(TIME['日期']))
    template = rng.choice(TIME['时间呈现'][form])
    fields = {k: '{' + f'{k}|{v}|=|{TIME[k][v]}' + ('|分钟' if k == LENGTH else '') + '}'
              for k, v in words.items()}
    return template.format_map(fields)


def time_truth(slots):
    values = {s['type']: s['canonical'] for s in slots if s['group'] == '时间'}
    shape = tuple(k for k in (START, END, LENGTH) if k in values)
    derived = {}
    if len(shape) >= 2:
        if END not in values:
            derived[END] = clock(minutes(values[START]) + values[LENGTH])
        elif START not in values:
            derived[START] = clock(minutes(values[END]) - values[LENGTH])
        else:
            duration = minutes(values[END]) - minutes(values[START])
            if duration <= 0 or duration != values.get(LENGTH, duration):
                raise ValueError('起止时间与持续时长矛盾')
            if LENGTH not in values:
                derived[LENGTH] = duration
    paths = {PRESENCE + title + ('是' if known else '否') for title, known in (
        ('是否提及时间 / ', bool(values)),
        ('开始时间能否唯一确定 / ', START in values or START in derived),
        ('结束时间能否唯一确定 / ', END in values or END in derived))}
    if len(shape) >= 2:
        paths.add(COMBO + SHAPES[shape])
    return dict(form=SHAPES[shape], explicit=values, derived=derived, duration_unit='分钟',
                unresolved=[k for k in (START, END, LENGTH) if k not in values and k not in derived]), paths
