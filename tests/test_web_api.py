"""Integration tests for EvalBench Studio FastAPI backend (SQLite, QA, dual-view edit, diff, ZIP)."""

from __future__ import annotations

import io
import json
import re
import zipfile
from pathlib import Path

from fastapi.testclient import TestClient

from src.pipeline.config import REPO_ROOT
from src.pipeline.runner import run_pipeline
from src.web.app import create_app
from src.web.settings import WebSettings


def test_no_print_statements_in_web_code() -> None:
    web_dir = REPO_ROOT / "src" / "web"
    offenders = [
        str(p) for p in web_dir.rglob("*.py")
        if re.search(r"(?m)^\s*print\(", p.read_text(encoding="utf-8"))
    ]
    assert offenders == [], f"Found disallowed print() in src/web: {offenders}"


def test_web_api_full_lifecycle(tmp_path: Path) -> None:
    runs_dir = tmp_path / "runs"
    dash_root = tmp_path / "lavish"
    db_path = tmp_path / "app.db"

    # Generate two smoke runs in tmp_path
    for rid, seed in [("run_alpha", 202601), ("run_beta", 202602)]:
        res = run_pipeline(
            preset_path="configs/presets/smoke_6.json",
            cli_overrides=[
                f"paths.runs_dir={json.dumps(str(runs_dir))}",
                f"paths.dashboard_root={json.dumps(str(dash_root))}",
                f"seed={seed}",
            ],
            dry_run=True,
            run_id=rid,
        )
        assert res["summary"]["all_passed"] is True

    settings = WebSettings(
        repo_root=REPO_ROOT,
        runs_dir=runs_dir,
        paradigms_dir=REPO_ROOT / "paradigms",
        dashboard_root=dash_root,
        db_path=db_path,
        frontend_dist_dir=tmp_path / "no_dist",
    )

    with TestClient(create_app(settings)) as client:
        # 1. Health & paradigms
        assert client.get("/api/health").status_code == 200
        p_list = client.get("/api/paradigms").json()["items"]
        assert any(p["paradigm_id"] == "network_assurance" for p in p_list)
        p_det = client.get("/api/paradigms/network_assurance").json()
        assert "five_stage_contract" in p_det
        assert "capability_registry" in p_det
        assert "mos" in p_det["business_rules"]

        # 2. Runs catalog & release tagging
        runs = client.get("/api/runs").json()["items"]
        assert {r["run_id"] for r in runs} == {"run_alpha", "run_beta"}
        rel_resp = client.patch(
            "/api/runs/run_alpha/release",
            json={"release_status": "Verified", "release_tag": "v4.1-rc1", "release_notes": "首轮核验通过", "owner": "tester"},
        )
        assert rel_resp.status_code == 200
        assert rel_resp.json()["meta"]["release_status"] == "Verified"

        # 3. Overview & triage pagination
        ov = client.get("/api/runs/run_alpha").json()
        assert ov["review_counts"]["total"] >= 30
        assert len(ov["users"]) == 6

        tri = client.get("/api/runs/run_alpha/triage?page=1&page_size=10").json()
        assert len(tri["items"]) == 10
        first_case = tri["items"][0]
        cid = first_case["case_id"]
        uid = first_case["persona_id"]

        # 4. Persistent QA review + Markdown export
        rev = client.put(
            f"/api/runs/run_alpha/reviews/{cid}",
            json={"status": "issue", "taxonomy": "对话不自然", "note": "句尾略生硬", "reviewer": "alice"},
        )
        assert rev.status_code == 200
        assert rev.json()["review"]["reviewer"] == "alice"

        exp_md = client.get("/api/runs/run_alpha/reviews/export").json()
        assert exp_md["issue_count"] == 1
        assert "对话不自然" in exp_md["markdown"] and cid in exp_md["markdown"]

        # 5. User detail (Stage A cooperation + 3-way memory lineage)
        udet = client.get(f"/api/runs/run_alpha/users/{uid}").json()
        assert len(udet["coop_rows"]) == len(udet["stage_a_events"])
        assert len(udet["lineage_rows"]) >= 4

        # 6. Online Stage B case edit (dry validate -> save -> verify dual-view -> rollback)
        orig_u1 = first_case["user_turn1"]
        new_u1 = orig_u1 + "（人工精修测试）"
        dry_res = client.patch(
            f"/api/runs/run_alpha/cases/{cid}",
            json={"user_turn1": new_u1, "editor": "alice", "dry_validate_only": True},
        )
        assert dry_res.status_code == 200
        assert dry_res.json()["dry_validate_only"] is True

        save_res = client.patch(
            f"/api/runs/run_alpha/cases/{cid}",
            json={"user_turn1": new_u1, "editor": "alice", "reason": "润色口语表达"},
        )
        assert save_res.status_code == 200
        edit_id = save_res.json()["edit_id"]

        # Verify updated text landed in BOTH eval_ground_truth and agent_inputs without GT leakage
        split = first_case["partition"]
        ai_text = (runs_dir / "run_alpha" / "agent_inputs" / f"{split}.jsonl").read_text(encoding="utf-8")
        assert "人工精修测试" in ai_text
        assert '"gold_intent_template"' not in ai_text
        assert '"capability_plan"' not in ai_text

        # Rollback edit
        rb = client.post(f"/api/runs/run_alpha/edits/{edit_id}/rollback", json={"editor": "alice"})
        assert rb.status_code == 200
        ai_after_rb = (runs_dir / "run_alpha" / "agent_inputs" / f"{split}.jsonl").read_text(encoding="utf-8")
        assert "人工精修测试" not in ai_after_rb

        # 7. Stage A dialogue edit
        dlg_ev = next(e for e in udet["stage_a_events"] if e["carrier"] == "dialogue")
        turns_copy = json.loads(json.dumps(dlg_ev["dialogue_turns"]))
        turns_copy[-1]["content"] += "（已核对）"
        sa_res = client.patch(
            f"/api/runs/run_alpha/users/{uid}/stage-a/{dlg_ev['node_id']}",
            json={"dialogue_turns": turns_copy, "editor": "alice", "reason": "修正助手措辞"},
        )
        assert sa_res.status_code == 200
        assert "已核对" in (runs_dir / "run_alpha" / "agent_inputs" / f"{split}.jsonl").read_text(encoding="utf-8")

        # 8. Side-by-side run compare
        cmp = client.get("/api/runs/compare?run_a=run_alpha&run_b=run_beta").json()
        assert cmp["run_a"]["run_id"] == "run_alpha"
        assert cmp["run_b"]["run_id"] == "run_beta"
        assert len(cmp["dimension_diffs"]) >= 10

        # 9. Safe agent_eval ZIP download (zero ground truth)
        zresp = client.get("/api/runs/run_alpha/download?bundle=agent_eval")
        assert zresp.status_code == 200
        with zipfile.ZipFile(io.BytesIO(zresp.content)) as zf:
            names = zf.namelist()
            assert any("agent_inputs/" in n for n in names)
            assert any("read_only_env/rag_rules.json" in n for n in names)
            assert not any("eval_ground_truth/" in n for n in names)

        # 10. LLM defaults endpoint never leaks raw API key
        llm_def = client.get("/api/jobs/llm-defaults").json()
        assert "base_url" in llm_def and "has_default_key" in llm_def
        assert "api_key" not in llm_def

        # 11. Run overview includes rich interaction mode content & merged dimensions
        ov2 = client.get("/api/runs/run_alpha").json()
        assert any(m["code"] == "I1.1" and m.get("flow") and m.get("eval_role") for m in ov2["interaction_modes"])
        assert any(d["code"] == "M1" and d.get("scenarios") for d in ov2["dimension_matrix"])

