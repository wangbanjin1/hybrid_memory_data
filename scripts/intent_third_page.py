from intent_third_results import *
def page(cases):
    data=[dict(k=x['id'],s=x['s'],t=x['text'],m=x['status'],merged=supplemented(x),a=[[a['label'],a['e'],a['type'],fname(a['n']) if a['n'] else a['g'],a['reason'],a['source']] for a in x['entries']]) for x in cases]
    html="""<!doctype html><html lang="zh"><meta charset="utf-8"><title>第三轮｜表达特征匹配</title>
<style>
body{margin:auto;background:#f5f5f3;color:#202422;font:15px/1.55 "Microsoft YaHei",sans-serif;max-width:1150px;padding:22px}header{border-top:4px solid #191919;padding:12px 0}h1,p{margin:5px 0}button,input,select{font:inherit;padding:7px 10px;margin:4px 6px 4px 0;border:1px solid #bbb;background:white;border-radius:4px;max-width:100%}button,select,summary{cursor:pointer}button.active,b{color:#a92020;border-color:#a92020}article{background:white;padding:16px;margin:15px 0;border:1px solid #ddd;overflow-wrap:anywhere}small,summary{color:#555}table{width:100%;border-collapse:collapse;margin:10px 0;text-align:left}td,th{border-bottom:1px solid #eee;padding:8px 6px;vertical-align:top}td:first-child{width:24%}td:nth-child(2){width:26%;padding-right:14px}td:nth-child(3){width:16%}td:nth-child(3),th.split{border-left:2px solid #9aa5b1;padding-left:14px}th{background:#f5f5f3}tr.grp th{font-size:13px;padding:6px 8px;border-bottom:1px solid #d0d7de}th.open-grp{background:#eef4fb;color:#1d3e6e}th.close-grp{background:#fdf2f2;color:#8c1d1d}#stats{font-size:16px}details{padding-top:4px}#q{width:330px}nav{margin:12px 0}
</style>
<header><h1>意图表达 · 第三轮</h1><p>请求有具体因子匹配且另有特征待核时，归为部分匹配。展开历史记录可查看补充证据。</p><p><small>阅读说明：每张特征表以中间竖线分隔——左侧两列为<b>开集自由提取</b>（不看字典，仅从原文总结），右侧两列为<b>闭集字典匹配</b>（拿左侧特征对照 34 父类 / 141 细粒度因子做映射）。</small></p>
<select id="scope"><option>加入历史复核</option><option>仅本轮独立提取</option></select><select id="src"></select><input type="search" id="q" placeholder="搜索原文、编号、父类或具体因子"><button id="reset">清除筛选</button><nav id="tabs"></nav>
<div id="stats"></div><small>匹配率按可判断的特征计算。父类匹配包含细粒度匹配，缺少证据的特征单列。所有结果均需结合原文核查。</small></header>
<main id="list"></main>
<script>
const data=DATA,el=id=>document.getElementById(id),add=(root,t,v='')=>{let n=document.createElement(t);n.textContent=v;root.append(n);return n};
for(let s of ['全部来源',...new Set(data.map(x=>x.s))])add(el('src'),'option',s);
let sel='全部请求',rows=[],offset=0;
function verdict(x){return el('scope').selectedIndex===1?x.m:x.merged}
function draw(){
 let q=el('q').value.trim().toLowerCase(),ss=el('src');
 let xs=data.filter(x=>(!ss.selectedIndex||x.s===ss.value)&&(!q||JSON.stringify(x).toLowerCase().includes(q)));
 el('tabs').replaceChildren();
 for(let name of ['全部请求','完全匹配','部分匹配','仅父类匹配','完全未匹配','无法判断']){
 let sub=name==='全部请求'?xs:xs.filter(x=>verdict(x)===name);
 let btn=add(el('tabs'),'button',name+' '+sub.length);
 if(sel===name){rows=sub;btn.className='active'}
 btn.onclick=()=>{sel=name;draw()}
 }
 let ts=rows.flatMap(x=>x.a.filter(a=>a[5]==='本轮独立提取').map(a=>a[2]));
 let n=t=>ts.filter(x=>x===t).length,f=n('细粒度因子匹配'),g=f+n('仅父类匹配'),d=g+n('完全未匹配'),pct=x=>d?(100*x/d).toFixed(2)+'%':'—';
 el('stats').textContent='独立提取可判断特征 '+d+' 项 · 父类匹配 '+pct(g)+' · 细粒度匹配 '+pct(f)+' · 无法判断 '+n('无法判断')+' 项';
 offset=0;el('list').replaceChildren();more()
}
function table(a,items){
 let t=add(a,'table'),grp=add(t,'tr');grp.className='grp';
 let g1=add(grp,'th','① 开集自由提取（不看字典 · 仅从原文总结）');g1.colSpan=2;g1.className='open-grp';
 let g2=add(grp,'th','② 闭集字典匹配（对照 34 父类 / 141 细粒度因子）');g2.colSpan=2;g2.className='close-grp split';
 let head=add(t,'tr');['表达特征','原文证据','匹配判断','父类 → 细粒度因子 / 说明'].forEach((h,i)=>{let th=add(head,'th',h);if(i===2)th.className='split'});
 for(let [l,e,m,d,r,s] of items){let tr=add(t,'tr');add(tr,'td',(s==='本轮独立提取'?'':s+' · ')+l);add(tr,'td',e);add(tr,'td',m);add(tr,'td',d||r||'待核查')}
}
function more(){
 let main=el('list');
 for(let x of rows.slice(offset,offset+20)){
 let a=add(main,'article');add(a,'b',verdict(x)+'  ');add(a,'small',x.k);add(a,'p',x.t);
 table(a,x.a.filter(t=>t[5]==='本轮独立提取'));
 let old=x.a.filter(t=>t[5]!=='本轮独立提取');if(old.length){let det=add(a,'details');add(det,'summary','查看历史复核 · '+old.length+' 项');table(det,old)}
 }
 offset+=20;if(offset<rows.length){let btn=add(main,'button','继续查看');btn.onclick=()=>{btn.remove();more()}}
}
el('scope').onchange=draw;el('src').onchange=draw;el('q').oninput=draw;el('reset').onclick=()=>{sel='全部请求';el('q').value='';el('scope').selectedIndex=0;el('src').selectedIndex=0;draw()};draw();
</script></html>"""
    (results/'第三轮结果.html').write_text(html.replace('data=DATA,','data='+json.dumps(data,ensure_ascii=False).replace('<',r'\u003c')+','),encoding='utf8')
