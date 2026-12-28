import { useEffect, useState } from 'react';
import { ArrowUpRight, CheckCircle2, Database, ExternalLink, Layers, Sparkles } from 'lucide-react';
import { fetchValueMetrics, getCachedSync } from '../utils/rollingPrefetch';
import { CumulativeCoveragePanel } from './CumulativeCoveragePanel';
import { TagExtractPanel } from './TagExtractPanel';

type CaseBrief = {
  case_id: string;
  task_id: string;
  task_title: string;
  case_kind: string;
  input_modality: string;
  user_turn1: string;
};

type NewComboItem = {
  sample_id: string;
  fingerprint: string;
  factor_path_count: number;
  highlight_paths: string[];
  associated_tasks: { task_id: string; task_title: string }[];
  cases: CaseBrief[];
};

type CapabilityMatrixItem = {
  combo_readable: string;
  combo_dims?: { dim: string; value: string }[];
  capability_desc: string;
  task_title: string;
  sample_id: string;
  case_id: string;
  user_turn1: string;
};

type BatchValueMetric = {
  batch_index: number;
  batch_id: string;
  batch_label: string;
  created_at: string;
  mode: string;
  batch_samples: number;
  batch_cases: number;
  batch_events: number;
  combo_novelty_rate: number;
  new_combo_count: number;
  cumulative_combos: number;
  max_cosine?: number | null;
  task_coverage_rate: number;
  new_task_count: number;
  cumulative_tasks: number;
  total_target_tasks: number;
  new_capability_combo_count: number;
  cumulative_capability_combos: number;
  prev_cumulative_capability_combos: number;
  expansion_rate_vs_prev: number | null;
  drilldown: {
    new_combos: NewComboItem[];
    capability_matrix: CapabilityMatrixItem[];
  };
};

type ValueMetricsPayload = {
  total_batches: number;
  total_target_tasks: number;
  metrics_complete?: boolean;
  missing_gt_count?: number;
  overview: {
    cumulative_combos: number;
    latest_combo_novelty_rate: number;
    cumulative_tasks: number;
    task_coverage_rate: number;
    cumulative_capability_combos: number;
    latest_new_capability_combos: number;
    latest_expansion_rate: number | null;
    latest_max_cosine?: number | null;
  };
  batches: BatchValueMetric[];
};

const pct = (v: number) => `${(v * 100).toFixed(1)}%`;

