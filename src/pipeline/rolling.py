"""Rolling coverage ledger and dual-granularity (eval cases + history events) selection/export."""

from __future__ import annotations

import hashlib
import json
import logging
import sqlite3
from collections import Counter
from itertools import chain
from contextlib import closing
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path
from shutil import rmtree
from typing import Any
from uuid import uuid4

from openpyxl import Workbook

from src.assessment_plan.sampling_scheduler import LEAVES, rt, schedule
from src.pipeline.config import REPO_ROOT, load_config
from src.pipeline.exporter import export_run_artifacts
from src.pipeline.llm_client import DashScopeClient
from src.pipeline.qc_gate import (
    compute_three_granularity_stats,
    validate_sample_deterministic,
    verify_exported_dual_view_isolation,
)
from src.pipeline.registry_sync import load_effective_registry
from src.pipeline.rolling_adapter import adapt_route, render_routes, _subtypes
from src.pipeline.rolling_diversity import TASKS, balance, business_mode, facets, proposals, similarity
from src.pipeline.rolling_procedures import PROCEDURES, supports_procedure
from src.pipeline.rolling_qc import run_rolling_qc
from src.pipeline.rolling_track_router import (
    DEFAULT_TRACK_QUOTAS,
    NON_STORYLINE_LEAF_MASK,
    compute_storyline_richness,
    extract_case_tags,
    extract_event_tags,
    matches_label_filters,
)
from src.pipeline.rule_engine import BusinessRuleEngine

logger = logging.getLogger(__name__)
TREE = REPO_ROOT / "因子树" / "因子树.json"


def tree_nodes() -> list[dict[str, Any]]:
    def visit(nodes: list[dict[str, Any]]) -> list[dict[str, Any]]:
        return [{"name": n["名称"], "path": n["路径"], "children": visit(n["子项"])} for n in nodes]

    return visit(json.loads(TREE.read_text("utf-8-sig"))["维度"])


def valid_paths() -> set[str]:
    def walk(nodes: list[dict[str, Any]]):
        for node in nodes:
            yield node["path"]
            yield from walk(node["children"])

    return set(walk(tree_nodes()))


def matches(paths: list[str], all_of=(), any_of=(), exclude=()) -> bool:
    def hit(prefix: str) -> bool:
        return any(p == prefix or p.startswith(prefix + " / ") for p in paths)

    return (
        all(map(hit, all_of))
        and (not any_of or any(map(hit, any_of)))
        and not any(map(hit, exclude))
    )


