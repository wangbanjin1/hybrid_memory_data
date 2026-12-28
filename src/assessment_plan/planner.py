"""Plan a single user's shared history and independently scored requests."""

import json
from collections import Counter, defaultdict
from decimal import ROUND_HALF_UP, Decimal
from hashlib import sha256

from .factors import CONFIG, DEFAULT, TASKS, business_constraints, grid, invalid, span_days
from .task_registry import TASK_META, paired_partners, task_branch

HISTORY_KEYS = set(CONFIG["story"]) | {"目标应用", "子业务类型", "历史范围", "历史异常", "重复关系"}


def key_for(f):
    return sha256(json.dumps(f, sort_keys=True).encode()).hexdigest()[:20]


def thresholds(profile):
    bands = DEFAULT["memory"]["frequency_bands_by_activity"][profile.get("activity", "medium")]
    return {
        "H": bands["high_freq_fastpath"][0],
        "C": profile.get("cycle_min", 4),
        "weak": bands["weak_confirm"],
    }


def matches(f, task, limits):
    # 只检查已明确规划的状态，不从出现次数推断偏好或补造处理经验。
    preference = task["mutex"].get("偏好")
    if preference and "偏好生命周期" in f:
        target = {"稳定": "已形成并保持", "迁移": "已形成后演进", "弱": "无偏好形成"}
        if f["偏好生命周期"] != target[preference]:
            yield "偏好生命周期与任务要求不符"
        if preference == "稳定" and f.get("形成来源") != "重复归纳":
            yield "直接约定不能充当重复归纳证据"
    if task.get("观察窗口要求") and "观察窗口" in f and f.get("变更期限") == "限期":
        window = "有效期内" if task["观察窗口要求"] == "有效期内" else "到期之后"
        if f["观察窗口"] != window:
            yield "限期偏好的观察时点不符"
    if "处理经验生命周期" in f and task["mutex"].get("经验"):
        target = "已沉淀并保持" if task["mutex"]["经验"] == "有效" else "已沉淀后变更"
        if f["处理经验生命周期"] != target:
            yield "处理经验生命周期与任务要求不符"
    if task["mutex"].get("经验") == "有效" and (
        f.get("处理经验变更", "保持") != "保持" or f.get("初始处理经验") == "仅有已停用经验"
    ):
        yield "需要仍有效的处理经验"
    if (
        task["group"] in ("F3", "E4")
        and task["dependent"]
        and (f.get("经验适用条件变化") == "关键条件改变" or f.get("处理反馈") == "明确无效")
        and task["mutex"].get("经验") == "有效"
    ):
        yield "原经验无效或超出适用条件"
    if (
        task["cost"]
        and f.get("参数合法性", "合法") != "合法"
        and "参数合法性" not in task["conditions"]
    ):
        yield "当前任务不检验非法参数"
    if task["cost"] and f.get("时间合法性", "有效") != "有效" and "时间合法性" not in task["conditions"]:
        yield "当前任务不检验非法时间"
    if (
        task["cost"]
        and f.get("业务合法性", "白名单内") != "白名单内"
        and "业务合法性" not in task["conditions"]
        and f["P2"] not in ("P2_027", "P2_033")
    ):
        yield "业务越界与任务不符"
    if task["modes"] and f["交互模式"] not in task["modes"]:
        yield "交互模式需 " + "/".join(task["modes"])
    if task["group"].startswith("I"):
        if (
            task["group"] != "I1"
            and f["P2"] == "P2_006"
            and task["conditions"].get("P2") != "P2_006"
        ):
            yield "假设咨询不能作为办理或协商请求"
        if f["P3"] in {"P3_005", "P3_006", "P3_007", "P3_011", "P3_012"} or (
            f.get("时间参考基准") == "历史事件"
            or f.get("参数参考基准") in ("历史实测值", "历史申请值")
        ):
            yield "独立请求不能依赖历史"
    if task["group"] in ("F1", "F2", "F3", "E4") and f["P2"] not in (
        "P2_002",
        "P2_003",
        "P2_005",
        "P2_007",
        "P2_008",
    ):
        yield "请求主干不支持该记忆任务"
    for name, rule in task["conditions"].items():
        value = f.get(name, '无' if name in ('初始偏好','初始个人约定','初始处理经验') else None)
        if name == "降档例外":
            value = "是" if f.get("场馆") == "普通" or f.get("画质要求") == "坚持原画" else "否"
        if name == "复杂表达":
            value = (
                "是"
                if (
                    f.get("P1") == "P1_001"
                    or f.get("P5") in ("P5_001", "P5_003")
                    or f.get("P4") == "P4_013"
                )
                else "否"
            )
        if rule.startswith(">="):
            ok = value is not None and value >= limits[rule[2:]]
        elif rule == "positive":
            ok = bool(value)
        elif rule == "weak":
            lo, hi = limits["weak"]
            ok = value is not None and lo <= value <= hi
        else:
            allowed = set(rule.split("|"))
            if isinstance(value, (list, set, tuple)):
                ok = any(str(v) in allowed for v in value)
            else:
                ok = value is not None and str(value) in allowed
        if not ok:
            yield f"{name}需{rule}，当前{value if value is not None else '未选'}"


