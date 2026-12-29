"""Static local viewer. Raw files are verified by the import CLI before opening."""
from pathlib import Path
from tools.desk import pack,sha


def resource(name):
    if hasattr(__loader__, "archive"):
        from importlib.resources import files
        return files("tools").joinpath(name).read_bytes()
    return Path(__file__).with_name(name).read_bytes()


def render(data):
    core = resource("desk_projection.mjs").decode().split("export {")[0]
    js = resource("desk_workbench.mjs").decode()
    return PAGE.replace("/*core*/",core+js[js.index("async function digest"):js.index("const [input,pin")]).replace(
        "INPUT_HASH",sha(pack(data))).encode()


PAGE = r"""<!doctype html><html lang="zh"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>Kinet · Desk / 时间轴审核</title>
<style>
*{box-sizing:border-box}body{margin:auto;max-width:1060px;padding:3vw;background:#eff4f3;color:#173440;font:16px/1.6 system-ui}
header,b{color:#05665e}header{letter-spacing:.12em;font-weight:bold}h1{font-size:1.6rem;margin:.4rem 0}
section,article{padding:16px;margin:12px 0;background:white;border-radius:14px;border:1px solid #d2e2e1}
button{font:inherit;padding:7px 12px;color:#09594e;background:white;border-radius:8px;border:1px solid #a3c3bf;margin:3px;cursor:pointer}
button[aria-pressed=true],#lock{color:white;background:#075e55}button:disabled{opacity:.45;cursor:default}
small{display:block;overflow-wrap:anywhere}input{max-width:100%}pre{font:14px/1.7 monospace;white-space:pre-wrap;overflow-wrap:anywhere}
#status{color:#7b4300}#history{max-height:140px;overflow:auto}#cards{display:grid;gap:8px}
article{margin:0}#bar{background:#e1eeea;padding:10px}
</style>
<header>KINET　/　DESK　·　OFFLINE</header>
<h1>三来源时间轴审核</h1>
<section>① 载入已校验的 validated.json　<input id="input" type="file"><button id="open">载入</button>
<small>desk/1 · desk-clocks/1　SHA-256　INPUT_HASH</small></section>
<div id="status" role="status"></div>
<main hidden id="main">
<section>② 恢复已有回执（可选）　<input type="file" id="file"><button id="restore">复算并恢复</button>
<small>desk-ledger/1 · 只接受当前历史的延续。另开页面载入旧回执可另存分支。</small>
<pre id="history"></pre></section>
<h2 id="heading"></h2>
<label><input type="checkbox" id="risk"> 展开风险说明（不代选）</label>
<p>仅审核当前收件窗口。确认对本窗列出的已知锚点生效。暂缓或拒绝均不输出该段特征。锁定后不能回填。</p>
<div id="cards"></div>
<div id="bar">
<button id="lock">锁定当前窗</button><button id="save">另存回执</button>
<button id="features">导出因果特征</button><button id="report">导出回顾报告</button>
</div>
<small>desk-feature/1 仅含通过审核与时间门槛的样本。desk-retrospective/1 包含事后到达的证据，严禁用作预测输入。复位标记需人工核对，错误锚点仍可能造成越界。</small>
</main>
<script>
/*core*/
const el=id=>document.getElementById(id)
let data,frames,actions=[],draft={},result,busy=false
const names={surface:"表面温度",mass:"质量",light:"照度"}
const reasons={no_anchor:"无及时锚点",pending_ready:"可用时间待证",pending_confirmation:"确认待证",
  missing_value:"缺值",boundary:"跨窗",conflict:"锚点冲突",late_arrival:"迟到",invalid_time:"时间矛盾",included:"通过时间门槛"}
async function read(id){
  const f=el(id).files[0]
  if(!f||f.size>1048576)throw Error()
  return new TextDecoder("utf8",{fatal:true,ignoreBOM:true}).decode(await f.arrayBuffer())
}
function save(raw,kind,ext){
  const a=document.createElement("a")
  a.download=kind+"-"+result.id.slice(0,16)+"."+ext
  a.href=URL.createObjectURL(new Blob([raw],{type:"application/octet-stream"}))
  a.click();setTimeout(()=>URL.revokeObjectURL(a.href),3000)
}
function draw(){
  const f=frames[actions.length]
  el("heading").textContent=f?"③ "+f.start_ms+" – "+f.decision_ms+" ms":"审核完成 · "+actions.length+" 窗"
  el("history").textContent=actions.map((c,i)=>frames[i].decision_ms+" ms · 已锁定 "+JSON.stringify(c)).join("\n")
  el("cards").replaceChildren()
  if(f&&!f.events.length)el("cards").textContent="空窗 · 没有收件，锁定后保留空窗"
  const keys=f?[...new Set(f.events.map(domain))]:[]
  for(const key of keys){
    const events=f.events.filter(e=>domain(e)===key),e=events[0]
    const card=document.createElement("article"),title=document.createElement("b"),lines=document.createElement("pre")
    title.textContent=names[e.source]+" · "+key+" · "+e.ppm+" ppm"+(e.epoch?" · 声明复位":"")
    lines.textContent=events.map(x=>{
      const anchors=x.anchors.map(a=>a.tick+"→"+a.reference_us+"±"+a.error_us+" µs @"+a.confirmed_ms+" ms")
      return "#"+x.seq+" 收件 "+x.received_ms+" ms · 采集 "+(x.capture_us?.join("…")||"未知")+" µs · "+
        (x.value===undefined?"":x.value+" "+x.unit+" · ")+x.reason+" "+reasons[x.reason]+
        "\n可用 "+(x.available_ms??"未知")+" / 确认 "+(x.confirmed_ms??"未知")+" ms · 锚 "+(anchors.join(", ")||"无")
    }).join("\n")
    card.append(title,lines)
    if(el("risk").checked){
      const note=document.createElement("p")
      const sorted=events.slice().sort((a,b)=>a.received_ms-b.received_ms)
      const back=sorted.some((x,i)=>i&&x.seq<sorted[i-1].seq&&x.tick<sorted[i-1].tick)
      note.textContent=(back?"本窗计数与时钟回退，可能乱序。":"")+(e.epoch?"复位后不能借用旧锚。":"")+
        "门槛通过 "+events.filter(x=>x.reason==="included").length+"/"+events.length+"。人工确认无法解除时间拒绝。"
      card.append(note)
    }
    for(const [action,label] of [[e.epoch?"reset":"anchor",e.epoch?"确认复位和锚点":"确认锚点"],["hold","暂缓"],["reject","拒绝映射"]]){
      const b=document.createElement("button")
      b.id=key+"-"+action;b.textContent=label;b.setAttribute("aria-pressed",String(draft[key]===action))
      b.disabled=busy||(["anchor","reset"].includes(action)&&events.some(x=>!x.anchors.length))
      b.onclick=()=>{draft[key]=action;draw()}
      card.append(b)
    }
    el("cards").append(card)
  }
  el("lock").disabled=busy||!f||keys.some(k=>!draft[k])
  el("restore").disabled=busy||Object.keys(draft).length>0
  el("save").disabled=busy||!result
  el("features").disabled=el("report").disabled=busy||!!f
}
function task(id,fn){
  el(id).onclick=async()=>{
    if(busy)return
    busy=true;el("status").textContent=""
    if(data)draw()
    try{await fn()}catch{el("status").textContent="拒绝 · 检查来源、版本、回执或历史分支。当前锁定历史未变。"}
    finally{busy=false;if(data)draw()}
  }
}
task("open",async()=>{
  const raw=await read("input")
  if(await digest(raw)!=="INPUT_HASH")throw Error()
  const d=JSON.parse(raw),fs=framesFor(d)
  data=d;frames=fs;el("open").disabled=true;el("main").hidden=false
})
task("restore",async()=>{
  const next=await restore(data,frames,await read("file"))
  if(canonical(actions)!==canonical(next.actions.slice(0,actions.length)))throw Error()
  actions=next.actions;result=next.result;el("status").textContent="已复算恢复"
})
task("lock",async()=>{
  const next=actions.concat([draft])
  result=await replay(data,frames,next);actions=next;draft={}
  el("status").textContent="已锁定 · 关闭前请另存回执"
})
el("risk").onchange=draw
el("save").onclick=()=>save(result.raw,"receipt","json")
el("features").onclick=()=>save(result.features,"features","jsonl")
el("report").onclick=()=>save(result.report,"retrospective","json")
</script></html>"""
