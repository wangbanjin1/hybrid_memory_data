import { useEffect, useState } from 'react';
import { ChevronDown, ChevronRight, Download, X } from 'lucide-react';
import { req } from '../api';
import { RollingValuePanel } from '../components/RollingValuePanel';

type Node = { name: string; path: string; children: Node[] };
type Batch = {
  batch_id: string; created_at: string; seed: number; mode: string; count: number;
  max_cases?: number; batch_cases?: number; batch_events?: number;
  total: number; total_cases?: number; total_events?: number;
  leaves: number; leaf_total: number; pairs: number; tasks: number;
};
type EvalCaseRow = {
  case_id: string; sample_id: string; batch_id: string;
  task_id: string; task_title: string; input_modality: string;
  user_turn1: string; follow_up_turns: string[];
  factor_paths: string[]; expected_gt: Record<string, unknown>;
  history_events: unknown[];
};
type HistoryEventRow = {
  node_id: string; sample_id: string; batch_id: string;
  event_role: string; timestamp: string; carrier: string; input_modality: string;
  dialogue_turns: { role: string; content: string }[];
  ticket: Record<string, unknown> | null;
  structured_label: Record<string, unknown>;
  factor_paths: string[];
};
type TargetMode = 'cases' | 'events';
const groups = { all_of: 'AND 同时满足', any_of: 'OR 满足任一', exclude: 'NOT 排除' };
type Group = keyof typeof groups;
const keys = Object.keys(groups) as Group[];
const empty: Record<Group, string[]> = { all_of: [], any_of: [], exclude: [] };
const base = '/api/rolling';

