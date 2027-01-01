const groups=new Map([
 ['单题体验',[calculus[0]]],
 ['试采 5 题',[0,10,24,30,50].map(i=>calculus[i])],
 ['正式 12 题',calculus.filter((_,i)=>[0,5].includes(i%10))],
 ['高等数学 60 题',calculus]
])
for(const moduleName of new Set(calculus.map(x=>x.module))){
 groups.set(moduleName+' · 10 题',calculus.filter(x=>x.module===moduleName))
}
function selectedProblems(){
 const group=$('group').value
 if(group==='单题体验')return [calculus[$('problem').selectedIndex]]
 return groups.get(group)||[]
}
function setupBank(){
 const group=$('group')
 group.replaceChildren(...[...groups.keys(),'设备校准','自定义'].map(x=>new Option(x,x)))
 group.value='试采 5 题'
 group.parentElement.insertAdjacentHTML('afterend','<label id="singleChoice">选择题目<select id="problem"></select></label><details id="bankList"><summary></summary><ol></ol></details>')
 for(const item of calculus)$('problem').add(new Option(item.id+' · '+item.module+' · '+item.difficulty+' · '+item.prompt,item.id))
 function update(){
  $('singleChoice').hidden=group.value!=='单题体验'
  const items=selectedProblems(),list=$('bankList')
  list.hidden=!items.length
  list.querySelector('summary').textContent='预览题组（'+items.length+' 题）'
  list.querySelector('ol').replaceChildren(...items.map(x=>Object.assign(document.createElement('li'),{textContent:x.id+' · '+x.difficulty+' · '+x.prompt})))
 }
 group.addEventListener('change',update)
 $('problem').onchange=update
 update()
}
window.collectionProblem=(attempt,index)=>{
 if(!batch)return
 const item=selectedProblemsForSession[index]
 if(item)Object.assign(attempt,{bank_id:item.id,bank_version:'calculus-v1',module:item.module,difficulty:item.difficulty,topic:item.topic})
}
let selectedProblemsForSession=[]
const exampleHint=hint
hint=()=>{
 if(!batch)return exampleHint()
 const item=calculus.find(x=>x.id===q.bank_id)
 if(!item)return popup('<p>自定义题和校准题没有预设提示。</p>')
 q.hints=Math.min(3,(q.hints||0)+1)
 eventLog('hint',{level:q.hints})
 save()
 popup('<h2>'+item.id+' · 提示 '+q.hints+' / 3</h2>'+item.hints.slice(0,q.hints).map(x=>'<p>'+esc(x)+'</p>').join('')+(q.hints<3?btn('下一步提示','hint()','primary'):''))
}
