"""Self-contained offline source inspector. Never used as feature input."""
import json


def render(report):
    payload=json.dumps(report,ensure_ascii=True,separators=(",",":")).replace("<","\\u003c")
    return HTML.replace("__DATA__",payload).encode()


HTML="""<!doctype html><html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'">
<title>Kinet · Desk timeline</title>
<style>
*{box-sizing:border-box}body{margin:auto;padding:24px;max-width:1080px;background:#eff4f3;color:#173538;font:16px/1.5 system-ui}
header,section,article{padding:20px;border-radius:16px;background:white;margin-bottom:14px}
header{background:#103638;color:white}h1{font-size:25px;margin:12px 0}h2{font-size:18px}
button{border:1px solid #c4d5d4;background:white;color:#164542;font:inherit;border-radius:8px;padding:9px;cursor:pointer}
button:hover{border-color:#22857e}button[aria-pressed=true]{outline:2px solid #116660;background:#d3f4e8}
#lang{float:right}#grid{display:grid;grid-template-columns:auto repeat(3,minmax(0,1fr));gap:6px;align-items:center;text-align:center}
.empty{background:#edf0f3;color:#577}#rows{display:flex;gap:8px;flex-wrap:wrap}
.warn{color:#99410b;background:#fff4df}#detail{border-left:5px solid #178470}
code,pre{display:block;white-space:pre-wrap;overflow-wrap:anywhere;font-size:13px}input{max-width:100%}
#status{font-weight:600;color:#005a54}summary{cursor:pointer}
@media(max-width:600px){body{padding:9px;font-size:14px}section,article,header{padding:12px}#grid{gap:4px}button{padding:7px 4px}}
</style>
<header><button id="lang">English</button><b>KINET / DESK 01</b><h1 id="title"></h1><div id="hint"></div></header>
<section><h2 id="counts"></h2><div id="grid"></div><p id="gaps"></p><button id="all"></button></section>
<section><h2 id="window"></h2><div id="rows"></div><p id="nothing"></p></section>
<article id="detail"></article>
<section><details><summary id="binding"></summary><pre id="pins"></pre></details></section>
<script>
const report=__DATA__,q=id=>document.getElementById(id),p=report.plan,keys=Object.keys(p.streams)
let en=false,selected=0,source="",index=0
const tr=(zh,eng)=>en?eng:zh
const names={light:"照度",mass:"质量",surface:"表温",included:"已纳入",late:"确认迟到",boundary:"采集区间跨界",missing_value:"数值缺失",unknown_confirmation:"确认未知",unknown_ready:"可用时间未知",invalid_time:"时间异常",outside:"计划外",not_ready:"尚未可用"}
const label=k=>tr(names[k]||k,k.replaceAll("_"," "))
function add(el,tag,text){const x=document.createElement(tag);x.textContent=text;el.append(x);return x}
function pick(w,k){selected=w;source=k;index=0;draw()}
function draw(){
 document.documentElement.lang=en?"en":"zh-CN"
 q("lang").textContent=tr("English","中文")
 q("title").textContent=tr("桌面实验 · 多源时间轴","Desk experiment · Source timeline")
 q("hint").textContent=tr("回顾性检查，含后续记录。预测只能读取对应窗口的特征。","Retrospective review includes later evidence. Use only the corresponding feature window for prediction.")
 q("counts").textContent=tr("每窗采纳数 / 原始数 · 点击核查","Included / observed · select a cell")
 const grid=q("grid");grid.replaceChildren()
 add(grid,"b","ms");for(const k of keys)add(grid,"b",label(k))
 const buckets=report.windows.map(()=>({light:[],mass:[],surface:[]}))
 for(const r of report.rows)if(r.window!==undefined)buckets[r.window][r.source].push(r)
 report.windows.forEach((w,i)=>{
   const t=p.width_ms*i
   const b=add(grid,"button",t+"–"+(t+p.width_ms));b.id="w"+i;b.onclick=()=>pick(i,"")
   b.setAttribute("aria-pressed",i===selected&&!source)
   for(const k of keys){
     const x=add(grid,"button",w.counts[k]+" / "+buckets[i][k].length)
     x.id=k+i;x.onclick=()=>pick(i,k);x.setAttribute("aria-pressed",selected===i&&source===k)
     x.className=!buckets[i][k].length?"empty":w.counts[k]<buckets[i][k].length?"warn":""
   }
 })
 q("gaps").textContent=tr("内部序号缺口","Internal sequence gaps")+" · "+(report.gaps.map(g=>label(g.source)+" E"+g.epoch+" #"+g.first+"–"+g.last).join(", ")||"—")
 q("all").textContent=tr("全部原件（含计划外）","All records including outside");q("all").onclick=()=>pick(-1,"")
 const rows=report.rows.filter(r=>selected<0||(r.window===selected&&(!source||source===r.source)))
 q("window").textContent=(selected<0?tr("全部","All"):"["+selected*p.width_ms+", "+(selected+1)*p.width_ms+") ms")+" · "+rows.length
 const bar=q("rows"),detail=q("detail");bar.replaceChildren();detail.replaceChildren()
 q("nothing").textContent=rows.length?"":tr("无原始记录，未填补","No records. Nothing filled.")
 rows.forEach((r,i)=>{
   const b=add(bar,"button",label(r.source)+" #"+r.line+" · "+label(r.reason))
   b.id="row"+i;b.onclick=()=>{index=i;draw()};b.setAttribute("aria-pressed",index===i)
   if(r.reason!=="included")b.className="warn"
 })
 const r=rows[index];detail.hidden=!r
 if(r){
   const o=r.record,e=p.streams[r.source].epochs[o.epoch]
   add(detail,"h2",r.source+".jsonl #"+r.line+" · "+label(r.reason))
   add(detail,"p","E"+o.epoch+" / seq "+o.seq+" · "+(o.value??"—")+" "+o.unit)
   add(detail,"p",o.tick+" "+e.tick_unit+" → ms + ("+e.offset_ms+") ± "+e.error_ms+" = ["+r.capture_ms.join(", ")+"] ms")
   add(detail,"p",tr("接收 / 可用 / 确认","Received / ready / confirmed")+" · "+[o.received_ms,o.available_ms??"—",r.confirmed_ms??"—"].join(" / ")+" ms")
   add(detail,"code","SHA-256 "+r.row_sha256)
   if(r.proof_line)add(detail,"code","proofs.jsonl #"+r.proof_line+" · "+r.proof_sha256)
   const labelFile=add(detail,"label",tr("核对原始流文件","Check original stream")+" · "+r.source+".jsonl ")
   const file=add(labelFile,"input","");file.type="file";file.id="raw"
   const status=add(detail,"p","");status.id="status"
   const preview=add(detail,"pre","");preview.id="preview"
   let revision=0
   file.onchange=async()=>{
     const token=++revision
     preview.textContent="";status.textContent="…"
     try{
       const selected=file.files[0]
       if(!selected||selected.size>1048576)throw Error()
       const data=new Uint8Array(await selected.arrayBuffer())
       async function hash(bytes){
         const digest=await crypto.subtle.digest("SHA-256",bytes)
         return Array.from(new Uint8Array(digest),b=>b.toString(16).padStart(2,"0")).join("")
       }
       if(await hash(data)!==p.streams[r.source].sha256)throw Error()
       let start=0
       for(let i=1;i<r.line;i++){
         const end=data.indexOf(10,start)
         if(end<0)throw Error()
         start=end+1
       }
       const line=data.slice(start,data.indexOf(10,start)+1)
       if(await hash(line)!==r.row_sha256)throw Error()
       if(token!==revision)return
       preview.textContent=new TextDecoder("utf-8",{fatal:true}).decode(line)
       status.textContent=tr("文件与原行摘要一致","File and line matched")
     }catch{
       if(token===revision)status.textContent=tr("文件或原行未通过核对","File or line not verified")
     }
   }
   if(selected>=0)add(detail,"code","windows.jsonl #"+(selected+1)+" · "+report.windows[selected].sha256)
 }
 q("binding").textContent=tr("映射与文件摘要","Mapping and digests")
 q("pins").textContent=JSON.stringify({plan_sha256:report.plan_sha256,features_sha256:report.features_sha256,plan:p},null,2)
}
q("lang").onclick=()=>{en=!en;draw()};draw()
</script></html>"""
