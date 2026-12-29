// Offline consumer. Only the causal cut and independently supplied digest are needed.
import {pathToFileURL} from "node:url"
import {readFileSync,lstatSync} from "node:fs"
import {createHash} from "node:crypto"
import {canonical,project} from "./desk_projection.mjs"
function need(value,why="invalid record"){if(!value)throw Error(why)}
const sha=b=>createHash("sha256").update(b).digest("hex")
function keys(o,fields){
  need(o&&typeof o==="object"&&!Array.isArray(o)&&
    canonical(Object.keys(o).sort())===canonical(fields.split(" ").sort()),"fields")
}
function int(x,lo=0,hi=1e12){need(Number.isSafeInteger(x)&&lo<=x&&x<=hi,"range");return x}
function id(x){need(typeof x==="string"&&/^[a-z][a-z0-9]{0,19}$/.test(x),"id")}
const units=new Map([["mass","g"],["surface","mCel"],["light","lx"]])
const scales=new Map([["ms",1],["cs",10],["s",1000]])
export function checkCut(raw,pin){
  need(raw.length<=4194304&&sha(raw)===pin,"cut digest")
  const obj=JSON.parse(raw.toString("utf8"))
  need(obj.schema==="kinet.tabletop-causal/1"&&obj.policy==="desk-clock/1+review/1+group-cut/1","causal schema required")
  need(Buffer.from(canonical(obj)).equals(raw),"noncanonical")
  keys(obj,"schema policy cut_ms sessions")
  const cut=int(obj.cut_ms,1000,64000)
  need(cut%1000===0&&Array.isArray(obj.sessions)&&obj.sessions.length>=2&&obj.sessions.length<=16)
  const sessions=new Set(),groups=new Map(),rows=new Map()
  let count=0
  for(const s of obj.sessions){
    keys(s,"session group split known_ms withdrawn_ms frames")
    id(s.session);id(s.group)
    need(!sessions.has(s.session)&&["development","holdout"].includes(s.split),"scope")
    sessions.add(s.session)
    need(!groups.has(s.group)||groups.get(s.group)===s.split,"group leakage")
    groups.set(s.group,s.split)
    const from=s.known_ms,to=s.withdrawn_ms
    if(from!==null)int(from,0,cut)
    if(to!==null){need(from!==null);int(to,from+1,cut)}
    need(Array.isArray(s.frames)&&s.frames.length===cut/1000)
    const seen=new Set(),domains=new Map(),anchors=new Map()
    for(const [i,f] of s.frames.entries()){
      keys(f,"decision_ms status items")
      const t=(i+1)*1000
      const status=from===null||from>t?"unknown":to!==null&&to<=t?"withdrawn":"active"
      need(f.status===status&&f.decision_ms===t&&Array.isArray(f.items))
      need(status==="active"||!f.items.length,"inactive")
      for(const x of f.items){
        keys(x,"row proof tick_unit anchors ppm capture_us")
        const r=x.row,p=x.proof
        keys(r,"source epoch seq tick unit value received_ms available_ms")
        keys(p,"source epoch seq row_sha256 confirmed_ms")
        const k=r.source,ep=int(r.epoch,0,15),seq=int(r.seq)
        need(units.get(k)===r.unit&&units.has(k)&&p.source===k&&p.epoch===ep&&p.seq===seq)
        const uid=[k,ep,seq].join("/"),digest=sha(canonical(r))
        need(!seen.has(uid)&&seen.size<512&&digest===p.row_sha256,"binding")
        seen.add(uid)
        need(!rows.has(digest)||rows.get(digest)===s.split,"copied record")
        rows.set(digest,s.split)
        const step=scales.get(x.tick_unit),ppm=int(x.ppm,0,10000)
        need(step&&int(r.tick)*step<=1e9)
        const domain=k+"/"+ep,spec=step+"/"+ppm
        need(!domains.has(domain)||domains.get(domain)===spec)
        domains.set(domain,spec)
        int(r.value,k==="surface"?-273150:0,1e9)
        int(r.received_ms,t-1000,t-1);int(r.available_ms,r.received_ms,t)
        int(p.confirmed_ms,r.available_ms,t)
        need(Array.isArray(x.anchors)&&x.anchors.length>0&&x.anchors.length<=32)
        let prev=-1
        for(const a of x.anchors){
          keys(a,"source epoch tick reference_us error_us confirmed_ms")
          need(a.source===k&&a.epoch===ep)
          prev=int(a.tick,prev+1,r.tick)
          const id=domain+"/"+a.tick
          need(!anchors.has(id)||canonical(anchors.get(id))===canonical(a),"conflicting shared anchor")
          anchors.set(id,a)
          need(anchors.size<=32,"anchor limit")
          need(int(a.reference_us)+int(a.error_us,0,1e6)<=1000*int(a.confirmed_ms,0,t),"anchor")
        }
        const data={width_ms:1000,windows:i+1,clocks:{anchors:x.anchors,drift_ppm:{[k]:ppm}},
          rows:[{...r,confirmed_ms:p.confirmed_ms,step_ms:step}]}
        const e=project(data,{[k]:0}).frames[i].events[0]
        need(e.reason==="included"&&canonical(e.capture_us)===canonical(x.capture_us),"projection")
        count++
      }
    }
    for(const f of s.frames)for(const x of f.items){
      const eligible=[...anchors.values()].filter(a=>a.source===x.row.source&&a.epoch===x.row.epoch&&
        a.tick<=x.row.tick&&a.confirmed_ms<=f.decision_ms).sort((a,b)=>a.tick-b.tick)
      need(canonical(eligible)===canonical(x.anchors),"missing shared anchor")
    }
  }
  need(new Set(groups.values()).size===2,"split")
  return {groups:groups.size,sessions:sessions.size,count}
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href)try{
  const [path,pin]=process.argv.slice(2)
  const st=lstatSync(path)
  need(st.isFile()&&st.size<=4194304,"file")
  console.log(JSON.stringify(checkCut(readFileSync(path),pin)))
}catch(e){console.error("Refused:",e.message);process.exitCode=1}
