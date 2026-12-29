import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import {
  AlertTriangle,
  ArrowDownRight,
  ArrowLeft,
  Check,
  Edit3,
  ExternalLink,
  GitBranch,
  GitCommitHorizontal,
  HelpCircle,
  Layers,
  Loader2,
  Search,
  Send,
  Upload,
  X,
} from 'lucide-react';
import { api, GitHubIssueRecord, GitSyncStatus, QaReview, StageBCaseRecord, TAXONOMIES, UserDetail } from '../api';
import { CaseCard } from '../components/CaseCard';
import { CaseEditorModal } from '../components/CaseEditorModal';
import { DynamicStoryWorkbench, DynamicStreamPayload } from '../components/DynamicStoryWorkbench';
import { describeStory } from '../components/StoryLanes';
import { GitHubIssueModal } from '../components/GitHubIssueModal';
import { SampleFactorTreeView } from '../components/SampleFactorTreeView';
import { StageADialogueEditorModal } from '../components/StageADialogueEditorModal';

interface Props {
  runId: string;
  reviewer: string;
  reviewerId?: string;
  canEdit?: boolean;
  githubConfigured?: boolean;
  headerActionsEl?: HTMLDivElement | null;
  initialQuery?: string;
  initialCaseId?: string;
  onRequestReviewer?: () => void;
  onSelectCaseChange?: (caseId: string) => void;
  onDataMutated: () => void;
}

function formatRateKbps(kbps: number | undefined | null): string {
  if (kbps == null || Number.isNaN(Number(kbps))) return '-';
  const v = Number(kbps);
  if (v >= 1000) return `${(v / 1000).toFixed(2).replace(/\.?0+$/, '')} Mbps (${Math.round(v)} kbps)`;
  return `${Math.round(v)} kbps`;
}

function resolveTicketRates(tp: Record<string, any> | undefined): { ul: string; dl: string; fromLegacy: boolean } {
  if (!tp) return { ul: '-', dl: '-', fromLegacy: false };
  if (tp.ul_kbps != null || tp.dl_kbps != null) {
    return { ul: formatRateKbps(tp.ul_kbps), dl: formatRateKbps(tp.dl_kbps), fromLegacy: false };
  }
  const durSec = Math.max(60, Number(tp.duration_min || 1) * 60);
  const ulKbps = tp.ul_kb != null ? (Number(tp.ul_kb) * 8) / durSec : null;
  const dlKbps = tp.dl_kb != null ? (Number(tp.dl_kb) * 8) / durSec : null;
  return { ul: formatRateKbps(ulKbps), dl: formatRateKbps(dlKbps), fromLegacy: true };
}

const CHANGE_BADGE_CLS: Record<string, string> = {
  binding: 'pill-blue',
  expression: 'pill-purple',
  pref_add: 'pill-ok',
  pref_upd: 'pill-blue',
  superseded: 'pill-warn',
  conflict: 'pill-warn',
  proc_add: 'pill-ok',
  proc_inv: 'pill-err',
};