def requirements(f, task, limits):
    n = f.get("有效重复次数", 0)
    costs = dict(
        H=limits["H"],
        N=n,
        B=int(f.get("初始偏好", "无") == "无"),
        D=f.get("干扰事件数量", 0),
        T=int(
            "无关业务" in f.get("干扰事件类型")
            if isinstance(f.get("干扰事件类型"), (list, set, tuple))
            else f.get("干扰事件类型") == "无关业务"
        ),
    )
    packs = {k: int(costs.get(v, v)) for k, v in task["history"].items()}
    if "变更" in packs and f.get("临时变更叠加", "无叠加") != "无叠加":
        packs["变更"] = 2
    if "已执行事实" in packs and n:
        packs = {"自主选择" if f.get("配置选择方式") == "用户自主选择" else "重复记录": n}
    if (
        "长期基线" in packs
        and f.get("初始偏好") == "无"
        and n >= limits["H"]
        and (f.get("重复关系") == "同配置" and f.get("配置选择方式") == "用户自主选择")
    ):
        packs["长期基线"] = 0
    return packs


def event_count(packs, floor):
    # An event-fact checkpoint can observe any already required executed episode.
    reusable = any(packs[k] for k in ("同日两场", "子业务对照", "场所关联", "目标场次", "使用印证"))
    return max(sum(packs.values()) - (packs["已执行事实"] if reusable else 0), floor)


def candidates(f, profile, audit):
    limits = thresholds(profile)
    history = {k: v for k, v in f.items() if k in HISTORY_KEYS}
    for code, task in TASKS.items():
        check = task["cost"] == 0
        if (task["group"] == "E4") != (profile.get("pool", "regular") == "holdout"):
            audit[code] = ["不属于当前任务池"]
            continue
        reasons = list(matches(f, task, limits))
        if reasons:
            audit[code] = reasons
            continue
        packs = requirements(f, task, limits)
        locks = task["mutex"].copy()
        if any(packs.values()):
            locks["历史"] = "已有"
        if f.get("历史范围") and locks.get("历史", f["历史范围"]) != f["历史范围"]:
            audit[code] = ["目标历史范围与所需证据冲突"]
            continue
        dependent = task["dependent"]
        track = "节点" if check else ("依赖" if dependent else "独立")
        obs = CONFIG["observation"]
        recall = (
            obs[task["group"]] if check else obs["M3"]["dependent" if dependent else "independent"]
        )
        combo = key_for(history if check else f)
        days = span_days(f, code == "F2_POS_PERIODIC_RESTORE")
        if code == "M2_POS_AFTER_TTL_OR_UPDATE" and f["变更期限"] == "限期":
            days = max(days, profile.get("min_ttl_days", 0))
        yield dict(
            id=code,
            title=task["title"],
            evidence={k: CONFIG["evidence"][k] for k, v in packs.items() if v},
            combo=combo,
            track=track,
            packs=packs,
            locks=locks,
            days=days,
            check=task["check"],
            observe=recall,
            conditions=task["conditions"],
            standalone_events=event_count(Counter(packs), 0),
            requests=task["cost"],
        )


def budget(spec):
    for key in ("events", "requests", "days"):
        if type(spec[key]) is not int or spec[key] < 0:
            raise ValueError(key)
    ratio = Decimal(str(spec["ratio"]))
    if not 0 <= ratio <= 1:
        raise ValueError("ratio")
    dep = int((ratio * spec["requests"]).quantize(Decimal(1), rounding=ROUND_HALF_UP))
    return {"依赖": dep, "独立": spec["requests"] - dep}


