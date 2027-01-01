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
window.quickIds=['C31','C11','C25']
window.selectedId=quickIds[0]
const originalDesk=renderDesk
const filters={module:'',difficulty:''}
const style=document.createElement('style')
style.textContent=`
#picker{padding:14px 16px;background:#fff;border:1px solid #dce6e2;border-radius:18px;display:grid;grid-template-columns:1fr 1fr 2.5fr;gap:12px;margin-bottom:16px}
#picker label{display:grid;gap:6px;min-width:0;font-size:13px;color:#46635c}
#picker select{width:100%;min-width:0;min-height:44px;font:inherit;font-size:16px;color:#153b35;background:#f3f7f5;border:1px solid #dae6df;border-radius:10px;padding:0 8px}
#desk .bankOnly .topic{width:100%;max-width:100%;flex:1}
#desk .bankOnly .math{white-space:normal;overflow-wrap:anywhere;font:600 clamp(19px,2vw,28px)/1.55 system-ui}
@media(max-width:850px){#picker{grid-template-columns:1fr 1fr;padding:10px;gap:8px}#picker label:last-child{grid-column:1/-1}}
`
document.head.append(style)
renderDesk=function(){
 const item=deskBank.find(x=>x.id===selectedId)
 const quick=quickIds.indexOf(item.id)
 current=Math.max(0,quick)
 originalDesk()
 const desk=$('desk')
 const feature=desk.querySelector('.feature')
 feature.querySelector('small').textContent=item.id+' · '+item.module+' · '+item.difficulty
 if(quick<0){
  feature.classList.add('bankOnly')
  feature.querySelector('.plot').remove()
  feature.querySelector('.math').textContent=item.prompt
  feature.querySelector('.steps button:last-child').remove()
 }
 desk.querySelector('.list h3').textContent='常用例题'
 desk.querySelectorAll('.topicBtn').forEach((button,i)=>{
  button.classList.toggle('sel',quick===i)
  button.querySelector('b').textContent=quick===i?'✓':'›'
  button.onclick=()=>{
   filters.module=filters.difficulty=''
   window.selectedId=quickIds[i]
   renderDesk()
  }
 })
 const matches=()=>deskBank.filter(x=>(!filters.module||filters.module===x.module)&&
     (!filters.difficulty||filters.difficulty===x.difficulty))
 const picker=document.createElement('section')
 picker.id='picker'
 function field(title,id,options,value,change){
  const label=document.createElement('label')
  label.textContent=title
  const select=document.createElement('select')
  select.id=id
  for(const [v,text] of options)select.add(new Option(text,v))
  select.value=value
  select.onchange=()=>{change(select.value);renderDesk();$(id).focus({preventScroll:true})}
  label.append(select)
  picker.append(label)
 }
 for(const [key,name] of [['module','章节'],['difficulty','难度']]){
  const options=[...new Set(deskBank.map(x=>x[key]))].map(v=>[v,v])
  field(name,'bank_'+key,[['','全部'+name],...options],filters[key],v=>{
   filters[key]=v
   const choices=matches()
   if(!choices.some(x=>x.id===selectedId))window.selectedId=choices[0].id
  })
 }
 field('高数题库 · '+matches().length+' / 60 题','bank_question',
       matches().map(x=>[x.id,x.id+' · '+x.prompt]),item.id,v=>{window.selectedId=v})
 desk.querySelector('.stack').before(picker)
}
renderDesk()
if(!window.pairKey)$('gate').innerHTML='<p>请扫描电脑管理页的二维码进入。</p>'

window.endStudy=()=>{
 $('exit').click()
 $('lesson').srcdoc=''
}
