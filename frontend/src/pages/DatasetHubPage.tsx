import { useEffect, useMemo, useState } from 'react';
import {
  BarChart3,
  BookOpen,
  CheckCircle2,
  Copy,
  Download,
  ExternalLink,
  KeyRound,
  Lock,
  Play,
  RefreshCw,
  Search,
  Send,
  Tag,
  Upload,
  Wrench,
  X,
} from 'lucide-react';
import { api, DownloadInfo, GitHubIssueRecord, GitPushResult, GitSyncResult, GitSyncStatus, RunListItem } from '../api';
import { GitHubIssueModal } from '../components/GitHubIssueModal';

interface TrainingBatchItem {
  batch_key: string;
  batch_id: string;
  is_active: boolean;
  category: string;
  stage: string;
  model: string;
  tokenizer: string;
  sample_count: number;
  unique_combinations: number;
  structure_counts: Record<string, number>;
  eval_max_similarity: number | null;
  json_bytes: number;
  jsonl_bytes: number;
  has_jsonl: boolean;
  updated_at: string;
}

interface Props {
  runs: RunListItem[];
  reviewer: string;
  reviewerId?: string;
  isAdmin?: boolean;
  adminRequired?: boolean;
  githubConfigured?: boolean;
  onRefresh: () => void;
  onOpenQa: (runId: string) => void;
  onOpenCoverage: (runId: string) => void;
  onOpenTraining?: () => void;
  onRequestReviewer?: () => void;
  onOpenAdminUnlock?: () => void;
}

const RELEASE_CN: Record<string, string> = {
  Draft: '草稿',
  Verified: '已核验',
  Released: '正式发布',
};

const JOB_STATUS_CN: Record<string, string> = {
  queued: '排队中',
  running: '运行中',
  completed: '已完成',
  failed: '失败',
};

