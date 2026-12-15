const fs=require('fs'),vm=require('vm');
const src=fs.readFileSync(__dirname+'/结果/第三轮结果.html','utf8').split('<script>')[1].split('</script>')[0];
class Element{constructor(){this.children=[];this.selectedIndex=0;this.value=''}append(e){this.children.push(e)}replaceChildren(){this.children=[]}}
const els={};const document={createElement:()=>new Element(),getElementById:id=>(els[id]??=new Element())};
vm.runInNewContext(src+`
if(rows.length!==3000)throw Error('missing');
console.log(el('stats').textContent);
let n=0;for(let i=1;i<=5;i++){el('tabs').children[i].onclick();n+=rows.length}
if(n!==3000)throw Error('groups');
el('reset').onclick();el('q').value='MobileCS-0058';el('q').oninput();
console.log(rows.length,rows[0].m)
`,{document,console});
