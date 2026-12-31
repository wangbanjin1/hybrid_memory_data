import { TrainingForm, trainingForm } from './TrainingForm';
import {useState} from 'react'
import type {Sample} from '../pages/IntentTrainingPage'

const branches=['话语铺垫','诉求主干','信息呈现','句式修饰','节奏噪声']
const muted={color:'var(--muted)'}
function factors(row:Sample){
  const extra:Record<string,string[]>={}
  function add(group:string,text:string){(extra[group]??=[]).push(text)}
  if(row.intent_labels.includes('新建'))add('诉求主干','核心操作 · 新建')
  if(row.intent_labels.includes('咨询'))add('诉求主干','仅咨询不办理')
  if(row.slots.some(s=>s.type==='应用'))add('信息呈现','提及应用')
  if(row.slots.some(s=>s.group==='时间'))add('信息呈现','提及时间')
  if(row.slots.some(s=>s.group==='体验参数'))add('信息呈现','提及体验要求')
  if(/麻烦|请您|请帮|请给|劳驾/.test(row.text))add('句式修饰','使用礼貌用语')
  if(/不要[^，。；]+，就要/.test(row.text))add('节奏噪声','否定旧值改选新值')
  if(row.text.includes('不对，'))add('节奏噪声','同句即时改口')
  return extra
}

function FactorView({row}:{row:Sample}){
  const extra=factors(row)
  const groups=new Set(branches)
  for(const p of row.factor_paths){
    const [dim,group]=p.split(' / ')
    groups.add(dim==='意图表达'?group:dim)
  }
  return <details className="surface-sub p-3">
    <summary className="cursor-pointer font-semibold">因子组合 · 五类意图表达及场景因子</summary>
    <p className="my-2 text-xs" style={muted}>规划表达方式为「{row.pattern}」。蓝色为样本保存的因子，灰色按原文和标签推断，仅供核对。未记录的分支无法还原原始规划。</p>
    {[...groups].map(g=>{
      const prefix=(branches.includes(g)?'意图表达 / ':'')+g+' / '
      const paths=row.factor_paths.filter(p=>p.startsWith(prefix))
      return <div key={g} className="flex flex-wrap items-start gap-2 py-2 border-t text-xs" style={{borderColor:'var(--border)'}}>
        <b className="w-20 py-1">{g}</b><div className="flex flex-1 min-w-0 flex-wrap gap-1.5">
          {paths.map(p=><span key={p} className="pill pill-blue" style={{whiteSpace:'normal'}} title={p}>{p.slice(prefix.length)}</span>)}
          {extra[g]?.map(t=><span key={t} className="pill pill-gray">推断 · {t}</span>)}
          {!paths.length&&!extra[g]?.length&&<span style={muted}>未记录</span>}
        </div>
      </div>
    })}
  </details>
}

