/**
 * Dawai Saathi — Voice-First AI Medicine Companion
 * Client Application Logic
 */

const API_BASE = window.location.origin;
const PARENT_ID = "parent_aaji_001";

// Global App State
let appState = {
  activeView: 'parent',
  activeLanguage: 'Marathi',
  currentSession: null,
  isListening: false,
  recognition: null,
  silenceTimer: null,
  hasInitialSpoken: false
};

// --- AUDIO SYNTHESIS SOUND EFFECTS (WEB AUDIO API) ---
function playChime(type = 'success') {
  try {
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.connect(gain);
    gain.connect(ctx.destination);

    if (type === 'success') {
      // Gentle ascending 2-tone chime
      osc.frequency.setValueAtTime(523.25, ctx.currentTime); // C5
      osc.frequency.exponentialRampToValueAtTime(659.25, ctx.currentTime + 0.15); // E5
      gain.gain.setValueAtTime(0.15, ctx.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.01, ctx.currentTime + 0.4);
      osc.start();
      osc.stop(ctx.currentTime + 0.4);
    } else if (type === 'alert') {
      // 2-tone warning beep
      osc.frequency.setValueAtTime(440, ctx.currentTime);
      osc.frequency.setValueAtTime(880, ctx.currentTime + 0.15);
      gain.gain.setValueAtTime(0.2, ctx.currentTime);
      gain.gain.exponentialRampToValueAtTime(0.01, ctx.currentTime + 0.5);
      osc.start();
      osc.stop(ctx.currentTime + 0.5);
    }
  } catch (e) {
    console.log("AudioContext chime muted:", e);
  }
}

// --- INITIALIZATION ---
document.addEventListener('DOMContentLoaded', () => {
  initClock();
  initSpeechRecognition();
  loadParentCheckIn();
  loadCaregiverDashboard();
  loadCogniCoreMemory();
});

// Update Live Time / Date
function initClock() {
  const update = () => {
    const now = new Date();
    const options = { weekday: 'long', day: 'numeric', month: 'long', hour: '2-digit', minute: '2-digit' };
    const dateEl = document.getElementById('current-datetime');
    if (dateEl) {
      dateEl.textContent = now.toLocaleDateString('en-IN', options);
    }
  };
  update();
  setInterval(update, 10000);
}

// --- VIEW NAVIGATION ---
function switchView(viewName) {
  appState.activeView = viewName;

  // View sections
  document.getElementById('view-parent').classList.toggle('hidden', viewName !== 'parent');
  document.getElementById('view-caregiver').classList.toggle('hidden', viewName !== 'caregiver');
  document.getElementById('view-cognicore').classList.toggle('hidden', viewName !== 'cognicore');

  // Tab styling
  const parentBtn = document.getElementById('nav-parent-btn');
  const caregiverBtn = document.getElementById('nav-caregiver-btn');
  const cognicoreBtn = document.getElementById('nav-cognicore-btn');

  const activeClasses = ['bg-white', 'text-slate-900', 'font-semibold', 'shadow-sm'];
  const inactiveClasses = ['text-slate-600', 'hover:text-slate-900', 'font-medium'];

  [parentBtn, caregiverBtn, cognicoreBtn].forEach(btn => {
    btn.classList.remove(...activeClasses);
    btn.classList.add(...inactiveClasses);
  });

  if (viewName === 'parent') {
    parentBtn.classList.add(...activeClasses);
    parentBtn.classList.remove(...inactiveClasses);
  } else if (viewName === 'caregiver') {
    caregiverBtn.classList.add(...activeClasses);
    caregiverBtn.classList.remove(...inactiveClasses);
    loadCaregiverDashboard();
  } else if (viewName === 'cognicore') {
    cognicoreBtn.classList.add(...activeClasses);
    cognicoreBtn.classList.remove(...inactiveClasses);
    loadCogniCoreMemory();
  }

  if (window.lucide) lucide.createIcons();
}

