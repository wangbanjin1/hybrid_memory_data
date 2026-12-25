import { useEffect, useState } from 'react';
import { ExternalLink } from 'lucide-react';
import { req } from '../api';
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

export function RollingValuePanel({ refreshKey }: { refreshKey: string }) {
  const [subView, setSubView] = useState<'metrics' | 'extract'>('metrics');
  const [data, setData] = useState<ValueMetricsPayload | null>(null);
  const [error, setError] = useState('');
  const [modeFilter, setModeFilter] = useState<'all' | 'use_llm' | 'dry_run'>('all');
  const [selectedIdx, setSelectedIdx] = useState<number>(-1);
  const [detailTab, setDetailTab] = useState<'capability' | 'combos'>('capability');

  useEffect(() => {
    setError('');
    const qs = modeFilter === 'all' ? '' : `?mode=${modeFilter}`;
    req<ValueMetricsPayload>(`/api/rolling/value-metrics${qs}`)
      .then((res) => {
        setData(res);
        setSelectedIdx(res.batches.length ? res.batches.length - 1 : -1);
      })
      .catch((e) => setError(e.message));
  }, [refreshKey, modeFilter]);

  const topSwitch = (
    <div className="flex items-center gap-2">
      <button
        className={subView === 'metrics' ? 'btn-primary text-xs py-1.5 px-3' : 'btn-soft text-xs py-1.5 px-3'}
        onClick={() => setSubView('metrics')}
      >
        业务能力覆盖与增量拓展
      </button>
      <button
        className={subView === 'extract' ? 'btn-primary text-xs py-1.5 px-3' : 'btn-soft text-xs py-1.5 px-3'}
        onClick={() => setSubView('extract')}
      >
        按标签提取训练数据（历史+评测）
      </button>
    </div>
  );

  if (subView === 'extract') {
    return (
      <div className="space-y-3">
        {topSwitch}
        <TagExtractPanel refreshKey={refreshKey} />
      </div>
    );
  }

  if (error) return <div role="alert" className="surface-card p-4 text-red-600">{error}</div>;
  if (!data) return <div className="surface-card p-6 text-center text-xs">加载业务能力覆盖数据中…</div>;
  if (!data.batches.length) {
    return (
      <div className="space-y-3">
        {topSwitch}
        <div className="surface-card p-6 text-center text-xs space-y-2">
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

  const expansionText =
    activeBatch.expansion_rate_vs_prev == null
      ? `首期基线，共建立 ${activeBatch.new_capability_combo_count} 种业务能力验证组合`
      : `较上一批扩大 +${pct(activeBatch.expansion_rate_vs_prev)}（净新增 ${activeBatch.new_capability_combo_count} 种业务能力验证组合）`;

  return (
    <div className="space-y-3">
      {topSwitch}

      {/* 顶部筛选栏 */}
      <div className="surface-card p-3 flex flex-wrap justify-between items-center gap-2 text-xs">
        <div className="flex items-center gap-2">
          <span className="text-[var(--muted)]">批次来源</span>
          <select
            className="inp-soft py-1"
            value={modeFilter}
            onChange={(e) => setModeFilter(e.target.value as 'all' | 'use_llm' | 'dry_run')}
          >
            <option value="all">全部批次</option>
            <option value="use_llm">仅百炼正式批次</option>
            <option value="dry_run">仅结构试跑批次</option>
          </select>
          {data.metrics_complete === false && (
            <span className="text-amber-700 font-medium">
              存在 {data.missing_gt_count ?? 0} 条缺失标准答案样本，统计不完整
            </span>
          )}
        </div>
        <a
          href={reportHref}
          target="_blank"
          rel="noreferrer"
          className="btn-soft inline-flex items-center gap-1 text-xs py-1 px-2.5"
        >
          <ExternalLink size={12} /> 独立报告页
        </a>
      </div>

      {/* 两大核心目标直读卡片 */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
        <div className="surface-card p-4 space-y-1.5">
          <div className="text-xs font-semibold text-emerald-700">目标一 · 组合多样性</div>
          <div className="flex items-baseline gap-3">
            <span className="text-2xl font-bold">{pct(activeBatch.combo_novelty_rate)}</span>
            <span className="text-xs text-[var(--muted)]">
              本批新增 {activeBatch.new_combo_count} 个未出现因子组合（累计 {ov.cumulative_combos} 个）
            </span>
          </div>
          <div className="text-xs text-[var(--muted)]">
            样本间差异校验：
            {activeBatch.max_cosine != null
              ? `向量最大余弦相似度 ${activeBatch.max_cosine.toFixed(4)}（低于去重阈值 0.96，无重复改写）`
              : '去重账本已拦截重复因子组合'}
          </div>
        </div>

        <div className="surface-card p-4 space-y-1.5">
          <div className="text-xs font-semibold text-blue-700">目标二 · 业务能力覆盖</div>
          <div className="flex items-baseline gap-3">
            <span className="text-2xl font-bold">{activeBatch.cumulative_capability_combos} 种</span>
            <span className="text-xs text-[var(--muted)]">
              本批新增 {activeBatch.new_capability_combo_count} 种 · 评测任务已覆盖 {activeBatch.cumulative_tasks}/{activeBatch.total_target_tasks} 类
            </span>
          </div>
          <div className="text-xs text-[var(--muted)]">{expansionText}</div>
        </div>
      </div>

      {/* 按批次增量对比表（无折线图，直接给专家看数字变化） */}
      <div className="surface-card p-4 space-y-2">
        <div className="flex items-center justify-between">
          <div className="text-sm font-semibold">按批次增量对照（点击行切换下方新增能力明细）</div>
          <span className="text-xs text-[var(--muted)]">共 {bs.length} 批</span>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-xs border-collapse">
            <thead>
              <tr className="border-b border-[var(--border)] text-left text-[var(--muted)]">
                <th className="py-2 pr-3">批次</th>
                <th className="py-2 pr-3">规模</th>
                <th className="py-2 pr-3">组合多样性（本批新增）</th>
                <th className="py-2 pr-3">新增业务能力验证组合</th>
                <th className="py-2 pr-3">累计业务能力组合</th>
                <th className="py-2 pr-3">较上批扩大</th>
                <th className="py-2">任务覆盖</th>
              </tr>
            </thead>
            <tbody>
              {bs.map((b, idx) => {
                const isSel = b.batch_id === activeBatch.batch_id;
                return (
                  <tr
                    key={b.batch_id}
                    onClick={() => setSelectedIdx(idx)}
                    className={`border-b border-[var(--border)] cursor-pointer ${
                      isSel ? 'bg-[var(--bg-soft)] font-medium' : 'hover:bg-[var(--bg-soft)]'
                    }`}
                  >
                    <td className="py-2 pr-3">{b.batch_label}</td>
                    <td className="py-2 pr-3">{b.batch_samples} 人 / {b.batch_cases} 题</td>
                    <td className="py-2 pr-3">{b.new_combo_count} 个（{pct(b.combo_novelty_rate)}）</td>
                    <td className="py-2 pr-3 text-blue-700 font-semibold">+{b.new_capability_combo_count} 种</td>
                    <td className="py-2 pr-3">{b.cumulative_capability_combos} 种</td>
                    <td className="py-2 pr-3">
                      {b.expansion_rate_vs_prev == null ? '首期基线' : `+${pct(b.expansion_rate_vs_prev)}`}
                    </td>
                    <td className="py-2">{b.cumulative_tasks}/{b.total_target_tasks}（{pct(b.task_coverage_rate)}）</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      {/* 专家可读：具体新增了哪些业务能力验证组合 */}
      <div className="surface-card p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <div className="text-sm font-semibold">
              {activeBatch.batch_label} · 具体新增的业务能力验证范围
            </div>
            <div className="text-xs text-[var(--muted)]">
              将抽象因子路径转译为专家可读的“关键因子组合 → 实际验证的业务能力”，每条均可核对真实评测题
            </div>
          </div>
          <div className="flex gap-1.5 text-xs">
            <button
              className={detailTab === 'capability' ? 'btn-primary py-1 px-2.5' : 'btn-soft py-1 px-2.5'}
              onClick={() => setDetailTab('capability')}
            >
              新增业务能力组合 ({capRows.length})
            </button>
            <button
              className={detailTab === 'combos' ? 'btn-primary py-1 px-2.5' : 'btn-soft py-1 px-2.5'}
              onClick={() => setDetailTab('combos')}
            >
              原始因子组合明细 ({activeBatch.drilldown.new_combos.length})
            </button>
          </div>
        </div>

        {detailTab === 'capability' && (
          <div className="overflow-x-auto">
            <table className="w-full text-xs border-collapse">
              <thead>
                <tr className="border-b border-[var(--border)] text-left text-[var(--muted)]">
                  <th className="py-2 pr-3 w-[32%]">关键因子组合（专家可读）</th>
                  <th className="py-2 pr-3 w-[30%]">实际验证的业务能力</th>
                  <th className="py-2">示例评测题</th>
                </tr>
              </thead>
              <tbody>
                {capRows.map((item, i) => (
                  <tr key={`${item.case_id}_${i}`} className="border-b border-[var(--border)] align-top">
                    <td className="py-2.5 pr-3 font-medium text-[var(--ink)]">{item.combo_readable}</td>
                    <td className="py-2.5 pr-3">{item.capability_desc}</td>
                    <td className="py-2.5">
                      <div className="text-[11px] font-mono text-[var(--muted)] mb-0.5">{item.case_id}</div>
                      <div className="leading-relaxed break-all">{item.user_turn1}</div>
                    </td>
                  </tr>
                ))}
                {capRows.length === 0 && (
                  <tr>
                    <td colSpan={3} className="py-6 text-center text-[var(--muted)]">本批无新增业务能力验证组合</td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        )}

        {detailTab === 'combos' && (
          <div className="space-y-2 max-h-[480px] overflow-auto">
            {activeBatch.drilldown.new_combos.map((item) => (
              <div
                key={item.sample_id}
                className="rounded-lg border border-[var(--border)] bg-[var(--bg-soft)] p-3 text-xs space-y-1.5"
              >
                <div className="flex flex-wrap justify-between gap-2">
                  <span className="font-mono font-semibold">{item.sample_id}</span>
                  <span className="text-[var(--muted)]">
                    因子路径 {item.factor_path_count} 条 · 评测题 {item.cases.length} 道
                  </span>
                </div>
                <div className="flex flex-wrap gap-1">
                  {item.highlight_paths.slice(0, 6).map((p) => (
                    <span key={p} className="px-1.5 py-0.5 rounded border border-[var(--border)] bg-[var(--surface)] text-[11px]">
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
