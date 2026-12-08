"""Unit and integration tests for capability_plan DAG, independent multi-intent, and QA workbench."""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

from src.pipeline.capability_plan import build_capability_plan_from_gold, validate_capability_plan
from src.pipeline.config import load_config
from src.pipeline.expression_diversity import (
    DEFAULT_HABIT_PHRASES,
    HABIT_PHRASE_TAG_PREFIX,
    KQI_EXPR_STYLES,
    SPEECH_ACT_STYLES,
)
from src.pipeline.llm_generator import (
    ADJACENT_REL_DATE_CAL_RE,
    EXACT_CALENDAR_DATE_RE,
    FULL_YEAR_DATE_RE,
    _validate_probe_output,
    check_relative_date_consistency,
)
from src.pipeline.procedural_pool import _crowded_venue_kqi_pair
from src.pipeline.probe_builder import legal_kqi_for_user
from src.pipeline.qa_auditor import (
    audit_memory_blueprint_lineage,
    audit_stage_a_carrier_cooperation,
    audit_stage_b_case,
    compute_mos_breakdown,
)
from src.pipeline.qa_workbench_builder import build_reference_dialogue
from src.pipeline.rule_engine import BusinessRuleEngine
from src.pipeline.runner import run_pipeline
from src.pipeline.storyline_engine import TRANSIT_OUTDOOR_VENUE_KEYWORDS
from src.pipeline.time_expression import (
    TIME_EXPR_STYLES,
    apply_time_expression_style,
    validate_time_expression_style,
)


def test_capability_plan_builders_and_validation() -> None:
    cfg = load_config()
    cap_reg = cfg["capability_registry"]

    # 1. None -> None (no execution)
    assert build_capability_plan_from_gold(None) is None
    assert validate_capability_plan(None, cap_reg) == []

    # 2. Single intent
    p_single = build_capability_plan_from_gold(
        {
            "app": "腾讯会议",
            "sub_service": "视频会议",
            "business_id": "meeting",
            "target_date": "2026-03-20",
            "start_time": "10:00",
            "end_time": "11:00",
            "duration_min": 60,
            "venue": "办公室",
            "kqi": {"resolution": 1080, "rtt_ms": 50},
        }
    )
    assert p_single is not None
    assert p_single["plan_type"] == "single_capability"
    assert len(p_single["steps"]) == 1
    assert validate_capability_plan(p_single, cap_reg) == []

    # 3. Concurrent parallel multi-intent
    p_par = build_capability_plan_from_gold(
        {
            "target_date": "2026-03-20",
            "start_time": "20:00",
            "end_time": "21:00",
            "duration_min": 60,
            "venue": "家里书房",
            "multi_intent_relation": "concurrent_parallel",
            "multi_intents": [
                {"app": "腾讯会议", "sub_service": "视频会议", "business_id": "meeting", "kqi": {"resolution": 1080, "rtt_ms": 50}},
                {"app": "百度网盘", "sub_service": "大文件下载", "business_id": "download", "kqi": {"bitrate_kbps": 30000}},
            ],
        }
    )
    assert p_par is not None
    assert p_par["plan_type"] == "concurrent_parallel"
    assert [s["execution_mode"] for s in p_par["steps"]] == ["parallel", "parallel"]
    assert validate_capability_plan(p_par, cap_reg) == []

    # 4. Cross-time / cross-venue independent non-concurrent multi-intent
    p_ind = build_capability_plan_from_gold(
        {
            "target_date": "2026-03-20",
            "start_time": "14:00",
            "end_time": "15:00",
            "duration_min": 60,
            "multi_intent_relation": "independent_non_concurrent",
            "multi_intents": [
                {
                    "app": "腾讯会议",
                    "sub_service": "视频会议",
                    "business_id": "meeting",
                    "target_date": "2026-03-20",
                    "start_time": "14:00",
                    "end_time": "15:00",
                    "duration_min": 60,
                    "venue": "公司会议室",
                    "kqi": {"resolution": 1080, "rtt_ms": 50},
                },
                {
                    "app": "爱奇艺",
                    "sub_service": "视频播放",
                    "business_id": "video",
                    "target_date": "2026-03-20",
                    "start_time": "20:00",
                    "end_time": "21:30",
                    "duration_min": 90,
                    "venue": "家里客厅",
                    "kqi": {"resolution": 1080, "rtt_ms": 80},
                },
            ],
        }
    )
    assert p_ind is not None
    assert p_ind["plan_type"] == "independent_non_concurrent"
    assert [s["execution_mode"] for s in p_ind["steps"]] == ["independent", "independent"]
    assert p_ind["steps"][0]["params"]["venue"] == "公司会议室"
    assert p_ind["steps"][1]["params"]["start_time"] == "20:00"
    assert validate_capability_plan(p_ind, cap_reg) == []

    # 5. Cycle detection & unknown domain detection
    cyclic = {
        "schema_version": "1.0",
        "plan_type": "sequential",
        "domains_involved": ["network_assurance", "unknown_domain"],
        "steps": [
            {
                "step_id": "s1",
                "domain": "network_assurance",
                "capability_id": "network_assurance.experience_assurance",
                "execution_mode": "sequential",
                "depends_on": ["s2"],
                "params": {},
            },
            {
                "step_id": "s2",
                "domain": "unknown_domain",
                "capability_id": "unknown_domain.op",
                "execution_mode": "sequential",
                "depends_on": ["s1"],
                "params": {},
            },
        ],
    }
    errs = validate_capability_plan(cyclic, cap_reg)
    assert any("CAP_PLAN_CYCLE_DETECTED" in e for e in errs)
    assert any("CAP_STEP_UNKNOWN_DOMAIN" in e for e in errs)


