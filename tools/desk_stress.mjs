import {canonical,hash,inspect,windows,options} from "./desk_signal.mjs"
// Independent verifier for the pinned K44 tabletop pack.
import {readFileSync} from "node:fs"
import assert from "node:assert/strict"
import {webcrypto} from "node:crypto"
if(!globalThis.crypto)globalThis.crypto=webcrypto

const pin="5a41a36bb275ff3fe467b3b42ec44953df32215581f86e01dd88802612458f49"
async function receipt(source,actions){
  if(await hash(source)!==pin || actions.length!==source.runs.length)throw Error("source")
  const reports=await Promise.all(source.runs.map(async(run,i)=>{
    const hint=inspect(run),action=actions[i]
    if(!options(hint.state).includes(action))throw Error("invalid choice")
    const frames=windows(run,action)
    return {hint,action,frames,locked:await hash(frames.slice(0,60))}
  }))
  return {schema:"kinet.desk-stress/1",source_sha256:pin,lock_ms:60000,threshold_us:150000,reports}
}
async function verify(data,raw){
  const actions=JSON.parse(raw).reports.map(x=>x.action)
  if(canonical(await receipt(data,actions))!==raw)throw Error("receipt")
  return actions
}

const [src,file]=process.argv.slice(2)
const raw=readFileSync(src,"utf8"), data=JSON.parse(raw)
assert.equal(raw,canonical(data))
console.log("Stress independent replay", (await verify(data,readFileSync(file,"utf8"))).join(" "))
