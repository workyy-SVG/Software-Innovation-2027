// Drafts belong to the current answer. Only the newest acknowledged revision is shown as saved.
// Separate clock and sequence: never append post-submit actions to the writing stream.
function recordFormula(type,box,detail={}){
 const events=q.review_events
 events.push({seq:events.length+1,ms:Math.max(0,now()-q.end),type,box:[...box],...detail})
}
let fxTimer,fxBusy=false
const fxAcks=new WeakMap()
function fxProgress(){
 if(!q)return
 const saved=fxAcks.get(q)===q.formula_revision
 for(const el of document.querySelectorAll('.fx-sync'))
  el.textContent=!q.formula_revision?'':saved?'已自动保存到电脑 E 盘':'正在同步，请勿关闭页面'
}
function saveFormulaSoon(immediate=false){
 q.formula_revision=(q.formula_revision||0)+1
 q.formulas??=[]
 q.formula_history??=[]
 q.formula_draft??=null
 fxProgress()
 clearTimeout(fxTimer)
 fxTimer=setTimeout(flushFormula,immediate?0:350)
}
async function flushFormula(){
 if(fxBusy||ink||mode!=='review'||!q?.formula_revision||fxAcks.get(q)===q.formula_revision)return
 const current=q
 const {formula_revision,formulas,formula_draft}=current
 fxBusy=true
 try{
  const ack=await request('formula-draft',{session_id:s.session_id,attempt_id:current.attempt_id,
   progress:{formula_revision,formulas,formula_draft,formula_history:current.formula_history,review_events:current.review_events}})
  if(ack.saved!==current.attempt_id||ack.revision!==formula_revision)throw Error()
  fxAcks.set(current,formula_revision)
  if(q===current)fxProgress()
 }catch{
  if(q===current)for(const el of document.querySelectorAll('.fx-sync'))el.textContent='尚未同步，正在重试 · 请勿关闭页面'
 }finally{
  fxBusy=false
  if(q!==current||current.formula_revision!==formula_revision)flushFormula()
 }
}
setInterval(flushFormula,5000)
window.addEventListener('online',flushFormula)

function fixFormula(text){
 // Repair tokenized environment names without joining variables or changing case.
 return text.replace(/\\(begin|end)\s*\{([a-zA-Z\s*]+)\}/g,(raw,cmd,name)=>{
  const env=name.replace(/\s/g,'')
  return /^(?:[pbvBV]?matrix|aligned|array|cases|gathered|smallmatrix)$/.test(env)?'\\'+cmd+'{'+env+'}':raw
 }).trim()
}
function formulaPreview(target,latex){
 target.replaceChildren()
 const clean=fixFormula(latex)
 if(!clean||clean.includes('\\placeholder'))return false
 try{
  katex.render(clean,target,{output:'mathml',trust:false,throwOnError:true,maxExpand:200,maxSize:8})
  return true
 }catch{return false}
}

function archiveFormula(item){
 if(!item||(!item.latex.trim()&&!item.candidates.length))return
 const {latex,candidates,model,box}=item
 const snapshot={index:-1,latex,candidates,model,box}
 q.formula_history=[snapshot,...(q.formula_history||[]).filter(x=>JSON.stringify(x)!==JSON.stringify(snapshot))].slice(0,8)
}
function formulaPanel(){
 const host=document.createElement('div')
 host.className='fx-panel'
 $('seek').before(host)
 function refresh(){
  host.replaceChildren()
  const entries=q.formulas||[],draft=q.formula_draft
  const add=document.createElement('button')
  add.className='soft'
  add.id=draft?'fx-resume':'fx-open'
  add.textContent=draft?'继续纠错 · 待确认':entries.length?'＋ 再识别一条':'识别手写公式'
  add.disabled=!draft&&entries.length>=20
  add.onclick=()=>formulaEditor(draft?.index??-1,refresh)
  const note=document.createElement('small')
  note.textContent=entries.length?'已确认 '+entries.length+' 条':draft?'草稿未计入确认结果':'可选 · 框选一条公式，确认或纠错'
  const sync=document.createElement('small')
  sync.className='fx-sync'
  host.append(add,note,sync)
  if(q.formula_history?.length){
   const history=document.createElement('details')
   history.className='fx-history'
   history.innerHTML='<summary>找回历史草稿（'+q.formula_history.length+'）</summary>'
   for(const item of q.formula_history){
    const restore=document.createElement('button'),sample=document.createElement('span')
    if(!formulaPreview(sample,item.latex||item.candidates[0]))sample.textContent='未完成公式'
    restore.append(sample,'恢复为草稿')
    restore.disabled=entries.length>=20
    restore.onclick=()=>{
     recordFormula('restore',item.box,{position:q.formula_history.indexOf(item)+1})
     archiveFormula(q.formula_draft)
     q.formula_draft={...item}
     saveFormulaSoon(true);refresh()
     formulaEditor(-1,refresh)
    }
    history.append(restore)
   }
   host.append(history)
  }
  fxProgress()
  entries.forEach((item,i)=>{
   const row=document.createElement('button'),math=document.createElement('span')
   row.className='fx-entry'
   if(!formulaPreview(math,item.latex))math.textContent='公式 '+(i+1)
   row.append('✓ ',math,' 编辑')
   row.disabled=!!draft&&draft.index!==i
   row.onclick=()=>formulaEditor(i,refresh)
   host.append(row)
  })
 }
 refresh()
}

