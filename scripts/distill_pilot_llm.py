"""Small-batch L1/L2-anchored real LLM distillation pilot across 6 benchmarks.

Dynamically loads official (维度 > 一级因子 > 二级因子 > 三级取值) from 因子树.json,
strictly validates every output against official L2 paths, allows new proposals ONLY
at Level-3, and saves reproducible results to experiments/四维蒸馏试点/pilot_02_l1l2_anchored/.
"""

from __future__ import annotations

import csv
import json
import logging
import os
import random
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

from openai import OpenAI

from scripts.prompts.distill_pilot_prompts import (
    OPEN_SET_SYSTEM_PROMPT,
    build_anchored_closed_prompt,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("distill_pilot_llm")

REPOS_ROOT = Path(r"d:\coding\sharing\papers\repos")
WS_ROOT = Path(r"d:\coding\hybrid_memory_data")
TREE_PATH = WS_ROOT / "因子树" / "因子树.json"
OUT_DIR = WS_ROOT / "experiments" / "四维蒸馏试点" / "pilot_02_l1l2_anchored"
DASHSCOPE_BASE_URL = "https://dashscope.aliyuncs.com/compatible-mode/v1"
DEFAULT_MODEL = "qwen-plus"
TARGET_DIMS = ("故事线", "场景任务", "交互过程")


def _load_api_key() -> str:
    key = os.environ.get("DASHSCOPE_API_KEY", "").strip()
    if key:
        return key
    env_file = WS_ROOT / ".env"
    if env_file.exists():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            if line.strip().startswith("DASHSCOPE_API_KEY="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    raise RuntimeError("DASHSCOPE_API_KEY not found in environment or .env")


def load_official_catalog() -> tuple[dict[str, set[str]], str]:
    """Load official L2 -> set(L3) map and prompt catalog text from 因子树.json."""
    tree = json.loads(TREE_PATH.read_text(encoding="utf-8"))
    l2_map: dict[str, set[str]] = {}
    lines: list[str] = []
    for dim in tree.get("维度", []):
        dname = dim.get("名称", "")
        if dname not in TARGET_DIMS:
            continue
        lines.append(f"### {dname}")
        for l1 in dim.get("子项") or []:
            n1 = l1.get("名称", "")
            for l2 in l1.get("子项") or []:
                n2 = l2.get("名称", "")
                l2_path = f"{dname} > {n1} > {n2}"
                l3_vals = [x.get("名称", "") for x in (l2.get("子项") or []) if x.get("名称")]
                l2_map[l2_path] = set(l3_vals)
                lines.append(f"- {l2_path}: [{', '.join(l3_vals)}]")
    return l2_map, "\n".join(lines)


def _call_json(client: OpenAI, system_prompt: str, user_prompt: str) -> dict[str, Any]:
    last_err: Exception | None = None
    for _ in range(2):
        try:
            resp = client.chat.completions.create(
                model=DEFAULT_MODEL,
                temperature=0.1,
                response_format={"type": "json_object"},
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            )
            raw = (resp.choices[0].message.content or "{}").strip()
            return json.loads(raw)
        except Exception as exc:
            last_err = exc
    raise RuntimeError(f"JSON LLM call failed after retries: {last_err}")


def _sample_longmemeval(n: int = 8) -> list[dict[str, Any]]:
    path = REPOS_ROOT / "graphiti/tests/evals/data/longmemeval_data/longmemeval_oracle.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    by_type: dict[str, list[dict[str, Any]]] = {}
    for item in data:
        key = "abstention" if str(item.get("question_id", "")).endswith("_abs") else item.get("question_type", "other")
        by_type.setdefault(key, []).append(item)

    rng = random.Random(20261228)
    picked: list[dict[str, Any]] = []
    keys = sorted(by_type.keys())
    idx = 0
    while len(picked) < n and idx < 100:
        k = keys[idx % len(keys)]
        pool = by_type[k]
        if pool:
            cand = pool.pop(rng.randrange(len(pool)))
            sess_snips = []
            for s_idx, (dt, sess) in enumerate(zip(cand.get("haystack_dates", []), cand.get("haystack_sessions", []))):
                turns = [f"{t.get('role','')}: {str(t.get('content',''))[:140]}" for t in sess[:4]]
                sess_snips.append(f"[Session {s_idx+1} | {dt}] " + " / ".join(turns))
            summary = (
                f"来源: LongMemEval | 题型: {k} | 提问日期: {cand.get('question_date')}\n"
                f"证据会话数: {len(cand.get('haystack_sessions', []))}\n"
                f"问题: {cand.get('question')}\n"
                f"标准答案: {cand.get('answer')}\n"
                f"历史会话摘录:\n" + "\n".join(sess_snips[:4])
            )
            picked.append({
                "sample_id": f"LongMemEval_{cand.get('question_id')}",
                "source": "LongMemEval",
                "subtype": k,
                "text": summary[:2200],
            })
        idx += 1
    return picked


def _sample_locomo(n: int = 6) -> list[dict[str, Any]]:
    path = REPOS_ROOT / "locomo/data/locomo10.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    cat_map = {1: "multi-hop", 2: "temporal", 3: "open-domain", 4: "single-hop", 5: "adversarial"}
    by_cat: dict[str, list[tuple[dict[str, Any], dict[str, Any]]]] = {}
    for conv_obj in data:
        for qa in conv_obj.get("qa", []):
            by_cat.setdefault(cat_map.get(qa.get("category"), "other"), []).append((conv_obj, qa))

    rng = random.Random(20261228)
    picked: list[dict[str, Any]] = []
    cats = ["multi-hop", "temporal", "single-hop", "adversarial", "open-domain"]
    for i in range(50):
        if len(picked) >= n:
            break
        c = cats[i % len(cats)]
        pool = by_cat.get(c, [])
        if pool:
            conv_obj, qa = pool.pop(rng.randrange(len(pool)))
            conv = conv_obj.get("conversation", {})
            sess_keys = [k for k in conv.keys() if re.fullmatch(r"session_\d+", k)]
            obs = conv_obj.get("session_summary", {})
            obs_text = "\n".join(f"{k}: {str(v)[:160]}" for k, v in list(obs.items())[:4])
            summary = (
                f"来源: LoCoMo | 类别: {c} | 对话总会话数: {len(sess_keys)}\n"
                f"问题: {qa.get('question')}\n"
                f"标准答案: {qa.get('answer')}\n"
                f"证据引用: {qa.get('evidence')}\n"
                f"会话摘要摘录:\n{obs_text}"
            )
            picked.append({
                "sample_id": f"LoCoMo_{conv_obj.get('sample_id')}_{i}",
                "source": "LoCoMo",
                "subtype": c,
                "text": summary[:2200],
            })
    return picked


def _sample_locomo_plus(n: int = 4) -> list[dict[str, Any]]:
    path = REPOS_ROOT / "Locomo-Plus/data/locomo_plus.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    by_rel: dict[str, list[dict[str, Any]]] = {}
    for item in data:
        by_rel.setdefault(str(item.get("relation_type", "other")), []).append(item)

    rng = random.Random(20261228)
    picked: list[dict[str, Any]] = []
    rels = sorted(by_rel.keys())
    for i in range(n):
        r = rels[i % len(rels)]
        cand = rng.choice(by_rel[r])
        summary = (
            f"来源: LoCoMo-Plus | 认知关系类型: {r} | 时间间隔: {cand.get('time_gap')}\n"
            f"历史线索对话:\n{str(cand.get('cue_dialogue', ''))[:700]}\n"
            f"后续触发问题:\n{str(cand.get('trigger_query', ''))[:500]}"
        )
        picked.append({
            "sample_id": f"LoCoMoPlus_{r}_{i}",
            "source": "LoCoMo-Plus",
            "subtype": r,
            "text": summary[:2000],
        })
    return picked


def _sample_personamem(n: int = 4) -> list[dict[str, Any]]:
    path = REPOS_ROOT / "PersonaMem/qa_annotation/annotation_output/full/annotated_instances.tsv"
    seen = set()
    rows = []
    with path.open(encoding="utf-8") as f:
        for row in csv.DictReader(f, delimiter="\t"):
            iid = row.get("instance_id", "")
            if iid and iid not in seen:
                seen.add(iid)
                rows.append(row)
    rng = random.Random(20261228)
    picked = []
    for row in rng.sample(rows, min(n, len(rows))):
        clean_txt = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", row.get("displayed_text", ""))).strip()
        topic = row.get("instance_id", "").split("_")[0]
        picked.append({
            "sample_id": f"PersonaMem_{row.get('instance_id')}",
            "source": "PersonaMem",
            "subtype": topic,
            "text": f"来源: PersonaMem | 主题: {topic}\n内容摘录:\n{clean_txt[:1800]}",
        })
    return picked


def _sample_bemula(n: int = 4) -> list[dict[str, Any]]:
    path = REPOS_ROOT / "bemula-benchmark/data/full/dialogues.jsonl"
    items = [json.loads(line) for line in path.open(encoding="utf-8") if line.strip()]
    rng = random.Random(20261228)
    picked = []
    for obj in rng.sample(items, min(n, len(items))):
        f_reqs = obj.get("forget_requests", [])
        f_summary = "; ".join(
            f"type={r.get('forget_type')}, style={r.get('style')}, text={str(r.get('text', r.get('query', '')))[:120]}"
            for r in f_reqs[:3]
        )
        sess_preview = []
        for s_i, s in enumerate(obj.get("sessions", [])[:3]):
            turns = s.get("turns", s) if isinstance(s, dict) else s
            if isinstance(turns, list):
                sess_preview.append(f"[Session {s_i+1}] " + " / ".join(str(t)[:120] for t in turns[:2]))
        summary = (
            f"来源: Bemula | 难度: {obj.get('difficulty')} | 会话数: {len(obj.get('sessions', []))} | "
            f"遗忘请求数: {len(f_reqs)} | 对照会话数: {len(obj.get('control_sessions', []))}\n"
            f"遗忘请求详情: {f_summary}\n"
            f"会话摘录:\n" + "\n".join(sess_preview)
        )
        picked.append({
            "sample_id": f"Bemula_{obj.get('instance_id')}",
            "source": "Bemula",
            "subtype": str(obj.get("difficulty", "unknown")),
            "text": summary[:2000],
        })
    return picked


def _sample_tau2_telecom(n: int = 4) -> list[dict[str, Any]]:
    path = REPOS_ROOT / "tau2-bench/data/tau2/domains/telecom/tasks.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    by_purpose: dict[str, list[dict[str, Any]]] = {}
    for t in data:
        by_purpose.setdefault(str((t.get("description") or {}).get("purpose", "other")), []).append(t)
    rng = random.Random(20261228)
    purposes = sorted(by_purpose.keys())
    picked = []
    for i in range(n):
        p = purposes[i % len(purposes)]
        cand = rng.choice(by_purpose[p])
        actions = (cand.get("evaluation_criteria") or {}).get("actions") or []
        act_str = "; ".join(f"{a.get('requestor')}:{a.get('name')}" for a in actions[:8])
        summary = (
            f"来源: tau2-bench (telecom) | 任务目标: {p}\n"
            f"用户场景: {str(cand.get('user_scenario'))[:700]}\n"
            f"工单摘要: {str(cand.get('ticket'))[:400]}\n"
            f"期望双端动作({len(actions)}个): {act_str}"
        )
        picked.append({
            "sample_id": f"tau2_telecom_{cand.get('id')}",
            "source": "tau2-bench(telecom)",
            "subtype": p[:40],
            "text": summary[:2000],
        })
    return picked


def _distill_one(
    client: OpenAI,
    sample: dict[str, Any],
    closed_prompt: str,
    l2_map: dict[str, set[str]],
) -> dict[str, Any]:
    open_parsed = _call_json(client, OPEN_SET_SYSTEM_PROMPT, sample["text"])
    closed_input = (
        f"{sample['text']}\n\n"
        f"【本样本开集提取结果】\n{json.dumps(open_parsed, ensure_ascii=False)}"
    )
    closed_parsed = _call_json(client, closed_prompt, closed_input)

    valid_hits = []
    rejected_hits = 0
    for hit in closed_parsed.get("level3_hits", []):
        l2 = str(hit.get("l2_path", "")).strip()
        l3 = str(hit.get("l3_value", "")).strip()
        if l2 in l2_map and l3 in l2_map[l2]:
            valid_hits.append(hit)
        else:
            rejected_hits += 1

    valid_supps = []
    rejected_supps = 0
    for supp in closed_parsed.get("level3_supplements", []):
        l2 = str(supp.get("l2_path", "")).strip()
        l3_new = str(supp.get("proposed_l3", "")).strip()
        if l2 in l2_map and l3_new and l3_new not in l2_map[l2]:
            valid_supps.append(supp)
        else:
            rejected_supps += 1

    return {
        "sample_id": sample["sample_id"],
        "source": sample["source"],
        "subtype": sample["subtype"],
        "open_features": open_parsed.get("open_features", []),
        "level3_hits": valid_hits,
        "level3_supplements": valid_supps,
        "rejected_non_official": {"hits": rejected_hits, "supplements": rejected_supps},
    }


def _aggregate_and_render(records: list[dict[str, Any]], l2_map: dict[str, set[str]]) -> tuple[dict[str, Any], str]:
    by_source = Counter(r["source"] for r in records)
    l2_direct = Counter()
    l2_indirect = Counter()
    l3_hits = Counter()
    supp_by_l2: dict[str, list[dict[str, str]]] = {}
    rejected_total = Counter()

    for r in records:
        rejected_total["hits"] += r["rejected_non_official"]["hits"]
        rejected_total["supplements"] += r["rejected_non_official"]["supplements"]
        seen_l2: set[str] = set()
        for h in r["level3_hits"]:
            l2 = h["l2_path"]
            l3 = h["l3_value"]
            lvl = h.get("match_level", "间接线索")
            l3_hits[(l2, l3)] += 1
            if l2 not in seen_l2:
                seen_l2.add(l2)
                if lvl == "直接观测":
                    l2_direct[l2] += 1
                else:
                    l2_indirect[l2] += 1
        for s in r["level3_supplements"]:
            supp_by_l2.setdefault(s["l2_path"], []).append({
                "proposed_l3": s["proposed_l3"],
                "source": r["source"],
                "reason": str(s.get("reason", ""))[:80],
            })

    covered_l2 = set(l2_direct.keys()) | set(l2_indirect.keys())
    summary = {
        "total_samples": len(records),
        "by_source": dict(by_source),
        "official_l2_total": len(l2_map),
        "covered_l2_count": len(covered_l2),
        "rejected_non_official": dict(rejected_total),
        "l2_direct_top": l2_direct.most_common(25),
        "l3_hits_top": [(f"{k[0]} > {k[1]}", v) for k, v in l3_hits.most_common(30)],
        "level3_supplements_by_l2": {
            l2: items for l2, items in sorted(supp_by_l2.items(), key=lambda x: -len(x[1]))
        },
    }

    lines = [
        "# 四维评测空间一级/二级强锚定蒸馏试点报告（30 样本）",
        "",
        f"本轮严格锚定 [因子树.json](../../../因子树/因子树.json) 中现有 **66 个二级因子**（故事线 31、场景任务 17、交互过程 18），"
        f"程序校验过滤非法路径，仅允许在**现有二级因子下补充三级取值**。",
        f"共成功蒸馏 **{len(records)} / 30** 条样本（模型：`{DEFAULT_MODEL}`，强 JSON 约束），"
        f"覆盖官方二级因子 **{len(covered_l2)} / {len(l2_map)}** 个（程序拦截越界路径：命中 {rejected_total['hits']} 条、补充 {rejected_total['supplements']} 条）。",
        "",
        "## 一、严格落在官方二级因子的直接观测分布（Top 18）",
        "",
        "| 官方一级 > 二级因子路径 | 直接观测样本数 | 间接线索样本数 |",
        "| :--- | ---: | ---: |",
    ]
    all_l2 = sorted(covered_l2, key=lambda x: (-l2_direct[x], -l2_indirect[x]))
    for l2 in all_l2[:18]:
        lines.append(f"| {l2} | {l2_direct[l2]} | {l2_indirect[l2]} |")

    lines.extend([
        "",
        "## 二、已有三级取值高频命中分布（Top 15）",
        "",
        "| 官方一级 > 二级 > 已有三级取值 | 命中样本数 |",
        "| :--- | ---: |",
    ])
    for k, v in summary["l3_hits_top"][:15]:
        lines.append(f"| {k} | {v} |")

    lines.extend([
        "",
        "## 三、挂载到现有二级因子下的「三级因子补充候选」（按二级因子归组）",
        "",
        "| 挂靠的现有二级因子 | 建议补充的三级取值候选（含频次与来源） | 补充理由摘录 |",
        "| :--- | :--- | :--- |",
    ])
    for l2, items in sorted(supp_by_l2.items(), key=lambda x: -len(x[1]))[:15]:
        c_names = Counter(f"{it['proposed_l3']}({it['source']})" for it in items)
        cand_str = "；".join(f"**{k}** ×{v}" for k, v in c_names.most_common(4))
        reason_str = items[0]["reason"]
        lines.append(f"| {l2} | {cand_str} | {reason_str} |")

    return summary, "\n".join(lines) + "\n"


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    l2_map, catalog_text = load_official_catalog()
    closed_prompt = build_anchored_closed_prompt(catalog_text)
    client = OpenAI(api_key=_load_api_key(), base_url=DASHSCOPE_BASE_URL)

    samples = (
        _sample_longmemeval(8)
        + _sample_locomo(6)
        + _sample_locomo_plus(4)
        + _sample_personamem(4)
        + _sample_bemula(4)
        + _sample_tau2_telecom(4)
    )
    logger.info("Loaded %d official L2 paths; distilling %d pilot samples", len(l2_map), len(samples))

    records: list[dict[str, Any]] = []
    errors: list[str] = []
    with ThreadPoolExecutor(max_workers=6) as ex:
        fut_map = {ex.submit(_distill_one, client, s, closed_prompt, l2_map): s for s in samples}
        for idx, fut in enumerate(as_completed(fut_map), 1):
            s = fut_map[fut]
            try:
                rec = fut.result()
                records.append(rec)
                logger.info(
                    "[%d/%d] Done %s (l3_hits=%d, l3_supp=%d)",
                    idx, len(samples), s["sample_id"],
                    len(rec["level3_hits"]), len(rec["level3_supplements"]),
                )
            except Exception as exc:
                errors.append(f"{s['sample_id']}: {exc}")
                logger.warning("[%d/%d] Failed %s: %s", idx, len(samples), s["sample_id"], exc)

    records.sort(key=lambda x: (x["source"], x["sample_id"]))
    summary, md = _aggregate_and_render(records, l2_map)
    summary["errors"] = errors

    (OUT_DIR / "pilot_l1l2_records.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in records) + "\n",
        encoding="utf-8",
    )
    (OUT_DIR / "pilot_l1l2_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (OUT_DIR / "pilot_l1l2_report.md").write_text(md, encoding="utf-8")
    logger.info("L1/L2-anchored pilot complete: %d succeeded, %d failed", len(records), len(errors))


if __name__ == "__main__":
    main()
