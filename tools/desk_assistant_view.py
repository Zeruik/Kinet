"""Offline validation viewer. No user-controlled HTML."""
from pathlib import Path
from tools.desk import pack


def render(data):
    root = Path(__file__).parent
    core = (root/"desk_signal.mjs").read_text(encoding="utf8").split("export {")[0]
    js = (root/"desk_assistant.mjs").read_text(encoding="utf8")
    return PAGE.replace("/*runtime*/",core+js[js.index("const pin="):js.index("const [src,file]")]).replace(
        "/*data*/",pack(data).decode())


PAGE = r"""<!doctype html><html lang="zh"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Kinet · 人工时钟审核</title>
<style>
*{box-sizing:border-box}body{margin:auto;max-width:1020px;padding:3vw;background:#eff4f3;color:#173440;font:16px/1.6 system-ui}
header,b{color:#05665e}header{letter-spacing:.12em;font-weight:bold}h1{font-size:1.6rem;margin:.4rem 0}
main{display:grid;grid-template-columns:210px 1fr;gap:16px;margin:16px 0}
section,footer{min-width:0;background:white;border:1px solid #d3e0e0;border-radius:14px;padding:16px}
button,select{font:inherit;max-width:100%;background:white;color:#115950;padding:7px 10px;border:1px solid #8aafab;border-radius:8px}
button{cursor:pointer}button[aria-pressed=true],#save{color:white;background:#075e55}button:disabled{opacity:.42}
nav button{display:block;width:100%;text-align:left;margin-bottom:8px}#hint{padding:10px;background:#fff1d8;color:#6a4510}
#evidence,#summary{white-space:pre-wrap;background:#f1f6f6;padding:10px}#detail{max-height:172px;overflow:auto;white-space:pre-wrap;font:14px/1.65 monospace}
footer{display:flex;gap:10px;align-items:center;flex-wrap:wrap}input{max-width:100%}
@media(max-width:660px){main{display:block}nav{display:grid;grid-template-columns:1fr 1fr;gap:4px}}
</style>
<header>KINET　/　DESK　·　REVIEW</header>
<h1>人工时钟审核</h1>
六组独立合成观测 · 前 60 秒已锁定。每组须人工选择并说明原因，仅影响后 60 秒。<br>
<label><input type="checkbox" id="assist"> 显示 K44 提示（不会代选）</label>
<main><nav id="nav"></nav><section>
<b id="title"></b><p id="evidence"></p><p id="hint" hidden></p>
<label>处理与理由　<select id="choice"></select></label>
<p id="summary"></p><details open><summary>逐窗核对 · 收件 ms / 状态 / 采集区间 µs / 值</summary>
<pre id="detail"></pre></details>
</section></main>
<footer><b id="count"></b><button id="save" disabled>保存审核回执</button>
<input id="file" type="file" aria-label="选择回执"><button id="restore">恢复</button><span id="status" role="status"></span></footer>
<p>缺少及时锚点时禁止切分。拒绝切分将沿用旧映射，可能保留错误的时钟。暂缓将保留空缺。锚点本身也可能有误。离线模拟不证明真实操作时间。</p>
<script>
/*runtime*/
const data=/*data*/
const el=id=>document.getElementById(id)
const labels=["暂缓 · 证据冲突","暂缓 · 证据缺失","拒绝切分 · 疑似排队","拒绝切分 · 时钟连续","确认切分 · 依据新锚","确认切分 · 确认重启"]
const title={light:"照度",mass:"质量",surface:"表面温度"}
const state={unknown:"锚点未知",candidate:"可能重启，需独立复核",conflict:"锚点冲突",unconfirmed:"回退或排队，缺少佐证",quiet:"未触发"}
let choices=Array(6).fill(""),at=0,revision=0
function draw(){
  const r=data.runs[at],p=visibleProbe(r),c=choices[at]
  const prefix=r.rows.filter(x=>x.rx<60000)
  el("nav").replaceChildren(...data.runs.map((run,i)=>{
    const b=document.createElement("button")
    b.id="r"+i;b.textContent=(i+1)+" · "+title[run.source]+"　"+(choices[i]?labels[valid.indexOf(choices[i])].split(" ")[0]:"待审")
    b.setAttribute("aria-pressed",String(i===at))
    b.onclick=()=>{at=i;draw()}
    return b
  }))
  el("title").textContent="实验 "+(at+1)+" / 6　"+title[r.source]+" · "+r.unit
  const frames=windows(r,c?c.split("/")[0]:"hold").slice(0,c?120:60)
  const seen=frames.slice(0,60).filter(f=>f.length).length
  el("evidence").textContent="早窗有记录 "+seen+"/60　收件 "+prefix.length+" 条　及时确认 "+
    prefix.filter(x=>x.proof!==null&&x.proof<=(Math.floor(x.rx/1000)+1)*1000).length+" 条\n"+
    (p?"新锚 tick "+p.t+" → "+p.us+" ±100 µs，确认 "+p.at+" ms":"截止 60000 ms 无已确认新锚")+
    "\n漂移预算 ±1000 ppm · 每 tick 1 ms"
  el("hint").hidden=!el("assist").checked
  if(!el("hint").hidden){
    const h=inspect(r)
    el("hint").textContent=state[h.state]+" · 双回退 "+h.drops+" 次 · >150 ms 最长 "+h.streak+" 条 · 锚间隔 "+(h.gap_us===null?"未知":h.gap_us+" µs")
  }
  el("choice").replaceChildren(new Option("请选择…",""),...valid.map((v,i)=>{
    const opt=new Option(labels[i],v)
    opt.disabled=!p&&v.startsWith("split")
    return opt
  }))
  el("choice").value=c
  const tally={}
  for(const e of frames.flat())tally[e[1]]=(tally[e[1]]||0)+1
  el("summary").textContent=(c?"全段":"仅锁定前段")+" · 可用 "+(tally.ok||0)+"/"+frames.flat().length+
    " · 空窗 "+frames.filter(f=>!f.length).length+"\n"+Object.entries(tally).map(([k,v])=>k+" "+v).join(" · ")
  el("detail").textContent=frames.map((f,i)=>(i<60?"锁 ":"　 ")+(i+1)+"s "+(f.map(e=>e.join(" ")).join(" / ")||"空窗")).join("\n")
  el("detail").scrollTop=53*23
  el("count").textContent="已审核 "+choices.filter(Boolean).length+"/6"
  el("save").disabled=choices.includes("")
}
function change(){revision++;el("status").textContent="";draw()}
el("choice").onchange=()=>{choices[at]=el("choice").value;change()}
el("assist").onchange=change
el("save").onclick=async()=>{
  const id=revision,bytes=canonical(await receipt(data,choices.slice(),el("assist").checked))
  if(id!==revision)return
  const a=document.createElement("a")
  a.href=URL.createObjectURL(new Blob([bytes],{type:"application/json"}))
  a.download="approval.json";a.click();setTimeout(()=>URL.revokeObjectURL(a.href),3000)
}
el("restore").onclick=async()=>{
  const id=revision
  try{
    const f=el("file").files[0]
    if(!f||f.size>1048576)throw Error()
    const result=await verify(data,new TextDecoder("utf-8",{fatal:true,ignoreBOM:true}).decode(await f.arrayBuffer()))
    if(id!==revision)return
    choices=result.choices;el("assist").checked=result.assisted;change()
    el("status").textContent="已恢复 · Restored"
  }catch{if(id===revision)el("status").textContent="文件不符 · Rejected"}
}
draw()
</script></html>"""
