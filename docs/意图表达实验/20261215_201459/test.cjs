const fs=require('fs'),vm=require('vm');
const src=fs.readFileSync(__dirname+'/结果/意图表达结果浏览.html','utf8').split('<script>')[1].split('</script>')[0];
class Element{constructor(){this.children=[];this.selectedIndex=0;this.value=''}append(e){this.children.push(e)}replaceChildren(){this.children=[]}}
const els={};const document={createElement:()=>new Element(),getElementById:id=>(els[id]??=new Element())};
vm.runInNewContext(src+`
console.log(el('total').textContent);
for(let i=0;i<5;i++){
 el('tabs').children[i].onclick();
 const table=el('rank').children[0];
 const tr=table.children[1], n=tr.children[1].textContent;
 tr.onclick(); if(filtered.length!==n)throw Error('filter '+i);
 console.log(tabs[i],table.children.length-1,selected,n);
}
el('clear').onclick();el('source').selectedIndex=2;el('source').onchange();el('search').value='MobileCS-0013';el('search').oninput();
console.log(filtered.length, el('count').textContent);
`,{document,console});
