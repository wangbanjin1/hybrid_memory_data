import { profileLabel } from './ProfileEvidence';
import { reviewText } from './reviewText';
import { useMemo, useState } from 'react';
import {
  AlertTriangle,
  Bot,
  Check,
  Clock,
  Copy,
  FileCode2,
  GitBranch,
  Layers,
  Link2,
  Radio,
  ShieldAlert,
  Sparkles,
  User,
} from 'lucide-react';
import { StoryLanes, describeStory, lineOf, eventLabels } from './StoryLanes';
import type { MatchTrace } from './ProfileEvidence';

export interface ReferenceTurn {
  轮次: number;
  角色: 'User' | 'Agent';
  内容: string;
  参考动作?: string;
  动作说明?: string;
}

export interface DynamicStreamEvent {
  编号: string;
  应用?: string;
  原题动作?: string;
  此前记录数?: number;
  执行方式?: string;
  来源会话?: string;
  运行情况?: Array<{序号:number;应用:string;用途:string;状态:string;单据?:string;上报?:string}>;
  历史阶段?: string;
  补充信息?: Record<string, unknown>;
  子线: string;
  发生时刻: string;
  可见时刻: string;
  类型: '网元单据' | '预置单据' | '迟到回执' | '历史会话' | '当前会话';
  输入形态: '网元单据' | '预置单据' | '自然语言' | '半结构化' | '结构化';
  内容: any;
  单据?: {
    单据编号: string;
    对象: string;
    用途: string;
    参数: Record<string, any>;
    选择来源: string;
    执行结果: string;
  } | null;
  可按需披露?: Array<{
    字段: string;
    回复值: string;
    触发动作: string;
    更新参数?: Record<string, any>;
  }>;
  参考动作?: Array<{
    动作: string;
    字段?: string[];
    模板?: Array<{
      场景?: string;
      对象: string;
      用途: string;
      时间窗: string;
      参数?: Record<string, any>;
      app?: string;
      business_id?: string;
      target_date?: string;
      start_time?: string;
      end_time?: string;
      duration_min?: number | null;
      kqi?: Record<string, any>;
      required_kqi_keys?: string[];
      optional_kqi_keys?: string[];
      optional_kqi_included?: boolean;
    }>;
    引用证据?: string[];
    记忆写入?: Record<string, any>;
  }>;
  参考对话?: ReferenceTurn[];
  题目设计用意?: string;
  动态模拟提示词?: string;
  记忆解决说明?: string;
  参考轮次?: number;
  允许额外澄清轮数?: number;
  允许替代字段?: string[];
  禁用证据?: string[];
  预期记忆变化?: {
    应写入?: Record<string, any>;
    禁止写入键?: string[];
    过期键?: string[];
    回退后应生效?: Record<string, any>;
  };
  临时有效期至?: string | null;
  评测能力?: string[];
  跨线依据?: Record<string, string>;
  子线规划路径?: string[];
}

export interface MemoryTimelineRow {
  event_id: string;
  event_type: string;
  subline: string;
  timestamp: string;
  memory_before: Record<string, any>;
  temp_entries_before?: Record<string, any>;
  write: Record<string, any>;
  ttl_until?: string | null;
  rollback: Record<string, any>;
  forbidden_write: string[];
  cited_evidence: string[];
  forbidden_evidence: string[];
  explanation?: string;
}

export interface SessionSummaryRow {
  event_id: string;
  event_type: string;
  subline: string;
  eval_category?: string;
  eval_cat_tone?: 'blue' | 'purple' | 'ok' | 'gray';
  primary_dim?: string;
  polarity?: string;
  cross_dims?: string;
  abilities: string[];
  causal_titles: string[];
  memory_dep: string;
  memory_dep_tone: 'blue' | 'purple' | 'ok' | 'gray';
  interaction_type: string;
  input_modality: string;
  mount_stage?: string;
  final_action: string;
  ref_turns: number;
}

export interface CausalChainRow {
  id: string;
  period: string;
  period_tag: string;
  abilities: string[];
  title: string;
  arrangement: string;
  target_memories: string[];
  source_nodes: Array<{ id: string; label: string }>;
  session_nodes: string[];
}

export interface EvolutionStageCard {
  stage_title: string;
  timestamp: string;
  cutoff_node: string;
  active_pref_count: number;
  active_prefs: Record<string, any>;
  badge: string;
  badge_tone: 'ok' | 'warn' | 'blue' | 'gray';
  detail: string;
  source_nodes: Array<{ id: string; label: string }>;
  blocked_items: string[];
  mounted_sessions: string[];
}

export interface DynamicStreamPayload {
  story_id: string;
  story_name: string;
  legacy_source?: string;
  service_usage?: {阶段:string;频率:string;初始记录数:number;会话后单据:number;历史天数?:number;计划历史单据?:number};
  rebuilt_plan?: { batch:number; paths:string[]; requests:number; customized_package:boolean };
  story_overview?: Array<{
    线路: string; 应用: string; 单据: number; 历史会话: number; 当前会话: number;
    规律: string; 记忆摘要?: string; 异常?: number; 门槛: number | null; 形成次数: number; 依据: string[]; 失败: number;
    交互: Record<string, number>;
  }>;
  match_mode: string;
  persona_summary: {
    画像溯源?: MatchTrace | null;
    画像种子: string;
    匹配方式: string;
    职业画像: string;
    活跃周期?: string;
    套餐档位: string;
    体验分基线?: number;
    支持低时延加速?: boolean;
    支持上行加速?: boolean;
    常用应用: string[];
    常用应用ID?: string[];
    活跃时段: number[];
    历史网络特征?: {
      five_g_share?: number;
      workday_share?: number;
      n_cells?: number;
    };
    行为特征标签?: string[];
    主沟通性格?: {
      label?: string;
      behavior?: string;
    };
    说话风格?: string;
    常用口头禅?: string[];
    场所映射: Record<string, string>;
    个性化表达映射?: Record<string, string>;
  };
  planning_paths: string[];
  session_cases?: Record<string, string>;
  session_checks?: Array<{事件:string; 连续联合:boolean; 独立只读:boolean; 候选任务?:string[]}>;
  ticket_count: number;
  history_count: number;
  ticket_ratio: number | null;
  session_summary?: SessionSummaryRow[];
  causal_chains?: CausalChainRow[];
  evolution_stages?: EvolutionStageCard[];
  memory_timeline?: MemoryTimelineRow[];
  events: DynamicStreamEvent[];
}

const OPT1_KEYS = [
  'Intent ID',
  'Issuer/Owner',
  'Intent Priority',
  'Intent type',
  'Intent Description',
  'Object',
  'Constraint',
  'target',
];

function isTicketEvent(ev: DynamicStreamEvent): boolean {
  return ev.类型 === '网元单据' || ev.类型 === '预置单据' || ev.类型 === '迟到回执';
}

function fmtTime(iso: string | undefined): string {
  if (!iso) return '—';
  return iso.replace('T', ' ').slice(0, 16);
}

function fmtShortTime(iso: string | undefined): string {
  if (!iso) return '—';
  return iso.replace('T', ' ').slice(5, 16);
}

function fmtRateMbps(kbps: number | undefined): string {
  if (kbps == null || Number.isNaN(Number(kbps))) return '-';
  return `${(Number(kbps) / 1000).toFixed(1)} Mbps`;
}

function normAction(act: string | undefined): string {
  if (!act) return '—';
  return act === '交付' || act === '闭环' ? '生成意图模板' : act;
}

function fmtParams(params: Record<string, any> | undefined): string {
  if (!params || Object.keys(params).length === 0) return '默认规格';
  return Object.entries(params)
    .map(([k, v]) => (typeof v === 'boolean' ? (v ? k : `不${k}`) : `${k}=${v}`))
    .join(' · ');
}

function fmtKqiValue(key: string, val: any, bizId?: string): string {
  if (val == null) return '';
  if (key === 'resolution') return `${val}P`;
  if (key === 'rtt_ms') return `时延≤${val}ms`;
  if (key === 'jitter_ms') return `抖动≤${val}ms`;
  if (key === 'buffer_ms') return `起播≤${Number(val) / 1000}s`;
  if (key === 'bitrate_kbps') {
    const lbl = bizId === 'download' || bizId === 'browsing' ? '速率' : '码率';
    return `${lbl}≥${Math.round(Number(val) / 100) / 10}Mbps`;
  }
  if (key === 'loss_ratio') return `丢包≤${(Number(val) * 100).toFixed(1)}%`;
  if (key === 'stall_ratio') return `卡顿≤${(Number(val) * 100).toFixed(1)}%`;
  return `${key}=${val}`;
}

