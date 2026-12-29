import {project,canonical} from "./desk_projection.mjs"
import {webcrypto} from "node:crypto"
import {readFileSync} from "node:fs"
if(!globalThis.crypto)globalThis.crypto=webcrypto

async function digest(raw){
  const b=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(raw))
  return Array.from(new Uint8Array(b),n=>n.toString(16).padStart(2,"0")).join("")
}
const domain=e=>e.source+"-"+e.epoch
function framesFor(d){return project(d,{light:0,mass:0,surface:0}).frames}
async function replay(data,frames,actions){
  if(!actions.length||actions.length>frames.length)throw Error("length")
  const ledger={schema:"kinet.desk-ledger/1",clock_sha256:data.clock_sha256,steps:[]}
  const rows=[]
  let features=""
  for(const [i,choices] of actions.entries()){
    const f=frames[i],samples=[]
    if(!choices || Array.isArray(choices) || typeof choices!=="object" ||
       Object.keys(choices).length!==new Set(f.events.map(domain)).size)throw Error("domains")
    for(const e of f.events){
      const {source,epoch,seq,reason:gate}=e
      const action=choices[domain(e)]
      if(!["hold","reject"].includes(action) &&
         (action!==(epoch?"reset":"anchor")||!e.anchors.length))throw Error("decision")
      const result=gate==="included" && ["reject","hold"].includes(action)?action:gate
      if(result==="included")samples.push(e)
      const {received_ms,available_ms,confirmed_ms}=data.rows.find(r=>r.source===source&&r.seq===seq&&r.epoch===epoch)
      rows.push({source,epoch,seq,gate,action,result,received_ms,available_ms,confirmed_ms})
    }
    const decision_ms=f.decision_ms
    const feature=canonical({schema:"kinet.desk-feature/1",decision_ms,samples})
    const parent=i?await digest(canonical(ledger)):null
    ledger.steps.push({parent,choices,decision_ms,frame_sha256:await digest(canonical(f)),feature_sha256:await digest(feature)})
    features+=feature
  }
  const raw=canonical(ledger),id=await digest(raw)
  const report=canonical({schema:"kinet.desk-retrospective/1",clock_sha256:data.clock_sha256,
    receipt_sha256:id,features_sha256:await digest(features),rows})
  return {raw,id,features,report}
}
async function restore(data,frames,raw){
  const actions=JSON.parse(raw).steps.map(s=>s.choices)
  const result=await replay(data,frames,actions)
  if(result.raw!==raw)throw Error("mismatch")
  return {actions,result}
}

const [input,pin,file,folder]=process.argv.slice(2)
try{
  const read=p=>readFileSync(p,"utf8")
  const raw=read(input)
  if(await digest(raw)!==pin)throw Error()
  const data=JSON.parse(raw)
  const {result,actions}=await restore(data,framesFor(data),read(file))
  if(folder && (actions.length!==data.windows||read(folder+"/features.jsonl")!==result.features||
      read(folder+"/retrospective.json")!==result.report))throw Error()
  console.log("Desk verified",actions.length,result.id)
}catch{
  console.error("Source, receipt or export mismatch")
  process.exitCode=1
}
