"""本地结构调度。叶子编号只在内存中使用，配置以完整路径定位。"""

from __future__ import annotations

import random
from collections import Counter, defaultdict
from dataclasses import dataclass
from itertools import product

from 因子组合实验 import routing as rt

LEAVES = set(rt.leaves) - rt.excluded - rt.derived
DECISIONS = {
    i
    for i, n in enumerate(rt.nodes)
    if n["类型"] in ("单选", "互斥选择", "可选", "多选") and rt.desc[i] & LEAVES
}
OPTIONS = {i: [j for j in rt.kids(i) if rt.desc[j] & LEAVES] for i in range(len(rt.nodes))}
ROWS = rt.read("configs/assessment_plan/sampling_baseline.json")
RULES = {rt.paths[row["路径"]]: row for row in ROWS}
MULTI = {i for i in DECISIONS if rt.nodes[i]["类型"] == "多选"}
TASKS = [x["任务"] for x in rt.tree["任务审核"]]
PREFIXES = (10, 50, 100, 200, 500)
BUCKETS = ("0", "1", "2", "3+")
# 选取能够独立取值的跨维度叶子，分母不依赖试跑是否命中。
CROSSES = [
    ("事件证据来源", "业务类型"),
    ("历史范围", "生效方式"),
    ("发生时段", "会话长度"),
    ("业务类型", "会话长度"),
    ("业务类型", "输入形态"),
    ("时间跨度", "输入形态"),
    ("会话长度", "输入形态"),
    ("事件证据来源", "输入形态"),
    ("参数边界", "会话长度"),
]
PAIRS = [(x, y) for a, b in CROSSES for x, y in product(OPTIONS[rt.by[a]], OPTIONS[rt.by[b]])]


def values(value):
    return set(value) if isinstance(value, list) else {value}


def validate_config():
    if (
        len(ROWS) != len(RULES)
        or RULES.keys() != DECISIONS
        or Counter(row["类别"] for row in ROWS) != dict(顶层基准=49, 条件次级基准=43, 平权因子=84)
    ):
        raise ValueError("决策路径或分类不一致")
    if len(MULTI) != 16 or {i for i, r in RULES.items() if "调度范围" in r} != MULTI:
        raise ValueError("多选配置不完整")
    for i, row in RULES.items():
        n = rt.nodes[i]
        if i in MULTI:
            lo, hi = row["调度范围"]
            if row["静态范围"] != [n["下限"], n["上限"]] or not n["下限"] <= lo <= hi <= n["上限"]:
                raise ValueError(row["路径"])
        if row["类别"] == "平权因子":
            if "基准值" in row:
                raise ValueError(row["路径"])
            continue
        base = values(row["基准值"])
        if not base <= set(map(rt.N, OPTIONS[i])) or not n["下限"] <= len(base) <= n["上限"]:
            raise ValueError(row["路径"])
        if row["类别"] == "条件次级基准" and row["激活条件"] not in CONDITIONS:
            raise ValueError(row["路径"])


# 条件以路由选项和实例事实的并集求值。可显式提供树外事实（如回执数）。
CONDITIONS = {
    "有目标事件": ("有目标事件",),
    "曾经生效": ("曾经生效",),
    "有干扰": ("有干扰",),
    "有执行记录": ("有执行记录",),
    "存在支线": ("存在支线",),
    "两场独立事件": ("两场独立事件",),
    "固定周期且重复间隔为日": ("固定周期", "日"),
    "固定周期": ("固定周期",),
    "存在重复行为": ("存在重复行为",),
    "双源同一场次": ("对话与单据", "同一场次"),
    "有历史方法或约定": ("有历史方法或约定",),
    "限期变更": ("限期",),
    "偏好发生变化": ("发生变化",),
    "同一对象存在多个回执": ("同一对象存在多个回执",),
    "有历史处理经验": ("有历史处理经验",),
    "意图生成体验保障": ("意图生成体验保障",),
    "多时间段": ("多时间段",),
    "多时间段且已指定参数": ("多时间段", "已指定参数"),
    "重复保障": ("重复保障",),
    "已指定参数": ("已指定参数",),
    "实际生效指标数至少两项": ("已指定参数", "多指标"),
    "多业务": ("多业务",),
    "同大场景多业务": ("多业务", "同大场景多业务"),
    "跨大场景多业务": ("多业务", "跨大场景多业务"),
    "多业务且已指定参数": ("多业务", "已指定参数"),
    "多业务、多时间段且已指定参数": ("多业务", "多时间段", "已指定参数"),
    "补充信息且已有缺项": ("补充信息", "已有缺项"),
    "回应上一轮": ("回应上一轮",),
    "存在多个意图": ("存在多个意图",),
    "存在历史或参照语境": ("存在历史或参照语境",),
    "网络状态已核实": ("网络状态已核实",),
    "引用外部或历史信息": ("引用外部或历史信息",),
    "需要记忆": ("需要记忆",),
    "多条跨类型记忆": ("需要记忆", "多条记忆（≥3条）", "跨类型记忆"),
}
validate_config()


