"""第一阶段只读盘点。项目根目录运行 python -m scripts.phase_audit。"""

import json
import re
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

from scripts.full_tree_review import INDEX, SEP
from src.assessment_plan.evidence_paths import canonical

OUT = Path("动态评测样本重构")
if __name__ == "__main__":
    OUT = OUT / "联合审核"
OUT.mkdir(exist_ok=True, parents=True)


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def save(name, data):
    (OUT / name).write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf8")


def baseline():
    import pytest

    from scripts import assessment_gate as gate

    root = gate.ROOT / "tests"
    cat = gate.load_catalog(gate.REGISTRY_DIR, layers=None)
    run = gate.Results()
    run.errors.extend(gate.check_registry_consistency(gate.REGISTRY_DIR, root, layers=None))
    files = set(gate.registered_test_files(cat)) | set(
        gate.discover_layer_test_files(root, layers=None)
    )
    code = pytest.main(["-q", "--tb=short", *sorted(files)], plugins=[run])
    save(
        "门禁基线.json",
        dict(
            完成时间=datetime.now().astimezone().isoformat(),
            退出码=int(code),
            用例=gate.evaluate(cat, run),
            异常=run.errors,
        ),
    )
    return int(code) or int(bool(run.errors))


def scope(path, v):
    dim, elem, branch, *_ = path.split(SEP) + ["", ""]
    level = {
        "时间轴": "故事线",
        "初始状态": "故事线",
        "历史事件与证据": "事件",
        "事件关系": "跨事件",
        "状态演进": "子线",
        "交互轮数": "会话",
        "单轮交互行为": "轮次",
    }.get(elem, "轮次" if dim == "意图表达" else "任务")
    if not elem:
        level = "维度入口"
    elif branch in ("主线与支线关系", "场景排布方式", "历史场景范围"):
        level = "跨子线"
    elif branch in ("回执到达顺序", "干扰结构"):
        level = "跨事件"
    elif branch in ("业务数量", "多意图归属清晰度"):
        level = "会话" if branch == "业务数量" else "轮次"
    elif "历史输入形态" in path:
        level = "会话"
    timing = {
        "故事线": "排布前固定，全线共享",
        "子线": "逐线初始化，随事件更新",
        "跨子线": "各线确定后关联",
        "事件": "逐事件独立，按时刻可见",
        "跨事件": "绑定事件后核对",
        "会话": "会话内共享，逐会话重选",
        "任务": "逐任务取值，显式指定共享项",
        "轮次": "逐轮重选，不回写画像",
        "维度入口": "组织子树",
    }[level]
    hint = {
        "时间": "上网规律",
        "业务与应用": "业务偏好",
        "任务/工具参数": "关键质量指标",
        "网络限制": "网络环境",
        "发生时段": "上网规律",
        "周期粒度": "上网规律",
        "初始偏好": "业务偏好",
        "跨事件业务关系": "业务偏好",
    }.get(branch if dim == "故事线" else elem, "")
    if "场所识别线索" in path and not path.endswith(" / 无"):
        hint = "时空移动轨迹"
    if "场景上下文" in path:
        hint = "时空移动轨迹" if any(s in path for s in ("移动", "地点", "位置", "场所")) else ""
    if dim == "场景任务" and any(s in path for s in ("卡顿", "容忍")):
        hint = "用户容忍度（仅代理）"
    rule = "分支内候选" if not v["子项"] else "按子树组合或选择"
    if branch in (
        "历史场景范围",
        "历史与当前业务关系",
        "时间跨度",
        "业务数量",
        "时间段数量",
        "跨事件业务关系",
        "简称对应对象数",
        "跨源事件关联",
    ):
        rule = "可先定目标，实例绑定后反算"
    if branch == "业务数量" and len(path.split(SEP)) > 4:
        rule = "按任务集合核对场景跨度与协作关系"
    if branch in ("事件执行状态", "回执到达顺序"):
        rule = "只读预置证据，禁止推演"
    if "输入形态" in path:
        rule = "仅含用户输入时选择，缺结构化分支"
    if elem == "业务与应用" and branch and branch != "意图生成体验保障":
        rule = "仅场景占位，待补参数规范"
    problems = []
    if v["类型"] == "组合" and (v.get("下限"), v.get("上限")) != (len(v["子项"]),) * 2:
        problems.append(f"上下限 {v.get('下限')} / {v.get('上限')}，实际子项 {len(v['子项'])}")
    if not v["子项"] and v.get("上限") is None:
        problems.append("终端缺边界，按无子项识别")
    return [
        dim,
        elem or "入口",
        path,
        v["类型"],
        level,
        timing,
        hint + " · 软参考" if hint else "无直接关联",
        rule,
        str(v.get("条件") or "继承父分支"),
        "；".join(problems) or "—",
    ]


