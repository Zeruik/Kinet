// Standalone synthetic timing trial. Truth is compared after causal decisions.
import {t} from "./locale.js";

const scenarios=["clean","none","single","outage","outlier","reset","reorder","reversal"];
const colors={qualified:"#36d4cc",provisional:"#f2b568",unknown:"#ff989c"};

export function createTiming({$,api,task,button,fmt,num,time,option,kv,panel,cards,esc}){
  let experiment,points,index=0;
  const us=n=>n==null?"—":fmt(n/1000,2);
  const pct=n=>n==null?"—":fmt(n*100,1);
  const known=p=>p.estimate_ns!=null;
  const scenarioText=key=>t("trial_"+key);
  const bounds=p=>[p.lo_ns-p.truth,p.hi_ns-p.truth];
  const ready=()=>!!experiment;
  async function load(scenario,drift_ppm){
    const result=await api("clock",{scenario,drift_ppm});
    experiment=result;
    points=result.decisions.filter(r=>r.kind==="event").map(p=>({...p,truth:result.truth_ns[p.ordinal]}));
    index=points.findIndex(p=>p.received_ns>=5.5e9);
    if(index<0)index=0;
  }

  function save(key){
    const data=experiment[key].map(row=>JSON.stringify(row)+"\n");
    const link=document.createElement("a");
    link.href=URL.createObjectURL(new Blob(data,{type:"application/x-ndjson"}));
    link.download=`kinet-clock-${experiment.metrics.scenario}-${key}.jsonl`;
    document.body.append(link);link.click();link.remove();
    setTimeout(()=>URL.revokeObjectURL(link.href),30000);
  }

  function describe(){
    const p=points[index];
    const error=known(p)?us(p.estimate_ns-p.truth)+" µs":"—";
    $("timing-detail").innerHTML=`<div class="timing-stamp">
      <span class="tag ${p.state}">${t(p.state)}</span>
      <span class="mono">${time(p.received_ns)}</span></div>
      ${kv("device",p.device+" / "+p.epoch)}
      ${kv("counter",p.n+" · r"+p.revision)}
      ${kv("clockReason",p.reason)}
      ${kv("timeError",error)}
      ${kv("uncertainty",known(p)?us(p.width_ns)+" µs":"—")}
      ${kv("estDrift",p.drift_ppm==null?"—":fmt(p.drift_ppm,2)+" ppm")}
      ${kv("anchorSet",p.anchor_ids.join(" ")||"—")}`;
    $("lab-index").textContent=(index+1)+" / "+points.length;
    const c=$("timing-chart");
    c.setAttribute("aria-valuenow",String(index));
    c.setAttribute("aria-valuetext",time(p.received_ns)+" "+t(p.state)+" "+error);
    $("lab-prev").disabled=!index;$("lab-next").disabled=index===points.length-1;
  }

  function paint(){
    const c=$("timing-chart");
    if(!c||!ready()||!c.clientWidth)return;
    const w=c.clientWidth,h=c.clientHeight,dpr=Math.min(devicePixelRatio||1,2);
    const a=c.getContext("2d");
    if(c.width!==Math.round(w*dpr)||c.height!==Math.round(h*dpr)){
      c.width=Math.round(w*dpr);c.height=Math.round(h*dpr);
    }
    a.setTransform(dpr,0,0,dpr,0,0);
    a.clearRect(0,0,w,h);
    const L=w<420?53:67,R=w-20,T=32,B=h-66;
    const span=Math.max(12.02e9,points.at(-1).received_ns);
    const x=ns=>L+(R-L)*ns/span;
    const largest=Math.max(100000,...points.filter(known).flatMap(p=>bounds(p).map(Math.abs)));
    const step=10**Math.floor(Math.log10(largest));
    const limit=Math.ceil(largest/step*2)*step/2;
    const y=v=>T+(B-T)*(.5-v/(2*limit));
    const stroke=(x1,y1,x2,y2,color,width=1)=>{
      a.beginPath();a.moveTo(x1,y1);a.lineTo(x2,y2);
      a.strokeStyle=color;a.lineWidth=width;a.stroke();
    };
    a.font="12px Consolas, monospace";
    a.textAlign="right";a.textBaseline="middle";
    for(const ratio of [-1,-.5,0,.5,1]){
      const v=ratio*limit;
      stroke(L,y(v),R,y(v),ratio===0?"#496384":"#25364e");
      a.fillStyle="#99acc5";a.fillText(String(v/1e3),L-9,y(v));
    }
    a.fillText("µs",L-9,13);
    a.textAlign="center";
    for(let sec=0;sec<=12;sec+=w<500?3:2){
      const at=x(sec*1e9);
      stroke(at,T,at,B,"#22344d");
      a.fillStyle="#99acc5";a.fillText(sec+"s",at,h-15);
    }
    // Each colored cell spans only its arrival sample's neighbourhood.
    for(let i=0;i<points.length;i++){
      const p=points[i],pos=x(p.received_ns),q=points[i-1];
      const next=points[i+1];
      const left=q?(x(q.received_ns)+pos)/2:L;
      const right=next?(x(next.received_ns)+pos)/2:R;
      const color=colors[p.state];
      a.fillStyle=color;a.fillRect(left,B+12,Math.max(right-left,.4),5);
      if(!known(p))continue;
      const [lo,hi]=bounds(p);
      a.fillStyle=color+"33";a.fillRect(left,y(hi),right-left,Math.max(.8,y(lo)-y(hi)));
      if(q&&known(q)&&q.epoch===p.epoch&&p.received_ns-q.received_ns<8e7){
        stroke(x(q.received_ns),y(q.estimate_ns-q.truth),pos,y(p.estimate_ns-p.truth),color,1.8);
      }else{
        a.fillStyle=color;a.fillRect(pos-1,y(p.estimate_ns-p.truth)-1,2,2);
      }
    }
    for(const a0 of experiment.records){
      if(a0.kind==="anchor")stroke(x(a0.received_ns),B+25,x(a0.received_ns),B+31,"#b298ff",1.7);
      if(a0.kind==="reset"){
        const pos=x(a0.received_ns);
        a.setLineDash([3,4]);stroke(pos,T,pos,B,"#ff989c");a.setLineDash([]);
        a.fillStyle="#ff989c";a.fillText(t("epochReset"),pos,14);
      }
    }
    const p=points[index],x0=x(p.received_ns);
    stroke(x0,T,x0,B+32,"#ecf3fd",1.2);
    if(known(p)){
      a.fillStyle=colors[p.state];a.strokeStyle="#f6ffff";a.lineWidth=2;
      a.beginPath();a.arc(x0,y(p.estimate_ns-p.truth),4.4,0,Math.PI*2);a.fill();a.stroke();
    }
    if(!points.some(known)){
      a.fillStyle="#c9d6e6";a.font="14px system-ui";
      a.fillText(t("noAnchors"),(L+R)/2,y(0)-18);
    }
    c.onpointerdown=e=>{
      const actual=(e.clientX-c.getBoundingClientRect().left-L)/(R-L)*span;
      let candidate=0;
      for(let i=1;i<points.length;i++){
        if(Math.abs(points[i].received_ns-actual)<Math.abs(points[candidate].received_ns-actual))candidate=i;
      }
      choose(candidate);
    };
  }
  function choose(value){
    index=Math.max(0,Math.min(points.length-1,value));
    describe();paint();
  }
  function render(){
    const m=experiment.metrics;
    const legend=Object.keys(colors).map(key=>
      `<span class="state-key ${key}">${t(key)} · ${m[key]}</span>`).join("");
    const controls=`<div class="trial-bar pane">
      <label>${t("scenario")}<select id="scenario">${scenarios.map(key=>option(key,scenarioText(key))).join("")}</select></label>
      <label>${t("simDrift")}<select id="drift">${[-250,0,250].map(n=>option(n,(n>0?"+":"")+n+" ppm")).join("")}</select></label>
      ${button("save-clock-input","trialInput","","download")}
      ${button("save-clock-output","trialOutput","","download")}</div>`;
    const metrics=cards([
      ["eligible",num(m.qualified)+" / "+num(m.events),"","cyan"],
      ["p95error",us(m.p95_abs_error_ns),m.p95_abs_error_ns==null?"":"µs"],
      ["coverage",pct(m.coverage),m.coverage==null?"":"%","violet"],
      ["withheld",pct(m.withheld_fraction),"%"]
    ]);
    const header=`<div class="time-keys">${legend}</div>`;
    const controls2=`<div class="lab-steps">
      <button id="lab-prev" aria-label="${t("previous")}">←</button>
      <span class="mono" id="lab-index"></span>
      <button id="lab-next" aria-label="${t("nextPage")}">→</button></div>`;
    const chart=panel("timeError",
      `<canvas id="timing-chart" role="slider" tabindex="0" aria-label="${t("timeError")}" aria-valuemin="0" aria-valuemax="${points.length-1}"></canvas>
       <div class="time-caption">${t("bandGuide")}</div>`,header);
    const paired=m.paired_offset_only_p95_ns==null?"—":us(m.paired_offset_only_p95_ns)+" µs";
    const recovery=m.recovery.delay_ns==null?"—":fmt(m.recovery.delay_ns/1e9)+" s";
    $("timing").innerHTML=controls+metrics+`<div class="lab-grid">
      <div class="stack">${chart}
        <section class="pane pad explanation"><h2>${scenarioText(m.scenario)}</h2>
          <p>${t("explain_"+m.scenario)}</p>
          <p>${t("qualifiedHint")}</p>
        </section>
      </div>
      <div class="stack">
        ${panel("decision",`<div class="pad" id="timing-detail"></div>`,controls2)}
        <section class="pane pad experiment-baseline">
          ${kv("offsetPair",paired)}${kv("clockRecovery",recovery)}
        </section>
      </div></div>`;
    $("scenario").value=m.scenario;$("drift").value=String(m.drift_ppm);
    $("scenario").onchange=$("drift").onchange=()=>task(async()=>{
      try{await load($("scenario").value,+$("drift").value)}
      finally{render()}
    });
    $("lab-prev").onclick=()=>choose(index-1);$("lab-next").onclick=()=>choose(index+1);
    $("timing-chart").onkeydown=e=>{
      const actions={Home:0,End:points.length-1,ArrowLeft:index-1,ArrowRight:index+1};
      if(Object.hasOwn(actions,e.key)){e.preventDefault();choose(actions[e.key])}
    };
    $("save-clock-input").onclick=()=>save("records");
    $("save-clock-output").onclick=()=>save("decisions");
    describe();paint();
  }
  return {load,render,paint,ready};
}