function changeLanguage(newLang) {
  appState.activeLanguage = newLang;
  const labelEl = document.getElementById('active-language-label');
  if (labelEl) {
    if (newLang === 'Marathi') labelEl.textContent = 'मराठी';
    else if (newLang === 'Hindi') labelEl.textContent = 'हिंदी';
    else labelEl.textContent = newLang;
  }
  // Re-initiate checkin with new language
  loadParentCheckIn();
}

// --- VOICE RECOGNITION (BROWSER / WISPR FALLBACK) ---
function initSpeechRecognition() {
  const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SpeechRecognition) {
    console.warn("Speech Recognition API not supported in this browser. Backup buttons ready.");
    return;
  }

  const recognition = new SpeechRecognition();
  recognition.continuous = false;
  recognition.interimResults = true;
  recognition.maxAlternatives = 1;

  recognition.onstart = () => {
    appState.isListening = true;
    updateTalkButtonVisuals(true);
    startSilenceTimer();
  };

  recognition.onresult = (event) => {
    resetSilenceTimer();
    let interimTranscript = '';
    let finalTranscript = '';

    for (let i = event.resultIndex; i < event.results.length; ++i) {
      if (event.results[i].isFinal) {
        finalTranscript += event.results[i][0].transcript;
      } else {
        interimTranscript += event.results[i][0].transcript;
      }
    }

    const previewEl = document.getElementById('live-speech-preview');
    if (previewEl) {
      previewEl.textContent = `"${finalTranscript || interimTranscript || 'Listening...'}"`;
    }

    if (finalTranscript.trim()) {
      clearSilenceTimer();
      handleFinalUserUtterance(finalTranscript.trim());
    }
  };

  recognition.onerror = (event) => {
    console.warn("Speech recognition error:", event.error);
    appState.isListening = false;
    updateTalkButtonVisuals(false);
    clearSilenceTimer();
    document.getElementById('transcript-text').textContent = "Awaaz sunai nahi di. Kripya dobara bolein ya button dabayein.";
  };

  recognition.onend = () => {
    appState.isListening = false;
    updateTalkButtonVisuals(false);
    clearSilenceTimer();
  };

  appState.recognition = recognition;
}

function updateTalkButtonVisuals(isListening) {
  const btn = document.getElementById('talk-btn');
  const icon = document.getElementById('talk-icon');
  const label = document.getElementById('talk-btn-label');
  const subLabel = document.getElementById('talk-sub-label');
  const indicator = document.getElementById('listening-indicator');

  if (isListening) {
    btn.classList.add('pulse-ring', 'from-amber-600', 'to-orange-500');
    btn.classList.remove('from-green-700', 'via-green-600', 'to-emerald-500');
    label.textContent = "Listening...";
    subLabel.textContent = "Aapan bola...";
    indicator.classList.remove('hidden');
  } else {
    btn.classList.remove('pulse-ring', 'from-amber-600', 'to-orange-500');
    btn.classList.add('from-green-700', 'via-green-600', 'to-emerald-500');
    label.textContent = "Baat Karein";
    subLabel.textContent = "बोला / बात करें";
    indicator.classList.add('hidden');
  }
}

// Silence Handling (10 seconds)
function startSilenceTimer() {
  clearSilenceTimer();
  appState.silenceTimer = setTimeout(() => {
    handleSilenceDetected();
  }, 10000);
}

function resetSilenceTimer() {
  clearSilenceTimer();
  appState.silenceTimer = setTimeout(() => {
    handleSilenceDetected();
  }, 8000);
}

function clearSilenceTimer() {
  if (appState.silenceTimer) {
    clearTimeout(appState.silenceTimer);
    appState.silenceTimer = null;
  }
}

