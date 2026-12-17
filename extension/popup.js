const DEFAULT_SERVER = "http://127.0.0.1:8080";
const STD_KEYS = new Set(["full_name", "email", "phone", "date_of_birth", "company", "job_title"]);

let ONLINE = false;
let TARGETS = [];
let SESSIONS = [];
let PROFILES = [
  {
    id: "local_default",
    name: "Local Standalone Persona",
    is_default: true,
    data: { full_name: "", email: "", phone: "", date_of_birth: "", company: "", job_title: "" }
  }
];

function esc(s) {
  return String(s ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&#39;");
}

function setStatus(text, isErr = false) {
  const el = document.getElementById("statusMsg");
  el.textContent = text;
  el.style.color = isErr ? "#B91C1C" : "#15803D";
}

async function getActiveTab() {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  return tab;
}

async function getBaseUrl() {
  return (document.getElementById("serverUrl").value.trim() || DEFAULT_SERVER).replace(/\/+$/, "");
}

async function apiJson(path, opts = {}) {
  const baseUrl = await getBaseUrl();
  const resp = await fetch(`${baseUrl}${path}`, opts);
  const data = await resp.json().catch(() => ({}));
  if (!resp.ok) throw new Error(data.detail || `HTTP ${resp.status}`);
  return data;
}

// ---------------- CONNECTION & SYNC ----------------
async function connectAndLoad() {
  const baseUrl = await getBaseUrl();
  await chrome.storage.local.set({ flowpilotServerUrl: baseUrl });
  const badge = document.getElementById("connBadge");

  // Load cached profiles first so standalone mode always works immediately
  const cached = await chrome.storage.local.get(["localProfiles", "localSessions"]);
  if (Array.isArray(cached.localProfiles) && cached.localProfiles.length) {
    PROFILES = cached.localProfiles;
  }

  try {
    await apiJson("/api/v1/scraper/health");
    ONLINE = true;
    badge.textContent = "Connected";
    badge.className = "badge";

    const [targets, sessions, profiles, channels] = await Promise.all([
      apiJson("/api/v1/targets/"),
      apiJson("/api/v1/sessions/"),
      apiJson("/api/v1/profiles/"),
      apiJson("/api/v1/events/channels").catch(() => null)
    ]);

    TARGETS = targets;
    SESSIONS = sessions;
    if (profiles.length) {
      PROFILES = profiles;
      await chrome.storage.local.set({ localProfiles: profiles });
    }
    if (channels?.ntfy?.topic) {
      document.getElementById("ntfyTopicInput").value = channels.ntfy.topic;
    }
    setStatus("Connected to FlowPilot backend.");
  } catch (err) {
    ONLINE = false;
    badge.textContent = "Standalone";
    badge.className = "badge err";
    if (cached.localSessions) {
      SESSIONS = Object.values(cached.localSessions);
    }
    setStatus(`Standalone mode (backend offline: ${err.message}). Autofill & local sessions ready.`, true);
  }

  renderMonitorList();
  renderSessionsList();
  renderProfileSelect();
}

// ---------------- MONITOR TAB ----------------
function populateMonitorForm(t) {
  const schema = t.extraction_schema || {};
  const cond = schema.conditions || {};
  document.getElementById("monEditId").value = t.id || "";
  document.getElementById("monFormTitle").textContent = t.id ? `Edit Target #${t.id}` : "New Monitoring Target";
  document.getElementById("monResetBtn").style.display = t.id ? "inline-block" : "none";
  document.getElementById("monName").value = t.name || "";
  document.getElementById("monUrl").value = t.url || "";
  document.getElementById("monInterval").value = t.interval_minutes || 15;
  document.getElementById("monSession").value = t.session_name || "";
  document.getElementById("monMode").value = schema.mode || "text";
  document.getElementById("monDiffMode").value = schema.diff_mode || "added";
  document.getElementById("monSelector").value = schema.selector || "";
  document.getElementById("monIgnore").value = (schema.subtractive_selectors || []).join(", ");
  document.getElementById("monContains").value = cond.contains_text || "";
  document.getElementById("monExclude").value = cond.exclude_text || "";
  document.getElementById("monNumCond").value = cond.number_condition || "any";
  document.getElementById("monThreshold").value = cond.threshold ?? "";
  document.getElementById("monPreClick").value = schema.pre_click_selector || "";
}

function buildTargetPayload() {
  const mode = document.getElementById("monMode").value;
  const diff_mode = document.getElementById("monDiffMode").value;
  const selector = document.getElementById("monSelector").value.trim();
  const ignore = document.getElementById("monIgnore").value.split(",").map(s => s.trim()).filter(Boolean);
  const pre_click_selector = document.getElementById("monPreClick").value.trim();
  const contains_text = document.getElementById("monContains").value.trim();
  const exclude_text = document.getElementById("monExclude").value.trim();
  const number_condition = document.getElementById("monNumCond").value;
  const thresholdRaw = document.getElementById("monThreshold").value.trim();

  const extraction_schema = { mode, diff_mode };
  if (selector) extraction_schema.selector = selector;
  if (ignore.length) extraction_schema.subtractive_selectors = ignore;
  if (pre_click_selector) extraction_schema.pre_click_selector = pre_click_selector;

  const conditions = {};
  if (contains_text) conditions.contains_text = contains_text;
  if (exclude_text) conditions.exclude_text = exclude_text;
  if (number_condition && number_condition !== "any") conditions.number_condition = number_condition;
  if (thresholdRaw !== "") conditions.threshold = Number(thresholdRaw);
  if (Object.keys(conditions).length) extraction_schema.conditions = conditions;

  return {
    name: document.getElementById("monName").value.trim() || "Monitored Target",
    url: document.getElementById("monUrl").value.trim(),
    interval_minutes: Number(document.getElementById("monInterval").value) || 15,
    session_name: document.getElementById("monSession").value || null,
    extraction_schema
  };
}

function renderMonitorList() {
  const box = document.getElementById("targetsList");
  if (!TARGETS.length) {
    box.innerHTML = `<div class="item" style="text-align:center;color:#6B5B4E;font-size:11.5px;">${ONLINE ? "No portals registered yet." : "Connect backend to manage scheduled portals."}</div>`;
    return;
  }
  box.innerHTML = TARGETS.map(t => `
    <div class="item">
      <div class="row" style="justify-content:space-between;">
        <div class="item-title">${esc(t.name)}</div>
        <span class="badge">${t.interval_minutes}m</span>
      </div>
      <div class="item-sub">${esc(t.extraction_schema?.selector || t.url)}</div>
      <div class="row" style="margin-top:6px;">
        <button class="btn sm" data-act="run" data-id="${t.id}">Check Now</button>
        <button class="btn cyan sm" data-act="edit" data-id="${t.id}">Edit</button>
        <button class="btn danger sm" data-act="del" data-id="${t.id}">Delete</button>
      </div>
    </div>
  `).join("");

  box.querySelectorAll("button[data-act]").forEach(b => {
    b.addEventListener("click", async () => {
      const id = Number(b.dataset.id);
      const act = b.dataset.act;
      if (act === "edit") {
        const t = TARGETS.find(x => x.id === id);
        if (t) populateMonitorForm(t);
      } else if (act === "run") {
        setStatus("Running check…");
        try {
          const r = await apiJson(`/api/v1/targets/${id}/run`, { method: "POST" });
          setStatus(r.changes_detected ? "Change detected & alert sent!" : "Checked — no new changes.");
          await connectAndLoad();
        } catch (e) { setStatus(e.message, true); }
      } else if (act === "del") {
        try {
          await apiJson(`/api/v1/targets/${id}`, { method: "DELETE" });
          setStatus("Target deleted.");
          await connectAndLoad();
        } catch (e) { setStatus(e.message, true); }
      }
    });
  });
}

document.getElementById("monResetBtn").addEventListener("click", async () => {
  const tab = await getActiveTab();
  populateMonitorForm({ name: (tab?.title || "").slice(0, 60), url: tab?.url || "", interval_minutes: 15, extraction_schema: { mode: "text", diff_mode: "added" } });
});

document.getElementById("saveTargetBtn").addEventListener("click", async () => {
  if (!ONLINE) return setStatus("Connect backend to schedule background monitoring.", true);
  const editId = document.getElementById("monEditId").value;
  const payload = buildTargetPayload();
  if (!payload.url) return setStatus("Target URL is required.", true);
  try {
    if (editId) {
      await apiJson(`/api/v1/targets/${editId}`, { method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
      setStatus(`Updated target '${payload.name}'.`);
    } else {
      await apiJson("/api/v1/targets/", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) });
      setStatus(`Registered target '${payload.name}'.`);
    }
    await connectAndLoad();
  } catch (e) { setStatus(e.message, true); }
});

function isInjectableUrl(url) {
  return typeof url === "string" && /^https?:\/\//i.test(url);
}

document.getElementById("launchPickerBtn").addEventListener("click", async () => {
  const tab = await getActiveTab();
  const payload = buildTargetPayload();
  await chrome.storage.local.set({
    pendingMonitorConfig: {
      editId: document.getElementById("monEditId").value || null,
      name: payload.name || tab?.title || "Monitored Target",
      interval_minutes: payload.interval_minutes,
      session_name: payload.session_name,
      diff_mode: payload.extraction_schema.diff_mode,
      conditions: payload.extraction_schema.conditions || {}
    }
  });

  const targetUrl = payload.url;
  const tabReady = tab?.id && isInjectableUrl(tab.url);
  let sameSite = tabReady;
  if (tabReady && isInjectableUrl(targetUrl)) {
    try { sameSite = new URL(tab.url).origin === new URL(targetUrl).origin; } catch (_) {}
  }

  if (tabReady && sameSite) {
    try {
      await chrome.scripting.executeScript({ target: { tabId: tab.id }, files: ["picker.js"] });
      window.close();
      return;
    } catch (e) {
      setStatus(e.message, true);
      return;
    }
  }

  if (isInjectableUrl(targetUrl)) {
    setStatus(`Opening ${targetUrl}…`);
    chrome.runtime.sendMessage({ type: "FLOWPILOT_OPEN_AND_PICK", url: targetUrl }, (res) => {
      if (res?.ok) window.close();
      else setStatus(res?.error || "Could not open target URL.", true);
    });
  } else {
    setStatus("Open an http(s) website tab or enter a Target URL first (cannot run on chrome:// pages).", true);
  }
});

// ---------------- SESSIONS & ALERTS TAB ----------------
function renderSessionsList() {
  const sel = document.getElementById("monSession");
  const curSel = sel.value;
  sel.innerHTML = `<option value="">None (Public)</option>` + SESSIONS.map(s => `<option value="${esc(s.session_name)}">${esc(s.session_name)} (${s.cookie_count})</option>`).join("");
  if (curSel) sel.value = curSel;

  const box = document.getElementById("sessionsList");
  if (!SESSIONS.length) {
    box.innerHTML = `<div class="item" style="text-align:center;color:#6B5B4E;font-size:11.5px;">No saved sessions yet.</div>`;
    return;
  }
  box.innerHTML = SESSIONS.map(s => `
    <div class="item">
      <div class="row" style="justify-content:space-between;">
        <div class="item-title">${esc(s.session_name)}</div>
        <span class="badge">${s.cookie_count} cookies</span>
      </div>
      <div class="row" style="margin-top:6px;">
        <button class="btn muted sm" data-sact="ren" data-name="${esc(s.session_name)}">✎ Rename</button>
        <button class="btn danger sm" data-sact="del" data-name="${esc(s.session_name)}">Delete</button>
      </div>
    </div>
  `).join("");

  box.querySelectorAll("button[data-sact]").forEach(b => {
    b.addEventListener("click", async () => {
      const name = b.dataset.name;
      if (b.dataset.sact === "ren") {
        const nn = prompt(`Rename '${name}' to:`, name);
        if (!nn || nn.trim() === name) return;
        try {
          await apiJson(`/api/v1/sessions/${encodeURIComponent(name)}/rename`, {
            method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ new_name: nn.trim() })
          });
          setStatus(`Renamed '${name}' to '${nn.trim()}'.`);
          await connectAndLoad();
        } catch (e) { setStatus(e.message, true); }
      } else {
        try {
          await apiJson(`/api/v1/sessions/${encodeURIComponent(name)}`, { method: "DELETE" });
          setStatus(`Deleted '${name}'.`);
          await connectAndLoad();
        } catch (e) { setStatus(e.message, true); }
      }
    });
  });
}

