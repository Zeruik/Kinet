"""Self-contained offline quality review with no remote assets."""
import json
from importlib.resources import files


def page(report):
    data = json.dumps(report, ensure_ascii=True, separators=(",", ":")).replace("<", "\\u003c")
    editor = files("kinet").joinpath("web", "observation-editor.js").read_text(encoding="utf8")
    core = files("kinet").joinpath("web", "observation-core.js").read_text(encoding="utf8").split("export {")[0]
    return TEMPLATE.replace("__EDITOR__", core+editor).replace("__REPORT__", data).encode("utf8")


TEMPLATE = """<!doctype html>
<html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>Kinet · Observation review</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f2f5f5;color:#162f39;font:15px/1.5 system-ui,sans-serif}
header{background:#102f38;color:white}main,header div{max-width:1140px;margin:auto;padding:22px}
header div,.bar{display:flex;align-items:center;gap:12px;flex-wrap:wrap;justify-content:space-between}
header b{font-size:24px;letter-spacing:-1px}header b:before{content:"◩";color:#6bdfbe;margin-right:10px}
h1,h2,p{margin:0}h1{font-size:26px}h2{font-size:18px}p,small{color:#49616c}
article,button,section{background:white;border:1px solid #cfdbde;border-radius:12px}
section,article{padding:20px;margin-top:16px}button{font:inherit;text-align:left;padding:10px 15px;color:inherit;cursor:pointer}
button:hover{border-color:#158574}button[aria-pressed=true]{background:#dff7ef;border-color:#087865;color:#075649}
#lang{background:transparent;border-color:#648087}#groups{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(170px,100%),1fr));gap:10px;margin-top:18px}
#groups strong{display:block;font-size:24px;font-variant-numeric:tabular-nums}
#timeline{display:flex;gap:4px;margin-top:14px;overflow:auto;padding:4px}
#timeline button{border-radius:5px;min-width:60px;flex:1;text-align:center;padding:9px 4px;background:#e8eef1;border:0;border-top:5px solid #8196a0}
#timeline .matched{background:#e2f5ef;border-color:#13856e}
#timeline .uncertain,#timeline .outside{background:#fff2d8;border-color:#c17b16}
#timeline button[aria-pressed=true]{outline:2px solid #163647}
#detail{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(300px,100%),1fr));gap:12px}
article{background:#f6f9fa;margin-top:12px;overflow-wrap:anywhere}
article strong{font-size:22px;display:block;margin:6px 0}small{display:block}code{overflow-wrap:anywhere}summary{cursor:pointer}
#issues{padding-left:20px}footer{margin-top:16px;color:#526b75}button:focus-visible{outline:3px solid #316ce7}
@media(max-width:540px){main,header div,section{padding:14px}h1{font-size:22px}}
#studio{background:white;border:1px solid #bbd4d5;border-radius:12px;padding:14px;margin-top:18px}
#studio summary{color:#07685a;font-weight:650}
#editor input,#editor select{display:block;max-width:100%;padding:8px;border:1px solid #8ea7ae;border-radius:6px;font:inherit}
#editor fieldset{display:flex;gap:14px;flex-wrap:wrap;min-width:0;border:1px solid #d1dede;border-radius:8px;margin:14px 0;padding:12px}
#editor label{min-width:0;flex:1 1 180px;color:#39535c}
#editor legend{font-weight:600}
#editor p,#csv{margin:12px 0}
#apply{background:#096655;color:white}
#save:disabled{opacity:.55}
</style>
<header><div><b>Kinet</b><span>OBSERVATIONS / 01</span><button id="lang">English</button></div></header>
<main><h1 id="title"></h1><p id="intro"></p><details id="studio"><summary id="open-editor">导入与更新 / Import and update</summary>
<form id="editor">
<p>沿用下方报告的分组、时钟标识和决策时刻。只处理本地 CSV。<br>Keep the report’s groups, clock IDs and decision times. Local CSV only.</p>
<input id="csv" type="file" accept=".csv" aria-label="CSV">
<div id="mapping"></div><fieldset id="limits"></fieldset>
<details><summary id="restore-panel">恢复报告 / Restore report</summary>
<p>选择原 CSV 和已保存的 quality.json，按原计划复算。<br>Choose the original CSV and saved quality.json to recompute the same plan.</p>
<input id="prior" type="file" accept=".json" aria-label="quality.json">
<button id="restore" type="button">复验并恢复 / Verify and restore</button></details>
<button id="apply">更新报告 / Update report</button> <output id="notice" aria-live="polite"></output>
<fieldset id="save" disabled><legend>保存副本 / Save copies</legend></fieldset>
</form></details>
<nav id="groups"></nav>
<section><div class="bar"><h2 id="summary"></h2><button id="filter"></button></div>
<div id="timeline"></div><p id="outcome"></p><div id="detail"></div></section>
<section><h2 id="audit"></h2><ul id="issues"></ul><details><summary id="map"></summary><div id="sources"></div></details></section>
<footer>TechABJ · Kinet · zeruik@qq.com</footer></main>
<script>
let report=__REPORT__,m=report.mapping
const q=id=>document.getElementById(id)
let en=false,group=0,fail=false,selected=0
const tr=(zh,english)=>en?english:zh
const names={matched:"配对",outside:"超差",uncertain:"区间跨界",missing:"缺测",ok:"可用",unknown_confirmation:"确认时间未知",
unknown_availability:"可用时间未知",late_confirmation:"确认迟到",not_ready:"尚未可用",no_fresh_sample:"无有效时段样本",
unit_mismatch:"单位不符",bad_timestamp:"时间戳异常",clock_regression:"时钟回退",bad_value:"数值异常",missing_value:"数值缺失"}
const state=s=>tr(names[s]||s,s.replaceAll("_"," "))
function add(parent,tag,text){let el=document.createElement(tag);el.textContent=text;parent.append(el);return el}
function button(parent,text,on,click){let el=add(parent,"button",text);el.setAttribute("aria-pressed",on);el.onclick=click;return el}
function render(){
 document.documentElement.lang=en?"en":"zh-CN"
 q("lang").textContent=tr("English","中文")
 q("title").textContent=tr("温湿度观测复核","Climate observations")
 q("intro").textContent=tr("离线复核 · 按组查看决策与证据。时间单位为毫秒。","Offline review · Explore decisions by group. Times in ms.")
 for(const id of ["groups","timeline","detail","sources","issues"])q(id).replaceChildren()
 report.groups.forEach((g,i)=>{
   let b=button(q("groups"),g.group,i===group,()=>{group=i;fail=false;selected=0;render()})
   b.id="group"+i
   add(b,"strong",(g.counts.matched||0)+" / "+g.decisions.length)
   add(b,"small",tr("配对窗口","Matched windows"))
 })
 const g=report.groups[group]
 q("summary").textContent=g.group+" · "+tr("决策时刻","Decision times")
 q("filter").textContent=fail?tr("显示全部","Show all"):tr("仅未配对","Unmatched only")
 q("filter").setAttribute("aria-pressed",fail)
 const rows=g.decisions.filter(d=>!fail||d.outcome!=="matched")
 rows.forEach((d,i)=>{
   let b=button(q("timeline"),d.decision_ms,i===selected,()=>{selected=i;render()})
   b.className=d.outcome;add(b,"small",state(d.outcome))
 })
 const d=rows[selected]
 q("outcome").textContent=d?d.decision_ms+" ms · "+state(d.outcome)+(d.skew_ms?" · "+tr("采集差 ","Capture gap ")+d.skew_ms.join(" – ")+" ms":""):tr("无未配对窗口","No unmatched windows")
 if(d)for(const [k,r] of Object.entries(d.sources)){
   const a=add(q("detail"),"article",r.source+" · "+tr(k==="temperature"?"温度":"相对湿度",k))
   add(a,"strong",r.state==="ok"?r.value+(k==="temperature"?" °C":" %RH"):state(r.state))
   if(r.row)add(a,"small",tr("记录 #","Record #")+r.row)
   if(r.confirmed_ms!==undefined){
    add(a,"small",tr("采集区间 ","Capture ")+r.capture_ms.join(" – ")+" ms")
    add(a,"small",tr("接收 / 可用 / 确认 ","Received / available / confirmed ")+[r.received_ms,r.available_ms,r.confirmed_ms].join(" / "))
   }
 }
 q("audit").textContent=tr("源记录异常","Source issues")+" · "+g.issues.length
 for(const r of g.issues)add(q("issues"),"li",r.source+" #"+r.row+" · "+state(r.issue))
 q("map").textContent=tr("映射、阈值与摘要","Mapping, limits and digests")
 for(const [n,s] of Object.entries(m.sources))add(q("sources"),"p",n+" × "+g.records[n]+" · "+s.clock+" · "+s.tick_unit+" → ms · "+s.offset_ms+" ± "+s.error_ms+" ms · "+s.unit+" → "+report.units[s.kind])
 add(q("sources"),"p",tr("最大年龄 / 最大采集差 ","Max age / gap ")+m.max_age_ms+" / "+m.max_skew_ms+" ms")
 for(const k of ["data_sha256","map_sha256","features_sha256"])add(q("sources"),"p",k).appendChild(document.createElement("code")).textContent=" "+report[k]
}
q("lang").onclick=()=>{en=!en;render()}
q("filter").onclick=()=>{fail=!fail;selected=0;render()}
render()
__EDITOR__
</script></html>"""
