// All plots consume measured samples. Missing values break paths.
export const channels = {
  encoder: {key:"x", label:"X · m", color:"#36d4cc", css:"cyan"},
  imu: {key:"ax", label:"aₓ · m/s²", color:"#71adff", css:"blue"},
  vision: {key:"cx", label:"Cₓ · m", color:"#b69bff", css:"violet"},
  telemetry: {key:"battery", label:"%", color:"#a1dc86", css:"lime"}
};
export const clamp = (n,min,max) => Math.max(min,Math.min(max,n));
const TAU = Math.PI * 2;
const mono = '11px Consolas,"Liberation Mono",monospace';
const byId = id => document.getElementById(id);

function surface(canvas) {
  const w = canvas.clientWidth, h = canvas.clientHeight;
  const r = Math.min(window.devicePixelRatio || 1, 2.5);
  if (canvas.width !== Math.round(w*r) || canvas.height !== Math.round(h*r)) {
    canvas.width = Math.round(w*r);
    canvas.height = Math.round(h*r);
  }
  const c = canvas.getContext("2d");
  c.setTransform(r,0,0,r,0,0);
  c.clearRect(0,0,w,h);
  c.font = mono;
  c.lineJoin = c.lineCap = "round";
  c.textBaseline = "middle";
  return {c,w,h};
}

function line(c,x,y,x2,y2,color,width=1) {
  c.strokeStyle = color;
  c.lineWidth = width;
  c.beginPath(); c.moveTo(x,y); c.lineTo(x2,y2); c.stroke();
}

function dot(c,x,y,r,color) {
  c.fillStyle = color;
  c.beginPath(); c.arc(x,y,r,0,TAU); c.fill();
}

function text(c,str,x,y,color="#8da5c4",align="left") {
  c.fillStyle = color;
  c.textAlign = align;
  c.fillText(str,x,y);
}

function extent(series) {
  let lo=Infinity, hi=-Infinity;
  for (const v of series) if (v !== null && Number.isFinite(v)) {
    lo=Math.min(lo,v); hi=Math.max(hi,v);
  }
  return lo<=hi ? [lo,hi] : [-1,1];
}

function niceStep(range,count) {
  const raw = range / Math.max(1,count);
  const mag = 10 ** Math.floor(Math.log10(raw));
  return [1,2,2.5,5,10].find(n=>n*mag>=raw)*mag;
}

function* ticks(lo,hi,step) {
  const first=Math.ceil(lo/step);
  for(let i=0;i<200;i++){
    const n=(first+i)*step;
    if(n>hi+step*1e-6)break;
    yield +n.toPrecision(7);
  }
}

function trail(c,points,start,end,color,width) {
  c.beginPath();
  let open=false;
  for(let i=start;i<=end;i++){
    const p=points[i];
    if(!p){open=false;continue}
    if(open)c.lineTo(p.x,p.y);
    else c.moveTo(p.x,p.y);
    open=true;
  }
  c.lineWidth=width; c.strokeStyle=color; c.stroke();
}

