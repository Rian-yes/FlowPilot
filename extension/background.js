const DEFAULT_SERVER = "http://127.0.0.1:8080";

async function getServerUrl() {
  const res = await chrome.storage.local.get(["flowpilotServerUrl"]);
  return (res.flowpilotServerUrl || DEFAULT_SERVER).replace(/\/+$/, "");
}

chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (msg?.type === "FLOWPILOT_PICKER_DONE") {
    (async () => {
      try {
        const baseUrl = await getServerUrl();
        const d = msg.payload || {};
        const pending = await chrome.storage.local.get(["pendingMonitorConfig"]);
        const cfg = pending.pendingMonitorConfig || {};

        const mode = d.digits && (d.text || "").trim().length <= 25 ? "number" : "text";
        const extraction_schema = {
          mode,
          diff_mode: "added"
        };
        if (d.selector) extraction_schema.selector = d.selector;
        if (d.subtractive_selectors?.length) extraction_schema.subtractive_selectors = d.subtractive_selectors;
        if (d.pre_click_selector) extraction_schema.pre_click_selector = d.pre_click_selector;

        const targetPayload = {
          name: cfg.name || d.title || new URL(d.url).hostname,
          url: d.url,
          interval_minutes: Number(cfg.interval_minutes) || 15,
          session_name: cfg.session_name || null,
          extraction_schema
        };

        const resp = await fetch(`${baseUrl}/api/v1/targets/`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(targetPayload)
        });
        const json = await resp.json();
        if (!resp.ok) throw new Error(json.detail || `HTTP ${resp.status}`);
        sendResponse({ ok: true, message: `Target '${targetPayload.name}' registered!`, data: json });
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
        const resp = await fetch(`${baseUrl}/api/v1/sessions/upload`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            session_name: name,
            cookies: normalizedCookies,
            local_storage: localStorageData || {}
          })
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
});