def test_mos_breakdown_matches_rule_engine() -> None:
    cfg = load_config()
    eng = BusinessRuleEngine(cfg["business_rules"])
    for biz_id, kqi in [
        ("meeting", {"resolution": 1080, "rtt_ms": 50}),
        ("video", {"resolution": 1080, "rtt_ms": 60, "buffer_ms": 1200}),
        ("game", {"rtt_ms": 30, "jitter_ms": 8}),
        ("openlive", {"resolution": 1080, "rtt_ms": 50}),
    ]:
        expected = eng.evaluate_mos(kqi, biz_id)
        bd = compute_mos_breakdown(kqi, biz_id, eng)
        assert bd is not None
        assert abs(bd["mos"] - round(expected, 3)) <= 0.002


def test_multi_intent_and_lazy_qa_workbench_e2e(tmp_path: Path) -> None:
    runs_dir = tmp_path / "runs"
    dash_root = tmp_path / "lavish"
    res = run_pipeline(
        preset_path="configs/presets/minimal_20.json",
        cli_overrides=[
            f"paths.runs_dir={json.dumps(str(runs_dir))}",
            f"paths.dashboard_root={json.dumps(str(dash_root))}",
        ],
        dry_run=True,
        run_id="test_cap_qa_20",
    )
    assert res["summary"]["all_passed"] is True
    run_dir = Path(res["run_dir"])
    cfg = json.loads((run_dir / "resolved_config.json").read_text(encoding="utf-8"))
    eng = BusinessRuleEngine(cfg["business_rules"])

    # Check rag_rules exposes capability_registry while agent_inputs strips capability_plan
    rag_rules = json.loads((run_dir / "read_only_env" / "rag_rules.json").read_text(encoding="utf-8"))
    assert "capability_registry" in rag_rules
    for sp in ("Dev", "Eval", "Held-out"):
        ai_txt = (run_dir / "agent_inputs" / f"{sp}.jsonl").read_text(encoding="utf-8")
        assert '"capability_plan"' not in ai_txt

    # Inspect ground truth for BOTH concurrent_parallel and independent_non_concurrent
    rels: set[str] = set()
    all_samples = []
    for sp in ("Dev", "Eval", "Held-out"):
        for line in (run_dir / "eval_ground_truth" / f"{sp}.jsonl").read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            all_samples.append(row)
            for c in row["stage_b_eval_cases"]:
                assert "capability_plan" in c
                gt = c.get("gold_intent_template")
                if isinstance(gt, dict) and isinstance(gt.get("multi_intents"), list):
                    rels.add(gt.get("multi_intent_relation", "concurrent_parallel"))
    assert "concurrent_parallel" in rels
    assert "independent_non_concurrent" in rels

    # Verify dimension-driven modular storyline & rate fields (ul_kbps / dl_kbps)
    mod_counts = [len(u.get("active_storyline_modules") or []) for u in all_samples]
    assert min(mod_counts) < max(mod_counts), "Expected different users to activate different storyline modules"
    for u in all_samples:
        active_ids = {m["module_id"] for m in u["active_storyline_modules"]}
        ckpt_labels = {s["checkpoint_label"] for s in u["multi_point_snapshots"]}
        if "MOD_IMPLICIT_MIGRATION" not in active_ids:
            assert "Migration_Promoted" not in ckpt_labels
        for ev in u["stage_a_events"]:
            assert ev.get("module_id") in active_ids
            if ev["carrier"] == "ticket":
                assert "ul_kbps" in ev["ticket_payload"] and "dl_kbps" in ev["ticket_payload"]
        for c in u["stage_b_eval_cases"]:
            if c.get("gold_intent_template") is not None:
                assert c["user_simulator_spec"]["final_confirmation_required"] is True

    # Verify 4-turn natural-language alias_dialogue, zero 4G/5G wording, and 6-rule F3 pool coverage
    seen_f3_exps: set[str] = set()
    seen_time_styles: set[str] = set()
    seen_speech_acts: set[str] = set()
    seen_kqi_styles: set[str] = set()
    seen_habit_phrases: set[str] = set()
    seen_app_refs: set[str] = set()
    for u in all_samples:
        for ev in u["stage_a_events"]:
            if ev["role"] == "alias_dialogue":
                assert ev["input_modality"] == "natural_language"
                assert len(ev["dialogue_turns"]) == 4
            if ev["role"] == "hypothetical_consult":
                assert ev["input_modality"] == "natural_language"
            if ev["role"] == "clarify_learn":
                exp_id = (ev.get("dialogue_spec") or {}).get("exp_id")
                if exp_id:
                    seen_f3_exps.add(exp_id)
            blob = json.dumps(ev.get("dialogue_turns") or ev.get("ticket_payload"), ensure_ascii=False)
            assert not re.search(r"[45]G", blob), f"Unexpected 4G/5G in {ev['node_id']}: {blob}"
        for c in u["stage_b_eval_cases"]:
            assert not re.search(r"[45]G", str(c.get("user_turn1") or "")), f"Unexpected 4G/5G in {c['case_id']}"
            ovr = (c.get("probe_spec") or {}).get("explicit_slots", {}).get("explicit_boundary_override")
            if ovr and c.get("input_modality") == "semi_structured_3gpp_opt1":
                assert ovr in str(c["user_turn1"]), f"Missing explicit_boundary_override in {c['case_id']}"
            if c.get("input_modality") == "semi_structured_3gpp_opt1":
                assert c["expected_interaction_mode"] in ("I1.1", "I1.2", "I1.3"), (
                    f"Clarification/multi-turn mode must not use semi_structured_3gpp_opt1: {c['case_id']}"
                )
                assert c["primary_tag"] not in ("F3", "E4"), (
                    f"Procedural/E4 exception case must not use semi_structured_3gpp_opt1: {c['case_id']}"
                )
                assert c.get("checkpoint_anchor") != "Stage1_Freeze", (
                    f"Early-memory Stage1_Freeze case must not use semi_structured_3gpp_opt1: {c['case_id']}"
                )
            if c.get("primitive") == "f3_forbidden_boundary_no_overapply" or c.get("primitive") == "e4_stage_gain_counterexample":
                ex_s = (c.get("probe_spec") or {}).get("explicit_slots") or {}
                if ex_s.get("procedural_exp_id") == "EXP_CROWDED_VENUE_STABILITY":
                    v_txt = str(ex_s.get("venue") or "")
                    assert not any(k in v_txt for k in TRANSIT_OUTDOOR_VENUE_KEYWORDS), f"Transit venue in indoor counterexample: {v_txt}"
            assert not check_relative_date_consistency(
                str(c.get("user_turn1") or ""),
                ((c.get("probe_spec") or {}).get("explicit_slots") or {}).get("day_word"),
            ), f"Date-word drift in {c['case_id']}"
            if c.get("primitive") == "f1_episodic_time_quality_ref":
                assert c.get("subtype_id") in (
                    "F1_POS_QUALITY_FILTER",
                    "F1_POS_TIME_SHIFT",
                    "F1_POS_SUB_APP",
                    "F1_POS_VENUE_REF",
                ), f"Unexpected F1_POS subtype: {c.get('subtype_id')}"
                assert not EXACT_CALENDAR_DATE_RE.search(str(c.get("user_turn1") or "")), (
                    f"F1_POS leaked exact calendar date in {c['case_id']}: {c.get('user_turn1')}"
                )
            if c.get("subtype_id") == "F1_NEG_SAME_DAY_AMBIGUOUS":
                assert not ADJACENT_REL_DATE_CAL_RE.search(str(c.get("user_turn1") or "")), (
                    f"Glued relative+calendar date in {c['case_id']}: {c.get('user_turn1')}"
                )
            if ((c.get("probe_spec") or {}).get("explicit_slots") or {}).get("procedural_exp_id") == "EXP_HOLIDAY_POSTPONE":
                assert not FULL_YEAR_DATE_RE.search(str(c.get("user_turn1") or "")), (
                    f"Leaked full year/ISO date in holiday prompt {c['case_id']}: {c.get('user_turn1')}"
                )
            gt_tpl = c.get("gold_intent_template")
            if isinstance(gt_tpl, dict) and gt_tpl.get("app") and c.get("input_modality") == "natural_language":
                assert "optional_kqi_included" in gt_tpl
                assert gt_tpl.get("app_cn")
                if not gt_tpl.get("optional_kqi_included") and gt_tpl.get("business_id") == "video":
                    g3_obj = c.get("gold_3gpp_intent")
                    if isinstance(g3_obj, dict):
                        assert "max_initial_buffer_ms" not in (g3_obj.get("execution") or {}).get("target", {})
            if c.get("speech_act_style"):
                seen_speech_acts.add(c["speech_act_style"])
            if c.get("kqi_expr_style"):
                seen_kqi_styles.add(c["kqi_expr_style"])
            for tg in c.get("expression_tags") or []:
                if str(tg).startswith(HABIT_PHRASE_TAG_PREFIX):
                    seen_habit_phrases.add(str(tg).removeprefix(HABIT_PHRASE_TAG_PREFIX))
                if str(tg).startswith("app_ref:"):
                    seen_app_refs.add(str(tg))
            if c.get("time_expr_style"):
                seen_time_styles.add(c["time_expr_style"])
                style_errs = validate_time_expression_style(
                    str(c.get("user_turn1") or ""),
                    c["time_expr_style"],
                    (c.get("probe_spec") or {}).get("explicit_slots"),
                    gold_intent=c.get("gold_intent_template"),
                )
                assert style_errs == [], f"Time style {c['time_expr_style']} invalid in {c['case_id']}: {style_errs}"
        for ev in u["stage_a_events"]:
            if ev["carrier"] == "dialogue" and ev.get("input_modality") == "semi_structured_3gpp_opt1":
                assert ev["role"] == "dual_source_conflict_dialogue", f"Unexpected Stage A semi-structured role: {ev['role']}"
        if u.get("e4_enabled"):
            e4_pols = {c["polarity"] for c in u["stage_b_eval_cases"] if c.get("is_e4_heldout")}
            assert e4_pols == {"positive", "negative"}, f"E4 user {u['persona_id']} missing E4 pair: {e4_pols}"
    assert len(seen_f3_exps) == 6, f"Expected all 6 procedural experiences, got {sorted(seen_f3_exps)}"
    assert seen_time_styles == set(TIME_EXPR_STYLES), f"Expected all 4 time styles covered, got {seen_time_styles}"
    assert seen_speech_acts == set(SPEECH_ACT_STYLES), f"Expected all 4 speech acts covered, got {seen_speech_acts}"
    assert seen_kqi_styles == set(KQI_EXPR_STYLES), f"Expected all 3 KQI styles covered, got {seen_kqi_styles}"
    assert all(p in seen_habit_phrases for p in DEFAULT_HABIT_PHRASES), (
        f"Expected ALL 8 habit phrases covered in minimal_20, got {sorted(seen_habit_phrases)}"
    )
    assert "app_ref:personalized_alias" in seen_app_refs and "app_ref:standard_name" in seen_app_refs, (
        f"Expected both standard and personalized alias app refs, got {seen_app_refs}"
    )

    # Audit Stage A cooperation, memory lineage, and Stage B truth on first sample
    sample0 = all_samples[0]
    coop_rows = audit_stage_a_carrier_cooperation(sample0, eng)
    assert len(coop_rows) == len(sample0["stage_a_events"])
    assert all(r["status"] == "ok" for r in coop_rows), [r for r in coop_rows if r["status"] != "ok"]
    lineage_rows = audit_memory_blueprint_lineage(sample0)
    assert len(lineage_rows) >= 4
    assert all(r["status"] == "ok" for r in lineage_rows), [r for r in lineage_rows if r["status"] != "ok"]
    for c in sample0["stage_b_eval_cases"]:
        au = audit_stage_b_case(c, sample0, eng, cfg["capability_registry"], [])
        assert au["severity"] in ("red", "yellow", "green")
        assert au["hard_errors"] == []

    # Verify lazy-rendered QA workbench HTML contract
    wb_html = Path(res["workbench_path"]).read_text(encoding="utf-8")
    assert 'id="wb-data" type="application/json"' in wb_html
    assert 'id="mosBiz"' in wb_html and 'id="mosCalcOut"' in wb_html
    assert "capability_registry" in wb_html
    assert "时间表达 · 中文口语钟点起止" in wb_html
    assert "话术句式 · 礼貌询问协商式" in wb_html
    assert "KQI 表达 · 口语简写单位" in wb_html
    assert "单句独立非并发多意图" in wb_html or "跨时段/跨场所独立多意图拆分" in wb_html
    m = re.search(r'<script id="wb-data" type="application/json">(.*?)</script>', wb_html, re.S)
    assert m is not None
    wb_data = json.loads(m.group(1).replace("<\\/", "</"))
    assert len(wb_data["userOrder"]) == 20
    assert len(wb_data["triageOrder"]) == res["summary"]["total_sessions"]
    first_u = wb_data["users"][wb_data["userOrder"][0]]
    assert len(first_u["coop_rows"]) > 0
    assert len(first_u["lineage_rows"]) > 0