document.getElementById("syncSessionBtn").addEventListener("click", async () => {
  const tab = await getActiveTab();
  if (!tab?.id || !tab.url) return setStatus("Open a website tab first.", true);
  let localStorageData = {};
  try {
    const [{ result }] = await chrome.scripting.executeScript({ target: { tabId: tab.id }, func: () => Object.assign({}, window.localStorage) });
    localStorageData = result || {};
  } catch (_) {}

  chrome.runtime.sendMessage({
    type: "FLOWPILOT_SYNC_SESSION",
    payload: { url: tab.url, sessionName: document.getElementById("sessName").value.trim(), localStorageData }
  }, (res) => {
    if (res?.ok) {
      setStatus(`Saved '${res.session_name}' (${res.cookie_count} cookies).`);
      connectAndLoad();
    } else setStatus(res?.error || "Saved locally (backend offline).", true);
  });
});

document.getElementById("exportSessionBtn").addEventListener("click", async () => {
  const tab = await getActiveTab();
  if (!tab?.url) return setStatus("Open a website tab first.", true);
  const cookies = await chrome.cookies.getAll({ url: tab.url });
  await navigator.clipboard.writeText(JSON.stringify(cookies, null, 2));
  setStatus(`Copied ${cookies.length} cookie(s) JSON to clipboard!`);
});