def _choose(
    seed: int,
    count: int,
    seen: set[str],
    coverage: list[int],
    counts: list[int],
    *,
    task_counts=None,
    recent=None,
    contexts=None,
    track_quotas: dict[str, float] | None = None,
    filter_pseudo_weak: bool = True,
    choose_stats: dict[str, Any] | None = None,
):
    quotas = track_quotas or DEFAULT_TRACK_QUOTAS
    target_by_track = {
        "pure_intent": max(0, round(count * float(quotas.get("pure_intent", 0.2)))),
        "memory_boundary": max(0, round(count * float(quotas.get("memory_boundary", 0.2)))),
    }
    target_by_track["long_storyline"] = max(
        0, count - target_by_track["pure_intent"] - target_by_track["memory_boundary"]
    )
    track_taken = {"pure_intent": 0, "memory_boundary": 0, "long_storyline": 0}
    filtered_pw = 0
    degraded_cnt = 0
    proj_dup_skipped = 0
    seen_projections: set[str] = set()

    actual = task_counts if task_counts is not None else {}
    previous = recent if recent is not None else []
    contexts = contexts if contexts is not None else {}
    mode_counts = Counter()
    for key, frequency in contexts.items():
        mode_counts[key.partition("|")[0]] += frequency
    frequencies = Counter()
    distances = []
    planned = Counter()
    stream = chain(proposals(seed, len(seen), actual), schedule(seed + len(seen) * 1009, window=12))
    queued = set()
    pool: list[tuple[Any, str, dict[str, Any]]] = []
    for _ in range(count):
        unmet = {t for t, tgt in target_by_track.items() if track_taken[t] < tgt}
        draws = 0
        while draws < 500 and (
            len(pool) < 24
            or any(sum(1 for e in pool if e[2]["track"] == t) < 2 for t in unmet)
        ):
            sample = next(stream)
            draws += 1
            fp = hashlib.sha256(json.dumps(sample.fingerprint).encode()).hexdigest()
            if fp in seen or fp in queued:
                continue
            info = compute_storyline_richness(sample.plan)
            if info["route_action"] == "reject_unviable" and draws < 460:
                filtered_pw += 1
                continue
            if filter_pseudo_weak and info["is_pseudo_weak"] and draws < 460:
                filtered_pw += 1
                continue
            # Cross-source intent projection dedup for pure_intent (native + degraded)
            if (
                info["track"] == "pure_intent"
                and info["projection_fp"] in seen_projections
                and draws < 460
            ):
                proj_dup_skipped += 1
                continue
            dom = sample.plan["f"].get("业务与应用")
            is_new_ph = bool(
                dom in rt.PLACEHOLDER_DOMAINS and dom in rt.by and not (coverage[0] & (1 << rt.by[dom]))
            )
            if (
                not is_new_ph
                and sum(1 for e in pool if e[2]["track"] == info["track"]) >= 8
            ):
                continue
            queued.add(fp)
            info["facets"] = facets(sample)
            info["context"] = business_mode(
                (rt.nodes[i]["路径"] for i in sample.plan["z"]), info["facets"][1])
            info["eligible"] = [
                tid for i,tid in enumerate(TASKS) if sample.tasks & (1 << i)
                and tid in _subtypes() and not tid.startswith("E4")
                and (not tid.startswith("F3") or tid in PROCEDURES)
                and (info["track"] != "pure_intent" or tid.startswith("I"))
                and (tid not in PROCEDURES or supports_procedure(tid, sample.plan["f"]))
            ]
            pool.append((sample, fp, info))

        def score(entry):
            s, _, info = entry
            trk = info["track"]
            need_track = 1 if track_taken[trk] < target_by_track.get(trk, 0) else 0
            eff_leaves = (
                s.leaves & NON_STORYLINE_LEAF_MASK if info["degraded_to_intent"] else s.leaves
            )
            new_leaf_cnt = (eff_leaves & ~coverage[0]).bit_count()
            dom = s.plan["f"].get("业务与应用")
            dom_bit = (1 << rt.by[dom]) if dom in rt.PLACEHOLDER_DOMAINS and dom in rt.by else 0
            ph_bonus = 60 if (dom_bit and not (coverage[0] & dom_bit)) else 0
            gain = (
                7 * new_leaf_cnt
                + 3 * (s.pairs & ~coverage[1]).bit_count()
                + 6 * (s.tasks & ~coverage[2]).bit_count()
                + 4 * info["richness_score"]
                + 35 * need_track
                + ph_bonus
            )
            distance = 1 - similarity(eff_leaves, previous)
            rare = sum(1 / (1 + actual.get(t, 0) + planned[t]) for t in info["eligible"])
            novelty = 32 * distance + 6 * balance(info["facets"], frequencies)
            fresh = any(not actual.get(t) and not planned[t] for t in info["eligible"])
            repeat = info["track"] == "pure_intent" and info["projection_fp"] in seen_projections
            mode = info["facets"][1]
            context_count = contexts.get(info["context"], 0)
            return (need_track, not repeat, fresh, bool(ph_bonus), mode_counts[mode] == 0,
                    context_count == 0, -counts[min(s.k, 3)],
                    gain + novelty + 25 * rare + 20 / (1 + mode_counts[mode]) + 20 / (1 + context_count))

        best = max(range(len(pool)), key=lambda i: score(pool[i]))
        sample, fp, info = pool.pop(best)
        # Once a rare procedure wins, retire its sibling proposals from this window.
        # Other combinations continue to compete, without allocating a quota.
        won = set(info["eligible"]) & set(PROCEDURES)
        if won:
            pool[:] = [e for e in pool if won.isdisjoint(e[2]["eligible"])]
        counts[min(sample.k, 3)] += 1
        track_taken[info["track"]] += 1
        if info["degraded_to_intent"]:
            degraded_cnt += 1
        if info["track"] == "pure_intent":
            seen_projections.add(info["projection_fp"])
        seen.add(fp)
        # Honest coverage accounting: degraded samples NEVER credit un-realized storyline leaves
        eff_leaf_mask = (
            sample.leaves & NON_STORYLINE_LEAF_MASK if info["degraded_to_intent"] else sample.leaves
        )
        distances.append(1 - similarity(eff_leaf_mask, previous))
        previous.append(eff_leaf_mask)
        del previous[:-64]
        contexts[info["context"]] = contexts.get(info["context"], 0) + 1
        mode_counts[info["facets"][1]] += 1
        frequencies.update(enumerate(info["facets"]))
        planned.update(info["eligible"])
        for i, mask in enumerate((eff_leaf_mask, sample.pairs, sample.tasks)):
            coverage[i] |= mask
        yield sample, fp, info

    if choose_stats is not None:
        choose_stats["mean_nearest_distance"] = round(sum(distances) / max(1, len(distances)), 4)
        choose_stats["track_counts"] = track_taken
        choose_stats["track_targets"] = target_by_track
        choose_stats["filtered_pseudo_weak"] = filtered_pw
        choose_stats["degraded_to_intent_count"] = degraded_cnt
        choose_stats["projection_dedup_skipped"] = proj_dup_skipped


