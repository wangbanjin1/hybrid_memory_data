import json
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
        for cells, row in zip(list(sheet.values)[1:], expected["rows"], strict=True):
            assert json.loads(cells[1]) == row["agent_view"]
            assert json.loads(cells[2]) == row["eval_gt"]
            assert cells[3].splitlines() == row["eval_gt"]["factor_paths"]


def test_failed_render_does_not_advance(tmp_path, monkeypatch):
    def fail(rows):
        raise RuntimeError("mock failure")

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


def test_renderer_offline(monkeypatch):
    from src.pipeline import rolling_adapter

    calls = []

    class FakeClient:
        def __init__(self, *args):
            pass

        def call_json_sync(self, **kwargs):
            slots = json.loads(kwargs["user"])["explicit_slots"]
            calls.append(slots["original"])
            return {"user_turn1": "麻烦帮我看看今天的网络情况。"}

    monkeypatch.setattr(rolling_adapter, "DashScopeClient", FakeClient)
    sample = next(rolling.schedule(3, window=2))
    row = adapt_route(sample, "sample", "abc")
    rolling_adapter.render_routes([row])
    expected_nl = sum(
        1
        for ev in row["stage_a_events"]
        if ev.get("dialogue_turns") and ev.get("input_modality") != "semi_structured_3gpp_opt1"
    ) + sum(
        1
        for c in row["stage_b_eval_cases"]
        if c.get("input_modality") != "semi_structured_3gpp_opt1"
    )
    assert len(calls) == expected_nl
    if row["stage_b_eval_cases"][0]["input_modality"] != "semi_structured_3gpp_opt1":
        assert row["stage_b_eval_cases"][0]["user_turn1"] == "麻烦帮我看看今天的网络情况。"
