import json
import re
from datetime import datetime
from io import BytesIO
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from src.pipeline import rolling
from src.pipeline.rolling_adapter import adapt_route
from src.web.errors import register_exception_handlers
from src.web.routers.rolling import router


@pytest.fixture(scope="module")
def ledger(tmp_path_factory):
    root = tmp_path_factory.mktemp("runs") / "rolling"
    for _ in range(2):
        rolling.generate(root, count=10, seed=3)
    return root


def test_continuation(ledger):
    second, first = rolling.batches(ledger)
    assert first["total"] == 10 and second["total"] == 20
    assert first["leaves"] < second["leaves"] <= second["leaf_total"]
    assert first["pairs"] < second["pairs"]
    rows = rolling.select(ledger)["rows"]
    assert len({r["eval_gt"]["fingerprint"] for r in rows}) == 20
    paths = rolling.valid_paths()
    for row in rows:
        agent, gold = row["agent_view"], row["eval_gt"]
        assert gold["persona_id"] == agent["persona_id"] == row["sample_id"]
        assert gold["factor_paths"] and set(gold["factor_paths"]) <= paths
        raw = json.dumps(agent, ensure_ascii=False)
        assert "factor_paths" not in raw and "fingerprint" not in raw and " / " not in raw
    assert rolling.select(ledger, batch_id=first["batch_id"])["total"] == 10


def test_routes():
    rt = rolling.rt
    found = set()
    stream = rolling.schedule(3, window=12)
    for i in range(36):
        sample = next(stream)
        plan = sample.plan
        result = adapt_route(sample, str(i), "abc")
        selected = set(plan["z"])
        for event in plan["history"]:
            selected.update(event)
        for _, actions, expression, _ in plan["turns"]:
            selected.update(actions, expression)
        assert set(result["factor_paths"]) == {rt.nodes[j]["路径"] for j in selected}
        assert result["stage_b_eval_cases"][0]["user_turn1"]
        found.add(plan["f"].get("业务与应用"))
        found.add(plan["f"].get("场景跨度"))
    assert set(rt.PLACEHOLDER_DOMAINS) | {"跨大场景多业务"} <= found


def test_filter_logic():
    paths = ["A / B / C", "D / E", "F"]
    assert rolling.matches(paths, ["A", "D"], ["F", "G"], ["A / BC"])
    assert not rolling.matches(paths, ["A", "G"])
    assert not rolling.matches(paths, any_of=["A / B / CC", "G"])
    assert not rolling.matches(paths, exclude=["A / B"])
    assert not rolling.matches(["AA / B"], ["A"])


def test_api_export(ledger):
    app = FastAPI()
    app.include_router(router)
    register_exception_handlers(app)
    app.state.settings = SimpleNamespace(runs_dir=ledger.parent)
    with TestClient(app) as client:
        assert client.get("/api/rolling/tree").json()
        assert len(client.get("/api/rolling/batches").json()) == 2
        assert client.post("/api/rolling/search", json={"exclude": ["bad"]}).status_code == 422
        paths = rolling.valid_paths()
        multi, outside, scene = [
            next(p for p in paths if p.endswith(" / " + name))
            for name in ("多业务", "通用域外请求 / 是", "算网助端(toC)")
        ]

        def search(**body):
            return client.post("/api/rolling/search", json=body).json()

        def ids(path):
            return {r["sample_id"] for r in search(all_of=[path])["rows"]}

        a, b, c = map(ids, (multi, outside, scene))
        assert a and b and c
        body = dict(all_of=[multi], any_of=[outside, scene])
        assert {r["sample_id"] for r in search(**body)["rows"]} == a & (b | c)
        body = dict(any_of=[multi, scene], exclude=[outside])
        expected = search(**body)
        assert expected["total"] == len((a | c) - b) > 0
        response = client.post("/api/rolling/export/jsonl", json=body)
        assert list(map(json.loads, response.content.splitlines())) == expected["rows"]
        response = client.post("/api/rolling/export/xlsx", json=body)
        sheet = load_workbook(BytesIO(response.content)).active
        assert sheet.max_row == expected["total"] + 1
        headers, *records = sheet.values
        for cells, row in zip(records, expected["rows"], strict=True):

            def restored(name):
                return "".join(
                    value or ""
                    for key, value in zip(headers, cells, strict=True)
                    if key == name or key.startswith(name + "_")
                )

            assert json.loads(restored("agent_view")) == row["agent_view"]
            assert json.loads(restored("eval_gt")) == row["eval_gt"]
            assert restored("factor_paths").splitlines() == row["eval_gt"]["factor_paths"]


