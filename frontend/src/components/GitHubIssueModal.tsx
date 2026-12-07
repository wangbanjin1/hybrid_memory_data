import { useEffect, useMemo, useState } from 'react';
import { CheckCircle2, CheckSquare, Copy, Eraser, ExternalLink, FileText, GitBranch, RefreshCw, Send, Square, Trash2, X } from 'lucide-react';
import { api, ExportedReviewItem, GitHubIssueRecord, TAXONOMIES } from '../api';

interface Props {
  runId: string;
  mode?: 'batch';
  existingIssue?: GitHubIssueRecord | null;
  reviewer: string;
  reviewerId: string;
  githubConfigured: boolean;
  onRequestReviewer: () => void;
  onJumpToCase?: (caseId: string) => void;
  onAnnotationsChanged?: () => void;
  onSubmitted: (issue: GitHubIssueRecord, meta: { created: boolean; reopened: boolean }) => void;
  onClose: () => void;
}

function buildGroupedMarkdown(runId: string, selected: ExportedReviewItem[]): string {
  if (!selected.length) {
    return `# 质检问题清单（${runId}）\n\n当前未勾选或暂无单题批注样本。\n`;
  }
  const grouped = new Map<string, string[]>();
  for (const item of selected) {
    const cat = item.taxonomy || '未分类问题';
    const who = item.reviewer ? ` (${item.reviewer})` : '';
    const line = `- \`${item.case_id}\` [${item.status || 'note'}]${who}: ${item.note || '标为问题'}`;
    const list = grouped.get(cat) || [];
    list.push(line);
    for (const ann of item.annotations || []) {
      if (ann.employee_id && ann.employee_id !== item.reviewer_id && (ann.note || '').trim()) {
        list.push(`  - 补充批注 (${ann.label}): ${ann.note}`);
      }
    }
    grouped.set(cat, list);
  }
  const sections = Array.from(grouped.entries()).map(
    ([cat, lines]) => `## ${cat}（${lines.length}）\n${lines.join('\n')}`
  );
  return `# 质检问题清单（${runId}）\n\n${sections.join('\n\n')}\n`;
}