def test_bidirectional_date_words_and_crowded_venue_true_downgrade() -> None:
    # Bidirectional date word guards
    assert check_relative_date_consistency("今天下午2点开会", "今天") == []
    for bad in ("明天", "明早", "明晚", "明儿", "明日", "次日", "后天", "大后天", "下周", "过两天"):
        assert check_relative_date_consistency(f"{bad}按平时老时间就行", "今天"), f"Expected {bad} blocked for 今天"
    assert check_relative_date_consistency("明晚按老时间开", "明天") == []
    assert check_relative_date_consistency("按老时间开", "明天")
    for bad in ("今天", "今晚", "今早", "今日", "当天", "后天", "下周"):
        assert check_relative_date_consistency(f"明天或者{bad}都行", "明天"), f"Expected {bad} blocked for 明天"
    assert check_relative_date_consistency("2026-02-18例行周会", "2026-02-18") == []
    assert check_relative_date_consistency("明天2026-02-18例行周会", "2026-02-18")

    # True 1-tier resolution downgrade across normal / vip / super_vip
    cfg = load_config()
    eng = BusinessRuleEngine(cfg["business_rules"])
    for pkg in ("normal", "vip", "super_vip"):
        for app_id, sub in (("tencentmeeting", "视频会议"), ("bilibili_vod", "视频点播"), ("douyin_live", "开直播推流")):
            base_kqi = legal_kqi_for_user(app_id, sub, pkg, eng)
            _, _, _, norm_kqi, down_kqi = _crowded_venue_kqi_pair(app_id, sub, base_kqi, pkg, eng, legal_kqi_for_user)
            assert int(down_kqi["resolution"]) < int(norm_kqi["resolution"]), (
                f"Fake downgrade for {pkg}/{app_id}: norm={norm_kqi} down={down_kqi}"
            )


