import React,{useCallback,useEffect,useRef,useState} from "react";
import {AccessibilityInfo,ActivityIndicator,Alert,Animated,AppState,Easing,KeyboardAvoidingView,Linking,Platform,Pressable,RefreshControl,ScrollView,StatusBar,StyleSheet,Switch,Text,TextInput,View} from "react-native";
import {SafeAreaProvider,SafeAreaView} from "react-native-safe-area-context";
import * as SecureStore from "expo-secure-store";
import * as Notifications from "expo-notifications";
import {API_URL,onConnection,ping,promptAudio,request,speechAudio} from "./api";
import {cancelVoice,speak,stripEcho} from "./voice";
import {clearReminders,enableNotifications,pushToken,syncReminders} from "./notifications";

// Warm, quiet palette: beige paper, ink text, one terracotta accent.
const c={
  paper:"#F4EFE6",surface:"#FBF8F3",card:"#FFFFFF",ink:"#1F1B16",muted:"#766D62",faint:"#A69C8F",line:"#E5DDD0",
  accent:"#C96442",accentDeep:"#A94F32",accentSoft:"#F4E4DA",onAccent:"#FFFFFF",
  sage:"#E8EEE0",green:"#4C7443",honey:"#F6ECD5",amber:"#94600F",rose:"#F6E0D9",red:"#A43D2A",
};
const serif=Platform.select({ios:"Georgia",android:"serif",default:"serif"});

const langs={mr:"मराठी",hi:"हिन्दी",hinglish:"Hinglish",en:"English"};
const T={
  en:{hello:"Hello",checkin:"Daily check-in",add:"Add medicine",tap:"Tap to talk",speaking:"Speaking… tap to interrupt",
    listen:Platform.OS==="ios"?"Speak with the Flow keyboard mic":"Tap the Flow bubble and speak",thinking:"Thinking…",
    caption:"Your words will appear here",next:"Next medicine",details:"Details",yes:"Yes",no:"No",saved:"Saved",
    view:"See all details",another:"Add another",emergency:"Emergency · 112",done:"All done for now."},
  hinglish:{hello:"Namaste",checkin:"Daily check-in",add:"Dawai jodein",tap:"Baat karne ke liye dabaiye",speaking:"Bol rahi hoon… rokne ke liye dabaiye",
    listen:Platform.OS==="ios"?"Flow keyboard ka mic dabakar boliye":"Flow bubble dabakar boliye",thinking:"Soch rahi hoon…",
    caption:"Aapke shabd yahan dikhenge",next:"Agli dawai",details:"Details",yes:"Haan",no:"Nahi",saved:"Save ho gaya",
    view:"Saari details dekhein",another:"Ek aur jodein",emergency:"Emergency · 112",done:"Abhi ke liye ho gaya."},
  hi:{hello:"नमस्ते",checkin:"रोज़ की जाँच",add:"दवा जोड़ें",tap:"बात करने के लिए दबाएँ",speaking:"बोल रही हूँ… रोकने के लिए दबाएँ",
    listen:Platform.OS==="ios"?"Flow कीबोर्ड का माइक दबाकर बोलें":"Flow बबल दबाकर बोलें",thinking:"सोच रही हूँ…",
    caption:"आपके शब्द यहाँ दिखेंगे",next:"अगली दवा",details:"विवरण",yes:"हाँ",no:"नहीं",saved:"सेव हो गया",
    view:"सारा विवरण देखें",another:"एक और जोड़ें",emergency:"आपातकाल · 112",done:"अभी के लिए हो गया।"},
  mr:{hello:"नमस्कार",checkin:"रोजची चौकशी",add:"औषध जोडा",tap:"बोलण्यासाठी दाबा",speaking:"बोलत आहे… थांबवण्यासाठी दाबा",
    listen:Platform.OS==="ios"?"Flow कीबोर्डचा माइक दाबून बोला":"Flow बबल दाबून बोला",thinking:"विचार करत आहे…",
    caption:"तुमचे शब्द इथे दिसतील",next:"पुढचं औषध",details:"तपशील",yes:"हो",no:"नाही",saved:"सेव्ह झालं",
    view:"सर्व तपशील पहा",another:"आणखी जोडा",emergency:"आपत्कालीन · 112",done:"सध्या इतकंच."},
};
const statusNames={TAKEN:"Taken",NOT_TAKEN:"Not taken",WILL_TAKE_LATER:"Later",UNSURE:"Unclear",NO_RESPONSE:"No response",PENDING:"Not yet",urgent:"Urgent",info:"Info",warning:"Warning"};
const sessionKey="dawai-session", deviceKey="dawai-device", reminderKey="dawai-reminders";
const fmt=(value,opts)=>new Intl.DateTimeFormat("en-IN",{timeZone:"Asia/Kolkata",...opts}).format(new Date(value));
const day=value=>fmt(value+"T00:00:00+05:30",{dateStyle:"medium"});
const time=value=>fmt(value,{hour:"numeric",minute:"2-digit"});
const schedule=value=>time("2000-01-01T"+value+":00+05:30");
const greeting=()=>{const h=Number(fmt(new Date(),{hour:"numeric",hour12:false}));return h<12?"Good morning":h<17?"Good afternoon":"Good evening";};

/* ---------- small building blocks ---------- */
function Button({children,onPress,kind="secondary",disabled=false,selected=false,style}) {
  return <Pressable accessibilityRole="button" accessibilityState={{disabled,selected}} disabled={disabled} onPress={onPress}
    style={({pressed})=>[s.button,kind==="primary"&&s.primary,kind==="quiet"&&s.quiet,kind==="danger"&&s.danger,selected&&s.selected,pressed&&s.pressed,disabled&&s.disabled,style]}>
    <Text style={[s.buttonText,kind==="primary"&&s.primaryText,kind==="quiet"&&s.quietText,kind==="danger"&&s.dangerText,selected&&s.selectedText]}>{children}</Text>
  </Pressable>;
}
function Field({label,value,onChange,...props}) {
  return <View style={s.field}><Text style={s.label}>{label}</Text>
    <TextInput style={s.input} accessibilityLabel={label} value={String(value??"")} onChangeText={onChange} placeholderTextColor={c.faint} {...props}/></View>;
}
function Card({children,style}) {return <View style={[s.card,style]}>{children}</View>;}
function Title({children}) {return <Text accessibilityRole="header" style={s.h2}>{children}</Text>;}
function Copy({children,muted=false,style}) {return <Text style={[s.copy,muted&&s.muted,style]}>{children}</Text>;}
function Status({value}) {
  const urgent=value==="urgent"||value==="NOT_TAKEN", good=value==="TAKEN"||value==="info";
  return <Text style={[s.badge,urgent&&s.badgeRed,!urgent&&!good&&s.badgeAmber]}>{statusNames[value]||value}</Text>;
}
function Mark() {return <View style={s.mark}><Text style={s.markText}>✚</Text></View>;}
function useFields(initial) {
  const [fields,setFields]=useState(initial);
  const field=name=>({value:fields[name],onChange:value=>setFields(old=>({...old,[name]:value}))});
  return [fields,field,setFields];
}