function handleSilenceDetected() {
  if (appState.recognition) {
    try { appState.recognition.stop(); } catch (e) {}
  }
  document.getElementById('transcript-text').textContent = "Silence detected (10s elapsed). Repeating gently...";
  // Prompt server with is_silence=True
  sendCheckInResponse({
    session_id: appState.currentSession?.session_id || 'sess_fallback',
    parent_id: PARENT_ID,
    medicine_id: appState.currentSession?.medicine?.id || 'med_bp_001',
    user_transcript: '',
    is_silence: true
  });
}

// --- VOICE CHECK-IN TOGGLE ---
function toggleVoiceCheckIn() {
  if (appState.isListening) {
    if (appState.recognition) {
      try { appState.recognition.stop(); } catch (e) {}
    }
  } else {
    // Hide previous results
    document.getElementById('dose-taken-overlay').classList.add('hidden');
    document.getElementById('emergency-banner').classList.add('hidden');

    if (!appState.recognition) {
      initSpeechRecognition();
    }

    if (appState.recognition) {
      // Set language BCP-47
      if (appState.activeLanguage === 'Marathi') {
        appState.recognition.lang = 'mr-IN';
      } else if (appState.activeLanguage === 'Hindi' || appState.activeLanguage === 'Hinglish') {
        appState.recognition.lang = 'hi-IN';
      } else {
        appState.recognition.lang = 'en-IN';
      }

      try {
        appState.recognition.start();
        document.getElementById('transcript-text').textContent = "Listening to your voice...";
      } catch (err) {
        console.warn("Could not start recognition:", err);
      }
    } else {
      // Speech recognition not supported in browser
      alert("Speech Recognition is not supported by your current browser. You can use the large 'Haan, Li' / 'Nahi Li' buttons below!");
    }
  }
}

// --- LOAD CHECK-IN & GREETING FROM COGNICORE ---
async function loadParentCheckIn() {
  try {
    const res = await fetch(`${API_BASE}/api/checkin/initiate`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ parent_id: PARENT_ID })
    });
    if (!res.ok) throw new Error("Failed to initiate check-in");

    const data = await res.json();
    appState.currentSession = data;

    // Update Next Medicine card
    if (data.medicine) {
      document.getElementById('next-med-name').innerHTML = `${data.medicine.name} <span class="text-2xl font-bold text-amber-800">${data.medicine.prescribed_dose}</span>`;
      document.getElementById('next-med-schedule').textContent = `${data.medicine.schedule_time_of_day} ${data.medicine.exact_scheduled_time}`;
      document.getElementById('next-med-instructions').textContent = data.medicine.instructions || 'As prescribed';
      document.getElementById('next-med-remaining').textContent = data.medicine.remaining_pills;
    }

    // Update greeting question
    const qEl = document.getElementById('current-question-text');
    if (qEl) {
      qEl.textContent = `"${data.spoken_greeting}"`;
    }

    // Speak initial greeting gently if requested
    if (window.speechSynthesis) {
      speakText(data.spoken_greeting);
    }
  } catch (err) {
    console.error("Error loading checkin:", err);
  }
}

