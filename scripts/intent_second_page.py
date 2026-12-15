"""Local interactive exploration. Original utterances stay outside the repository."""
from intent_second_results import *
def page(cases,tables):
    compact=[dict(id=x['k'],s=x['s'],t=x['text'],p=x['parents'],f={display(n):e for n,e in x['kept'].items()},l=x['op'],q=x['quote'],m=x['match'],a=x['status'],ok=x['ok']) for x in cases]
    data=json.dumps([compact,list(QUOTA),list(dict.fromkeys(r['group'] for r in factors.values())),[display(n) for n in factors]],ensure_ascii=False).replace('<',r'\u003c')
    html="""<!DOCTYPE html><html lang="zh"><meta charset="utf-8"><title>意图表达｜第二轮结果</title>
<style>
*{box-sizing:border-box}body{margin:0 auto;max-width:1460px;background:#f6f6f4;color:#202221;font:15px/1.6 "Microsoft YaHei",sans-serif;padding:24px}h1,h2,p{margin:6px 0}main{display:grid;grid-template-columns: minmax(355px,43%) 1fr;gap:18px;margin-top:18px}section{background:white;border:1px solid #ddd;padding:18px;min-width:0}button,select,input{padding:8px;font:inherit;background:white;border:1px solid #ccc;color:inherit;cursor:pointer;margin:2px}button.on,b{color:#ae2727}button.on{border-color:#ae2727}button:hover,tr:hover{background:#fff6f4}#rank,#samples{max-height:66vh;overflow:auto;margin-top:10px}table{width:100%;border-collapse:collapse}td,th{padding:8px 6px;border-bottom:1px solid #eee;text-align:left}td+td,th+th{text-align:right;white-space:nowrap}tr{cursor:pointer}th{background:#eee;position:sticky;top:0}tr.sel{background:#fde7e3}article{padding:14px 6px;border-bottom:1px solid #ddd;overflow-wrap:anywhere}small{color:#626262}#only{font-weight:bold}#search{max-width:100%}h2{font-size:19px}header{border-top:4px solid #222;padding-top:10px}@media(max-width:850px){body{padding:10px}main{display:block}#rank{max-height:34vh}}
</style>
<header><h1>意图表达 · 第二轮蒸馏</h1>
<p>点击左侧名称查看命中原文与证据。每次候选请求只计一次，可命中多项。占比以所选来源全部候选请求为分母。</p>
<small>“待审”为字典中的候选项。零命中包括缺业务、上下文或对照证据的情况。开集建议单独展示，未经专家确认。</small>
<p><select id="source"></select><span id="total"></span></p></header>
<main><section><div id="tabs"></div><div id="rank"></div></section>
<section><h2 id="only"></h2><div id="children"></div><input type="search" id="search" placeholder="搜索原文、编号或表达方式"><button id="clear">清除筛选</button><small id="count"></small><div id="samples"></div></section></main>
<script>
const [rows,sources,parents,leaves]=DATASET;
const el=id=>document.getElementById(id),add=(root,tag,t)=>{let a=document.createElement(tag);a.textContent=t;root.append(a);return a};
let mode=1,selected='',pool=[],offset=0,filtered=[];
const tabs=['父类','细粒度因子','父类组合','细粒度因子组合','开集建议'];
for(let s of ['中国移动、CSDS、BQ','全部来源',...sources])add(el('source'),'option',s);
tabs.forEach((t,i)=>add(el('tabs'),'button',t).onclick=()=>{mode=i;selected='';draw()});
function tags(r){
 if(mode===4)return [r.a+(r.m?' · '+r.m:'')];
 let vs=mode%2?Object.keys(r.f):[...r.p];if(mode<2)return vs;
 vs.sort();return vs.flatMap((s,i)=>vs.slice(i+1).map(y=>s+' × '+y))
}
function draw(){
 let i=el('source').selectedIndex;pool=rows.filter(r=>i===0?sources.slice(0,3).includes(r.s):i===1||r.s===sources[i-2]);
 el('total').textContent=' 共 '+pool.length+' 条，闭集有标签 '+pool.filter(r=>r.p.length).length+' 条';
 [...el('tabs').children].forEach((b,j)=>b.className=j===mode?'on':'');
 let counts=new Map((mode===0?parents:mode===1?leaves:[]).map(n=>[n,0]));
 for(let r of pool)for(let tag of tags(r))counts.set(tag,(counts.get(tag)||0)+1);
 el('rank').replaceChildren();let table=add(el('rank'),'table',''),h=add(table,'tr','');
 for(let title of [tabs[mode],'命中','占比'])add(h,'th',title);
 for(let [tag,n] of [...counts].sort((a,b)=>b[1]-a[1])){
 let tr=add(table,'tr','');for(let t of [tag,n,(100*n/pool.length).toFixed(2)+'%'])add(tr,'td',t);
 tr.className=tag===selected?'sel':'';
 tr.onclick=()=>{selected=selected===tag?'':tag;draw()}
 }findRows()
}
function findRows(){
 let q=el('search').value.toLowerCase();filtered=pool.filter(r=>(!selected||tags(r).includes(selected))&&[r.t,r.id,r.l,r.m,...Object.keys(r.f)].join(' ').toLowerCase().includes(q));
 el('children').replaceChildren();
 if(mode===0&&selected){
  const names=leaves.filter(x=>x.startsWith(selected+' → '));
  let subtotals=names.map(name=>[name,filtered.filter(r=>Object.hasOwn(r.f,name)).length]).sort((a,b)=>b[1]-a[1]);
  for(let [name,n] of subtotals){
   let b=add(el('children'),'button',name.slice(selected.length+3)+' · '+n);
   b.onclick=()=>{mode=1;selected=name;draw()}
  }
 }
 el('only').textContent=selected||'所有候选请求';el('count').textContent=' '+filtered.length+' 条';el('samples').replaceChildren();el('samples').scrollTop=0;offset=0;more()
}
function more(){
 let list=el('samples');for(let r of filtered.slice(offset,offset+30)){
 let a=add(list,'article','');add(a,'small',r.id);add(a,'p',r.t);
 if(!r.p.length)add(a,'small','闭集没有保留标签');
 for(let [name,quote] of Object.entries(r.f)){let d=add(a,'div','');add(d,'b',name);add(d,'small',' 「'+quote+'」')}
 add(a,'p','开集 · '+r.l);add(a,'small',(r.ok?'「'+r.q+'」':'证据未定位')+' · '+r.a+' '+r.m)
 } offset+=30;if(offset<filtered.length){let btn=add(list,'button','再看 30 条');btn.onclick=()=>{btn.remove();more()}}
}
el('source').onchange=()=>{selected='';draw()};el('clear').onclick=()=>{selected='';el('search').value='';draw()};el('search').oninput=findRows;draw();
</script></html>"""
    (dest/'意图表达结果浏览.html').write_text(html.replace('DATASET',data),encoding='utf8')
if __name__=='__main__':
    d,r=readjobs();c=classify(d);page(c,summarize(c))
