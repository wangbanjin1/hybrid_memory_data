import { RequestPreview, withForm } from '../components/TrainingForm';
import { Card as ContextCard, useRoutingContext, downloadContexts, type Row as ContextRow } from './RoutingContext';
import { IntentUnderstandingPage } from './IntentUnderstandingPage';
import { TrainingSemantics, TrainingPositions } from '../components/TrainingSemantics';
import { useEffect, useState } from 'react';
import { Download, Search, Workflow, ScanText } from 'lucide-react';

type Slot={id:number;type:string;value:string;normalized:string;owners:number[];start:number;end:number;group?:string;operator:string;role:string}
export type Sample={
  slot_relations:{type:string;source:number;target:number}[];
  factor_paths:string[];
  entities?:{id:number;text:string;type:string;status:string}[];
  entity_relations?:{source:number;target:number;type:string}[];
  understanding?:{state_change:{field:string;operation:string;before:unknown;after:unknown}[]}[];
  input?:{previous?:Record<string,unknown>};
  scope?:string;
  render_source:string;negative_layer?:string;negative_id?:string;
  id:string;text:string;pattern:string;domains:string[];structure:string;intent_count:number;intent_labels:string[];
  intents:{id:number;direction?:{user_direction:string;default_policy:string;effective_policy:string;evidence:{slot_id:number;source:string}[]};entity_form?:string;constraint_mode?:string;label:string;scene:string;domain:string;slots:number[];inherited_slots?:number[];status?:string;effective_slots:number[];alternative_slots:number[];excluded_slots:number[];evidence:Record<string,string>}[];
  tokens:{mask?:boolean;word:string;bio:string;role_bio:string;role_bio_by_intent:Record<string,string>;owners:number[];slot_id:number|null;start:number;end:number}[];
  slots:Slot[];relations:{source:number;target:number;labels:string[]}[]
}
type LightSample={
  id:string;text:string;structure:string;domains:string[];pattern:string;intent_count:number;
  negative_layer?:string;negative_id?:string;relation_labels:string[];search_text:string;
}
export type IndexData={batch_id?:string;quality?:{unique_combinations:number};batches?:{number:number;size:number;added:number;distinct:number;cumulative:number;assurance_added:number}[];version:number;stage:string;samples:LightSample[];model:string;tokenizer:string;
  isolation:{reference_count:number;threshold:number;max_similarity:Record<string,number>}}
export type Data={batch_id?:string;quality?:{unique_combinations:number};batches?:{number:number;size:number;added:number;distinct:number;cumulative:number;assurance_added:number}[];version:number;stage:string;samples:Sample[];model:string;tokenizer:string;
  isolation:{reference_count:number;threshold:number;max_similarity:Record<string,number>}}
const pct=(n:number)=>(n*100).toFixed(1)+'%';
const categoryColors:Record<string,string>={'单场景单意图':'pill-blue','单场景多意图':'pill-ok','多场景多意图':'pill-warn','域外拒识':'pill-gray'};
function Category({name}:{name:string}){
  return <span className={'pill '+categoryColors[name]}>{name}</span>;
}
const tone=(ids:number[])=>ids.length>1?'pill-ok':(['pill-gray','pill-blue','pill-warn','pill-err'][ids[0]||0]);
async function exportSelected(ids:string[],release?:string){
  const resp=await fetch('/api/intent-training/export',{
    method:'POST',
    headers:{'Content-Type':'application/json'},
    body:JSON.stringify({batch:'network',ids}),
  });
  if(!resp.ok)return;
  const lines=(await resp.text()).trim().split(/\r?\n/).filter(Boolean);
  const blob=new Blob([lines.map(line=>JSON.stringify(withForm(JSON.parse(line)))).join('\n')+'\n'],{type:'application/x-ndjson'});
  const url=URL.createObjectURL(blob);
  const a=document.createElement('a');a.href=url;a.download=(release??'intent-train')+'_'+ids.length+'.jsonl';a.click();
  setTimeout(()=>URL.revokeObjectURL(url),1000);
}