export function GitHubIssueModal({
  runId,
  existingIssue,
  reviewer,
  reviewerId,
  githubConfigured,
  onRequestReviewer,
  onJumpToCase,
  onAnnotationsChanged,
  onSubmitted,
  onClose,
}: Props) {
  const [taxonomy, setTaxonomy] = useState('');
  const [summaryNote, setSummaryNote] = useState('');
  const [annotatedItems, setAnnotatedItems] = useState<ExportedReviewItem[]>([]);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [customMd, setCustomMd] = useState('');
  const [mdEdited, setMdEdited] = useState(false);
  const [itemSearch, setItemSearch] = useState('');
  const [loadingExport, setLoadingExport] = useState(true);
  const [copiedMd, setCopiedMd] = useState(false);
  const [clearing, setClearing] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [syncing, setSyncing] = useState(false);
  const [liveIssue, setLiveIssue] = useState<GitHubIssueRecord | null>(existingIssue || null);
  const [submitResult, setSubmitResult] = useState<{ msg: string; url: string; issueNumber: number } | null>(null);
  const [infoMsg, setInfoMsg] = useState('');
  const [err, setErr] = useState('');

  useEffect(() => {
    setLiveIssue(existingIssue || null);
  }, [existingIssue]);

  async function reloadExport() {
    setLoadingExport(true);
    try {
      const res = await api.exportReviews(runId);
      const items = res.items || [];
      setAnnotatedItems(items);
      setSelectedIds(items.map((x) => x.case_id));
      setCustomMd(res.markdown || '');
      setMdEdited(false);
    } catch {
      // ignore load errors
    } finally {
      setLoadingExport(false);
    }
  }

  useEffect(() => {
    void reloadExport();
  }, [runId]);

  const selectedItems = useMemo(
    () => annotatedItems.filter((it) => selectedIds.includes(it.case_id)),
    [annotatedItems, selectedIds]
  );

  useEffect(() => {
    if (!mdEdited && !loadingExport) {
      setCustomMd(buildGroupedMarkdown(runId, selectedItems));
    }
  }, [selectedItems, mdEdited, loadingExport, runId]);

  const filteredItems = useMemo(() => {
    const low = itemSearch.trim().toLowerCase();
    if (!low) return annotatedItems;
    return annotatedItems.filter((it) =>
      `${it.case_id} ${it.taxonomy} ${it.note} ${it.reviewer}`.toLowerCase().includes(low)
    );
  }, [annotatedItems, itemSearch]);

  function toggleCaseId(cid: string) {
    setSelectedIds((prev) => (prev.includes(cid) ? prev.filter((x) => x !== cid) : [...prev, cid]));
  }

  async function handleClearAnnotations(targetIds: string[], label: string) {
    if (!targetIds.length) return;
    if (!window.confirm(`确定清除 ${label} 的本地问题标记与批注内容吗？`)) return;
    setErr('');
    setInfoMsg('');
    setClearing(true);
    try {
      const res = await api.clearReviews(runId, { case_ids: targetIds, reviewer_id: reviewerId });
      await reloadExport();
      onAnnotationsChanged?.();
      if (res.skipped_others_count > 0) {
        setInfoMsg(`已清除 ${res.cleared_count} 条批注；另有 ${res.skipped_others_count} 条由其他审阅人提交（需本人或管理员清除）。`);
      } else {
        setInfoMsg(`已清除 ${res.cleared_count} 条批注记录。`);
      }
    } catch (e: any) {
      setErr(e?.message || '清除批注失败');
    } finally {
      setClearing(false);
    }
  }

  function handleClearIssueDraft() {
    setSelectedIds([]);
    setTaxonomy('');
    setSummaryNote('');
    setMdEdited(true);
    setCustomMd('');
    setErr('');
    setInfoMsg('已清空本次待发送的 Issue 草稿与勾选。');
  }
  async function handleSyncState() {
    if (!liveIssue) return;
    setSyncing(true);
    setErr('');
    try {
      const res = await api.syncGitHubIssue(runId, liveIssue.scope_type, liveIssue.scope_key);
      setLiveIssue(res.issue);
    } catch (e: any) {
      setErr(e?.message || '同步状态失败');
    } finally {
      setSyncing(false);
    }
  }

  async function handleSubmit() {
    setErr('');
    if (!reviewerId) {
      onRequestReviewer();
      return;
    }
    const cleanMd = selectedItems.length > 0 || mdEdited ? customMd.trim() : '';
    if (!summaryNote.trim() && !cleanMd && selectedIds.length === 0) {
      setErr('请先填写整批反馈说明，或先对部分题目做批注后再统一发送');
      return;
    }
    setSubmitting(true);
    try {
      const res = await api.submitGitHubIssue(runId, {
        scope_type: 'batch',
        linked_case_ids: selectedIds,
        taxonomy,
        note: summaryNote.trim(),
        exported_markdown: cleanMd,
        reviewer,
        reviewer_id: reviewerId,
      });
      setLiveIssue(res.issue);
      const msg = res.created
        ? `已成功创建 GitHub Issue #${res.issue.issue_number}`
        : res.reopened
        ? `已成功重新打开 GitHub Issue #${res.issue.issue_number} 并追加评论`
        : `已成功追加评论到 GitHub Issue #${res.issue.issue_number}`;
      setSubmitResult({ msg, url: res.issue.issue_url, issueNumber: res.issue.issue_number });
      onSubmitted(res.issue, { created: res.created, reopened: res.reopened });
    } catch (e: any) {
      setErr(e?.message || '发送 GitHub Issue 失败');
    } finally {
      setSubmitting(false);
    }
  }

  const isClosed = liveIssue?.issue_state === 'closed';
  const issueCountOnly = annotatedItems.filter((x) => x.status === 'issue').length;

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/45 p-4">
      <div className="surface-card w-full max-w-4xl max-h-[92vh] flex flex-col overflow-hidden shadow-2xl">
        <div
          className="px-5 py-3 border-b flex items-center justify-between gap-2"
          style={{ borderColor: 'var(--border)', background: 'var(--sub)' }}
        >
          <div className="flex items-center gap-2 flex-wrap">
            <FileText size={15} style={{ color: 'var(--accent)' }} />
            <strong className="text-sm">批注汇总清单与 GitHub Issue 统一发送 · {runId}</strong>
            <span className="pill pill-blue">已批注 {annotatedItems.length} 题（其中标为问题 {issueCountOnly} 题）</span>
          </div>
          <button type="button" className="btn-soft py-1 px-1.5" onClick={onClose}>
            <X size={14} />
          </button>
        </div>

        <div className="p-5 overflow-y-auto space-y-4 text-xs">
          {!githubConfigured && (
            <div className="p-2.5 rounded-lg border" style={{ background: 'var(--warn-bg)', color: 'var(--warn-fg)', borderColor: 'var(--warn-bd)' }}>
              当前服务器尚未配置 <code>EVALBENCH_GITHUB_TOKEN</code> 或 <code>EVALBENCH_GITHUB_REPO</code>，您仍可先浏览与复制清单，配置 Token 后即可一键发至 GitHub。
            </div>
          )}

          {liveIssue ? (
            <div className="surface-sub p-3 flex flex-wrap items-center justify-between gap-2">
              <div className="space-y-0.5">
                <div className="flex items-center gap-2 flex-wrap">
                  <GitBranch size={13} style={{ color: 'var(--accent)' }} />
                  <span className={`pill ${isClosed ? 'pill-gray' : 'pill-ok'}`}>
                    批次主 Issue #{liveIssue.issue_number} · {isClosed ? '已关闭' : '处理中'}
                  </span>
                  <span className="font-semibold">{liveIssue.issue_title}</span>
                </div>
                <div style={{ color: 'var(--muted)' }}>
                  {isClosed
                    ? '该批次 Issue 此前已关闭；再次发送将自动重新打开（Reopen）并把本次新批注追加到评论区。'
                    : `已有 ${liveIssue.comment_count + 1} 条讨论；本次发送将自动追加评论到同一 Issue 下，不会重复创建。`}
                </div>
              </div>
              <div className="flex items-center gap-1.5">
                <button type="button" className="btn-soft py-1 px-2 text-xs" onClick={handleSyncState} disabled={syncing}>
                  <RefreshCw size={12} className={syncing ? 'animate-spin' : ''} /> 同步状态
                </button>
                <a className="btn-soft py-1 px-2 text-xs no-underline" href={liveIssue.issue_url} target="_blank" rel="noreferrer">
                  <ExternalLink size={12} /> 查看 Issue
                </a>
              </div>
            </div>
          ) : (
            <div className="surface-sub p-2.5" style={{ color: 'var(--muted)' }}>
              批注完整批数据后点下方发送：首次提交将按「导出清单 + 补充说明」自动生成该批次的主 Issue（每道题均带直达链接），后续追加意见自动合并到同条 Issue 评论区。
            </div>
          )}

          {/* 1. 当前批注题目与 Issue 内容一览 */}
          <div className="surface-sub p-3 space-y-2.5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <strong>1. 当前已批注题目明细（勾选将一并打包进 Issue，已选 {selectedIds.length}/{annotatedItems.length} 题）</strong>
              <div className="flex items-center gap-1.5 flex-wrap">
                <button
                  type="button"
                  className="btn-soft py-0.5 px-2 text-[11px]"
                  onClick={() => setSelectedIds(annotatedItems.map((x) => x.case_id))}
                >
                  全选
                </button>
                <button type="button" className="btn-soft py-0.5 px-2 text-[11px]" onClick={() => setSelectedIds([])}>
                  取消勾选
                </button>
                {selectedIds.length > 0 && (
                  <button
                    type="button"
                    disabled={clearing}
                    className="btn-soft py-0.5 px-2 text-[11px]"
                    style={{ color: 'var(--err-fg)' }}
                    onClick={() => void handleClearAnnotations(selectedIds, `所选 ${selectedIds.length} 题`)}
                    title="从本地质检记录中清除当前勾选的批注与问题标记"
                  >
                    <Trash2 size={11} /> 清空所选批注
                  </button>
                )}
              </div>
            </div>

            {annotatedItems.length > 0 && (
              <input
                className="inp-soft w-full text-xs py-1"
                placeholder="筛选题号 / 归因分类 / 批注关键词 / 审阅人..."
                value={itemSearch}
                onChange={(e) => setItemSearch(e.target.value)}
              />
            )}

            <div className="max-h-52 overflow-y-auto space-y-1.5 pr-1">
              {loadingExport ? (
                <div style={{ color: 'var(--muted)' }}>正在汇总本批已批注题目...</div>
              ) : filteredItems.length === 0 ? (
                <div className="p-2" style={{ color: 'var(--muted)' }}>
                  当前批次暂未发现标记「问题」或带有批注的题目；你仍可以直接在下方填写针对整批数据的整体意见并发送。
                </div>
              ) : (
                filteredItems.map((it) => {
                  const checked = selectedIds.includes(it.case_id);
                  return (
                    <div
                      key={it.case_id}
                      className="p-2 rounded-lg border flex items-start justify-between gap-2"
                      style={{
                        background: checked ? 'var(--accent-soft)' : 'var(--card)',
                        borderColor: checked ? 'var(--accent)' : 'var(--border)',
                      }}
                    >
                      <div className="flex items-start gap-2 min-w-0 flex-1">
                        <button
                          type="button"
                          className="mt-0.5 bg-transparent border-0 p-0 cursor-pointer shrink-0"
                          onClick={() => toggleCaseId(it.case_id)}
                        >
                          {checked ? <CheckSquare size={14} style={{ color: 'var(--accent)' }} /> : <Square size={14} />}
                        </button>
                        <div className="min-w-0 space-y-0.5">
                          <div className="flex flex-wrap items-center gap-1.5">
                            <code className="font-bold">{it.case_id}</code>
                            <span className={`pill ${it.status === 'issue' ? 'pill-err' : 'pill-gray'}`}>
                              {it.status === 'issue' ? '问题' : '批注'}
                            </span>
                            {it.taxonomy && <span className="pill pill-blue">{it.taxonomy}</span>}
                            {it.reviewer && <span style={{ color: 'var(--muted)' }}>{it.reviewer}</span>}
                          </div>
                          <div className="whitespace-pre-wrap break-words" style={{ color: 'var(--text)' }}>
                            {it.note || '（已标为问题，暂无文字备注）'}
                          </div>
                          {(it.annotations || [])
                            .filter((a) => a.employee_id && a.employee_id !== it.reviewer_id && (a.note || '').trim())
                            .map((a) => (
                              <div key={a.employee_id} className="text-[11px] pl-2 border-l-2" style={{ borderColor: 'var(--accent)', color: 'var(--muted)' }}>
                                补充批注 ({a.label})：{a.note}
                              </div>
                            ))}
                        </div>
                      </div>
                      <div className="flex items-center gap-1 shrink-0">
                        {onJumpToCase && (
                          <button
                            type="button"
                            className="btn-soft py-0.5 px-2 text-[11px]"
                            onClick={() => onJumpToCase(it.case_id)}
                          >
                            定位看题
                          </button>
                        )}
                        <button
                          type="button"
                          disabled={clearing}
                          className="btn-soft py-0.5 px-1.5 text-[11px]"
                          style={{ color: 'var(--err-fg)' }}
                          onClick={() => void handleClearAnnotations([it.case_id], it.case_id)}
                          title="清空本题的批注与问题标记"
                        >
                          <Trash2 size={11} />
                        </button>
                      </div>
                    </div>
                  );
                })
              )}
            </div>
          </div>

          {/* 2. 导出清单自动拼接与整体补充意见 */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            <div className="space-y-2.5">
              <div className="flex flex-wrap items-center justify-between gap-2 surface-sub px-3 py-2">
                <span>
                  提交身份：<strong className="ml-1 font-mono">{reviewerId ? reviewer : '未登记工号'}</strong>
                </span>
                <button type="button" className="btn-soft py-0.5 px-2 text-[11px]" onClick={onRequestReviewer}>
                  {reviewerId ? '切换工号' : '先填写工号'}
                </button>
              </div>
              <label className="flex flex-col gap-1">
                <span className="font-bold">本次总体归因分类（选填）</span>
                <select className="inp-soft" value={taxonomy} onChange={(e) => setTaxonomy(e.target.value)}>
                  {TAXONOMIES.map((t) => (
                    <option key={t} value={t}>
                      {t || '批次综合批注汇总'}
                    </option>
                  ))}
                </select>
              </label>
              <label className="flex flex-col gap-1">
                <span className="font-bold">整批总体补充说明（选填，将置于 Issue 顶部）</span>
                <textarea
                  className="inp-soft min-h-[118px]"
                  placeholder="例如：本批共复核完成，主要集中在以下几类对话自然度与真值计算问题；也可留空直接发送右侧清单内容..."
                  value={summaryNote}
                  onChange={(e) => setSummaryNote(e.target.value)}
                />
              </label>
            </div>

            <div className="flex flex-col gap-1">
              <div className="flex items-center justify-between">
                <span className="font-bold">2. 自动拼接的导出清单正文（随 Issue 一并发送，支持微调）</span>
                <div className="flex items-center gap-1.5">
                  {mdEdited && (
                    <button
                      type="button"
                      className="btn-soft py-0.5 px-2 text-[11px]"
                      onClick={() => {
                        setMdEdited(false);
                        setCustomMd(buildGroupedMarkdown(runId, selectedItems));
                      }}
                    >
                      重置同步
                    </button>
                  )}
                  <button
                    type="button"
                    className="btn-soft py-0.5 px-2 text-[11px]"
                    onClick={() => {
                      navigator.clipboard.writeText(customMd);
                      setCopiedMd(true);
                    }}
                  >
                    <Copy size={11} /> {copiedMd ? '已复制' : '复制清单'}
                  </button>
                  <button
                    type="button"
                    className="btn-soft py-0.5 px-2 text-[11px]"
                    onClick={handleClearIssueDraft}
                    title="清空当前勾选、分类、补充说明与正文草稿（不删库里的历史批注）"
                  >
                    <Eraser size={11} /> 清空内容
                  </button>
                </div>
              </div>
              <textarea
                className="inp-soft font-mono text-[11px] flex-1 min-h-[195px]"
                value={customMd}
                onChange={(e) => {
                  setMdEdited(true);
                  setCustomMd(e.target.value);
                }}
              />
            </div>
          </div>

          {submitResult && (
            <div
              className="p-3.5 rounded-lg border flex flex-wrap items-center justify-between gap-2"
              style={{ background: 'var(--ok-bg)', color: 'var(--ok-fg)', borderColor: 'var(--ok-bd)' }}
            >
              <div className="flex items-center gap-2 font-bold text-xs">
                <CheckCircle2 size={16} />
                <span>{submitResult.msg}</span>
              </div>
              <a
                className="btn-soft py-1 px-2.5 text-xs no-underline font-semibold"
                href={submitResult.url}
                target="_blank"
                rel="noreferrer"
              >
                <ExternalLink size={12} /> 前往 GitHub 查看 #{submitResult.issueNumber}
              </a>
            </div>
          )}

          {infoMsg && (
            <div className="p-2.5 rounded border text-xs" style={{ background: 'var(--accent-soft)', color: 'var(--text)', borderColor: 'var(--border)' }}>
              {infoMsg}
            </div>
          )}

          {err && (
            <div className="p-2.5 rounded border" style={{ background: 'var(--err-bg)', color: 'var(--err-fg)', borderColor: 'var(--err-bd)' }}>
              {err}
            </div>
          )}
        </div>

        <div
          className="px-5 py-3 border-t flex items-center justify-end gap-2"
          style={{ borderColor: 'var(--border)', background: 'var(--sub)' }}
        >
          <button type="button" className="btn-soft text-xs" onClick={onClose}>
            {submitResult ? '完成并关闭' : '关闭'}
          </button>
          <button type="button" className="btn-accent text-xs font-bold" disabled={submitting} onClick={handleSubmit}>
            <Send size={13} />
            {submitting
              ? '正在发送至 GitHub...'
              : liveIssue
              ? isClosed
                ? '重新打开并追加本批反馈'
                : '追加评论到本批 GitHub Issue'
              : '发送为本批 GitHub Issue'}
          </button>
        </div>
      </div>
    </div>
  );
}
