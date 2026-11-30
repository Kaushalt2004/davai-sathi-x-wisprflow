import {speak, stopVoice, stripEcho, locale} from "./voice.js";

const $=s=>document.querySelector(s);
const app=$("#app"), notice=$("#notice"), sink=$("#sink"), offlineBar=$("#offline");
const langs={mr:"मराठी",hi:"हिन्दी",hinglish:"Hinglish",en:"English"};
const touch=matchMedia("(pointer: coarse)").matches;
const T={
  en:{checkin:"Daily check-in",add:"Add medicine",tap:"Tap to talk",speaking:"Speaking… tap to interrupt",
    listen:touch?"Tap the Flow bubble and speak":"Hold your Wispr Flow shortcut and speak",thinking:"Thinking…",next:"Next medicine",details:"Details",
    yes:"Yes",no:"No",view:"See all details",another:"Add another",emergency:"Emergency · 112",
    introOne:"Tap the mic and talk: ask anything about medicines, say if you took one, or tell me a new medicine.",introAdd:"Tell me your medicine — its name, strength, when you take it and how many are left.",
    introCheck:"I'll ask about today's medicines. Tap the mic to begin.",
    try:"Try saying",today:"Today",stock:"Pills left",care:"Caregiver",alerts:"Alerts",low:"Running low",none:"Nothing scheduled today.",
    how:touch?"Tap the mic, then the Wispr Flow bubble, and speak.":"Hold your Wispr Flow shortcut anywhere on this page and speak.",
    examplesAdd:["Dolo 650 at night, 10 tablets left","Metformin 500 morning and night, 60 tablets","Thyronorm 50 mcg every morning, 30 left"],
    examplesCheck:["Yes, I took it","Not yet, I'll take it after lunch","I took it but I feel dizzy"]},
  hinglish:{checkin:"Daily check-in",add:"Dawai jodein",tap:"Baat karne ke liye dabaiye",speaking:"Bol rahi hoon… rokne ke liye dabaiye",
    listen:touch?"Flow bubble dabakar boliye":"Wispr Flow shortcut se boliye",thinking:"Soch rahi hoon…",next:"Agli dawai",details:"Details",
    yes:"Haan",no:"Nahi",view:"Saari details dekhein",another:"Ek aur jodein",emergency:"Emergency · 112",
    introOne:"Mic dabaiye aur boliye: dawai ke baare mein kuch bhi poochiye, bataiye dawai li ya nahi, ya nayi dawai bataiye.",introAdd:"Mic dabaiye aur dawai ka naam, kitne mg, kab lete hain aur kitni bachi hain, boliye.",
    introCheck:"Mic dabaiye, main aaj ki dawai ke baare mein poochungi.",try:"Aise boliye",today:"Aaj",stock:"Bachi goliyan",care:"Caregiver",alerts:"Alerts",low:"Kam bachi hain",none:"Aaj kuch nahi.",how:touch?"Mic dabaiye, phir Wispr Flow bubble, aur boliye.":"Wispr Flow shortcut dabakar boliye.",examplesAdd:["Dolo 650 raat ko, 10 goliyan bachi hain","Metformin 500 subah aur raat, 60 goliyan"],examplesCheck:["Haan, le li","Abhi nahi, khane ke baad lungi"]},
  hi:{checkin:"रोज़ की जाँच",add:"दवा जोड़ें",tap:"बात करने के लिए दबाएँ",speaking:"बोल रही हूँ… रोकने के लिए दबाएँ",
    listen:touch?"Flow बबल दबाकर बोलें":"Wispr Flow शॉर्टकट से बोलें",thinking:"सोच रही हूँ…",next:"अगली दवा",details:"विवरण",
    yes:"हाँ",no:"नहीं",view:"सारा विवरण देखें",another:"एक और जोड़ें",emergency:"आपातकाल · 112",
    introOne:"माइक दबाएँ और बोलिए: दवाई के बारे में कुछ भी पूछिए, बताइए दवाई ली या नहीं, या नई दवाई बताइए।",introAdd:"माइक दबाएँ और दवा का नाम, कितने mg, कब लेते हैं और कितनी बची हैं, बताइए।",
    introCheck:"माइक दबाएँ, मैं आज की दवाओं के बारे में पूछूँगी।",try:"ऐसे बोलें",today:"आज",stock:"बची गोलियाँ",care:"देखभालकर्ता",alerts:"अलर्ट",low:"कम बची हैं",none:"आज कुछ नहीं।",how:touch?"माइक दबाएँ, फिर Wispr Flow बबल, और बोलें।":"Wispr Flow शॉर्टकट दबाकर बोलें।",examplesAdd:["डोलो 650 रात को, 10 गोलियाँ बची हैं","मेटफॉर्मिन 500 सुबह और रात"],examplesCheck:["हाँ, ले ली","अभी नहीं, खाने के बाद लूँगी"]},
  mr:{checkin:"रोजची चौकशी",add:"औषध जोडा",tap:"बोलण्यासाठी दाबा",speaking:"बोलत आहे… थांबवण्यासाठी दाबा",
    listen:touch?"Flow बबल दाबून बोला":"Wispr Flow शॉर्टकटने बोला",thinking:"विचार करत आहे…",next:"पुढचं औषध",details:"तपशील",
    yes:"हो",no:"नाही",view:"सर्व तपशील पहा",another:"आणखी जोडा",emergency:"आपत्कालीन · 112",
    introOne:"माइक दाबा आणि बोला: औषधाबद्दल काहीही विचारा, औषध घेतलं का ते सांगा, किंवा नवीन औषध सांगा.",introAdd:"माइक दाबा आणि औषधाचं नाव, किती mg, कधी घेता आणि किती शिल्लक आहेत ते सांगा.",
    introCheck:"माइक दाबा, मी आजच्या औषधांबद्दल विचारेन.",try:"असं बोला",today:"आज",stock:"शिल्लक गोळ्या",care:"काळजीवाहक",alerts:"सूचना",low:"कमी शिल्लक",none:"आज काही नाही.",how:touch?"माइक दाबा, मग Wispr Flow बबल, आणि बोला.":"Wispr Flow शॉर्टकट दाबून बोला.",examplesAdd:["डोलो 650 रात्री, 10 गोळ्या शिल्लक","मेटफॉर्मिन 500 सकाळी आणि रात्री"],examplesCheck:["हो, घेतली","अजून नाही, जेवणानंतर घेईन"]},
};
const statusNames={TAKEN:"Taken",NOT_TAKEN:"Not taken",WILL_TAKE_LATER:"Later",UNSURE:"Unclear",NO_RESPONSE:"No response",PENDING:"Not yet",urgent:"Urgent",warning:"Warning",info:"Info"};
const e=v=>String(v??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const fmt=(v,o)=>new Intl.DateTimeFormat("en-IN",{timeZone:"Asia/Kolkata",...o}).format(new Date(v));
const day=v=>fmt(v+"T00:00:00+05:30",{dateStyle:"medium"});
const time=v=>v?fmt(v,{hour:"numeric",minute:"2-digit"}):"—";
const schedule=v=>time("2000-01-01T"+v+":00+05:30");
const greeting=()=>{const h=Number(fmt(new Date(),{hour:"numeric",hourCycle:"h23"}));return h<12?"Good morning":h<17?"Good afternoon":"Good evening";};
const nowIST=()=>new Intl.DateTimeFormat("en-GB",{timeZone:"Asia/Kolkata",hour:"2-digit",minute:"2-digit",hour12:false}).format(new Date());
/* Today's dose: "Upcoming" before its time, "Not confirmed" once the time has passed without an answer. */
const doseStatus=d=>d.status!=="PENDING"?status(d.status):d.time>nowIST()?`<span class="badge grey">Upcoming</span>`:`<span class="badge amber">Not confirmed</span>`;
const status=v=>`<span class="badge ${v==="urgent"||v==="NOT_TAKEN"?"red":v==="TAKEN"||v==="info"?"":"amber"}">${e(statusNames[v]||v)}</span>`;
const btn=(text,action,value="",css="",attrs="")=>`<button type="button" class="btn ${css}" data-do="${action}" data-value="${e(value)}" ${attrs}>${text}</button>`;
const field=(label,name,value="",attrs="")=>`<label class="field"><span>${label}</span><input name="${name}" value="${e(value)}" ${attrs}></label>`;
const card=(title,body,css="")=>`<section class="card ${css}">${title?`<h2>${title}</h2>`:""}${body}</section>`;

let data=null, health=null, credentials=null, authMode="login", page="home", tab="Today", editing=null, invitation=null;
let mode="intake", phase="idle", turns=[], heard="", intake=null, check=null, pending=null, online=true;
let lastAnswered=false, busy=false, voiceRun=0, sendTimer=0, lastSpoken="", loadRun=0;

/* ---------- server ---------- */
async function request(path,method="GET",body) {
  const controller=new AbortController(), timer=setTimeout(()=>controller.abort(),20000);
  let response;
  try {
    response=await fetch("/api"+path,{method,signal:controller.signal,headers:{"Content-Type":"application/json"},
      body:body===undefined?undefined:JSON.stringify(body)});
  } catch(error) {
    if(error.name==="AbortError") throw new Error("The server is taking too long. Please try again.");
    setOnline(false);
    throw Object.assign(new Error("Can't reach the Dawai server. Check your Wi-Fi."),{offline:true});
  } finally { clearTimeout(timer); }
  setOnline(true);
  let result={}; try { result=await response.json(); } catch {}
  if(!response.ok) {
    throw Object.assign(new Error(typeof result.detail==="string"?result.detail:result.detail?.[0]?.msg?.replace("Value error, ","")||"Request failed."),{status:response.status});
  }
  return result;
}
let probe;
function setOnline(value) {
  if(online===value) return;
  online=value;
  offlineBar.hidden=value;
  offlineBar.textContent="Offline · reconnecting to the server…";
  clearInterval(probe);
  if(!value) probe=setInterval(async()=>{ try { await fetch("/api/health"); setOnline(true); load(); } catch {} },4000);
}
function message(text="") {
  notice.hidden=!text; notice.textContent=text;
  clearTimeout(message.t); if(text) message.t=setTimeout(()=>{notice.hidden=true;},6000);
}

async function load() {
  const run=++loadRun;
  try {
    const next=await request("/dashboard");
    if(run!==loadRun) return;
    data={alerts:[],history:[],conversations:[],medicines:[],today:[],...next};
    if(data.account.role!=="parent") mode="intake";
    if(data.account.role==="parent"&&!busy) {
      if(next.checkin&&(next.checkin.id!==check?.id||next.checkin.revision!==check?.revision)) check=next.checkin;
      else if(!next.checkin&&check?.stage!=="done") check=null;
    }
    render();
  } catch(error) {
    if(run!==loadRun) return;
    if(error.status===401) { data=null; check=null; stop(); render(); }
    else if(!error.offline) message(error.message);
  }
}

/* ---------- views ---------- */
function render() {
  app.setAttribute("aria-busy","false");
  document.body.dataset.page=!data?"login":page;
  app.innerHTML=!data?login():page==="details"?details():home();
  const convo=app.querySelector(".convo"); if(convo) convo.scrollTop=convo.scrollHeight;
  if(!touch&&data&&page==="home"&&!document.activeElement?.matches?.("input,select,textarea:not(#sink)")) focusSink();
}
window.addEventListener("focus",()=>{ if(!touch&&data&&page==="home") focusSink(); });
document.addEventListener("pointerup",()=>{ if(!touch&&data&&page==="home"&&!document.activeElement?.matches?.("input,select,a,textarea:not(#sink)")) setTimeout(focusSink,0); });
function login() {
  const create=authMode==="create", join=authMode==="join";
  return `<div class="auth">
    <div class="auth-head"><span class="mark" aria-hidden="true">✚</span><h1>Dawai Saathi</h1><p class="muted">A gentle voice companion for daily medicines.</p></div>
    ${card(create?"Create a family":join?"Join a family":"Welcome back",`<form data-form="auth" class="stack">
      ${field("Email","email","","type=email required autocomplete=email placeholder='you@example.com'")}
      ${field("Password","password","",create||join?"type=password required minlength=12 autocomplete=new-password":"type=password required autocomplete=current-password")}
      ${create?field("Parent's name","name","","required")+field("Your name (caregiver)","caregiver_name","","required"):""}
      ${join?field("Invitation code","invite","","required"):""}
      <button class="btn primary">${create?"Create account":join?"Join family":"Sign in"}</button></form>
      <div class="links">${["login","create","join"].filter(m=>m!==authMode).map(m=>btn({login:"Sign in instead",create:"Create a family",join:"I have an invitation"}[m],"auth-mode",m,"quiet")).join("")}</div>`,"auth-card")}
    ${health?.demo?`<div class="demo"><p class="muted">Just looking? Try a sample household</p><div class="row center">${btn("Parent demo","demo","parent")}${btn("Caregiver demo","demo","caregiver")}</div></div>`:""}
  </div>`;
}
function draftChips(d) {
  if(!d) return "";
  const items=[["Medicine",d.name],["Strength",d.dose],["Times",(d.slots||[]).map(x=>schedule(x.time)).join(", ")],
    ["Per dose",d.pills?d.pills+" tablet"+(d.pills>1?"s":""):""],["In stock",d.remaining!=null?String(d.remaining):""]];
  return `<div class="draft">${items.map(([k,v])=>`<div class="draft-item ${v?"":"empty"}"><small>${k}</small><strong>${e(v||"—")}</strong></div>`).join("")}</div>`;
}
function sidePanel(t,parent) {
  const statusDot=s=>`<span class="dot ${s==="TAKEN"?"ok":s==="NOT_TAKEN"?"bad":"wait"}"></span>`;
  const schedule_=data.today.length?`<ol class="timeline">${data.today.map(d=>`<li class="${d.status==="TAKEN"?"done":""}">
      <span class="when">${schedule(d.time)}</span>${statusDot(d.status)}<span class="what"><strong>${e(d.name)}</strong><small>${e(d.dose)}</small></span>${doseStatus(d)}</li>`).join("")}</ol>`:
    `<p class="muted">${t.none}</p>`;
  const grouped=Object.values(data.medicines.reduce((all,m)=>{const k=(m.name+"|"+m.dose).toLowerCase();
    all[k]=all[k]?{...all[k],remaining:all[k].remaining+m.remaining,threshold:all[k].threshold+m.threshold}:{...m};return all;},{}));
  const stock=grouped.length?`<div class="stock">${grouped.map(m=>{
      const pct=Math.max(4,Math.min(100,Math.round(m.remaining/Math.max(m.threshold*4,1)*100)));
      return `<div class="stock-row ${m.remaining<=m.threshold?"low":""}"><div class="spread"><span>${e(m.name)} <small class="muted">${e(m.dose)}</small></span><strong>${m.remaining}</strong></div>
        <div class="meter"><i class="w${Math.round(pct/10)*10}"></i></div></div>`;}).join("")}</div>`:`<p class="muted">—</p>`;
  const unread=data.alerts.filter(a=>!a.acknowledged).slice(0,3);
  const third=parent?card(t.care,`<p><strong>${e(data.parent.caregiver_name||"—")}</strong></p><div class="row">${data.parent.caregiver_phone?`<a class="btn small" href="tel:${e(data.parent.caregiver_phone)}">Call</a>`:""}<a class="btn small danger" href="tel:112">112</a></div>`,"mini"):
    card(t.alerts,unread.length?unread.map(a=>`<div class="item">${status(a.severity)}<p>${e(a.message)}</p></div>`).join(""):`<p class="muted">You're all caught up.</p>`,"mini");
  return `<aside class="side">${card(t.today,schedule_,"mini")}${card(t.stock,stock,"mini")}${third}</aside>`;
}
function waLink() {
  if(health?.whatsapp==="cloud-api") return "";  // the server already sent it on WhatsApp
  // Opens WhatsApp with the message ready for the caregiver (no WhatsApp Business account needed).
  const said=[...turns].reverse().find(x=>x.who==="you")?.text;
  if(!(lastAnswered||intake?.symptoms?.length||intake?.answered||intake?.urgent||check?.symptoms?.length)||!said) return "";
  let phone=String(data.parent.caregiver_phone||"").replace(/\D/g,"");
  if(phone.length===10) phone="91"+phone;
  const text=`Dawai Saathi: ${data.parent.name} said "${said}"${intake?.urgent||check?.urgent?" — this may be urgent, please call now.":""}`;
  return `<a class="btn wa" target="_blank" rel="noopener" href="https://wa.me/${phone}?text=${encodeURIComponent(text)}">Send to ${e(data.parent.caregiver_name||"caregiver")} on WhatsApp</a>`;
}
function home() {
  const lang=data.parent.language, t=T[lang]||T.en, parent=data.account.role==="parent";
  const next=data.next||data.today.find(d=>d.status!=="TAKEN");
  const taken=data.today.filter(d=>d.status==="TAKEN").length, unread=data.alerts.filter(a=>!a.acknowledged).length;
  const confirm=mode==="intake"?intake?.asked==="confirm":check&&check.stage==="answer"&&check.dose;
  const saved=mode==="intake"&&intake?.stage==="saved", finished=mode==="checkin"&&check?.stage==="done";
  const name=parent?data.parent.name:(data.parent.caregiver_name||"there");
  const label=!online?"Offline — reconnecting…":phase==="speaking"?t.speaking:phase==="listening"?t.listen:phase==="thinking"?t.thinking:t.tap;
  const examples=null;
  return `<div class="home ${turns.length||heard.trim()?"talking":""}"><div class="home-main">
    <header class="home-top"><div><p class="kicker">${day(data.date)}</p><h1 lang="${locale(lang)}">${greeting()}, ${e(name)}</h1></div>
      ${btn(t.details+(unread?" · "+unread:"")+" →","page","details","pill")}</header>
    <button type="button" class="summary" data-do="page" data-value="details">
      ${parent&&next?`<small>${t.next}</small><strong>${e(next.name)} ${e(next.dose)} · ${schedule(next.time)}</strong>`:
        `<small>${parent?"Today":e(data.parent.name)+" today"}</small><strong>${taken} of ${data.today.length} doses taken${unread?" · "+unread+" alert"+(unread>1?"s":""):""}</strong>`}</button>
    <div class="convo" aria-live="polite">
      ${!turns.length&&!heard.trim()?`<div class="welcome"><p class="intro">${t.introOne||t.introAdd}</p>
        ${examples?`<p class="label">${t.try}</p><div class="examples">${examples.map(x=>`<span class="example">“${e(x)}”</span>`).join("")}</div>`:""}
        <p class="how"><span class="wispr">Wispr Flow</span>${t.how}</p></div>`:""}
      ${turns.map(x=>`<div class="bubble ${x.who}">${e(x.text)}</div>`).join("")}
      ${heard.trim()?`<div class="bubble you live">${e(heard)}</div>`:""}
      ${mode==="intake"?draftChips(intake?.draft):""}
      ${check?.urgent||intake?.urgent?`<a class="btn danger" href="tel:112">${t.emergency}</a>`:""}
      ${confirm&&phase!=="thinking"?`<div class="row center">${btn(t.yes,"quick","yes","primary","data-keep")}${btn(t.no,"quick","no","","data-keep")}</div>`:""}
      ${saved||finished?`<div class="row center">${btn(t.view,"page","details","primary")}${btn(saved?t.another:t.checkin,"start-over","","","data-keep")}</div>`:""}
      ${waLink()}
      ${pending?btn("Retry sending","retry"):""}
    </div>
    <div class="dock">
      <div class="orb-wrap ${phase}"><span class="ring"></span><span class="ring two"></span>
        <button type="button" class="orb" data-do="mic" data-keep aria-label="${e(label)}">${phase==="thinking"?'<span class="spinner"></span>':
          phase==="speaking"?'<span class="bars"><i></i><i></i><i></i><i></i><i></i></span>':'<span class="mic"><i></i></span>'}</button></div>
      <p class="phase">${e(label)}</p>
    </div>
  </div>${sidePanel(t,parent)}</div>`;
}
function doseList(items,request=false) {
  if(!items.length) return `<p class="muted">No medicines scheduled today.</p>`;
  return items.map(d=>`<div class="item"><div class="spread"><div><strong>${e(d.name)}</strong><p class="muted">${e(d.dose)} · ${schedule(d.time)}</p></div>${doseStatus(d)}</div>
    ${request&&d.status!=="TAKEN"?btn("📞 Ask if taken","request",d.id,"small"):""}</div>`).join("");
}
function conversations(items) {
  if(!items.length) return `<p class="muted">No check-ins recorded yet.</p>`;
  return items.map(r=>`<div class="item"><div class="spread"><strong>${({prompt:"Companion",answer:"Answer",followup:"Follow-up",silence:"Silence"})[r.kind]||e(r.kind)}</strong>${r.status?status(r.status):""}</div>
    <p class="muted">${fmt(r.created_at,{dateStyle:"medium"})} · ${time(r.created_at)}</p><p>${e(r.transcript||r.reply)}</p>
    ${r.transcript&&r.reply?`<p class="muted">${e(r.reply)}</p>`:""}${r.symptoms?.length?`<p class="muted">Reported · ${e(r.symptoms.join(", "))}</p>`:""}</div>`).join("");
}
function details() {
  const parent=data.account.role==="parent", unread=data.alerts.filter(a=>!a.acknowledged);
  const tabs=parent?["Today","Medicines","History","Settings"]:["Today","Medicines","History","Alerts","Settings"];
  if(!tabs.includes(tab)) tab="Today";
  const count=s=>data.today.filter(d=>d.status===s).length;
  const views={
    Today:()=>`<div class="stats">${[[count("TAKEN")+"/"+data.today.length,"taken"],[count("NOT_TAKEN"),"missed"],[count("UNSURE")+count("NO_RESPONSE"),"unclear"]]
        .map(([v,k])=>`<div class="stat"><strong>${v}</strong><small>${k}</small></div>`).join("")}</div>
      ${!parent&&unread[0]?card("Needs attention",`<p>${e(unread[0].message)}</p>`,unread[0].severity==="urgent"?"alert-urgent":"alert-soft"):""}
      <div class="grid">${card("Today",doseList(data.today,!parent))}${card("Recent conversations",conversations(data.conversations.slice(0,8)))}</div>`,
    Medicines:()=>{
      const m=editing&&editing!=="new"?editing:null;
      const list=data.medicines.map(x=>{const low=x.remaining<=x.threshold; return `<div class="item"><div class="spread"><div><strong>${e(x.name)} <span class="muted">${e(x.dose)}</span></strong>
        <p class="muted">${x.pills} tablet${x.pills==1?"":"s"} at ${schedule(x.time)}</p>${low?`<span class="badge red">Buy more soon</span>`:""}</div>
        <div class="pill-count ${low?"low":""}"><strong>${x.remaining}</strong><small>tablets left</small></div></div>
        ${parent?"":`<div class="row">${btn("Change","edit",x.id,"small")}${btn("Stop medicine","archive",x.id,"small quiet")}</div>`}</div>`;}).join("")
        ||`<p class="muted">No medicines yet. ${parent?"Go Home, tap the mic and say your medicine name.":"Click “Add a medicine”, or add one by voice from Home."}</p>`;
      const t=m?.time||"08:00";
      const form=parent||!editing?"":card(m?"Change "+e(m.name):"Add a medicine",`<form data-form="medicine" class="stack">
        ${field("Medicine name (e.g. Dolo)","name",m?.name,"required maxlength=100")}${field("Strength (e.g. 650 mg)","dose",m?.dose,"required maxlength=100")}
        <div class="field"><span>When to take it</span><div class="row">${[["Morning","08:00"],["Afternoon","14:00"],["Night","21:00"]].map(([n,v])=>
          `<button type="button" class="btn small ${t===v?"selected":""}" data-do="slot" data-value="${v}" data-keep>${n} · ${schedule(v)}</button>`).join("")}</div></div>
        ${field("Exact time","time",t,"type=time required")}
        <div class="grid three">${field("Tablets each time","pills",m?.pills??1,"type=number min=1 max=100 required")}${field("Tablets left now","remaining",m?.remaining??"","type=number min=0 required")}${field("Warn me when only this many left","threshold",m?.threshold??5,"type=number min=0 required")}</div>
        <label class="check"><input type="checkbox" name="confirmed" required> I matched this with the doctor's prescription.</label>
        <div class="row"><button class="btn primary">Save medicine</button>${btn("Cancel","edit","","quiet")}</div></form>`);
      return `${parent||editing?"":`<div class="row">${btn("＋ Add a medicine","add","","primary")}</div>`}<div class="grid">${form}${card(parent?"My medicines":"Current medicines",list)}</div>`;
    },
    History:()=>`<div class="grid">${card("Last 7 days",data.history.map(d=>`<div class="item"><div class="spread"><div><strong>${e(d.name)} <span class="muted">${e(d.dose)}</span></strong>
        <p class="muted">${day(d.day)} · ${schedule(d.time)}${d.confirmed_at?" · replied "+time(d.confirmed_at):""}</p></div>${status(d.status)}</div>
        ${d.symptoms?.length?`<p class="muted">${e(d.symptoms.join(", "))}</p>`:""}</div>`).join("")||`<p class="muted">No doses in this period.</p>`)}
      ${card("Conversations",conversations(data.conversations))}</div>`,
    Alerts:()=>card("Alerts",data.alerts.map(a=>`<div class="item"><div class="spread">${status(a.severity)}<small class="muted">${fmt(a.created_at,{dateStyle:"medium"})} · ${time(a.created_at)}</small></div>
        <p>${e(a.message)}</p>${a.acknowledged?"":btn("Mark as seen","ack",a.id,"small")}</div>`).join("")||`<p class="muted">No alerts.</p>`),
    Settings:()=>{
      const p=data.parent;
      return `<div class="grid">
        ${parent?card("Language",`<div class="row">${Object.entries(langs).map(([k,n])=>btn(n,"language",k,k===p.language?"selected":"")).join("")}</div>`):""}
        ${parent?card("Caregiver",`<p>${e(p.caregiver_name)}</p><div class="row">${p.caregiver_phone?`<a class="btn" href="tel:${e(p.caregiver_phone)}">Call ${e(p.caregiver_phone)}</a>`:""}<a class="btn danger" href="tel:112">Emergency · 112</a></div>`):""}
        ${parent?"":card("Family details",`<form data-form="profile" class="stack">${field("Parent's name","name",p.name,"required")}${field("Age","age",p.age,"type=number min=1 max=125")}
          ${field("Parent's phone","phone",p.phone,"type=tel")}<label class="field"><span>Language</span><select name="language">${Object.entries(langs).map(([k,n])=>`<option value="${k}" ${k===p.language?"selected":""}>${n}</option>`).join("")}</select></label>
          ${field("Caregiver's name","caregiver_name",p.caregiver_name,"required")}${field("Caregiver's phone","caregiver_phone",p.caregiver_phone,"type=tel")}<button class="btn primary">Save details</button></form>`)}
        ${card("Account",`<p class="muted">${e(data.account.email)}</p>
          <form data-form="password" class="stack">${field("Current password","old","","type=password required autocomplete=current-password")}${field("New password","new","","type=password required minlength=12 autocomplete=new-password")}<button class="btn">Change password</button></form>
          ${parent?"":`<div class="stack"><p class="label">Invite someone</p><form data-form="invite" class="row"><select name="role"><option value="parent">Parent</option><option value="caregiver">Caregiver</option></select><button class="btn">Create code</button></form>
            ${invitation?`<p>Code (24 h, one use): <strong class="select">${e(invitation)}</strong></p>`:""}</div>`}
          ${credentials?`<div class="stack"><p class="label">Demo logins</p><p class="select">Parent · ${e(credentials.parent)}<br>Caregiver · ${e(credentials.caregiver)}<br>Password · ${e(credentials.password)}</p>${btn("Switch to "+(parent?"caregiver":"parent")+" demo","switch")}</div>`:""}
          ${btn("Sign out","logout","","quiet")}`)}</div>`;
    },
  };
  return `<div class="details">
    <header class="details-top">${btn("← Home","page","home","back")}<h1>${parent?"My medicines":e(data.parent.name)+"'s care"}</h1></header>
    <nav class="tabs">${tabs.map(n=>btn(n==="Alerts"&&unread.length?n+" · "+unread.length:n,"tab",n,tab===n?"selected":"")).join("")}</nav>
    ${views[tab]()}</div>`;
}

/* ---------- voice loop ---------- */
function stop() { voiceRun++; clearTimeout(sendTimer); stopVoice(); if(phase!=="thinking") phase="idle"; }
function focusSink() { if(document.activeElement!==sink) sink.focus({preventScroll:true}); }
function addTurn(who,text) { if(text) { turns=[...turns.slice(-30),{who,text}]; } }
async function reply(text,language,endpoint,listenAfter=true) {
  const run=++voiceRun;
  lastSpoken=text; addTurn("agent",text); phase="speaking"; render();
  await speak(text,language,health?.speech==="sarvam"?endpoint:undefined);
  if(run!==voiceRun) return;
  phase=listenAfter?"listening":"idle";
  if(listenAfter) focusSink(); else sink.blur();
  render();
}
async function startCheckin() {
  if(!check||check.stage==="done") {
    busy=true; phase="thinking"; render();
    try { check=await request("/checkins","POST",{}); }
    catch(error) { message(error.message); phase="idle"; render(); return; }
    finally { busy=false; }
  }
  await reply(check.prompt,check.language,"/api/checkins/"+check.id+"/speech/"+check.revision);
}
async function startIntake() {
  intake={requestId:"vm"+Date.now().toString(36)+Math.random().toString(36).slice(2,10),stage:"ask"};
  await intakeTurn("");
}
async function intakeTurn(text) {
  if(!intake) return;
  busy=true; phase="thinking"; render();
  try {
    const step=await request("/medicines/voice","POST",{request_id:intake.requestId,text,draft:intake.draft||undefined,asked:intake.asked||undefined});
    intake={...intake,...step}; busy=false;
    if(step.stage==="saved"||step.taken) load();
    await reply(step.prompt,step.language,step.speech?"/api/speech/"+step.speech:undefined,step.stage!=="saved");
  } catch(error) { message(error.message); phase="listening"; render(); }
  finally { busy=false; }
}
async function checkinTurn(input) {
  if(!check||check.stage==="done") {
    busy=true;
    try { check=await request("/checkins","POST",{}); }
    catch(error) { message(error.message); phase="idle"; render(); return; }
    finally { busy=false; }
  }
  pending={...input,revision:check.revision,request_id:crypto.randomUUID?.()||Date.now().toString(36)+Math.random().toString(36).slice(2)};
  busy=true; phase="thinking"; render();
  try {
    check=await request("/checkins/"+check.id+"/turns","POST",pending);
    pending=null; busy=false; load();
    await reply(check.prompt,check.language,"/api/checkins/"+check.id+"/speech/"+check.revision,check.stage!=="done");
  } catch(error) {
    if(error.status&&error.status<500) pending=null;
    if(error.status===409) { check=null; load(); }
    message(error.message); phase="idle"; render();
  } finally { busy=false; }
}
async function submit(text) {
  clearTimeout(sendTimer);
  const clean=stripEcho(text,lastSpoken);
  heard=""; sink.value="";
  if(!clean) { phase="listening"; render(); return; }
  if(busy) return;
  addTurn("you",clean);
  if(mode==="intake") {
    if(!intake||intake.stage==="saved") intake={requestId:"vm"+Date.now().toString(36)+Math.random().toString(36).slice(2,10),stage:"ask",asked:"all"};
    await intakeTurn(clean);
  }
  else await checkinTurn({kind:"text",text:clean});
}
function resetConversation() { stop(); turns=[]; heard=""; sink.value=""; intake=null; pending=null; phase="idle"; }

// Wispr Flow inserts a whole phrase at once; typing adds a letter at a time. Send dictation fast.
sink.addEventListener("input",()=>{
  const added=sink.value.length-heard.length;
  heard=sink.value;
  clearTimeout(sendTimer);
  if(phase==="speaking"&&heard.trim()) stop();   // the user is talking: stop speaking over them
  if(page==="home"&&data) render();
  if(heard.trim()) sendTimer=setTimeout(()=>submit(heard),added>=3?900:2600);
});
sink.addEventListener("keydown",event=>{ if(event.key==="Enter"&&!event.shiftKey) { event.preventDefault(); if(heard.trim()) submit(heard); } });
// Keep the invisible field focused when tapping the mic or quick answers, so the keyboard / Flow bubble stays up.
document.addEventListener("pointerdown",event=>{ if(event.target.closest("[data-keep]")) event.preventDefault(); });

async function onMic() {
  focusSink();   // inside the tap, so phones open the keyboard and Wispr's Flow bubble
  if(!online) { message("Waiting for the server…"); return; }
  if(phase==="speaking") { stop(); phase="listening"; render(); return; }
  if(phase==="thinking") return;
  if(heard.trim()) { submit(heard); return; }
  const fresh=mode==="intake"?(!intake||intake.stage==="saved"):(!check||check.stage==="done"||!turns.length);
  if(fresh) { turns=[]; if(mode==="intake") await startIntake(); else await startCheckin(); return; }
  phase="listening"; render();
}

/* ---------- events ---------- */
async function signIn(path,body) {
  const result=await request(path,"POST",body);
  credentials=result.demo_accounts||credentials;
  resetConversation(); check=null; page="home"; tab="Today"; editing=null; invitation=null; mode="intake";
  await load();
}
document.addEventListener("click",async event=>{
  const control=event.target.closest("[data-do]");
  if(!control||control.disabled) return;
  const {do:action,value}=control.dataset;
  try {
    switch(action) {
      case "auth-mode": authMode=value; render(); break;
      case "demo": await signIn("/auth/demo",{role:value}); break;
      case "page": stop(); if(value==="details") sink.blur(); page=value; phase="idle"; render(); window.scrollTo(0,0); break;
      case "tab": tab=value; render(); break;
      case "mode": if(mode!==value) { resetConversation(); mode=value; render(); } break;
      case "mic": await onMic(); break;
      case "quick": stop(); addTurn("you",(T[data.parent.language]||T.en)[value]||value); focusSink();
        if(mode==="intake") await intakeTurn(value); else await checkinTurn({kind:value}); break;
      case "start-over": turns=[]; focusSink(); if(mode==="intake") await startIntake(); else { check=null; await startCheckin(); } break;
      case "retry": if(pending) await checkinTurn(pending); break;
      case "request": await request("/checkins","POST",value?{dose_id:value}:{}); message("Sent. Their app will ask them about this medicine."); await load(); break;
      case "ack": await request("/alerts/"+value+"/acknowledge","POST"); await load(); break;
      case "edit": editing=data.medicines.find(m=>m.id===value)||null; render(); break;
      case "add": editing="new"; render(); break;
      case "slot": { const f=control.closest("form"); f.elements.time.value=value; f.querySelectorAll("[data-do=slot]").forEach(b=>b.classList.toggle("selected",b===control)); break; }
      case "archive": if(confirm("Stop this medicine? No more reminders from tomorrow. Past history is kept.")) { await request("/medicines/"+value+"/archive","POST"); editing=null; await load(); message("Medicine stopped."); } break;
      case "language": await request("/language","PUT",{language:value}); await load(); message("Language updated."); break;
      case "switch": { const role=data.account.role==="parent"?"caregiver":"parent"; await request("/auth/logout","POST").catch(()=>{}); await signIn("/auth/login",{email:credentials[role],password:credentials.password}); break; }
      case "logout": resetConversation(); await request("/auth/logout","POST").catch(()=>{}); loadRun++; data=null; check=null; credentials=null; authMode="login"; render(); break;
    }
  } catch(error) { message(error.message); render(); }
});
document.addEventListener("submit",async event=>{
  const target=event.target;
  if(!target.dataset.form) return;
  event.preventDefault();
  const body=Object.fromEntries(new FormData(target));
  const button=target.querySelector("button:not([type=button])"); if(button) button.disabled=true;
  try {
    switch(target.dataset.form) {
      case "auth":
        if(authMode==="login") await signIn("/auth/login",body);
        else await signIn("/auth/register",authMode==="join"?body:{email:body.email,password:body.password,profile:{name:body.name,caregiver_name:body.caregiver_name}});
        break;
      case "medicine":
        for(const k of ["pills","remaining","threshold"]) body[k]=Number(body[k]);
        { const h=Number(body.time.slice(0,2)); body.period=h<12?"morning":h<17?"afternoon":"night"; }
        body.confirm_prescription=Boolean(body.confirmed); delete body.confirmed;
        if(editing==="new") editing=null;
        if(editing) { body.expected_remaining=editing.remaining; body.expected_revision=editing.revision; }
        await request(editing?"/medicines/"+editing.id:"/medicines",editing?"PUT":"POST",body);
        editing=null; await load(); message("Medicine saved."); break;
      case "profile": body.age=body.age?Number(body.age):null; await request("/profile","PUT",body); await load(); message("Details saved."); break;
      case "invite": invitation=(await request("/invites","POST",body)).code; render(); break;
      case "password": await request("/auth/password","POST",body); target.reset(); message("Password changed."); break;
    }
  } catch(error) { message(error.message); }
  finally { if(button) button.disabled=false; }
});

try { health=await request("/health"); } catch {}
await load();
if(!data) render();
setInterval(()=>{ if(data&&!busy&&phase!=="speaking"&&!heard&&!document.hidden&&!app.querySelector("input:focus,select:focus")) load(); },10000);
