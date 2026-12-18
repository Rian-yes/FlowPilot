const DEFAULT_SERVER = "http://127.0.0.1:8080";

async function getServerUrl() {
  const res = await chrome.storage.local.get(["flowpilotServerUrl"]);
  return (res.flowpilotServerUrl || DEFAULT_SERVER).replace(/\/+$/, "");
}

chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (msg?.type === "FLOWPILOT_PICKER_DONE") {
    (async () => {
      try {
        const d = msg.payload || {};
        const pending = await chrome.storage.local.get(["pendingMonitorConfig"]);
        const cfg = pending.pendingMonitorConfig || {};

        const mode = d.digits && (d.text || "").trim().length <= 25 ? "number" : "text";
        const extraction_schema = {
          mode,
          diff_mode: cfg.diff_mode || "added"
        };
        if (d.selector) extraction_schema.selector = d.selector;
        if (d.subtractive_selectors?.length) extraction_schema.subtractive_selectors = d.subtractive_selectors;
        if (d.pre_click_selector) extraction_schema.pre_click_selector = d.pre_click_selector;
        if (cfg.conditions && Object.keys(cfg.conditions).length) extraction_schema.conditions = cfg.conditions;

        const targetPayload = {
          name: cfg.name || d.title || new URL(d.url).hostname,
          url: d.url,
          interval_minutes: Number(cfg.interval_minutes) || 15,
          session_name: cfg.session_name || null,
          extraction_schema
        };

        // Save picked draft locally so user can inspect/edit it in the extension popup anytime
        await chrome.storage.local.set({ lastPickedTarget: { ...targetPayload, id: cfg.editId || null } });

        const baseUrl = await getServerUrl();
        const endpoint = cfg.editId ? `${baseUrl}/api/v1/targets/${cfg.editId}` : `${baseUrl}/api/v1/targets/`;
        const method = cfg.editId ? "PATCH" : "POST";

        const resp = await fetch(endpoint, {
          method,
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(targetPayload)
        });
        const json = await resp.json();
        if (!resp.ok) throw new Error(json.detail || `HTTP ${resp.status}`);
        await chrome.storage.local.remove(["pendingMonitorConfig"]);
        sendResponse({ ok: true, message: `Target '${targetPayload.name}' saved!`, data: json });
      } catch (err) {
        sendResponse({ ok: false, error: err.message });
      }
    })();
    return true;
  }

  if (msg?.type === "FLOWPILOT_SYNC_SESSION") {
    (async () => {
      try {
        const baseUrl = await getServerUrl();
        const { url, sessionName, localStorageData } = msg.payload;
        const cookies = await chrome.cookies.getAll({ url });
        const normalizedCookies = cookies.map(c => ({
          name: c.name,
          value: c.value,
          domain: c.domain,
          path: c.path || "/",
          secure: !!c.secure,
          httpOnly: !!c.httpOnly,
          sameSite: c.sameSite === "no_restriction" ? "None" : (c.sameSite === "strict" ? "Strict" : "Lax")
        }));

        const name = (sessionName || "").trim() || `ext_${new URL(url).hostname.replace(/[^a-z0-9]/gi, "_")}_${Date.now().toString(36).slice(-4)}`;
        const sessionObj = {
          session_name: name,
          cookies: normalizedCookies,
          local_storage: localStorageData || {}
        };

        // Always cache locally for standalone use
        const loc = await chrome.storage.local.get(["localSessions"]);
        const localSessions = loc.localSessions || {};
        localSessions[name] = { ...sessionObj, cookie_count: normalizedCookies.length, updated_at: Date.now() };
        await chrome.storage.local.set({ localSessions });

        const resp = await fetch(`${baseUrl}/api/v1/sessions/upload`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(sessionObj)
        });
        const json = await resp.json();
        if (!resp.ok) throw new Error(json.detail || `HTTP ${resp.status}`);
        sendResponse({ ok: true, session_name: name, cookie_count: normalizedCookies.length });
      } catch (err) {
        sendResponse({ ok: false, error: err.message });
      }
    })();
    return true;
  }

  if (msg?.type === "FLOWPILOT_OPEN_AND_PICK") {
    (async () => {
      try {
        const targetUrl = msg.url;
        if (!targetUrl || !/^https?:\/\//i.test(targetUrl)) {
          sendResponse({ ok: false, error: "Enter a valid http(s) URL first." });
          return;
        }
        const newTab = await chrome.tabs.create({ url: targetUrl, active: true });
        const onUpdated = (tabId, info) => {
          if (tabId === newTab.id && info.status === "complete") {
            chrome.tabs.onUpdated.removeListener(onUpdated);
            chrome.scripting.executeScript({ target: { tabId: newTab.id }, files: ["picker.js"] }).catch(() => {});
          }
        };
        chrome.tabs.onUpdated.addListener(onUpdated);
        sendResponse({ ok: true, tabId: newTab.id });
      } catch (err) {
        sendResponse({ ok: false, error: err.message });
      }
    })();
    return true;
  }

  if (msg?.type === "FLOWPILOT_SAVE_MAPPING") {
    (async () => {
      try {
        const raw = msg.payload || {};
        const mappingPayload = {
          domain: raw.domain,
          selector: raw.selector,
          profile_key: raw.profile_key,
          field_label: raw.field_label
        };

        // Save mapping locally first so standalone autofill works offline too
        const loc = await chrome.storage.local.get(["localMappings", "localProfiles"]);
        const localMappings = loc.localMappings || [];
        const idx = localMappings.findIndex(m => m.domain === mappingPayload.domain && m.selector === mappingPayload.selector);
        if (idx >= 0) localMappings[idx] = mappingPayload;
        else localMappings.push(mappingPayload);

        // If a custom field value was supplied, save the field into cached localProfiles too
        const localProfiles = loc.localProfiles || [];
        if (raw.profile_id && raw.field_value) {
          const lp = localProfiles.find(p => String(p.id) === String(raw.profile_id));
          if (lp) {
            lp.data = lp.data || {};
            lp.data[raw.profile_key] = raw.field_value;
          }
        }
        await chrome.storage.local.set({ localMappings, localProfiles });

        const baseUrl = await getServerUrl();
        const resp = await fetch(`${baseUrl}/api/v1/forms/mappings`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(mappingPayload)
        });
        const json = await resp.json();
        if (!resp.ok) throw new Error(json.detail || `HTTP ${resp.status}`);

        // Persist the field key/value into the backend persona DB
        let targetPid = (raw.profile_id && !String(raw.profile_id).startsWith("local_")) ? raw.profile_id : null;
        if (!targetPid) {
          const listRes = await fetch(`${baseUrl}/api/v1/profiles/`);
          if (listRes.ok) {
            const plist = await listRes.json();
            const defProf = plist.find(p => p.is_default) || plist[0];
            if (defProf) targetPid = defProf.id;
          }
        }

        let profileUpdated = false;
        if (targetPid) {
          const pRes = await fetch(`${baseUrl}/api/v1/profiles/${targetPid}`);
          if (pRes.ok) {
            const prof = await pRes.json();
            const curData = Object.assign({}, prof.data || {});
            const hasNewVal = raw.field_value !== null && raw.field_value !== undefined && String(raw.field_value).trim() !== "";
            if (hasNewVal || !(raw.profile_key in curData)) {
              curData[raw.profile_key] = hasNewVal ? String(raw.field_value).trim() : "";
              const putRes = await fetch(`${baseUrl}/api/v1/profiles/${targetPid}`, {
                method: "PUT",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ data: curData })
              });
              if (!putRes.ok) {
                const errJson = await putRes.json().catch(() => ({}));
                throw new Error(errJson.detail || `Profile update HTTP ${putRes.status}`);
              }
              profileUpdated = true;
              // Sync localProfiles cache with persisted DB state
              const lp = localProfiles.find(p => String(p.id) === String(targetPid));
              if (lp) lp.data = curData;
              await chrome.storage.local.set({ localProfiles });
            }
          }
        }

        sendResponse({ ok: true, data: json, profileUpdated });
      } catch (err) {
        // Still succeed locally if backend is offline
        sendResponse({ ok: true, offline: true, warning: err.message });
      }
    })();
    return true;
  }
});
