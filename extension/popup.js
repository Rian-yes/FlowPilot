const DEFAULT_SERVER = "http://127.0.0.1:8080";
let PROFILES = [];

function setStatus(text, isErr = false) {
  const el = document.getElementById("statusMsg");
  el.textContent = text;
  el.style.color = isErr ? "#f87171" : "#86efac";
}

async function getActiveTab() {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  return tab;
}

async function getBaseUrl() {
  return (document.getElementById("serverUrl").value.trim() || DEFAULT_SERVER).replace(/\/+$/, "");
}

async function connectAndLoad() {
  const baseUrl = await getBaseUrl();
  await chrome.storage.local.set({ flowpilotServerUrl: baseUrl });
  const badge = document.getElementById("connBadge");

  try {
    const h = await fetch(`${baseUrl}/api/v1/scraper/health`);
    if (!h.ok) throw new Error(`HTTP ${h.status}`);
    badge.textContent = "Connected";
    badge.className = "badge";

    const [sessRes, profRes] = await Promise.all([
      fetch(`${baseUrl}/api/v1/sessions/`),
      fetch(`${baseUrl}/api/v1/profiles/`)
    ]);
    if (sessRes.ok) {
      const sessions = await sessRes.json();
      const sel = document.getElementById("monSession");
      sel.innerHTML = `<option value="">None (Public)</option>` +
        sessions.map(s => `<option value="${s.session_name}">${s.session_name} (${s.cookie_count})</option>`).join("");
    }
    if (profRes.ok) {
      PROFILES = await profRes.json();
      const pSel = document.getElementById("afProfile");
      pSel.innerHTML = PROFILES.map(p => `<option value="${p.id}" ${p.is_default ? "selected" : ""}>${p.name}</option>`).join("");
    }
    setStatus("Connected to FlowPilot backend.");
  } catch (err) {
    badge.textContent = "Offline";
    badge.className = "badge err";
    setStatus(`Cannot reach ${baseUrl}: ${err.message}`, true);
  }
}

document.querySelectorAll(".tab").forEach(btn => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach(b => b.classList.remove("active"));
    document.querySelectorAll(".panel").forEach(p => p.classList.remove("active"));
    btn.classList.add("active");
    document.getElementById(`tab-${btn.dataset.tab}`).classList.add("active");
  });
});

document.getElementById("saveServerBtn").addEventListener("click", connectAndLoad);

document.getElementById("launchPickerBtn").addEventListener("click", async () => {
  const tab = await getActiveTab();
  if (!tab?.id) return setStatus("No active tab found.", true);

  await chrome.storage.local.set({
    pendingMonitorConfig: {
      name: document.getElementById("monName").value.trim() || tab.title || "Monitored Target",
      interval_minutes: Number(document.getElementById("monInterval").value) || 15,
      session_name: document.getElementById("monSession").value || null
    }
  });

  await chrome.scripting.executeScript({
    target: { tabId: tab.id },
    files: ["picker.js"]
  });
  window.close();
});

document.getElementById("syncSessionBtn").addEventListener("click", async () => {
  const tab = await getActiveTab();
  if (!tab?.id || !tab.url) return setStatus("Open a website tab first.", true);

  setStatus("Reading cookies & localStorage…");
  let localStorageData = {};
  try {
    const [{ result }] = await chrome.scripting.executeScript({
      target: { tabId: tab.id },
      func: () => Object.assign({}, window.localStorage)
    });
    localStorageData = result || {};
  } catch (_) {}

  chrome.runtime.sendMessage({
    type: "FLOWPILOT_SYNC_SESSION",
    payload: {
      url: tab.url,
      sessionName: document.getElementById("sessName").value.trim(),
      localStorageData
    }
  }, (res) => {
    if (res?.ok) {
      setStatus(`Saved '${res.session_name}' (${res.cookie_count} cookies).`);
      connectAndLoad();
    } else {
      setStatus(res?.error || "Failed to sync session.", true);
    }
  });
});