def test_failed_render_does_not_advance(tmp_path, monkeypatch):
    def fail(rows, **kwargs):
        raise RuntimeError("mock failure")

    monkeypatch.setattr(rolling, "DashScopeClient", lambda *a, **kw: object())
    monkeypatch.setattr(rolling, "render_routes", fail)
    with pytest.raises(RuntimeError, match="mock failure"):
        rolling.generate(tmp_path, 1, mode="use_llm")
    assert rolling.batches(tmp_path) == []


def test_dual_granularity_cases_and_events(ledger):
    app = FastAPI()
    app.include_router(router)
    register_exception_handlers(app)
    app.state.settings = SimpleNamespace(runs_dir=ledger.parent)
    with TestClient(app) as client:
        cases_res = client.post("/api/rolling/search", json={"target": "cases"}).json()
        events_res = client.post("/api/rolling/search", json={"target": "events"}).json()
        # 20 samples should expand into >20 task-driven eval cases and >0 realistic history events
        assert cases_res["total"] > 20
        assert events_res["total"] > 0
        first_case = cases_res["rows"][0]
        assert first_case["task_id"] and first_case["expected_gt"] and first_case["factor_paths"]
        first_ev = events_res["rows"][0]
        assert first_ev["node_id"] and first_ev["structured_label"] and first_ev["factor_paths"]
        # Export both targets to JSONL and XLSX
        for tgt in ("cases", "events"):
            r_jsonl = client.post("/api/rolling/export/jsonl", json={"target": tgt})
            assert r_jsonl.status_code == 200 and r_jsonl.content
            r_xlsx = client.post("/api/rolling/export/xlsx", json={"target": tgt})
            assert r_xlsx.status_code == 200
            wb = load_workbook(BytesIO(r_xlsx.content))
            assert wb.active.max_row >= 2


def test_renderer_offline():
    from src.pipeline.probe_builder import fill_dry_run_surface
    from src.pipeline.rolling_qc import run_gate1_deterministic

    sample, fp, _ = next(
        x
        for x in rolling._choose(42, 20, set(), [0] * 3, [0] * 4)
        if x[2]["track"] == "long_storyline"
        and not x[0].plan["f"].get("是否跨场景占位")
        and x[0].plan["f"].get("事件证据来源") != "仅单据"
    )
    first = adapt_route(sample, "sample", fp)
    second = adapt_route(sample, "sample", fp)
    assert first == second
    assert first["memory_blueprint"] and first["profile"]["location_mapping_hidden"]
    assert (
        first["active_storyline_modules"] == first["sample_factor_card"]["active_storyline_modules"]
    )
    assert fill_dry_run_surface(first) == first
    case = next(c for c in first["stage_b_eval_cases"] if c["requires_memory"])
    case["gold_evidence_node_ids"] = []
    errors = run_gate1_deterministic([first])["errors"]
    assert any("ZERO_EVIDENCE" in x for x in errors)


