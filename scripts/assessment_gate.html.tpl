<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>评测集生成 · 专项测试门禁</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f4f6f9;color:#172e46;font:15px/1.6 "Microsoft YaHei",sans-serif}main{max-width:1280px;margin:auto;padding:28px}header,.bar,nav{display:flex;flex-wrap:wrap;gap:10px;align-items:center}header{justify-content:space-between}h1{font-size:25px;margin:0}small,p{color:#53687c}p{margin:8px 0 18px}strong{font-size:19px}button,input,select{padding:9px 14px;border:1px solid #cbd6e0;border-radius:7px;background:white;color:inherit;font:inherit}button,summary{cursor:pointer}button:hover,.active{background:#174c73;color:white}.good,.bad{background:#daf3eb;color:#006444;border-radius:6px;padding:4px 9px;white-space:nowrap}.bad{color:#98271f;background:#ffebe8}nav{margin-bottom:16px}.box{background:white;border:1px solid #dbe4ed;border-radius:12px;padding:16px;margin:12px 0}.bar input{flex:1;min-width:180px}.scroll{overflow:auto;max-height:62vh}table{border-collapse:collapse;width:100%;min-width:860px;font-size:14px}th,td{text-align:left;vertical-align:top;padding:11px;border-bottom:1px solid #e5ebf2}th{position:sticky;top:0;background:#edf3f9}tr:hover{background:#f6fafc}td:nth-child(3){width:25%}td:nth-child(4){width:28%}td:last-child{max-width:260px;min-width:86px}td pre{max-height:170px;overflow:auto}td details[open]{min-width:214px}pre,code{white-space:pre-wrap;overflow-wrap:anywhere;font-size:13px}pre{color:#98271f}#flow{max-width:740px;margin:20px auto;text-align:center}article{background:white;border:1px solid #9ab3c8;border-radius:8px;padding:12px 6px}article b{display:block;color:#105378;font-size:17px;margin-bottom:5px}.pair{display:grid;grid-template-columns:1fr 1fr;gap:12px}.arr{font-size:20px;color:#37769c}#flow article span{display:block}#flow .pair article{line-height:1.9}#flow .pair .arr{grid-column:span 2}#flow small{display:block;margin-top:12px} [hidden]{display:none!important}
</style>
<main><header><h1>评测集生成 · 专项测试门禁</h1><strong id="result"></strong></header>
<p id="meta"></p>
<nav><button class="active" id="listBtn">用例与结果</button><button id="flowBtn">八步流程图</button></nav>
<section id="panel">
<div class="box" id="summary"></div>
<div class="box"><div class="bar"><select id="step" aria-label="阶段"></select><select id="group" aria-label="检查项"></select><select id="status" aria-label="结果"><option value="">全部结果</option><option>阻断</option><option>通过</option></select><input id="q" placeholder="搜索条件、标准或原因"><button id="reset">重置</button><button id="export">导出筛选结果</button></div>
<p id="count"></p><div class="scroll"><table><thead><tr><th>阶段</th><th>检查项</th><th>输入条件</th><th>通过标准</th><th>实测结果</th><th>详情</th></tr></thead><tbody id="body"></tbody></table></div></div>
<details class="box"><summary>怎样维护和复跑</summary>在仓库根目录运行 <code>python -m scripts.assessment_gate</code>，完成后刷新本页。修改测试时同步评审用例清单。任一用例失败、跳过、未执行、未登记或参数变更未确认均阻断。单条复跑仅用于排查。导出文件为当前筛选结果快照。</details>
</section>
<section id="flow" hidden>
<article><b>① 因子空间建模</b>故事线 × 场景任务 × 交互过程 × 意图表达<span>↓</span>因子树 ＋ 业务配置 ＋ 规则参数 ＋ 任务清单</article>
<div class="arr">↓</div>
<article><b>② 因子树结构审核</b><div class="pair"><div>确定性结构检查<br>节点可达性<br>父子关系<br>互斥与多选</div><div>大模型语义独立性审核<br>因子遗漏与重复<br>隐性条件依赖<br>场景适用性</div></div></article>
<div class="arr">↓</div>
<article><b>③ 递归路由与组合</b>确定大场景 → 激活业务子树 → 选择叶子取值<span>↓</span>独立属性正交组合 ＋ 条件属性递归展开<span>↓</span>候选因子组合池</article>
<div class="arr">↙　　　　　↘</div>
<div class="pair"><article><b>④ 确定性规则校验</b>结构合法性<br>业务规则<br>时间与数值计算<br>历史证据充分性<br>评测任务匹配</article><article><b>⑤ 大模型独立语义审查</b>场景真实性<br>语义一致性<br>潜在因果冲突<br>其他评测价值<br>正负例可构造性</article></div>
<div class="arr">↘　　　　　↙</div>
<article><b>⑥ 审查结果对比</b>一致通过　 一致拒绝　 潜在误杀　 潜在漏判<span>↓</span>分歧复核与反例分析</article>
<div class="arr">↓</div>
<article><b>⑦ 规则归纳与修正</b>补充因子 / 调整层次 / 新增约束 / 放宽约束<span>↓</span>独立验证集回归测试</article>
<div class="arr">↓</div>
<article><b>⑧ 覆盖分析与反馈</b>因子覆盖 × 组合覆盖 × 任务覆盖 × 规则覆盖<span>↓</span>定向探索未覆盖区域</article>
<div class="arr">↳ 返回步骤③</div>
<small>目标流程图 · 自动测试的实际验证范围请查看用例与结果</small>
</section></main>
<script>
const data=__DATA__, $=id=>document.getElementById(id), rows=data.用例, stages=data.阶段;
const passed=rows.filter(r=>r.结果==='通过').length;
$('result').className=data.通过?'good':'bad';
$('result').textContent=(data.通过?'专项通过':'专项阻断')+'　'+passed+' / '+rows.length;
$('meta').textContent=data.范围+'　｜　运行完成于 '+data.完成时间+'　｜　通过表示断言符合预期，包括正确拒绝负例。模型相关测试使用模拟响应。';
for(const id of ['flow','list'])$(id+'Btn').onclick=()=>{ $('panel').hidden=id==='flow';$('flow').hidden=id!=='flow';for(const key of ['flow','list'])$(key+'Btn').classList.toggle('active',key===id)};
function add(parent,tag,text,cls=''){const e=document.createElement(tag);e.textContent=text;e.className=cls;parent.append(e);return e}
const summary=$('summary');
add(summary,'b','各阶段通过数 / 用例数　·　点击筛选');
const grid=add(summary,'div','','bar');grid.style.margin='10px 0';
function options(id,title,values){$(id).replaceChildren(new Option(title,''),...values.map(v=>new Option(v,v)))}
const all=[...new Set([...stages,...rows.map(r=>r.阶段)])];
options('step','全部阶段',all);
for(const stage of all){
 const sub=rows.filter(r=>r.阶段===stage),n=sub.filter(r=>r.结果==='通过').length;
 add(grid,'button',stage+'　'+n+'/'+sub.length,n===sub.length&&n?'':'bad').onclick=()=>{clearAll();$('step').value=stage;groups();render()}
}
const failures=new Map();
for(const r of rows)if(r.结果==='阻断')failures.set(r.检查项,(failures.get(r.检查项)||0)+1);
if(failures.size){
 add(summary,'b','阻断原因分类 · 点击定位');
 const bar=add(summary,'div','','bar');bar.style.margin='10px 0';
 for(const [k,v] of failures)add(bar,'button',k+'　'+v+' 条','bad').onclick=()=>{clearAll();groups();$('group').value=k;$('status').value='阻断';render()};
}
add(summary,'small','待专项验证　完整因子树语义独立性、真实模型审查效果、独立留出集与全空间覆盖。此处仅反映已登记的自动化测试。');
for(const issue of data.异常)add(summary,'pre',issue);
if(data.退出码)add(summary,'pre','测试进程退出码 '+data.退出码+'，请检查运行日志。');
let view=[];
function groups(){options('group','全部检查项',[...new Set(rows.filter(r=>!$('step').value||r.阶段===$('step').value).map(r=>r.检查项))])}
function clearAll(){for(const id of ['step','group','status','q'])$(id).value=''}
function render(){
 const q=$('q').value.trim().toLowerCase();
 view=rows.filter(r=>[['step','阶段'],['group','检查项'],['status','结果']].every(([id,k])=>!$(id).value||$(id).value===r[k])&&Object.values(r).join(' ').toLowerCase().includes(q)).sort((a,b)=>Number(b.结果==='阻断')-Number(a.结果==='阻断')||all.indexOf(a.阶段)-all.indexOf(b.阶段));
 $('count').textContent='当前 '+view.length+' 条　·　通过 '+view.filter(r=>r.结果==='通过').length+' 条　·　阻断 '+view.filter(r=>r.结果==='阻断').length+' 条';
 $('body').replaceChildren();
 for(const r of view){
 const tr=add($('body'),'tr','');
 for(const k of ['阶段','检查项','条件','通过标准'])add(tr,'td',r[k]);
 add(add(tr,'td',''),'span',r.结果,r.结果==='通过'?'good':'bad');
 const d=add(add(tr,'td',''),'details','');add(d,'summary',r.原因?'原因':'复跑');
 if(r.原因){add(d,'pre',r.原因)}
 add(d,'small',r.毫秒==null?'待登记':r.毫秒+' 毫秒');add(d,'div','');
 add(d,'code','python -m pytest -q "'+r.定位+'"');
 }
}
$('step').onchange=()=>{groups();render()};$('group').onchange=$('status').onchange=$('q').oninput=render;
$('reset').onclick=()=>{clearAll();groups();render()};
$('export').onclick=()=>{
 const fields=['阶段','检查项','条件','通过标准','结果','原因','毫秒','定位'];
 const quote=v=>'"'+String(v??'').replace(/^[=+@-]/,"'$&").replaceAll('"','""')+'"';
 const csv=[fields,...view.map(r=>fields.map(k=>r[k]))].map(line=>line.map(quote).join(',')).join('\r\n');
 const a=document.createElement('a');a.href=URL.createObjectURL(new Blob(['\ufeff',csv],{type:'text/csv;charset=utf-8'}));a.download='专项门禁筛选结果.csv';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)
};
groups();render();
</script></html>