export function TrainingSemantics({row}:{row:Sample}){
  const [ids,setIds]=useState<number[]>([])
  const chars=Array.from(row.text)
  const selected=row.slots.filter(s=>ids.includes(s.id)).sort((a,b)=>a.start-b.start)
  let cursor=0
  const sentence=selected.map(s=>{
    const before=chars.slice(cursor,s.start).join('')
    cursor=s.end
    return <span key={s.id}>{before}<mark style={{background:ids[0]===s.id?'var(--blue-bg)':'var(--ok-bg)',color:ids[0]===s.id?'var(--blue-fg)':'var(--ok-fg)',borderRadius:4}}>{s.value}</mark></span>
  })
  const pick=(next:number[])=>setIds(next.join()===ids.join()?[]:next)
  return <>
    {trainingForm(row.id,row.text)
      ? <TrainingForm id={row.id} text={row.text} highlight={ids.length?<>{sentence}{chars.slice(cursor).join('')}</>:undefined}/>
      : <h2 className="text-lg font-semibold leading-8">{sentence}{chars.slice(cursor).join('')}</h2>}
    <FactorView row={row}/>
    {row.slot_relations.length>0&&<section className="space-y-2">
      <div className="flex items-center gap-2 flex-wrap"><b>槽位关系与约束</b><small style={muted}>点击连线，在原句中定位两端</small>
        {ids.length>0&&<button className="btn-soft" onClick={()=>setIds([])}>清除高亮</button>}</div>
      {row.intents.map(intent=>{
        const links=row.slot_relations.filter(l=>intent.slots.includes(l.source)&&intent.slots.includes(l.target))
        if(!links.length)return null
        const app=row.slots.find(s=>s.type==='应用'&&s.owners.includes(intent.id))
        return <div key={intent.id} className="surface-sub p-3 space-y-2">
          <div className="text-xs font-semibold">意图 {intent.id} · {app?.value||intent.scene}</div>
          {links.map((l,i)=>{
            const edge=[l.source,l.target]
            const parallel=['并列满足','任一满足'].includes(l.type)
            const active=ids.join()===edge.join()
            function node(id:number){
              const s=row.slots[id-1]
              return <span className="min-w-0 break-words"><small style={muted}>{s.type} · {s.role}</small>
                <strong className="block">{s.operator==='='?'':s.operator+' '}{s.value}</strong></span>
            }
            return <button key={i} type="button" aria-pressed={active} onClick={()=>pick(edge)}
              className="w-full cursor-pointer grid items-center gap-1 text-center text-xs rounded-lg p-2 border"
              style={{gridTemplateColumns:'minmax(0,1fr) minmax(74px,1fr) minmax(0,1fr)',background:active?'var(--accent-soft)':'var(--card)',borderColor:active?'var(--accent)':'var(--border)'}}>
              {node(l.source)}<span style={{color:'var(--accent)'}}>{l.type}<span className="block" aria-hidden="true">{parallel?'───＋───'.replace('＋',l.type==='任一满足'?'或':'且'):'────→'}</span></span>{node(l.target)}
            </button>
          })}
        </div>
      })}
      {row.slots.some(s=>s.owners.length>1)&&<p className="text-xs" style={muted}>共享槽位　{row.slots.filter(s=>s.owners.length>1).map(s=>s.value+'（意图 '+s.owners.join('、')+'）').join(' · ')}</p>}
    </section>}
  </>
}

export function TrainingPositions({row}:{row:Sample}){
  return <details className="surface-sub p-3">
    <summary className="cursor-pointer">查看分词位置、BIO 标签与意图归属</summary>
    <p className="text-xs my-2" style={muted}>字符从 0 开始计数，包含起点，不含终点。标点也占位置。{row.slots[0]&&<>例如「{row.slots[0].value}」位于 [{row.slots[0].start}, {row.slots[0].end})。</>}</p>
    <div className="overflow-auto max-h-80"><table className="w-full text-xs text-left">
      <thead className="sticky top-0" style={{background:'var(--card)'}}><tr>{['原文','字符区间','槽位 BIO','角色 BIO（按意图）','槽位','意图'].map(c=><th className="p-2" key={c}>{c}</th>)}</tr></thead>
      <tbody>{row.tokens.map(t=><tr key={t.start} className="border-t" style={{borderColor:'var(--border)'}}>
        <td className="p-2">{t.word}</td><td className="p-2 whitespace-nowrap">[{t.start}, {t.end})</td><td className="p-2 font-mono">{t.mask===false?'不计分':t.bio}</td>
        <td className="p-2 font-mono">{t.owners.map(i=>i+' · '+(t.role_bio_by_intent?.[i]??t.role_bio)).join(' / ')||'O'}</td>
        <td className="p-2">{t.slot_id===null?'—':row.slots[t.slot_id-1].type}</td><td className="p-2">{t.owners.join('、')||'—'}</td>
      </tr>)}</tbody>
    </table></div>
    <details className="mt-3"><summary className="cursor-pointer">查看原始训练数据（JSON）</summary><pre className="code-panel p-3 mt-2">{JSON.stringify(row,null,2)}</pre></details>
  </details>
}