// Listening is done by Wispr Flow, which types into the focused field. This module only speaks.
export const locale = language => ({mr:"mr-IN", hi:"hi-IN", hinglish:"hi-IN", en:"en-IN"}[language] || "en-IN");

let speechDone, cloudRequest, cloudDone, voiceVersion=0;

export function stopVoice() {
  voiceVersion++;
  cloudRequest?.abort();
  cloudDone?.(false);
  if ("speechSynthesis" in window) window.speechSynthesis.cancel();
  speechDone?.();
}

/** Sarvam's natural voice when it arrives quickly, otherwise the browser's own voice at once. */
export async function speak(text, language, endpoint) {
  const version=voiceVersion;
  if (endpoint && await playCloud(endpoint, version)) return;
  if (version!==voiceVersion) return;
  return speakLocally(text, language);
}

async function playCloud(endpoint, version) {
  const controller=new AbortController();
  cloudRequest=controller;
  const deadline=setTimeout(()=>controller.abort(),20000); // long answers take Sarvam 3-6 s; the built-in voice is only for real failures
  let source;
  try {
    const response=await fetch(endpoint,{signal:controller.signal});
    if (!response.ok || !response.headers.get("content-type")?.startsWith("audio/")) return false;
    source=URL.createObjectURL(await response.blob());
    clearTimeout(deadline);
    if (version!==voiceVersion) return false;
    return await new Promise(resolve=>{
      const player=new Audio(source);
      const timeout=setTimeout(()=>done(true),180000);
      function done(played) {
        clearTimeout(timeout);
        player.onended=player.onerror=null;
        player.pause();
        if (cloudDone===done) cloudDone=undefined;
        resolve(played || version!==voiceVersion);
      }
      cloudDone=done;
      player.onended=()=>done(true);
      player.onerror=()=>done(false);
      player.play().catch(()=>done(false));
    });
  } catch {
    return false;
  } finally {
    clearTimeout(deadline);
    if (cloudRequest===controller) cloudRequest=undefined;
    if (source) URL.revokeObjectURL(source);
  }
}

function speakLocally(text, language) {
  if (!("speechSynthesis" in window)) return Promise.resolve();
  window.speechSynthesis.cancel();
  speechDone?.();
  return new Promise(resolve => {
    const utterance=new SpeechSynthesisUtterance(text);
    utterance.lang=locale(language);
    utterance.rate=.92;
    const timer=setTimeout(done,20000);
    function done() {
      clearTimeout(timer);
      if (speechDone===done) speechDone=undefined;
      resolve();
    }
    speechDone=done;
    utterance.onend=utterance.onerror=done;
    window.speechSynthesis.speak(utterance);
  });
}

/** Drop the companion's own words if the microphone caught them along with the answer. */
export function stripEcho(text, spoken) {
  if (!spoken || !text) return (text||"").trim();
  const GAP="[\\s.,!?।:;\"'()\\-…]*";
  const words=s=>s.toLowerCase().split(/[\s.,!?।:;"'()\-…]+/).filter(Boolean);
  const said=words(spoken);
  let out=text;
  for (const sentence of spoken.split(/[.?!।]\s+/)) {
    const parts=words(sentence);
    if (parts.length<2) continue;
    const esc=parts.map(p=>p.replace(/[.*+?^${}()|[\]\\]/g,"\\$&"));
    out=out.replace(new RegExp(esc.join(GAP)+GAP,"gi")," ");
  }
  const left=words(out);
  if (left.length && left.every(w=>said.includes(w)) && left.length>=Math.min(4,said.length)) return "";
  return out.replace(/\s+/g," ").trim();
}