const trainingPages = [
  ['routing', '分级意图路由', Workflow],
  ['understanding', '分级意图理解', ScanText],
] as const;
type TrainingPage = typeof trainingPages[number][0];

export function IntentTrainingPage({page, onChange}: {
  page: TrainingPage;
  onChange: (page: TrainingPage) => void;
}){
  const [routingVisited, setRoutingVisited] = useState(page === 'routing');
  useEffect(() => {
    if (page === 'routing') setRoutingVisited(true);
  }, [page]);
  return <div className="space-y-4 max-w-[1500px] mx-auto">
    <h1 className="text-xl font-bold">训练集</h1>
    <nav aria-label="训练集类型" className="flex gap-4 border-b" style={{borderColor:'var(--border)'}}>
      {trainingPages.map(([key, label, Icon]) => {
        const active = page === key;
        return (
        <button key={key} type="button" aria-current={active ? 'page' : undefined}
          onClick={() => onChange(key)}
          className="flex gap-1.5 items-center text-sm font-semibold px-1 pb-2.5 border-b-2 cursor-pointer"
          style={{color:active ? 'var(--accent)' : 'var(--muted)',
            borderColor:active ? 'var(--accent)' : 'transparent'}}>
          <Icon size={16} aria-hidden="true"/>{label}
        </button>);})}
    </nav>
    {(routingVisited || page === 'routing') &&
      <div hidden={page !== 'routing'}><IntentRoutingPage /></div>}
    {page === 'understanding' && <IntentUnderstandingPage />}
  </div>;
}