function formulaEditor(index,refresh){
 if(playing)seek(head)
 const previous=q.formulas?.[index],draft=q.formula_draft,initial=draft||previous
 const modal=document.createElement('dialog')
 modal.className='fx-dialog'
 modal.innerHTML='<div class="fx-title"><strong>确认手写公式</strong><button id="fx-close">收起</button></div>'+
  '<p>拖动框选一条公式，或直接识别整页。</p>'+
  '<div class="fx-stage"><canvas id="fx-page"></canvas><div id="fx-box"></div></div>'+
  '<div class="fx-tools"><button id="fx-all">选整页</button><button class="soft" id="fx-run">识别选区</button></div>'+
  '<div role="status" id="fx-status"></div><div id="fx-list"></div>'+
  '<div class="fx-title"><b>点按公式修改</b><button id="fx-clear">清空重写</button></div>'+
  '<math-field id="fx-field" aria-label="可视化公式编辑" math-virtual-keyboard-policy="manual"></math-field>'+
  '<div id="fx-keys"></div><details id="fx-advanced"><summary>高级输入 · LaTeX</summary>'+
  '<textarea aria-label="LaTeX" rows="2" id="fx-text" maxlength="1024" autocapitalize="off"></textarea></details>'+
  '<button id="fx-delete">移除</button><div id="fx-preview"></div><div class="fx-tools"><small class="fx-sync" role="status"></small>'+
  '<button id="fx-save" class="primary">确认公式</button></div>'
 document.body.append(modal)
 const page=$('fx-page'),rect=$('fx-box'),list=$('fx-list'),input=$('fx-text'),field=$('fx-field')
 const status=$('fx-status'),run=$('fx-run'),saveBtn=$('fx-save'),preview=$('fx-preview')
 const scale=Math.min(1,2400/Math.max(q.w,q.h))
 page.width=Math.round(q.w*scale);page.height=Math.round(q.h*scale)
 draw(Infinity,page,{z:1,x:0,y:0})
 const ctx=page.getContext('2d')
 let box=initial?.box||[0,0,1,1],choices=initial?.candidates||[],model=initial?.model||null
 let origin=null,revision=0,loading=false
 function showBox(){
  const [x,y,r,b]=box
  Object.assign(rect.style,{left:x*100+'%',top:y*100+'%',width:(r-x)*100+'%',height:(b-y)*100+'%'})
 }
 function update(){
  const value=input.value.trim()
  const ok=formulaPreview(preview,value)
  saveBtn.disabled=loading||!ok||box[2]<=box[0]||box[3]<=box[1]
  if(!ok)preview.textContent=value?'公式还不完整，可继续修改或清空重写。':'点选上方候选，或用按键输入公式'
  for(const [i,button] of Array.from(list.children).entries())
   button.setAttribute('aria-pressed',String(fixFormula(choices[i])===value))
  $('fx-delete').hidden=!previous&&!q.formula_draft
  $('fx-delete').textContent=q.formula_draft?'移入历史':'移除'
 }
 function remember(immediate=false){
  if(q.formula_draft?.latex && (!input.value.trim()||immediate))archiveFormula(q.formula_draft)
  q.formula_draft={index,box,latex:input.value,candidates:choices,model}
  saveFormulaSoon(immediate)
  update()
 }
 function setText(text){
  input.value=text
  try{field.setValue(fixFormula(text),{silenceNotifications:true})}
  catch{field.setValue('',{silenceNotifications:true})}
 }
 function populate(){
  list.replaceChildren()
  choices.forEach((v,i)=>{
   const button=document.createElement('button')
   button.setAttribute('aria-label','候选 '+(i+1))
   const span=document.createElement('span')
   if(!formulaPreview(span,v))span.textContent='格式不完整 · 点此修正'
   button.append(String(i+1),span)
   button.onclick=()=>{
    recordFormula('select',box,{rank:i+1})
    setText(fixFormula(v));remember(true)
    field.scrollIntoView({block:'start',behavior:'instant'})
   }
   list.append(button)
  })
  update()
 }
 function reset(next){
  revision++;box=next;status.textContent=''
  if(choices.length||input.value)status.textContent='选区已改变。重新识别可更新候选。'
  run.disabled=false;showBox()
 }
 function point(e){
  const r=page.getBoundingClientRect()
  return [(e.clientX-r.left)/r.width,(e.clientY-r.top)/r.height].map(n=>Math.max(0,Math.min(1,n)))
 }
 page.onpointerdown=e=>{
  if(!e.isPrimary)return
  page.setPointerCapture(e.pointerId)
  origin=point(e)
 }
 page.onpointermove=e=>{
  if(!origin||!e.isPrimary)return
  const [x,y]=point(e),[u,v]=origin
  if(Math.abs(x-u)<.01||Math.abs(y-v)<.01)return
  const next=[Math.min(u,x),Math.min(v,y),Math.max(u,x),Math.max(v,y)]
  if(origin.length===2){origin.push(true);reset(next)}
  else{box=next;showBox()}
 }
 page.onpointerup=page.onpointercancel=()=>{origin=null}
 $('fx-all').onclick=()=>reset([0,0,1,1])
 field.mathVirtualKeyboardPolicy='manual'
 field.menuItems=[]
 function readField(){
  const text=field.value
  if(text===input.value)return
  if(text.length>1024){setText(input.value);status.textContent='公式过长，请分段输入。';return}
  recordFormula('edit',box,{method:'visual'})
  input.value=text;remember()
 }
 field.addEventListener('input',readField)
 input.oninput=()=>{recordFormula('edit',box,{method:'advanced'});setText(input.value);remember()}
 $('fx-clear').onclick=()=>{recordFormula('edit',box,{method:'clear'});setText('');remember();field.focus()}
 function keys(group=0){
  const pad=$('fx-keys')
  pad.replaceChildren()
  const items=group===1?[...'abcdefghijklmnopqrstuvwxyzABCD']:
    group===2?[...'ABCDEFGHIJKLMNOPQRSTUVWXYZ', 'α','β','θ','λ','μ','ω','Δ','Σ','∂','±']:
    ['7','8','9','+','−','x','4','5','6','×','÷','y','1','2','3','(',')','C','0','.','=','π','∞','∫']
  const inserts={'α':'\\alpha','β':'\\beta','θ':'\\theta','λ':'\\lambda','μ':'\\mu','ω':'\\omega',
    'Δ':'\\Delta','Σ':'\\sum','∂':'\\partial','±':'\\pm','−':'-','×':'\\times','÷':'\\div','π':'\\pi','∞':'\\infty','∫':'\\int',
    '分数':'\\frac{#0}{#?}','平方':'^{2}','幂':'^{#?}','下标':'_{#?}','根号':'\\sqrt{#0}','极限':'\\lim_{#?}'}
  const commands={'←':'moveToPreviousChar','→':'moveToNextChar','退格':'deleteBackward','撤销':'undo'}
  for(const label of ['分数','平方','幂','下标','根号','极限',...items,'←','→','退格','撤销',['abc','ABC','123'][group],'下一格']){
   const key=document.createElement('button')
   key.textContent=label
   key.onpointerdown=e=>e.preventDefault()
   key.onclick=()=>{
    if(['abc','ABC','123'].includes(label))return keys((group+1)%3)
    field.focus()
    if(commands[label])field.executeCommand(commands[label])
    else if(label==='下一格')field.executeCommand('moveToNextPlaceholder')
    else field.insert(inserts[label]||label)
    readField()
   }
   pad.append(key)
  }
 }
 keys()
 $('fx-delete').onclick=()=>{
  if(q.formula_draft){
   if(!confirm('将草稿和候选移入历史？可在本题回顾页找回。'))return
   recordFormula('archive',box)
   archiveFormula(q.formula_draft)
   q.formula_draft=null
  }else{
   if(!confirm('移除这条已确认公式？可在历史草稿中找回。'))return
   recordFormula('remove',box)
   archiveFormula(q.formulas[index])
   q.formulas.splice(index,1)
  }
  saveFormulaSoon(true);modal.close()
 }
 $('fx-close').onclick=()=>modal.close()
 modal.oncancel=e=>{if(loading)e.preventDefault()}
 modal.onclose=()=>{revision++;modal.remove();refresh();flushFormula()}
 saveBtn.onclick=()=>{
  const latex=fixFormula(input.value)
  if(!formulaPreview(preview,latex))return
  const item={box,latex,candidates:choices,model,source:choices.map(fixFormula).includes(latex)?'candidate':'manual'}
  q.formulas??=[]
  recordFormula('confirm',box,{source:item.source,rank:choices.map(fixFormula).indexOf(latex)+1})
  if(previous){archiveFormula(previous);archiveFormula(q.formula_draft);q.formulas[index]=item}
  else q.formulas.push(item)
  q.formula_draft=null
  saveFormulaSoon(true);modal.close()
 }
 run.onclick=async()=>{
  if((choices.length||input.value)&&!confirm('重新识别将替换当前候选和编辑内容。继续吗？'))return
  const pixels=formulaPixels(ctx,box)
  if(!pixels){status.textContent='选区内没有笔迹，请重新框选。';return}
  const current=++revision
  loading=true
  for(const el of modal.querySelectorAll('button,textarea'))el.disabled=true
  field.readOnly=true;page.style.pointerEvents='none'
  status.textContent='正在电脑上识别，首次加载需要几秒…'
  try{
   const data=await request('formula',{pixels})
   if(current!==revision)return
   if(data.candidates.length){
    archiveFormula(q.formula_draft||previous)
    choices=data.candidates;model=data.model
    recordFormula('recognize',box,{model,candidates:[...choices]})
    setText('');remember(true);populate()
    status.textContent='候选已生成，请点选最接近的一项，再修改或确认。'
   }else{recordFormula('empty',box);saveFormulaSoon(true);status.textContent='没有可用候选，请重新框选或手动输入。'}
  }catch{
   if(current===revision){recordFormula('failed',box);saveFormulaSoon(true);status.textContent='识别暂不可用，可手动输入或稍后重试。'}
  }finally{
   loading=false
   for(const el of modal.querySelectorAll('button,textarea'))el.disabled=false
   field.readOnly=false;page.style.pointerEvents='';update()
  }
 }
 setText(initial?.latex||'')
 showBox();populate();modal.showModal();fxProgress()
}
function formulaPixels(ctx,box){
 const {width:w,height:h}=ctx.canvas
 const [x,y,r,b]=box.map((v,i)=>Math.round(v*(i%2?h:w)))
 if(r<=x||b<=y)return null
 const {data,width,height}=ctx.getImageData(x,y,r-x,b-y)
 let left=width,top=height,right=-1,bottom=-1
 for(let j=0;j<height;j++)for(let i=0;i<width;i++){
  if(data[4*(j*width+i)+3]<16)continue
  left=Math.min(left,i);top=Math.min(top,j);right=Math.max(right,i);bottom=Math.max(bottom,j)
 }
 if(right<left)return null
 const cw=right-left+1,ch=bottom-top+1,pad=Math.max(2,Math.round(ch*.08))
 const out=document.createElement('canvas')
 out.width=out.height=384
 const c=out.getContext('2d')
 c.fillStyle='white';c.fillRect(0,0,384,384)
 const sx=384/(cw+pad*2),sy=384/(ch+pad*2)
 c.imageSmoothingQuality='high'
 c.drawImage(ctx.canvas,x+left,y+top,cw,ch,pad*sx,pad*sy,cw*sx,ch*sy)
 const rgba=c.getImageData(0,0,384,384).data
 let raw=''
 for(let i=0;i<rgba.length;i+=4)raw+=String.fromCharCode(rgba[i])
 return btoa(raw)
}