function speakCurrentQuestion() {
  const qEl = document.getElementById('current-question-text');
  if (qEl && qEl.textContent) {
    speakText(qEl.textContent.replace(/"/g, ''));
  }
}

// --- SPEECH SYNTHESIS (TTS) ---
function speakText(text) {
  if (!('speechSynthesis' in window)) return;
  window.speechSynthesis.cancel(); // Stop any pending speech

  const utterance = new SpeechSynthesisUtterance(text);
  utterance.rate = 0.82; // Slower, clearer cadence for elderly 60+
  utterance.pitch = 1.05; // Gentle, warm tone

  // Select appropriate Indian voice if available
  const voices = window.speechSynthesis.getVoices();
  const indianVoice = voices.find(v => v.lang.includes('IN') || v.name.includes('India') || v.lang.includes('mr') || v.lang.includes('hi'));
  if (indianVoice) {
    utterance.voice = indianVoice;
  }

  window.speechSynthesis.speak(utterance);
}

// --- PROCESS USER UTTERANCE ---
async function handleFinalUserUtterance(transcript) {
  document.getElementById('transcript-text').textContent = `Aaji: "${transcript}"`;
  await sendCheckInResponse({
    session_id: appState.currentSession?.session_id || 'sess_default',
    parent_id: PARENT_ID,
    medicine_id: appState.currentSession?.medicine?.id || 'med_bp_001',
    user_transcript: transcript,
    is_silence: false
  });
}

function handleBackupButton(value) {
  document.getElementById('transcript-text').textContent = `Tapped Button: ${value}`;
  sendCheckInResponse({
    session_id: appState.currentSession?.session_id || 'sess_default',
    parent_id: PARENT_ID,
    medicine_id: appState.currentSession?.medicine?.id || 'med_bp_001',
    user_transcript: value === 'TAKEN' ? 'Haan, goli le li' : 'Nahi li',
    is_backup_button: true,
    backup_button_value: value
  });
}

async function sendCheckInResponse(payload) {
  try {
    const res = await fetch(`${API_BASE}/api/checkin/respond`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload)
    });
    if (!res.ok) throw new Error("Failed to process check-in response");

    const data = await res.json();
    handleServerResponse(data);
  } catch (err) {
    console.error("Error sending response:", err);
    document.getElementById('transcript-text').textContent = "Error connecting to server. Please try again.";
  }
}

// Render Server Feedback
function handleServerResponse(data) {
  // 1. Spoken audio response
  speakText(data.spoken_response);

  // 2. Update Question Box with Agent Response
  const qEl = document.getElementById('current-question-text');
  if (qEl) {
    qEl.textContent = `"${data.spoken_response}"`;
  }

  // 3. Handle Confirmed TAKEN
  const overlay = document.getElementById('dose-taken-overlay');
  const emergencyBanner = document.getElementById('emergency-banner');

  if (data.dose_status === 'TAKEN') {
    playChime('success');
    overlay.classList.remove('hidden');
    emergencyBanner.classList.add('hidden');
    document.getElementById('dose-taken-title').textContent = `${data.medicine_name} Record Confirmed!`;
    document.getElementById('dose-taken-desc').textContent = data.spoken_response;
    document.getElementById('next-med-remaining').textContent = data.remaining_pills;
  } else if (data.is_emergency) {
    playChime('alert');
    emergencyBanner.classList.remove('hidden');
    overlay.classList.add('hidden');
    document.getElementById('emergency-guidance-text').textContent = data.emergency_guidance || "Emergency alert triggered. Please call 108 or your doctor.";
  } else {
    overlay.classList.add('hidden');
    emergencyBanner.classList.add('hidden');
  }

  // 4. Low inventory alert banner
  if (data.low_inventory_alert) {
    alert(`Low Pill Warning: Only ${data.remaining_pills} pills remaining of ${data.medicine_name}. Caregiver alert generated.`);
  }

  // Reload Caregiver and CogniCore data in background
  loadCaregiverDashboard();
  loadCogniCoreMemory();
}

