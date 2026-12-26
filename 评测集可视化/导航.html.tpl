
<style>
body[data-panel] main, .report-frame[hidden]{display:none}
.report-frame{display:block;border:0;width:100%;height:calc(100dvh - var(--bar-height,78px))}
.localtools:has(#factorReport){display:flex}
@media(max-width:600px){.tools{flex-wrap:wrap}}
</style>
<script type="application/json" id="reports">__PANELS__</script>
<script>
(()=>{
 const pages=JSON.parse(document.querySelector('#reports').textContent);
 const tools=document.querySelector('.tools'), sub=document.querySelector('#localtools');
 const button=(id,text)=>Object.assign(document.createElement('button'),{id,textContent:text});
 const gate=button('gateReport','测试门禁'), factor=button('factorReport','因子组合实验');
 const sampling=button('samplingReport','组合调度与覆盖');
 const evidence=button('evidenceReport','因子取值论证');
 if(pages.evidence)tools.append(evidence);
 tools.append(sampling,gate);
 const frames={};
 const header=document.querySelector('header');
 new ResizeObserver(()=>document.body.style.setProperty('--bar-height',header.offsetHeight+'px')).observe(header);
 function close(){
   delete document.body.dataset.panel;
   Object.values(frames).forEach(frame=>frame.hidden=true);
   gate.removeAttribute('aria-current');
   sampling.removeAttribute('aria-current');
   evidence.removeAttribute('aria-current');
 }
 function open(key,label){
   close();
   document.body.dataset.panel=key;
   if(!frames[key]){
     const frame=document.createElement('iframe');
     frame.className='report-frame';
     frame.title=label;
     frame.srcdoc=pages[key];
     document.body.append(frame);
     frames[key]=frame;
   }
   frames[key].hidden=false;
   tools.querySelectorAll('button').forEach(b=>b.removeAttribute('aria-current'));
   ({gate,sampling,evidence,factors:document.querySelector('#combo')}[key]).setAttribute('aria-current','page');
   window.scrollTo(0,0);
 }
 function sync(){
   if(sub.querySelector('[data-go="static"]')&&!sub.contains(factor))sub.append(factor);
 }
 new MutationObserver(sync).observe(sub,{childList:true});
 sync();
 gate.onclick=()=>open('gate',gate.textContent);
 evidence.onclick=()=>open('evidence',evidence.textContent);
 sampling.onclick=()=>open('sampling',sampling.textContent);
 factor.onclick=()=>open('factors',factor.textContent);
 tools.addEventListener('click',e=>{
   if(e.target.matches('#home,#combo'))close();
 },true);
})();
</script>
