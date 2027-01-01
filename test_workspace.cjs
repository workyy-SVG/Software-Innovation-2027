const {chromium}=require('playwright-core')
const assert=require('node:assert/strict')
const bank=require('./calculus.json')
;(async()=>{
 const b=await chromium.launch({channel:'msedge',args:['--no-proxy-server']})
 try{
  for(const [width,height,id,layout] of [[390,844,'C60',2],[1024,768,'C18',3]]){
   const tab=await b.newPage({ignoreHTTPSErrors:true,hasTouch:true,viewport:{width,height}})
   tab.setDefaultTimeout(6000)
   tab.on('dialog',d=>d.accept())
   const errors=[]
   tab.on('pageerror',e=>errors.push(e.message))
   await tab.goto(process.env.PAIR)
   await tab.click('#guest')
   assert.equal(await tab.locator('#bank_question option').count(),60)
   for(const item of bank){
    await tab.selectOption('#bank_question',item.id)
    assert((await tab.locator('.feature small').innerText()).includes(item.id))
    if(!['C11','C25','C31'].includes(item.id))assert.equal(await tab.locator('.feature .math').innerText(),item.prompt)
    assert(await tab.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1))
   }
   const item=bank.find(x=>x.id===id)
   await tab.selectOption('#bank_module',item.module)
   assert.equal(await tab.locator('#bank_question option').count(),10)
   await tab.selectOption('#bank_difficulty',item.difficulty)
   await tab.selectOption('#bank_question',id)
   await tab.locator('.modes button').nth(layout).click()
   assert.equal(await tab.inputValue('#bank_question'),id)
   await tab.click('.go')
   const p=tab.frames().find(f=>f.parentFrame())
   await p.fill('#auth','SIMULATED')
   await p.check('#ok')
   await p.getByText('确认并开始手写').click()
   assert.equal(await p.locator('.prompt b').innerText(),item.prompt)
   await p.locator('#paper').scrollIntoViewIfNeeded()
   const box=await p.locator('#paper').boundingBox()
   const client=await tab.context().newCDPSession(tab)
   for(let i=0;i<12;i++){
    await client.send('Input.dispatchTouchEvent',{type:i?'touchMove':'touchStart',
     touchPoints:[{x:box.x+box.width/2+i*3,y:box.y+box.height/2+i*2}]})
   }
   await client.send('Input.dispatchTouchEvent',{type:'touchEnd',touchPoints:[]})
   await p.waitForFunction(()=>now()-q.start>3200)
   await p.getByText('完成回顾').click()
   await p.getByText(/笔迹已存 E 盘/).waitFor()
   for(const k of ['state','preference','confidence'])await p.selectOption('#'+k,{index:1})
   await p.locator('button[onclick="accept()"]').click()
   await p.getByText('已同步至电脑 E 盘').waitFor()
   await p.getByText('返回工作台',{exact:true}).click()
   await tab.waitForSelector('#bank_question')
   assert.equal(await tab.inputValue('#bank_question'),id)
   assert.deepEqual(errors,[])
   console.log('PASS',width,id)
   await tab.close()
  }
 }finally{await b.close()}
})().catch(e=>{console.error(e.message.slice(0,300));process.exitCode=1})
