// Independent verifier for the pinned K44 tabletop pack.
import {readFileSync} from "node:fs"
import assert from "node:assert/strict"
import {webcrypto} from "node:crypto"
if(!globalThis.crypto)globalThis.crypto=webcrypto

const pin="5a41a36bb275ff3fe467b3b42ec44953df32215581f86e01dd88802612458f49"
const canonical=o=>JSON.stringify(o,(_,v)=>v && typeof v==="object" && !Array.isArray(v)
  ?Object.fromEntries(Object.keys(v).sort().map(k=>[k,v[k]])):v)+"\n"
async function hash(o){
  const d=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(canonical(o)))
  return Array.from(new Uint8Array(d),v=>v.toString(16).padStart(2,"0")).join("")
}
function bounds(t,anchor){
  const a=anchor??(t>=50000?{t:50000,us:50050000}:{t:0,us:0})
  const dt=t-a.t, mid=a.us+1000*dt, radius=100+dt
  return [mid-radius,mid+radius]
}
function suspect(r){return r.rx*1000-bounds(r.t)[1]>150000}
function inspect(run){
  const prefix=run.rows.filter(r=>r.rx<60000)
  const drops=prefix.filter((r,i)=>i && r.t<prefix[i-1].t && r.q<prefix[i-1].q).length
  const streak=Math.max(...prefix.map(suspect).map(x=>x?"1":"0").join("").split("0").map(s=>s.length))
  const p=run.probe,alert=!!(drops||streak)
  let gap_us=null
  if(p && p.at<=60000){
    const [l,h]=bounds(p.t)
    gap_us=Math.max(0,l-(p.us+100),p.us-100-h)
  }
  const state=!alert?(gap_us?"conflict":"quiet"):gap_us===null?"unknown":
    streak>=2 && gap_us>150000?"candidate":"unconfirmed"
  return {drops,streak,gap_us,alert,state}
}
function options(s){
  if(s==="candidate")return ["hold","keep","split"]
  if(["conflict","unknown"].includes(s))return ["hold","keep"]
  return ["keep"]
}
function windows(run,action){
  const frames=Array.from({length:120},()=>[])
  for(const r of run.rows){
    const i=Math.floor(r.rx/1000),end=1000*(i+1)
    let a,reason
    if(i<60){
      if(suspect(r))reason="suspect"
    }else if(action==="hold")reason="held"
    else if(action==="split"){
      a=run.probe
      if(!a || a.at>end || a.t>r.t)reason="no_anchor"
    }
    const [l,h]=bounds(r.t,a)
    if(!reason){
      if(l<i*1000000 || h>1000*r.rx || h>=1000*end)reason="outside_bin"
      else if(r.v===null)reason="missing"
      else if(r.proof===null || r.proof>end || r.ready>r.proof || r.ready<r.rx)reason="pending"
    }
    frames[i].push(reason?[r.rx,reason]:[r.rx,"ok",l,h,r.v])
  }
  return frames
}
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
