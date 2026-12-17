import re
from typing import Any, Dict, List, Optional, Tuple
from app.forms.schemas import FieldMatch, FormFieldInfo

class FormMatcher:
    """Matches form input fields against user profile data using semantic heuristic scoring."""

    # Heuristic dictionary mapping profile keys to indicator patterns
    PATTERNS: Dict[str, List[str]] = {
        "email": ["email", "e-mail", "mail", "email_address", "user_email"],
        "phone": ["phone", "tel", "telephone", "mobile", "cell", "phone_number", "contact_number", "contact_no"],
        "first_name": ["first_name", "firstname", "fname", "given-name", "first name", "forename"],
        "last_name": ["last_name", "lastname", "lname", "family-name", "last name", "surname"],
        "full_name": ["full_name", "fullname", "name", "your_name", "applicant_name", "contact_name", "candidate_name", "client_name"],
        "address": ["address", "street", "street_address", "address_line_1", "address1", "billing_address", "shipping_address"],
        "city": ["city", "town", "municipality", "locality"],
        "state": ["state", "province", "region"],
        "zip_code": ["zip", "zipcode", "postal", "postal_code", "pincode", "pin"],
        "country": ["country", "nation"],
        "company": ["company", "organization", "employer", "workplace", "org", "company_name"],
        "job_title": ["job_title", "title", "role", "position", "designation", "occupation"],
        "linkedin": ["linkedin", "linkedin_url", "profile_url"],
        "github": ["github", "github_url", "repo_url"],
        "website": ["website", "portfolio", "url", "homepage", "web"],
        "summary": ["message", "notes", "comments", "bio", "summary", "cover_letter", "description", "about", "details", "feedback"],
        "username": ["username", "user", "login", "handle", "account"],
        "password": ["password", "pass", "pwd", "secret"],
        "date_of_birth": ["date_of_birth", "dob", "date of birth", "birth_date", "birthdate", "birthday"],
        "dob": ["dob", "date_of_birth", "date of birth", "birth_date", "birthdate", "birthday"],
        "gender": ["gender", "sex", "pronouns"],
        "cgpa": ["cgpa", "gpa", "grade_point"],
        "abc_id": ["abc_id", "abc id", "academic bank of credits"],
        "roll_no": ["roll_no", "roll no", "roll number", "enrollment_no", "enrollment no"],
        "drivers_license": ["drivers_license", "driver license", "driving license", "dl_no", "dl number"],
    }

    AUTOCOMPLETE_MAP: Dict[str, str] = {
        "given-name": "first_name",
        "family-name": "last_name",
        "name": "full_name",
        "email": "email",
        "tel": "phone",
        "tel-national": "phone",
        "street-address": "address",
        "address-line1": "address",
        "address-level2": "city",
        "address-level1": "state",
        "postal-code": "zip_code",
        "country-name": "country",
        "country": "country",
        "organization": "company",
        "organization-title": "job_title",
        "url": "website",
        "username": "username",
        "current-password": "password",
        "new-password": "password",
    }

    @classmethod
    def match_fields(cls, fields: List[FormFieldInfo], profile: Dict[str, Any]) -> List[FieldMatch]:
        """Matches a list of detected form fields against the given profile dictionary."""
        matches: List[FieldMatch] = []
        normalized_profile = {cls._clean_str(k): (k, v) for k, v in profile.items() if v is not None}

        for field in fields:
            match = cls.match_single_field(field, profile, normalized_profile)
            matches.append(match)

        return matches

    @classmethod
    def match_single_field(
        cls, field: FormFieldInfo, raw_profile: Dict[str, Any], normalized_profile: Dict[str, Tuple[str, Any]]
    ) -> FieldMatch:
        # Check 1: HTML5 Autocomplete attribute (highest confidence)
        if field.autocomplete:
            clean_ac = field.autocomplete.lower().strip()
            if clean_ac in cls.AUTOCOMPLETE_MAP:
                profile_key = cls.AUTOCOMPLETE_MAP[clean_ac]
                val = cls._get_profile_value(profile_key, raw_profile)
                if val is not None:
                    return FieldMatch(
                        field=field,
                        matched_profile_key=profile_key,
                        value_to_fill=val,
                        confidence=1.0,
                        match_reason=f"HTML5 autocomplete='{clean_ac}'",
                    )

        # Check 2: Input type matches (e.g. type="email", type="tel", type="url", type="password")
        if field.type == "email":
            val = cls._get_profile_value("email", raw_profile)
            if val is not None:
                return FieldMatch(
                    field=field,
                    matched_profile_key="email",
                    value_to_fill=val,
                    confidence=0.98,
                    match_reason="HTML input type='email'",
                )

        if field.type == "tel":
            val = cls._get_profile_value("phone", raw_profile)
            if val is not None:
                return FieldMatch(
                    field=field,
                    matched_profile_key="phone",
                    value_to_fill=val,
                    confidence=0.95,
                    match_reason="HTML input type='tel'",
                )

        if field.type == "password":
            val = cls._get_profile_value("password", raw_profile)
            if val is not None:
                return FieldMatch(
                    field=field,
                    matched_profile_key="password",
                    value_to_fill=val,
                    confidence=0.95,
                    match_reason="HTML input type='password'",
                )

        # Check 3: Semantic heuristic matching against name, id, label, and placeholder
        best_key: Optional[str] = None
        best_score = 0.0
        best_reason = ""

        # Candidates to score: field.name, field.field_id, field.label, field.placeholder
        texts_to_score = [
            (field.name or "", 1.0, "name"),
            (field.field_id or "", 0.95, "id"),
            (field.label or "", 0.90, "label"),
            (field.placeholder or "", 0.80, "placeholder"),
        ]

        for text, weight, src_name in texts_to_score:
            if not text:
                continue
            clean_text = cls._clean_str(text)

            # Check direct exact or substring match with custom profile keys
            if clean_text in normalized_profile:
                orig_k, val = normalized_profile[clean_text]
                score = 0.95 * weight
                if score > best_score:
                    best_score = score
                    best_key = orig_k
                    best_reason = f"Exact match on {src_name} ('{text}') with profile key '{orig_k}'"
            else:
                for clean_k, (orig_k, val) in normalized_profile.items():
                    if len(clean_k) >= 3 and clean_k in clean_text:
                        score = 0.88 * weight
                        if score > best_score:
                            best_score = score
                            best_key = orig_k
                            best_reason = f"Custom key '{orig_k}' matched {src_name} ('{text}')"

            # Check against predefined pattern dictionaries
            for canon_key, patterns in cls.PATTERNS.items():
                if canon_key not in raw_profile and not cls._can_synthesize(canon_key, raw_profile):
                    continue

                for pat in patterns:
                    clean_pat = cls._clean_str(pat)
                    # Exact or word boundary match
                    if clean_text == clean_pat or re.search(rf"\b{re.escape(clean_pat)}\b", text.lower()):
                        score = 0.90 * weight
                        if score > best_score:
                            best_score = score
                            best_key = canon_key
                            best_reason = f"Pattern match '{pat}' on {src_name} ('{text}')"
                    elif clean_pat in clean_text and len(clean_pat) >= 4:
                        score = 0.75 * weight
                        if score > best_score:
                            best_score = score
                            best_key = canon_key
                            best_reason = f"Substring match '{pat}' in {src_name} ('{text}')"

        if best_key and best_score >= 0.5:
            val = cls._get_profile_value(best_key, raw_profile)
            if val is not None:
                # Handle select options mapping if field is a select element
                if field.tag == "select" and field.options:
                    matched_opt = cls._match_select_option(val, field.options)
                    val = matched_opt if matched_opt is not None else val

                return FieldMatch(
                    field=field,
                    matched_profile_key=best_key,
                    value_to_fill=val,
                    confidence=round(best_score, 2),
                    match_reason=best_reason,
                )

        return FieldMatch(
            field=field,
            matched_profile_key=None,
            value_to_fill=None,
            confidence=0.0,
            match_reason="No confident profile match found",
        )

    @classmethod
    def _clean_str(cls, s: str) -> str:
        """Removes punctuation, dashes, underscores, and lowers string."""
        return re.sub(r"[^a-z0-9]", "", s.lower())

    @classmethod
    def _can_synthesize(cls, canon_key: str, profile: Dict[str, Any]) -> bool:
        if canon_key == "full_name" and ("first_name" in profile or "last_name" in profile):
            return True
        if canon_key in {"first_name", "last_name"} and "full_name" in profile:
            return True
        return False

    @classmethod
    def _get_profile_value(cls, key: str, profile: Dict[str, Any]) -> Optional[Any]:
        if key in profile and profile[key] is not None:
            return profile[key]

        # Name synthesis
        if key == "full_name":
            fn = profile.get("first_name", "")
            ln = profile.get("last_name", "")
            full = f"{fn} {ln}".strip()
            return full if full else None

        if key == "first_name" and "full_name" in profile:
            parts = str(profile["full_name"]).split()
            return parts[0] if parts else None

        if key == "last_name" and "full_name" in profile:
            parts = str(profile["full_name"]).split()
            return " ".join(parts[1:]) if len(parts) > 1 else None

        return None

    @classmethod
    def _match_select_option(cls, target_val: Any, options: List[Dict[str, str]]) -> Optional[str]:
        target_str = str(target_val).strip().lower()
        clean_target = cls._clean_str(target_str)

        # 1. Exact value or label match
        for opt in options:
            if opt["value"].lower() == target_str or opt["label"].lower() == target_str:
                return opt["value"]

        # 2. Normalized substring match
        for opt in options:
            clean_label = cls._clean_str(opt["label"])
            clean_val = cls._clean_str(opt["value"])
            if clean_target and (clean_target == clean_label or clean_target == clean_val or clean_target in clean_label):
                return opt["value"]

        return None
