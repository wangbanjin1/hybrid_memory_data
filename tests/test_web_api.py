"""Integration tests for EvalBench Studio FastAPI backend (SQLite, QA, dual-view edit, diff, ZIP)."""

from __future__ import annotations

import hashlib
import hmac
import io
import json
import os
import re
import subprocess
import time
import zipfile
from pathlib import Path

import httpx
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
        assert any(d["code"] == "M1" and d.get("scenarios") and d.get("subtypes") for d in ov2["dimension_matrix"])

        # 12. Employee ID login, multi-reviewer annotation attribution, and reviewer_id filtering
        bad_login = client.post("/api/auth/login", json={"employee_id": "invalid id!", "display_name": "X"})
        assert bad_login.status_code in (400, 422)
        l1 = client.post("/api/auth/login", json={"employee_id": "w00123456", "display_name": "张工"})
        assert l1.status_code == 200
        assert l1.json()["user"]["label"] == "张工 (w00123456)"
        l2 = client.post("/api/auth/login", json={"employee_id": "w00999888", "display_name": "李工"})
        assert l2.status_code == 200

        second_cid = tri["items"][1]["case_id"]
        client.put(
            f"/api/runs/run_alpha/reviews/{second_cid}",
            json={"status": "issue", "taxonomy": "对话不自然", "note": "w00123456批注", "reviewer": "张工 (w00123456)", "reviewer_id": "w00123456"},
        )
        r_b = client.put(
            f"/api/runs/run_alpha/reviews/{second_cid}",
            json={"status": "ok", "taxonomy": "", "note": "w00999888复核通过", "reviewer": "李工 (w00999888)", "reviewer_id": "w00999888"},
        )
        anns = r_b.json()["review"]["annotations"]
        assert {a["employee_id"] for a in anns} == {"w00123456", "w00999888"}

        mine = client.get("/api/runs/run_alpha/triage?review_filter=mine&reviewer_id=w00123456").json()
        assert any(x["case_id"] == second_cid for x in mine["items"])
        revs = client.get("/api/auth/reviewers?run_id=run_alpha").json()["items"]
        assert any(r["employee_id"] == "w00999888" and r["reviewed"] >= 1 for r in revs)