def profiles():
    rows = [
        [
            "原表序号",
            "业务类别数",
            "活跃天数",
            "周末占比",
            "小区数",
            "中位时延",
            "下行丢包率",
            "常见分辨率",
            "卡顿暴露比例",
            "核验提示",
        ]
    ]
    for i, u in enumerate(read("data/raw/user_profiles.json")["users"], 1):
        b, c, d = [
            u[k] for k in ("dim_b_app_behavior", "dim_c_spatio_temporal", "dim_d_network_exp")
        ]
        loss = d["loss_profile"].get("loss_dl_ratio")
        rows.append(
            [
                i,
                len(b["app_usage_profile"]),
                c["dependency"]["active_days"],
                c["workday_vs_weekend"]["weekend_share"],
                c["mobility"]["n_cells"],
                d["latency_profile"].get("median_ms"),
                loss,
                d["resolution_mode"].get("mode_value"),
                d["stall_proxy"].get("stall_ratio"),
                "丢包比例越界，隔离"
                if loss is not None and not 0 <= loss <= 1
                else "不推断主观容忍度",
            ]
        )
    return rows


def inventory():
    tasks = read("configs/assessment_plan/tasks.json")
    tags, history, matched, paths = (Counter() for _ in range(4))
    summary = [
        [
            "批次",
            "样本包",
            "占位包",
            "请求",
            "任务种类",
            "自然语言",
            "半结构化",
            "历史会话",
            "预置单据",
            "输入不一致",
            "证据引用缺失",
        ]
    ]
    detail = [
        [
            "批次",
            "包序号",
            "包性质",
            "请求数量",
            "历史检查数",
            "任务匹配数",
            "当前树路径数",
            "旧路径数",
        ]
    ]
    for f in sorted(Path("runs/archived").glob("batch_0[4-7]*/eval_ground_truth/Eval.jsonl")):
        root = f.parents[1]

        def load(folder):
            with (root / folder / "Eval.jsonl").open(encoding="utf-8-sig") as stream:
                return [json.loads(line) for line in stream if line.strip()]

        public = load("agent_inputs")
        gold = load("eval_ground_truth")
        index = {p["persona_id"]: p for p in public}
        assert len(index) == len(public) == len(gold) == len({g["persona_id"] for g in gold})
        batch, modes, carriers = Counter(), Counter(), Counter()
        mismatch = missing = 0
        for i, g in enumerate(gold, 1):
            q = index[g["persona_id"]]["stage_b_queries"]
            cases = g["stage_b_eval_cases"]
            fields = ("case_id", "input_modality", "user_turn1", "query_timestamp")
            mismatch += int(
                [[a.get(k) for k in fields] for a in q]
                != [[a.get(k) for k in fields] for a in cases]
            )
            events = g["stage_a_events"]
            ids = {e["node_id"] for e in events}
            carriers.update(e["carrier"] for e in events)
            for a in cases:
                batch[a["task_id"]] += 1
                modes[a["input_modality"]] += 1
                missing += int(
                    bool(
                        (set(a["gold_evidence_node_ids"]) | set(a["forbidden_evidence_node_ids"]))
                        - ids
                    )
                )
            history.update(g["history_check_tasks"])
            matched.update(g["matched_tasks"])
            ps = set(canonical(g["factor_paths"]))
            paths.update(ps)
            detail.append(
                [
                    root.name[6:8],
                    i,
                    "占位" if g["is_placeholder"] else "常规",
                    len(q),
                    len(g["history_check_tasks"]),
                    len(g["matched_tasks"]),
                    len(ps & INDEX.keys()),
                    len(ps - INDEX.keys()),
                ]
            )
        tags.update(batch)
        summary.append(
            [
                root.name[6:8],
                len(gold),
                sum(g["is_placeholder"] for g in gold),
                batch.total(),
                len(batch),
                *(
                    [
                        sum(
                            v
                            for k, v in modes.items()
                            if "struct" not in str(k) and "结构" not in str(k)
                        ),
                        sum(v for k, v in modes.items() if "struct" in str(k) or "结构" in str(k)),
                    ]
                ),
                carriers["dialogue"],
                carriers["ticket"],
                mismatch,
                missing,
            ]
        )
    mapping = [
        [
            "任务名称",
            "主要能力",
            "判据",
            "请求数",
            "历史检查包",
            "匹配包",
            "原路径数",
            "失配数",
            "需复核的原路径",
        ]
    ]
    for key, t in tasks.items():
        ability = "记忆生命周期"
        if key.startswith(("I1", "I2")):
            ability = "分级意图理解"
        if key.startswith("I3") or "CLARIFY" in key:
            ability = "多轮交互"
        if key == "I3_NEG_OOD_REFUSAL":
            ability = "分级意图路由"
        old = t["检查路径"]
        stale = [p for p in old if p not in INDEX]
        mapping.append(
            [
                re.sub(r"（[A-Z][^）]*）", "", t["title"]),
                ability,
                t["check"],
                tags[key],
                history[key],
                matched[key],
                len(old),
                len(stale),
                "\n".join(stale) or "—",
            ]
        )
    assert not (tags.keys() | history.keys() | matched.keys()) - tasks.keys()
    return {"批次复核": summary, "逐包复核": detail, "任务能力": mapping}, paths