/* ---------- login ---------- */
function Auth({onAuth,demo,busy}) {
  const [mode,setMode]=useState("login");
  const [form,field]=useFields({});
  function submit() {
    const common={email:(form.email||"").trim(),password:form.password||""};
    if (mode==="login") return onAuth("/auth/login",common);
    const body=mode==="join"?{...common,invite:form.invite||""}:{...common,profile:{name:form.name||"",caregiver_name:form.caregiver_name||""}};
    return onAuth("/auth/register",body);
  }
  return <View style={s.auth}>
    <View style={s.authHead}><Mark/>
      <Text style={s.authBrand} accessibilityRole="header">Dawai Saathi</Text>
      <Copy muted style={s.center}>A gentle voice companion for daily medicines.</Copy></View>
    <Card style={s.authCard}>
      <Text style={s.h2}>{mode==="login"?"Welcome back":mode==="join"?"Join a family":"Create a family"}</Text>
      <Field label="Email" {...field("email")} keyboardType="email-address" autoCapitalize="none" autoComplete="email" placeholder="you@example.com"/>
      <Field label="Password" {...field("password")} secureTextEntry autoComplete={mode==="login"?"current-password":"new-password"} placeholder="••••••••"/>
      {mode==="join"&&<Field label="Invitation code" {...field("invite")} autoCapitalize="none"/>}
      {mode==="create"&&<><Field label="Parent's name" {...field("name")}/><Field label="Your name (caregiver)" {...field("caregiver_name")}/></>}
      <Button kind="primary" disabled={busy} onPress={submit}>{busy?"Please wait…":mode==="login"?"Sign in":mode==="join"?"Join family":"Create account"}</Button>
      <View style={s.authLinks}>{["login","create","join"].filter(v=>v!==mode).map(v=><Button key={v} kind="quiet" onPress={()=>setMode(v)}>
        {{login:"Sign in instead",create:"Create a family",join:"I have an invitation"}[v]}</Button>)}</View>
    </Card>
    {demo&&<View style={s.demo}><Copy muted style={s.center}>Just looking? Try a sample household</Copy><View style={s.rowCenter}>
      <Button disabled={busy} onPress={()=>onAuth("/auth/demo",{role:"parent"})}>Parent demo</Button>
      <Button disabled={busy} onPress={()=>onAuth("/auth/demo",{role:"caregiver"})}>Caregiver demo</Button></View></View>}
  </View>;
}

/* ---------- home: mic + conversation ---------- */
function Orb({phase,onPress,label}) {
  const pulse=useRef(new Animated.Value(0)).current;
  const active=phase==="listening"||phase==="speaking";
  useEffect(()=>{
    let loop, live=true;
    AccessibilityInfo.isReduceMotionEnabled().then(reduce=>{
      if(reduce||!live||!active) return;
      loop=Animated.loop(Animated.timing(pulse,{toValue:1,duration:phase==="speaking"?1100:1700,easing:Easing.out(Easing.quad),useNativeDriver:true}));
      loop.start();
    });
    return ()=>{live=false;loop?.stop();pulse.setValue(0);};
  },[active,phase,pulse]);
  const ring=offset=>{
    const v=Animated.modulo(Animated.add(pulse,offset),1);
    return <Animated.View key={offset} pointerEvents="none" style={[s.ring,{opacity:v.interpolate({inputRange:[0,1],outputRange:[0.55,0]}),
      transform:[{scale:v.interpolate({inputRange:[0,1],outputRange:[1,1.55]})}]}]}/>;
  };
  return <View style={s.orbWrap}>
    {active&&ring(0)}{active&&ring(0.5)}
    <Pressable accessibilityRole="button" accessibilityLabel={label} onPress={onPress}
      style={({pressed})=>[s.orb,phase==="listening"&&s.orbListening,phase==="thinking"&&s.orbThinking,pressed&&s.pressed]}>
      {phase==="thinking"?<ActivityIndicator color={c.onAccent} size="large"/>:phase==="speaking"?
        <View style={s.bars}>{[18,34,26,40,22].map((h,i)=><View key={i} style={[s.bar,{height:h}]}/>)}</View>:
        <View style={s.mic}><View style={s.micHead}/><View style={s.micCup}/><View style={s.micStem}/></View>}
    </Pressable>
  </View>;
}
function Bubble({who,text}) {
  return <View style={[s.bubble,who==="you"?s.bubbleYou:s.bubbleAgent]}>
    <Text style={[s.bubbleText,who==="you"&&s.bubbleYouText]}>{text}</Text></View>;
}
function DraftChips({draft}) {
  if(!draft) return null;
  const items=[["Medicine",draft.name],["Strength",draft.dose],["Times",(draft.slots||[]).map(x=>schedule(x.time)).join(", ")],
    ["Per dose",draft.pills?draft.pills+" tablet"+(draft.pills>1?"s":""):null],["In stock",draft.remaining!=null?String(draft.remaining):null]];
  return <View style={s.draft}>{items.map(([k,v])=><View key={k} style={[s.draftItem,!v&&s.draftEmpty]}>
    <Text style={s.draftKey}>{k}</Text><Text style={[s.draftValue,!v&&s.draftMissing]}>{v||"—"}</Text></View>)}</View>;
}