def test_visitor_admin_isolation_download_cache_and_github_issues(tmp_path: Path) -> None:
    runs_dir = tmp_path / "runs"
    dash_root = tmp_path / "lavish"
    db_path = tmp_path / "app.db"
    cache_dir = tmp_path / "cache"

    res = run_pipeline(
        preset_path="configs/presets/smoke_6.json",
        cli_overrides=[
            f"paths.runs_dir={json.dumps(str(runs_dir))}",
            f"paths.dashboard_root={json.dumps(str(dash_root))}",
            "seed=202609",
        ],
        dry_run=True,
        run_id="run_pub_test",
    )
    assert res["summary"]["all_passed"] is True

    fake_issues: dict[int, dict] = {}
    fake_comments: dict[int, list[dict]] = {}
    next_num = {"val": 100}

    def mock_gh_handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if request.method == "POST" and path == "/repos/wangbanjin1/hybrid_memory_data/labels":
            return httpx.Response(201, json={"name": "dataset-qa"})
        if request.method == "POST" and path == "/repos/wangbanjin1/hybrid_memory_data/issues":
            payload = json.loads(request.content.decode("utf-8"))
            next_num["val"] += 1
            num = next_num["val"]
            rec = {
                "number": num,
                "html_url": f"https://github.com/wangbanjin1/hybrid_memory_data/issues/{num}",
                "title": payload["title"],
                "body": payload["body"],
                "state": "open",
            }
            fake_issues[num] = rec
            fake_comments[num] = []
            return httpx.Response(201, json=rec)
        if path.startswith("/repos/wangbanjin1/hybrid_memory_data/issues/"):
            parts = path.strip("/").split("/")
            num = int(parts[4])
            if request.method == "GET" and len(parts) == 5:
                return httpx.Response(200, json=fake_issues[num])
            if request.method == "PATCH" and len(parts) == 5:
                payload = json.loads(request.content.decode("utf-8"))
                fake_issues[num]["state"] = payload["state"]
                return httpx.Response(200, json=fake_issues[num])
            if request.method == "POST" and len(parts) == 6 and parts[5] == "comments":
                payload = json.loads(request.content.decode("utf-8"))
                cid = len(fake_comments[num]) + 1
                cmt = {
                    "id": cid,
                    "html_url": f"{fake_issues[num]['html_url']}#issuecomment-{cid}",
                    "body": payload["body"],
                }
                fake_comments[num].append(cmt)
                return httpx.Response(201, json=cmt)
        return httpx.Response(404, json={"message": f"Unhandled {request.method} {path}"})

    settings = WebSettings(
        repo_root=REPO_ROOT,
        runs_dir=runs_dir,
        paradigms_dir=REPO_ROOT / "paradigms",
        dashboard_root=dash_root,
        db_path=db_path,
        cache_dir=cache_dir,
        frontend_dist_dir=tmp_path / "no_dist",
        admin_password="secret_admin_pw",
        github_token="ghp_test_token",
        github_repo="wangbanjin1/hybrid_memory_data",
        public_base_url="http://eval.example.com:8000",
    )

    app = create_app(settings)
    with TestClient(app) as client:
        app.state.github_service._transport = httpx.MockTransport(mock_gh_handler)

        # 1. Regular user can list, browse & download batches, but cannot edit/delete/launch jobs/release
        sess = client.get("/api/auth/session").json()
        assert sess["admin_required"] is True
        assert sess["is_admin"] is False
        assert sess["github"]["configured"] is True

        vis_runs = client.get("/api/runs").json()["items"]
        assert [r["run_id"] for r in vis_runs] == ["run_pub_test"]
        assert client.get("/api/runs/run_pub_test").status_code == 200
        assert client.get("/api/jobs").status_code == 403
        assert (
            client.patch(
                "/api/runs/run_pub_test/release",
                json={"release_status": "Released", "release_tag": "v1", "release_notes": "", "owner": ""},
            ).status_code
            == 403
        )
        assert (
            client.post("/api/runs/run_pub_test/edits/1/rollback", json={"editor": "user"}).status_code == 403
        )
        assert client.delete("/api/paradigms/qa-rules/r1").status_code == 403

        # 2. Admin login & publish run (regular login cannot impersonate admin)
        assert client.post("/api/auth/login", json={"employee_id": "admin", "display_name": "fake"}).status_code == 403
        assert client.post("/api/auth/admin-login", json={"username": "other", "password": "secret_admin_pw"}).status_code == 401
        assert client.post("/api/auth/admin-login", json={"username": "admin", "password": "wrong"}).status_code == 401
        login_res = client.post("/api/auth/admin-login", json={"username": "admin", "password": "secret_admin_pw"})
        assert login_res.status_code == 200
        assert login_res.json()["user"]["employee_id"] == "admin"
        admin_headers = {"X-Admin-Token": login_res.json()["admin_token"]}

        pub_res = client.patch(
            "/api/runs/run_pub_test/release",
            headers=admin_headers,
            json={"release_status": "Released", "release_tag": "v1.0", "release_notes": "首次对外发布", "owner": "wangbanjin1"},
        )
        assert pub_res.status_code == 200

        # 3. Regular user downloads both agent_eval and full_archive with SHA256 cache
        assert client.get("/api/runs/run_pub_test/download?bundle=full_archive").status_code == 200

        dinfo = client.get("/api/runs/run_pub_test/download-info?bundle=agent_eval").json()
        zresp = client.get("/api/runs/run_pub_test/download?bundle=agent_eval")
        assert zresp.status_code == 200
        assert zresp.headers["X-SHA256"] == dinfo["sha256"]
        assert hashlib.sha256(zresp.content).hexdigest() == dinfo["sha256"]
        assert list((cache_dir / "exports").glob("run_pub_test_agent_eval_*.zip"))

        # 4. Single-case GitHub Issue: create -> comment append -> Closed on GitHub -> Reopen + comment
        tri = client.get("/api/runs/run_pub_test/triage?page=1&page_size=5").json()
        cid1 = tri["items"][0]["case_id"]
        cid2 = tri["items"][1]["case_id"]

        r1 = client.post(
            "/api/runs/run_pub_test/github/issues",
            json={
                "scope_type": "case",
                "case_id": cid1,
                "taxonomy": "对话不自然",
                "note": "首轮问句偏书面",
                "reviewer": "张工 (w00123456)",
                "reviewer_id": "w00123456",
            },
        )
        assert r1.status_code == 200
        d1 = r1.json()
        assert d1["created"] is True and d1["reopened"] is False
        num_case = d1["issue"]["issue_number"]
        assert f"case={cid1}" in fake_issues[num_case]["body"]

        r2 = client.post(
            "/api/runs/run_pub_test/github/issues",
            json={
                "scope_type": "case",
                "case_id": cid1,
                "taxonomy": "对话不自然",
                "note": "同感，建议口语化",
                "reviewer": "李工 (w00999888)",
                "reviewer_id": "w00999888",
            },
        )
        assert r2.status_code == 200
        assert r2.json()["created"] is False and r2.json()["reopened"] is False
        assert r2.json()["issue"]["issue_number"] == num_case
        assert len(fake_comments[num_case]) == 1

        # Simulate owner closing issue on GitHub, then reviewer re-submits -> Reopen (方式 1)
        fake_issues[num_case]["state"] = "closed"
        sync_res = client.post(f"/api/runs/run_pub_test/github/issues/case/{cid1}/sync").json()
        assert sync_res["issue"]["issue_state"] == "closed"

        r3 = client.post(
            "/api/runs/run_pub_test/github/issues",
            json={
                "scope_type": "case",
                "case_id": cid1,
                "taxonomy": "真值计算有误",
                "note": "关闭后发现真值还有问题",
                "reviewer": "王工 (w00222333)",
                "reviewer_id": "w00222333",
            },
        )
        assert r3.status_code == 200
        assert r3.json()["created"] is False and r3.json()["reopened"] is True
        assert fake_issues[num_case]["state"] == "open"
        assert len(fake_comments[num_case]) == 2
        assert "Reopen" in fake_comments[num_case][1]["body"]

        # 5. Batch-level GitHub Issue with exported_markdown stitched directly & multiple linked cases -> append comment
        client.put(
            f"/api/runs/run_pub_test/reviews/{cid1}",
            json={"status": "issue", "taxonomy": "对话不自然", "note": "首轮措辞问题", "reviewer": "张工 (w00123456)", "reviewer_id": "w00123456"},
        )
        exp_pub = client.get("/api/runs/run_pub_test/reviews/export").json()
        assert exp_pub["issue_count"] == 1
        assert exp_pub["items"][0]["case_id"] == cid1

        b1 = client.post(
            "/api/runs/run_pub_test/github/issues",
            json={
                "scope_type": "batch",
                "linked_case_ids": [cid1, cid2],
                "taxonomy": "其他",
                "note": "",
                "exported_markdown": exp_pub["markdown"],
                "reviewer": "张工 (w00123456)",
                "reviewer_id": "w00123456",
            },
        )
        assert b1.status_code == 200
        bnum = b1.json()["issue"]["issue_number"]
        assert bnum != num_case
        assert cid1 in fake_issues[bnum]["body"] and cid2 in fake_issues[bnum]["body"]
        assert "首轮措辞问题" in fake_issues[bnum]["body"]

        b2 = client.post(
            "/api/runs/run_pub_test/github/issues",
            json={
                "scope_type": "batch",
                "linked_case_ids": [cid2],
                "taxonomy": "其他",
                "note": "补充：已确认第二题时段也有类似现象",
                "reviewer": "李工 (w00999888)",
                "reviewer_id": "w00999888",
            },
        )
        assert b2.status_code == 200
        assert b2.json()["issue"]["issue_number"] == bnum
        assert len(fake_comments[bnum]) == 1