document.getElementById("autofillBtn").addEventListener("click", async () => {
  const tab = await getActiveTab();
  if (!tab?.id) return setStatus("No active tab.", true);
  const pid = document.getElementById("afProfile").value;
  const prof = PROFILES.find(p => String(p.id) === String(pid)) || PROFILES[0];
  if (!prof?.data) return setStatus("No persona selected.", true);

  setStatus("Autofilling page…");
  const [{ result }] = await chrome.scripting.executeScript({
    target: { tabId: tab.id },
    func: (pData) => {
      const KEYWORD_MAP = {
        first_name: ["first_name", "firstname", "fname", "given-name"],
        last_name: ["last_name", "lastname", "lname", "family-name", "surname"],
        full_name: ["full_name", "fullname", "name", "your_name", "applicant_name", "candidate_name"],
        email: ["email", "e-mail", "mail"],
        phone: ["phone", "tel", "mobile", "contact_number", "phone_number"],
        address: ["address", "street", "addr", "address1"],
        city: ["city", "town"],
        state: ["state", "province"],
        zip_code: ["zip", "postal", "postcode", "pincode"],
        country: ["country", "nation"],
        company: ["company", "organization", "employer", "college", "university"],
        job_title: ["job_title", "title", "role", "position", "designation"],
        linkedin: ["linkedin"],
        github: ["github"],
        website: ["website", "portfolio", "url"],
        skills: ["skills", "technologies"],
        dob: ["dob", "birth_date", "birthdate", "date_of_birth", "date of birth"],
        date_of_birth: ["dob", "birth_date", "birthdate", "date_of_birth", "date of birth"],
        gender: ["gender", "sex"],
        cgpa: ["cgpa", "gpa", "grade point"],
        abc_id: ["abc_id", "abc id"],
        roll_no: ["roll_no", "roll no", "roll number", "enrollment"],
        drivers_license: ["drivers_license", "driver license", "driving license", "dl no"]
      };

      const inputs = Array.from(document.querySelectorAll("input, textarea, select")).filter(el => {
        const t = (el.getAttribute("type") || "").toLowerCase();
        return !["hidden", "submit", "button", "reset", "file", "image"].includes(t) && el.offsetParent !== null;
      });

      let filled = 0;
      inputs.forEach(el => {
        let lbl = "";
        if (el.id) {
          const l = document.querySelector(`label[for="${CSS.escape(el.id)}"]`);
          if (l) lbl = l.innerText;
        }
        if (!lbl && el.closest("label")) lbl = el.closest("label").innerText;
        const combined = `${el.name || ""} ${el.id || ""} ${el.placeholder || ""} ${el.getAttribute("aria-label") || ""} ${el.getAttribute("autocomplete") || ""} ${lbl}`.toLowerCase();

        let matchedKey = null;
        for (const [key, kws] of Object.entries(KEYWORD_MAP)) {
          if (!pData[key]) continue;
          if (kws.some(kw => combined.includes(kw))) { matchedKey = key; break; }
        }
        if (!matchedKey) {
          const normCombined = combined.replace(/[^a-z0-9]/g, "");
          for (const [ck, cv] of Object.entries(pData)) {
            if (!cv || KEYWORD_MAP[ck]) continue;
            const nk = ck.toLowerCase().replace(/[^a-z0-9]/g, "");
            if (nk.length >= 3 && normCombined.includes(nk)) { matchedKey = ck; break; }
          }
        }
        if (matchedKey && pData[matchedKey]) {
          el.focus();
          el.value = String(pData[matchedKey]);
          el.dispatchEvent(new Event("input", { bubbles: true }));
          el.dispatchEvent(new Event("change", { bubbles: true }));
          filled++;
        }
      });
      return filled;
    },
    args: [prof.data]
  });
  setStatus(`Autofilled ${result || 0} field(s) on this page.`);
});

(async () => {
  const stored = await chrome.storage.local.get(["flowpilotServerUrl"]);
  document.getElementById("serverUrl").value = stored.flowpilotServerUrl || DEFAULT_SERVER;
  const tab = await getActiveTab();
  if (tab?.title) document.getElementById("monName").value = tab.title.slice(0, 60);
  await connectAndLoad();
})();
