# FlowPilot Form Autofill & Companion Extension Upgrades

This document summarizes the **Phase 1** and **Phase 2** upgrades implemented across the FlowPilot backend (`backend/app/forms/`, `backend/app/api/v1/`), floating widget (`frontend/static/flowpilot-fill.js`), and Manifest V3 Chrome/Edge extension (`extension/`).

---

## Phase 1: Universal Matching & Framework-Safe Form Filling

### 1. Multi-Signal Scoring + Hungarian Assignment
* **Files:** `backend/app/forms/matcher.py`, `extension/filler.js`
* **Abbreviation Expansion:** Normalizes shorthand field names (`dob` → `date of birth`, `cgpa` → `cumulative grade point average`, `fname`/`lname`, `tel`/`ph`, `addr`, `org`, `dl`, `exp`) prior to matching.
* **Fuzzy Similarity Scoring:** Uses `difflib.SequenceMatcher` (backend) and Dice bigram similarity (extension) to match rephrased or slightly different labels.
* **Global 1-to-1 Hungarian (Kuhn-Munkres) Assignment:** Solves maximum-weight bipartite matching across all fields and profile keys so similar inputs (e.g., `First Name` vs `Full Name`) do not collide.
* **Input-Type Compatibility Guards:** Prevents `type="email"`, `type="tel"`, and `type="password"` fields from matching unrelated keys (like `full_name`).

### 2. Universal Input & Widget Fillers
* **Files:** `backend/app/forms/inspector.py`, `backend/app/forms/autofiller.py`, `extension/filler.js`, `frontend/static/flowpilot-fill.js`
* **React / Vue / Angular-Safe Native Setter:** Uses `Object.getOwnPropertyDescriptor(proto, "value").set` and dispatches `input`, `change`, and `blur` events so controlled SPA inputs register updates.
* **Date Normalization (`<input type="date">`):** Converts human-readable dates (e.g., `"14 Dec, 2005"`, `"14/12/2005"`) into ISO `YYYY-MM-DD`.
* **ARIA & Google Forms Support:** Detects and fills `[role="textbox"]`, `[role="combobox"]`, `[contenteditable="true"]`, and `[role="radiogroup"]`, resolving question headings from `[role="listitem"] [role="heading"]`.
* **Radio & Select Option Resolution:** Matches radio buttons by `value` or label text and `<select>` options via exact or fuzzy substring matching.

---

## Phase 2: Learned Field Mappings & Resume Auto-Attach

### 1. Domain-Level "Teach / Map Missed Field"
* **Database Model:** `LearnedFieldMapping` (`id`, `domain`, `selector`, `profile_key`, `field_label`, `created_at`) in `backend/app/state/models.py`.
* **API Endpoints (`backend/app/api/v1/forms.py`):**
  * `GET /api/v1/forms/mappings?domain=<hostname>` — Fetch learned mappings for a domain.
  * `POST /api/v1/forms/mappings` — Save or update a `(domain, selector) -> profile_key` mapping.
  * `DELETE /api/v1/forms/mappings/{mapping_id}` — Remove a learned mapping.
* **Chrome Extension UI (`extension/mapper.js`, `extension/popup.html`, `extension/popup.js`, `extension/background.js`):**
  * Click **🎯 Teach / Map Missed Field** in the **⚡ Autofill** tab, click any form input on the live page, choose the target persona key, and click **Save Mapping**.
  * Subsequent autofills on that domain apply learned mappings first with top priority.

### 2. Automatic Resume PDF Attachment (`<input type="file">`)
* **Backend Storage & Endpoint (`backend/app/api/v1/profiles.py`):**
  * Uploading a PDF via `POST /api/v1/profiles/upload-pdf` persists the raw PDF at `backend/storage/resumes/profile_<id>.pdf`.
  * `GET /api/v1/profiles/{profile_id}/resume.pdf` serves the stored PDF.
* **Client-Side Attachment (`extension/popup.js`, `extension/filler.js`):**
  * When autofilling a page containing an `<input type="file">` (matching resume/CV/PDF or single file input), the extension reconstructs a `File` via `DataTransfer` and attaches `resume.pdf` automatically.