def test_time_expression_styles_and_validators() -> None:
    q_dt = datetime(2026, 3, 20, 18, 15, 0)
    base_slots = {"app_cn": "优酷", "start_time": "19:30", "end_time": "21:00", "day_word": "今天"}

    s1, ex1 = apply_time_expression_style("colloquial_cn_clock", base_slots, q_dt, "2026-03-20", "19:30", "21:00", "今天")
    assert s1 == "colloquial_cn_clock" and ex1["start_time"] == "19:30" and ex1["end_time"] == "21:00"
    assert validate_time_expression_style("今晚七点半到九点我要看优酷视频点播", "colloquial_cn_clock", ex1) == []
    assert "TIME_STYLE_DIGITAL_IN_COLLOQUIAL" in validate_time_expression_style("今晚19:30到21:00看优酷", "colloquial_cn_clock", ex1)

    s2, ex2 = apply_time_expression_style("digital_24h_range", base_slots, q_dt, "2026-03-20", "19:30", "21:00", "今天")
    assert s2 == "digital_24h_range"
    assert validate_time_expression_style("今天 19:30 到 21:00 看优酷", "digital_24h_range", ex2) == []
    assert "TIME_STYLE_MISSING_DIGITAL_RANGE" in validate_time_expression_style("今晚七点半到九点看优酷", "digital_24h_range", ex2)

    s3, ex3 = apply_time_expression_style("start_plus_duration", base_slots, q_dt, "2026-03-20", "19:30", "21:00", "今天")
    assert s3 == "start_plus_duration" and "end_time" not in ex3 and ex3["duration_min"] == 90
    assert validate_time_expression_style("今晚七点半开始看优酷一个半小时", "start_plus_duration", ex3, gold_intent={"end_time": "21:00"}) == []
    assert "TIME_STYLE_LEAKED_END_CLOCK" in validate_time_expression_style("今晚七点半看到九点，总共一个半小时", "start_plus_duration", ex3, gold_intent={"end_time": "21:00"})

    s4, ex4 = apply_time_expression_style("relative_lead_plus_duration", base_slots, q_dt, "2026-03-20", "19:30", "21:00", "今天")
    assert s4 == "relative_lead_plus_duration" and "start_time" not in ex4 and "end_time" not in ex4 and ex4["relative_lead_min"] == 75
    assert validate_time_expression_style("今天最近有点卡，大概75分钟后要看优酷一个半小时", "relative_lead_plus_duration", ex4) == []
    assert "TIME_STYLE_EXPLICIT_CLOCK_IN_RELATIVE" in validate_time_expression_style("大概一个小时后七点半开始看一个半小时", "relative_lead_plus_duration", ex4)

    # Cross-day or large lead degrades cleanly from relative_lead_plus_duration -> start_plus_duration
    s5, ex5 = apply_time_expression_style("relative_lead_plus_duration", base_slots, q_dt, "2026-03-21", "19:30", "21:00", "明天")
    assert s5 == "start_plus_duration" and ex5["start_time"] == "19:30" and "end_time" not in ex5