def base_cost(f):
    background = Counter()
    if f.get("有效重复次数"):
        key = "自主选择" if f.get("配置选择方式") == "用户自主选择" else "重复记录"
        background[key] = f["有效重复次数"]
    if f.get("干扰事件数量"):
        background["干扰"] = f["干扰事件数量"]
    if "变更期限" in f:
        background["变更"] = 1 if f.get("临时变更叠加", "无叠加") == "无叠加" else 2
    floor = max(
        2 if f.get("跨源事件关联") == "不同场次" else 0,
        f.get("历史回溯距离", -1) + 1,
        int("事件执行状态" in f),
        2 if "事件时间关系" in f or f.get("目标时段覆盖") == "跨时段" else 0,
    )
    return background, floor


def solve(items, story, spec, quotas, coverage, bound, *, reserved_events=None):
    """Exact subset search for bounded grids; report truncation explicitly."""
    base, floor = base_cost(story)
    if reserved_events is not None:
        base |= Counter(reserved_events)
    used = coverage.get("tasks", {})
    pairs = coverage.get("pairs", {})
    branch_used = Counter(coverage.get("branches", {}))
    if not branch_used and used:
        for task_id, cnt in used.items():
            if task_id in TASK_META:
                branch_used[task_branch(task_id)] += cnt

    same_history_pairs = {}
    for item in items:
        code = item["id"]
        if code in TASK_META:
            partners = {
                t
                for p in paired_partners(code, same_history_only=True)
                for t in p["tasks"]
                if t != code
            }
            same_history_pairs[code] = partners
        else:
            same_history_pairs[code] = set()

    def order(item):
        code = item["id"]
        b_cnt = branch_used.get(task_branch(code), 0) if code in TASK_META else 0
        return (
            used.get(code, 0),
            b_cnt,
            pairs.get(code + "@" + item["combo"], 0),
            sum(item["packs"].values()),
            code,
            item["combo"],
        )

    items = sorted(items, key=order)
    best = None
    visited = 0

    def reason(x, counts, locks, packs, occupied):
        if x["track"] != "节点" and x["combo"] in occupied:
            return "该请求组合已分配"
        if any(k in locks and locks[k] != v for k, v in x["locks"].items()):
            return "互斥历史条件"
        if x["days"] > spec["days"]:
            return "跨度不足"
        if event_count(packs | Counter(x["packs"]), floor) > spec["events"]:
            return "历史容量不足"
        if x["track"] != "节点" and counts[x["track"]] >= quotas[x["track"]]:
            return x["track"] + "题量已满"
        return ""

    def visit(start, chosen, counts, locks, packs, occupied, ids, branches, score):
        nonlocal best, visited
        visited += 1
        rank = (*score, -event_count(packs, floor))
        if best is None or rank > best[0]:
            best = (rank, chosen, counts, locks, packs, occupied, branches)
        for pos in range(start, len(items)):
            if visited >= bound:
                break
            x = items[pos]
            if reason(x, counts, locks, packs, occupied):
                continue
            code = x["id"]
            pair = code + "@" + x["combo"]
            req = x["track"] != "节点"
            new = code not in ids
            b_id = task_branch(code) if code in TASK_META else code
            new_uncovered_branch = int(b_id not in branches and not branch_used.get(b_id))
            new_branch_in_batch = int(b_id not in branches)
            pair_complete = int(bool(same_history_pairs.get(code, set()) & ids))
            gain = (
                int(req),
                int(new and not used.get(code)),
                new_uncovered_branch,
                pair_complete,
                int(new),
                new_branch_in_batch,
                int(not pairs.get(pair)),
                -used.get(code, 0) - pairs.get(pair, 0),
            )
            visit(
                pos + 1,
                chosen + [x],
                counts + Counter([x["track"]]),
                locks | x["locks"],
                packs | Counter(x["packs"]),
                occupied | ({x["combo"]} if req else set()),
                ids | {code},
                branches | {b_id},
                tuple(a + b for a, b in zip(score, gain)),
            )

    visit(0, [], Counter(), {}, base, set(), set(), set(), (0, 0, 0, 0, 0, 0, 0, 0))
    rank, chosen, counts, locks, packs, occupied, chosen_branches = best
    rejected = [
        dict(
            x,
            reason=reason(x, counts, locks, packs, occupied) or "覆盖得分较低或搜索达到上限",
        )
        for x in items
        if x not in chosen
    ]
    current = base
    selected = []
    for x in chosen:
        merged = current | Counter(x["packs"])
        code = x["id"]
        selected.append(
            dict(
                x,
                added_events=event_count(merged, floor) - event_count(current, floor),
                prior_task_count=used.get(code, 0),
                prior_pair_count=pairs.get(code + "@" + x["combo"], 0),
                l2_branch=task_branch(code) if code in TASK_META else "",
            )
        )
        current = merged
    total_events = event_count(packs, floor)
    standalone_sum = sum(x["standalone_events"] for x in chosen)
    reuse_saved = max(0, standalone_sum - total_events)
    branch_delta = {
        b: {"before": branch_used.get(b, 0), "after": branch_used.get(b, 0) + sum(1 for x in chosen if x["id"] in TASK_META and task_branch(x["id"]) == b)}
        for b in sorted(chosen_branches)
    }
    return dict(
        story=story,
        score=rank,
        selected=selected,
        rejected=rejected,
        initial_events=event_count(base, floor),
        events=total_events,
        standalone_events_sum=standalone_sum,
        reuse_saved_events=reuse_saved,
        branch_coverage_delta=branch_delta,
        days=max([span_days(story)] + [x["days"] for x in chosen]),
        evidence=dict(packs),
        actual={k: counts[k] for k in ("节点", "独立", "依赖")},
        shortage={k: n - counts[k] for k, n in quotas.items()},
        visited=visited,
        truncated=visited >= bound,
    )


