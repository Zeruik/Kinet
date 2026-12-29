"""Generate the self-contained offline review from fixed synthetic records only."""
from pathlib import Path
from tools.desk import pack


def render(data):
    runtime = Path(__file__).with_name("desk_stress.mjs").read_text(encoding="utf8")
    core = Path(__file__).with_name("desk_signal.mjs").read_text(encoding="utf8").split("export {")[0]
    return PAGE.replace("/*runtime*/",core+runtime[runtime.index("const pin="):runtime.index("const [src,file]")]).replace(
        "/*dataset*/",pack(data).decode())


PAGE = r"""<!doctype html><html lang="zh"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Kinet · Desk / Clock review</title>
<style>
body{max-width:1000px;margin:auto;padding:3vw;background:#f2f5f4;color:#122f38;font:16px/1.6 system-ui}
header,small{letter-spacing:.12em;color:#167362;font-weight:bold}
h1,h2,p{margin:.5rem 0}h1{font-size:1.65rem}
main{display:grid;grid-template-columns:15rem 1fr;gap:16px;margin:18px 0}
article,footer{min-width:0;padding:18px;background:white;border-radius:15px;border:1px solid #d6dfdd}
nav{display:grid;gap:5px}nav button{text-align:left}
button{font:inherit;font-size:15px;padding:8px 12px;background:white;color:#184747;border:1px solid #abc4c0;border-radius:8px;cursor:pointer}
[aria-pressed=true],#save{background:#115b52;color:white}
#save:disabled{opacity:.4}input{max-width:100%}
#info,#summary{white-space:pre-wrap;overflow-wrap:anywhere;background:#eef5f3;padding:12px;border-radius:8px}
#actions,footer{display:flex;flex-wrap:wrap;align-items:center;gap:8px}
#details{height:155px;overflow:auto;font:14px/1.7 monospace;white-space:pre-wrap}
#status{font-weight:bold;color:#176954}
@media(max-width:680px){main{grid-template-columns:1fr}nav{grid-template-columns:1fr 1fr}nav button{font-size:13px;padding:6px}}
</style>
<header>KINET　/　DESK　·　OFFLINE</header>
<h1>时钟分段复核 · Clock review</h1>
<p>10 组独立合成观测 · 每组 120 秒。前 60 窗已锁定。仅用截止时可见的时钟证据提出建议。选择只影响后 60 窗。</p>
<main><nav id="list"></nav><article>
<small id="tag"></small><h2 id="title"></h2>
<div id="info"></div><p id="help"></p>
<div id="actions"></div>
<p id="summary"></p>
<details open><summary>逐窗审核 · 收件 ms / 状态 / 采集区间 µs / 数值</summary>
<pre id="details"></pre></details>
</article></main>
<footer><span id="progress"></span><button id="save" disabled>保存 / Save</button>
<input type="file" aria-label="Receipt" id="file"><button id="restore">恢复 / Restore</button>
<span id="status" role="status"></span></footer>
<p>暂缓会留下空缺。保留旧映射可能误用已偏移的时钟。确认切分需要已确认的新锚点。所有选择均为离线模拟。收件延迟无法单独证明重启。</p>
<script>
/*runtime*/
const source=/*dataset*/
const get=id=>document.getElementById(id)
const names={light:"照度",mass:"质量",surface:"表面温度"}
const states={candidate:"双重证据 · 待确认",unknown:"锚点未知 · 待审核",conflict:"锚点冲突 · 待审核",quiet:"未触发",unconfirmed:"回退或延迟 · 缺少佐证"}
const tips={candidate:"连续超限且独立锚点偏移。仍可能存在其他原因。",unknown:"延迟与时钟偏移无法区分。可暂缓或承担旧映射风险。",conflict:"锚区间不相交，但连续超限证据不足。",quiet:"未发现异常不代表时钟正确。",unconfirmed:"可能为乱序或积压。没有足够证据建议分段。"}
const labels={hold:"暂缓 / Hold",keep:"沿用 / Keep",split:"确认切分 / Split"}
const hints=source.runs.map(inspect)
let selected=0,rev=0,actions=hints.map(h=>options(h.state).length===1?"keep":null)
function button(id,title,pressed,fn){
  const b=document.createElement("button")
  b.id=id;b.textContent=title;b.setAttribute("aria-pressed",String(pressed));b.onclick=fn
  return b
}
function draw(){
  const i=selected,run=source.runs[i],h=hints[i]
  get("list").replaceChildren(...hints.map((x,k)=>button("r"+k,
    (k+1)+" · "+names[source.runs[k].source]+" "+(actions[k]?labels[actions[k]].split(" ")[0]:"待选"),
    k===i,()=>{selected=k;draw()})))
  get("tag").textContent=(i+1)+" / 10　"+names[run.source]+" · "+run.unit
  get("title").textContent=states[h.state]
  get("info").textContent="双计数回退 "+h.drops+" 次　连续延迟 >150 ms 最长 "+h.streak+" 条\n锚点与旧估计区间间隔 "+
    (h.gap_us===null?"未知":h.gap_us+" µs")+"　·　漂移预算 ±1000 ppm，锚误差 ±100 µs"
  get("help").textContent=tips[h.state]
  get("actions").replaceChildren(...options(h.state).map(a=>button(a,labels[a],a===actions[i],()=>{
    actions[i]=a;rev++;get("status").textContent="";draw()
  })))
  const f=windows(run,actions[i]||"hold").slice(0,actions[i]?120:60)
  const total=f.flat().length,ok=f.flat().filter(e=>e[1]==="ok").length
  get("summary").textContent=(actions[i]?"全段":"仅锁定前段")+" · 可用 "+ok+"/"+total+" · 空窗 "+f.filter(x=>!x.length).length
  get("details").textContent=f.map((v,j)=>(j<60?"锁 ":"　 ")+(j+1)+"s  "+(v.map(e=>e.join(" ")).join(" / ")||"空窗")).join("\n")
  get("details").scrollTop=53*23
  const n=actions.filter(x=>!x).length
  get("progress").textContent="待选 "+n
  get("save").disabled=!!n
}
get("save").onclick=async()=>{
  const v=rev,bytes=canonical(await receipt(source,actions.slice()))
  if(v!==rev)return
  const a=document.createElement("a")
  a.download="approval.json";a.href=URL.createObjectURL(new Blob([bytes],{type:"application/json"}))
  a.click();setTimeout(()=>URL.revokeObjectURL(a.href),3000)
}
get("restore").onclick=async()=>{
  const v=rev
  try{
    const f=get("file").files[0]
    if(!f||f.size>1048576)throw Error()
    const next=await verify(source,new TextDecoder("utf-8",{fatal:true,ignoreBOM:true}).decode(await f.arrayBuffer()))
    if(v!==rev)return
    actions=next;rev++;draw();get("status").textContent="已恢复 · Restored"
  }catch{if(v===rev)get("status").textContent="拒绝文件 · Rejected"}
}
draw()
</script></html>"""