// --- CAREGIVER DASHBOARD DATA ---
async function loadCaregiverDashboard() {
  try {
    // 1. Summary Stats
    const sumRes = await fetch(`${API_BASE}/api/dashboard/summary/${PARENT_ID}`);
    if (sumRes.ok) {
      const summary = await sumRes.json();
      document.getElementById('stat-adherence-pct').textContent = `${summary.today_adherence_percent}%`;
      document.getElementById('stat-adherence-bar').style.width = `${summary.today_adherence_percent}%`;
      document.getElementById('stat-doses-count').textContent = `${summary.taken_today} / ${summary.total_scheduled_today} taken`;
      document.getElementById('stat-missed-count').textContent = summary.missed_today;
      document.getElementById('stat-symptoms-count').textContent = summary.reported_symptoms_count;
      document.getElementById('stat-low-stock-count').textContent = `${summary.low_stock_medicines_count} Meds`;
    }

    // 2. Medicines List
    const medRes = await fetch(`${API_BASE}/api/medicines/parent/${PARENT_ID}`);
    if (medRes.ok) {
      const meds = await medRes.json();
      renderCaregiverMedicines(meds);
    }

    // 3. 7-Day History
    const histRes = await fetch(`${API_BASE}/api/dashboard/history/${PARENT_ID}`);
    if (histRes.ok) {
      const history = await histRes.json();
      renderAdherenceTable(history);
    }

    // 4. Alerts List
    const alertRes = await fetch(`${API_BASE}/api/alerts/parent/${PARENT_ID}`);
    if (alertRes.ok) {
      const alerts = await alertRes.json();
      renderCaregiverAlerts(alerts);
    }
  } catch (e) {
    console.error("Error loading caregiver dashboard:", e);
  }
}

function renderCaregiverMedicines(meds) {
  const container = document.getElementById('caregiver-medicines-list');
  if (!container) return;

  container.innerHTML = meds.map(m => {
    const isLow = m.remaining_pills <= m.refill_threshold;
    return `
      <div class="p-4 rounded-2xl border ${isLow ? 'bg-amber-50/50 border-amber-300' : 'bg-slate-50 border-slate-200'} flex items-center justify-between">
        <div>
          <div class="flex items-center space-x-2">
            <h4 class="font-bold text-base text-slate-900">${m.name}</h4>
            <span class="bg-slate-200 text-slate-800 text-xs font-semibold px-2 py-0.5 rounded-md">${m.prescribed_dose}</span>
            <span class="text-xs font-medium text-slate-500">• ${m.schedule_time_of_day} (${m.exact_scheduled_time})</span>
          </div>
          <p class="text-xs text-slate-500 mt-1 font-medium">${m.instructions || 'Take with water'}</p>
        </div>
        <div class="flex items-center space-x-4">
          <div class="text-right">
            <span class="text-sm font-extrabold ${isLow ? 'text-amber-700' : 'text-slate-900'}">${m.remaining_pills} pills</span>
            <p class="text-[11px] ${isLow ? 'text-amber-600 font-bold' : 'text-slate-400'}">${isLow ? '⚠️ Low Inventory' : 'In Stock'}</p>
          </div>
          <button onclick="refillMedicine('${m.id}')" class="text-xs font-bold bg-white hover:bg-slate-100 text-slate-700 px-3 py-1.5 rounded-lg border border-slate-300 shadow-sm transition">
            + Refill (30)
          </button>
        </div>
      </div>
    `;
  }).join('');
}

function renderAdherenceTable(history) {
  const tbody = document.getElementById('adherence-table-body');
  if (!tbody) return;

  tbody.innerHTML = history.slice(0, 10).map(h => {
    let badgeClass = 'bg-emerald-100 text-emerald-800';
    if (h.status === 'NOT_TAKEN' || h.status === 'NO_RESPONSE') badgeClass = 'bg-rose-100 text-rose-800';
    if (h.status === 'UNSURE' || h.status === 'WILL_TAKE_LATER') badgeClass = 'bg-amber-100 text-amber-800';

    const symptomsText = h.symptoms && h.symptoms.length > 0 ? `⚠️ ${h.symptoms.join(', ')}` : (h.notes || '—');

    return `
      <tr class="hover:bg-slate-50/70 transition">
        <td class="py-3 px-3 font-semibold text-slate-900">${h.date}</td>
        <td class="py-3 px-3 font-bold text-slate-800">${h.medicine_name}</td>
        <td class="py-3 px-3 text-slate-600">${h.prescribed_dose}</td>
        <td class="py-3 px-3 text-slate-500">${h.scheduled_time}</td>
        <td class="py-3 px-3 text-slate-700 font-medium">${h.actual_confirmation_time || '—'}</td>
        <td class="py-3 px-3">
          <span class="text-[11px] font-bold px-2 py-0.5 rounded-full ${badgeClass}">${h.status}</span>
        </td>
        <td class="py-3 px-3 text-xs text-slate-600">${symptomsText}</td>
      </tr>
    `;
  }).join('');
}

