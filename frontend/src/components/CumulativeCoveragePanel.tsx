import { useEffect, useState } from 'react';
import { ArrowUpRight, CheckCircle2, Circle } from 'lucide-react';
import { api, req } from '../api';
import { fetchTaskCoverage, getCachedSync } from '../utils/rollingPrefetch';

type TaskItem = {
  id: string;
  title: string;
  polarity: string;
  eval_mode: string;
  count: number;
  covered: boolean;
  example_cid: string;
  example_uid: string;
  example_run_id?: string;
  history_checks?: {run_id: string; persona_id: string; case_id: string; description: string; evidence_ids: string[]}[];
};

type BranchItem = {
  name: string;
  total: number;
  covered: number;
  tasks: TaskItem[];
};

type LevelItem = {
  name: string;
  pool: string;
  eval_mode: string;
  total: number;
  covered: number;
  branches: BranchItem[];
};

type ModeItem = {
  code: string;
  name: string;
  turn_group?: string;
  count: number;
};

type CumulativePayload = {
  total_batches: number;
  batch_labels: string[];
  total_users: number;
  total_cases: number;
  total_events: number;
  task_coverage_65: {
    total_tasks: number;
    covered_tasks: number;
    regular_total: number;
    regular_covered: number;
    holdout_total: number;
    holdout_covered: number;
    levels: LevelItem[];
  };
  interaction_modes: ModeItem[];
  actual_ratios: Record<string, number>;
  target_ratios: Record<string, number>;
};

const RATIO_CN: Record<string, string> = {
  natural_language_ratio: '自然语言输入占比',
  semi_structured_3gpp_opt1_ratio: '半结构化输入占比',
  requires_memory_ratio: '需要记忆的题目占比',
  positive_ratio: '正向样例占比',
  composite_ratio: '一题多考占比',
};

// 一项任务只计入一个主要能力，保留每项任务的命中数及样例链接。
function category(id: string): [string,string] {
  if (id === 'F3_RESOURCE_ROUTE') return ['分级意图路由','知识库与套餐查询'];
  if (/^I3_NEG_/.test(id)) return ['分级意图路由','域外拒识与闲聊'];
  if (/^I2_NEG_/.test(id)) return ['分级意图路由','咨询与执行边界'];
  if (id === 'I2_POS_CLARIFY_MISSING') return ['多轮会话交互','信息补充与澄清'];
  if (/^I3_POS_/.test(id)) return ['多轮会话交互','协商、改口与规则答疑'];
  if (/^I1_/.test(id)) return ['分级意图理解','意图拆解与参数理解'];
  if (/^I2_/.test(id)) return ['分级意图理解','间接诉求与场景推断'];
  const memory = '记忆萃取、更新与召回';
  if (/^M1_/.test(id)) return [memory,'记忆萃取'];
  if (/^M2_/.test(id) || id === 'F3_STOP_OLD') return [memory,'记忆更新'];
  if (/^(F[123]|E4)_/.test(id)) return [memory,'记忆召回'];
  return ['待归类','待归类'];
}

export function capabilityGroups(levels: LevelItem[]) {
  const groups = new Map<string,Map<string,TaskItem[]>>();
  for (const level of levels) for (const branch of level.branches) for (const task of branch.tasks) {
    const [group,name] = category(task.id);
    if (!groups.has(group)) groups.set(group,new Map());
    const branches = groups.get(group)!;
    if (!branches.has(name)) branches.set(name,[]);
    branches.get(name)!.push(task);
  }
  const order = ['分级意图路由','分级意图理解','多轮会话交互','记忆萃取、更新与召回','待归类'];
  const counts = (tasks: TaskItem[]) => ({ total: tasks.length, covered: tasks.filter(t => t.covered).length });
  return order.filter(name => groups.has(name)).map(name => {
    const branches = Array.from(groups.get(name)!, ([name,tasks]) => ({name,tasks,...counts(tasks)}));
    return {name,branches,...counts(branches.flatMap(b => b.tasks))};
  });
}

const MODULE_NUM = ['一', '二', '三', '四'];

