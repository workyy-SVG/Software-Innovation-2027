save=async()=>{s.last=now();dirty=false}
let repair=false,pending=false,sending=false,ink=null,busy=false
const back=()=>parent.postMessage('back-to-styles',parent.location.origin)
const batch=parent.lessonMode===2
function deskProblem(){
 const id=parent.lessonMode===0?parent.quickIds[course]:parent.selectedId
 return calculus.find(item=>item.id===id)
}
function startSingle(){
 const item=deskProblem()
 selectedProblemsForSession=[item]
 const meta=parent.participant
 if(!meta)return home()
 zero=performance.now()
 s={...meta,session_id:id(),created:new Date().toISOString(),consent:true,audio_allowed:false,
    group:themes[variant],entry:'workspace',questions:[item.id+' · '+item.module+'　'+item.prompt],
    attempts:[],status:'采集中',version:'2.0',viewport:[innerWidth,innerHeight],dpr:devicePixelRatio}
 next()

}
demoStart=startSingle
home=()=>{
 oldHome()
 episode=pen=null
 nav.innerHTML=btn('← 工作台','back()')+btn('编号说明','explain()')
 $('audio').parentElement.nextElementSibling.textContent='仅用匿名代号。提交后自动同步笔迹，完成回顾后同步标注。'
 $('audio').checked=false
 $('audio').disabled=true
 $('audio').parentElement.hidden=true
 if(batch){parent.participant=null;setupBank();return}
 app.querySelector('aside').remove()
 const panel=app.querySelector('.panel')
 panel.parentElement.style.cssText='display:block;max-width:680px;margin:4vh auto'
 panel.querySelector('h2').textContent=deskProblem().id+' · '+deskProblem().topic+' · '+themes[variant]
 $('group').parentElement.hidden=true
 $('group').disabled=true
 const button=panel.querySelector('button.primary')
 button.textContent='确认并开始手写'
 button.onclick=()=>{
  const user_id=$('uid').value.trim(),auth_id=$('auth').value.trim()
  if(![user_id,auth_id].every(v=>/^[a-zA-Z0-9_-]{1,24}$/.test(v))||!$('ok').checked)
   return alert('请填写匿名编号和授权单编号，并确认知情同意。')
  parent.participant={user_id,auth_id,penOnly:$('pen').selectedIndex===1,hand:$('hand').value}
  startSingle()
 }
}
// Selections are drafts until accept() confirms each clip.
function showLabelProgress(){
 if(ink||mode!=='review')return
 const count=q.labels.filter(x=>x.done).length
 badge.textContent='笔迹已存 E 盘 · 标注未同步（已确认 '+count+'/'+q.labels.length+' 段） · 撤回码 '+s.session_id
}
const renderReview=review
review=function(i){
 renderReview(i)
 formulaPanel()
 showLabelProgress()
 $('form').addEventListener('input',showLabelProgress)
 const button=app.querySelector('button[onclick="accept()"]')
 const remaining=q.labels.filter((clip,j)=>j!==i&&!clip.done).length
 button.textContent=remaining?'保存本段并继续（另有 '+remaining+' 段待保存）':'保存并同步全部标注到电脑'
 button.onclick=()=>{
  if(!q.labels.some((clip,j)=>j!==i&&!clip.done)&&q.formula_draft){
   if(!confirm('还有公式未确认。点「取消」返回纠错，点「确定」将它作为未确认草稿随标注提交。')){
    $('fx-resume').click()
    return
   }
  }
  accept()
 }
 const help=document.createElement('p')
 help.textContent='选择选项后请点击下方按钮。全部片段保存后自动同步，看到“已同步至电脑 E 盘”再退出。'
 help.style.cssText='font-size:14px;color:#325b53;line-height:1.5'
 button.before(help)
}
function payload(attempt){
 const {attempts,questions,device,last,status,...meta}=s
 return {...meta,total:questions.length,attempt}
}
const badge=document.createElement('div')
badge.style.cssText='background:#e5f5ef;color:#144b42;text-align:center;font:14px/2 sans-serif'
document.querySelector('header').after(badge)
function startInkSync(){
 q.review_events=[]
 ink=JSON.parse(JSON.stringify(payload({...q,labels:[]})))
 sendInk()
}
async function sendInk(){
 if(!ink||busy||pending)return
 busy=true
 const snapshot=ink
 badge.textContent='正在同步笔迹，请保持页面打开'
 try{
  const ack=await request('submit',snapshot)
  if(ink!==snapshot||pending)return
  if(ack.saved!==snapshot.attempt.attempt_id)throw Error()
  ink=null
  flushFormula()
  showLabelProgress()
 }catch(e){
  if(ink===snapshot&&!pending)badge.textContent='笔迹尚未确认，正在重试 · 请勿关闭页面 '+e.message
 }finally{busy=false}
}
setInterval(sendInk,6000)
window.addEventListener('online',sendInk)

leave=()=>{if(confirm("返回工作台会丢失未同步内容，已同步笔迹仍保留。"))back()}
window.onbeforeunload=e=>{
 if(['writing','review','transition'].includes(mode)||pending){e.preventDefault();e.returnValue=''}
}
summary=()=>{
 ink=null;badge.textContent='';clearUI();mode='summary';pending=true;nav.innerHTML=''
 app.innerHTML='<section class="panel" style="margin:6vh auto;max-width:540px"><h2 id="sync">正在同步</h2><p>收到电脑确认前，请保持页面打开。</p>'+btn('重新同步','sendAnswer()','primary')+'</section>'
 sendAnswer()
}
async function sendAnswer(){
 if(!pending||sending)return
 sending=true
 try{
  const {attempts,questions}=s
  const ack=await request('submit',payload(q))
  if(ack.saved!==q.attempt_id)throw Error()
  pending=false
  attempts[attempts.length-1]=null
  q=episode=pen=null
  app.firstElementChild.innerHTML='<span class="tag">已同步至电脑 E 盘</span><h2>已完成 '+attempts.length+' / '+questions.length+' 题</h2><p>撤回码　'+s.session_id+'</p>'+(attempts.length<questions.length?btn('下一题','continueNext()','primary'):'')+btn('返回工作台','back()')+btn('结束采集','parent.endStudy()')
 }catch(e){
  $('sync').textContent=({'410':'该场已撤回','409':'记录冲突，请联系负责人','422':'数据校验失败，请联系负责人','413':'单题超过 32 MB','403':'配对已失效，请联系负责人'})[e.message]||'未收到确认，正在自动重试'
  if(e.message==='403'&&!repair){
   sync.insertAdjacentHTML('afterend','<button id=repair>更新配对地址</button>')
   repair.onclick=()=>{
    const url=prompt('输入电脑管理页显示的新地址，保持当前页面打开')
    if(url?.startsWith(location.origin+'/#')){accessKey=parent.pairKey=url.split('#')[1];sendAnswer()}
   }
  }
 }finally{sending=false}
}
window.addEventListener('online',sendAnswer)
setInterval(sendAnswer,6000)
document.body.dataset.theme=variant
if(accessKey){
 if(parent.lessonMode===0){
  nav.innerHTML=btn('← 工作台','back()')
  showExample()
 }else if(batch)home()
 else startSingle()
}