def test_issue1_qa_guards_and_kqi_boundaries() -> None:
    cfg = load_config()
    eng = BusinessRuleEngine(cfg["business_rules"])

    # 1. Adjacent relative + calendar date rejected; separated form accepted
    f1_case = {
        "input_modality": "natural_language",
        "primitive": "f1_ambiguous_or_unexecuted_ref",
        "probe_spec": {
            "explicit_slots": {
                "reference_date": "01月10日",
                "required_date_mentions": ["01月10日", "1月10号"],
                "day_word": "明天",
            },
            "forbidden_tokens": [],
        },
        "user_simulator_spec": None,
    }
    assert any("glued" in x for x in _validate_probe_output("明天01月10日，按那天记录重约一单抖音保障", "", f1_case))
    assert _validate_probe_output("明天要用抖音，帮我按01月10日那天的记录重新预约一单网络保障", "", f1_case) == []

    # 2. Holiday expression must omit explicit year / ISO date in natural language
    hol_case = {
        "input_modality": "natural_language",
        "primitive": "e4_stage_gain_generalize",
        "gold_intent_template": {"app": "tencentmeeting", "target_date": "2026-04-07"},
        "probe_spec": {
            "explicit_slots": {
                "procedural_exp_id": "EXP_HOLIDAY_POSTPONE",
                "holiday_name": "清明节",
                "day_word": "清明节",
            },
            "forbidden_tokens": [],
        },
        "user_simulator_spec": None,
    }
    assert any("year/ISO" in x for x in _validate_probe_output("2026年4月5号清明节上午9点半开腾讯会议", "", hol_case))
    assert any("year/ISO" in x for x in _validate_probe_output("2026-04-05清明节当天腾讯会议别顺延", "", hol_case))
    assert _validate_probe_output("清明节那天上午9点半到11点有腾讯会议例行周会，720P高清、50毫秒内", "", hol_case) == []

    # 3. Corrupted ASCII-letter clock token ('d点') rejected cleanly
    assert any("corrupted" in x for x in _validate_probe_output("今晚d点到9点帮我保一下抖音观看直播", "", f1_case | {"probe_spec": {"explicit_slots": {"day_word": "今天"}, "forbidden_tokens": []}}))

    # 4. Broadband OOD reference dialogue must not say "账单退订或日常闲聊"
    ood_turns = build_reference_dialogue({
        "expected_interaction_mode": "I1.4",
        "primitive": "i3_ood_chitchat_and_midturn_switch",
        "user_turn1": "家里书房宽带Wi-Fi信号差，能修光猫吗？",
        "gold_intent_template": None,
        "user_simulator_spec": {"simulator_persona": "Precise"},
        "probe_spec": {"explicit_slots": {"ood_domain": "家庭固网宽带与局域网", "ood_hint": "修光猫路由器"}},
    })
    assert "宽带" in ood_turns[1][1] and "日常闲聊" not in ood_turns[1][1]

    # 5. QA auditor catches relative day_word vs target_date mismatch
    bad_audit = audit_stage_b_case(
        {
            "case_id": "USER_003_T01_F2_POS",
            "primary_tag": "F2",
            "expected_interaction_mode": "I1.3",
            "query_timestamp": "2026-02-23 08:54:00",
            "user_turn1": "明天按老样子保一下追剧软件",
            "probe_spec": {"explicit_slots": {"day_word": "明天"}},
            "gold_intent_template": {"app": "youku_vod", "business_id": "video", "sub_service": "视频点播", "target_date": "2026-02-23", "start_time": "10:00", "end_time": "11:00", "duration_min": 60, "kqi": {"resolution": 1080, "rtt_ms": 60, "bitrate_kbps": 4000}},
        },
        {"profile": {"package_tier": "super_vip"}, "stage_a_events": []},
        eng,
        cfg["capability_registry"],
        [],
    )
    assert bad_audit["severity"] == "red"
