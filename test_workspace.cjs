const {chromium}=require('playwright-core')
const assert=require('node:assert/strict')
const bank=require('./calculus.json')
;(async()=>{
 const b=await chromium.launch({channel:'msedge',args:['--no-proxy-server']})
 try{
  for(const [width,height,id,layout] of [[390,844,'C60',2],[1024,768,'C18',3]]){
   const tab=await b.newPage({ignoreHTTPSErrors:true,hasTouch:true,viewport:{width,height}})
   tab.setDefaultTimeout(6000)
   let reminders=0
   tab.on('dialog',d=>{
    if(d.message().includes('还有公式未确认'))reminders++
    return d.accept()
   })
   const errors=[]
   tab.on('pageerror',e=>{console.log(e.message.slice(0,120));errors.push(e.message)})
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
   if(process.env.TEST_FORMULA==='1'){
    await p.click('#fx-open')
    const board=await p.locator('#fx-page').boundingBox()
    assert(board.width>100&&board.height>20)
    assert(await p.evaluate(()=>document.querySelector('.fx-dialog').scrollWidth<=document.querySelector('.fx-dialog').clientWidth+1))
    const drag=async(a,b)=>{
     for(let i=0;i<=5;i++){
      const k=a+(b-a)*i/5
      await client.send('Input.dispatchTouchEvent',{type:i?'touchMove':'touchStart',
       touchPoints:[{x:board.x+board.width*k,y:board.y+board.height*k}]})
     }
     await client.send('Input.dispatchTouchEvent',{type:'touchEnd',touchPoints:[]})
    }
    await drag(.03,.2)
    await p.click('#fx-run')
    assert.match(await p.innerText('#fx-status'),/没有笔迹/)
    await drag(.23,.83)
    const response=tab.waitForResponse(res=>res.url().endsWith('/formula'),{timeout:32000})
    await p.click('#fx-run')
    const res=await response
    assert.equal(res.status(),200)
    const result=await res.json()
    assert.equal(result.model,'mathwriting-extended')
    assert(result.candidates.length>0&&result.candidates.length<=4)
    await p.locator('#fx-list button').first().click()
    assert.equal(await p.inputValue('#fx-text'),result.candidates[0])
    assert(await p.locator('#fx-preview math').count())
    await p.click('#fx-save')
    await p.click('.fx-entry')
    assert.equal(await p.inputValue('#fx-text'),result.candidates[0])
    if(width===390){
     await p.click('#fx-advanced summary')
     await p.fill('#fx-text','x^{')
     assert(await p.isDisabled('#fx-save'))
     await p.fill('#fx-text','x^{2}+42')
     await p.click('#fx-save')
    }else await p.click('#fx-close')
    await p.click('#fx-open')
    await tab.route('**/formula',route=>route.fulfill({status:503,body:'{}'}))
    await p.click('#fx-run')
    await p.getByText(/识别暂不可用/).waitFor()
    await p.click('#fx-advanced summary')
    await p.fill('#fx-text','y=3')
    await p.click('#fx-save')
    assert.equal(await p.locator('.fx-entry').count(),2)
    await p.locator('.fx-entry').last().click()
    await p.click('#fx-delete')
    assert.equal(await p.locator('.fx-entry').count(),1)
    await tab.unroute('**/formula')
    const matrix='\\begin { m a t r i x } 1 3 \\sqrt { q } = \\int ( 3 x ^ { 2 } - 2 x + 1 ) d x \\\\ = x ^ { 3 } - x ^ { 2 } + x + C . \\end { m a t r i x }'
    await tab.route('**/formula',route=>route.fulfill({json:{model:result.model,candidates:[matrix,'x^2','y','\\badcommand{']}}))
    await p.click('#fx-open')
    await p.click('#fx-run')
    await p.locator('#fx-list button').first().waitFor()
    assert.equal(await p.locator('#fx-list math').count(),3)
    await p.locator('#fx-list button').first().click()
    assert(!(await p.isDisabled('#fx-save')))
    assert((await p.inputValue('#fx-text')).includes('\\begin{matrix}'))
    await p.click('#fx-clear')
    for(const key of ['x','平方','+','4','2']){
     await p.locator('#fx-keys').getByText(key,{exact:true}).click()
    }
    const value=await p.inputValue('#fx-text')
    console.log('Visual',value)
    assert(['x^2+42','x^{2}+42'].includes(value.replaceAll(' ','')))
    await p.locator('.fx-dialog .fx-sync').getByText('已自动保存到电脑 E 盘').waitFor()
    assert(await p.evaluate(()=>document.querySelector('.fx-dialog').scrollWidth<=document.querySelector('.fx-dialog').clientWidth+1))
    await p.click('#fx-close')
    await p.click('#fx-resume')
    assert.equal(await p.inputValue('#fx-text'),value)
    assert.equal(await p.locator('#fx-list button').count(),4)
    await p.click('#fx-advanced summary')
    await p.fill('#fx-text','x^{')
    await p.click('#fx-close')
    await p.locator('.fx-panel .fx-sync').getByText('已自动保存到电脑 E 盘').waitFor()
    console.log('FORMULA PASS',width,result.candidates.length)
   }
   for(const k of ['state','preference','confidence'])await p.selectOption('#'+k,{index:1})
   await p.locator('button[onclick="accept()"]').click()
   await p.getByText('已同步至电脑 E 盘').waitFor()
   if(process.env.TEST_FORMULA==='1'){
    assert.equal(reminders,1)
    const admin=await b.newPage()
    admin.setDefaultTimeout(5000)
    await admin.goto(process.env.MANAGER)
    await admin.getByText('回放',{exact:true}).first().click()
    const saved=await admin.innerText('.fx-saved')
    assert(saved.includes(width===390?'手动修正 · x^{2}+42':'候选确认'))
    assert.match(await admin.innerText('.fx-draft summary'),/4 个候选/)
    await admin.close()
   }
   await p.getByText('返回工作台',{exact:true}).click()
   await tab.waitForSelector('#bank_question')
   assert.equal(await tab.inputValue('#bank_question'),id)
   assert.deepEqual(errors,[])
   console.log('PASS',width,id)
   await tab.close()
  }
 }finally{await b.close()}
})().catch(e=>{console.error(e.message.slice(0,300));process.exitCode=1})
