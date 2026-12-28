import { useEffect, useState } from 'react';
import { Download, Search } from 'lucide-react';

type Slot={id:number;type:string;value:string;normalized:string;owners:number[];start:number;end:number;group?:string}
type Sample={
  id:string;text:string;pattern:string;domains:string[];structure:string;intent_count:number;intent_labels:string[];
  intents:{id:number;label:string;scene:string;domain:string;slots:number[];inherited_slots?:number[];status?:string;evidence:Record<string,string>}[];
  tokens:{word:string;bio:string;owners:number[];slot_id:number|null;start:number;end:number}[];
  slots:Slot[];relations:{source:number;target:number;labels:string[]}[]
}
type Score={mean:number;minimum:number;business_ops:number}
type Data={samples:Sample[];model:string;tokenizer:string;rules:Record<string,string>;before_cloud:Record<string,string>;planning:{candidates:number;baseline:Score;selected:Score};
  isolation:{reference_count:number;threshold:number;max_similarity:Record<string,number>}}
const pct=(n:number)=>(n*100).toFixed(1)+'%';
const categoryColors:Record<string,string>={'单场景单意图':'pill-blue','单场景多意图':'pill-ok','多场景多意图':'pill-warn','域外拒识':'pill-gray'};
function Category({name}:{name:string}){
  return <span className={'pill '+categoryColors[name]}>{name}</span>;
}
const tone=(ids:number[])=>ids.length>1?'pill-ok':(['pill-gray','pill-blue','pill-warn','pill-err'][ids[0]||0]);
function save(rows:Sample[]){
  const url=URL.createObjectURL(new Blob(rows.map(r=>JSON.stringify(r)+'\n'),{type:'application/x-ndjson'}));
  const a=document.createElement('a');a.href=url;a.download='intent-train-'+rows.length+'.jsonl';a.click();
  setTimeout(()=>URL.revokeObjectURL(url),1000);
}

export function IntentTrainingPage(){
  const [batch,setBatch]=useState(()=>{
    const sample=new URLSearchParams(window.location.search).get('sample')||'';
    return sample.startsWith('train-')?'pilot':sample.startsWith('slot-')?'slots':'network';
  });
  return <><div className="flex gap-2 flex-wrap mb-2">
    {['network','slots','pilot'].map(b=><button type="button" key={b} aria-pressed={b===batch}
      className={b===batch?'btn-accent':'btn-soft'} onClick={()=>setBatch(b)}>
      {b==='network'?'网侧业务训练集':b==='slots'?'归档 · 三场景槽位':'归档 · 原始试验集'}</button>)}
  </div><TrainingBatch key={batch} batch={batch}/></>
}

