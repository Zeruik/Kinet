"""Self-contained, offline synthetic review. No imported trace markup."""
from pathlib import Path
from tools.desk_reset import compare, propose, pack, LOCK


def render(data, truth):
    base = Path(__file__).parent
    js = (base/"desk_projection.mjs").read_text(encoding="utf8").split("export {")[0]
    verifier = (base/"desk_reset.mjs").read_text(encoding="utf8")
    js += verifier[verifier.index("const encode"):verifier.index("const [source,review")]
    reports = {a+b:compare(data,truth,dict(light=a,mass=b))
               for a in ("confirm","reject") for b in ("confirm","reject")}
    params = [data, propose(data["rows"],LOCK),reports]
    return HTML.replace("/*runtime*/",js).replace("/*inputs*/",pack(params).decode())


HTML = """<!doctype html><html lang="zh"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Kinet · Reset review</title>
<style>
body{max-width:890px;margin:auto;padding:4vw;background:#f3f6f6;color:#163538;font:16px/1.6 system-ui}
header{color:#086956;font-weight:bold;letter-spacing:.12em}h1{line-height:1.25}
article,section{padding:1rem;margin:12px 0;background:white;border:1px solid #ccdad8;border-radius:12px}
button{font:inherit;border:1px solid #12695b;border-radius:8px;padding:7px 15px;color:#12594b;background:white;margin:4px}
button[aria-pressed=true],#save{background:#12695b;color:white}button:disabled{opacity:.45}
input{max-width:100%}pre{white-space:pre-wrap;overflow-wrap:anywhere;font:14px/1.7 monospace}
</style>
<header>KINET　/　DESK　·　OFFLINE</header>
<h1>复位分段审核 · Reset review</h1>
合成台面 · 模拟 3000 ms 审核 · 3000 ms 前三窗已锁定。提示仅依据收件顺序，强弱不代表概率。两项都需选择，仅对后续窗口生效。
<div id="panel"></div>
<section><b id="state" role="status">待审核 · Pending</b>
<button id="save" disabled>保存 / Save</button><br>
<input id="file" type="file" aria-label="Receipt"><button id="restore">恢复 / Restore</button>
<pre id="frames"></pre></section>
<section><b>合成对照 · Synthetic audit</b>
<p>固定偏移 / 人工标记 / 当前选择。下列真值仅用于事后评价。误差为采集中点绝对误差均值，单位 µs。越界为真值落在估计区间外的次数。</p>
<pre id="metrics">完成审核后查看误切与漏检</pre></section>
<script>
/*runtime*/
const [data,hints,reports]=/*inputs*/
const el=id=>document.getElementById(id)
let choice={}, bytes="", version=0
el("frames").textContent="已锁定的时钟收件记录 · Locked headers\\n"+data.rows.filter(r=>r.received_ms<3000).map(r=>
  r.source+" @"+r.received_ms+" ms · tick "+r.tick+" · seq "+r.seq+
  (hints[r.source]?.rx===r.received_ms?" · pending_review":"")).join("\\n")
for(const [s,h] of Object.entries(hints)){
  const p=document.createElement("article")
  p.textContent=s+" · "+h.grade+"　"+h.prior+" → "+h.rx+" ms · tick 回退 "+h.drop_ms+" ms · 序号回退 "
  for(const action of ["confirm","reject"]){
    const b=document.createElement("button")
    b.id=s+action
    b.textContent=action==="confirm"?"确认分段 / Split":"拒绝 / Keep"
    b.onclick=()=>update({...choice,[s]:action})
    p.append(b)
  }
  el("panel").append(p)
}
async function update(next, restored=false){
  const id=++version
  choice=next
  el("save").disabled=true
  el("state").textContent="待审核 · Pending"
  for(const s in hints)for(const a of ["confirm","reject"])
    el(s+a).setAttribute("aria-pressed",String(choice[s]===a))
  if(!choice.light||!choice.mass)return
  const result=await replayReset(data,next)
  if(id!==version)return
  bytes=canonical(result)
  el("frames").textContent=result.frames.map(f=>f.decision_ms+" ms "+(f.decision_ms<=3000?"🔒":"")+" "+
    (f.events.map(e=>e.source+"@"+e.received_ms+" "+e.reason).join(" · ")||"空窗")).join("\\n")
  el("metrics").textContent="乱序误报 light · 命中 mass · 漏检 surface（计数递增）\\n"+
    Object.entries(reports[next.light+next.mass]).map(([m,v])=>m+" "+v.reasons.included+"/17 · MAE "+v.mae_us+
      " · 共同 "+v.common+" 条 "+v.paired_us+" · 越界 "+v.outside+"\\n"+JSON.stringify(v.reasons)).join("\\n")
  el("state").textContent=restored?"已恢复 · Restored":"已复算 · Ready"
  el("save").disabled=false
}
el("save").onclick=()=>{
  const a=document.createElement("a")
  a.href=URL.createObjectURL(new Blob([bytes],{type:"application/json"}))
  a.download="approval.json"
  a.click()
  setTimeout(()=>URL.revokeObjectURL(a.href),3000)
}
el("restore").onclick=async()=>{
  const id=version
  try{
    const f=el("file").files[0]
    if(!f||f.size>1048576)throw Error()
    const raw=new TextDecoder("utf-8",{fatal:true,ignoreBOM:true}).decode(await f.arrayBuffer())
    const next=JSON.parse(raw).choices
    if(raw!==canonical(await replayReset(data,next)))throw Error()
    if(id===version)await update(next,true)
  }catch{if(id===version)el("state").textContent="拒绝文件 · Rejected"}
}
</script></html>"""