export function plane(frames,index,shown) {
  const {c,w,h}=surface(byId("plane"));
  if(!w || !h)return [];
  const a=frames.map(f=>f.values);
  const [xl,xh]=extent(a.flatMap(v=>[v.x,v.cx]));
  const [yl,yh]=extent(a.flatMap(v=>[v.y,v.cy]));
  const size=Math.min((w-90)/Math.max(xh-xl,.2),(h-58)/Math.max(yh-yl,.2));
  const ox=w*.51-(xl+xh)*size/2, oy=h*.48+(yl+yh)*size/2;
  const X=x=>ox+x*size, Y=y=>oy-y*size;
  const step=niceStep(42/size,1);
  const left=34, right=w-13, top=13, bottom=h-24;
  for(const i of ticks((left-ox)/size,(right-ox)/size,step)){
    const x=X(i);
    line(c,x,top,x,bottom,i===0?"#3b5976":"#1e354d");
    text(c,i,x,h-10,"#7f9ab8","center");
  }
  for(const i of ticks((oy-bottom)/size,(oy-top)/size,step)){
    const y=Y(i);
    line(c,left,y,right,y,i===0?"#3b5976":"#1e354d");
    text(c,i,left-6,y,"#7f9ab8","right");
  }
  const project=(x,y)=>x===null||y===null ? null : {x:X(x),y:Y(y)};
  const path=a.map(v=>project(v.x,v.y));
  const vision=a.map(v=>project(v.cx,v.cy));
  const current=path[index];
  if(shown.includes("encoder")){
    c.setLineDash([3,5]);
    trail(c,path,index,path.length-1,"#68869d",1.5);
    c.setLineDash([]);
    const first=path.find(p=>p);
    if(first){
      dot(c,first.x,first.y,4.5,"#cee3f3");dot(c,first.x,first.y,2.8,"#101e34");
    }
    const future=path.at(-1);
    if(future){
      c.strokeStyle="#a5b6c9"; c.lineWidth=1.5;
      c.strokeRect(future.x-3,future.y-3,6,6);
    }
    c.shadowColor="#36d4cc76";c.shadowBlur=8;
    trail(c,path,0,index,"#43e2d5",2.5);
    c.shadowBlur=0;
  }
  if(shown.includes("vision")){
    let n=null;
    for(let i=0;i<=index;i++){
      if(n===frames[i].latest_n.vision)continue;
      n=frames[i].latest_n.vision;
      const p=vision[i];
      if(p)dot(c,p.x,p.y,1.9,"#c2abff");
    }
    const p=vision[index];
    if(p){
      c.strokeStyle="#d2baff";c.lineWidth=1.6;c.strokeRect(p.x-4,p.y-4,8,8);
    }
  }
  if(current && shown.includes("encoder")){
    const {x,y}=current;
    c.setLineDash([2.5,4]);
    line(c,left,y,x,y,"#36d4cc73");line(c,x,y,x,bottom,"#36d4cc73");
    c.setLineDash([]);
    dot(c,x,y,15,"#36d4cc28");dot(c,x,y,9,"#36d4cc3c");dot(c,x,y,6,"#f3ffff");dot(c,x,y,4,"#0eaaa8");
    const v=a[index];
    if(v.vx!==null && v.vy!==null && Math.hypot(v.vx,v.vy)>.001){
      const angle=Math.atan2(-v.vy,v.vx);
      c.save();c.translate(x,y);c.rotate(angle);
      line(c,8,0,25,0,"#aaf9f0",1.5);line(c,20,-4,25,0,"#aaf9f0",1.5);
      line(c,20,4,25,0,"#aaf9f0",1.5);c.restore();
    }
  }
  byId("empty-map").hidden=!!(shown.includes("encoder")&&path.some(Boolean)
     ||shown.includes("vision")&&vision.some(Boolean));
  return shown.includes("encoder") ? path : shown.includes("vision") ? vision : [];
}

export function image(frame,ice) {
  const canvas=byId("vision-image"), c=canvas.getContext("2d"), data=frame.gray8;
  byId("empty-vision").hidden=!!data;
  if(!data){c.clearRect(0,0,32,24);return}
  const raw=atob(data), pixels=c.createImageData(32,24);
  for(let i=0;i<raw.length;i++){
    const v=raw.charCodeAt(i), k=i*4;
    pixels.data[k]=ice ? 6+v*.64 : v;
    pixels.data[k+1]=ice ? 15+v*1.25 : v;
    pixels.data[k+2]=ice ? 28+v*1.05 : v;
    pixels.data[k+3]=255;
  }
  c.putImageData(pixels,0,0);
}

const ruler=32, inset=5;
export function frameIndex(canvas,event,count) {
  const box=canvas.getBoundingClientRect();
  return clamp(Math.round((event.clientX-box.left-inset)/(box.width-2*inset)*(count-1)),0,count-1);
}

