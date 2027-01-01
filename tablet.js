save=async()=>{s.last=now();dirty=false}
let pending=false,sending=false
home=()=>{
 oldHome()
 episode=pen=null
 nav.innerHTML=btn('编号说明','explain()')
 $('audio').parentElement.hidden=true
 $('audio').parentElement.style.display='none'
 $('audio').parentElement.nextElementSibling.textContent='只填匿名代号。每题完成标注后自动同步，确认前请勿刷新或关闭页面。'
}
leave=()=>{if(confirm('未同步的本题将丢失，已同步的题目仍保留。确认退出？'))home()}
window.onbeforeunload=e=>{
 if(['writing','review','transition'].includes(mode)||pending){e.preventDefault();e.returnValue=''}
}
summary=()=>{
 clearUI();mode='summary';pending=true;nav.innerHTML=''
 app.innerHTML='<section class="panel" style="margin:6vh auto;max-width:540px"><h2 id="sync">正在同步</h2><p>收到电脑确认前，请保持页面打开。</p>'+btn('重新同步','sendAnswer()','primary')+'</section>'
 sendAnswer()
}
async function sendAnswer(){
 if(!pending||sending)return
 sending=true
 try{
  const {attempts,questions,device,...meta}=s
  const ack=await request('submit',{...meta,total:questions.length,attempt:q})
  if(ack.saved!==q.attempt_id)throw Error()
  pending=false
  attempts[attempts.length-1]=null
  q=episode=pen=null
  app.firstElementChild.innerHTML='<span class="tag">已同步至电脑 E 盘</span><h2>已完成 '+attempts.length+' / '+questions.length+' 题</h2><p>撤回码　'+s.session_id+'</p>'+(attempts.length<questions.length?btn('下一题','continueNext()','primary'):'')+btn('结束采集','home()')
 }catch(e){
  $('sync').textContent=({'410':'该场已撤回','409':'记录冲突，请联系负责人','422':'数据校验失败，请联系负责人','413':'单题超过 32 MB','403':'配对已失效，请联系负责人'})[e.message]||'未收到确认，正在自动重试'
  if(e.message==='403'&&!repair){
   sync.insertAdjacentHTML('afterend','<button id=repair>更新配对地址</button>')
   repair.onclick=()=>{
    const url=prompt('输入电脑管理页显示的新地址，保持当前页面打开')
    if(url?.startsWith(location.origin+'/#')){accessKey=url.split('#')[1];sendAnswer()}
   }
  }
 }finally{sending=false}
}
window.addEventListener('online',sendAnswer)
setInterval(sendAnswer,6000)
if(accessKey)home()
