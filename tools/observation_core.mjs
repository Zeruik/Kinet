// Independent offline receiver for the unquoted ASCII climate CSV subset.
const utf = new TextEncoder()
const canonical = obj => JSON.stringify(obj, (_,v) =>
  v && typeof v==="object" && !Array.isArray(v)
    ? Object.fromEntries(Object.keys(v).sort().map(k=>[k,v[k]])) : v)+"\n"
async function digest(bytes){
  const hash=await crypto.subtle.digest("SHA-256",bytes)
  return Array.from(new Uint8Array(hash),b=>b.toString(16).padStart(2,"0")).join("")
}
function check(condition, reason="Invalid input / 输入不符"){
  if(!condition)throw new Error(reason)
}
function time(cell){
  check(/^(0|[1-9][0-9]{0,12})$/.test(cell) && +cell<=1e12,"bad_timestamp")
  return +cell
}
function convert(unit,cell,s){
  check(unit===s.unit,"unit_mismatch")
  check(cell.length,"missing_value")
  check(/^-?[0-9]{1,6}(\.[0-9]{1,6})?$/.test(cell),"bad_value")
  const [a,b=""]=cell.replace("-","").split(".")
  let n=(+a*1000000 + Number(b.padEnd(6,"0")))*(cell.startsWith("-")?-1:1)
  if(unit==="K")n-=273150000
  if(unit==="fraction")n*=100
  check(s.kind==="temperature"?n>=-273150000:n>=0&&n<=100000000,"bad_value")
  return String(n/1000000)
}
function stream(lines,map){
  const groups=new Map(map.groups.map(g=>[g,new Map(Object.keys(map.sources).map(n=>[n,[]]))]))
  const seen=new Set()
  lines.forEach((line,i)=>{
    const fields=line.split(",")
    const [g,n,seq,tick,unit,value,rx,ready,proof]=fields
    const rows=groups.get(g)?.get(n)
    check(fields.length===9 && rows,"Row / 行 "+(i+1))
    const key=[g,n,seq].join(",")
    check(!seen.has(key),"Duplicate / 序号重复 "+(i+1))
    seen.add(key)
    const r={row:i+1,seq:time(seq)}, s=map.sources[n]
    rows.push(r)
    try{
      const center=time(tick)*(s.tick_unit==="s"?1000:1)+s.offset_ms
      const lo=center-s.error_ms, hi=center+s.error_ms, received=time(rx)
      check(lo>=0 && hi<=received && received>=(rows.rx??-1),"bad_timestamp")
      rows.rx=received
      check(+tick>(rows.high??-1),"clock_regression")
      rows.high=+tick
      Object.assign(r,{tick:+tick,capture_ms:[lo,hi],received_ms:received})
      const v=convert(unit,value,s)
      check(ready,"unknown_availability")
      const available=time(ready)
      check(proof,"unknown_confirmation")
      const confirmed=time(proof)
      check(received<=available && available<=confirmed,"bad_timestamp")
      Object.assign(r,{value:v,available_ms:available,confirmed_ms:confirmed})
    }catch(e){r.issue=e.message}
  })
  return groups
}
function latest(rows,t,age){
  let rejected
  for(let i=rows.length-1;i>=0;i--){
    const r=rows[i]
    if(!r.capture_ms||r.capture_ms[1]>t||t-r.capture_ms[0]>age)continue
    if(!r.issue && r.confirmed_ms<=t)return {state:"ok",...r}
    if(!rejected){
      const {row,capture_ms,received_ms,available_ms,confirmed_ms}=r
      rejected={row,capture_ms,received_ms,available_ms,confirmed_ms,
        state:r.issue||(available_ms>t?"not_ready":"late_confirmation")}
    }
  }
  return rejected||{state:"no_fresh_sample"}
}
async function recalculate(bytes,map){
  const text=new TextDecoder("utf-8",{fatal:true}).decode(bytes)
  check(!/[^ -~\r\n]|"|\r(?!\n)/.test(text),"Use plain ASCII CSV / 请用无引号 ASCII CSV")
  const lines=text.replace(/\r/g,"").split("\n").filter(Boolean)
  check(lines.shift()==="group,source,seq,tick,unit,value,received_ms,available_ms,confirmed_ms" && lines.length<=4096)
  const groups=[],features=[]
  for(const [group,streams] of stream(lines,map)){
    const issues=[],counts={},records=Object.create(null),decisions=[]
    for(const [source,rows] of streams){
      records[source]=rows.length
      for(const {issue,row,seq} of rows)if(issue)issues.push({source,row,seq,issue})
    }
    for(const t of map.decisions_ms){
      const sources={}
      for(const [source,rows] of streams)
        sources[map.sources[source].kind]={source,...latest(rows,t,map.max_age_ms)}
      const entry={decision_ms:t,sources,outcome:"missing"}
      const {temperature:x,humidity:y}=sources
      if(x.state==="ok" && y.state==="ok"){
        const [a,b]=x.capture_ms,[c,d]=y.capture_ms
        const lo=Math.max(0,a-d,c-b),hi=Math.max(b-c,d-a)
        entry.skew_ms=[lo,hi]
        entry.outcome=hi<=map.max_skew_ms?"matched":lo>map.max_skew_ms?"outside":"uncertain"
        if(entry.outcome==="matched")features.push({group,decision_ms:t,temperature_Cel:x.value,humidity_pct:y.value})
      }
      decisions.push(entry)
      counts[entry.outcome]=(counts[entry.outcome]||0)+1
    }
    groups.push({group,issues,records,counts,decisions})
  }
  const config=canonical(map), rows=features.map(canonical).join("")
  const result={schema:"kinet.climate-review/1",groups,mapping:map,units:{humidity:"%RH",temperature:"Cel"},
    data_sha256:await digest(bytes),map_sha256:await digest(utf.encode(config)),features_sha256:await digest(utf.encode(rows))}
  return {result,config,rows}
}
export {recalculate,canonical}
