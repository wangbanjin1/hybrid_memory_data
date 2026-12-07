"""GitHub REST API integration for batch-level and case-level QA Issue creation/commenting."""

from __future__ import annotations

import json
import logging
import threading
import time
import urllib.parse
from typing import Any

import httpx

from src.web.errors import ConflictError, UpstreamServiceError, ValidationAppError
from src.web.github_store import GitHubIssueStore
from src.web.settings import WebSettings

logger = logging.getLogger(__name__)

BATCH_SCOPE_KEY = "__batch__"
_LABEL_COLORS = {
    "dataset-qa": "0969da",
    "scope:batch": "8250df",
    "scope:case": "1a7f37",
}


class GitHubService:
    """Bridges EvalBench Studio QA annotations to a single target GitHub repository."""

    def __init__(
        self,
        settings: WebSettings,
        store: GitHubIssueStore,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.settings = settings
        self.store = store
        self._transport = transport
        self._rate_lock = threading.Lock()
        self._recent_submissions: dict[tuple[str, str, str, str], float] = {}

    @property
    def repo(self) -> str:
        return (self.settings.github_repo or "").strip().strip("/")

    @property
    def is_configured(self) -> bool:
        return bool((self.settings.github_token or "").strip() and "/" in self.repo)

    def status_payload(self) -> dict[str, Any]:
        repo = self.repo
        return {
            "configured": self.is_configured,
            "repo": repo,
            "repo_url": f"https://github.com/{repo}" if "/" in repo else "",
            "token_present": bool((self.settings.github_token or "").strip()),
        }

    def _client(self) -> httpx.Client:
        headers = {
            "Authorization": f"Bearer {self.settings.github_token.strip()}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "EvalBench-Studio/1.0",
        }
        return httpx.Client(
            base_url=self.settings.github_api_base,
            headers=headers,
            timeout=20.0,
            transport=self._transport,
        )

    def _request(self, client: httpx.Client, method: str, path: str, *, json_body: dict[str, Any] | None = None) -> dict[str, Any]:
        try:
            resp = client.request(method, path, json=json_body)
        except httpx.HTTPError as exc:
            logger.warning("GitHub API network failure on %s %s: %s", method, path, exc)
            raise UpstreamServiceError(f"连接 GitHub API 失败：{exc}") from exc
        if resp.status_code == 401:
            raise UpstreamServiceError("GitHub Token 无效或已过期，请检查 EVALBENCH_GITHUB_TOKEN", status_code=502)
        if resp.status_code == 403:
            detail = ""
            try:
                detail = str(resp.json().get("message", ""))
            except Exception:
                detail = resp.text[:200]
            needed = resp.headers.get("X-Accepted-GitHub-Permissions", "")
            logger.warning("GitHub API 403 on %s %s: %s (accepted_perms=%s)", method, path, detail, needed)
            hint = f"；所需权限：{needed}" if needed else ""
            raise UpstreamServiceError(
                f"GitHub 拒绝访问 (403)：{detail or '权限不足'}{hint}。请在 Fine-grained Token 中将 Repository access 选为 Only select repositories（仅选 {self.repo}），并把 Permissions -> Repository permissions -> Issues 改为 Read and write",
                status_code=502,
            )
        if resp.status_code == 404:
            raise UpstreamServiceError(f"GitHub 目标仓库或 Issue 不存在：{self.repo}", status_code=502)
        if resp.status_code >= 400:
            detail = ""
            try:
                detail = resp.json().get("message", "")
            except Exception:
                detail = resp.text[:200]
            raise UpstreamServiceError(f"GitHub API 返回异常 ({resp.status_code})：{detail}")
        return resp.json() if resp.content else {}

    def _ensure_labels(self, client: httpx.Client, labels: list[str]) -> None:
        for name in labels:
            color = _LABEL_COLORS.get(name, "57606a")
            try:
                resp = client.post(f"/repos/{self.repo}/labels", json={"name": name, "color": color})
                if resp.status_code not in (200, 201, 422, 403):
                    logger.debug("Label ensure %s returned %s", name, resp.status_code)
            except httpx.HTTPError:
                pass

    def _deep_link(self, *, base_url: str, run_id: str, scope_type: str, scope_key: str) -> str:
        root = (self.settings.public_base_url or base_url or "").strip().rstrip("/")
        if not root:
            return ""
        qs: dict[str, str] = {"run": run_id, "tab": "qa"}
        if scope_type == "case" and scope_key != BATCH_SCOPE_KEY:
            qs["case"] = scope_key
        return f"{root}/?{urllib.parse.urlencode(qs)}"

    def _check_rate_limit(self, reviewer_id: str, run_id: str, scope_type: str, scope_key: str) -> None:
        now = time.monotonic()
        key = (reviewer_id or "anon", run_id, scope_type, scope_key)
        with self._rate_lock:
            stale = [k for k, ts in self._recent_submissions.items() if now - ts > 60.0]
            for k in stale:
                self._recent_submissions.pop(k, None)
            prev = self._recent_submissions.get(key)
            if prev is not None and now - prev < 5.0:
                raise ConflictError("提交过于频繁，请 5 秒后再试")
            self._recent_submissions[key] = now

    def _format_case_section(self, case_ctx: dict[str, Any]) -> str:
        dims = case_ctx.get("primary_cn") or case_ctx.get("primary_tag") or ""
        sub = case_ctx.get("subtype_cn") or ""
        pol = case_ctx.get("polarity_cn") or ""
        dim_line = f"{dims}{' · ' + sub if sub else ''}{'（' + pol + '）' if pol else ''}"
        turn1 = str(case_ctx.get("user_turn1") or "").strip()
        gold = case_ctx.get("gold_intent_template")
        gold_str = json.dumps(gold, ensure_ascii=False, indent=2)[:800] if gold else "（空 / 仅拒答或追问场景）"
        return (
            f"### 题目摘要\n"
            f"- **用户 / 题号**：`{case_ctx.get('persona_id', '-')}` / `{case_ctx.get('case_id', '-')}`\n"
            f"- **考察维度**：{dim_line}\n"
            f"- **提问时间**：`{case_ctx.get('query_timestamp', '-')}`\n"
            f"- **首轮输入**：\n> {turn1 or '（无）'}\n\n"
            f"<details>\n<summary>标准意图真值参考 (点击展开)</summary>\n\n```json\n{gold_str}\n```\n\n</details>\n"
        )

    def _format_linked_cases_section(
        self,
        *,
        base_url: str,
        run_id: str,
        linked_cases: list[dict[str, Any]],
    ) -> str:
        if not linked_cases:
            return ""
        lines = ["### 关联题目清单", ""]
        for item in linked_cases[:40]:
            cid = str(item.get("case_id") or "")
            tax = str(item.get("taxonomy") or "").strip()
            note = str(item.get("note") or "").strip().replace("\n", " ")[:120]
            link = self._deep_link(base_url=base_url, run_id=run_id, scope_type="case", scope_key=cid)
            cid_disp = f"[`{cid}`]({link})" if link else f"`{cid}`"
            meta_parts = [p for p in [tax, note] if p]
            lines.append(f"- {cid_disp}" + (f"：{'; '.join(meta_parts)}" if meta_parts else ""))
        if len(linked_cases) > 40:
            lines.append(f"- ... 其余 {len(linked_cases) - 40} 题省略")
        lines.append("")
        return "\n".join(lines)

    def _build_initial_title_and_body(
        self,
        *,
        run_meta: dict[str, Any],
        run_summary: dict[str, Any],
        scope_type: str,
        scope_key: str,
        reviewer_label: str,
        taxonomy: str,
        note: str,
        base_url: str,
        case_ctx: dict[str, Any] | None,
        linked_cases: list[dict[str, Any]],
    ) -> tuple[str, str, list[str]]:
        run_id = str(run_meta["run_id"])
        tag_disp = str(run_meta.get("release_tag") or "").strip()
        tax_disp = taxonomy.strip() or "数据质量反馈"
        deep_link = self._deep_link(base_url=base_url, run_id=run_id, scope_type=scope_type, scope_key=scope_key)
        labels = ["dataset-qa", f"scope:{scope_type}", f"batch:{run_id[:42]}"]

        if scope_type == "batch":
            title = f"[QA][{run_id}] 整批数据反馈 - {tax_disp}"[:120]
            extra = self._format_linked_cases_section(base_url=base_url, run_id=run_id, linked_cases=linked_cases)
            scope_line = f"整批数据（{run_summary.get('total_users', '-')} 人 / {run_summary.get('total_sessions', '-')} 题）"
        else:
            title = f"[QA][{run_id}] {scope_key} - {tax_disp}"[:120]
            extra = self._format_case_section(case_ctx or {"case_id": scope_key})
            scope_line = f"单题 `{scope_key}`"

        body = (
            f"## 数据集质检反馈\n\n"
            f"- **所属批次**：`{run_id}`{f' (`{tag_disp}`)' if tag_disp else ''}\n"
            f"- **反馈范围**：{scope_line}\n"
            f"- **提交人**：{reviewer_label}\n"
            f"- **问题分类**：{tax_disp}\n"
            + (f"- **工作台直达链接**：{deep_link}\n" if deep_link else "")
            + f"\n### 批注意见\n{note.strip()}\n\n"
            + extra
        )
        return title, body, labels

    def _build_comment_body(
        self,
        *,
        run_id: str,
        scope_type: str,
        scope_key: str,
        reviewer_label: str,
        taxonomy: str,
        note: str,
        reopened: bool,
        base_url: str,
        linked_cases: list[dict[str, Any]],
    ) -> str:
        tax_disp = taxonomy.strip() or "补充反馈"
        deep_link = self._deep_link(base_url=base_url, run_id=run_id, scope_type=scope_type, scope_key=scope_key)
        reopen_banner = "> [!NOTE]\n> 该 Issue 原先已关闭，因收到新一批注反馈已自动重新打开（Reopen）。\n\n" if reopened else ""
        extra = self._format_linked_cases_section(base_url=base_url, run_id=run_id, linked_cases=linked_cases)
        return (
            f"{reopen_banner}"
            f"### 补充批注意见\n"
            f"- **提交人**：{reviewer_label}\n"
            f"- **问题分类**：{tax_disp}\n"
            + (f"- **直达链接**：{deep_link}\n" if deep_link else "")
            + f"\n{note.strip()}\n\n"
            + extra
        )

    def submit_feedback(
        self,
        *,
        run_meta: dict[str, Any],
        run_summary: dict[str, Any],
        scope_type: str,
        scope_key: str,
        reviewer_id: str,
        reviewer_label: str,
        taxonomy: str,
        note: str,
        exported_markdown: str = "",
        base_url: str,
        case_ctx: dict[str, Any] | None = None,
        linked_cases: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        if not self.is_configured:
            raise ValidationAppError("服务器尚未配置 EVALBENCH_GITHUB_TOKEN 与 EVALBENCH_GITHUB_REPO，无法发送 GitHub Issue")
        clean_note = (note or "").strip()
        clean_md = (exported_markdown or "").strip()
        linked = linked_cases or []
        if not clean_note and not clean_md and not linked:
            raise ValidationAppError("请先填写整批意见或勾选至少一道已批注题目，再发送到 GitHub Issue")
        if not reviewer_id.strip():
            raise ValidationAppError("提交 GitHub Issue 前请先填写工号或姓名")
        run_id = str(run_meta["run_id"])
        self._check_rate_limit(reviewer_id, run_id, scope_type, scope_key)

        effective_note = clean_note
        if clean_md:
            effective_note = f"{clean_note}\n\n{clean_md}" if clean_note else clean_md

        existing = self.store.get_issue(run_id, scope_type, scope_key)
        linked_ids = [str(x.get("case_id") or "") for x in linked if x.get("case_id")]

        with self._client() as client:
            if existing is None:
                title, body, labels = self._build_initial_title_and_body(
                    run_meta=run_meta,
                    run_summary=run_summary,
                    scope_type=scope_type,
                    scope_key=scope_key,
                    reviewer_label=reviewer_label,
                    taxonomy=taxonomy,
                    note=effective_note,
                    base_url=base_url,
                    case_ctx=case_ctx,
                    linked_cases=linked,
                )
                self._ensure_labels(client, labels)
                created_resp = self._request(
                    client,
                    "POST",
                    f"/repos/{self.repo}/issues",
                    json_body={"title": title, "body": body, "labels": labels},
                )
                rec = self.store.create_issue_record(
                    run_id=run_id,
                    scope_type=scope_type,
                    scope_key=scope_key,
                    issue_number=int(created_resp["number"]),
                    issue_url=str(created_resp["html_url"]),
                    issue_title=str(created_resp.get("title") or title),
                    issue_state=str(created_resp.get("state") or "open"),
                    repo=self.repo,
                    created_by=reviewer_label,
                )
                ev = self.store.record_event(
                    issue_record_id=int(rec["issue_id"]),
                    run_id=run_id,
                    scope_type=scope_type,
                    scope_key=scope_key,
                    action="create",
                    reviewer_id=reviewer_id,
                    reviewer_label=reviewer_label,
                    taxonomy=taxonomy,
                    note=effective_note,
                    linked_case_ids=linked_ids,
                    github_comment_url=str(created_resp["html_url"]),
                )
                return {"created": True, "reopened": False, "issue": rec, "event": ev}

            issue_num = int(existing["issue_number"])
            live = self._request(client, "GET", f"/repos/{self.repo}/issues/{issue_num}")
            was_closed = str(live.get("state") or "").lower() == "closed"
            if was_closed:
                live = self._request(
                    client,
                    "PATCH",
                    f"/repos/{self.repo}/issues/{issue_num}",
                    json_body={"state": "open"},
                )
            comment_body = self._build_comment_body(
                run_id=run_id,
                scope_type=scope_type,
                scope_key=scope_key,
                reviewer_label=reviewer_label,
                taxonomy=taxonomy,
                note=effective_note,
                reopened=was_closed,
                base_url=base_url,
                linked_cases=linked,
            )
            cmt_resp = self._request(
                client,
                "POST",
                f"/repos/{self.repo}/issues/{issue_num}/comments",
                json_body={"body": comment_body},
            )
            rec = self.store.bump_comment(
                run_id=run_id,
                scope_type=scope_type,
                scope_key=scope_key,
                issue_state=str(live.get("state") or "open"),
                comment_by=reviewer_label,
            )
            ev = self.store.record_event(
                issue_record_id=int(rec["issue_id"]),
                run_id=run_id,
                scope_type=scope_type,
                scope_key=scope_key,
                action="reopen_and_comment" if was_closed else "comment",
                reviewer_id=reviewer_id,
                reviewer_label=reviewer_label,
                taxonomy=taxonomy,
                note=effective_note,
                linked_case_ids=linked_ids,
                github_comment_url=str(cmt_resp.get("html_url") or rec["issue_url"]),
            )
            return {"created": False, "reopened": was_closed, "issue": rec, "event": ev}

    def sync_issue(self, run_id: str, scope_type: str, scope_key: str) -> dict[str, Any]:
        if not self.is_configured:
            raise ValidationAppError("服务器尚未配置 EVALBENCH_GITHUB_TOKEN 与 EVALBENCH_GITHUB_REPO")
        rec = self.store.get_issue(run_id, scope_type, scope_key)
        if rec is None:
            raise ValidationAppError("该对象尚未关联 GitHub Issue")
        with self._client() as client:
            live = self._request(client, "GET", f"/repos/{self.repo}/issues/{int(rec['issue_number'])}")
        updated = self.store.update_sync_state(
            run_id=run_id,
            scope_type=scope_type,
            scope_key=scope_key,
            issue_state=str(live.get("state") or rec["issue_state"]),
            issue_title=str(live.get("title") or rec["issue_title"]),
            issue_url=str(live.get("html_url") or rec["issue_url"]),
        )
        return updated or rec
