# FlowPilot • Project Visual Documentation & Architectural Report

> **System Overview:** FlowPilot is an autonomous web state observer, high-speed scraper gateway, and multi-channel notification engine powered by FastAPI, Scrapling, Playwright Chromium, and SQLite DiffEngine.

---

## 1. System Architecture & Information Topology

```mermaid
graph TD
    Client["User / Web Dashboard / API Client"] --> Router["FastAPI Router Gateway (:8080)"]
    
    subgraph "Core Execution Engines"
        Router --> ScraperEngine["Scrapling / Curl_cffi Engine<br/>(TLS Fingerprinting & Impersonation)"]
        Router --> BrowserEngine["Playwright Headless Chrome<br/>(2x Retina Visual Auditor)"]
        Router --> AutofillEngine["Heuristic Form Matcher<br/>(Deterministic Autofill Studio)"]
    end

    subgraph "Observation & Event Pipelines"
        Router --> Scheduler["APScheduler Target Observer"]
        Scheduler --> DiffEngine["Content & Structure Diff Engine"]
        DiffEngine --> SQLiteStore[("SQLite State Storage<br/>targets, snapshots, diff_events")]
        DiffEngine --> NotificationGateway["Multi-Channel Alert Gateway"]
    end

    subgraph "Notification Dispatch Channels"
        NotificationGateway --> Ntfy["ntfy.sh (Instant Mobile Push)"]
        NotificationGateway --> Discord["Discord Rich Embeds"]
        NotificationGateway --> Telegram["Telegram Bot Messages"]
        NotificationGateway --> Webhooks["Custom HTTP JSON Webhooks"]
    end
```

---

## 2. Visual Documentation & UI Showcase

Below are high-resolution 2x retina captures of all 5 core views and interactive presentation modes of FlowPilot.

### View 1: Instant Scraper & Comprehensive Data Extractor
Full-page web extraction with dual-mode execution (TLS fingerprinting HTTP vs. Headless Chrome), live response metrics, and 7-tab structured output.

![View 1: Instant Scraper Overview](screenshots/01_instant_scraper_overview.png)

#### Extracted Links & Topological Relationship Table
Searchable, interactive link categorization table classifying internal navigation links, external destinations, HTTP status codes, and anchor text.

![View 1: Extracted Links Table](screenshots/02_instant_scraper_links_table.png)

---

### View 2: Monitored Portals (Observer Engine) & Session Vault
Autonomous background polling dashboard showing active portal cards, execution intervals, last checked timestamps, on-demand manual triggers, and authenticated cookie vault profiles.

![View 2: Monitored Portals Observer](screenshots/03_monitored_portals_observer.png)

---

### View 3: State Diff Alerts & Multi-Channel Notification Gateway
Real-time differential state change feed highlighting detected additions, removals, and structural revisions, paired with direct diagnostic triggers for ntfy.sh, Discord, Telegram, and Webhook destinations.

![View 3: State Diff Alerts Gateway](screenshots/04_state_diff_alerts_gateway.png)

---

### View 4: Form Autofill Studio & Autonomous In-Page Assistant
Deterministic heuristic analyzer matching web forms against stored persona profiles (names, emails, credentials, companies) with 1-click dry-run simulation and visual before/after verification snapshots.

![View 4: Form Autofill Studio](screenshots/05_form_autofill_studio.png)

#### In-Page Floating Form Filler & Interactive Test Playground
A shadow-DOM isolated, zero-dependency in-page assistant (`flowpilot-fill.js`) that injects a glowing floating bubble (⚡) into any webpage. On click, it scans the DOM, matches inputs against pre-configured SQLite persona databases, and injects values using native property setters and synthetic events (compatible with React, Vue, Angular).

![In-Page Floating Autofill Playground](screenshots/10_inpage_floating_autofill_playground.png)

#### Big Enterprise Form (40+ Fields) Autofill Walkthrough
To demonstrate large-scale form filling capabilities, an enterprise requisition portal (`enterprise-job-application.html`) featuring 40 fields across 7 operational sections (Identity, Location, Experience, Education, Technical Stack, Online Profiles, Statements) was injected and filled:

1. **Unfilled State with Floating Assistant Badge (⚡):**
   The application page loads cleanly with the zero-dependency floating action badge hovering in the bottom-right viewport.
   ![Big Form Unfilled with Floating Badge](screenshots/11_big_form_unfilled_floating_badge.png)

2. **Assistant Popover with Real-Time DOM Inspection:**
   Clicking the ⚡ bubble displays the assistant popover, discovering all 40 DOM inputs, matching 38 candidate attributes (95% match rate), and displaying the active persona.
   ![Big Form Assistant Popover Open](screenshots/12_big_form_floating_popover_open.png)

3. **Completed Autofill Overview & Toast Confirmation:**
   Clicking "⚡ Auto-Fill Form Inputs" instantly injects the candidate's complete profile across all sections with emerald confirmation outlines and toast alerts.
   ![Big Form Autofill Completed Overview](screenshots/13_big_form_autofill_completed_overview.png)

4. **Section Close-Up: Professional Experience & Technical Stack:**
   Detailed view of Section 3 (Professional Experience) and Section 5 (Technical Stack, Databases, Cloud Orchestration) populated with full structured data.
   ![Big Form Professional Experience & Stack Close-up](screenshots/14_big_form_section_professional_and_stack.png)

