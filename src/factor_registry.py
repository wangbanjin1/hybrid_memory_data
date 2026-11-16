"""Single-source-of-truth loader and constraint-aware sampler for two_layer_factors.csv."""

from __future__ import annotations

import csv
import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class FactorSpec:
    """One row from two_layer_factors.csv."""

    group: str
    code: str
    name: str
    granularity: str
    domain_raw: str
    constraints_raw: str
    phase: str = "Phase 1 核心"


def load_factor_table(csv_path: Path) -> dict[str, FactorSpec]:
    """Parse two_layer_factors.csv into a code-indexed dictionary."""
    specs: dict[str, FactorSpec] = {}
    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            code = row["层·编号"].strip()
            specs[code] = FactorSpec(
                group=row["分组"].strip(),
                code=code,
                name=row["因子"].strip(),
                granularity=row["粒度"].strip(),
                domain_raw=row["取值域（枚举 / 区间 / 组合）"].strip(),
                constraints_raw=row["依赖与约束"].strip(),
                phase=row.get("实施阶段", "Phase 1 核心").strip(),
            )
    if len(specs) != 40:
        raise ValueError(f"Expected 40 factors in {csv_path}, got {len(specs)}")
    return specs


def parse_l2_1_occupations(specs: dict[str, FactorSpec]) -> tuple[str, ...]:
    """Extract the official L2-1 occupation classes from the factor table."""
    domain = specs["L2-1"].domain_raw
    match = re.search(r"\{([^}]+)\}", domain)
    if not match:
        raise ValueError(f"Cannot parse L2-1 occupations from: {domain}")
    items = tuple(part.strip() for part in match.group(1).split("/") if part.strip())
    if len(items) < 6:
        raise ValueError(f"Expected >= 6 L2-1 occupations, got {len(items)}")
    return items


def _pick(seed_key: str, options: tuple[str, ...]) -> str:
    digest = hashlib.sha256(seed_key.encode("utf-8")).digest()
    return options[int.from_bytes(digest[:4], "big") % len(options)]


def _weighted_pick(
    seed_key: str,
    options: tuple[str, ...],
    weights: dict[str, float] | None = None,
) -> str:
    if not weights:
        return _pick(seed_key, options)
    w_list = [max(0.0, float(weights.get(opt, 1.0))) for opt in options]
    total = sum(w_list)
    if total <= 0.0:
        return _pick(seed_key, options)
    digest = hashlib.sha256(seed_key.encode("utf-8")).digest()
    target = (int.from_bytes(digest[:8], "big") / float(1 << 64)) * total
    acc = 0.0
    for opt, w in zip(options, w_list, strict=True):
        acc += w
        if target <= acc:
            return opt
    return options[-1]


def load_selection_config(config_path: Path) -> dict[str, Any]:
    """Load factor selection config JSON if present."""
    if not config_path.exists():
        return {}
    return json.loads(config_path.read_text(encoding="utf-8"))


def _compute_effective_weights(
    profile_metrics: dict[str, float] | None,
    selection_config: dict[str, Any] | None,
) -> tuple[dict[str, dict[str, float]], list[str]]:
    if not selection_config:
        return {}, []
    base = selection_config.get("base_weights", {})
    effective: dict[str, dict[str, float]] = {k: dict(v) for k, v in base.items()}
    matched_rules: list[str] = []
    if not profile_metrics:
        return effective, matched_rules

    for rule in selection_config.get("profile_coupling_rules", []):
        metric_val = profile_metrics.get(rule.get("metric", ""))
        if metric_val is None:
            continue
        threshold = float(rule.get("threshold", 0.0))
        op = rule.get("op", ">=")
        hit = (metric_val >= threshold) if op == ">=" else (metric_val <= threshold)
        if not hit:
            continue
        matched_rules.append(rule["rule_id"])
        for factor_key, mult_map in rule.get("multipliers", {}).items():
            f_weights = effective.setdefault(factor_key, {})
            for opt, mult in mult_map.items():
                f_weights[opt] = f_weights.get(opt, 1.0) * float(mult)
    return effective, matched_rules