export function wave(frames,shown,labels) {
  const {c,w,h}=surface(byId("wave"));
  if(!w || !h)return;
  const dur=Math.max(.05,frames.at(-1).t_ns/1e9);
  const X=t=>inset+t/dur*(w-2*inset);
  const tick=niceStep(dur,Math.max(2,w/85));
  for(const x of ticks(0,dur,tick/5)){
    const p=X(x);
    line(c,p,24,p,ruler,"#2a405b");
  }
  for(const x of ticks(0,dur,tick)){
    const p=X(x);
    line(c,p,22,p,h,"#263b53");
    text(c,x+"s",p,13,"#9fb2cb",p<20?"left":p>w-20?"right":"center");
  }
  for(const label of labels) {
    const left=X(label.start_ns/1e9),right=X(label.end_ns/1e9);
    c.fillStyle="#efb15e1a"; c.fillRect(left,ruler,Math.max(2,right-left),h-ruler);
    line(c,left,24,left,h,"#efb15ead",1);
    c.fillStyle="#f5b15c";c.fillRect(left,22,7,6);
  }
  const rowH=(h-ruler)/Math.max(shown.length,1);
  shown.forEach((name,row)=>{
    const {key,color}=channels[name];
    const top=ruler+row*rowH, mid=top+rowH/2;
    const values=frames.map(f=>f.values[key]);
    const [lo,hi]=extent(values);
    const Y=v=>mid+((hi+lo)/2-v)/Math.max(hi-lo,1e-10)*(rowH-13);
    line(c,0,top,w,top,"#23364c");
    const pts=frames.map((f,i)=>values[i]===null?null:{x:X(f.t_ns/1e9),y:Y(values[i])});
    const scale=(w-2*inset)/Math.max(frames.length-1,1);
    let last=null;
    c.beginPath();
    for(let i=0;i<pts.length;i++){
      const p=pts[i];
      if(frames[i].flags.some(flag=>flag.endsWith(":"+name))){
        c.fillStyle="#f7b05c2b";
        c.fillRect(inset+(i-.5)*scale,top+1,Math.max(2,scale),rowH-2);
        c.fillStyle="#f1b667";c.fillRect(inset+i*scale-1,top+1,2,4);
      }
      if(!p){last=null;continue}
      if(!last)c.moveTo(p.x,p.y);
      else if(name==="telemetry"||name==="vision")c.lineTo(p.x,last.y);
      c.lineTo(p.x,p.y);
      last=p;
    }
    c.strokeStyle=color;c.lineWidth=1.65;c.stroke();
    if(pts.length===1 && pts[0])dot(c,pts[0].x,pts[0].y,3,color);
  });
}

export function cursor(frames,index) {
  const canvas=byId("cursor"), {c,w,h}=surface(canvas);
  const x=inset+index/Math.max(1,frames.length-1)*(w-2*inset);
  line(c,x,20,x,h,"#e7fcff",1.4);
  c.fillStyle="#d9fbfa";c.beginPath();c.moveTo(x-5,19);c.lineTo(x+5,19);
  c.lineTo(x+5,25);c.lineTo(x,30);c.lineTo(x-5,25);c.closePath();c.fill();
  canvas.setAttribute("aria-valuenow",String(index));
  canvas.setAttribute("aria-valuemax",String(frames.length-1));
  canvas.setAttribute("aria-valuetext",(frames[index].t_ns/1e9).toFixed(3)+" s");
}

export function errorPlot(samples) {
  const canvas=byId("errors");
  if(!canvas || !samples.length)return;
  const {c,w,h}=surface(canvas);
  if(!w || !h)return;
  const error=(p,key)=>Math.hypot(p[key][0]-p.target[0],p[key][1]-p.target[1])*1000;
  const max=extent(samples.flatMap(p=>[error(p,"prediction"),error(p,"baseline")]))[1];
  const step=niceStep(Math.max(max,.01),5), limit=Math.ceil(Math.max(max,.01)/step)*step;
  const Y=v=>h-30-v/limit*(h-61);
  const X=i=>52+i/Math.max(samples.length-1,1)*(w-72);
  for(const v of ticks(0,limit,step)){
    line(c,52,Y(v),w-12,Y(v),"#2a405b");
    text(c,v,44,Y(v),"#a3b8cc","right");
  }
  text(c,"mm",16,14);
  for(const [key,col] of [["baseline","#a18ddc"],["prediction","#36d4cc"]]){
    let prior;
    for(const [i,s] of samples.entries()){
      const y=Y(error(s,key)), x=X(i);
      if(!prior||prior.seq!==s.seq){
        if(key==="baseline"){
          line(c,x,20,x,h-26,"#455575");
          text(c,s.seq,x,h-12,"#b8c8de",x>w-58?"right":"left");
        }
      }else if(s.t_ns-prior.t_ns===50000000)line(c,prior.x,prior.y,x,y,col,1.7);
      dot(c,x,y,1.45,col);
      prior={x,y,seq:s.seq,t_ns:s.t_ns};
    }
  }
}