function IntentRoutingPage(){
  const [data,setData]=useState<IndexData>();
  const [error,setError]=useState(false);
  const [query,setQuery]=useState('');
  const [filter,setFilter]=useState('');
  const [count,setCount]=useState(0);
  const [structure,setStructure]=useState('');
  const [domain,setDomain]=useState('');
  const [pattern,setPattern]=useState('');
  const [id,setId]=useState(()=>new URLSearchParams(window.location.search).get('sample')||'');
  const [visibleCount,setVisibleCount]=useState(80);
  const [detailCache,setDetailCache]=useState<Record<string,Sample>>({});
  const [detailLoading,setDetailLoading]=useState(false);
  const [exporting,setExporting]=useState(false);

  useEffect(()=>{fetch('/api/intent-training/index').then(r=>{if(!r.ok)throw Error();return r.json()})
    .then(r=>{if(!r.samples)throw Error();setData(r)}).catch(()=>setError(true))},[]);

  const context=useRoutingContext();
  const [evidence,setEvidence]=useState('');
  const [choice,setChoice]=useState('');
  const samples=data?.samples??[];
  const [incrementOnly,setIncrementOnly]=useState(false);
  const byRequest=new Map<string,ContextRow[]>();
  const batch=context.data;
  if(batch && batch.source_batch===data?.batch_id){
    for(const item of batch.rows.slice(incrementOnly?batch.initial_count:0)){
      const group=byRequest.get(item.group_id)??[];
      group.push(item);
      byRequest.set(item.group_id,group);
    }
  }
  function variants(s:LightSample,mode=evidence){
    return (byRequest.get(s.id)??[]).filter(r=>r.input.text===s.text &&
      (!mode || mode==='全部对照' || mode===r.variant ||
        (mode==='带历史' && r.input.history_candidates?.length) ||
        (mode==='带检索' && r.input.rag)));
  }
  const scope=samples.filter(r=>(!structure||r.structure===structure)&&(!domain||r.domains.includes(domain)));
  const qLower=query.trim().toLowerCase();
  const filtered=scope.filter(r=>(!pattern||r.pattern===pattern)&&(!count||count===r.intent_count)&&(!filter||r.relation_labels.includes(filter))&&(!qLower||r.search_text.includes(qLower)));
  const shown=evidence?filtered.filter(s=>variants(s).length):filtered;
  const matched=shown.flatMap(s=>variants(s));
  const activeLight=shown.find(r=>r.id===id)??shown[0];
  const activeId=activeLight?.id??'';
  const options=activeLight?variants(activeLight):[];
  const selected=options.find(v=>v.id===choice)??(evidence?options[0]:undefined);
  const row=activeId?detailCache[activeId]:undefined;

  useEffect(()=>{
    setVisibleCount(80);
  },[structure,domain,pattern,count,filter,query,evidence]);

  useEffect(()=>{
    if(!activeId||detailCache[activeId])return;
    let cancelled=false;
    setDetailLoading(true);
    fetch('/api/intent-training/sample/'+encodeURIComponent(activeId))
      .then(r=>{if(!r.ok)throw Error();return r.json()})
      .then((s:Sample)=>{
        if(!cancelled){
          setDetailCache(prev=>({...prev,[activeId]:s}));
        }
      })
      .catch(()=>{})
      .finally(()=>{if(!cancelled)setDetailLoading(false)});
    return ()=>{cancelled=true};
  },[activeId,detailCache]);

  if(!data)return <p className="p-5">{error?'训练样本暂不可用，请检查数据文件。':'正在读取训练样本…'}</p>;
  const {isolation:check}=data;
  const relations=Array.from(new Set(samples.flatMap(r=>r.relation_labels)));
  const structures=['',...Object.keys(categoryColors).filter(k=>samples.some(s=>s.structure===k))];
  const businessCount=samples.filter(r=>r.structure!=='域外拒识').length;
  const groups=Array.from(new Set(samples.flatMap(s=>s.domains)));
  const visibleShown=shown.slice(0,visibleCount);
  return <section className="space-y-3 pb-8 text-sm max-w-[1500px] mx-auto">
    <div className="flex justify-between items-center gap-3 flex-wrap pt-2">
      <div><h2 className="text-base font-semibold">路由训练样本 <span className="pill pill-ok">双层 BIO · {data.stage}</span></h2>
        <p className="text-xs mt-1" style={{color:'var(--muted)'}}>场景任务 × 意图表达 · {data.model} · {data.tokenizer} · 不计入评测批次</p></div>
      <button className="btn-accent flex gap-2 items-center" disabled={!shown.length||exporting} onClick={async()=>{setExporting(true);try{if(evidence&&batch)downloadContexts(matched,batch.batch);else await exportSelected(shown.map(s=>s.id),data.batch_id)}finally{setExporting(false)}}}><Download size={15}/>{exporting?'正在导出…':`导出 ${evidence?matched.length:shown.length} 条${evidence?'对照':''} JSONL`}</button>
    </div>
    {data.batch_id && <div className="flex flex-wrap items-center gap-2">
      <span className="text-xs">训练批次</span><strong className="font-mono">{data.batch_id}</strong>
      <span className="pill pill-blue">{data.samples.length} 条样本</span>
      <span className="pill pill-gray" title="按单个意图的业务、应用、操作和非时间参数去重。任选顺序互换只计一次。">{data.quality?.unique_combinations} 种组合</span>
    </div>}
    <div className="flex flex-wrap items-center gap-3"><h2 className="font-semibold">一级分类</h2>
      <span className="text-xs" style={{color:'var(--muted)'}}>占比按 {businessCount} 条业务样本计算，域外拒识单独统计</span>
    </div>
    <div className={'grid grid-cols-2 gap-2 '+(structures.length===5?'xl:grid-cols-5':'xl:grid-cols-4')}>{structures.map(s=>{
      const total=samples.filter(r=>!s||s===r.structure).length;
      return <button key={s} aria-pressed={structure===s} onClick={()=>{setStructure(s);setPattern('');setDomain('');setFilter('');setCount(0);setQuery('');setId('')}}
      className="surface-card text-left p-3 cursor-pointer" style={structure===s?{background:'var(--accent-soft)',borderColor:'var(--accent)'}:{}}>
      <div className="text-xs font-semibold mb-1">{s?<Category name={s}/>:<span className="pill pill-gray">全部训练样本</span>}</div>
      <b className="text-xl">{total}</b> <small>{!s?'条':s==='域外拒识'?'单独统计':businessCount?pct(total/businessCount):'—'}</small></button>})}</div>
    <div className="flex flex-wrap items-center gap-2">
      <select className="inp-soft" aria-label="一级场景" value={domain} onChange={e=>{setDomain(e.target.value);setPattern('')}}><option value="">全部一级场景</option>
      {groups.map(g=><option key={g} value={g}>{g} · {samples.filter(s=>(!structure||s.structure===structure)&&s.domains.includes(g)).length}</option>)}</select>
      <select className="inp-soft" aria-label="表达方式" value={pattern} onChange={e=>setPattern(e.target.value)}><option value="">全部表达与任务形式</option>
      {Array.from(new Set(scope.map(r=>r.pattern))).map(g=><option key={g} value={g}>{g} · {scope.filter(s=>s.pattern===g).length}</option>)}</select>
      <select className="inp-soft" aria-label="意图数量" value={count} onChange={e=>setCount(Number(e.target.value))}>{[0,1,2,3].map(n=><option key={n} value={n}>{n?n+' 个意图':'全部意图数量'}</option>)}</select>
      <span className="text-xs" style={{color:'var(--muted)'}}>同一一级场景下的不同业务仍计为单场景</span>
    </div>
    {context.error&&<p role="alert">历史关联与 RAG 暂不可用，仍可查看原始请求。</p>}
    {!!byRequest.size && <div className="flex flex-wrap gap-2 items-center">
      <span className="text-xs font-semibold">输入信息</span>
      {batch && batch.initial_count<batch.rows.length && <select aria-label="对照批次" className="inp-soft" value={incrementOnly?'more':'all'}
        onChange={e=>{setIncrementOnly(e.target.value==='more');setEvidence('全部对照');setId('');setChoice('')}}>
        <option value="all">全部对照批次 · {batch.rows.length} 条</option>
        <option value="more">{batch.batch} · 新增 {batch.rows.length-batch.initial_count} 条</option>
      </select>}
      {Object.entries({'':'全部请求','全部对照':'有对照样本','带历史':'历史关联','带检索':'RAG','历史与检索':'历史关联 + RAG'}).map(([key,label])=>
        <button key={key} aria-pressed={key===evidence} className={key===evidence?'btn-accent':'btn-soft'}
          onClick={()=>{setEvidence(key);if(!key)setIncrementOnly(false);setChoice('');setId('')}}>{label} {key?filtered.filter(s=>variants(s,key).length).length:filtered.length}</button>)}
      <small className="text-[var(--muted)]">{evidence?shown.length+' 条请求 · '+matched.length+' 条对照输入':'按原始请求计数，标记表示有对应的对照输入'}</small>
    </div>}
    <div className="surface-sub p-3 text-xs leading-5">
      <strong>仅用于训练</strong>　每个意图分别标注业务与应用、时间、体验参数。参数是用户请求的目标，不代表系统承诺。
      与 {check.reference_count} 段评测首轮的最高字面相似度为 {pct(check.max_similarity['评测集'])}，未验证语义隔离。
    </div>
    <div className="flex gap-1.5 flex-wrap">{['',...relations].map(l=><button key={l} className={filter===l?'btn-accent':'btn-soft'} onClick={()=>setFilter(l)}>{l||'全部关系'} {scope.filter(r=>!l||r.relation_labels.includes(l)).length}</button>)}</div>
    <div className="grid lg:grid-cols-[280px_minmax(0,1fr)] gap-3 items-start">
      <aside className="surface-card overflow-hidden">
        <label className="flex gap-2 items-center p-3"><Search size={15}/><input className="min-w-0 flex-1" placeholder="搜索应用、意图、槽位…" value={query} onChange={e=>setQuery(e.target.value)}/><small>{shown.length} 条</small></label>
        <div className="overflow-y-auto max-h-60 lg:max-h-[65vh]">{visibleShown.map(s=><button key={s.id} onClick={()=>{setId(s.id);setChoice('')}}
          className="block p-3 w-full text-left cursor-pointer border-t" style={{borderColor:'var(--border)',background:s.id===activeId?'var(--accent-soft)':'transparent'}}>
          <span className="flex items-center gap-2 flex-wrap text-xs"><Category name={s.structure}/>{s.negative_layer??s.pattern} · {s.intent_count} 意图
            {!!variants(s,'带历史').length&&<span className="pill pill-ok">历史关联</span>}
            {!!variants(s,'带检索').length&&<span className="pill pill-blue">RAG</span>}
          </span><RequestPreview id={s.id} text={s.text}/><small style={{color:'var(--muted)'}}>{s.id}</small></button>)}
          {visibleShown.length < shown.length && <button type="button" className="w-full py-2.5 text-xs font-semibold border-t cursor-pointer" style={{borderColor:'var(--border)',color:'var(--accent)'}} onClick={()=>setVisibleCount(c=>c+100)}>加载更多（剩余 {shown.length - visibleShown.length} 条）</button>}
        </div>
      </aside>
      {!activeLight?<button className="btn-soft" onClick={()=>{setStructure('');setDomain('');setPattern('');setFilter('');setCount(0);setQuery('');setEvidence('');setIncrementOnly(false);setChoice('')}}>没有匹配样本，重置筛选</button>:!row?<article className="surface-card p-6 text-xs" style={{color:'var(--muted)'}}>{detailLoading?'正在加载样本详情…':'正在读取样本…'}</article>:
      <article className="surface-card p-4 space-y-4 min-w-0">
        <div><div className="flex flex-wrap gap-2 items-center text-xs"><Category name={row.structure}/><b>{row.id} · {row.pattern}</b><span>{row.intent_count} 个意图实例 · {row.intent_labels.length} 种意图类别 · {row.slots.length} 个槽位</span></div>
        <div className="mt-3 flex gap-2 flex-wrap">{row.domains.map(d=><span className="pill pill-blue" key={d}>{d}</span>)}</div>
        <small>渲染来源 · {row.render_source}</small>
        </div>
        {!!options.length && <div className="space-y-2">
          <div className="flex flex-wrap items-center gap-2">
            {!evidence&&<button className={!selected?'btn-accent':'btn-soft'} onClick={()=>setChoice('')}>原始样本</button>}
            {options.map(v=><button key={v.id} className={selected===v?'btn-accent':'btn-soft'}
              onClick={()=>setChoice(v.id)}>{v.variant==='请求'?'仅当前请求':v.variant.replace('历史','历史关联').replace('与',' + ').replace('检索','RAG')}
                {v.input.history_candidates && options.length>4 && ' · '+v.input.history_candidates[0].scope+' · '+v.target.routing.reason}</button>)}
          </div>
          {selected&&<ContextCard key={selected.id} row={selected}/>}
        </div>}
        {!selected && row.input?.previous && <div className="surface-sub p-3 text-xs leading-6">
          <b>修改前</b>　{Object.entries(row.input.previous).map(([k,v])=>k+' '+String(v)+(k==='持续时间'?' 分钟':k==='时延'?' 毫秒':'')).join(' · ')}
          {row.understanding?.flatMap(g=>g.state_change).map(c=><div key={c.field}><b>本轮变更</b>　{c.field}　{String(c.before)} → {c.after==null?'解除限制':String(c.after)}　{c.operation}</div>)}
        </div>}
        <TrainingSemantics key={row.id} row={row}/>
        {!!row.entity_relations?.length && <details className="surface-sub p-3 text-xs">
          <summary className="cursor-pointer font-semibold">实体关系 · {row.entity_relations.length} 条</summary>
          <div className="grid sm:grid-cols-2 gap-2 mt-3">{row.entity_relations.map((e,k)=>
            <div key={k} className="flex gap-2 items-center flex-wrap">
              <b>{row.entities?.[e.source-1].text}</b><span className="pill pill-blue">{e.type} →</span><b>{row.entities?.[e.target-1].text}</b>
            </div>)}</div>
        </details>}
        {row.intent_count===0&&<p><span className="pill pill-warn">{row.negative_layer??"域外拒识"}</span>　{row.negative_id} · 无需执行业务操作。</p>}
        <div className="flex flex-wrap gap-2">{row.relations.map(r=><span className="pill pill-gray" key={r.source+'-'+r.target}>意图 {r.source} → 意图 {r.target}　{r.labels.join(' · ')}</span>)}</div>
        <div className="grid sm:grid-cols-2 gap-2">{row.intents.map(i=><div key={i.id} className="surface-sub p-3">
          <b><span className={'pill '+tone([i.id])}>意图 {i.id}</span>　{i.label} · {i.scene} {i.status}</b><div className="mt-1 text-xs" style={{color:'var(--muted)'}}>{i.domain}{i.entity_form && <> · {i.entity_form} · {i.constraint_mode}</>}</div>
          <div className="mt-2 text-xs leading-6">
            {i.direction && <div className="mb-2">
              <p><b>用户方向</b>　{i.direction.user_direction}　{[...new Set(i.direction.evidence.map(e=>e.source))].join('、')}</p>
              <p><b>业务默认</b>　{i.direction.default_policy}　<b>建议策略</b>　{i.direction.effective_policy}</p>
              <p style={{color:'var(--muted)'}}>上下行均纳入保障考虑</p>
            </div>}
            {([['有效要求',i.effective_slots],['候选及备选',i.alternative_slots],['排除',i.excluded_slots]] as [string,number[]][]).map(([label,ids])=>ids.length>0&&<p key={label}><b>{label}</b>　{ids.map(id=>{const s=row.slots[id-1];return s.type+' '+s.operator+' '+s.normalized}).join('、')}</p>)}
          </div>
          {(i.domain!=='域外'?['业务与应用','时间','体验参数']:['']).map(group=><div key={group}>
          {group&&<div className="border-t mt-3 pt-2 text-xs font-semibold" style={{borderColor:'var(--border)',color:'var(--accent)'}}>{group}</div>}
          {row.slots.filter(s=>(!group||s.group===group)&&(i.slots.includes(s.id)||i.inherited_slots?.includes(s.id))).map(s=><div key={s.id} className="flex mt-2 items-center gap-2 text-xs flex-wrap">
            <span style={{color:'var(--muted)'}}>{s.type}</span><strong>{s.value}</strong><span className="pill pill-gray">{s.operator} {s.normalized} · {s.role}</span>
            {s.owners.length>1&&<small className="pill pill-ok">共享</small>}{i.inherited_slots?.includes(s.id)&&<small>沿用意图 1</small>}</div>)}</div>)}</div>)}</div>
        <div><h3 className="font-semibold">分词与 BIO 标注</h3>
          <div className="flex flex-wrap gap-1.5 mt-2">{row.tokens.map(t=><div key={t.start}
            title={t.slot_id===null?'非槽位':row.slots[t.slot_id-1].type+' · '+(t.bio.startsWith('B-')?'开始':'延续')}
            className={'pill '+tone(t.owners)} style={{display:'grid',textAlign:'center',borderRadius:6,padding:'6px 8px',gap:3}}>
            <b className="text-sm">{t.word}</b><span>{t.mask===false?'不计分':t.bio}</span><span>{new Set(Object.values(t.role_bio_by_intent ?? {})).size > 1
              ? t.owners.map(i => <span className="block" key={i}>意图 {i} · {t.role_bio_by_intent[i]}</span>)
              : t.role_bio}</span><small>{t.owners.length?'意图 '+t.owners.join('、'):'—'}</small></div>)}</div>
          <p className="mt-2 text-xs" style={{color:'var(--muted)'}}>网络保障细分 KEY 名称、OPERATOR 约束、VALUE 取值、UNIT 单位。其他场景只标 VALUE。B 为开始，I 为延续，O 为非槽位。未确认的词不参与训练损失。绿色表示多个意图共享。悬停查看中文释义。</p></div>
        <TrainingPositions row={row}/>
      </article>}
    </div>
  </section>
}
