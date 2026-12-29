"""Build a network-free review page for a single synthetic reader."""
from pathlib import Path
from .rn_history_view import PAGE


def render():
    script=Path(__file__).with_name("rn_delivery.mjs").read_text("utf8").split("// NODE ONLY")[0]
    return (PAGE.split("</style>")[0].replace("RN1 归档检查","交付证据") + """
label{display:block;margin:.6rem 0}input{width:100%}input[type=checkbox]{width:auto}
#details{overflow-wrap:anywhere}#error{color:#9c351e}#summary{font-weight:bold}
</style><header>KINET　/　PREVIEW 2　·　RDJ1</header>
<h1>核对单个读者的历史回执</h1>
仅限固定合成室内样例。归档使用模拟时间，日志经过时间从写入方启动算起。两者不可直接相减。
<section>
<label>原档 archive.rn1 <input id="raw" type="file"></label>
<label>同一读者 events <input id="events" type="file"></label>
<label>同一读者 marks <input id="marks" type="file"></label>
<label>独立会话编号 Session <input id="session" maxlength="32"></label>
<label>预期读者 Reader <select id="reader"><option>ordinary</option><option>lagging</option><option>humidity</option></select></label>
<label>独立组合摘要 SHA-256 <input id="pin" maxlength="64"></label>
<label><input id="agree" type="checkbox"> 仅核查历史，不作为预测输入或重试依据</label>
<button id="open">核对证据 / Verify</button><div role="alert" id="error"></div></section>
<section hidden id="result"><div id="summary"></div><div id="details"></div>
<p>送达不代表处理完成。历史补读不能补造回执。实际预测可用时间均未知。</p>
<button id="save">下载核对报告 / Save</button></section>
<script>
""" + script + """
const el=id=>document.getElementById(id)
let epoch=0,report=null
function clearReview(){
  epoch++;report=null;el("result").hidden=true;el("error").textContent=""
  el("details").textContent="";el("summary").textContent=""
}
document.addEventListener("input",clearReview)
async function load(id,max){
  const f=el(id).files[0]
  check(f&&f.size<=max,id+" 缺失或过大")
  return new Uint8Array(await f.arrayBuffer())
}
el("open").onclick=async()=>{
  clearReview()
  const n=epoch
  try{
    check(el("agree").checked,"请确认仅核查历史")
    const args=[el("session").value,el("reader").value,el("pin").value]
    const files=await Promise.all([load("raw",389),load("events",16384),load("marks",504)])
    const r=await review(...files,...args)
    if(n!==epoch)return
    report=r
    el("summary").textContent=r.binding[3]+" · "+r.terminal+" · 处理确认 "+r.rows.filter(x=>x.processing==="confirmed").length+" · 因果特征 0"
    for(const x of r.rows){
      const div=document.createElement("p")
      div.textContent="#"+x.seq+"　"+x.delivery+" / "+x.processing+" "+(x.reason||"")+"　模拟 ns "+(x.at_sim_ns??"—")+"　提交经过 ns "+(x.offer_elapsed_ns??"—")+"　确认经过 ns "+(x.ack_elapsed_ns??"—")
      el("details").append(div)
    }
    el("result").hidden=false
  }catch(e){if(n===epoch)el("error").textContent="拒绝导入 · "+e.message}
}
el("save").onclick=()=>{
  if(!report)return
  const a=document.createElement("a")
  a.download="review-"+report.pin.slice(0,16)+".json"
  a.href=URL.createObjectURL(new Blob([line(report)],{type:"application/json"}))
  a.click();setTimeout(()=>URL.revokeObjectURL(a.href),3000)
}
</script></html>""").encode()
