import {lang,t,translate} from "./locale.js";
import {createReview} from "./review.js";
import {createTiming} from "./timing.js";
import {channels,clamp,plane,image,wave,cursor,frameIndex,errorPlot} from "./plots.js";

const $ = id => document.getElementById(id);
const names=Object.keys(channels);
const axes={
  encoder:{x:"X · m",y:"Y · m",vx:"Vₓ · m/s",vy:"Vᵧ · m/s"},
  imu:{ax:"aₓ · m/s²",ay:"aᵧ · m/s²"},vision:{cx:"Cₓ · m",cy:"Cᵧ · m"},telemetry:{battery:"%"}
};
const icons={
  timing:"M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0ZM12 6v6l4 2",
  archive:"M3 4h18v5H3ZM5 9v11h14V9m-9 4h4",
  undo:"M8 4L3 9l5 5M3 9h12a6 6 0 0 1 0 12H9",
  redo:"M16 4l5 5-5 5M21 9H9a6 6 0 0 0 0 12h6",
  replay:"M2 12h4l3-8 5 16 3-8h5",
  data:"M4 6c0-5 16-5 16 0s-16 5-16 0v12c0 5 16 5 16 0V6M4 12c0 5 16 5 16 0",
  learn:"M4 19V5m0 14h16M7 14l4-4 3 2 6-7m-4 0h4v4",
  deploy:"M3 7l9-5 9 5-9 5zM3 7v10l9 5 9-5V7m-9 5v10m-4-17 9 5",
  folder:"M3 19V5h7l2 3h9v3H6l-3 8h15l3-8",
  help:"M21.5 12a9.5 9.5 0 1 1-19 0 9.5 9.5 0 0 1 19 0ZM9 9a3 3 0 1 1 4 3c-1 .4-1 1-1 2m0 3h.01",
  download:"M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5",
  prev:"m15 5-7 7 7 7",next:"m9 5 7 7-7 7",
  route:"M8 7a2.5 2.5 0 1 0-5 0 2.5 2.5 0 0 0 5 0ZM5.5 9.5v6a4 4 0 0 0 8 0v-7a2.5 2.5 0 0 1 5 0v6m2.5 2.5a2.5 2.5 0 1 1-5 0 2.5 2.5 0 0 1 5 0Z",
  vision:"M3 5h12v14H3zM15 10l6-4v12l-6-4",
  plus:"M5 12h14M12 5v14",x:"M5 5l14 14M19 5 5 19",
  first:"M5 5v14M19 5 9 12l10 7z",last:"M19 5v14M5 5l10 7-10 7z",
  stepBack:"M6 5v14m12-12-8 5 8 5",stepNext:"M18 5v14M6 7l8 5-8 5",
  play:"M7 4v16l13-8z",pause:"M6 5h3v14H6zM15 5h3v14h-3z",
  repeat:"m15 3 4 4-4 4M19 7H7a4 4 0 0 0-4 4v2m6 8-4-4 4-4m-4 4h12a4 4 0 0 0 4-4v-2",
  flag:"M5 21V4c5-4 9 4 15 0v10c-6 4-10-4-15 0",
  encoder:"M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0ZM15 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0ZM12 3v3M3 12h3m12 0h3",
  imu:"M2 12h4l3-8 5 16 3-8h5",
  telemetry:"M2 7h17v10H2zM22 10v4M6 10v4m4-4v4m4-4v4",
  eye:"M2 12q10-15 20 0-10 15-20 0ZM15 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0Z",
  off:"M3 3l18 18M7 7q-3 2-5 5 5 8 13 6M10 5q7-2 12 7-1 2-3 3",
  edit:"m4 16 12-12 4 4L8 20H4zM13 7l4 4"
};
const icon=name=>`<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${icons[name]}"/></svg>`;
const esc=value=>String(value).replace(/[<>&"']/g,v=>({"<":"&lt;",">":"&gt;","&":"&amp;",'"':"&quot;","'":"&#39;"}[v]));
const fmt=(n,d=3)=>n==null?"—":n.toFixed(d);
const time=ns=>`${String(Math.floor(ns/6e10)).padStart(2,"0")}:${(ns%6e10/1e9).toFixed(3).padStart(6,"0")}`;
const num=n=>n.toLocaleString(lang==="zh"?"zh-CN":"en-US");
const flagText=flag=>flag.split(":").reverse().map(t).join(" · ");
const option=(key,text)=>`<option value="${esc(key)}">${esc(text)}</option>`;
const button=(id,key,cls="",ico="")=>`<button type="button" id="${id}" class="${cls}">${ico?icon(ico):""}${t(key)}</button>`;
const kv=(key,value)=>`<div class="kv"><span>${t(key)}</span><strong>${esc(value)}</strong></div>`;
const panel=(key,body,side="")=>`<section class="pane"><div class="panel-title"><h2>${t(key)}</h2>${side}</div>${body}</section>`;
const cards=items=>`<div class="metrics">${items.map(([key,value,unit="",cls=""])=>`<div class="pane"><span>${t(key)}</span><strong class="${cls}">${esc(value)}<small>${unit}</small></strong></div>`).join("")}</div>`;
const reader = new TextDecoder("utf-8",{fatal:true});
const S={page:"replay",summary:null,seq:null,frames:[],index:0,shown:[...names],points:[],
  labelsView:false,ice:false,loop:false,playing:false,raf:0,split:null,report:null,bundle:null,
  dirty:false,lock:false,loading:false,splitError:"",lastPrediction:null};
const dialog=$("dialog");
const review=createReview({S,$,api,task,modal,dialog,button,download,message,onFile,fileText,
  esc,fmt,num,time,option,kv,renderLabels,redraw,loadSummary,navigate,jump});
const lab=createTiming({$,api,task,button,fmt,num,time,option,kv,panel,cards,esc});
let token=location.hash.slice(1);
try {
  if(token)sessionStorage.setItem("kinet.session",token);
  else token=sessionStorage.getItem("kinet.session")||"";
  history.replaceState(null,"",location.pathname);
} catch { /* Keep the capability in the fragment when session storage is unavailable. */ }
let toastTimer=0;
function message(text,error=false) {
  const target=error&&dialog.open?$("dialog-error"):$("toast");
  target.textContent=text; target.hidden=false;
  if(target===$("toast")){
    target.classList.toggle("error",error); clearTimeout(toastTimer);
    toastTimer=setTimeout(()=>target.hidden=true,error?7500:3000);
  }
}
function modal(title,content){
  stop();
  $("dialog-error").hidden=true;
  $("dialog-title").textContent=t(title);
  $("dialog-content").innerHTML=content;
  if(!dialog.open)dialog.showModal();
  dialog.querySelector("#cancel")?.addEventListener("click",()=>dialog.close());
}
function help(){
  modal("about",`<h2 class="wordmark"><img src="/mark.svg" alt="">Kinet</h2>
    <p>${t("helpText")}</p><p>${t("keys")}</p><p>${t("privacy")}</p>
    ${kv("version",S.summary?.version||"—")}<div class="kv">© 2026 TechABJ <a href="mailto:zeruik@qq.com">zeruik@qq.com</a></div>
    <div class="actions">${button("stop-session","stop","plain danger")}</div>`);
  $("stop-session").onclick=()=>{
    modal("stop",`<p>${t("stopHint")}</p><div class="actions">${button("cancel","cancel")}${button("confirm-stop","stop","danger")}</div>`);
    $("confirm-stop").onclick=()=>task(async()=>{
      await api("stop",{revision:S.summary.revision,confirm:true});
      S.dirty=false;token="";clearTimeout(toastTimer);
      try{sessionStorage.removeItem("kinet.session")}catch{}
      dialog.close();
      document.body.innerHTML=`<main><div class="heading"><h1>Kinet</h1></div><section class="pane pad">${t("stopped")}</section></main>`;
    });
  };
}
async function api(action,body={}) {
  if(!token)throw Error(t("staleLink"));
  let res;
  try{
    res=await fetch("/api/"+action,{method:"POST",headers:{"X-Kinet":token,"Content-Type":"application/json"},
      credentials:"omit",body:JSON.stringify({generation:S.summary?.generation,...body})});
  }catch{throw Error(t("serverDown"))}
  if(!res.ok){
    const err=await res.json().catch(()=>({}));
    throw Error(res.status===403?t("staleLink"):err.error||t("serverDown"));
  }
  return action==="export"?res.blob():res.json();
}
async function task(work,key="working"){
  if(S.lock)return;
  S.lock=true;
  document.documentElement.setAttribute("aria-busy","true");
  const busy=$("busy");
  const timer=setTimeout(()=>{
    $("busy-text").textContent=t(key);busy.hidden=false;
  },140);
  try{await work()}
  catch(err){message(err.message,true)}
  finally{
    clearTimeout(timer);busy.hidden=true;S.lock=false;
    document.documentElement.removeAttribute("aria-busy");
  }
}
function download(item){
  return task(async()=>{
    const blob=await api("export",{item,seq:S.seq,revision:S.summary.revision});
    const link=document.createElement("a");
    link.href=URL.createObjectURL(blob);
    link.download="kinet-"+(item==="probe"?"probe.rvr":item==="angle"?"causal.csv":item==="csv"?"recording.csv":item==="journal"?"journal.jsonl":item+".json");
    document.body.append(link);link.click();link.remove();
    setTimeout(()=>URL.revokeObjectURL(link.href),30000);
    if(item==="labels"||item==="journal")S.dirty=false;
    dialog.close();message(t("exported"));
  });
}
function exportDialog(){
  const list=[["recording","recording","JSON"],["csv","recording","CSV"],["labels","labels","JSON"]];
  if(S.summary.sequences.length>=2)list.push(["dataset","data","JSON"]);
  if(S.summary.revision)list.push(["journal","history","JSONL"]);
  if(S.report)list.push(["model","model","JSON"],["metrics","metrics","JSON"],["bundle","bundle","JSON"]);
  modal("export",list.map(([id,key,kind])=>`<button data-export="${id}" class="choice">${icon("download")}${t(key)}<small>${kind}</small></button>`).join(""));
  dialog.querySelectorAll("[data-export]").forEach(b=>b.onclick=()=>b.dataset.export==="journal"?review.confirmHistory():download(b.dataset.export));
}

function title(){
  const s=S.summary, current=s.sequences.find(x=>x.seq===S.seq);
  $("title").textContent=S.page==="replay"?t(s.source==="synthetic"?"motion":"capture"):t(S.page);
  $("source").textContent=t(s.source==="synthetic"?"synthetic":"imported");
  const count=Object.values(current.counts).reduce((a,b)=>a+b,0);
  $("capture-info").textContent=`${num(count)} ${t("events")} · ${num(current.frames)} ${t("frames")}`;
  $("seq").closest(".switch").hidden=["learn","timing"].includes(S.page);
  $("archive-open").hidden=!s.archive_run||S.page==="timing";
  $("export").hidden=S.page==="timing";
  if(S.page==="timing"){
    $("source").textContent=t("synthetic");
    $("capture-info").textContent=t("independentTrial");
  }
  if(S.page==="learn")$("capture-info").textContent=num(s.sequences.length)+" "+t("sequences")+" · "+num(s.events)+" "+t("events");
  $("seq").value=S.seq;
  $("prev-seq").disabled=$("seq").selectedIndex===0;
  $("next-seq").disabled=$("seq").selectedIndex===s.sequences.length-1;
  $("version").textContent=`Kinet ${s.version}  ·  TechABJ`;
  $("foot-message").textContent=t("footer")+"  /  "+t("software");
}
async function setSequence(seq,index=null){
  stop();
  const result=await api("sequence",{seq});
  S.frames=result.frames;S.seq=seq;
  S.index=clamp(index??Math.min(30,Math.floor(S.frames.length*.33)),0,S.frames.length-1);
  S.lastPrediction=null;
  title();
}
async function loadSummary(s){
  S.summary=s; S.dirty=false;S.split=null;S.report=null;S.bundle=null;S.splitError="";
  S.page="replay";S.shown=[...names];S.labelsView=false;
  $("seq").innerHTML=s.sequences.map(q=>option(q.seq,q.seq)).join("");
  $("label-query").value="";
  await setSequence(s.sequences[0].seq);
  if(s.trained)S.report=await api("train");
  draw();
}
function openDialog(){
  if(S.summary.journal.persistent){
    modal("load",`<p>${t("journalBound")}</p><div class="actions">${button("cancel","close")}</div>`);
    return;
  }
  modal("load",`${S.dirty?`<div class="notice">${t("unsaved")}</div><div class="actions">${button("keep","export","","download")}</div>`:""}
    ${button("choose","choose","file-choice wide","folder")}<p>${t("loadHint")}</p>
    <div class="divider">${t("orNew")}</div>
    <form id="generate-form"><div class="fieldset">
      <label>${t("seed")}<input id="seed" type="number" value="42" required min="-2147483648" max="2147483647"></label>
      <label>${t("sequences")}<input id="sequences" type="number" required min="1" max="512" value="10"></label>
      <label>${t("duration")}<input id="seconds" type="number" required min=".05" max="300" value="6" step=".05"></label>
    </div><div class="actions">${button("cancel","cancel")}<button id="generate" class="primary">${t("generate")}</button></div></form>`);
  if($("keep"))$("keep").onclick=()=>download("labels");
  $("choose").onclick=()=>$("file").click();
  $("generate-form").onsubmit=e=>{
    e.preventDefault();
    task(async()=>{
      const s=await api("generate",{revision:S.summary.revision,seed:+$("seed").value,
        sequences:+$("sequences").value,seconds:+$("seconds").value});
      await loadSummary(s);dialog.close();
    });
  };
}
async function fileText(file,limit=16*1024*1024){
  if(file.size>limit)throw Error(t("fileLarge"));
  try{return reader.decode(await file.arrayBuffer())}catch{throw Error(t("invalidFile"))}
}
function onFile(id,action){
  $(id).onchange=e=>{
    const file=e.target.files[0]; e.target.value="";
    if(file)task(()=>action(file));
  };
}
onFile("file",async file=>{
  const kind=file.name.split(".").pop().toLowerCase();
  if(!["json","csv"].includes(kind))throw Error(t("invalidFile"));
  const s=await api("load",{revision:S.summary.revision,kind,text:await fileText(file)});
  await loadSummary(s);dialog.close();
});

function streamDialog(name){
  stop();
  task(async()=>{
    const r=await api("inspect",{seq:S.seq,index:S.index,stream:name});
    const p=r.packet, m=r.meta;
    const trace=channels[name];
    const details=p?[kv("sample","#"+p.n),kv("sourceClock",p.source_ns+" ns"),
      kv("captureTime",p.t_ns+" ns"),kv("arrival",p.received_ns+" ns"),
      kv("age",fmt(r.age_ns/1e6,3)+" ms")].join(""):"<p>"+t("noSample")+"</p>";
    const choices=Object.entries(axes[name]).map(([k,label])=>option(k,label)).join("");
    const units=m?Object.entries(m.units).map(([key,unit])=>kv(key,fmt(p?.values[key],6)+" "+unit)).join(""):"";
    modal(name,`<div class="statline"><strong>${t("axis")}</strong><select aria-label="${t("axis")}" id="channel">${choices}</select></div>
      ${kv("tick",r.seq+" · "+time(r.t_ns))}
      ${kv("flags",r.flags.map(flagText).join(", ")||t("none"))}
      ${m?kv("device",m.device)+kv("clock",m.clock+" · "+m.drift_ppm+" ppm")+kv("coordinates",m.frame):""}
      ${details}${units}`);
    $("channel").value=trace.key;
    $("channel").onchange=()=>{
      trace.key=$("channel").value;trace.label=axes[name][trace.key];
      renderStreams();redraw();
    };
  });
}
function renderStreams() {
  $("streams").innerHTML=names.map(name=>{
    const on=S.shown.includes(name), config=channels[name];
    return `<div class="stream ${on?"":"off"}">
      <span class="chip ${config.css}">${icon(name)}</span>
      <button class="readout plain" data-detail="${name}" title="${t("detailsOf")}" aria-label="${t("detailsOf")} · ${t(name)}"><strong>${t(name)}</strong><small id="age-${name}"></small></button>
      <div class="number"><span id="value-${name}"></span><small>${config.label}</small></div>
      <button class="icon plain" data-filter="${name}" aria-pressed="${on}" title="${t("visible")}" aria-label="${t("visible")} · ${t(name)}">${icon(on?"eye":"off")}</button>
    </div>`;
  }).join("");
  $("streams").querySelectorAll("[data-detail]").forEach(b=>b.onclick=()=>streamDialog(b.dataset.detail));
  $("streams").querySelectorAll("[data-filter]").forEach(b=>b.onclick=()=>{
    const name=b.dataset.filter;
    S.shown=names.filter(n=>n===name?!S.shown.includes(n):S.shown.includes(n));
    renderStreams(); redraw();
  });
  $("track-keys").innerHTML=S.shown.map(name=>`<div class="key ${channels[name].css}"><i></i>${t(name)}<small>${channels[name].label}</small></div>`).join("");
  $("palette").textContent=S.ice?"Ice":"Gray8";
  $("repeat").setAttribute("aria-pressed",String(S.loop));
  renderLabels();
}
function setFrame(index){
  if(!S.frames.length)return;
  if(index!==S.index)S.lastPrediction=null;
  S.index=clamp(index,0,S.frames.length-1);
  const f=S.frames[S.index], v=f.values;
  $("x").textContent=fmt(v.x);$("y").textContent=fmt(v.y);
  $("velocity").textContent=v.vx===null||v.vy===null?"—":fmt(Math.hypot(v.vx,v.vy));
  $("image-index").textContent=f.latest_n.vision===null?"—":"#"+f.latest_n.vision;
  $("time").textContent=time(f.t_ns);
  $("duration").textContent=time(S.frames.at(-1).t_ns);
  $("quality").textContent=f.flags.length?f.flags.map(flagText).join("  /  "):t("clean");
  $("quality").classList.toggle("warn",f.flags.length>0);
  $("quality").title=$("quality").textContent;
  for(const name of names){
    const age=f.ages_ns[name], out=$("age-"+name), config=channels[name];
    const flag=f.flags.find(x=>x.endsWith(":"+name));
    out.textContent=flag?t(flag.split(":")[0]):age===null?"—":fmt(age/1e6,1)+" ms";
    out.title=age===null?"—":fmt(age/1e6,3)+" ms";
    out.classList.toggle("warn",!!flag);
    $("value-"+name).textContent=fmt(v[config.key],name==="telemetry"?1:3);
  }
  S.points=plane(S.frames,S.index,S.shown);
  image(f,S.ice);
  cursor(S.frames,S.index);
}
function redraw(){
  if(!S.frames.length)return;
  if(S.page==="replay"){
    wave(S.frames,S.shown,S.summary.labels.filter(a=>a.seq===S.seq));
    setFrame(S.index);
  } else if(S.page==="learn" && S.report)errorPlot(S.report.samples);
  else if(S.page==="timing" && lab.ready())lab.paint();
}
function draw(){
  title();
  document.querySelectorAll("[data-nav]").forEach(b=>{
    const active=b.dataset.nav===S.page;
    b.classList.toggle("selected",active);
    if(active)b.setAttribute("aria-current","page");
    else b.removeAttribute("aria-current");
  });
  document.querySelectorAll(".view").forEach(v=>v.hidden=v.id!==S.page);
  if(S.page==="replay")renderStreams();
  if(S.page==="data")renderData();
  if(S.page==="timing")lab.render();
  if(S.page==="learn")renderLearning();
  if(S.page==="deploy")renderDeploy();
  redraw();
}
async function split(){
  if(S.split||S.splitError)return;
  try{S.split=await api("split")}
  catch(e){S.splitError=e.message}
}
async function navigate(page){
  stop();
  if(page==="learn"||page==="data")await split();
  if(page==="timing"&&!lab.ready())await lab.load("outage",250);
  S.page=page;draw();
}
async function jump(seq,index=0){
  if(seq!==S.seq)await setSequence(seq,index);
  else {S.lastPrediction=null;S.index=clamp(index,0,S.frames.length-1);}
  await navigate("replay");
}
function playButton(){
  const key=S.playing?"pause":"play";
  $("play").innerHTML=icon(key);
  $("play").dataset.tip=key;
  $("play").title=t(key);$("play").setAttribute("aria-label",t(key));
}
function stop(){
  S.playing=false;cancelAnimationFrame(S.raf);playButton();
}
function start(){
  if(S.playing)return stop();
  if(S.frames.length<=1)return;
  if(S.index===S.frames.length-1)setFrame(0);
  S.playing=true;playButton();
  let anchor=performance.now(), startIdx=S.index;
  const tick=now=>{
    if(!S.playing)return;
    const index=startIdx+Math.floor(Math.max(0,now-anchor)*Number($("rate").value)*S.summary.hz/1000);
    if(index>=S.frames.length){
      if(S.loop){anchor=now;startIdx=0;setFrame(0)}
      else{setFrame(S.frames.length-1);stop();return}
    }else if(index!==S.index)setFrame(index);
    S.raf=requestAnimationFrame(tick);
  };
  S.raf=requestAnimationFrame(tick);
}
function seek(index){stop();setFrame(index)}
const scrub=e=>seek(frameIndex($("cursor"),e,S.frames.length));
$("cursor").onpointerdown=e=>{
  if(e.button!==0||!S.frames.length)return;
  $("cursor").setPointerCapture(e.pointerId);scrub(e);
};
$("cursor").onpointermove=e=>{
  if($("cursor").hasPointerCapture(e.pointerId))scrub(e);
};
$("plane").onclick=e=>{
  const rect=$("plane").getBoundingClientRect();
  let best=Infinity,match=-1;
  S.points.forEach((p,i)=>{
    if(!p)return;
    const d=Math.hypot(e.clientX-rect.left-p.x,e.clientY-rect.top-p.y);
    if(d<best){best=d;match=i}
  });
  if(match>=0)seek(match);
};
function renderLabels(){
  $("label-count").textContent=S.summary.labels.length;
  $("undo").disabled=!S.summary.journal.can_undo;
  $("redo").disabled=!S.summary.journal.can_redo;
  $("streams-tab").classList.toggle("selected",!S.labelsView);
  $("labels-tab").classList.toggle("selected",S.labelsView);
  $("streams").hidden=S.labelsView;$("annotations").hidden=!S.labelsView;
  const q=$("label-query").value.trim().toLowerCase();
  const html=S.summary.labels.map((a,i)=>{
    if(!(a.seq+" "+a.text).toLowerCase().includes(q))return "";
    return `<div class="label-row">
      <button class="plain jump" data-label-jump="${i}">${esc(a.text)}
        <small>${esc(a.seq)} · ${fmt(a.start_ns/1e9)}–${fmt(a.end_ns/1e9)} s</small>
      </button>
      <button class="icon plain" data-edit="${i}" title="${t("edit")}" aria-label="${t("edit")}">${icon("edit")}</button>
    </div>`;
  }).join("");
  $("label-list").innerHTML=html||`<p class="empty">${t(q?"noMatches":"noLabels")}</p>`;
  $("label-list").querySelectorAll("[data-label-jump]").forEach(b=>b.onclick=()=>{
    const a=S.summary.labels[+b.dataset.labelJump];
    task(()=>jump(a.seq,Math.round(a.start_ns/5e7)));
  });
  $("label-list").querySelectorAll("[data-edit]").forEach(b=>b.onclick=()=>labelDialog(+b.dataset.edit));
}
async function saveLabels(labels,note,imported=false){
  const file={schema:"kinet.labels/1",source_id:S.summary.source_id,labels};
  const update=await api("labels",{file,revision:S.summary.revision});
  Object.assign(S.summary,update);
  S.dirty=!imported&&!S.summary.journal.persistent;S.labelsView=true;$("label-query").value="";
  renderLabels();redraw();dialog.close();message(t(note));
}
function labelDialog(idx=-1){
  const labels=S.summary.labels;
  const f=S.frames[S.index], edit=idx>=0;
  const a=edit?labels[idx]:{seq:S.seq,start_ns:f.t_ns,end_ns:f.t_ns,text:""};
  const max=S.summary.sequences.find(q=>q.seq===a.seq).duration_ns/1e9;
  const seconds=(id,key,n)=>`<label>${t(key)}<input id="${id}" required type="number" step="any" min="0" max="${max}" value="${n/1e9}"></label>`;
  modal(edit?"editLabel":"addLabel",`<form id="label-form">
    <label>${t("text")} · ${esc(a.seq)}<input id="label-text" maxlength="100" required autocomplete="off" value="${esc(a.text)}"></label>
    <div class="fieldset">${seconds("from","start",a.start_ns)}${seconds("to","end",a.end_ns)}</div>
    <p>${t("labelHint")}</p><div class="actions">
      ${edit?button("delete-label","remove","plain danger"):""}
      ${button("cancel","cancel")}<button id="save" class="primary">${t("save")}</button>
    </div></form>`);
  $("label-text").focus();
  $("label-form").onsubmit=e=>{
    e.preventDefault();
    const row={seq:a.seq,text:$("label-text").value.trim(),
      start_ns:Math.round(+$("from").value*1e9),end_ns:Math.round(+$("to").value*1e9)};
    const rows=[...labels];rows[edit?idx:rows.length]=row;
    task(()=>saveLabels(rows,"labelSaved"));
  };
  if(edit)$("delete-label").onclick=()=>task(()=>saveLabels(labels.filter((_,i)=>i!==idx),"labelDeleted"));
}
onFile("labels-file",async file=>{
  const raw=await fileText(file,1024*1024);
  const load=async()=>{
    const update=await api("labels",{raw,revision:S.summary.revision});
    Object.assign(S.summary,update);
    S.dirty=false;S.labelsView=true;$("label-query").value="";
    renderLabels();redraw();dialog.close();message(t("labelsLoaded"));
  };
  if(S.summary.labels.length){
    modal("importLabels",`<p>${t("loadLabels")}</p><div class="actions">${button("cancel","cancel")}${button("replace-labels","replace","primary")}</div>`);
    $("replace-labels").onclick=()=>task(load);
  }else await load();
});

function renderData(){
  const s=S.summary, counts=S.split?.counts;
  const notice=S.splitError?`<p class="notice">${t("trainHint")} ${esc(S.splitError)}</p>`:"";
  const input=`<input id="find" type="search" placeholder="${t("filterSeq")}" aria-label="${t("filterSeq")}">`;
  const table=(id,headers)=>`<div class="scroll"><table><thead><tr>${headers.map(h=>`<th>${t(h)}</th>`).join("")}</tr></thead><tbody id="${id}"></tbody></table></div>`;
  const filters=`<select id="flag-filter" aria-label="${t("quality")}">${option("",t("allFlags"))}${Object.keys(s.flags).map(f=>option(f,flagText(f))).join("")}</select>`;
  const clocks=Object.entries(s.streams).map(([name,info])=>`<tr><td>${t(name)}</td><td class="mono">${esc(info.device)}</td><td>${info.drift_ppm} ppm</td></tr>`).join("");
  $("data").innerHTML=cards([["eventCount",num(s.events)],["frameCount",num(s.frames)],["trainCount",counts?.train??"—","","cyan"],["testCount",counts?.test??"—","","violet"]])+
    `<div class="cols"><div class="stack">${notice}
      ${panel("split",table("seq-rows",["sequence","length","packets","flagged","group"])+
      `<div class="note">${t("detailsHint")}</div>`,input)}
      <section class="pane pad">
        <div class="statline"><h3>${t(s.grouped?"subjectSplit":"sequenceSplit")}</h3>
          ${button("groups","editGroups","tiny")}</div>
        <h3 class="source-label">${t("sourceId")}</h3><p class="note mono">${s.source_id}</p>
        <div class="statline"><span class="muted">${t("excluded")} · ${counts?.skipped??"—"}</span>
          ${counts?button("export-data","downloadData","","download"):""}</div>
      </section>
    </div><div class="stack">
      ${s.source==="synthetic"?button("quality-open","qualityTitle","primary"):""}
      ${panel("quality",table("flag-rows",["frame","time","flags"])+`<p class="note" id="flag-note"></p>`,filters)}
      ${panel("clocks",table("clock-rows",["streams","device","drift"]))}
    </div></div>`;
  $("clock-rows").innerHTML=clocks;
  $("groups").onclick=review.groups;
  if($("quality-open"))$("quality-open").onclick=()=>task(review.quality);
  const showSeq=()=>{
    const query=$("find").value.toLowerCase().trim();
    const html=s.sequences.filter(r=>r.seq.toLowerCase().includes(query)).map(r=>{
      const group=!S.split?"unassigned":S.split.split.test.includes(r.seq)?"test":"train";
      return `<tr data-seq="${esc(r.seq)}" class="${r.seq===S.seq?"current":""}"><td><button>${esc(r.seq)}</button></td>
        <td>${fmt(r.duration_ns/1e9,2)} s</td><td>${num(Object.values(r.counts).reduce((a,b)=>a+b,0))}</td>
        <td>${r.flagged}</td><td class="${group==="test"?"violet":"muted"}">${t(group)}</td></tr>`;
    }).join("");
    $("seq-rows").innerHTML=html||`<tr><td colspan="5">${t("noMatches")}</td></tr>`;
    $("seq-rows").querySelectorAll("tr[data-seq]").forEach(b=>b.onclick=()=>task(()=>jump(b.dataset.seq)));
  };
  const showFlags=()=>{
    const flag=$("flag-filter").value;
    const rows=[];
    S.frames.forEach((f,i)=>{
      if(!f.flags.length||flag&&!f.flags.includes(flag))return;
      if(rows.length<=200)rows.push(`<tr data-jump="${i}"><td><button>#${i}</button></td><td class="mono">${time(f.t_ns)}</td><td class="warn">${f.flags.map(flagText).join(" / ")}</td></tr>`);
    });
    $("flag-rows").innerHTML=rows.slice(0,200).join("")||`<tr><td colspan="3">${t("noMatches")}</td></tr>`;
    $("flag-rows").querySelectorAll("tr[data-jump]").forEach(b=>b.onclick=()=>task(()=>jump(S.seq,+b.dataset.jump)));
    $("flag-note").textContent=S.seq+" · "+t(rows.length>200?"tooMany":"detailsHint");
  };
  $("find").oninput=showSeq;$("flag-filter").onchange=showFlags;
  if($("export-data"))$("export-data").onclick=()=>download("dataset");
  showSeq();showFlags();
}

function renderLearning(){
  const split=S.split;
  const intro=`<div class="copy"><h2>${t("trainTitle")}</h2><p>${t("trainText")}</p><p>${t("holdoutHint")}</p></div>`;
  const support=split?`<div class="pad">
    ${kv("train",split.split.train.join(", "))}${kv("test",split.split.test.join(", "))}
    ${kv("trainCount",split.counts.train)}${kv("testCount",split.counts.test)}${kv("excluded",split.counts.skipped)}</div>`:
    `<div class="pad"><p class="notice">${t("trainHint")} ${esc(S.splitError)}</p></div>`;
  if(!S.report){
    $("learn").innerHTML=`<div class="cols"><section class="pane">${intro}<div class="pad">
      ${split?button("train-now","trainNow","primary","learn"):button("more-data","load","","folder")}
      </div></section>${panel("split",support)}</div>`;
    if($("train-now"))$("train-now").onclick=()=>task(async()=>{
      S.report=await api("train");S.summary.trained=true;S.lastPrediction=null;draw();
    },"training");
    if($("more-data"))$("more-data").onclick=openDialog;
    return;
  }
  const report=S.report, m=report.metrics;
  const legend=`<div class="legend"><span class="color-dot cyan"></span><span>${t("learned")}</span>
    <span class="color-dot violet"></span><span>${t("baseline")}</span></div>`;
  const scores=Object.entries(m.per_sequence).map(([seq,v])=>`<tr><td>${esc(seq)}</td><td>${v.samples}</td>
    <td>${fmt(v.rmse_m*1000,2)} mm</td><td>${fmt(v.baseline_rmse_m*1000,2)} mm</td></tr>`).join("");
  $("learn").innerHTML=cards([["modelError",fmt(m.rmse_m*1000,2),"mm","cyan"],
    ["baseError",fmt(m.baseline_rmse_m*1000,2),"mm","violet"],["mae",fmt(m.mae_m*1000,2),"mm"],["testCount",num(m.test_samples)]])+
    `<div class="cols"><div class="stack">
    ${panel("errors",`<div class="errorplot"><canvas id="errors" aria-label="${t("errors")}"></canvas></div><p class="note">${t("holdoutHint")}</p>`,legend)}
    ${panel("details",`<div class="scroll"><table><thead><tr><th>${t("sequence")}</th><th>${t("samples")}</th><th>${t("modelError")}</th><th>${t("baseError")}</th></tr></thead><tbody>${scores}</tbody></table></div>`)}
    </div><div class="stack">${panel("split",support)}
    <section class="pane pad"><h2>${t("model")}</h2>
    <div class="actions start">${button("save-model","downloadModel","","download")}${button("save-metrics","downloadReport","","download")}</div>
    <div class="actions start">${button("try-deploy","toDeploy","primary","deploy")}</div></section>
    </div></div>`;
  $("save-model").onclick=()=>download("model");$("save-metrics").onclick=()=>download("metrics");
  $("try-deploy").onclick=()=>task(()=>navigate("deploy"));
}
function renderDeploy(){
  const hash=S.bundle?.sha256||S.report?.bundle_sha256;
  const ready=!!hash;
  const support=`<div class="pad"><p class="guide">${t("runtimeHint")}</p>
    ${kv("target","Kinet · "+t("software"))}${kv("window","5 × 20 Hz")}${kv("horizon","200 ms")}
    ${kv("output","ΔX, ΔY · m")}${kv("selected",S.bundle?t("external"):S.report?t("internal"):t("none"))}
    ${hash?kv("SHA-256",hash):""}
    <div class="actions">${button("load-bundle","selectBundle","","folder")}
    ${S.report&&!S.bundle?button("save-bundle","downloadBundle","","download"):""}
    ${S.bundle&&S.report?button("session-model","useSession"):""}</div></div>`;
  const output=`<div class="pad"><div class="statline">
    <label>${t("frame")} · ${esc(S.seq)}<input id="infer-index" type="number" required step="1" min="0" max="${S.frames.length-1}" value="${S.index}"></label>
    ${button("next-valid","move")}</div><div id="infer-values"></div>
    <div class="actions">${ready?button("run-infer","run","primary","play"):button("go-train","goTrain","primary","learn")}</div>
    <div id="infer-status" hidden class="notice"></div></div>`;
  $("deploy").innerHTML=`<div class="cols">${panel("runtime",support)}
    <div class="stack">${panel("result",output)}<section class="pane pad guide-box"><p class="muted">${t("noHardware")}</p></section></div></div>`;
  $("load-bundle").onclick=()=>$("bundle-file").click();
  if($("save-bundle"))$("save-bundle").onclick=()=>download("bundle");
  if($("go-train"))$("go-train").onclick=()=>task(()=>navigate("learn"));
  if($("session-model"))$("session-model").onclick=()=>{S.bundle=null;S.lastPrediction=null;renderDeploy()};
  function outputValues(){
    const result=S.lastPrediction?.seq===S.seq && S.lastPrediction.t_ns===S.frames[S.index].t_ns ? S.lastPrediction : null;
    const f=S.frames[S.index];
    const pairs=result?result.delta_m:[null,null];
    $("infer-values").innerHTML=kv("atTime",time(f.t_ns))+
      `<div class="kv"><span>ΔX</span><strong class="number cyan">${fmt(pairs[0],6)} m</strong></div>
       <div class="kv"><span>ΔY</span><strong class="number cyan">${fmt(pairs[1],6)} m</strong></div>`;
    if(!result)$("infer-values").innerHTML+=`<p class="note">${t(ready?"noInput":"noModel")}</p>`;
    else{
      const future=S.frames[S.index+4];
      if(future?.values.x!=null && future.values.y!=null && !future.flags.some(x=>x.endsWith(":encoder"))){
        const observed=["x","y"].map(k=>fmt(future.values[k]-f.values[k],6)).join(", ");
        $("infer-values").innerHTML+=kv("recorded",observed+" m");
      }
    }
  }
  $("infer-index").oninput=()=>{
    S.lastPrediction=null;$("infer-status").hidden=true;
    if($("infer-index").validity.valid)S.index=+$("infer-index").value;
    outputValues();
  };
  $("next-valid").onclick=()=>{
    const frames=S.frames;
    for(let j=1;j<=frames.length;j++){
      const i=(S.index+j)%frames.length;
      if(i<4)continue;
      const valid=frames.slice(i-4,i+1).every(f=>
        !f.flags.some(v=>!v.startsWith("late:")&&!v.endsWith(":telemetry")) &&
        ["x","y","vx","vy","cx","cy","ax","ay"].every(k=>f.values[k]!==null));
      if(valid){
        S.index=i;S.lastPrediction=null;$("infer-index").value=i;$("infer-status").hidden=true;outputValues();return;
      }
    }
    message(t("badWindow"),true);
  };
  if($("run-infer"))$("run-infer").onclick=()=>task(async()=>{
    if(!$("infer-index").reportValidity())return;
    $("infer-status").hidden=true;S.lastPrediction=null;
    try{
      S.lastPrediction=await api("infer",{seq:S.seq,index:S.index,bundle:S.bundle?.raw});
    }catch(e){$("infer-status").hidden=false;$("infer-status").textContent=e.message}
    outputValues();
  });
  outputValues();
}
onFile("bundle-file",async file=>{
  const raw=await fileText(file,64*1024);
  const result=await api("bundle",{bundle:raw});
  S.bundle={raw,sha256:result.sha256};S.lastPrediction=null;renderDeploy();message(t("ready"));
});

function wire(){
  document.addEventListener("click",e=>{
    if(S.lock && e.isTrusted){e.preventDefault();e.stopImmediatePropagation()}
  },true);
  document.querySelectorAll("[data-i]").forEach(el=>el.innerHTML=icon(el.dataset.i));
  document.querySelectorAll("[data-nav]").forEach(b=>b.onclick=()=>task(()=>navigate(b.dataset.nav)));
  $("brand").onclick=$("help").onclick=help;$("close").onclick=()=>dialog.close();
  $("lang").onclick=()=>{
    if(S.lock)return;
    translate(lang==="en"?"zh":"en");draw();
  };
  $("open").onclick=openDialog;$("export").onclick=exportDialog;
  $("seq").onchange=()=>task(async()=>{
    try{await setSequence($("seq").value);draw()}finally{$("seq").value=S.seq}
  });
  for(const [id,dir] of [["prev-seq",-1],["next-seq",1]])$(id).onclick=()=>{
    if(S.lock)return;
    $("seq").selectedIndex+=dir;$("seq").onchange();
  };
  $("streams-tab").onclick=()=>{S.labelsView=false;renderLabels()};
  $("labels-tab").onclick=()=>{S.labelsView=true;renderLabels()};
  $("mark").onclick=$("add").onclick=()=>labelDialog();
  $("label-query").oninput=renderLabels;
  $("import-labels").onclick=()=>$("labels-file").click();
  $("open-history").onclick=()=>task(review.history);
  for(const action of ["undo","redo"])$(action).onclick=()=>task(()=>review.apply(action));
  $("archive-open").onclick=()=>task(()=>review.archive(0));
  $("palette").onclick=()=>{
    S.ice=!S.ice;$("palette").textContent=S.ice?"Ice":"Gray8";image(S.frames[S.index],S.ice);
  };
  $("first").onclick=()=>seek(0);$("back").onclick=()=>seek(S.index-1);
  $("ahead").onclick=()=>seek(S.index+1);$("last").onclick=()=>seek(S.frames.length-1);
  $("play").onclick=start;
  $("repeat").onclick=()=>{
    S.loop=!S.loop;$("repeat").setAttribute("aria-pressed",String(S.loop));
  };
  $("rate").onchange=()=>{if(S.playing){stop();start()}};
  document.addEventListener("keydown",e=>{
    if(!token||S.lock||S.page!=="replay"||!S.frames.length||dialog.open||e.metaKey||e.altKey||e.ctrlKey)return;
    if(["INPUT","SELECT","TEXTAREA"].includes(e.target.tagName))return;
    if(e.key===" "&&e.target.tagName==="BUTTON"&&e.target!==$("play"))return;
    const run={" ":start,ArrowLeft:()=>seek(S.index-1),ArrowRight:()=>seek(S.index+1),
      Home:()=>seek(0),End:()=>seek(S.frames.length-1),l:()=>labelDialog(),L:()=>labelDialog()}[e.key];
    if(typeof run==="function"){e.preventDefault();run()}
  });
  window.addEventListener("resize",()=>{if(token)redraw()});
  document.addEventListener("visibilitychange",()=>{if(token&&document.hidden)stop()});
  window.addEventListener("beforeunload",e=>{
    if(S.dirty){e.preventDefault();e.returnValue=""}
  });
}
translate();
task(async()=>{
  try{
    const s=await api("summary");
    await loadSummary(s);
    // Labels also survive a reload in the same server session.
    S.dirty=!!s.labels.length&&!s.journal.persistent;
    wire();playButton();
  }catch(err){
    document.querySelector("main").innerHTML=`<section class="pane pad"><h1>Kinet</h1><p>${esc(err.message)}</p></section>`;
    throw err;
  }
});