document.getElementById("saveNtfyBtn").addEventListener("click", async () => {
  if (!ONLINE) return setStatus("Connect backend to save notification topic.", true);
  const topic = document.getElementById("ntfyTopicInput").value.trim();
  try {
    await apiJson("/api/v1/events/channels", {
      method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ntfy_topic: topic })
    });
    setStatus(`Saved ntfy.sh topic '${topic}'.`);
  } catch (e) { setStatus(e.message, true); }
});

// ---------------- AUTOFILL & PERSONA CRUD TAB ----------------
function renderProfileSelect() {
  const pSel = document.getElementById("afProfile");
  const cur = pSel.value;
  pSel.innerHTML = PROFILES.map(p => `<option value="${esc(p.id)}" ${p.is_default ? "selected" : ""}>${esc(p.name)}</option>`).join("");
  if (cur && PROFILES.some(p => String(p.id) === cur)) pSel.value = cur;
}

function getActiveExtProfile() {
  const id = document.getElementById("afProfile").value;
  return PROFILES.find(p => String(p.id) === String(id)) || PROFILES[0];
}

function addPeCustomRow(k = "", v = "") {
  const row = document.createElement("div");
  row.className = "row";
  row.innerHTML = `
    <input class="pe-ck" placeholder="Key (e.g. abc_id)" value="${k.replace(/"/g, "&quot;")}" style="flex:1;" />
    <input class="pe-cv" placeholder="Value" value="${String(v ?? "").replace(/"/g, "&quot;")}" style="flex:1.2;" />
    <button class="btn danger sm" type="button">✕</button>
  `;
  row.querySelector("button").onclick = () => row.remove();
  document.getElementById("peCustomBox").appendChild(row);
}

