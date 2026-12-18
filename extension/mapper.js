(() => {
  if (window.__FLOWPILOT_EXT_MAPPER__) return;
  window.__FLOWPILOT_EXT_MAPPER__ = true;

  let activeSelector = "";
  let activeLabel = "";

  const bar = document.createElement("div");
  bar.id = "fp-ext-mapper-bar";
  bar.style.cssText = "position:fixed;top:12px;left:50%;transform:translateX(-50%);z-index:2147483647;background:#FF9800;color:#FFFFFF;border:2px solid #FFFFFF;border-radius:9999px;padding:7px 14px;font:600 12px system-ui,sans-serif;box-shadow:0 6px 20px rgba(0,0,0,0.22);display:flex;align-items:center;gap:10px;";
  bar.innerHTML = `<span>🎯 Teach FlowPilot: Click any missed form field</span><button id="fp-map-close" style="background:#FFFFFF;color:#E65100;border:none;border-radius:9999px;padding:4px 10px;cursor:pointer;font:600 11px system-ui;">✕ Exit</button>`;
  document.body.appendChild(bar);

  const box = document.createElement("div");
  box.style.cssText = "position:fixed;z-index:2147483646;pointer-events:none;border:2px solid #FF9800;background:rgba(255,152,0,0.16);border-radius:4px;display:none;";
  document.body.appendChild(box);

  const popover = document.createElement("div");
  popover.style.cssText = "position:fixed;top:56px;left:50%;transform:translateX(-50%);z-index:2147483647;background:#FFFFFF;color:#424242;border:2px solid #FF9800;border-radius:10px;padding:12px;width:320px;font:12.5px system-ui,sans-serif;box-shadow:0 12px 32px rgba(0,0,0,0.22);display:none;";
  document.body.appendChild(popover);

  const escHtml = (s) => String(s ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

  const fillTargetNow = (el, val) => {
    if (!el || val === null || val === undefined || String(val).trim() === "") return;
    let strVal = String(val);
    const tag = el.tagName.toLowerCase();
    const type = (el.getAttribute("type") || "").toLowerCase();
    const role = (el.getAttribute("role") || "").toLowerCase();

    if (type === "date") {
      const dmy = strVal.match(/^(\d{1,2})[\/\-](\d{1,2})[\/\-](\d{4})$/);
      if (dmy) strVal = `${dmy[3]}-${dmy[2].padStart(2, "0")}-${dmy[1].padStart(2, "0")}`;
      else if (!/^\d{4}-\d{2}-\d{2}$/.test(strVal)) {
        const dt = new Date(strVal);
        if (!isNaN(dt.getTime())) strVal = `${dt.getFullYear()}-${String(dt.getMonth() + 1).padStart(2, "0")}-${String(dt.getDate()).padStart(2, "0")}`;
      }
    }

    if (role === "radiogroup") {
      const vLow = strVal.trim().toLowerCase();
      const opts = Array.from(el.querySelectorAll('[role="radio"]'));
      const hit = opts.find(o => {
        const l = (o.getAttribute("data-value") || o.getAttribute("aria-label") || o.innerText || "").trim().toLowerCase();
        return l === vLow || (vLow.length >= 2 && (l.includes(vLow) || vLow.includes(l)));
      });
      if (hit) hit.click();
    } else if (role === "textbox" || el.isContentEditable) {
      el.focus();
      el.textContent = strVal;
      el.dispatchEvent(new InputEvent("input", { bubbles: true, data: strVal }));
      el.dispatchEvent(new Event("change", { bubbles: true }));
    } else {
      const proto = tag === "textarea" ? HTMLTextAreaElement.prototype : tag === "select" ? HTMLSelectElement.prototype : HTMLInputElement.prototype;
      const desc = Object.getOwnPropertyDescriptor(proto, "value");
      el.focus();
      if (tag === "select") {
        const opts = Array.from(el.options);
        const found = opts.find(o => o.value.toLowerCase() === strVal.toLowerCase() || o.text.trim().toLowerCase().includes(strVal.toLowerCase()));
        if (found) strVal = found.value;
      }
      if (desc && desc.set) desc.set.call(el, strVal);
      else el.value = strVal;
      el.dispatchEvent(new Event("input", { bubbles: true }));
      el.dispatchEvent(new Event("change", { bubbles: true }));
      el.dispatchEvent(new Event("blur", { bubbles: true }));
    }
  };

  const getSelector = (el) => {
    if (el.id) return "#" + CSS.escape(el.id);
    if (el.getAttribute("name")) return `${el.tagName.toLowerCase()}[name="${CSS.escape(el.getAttribute("name"))}"]`;
    const parts = [];
    let cur = el;
    while (cur && cur.nodeType === 1 && cur.tagName.toLowerCase() !== "html") {
      let part = cur.tagName.toLowerCase();
      if (cur.parentElement) {
        const sibs = Array.from(cur.parentElement.children).filter(c => c.tagName === cur.tagName);
        if (sibs.length > 1) part += `:nth-of-type(${sibs.indexOf(cur) + 1})`;
      }
      parts.unshift(part);
      if (cur.id) { parts[0] = "#" + CSS.escape(cur.id); break; }
      cur = cur.parentElement;
      if (parts.length >= 4) break;
    }
    return parts.join(" > ");
  };

  const cleanup = () => {
    bar.remove(); box.remove(); popover.remove();
    window.__FLOWPILOT_EXT_MAPPER__ = false;
  };
  bar.querySelector("#fp-map-close").addEventListener("click", cleanup);

  document.addEventListener("mousemove", e => {
    if (!window.__FLOWPILOT_EXT_MAPPER__ || popover.style.display === "block") return;
    const el = document.elementFromPoint(e.clientX, e.clientY);
    if (!el || bar.contains(el)) return;
    const target = el.closest('input, textarea, select, [role="textbox"], [role="combobox"], [contenteditable="true"], [role="radiogroup"]');
    if (!target) { box.style.display = "none"; return; }
    const r = target.getBoundingClientRect();
    box.style.display = "block";
    box.style.left = r.left + "px"; box.style.top = r.top + "px";
    box.style.width = r.width + "px"; box.style.height = r.height + "px";
  }, true);

  document.addEventListener("click", async e => {
    if (!window.__FLOWPILOT_EXT_MAPPER__) return;
    const el = document.elementFromPoint(e.clientX, e.clientY);
    if (!el || bar.contains(el) || popover.contains(el)) return;
    const target = el.closest('input, textarea, select, [role="textbox"], [role="combobox"], [contenteditable="true"], [role="radiogroup"]');
    if (!target) return;

    e.preventDefault(); e.stopPropagation();
    activeSelector = getSelector(target);
    const listitem = target.closest('[role="listitem"]');
    const heading = listitem ? listitem.querySelector('[role="heading"]')?.innerText : "";
    activeLabel = heading || target.getAttribute("aria-label") || target.getAttribute("placeholder") || target.getAttribute("name") || target.id || activeSelector;

    const stored = await chrome.storage.local.get(["pendingMapProfileKeys", "pendingMapProfileId", "pendingMapProfileData"]);
    const keys = stored.pendingMapProfileKeys || ["full_name", "email", "phone", "date_of_birth", "abc_id", "drivers_license"];
    const profileId = stored.pendingMapProfileId || null;
    const pData = stored.pendingMapProfileData || {};

    // Suggest normalized field name from the form label if not already filled
    const suggested = activeLabel.toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, "").slice(0, 40);
    const defaultVal = (target.value || target.textContent || "").trim() || (pData[suggested] != null ? String(pData[suggested]) : "");

    popover.innerHTML = `
      <div style="font-weight:700;margin-bottom:4px;color:#E65100;">Map Field (Type or Pick Key)</div>
      <div style="font-size:11px;color:#757575;margin-bottom:8px;word-break:break-all;">${escHtml(activeLabel)} (${escHtml(activeSelector)})</div>
      <label style="display:block;font-size:11px;color:#757575;margin-bottom:3px;font-weight:600;">Field Key (select or type new)</label>
      <input id="fp-map-key" list="fp-map-datalist" value="${escHtml(keys.includes(suggested) ? suggested : (suggested || keys[0] || ""))}" placeholder="e.g. abc_id, github, cgpa" style="width:100%;padding:7px;border-radius:6px;background:#FFFFFF;color:#424242;border:1px solid #E0E0E0;margin-bottom:8px;box-sizing:border-box;" />
      <datalist id="fp-map-datalist">
        ${keys.map(k => `<option value="${escHtml(k)}"></option>`).join("")}
      </datalist>
      <label style="display:block;font-size:11px;color:#757575;margin-bottom:3px;font-weight:600;">Value to Save in Persona (optional)</label>
      <input id="fp-map-val" value="${escHtml(defaultVal)}" placeholder="Leave blank if already in persona" style="width:100%;padding:7px;border-radius:6px;background:#FFFFFF;color:#424242;border:1px solid #E0E0E0;margin-bottom:10px;box-sizing:border-box;" />
      <div style="display:flex;gap:6px;justify-content:flex-end;">
        <button id="fp-map-cancel" style="padding:6px 10px;border:1px solid #E0E0E0;border-radius:6px;background:#FAFAFA;color:#616161;cursor:pointer;">Cancel</button>
        <button id="fp-map-save" style="padding:6px 10px;border:none;border-radius:6px;background:#FF9800;color:#FFFFFF;font-weight:700;cursor:pointer;">Save Mapping</button>
      </div>
    `;
    popover.style.display = "block";
    popover.querySelector("#fp-map-key").focus();
    popover.querySelector("#fp-map-cancel").onclick = () => { popover.style.display = "none"; };
    popover.querySelector("#fp-map-save").onclick = () => {
      const pKey = popover.querySelector("#fp-map-key").value.trim();
      const pVal = popover.querySelector("#fp-map-val").value.trim();
      if (!pKey) return;
      chrome.runtime.sendMessage({
        type: "FLOWPILOT_SAVE_MAPPING",
        payload: {
          domain: window.location.hostname,
          selector: activeSelector,
          profile_key: pKey,
          field_label: activeLabel,
          profile_id: profileId,
          field_value: pVal || null
        }
      }, async (res) => {
        if (res?.ok) {
          if (!keys.includes(pKey)) {
            keys.push(pKey);
            await chrome.storage.local.set({ pendingMapProfileKeys: keys });
          }
          const resolvedVal = pVal || (pData[pKey] != null ? String(pData[pKey]) : "");
          if (resolvedVal) {
            pData[pKey] = resolvedVal;
            await chrome.storage.local.set({ pendingMapProfileData: pData });
            fillTargetNow(target, resolvedVal);
          }
          target.style.outline = "2px solid #22c55e";
          popover.style.display = "none";
          bar.querySelector("span").textContent = res.offline
            ? `⚠ Saved locally only (${res.warning || "backend offline"})`
            : (res.profileUpdated ? `✓ Saved ${pKey} to DB & filled` : `✓ Saved mapping ${pKey}`);
        }
      });
    };
  }, true);
})();
