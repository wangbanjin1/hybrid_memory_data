"""Reproducible persona-free hierarchical pilot generation script.

Supports:
  - Default `--dry-run`: deterministic structural + 3GPP Option-1 + dual-view verification (0 API calls)
  - `--use-llm`: real DashScope text rendering, heterogeneous semantic audit, and text-embedding-v4 dedup
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src.assessment_plan.hierarchical_planner import plan_hierarchical_sample  # noqa: E402
from src.pipeline.config import load_config  # noqa: E402
from src.pipeline.hierarchical_adapter import (  # noqa: E402
    FactorComboLedger,
    adapt_hierarchical_plan_to_sample,
    export_hierarchical_pilot,
    qc_business_rules,
    qc_semantic_consistency,
    qc_similarity_and_diversity,
)
from src.pipeline.hierarchical_llm import (  # noqa: E402
    render_samples_with_llm,
    run_hierarchical_embedding_dedup,
    run_hierarchical_semantic_audit,
)
from src.pipeline.llm_client import DashScopeClient  # noqa: E402
from src.pipeline.material_pool import DEFAULT_DOMAIN_PACK  # noqa: E402
from src.pipeline.rule_engine import BusinessRuleEngine  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
logger = logging.getLogger(__name__)

PILOT_SPECS: list[dict[str, Any]] = [
    {
        "sample_id": "PILOT_WEEKLY_01",
        "title": "旗舰周周期（主线周5+限期回退 · 支线周4隔离 · 干扰短单 · 多业务独立+跨会话全情形）",
        "scene_goal": "验证周周期精准7天间隔、统一C/H门槛、纯单据无交互、Stage A/B 半结构化表单与三类样本全覆盖",
        "package_tier": "vip",
        "anchor_date": "2026-07-24",
        "seed": 411,
        "profile": {"activity": "medium", "pool": "regular", "min_ttl_days": 4},
        "capacity": {"events": 20, "days": 35, "requests": 5, "ratio": 0.4},
        "stage_a_semi_first_n": 1,
        "stage_b_modalities": {3: "semi_structured_3gpp_opt1"},
        "storyline": {
            "history_scope": "已有",
            "span_days": 35,
            "has_side_track": True,
            "has_noise_track": True,
            "cross_biz_rel": "不同业务",
            "layout_mode": "交替出现",
            "scene_link": "独立",
            "period": "周",
            "main_repeats": 5,
            "side_period": "周",
            "side_repeats": 4,
            "change_mode": "明确修改",
            "change_term": "限期",
            "change_scope": "单一场景",
            "pref_scope": "时段与地点组合",
            "noise_anomaly": "短单",
            "evidence_source": "对话与单据",
        },
        "tracks": {"main_app": "tencentmeeting", "side_app": "douyin", "noise_app": "wangzherongyao"},
        "candidate_request_slots": [
            {"slot_kind": "independent_multi", "app1": "weixin", "app2": "baidu_netdisk"},
            {"slot_kind": "reuse_main"},
            {"slot_kind": "override_main"},
            {"slot_kind": "reuse_side"},
            {"slot_kind": "clarify_unseen"},
        ],
    },
    {
        "sample_id": "PILOT_MONTHLY_02",
        "title": "自然月 180 天长跨度（验证跨月/月末截断、周期偏好与半结构化复用）",
        "scene_goal": "验证自然月同日回溯（含月底截断）在 180 天跨度下的时间戳保真、防撞车抽样与 3GPP 表单复用",
        "package_tier": "super_vip",
        "anchor_date": "2026-08-31",
        "seed": 523,
        "profile": {"activity": "medium", "pool": "regular", "min_ttl_days": 4},
        "capacity": {"events": 20, "days": 180, "requests": 3, "ratio": 0.67},
        "stage_a_semi_first_n": 1,
        "stage_b_modalities": {1: "semi_structured_3gpp_opt1"},
        "storyline": {
            "history_scope": "已有",
            "span_days": 180,
            "has_side_track": True,
            "has_noise_track": False,
            "cross_biz_rel": "不同业务",
            "layout_mode": "交替出现",
            "scene_link": "独立",
            "period": "月",
            "main_repeats": 4,
            "side_period": "周",
            "side_repeats": 4,
            "change_mode": "保持",
            "change_term": "",
            "change_scope": "无",
            "pref_scope": "时段与地点组合",
            "noise_anomaly": "无",
            "evidence_source": "对话与单据",
        },
        "tracks": {"main_app": "weixin", "side_app": "baidu_netdisk"},
        "candidate_request_slots": [
            {"slot_kind": "reuse_main"},
            {"slot_kind": "reuse_side"},
            {"slot_kind": "clarify_unseen"},
        ],
    },
    {
        "sample_id": "PILOT_COLD_03",
        "title": "0 历史冷启动 + 域外拒识（跳过历史编排直通阶段 5）",
        "scene_goal": "验证 0 历史样本 Stage A 事件=0、检查样本=0、冷启动拒猜与域外拒识自动匹配",
        "package_tier": "normal",
        "anchor_date": "2026-09-18",
        "seed": 857,
        "profile": {"activity": "medium", "pool": "regular"},
        "capacity": {"events": 10, "days": 30, "requests": 2, "ratio": 0.0},
        "stage_a_semi_first_n": 0,
        "stage_b_modalities": {},
        "storyline": {"history_scope": "空白"},
        "tracks": {},
        "candidate_request_slots": [
            {"slot_kind": "clarify_unseen"},
            {"slot_kind": "independent_ood", "app1": "weixin"},
        ],
    },
]


def _pick_semi_stage_a_seqs(plan: dict[str, Any], first_n: int) -> set[int]:
    if first_n <= 0:
        return set()
    seqs: list[int] = []
    for ev in plan["stage4_history_events"]:
        if ev["is_checkpoint"] or ev["is_noise"]:
            continue
        if ev["channel"] in ("仅历史对话", "对话+网元单据双源"):
            seqs.append(int(ev["seq"]))
            if len(seqs) >= first_n:
                break
    return set(seqs)


def run_pilot(out_dir: Path, *, use_llm: bool = False) -> dict[str, Any]:
    cfg = load_config()
    rule_engine = BusinessRuleEngine(cfg["business_rules"])
    out_dir.mkdir(parents=True, exist_ok=True)
    ledger_path = out_dir / "factor_combo_ledger.jsonl"
    if ledger_path.exists():
        ledger_path.unlink()
    ledger = FactorComboLedger(ledger_path)

    samples: list[dict[str, Any]] = []
    plan_by_id: dict[str, dict[str, Any]] = {}
    used_unseen_apps: set[str] = set()

    for spec in PILOT_SPECS:
        plan = plan_hierarchical_sample(spec)
        plan_by_id[spec["sample_id"]] = plan
        semi_seqs = _pick_semi_stage_a_seqs(plan, int(spec.get("stage_a_semi_first_n", 0)))
        sample = adapt_hierarchical_plan_to_sample(
            plan,
            rule_engine,
            package_tier=spec["package_tier"],
            variant_seed=0,
            explicit_anchor_date=spec["anchor_date"],
            partition="eval",
            domain_pack=DEFAULT_DOMAIN_PACK,
            stage_a_semi_structured_seqs=semi_seqs,
            stage_b_modalities=spec.get("stage_b_modalities"),
            exclude_unseen_apps=used_unseen_apps,
        )
        for c in sample["stage_b_eval_cases"]:
            if c["eval_scenario"] == "依据不足与澄清":
                for obj in c["business_objects"]:
                    if not obj.get("is_ood"):
                        used_unseen_apps.add(obj["app"])
        samples.append(sample)

    llm_render_stats: dict[str, Any] = {"enabled": False}
    llm_semantic_audit: dict[str, Any] = {"enabled": False}
    embedding_dedup: dict[str, Any] = {"enabled": False}
    llm_usage: dict[str, Any] = {}

    if use_llm:
        client = DashScopeClient(cfg["llm"], ROOT / cfg["paths"]["cache_dir"])
        logger.info(
            "Starting real DashScope LLM run: generator=%s, judge=%s, embedding=%s",
            cfg["llm"]["generator_model"],
            cfg["llm"]["judge_model"],
            cfg["llm"]["embedding_model"],
        )
        llm_render_stats = render_samples_with_llm(samples, client, cfg)
        llm_render_stats["enabled"] = True
        embedding_dedup = run_hierarchical_embedding_dedup(samples, client, cfg)
        llm_semantic_audit = run_hierarchical_semantic_audit(samples, client, cfg)
        llm_usage = dict(client.usage)
        logger.info(
            "DashScope LLM run finished: calls=%s, tokens=(in=%d, out=%d), cost=%.4f RMB",
            llm_usage.get("calls_by_model"),
            llm_usage.get("prompt_tokens", 0),
            llm_usage.get("completion_tokens", 0),
            llm_usage.get("estimated_cost_rmb", 0.0),
        )

    per_sample_qc: list[dict[str, Any]] = []
    for sample in samples:
        rule_errs = qc_business_rules(sample, rule_engine)
        sem_errs = qc_semantic_consistency(sample)
        passed = not (rule_errs or sem_errs)
        ok_reg, reg_status = ledger.register(sample, allow_variant=False, qc_passed=passed)
        per_sample_qc.append(
            {
                "sample_id": sample["persona_id"],
                "combo_fingerprint": sample["combo_fingerprint"],
                "rule_qc_passed": not rule_errs,
                "rule_qc_errors": rule_errs,
                "semantic_qc_passed": not sem_errs,
                "semantic_qc_errors": sem_errs,
                "ledger_registered": ok_reg,
                "ledger_status": reg_status,
            }
        )

    sim_qc = qc_similarity_and_diversity(samples, max_jaccard=0.85)

    # Verify incremental dedup rejects duplicate combo when allow_variant=False
    dup_ok, dup_status = ledger.register(samples[0], allow_variant=False, qc_passed=True)
    if dup_ok or dup_status != "duplicate_combo_skipped":
        raise RuntimeError(f"增量去重未拦截重复组合: {(dup_ok, dup_status)}")

    # Verify explicit same-combo mutation with different variant_seed produces distinct surface materials
    semi_seqs_0 = _pick_semi_stage_a_seqs(plan_by_id["PILOT_WEEKLY_01"], 1)
    variant_sample = adapt_hierarchical_plan_to_sample(
        plan_by_id["PILOT_WEEKLY_01"],
        rule_engine,
        package_tier="vip",
        variant_seed=7,
        explicit_anchor_date=None,
        partition="eval",
        domain_pack=DEFAULT_DOMAIN_PACK,
        stage_a_semi_structured_seqs=semi_seqs_0,
        stage_b_modalities={3: "semi_structured_3gpp_opt1"},
    )
    var_rule_errs = qc_business_rules(variant_sample, rule_engine)
    var_sem_errs = qc_semantic_consistency(variant_sample)
    var_passed = not (var_rule_errs or var_sem_errs)
    var_ok, var_status = ledger.register(variant_sample, allow_variant=True, qc_passed=var_passed)
    ledger.save()

    variant_diff = {
        "base_sample_id": samples[0]["persona_id"],
        "variant_sample_id": variant_sample["persona_id"],
        "same_combo_fingerprint": samples[0]["combo_fingerprint"] == variant_sample["combo_fingerprint"],
        "combo_fingerprint": variant_sample["combo_fingerprint"],
        "base_variant_seed": samples[0]["variant_seed"],
        "new_variant_seed": variant_sample["variant_seed"],
        "anchor_date_diff": [samples[0]["materials_used"]["anchor_date"], variant_sample["materials_used"]["anchor_date"]],
        "main_venue_diff": [
            samples[0]["materials_used"]["main_venue_cell"]["venue"],
            variant_sample["materials_used"]["main_venue_cell"]["venue"],
        ],
        "tone_diff": [samples[0]["materials_used"]["tone"], variant_sample["materials_used"]["tone"]],
        "query_diff_first_reuse": [
            next(c["user_turn1"] for c in samples[0]["stage_b_eval_cases"] if c["eval_scenario"] == "正确复用"),
            next(c["user_turn1"] for c in variant_sample["stage_b_eval_cases"] if c["eval_scenario"] == "正确复用"),
        ],
        "variant_qc_passed": var_passed,
        "ledger_status": var_status,
        "ledger_registered": var_ok,
    }
    (out_dir / "same_combo_variant_demo.json").write_text(
        json.dumps(variant_diff, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )

    qc_summary = {
        "mode": "use_llm" if use_llm else "dry_run",
        "domain_pack": {
            "domain_id": DEFAULT_DOMAIN_PACK.domain_id,
            "domain_cn": DEFAULT_DOMAIN_PACK.domain_cn,
        },
        "all_rule_qc_passed": all(r["rule_qc_passed"] for r in per_sample_qc),
        "all_semantic_qc_passed": all(r["semantic_qc_passed"] for r in per_sample_qc),
        "similarity_diversity_qc": sim_qc,
        "incremental_dup_blocked": (not dup_ok and dup_status == "duplicate_combo_skipped"),
        "variant_mutation_passed": (var_passed and var_ok and variant_diff["same_combo_fingerprint"]),
        "per_sample": per_sample_qc,
        "llm_render": llm_render_stats,
        "llm_semantic_audit": llm_semantic_audit,
        "embedding_dedup": embedding_dedup,
        "llm_usage": llm_usage,
    }
    manifest = export_hierarchical_pilot(out_dir, samples, rule_engine, qc_summary)
    _write_summary_md(out_dir / "pilot_summary.md", samples, manifest, variant_diff)
    return manifest


def _write_summary_md(
    out_path: Path,
    samples: list[dict[str, Any]],
    manifest: dict[str, Any],
    variant_diff: dict[str, Any],
) -> None:
    qc = manifest["qc_summary"]
    sim = qc["similarity_diversity_qc"]
    mode_cn = "真实 DashScope 大模型渲染与三条质检" if qc.get("mode") == "use_llm" else "Dry-Run 确定性结构验通"
    lines = [
        f"# 无用户画像分层生成试跑核验报告（{mode_cn}）",
        "",
        "## 一、三样本生成与输入形态总览",
        "",
        "| 样本编号 | 套餐 | 锚点日期 | 历史事件(纯单据/半结构化) | ①检查样本 | Stage B 题数(半结构化) | 因子组合指纹 |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :--- |",
    ]
    for s in samples:
        tk = sum(1 for e in s["stage_a_events"] if e["carrier"] == "ticket")
        semi_a = sum(1 for e in s["stage_a_events"] if e.get("input_modality") == "semi_structured_3gpp_opt1")
        semi_b = sum(1 for c in s["stage_b_eval_cases"] if c.get("input_modality") == "semi_structured_3gpp_opt1")
        lines.append(
            f"| {s['persona_id']} | {s['profile']['package_cn']} | {s['materials_used']['anchor_date']} | "
            f"{len(s['stage_a_events'])}({tk}/{semi_a}) | {len(s['multi_point_snapshots'])} | "
            f"{len(s['stage_b_eval_cases'])}({semi_b}) | `{s['combo_fingerprint'][:12]}` |"
        )
    lines += [
        "",
        "## 二、三条质检与双视角隔离结论",
        "",
        f"- **质检 1（业务规则 + 3GPP Option-1 8 字段校验）**：{'通过' if qc['all_rule_qc_passed'] else '失败'}。",
        f"- **质检 2（确定性反向证据一致）**：{'通过' if qc['all_semantic_qc_passed'] else '失败'}。",
        f"- **质检 3（结构相似度与多样性）**：{'通过' if sim['passed'] else '失败'}（唯一因子组合 {sim['unique_combos']} 个，最高两两 Jaccard = {max((p['jaccard'] for p in sim['pairwise_jaccard']), default=0.0)}，覆盖应用 {sim['diversity']['unique_apps']} 个）。",
        f"- **双视角物理隔离校验**：{'通过' if manifest['dual_view_isolation_passed'] else manifest['dual_view_isolation_errors']}。",
    ]
    if qc.get("llm_semantic_audit", {}).get("enabled"):
        aud = qc["llm_semantic_audit"]
        emb = qc["embedding_dedup"]
        use = qc["llm_usage"]
        lines += [
            "",
            "## 三、DashScope 真实渲染、异构语义审计与向量去重遥测",
            "",
            f"- **文本渲染模型**：`{qc['llm_render']['generator_model']}`（Stage A 对话 {qc['llm_render']['stage_a_rendered']} 条，Stage B 提问 {qc['llm_render']['stage_b_rendered']} 条，总重试 {qc['llm_render']['total_retries']} 次，耗时 {qc['llm_render']['elapsed_sec']}s）。",
            f"- **异构语义审计模型**：`{aud['judge_model']}`（Stage B 通过 {aud['stage_b_passed']}/{aud['stage_b_total']}，均分 {aud['stage_b_avg_score']}；Stage A 忠实度通过 {aud['stage_a_passed']}/{aud['stage_a_total']}，均分 {aud['stage_a_avg_score']}；耗时 {aud['elapsed_sec']}s）。",
            f"- **双层向量余弦去重**：`{emb['embedding_model']}`（跨样本最高余弦 {emb['first_pass_global_max_cosine']} → {emb['final_global_max_cosine']}，同样本内最高余弦 {emb['first_pass_intra_max_cosine']} → {emb['final_intra_max_cosine']}，超阈值数 {emb['over_threshold_count']}，重采 {len(emb['resampled_cases'])} 条）。",
            f"- **API 真实调用账单**：调用分布 `{use.get('calls_by_model')}`，输入 Token {use.get('prompt_tokens', 0)}，输出 Token {use.get('completion_tokens', 0)}，估算费用 {use.get('estimated_cost_rmb', 0.0)} 元。",
        ]
    lines += [
        "",
        "## 四、因子组合账本与同组合变异验证",
        "",
        f"- **增量去重拦截**：`{qc['incremental_dup_blocked']}`。",
        f"- **同组合变异验证**：同一指纹 `{variant_diff['combo_fingerprint'][:12]}` 配 `variant_seed=0` 对比 `variant_seed=7`（锚点日期 `{variant_diff['anchor_date_diff'][0]}` → `{variant_diff['anchor_date_diff'][1]}`，主线场所 `{variant_diff['main_venue_diff'][0]}` → `{variant_diff['main_venue_diff'][1]}`）。",
    ]
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Persona-free hierarchical pilot generator")
    parser.add_argument("--out-dir", type=Path, default=None)
    parser.add_argument("--use-llm", action="store_true", help="Enable real DashScope rendering, audit, and embedding dedup")
    args = parser.parse_args()

    out_dir = args.out_dir or (
        ROOT / "experiments" / ("hierarchical_generation_pilot_llm" if args.use_llm else "hierarchical_generation_pilot")
    )

    m1 = run_pilot(out_dir, use_llm=args.use_llm)
    if not args.use_llm:
        m2 = run_pilot(out_dir, use_llm=False)
        if m1["hashes"] != m2["hashes"]:
            raise RuntimeError(f"两次独立复跑哈希不一致: {m1['hashes']} != {m2['hashes']}")
    if not m1["dual_view_isolation_passed"]:
        raise RuntimeError(f"双视角隔离校验失败: {m1['dual_view_isolation_errors']}")
    if not (
        m1["qc_summary"]["all_rule_qc_passed"]
        and m1["qc_summary"]["all_semantic_qc_passed"]
        and m1["qc_summary"]["similarity_diversity_qc"]["passed"]
    ):
        raise RuntimeError(f"结构与规则质检未全部通过: {m1['qc_summary']}")
    logger.info(
        "Pilot run verified (%s, %d samples, agent_sha=%s, gt_sha=%s)",
        "use_llm" if args.use_llm else "dry_run",
        m1["sample_count"],
        m1["hashes"]["agent_view_sha256"][:16],
        m1["hashes"]["eval_gt_sha256"][:16],
    )


if __name__ == "__main__":
    main()