def check_multi(i, selected, *, special=False):
    rule = RULES[i]
    lo, hi = rule["静态范围" if special else "调度范围"]
    if (
        not lo <= len(selected) <= hi
        or len(set(selected)) != len(selected)
        or not set(selected) <= set(map(rt.N, OPTIONS[i]))
    ):
        raise ValueError(f"{rule['路径']} 需要 {lo}–{hi} 个有效且不同的选项")


def changed(choices, facts=(), *, special=False):
    """每个实例使用节点编号到直接选项集合的映射，缺席分支不参与比较。"""
    context: set[str] = set(facts)
    for i, opts in choices.items():
        if i in MULTI:
            check_multi(i, opts, special=special)
        if i in RULES:
            context.update(opts)
            context.add(rt.N(i))
    if "已有" in context:
        context.add("有目标事件")
    if "曾经生效" in context:
        context.add("有执行记录")
    if context & {"已有", "上下文依赖", "跨渠道指代", "参照语境", "存在指代"}:
        context.add("存在历史或参照语境")
    if context & {"多业务", "并列提出需求", "同时表达互不依赖的多个任务"}:
        context.add("存在多个意图")
    net_verify_id = rt.paths.get("故事线 / 历史事件与证据 / 网络限制 / 网络状态是否已核实")
    if net_verify_id in choices and "是" in choices[net_verify_id]:
        context.add("网络状态已核实")
    ref_ext_id = rt.paths.get("意图表达 / 信息呈现 / 上下文指代 / 是否引用外部或历史信息")
    if ref_ext_id in choices and "是" in choices[ref_ext_id]:
        context.add("引用外部或历史信息")
        context.add("存在历史或参照语境")
    if context & {"情景与语义", "情景与程序", "语义与程序", "三类记忆协同"}:
        context.add("跨类型记忆")
    result = set()
    for i, opts in choices.items():
        row = RULES.get(i)
        if not row or "基准值" not in row:
            continue
        if any(x not in context for x in CONDITIONS.get(row.get("激活条件"), ())):
            continue
        if set(opts) != values(row["基准值"]):
            result.add(i)
    return result


def count_k(selection, facts=(), *, special=False):
    """以完整路径和直接取值计算一次配置的变化数。"""
    return len(
        changed(
            {rt.paths[p]: v if isinstance(v, list) else [v] for p, v in selection.items()},
            facts,
            special=special,
        )
    )


class Sampler:
    """供现有路由调用。概率为零时各合法选项随机等权。"""

    def __init__(self, bias):
        self.bias = bias

    def __call__(self, i, rng, force=frozenset()):
        if not rt.kids(i):
            return {i}
        options = OPTIONS[i]
        if i in RULES:
            row = RULES[i]
            must = [j for j in options if force & rt.desc[j]]
            if not must and "基准值" in row and self.bias and rng.random() < self.bias:
                base = values(row["基准值"])
                options = [j for j in options if rt.N(j) in base]
            else:
                n = rt.nodes[i]
                lo, hi = row.get("调度范围", (n["下限"], n["上限"]))
                count = rng.randint(max(lo, len(must)), min(hi, len(options)))
                options = must + rng.sample(
                    [j for j in options if j not in must], count - len(must)
                )
        return set().union(*(self(j, rng, force) for j in options))


EDGES = {
    i: [(j, rt.N(k)) for j, k in zip(rt.chain[i], rt.chain[i][1:]) if j in RULES] for i in LEAVES
}


def instance(leaves, facts, counts):
    choices = defaultdict(set)
    for leaf in leaves:
        for i, name in EDGES[leaf]:
            choices[i].add(name)
    counts.extend((i, len(opts)) for i, opts in choices.items() if i in MULTI)
    return changed(choices, facts)


@dataclass(frozen=True)
class Sample:
    leaves: int
    pairs: int
    tasks: int
    k: int
    fingerprint: tuple
    cardinalities: tuple
    changes: tuple
    plan: dict

    @property
    def compliant(self):
        for i, n in self.cardinalities:
            lo, hi = RULES[i]["调度范围"]
            if not lo <= n <= hi:
                return False
        return True


def mask(ids):
    return sum(1 << i for i in set(ids))


