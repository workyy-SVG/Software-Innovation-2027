window.pairKey=location.hash.slice(1)
history.replaceState(null,'','/')
$('hist').textContent='批量采集'
window.participant=null
$('exit').onclick=()=>{
 window.participant=null
 $('nickname').value=''
 show('gate')
}
function openLesson(which){
 if(!window.pairKey)return alert('请从电脑管理页重新扫码配对。')
 window.lessonMode=which
 show('lesson')
 $('lesson').srcdoc=source.replace('let variant=0,step=0,course=0',
   'let variant='+layout+',step=0,course='+current)
}
renderDesk()
if(!window.pairKey)$('gate').innerHTML='<p>请扫描电脑管理页的二维码进入。</p>'

window.endStudy=()=>{
 $('exit').click()
 $('lesson').srcdoc=''
}
