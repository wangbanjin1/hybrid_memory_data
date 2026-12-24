import fs from 'node:fs'
import {createRequire} from 'node:module'
import {pathToFileURL} from 'node:url'
import path from 'node:path'
const req=createRequire(path.join(process.env.USERPROFILE,'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/base.cjs'))
const {Workbook,SpreadsheetFile}=await import(pathToFileURL(req.resolve('@oai/artifact-tool')))
let data=JSON.parse(fs.readFileSync(0,'utf8'))
for(let [name,book] of Object.entries(data)){
 const wb=Workbook.create()
 for(let [key,rows] of Object.entries(book)){
 let s=wb.worksheets.add(key),n=rows.length,m=rows[0].length,col=j=>String.fromCharCode(65+j),end=col(m-1),rng=x=>s.getRange(x)
 s.showGridLines=false
 const all=rng('A1:'+end+(n+1))
 all.format.font={name:'Microsoft YaHei',size:10,color:'#18334A'}
 all.format.wrapText=true;all.format.verticalAlignment='center'
 let width=x=>[...String(x)].reduce((s,c)=>s+(c.charCodeAt(0)>255?15:8),0)
 let w=rows[0].map((_,j)=>Math.min(380,Math.max(100,...rows.map(row=>width(row[j])+32))))
 w[0]=Math.max(w[0],150)
 for(let j=0;j<m;j++)rng(col(j)+'1:'+col(j)+(n+1)).format.columnWidthPx=w[j]
 let title=rng('A1:'+end+1);title.merge();rng('A1').values=[[name+'   /   '+key]]
 title.format.fill='#113647';title.format.font={bold:true,size:14,color:'#FFFFFF'};title.format.rowHeightPx=46
 rng('A2:'+end+(n+1)).values=rows
 const h=rng('A2:'+end+2);h.format.fill='#107574';h.format.font={bold:true,color:'#FFFFFF'};h.format.rowHeightPx=48
 for(let j=1;j<n;j++){
 let i=j+2,x=rng('A'+i+':'+end+i)
 x.format.rowHeightPx=Math.max(31,Math.max(...rows[j].map((v,z)=>Math.ceil(width(v)/(w[z]-24))))*23+13)
 if(j%2===0)x.format.fill='#EDF5F6'
 if(rows[j].includes('尚未命中')||rows[j].includes('待审核'))x.format.fill='#FFF2D9'
 }
 s.freezePanes.freezeRows(2)
 }
 wb.recalculate()
 const tmp=path.resolve(name+'.xlsx')
 await (await SpreadsheetFile.exportXlsx(wb)).save(tmp)
 console.log(name)
}

