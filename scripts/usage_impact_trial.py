"""隔离复验因子变更，使用独立字段推算期望名单，并在临时目录演练六批切换。"""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import shutil

from scripts.usage_release import (
    FREQ, LIVE, ROOT, STAGE, STAGING, USE, WORK, audit, dump, load, require, revision, rows,
)


def files(root):
    return {p.relative_to(root).as_posix(): sha256(p.read_bytes()).hexdigest()
            for p in root.rglob("*") if p.is_file()}


def cases():
    result = {}
    for batch in STAGING.glob("batch_*"):
        plans = {p["persona_id"]: p for p in load(batch / "user_plans.json")}
        for file in (batch / "eval_ground_truth").glob("*.jsonl"):
            for story in rows(file):
                uid = story["persona_id"]
                plan = plans[uid]
                usage = plan["service_usage_plan"]
                events = story["dynamic_stream"]["events"]
                result[uid] = (
                    usage["阶段"], usage["频率"],
                    {r["状态"] for e in events for r in e.get("运行情况", [])},
                    story["factor_paths"] + plan.get("factor_paths", []),
                )
    require(len(result) == 117, "故事线范围变化")
    return result


def change(tree, path, remove=False):
    def walk(nodes):
        for node in nodes:
            if node["路径"] == path:
                if remove:
                    nodes.remove(node)
                else:
                    node["依据"] += "（实验副本）"
                return True
            if walk(node["子项"]):
                return True
        return False
    require(walk(tree["维度"]), path)


def trial(tmp):
    baseline = files(STAGING)
    stats = audit(STAGING)
    data = cases()
    all_ids = set(data)
    low = {u for u, x in data.items() if x[1] == "低频"}
    first = {u for u, x in data.items() if x[0] == "首次使用"}
    adjusted = {u for u, x in data.items() if "调整后运行" in x[2]}
    suffix = " / 有效重复次数 / 刚达门槛 / 重复关系 / 同配置"
    repeat = "故事线 / 事件关系" + suffix
    expected = {u for u, x in data.items() if any(p.endswith(suffix) for p in x[3])}
    direct = {u for u, x in data.items() if repeat in x[3]}
    require(direct < expected, "未覆盖旧版路径")
    tree = load(ROOT / "因子树/因子树.json")
    summary = {}
    for name, paths, target in [
        ("低频", [FREQ+"低频"], low),
        ("首次使用", [STAGE+"首次使用"], first),
        ("调整后运行", [USE+"调整后运行"], adjusted),
        ("重复关系迁移", [repeat], expected),
        ("未命中叶子", ["故事线 / 初始状态 / 初始偏好 / 无"], set()),
        ("频率父节点", [FREQ.rstrip(" /")], all_ids),
        ("组合变更", [FREQ+"低频", STAGE+"首次使用"], low | first),
        ("删除低频", [FREQ+"低频"], all_ids),
        ("全局约束", [], all_ids),
    ]:
        edited = deepcopy(tree)
        for path in paths:
            change(edited, path, name=="删除低频")
        if not paths:
            edited["约束"].append("仅实验使用")
        report = tmp / (name+".json")
        try:
            audit(STAGING, now=revision(edited), report=report)
        except ValueError as exc:
            if not target or str(exc) != "查看受影响故事线清单":
                raise
        else:
            require(not target, name+" 未阻断")
        found = load(report)
        require(set(found)==target, f"{name} 名单差异 {set(found)^target}")
        summary[name] = dict(预期=len(target), 实际=len(found), 名单及原因=found)
    require(files(STAGING)==baseline, "审核修改了隔离包")
    active = tmp / "模拟工作台"
    backup = tmp / "备份"
    live_before = {}
    for batch in STAGING.glob("batch_*"):
        source = LIVE / batch.name
        require(source.is_dir(), "缺少原批次 "+batch.name)
        live_before[batch.name] = files(source)
        shutil.copytree(source, active / batch.name)
    old = files(active)
    require(old!=baseline, "模拟工作台已经是隔离版本")
    shutil.copytree(active, backup)
    require(files(backup)==old, "备份不一致")
    active.rename(tmp / "旧版")
    shutil.copytree(STAGING, active)
    require(files(active)==baseline and audit(active)==stats, "切换验收失败")
    active.rename(tmp / "候选版")
    backup.rename(active)
    require(files(active)==old, "恢复后内容不一致")
    require(all(files(LIVE / k)==v for k,v in live_before.items()), "工作台内容发生变化")
    return dict(基线=dict(stats), 变更实验=summary, 旧路径漏报=sorted(expected-direct),
                演练=dict(原版文件=len(old), 隔离版文件=len(baseline), 恢复一致=True))


if __name__ == "__main__":
    with TemporaryDirectory(dir=WORK) as folder:
        result = trial(Path(folder))
    dump(WORK / "因子变更实验.json", result)
    print({k:v["实际"] for k,v in result["变更实验"].items()}, result["演练"])
