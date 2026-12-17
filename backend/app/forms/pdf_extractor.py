import io
import logging
import re
from typing import Any, Dict, List, Optional
from pypdf import PdfReader

logger = logging.getLogger(__name__)

class PDFProfileExtractor:
    """Extracts structured persona and professional profile details from PDFs (resumes, CVs, bio sheets)."""

    CANONICAL_SKILLS = {
        "fastapi": "FastAPI",
        "javascript": "JavaScript",
        "typescript": "TypeScript",
        "postgresql": "PostgreSQL",
        "mysql": "MySQL",
        "mongodb": "MongoDB",
        "sqlite": "SQLite",
        "next.js": "Next.js",
        "node.js": "Node.js",
        "graphql": "GraphQL",
        "ci/cd": "CI/CD",
        "nlp": "NLP",
        "aws": "AWS",
        "azure": "Azure",
        "gcp": "GCP",
        "html": "HTML",
        "css": "CSS",
        "sql": "SQL",
        "git": "Git",
        "c++": "C++",
        "c#": "C#",
        "python": "Python",
        "docker": "Docker",
        "kubernetes": "Kubernetes",
        "redis": "Redis",
        "react": "React",
        "vue": "Vue",
        "angular": "Angular",
        "linux": "Linux",
        "playwright": "Playwright",
        "selenium": "Selenium",
    }

    # Common job titles
    KNOWN_ROLES = [
        "software engineer", "frontend developer", "backend developer", "full stack developer",
        "full stack engineer", "systems engineer", "devops engineer", "cloud architect",
        "data scientist", "data engineer", "machine learning engineer", "qa engineer",
        "automation engineer", "product manager", "project manager", "technical lead",
        "engineering manager", "security engineer", "mobile developer", "consultant"
    ]

    @classmethod
    def extract_text_from_pdf(cls, file_bytes: bytes) -> str:
        """Extracts complete plain text from PDF bytes."""
        try:
            stream = io.BytesIO(file_bytes)
            reader = PdfReader(stream)
            text_pages: List[str] = []
            for idx, page in enumerate(reader.pages):
                page_text = page.extract_text() or ""
                if page_text.strip():
                    text_pages.append(page_text.strip())
            return "\n\n".join(text_pages)
        except Exception as e:
            logger.error(f"Failed to extract text from PDF: {e}", exc_info=True)
            raise ValueError(f"Could not parse PDF file: {str(e)}")

    @classmethod
    def parse_profile(cls, raw_text: str) -> Dict[str, Any]:
        """Parses raw resume/CV text into structured persona profile fields."""
        lines = [line.strip() for line in raw_text.splitlines() if line.strip()]
        text_lower = raw_text.lower()

        # 1. Email extraction
        email_match = re.search(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b", raw_text)
        email = email_match.group(0).lower() if email_match else ""

        # 2. Phone extraction
        phone_match = re.search(
            r"(?:\+?\d{1,3}[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}|\+?\d{1,4}[-.\s]?\d{9,12}",
            raw_text
        )
        phone = phone_match.group(0).strip() if phone_match else ""

        # 3. Web & Social Links
        linkedin = ""
        li_match = re.search(r"(?:https?:\/\/)?(?:www\.)?linkedin\.com\/in\/([A-Za-z0-9_-]+)", raw_text, re.IGNORECASE)
        if li_match:
            linkedin = f"https://linkedin.com/in/{li_match.group(1)}"

        github = ""
        gh_match = re.search(r"(?:https?:\/\/)?(?:www\.)?github\.com\/([A-Za-z0-9_-]+)", raw_text, re.IGNORECASE)
        if gh_match:
            github = f"https://github.com/{gh_match.group(1)}"

        website = ""
        site_match = re.search(r"(?:https?:\/\/)?(?:www\.)?([A-Za-z0-9-]+\.(?:com|org|dev|io|tech|me|net))(?:\/[A-Za-z0-9_.-]*)*", raw_text, re.IGNORECASE)
        if site_match:
            cand = site_match.group(0)
            if "linkedin" not in cand.lower() and "github" not in cand.lower():
                website = cand if cand.startswith("http") else f"https://{cand}"

        # 4. Name extraction
        full_name = ""
        first_name = ""
        last_name = ""

        # Resume convention: Candidate's name is usually on the first 1-3 lines
        for line in lines[:5]:
            if ":" in line or "=" in line:
                continue
            clean_line = re.sub(r"[\d@\+\(\)\:\/\\]", "", line).strip()
            # Ignore headers like "Curriculum Vitae", "Resume", "Page 1"
            if clean_line.lower() in ("resume", "curriculum vitae", "cv", "portfolio", "profile"):
                continue
            words = clean_line.split()
            if 2 <= len(words) <= 4 and all(w[0].isupper() for w in words if len(w) > 0 and w.isalpha()):
                full_name = " ".join(words)
                first_name = words[0]
                last_name = " ".join(words[1:])
                break

        # Fallback for name if top lines didn't match: derive from email username
        if not full_name and email:
            uname = email.split("@")[0]
            parts = re.split(r"[._-]", uname)
            if len(parts) >= 2:
                first_name = parts[0].capitalize()
                last_name = parts[1].capitalize()
                full_name = f"{first_name} {last_name}"
            elif parts:
                first_name = parts[0].capitalize()
                full_name = first_name

        # 5. Job Title (match longest/most specific title first)
        job_title = ""
        for role in sorted(cls.KNOWN_ROLES, key=len, reverse=True):
            if role in text_lower:
                job_title = role.title()
                break

        # 6. Company
        company = ""
        company_match = re.search(
            r"(?:experience|employment|work history|at)\s*[:\n]\s*([A-Za-z0-9\s&.,'-]+?)(?:\s*[-–—]|\s*\(|\n)",
            raw_text,
            re.IGNORECASE
        )
        if company_match:
            cand_comp = company_match.group(1).strip()
            if 2 < len(cand_comp) < 40 and not any(kw in cand_comp.lower() for kw in ["summary", "skills", "education", "experience"]):
                company = cand_comp

        # 7. Location (City & Country)
        city = ""
        country = ""
        loc_match = re.search(
            r"\b([A-Za-z\s]+),\s*([A-Z]{2}|[A-Za-z\s]+)\b(?:\s*[-–—]\s*([A-Za-z\s]+))?",
            raw_text
        )
        if loc_match:
            c_cand = loc_match.group(1).strip()
            state_or_country = loc_match.group(2).strip()
            if 2 < len(c_cand) < 30 and not any(kw in c_cand.lower() for kw in ["phone", "email", "skills", "developer"]):
                city = c_cand
                country = state_or_country

        # 8. Skills
        detected_skills = []
        for sk, canonical in cls.CANONICAL_SKILLS.items():
            pattern = r"\b" + re.escape(sk) + r"\b"
            if re.search(pattern, text_lower):
                detected_skills.append(canonical)

        # 8b. Generic "Label: Value" & Academic/ID document extraction (Marksheets, IDs, etc.)
        extra_kv: Dict[str, str] = {}
        skip_labels = {"summary", "professional summary", "about me", "profile", "objective", "experience", "employment", "work history", "education", "skills"}
        label_aliases = {
            "name": "full_name",
            "student name": "full_name",
            "candidate name": "full_name",
            "applicant name": "full_name",
            "job": "job_title",
            "role": "job_title",
            "designation": "job_title",
            "dob": "date_of_birth",
            "d o b": "date_of_birth",
            "birth date": "date_of_birth",
            "date of birth": "date_of_birth",
            "driving license": "drivers_license",
            "driver s license": "drivers_license",
            "driver license": "drivers_license",
            "dl no": "drivers_license",
            "dl number": "drivers_license",
            "phone number": "phone",
            "mobile": "phone",
            "mobile no": "phone",
            "mobile number": "phone",
            "contact no": "phone",
            "contact number": "phone",
            "emails": "email",
            "email id": "email",
            "email address": "email",
            "e mail": "email",
            "current address": "address",
            "residential address": "address",
            "key skills": "skills",
            "abc number": "abc_id",
            "abc no": "abc_id",
            "roll number": "roll_no",
            "enrollment number": "enrollment_no",
            "enrolment no": "enrollment_no",
            "enrolment number": "enrollment_no",
        }
        known_multiword_keys = (
            r"Date\s+of\s+Birth|Marital\s+Status|Current\s+Address|Permanent\s+Address|"
            r"Known\s+Languages|Phone\s+Number|Mobile\s+Number|Key\s+Skills|Project\s+Link|"
            r"Team\s+Size|Father'?s?\s+Name|Mother'?s?\s+Name|Driver'?s?\s+Licen[cs]e|"
            r"ABC\s+ID|Roll\s+No\.?|Enrollment\s+No\.?|Student\s+Name|Candidate\s+Name|"
            r"Database\s+Management\s+Systems"
        )
        next_key_re = re.compile(
            rf"(?:[,|]\s*(?P<delim_k>[A-Za-z][A-Za-z0-9\s'/_.-]{{1,28}})|"
            rf"\s+(?P<known_k>{known_multiword_keys})|"
            rf"\s+(?P<short_k>[A-Z][A-Za-z0-9'/_-]{{1,18}}))\s*[:=](?!//)"
        )

        for line in lines:
            cur = line.strip()
            while cur:
                head = re.match(r"^([A-Za-z][A-Za-z0-9\s'/_.-]{1,32})\s*[:=](?!//)\s*(.+)$", cur)
                if not head:
                    break
                raw_lbl = head.group(1).strip()
                rest = head.group(2).strip()

                next_m = next_key_re.search(rest)
                if next_m:
                    raw_val = rest[:next_m.start()].strip().rstrip(",|")
                    cur = rest[next_m.start():].lstrip(" ,|")
                else:
                    raw_val = rest.rstrip(",|")
                    cur = ""

                if raw_lbl.lower() in ("http", "https"):
                    continue
                norm_lbl = re.sub(r"[^a-z0-9]+", " ", raw_lbl.lower()).strip()
                if not norm_lbl or norm_lbl in skip_labels or not raw_val or len(raw_val) > 100:
                    continue
                canon_key = label_aliases.get(norm_lbl, norm_lbl.replace(" ", "_"))
                if canon_key not in extra_kv:
                    extra_kv[canon_key] = raw_val

        # Also catch common academic/ID tokens even without ':' (e.g. "CGPA 8.9", "ABC ID 123456789012")
        id_patterns = [
            ("age", r"\bage\s*[:=\-]?\s*(\d{1,3})\b"),
            ("cgpa", r"\bcgpa\s*[:=\-]?\s*(\d+(?:\.\d{1,2})?)\b"),
            ("sgpa", r"\bsgpa\s*[:=\-]?\s*(\d+(?:\.\d{1,2})?)\b"),
            ("abc_id", r"\babc\s*id\s*(?:no\.?|number)?\s*[:=\-]?\s*([A-Z0-9-]{6,20})\b"),
            ("roll_no", r"\broll\s*(?:no\.?|number)\s*[:=\-]?\s*([A-Z0-9/-]{3,24})\b"),
            ("enrollment_no", r"\benroll?ment\s*(?:no\.?|number)\s*[:=\-]?\s*([A-Z0-9/-]{3,24})\b"),
            ("date_of_birth", r"\b(?:dob|date\s+of\s+birth)\s*[:=\-]?\s*(\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\d{4}[/-]\d{1,2}[/-]\d{1,2})\b"),
            ("drivers_license", r"\b(?:driver'?s?\s*licen[cs]e|dl\s*no\.?)\s*[:=\-]?\s*([A-Z0-9-]{5,24})\b"),
            ("passport", r"\bpassport\s*(?:no\.?|number)?\s*[:=\-]?\s*([A-Z0-9]{6,15})\b"),
        ]
        for key, pat in id_patterns:
            if key not in extra_kv:
                m = re.search(pat, raw_text, re.IGNORECASE)
                if m:
                    extra_kv[key] = m.group(1).strip()

        if not full_name and extra_kv.get("full_name"):
            full_name = extra_kv.pop("full_name")
            parts = full_name.split()
            first_name = parts[0] if parts else first_name
            last_name = " ".join(parts[1:]) if len(parts) > 1 else last_name
        else:
            extra_kv.pop("full_name", None)

        if not job_title and extra_kv.get("job_title"):
            job_title = extra_kv.pop("job_title")
        else:
            extra_kv.pop("job_title", None)

        if not email and extra_kv.get("email"):
            email = extra_kv.pop("email").lower()
        else:
            extra_kv.pop("email", None)

        if not phone and extra_kv.get("phone"):
            phone = extra_kv.pop("phone")
        else:
            extra_kv.pop("phone", None)

        # 9. Summary / Bio
        summary = ""
        summary_section = re.search(
            r"(?:summary|professional summary|about me|profile|objective)\s*[:\n]+([\s\S]{50,400}?)(?:\n\s*[A-Z][A-Za-z\s]{2,20}:|\n\n|\Z)",
            raw_text,
            re.IGNORECASE
        )
        if summary_section:
            summary = re.sub(r"\s+", " ", summary_section.group(1)).strip()
        else:
            # Fallback summary from first meaningful paragraph
            for para in raw_text.split("\n\n"):
                para_clean = re.sub(r"\s+", " ", para).strip()
                if len(para_clean) > 80 and not email in para_clean:
                    summary = para_clean[:300]
                    break

        result = {
            "full_name": full_name or "Personal Profile",
            "first_name": first_name or (full_name.split()[0] if full_name else "User"),
            "last_name": last_name or (" ".join(full_name.split()[1:]) if full_name and len(full_name.split()) > 1 else ""),
            "email": email,
            "phone": phone,
            "company": company,
            "job_title": job_title,
            "city": city,
            "country": country,
            "linkedin": linkedin,
            "github": github,
            "website": website,
            "skills": ", ".join(detected_skills),
            "summary": summary,
        }
        for k, v in extra_kv.items():
            if k not in result or not result[k]:
                result[k] = v
        return result

    @classmethod
    def extract_from_bytes(cls, file_bytes: bytes) -> Dict[str, Any]:
        """Convenience method accepting raw bytes and returning parsed dictionary."""
        text = cls.extract_text_from_pdf(file_bytes)
        parsed = cls.parse_profile(text)
        parsed["_raw_text_snippet"] = text[:500] if text else ""
        return parsed