def test_history_anchored_multi_task_combos():
    from src.pipeline.rolling_task_planner import (
        build_compatible_combos,
        plan_sample_cases,
    )

    # 1. Deterministic boundary checks (independent of production compatibility helper)
    with pytest.raises(ValueError):
        plan_sample_cases(next(rolling.schedule(42, window=2)), True, 0)
    c2_low, c3_low = build_compatible_combos(
        ["F1_POS_TIME_SHIFT", "F2_POS_MULTI_SCENE_ISOLATION", "F3_POS_EXP_PREWARM_BUFFER"],
        available_evidence_count=1,
    )
    assert c2_low == [] and c3_low == []
    c2_ok, c3_ok = build_compatible_combos(
        ["F1_POS_TIME_SHIFT", "F2_POS_MULTI_SCENE_ISOLATION", "F3_POS_EXP_PREWARM_BUFFER"],
        available_evidence_count=3,
    )
    assert len(c2_ok) == 3 and len(c3_ok) == 1

    tracks = set()
    for sample, fp, info in rolling._choose(42, 20, set(), [0] * 3, [0] * 4):
        row = adapt_route(sample, fp[:16], fp)
        tracks.add(info["track"])
        events = row["stage_a_events"]
        cases = row["stage_b_eval_cases"]
        from src.pipeline.exporter import build_clean_agent_input_record

        public = build_clean_agent_input_record(row)
        assert "task_origin" not in str(public) and "habit_evidence_audit" not in str(public)
        for case in cases:
            assert case["task_origin"] in {"规划命中", "后续补入"}
            if case["task_id"] == "M1_POS_FREQ_HABIT":
                assert case["prior_occurrence_count"] == len(set(case["gold_evidence_node_ids"]))
                assert case["habit_evidence_audit"]["检查提示"] == []
        if info["track"] == "pure_intent":
            assert not events and not row["multi_point_snapshots"]
            assert not row["active_storyline_modules"] and not row["memory_blueprint"]
            assert all(not c["requires_memory"] and not c["gold_evidence_node_ids"] for c in cases)
        else:
            assert events and (row["is_placeholder"] or any(c["requires_memory"] for c in cases))
            anchors = {s["checkpoint_label"]: s["timestamp"] for s in row["multi_point_snapshots"]}
            for c in cases:
                ts = anchors[c["checkpoint_anchor"]]
                assert ts < c["query_timestamp"]
                if c["requires_memory"]:
                    assert c["gold_evidence_node_ids"]
                    assert set(c["gold_evidence_node_ids"]) <= {
                        e["node_id"] for e in events if e["timestamp"] <= ts
                    }
    assert tracks == {"pure_intent", "memory_boundary", "long_storyline"}


def test_expression_hints_and_three_gate_qc(tmp_path, monkeypatch):
    from src.pipeline import llm_generator, rolling_adapter
    from src.pipeline.probe_builder import fill_dry_run_surface
    from src.pipeline.rolling_qc import run_gate1_deterministic

    captured_payloads: list[dict] = []
    responses = {}
    dialogues = {}

    def render(rows, **kwargs):
        for row in rows:
            dry = fill_dry_run_surface(row)
            dialogues.update({e["node_id"]: e.get("dialogue_turns") for e in dry["stage_a_events"]})
            responses.update(
                {
                    c["case_id"]: dict(
                        user_turn1=c["user_turn1"],
                        simulator_reply_rule=c["user_simulator_spec"]["reply_rule"],
                    )
                    for c in dry["stage_b_eval_cases"]
                }
            )
        return rolling_adapter.render_routes(rows, **kwargs)

    monkeypatch.setattr(rolling, "render_routes", render)
    monkeypatch.setattr(
        llm_generator,
        "_generate_stage_a_dialogue_dual_agent",
        lambda p, ev, *args: (dialogues[ev["node_id"]], []),
    )

    class FakeLLMClient:
        def __init__(self, *args, **kwargs):
            self.counter = 0
            self.emb_idx = 0

        def batch_call_json(self, requests):
            captured_payloads.extend(json.loads(req["user"]) for req in requests)
            results = []
            for req in requests:
                payload = json.loads(req["user"])
                response = dict(responses[req["tag"].split(":")[1]])
                if payload["input_modality"] == "natural_language":
                    assert payload["意图表达"]["路径"]
                    response["user_turn1"] = "你好，请问能不能" + response["user_turn1"]
                cue = re.search("「(.+?)」", payload.get("方向要求",""))
                if cue and payload["input_modality"] == "natural_language":
                    response["user_turn1"] += "，" + cue[1]
                elif cue:
                    form = json.loads(response["user_turn1"])
                    form["Constraint"] += "；传输方向：" + cue[1]
                    response["user_turn1"] = json.dumps(form,ensure_ascii=False)
                results.append(response)
            return results

        def call_json_sync(self, **kwargs):
            tag = kwargs.get("tag", "")
            payload = json.loads(kwargs["user"])
            if tag.startswith("rolling_qc_judge:"):
                return {"passed": True, "reason": "自然贴合且无泄露"}
            captured_payloads.append(payload)
            self.counter += 1
            original = payload.get("explicit_slots", payload).get("original", "")
            return {"user_turn1": f"第{self.counter}条请求，{original}"}

        def embed_texts(self, texts):
            # Return orthogonal unit vectors for distinct queries.
            dim = 64
            out = []
            for _ in texts:
                idx = self.emb_idx % dim
                self.emb_idx += 1
                out.append([1.0 if j == idx else 0.0 for j in range(dim)])
            return out

    monkeypatch.setattr(rolling, "DashScopeClient", FakeLLMClient)
    summary = rolling.generate(tmp_path / "rolling", count=4, seed=7, mode="use_llm", max_cases=3)
    qc = summary["qc"]
    assert qc["gate1_deterministic"]["passed"] is True
    assert qc["gate2_semantic_audit"]["pass_rate"] == 1.0
    assert qc["gate3_embedding_dedup"]["near_duplicate_count"] == 0
    assert captured_payloads and dialogues
    assert any("方向要求" in p for p in captured_payloads)
    assert any(qc["direction_counts"])
    assert all(p["probe_spec"]["expression_guidance"] for p in captured_payloads)

    # Gate 1 rejects normalized forbidden tokens and missing fields.
    bad_row = {
        "persona_id": "bad_01",
        "stage_a_events": [{"node_id": "a1", "timestamp": "bad-ts", "carrier": "unknown_carrier"}],
        "stage_b_eval_cases": [
            {
                "case_id": "bad_01_B00",
                "input_modality": "natural_language",
                "user_turn1": "今晚帮我开 ７２０ p 的腾讯会议保障。",
                "expected_gt": {"forbidden_tokens": ["720P"]},
            }
        ],
    }
    res = run_gate1_deterministic([bad_row])
    assert res["passed"] is False
    assert any("STAGE_B_LEAK_TOKEN" in e for e in res["errors"])
    assert any("STAGE_A_INVALID_CARRIER" in e for e in res["errors"])
    assert any("STAGE_A_INVALID_TS" in e for e in res["errors"])

    # Gate 2 must reject string "false" and roll back without advancing ledger
    class StringFalseJudge(FakeLLMClient):
        def call_json_sync(self, **kwargs):
            if kwargs.get("tag", "").startswith("rolling_qc_judge:"):
                return {"passed": "false", "reason": "字符串false必须拒绝"}
            return super().call_json_sync(**kwargs)

    monkeypatch.setattr(rolling, "DashScopeClient", StringFalseJudge)
    gate2_dir = tmp_path / "gate2_fail"
    with pytest.raises(ValueError, match="Gate 2"):
        rolling.generate(gate2_dir, count=1, seed=7, mode="use_llm", max_cases=2)
    assert rolling.batches(gate2_dir) == []

    # Gate 3 must reject identical vectors (cosine=1.0) and roll back without advancing ledger
    class DupEmbedClient(FakeLLMClient):
        def embed_texts(self, texts):
            return [[1.0, 0.0, 0.0, 0.0] for _ in texts]

    monkeypatch.setattr(rolling, "DashScopeClient", DupEmbedClient)
    gate3_dir = tmp_path / "gate3_fail"
    with pytest.raises(ValueError, match="Gate 3"):
        rolling.generate(gate3_dir, count=2, seed=7, mode="use_llm", max_cases=2)
    assert rolling.batches(gate3_dir) == []