export function DatasetHubPage({
  runs,
  reviewer,
  reviewerId = '',
  isAdmin = true,
  adminRequired = false,
  githubConfigured = false,
  onRefresh,
  onOpenQa,
  onOpenCoverage,
  onOpenTraining,
  onRequestReviewer,
  onOpenAdminUnlock,
}: Props) {
  const [hubSection, setHubSection] = useState<'eval' | 'train'>('eval');
  const [trainingBatches, setTrainingBatches] = useState<TrainingBatchItem[]>([]);
  const [trainingLoading, setTrainingLoading] = useState(false);
  const [statusFilter, setStatusFilter] = useState<'all' | 'Draft' | 'Verified' | 'Released'>('all');
  const [q, setQ] = useState('');
  const [cardData, setCardData] = useState<Record<string, any> | null>(null);
  const [downloadInfo, setDownloadInfo] = useState<DownloadInfo | null>(null);
  const [copiedCurl, setCopiedCurl] = useState(false);
  const [releaseRun, setReleaseRun] = useState<RunListItem | null>(null);
  const [relForm, setRelForm] = useState({ release_status: 'Verified', release_tag: '', release_notes: '', owner: '' });
  const [copied, setCopied] = useState(false);

  // Git sync state (admin only)
  const [gitStatus, setGitStatus] = useState<GitSyncStatus | null>(null);
  const [gitPulling, setGitPulling] = useState(false);
  const [gitPushing, setGitPushing] = useState(false);
  const [gitBanner, setGitBanner] = useState<{ ok: boolean; msg: string } | null>(null);

  // Batch-level GitHub issue modal
  const [issueRunId, setIssueRunId] = useState<string | null>(null);
  const [batchIssueMap, setBatchIssueMap] = useState<Record<string, GitHubIssueRecord | null>>({});
  const [issueToast, setIssueToast] = useState<{ msg: string; url: string } | null>(null);

  // Integrated batch generation launcher with custom API URL & Token
  const [showLauncher, setShowLauncher] = useState(false);
  const [llmDefaults, setLlmDefaults] = useState<Record<string, any>>({});
  const [jobs, setJobs] = useState<Array<Record<string, any>>>([]);
  const [presetId, setPresetId] = useState('smoke_6');
  const [dryRun, setDryRun] = useState(true);
  const [newRunId, setNewRunId] = useState('');
  const [maxUsers, setMaxUsers] = useState('');
  const [semiRatio, setSemiRatio] = useState('');
  const [seed, setSeed] = useState('');
  const [customBaseUrl, setCustomBaseUrl] = useState('');
  const [customApiKey, setCustomApiKey] = useState('');
  const [customGenModel, setCustomGenModel] = useState('');
  const [customJudgeModel, setCustomJudgeModel] = useState('');
  const [launching, setLaunching] = useState(false);
  const [launchErr, setLaunchErr] = useState('');

  useEffect(() => {
    setTrainingLoading(true);
    fetch('/api/intent-training/batches')
      .then((r) => (r.ok ? r.json() : { items: [] }))
      .then((d) => setTrainingBatches(Array.isArray(d.items) ? d.items : []))
      .catch(() => setTrainingBatches([]))
      .finally(() => setTrainingLoading(false));
  }, []);

  useEffect(() => {
    if (!isAdmin) return;
    api.getLlmDefaults().then(setLlmDefaults).catch(() => {});
    api.listJobs().then((r) => setJobs(r.items)).catch(() => {});
    api.getGitSyncStatus().then(setGitStatus).catch(() => {});
  }, [isAdmin]);

  async function handleGitPull() {
    setGitPulling(true);
    setGitBanner(null);
    try {
      const res: GitSyncResult = await api.triggerGitSync();
      const addedTxt = res.added_runs.length ? ` · 新增批次：${res.added_runs.join('、')}` : '';
      const frontTxt = res.frontend_changed ? '（检测到前端源码变更，建议重编 frontend）' : '';
      setGitBanner({
        ok: true,
        msg: res.already_up_to_date
          ? `仓库 ${res.branch} @ ${res.head_commit} 已是最新，当前共 ${res.total_runs} 个批次`
          : `同步完成：${res.before_commit} → ${res.head_commit}${addedTxt}${frontTxt}`,
      });
      const st = await api.getGitSyncStatus();
      setGitStatus(st);
      onRefresh();
    } catch (e: any) {
      setGitBanner({ ok: false, msg: e?.message || 'git pull 失败' });
    } finally {
      setGitPulling(false);
    }
  }

  async function handleGitPush() {
    setGitPushing(true);
    setGitBanner(null);
    try {
      const res: GitPushResult = await api.triggerGitPush({ editor: reviewer || reviewerId });
      setGitBanner({
        ok: true,
        msg: res.pushed
          ? `已提交并推送 runs 修订至 origin/${res.branch}（${res.head_commit}）`
          : res.output || '当前没有待推送的数据修订',
      });
      const st = await api.getGitSyncStatus();
      setGitStatus(st);
      onRefresh();
    } catch (e: any) {
      setGitBanner({ ok: false, msg: e?.message || '推送远程失败' });
    } finally {
      setGitPushing(false);
    }
  }

  useEffect(() => {
    if (!runs.length) return;
    Promise.all(
      runs.map((r) =>
        api
          .listGitHubIssues(r.run_id)
          .then((res) => [r.run_id, res.items.find((it) => it.scope_type === 'batch') || null] as const)
          .catch(() => [r.run_id, null] as const)
      )
    ).then((pairs) => {
      const m: Record<string, GitHubIssueRecord | null> = {};
      for (const [rid, it] of pairs) m[rid] = it;
      setBatchIssueMap(m);
    });
  }, [runs]);

  useEffect(() => {
    const running = jobs.some((j) => j.status === 'queued' || j.status === 'running');
    if (!running) return;
    const t = window.setInterval(async () => {
      const r = await api.listJobs();
      setJobs(r.items);
      if (!r.items.some((j) => j.status === 'queued' || j.status === 'running')) {
        onRefresh();
      }
    }, 2000);
    return () => window.clearInterval(t);
  }, [jobs, onRefresh]);

  const filtered = useMemo(() => {
    const low = q.trim().toLowerCase();
    return runs.filter((r) => {
      if (statusFilter !== 'all' && r.release_status !== statusFilter) return false;
      if (low && !`${r.run_id} ${r.release_tag} ${r.owner} ${r.paradigm_id}`.toLowerCase().includes(low)) return false;
      return true;
    });
  }, [runs, statusFilter, q]);

  const kpis = useMemo(() => {
    const totalCases = runs.reduce((a, r) => a + r.total_sessions, 0);
    const totalReviewed = runs.reduce((a, r) => a + r.reviewed_count, 0);
    const released = runs.filter((r) => r.release_status === 'Released').length;
    const verified = runs.filter((r) => r.release_status === 'Verified').length;
    return { totalCases, totalReviewed, released, verified };
  }, [runs]);

  async function handleLaunch() {
    setLaunching(true);
    setLaunchErr('');
    try {
      await api.launchJob({
        paradigm_id: 'network_assurance',
        preset_id: presetId,
        run_id: newRunId.trim(),
        dry_run: dryRun,
        max_users: maxUsers ? Number(maxUsers) : null,
        semi_structured_ratio: semiRatio ? Number(semiRatio) : null,
        seed: seed ? Number(seed) : null,
        llm_base_url: dryRun ? '' : customBaseUrl.trim(),
        llm_api_key: dryRun ? '' : customApiKey.trim(),
        llm_generator_model: dryRun ? '' : customGenModel.trim(),
        llm_judge_model: dryRun ? '' : customJudgeModel.trim(),
      });
      setNewRunId('');
      setCustomApiKey('');
      const r = await api.listJobs();
      setJobs(r.items);
    } catch (e: any) {
      setLaunchErr(e.message || '启动失败');
    } finally {
      setLaunching(false);
    }
  }

  async function openCard(runId: string) {
    setDownloadInfo(null);
    setCopiedCurl(false);
    setCopied(false);
    const [data, dinfo] = await Promise.all([
      api.getRunOverview(runId),
      api.getDownloadInfo(runId, 'agent_eval').catch(() => null),
    ]);
    setCardData(data);
    setDownloadInfo(dinfo);
  }

  function openRelease(r: RunListItem) {
    setReleaseRun(r);
    setRelForm({
      release_status: r.release_status,
      release_tag: r.release_tag || '',
      release_notes: r.release_notes || '',
      owner: r.owner || reviewer || '',
    });
  }

  async function saveRelease() {
    if (!releaseRun) return;
    await api.updateRelease(releaseRun.run_id, relForm);
    setReleaseRun(null);
    onRefresh();
  }

  return (
    <div className="space-y-4">
      {issueToast && (
        <div
          className="fixed top-14 right-5 z-[60] max-w-md surface-card px-4 py-3 flex items-center justify-between gap-3 text-xs shadow-xl"
          style={{ borderColor: 'var(--ok-bd)', background: 'var(--ok-bg)', color: 'var(--ok-fg)' }}
        >
          <span className="font-bold">✓ {issueToast.msg}</span>
          <div className="flex items-center gap-1.5 shrink-0">
            <a className="btn-soft py-1 px-2 text-xs no-underline" href={issueToast.url} target="_blank" rel="noreferrer">
              <ExternalLink size={12} /> 查看 Issue
            </a>
            <button type="button" className="btn-soft py-1 px-1.5" onClick={() => setIssueToast(null)}>
              <X size={12} />
            </button>
          </div>
        </div>
      )}

      {gitBanner && (
        <div
          className="surface-card px-4 py-2.5 flex items-center justify-between gap-2 text-xs"
          style={
            gitBanner.ok
              ? { borderColor: 'var(--ok-bd)', background: 'var(--ok-bg)', color: 'var(--ok-fg)' }
              : { borderColor: 'var(--err-bd)', background: 'var(--err-bg)', color: 'var(--err-fg)' }
          }
        >
          <span className="font-semibold">{gitBanner.msg}</span>
          <button type="button" className="btn-soft py-0.5 px-1.5" onClick={() => setGitBanner(null)}>
            <X size={12} />
          </button>
        </div>
      )}

      {/* 顶层分区切换：评测集批次与训练集批次严格隔离 */}
      <div className="surface-card p-3 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <button
            type="button"
            className={hubSection === 'eval' ? 'btn-accent text-xs' : 'btn-soft text-xs'}
            onClick={() => setHubSection('eval')}
          >
            评测集批次（{runs.length}）
          </button>
          <button
            type="button"
            className={hubSection === 'train' ? 'btn-accent text-xs' : 'btn-soft text-xs'}
            onClick={() => setHubSection('train')}
          >
            训练集批次（{trainingBatches.length}）
          </button>
        </div>
        <span className="text-xs" style={{ color: 'var(--muted)' }}>
          {hubSection === 'eval'
            ? '评测集分区：用于模型能力验收与人工质检，与训练集严格隔离'
            : '训练集分区：用于分级意图路由等模型训练，不计入评测批次'}
        </span>
      </div>

      {hubSection === 'train' && (
        <div className="space-y-4">
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
            <div className="surface-card p-3.5">
              <div className="text-xs" style={{ color: 'var(--muted)' }}>已纳管训练批次</div>
              <div className="text-2xl font-bold mt-0.5">{trainingBatches.length} 个</div>
            </div>
            <div className="surface-card p-3.5">
              <div className="text-xs" style={{ color: 'var(--muted)' }}>当前活跃样本量</div>
              <div className="text-2xl font-bold mt-0.5" style={{ color: 'var(--accent)' }}>
                {trainingBatches[0]?.sample_count ?? 0} 条
              </div>
            </div>
            <div className="surface-card p-3.5">
              <div className="text-xs" style={{ color: 'var(--muted)' }}>覆盖唯一业务组合</div>
              <div className="text-2xl font-bold mt-0.5" style={{ color: 'var(--ok-fg)' }}>
                {trainingBatches[0]?.unique_combinations ?? 0} 种
              </div>
            </div>
            <div className="surface-card p-3.5">
              <div className="text-xs" style={{ color: 'var(--muted)' }}>与评测集最高字面相似度</div>
              <div className="text-2xl font-bold mt-0.5">
                {trainingBatches[0]?.eval_max_similarity != null
                  ? `${(trainingBatches[0].eval_max_similarity * 100).toFixed(1)}%`
                  : '—'}
              </div>
            </div>
          </div>

          <div className="surface-card overflow-hidden">
            <div className="px-4 py-3 border-b flex items-center justify-between gap-2" style={{ borderColor: 'var(--border)' }}>
              <div>
                <h2 className="text-sm font-bold m-0">分级意图路由训练集批次</h2>
                <p className="text-xs m-0 mt-0.5" style={{ color: 'var(--muted)' }}>
                  支持一键直接下载 JSONL、完整 JSON 或打包 ZIP，与上方评测集批次完全隔离管理。
                </p>
              </div>
              {onOpenTraining && (
                <button type="button" className="btn-soft text-xs" onClick={onOpenTraining}>
                  前往训练集浏览 →
                </button>
              )}
            </div>

            {trainingLoading ? (
              <div className="p-6 text-xs" style={{ color: 'var(--muted)' }}>正在加载训练批次列表…</div>
            ) : trainingBatches.length === 0 ? (
              <div className="p-6 text-xs" style={{ color: 'var(--muted)' }}>当前暂无可下载的训练集批次。</div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-xs border-collapse">
                  <thead>
                    <tr className="text-left border-b" style={{ borderColor: 'var(--border)', color: 'var(--muted)' }}>
                      <th className="py-2.5 px-4">训练批次</th>
                      <th className="py-2.5 px-3">任务类型 / 状态</th>
                      <th className="py-2.5 px-3">样本量与结构分布</th>
                      <th className="py-2.5 px-3">模型与体积</th>
                      <th className="py-2.5 px-4 text-right">直接下载与查看</th>
                    </tr>
                  </thead>
                  <tbody>
                    {trainingBatches.map((tb) => (
                      <tr key={tb.batch_key} className="border-b" style={{ borderColor: 'var(--border)' }}>
                        <td className="py-3 px-4 align-top">
                          <div className="flex items-center gap-1.5 flex-wrap">
                            <strong className="font-mono">{tb.batch_id}</strong>
                            {tb.is_active && <span className="pill pill-ok">当前活跃</span>}
                          </div>
                          <div className="mt-1" style={{ color: 'var(--muted)' }}>{tb.updated_at}</div>
                        </td>
                        <td className="py-3 px-3 align-top">
                          <div><span className="pill pill-blue">{tb.category}</span></div>
                          {tb.stage && <div className="mt-1" style={{ color: 'var(--muted)' }}>{tb.stage}</div>}
                        </td>
                        <td className="py-3 px-3 align-top">
                          <div>
                            <strong>{tb.sample_count} 条</strong> · {tb.unique_combinations} 种唯一组合
                          </div>
                          <div className="mt-1 flex flex-wrap gap-1">
                            {Object.entries(tb.structure_counts).map(([k, v]) => (
                              <span key={k} className="pill pill-gray">{k} {v}</span>
                            ))}
                          </div>
                        </td>
                        <td className="py-3 px-3 align-top">
                          <div className="font-mono">{tb.model || '—'}</div>
                          <div className="mt-1" style={{ color: 'var(--muted)' }}>
                            JSONL {(tb.jsonl_bytes / 1048576).toFixed(1)} MB · JSON {(tb.json_bytes / 1048576).toFixed(1)} MB
                          </div>
                        </td>
                        <td className="py-3 px-4 align-top">
                          <div className="flex items-center justify-end gap-1.5 flex-wrap">
                            {tb.has_jsonl && (
                              <a
                                className="btn-accent py-1 px-2.5 text-xs no-underline inline-flex items-center gap-1"
                                href={`/api/intent-training/download?batch=${encodeURIComponent(tb.batch_key)}&fmt=jsonl`}
                              >
                                <Download size={12} /> JSONL
                              </a>
                            )}
                            <a
                              className="btn-soft py-1 px-2.5 text-xs no-underline inline-flex items-center gap-1"
                              href={`/api/intent-training/download?batch=${encodeURIComponent(tb.batch_key)}&fmt=json`}
                            >
                              <Download size={12} /> JSON
                            </a>
                            <a
                              className="btn-soft py-1 px-2.5 text-xs no-underline inline-flex items-center gap-1"
                              href={`/api/intent-training/download?batch=${encodeURIComponent(tb.batch_key)}&fmt=zip`}
                            >
                              <Download size={12} /> ZIP
                            </a>
                            {onOpenTraining && tb.is_active && (
                              <button type="button" className="btn-soft py-1 px-2 text-xs" onClick={onOpenTraining}>
                                浏览
                              </button>
                            )}
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      )}

      {hubSection === 'eval' && <>
      {!isAdmin && adminRequired && runs.length === 0 && (
        <div className="surface-card p-6 flex flex-wrap items-center justify-between gap-3">
          <div className="space-y-1">
            <h2 className="text-base font-bold m-0">当前暂无已正式发布的数据批次</h2>
            <p className="text-xs m-0" style={{ color: 'var(--muted)' }}>
              普通用户仅可浏览和下载状态为「正式发布 (Released)」的数据集；如果您是维护者，请切换账号使用管理员登录以查看草稿并发布版本。
            </p>
          </div>
          {onOpenAdminUnlock && (
            <button type="button" className="btn-accent text-xs" onClick={onOpenAdminUnlock}>
              <Lock size={13} /> 切换为管理员登录
            </button>
          )}
        </div>
      )}

      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        <div className="surface-card p-3.5">
          <div className="text-xs" style={{ color: 'var(--muted)' }}>已纳管数据批次</div>
          <div className="text-2xl font-bold mt-0.5">{runs.length} 个</div>
        </div>
        <div className="surface-card p-3.5">
          <div className="text-xs" style={{ color: 'var(--muted)' }}>正式发布 / 已核验</div>
          <div className="text-2xl font-bold mt-0.5" style={{ color: 'var(--ok-fg)' }}>
            {kpis.released} / {kpis.verified}
          </div>
        </div>
        <div className="surface-card p-3.5">
          <div className="text-xs" style={{ color: 'var(--muted)' }}>累计沉淀评测题</div>
          <div className="text-2xl font-bold mt-0.5">{kpis.totalCases} 题</div>
        </div>
        <div className="surface-card p-3.5">
          <div className="text-xs" style={{ color: 'var(--muted)' }}>已人工质检复核</div>
          <div className="text-2xl font-bold mt-0.5" style={{ color: 'var(--accent)' }}>{kpis.totalReviewed} 题</div>
        </div>
      </div>

      {/* 可折叠的在线生成新批次面板（仅管理员可见） */}
      {isAdmin && (
        <div className="surface-card p-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-base font-bold m-0 pl-2.5 border-l-4" style={{ borderColor: 'var(--accent)' }}>
              发起新批次数据生成
            </h2>
            <div className="text-xs mt-0.5" style={{ color: 'var(--muted)' }}>
              默认沿用当前环境配置的模型接口与密钥；如需切换第三方模型，可在「真实大模型」模式下自由填写接口地址与密钥。
            </div>
          </div>
          <button className={showLauncher ? 'btn-soft' : 'btn-accent'} onClick={() => setShowLauncher((v) => !v)}>
            <Play size={13} /> {showLauncher ? '收起生成面板' : '新建数据批次'}
          </button>
        </div>

        {showLauncher && (
          <div className="mt-4 pt-3 border-t space-y-3" style={{ borderColor: 'var(--border)' }}>
            {launchErr && <div className="p-2.5 rounded text-xs" style={{ background: 'var(--err-bg)', color: 'var(--err-fg)' }}>{launchErr}</div>}
            <div className="grid grid-cols-2 md:grid-cols-6 gap-3 text-xs">
              <label className="flex flex-col gap-1">
                <span>规模方案</span>
                <select className="inp-soft" value={presetId} onChange={(e) => setPresetId(e.target.value)}>
                  <option value="smoke_6">6 人冒烟验证</option>
                  <option value="minimal_20">20 人最小全覆盖</option>
                  <option value="full_200">200 人全量基准</option>
                </select>
              </label>
              <label className="flex flex-col gap-1">
                <span>执行模式</span>
                <select className="inp-soft" value={dryRun ? 'dry' : 'real'} onChange={(e) => setDryRun(e.target.value === 'dry')}>
                  <option value="dry">离线模拟（不调模型）</option>
                  <option value="real">真实大模型生成</option>
                </select>
              </label>
              <label className="flex flex-col gap-1">
                <span>批次名称（可选）</span>
                <input className="inp-soft" placeholder="留空自动按时间命名" value={newRunId} onChange={(e) => setNewRunId(e.target.value)} />
              </label>
              <label className="flex flex-col gap-1">
                <span>覆盖人数（可选）</span>
                <input className="inp-soft" type="number" min={1} max={500} value={maxUsers} onChange={(e) => setMaxUsers(e.target.value)} />
              </label>
              <label className="flex flex-col gap-1">
                <span>半结构化占比 (0-1)</span>
                <input className="inp-soft" type="number" step={0.05} min={0} max={1} value={semiRatio} onChange={(e) => setSemiRatio(e.target.value)} />
              </label>
              <label className="flex flex-col gap-1">
                <span>随机种子（可选）</span>
                <input className="inp-soft" type="number" value={seed} onChange={(e) => setSeed(e.target.value)} />
              </label>
            </div>

            {!dryRun && (
              <div className="surface-sub p-3 space-y-2.5 text-xs">
                <div className="flex items-center justify-between flex-wrap gap-2">
                  <strong className="flex items-center gap-1.5">
                    <KeyRound size={13} /> 模型接口与访问密钥（留空使用系统配置，自定义密钥仅本次使用，不写入磁盘）
                  </strong>
                  <span className={`pill ${llmDefaults.has_default_key ? 'pill-ok' : 'pill-warn'}`}>
                    {llmDefaults.has_default_key ? '默认密钥已就绪' : '未检测到默认密钥，请填写下方密钥'}
                  </span>
                </div>
                <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-3">
                  <label className="flex flex-col gap-1">
                    <span>API 接口地址（留空用默认）</span>
                    <input
                      className="inp-soft font-mono"
                      placeholder={llmDefaults.base_url || 'https://dashscope.aliyuncs.com/compatible-mode/v1'}
                      value={customBaseUrl}
                      onChange={(e) => setCustomBaseUrl(e.target.value)}
                    />
                  </label>
                  <label className="flex flex-col gap-1">
                    <span>API Token 密钥（留空用默认）</span>
                    <input
                      className="inp-soft font-mono"
                      type="password"
                      placeholder="留空沿用当前环境已配置密钥"
                      value={customApiKey}
                      onChange={(e) => setCustomApiKey(e.target.value)}
                    />
                  </label>
                  <label className="flex flex-col gap-1">
                    <span>文本生成模型（可选覆盖）</span>
                    <input
                      className="inp-soft font-mono"
                      placeholder={llmDefaults.generator_model || 'deepseek-v4.1-flash'}
                      value={customGenModel}
                      onChange={(e) => setCustomGenModel(e.target.value)}
                    />
                  </label>
                  <label className="flex flex-col gap-1">
                    <span>质量抽检模型（可选覆盖）</span>
                    <input
                      className="inp-soft font-mono"
                      placeholder={llmDefaults.judge_model || 'qwen3.7-plus'}
                      value={customJudgeModel}
                      onChange={(e) => setCustomJudgeModel(e.target.value)}
                    />
                  </label>
                </div>
              </div>
            )}

            <div className="flex items-center gap-2">
              <button className="btn-accent" disabled={launching} onClick={handleLaunch}>
                <Play size={13} /> {launching ? '启动中...' : '立即启动生成'}
              </button>
              <button className="btn-soft" onClick={() => api.listJobs().then((r) => setJobs(r.items))}>
                <RefreshCw size={13} /> 刷新任务列表
              </button>
            </div>

            {jobs.length > 0 && (
              <div className="space-y-2 pt-2">
                <div className="text-xs font-bold" style={{ color: 'var(--muted)' }}>最近生成任务（{jobs.length} 条）</div>
                {jobs.slice(0, 5).map((j) => (
                  <div key={j.job_id} className="surface-sub p-2.5 text-xs space-y-1.5">
                    <div className="flex items-center justify-between flex-wrap gap-2">
                      <div className="flex items-center gap-2">
                        <span className={`pill ${j.status === 'completed' ? 'pill-ok' : j.status === 'failed' ? 'pill-err' : 'pill-warn'}`}>
                          {JOB_STATUS_CN[j.status] || j.status}
                        </span>
                        <strong className="font-mono">{j.run_id}</strong>
                        <span className="pill pill-gray">{j.dry_run ? '离线模拟' : '真实大模型'}</span>
                        <span style={{ color: 'var(--muted)' }}>{j.created_at}</span>
                      </div>
                      {j.status === 'completed' && (
                        <button className="btn-accent py-0.5 px-2 text-xs" onClick={() => onOpenQa(j.run_id)}>
                          打开该批次去质检
                        </button>
                      )}
                    </div>
                    {j.error_message && <div style={{ color: 'var(--err-fg)' }}>异常：{j.error_message}</div>}
                    <pre className="code-panel p-2 max-h-28 overflow-auto">{(j.logs || []).join('\n')}</pre>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </div>
      )}

      {/* 历史批次整合管理表 */}
      <div className="surface-card p-4">
        <div className="flex flex-wrap items-center justify-between gap-3 mb-3">
          <h2 className="text-base font-bold m-0 pl-2.5 border-l-4" style={{ borderColor: 'var(--accent)' }}>
            历史生成数据批次总览（共 {filtered.length} 批）
          </h2>
          <div className="flex flex-wrap items-center gap-2">
            {isAdmin && (
              <>
                <button
                  type="button"
                  className="btn-soft py-1 px-2.5 text-xs"
                  disabled={gitPulling}
                  onClick={handleGitPull}
                  title={
                    gitStatus
                      ? `分支 ${gitStatus.branch || '-'} @ ${gitStatus.head_commit || '-'} · Webhook ${gitStatus.webhook_configured ? '已配置' : '未配置'}`
                      : '从 GitHub 仓库拉取最新数据与代码 (git pull --ff-only)'
                  }
                >
                  <RefreshCw size={12} className={gitPulling ? 'animate-spin' : ''} />
                  {gitPulling ? '拉取中...' : `拉取仓库更新${gitStatus?.head_commit ? ` (${gitStatus.head_commit})` : ''}`}
                </button>
                <button
                  type="button"
                  disabled={gitPushing}
                  onClick={handleGitPush}
                  className={`py-1 px-2.5 text-xs ${
                    (gitStatus?.dirty_files_count || 0) > 0 || (gitStatus?.ahead_count || 0) > 0
                      ? 'btn-accent'
                      : 'btn-soft'
                  }`}
                  title="仅提交 runs/ 下通过在线编辑改动的数据集文件并推送至 GitHub 远程仓库"
                >
                  <Upload size={12} />
                  {gitPushing
                    ? '推送中...'
                    : (gitStatus?.dirty_runs?.length || 0) > 0
                    ? `推送数据修订 (${gitStatus?.dirty_runs?.length}批)`
                    : (gitStatus?.ahead_count || 0) > 0
                    ? `推送本地提交 (${gitStatus?.ahead_count})`
                    : '推送数据修订'}
                </button>
              </>
            )}
            {([
              ['all', '全部状态'],
              ['Released', '正式发布'],
              ['Verified', '已核验'],
              ['Draft', '草稿'],
            ] as const).map(([st, lbl]) => (
              <button
                key={st}
                className={statusFilter === st ? 'btn-accent py-1 text-xs' : 'btn-soft py-1 text-xs'}
                onClick={() => setStatusFilter(st)}
              >
                {lbl}
              </button>
            ))}
            <div className="relative">
              <Search size={13} className="absolute left-2.5 top-2" style={{ color: 'var(--muted)' }} />
              <input
                className="inp-soft pl-7 w-52 text-xs"
                placeholder="搜批次名 / 版本标签..."
                value={q}
                onChange={(e) => setQ(e.target.value)}
              />
            </div>
          </div>
        </div>

        <div className="overflow-x-auto">
          <table className="data-table">
            <thead>
              <tr>
                <th>批次名称 / 标签</th>
                <th>发布状态</th>
                <th>规模（人/题）</th>
                <th>模式覆盖 / 防泄露</th>
                <th>红 / 黄 / 绿</th>
                <th>人工复核进度</th>
                <th>操作（质检 · 覆盖分析 · 分发）</th>
              </tr>
            </thead>
            <tbody>
              {filtered.map((r) => {
                const pct = r.total_sessions ? Math.round((r.reviewed_count / r.total_sessions) * 100) : 0;
                const stCls =
                  r.release_status === 'Released' ? 'pill-ok' : r.release_status === 'Verified' ? 'pill-blue' : 'pill-gray';
                return (
                  <tr key={r.run_id}>
                    <td>
                      <div className="font-mono font-bold text-xs">{r.run_id}</div>
                      <div className="flex flex-wrap gap-1 mt-1">
                        <span className="pill pill-gray">协议 v{r.schema_version}</span>
                        {r.dry_run && <span className="pill pill-warn">离线模拟</span>}
                        {r.release_tag && <span className="pill pill-purple">{r.release_tag}</span>}
                      </div>
                    </td>
                    <td>
                      <span className={`pill ${stCls}`}>{RELEASE_CN[r.release_status] || r.release_status}</span>
                      {r.owner && <div className="text-[11px] mt-1" style={{ color: 'var(--muted)' }}>负责人：{r.owner}</div>}
                    </td>
                    <td className="whitespace-nowrap">
                      <strong>{r.total_users}</strong> 人 / <strong>{r.total_sessions}</strong> 题
                    </td>
                    <td className="whitespace-nowrap text-xs">
                      <div>覆盖 {r.covered_modes_count} 种模式</div>
                      <div style={{ color: r.reload_isolation_errors === 0 ? 'var(--ok-fg)' : 'var(--err-fg)' }}>
                        {r.reload_isolation_errors === 0 ? '✓ 零泄露通过' : `⚠ ${r.reload_isolation_errors} 项泄露`}
                      </div>
                    </td>
                    <td className="whitespace-nowrap">
                      <span className="pill pill-err mr-1">红{r.red_count}</span>
                      <span className="pill pill-warn mr-1">黄{r.yellow_count}</span>
                      <span className="pill pill-ok">绿{r.green_count}</span>
                    </td>
                    <td className="min-w-[130px]">
                      <div className="text-xs flex justify-between mb-1">
                        <span>{r.reviewed_count}/{r.total_sessions}</span>
                        <span style={{ color: r.issue_count ? 'var(--err-fg)' : 'var(--muted)' }}>
                          {r.issue_count ? `问题 ${r.issue_count}` : `${pct}%`}
                        </span>
                      </div>
                      <div className="h-2 rounded-full overflow-hidden border" style={{ background: 'var(--sub)', borderColor: 'var(--border)' }}>
                        <div className="h-full" style={{ width: `${pct}%`, background: 'var(--accent)' }} />
                      </div>
                    </td>
                    <td>
                      <div className="flex flex-wrap gap-1.5">
                        <button className="btn-accent py-1 px-2 text-xs" onClick={() => onOpenQa(r.run_id)}>
                          <Wrench size={12} /> {isAdmin ? '质检编辑' : '查看题目'}
                        </button>
                        <button className="btn-soft py-1 px-2 text-xs" onClick={() => onOpenCoverage(r.run_id)}>
                          <BarChart3 size={12} /> 覆盖分析
                        </button>
                        <button className="btn-soft py-1 px-2 text-xs" onClick={() => setIssueRunId(r.run_id)}>
                          <Send size={12} /> 批次 Issue{batchIssueMap[r.run_id] ? ` #${batchIssueMap[r.run_id]?.issue_number}` : ''}
                        </button>
                        {isAdmin && (
                          <button className="btn-soft py-1 px-2 text-xs" onClick={() => openRelease(r)}>
                            <Tag size={12} /> 打标
                          </button>
                        )}
                        <button className="btn-soft py-1 px-2 text-xs" onClick={() => openCard(r.run_id)}>
                          <BookOpen size={12} /> 下载与说明
                        </button>
                        <a
                          className="btn-soft py-1 px-2 text-xs no-underline"
                          href={`/api/runs/${encodeURIComponent(r.run_id)}/download?bundle=agent_eval`}
                        >
                          <Download size={12} /> 被测包
                        </a>
                        <a
                          className="btn-soft py-1 px-2 text-xs no-underline"
                          href={`/api/runs/${encodeURIComponent(r.run_id)}/download?bundle=full_archive`}
                        >
                          <Download size={12} /> 完整包
                        </a>
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      {releaseRun && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/45 p-4">
          <div className="surface-card w-full max-w-lg p-5 space-y-3 shadow-2xl">
            <div className="flex items-center justify-between">
              <strong>批次发布状态打标：{releaseRun.run_id}</strong>
              <button className="btn-soft" onClick={() => setReleaseRun(null)}><X size={14} /></button>
            </div>
            <div className="grid grid-cols-2 gap-3 text-xs">
              <label className="flex flex-col gap-1">
                <span>发布状态</span>
                <select className="inp-soft" value={relForm.release_status} onChange={(e) => setRelForm((p) => ({ ...p, release_status: e.target.value }))}>
                  <option value="Draft">草稿</option>
                  <option value="Verified">已核验</option>
                  <option value="Released">正式发布</option>
                </select>
              </label>
              <label className="flex flex-col gap-1">
                <span>版本标签</span>
                <input className="inp-soft" placeholder="如 基准版-v4.1" value={relForm.release_tag} onChange={(e) => setRelForm((p) => ({ ...p, release_tag: e.target.value }))} />
              </label>
              <label className="flex flex-col gap-1 col-span-2">
                <span>负责人</span>
                <input className="inp-soft" value={relForm.owner} onChange={(e) => setRelForm((p) => ({ ...p, owner: e.target.value }))} />
              </label>
              <label className="flex flex-col gap-1 col-span-2">
                <span>版本说明</span>
                <textarea className="inp-soft min-h-[76px]" value={relForm.release_notes} onChange={(e) => setRelForm((p) => ({ ...p, release_notes: e.target.value }))} />
              </label>
            </div>
            <div className="flex justify-end gap-2">
              <button className="btn-soft" onClick={() => setReleaseRun(null)}>取消</button>
              <button className="btn-accent" onClick={saveRelease}><CheckCircle2 size={14} /> 保存状态</button>
            </div>
          </div>
        </div>
      )}

      {cardData && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/45 p-4">
          <div className="surface-card w-full max-w-3xl max-h-[88vh] flex flex-col overflow-hidden shadow-2xl">
            <div className="flex items-center justify-between px-5 py-3 border-b" style={{ borderColor: 'var(--border)', background: 'var(--sub)' }}>
              <strong>数据集使用说明 · {cardData.run_id}</strong>
              <button className="btn-soft" onClick={() => setCardData(null)}><X size={14} /></button>
            </div>
            <div className="p-5 overflow-y-auto space-y-4 text-xs">
              <div className="grid grid-cols-3 gap-3">
                <div className="surface-sub p-3">
                  <div style={{ color: 'var(--muted)' }}>数据规模</div>
                  <div className="text-base font-bold">{cardData.summary?.total_users} 人 / {cardData.summary?.total_sessions} 题</div>
                </div>
                <div className="surface-sub p-3">
                  <div style={{ color: 'var(--muted)' }}>人工复核 / 问题</div>
                  <div className="text-base font-bold">{cardData.review_counts?.reviewed} / {cardData.review_counts?.issues}</div>
                </div>
                <div className="surface-sub p-3">
                  <div style={{ color: 'var(--muted)' }}>发布状态</div>
                  <div className="text-base font-bold">{RELEASE_CN[cardData.meta?.release_status] || cardData.meta?.release_status} {cardData.meta?.release_tag}</div>
                </div>
              </div>
              {cardData.meta?.release_notes && (
                <div className="surface-sub p-3 space-y-1">
                  <div className="font-bold">版本发布说明</div>
                  <div style={{ color: 'var(--muted)' }}>{cardData.meta.release_notes}</div>
                </div>
              )}
              {downloadInfo && (
                <div className="surface-sub p-3 space-y-1.5">
                  <div className="flex items-center justify-between flex-wrap gap-2">
                    <strong>终端直连下载（curl · 含 SHA-256 校验）</strong>
                    <button
                      type="button"
                      className="btn-soft py-1"
                      onClick={() => {
                        const cmd = `curl -fL -o "${downloadInfo.filename}" "${window.location.origin}${downloadInfo.download_path}"`;
                        navigator.clipboard.writeText(cmd);
                        setCopiedCurl(true);
                      }}
                    >
                      <Copy size={12} /> {copiedCurl ? '已复制命令' : '复制 curl 命令'}
                    </button>
                  </div>
                  <pre className="code-panel p-2.5">{`curl -fL -o "${downloadInfo.filename}" "${window.location.origin}${downloadInfo.download_path}"`}</pre>
                  <div className="flex flex-wrap gap-x-4 gap-y-1 text-[11px] font-mono" style={{ color: 'var(--muted)' }}>
                    <span>大小：{(downloadInfo.size_bytes / 1024).toFixed(1)} KB</span>
                    <span>SHA-256：{downloadInfo.sha256}</span>
                  </div>
                </div>
              )}
              <div>
                <div className="flex items-center justify-between mb-1.5">
                  <strong>Python 读取示例（仅读取输入和环境规则，不读取参考答案）</strong>
                  <button
                    className="btn-soft py-1"
                    onClick={() => { navigator.clipboard.writeText(cardData.python_snippet || ''); setCopied(true); }}
                  >
                    <Copy size={12} /> {copied ? '已复制' : '复制代码'}
                  </button>
                </div>
                <pre className="code-panel p-3">{cardData.python_snippet}</pre>
              </div>
              <div className="flex flex-wrap gap-2">
                <a className="btn-accent no-underline" href={`/api/runs/${encodeURIComponent(cardData.run_id)}/download?bundle=agent_eval`}>
                  <Download size={14} /> 下载测试包（不含参考答案）
                </a>
                <a className="btn-soft no-underline" href={`/api/runs/${encodeURIComponent(cardData.run_id)}/download?bundle=full_archive`}>
                  <Download size={14} /> 下载完整归档包（含参考答案）
                </a>
              </div>
            </div>
          </div>
        </div>
      )}

      {issueRunId && (
        <GitHubIssueModal
          runId={issueRunId}
          mode="batch"
          existingIssue={batchIssueMap[issueRunId] || null}
          reviewer={reviewer}
          reviewerId={reviewerId}
          githubConfigured={githubConfigured}
          onRequestReviewer={() => onRequestReviewer?.()}
          onAnnotationsChanged={onRefresh}
          onSubmitted={(issue, meta) => {
            setBatchIssueMap((prev) => ({ ...prev, [issueRunId]: issue }));
            const actionTxt = meta.created
              ? `已创建批次 Issue #${issue.issue_number}`
              : meta.reopened
              ? `已重新打开批次 Issue #${issue.issue_number} 并追加评论`
              : `已追加评论到批次 Issue #${issue.issue_number}`;
            setIssueToast({ msg: actionTxt, url: issue.issue_url });
          }}
          onClose={() => setIssueRunId(null)}
        />
      )}
      </>}
    </div>
  );
}
