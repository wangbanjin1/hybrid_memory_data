import { withForm } from '../components/TrainingForm';
import { useEffect, useState } from 'react';

export type Row = {
  id: string; group_id: string; variant: string;
  input: {
    text: string;
    history_candidates?: { task_id:string; application:string; scope:string; business:string; status:string }[];
    rag?: { sample_id:string; text:string; scene:string; similarity:number; margin:number };
  };
  target: {
    routing:{decision:string; scene:string|null; reason:string; task:string|null};
    tokens:{word:string; bio:string}[];
  };
};

function conflict(row:Row) {
  const route=row.target.routing;
  const scene=route.scene ?? (route.decision==='域外拒识'?'域外':null);
  return !!row.input.rag && !!scene && row.input.rag.scene!==scene;
}

export function Card({row}:{row:Row}) {
  const {history_candidates:history,rag}=row.input;
  const route=row.target.routing;
  return <article className="surface-card p-4 space-y-3 min-w-0">
    <div className="flex items-center justify-between gap-2 flex-wrap">
      <strong>{row.variant==='请求'?'仅当前请求':'当前请求 + '+row.variant.replace('检索','RAG')}</strong>
      <small className="font-mono">{row.id}</small>
    </div>
    <div><div className="text-xs mb-1 text-[var(--muted)]">历史任务</div>
      {history?.map(t=><p key={t.task_id}>{[t.task_id,t.scope,t.application,t.business,t.status].join(' · ')}</p>)??'未提供'}
    </div>
    <div><div className="text-xs mb-1 text-[var(--muted)]">语义库检索</div>
      {rag?<><p>{rag.scene} · {rag.text}</p>
        <small className="text-[var(--muted)]">{rag.sample_id}　相似度 {rag.similarity.toFixed(4)}　跨场景分差 {rag.margin.toFixed(4)}</small>
        {conflict(row)&&<p className="font-semibold text-amber-600">检索场景与标准答案不一致</p>}</>:'未提供'}
    </div>
    <div className="border-t border-[var(--border)] pt-3">
      <span className="text-xs text-[var(--muted)]">标准答案　</span>
      <strong className={route.decision==='澄清'?'text-amber-600':'text-[var(--accent)]'}>
        {[route.decision,route.scene,route.task].filter(Boolean).join(' · ')}</strong>
      <p className="mt-1">{route.reason}</p>
    </div>
    <details><summary className="cursor-pointer text-[var(--accent)]">查看完整输入与训练标签</summary>
      <pre className="mt-2 text-xs whitespace-pre-wrap break-all max-h-80 overflow-auto">{JSON.stringify(row,null,2)}</pre>
    </details>
  </article>;
}

export function downloadContexts(matched:Row[],batch:string){
    const a=document.createElement('a');
    a.href=URL.createObjectURL(new Blob([matched.map(r=>JSON.stringify(r)).join('\n')+'\n'],{type:'application/x-ndjson'}));
    a.download=batch+'-context.jsonl';
    a.click();
    setTimeout(()=>URL.revokeObjectURL(a.href),1000);
  }

export function useRoutingContext(){
  const [data,setData]=useState<{batch:string;source_batch:string;initial_count:number;rows:Row[]}>();
  const [error,setError]=useState(false);
  useEffect(()=>{
    const controller=new AbortController();
    fetch('/api/intent-training/context',{signal:controller.signal})
      .then(r=>{if(!r.ok)throw Error();return r.json()})
      .then(async result=>{
        if(result.error?.code==='NOT_FOUND'){
          const response=await fetch('/assets/routing-context.json',{signal:controller.signal,cache:'no-store'});
          if(!response.ok)throw Error();
          result=await response.json();
        }
        if(!Array.isArray(result.rows))throw Error();
        setData({...result,rows:result.rows.map(withForm)});
      }).catch(()=>{if(!controller.signal.aborted)setError(true)});
    return ()=>controller.abort();
  },[]);
  return {data,error};
}
