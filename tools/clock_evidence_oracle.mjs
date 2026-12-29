// Fixed synthetic control only. Never use this oracle as a general importer.
import {readFileSync} from "node:fs"
import {join} from "node:path"
import {createHash} from "node:crypto"
import assert from "node:assert/strict"
const dir=process.argv[2]
const get=name=>readFileSync(join(dir,name+".json"))
const sha=b=>createHash("sha256").update(b).digest("hex")
const encode=o=>Buffer.from(JSON.stringify(o,(_,v)=>v&&typeof v==="object"&&!Array.isArray(v)?
  Object.fromEntries(Object.keys(v).sort().map(k=>[k,v[k]])):v)+"\n")
const pin="29522c690b463871f7b509c00cfbbc4b946bd3836346880d0db6a42c4a1729da"
assert.equal(sha(get("indoor")),pin)
const data=JSON.parse(get("indoor"))
const session="0123456789abcdef".repeat(2),reader="desk-a",epoch=1
const decision=6000000
const intervals=t=>{
  const d=BigInt(t)-1000000n
  return [Number(2000000n+d*9999n/10000n),Number(2000100n+(d*10001n+9999n)/10000n)]
}
const features=[],review=[]
for(const {receipt:r,...src} of data.rows){
  const times={}
  let reason="missing_receipt"
  if(r){
    assert.deepEqual([r.session,r.reader,r.epoch,r.row_sha256],[session,reader,epoch,sha(encode(src))])
    for(const k of ["received","processed","ready"])if(r[k]!=null)times[k]=intervals(r[k])
    assert.ok(times.received[0]>=src.visible)
    if(!times.ready)reason="missing_ready"
    else if(times.ready[1]>decision && times.ready[0]<=decision)reason="ready_uncertain"
    else if(r.confirmed>decision)reason="confirmation_late"
    else {
      assert.ok(times.ready[1]<=r.confirmed)
      reason="eligible"
      features.push({...src,confirmed:r.confirmed,ready_interval:times.ready})
    }
  }
  review.push({seq:src.seq,reason,intervals:times})
}
const window={schema:"kinet.indoor-window/1",session,reader,epoch,decision,features}
const expected={schema:"kinet.indoor-review/1",input_sha256:pin,mapping:data.mapping,review,window,
  window_sha256:sha(encode(window))}
assert.deepEqual(features.map(x=>x.seq),[1,6])
for(const key of ["window","gui-window"])assert.deepEqual(get(key),encode(window))
for(const key of ["report","gui"])assert.deepEqual(get(key),encode(expected))
for(const key of ["late","unmapped"])assert.deepEqual(JSON.parse(get(key+"-report")).window.features,[])
console.log("Independent BigInt fixed control: both GUI and CLI artifacts matched",expected.window_sha256)