function renderCaregiverAlerts(alerts) {
  const container = document.getElementById('caregiver-alerts-list');
  const badge = document.getElementById('alerts-count-badge');
  if (badge) badge.textContent = `${alerts.length} Alerts`;
  if (!container) return;

  if (alerts.length === 0) {
    container.innerHTML = `<p class="text-sm text-slate-500 italic p-3">No active alerts. All doses in healthy status.</p>`;
    return;
  }

  container.innerHTML = alerts.map(a => {
    const isHigh = a.severity === 'HIGH';
    return `
      <div class="p-4 rounded-2xl border ${isHigh ? 'bg-red-50/70 border-red-300' : 'bg-amber-50/60 border-amber-200'} flex items-start justify-between">
        <div class="flex items-start space-x-3">
          <div class="p-2 rounded-xl ${isHigh ? 'bg-red-100 text-red-700' : 'bg-amber-100 text-amber-700'} font-bold">
            ${isHigh ? '🚨' : '⚠️'}
          </div>
          <div>
            <h4 class="font-bold text-sm text-slate-900">${a.title}</h4>
            <p class="text-xs text-slate-600 mt-0.5 leading-relaxed">${a.message}</p>
            <span class="text-[11px] text-slate-400 font-medium mt-1 inline-block">${a.timestamp.replace('T', ' ').slice(0, 16)}</span>
          </div>
        </div>
        ${!a.acknowledged ? `
          <button onclick="acknowledgeAlert('${a.id}')" class="text-xs font-semibold bg-white text-slate-700 hover:bg-slate-100 px-3 py-1 rounded-lg border border-slate-300 shadow-sm transition">
            Acknowledge
          </button>
        ` : `
          <span class="text-xs text-emerald-700 font-bold bg-emerald-50 px-2.5 py-1 rounded-md">Acknowledged</span>
        `}
      </div>
    `;
  }).join('');
}

async function refillMedicine(medicineId) {
  try {
    const res = await fetch(`${API_BASE}/api/medicines/${medicineId}/refill?added_pills=30`, { method: 'PUT' });
    if (res.ok) {
      alert("Refilled 30 pills successfully.");
      loadCaregiverDashboard();
      loadParentCheckIn();
    }
  } catch (e) {
    console.error("Refill error:", e);
  }
}

async function acknowledgeAlert(alertId) {
  try {
    await fetch(`${API_BASE}/api/alerts/${alertId}/acknowledge`, { method: 'POST' });
    loadCaregiverDashboard();
  } catch (e) {
    console.error("Ack error:", e);
  }
}

function triggerRemoteCheckIn() {
  switchView('parent');
  toggleVoiceCheckIn();
}

