let accessKey=location.hash.slice(1)
history.replaceState(null,'','/')
$('styles').remove()
document.title='墨迹寻思 · 研究采集'
err=()=>{$('error').textContent='操作未完成，请检查电脑服务和连接。'}
async function request(path,body={}){
 const res=await fetch('/'+path,{method:'POST',cache:'no-store',headers:{Authorization:'Bearer '+accessKey,'Content-Type':'application/json'},body:JSON.stringify(body),signal:AbortSignal.timeout?.(30000)})
 if(!res.ok)throw Error(String(res.status))
 return res.json()
}
document.addEventListener('focusin',e=>{
 if(e.target.matches('input,textarea')){e.target.autocomplete='off';e.target.spellcheck=false}
})
if(!accessKey)app.textContent='请重新打开电脑管理入口或扫描本场二维码。'
