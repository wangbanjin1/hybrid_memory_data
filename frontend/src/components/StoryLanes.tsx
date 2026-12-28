import { reviewText } from './reviewText';
import { GitBranch, ArrowDown, MessageSquare, ReceiptText } from 'lucide-react';
import type { DynamicStreamEvent as Event } from './DynamicStoryWorkbench';
import './storyLanes.css';

export function lineOf(event: Event) {
  return event.子线?.trim() || '未标注';
}

// 只在视图中缩写，筛选、引用、跳转始终用原始编号。
export function eventLabels(events: Event[]) {
  let dialogue = 0, ticket = 0;
  const names = new Map(events.map(e => [e.编号, isSession(e) ? 'D' + ++dialogue : 'E' + ++ticket]));
  const short = (id: string) => names.get(id) ?? id;
  // 一次替换，避免原 E1 变成 D1 后又被当作另一条记录的原编号。
  short.inText = (text: string) => text.replace(/\b[EB]\d+\b|\bN\w+_[nB]\d+\b|请求\d+/g, short);
  return short;
}
const isSession = (event: Event) => ['当前会话', '历史会话'].includes(event.类型);
const time = (iso: string) => iso?.slice(5, 16).replace('T', ' ');
const unique = (items: string[]) => [...new Set(items.filter(Boolean))];

function subjects(e: Event) {
  return unique([
    e.单据?.对象 || e.内容?.app_cn || e.应用 || '',
    ...(e.参考动作 || []).flatMap(a => (a.模板 || []).map(t => t.对象)),
  ]);
}

export function describeStory(events: Event[]) {
  const names = unique(events.map(lineOf)).sort((a, b) => Number(a === '域外') - Number(b === '域外') || Number(b === '主线') - Number(a === '主线') || a.localeCompare(b, 'zh-CN', {numeric:true}));
  const lines = names.map(name => {
    const items = events.filter(e => lineOf(e) === name);
    return { name, items, apps: unique(items.flatMap(subjects)), sessions: items.filter(isSession).length };
  });
  const history = events.filter(e => e.类型 !== '当前会话').length;
  const branches = names.filter(n => n.startsWith('支线')).length;
  const label = !history ? '空白历史' : names.includes('未标注') || !names.includes('主线')
    ? '子线待核对' : !branches ? '仅主线' : `主线 + ${branches} 条支线`;
  return { lines, label, history };
}

