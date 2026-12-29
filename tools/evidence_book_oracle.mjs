// Independent BigInt oracle for the frozen indoor scenario only.
import {createHash} from "node:crypto"
import {readFileSync} from "node:fs"
import {join} from "node:path"
import assert from "node:assert/strict"

const read=k=>readFileSync(join(process.argv[2],k+".json"))
const canon=x=>Buffer.from(JSON.stringify(x,(_,v)=>v&&typeof v==="object"&&!Array.isArray(v)
  ? Object.fromEntries(Object.keys(v).sort().map(k=>[k,v[k]])):v)+"\n")
const digest=x=>createHash("sha256").update(x).digest("hex")
const hash=x=>digest(canon(x))
const raw=read("book")
assert.equal(digest(raw),"2466fd9c5d923e08b45a467b2ec31f845876762075e6baa4d0c799d2fda3a454")
const {base,changes}=JSON.parse(raw)
const session="0123456789abcdef".repeat(2),reader="desk-a",epoch=1
const times=[6000000,6150000,6200000,6300000,6500000,6600000,7000000]
const timeline=[],base_sha256=hash(base),revised=new Map()
let head=base_sha256,j=0
for(const [i,decision] of times.entries()){
  while(j<changes.length&&changes[j].at<=decision){
    const e=changes[j++]
    assert.deepEqual([e.session,e.reader,e.epoch,e.previous],[session,reader,epoch,head])
    head=hash(e)
    const {seq,at,op,replacement}=e
    if(seq===0)base.mapping=replacement
    else {base.rows[seq-1].receipt=replacement;revised.set(seq,at)}
    timeline.push({seq,at,op,head})
  }
  const features=[],review=[],mapping=base.mapping
  for(const {receipt:r,...src} of base.rows){
    const {seq}=src
    const intervals={},changed=revised.get(seq)??null,confirmed=r?.confirmed??null
    let reason
    if(!r)reason=changed?"withdrawn":"missing_receipt"
    else if(!mapping)reason="mapping_suspended"
    else {
      assert.equal(r.row_sha256,hash(src))
      for(const k of ["received","processed","ready"]){
        if(r[k]===null)continue
        const dt=BigInt(r[k]-1000000)
        intervals[k]=[2000000+Number(dt*9999n/10000n),mapping.upper+Number((dt*10001n+9999n)/10000n)]
      }
      assert.ok(src.visible<=intervals.received[0]&&mapping.known<=decision)
      if(!intervals.ready)reason="missing_ready"
      else if(intervals.ready[1]>decision)reason="ready_uncertain"
      else if(intervals.ready[1]>confirmed)reason="confirmation_conflict"
      else if(confirmed>decision)reason="confirmation_late"
      else {reason="eligible";features.push({...src,confirmed,ready_interval:intervals.ready})}
    }
    review.push({seq,intervals,reason,changed,confirmed})
  }
  const window={schema:"kinet.indoor-window/1",session,reader,epoch,decision,features}
  const assessment={schema:"kinet.indoor-review/1",input_sha256:hash(base),mapping,review,
    window,window_sha256:hash(window)}
  const lock={schema:"kinet.indoor-lock/1",head,timeline,base_sha256,assessment}
  assert.deepEqual(read("lock"+i),canon(lock))
  assert.deepEqual(read("window"+i),canon(window))
  if(i===2&&process.argv.includes("--tk")){
    assert.deepEqual(read("gui-lock"),canon(lock))
    assert.deepEqual(read("gui-window"),canon(window))
  }
  console.log(decision,features.map(r=>r.seq).join(",")||"empty",hash(lock).slice(0,16))
}
