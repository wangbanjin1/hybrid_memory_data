<!doctype html><html lang=zh-CN><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>因子组合实验全景图</title><style>
*{box-sizing:border-box}body{margin:0;font:14px/1.65 "Microsoft YaHei",sans-serif;color:#153348;background:#f1f5f5}header{background:#103346;color:white;padding:25px 5%}h1,h2,h3,p{margin:0 0 8px}h1{font-size:26px}h2{font-size:18px}h3{font-size:15px;margin-top:14px;color:#116e69}small{color:#57808a}header small{letter-spacing:3px;color:#9dddd6}main{max-width:1540px;margin:auto;padding:16px 4%}.flex,nav{display:flex;flex-wrap:wrap;gap:8px;align-items:center}button,select,input{font:inherit;color:inherit;padding:7px 12px;border-radius:7px;border:1px solid #d7e2e5;background:white;cursor:pointer}button:hover,.on{background:#0b726b;color:white}input{width:100%;margin-bottom:9px;cursor:text}.grid{display:grid;grid-template-columns:1.2fr 1fr;gap:14px;margin-top:14px}article{background:white;padding:18px;border-radius:12px;border:1px solid #dbe5e6;min-width:0}#tree,aside{overflow:auto;height:54vh;min-height:350px}ul{list-style:none;padding:0;margin:0}li ul{border-left:1px solid #cedddd;margin-left:13px;padding-left:10px}.row{display:flex;gap:4px;align-items:center;border-bottom:1px solid #f1f5f6}.row button{border:none;padding:6px 7px}.row button:nth-child(2){flex:1;text-align:left}.row em{color:#527983;font-size:12px;font-style:normal}.row b{font-size:12px;padding:0 6px}.off{color:#8599a2}.warn{background:#fff4d8;color:#935210;padding:6px}.pill{font-size:12px;margin:3px;padding:4px 8px;background:#e4f5ef;color:#09675f}#picked{max-height:144px;overflow:auto;margin-top:10px}.cards{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin:12px 0}.cards div{background:white;border-radius:9px;padding:13px}.cards strong{display:block;font-size:24px;color:#0c716d}.bar{height:12px;background:#17928a;border-radius:4px}section{margin-top:16px}.line{display:grid;grid-template-columns:100px 1fr 76px;align-items:center;gap:9px;margin:8px 0}.group{padding:10px 0;border-bottom:1px solid #dae5e8}details{margin:8px 0}summary{cursor:pointer}svg{width:100%;max-height:300px}#plots{scroll-margin-top:10px}a{color:#126f6a}#selected{background:#f1f7f6;padding:12px;margin-bottom:10px;border-radius:8px}.muted{color:#60808b;font-size:13px}@media(max-width:860px){.grid{grid-template-columns:1fr}.cards{grid-template-columns:1fr 1fr}main{padding:12px}article{padding:12px}li ul{padding-left:3px;margin-left:6px}.row{flex-wrap:wrap}.line{grid-template-columns:94px 1fr 65px}}
</style><header><small>核心网联接智能体　 /　 纯计算实验</small><h1>因子组合实验全景图</h1>按五组种子汇总规划条件和候选任务。服务使用阶段和频率可独立选取。每项业务按运行结果决定是否出单。<span id="scope"></span>场景任务仅启用意图生成体验保障，其余三类仅供预览。</header>
<main><nav><button id=reset>重置</button><button id=openAll>展开</button><button id=fold>收起</button><select id=seed><option value="">全部种子</option></select><a href="#plots">策略与增长</a>　<a href="#threshold">门槛实验</a></nav>
<div class=cards id=cards></div>
<div class=grid><article><h2>路由与取值</h2><input placeholder="搜索路径、因子或叶子" id=q><div class=flex id=tabs></div><div id=picked></div><div id=tree></div></article>
<article><h2>条件交集</h2><aside><div id=selected></div><div id=review></div></aside></article></div>
<p class=muted>点箭头展开，点名称限定路径，再点取消。灰色行可查看原因。剩余数精确对应自然池记录，只按主场次、首业务及交互路径摘要过滤，不等于全空间计数。</p>
<section id=plots><h2>全局对照 · 五组均值</h2><div class=flex><select id=metric></select><select id=budget></select><select id=method></select></div>
<div class=grid><article><h2>同预算覆盖率</h2><div id=bars></div></article><article><h2>规划数与覆盖率</h2><div id=line></div></article></div></section>
<div class=grid><article><h2>各维度定性空间</h2><div id=scale></div><small>柱长按十进制对数。仅静态剪枝，各维度展开一次。</small></article>
<article id=threshold><h2>门槛敏感性</h2><div class=flex>高频<select id=h></select>周期<select id=c></select><select id=case></select></div><div id=effect></div></article></div>
<section><article><h2>任务缺口 · 含独立补充流</h2><div id=miss></div></article></section>
</main>
<script type=application/json id=raw>INJECT</script><script>
const $=id=>document.getElementById(id),D=JSON.parse($('raw').textContent),N=D.nodes,roots=N.filter(p=>p.父<0).map(p=>p.id),selected=new Set(),options=(id,a)=>a.forEach(v=>$(id).add(new Option(v,v))),esc=x=>String(x).replaceAll('&','&amp;').replaceAll('<','&lt;')
$('scope').textContent='完整树 '+N.length+' 个节点、'+Object.keys(D.meta).length+' 个叶子，实验分母 '+D.denominator+'，排除初态、预留和待审项，含派生结果。'
let opened=new Set(roots),tab=-1,focus=0
const paths=N.map((n,i)=>{let a=[];while(i>=0){a.push(i);i=N[i].父}return a})
const bank=N.map(()=>new Set)
D.pool.forEach(([z],idx)=>z.forEach(i=>paths[i].forEach(j=>bank[j].add(idx))))
options('seed',D.seeds);options('metric',D.metrics);options('budget',D.budgets);options('method',D.methods)
$('budget').value='128';$('metric').value='任务'
function render(){
 let pool=D.pool.map((_,i)=>i).filter(i=>(!$('seed').value||D.pool[i][3]==+$('seed').value)&&[...selected].every(j=>bank[j].has(i)))
 let count=N.map((_,j)=>pool.reduce((s,i)=>s+bank[j].has(i),0)),tasks=D.tasks.map((_,j)=>pool.filter(i=>D.pool[i][1].includes(j)).length)
 let rule=D.rules.map((_,j)=>pool.filter(i=>D.pool[i][2].includes(D.rules[j].编号)).length)
 $('cards').innerHTML=[['剩余规划',pool.length],['选中条件',selected.size],['候选任务',tasks.filter(Boolean).length+' / '+D.tasks.length],['涉及规则',rule.filter(Boolean).length+' / '+D.rules.length]].map(([k,v])=>'<div>'+k+'<strong>'+v+'</strong></div>').join('')
 $('tabs').innerHTML=[-1,...roots].map(i=>'<button data-tab="'+i+'" class="'+(i==tab?'on':'')+'">'+(i==-1?'全部':N[i].名称)+'</button>').join('')
 $('picked').innerHTML=[...selected].map(i=>'<button class=pill data-i="'+i+'">'+N[i].名称+' ×</button>').join('')
 let search=$('q').value.trim(),show=new Set(N.filter(p=>p.路径.includes(search)).flatMap(p=>paths[p.id]))
 function tree(arr){return '<ul>'+arr.filter(i=>show.has(i)).map(i=>{let n=N[i],open=search||opened.has(i)
 return '<li><div class="row '+(!count[i]?'off':'')+'"><button data-x="'+i+'">'+(n.子.length?(open?'−':'+'):'·')+'</button><button data-i="'+i+'" class="'+(selected.has(i)?'on':'')+'">'+esc(n.名称)+'</button><em>'+n.类型+'</em><b>'+count[i]+'</b></div>'+(open&&n.子.length?tree(n.子):'')+'</li>'}).join('')+'</ul>'}
 $('tree').innerHTML=tree(tab<0?roots:[tab])
 let n=N[focus],v=D.meta[focus],conf=[...selected].find(i=>paths[i].some(j=>['互斥选择','单选','可选'].includes(N[j].类型)&&paths[focus].includes(j)&&i!==j&&focus!==j&&paths[i][paths[i].indexOf(j)-1]!=paths[focus][paths[focus].indexOf(j)-1]))
 $('selected').innerHTML='<small>'+esc(n.路径)+'</small><h3>'+esc(n.名称)+'</h3>'+(count[focus]?'':'<p class=warn>'+(n.条件==='固定为空，不参与组合'?'初始记忆固定为空':n.状态=='预留扩展'?'预留分支，仅展示结构':n.状态=='待审核'?'待审核，未启用':conf!=null?'与已选分支互斥': '当前池没有交集，检查下方条件，不能据此断定非法')+'</p>')+esc(n.依据)+'<br>条件　'+esc(n.条件)+(v?'<h3>候选取值</h3>'+esc(v.候选)+'<p>'+v.实例化+'</p>':'<h3>后续可用</h3>'+n.子.filter(i=>count[i]).map(i=>N[i].名称).join('、'))+D.rules.filter(r=>n.路径.startsWith(r.作用于)).map(r=>'<p class=muted>'+r.说明+'</p>').join('')
 $('review').innerHTML='<h3>可匹配任务与规划条数</h3>'+tasks.map((v,j)=>v?'<div class=group>'+esc(D.tasks[j])+'　<b>'+v+'</b></div>':'').join('')+'<h3>规则触发或改写条数</h3>'+rule.map((v,j)=>v?'<p>'+v+'　'+D.rules[j].说明+'</p>':'').join('')
}
document.onclick=e=>{let b=e.target.dataset
 if(b.i!=null){focus=+b.i;if(selected.has(focus))selected.delete(focus);else if($('r'+focus)||D.pool.some((x,i)=>(!$('seed').value||x[3]==+$('seed').value)&&bank[focus].has(i)&&[...selected].every(j=>bank[j].has(i))))selected.add(focus);opened.add(focus);document.querySelector('aside').scrollTop=0}
 else if(b.x!=null){let j=+b.x;opened.has(j)?opened.delete(j):opened.add(j)}
 else if(b.tab!=null)tab=+b.tab
 else if(e.target.id=='openAll')opened=new Set(N.map(n=>n.id))
 else if(e.target.id=='fold'){opened.clear();$('q').value=''}
 else if(e.target.id=='reset'){selected.clear();opened=new Set(roots);focus=0;tab=-1;$('q').value='';$('seed').value=''}
 else return
 render()}
$('q').oninput=render;$('seed').onchange=render
const bar=(s,v,t)=>'<div class=line><span>'+s+'</span><div class=bar style="width:'+v+'%"></div>'+t+'</div>'
function plot(){let k=$('metric').selectedIndex+2,arr=D.summary.filter(x=>x[0]==$('method').value)
 $('bars').innerHTML=D.summary.filter(x=>x[1]==+$('budget').value).map(x=>bar(x[0],x[k],x[k]+'%')).join('')
 let px=i=>40+420*i/(arr.length-1)
 $('line').innerHTML='<svg viewBox="0 0 510 260">'+[0,25,50,75,100].map(y=>'<path d="M30 '+(220-2*y)+'h445" stroke="#d8e4e7"/><text x="2" y="'+(224-2*y)+'" font-size="11">'+y+'</text>').join('')+'<polyline stroke="#0f817b" stroke-width="3" fill="none" points="'+arr.map((r,j)=>px(j)+','+(220-2*r[k])).join(' ')+'"/>'+arr.map((r,j)=>'<circle cx="'+px(j)+'" cy="'+(220-2*r[k])+'" r="4" fill="#10675d"/><text text-anchor="middle" font-size="12" x="'+px(j)+'" y="'+(210-2*r[k])+'">'+r[k]+'%</text><text font-size="12" x="'+px(j)+'" y="244">'+r[1]+'</text>').join('')+'</svg>'}
for(let s of ['budget','method','metric'])$(s).onchange=plot
$('scale').innerHTML=D.space.slice(0,4).map(x=>bar(x[0],Math.log10(+x[4])*4,(+x[4]).toExponential(2))).join('')+'四维静态联合　'+(+D.space.at(-1)[4]).toExponential(3)
for(let [j,s] of ['h','c','case'].entries()){options(s,[...new Set(D.param.map(x=>x[j]))]);$(s).onchange=effect}
function effect(){let r=D.param.find(x=>x[0]==$('h').value&&x[1]==$('c').value&&x[2]==$('case').value)
 $('effect').innerHTML=r?'<h3>重复 '+r[3]+' 次 · '+r[4]+' 条中活跃条件</h3>高频'+(r[5]?'达标':'未达标')+'　周期'+(r[6]?'达标':'未达标')+'<p>敏感任务条件匹配 '+r[7]+' 次</p>'+D.sensitive.map((s,j)=>s+'　'+r[j+8]).join('<br>'):'当前门槛无此分档'}
$('miss').innerHTML=D.missing.map(r=>'<details><summary>'+esc(r[0])+'</summary>'+esc(r[1])+'</details>').join('')
render();plot();effect()
</script></html>