// --- COGNICORE LIVE MEMORY INSPECTION ---
async function loadCogniCoreMemory() {
  try {
    const res = await fetch(`${API_BASE}/api/dashboard/cognicore/${PARENT_ID}`);
    if (!res.ok) return;

    const data = await res.json();

    // Raw prompt brief
    document.getElementById('cognicore-brief-raw').textContent = data.formatted_prompt_brief;

    // Confirmed facts
    const factsList = document.getElementById('cognicore-facts-list');
    const facts = (data.semantic_facts || []).filter(f => f.fact_type === 'CONFIRMED_FACT');
    factsList.innerHTML = facts.length > 0
      ? facts.slice(0, 5).map(f => `<li class="p-2 bg-emerald-50/50 rounded-lg border border-emerald-100">• ${f.content}</li>`).join('')
      : `<li class="text-slate-400 italic">No confirmed facts recorded yet.</li>`;

    // Uncertain statements
    const uncertainList = document.getElementById('cognicore-uncertain-list');
    const uncertain = (data.semantic_facts || []).filter(f => f.fact_type === 'UNCERTAIN');
    uncertainList.innerHTML = uncertain.length > 0
      ? uncertain.slice(0, 5).map(u => `<li class="p-2 bg-amber-50/50 rounded-lg border border-amber-100">• ${u.content}</li>`).join('')
      : `<li class="text-slate-400 italic">No ambiguous statements.</li>`;

    // Inferred info
    const inferredList = document.getElementById('cognicore-inferred-list');
    const inferred = (data.semantic_facts || []).filter(f => f.fact_type === 'INFERRED');
    inferredList.innerHTML = inferred.length > 0
      ? inferred.slice(0, 5).map(i => `<li class="p-2 bg-purple-50/50 rounded-lg border border-purple-100">• ${i.content}</li>`).join('')
      : `<li class="text-slate-400 italic">No inferred observations.</li>`;

    // Episodic memories
    const episodesList = document.getElementById('cognicore-episodes-list');
    episodesList.innerHTML = (data.recent_episodes || []).slice(0, 6).map(ep => `
      <div class="p-4 bg-slate-50 rounded-2xl border border-slate-200">
        <div class="flex items-center justify-between text-xs text-slate-500 mb-1">
          <span class="font-bold text-slate-800">${ep.medicine_name} (${ep.prescribed_dose})</span>
          <span>${ep.timestamp.replace('T', ' ').slice(0, 16)}</span>
        </div>
        <p class="text-xs font-semibold text-slate-700">Dose Status: <strong class="${ep.dose_status === 'TAKEN' ? 'text-emerald-700' : 'text-rose-700'}">${ep.dose_status}</strong></p>
        <p class="text-xs text-slate-600 mt-1 italic">"${ep.raw_user_transcript || '(No transcript)'}"</p>
        ${ep.symptoms && ep.symptoms.length > 0 ? `<p class="text-xs text-rose-600 font-bold mt-1">Reported Symptoms: ${ep.symptoms.join(', ')}</p>` : ''}
        ${ep.reflection_note ? `<p class="text-[11px] text-purple-700 font-medium mt-1 bg-purple-50 p-1.5 rounded">CogniCore Reflection: ${ep.reflection_note}</p>` : ''}
      </div>
    `).join('');
  } catch (e) {
    console.error("CogniCore inspector error:", e);
  }
}

// --- WHATSAPP PREVIEW MODAL ---
async function openWhatsAppModal() {
  const modal = document.getElementById('whatsapp-modal');
  const body = document.getElementById('whatsapp-messages-body');
  modal.classList.remove('hidden');

  try {
    const res = await fetch(`${API_BASE}/api/whatsapp/preview/${PARENT_ID}`);
    if (res.ok) {
      const previews = await res.json();
      body.innerHTML = previews.map(p => `
        <div class="bg-white rounded-2xl p-3.5 shadow-sm border border-slate-200 text-xs text-slate-800 whitespace-pre-wrap leading-relaxed max-w-[90%] ml-auto rounded-tr-none">
          ${p.message_text.replace(/\*(.*?)\*/g, '<strong>$1</strong>').replace(/_(.*?)_/g, '<em>$1</em>')}
          <div class="text-[10px] text-slate-400 text-right mt-1.5 flex items-center justify-end space-x-1">
            <span>${p.timestamp}</span>
            <span class="text-blue-500 font-bold">✓✓</span>
          </div>
        </div>
      `).join('');
    }
  } catch (e) {
    console.error("WhatsApp preview error:", e);
  }
  if (window.lucide) lucide.createIcons();
}

function closeWhatsAppModal() {
  document.getElementById('whatsapp-modal').classList.add('hidden');
}