export function CumulativeCoveragePanel({
  refreshKey,
  runId,
  modeFilter,
  onModeFilterChange,
  onJumpQaCase,
}: {
  refreshKey: string;
  runId: string;
  modeFilter: 'all' | 'use_llm' | 'dry_run';
  onModeFilterChange: (m: 'all' | 'use_llm' | 'dry_run') => void;
  onJumpQaCase: (targetRunId: string, query: string) => void;
}) {
  const [scope, setScope] = useState<'bench' | 'cumulative' | 'single'>(refreshKey === 'standalone' ? 'bench' : runId ? 'single' : 'cumulative');
  const [selected, setSelected] = useState('');
  const [benchData, setBenchData] = useState<CumulativePayload | null>(null);
  const [taskFilter, setTaskFilter] = useState<'all' | 'covered' | 'missing'>('all');
  const [cumData, setCumData] = useState<CumulativePayload | null>(() =>
    getCachedSync<CumulativePayload>(`task-coverage:${modeFilter}`),
  );
  const [singleData, setSingleData] = useState<CumulativePayload | null>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    if (scope !== 'bench') return;
    let cancelled = false;
    setError('');
    req<CumulativePayload>('/api/runs/task-coverage')
      .then(d => { if (!cancelled) setBenchData(d); })
      .catch(e => { if (!cancelled) setError(e.message); });
    return () => { cancelled = true; };
  }, [scope, refreshKey, runId]);

  useEffect(() => {
    if (scope !== 'cumulative') return;
    let cancelled = false;
    setError('');
    fetchTaskCoverage<CumulativePayload>(modeFilter)
      .then(d => { if (!cancelled) setCumData(d); })
      .catch(e => { if (!cancelled) setError(e.message); });
    return () => { cancelled = true; };
  }, [refreshKey, modeFilter, scope]);

  useEffect(() => {
    if (scope !== 'single' || !runId) return;
    setError('');
    let cancelled = false;
    setSingleData(null);
    api
      .getRunOverview(runId)
      .then((ov: Record<string, any>) => {
        if (cancelled) return;
        setSingleData({
          total_batches: 1,
          batch_labels: [runId],
          total_users: Number(ov.summary?.total_users || 0),
          total_cases: Number(ov.summary?.total_sessions || 0),
          total_events: 0,
          task_coverage_65: ov.task_coverage_65 || {
            total_tasks: 65,
            covered_tasks: 0,
            regular_total: 53,
            regular_covered: 0,
            holdout_total: 12,
            holdout_covered: 0,
            levels: [],
          },
          interaction_modes: ov.interaction_modes || [],
          actual_ratios: ov.session_metrics?.actual_ratios || {},
          target_ratios: ov.session_metrics?.target_ratios || {},
        });
      })
      .catch((e) => { if (!cancelled) setError(e.message); });
    return () => { cancelled = true; };
  }, [runId, scope]);

  if (error) return <div role="alert" className="surface-card p-4 text-xs text-red-600">{error}</div>;

  const data = scope === 'bench' ? benchData : scope === 'cumulative' ? cumData : singleData;
  if (!data) {
    return <div className="surface-card p-8 text-center text-xs text-[var(--muted)]">正在汇总 65 项任务覆盖情况…</div>;
  }

  const tc = data.task_coverage_65;
  const groups = capabilityGroups(tc.levels || []);
  const active = groups.find(g => g.name === selected);
  const total = active?.total ?? tc.total_tasks;
  const covered = active?.covered ?? tc.covered_tasks;
  const tasks = groups.flatMap(g => g.branches).flatMap(b => b.tasks);
  const mapped = tasks.reduce((n,t) => n + t.count, 0);
  const primary = tasks.filter(t => t.count > 0).length;
  const checks = tasks.flatMap(t => t.history_checks || []);
  const covPct = tc.total_tasks ? Math.round((tc.covered_tasks / tc.total_tasks) * 1000) / 10 : 0;
  const regPct = tc.regular_total ? Math.round((tc.regular_covered / tc.regular_total) * 1000) / 10 : 0;
  const modes = data.interaction_modes || [];
  const coveredModes = modes.filter((m) => m.count > 0).length;
  const modePct = modes.length ? Math.round((coveredModes / modes.length) * 1000) / 10 : 0;

  return (
    <div className="space-y-4">
      {/* 范围与来源切换条 */}
      <div className="surface-card px-4 py-2.5 flex flex-wrap items-center justify-between gap-2 text-xs">
        <div className="flex flex-wrap items-center gap-2">
          <div className="inline-flex rounded-lg p-0.5 border" style={{ borderColor: 'var(--border)', background: 'var(--sub)' }}>
            {([['bench','Bench 全部批次'],['single','仅当前批次'],['cumulative','历史滚动批次']] as const).map(([key,label]) => (
              <button key={key} type="button" disabled={key === 'single' && !runId}
                aria-pressed={scope === key}
                className="px-2.5 py-1 rounded-md text-xs font-medium cursor-pointer border-0"
                style={scope === key ? {background:'var(--card)',color:'var(--accent)'} : {background:'transparent',color:'var(--muted)'}}
                onClick={() => setScope(key)}>{label}</button>
            ))}
          </div>

          {scope === 'cumulative' && (
            <select
              className="inp-soft py-1 text-xs"
              value={modeFilter}
              onChange={(e) => onModeFilterChange(e.target.value as 'all' | 'use_llm' | 'dry_run')}
            >
              <option value="all">全部来源批次</option>
              <option value="use_llm">仅百炼正式批次</option>
              <option value="dry_run">仅结构试跑批次</option>
            </select>
          )}
        </div>

        <div className="text-[11px]" style={{ color: 'var(--muted)' }}>
          {scope === 'single' ? runId : `共 ${data.total_batches} 批`} · {data.total_users} 条故事线 · {data.total_cases} 段会话
        </div>
      </div>

      {/* 顶部 KPI 概览卡片 */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
        <div className="surface-card p-4 relative overflow-hidden">
          <div className="absolute top-0 left-0 right-0 h-0.5" style={{ background: 'var(--accent)' }} />
          <div className="text-xs font-medium" style={{ color: 'var(--muted)' }}>
            {scope !== 'single' ? '累计归档规模' : '当前批次规模'}
          </div>
          <div className="flex items-baseline gap-2 mt-1.5">
            <span className="text-2xl font-bold tracking-tight">{data.total_cases}</span>
            <span className="text-xs" style={{ color: 'var(--muted)' }}>段会话</span>
          </div>
          <div className="text-[11px] mt-1.5" style={{ color: 'var(--muted)' }}>
            {data.total_batches} 批 · {data.total_users} 条故事线
            {data.total_events > 0 ? ` · ${data.total_events} 条历史事件` : ''}
          </div>
        </div>

        <div className="surface-card p-4 relative overflow-hidden">
          <div className="absolute top-0 left-0 right-0 h-0.5" style={{ background: '#2D8A56' }} />
          <div className="flex items-center justify-between text-xs font-medium" style={{ color: 'var(--muted)' }}>
            <span>65 项任务总覆盖</span>
            <span className="font-semibold" style={{ color: 'var(--ok-fg)' }}>{covPct}%</span>
          </div>
          <div className="flex items-baseline gap-1.5 mt-1.5">
            <span className="text-2xl font-bold tracking-tight" style={{ color: 'var(--ok-fg)' }}>
              {tc.covered_tasks}
            </span>
            <span className="text-sm font-medium" style={{ color: 'var(--muted)' }}>/ {tc.total_tasks}</span>
          </div>
          <div className="h-1.5 rounded-full overflow-hidden mt-2" style={{ background: 'var(--sub)' }}>
            <div className="h-full rounded-full transition-all" style={{ width: `${covPct}%`, background: '#2D8A56' }} />
          </div>
        </div>

        <div className="surface-card p-4 relative overflow-hidden">
          <div className="absolute top-0 left-0 right-0 h-0.5" style={{ background: '#2563EB' }} />
          <div className="flex items-center justify-between text-xs font-medium" style={{ color: 'var(--muted)' }}>
            <span>常规池 / 留出池进度</span>
            <span className="font-semibold" style={{ color: 'var(--accent)' }}>{regPct}%</span>
          </div>
          <div className="flex items-baseline gap-2 mt-1.5">
            <span className="text-2xl font-bold tracking-tight">{tc.regular_covered}/{tc.regular_total}</span>
            <span className="text-xs" style={{ color: 'var(--muted)' }}>常规池</span>
          </div>
          <div className="text-[11px] mt-1.5" style={{ color: 'var(--muted)' }}>
            留出泛化对照池：{tc.holdout_covered} / {tc.holdout_total}
          </div>
        </div>

        <div className="surface-card p-4 relative overflow-hidden">
          <div className="absolute top-0 left-0 right-0 h-0.5" style={{ background: '#7C3AED' }} />
          <div className="flex items-center justify-between text-xs font-medium" style={{ color: 'var(--muted)' }}>
            <span>交互模式覆盖</span>
            <span className="font-semibold" style={{ color: '#6D28D9' }}>{modePct}%</span>
          </div>
          <div className="flex items-baseline gap-1.5 mt-1.5">
            <span className="text-2xl font-bold tracking-tight">{coveredModes}</span>
            <span className="text-sm font-medium" style={{ color: 'var(--muted)' }}>/ {modes.length}</span>
          </div>
          <div className="h-1.5 rounded-full overflow-hidden mt-2" style={{ background: 'var(--sub)' }}>
            <div className="h-full rounded-full transition-all" style={{ width: `${modePct}%`, background: '#7C3AED' }} />
          </div>
        </div>
      </div>

      <div className="flex items-center justify-between gap-2 text-xs">
        <strong>点击能力卡片查看具体任务</strong>
        <button type="button" className={active ? 'btn-soft' : 'btn-accent'} aria-pressed={!active}
          onClick={() => { setSelected(''); setTaskFilter('all'); }}>全部能力</button>
      </div>
      <div role="group" aria-label="按能力筛选" style={{display:'grid', gridAutoFlow:'column', gridAutoColumns:'minmax(180px,1fr)', gap:12, overflowX:'auto', padding:3}}>
        {groups.map(g => <button key={g.name} type="button" aria-pressed={selected === g.name}
          onClick={() => { setSelected(selected === g.name ? '' : g.name); setTaskFilter('all'); }}
          className="surface-card p-4 text-left cursor-pointer"
          style={{color:'var(--text)',border:'1px solid '+(selected === g.name ? 'var(--accent)' : 'var(--border)'),
            background:selected === g.name ? 'color-mix(in srgb,var(--accent) 8%,var(--card))' : 'var(--card)'}}>
          <span className="text-xs font-semibold">{g.name}</span>
          <span className="flex justify-between items-baseline mt-2">
            <b className="text-xl">{g.covered} / {g.total}</b>
            <span className="text-xs">{Math.round(1000*g.covered/g.total)/10}%</span>
          </span>
          <span className="block h-1.5 mt-2 rounded-full overflow-hidden" style={{background:'var(--sub)'}}>
            <span className="block h-full" style={{width: (100*g.covered/g.total)+'%', background:'var(--accent)'}} />
          </span>
          <span className="block text-xs mt-2" style={{color:g.covered === g.total ? 'var(--ok-fg)' : 'var(--muted)'}}>
            {g.covered === g.total ? '已全部覆盖' : `待补充 ${g.total-g.covered} 项`}
          </span>
        </button>)}
      </div>
      {/* 65 项任务覆盖矩阵 */}
      <div className="surface-card p-4 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-sm font-bold m-0 flex items-center gap-2">
              <span className="inline-block w-1 h-4 rounded-full" style={{ background: 'var(--accent)' }} />
              {active?.name || '全部能力'} · 任务覆盖矩阵
            </h2>
            <p className="text-[11px] mt-0.5 mb-0" style={{ color: 'var(--muted)' }}>
              {data.total_cases} 段会话中，{mapped} 段匹配到 {primary} 类主任务。
              {checks.length > 0 && <>另有 {checks.length} 个历史核查实例，补充 {tc.covered_tasks-primary} 类任务，不增加会话数。</>}
              覆盖率按任务种类去重，不代表模型通过率。
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-1.5 text-xs">
            {([
              ['all', `全部 (${total})`],
              ['covered', `已覆盖 (${covered})`],
              ['missing', `待补充 (${Math.max(0, total - covered)})`],
            ] as const).map(([k, lbl]) => (
              <button
                key={k}
                type="button"
                className={taskFilter === k ? 'btn-accent py-1 px-2.5 text-xs' : 'btn-soft py-1 px-2.5 text-xs'}
                onClick={() => setTaskFilter(k)}
              >
                {lbl}
              </button>
            ))}
          </div>
        </div>

        <div className="space-y-5">
          {taskFilter === 'missing' && total === covered && <p className="text-sm">所选范围内的任务均已有样例。</p>}
          {taskFilter === 'covered' && !covered && <p className="text-sm">所选范围内暂无已覆盖任务。</p>}
          {groups.map((lv, lvIdx) => {
            if (active && active !== lv) return null;
            const visibleBranches = (lv.branches || [])
              .map((br) => ({
                ...br,
                filteredTasks: (br.tasks || []).filter((t) =>
                  taskFilter === 'all' ? true : taskFilter === 'covered' ? t.covered : !t.covered,
                ),
              }))
              .filter((br) => br.filteredTasks.length > 0);
            if (!visibleBranches.length) return null;

            return (
              <div key={lvIdx} className="space-y-3">
                <div
                  className="flex items-center justify-between px-3 py-2 rounded-lg"
                  style={{ background: 'var(--sub)' }}
                >
                  <div className="text-xs font-bold">
                    {MODULE_NUM[lvIdx] || lvIdx + 1}、{lv.name}
                  </div>
                  <span className={`pill text-[11px] ${lv.covered > 0 ? 'pill-ok' : 'pill-gray'}`}>
                    已覆盖 {lv.covered} / {lv.total}
                  </span>
                </div>

                <div className="space-y-3 pl-1">
                  {visibleBranches.map((br, brIdx) => (
                    <div key={brIdx} className="space-y-1.5">
                      <div className="flex items-center gap-2 text-xs">
                        <span className="font-semibold" style={{ color: 'var(--text)' }}>{br.name}</span>
                        <span className="text-[11px] font-mono" style={{ color: 'var(--muted)' }}>
                          {br.covered}/{br.total}
                        </span>
                      </div>
                      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-2.5">
                        {br.filteredTasks.map((t) => (
                          <div
                            key={t.id}
                            className="rounded-xl border p-3 text-xs flex flex-col justify-between gap-2 transition-shadow hover:shadow-sm"
                            style={
                              t.covered
                                ? {
                                    background: 'var(--ok-bg)',
                                    borderColor: 'var(--ok-bd)',
                                    borderLeftWidth: '3px',
                                    borderLeftColor: '#2D8A56',
                                  }
                                : {
                                    background: 'var(--card)',
                                    borderColor: 'var(--border)',
                                    opacity: 0.72,
                                  }
                            }
                          >
                            <div className="flex items-center justify-between gap-1.5">
                              <div className="flex items-center gap-1.5">
                                {t.covered ? (
                                  <CheckCircle2 size={13} style={{ color: 'var(--ok-fg)' }} />
                                ) : (
                                  <Circle size={12} style={{ color: 'var(--muted)' }} />
                                )}
                                <span
                                  className={`pill text-[10px] py-0 px-1.5 ${
                                    t.polarity === '负向' ? 'pill-warn' : 'pill-blue'
                                  }`}
                                >
                                  {t.polarity}
                                </span>
                              </div>
                              <span
                                className="font-bold tabular-nums"
                                style={{ color: t.covered ? 'var(--ok-fg)' : 'var(--muted)' }}
                              >
                                {t.count > 0 ? t.count + ' 题' : t.history_checks?.length ? t.history_checks.length + ' 个历史核查' : '待补充'}
                              </span>
                            </div>

                            <div className="font-medium leading-snug text-[12.5px]">{t.title}</div>

                            <div className="pt-1 border-t flex items-center justify-between text-[11px]" style={{ borderColor: t.covered ? 'var(--ok-bd)' : 'var(--border)' }}>
                              {t.history_checks?.length ? (
                                <details className="w-full">
                                  <summary className="cursor-pointer font-medium" style={{color:'var(--accent)'}}>查看历史核查依据</summary>
                                  <div className="max-h-56 overflow-y-auto">
                                    {t.history_checks.map(h => <div key={h.run_id+h.persona_id} className="py-2 space-y-1">
                                      <div>{h.description}</div>
                                      <div className="break-all">证据 · {h.evidence_ids.join('、')}</div>
                                      <button type="button" className="btn-soft text-xs" onClick={() => onJumpQaCase(h.run_id, h.case_id)}>
                                        查看对应会话 ↗
                                      </button>
                                    </div>)}
                                  </div>
                                </details>
                              ) : t.covered ? (
                                <button
                                  type="button"
                                  className="inline-flex items-center gap-0.5 font-medium bg-transparent border-0 cursor-pointer p-0 hover:underline"
                                  style={{ color: 'var(--accent)' }}
                                  onClick={() =>
                                    onJumpQaCase(t.example_run_id || runId, t.example_cid || t.example_uid)
                                  }
                                >
                                  查看样例 ({t.example_uid || t.example_cid})
                                  <ArrowUpRight size={12} />
                                </button>
                              ) : (
                                <span style={{ color: 'var(--muted)' }}>待后续批次补充</span>
                              )}
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* 交互模式覆盖快览 + 比例核对 */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="surface-card p-4 lg:col-span-2 space-y-2.5">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-bold m-0">交互模式覆盖快览</h3>
            <span className="pill pill-blue text-[11px]">{coveredModes} / {modes.length} 种已覆盖</span>
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 gap-2">
            {modes.map((m) => (
              <div
                key={m.code}
                className="rounded-lg border px-2.5 py-2 text-xs flex items-center justify-between gap-1.5 transition-colors"
                style={
                  m.count > 0
                    ? { background: 'var(--ok-bg)', borderColor: 'var(--ok-bd)', cursor: 'pointer' }
                    : { background: 'var(--card)', borderColor: 'var(--border)', opacity: 0.65 }
                }
                onClick={() => m.count > 0 && onJumpQaCase(runId, m.code)}
              >
                <span className="font-medium truncate" title={m.name}>{m.name}</span>
                <span className="font-bold shrink-0 tabular-nums" style={{ color: m.count > 0 ? 'var(--ok-fg)' : 'var(--muted)' }}>
                  {m.count}
                </span>
              </div>
            ))}
          </div>
        </div>

        <div className="surface-card p-4 space-y-2.5">
          <h3 className="text-sm font-bold m-0">
            {scope !== 'single' ? '累计题型比例核对' : '当前批次比例核对'}
          </h3>
          <div className="space-y-2.5">
            {Object.keys(data.actual_ratios || {}).map((k) => {
              const av = Number(data.actual_ratios[k] || 0) * 100;
              const tv = Number((data.target_ratios || {})[k] || 0) * 100;
              return (
                <div key={k} className="space-y-1 text-xs">
                  <div className="flex justify-between">
                    <span className="font-medium">{RATIO_CN[k] || k}</span>
                    <span className="tabular-nums">
                      <strong>{av.toFixed(1)}%</strong>
                      <span className="text-[11px] ml-1" style={{ color: 'var(--muted)' }}>
                        (目标 {tv.toFixed(0)}%)
                      </span>
                    </span>
                  </div>
                  <div className="relative h-2 rounded-full overflow-visible" style={{ background: 'var(--sub)' }}>
                    <div
                      className="h-full rounded-full"
                      style={{ width: `${Math.min(100, av)}%`, background: 'var(--accent)' }}
                    />
                    <div
                      className="absolute -top-0.5 -bottom-0.5 w-0.5 bg-black/60 rounded"
                      style={{ left: `${Math.min(100, tv)}%` }}
                      title={`目标 ${tv.toFixed(0)}%`}
                    />
                  </div>
                </div>
              );
            })}
          </div>
        </div>
      </div>
    </div>
  );
}
