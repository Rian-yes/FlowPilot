window.__FLOWPILOT_RUN_FILL__ = (pData, opts = {}) => {
  if (!pData || typeof pData !== "object") return { filled: 0, matched: 0, resumeAttached: false };
  const learnedMappings = Array.isArray(opts.learnedMappings) ? opts.learnedMappings : [];
  const resumePdfBase64 = opts.resumePdfBase64 || null;

  const ABBREVIATIONS = {
    dob: "date of birth", bday: "birthday", fname: "first name", lname: "last name",
    mname: "middle name", tel: "phone", ph: "phone", mob: "mobile", addr: "address",
    org: "organization", dept: "department", uni: "university", exp: "experience",
    pwd: "password", cgpa: "cumulative grade point average", gpa: "grade point average",
    dl: "drivers license", pin: "postal code", zip: "postal code"
  };

  const KEYWORD_MAP = {
    first_name: ["first_name", "firstname", "fname", "first-name", "given-name", "forename", "first name"],
    middle_name: ["middle_name", "middlename", "mname", "middle_initial", "middle name"],
    last_name: ["last_name", "lastname", "lname", "last-name", "family-name", "surname", "last name"],
    preferred_name: ["preferred_name", "preferred name", "nickname", "alias"],
    full_name: ["full_name", "fullname", "full name", "candidate_name", "applicant", "contact_name", "your_name"],
    gender: ["gender", "sex", "pronouns"],
    dob: ["dob", "birth_date", "birthdate", "date_of_birth", "date of birth", "birthday"],
    date_of_birth: ["dob", "birth_date", "birthdate", "date_of_birth", "date of birth", "birthday"],
    nationality: ["nationality", "citizenship"],
    email: ["email", "e-mail", "mail", "user_email", "primary_email", "work_email"],
    secondary_email: ["secondary_email", "secondary email", "personal_email", "alt_email"],
    phone: ["phone", "tel", "mobile", "cell", "contact_number", "telephone", "phone_number"],
    address: ["address line 1", "address_line_1", "street_address", "street", "address1", "current_address", "address"],
    address2: ["address line 2", "address_line_2", "address2", "apt", "suite", "unit", "apartment"],
    city: ["city", "town", "municipality"],
    state: ["state", "province", "region"],
    zip_code: ["zip", "postal", "postcode", "zip_code", "zipcode", "pincode"],
    country: ["country", "nation"],
    company: ["current company", "company", "organization", "employer", "org", "current_company"],
    job_title: ["current job title", "job_title", "jobtitle", "title", "role", "position", "designation", "occupation"],
    target_role: ["target role", "target_role", "desired_role", "desired position", "applied_position"],
    industry: ["industry", "sector", "domain"],
    experience_years: ["years of experience", "experience_years", "years_experience", "total_experience"],
    employment_type: ["employment type", "employment_type", "job_type", "work_type"],
    notice_period: ["notice period", "notice_period", "availability", "earliest start"],
    current_salary: ["current salary", "current_salary", "current annual compensation", "present_salary"],
    expected_salary: ["expected salary", "expected_salary", "expected base salary", "desired_salary"],
    work_authorization: ["work authorization", "work_authorization", "visa_status", "eligible_to_work"],
    degree: ["highest degree", "degree", "qualification", "education_level"],
    field_of_study: ["field of study", "field_of_study", "major", "discipline", "specialization"],
    university: ["university", "alma mater", "college", "institution", "school"],
    graduation_year: ["graduation year", "graduation_year", "grad_year", "passing_year"],
    gpa: ["gpa", "cgpa", "grade point", "academic standing"],
    cgpa: ["cgpa", "gpa", "grade point"],
    primary_skills: ["primary skills", "primary_skills", "primary programming", "core_skills"],
    frameworks: ["frameworks", "libraries", "tech_frameworks"],
    databases: ["databases", "db_skills", "storage engines"],
    cloud_platforms: ["cloud platforms", "cloud_platforms", "cloud", "devops"],
    certifications: ["certifications", "professional certifications", "certificates", "credentials"],
    skills: ["skills", "technologies", "tech_stack", "key_skills"],
    website: ["website", "portfolio", "url", "homepage", "web"],
    linkedin: ["linkedin", "linkedin profile", "linkedin_url", "profile_url"],
    github: ["github", "github profile", "github_url", "repo_url"],
    twitter: ["twitter", "twitter profile", "x handle", "x_profile"],
    summary: ["professional summary", "executive career summary", "summary", "bio", "about", "description"],
    cover_letter: ["cover letter", "cover_letter", "statement of purpose", "why", "motivation"],
    key_achievement: ["key achievement", "key_achievement", "major architectural accomplishment", "accomplishment"],
    abc_id: ["abc_id", "abc id", "academic bank of credits"],
    roll_no: ["roll_no", "roll no", "roll number", "enrollment"],
    drivers_license: ["drivers_license", "driver license", "driving license", "dl no", "dl number"]
  };

  const expandAbbr = (txt) => txt.toLowerCase().split(/[\s_\-/]+/).filter(Boolean).map(t => ABBREVIATIONS[t] || t).join(" ");
  const cleanStr = (s) => String(s || "").toLowerCase().replace(/[^a-z0-9]/g, "");

  const diceSimilarity = (a, b) => {
    const s1 = a.toLowerCase().trim(), s2 = b.toLowerCase().trim();
    if (!s1 || !s2) return 0;
    if (s1 === s2) return 1;
    if (s1.length < 2 || s2.length < 2) return 0;
    const bigrams = new Map();
    for (let i = 0; i < s1.length - 1; i++) {
      const bg = s1.slice(i, i + 2);
      bigrams.set(bg, (bigrams.get(bg) || 0) + 1);
    }
    let hits = 0;
    for (let i = 0; i < s2.length - 1; i++) {
      const bg = s2.slice(i, i + 2);
      const c = bigrams.get(bg) || 0;
      if (c > 0) { bigrams.set(bg, c - 1); hits++; }
    }
    return (2 * hits) / (s1.length + s2.length - 2);
  };

  const normalizeDateISO = (val) => {
    const s = String(val || "").trim();
    if (/^\d{4}-\d{2}-\d{2}$/.test(s)) return s;
    const dmy = s.match(/^(\d{1,2})[\/\-](\d{1,2})[\/\-](\d{4})$/);
    if (dmy) return `${dmy[3]}-${dmy[2].padStart(2, "0")}-${dmy[1].padStart(2, "0")}`;
    const parsed = new Date(s);
    if (!isNaN(parsed.getTime())) {
      const y = parsed.getFullYear(), m = String(parsed.getMonth() + 1).padStart(2, "0"), d = String(parsed.getDate()).padStart(2, "0");
      if (y > 1900 && y < 2100) return `${y}-${m}-${d}`;
    }
    return s;
  };

  const setNativeValue = (el, val) => {
    const strVal = String(val);
    const tag = el.tagName.toLowerCase();
    const proto = tag === "textarea" ? HTMLTextAreaElement.prototype : tag === "select" ? HTMLSelectElement.prototype : HTMLInputElement.prototype;
    const desc = Object.getOwnPropertyDescriptor(proto, "value");
    if (desc && desc.set) desc.set.call(el, strVal);
    else el.value = strVal;
    el.dispatchEvent(new Event("input", { bubbles: true }));
    el.dispatchEvent(new Event("change", { bubbles: true }));
    el.dispatchEvent(new Event("blur", { bubbles: true }));
  };

  const getFieldLabel = (el) => {
    const parts = [];
    if (el.id) {
      const lbl = document.querySelector(`label[for="${CSS.escape(el.id)}"]`);
      if (lbl) parts.push(lbl.innerText);
    }
    const parentLbl = el.closest("label");
    if (parentLbl) parts.push(parentLbl.innerText);
    if (el.getAttribute("aria-label")) parts.push(el.getAttribute("aria-label"));
    if (el.getAttribute("aria-labelledby")) {
      el.getAttribute("aria-labelledby").split(/\s+/).forEach(id => {
        const ref = document.getElementById(id);
        if (ref) parts.push(ref.innerText);
      });
    }
    const listitem = el.closest('[role="listitem"]');
    if (listitem) {
      const heading = listitem.querySelector('[role="heading"]');
      if (heading) parts.push(heading.innerText);
    }
    if (!parts.length && el.previousElementSibling) {
      const t = (el.previousElementSibling.innerText || "").trim();
      if (t.length <= 60) parts.push(t);
    }
    return parts.join(" ").trim();
  };

  // Collect inputs, selects, textareas, and ARIA textboxes/comboboxes/radiogroups
  const rawNodes = Array.from(document.querySelectorAll(
    'input, textarea, select, [role="textbox"], [role="combobox"], [contenteditable="true"], [role="radiogroup"]'
  )).filter(el => {
    if (el.offsetParent === null) return false;
    const t = (el.getAttribute("type") || "").toLowerCase();
    return !["hidden", "submit", "button", "reset", "file", "image"].includes(t);
  });

  // Deduplicate radio groups by name
  const seenRadioNames = new Set();
  const targets = [];
  for (const el of rawNodes) {
    const tag = el.tagName.toLowerCase();
    const type = (el.getAttribute("type") || "").toLowerCase();
    if (tag === "input" && type === "radio") {
      const rName = el.getAttribute("name") || el.id;
      if (rName && seenRadioNames.has(rName)) continue;
      if (rName) seenRadioNames.add(rName);
    }
    const labelText = getFieldLabel(el);
    const signal = [
      el.getAttribute("name") || "",
      el.id || "",
      el.getAttribute("placeholder") || "",
      el.getAttribute("aria-label") || "",
      el.getAttribute("autocomplete") || "",
      labelText
    ].join(" ").trim();
    targets.push({ el, tag, type, role: (el.getAttribute("role") || "").toLowerCase(), signal, autocomplete: (el.getAttribute("autocomplete") || "").toLowerCase() });
  }

  const profileKeys = Object.keys(pData).filter(k => pData[k] !== null && pData[k] !== undefined && String(pData[k]).trim() !== "");
  if (!targets.length || !profileKeys.length) return { filled: 0, matched: 0 };

  const scorePair = (t, key) => {
    const kl = key.toLowerCase();
    if (t.type === "email") {
      if (kl.includes("email") || kl.includes("mail")) return t.signal.toLowerCase().includes("email") ? 0.98 : 0.95;
      return 0;
    }
    if (t.type === "tel") {
      if (kl.includes("phone") || kl.includes("tel") || kl.includes("mobile") || kl.includes("contact")) return 0.96;
      return 0;
    }
    if (t.type === "password") {
      return (kl.includes("pass") || kl.includes("pwd")) ? 0.96 : 0;
    }
    if (t.autocomplete && t.autocomplete === key.replace(/_/g, "-")) return 1.0;

    const sigLow = t.signal.toLowerCase();
    const sigClean = cleanStr(t.signal);
    const keyClean = cleanStr(key);
    let best = 0;

    if (sigClean === keyClean) best = Math.max(best, 0.96);
    else if (keyClean.length >= 3 && sigClean.includes(keyClean)) best = Math.max(best, 0.88);

    const kws = KEYWORD_MAP[key] || [key.replace(/_/g, " ")];
    for (const kw of kws) {
      const kwClean = cleanStr(kw);
      if (sigClean === kwClean || new RegExp(`\\b${kw.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}\\b`, "i").test(sigLow)) {
        best = Math.max(best, 0.90);
      } else if (kwClean.length >= 4 && sigClean.includes(kwClean)) {
        best = Math.max(best, 0.76);
      }
    }

    const sim = diceSimilarity(expandAbbr(t.signal), expandAbbr(key));
    if (sim >= 0.72) best = Math.max(best, Math.min(0.86, sim));
    return best;
  };

  // Hungarian (Kuhn-Munkres) max-weight 1-to-1 assignment
  const hungarian = (mat) => {
    const nr = mat.length, nc = mat[0].length, n = Math.max(nr, nc);
    let maxV = 0;
    for (let r = 0; r < nr; r++) for (let c = 0; c < nc; c++) if (mat[r][c] > maxV) maxV = mat[r][c];
    const cost = Array.from({ length: n }, (_, r) => Array.from({ length: n }, (_, c) => maxV - (r < nr && c < nc ? mat[r][c] : 0)));
    const u = new Array(n + 1).fill(0), v = new Array(n + 1).fill(0), p = new Array(n + 1).fill(0), way = new Array(n + 1).fill(0);
    for (let i = 1; i <= n; i++) {
      p[0] = i; let j0 = 0;
      const minv = new Array(n + 1).fill(Infinity), used = new Array(n + 1).fill(false);
      do {
        used[j0] = true;
        const i0 = p[j0]; let delta = Infinity, j1 = 0;
        for (let j = 1; j <= n; j++) {
          if (!used[j]) {
            const cur = cost[i0 - 1][j - 1] - u[i0] - v[j];
            if (cur < minv[j]) { minv[j] = cur; way[j] = j0; }
            if (minv[j] < delta) { delta = minv[j]; j1 = j; }
          }
        }
        for (let j = 0; j <= n; j++) {
          if (used[j]) { u[p[j]] += delta; v[j] -= delta; } else { minv[j] -= delta; }
        }
        j0 = j1;
      } while (p[j0] !== 0);
      do { const j1 = way[j0]; p[j0] = p[j1]; j0 = j1; } while (j0 !== 0);
    }
    const out = new Map();
    for (let j = 1; j <= n; j++) if (p[j] > 0 && p[j] - 1 < nr && j - 1 < nc && mat[p[j] - 1][j - 1] > 0) out.set(p[j] - 1, j - 1);
    return out;
  };

  const matrix = targets.map(t => profileKeys.map(k => scorePair(t, k)));
  const assign = hungarian(matrix);

  let filled = 0, matched = 0, resumeAttached = false;

  // 0. Apply user-taught domain learned mappings first
  const learnedElements = new Set();
  for (const m of learnedMappings) {
    if (!m?.selector || !m?.profile_key || pData[m.profile_key] == null) continue;
    try {
      const el = document.querySelector(m.selector);
      if (!el || el.offsetParent === null) continue;
      learnedElements.add(el);
      matched++;
      const val = pData[m.profile_key];
      if (el.tagName.toLowerCase() === "select") setNativeValue(el, val);
      else if (el.isContentEditable || el.getAttribute("role") === "textbox") {
        el.focus(); el.textContent = String(val);
        el.dispatchEvent(new InputEvent("input", { bubbles: true, data: String(val) }));
      } else {
        const fv = (el.getAttribute("type") || "").toLowerCase() === "date" ? normalizeDateISO(val) : val;
        el.focus(); setNativeValue(el, fv);
      }
      el.style.outline = "2px solid rgba(56, 189, 248, 0.85)";
      setTimeout(() => { el.style.outline = ""; }, 1800);
      filled++;
    } catch (_) {}
  }

  targets.forEach((t, idx) => {
    if (learnedElements.has(t.el)) return;
    let col = assign.get(idx);
    let score = col !== undefined ? matrix[idx][col] : 0;

    // Fallback for confirmation/duplicate fields (e.g. Confirm Email)
    if (score < 0.5) {
      let bestK = -1, bestS = 0;
      profileKeys.forEach((_, ki) => { if (matrix[idx][ki] > bestS) { bestS = matrix[idx][ki]; bestK = ki; } });
      if (bestS >= 0.72) { col = bestK; score = bestS; }
    }
    if (col === undefined || score < 0.5) return;

    matched++;
    const key = profileKeys[col];
    const val = pData[key];
    const valLow = String(val).trim().toLowerCase();

    try {
      if (t.tag === "select") {
        const opts = Array.from(t.el.options);
        const found = opts.find(o => o.value.toLowerCase() === valLow || o.text.trim().toLowerCase() === valLow)
          || opts.find(o => o.text.trim().toLowerCase().includes(valLow) || (valLow.length >= 3 && valLow.includes(o.text.trim().toLowerCase())));
        if (found) { setNativeValue(t.el, found.value); filled++; }
      } else if (t.tag === "input" && t.type === "radio") {
        const rName = t.el.getAttribute("name");
        const group = rName ? Array.from(document.querySelectorAll(`input[type="radio"][name="${CSS.escape(rName)}"]`)) : [t.el];
        const hit = group.find(r => {
          const rl = getFieldLabel(r).toLowerCase();
          return r.value.toLowerCase() === valLow || rl === valLow || (valLow.length >= 2 && rl.includes(valLow));
        });
        if (hit) { hit.click(); filled++; }
      } else if (t.role === "radiogroup") {
        const opts = Array.from(t.el.querySelectorAll('[role="radio"]'));
        const hit = opts.find(o => {
          const lbl = (o.getAttribute("data-value") || o.getAttribute("aria-label") || o.innerText || "").trim().toLowerCase();
          return lbl === valLow || (valLow.length >= 2 && (lbl.includes(valLow) || valLow.includes(lbl)));
        }) || opts.find(o => {
          const lbl = (o.getAttribute("data-value") || o.getAttribute("aria-label") || o.innerText || "").trim().toLowerCase();
          if (lbl === "yes" && (valLow.includes("citizen") || valLow.includes("authorized") || valLow === "true")) return true;
          if (lbl === "no" && (valLow.includes("require") || valLow === "false")) return true;
          return false;
        });
        if (hit) { hit.click(); filled++; }
      } else if (t.tag === "input" && t.type === "checkbox") {
        const want = ["true", "yes", "1", "on"].includes(valLow);
        if (t.el.checked !== want) t.el.click();
        filled++;
      } else if (t.role === "textbox" || t.el.isContentEditable) {
        t.el.focus();
        t.el.textContent = String(val);
        t.el.dispatchEvent(new InputEvent("input", { bubbles: true, data: String(val) }));
        t.el.dispatchEvent(new Event("change", { bubbles: true }));
        filled++;
      } else if (t.role === "combobox") {
        t.el.click();
        const opt = Array.from(document.querySelectorAll('[role="option"]')).find(o => o.innerText.trim().toLowerCase().includes(valLow));
        if (opt) { opt.click(); filled++; }
      } else {
        const finalVal = t.type === "date" ? normalizeDateISO(val) : val;
        t.el.focus();
        setNativeValue(t.el, finalVal);
        filled++;
      }
      t.el.style.outline = "2px solid rgba(34, 197, 94, 0.7)";
      setTimeout(() => { t.el.style.outline = ""; }, 1800);
    } catch (_) {}
  });

  // Auto-attach stored Resume PDF to <input type="file"> if available
  if (resumePdfBase64) {
    try {
      const fileInputs = Array.from(document.querySelectorAll('input[type="file"]'));
      const targetFileInp = fileInputs.find(inp => {
        const sig = `${inp.name || ""} ${inp.id || ""} ${inp.accept || ""} ${getFieldLabel(inp)}`.toLowerCase();
        return sig.includes("resume") || sig.includes("cv") || sig.includes("pdf") || fileInputs.length === 1;
      });
      if (targetFileInp) {
        const binStr = atob(resumePdfBase64);
        const bytes = new Uint8Array(binStr.length);
        for (let i = 0; i < binStr.length; i++) bytes[i] = binStr.charCodeAt(i);
        const file = new File([bytes], "resume.pdf", { type: "application/pdf" });
        const dt = new DataTransfer();
        dt.items.add(file);
        targetFileInp.files = dt.files;
        targetFileInp.dispatchEvent(new Event("change", { bubbles: true }));
        resumeAttached = true;
        filled++;
      }
    } catch (_) {}
  }

  return { filled, matched, resumeAttached };
};
