// Independent, data-only recipient. No raw directories, external SDK, training or models.
import {readFileSync,lstatSync} from "node:fs"
import {createHash} from "node:crypto"
import {canonical} from "./desk_projection.mjs"
import {checkCut} from "./desk_dataset.mjs"
const sha=b=>createHash("sha256").update(b).digest("hex")
const digest=x=>sha(canonical(x))
function need(ok,msg="invalid evidence"){if(!ok)throw Error(msg)}
function fields(x,names){
  need(x&&typeof x==="object"&&!Array.isArray(x)&&
    canonical(Object.keys(x).sort())===canonical(names.split(" ").sort()),"schema")
}
function pin(x){need(typeof x==="string"&&/^[0-9a-f]{64}$/.test(x),"pin")}
function read(file,h,max){
  pin(h)
  const st=lstatSync(file)
  need(st.isFile()&&st.size<=max,"size")
  const buf=readFileSync(file)
  need(buf.length<=max&&sha(buf)===h,"file pin")
  return buf
}
function interval(s,key){
  const a=s[key],b=s.withdrawn_ms
  for(const t of [a,b])need(t===null||Number.isSafeInteger(t)&&t>=0&&t<=1e12,"time")
  need(b===null||a!==null&&b>a,"withdrawal")
}
function run(){
  const [manifest,file,source,expected,flag,previous,priorPin,...extra]=process.argv.slice(2)
  need(flag==="--authorized"&&!extra.length,"authorization unknown")
  const raw=read(manifest,expected,65536)
  const ticket=JSON.parse(raw)
  need(Buffer.from(canonical(ticket)).equals(raw),"canonical")
  fields(ticket,"schema sources approval cuts")
  const {sources,approval,cuts}=ticket
  fields(sources,"schema sessions")
  fields(approval,"schema scope source_sha256 approvals")
  need(ticket.schema==="kinet.tabletop-ticket/1"&&sources.schema==="kinet.tabletop-sources/1"&&
       approval.schema==="kinet.tabletop-approval/1"&&approval.scope==="synthetic-tabletop-inspection","profile")
  need(digest(sources)===source&&source===approval.source_sha256,"independent source")
  need(Array.isArray(cuts)&&cuts.length>=1&&cuts.length<=64)
  let last=0
  for(const d of cuts){
    fields(d,"at_ms digest")
    need(Number.isInteger(d.at_ms)&&d.at_ms>last&&d.at_ms<=64000&&d.at_ms%1000===0)
    pin(d.digest)
    last=d.at_ms
  }
  if(cuts.length>1){
    const before=read(previous,priorPin,65536)
    const old=JSON.parse(before)
    need(Buffer.from(canonical(old)).equals(before)&&old.schema===ticket.schema&&
      digest(old.sources)===source&&old.approval.scope===approval.scope&&
      old.approval.schema===approval.schema&&old.approval.source_sha256===source&&
      canonical(old.cuts)===canonical(cuts.slice(0,-1)),"previous locks differ")
    fields(old,"schema sources approval cuts")
    fields(old.approval,"schema scope source_sha256 approvals")
    const prev=old.approval.approvals
    need(Array.isArray(prev)&&prev.length===approval.approvals.length,"previous roster")
    for(const [i,a] of prev.entries()){
      const b=approval.approvals[i]
      fields(a,"session group split clock_sha256 approved_ms withdrawn_ms")
      interval(a,"approved_ms")
      for(const k of ["session","group","split","clock_sha256"])need(a[k]===b[k],"previous scope")
      for(const k of ["approved_ms","withdrawn_ms"])if(a[k]!==b[k])
        need(a[k]===null&&b[k]>old.cuts.at(-1).at_ms,"backdated approval")
    }
  }else need(previous===undefined&&priorPin===undefined,"unexpected branch restart")
  const head=cuts.at(-1).digest
  const bytes=read(file,head,4194304)
  const {count}=checkCut(bytes,head)
  const obj=JSON.parse(bytes)
  need(last===obj.cut_ms&&[sources.sessions,approval.approvals].every(a=>
    Array.isArray(a)&&a.length===obj.sessions.length),"roster")
  const sessions=obj.sessions.map((s,i)=>{
    const a=sources.sessions[i],b=approval.approvals[i]
    fields(a,"session group split clock_sha256 ledger_sha256 known_ms withdrawn_ms")
    fields(b,"session group split clock_sha256 approved_ms withdrawn_ms")
    for(const k of ["session","group","split"])need(a[k]===s[k]&&s[k]===b[k],"scope")
    pin(a.clock_sha256);pin(a.ledger_sha256)
    need(a.clock_sha256===b.clock_sha256,"clock")
    interval(a,"known_ms");interval(b,"approved_ms")
    const start=Math.max(a.known_ms??Infinity,b.approved_ms??Infinity)
    const stop=Math.min(a.withdrawn_ms??Infinity,b.withdrawn_ms??Infinity)
    const known=start<=last&&start<stop
    need(s.known_ms===(known?start:null)&&s.withdrawn_ms===(known&&stop<=last?stop:null),"approval")
    return {session:s.session,group:s.group,split:s.split,
      frames:s.frames.map(f=>[f.decision_ms,f.status,f.items.length])}
  })
  for(const {at_ms,digest:h} of cuts){
    const asOf=t=>t!==null&&t<=at_ms?t:null
    const prior=obj.sessions.map(s=>({...s,known_ms:asOf(s.known_ms),withdrawn_ms:asOf(s.withdrawn_ms),
      frames:s.frames.filter(f=>f.decision_ms<=at_ms)}))
    need(digest({...obj,sessions:prior,cut_ms:at_ms})===h,"prefix")
  }
  process.stdout.write(canonical({schema:"kinet.tabletop-received/1",source_sha256:source,
    ticket_sha256:expected,cut_sha256:head,at_ms:last,records:count,sessions}))
}
try{run()}catch(e){console.error("unknown / refused:",e.message);process.exitCode=1}