def test_git_pull_and_webhook_sync(tmp_path: Path) -> None:
    def run_git(cwd: Path, *args: str) -> None:
        proc = subprocess.run(
            ["git", "-C", str(cwd), *args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        assert proc.returncode == 0, f"git {' '.join(args)} failed: {proc.stdout}\n{proc.stderr}"

    bare_repo = tmp_path / "origin.git"
    bare_repo.mkdir()
    run_git(bare_repo, "init", "--bare", "-b", "main")

    author_repo = tmp_path / "author"
    author_repo.mkdir()
    run_git(author_repo, "init")
    run_git(author_repo, "config", "user.email", "tester@example.com")
    run_git(author_repo, "config", "user.name", "Tester")

    run_pipeline(
        preset_path="configs/presets/smoke_6.json",
        cli_overrides=[
            f"paths.runs_dir={json.dumps(str(author_repo / 'runs'))}",
            f"paths.dashboard_root={json.dumps(str(tmp_path / 'lavish_author'))}",
            "seed=202611",
        ],
        dry_run=True,
        run_id="run_init",
    )
    run_git(author_repo, "add", ".")
    run_git(author_repo, "commit", "-m", "init run")
    run_git(author_repo, "branch", "-M", "main")
    run_git(author_repo, "remote", "add", "origin", str(bare_repo))
    run_git(author_repo, "push", "-u", "origin", "main")

    server_repo = tmp_path / "server_repo"
    proc = subprocess.run(
        ["git", "clone", str(bare_repo), str(server_repo)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    run_git(server_repo, "config", "user.email", "studio@example.com")
    run_git(server_repo, "config", "user.name", "EvalBench Studio")

    wh_secret = "whsec_test_123"
    settings = WebSettings(
        repo_root=server_repo,
        runs_dir=server_repo / "runs",
        paradigms_dir=REPO_ROOT / "paradigms",
        dashboard_root=tmp_path / "lavish",
        db_path=tmp_path / "app.db",
        cache_dir=tmp_path / "cache",
        frontend_dist_dir=tmp_path / "no_dist",
        admin_password="pw",
        github_webhook_secret=wh_secret,
        git_sync_branch="main",
    )

    with TestClient(create_app(settings)) as client:
        assert [r["run_id"] for r in client.get("/api/runs").json()["items"]] == ["run_init"]
        assert client.post("/api/github/sync").status_code == 403

        tok = client.post("/api/auth/admin-login", json={"username": "admin", "password": "pw"}).json()["admin_token"]
        ah = {"X-Admin-Token": tok}

        # Author pushes a new run and triggers webhook
        run_pipeline(
            preset_path="configs/presets/smoke_6.json",
            cli_overrides=[
                f"paths.runs_dir={json.dumps(str(author_repo / 'runs'))}",
                f"paths.dashboard_root={json.dumps(str(tmp_path / 'lavish_author'))}",
                "seed=202612",
            ],
            dry_run=True,
            run_id="run_from_git",
        )
        run_git(author_repo, "add", ".")
        run_git(author_repo, "commit", "-m", "add run_from_git")
        run_git(author_repo, "push")

        bad_sig = client.post(
            "/api/github/webhook",
            headers={"X-GitHub-Event": "push", "X-Hub-Signature-256": "sha256=deadbeef"},
            content=b'{"ref":"refs/heads/main"}',
        )
        assert bad_sig.status_code == 403

        push_body = json.dumps({"ref": "refs/heads/main"}).encode("utf-8")
        good_sig = "sha256=" + hmac.new(wh_secret.encode("utf-8"), push_body, hashlib.sha256).hexdigest()
        wh_res = client.post(
            "/api/github/webhook",
            headers={"X-GitHub-Event": "push", "X-Hub-Signature-256": good_sig},
            content=push_body,
        )
        assert wh_res.status_code == 200
        assert wh_res.json()["added_runs"] == ["run_from_git"]
        assert "run_from_git" in {r["run_id"] for r in client.get("/api/runs").json()["items"]}

        # Push another update modifying agent_inputs only -> manual admin sync & export cache invalidates
        old_info = client.get("/api/runs/run_from_git/download-info?bundle=agent_eval").json()
        eval_ai = author_repo / "runs" / "run_from_git" / "agent_inputs" / "Eval.jsonl"
        eval_ai.write_text(eval_ai.read_text(encoding="utf-8") + "\n", encoding="utf-8")
        run_git(author_repo, "add", ".")
        run_git(author_repo, "commit", "-m", "update agent_inputs")
        run_git(author_repo, "push")
        time.sleep(0.05)

        man_res = client.post("/api/github/sync", headers=ah)
        assert man_res.status_code == 200
        assert man_res.json()["already_up_to_date"] is False

        # Ensure mtime bump in server_repo guarantees SHA256 cache refresh
        ev_file = server_repo / "runs" / "run_from_git" / "agent_inputs" / "Eval.jsonl"
        now_t = time.time() + 2
        os.utime(ev_file, (now_t, now_t))
        new_info = client.get("/api/runs/run_from_git/download-info?bundle=agent_eval").json()
        assert new_info["sha256"] != old_info["sha256"]

        # Test POST /reviews/clear: regular user clears own review while colleague's stays; admin clears all
        tri_g = client.get("/api/runs/run_from_git/triage?page=1&page_size=5").json()["items"]
        gcid1, gcid2 = tri_g[0]["case_id"], tri_g[1]["case_id"]
        client.put(
            f"/api/runs/run_from_git/reviews/{gcid1}",
            json={"status": "issue", "taxonomy": "对话不自然", "note": "u1 note", "reviewer": "U1 (u001)", "reviewer_id": "u001"},
        )
        client.put(
            f"/api/runs/run_from_git/reviews/{gcid2}",
            json={"status": "issue", "taxonomy": "其他", "note": "admin note", "reviewer": "管理员 (admin)", "reviewer_id": "admin"},
        )
        c_user = client.post(
            "/api/runs/run_from_git/reviews/clear",
            json={"case_ids": [gcid1, gcid2], "reviewer_id": "u001"},
        ).json()
        assert c_user["cleared_count"] == 1 and c_user["skipped_others_count"] == 1
        c_admin = client.post(
            "/api/runs/run_from_git/reviews/clear",
            headers=ah,
            json={"case_ids": [gcid2], "reviewer_id": "admin"},
        ).json()
        assert c_admin["cleared_count"] == 1
        assert client.get("/api/runs/run_from_git/reviews/export").json()["issue_count"] == 0

        # Test persona_id + review_filter=annotated jump-filter contract and enriched gold metadata
        first_uid = tri_g[0]["persona_id"]
        client.put(
            f"/api/runs/run_from_git/reviews/{gcid1}",
            json={"status": "issue", "taxonomy": "真值计算有误", "note": "可选KQI与白名单检查", "reviewer": "U1 (u001)", "reviewer_id": "u001"},
        )
        ov_u = client.get("/api/runs/run_from_git").json()["users"]
        u_entry = next(u for u in ov_u if u["persona_id"] == first_uid)
        assert u_entry["annotated_count"] >= 1
        ann_triage = client.get(
            f"/api/runs/run_from_git/triage?persona_id={first_uid}&review_filter=annotated"
        ).json()
        assert ann_triage["total"] >= 1
        assert all(it["persona_id"] == first_uid for it in ann_triage["items"])
        assert gcid1 in [it["case_id"] for it in ann_triage["items"]]
        for it in ann_triage["items"]:
            gt_i = it.get("gold_intent_template")
            if isinstance(gt_i, dict) and gt_i.get("app"):
                assert gt_i.get("app_cn") and "optional_kqi_included" in gt_i

        # Test surgical single-case PATCH editing gold_intent_template rebuilds 3GPP Option 2 cleanly
        editable = next(it for it in tri_g if isinstance(it.get("gold_intent_template"), dict) and it["gold_intent_template"].get("app"))
        patched_gt = {**editable["gold_intent_template"], "start_time": "19:30", "end_time": "21:00", "duration_min": 90}
        patch_res = client.patch(
            f"/api/runs/run_from_git/cases/{editable['case_id']}",
            headers=ah,
            json={"gold_intent_template": patched_gt, "editor": "admin", "reason": "单题局部时间修订"},
        )
        assert patch_res.status_code == 200
        assert patch_res.json()["case"]["gold_3gpp_intent"]["execution"]["constraint"]["duration_min"] == 90

        # Test scoped Git push of edited run without staging unrelated files
        (server_repo / "unrelated_notes.txt").write_text("do not stage me", encoding="utf-8")
        st_dirty = client.get("/api/github/sync-status?run_id=run_from_git", headers=ah)
        assert st_dirty.status_code == 200
        assert "run_from_git" in st_dirty.json()["dirty_runs"]
        assert st_dirty.json()["dirty_files_count"] >= 1

        push_res = client.post(
            "/api/github/push",
            headers=ah,
            json={"run_id": "run_from_git", "editor": "admin"},
        )
        assert push_res.status_code == 200
        pj = push_res.json()
        assert pj["ok"] is True and pj["committed"] is True and pj["pushed"] is True
        st_clean = client.get("/api/github/sync-status?run_id=run_from_git", headers=ah).json()
        assert st_clean["dirty_files_count"] == 0
        # Unrelated local file remains untracked (never leaked into dataset push)
        rem_files = subprocess.run(["git", "-C", str(server_repo), "ls-files"], capture_output=True, text=True).stdout
        assert "unrelated_notes.txt" not in rem_files