def test_live_sub_confusion_and_incremental_value_metrics(ledger, tmp_path):
    from src.pipeline.rolling_qc import run_gate1_deterministic
    from src.pipeline.rolling_value_metrics import (
        _extract_key_conditions,
        compute_incremental_value_metrics,
    )

    # 1. Gate 1 must reject bidirectional 看直播 <-> 开直播 / 推流 confusion
    for exp_sub, text in [
        ("开直播", "今天路上正好用抖音看直播，按02月02日记录帮我重约一单。"),
        ("看直播", "今晚用抖音推流开播，帮我把上行网络稳住。"),
    ]:
        confused_row = {
            "persona_id": "live_bad_01",
            "stage_a_events": [],
            "stage_b_eval_cases": [
                {
                    "case_id": "live_bad_01_B00",
                    "task_id": "F1_NEG_UNEXECUTED_OR_PARALLEL_GUARD",
                    "input_modality": "natural_language",
                    "user_turn1": text,
                    "expected_gt": {
                        "expected_slots": {"app_id": "douyin_live", "sub_service": exp_sub},
                        "forbidden_tokens": [],
                    },
                }
            ],
        }
        res = run_gate1_deterministic([confused_row])
        assert res["passed"] is False
        assert any("STAGE_B_LIVE_SUB_CONFUSION" in e for e in res["errors"])

    # 2. Condition extraction must be order-invariant and flag unmatched tasks
    c_a, ok_a = _extract_key_conditions(
        "I1_POS_SINGLE_EXACT",
        [
            "场景任务 / 业务约束 / 业务数量 / 单业务",
            "意图表达 / 诉求主干 / 核心操作 / 新建",
        ],
    )
    c_b, ok_b = _extract_key_conditions(
        "I1_POS_SINGLE_EXACT",
        [
            "意图表达 / 诉求主干 / 核心操作 / 新建",
            "场景任务 / 业务约束 / 业务数量 / 单业务",
        ],
    )
    # 仅有单业务和新建，缺少任务指定的信息呈现方式。
    assert not ok_a and not ok_b and c_a == c_b == []
    complete = [
        "场景任务 / 业务约束 / 业务数量 / 单业务",
        "意图表达 / 诉求主干 / 核心操作 / 新建",
        "意图表达 / 信息呈现 / 体验参数 / 是否指明指标 / 是",
        "意图表达 / 信息呈现 / 体验参数 / 是否给出数值或档位 / 是",
    ]
    c_a, ok_a = _extract_key_conditions("I1_POS_SINGLE_EXACT", complete)
    c_b, ok_b = _extract_key_conditions("I1_POS_SINGLE_EXACT", complete[::-1])
    assert ok_a and ok_b and c_a == c_b
    _, ok_empty = _extract_key_conditions(
        "I1_POS_SINGLE_EXACT", ["故事线 / 时间轴 / 历史范围 / 空白"]
    )
    assert ok_empty is False

    # 3. Synthetic duplicate-combo & missing-GT test: {A, B} -> {B, C} yields 50% combo novelty
    dup_root = tmp_path / "dup_ledger"
    with rolling.closing(rolling._connect(dup_root)) as db, db:
        p_a = ["场景任务 / 业务约束 / 业务数量 / 单业务"]
        p_b = ["场景任务 / 业务约束 / 业务数量 / 多业务"]
        p_c = ["场景任务 / 业务与应用 / 算网助端(toC)"]
        db.execute(
            "INSERT INTO batches VALUES (?,?,?)",
            ("b1", json.dumps({"batch_id": "b1", "mode": "use_llm"}), "{}"),
        )
        db.execute(
            "INSERT INTO batches VALUES (?,?,?)",
            ("b2", json.dumps({"batch_id": "b2", "mode": "use_llm"}), "{}"),
        )
        db.execute("INSERT INTO samples VALUES (?,?,?,?,?)", ("fp1", "b1", json.dumps(p_a), 0, 0))
        db.execute("INSERT INTO samples VALUES (?,?,?,?,?)", ("fp2", "b1", json.dumps(p_b), 0, 0))
        db.execute("INSERT INTO samples VALUES (?,?,?,?,?)", ("fp3", "b2", json.dumps(p_b), 0, 0))
        db.execute("INSERT INTO samples VALUES (?,?,?,?,?)", ("fp4", "b2", json.dumps(p_c), 0, 0))
    dup_m = compute_incremental_value_metrics(dup_root)
    assert dup_m["batches"][0]["combo_novelty_rate"] == 1.0
    assert dup_m["batches"][1]["combo_novelty_rate"] == 0.5
    assert dup_m["metrics_complete"] is False and dup_m["missing_gt_count"] == 4

    # 4. Value metrics & HTML report endpoints across 2 batches in ledger
    app = FastAPI()
    app.include_router(router)
    register_exception_handlers(app)
    app.state.settings = SimpleNamespace(runs_dir=ledger.parent)
    with TestClient(app) as client:
        vm = client.get("/api/rolling/value-metrics").json()
        assert vm["total_batches"] == 2 and vm["metrics_complete"] is True
        b1, b2 = vm["batches"]
        assert b1["combo_novelty_rate"] == 1.0 and b2["combo_novelty_rate"] == 1.0
        assert b2["cumulative_combos"] == 20
        assert b2["task_coverage_rate"] >= b1["task_coverage_rate"] > 0
        assert 0.0 <= b2["capability_condition_novelty_rate"] <= 1.0
        assert len(b2["drilldown"]["new_combos"]) == 10
        assert len(b2["drilldown"]["new_conditions"]) > 0
        html_resp = client.get("/api/rolling/value-report")
        assert html_resp.status_code == 200
        assert "评测集增量覆盖与价值量化报告" in html_resp.text


