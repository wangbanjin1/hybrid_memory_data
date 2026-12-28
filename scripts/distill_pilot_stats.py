"""Zero-LLM hard statistics baseline for the 4D evaluation space pilot benchmarks.

Reads local open-source memory, telecom-task, and multi-turn interaction benchmarks
in read-only mode and outputs objective statistical distributions without LLM calls.
"""

from __future__ import annotations

import csv
import json
import logging
import re
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("distill_pilot_stats")

REPOS_ROOT = Path(r"d:\coding\sharing\papers\repos")
WS_ROOT = Path(r"d:\coding\hybrid_memory_data")
OUT_DIR = WS_ROOT / "experiments" / "四维蒸馏试点" / "pilot_01"


def _percentiles(values: list[float]) -> dict[str, float]:
    if not values:
        return {}
    s = sorted(values)
    n = len(s)

    def _pick(q: float) -> float:
        idx = min(n - 1, max(0, int(round((n - 1) * q))))
        return round(float(s[idx]), 2)

    return {
        "count": n,
        "min": round(float(s[0]), 2),
        "p25": _pick(0.25),
        "p50": _pick(0.50),
        "p75": _pick(0.75),
        "p90": _pick(0.90),
        "max": round(float(s[-1]), 2),
        "mean": round(sum(s) / n, 2),
    }


def _parse_lme_date(raw: str) -> datetime | None:
    if not raw:
        return None
    m = re.search(r"(\d{4}/\d{2}/\d{2})", raw)
    if not m:
        return None
    try:
        return datetime.strptime(m.group(1), "%Y/%m/%d")
    except ValueError:
        return None


def _parse_locomo_date(raw: str) -> datetime | None:
    if not raw:
        return None
    m = re.search(r"(\d{1,2}\s+[A-Za-z]+,?\s+\d{4})", raw)
    if not m:
        return None
    cleaned = m.group(1).replace(",", "")
    for fmt in ("%d %B %Y", "%d %b %Y"):
        try:
            return datetime.strptime(cleaned, fmt)
        except ValueError:
            continue
    return None


def stats_longmemeval() -> dict[str, Any]:
    path = REPOS_ROOT / "graphiti/tests/evals/data/longmemeval_data/longmemeval_oracle.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    qtypes = Counter()
    abs_cnt = 0
    sess_counts: list[float] = []
    span_days: list[float] = []
    lookback_days: list[float] = []

    for item in data:
        qtypes[item.get("question_type", "unknown")] += 1
        if str(item.get("question_id", "")).endswith("_abs"):
            abs_cnt += 1
        h_dates = [_parse_lme_date(d) for d in item.get("haystack_dates", [])]
        h_dates = [d for d in h_dates if d is not None]
        sess_counts.append(len(item.get("haystack_sessions", [])))
        if len(h_dates) >= 2:
            span_days.append(float((max(h_dates) - min(h_dates)).days))
        q_dt = _parse_lme_date(item.get("question_date", ""))
        if q_dt and h_dates:
            lookback_days.append(float(max(0, (q_dt - min(h_dates)).days)))

    return {
        "source": "LongMemEval (oracle)",
        "dimension": "故事线",
        "total_items": len(data),
        "abstention_items": abs_cnt,
        "question_types": dict(qtypes.most_common()),
        "evidence_sessions": _percentiles(sess_counts),
        "time_span_days": _percentiles(span_days),
        "max_lookback_days": _percentiles(lookback_days),
    }


