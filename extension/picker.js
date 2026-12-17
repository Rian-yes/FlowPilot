(() => {
  if (window.__FLOWPILOT_EXT_PICKER__) {
    const existing = document.getElementById("fp-ext-picker-bar");
    if (existing) existing.style.display = "flex";
    return;
  }
  window.__FLOWPILOT_EXT_PICKER__ = true;

  let mode = "target";
  let targetSelector = "";
  let targetText = "";
  let targetDigits = "";
  const ignoreSelectors = [];
  let preClickSelector = "";
  const markedNodes = [];

  const bar = document.createElement("div");
  bar.id = "fp-ext-picker-bar";
  bar.style.cssText = "position:fixed;top:12px;left:50%;transform:translateX(-50%);z-index:2147483647;background:#0f172a;color:#f8fafc;border:2px solid #38bdf8;border-radius:9999px;padding:6px 12px;font:600 12px/1.3 system-ui,sans-serif;box-shadow:0 10px 28px rgba(0,0,0,0.45);display:flex;align-items:center;gap:6px;white-space:nowrap;";

  const mkBtn = (label, bg) => {
    const b = document.createElement("button");
    b.type = "button";
    b.textContent = label;
    b.style.cssText = `background:${bg};color:#fff;border:1px solid rgba(255,255,255,0.18);border-radius:9999px;padding:5px 10px;font:600 12px system-ui,sans-serif;cursor:pointer;`;
    return b;
  };

  const btnBrowse = mkBtn("🌐 Browse", "#1e293b");
  const btnTarget = mkBtn("🎯 Target", "#16a34a");
  const btnIgnore = mkBtn("🚫 Ignore", "#1e293b");
  const btnPre = mkBtn("👆 Pre-Click", "#1e293b");
  const btnClear = mkBtn("↺ Clear", "#1e293b");
  const btnDone = mkBtn("✅ Save Target", "#0284c7");
  const btnClose = mkBtn("✕", "#334155");

  const info = document.createElement("span");
  info.style.cssText = "color:#94a3b8;font-weight:500;margin:0 4px;";
  info.textContent = "Click target element";

  bar.append(btnBrowse, btnTarget, btnIgnore, btnPre, info, btnClear, btnDone, btnClose);
  (document.body || document.documentElement).appendChild(bar);

  const box = document.createElement("div");
  box.id = "fp-ext-picker-box";
  box.style.cssText = "position:fixed;z-index:2147483646;pointer-events:none;border:2px solid #22c55e;background:rgba(34,197,94,0.16);border-radius:4px;display:none;";
  (document.body || document.documentElement).appendChild(box);

  const syncUI = () => {
    btnBrowse.style.background = mode === "browse" ? "#0284c7" : "#1e293b";
    btnTarget.style.background = mode === "target" ? "#16a34a" : "#1e293b";
    btnIgnore.style.background = mode === "ignore" ? "#dc2626" : "#1e293b";
    btnPre.style.background = mode === "preclick" ? "#d97706" : "#1e293b";
    if (mode === "browse") box.style.display = "none";
    box.style.borderColor = mode === "ignore" ? "#ef4444" : mode === "preclick" ? "#f59e0b" : "#22c55e";
    box.style.background = mode === "ignore" ? "rgba(239,68,68,0.16)" : mode === "preclick" ? "rgba(245,158,11,0.18)" : "rgba(34,197,94,0.16)";

    const parts = [];
    if (targetSelector) parts.push("Target✓");
    if (ignoreSelectors.length) parts.push(`Ignore(${ignoreSelectors.length})`);
    if (preClickSelector) parts.push("Pre-Click✓");
    info.textContent = parts.length ? parts.join(" · ") : "Click element to pick";
  };

  const cleanup = () => {
    while (markedNodes.length) {
      const m = markedNodes.pop();
      m.el.style.outline = m.prevOutline;
    }
    bar.remove();
    box.remove();
    window.__FLOWPILOT_EXT_PICKER__ = false;
  };

  const setMode = (next) => { mode = (mode === next && next !== "browse") ? "browse" : next; syncUI(); };
  btnBrowse.addEventListener("click", e => { e.preventDefault(); e.stopPropagation(); setMode("browse"); }, true);
  btnTarget.addEventListener("click", e => { e.preventDefault(); e.stopPropagation(); setMode("target"); }, true);
  btnIgnore.addEventListener("click", e => { e.preventDefault(); e.stopPropagation(); setMode("ignore"); }, true);
  btnPre.addEventListener("click", e => { e.preventDefault(); e.stopPropagation(); setMode("preclick"); }, true);
  btnClose.addEventListener("click", e => { e.preventDefault(); e.stopPropagation(); cleanup(); }, true);

  btnClear.addEventListener("click", e => {
    e.preventDefault(); e.stopPropagation();
    targetSelector = ""; targetText = ""; targetDigits = "";
    ignoreSelectors.length = 0; preClickSelector = "";
    while (markedNodes.length) {
      const m = markedNodes.pop();
      m.el.style.outline = m.prevOutline;
    }
    syncUI();
  }, true);

  btnDone.addEventListener("click", e => {
    e.preventDefault(); e.stopPropagation();
    btnDone.textContent = "Saving…";
    btnDone.disabled = true;
    chrome.runtime.sendMessage({
      type: "FLOWPILOT_PICKER_DONE",
      payload: {
        url: window.location.href,
        title: document.title,
        selector: targetSelector,
        subtractive_selectors: ignoreSelectors,
        pre_click_selector: preClickSelector,
        text: targetText,
        digits: targetDigits
      }
    }, (res) => {
      if (res?.ok) {
        info.textContent = "✓ Saved to FlowPilot!";
        setTimeout(cleanup, 900);
      } else {
        btnDone.textContent = "✅ Save Target";
        btnDone.disabled = false;
        info.textContent = `Error: ${res?.error || "Failed"}`;
      }
    });
  }, true);

  const getSelector = (el, preferClassOnly = false) => {
    if (!el || el.nodeType !== 1) return "";
    if (el.id) return "#" + CSS.escape(el.id);
    if (preferClassOnly && el.classList?.length) {
      const cls = Array.from(el.classList).filter(c => !c.startsWith("css-")).slice(0, 2);
      if (cls.length) return el.tagName.toLowerCase() + cls.map(c => "." + CSS.escape(c)).join("");
    }
    const parts = [];
    let cur = el;
    while (cur && cur.nodeType === 1 && cur.tagName.toLowerCase() !== "html") {
      let part = cur.tagName.toLowerCase();
      if (cur.classList?.length) {
        part += Array.from(cur.classList).slice(0, 2).map(c => "." + CSS.escape(c)).join("");
      }
      const parent = cur.parentElement;
      if (parent) {
        const siblings = Array.from(parent.children).filter(c => c.tagName === cur.tagName);
        if (siblings.length > 1) part += `:nth-of-type(${siblings.indexOf(cur) + 1})`;
      }
      parts.unshift(part);
      if (cur.id) { parts[0] = "#" + CSS.escape(cur.id); break; }
      cur = parent;
      if (parts.length >= 4) break;
    }
    return parts.join(" > ") || el.tagName.toLowerCase();
  };

  document.addEventListener("mousemove", e => {
    if (!window.__FLOWPILOT_EXT_PICKER__ || mode === "browse") return;
    const el = document.elementFromPoint(e.clientX, e.clientY);
    if (!el || bar.contains(el) || el.id === "fp-ext-picker-box") return;
    const r = el.getBoundingClientRect();
    box.style.display = "block";
    box.style.left = r.left + "px";
    box.style.top = r.top + "px";
    box.style.width = r.width + "px";
    box.style.height = r.height + "px";
  }, true);

  document.addEventListener("click", e => {
    if (!window.__FLOWPILOT_EXT_PICKER__ || mode === "browse") return;
    const el = document.elementFromPoint(e.clientX, e.clientY);
    if (!el || bar.contains(el) || el.id === "fp-ext-picker-box") return;

    if (mode === "preclick") {
      preClickSelector = getSelector(el);
      markedNodes.push({ el, prevOutline: el.style.outline });
      el.style.outline = "2px dashed #f59e0b";
      mode = "browse";
      syncUI();
      return;
    }

    e.preventDefault();
    e.stopPropagation();

    if (mode === "target") {
      targetSelector = getSelector(el);
      targetText = (el.innerText || el.textContent || "").trim().slice(0, 200);
      const m = targetText.match(/[-+]?\d[\d,.]*/);
      targetDigits = m ? m[0] : "";
      markedNodes.push({ el, prevOutline: el.style.outline });
      el.style.outline = "2px solid #22c55e";
      syncUI();
    } else if (mode === "ignore") {
      const ig = getSelector(el, true);
      if (ig && !ignoreSelectors.includes(ig)) {
        ignoreSelectors.push(ig);
        try {
          document.querySelectorAll(ig).forEach(n => {
            markedNodes.push({ el: n, prevOutline: n.style.outline });
            n.style.outline = "2px solid #ef4444";
          });
        } catch (_) {}
      }
      syncUI();
    }
  }, true);

  syncUI();
})();
