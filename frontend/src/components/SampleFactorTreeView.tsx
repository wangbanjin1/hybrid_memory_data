import { useEffect, useMemo, useState } from 'react';
import { ArrowLeft, ChevronDown, ChevronRight, GitBranch, Search } from 'lucide-react';
import { req } from '../api';
import { ProfileEvidence, type MatchTrace, type ProfileBase } from './ProfileEvidence';

import { FactorEvidence, type Alignment } from './FactorEvidence';

type TreeNode = { name: string; path: string; children: TreeNode[] };

type FactorBoundItem = {
  layer: string;
  feature: string;
  value: string | string[];
  evidence_paths?: string[];
  active?: boolean;
};

type PoolIndependentItem = {
  layer: string;
  feature: string;
  value: string;
};

type ProfileDerivation = {
  match_trace?: MatchTrace | null;
  independent_base_attributes?: ProfileBase;
  base_seed_source?: string;
  has_history?: boolean;
  factor_determined?: FactorBoundItem[];
  pool_independent?: PoolIndependentItem[];
};

interface SampleFactorTreeViewProps {
  personaId: string;
  factorPaths: string[];
  plannedPaths?: string[];
  alignment?: Alignment[];
  routing?: {
    track_cn?: string;
    reason?: string;
    evidence_paths?: string[];
    eval_dimensions?: string[];
    case_budget?: string;
  };
  profileDerivation?: ProfileDerivation;
  onBack: () => void;
}

function hasHitInSubtree(node: TreeNode, hitSet: Set<string>): boolean {
  if (hitSet.has(node.path)) return true;
  return node.children.some((c) => hasHitInSubtree(c, hitSet));
}

function filterTreeByQuery(nodes: TreeNode[], q: string, onlyHits: boolean, hitSet: Set<string>): TreeNode[] {
  return nodes.flatMap((n) => {
    // 已停用的旧取值仅在查看实际使用过它的归档样本时保留。
    if (n.name === '旧回执迟到' && !hitSet.has(n.path)) return [];
    if (onlyHits && !hasHitInSubtree(n, hitSet)) return [];
    if (!q) {
      return [{ ...n, children: filterTreeByQuery(n.children, q, onlyHits, hitSet) }];
    }
    if (n.path.toLowerCase().includes(q)) {
      return [{ ...n, children: filterTreeByQuery(n.children, '', onlyHits, hitSet) }];
    }
    const kids = filterTreeByQuery(n.children, q, onlyHits, hitSet);
    return kids.length ? [{ ...n, children: kids }] : [];
  });
}

