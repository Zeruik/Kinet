"""Offline mapping approval view."""
from pathlib import Path
from tools.desk import pack


def page(data):
    code=Path(__file__).with_name("desk_projection.mjs").read_text("utf8").split("export {")[0]
    return (HTML.replace("__CODE__",code)
            .replace("__DATA__",pack(data).decode().replace("<","\\u003c"))).encode()


HTML="""<!DOCTYPE html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; base-uri 'none'">
<title>Kinet · Clock review</title>
<style>
*{box-sizing:border-box}body{max-width:1060px;margin:auto;padding:20px;background:#eff3f1;color:#14373d;font:15px/1.55 system-ui}
header,section{border-radius:16px;background:white;padding:20px;margin-bottom:14px}
header{background:#10363b;color:#fff}header b{color:#89dfc1}h1,h2,p{margin:6px 0}h1{font-size:24px}h2{font-size:17px}
input,button{font:inherit;max-width:100%;padding:8px;border:1px solid #a4bfbd;border-radius:8px;background:#fff;color:#114b48}
button,summary{cursor:pointer}button:disabled{opacity:.5;cursor:default}button[aria-pressed=true],#save{background:#126657;color:white}
#controls,#windows,#actions{display:flex;gap:12px;flex-wrap:wrap;margin:14px 0}
#controls label,#windows button{flex:1 1 120px}#controls input{display:block;width:100%}
article{margin-top:10px;border-left:5px solid #bc7022;border-radius:6px;background:#faf4ec;padding:12px}
article.ok{background:#e7f5ef;border-color:#198166}code,article{overflow-wrap:anywhere}#status{font-weight:600}
@media(max-width:560px){body,header,section{padding:11px}#windows button{flex-basis:85px}}
</style>
<header><b>KINET / CLOCK REVIEW</b><h1>时钟映射审核 · Synthetic desk</h1>
<p>离线估计区间，非设备实测。只纳入决策时已确认的数据，不填缺。</p>
<p>Estimated intervals from synthetic anchors. No carry-forward or interpolation.</p></header>
<section><h2>每路附加漂移余量 · Extra ppm</h2>
<p>基础上限 + 余量（0–50000 ppm）。修改会创建新假设，需重新确认。</p>
<div id="controls"></div><details><summary>原始锚点与摘要 / All anchors · retrospective</summary>
<code id="evidence"></code></details>
<details><summary id="later">事后对照 · Final receipt log (offline only)</summary><div id="history"></div></details></section>
<section><h2>选择决策时刻 · Accepted / received</h2>
<div id="windows"></div><div id="rows"></div></section>
<section><h2>确认与恢复 · Approval</h2>
<label><input id="accept" type="checkbox"> 我已审核上述映射 / Confirm mapping</label>
<div id="actions"><button id="save" disabled>保存 / Save</button><input id="file" type="file" accept=".json" aria-label="approval.json">
<button id="restore">复算并恢复 / Restore</button></div>
<p id="status" aria-live="polite"></p><p>请用原始文件独立复算。确认记录含事后信息，不可作为模型输入。<br>Recheck with originals before use. Never feed the approval file to a model.</p></section>
<script>
__CODE__
const data=__DATA__
const q=id=>document.getElementById(id)
function add(el,name,text){const x=document.createElement(name);x.textContent=text;el.append(x);return x}
const names={light:"照度",mass:"质量",surface:"表温",included:"采纳",pending_ready:"尚无可用证据",pending_confirmation:"尚无确认",missing_value:"数值缺失",no_anchor:"无已确认锚点",conflict:"锚点冲突",late_arrival:"跨窗迟到",boundary:"区间跨界",invalid_time:"时间矛盾"}
const keys=Object.keys(data.clocks.drift_ppm)
let selection=0,approval=null,revision=0
q("evidence").textContent=data.clock_sha256+" · "+JSON.stringify(data.clocks)
for(const o of data.rows){
 const end=(Math.floor(o.received_ms/data.width_ms)+1)*data.width_ms
 const state=o.confirmed_ms===null?"未确认 / unknown":o.confirmed_ms>end?"确认迟到 / late":"已确认 / confirmed"
 add(q("history"),"p",o.source+" E"+o.epoch+" #"+o.seq+" · "+state+" · "+(o.confirmed_ms??"—")+" ms / "+end+" ms")
}
function draw(){
 q("windows").replaceChildren();q("rows").replaceChildren()
 if(!approval)return
 approval.frames.forEach((f,i)=>{
   const n=f.events.filter(e=>e.reason==="included").length
   const b=add(q("windows"),"button",f.decision_ms+" ms · "+n+"/"+f.events.length)
   b.id="w"+i;b.setAttribute("aria-pressed",i===selection);b.onclick=()=>{selection=i;draw()}
 })
 const f=approval.frames[selection]
 if(!f.events.length)add(q("rows"),"p","空窗 · No receipts")
 for(const r of f.events){
   const a=add(q("rows"),"article","")
   if(r.reason==="included")a.className="ok"
   add(a,"b",names[r.source]+" "+r.source+" E"+r.epoch+" #"+r.seq+" · "+names[r.reason]+" / "+r.reason)
   if(r.value!==undefined)add(a,"span"," · "+r.value+" "+r.unit)
   add(a,"p","Tick "+r.tick+" × "+data.rows.find(o=>o.source===r.source&&o.epoch===r.epoch&&o.seq===r.seq).step_ms+" ms · "+r.ppm+" ppm · "+(r.capture_us?"["+r.capture_us.join(", ")+"] µs":"—"))
   add(a,"p","接收 / 可用 / 确认 ms · "+[r.received_ms,r.available_ms??"—",r.confirmed_ms??"—"].join(" / "))
   for(const h of r.anchors)add(a,"div","⚓ "+h.tick+" → "+h.reference_us+" ± "+h.error_us+" µs · 确认 "+h.confirmed_ms+" ms")
 }
}
function validate(extra){
 for(const k of keys)if(!Number.isInteger(extra[k])||extra[k]<0||extra[k]>50000)throw Error()
 return project(data,extra)
}
function update(){
 revision++;approval=null;q("accept").checked=false;q("save").disabled=true
 try{
   const extra={}
   for(const k of keys){
     if(!/^(0|[1-9][0-9]{0,4})$/.test(q(k).value))throw Error()
     extra[k]=Number(q(k).value)
   }
   approval=validate(extra);q("status").textContent="待审核 / Pending"
 }catch{q("status").textContent="余量无效 / Invalid margin"}
 q("accept").disabled=!approval;draw()
}
for(const k of keys){
 const label=add(q("controls"),"label",names[k]+" "+k+" · "+data.clocks.drift_ppm[k]+" +")
 const el=add(label,"input","");el.value="0";el.id=k;el.oninput=update
}
q("accept").onchange=()=>{revision++;q("save").disabled=!approval||!q("accept").checked;q("status").textContent=q("save").disabled?"待审核 / Pending":"已确认 / Confirmed"}
q("save").onclick=()=>{
 if(!approval||!q("accept").checked)return
 const a=document.createElement("a")
 a.download="approval.json";a.href=URL.createObjectURL(new Blob([canonical(approval)]));a.click()
 setTimeout(()=>URL.revokeObjectURL(a.href),30000)
}
q("file").onchange=()=>{revision++}
q("restore").onclick=async()=>{
 const tag=++revision
 try{
   const f=q("file").files[0]
   if(!f||f.size>8388608)throw Error()
   const raw=new TextDecoder("utf8",{fatal:true,ignoreBOM:true}).decode(await f.arrayBuffer())
   const extra=JSON.parse(raw).extra_ppm
   const next=validate(extra)
   if(Object.keys(extra).length!==3||canonical(next)!==raw)throw Error()
   if(tag!==revision)return
   approval=next;for(const k of keys)q(k).value=extra[k]
   q("accept").disabled=false;q("accept").checked=true;q("save").disabled=false
   q("status").textContent="已复算恢复 / Restored";draw()
 }catch{if(tag===revision)q("status").textContent="拒绝恢复，保留原状态 / Rejected"}
}
update()
</script></html>"""
