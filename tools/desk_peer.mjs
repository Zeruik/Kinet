// Independent reference for the fixed Desk 1 synthetic experiment only.
import assert from "node:assert/strict"
import {createHash} from "node:crypto"
import {readFileSync} from "node:fs"
import path from "node:path"

const [input,pin,output]=process.argv.slice(2)
const read=(dir,name)=>readFileSync(path.join(dir,name))
const sha=b=>createHash("sha256").update(b).digest("hex")
const split=bytes=>{
  assert.equal(bytes.at(-1),10)
  return bytes.toString().slice(0,-1).split("\n").map(s=>({row:JSON.parse(s),hash:sha(s+"\n")}))
}
const config=read(input,"plan.json")
assert.equal(sha(config),pin)
const plan=JSON.parse(config)
assert.equal(plan.schema,"kinet.desk/1")
const audit=JSON.parse(read(output,"audit.json"))
assert.equal(audit.schema,"kinet.desk-audit/1")
assert.deepEqual(audit.plan,plan)
assert.equal(audit.plan_sha256,pin)
const raw=read(output,"windows.jsonl")
assert.equal(audit.features_sha256,sha(raw))
const windows=split(raw)
const proofs=read(input,"proofs.jsonl")
assert.equal(sha(proofs),plan.proofs_sha256)
const confirmations=split(proofs)
const samples=[]
for(const [source,spec] of Object.entries(plan.streams)){
  const bytes=read(input,source+".jsonl")
  assert.equal(sha(bytes),spec.sha256)
  for(const [i,{row:o,hash}] of split(bytes).entries()){
    assert.equal(source,o.source)
    assert.equal(o.unit,spec.unit)
    const trace=audit.rows.filter(r=>r.source===source&&r.line===i+1)
    assert.equal(trace.length,1)
    const entry=trace[0]
    assert.deepEqual(entry.record,o)
    assert.equal(entry.row_sha256,hash)
    const {offset_ms,tick_unit,error_ms}=spec.epochs[o.epoch]
    const t=o.tick*({ms:1,cs:10,s:1000})[tick_unit]+offset_ms
    const capture_ms=[t-error_ms,t+error_ms]
    assert.deepEqual(entry.capture_ms,capture_ms)
    const matches=confirmations.filter(x=>x.row.row_sha256===hash)
    assert.ok(matches.length<=1)
    const proof=matches[0]
    assert.equal(entry.confirmed_ms,proof?.row.confirmed_ms??null)
    if(!proof)continue
    for(const k of ["source","seq","epoch"])assert.equal(proof.row[k],o[k])
    assert.equal(confirmations[entry.proof_line-1].hash,proof.hash)
    assert.equal(entry.proof_sha256,proof.hash)
    const {epoch,seq,value,unit,received_ms,available_ms}=o
    const confirmed_ms=proof.row.confirmed_ms
    if(value===null || available_ms===null)continue
    if(capture_ms[1]<=received_ms&&received_ms<=available_ms&&available_ms<=confirmed_ms)
      samples.push({source,item:{epoch,seq,unit,value,capture_ms,received_ms,available_ms,confirmed_ms}})
  }
}
assert.equal(windows.length,plan.windows)
assert.equal(audit.windows.length,windows.length)
for(const [i,{row,hash}] of windows.entries()){
  const start_ms=i*plan.width_ms,decision_ms=start_ms+plan.width_ms
  const grouped={light:[],mass:[],surface:[]}
  for(const {source,item} of samples){
    if(item.capture_ms[0]>=start_ms&&item.capture_ms[1]<decision_ms&&item.confirmed_ms<=decision_ms)
      grouped[source].push(item)
  }
  for(const [k,items] of Object.entries(grouped)){
    items.sort((a,b)=>a.capture_ms[0]-b.capture_ms[0]||a.capture_ms[1]-b.capture_ms[1]||a.epoch-b.epoch||a.seq-b.seq)
    assert.equal(audit.windows[i].counts[k],items.length)
  }
  assert.equal(audit.windows[i].sha256,hash)
  assert.deepEqual(row,{schema:"kinet.desk-window/1",start_ms,decision_ms,samples:grouped})
}
console.log("Independent Node verified",windows.length,"windows",sha(raw))
