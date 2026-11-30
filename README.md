---
title: Dawai Saathi
emoji: 💊
colorFrom: red
colorTo: yellow
sdk: docker
app_port: 8000
pinned: false
---

# Dawai Saathi

## Quick start (no keys needed)

```bash
docker compose up --build
```

Open **http://localhost:8000** and click **Try the parent demo** (or caregiver demo). It runs with no secret keys:
a local SQLite database, demo family data, and the browser's built-in voice.

Optional keys (copy `.env.example` to `.env`): `SARVAM_API_KEY` (understanding + natural Indian voice),
`SUPABASE_DB_URL` (Postgres), `WHATSAPP_TOKEN` + `WHATSAPP_PHONE_ID` (direct WhatsApp alerts to the caregiver).
Talking uses **Wispr Flow**: hold your Flow shortcut on the page and speak.

Dawai Saathi gives parents a large, voice-first check-in and gives caregivers a shared view of medicines, symptoms, stock and alerts. The responsive web app and dedicated Android and iOS app use the same accounts and records.

## Run the demo

Python 3.11 or newer is recommended. Install the dependencies in a virtual environment.

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python main.py
```

Open http://127.0.0.1:8000. Choose **Try the Aaji demo**, then **Caregiver demo**. Each launch creates an isolated sample household with historical check-ins, 12 BP tablets and 4 Sugar tablets. Open **Account**, then **Demo logins for another device** to get the matching parent credentials. Use **Parent demo** in the header to switch roles within that household on one browser.

On a phone, sign in with the generated parent credentials to see the exact same household. Choose **Request check-in** beside BP tablet in the caregiver dashboard. The parent can then tap the green microphone button. Aaji's greeting recalls dizziness from a previous check-in, and the caregiver dashboard updates after the answer. The [demo script](docs/DEMO_SCRIPT.md) has a walkthrough.

## Android and iOS

Install Node.js 20.19 or newer. Run the following from the [mobile](mobile) directory.

```sh
npm ci
npm run android
# Run on macOS with Xcode for iOS:
npm run ios
```

Use an Expo development build for native speech and Sarvam playback. Rebuild older development clients after installing the audio dependency. Android local compilation requires Android Studio and an emulator or device. Local iOS compilation requires macOS and Xcode. An EAS development build can be created using the included [build profiles](mobile/eas.json) and connected to the Metro server with `npm start`.

- Android Emulator defaults to `http://10.0.2.2:8000` and the iOS Simulator defaults to `http://127.0.0.1:8000`. Use a debug build for local HTTP.
- For physical devices and distribution, set `EXPO_PUBLIC_API_URL` to the shared HTTPS backend before building. The [mobile environment example](mobile/.env.example) lists the public build variables.
- For remote push, create an EAS project, set `EXPO_PUBLIC_EAS_PROJECT_ID`, provision FCM and APNs using Expo, and provide the Android Google services file using `DAWAI_GOOGLE_SERVICES_FILE`. Enable notifications in the app. Push messages contain generic text and link back to the signed-in app. [Expo push setup](https://docs.expo.dev/push-notifications/push-notifications-setup/)
- Android and iOS schedule local reminders through the operating system. The app synchronizes the next 14 days of reminders, up to 60 pending notifications, when the parent opens it and when the schedule changes. Reminders use India time. Refresh the parent app after a caregiver makes changes so the device updates its local schedule.

## How it fits together

`mermaid
flowchart LR
    Browser[Responsive web]
    Native[Expo Android and iOS]
    API[Authenticated FastAPI API]
    SQL[(Supabase Postgres or local SQLite)]
    Memory[CogniCore episodic recall]
    Rules[Conversation rules]
    Push[Expo push]
    Browser --> API
    Native --> API
    API --> SQL
    API --> Rules
    Rules --> Memory
    SQL --> Memory
    API --> Push
```

- **Identity:** The browser uses an HTTP-only, same-site session cookie. The mobile app stores its bearer token in SecureStore. Both use the same 30-day server-side sessions. Caregivers create households and invite a parent or another caregiver with a one-use, 24-hour code.
- **Records:** Supabase Postgres stores exact prescriptions, schedule snapshots, check-in turns and alerts when configured. Local development defaults to SQLite. A parent's account can only access its own household. Caregivers must verify prescriptions before saving. Changes to prescription details or timing apply tomorrow, and inventory edits apply immediately.
- **Memory:** Each check-in turn is stored with parent-scoped CogniCore episodic metadata in the same database transaction as its dose record. CogniCore 0.11.0 rebuilds its retrieval index from those durable records and retrieves up to three relevant check-ins before composing a prompt. Reports, explicit confirmations and uncertain inputs retain distinct certainty labels.
- **Recording:** Tap the green check-in button to focus the Wispr Flow answer field. Use your installed Flow desktop shortcut, the Flow keyboard on iPhone, or the Flow Bubble on Android to record. Review the transcript and send it. The separate **Use device microphone** control uses system speech recognition. [Wispr Flow dictation setup](https://docs.wisprflow.ai/articles/6409258247-starting-your-first-dictation)
- **Playback:** Set `SARVAM_API_KEY` on the backend to use Sarvam Bulbul for Marathi, Hindi, Hinglish and English prompts. Sarvam receives the generated prompt text for synthesis. Clients receive only the audio and fall back to device speech if Sarvam is unavailable. [Sarvam text-to-speech API](https://docs.sarvam.ai/api-reference/text-to-speech/convert)
- **Safety:** The rules engine requires explicit confirmation before changing dose status to Taken or decrementing inventory. Retried turns and repeated confirmations are protected by database transactions. Two silence attempts raise an alert. Urgent symptom reports produce caregiver alerts and display India's 112 emergency number. WhatsApp messages are previews. [India Emergency Response Support System](https://www.mha.gov.in/emergency-response-support-system-erss)
- **Browser notifications:** Notifications are opt-in and depend on an open app tab and browser support. Mobile devices can receive remote caregiver alerts and check-in requests when the deployed push configuration is active.

Open `/docs` on the running host for the authenticated API contract. The earlier prototype remains accessible through `python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8001` for its local demo and compatibility tests. Its sample data and endpoints are separate from the authenticated runtime. Deploy only `dawai.server:app`.

## Public deployment

Run the API behind an HTTPS reverse proxy. Use the same HTTPS origin for web access and the Expo API base URL. The Docker image runs as an unprivileged user. Supply server-side configuration through the host's environment or Docker's `--env-file`.

```sh
docker build -t dawai-saathi .
docker volume create dawai-data
docker run --rm -p 127.0.0.1:8000:8000 \
  --mount source=dawai-data,target=/data \
  -e DAWAI_ORIGIN=https://your-domain.example \
  dawai-saathi
```

| Environment variable | Purpose |
| --- | --- |
| `DAWAI_DB` | File path for persistent SQLite. The container uses `/data/dawai.sqlite3`. |
| `SUPABASE_DB_URL` | Supabase Postgres connection string. Use the Session pooler on IPv4-only hosts. TLS defaults to required. |
| `SARVAM_API_KEY` | Server-only key for Sarvam Bulbul speech playback. |
| `DAWAI_ORIGIN` | Canonical HTTPS web origin with no trailing slash. |
| `DAWAI_SECURE_COOKIE` | Defaults to `1`. The loopback launcher sets `0` for local HTTP. |
| `DAWAI_DEMO` | Set to `1` to offer sample sign-ins. The ASGI app defaults to `0`. |
| `DAWAI_PUSH` | Set to `1` to start the Expo notification queue worker. |
| `EXPO_ACCESS_TOKEN` | Server-only token if enhanced Expo push security is enabled. |
| `DAWAI_DISABLE_COGNICORE` | Set to `1` to exercise the SQLite-only recall fallback. |

Get the connection string in Supabase under **Connect → Session pooler**. Use its database password and keep the string on the backend. At startup the API creates the private `dawai_private` schema, which stays behind the FastAPI authorization layer. Leave it out of the Data API's exposed schemas. Existing SQLite records stay in their original file when the active database changes. The local launcher reads the project-root `.env`. Check `/api/health` for the selected database, memory and speech providers. [Supabase connection options](https://supabase.com/docs/guides/database/connecting-to-postgres)

Use Supabase database backups for cloud data, or SQLite's backup API for local deployments. Public hosting and app-store distribution require their respective accounts and credentials.

## Verification and submission

```sh
python -m pip install pytest
python -m pytest -q tests/test_shared_api.py
cd mobile
npm run export
```

The API suite covers both authentication methods, isolation, caregiver-to-parent check-ins, CogniCore recall, multilingual parsing, inventory replay, and escalation. Expo export checks the Android and iOS bundles. Use physical devices to verify microphone recognition at the chosen locale and end-to-end FCM/APNs delivery before release.

See the [pitch deck PDF](output/pdf/dawai-saathi-pitch.pdf) and [three-minute demo script](docs/DEMO_SCRIPT.md).