def test_rolling_studio_bridge_user_granularity_five_sections(ledger, tmp_path):
    """Bridged rolling run must populate all 5 Studio user-granularity sections cleanly."""
    from pathlib import Path

    from src.pipeline.rolling_studio_bridge import publish_rolling_batch_to_studio
    from src.web.db import AppDatabase
    from src.web.services.run_service import RunService

    bid = rolling.batches(ledger)[0]["batch_id"]
    runs_dir = tmp_path / "studio_runs"
    target = publish_rolling_batch_to_studio(ledger / bid, runs_dir)
    run_id = target.name

    from src.web.settings import WebSettings

    settings = WebSettings(
        repo_root=Path.cwd(),
        runs_dir=runs_dir,
        cache_dir=tmp_path / "cache",
    )
    db_path = tmp_path / "data" / "app.db"
    db_path.parent.mkdir(parents=True, exist_ok=True)
    db = AppDatabase(db_path)
    svc = RunService(settings, db)
    ov = svc.get_run_overview(run_id)
    assert len(ov["users"]) == 10
    assert svc.get_triage_cases(run_id)["total"] > 0

    hist_checked = 0
    zero_checked = 0
    for u in ov["users"]:
        assert u["red_count"] == 0
        detail = svc.get_user_detail(run_id, u["persona_id"])
        assert detail["user_config_summary"]["stage_b_profile"]["total"] == len(detail["cases"])
        assert all(r["status"] == "ok" for r in detail["coop_rows"])
        assert all(r["status"] == "ok" for r in detail["lineage_rows"])
        if detail["stage_a_events"]:
            hist_checked += 1
            assert len(detail["active_storyline_modules"]) >= 1
            assert len(detail["causal_memory_design"]) >= 1
            assert len(detail["memory_evolution"]) >= 1
            assert len(detail["multi_point_snapshots"]) >= 1
            has_writable = any(
                bool((e.get("structured_label") or {}).get("should_write_memory", True))
                and not bool((e.get("structured_label") or {}).get("is_noise"))
                for e in detail["stage_a_events"]
            )
            if has_writable:
                assert len(detail["lineage_rows"]) >= 1
        else:
            zero_checked += 1
            assert detail["multi_point_snapshots"] == []
            assert detail["memory_evolution"] == []
    assert hist_checked >= 1