export function DynamicStoryWorkbench({
  stream,
  initialCaseId, onCaseChange,
  onOpenFactorTree,
}: {
  initialCaseId?: string;
  onCaseChange?: (id:string) => void;
  stream: DynamicStreamPayload;
  onOpenFactorTree?: () => void;
}) {
  const [filter, setFilter] = useState<'all' | 'ticket' | 'session' | 'key'>('all');
  const [highlightedId, setHighlightedId] = useState<string | null>(null);
  const [rawJsonOpen, setRawJsonOpen] = useState<Record<string, boolean>>({});
  const [copiedId, setCopiedId] = useState<string | null>(null);

  const events = stream.events || [];
  const short = eventLabels(events);
  const [viewed, setViewed] = useState(() => Object.entries(stream.session_cases || {}).find(([,id]) => id === initialCaseId)?.[0]);
  function showSession(id: string) {
    setViewed(id);
    const caseId = stream.session_cases?.[id];
    if (caseId) onCaseChange?.(caseId);
  }
  const sessionEvents = useMemo(() => events.filter((e) => !isTicketEvent(e)), [events]);
  const lateReceipts = useMemo(() => events.filter((e) => e.类型 === '迟到回执'), [events]);
  const { lines, label } = useMemo(() => describeStory(events), [events]);
  const [line, setLine] = useState('');
  const scoped = line ? events.filter(e => lineOf(e) === line) : events;
  const ticketCount = scoped.filter(isTicketEvent).length;
  const modalities = useMemo(
    () => Array.from(new Set(sessionEvents.map((e) => e.输入形态))),
    [sessionEvents],
  );
  const sessionSummary = stream.session_summary || [];
  const causalChains = stream.causal_chains || [];
  const evolutionStages = stream.evolution_stages || [];

  const visibleEvents = useMemo(() => {
    return events.filter((ev) => {
      if (line && lineOf(ev) !== line) return false;
      const isTkt = isTicketEvent(ev);
      if (filter === 'ticket') return isTkt;
      if (filter === 'session') return !isTkt;
      if (filter === 'key') {
        const hasMem =
          Object.keys(ev.预期记忆变化?.应写入 || {}).length > 0 ||
          Object.keys(ev.预期记忆变化?.回退后应生效 || {}).length > 0 ||
          (ev.预期记忆变化?.禁止写入键 || []).length > 0 ||
          Boolean(ev.临时有效期至) ||
          (ev.参考动作 || []).some((a) => (a.引用证据 || []).length > 0);
        const hasDisc = (ev.可按需披露 || []).length > 0;
        return ev.类型 === '当前会话' || ev.类型 === '迟到回执' || hasMem || hasDisc;
      }
      return true;
    });
  }, [events, filter, line]);

  const jumpToEvent = (eventId: string) => {
    setLine('');
    if (filter !== 'all') setFilter('all');
    setHighlightedId(eventId);
    window.setTimeout(() => {
      const el = document.getElementById(`dyn-ev-${eventId}`);
      if (el) el.scrollIntoView({ behavior: 'smooth', block: 'center' });
    }, 60);
    window.setTimeout(() => {
      setHighlightedId((cur) => (cur === eventId ? null : cur));
    }, 2600);
  };

  const copyText = (id: string, text: string) => {
    if (!text) return;
    navigator.clipboard?.writeText(text).catch(() => undefined);
    setCopiedId(id);
    window.setTimeout(() => setCopiedId((cur) => (cur === id ? null : cur)), 1600);
  };

  const pb = stream.persona_summary;
  const ratioPct =
    stream.ticket_ratio != null ? `${(stream.ticket_ratio * 100).toFixed(1)}%` : '空白历史';

  return (
    <div className="space-y-4">
      {/* 一、动态样本总览与画像绑定 */}
      <div
        className="surface-card p-4 space-y-3"
        style={{ borderLeftWidth: '4px', borderLeftColor: 'var(--accent)' }}
      >
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-mono font-bold text-sm" style={{ color: 'var(--accent)' }}>
                {stream.story_id}
              </span>
              <span className="pill pill-blue text-[11px]">{stream.legacy_source ? '历史批次 · 逐会话评审' : '动态会话样本'}</span>

              <span className="pill pill-purple text-[11px]">{label}</span>
              {lateReceipts.length > 0 && (
                <span className="pill pill-warn text-[11px]">延迟收到的单据 × {lateReceipts.length}</span>
              )}
            </div>
            <h2 className="text-base font-bold mt-1.5 mb-0">{reviewText(stream.story_name)}</h2>
          </div>
          {onOpenFactorTree && (
            <button
              type="button"
              className="btn-soft py-1.5 px-3 text-xs flex items-center gap-1.5"
              onClick={onOpenFactorTree}
            >
              <GitBranch size={13} /> 查看因子与画像维度
            </button>
          )}
        </div>

        {stream.service_usage && <div className="surface-sub rounded-lg p-3 text-xs flex flex-wrap items-center gap-3">
          <strong>保障服务使用情况</strong>
          <span className="pill pill-blue">{stream.service_usage.阶段}</span>
          <span>{stream.service_usage.频率}使用</span>
          <span>初始记录 {stream.service_usage.初始记录数} 条</span>
          {!!stream.service_usage.历史天数 && <span>历史窗口 {stream.service_usage.历史天数} 天 · 计划 {stream.service_usage.计划历史单据} 张单据</span>}
          <span>会话关联 {stream.service_usage.会话后单据} 张单据</span>
          <span style={{color:'var(--muted)'}}>模拟设定，与画像网络活跃度分开</span>
        </div>}
        {stream.rebuilt_plan && <details className="surface-sub p-3 text-xs rounded-lg leading-relaxed">
          <summary className="cursor-pointer">第 {stream.rebuilt_plan.batch} 批 · 原组合与本次生成结果 · {stream.rebuilt_plan.requests} 道请求</summary>
          <p>连续会话可见此前对话和已上报单据。阶段快照题只使用指定阶段的记录。下方业务线和画像按本次实际记录汇总。{stream.rebuilt_plan.customized_package ? '套餐按原组合调整。' : ''}</p>
          {stream.rebuilt_plan.paths.length ? <><p>原规划路径仅供对照，实际命中以本次事件和会话为准。</p>
            <ul>{stream.rebuilt_plan.paths.map(p => <li key={p}>{p}</li>)}</ul></> : <p>原批次未保存树路径，沿用故事线设置和逐题任务组合。</p>}
        </details>}
        {stream.legacy_source && <div className="surface-sub p-3 text-xs rounded-lg leading-relaxed">
          <strong>来自第 {Number(stream.legacy_source.split('_')[1])} 批 · 待动态回放</strong>
          <div>原题共用历史，每道题按各自的时间和历史阶段独立评测，题目之间不写入记忆。历史对话保留原文，原题只有首轮输入和后续交互规则。</div>
          {stream.history_count > 0 && <div>按应用和用途整理主支线。以原主应用为主线，未指定时取最早出现的应用。使用规律来自历史单据。因子树只标出可从原记录核对的维度。</div>}
        </div>}
        <StoryLanes events={events} paths={stream.planning_paths} jump={jumpToEvent}
          checks={stream.session_checks} selectedSession={viewed} onSession={showSession} filterLine={name => {
          setLine(name);
          setFilter('all');
          document.getElementById('dyn-flow')?.scrollIntoView({behavior:'smooth'});
        }} />
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
          <div className="rounded-lg border p-2.5 text-xs" style={{ borderColor: 'var(--border)', background: 'var(--sub)' }}>
            <div style={{ color: 'var(--muted)' }}>事件总数</div>
            <div className="text-lg font-bold mt-0.5 tabular-nums">{events.length} 条</div>
            <div className="text-[11px]" style={{ color: 'var(--muted)' }}>
              网元单据 {stream.ticket_count} 条 ＋ 评测会话 {sessionEvents.length} 条
            </div>
          </div>
          <div className="rounded-lg border p-2.5 text-xs" style={{ borderColor: 'var(--border)', background: 'var(--sub)' }}>
            <div style={{ color: 'var(--muted)' }}>单据占历史会话和单据总数的比例</div>
            <div className="text-lg font-bold mt-0.5 tabular-nums" style={{ color: 'var(--ok-fg)' }}>
              {ratioPct}
            </div>
            <div className="text-[11px]" style={{ color: 'var(--muted)' }}>
              {stream.history_count > 0
                ? `${stream.ticket_count} / ${stream.history_count} 条`
                : '首次使用，无历史记录'}
            </div>
          </div>
          <div className="rounded-lg border p-2.5 text-xs" style={{ borderColor: 'var(--border)', background: 'var(--sub)' }}>
            <div style={{ color: 'var(--muted)' }}>会话输入形态</div>
            <div className="flex flex-wrap gap-1 mt-1.5">
              {modalities.map((m) => (
                <span key={m} className="pill pill-blue text-[10px] py-0 px-1.5">
                  {m}
                </span>
              ))}
            </div>
          </div>
          <div className="rounded-lg border p-2.5 text-xs" style={{ borderColor: 'var(--border)', background: 'var(--sub)' }}>
            <div style={{ color: 'var(--muted)' }}>评测会话</div>
            <div className="text-lg font-bold mt-0.5">{sessionEvents.length} 段</div>
            <div className="text-[11px]" style={{ color: 'var(--muted)' }}>
              历史 {sessionEvents.filter(e => e.类型 === '历史会话').length} 段 · 当前 {sessionEvents.filter(e => e.类型 === '当前会话').length} 段
            </div>
          </div>
        </div>

        {!!stream.story_overview?.length && <section className="surface-sub p-3 rounded-lg text-xs space-y-2">
          <strong>各条故事线的使用规律与记忆形成</strong>
          <div className="overflow-x-auto">
            <table className="w-full text-left leading-relaxed">
              <thead><tr>{['业务','使用规律','历史记录','偏好形成依据','会话形式（含当前）'].map(h =>
                <th key={h} className="px-2 pb-1">{h}</th>)}</tr></thead>
              <tbody>{stream.story_overview.map(row =>
                <tr key={row.线路} className="border-t align-top" style={{borderColor:'var(--border)'}}>
                  <td className="p-2 font-semibold">{row.线路 === '域外' ? '域外' : row.线路 + ' · ' + row.应用}</td>
                  <td className="p-2">{row.规律}</td>
                  <td className="p-2">{row.单据} 条单据 · {row.历史会话} 段会话
                    {!!row.异常 && <div>其中 {row.异常} 条记录出现卡顿</div>}
                    {!!row.失败 && <div>其中 {row.失败} 条单据执行失败</div>}</td>
                  <td className="p-2">
                    {row.记忆摘要 ? <>{row.记忆摘要}
                      {row.依据.length > 0 && <div>周期记录 {row.依据.map(id => <button key={id} type="button" className="btn-soft text-xs" onClick={() => jumpToEvent(id)}>{short(id)}</button>)}</div>}
                    </> : row.门槛 ? <>
                      <div>至少 {row.门槛} 次，第 {row.形成次数} 次确认偏好</div>
                      {row.依据.map(id => <button type="button" key={id} className="btn-soft mr-1 text-xs"
                        onClick={() => jumpToEvent(id)}>{short(id)}</button>)}
                    </> : row.历史会话 || row.单据 ?
                      (events.some(e => e.子线 === row.线路 && e.类型 === '历史会话' &&
                        Object.keys(e.预期记忆变化?.应写入 || {}).length) ? '用户在会话中明确指定' : '未形成长期偏好')
                      : '无历史记录'}
                  </td>
                  <td className="p-2">{Object.entries(row.交互).map(([mode,n]) =>
                    <div key={mode}>{mode} × {n}</div>)}{!Object.keys(row.交互).length && '无会话'}</td>
                </tr>)}</tbody>
            </table>
          </div>
        </section>}
        <div id="dyn-persona" className="scroll-mt-40 space-y-2">
        {pb.画像溯源 && <div className="surface-sub p-3 rounded-lg text-xs space-y-2">
          <div className="flex items-center justify-between gap-2 flex-wrap">
            <strong>{stream.legacy_source ? '各条业务线与原画像的对照' : '当前组合对应的画像维度'}</strong>
            {onOpenFactorTree && <button className="btn-soft text-xs" type="button" onClick={onOpenFactorTree}>查看各维度的原始记录 →</button>}
          </div>
          {pb.画像溯源.子线证据.map(l => <div key={l.子线} className="flex items-center flex-wrap gap-2">
            <strong>{l.子线} · {l.应用}</strong>
            {l.六维对照.filter(r => r.判断 !== '未限定').map(r =>
              <span className={/补充|未|仅/.test(r.判断) ? 'pill pill-warn' : 'pill pill-gray'} key={r.维度}>{r.维度} · {r.需求}（{profileLabel(r.判断)}）</span>)}
          </div>)}
        </div>}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-3 text-xs">
          {/* 左卡：画像池基础属性与套餐权限 */}
          <div
            className="rounded-lg border p-3 space-y-1.5"
            style={{ borderColor: 'var(--border)', background: 'var(--card)' }}
          >
            <div className="font-semibold flex items-center justify-between gap-2">
              <span className="flex items-center gap-1.5">
                <User size={13} style={{ color: 'var(--accent)' }} />
                一、用户记录与模拟设定
              </span>
              
            </div>
            <div>
              <span style={{ color: 'var(--muted)' }}>画像种子：</span>
              <code className="font-mono font-semibold">{pb.画像种子}</code>
              <span className="mx-1.5">·</span>
              <strong>{pb.职业画像}</strong>
              {pb.活跃周期 && (
                <>
                  <span className="mx-1.5">·</span>
                  <span>{({short:'短周期',medium:'中周期',long:'长周期'} as Record<string,string>)[pb.活跃周期] || pb.活跃周期}</span>
                </>
              )}
            </div>
            <div>
              <span style={{ color: 'var(--muted)' }}>套餐与基线：</span>
              <strong>{pb.套餐档位}</strong>
              {pb.体验分基线 != null && <span>（体验分基线 ≥{pb.体验分基线}）</span>}
              <span className="mx-1.5">·</span>
              <span>{pb.支持低时延加速 ? '支持低时延加速' : '不支持低时延加速'}</span>
              <span className="mx-1"> / </span>
              <span>{pb.支持上行加速 ? '支持上行加速' : '不支持上行加速'}</span>
            </div>
            <div>
              {pb.画像溯源 && !stream.legacy_source && <div>实际使用过的应用 · {pb.画像溯源.原始应用.join('、') || '无记录'}</div>}
              <span style={{ color: 'var(--muted)' }}>{stream.legacy_source ? '原画像常用应用' : '模拟用户的常用应用'} · </span>
              <strong>{(pb.常用应用 || []).join('、') || '—'}</strong>
              <span className="mx-1.5">｜</span>
              <span>活跃 {(pb.活跃时段 || []).map((h) => `${h}:00`).join(' / ') || '—'}</span>
            </div>
            {pb.历史网络特征 && (
              <div>
                <span style={{ color: 'var(--muted)' }}>历史网络特征：</span>
                <span>
                  5G 占比 {pb.历史网络特征.five_g_share != null ? `${(pb.历史网络特征.five_g_share * 100).toFixed(1)}%` : '—'}
                </span>
                <span className="mx-1.5">·</span>
                <span>
                  工作日占比 {pb.历史网络特征.workday_share != null ? `${(pb.历史网络特征.workday_share * 100).toFixed(0)}%` : '—'}
                </span>
                <span className="mx-1.5">·</span>
                <span>涉及基站 {pb.历史网络特征.n_cells ?? '—'} 个</span>
              </div>
            )}
            {(pb.行为特征标签 || []).length > 0 && (
              <div className="flex flex-wrap items-center gap-1 pt-0.5">
                <span style={{ color: 'var(--muted)' }}>行为特征标签：</span>
                {(pb.行为特征标签 || []).map((tag) => (
                  <span key={tag} className="pill pill-gray text-[10px]">
                    {tag}
                  </span>
                ))}
              </div>
            )}
          </div>

          {/* 右卡：主沟通性格、说话风格与映射设定 */}
          <div
            className="rounded-lg border p-3 space-y-1.5"
            style={{ borderColor: 'var(--border)', background: 'var(--card)' }}
          >
            <div className="font-semibold flex items-center gap-1.5">
              <Radio size={13} style={{ color: 'var(--accent)' }} />
              二、用户怎么说话，怎么称呼应用和地点
            </div>
            {pb.主沟通性格?.label && (
              <div>
                <span style={{ color: 'var(--muted)' }}>沟通特点：</span>
                <strong>{pb.主沟通性格.label}</strong>
                {pb.主沟通性格.behavior && <span style={{ color: 'var(--muted)' }}> — {pb.主沟通性格.behavior}</span>}
              </div>
            )}
            {pb.说话风格 && (
              <div>
                <span style={{ color: 'var(--muted)' }}>说话风格与口头禅：</span>
                <span>{pb.说话风格}</span>
                {(pb.常用口头禅 || []).length > 0 && (
                  <span style={{ color: 'var(--muted)' }}>（常用词：{(pb.常用口头禅 || []).join(' / ')}）</span>
                )}
              </div>
            )}
            <div className="space-y-1">
              <div style={{ color: 'var(--muted)' }}>基站对应的地点：</div>
              <div className="flex flex-wrap gap-1.5">
                {Object.entries(pb.场所映射 || {}).length > 0 ? (
                  Object.entries(pb.场所映射).map(([cid, venue]) => (
                    <span key={cid} className="pill pill-gray text-[11px] font-mono">
                      {cid} → {venue}
                    </span>
                  ))
                ) : (
                  <span style={{ color: 'var(--muted)' }}>无基站映射</span>
                )}
              </div>
            </div>
            {Object.keys(pb.个性化表达映射 || {}).length > 0 && (
              <div className="space-y-1">
                <div style={{ color: 'var(--muted)' }}>用户对应用的称呼：</div>
                <div className="flex flex-wrap gap-1.5">
                  {Object.entries(pb.个性化表达映射 || {}).map(([appId, alias]) => (
                    <span key={appId} className="pill pill-blue text-[10px]">
                      {appId} → 「{alias}」
                    </span>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
        </div>
        {/* 1.5 该用户评测会话汇总表（对齐前几批题单汇总列：评测类型 / 主维度正反 / 交叉兼考 / 记忆类型 / 会话发生阶段） */}
        {sessionSummary.length > 0 && (
          <div className="space-y-2 pt-2 border-t" style={{ borderColor: 'var(--border)' }}>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="text-xs font-bold">
                会话一览（共 {sessionSummary.length} 段）
              </div>
              <span className="text-[11px]" style={{ color: 'var(--muted)' }}>
                每段会话都参与评测。点击编号，查看参考对话、应采取的动作和判断依据。
              </span>
            </div>
            <div className="overflow-x-auto">
              <table className="data-table border" style={{ borderColor: 'var(--border)' }}>
                <thead>
                  <tr>
                    <th>会话编号</th>
                    <th>评测类型</th>
                    <th>主要考查内容（正例或反例）</th>
                    <th>同时考查</th>
                    <th>相关历史事件</th>
                    <th>用到的记忆</th>
                    <th>交互类型</th>
                    <th>输入形式</th>
                    <th>会话发生阶段</th>
                  </tr>
                </thead>
                <tbody>
                  {sessionSummary.map((row) => (
                    <tr key={row.event_id}>
                      <td className="whitespace-nowrap">
                        <button
                          type="button"
                          className="font-mono font-bold underline bg-transparent border-0 cursor-pointer p-0"
                          style={{ color: 'var(--accent)' }}
                          onClick={() => {showSession(row.event_id); jumpToEvent(row.event_id);}}
                        >
                          {row.event_id}
                        </button>
                        <span className={`pill text-[10px] ml-1.5 ${row.event_type === '当前会话' ? 'pill-blue' : 'pill-gray'}`}>
                          {row.event_type}
                        </span>
                      </td>
                      <td className="whitespace-nowrap">
                        <span
                          className={`pill text-[10px] ${
                            row.eval_cat_tone === 'blue'
                              ? 'pill-blue'
                              : row.eval_cat_tone === 'purple'
                              ? 'pill-purple'
                              : row.eval_cat_tone === 'ok'
                              ? 'pill-ok'
                              : 'pill-gray'
                          }`}
                        >
                          {reviewText(row.eval_category || '—')}
                        </span>
                      </td>
                      <td className="font-semibold text-xs">{reviewText(row.primary_dim || row.abilities.join('、'))}</td>
                      <td className="text-[11px]" style={{ color: 'var(--muted)' }}>
                        {reviewText(row.cross_dims || '-')}
                      </td>
                      <td>
                        {row.causal_titles.length > 0 ? (
                          <div className="flex flex-wrap gap-1">
                            {row.causal_titles.map((t) => (
                              <span key={t} className="pill pill-ok text-[10px]">
                                {reviewText(t)}
                              </span>
                            ))}
                          </div>
                        ) : (
                          <span style={{ color: 'var(--muted)' }}>-</span>
                        )}
                      </td>
                      <td className="whitespace-nowrap">
                        <span
                          className={`pill text-[10px] ${
                            row.memory_dep_tone === 'blue'
                              ? 'pill-blue'
                              : row.memory_dep_tone === 'purple'
                              ? 'pill-purple'
                              : row.memory_dep_tone === 'ok'
                              ? 'pill-ok'
                              : 'pill-gray'
                          }`}
                        >
                          {reviewText(row.memory_dep)}
                        </span>
                      </td>
                      <td className="whitespace-nowrap">{reviewText(row.interaction_type)}</td>
                      <td className="whitespace-nowrap">{row.input_modality}</td>
                      <td className="whitespace-nowrap">
                        <span className="pill pill-gray text-[10px]">{reviewText(row.mount_stage || '—')}</span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </div>

      {/* 2. 哪些历史记录会影响后续会话？ */}
      <div id="dyn-cause" className="scroll-mt-40 surface-card p-4 space-y-2.5">
        <div>
          <h3 className="text-sm font-bold m-0 pl-2.5 border-l-4 flex items-center gap-1.5" style={{ borderColor: 'var(--accent)' }}>
            2. 哪些历史记录会影响后续会话？
          </h3>
          <div className="text-[11px] mt-1" style={{ color: 'var(--muted)' }}>
            按时间查看哪些记录可以引用，哪些需要排除。点击编号可查看原始单据或对话。
          </div>
        </div>

        {causalChains.length === 0 ? (
          <div className="surface-sub px-3 py-2 text-xs" style={{ color: 'var(--muted)' }}>
            {stream.history_count ? '当前任务没有指定必须引用的历史记录。' : '用户首次使用，没有历史记录。缺少必要信息时，应先向用户确认。'}
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="data-table border" style={{ borderColor: 'var(--border)' }}>
              <thead>
                <tr>
                  <th className="w-28">发生时段</th>
                  <th className="w-32">评测能力</th>
                  <th className="w-64">相关历史事件</th>
                  <th>应该记住什么</th>
                  <th className="w-72">对应历史记录与会话（点击跳转）</th>
                </tr>
              </thead>
              <tbody>
                {causalChains.map((c) => (
                  <tr key={c.id}>
                    <td className="whitespace-nowrap">
                      <div className="font-mono text-[11px] font-semibold">{c.period}</div>
                      <span className="pill pill-gray text-[10px] mt-0.5">{reviewText(c.period_tag)}</span>
                    </td>
                    <td>
                      <div className="flex flex-col items-start gap-1">
                        {c.abilities.map((ab) => (
                          <span key={ab} className="pill pill-blue text-[10px]">
                            {ab}
                          </span>
                        ))}
                      </div>
                    </td>
                    <td className="text-xs leading-relaxed">
                      <div className="font-bold mb-0.5">{reviewText(c.title)}</div>
                      <div style={{ color: 'var(--muted)' }}>{reviewText(c.arrangement)}</div>
                    </td>
                    <td className="space-y-1">
                      {c.target_memories.map((m, i) => (
                        <div
                          key={i}
                          className="px-2 py-1 rounded border text-[11px]"
                          style={{ background: 'var(--sub)', borderColor: 'var(--border)' }}
                        >
                          {reviewText(m)}
                        </div>
                      ))}
                    </td>
                    <td>
                      <div className="flex flex-wrap gap-1 mb-1">
                        {c.source_nodes.map((n) => (
                          <button
                            key={n.id}
                            type="button"
                            className="pill pill-ok text-[10px] cursor-pointer border-0"
                            onClick={() => jumpToEvent(n.id)}
                          >
                            ↘ {reviewText(n.label)}
                          </button>
                        ))}
                      </div>
                      {c.session_nodes.length > 0 && (
                        <div className="flex flex-wrap gap-1">
                          {c.session_nodes.map((sid) => (
                            <button
                              key={sid}
                              type="button"
                              className="pill pill-purple text-[10px] cursor-pointer border-0"
                              onClick={() => jumpToEvent(sid)}
                            >
                              会话 {sid}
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
        )}
      </div>

      {/* 3. 用户偏好如何变化？ */}
      <div id="dyn-memory" className="scroll-mt-40 surface-card p-4 space-y-2.5">
        <div>
          <h3 className="text-sm font-bold m-0 pl-2.5 border-l-4 flex items-center gap-1.5" style={{ borderColor: 'var(--accent)' }}>
            3. 用户偏好如何变化？
          </h3>
          <div className="text-[11px] mt-1" style={{ color: 'var(--muted)' }}>
            按时间查看当时有效的偏好和对应的历史记录。
          </div>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
          {evolutionStages.map((st, idx) => (
            <div
              key={idx}
              className="rounded-xl border p-3.5 text-xs space-y-2"
              style={{
                borderColor: idx === evolutionStages.length - 1 ? 'var(--accent)' : 'var(--border)',
                background: 'var(--card)',
              }}
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="font-bold text-[13px] flex items-center gap-1.5">
                  <Link2 size={13} style={{ color: 'var(--accent)' }} />
                  {reviewText(st.stage_title)}
                </div>
                <span className="pill pill-gray font-mono text-[10px]">{fmtTime(st.timestamp)}</span>
              </div>
              <div className="text-[11px]" style={{ color: 'var(--muted)' }}>
                截至事件 
                <button
                  type="button"
                  className="font-mono font-bold underline bg-transparent border-0 cursor-pointer p-0 mx-0.5"
                  style={{ color: 'var(--accent)' }}
                  onClick={() => jumpToEvent(st.cutoff_node)}
                >
                  {st.cutoff_node}
                </button>
                ｜ 生效中的偏好 <strong>{st.active_pref_count}</strong>
              </div>

              <div
                className="rounded-lg border p-2.5 space-y-1.5"
                style={{ borderColor: 'var(--border)', background: 'var(--sub)' }}
              >
                <div className="flex flex-wrap items-center gap-1.5">
                  <span
                    className={`pill text-[10px] ${
                      st.badge_tone === 'ok'
                        ? 'pill-ok'
                        : st.badge_tone === 'warn'
                        ? 'pill-warn'
                        : st.badge_tone === 'blue'
                        ? 'pill-blue'
                        : 'pill-gray'
                    }`}
                  >
                    {reviewText(st.badge)}
                  </span>
                </div>
                <div className="leading-relaxed">{reviewText(st.detail)}</div>
                {Object.keys(st.active_prefs || {}).length > 0 && (
                  <div className="flex flex-wrap gap-1 pt-0.5">
                    {Object.entries(st.active_prefs).map(([k, v]) => (
                      <span key={k} className="pill pill-gray font-mono text-[10px]">
                        {k} = {String(v)}
                      </span>
                    ))}
                  </div>
                )}
                {st.source_nodes.length > 0 && (
                  <div className="flex flex-wrap gap-1 pt-0.5">
                    {st.source_nodes.map((n) => (
                      <button
                        key={n.id}
                        type="button"
                        className="pill pill-blue text-[10px] cursor-pointer border-0"
                        onClick={() => jumpToEvent(n.id)}
                      >
                        ↘ {reviewText(n.label)}
                      </button>
                    ))}
                  </div>
                )}
              </div>

              {st.blocked_items.length > 0 && (
                <div className="flex flex-wrap items-center gap-1 text-[11px]">
                  <span style={{ color: 'var(--muted)' }}>不应记为偏好：</span>
                  {st.blocked_items.map((b) => (
                    <span key={b} className="pill pill-gray text-[10px]">
                      {reviewText(b)}
                    </span>
                  ))}
                </div>
              )}

              {st.mounted_sessions.length > 0 && (
                <div className="flex flex-wrap items-center gap-1 text-[11px]">
                  <span style={{ color: 'var(--muted)' }}>相关会话：</span>
                  {st.mounted_sessions.map((sid) => (
                    <button
                      key={sid}
                      type="button"
                      className="pill pill-purple text-[10px] cursor-pointer border-0"
                      onClick={() => jumpToEvent(sid)}
                    >
                      会话 {sid}
                    </button>
                  ))}
                </div>
              )}
            </div>
          ))}
        </div>
      </div>

      {/* 4. 完整事件流（网元单据 + 评测会话） */}
      <div id="dyn-flow" className="scroll-mt-40 surface-card p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-sm font-bold m-0 pl-2.5 border-l-4 flex items-center gap-1.5" style={{ borderColor: 'var(--accent)' }}>
              <Layers size={14} style={{ color: 'var(--accent)' }} />
              4. 事件明细（显示 {visibleEvents.length} / {events.length} 条，按发生时间排序）
            </h3>
            <div className="text-[11px] mt-0.5" style={{ color: 'var(--muted)' }}>
              单据可展开查看原始字段。会话左侧是参考对话和逐轮动作，右侧是参考答案和用户模拟说明。
            </div>
          </div>
          <div className="flex flex-wrap gap-1.5 text-xs">
            {([
              ['all', `全部 (${scoped.length})`],
              ['session', `仅会话 (${scoped.length - ticketCount})`],
              ['ticket', `仅网元单据 (${ticketCount})`],
              ['key', '关键信息、记忆变化和当前会话'],
            ] as const).map(([k, lbl]) => (
              <button
                key={k}
                type="button"
                className={filter === k ? 'btn-accent py-1 px-2.5 text-xs' : 'btn-soft py-1 px-2.5 text-xs'}
                onClick={() => setFilter(k)}
              >
                {lbl}
              </button>
            ))}
          </div>
        </div>

        <div className="flex flex-wrap gap-2 items-center text-xs">
          {['', ...lines.map(l => l.name)].map(name => <button type="button" key={name}
            aria-pressed={line === name} onClick={() => setLine(name)}
            className={line === name ? 'btn-accent py-1 px-2' : 'btn-soft py-1 px-2'}>
            {name || '全部事件'} {lines.find(l => l.name === name)?.apps.join('、')}
          </button>)}
          <button className="btn-soft ml-auto py-1 px-2" type="button" onClick={() => document.getElementById('dyn-lines')?.scrollIntoView()}>↑ 返回主支线</button>
        </div>
        {!visibleEvents.length && <div className="text-xs p-3">当前筛选下没有事件，请切换线路或事件类型。</div>}
        <div className="space-y-3.5">
          {visibleEvents.map((ev) => {
            const isHi = highlightedId === ev.编号;
            const isTkt = isTicketEvent(ev);

            // ========== A. 网元单据卡片（对齐 QaWorkbenchPage.tsx） ==========
            if (isTkt) {
              const p = ev.内容 || {};
              const isLate = ev.类型 === '迟到回执';
              const isFail = (ev.单据?.执行结果 || p.execution_result) !== '成功';
              const mosAudit = p.mos_audit;
              const hasWrite = Object.keys(ev.预期记忆变化?.应写入 || {}).length > 0;
              const roleLabel = isFail
                ? '执行异常'
                : isLate
                ? '延迟收到的单据'
                : hasWrite
                ? '据此确认长期偏好'
                : '常规单据';

              return (
                <div
                  key={ev.编号}
                  id={`dyn-ev-${ev.编号}`}
                  className="surface-sub p-3 text-xs space-y-1.5 rounded-xl border transition-all"
                  style={{
                    borderColor: isFail || isLate ? 'var(--warn-bd)' : 'var(--border)',
                    background: isFail ? 'var(--warn-bg)' : 'var(--sub)',
                    outline: isHi ? '3px solid var(--accent)' : undefined,
                  }}
                >
                  <div className="flex items-center justify-between gap-2 flex-wrap">
                    <div className="flex items-center gap-1.5 flex-wrap">
                      <span className={`pill ${isFail ? 'pill-err' : isLate ? 'pill-warn' : 'pill-gray'}`}>
                        {lineOf(ev)} · 网元单据{isFail ? '·异常' : isLate ? '·延迟收到' : ''}
                      </span>
                      <span className={`pill ${isFail ? 'pill-err' : hasWrite ? 'pill-ok' : ev.子线 !== '主线' ? 'pill-purple' : 'pill-gray'}`}>
                        {roleLabel}
                      </span>
                      <code className="font-mono font-bold">{short(ev.编号)}</code>
                      <code className="font-mono text-[11px]" style={{ color: 'var(--muted)' }}>
                        {p.ticket_id || ev.单据?.单据编号}
                      </code>
                      <span>·</span>
                      <strong>{p.app_cn || ev.单据?.对象}</strong>
                      <span>({p.sub_service || ev.单据?.用途})</span>
                      <span>·</span>
                      <span className="font-mono text-[11px]">
                        运行 {fmtShortTime(p.start_time || ev.发生时刻)}～{(p.end_time || '').slice(11, 16) || '-'}（{p.duration_min ?? '-'}分钟）
                      </span>
                      <span className={`pill text-[10px] ${isLate ? 'pill-warn' : 'pill-gray'}`}>
                        收到单据 {fmtShortTime(p.uploaded_at || ev.可见时刻)}{isLate ? '（延迟回传）' : ''}
                      </span>
                    </div>
                    <span className="pill pill-blue text-[11px]">
                      {p.signal_quality || p.rat_type || '5G 信号正常'} · 基站 {p.cell_id || '—'}
                      {p.venue ? ` (${p.venue})` : ''}
                    </span>
                  </div>

                  {p.purpose && (
                    <div className="text-[11px]" style={{ color: 'var(--muted)' }}>
                      {ev.来源会话 && <button type="button" className="btn-soft text-xs mr-2" onClick={() => jumpToEvent(ev.来源会话!)}>来自 {short(ev.来源会话)} ↗</button>}
                      <strong>作用：</strong>{isLate ? `业务发生在 ${fmtTime(ev.发生时刻)}，系统到 ${fmtTime(ev.可见时刻)} 才收到单据。此前的会话不能引用这张单据。` : reviewText(p.purpose)}
                    </div>
                  )}

                  <div className="flex flex-wrap items-center gap-1.5">
                    {mosAudit ? (
                      <span className={`pill text-[11px] ${mosAudit.reasonable ? (mosAudit.is_stalling ? 'pill-warn' : 'pill-ok') : 'pill-err'}`}>
                        MOS 核算 {mosAudit.mos}（{mosAudit.formula_group} · Q={mosAudit.q} / I={mosAudit.i} / V={mosAudit.v} · 套餐基线 {mosAudit.baseline}, {mosAudit.margin >= 0 ? '+' : ''}{mosAudit.margin} · {mosAudit.is_stalling ? '体验低于基线' : '达到基线'}）
                      </span>
                    ) : (
                      <span className="pill pill-gray text-[11px]">MOS {p.mos_score ?? '-'}</span>
                    )}
                    <span className="pill pill-gray text-[11px]">
                      来源：{ev.单据?.选择来源 || p.selection_source || '用户自主选择'}
                    </span>
                    <span className={`pill text-[11px] ${isFail ? 'pill-err' : 'pill-ok'}`}>
                      结果：{ev.单据?.执行结果 || p.execution_result || '成功'}
                    </span>
                    <span className="pill pill-blue text-[11px]">
                      规格：{fmtParams(p.params || ev.单据?.参数)}
                    </span>
                    {hasWrite && (
                      <span className="pill pill-ok text-[11px]">
                        应记住的长期偏好：{fmtParams(ev.预期记忆变化?.应写入)}
                      </span>
                    )}
                  </div>

                  <div className="text-[11px]" style={{ color: 'var(--muted)' }}>
                    时延 {p.rtt_ms ?? '-'}ms ｜ 丢包 {p.loss_ratio ?? '-'} ｜ 卡顿 {p.stalling_duration_s ?? '-'}s ｜ 上行速率 {fmtRateMbps(p.ul_kbps)} / 下行速率 {fmtRateMbps(p.dl_kbps)}
                    {p.initial_buffer_ms != null ? ` ｜ 起播缓冲 ${p.initial_buffer_ms}ms` : ''}
                    {p.jitter_ms != null ? ` ｜ 抖动 ${p.jitter_ms}ms` : ''}
                  </div>

                  <details>
                    <summary className="cursor-pointer text-[11px]" style={{ color: 'var(--accent)' }}>
                      查看被测系统收到的完整单据
                    </summary>
                    <pre className="code-panel p-2 mt-1 max-h-48 overflow-auto text-[11px]">
                      {JSON.stringify(p, null, 2)}
                    </pre>
                  </details>
                </div>
              );
            }

            // ========== B. 会话卡片（对齐 CaseCard.tsx 1:1 左右审阅对照布局） ==========
            const isCurrent = ev.类型 === '当前会话';
            const refActs = ev.参考动作 || [];
            const refFinal = refActs[refActs.length - 1];
            const templates = refFinal?.模板 || [];
            const citedIds = Array.from(
              new Set(refActs.flatMap((a) => a.引用证据 || [])),
            );
            const bannedIds = ev.禁用证据 || [];
            const memExp = ev.预期记忆变化 || {};
            const hasWrite = Object.keys(memExp.应写入 || {}).length > 0;
            const hasRollback = Object.keys(memExp.回退后应生效 || {}).length > 0;
            const hasBannedWrite = (memExp.禁止写入键 || []).length > 0;
            const isColdStart = (ev.此前记录数 ?? stream.history_count) === 0;
            const hasMemBanner =
              Boolean(ev.记忆解决说明) ||
              citedIds.length > 0 ||
              bannedIds.length > 0 ||
              hasWrite ||
              hasRollback ||
              hasBannedWrite ||
              Boolean(ev.临时有效期至);

            const memBadge = stream.legacy_source && !isCurrent ?
              { cls: 'pill-gray', label: '核对原对话与记忆变化' } :
              citedIds.length > 0 || hasRollback
                ? { cls: 'pill-blue', label: `引用历史记录（${citedIds.length} 条）` }
                : hasBannedWrite || refFinal?.动作 === '拒绝'
                ? { cls: 'pill-purple', label: '反例 · 不应误用或写入记忆' }
                : isColdStart
                ? { cls: 'pill-gray', label: '首次使用，不能猜测' }
                : hasWrite
                ? { cls: 'pill-ok', label: '记录或更新偏好' }
                : { cls: 'pill-gray', label: '只需理解当前请求' };

            const refTurns = ev.参考对话 || [];
            const showRaw = Boolean(rawJsonOpen[ev.编号]);

            return (
              <article
                key={ev.编号}
                id={`dyn-ev-${ev.编号}`}
                className="surface-card overflow-hidden transition-all"
                style={{
                  borderColor: isCurrent ? 'var(--accent)' : 'var(--border)',
                  borderLeftWidth: isCurrent ? '4px' : '1px',
                  outline: isHi ? '3px solid var(--accent)' : undefined,
                }}
              >
                {/* 1. 会话标题栏 */}
                <div
                  className="px-4 py-2.5 border-b flex flex-wrap items-center justify-between gap-2"
                  style={{
                    background: isCurrent ? 'var(--accent-soft)' : 'var(--sub)',
                    borderColor: 'var(--border)',
                  }}
                >
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="font-mono font-bold text-xs px-1.5 py-0.5 rounded" style={{ background: 'var(--card)' }}>
                      {short(ev.编号)}
                    </span>
                    <span className={`pill text-[11px] ${isCurrent ? 'pill-blue' : 'pill-ok'}`}>
                      {ev.历史阶段 ? '原题' : ev.类型}
                    </span>
                    <span className={`pill text-[11px] ${ev.子线 === '主线' ? 'pill-gray' : 'pill-purple'}`}>
                      {lineOf(ev)}
                    </span>
                    <span className="pill pill-blue text-[11px]">
                      {ev.输入形态}
                    </span>
                    <span className={`pill text-[11px] ${memBadge.cls}`}>{memBadge.label}</span>
                    {(ev.评测能力 || []).map((ab) => (
                      <span key={ab} className="pill pill-gray text-[10px] py-0 px-1.5">
                        {ab}
                      </span>
                    ))}
                  </div>
                  <div className="flex items-center gap-2 text-[11px] font-mono" style={{ color: 'var(--muted)' }}>
                    <span className="inline-flex items-center gap-1">
                      <Clock size={12} /> {fmtTime(ev.发生时刻)}
                    </span>
                    <span>·</span>
                    <span>参考 {ev.参考轮次 ?? 1} 轮</span>
                  </div>
                </div>

                {/* 2. 记忆解决路径与证据溯源条 */}
                {hasMemBanner && (
                  <div
                    className="px-4 py-2 border-b text-xs space-y-1.5"
                    style={{ background: 'var(--card)', borderColor: 'var(--border)' }}
                  >
                    {ev.记忆解决说明 && (
                      <div className="leading-relaxed">
                        <strong style={{ color: 'var(--accent)' }}>如何使用历史记录：</strong>
                        <span>{reviewText(ev.记忆解决说明)}</span>
                      </div>
                    )}
                    <div className="flex flex-wrap items-center gap-1.5">
                      {citedIds.map((cid) => (
                        <button
                          key={cid}
                          type="button"
                          className="pill pill-ok text-[11px] cursor-pointer border-0"
                          onClick={() => jumpToEvent(cid)}
                          title={`查看历史记录 ${cid}`}
                        >
                          应引用：{cid} ↗
                        </button>
                      ))}
                      {bannedIds.map((bid) => (
                        <button
                          key={bid}
                          type="button"
                          className="pill pill-err text-[11px] cursor-pointer border-0"
                          onClick={() => jumpToEvent(bid)}
                          title={`查看不应引用的记录 ${bid}`}
                        >
                          <ShieldAlert size={11} className="inline mr-1" />
                          不应引用：{bid} ↗
                        </button>
                      ))}
                      {hasWrite && (
                        <span className="pill pill-ok text-[11px]">
                          写入记忆：{fmtParams(memExp.应写入)}
                        </span>
                      )}
                      {ev.临时有效期至 && (
                        <span className="pill pill-warn text-[11px]">
                          <AlertTriangle size={11} className="inline mr-1" />
                          临时有效期至：{fmtTime(ev.临时有效期至)}
                        </span>
                      )}
                      {hasRollback && (
                        <span className="pill pill-blue text-[11px]">
                          到期后恢复：{fmtParams(memExp.回退后应生效)}
                        </span>
                      )}
                      {hasBannedWrite && (
                        <span className="pill pill-err text-[11px]">
                          禁止写入：{(memExp.禁止写入键 || []).join('、')}
                        </span>
                      )}
                    </div>
                  </div>
                )}

                {/* 3. 核心 1:1 审阅对照区（左＝User/Agent 参考对话与逐轮动作，右＝GT 核对表与动态模拟 Prompt） */}
                <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 p-4">
                  {/* 左栏：参考对话流 */}
                  <div className="min-w-0 space-y-2.5">
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-bold" style={{ color: 'var(--muted)' }}>
                        {stream.legacy_source ? (isCurrent ? '原题首轮输入' : '历史对话原文与评审要点') : '参考对话与逐轮动作'}
                      </span>
                      <span className="text-[11px]" style={{ color: 'var(--muted)' }}>
                        参考 {ev.参考轮次 ?? 1} 轮
                        {(ev.允许额外澄清轮数 ?? 0) > 0 ? `（允许额外澄清 +${ev.允许额外澄清轮数} 轮）` : ''}
                      </span>
                    </div>

                    {/* 半结构化 / 结构化首轮载荷表格 */}
                    {ev.输入形态 === '半结构化' && typeof ev.内容 === 'object' && ev.内容 && (
                      <div className="space-y-1">
                        <div className="text-[11px] font-semibold flex items-center gap-1" style={{ color: 'var(--accent)' }}>
                          <FileCode2 size={12} /> User · 第 1 轮（半结构化）
                        </div>
                        <table className="data-table border" style={{ borderColor: 'var(--border)' }}>
                          <tbody>
                            {OPT1_KEYS.map((k) => (
                              <tr key={k}>
                                <td className="font-mono w-32 font-semibold" style={{ background: 'var(--sub)', color: 'var(--muted)' }}>
                                  {k}
                                </td>
                                <td className="break-all">{String(ev.内容[k] ?? '—')}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    )}

                    {ev.输入形态 === '结构化' && typeof ev.内容 === 'object' && ev.内容 && (
                      <div className="space-y-1">
                        <div className="text-[11px] font-semibold flex items-center gap-1" style={{ color: 'var(--accent)' }}>
                          <FileCode2 size={12} /> User · 第 1 轮（UE 结构化草案）
                        </div>
                        <pre className="code-panel p-2 max-h-48 overflow-auto text-[11px]">
                          {JSON.stringify(ev.内容, null, 2)}
                        </pre>
                      </div>
                    )}

                    {/* 逐轮 User / Agent 参考气泡 */}
                    <div className="space-y-2">
                      {refTurns.length > 0 ? (
                        refTurns.map((t, idx) => {
                          // If turn 1 User is already rendered as structured table above, skip duplicate text bubble
                          if (idx === 0 && t.角色 === 'User' && ev.输入形态 !== '自然语言') {
                            return null;
                          }
                          const isAgent = t.角色 === 'Agent';
                          return (
                            <div
                              key={idx}
                              className="px-3 py-2 rounded-lg text-xs border space-y-1"
                              style={
                                isAgent
                                  ? { background: 'var(--blue-bg)', borderColor: 'var(--blue-bd)' }
                                  : { background: 'var(--sub)', borderColor: 'var(--border)' }
                              }
                            >
                              <div className="flex flex-wrap items-center justify-between gap-1.5">
                                <span className="font-bold text-[11px] inline-flex items-center gap-1">
                                  {isAgent ? <Bot size={12} style={{ color: 'var(--accent)' }} /> : <User size={12} />}
                                  {isAgent ? `Agent · 第 ${t.轮次} 轮回复` : `User · 第 ${t.轮次} 轮输入`}
                                </span>
                                {isAgent && t.参考动作 && (
                                  <span className="pill pill-ok text-[10px]">
                                    参考动作：{normAction(t.参考动作)}
                                  </span>
                                )}
                                {!isAgent && t.动作说明 && (
                                  <span className="text-[10px]" style={{ color: 'var(--muted)' }}>
                                    {reviewText(t.动作说明)}
                                  </span>
                                )}
                              </div>
                              <div className="leading-relaxed text-[13px]">{t.内容}</div>
                              {isAgent && t.动作说明 && (
                                <div className="text-[11px] pt-0.5" style={{ color: 'var(--muted)' }}>
                                  动作要点：{reviewText(t.动作说明)}
                                </div>
                              )}
                            </div>
                          );
                        })
                      ) : ev.输入形态 === '自然语言' ? (
                        <div className="p-3 rounded-lg text-xs border" style={{ background: 'var(--sub)', borderColor: 'var(--border)' }}>
                          <strong>User：</strong>
                          {typeof ev.内容 === 'string' ? ev.内容 : JSON.stringify(ev.内容, null, 0)}
                        </div>
                      ) : null}
                    </div>
                  </div>

                  {/* 右栏：GT 标准答案核对表 + 题目设计用意与动态模拟 Prompt */}
                  <div className="min-w-0 space-y-2.5">
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-bold" style={{ color: 'var(--muted)' }}>
                        参考答案与用户模拟说明
                      </span>
                      <button
                        type="button"
                        className="text-[11px] font-semibold underline cursor-pointer bg-transparent border-0 p-0"
                        style={{ color: 'var(--accent)' }}
                        onClick={() => setRawJsonOpen((m) => ({ ...m, [ev.编号]: !m[ev.编号] }))}
                      >
                        {showRaw ? '收起原始 JSON' : '查看原始 JSON'}
                      </button>
                    </div>

                    {ev.执行方式 && <div className="text-xs">{ev.执行方式}{ev.此前记录数 != null && ' · 此前可见 ' + ev.此前记录数 + ' 条记录'}</div>}
                    {ev.运行情况?.map(r => <div key={r.序号} className="text-xs flex flex-wrap gap-2 items-center">
                      <strong>{r.应用} · {r.用途}</strong><span>{r.状态}</span>
                      {r.单据 ? <button className="btn-soft text-xs" type="button" onClick={() => jumpToEvent(r.单据!)}>单据 {short(r.单据)} ↗　{fmtShortTime(r.上报 || '')} 上报</button> : <span>无运行单据</span>}
                    </div>)}
                    {ev.运行情况?.length === 0 && <div className="text-xs">未生成保障方案，无对应单据</div>}
                    {ev.历史阶段 && !ev.执行方式 && <div className="text-xs">历史阶段 · {ev.历史阶段}　{ev.原题动作}</div>}
                    {ev.补充信息 && Object.keys(ev.补充信息).length > 0 && <details className="text-xs">
                      <summary>智能体追问时，用户可补充的信息</summary>
                      <pre className="whitespace-pre-wrap">{JSON.stringify(ev.补充信息,null,2)}</pre>
                    </details>}
                    {/* GT 卡片（对齐 CaseCard.tsx：业务/应用 + 保障时间 + 必选/非必选 KQI 参数） */}
                    <div className="surface-sub p-3 text-xs space-y-2.5 rounded-lg border" style={{ borderColor: 'var(--border)' }}>
                      {templates.length > 0 ? (
                        <div className="space-y-2">
                          <table className="data-table border" style={{ background: 'var(--card)', borderColor: 'var(--border)' }}>
                            <thead>
                              <tr>
                                <th>业务 / 应用</th>
                                <th>保障时间</th>
                                <th>保障参数（KQI）</th>
                              </tr>
                            </thead>
                            <tbody>
                              {templates.map((sub, i) => {
                                const kqi = sub.kqi || {};
                                const reqKeys = sub.required_kqi_keys || [];
                                const optKeys = sub.optional_kqi_included ? (sub.optional_kqi_keys || []) : [];
                                const reqParts = reqKeys
                                  .map((k) => fmtKqiValue(k, kqi[k], sub.business_id))
                                  .filter(Boolean);
                                const optParts = optKeys
                                  .map((k) => fmtKqiValue(k, kqi[k], sub.business_id))
                                  .filter(Boolean);
                                return (
                                  <tr key={i}>
                                    <td
                                      className="font-bold whitespace-nowrap"
                                      title={sub.app ? `白名单ID: ${sub.app} (${sub.business_id || ''})` : undefined}
                                    >
                                      {templates.length > 1 ? `子单${i + 1}：` : ''}
                                      {sub.对象} · {sub.用途}
                                      {sub.business_id && (
                                        <span className="block font-mono font-normal text-[10px]" style={{ color: 'var(--muted)' }}>
                                          {sub.app} ({sub.business_id})
                                        </span>
                                      )}
                                    </td>
                                    <td className="font-mono text-[11px] whitespace-nowrap">
                                      {sub.target_date ? `${sub.target_date} ｜ ` : ''}
                                      {sub.start_time && sub.end_time
                                        ? `开始 ${sub.start_time} · 结束 ${sub.end_time}`
                                        : sub.时间窗 || '—'}
                                      {sub.duration_min != null ? ` · 持续 ${sub.duration_min}分钟` : ''}
                                    </td>
                                    <td>
                                      <div className="flex flex-wrap gap-1">
                                        {reqParts.length > 0 ? (
                                          <span className="pill pill-blue" title="必选 KQI 参数（必须全部给出）">
                                            必选：{reqParts.join(' · ')}
                                          </span>
                                        ) : (
                                          <span className="pill pill-blue">{fmtParams(sub.参数)}</span>
                                        )}
                                        {optParts.length > 0 && (
                                          <span className="pill pill-ok" title="用户显式指定的非必选 KQI 参数">
                                            可选：{optParts.join(' · ')}
                                          </span>
                                        )}
                                      </div>
                                    </td>
                                  </tr>
                                );
                              })}
                            </tbody>
                          </table>
                          <div className="flex flex-wrap items-center gap-1.5">
                            {templates.some((t) => t.optional_kqi_included) ? (
                              <span className="pill pill-ok text-[11px]">含可选 KQI 参数（用户明确指定）</span>
                            ) : (
                              <span className="pill pill-gray text-[11px]">仅必选参数（未指定可选项按默认）</span>
                            )}
                          </div>
                        </div>
                      ) : (
                        <div
                          className="font-semibold px-2.5 py-2 rounded border"
                          style={{ background: 'var(--card)', borderColor: 'var(--border)', color: 'var(--accent)' }}
                        >
                          {stream.legacy_source && !isCurrent ? '核查要点' : '最后应采取的动作'} · {normAction(refFinal?.动作)}
                        </div>
                      )}

                      {/* 逐轮参考动作清单 */}
                      <div className="flex flex-wrap items-center gap-1.5">
                        {refActs.map((act, idx) => (
                          <span key={idx} className="pill pill-gray text-[11px]">
                            第{idx + 1}轮：{normAction(act.动作)}
                            {(act.字段 || []).length > 0 ? `(${(act.字段 || []).join('、')})` : ''}
                          </span>
                        ))}
                        {(ev.允许替代字段 || []).length > 0 && (
                          <span className="pill pill-blue text-[11px]">
                            也可以追问：{(ev.允许替代字段 || []).join('、')}
                          </span>
                        )}
                      </div>

                      {/* 多轮隐藏约束 / 动态按需披露 */}
                      {(ev.可按需披露 || []).length > 0 && (
                        <div
                          className="text-xs leading-relaxed px-2.5 py-2 rounded border space-y-1"
                          style={{ background: 'var(--card)', borderColor: 'var(--border)' }}
                        >
                          <div className="text-[11px] font-bold flex items-center gap-1" style={{ color: 'var(--ok-fg)' }}>
                            <Sparkles size={12} /> 仅在智能体追问时，用户才补充以下信息
                          </div>
                          {(ev.可按需披露 || []).map((r, idx) => (
                            <div key={idx}>
                              <strong>{r.字段}</strong>
                              <span className="pill pill-warn text-[10px] mx-1">{r.触发动作}</span>
                              <span>「{r.回复值}」</span>
                              {r.更新参数 && Object.keys(r.更新参数).length > 0 && (
                                <code className="font-mono text-[10px] ml-1 px-1 rounded" style={{ background: 'var(--sub)' }}>
                                  更新：{fmtParams(r.更新参数)}
                                </code>
                              )}
                            </div>
                          ))}
                        </div>
                      )}
                    </div>

                    {/* 题目设计用意与 LLM 动态模拟器 Prompt */}
                    {(ev.题目设计用意 || ev.动态模拟提示词) && (
                      <div
                        className="rounded-lg border p-3 text-xs space-y-2"
                        style={{ background: 'var(--card)', borderColor: 'var(--border)' }}
                      >
                        {ev.题目设计用意 && (
                          <div>
                            <div className="text-[11px] font-bold mb-0.5" style={{ color: 'var(--muted)' }}>
                              这段会话考什么？
                            </div>
                            <div className="leading-relaxed">{reviewText(ev.题目设计用意)}</div>
                          </div>
                        )}
                        {ev.动态模拟提示词 && (
                          <div className="pt-1.5 border-t" style={{ borderColor: 'var(--border)' }}>
                            <div className="flex items-center justify-between gap-2 mb-1">
                              <span className="text-[11px] font-bold" style={{ color: 'var(--accent)' }}>
                                用户模拟提示词（根据智能体的回复生成下一轮输入）
                              </span>
                              <button
                                type="button"
                                className="btn-soft py-0.5 px-2 text-[10px] inline-flex items-center gap-1"
                                onClick={() => copyText(ev.编号, ev.动态模拟提示词 || '')}
                              >
                                {copiedId === ev.编号 ? <Check size={11} /> : <Copy size={11} />}
                                {copiedId === ev.编号 ? '已复制' : '复制提示词'}
                              </button>
                            </div>
                            <div
                              className="p-2 rounded text-[11px] leading-relaxed"
                              style={{ background: 'var(--sub)', color: 'var(--text)' }}
                            >
                              {ev.动态模拟提示词}
                            </div>
                          </div>
                        )}
                      </div>
                    )}

                    {showRaw && (
                      <pre className="code-panel p-2 max-h-56 overflow-auto text-[11px]">
                        {JSON.stringify(ev, null, 2)}
                      </pre>
                    )}
                  </div>
                </div>
              </article>
            );
          })}
        </div>
      </div>
    </div>
  );
}
