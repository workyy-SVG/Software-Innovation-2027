// The full final canvas is independent of the current replay position.
function formulaPanel(){
 const host=document.createElement('div')
 host.className='fx-panel'
 $('seek').before(host)
 function refresh(){
  host.replaceChildren()
  const entries=q.formulas||[]
  const add=document.createElement('button')
  add.className='soft'
  add.id='fx-open'
  add.textContent=entries.length?'＋ 再识别一条':'识别手写公式'
  add.disabled=entries.length>=20
  add.onclick=()=>formulaEditor(-1,refresh)
  const note=document.createElement('small')
  note.textContent=entries.length?'已确认 '+entries.length+' 条 · 随标注同步':'可选 · 框选一条公式，确认或纠错'
  host.append(add,note)
  entries.forEach((item,i)=>{
   const row=document.createElement('button')
   row.className='fx-entry'
   row.textContent='✓ '+item.latex+'　编辑'
   row.onclick=()=>formulaEditor(i,refresh)
   host.append(row)
  })
 }
 refresh()
}

function formulaPreview(target,latex){
 target.replaceChildren()
 if(!latex.trim())return false
 try{
  katex.render(latex,target,{output:'mathml',trust:false,throwOnError:true,maxExpand:200,maxSize:8})
  return true
 }catch{
  target.textContent=latex
  return false
 }
}

function formulaEditor(index,refresh){
 if(playing)seek(head)
 const previous=q.formulas?.[index]
 const modal=document.createElement('dialog')
 modal.className='fx-dialog'
 modal.innerHTML='<div class="fx-title"><strong>确认手写公式</strong><button id="fx-close">取消</button></div>'+
  '<p>拖动框选一条完整公式，或直接识别整页。</p>'+
  '<div class="fx-stage"><canvas id="fx-page"></canvas><div id="fx-box"></div></div>'+
  '<div class="fx-tools"><button id="fx-all">选整页</button><button class="soft" id="fx-run">识别选区</button></div>'+
  '<div role="status" id="fx-status"></div><div id="fx-list"></div>'+
  '<label for="fx-text">公式纠错 · LaTeX</label><textarea rows="2" id="fx-text" maxlength="1024" autocapitalize="off" placeholder="点选候选，或直接输入 LaTeX"></textarea>'+
  '<div id="fx-preview"></div><div class="fx-tools"><button id="fx-delete">移除</button><button id="fx-save" class="primary">确认公式</button></div>'
 document.body.append(modal)
 const page=$('fx-page'),rect=$('fx-box'),list=$('fx-list'),input=$('fx-text')
 const status=$('fx-status'),run=$('fx-run'),saveBtn=$('fx-save'),preview=$('fx-preview')
 const scale=Math.min(1,2400/Math.max(q.w,q.h))
 page.width=Math.round(q.w*scale);page.height=Math.round(q.h*scale)
 draw(Infinity,page,{z:1,x:0,y:0})
 const ctx=page.getContext('2d')
 let box=previous?.box||[0,0,1,1],choices=previous?.candidates||[],model=previous?.model||null
 let origin=null,revision=0
 function showBox(){
  const [x,y,r,b]=box
  Object.assign(rect.style,{left:x*100+'%',top:y*100+'%',width:(r-x)*100+'%',height:(b-y)*100+'%'})
 }
 function update(){
  const value=input.value.trim()
  const ok=formulaPreview(preview,value)
  saveBtn.disabled=!ok||box[2]<=box[0]||box[3]<=box[1]
  if(!ok)preview.textContent=value?'请检查 LaTeX 命令和括号':'公式预览'
  for(const [i,button] of Array.from(list.children).entries())
   button.setAttribute('aria-pressed',String(choices[i]===value))
 }
 function populate(){
  list.replaceChildren()
  choices.forEach((v,i)=>{
   const button=document.createElement('button')
   button.setAttribute('aria-label','候选 '+(i+1)+' '+v)
   const span=document.createElement('span')
   formulaPreview(span,v)
   button.append(String(i+1),span)
   button.onclick=()=>{input.value=v;update()}
   list.append(button)
  })
  update()
 }
 function reset(next){
  revision++;box=next;choices=[];model=null;input.value='';status.textContent=''
  run.disabled=false;showBox();populate()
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
 input.oninput=update
 $('fx-delete').hidden=!previous
 $('fx-delete').onclick=()=>{q.formulas.splice(index,1);modal.close();refresh()}
 $('fx-close').onclick=()=>modal.close()
 modal.onclose=()=>{revision++;modal.remove()}
 saveBtn.onclick=()=>{
  const latex=input.value.trim()
  if(!formulaPreview(preview,latex))return
  const item={box,latex,candidates:choices,model,source:choices.includes(latex)?'candidate':'manual'}
  q.formulas??=[]
  if(previous)q.formulas[index]=item
  else q.formulas.push(item)
  modal.close();refresh()
 }
 run.onclick=async()=>{
  const pixels=formulaPixels(ctx,box)
  if(!pixels){status.textContent='选区内没有笔迹，请重新框选。';return}
  const current=++revision
  run.disabled=true
  status.textContent='正在电脑上识别，首次加载需要几秒…'
  try{
   const data=await request('formula',{pixels})
   if(current!==revision)return
   choices=data.candidates
   model=choices.length?data.model:null
   status.textContent=choices.length?'请选择最符合原笔迹的公式，也可以手动修改。':'没有可用候选，请重新框选或手动输入。'
   populate()
  }catch(e){
   if(current===revision)status.textContent=e.message==='429'?'电脑正在处理其他公式，请稍后重试。':'识别暂不可用，可手动输入或跳过。'
  }finally{if(current===revision)run.disabled=false}
 }
 input.value=previous?.latex||''
 showBox();populate();modal.showModal()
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