export function QaWorkbenchPage({
  runId,
  reviewer,
  reviewerId = '',
  canEdit = true,
  githubConfigured = false,
  headerActionsEl = null,
  initialQuery = '',
  initialCaseId = '',
  onRequestReviewer,
  onSelectCaseChange,
  onDataMutated,
}: Props) {
  const [viewMode, setViewMode] = useState<'triage' | 'user'>('triage');
  const [triageLoading, setTriageLoading] = useState(false);
  const [overview, setOverview] = useState<Record<string, any> | null>(null);

  // Triage queue state
  const [severity, setSeverity] = useState('all');
  const [reviewFilter, setReviewFilter] = useState('all');
  const [modality, setModality] = useState('all');
  const [personaFilter, setPersonaFilter] = useState('');
  const [multiOnly, setMultiOnly] = useState(false);
  const [q, setQ] = useState(initialQuery);
  const [debouncedQ, setDebouncedQ] = useState(initialQuery);
  const [page, setPage] = useState(1);
  const [triageRes, setTriageRes] = useState<{ total: number; page: number; total_pages: number; items: StageBCaseRecord[] }>({
    total: 0,
    page: 1,
    total_pages: 1,
    items: [],
  });
  const [focusedIdx, setFocusedIdx] = useState(-1);
  const handledDeepLinkRef = useRef('');
  const pendingFocusCaseRef = useRef('');
  const pendingUserScrollCaseRef = useRef('');
  const [returnUserCtx, setReturnUserCtx] = useState<{ uid: string; caseId?: string } | null>(null);

  // User deep-inspect state
  const [activeUid, setActiveUid] = useState('');
  const [lineSummaries, setLineSummaries] = useState<Record<string, string>>({});
  const latestUserRequest = useRef(0);
  const [userDetail, setUserDetail] = useState<UserDetail | null>(null);
  const [showFactorTree, setShowFactorTree] = useState(false);
  const [stageASubtab, setStageASubtab] = useState<'stream' | 'coop' | 'lineage'>('stream');
  const [streamCarrierFilter, setStreamCarrierFilter] = useState<'all' | 'dialogue' | 'ticket'>('all');
  const [userCasesAnnOnly, setUserCasesAnnOnly] = useState(false);
  const [activeSnapLabel, setActiveSnapLabel] = useState('StageA_End');
  const [highlightedNodeId, setHighlightedNodeId] = useState('');

  // GitHub issues, remote edit push & Modals
  const [githubIssues, setGithubIssues] = useState<GitHubIssueRecord[]>([]);
  const [gitSyncStatus, setGitSyncStatus] = useState<GitSyncStatus | null>(null);
  const [gitPushing, setGitPushing] = useState(false);
  const [showBatchIssueModal, setShowBatchIssueModal] = useState(false);
  const [issueToast, setIssueToast] = useState<{ msg: string; url?: string; isErr?: boolean } | null>(null);
  const [editingCase, setEditingCase] = useState<StageBCaseRecord | null>(null);
  const [editingStageA, setEditingStageA] = useState<Record<string, any> | null>(null);

  useEffect(() => {
    setShowFactorTree(false);
  }, [activeUid]);

  // 小批次先展示各故事线的结构，大批次只在打开样本后记录摘要。
  useEffect(() => {
    setLineSummaries({});
    if (!overview?.is_dynamic_stream_batch || overview.run_id !== runId || overview.users.length > 10) return;
    let stopped = false;
    async function fill() {
      for (const u of overview!.users) {
        if (stopped) return;
        if (u.persona_id === activeUid) continue;
        const detail = await api.getUserDetail(runId, u.persona_id).catch(() => null);
        if (stopped || !detail?.dynamic_stream?.events) continue;
        const {label} = describeStory(detail.dynamic_stream.events);
        setLineSummaries(prev => ({...prev, [u.persona_id]:label}));
      }
    }
    void fill();
    return () => { stopped = true; };
  }, [overview, runId]);

  useEffect(() => {
    if (userDetail?.dynamic_stream?.events && userDetail.run_id === runId) {
      const {label} = describeStory(userDetail.dynamic_stream.events);
      setLineSummaries(prev => ({...prev, [userDetail.persona_id]:label}));
      if (viewMode === 'user' && userDetail.persona_id === activeUid && userDetail.cases[0]) {
        const stream = userDetail.dynamic_stream;
        const current = stream.events.find((e: any) => e.类型 === '当前会话');
        const linked = userDetail.cases.find(c => c.case_id === initialCaseId);
        onSelectCaseChange?.(linked?.case_id || stream.session_cases?.[current?.编号] || userDetail.cases[0].case_id);
      }
    }
  }, [userDetail, activeUid, viewMode, runId, onSelectCaseChange]);

  useEffect(() => {
    if (initialQuery) {
      setViewMode('triage');
      setQ(initialQuery);
      setDebouncedQ(initialQuery);
      setPage(1);
    }
  }, [initialQuery]);

  useEffect(() => {
    if (initialCaseId && handledDeepLinkRef.current !== initialCaseId) {
      setViewMode('triage');
    }
  }, [initialCaseId]);

  useEffect(() => {
    const t = window.setTimeout(() => {
      setDebouncedQ(q);
      setPage(1);
    }, 200);
    return () => window.clearTimeout(t);
  }, [q]);

  const loadGithubIssues = useCallback(async () => {
    if (!runId) return;
    try {
      const res = await api.listGitHubIssues(runId);
      setGithubIssues(res.items || []);
    } catch {
      setGithubIssues([]);
    }
  }, [runId]);

  const loadGitStatus = useCallback(async () => {
    if (!runId || !canEdit) return;
    try {
      const st = await api.getGitSyncStatus(runId);
      setGitSyncStatus(st);
    } catch {
      setGitSyncStatus(null);
    }
  }, [runId, canEdit]);

  const loadOverview = useCallback(async () => {
    if (!runId) return;
    const ov = await api.getRunOverview(runId);
    setOverview(ov);
    if (ov.users?.length) {
      const linked = ov.is_dynamic_stream_batch && ov.users.find((u: any) => initialCaseId.startsWith(u.persona_id + '_'));
      setActiveUid((prev) => (prev && ov.users.some((u: any) => u.persona_id === prev) ? prev : linked?.persona_id || ov.users[0].persona_id));
      if (ov.is_dynamic_stream_batch) {
        setViewMode('user');
      }
    }
  }, [runId, initialCaseId]);

  const loadTriage = useCallback(async () => {
    if (!runId) return;
    setTriageLoading(true);
    try {
    const res = await api.getTriage(runId, {
      severity,
      review_filter: reviewFilter,
      modality,
      multi_only: multiOnly,
      persona_id: personaFilter,
      reviewer_id: reviewFilter === 'mine' ? reviewerId : '',
      q: debouncedQ,
      page,
      page_size: 100,
    });
    setTriageRes(res);
    if (pendingFocusCaseRef.current) {
      const targetId = pendingFocusCaseRef.current;
      pendingFocusCaseRef.current = '';
      const exactIdx = res.items.findIndex((c) => c.case_id === targetId);
      if (exactIdx >= 0) {
        setFocusedIdx(exactIdx);
        window.setTimeout(() => {
          document.getElementById(`qitem-${targetId}`)?.scrollIntoView({ block: 'nearest' });
        }, 40);
        return;
      }
    }
    if (initialCaseId && handledDeepLinkRef.current !== initialCaseId) {
      const exactIdx = res.items.findIndex((c) => c.case_id === initialCaseId);
      if (exactIdx >= 0) {
        handledDeepLinkRef.current = initialCaseId;
        setFocusedIdx(exactIdx);
        window.setTimeout(() => {
          document.getElementById(`qitem-${initialCaseId}`)?.scrollIntoView({ block: 'nearest' });
        }, 40);
        return;
      }
      if (res.total_pages > 1 && debouncedQ === '') {
        handledDeepLinkRef.current = initialCaseId;
        setQ(initialCaseId);
        setDebouncedQ(initialCaseId);
        setPage(1);
        return;
      }
      handledDeepLinkRef.current = initialCaseId;
    }
    setFocusedIdx((prev) => {
      if (res.items.length === 0) return -1;
      if (prev >= 0 && prev < res.items.length) return prev;
      return 0;
    });
    } finally {
      setTriageLoading(false);
    }
  }, [runId, severity, reviewFilter, modality, multiOnly, personaFilter, reviewerId, debouncedQ, page, initialCaseId]);

  const loadUser = useCallback(async () => {
    if (!runId || !activeUid) return;
    const request = ++latestUserRequest.current;
    const u = await api.getUserDetail(runId, activeUid);
    if (request !== latestUserRequest.current) return;
    setUserDetail(u);
    if (u.multi_point_snapshots?.length) {
      const hasEnd = u.multi_point_snapshots.some((s) => s.checkpoint_label === 'StageA_End');
      setActiveSnapLabel(hasEnd ? 'StageA_End' : u.multi_point_snapshots[u.multi_point_snapshots.length - 1].checkpoint_label);
    }
    if (pendingUserScrollCaseRef.current) {
      const cid = pendingUserScrollCaseRef.current;
      pendingUserScrollCaseRef.current = '';
      window.setTimeout(() => {
        document.getElementById(`case-${cid}`)?.scrollIntoView({ behavior: 'smooth', block: 'center' });
      }, 60);
    }
  }, [runId, activeUid]);

  useEffect(() => {
    setActiveUid('');
    void loadOverview();
    void loadGithubIssues();
    void loadGitStatus();
  }, [runId, loadGitStatus]);

  useEffect(() => {
    if (viewMode === 'triage') void loadTriage();
  }, [viewMode, loadTriage]);

  useEffect(() => {
    if (viewMode === 'user' && activeUid) void loadUser();
  }, [viewMode, activeUid, loadUser]);

  // Keyboard shortcuts J/K/1/2
  useEffect(() => {
    function onKeyDown(e: KeyboardEvent) {
      const tag = (e.target as HTMLElement)?.tagName || '';
      if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || editingCase || editingStageA) return;
      const items = viewMode === 'triage' ? triageRes.items : userDetail?.cases || [];
      if (!items.length) return;
      const k = e.key.toLowerCase();
      if (k === 'j' || k === 'k') {
        e.preventDefault();
        setFocusedIdx((prev) => {
          const base = prev < 0 ? 0 : prev;
          const nxt = k === 'j' ? Math.min(items.length - 1, base + 1) : Math.max(0, base - 1);
          const cid = items[nxt]?.case_id;
          if (cid) {
            document.getElementById(`qitem-${cid}`)?.scrollIntoView({ block: 'nearest' });
            if (viewMode === 'user') {
              document.getElementById(`case-${cid}`)?.scrollIntoView({ behavior: 'smooth', block: 'center' });
            }
          }
          return nxt;
        });
      } else if (viewMode === 'triage' && (k === '1' || k === '2') && focusedIdx >= 0 && items[focusedIdx]) {
        if (!reviewerId && onRequestReviewer) {
          onRequestReviewer();
          return;
        }
        const cur = items[focusedIdx];
        const nextSt = k === '1' ? (cur.review.status === 'ok' ? '' : 'ok') : cur.review.status === 'issue' ? '' : 'issue';
        api.upsertReview(runId, cur.case_id, { ...cur.review, status: nextSt, reviewer, reviewer_id: reviewerId }).then((res) => {
          handleReviewUpdated(cur.case_id, res.review);
        });
      }
    }
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [viewMode, triageRes.items, userDetail, focusedIdx, editingCase, editingStageA, runId, reviewer, reviewerId, onRequestReviewer]);

  function applyLocalReview(c: StageBCaseRecord, review: QaReview): StageBCaseRecord {
    const autoSev = c.audit.auto_severity || c.audit.severity;
    const manualCleared = autoSev === 'yellow' && review.status === 'ok';
    return {
      ...c,
      review,
      audit: {
        ...c.audit,
        auto_severity: autoSev,
        severity: manualCleared ? 'green' : autoSev,
        manual_cleared: manualCleared,
      },
    };
  }

  function handleReviewUpdated(caseId: string, review: QaReview) {
    setTriageRes((prev) => ({
      ...prev,
      items: prev.items.map((c) => (c.case_id === caseId ? applyLocalReview(c, review) : c)),
    }));
    setUserDetail((prev) =>
      prev ? { ...prev, cases: prev.cases.map((c) => (c.case_id === caseId ? applyLocalReview(c, review) : c)) } : prev
    );
    void loadOverview();
    onDataMutated();
  }

  function handleEditedRefresh() {
    void loadOverview();
    void loadGitStatus();
    if (viewMode === 'triage') void loadTriage();
    if (viewMode === 'user') void loadUser();
    onDataMutated();
  }

  async function persistCaseReview(targetCase: StageBCaseRecord, next: QaReview) {
    if (!reviewerId && onRequestReviewer) {
      onRequestReviewer();
      return;
    }
    const res = await api.upsertReview(runId, targetCase.case_id, {
      ...next,
      reviewer,
      reviewer_id: reviewerId,
    });
    handleReviewUpdated(targetCase.case_id, res.review);
  }

  async function handlePushRunEdits() {
    setGitPushing(true);
    try {
      const res = await api.triggerGitPush({
        run_id: runId,
        editor: reviewer || reviewerId,
      });
      await loadGitStatus();
      setIssueToast({
        msg: res.pushed
          ? `已提交并推送本批修订到 origin/${res.branch}（${res.head_commit}）`
          : res.output || '当前没有待推送的样本修订',
      });
    } catch (e: any) {
      setIssueToast({ msg: e?.message || '推送修订到远程失败', isErr: true });
    } finally {
      setGitPushing(false);
    }
  }

  function jumpToStageANode(nodeId: string) {
    setStageASubtab('stream');
    setStreamCarrierFilter('all');
    setHighlightedNodeId(nodeId);
    window.setTimeout(() => {
      document.getElementById(`stagea-${nodeId}`)?.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }, 80);
    window.setTimeout(() => setHighlightedNodeId((cur) => (cur === nodeId ? '' : cur)), 2600);
  }

  function jumpToStageBCase(caseId: string) {
    window.setTimeout(() => {
      document.getElementById(`case-${caseId}`)?.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }, 40);
  }

  function openUserInTriage(uid: string, annotatedOnly = true, targetCaseId = '') {
    pendingFocusCaseRef.current = targetCaseId;
    if (uid) {
      setReturnUserCtx({ uid, caseId: targetCaseId || undefined });
    }
    setPersonaFilter(uid);
    setReviewFilter(annotatedOnly ? 'annotated' : 'all');
    setSeverity('all');
    setModality('all');
    setMultiOnly(false);
    setQ('');
    setDebouncedQ('');
    setPage(1);
    setViewMode('triage');
  }

  function returnToUserView(uid: string, targetCaseId = '') {
    if (!uid) {
      setViewMode('user');
      return;
    }
    pendingUserScrollCaseRef.current = targetCaseId;
    setActiveUid(uid);
    setReturnUserCtx(null);
    setViewMode('user');
  }

  const activeTriageIdx = focusedIdx >= 0 && focusedIdx < triageRes.items.length ? focusedIdx : 0;
  const activeTriageCase = triageRes.items[activeTriageIdx] || null;

  useEffect(() => {
    if (runId && viewMode === 'triage' && activeTriageCase) {
      onSelectCaseChange?.(activeTriageCase.case_id);
    }
  }, [runId, viewMode, activeTriageCase?.case_id, onSelectCaseChange]);

  const batchIssue = useMemo(
    () => githubIssues.find((it) => it.scope_type === 'batch') || null,
    [githubIssues]
  );

  if (!runId) {
    return <div className="surface-card p-6 text-sm">请先在顶部选择一个评测批次。</div>;
  }

  const sevCnt = overview?.severity_counts || { red: 0, yellow: 0, green: 0 };
  const revCnt = overview?.review_counts || { reviewed: 0, passed: 0, issues: 0, total: 0 };
  const evolution = userDetail?.memory_evolution || [];
  const activeStep = evolution.find((s) => s.checkpoint_label === activeSnapLabel) || evolution[evolution.length - 1];
  const rawActiveSnap = userDetail?.multi_point_snapshots.find((s) => s.checkpoint_label === activeSnapLabel);

  const myRevRow = (overview?.reviewers_summary || []).find((r: any) => r.employee_id === reviewerId);
  const myReviewedCount = myRevRow ? Number(myRevRow.reviewed || 0) : 0;

  return (
    <div className="space-y-3">
      {issueToast && (
        <div
          className="fixed top-14 right-5 z-[60] max-w-md surface-card px-4 py-3 flex items-center justify-between gap-3 text-xs shadow-xl"
          style={
            issueToast.isErr
              ? { borderColor: 'var(--err-bd)', background: 'var(--err-bg)', color: 'var(--err-fg)' }
              : { borderColor: 'var(--ok-bd)', background: 'var(--ok-bg)', color: 'var(--ok-fg)' }
          }
        >
          <span className="font-bold">{issueToast.isErr ? '⚠' : '✓'} {issueToast.msg}</span>
          <div className="flex items-center gap-1.5 shrink-0">
            {issueToast.url && (
              <a className="btn-soft py-1 px-2 text-xs no-underline" href={issueToast.url} target="_blank" rel="noreferrer">
                <ExternalLink size={12} /> 查看 Issue
              </a>
            )}
            <button type="button" className="btn-soft py-1 px-1.5" onClick={() => setIssueToast(null)}>
              <X size={12} />
            </button>
          </div>
        </div>
      )}
      {/* 全局批次动作：通过 Portal 放到顶部主栏右侧，避免工具条拥挤重叠 */}
      {(() => {
        const globalActions = (
          <>
            {batchIssue && (
              <a
                href={batchIssue.issue_url}
                target="_blank"
                rel="noreferrer"
                className={`pill no-underline shrink-0 ${batchIssue.issue_state === 'closed' ? 'pill-gray' : 'pill-purple'}`}
                title={`本批主 Issue：${batchIssue.issue_title}`}
              >
                <ExternalLink size={11} /> #{batchIssue.issue_number} · {batchIssue.issue_state === 'closed' ? '已关闭' : '处理中'}
              </a>
            )}
            <button
              type="button"
              className="btn-accent py-1 px-2.5 text-xs shrink-0"
              onClick={() => setShowBatchIssueModal(true)}
              title="查看当前已批注题目与导出清单，并统一发送至本批 GitHub Issue"
            >
              <Send size={13} /> 批注汇总 / 发 Issue{revCnt.issues > 0 ? ` (${revCnt.issues})` : ''}
            </button>
            {canEdit && (
              <button
                type="button"
                disabled={gitPushing}
                onClick={handlePushRunEdits}
                className={`py-1 px-2.5 text-xs shrink-0 ${
                  (gitSyncStatus?.dirty_files_count || 0) > 0 || (gitSyncStatus?.ahead_count || 0) > 0
                    ? 'btn-accent'
                    : 'btn-soft'
                }`}
                title={`将 runs/${runId}/ 下在线编辑保存的样本文件提交并推送到 GitHub 远程仓库`}
              >
                <Upload size={13} />
                {gitPushing
                  ? '推送中...'
                  : (gitSyncStatus?.dirty_files_count || 0) > 0
                  ? `推送修订 (${gitSyncStatus?.dirty_files_count}文件)`
                  : (gitSyncStatus?.ahead_count || 0) > 0
                  ? `推送提交 (${gitSyncStatus?.ahead_count})`
                  : '推送修订到远程'}
              </button>
            )}
          </>
        );
        return (
          <>
            {headerActionsEl ? createPortal(globalActions, headerActionsEl) : null}
            {/* 简约不重叠的工具条：左＝视图与计数筛选，右＝条件筛选与搜索 */}
            <div className="surface-card px-3 py-2 flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-1.5 min-w-0">
                <select
                  className="inp-soft text-xs py-1 font-semibold"
                  value={viewMode}
                  onChange={(e) => setViewMode(e.target.value as 'triage' | 'user')}
                  title="切换质检视图：问题会话列表审阅（批注与编辑）/ 用户粒度审阅（只读全链路展示）"
                >
                  <option value="triage">问题会话列表审阅</option>
                  <option value="user">用户粒度审阅（只读展示）</option>
                </select>
                <span
                  className="inline-flex items-center gap-1 text-[11px] px-2 py-0.5 rounded border"
                  style={{ color: 'var(--muted)', background: 'var(--sub)', borderColor: 'var(--border)' }}
                  title={
                    viewMode === 'triage'
                      ? '红→黄→绿排序；快捷键 J/K 切题、1 通过、2 问题'
                      : '先选左侧用户，按 1~5 大纲只读核对记忆链路；点卡片按钮可跳回列表审阅编辑'
                  }
                >
                  <HelpCircle size={12} className="shrink-0" />
                  <span>
                    {viewMode === 'triage'
                      ? '按题审阅与批注（支持编辑与标记通过/问题，快捷键 J/K 切题）'
                      : '按用户查看画像、因子选区、因果链与历史全链路（只读，点卡片可回列表编辑）'}
                  </span>
                </span>

                {viewMode === 'triage' && (
                  <>
                    {(returnUserCtx?.uid || personaFilter) && (
                      <button
                        type="button"
                        className="btn-soft py-1 px-2 text-xs font-semibold shrink-0"
                        onClick={() =>
                          returnToUserView(
                            returnUserCtx?.uid || personaFilter,
                            returnUserCtx?.caseId || activeTriageCase?.case_id || ''
                          )
                        }
                        title="返回到该用户的「用户粒度审阅」视图"
                      >
                        <ArrowLeft size={12} /> 返回 {returnUserCtx?.uid || personaFilter}
                      </button>
                    )}
                    {personaFilter && (
                      <button
                        type="button"
                        className="btn-soft py-1 px-2 text-xs shrink-0"
                        onClick={() => { setPersonaFilter(''); setReviewFilter('all'); setPage(1); }}
                        title="清除单用户筛选，查看全部用户题单"
                      >
                        全部用户
                      </button>
                    )}
                    <span className="mx-0.5 h-4 w-px inline-block" style={{ background: 'var(--border)' }} />
                    <button
                      type="button"
                      className={`pill cursor-pointer ${severity === 'all' && reviewFilter === 'all' && !personaFilter ? 'pill-blue' : 'pill-gray'}`}
                      onClick={() => { setSeverity('all'); setReviewFilter('all'); setPersonaFilter(''); setPage(1); }}
                    >
                      全 {revCnt.total}
                    </button>
                    <button
                      type="button"
                      className={`pill cursor-pointer ${severity === 'red' ? 'pill-err' : sevCnt.red > 0 ? 'pill-err' : 'pill-gray'}`}
                      onClick={() => { setSeverity(severity === 'red' ? 'all' : 'red'); setPage(1); }}
                    >
                      红 {sevCnt.red}
                    </button>
                    <button
                      type="button"
                      className={`pill cursor-pointer ${severity === 'red_yellow' ? 'pill-warn' : 'pill-gray'}`}
                      onClick={() => { setSeverity(severity === 'red_yellow' ? 'all' : 'red_yellow'); setPage(1); }}
                      title="筛选红+黄待确认"
                    >
                      黄 {sevCnt.yellow}
                    </button>
                    <span className="pill pill-ok">绿 {sevCnt.green}</span>
                    <button
                      type="button"
                      className={`pill cursor-pointer ${reviewFilter === 'mine' ? 'pill-blue' : 'pill-gray'}`}
                      onClick={() => { setReviewFilter(reviewFilter === 'mine' ? 'all' : 'mine'); setPage(1); }}
                      title="只看当前工号已审/批注"
                    >
                      已审 {revCnt.reviewed}/{revCnt.total} · 我 {myReviewedCount}
                    </button>
                  </>
                )}
              </div>

              <div className="flex flex-wrap items-center gap-1.5 min-w-0">
                {viewMode === 'triage' && (
                  <>
                    <select className="inp-soft text-xs py-1" value={reviewFilter} onChange={(e) => { setReviewFilter(e.target.value); setPage(1); }}>
                      <option value="all">状态:全部</option>
                      <option value="annotated">有批注/问题</option>
                      <option value="unreviewed">未复核</option>
                      <option value="mine">我的批注</option>
                      <option value="issue">标为问题({revCnt.issues})</option>
                      <option value="ok">已通过</option>
                    </select>
                    <select className="inp-soft text-xs py-1" value={personaFilter} onChange={(e) => { setPersonaFilter(e.target.value); setPage(1); }}>
                      <option value="">用户:全部</option>
                      {(overview?.users || []).map((u: any) => (
                        <option key={u.persona_id} value={u.persona_id}>
                          {u.persona_id}{u.issue_count > 0 ? ` (问题${u.issue_count})` : u.annotated_count > 0 ? ` (批注${u.annotated_count})` : ''}
                        </option>
                      ))}
                    </select>
                    <select className="inp-soft text-xs py-1" value={modality} onChange={(e) => { setModality(e.target.value); setPage(1); }}>
                      <option value="all">模态:全部</option>
                      <option value="opt1">半结构化</option>
                      <option value="nl">自然语言</option>
                    </select>
                    <button className={multiOnly ? 'btn-accent py-1 px-2 text-xs' : 'btn-soft py-1 px-2 text-xs'} onClick={() => { setMultiOnly((v) => !v); setPage(1); }}>
                      多意图
                    </button>
                    <div className="relative w-44 sm:w-52 shrink-0">
                      <Search size={13} className="absolute left-2.5 top-2" style={{ color: 'var(--muted)' }} />
                      <input
                        className="inp-soft pl-7 w-full text-xs"
                        placeholder="搜题号 / 子题型 / 关键词..."
                        value={q}
                        onChange={(e) => setQ(e.target.value)}
                      />
                    </div>
                  </>
                )}
                {!headerActionsEl && <div className="flex flex-wrap items-center gap-1.5">{globalActions}</div>}
                <div className="flex md:hidden flex-wrap items-center gap-1.5">{globalActions}</div>
              </div>
            </div>
          </>
        );
      })()}

      {viewMode === 'triage' ? (
        triageLoading && triageRes.items.length === 0 ? (
          <div className="surface-card p-10 flex flex-col items-center justify-center gap-2.5 text-sm" style={{ color: 'var(--muted)' }}>
            <Loader2 size={26} className="animate-spin" style={{ color: 'var(--accent)' }} />
            <span>正在加载问题会话列表，请稍候…</span>
          </div>
        ) : triageRes.items.length === 0 ? (
          <div className="surface-card p-6 text-sm" style={{ color: 'var(--muted)' }}>当前筛选条件下无匹配样本。</div>
        ) : (
          <div className="relative">
            {triageLoading && (
              <div
                className="mb-2.5 px-3 py-1.5 rounded border inline-flex items-center gap-2 text-xs font-medium"
                style={{ background: 'var(--sub)', borderColor: 'var(--border)', color: 'var(--accent)' }}
              >
                <Loader2 size={14} className="animate-spin" />
                <span>正在刷新会话列表…</span>
              </div>
            )}
          <div className="grid grid-cols-1 lg:grid-cols-[308px_minmax(0,1fr)] gap-3.5 items-start">
            {/* 左栏：顶部当前题审核操作台 + 下方题单队列，一眼对齐右侧主卡片顶部 */}
            <aside className="surface-card overflow-hidden lg:sticky lg:top-[58px] flex flex-col lg:max-h-[calc(100vh-88px)]">
              <div className="px-3 py-2 border-b space-y-1 text-xs shrink-0" style={{ background: 'var(--sub)', borderColor: 'var(--border)' }}>
                <div className="flex items-center justify-between">
                  <span className="font-bold">题单 {activeTriageIdx + 1} / {triageRes.items.length}（共 {triageRes.total} 题）</span>
                  {triageRes.total_pages > 1 && (
                    <div className="flex items-center gap-1">
                      <button className="btn-soft py-0.5 px-1.5 text-[11px]" disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>上页</button>
                      <button className="btn-soft py-0.5 px-1.5 text-[11px]" disabled={page >= triageRes.total_pages} onClick={() => setPage((p) => p + 1)}>下页</button>
                    </div>
                  )}
                </div>
                <div className="text-[10px] flex flex-wrap items-center gap-x-2" style={{ color: 'var(--muted)' }}>
                  <span className="inline-flex items-center gap-1"><span className="w-2 h-2 rounded-full inline-block" style={{ background: 'var(--err-fg)' }} />红·硬错</span>
                  <span className="inline-flex items-center gap-1"><span className="w-2 h-2 rounded-full inline-block" style={{ background: 'var(--warn-fg)' }} />黄·待确认</span>
                  <span className="inline-flex items-center gap-1"><span className="w-2 h-2 rounded-full inline-block" style={{ background: 'var(--ok-fg)' }} />绿·常规</span>
                  <span>· ✗=打回</span>
                </div>
              </div>

              {activeTriageCase && (
                <div className="p-2.5 border-b space-y-2 shrink-0" style={{ background: 'var(--card)', borderColor: 'var(--border)' }}>
                  <div className="flex items-center justify-between gap-1 text-[11px]">
                    <span className="font-mono font-bold truncate" title={activeTriageCase.case_id}>
                      当前：{activeTriageCase.case_id}
                    </span>
                    <div className="flex items-center gap-1 shrink-0">
                      {activeTriageCase.edit_count > 0 && (
                        <span className="pill pill-warn text-[10px]">修订×{activeTriageCase.edit_count}</span>
                      )}
                      {activeTriageCase.review.status === 'ok' && (
                        <span className="pill pill-ok text-[10px]">✓ 已通过</span>
                      )}
                    </div>
                  </div>
                  <div className="grid grid-cols-2 gap-1.5">
                    <button
                      type="button"
                      className={`px-2 py-1.5 rounded text-xs font-semibold border cursor-pointer flex items-center justify-center gap-1 ${
                        activeTriageCase.review.status === 'ok' ? 'pill-ok' : ''
                      }`}
                      style={
                        activeTriageCase.review.status === 'ok'
                          ? {}
                          : { background: 'var(--sub)', borderColor: 'var(--border)' }
                      }
                      onClick={() =>
                        void persistCaseReview(activeTriageCase, {
                          ...activeTriageCase.review,
                          status: activeTriageCase.review.status === 'ok' ? '' : 'ok',
                        })
                      }
                      title={
                        activeTriageCase.audit.severity === 'yellow'
                          ? '确认无问题并转为绿色放行 [快捷键 1]'
                          : '标记本题复核通过 [快捷键 1]'
                      }
                    >
                      <Check size={13} />
                      {activeTriageCase.audit.severity === 'yellow'
                        ? '通过转绿'
                        : activeTriageCase.audit.manual_cleared
                        ? '已放行'
                        : '通过'}
                    </button>
                    <button
                      type="button"
                      className={`px-2 py-1.5 rounded text-xs font-semibold border cursor-pointer flex items-center justify-center gap-1 ${
                        activeTriageCase.review.status === 'issue' ? 'pill-err' : ''
                      }`}
                      style={
                        activeTriageCase.review.status === 'issue'
                          ? {}
                          : { background: 'var(--sub)', borderColor: 'var(--border)' }
                      }
                      onClick={() =>
                        void persistCaseReview(activeTriageCase, {
                          ...activeTriageCase.review,
                          status: activeTriageCase.review.status === 'issue' ? '' : 'issue',
                        })
                      }
                      title="标记本题打回待修并纳入 Issue 问题清单 [快捷键 2]"
                    >
                      <AlertTriangle size={13} /> {activeTriageCase.review.status === 'issue' ? '已标打回' : '标为打回'}
                    </button>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <select
                      className="inp-soft text-xs py-1 flex-1 min-w-0"
                      value={activeTriageCase.review.taxonomy}
                      onChange={(e) => {
                        const tax = e.target.value;
                        void persistCaseReview(activeTriageCase, {
                          ...activeTriageCase.review,
                          taxonomy: tax,
                          status: tax && !activeTriageCase.review.status ? 'issue' : activeTriageCase.review.status,
                        });
                      }}
                    >
                      {TAXONOMIES.map((t) => (
                        <option key={t} value={t}>{t || '归因分类...'}</option>
                      ))}
                    </select>
                    {canEdit && (
                      <button
                        type="button"
                        className="btn-accent py-1 px-2.5 text-xs shrink-0"
                        onClick={() => setEditingCase(activeTriageCase)}
                        title="打开编辑器直接修改本题首轮文本、标准答案或模拟指引"
                      >
                        <Edit3 size={13} /> 编辑
                      </button>
                    )}
                  </div>
                  {activeTriageCase.edit_count > 0 && activeTriageCase.review.status !== 'ok' && (
                    <div className="text-[10px] leading-snug" style={{ color: 'var(--warn-fg)' }}>
                      ✎ 样本已修订，确认修复无误后请点击「通过」更新状态
                    </div>
                  )}
                </div>
              )}

              <div className="overflow-y-auto p-1.5 space-y-1 flex-1">
                {triageRes.items.map((c, idx) => {
                  const isSel = idx === activeTriageIdx;
                  const s = c.audit.severity;
                  const dotCol = s === 'red' ? 'var(--err-fg)' : s === 'yellow' ? 'var(--warn-fg)' : 'var(--ok-fg)';
                  return (
                    <button
                      key={c.case_id}
                      id={`qitem-${c.case_id}`}
                      type="button"
                      onClick={() => setFocusedIdx(idx)}
                      className="w-full text-left px-2.5 py-2 rounded-lg border transition-colors cursor-pointer"
                      style={
                        isSel
                          ? { background: 'var(--accent-soft)', borderColor: 'var(--accent)' }
                          : { background: 'transparent', borderColor: 'transparent' }
                      }
                    >
                      <div className="flex items-center justify-between gap-1 text-[11px]">
                        <span className="inline-flex items-center gap-1.5 font-mono font-bold">
                          <span className="w-2 h-2 rounded-full inline-block shrink-0" style={{ background: dotCol }} />
                          {c.case_id}
                        </span>
                        <span className="font-bold shrink-0">
                          {c.review.status === 'ok' ? (
                            <span style={{ color: 'var(--ok-fg)' }}>✓ 已过</span>
                          ) : c.review.status === 'issue' ? (
                            <span style={{ color: 'var(--err-fg)' }}>✗ 打回</span>
                          ) : (
                            <span style={{ color: 'var(--muted)' }}>待审</span>
                          )}
                        </span>
                      </div>
                      <div className="text-[11px] font-semibold truncate mt-0.5" style={{ color: 'var(--accent)' }}>
                        {c.primary_cn}{c.subtype_cn ? ` · ${c.subtype_cn}` : ''}
                      </div>
                      <div className="text-[11px] truncate mt-0.5" style={{ color: 'var(--muted)' }}>
                        {c.user_turn1}
                      </div>
                    </button>
                  );
                })}
              </div>
            </aside>

            {/* 右栏：当前单题聚焦审阅舞台（释放批注输入空间） */}
            <div className="min-w-0">
              {activeTriageCase && (
                <CaseCard
                  key={activeTriageCase.case_id}
                  runId={runId}
                  item={activeTriageCase}
                  reviewer={reviewer}
                  reviewerId={reviewerId}
                  canEdit={canEdit}
                  focused
                  hideInlineActions
                  showUserJump
                  hasPrev={activeTriageIdx > 0}
                  hasNext={activeTriageIdx < triageRes.items.length - 1}
                  onPrevCase={() => setFocusedIdx(Math.max(0, activeTriageIdx - 1))}
                  onNextCase={() => setFocusedIdx(Math.min(triageRes.items.length - 1, activeTriageIdx + 1))}
                  onJumpUser={(uid) => returnToUserView(uid, activeTriageCase.case_id)}
                  onReviewUpdated={handleReviewUpdated}
                  onOpenEditor={setEditingCase}
                  onRequestReviewer={onRequestReviewer}
                />
              )}
            </div>
          </div>
          </div>
        )
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-[195px_minmax(0,1fr)] gap-3.5 items-start">
          <aside className="surface-card p-2.5 space-y-1.5 lg:sticky lg:top-[58px] max-h-[calc(100vh-80px)] overflow-y-auto">
            <div className="text-xs font-bold px-1 mb-2" style={{ color: 'var(--muted)' }}>
              {overview?.is_dynamic_stream_batch ? '故事线' : '用户列表'}（{(overview?.users || []).length}）
            </div>
            {(overview?.users || []).map((u: any) => {
              const active = u.persona_id === activeUid;
              return (
                <button
                  key={u.persona_id}
                  className="w-full text-left p-2 rounded-lg border text-xs cursor-pointer transition-colors"
                  style={
                    active
                      ? { background: 'var(--accent)', color: '#fff', borderColor: 'var(--accent)' }
                      : { background: 'var(--sub)', color: 'var(--text)', borderColor: 'var(--border)' }
                  }
                  onClick={() => {
                    setActiveUid(u.persona_id);
                    if (overview?.is_dynamic_stream_batch) document.getElementById('dyn-lines')?.scrollIntoView({block:'start'});
                  }}
                >
                  <div className="flex items-center justify-between font-bold gap-1">
                    <span>{u.persona_id}</span>
                    <span className="flex items-center gap-1">
                      {u.issue_count > 0 ? (
                        <span
                          className="px-1 rounded text-[10px]"
                          style={active ? { background: 'rgba(255,255,255,0.25)', color: '#fff' } : { background: 'var(--err-bg)', color: 'var(--err-fg)' }}
                        >
                          问题{u.issue_count}
                        </span>
                      ) : u.annotated_count > 0 ? (
                        <span
                          className="px-1 rounded text-[10px]"
                          style={active ? { background: 'rgba(255,255,255,0.25)', color: '#fff' } : { background: 'var(--sub)', color: 'var(--muted)' }}
                        >
                          批注{u.annotated_count}
                        </span>
                      ) : null}
                      <span>{u.reviewed_count}/{u.case_count}</span>
                    </span>
                  </div>
                  <div className="opacity-85 mt-0.5 truncate">
                    {u.partition} · {u.archetype}
                  </div>
                  {lineSummaries[u.persona_id] && (
                    <div className="flex gap-1 mt-1.5 items-center font-semibold">
                      <GitBranch size={12}/>{lineSummaries[u.persona_id]}
                    </div>
                  )}
                </button>
              );
            })}
          </aside>

          {userDetail && (
            <div className="min-w-0 space-y-4">
              {/* 吸顶内部大纲：一键定位 1~5 模块，避免长页面反复滚动 */}
              <div
                className="surface-card px-3 py-2 sticky top-[49px] z-20 flex flex-wrap items-center justify-between gap-2 shadow-sm"
                style={{ background: 'var(--card)', borderColor: 'var(--border)' }}
              >
                <div className="flex flex-wrap items-center gap-1.5 text-xs">
                  <span className="font-bold mr-1" style={{ color: 'var(--muted)' }}>
                    {userDetail.persona_id} 大纲：
                  </span>
                  {((userDetail.dynamic_stream ? [
                    ['dyn-overview', '故事线概览'],
                    ['dyn-sessions', '会话一览'],
                    ['dyn-flow', '事件明细'],
                  ] : [
                    ['user-sec-1', '1. 画像与题单'],
                    ...((userDetail.causal_memory_design || []).length > 0 ? [['user-sec-2', '2. 历史依据']] : []),
                    ['user-sec-3', '3. 偏好变化'],
                    ['user-sec-4', `4. 历史记录 (${userDetail.stage_a_events.length})`],
                    ['user-sec-5', `5. 评测题 (${userDetail.cases.length})`],
                  ]) as [string, string][]).map(([secId, label]) => (
                    <button
                      key={secId}
                      className="btn-soft py-1 px-2.5 text-xs"
                      onClick={() => {
                        setShowFactorTree(false);
                        requestAnimationFrame(() => document.getElementById(secId)?.scrollIntoView({ behavior: 'smooth', block: 'start' }));
                      }}
                    >
                      {label}
                    </button>
                  ))}
                </div>
                <div className="flex items-center gap-1.5">
                  <button
                    type="button"
                    className="btn-soft py-1 px-2 text-[11px]"
                    onClick={() => { setPersonaFilter(''); setReviewFilter('all'); setViewMode('triage'); }}
                    title="返回全部用户的「问题会话列表审阅」"
                  >
                    <ArrowLeft size={11} /> 返回问题列表
                  </button>
                  {(() => {
                    const issueCnt = userDetail.cases.filter((c) => c.review?.status === 'issue').length;
                    return (
                      <>
                        {issueCnt > 0 && (
                          <button
                            type="button"
                            className="btn-accent py-1 px-2.5 text-[11px]"
                            onClick={() => openUserInTriage(userDetail.persona_id, true)}
                            title="直接切换到问题会话列表，处理该用户标为问题的题目"
                          >
                            去列表处理问题 ({issueCnt})
                          </button>
                        )}
                        <button
                          type="button"
                          className="btn-soft py-1 px-2 text-[11px] flex items-center gap-1"
                          onClick={() => setShowFactorTree((v) => !v)}
                          title="在系统内查看该样本命中的完整因子树选区与画像三层归属"
                        >
                          <GitBranch size={11} /> {showFactorTree ? '返回样本详情' : '本样本因子选区与组合'}
                        </button>
                        <button
                          type="button"
                          className="btn-soft py-1 px-2 text-[11px]"
                          onClick={() => openUserInTriage(userDetail.persona_id, false)}
                          title="在问题会话列表中只看该用户的全部评测题"
                        >
                          列表看该用户全题
                        </button>
                      </>
                    );
                  })()}
                  <button
                    className="btn-soft py-1 px-2 text-[11px]"
                    onClick={() => window.scrollTo({ top: 0, behavior: 'smooth' })}
                  >
                    ↑ 回顶部
                  </button>
                </div>
              </div>

              {/* 若用户切入「本样本因子选区与组合」子页，则在系统内原地渲染原生因子树视图 */}
              {showFactorTree && (
                <SampleFactorTreeView
                  key={userDetail.persona_id}
                  personaId={userDetail.persona_id}
                  factorPaths={userDetail.factor_paths || []}
                  alignment={userDetail.factor_alignment}
                  plannedPaths={userDetail.user_plan?.factor_paths?.length
                    ? userDetail.user_plan.factor_paths
                    : userDetail.dynamic_stream?.rebuilt_plan?.paths}
                  routing={userDetail.user_config_summary?.storyline_routing}
                  profileDerivation={userDetail.profile_derivation}
                  onBack={() => setShowFactorTree(false)}
                />
              )}

              {/* 新架构动态流式样本：直接渲染原生动态事件流工作台 */}
              {!showFactorTree && userDetail.dynamic_stream && (
                <DynamicStoryWorkbench
                  key={userDetail.persona_id}
                  initialCaseId={initialCaseId}
                  onCaseChange={onSelectCaseChange}
                  stream={userDetail.dynamic_stream as DynamicStreamPayload}
                  onOpenFactorTree={() => setShowFactorTree(true)}
                />
              )}

              {/* 旧版静态 Stage A / Stage B 样本：保持原有 5 层视图完全兼容 */}
              {!showFactorTree && !userDetail.dynamic_stream && (
              <>
              {/* 第 1 层（顶层）：用户画像、故事线配置与预分配评测题单 */}
              <div id="user-sec-1" className="surface-card p-4 space-y-3 scroll-mt-32">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-sm font-bold m-0 pl-2.5 border-l-4" style={{ borderColor: 'var(--accent)' }}>
                    1. 用户配置表与故事线规划（{userDetail.persona_id} · {userDetail.partition} 分区）
                  </h3>
                  <button
                    type="button"
                    className="btn-accent py-1 px-2.5 text-[11px] flex items-center gap-1"
                    onClick={() => setShowFactorTree(true)}
                  >
                    <GitBranch size={12} /> 查看本样本因子选区与画像归属 ({(userDetail.factor_paths || []).length})
                  </button>
                </div>
                {/* 全量用户画像与故事线选定配置总览 */}
                {(() => {
                  const cfgSum = userDetail.user_config_summary || {};
                  const sa = cfgSum.stage_a_carriers || {};
                  const sb = cfgSum.stage_b_profile || {};
                  const net = cfgSum.network_baseline || {};
                  const ft = cfgSum.frequency_thresholds || {};
                  const stageACount = sa.total ?? userDetail.stage_a_events.length;
                  const hasStoryline = stageACount > 0;
                  const routing = cfgSum.storyline_routing || {};
                  const activeMods: string[] = userDetail.sample_factor_card?.active_storyline_modules || [];
                  const hasTtl = hasStoryline && (activeMods.includes('MOD_TTL_BRANCH') || (userDetail.sample_factor_card?.ttl_days ?? 0) > 0 && activeMods.length === 0);
                  const mutedStyle = { color: 'var(--muted)', opacity: 0.72 };
                  return (
                    <div className="grid grid-cols-1 lg:grid-cols-2 gap-3 text-xs">
                      {/* 卡 1：用户画像池与套餐权限 */}
                      <div className="surface-sub p-3 space-y-1.5">
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-bold text-[12px]" style={{ color: 'var(--accent)' }}>一、用户画像池与套餐权限</span>
                          <span className="pill pill-gray text-[10px]">
                            {hasStoryline ? '画像池背景' : '仅继承身份与套餐权限'}
                          </span>
                        </div>
                        <div>
                          <strong>画像种子：</strong><code>{userDetail.profile.source_seed_id}</code> · <strong>{userDetail.profile.archetype}</strong>
                          {hasStoryline ? ` · ${cfgSum.activity_tier_cn || '-'}` : <span style={mutedStyle}> · 活跃度档位（本次无历史，不适用）</span>}
                        </div>
                        <div>
                          <strong>套餐与基线：</strong><strong>{userDetail.profile.package_cn}</strong>（体验分基线 ≥{userDetail.profile.mos_baseline}）
                          {(cfgSum.package_privileges || []).length > 0 && ` · ${(cfgSum.package_privileges || []).join(' / ')}`}
                        </div>
                        <div>
                          <strong>常用应用与活跃时段：</strong>{(cfgSum.dominant_apps || []).join('、') || '-'}
                          {hasStoryline ? ` ｜ 活跃 ${(cfgSum.active_hours || []).join(' / ') || '-'}` : ''}
                        </div>
                        {net.five_g_pct != null && (
                          <div style={hasStoryline ? undefined : mutedStyle}>
                            <strong>画像池网络特征{!hasStoryline ? '（仅画像池静态属性，未参与本次出题）' : ''}：</strong>5G 占比 {net.five_g_pct}% · 工作日占比 {net.workday_pct ?? '-'}% · 涉及基站 {net.n_cells ?? '-'} 个
                          </div>
                        )}
                        {(cfgSum.behavior_tags || []).length > 0 && (
                          <div className="flex flex-wrap items-center gap-1 pt-0.5">
                            <strong>行为特征标签：</strong>
                            {(cfgSum.behavior_tags || []).map((bt: any) => (
                              <span key={bt.id || bt.name} className="pill pill-purple" title={bt.prompt_effect || ''}>
                                {bt.name}
                              </span>
                            ))}
                          </div>
                        )}
                      </div>

                      {/* 卡 2：故事线结构与演化参数（含明确路由原因与依据路径） */}
                      <div className="surface-sub p-3 space-y-1.5">
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-bold text-[12px]" style={{ color: 'var(--accent)' }}>二、故事线时间、结构与演化参数</span>
                          <span className={`pill text-[10px] ${hasStoryline ? 'pill-blue' : 'pill-gray'}`}>
                            {routing.track_cn || (hasStoryline ? '已启用故事线' : '纯意图轨 · 0 历史')}
                          </span>
                        </div>
                        {hasStoryline ? (
                          <>
                            <div>
                              <strong>时间跨度与分布：</strong>跨度 {userDetail.sample_factor_card?.time_span_days} 天 · {userDetail.sample_factor_card?.density || '—'} · 拓扑 {userDetail.sample_factor_card?.topology || '—'}
                            </div>
                            <div>
                              <strong>演化与干扰设置：</strong>
                              {hasTtl ? (
                                <>临时调整有效期 {userDetail.sample_factor_card?.ttl_days} 天</>
                              ) : (
                                <span style={mutedStyle}>临时调整 —（未启用）</span>
                              )}
                              {' · '}
                              {cfgSum.noise_band_cn || userDetail.sample_factor_card?.noise_band || <span style={mutedStyle}>干扰 —</span>}
                              {' · '}
                              <span style={userDetail.e4_enabled ? undefined : mutedStyle}>
                                记忆积累前后对比验证{userDetail.e4_enabled ? '开启' : '未启用'}
                              </span>
                            </div>
                            <div>
                              <strong>记忆频次梯度阈值：</strong>冷启动 {(ft.cold_start || [0, 0]).join('–')} 次 · 偶发轻确认 {(ft.weak_confirm || [1, 2]).join('–')} 次 · 常用稳定 {(ft.high_freq_fastpath || [4, 6]).join('–')} 次
                            </div>
                            {(cfgSum.checkpoints || []).length > 0 && (
                              <div className="flex flex-wrap items-center gap-1 pt-0.5">
                                <strong>演进检查点：</strong>
                                {(cfgSum.checkpoints || []).map((ck: any) => (
                                  <span key={ck.label} className="pill pill-gray">{ck.cn} ({ck.timestamp})</span>
                                ))}
                              </div>
                            )}
                          </>
                        ) : (
                          <div className="space-y-1.5">
                            <div>
                              <strong>无历史原因：</strong>
                              <span>{routing.reason || '本题没有历史记录，考查能否理解当前请求并完成必要的确认。'}</span>
                            </div>
                            {(routing.evidence_paths || []).length > 0 && (
                              <div className="flex flex-wrap items-center gap-1">
                                <strong>判定依据路径：</strong>
                                {(routing.evidence_paths || []).map((ep: string) => (
                                  <span key={ep} className="pill pill-gray" title={ep}>{ep.split(' / ').slice(-2).join(' / ')}</span>
                                ))}
                              </div>
                            )}
                            <div style={mutedStyle}>
                              <strong>故事线时间 / 演化 / 频次阈值：</strong>—（纯意图无历史样本不启用）
                            </div>
                          </div>
                        )}
                      </div>

                      {/* 卡 3：单据与对话（含半结构化）载体配比与配合方式 */}
                      <div className="surface-sub p-3 space-y-1.5">
                        <div className="font-bold text-[12px]" style={{ color: 'var(--accent)' }}>三、历史单据和对话如何配合</div>
                        <div style={hasStoryline ? undefined : mutedStyle}>
                          <strong>历史记录构成（共 {stageACount} 条）：</strong>
                          {hasStoryline ? (
                            <>
                              网元单据 <strong>{sa.tickets ?? 0}</strong> 条 ＋ 自然语言对话 <strong>{sa.dialogue_nl ?? 0}</strong> 条 ＋ 半结构化对话（8 键结构）<strong>{sa.dialogue_semi ?? 0}</strong> 条（对话中半结构化占 {sa.semi_ratio_pct ?? 0}%）
                            </>
                          ) : (
                            <>—（没有历史记录）</>
                          )}
                        </div>
                        <div className="flex flex-wrap items-center gap-1" style={hasStoryline ? undefined : mutedStyle}>
                          <strong>单据与对话配合方式：</strong>
                          {(sa.coop_breakdown || []).length > 0 ? (
                            (sa.coop_breakdown || []).map((cb: any) => (
                              <span key={cb.label} className="pill pill-blue">{cb.label} × {cb.count}</span>
                            ))
                          ) : (
                            <span>—</span>
                          )}
                        </div>
                        <div>
                          <strong>Stage B 题型与模态（共 {sb.total ?? userDetail.cases.length} 题）：</strong>
                          自然语言 {sb.nl ?? 0} 题 / 半结构化 {sb.semi ?? 0} 题 · 跨天 {sb.cross_day ?? 0} 题 · 可选 KQI {sb.optional_kqi ?? 0} 题 · 错别字 {sb.typo ?? 0} 题
                        </div>
                        <div className="flex flex-wrap items-center gap-1">
                          <strong>对话交互与多轮情境：</strong>
                          {(sb.simulators || []).map((sm: any) => (
                            <span key={sm.label} className="pill pill-gray">{sm.label} × {sm.count}</span>
                          ))}
                        </div>
                      </div>

                      {/* 卡 4：说话风格、主沟通性格、基站映射与个性化表达 */}
                      <div className="surface-sub p-3 space-y-1.5">
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-bold text-[12px]" style={{ color: 'var(--accent)' }}>四、主沟通性格、说话风格与个性化表达</span>
                          <span className="pill pill-gray text-[10px]">画像素材</span>
                        </div>
                        {cfgSum.communication_personality && (
                          <div>
                            <strong>主沟通性格：</strong>
                            <span className="pill pill-purple mr-1">{cfgSum.communication_personality.label}</span>
                            <span style={{ color: 'var(--muted)' }}>{cfgSum.communication_personality.behavior}</span>
                          </div>
                        )}
                        {cfgSum.speaking_style && (
                          <div>
                            <strong>说话风格与口头禅：</strong>{cfgSum.speaking_style}
                            {(cfgSum.verbal_habits || []).length > 0 && `（常用词：${(cfgSum.verbal_habits || []).join(' / ')}）`}
                          </div>
                        )}
                        <div style={hasStoryline ? undefined : mutedStyle}>
                          <strong>基站↔场所映射{!hasStoryline ? '（本次无历史，未触发）' : ''}：</strong>
                          <code className="break-all">{JSON.stringify(userDetail.profile.location_mapping_hidden)}</code>
                        </div>
                        <div style={hasStoryline ? undefined : mutedStyle}>
                          <strong>个性化表达映射{!hasStoryline ? '（本次无历史，未触发）' : ''}：</strong>
                          <code className="break-all">{JSON.stringify(userDetail.profile.private_aliases)}</code>
                        </div>
                      </div>
                    </div>
                  );
                })()}

                <div className="space-y-2">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="text-xs font-bold" style={{ color: 'var(--muted)' }}>
                      该用户被分配的评测维度与题单（共 {userDetail.cases.length} 题 · 点击题号直达下方详情）
                    </div>
                    <span className="pill pill-blue">
                      记忆检索（M3）不单独分配主考题：凡下表「用记忆」题均在评测时自动留痕考核检索排序，免记忆题顺带核查防误引
                    </span>
                  </div>
                  <div className="overflow-x-auto">
                    <table className="data-table">
                      <thead>
                        <tr>
                          <th>题号</th>
                          <th>主要考查内容（正例或反例）</th>
                          <th>同时考查</th>
                          <th>对应下方记忆事件</th>
                          <th>记忆依赖与检索（M3）</th>
                          <th>交互类型</th>
                          <th>输入模态</th>
                          <th>会话发生阶段</th>
                          <th>分级</th>
                          <th>批注与跳转</th>
                        </tr>
                      </thead>
                      <tbody>
                        {userDetail.cases.map((c) => {
                          const sev = c.audit.severity;
                          const sevCls = sev === 'red' ? 'pill-err' : sev === 'yellow' ? 'pill-warn' : 'pill-ok';
                          const crossTxt = (c.secondary_cn || []).join('、') || '-';
                          const gMode = c.memory_guard_mode || (c.requires_memory ? 'use_memory' : 'independent_no_memory');
                          const tItems = c.target_memory_items || [];
                          const srcCnt = (c.gold_evidence_node_ids || []).length;
                          const ckptCnMap: Record<string, string> = {
                            Stage1_Freeze: '阶段一冻结',
                            During_TTL: '短期临时偏好生效期',
                            After_TTL: '短期偏好到期回归后',
                            Migration_Mid: '自然切换过渡中',
                            Migration_Promoted: '自然切换完成',
                            StageA_End: '全历史结束',
                            Stage1_Freeze_vs_StageA_End: '阶段一与全历史对照',
                          };
                          return (
                            <tr key={c.case_id}>
                              <td>
                                <button
                                  className="font-mono text-xs font-bold underline bg-transparent border-0 cursor-pointer p-0"
                                  style={{ color: 'var(--accent)' }}
                                  onClick={() => jumpToStageBCase(c.case_id)}
                                >
                                  {c.case_id}
                                </button>
                              </td>
                              <td><strong>{c.primary_cn}</strong>（{c.polarity_cn}）</td>
                              <td>{crossTxt}</td>
                              <td className="text-xs">
                                <span className={`pill ${c.linked_module_cn?.startsWith('独立意图') ? 'pill-gray' : 'pill-ok'}`}>
                                  {c.linked_module_cn || '-'}
                                </span>
                              </td>
                              <td>
                                {gMode === 'use_memory' ? (
                                  <span
                                    className="pill pill-blue"
                                    title={`目标记忆：${tItems.join('、') || '目标记忆条目'}（对应底层历史记录 ${srcCnt} 条）`}
                                  >
                                    用记忆 · 目标 {tItems.length || 1} 条（溯源 {srcCnt} 条）
                                  </span>
                                ) : gMode === 'guard_no_overapply' ? (
                                  <span className="pill pill-purple">记忆反例 · 防误用/防误写</span>
                                ) : gMode === 'cold_start_guard' ? (
                                  <span className="pill pill-gray">冷启动反例 · 防盲猜</span>
                                ) : (
                                  <span className="pill pill-gray">独立意图题</span>
                                )}
                              </td>
                              <td>{c.mode_cn || c.mode}</td>
                              <td>{c.is_opt1 ? '半结构化' : '自然语言'}</td>
                              <td><span className="pill pill-gray">{ckptCnMap[c.checkpoint_anchor] || c.checkpoint_anchor}</span></td>
                              <td>
                                <span className={`pill ${sevCls}`}>
                                  {sev === 'red' ? '红·硬错' : sev === 'yellow' ? '黄·待确认' : c.audit.manual_cleared ? '绿·已放行' : '绿·常规'}
                                </span>
                              </td>
                              <td className="whitespace-nowrap">
                                <div className="flex items-center gap-1.5">
                                  {c.review?.status === 'ok' ? (
                                    <button
                                      type="button"
                                      className="pill pill-ok cursor-pointer border-0"
                                      title={c.review?.note ? `已通过复核（历史批注：${c.review.note}）` : '已通过复核'}
                                      onClick={() => openUserInTriage(userDetail.persona_id, false, c.case_id)}
                                    >
                                      ✓ 已通过 · 列表查看 →
                                    </button>
                                  ) : c.review?.status === 'issue' ? (
                                    <button
                                      type="button"
                                      className="pill pill-err cursor-pointer border-0"
                                      title={c.review?.note || c.review?.taxonomy || '标为问题'}
                                      onClick={() => openUserInTriage(userDetail.persona_id, false, c.case_id)}
                                    >
                                      ⚠ {c.review?.taxonomy || '问题'} · 去列表修改 →
                                    </button>
                                  ) : (Boolean((c.review?.note || '').trim()) || Boolean(c.review?.taxonomy)) ? (
                                    <button
                                      type="button"
                                      className="pill pill-warn cursor-pointer border-0"
                                      title={c.review?.note || c.review?.taxonomy || '有批注'}
                                      onClick={() => openUserInTriage(userDetail.persona_id, false, c.case_id)}
                                    >
                                      💬 {c.review?.taxonomy || '有批注'} · 去列表审阅 →
                                    </button>
                                  ) : (
                                    <button
                                      type="button"
                                      className="pill pill-gray cursor-pointer border-0"
                                      onClick={() => openUserInTriage(userDetail.persona_id, false, c.case_id)}
                                    >
                                      待审 · 去列表审阅 →
                                    </button>
                                  )}
                                </div>
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                </div>
              </div>

              {/* 第 2 层：因果设计总表（定评测维度 → 应该有什么事件 → 应该形成怎样的记忆） */}
              {(userDetail.causal_memory_design || []).length > 0 && (
                <div id="user-sec-2" className="surface-card p-4 space-y-2.5 scroll-mt-32">
                  <div>
                    <h3 className="text-sm font-bold m-0 pl-2.5 border-l-4" style={{ borderColor: 'var(--accent)' }}>
                      2. 哪些历史记录会影响后续会话？
                    </h3>
                    <div className="text-xs mt-0.5" style={{ color: 'var(--muted)' }}>
                      按时间查看每段历史记录影响了哪些题目。点击编号查看详情。
                    </div>
                  </div>
                  <div className="overflow-x-auto">
                    <table className="data-table">
                      <thead>
                        <tr>
                          <th>发生时段</th>
                          <th>驱动的评测维度</th>
                          <th>相关历史事件</th>
                          <th>应该记住什么</th>
                          <th>对应历史记录与考题（点击跳转）</th>
                        </tr>
                      </thead>
                      <tbody>
                        {userDetail.causal_memory_design!.map((row: any) => (
                          <tr key={row.module_id}>
                            <td className="whitespace-nowrap text-xs">
                              <div className="font-mono font-semibold" style={{ color: 'var(--text)' }}>{row.time_span || '全周期'}</div>
                              {row.span_kind && (
                                <span className={`pill mt-1 ${row.span_kind === '贯穿多日' ? 'pill-gray' : 'pill-blue'}`}>
                                  {row.span_kind}
                                </span>
                              )}
                            </td>
                            <td className="min-w-[140px]">
                              <div className="flex flex-wrap gap-1">
                                {(row.dimensions_cn || []).map((dn: string, i: number) => (
                                  <span key={i} className="pill pill-blue">{dn}</span>
                                ))}
                              </div>
                            </td>
                            <td className="min-w-[220px] max-w-[300px] text-xs">
                              <div className="font-bold mb-0.5">{row.module_cn}</div>
                              <div style={{ color: 'var(--muted)' }}>{row.event_design}</div>
                            </td>
                            <td className="min-w-[280px] text-xs space-y-1">
                              {(row.expected_memories || []).map((mem: string, mi: number) => (
                                <div key={mi} className="surface-sub px-2 py-1">{mem}</div>
                              ))}
                            </td>
                            <td className="min-w-[210px] text-xs space-y-1.5">
                              {row.carriers?.length > 0 && (
                                <div className="flex flex-wrap gap-1">
                                  {row.carriers.map((ev: any) => (
                                    <button
                                      key={ev.node_id}
                                      className="pill pill-ok cursor-pointer"
                                      onClick={() => jumpToStageANode(ev.node_id)}
                                    >
                                      <ArrowDownRight size={11} /> {ev.node_id.replace(`${userDetail.persona_id}_`, '')} {ev.carrier_cn}
                                    </button>
                                  ))}
                                  {row.total_carrier_count > row.carriers.length && (
                                    <span className="pill pill-gray">共 {row.total_carrier_count} 条</span>
                                  )}
                                </div>
                              )}
                              {row.cases?.length > 0 && (
                                <div className="flex flex-wrap gap-1 pt-1 border-t" style={{ borderColor: 'var(--border)' }}>
                                  {row.cases.map((mc: any) => (
                                    <button
                                      key={mc.case_id}
                                      className="pill pill-purple cursor-pointer"
                                      onClick={() => jumpToStageBCase(mc.case_id)}
                                    >
                                      考题 {mc.case_id.replace(`${userDetail.persona_id}_`, '')}
                                    </button>
                                  ))}
                                </div>
                              )}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                  {(userDetail.non_memory_cases || []).length > 0 && (
                    <div className="surface-sub px-3 py-2 text-xs flex flex-wrap items-center gap-1.5">
                      <span className="font-semibold" style={{ color: 'var(--muted)' }}>
                        不依赖上述历史记忆的独立考题（{userDetail.non_memory_cases!.length} 题，考查当前请求理解、信息不足时的追问或避免误用历史记录）：
                      </span>
                      {userDetail.non_memory_cases!.map((mc: any) => (
                        <button
                          key={mc.case_id}
                          className="pill pill-purple cursor-pointer"
                          onClick={() => jumpToStageBCase(mc.case_id)}
                        >
                          {mc.case_id.replace(`${userDetail.persona_id}_`, '')} · {mc.primary_cn}（{mc.polarity_cn}）
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              )}

              {/* 第 3 层：记忆真值随时间演进时间轴（点击证据直达下方载体） */}
              <div id="user-sec-3" className="surface-card p-4 space-y-3 scroll-mt-32">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h3 className="text-sm font-bold m-0 pl-2.5 border-l-4" style={{ borderColor: 'var(--accent)' }}>
                      3. 用户偏好如何变化？
                    </h3>
                    <div className="text-xs mt-0.5" style={{ color: 'var(--muted)' }}>
                      查看偏好何时生效、更新或失效，以及对应的单据和对话。
                    </div>
                  </div>
                </div>

                {/* 全时间轴演进流 */}
                <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3">
                  {evolution.map((st: any) => {
                    const isSelected = st.checkpoint_label === activeSnapLabel;
                    return (
                      <div
                        key={st.checkpoint_label}
                        className="surface-sub p-3 text-xs space-y-2 cursor-pointer transition-all"
                        style={isSelected ? { borderColor: 'var(--accent)', boxShadow: '0 0 0 1px var(--accent)', background: 'var(--card)' } : undefined}
                        onClick={() => setActiveSnapLabel(st.checkpoint_label)}
                      >
                        <div className="flex items-center justify-between gap-1.5 flex-wrap">
                          <strong className="flex items-center gap-1" style={{ color: isSelected ? 'var(--accent)' : 'var(--text)' }}>
                            <GitCommitHorizontal size={14} /> {st.checkpoint_cn}
                          </strong>
                          <span className="pill pill-gray">{st.timestamp}</span>
                        </div>
                        <div className="text-[11px]" style={{ color: 'var(--muted)' }}>
                          截至事件 
                          <button
                            className="font-mono underline bg-transparent border-0 cursor-pointer p-0 mx-0.5"
                            style={{ color: 'var(--accent)' }}
                            onClick={(e) => { e.stopPropagation(); jumpToStageANode(st.node_id); }}
                          >
                            {st.node_id}
                          </button>
                          ｜ 活跃偏好 <strong>{st.counts.active_prefs}</strong> · 归档 <strong>{st.counts.superseded}</strong> · 有效经验 <strong>{st.counts.active_proc}</strong>
                        </div>

                        {st.changes.length === 0 ? (
                          <div className="text-[11px] italic" style={{ color: 'var(--muted)' }}>本阶段保持前期记忆基线，无新增结构变动。</div>
                        ) : (
                          <div className="space-y-1.5">
                            {st.changes.map((ch: any, ci: number) => (
                              <div key={ci} className="surface-card p-2 space-y-1">
                                <div className="flex items-center gap-1.5 flex-wrap">
                                  <span className={`pill ${CHANGE_BADGE_CLS[ch.kind] || 'pill-gray'}`}>{ch.tag}</span>
                                  {(ch.driven_by_dimensions_cn || ch.driven_by_dimensions || []).length > 0 && (
                                    <span className="pill pill-gray">← 驱动维度：{(ch.driven_by_dimensions_cn || ch.driven_by_dimensions).join('、')}</span>
                                  )}
                                  <span className="font-semibold break-all">{ch.title}</span>
                                </div>
                                <div className="text-[11px]" style={{ color: 'var(--muted)' }}>{ch.detail}</div>
                                {ch.evidences?.length > 0 && (
                                  <div className="flex flex-wrap gap-1 pt-0.5">
                                    {ch.evidences.map((ev: any) => (
                                      <button
                                        key={ev.node_id}
                                        className="pill pill-blue cursor-pointer"
                                        title={`查看历史记录 ${ev.node_id}`}
                                        onClick={(e) => { e.stopPropagation(); jumpToStageANode(ev.node_id); }}
                                      >
                                        <ArrowDownRight size={11} /> {ev.node_id.replace(`${userDetail.persona_id}_`, '')} {ev.carrier_cn}
                                      </button>
                                    ))}
                                  </div>
                                )}
                              </div>
                            ))}
                          </div>
                        )}

                        {st.filtered_noise?.length > 0 && (
                          <div className="pt-1 border-t flex flex-wrap items-center gap-1" style={{ borderColor: 'var(--border)' }}>
                            <span className="text-[11px]" style={{ color: 'var(--muted)' }}>不应记为偏好：</span>
                            {st.filtered_noise.map((fn: any) => (
                              <button
                                key={fn.node_id}
                                className="pill pill-gray cursor-pointer"
                                title={`点击定位到被过滤节点 ${fn.node_id}`}
                                onClick={(e) => { e.stopPropagation(); jumpToStageANode(fn.node_id); }}
                              >
                                {fn.node_id.replace(`${userDetail.persona_id}_`, '')} {fn.reason}
                              </button>
                            ))}
                          </div>
                        )}

                        {st.mounted_cases?.length > 0 && (
                          <div className="pt-1 border-t flex flex-wrap items-center gap-1" style={{ borderColor: 'var(--border)' }}>
                            <span className="text-[11px]" style={{ color: 'var(--muted)' }}>相关题目：</span>
                            {st.mounted_cases.map((mc: any) => (
                              <button
                                key={mc.case_id}
                                className="pill pill-purple cursor-pointer"
                                onClick={(e) => { e.stopPropagation(); jumpToStageBCase(mc.case_id); }}
                              >
                                {mc.case_id.replace(`${userDetail.persona_id}_`, '')} {mc.primary_cn}
                              </button>
                            ))}
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>

                {/* 当前选中检查点的结构化记忆全景（告别冗长 episodic_memory JSON 刷屏） */}
                {activeStep && (
                  <div className="surface-sub p-3.5 space-y-2.5 text-xs">
                    <div className="flex items-center justify-between flex-wrap gap-2">
                      <strong>当前选中时间节点记忆全景：{activeStep.checkpoint_cn}（{activeStep.timestamp}）</strong>
                      <span style={{ color: 'var(--muted)' }}>点击编号查看原始单据或对话</span>
                    </div>
                    <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-2.5">
                      <div className="surface-card p-2.5 space-y-1">
                        <div className="font-bold" style={{ color: 'var(--accent)' }}>基站↔场所绑定（{activeStep.structured_state.bindings.length}）</div>
                        {activeStep.structured_state.bindings.map((b: any) => (
                          <div key={b.cell_id} className="space-y-0.5">
                            <div><code>{b.cell_id}</code> ↔ <strong>{b.venue}</strong></div>
                            <div className="flex flex-wrap gap-1">
                              {b.evidences.map((ev: any) => (
                                <button key={ev.node_id} className="pill pill-blue cursor-pointer" onClick={() => jumpToStageANode(ev.node_id)}>
                                  {ev.node_id.replace(`${userDetail.persona_id}_`, '')} {ev.carrier_cn}
                                </button>
                              ))}
                            </div>
                          </div>
                        ))}
                      </div>

                      <div className="surface-card p-2.5 space-y-1">
                        <div className="font-bold" style={{ color: 'var(--accent)' }}>个性化表达映射（{activeStep.structured_state.expressions.length}）</div>
                        {activeStep.structured_state.expressions.length === 0 ? (
                          <div style={{ color: 'var(--muted)' }}>该节点尚未建立简称</div>
                        ) : (
                          activeStep.structured_state.expressions.map((ex: any) => (
                            <div key={ex.alias} className="flex items-center justify-between gap-1 flex-wrap">
                              <span>“{ex.alias}” → <code>{ex.target_app}</code></span>
                              {ex.evidences.map((ev: any) => (
                                <button key={ev.node_id} className="pill pill-blue cursor-pointer" onClick={() => jumpToStageANode(ev.node_id)}>
                                  {ev.node_id.replace(`${userDetail.persona_id}_`, '')}
                                </button>
                              ))}
                            </div>
                          ))
                        )}
                      </div>

                      <div className="surface-card p-2.5 space-y-1">
                        <div className="font-bold" style={{ color: 'var(--accent)' }}>程序性避错/路由经验（{activeStep.structured_state.procedural.length}）</div>
                        {activeStep.structured_state.procedural.length === 0 ? (
                          <div style={{ color: 'var(--muted)' }}>该节点尚未沉淀程序经验</div>
                        ) : (
                          activeStep.structured_state.procedural.map((pr: any) => (
                            <div key={pr.strategy_id} className="space-y-0.5 pb-1 border-b last:border-0" style={{ borderColor: 'var(--border)' }}>
                              <div>
                                <span className={`pill mr-1 ${pr.status === 'invalidated' ? 'pill-err' : 'pill-ok'}`}>
                                  {pr.status === 'invalidated' ? '已作废' : '生效中'}
                                </span>
                                <strong>{pr.action}</strong>
                              </div>
                              <div className="flex flex-wrap gap-1">
                                {pr.evidences.map((ev: any) => (
                                  <button key={ev.node_id} className="pill pill-blue cursor-pointer" onClick={() => jumpToStageANode(ev.node_id)}>
                                    {ev.node_id.replace(`${userDetail.persona_id}_`, '')} {ev.carrier_cn}
                                  </button>
                                ))}
                              </div>
                            </div>
                          ))
                        )}
                      </div>

                      <div className="surface-card p-2.5 space-y-1 md:col-span-2">
                        <div className="font-bold" style={{ color: 'var(--accent)' }}>活跃语义偏好（{activeStep.structured_state.active_prefs.length}）</div>
                        {activeStep.structured_state.active_prefs.map((p: any) => (
                          <div key={p.key} className="flex items-center justify-between gap-2 flex-wrap py-1 border-b last:border-0" style={{ borderColor: 'var(--border)' }}>
                            <div>
                              <strong>{p.key}</strong> · {p.kpi?.resolution ? `${p.kpi.resolution}P / ` : ''}{p.kpi?.rtt_ms}ms · {p.count}次（{p.status}）
                            </div>
                            <div className="flex flex-wrap gap-1">
                              {p.evidences.map((ev: any) => (
                                <button key={ev.node_id} className="pill pill-blue cursor-pointer" onClick={() => jumpToStageANode(ev.node_id)}>
                                  {ev.node_id.replace(`${userDetail.persona_id}_`, '')} {ev.carrier_cn}
                                </button>
                              ))}
                            </div>
                          </div>
                        ))}
                      </div>

                      <div className="surface-card p-2.5 space-y-1">
                        <div className="font-bold" style={{ color: 'var(--accent)' }}>已归档 / 过期失效（{activeStep.structured_state.superseded.length}）</div>
                        {activeStep.structured_state.superseded.length === 0 ? (
                          <div style={{ color: 'var(--muted)' }}>暂无归档失效项</div>
                        ) : (
                          activeStep.structured_state.superseded.map((sp: any, idx: number) => (
                            <div key={idx} className="py-0.5">
                              <span className="pill pill-warn mr-1">{sp.status}</span>
                              <span>{sp.key}</span>
                              <div className="text-[11px]" style={{ color: 'var(--muted)' }}>{sp.reason}（{sp.t_invalid}）</div>
                            </div>
                          ))
                        )}
                      </div>
                    </div>

                    {rawActiveSnap && (
                      <details className="pt-1">
                        <summary className="cursor-pointer font-semibold" style={{ color: 'var(--muted)' }}>
                          展开该节点完整原始快照 JSON（含全部情景记忆记录）
                        </summary>
                        <pre className="code-panel p-2.5 mt-1.5 max-h-72 overflow-auto">
                          {JSON.stringify(rawActiveSnap.gold_memory_state, null, 2)}
                        </pre>
                      </details>
                    )}
                  </div>
                )}
              </div>

              {/* 第 4 层（底层载体明细）：Stage A 原始单据与对话 + 配合核对 + 三联核对 */}
              <div id="user-sec-4" className="surface-card p-4 scroll-mt-32">
                <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
                  <h3 className="text-sm font-bold m-0 pl-2.5 border-l-4" style={{ borderColor: 'var(--accent)' }}>
                    4. 历史记录（{userDetail.stage_a_events.length} 条）· 单据与对话明细
                  </h3>
                  <div className="flex flex-wrap gap-1.5">
                    <button className={stageASubtab === 'stream' ? 'btn-accent py-1 text-xs' : 'btn-soft py-1 text-xs'} onClick={() => setStageASubtab('stream')}>
                      <Layers size={13} /> 原始单据与对话流
                    </button>
                    <button className={stageASubtab === 'coop' ? 'btn-accent py-1 text-xs' : 'btn-soft py-1 text-xs'} onClick={() => setStageASubtab('coop')}>
                      单据↔对话配合核对表（{userDetail.coop_rows.length} 条）
                    </button>
                    <button className={stageASubtab === 'lineage' ? 'btn-accent py-1 text-xs' : 'btn-soft py-1 text-xs'} onClick={() => setStageASubtab('lineage')}>
                      对照记忆规划、历史记录和当时的记忆状态（{userDetail.lineage_rows.length} 条）
                    </button>
                  </div>
                </div>

                {stageASubtab === 'stream' && (
                  <div className="space-y-2.5">
                    <div className="flex flex-wrap items-center gap-1.5">
                      {([
                        ['all', `全部记录 (${userDetail.stage_a_events.length})`],
                        ['dialogue', `仅看对话 (${userDetail.stage_a_events.filter((e) => e.carrier === 'dialogue').length})`],
                        ['ticket', `仅看单据 (${userDetail.stage_a_events.filter((e) => e.carrier === 'ticket').length})`],
                      ] as const).map(([k, lbl]) => (
                        <button
                          key={k}
                          className={streamCarrierFilter === k ? 'btn-accent py-0.5 px-2 text-xs' : 'btn-soft py-0.5 px-2 text-xs'}
                          onClick={() => setStreamCarrierFilter(k)}
                        >
                          {lbl}
                        </button>
                      ))}
                    </div>
                    <div className="space-y-2 max-h-[560px] overflow-y-auto pr-1">
                      {(() => {
                        const coopById = new Map((userDetail.coop_rows || []).map((r: any) => [r.node_id, r]));
                        return userDetail.stage_a_events
                        .filter((e) => streamCarrierFilter === 'all' || e.carrier === streamCarrierFilter)
                        .map((ev) => {
                          const isHi = highlightedNodeId === ev.node_id;
                          const coopInfo: any = coopById.get(ev.node_id);
                          const roleTag = coopInfo?.role_tag || (ev.carrier === 'ticket' ? '常规习惯累积单' : ev.role);
                          const isNoiseTag = ev.role === 'short_ticket_noise' || ev.role === 'parallel_unrelated_ticket' || ev.role === 'hypothetical_consult';
                          const rolePillCls = ev.run_status === 'stalling'
                            ? 'pill-err'
                            : isNoiseTag
                              ? 'pill-warn'
                              : (roleTag.includes('印证') || roleTag.includes('规律') || roleTag.includes('沉淀') || roleTag.includes('覆盖') || roleTag.includes('澄清'))
                                ? 'pill-ok'
                                : 'pill-purple';
                          return ev.carrier === 'dialogue' ? (
                            <div
                              key={ev.node_id}
                              id={`stagea-${ev.node_id}`}
                              className="surface-sub p-3 text-xs space-y-1.5 transition-all"
                              style={{
                                background: 'var(--accent-soft)',
                                outline: isHi ? '3px solid var(--accent)' : undefined,
                              }}
                            >
                              <div className="flex items-center justify-between gap-2 flex-wrap">
                                <div className="flex items-center gap-1.5 flex-wrap">
                                  <span className="pill pill-blue">{ev.input_modality === 'semi_structured_3gpp_opt1' ? '半结构化对话' : '自然语言对话'}</span>
                                  <span className={`pill ${rolePillCls}`}>{roleTag}</span>
                                  <code>{ev.node_id}</code> · {ev.timestamp} · {ev.venue}
                                </div>
                                {canEdit && (
                                  <button className="btn-soft py-0.5 px-2 text-[11px]" onClick={() => setEditingStageA(ev)}>
                                    <Edit3 size={11} /> 编辑对话
                                  </button>
                                )}
                              </div>
                              {coopInfo?.purpose && (
                                <div className="text-[11px]" style={{ color: 'var(--muted)' }}>
                                  <strong>作用：</strong>{coopInfo.purpose}
                                  {coopInfo.pairing && coopInfo.pairing !== '-' && ` ｜ 联动：${coopInfo.pairing}`}
                                </div>
                              )}
                              {(ev.dialogue_turns || []).map((t: any, idx: number) => {
                                const raw = String(t.content || '');
                                let parsedOpt1: Record<string, any> | null = null;
                                if (ev.input_modality === 'semi_structured_3gpp_opt1' && raw.trim().startsWith('{')) {
                                  try {
                                    const obj = JSON.parse(raw);
                                    if (obj && typeof obj === 'object' && !Array.isArray(obj)) parsedOpt1 = obj;
                                  } catch {
                                    parsedOpt1 = null;
                                  }
                                }
                                return parsedOpt1 ? (
                                  <div key={idx} className="space-y-1">
                                    <strong>{t.role === 'user' ? '用户（半结构化输入）' : '助手'}：</strong>
                                    <table className="data-table border" style={{ borderColor: 'var(--border)', background: 'var(--card)' }}>
                                      <tbody>
                                        {Object.entries(parsedOpt1).map(([k, v]) => (
                                          <tr key={k}>
                                            <td className="font-mono font-semibold w-36" style={{ background: 'var(--sub)', color: 'var(--muted)' }}>{k}</td>
                                            <td className="break-all">{String(v)}</td>
                                          </tr>
                                        ))}
                                      </tbody>
                                    </table>
                                  </div>
                                ) : (
                                  <div key={idx}>
                                    <strong>{t.role === 'user' ? '用户' : '助手'}：</strong>
                                    {raw}
                                  </div>
                                );
                              })}
                            </div>
                          ) : (
                            <div
                              key={ev.node_id}
                              id={`stagea-${ev.node_id}`}
                              className="surface-sub p-2.5 text-xs space-y-1.5 transition-all"
                              style={{
                                ...(ev.run_status === 'stalling' ? { background: 'var(--warn-bg)', borderColor: 'var(--warn-bd)' } : {}),
                                outline: isHi ? '3px solid var(--accent)' : undefined,
                              }}
                            >
                              <div className="flex items-center justify-between gap-2 flex-wrap">
                                <div className="flex items-center gap-1.5 flex-wrap">
                                  <span className={`pill ${ev.run_status === 'stalling' ? 'pill-err' : 'pill-gray'}`}>
                                    网元单据{ev.run_status === 'stalling' ? '·卡顿异常' : ''}
                                  </span>
                                  <span className={`pill ${rolePillCls}`}>{roleTag}</span>
                                  <code>{ev.node_id}</code> · <strong>{ev.app}</strong> ({ev.sub_service}) · 运行 {ev.ticket_payload?.start_time}～{(ev.ticket_payload?.end_time || '').slice(11, 16) || '-'}（{ev.ticket_payload?.duration_min}分钟）
                                  {(ev.ticket_payload?.uploaded_at || ev.uploaded_at) && (
                                    <span className="pill pill-gray">上报入库 {(ev.ticket_payload?.uploaded_at || ev.uploaded_at).slice(5, 16)}</span>
                                  )}
                                </div>
                                <span className="pill pill-blue">
                                  {ev.ticket_payload?.signal_quality || ev.ticket_payload?.rat_type || '信号正常'} · 基站 {ev.ticket_payload?.cell_id}
                                </span>
                              </div>
                              {coopInfo?.purpose && (
                                <div className="text-[11px]" style={{ color: 'var(--muted)' }}>
                                  <strong>作用：</strong>{coopInfo.purpose}
                                  {coopInfo.pairing && coopInfo.pairing !== '-' && ` ｜ 联动：${coopInfo.pairing}`}
                                </div>
                              )}
                              {ev.mos_audit ? (
                                <div className="flex flex-wrap items-center gap-1.5">
                                  <span className={`pill ${ev.mos_audit.reasonable ? 'pill-ok' : 'pill-err'}`}>
                                    MOS 核算 {ev.mos_audit.mos}（{ev.mos_audit.formula_group} · Q={ev.mos_audit.q} / I={ev.mos_audit.i} / V={ev.mos_audit.v} · 套餐基线 {ev.mos_audit.baseline}, {ev.mos_audit.margin >= 0 ? '+' : ''}{ev.mos_audit.margin} · {ev.mos_audit.is_stalling ? (ev.mos_audit.reasonable ? '劣化低于基线·合理' : '未低于基线·异常') : (ev.mos_audit.reasonable ? '达标合理' : '低于基线·异常')}）
                                  </span>
                                </div>
                              ) : (
                                <div><span className="pill pill-gray">非关键业务（无 MOS 评分公式）</span></div>
                              )}
                              <div className="text-[11px]" style={{ color: 'var(--muted)' }}>
                                {(() => {
                                  const rates = resolveTicketRates(ev.ticket_payload);
                                  return (
                                    <>
                                      时延 {ev.ticket_payload?.rtt_ms}ms ｜ 丢包 {ev.ticket_payload?.loss_ratio} ｜ 卡顿 {ev.ticket_payload?.stalling_duration_s}s ｜ 上行速率 {rates.ul} / 下行速率 {rates.dl}
                                      {rates.fromLegacy ? '（旧批次由总量换算）' : ''}
                                      {ev.ticket_payload?.initial_buffer_ms != null ? ` ｜ 起播缓冲 ${ev.ticket_payload.initial_buffer_ms}ms` : ''}
                                      {ev.ticket_payload?.jitter_ms != null ? ` ｜ 抖动 ${ev.ticket_payload.jitter_ms}ms` : ''}
                                    </>
                                  );
                                })()}
                              </div>
                              <details>
                                <summary className="cursor-pointer text-[11px]" style={{ color: 'var(--accent)' }}>查看被测系统收到的完整单据</summary>
                                <pre className="code-panel p-2 mt-1 max-h-48 overflow-auto">{JSON.stringify(ev.ticket_payload, null, 2)}</pre>
                              </details>
                            </div>
                          );
                        });
                      })()}
                    </div>
                  </div>
                )}

                {stageASubtab === 'coop' && (
                  <div className="overflow-x-auto max-h-[540px] overflow-y-auto">
                    <table className="data-table">
                      <thead>
                        <tr>
                          <th>记录编号 / 阶段</th>
                          <th>记录类型</th>
                          <th>该事件作用定位</th>
                          <th>与前后对话/单据配合方式</th>
                          <th>关键指标/摘要</th>
                          <th>检查</th>
                        </tr>
                      </thead>
                      <tbody>
                        {userDetail.coop_rows.map((r) => (
                          <tr key={r.node_id} style={r.status === 'err' ? { background: 'var(--err-bg)' } : undefined}>
                            <td className="whitespace-nowrap">
                              <button
                                className="font-mono underline bg-transparent border-0 cursor-pointer p-0"
                                style={{ color: 'var(--accent)' }}
                                onClick={() => jumpToStageANode(r.node_id)}
                              >
                                {r.node_id}
                              </button>
                              {r.checkpoints.map((ck) => (
                                <span key={ck} className="pill pill-purple ml-1">{ck}</span>
                              ))}
                              <div className="text-[11px]" style={{ color: 'var(--muted)' }}>{r.timestamp}</div>
                            </td>
                            <td className="whitespace-nowrap">{r.carrier_label}</td>
                            <td className="font-semibold">{r.purpose}</td>
                            <td>{r.pairing}</td>
                            <td className="text-xs">{r.detail}</td>
                            <td>
                              {r.status === 'err' ? (
                                <span className="pill pill-err">异常：{r.issues.join('；')}</span>
                              ) : (
                                <span className="pill pill-ok">一致</span>
                              )}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}

                {stageASubtab === 'lineage' && (
                  <div className="overflow-x-auto max-h-[540px] overflow-y-auto">
                    <table className="data-table">
                      <thead>
                        <tr>
                          <th>记忆层次</th>
                          <th>条目与有效区间</th>
                          <th>证据及对应记录（点击查看）</th>
                          <th>6 检查点切片轨迹</th>
                          <th>一致性</th>
                        </tr>
                      </thead>
                      <tbody>
                        {userDetail.lineage_rows.map((r, i) => (
                          <tr key={i} style={r.status === 'err' ? { background: 'var(--err-bg)' } : undefined}>
                            <td className="font-semibold whitespace-nowrap">{r.layer}</td>
                            <td>
                              <div>{r.item}</div>
                              <div className="text-[11px]" style={{ color: 'var(--muted)' }}>{r.lifecycle}</div>
                            </td>
                            <td className="text-xs space-y-1">
                              <div className="flex flex-wrap gap-1">
                                {r.evidence_ids.map((eid) => (
                                  <button key={eid} className="pill pill-blue cursor-pointer" onClick={() => jumpToStageANode(eid)}>
                                    {eid.replace(`${userDetail.persona_id}_`, '')}
                                  </button>
                                ))}
                              </div>
                              <div>{r.carrier_mix}</div>
                            </td>
                            <td className="text-[11px]">{r.snapshot_trace}</td>
                            <td>
                              {r.status === 'err' ? (
                                <span className="pill pill-err">异常：{r.issues.join('；')}</span>
                              ) : (
                                <span className="pill pill-ok">一致</span>
                              )}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>

              {/* 第 5 层：Stage B 评测题 */}
              <div id="user-sec-5" className="space-y-3 scroll-mt-32">
                {(() => {
                  const isAnnotatedCase = (c: StageBCaseRecord) =>
                    c.review?.status === 'issue' || Boolean((c.review?.note || '').trim()) || Boolean(c.review?.taxonomy);
                  const annCases = userDetail.cases.filter(isAnnotatedCase);
                  const shownCases = userCasesAnnOnly ? annCases : userDetail.cases;
                  return (
                    <>
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div>
                          <h3 className="text-sm font-bold m-0 pl-2.5 border-l-4" style={{ borderColor: 'var(--accent)' }}>
                            5. 评测题状态与答案展示（共 {userDetail.cases.length} 题{annCases.length > 0 ? ` · 含批注/问题 ${annCases.length} 题` : ''}）
                          </h3>
                          <div className="text-[11px] mt-0.5 pl-3" style={{ color: 'var(--muted)' }}>
                            此处仅作只读展示（状态与「问题会话列表审阅」实时一致）；如需批注、改状态或编辑题目，请点击每题卡片的「去列表质检批注 / 修改 →」。
                          </div>
                        </div>
                        <div className="flex items-center gap-1.5">
                          <button
                            type="button"
                            className="btn-accent py-1 px-2.5 text-xs"
                            onClick={() => openUserInTriage(userDetail.persona_id, false)}
                          >
                            去列表审阅该用户全题 →
                          </button>
                          {annCases.length > 0 && (
                            <button
                              type="button"
                              className={userCasesAnnOnly ? 'btn-accent py-1 px-2.5 text-xs' : 'btn-soft py-1 px-2.5 text-xs'}
                              onClick={() => setUserCasesAnnOnly((v) => !v)}
                            >
                              {userCasesAnnOnly ? `显示全部 (${userDetail.cases.length})` : `只看有批注/问题 (${annCases.length})`}
                            </button>
                          )}
                        </div>
                      </div>
                      {shownCases.length === 0 ? (
                        <div className="surface-card p-4 text-xs" style={{ color: 'var(--muted)' }}>
                          当前用户暂无问题标记或批注题目。
                        </div>
                      ) : (
                        shownCases.map((c, idx) => (
                          <CaseCard
                            key={c.case_id}
                            runId={runId}
                            item={c}
                            reviewer={reviewer}
                            reviewerId={reviewerId}
                            canEdit={canEdit}
                            readOnlyReview
                            focused={focusedIdx === idx}
                            onJumpTriage={(cid) => openUserInTriage(userDetail.persona_id, false, cid)}
                            onReviewUpdated={handleReviewUpdated}
                            onOpenEditor={setEditingCase}
                            onRequestReviewer={onRequestReviewer}
                          />
                        ))
                      )}
                    </>
                  );
                })()}
              </div>
              </>
              )}
            </div>
          )}
        </div>
      )}

      {showBatchIssueModal && (
        <GitHubIssueModal
          runId={runId}
          mode="batch"
          existingIssue={batchIssue}
          reviewer={reviewer}
          reviewerId={reviewerId}
          githubConfigured={githubConfigured}
          onRequestReviewer={() => onRequestReviewer?.()}
          onAnnotationsChanged={handleEditedRefresh}
          onJumpToCase={(cid) => {
            setShowBatchIssueModal(false);
            openUserInTriage('', false, cid);
          }}
          onSubmitted={(issue, meta) => {
            void loadGithubIssues();
            const actionTxt = meta.created
              ? `已创建本批 GitHub Issue #${issue.issue_number}`
              : meta.reopened
              ? `已重新打开 GitHub Issue #${issue.issue_number} 并追加本批评论`
              : `已追加本批评论到 GitHub Issue #${issue.issue_number}`;
            setIssueToast({ msg: actionTxt, url: issue.issue_url });
          }}
          onClose={() => setShowBatchIssueModal(false)}
        />
      )}

      {editingCase && canEdit && (
        <CaseEditorModal
          runId={runId}
          item={editingCase}
          reviewer={reviewer}
          onClose={() => setEditingCase(null)}
          onSaved={handleEditedRefresh}
        />
      )}

      {editingStageA && userDetail && (
        <StageADialogueEditorModal
          runId={runId}
          personaId={userDetail.persona_id}
          event={editingStageA}
          reviewer={reviewer}
          onClose={() => setEditingStageA(null)}
          onSaved={handleEditedRefresh}
        />
      )}
    </div>
  );
}