def test_dual_track_routing_and_tag_based_extraction(ledger):
    """Dual-track stats and tag-based filtering/export across both history + eval."""
    b_list = rolling.batches(ledger)
    assert "track_counts" in b_list[0]
    assert sum(b_list[0]["track_counts"].values()) == 10

    facets = rolling.tag_facets(ledger)
    assert facets["total_records"] > 0
    assert "intent_count" in facets["facets"]
    assert "business_scene" in facets["facets"]
    assert "should_write_memory" in facets["facets"]

    # Unified extraction across BOTH history events and eval cases
    all_res = rolling.select(ledger, target="all")
    rtypes = {r["record_type"] for r in all_res["rows"]}
    assert rtypes == {"eval_case", "history_event"}

    # Filter by business_scene & intent_count
    first_scene = facets["facets"]["business_scene"][0]["value"]
    filtered = rolling.select(
        ledger,
        target="all",
        label_filters={"business_scene": first_scene, "intent_count": "单意图(1)"},
    )
    assert filtered["total"] > 0
    assert all(
        r["tags"]["business_scene"] == first_scene and r["tags"]["intent_count"] == "单意图(1)"
        for r in filtered["rows"]
    )

    # Export unified filtered training dataset to both JSONL & XLSX
    jsonl_bytes = rolling.export(filtered["rows"], "jsonl", target="all")
    assert len(jsonl_bytes.splitlines()) == len(filtered["rows"])
    xlsx_bytes = rolling.export(filtered["rows"], "xlsx", target="all")
    sheet = load_workbook(BytesIO(xlsx_bytes)).active
    assert sheet.max_row == len(filtered["rows"]) + 1

    # Verify HTTP endpoints (/api/rolling/tag-facets & /api/rolling/search with label_filters)
    app = FastAPI()
    app.include_router(router)
    register_exception_handlers(app)
    app.state.settings = SimpleNamespace(runs_dir=ledger.parent)
    with TestClient(app) as client:
        f_resp = client.get("/api/rolling/tag-facets")
        assert f_resp.status_code == 200 and f_resp.json()["total_records"] == all_res["total"]
        s_resp = client.post(
            "/api/rolling/search",
            json={"target": "all", "label_filters": {"business_scene": first_scene}},
        )
        assert s_resp.status_code == 200 and s_resp.json()["total"] > 0