5. **Section Close-Up: Executive Summary, Cover Letter & Submission:**
   Detailed view of Section 7 (Statements, Cover Letter, Major Architectural Accomplishments) populated and ready for single-click submission.
   ![Big Form Statements & Submission Close-up](screenshots/15_big_form_section_statements_and_submission.png)

#### Resume & Profile PDF Extractor
Automated candidate resume / CV parser using `pypdf` with heuristic regex and NLP rules. Automatically extracts candidate name, email, phone, current role, company, location, skills tags, and professional bio, persisting them directly into SQLite `user_profiles` for 1-click form autofill.

---

### View 5: Automated Feature Showcase & Visual Audits
Designed specifically for in-depth documentation and presentation of web pages like Wikipedia articles. Captures 2x retina hero viewports, full continuous document screenshots, key facts factsheets, and hierarchical table of contents section topology.

![View 5: Feature Showcase & Visual Audit](screenshots/06_feature_showcase_visual_audit.png)

#### Isolated Modular Component Snapshots Gallery
Automated element-level DOM isolation capturing high-resolution cropped snapshots of key modular sections (Infobox, Table of Contents, Lead Header, and References).

![View 5: Modular Component Snapshots Gallery](screenshots/07_modular_component_gallery.png)

---

### Fullscreen Presentation Mode & Interactive Lightbox Preview

- **Presentation Mode:** Toggles a distraction-free, maximized dark presentation view hiding browser headers and form inputs for executive reviews and project presentations.
![Presentation Mode Fullscreen](screenshots/08_presentation_mode_fullscreen.png)

- **Interactive Lightbox:** Click any snapshot across the application to inspect it in full high-DPI resolution with smooth panning, direct download, and backdrop blur.
![Interactive Lightbox Modal](screenshots/09_interactive_lightbox_modal.png)

---

## 3. Quantitative Summary of Captured Artifacts

| Artifact File | Dimensions | Resolution | Key Documentation Focus |
|---|---|---|---|
| [`01_instant_scraper_overview.png`](screenshots/01_instant_scraper_overview.png) | $2880 \times 1800$ | 2x Retina | Scraper engine, TLS status, OpenGraph metadata, Markdown |
| [`02_instant_scraper_links_table.png`](screenshots/02_instant_scraper_links_table.png) | $2880 \times 1800$ | 2x Retina | Searchable relationship table, status classification |
| [`03_monitored_portals_observer.png`](screenshots/03_monitored_portals_observer.png) | $2880 \times 1800$ | 2x Retina | Background scheduling, active targets, session vault |
| [`04_state_diff_alerts_gateway.png`](screenshots/04_state_diff_alerts_gateway.png) | $2880 \times 1800$ | 2x Retina | Multi-channel dispatch, event timeline, diff payloads |
| [`05_form_autofill_studio.png`](screenshots/05_form_autofill_studio.png) | $2880 \times 1800$ | 2x Retina | Persona selection, heuristic matching, verification cards |
| [`06_feature_showcase_visual_audit.png`](screenshots/06_feature_showcase_visual_audit.png) | $2880 \times 1800$ | 2x Retina | Wikipedia 2x retina audit, Infobox factsheet, TOC topology |
| [`07_modular_component_gallery.png`](screenshots/07_modular_component_gallery.png) | $2880 \times 1800$ | 2x Retina | Element isolation (Infobox, TOC, Lead, References) |
| [`08_presentation_mode_fullscreen.png`](screenshots/08_presentation_mode_fullscreen.png) | $2880 \times 1800$ | 2x Retina | Distraction-free presentation canvas for slides |
| [`09_interactive_lightbox_modal.png`](screenshots/09_interactive_lightbox_modal.png) | $2880 \times 1800$ | 2x Retina | High-resolution inspection lightbox with download action |
| [`10_inpage_floating_autofill_playground.png`](screenshots/10_inpage_floating_autofill_playground.png) | $2880 \times 1800$ | 2x Retina | In-page floating assistant (⚡), DOM shadow root injection, live filled inputs |
| [`11_big_form_unfilled_floating_badge.png`](screenshots/11_big_form_unfilled_floating_badge.png) | $2880 \times 2100$ | 2x Retina | 40-field enterprise application form unfilled with ⚡ badge hovering |
| [`12_big_form_floating_popover_open.png`](screenshots/12_big_form_floating_popover_open.png) | $2880 \times 2100$ | 2x Retina | Floating popover open displaying 40 discovered inputs & 95% match rate |
| [`13_big_form_autofill_completed_overview.png`](screenshots/13_big_form_autofill_completed_overview.png) | $2880 \times 2100$ | 2x Retina | Full big form autofilled overview with emerald glow & confirmation toast |
| [`14_big_form_section_professional_and_stack.png`](screenshots/14_big_form_section_professional_and_stack.png) | $2880 \times 2100$ | 2x Retina | Close-up of professional history, comp expectations & tech stack filled |
| [`15_big_form_section_statements_and_submission.png`](screenshots/15_big_form_section_statements_and_submission.png) | $2880 \times 2100$ | 2x Retina | Close-up of executive summary, cover letter & architecture accomplishment |