function openExtProfileEditor(isEdit) {
  const p = isEdit ? getActiveExtProfile() : null;
  const data = p?.data || {};
  document.getElementById("peId").value = p ? p.id : "";
  document.getElementById("peTitle").textContent = p ? "Edit Persona" : "New Persona";
  document.getElementById("peName").value = p ? p.name : "";
  document.getElementById("peDeleteBtn").style.display = (p && PROFILES.length > 1) ? "block" : "none";

  document.querySelectorAll(".pe-std").forEach(el => {
    el.value = data[el.dataset.key] ?? "";
  });
  const box = document.getElementById("peCustomBox");
  box.innerHTML = "";
  Object.entries(data).forEach(([k, v]) => {
    if (!STD_KEYS.has(k) && v != null && typeof v !== "object") addPeCustomRow(k, v);
  });
  document.getElementById("profileEditorCard").style.display = "block";
}

document.getElementById("newProfileBtn").addEventListener("click", () => openExtProfileEditor(false));
document.getElementById("editProfileBtn").addEventListener("click", () => openExtProfileEditor(true));
document.getElementById("peCloseBtn").addEventListener("click", () => { document.getElementById("profileEditorCard").style.display = "none"; });
document.getElementById("peAddCustomBtn").addEventListener("click", () => addPeCustomRow());