def _connect(root: Path) -> sqlite3.Connection:
    root.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(root / "index.sqlite3")
    db.execute("CREATE TABLE IF NOT EXISTS batches (id TEXT PRIMARY KEY, summary TEXT, state TEXT)")
    db.execute(
        """CREATE TABLE IF NOT EXISTS samples (
        fingerprint TEXT PRIMARY KEY, batch_id TEXT, factor_paths TEXT,
        agent_pos INTEGER, gt_pos INTEGER)"""
    )
    db.execute(
        """CREATE TABLE IF NOT EXISTS eval_cases (
        case_id TEXT PRIMARY KEY, sample_fp TEXT, batch_id TEXT, task_id TEXT,
        input_modality TEXT, factor_paths TEXT, case_idx INTEGER)"""
    )
    db.execute(
        """CREATE TABLE IF NOT EXISTS history_events (
        node_id TEXT PRIMARY KEY, sample_fp TEXT, batch_id TEXT, carrier TEXT,
        input_modality TEXT, factor_paths TEXT, event_idx INTEGER)"""
    )
    return db


def batches(root: Path) -> list[dict[str, Any]]:
    with closing(_connect(root)) as db:
        return [
            json.loads(r[0]) for r in db.execute("SELECT summary FROM batches ORDER BY rowid DESC")
        ]


