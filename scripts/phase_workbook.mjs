import {createRequire} from 'node:module'
import {pathToFileURL,fileURLToPath} from 'node:url'
import fs from 'node:fs/promises'
import path from 'node:path'
const req=createRequire(path.resolve(process.execPath,'../../package.json'))
const {Workbook,FileBlob,SpreadsheetFile}=await import(pathToFileURL(req.resolve('@oai/artifact-tool')))
const dir=process.argv[2] || "动态评测样本重构/联合审核/"
const data=JSON.parse(await fs.readFile(dir+"联合底表.json","utf8"))
const widths={
 任务证据核对:[275,425,200,320,105,105,85,350,660],
 逐请求复算:[80,85,90,95,310,100,135,320,170,130,120,115,245],
 接口对照:[130,110,315,340,360],
 批次复核:[90,90,90,80,100,100,100,100,100,120,130],
 因子作用域:[95,130,470,85,90,200,175,225,260,200,180],
 约束核对:[85,330,290,80,345,450,160,250],
 逐包复核:[90,85,90,100,110,110,140,100],
 任务能力:[300,145,410,85,105,95,100,85,580],
 画像观测:[100,115,100,100,90,110,115,125,135,210],
 画像依据:[155,405,105,245,260],
 旧门禁:[165,215,210,390,80,480,460]
}
const wb=Workbook.create()
for(const [i,[name,rows]] of Object.entries(data).entries()){
 const sh=wb.worksheets.add(name)
 const end=String.fromCharCode(64+rows[0].length)
 const addr="A1:"+end+rows.length
 const r=sh.getRange(addr)
 r.values=rows
 const table=sh.tables.add(addr,true,"Review"+i)
 table.style="TableStyleLight9"
 table.showFilterButton=true
 sh.freezePanes.freezeRows(1)
 r.format.font={name:"Helvetica Neue",size:10,color:"#153549"}
 r.format.verticalAlignment="center"
 r.format.wrapText=true
 widths[name].forEach((w,k)=>sh.getRangeByIndexes(0,k,rows.length,1).format.columnWidthPx=w)
 rows.forEach((row,j)=>{
   const lines=Math.max(...row.map((v,k)=>String(v??"").split("\n").reduce((s,l)=>s+Math.max(1,Math.ceil(l.length*14/(widths[name][k]-14))),0)))
   sh.getRangeByIndexes(j,0,1,row.length).format.rowHeight=j?Math.min(400,Math.max(24,lines*15+6)):34
 })
 const h=sh.getRange("A1:"+end+"1")
 h.format.fill="#D0ECE8"
 h.format.font={name:"Helvetica Neue",size:10,bold:true,color:"#104950"}
 h.format.horizontalAlignment="center"
}
wb.recalculate()
const file=dir+"因子作用域与画像映射总表.xlsx"
await (await SpreadsheetFile.exportXlsx(wb)).save(file)
const copy=await SpreadsheetFile.importXlsx(await FileBlob.load(file))
for(const [name,rows] of Object.entries(data)){
 const sh=copy.worksheets.getItem(name)
 if(sh.getRange("A1").values[0][0]!==rows[0][0]||String(sh.getRange("A"+rows.length).values[0][0])!==String(rows.at(-1)[0])) throw Error(name)
 const png=await copy.render({sheetName:name,range:"A1:C3",scale:0.75,format:"png"})
 await fs.writeFile(path.join(process.env.TEMP,name+".png"),new Uint8Array(await png.arrayBuffer()))
}
console.log(process.env.TEMP)
console.log((await copy.inspect({kind:"table",range:"批次复核!A1:C2",tableMaxRows:2,tableMaxCols:3,maxChars:350})).ndjson)
console.log((await copy.inspect({kind:"match",searchTerm:"#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A",options:{useRegex:true,maxResults:10}})).ndjson)
