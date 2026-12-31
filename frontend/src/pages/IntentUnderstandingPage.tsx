/// <reference types="vite/client" />
import { TrainingForm, RequestPreview, trainingForm, withForm } from '../components/TrainingForm';
import {useState, useEffect} from 'react';
import {Download, Search} from 'lucide-react';

const files=import.meta.glob<string>('../../../data/intent_understanding/batch_*/samples.jsonl',
  {query:'?url',import:'default',eager:true});
const path=Object.keys(files).sort().at(-1);
const batch=path?.split('/').at(-2);

type Constraint={operator:string;value:string|number;unit:string};
type Value=string|number|Constraint[]|null;
type Example={
  id:string;group_id:string;context_id:string;
  input:{text:string;as_of:string;linked_task:string|null;rag?:{scene:string;text:string;similarity:number};
    history_candidates?:{application:string;business:string;task_id:string;scope:string}[]};
  target:{action:string;decision:string;state:{业务:string};excluded_slots:number[];
    changes:{field:string;operation:string;before:Value;after:Value}[];
    slots:{id:number;type:string;value:string;operator:string;normalized:string}[];
    missing_any_of:string[][]}
};

function display(field:string,v:Value){
  if(v==null)return '—';
  if(Array.isArray(v))return v.map(c=>c.operator+' '+c.value+' '+c.unit).join(' 且 ');
  if(field==='持续时长')return v+' 分钟';
  if(field==='开始时间'||field==='结束时间')return String(v).slice(0,16).replace('T',' ');
  return String(v);
}

function Detail({row}:{row:Example}){
  const {input:i,target:t}=row;
  return <article className="surface-card p-4 space-y-4 min-w-0">
    <div className="flex flex-wrap gap-2 items-center">
      <span className="pill pill-blue">{t.state.业务}</span>
      <span className="pill pill-gray">{t.action}</span>
      <span className={'pill '+(t.missing_any_of.length?'pill-warn':'pill-ok')}>{t.decision}</span>
      <small className="text-[var(--muted)]">{row.group_id} · {row.context_id}</small>
    </div>
    {trainingForm(row.group_id,i.text)?<TrainingForm id={row.group_id} text={i.text}/>:<h3 className="font-semibold text-lg">{i.text}</h3>}
    <div className="surface-sub p-3 text-xs leading-6">
      <div>请求时间　{i.as_of.replace('T',' ')}</div>
      {i.history_candidates?.map(h=><div key={h.task_id}>
        <b>{h.task_id===i.linked_task?'关联任务':'未采用的候选'}</b>　{h.scope} · {h.task_id} · {h.application} · {h.business}
      </div>)}
      {i.rag&&<div>RAG 参考　{i.rag.scene} · {i.rag.text}　相似度 {i.rag.similarity.toFixed(3)}</div>}
    </div>
    <div>
      <h4 className="font-semibold mb-2">槽位与槽值匹配</h4>
      <div className="flex flex-wrap gap-2">{t.slots.map(s=>
        <div key={s.id} className="border rounded-lg border-[var(--border)] px-3 py-2">
          <div className="text-xs text-[var(--muted)]">{s.type} · {s.value}</div>
          <span className={t.excluded_slots.includes(s.id)?'text-amber-600':'text-[var(--accent)]'}>
            {t.excluded_slots.includes(s.id)?'排除 ':s.operator+' '}{s.normalized}</span>
        </div>)}</div>
    </div>
    <div><h4 className="font-semibold mb-2">对话状态跟踪</h4>
      <div className="overflow-auto">
        <table className="w-full whitespace-nowrap text-left text-sm">
          <thead className="text-xs text-[var(--muted)]"><tr>{['槽位','历史状态','本轮操作','最新状态'].map(k=><th key={k} className="p-2">{k}</th>)}</tr></thead>
          <tbody>{t.changes.map(c=><tr key={c.field} className="border-t border-[var(--border)]"
            style={{background:['延长','缩短','替换','重算','解除限制'].includes(c.operation)?'var(--accent-soft)':undefined}}>
            <th className="p-2 font-medium">{c.field}</th><td className="p-2">{display(c.field,c.before)}</td>
            <td className="p-2"><span className={'pill '+(c.operation==='继承'?'pill-gray':'pill-blue')}>{c.operation}</span></td>
            <td className="p-2 font-semibold">{c.operation==='解除限制'?'已解除':display(c.field,c.after)}</td>
          </tr>)}</tbody>
        </table>
      </div>
      {t.missing_any_of.map(keys=><div key={keys.join()} className="surface-sub p-3 mt-2">
        <b>需澄清</b>　请补充{keys.join('或')}，提供一项即可。</div>)}
    </div>
    <details><summary className="cursor-pointer text-[var(--accent)]">查看完整输入与标准答案</summary>
      <pre className="text-xs whitespace-pre-wrap break-all max-h-96 overflow-auto py-3">{JSON.stringify(row,null,2)}</pre>
    </details>
  </article>;
}

