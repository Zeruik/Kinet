const form=q("editor"),fields=[],save=q("save"),notice=q("notice")
function field(parent,obj,k,title,options){
  const label=add(parent,"label",title)
  const el=add(label,options?"select":"input","")
  if(options)for(const o of options)add(el,"option",o)
  el.value=obj[k]
  el.id=parent.id+"-"+k
  fields.push([el,parent.id,k])
}
for(const [name,s] of Object.entries(m.sources)){
  const block=add(q("mapping"),"fieldset","")
  block.id="edit-"+s.kind
  add(block,"legend",name+" · "+s.clock+" · "+s.kind)
  field(block,s,"tick_unit","Tick / 时基",["ms","s"])
  field(block,s,"unit","Unit / 单位",s.kind==="temperature"?["K","Cel"]:["%RH","fraction"])
  field(block,s,"offset_ms","Offset / 偏移 ms")
  field(block,s,"error_ms","± Error / 误差 ms")
}
field(q("limits"),m,"max_age_ms","Age / 最大年龄 ms")
field(q("limits"),m,"max_skew_ms","Gap / 最大采集差 ms")
let outputs,rev=0
form.oninput=()=>{
  rev++
  save.disabled=true
  notice.textContent="Pending · 以下仍为上次报告 / Previous report shown"
}
function targetFor(map,id){
  return id==="limits"?map:Object.values(map.sources).find(s=>id==="edit-"+s.kind)
}
async function update(restore){
  form.oninput()
  const tag=rev
  try{
    const file=q("csv").files[0]
    check(file && file.size<=1048576,"Select CSV ≤ 1 MiB / 请选择 CSV")
    const map=structuredClone(m)
    let previous
    if(restore){
      const prior=q("prior").files[0]
      check(prior && prior.size<=8388608,"Select quality.json / 请选择质量报告")
      previous=new TextDecoder("utf-8",{fatal:true,ignoreBOM:true}).decode(await prior.arrayBuffer())
    }
    const saved=restore?JSON.parse(previous).mapping:null
    // Only editable scalar fields may change. Never run or render imported markup.
    for(const [el,id,key] of fields){
      const target=targetFor(map,id)
      let v=restore?String(targetFor(saved,id)[key]):el.value
      if(el.tagName==="INPUT"){
        const neg=key==="offset_ms"&&v.startsWith("-")
        v=neg?-time(v.slice(1)):time(v)
      }else check([...el.options].some(o=>o.value===v),"Unknown unit / 单位不明")
      target[key]=v
    }
    const {result,config,rows}=await recalculate(await file.arrayBuffer(),map)
    const quality=canonical(result)
    if(restore)check(previous===quality,"CSV or plan mismatch / 数据或计划不符")
    if(tag!==rev)return
    report=result;m=map;group=selected=0;fail=false
    for(const [el,id,key] of fields)el.value=targetFor(map,id)[key]
    render()
    outputs={"mapping.json":config,"quality.json":quality,"features.jsonl":rows}
    save.disabled=false
    notice.textContent=(restore?"Restored / 已恢复":"Updated / 已更新")+" · "+result.data_sha256.slice(0,12)
  }catch(err){
    if(tag===rev)notice.textContent="Previous report kept / 保留上次报告 · "+(err instanceof SyntaxError?"Invalid JSON":err.message)
  }
}
form.onsubmit=e=>{e.preventDefault();update(false)}
q("restore").onclick=()=>update(true)
for(const name of ["mapping.json","quality.json","features.jsonl"]){
  const b=add(save,"button",name)
  b.type="button";b.id="get-"+name.split(".")[0]
  b.onclick=()=>{
    const a=document.createElement("a")
    a.href=URL.createObjectURL(new Blob([outputs[name]]))
    a.download=name;a.click()
    setTimeout(()=>URL.revokeObjectURL(a.href),30000)
  }
}
