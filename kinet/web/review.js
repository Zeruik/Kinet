// User-initiated review tools. Paths remain private to the local process.
import {t} from "./locale.js";

export function createReview(ui) {
  const {S,$,api,task,modal,dialog,button,download,message,onFile,fileText,
    esc,fmt,num,time,option,kv,renderLabels,redraw,loadSummary,navigate,jump} = ui;

  function refresh(updated, dirty) {
    Object.assign(S.summary,updated);
    S.dirty=dirty&&!updated.journal.persistent;
    S.labelsView=true;
    $("label-query").value="";
    renderLabels();
    redraw();
    dialog.close();
  }

  async function apply(action) {
    const update=await api(action,{revision:S.summary.revision});
    refresh(update,true);
    message(t(action)+" · "+t("revision")+" "+update.revision);
  }
  function confirmHistory(){
    modal("history",`<p class="notice">${t("journalPrivacy")}</p>
      <div class="actions">${button("cancel","cancel")}${button("get-journal","saveHistory","primary","download")}</div>`);
    $("get-journal").onclick=()=>download("journal");
  }
  async function history(){
    const {journal:j,events}=await api("history");
    if(j.head!==S.summary.journal.head)throw Error(t("historyStale"));
    const rows=events.map(row=>`<tr>
      <td>r${row.revision}</td>
      <td>${t(row.action==="edit"?"changed":row.action)}</td>
      <td class="mono">${row.action==="edit"?`+${row.added} / −${row.removed}`:"r"+row.target}</td>
      <td class="mono muted">${row.sha256.slice(0,9)}</td>
    </tr>`).join("");
    modal("history",`<p>${t(j.persistent?"journalBound":"memoryOnly")}</p>
      ${kv("revision",j.revision)}${kv("headDigest",j.head)}
      ${events.length?`<div class="scroll audit-table"><table><thead><tr>
      <th>${t("revision")}</th><th>${t("action")}</th><th>${t("change")}</th><th>SHA-256</th>
      </tr></thead><tbody>${rows}</tbody></table></div>`:""}
      ${j.revision>32?`<p>${t("recentOnly")}</p>`:""}
      <div class="actions">
        ${!j.revision&&!j.persistent?button("restore-journal","restoreHistory","","folder"):""}
        ${j.revision?button("save-history","saveHistory","primary","download"):""}
        ${button("cancel","close")}
      </div>`);
    if($("save-history"))$("save-history").onclick=confirmHistory;
    if($("restore-journal"))$("restore-journal").onclick=()=>$("journal-file").click();
  }

  onFile("journal-file",async file=>{
    const raw=await fileText(file,8*1024*1024);
    const update=await api("restore",{raw,revision:S.summary.revision});
    refresh(update,false);
    message(t("historyRestored")+" · r"+update.revision);
  });

  async function setGroups(payload){
    const summary=await api("groups",{...payload,revision:S.summary.revision});
    S.summary=summary;
    S.split=null;S.splitError="";S.report=null;S.bundle=null;S.lastPrediction=null;
    dialog.close();
    await navigate("data");
    message(t("groupChanged"));
  }

  function groups(){
    const grouped=S.summary.grouped;
    modal("editGroups",`<p>${t("groupHint")}</p>
      <p>${t("groupPrivacy")}</p>
      <p class="notice">${t("groupWarning")}</p>
      <div class="actions start">${button("template","template","","download")}
        ${button("choose-groups","loadGroups","primary","folder")}</div>
      ${grouped?`<div class="actions start">${button("reset-groups","resetGroups")}</div>`:""}`);
    $("template").onclick=()=>download("groups");
    $("choose-groups").onclick=()=>$("groups-file").click();
    if(grouped)$("reset-groups").onclick=()=>task(()=>setGroups({reset:true}));
  }

  onFile("groups-file",async file=>setGroups({raw:await fileText(file,128*1024)}));

  async function selectRun(run_id){
    const summary=await api("select_run",{run_id,revision:S.summary.revision});
    await loadSummary(summary);
    dialog.close();
  }
  async function storage(){
    const info=await api("storage",{command:"preview"});
    if(info.state==="copying")return progress();
    const size=n=>{
      const scale=Math.min(4,Math.floor(Math.log2(Math.max(1,n))/10));
      return scale?(n/1024**scale).toFixed(2)+" "+["B","KiB","MiB","GiB","TiB"][scale]:num(n)+" B";
    };
    const volume=v=>t(v.kind)+" · "+t("volumeFree")+" "+size(v.free);
    modal("storageTitle",`${kv("volumeSource",volume(info.volume))}
      ${info.size?kv("volumeSize",size(info.size)):""}
      ${info.target?kv("volumeName",info.name)+kv("volumeTarget",volume(info.target)):""}
      ${info.target&&info.required?kv("volumeNeed",size(info.required)):""}
      ${info.same_device?"<p>"+t("sameVolume")+"</p>":""}
      <p class="notice" id="storage-state" data-state="${info.state}">${t(info.state)}</p>
      ${info.hashes?`<details class="storage-hashes"><summary>${t("copyHashes")}</summary>
        ${Object.entries(info.hashes).map(([k,v])=>`<p>${esc(k)}<br><code>${esc(v)}</code></p>`).join("")}</details>`:""}
      <div class="actions">${button("cancel","cancel")}${button("refresh-copy","copyCheck")}
      ${info.ticket?button("copy-now","copyNow","primary"):""}</div>`);
    $("refresh-copy").onclick=()=>task(storage);
    if(info.ticket)$("copy-now").onclick=()=>task(async()=>{
      await api("storage",{command:"copy",ticket:info.ticket});
      progress();
    });
  }

  function progress(){
    modal("storageTitle",`<p role="status" id="copy-progress">${t("copying")}</p>
      <div class="actions">${button("stop-copy","copyStop")}</div>`);
    const label=$("copy-progress");
    const cancel=()=>api("storage",{command:"cancel"}).catch(e=>message(e.message,true));
    $("stop-copy").onclick=cancel;
    const onClose=()=>{if(label.isConnected)cancel()};
    dialog.addEventListener("close",onClose,{once:true});
    const poll=async()=>{
      if(!dialog.open||!label.isConnected)return;
      try{
        const result=await api("storage",{command:"status"});
        if(!dialog.open||!label.isConnected)return;
        if(result.state==="copying")return setTimeout(poll,300);
        dialog.removeEventListener("close",onClose);
        modal("storageTitle",`<p id="copy-done" role="status" data-state="${result.state}">${t(result.state)}</p>
          <div class="actions">${button("cancel","close")}${button("refresh-copy","copyCheck","primary")}</div>`);
        $("refresh-copy").onclick=()=>task(storage);
      }catch(e){message(e.message,true)}
    };
    setTimeout(poll,200);
  }

  async function archive(offset=0){
    const info=await api("catalog",{offset});
    const list=info.catalog.filter(row=>row.sealed).map(row=>
      option(row.run_id,row.run_id+" · "+num(row.events)+" "+t("events"))).join("");
    const next=offset+info.catalog.length;
    modal("archive",`<div class="statline"><span class="tag">${t("readOnly")}</span>
        <span class="muted">${num(info.runs)} ${t("runs")} · ${num(info.events)} ${t("events")}</span>
      </div>
      ${button("storage-open","storageTitle")}
      ${kv("activeRun",S.summary.archive_run)}${kv("indexState",t(info.index))}
      <div class="archive-picker">
        ${offset?button("archive-prev","previous","icon","prev"):""}
        <select id="run-list" aria-label="${t("runs")}">${list}</select>
        ${next<info.runs?button("archive-next","nextPage","icon","next"):""}
        ${button("select-run","load")}
      </div>
      <p>${t("queryHelp")}</p>
      <div class="archive-picker">
        <label>${t("start")}<input type="number" id="query-start" min="0" step=".001" value="${fmt(S.frames[S.index].t_ns/1e9)}"></label>
        <label>${t("streams")}<select id="query-stream">${option("",t("allStreams"))}${Object.keys(S.summary.streams).map(k=>option(k,t(k))).join("")}</select></label>
        ${button("run-query","seekEvents","primary")}
      </div>
      <div id="archive-results"></div>`);
    $("storage-open").onclick=()=>task(storage);
    const selector=$("run-list");
    if(info.catalog.some(row=>row.run_id===S.summary.archive_run))selector.value=S.summary.archive_run;
    const disable=()=>$("select-run").disabled=!selector.value||selector.value===S.summary.archive_run||S.summary.journal.persistent;
    selector.onchange=disable;
    disable();
    if(offset)$("archive-prev").onclick=()=>task(()=>archive(Math.max(0,offset-32)));
    if(next<info.runs)$("archive-next").onclick=()=>task(()=>archive(next));
    $("select-run").onclick=()=>{
      const id=selector.value;
      if(S.dirty){
        modal("load",`<div class="notice">${t("unsaved")}</div>
          <div class="actions">${button("cancel","cancel")}${button("keep","saveHistory","","download")}${button("switch-confirm","replace","danger")}</div>`);
        $("keep").onclick=confirmHistory;
        $("switch-confirm").onclick=()=>task(()=>selectRun(id));
      }else task(()=>selectRun(id));
    };
    $("run-query").onclick=()=>task(async()=>{
      const seconds=$("query-start").valueAsNumber;
      if(!Number.isFinite(seconds)||seconds<0||seconds>602)throw Error(t("invalidTime"));
      const start_ns=Math.round(seconds*1e9);
      const {rows,truncated}=await api("archive_query",{seq:S.seq,start_ns,
        end_ns:start_ns+1e9,stream:$("query-stream").value||null});
      $("archive-results").innerHTML=rows.length?`<div class="scroll audit-table"><table><thead><tr>
        <th>${t("streams")}</th><th>${t("captureTime")}</th><th>${t("arrival")}</th>
        </tr></thead><tbody>${rows.map((p,i)=>`<tr data-packet="${i}">
          <td><button>${t(p.stream)} #${p.n}</button></td>
          <td class="mono">${time(p.t_ns)}</td><td class="mono">${time(p.received_ns)}</td></tr>`).join("")}
        </tbody></table></div>${truncated?`<p>${t("tooMany")}</p>`:""}`:`<p>${t("noMatches")}</p>`;
      $("archive-results").querySelectorAll("[data-packet]").forEach(el=>{
        const row=rows[+el.dataset.packet],tick=Math.ceil(row.received_ns/5e7);
        if(tick>=S.frames.length)el.querySelector("button").disabled=true;
        else el.onclick=()=>task(async()=>{dialog.close();await jump(S.seq,tick)});
      });
    });
  }
  async function quality(){
    const blob=await api("export",{item:"quality",seq:S.seq,revision:S.summary.revision});
    const data=JSON.parse(await blob.text());
    const g=data.groups;
    modal("qualityTitle",`<div class="statline"><span class="tag">${t("synthetic")}</span>
      <strong>${esc(data.sequence)} · ${data.hz} Hz · ${num(data.ticks)} ${t("frames")}</strong></div>
      <p>${t("visibleHelp")}</p>
      <div class="scroll"><table id="timing-review"><thead><tr>
      ${["streams","missingTicks","lateGrid","reordered","delay95"].map(k=>"<th>"+t(k)+"</th>").join("")}
      </tr></thead><tbody>${Object.entries(data.streams).map(([k,v])=>`<tr>
      <td>${t(k)}</td><td>${num(v.missing_ticks)}</td><td>${num(v.past_first_tick)}</td>
      <td>${num(v.out_of_order)}</td><td>${v.delay_p95_ns===null?"—":fmt(v.delay_p95_ns/1e6)}</td></tr>`).join("")}
      </tbody></table></div>
      ${kv("group",g.partition==="unassigned"?t("unassigned"):t(g.basis==="subject"?"subjectSplit":"sequenceSplit")+" · "+t(g.partition)+" · "+t("sequences")+" "+num(g.peers))}
      ${kv("labels",num(data.labels.length))}
      <p>${t("auditPrivacy")}</p>
      ${button("save-quality","saveQuality","primary")}
      <p>${t("probeHelp")}</p>
      <div class="actions">${button("save-angle","saveAngle")}${data.probe?button("save-probe","saveProbe"):""}</div>`);
    for(const item of ["angle","probe","quality"]){
      const b=$("save-"+item);
      if(b)b.onclick=()=>download(item);
    }
  }
  return {apply,history,confirmHistory,groups,archive,quality};
}
