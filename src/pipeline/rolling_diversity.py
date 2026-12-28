"""Additional constrained proposals compete with the normal stream, without reserved slots."""
import random

from src.assessment_plan.sampling_scheduler import Sampler, measure, rt
from src.pipeline.rolling_procedures import ROUTE, STOP, supports_procedure
from src.pipeline.rolling_track_router import compute_storyline_richness

TASKS = tuple(t["任务标识"] for t in rt.tree["任务审核"])
# Only explicitly implemented realizations. All unconstrained decisions remain stochastic.
RECIPES = {
    ROUTE: ("处理经验类型", "资源查询"),
    STOP: ("处理经验变更", "停用"),
}


def proposals(seed, history_size, counts):
    rng = random.Random(f"combination:{seed}:{history_size}")
    for task, (parent, value) in RECIPES.items():
        # Diminishing exploration, no mandatory task frequency after first acceptance.
        if counts.get(task, 0) and rng.random() > 1 / (1 + counts[task]) ** .5:
            continue
        mode = rt.modes.index(rt.tasks[task]["modes"][0])
        guide = {rt.by["已有"], rt.at("是否引用外部或历史信息", "是"),
                 rt.at("事件证据来源", "对话与单据"), rt.at(parent, value),
                 rt.at("核心操作", "新建"), rt.at("输入形态", "自然语言")}
        emitted = 0
        for _ in range(48):
            plan = rt.plan(rng, mode, guide=guide, sampler=Sampler(rng.choice((0, .35, .65, .85))))
            if not plan or not plan["history"]:
                continue
            f = plan["f"]
            if not supports_procedure(task, f):
                continue
            sample = measure(plan)
            info = compute_storyline_richness(plan)
            if (not sample.tasks & (1 << TASKS.index(task)) or info["track"] == "pure_intent"
                    or info["has_contradiction"] or info["is_pseudo_weak"]):
                continue
            yield sample
            emitted += 1
            if emitted == 4:
                break


def similarity(mask, previous):
    return max(((mask & other).bit_count() / max(1, (mask | other).bit_count())
                for other in previous), default=0.0)


def facets(sample):
    f = sample.plan["f"]
    return (str(f.get("目标应用")), str(f.get("交互模式")), str(f.get("事件证据来源")),
            str(f.get("处理经验变更") or f.get("处理经验类型")), str(f.get("子业务类型")))


def balance(values, frequencies):
    # Inverse frequencies favor new dimensions as well as new joint business contexts.
    return sum(1 / (1 + frequencies[i, v]) for i, v in enumerate(values))


def business_mode(paths, mode):
    # Prefer a new combination of business type and interaction, even if the wording changed.
    businesses = sorted(p for p in paths if "业务与应用 / " in p and "业务类型 / " in p)
    return "|".join([mode, *businesses])