function Home({data,lang,mode,setMode,phase,turns,heard,onHeard,sink,onMic,onQuick,onStartOver,onDetails,intake,checkin,online,pending,onRetry}) {
  const t=T[lang]||T.en, parent=data.account.role==="parent";
  const next=data.next||data.today.find(d=>d.status!=="TAKEN");
  const scroller=useRef(null);
  const taken=data.today.filter(d=>d.status==="TAKEN").length;
  const unread=data.alerts.filter(a=>!a.acknowledged).length;
  const confirm=mode==="intake"?intake?.asked==="confirm":checkin&&checkin.stage==="answer"&&checkin.dose;
  const saved=mode==="intake"&&intake?.stage==="saved";
  const finished=mode==="checkin"&&checkin?.stage==="done";
  return <View style={s.home}>
    <View style={s.homeTop}>
      <View style={s.flex}><Text style={s.kicker}>{day(data.date)}</Text>
        <Text style={s.hello} accessibilityRole="header">{greeting()}, {parent?data.parent.name:data.account.name||data.parent.caregiver_name||"there"}</Text></View>
      <Pressable accessibilityRole="button" onPress={onDetails} style={({pressed})=>[s.detailsPill,pressed&&s.pressed]}>
        <Text style={s.detailsPillText}>{t.details}{unread?" · "+unread:""} →</Text></Pressable>
    </View>
    <Pressable onPress={onDetails} style={s.summary}>
      {parent&&next?<><Text style={s.summaryLabel}>{t.next}</Text><Text style={s.summaryValue}>{next.name} {next.dose} · {schedule(next.time)}</Text></>:
        <><Text style={s.summaryLabel}>{parent?"Today":data.parent.name+" today"}</Text>
          <Text style={s.summaryValue}>{taken} of {data.today.length} doses taken{unread?" · "+unread+" alert"+(unread>1?"s":""):""}</Text></>}
    </Pressable>
    {parent&&<View style={s.segment}>{[["checkin",t.checkin],["intake",t.add]].map(([key,name])=>
      <Pressable key={key} accessibilityRole="tab" accessibilityState={{selected:mode===key}} onPress={()=>setMode(key)}
        style={[s.segmentItem,mode===key&&s.segmentOn]}><Text style={[s.segmentText,mode===key&&s.segmentTextOn]}>{name}</Text></Pressable>)}</View>}

    <ScrollView ref={scroller} style={s.flex} contentContainerStyle={s.convo} keyboardShouldPersistTaps="handled"
      onContentSizeChange={()=>scroller.current?.scrollToEnd({animated:true})}>
      {!turns.length&&<Copy muted style={s.center}>{mode==="intake"?
        "Tap the mic and tell me your medicine — its name, strength, when you take it and how many are left.":
        "Tap the mic and I'll ask about today's medicines."}</Copy>}
      {turns.map((x,i)=><Bubble key={i} who={x.who} text={x.text}/>)}
      {!!heard.trim()&&<Bubble who="you" text={heard}/>}
      {mode==="intake"&&intake?.draft&&<DraftChips draft={intake.draft}/>}
      {(checkin?.urgent||intake?.urgent)&&<Button kind="danger" onPress={()=>Linking.openURL("tel:112")}>{t.emergency}</Button>}
      {confirm&&phase!=="thinking"&&<View style={s.rowCenter}>
        <Button kind="primary" onPress={()=>onQuick("yes")}>{t.yes}</Button><Button onPress={()=>onQuick("no")}>{t.no}</Button></View>}
      {(saved||finished)&&<View style={s.rowCenter}>
        <Button kind="primary" onPress={onDetails}>{t.view}</Button>
        <Button onPress={onStartOver}>{saved?t.another:t.checkin}</Button></View>}
      {pending&&<Button onPress={onRetry}>Retry sending</Button>}
    </ScrollView>

    <View style={s.dock}>
      {/* Wispr Flow can only type into a focused text field, so one exists, but it is invisible:
          the words show up as a chat bubble above instead. */}
      <TextInput ref={sink} value={heard} onChangeText={onHeard} multiline editable={online}
        style={s.sink} accessibilityLabel="What you said" blurOnSubmit={false} caretHidden
        contextMenuHidden autoCorrect={false} spellCheck={false} underlineColorAndroid="transparent"/>
      <Orb phase={phase} onPress={onMic} label={phase==="speaking"?t.speaking:t.tap}/>
      <Text style={s.phase}>{!online?"Offline — reconnecting…":phase==="speaking"?t.speaking:phase==="listening"?t.listen:phase==="thinking"?t.thinking:t.tap}</Text>
    </View>
  </View>;
}

