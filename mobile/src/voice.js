import * as Speech from "expo-speech";
import {createAudioPlayer, setAudioModeAsync} from "expo-audio";
import {File, Paths} from "expo-file-system";

// Listening is done by Wispr Flow (keyboard on iOS, Flow Bubble on Android), which types the
// words into the app. This module only speaks the companion's replies.

export const locale = language => ({mr:"mr-IN", hi:"hi-IN", hinglish:"hi-IN", en:"en-IN"}[language] || "en-IN");
let finishSpeaking;
let cloudRequest;
let finishCloud;
let version=0;

/** Stop whatever is being said right now (the user started talking, or left the screen). */
export function cancelVoice() {
  version++;
  cloudRequest?.abort();
  finishCloud?.(false);
  Speech.stop().catch(()=>{});
  finishSpeaking?.();
}

/**
 * Say a line. Sarvam's natural voice is used when its audio arrives quickly; otherwise the
 * phone's own voice speaks at once so the conversation never stalls.
 */
export async function speak(text, language, remote) {
  const run=version;
  await Speech.stop().catch(()=>{});
  if (run!==version) return;
  finishSpeaking?.();
  if (remote && await playCloud(remote, run)) return;
  if (run!==version) return;
  return new Promise(resolve => {
    const timer=setTimeout(done,20000);
    function done() {
      clearTimeout(timer);
      if (finishSpeaking===done) finishSpeaking=undefined;
      resolve();
    }
    finishSpeaking=done;
    Speech.speak(text,{language:locale(language),rate:.9,
      onDone:done,onStopped:done,onError:done,useApplicationAudioSession:true});
  });
}

async function playCloud(remote, run) {
  const controller=new AbortController();
  cloudRequest=controller;
  const downloadTimeout=setTimeout(()=>controller.abort(),20000);
  let audioFile, player;
  try {
    const response=await fetch(remote.url,{headers:remote.headers,signal:controller.signal});
    if (!response.ok || !response.headers.get("content-type")?.startsWith("audio/")) return false;
    const bytes=await response.arrayBuffer();
    clearTimeout(downloadTimeout);
    if (run!==version) return false;
    audioFile=new File(Paths.cache,"dawai-prompt-"+Date.now()+"-"+Math.random().toString(36).slice(2)+".mp3");
    audioFile.create();
    audioFile.write(new Uint8Array(bytes));
    await setAudioModeAsync({playsInSilentMode:true});
    if (run!==version) return false;
    player=createAudioPlayer(audioFile.uri);
    return await new Promise(resolve=>{
      const timeout=setTimeout(()=>done(true),180000);
      const subscription=player.addListener("playbackStatusUpdate",status=>{
        if (status.didJustFinish) done(true);
      });
      function done(played) {
        clearTimeout(timeout);
        subscription.remove();
        if (finishCloud===done) finishCloud=undefined;
        try { player.pause(); } catch {}
        resolve(played || run!==version);
      }
      finishCloud=done;
      try { player.play(); }
      catch { done(false); }
    });
  } catch {
    return false;
  } finally {
    clearTimeout(downloadTimeout);
    if (cloudRequest===controller) cloudRequest=undefined;
    try { player?.remove(); } catch {}
    try { if (audioFile?.exists) audioFile.delete(); } catch {}
  }
}

/**
 * Remove the companion's own words from a transcript. If Wispr Flow was recording while the
 * phone spoke, the question ends up in the text; the server strips it too, this is the first pass.
 */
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
  // A transcript that is nothing but our own words is an echo, not an answer.
  const left=words(out);
  if (left.length && left.every(w=>said.includes(w)) && left.length>=Math.min(4,said.length)) return "";
  return out.replace(/\s+/g," ").trim();
}
