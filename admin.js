let listData=[],filterText=''
records=async()=>{
 clearUI();q=null;mode='admin'
 const data=await request('list')
 nav.innerHTML=btn('刷新','records()')+btn('导出全部到 E 盘','exportAll()','primary')
 listData=data.rows
 app.innerHTML='<div class="grid"><section class="panel"><h2>平板配对</h2><img width="225" alt="本场二维码" src="'+data.qr+'"><p>同一局域网扫码，每次重启请重新配对。</p><details><summary>地址与证书 SHA-256</summary><p style="overflow-wrap:anywhere">'+esc(data.url)+'<br>'+data.fingerprint+'</p></details></section><section class="panel"><h2>'+new Set(listData.map(r=>r[2])).size+' 人　'+listData.length+' 题　'+listData.reduce((n,r)=>n+r[5],0)+' 段标注</h2><input type=text id="query" placeholder="参与者、日期、题号或撤回码" oninput="renderList(this.value)"><div id="results"></div></section></div>'
 $('query').value=filterText
 renderList(filterText)
}
function renderList(v){
 filterText=v
 $('results').innerHTML=listData.map(([key,sid,user,num,time,n],i)=>[user,sid,num,time].join(' ').includes(v)?'<p><b>'+user+' · '+num+'</b>　'+time.replace('T',' ')+'<br>撤回码 '+sid+'　'+(n?n+' 段标注 ':'笔迹已收 · 待标注 ')+btn('回放','inspectRow('+i+')','soft')+btn('撤回整场','withdraw('+i+')')+'</p>':'').join('')||'<p>暂无匹配记录</p>'
}
async function exportAll(){alert('已保存至 '+(await request('export')).file)}
async function withdraw(i){
 const sid=listData[i][1]
 if(prompt('永久删除本场所有题目和当前导出包。请输入撤回码 '+sid)!==sid)return
 await request('remove',{sid});await records()
}
async function inspectRow(i){
 const d=await request('get',{id:listData[i][0]})
 rows=[{attempts:[d.attempt]}]
 audit(0)
 const range=app.querySelector('input[type=range]')
 range.oninput=()=>{
  head=Number(range.value)
  draw(head)
  $('pos').textContent=sec(head-q.start)
 }
 range.before(Object.assign(document.createElement('button'),{textContent:'播放 / 暂停',onclick:()=>{
  if(playing){cancelAnimationFrame(raf);playing=false;return}
  playing=true
  const origin=performance.now()-(head>=q.end?0:head-q.start)
  function step(){
   range.value=q.start+performance.now()-origin;range.oninput()
   if(head<q.end)raf=requestAnimationFrame(step);else playing=false
  }
  step()
 }}))
 app.querySelector('.panel').innerHTML='<h2>'+esc(d.user_id)+' · '+esc(q.question_id)+'</h2><p>授权单 '+esc(d.auth_id)+'　'+esc(q.result)+'</p>'+(q.status==='review'?'<p>笔迹已收 · 待标注</p>':'')+q.labels.map(x=>'<p><b>'+sec(x.start-q.start)+' – '+sec(x.end-q.start)+'　'+esc(x.state)+'</b><br>'+[x.reason,x.preference,x.confidence,x.behaviors,x.note].map(esc).join(' · ')+'</p>').join('')
 const views=d.attempt.actions.filter(e=>e.type==='formula_view')
 if(views.length){
  const note=document.createElement('p')
  note.textContent='查看公式 '+views.length+' 次 · 首次'+(views[0].before_writing?'在落笔前':'在书写中')
  app.querySelector('.panel').append(note)
 }
 if(d.attempt.formula_history?.length){
  const history=document.createElement('details')
  history.innerHTML='<summary>历史草稿（不作答案）</summary>'
  for(const item of d.attempt.formula_history){
   const line=document.createElement('p')
   line.textContent=[item.latex,...item.candidates].filter(Boolean).join(' · ')
   history.append(line)
  }
  app.querySelector('.panel').append(history)
 }
 if(d.attempt.formula_draft){
  const draft=d.attempt.formula_draft
  const panel=document.createElement('details')
  panel.className='fx-draft'
  const title=document.createElement('summary')
  title.textContent='未确认草稿 · '+draft.candidates.length+' 个候选（不作答案）'
  panel.append(title)
  for(const value of ['纠错内容：'+(draft.latex||'尚未填写'),...draft.candidates]){
   const row=document.createElement('p')
   row.textContent=value
   panel.append(row)
  }
  app.querySelector('.panel').append(panel)
 }
 if(d.attempt.formulas?.length){
  const list=document.createElement('section')
  list.className='fx-saved'
  list.textContent='已确认公式 · LaTeX'
  for(const entry of d.attempt.formulas){
   const row=document.createElement('p')
   row.textContent=(entry.source==='manual'?'手动修正':'候选确认')+' · '+entry.latex
   list.append(row)
  }
  app.querySelector('.panel').append(list)
 }
}
if(accessKey)records()
