const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
export const speechAvailable = Boolean(Recognition);
export const locale = language => ({mr:"mr-IN", hi:"hi-IN", hinglish:"hi-IN", en:"en-IN"}[language] || "en-IN");

let recognizer;
let finish;
let speechDone;
export function stopVoice() {
  finish?.({kind:"cancel"});
  if ("speechSynthesis" in window) window.speechSynthesis.cancel();
  speechDone?.();
}

export function speak(text, language) {
  if (!("speechSynthesis" in window)) return Promise.resolve();
  window.speechSynthesis.cancel();
  speechDone?.();
  return new Promise(resolve => {
    const audio = new SpeechSynthesisUtterance(text);
    audio.lang = locale(language);
    audio.rate = .82;
    const timer = setTimeout(done, 18000);
    function done() {
      clearTimeout(timer);
      if (speechDone === done) speechDone = undefined;
      resolve();
    }
    speechDone = done;
    audio.onend = done;
    audio.onerror = done;
    window.speechSynthesis.speak(audio);
  });
}

export function listen(language) {
  if (!Recognition) return Promise.resolve({kind:"error", message:"Microphone recognition is unavailable in this browser. Use the buttons or dictation field."});
  return new Promise(resolve => {
    const engine = new Recognition();
    recognizer = engine;
    engine.lang = locale(language);
    engine.interimResults = false;
    engine.maxAlternatives = 1;
    let started = Date.now();
    let timer = setTimeout(() => finish({kind:"error",message:"The microphone did not start. Try again or use the buttons."}), 10000);
    function complete(result) {
      clearTimeout(timer);
      engine.onend = null;
      engine.onerror = null;
      engine.onresult = null;
      engine.onstart = null;
      if (recognizer === engine) {
        recognizer = undefined;
        finish = undefined;
      }
      try { engine.abort(); } catch {}
      resolve(result);
    }
    finish = complete;
    engine.onstart = () => {
      started = Date.now();
      clearTimeout(timer);
      timer = setTimeout(() => complete({kind:"silence"}), 10000);
    };
    engine.onresult = event => {
      const best = event.results[event.resultIndex]?.[0];
      if (best?.transcript?.trim()) complete({kind:"speech",text:best.transcript,confidence:best.confidence});
    };
    function waitOutSilence() {
      clearTimeout(timer);
      timer = setTimeout(() => complete({kind:"silence"}), Math.max(0,10000 - (Date.now() - started)));
    }
    engine.onend = waitOutSilence;
    engine.onerror = event => {
      if (event.error === "no-speech") waitOutSilence();
      else complete({kind:"error",message:"Microphone unavailable ("+event.error+"). You can use the buttons or dictation field."});
    };
    try { engine.start(); }
    catch { complete({kind:"error",message:"The microphone could not start."}); }
  });
}
