"""Local, self-contained history inspector for synthetic records."""
PAGE = r"""<!doctype html><html lang="zh"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>Kinet · RN1 归档检查</title>
<style>
*{box-sizing:border-box}body{margin:auto;max-width:1050px;padding:3vw;background:#eff4f3;color:#173440;font:16px/1.6 system-ui}
header{color:#086754;letter-spacing:.12em;font-weight:bold}h1{font-size:1.65rem;margin:.5rem 0}
section{padding:18px;border-radius:14px;background:white;border:1px solid #d3e0df;margin:16px 0}
input{max-width:100%}#pin{display:block;width:100%;font:14px monospace;padding:10px;margin:5px 0 12px}
button{font:inherit;padding:7px 13px;background:#066754;color:white;border:0;border-radius:8px;cursor:pointer}
button:disabled{opacity:.4;cursor:default}#example{background:#e2efeb;color:#075343}
small{display:block;overflow-wrap:anywhere}#error{color:#983511}#summary{font-weight:bold}#scroll{overflow:auto}
table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}td,th{padding:7px;text-align:left;border-bottom:1px solid #dfebeb;white-space:nowrap}
tr.late{background:#fff2d6;color:#803d00}
</style>
<header>KINET　/　HISTORY　·　OFFLINE</header>
<h1>Rove RN1 历史归档检查</h1>
仅接受 Preview 1 的 lab 合成温湿度子集。归档不含订阅者交付、预测可用或处理完成凭证。
<section>
<label>选择原始 .rn1 文件　<input type="file" id="input"></label><br>
<label>摘要范围 <select id="mode"><option value="file">整档 SHA-256</option><option value="body">数据行 SHA-256 · SDK finish()</option></select></label>
<label>独立可信摘要（不能只抄档内 END）<input id="pin" autocomplete="off" maxlength="64"></label>
<button id="example">填入公开九条样例摘要</button> <button id="open">校验并导入</button>
<div id="error" role="alert"></div>
</section>
<section id="result" hidden>
<div id="summary"></div>
<p>模拟时钟 sim_ns · 源端年龄 ≥ 8 ms 为超限。预算内仍不能判断实际交付。仅供回顾。</p>
<div id="scroll"><table>
<thead><tr><th>源行</th><th>字段 / 序列</th><th>采集 ns</th><th>源端可见 ns</th><th>数值</th><th>源端年龄 ns</th></tr></thead>
<tbody id="rows"></tbody></table></div>
<p><small id="fileHash"></small><small id="bodyHash"></small></p>
<button id="save" disabled>导出历史报告 · JSON</button>
</section>
<script>
/*READER*/
const el=id=>document.getElementById(id)
let version=0,report=null
function reset(){
  version++;report=null;el("result").hidden=true;el("save").disabled=true
  el("error").textContent="";el("rows").replaceChildren()
}
el("mode").onchange=()=>{reset();el("pin").value=""};el("input").onchange=reset;el("pin").oninput=reset
el("example").onclick=()=>{reset();el("mode").value="file";el("pin").value="SAMPLE_HASH"}
el("open").onclick=async()=>{
  reset()
  const id=version
  try{
    const file=el("input").files[0]
    insist(file && file.size<=262144,"请选择不超过 256 KiB 的文件")
    const pin=el("pin").value
    insist(/^[0-9a-f]{64}$/.test(pin),"请提供独立核对的摘要")
    const data=await parseHistory(new Uint8Array(await file.arrayBuffer()),pin,el("mode").value)
    if(id!==version)return
    el("summary").textContent="历史 "+data.rows.length+"　源端超限 "+data.outside_budget+
      "　交付未知 "+data.delivery_unknown+"　因果特征 0"
    for(const r of data.rows){
      const tr=document.createElement("tr")
      if(r.outside_budget)tr.className="late"
      for(const v of [r.line,(r.kind===1?"温度":"湿度")+" #"+r.seq,r.capture_ns,r.source_visible_ns,
                      r.value+" "+r.unit,r.age_ns+(r.outside_budget?" · 超限":"")]){
        const td=document.createElement("td");td.textContent=v;tr.append(td)
      }
      el("rows").append(tr)
    }
    el("fileHash").textContent="整档 SHA-256　"+data.file_sha256
    el("bodyHash").textContent="数据行 SHA-256　"+data.body_sha256
    report=data;el("save").disabled=false;el("result").hidden=false
  }catch(err){if(id===version)el("error").textContent="拒绝导入 · "+err.message}
}
el("save").onclick=()=>{
  if(!report)return
  const a=document.createElement("a")
  a.download="history-"+report.file_sha256.slice(0,16)+".json"
  a.href=URL.createObjectURL(new Blob([sorted(report)],{type:"application/json"}))
  a.click();setTimeout(()=>URL.revokeObjectURL(a.href),3000)
}
</script></html>"""
