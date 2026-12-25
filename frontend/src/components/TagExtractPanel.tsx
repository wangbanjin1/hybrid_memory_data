import { useEffect, useState } from 'react';
import { Download, Filter, RotateCcw } from 'lucide-react';
import { req } from '../api';

type FacetOption = { value: string; count: number };
type TagFacetsResp = {
  total_records: number;
  facets: Record<string, FacetOption[]>;
};

type TaggedRecord = {
  record_type: 'eval_case' | 'history_event';
  record_id: string;
  sample_id: string;
  batch_id: string;
  user_turn1?: string;
  dialogue_turns?: { role: string; content: string }[];
  ticket?: Record<string, unknown> | null;
  tags: Record<string, string | string[]>;
};

const FACET_META: { key: string; label: string }[] = [
  { key: 'intent_count', label: '意图个数' },
  { key: 'business_scene', label: '业务场景' },
  { key: 'app_id', label: '目标应用' },
  { key: 'carrier', label: '数据载体' },
  { key: 'memory_demand', label: '记忆需求' },
  { key: 'event_role', label: '历史事件角色' },
  { key: 'should_write_memory', label: '是否写入记忆' },
  { key: 'storyline_track', label: '故事线轨道' },
];

export function TagExtractPanel({ refreshKey }: { refreshKey: string }) {
  const [facets, setFacets] = useState<TagFacetsResp | null>(null);
  const [target, setTarget] = useState<'all' | 'cases' | 'events'>('all');
  const [filters, setFilters] = useState<Record<string, string>>({});
  const [rows, setRows] = useState<TaggedRecord[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    req<TagFacetsResp>('/api/rolling/tag-facets')
      .then(setFacets)
      .catch((e) => setError(String(e)));
  }, [refreshKey]);

  useEffect(() => {
    setLoading(true);
    setError('');
    const activeFilters = Object.fromEntries(
      Object.entries(filters).filter(([, v]) => v && v.trim() !== ''),
    );
    req<{ total: number; rows: TaggedRecord[] }>('/api/rolling/search?offset=0', {
      method: 'POST',
      body: JSON.stringify({ target, label_filters: activeFilters }),
    })
      .then((res) => {
        setTotal(res.total);
        setRows(res.rows);
      })
      .catch((e) => setError(String(e)))
      .finally(() => setLoading(false));
  }, [target, filters, refreshKey]);

  async function handleExport(fmt: 'jsonl' | 'xlsx') {
    try {
      const activeFilters = Object.fromEntries(
        Object.entries(filters).filter(([, v]) => v && v.trim() !== ''),
      );
      const resp = await fetch(`/api/rolling/export/${fmt}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ target, label_filters: activeFilters }),
      });
      if (!resp.ok) throw new Error(await resp.text());
      const blob = await resp.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `training_${target}.${fmt}`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (e) {
      setError(`导出失败：${String(e)}`);
    }
  }

  return (
    <div className="space-y-4">
      <div className="surface p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Filter size={15} />
            <span className="font-semibold text-sm">按标签提取训练与评测数据（历史事件 + 评测题）</span>
            <span className="pill pill-blue text-xs">命中 {total} 条</span>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <div className="inline-flex rounded-lg border overflow-hidden text-xs" style={{ borderColor: 'var(--border)' }}>
              {(
                [
                  ['all', '全部（历史+评测）'],
                  ['events', '仅历史事件'],
                  ['cases', '仅评测题'],
                ] as const
              ).map(([k, lbl]) => (
                <button
                  key={k}
                  className="px-2.5 py-1 font-medium"
                  style={{
                    background: target === k ? 'var(--accent)' : 'transparent',
                    color: target === k ? '#fff' : 'var(--text)',
                  }}
                  onClick={() => setTarget(k)}
                >
                  {lbl}
                </button>
              ))}
            </div>
            <button
              className="btn-soft text-xs py-1 px-2.5 flex items-center gap-1"
              onClick={() => setFilters({})}
            >
              <RotateCcw size={12} /> 清空筛选
            </button>
            <button
              className="btn-primary text-xs py-1 px-3 flex items-center gap-1"
              disabled={total === 0}
              onClick={() => void handleExport('jsonl')}
            >
              <Download size={12} /> 导出 JSONL
            </button>
            <button
              className="btn-soft text-xs py-1 px-3 flex items-center gap-1"
              disabled={total === 0}
              onClick={() => void handleExport('xlsx')}
            >
              <Download size={12} /> 导出 Excel
            </button>
          </div>
        </div>

        <div className="grid grid-cols-2 md:grid-cols-4 gap-2.5">
          {FACET_META.map(({ key, label }) => {
            const opts = facets?.facets?.[key] || [];
            return (
              <label key={key} className="block text-xs space-y-1">
                <span className="muted">{label}</span>
                <select
                  className="w-full rounded-lg border px-2 py-1.5 text-xs"
                  style={{ background: 'var(--bg-soft)', borderColor: 'var(--border)', color: 'var(--text)' }}
                  value={filters[key] || ''}
                  onChange={(e) => setFilters((prev) => ({ ...prev, [key]: e.target.value }))}
                >
                  <option value="">不限 ({opts.length} 类)</option>
                  {opts.map((o) => (
                    <option key={o.value} value={o.value}>
                      {o.value} ({o.count})
                    </option>
                  ))}
                </select>
              </label>
            );
          })}
        </div>

        {error && <div className="text-xs text-red-600">{error}</div>}
      </div>

      <div className="surface p-4 space-y-2">
        <div className="flex items-center justify-between text-xs muted">
          <span>预览前 {rows.length} 条命中记录（导出时包含全部 {total} 条）</span>
          {loading && <span>筛选中…</span>}
        </div>
        <div className="space-y-2 max-h-[520px] overflow-auto">
          {rows.map((r) => {
            const isHist = r.record_type === 'history_event';
            const preview = isHist
              ? r.ticket
                ? `网元单据：${JSON.stringify(r.ticket)}`
                : (r.dialogue_turns || []).map((t) => `${t.role === 'user' ? '用户' : '助手'}：${t.content}`).join(' ｜ ')
              : r.user_turn1 || '';
            return (
              <div
                key={r.record_id}
                className="rounded-lg border p-3 text-xs space-y-1.5"
                style={{ borderColor: 'var(--border)', background: 'var(--bg-soft)' }}
              >
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className={`pill text-[10px] ${isHist ? 'pill-gray' : 'pill-blue'}`}>
                    {isHist ? '历史事件' : '评测题'}
                  </span>
                  <span className="font-mono font-semibold">{r.record_id}</span>
                  <span className="pill pill-gray text-[10px]">{String(r.tags.intent_count || '')}</span>
                  <span className="pill pill-gray text-[10px]">{String(r.tags.business_scene || '')}</span>
                  <span className="pill pill-gray text-[10px]">{String(r.tags.app_id || '')}</span>
                  <span className="pill pill-gray text-[10px]">{String(r.tags.carrier || '')}</span>
                  {isHist && (
                    <span className="pill pill-ok text-[10px]">{String(r.tags.should_write_memory || '')}</span>
                  )}
                </div>
                <div className="leading-relaxed break-all">{preview}</div>
              </div>
            );
          })}
          {!loading && rows.length === 0 && (
            <div className="text-center py-8 text-xs muted">当前标签组合下暂无命中记录</div>
          )}
        </div>
      </div>
    </div>
  );
}
