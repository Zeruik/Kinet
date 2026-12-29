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
export {canonical,hash,inspect,windows,options}