export function RollingValuePanel({
  refreshKey,
  runId = '',
  onJumpQaCase,
}: {
  refreshKey: string;
  runId?: string;
  onJumpQaCase?: (targetRunId: string, query: string) => void;
}) {
  const [subView, setSubView] = useState<'metrics' | 'coverage' | 'extract'>(refreshKey === 'standalone' ? 'coverage' : 'metrics');
  const [modeFilter, setModeFilter] = useState<'all' | 'use_llm' | 'dry_run'>('all');
  const [data, setData] = useState<ValueMetricsPayload | null>(() =>
    getCachedSync<ValueMetricsPayload>('value-metrics:all'),
  );
  const [error, setError] = useState('');
  const [selectedIdx, setSelectedIdx] = useState<number>(() => {
    const cached = getCachedSync<ValueMetricsPayload>('value-metrics:all');
    return cached?.batches?.length ? cached.batches.length - 1 : -1;
  });
  const [detailTab, setDetailTab] = useState<'capability' | 'combos'>('capability');

  useEffect(() => {
    setError('');
    fetchValueMetrics<ValueMetricsPayload>(modeFilter)
      .then((res) => {
        setData(res);
        setSelectedIdx(res.batches.length ? res.batches.length - 1 : -1);
      })
      .catch((e) => setError(e.message));
  }, [refreshKey, modeFilter]);

  const jumpQa = (targetRunId: string, query: string) => {
    if (onJumpQaCase) onJumpQaCase(targetRunId, query);
  };

  const topSwitch = (
    <div
      className="inline-flex flex-wrap items-center gap-1 p-1 rounded-xl border"
      style={{ background: 'var(--sub)', borderColor: 'var(--border)' }}
    >
      {([
        ['metrics', '业务能力覆盖与增量拓展', Layers],
        ['coverage', 'Agent 能力覆盖', CheckCircle2],
        ['extract', '按标签提取训练数据（历史+评测）', Database],
      ] as const).map(([id, label, Icon]) => {
        const active = subView === id;
        return (
          <button
            key={id}
            type="button"
            onClick={() => setSubView(id)}
            className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold cursor-pointer border-0 transition-all ${
              active ? 'shadow-sm' : ''
            }`}
            style={
              active
                ? { background: 'var(--card)', color: 'var(--accent)' }
                : { background: 'transparent', color: 'var(--muted)' }
            }
          >
            <Icon size={13} />
            <span>{label}</span>
          </button>
        );
      })}
    </div>
  );

  if (subView === 'coverage') {
    return (
      <div className="space-y-4">
        {topSwitch}
        <CumulativeCoveragePanel
          refreshKey={refreshKey}
          runId={runId}
          modeFilter={modeFilter}
          onModeFilterChange={setModeFilter}
          onJumpQaCase={jumpQa}
        />
      </div>
    );
  }

  if (subView === 'extract') {
    return (
      <div className="space-y-4">
        {topSwitch}
        <TagExtractPanel refreshKey={refreshKey} />
      </div>
    );
  }

  if (error) return <div role="alert" className="surface-card p-4 text-red-600">{error}</div>;
  if (!data) return <div className="surface-card p-8 text-center text-xs text-[var(--muted)]">加载业务能力覆盖数据中…</div>;
  if (!data.batches.length) {
    return (
      <div className="space-y-4">
        {topSwitch}
        <div className="surface-card p-8 text-center text-xs space-y-2">
          <div>当前筛选条件下暂无已入库批次。</div>
          {modeFilter !== 'all' && (
            <button className="btn-soft" onClick={() => setModeFilter('all')}>查看全部批次</button>
          )}
        </div>
      </div>
    );
  }

  const bs = data.batches;
  const activeBatch = bs[selectedIdx] ?? bs[bs.length - 1];
  const ov = data.overview;
  const capRows = activeBatch.drilldown.capability_matrix || [];
  const reportHref = modeFilter === 'all' ? '/api/rolling/value-report' : `/api/rolling/value-report?mode=${modeFilter}`;
  const taskCovPct = activeBatch.total_target_tasks
    ? Math.round((activeBatch.cumulative_tasks / activeBatch.total_target_tasks) * 1000) / 10
    : 0;

  const expansionText =
    activeBatch.expansion_rate_vs_prev == null
      ? `首期基线，共建立 ${activeBatch.new_capability_combo_count} 种业务能力验证组合`
      : `较上一批扩大 +${pct(activeBatch.expansion_rate_vs_prev)}（净新增 ${activeBatch.new_capability_combo_count} 种业务能力验证组合）`;

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        {topSwitch}
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <select
            className="inp-soft py-1.5 text-xs"
            value={modeFilter}
            onChange={(e) => setModeFilter(e.target.value as 'all' | 'use_llm' | 'dry_run')}
          >
            <option value="all">全部来源批次</option>
            <option value="use_llm">仅百炼正式批次</option>
            <option value="dry_run">仅结构试跑批次</option>
          </select>
          <a
            href={reportHref}
            target="_blank"
            rel="noreferrer"
            className="btn-soft inline-flex items-center gap-1 text-xs py-1.5 px-2.5"
          >
            <ExternalLink size={12} /> 独立报告页
          </a>
        </div>
      </div>

      {data.metrics_complete === false && (
        <div className="surface-card px-4 py-2.5 text-xs text-amber-700 font-medium">
          存在 {data.missing_gt_count ?? 0} 条缺失标准答案样本，当前统计可能不完整。
        </div>
      )}

      {/* 两大核心目标直读卡片 */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
        <div className="surface-card p-4 relative overflow-hidden space-y-2">
          <div className="absolute top-0 left-0 right-0 h-0.5" style={{ background: '#2D8A56' }} />
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-emerald-700">目标一 · 组合多样性</span>
            <span className="pill pill-ok text-[11px]">累计 {ov.cumulative_combos} 个组合</span>
          </div>
          <div className="flex items-baseline gap-2.5">
            <span className="text-3xl font-bold tracking-tight tabular-nums">{pct(activeBatch.combo_novelty_rate)}</span>
            <span className="text-xs text-[var(--muted)]">
              本批新增 <strong className="text-[var(--text)]">{activeBatch.new_combo_count}</strong> 个未出现因子组合
            </span>
          </div>
          <div className="text-xs text-[var(--muted)] pt-1 border-t" style={{ borderColor: 'var(--border)' }}>
            样本差异校验：
            {activeBatch.max_cosine != null
              ? `向量最大余弦相似度 ${activeBatch.max_cosine.toFixed(4)}（低于去重阈值 0.96，无重复改写）`
              : '去重账本已拦截重复因子组合'}
          </div>
        </div>

        <div className="surface-card p-4 relative overflow-hidden space-y-2">
          <div className="absolute top-0 left-0 right-0 h-0.5" style={{ background: '#2563EB' }} />
          <div className="flex items-center justify-between">
            <span className="text-xs font-semibold text-blue-700">目标二 · 业务能力覆盖</span>
            <span className="pill pill-blue text-[11px]">
              评测点 {activeBatch.cumulative_tasks}/{activeBatch.total_target_tasks}（{taskCovPct}%）
            </span>
          </div>
          <div className="flex items-baseline gap-2.5">
            <span className="text-3xl font-bold tracking-tight tabular-nums">
              {activeBatch.cumulative_capability_combos}
            </span>
            <span className="text-xs text-[var(--muted)]">
              种累计能力组合 · 本批新增 <strong className="text-blue-700">+{activeBatch.new_capability_combo_count}</strong> 种
            </span>
          </div>
          <div className="space-y-1.5 pt-1 border-t" style={{ borderColor: 'var(--border)' }}>
            <div className="text-xs text-[var(--muted)]">{expansionText}</div>
            <div className="h-1.5 rounded-full overflow-hidden" style={{ background: 'var(--sub)' }}>
              <div className="h-full rounded-full transition-all" style={{ width: `${taskCovPct}%`, background: '#2563EB' }} />
            </div>
          </div>
        </div>
      </div>

      {/* 按批次增量对比表 */}
      <div className="surface-card p-4 space-y-3">
        <div className="flex items-center justify-between">
          <div className="text-sm font-bold flex items-center gap-2">
            <span className="inline-block w-1 h-4 rounded-full" style={{ background: 'var(--accent)' }} />
            按批次增量对照
            <span className="text-xs font-normal text-[var(--muted)]">（点击行切换下方新增能力明细）</span>
          </div>
          <span className="pill pill-gray text-[11px]">共 {bs.length} 批</span>
        </div>
        <div className="overflow-x-auto rounded-lg border" style={{ borderColor: 'var(--border)' }}>
          <table className="w-full text-xs border-collapse">
            <thead>
              <tr style={{ background: 'var(--sub)' }} className="border-b border-[var(--border)] text-left text-[var(--muted)]">
                <th className="py-2.5 px-3">批次</th>
                <th className="py-2.5 px-3">规模</th>
                <th className="py-2.5 px-3">组合多样性（本批新增）</th>
                <th className="py-2.5 px-3">新增能力组合</th>
                <th className="py-2.5 px-3">累计能力组合</th>
                <th className="py-2.5 px-3">较上批扩大</th>
                <th className="py-2.5 px-3">累计评测点覆盖</th>
              </tr>
            </thead>
            <tbody>
              {bs.map((b, idx) => {
                const isSel = b.batch_id === activeBatch.batch_id;
                return (
                  <tr
                    key={b.batch_id}
                    onClick={() => setSelectedIdx(idx)}
                    className="border-b last:border-b-0 border-[var(--border)] cursor-pointer transition-colors"
                    style={
                      isSel
                        ? { background: 'var(--accent-soft)' }
                        : undefined
                    }
                  >
                    <td className="py-2.5 px-3 font-medium">
                      <div className="flex items-center gap-1.5">
                        {isSel && <span className="w-1.5 h-1.5 rounded-full shrink-0" style={{ background: 'var(--accent)' }} />}
                        <span>{b.batch_label}</span>
                      </div>
                    </td>
                    <td className="py-2.5 px-3 tabular-nums">{b.batch_samples} 人 / {b.batch_cases} 题</td>
                    <td className="py-2.5 px-3 tabular-nums">{b.new_combo_count} 个（{pct(b.combo_novelty_rate)}）</td>
                    <td className="py-2.5 px-3">
                      <span className="pill pill-blue text-[11px]">+{b.new_capability_combo_count} 种</span>
                    </td>
                    <td className="py-2.5 px-3 font-semibold tabular-nums">{b.cumulative_capability_combos} 种</td>
                    <td className="py-2.5 px-3">
                      {b.expansion_rate_vs_prev == null ? (
                        <span className="pill pill-gray text-[11px]">首期基线</span>
                      ) : (
                        <span className="pill pill-ok text-[11px]">+{pct(b.expansion_rate_vs_prev)}</span>
                      )}
                    </td>
                    <td className="py-2.5 px-3 tabular-nums">
                      {b.cumulative_tasks}/{b.total_target_tasks}（{pct(b.task_coverage_rate)}）
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      {/* 具体新增的业务能力验证组合 */}
      <div className="surface-card p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <div className="text-sm font-bold flex items-center gap-1.5">
              <Sparkles size={14} style={{ color: 'var(--accent)' }} />
              {activeBatch.batch_label} · 新增业务能力验证范围
            </div>
            <div className="text-xs text-[var(--muted)] mt-0.5">
              按「四维关键因子组合（故事线 × 场景任务 × 交互过程 × 意图表达） → 实际验证的业务能力」整理，每条均可核对对应评测题
            </div>
          </div>
          <div className="flex gap-1.5 text-xs">
            <button
              className={detailTab === 'capability' ? 'btn-accent py-1 px-2.5 text-xs' : 'btn-soft py-1 px-2.5 text-xs'}
              onClick={() => setDetailTab('capability')}
            >
              新增业务能力组合 ({capRows.length})
            </button>
            <button
              className={detailTab === 'combos' ? 'btn-accent py-1 px-2.5 text-xs' : 'btn-soft py-1 px-2.5 text-xs'}
              onClick={() => setDetailTab('combos')}
            >
              原始因子组合明细 ({activeBatch.drilldown.new_combos.length})
            </button>
          </div>
        </div>

        {detailTab === 'capability' && (
          <div className="overflow-x-auto rounded-lg border" style={{ borderColor: 'var(--border)' }}>
            <table className="w-full text-xs border-collapse">
              <thead>
                <tr style={{ background: 'var(--sub)' }} className="border-b border-[var(--border)] text-left text-[var(--muted)]">
                  <th className="py-2.5 px-3 w-[38%]">关键因子组合（四维要素）</th>
                  <th className="py-2.5 px-3 w-[24%]">实际验证的业务能力</th>
                  <th className="py-2.5 px-3">示例评测题</th>
                </tr>
              </thead>
              <tbody>
                {capRows.map((item, i) => {
                  const dims =
                    item.combo_dims && item.combo_dims.length > 0
                      ? item.combo_dims
                      : String(item.combo_readable || '')
                          .split(' ＋ ')
                          .filter(Boolean)
                          .map((seg, idx) => {
                            const [k, v] = seg.includes('：') ? seg.split('：', 2) : [`维${idx + 1}`, seg];
                            return { dim: k, value: v };
                          });
                  const dimPillClass: Record<string, string> = {
                    故事线: 'pill-ok',
                    场景任务: 'pill-blue',
                    交互过程: 'pill-purple',
                    意图表达: 'pill-warn',
                  };
                  return (
                    <tr
                      key={`${item.case_id}_${i}`}
                      className="border-b last:border-b-0 border-[var(--border)] align-top hover:bg-[var(--sub)] transition-colors"
                    >
                      <td className="py-2.5 px-3">
                        <div className="grid grid-cols-1 sm:grid-cols-2 gap-1.5">
                          {dims.map((d, idx) => (
                            <div
                              key={idx}
                              className="flex items-center gap-1 rounded-md border px-2 py-1 text-[11px]"
                              style={{ borderColor: 'var(--border)', background: 'var(--card)' }}
                            >
                              <span className={`pill text-[10px] py-0 px-1.5 shrink-0 ${dimPillClass[d.dim] || 'pill-gray'}`}>
                                {d.dim}
                              </span>
                              <span className="font-medium truncate" title={d.value}>{d.value}</span>
                            </div>
                          ))}
                        </div>
                      </td>
                      <td className="py-2.5 px-3 font-medium leading-relaxed">{item.capability_desc}</td>
                      <td className="py-2.5 px-3">
                        <div className="flex items-center gap-1.5 mb-1">
                          <span className="text-[11px] font-mono px-1.5 py-0.5 rounded" style={{ background: 'var(--sub)', color: 'var(--muted)' }}>
                            {item.sample_id}
                          </span>
                          {onJumpQaCase && (
                            <button
                              type="button"
                              className="inline-flex items-center gap-0.5 text-[11px] font-medium bg-transparent border-0 cursor-pointer p-0 hover:underline"
                              style={{ color: 'var(--accent)' }}
                              onClick={() => jumpQa(runId, item.case_id || item.sample_id)}
                            >
                              核对原题 <ArrowUpRight size={11} />
                            </button>
                          )}
                        </div>
                        <div className="leading-relaxed text-[12px] break-all">{item.user_turn1}</div>
                      </td>
                    </tr>
                  );
                })}
                {capRows.length === 0 && (
                  <tr>
                    <td colSpan={3} className="py-8 text-center text-[var(--muted)]">本批无新增业务能力验证组合</td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        )}

        {detailTab === 'combos' && (
          <div className="space-y-2 max-h-[480px] overflow-auto pr-1">
            {activeBatch.drilldown.new_combos.map((item) => (
              <div
                key={item.sample_id}
                className="rounded-xl border p-3 text-xs space-y-2"
                style={{ borderColor: 'var(--border)', background: 'var(--sub)' }}
              >
                <div className="flex flex-wrap justify-between items-center gap-2">
                  <span className="font-mono font-bold">{item.sample_id}</span>
                  <span className="text-[11px] text-[var(--muted)]">
                    因子路径 {item.factor_path_count} 条 · 评测题 {item.cases.length} 道
                  </span>
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {item.highlight_paths.slice(0, 6).map((p) => (
                    <span
                      key={p}
                      className="px-2 py-0.5 rounded-md border text-[11px]"
                      style={{ borderColor: 'var(--border)', background: 'var(--card)' }}
                    >
                      {p.split(' / ').slice(-2).join(' / ')}
                    </span>
                  ))}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
