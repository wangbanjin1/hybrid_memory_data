import { useState } from 'react';
import type { DynamicStreamEvent as Event } from './DynamicStoryWorkbench';
import './memoryReview.css';

type Entry = { 来源: string; 值: any; 有效期至?: string };
type Snapshot = Record<string, Entry>;
interface Review {
  可见记录: string[];
  会话前: Snapshot;
  会话后: Snapshot | null;
  应召回: string[] | null;
  不应引用: string[] | null;
  新增: string[];
  更新: string[];
  删除: string[];
  禁止写入: string[];
  期间到期: string[];
  应恢复: Record<string, unknown>;
}
export type MemoryReviews = Record<string, Record<string, Review>>;

const apps: Record<string,string> = {
  dingtalk_meeting:'钉钉会议', tencentmeeting:'腾讯会议', douyin_live:'抖音直播',
  bilibili:'哔哩哔哩', bilibili_vod:'哔哩哔哩', youku_vod:'优酷', huya_live:'虎牙直播',
};
function label(key: string) {
  if (key === 'ADD_PROCEDURAL_STRATEGY') return '处理经验';
  if (key === 'IGNORE_NOISE') return '干扰信息';
  return key.split(/[|:]/).map(k => apps[k] || k.replace(/^专项_|^场所_/, '')).join(' · ');
}
function describe(k: string, entry: Entry) {
  const v = entry.值;
  if (v?.op === 'UPSERT_EXPRESSION') return '指向' + label(v.target);
  if (v?.op === 'BIND_CELL_VENUE') return '绑定到'+v.venue;
  if (v?.op === 'MERGE_CELL_PREF_TO_VENUE') return '从基站记录合并到地点';
  if (v?.op === 'IMPLICIT_MIGRATION_SUPERSEDE') return '替代原偏好 '+label(v.old_key);
  if (v?.op === 'ADD_PROCEDURAL_STRATEGY') return v.strategy_id;
  if (v?.op === 'RESOLVE_DUAL_SOURCE_CONFLICT') return '已标注冲突处理，未给出最终参数';
  if (v?.kpi) return Object.entries(v.kpi).map(([name, n]) =>
    name === 'resolution' ? n+'P' : name === 'rtt_ms' ? '时延 ≤ '+n+' 毫秒' : name+' '+n).join('，');
  if (v?.op === 'SET_ACTIVE_PREF') return '已设为有效偏好，未标明参数';
  return typeof v === 'object' ? JSON.stringify(v) : String(v)+(k.endsWith('画质')?'P':k.endsWith('时延')?' 毫秒':'');
}
function save(name:string, value:unknown) {
  const link=document.createElement('a');
  link.href=URL.createObjectURL(new Blob([JSON.stringify(value,null,2)],{type:'application/json'}));
  link.download=name+'.json';
  link.click();
  setTimeout(()=>URL.revokeObjectURL(link.href),1000);
}

// 只投影用户可见内容，排除参考动作、单据用途标记、评分及记忆答案。
function completed(e:Event) {
  const ticketFields = ['record_id','gpsi','app_id','business_id','sub_service','cell_id',
    'start_time','end_time','duration_min','uploaded_at','signal_quality','rtt_ms','loss_ratio',
    'stalling_duration_s','ul_kbps','dl_kbps','initial_buffer_ms','jitter_ms'];
  if (e.内容?.record_id == null) ticketFields.push('ticket_id','app_cn','venue','params',
    'mos_score','selection_source','execution_result','rat_type');
  const body = e.单据 ? Object.fromEntries(ticketFields.filter(k=>k in e.内容).map(k=>[k,e.内容[k]]))
    : (e.参考对话 || []).map(t=>({role:t.角色==='User'?'user':'assistant',content:t.内容}));
  return {编号:e.编号,可见时刻:e.可见时刻,类型:e.单据?'网元单据':'会话',内容:body};
}