document.getElementById("peSaveBtn").addEventListener("click", async () => {
  const id = document.getElementById("peId").value;
  const name = document.getElementById("peName").value.trim() || "Custom Persona";
  const existing = PROFILES.find(p => String(p.id) === String(id));
  const data = Object.assign({}, existing?.data || {});

  document.querySelectorAll(".pe-std").forEach(el => {
    const val = el.value.trim();
    if (val) data[el.dataset.key] = val;
    else delete data[el.dataset.key];
  });
  Object.keys(data).forEach(k => { if (!STD_KEYS.has(k) && typeof data[k] !== "object") delete data[k]; });
  document.querySelectorAll("#peCustomBox .row").forEach(r => {
    const k = r.querySelector(".pe-ck").value.trim();
    const v = r.querySelector(".pe-cv").value.trim();
    if (k && v) data[k] = v;
  });

  if (ONLINE && id && !String(id).startsWith("local_")) {
    try {
      await apiJson(`/api/v1/profiles/${id}`, { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name, data }) });
      setStatus(`Saved '${name}' to backend.`);
      await connectAndLoad();
    } catch (e) { setStatus(e.message, true); }
  } else if (ONLINE && !id) {
    try {
      await apiJson("/api/v1/profiles/", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name, is_default: true, data }) });
      setStatus(`Created '${name}' in backend.`);
      await connectAndLoad();
    } catch (e) { setStatus(e.message, true); }
  } else {
    // Pure standalone local save
    if (existing) { existing.name = name; existing.data = data; }
    else PROFILES.push({ id: `local_${Date.now()}`, name, is_default: PROFILES.length === 0, data });
    await chrome.storage.local.set({ localProfiles: PROFILES });
    renderProfileSelect();
    setStatus(`Saved '${name}' locally (standalone mode).`);
  }
  document.getElementById("profileEditorCard").style.display = "none";
});

document.getElementById("peDeleteBtn").addEventListener("click", async () => {
  const id = document.getElementById("peId").value;
  if (!id) return;
  if (ONLINE && !String(id).startsWith("local_")) {
    await apiJson(`/api/v1/profiles/${id}`, { method: "DELETE" });
    await connectAndLoad();
  } else {
    PROFILES = PROFILES.filter(p => String(p.id) !== String(id));
    await chrome.storage.local.set({ localProfiles: PROFILES });
    renderProfileSelect();
  }
  document.getElementById("profileEditorCard").style.display = "none";
  setStatus("Persona deleted.");
});

document.getElementById("extPdfUploadBtn").addEventListener("click", async () => {
  const file = document.getElementById("extPdfInput").files[0];
  if (!file) return setStatus("Select a .pdf first.", true);
  if (!ONLINE) return setStatus("PDF extraction requires backend connection.", true);

  const prof = getActiveExtProfile();
  const fd = new FormData();
  fd.append("file", file);
  if (prof && !String(prof.id).startsWith("local_")) fd.append("target_profile_id", String(prof.id));
  else fd.append("is_default", "true");

  setStatus("Extracting PDF…");
  try {
    const baseUrl = await getBaseUrl();
    const r = await fetch(`${baseUrl}/api/v1/profiles/upload-pdf`, { method: "POST", body: fd });
    const res = await r.json();
    if (!r.ok) throw new Error(res.detail || `HTTP ${r.status}`);
    await connectAndLoad();
    setStatus(res.message || "PDF extracted!");
    openExtProfileEditor(true);
  } catch (e) { setStatus(e.message, true); }
});

