// Independent fixed-room oracle. No SDK, runtime clock or external dependencies.
const file="820140ad08a68bb65303e1c8e534ce2c4f1b073e752c6c46e4abab645aa2810f"
const body="5c1b1d10530eba14e2b1d10729cdd8e458f42379bf6a2080b3a2fc847fcda7aa"
const bytes=s=>new TextEncoder().encode(s)
const line=x=>JSON.stringify(x,(_,v)=>v&&typeof v==="object"&&!Array.isArray(v)?
  Object.fromEntries(Object.keys(v).sort().map(k=>[k,v[k]])):v)+"\n"
const hex=a=>Array.from(a,x=>x.toString(16).padStart(2,"0")).join("")
const hash=async a=>hex(new Uint8Array(await crypto.subtle.digest("SHA-256",a)))
function check(ok,why){if(!ok)throw Error(why)}
async function review(raw,data,markers,session,reader,pin){
  check(["ordinary","humidity","lagging"].includes(reader)&&/^[a-f0-9]{32}$/.test(session),"session / reader")
  check(data.length<=16384&&markers.length<=504&&markers.length%36===0,"size")
  check(await hash(raw)===file,"archive")
  const kind=reader==="humidity"?2:1, binding=["RDJ1",body,session,reader,kind]
  const events=await hash(data),marks=await hash(markers)
  check(await hash(bytes(line([...binding,file,events,marks])))===pin,"独立摘要不符 / pin")
  const rows=Array.from({length:kind===1?6:3},(_,i)=>({seq:i+1,delivery:"unknown",
    processing:"unknown",at_sim_ns:null,offer_elapsed_ns:null,ack_elapsed_ns:null,predictor_available_ns:null}))
  const base={generation:1,kind,session,reader}
  let offset=0,through=0,pending=null,terminal=null,t=0,clock=0
  check(data.every(b=>b<128),"ASCII")
  for(let i=0;i<markers.length;i+=36){
    const end=new DataView(markers.slice(i,i+4).buffer).getUint32(0)
    const frame=data.slice(offset,end)
    check(end>offset&&end<=data.length&&await hash(frame)===hex(markers.slice(i+4,i+36)),"marker")
    offset=end
    const text=new TextDecoder().decode(frame)
    if(!i){check(text===line(binding),"slot");continue}
    check(!terminal,"terminal")
    const [ns,e]=JSON.parse(text)
    check(Number.isSafeInteger(ns)&&ns>=clock,"elapsed")
    clock=ns
    const event=e.event
    if(event==="processed"){
      check(pending&&text===line([ns,{...base,event,schema:"RDR1",seq:pending.seq}]),"ack")
      pending.processing="confirmed";pending.ack_elapsed_ns=String(ns);pending=null
      continue
    }
    pending=null
    const at=e.at
    check(Number.isSafeInteger(at)&&at>=t,"sim_ns")
    t=at
    const op={...base,schema:"RFM1",at,event}
    if(event==="revoked"||event==="end"){
      if(event==="end"){
        check(through===rows.length&&at>=51000000,"early end")
        Object.assign(op,{through,sha256:body})
      }else Object.assign(op,{cursor:through,through,missing:{}})
      terminal=event
    }else{
      const seq=through+1,last=event==="gap"?e.last:seq
      check(Number.isInteger(last)&&seq<=last&&last<=rows.length,"sequence")
      const capture=(last-1)*kind*10000000,visible=capture+(kind===1&&last===4?8000000:1000000)
      check(at>=visible,"visibility")
      if(event==="gap"){
        const causes=e.causes
        let total=0
        for(const [k,v] of Object.entries(causes)){
          check(["overflow","closed","paused"].includes(k)&&Number.isSafeInteger(v)&&v>0,"cause")
          total+=v
        }
        check(total===last-through,"gap count")
        Object.assign(op,{first:seq,last,causes})
      }else if(at>=capture+8000000){
        Object.assign(op,{event:"expired",seq,reason:visible>=capture+8000000?"source_late":"queue_age"})
      }else{
        pending=rows[through]
        Object.assign(op,{event:"observation",seq,row:{schema:"RN1",source:"lab",event:"measurement",
          kind,seq,capture,visible,at:visible,value:(kind===1?21000:45000)+100*through,unit:kind===1?"mC":"m%RH"}})
      }
      for(const r of rows.slice(through,last)){
        Object.assign(r,{delivery:pending?"delivered":op.event,processing:pending?"unknown":"not_invoked",
          at_sim_ns:String(at),offer_elapsed_ns:String(ns)})
        if(op.reason)r.reason=op.reason
      }
      through=last
    }
    check(text===line([ns,op]),"event mismatch")
  }
  check(terminal&&offset===data.length,"incomplete")
  return {schema:"kinet.rdj1-review/1",binding,pin,archive:file,events,marks,terminal,
    current:"unknown",causal_features:0,rows}
}
// NODE ONLY
import {readFileSync, lstatSync} from "node:fs"
import {webcrypto} from "node:crypto"
if(!globalThis.crypto)globalThis.crypto=webcrypto
function load(path,max){
  const info=lstatSync(path)
  check(info.isFile()&&info.size<=max,"file size")
  return new Uint8Array(readFileSync(path))
}
try{
  const [root,id,slot,pin,report]=process.argv.slice(2)
  check(["ordinary","lagging","humidity"].includes(slot),"reader")
  const folder=root+"/"+slot+"/"
  const result=await review(load(root+"/archive.rn1",389),load(folder+"events",16384),load(folder+"marks",504),id,slot,pin)
  check(Buffer.from(load(report,8192)).equals(Buffer.from(line(result))),"report mismatch")
  console.log("RDJ1 verified",slot,result.terminal)
}catch(e){console.error("RDJ1 refused",e.message);process.exitCode=1}
