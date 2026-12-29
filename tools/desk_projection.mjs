// Independent forward projection with integer microseconds, safe for validated Desk input limits.
function project(data,extra){
  const frames=Array.from({length:data.windows},(_,i)=>({
    start_ms:i*data.width_ms,decision_ms:(i+1)*data.width_ms,events:[]
  }))
  const c=data.clocks
  for(const o of data.rows){
    const f=frames[Math.floor(o.received_ms/data.width_ms)]
    if(!f)throw Error("outside review")
    const {source,epoch,seq,tick,received_ms,available_ms,confirmed_ms}=o
    const ppm=c.drift_ppm[source]+extra[source]
    const end=f.decision_ms
    const anchors=c.anchors.filter(a=>a.source===source && a.epoch===epoch &&
      a.confirmed_ms!==null && a.confirmed_ms<=end && a.tick<=tick).sort((a,b)=>a.tick-b.tick)
    let low=-Infinity,high=Infinity,consistent=true
    for(const a of anchors)for(const b of anchors)if(a.tick>b.tick){
      const dt=(a.tick-b.tick)*o.step_ms
      if(Math.abs(a.reference_us-b.reference_us-1000*dt)>a.error_us+b.error_us+Math.ceil(dt*ppm/1000))consistent=false
    }
    for(const a of anchors){
      const d=(tick-a.tick)*o.step_ms
      const spread=Math.ceil(d*ppm/1000)+a.error_us
      low=Math.max(low,a.reference_us+1000*d-spread)
      high=Math.min(high,a.reference_us+1000*d+spread)
    }
    let reason="included"
    if(!anchors.length)reason="no_anchor"
    else if(!consistent||low>high)reason="conflict"
    else if(low<0 || high>received_ms*1000)reason="invalid_time"
    else if(high<f.start_ms*1000)reason="late_arrival"
    else if(low<f.start_ms*1000 || high>=end*1000)reason="boundary"
    else if(o.value===null)reason="missing_value"
    else if(available_ms===null||available_ms>end)reason="pending_ready"
    else if(confirmed_ms===null||confirmed_ms>end)reason="pending_confirmation"
    else if(available_ms<received_ms || confirmed_ms<available_ms)reason="invalid_time"
    const r={source,epoch,seq,tick,received_ms,ppm,anchors,capture_us:anchors.length?[low,high]:null,reason}
    if(available_ms!==null && available_ms<=end)r.available_ms=available_ms
    if(confirmed_ms!==null && confirmed_ms<=end)r.confirmed_ms=confirmed_ms
    if(reason==="included"){r.value=o.value;r.unit=o.unit}
    f.events.push(r)
  }
  for(const f of frames)f.events.sort((a,b)=>a.source<b.source?-1:a.source>b.source?1:a.epoch-b.epoch||a.seq-b.seq)
  return {schema:"kinet.desk-approval/1",confirmed:true,clock_sha256:data.clock_sha256,extra_ppm:extra,frames}
}
function canonical(value){
  return JSON.stringify(value,(_,x)=>x && typeof x==="object" && !Array.isArray(x)
    ?Object.fromEntries(Object.keys(x).sort().map(k=>[k,x[k]])):x)+"\n"
}
export {project,canonical}
