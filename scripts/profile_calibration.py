"""Generate a local, aggregate-only calibration note from unmodified user profiles."""
from collections import Counter
import json
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[1]


def summarize(users):
    n = len(users)
    if not n or len({u["user_id"] for u in users}) != n:
        raise ValueError("画像为空或用户重复")
    behavior = [u["dim_b_app_behavior"] for u in users]
    space = [u["dim_c_spatio_temporal"] for u in users]
    weights = []
    for row in behavior:
        values = sorted(row["app_usage_profile"].values(), reverse=True)
        if not values or min(values) < 0 or abs(sum(values) - 1) > .001:
            raise ValueError("业务类别权重异常")
        weights.append([v / sum(values) for v in values if v > 0])

    def counts(seq):
        return "、".join(f"{k} 项 {v} 人" for k, v in sorted(Counter(seq).items()))

    def share(num):
        return f"{num}/{n}（{num/n:.1%}）"

    days = Counter(r["dependency"]["active_days"] for r in space)
    apps = [r["frequent_apps"] for r in behavior]
    sessions = [r["app_session_stats"]["sessions"] for r in behavior]
    lines = [
        "# 从用户画像校准故事线与场景任务",
        "",
        "数据来自 `data/raw/user_profiles.json`，按用户等权统计，未使用增强画像、生成故事线或评测答案。"
        "在仓库根目录运行 `python -m scripts.profile_calibration` 可重建本文。",
        "",
        f"共 {n} 名用户。活跃日分布为" + "、".join(f"{k} 天 {v} 人" for k,v in sorted(days.items()))
        + f"。每人记录 {min(sessions)} 至 {max(sessions)} 次会话。活跃日数不能代替观测窗口长度。",
        "",
        "## 业务类别保留多少才够",
        "",
        "将每人的业务类别权重按总和归一化后从高到低排列，统计前若干类累计权重。"
        "每格人数指该用户达到列中目标。目标仅用于敏感性分析。字段未注明按流量、时长还是其他口径加权。",
        "",
        "|保留类别上限|平均累计权重|至少覆盖八成|至少覆盖九成|至少覆盖九成五|",
        "|---|---|---|---|---|",
    ]
    for k in range(1, max(map(len, weights)) + 1):
        sums = [sum(w[:k]) for w in weights]
        cells = [share(sum(x >= t - 1e-12 for x in sums)) for t in (.8, .9, .95)]
        lines.append(f"|{k}|{mean(sums):.4%}|" + "|".join(cells) + "|")
    lines.extend([
        "", "## 类别数对筛选门槛的敏感性", "",
        f"- 全部正权重业务类别数分布为{counts(map(len, weights))}。",
    ])
    for t in (.05, .1, .15, .2):
        nums = [sum(v >= t - 1e-12 for v in w) for w in weights]
        lines.append(f"- 单类权重至少 {t:.0%} 时，保留三类以上（含三类）的有 {share(sum(v >= 3 for v in nums))}。")
    lines.extend([
        "", "## 其他可校准项与证据边界", "",
        f"- 常用应用列表长度分布为{counts(map(len, apps))}。有 {share(sum(sum(a.values()) < .999 for a in apps))} 的列表权重和低于 99.9%，不能作为完整应用数。",
        f"- 活跃小时字段条目数分布为{counts(len(r['active_hours']) for r in space)}。可校准背景事件的时间抽样，无法据此确定某次请求是否跨时段。",
        f"- 观测小区数分布为{counts(r['mobility']['n_cells'] for r in space)}。小区切换不能直接解释为搬家或出差。",
        f"- 工作日占优标签有 {share(sum(r['workday_vs_weekend']['pattern']=='workday_dominant' for r in space))}。缺乏周末对照，不宜校准周末、按周或按月复现概率。",
        "", "## 对因子树的建议", "",
        "保留“仅主线”和“存在支线”。在后者下用可重复实例表达支线，统计时区分一条、两条、三条及以上。"
        "允许同类不同应用成为支线，也允许多个业务共同服务一个目标。主线由评测目标指定，权重最高的类别只作为候选。",
        "",
        "当前只能验证业务集中度。要验证支线条数，需要带时间、应用、用途、请求或办理关联及状态变化的事件序列。"
        "先按用户和固定窗口关联同一办理过程，排除重复回执、纯背景活动，再按持续目标连线。"
        "抽取跨应用同目标、同应用不同目标、短暂干扰等边界案例双人复核。"
        "按用户划分探索集与留出集，比较不同窗口、归并规则下的线数分布和被截断用户比例。"
        "自然分布用来设抽样权重，低频有效负例另计覆盖。",
    ])
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    source = ROOT / "data/raw/user_profiles.json"
    report = summarize(json.loads(source.read_text(encoding="utf-8-sig"))["users"])
    (ROOT / "docs/用户画像与因子取值校准.md").write_text(report, encoding="utf8")
    print(report)
