import {project,canonical} from "./desk_projection.mjs"
import {readFileSync} from "node:fs"
import assert from "node:assert/strict"
import {webcrypto} from "node:crypto"
if(!globalThis.crypto)globalThis.crypto=webcrypto
// Independent replay for the fixed offline reset exercise, in receipt order.
const encode = s => new TextEncoder().encode(s)
async function digest(obj){
  const bytes = await globalThis.crypto.subtle.digest("SHA-256",encode(canonical(obj)))
  return Array.from(new Uint8Array(bytes),n=>n.toString(16).padStart(2,"0")).join("")
}
async function replayReset(data,choices){
  const hints={}, last={}, rows=[], held=[]
  for(const r of data.rows){
    const {source:s,received_ms:rx,tick,seq}=r
    const old=last[s]
    if(rx<3000 && old && tick<old.tick && seq<old.seq){
      const drop_ms=old.tick-tick
      hints[s]={rx,prior:old.received_ms,drop_ms,grade:drop_ms<500?"weak":"strong"}
    }
    last[s]=r
    if(hints[s] && rx<3000)held.push({source:s,received_ms:rx,reason:"pending_review"})
    else rows.push({...r,epoch:Number(Boolean(hints[s]) && choices[s]==="confirm")})
  }
  if(Object.keys(choices).sort().join()!=="light,mass" ||
    Object.values(choices).some(c=>!["confirm","reject"].includes(c)))throw Error("incomplete")
  const {frames}=project({...data,rows},{light:0,mass:0,surface:0})
  for(const r of held)frames[Math.floor(r.received_ms/1000)].events.push(r)
  for(const f of frames)f.events.sort((a,b)=>a.received_ms-b.received_ms)
  return {schema:"kinet.desk-reset-review/1",source_sha256:await digest(data),
    locked_sha256:await digest(frames.slice(0,3)),lock_ms:3000,hints,choices,frames}
}

const [source,review,pin]=process.argv.slice(2)
const raw=readFileSync(source,"utf8"), data=JSON.parse(raw)
assert.equal(raw,canonical(data))
assert.equal(await digest(data),pin)
assert.equal(data.schema,"kinet.desk-reset-demo/1")
const saved=readFileSync(review,"utf8")
const checked=await replayReset(data,JSON.parse(saved).choices)
assert.equal(canonical(checked),saved)
console.log("Reset independent replay",checked.choices,checked.locked_sha256)
