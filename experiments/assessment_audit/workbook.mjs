import fs from 'node:fs/promises';
import assert from 'node:assert/strict';
import { Workbook,SpreadsheetFile,FileBlob } from '@oai/artifact-tool';
const root=process.argv[2] || 'experiments/assessment_audit';
const specs=JSON.parse(await fs.readFile(root+'/after/sheets.json','utf8'));
const wb=Workbook.create({defaultFont:"Microsoft YaHei"});
const colors=['#184569','#006A67','#424A79'];
for (const [i,[name,headers,widths,rows]] of specs.entries()){
 const s=wb.worksheets.add(name), w=headers.length, all=s.getRangeByIndexes(0,0,rows.length+1,w);
 const color=colors[i%3];
 all.values=[headers,...rows];
 let t=s.tables.add(all,true,'Validation'+String(i+1));t.style='TableStyleLight1';
 all.format.font={name:"Microsoft YaHei",size:10,color:"#182E44"};
 all.format.wrapText=true;all.format.verticalAlignment="center";
 widths.forEach((x,j)=>s.getCell(0,j).format.columnWidthPx=x);
 const head=s.getRangeByIndexes(0,0,1,w);
 head.format.fill=color;
 head.format.font={name:"Microsoft YaHei",size:10,color:"#FFFFFF",bold:true};
 head.format.horizontalAlignment='center';head.format.rowHeight=34;
 rows.forEach((r,j)=>{
   let b=s.getRangeByIndexes(j+1,0,1,w);
   b.format.fill=j%2?'#EFF4F8':'#FFFFFF';
   const lineCount=Math.max(...r.map((v,k)=>Math.ceil([...String(v)].reduce((size,c)=>size+(c.charCodeAt(0)>127?15:8.4),0)/(widths[k]-15))));
   b.format.rowHeight=Math.max(i===0?48:27,18*lineCount+9);
   let l=b.getCell(0,0);
   l.format.fill=j%2?'#DEEDF4':'#E7F1F6'; l.format.font.bold=true;
   if(i===0){b.getCell(0,1).format.font.bold=true;}
   if(i===6){
     for(const col of [1,2,3]){b.getCell(0,col).format.horizontalAlignment='center';}
     b.getCell(0,3).format.font.bold=true;
   }
   if((i===1 && r[4]==="待审核")||(i===10&&r[5]==='未观察到独立影响')||(i===8&&r[1]!==r[2]))b.getCell(0,0).format.fill='#FFE8C3';
   if((i===2&&r[1]==='合计')||(i===7&&r[1]===10000)){b.format.fill='#D9F1E8';b.format.font.bold=true;}
 });
 s.freezePanes.freezeRows(1);s.freezePanes.freezeColumns(1);
}
const target=root+'/评测规划验证结果.xlsx';
await (await SpreadsheetFile.exportXlsx(wb)).save(target);
const check=await SpreadsheetFile.importXlsx(await FileBlob.load(target));
for(const [i,[name,head,widths,rows]] of specs.entries()){
 const sheet=check.worksheets.getItem(name);
 const values=sheet.getRangeByIndexes(1,0,rows.length,head.length).values;
 for(let j=0;j<rows.length;j++)for(let k=0;k<head.length;k++)assert.equal(values[j][k]??'',rows[j][k]??'',name+' '+j+' '+k);
 if ([0,4,6,7].includes(i))await fs.writeFile(root+'/after/view'+i+'.png',new Uint8Array(await(await check.render({sheetName:name,range:['A1:D10','','','','A1:F5','','A1:E11','A1:J7'][i],scale:0.78})).arrayBuffer()));
}
console.log('Validated',specs.length,'tabs');