def stats_locomo() -> dict[str, Any]:
    path = REPOS_ROOT / "locomo/data/locomo10.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    cat_map = {
        1: "multi-hop",
        2: "temporal",
        3: "open-domain",
        4: "single-hop",
        5: "adversarial",
    }
    qa_cats = Counter()
    ev_buckets = Counter()
    sess_counts: list[float] = []
    turn_counts: list[float] = []
    span_days: list[float] = []

    for conv_obj in data:
        conv = conv_obj.get("conversation", {})
        dates = []
        s_cnt = 0
        t_cnt = 0
        for k, v in conv.items():
            if re.fullmatch(r"session_\d+", k) and isinstance(v, list):
                s_cnt += 1
                t_cnt += len(v)
            elif k.endswith("_date_time") and isinstance(v, str):
                dt = _parse_locomo_date(v)
                if dt:
                    dates.append(dt)
        sess_counts.append(float(s_cnt))
        turn_counts.append(float(t_cnt))
        if len(dates) >= 2:
            span_days.append(float((max(dates) - min(dates)).days))

        for qa in conv_obj.get("qa", []):
            cat_id = qa.get("category")
            qa_cats[cat_map.get(cat_id, str(cat_id))] += 1
            ev_len = len(qa.get("evidence", []))
            bucket = "0" if ev_len == 0 else ("1" if ev_len == 1 else ("2" if ev_len == 2 else "3+"))
            ev_buckets[bucket] += 1

    return {
        "source": "LoCoMo (locomo10)",
        "dimension": "故事线",
        "total_conversations": len(data),
        "total_qa": sum(qa_cats.values()),
        "sessions_per_user": _percentiles(sess_counts),
        "turns_per_user": _percentiles(turn_counts),
        "time_span_days": _percentiles(span_days),
        "qa_categories": dict(qa_cats.most_common()),
        "evidence_fact_count_buckets": dict(ev_buckets),
    }


def stats_locomo_plus() -> dict[str, Any]:
    path = REPOS_ROOT / "Locomo-Plus/data/locomo_plus.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    rels = Counter(item.get("relation_type", "unknown") for item in data)
    gaps = Counter(item.get("time_gap", "unknown") for item in data)
    return {
        "source": "LoCoMo-Plus",
        "dimension": "故事线",
        "total_items": len(data),
        "relation_types": dict(rels.most_common()),
        "top_time_gaps": dict(gaps.most_common(10)),
    }


def stats_personamem() -> dict[str, Any]:
    path = REPOS_ROOT / "PersonaMem/qa_annotation/annotation_output/full/annotated_instances.tsv"
    topics = Counter()
    unique_ids = set()
    rows = 0
    with path.open(encoding="utf-8") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            rows += 1
            iid = row.get("instance_id", "")
            unique_ids.add(iid)
            topic = iid.split("_")[0] if "_" in iid else "unknown"
            topics[topic] += 1
    return {
        "source": "PersonaMem (annotated_instances)",
        "dimension": "故事线",
        "total_annotations": rows,
        "unique_instances": len(unique_ids),
        "top_topics": dict(topics.most_common(12)),
    }


