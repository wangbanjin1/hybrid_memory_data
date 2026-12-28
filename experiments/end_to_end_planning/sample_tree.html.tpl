<!doctype html>
<html lang="zh-CN">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>评测集建模 · 核心网联接 Agent</title>
<style>
*{box-sizing:border-box}
:root{--ink:#19212b;--muted:#596678;--edge:#d9dfe6;--tint:#f4f6f8;--red:#b01b27;--main:#b01b27;--side:#295e88;--noise:#697380;--step:21px}
body{margin:0;background:#f6f7f9;color:var(--ink);font:14px/1.6 "Segoe UI","Microsoft YaHei",sans-serif;font-variant-numeric:tabular-nums}
button{font:inherit;color:inherit;cursor:pointer;border:0;background:transparent;padding:0;text-align:left}
button:hover,summary:hover{color:var(--red);background:#f6f7f9}button:focus-visible,summary:focus-visible{outline:2px solid #146bbd;outline-offset:-2px}
header{background:white;border-top:4px solid var(--red);border-bottom:1px solid var(--edge)}
.wrap{width:min(1550px,96%);margin:auto}
.bar,.tools,.row,.head,.title,.entry,.chips{display:flex;align-items:center;gap:10px}
.bar,.tools,.head,.entry{justify-content:space-between}
.bar{min-height:72px;flex-wrap:wrap;padding:12px 0}
h1,h2,h3,p{margin:0}h1{font-size:22px;letter-spacing:.03em}h2{font-size:23px;line-height:1.45}h3{font-size:15px;margin:23px 0 9px}
small,.muted,summary,.path,.number{color:var(--muted);font-size:13px}
.brand{border-left:1px solid var(--edge);padding-left:14px}
.tools button,.back{border:1px solid var(--edge);padding:5px 11px;border-radius:6px;font-size:13px}
main{display:grid;grid-template-columns:minmax(378px,34%) minmax(0,1fr);height:calc(100dvh - 78px);padding:16px 0 20px;gap:16px}
nav,article{background:white;border:1px solid var(--edge);border-radius:9px;overflow:auto;scrollbar-width:thin;scrollbar-color:#c5cbd2 transparent;min-width:0}
.head{padding:13px 16px;border-bottom:1px solid var(--edge);position:sticky;top:0;background:white;z-index:2}
.head button{font-size:13px;padding:3px 6px}
#tree{padding:8px 12px 24px}
ul{list-style:none;margin:0;padding:0}
ul ul{margin-left:var(--step);position:relative}
li{position:relative}
ul ul>li:before,ul ul>li:after{content:"";position:absolute;border-left:1px solid #c3cbd4;left:-9px;top:0;height:100%;pointer-events:none}
ul ul>li:after{height:18px;width:10px;border-bottom:1px solid #c3cbd4;border-radius:0 0 0 4px}
ul ul>li:last-child:before{display:none}
.row{min-height:36px;gap:0;border-radius:5px;--accent:var(--ink)}
.row:hover{background:var(--tint)}
.row[aria-current]{background:#fff0ef;box-shadow:inset 3px 0 var(--red);color:var(--red);font-weight:600}
.row button:hover{background:none}
.tw,.dot{width:24px;flex-shrink:0;text-align:center}
.tw{height:34px;color:var(--muted);line-height:1}
.tw:before{display:inline-block;content:"";width:6px;height:6px;transform:rotate(-45deg);border:solid currentColor;border-width:0 1.5px 1.5px 0;vertical-align:2px}
.tw[aria-expanded=true]:before{transform:rotate(45deg)}
.dot:before{display:inline-block;content:"";width:5px;height:5px;background:#9eabb9;border-radius:50%;vertical-align:3px}
.label{flex:1;padding:6px 8px 6px 1px;line-height:1.5;display:flex;gap:7px;align-items:center;min-width:0;overflow-wrap:anywhere}
.label span:last-child{flex:1}
.label b{font-weight:500;color:var(--accent);font-size:12px;white-space:nowrap}
.label em{font-style:normal;margin-left:auto;font-size:12px;color:var(--muted);white-space:nowrap;font-weight:400}
.group .label{font-weight:650}
.track .label b{border-left:3px solid var(--accent);padding-left:6px}
.path{padding:13px 24px;border-bottom:1px solid var(--edge);display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.path button{font-size:13px}
.path button:last-child{color:var(--ink);font-weight:600}
#detail{padding:20px 26px 30px;overflow-wrap:anywhere}
.sub{margin:6px 0 12px;color:var(--muted)}
.tline{overflow:auto;border:1px solid var(--edge);border-radius:7px;padding:10px 12px;margin-top:10px}
.lane{display:grid;grid-template-columns:100px repeat(var(--cols),minmax(43px,1fr));align-items:center;min-height:46px;min-width:calc(100px + var(--cols) * 43px);position:relative;background:linear-gradient(var(--edge),var(--edge)) 100px center / calc(100% - 100px) 1px no-repeat}
.lane:first-child{min-height:25px;background:none;color:var(--muted);font-size:12px;text-align:center}
.lane:first-child :first-child{text-align:left}
.lane strong{font-size:13px;font-weight:600;color:var(--accent)}
.point{background:var(--accent);color:white;border:1.5px solid var(--accent);border-radius:6px;min-width:30px;min-height:29px;font-size:13px;text-align:center;justify-self:center;padding:1px 4px}
.point.check{color:var(--accent);background:white;border-style:dashed}
.point:hover{background:#fff;color:var(--accent);box-shadow:0 0 0 3px #ddd}
.legend{font-size:12px;color:var(--muted);margin-top:8px}
.entry{border-bottom:1px solid #e6eaf0;width:100%;padding:10px 4px;gap:14px}
.entry span:nth-child(2){flex:1}
.entry small{white-space:normal;text-align:right}
.entry:after{content:"›";color:var(--muted);font-size:18px}
.number{color:var(--accent,var(--muted));min-width:42px;font-weight:600}
dl{margin:9px 0 12px;display:grid;grid-template-columns:minmax(90px,22%) 1fr;border-top:1px solid var(--edge)}
dt,dd{margin:0;padding:8px;border-bottom:1px solid #e5e8ec}
dt{background:var(--tint);color:var(--muted)}
.chips{flex-wrap:wrap;gap:7px}
.chips button:not(.point){padding:5px 9px;border-radius:5px;border:1px solid var(--edge);font-size:13px;color:var(--accent,var(--ink))}
.chips button:hover{border-color:currentColor}
details{margin:16px 0 0}
summary{cursor:pointer;padding:6px 0}
pre{background:var(--tint);padding:14px;border-radius:6px;white-space:pre-wrap;overflow-wrap:anywhere;font-size:12px;max-height:440px;overflow:auto}
.note{background:var(--tint);padding:10px 14px;border-left:3px solid var(--accent,var(--red));margin:12px 0}
#back:disabled{visibility:hidden}
@media(max-width:940px){main{grid-template-columns:1fr;height:auto;gap:12px}nav{max-height:48vh}article{overflow:visible}.brand{display:none}#detail{padding:16px}.path{padding:10px 16px}.bar{min-height:60px}h2{font-size:19px}.label{padding-block:8px}.entry{gap:5px}.entry small{max-width:38%}:root{--step:16px}}
@media(max-width:520px){.wrap{width:96%}.tools{gap:6px}h1{font-size:19px}#tree{padding-inline:6px}.bar{padding-inline:5px}.tools button{font-size:12px}dl{grid-template-columns:94px 1fr}.head{padding:9px}}
.axes,.flow{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:20px;margin:16px 0}
.axis{border:1px solid var(--edge);border-radius:7px;padding:10px;position:relative}
.axisname{font-weight:650;font-size:15px}
.options{display:grid;gap:5px;margin-top:9px}
.options button{border-radius:4px;background:var(--tint);font-size:13px;padding:6px 7px}
.options button[aria-pressed=true]{color:var(--red);background:#fff0ef;box-shadow:inset 3px 0 var(--red);font-weight:600}
.axis:not(:last-child):after,.flow>div:not(:last-child):after{position:absolute;content:'×';color:var(--muted);font-size:17px;right:-17px;top:44%}
.flow>div{position:relative;color:var(--muted);font-size:13px}
.flow>div:not(:last-child):after{content:'→';top:15%}
.flow b{display:block;font-size:22px;color:var(--ink)}
.result{border-left:3px solid var(--red);background:#fafbfc;padding:11px 14px}
.result p{margin:5px 0}
.result .entry{border-top:1px solid var(--edge);border-bottom:0;padding-bottom:0;margin-top:6px}
@media(max-width:1150px){.axes{grid-template-columns:repeat(2,1fr);gap:10px}.axis:not(:last-child):after{display:none}.options{display:flex;flex-wrap:wrap}.tools{flex-wrap:wrap}}
@media(max-width:520px){.axis{padding:7px}.flow{gap:6px}.flow>div:not(:last-child):after{display:none}}
.lesson{margin:20px 0 15px}
.stem{display:inline-flex;align-items:center;background:var(--ink);color:white;border-radius:6px;padding:7px 14px;gap:18px;font-size:16px}
.stem strong{font-size:13px;font-weight:400;border-left:1px solid #87929e;padding-left:15px}
.fork{padding-left:44px}
.twig{position:relative;padding:14px 0 12px;display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.twig:before,.twig:after{content:"";position:absolute;left:-26px;top:0;height:100%;border-left:1.5px solid #94a2b3}
.twig:after{height:50%;width:20px;border-bottom:1.5px solid #94a2b3;border-radius:0 0 0 6px}
.twig:last-child:before{display:none}
.twig.extra{padding-left:20px;background:var(--tint)}
.topic{min-width:148px;display:grid}
.pick{display:flex;align-items:center;gap:6px;flex-wrap:wrap}
.pick label{cursor:pointer;display:inline-flex;align-items:center;gap:6px;border:1px solid var(--edge);border-radius:6px;padding:6px 10px}
.pick label:has(:checked){color:var(--red);font-weight:600;border-color:#d39197;background:#fff3f3}
.pick label:has(:disabled){cursor:default}
.pick input{accent-color:var(--red);margin:0}
.rulebox{margin:14px 0}
.rulebox>.pick{margin:12px 0}
.linepick{display:flex;align-items:baseline;gap:10px;padding:12px 0;border-bottom:1px solid var(--edge);flex-wrap:wrap}
.linepick button{min-width:130px;font-weight:600}
.linepick .pick{flex:1 1 270px}
.linepick .pick label{padding:4px 7px;font-size:13px}
@media(max-width:500px){.fork{padding-left:30px}.twig:before,.twig:after{left:-18px}.twig:after{width:13px}.pick label{font-size:13px;padding:6px}}
.dates{display:flex;align-items:center;flex-wrap:wrap;gap:8px}
.dates button,[data-reset]{background:white;border:1px solid #cfd6df;padding:5px 10px;border-radius:6px}
.dates button[aria-pressed=true],.tools button[aria-current="page"]{color:white;background:var(--red);border-color:var(--red)}
.dates button:hover{border-color:var(--red)}
.localtools{display:flex;gap:14px;flex-wrap:wrap;padding:10px 24px 0}.localtools:has(:only-child){display:none}
.localtools button{border-bottom:1px solid var(--edge);padding:4px 0;color:var(--muted)}
.localtools button[aria-current=page]{color:var(--red);border-color:currentColor;font-weight:600}
@media(max-width:480px){.tools{gap:5px}.tools button{padding:5px 8px}}
.groupbox{display:grid;grid-template-columns:108px 1fr;gap:7px;align-items:center}
.groupbox b{grid-row:1/span 3}
.groupbox .setting{grid-column:2;display:flex;gap:14px;align-items:center;flex-wrap:wrap}
.groupbox .setting span{width:102px}
.go,.warn button{background:var(--red);color:white;border-radius:6px;padding:8px 15px;margin:12px 0}
.go:hover,.warn button:hover{background:#87141d;color:white}
@media(max-width:750px){.groupbox{display:block}.groupbox .setting{gap:4px}}
.groupbox{border-top:1px solid var(--edge)}
#catalog details details{margin-left:10px;border-left:1px solid var(--edge);padding-left:7px;border-top:0}
#catalog details details summary,.leaf{font-size:13px;color:var(--muted);font-weight:400;padding:4px 0}
#catalog button,.pipeline .jump,.pipeline [data-go]:hover,.warn button{color:var(--red);font-weight:600}
#catalog button,#catalog small{margin-left:6px;font-size:12px}
.leaf{padding-left:18px}
.groupbox{padding:6px 0 11px}
.setting{margin-top:6px;color:var(--muted);font-size:13px}
.setting button{padding:3px 8px;color:var(--ink)}
.setting .dates{gap:5px;margin-top:3px}
.totals,.warn,.why{padding:9px 10px;background:#f0f5fa;border-radius:5px;font-size:13px}
.warn,.why{background:#fff2ef}
.warn p{margin:10px 0}
.candidate,.moment{display:flex;width:100%;gap:7px;align-items:baseline;padding:6px 0;font-size:13px}
.candidate{flex-wrap:wrap}
.candidate strong{color:#196948}
.moment small{min-width:42px}
.pipeline .jump{display:block;padding:5px 0}
.pipeline h3{margin:12px 0 5px}
.tools button:disabled{opacity:.45;cursor:default}
.session{display:flex;gap:10px;flex-wrap:wrap;align-items:center;padding:10px 0;border-bottom:1px solid var(--edge);font-size:13px}
.session b{width:100%}.session button{color:var(--red)}
.session select{font:inherit;background:white;border:1px solid #cad2db;border-radius:5px;padding:5px}
.flow-svg{width:100%;max-width:960px;height:auto;display:block;margin:10px auto 4px;border:1px solid var(--edge);border-radius:8px;background:#fff}
</style>
<header><div class="wrap bar"><div class="title"><h1>评测集建模</h1><span class="brand muted">核心网联接 Agent</span></div>
<div class="tools"><button id="combo">静态建模</button><button id="home">动态建模</button></div></div></header>

<main class="wrap">
<nav aria-label="样本结构"><div class="head"><strong>建模结构</strong><div><button id="expand">全部展开</button><button id="fold">收起分支</button></div></div><div id="tree"></div></nav>
<article><div class="path" id="path"></div><div class="localtools" id="localtools"></div><div id="detail" aria-live="polite"></div></article>
</main>
<script type="application/json" id="payload">__PAYLOAD__</script>
<script>
"use strict";
let {sample:s,digest,names,cases,factors,sessions}=JSON.parse(document.getElementById('payload').textContent);
let story=s.stage1_storyline,axis=story.时间轴,tracks=s.stage2_history_tracks,events=s.stage4_history_events,truth=s.stage4_memory_truth,sel=s.stage3_matching_selection,v=s.validation;
let {memory_state_checks:checks,independent_requests:ind,cross_session_requests:cross}=s.eval_samples,reqs=ind.concat(cross);
const $=id=>document.getElementById(id),esc=x=>String(x??'').replace(/[&<>"']/g,a=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[a]));
const pretty=x=>typeof x==='object'?JSON.stringify(x):String(x??'');
const link=(id,text,cls='')=>'<button class="'+cls+'" data-go="'+esc(id)+'">'+esc(text)+'</button>';
const dl=obj=>'<dl>'+Object.entries(obj).map(([k,x])=>'<dt>'+esc(k)+'</dt><dd>'+esc(pretty(x))+'</dd>').join('')+'</dl>';
const h=x=>'<h3>'+esc(x)+'</h3>', note=x=>'<div class="note">'+esc(x)+'</div>';
const json=x=>'<pre>'+esc(JSON.stringify(x,null,2))+'</pre>',more=(title,body)=>'<details><summary>'+esc(title)+'</summary>'+body+'</details>';
const color=role=>({'主线':'var(--main)','支线':'var(--side)','干扰线':'var(--noise)'}[role]||'var(--ink)');
const entry=(id,num,name,info='',role)=>'<button class="entry" data-go="'+esc(id)+'" style="--accent:'+color(role)+'"><span class="number">'+esc(num)+'</span><span>'+esc(name)+'</span><small>'+esc(info)+'</small></button>';
const seq=n=>events.find(e=>e.seq===n),transition=e=>truth.transitions.find(t=>t.seq===e.seq),evName=e=>{
 if(e.is_checkpoint)return e.event_type.replace('检查节点','检查');
 const param=e.business_scene.体验参数.目标配置.replace('分辨率 ','');
 if(e.is_noise)return e.event_type;
 if(e.event_type.includes('变更')||e.event_type.includes('修改'))return '改为 '+param;
 if(e.check_tasks.includes('M1_PERIODIC'))return '形成周期偏好 · '+param;
 if(e.check_tasks.includes('M1_POS_FREQ_HABIT'))return '高频达标 · '+param;
 if(transition(e).action==='达标提炼基线')return '形成偏好 · '+param;
 return '执行 · '+param;
};
const eventList=rows=>rows.map(e=>entry('e'+e.seq,'#'+e.seq,e.time_label+'　'+e.target_biz,transition(e).action,e.track_role)).join('');
const qid=r=>r.check_no?'c'+r.check_no:'q'+r.request_no;
const taskList=rows=>rows.map(r=>entry(qid(r),r.check_no?'查 '+r.check_no:'题 '+r.request_no,r.task_title,r.check_no?r.time_label:r.business_scene.业务对象.目标业务)).join('');
const decision=r=>sel.decisions.find(d=>d.id===r.task_id&&d.slot_no===(r.slot_no||0));
const byTrack=t=>events.filter(e=>e.track_id===t.track_id);
const title=(name,sub='')=>'<h2>'+esc(name)+'</h2><p class="sub">'+esc(sub)+'</p>';
function scene(b){
 return b.业务对象.业务对象列表.map(o=>dl({'业务与应用':o.目标业务,'场所':o.场景上下文,'保障时间':Object.values(b.保障时间).join(' · '),'体验参数':o.体验参数})).join('')+(b.业务对象.业务对象列表.length>1?note(b.跨要素组合关系):'');
}
function turn(x){return h(x.轮次+' · '+x.单轮交互行为)+dl(x.五槽位表达)+(x.说明?esc(x.说明):'')+(x.补充参数?note('补充参数　'+x.补充参数):'')}
function interaction(a){return !a?'':h(a.交互轮数+' · '+a.交互模式)+a.轮次明细.map(turn).join('')}
function snapshot(snap){
 return tracks.map(t=>{const a=snap[t.track_id];return a?more(t.role+' · '+a.目标业务+'　'+a.有效基线,dl(a)):''}).join('')
}
function lanes(){
 const days=[...new Set(events.map(e=>e.time_label))];
 if(!days.length)return note('本样本无历史事件，直接构建当前请求。');
 return '<div class="tline" style="--cols:'+days.length+'"><div class="lane"><span>距评测日</span>'+days.map(d=>'<span>'+esc(d)+'</span>').join('')+'</div>'+
 tracks.map(t=>'<div class="lane" style="--accent:'+color(t.role)+'"><strong>'+esc(t.template.app_cn)+'</strong>'+days.map(d=>'<div class="chips" style="justify-content:center">'+byTrack(t).filter(e=>e.time_label===d).map(e=>'<button class="point '+(e.is_checkpoint?'check':'')+'" aria-label="节点 '+e.seq+' '+esc(e.event_type)+'" data-go="e'+e.seq+'">'+e.seq+'</button>').join('')+'</div>').join('')+'</div>').join('')+'</div><p class="legend">实心为业务事件，虚线为状态检查。数字是节点序号，点击可查看详情。D 为评测日（'+esc(axis.参考日期)+'），同日事件上下对齐。</p>'
}
function editableSessions(){
 return events.filter(e=>e.interaction&&['主线自主选择执行','支线独立场景执行'].includes(e.event_type))
}
function sessionFields(e){
 const index=events.filter(x=>x.track_id===e.track_id&&x.event_type===e.event_type&&x.seq<=e.seq).length;
 const key=e.track_id+':'+index, config=s.history_sessions?.[key], a=e.interaction;
 const choose=(label,field,values,value)=>'<label>'+label+' <select data-session="'+key+'" data-seq="'+e.seq+'" data-field="'+field+'">'+Object.entries(values).map(([k,n])=>'<option value="'+k+'" '+(k===value?'selected':'')+'>'+n+'</option>').join('')+'</select></label>';
 return '<div class="session"><b>'+esc(e.track_role+' · '+e.time_label+' '+e.target_biz)+'</b>'+
 choose('交互',-1,{'I1.1':'单轮直接提出','I2.1':'双轮补充参数'},a.模式编码)+
 a.轮次明细.map((t,i)=>choose(t.轮次+'修饰',i,{'P4_000':'无','P4_004':'礼貌用语','P4_005':'近义替换'},config?.expressions[i].P4||'P4_000')).join('')+
 link('e'+e.seq,'查看本次会话 ›')+'</div>'
}
function sessionPanel(){
 if(!sessions||!editableSessions().length)return '';
 return h('按会话选择交互和表达')+editableSessions().map(sessionFields).join('')+'<small>仅列出有对话的自主办理事件。补参后配置相同，记忆状态保持不变。</small>'
}
function sortedText(x){
 if(Array.isArray(x))return '['+x.map(sortedText).join(', ')+']';
 if(x&&typeof x==='object')return '{'+Object.keys(x).sort().map(k=>JSON.stringify(k)+': '+sortedText(x[k])).join(', ')+'}';
 return JSON.stringify(x)
}
async function hashOf(x){
 const buf=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(sortedText(x)));
 return Array.from(new Uint8Array(buf),b=>b.toString(16).padStart(2,'0')).join('')
}
document.addEventListener('change',async ev=>{
 const {session,seq,field}=ev.target.dataset;if(!session)return;
 const event=events.find(e=>e.seq===Number(seq)),a=event.interaction;
 const mode=field==='-1'?ev.target.value:a.模式编码;
 const expressions=Array.from({length:mode==='I2.1'?2:1},(_,i)=>({P4:Number(field)===i?ev.target.value:s.history_sessions?.[session]?.expressions[i]?.P4||'P4_000'}));
 const template=sessions[[mode,expressions[0].P4,expressions[1]?.P4||'P4_000'].join('/')];
 s.history_sessions??={};s.history_sessions[session]={mode,expressions};
 event.interaction=structuredClone(template);
 const snapshot=s, version=++revision;
 const stamp=await hashOf({events,mem:truth.final_by_track});
 if(s!==snapshot||revision!==version)return;
 truth.deterministic_digest=stamp.slice(0,16);
 const next=await hashOf(s);
 if(s!==snapshot||revision!==version)return;
 digest=next;
 const scroll=document.querySelector('article').scrollTop;
 rebuild();select(current,false);document.querySelector('article').scrollTop=scroll;
});

let revision=0;
function overview(){
 return title('一段历史如何支撑评测任务',axis.规划跨度天数+' 天 · '+tracks.length+' 条业务线 · '+v.actual_history_events+' 个历史事件 · '+checks.length+' 项记忆检查 · '+reqs.length+' 道请求')+
 (example?note(['每'+example.values[5]+'一次，共 '+example.values[0],example.values[4],'主线 '+example.values[1],'支线 '+example.values[6]].join(' · ')):'')+
 more('展开规则与任务选取','<p>① 从空记忆出发，检查周期、跨度及变更条件。</p><p>② 按业务线匹配任务，在历史和请求容量内选取可共用证据的任务。</p><p>③ 分别排主线和支线，插入干扰事件和变更节点，按时间更新记忆。</p><p>④ 按选中的任务生成节点检查和评测请求，再核对历史依据。</p>'+ (example?candidates():''))+
 sessionPanel()+h('历史事件分布')+lanes()+h('沿业务线查看记忆变化')+
 tracks.map(t=>entry(t.track_id,t.role,t.business_scene.业务对象.目标业务,truth.final_by_track[t.track_id].有效基线==='空'?'未形成偏好':truth.final_by_track[t.track_id].有效基线,t.role)).join('')+
 h('从评测结果反查历史依据')+
 entry('checks',checks.length+' 项','记忆形成与更新','按历史节点核对状态')+
 entry('ind',ind.length+' 道','独立意图理解','无需历史信息')+
 entry('cross',cross.length+' 道','跨会话请求与对照',cross.filter(r=>r.requires_memory).length+' 道需历史补参')+
 h('规划与质检')+entry('select',sel.selected_ids.length+' 项','评测任务匹配与选取','查看成本和未选原因')+
 entry('qc',v.passed?'通过':'未通过','反向校验','复跑与容量核查')
}
function eventPage(e){
 const t=transition(e),after=t.snapshot[e.track_id],prev=truth.transitions.find(x=>x.seq===e.seq-1)?.snapshot[e.track_id];
 const used=checks.concat(reqs).filter(r=>decision(r)?.evidence_nodes.includes(e.seq)||r.check_node_seq===e.seq);
 return title('#'+e.seq+'　'+e.time_label+' · '+e.event_type,e.target_biz+'　/　'+e.channel)+note(e.summary)+
 h('记忆变化 · '+t.action)+dl({'自主选择次数':(prev?.累计自主次数??0)+' → '+after.累计自主次数,'有效基线':(prev?.有效基线||'空')+' → '+after.有效基线,'临时覆盖':(prev?.临时覆盖||'无')+' → '+after.临时覆盖})+
 (used.length?h('关联检查与请求')+taskList(used):'')+
 (e.is_checkpoint?'':h('场景任务')+scene(e.business_scene)+(e.interaction?interaction(e.interaction):note('仅网元单据，不构造对话和意图表达。')))+
 h('该时点的全部记忆')+snapshot(t.snapshot)+more('查看原始记录',json(e))
}
function taskPage(r){
 const d=decision(r),refs=d.evidence_nodes.map(seq),a=sel.slot_matches.find(x=>x.slot_no===d.slot_no);
 const check=!!r.check_no;
 let body=title(r.task_title,r.capability_branch+'　/　'+r.eval_scenario);
 body+=check?note(r.expected_state_summary)+entry('e'+r.check_node_seq,'#'+r.check_node_seq,'查看检查时点',r.time_label):note(r.retrieval_check)+scene(r.business_scene);
 body+=h('历史依据 · '+refs.length+' 条')+(refs.length?eventList(refs):'<p class="muted">无需引用历史事件。</p>');
 if(check)body+=h('预期记忆快照')+snapshot(r.expected_memory_snapshot);
 else body+=h('随请求核查检索')+dl({'需要历史补参':r.requires_memory?'是':'否','召回要求':r.retrieval_policy,'预期召回':r.expected_retrieval.join('、')||'无必选记录',...(r.expected_window?{'预期时段':r.expected_window.join(' – ')}:{}),...(r.expected_prewarm_minutes?{'预热分钟':r.expected_prewarm_minutes}:{})})+interaction(r.interaction);
 return body+(check?'':entry('bind'+r.request_no,'静态','查看本题四维取值','因子组合'))+more('任务匹配与选取依据',dl({'题量归属':d.track,'候选任务':a.feasible_ids.map(x=>names[x]||x).join('、'),'此前入选次数':d.prior_task_count,'新增历史事件':d.added_events})+(r.feature_dict?dl(r.feature_dict):''))+more('查看原始记录',json(r))
}
const nodes=new Map(),openSet=new Set(),historyStack=[];
function add(id,parent,name,render,{prefix='',count='',role='',type='',open=false}={}){
 const item={id,parent,name,render,prefix,count,role,type,children:[]};
 nodes.set(id,item);if(parent)nodes.get(parent).children.push(item);if(open)openSet.add(id);return item
}
function children(id,r){
 if(r.business_scene&&!r.is_checkpoint)add(id+'biz',id,'场景任务',()=>title('场景任务',r.business_scene.业务对象.目标业务)+scene(r.business_scene));
 const a=r.interaction;
 if(a){
  add(id+'talk',id,'交互过程',()=>title('交互过程',a.交互模式)+interaction(a),{count:a.交互轮数});
  a.轮次明细.forEach((x,i)=>{
   const tid=id+'t'+i;
   add(tid,id+'talk',x.轮次+' · '+x.单轮交互行为,()=>title('意图表达',r.business_scene.业务对象.目标业务)+turn(x),{count:'5 槽位'});
   for(const [k,value] of Object.entries(x.五槽位表达)){
    add(tid+k,tid,k,()=>title(k,x.轮次+' · '+x.单轮交互行为)+note(value)+turn(x),{count:value.split('（')[0].slice(0,8)})
   }
  })
 }
}
const axes=['故事线','场景任务','交互过程','意图表达'];

const scopes=['每个用户的历史整体','每个业务事件或请求','每次会话','每轮用户发言'];
const domain=(cases[0]?.values||[]).map((_,i)=>[...new Set(cases.map(x=>x.values[i]))]);
let example=cases.find(c=>c.current)||cases[0];
const taskName=k=>names[k]||k;
const stateOf=c=>!c.valid?'预检拒绝':c.decision?'任务入选':c.feasible.length?'未入选':'请求未匹配';
const selections=new Map(),factorIds=new Map();
function rule(d){
 if(!d.children.length)return '取值';
 if(d.kind==='组合')return '各项都看';
 if(d.kind==='可选')return '可不选';
 if(d.kind==='多选')return '选 '+d.min+'～'+d.max+' 项';
 return '只选一项'
}
function renderFactor(d,level,index,branches,leaves,id){
 return title(d.name,rule(d))+(d.why?note(d.why):'')+
 branches.map((c,i)=>entry(id+'-'+i,'分支',c.name,rule(c))).join('')+
 leaves.map((c,i)=>entry(id+'v'+i,'取值',c.name)).join('')+
 (cases.length?entry('static','返回','选择样本条件',''): '')
}
function factorNode(d,id,parent,level=0){
 const leaves=d.children.filter(c=>!c.children.length);
 const branches=d.children.filter(c=>c.children.length);
 const index=axes.indexOf(d.name);
 
 factorIds.set(d,id);
 add(id,parent,d.name,()=>renderFactor(d,level,index,branches,leaves,id),{count:rule(d)}).factor=d;
 branches.forEach((c,i)=>factorNode(c,id+'-'+i,id,level+1));
 leaves.forEach((c,i)=>{factorIds.set(c,id+'v'+i);add(id+'v'+i,id,c.name,()=>title(c.name,d.name+' · '+rule(d))+note(c.why||c.condition||'叶子取值')+entry(id,'上级',d.name,'查看其他取值'));});
}
const labels=['有效重复次数','主线应用','主线请求模式','信息呈现','偏好变化','重复间隔','支线应用'];
const groups=[[5,0,4],[1,6],[2],[3]];
const editable={'故事线/事件关系/周期粒度/固定周期/重复间隔':5,'故事线/事件关系/有效重复次数':0,'故事线/状态演进/偏好变化方式':4,'场景任务/业务与应用/意图生成体验保障/目标应用':1,'交互过程/单轮交互行为':2,'意图表达/信息呈现':3};
function controls(){
 return groups.map((list,i)=>'<div class="groupbox"><b>'+axes[i]+'</b>'+list.map(j=>'<div class="setting" id="setting'+j+'"><span>'+labels[j]+'</span><div class="dates">'+domain[j].map((x,k)=>'<button data-pick="'+j+'" data-value="'+k+'" aria-pressed="'+(x===example.values[j])+'">'+esc(x)+'</button>').join('')+'</div></div>').join('')+'</div>').join('')+
 '<small>干扰线固定为游戏短单。历史窗口 '+(example.values[5]==='月'?180:35)+' 天，初始记忆为空。请求模式仅作用于本次观察的主线请求。</small>'
}
function candidates(){
 const c=example;
 if(!c.valid)return '<div class="warn"><b>历史条件冲突</b><p>'+esc(c.reasons.join(' '))+'</p><button data-fix>保留 3 次，改为保持 →</button></div>';
 const matches=sel.slot_matches.slice().sort((a,b)=>Number(b.slot_no===c.slot)-Number(a.slot_no===c.slot));
 const count=new Set(matches.flatMap(m=>m.feasible_ids)).size;
 return '<p class="totals">可行 '+count+' 项 · 入选 '+new Set(sel.decisions.map(d=>d.id)).size+' 项</p><small>同一任务可以用于多个请求。下方按请求分别展示。</small>'+
 matches.map(m=>{
  const target=m.slot_no===c.slot;
  const label=target?'当前主线请求':m.slot_no?({independent_multi:'独立多业务请求',clarify_unseen:'依据不足时澄清',reuse_side:'支线偏好复用',reuse_main:'主线复用对照',override_main:'主线指定对照'}[m.slot_kind]||'其他请求 '+m.slot_no):'历史节点检查';
  const rows=m.feasible_ids.map(id=>{
   const hit=sel.decisions.find(d=>d.id===id&&d.slot_no===m.slot_no);
   const output=checks.concat(reqs).find(r=>r.task_id===id&&(r.slot_no||0)===m.slot_no);
   const reason=sel.rejected.find(d=>d.id===id&&d.slot_no===m.slot_no)?.reason;
   return '<div class="candidate">'+(hit?'<strong>入选</strong>':'<small>候选</small>')+(output?link(qid(output),taskName(id)):esc(taskName(id)))+(reason&&!hit?'<small>'+esc(reason)+'</small>':'')+'</div>'
  }).join('');
  return '<details '+(target||!m.slot_no?'open':'')+'><summary>'+label+' · '+m.feasible_ids.length+'</summary>'+(rows||'<small>没有匹配任务</small>')+(target?c.reasons.map(r=>'<p class="why">'+esc(r)+'</p>').join(''):'')+'</details>'
 }).join('')+link('select','查看容量和选取依据 →')
}
function switchPlan(c){
 example=c;
 $('home').disabled=!c.valid;
 if(c.valid){
  s=structuredClone(c.plan);digest=c.digest;
  story=s.stage1_storyline;axis=story.时间轴;tracks=s.stage2_history_tracks;events=s.stage4_history_events;truth=s.stage4_memory_truth;sel=s.stage3_matching_selection;v=s.validation;
  checks=s.eval_samples.memory_state_checks;ind=s.eval_samples.independent_requests;cross=s.eval_samples.cross_session_requests;reqs=ind.concat(cross);
 }
 historyStack.length=0;
 rebuild();
 select('static',false)
}
const buildFlowHtml=`<svg class="flow-svg" viewBox="0 0 920 850" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="静态到动态分层构建流程图">
<defs>
 <marker id="arr" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M0,1 L9,5 L0,9 z" fill="#596678"/></marker>
 <marker id="arrR" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M0,1 L9,5 L0,9 z" fill="#b01b27"/></marker>
</defs>
<style>
 .bx{fill:#fff;stroke:#c4cdd8;stroke-width:1.4}
 .bxR{fill:#fff5f5;stroke:#b01b27;stroke-width:1.7}
 .dm{fill:#fff5f5;stroke:#b01b27;stroke-width:1.6}
 .lp{fill:#f8fafc;stroke:#8fa4ba;stroke-width:1.4;stroke-dasharray:6 4}
 .lpR{fill:#fff9f9;stroke:#b01b27;stroke-width:1.5;stroke-dasharray:6 4}
 .t{font:13px "Segoe UI","Microsoft YaHei",sans-serif;fill:#19212b;text-anchor:middle}
 .tb{font:600 13.5px "Segoe UI","Microsoft YaHei",sans-serif;fill:#19212b;text-anchor:middle}
 .tr{font:600 13px "Segoe UI","Microsoft YaHei",sans-serif;fill:#b01b27;text-anchor:middle}
 .ts{font:12px "Segoe UI","Microsoft YaHei",sans-serif;fill:#596678;text-anchor:middle}
 .tsR{font:600 12px "Segoe UI","Microsoft YaHei",sans-serif;fill:#b01b27;text-anchor:middle}
 .ln{fill:none;stroke:#596678;stroke-width:1.4;marker-end:url(#arr)}
 .lnR{fill:none;stroke:#b01b27;stroke-width:1.5;marker-end:url(#arrR)}
</style>
<!-- 1. 静态采样与指纹查重 -->
<rect class="bxR" x="250" y="18" width="420" height="44" rx="8"/>
<text class="tr" x="460" y="38">按覆盖缺口采样静态四维组合 · 生成结构指纹</text>
<text class="ts" x="460" y="54">指纹已在账本且非变异模式 → 跳过重采</text>
<path class="ln" d="M460,62 L460,84"/>

<!-- 2. 阶段1 故事线骨架 -->
<rect class="bx" x="220" y="84" width="480" height="46" rx="8"/>
<text class="tb" x="460" y="104">阶段 1：故事线骨架（全局 1 次 · 初始记忆固定为空）</text>
<text class="ts" x="460" y="121">定历史范围 / 跨度 / 主·支·干扰线结构 / 周期粒度 / 演进轨迹</text>
<path class="ln" d="M460,130 L460,150"/>

<!-- 判断1：最低构建约束 -->
<polygon class="dm" points="460,150 585,180 460,210 335,180"/>
<text class="tr" x="460" y="184">满足跨度与重复最低约束？</text>
<path class="lnR" d="M335,180 L70,180 L70,40 L250,40"/>
<text class="tsR" x="195" y="173">否：直接拒绝，绝不静默放宽</text>
<path class="ln" d="M460,210 L460,232"/>
<text class="ts" x="476" y="225">是</text>

<!-- 判断2：历史范围是否为空 -->
<polygon class="dm" points="460,232 565,260 460,288 355,260"/>
<text class="tr" x="460" y="264">历史范围 = 空白？</text>
<path class="lnR" d="M565,260 L850,260 L850,602 L726,602"/>
<text class="tsR" x="715" y="252">是：记忆置空，直跳阶段 5</text>
<path class="ln" d="M460,288 L460,310"/>
<text class="ts" x="498" y="303">否（已有历史）</text>

<!-- 3. 阶段2 业务线循环 -->
<rect class="lp" x="155" y="310" width="610" height="58" rx="8"/>
<text class="tb" x="460" y="332">阶段 2 · 循环：遍历主线 / 支线 / 干扰线</text>
<text class="ts" x="460" y="352">各业务线独立绑定场景任务（大场景 / 应用 / 用途 / 参数）· 校验白名单与跨事件关系</text>
<path class="ln" d="M460,368 L460,390"/>

<!-- 4. 阶段3 任务匹配与组合 -->
<rect class="bxR" x="155" y="390" width="610" height="54" rx="8"/>
<text class="tr" x="460" y="411">阶段 3：评测任务匹配、同请求多任务组合与选取</text>
<text class="ts" x="460" y="431">任务映射表 + 容量上限 + 同历史复用 + 互斥约束 + 覆盖缺口（无可行任务则回退重采）</text>
<path class="ln" d="M460,444 L460,466"/>

<!-- 5. 阶段4 历史事件循环（含自然语言对话意图表达高亮） -->
<rect class="lpR" x="115" y="466" width="690" height="114" rx="8"/>
<text class="tr" x="460" y="486">阶段 4 · 循环：按时间顺序遍历历史事件 1..N（周期保真 + 穿插变更/异常/干扰）</text>
<rect class="bx" x="135" y="497" width="285" height="46" rx="6"/>
<text class="tb" x="277" y="516">① 仅网元单据事件</text>
<text class="ts" x="277" y="534">只生单据与运行结果（无交互、无表达）</text>
<rect class="bxR" x="440" y="497" width="345" height="46" rx="6"/>
<text class="tr" x="612" y="516">② 含自然语言对话 / 半结构化表单事件</text>
<text class="tsR" x="612" y="534">内循环（轮次 1..T）：单轮交互 → 五槽位意图表达与形态</text>
<text class="ts" x="460" y="566">确定性推演事件后标准记忆状态 · 关键节点直接产出【记忆形成与更新检查样本】</text>
<path class="ln" d="M460,580 L460,602"/>

<!-- 6. 阶段5 评测请求循环 -->
<rect class="lpR" x="155" y="602" width="570" height="84" rx="8"/>
<text class="tr" x="460" y="622">阶段 5 · 循环：构建评测请求 1..M（共享同一历史底座）</text>
<text class="t" x="460" y="643">按记忆需求形态分四路：无需记忆 ｜ 单类记忆 ｜ 多类记忆协同（缺一不可） ｜ 多类均衡配比</text>
<text class="tsR" x="460" y="665">内循环（轮次 1..T）取交互与五槽位表达 → 反向校验全部必要条件（不满足拦截修正）</text>
<path class="ln" d="M460,686 L460,708"/>

<!-- 判断3：三道质检 -->
<polygon class="dm" points="460,708 610,740 460,772 310,740"/>
<text class="tr" x="460" y="738">三道质检全部通过？</text>
<text class="ts" x="460" y="754">规则隔离 / 语义一致 / 多样性去重</text>
<path class="lnR" d="M310,740 L45,740 L45,40 L250,40"/>
<text class="tsR" x="175" y="732">否：记归因丢弃并重采</text>
<path class="ln" d="M460,772 L460,794"/>
<text class="ts" x="476" y="787">是</text>

<!-- 7. 落盘与闭环 -->
<rect class="bx" x="200" y="794" width="520" height="42" rx="8"/>
<text class="tb" x="460" y="814">落盘评测集（无真值输入 + 标准答案与检索分级真值）</text>
<text class="ts" x="460" y="829">更新因子组合账本与覆盖缺口 → 未达目标题量继续下一轮采样</text>
</svg>`;
function comboView(){
 return title('选择样本条件','先定故事线骨架，再按层级逐层展开业务线、评测任务、历史事件与评测请求。')+
 note('静态建模定义四维可选空间；动态构建并非四维一次平铺，而是按作用域逐层展开：故事线（全局 1 次）→ 各业务线场景任务（按线）→ 评测任务匹配与选取 → 历史事件排布（仅单据无交互，含自然语言对话/表单逐轮取交互与五槽位表达）与记忆推演 → 评测请求构建与三道质检。')+
 more('首次使用后，历史怎样积累？',dl({'开始时':'服务使用阶段与使用频率独立选择。首次使用更可能低频，整体上网活跃度另计。','首次申请':'优酷 17:30 至 19:00 实际运行，19:10 上报一张单据。','次日咨询':'可见上次会话和优酷单据。咨询本身保留为会话，不产生新单据。','再次使用':'哔哩哔哩 20:15 使用结束，20:16 上报。三次会话共留下五条记录。','同一会话有多个需求':'按实际运行的应用分别出单。两个应用都使用就有两张，只使用其中一个就有一张。'} )+'<small>示例取自第七批，运行结果已指定。下方离线演示不重放这条记录。</small>')+
 more('查看静态到动态的构建框图与作用域',dl({'故事线':'整个用户（全局 1 次，先搭骨架）','场景任务':'每条历史业务线各 1 次 + 每条评测请求各 1 次','交互过程':'每次含对话或表单的历史事件/评测请求各 1 次（纯单据 0 次）','意图表达':'历史会话与评测请求内每轮用户发言各 1 次（纯单据 0 次）'})+buildFlowHtml)+
 more('场景任务的范围','业务与应用、时间、任务/工具参数、业务约束共同描述每个任务。当前仅生成意图生成体验保障样本。算网助端(toC)、端网意图节能、网内意图仅供预览。目录有 10 类业务，看直播单列为用途，沿用视频指标。动态样本展示选定的体验参数，不代表完整开通参数。')+controls()+'<div>'+(example.valid?link('root','展开动态样本 →','go'):candidates())+
 '　<button data-reset>恢复默认</button></div>'+
 '<p class="legend">浏览器按所选条件读取预先计算的 432 组结果。变更条件会重置历史会话。</p>'
}
function binding(r){
 const slot=s.stage2_candidate_slots.find(x=>x.slot_no===r.slot_no),t=tracks.find(x=>x.track_id===slot.anchor_track_id);
 const f=r.feature_dict;
 const ref=example?.slot===r.slot_no?example:null;
 return title('请求 '+r.request_no+' · 四维组合',r.task_title)+(ref?'<button class="entry" data-replay="'+cases.indexOf(ref)+'">返回静态建模</button>':'')+
 h('故事线')+(t?entry(t.track_id,t.role,t.business_scene.业务对象.目标业务,t.repeats+' 次 · '+t.period):note('该请求不绑定历史业务线。'))+
 h('场景任务')+scene(r.business_scene)+h('交互过程')+dl({'交互轮数':r.interaction.交互轮数,'交互模式':r.interaction.交互模式,'逐轮行为':r.interaction.轮次明细.map(t=>t.单轮交互行为).join(' → ')})+
 h('意图表达')+r.interaction.轮次明细.map(turn).join('')+
 h('任务选取')+dl({'可选任务':sel.slot_matches.find(x=>x.slot_no===r.slot_no).feasible_ids.map(taskName).join('、'),'入选任务':r.task_title})+
 entry(qid(r),'追踪','查看实际请求与历史证据','动态样本')+more('查看请求匹配使用的全部字段',dl(f))
}
function rebuild(){
 nodes.clear();openSet.clear();factorIds.clear();
add('all',null,'评测集建模',()=>cases.length?comboView():overview(),{open:true,type:'group'});
add('static','all','静态建模',()=>cases.length?comboView():title('静态因子树','展开四个维度查看构成要素与取值。'),{type:'group',open:true,count:'4 个维度'});

axes.forEach((axis,i)=>factorNode(factors.find(x=>x.name===axis),'dim'+i,'static'));
if(!example||example.valid){
add('root','all','动态建模',overview,{open:true,type:'group',count:axis.规划跨度天数+' 天'});

add('story','root','历史故事线',()=>title('历史故事线','所有业务线从空记忆开始。')+lanes()+h('时间轴')+dl({'规划跨度':axis.规划跨度天数+' 天','评测日':axis.参考日期,'历史事件':v.actual_history_events,'状态检查点':events.length-v.actual_history_events})+h('事件关系')+dl(story.事件关系)+h('状态演进')+dl(story.状态演进)+h('偏好形成门槛')+dl(story.达标门槛),{open:true,type:'group',count:tracks.length+' 条业务线'});
for(const t of tracks){
 const evs=byTrack(t),n=evs.filter(e=>!e.is_checkpoint).length;
 add(t.track_id,'story',t.business_scene.业务对象.目标业务,()=>title(t.business_scene.业务对象.目标业务,t.role+' · '+t.purpose)+scene(t.business_scene)+h('历史事件与状态检查')+eventList(evs)+h('最终记忆')+dl(truth.final_by_track[t.track_id]),{type:'track',prefix:t.role,role:t.role,count:n+' 事件'+(evs.length>n?' · '+(evs.length-n)+' 检查':''),open:t.role==='主线'});
 for(const e of evs){
  const id='e'+e.seq;
  add(id,t.track_id,evName(e),()=>eventPage(e),{role:t.role,prefix:'#'+e.seq+' '+e.time_label,count:e.is_checkpoint?'检查点':e.channel==='仅网元单据'?'仅单据':e.channel.includes('双源')?'双源':'对话'});
  children(id,e);
  add(id+'snap',id,'记忆快照',()=>title('记忆快照',e.time_label+' · '+e.target_biz)+note(transition(e).delta_desc)+dl(transition(e).snapshot[e.track_id])+h('全部业务线')+snapshot(transition(e).snapshot));
 }
}
add('checks','root','记忆形成与更新',()=>title('记忆形成与更新','按历史节点检查，不占用请求容量。')+taskList(checks),{type:'group',count:checks.length+' 项'});
add('requests','root','当前评测请求',()=>title('当前评测请求','同一段历史可以支撑多道题。')+h('独立意图理解')+taskList(ind)+h('跨会话请求与对照')+taskList(cross),{type:'group',open:true,count:reqs.length+' 道'});
for(const [id,group,name] of [['checks',checks,'记忆检查'],['ind',ind,'独立意图理解'],['cross',cross,'跨会话请求与对照']]){
 if(id!=='checks')add(id,'requests',name,()=>title(name)+taskList(group),{count:group.length+' 道'});
 for(const r of group){
  const key=qid(r);
  add(key,id,r.task_title,()=>taskPage(r),{prefix:r.check_no?'查 '+r.check_no:'题 '+r.request_no});
  if(!r.check_no)add('bind'+r.request_no,key,'本题因子',()=>binding(r));
  children(key,r);
  const refs=decision(r).evidence_nodes.map(seq);
  if(refs.length)add(key+'refs',key,'历史依据',()=>title('历史依据',r.task_title)+eventList(refs),{count:refs.length+' 条'});
 }
}
add('select','root','任务选取与成本',()=>title('评测任务选取','组合筛选 → 证据匹配 → 容量与覆盖检查')+
 dl({'预算上限':s.capacity.events+' 条历史事件，'+s.capacity.requests+' 道请求','实排历史事件':v.actual_history_events,'需历史补参':(v.request_counts.依赖||0)+' / '+sel.quotas.依赖,'独立配额（含对照）':(v.request_counts.独立||0)+' / '+sel.quotas.独立,'求解提前截断':sel.search_truncated?'是':'否'})+
 note('各任务合计引用 '+sel.budget_ledger.standalone_events_sum+' 次，涉及 '+sel.budget_ledger.shared_evidence_events+' 个不同事件。')+
 h('已选任务与证据')+taskList(checks.concat(reqs))+h('未入选原因')+
 sel.rejected.map(x=>dl({'候选位置':x.slot_no,'任务':names[x.id]||x.id,'原因':x.reason})).join('')+more('候选匹配详情',json(sel.slot_matches)),{type:'group'});
add('qc','root','校验结果',()=>title('校验结果',v.passed?'本样本通过结构与证据校验。':'存在未通过的检查项。')+dl({'历史事件数':v.actual_history_events,'纯单据事件':v.ticket_only_events,'互斥冲突':v.mutex_violations,'请求缺额':v.shortage,'校验问题':v.errors.join('、')||'无','样本摘要 SHA-256':digest}),{count:v.passed?'通过':'未通过'});
add('timelinePage','story','全部节点时间轴',()=>title('全部节点时间轴','从最早的事件开始，按时间查看各业务线。')+lanes()+eventList(events));
add('json','root','完整 JSON',()=>title('完整 JSON',s.sample_id)+json(s));
}}
rebuild();
let current='static';
function draw(n){
 const branch=n.children.length>0,opened=openSet.has(n.id),id=esc(n.id);
 return '<li><div id="row-'+id+'" class="row '+n.type+'" style="--accent:'+color(n.role)+'"'+(current===n.id?' aria-current="true"':'')+'>'+
 (branch?'<button class="tw" data-toggle="'+id+'" aria-expanded="'+opened+'" aria-label="'+(opened?'收起':'展开')+esc(n.name)+'"></button>':'<span class="dot"></span>')+
 '<button class="label" data-node="'+id+'">'+(n.prefix?'<b>'+esc(n.prefix)+'</b>':'')+'<span>'+esc(n.name)+'</span>'+(n.count?'<em>'+esc(n.count)+'</em>':'')+'</button></div>'+
 (opened&&branch?'<ul>'+n.children.map(draw).join('')+'</ul>':'')+'</li>'
}
function tree(){ $('tree').innerHTML='<ul>'+draw(nodes.get($('home').hasAttribute('aria-current')?'root':'static'))+'</ul>' }
function markTab(id){
 for(const btn of document.querySelectorAll('.tools button')){
  if(btn.id===id)btn.setAttribute('aria-current','page');else btn.removeAttribute('aria-current')
 }
}
function select(id,push=true,fromTree=false){
 if(push&&id!==current)historyStack.push(current);
 current=id;
 const active=nodes.get(id),trail=[active];
 for(let n=active;n.parent;){n=nodes.get(n.parent);openSet.add(n.id);trail.unshift(n)}
 const dynamic=trail.some(n=>n.id==='root')||(id==='all'&&!cases.length);
 markTab(dynamic?'home':'combo');
 const tabs=dynamic?[['root','样本概览'],['timelinePage','事件时间轴'],['json','完整 JSON']]:[['static','选择样本条件']];
 $('localtools').innerHTML=tabs.map(([key,name])=>link(key,name)).join('');
 $('localtools').children[Math.max(0,tabs.findIndex(([key])=>key===id))].setAttribute('aria-current','page');
 if(fromTree&&active.children.length)openSet.add(id);
 tree();
 $('path').style.display=id==='static'||id==='root'?'none':'';
 $('path').innerHTML=(historyStack.length?'<button class="back" id="back">← 返回</button>':'')+trail.slice(1).map(n=>link(n.id,n.name)).join('<span>›</span>');
 $('detail').innerHTML=active.render();
 const article=document.querySelector('article'),nav=document.querySelector('nav'),row=$('row-'+id);
 article.scrollTop=0;
 const b=row.getBoundingClientRect(),c=nav.getBoundingClientRect();
 if(b.top<c.top+54||b.bottom>c.bottom)nav.scrollTop+=b.top-c.top-c.height/2;
 if(matchMedia('(max-width:940px)').matches&&push)article.scrollIntoView({block:'start'});
}
document.addEventListener('click',event=>{
 const b=event.target.closest('button');if(!b)return;
 const {toggle,node,go}=b.dataset;
 if(b.hasAttribute('data-reset')||b.hasAttribute('data-pick')||b.hasAttribute('data-fix')){
  const d=b.dataset;
  if(d.reset!==undefined){switchPlan(cases.find(c=>c.current));return}
  if(d.pick!==undefined||d.fix!==undefined){
   const idx=d.fix!==undefined?4:Number(d.pick);
   const values=example.values.slice();values[idx]=d.fix!==undefined?'保持':domain[idx][d.value];
   switchPlan(cases.find(c=>c.values.every((x,i)=>x===values[i])));
   $('setting'+idx).querySelector('[aria-pressed=true]').focus({preventScroll:true})
  }
  return
 }
 if(b.dataset.replay!==undefined){select('static',true,true);return}
 if(toggle){
  if(openSet.has(toggle))openSet.delete(toggle);else openSet.add(toggle);
  tree();$('row-'+toggle).querySelector('.tw').focus({preventScroll:true});return
 }
 if(node||go){select(node||go,true,true);if(node)$('row-'+node).querySelector('.label').focus({preventScroll:true});return}
 if(b.id==='back')select(historyStack.pop(),false);
 if(b.id==='expand'){for(const id of nodes.keys())openSet.add(id);tree()}
 if(b.id==='fold'){openSet.clear();select($('home').hasAttribute('aria-current')?'root':'static',true,true)}
 if(b.id==='home'){openSet.delete('static');select('root',true,true)}if(b.id==='combo'){openSet.delete('root');select('static',true,true)}

});
select('static',false);
</script></html>
