"""Plan each object first. Relationships describe the resulting bindings."""
from copy import deepcopy
from functools import lru_cache
import json
from pathlib import Path

ASSURANCE = "意图生成体验保障"


def active_fields(time_mode, param_mode, metric_count):
    """Return only applicable selectors before assigning any concrete value."""
    if time_mode not in ("直接指定", "相对调整"):
        raise ValueError("未知时间设定方式")
    if type(metric_count) is not int or metric_count < 0:
        raise ValueError("指标数必须为非负整数")
    if param_mode not in ("未指定", "绝对赋值", "增量调整", "相对比例调整", "档位调整"):
        raise ValueError("未知参数调整方式")
    if (param_mode == "未指定") != (metric_count == 0):
        raise ValueError("指标数与参数状态冲突")
    active = []
    if time_mode == "相对调整":
        active.extend(["时间参考基准", "时间调整方式"])
    if param_mode not in ("绝对赋值", "未指定"):
        active.append("参数参考基准")
    if metric_count > 1:
        active.append("多指标关系")
    return active


@lru_cache(maxsize=1)
def domains():
    root = Path(__file__).resolve().parents[2]
    tree = json.loads((root / "因子树/因子树.json").read_text(encoding="utf-8-sig"))
    task = next(d for d in tree["维度"] if d["名称"] == "场景任务")
    app = next(e for e in task["子项"] if e["名称"] == "业务与应用")
    return {d["名称"]: d.get("状态") != "预留扩展" for d in app["子项"]}


def compose(items, *, preview=False):
    """A binding ID denotes shared intent. Equal scalar values need not be shared."""
    if not items:
        raise ValueError("任务列表不能为空")
    groups = {"时间": {}, "参数": {}}
    tasks = []
    for pos, obj in enumerate(items, 1):
        name = obj["大场景"]
        if name not in domains():
            raise ValueError("未知大场景")
        if not domains()[name] and not preview:
            raise ValueError(f"{name}仍为预留扩展")
        item = deepcopy(obj)
        item["序号"] = pos
        if "参数" not in item or "时间" not in item:
            raise ValueError("缺少任务时间或参数")
        param = item["参数"]
        omitted = param is None or str(param).startswith(("未指定", "不适用"))
        count = len(param) if isinstance(param, (dict, list)) else int(not omitted)
        mode = item.get("参数方式", "绝对赋值" if count else "未指定")
        item["激活字段"] = active_fields(item.get("时间方式", "直接指定"), mode, count)
        for field in ("时间参考基准", "时间调整方式", "参数参考基准", "多指标关系"):
            if field in item and field not in item["激活字段"]:
                raise ValueError(f"未激活字段不能赋值：{field}")
        if not all(isinstance(item.get(field), str) and item[field].strip()
                   for field in ("应用标识", "子业务类型")):
            raise ValueError("缺少应用或用途")
        for field, values in groups.items():
            ref = item.setdefault(field + "组", str(pos))
            if not isinstance(ref, str) or not ref.strip() or field not in item:
                raise ValueError(f"{field}绑定缺失")
            if values.setdefault(ref, item[field]) != item[field]:
                raise ValueError(f"共享{field}内容冲突")
        tasks.append(item)
    names = list(dict.fromkeys(t["大场景"] for t in tasks))
    relation = {}
    if len(tasks) > 1:
        relation["场景跨度"] = "同大场景多业务" if len(names) == 1 else "跨大场景多业务"
        for k, vals in groups.items():
            relation["业务×" + k] = ("共享" if len(vals) == 1 else
                                   "独立" if len(vals) == len(tasks) else "部分共享")
        for k in ("应用标识", "子业务类型"):
            relation[k] = "相同" if len({o[k] for o in tasks}) == 1 else "不同"
    return {"任务数": len(tasks), "涉及场景": names, "任务实例": tasks, "关系": relation,
            "含预留场景": any(not domains()[s] for s in names)}


def bind_scene(objects, window, shared_time=False):
    items = []
    for j, obj in enumerate(objects, 1):
        items.append({**obj.get("路由条件", {}), "大场景": obj.get("大场景", ASSURANCE), "应用标识": obj["应用标识"],
                      "子业务类型": obj["子业务类型"], "时间": window,
                      "时间组": "共用" if shared_time else str(j), "参数": obj["体验参数"],
                      "业务边界": "域外拒识" if obj["应用标识"] == "outside_home_broadband" else "域内"})
    return compose(items)


def validate_scene(scene):
    objects = scene["业务对象"]
    rows = objects["业务对象列表"]
    expected = "多业务" if len(rows) > 1 else "单业务"
    if not rows or objects["业务数量"] != expected:
        return ["业务数量与任务实例不符"]
    plan = bind_scene(rows, scene["保障时间"], "多业务共享时间" in scene["跨要素组合关系"])
    errors = []
    # Legacy traces predate both per-object domain tags and explicit bindings.
    if ("任务规划" in scene or any("大场景" in row for row in rows)) and scene.get("任务规划") != plan:
        errors.append("任务实例与业务对象、时间或参数绑定不一致")
    if len(rows) == 1 and "多业务" in scene["跨要素组合关系"]:
        errors.append("单业务不能声明多业务关系")
    return errors