function TreeBranch({
  node,
  hitSet,
  autoExpand,
}: {
  node: TreeNode;
  hitSet: Set<string>;
  autoExpand: boolean;
}) {
  const isHit = hitSet.has(node.path);
  const subHit = useMemo(() => hasHitInSubtree(node, hitSet), [node, hitSet]);
  const [open, setOpen] = useState(autoExpand || subHit);
  const expanded = autoExpand || open;

  return (
    <li className="my-0.5">
      <div
        className={`flex items-start gap-1.5 rounded px-1.5 py-0.5 ${
          isHit ? 'bg-[var(--accent-soft,rgba(37,99,235,0.12))] font-semibold' : ''
        }`}
        style={!subHit ? { color: 'var(--muted)', opacity: 0.55 } : undefined}
        title={node.path}
      >
        {node.children.length > 0 ? (
          <button
            className="mt-0.5 shrink-0"
            onClick={() => setOpen((v) => !v)}
            aria-label={node.name}
          >
            {expanded ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
          </button>
        ) : (
          <span className="w-[14px] shrink-0 text-center">{isHit ? '●' : '·'}</span>
        )}
        <span className="break-all">{node.name}</span>
        {isHit && (
          <span className="ml-auto shrink-0 rounded px-1.5 py-0 text-[10px] pill-blue">命中</span>
        )}
      </div>
      {expanded && node.children.length > 0 && (
        <ul className="ml-4 border-l border-[var(--border)] pl-2">
          {node.children.map((c) => (
            <TreeBranch key={c.path} node={c} hitSet={hitSet} autoExpand={autoExpand} />
          ))}
        </ul>
      )}
    </li>
  );
}

export function SampleFactorTreeView({
  personaId,
  factorPaths: originalPaths,
  alignment = [],
  plannedPaths,
  routing,
  profileDerivation,
  onBack,
}: SampleFactorTreeViewProps) {
  const [tree, setTree] = useState<TreeNode[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [onlyHits, setOnlyHits] = useState(true);
  const [query, setQuery] = useState('');
  const [activeDim, setActiveDim] = useState<string>('ALL');
  const [selectedLine, setSelectedLine] = useState('');
  const [showPlan, setShowPlan] = useState(!!plannedPaths?.length);
  const observedPaths = useMemo(() => Array.from(new Set([
    ...originalPaths, ...alignment.flatMap(item => item.mapped_paths ?? item.observed_paths)
  ])), [originalPaths, alignment]);
  const allPaths = showPlan && plannedPaths?.length ? plannedPaths : observedPaths;
  function switchSource(plan: boolean) {
    setShowPlan(plan);
    setSelectedLine('');
    setOnlyHits(true);
    setQuery('');
  }
  const trace = profileDerivation?.match_trace;
  const line = trace?.子线证据.find(l => l.子线 === selectedLine);
  const factorPaths = useMemo(() => line ? allPaths.filter(p => line.路径.includes(p)) : allPaths, [line, allPaths]);

  useEffect(() => {
    setLoading(true);
    req<TreeNode[]>('/api/rolling/tree')
      .then(setTree)
      .catch((e) => setError(String(e)))
      .finally(() => setLoading(false));
  }, []);

  const hitSet = useMemo(() => {
    const set = new Set<string>();
    for (const p of factorPaths) {
      const segs = p.split(' / ');
      for (let i = 1; i <= segs.length; i++) {
        set.add(segs.slice(0, i).join(' / '));
      }
    }
    return set;
  }, [factorPaths]);

  const dimStats = useMemo(() => {
    const dims = ['故事线', '场景任务', '交互过程', '意图表达'];
    return dims.map((d) => ({
      name: d,
      count: factorPaths.filter((p) => p.startsWith(d + ' / ') || p === d).length,
    }));
  }, [factorPaths]);

  const visibleTree = useMemo(() => {
    const baseNodes = activeDim === 'ALL' ? tree : tree.filter((n) => n.name === activeDim);
    return filterTreeByQuery(baseNodes, query.trim().toLowerCase(), onlyHits, hitSet);
  }, [tree, activeDim, query, onlyHits, hitSet]);

  const historicalPaths = useMemo(() => {
    if (!tree.length) return [];
    const known = new Set<string>();
    function visit(n: TreeNode) { known.add(n.path); n.children.forEach(visit); }
    tree.forEach(visit);
    return factorPaths.filter(p => !known.has(p) &&
      (activeDim === 'ALL' || p.startsWith(activeDim + ' / ')) &&
      p.toLowerCase().includes(query.trim().toLowerCase()));
  }, [tree, factorPaths, activeDim, query]);

  const factorDetermined = profileDerivation?.factor_determined || [];
  const poolIndependent = profileDerivation?.pool_independent || [];

  return (
    <section className="space-y-3 text-xs">
      {/* 顶部返回栏与概览 */}
      <div className="surface-card p-3 flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2.5">
          <button className="btn-soft flex items-center gap-1" onClick={onBack}>
            <ArrowLeft size={14} /> 返回样本 {personaId}
          </button>
          <div>
            <div className="text-sm font-bold flex items-center gap-1.5">
              <GitBranch size={15} style={{ color: 'var(--accent)' }} />
              所选因子与画像维度（{personaId}）
            </div>
            <div className="text-[11px]" style={{ color: 'var(--muted)' }}>
              {line ? `${line.子线}对应的因子路径` : '整条故事线'} · {showPlan ? '原始规划' : '生成记录'} <strong>{factorPaths.length}</strong> 项
              {routing?.track_cn ? ` · 样本类型：${routing.track_cn}` : ''}
            </div>
          </div>
        </div>
        <div className="flex flex-wrap gap-1.5">
          <button
            className={activeDim === 'ALL' ? 'btn-accent' : 'btn-soft'}
            onClick={() => setActiveDim('ALL')}
          >
            全部维度 ({factorPaths.length})
          </button>
          {dimStats.map((d) => (
            <button
              key={d.name}
              className={activeDim === d.name ? 'btn-accent' : 'btn-soft'}
              onClick={() => setActiveDim(d.name)}
            >
              {d.name} ({d.count})
            </button>
          ))}
        </div>
      </div>

      <div className="surface-sub p-2.5 flex flex-wrap gap-2 items-center">
        {!!plannedPaths?.length && <button type="button" aria-pressed={showPlan}
          className={showPlan?'btn-accent':'btn-soft'} onClick={()=>switchSource(true)}>
          故事线原始规划 ({plannedPaths.length})
        </button>}
        <button type="button" aria-pressed={!showPlan}
          className={!showPlan?'btn-accent':'btn-soft'} onClick={()=>switchSource(false)}>
          生成记录 ({observedPaths.length})
        </button>
        <span style={{color:'var(--muted)'}}>{showPlan
          ? '显示整条故事线生成前选定的因子，包含取值为“否”的条件。'
          : (plannedPaths?.length ? '含生成记录和按原文补标的因子，未识别不代表未出现。' : '本样本未保存原始规划，仅显示生成记录。')}</span>
      </div>

      {!showPlan && !line && <FactorEvidence items={alignment} />}
      {routing?.reason && (
        <div className="surface-sub p-2.5 text-xs space-y-1">
          <div>
            <strong>样本类型与历史判定说明：</strong>
            <span>{routing.reason}</span>
          </div>
          {Array.isArray(routing.eval_dimensions) && routing.eval_dimensions.length > 0 && (
            <div className="text-[11px] text-slate-600">
              <strong>对应评测点：</strong>
              <span>{routing.eval_dimensions.join(' · ')}</span>
              {routing.case_budget ? `（建议题量：${routing.case_budget}）` : ''}
            </div>
          )}
        </div>
      )}

      {error && <div className="text-red-600">{error}</div>}

      <div className="grid grid-cols-1 lg:grid-cols-[minmax(0,1.25fr)_minmax(0,1fr)] gap-3 items-start">
        {/* 左侧：实时因子树选区高亮视图 */}
        <div className="surface-card p-3 space-y-2.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <strong className="text-xs">一、因子树 · {showPlan?'故事线原始规划':'生成记录'}</strong>
            <div className="flex items-center gap-2">
              <label className="flex items-center gap-1 cursor-pointer">
                <input
                  type="checkbox"
                  checked={onlyHits}
                  onChange={(e) => setOnlyHits(e.target.checked)}
                />
                只看已选分支
              </label>
            </div>
          </div>
          <div className="relative">
            <Search size={13} className="absolute left-2.5 top-2 text-[var(--muted)]" />
            <input
              className="inp-soft w-full pl-7"
              type="search"
              placeholder="搜索因子节点或完整路径…"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
            />
          </div>
          {!!historicalPaths.length && <details className="surface-sub p-2">
            <summary className="cursor-pointer">当前因子树中未匹配的历史路径 ({historicalPaths.length})</summary>
            {historicalPaths.map(p=><div key={p} className="mt-2">{p}</div>)}
          </details>}
          {loading ? (
            <div className="p-4 text-center" style={{ color: 'var(--muted)' }}>
              正在加载最新因子树…
            </div>
          ) : factorPaths.length === 0 ? (
            <div className="p-4 text-center" style={{ color: 'var(--muted)' }}>
              该历史批次样本未记录因子树路径（仅滚动批次携带完整因子选区）。
            </div>
          ) : (
            <ul className="max-h-[65vh] overflow-auto pr-1">
              {visibleTree.map((n) => (
                <TreeBranch
                  key={n.path}
                  node={n}
                  hitSet={hitSet}
                  autoExpand={onlyHits || !!query.trim()}
                />
              ))}
            </ul>
          )}
        </div>

        {/* 右侧：当前因子选区 → 用户画像三层确定性归属 */}
        {profileDerivation?.independent_base_attributes?.six_dim_demand ?
          <ProfileEvidence trace={trace} base={profileDerivation.independent_base_attributes}
            selected={selectedLine} select={name => {
              setShowPlan(!name && !!plannedPaths?.length);
              setSelectedLine(name); setActiveDim('ALL'); setOnlyHits(true); setQuery('');
            }} /> :
        <div className="space-y-3">
          <div className="surface-card p-3 space-y-2">
            <div className="flex items-center justify-between">
              <strong className="text-xs" style={{ color: 'var(--accent)' }}>
                二、当前因子选区可直接确定的画像特征
              </strong>
              <span className="pill pill-blue text-[10px]">行为画像 + 模拟设定</span>
            </div>
            {factorDetermined.length > 0 ? (
              <div className="space-y-2">
                {factorDetermined.map((item) => {
                  const isActive = item.active !== false;
                  const valTxt = Array.isArray(item.value)
                    ? item.value.length > 0
                      ? item.value.join('、')
                      : '—（未命中）'
                    : item.value || '—';
                  return (
                    <div
                      key={item.feature}
                      className="surface-sub p-2 rounded space-y-1"
                      style={!isActive ? { opacity: 0.65 } : undefined}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span>
                          <strong>{item.feature}：</strong>
                          <span>{valTxt}</span>
                        </span>
                        <span className="pill pill-gray text-[10px] shrink-0">{item.layer}</span>
                      </div>
                      {(item.evidence_paths || []).length > 0 ? (
                        <div className="flex flex-wrap gap-1">
                          {(item.evidence_paths || []).map((ep) => (
                            <span key={ep} className="pill pill-blue text-[10px]" title={ep}>
                              {ep.split(' / ').slice(-2).join(' / ')}
                            </span>
                          ))}
                        </div>
                      ) : (
                        <div className="text-[11px]" style={{ color: 'var(--muted)' }}>
                          依据：本次因子组合未触发该项，保持默认/置空
                        </div>
                      )}
                    </div>
                  );
                })}
              </div>
            ) : (
              <p style={{ color: 'var(--muted)' }}>暂无结构化画像归属记录。</p>
            )}
          </div>

          <div className="surface-card p-3 space-y-2">
            <div className="flex items-center justify-between">
              <strong className="text-xs" style={{ color: 'var(--accent)' }}>
                三、因子选区不能唯一确定的画像特征
              </strong>
              <span className="pill pill-gray text-[10px]">画像池独立选择</span>
            </div>
            <p className="text-[11px]" style={{ color: 'var(--muted)' }}>
              以下特征无法由因子树唯一推导，由 300 人用户画像池按套餐合法性与低复用轮转独立选出：
            </p>
            <div className="space-y-1.5">
              {poolIndependent.map((item) => (
                <div key={item.feature} className="surface-sub p-2 rounded flex justify-between gap-2">
                  <strong>{item.feature}</strong>
                  <span className="text-right break-all">{item.value || '—'}</span>
                </div>
              ))}
            </div>
          </div>
        </div>}
      </div>
    </section>
  );
}