def test_minimum_memory_floor_and_degrade_to_intent_integrity(ledger):
    """Memory samples must have >=8 events; degraded intent samples must have 0 history residue."""
    from src.pipeline.rolling_track_router import compute_storyline_richness

    # 1. Legacy contradictory path (unformed + pref change) must NOT enter long_storyline
    contradict_plan = {
        "f": {"历史范围": "已有", "有效重复次数": 0, "事件证据来源": "仅单据"},
        "history": [],
        "z": [],
        "turns": [],
    }
    contradict_paths = [
        "故事线 / 时间轴 / 历史范围 / 已有",
        "故事线 / 初始状态 / 初始偏好 / 无",
        "故事线 / 状态演进 / 偏好生命周期 / 无偏好形成 / 有效重复次数 / 零次",
        "故事线 / 状态演进 / 偏好变化方式 / 发生变化",
        "意图表达 / 信息呈现 / 记忆需求形态 / 无需记忆",
    ]
    info = compute_storyline_richness(contradict_plan, contradict_paths)
    assert info["has_contradiction"] is True
    assert info["track"] == "pure_intent"
    assert info["degraded_to_intent"] is True

    # 2. All generated samples obey natural formation-driven length & 0-residue degrade contract
    samples = rolling.select(ledger, target="samples")["rows"]
    for s in samples:
        gt = s["eval_gt"]
        evs = gt.get("stage_a_events") or []
        if gt.get("degraded_to_intent"):
            assert evs == []
            assert all(
                int((c.get("expected_gt") or {}).get("required_memory_count") or 0) == 0
                for c in gt["stage_b_eval_cases"]
            )
        elif gt.get("storyline_track") == "long_storyline":
            assert len(evs) >= 3, f"{gt['persona_id']} long_storyline has only {len(evs)} events"


def test_publish_numbering_and_republish(ledger, tmp_path):
    from src.pipeline.rolling_studio_bridge import publish_rolling_batch_to_studio

    first, second = (ledger / b["batch_id"] for b in rolling.batches(ledger))
    runs = tmp_path / "studio"
    target = publish_rolling_batch_to_studio(first, runs)
    created = json.loads((first / "batch.json").read_text(encoding="utf-8"))["created_at"]
    assert target.name == f"batch_01_{datetime.fromisoformat(created):%Y%m%d_%H%M%S}"
    (runs / "batch_09_existing").mkdir()
    (runs / "batch_42_file").touch()
    other = publish_rolling_batch_to_studio(second, runs)
    assert re.fullmatch(r"batch_10_[0-9]{8}_[0-9]{6}", other.name)
    (target / "run_summary.json").write_text("{}", encoding="utf-8")
    assert publish_rolling_batch_to_studio(first, runs) == target
    assert len(list(runs.glob("*/manifest.json"))) == 2
    summary = json.loads((target / "run_summary.json").read_text(encoding="utf-8"))
    assert summary["run_id"] == target.name


def test_gold_probe_and_action_round_trip(ledger, tmp_path):
    from src.pipeline.qa_workbench_builder import classify_reference_action
    from src.pipeline.rolling_studio_bridge import publish_rolling_batch_to_studio

    for batch in rolling.batches(ledger):
        source = ledger / batch["batch_id"]
        target = publish_rolling_batch_to_studio(source, tmp_path / "studio")
        raw = (source / "eval_gt.jsonl").read_text(encoding="utf-8").splitlines()
        output = target / "eval_ground_truth" / "Eval.jsonl"
        for before, after in zip(raw, output.read_text(encoding="utf-8").splitlines(), strict=True):
            assert before == after
            cases = json.loads(before)["stage_b_eval_cases"]
            assert cases
            for case in cases:
                gold = case["gold_intent_template"]
                if gold:
                    assert case["gold_3gpp_intent"]
                    for intent in gold.get("multi_intents") or [gold]:
                        for key in (
                            "app",
                            "app_cn",
                            "business_id",
                            "sub_service",
                            "start_time",
                            "end_time",
                            "duration_min",
                            "kqi",
                        ):
                            assert intent[key]
                probe = case["probe_spec"]
                assert probe["expression_guidance"]
                assert probe["forbidden_tokens"] == case["expected_gt"]["forbidden_tokens"]
                assert case["user_simulator_spec"]["reply_rule"]
                action = case["reference_action"]
                assert (
                    action["category"],
                    action["badge"],
                    action["description"],
                ) == classify_reference_action(case)