def plan(job):
    profile = job.get("profile", {})
    limits = thresholds(profile)
    if type(limits["C"]) is not int or limits["C"] < 2:
        raise ValueError("cycle_min")
    ttl = profile.get("min_ttl_days", 0)
    if type(ttl) is not int or ttl < 0:
        raise ValueError("min_ttl_days")
    if profile.get("pool", "regular") not in ("regular", "holdout"):
        raise ValueError("pool")
    spec = job["capacity"]
    quotas = budget(spec)
    coverage = job.get("coverage", {})
    for group in ("tasks", "pairs"):
        if any(type(n) is not int or n < 0 for n in coverage.get(group, {}).values()):
            raise ValueError("覆盖次数必须是非负整数")
    by_story = defaultdict(dict)
    stories = {}
    audit = {}
    combinations = {}
    bound = job.get("search_limit", 100000)
    if type(bound) is not int or bound < 1:
        raise ValueError("search_limit")
    for axes in job["grids"]:
        for f in grid(axes):
            for p in ("P1", "P4", "P5"):
                f.setdefault(p, p + "_000")
            key = key_for(f)
            if key in audit:
                continue
            combinations[key] = f
            problems = list(invalid(f, profile))
            if problems:
                audit[key] = {"invalid": problems}
                continue
            story = {k: v for k, v in f.items() if k in HISTORY_KEYS}
            sk = key_for(story)
            base, floor = base_cost(story)
            if event_count(base, floor) > spec["events"] or span_days(story) > spec["days"]:
                audit[key] = {"invalid": ["故事线最低事件数或时间跨度超出预算"]}
                continue
            stories[sk] = story
            misses = {}
            audit[key] = {
                "story": sk,
                "unmatched": misses,
                "matched": [],
                "business": business_constraints(f, profile),
            }
            options = by_story[sk]
            for x in candidates(f, profile, misses):
                audit[key]["matched"].append(x["id"])
                options[x["combo"], x["id"]] = x
    results = {
        k: solve(list(v.values()), stories[k], spec, quotas, coverage, bound)
        for k, v in by_story.items()
    }
    best = max(results, key=lambda k: results[k]["score"], default=None)
    return dict(
        target=quotas,
        pool=profile.get("pool", "regular"),
        capacity=spec,
        thresholds=limits,
        best=best,
        result=results.get(best),
        alternatives={k: r for k, r in results.items() if k != best},
        combinations=combinations,
        audit=audit,
        truncated=any(r["truncated"] for r in results.values()),
    )


def credited(coverage, accepted):
    """Return new counts only for externally accepted observations, never all candidates."""
    tasks = Counter(coverage.get("tasks", {}))
    pairs = Counter(coverage.get("pairs", {}))
    for x in accepted:
        tasks[x["id"]] += 1
        pairs[x["id"] + "@" + x["combo"]] += 1
    return {"tasks": dict(tasks), "pairs": dict(pairs)}
