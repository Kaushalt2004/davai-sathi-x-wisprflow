# Dawai Saathi — Architecture & Technical Design Specification

> **Voice first. Memory always. Safety above everything.**  
> Scaler × Wispr Flow Hackathon Production MVP

---

> This document describes the earlier local compatibility prototype. The [README](../README.md#how-it-fits-together) documents the authenticated web and Expo application, the shared database and CogniCore recall used by both clients, and the supported deployment path.

## 1. Executive Summary

**Dawai Saathi** is an intelligent, multilingual, voice-first medicine companion designed specifically for elderly Indian parents (60+) who manage multiple daily medications, and their adult children living in different cities.

Unlike generic reminder apps that rely on small text and push notifications, Dawai Saathi provides:
1. **Natural Multilingual Voice Interaction**: Elderly users speak naturally in Marathi, Hindi, Hinglish, or English without navigating complex mobile menus.
2. **CogniCore Cognitive Memory Layer**: Cross-session persistent memory that remembers yesterday's symptoms (e.g., dizziness after taking BP tablets) and weaves them into today's conversation like a caring family member.
3. **Safety-First Clinical Guardrails**: Strict prohibition against AI prescribing or altering dosages, deterministic emergency triage for serious symptoms (e.g., chest pain triggers immediate caregiver alerts and 108 emergency guidance), and guaranteed idempotency on inventory decrements.
4. **Shared Omnichannel Experience**: A unified backend serving both a responsive web application and dedicated iOS/Android mobile apps connected to a synchronized SQLite database.

---

## 2. End-to-End System Architecture

```mermaid
flowchart TD
    subgraph Clients["Frontend Clients"]
        Web["Responsive Web App\n(Parent View + Caregiver Dashboard)"]
        Mobile["Mobile App (Expo / React Native)\n(Android & iOS)"]
    end

    subgraph API["Shared FastAPI Backend (:8000)"]
        RouterCheckin["/api/checkin\n(Initiate, Respond, Voice)"]
        RouterDashboard["/api/dashboard\n(Adherence, 7-Day History, Memory)"]
        RouterMedicines["/api/medicines\n(Prescriptions, Inventory, Refills)"]
        RouterAlerts["/api/alerts & /api/whatsapp\n(Emergency, Missed Doses, Previews)"]
    end

    subgraph CogniCore["CogniCore Cognitive Memory Layer"]
        CC_Adapter["CogniCoreMemoryAdapter\n(Native Client + High-Fidelity Local Engine)"]
        CC_Episodic["Episodic Memory Store\n(Check-in transcripts, outcomes, reflections)"]
        CC_Facts["Semantic Knowledge Graph\n(Confirmed Facts vs Uncertain vs Inferred)"]
        CC_Brief["Compact Context Brief Builder\n(Zero Cross-Parent Contamination)"]
    end

    subgraph AI["Conversation & Voice Engines"]
        VoiceProvider["Modular Voice Provider\n(Wispr Flow Adapter + Web Speech STT/TTS)"]
        ConvEngine["Conversation Engine\n(Multilingual intent & status extraction)"]
        SafetyTriage["Safety Guardrails\n(Emergency escalation, 108 routing, dose locks)"]
    end

    subgraph Storage["Shared SQLite Persistence"]
        DB[("davaisathi.db\nParents, Medicines, Adherence, Alerts, Episodes")]
    end

    Web --> RouterCheckin & RouterDashboard & RouterMedicines & RouterAlerts
    Mobile --> RouterCheckin & RouterDashboard & RouterMedicines & RouterAlerts

    RouterCheckin --> ConvEngine & VoiceProvider & SafetyTriage
    RouterCheckin --> CC_Adapter
    ConvEngine --> SafetyTriage

    CC_Adapter --> CC_Episodic & CC_Facts & CC_Brief
    CC_Adapter --> DB
    RouterDashboard --> DB
    RouterMedicines --> DB
    RouterAlerts --> DB
```

---

## 3. CogniCore Cognitive Memory Layer

CogniCore is the central cognitive infrastructure of Dawai Saathi, transforming an ordinary reminder app into a living, remembering family companion.

### Core Capabilities:
1. **Episodic Memory**: Logs every check-in with exact timestamps, spoken transcripts, agent responses, dose statuses, and reflective notes.
2. **Safety-Oriented Fact Separation**:
   - **Confirmed Facts**: Directly confirmed facts (e.g., *"Aaji took BP tablet 5mg at 8:15 AM"*).
   - **Uncertain Statements**: Ambiguous or unconfirmed claims (e.g., *"Aaji mentioned might take dose after bath"*).
   - **Inferred Information**: High-probability clinical observations (e.g., *"Aaji reported dizziness shortly after morning BP pill; possible orthostatic sensitivity"*).
3. **Dynamic Context Brief**: Instead of dumping large conversation transcripts into prompts, CogniCore synthesizes a compact context brief:
   ```text
   PARENT: Aaji
   LANGUAGE: Marathi
   RECENT SYMPTOM: dizziness (reported during BP tablet check-in)
   RECENT MISSED DOSE: None
   NEXT MEDICINE: BP tablet 5mg (8:00 AM)
   REMAINING PILLS: 12
   CONFIRMED FACTS:
     - Took BP tablet 5mg for 8:00 AM schedule.
     - Reported symptom: dizziness, chakkar during BP tablet check-in.
   INFERRED INFORMATION:
     - May experience post-BP dose lightheadedness or orthostatic sensitivity.
   ```
4. **Zero Cross-Parent Contamination**: All queries and memory retrievals are strictly partitioned by `parent_id`.

---

## 4. Voice Interaction & Fallback Pipeline

Dawai Saathi uses a modular voice provider architecture:

```mermaid
sequenceDiagram
    autonumber
    actor Aaji as Elderly Parent (Aaji)
    participant UI as Parent Interface (Web / Mobile)
    participant API as Dawai Saathi Backend
    participant CC as CogniCore Engine
    participant Voice as Voice Provider (Wispr / Browser)

    UI->>API: POST /api/checkin/initiate {parent_id: "aaji"}
    API->>CC: Retrieve last 3 episodes & recent symptoms
    CC-->>API: Symptom: Dizziness yesterday after BP tablet
    API-->>UI: Spoken greeting: "Namaskar Aaji, kal thoda chakkar aa raha tha..."
    UI->>Voice: Speak greeting (TTS, 0.82x rate, warm Indian tone)

    Aaji->>UI: Speaks: "BP chi goli ghetli, pan thoda chakkar yet ahe"
    UI->>Voice: Speech-to-Text transcription
    Voice-->>UI: Raw text transcript
    UI->>API: POST /api/checkin/respond {transcript, medicine_id}

    API->>API: Extract: status=TAKEN, symptoms=['dizziness']
    API->>API: Decrement inventory: 12 -> 11 pills (Idempotent)
    API->>CC: Store episode & derive new semantic facts
    API-->>UI: Spoken: "Theek ahe Aaji... Chakkar kadhipasun yet ahe?"
    UI->>Voice: Speak confirmation and follow-up question
    UI->>UI: Display large green tick confirmation card
```

---

## 5. Safety Guardrails & Clinical Protections

| Guardrail | Enforcement Mechanism |
|:---|:---|
| **No Medical Prescribing** | Hard-coded AI policy. AI can only record check-ins for caregiver-prescribed medications. |
| **No Dose Alterations** | Caregiver-entered medication names, dosages, and schedules are immutable by the AI. |
| **No Inferred Confirmations** | Dose status is marked `TAKEN` strictly when clearly confirmed. Unclear speech triggers `UNSURE` and displays large Haan/Nahi buttons. |
| **Silence Detection** | 10s wait → repeat question slowly → 10s wait → mark `NO_RESPONSE` → alert caregiver. |
| **Emergency Triage** | Detection of serious symptoms (*chest pain, breathlessness, fainting, falls*) immediately halts casual questions, gives spoken 108 emergency advice, and fires high-severity alerts. |
| **Inventory Idempotency** | Prevents multiple decrements for repeated voice acknowledgments or replayed web requests. |
