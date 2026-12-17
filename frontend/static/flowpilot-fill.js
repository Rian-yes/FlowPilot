/**
 * FlowPilot Smart Form Fill - Autonomous In-Page Injection Assistant
 * Lightweight, zero-dependency, shadow-DOM isolated in-page widget.
 * Injects a floating action bubble (⚡) and popover assistant to match & autofill
 * form fields with persona/resume data from the FlowPilot database.
 */
(function () {
    if (window.__FLOWPILOT_WIDGET_LOADED__) {
        console.log("[FlowPilot Fill] Widget already loaded in this window.");
        return;
    }
    window.__FLOWPILOT_WIDGET_LOADED__ = true;

    // Default fallback persona if offline or backend is unreachable
    const FALLBACK_PERSONA = {
        id: 1,
        name: "Alexander Wright (Staff Systems Architect)",
        data: {
            first_name: "Alexander",
            middle_name: "James",
            last_name: "Wright",
            preferred_name: "Alex",
            full_name: "Alexander James Wright",
            email: "alex.wright@flowpilot.dev",
            secondary_email: "alex.wright.personal@gmail.com",
            phone: "+1 (555) 345-6789",
            dob: "1994-08-14",
            gender: "Male (He/Him)",
            nationality: "United States",
            address: "100 California Street, Suite 1400",
            address2: "Floor 14, Unit B",
            city: "San Francisco",
            state: "California",
            zip_code: "94111",
            country: "United States",
            company: "Nexus Technologies Group",
            job_title: "Senior Staff Automation Architect",
            target_role: "Lead Distributed Systems & Automation Engineer",
            industry: "Software & Cloud Infrastructure",
            experience_years: "8+",
            employment_type: "Full-Time (Remote / Hybrid)",
            notice_period: "Immediate / 2 Weeks",
            current_salary: "$195,000 USD",
            expected_salary: "$225,000 USD",
            work_authorization: "US Citizen (No Sponsorship Required)",
            degree: "Master of Science in Computer Science",
            field_of_study: "Distributed Systems & Machine Learning",
            university: "University of California, Berkeley",
            graduation_year: "2018",
            gpa: "3.92 / 4.0",
            primary_skills: "Python, Go, TypeScript, Rust, C++",
            frameworks: "FastAPI, React, Playwright, Scrapling, Next.js, PyTorch",
            databases: "PostgreSQL, Redis, ClickHouse, SQLite, MongoDB",
            cloud_platforms: "AWS, Kubernetes, Docker, Terraform, GitHub Actions",
            certifications: "AWS Certified Solutions Architect Professional, CKA",
            website: "https://alexwright.dev",
            linkedin: "https://linkedin.com/in/alex-wright-dev",
            github: "https://github.com/alexwright",
            twitter: "https://x.com/alexwright_tech",
            skills: "Python, FastAPI, Playwright, Go, Kubernetes, TypeScript, PostgreSQL",
            summary: "Senior Staff Automation Architect with 8+ years specializing in resilient distributed web observers, high-throughput scraper pipelines, and deterministic Playwright browser orchestration.",
            cover_letter: "I am passionate about autonomous systems that bridge web data extraction with robust operational state tracking. With extensive experience architecting low-latency microservices and headless browser fleets, I am excited to contribute to FlowPilot's cutting-edge observation infrastructure.",
            key_achievement: "Architected an autonomous web state verification cluster processing 15M+ DOM updates daily with 99.98% uptime and real-time delta notifications."
        }
    };

    let allProfiles = [];
    let currentProfile = window.__FLOWPILOT_INITIAL_PROFILE__ || FALLBACK_PERSONA;
    let isOpen = false;
    let detectedMatches = [];

    // Semantic matching keywords
    const KEYWORD_MAP = {
        first_name: ["first_name", "firstname", "fname", "first-name", "given-name", "forename"],
        middle_name: ["middle_name", "mname", "middle_initial", "middle"],
        last_name: ["last_name", "lastname", "lname", "last-name", "family-name", "surname"],
        preferred_name: ["preferred_name", "nickname", "alias"],
        full_name: ["full_name", "fullname", "name", "candidate_name", "applicant", "contact_name", "your_name"],
        gender: ["gender", "pronouns", "sex"],
        dob: ["dob", "birth_date", "birthdate", "date_of_birth", "date of birth"],
        date_of_birth: ["dob", "birth_date", "birthdate", "date_of_birth", "date of birth"],
        nationality: ["nationality", "citizenship"],
        email: ["email", "e-mail", "mail", "user_email", "primary_email", "work_email"],
        secondary_email: ["secondary_email", "personal_email", "alt_email"],
        phone: ["phone", "tel", "mobile", "cell", "contact_number", "telephone", "phone_number"],
        address: ["address", "street", "addr", "address1", "street_address"],
        address2: ["address2", "apt", "suite", "unit", "line2", "apartment"],
        city: ["city", "town", "municipality"],
        state: ["state", "province", "region"],
        zip_code: ["zip", "postal", "postcode", "zip_code", "zipcode"],
        country: ["country", "nation"],
        company: ["company", "organization", "employer", "org", "current_company", "workplace", "current_employer"],
        job_title: ["job_title", "jobtitle", "title", "role", "position", "designation", "occupation", "current_role"],
        target_role: ["target_role", "desired_role", "applied_position", "desired_position", "role_applied"],
        industry: ["industry", "sector", "domain"],
        experience_years: ["experience_years", "years_experience", "total_experience", "exp_years", "experience"],
        employment_type: ["employment_type", "job_type", "work_type"],
        notice_period: ["notice_period", "notice", "availability", "start_date"],
        current_salary: ["current_salary", "current_comp", "present_salary", "current_compensation"],
        expected_salary: ["expected_salary", "desired_salary", "target_comp", "salary_expectation", "expected_comp"],
        work_authorization: ["work_authorization", "visa_status", "eligible_to_work", "authorization", "visa"],
        degree: ["degree", "highest_degree", "education_level", "qualification"],
        field_of_study: ["field_of_study", "major", "discipline", "branch", "specialization"],
        university: ["university", "college", "institution", "school", "alma_mater"],
        graduation_year: ["graduation_year", "grad_year", "year_graduated", "passing_year"],
        gpa: ["gpa", "grade", "percentage", "cgpa"],
        cgpa: ["cgpa", "gpa", "grade point"],
        abc_id: ["abc_id", "abc id", "academic bank"],
        roll_no: ["roll_no", "roll no", "roll number", "enrollment"],
        drivers_license: ["drivers_license", "driver license", "driving license", "dl no"],
        primary_skills: ["primary_skills", "core_skills", "languages", "programming_languages"],
        frameworks: ["frameworks", "libraries", "tech_frameworks"],
        databases: ["databases", "db_skills", "storage", "datastore"],
        cloud_platforms: ["cloud_platforms", "cloud", "devops_tools", "infrastructure", "devops"],
        certifications: ["certifications", "licenses", "certificates", "credentials"],
        website: ["website", "portfolio", "site", "url", "homepage", "web"],
        linkedin: ["linkedin", "li_url", "linkedin_profile"],
        github: ["github", "gh_url", "github_profile"],
        twitter: ["twitter", "x_handle", "twitter_url", "x_profile"],
        skills: ["skills", "technologies", "tech_stack", "stack"],
        summary: ["summary", "bio", "about", "about_me", "executive_summary", "description"],
        cover_letter: ["cover_letter", "cover", "statement", "why_hire", "motivation", "letter"],
        key_achievement: ["key_achievement", "accomplishment", "major_project", "project_highlight", "achievements"]
    };

    function normalizeDateISO(val) {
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
    }

    // Helper: Set native reactive value
    function setNativeValue(element, value) {
        if (!element || value === undefined || value === null) return;
        let valStr = String(value);

        if (element.tagName && element.tagName.toLowerCase() === 'input' && (element.getAttribute('type') || '').toLowerCase() === 'date') {
            valStr = normalizeDateISO(valStr);
        }

        if (element.isContentEditable || (element.getAttribute && element.getAttribute('role') === 'textbox')) {
            element.focus();
            element.textContent = valStr;
        } else if (element instanceof HTMLSelectElement) {
            let matched = false;
            for (let opt of element.options) {
                if (opt.value.toLowerCase() === valStr.toLowerCase() || opt.text.toLowerCase().includes(valStr.toLowerCase())) {
                    element.value = opt.value;
                    matched = true;
                    break;
                }
            }
            if (!matched && element.options.length > 0) {
                element.selectedIndex = 0;
            }
        } else {
            let prototype = window.HTMLInputElement.prototype;
            if (element instanceof HTMLTextAreaElement) {
                prototype = window.HTMLTextAreaElement.prototype;
            }
            const descriptor = Object.getOwnPropertyDescriptor(prototype, 'value');
            if (descriptor && descriptor.set) {
                descriptor.set.call(element, valStr);
            } else {
                element.value = valStr;
            }
        }

        element.dispatchEvent(new Event('focus', { bubbles: true }));
        element.dispatchEvent(new Event('input', { bubbles: true }));
        element.dispatchEvent(new Event('change', { bubbles: true }));
        element.dispatchEvent(new Event('blur', { bubbles: true }));

        // Add visual highlight
        highlightFilledElement(element);
    }

    // Highlight filled host element
    function highlightFilledElement(el) {
        const origOutline = el.style.outline;
        const origShadow = el.style.boxShadow;
        const origTransition = el.style.transition;

        el.style.transition = 'all 0.3s ease';
        el.style.outline = '2px solid #10b981';
        el.style.boxShadow = '0 0 12px rgba(16, 185, 129, 0.45)';

        setTimeout(() => {
            el.style.outline = origOutline;
            el.style.boxShadow = origShadow;
            el.style.transition = origTransition;
        }, 4000);
    }

    // Scan DOM for inputs
    function scanFormFields() {
        const root = document;
        const elements = Array.from(root.querySelectorAll('input, textarea, select'));
        const actionable = elements.filter(el => {
            // Exclude widgets or hidden
            if (el.closest('#flowpilot-floating-root')) return false;
            const type = (el.getAttribute('type') || 'text').toLowerCase();
            if (['hidden', 'submit', 'button', 'reset', 'image', 'file'].includes(type)) return false;
            if (el.disabled || el.readOnly) return false;
            const style = window.getComputedStyle(el);
            if (style.display === 'none' || style.visibility === 'hidden' || style.opacity === '0') return false;
            return true;
        });

        const pData = currentProfile.data || {};
        const matches = [];

        actionable.forEach((el, idx) => {
            const tag = el.tagName.toLowerCase();
            const type = (el.getAttribute('type') || (tag === 'textarea' ? 'textarea' : tag === 'select' ? 'select' : 'text')).toLowerCase();
            const name = (el.getAttribute('name') || '').toLowerCase();
            const id = (el.getAttribute('id') || '').toLowerCase();
            const placeholder = (el.getAttribute('placeholder') || '').toLowerCase();
            const ariaLabel = (el.getAttribute('aria-label') || '').toLowerCase();
            const autocomplete = (el.getAttribute('autocomplete') || '').toLowerCase();

            // Find label text
            let labelText = '';
            if (el.id) {
                const lbl = document.querySelector(`label[for="${el.id}"]`);
                if (lbl) labelText = lbl.innerText.trim().toLowerCase();
            }
            if (!labelText) {
                const parentLbl = el.closest('label');
                if (parentLbl) labelText = parentLbl.innerText.trim().toLowerCase();
            }

            const combined = `${name} ${id} ${placeholder} ${ariaLabel} ${autocomplete} ${labelText}`.toLowerCase();

            let matchedKey = null;
            let score = 0;

            for (const [key, keywords] of Object.entries(KEYWORD_MAP)) {
                if (!pData[key]) continue;
                for (const kw of keywords) {
                    if (combined.includes(kw)) {
                        // Word-boundary bonus
                        const regex = new RegExp(`\\b${kw}\\b`, 'i');
                        const curScore = regex.test(combined) ? 1.0 : 0.7;
                        if (curScore > score) {
                            score = curScore;
                            matchedKey = key;
                        }
                    }
                }
            }

            // Check custom user-defined profile keys (e.g., drivers_license, abc_id, passport)
            if (!matchedKey) {
                const normCombined = combined.replace(/[^a-z0-9]/g, '');
                for (const [customKey, customVal] of Object.entries(pData)) {
                    if (!customVal || KEYWORD_MAP[customKey]) continue;
                    const normKey = customKey.toLowerCase().replace(/[^a-z0-9]/g, '');
                    const spacedKey = customKey.toLowerCase().replace(/[_-]+/g, ' ').trim();
                    if ((normKey.length >= 3 && normCombined.includes(normKey)) || (spacedKey.length >= 3 && combined.includes(spacedKey))) {
                        matchedKey = customKey;
                        score = 0.9;
                        break;
                    }
                }
            }

            // Fallback for full_name if first_name / last_name didn't match and input is 'name'
            if (!matchedKey && pData.full_name && combined.includes('name') && !combined.includes('user') && !combined.includes('file')) {
                matchedKey = 'full_name';
                score = 0.65;
            }

            // Fallback for email input type
            if (!matchedKey && type === 'email' && pData.email) {
                matchedKey = 'email';
                score = 0.95;
            }

            // Fallback for tel input type
            if (!matchedKey && (type === 'tel' || combined.includes('phone')) && pData.phone) {
                matchedKey = 'phone';
                score = 0.95;
            }

            matches.push({
                element: el,
                index: idx,
                tag,
                type,
                name: el.getAttribute('name') || el.id || `field_${idx}`,
                matchedKey,
                value: matchedKey ? pData[matchedKey] : null,
                score
            });
        });

        detectedMatches = matches;
        return matches;
    }

    // Fetch live profiles from backend
    async function loadBackendProfiles() {
        const endpoints = [
            "/api/v1/profiles/",
            "http://127.0.0.1:8080/api/v1/profiles/",
            "http://localhost:8080/api/v1/profiles/"
        ];

        for (const ep of endpoints) {
            try {
                const res = await fetch(ep, { mode: 'cors' });
                if (res.ok) {
                    const data = await res.json();
                    if (Array.isArray(data) && data.length > 0) {
                        allProfiles = data;
                        if (!window.__FLOWPILOT_INITIAL_PROFILE__) {
                            const def = allProfiles.find(p => p.is_default) || allProfiles[0];
                            currentProfile = def;
                        }
                        return;
                    }
                }
            } catch (err) {
                // Ignore and try next endpoint
            }
        }

        // If fetch failed, use fallback
        if (allProfiles.length === 0) {
            allProfiles = [currentProfile];
        }
    }

    // Mount Shadow DOM Widget
    function createWidget() {
        let container = document.getElementById('flowpilot-floating-root');
        if (container) return;

        container = document.createElement('div');
        container.id = 'flowpilot-floating-root';
        container.style.cssText = 'all: initial; position: fixed; z-index: 2147483647; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;';
        document.body.appendChild(container);

        const shadow = container.attachShadow({ mode: 'open' });

        const style = document.createElement('style');
        style.textContent = `
            * { box-sizing: border-box; margin: 0; padding: 0; font-family: inherit; }

            .fp-fab-container {
                position: fixed;
                bottom: 24px;
                right: 24px;
                display: flex;
                flex-direction: column;
                align-items: flex-end;
                gap: 12px;
                z-index: 2147483647;
                user-select: none;
            }

            .fp-fab {
                width: 58px;
                height: 58px;
                border-radius: 29px;
                background: linear-gradient(135deg, #10b981 0%, #059669 100%);
                box-shadow: 0 10px 25px -5px rgba(16, 185, 129, 0.45), 0 8px 10px -6px rgba(5, 150, 105, 0.35);
                border: 2px solid rgba(255, 255, 255, 0.85);
                color: #ffffff;
                display: flex;
                align-items: center;
                justify-content: center;
                cursor: pointer;
                transition: all 0.25s cubic-bezier(0.4, 0, 0.2, 1);
                position: relative;
            }

            .fp-fab:hover {
                transform: scale(1.08) translateY(-2px);
                box-shadow: 0 14px 28px -4px rgba(16, 185, 129, 0.55), 0 10px 14px -5px rgba(5, 150, 105, 0.45);
            }

            .fp-fab:active {
                transform: scale(0.96);
            }

            .fp-fab svg {
                width: 28px;
                height: 28px;
                fill: currentColor;
                filter: drop-shadow(0 2px 4px rgba(0,0,0,0.15));
            }

            .fp-badge {
                position: absolute;
                top: -4px;
                right: -4px;
                background: #047857;
                color: #ffffff;
                font-size: 11px;
                font-weight: 700;
                min-width: 20px;
                height: 20px;
                padding: 0 5px;
                border-radius: 10px;
                display: flex;
                align-items: center;
                justify-content: center;
                border: 2px solid #ffffff;
                box-shadow: 0 2px 6px rgba(0,0,0,0.15);
            }

            .fp-popover {
                width: 360px;
                background: #ffffff;
                border: 1px solid #e2e8f0;
                border-radius: 20px;
                box-shadow: 0 20px 45px -10px rgba(0, 0, 0, 0.12), 0 4px 12px -2px rgba(0, 0, 0, 0.05), 0 0 0 1px rgba(0, 0, 0, 0.04);
                color: #1e293b;
                padding: 18px;
                display: none;
                flex-direction: column;
                gap: 14px;
                animation: fpFadeIn 0.2s cubic-bezier(0.16, 1, 0.3, 1) forwards;
            }

            .fp-popover.open {
                display: flex;
            }

            @keyframes fpFadeIn {
                from { opacity: 0; transform: translateY(12px) scale(0.96); }
                to { opacity: 1; transform: translateY(0) scale(1); }
            }

            .fp-header {
                display: flex;
                align-items: center;
                justify-content: space-between;
                border-bottom: 1px solid #f1f5f9;
                padding-bottom: 10px;
            }

            .fp-title-group {
                display: flex;
                align-items: center;
                gap: 8px;
            }

            .fp-icon-pill {
                width: 28px;
                height: 28px;
                border-radius: 8px;
                background: linear-gradient(135deg, #10b981, #059669);
                display: flex;
                align-items: center;
                justify-content: center;
                color: #ffffff;
            }

            .fp-icon-pill svg {
                width: 16px;
                height: 16px;
                fill: currentColor;
            }

            .fp-title {
                font-size: 14px;
                font-weight: 700;
                color: #0f172a;
            }

            .fp-subtitle {
                font-size: 11px;
                color: #64748b;
            }

            .fp-close-btn {
                background: transparent;
                border: none;
                color: #94a3b8;
                cursor: pointer;
                font-size: 16px;
                padding: 4px;
                border-radius: 6px;
                display: flex;
                align-items: center;
                justify-content: center;
                transition: all 0.15s;
            }

            .fp-close-btn:hover {
                color: #0f172a;
                background: #f1f5f9;
            }

            .fp-section-label {
                font-size: 11px;
                font-weight: 600;
                text-transform: uppercase;
                letter-spacing: 0.05em;
                color: #64748b;
                margin-bottom: 4px;
            }

            .fp-select {
                width: 100%;
                background: #f8fafc;
                border: 1px solid #cbd5e1;
                border-radius: 10px;
                color: #0f172a;
                font-size: 12px;
                font-weight: 500;
                padding: 8px 10px;
                outline: none;
                transition: border-color 0.2s, box-shadow 0.2s;
                cursor: pointer;
            }

            .fp-select:focus {
                border-color: #10b981;
                box-shadow: 0 0 0 3px rgba(16, 185, 129, 0.15);
            }

            .fp-persona-card {
                background: #f8fafc;
                border: 1px solid #e2e8f0;
                border-radius: 12px;
                padding: 10px;
                font-size: 11px;
                display: flex;
                flex-direction: column;
                gap: 4px;
            }

            .fp-persona-name {
                font-weight: 700;
                color: #047857;
                font-size: 12px;
            }

            .fp-persona-detail {
                color: #64748b;
                display: flex;
                align-items: center;
                gap: 6px;
                white-space: nowrap;
                overflow: hidden;
                text-overflow: ellipsis;
            }

            .fp-stats-bar {
                display: flex;
                align-items: center;
                justify-content: space-between;
                background: #f1f5f9;
                border: 1px solid #e2e8f0;
                border-radius: 8px;
                padding: 8px 12px;
                font-size: 11px;
            }

            .fp-stat-item {
                display: flex;
                flex-direction: column;
            }

            .fp-stat-num {
                font-size: 14px;
                font-weight: 700;
                color: #059669;
            }

            .fp-stat-label {
                font-size: 10px;
                color: #64748b;
            }

            .fp-matches-list {
                max-height: 120px;
                overflow-y: auto;
                background: #f8fafc;
                border: 1px solid #e2e8f0;
                border-radius: 8px;
                padding: 6px;
                display: flex;
                flex-direction: column;
                gap: 4px;
                font-size: 11px;
            }

            .fp-match-pill {
                display: flex;
                align-items: center;
                justify-content: space-between;
                padding: 4px 8px;
                border-radius: 6px;
                background: #ffffff;
                border: 1px solid #e2e8f0;
            }

            .fp-match-field {
                color: #334155;
                font-weight: 600;
                max-width: 130px;
                overflow: hidden;
                text-overflow: ellipsis;
                white-space: nowrap;
            }

            .fp-match-val {
                color: #059669;
                font-weight: 600;
                font-family: monospace;
                max-width: 140px;
                overflow: hidden;
                text-overflow: ellipsis;
                white-space: nowrap;
            }

            .fp-btn-primary {
                width: 100%;
                background: linear-gradient(135deg, #10b981 0%, #059669 100%);
                border: none;
                border-radius: 10px;
                color: #ffffff;
                font-size: 13px;
                font-weight: 700;
                padding: 10px 14px;
                cursor: pointer;
                display: flex;
                align-items: center;
                justify-content: center;
                gap: 8px;
                transition: all 0.2s;
                box-shadow: 0 4px 14px rgba(16, 185, 129, 0.35);
            }

            .fp-btn-primary:hover {
                transform: translateY(-1px);
                box-shadow: 0 6px 18px rgba(16, 185, 129, 0.45);
            }

            .fp-btn-primary:active {
                transform: scale(0.98);
            }

            .fp-action-row {
                display: flex;
                gap: 8px;
            }

            .fp-btn-secondary {
                flex: 1;
                background: #f8fafc;
                border: 1px solid #cbd5e1;
                border-radius: 8px;
                color: #334155;
                font-size: 11px;
                font-weight: 600;
                padding: 7px 10px;
                cursor: pointer;
                transition: all 0.15s;
                display: flex;
                align-items: center;
                justify-content: center;
                gap: 4px;
            }

            .fp-btn-secondary:hover {
                background: #e2e8f0;
                color: #0f172a;
            }

            .fp-toast {
                display: none;
                background: #ecfdf5;
                border: 1px solid #10b981;
                color: #065f46;
                font-size: 11px;
                font-weight: 600;
                border-radius: 8px;
                padding: 8px 10px;
                align-items: center;
                gap: 6px;
            }
        `;

        shadow.appendChild(style);

        const containerDiv = document.createElement('div');
        containerDiv.className = 'fp-fab-container';

        containerDiv.innerHTML = `
            <div id="fp-popover" class="fp-popover">
                <div class="fp-header">
                    <div class="fp-title-group">
                        <div class="fp-icon-pill">
                            <svg viewBox="0 0 24 24"><path d="M13 2L3 14h9l-1 8 10-12h-9l1-8z"/></svg>
                        </div>
                        <div>
                            <div class="fp-title">FlowPilot Smart Fill</div>
                            <div class="fp-subtitle">Autonomous In-Page Assistant</div>
                        </div>
                    </div>
                    <button id="fp-close" class="fp-close-btn" title="Close">✕</button>
                </div>

                <div>
                    <div class="fp-section-label">Active Persona Profile</div>
                    <select id="fp-profile-select" class="fp-select"></select>
                </div>

                <div id="fp-persona-preview" class="fp-persona-card">
                    <!-- Populated dynamically -->
                </div>

                <div class="fp-stats-bar">
                    <div class="fp-stat-item">
                        <span id="fp-stat-detected" class="fp-stat-num">0</span>
                        <span class="fp-stat-label">Inputs Found</span>
                    </div>
                    <div class="fp-stat-item">
                        <span id="fp-stat-matched" class="fp-stat-num">0</span>
                        <span class="fp-stat-label">Mapped Fields</span>
                    </div>
                    <div class="fp-stat-item">
                        <span id="fp-stat-rate" class="fp-stat-num">100%</span>
                        <span class="fp-stat-label">Match Rate</span>
                    </div>
                </div>

                <div id="fp-matches-container" class="fp-matches-list">
                    <!-- Populated dynamically -->
                </div>

                <div id="fp-toast" class="fp-toast">
                    <span>✓</span>
                    <span id="fp-toast-text">Filled inputs successfully!</span>
                </div>

                <button id="fp-fill-btn" class="fp-btn-primary">
                    <svg style="width:16px;height:16px;fill:currentColor" viewBox="0 0 24 24"><path d="M13 2L3 14h9l-1 8 10-12h-9l1-8z"/></svg>
                    <span>⚡ Auto-Fill Form Inputs</span>
                </button>

                <div class="fp-action-row">
                    <button id="fp-rescan-btn" class="fp-btn-secondary">🔄 Re-Scan</button>
                    <button id="fp-clear-btn" class="fp-btn-secondary">🧹 Clear Form</button>
                    <button id="fp-submit-btn" class="fp-btn-secondary">🚀 Submit</button>
                </div>
            </div>

            <div id="fp-fab-btn" class="fp-fab" title="FlowPilot Smart Form Autofill">
                <svg viewBox="0 0 24 24"><path d="M13 2L3 14h9l-1 8 10-12h-9l1-8z"/></svg>
                <div id="fp-badge" class="fp-badge">0</div>
            </div>
        `;

        shadow.appendChild(containerDiv);

        // Bind Shadow DOM Elements
        const popover = shadow.getElementById('fp-popover');
        const fabBtn = shadow.getElementById('fp-fab-btn');
        const closeBtn = shadow.getElementById('fp-close');
        const profileSelect = shadow.getElementById('fp-profile-select');
        const personaPreview = shadow.getElementById('fp-persona-preview');
        const fillBtn = shadow.getElementById('fp-fill-btn');
        const rescanBtn = shadow.getElementById('fp-rescan-btn');
        const clearBtn = shadow.getElementById('fp-clear-btn');
        const submitBtn = shadow.getElementById('fp-submit-btn');
        const toast = shadow.getElementById('fp-toast');
        const toastText = shadow.getElementById('fp-toast-text');
        const badge = shadow.getElementById('fp-badge');
        const statDetected = shadow.getElementById('fp-stat-detected');
        const statMatched = shadow.getElementById('fp-stat-matched');
        const statRate = shadow.getElementById('fp-stat-rate');
        const matchesContainer = shadow.getElementById('fp-matches-container');

        function updateUI() {
            // Update profile options
            profileSelect.innerHTML = '';
            allProfiles.forEach(p => {
                const opt = document.createElement('option');
                opt.value = p.id;
                opt.textContent = `${p.name}${p.is_default ? ' ★ (Default)' : ''}`;
                if (p.id === currentProfile.id) opt.selected = true;
                profileSelect.appendChild(opt);
            });

            // Update persona preview card
            const d = currentProfile.data || {};
            personaPreview.innerHTML = `
                <div class="fp-persona-name">${d.full_name || currentProfile.name}</div>
                <div class="fp-persona-detail">📧 ${d.email || 'No email'}</div>
                <div class="fp-persona-detail">💼 ${d.job_title || 'N/A'}${d.company ? ' at ' + d.company : ''}</div>
                <div class="fp-persona-detail">📍 ${[d.city, d.country].filter(Boolean).join(', ') || 'Global'}</div>
            `;

            // Scan and update stats
            const matches = scanFormFields();
            const matchedCount = matches.filter(m => m.matchedKey).length;

            badge.textContent = matchedCount > 0 ? matchedCount : matches.length;
            statDetected.textContent = matches.length;
            statMatched.textContent = matchedCount;
            statRate.textContent = matches.length > 0 ? `${Math.round((matchedCount / matches.length) * 100)}%` : '0%';

            // Populate matches preview
            matchesContainer.innerHTML = '';
            if (matches.length === 0) {
                matchesContainer.innerHTML = '<div style="color:#64748b;text-align:center;padding:12px;">No fillable input fields found on this page.</div>';
            } else {
                matches.forEach(m => {
                    const row = document.createElement('div');
                    row.className = 'fp-match-pill';
                    if (m.matchedKey) {
                        row.innerHTML = `
                            <span class="fp-match-field">${m.name}</span>
                            <span class="fp-match-val">→ ${m.value}</span>
                        `;
                    } else {
                        row.innerHTML = `
                            <span class="fp-match-field" style="color:#64748b;">${m.name}</span>
                            <span style="color:#64748b;font-size:10px;">Unmatched</span>
                        `;
                    }
                    matchesContainer.appendChild(row);
                });
            }
        }

        // Toggle popover
        fabBtn.addEventListener('click', () => {
            isOpen = !isOpen;
            if (isOpen) {
                popover.classList.add('open');
                updateUI();
            } else {
                popover.classList.remove('open');
            }
        });

        closeBtn.addEventListener('click', () => {
            isOpen = false;
            popover.classList.remove('open');
        });

        profileSelect.addEventListener('change', (e) => {
            const selectedId = parseInt(e.target.value);
            const found = allProfiles.find(p => p.id === selectedId);
            if (found) {
                currentProfile = found;
                updateUI();
            }
        });

        // Fill Form Action
        fillBtn.addEventListener('click', () => {
            const matches = scanFormFields();
            let filledCount = 0;

            matches.forEach(m => {
                if (m.matchedKey && m.value) {
                    setNativeValue(m.element, m.value);
                    filledCount++;
                }
            });

            toast.style.display = 'flex';
            toastText.textContent = `✓ Injected ${filledCount} field${filledCount === 1 ? '' : 's'} using '${currentProfile.name}'!`;
            setTimeout(() => {
                toast.style.display = 'none';
            }, 5000);
            updateUI();
        });

        // Clear Form Action
        clearBtn.addEventListener('click', () => {
            const matches = scanFormFields();
            matches.forEach(m => {
                setNativeValue(m.element, '');
            });
            toast.style.display = 'flex';
            toastText.textContent = `🧹 Cleared all form fields.`;
            setTimeout(() => {
                toast.style.display = 'none';
            }, 3000);
            updateUI();
        });

        // Re-scan
        rescanBtn.addEventListener('click', () => {
            updateUI();
        });

        // Submit Form
        submitBtn.addEventListener('click', () => {
            const matches = scanFormFields();
            if (matches.length > 0) {
                const firstEl = matches[0].element;
                const form = firstEl.closest('form');
                if (form) {
                    toast.style.display = 'flex';
                    toastText.textContent = `🚀 Submitting form...`;
                    setTimeout(() => form.requestSubmit ? form.requestSubmit() : form.submit(), 500);
                    return;
                }
            }
            alert("No HTML <form> element found wrapping the inputs.");
        });

        // Initial scan
        updateUI();

        // Listen for DOM mutations to refresh count
        const observer = new MutationObserver(() => {
            const matches = scanFormFields();
            const matchedCount = matches.filter(m => m.matchedKey).length;
            badge.textContent = matchedCount > 0 ? matchedCount : matches.length;
        });
        observer.observe(document.body, { childList: true, subtree: true });
    }

    // Initialize
    async function init() {
        await loadBackendProfiles();
        if (document.body) {
            createWidget();
        } else {
            window.addEventListener('DOMContentLoaded', createWidget);
        }
        console.log("[FlowPilot Fill] Autonomous In-Page Widget Initialized ⚡");
    }

    init();
})();