/* ---------- details page ---------- */
function DoseList({doses,onStart,disabled}) {
  if (!doses.length) return <Copy muted>No medicines scheduled today.</Copy>;
  return doses.map(dose=><View key={dose.id} style={s.item}>
    <View style={s.spread}><View style={s.flex}><Text style={s.h3}>{dose.name}</Text><Copy muted>{dose.dose} · {schedule(dose.time)}</Copy></View>
      <Status value={dose.status}/></View>
    {onStart&&dose.status!=="TAKEN"&&<Button disabled={disabled} onPress={()=>onStart(dose.id)} style={s.alignStart}>📞 Ask if taken</Button>}
  </View>);
}
function Conversations({items}) {
  if (!items.length) return <Copy muted>No check-ins recorded yet.</Copy>;
  return items.map(item=><View key={item.id} style={s.item}>
    <View style={s.spread}><Text style={s.h3}>{{prompt:"Companion",answer:"Answer",followup:"Follow-up",silence:"Silence"}[item.kind]||item.kind}</Text>
      {!!item.status&&<Status value={item.status}/>}</View>
    <Copy muted>{fmt(item.created_at,{dateStyle:"medium"})} · {time(item.created_at)}</Copy>
    <Copy>{item.transcript||item.reply}</Copy>
    {!!item.transcript&&!!item.reply&&<Copy muted>{item.reply}</Copy>}
    {!!item.symptoms?.length&&<Copy muted>Reported · {item.symptoms.join(", ")}</Copy>}
  </View>);
}
const SLOTS=[["morning","Morning","08:00"],["afternoon","Afternoon","14:00"],["night","Night","21:00"]];
function periodOf(t) { const h=Number(String(t).slice(0,2)); return h<12?"morning":h<17?"afternoon":"night"; }
function MedicineEditor({medicine,onSave,onCancel,disabled}) {
  const [form,field,set]=useFields(medicine||{name:"",dose:"",time:"08:00",pills:1,remaining:"",threshold:5});
  const [verified,setVerified]=useState(false);
  function save() {
    const {name,dose,time,pills,remaining,threshold}=form;
    if (!String(name).trim()) { Alert.alert("Enter the medicine name."); return; }
    if (!/^([01]\d|2[0-3]):[0-5]\d$/.test(time)) { Alert.alert("Pick a time, or type it like 08:30."); return; }
    if (![pills,remaining,threshold].every(v=>/^\d+$/.test(String(v)))) { Alert.alert("Tablet counts must be whole numbers."); return; }
    onSave({name:name.trim(),dose,time,period:periodOf(time),pills:Number(pills),remaining:Number(remaining),threshold:Number(threshold),
      confirm_prescription:verified,expected_remaining:medicine?.remaining,expected_revision:medicine?.revision},medicine?.id);
  }
  return <Card><Title>{medicine?"Change "+medicine.name:"Add a medicine"}</Title>
    <Field label="Medicine name (e.g. Dolo)" {...field("name")}/>
    <Field label="Strength (e.g. 650 mg) — optional" {...field("dose")}/>
    <Text style={s.label}>When to take it</Text>
    <View style={s.row}>{SLOTS.map(([k,label,t])=><Button key={k} selected={form.time===t} onPress={()=>set({...form,time:t})}>{label} · {schedule(t)}</Button>)}</View>
    <Field label="Or exact time (24-hour, e.g. 07:30)" {...field("time")} maxLength={5}/>
    <Field label="Tablets each time" {...field("pills")} keyboardType="number-pad"/>
    <Field label="Tablets left in the strip/box now" {...field("remaining")} keyboardType="number-pad"/>
    <Field label="Warn me to buy more when this many are left" {...field("threshold")} keyboardType="number-pad"/>
    <View style={s.row}><Switch value={verified} onValueChange={setVerified} trackColor={{true:c.accent}}/>
      <Text style={[s.copy,s.flex]}>I matched this with the doctor's prescription.</Text></View>
    <Button kind="primary" disabled={!verified||disabled} onPress={save}>{verified?"Save medicine":"Tick the box above to save"}</Button>
    <Button kind="quiet" onPress={onCancel}>Cancel</Button>
  </Card>;
}
function ProfileEditor({parent,onSave,disabled}) {
  const [form,field,set]=useFields(parent);
  return <Card><Title>Family details</Title>
    <Field label="Parent's name" {...field("name")}/><Field label="Age" {...field("age")} keyboardType="number-pad"/>
    <Field label="Parent's phone" {...field("phone")} keyboardType="phone-pad"/>
    <Text style={s.label}>Language</Text>
    <View style={s.row}>{Object.keys(langs).map(k=><Button key={k} selected={k===form.language} onPress={()=>set({...form,language:k})}>{langs[k]}</Button>)}</View>
    <Field label="Caregiver's name" {...field("caregiver_name")}/><Field label="Caregiver's phone" {...field("caregiver_phone")} keyboardType="phone-pad"/>
    <Button kind="primary" disabled={disabled} onPress={()=>onSave({...form,age:form.age?Number(form.age):null})}>Save details</Button>
  </Card>;
}
function Account({data,credentials,onRequest,onNotifications,notificationEnabled,onLogout,onSwitchDemo,onLanguage,disabled}) {
  const [form,field,set]=useFields({});
  const [invitation,setInvitation]=useState(""), [role,setRole]=useState("parent");
  const parent=data.account.role==="parent";
  return <>
    {parent&&<Card><Title>Language</Title><View style={s.row}>{Object.keys(langs).map(k=><Button key={k} selected={k===data.parent.language}
      disabled={disabled} onPress={()=>onLanguage(k)}>{langs[k]}</Button>)}</View></Card>}
    {parent&&<Card><Title>Caregiver</Title><Copy>{data.parent.caregiver_name}</Copy>
      {!!data.parent.caregiver_phone&&<Button onPress={()=>Linking.openURL("tel:"+data.parent.caregiver_phone)}>Call {data.parent.caregiver_phone}</Button>}
      <Button kind="danger" onPress={()=>Linking.openURL("tel:112")}>Emergency · 112</Button></Card>}
    <Card><Title>Account</Title><Copy muted>{data.account.email}</Copy>
      <View style={s.spread}><Text style={s.copy}>Reminders</Text><Switch value={notificationEnabled} onValueChange={onNotifications} trackColor={{true:c.accent}} disabled={disabled}/></View>
      <Field label="Current password" {...field("old")} secureTextEntry autoComplete="current-password"/>
      <Field label="New password" {...field("new")} secureTextEntry autoComplete="new-password"/>
      <Button disabled={disabled} onPress={async()=>{if(await onRequest("/auth/password","POST",{old:form.old||"",new:form.new||""},"Password changed.")) set({});}}>Change password</Button>
      {!parent&&<><Text style={s.label}>Invite someone</Text><View style={s.row}>
        {["parent","caregiver"].map(r=><Button key={r} selected={r===role} onPress={()=>setRole(r)}>{r}</Button>)}
        <Button disabled={disabled} onPress={async()=>{const result=await onRequest("/invites","POST",{role});if(result) setInvitation(result.code);}}>Create code</Button></View>
        {!!invitation&&<Copy>Code (24 h, one use): <Text selectable style={s.strong}>{invitation}</Text></Copy>}</>}
      {!!credentials&&<><Text style={s.label}>Demo logins</Text>
        <Text selectable style={s.copy}>Parent · {credentials.parent}{"\n"}Caregiver · {credentials.caregiver}{"\n"}Password · {credentials.password}</Text>
        <Button onPress={onSwitchDemo}>Switch to {parent?"caregiver":"parent"} demo</Button></>}
      <Button kind="quiet" onPress={onLogout}>Sign out</Button>
    </Card>
    <Copy muted style={s.center}>Server · {API_URL}</Copy>
  </>;
}
function Details({data,tab,setTab,onBack,onRequest,working,accountProps}) {
  const [edit,setEdit]=useState(null);
  const parent=data.account.role==="parent";
  const unread=data.alerts.filter(a=>!a.acknowledged);
  const tabs=parent?["Today","Medicines","History","Settings"]:["Today","Medicines","History","Alerts","Settings"];
  const taken=data.today.filter(d=>d.status==="TAKEN").length;
  return <>
    <View style={s.detailsTop}>
      <Pressable accessibilityRole="button" onPress={onBack} style={({pressed})=>[s.back,pressed&&s.pressed]}><Text style={s.backText}>← Home</Text></Pressable>
      <Text style={s.pageTitle} accessibilityRole="header">{parent?"My medicines":data.parent.name+"'s care"}</Text>
    </View>
    <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={s.tabs}>
      {tabs.map(name=><Button key={name} selected={tab===name} onPress={()=>setTab(name)}>{name==="Alerts"&&unread.length?name+" · "+unread.length:name}</Button>)}
    </ScrollView>
    {tab==="Today"&&<>
      <View style={s.stats}>{[[taken+"/"+data.today.length,"taken"],[data.today.filter(d=>d.status==="NOT_TAKEN").length,"missed"],
        [data.today.filter(d=>d.status==="UNSURE"||d.status==="NO_RESPONSE").length,"unclear"]].map(([v,k])=>
        <View key={k} style={s.stat}><Text style={s.statValue}>{v}</Text><Text style={s.statLabel}>{k}</Text></View>)}</View>
      {!parent&&unread[0]&&<Card style={unread[0].severity==="urgent"?s.alertUrgent:s.alertSoft}><Text style={s.h3}>Needs attention</Text><Copy>{unread[0].message}</Copy></Card>}
      <Card><Title>Today</Title><DoseList doses={data.today} disabled={working}
        onStart={parent?undefined:id=>onRequest("/checkins","POST",{dose_id:id},"Sent. Their phone will ask them about this medicine.")}/></Card>
      <Card><Title>Recent conversations</Title><Conversations items={data.conversations.slice(0,8)}/></Card>
    </>}
    {tab==="Medicines"&&<>
      {!parent&&edit===null&&<Button kind="primary" onPress={()=>setEdit("new")}>＋ Add a medicine</Button>}
      {!parent&&edit!==null&&<MedicineEditor key={edit?.id||"new"} medicine={edit==="new"?null:edit} disabled={working} onCancel={()=>setEdit(null)}
        onSave={async(form,id)=>{if(await onRequest(id?"/medicines/"+id:"/medicines",id?"PUT":"POST",form,"Medicine saved.")) setEdit(null);}}/>}
      <Card><Title>{parent?"My medicines":"Current medicines"}</Title>
        {data.medicines.map(med=>{const low=med.remaining<=med.threshold; return <View key={med.id} style={s.item}>
          <View style={s.spread}><View style={s.flex}><Text style={s.h3}>{med.name} <Text style={s.mutedSmall}>{med.dose}</Text></Text>
            <Copy muted>{med.pills} tablet{med.pills==1?"":"s"} at {schedule(med.time)}</Copy>
            {low&&<Text style={[s.badge,s.badgeRed,s.alignStart]}>Buy more soon</Text>}</View>
            <View style={s.pillBox}><Text style={[s.pillCount,low&&s.low]}>{med.remaining}</Text><Text style={s.statLabel}>tablets left</Text></View></View>
          {!parent&&<View style={s.row}><Button onPress={()=>setEdit(med)}>Change</Button>
            <Button kind="quiet" disabled={working} onPress={()=>Alert.alert("Stop "+med.name+"?","No more reminders from tomorrow. Past history is kept.",[
              {text:"Keep it",style:"cancel"},{text:"Stop medicine",style:"destructive",onPress:()=>onRequest("/medicines/"+med.id+"/archive","POST",undefined,"Medicine stopped.")}])}>Stop medicine</Button></View>}
        </View>;})}
        {!data.medicines.length&&<Copy muted>No medicines yet. {parent?"Tap the mic on the home screen and say your medicine name.":"Tap “Add a medicine” above, or add one by voice from the home screen."}</Copy>}
      </Card>
    </>}
    {tab==="History"&&<><Card><Title>Last 7 days</Title>
      {!data.history.length&&<Copy muted>No doses in this period.</Copy>}
      {data.history.map(dose=><View key={dose.id} style={s.item}><View style={s.spread}>
        <View style={s.flex}><Text style={s.h3}>{dose.name} <Text style={s.mutedSmall}>{dose.dose}</Text></Text>
          <Copy muted>{day(dose.day)} · {schedule(dose.time)}{dose.confirmed_at?" · replied "+time(dose.confirmed_at):""}</Copy></View>
        <Status value={dose.status}/></View>{!!dose.symptoms?.length&&<Copy muted>{dose.symptoms.join(", ")}</Copy>}</View>)}
    </Card><Card><Title>Conversations</Title><Conversations items={data.conversations}/></Card></>}
    {tab==="Alerts"&&<Card><Title>Alerts</Title>
      {!data.alerts.length&&<Copy muted>No alerts.</Copy>}
      {data.alerts.map(alert=><View key={alert.id} style={s.item}><View style={s.spread}><Status value={alert.severity}/>
        <Copy muted>{fmt(alert.created_at,{dateStyle:"medium"})} · {time(alert.created_at)}</Copy></View>
        <Copy>{alert.message}</Copy>
        {!alert.acknowledged&&<Button disabled={working} style={s.alignStart} onPress={()=>onRequest("/alerts/"+alert.id+"/acknowledge","POST")}>Mark as seen</Button>}
      </View>)}</Card>}
    {tab==="Settings"&&<>{!parent&&<ProfileEditor parent={data.parent} disabled={working} onSave={p=>onRequest("/profile","PUT",p,"Details saved.")}/>}
      <Account {...accountProps}/></>}
  </>;
}

