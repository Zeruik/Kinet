/** Exercise the packaged application in a new, disposable Chromium profile.
 * Node 22+, CPython 3.11+, an existing Chromium binary. No browser extensions,
 * external websites, cookies, user profile or application-internal hooks.
 */
import {spawn} from "node:child_process";
import {createHash} from "node:crypto";
import fs from "node:fs/promises";
import path from "node:path";
import {pathToFileURL} from "node:url";
import {setTimeout as delay} from "node:timers/promises";
import assert from "node:assert/strict";
import {once} from "node:events";

const env=process.env;
const startup={};
const [archive="dist/kinet-0.11.0.pyz",mode="full"]=process.argv.slice(2);
if(!env.KINET_BROWSER)throw Error("Set KINET_BROWSER to an installed Chromium executable");
const root=process.cwd(), work=path.resolve(".work","ui");
await fs.mkdir(work,{recursive:true});
const run=await fs.mkdtemp(path.join(work,"run-"));
const profile=path.join(run,"profile"),downloads=path.join(run,"downloads");
await fs.mkdir(downloads);
const out=message=>console.log(message);
const sha=bytes=>createHash("sha256").update(bytes).digest("hex");
const safeName=path.basename(run);
out("Run: "+safeName);
let server,browser,seq=0,sessionId,origin,closeOnError;
const listeners=new Map(),problems=[],requests=[];
const pending=new Map();
function send(method,params={},target=sessionId) {
  const id=++seq;
  return new Promise((resolve,reject)=>{
    const timeout=method==="Browser.getVersion"?45000:15000;
    const timer=setTimeout(()=>{pending.delete(id);reject(Error(method+" timed out"))},timeout);
    pending.set(id,msg=>{
      clearTimeout(timer);
      if(msg.error)reject(Error(method+" · "+msg.error.message));
      else resolve(msg.result);
    });
    browser.stdio[3].write(JSON.stringify({id,method,params,sessionId:target||undefined})+"\0");
  });
}
async function launch(){
  const launched=performance.now();
  const opts={windowsHide:true,cwd:root,stdio:["ignore","pipe","pipe"]};
  const python=["-I","-S","-B","-X","utf8"];
  const extra=mode==="render"?["--archive",env.KINET_ARCHIVE,"--run","trial0"]:mode==="archive"?["--archive",env.KINET_ARCHIVE,"--run","demo"]:[];
  if(mode==="storage"){
    assert(env.KINET_ARCHIVE&&env.KINET_COPY);
    extra.push("--archive",env.KINET_ARCHIVE,"--run","run1","--copy-to",env.KINET_COPY);
  }
  let address;
  if(mode==="workbench"||mode==="rn-history"||mode==="rdj"){
    address=pathToFileURL(path.resolve(archive)).href;
  } else {
  if(archive.toLowerCase().endsWith(".exe")){
    assert.equal(path.basename(archive),"Kinet-Desktop.exe");
    server=spawn(path.resolve(archive),["--no-browser",...extra],opts);
  } else if(env.KINET_WSL_DISTRO){
    const relative=path.relative(root,path.resolve(archive));
    assert.ok(!relative.startsWith("..")&&!path.isAbsolute(relative));
    const account=env.KINET_WSL_USER?["--user",env.KINET_WSL_USER]:[];
    server=spawn("wsl.exe",["-d",env.KINET_WSL_DISTRO,...account,"--cd",root,"--exec",
      "python3",...python,relative.split(path.sep).join("/"),"desktop","--no-browser",...extra],opts);
  } else {
    if(!env.KINET_PYTHON)throw Error("Set KINET_PYTHON to the Python interpreter path");
    server=spawn(env.KINET_PYTHON,[...python,path.resolve(archive),"desktop","--no-browser",...extra],opts);
  }
  let ready="",failed=false;
  server.on("error",()=>failed=true);
  server.stdout.on("data",d=>ready+=d);
  server.stderr.on("data",()=>{if(!env.KINET_WSL_DISTRO)failed=true});
  address=await wait(()=>ready.match(/http:\/\/127\.0\.0\.1:\d+\/#[\w-]+/)?.[0]||false,"server startup",90000);
  assert.equal(failed,false,"Local application did not start cleanly");
  origin=new URL(address).origin;
  closeOnError=async()=>{
    const api=(name,data)=>fetch(origin+"/api/"+name,{method:"POST",signal:AbortSignal.timeout(5000),
      headers:{"Origin":origin,"Content-Type":"application/json","X-Kinet":new URL(address).hash.slice(1)},
      body:JSON.stringify(data)});
    const {generation,revision}=await (await api("summary",{})).json();
    await api("stop",{generation,revision,confirm:true});
  };
  await wait(()=>fetch(origin+"/mark.svg").then(r=>r.ok,()=>false),"loopback connectivity",15000);
  }
  startup.service_ms=+(performance.now()-launched).toFixed(2);
  const display=env.KINET_DISPLAY || "headless";
  if(!["headless","x11","wayland"].includes(display))throw Error("Unknown display backend");
  if(display!=="headless"){
    assert.equal(process.platform,"linux");
    assert(env[display==="x11"?"DISPLAY":"WAYLAND_DISPLAY"],"Missing display session");
  }
  out("Requested Chromium backend: "+display);
  const args=[display==="headless"?"--headless=new":"--ozone-platform="+display,"--no-first-run","--no-default-browser-check",
    "--disable-background-networking","--disable-sync","--disable-extensions",
    "--disable-component-update","--disable-default-apps","--disable-breakpad","--disable-gpu",

    "--user-data-dir="+profile,"--remote-debugging-pipe","--window-size=1440,900","about:blank"];
  browser=spawn(env.KINET_BROWSER,args,{windowsHide:true,cwd:root,stdio:["ignore","ignore","pipe","pipe","pipe"]});
  browser.on("error",()=>problems.push("Could not start the isolated browser."));
  // Report known categories only. Browser diagnostics may contain local paths.
  const hints=new Set();
  browser.stderr.on("data",chunk=>{
    for(const pattern of ["No usable sandbox","Missing X server","Failed to connect to Wayland","Permission denied"]){
      if(chunk.includes(pattern))hints.add(pattern);
    }
  });
  function disconnected(reason){
    for(const rejectCall of pending.values())rejectCall({error:{message:reason}});
    pending.clear();
  }
  browser.once("exit",(code,signal)=>disconnected("Browser exited "+(signal??code)+" "+[...hints].join(", ")));
  browser.stdio[3].on("error",()=>disconnected("Browser command pipe closed"));
  browser.stdio[4].on("error",()=>disconnected("Browser event pipe closed"));
  let buffer=Buffer.alloc(0);
  browser.stdio[4].on("data",d=>{
    buffer=Buffer.concat([buffer,d]);
    let end;
    while((end=buffer.indexOf(0))>=0){
      const msg=JSON.parse(buffer.subarray(0,end));buffer=buffer.subarray(end+1);
      if(msg.id){pending.get(msg.id)?.(msg);pending.delete(msg.id)}
      if(msg.method==="Runtime.exceptionThrown")problems.push(msg.params.exceptionDetails.exception?.description?.split("\n")[0]||"script error");
      if(msg.method==="Network.requestWillBeSent"){
        const url=new URL(msg.params.request.url);
        if(url.protocol.startsWith("http")&&url.origin!==origin)problems.push("Nonlocal page request");
        requests.push(url.pathname);
      }
      if(msg.method==="Log.entryAdded"&&msg.params.entry.level==="error"&&msg.params.entry.source!=="network")
        problems.push(msg.params.entry.text.slice(0,180));
      listeners.get(msg.method)?.(msg.params);
    }
  });
  const handshake=performance.now();
  const version=await send("Browser.getVersion");
  out("Browser handshake ms: "+Math.round(performance.now()-handshake));
  out("Browser: "+version.product);
  startup.browser=version.product;
  const {targetId}=await send("Target.createTarget",{url:"about:blank"});
  sessionId=(await send("Target.attachToTarget",{targetId,flatten:true})).sessionId;
  for(const key of ["Page","Runtime","DOM","Network","Log"])await send(key+".enable");
  await send("Browser.setDownloadBehavior",{behavior:"allow",downloadPath:downloads,eventsEnabled:true},null);
  await resize(1440,900);
  await send("Page.navigate",{url:address});
  await wait(()=>visible((mode==="workbench"||mode==="rn-history"||mode==="rdj")?"#open":"#streams .stream"),"rendered stream inspector",40000);
  startup.first_view_ms=+(performance.now()-launched).toFixed(2);
}
async function wait(test,label,timeout=10000){
  const deadline=Date.now()+timeout;
  do{
    if(problems.length)throw Error(problems.join(" / "));
    if(label!=="clean stop" && server && server.exitCode!==null)throw Error("Application exited with code "+server.exitCode);
    const result=await test();
    if(result)return result;
    await delay(50);
  }while(Date.now()<deadline);
  throw Error("Timeout: "+label);
}
async function dom(expression){
  const answer=await send("Runtime.evaluate",{expression,returnByValue:true});
  if(answer.exceptionDetails)throw Error("DOM query failed: "+answer.exceptionDetails.text);
  return answer.result.value;
}
const q=s=>"document.querySelector("+JSON.stringify(s)+")";
const visible=s=>dom("!!"+q(s)+"?.getClientRects().length");
const text=s=>dom(q(s)+"?.textContent?.trim()");
const attr=(s,k)=>dom(q(s)+".getAttribute("+JSON.stringify(k)+")");
async function resize(width,height,dpr=1){
  await send("Emulation.setDeviceMetricsOverride",{width,height,deviceScaleFactor:dpr,mobile:false});
  await delay(95);
}
async function shot(name){
  await delay(100);
  const {data}=await send("Page.captureScreenshot",{format:"png",fromSurface:true});
  const bytes=Buffer.from(data,"base64");
  await fs.writeFile(path.join(run,name+".png"),bytes);
  out(name+" · "+bytes.length+" bytes");
}
const idle=()=>wait(()=>dom("!document.documentElement.hasAttribute('aria-busy')"),"settled UI",45000);
async function box(s){
  await idle();
  await wait(()=>visible(s),"visible "+s,25000);
  return dom(`(()=>{const el=${q(s)}; el.scrollIntoView({block:'nearest'});const r=el.getBoundingClientRect();return [r.x,r.y,r.width,r.height]})()`);
}
async function mouse(type,x,y,down=false){
  await send("Input.dispatchMouseEvent",{type,x,y,button:"left",buttons:down?1:0,clickCount:1});
}
async function click(s,rx=.5,ry=.5){
  const [left,top,w,h]=await box(s);
  const x=left+w*rx,y=top+h*ry;
  await mouse("mouseMoved",x,y);await mouse("mousePressed",x,y,true);await mouse("mouseReleased",x,y);
  await delay(50);
  if(s!=="#confirm-stop")await idle();
}
async function key(keyName,code,number,modifiers=0){
  const event={key:keyName,code,windowsVirtualKeyCode:number,modifiers};
  await send("Input.dispatchKeyEvent",{type:"rawKeyDown",...event});
  await send("Input.dispatchKeyEvent",{type:"keyUp",...event});
}
async function fill(s,value){
  await click(s);await key("a","KeyA",65,2);
  await send("Input.insertText",{text:String(value)});
}
async function output(name){
  const file=path.join(downloads,name);
  await wait(()=>fs.stat(file).then(v=>v.size>0,()=>false),name);
  return fs.readFile(file);
}
async function upload(s,file){
  const {root}=await send("DOM.getDocument");
  const {nodeId}=await send("DOM.querySelector",{nodeId:root.nodeId,selector:s});
  await idle();
  await send("DOM.setFileInputFiles",{nodeId,files:[file]});
  await idle();
}
async function noOverflow(){
  const width=await dom("document.documentElement.scrollWidth-innerWidth");
  assert.ok(width<=1,"Page is wider than its viewport by "+width+" px");
}
async function enterEnglish(){
  if((await attr("html","lang"))!=="en")await click("#lang");
  assert.equal(await attr("html","lang"),"en");
}
async function smoke(){
  await enterEnglish();
  await noOverflow();
  assert.equal(await text("#time"),"00:01.500");
  await shot("replay");
  await click("#lang");
  assert.equal(await attr("html","lang"),"zh-CN");
  await shot("replay-zh");
  await click("#lang");
  await resize(1280,720);await noOverflow();await shot("laptop");
  await resize(390,844);await noOverflow();await shot("narrow");
  await resize(1440,900);
}
async function finish(){
  if(browser?.exitCode===null){
    try{await send("Browser.close",{},null)}catch{}
    if(browser.exitCode===null)await Promise.race([once(browser,"exit"),delay(2500)]);
    if(browser.exitCode===null)browser.kill();
  }
  if(server?.exitCode===null&&closeOnError){
    await closeOnError().catch(()=>{});
    if(server.exitCode===null)await Promise.race([once(server,"exit"),delay(2500)]);
  }
  if(server?.exitCode===null)server.kill();
  // A descendant can inherit a pipe after the test process has already exited.
  for(const child of [server,browser]){
    for(const pipe of child?.stdio||[])pipe?.destroy();
  }
}
try{
  await launch();
  if(mode==="brand")await brand();
  else if(mode==="site")await site();
  else if(mode==="observations")await observations();
  else if(mode==="desk")await desk();
  else if(mode==="rdj")await rdjReview();
  else if(mode==="rn-history")await rnReview();
  else if(mode==="workbench")await workbench();
  else if(mode==="assistant-review")await assistantReview();
  else if(mode==="stress-review")await stressReview();
  else if(mode==="reset-review")await resetReview();
  else if(mode==="clock-review")await clockReview();
  else if(mode==="quality"){
    await enterEnglish();
    const input=path.resolve("examples/figure-eight.csv");
    const digest=sha(await fs.readFile(input));
    await click("#open");await upload("#file",input);
    await wait(async()=>await dom(q("#seq")+".value")==="F01","synthetic CSV import");
    await click("#mark");await fill("#label-text","Private interval");await fill("#to","2");await click("#save");
    await wait(async()=>await text("#label-count")==="1","saved interval");
    const bad=path.join(run,"invalid.csv");
    await fs.writeFile(bad,"schema,source,stream\nbroken,synthetic,encoder\n");
    await click("#open");await upload("#file",bad);
    await wait(()=>visible("#dialog-error"),"bad input rejected");
    await click("#cancel");assert.equal(await text("#label-count"),"1");
    await click("[data-nav=data]");await click("#groups");await click("#template");
    const map=JSON.parse(await output("kinet-groups.json"));
    map.subjects.F02=map.subjects.F01;
    const file=path.join(run,"subjects.json");
    await fs.writeFile(file,JSON.stringify(map));
    await click("#groups");await upload("#groups-file",file);
    await wait(async()=>await dom("document.querySelector('#data').textContent.includes('Holdout by subject')"),"subject split");
    for(const item of ["quality","probe","angle"]){
      await click("#quality-open");
      await wait(()=>visible("#timing-review"),"timing review");
      if(item==="quality")await shot("quality-en");
      if(item==="probe")await shot("quality-zh");
      await click("#save-"+item);
      await wait(async()=>!await visible("#dialog"),"download complete");
      if(item==="quality")await click("#lang");
    }
    const report=JSON.parse(await output("kinet-quality.json"));
    assert.equal(report.source_id,map.source_id);
    assert.equal(report.sequence,"F01");
    assert.equal(report.labels.length,1);
    assert.equal(report.groups.peers,2);
    assert.equal(report.groups.overlap,0);
    assert.equal(JSON.stringify(report).includes("Private interval"),false);
    assert.equal(sha(await output("kinet-probe.rvr")),report.probe.sha256);
    assert.deepEqual(await output("kinet-causal.csv"),await fs.readFile("examples/causal.csv"));
    assert.equal(digest,sha(await fs.readFile(input)));
    const reader=spawn(env.KINET_PYTHON,["-I","-B","-S","examples/readback.py",downloads],
      {cwd:root,windowsHide:true,stdio:"inherit"});
    assert.equal((await once(reader,"exit"))[0],0);
    await click("[data-nav=replay]");await click("#streams-tab");
    out("CSV import, invalid input preservation, labels, subjects and timing exports passed");
  }
  else if(mode==="storage"){
    const open=async()=>{
      await click("#archive-open");await click("#storage-open");
      await wait(()=>visible("#storage-state"),"storage preview",30000);
    };
    await enterEnglish();
    await open();
    assert.equal(await text("#dialog-title"),"Archive storage");
    assert.equal(await attr("#storage-state","data-state"),"copyReady");
    await shot("storage");
    await click("#cancel");
    assert.equal(await fs.stat(env.KINET_COPY).then(()=>true,e=>e.code==="ENOENT"?false:Promise.reject(e)),false);
    await click("#lang");
    await open();
    assert.equal(await text("#dialog-title"),"档案存储");
    await click("#copy-now");
    await wait(()=>visible("#copy-done"),"archive copy",45000);
    assert.equal(await attr("#copy-done","data-state"),"copyVerified");
    await click("#refresh-copy");
    await wait(()=>visible("#storage-state"),"recheck",30000);
    assert.equal(await attr("#storage-state","data-state"),"copyVerified");
    assert.equal(await visible("#copy-now"),false);
    for(const file of ["blocks.bin","receipts.jsonl","index.kix"]){
      assert.equal(sha(await fs.readFile(path.join(env.KINET_ARCHIVE,file))),
                   sha(await fs.readFile(path.join(env.KINET_COPY,file))));
    }
    await click("#cancel");
    out("Archive storage preview, cancel, verified copy and recheck passed");
  }
  else if(mode==="render"){
    await resize(1280,720,1);
    await click("#first");
    const memory=async()=>(await send("Runtime.getHeapUsage")).usedSize;
    const before=await memory();
    const result=await send("Runtime.evaluate",{awaitPromise:true,returnByValue:true,expression:`(async()=>{
      const step=document.getElementById("ahead"),time=document.getElementById("time");
      const frame=()=>new Promise(resolve=>requestAnimationFrame(resolve));
      const samples=[];
      for(let i=0;i<41;i++){
        await frame();
        const label=time.textContent,start=performance.now();
        step.click();
        const submitted=performance.now();
        if(label===time.textContent)throw Error("Frame did not advance");
        await frame();
        await frame();
        if(i)samples.push([submitted-start,performance.now()-start]);
      }
      return samples;
    })()`});
    assert.equal(result.result.value?.length,40);
    out(JSON.stringify({samples:result.result.value,heap:[before,await memory()]}));
  }
  else await smoke();
  if(mode==="full")await exercise();
  if(mode==="archive"){
    await click("#archive-open");await click("#run-query");
    await wait(()=>visible("[data-packet]"),"arrival results");
    await shot("archive");await click("[data-packet] button");
    await wait(async()=>!await visible("#dialog"),"jump");
    await click("[data-nav=data]");await click("#groups");await click("#template");
    const map=JSON.parse(await output("kinet-groups.json"));
    map.subjects.S002=map.subjects.S001;
    const input=path.join(run,"test-groups.json");
    await fs.writeFile(input,JSON.stringify(map));
    await click("#groups");await upload("#groups-file",input);
    await wait(async()=>await dom("document.querySelector('#data').textContent.includes('Holdout by subject')"),"group import");
    await shot("grouping");
    await click("#archive-open");await click("#run-list");await key("End","End",35);await key("Enter","Enter",13);
    await click("#select-run");await wait(async()=>!await visible("#dialog"),"archive switching");
    assert.equal(await dom(q("#seq")+".options.length"),5);
    await click("#archive-open");await click("#run-query");await shot("second-run");await click("#close");
  }
  if(mode==="profile")await profileUI();
  if(mode!=="brand"&&mode!=="site"&&mode!=="observations"&&mode!=="desk"&&mode!=="clock-review"&&mode!=="reset-review"&&mode!=="stress-review"&&mode!=="assistant-review"&&mode!=="workbench"&&mode!=="rn-history"&&mode!=="rdj"){
    await click("#brand");await click("#stop-session");await click("#cancel");
    assert.equal(await visible("#streams .stream"),true);
    await click("#brand");await click("#stop-session");await click("#confirm-stop");
    await wait(async()=>!(await visible("#brand")),"clean stop");
    if(server.exitCode===null)await Promise.race([once(server,"exit"),delay(3500)]);
    assert.equal(server.exitCode,0,"server exit status");
    out("Session stop cancellation and clean shutdown passed");
  }
  assert.deepEqual(problems,[]);
  out(JSON.stringify({passed:mode,requests:requests.length,offOrigin:0,errors:0}));
}catch(err){
  if(sessionId){
    try{
      out((await text("body")).replace(/\s+/g," ").slice(-900));
      await shot("failure");
    }catch{}
  }
  throw err;
}finally{await finish()}

async function site(){
  await send("Page.navigate",{url:pathToFileURL(path.join(root,"docs","index.html")).href});
  await wait(()=>dom("document.readyState==='complete' && typeof document.getElementById('lang')?.onclick==='function' && document.getElementById('screen')?.naturalWidth===1440"),"homepage");
  await enterEnglish();
  assert.ok((await text("#climate")).includes("climate CSV"));
  await noOverflow();await shot("site-desktop");
  for(const view of ["timing","dataset","learning","deployment","replay"]){
    await click("[data-view="+view+"]");
    await wait(()=>dom("document.getElementById('screen').complete && document.getElementById('screen').naturalWidth===1440"),"loaded screenshot");
    assert.ok((await attr("#full","href")).includes(view));
  }
  await click("#lang");
  await wait(async()=>await attr("html","lang")==="zh-CN","Chinese site");
  assert.equal(await attr("#full","href"),"images/replay-labeled-zh.png");
  const downloads=await dom("Array.from(document.querySelectorAll('#downloads a[href*=\"/releases/download/\"]'), a=>a.href)");
  assert.ok((await text("#climate")).includes("温湿度"));
  assert.equal(downloads.length,6);
  assert.equal(new Set(downloads).size,6);
  for(const link of downloads){
    assert.ok(link.startsWith("https://github.com/Zeruik/Kinet/releases/download/v0.11.0/"));
    const artifact=path.basename(new URL(link).pathname);
    assert.ok(["SHA256SUMS","kinet-0.11.0-portable.zip","kinet-0.11.0.pyz","kinet-0.11.0-windows-x64.zip","kinet-0.11.0-demo.zip","kinet-0.11.0-sdk.zip"].includes(artifact));
  }
  await resize(390,844);await noOverflow();await shot("site-narrow");
  await click(".button");await wait(()=>dom("location.hash==='#downloads'"),"download section");
  await closeOnError();
}
async function brand(){
  await send("Emulation.setDefaultBackgroundColorOverride",{color:{r:0,g:0,b:0,a:0}});
  for(const theme of ["dark","light"]){
    for(const size of [16,32,64,256]){
      const name="kinet-"+theme+"-"+size;
      const bytes=await fs.readFile(path.join(root,"assets",name+".svg"));
      await resize(size,size);
      await send("Page.navigate",{url:"data:image/svg+xml;base64,"+bytes.toString("base64")});
      await wait(()=>dom("document.documentElement.tagName==='svg'"),name);
      await shot(name);
    }
  }
}
async function exercise(){
  await click("[data-nav=timing]");await noOverflow();
  await wait(()=>visible("#timing-chart"),"timing chart");
  assert.equal(await dom(q("#scenario")+".value"),"outage");
  await click("#timing-chart",.55,.5);assert.ok(await dom("document.querySelector('#timing-chart').getBoundingClientRect().top>100"));await shot("timing");
  await click("#save-clock-input");
  const events=(await output("kinet-clock-outage-records.jsonl")).toString().trim().split("\n").map(JSON.parse);
  assert.equal(events.length,499);assert.ok(events.every(row=>!("truth_ns" in row)));
  await click("#lab-next");await click("#lab-prev");
  await click("#lang");await resize(390,844);await noOverflow();await shot("timing-narrow");
  await resize(1440,900);await click("#lang");
  await click("[data-nav=replay]");
  const tab=async name=>{
    await click("[data-nav="+name+"]");
    await wait(()=>visible("#"+name),"open "+name);
    await noOverflow();
  };
  const checkTime=async wanted=>assert.equal(await text("#time"),wanted);
  await click("#help");assert.match(await text("#dialog-content"),/TechABJ/);
  await click("#close");
  await click("[data-detail=encoder]");
  assert.ok((await text("#dialog-content")).includes("sim.encoder"));
  await click("#channel");await key("ArrowDown","ArrowDown",40);await key("Enter","Enter",13);
  await click("#close");assert.ok((await text("#track-keys")).includes("Y · m"));
  await click("[data-detail=encoder]");await click("#channel");await key("ArrowUp","ArrowUp",38);
  await key("Enter","Enter",13);await click("#close");
  assert.ok((await text("#track-keys")).includes("X · m"));
  await click("#first");await checkTime("00:00.000");
  assert.equal(await visible("#empty-vision"),true);
  await click("#ahead");await checkTime("00:00.050");
  await key("ArrowRight","ArrowRight",39);await checkTime("00:00.100");
  await click("#back");await checkTime("00:00.050");
  await click("#last");await checkTime("00:06.000");
  await click("#repeat");assert.equal(await attr("#repeat","aria-pressed"),"true");
  await click("#play");
  await wait(async()=>await text("#time")!=="00:00.000","running playhead");
  await delay(300);await click("#play");
  const paused=await text("#time");await delay(140);await checkTime(paused);
  assert.notEqual(paused,"00:06.000");
  await click("#repeat");
  await click("#palette");assert.equal(await text("#palette"),"Ice");
  await click("[data-filter=imu]");assert.equal(await dom("document.querySelectorAll('.key').length"),3);
  await click("[data-filter=imu]");
  const [l,top,width,height]=await box("#cursor");
  await mouse("mousePressed",l+10,top+height*.5,true);
  for(let i=1;i<=6;i++)await mouse("mouseMoved",l+5+(width-10)*i/24,top+45,true);
  await mouse("mouseReleased",l+5+(width-10)/4,top+45);await checkTime("00:01.500");
  await click("#next-seq");assert.equal(await dom(q("#seq")+".value"),"S002");
  await click("#prev-seq");assert.equal(await dom(q("#seq")+".value"),"S001");await checkTime("00:01.500");
  await click("#mark");await fill("#label-text","Cancel me");await click("#cancel");
  assert.equal(await text("#label-count"),"0");
  await click("#mark");await fill("#label-text","Turn · 转向");await fill("#to","0.5");await click("#save");
  await wait(()=>visible("#dialog-error"),"reversed interval error");
  assert.equal(await text("#label-count"),"0");
  await fill("#to","2");await click("#save");
  await wait(async()=>await text("#label-count")==="1","saved label");
  await click("#undo");assert.equal(await text("#label-count"),"0");
  await click("#redo");assert.equal(await text("#label-count"),"1");
  await click("#open-history");await shot("history");await click("#save-history");await click("#get-journal");
  const audit=await output("kinet-journal.jsonl");
  assert.equal(audit.toString().trim().split("\n").length,4);
  await fill("#label-query","转向");assert.equal(await visible(".jump"),true);
  await click("[data-edit]");await fill("#label-text","Turn · 转向 A");await click("#save");
  await wait(async()=>!await visible("#dialog"),"edited label");
  await click("#first");await click(".jump");await checkTime("00:01.500");
  await click("#export");await click("[data-export=labels]");
  const labels=JSON.parse(await output("kinet-labels.json"));
  assert.deepEqual(labels.labels,[{seq:"S001",start_ns:1500000000,end_ns:2000000000,text:"Turn · 转向 A"}]);
  await click("[data-edit]");await click("#delete-label");
  await wait(async()=>await text("#label-count")==="0","deleted label");
  await upload("#labels-file",path.join(downloads,"kinet-labels.json"));
  await wait(async()=>await text("#label-count")==="1","label restore");
  await click("#export");await click("[data-export=recording]");
  const saved=await output("kinet-recording.json");
  assert.equal(sha(saved),"72cf526d2d681fb499b0794959281c08071f6de89bc9962046e410688a28adf5");
  await click("#export");await click("[data-export=csv]");
  const csv=await output("kinet-recording.csv");
  assert.equal(sha(csv),"677709b0601c00c2fcb71b8be2c9edddfa53d2ee9d38802a73ca5aa120db994f");
  out("Transport, flags, filtering, label cancellation / validation / edit / restore, recording bytes passed");
  await click("#open");await click("#cancel");
  await click("#open");
  const malformed=path.join(run,"invalid.json");
  await fs.writeFile(malformed,'{"schema": null}');
  await upload("#file",malformed);
  await wait(()=>visible("#dialog-error"),"bad import error");
  await click("#cancel");assert.equal(await text("#label-count"),"1");
  await click("#open");await fill("#sequences","1");await click("#generate");
  await wait(async()=>!await visible("#dialog"),"synthetic generation");
  assert.equal(await dom(q("#seq")+".options.length"),1);
  await tab("learn");assert.equal(await visible("#train-now"),false);assert.equal(await visible("#more-data"),true);
  await click("#more-data");await upload("#file",path.join(downloads,"kinet-recording.csv"));
  await wait(async()=>await dom(q("#seq")+".options.length")===10,"CSV import");
  await checkTime("00:01.500");
  await tab("data");
  await fill("#find","S005");assert.equal(await dom("document.querySelectorAll('#seq-rows tr').length"),1);
  await fill("#find","S00");
  await click("#export-data");
  const data=JSON.parse(await output("kinet-dataset.json"));
  assert.deepEqual(data.split.test,["S005","S006"]);
  assert.equal(data.counts.train,757);
  await click("#flag-rows [data-jump] button");await checkTime("00:00.000");
  await tab("data");await click("#seq-rows [data-seq=S005] button");
  assert.equal(await dom(q("#seq")+".value"),"S005");
  await click("#cursor",.25);
  await tab("learn");await click("#train-now");
  await wait(()=>visible("#try-deploy"),"held-out evaluation",25000);
  await click("#save-metrics");
  const metrics=JSON.parse(await output("kinet-metrics.json"));
  assert.equal(metrics.test_samples,187);
  assert.ok(Math.abs(metrics.rmse_m-.001237365563045494)<1e-12);
  assert.ok(metrics.rmse_m<metrics.baseline_rmse_m);
  await click("#save-model");
  const model=JSON.parse(await output("kinet-model.json"));
  assert.equal(model.sha256,metrics.model_sha256);
  await delay(3100);
  await shot("learning");
  await click("#try-deploy");
  await click("#save-bundle");
  const bundle=JSON.parse(await output("kinet-bundle.json"));
  assert.equal(bundle.model_sha256,model.sha256);
  await fill("#infer-index","1");await click("#run-infer");
  await wait(()=>visible("#infer-status"),"not enough frames");
  await click("#next-valid");await click("#run-infer");
  await wait(async()=>!!(await text("#infer-values"))?.includes("Recorded displacement"),"software inference");
  const reference=await text("#infer-values");
  const damaged=path.join(run,"damaged.json");
  bundle.bias[0]+=1;
  await fs.writeFile(damaged,JSON.stringify(bundle));
  await upload("#bundle-file",damaged);
  await wait(async()=>!!(await text("#toast"))?.includes("checksum"),"rejected modified bundle");
  await upload("#bundle-file",path.join(downloads,"kinet-bundle.json"));
  await wait(()=>visible("#session-model"),"imported deployment");
  await click("#run-infer");
  await wait(async()=>await text("#infer-values")===reference,"restored deployment");
  await click("#session-model");
  await click("#run-infer");
  await wait(async()=>await text("#infer-values")===reference,"session inference");
  await tab("data");await wait(async()=>!await visible("#toast"),"recovered feedback");await shot("dataset");
  await tab("deploy");await delay(180);await shot("deployment");
  await tab("replay");await click("#ahead");await tab("deploy");
  assert.ok((await text("#infer-values")).includes("Waiting for inference"),"Stale forecast after replay seek");
  await tab("replay");await click("#open");await upload("#file",path.join(downloads,"kinet-recording.json"));
  await wait(async()=>!await visible("#dialog"),"JSON import");
  await click("#labels-tab");await upload("#labels-file",path.join(downloads,"kinet-labels.json"));
  await wait(async()=>await text("#label-count")==="1","label after JSON import");
  await send("Page.reload",{ignoreCache:true});
  await wait(async()=>await visible("#streams .stream")&&await text("#label-count")==="1","reload recovery");
  await click("#export");await click("[data-export=labels]");
  await delay(3200);
  await enterEnglish();
  await click("#palette");
  await mouse("mouseMoved",10,10);
  await shot("replay-labeled");
  await click("#lang");await shot("replay-labeled-zh");
  out("CSV + JSON, failed load recovery, generation, dataset, train, deploy, tamper rejection, reload passed");
}

/** Record visible updates under software rendering. This observes DOM commits,
 * not display scan-out, physical monitor refresh, power, VRAM or motion accuracy.
 */
async function profileUI(){
  await send("Performance.enable");
  const metrics=async()=>Object.fromEntries((await send("Performance.getMetrics")).metrics.map(v=>[v.name,v.value]));
  const summary={schema:"kinet.ui-profile/1",platform:process.platform,software_rendering:true,
    browser_start_included:true,...startup,measurements:[]};
  for(const scale of [1,1.5,2]){
    await resize(1280,720,scale);await noOverflow();await click("#first");
    assert.equal(await text("#time"),"00:00.000");
    const memory=(await send("Runtime.getHeapUsage")).usedSize;
    const before=await metrics();
    const intervalRequest=send("Runtime.evaluate",{awaitPromise:true,returnByValue:true,expression:`new Promise(resolve=>{
      const element=document.getElementById("time");
      const changes=[];
      const observer=new MutationObserver(()=>{
        const stamp=element.textContent;
        if(stamp!==changes.at(-1)?.stamp)changes.push({stamp,t:performance.now()});
      });
      observer.observe(element,{childList:true,subtree:true,characterData:true});
      setTimeout(()=>{observer.disconnect();resolve(changes)},2500);
    })`});
    await click("#play");const response=await intervalRequest;await click("#play");
    const changes=response.result.value;
    const after=await metrics(), heap=(await send("Runtime.getHeapUsage")).usedSize;
    assert.ok(changes.length>2,"No visible timeline updates");
    const intervals=changes.slice(1).map((v,i)=>v.t-changes[i].t);
    const p95=series=>+series.slice().sort((a,b)=>a-b)[Math.ceil(series.length*.95)-1].toFixed(3);
    const [left,top,w,h]=await box("#ahead");
    const requests=[];
    for(let i=0;i<20;i++){
      const prior=await text("#time");
      const start=performance.now();
      await mouse("mousePressed",left+w/2,top+h/2,true);await mouse("mouseReleased",left+w/2,top+h/2);
      const current=await text("#time");
      assert.notEqual(prior,current);
      requests.push(performance.now()-start);
    }
    const record={dpr:scale,viewport:[1280,720],samples:changes.length,
      update_hz:+(1000*intervals.length/(changes.at(-1).t-changes[0].t)).toFixed(2),
      update_gap_p95_ms:p95(intervals),step_to_readback_p95_ms:p95(requests),
      renderer_task_ms:+((after.TaskDuration-before.TaskDuration)*1000).toFixed(2),
      renderer_script_ms:+((after.ScriptDuration-before.ScriptDuration)*1000).toFixed(2),
      js_heap_start_bytes:memory,js_heap_end_bytes:heap};
    summary.measurements.push(record);out(JSON.stringify(record));
  }
  await resize(1280,720);
  await send("Network.emulateNetworkConditions",{offline:true,latency:0,downloadThroughput:0,uploadThroughput:0});
  await click("#first");await click("#ahead");assert.equal(await text("#time"),"00:00.050");
  await click("#export");await click("[data-export=recording]");
  await wait(()=>visible("#dialog-error"),"offline warning");
  await click("#close");
  await send("Network.emulateNetworkConditions",{offline:false,latency:0,downloadThroughput:-1,uploadThroughput:-1});
  await click("#export");await click("[data-export=recording]");
  const bytes=await output("kinet-recording.json");
  assert.equal(sha(bytes),"72cf526d2d681fb499b0794959281c08071f6de89bc9962046e410688a28adf5");
  summary.offline="Browser network disabled after load. Local stepping, failed export and byte-verified recovery passed.";
  await fs.writeFile(path.join(run,"profile.json"),JSON.stringify(summary,null,2)+"\n");
  out(JSON.stringify(startup));
}

async function observations(){
  await send("Page.navigate",{url:pathToFileURL(path.resolve(env.KINET_REVIEW)).href});
  await wait(()=>visible("#group2"),"offline observations");
  assert.ok((await text("#group0")).includes("6 / 8"));
  await click("#filter");
  assert.equal(await dom("document.querySelectorAll('#timeline button').length"),2);
  assert.ok((await text("#outcome")).includes("495 – 525"));
  await click("#timeline button:nth-child(2)");
  assert.ok((await text("#detail")).includes("确认迟到"));
  await click("#lang");
  assert.ok((await text("#detail")).includes("late confirmation"));
  assert.ok((await text("#detail")).includes("2650"));
  await shot("east");
  await click("#group1");
  assert.ok((await text("#issues")).includes("clock regression"));
  await click("#group2");
  assert.equal(await dom("document.querySelectorAll('#timeline .matched').length"),0);
  await click("#map");
  await resize(390,844);await noOverflow();await shot("mobile");
  await resize(1280,820);
  await click("#open-editor");
  const parent=path.dirname(path.resolve(env.KINET_REVIEW));
  const source=path.resolve(parent,"../input/observations.csv");
  const updated=()=>wait(async()=> (await text("#notice")).startsWith("Updated"),"updated report");
  await upload("#csv",source);
  await click("#apply");await updated();
  assert.ok((await text("#group0")).includes("6 / 8"));
  await fill("#edit-temperature-offset_ms","-989");
  await fill("#limits-max_skew_ms","525");
  await click("#apply");await updated();
  assert.ok((await text("#group0")).includes("7 / 8"));
  for(const name of ["mapping.json","quality.json","features.jsonl"]){
    await click("#get-"+name.split(".")[0]);
    const bytes=await output(name);
    assert.deepEqual(bytes,await fs.readFile(path.resolve(parent,"../expected",name)),name);
    if(env.KINET_RECEIVED)await fs.writeFile(path.join(env.KINET_RECEIVED,name),bytes,{flag:"wx"});
  }
  await fill("#edit-temperature-error_ms","-1");
  await click("#apply");
  await wait(async()=> (await text("#notice")).startsWith("Previous"),"invalid bound");
  assert.ok(await dom("document.querySelector('#save').disabled"));
  assert.ok((await text("#group0")).includes("7 / 8"));
  await fill("#edit-temperature-error_ms","5");
  await upload("#csv",path.resolve(parent,"../input/mapping.json"));
  await click("#apply");
  await wait(async()=> (await text("#notice")).startsWith("Previous"),"invalid CSV");
  assert.ok((await text("#group0")).includes("7 / 8"));
  await noOverflow();
  // Correct the rejected file, then reopen the original report with a new document.
  await upload("#csv",source);
  await click("#apply");await updated();
  await send("Page.navigate",{url:"about:blank"});
  await wait(()=>dom("location.href==='about:blank'"),"closed report");
  await send("Page.navigate",{url:pathToFileURL(path.resolve(env.KINET_REVIEW)).href});
  await wait(()=>visible("#group0"),"reopened");
  assert.ok((await text("#group0")).includes("6 / 8"));
  await click("#open-editor");await click("#restore-panel");
  await upload("#csv",path.resolve(parent,"../future.csv"));
  await upload("#prior",path.join(downloads,"quality.json"));
  await click("#restore");
  await wait(async()=> (await text("#notice")).includes("mismatch"),"mismatched receipt");
  assert.ok(await dom("document.querySelector('#save').disabled"));
  await upload("#csv",source);
  await click("#restore");
  await wait(async()=> (await text("#notice")).startsWith("Restored"),"restored report");
  assert.ok((await text("#group0")).includes("7 / 8"));
  assert.equal(await dom("document.querySelector('#edit-temperature-offset_ms').value"),"-989");
  await noOverflow();await resize(390,844);await noOverflow();await shot("restored");
  out("Restored after closing, refused wrong CSV and retained previous, corrected CSV accepted");
  out("Imported, remapped, three downloads matched Python, two failures retained previous report");
  await closeOnError();
}

async function desk(){
  const dir=path.resolve(env.KINET_DESK);
  const audit=JSON.parse(await fs.readFile(path.join(dir,"audit.json"),"utf8"));
  await send("Page.navigate",{url:pathToFileURL(path.join(dir,"timeline.html")).href});
  await wait(()=>visible("#light0"),"desk timeline");
  assert.equal(await text("#light0"),"2 / 3");
  assert.ok((await text("#gaps")).includes("#2–2"));
  await click("#light0");await click("#row2");
  assert.ok((await text("#detail")).includes("采集区间跨界"));
  await click("#lang");
  await click("#light1");
  const r=audit.rows.find(x=>x.reason==="late");
  for(const str of ["late",r.row_sha256,r.proof_sha256,"2001",audit.windows[1].sha256])
    assert.ok((await text("#detail")).includes(str));
  await upload("#raw",path.resolve(dir,"../future/light.jsonl"));
  await wait(async()=> (await text("#status")).includes("not verified"),"changed stream rejected");
  assert.equal(await text("#preview"),"");
  await upload("#raw",path.resolve(dir,"../sources/light.jsonl"));
  await wait(async()=> (await text("#status")).includes("matched"),"original row verified");
  assert.deepEqual(JSON.parse(await text("#preview")),r.record);
  await shot("late");
  await click("#mass1");
  assert.ok((await text("#detail")).includes("unknown confirmation"));
  assert.equal(await text("#surface1"),"0 / 1");
  await click("#mass2");
  assert.ok((await text("#detail")).includes("E1 / seq 0"));
  await click("#w4");
  assert.ok((await text("#nothing")).includes("Nothing filled"));
  assert.equal(await visible("#detail"),false);
  await click("#all");
  assert.equal(await dom("document.querySelectorAll('#rows button').length"),14);
  await click("#binding");
  assert.ok((await text("#pins")).includes(audit.plan_sha256));
  await resize(390,844);await noOverflow();await shot("trace");
  await closeOnError();
}

async function clockReview(){
  const rootDir=path.resolve(env.KINET_CLOCK_DIR);
  const url=pathToFileURL(path.join(rootDir,"view","review.html")).href;
  await send("Page.navigate",{url});
  await wait(()=>visible("#w4"),"clock review");
  assert.ok(await dom("document.getElementById('save').disabled"));
  await click("#later");
  assert.ok((await text("#history")).includes("late · 2001 ms / 2000 ms"));
  assert.ok((await text("#history")).includes("unknown"));
  await click("#later");
  await click("#w1");
  assert.ok((await text("#rows")).includes("pending_confirmation"));
  assert.ok(!(await text("#rows")).includes("2001 ms"));
  assert.ok((await text("#rows")).includes("boundary"));
  await click("#w2");
  assert.ok((await text("#rows")).includes("no_anchor"));
  assert.ok((await text("#w2")).includes("2/3"));
  await click("#accept");
  assert.equal(await dom("document.getElementById('save').disabled"),false);
  await fill("#light","-1");
  assert.ok((await text("#status")).includes("Invalid"));
  await fill("#light","30000");
  assert.ok((await text("#w2")).includes("1/3"));
  assert.ok(await dom("document.getElementById('save').disabled"));
  assert.equal(await dom("document.getElementById('accept').checked"),false);
  await click("#accept");await click("#save");
  const bytes=await output("approval.json");
  assert.deepEqual(bytes,await fs.readFile(path.join(rootDir,"expected.json")));
  await fs.writeFile(path.join(rootDir,"download.json"),bytes,{flag:"wx"});
  await send("Page.navigate",{url:"about:blank"});
  await wait(()=>dom("location.href==='about:blank'"),"closed review");
  await send("Page.navigate",{url});
  await wait(()=>visible("#w4"),"reopened");
  assert.ok((await text("#w2")).includes("2/3"));
  await upload("#file",path.join(downloads,"approval.json"));await click("#restore");
  await wait(async()=> (await text("#status")).includes("Restored"),"restored");
  assert.equal(await dom("document.getElementById('light').value"),"30000");
  assert.ok((await text("#w2")).includes("1/3"));
  await upload("#file",path.join(rootDir,"other.json"));await click("#restore");
  await wait(async()=> (await text("#status")).includes("Rejected"),"wrong source");
  assert.equal(await dom("document.getElementById('light').value"),"30000");
  await click("#w2");await shot("review");
  await click("#w4");assert.ok((await text("#rows")).includes("No receipts"));
  await resize(390,844);await noOverflow();await shot("empty");
  out("Clock consent invalidated on edit, download matched, restored, wrong source refused");
  await closeOnError();
}

async function resetReview(){
  const dir=path.resolve(env.KINET_CLOCK_DIR);
  const url=pathToFileURL(path.join(dir,"review.html")).href;
  await send("Page.navigate",{url});
  await wait(()=>visible("#massconfirm"),"reset review");
  await click("#lightconfirm");
  assert.ok(await dom("document.getElementById('save').disabled"));
  await click("#massreject");
  await wait(async()=> (await text("#frames")).includes("late_arrival"),"rejected cut");
  assert.ok((await text("#frames")).includes("no_anchor"));
  await click("#lightreject");await click("#massconfirm");
  await wait(async()=> (await text("#metrics")).includes("review 13/17"),"comparison");
  assert.ok((await text("#frames")).includes("pending_review"));
  await click("#save");
  const bytes=await output("approval.json");
  assert.deepEqual(bytes,await fs.readFile(path.join(dir,"expected.json")));
  await fs.writeFile(path.join(dir,"download.json"),bytes,{flag:"wx"});
  await send("Page.navigate",{url:"about:blank"});
  await wait(()=>dom("location.href==='about:blank'"),"closed");
  await send("Page.navigate",{url});
  await wait(()=>visible("#file"),"opened");
  await upload("#file",path.join(downloads,"approval.json"));await click("#restore");
  await wait(async()=> (await text("#state")).includes("Restored"),"restored");
  await upload("#file",path.join(dir,"other.json"));await click("#restore");
  await wait(async()=> (await text("#state")).includes("Rejected"),"rejected");
  assert.ok((await text("#metrics")).includes("review 13/17"));
  await resize(390,844);await noOverflow();await shot("reset");
  out("Reset split and keep, locked windows, download, reopen and rejection passed");
  await closeOnError();
}

async function stressReview(){
  const dir=path.resolve(env.KINET_CLOCK_DIR);
  const url=pathToFileURL(path.join(dir,"review.html")).href;
  await send("Page.navigate",{url});
  await wait(()=>visible("#r2"),"stress review");
  assert.ok(await dom("document.getElementById('save').disabled"));
  await click("#r4");
  assert.ok(!(await dom("!!document.getElementById('split')")));
  await click("#keep");assert.ok((await text("#summary")).includes("109/115"));
  await click("#hold");assert.ok((await text("#summary")).includes("49/115"));
  for(const i of [2,3,5,6,8,9]){
    await click("#r"+i);await click(i<4?"#split":"#hold");
  }
  await click("#save");
  const bytes=await output("approval.json");
  assert.deepEqual(bytes,await fs.readFile(path.join(dir,"expected.json")));
  await fs.writeFile(path.join(dir,"download.json"),bytes,{flag:"wx"});
  await send("Page.navigate",{url:"about:blank"});
  await wait(()=>dom("location.href==='about:blank'"),"closed");
  await send("Page.navigate",{url});
  await wait(()=>visible("#file"),"opened");
  await upload("#file",path.join(downloads,"approval.json"));await click("#restore");
  await wait(async()=> (await text("#status")).includes("Restored"),"restored");
  await click("#r2");assert.ok((await text("#summary")).includes("109/115"));
  await upload("#file",path.join(dir,"other.json"));await click("#restore");
  await wait(async()=> (await text("#status")).includes("Rejected"),"rejected");
  assert.ok((await text("#summary")).includes("109/115"));
  await resize(390,844);await noOverflow();await shot("stress");
  out("Stress locked decisions, keep/hold/split, download, restored, bad receipt rejected");
  await closeOnError();
}

async function assistantReview(){
  const dir=path.resolve(env.KINET_CLOCK_DIR);
  const url=pathToFileURL(path.join(dir,"review.html")).href;
  await send("Page.navigate",{url});
  await wait(()=>visible("#r0"),"manual review");
  assert.ok(await dom("!document.querySelector('#assist').checked && document.querySelector('#save').disabled"));
  assert.ok(!(await visible("#hint")));
  await click("#r5");await click("#assist");
  assert.ok((await text("#hint")).includes("可能重启"));
  assert.equal(await dom("document.querySelector('#choice').value"),"");
  for(const [i,n] of [3,5,2,5,2,3].entries()){
    await click("#r"+i);
    if(i===2||i===4)assert.ok(await dom("document.querySelector('#choice').options[5].disabled"));
    await click("#choice");
    for(let j=0;j<n;j++)await key("ArrowDown","ArrowDown",40);
    await key("Enter","Enter",13);await idle();
    assert.equal(await dom("document.querySelector('#choice').selectedIndex"),n);
  }
  assert.ok((await text("#summary")).includes("111/117"));
  await click("#save");
  const bytes=await output("approval.json");
  assert.deepEqual(bytes,await fs.readFile(path.join(dir,"expected.json")));
  await fs.writeFile(path.join(dir,"download.json"),bytes,{flag:"wx"});
  await send("Page.navigate",{url:"about:blank"});
  await wait(()=>dom("location.href==='about:blank'"),"closed");
  await send("Page.navigate",{url});
  await wait(()=>visible("#file"),"reopened");
  await upload("#file",path.join(downloads,"approval.json"));await click("#restore");
  await wait(async()=> (await text("#status")).includes("Restored"),"restored");
  await click("#r5");
  assert.ok((await text("#summary")).includes("111/117"));
  await upload("#file",path.join(dir,"other.json"));await click("#restore");
  await wait(async()=> (await text("#status")).includes("Rejected"),"rejected");
  assert.ok((await text("#summary")).includes("111/117"));
  await resize(390,844);await noOverflow();await shot("assistant");
  out("Assistant manual default, opt-in, reject false alarm, hold, split, download, restore and refusal passed");
  await closeOnError();
}

async function workbench(){
  const dir=path.dirname(path.dirname(path.resolve(archive)));
  const get=async name=>fs.readFile(path.join(dir,name));
  const open=async()=>{
    await upload("#input",path.join(dir,"view","validated.json"));await click("#open");
    await wait(()=>visible("#light-0-anchor"),"import");
  };
  const lock=async(i)=>{
    for(const name of i===5?[]:["light-0-anchor",i<3?"mass-0-anchor":i===3?"mass-1-hold":"mass-1-reset","surface-0-anchor"])
      await click("#"+name);
    await click("#lock");
    await wait(async()=> (await text("#history")).includes(i*1000+" ms"),"lock "+i);
  };
  const save=async(i)=>{
    const bytes=await get(i+".json"),name="receipt-"+sha(bytes).slice(0,16)+".json";
    await click("#save");assert.deepEqual(await output(name),bytes);
    return path.join(downloads,name);
  };
  await upload("#input",path.join(dir,"bad.json"));await click("#open");
  await wait(async()=> (await text("#status")).includes("拒绝"),"wrong input");
  await open();assert.ok(await dom("document.querySelector('#lock').disabled"));
  await click("#risk");assert.ok((await text("#cards")).includes("可能乱序"));
  await lock(1);await lock(2);
  assert.ok(await dom("document.querySelector('#mass-1-reset').disabled"));
  assert.ok((await text("#cards")).includes("no_anchor"));
  await lock(3);
  const saved=await save(3);
  assert.ok(await dom("document.querySelector('#features').disabled"));
  await send("Page.navigate",{url:"about:blank"});
  await wait(()=>dom("location.href==='about:blank'"),"close");
  await send("Page.navigate",{url:pathToFileURL(path.resolve(archive)).href});
  await wait(()=>visible("#open"),"reopen");await open();
  await upload("#file",saved);await click("#restore");
  await wait(async()=> (await text("#status")).includes("已复算"),"restore");
  for(const name of ["bad.json","1.json"]){
    await upload("#file",path.join(dir,name));await click("#restore");
    await wait(async()=> (await text("#status")).includes("拒绝"),"invalid history");
    assert.ok((await text("#heading")).includes("4000"));
  }
  await lock(4);assert.ok((await text("#cards")).includes("空窗"));await lock(5);
  const id=sha(await get("5.json")).slice(0,16);
  await save(5);
  for(const [kind,ext,button] of [["features","jsonl","features"],["retrospective","json","report"]]){
    await click("#"+button);
    assert.deepEqual(await output(kind+"-"+id+"."+ext),await get("export/"+kind+"."+ext));
  }
  await send("Page.navigate",{url:"about:blank"});
  await wait(()=>dom("location.href==='about:blank'"),"close original");
  await send("Page.navigate",{url:pathToFileURL(path.resolve(archive)).href});
  await wait(()=>visible("#open"),"branch");await open();
  await upload("#file",saved);await click("#restore");
  await wait(async()=> (await text("#status")).includes("已复算"),"branch prefix");
  for(const name of ["light-0-reject","mass-1-reset","surface-0-anchor","lock"])await click("#"+name);
  await wait(async()=> (await text("#history")).includes("4000 ms"),"branch lock");
  await lock(5);await save("fork");
  const branchId=sha(await get("fork.json")).slice(0,16);
  await click("#features");
  assert.deepEqual(await output("features-"+branchId+".jsonl"),await get("fork/features.jsonl"));
  assert.deepEqual(await fs.readFile(saved),await get("3.json"));
  await resize(390,844);await noOverflow();await shot("workbench");
  out("Workbench UI input, locked prefix, restore, rollback refusal, features and retrospective matched");
}

async function rdjReview(){
  const base=path.dirname(path.resolve(archive));
  const pathOf=(...parts)=>path.join(base,"normal",...parts);
  const pin=await fs.readFile(pathOf("pin"),"ascii");
  await upload("#raw",pathOf("archive.rn1"));
  await upload("#events",pathOf("ordinary","events"));
  await upload("#marks",pathOf("ordinary","marks"));
  await fill("#session","abcdef0123456789".repeat(2));
  await fill("#pin","0".repeat(64));
  await click("#open");await wait(async()=> (await text("#error")).includes("确认"),"consent");
  await click("#agree");await click("#open");
  await wait(async()=> (await text("#error")).includes("摘要"),"pin mismatch");
  await fill("#pin",pin);await click("#open");
  await wait(()=>visible("#result"),"closed history");
  assert.ok((await text("#summary")).includes("处理确认 4"));
  assert.ok((await text("#details")).includes("delivered / unknown"));
  assert.ok((await text("#details")).includes("source_late"));
  await click("#save");
  assert.deepEqual(await output("review-"+pin.slice(0,16)+".json"),await fs.readFile(pathOf("report.json")));
  await resize(390,844);await noOverflow();await shot("rdj");
  await upload("#marks",path.join(base,"slow","lagging","marks"));
  assert.ok(!(await visible("#result")));
  await click("#open");await wait(async()=> (await text("#error")).includes("摘要"),"slot mix");
  out("RDJ1 GUI consent, independent pin, correction, exact download and mixed markers passed");
}

async function rnReview(){
  const dir=path.dirname(path.resolve(archive));
  const raw=await fs.readFile(path.join(dir,"room.rn1"));
  await click("#example");
  await upload("#input",path.join(dir,"bad-0.rn1"));await click("#open");
  await wait(async()=> (await text("#error")).includes("截断"),"truncated");
  assert.ok(!(await visible("#result")));
  await upload("#input",path.join(dir,"room.rn1"));await click("#open");
  await wait(()=>visible("#save"),"history");
  assert.ok((await text("#summary")).includes("交付未知 9"));
  assert.ok((await text("#summary")).includes("因果特征 0"));
  assert.ok((await text("tr.late")).includes("21.300"));
  await click("#save");
  const bytes=await output("history-"+sha(raw).slice(0,16)+".json");
  assert.deepEqual(bytes,await fs.readFile(path.join(dir,"history.json")));
  await click("#mode");await key("ArrowDown","ArrowDown",40);await key("Enter","Enter",13);
  await fill("#pin",sha(raw));await click("#open");
  await wait(async()=> (await text("#error")).includes("数据行摘要"),"wrong body pin");
  await fill("#pin","5c1b1d10530eba14e2b1d10729cdd8e458f42379bf6a2080b3a2fc847fcda7aa");await click("#open");
  await wait(()=>visible("#result"),"body pin");
  await click("#example");
  await upload("#input",path.join(dir,"edge.rn1"));
  assert.ok(!(await visible("#result")));
  await click("#open");await wait(async()=> (await text("#error")).includes("整档"),"bad pin");
  await fill("#pin",sha(await fs.readFile(path.join(dir,"edge.rn1"))));await click("#open");
  await wait(()=>visible("#result"),"new source");
  assert.ok((await text("#rows")).includes("9223372036854775807"));
  assert.equal(await dom("document.querySelectorAll('tr.late').length"),2);
  await resize(390,844);await noOverflow();await shot("history");
  out("RN1 GUI truncation, pinned import, history-only download, invalidation, correction and int63 passed");
}