document.getElementById("autofillBtn").addEventListener("click", async () => {
  const tab = await getActiveTab();
  if (!tab?.id || !isInjectableUrl(tab.url)) {
    return setStatus("Open an http(s) webpage first (cannot autofill chrome:// pages).", true);
  }
  const prof = getActiveExtProfile();
  if (!prof?.data) return setStatus("No persona selected.", true);

  setStatus("Loading mappings & filling…");
  const domain = tab.url ? new URL(tab.url).hostname : "";
  const loc = await chrome.storage.local.get(["localMappings"]);
  let learnedMappings = (loc.localMappings || []).filter(m => m.domain === domain);
  let resumePdfBase64 = null;

  if (ONLINE) {
    try {
      const srvMaps = await apiJson(`/api/v1/forms/mappings?domain=${encodeURIComponent(domain)}`);
      learnedMappings = srvMaps;
    } catch (_) {}
    try {
      const baseUrl = await getBaseUrl();
      const pdfRes = await fetch(`${baseUrl}/api/v1/profiles/${prof.id}/resume.pdf`);
      if (pdfRes.ok) {
        const bytes = new Uint8Array(await pdfRes.arrayBuffer());
        let bin = "";
        for (let i = 0; i < bytes.length; i += 8192) bin += String.fromCharCode(...bytes.subarray(i, i + 8192));
        resumePdfBase64 = btoa(bin);
      }
    } catch (_) {}
  }

  await chrome.scripting.executeScript({ target: { tabId: tab.id }, files: ["filler.js"] });
  const [{ result }] = await chrome.scripting.executeScript({
    target: { tabId: tab.id },
    func: (pData, mappings, pdfB64) => window.__FLOWPILOT_RUN_FILL__ ? window.__FLOWPILOT_RUN_FILL__(pData, { learnedMappings: mappings, resumePdfBase64: pdfB64 }) : { filled: 0, matched: 0 },
    args: [prof.data, learnedMappings, resumePdfBase64]
  });
  const extra = result?.resumeAttached ? " + Resume PDF attached!" : "";
  setStatus(`Autofilled ${result?.filled || 0} / ${result?.matched || 0} field(s)${extra}`);
});

document.getElementById("teachFieldBtn").addEventListener("click", async () => {
  const tab = await getActiveTab();
  if (!tab?.id || !isInjectableUrl(tab.url)) {
    return setStatus("Open an http(s) webpage first (cannot run on chrome:// pages).", true);
  }
  const prof = getActiveExtProfile();
  const keys = prof?.data ? Object.keys(prof.data).filter(k => prof.data[k] !== null && String(prof.data[k]).trim() !== "") : [];
  await chrome.storage.local.set({
    pendingMapProfileKeys: keys.length ? keys : Array.from(STD_KEYS),
    pendingMapProfileId: prof?.id || null,
    pendingMapProfileData: prof?.data || {}
  });
  await chrome.scripting.executeScript({ target: { tabId: tab.id }, files: ["mapper.js"] });
  window.close();
});

// ---------------- INIT & TAB SWITCHING ----------------
document.querySelectorAll(".tab").forEach(btn => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach(b => b.classList.remove("active"));
    document.querySelectorAll(".panel").forEach(p => p.classList.remove("active"));
    btn.classList.add("active");
    document.getElementById(`tab-${btn.dataset.tab}`).classList.add("active");
  });
});

document.getElementById("saveServerBtn").addEventListener("click", connectAndLoad);
document.getElementById("refreshTargetsBtn").addEventListener("click", connectAndLoad);
document.getElementById("refreshSessionsBtn").addEventListener("click", connectAndLoad);

(async () => {
  const stored = await chrome.storage.local.get(["flowpilotServerUrl", "lastPickedTarget"]);
  document.getElementById("serverUrl").value = stored.flowpilotServerUrl || DEFAULT_SERVER;
  const tab = await getActiveTab();
  await connectAndLoad();
  if (stored.lastPickedTarget) {
    populateMonitorForm(stored.lastPickedTarget);
    await chrome.storage.local.remove(["lastPickedTarget"]);
  } else if (tab) {
    document.getElementById("monName").value = (tab.title || "").slice(0, 60);
    document.getElementById("monUrl").value = tab.url || "";
  }
})();