def stats_bemula() -> dict[str, Any]:
    path = REPOS_ROOT / "bemula-benchmark/data/full/dialogues.jsonl"
    difficulties = Counter()
    ftypes = Counter()
    styles = Counter()
    sess_counts: list[float] = []
    forget_counts: list[float] = []
    total = 0
    with path.open(encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            total += 1
            obj = json.loads(line)
            difficulties[str(obj.get("difficulty", "unknown"))] += 1
            sess_counts.append(float(len(obj.get("sessions", []))))
            freqs = obj.get("forget_requests", [])
            forget_counts.append(float(len(freqs)))
            for fr in freqs:
                ftypes[str(fr.get("forget_type", "unknown"))] += 1
                styles[str(fr.get("style", "unknown"))] += 1
    return {
        "source": "Bemula (full)",
        "dimension": "故事线",
        "total_dialogues": total,
        "sessions_per_dialogue": _percentiles(sess_counts),
        "forget_requests_per_dialogue": _percentiles(forget_counts),
        "difficulty_distribution": dict(difficulties.most_common()),
        "forget_types": dict(ftypes.most_common()),
        "forget_styles": dict(styles.most_common()),
    }


def stats_memory_agent_bench() -> dict[str, Any]:
    path = WS_ROOT / "data/cache/memory_agent_bench/mab_summary.json"
    if not path.exists():
        return {"source": "MemoryAgentBench", "status": "not_cached_yet"}
    data = json.loads(path.read_text(encoding="utf-8"))
    splits_out = {}
    total_ctx = 0
    total_q = 0
    for sp, rows in data.items():
        total_ctx += len(rows)
        q_cnt = sum(r.get("num_questions", 0) for r in rows)
        total_q += q_cnt
        sub_sources = Counter(str(r.get("metadata", {}).get("source", "unknown")) for r in rows)
        ctx_lens = [float(r.get("context_chars", 0)) for r in rows]
        splits_out[sp] = {
            "contexts": len(rows),
            "questions": q_cnt,
            "context_chars": _percentiles(ctx_lens),
            "sub_sources": dict(sub_sources.most_common()),
        }
    return {
        "source": "MemoryAgentBench (HF cached)",
        "dimension": "故事线",
        "total_contexts": total_ctx,
        "total_questions": total_q,
        "splits": splits_out,
    }


def stats_tau2_telecom() -> dict[str, Any]:
    path = REPOS_ROOT / "tau2-bench/data/tau2/domains/telecom/tasks.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    purposes = Counter()
    requestors = Counter()
    action_counts: list[float] = []
    for t in data:
        purpose = (t.get("description") or {}).get("purpose", "unknown")
        purposes[purpose] += 1
        actions = (t.get("evaluation_criteria") or {}).get("actions") or []
        action_counts.append(float(len(actions)))
        for act in actions:
            requestors[str(act.get("requestor", "unknown"))] += 1
    return {
        "source": "tau2-bench (telecom)",
        "dimension": "场景任务 / 交互过程",
        "total_tasks": len(data),
        "actions_per_task": _percentiles(action_counts),
        "action_requestor_split": dict(requestors.most_common()),
        "top_purposes": dict(purposes.most_common(10)),
    }


def stats_clarification_benchmarks() -> dict[str, Any]:
    mi_path = REPOS_ROOT / "Mistral-Interact/data/interactions/interaction_data_train.jsonl"
    mi_total = 0
    mi_vague = 0
    mi_missing: list[float] = []
    mi_actions: list[float] = []
    with mi_path.open(encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            obj = json.loads(line)
            mi_total += 1
            if obj.get("vague"):
                mi_vague += 1
            mi_missing.append(float(len(obj.get("missing_details") or [])))
            mi_actions.append(float(len(obj.get("actions") or [])))

    mq_path = REPOS_ROOT / "mediQ/data/all_dev_good.jsonl"
    mq_cnt = sum(1 for line in mq_path.open(encoding="utf-8") if line.strip())
    return {
        "source": "Mistral-Interact & mediQ",
        "dimension": "交互过程",
        "mistral_interact_total": mi_total,
        "mistral_interact_vague": mi_vague,
        "mistral_interact_missing_details": _percentiles(mi_missing),
        "mistral_interact_actions": _percentiles(mi_actions),
        "mediq_dev_items": mq_cnt,
    }


def render_markdown(results: dict[str, Any]) -> str:
    lines = [
        "# 四维评测空间新增开源基准硬统计基线（试点第一部分）",
        "",
        "本报告仅基于本地开源基准原始标注字段与时间戳进行零模型成本客观统计，保留各源独立分母，不跨源混算自然频率。",
        "",
        "## 一、故事线与长期记忆基准总览",
        "",
        "| 基准名称 | 样本规模 | 时间跨度（天，P50 / P90 / Max） | 会话或证据规模（P50 / P90） | 核心特色分布 |",
        "| :--- | :--- | :--- | :--- | :--- |",
    ]
    lme = results["longmemeval"]
    ls = lme["time_span_days"]
    le = lme["evidence_sessions"]
    lines.append(
        f"| **LongMemEval** | {lme['total_items']} 题（拒答 {lme['abstention_items']} 题） | "
        f"{ls.get('p50', '-')}/{ls.get('p90', '-')}/{ls.get('max', '-')} | "
        f"证据会话 {le.get('p50', '-')}/{le.get('p90', '-')} | "
        f"multi-session {lme['question_types'].get('multi-session', 0)}, temporal {lme['question_types'].get('temporal-reasoning', 0)}, update {lme['question_types'].get('knowledge-update', 0)} |"
    )

    loc = results["locomo"]
    cs = loc["time_span_days"]
    cu = loc["sessions_per_user"]
    ev = loc["evidence_fact_count_buckets"]
    lines.append(
        f"| **LoCoMo** | {loc['total_conversations']} 人 / {loc['total_qa']} 题 | "
        f"{cs.get('p50', '-')}/{cs.get('p90', '-')}/{cs.get('max', '-')} | "
        f"会话数 {cu.get('p50', '-')}/{cu.get('p90', '-')} | "
        f"单事实 {ev.get('1', 0)}、双事实 {ev.get('2', 0)}、3+事实 {ev.get('3+', 0)} |"
    )

    lp = results["locomo_plus"]
    rels = ", ".join(f"{k}:{v}" for k, v in lp["relation_types"].items())
    lines.append(
        f"| **LoCoMo-Plus** | {lp['total_items']} 题 | 相对间隔表述 | 单题配对 | {rels} |"
    )

    pm = results["personamem"]
    lines.append(
        f"| **PersonaMem** | {pm['unique_instances']} 独立题（{pm['total_annotations']} 标注） | 动态画像演化 | 多主题覆盖 | "
        f"覆盖 {len(pm['top_topics'])}+ 个生活/工作主题 |"
    )

    bm = results["bemula"]
    bs = bm["sessions_per_dialogue"]
    bf = bm["forget_requests_per_dialogue"]
    lines.append(
        f"| **Bemula** | {bm['total_dialogues']} 组长对话 | 多会话对照 | 会话 {bs.get('p50', '-')}/{bs.get('p90', '-')}；遗忘请求 {bf.get('p50', '-')}/{bf.get('p90', '-')} | "
        f"遗忘方式 {bm['forget_styles']} |"
    )

    mab = results["memory_agent_bench"]
    if "splits" in mab:
        sp_desc = ", ".join(f"{k}:{v['questions']}题" for k, v in mab["splits"].items())
        lines.append(
            f"| **MemoryAgentBench** | {mab['total_contexts']} 长上下文 / {mab['total_questions']} 题 | 增量分块注入 | 4 大核心子集 | {sp_desc} |"
        )

    lines.extend([
        "",
        "## 二、电信任务与多轮交互基准总览",
        "",
        "| 基准名称 | 样本规模 | 核心结构统计 |",
        "| :--- | :--- | :--- |",
    ])
    t2 = results["tau2_telecom"]
    ta = t2["actions_per_task"]
    lines.append(
        f"| **tau2-bench (telecom)** | {t2['total_tasks']} 条电信任务 | "
        f"单任务动作数 P50={ta.get('p50')}, P90={ta.get('p90')}, Max={ta.get('max')}；双端执行分布 {t2['action_requestor_split']} |"
    )
    cl = results["clarification"]
    lines.append(
        f"| **Mistral-Interact & mediQ** | {cl['mistral_interact_total']} 条交互任务（模糊需澄清 {cl['mistral_interact_vague']} 条）+ {cl['mediq_dev_items']} 条追问题 | "
        f"缺失要素数 P50={cl['mistral_interact_missing_details'].get('p50')}, P90={cl['mistral_interact_missing_details'].get('p90')}；澄清动作数 P50={cl['mistral_interact_actions'].get('p50')}, P90={cl['mistral_interact_actions'].get('p90')} |"
    )
    return "\n".join(lines) + "\n"


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    logger.info("Running zero-LLM hard statistics baseline across local pilot benchmarks...")
    results = {
        "longmemeval": stats_longmemeval(),
        "locomo": stats_locomo(),
        "locomo_plus": stats_locomo_plus(),
        "personamem": stats_personamem(),
        "bemula": stats_bemula(),
        "memory_agent_bench": stats_memory_agent_bench(),
        "tau2_telecom": stats_tau2_telecom(),
        "clarification": stats_clarification_benchmarks(),
    }
    json_path = OUT_DIR / "hard_stats.json"
    md_path = OUT_DIR / "hard_stats.md"
    json_path.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    md_path.write_text(render_markdown(results), encoding="utf-8")
    logger.info("Saved hard stats to %s and %s", json_path, md_path)


if __name__ == "__main__":
    main()