function Branch({ node, query, selected, toggle }: {
  node: Node; query: string; selected: string[]; toggle: (path: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const expanded = open || !!query;
  return <li>
    <div className="flex items-start gap-1 py-1">
      {node.children.length ? <button className="mt-0.5" aria-expanded={expanded}
        aria-label={node.name} onClick={() => setOpen(!open)}>
        {expanded ? <ChevronDown size={15}/> : <ChevronRight size={15}/>}
      </button> : <span className="w-[15px]"/>}
      <label className="flex items-start gap-1.5 cursor-pointer" title={node.path}>
        <input type="checkbox" className="mt-0.5" checked={selected.includes(node.path)}
          onChange={() => toggle(node.path)}/>{node.name}
      </label>
    </div>
    {expanded && <ul className="ml-3 border-l border-[var(--border)] pl-1">
      {node.children.map(n => <Branch key={n.path} node={n} query={query}
        selected={selected} toggle={toggle}/>)}
    </ul>}
  </li>;
}

function filterTree(nodes: Node[], q: string): Node[] {
  if (!q) return nodes;
  return nodes.flatMap(n => {
    if (n.path.toLowerCase().includes(q)) return [n];
    const children = filterTree(n.children, q);
    return children.length ? [{ ...n, children }] : [];
  });
}

export function RollingPage({ readOnly }: { readOnly: boolean }) {
  const [tree, setTree] = useState<Node[]>([]);
  const [viewMode, setViewMode] = useState<'filter' | 'value'>('filter');
  const [query, setQuery] = useState('');
  const [target, setTarget] = useState<TargetMode>('cases');
  const [group, setGroup] = useState<Group>('all_of');
  const [filters, setFilters] = useState(empty);
  const [batches, setBatches] = useState<Batch[]>([]);
  const [batch, setBatch] = useState('');
  const [count, setCount] = useState('10');
  const [maxCases, setMaxCases] = useState('4');
  const [seed, setSeed] = useState('42');
  const [mode, setMode] = useState('dry_run');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [offset, setOffset] = useState(0);
  const [result, setResult] = useState<{ total: number; target: TargetMode; rows: (EvalCaseRow | HistoryEventRow)[] }>();
  const body = JSON.stringify({ ...filters, target, batch_id: batch || null });
  const latest = batches[0];
  const nodes = filterTree(tree, query.trim().toLowerCase());

  useEffect(() => {
    req<Node[]>(base + '/tree').then(setTree).catch(e => setError(e.message));
    req<Batch[]>(base + '/batches').then(setBatches).catch(e => setError(e.message));
  }, []);
  useEffect(() => {
    const ctrl = new AbortController();
    setResult(undefined);
    req<{ total: number; target: TargetMode; rows: (EvalCaseRow | HistoryEventRow)[] }>(
      base + '/search?offset=' + offset,
      { method: 'POST', body, signal: ctrl.signal },
    )
      .then(data => { if (!ctrl.signal.aborted) setResult(data); })
      .catch(e => { if (!ctrl.signal.aborted) setError(e.message); });
    return () => ctrl.abort();
  }, [body, offset, latest?.batch_id]);

  function toggle(key: Group, path: string) {
    setOffset(0);
    const list = filters[key];
    setFilters({ ...filters, [key]: list.includes(path) ? list.filter(x => x !== path) : [...list, path] });
  }

  async function generate() {
    if (mode === 'use_llm' && !window.confirm('将调用百炼生成 ' + count + ' 个样本并消耗额度，继续吗？')) return;
    setBusy(true);
    setError('');
    try {
      await req<Batch>(base + '/batches', {
        method: 'POST',
        body: JSON.stringify({ count: Number(count), max_cases: Number(maxCases), seed: Number(seed), mode }),
      });
      setBatch('');
      setOffset(0);
      setBatches(await req<Batch[]>(base + '/batches'));
    } catch (e) { setError(String(e)); }
    finally { setBusy(false); }
  }

  async function download(fmt: string) {
    try {
      const response = await fetch(base + '/export/' + fmt, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body,
      });
      if (!response.ok) throw new Error('导出失败，请重试');
      const link = document.createElement('a');
      link.href = URL.createObjectURL(await response.blob());
      link.download = `rolling_${target}.${fmt}`;
      link.click();
      setTimeout(() => URL.revokeObjectURL(link.href), 1000);
    } catch (e) { setError(String(e)); }
  }

  return <section className="space-y-3 text-sm">
    <div className="surface-card p-4 flex flex-wrap gap-4 justify-between items-center">
      <div><h1 className="text-lg font-semibold">滚动评测集与训练数据筛选</h1>
        <p className="text-xs text-[var(--muted)] mt-1">{latest
          ? `累计 ${latest.total} 样本 · ${latest.total_cases ?? '-'} 道评测题 · ${latest.total_events ?? '-'} 条历史事件 · 叶子 ${latest.leaves}/${latest.leaf_total} · 任务 ${latest.tasks}/65`
          : '暂无批次'}</p>
        <div className="flex gap-1.5 mt-2 text-xs">
          <button className={viewMode === 'filter' ? 'btn-accent' : 'btn-soft'}
            onClick={() => setViewMode('filter')}>因子筛选与导出</button>
          <button className={viewMode === 'value' ? 'btn-accent' : 'btn-soft'}
            onClick={() => setViewMode('value')}>增量覆盖与价值看板</button>
        </div>
      </div>
      {!readOnly && <form className="flex gap-2 items-center flex-wrap"
        onSubmit={e => { e.preventDefault(); void generate(); }}>
        <label>样本数 <input className="inp-soft w-16" type="number" required min={1} max={500}
          value={count} onChange={e => setCount(e.target.value)}/></label>
        <label>每样本题数 <input className="inp-soft w-14" type="number" required min={1} max={6}
          value={maxCases} onChange={e => setMaxCases(e.target.value)}/></label>
        <label>种子 <input className="inp-soft w-20" type="number" required
          value={seed} onChange={e => setSeed(e.target.value)}/></label>
        <select className="inp-soft" value={mode} onChange={e => setMode(e.target.value)}>
          <option value="dry_run">结构试跑 · 免费</option><option value="use_llm">百炼渲染 · 付费</option>
        </select>
        <button disabled={busy} className="btn-accent">{busy ? '生成中…' : '生成下一批'}</button>
      </form>}
    </div>
    {error && <div role="alert" className="text-red-600">{error} <button onClick={() => setError('')}>关闭</button></div>}
    {viewMode === 'value' ? <RollingValuePanel refreshKey={latest?.batch_id ?? 'empty'} /> : (
    <div className="grid gap-3 lg:grid-cols-[320px_minmax(0,1fr)] items-start">
      <aside className="surface-card p-3 text-xs lg:sticky lg:top-2">
        <div className="flex gap-1 mb-2">
          <button className={target === 'cases' ? 'btn-accent flex-1' : 'btn-soft flex-1'}
            onClick={() => { setTarget('cases'); setOffset(0); }}>评测题目</button>
          <button className={target === 'events' ? 'btn-accent flex-1' : 'btn-soft flex-1'}
            onClick={() => { setTarget('events'); setOffset(0); }}>历史事件（训练）</button>
        </div>
        <div className="flex justify-between items-center mb-2"><strong>因子树路径筛选</strong>
          <button onClick={() => { setFilters(empty); setOffset(0); }}>清空条件</button>
        </div>
        <input className="inp-soft w-full" placeholder="搜索节点或完整路径（如 半结构化 / 单据 / 多业务）" type="search"
          value={query} onChange={e => setQuery(e.target.value)}/>
        <div className="flex gap-1 my-2">{keys.map(k => <button key={k} aria-pressed={group === k}
          className={group === k ? 'btn-accent' : 'btn-soft'} onClick={() => setGroup(k)}>
          {groups[k].split(' ')[0]} ({filters[k].length})
        </button>)}</div>
        <p className="text-[var(--muted)] mb-2">{groups[group]} · 勾选父节点包含整棵子树</p>
        <ul className="max-h-[54vh] overflow-auto">{nodes.length ? nodes.map(n =>
          <Branch key={n.path} node={n} query={query.trim()} selected={filters[group]}
            toggle={p => toggle(group, p)}/>) : '未找到节点'}</ul>
      </aside>
      <div className="space-y-2 min-w-0">
        <div className="surface-card p-3 space-y-2">
          <div className="flex flex-wrap items-center gap-2">
            <select className="inp-soft max-w-full" value={batch} onChange={e => {
              setBatch(e.target.value); setOffset(0);
            }}>
              <option value="">全部批次 ({batches.length})</option>
              {batches.map(b => <option key={b.batch_id} value={b.batch_id}>
                {new Date(b.created_at).toLocaleString()} · {b.count} 样本/{b.batch_cases ?? '-'} 题 · {b.mode} · 种子 {b.seed}
              </option>)}
            </select>
            <strong className="mr-auto" aria-live="polite">
              {result ? `命中 ${result.total} ${target === 'cases' ? '道评测题' : '条历史事件'}` : '查询中…'}
            </strong>
            {['jsonl', 'xlsx'].map(fmt => <button key={fmt} className="btn-soft" disabled={!result?.total}
              onClick={() => download(fmt)}><Download size={14}/>{fmt === 'xlsx' ? 'Excel' : 'JSONL'}</button>)}
          </div>
          {keys.map(k => filters[k].map(p => <button key={k+p} onClick={() => toggle(k,p)}
            className="surface-sub p-2 text-xs flex items-center gap-2 w-full text-left">
            <strong>{groups[k].split(' ')[0]}</strong>{p}<X className="ml-auto shrink-0" size={14}/>
          </button>))}
          {result && result.total > 20 && <div className="flex items-center justify-end gap-2">
            <button className="btn-soft" disabled={!offset} onClick={() => setOffset(offset-20)}>上一页</button>
            {offset/20+1} / {Math.ceil(result.total/20)}
            <button className="btn-soft" disabled={offset+20 >= result.total} onClick={() => setOffset(offset+20)}>下一页</button>
          </div>}
        </div>
        {result?.total === 0 && <p className="surface-card p-6 text-center">暂无命中记录</p>}
        {result?.target === 'cases' && (result.rows as EvalCaseRow[]).map(r => (
          <article key={r.case_id} className="surface-card p-4 space-y-2">
            <div className="flex flex-wrap gap-2 items-center text-xs text-[var(--muted)]">
              <span className="font-mono">{r.case_id}</span>
              <span className="px-1.5 py-0.5 rounded bg-[var(--surface-sub)]">{r.task_id} · {r.task_title}</span>
              <span className="px-1.5 py-0.5 rounded bg-[var(--surface-sub)]">{r.input_modality}</span>
              <span>前置历史 {r.history_events.length} 条</span>
            </div>
            <p className="whitespace-pre-wrap break-all">{r.user_turn1}</p>
            {r.follow_up_turns.map((t,i) => <p key={i} className="text-xs">第 {i+2} 轮 · {t}</p>)}
            <details><summary className="cursor-pointer text-xs">完整因子路径 ({r.factor_paths.length})</summary>
              <ul className="text-xs leading-6 mt-2">{r.factor_paths.map(p => <li key={p}>{p}</li>)}</ul>
            </details>
            <details><summary className="cursor-pointer text-xs">结构化真值标签（expected_gt）</summary>
              <pre className="code-panel p-2 text-xs whitespace-pre-wrap break-all">{JSON.stringify(r.expected_gt,null,2)}</pre>
            </details>
          </article>
        ))}
        {result?.target === 'events' && (result.rows as HistoryEventRow[]).map(r => (
          <article key={r.node_id} className="surface-card p-4 space-y-2">
            <div className="flex flex-wrap gap-2 items-center text-xs text-[var(--muted)]">
              <span className="font-mono">{r.node_id}</span>
              <span className="px-1.5 py-0.5 rounded bg-[var(--surface-sub)]">{r.carrier}</span>
              <span className="px-1.5 py-0.5 rounded bg-[var(--surface-sub)]">{r.input_modality}</span>
              <span>{r.event_role} · {r.timestamp}</span>
            </div>
            {r.dialogue_turns.length > 0 && <div className="space-y-1">
              {r.dialogue_turns.map((t, i) => <p key={i} className="text-xs whitespace-pre-wrap break-all">
                <strong>{t.role}：</strong>{t.content}
              </p>)}
            </div>}
            {r.ticket && <pre className="code-panel p-2 text-xs whitespace-pre-wrap break-all">{JSON.stringify(r.ticket, null, 2)}</pre>}
            <details><summary className="cursor-pointer text-xs">事件因子路径 ({r.factor_paths.length})</summary>
              <ul className="text-xs leading-6 mt-2">{r.factor_paths.map(p => <li key={p}>{p}</li>)}</ul>
            </details>
            <details><summary className="cursor-pointer text-xs">训练结构化标签（structured_label）</summary>
              <pre className="code-panel p-2 text-xs whitespace-pre-wrap break-all">{JSON.stringify(r.structured_label,null,2)}</pre>
            </details>
          </article>
        ))}
      </div>
    </div>
    )}
  </section>;
}