def measure(plan):
    # 主路由含所有轮次的动作并集。按实例拆回，避免把三轮动作算成一轮多选。
    z = set(plan["z"]) & LEAVES
    primary = z - rt.desc[rt.by["单轮交互行为"]]
    history = plan["history"]
    facts = set()
    if history:
        facts.add("有目标事件")
    if len(history) > 1:
        facts.add("两场独立事件")
    if plan["f"]["有效重复次数"] >= 2:
        facts.add("存在重复行为")
    if plan["f"]["参数数量"] == "多指标":
        facts.add("多指标")
    v = rt.vals(primary)
    if v & {"历史方法", "明确约定", "澄清后约定"}:
        facts.update(("有历史方法或约定", "有历史处理经验"))
    if "同一任务续报" in v and len(history) > 1:
        facts.add("同一对象存在多个回执")
    if "已有" in v:
        facts.add("已有")
    if "多业务" in v or "并列提出需求" in rt.vals(z):
        facts.add("存在多个意图")
    counts = []
    diffs = instance(primary, facts, counts)
    layout = [mask(primary)]
    for event in history[1:]:
        extra = set(event) & LEAVES
        layout.append(mask(extra))
        diffs.update(instance(extra, facts, counts))
        z.update(extra)
    for j, (_, actions, expression, _) in enumerate(plan["turns"]):
        turn = set(actions) & LEAVES
        if j:
            turn.update(set(expression) & LEAVES)
            facts.update(("回应上一轮", "已有缺项"))
        layout.append(mask(turn))
        diffs.update(instance(turn, facts, counts))
        z.update(turn)
    pairs = mask(i for i, (a, b) in enumerate(PAIRS) if a in z and b in z)
    # 每个实例已经通过 check_multi，失败会中止，禁止将不合规样本写入序列。
    return Sample(
        mask(z),
        pairs,
        mask(rt.match(plan)),
        len(diffs),
        (len(history), *layout),
        tuple(counts),
        tuple(RULES[i]["路径"] for i in sorted(diffs)),
        plan,
    )


def candidates(seed, bias):
    rng = random.Random(seed)
    while True:
        sampler = Sampler(rng.choice(bias) if bias else 0)
        plan = rt.plan(rng, rng.randrange(len(rt.modes)), sampler=sampler)
        if plan:
            yield measure(plan)


def schedule(seed, window=320, *, emit=None):
    """固定前瞻窗口，按欠额选桶，逐条提交并更新覆盖。预算不会改变已有前缀。"""
    if window < 1:
        raise ValueError("候选窗口必须为正")
    pools = [[] for _ in BUCKETS]
    seen = set()
    source = candidates(seed, (1, 0.98, 0.94, 0.86, 0.55, 0))
    leaves = pairs = tasks = 0
    counts = [0] * 4
    recent = []
    while True:
        bucket = min(range(4), key=lambda b: (counts[b], -b))
        target = window * 4 if bucket == 3 else window
        while len(pools[bucket]) < target:
            sample = next(source)
            b = min(3, sample.k)
            if sample.fingerprint not in seen and len(pools[b]) < window * 5:
                pools[b].append(sample)
                seen.add(sample.fingerprint)

        def score(s):
            return (
                (s.leaves & ~leaves).bit_count() * 7
                + (s.pairs & ~pairs).bit_count() * 3
                + (s.tasks & ~tasks).bit_count() * 6
            )

        pool = pools[bucket]
        scores = list(map(score, pool))
        high = max(scores)

        def overlap(i):
            a = pool[i].leaves
            return sum((a & prev).bit_count() / (a | prev).bit_count() for prev in recent)

        best = min((i for i, x in enumerate(scores) if x == high), key=overlap)
        s = pool.pop(best)
        if emit is not None:
            emit(s)
        leaves |= s.leaves
        pairs |= s.pairs
        tasks |= s.tasks
        counts[bucket] += 1
        recent = (recent + [s.leaves])[-12:]
        yield s


def summarize(stream, prefixes=PREFIXES):
    rows = []
    leaves = pairs = 0
    hits = [0] * len(TASKS)
    counts = [0] * 4
    similarity = 0.0
    valid = 0
    prior = []
    for n in range(1, max(prefixes) + 1):
        s = next(stream)
        valid += s.compliant
        leaves |= s.leaves
        pairs |= s.pairs
        counts[min(3, s.k)] += 1
        for i in range(len(hits)):
            hits[i] += (s.tasks >> i) & 1
        similarity += sum(
            (s.leaves & prev).bit_count() / (s.leaves | prev).bit_count() for prev in prior
        )
        prior.append(s.leaves)
        if n in prefixes:
            rows.append(
                dict(
                    预算=n,
                    叶子数=leaves.bit_count(),
                    叶子覆盖率=leaves.bit_count() / len(LEAVES),
                    两两数=pairs.bit_count(),
                    两两覆盖率=pairs.bit_count() / len(PAIRS),
                    任务数=sum(bool(x) for x in hits),
                    任务明细=dict(zip(TASKS, hits)),
                    变化桶=dict(zip(BUCKETS, counts)),
                    桶占比=dict(zip(BUCKETS, [x / n for x in counts])),
                    多选合规率=valid / n,
                    未覆盖叶子=[rt.nodes[i]["路径"] for i in sorted(LEAVES) if not leaves >> i & 1],
                    平均相似度=similarity / max(1, n * (n - 1) / 2),
                )
            )
    return rows


def pilot(seed=20261224, prefixes=PREFIXES, *, emit=None):
    return dict(
        种子=seed,
        叶子总数=len(LEAVES),
        任务总数=len(TASKS),
        关键分支=CROSSES,
        两两总数=len(PAIRS),
        增量调度=summarize(schedule(seed, emit=emit), prefixes),
        纯随机=summarize(candidates(seed, None), prefixes),
    )
