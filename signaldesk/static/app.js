"use strict";
const $=id=>document.getElementById(id);
let token="", activeId=null;
let queueLeads=[];
function el(tag,text,cls){const node=document.createElement(tag);node.textContent=text;if(cls)node.className=cls;return node}
async function api(path,options={}){
  if(!token)throw new Error("Connect with an operator token first.");
  const r=await fetch("/v1"+path,{...options,headers:{"Authorization":"Bearer "+token,"Content-Type":"application/json",...(options.headers||{})}});
  if(!r.ok){const j=await r.json().catch(()=>({}));throw new Error(typeof j.detail==="string"?j.detail:"Request failed ("+r.status+")");}
  return r.json();
}
const sum=o=>Object.values(o).reduce((a,b)=>a+b,0);
async function refresh(){
  const s=await api("/summary");
  $("total").textContent=sum(s.leads);$("hot").textContent=s.leads.booking_offered||0;
  $("review").textContent=s.leads.review||0;$("queued").textContent=(s.events.queued||0)+(s.events.processing||0);
  $("connection").textContent="Connected · "+s.tenant+" · "+s.mode;
  queueLeads=await api("/leads");
  $("lead-status-filter").disabled=false;
  renderQueue();
}
function renderQueue(){
  const status=$("lead-status-filter").value;
  const data=status==="all"?queueLeads:queueLeads.filter(lead=>lead.status===status);
  $("rows").replaceChildren();
  $("queue-count").textContent=`Showing ${data.length} of ${queueLeads.length} leads`;
  if(!data.length){
    const tr=el("tr","");
    const td=el("td",queueLeads.length?"No leads match this status. Choose All statuses to reset.":"No leads yet. Queue an inquiry to get started.");
    td.colSpan=5;tr.append(td);$("rows").append(tr);
  }
  for(const l of data){
    const tr=el("tr","");tr.append(el("td",l.id.slice(0,8)));
    const intent=el("td","");intent.append(el("span",l.label,"pill "+l.label));tr.append(intent);
    tr.append(el("td",l.score+"/100"),el("td",l.status.replaceAll("_"," ")));
    const cell=el("td","");const b=el("button","Inspect","secondary");b.onclick=()=>show(l.id).catch(report);cell.append(b);tr.append(cell);$("rows").append(tr);
  }
}
$("lead-status-filter").addEventListener("change",renderQueue);
async function show(id){
  activeId=id;const d=await api("/leads/"+id);const area=$("detail");area.replaceChildren(el("h3","Lead "+id.slice(0,8)),el("p","Status: "+d.status.replaceAll("_"," ")+" · Consent: "+(d.consent?"yes":"no")));
  area.append(el("p","Service: "+d.facts.service+" · Budget: "+(d.facts.budget||"unknown")+" · Urgency: "+d.facts.urgency));
  area.append(el("p","Authority: "+d.facts.authority.replaceAll("_"," ")+" · Intent: "+d.facts.intent));
  const contacts=Object.entries(d.contact).filter(([,present])=>present).map(([kind])=>kind);
  area.append(el("p","Contact identifiers: "+(contacts.join(", ")||"none")+" (masked)"));
  const signalTargets={service:25,budget:20,urgency:20,authority:15,intent:20};
  const signals=el("div","","qualification-signals");
  signals.append(el("h4","Qualification · "+d.score+"/100"));
  for(const [name,max] of Object.entries(signalTargets)){
    const points=d.reasons[name]||0;
    const row=el("div","","signal-row");
    row.append(el("span",name),el("span",points+"/"+max,points===max?"signal-complete":"muted"));
    signals.append(row);
  }
  area.append(signals);
  if(d.status==="awaiting_reply"){
    const missing=Object.keys(signalTargets).filter(name=>(d.reasons[name]||0)<signalTargets[name]);
    area.append(el("p","Next clarification: "+missing.join(", "),"muted"));
  }
  area.append(el("p","Delivery: "+(d.outbox.map(o=>o.kind+" ("+o.status+")").join(", ")||"none")));
  if(d.booking)area.append(el("p","Simulated slot: "+d.booking.slot));
  async function act(path,body){try{await api(path,{method:"POST",body:JSON.stringify(body||{})});await refresh();await show(id);}catch(e){report(e);}}
  if(d.status==="booking_offered"){for(const slot of ["demo-morning","demo-afternoon"]){const b=el("button","Book "+slot.split("-")[1],"secondary");b.onclick=()=>act("/leads/"+id+"/book",{slot});area.append(b);}}
  if(["review","awaiting_reply"].includes(d.status)){const b=el("button","Park lead","secondary");b.onclick=()=>act("/leads/"+id+"/park");area.append(b);}
}
function report(e){$("submission").textContent=e.message;}
$("login").addEventListener("submit",async e=>{e.preventDefault();token=$("token").value;$("token").value="";try{await refresh();}catch(err){token="";$("connection").textContent=err.message;}});
$("sample").onclick=()=>{$("phone").value="";$("handle").value="";$("email").value="founder-"+Math.random().toString(36).slice(2,7)+"@example.test";$("message").value="I am the founder. Need a chatbot, budget $6000, within 7 days."; $("consent").checked=true;};
$("intake").addEventListener("submit",async e=>{e.preventDefault();$("submit").disabled=true;try{
  const event={event_id:crypto.randomUUID(),channel:$("channel").value,email:$("email").value||null,handle:$("handle").value||null,phone:$("phone").value||null,message:$("message").value,consent:$("consent").checked};
  await api("/events", {method: "POST", body: JSON.stringify(event)});
  const receipt = event.channel + "/" + event.event_id;
  const feedback = $("submission");
  feedback.textContent = "Accepted. Checking receipt " + receipt;
  for (let attempt = 0; attempt < 20; attempt++) {
    await new Promise(resolve => setTimeout(resolve, 500));
    let state;
    try {
      state = await api("/events/" + receipt);
    } catch (error) {
      feedback.textContent = "Accepted. Status check failed for " + receipt + ". " + error.message;
      return;
    }
    if (state.status === "done") {
      const qualification=state.result.qualification;
      const context=qualification?.mode==="continued"&&qualification.carried.length
        ? " · Retained: "+qualification.carried.join(", ")
        : qualification?.mode==="reset"?" · Qualification reset":"";
      feedback.textContent = "Processed: " + state.result.route + context + " · Receipt " + receipt;
      break;
    }
    if (state.status === "dead") {
      feedback.textContent = "Processing failed. Give the operator receipt " + receipt;
      break;
    }
    if (attempt === 19) {
      feedback.textContent = "Accepted and still " + state.status + ". Refresh the queue later. Receipt " + receipt;
    }
  }
  await refresh();
}catch(err){report(err);}finally{$("submit").disabled=false;}});
$("refresh").onclick=()=>refresh().catch(report);
$("audit-btn").onclick=async()=>{try{const a=await api("/audit");$("audit-result").textContent=(a.chain.valid?"Chain verified":"Chain invalid")+" · "+a.chain.entries+" entries";$("audit-entries").replaceChildren();for(const r of a.entries.slice(0,12)){const item=el("div","","audit-item");item.append(el("span",r.seq+" · "+r.action),el("span",r.digest.slice(0,14)+"…"));$("audit-entries").append(item);}}catch(e){$("audit-result").textContent=e.message;}};
