import { useEffect, useState } from 'react';
import { Download, Filter, RotateCcw } from 'lucide-react';
import { req } from '../api';
import { fetchDefaultTagSearch, fetchTagFacets, getCachedSync } from '../utils/rollingPrefetch';

type FacetOption = { value: string; count: number };
type TagFacetsResp = {
  total_records: number;
  total_batches?: number;
  batch_labels?: string[];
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

const FACET_META: { key: string; label: string; scope?: 'all' | 'events' | 'cases' }[] = [
  { key: 'intent_count', label: '意图个数' },
  { key: 'business_scene', label: '业务场景' },
  { key: 'app_id', label: '目标应用' },
  { key: 'carrier', label: '数据载体' },
  { key: 'memory_demand', label: '记忆需求' },
  { key: 'storyline_track', label: '故事线轨道' },
  { key: 'event_role', label: '历史事件角色', scope: 'events' },
  { key: 'should_write_memory', label: '是否写入记忆', scope: 'events' },
];

export function TagExtractPanel({ refreshKey }: { refreshKey: string }) {
  const [facets, setFacets] = useState<TagFacetsResp | null>(() =>
    getCachedSync<TagFacetsResp>('tag-facets:all'),
  );
  const [target, setTarget] = useState<'all' | 'cases' | 'events'>('all');
  const [filters, setFilters] = useState<Record<string, string>>({});
  const cachedDefault = getCachedSync<{ total: number; rows: TaggedRecord[] }>('tag-search:all:default');
  const [rows, setRows] = useState<TaggedRecord[]>(() => cachedDefault?.rows ?? []);
  const [total, setTotal] = useState<number | null>(() => cachedDefault?.total ?? null);
  const [loading, setLoading] = useState(() => cachedDefault === null);
  const [error, setError] = useState('');

  useEffect(() => {
    fetchTagFacets<TagFacetsResp>()
      .then(setFacets)
      .catch((e) => setError(String(e)));
  }, [refreshKey]);

  useEffect(() => {
    setError('');
    const activeFilters = Object.fromEntries(
      Object.entries(filters).filter(([, v]) => v && v.trim() !== ''),
    );
    const isDefault = Object.keys(activeFilters).length === 0;
    if (isDefault) {
      const hit = getCachedSync<{ total: number; rows: TaggedRecord[] }>(`tag-search:${target}:default`);
      if (hit) {
        setTotal(hit.total);
        setRows(hit.rows);
        setLoading(false);
        return;
      }
      setLoading(true);
      fetchDefaultTagSearch<{ total: number; rows: TaggedRecord[] }>(target)
        .then((res) => {
          setTotal(res.total);
          setRows(res.rows);
        })
        .catch((e) => setError(String(e)))
        .finally(() => setLoading(false));
      return;
    }
    setLoading(true);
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

  const activeFilterCount = Object.values(filters).filter((v) => v && v.trim() !== '').length;

  function toggleTag(key: string, value: string) {
    setFilters((prev) => {
      if (prev[key] === value) {
        const next = { ...prev };
        delete next[key];
        return next;
      }
      return { ...prev, [key]: value };
    });
  }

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

  const visibleFacets = FACET_META.filter((f) => {
    if (f.scope === 'events' && target === 'cases') return false;
    return true;
  });

  return (
    <div className="space-y-4">
      <div className="surface-card p-4 space-y-3.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2">
            <Filter size={15} style={{ color: 'var(--accent)' }} />
            <span className="font-bold text-sm">按标签提取训练与评测数据（历史事件 + 评测题）</span>
            <span className="pill pill-gray text-xs" title={(facets?.batch_labels || []).join(' / ')}>
              全部滚动批次（batch_04 起 · 共 {facets?.total_batches ?? facets?.batch_labels?.length ?? '—'} 批）
            </span>
            <span className="pill pill-blue text-xs">
              {loading && total === null ? '加载中…' : `命中 ${total ?? 0} 条`}
            </span>
            {activeFilterCount > 0 && (
              <span className="pill pill-ok text-xs">已选 {activeFilterCount} 项条件</span>
            )}
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <div
              className="inline-flex rounded-lg border p-0.5 text-xs"
              style={{ borderColor: 'var(--border)', background: 'var(--sub)' }}
            >
              {(
                [
                  ['all', '全部（历史+评测）'],
                  ['events', '仅历史事件'],
                  ['cases', '仅评测题'],
                ] as const
              ).map(([k, lbl]) => (
                <button
                  key={k}
                  type="button"
                  className="px-2.5 py-1 rounded-md font-medium cursor-pointer border-0 transition-colors"
                  style={
                    target === k
                      ? { background: 'var(--card)', color: 'var(--accent)' }
                      : { background: 'transparent', color: 'var(--muted)' }
                  }
                  onClick={() => setTarget(k)}
                >
                  {lbl}
                </button>
              ))}
            </div>
            {activeFilterCount > 0 && (
              <button
                type="button"
                className="btn-soft text-xs py-1 px-2.5 flex items-center gap-1"
                onClick={() => setFilters({})}
              >
                <RotateCcw size={12} /> 清空已选
              </button>
            )}
            <button
              type="button"
              className="btn-accent text-xs py-1 px-3 flex items-center gap-1"
              disabled={!total}
              onClick={() => void handleExport('jsonl')}
            >
              <Download size={12} /> 导出 JSONL
            </button>
            <button
              type="button"
              className="btn-soft text-xs py-1 px-3 flex items-center gap-1"
              disabled={!total}
              onClick={() => void handleExport('xlsx')}
            >
              <Download size={12} /> 导出 Excel
            </button>
          </div>
        </div>

        {/* 标签胶囊筛选区：选中高亮，未选中置灰，无“不限”下拉 */}
        <div className="space-y-2.5 pt-1 border-t" style={{ borderColor: 'var(--border)' }}>
          {!facets ? (
            <div className="text-xs py-4 text-center" style={{ color: 'var(--muted)' }}>
              正在加载标签分布…
            </div>
          ) : (
            visibleFacets.map(({ key, label }) => {
              const opts = facets.facets?.[key] || [];
              if (!opts.length) return null;
              const selectedVal = filters[key] || '';
              return (
                <div key={key} className="flex flex-col sm:flex-row sm:items-start gap-1.5 sm:gap-3 text-xs">
                  <div
                    className="w-24 shrink-0 pt-1 font-semibold"
                    style={{ color: selectedVal ? 'var(--accent)' : 'var(--muted)' }}
                  >
                    {label}
                  </div>
                  <div className="flex flex-wrap gap-1.5 flex-1">
                    {opts.map((o) => {
                      const isSel = selectedVal === o.value;
                      return (
                        <button
                          key={o.value}
                          type="button"
                          onClick={() => toggleTag(key, o.value)}
                          className="px-2.5 py-1 rounded-lg border text-xs cursor-pointer transition-all inline-flex items-center gap-1"
                          style={
                            isSel
                              ? {
                                  background: 'var(--accent)',
                                  borderColor: 'var(--accent)',
                                  color: '#fff',
                                  fontWeight: 600,
                                }
                              : {
                                  background: 'var(--sub)',
                                  borderColor: 'var(--border)',
                                  color: 'var(--muted)',
                                  opacity: selectedVal ? 0.55 : 0.8,
                                }
                          }
                        >
                          <span>{o.value}</span>
                          <span
                            className="text-[10px] tabular-nums"
                            style={{ opacity: isSel ? 0.85 : 0.7 }}
                          >
                            {o.count}
                          </span>
                        </button>
                      );
                    })}
                  </div>
                </div>
              );
            })
          )}
        </div>

        {error && <div className="text-xs text-red-600">{error}</div>}
      </div>

      <div className="surface-card p-4 space-y-2.5">
        <div className="flex items-center justify-between text-xs" style={{ color: 'var(--muted)' }}>
          <span>
            {loading
              ? '正在按条件检索记录…'
              : `预览前 ${rows.length} 条命中记录（导出时包含全部 ${total ?? 0} 条）`}
          </span>
        </div>
        <div className="space-y-2 max-h-[520px] overflow-auto pr-1">
          {rows.map((r) => {
            const isHist = r.record_type === 'history_event';
            const preview = isHist
              ? r.ticket
                ? `网元单据：${JSON.stringify(r.ticket)}`
                : (r.dialogue_turns || [])
                    .map((t) => `${t.role === 'user' ? '用户' : '助手'}：${t.content}`)
                    .join(' ｜ ')
              : r.user_turn1 || '';
            return (
              <div
                key={r.record_id}
                className="rounded-xl border p-3 text-xs space-y-1.5"
                style={{ borderColor: 'var(--border)', background: 'var(--sub)' }}
              >
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className={`pill text-[10px] ${isHist ? 'pill-gray' : 'pill-blue'}`}>
                    {isHist ? '历史事件' : '评测题'}
                  </span>
                  <span className="font-mono font-semibold">{r.record_id}</span>
                  {r.tags.intent_count && (
                    <span className="pill pill-gray text-[10px]">{String(r.tags.intent_count)}</span>
                  )}
                  {r.tags.business_scene && (
                    <span className="pill pill-gray text-[10px]">{String(r.tags.business_scene)}</span>
                  )}
                  {r.tags.app_id && (
                    <span className="pill pill-gray text-[10px]">{String(r.tags.app_id)}</span>
                  )}
                  {r.tags.carrier && (
                    <span className="pill pill-gray text-[10px]">{String(r.tags.carrier)}</span>
                  )}
                  {isHist && r.tags.should_write_memory && (
                    <span className="pill pill-ok text-[10px]">{String(r.tags.should_write_memory)}</span>
                  )}
                </div>
                <div className="leading-relaxed break-all">{preview}</div>
              </div>
            );
          })}
          {!loading && rows.length === 0 && (
            <div className="text-center py-8 text-xs" style={{ color: 'var(--muted)' }}>
              当前标签组合下暂无命中记录，点击上方高亮标签可取消对应筛选条件
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
