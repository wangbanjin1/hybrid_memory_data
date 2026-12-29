export type Alignment = {
  id?: string;
  mapped_paths?: string[];
  fallback?: {path:string;basis:string} | null;
  observed_paths: string[];
  evidence: {path:string;quote:string;turn:number;owners?:number[];slot_ids?:number[]}[];
  review: string[];
};

export function FactorEvidence({items}:{items:Alignment[]}) {
  if (!items.length) return null;
  const hits = new Set(items.flatMap(item => item.observed_paths));
  const review = items.filter(item => item.review.length).length;
  return <details className="surface-sub p-3 text-xs mt-2">
    <summary className="cursor-pointer font-semibold">
      因子匹配依据 · 新增取值 {hits.size} 个 · 沿用原有因子 {items.filter(i=>i.fallback).length} 条{review ? ' · 待复核 '+review+' 条' : ''}
    </summary>
    <p className="mt-2" style={{color:'var(--muted)'}}>按原文和槽位自动匹配。未识别的取值仍可复核，结果不参与评分。</p>
    {items.map((item,n) => <div key={item.id || n} className="mt-3 space-y-1">
      {item.id && <b>{item.id}</b>}
      {!item.evidence.length && !item.fallback && <p>未识别到新增取值</p>}
      {item.fallback && <p>原有因子 · {item.fallback.path}　{item.fallback.basis}</p>}
      {item.review.map(note=><p className="pill pill-warn" key={note}>{note}</p>)}
      {item.evidence.map((h,i)=><div key={i} className="leading-5 break-words">
        <span title={h.path} className="pill pill-blue">{h.path.split(' / ').slice(-2).join(' · ')}</span>
        {' '}{h.owners ? '意图 '+h.owners.join('、') : '第 '+h.turn+' 轮'}　{h.quote}
      </div>)}
    </div>)}
  </details>
}