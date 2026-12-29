// Pinned K45 receipt verification for a separate offline fixture.
import {readFileSync} from "node:fs"
import {webcrypto} from "node:crypto"
import {canonical,hash,inspect,windows} from "./desk_signal.mjs"
if(!globalThis.crypto)globalThis.crypto=webcrypto

const pin="338eee275bf5b54936e3f94b611e54da5109f03e4568a4b0f5e79bb1db51931c"
const valid=["hold/uncertain","hold/missing","keep/queue","keep/continuity","split/anchor","split/restart"]
function visibleProbe(run){
  return run.probe && run.probe.at<=60000?run.probe:null
}
async function receipt(data,choices,assisted){
  if(typeof assisted!=="boolean" || await hash(data)!==pin || choices.length!==6)throw Error("source")
  const reports=await Promise.all(data.runs.map(async (run,i)=>{
    const choice=choices[i], probe=visibleProbe(run)
    if(!valid.includes(choice)||(!probe&&choice.startsWith("split")))throw Error("choice")
    const frames=windows(run,choice.split("/")[0])
    return {choice,probe,frames,locked:await hash(frames.slice(0,60)),hint:assisted?inspect(run):null}
  }))
  return {schema:"kinet.desk-assistant/1",source_sha256:pin,lock_ms:60000,policy:"K44-8471eda",assisted,reports}
}
async function verify(data,raw){
  const saved=JSON.parse(raw)
  const choices=saved.reports.map(r=>r.choice)
  if(canonical(await receipt(data,choices,saved.assisted))!==raw)throw Error("receipt")
  return {choices,assisted:saved.assisted}
}

const [src,file]=process.argv.slice(2)
try{
  const raw=readFileSync(src,"utf8"), data=JSON.parse(raw)
  if(raw!==canonical(data))throw Error()
  console.log("Assistant verified",await verify(data,readFileSync(file,"utf8")))
}catch{
  console.error("Invalid source or receipt")
  process.exitCode=1
}