export function StoryLanes({events, paths = [], jump, filterLine, checks, selectedSession, onSession, previewTicket, onTicket}: {
  previewTicket?: string;
  onTicket: (id:string) => void;
  checks?: Array<{事件:string; 连续联合:boolean; 独立只读:boolean; 候选任务?: string[]}>;
  selectedSession?: string;
  onSession: (id:string) => void;
  events: Event[];
  paths?: string[];
  jump: (id: string) => void;
  filterLine: (name: string) => void;
}) {
  const { lines, history, label } = describeStory(events);
  const short = eventLabels(events);
  const roles = paths.filter(p => p.includes(' / 支线作用 / ')).map(p => p.split(' / ').pop());
  const points = events.filter(isSession);
  const current = points.find(e => e.类型 === '当前会话');
  const focus = events.find(e => e.编号 === previewTicket && !isSession(e))
    || points.find(e => e.编号 === selectedSession) || current || events[0];
  const point = focus && isSession(focus) ? focus : undefined;
  const selectEvent = (e:Event) => isSession(e) ? onSession(e.编号) : onTicket(e.编号);
  const abilities = unique((point?.评测能力 || []).map(a => short.inText(reviewText(a))));
  const purpose = short.inText(reviewText(point?.题目设计用意 || point?.记忆解决说明));
  const check = checks?.find(c => c.事件 === point?.编号);
  const refs = unique((point?.参考动作 || []).flatMap(a => a.引用证据 || []));
  const banned = unique(point?.禁用证据 || []);
  const role = (e: Event) => {
    if (e === focus) return '查看中';
    if (refs.includes(e.编号) && banned.includes(e.编号)) return '冲突';
    if (banned.includes(e.编号)) return '禁用';
    if (refs.includes(e.编号)) return '引用';
    return '';
  };
  const evidence = (ids: string[]) => ids.length ? ids.map(id => {
    const e = events.find(item => item.编号 === id);
    return e ? <button key={id} onClick={() => selectEvent(e)} type="button">{lineOf(e)} · {short(id)}</button>
      : <span key={id}>找不到 {id}</span>;
  }) : '无';
  if (!focus) return null;
  return <section className="story-lanes" id="dyn-lines" aria-label="主支线时间轴">
    <div className="sl-top">
      <strong className="flex items-center gap-1.5"><GitBranch size={16}/>主线、支线与会话评测 · 共 {points.length} 段会话</strong>
      {events.length > 1 && <label>当前查看事件
        <select value={focus.编号} onChange={e => selectEvent(events[e.target.selectedIndex])}>
          {events.map(p => <option key={p.编号} value={p.编号}>{!isSession(p)?'单据':p.执行方式==='阶段快照'?'阶段对照':'会话'} · {short(p.编号)} · {lineOf(p)}</option>)}
        </select>
      </label>}
    </div>
    <div className="sl-evidence">
      <b>故事线</b>{[label, ...roles].filter(Boolean).join(' · ')}
      <span className="inline-flex items-center gap-1"><MessageSquare size={12}/> D 会话　<ReceiptText size={12}/> E 单据</span>
      <b>时间范围</b>{events[0].发生时刻.slice(0,10)} 至 {events[events.length-1].发生时刻.slice(0,10)}
    </div>
    <div className="sl-hint">{!history ? '没有历史记录。' :
      '从左到右按发生顺序排列，间距不代表时长。点击事件可预览，点击行名可筛选下方明细。'}</div>
    <div className="sl-scroll">
      <div className="sl-grid" style={{gridTemplateColumns: `136px repeat(${events.length}, minmax(52px, 1fr))`}}>
        <span className="sl-axis sl-fixed">发生顺序 →</span>
        {events.map(e => <span key={e.编号} className="sl-axis">{time(e.发生时刻)?.slice(0,5)}</span>)}
        {lines.map(({name, items, apps, sessions}) =>
          <div className="sl-line" key={name} data-main={name === '主线'}>
            <button type="button" className="sl-fixed sl-name" onClick={() => filterLine(name)} title="筛选事件明细">
              <b>{name} <ArrowDown size={12}/></b>
              <span>{apps.join('、') || '未指定应用'}</span>
              <small>{items.length - sessions} 单据 · {sessions} 会话</small>
            </button>
            {events.map((e,i) => {
              const onLine = lineOf(e) === name;
              const active = i >= events.indexOf(items[0]) && i <= events.indexOf(items[items.length-1]);
              return <div key={e.编号} className="sl-slot" data-active={active}>
                {onLine && <button type="button" data-role={role(e)} aria-pressed={focus === e}
                  aria-label={[name,short(e.编号),(isSession(e)?'会话':reviewText(e.类型)),role(e)].join(' ')} title={time(e.发生时刻)+' · '+(isSession(e)?'会话':reviewText(e.类型))}
                  onClick={() => selectEvent(e)}>
                  <b>{isSession(e) ? <MessageSquare size={11}/> : <ReceiptText size={11}/>}{short(e.编号)}</b>
                  <small>{role(e) || (e.类型 === '迟到回执' ? '延迟收到' : isSession(e) ? '会话' : '单据')}</small>
                </button>}
              </div>;
            })}
          </div>)}
      </div>
    </div>
    {point && <div className="sl-preview">
      <div className="sl-top"><strong>{lineOf(point)} · {short(point.编号)} 考查内容</strong>
        <span>{check ? '参考回放 · 连续会话' + (check.连续联合 ? '通过' : '失败') + ' / 单段会话（只读）' + (check.独立只读 ? '通过' : '失败') : '尚未回放本段会话'}</span>
      </div>
      {abilities.map(a => <span key={a} className="pill pill-blue mr-1">{a}</span>)}
      {check?.候选任务 && <div className="sl-hint">任务清单 · {check.候选任务.join('、') || '尚未关联任务，请核对参考动作和记忆要求'}</div>}
      {purpose && !abilities.includes(purpose) && <div>{purpose}</div>}
      {!!point.子线规划路径?.length && <details>
        <summary className="cursor-pointer">查看这条故事线和会话选用了哪些因子</summary>
        {point.子线规划路径.map(path => <div key={path}>{path}</div>)}
      </details>}
      {Object.entries(point.跨线依据 || {}).map(([id,why]) => <div key={id}>跨线引用 {short(id)} · {short.inText(why)}</div>)}
    </div>}
    {point?.执行方式 && <div className="sl-evidence"><b>{point.执行方式==='阶段快照'?'阶段对照':'会话'}</b>
      {point.此前记录数 != null && <span>此前可见 {point.此前记录数} 条</span>}
      {point.运行情况?.map(r => <span key={r.序号}>{r.应用} · {r.状态} {r.单据 && <button type="button" onClick={()=>onTicket(r.单据!)}>单据 {short(r.单据)}</button>}</span>)}
      {point.运行情况?.length === 0 && <span>未交付方案，无对应单据</span>}
    </div>}
    {point && <div className="sl-evidence">
      <b>{short(point.编号)} 应引用</b>{evidence(refs)}
      <b>不应引用</b>{evidence(banned)}
    </div>}
    <div className="sl-preview" aria-live="polite">
      <div className="sl-top">
        <strong>{lineOf(focus)} · {short(focus.编号)} · {subjects(focus).join('、')} {isSession(focus)?'会话':reviewText(focus.类型)} · {time(focus.发生时刻)}</strong>
        <button type="button" onClick={() => {
          if (isSession(focus)) onSession(focus.编号);
          jump(focus.编号);
        }}>{isSession(focus) ? '查看对话与真值 ↓' : '查看单据详情 ↓'}</button>
      </div>
      <div>{isSession(focus) ? (typeof focus.内容 === 'string' ? focus.内容 : focus.参考对话?.[0]?.内容 || focus.输入形态)
        : [focus.单据?.用途, focus.单据?.执行结果, focus.内容?.end_time && '结束 '+time(focus.内容.end_time), '系统收到 '+time(focus.可见时刻)].filter(Boolean).join(' · ')}</div>
      {!point && <div className="sl-evidence">
        {focus.来源会话 ? <span>来源会话 {evidence([focus.来源会话])}</span> : <span>未关联来源会话</span>}
        {focus.单据?.选择来源 && <span>配置选择 · {focus.单据.选择来源}</span>}
        {!!focus.记忆处理?.length && <span>记忆处理 · {focus.记忆处理.join('、')}</span>}
      </div>}
      {isSession(focus) && <div className="sl-hint">{focus.输入形态} · 参考动作 {(focus.参考动作 || []).map(a => a.动作 === '闭环' || a.动作 === '交付' ? '生成意图模板' : a.动作).join(' → ') || '未填写'}</div>}
    </div>
  </section>;
}
