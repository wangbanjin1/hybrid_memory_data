<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>因子取值论证 · 核心网联接 Agent</title>
<style>
*{box-sizing:border-box} :root{--red:#b01b27;--ink:#19212b;--muted:#596678;--edge:#d9dfe6;--tint:#f4f6f8;--blue:#295e88}
body{margin:0;color:var(--ink);background:#f6f7f9;font:14px/1.65 "Segoe UI","Microsoft YaHei",sans-serif;font-variant-numeric:tabular-nums}
button,input,select{font:inherit;color:inherit}button,summary,select{cursor:pointer}button{border:0;background:none;padding:0;text-align:left}button:hover,summary:hover{color:var(--red)}
:focus-visible{outline:2px solid var(--blue);outline-offset:-2px}h1,h2,h3,p{margin:0}h1,h2{font-size:22px}h3{font-size:15px}
header{border-top:4px solid var(--red);background:white;border-bottom:1px solid var(--edge)}.wrap{width:min(1550px,96%);margin:auto}
.bar,.flex,.line,.path,.item,.filters,.steps{display:flex;align-items:center;gap:10px}.bar,.flex{justify-content:space-between}.bar{min-height:72px}.muted,small,.path,footer{font-size:13px;color:var(--muted)}
main{height:calc(100dvh - 77px);display:grid;grid-template-columns:minmax(350px,34%) minmax(0,1fr);padding:16px 0 20px;gap:16px}
.embedded header{display:none}.embedded main{height:100dvh}
nav,article{border:1px solid var(--edge);border-radius:9px;min-width:0;background:white;overflow:auto;scrollbar-width:thin;scrollbar-color:#c5cbd2 transparent}
.controls,.path{position:sticky;top:0;background:white;border-bottom:1px solid var(--edge);z-index:2}.controls{padding:14px 16px 10px}.controls button,.steps button{font-size:13px;color:var(--blue)}.controls button:hover,.steps button:hover{color:var(--red)}
input,select{min-width:0;border-radius:5px;border:1px solid #cbd3dd;padding:6px 8px;background:white;font-size:13px}input{width:100%;margin:10px 0 8px}select{flex:1;width:0}.filters{gap:6px;margin-bottom:8px}.count{font-size:12px;color:var(--muted)}
#tree{padding:10px 10px 24px}ul{margin:0;padding:0;list-style:none}ul ul{margin-left:15px;border-left:1px solid #d4dae1;padding-left:6px}li{position:relative}ul ul>li:before{content:"";position:absolute;left:-6px;top:17px;width:7px;border-top:1px solid #d4dae1}
.line{gap:0;border-radius:5px;min-height:35px}.line:hover{background:var(--tint)}.line[aria-current]{background:#fff0ef;color:var(--red);box-shadow:inset 3px 0 var(--red);font-weight:600}
.toggle,.dot{flex:none;width:23px;text-align:center;color:var(--muted)}.toggle{height:32px}.toggle:before,.arrow:before{content:"";display:inline-block;width:6px;height:6px;border:solid currentColor;border-width:0 1.5px 1.5px 0;transform:rotate(-45deg);vertical-align:2px}
.toggle[aria-expanded=true]:before,details[open]>summary .arrow:before{transform:rotate(45deg)}.dot:before{content:"";display:inline-block;width:5px;height:5px;border-radius:50%;background:#9da9b7;vertical-align:3px}
.label{flex:1;min-width:0;display:flex;gap:7px;align-items:center;justify-content:space-between;overflow-wrap:anywhere;padding:6px 8px 6px 0;line-height:1.45}
.label small{font-weight:400;font-size:12px;white-space:nowrap}.root{font-weight:650}.path{padding:12px 22px;flex-wrap:wrap;gap:5px 8px}.path i{color:#b1b9c2;font-style:normal}.path button:last-child{color:var(--ink)}
.show-all{color:var(--blue);margin-left:8px;text-decoration:underline;text-underline-offset:3px}#body{padding:17px 23px 30px}.note{color:var(--muted);font-size:13px;margin-top:6px}
table{width:100%;border-spacing:0;table-layout:fixed;margin-top:15px;border:1px solid var(--edge);border-radius:7px;overflow:hidden}
th,td{padding:12px 16px;text-align:left;vertical-align:top;overflow-wrap:anywhere;border-bottom:1px solid #e6ebef;line-height:1.75}
th{font-weight:600}thead th{background:var(--tint);color:#485669;font-size:13px}thead th:first-child{width:24%}
th[colspan]{background:#f5f8fb;color:var(--blue);font-size:13px;padding:8px 16px}
td{color:#364457}strong{font-weight:600;color:#245b80}
tbody:last-child tr:last-child>*{border-bottom:0}.record:hover{background:#fcf8f7}
.empty{padding:16px;color:var(--muted)}
@media(max-width:940px){main{grid-template-columns:minmax(300px,36%) minmax(0,1fr);gap:9px}.show-all{color:var(--blue);margin-left:8px;text-decoration:underline;text-underline-offset:3px}#body{padding:14px}.path{padding:10px 14px}ul ul{margin-left:10px}th,td{padding:9px}thead th:first-child{width:29%}}
@media(max-width:730px){main,.embedded main{display:block;height:auto;padding-top:8px}nav{max-height:39dvh;margin-bottom:9px}article{overflow:visible}.bar{min-height:58px;gap:5px;flex-wrap:wrap;padding:7px 0}h1,h2{font-size:19px}.controls{padding:8px 11px}input{margin:5px 0}.filters{margin-bottom:5px}.path{position:static}th,td{font-size:13px}}
</style>
</head>
<body>
<header><div class="wrap bar"><h1>因子取值论证</h1><span class="muted">核心网联接 Agent　·　评测因子树</span></div></header>
<main class="wrap">
<nav aria-label="因子树">
<div class="controls">
<div class="flex"><h3>因子树</h3><div class="steps" style="margin:0"><button id="collapse">收起全部</button><button id="reset">重置</button></div></div>
<input type="search" id="query" placeholder="搜索因子、取值或论证依据" aria-label="搜索因子、取值或论证依据">
<div class="filters"><select id="method" aria-label="论证方法"><option value="">全部论证方法</option></select>
<select id="state" aria-label="论证状态"><option value="">全部论证状态</option></select></div>
<div class="count" id="count" aria-live="polite"></div>
</div>
<div id="tree"></div>
</nav>
<article><div class="path" id="path"></div><div id="body" aria-live="polite"></div></article>
</main>
<script type="application/json" id="data">__EVIDENCE__</script>
<script>
if(window!==window.top)document.body.classList.add('embedded');
const $=s=>document.querySelector(s), {nodes}=JSON.parse($('#data').textContent);
const esc=s=>String(s??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const methods=['数据实证','业务规则推导','数学逻辑推导','状态演进推导','评测能力反向推导'];
const statuses=['直接观测','间接线索','局部核验','条件推导','待实测'];
const roots=[],leaves=[],openNodes=new Set();
nodes.forEach((n,i)=>{
 n.id=i;n.children=[];n.all=[];n.depth=n.parent<0?0:nodes[n.parent].depth+1;
 (n.parent<0?roots:nodes[n.parent].children).push(n);
 if(!n.first)return;
 const a=n.first,b=n.second;
 n.methods=[...Object.keys(a.补充核验)];
 if(a.外部等级!=='证据不足')n.methods.push('数据实证');
 if(b)n.methods.push(b.方法);
 n.status=b?(b.层次==='待实测对照'?'待实测':b.层次):Object.keys(a.补充核验).length?'局部核验':a.外部等级;
 n.text=[n.路径,n.evidence,n.label].join(' ').toLowerCase();leaves.push(n);
 for(let v=n;v;v=nodes[v.parent])v.all.push(n);
});
const historyNode=nodes.find(n=>n.路径==='故事线 / 时间轴 / 历史范围')||roots[0];
methods.forEach(k=>$('#method').add(new Option(k,k)));
statuses.forEach(k=>$('#state').add(new Option(k+' · '+leaves.filter(x=>x.status===k).length,k)));
const button=(n,t=n.名称)=>'<button data-go="'+n.id+'">'+esc(t)+'</button>';
const pathOf=n=>{const a=[];for(;n;n=nodes[n.parent])a.unshift(n);return a};
let current,visible,subset;
const hitCount=n=>n.hits===n.all.length?n.hits:n.hits+' / '+n.all.length;
function branch(n){
 if(!n.hits)return '';
 const expanded=openNodes.has(n.id);
 const toggle=n.first?'<span class="dot"></span>':'<button class="toggle" data-toggle="'+n.id+'" aria-expanded="'+expanded+'" aria-label="'+(expanded?'收起':'展开')+esc(n.名称)+'"></button>';
 return '<li><div class="line '+(n.depth===0?'root':'')+'" '+(n===current?'aria-current="true"':'')+'>'+toggle+'<button class="label" data-go="'+n.id+'"><span>'+esc(n.名称)+'</span><small>'+(n.first?(n.status==='待实测'?'待实测':''):hitCount(n))+'</small></button></div>'+(expanded&&n.children.length?'<ul>'+n.children.map(branch).join('')+'</ul>':'')+'</li>';
}
function tree(){
 $('#tree').innerHTML=visible.length?'<ul>'+roots.map(branch).join('')+'</ul>':'<p class="empty">没有匹配的取值，请更换关键词或重置筛选。</p>';
}
function select(n,focus=false){
 current=n;pathOf(n).forEach(x=>openNodes.add(x.id));
 tree();detail(n);$('article').scrollTop=0;
 const row=$('.line[aria-current]');
 if(row){
  const nav=$('nav'),y=row.getBoundingClientRect().top-nav.getBoundingClientRect().top;
  if(y<$('.controls').offsetHeight||y>nav.clientHeight-42)nav.scrollTop+=y-$('.controls').offsetHeight-12;
 }
 if(focus&&matchMedia('(max-width:730px)').matches)$('article').scrollIntoView({block:'start'});
}
function filter(reset=false){
 const q=$('#query').value.trim().toLowerCase().split(/\s+/),m=$('#method').value,s=$('#state').value;
 visible=leaves.filter(n=>(!s||n.status===s)&&(!m||n.methods.includes(m))&&q.every(w=>n.text.includes(w)));
 subset=new Set(visible);nodes.forEach(n=>n.hits=n.all.filter(x=>subset.has(x)).length);
 $('#count').textContent=visible.length===leaves.length?roots.length+' 个维度 · '+nodes.filter(n=>n.depth===1).length+' 个一级因子 · '+nodes.filter(n=>n.depth===2).length+' 个二级因子 · '+leaves.length+' 个叶子':'匹配 '+visible.length+' / '+leaves.length+' 个叶子';
 openNodes.clear();
 if(!visible.length){tree();$('#path').textContent='因子取值论证';$('#body').innerHTML='<p>没有符合当前条件的叶子。</p>';return}
 if(reset||(!q[0]&&!s&&!m)){select(historyNode);return}
 let n=roots.find(v=>v.hits);
 if(roots.filter(v=>v.hits).length===1){
  while(n.children.filter(v=>v.hits).length===1&&!n.children.some(v=>v.first&&v.hits))n=n.children.find(v=>v.hits);
 }
 if(visible.length<=45)visible.forEach(v=>pathOf(v).slice(0,-1).forEach(x=>openNodes.add(x.id)));
 select(n);
}
function detail(n){
 const items=n.all.filter(x=>subset.has(x));
 const groups=new Map();
 for(const x of items){
  if(!groups.has(x.parent))groups.set(x.parent,[]);
  groups.get(x.parent).push(x);
 }
 $('#path').innerHTML=pathOf(n).map(t=>button(t)).join('<i>›</i>');
 let html='<div class="flex"><h2>'+esc(n.名称)+'</h2><small>'+hitCount(n)+' 个取值</small></div>';
 const scope=n.first?nodes[n.parent]:n;
 if(scope.hits<scope.all.length){
  html+='<p class="note">筛选后隐藏了 '+(scope.all.length-scope.hits)+' 个取值。<button class="show-all" data-all="'+scope.id+'">查看全部 '+scope.all.length+' 个取值</button></p>';
 }else if(n.first&&scope.all.length>1){
  html+='<p class="note">当前仅展示所选取值。<button class="show-all" data-go="'+scope.id+'">查看全部 '+scope.all.length+' 个取值</button></p>';
 }
 const ops=items.some(x=>['核心操作','提出需求'].includes(nodes[x.parent].名称));
 if(ops)html+='<p class="note">工具调用按来源任务去重，同一任务可涉及多类操作。比例仅反映基准中的工具使用情况。</p>';
 html+='<table><thead><tr><th>因子取值</th><th>证据说明</th></tr></thead>';
 for(const [id,values] of groups){
  const parent=nodes[id];
  if(!n.first&&parent!==n){
   const label=pathOf(parent).slice(n.depth+1).map(t=>t.名称).join(' / ');
   html+='<tbody><tr><th colspan="2" scope="rowgroup">'+button(parent,label)+'</th></tr>';
  }else html+='<tbody>';
  for(const x of values){
   html+='<tr class="record"><th scope="row">'+esc(x.label||x.名称)+'</th><td>'+esc(x.evidence).replace(/([0-9,]+\/[0-9,]+（[0-9.]+%）)/g,'<strong>$1</strong>')+'</td></tr>';
  }
  html+='</tbody>';
 }
 $('#body').innerHTML=html+'</table>';
}
$('main').addEventListener('click',e=>{
 const b=e.target.closest('button');if(!b)return;
 if(b.dataset.all!==undefined){
  $('#method').value=$('#state').value=$('#query').value='';
  filter(true);select(nodes[Number(b.dataset.all)],true);return;
 }
 if(b.dataset.toggle!==undefined){
  const i=Number(b.dataset.toggle);if(openNodes.has(i))openNodes.delete(i);else openNodes.add(i);
  tree();$('[data-toggle="'+i+'"]').focus({preventScroll:true});
 }
 if(b.dataset.go!==undefined)select(nodes[Number(b.dataset.go)],true);
});
$('#collapse').onclick=()=>{openNodes.clear();tree();$('nav').scrollTop=0};
$('#reset').onclick=()=>{$('#method').value=$('#state').value=$('#query').value='';filter(true);$('nav').scrollTop=0};
$('#query').oninput=$('#method').onchange=$('#state').onchange=()=>filter();
filter(true);
</script>
</body></html>