def generate(
    root: Path,
    count: int = 10,
    seed: int = 42,
    mode: str = "dry_run",
    max_cases: int | None = None,
) -> dict[str, Any]:
    if not 1 <= count <= 500 or mode not in ("dry_run", "use_llm"):
        raise ValueError("批次大小应为 1–500，模式应为 dry_run 或 use_llm")
    if max_cases is not None and not 1 <= max_cases <= 10:
        raise ValueError("每样本最多题数应为 1–10")
    paths = valid_paths()
    if paths != set(rt.paths):
        raise ValueError("因子树已更新，请重启服务以重新载入调度器")
    version = hashlib.sha256(json.dumps(list(rt.paths)).encode()).hexdigest()

    with closing(_connect(root)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        last = db.execute("SELECT state FROM batches ORDER BY rowid DESC LIMIT 1").fetchone()
        state: dict[str, Any] = (
            json.loads(last[0])
            if last
            else {"version": version, "coverage": [0] * 3, "counts": [0] * 4, "task_counts": {}}
        )
        if state["version"] != version:
            raise ValueError("历史账本的因子树版本不同，请先迁移账本")
        coverage: list[int] = state["coverage"]
        task_counts: dict[str, int] = dict(state.get("task_counts", {}))
        seed_usage_counts: dict[str, int] = dict(state.get("seed_usage_counts", {}))
        seen = {r[0] for r in db.execute("SELECT fingerprint FROM samples")}
        bid = uuid4().hex

        cfg = load_config()
        cfg["seed"] = seed
        cfg["llm"]["enabled"] = mode == "use_llm"
        registry = load_effective_registry(cfg)
        rules = BusinessRuleEngine(cfg["business_rules"])
        choose_stats: dict[str, Any] = {}
        contexts = state.setdefault("business_mode_counts", {})
        if not contexts:
            for (old_id,) in db.execute("SELECT id FROM batches"):
                source = root / old_id / "eval_gt.jsonl"
                if source.is_file():
                    with source.open(encoding="utf8") as f:
                        for line in f:
                            row = json.loads(line)
                            key = business_mode(row["factor_paths"], row.get("interaction_mode") or "")
                            contexts[key] = contexts.get(key, 0) + 1
        before_contexts = len(contexts)
        previous = state.setdefault("recent_leaf_masks", [])
        if not previous:
            for (paths_json,) in db.execute("SELECT factor_paths FROM samples ORDER BY rowid DESC LIMIT 64"):
                mask = sum(1 << rt.paths[p] for p in set(json.loads(paths_json)) if rt.paths.get(p) in LEAVES)
                if mask:
                    previous.insert(0, mask)
        prev_total = len(seen)
        rows: list[dict[str, Any]] = []
        for idx, (s, fp, track_info) in enumerate(
            _choose(seed, count, seen, coverage, state["counts"], task_counts=task_counts, recent=previous, contexts=contexts, choose_stats=choose_stats),
            1,
        ):
            row = adapt_route(
                s,
                f"R{prev_total + idx:03d}",
                fp,
                max_cases=max_cases,
                seed=seed,
                cfg=cfg,
                registry=registry,
                rule_engine=rules,
                task_counts=task_counts,
                seed_usage_counts=seed_usage_counts,
                degrade_to_intent=bool(track_info["degraded_to_intent"]),
            )
            sid = str(row.get("source_seed_id") or "")
            if sid:
                seed_usage_counts[sid] = seed_usage_counts.get(sid, 0) + 1
            auto_degraded = bool(track_info["degraded_to_intent"] or row.get("degraded_to_intent"))
            row["storyline_track"] = "pure_intent" if auto_degraded else track_info["track"]
            row["route_action"] = (
                "degrade_to_intent" if auto_degraded else track_info["route_action"]
            )
            row["degraded_to_intent"] = auto_degraded
            row["storyline_richness"] = track_info["richness_score"]
            row["projection_fp"] = track_info["projection_fp"]
            for c in row["stage_b_eval_cases"]:
                tid = c["task_id"]
                task_counts[tid] = task_counts.get(tid, 0) + 1
            rows.append(row)
        state["task_counts"] = task_counts
        state["seed_usage_counts"] = seed_usage_counts

        from src.pipeline.eval_direction import plan, dry_surface
        state['direction_counts'] = plan(rows,state.get('direction_counts'))
        telemetry = {}
        llm_client: DashScopeClient | None = None
        if mode == "use_llm":
            llm_client = DashScopeClient(cfg["llm"], REPO_ROOT / cfg["paths"]["cache_dir"])
            telemetry = render_routes(rows, client=llm_client, cfg=cfg, registry=registry)
        else:
            for row in rows:
                for case in row['stage_b_eval_cases']:
                    dry_surface(case)

        qc_report = run_rolling_qc(rows, mode=mode, cfg=cfg, client=llm_client)

        from src.pipeline.eval_direction import bind_story
        qc_report['direction_counts'] = [bind_story(row,rules) for row in rows]
        checks = [validate_sample_deterministic(row, cfg, rules) for row in rows]
        errors = [err for check in checks for err in check["errors"]]
        if errors:
            raise ValueError(f"主干质检失败 {errors[:5]}")
        total_cases_batch = sum(len(r["stage_b_eval_cases"]) for r in rows)
        total_events_batch = sum(len(r["stage_a_events"]) for r in rows)
        prev_cases = db.execute("SELECT COUNT(*) FROM eval_cases").fetchone()[0]
        prev_events = db.execute("SELECT COUNT(*) FROM history_events").fetchone()[0]

        summary = {
            "batch_id": bid,
            "created_at": datetime.now(UTC).isoformat(),
            "mode": mode,
            "seed": seed,
            "count": count,
            "max_cases": max_cases,
            "batch_cases": total_cases_batch,
            "batch_events": total_events_batch,
            "total": len(seen),
            "total_cases": prev_cases + total_cases_batch,
            "total_events": prev_events + total_events_batch,
            "leaves": coverage[0].bit_count(),
            "leaf_total": len(LEAVES),
            "pairs": coverage[1].bit_count(),
            "tasks": len(task_counts),
            "new_business_modes": len(contexts) - before_contexts,
            "total_business_modes": len(contexts),
            "mean_nearest_distance": choose_stats["mean_nearest_distance"],
            "new_case_tasks": sorted(set(task_counts) - set(json.loads(last[0]).get("task_counts", {}) if last else {})),
            "track_counts": choose_stats.get("track_counts", {}),
            "filtered_pseudo_weak": choose_stats.get("filtered_pseudo_weak", 0),
            "degraded_to_intent_count": choose_stats.get("degraded_to_intent_count", 0),
            "projection_dedup_skipped": choose_stats.get("projection_dedup_skipped", 0),
            "qc": qc_report,
        }
        folder = root / bid
        folder.mkdir()
        try:
            report = dict(
                all_passed=True,
                total_deterministic_errors=0,
                per_sample=checks,
                three_granularity=compute_three_granularity_stats(rows, registry, cfg),
                rolling_qc=qc_report,
                reload_isolation_errors=[],
            )
            plans = [
                dict(
                    row["profile"],
                    sample_factor_card=row["sample_factor_card"],
                    planned_tasks=row["planned_tasks"],
                )
                for row in rows
            ]
            export_run_artifacts(
                folder,
                bid,
                rows,
                cfg,
                registry,
                rules,
                report,
                dict(generation=telemetry, api_usage=getattr(llm_client, "usage", {})),
                plans,
            )
            isolation = verify_exported_dual_view_isolation(folder)
            if isolation:
                raise ValueError(f"双视图隔离检查失败 {isolation[:5]}")
            (folder / "agent_inputs" / "Eval.jsonl").replace(folder / "agent_view.jsonl")
            (folder / "eval_ground_truth" / "Eval.jsonl").replace(folder / "eval_gt.jsonl")
            with (
                (folder / "agent_view.jsonl").open("rb") as agent,
                (folder / "eval_gt.jsonl").open("rb") as gold,
            ):
                for gt in rows:
                    a_pos, g_pos = agent.tell(), gold.tell()
                    db.execute(
                        "INSERT INTO samples VALUES (?,?,?,?,?)",
                        (
                            gt["fingerprint"],
                            bid,
                            json.dumps(gt["factor_paths"], ensure_ascii=False),
                            a_pos,
                            g_pos,
                        ),
                    )
                    for c_idx, case in enumerate(gt["stage_b_eval_cases"]):
                        db.execute(
                            "INSERT INTO eval_cases VALUES (?,?,?,?,?,?,?)",
                            (
                                case["case_id"],
                                gt["fingerprint"],
                                bid,
                                case["task_id"],
                                case.get("input_modality", "natural_language"),
                                json.dumps(gt["factor_paths"], ensure_ascii=False),
                                c_idx,
                            ),
                        )
                    for e_idx, ev in enumerate(gt["stage_a_events"]):
                        ev_p = gt["factor_paths"]
                        db.execute(
                            "INSERT INTO history_events VALUES (?,?,?,?,?,?,?)",
                            (
                                ev["node_id"],
                                gt["fingerprint"],
                                bid,
                                ev.get("carrier", "dialogue"),
                                ev.get("input_modality", "natural_language"),
                                json.dumps(ev_p, ensure_ascii=False),
                                e_idx,
                            ),
                        )
                    agent.readline()
                    gold.readline()
            data = json.dumps(summary, ensure_ascii=False)
            (folder / "batch.json").write_text(data, "utf-8")
            db.execute("INSERT INTO batches VALUES (?,?,?)", (bid, data, json.dumps(state)))
            db.commit()
        except Exception:
            rmtree(folder, ignore_errors=True)
            raise
        from src.pipeline.rolling_studio_bridge import publish_rolling_batch_to_studio
        from src.pipeline.rolling_value_metrics import write_value_report_html

        write_value_report_html(root)
        if root.parent.name == "runs":
            publish_rolling_batch_to_studio(folder, root.parent)
        logger.info(
            "Rolling batch %s done: %d samples, %d cases, %d history events",
            bid[:8],
            count,
            total_cases_batch,
            total_events_batch,
        )
        return summary


def _read_sample_pair(root: Path, bid: str, agent_pos: int, gt_pos: int) -> dict[str, Any]:
    row: dict[str, Any] = {}
    for key, pos in (("agent_view", agent_pos), ("eval_gt", gt_pos)):
        with (root / bid / f"{key}.jsonl").open("rb") as src:
            src.seek(pos)
            row[key] = json.loads(src.readline())
    row["sample_id"] = row["agent_view"]["persona_id"]
    return row


def _visible_history(pair: dict[str, Any], case: dict[str, Any]) -> list[dict[str, Any]]:
    """Expose only events ingested by the probe's checkpoint in standalone case exports."""
    events = pair["agent_view"]["stage_a_events"]
    anchor = case.get("checkpoint_anchor")
    for snap in pair["eval_gt"].get("multi_point_snapshots", []):
        if snap["checkpoint_label"] == anchor:
            return [e for e in events if e["ingested_at"] <= snap["timestamp"]]
    return events


def select(
    root: Path,
    *,
    target: str = "samples",
    batch_id: str | None = None,
    all_of=(),
    any_of=(),
    exclude=(),
    label_filters: dict[str, Any] | None = None,
    offset: int = 0,
    limit: int | None = None,
) -> dict[str, Any]:
    if target not in ("samples", "cases", "events", "all"):
        raise ValueError("target 仅支持 samples / cases / events / all")
    unknown = set(all_of).union(any_of, exclude) - valid_paths()
    if unknown:
        raise ValueError(f"未知因子路径：{min(unknown)}")

    rows: list[dict[str, Any]] = []
    total = 0
    pair_cache: dict[tuple[str, int, int], dict[str, Any]] = {}

    def _get_pair(bid: str, a_pos: int, g_pos: int) -> dict[str, Any]:
        key = (bid, a_pos, g_pos)
        if key not in pair_cache:
            pair_cache[key] = _read_sample_pair(root, bid, a_pos, g_pos)
        return pair_cache[key]

    with closing(_connect(root)) as db:
        if target == "samples":
            sql = "SELECT batch_id, factor_paths, agent_pos, gt_pos FROM samples"
            params: tuple[str, ...] = (batch_id,) if batch_id else ()
            if batch_id:
                sql += " WHERE batch_id=?"
            for bid, paths, agent_pos, gt_pos in db.execute(sql + " ORDER BY rowid DESC", params):
                if not matches(json.loads(paths), all_of, any_of, exclude):
                    continue
                pair = _get_pair(bid, agent_pos, gt_pos)
                if label_filters:
                    st_track = pair["eval_gt"].get("storyline_track", "")
                    any_hit = any(
                        matches_label_filters(
                            extract_case_tags(
                                c, pair["eval_gt"].get("factor_paths") or [], st_track
                            ),
                            label_filters,
                        )
                        for c in pair["eval_gt"].get("stage_b_eval_cases") or []
                    ) or any(
                        matches_label_filters(extract_event_tags(ev, st_track), label_filters)
                        for ev in pair["eval_gt"].get("stage_a_events") or []
                    )
                    if not any_hit:
                        continue
                total += 1
                if total <= offset or (limit is not None and len(rows) >= limit):
                    continue
                rows.append(pair)
        if target in ("cases", "all"):
            sql = (
                "SELECT c.batch_id, c.factor_paths, c.case_idx, s.agent_pos, s.gt_pos "
                "FROM eval_cases c JOIN samples s ON c.sample_fp = s.fingerprint"
            )
            params = (batch_id,) if batch_id else ()
            if batch_id:
                sql += " WHERE c.batch_id=?"
            for bid, paths, c_idx, a_pos, g_pos in db.execute(
                sql + " ORDER BY c.rowid DESC", params
            ):
                p_list = json.loads(paths)
                if not matches(p_list, all_of, any_of, exclude):
                    continue
                pair = _get_pair(bid, a_pos, g_pos)
                gt_case = pair["eval_gt"]["stage_b_eval_cases"][c_idx]
                tags = extract_case_tags(
                    gt_case, p_list, pair["eval_gt"].get("storyline_track", "")
                )
                if not matches_label_filters(tags, label_filters):
                    continue
                total += 1
                if total <= offset or (limit is not None and len(rows) >= limit):
                    continue
                rows.append(
                    {
                        "record_type": "eval_case",
                        "record_id": gt_case["case_id"],
                        "case_id": gt_case["case_id"],
                        "sample_id": pair["sample_id"],
                        "batch_id": bid,
                        "task_id": gt_case["task_id"],
                        "task_title": gt_case.get("task_title", gt_case["task_id"]),
                        "input_modality": gt_case.get("input_modality", "natural_language"),
                        "user_turn1": gt_case["user_turn1"],
                        "follow_up_turns": gt_case.get("follow_up_turns", []),
                        "factor_paths": p_list,
                        "expected_gt": gt_case.get("expected_gt", {}),
                        "checkpoint_anchor": gt_case.get("checkpoint_anchor"),
                        "history_events": _visible_history(pair, gt_case),
                        "tags": tags,
                    }
                )
        if target in ("events", "all"):
            sql = (
                "SELECT e.batch_id, e.factor_paths, e.event_idx, s.agent_pos, s.gt_pos "
                "FROM history_events e JOIN samples s ON e.sample_fp = s.fingerprint"
            )
            params = (batch_id,) if batch_id else ()
            if batch_id:
                sql += " WHERE e.batch_id=?"
            for bid, paths, e_idx, a_pos, g_pos in db.execute(
                sql + " ORDER BY e.rowid DESC", params
            ):
                p_list = json.loads(paths)
                if not matches(p_list, all_of, any_of, exclude):
                    continue
                pair = _get_pair(bid, a_pos, g_pos)
                gt_ev = pair["eval_gt"]["stage_a_events"][e_idx]
                tags = extract_event_tags(gt_ev, pair["eval_gt"].get("storyline_track", ""))
                if not matches_label_filters(tags, label_filters):
                    continue
                total += 1
                if total <= offset or (limit is not None and len(rows) >= limit):
                    continue
                rows.append(
                    {
                        "record_type": "history_event",
                        "record_id": gt_ev["node_id"],
                        "node_id": gt_ev["node_id"],
                        "sample_id": pair["sample_id"],
                        "batch_id": bid,
                        "event_role": gt_ev.get("event_role", ""),
                        "timestamp": gt_ev.get("timestamp", ""),
                        "carrier": gt_ev.get("carrier", "dialogue"),
                        "input_modality": gt_ev.get("input_modality", "natural_language"),
                        "dialogue_turns": gt_ev.get("dialogue_turns", []),
                        "ticket": gt_ev.get("ticket_payload"),
                        "structured_label": gt_ev.get("structured_label", {}),
                        "factor_paths": p_list,
                        "tags": tags,
                    }
                )
    return {"total": total, "target": target, "rows": rows}


def tag_facets(root: Path, batch_id: str | None = None) -> dict[str, Any]:
    """Count structured tags across history events and evaluation cases."""
    res = select(root, target="all", batch_id=batch_id)
    facets: dict[str, dict[str, int]] = {}
    for row in res["rows"]:
        for key, val in (row.get("tags") or {}).items():
            bucket = facets.setdefault(key, {})
            vals = val if isinstance(val, list) else [val]
            for v in vals:
                s = str(v).strip()
                if s:
                    bucket[s] = bucket.get(s, 0) + 1
    return {
        "total_records": res["total"],
        "facets": {
            k: [
                {"value": v, "count": c}
                for v, c in sorted(b.items(), key=lambda kv: (-kv[1], kv[0]))
            ]
            for k, b in facets.items()
        },
    }


def _line(row: dict[str, Any]) -> bytes:
    return (json.dumps(row, ensure_ascii=False) + "\n").encode()


def export(rows: list[dict[str, Any]], fmt: str, target: str = "samples") -> bytes:
    if fmt == "jsonl":
        return b"".join(map(_line, rows))
    if fmt != "xlsx":
        raise ValueError("仅支持 jsonl / xlsx")
    book = Workbook(write_only=True)
    sheet = book.create_sheet("评测集" if target != "events" else "历史事件训练集")
    if target == "events":
        sheet.append(
            [
                "node_id",
                "sample_id",
                "carrier",
                "input_modality",
                "input_content",
                "structured_label",
                "factor_paths",
            ]
        )
        for row in rows:
            inp = (
                json.dumps(row["ticket"], ensure_ascii=False)
                if row.get("carrier") == "ticket" and row.get("ticket")
                else json.dumps(row.get("dialogue_turns", []), ensure_ascii=False)
            )
            sheet.append(
                [
                    row["node_id"],
                    row["sample_id"],
                    row["carrier"],
                    row["input_modality"],
                    inp,
                    json.dumps(row["structured_label"], ensure_ascii=False),
                    "\n".join(row["factor_paths"]),
                ]
            )
    elif target == "cases":
        sheet.append(
            [
                "case_id",
                "sample_id",
                "task_id",
                "input_modality",
                "user_turn1",
                "expected_gt",
                "factor_paths",
            ]
        )
        for row in rows:
            sheet.append(
                [
                    row["case_id"],
                    row["sample_id"],
                    row["task_id"],
                    row["input_modality"],
                    row["user_turn1"],
                    json.dumps(row["expected_gt"], ensure_ascii=False),
                    "\n".join(row["factor_paths"]),
                ]
            )
    elif target == "all":
        sheet.append(
            [
                "record_type",
                "record_id",
                "sample_id",
                "intent_count",
                "business_scene",
                "app_id",
                "carrier",
                "memory_demand",
                "event_role",
                "should_write_memory",
                "input_content",
                "label_or_gt",
            ]
        )
        for row in rows:
            t = row.get("tags") or {}
            if row.get("record_type") == "history_event":
                inp = (
                    json.dumps(row["ticket"], ensure_ascii=False, separators=(",", ":"))
                    if row.get("carrier") == "ticket" and row.get("ticket")
                    else json.dumps(
                        row.get("dialogue_turns", []), ensure_ascii=False, separators=(",", ":")
                    )
                )
                lbl = json.dumps(
                    row.get("structured_label", {}), ensure_ascii=False, separators=(",", ":")
                )
            else:
                inp = str(row.get("user_turn1") or "")
                lbl = json.dumps(
                    row.get("expected_gt", {}), ensure_ascii=False, separators=(",", ":")
                )
            sheet.append(
                [
                    t.get("record_type", ""),
                    row.get("record_id", ""),
                    row.get("sample_id", ""),
                    t.get("intent_count", ""),
                    t.get("business_scene", ""),
                    t.get("app_id", ""),
                    t.get("carrier", ""),
                    t.get("memory_demand", ""),
                    t.get("event_role", ""),
                    t.get("should_write_memory", ""),
                    inp,
                    lbl,
                ]
            )
    else:
        # 每个单元格最多容纳 32767 个字符，保留原列顺序，超长字段按列名续写。
        def fields(row: dict[str, Any]) -> tuple[str, str, str]:
            return (
                json.dumps(row["agent_view"], ensure_ascii=False, separators=(",", ":")),
                json.dumps(row["eval_gt"], ensure_ascii=False, separators=(",", ":")),
                "\n".join(row["eval_gt"]["factor_paths"]),
            )

        # 流式工作表写入后无法回填表头，先统计每列需要的分段数量。
        names = ("agent_view", "eval_gt", "factor_paths")
        limit = 32767
        counts = [1] * len(names)
        for row in rows:
            for i, value in enumerate(fields(row)):
                counts[i] = max(counts[i], (len(value) + limit - 1) // limit)
        extra = [(i, n) for i, count in enumerate(counts) for n in range(1, count)]
        sheet.append(["sample_id", *names, *(f"{names[i]}_{n + 1}" for i, n in extra)])
        for row in rows:
            values = fields(row)
            sheet.append(
                [
                    row["sample_id"],
                    *(v[:limit] for v in values),
                    *(values[i][n * limit : (n + 1) * limit] for i, n in extra),
                ]
            )
    output = BytesIO()
    book.save(output)
    return output.getvalue()
