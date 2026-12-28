"""检查任务所需的结构投影。通过只表示有候选，不代表请求级事实成立。"""

from __future__ import annotations

import json
from pathlib import Path

SEP = " / "
STATE = "故事线 / 状态演进 / "
LIFE = STATE + "偏好生命周期 / "
REP = "故事线 / 事件关系 / 有效重复次数"
EXP = STATE + "处理经验生命周期 / "
FREQ_BRANCHES = (
    LIFE + "无偏好形成",
    LIFE + "已形成并保持 / 形成来源 / 重复归纳",
    LIFE + "已形成后演进 / 形成来源 / 重复归纳",
)


def canonical(paths):
    """保留原生命周期事实。只拆已知旧版前缀，不对任意同名叶子作替换。"""
    result = set()
    for path in paths:
        for parent in FREQ_BRANCHES:
            old = parent + SEP + "有效重复次数"
            if path.startswith(old + SEP):
                result.add(parent)
                path = REP + path[len(old) :]
                break
        if path.startswith(STATE + "偏好变化方式 / 发生变化 / "):
            path = path.replace(STATE + "偏好变化方式 / 发生变化 / ", LIFE + "已形成后演进 / ", 1)
        result.add(path)
    return sorted(result)


def _index(nodes):
    for n in nodes:
        yield n["路径"]
        yield from _index(n["子项"])


_TREE = Path(__file__).resolve().parents[2] / "因子树/因子树.json"
KNOWN = frozenset(_index(json.loads(_TREE.read_text(encoding="utf-8-sig"))["维度"]))

# 同一表达槽内允许替代，跨槽条件仍须同时出现。这里只识别能从树路径观测的部分。
INFO = {
    "P3_002": (("是否指明指标", "是"), ("是否给出数值或档位", "是")),
    "P3_003": (("是否提及活动", "是"), ("是否提及时间", "是"), ("是否提及体验要求", "是")),
    "P3_005": (("是否引用外部或历史信息", "是"), ("历史依据是否存在", "是")),
    "P3_006": (("是否引用外部或历史信息", "是"), ("是否给出数值或档位", "是")),
    "P3_008": (("是否引用外部或历史信息", "是"),),
    "P3_011": (("是否引用外部或历史信息", "是"), ("历史依据是否存在", "是")),
    "P3_012": (("是否引用外部或历史信息", "是"), ("历史依据是否存在", "是")),
    "P3_019": (("是否提及应用", "否"), ("是否提及活动", "是")),
    "P3_020": (("是否提及体验要求", "否"),),
    "P3_025": (("是否提及应用", "否"), ("是否提及活动", "否")),
    "P3_026": (("是否提及时间", "否"),),
    "P3_027": (("是否提及体验要求", "否"),),
    "P3_028": (("是否提及应用", "否"), ("是否提及时间", "否")),
    "P3_029": (("是否提及应用", "否"), ("是否提及体验要求", "否")),
    "P3_030": (("是否提及应用", "否"), ("是否提及时间", "否"), ("是否提及体验要求", "否")),
}
LABEL = {"P2": "诉求主干", "P3": "信息呈现", "P5": "私有叫法", "偏好变化方式": "变化轨迹"}
ALIASES = {
    "偏好变化方式": "变化轨迹",
    "子业务类型": "业务类型",
    "画质要求": "降级容忍度",
    "参数数量": "指标覆盖档位",
}


def inspect_conditions(task, paths):
    """返回命中的完整路径和缺失或矛盾的必要条件。禁止按末级名称全树搜索。"""
    prefixes = task.get("检查路径", [])
    candidates = sorted(set(canonical(paths)) & KNOWN)
    hits = {p: [x for x in candidates if x == p or x.startswith(p + SEP)] for p in prefixes}
    found = sorted({x for group in hits.values() for x in group})
    missing = []

    def values(name):
        return {
            seg
            for p, xs in hits.items()
            if p.endswith(SEP + name)
            for x in xs
            for seg in x[len(p) :].split(SEP)
            if seg
        }

    for key, rule in task["conditions"].items():
        opts = set(rule.split("|"))
        observed = values(ALIASES.get(key, key))
        if key in {"初始偏好", "初始个人约定"} and rule == "无":
            # 当前版本初态固定为空。显式矛盾不能由缺省规则覆盖。
            ok = not (observed - {"无"}) and any(p.endswith(SEP + key) for p in prefixes)
        elif key == "P2":
            main = [bool(xs) for p, xs in hits.items() if p.startswith("意图表达 / 诉求主干 / ")]
            ok = bool(main) and (all(main) if rule == "P2_001" else any(main))
        elif key == "P3":
            ok = any(all(v in values(k) for k, v in INFO[code]) for code in opts if code in INFO)
        elif key == "P5":
            ok = any(xs and " / 私有叫法 / " in p for p, xs in hits.items())
        elif key == "有效重复次数":
            tiers = observed & {"零次", "偶发未达门槛", "刚达门槛", "稳定高频"}
            ok = len(tiers) == 1 and tiers <= (
                {"偶发未达门槛"} if rule == "weak" else {"刚达门槛", "稳定高频"}
            )
        elif key == "简称对应对象数":
            ok = "唯一指向" in observed and rule == "1"
        elif key == "目标应用":
            ok = "指定应用" in observed
        elif key == "复杂表达" or rule == "positive":
            ok = bool(observed)
        elif key == "参数数量":
            ok = "必选与可选并存" in observed or "多指标" in values("参数数量")
        elif key == "画质要求":
            ok = bool(
                observed
                & ({"不允许降级"} if rule == "坚持原画" else {"指定可接受档位", "指定最低要求"})
            )
        else:
            ok = bool(opts & observed)
        if not ok:
            missing.append(LABEL.get(key, key))
    for key, want in task.get("mutex", {}).items():
        if key == "历史" and want not in values("历史范围"):
            missing.append("历史范围")
        if key == "经验":
            branch = "已沉淀并保持" if want == "有效" else "已沉淀后变更"
            if not any(x.startswith(EXP + branch + SEP) for x in found):
                missing.append("处理经验生命周期")
        if key == "偏好":
            branch = {"稳定": "已形成并保持", "弱": "无偏好形成", "迁移": "已形成后演进"}[want]
            if not any(x == LIFE + branch or x.startswith(LIFE + branch + SEP) for x in candidates):
                missing.append("偏好生命周期")
    required_window = task.get("观察窗口要求")
    if required_window:
        terms = values("变更期限")
        if not (
            ("有效期内" in terms)
            if required_window == "有效期内"
            else bool(terms & {"到期之后", "长期"})
        ):
            missing.append("观察窗口")
    if any(" / 历史方法 / " in p for p in prefixes) and not any(
        " / 历史方法 / " in x for x in found
    ):
        missing.append("历史方法")
    if "偏好" in task.get("mutex", {}):
        expected = [p for p in prefixes if p in FREQ_BRANCHES]
        if expected and not any(hits[p] for p in expected):
            missing.append("形成来源")
    if not found:
        missing.append("无匹配路径")
    return found, sorted(set(missing))
