"""Build the offline factor explorer from the two recorded reviews."""

import json
import re
from pathlib import Path

from scripts.build_assessment_view import EVIDENCE, ROOT, VIEW, build

RESULTS = ROOT / "experiments/因子取值校准/五类论证"


def read(path: Path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def indexed(rows):
    result = {row["路径"]: row for row in rows}
    if len(rows) != len(result):
        raise ValueError("论证结果含重复路径")
    return result


def ratio(n, total):
    return f"{n:,}/{total:,}（{n / total:.1%}）"


def evidence_text(row, extra, stats):
    path = row["路径"]
    parent, name = path.split(" / ")[-2:]
    rut = stats["RUT-Bench"]
    rounds = rut["按来源任务去重的轮数"]
    total = sum(rounds.values())
    tact = stats["TACT"]
    if parent == "时间参考基准":
        share = ratio(rut["工具前缀任务数"]["reschedule"], total)
        return {
            "当前时刻": "C3-Bench 第 202 条用“明天”指定日期，需要从说话当天往后推一天。",
            "历史事件": "内部审核用例中，上次会议 20 点开始，今天推迟半小时，得到 20 点 30 分。计算依据是上次会议的实际时间，外部基准暂无直接统计。",
            "已有任务": f"RUT-Bench 中 {share} 的去重任务涉及改期。只有像“把原定会议推迟半小时”这样需要读取原定时间的请求才属于此类，具体占比未单独统计。",
        }[name]
    if parent == "核心操作":
        if name == "无业务操作":
            share = ratio(tact["闲聊轮"], tact["总轮数"])
            return f"TACT 用户轮次中，{share}仅标注为闲聊，可用作不执行业务的对照。"
        key, case = {
            "新建": ("create", "第 3 条先查询再创建"),
            "修改": ("update", "第 3 条修改金额"),
            "撤销": ("cancel", "第 221 条明确要求撤销"),
            "查询": ("get", "第 3 条先查询再创建"),
        }[name]
        share = ratio(rut["工具前缀任务数"][key], total)
        return f"C3-Bench {case}。RUT-Bench 去重任务中，{share}的标准调用记录含{name}类工具。"
    if parent == "会话长度":
        key = {"单轮": "1", "双轮": "2", "三轮及以上": "3"}[name]
        return f"RUT-Bench 去重任务中，{ratio(rounds[key], total)} 为{key}轮。"
    if parent == "历史回溯距离":
        from src.assessment_plan.planner import base_cost

        gap = {"紧邻上轮": 0, "近距回溯": 1, "中距回溯": 3, "远距回溯": 7}[name]
        minimum = base_cost({"历史回溯距离": gap})[1]
        return f"按档位下限间隔 {gap} 场，规划器至少需 {minimum} 条历史事件（含目标事件）。"
    if parent == "背景事件分布":
        numbers = {"均匀": "1、1、1、1", "前密后疏": "2、1、1、0",
                   "前疏后密": "0、1、1、2", "忙闲交替": "0、2、0、2"}
        counts = stats["分布枚举"]
        return f"四个事件分到四个等长时间窗，{ratio(counts[name], sum(counts.values()))} 种排布符合，例如 {numbers[name]}。"
    if extra:
        if extra["层次"] == "待实测对照":
            return "待实测 · 拟对照：" + extra["依据"]
        return extra["方法"] + " · " + extra["依据"]
    text = row["外部依据"]
    if row["外部等级"] == "证据不足":
        return "；".join(row["补充核验"].values()) or text
    text = re.sub(r"\b(C3|RUT) ", r"\1-Bench ", text)
    text = text.replace("澄清基准", "ClarifyMT-Bench").replace("间接请求基准", "IndirectRequests")
    text = re.sub(r"(\d+)/300", lambda m: ratio(int(m[1]), 300), text)
    text = re.sub(r"时间推理题中 (\d+) 道", lambda m: "LongMemEval 时间推理题中 " +
                  ratio(int(m[1]), stats["LongMemEval"]["可答题型"]["temporal-reasoning"]), text)
    text = text.replace("30 道偏好题中 19 道", "LongMemEval 偏好题中 19/30（63.3%）")
    text = text.replace("30 道不可答题中 21 道", "LongMemEval 不可答题中 21/30（70.0%）")
    for phrase, count, denom in [
        ("563 段", 563, 680), ("563 条", 563, 680), ("460 条", 460, 680),
        ("505 条", 505, 680), ("175 条", 175, 680), ("67 轮", 67, 5326),
        ("64/5,326", 64, 5326), ("64 个跨域", 64, 5326),
        ("510 条", 510, 6120), ("12 个", 12, total), ("11 个来源", 11, total),
        ("234 条", 234, 1638), ("235 条", 235, 1638), ("232 条", 232, 1638),
        ("76 人", 76, 300), ("84 人", 84, 300), ("72 人", 72, 300), ("74 人", 74, 300),
    ]:
        if phrase in text:
            text = text.replace(phrase, phrase.replace(phrase.split()[0], ratio(count, denom)))
    if "C3-Bench" in text:
        text = text.replace("两条含保留", "2/256（0.8%）条含保留").replace("169 条含连续", "169/256（66.0%）条含连续")
        text = re.sub(r"(?<!第 )(?<![0-9/])(21|7|4|5|14|96|169|28|2|9) 条(?=含|命中|明确保留)",
                      lambda m: ratio(int(m[1]), 256)+" 条", text)
    if parent == "简称对应对象数" or name in ("仅情景记忆", "仅语义记忆"):
        text += "。" + "；".join(row["补充核验"].values())
    return text.replace("） ", "）").rstrip("。") + "。"


def collect():
    descriptions = read(VIEW / "取值证据说明.json")
    used = {}
    first = indexed(read(RESULTS / "结果.json")["终端"])
    followup = read(RESULTS / "补充结果.json")
    second = indexed(followup["逐项"])
    nodes = []
    seen = set()
    stats = read(RESULTS.parent / "外部实证/完整树/外部统计.json")
    stats["分布枚举"] = followup["枚举"]["背景事件分布"]

    def visit(node, parent):
        path = node["路径"]
        if path in seen:
            raise ValueError(f"因子树路径重复：{path}")
        seen.add(path)
        index = len(nodes)
        item = {k: node[k] for k in ("名称", "路径", "条件", "类型", "依据")}
        item["parent"] = parent
        nodes.append(item)
        if node["子项"]:
            for child in node["子项"]:
                visit(child, index)
            return
        row = first.pop(path)
        extra = second.pop(path, None)
        if (row["结论"] == "待验证") != bool(extra):
            raise ValueError(f"两轮评审范围不一致：{path}")
        item["first"] = {k: v for k, v in row.items() if k != "路径"}
        if extra:
            item["second"] = {k: v for k, v in extra.items() if k != "路径"}
        text = descriptions.pop(path) if path in descriptions else evidence_text(row, extra, stats)
        key = re.sub(r"\s+", "", text).rstrip("。")
        if not key:
            raise ValueError(f"取值缺少证据说明：{path}")
        if key in used:
            raise ValueError(f"取值共用证据说明：{used[key]} 与 {path}")
        used[key] = path
        item["evidence"] = text
        if parent >= 0 and nodes[parent]["名称"] == "历史回溯距离":
            item["label"] = f"{node['名称']}（{node['依据']}）"

    for dim in read(ROOT / "因子树/因子树.json")["维度"]:
        visit(dim, -1)
    if descriptions:
        raise ValueError(f"取值证据说明路径已失效：{list(descriptions)}")
    if first or second:
        raise ValueError("存在无法匹配当前因子树的论证路径")
    return {"nodes": nodes}


def build_evidence():
    template = (VIEW / "因子取值论证.html.tpl").read_text(encoding="utf-8")
    payload = json.dumps(collect(), ensure_ascii=False, separators=(",", ":"))
    html = template.replace("__EVIDENCE__", payload.replace("<", r"\u003c"))
    EVIDENCE.parent.mkdir(parents=True, exist_ok=True)
    EVIDENCE.write_text(html, encoding="utf-8", newline="\n")
    return EVIDENCE


if __name__ == "__main__":
    print(build_evidence())
    print(build())