export function MemoryReview({point,events,stages,short,jump}:{
  point:Event; events:Event[]; stages:Record<string,Review>; short:(id:string)=>string; jump:(id:string)=>void;
}) {
  const [stage,setStage]=useState(stages.StageA_End ? 'StageA_End' : Object.keys(stages)[0]);
  const r=stages[stage];
  if (!r) return null;
  const index=new Map(events.map(e=>[e.编号,e]));
  const source=(id:string)=><button type="button" className="mr-source" title={id} onClick={()=>jump(id)}>{short(id)} ↗</button>;
  const item=(key:string, e:Entry)=><div key={key} className="mr-entry">
    {source(e.来源)} <span>{label(key)} · <strong>{describe(key,e)}</strong>
    {e.有效期至 && ' · 临时有效至 '+e.有效期至.slice(0,16).replace('T',' ')}</span></div>;
  const changes=[...r.新增,...r.更新];
  const priority=(key:string,e:Entry)=>changes.includes(key)?2:r.应召回?.includes(e.来源)?1:0;
  const snapshot=(s:Snapshot)=>{
    const keys=Object.keys(s).reverse().sort((a,b)=>priority(b,s[b])-priority(a,s[a]));
    if (!keys.length) return r.可见记录.length ? '暂无可还原的写入标注' : '尚无已标注记忆';
    return <>{keys.slice(0,2).map(k=>item(k,s[k]))}
      {keys.length>2 && <details><summary>其余 {keys.length-2} 项</summary>{keys.slice(2).map(k=>item(k,s[k]))}</details>}</>;
  };
  const evidence=(id:string)=>{
    const e=index.get(id);
    const text=e?.单据 ? [e.单据.对象,e.单据.用途,e.单据.执行结果].filter(Boolean).join(' · ') :
      typeof e?.内容==='string'?e.内容:e?.参考对话?.[0]?.内容;
    return <div className="mr-entry" key={id}>{source(id)}<span>{text||id}</span></div>;
  };
  const file=point.编号+'_'+stage;
  const history=()=>r.可见记录.map(id=>completed(index.get(id)!));
  return <section className="memory-review" aria-label="记忆真值">
    <div className="mr-top"><strong>记忆真值 · {short(point.编号)}</strong>
      {Object.keys(stages).length>1 && <select aria-label="对照阶段" value={stage} onChange={e=>setStage(e.target.value)}>
        {Object.keys(stages).map(k=><option key={k} value={k}>{k==='Stage1_Freeze'?'早期历史':k==='StageA_End'?'完整历史':k}</option>)}
      </select>}
      <span>此前可见 {r.可见记录.length} 条记录</span>
      <button type="button" onClick={()=>save(file+'_召回输入',{可见历史:history(),时间:point.发生时刻,首轮输入:point.内容})}>导出召回输入</button>
      <button type="button" onClick={()=>save(file+'_萃取输入',{可见历史:history(),本次完整对话:completed(point)})}>导出萃取输入</button>
      <button type="button" onClick={()=>save(file+'_记忆真值',r)}>导出真值</button>
    </div>
    <div className="mr-step"><b>会话前记忆 · {Object.keys(r.会话前).length}</b><div>
      {!!r.期间到期.length && <div className="mr-help">此前已到期 · {r.期间到期.map(label).join('、')}</div>}
      {Object.keys(r.应恢复).map(k=><div key={k} className="mr-note">到期应恢复为 {label(k)} · {describe(k,{来源:'',值:r.应恢复[k]})}</div>)}
      {snapshot(r.会话前)}</div></div>
    <div className="mr-step"><b>本次应召回</b><div>
      {r.应召回===null?'早期阶段未单独标注召回答案':r.应召回.length?<>
        {r.应召回.slice(0,2).map(evidence)}
        {r.应召回.length>2 && <details><summary>其余 {r.应召回.length-2} 条证据</summary>{r.应召回.slice(2).map(evidence)}</details>}
      </>:'未指定必引证据'}
      {!!r.不应引用?.length && <div className="mr-exclude">不应引用 {r.不应引用.map(id=><span key={id}>{source(id)} </span>)}</div>}
    </div></div>
    <div className="mr-step"><b>本次记忆变更</b><div>
      {!r.会话后?'早期阶段仅作独立对照':<>
        {!changes.length && !r.删除.length && '未标注新增、更新或删除'}
        {r.删除.map(k=><div key={k}>移除 · {label(k)}</div>)}
        {changes.map(k=><div className="mr-note" key={k}>{r.新增.includes(k)?'新增':'更新'} · {label(k)} · {r.会话前[k] && describe(k,r.会话前[k])+' → '}{describe(k,r.会话后![k])}</div>)}
        {!!r.禁止写入.length && <div className="mr-exclude">禁止写入 · {r.禁止写入.map(label).join('、')}</div>}
      </>}
    </div></div>
    <div className="mr-step"><b>会话后记忆{r.会话后 && ' · '+Object.keys(r.会话后).length}</b><div>
      {r.会话后?snapshot(r.会话后):'没有独立的会话后标注'}
    </div></div>
    <div className="mr-help">按可见历史和明确写入标注还原，未标注的记忆不作推断。召回输入只含历史和首轮请求，萃取输入另含本次标准回复。</div>
  </section>;
}
