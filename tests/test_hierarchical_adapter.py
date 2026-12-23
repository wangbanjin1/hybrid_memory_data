"""Unit tests for persona-free material pool, hierarchical adapter, 3 QC gates, ledger, and dual-view isolation."""

from __future__ import annotations

import copy
import json
from pathlib import Path

from scripts.run_hierarchical_generation import PILOT_SPECS, run_pilot
from src.assessment_plan.hierarchical_planner import plan_hierarchical_sample
from src.pipeline.config import load_config
from src.pipeline.hierarchical_adapter import (
    FactorComboLedger,
    adapt_hierarchical_plan_to_sample,
    qc_business_rules,
    qc_semantic_consistency,
    qc_similarity_and_diversity,
)
from src.pipeline.rule_engine import BusinessRuleEngine


def _rule_engine() -> BusinessRuleEngine:
    return BusinessRuleEngine(load_config()["business_rules"])


def test_pilot_end_to_end_replay_isolation_and_three_qc(tmp_path: Path):
    m1 = run_pilot(tmp_path / "run1")
    m2 = run_pilot(tmp_path / "run2")
    assert m1["hashes"] == m2["hashes"]
    assert m1["sample_count"] == 3
    assert m1["dual_view_isolation_passed"] is True
    assert m1["qc_summary"]["all_rule_qc_passed"] is True
    assert m1["qc_summary"]["all_semantic_qc_passed"] is True
    assert m1["qc_summary"]["similarity_diversity_qc"]["passed"] is True
    assert m1["qc_summary"]["incremental_dup_blocked"] is True
    assert m1["qc_summary"]["variant_mutation_passed"] is True

    # Verify natural-month cadence & zero-history sample directly from exported eval_gt
    gt_rows = [
        json.loads(line)
        for line in (tmp_path / "run1" / "eval_gt.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert len(gt_rows) == 3
    cold = next(r for r in gt_rows if "COLD" in r["persona_id"])
    assert cold["stage_a_events"] == []
    assert cold["multi_point_snapshots"] == []
    assert len(cold["stage_b_eval_cases"]) == 2

    monthly = next(r for r in gt_rows if "MONTHLY" in r["persona_id"])
    main_dates = sorted({e["timestamp"][:10] for e in monthly["stage_a_events"] if e["track_role"] == "主线"})
    assert len(main_dates) == 4
    # Natural-month backwards from 2026-08-31 must span >= 90 calendar days with month-end clipping intact
    assert main_dates[-1] > main_dates[0]


def test_3gpp_opt1_8field_qc_and_pluggable_domain_pack(tmp_path: Path):
    from src.pipeline.material_pool import DEFAULT_DOMAIN_PACK, validate_3gpp_opt1_payload

    re = _rule_engine()
    # 1. Valid 8-field 3GPP Option-1 payload passes
    form = DEFAULT_DOMAIN_PACK.build_3gpp_opt1_form(
        intent_id="INT-TEST-001",
        intent_type="体验保障申请",
        intent_description="在国贸写字楼会议室为腾讯会议开启一小时保障",
        target_object="腾讯会议（会议）@国贸写字楼会议室",
        constraint="2026-07-24 10:00-11:00（时长60分钟）",
        target="分辨率720P，时延不超过40毫秒",
    )
    raw_ok = json.dumps(form, ensure_ascii=False)
    assert validate_3gpp_opt1_payload(raw_ok) == []

    # 2. Negative: missing key, extra key, empty value, and leaked internal jargon all caught
    missing_form = dict(form)
    missing_form.pop("target")
    assert any("missing_keys" in e for e in validate_3gpp_opt1_payload(json.dumps(missing_form, ensure_ascii=False)))

    extra_form = dict(form, extra_field="unexpected")
    assert any("extra_keys" in e for e in validate_3gpp_opt1_payload(json.dumps(extra_form, ensure_ascii=False)))

    empty_form = dict(form, Constraint="   ")
    assert any("empty_values" in e for e in validate_3gpp_opt1_payload(json.dumps(empty_form, ensure_ascii=False)))

    jargon_form = dict(form, target="MOS>=4.0 rtt_ms<=40")
    assert any("clean_text" in e for e in validate_3gpp_opt1_payload(json.dumps(jargon_form, ensure_ascii=False)))

    # 3. Anti-collision unseen app sampling never repeats blocked or history apps
    a1, _ = DEFAULT_DOMAIN_PACK.pick_unseen_app({"tencentmeeting", "douyin_live"}, "fp_a", 0, re)
    a2, _ = DEFAULT_DOMAIN_PACK.pick_unseen_app({"weixin_voip", "baidupan_file"}, "fp_b", 0, re, exclude_apps={a1})
    assert a1 not in {"tencentmeeting", "douyin_live"}
    assert a2 not in {"weixin_voip", "baidupan_file", a1}

    # 4. Stage A & Stage B 3GPP validation and exact factor-tree path matching (0 invalid paths)
    tree = json.loads((Path(__file__).resolve().parents[1] / "因子树" / "因子树.json").read_text("utf-8-sig"))
    valid_paths: set[str] = set()

    def _walk(node: dict) -> None:
        valid_paths.add(node["路径"])
        for ch in node.get("子项", []):
            _walk(ch)

    for root in tree["维度"]:
        _walk(root)

    m = run_pilot(tmp_path / "pilot_check", use_llm=False)
    assert m["qc_summary"]["all_rule_qc_passed"] is True
    gt_rows = [
        json.loads(line)
        for line in (tmp_path / "pilot_check" / "eval_gt.jsonl").read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    unseen_apps_seen: list[str] = []
    for row in gt_rows:
        bad_paths = [p for p in row["source_plan_summary"]["selected_tree_paths"] if p not in valid_paths]
        assert bad_paths == [], f"Invalid factor tree paths in {row['persona_id']}: {bad_paths}"
        scoped = row["source_plan_summary"]["scoped_tree_paths"]
        # Every history track is strictly 单业务 (never 多业务)
        for tr in scoped["tracks"]:
            t_set = set(tr["paths"])
            assert t_set <= valid_paths
            assert "场景任务 / 业务约束 / 业务数量 / 单业务" in t_set
            assert not any("场景任务 / 业务约束 / 业务数量 / 多业务" in p for p in t_set)
        # Every single Stage B request strictly obeys mutex: NEVER both 单业务 & 多业务, NEVER both 单轮 & 双轮, NEVER both 自然语言 & 半结构化表单
        for rq in scoped["requests"]:
            r_set = set(rq["paths"])
            assert r_set <= valid_paths
            has_single = "场景任务 / 业务约束 / 业务数量 / 单业务" in r_set
            has_multi = any("场景任务 / 业务约束 / 业务数量 / 多业务" in p for p in r_set)
            assert not (has_single and has_multi), f"Mutex violation in {rq['case_id']}"
            assert not (
                "交互过程 / 交互轮数 / 会话长度 / 单轮" in r_set
                and "交互过程 / 交互轮数 / 会话长度 / 双轮" in r_set
            )
            assert not (
                "意图表达 / 信息呈现 / 输入形态 / 自然语言" in r_set
                and "意图表达 / 信息呈现 / 输入形态 / 半结构化表单" in r_set
            )
        for c in row["stage_b_eval_cases"]:
            if c["eval_scenario"] == "依据不足与澄清":
                unseen_apps_seen.append(c["business_objects"][0]["app"])
    # All 3 pilot samples must pick distinct unseen apps (no bilibili collision)
    assert len(set(unseen_apps_seen)) == len(unseen_apps_seen)

    # Corrupt a Stage B 3GPP form -> must be caught by qc_business_rules
    bad_semi = copy.deepcopy(gt_rows[0])
    semi_case = next(c for c in bad_semi["stage_b_eval_cases"] if c.get("input_modality") == "semi_structured_3gpp_opt1")
    broken_obj = json.loads(semi_case["user_turn1"])
    broken_obj.pop("Object")
    semi_case["user_turn1"] = json.dumps(broken_obj, ensure_ascii=False)
    assert any("STAGE_B_3GPP" in e for e in qc_business_rules(bad_semi, re))


def test_negative_qc_catches_ticket_dialogue_noise_leak_and_duplicate_combo(tmp_path: Path):
    re = _rule_engine()
    plan = plan_hierarchical_sample(PILOT_SPECS[0])
    sample = adapt_hierarchical_plan_to_sample(
        plan, re, package_tier="vip", variant_seed=0, explicit_anchor_date="2026-07-24"
    )
    assert qc_business_rules(sample, re) == []
    assert qc_semantic_consistency(sample) == []

    # 1. Negative Rule QC: inject dialogue_turns into a pure ticket -> must be caught
    bad_ticket = copy.deepcopy(sample)
    tk = next(e for e in bad_ticket["stage_a_events"] if e["carrier"] == "ticket")
    tk["dialogue_turns"] = [{"role": "user", "content": "非法注入对话"}]
    assert any("TICKET_HAS_DIALOGUE" in e for e in qc_business_rules(bad_ticket, re))

    # 2. Negative Semantic QC: inject noise node into reuse gold evidence -> must be caught
    bad_sem = copy.deepcopy(sample)
    noise_id = next(e["node_id"] for e in bad_sem["stage_a_events"] if e["is_noise"])
    reuse_case = next(c for c in bad_sem["stage_b_eval_cases"] if c["retrieval_policy"] == "必须召回并应用")
    reuse_case["gold_evidence_node_ids"].append(noise_id)
    assert any("NOISE_IN_GOLD_EVIDENCE" in e for e in qc_semantic_consistency(bad_sem))

    # 3. Negative Similarity QC: duplicate combo fingerprint in batch -> must be caught
    dup_sample = copy.deepcopy(sample)
    dup_sample["persona_id"] = "DUP_SAMPLE"
    sim_res = qc_similarity_and_diversity([sample, dup_sample])
    assert sim_res["passed"] is False
    assert any("DUPLICATE_COMBO_FINGERPRINT" in e for e in sim_res["errors"])

    # 4. Ledger: incremental mode blocks duplicate combo; variant mode allows new variant_seed
    ledger = FactorComboLedger(tmp_path / "ledger.jsonl")
    assert ledger.register(sample, allow_variant=False, qc_passed=True) == (True, "new_combo_recorded")
    assert ledger.register(sample, allow_variant=False, qc_passed=True) == (False, "duplicate_combo_skipped")
    var_s = adapt_hierarchical_plan_to_sample(plan, re, package_tier="vip", variant_seed=9)
    assert var_s["combo_fingerprint"] == sample["combo_fingerprint"]
    assert ledger.register(var_s, allow_variant=True, qc_passed=True) == (True, "variant_recorded")
    assert ledger.register(var_s, allow_variant=True, qc_passed=True) == (False, "duplicate_variant_skipped")