export function IntentUnderstandingPage(){
  const [rows,setRows]=useState<Example[]>([]);
  const [error,setError]=useState(false);
  const [query,setQuery]=useState('');
  const [business,setBusiness]=useState('');
  const [semi,setSemi]=useState(false);
  const [action,setAction]=useState('');
  const [filter,setFilter]=useState('');
  const [id,setId]=useState('');
  useEffect(()=>{
    if(!path){setError(true);return}
    const controller=new AbortController();
    fetch(files[path],{signal:controller.signal}).then(r=>{if(!r.ok)throw Error();return r.text()})
      .then(text=>setRows(text.trim().split(/\r?\n/).map(line=>withForm(JSON.parse(line) as Example))))
      .catch(()=>{if(!controller.signal.aborted)setError(true)});
    return ()=>controller.abort();
  },[]);
  if(error)return <p role="alert">网络保障训练批次读取失败。</p>;
  if(!rows.length)return <p>正在读取意图理解样本…</p>;
  const filters:Record<string,(r:Example)=>boolean>={
    '全部':()=>true,'新建':r=>r.target.action==='新建','修改历史任务':r=>!!r.input.linked_task,
    '需澄清':r=>!!r.target.missing_any_of.length,'带 RAG':r=>!!r.input.rag};
  const visible=rows.filter(r=>(!semi||trainingForm(r.group_id,r.input.text))&&(!business||r.target.state.业务===business)&&(!action||r.target.action===action)
    &&[r.id,r.group_id,r.context_id,r.input.text,r.target.state.业务].join(' ').toLowerCase().includes(query.trim().toLowerCase()));
  const shown=visible.filter(filters[filter||'全部']);
  const current=shown.find(r=>r.id===id)??shown[0];
  function download(){
    const a=document.createElement('a');
    a.href=URL.createObjectURL(new Blob([shown.map(r=>JSON.stringify(r)).join('\n')+'\n'],{type:'application/x-ndjson'}));
    a.download=batch+'-understanding.jsonl';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);
  }
  return <section aria-label="分级意图理解" className="space-y-4 pb-8 text-sm">
    <div className="flex flex-wrap gap-3 items-center justify-between">
      <div><h2 className="font-semibold text-base">网络保障 · 意图理解训练样本</h2>
        <small className="text-[var(--muted)]">{batch}　{rows.length} 条不同请求 · {new Set(rows.map(r=>r.target.state.业务)).size} 类业务</small></div>
      <button className="btn-accent flex items-center gap-2" disabled={!shown.length} onClick={download}><Download size={15}/>导出 {shown.length} 条 JSONL</button>
    </div>
    <div className="flex flex-wrap gap-2 items-center">
      <button aria-pressed={semi} className={semi?'btn-accent':'btn-soft'} onClick={()=>setSemi(!semi)}>半结构化 {rows.filter(r=>trainingForm(r.group_id,r.input.text)).length}</button>
      <select className="inp-soft" aria-label="保障业务" value={business} onChange={e=>setBusiness(e.target.value)}>
        <option value="">全部业务</option>{[...new Set(rows.map(r=>r.target.state.业务))].map(k=><option key={k}>{k}</option>)}
      </select>
      <select className="inp-soft" aria-label="本轮操作" value={action} onChange={e=>setAction(e.target.value)}>
        <option value="">全部操作</option>{[...new Set(rows.map(r=>r.target.action))].map(k=><option key={k}>{k}</option>)}
      </select>
      {Object.entries(filters).map(([key,test])=><button key={key} className={(filter||'全部')===key?'btn-accent':'btn-soft'}
        onClick={()=>setFilter(key)}>{key} {visible.filter(test).length}</button>)}
    </div>
    <div className="grid lg:grid-cols-[300px_minmax(0,1fr)] gap-3 items-start">
      <aside className="surface-card overflow-hidden">
        <label className="flex items-center gap-2 p-3"><Search size={15}/><input className="min-w-0 flex-1" placeholder="搜索请求或样本编号" value={query} onChange={e=>setQuery(e.target.value)}/><small>{shown.length} 条</small></label>
        <div className="overflow-auto max-h-56 lg:max-h-[68vh]">{shown.map(r=>
          <button key={r.id} onClick={()=>setId(r.id)} aria-pressed={current===r}
            className="block w-full cursor-pointer p-3 border-t border-[var(--border)] text-left"
            style={{background:r===current?'var(--accent-soft)':undefined}}>
            <span className="flex gap-1 flex-wrap text-xs items-center"><span className="pill pill-blue">{r.target.state.业务}</span>{r.target.action}
              {r.input.linked_task&&<span className="pill pill-ok">历史关联</span>}
              {r.input.rag&&<span className="pill pill-gray">RAG</span>}
              {!!r.target.missing_any_of.length&&<span className="pill pill-warn">需澄清</span>}</span>
            <RequestPreview id={r.group_id} text={r.input.text}/>
          </button>)}</div>
      </aside>
      {current?<Detail row={current} key={current.id}/>:<button className="btn-soft" onClick={()=>{setQuery('');setSemi(false);setAction('');setBusiness('');setFilter('')}}>没有匹配的请求，重置筛选</button>}
    </div>
  </section>;
}