def sample_factor_plan_with_audit(
    seed_id: str,
    specs: dict[str, FactorSpec],
    unobserved_dims: list[str],
    profile_metrics: dict[str, float] | None = None,
    selection_config: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], list[str]]:
    """Deterministically sample a constraint-consistent L1/L2 factor plan with audit."""
    required = ("L1-1", "L1-1.1", "L1-1.2", "L1-2", "L1-3", "L1-3.1", "L1-3.2", "L1-4", "L1-5", "L1-6.1", "L1-6.2", "L1-6.3", "L2-14", "L2-15")
    for code in required:
        if code not in specs:
            raise KeyError(f"Missing factor {code} in registry")

    eff_w, matched_rules = _compute_effective_weights(profile_metrics, selection_config)

    time_span = _weighted_pick(f"{seed_id}:L1-1", ("2 周", "1 月", "3 月", "6 月"), eff_w.get("L1-1_time_span"))
    if time_span == "2 周":
        scale_opts: tuple[str, ...] = ("[10, 15]", "[16, 22]")
    elif time_span == "6 月":
        scale_opts = ("[16, 22]", "[30, 60]")
    else:
        scale_opts = ("[10, 15]", "[16, 22]", "[30, 60]")
    event_scale = _weighted_pick(f"{seed_id}:L1-1.1", scale_opts, eff_w.get("L1-1.1_event_scale"))
    density = _weighted_pick(f"{seed_id}:L1-1.2", ("均匀", "忙闲交替", "前密后疏", "前疏后密"), eff_w.get("L1-1.2_density"))
    start_state = _weighted_pick(f"{seed_id}:L1-2", ("冷启动", "热启动"), eff_w.get("L1-2_start_state"))

    topology = _weighted_pick(f"{seed_id}:L1-3", ("单主线", "主线+1 支线", "主线+多条（2~3）"), eff_w.get("L1-3_branch_topology"))
    if topology == "单主线":
        trigger_event = None
        branch_outcome = None
        interleave = None
    else:
        interleave = _weighted_pick(f"{seed_id}:L1-3:rel", ("独立交替", "主次支持", "带宽抢占", "打断恢复", "阶段角色转移"), eff_w.get("L1-3_interleave"))
        trigger_event = _weighted_pick(
            f"{seed_id}:L1-3.1",
            ("搬家或入职入学", "法定节假日", "大型赛事或展会", "异地出差或旅行", "突发恶劣天气"),
            eff_w.get("L1-3.1_trigger_event"),
        )
        branch_outcome = _weighted_pick(f"{seed_id}:L1-3.2", ("回原主线", "转新主线", "周期性复现"), eff_w.get("L1-3.2_branch_outcome"))

    trend = _weighted_pick(f"{seed_id}:L1-4", ("平稳保持", "单次迁移覆盖", "逐渐弃用", "波动纠正后改回"), eff_w.get("L1-4_trend"))
    causal_chain = _weighted_pick(f"{seed_id}:L1-5", ("无", "1 条短链", "1 条完整闭环", "多条交叉"), eff_w.get("L1-5_causal_chain"))
    ratio = _weighted_pick(f"{seed_id}:L1-6.1", ("100:0", "75:25", "50:50", "25:75", "0:100"), eff_w.get("L1-6.1_ticket_dialogue_ratio"))
    gap_opts: tuple[str, ...] = ("<5", "5~15") if event_scale == "[10, 15]" else ("<5", "5~15", "15~35")
    evidence_gap = _weighted_pick(f"{seed_id}:L1-6.2", gap_opts, eff_w.get("L1-6.2_evidence_gap"))
    noise_band = _weighted_pick(f"{seed_id}:L1-6.3", ("<20%", "20%~50%", ">50%"), eff_w.get("L1-6.3_L2-15_noise_band"))

    missing_forms: list[str] = []
    if start_state == "冷启动":
        missing_forms.append("①冷启动全空")
    if unobserved_dims:
        missing_forms.append("③单侧单项 KQI 未提")
    if not missing_forms:
        missing_forms.append("④特定场景未记录")

    plan = {
        "L1-1_time_span": time_span,
        "L1-1.1_event_scale": event_scale,
        "L1-1.2_density": density,
        "L1-2_start_state": start_state,
        "L1-3_branch_topology": topology,
        "L1-3_interleave": interleave,
        "L1-3.1_trigger_event": trigger_event,
        "L1-3.2_branch_outcome": branch_outcome,
        "L1-4_trend": trend,
        "L1-5_causal_chain": causal_chain,
        "L1-6.1_ticket_dialogue_ratio": ratio,
        "L1-6.2_evidence_gap": evidence_gap,
        "L1-6.3_L2-15_noise_band": noise_band,
        "L2-14_missing_forms": missing_forms,
    }
    return plan, matched_rules


def sample_factor_plan(
    seed_id: str,
    specs: dict[str, FactorSpec],
    unobserved_dims: list[str],
    profile_metrics: dict[str, float] | None = None,
    selection_config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Deterministically sample a constraint-consistent L1/L2 factor plan for one seed."""
    plan, _ = sample_factor_plan_with_audit(seed_id, specs, unobserved_dims, profile_metrics, selection_config)
    return plan
