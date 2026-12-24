<!doctype html>
<html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>组合调度与覆盖</title>
<style>
*{box-sizing:border-box}body{background:#f4f7fb;color:#192f46;font:15px/1.65 system-ui,"Microsoft YaHei",sans-serif;margin:0}
main{max-width:1260px;margin:auto;padding:22px}header,.row{display:flex;align-items:center;justify-content:space-between;gap:14px;flex-wrap:wrap}
h1,h2,p{margin:0 0 8px}h1{font-size:26px}h2,summary{font-size:18px;font-weight:650}summary{cursor:pointer}
p,small{color:#50677e}small{font-size:13px}section,details,.card{padding:18px;background:white;border:1px solid #dce6ed;border-radius:14px;margin:14px 0}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(255px,100%),1fr));gap:12px}.card{margin:0}
strong{font-size:26px;display:block;font-variant-numeric:tabular-nums}.a,strong{color:#007569}.b{color:#a54c19}
table{border-collapse:collapse;width:100%;text-align:left;font-size:14px;font-variant-numeric:tabular-nums}
td,th{padding:8px 11px;border-bottom:1px solid #e8eef5}th{background:#eff4f9;white-space:nowrap;position:sticky;top:0}
tr:hover{background:#f3fbfa}.scroll{overflow:auto;max-height:510px;margin-top:12px}
select,input{background:white;border:1px solid #c1d0de;padding:8px;border-radius:7px;font:inherit;color:inherit;max-width:100%}
svg{display:block;width:100%;font:12px system-ui;fill:#52677e}figure{margin:0;min-width:0}figcaption{font-weight:600;text-align:center}
.bar{display:flex;height:12px;min-width:110px;overflow:hidden;border-radius:4px}i{display:block}
@media(max-width:640px){main{padding:12px}section,details{padding:12px}td{min-width:85px}}
</style>
<main>
<header><div><h1>组合调度与覆盖</h1><p id="intro"></p></div><label>查看前缀　<select id="budget"></select></label></header>
<div class="grid" id="cards"></div>
<section><div class="row"><h2>逐条增量覆盖</h2><div><b class="a">━ 增量调度</b>　<b class="b">┄ 纯随机</b></div></div>
<div class="grid" id="plots"></div><div id="metrics"></div>
<small>曲线横轴为前缀条数，纵轴为覆盖百分比。任务按路由规则匹配，一条可命中多项。同一序列逐条累积，不为各预算重新抽样。</small></section>
<section><h2>非基准变化数分布</h2><p>依次为零次、一次、两次、三次及以上。条件未激活、平权和派生字段不计入，重复实例中同一因子仅计一次。</p><div id="buckets"></div></section>
<details open><summary>任务覆盖明细</summary><div id="tasks"></div></details>
<details><summary>调度组未覆盖叶子</summary><div id="missing"></div></details>
<details open><summary id="limitsTitle"></summary><p>普通调度采用建议范围。专项补测可放宽至静态范围，仍须排除待审核与预留选项。</p><div id="limits"></div></details>
<details open><summary id="rulesTitle"></summary>
<div class="row"><input id="search" placeholder="按路径或因子名称筛选" aria-label="搜索因子"><select id="category" aria-label="选择类别"><option value="">全部类别</option></select></div>
<div id="rules"></div></details>
<details><summary>统计口径与关键分支</summary><p id="method"></p>
<p>两组共用现有交互路径、路由校验与普通多选范围。随机组等概率选择合法分支和数量。调度组混合常态与随机候选，优先补齐变化桶和覆盖缺口，并以最近样本的相似度打破同分。</p>
<p>多选合规按样本内所有轮次和事件检查。平均相似度取全部样本对的结构叶子交集大小除以并集大小的均值，越低表示结构越分散。任务命中仅代表结构规则匹配。</p></details>
</main>
<script id="payload" type="application/json">__DATA__</script>
<script>
const {配置:rows,报告:r}=JSON.parse(document.getElementById('payload').textContent);
const el=id=>document.getElementById(id), groups=['增量调度','纯随机'],pct=x=>(x*100).toFixed(1)+'%';
const colors=['#007569','#a54c19'],keys=['0','1','2','3+'];
const all=r.增量调度.flatMap((s,i)=>groups.map(g=>[g,r[g][i]]));
const esc=v=>String(v).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');
function table(id,header,body){
 el(id).innerHTML='<div class="scroll"><table><thead><tr>'+header.map(x=>'<th>'+x+'</th>').join('')+'</tr></thead><tbody>'+
 body.map(row=>'<tr>'+row.map(x=>'<td>'+x+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>';
}
el('intro').textContent='本地规则试跑 · 无模型调用 · 随机种子 '+r.种子;
r.增量调度.forEach((s,i)=>el('budget').add(new Option(s.预算+' 条',i)));
el('budget').selectedIndex=r.增量调度.length-1;
function refresh(){
 const [a,b]=groups.map(g=>r[g][el('budget').selectedIndex]);
 el('cards').innerHTML=[['叶子数',r.叶子总数],['两两数',r.两两总数],['任务数',r.任务总数]].map(([k,n])=>
 '<div class="card">'+k+' · 增量调度<strong>'+a[k]+' / '+n+'</strong><small>覆盖 '+pct(a[k]/n)+'　纯随机 '+pct(b[k]/n)+'</small></div>').join('');
 table('tasks',['任务名称','增量命中条数','随机命中条数'],Object.keys(a.任务明细).map(t=>[esc(t),a.任务明细[t],b.任务明细[t]]));
 table('missing',['完整路径'],a.未覆盖叶子.map(p=>[esc(p)]));
}
el('budget').onchange=refresh;refresh();
function plot(title,value){
 let svg='<svg viewBox="0 0 330 210" role="img" aria-label="'+title+'">';
 for(let i=0;i<=4;i++){const y=174-i*39;svg+='<path stroke="#dee7ed" d="M36 '+y+' H315"/><text x="29" text-anchor="end" y="'+(y+4)+'">'+i*25+'</text>'}
 groups.forEach((g,j)=>{
 const pts=r[g].map((s,i)=>[42+i*66,174-156*value(s)]);
 svg+='<polyline fill="none" stroke="'+colors[j]+'" stroke-width="2.5" stroke-dasharray="'+(j?'6 4':'none')+'" points="'+pts.join(' ')+'"/>';
 pts.forEach(([x,y],i)=>{svg+='<circle cx="'+x+'" cy="'+y+'" r="'+(j?3:5)+'" fill="'+colors[j]+'"><title>'+g+' '+pct(value(r[g][i]))+'</title></circle>';
 if(!j)svg+='<text x="'+x+'" text-anchor="middle" y="197">'+r[g][i].预算+'</text>'});
 });
 return '<figure><figcaption>'+title+'</figcaption>'+svg+'</svg></figure>';
}
el('plots').innerHTML=plot('叶子覆盖率',s=>s.叶子覆盖率)+plot('关键两两覆盖率',s=>s.两两覆盖率)+plot('任务覆盖率',s=>s.任务数/r.任务总数);
table('metrics',['条数','方法','叶子覆盖','两两覆盖','任务数','多选合规','平均相似度'],all.map(([g,s])=>[s.预算,g,pct(s.叶子覆盖率),pct(s.两两覆盖率),s.任务数,pct(s.多选合规率),s.平均相似度.toFixed(4)]));
table('buckets',['条数','方法','占比','零次','一次','两次','三次及以上'],all.map(([g,s])=>[s.预算,g,
 '<div class="bar">'+keys.map((k,i)=>'<i style="width:'+pct(s.桶占比[k])+';background:'+['#0a8177','#6bbdaf','#7693ce','#465184'][i]+'"></i>').join('')+'</div>',
 ...keys.map(k=>s.变化桶[k]+' · '+pct(s.桶占比[k]))]));
const multi=rows.filter(x=>x.调度范围);
el('limitsTitle').textContent='多选范围 · '+multi.length+' 项';
table('limits',['因子路径','静态范围','普通调度'],multi.map(x=>[esc(x.路径),x.静态范围.join('–'),x.调度范围.join('–')]));
const cats=['顶层基准','条件次级基准','平权因子'];
el('rulesTitle').textContent='基准归类 · '+rows.length+' 项';
cats.forEach(c=>el('category').add(new Option(c+'（'+rows.filter(x=>x.类别===c).length+'）',c)));
function filter(){
 const cat=el('category').value;
 table('rules',['因子路径','类别','基准值','激活条件'],rows.filter(x=>(!cat||cat===x.类别)&&x.路径.includes(el('search').value.trim())).map(x=>
 [esc(x.路径),x.类别,esc(Array.isArray(x.基准值)?x.基准值.join('、')||'空集':x.基准值??'—'),esc(x.激活条件??'—')]));
}
el('search').oninput=el('category').onchange=filter;filter();
el('method').textContent='关键两两覆盖以以下分支直接取值的笛卡尔积共 '+r.两两总数+' 对为分母。'+r.关键分支.map(a=>a.join(' × ')).join('、')+'。';
</script></html>