def build():
    tables, paths = inventory()
    nodes = [
        [
            "维度",
            "构成要素",
            "完整路径",
            "类型",
            "作用域",
            "取值时机与共享",
            "画像关联",
            "取值建议",
            "本地条件",
            "结构提示",
            "旧包显式路径命中数",
        ]
    ]
    nodes.extend(scope(p, v) + [paths[p]] for p, v in INDEX.items())
    rules = [
        ["原编号", "前项", "触发取值", "操作", "作用范围", "原始说明", "路径与触发核对", "迁移意见"]
    ]
    for r in read("因子树/因子树.json")["约束"]:
        a, b = r["前项"], r["作用于"]
        ok = a in INDEX and b in INDEX and all(a + SEP + x in INDEX for x in r["命中任一"])
        desc = r["说明"]
        advice = "限定同一作用域，跨实例显式绑定"
        if any(x in desc for x in ("单据", "执行", "回执")):
            advice = "仅核对已知事实，不依据模板推演执行"
        if r["编号"] in (49, 50):
            advice = "保留场景占位，禁止从占位任务构造记忆"
        if "输入形态" in a + b:
            advice = "补结构化后复核适用性"
        if "历史" in desc and "空白" in r["命中任一"]:
            advice = "无证据仍可测试指代拒猜"
        rules.append(
            [
                r["编号"],
                a,
                "、".join(r["命中任一"]),
                r["操作"],
                b,
                desc,
                "一致" if ok else "异常",
                advice,
            ]
        )
    users = profiles()
    tables["接口对照"] = [
        ["形态", "当前请求", "试点入参", "检查规则", "未解决问题"],
        [
            "非结构化",
            sum(r[5] for r in tables["批次复核"][1:]),
            "保留原文及错字",
            "只依据已表达的内容抽取，保留时间基准",
            "开放表达解析尚未接入",
        ],
        [
            "半结构化",
            sum(r[6] for r in tables["批次复核"][1:]),
            "应用、引用、类型、共享标记、时间、背景、目标",
            "文本与字段共同理解，冲突先澄清",
            "旧八字段表单与试点七字段不可直接互换",
        ],
        [
            "结构化",
            0,
            "规范应用、相对日、时间窗、路线与体验条件",
            "校验时间顺序与字段类型，禁止夹带答案",
            "正式设备协议待定，现树历史两处和当前一处均缺分支",
        ],
    ]
    gates = [["阶段", "检查项", "条件", "通过标准", "结果", "原因摘要", "复跑定位"]]
    for g in read(OUT / "门禁基线.json")["用例"]:
        gates.append(
            [
                g["阶段"],
                g["检查项"],
                g["条件"],
                g["通过标准"],
                ("未收集" if "未收集到" in g["原因"] else g["结果"]),
                g["原因"][:230],
                g["定位"],
            ]
        )
    tables["旧门禁"] = gates
    tables["画像依据"] = [
        ["画像维度", "原始字段（相对路径）", "可用记录", "用于核验", "限制"],
        [
            "业务偏好",
            "dim_b_app_behavior.app_usage_profile",
            sum(r[1] > 0 for r in users[1:]),
            "应用分布与多业务可能性",
            "不能反推主支线条数",
        ],
        [
            "上网规律",
            "dim_c_spatio_temporal.dependency.active_days",
            len(users) - 1,
            "活跃日与周末占比",
            "观察窗短，不推断长期周期",
        ],
        [
            "时空移动轨迹",
            "dim_c_spatio_temporal.mobility.n_cells",
            sum(r[4] is not None for r in users[1:]),
            "移动场景可行性",
            "小区数量不能证明具体线路",
        ],
        [
            "网络环境",
            "dim_d_network_exp.loss_profile.loss_dl_ratio",
            sum(r[6] is not None and 0 <= r[6] <= 1 for r in users[1:]),
            "网络限制的背景",
            "异常值隔离，不强制降档",
        ],
        [
            "关键质量指标",
            "dim_d_network_exp.resolution_mode.mode_value",
            sum(r[7] is not None for r in users[1:]),
            "候选分辨率",
            "历史众数不是用户约定",
        ],
        [
            "用户容忍度",
            "dim_d_network_exp.stall_proxy.stall_ratio",
            sum(r[8] is not None for r in users[1:]),
            "卡顿暴露代理",
            "不当作主观容忍度",
        ],
    ]
    save(
        "审核底表.json",
        {
            "批次复核": tables.pop("批次复核"),
            "因子作用域": nodes,
            "约束核对": rules,
            **tables,
            "画像观测": users,
        },
    )


if __name__ == "__main__":
    if "--gate" in sys.argv:
        sys.exit(baseline())
    build()