/* ---------- app ---------- */
export default function App() {
  return <SafeAreaProvider><DawaiApp/></SafeAreaProvider>;
}

function DawaiApp() {
  const [token,setToken]=useState(null), [data,setData]=useState(null), [health,setHealth]=useState(null);
  const [ready,setReady]=useState(false), [credentials,setCredentials]=useState(null), [notice,setNotice]=useState("");
  const [working,setWorking]=useState(false), [refreshing,setRefreshing]=useState(false), [notifications,setNotifications]=useState(false);
  const [page,setPage]=useState("home"), [tab,setTab]=useState("Today"), [online,setOnline]=useState(true);
  const [mode,setModeState]=useState("checkin"), [phase,setPhase]=useState("idle"), [turns,setTurns]=useState([]), [heard,setHeard]=useState("");
  const [intake,setIntake]=useState(null), [checkin,setCheckin]=useState(null), [pending,setPending]=useState(false);
  const tokenRef=useRef(null), checkRef=useRef(null), intakeRef=useRef(null), pendingRef=useRef(null), modeRef=useRef("checkin");
  const voiceRun=useRef(0), busy=useRef(false), refreshRun=useRef(0), sink=useRef(null), sendTimer=useRef(null), lastSpoken=useRef(""), heardRef=useRef("");

  function updateCheckin(v) { checkRef.current=v; setCheckin(v); }
  function updateIntake(v) { intakeRef.current=v; setIntake(v); }
  function addTurn(who,text) { if(text) setTurns(old=>[...old.slice(-30),{who,text}]); }
  function setHeardText(v) { heardRef.current=v; setHeard(v); }
  /** Re-select the caption field: Android only shows the keyboard (and Wispr's Flow bubble) on a fresh focus. */
  function focusSink() { sink.current?.blur(); setTimeout(()=>sink.current?.focus(),120); }
  function stop() { voiceRun.current++; clearTimeout(sendTimer.current); cancelVoice(); setPhase(p=>p==="thinking"?p:"idle"); }

  /** Speak a reply, then hand the turn to Wispr Flow by focusing the caption field. */
  async function reply(text,language,remote,listenAfter=true) {
    const run=++voiceRun.current;
    lastSpoken.current=text;
    addTurn("agent",text);
    setPhase("speaking");
    await speak(text,language,health?.speech==="sarvam"?remote:undefined);
    if(run!==voiceRun.current) return;
    if(listenAfter) { setPhase("listening"); focusSink(); }
    else { setPhase("idle"); sink.current?.blur(); }
  }

  const refresh=useCallback(async(session=tokenRef.current)=>{
    if (!session) return;
    const run=++refreshRun.current;
    try {
      const incoming=await request("/dashboard",session);
      if (session!==tokenRef.current||run!==refreshRun.current) return;
      // Parents' dashboards carry no alerts/history/conversations; default them so screens never crash.
      setData({alerts:[],history:[],conversations:[],medicines:[],today:[],...incoming});
      if (incoming.account.role==="parent"&&!busy.current) {
        if (incoming.checkin&&(checkRef.current?.id!==incoming.checkin.id||checkRef.current?.revision!==incoming.checkin.revision)) updateCheckin(incoming.checkin);
        else if (!incoming.checkin&&checkRef.current?.stage!=="done") updateCheckin(null);
      }
    } catch(error) {
      if (session!==tokenRef.current||run!==refreshRun.current) return;
      if (error.status===401) {
        stop(); await clearReminders().catch(()=>{}); await SecureStore.deleteItemAsync(sessionKey);
        tokenRef.current=null; setToken(null); setData(null); updateCheckin(null);
      } else if (!error.offline&&!error.slow) setNotice(error.message);
    }
  },[]);

  useEffect(()=>onConnection(setOnline),[]);
  useEffect(()=>{
    let mounted=true;
    (async()=>{
      try {
        const saved=await SecureStore.getItemAsync(sessionKey);
        const enabled=await SecureStore.getItemAsync(reminderKey);
        if (!mounted) return;
        setNotifications(enabled==="enabled");
        tokenRef.current=saved; setToken(saved);
        await Promise.all([request("/health").then(setHealth).catch(()=>{}),refresh(saved)]);
      } finally { if(mounted) setReady(true); }
    })();
    return ()=>{mounted=false;cancelVoice();};
  },[refresh]);
  // When offline, probe every 4 s and reload as soon as the server answers again.
  useEffect(()=>{
    if(online) return;
    const timer=setInterval(async()=>{ if(await ping()) { request("/health").then(setHealth).catch(()=>{}); refresh(); } },4000);
    return ()=>clearInterval(timer);
  },[online,refresh]);
  useEffect(()=>{
    if(!token) return;
    const timer=setInterval(()=>{if(AppState.currentState==="active"&&!busy.current) refresh();},10000);
    const state=AppState.addEventListener("change",v=>{ if(v==="active") refresh(); if(v==="background") stop(); });
    function opening(response) {
      const action=response?.notification?.request?.content?.data?.action;
      if (!action) return;
      if(action==="alerts") {setPage("details");setTab("Alerts");} else setPage("home");
      refresh();
    }
    const tap=Notifications.addNotificationResponseReceivedListener(opening);
    Notifications.getLastNotificationResponseAsync().then(opening).catch(()=>{});
    return ()=>{clearInterval(timer);state.remove();tap.remove();};
  },[token,refresh]);
  // Caregivers only add medicines from home; check-ins are answered by the parent.
  useEffect(()=>{ if(data&&data.account.role!=="parent"&&modeRef.current!=="intake") { modeRef.current="intake"; setModeState("intake"); } },[data?.account.role]);
  useEffect(()=>{ if(!notice) return; const t=setTimeout(()=>setNotice(""),6000); return ()=>clearTimeout(t); },[notice]);

  const reminderPlan=data?.account.role==="parent"?JSON.stringify([data.date,data.parent.id,data.today.map(d=>[d.id,d.status]),data.medicines.map(m=>[m.id,m.time])]):"";
  useEffect(()=>{ if(notifications&&reminderPlan) syncReminders(data).catch(e=>setNotice(e.message)); },[notifications,reminderPlan]);

  function resetConversation() { stop(); setTurns([]); setHeardText(""); updateIntake(null); setPending(false); pendingRef.current=null; setPhase("idle"); }
  function setMode(next) { if(next===modeRef.current) return; resetConversation(); modeRef.current=next; setModeState(next); }

  async function auth(path,body) {
    if (busy.current) return;
    busy.current=true;setWorking(true);setNotice("");
    try {
      const result=await request(path,null,"POST",body);
      await SecureStore.setItemAsync(sessionKey,result.token);
      if (result.demo_accounts) setCredentials(result.demo_accounts);
      resetConversation(); updateCheckin(null); setPage("home"); setTab("Today");
      tokenRef.current=result.token; setToken(result.token);
      busy.current=false;
      await refresh(result.token);
    } catch(error) {setNotice(error.message);}
    finally {busy.current=false;setWorking(false);}
  }
  async function perform(path,method,body,success) {
    if (busy.current) return;
    busy.current=true;setWorking(true);setNotice("");
    try {
      const result=await request(path,tokenRef.current,method,body);
      busy.current=false;
      await refresh();
      if(success) setNotice(success);
      return result||true;
    } catch(error) {setNotice(error.message);}
    finally {busy.current=false;setWorking(false);}
  }
  async function toggleNotifications(on) {
    if (working) return;
    setWorking(true);
    try {
      if(on) {
        await enableNotifications();
        await SecureStore.setItemAsync(reminderKey,"enabled");
        setNotifications(true);
        let device; try { device=await pushToken(); } catch {}
        if(device) { await request("/devices",tokenRef.current,"POST",{token:device}); await SecureStore.setItemAsync(deviceKey,device); }
        setNotice("Reminders are on.");
      } else await disableNotifications();
    } catch(error) {setNotice(error.message);}
    finally {setWorking(false);}
  }
  async function disableNotifications() {
    const device=await SecureStore.getItemAsync(deviceKey);
    if(device) await request("/devices",tokenRef.current,"DELETE",{token:device}).catch(()=>{});
    await clearReminders();
    await Promise.all([SecureStore.deleteItemAsync(deviceKey),SecureStore.deleteItemAsync(reminderKey)]);
    setNotifications(false);
  }
  async function logout() {
    resetConversation();
    try { await disableNotifications(); } catch {}
    try { await request("/auth/logout",tokenRef.current,"POST"); } catch {}
    await SecureStore.deleteItemAsync(sessionKey);
    tokenRef.current=null;setToken(null);setData(null);setCredentials(null);updateCheckin(null);setPage("home");
  }
  async function switchDemo() {
    const next=data.account.role==="parent"?"caregiver":"parent", saved=credentials;
    await logout(); setCredentials(saved);
    await auth("/auth/login",{email:saved[next],password:saved.password});
  }

  /* ----- the voice loop ----- */
  const lang=data?.parent.language||"en";
  async function startCheckin() {
    if(!checkRef.current||checkRef.current.stage==="done") {
      busy.current=true;setPhase("thinking");
      try { updateCheckin(await request("/checkins",tokenRef.current,"POST",{})); }
      catch(error) { setNotice(error.message); setPhase("idle"); return; }
      finally { busy.current=false; }
    }
    const current=checkRef.current;
    await reply(current.prompt,current.language,promptAudio(current,tokenRef.current));
  }
  async function startIntake() {
    const requestId="vm"+Date.now().toString(36)+Math.random().toString(36).slice(2,10);
    updateIntake({requestId,stage:"ask"});
    await intakeTurn("");
  }
  async function intakeTurn(text) {
    const current=intakeRef.current;
    if(!current) return;
    busy.current=true; setPhase("thinking");
    try {
      const step=await request("/medicines/voice",tokenRef.current,"POST",
        {request_id:current.requestId,text,draft:current.draft||undefined,asked:current.asked||undefined});
      updateIntake({...current,...step});
      busy.current=false;
      if(step.stage==="saved"||step.taken) refresh();
      await reply(step.prompt,step.language,speechAudio(step.speech,tokenRef.current),step.stage!=="saved");
    } catch(error) { setNotice(error.message); setPhase("listening"); }
    finally { busy.current=false; }
  }
  async function checkinTurn(input) {
    const current=checkRef.current;
    if(!current||current.stage==="done") return startCheckin();
    pendingRef.current={...input,revision:current.revision,request_id:Date.now().toString(36)+Math.random().toString(36).slice(2)};
    busy.current=true; setPhase("thinking");
    try {
      const result=await request("/checkins/"+current.id+"/turns",tokenRef.current,"POST",pendingRef.current);
      pendingRef.current=null; setPending(false);
      updateCheckin(result);
      busy.current=false;
      refresh();
      await reply(result.prompt,result.language,promptAudio(result,tokenRef.current),result.stage!=="done");
    } catch(error) {
      if(error.status&&error.status<500) {pendingRef.current=null;setPending(false);} else setPending(true);
      if(error.status===409) {updateCheckin(null);refresh();}
      setNotice(error.message); setPhase("idle");
    } finally { busy.current=false; }
  }
  async function submit(text) {
    clearTimeout(sendTimer.current);
    const clean=stripEcho(text,lastSpoken.current);
    setHeardText("");
    if(!clean) { setPhase("listening"); return; }
    if(busy.current) return;
    addTurn("you",clean);
    if(modeRef.current==="intake") {
      if(!intakeRef.current||intakeRef.current.stage==="saved") { await startIntake(); return; }
      await intakeTurn(clean);
    } else await checkinTurn({kind:"text",text:clean});
  }
  /** Wispr Flow inserts a whole phrase at once; typing adds one letter at a time. Send dictation fast. */
  function onHeard(value) {
    const added=value.length-heardRef.current.length;
    setHeardText(value);
    clearTimeout(sendTimer.current);
    if(!value.trim()) return;
    if(phase==="speaking") cancelVoice();  // the user is talking: stop speaking over them
    sendTimer.current=setTimeout(()=>submit(heardRef.current),added>=3?900:2600);
  }
  async function onMic() {
    if(!online) { setNotice("Waiting for the server…"); return; }
    if(phase==="speaking") { stop(); setPhase("listening"); focusSink(); return; }   // barge in
    if(phase==="thinking") return;
    if(heardRef.current.trim()) { submit(heardRef.current); return; }
    const intakeMode=modeRef.current==="intake";
    const fresh=intakeMode?(!intakeRef.current||intakeRef.current.stage==="saved"):(!checkRef.current||checkRef.current.stage==="done"||!turns.length);
    if(fresh) {
      setTurns([]);
      if(intakeMode) await startIntake(); else await startCheckin();
      return;
    }
    setPhase("listening"); focusSink();
  }
  function onQuick(answer) {
    stop();
    addTurn("you",T[lang]?.[answer]||answer);
    if(modeRef.current==="intake") intakeTurn(answer); else checkinTurn({kind:answer});
  }
  function startOver() {
    setTurns([]); setHeardText("");
    if(modeRef.current==="intake") startIntake(); else { updateCheckin(null); startCheckin(); }
  }

  const accountProps={data,credentials,onRequest:perform,onNotifications:toggleNotifications,notificationEnabled:notifications,
    onLogout:logout,onSwitchDemo:switchDemo,onLanguage:k=>perform("/language","PUT",{language:k},"Language updated."),disabled:working};

  let body;
  if(!ready) body=<View style={s.loading}><Mark/><ActivityIndicator color={c.accent} size="large"/></View>;
  else if(!token) body=<ScrollView contentContainerStyle={s.scroll} keyboardShouldPersistTaps="handled"><Auth onAuth={auth} demo={health?.demo} busy={working}/></ScrollView>;
  else if(!data) body=<View style={s.loading}><Mark/><Copy muted style={s.center}>{online?"Connecting to the server…":"Can't reach the server at "+API_URL+".\nCheck that it's running and you're on the same Wi-Fi."}</Copy>
    <Button onPress={()=>refresh()}>Try again</Button><Button kind="quiet" onPress={logout}>Sign out</Button></View>;
  else if(page==="details") body=<ScrollView contentContainerStyle={s.scroll} keyboardShouldPersistTaps="handled"
    refreshControl={<RefreshControl refreshing={refreshing} tintColor={c.accent} onRefresh={async()=>{setRefreshing(true);await refresh();setRefreshing(false);}}/>}>
    <Details data={data} tab={tab} setTab={setTab} onBack={()=>setPage("home")} onRequest={perform} working={working} accountProps={accountProps}/></ScrollView>;
  else body=<Home data={data} lang={lang} mode={mode} setMode={setMode} phase={phase} turns={turns} heard={heard} onHeard={onHeard} sink={sink}
    onMic={onMic} onQuick={onQuick} onStartOver={startOver} onDetails={()=>{stop();sink.current?.blur();setPage("details");}}
    intake={intake} checkin={checkin} online={online} pending={pending} onRetry={()=>pendingRef.current&&checkinTurn(pendingRef.current)}/>;

  return <View style={s.safe}><StatusBar barStyle="dark-content" backgroundColor={c.paper}/>
    <SafeAreaView style={s.flex} edges={["top","left","right","bottom"]}>
      {!online&&!!token&&<Pressable onPress={async()=>{if(await ping()) refresh();}} style={s.offline}>
        <Text style={s.offlineText}>Offline · can't reach {API_URL} · tap to retry</Text></Pressable>}
      <KeyboardAvoidingView style={s.flex} behavior={Platform.OS==="ios"?"padding":undefined}>{body}</KeyboardAvoidingView>
      {!!notice&&<Pressable onPress={()=>setNotice("")} style={s.toast} accessibilityRole="alert">
        <Text accessibilityLiveRegion="polite" style={s.toastText}>{notice}</Text></Pressable>}
    </SafeAreaView>
  </View>;
}

const lift={shadowColor:"#5A4632",shadowOpacity:0.08,shadowRadius:16,shadowOffset:{width:0,height:6},elevation:2};
const s=StyleSheet.create({
  safe:{flex:1,backgroundColor:c.paper},flex:{flex:1},center:{textAlign:"center"},strong:{fontWeight:"800",color:c.ink},
  scroll:{padding:18,paddingBottom:60,gap:14,width:"100%",maxWidth:720,alignSelf:"center"},
  loading:{flex:1,alignItems:"center",justifyContent:"center",gap:16,padding:24},
  row:{flexDirection:"row",flexWrap:"wrap",gap:8,alignItems:"center"},
  rowCenter:{flexDirection:"row",flexWrap:"wrap",gap:10,justifyContent:"center",alignItems:"center"},
  spread:{flexDirection:"row",alignItems:"center",justifyContent:"space-between",gap:10},
  alignStart:{alignSelf:"flex-start"},
  mark:{width:52,height:52,borderRadius:16,backgroundColor:c.accent,alignItems:"center",justifyContent:"center"},
  markText:{color:c.onAccent,fontSize:24,fontWeight:"900"},
  // buttons and text
  button:{borderRadius:999,borderWidth:1,borderColor:c.line,backgroundColor:c.card,paddingVertical:11,paddingHorizontal:18,minHeight:46,justifyContent:"center"},
  buttonText:{color:c.ink,fontWeight:"700",fontSize:16,textAlign:"center"},
  primary:{backgroundColor:c.accent,borderColor:c.accent},primaryText:{color:c.onAccent},
  quiet:{backgroundColor:"transparent",borderColor:"transparent",paddingHorizontal:8},quietText:{color:c.accentDeep},
  danger:{backgroundColor:c.rose,borderColor:c.rose},dangerText:{color:c.red,fontWeight:"800"},
  selected:{backgroundColor:c.ink,borderColor:c.ink},selectedText:{color:c.paper},
  pressed:{opacity:0.8,transform:[{scale:0.98}]},disabled:{opacity:0.5},
  field:{gap:6},label:{fontWeight:"700",fontSize:14,color:c.muted,letterSpacing:0.2},
  input:{borderRadius:14,borderWidth:1,borderColor:c.line,backgroundColor:c.surface,paddingHorizontal:14,paddingVertical:12,minHeight:50,fontSize:17,color:c.ink},
  card:{backgroundColor:c.card,borderRadius:22,padding:18,gap:12,borderWidth:1,borderColor:c.line,...lift},
  h2:{fontFamily:serif,fontSize:22,color:c.ink,fontWeight:"700"},h3:{fontSize:17,color:c.ink,fontWeight:"700"},
  copy:{color:c.ink,fontSize:16,lineHeight:24},muted:{color:c.muted},mutedSmall:{color:c.muted,fontWeight:"500",fontSize:15},
  item:{borderTopWidth:1,borderColor:c.line,paddingTop:12,gap:6},
  badge:{borderRadius:99,overflow:"hidden",paddingHorizontal:10,paddingVertical:4,backgroundColor:c.sage,color:c.green,fontWeight:"800",fontSize:13},
  badgeRed:{backgroundColor:c.rose,color:c.red},badgeAmber:{backgroundColor:c.honey,color:c.amber},
  // login
  auth:{flex:1,justifyContent:"center",gap:22,paddingTop:30},
  authHead:{alignItems:"center",gap:10},
  authBrand:{fontFamily:serif,fontSize:36,color:c.ink,fontWeight:"700",letterSpacing:-0.5},
  authCard:{gap:14,padding:22},authLinks:{alignItems:"center",gap:0},
  demo:{gap:10},
  // home
  home:{flex:1,paddingHorizontal:18,paddingTop:10},
  homeTop:{flexDirection:"row",alignItems:"center",gap:12},
  kicker:{color:c.muted,fontSize:13,fontWeight:"700",letterSpacing:0.6,textTransform:"uppercase"},
  hello:{fontFamily:serif,fontSize:28,color:c.ink,fontWeight:"700",letterSpacing:-0.3},
  detailsPill:{backgroundColor:c.card,borderWidth:1,borderColor:c.line,borderRadius:999,paddingHorizontal:14,paddingVertical:9},
  detailsPillText:{color:c.ink,fontWeight:"700",fontSize:15},
  summary:{marginTop:14,backgroundColor:c.surface,borderRadius:16,borderWidth:1,borderColor:c.line,paddingHorizontal:14,paddingVertical:11},
  summaryLabel:{color:c.muted,fontSize:12,fontWeight:"800",letterSpacing:0.8,textTransform:"uppercase"},
  summaryValue:{color:c.ink,fontSize:17,fontWeight:"700",marginTop:2},
  segment:{flexDirection:"row",backgroundColor:c.surface,borderRadius:999,padding:4,marginTop:12,borderWidth:1,borderColor:c.line},
  segmentItem:{flex:1,paddingVertical:9,borderRadius:999,alignItems:"center"},segmentOn:{backgroundColor:c.card,...lift},
  segmentText:{color:c.muted,fontWeight:"700",fontSize:15},segmentTextOn:{color:c.ink},
  convo:{paddingVertical:16,gap:10,flexGrow:1,justifyContent:"flex-end"},
  bubble:{maxWidth:"86%",borderRadius:20,paddingHorizontal:15,paddingVertical:11},
  bubbleAgent:{alignSelf:"flex-start",backgroundColor:c.card,borderWidth:1,borderColor:c.line,borderBottomLeftRadius:6},
  bubbleYou:{alignSelf:"flex-end",backgroundColor:c.accentSoft,borderBottomRightRadius:6},
  bubbleText:{color:c.ink,fontSize:17,lineHeight:25},bubbleYouText:{color:c.accentDeep,fontWeight:"600"},
  draft:{flexDirection:"row",flexWrap:"wrap",gap:8,marginTop:4},
  draftItem:{backgroundColor:c.card,borderWidth:1,borderColor:c.line,borderRadius:14,paddingHorizontal:12,paddingVertical:8,minWidth:96},
  draftEmpty:{borderStyle:"dashed",backgroundColor:"transparent"},
  draftKey:{color:c.muted,fontSize:11,fontWeight:"800",letterSpacing:0.6,textTransform:"uppercase"},
  draftValue:{color:c.ink,fontSize:16,fontWeight:"700",marginTop:2},draftMissing:{color:c.faint},
  dock:{alignItems:"center",paddingBottom:10,gap:6},
  sink:{position:"absolute",bottom:0,left:0,width:40,height:40,opacity:0.011,color:"transparent",backgroundColor:"transparent"},
  caption:{alignSelf:"stretch",textAlign:"center",fontSize:19,lineHeight:26,color:c.ink,fontWeight:"600",minHeight:44,maxHeight:110,paddingVertical:8,paddingHorizontal:12,backgroundColor:"transparent",borderBottomWidth:1,borderColor:c.line},
  orbWrap:{width:150,height:150,alignItems:"center",justifyContent:"center",marginVertical:4},
  ring:{position:"absolute",width:112,height:112,borderRadius:56,borderWidth:2,borderColor:c.accent},
  orb:{width:112,height:112,borderRadius:56,backgroundColor:c.accent,alignItems:"center",justifyContent:"center",
    shadowColor:c.accentDeep,shadowOpacity:0.35,shadowRadius:18,shadowOffset:{width:0,height:10},elevation:8},
  orbListening:{backgroundColor:c.accentDeep},orbThinking:{backgroundColor:c.muted},
  mic:{alignItems:"center"},micHead:{width:22,height:36,borderRadius:11,backgroundColor:c.onAccent},
  micCup:{width:36,height:20,borderBottomLeftRadius:18,borderBottomRightRadius:18,borderWidth:3,borderTopWidth:0,borderColor:c.onAccent,marginTop:-14},
  micStem:{width:3,height:9,backgroundColor:c.onAccent},
  bars:{flexDirection:"row",alignItems:"center",gap:5},bar:{width:6,borderRadius:3,backgroundColor:c.onAccent},
  phase:{color:c.muted,fontSize:15,fontWeight:"600",textAlign:"center"},
  // details
  detailsTop:{gap:6},
  back:{alignSelf:"flex-start",paddingVertical:6,paddingRight:10},backText:{color:c.accentDeep,fontWeight:"800",fontSize:16},
  pageTitle:{fontFamily:serif,fontSize:30,color:c.ink,fontWeight:"700",letterSpacing:-0.4},
  tabs:{gap:8,paddingVertical:2},
  stats:{flexDirection:"row",gap:10},
  stat:{flex:1,backgroundColor:c.card,borderRadius:18,borderWidth:1,borderColor:c.line,padding:14,alignItems:"center",...lift},
  statValue:{fontFamily:serif,fontSize:28,color:c.ink,fontWeight:"700"},statLabel:{color:c.muted,fontSize:13,fontWeight:"700"},
  alertSoft:{backgroundColor:c.honey,borderColor:c.honey},alertUrgent:{backgroundColor:c.rose,borderColor:c.rose},
  pillBox:{alignItems:"center",minWidth:52},pillCount:{fontFamily:serif,fontSize:24,fontWeight:"700",color:c.ink},low:{color:c.red},
  offline:{backgroundColor:c.honey,paddingVertical:8,paddingHorizontal:14},offlineText:{color:c.amber,fontWeight:"700",fontSize:13,textAlign:"center"},
  toast:{position:"absolute",left:16,right:16,bottom:28,backgroundColor:c.ink,borderRadius:16,paddingVertical:13,paddingHorizontal:16,...lift},
  toastText:{color:c.paper,fontSize:15,fontWeight:"600"},
});
