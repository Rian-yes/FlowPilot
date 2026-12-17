# FlowPilot: Autonomous Web State Observer & Unified Notification Gateway

FlowPilot is an autonomous web monitoring, differential alerting, and smart form-autofill platform. It combines an adaptive HTTP-first + Playwright scraper, a structured DOM extraction & line-diff pipeline, a multi-channel push gateway (`ntfy.sh`, Discord, Telegram, Webhooks), a multi-document PDF Persona Vault, and a Manifest V3 Chrome/Edge Companion Extension.

---

## 1. System Architecture

```text
+-------------------------------------------------------------------+
|  Client Side (Chrome/Edge Extension + Web Dashboard / Vercel)     |
|  - In-Tab Visual Element Picker (Target / Ignore / Pre-Click)     |
|  - One-Click Tab Cookie & localStorage Sync                       |
|  - Universal Form Autofill (Standard + Custom Fields)             |
+---------------------------------+---------------------------------+
                                  | REST API (/api/v1)
                                  v
+-------------------------------------------------------------------+
|  FlowPilot FastAPI Backend (run.py / start.bat)                   |
|  - APScheduler Background Polling & Target Management             |
|  - Adaptive PageScraper (HTTP-first -> Auto-Escalate Playwright)  |
|  - WatchPipeline (Subtractive Filters, difflib Diff, Conditions)  |
|  - PDFProfileExtractor (Multi-Doc Merge & Conflict Detection)     |
|  - SQLite Persistence (Targets, Snapshots, DiffEvents, Profiles)  |
+---------------------------------+---------------------------------+
                                  | Triggered on Verified Change
                                  v
+-------------------------------------------------------------------+
|  Unified Notification Gateway (NotificationDispatcher)            |
|  -> ntfy.sh (Android/iOS Push)  -> Telegram Bot                   |
|  -> Discord Webhooks            -> Generic JSON Webhooks          |
+-------------------------------------------------------------------+
```

---

## 2. Key Implemented Features

* **Live Multi-Mode Element Picker & Watch Pipeline:**
  * Point-and-click selection for **Target (`🎯`)**, **Ignore/Strip (`🚫` subtractive selectors)**, and **Pre-Check Click (`👆`)** elements.
  * Supports **Number / Badge** tracking (digits/prices), **Text / Element** line-by-line `difflib` diffing (**Only New / Added Lines** or **Full Before/After**), and optional **AI Vision** extraction.
  * **Trigger Conditions:** Keyword include/exclude filters (`contains_text`, `exclude_text`) and numeric thresholds (`increased`, `decreased`, `below`, `above`).
* **Session Vault & Chrome Extension Sync:**
  * Capture authenticated cookies and `localStorage` from any already-logged-in tab via the Chrome Extension or via the headed browser recorder (with auto-login detection and an in-browser **Save & Stop** button).
  * Rename, verify with live screenshots, or delete sessions from the UI.
* **Multi-Document Persona Vault & Universal Form Autofill:**
  * Drag-and-drop batch PDF upload (`Resumes`, `Marksheets`, `IDs`) with automatic `Label: Value` parsing, canonical alias normalization (`DOB` ↔ `date_of_birth`), and an interactive **Resolve Document Field Conflicts** dialog.
  * Structured Persona Editor with **`+ Add Custom Field`** (e.g., `ABC ID`, `Driver's License`, `CGPA`) matched by both the backend `FormMatcher` and the client-side widget/extension.
* **Real-Time Dashboard & Multi-Channel Alerts:**
  * Live backend connection watchdog, automatic refresh of `Last check` timestamps and `State Diff & Alerts`, and editable notification channel settings persisted to `backend/.env`.

---

## 3. Project Structure

```text
FlowPilot/
├── backend/
│   ├── app/
│   │   ├── api/v1/              # FastAPI routers (targets, scraper, events, forms, profiles, sessions)
│   │   ├── core/scheduler.py    # APScheduler periodic checks & pipeline orchestration
│   │   ├── crawler/             # HeadlessRunner, PageScraper, SessionManager, AuthRecorder
│   │   ├── extractor/           # WatchPipeline, TraditionalExtractor, VisionAgent
│   │   ├── forms/               # FormInspector, FormMatcher, FormAutofiller, PDFProfileExtractor
│   │   ├── notifications/       # ntfy.sh, Discord, Telegram, and Webhook dispatcher
│   │   ├── state/               # SQLAlchemy models, async SQLite DB, DiffEngine
│   │   ├── config.py            # Environment-backed settings
│   │   └── main.py              # FastAPI app & static SPA mount
│   └── tests/                   # Pytest unit & integration suite
├── frontend/
│   ├── index.html               # Single-page dashboard (Vercel-ready)
│   ├── enterprise-job-application.html
│   ├── package.json             # Build script injecting FLOWPILOT_BACKEND_URL
│   ├── vercel.json              # Vercel static deployment config
│   └── static/
│       ├── env-config.js        # Runtime API base URL config
│       └── flowpilot-fill.js    # In-page floating autofill widget
├── extension/                   # Manifest V3 Chrome/Edge Companion Extension
│   ├── manifest.json
│   ├── background.js
│   ├── picker.js
│   ├── popup.html
│   └── popup.js
├── .env.example                 # Environment variable template
├── LICENSE                      # MIT License
├── requirements.txt
├── run.py                       # Unified launcher
├── start.bat                    # One-click Windows launcher
└── start.ps1
```

---

## 4. Quick Start (Local Unified Server)

### Prerequisites
* Python 3.11+
* Chromium browser (`playwright install chromium`)

### Setup & Launch
1. Create a virtual environment and install dependencies:
   ```bash
   python -m venv .venv
   # Windows:
   .venv\Scripts\activate
   pip install -r requirements.txt
   playwright install chromium
   ```
2. Copy `.env.example` to `backend/.env` and configure optional notification/AI keys (`NTFY_DEFAULT_TOPIC`, `GEMINI_API_KEY`, etc.).
3. Launch the app:
   * **Windows One-Click:** Double-click `start.bat`
   * **Cross-Platform CLI:**
     ```bash
     python run.py
     ```
   * Dashboard: `http://127.0.0.1:8080/`
   * Swagger API Docs: `http://127.0.0.1:8080/docs`

---

## 5. Chrome / Edge Companion Extension

1. Open `chrome://extensions` (or `edge://extensions`).
2. Enable **Developer mode**.
3. Click **Load unpacked** and select the `extension/` folder.
4. Set the **Backend URL** (default `http://127.0.0.1:8080` or your tunnel/VPS URL) and click **Connect**.

---

## 6. Deploying the Frontend on Vercel

1. Import the repository into Vercel and set **Root Directory** to `frontend`.
2. Add Environment Variable:
   ```text
   FLOWPILOT_BACKEND_URL=https://your-backend-tunnel-or-vps.example.com
   ```
3. Deploy. (The backend runs continuously via `run.py` on a VPS, Railway/Render/Fly.io, or locally exposed with `cloudflared`.)

---

## 7. Running Tests

From the project root:
```powershell
$env:PYTHONPATH="backend"; .venv\Scripts\python.exe -m pytest backend/tests -v
```
*(On Linux/macOS: `PYTHONPATH=backend .venv/bin/python -m pytest backend/tests -v`)*

---

## License

Licensed under the [MIT License](LICENSE).
