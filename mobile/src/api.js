import {Platform} from "react-native";
import Constants from "expo-constants";

/**
 * Where the Dawai server lives.
 * 1. EXPO_PUBLIC_API_URL wins (production builds, tunnels).
 * 2. In development the phone already reaches this computer for the JS bundle (Expo's hostUri,
 *    e.g. "192.168.1.4:8081"), so the API is the same host on port 8000. No IP to type or update.
 * 3. Emulator fallbacks.
 */
function serverAddress() {
  const configured=process.env.EXPO_PUBLIC_API_URL;
  if (configured) return configured;
  const host=(Constants.expoConfig?.hostUri||Constants.expoGoConfig?.debuggerHost||"").split(":")[0];
  if (host && !host.endsWith(".exp.direct")) return "http://"+host+":8000";
  return Platform.OS==="android" ? "http://10.0.2.2:8000" : "http://127.0.0.1:8000";
}
export const API_URL=serverAddress().replace(/\/$/, "");

let online=true;
const listeners=new Set();
function setOnline(value) {
  if (online===value) return;
  online=value;
  listeners.forEach(fn=>fn(value));
}
/** Subscribe to server reachability; returns an unsubscribe function. */
export function onConnection(fn) { listeners.add(fn); fn(online); return ()=>listeners.delete(fn); }

export function promptAudio(checkin, token) {
  return {
    url: API_URL + "/api/checkins/" + checkin.id + "/speech/" + checkin.revision,
    headers: {Authorization:"Bearer " + token},
  };
}

export function speechAudio(id, token) {
  return id ? {url: API_URL + "/api/speech/" + id, headers: {Authorization:"Bearer " + token}} : undefined;
}

const wait=ms=>new Promise(resolve=>setTimeout(resolve,ms));

async function once(path, token, method, body, timeoutMs) {
  const controller=new AbortController();
  const timeout=setTimeout(()=>controller.abort(),timeoutMs);
  try {
    const response=await fetch(API_URL+"/api"+path,{
      method, signal:controller.signal,
      headers:{"Content-Type":"application/json","X-Client":"mobile",...(token?{Authorization:"Bearer "+token}:{})},
      body:body===undefined?undefined:JSON.stringify(body),
    });
    setOnline(true);
    let data={};
    try { data=await response.json(); } catch {}
    if (!response.ok) {
      const error=new Error(typeof data.detail==="string" ? data.detail : data.detail?.[0]?.msg?.replace("Value error, ","") || "Request failed ("+response.status+").");
      error.status=response.status;
      throw error;
    }
    return data;
  } finally { clearTimeout(timeout); }
}

/**
 * JSON request to the Dawai API. Reads (GET) retry twice on a dropped connection; writes do not,
 * because the server may already have applied them (voice saves carry their own request ids).
 */
export async function request(path, token, method="GET", body) {
  const attempts=method==="GET"?3:1;
  for (let attempt=1;;attempt++) {
    try {
      return await once(path, token, method, body, 20000);
    } catch (error) {
      if (error.status) throw error;
      if (error.name==="AbortError") {
        // The server answered nothing for 20 s: it is reachable but slow (usually the database).
        const slow=new Error("The server is taking too long to respond. Please try again.");
        slow.slow=true;
        throw slow;
      }
      if (attempt<attempts) { await wait(600*attempt); continue; }
      setOnline(false);
      const offline=new Error("Can't reach the Dawai server at "+API_URL+". Make sure the server is running and your phone is on the same Wi-Fi.");
      offline.offline=true;
      throw offline;
    }
  }
}

/** Quick reachability probe used by the connection banner's retry. */
export async function ping() {
  try { await once("/health", null, "GET", undefined, 4000); return true; }
  catch (error) { if (!error.status) setOnline(false); return !!error.status; }
}