function TrainingBatch({batch}:{batch:string}){
  const [data,setData]=useState<Data>();
  const [error,setError]=useState(false);
  const [query,setQuery]=useState('');
  const [filter,setFilter]=useState('');
  const [count,setCount]=useState(0);
  const [structure,setStructure]=useState('');
  const [domain,setDomain]=useState('');
  const [pattern,setPattern]=useState('');
  const [id,setId]=useState(()=>new URLSearchParams(window.location.search).get('sample')||'');
  useEffect(()=>{fetch('/api/intent-training?batch='+batch).then(r=>{if(!r.ok)throw Error();return r.json()})
    .then(r=>{if(!r.samples)throw Error();setData(r)}).catch(()=>setError(true))},[batch]);
  if(!data)return <p className="p-5">{error?'训练样本暂不可用，请检查数据文件。':'正在读取训练样本…'}</p>;
  const {samples,planning:p,isolation:check}=data;
  const labels=(r:Sample)=>Array.from(new Set(r.relations.flatMap(x=>x.labels)));
  const relations=Array.from(new Set(samples.flatMap(labels)));
  const structures=['',...Object.keys(categoryColors).filter(k=>samples.some(s=>s.structure===k))];
  const businessCount=samples.filter(r=>r.structure!=='域外拒识').length;
  const groups=Array.from(new Set(samples.flatMap(s=>s.domains)));
  const scope=samples.filter(r=>(!structure||r.structure===structure)&&(!domain||r.domains.includes(domain)));
  const shown=scope.filter(r=>(!pattern||r.pattern===pattern)&&(!count||count===r.intent_count)&&(!filter||labels(r).includes(filter))&&
    [r.text,r.id,r.pattern,...r.intent_labels,...r.domains,...r.intents.map(i=>i.scene),...r.slots.map(s=>s.type)].join(' ').toLowerCase().includes(query.trim().toLowerCase()));
  const row=shown.find(r=>r.id===id)??shown[0];
  return <section className="space-y-3 pb-8 text-sm max-w-[1500px] mx-auto">
    <div className="flex justify-between items-center gap-3 flex-wrap pt-2">
      <div><h1 className="text-xl font-bold">意图理解训练集 <span className="pill pill-ok">独立试验集</span></h1>
        <p className="text-xs mt-1" style={{color:'var(--muted)'}}>场景任务 × 意图表达 · {data.model} 改写 · {data.tokenizer} · 不计入评测批次</p></div>
      <button className="btn-accent flex gap-2 items-center" disabled={!shown.length} onClick={()=>save(shown)}><Download size={15}/>导出 {shown.length} 条 JSONL</button>
    </div>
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
    {batch!=='pilot'?<div className="surface-sub p-3 text-xs leading-5">
      <strong>仅用于训练</strong>　每个意图分别标注业务与应用、时间、体验参数。参数是用户请求的目标，不代表系统承诺。
      与 {check.reference_count} 段评测首轮的最高字面相似度为 {pct(check.max_similarity['评测集'])}，未验证语义隔离。
    </div>:<details className="surface-card p-3">
      <summary className="cursor-pointer font-semibold">前 72 条选样实验 · 最近组合平均距离 {pct(p.baseline.mean)} → {pct(p.selected.mean)}　<span className="pill pill-ok">字面去重通过</span></summary>
      <p className="mt-3">后续 74 条按场景结构和表达方式分层，层内优先选择差异大的组合。前 72 条实验保留首批 36 条，从 {p.candidates} 个候选中再选 36 条。每次计算候选与已有组合的最小杰卡德距离，优先取距离最大的组合，每类表达最多新增 3 条。</p>
      <p className="mt-2">按固定随机顺序取样 / 距离择优　最小距离 {pct(p.baseline.minimum)} / {pct(p.selected.minimum)}　累计场景与操作组合 {p.baseline.business_ops} / {p.selected.business_ops} 种</p>
      <p className="mt-2 text-xs">距离按场景、应用、操作、场景与操作配对、槽位类型、意图数量、关系及表达结构计算。与 {check.reference_count} 段评测首轮的最高字符二元组相似度为 {pct(check.max_similarity['评测集'])}，训练集内部为 {pct(check.max_similarity['训练集内部'])}，拦截阈值 {pct(check.threshold)}。未验证语义隔离。</p>
    </details>}
    <div className="flex gap-1.5 flex-wrap">{['',...relations].map(l=><button key={l} className={filter===l?'btn-accent':'btn-soft'} onClick={()=>setFilter(l)}>{l||'全部关系'} {scope.filter(r=>!l||labels(r).includes(l)).length}</button>)}</div>
    <div className="grid lg:grid-cols-[280px_minmax(0,1fr)] gap-3 items-start">
      <aside className="surface-card overflow-hidden">
        <label className="flex gap-2 items-center p-3"><Search size={15}/><input className="min-w-0 flex-1" placeholder="搜索应用、意图、槽位…" value={query} onChange={e=>setQuery(e.target.value)}/><small>{shown.length} 条</small></label>
        <div className="overflow-y-auto max-h-60 lg:max-h-[65vh]">{shown.map(s=><button key={s.id} onClick={()=>setId(s.id)}
          className="block p-3 w-full text-left cursor-pointer border-t" style={{borderColor:'var(--border)',background:s.id===row.id?'var(--accent-soft)':'transparent'}}>
          <span className="flex items-center gap-2 flex-wrap text-xs"><Category name={s.structure}/>{s.pattern} · {s.intent_count} 意图</span><p className="mt-1 text-xs leading-5">{s.text}</p><small style={{color:'var(--muted)'}}>{s.id}</small></button>)}</div>
      </aside>
      {!row?<button className="btn-soft" onClick={()=>{setStructure('');setDomain('');setPattern('');setFilter('');setCount(0);setQuery('')}}>没有匹配样本，重置筛选</button>:
      <article className="surface-card p-4 space-y-4 min-w-0">
        <div><div className="flex flex-wrap gap-2 items-center text-xs"><Category name={row.structure}/><b>{row.id} · {row.pattern}</b><span>{row.intent_count} 个意图实例 · {row.intent_labels.length} 种意图类别 · {row.slots.length} 个槽位</span></div>
        <div className="mt-3 flex gap-2 flex-wrap">{row.domains.map(d=><span className="pill pill-blue" key={d}>{d}</span>)}</div>
        {data.before_cloud?.[row.id]&&<div className="surface-sub p-3 mt-3 text-xs leading-5"><b>改写前</b>　{data.before_cloud[row.id]}</div>}
        <h2 className="mt-3 text-lg font-semibold leading-8">{row.text}</h2></div>
        {batch==='pilot'&&row.intents.map(i=>i.evidence&&<div key={i.id} className="surface-sub p-3">
          <div className="flex items-center gap-2 flex-wrap"><span className={'pill '+tone([i.id])}>意图 {i.id}</span><b>{i.domain} · 判定要素</b></div>
          <div className="flex flex-wrap gap-2 my-2">{Object.entries(i.evidence).map(([k,v])=><span className="pill pill-gray" key={k}>{k} · {v}</span>)}</div>
          <p className="text-xs leading-5" style={{color:'var(--muted)'}}>{i.scene==='云电脑'?'终端本地资源不足，用户要求借助云端算力完成具体任务。仅打开软件或改善连接不足以判为云端代算。':data.rules[i.domain]}</p>
        </div>)}
        <div className="flex flex-wrap gap-2">{row.relations.map(r=><span className="pill pill-gray" key={r.source+'-'+r.target}>意图 {r.source} → 意图 {r.target}　{r.labels.join(' · ')}</span>)}</div>
        <div className="grid sm:grid-cols-2 gap-2">{row.intents.map(i=><div key={i.id} className="surface-sub p-3">
          <b><span className={'pill '+tone([i.id])}>意图 {i.id}</span>　{i.label} · {i.scene} {i.status}</b><div className="mt-1 text-xs" style={{color:'var(--muted)'}}>{i.domain}</div>
          {(batch!=='pilot'&&i.domain!=='域外'?['业务与应用','时间','体验参数']:['']).map(group=><div key={group}>
          {group&&<div className="border-t mt-3 pt-2 text-xs font-semibold" style={{borderColor:'var(--border)',color:'var(--accent)'}}>{group}</div>}
          {row.slots.filter(s=>(!group||s.group===group)&&(i.slots.includes(s.id)||i.inherited_slots?.includes(s.id))).map(s=><div key={s.id} className="flex mt-2 items-center gap-2 text-xs flex-wrap">
            <span style={{color:'var(--muted)'}}>{s.type}</span><strong>{s.value}</strong>{s.value!==s.normalized&&<span>→ {s.normalized}</span>}
            {s.owners.length>1&&<small className="pill pill-ok">共享</small>}{i.inherited_slots?.includes(s.id)&&<small>沿用意图 1</small>}</div>)}</div>)}</div>)}</div>
        <div><h3 className="font-semibold">分词与 BIO 标注</h3>
          <div className="flex flex-wrap gap-1.5 mt-2">{row.tokens.map(t=><div key={t.start} className={'pill '+tone(t.owners)} style={{display:'grid',textAlign:'center',borderRadius:6,padding:'6px 8px',gap:3}}>
            <b className="text-sm">{t.word}</b><span>{t.bio}</span><small>{t.owners.length?'意图 '+t.owners.join('、'):'—'}</small></div>)}</div>
          <p className="mt-2 text-xs" style={{color:'var(--muted)'}}>B 为开始，I 为延续，O 为非槽位。绿色表示多个意图共享。</p></div>
        <details><summary className="cursor-pointer">查看字符位置与训练标签</summary><pre className="code-panel p-3 mt-2">{JSON.stringify(row,null,2)}</pre></details>
      </article>}
    </div>
  </section>
}
