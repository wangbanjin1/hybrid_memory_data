import {createRequire} from 'node:module'
import {pathToFileURL} from 'node:url'
import path from 'node:path'
import assert from 'node:assert/strict'
const req=createRequire(path.join(process.env.USERPROFILE,'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/base.cjs'))
const {chromium}=req('playwright')
const b=await chromium.launch({headless:true,channel:process.env.BROWSER_CHANNEL||'msedge'})
try{
const p=await b.newPage(),errors=[];p.on('pageerror',e=>errors.push(String(e)));p.setDefaultTimeout(4000)
await p.goto(pathToFileURL(path.resolve('因子组合实验/因子组合实验全景图.html')).href)
console.log(errors,await p.innerText('#cards'))
await p.click('#openAll');assert.equal(await p.locator('.row').count(),872)
assert.match(await p.innerText("body"),/服务使用阶段/)
assert.match(await p.innerText("body"),/方案采纳与运行/)
assert.match(await p.innerText("#cards"),/\/ 32/)
await p.fill('#q','空白');await p.getByRole('button',{name:'空白',exact:true}).click()
console.log(await p.innerText('#cards'))
await p.click('#reset');await p.selectOption('#h','5');await p.selectOption('#c','4')
console.log(await p.innerText('#effect'));await p.selectOption('#metric','三元')
await p.setViewportSize({width:390,height:830});console.log(await p.evaluate(()=>[document.body.scrollWidth,innerWidth]));assert.deepEqual(errors,[])
}finally{await b.close()}