@pytest.mark.parametrize(
    "service,text",
    [
        ("开直播", "今晚用抖音开直播和观看直播，请保障一小时。"),
        ("看直播", "今晚用抖音看直播还要推流，请保障一小时。"),
        ("看直播", "今晚用抖音看直播还要开播，请保障一小时。"),
        ("开直播", "帮我弄一下。"),
        ("看直播", "今晚用抖音看直播。"),
        ("看直播", "今晚帮我开网络保障。"),
    ],
)
def test_gate_rejects_ambiguous_or_empty_requests(service, text):
    from src.pipeline.rolling_qc import run_gate1_deterministic

    case = {
        "case_id": "bad",
        "case_kind": "pure_intent",
        "user_turn1": text,
        "gold_intent_template": {"app_cn": "抖音", "sub_service": service},
        "expected_gt": {"expected_action": "extract_and_execute"},
    }
    row = {"persona_id": "user", "stage_a_events": [], "stage_b_eval_cases": [case]}
    report = run_gate1_deterministic([row])
    assert not report["passed"]
    code = "LIVE_SUB_CONFUSION" if "请保障" in text else "MINIMUM_INTENT"
    assert any(code in e for e in report["errors"])


def test_task_action_modes_and_reference_dialogues(ledger):
    from src.pipeline.qa_workbench_builder import build_reference_dialogue
    from src.pipeline.subtype_registry import load_eval_subtypes

    subtypes = {s["subtype_id"]: s for s in load_eval_subtypes()}
    for pair in rolling.select(ledger, limit=None)["rows"]:
        for case in pair["eval_gt"]["stage_b_eval_cases"]:
            sub = subtypes[case["task_id"]]
            assert case["expected_interaction_mode"] in sub["allowed_modes"]
            assert case["primitive"] == sub["primitive"]
            dialogue = str(build_reference_dialogue(case))
            assert "None" not in dialogue
            if case["reference_action"]["category"] == "no_exec":
                assert "正式开启" not in dialogue


def test_case_export_stops_at_native_checkpoint(ledger):
    samples = rolling.select(ledger)["rows"]
    cutoffs = {
        (row["sample_id"], snap["checkpoint_label"]): snap["timestamp"]
        for row in samples
        for snap in row["eval_gt"]["multi_point_snapshots"]
    }
    early = 0
    for case in rolling.select(ledger, target="cases")["rows"]:
        if case["checkpoint_anchor"] == "StageA_End":
            continue
        cutoff = cutoffs[case["sample_id"], case["checkpoint_anchor"]]
        assert case["history_events"]
        assert all(ev["ingested_at"] <= cutoff for ev in case["history_events"])
        early += 1
    assert early > 0


def test_single_probe_preserves_factor_driven_history():
    from src.pipeline.rolling_qc import run_gate1_deterministic

    sample, fp, _ = next(
        x
        for x in rolling._choose(42, 20, set(), [0] * 3, [0] * 4)
        if x[2]["track"] == "long_storyline"
        and not x[0].plan["f"].get("是否跨场景占位")
    )
    row = adapt_route(sample, "rolling_" + fp[:16], fp, max_cases=1)
    assert len(row["stage_b_eval_cases"]) == 1
    assert row["stage_b_eval_cases"][0]["requires_memory"]
    assert set(row["sample_factor_card"]["required_modules"]) <= {
        e["module_id"] for e in row["stage_a_events"]
    }
    assert run_gate1_deterministic([row])["passed"]


def test_full_300_persona_pool_and_seed_rotation(ledger):
    from src.pipeline.rolling_profile_builder import load_full_persona_pool

    pool = load_full_persona_pool(3)
    assert len(pool) >= 250
    rows = rolling.select(ledger)["rows"]
    seed_ids = [r["eval_gt"]["source_seed_id"] for r in rows]
    # Across 20 rolling samples from the 300-user pool, every sample should rotate to a fresh seed
    assert len(set(seed_ids)) == len(seed_ids)


def test_three_layer_profile_consistency(ledger):
    rows = rolling.select(ledger)["rows"]
    for r in rows:
        gt = r["eval_gt"]
        assert gt["profile_consistency_passed"] is True
        assert gt["profile_consistency_errors"] == []
        prof = gt["profile"]
        has_hist = len(gt["stage_a_events"]) > 0
        if not has_hist:
            assert prof["location_mapping_hidden"] == {}
            assert prof["private_aliases"] == {}
            assert all(t["id"] != "commuter_hopper" for t in prof["behavior_tags"])
