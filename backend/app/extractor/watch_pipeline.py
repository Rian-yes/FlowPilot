import difflib
import json
import re
from typing import Any, Dict, List, Optional, Tuple
from bs4 import BeautifulSoup


class WatchPipeline:
    """Extraction, DOM filtering, line-diffing, and condition evaluation pipeline."""

    @staticmethod
    def strip_subtractive_selectors(soup: BeautifulSoup, subtractive_selectors: Optional[List[str]]) -> None:
        """Removes noisy DOM elements (e.g. timestamps, ads, clear buttons) in-place before extraction."""
        if not subtractive_selectors:
            return
        for sel in subtractive_selectors:
            sel = (sel or "").strip()
            if not sel:
                continue
            for node in soup.select(sel):
                node.decompose()

    @staticmethod
    def extract_content(
        raw_html: str,
        mode: str = "text",
        selector: Optional[str] = None,
        subtractive_selectors: Optional[List[str]] = None,
        include_filters: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """Extracts normalized text/number/JSON content from HTML after applying subtractive and include filters."""
        if not raw_html:
            return {"mode": mode, "selector": selector or "", "text": "", "value": None}

        soup = BeautifulSoup(raw_html, "html.parser")

        # 1. Strip noisy selectors first
        WatchPipeline.strip_subtractive_selectors(soup, subtractive_selectors)

        # 2. Gather candidate selectors (include_filters overrides/extends selector)
        selectors: List[str] = []
        if include_filters:
            selectors.extend(s.strip() for s in include_filters if s and s.strip())
        if selector and selector.strip() and selector.strip() not in selectors:
            selectors.insert(0, selector.strip())

        extracted_chunks: List[str] = []
        if selectors:
            for sel in selectors:
                if sel.startswith("regex:"):
                    pattern = sel[len("regex:"):].strip()
                    try:
                        matches = re.findall(pattern, soup.get_text("\n", strip=True), flags=re.IGNORECASE)
                        for m in matches[:25]:
                            extracted_chunks.append(m if isinstance(m, str) else " ".join(m))
                    except re.error:
                        pass
                elif sel.startswith("json:"):
                    # Simple dot-path lookup on JSON payloads embedded in <pre> or body
                    path = sel[len("json:"):].strip().lstrip("$.")
                    try:
                        data = json.loads(soup.get_text(strip=True))
                        for key in path.split("."):
                            if isinstance(data, dict):
                                data = data.get(key)
                            elif isinstance(data, list) and key.isdigit():
                                data = data[int(key)]
                            else:
                                data = None
                                break
                        if data is not None:
                            extracted_chunks.append(json.dumps(data, ensure_ascii=False) if isinstance(data, (dict, list)) else str(data))
                    except Exception:
                        pass
                else:
                    els = soup.select(sel)
                    for el in els[:30]:
                        txt = el.get_text("\n", strip=True)
                        if txt:
                            extracted_chunks.append(txt)
        else:
            body_text = soup.get_text("\n", strip=True)
            if body_text:
                extracted_chunks.append(body_text)

        # Normalize lines: strip whitespace and collapse blank lines
        raw_text = "\n".join(extracted_chunks)
        normalized_lines = [re.sub(r"\s+", " ", ln).strip() for ln in raw_text.splitlines()]
        normalized_lines = [ln for ln in normalized_lines if ln]
        full_text = "\n".join(normalized_lines)

        if mode == "number":
            m = re.search(r"[-+]?\d[\d,.]*", full_text)
            num_str = m.group(0).replace(",", "") if m else ""
            try:
                num_val: Any = float(num_str) if "." in num_str else int(num_str)
            except ValueError:
                num_val = None
            return {
                "mode": "number",
                "selector": selector or "",
                "value": num_val,
                "raw_text": full_text[:300],
            }

        return {
            "mode": "text",
            "selector": selector or "",
            "text": full_text[:8000],
        }

    @staticmethod
    def compute_line_diff(old_text: str, new_text: str) -> Tuple[List[str], List[str]]:
        """Uses difflib.SequenceMatcher to compute genuinely added and removed lines."""
        old_lines = [ln.strip() for ln in (old_text or "").splitlines() if ln.strip()]
        new_lines = [ln.strip() for ln in (new_text or "").splitlines() if ln.strip()]

        matcher = difflib.SequenceMatcher(None, old_lines, new_lines)
        added: List[str] = []
        removed: List[str] = []
        for tag, i1, i2, j1, j2 in matcher.get_opcodes():
            if tag in ("replace", "insert"):
                added.extend(new_lines[j1:j2])
            if tag in ("replace", "delete"):
                removed.extend(old_lines[i1:i2])
        return added, removed

    @staticmethod
    def evaluate_conditions(
        conditions: Optional[Dict[str, Any]],
        mode: str,
        old_data: Optional[Dict[str, Any]],
        new_data: Dict[str, Any],
        added_lines: Optional[List[str]] = None,
    ) -> Tuple[bool, str]:
        """Evaluates trigger conditions before dispatching notifications. Returns (should_trigger, reason)."""
        if not conditions or not isinstance(conditions, dict):
            return True, "No conditions configured"

        # Text / keyword conditions
        added_blob = "\n".join(added_lines) if added_lines else str(new_data.get("text") or new_data.get("raw_text") or "")
        contains_text = (conditions.get("contains_text") or "").strip()
        if contains_text:
            keywords = [k.strip().lower() for k in contains_text.split(",") if k.strip()]
            lowered = added_blob.lower()
            if keywords and not any(kw in lowered for kw in keywords):
                return False, f"Added text did not contain any of: {keywords}"

        exclude_text = (conditions.get("exclude_text") or "").strip()
        if exclude_text:
            ignored = [k.strip().lower() for k in exclude_text.split(",") if k.strip()]
            lowered = added_blob.lower()
            if ignored and any(kw in lowered for kw in ignored):
                return False, f"Added text matched excluded keyword: {ignored}"

        # Numeric conditions
        num_rule = (conditions.get("number_condition") or "any").strip().lower()
        if mode == "number" and num_rule != "any":
            new_val = new_data.get("value")
            old_val = old_data.get("value") if isinstance(old_data, dict) else None
            if new_val is None:
                return False, "No numeric value extracted"

            threshold = conditions.get("threshold")
            try:
                threshold_num = float(threshold) if threshold not in (None, "") else None
            except (TypeError, ValueError):
                threshold_num = None

            if num_rule == "increased" and old_val is not None and not (new_val > old_val):
                return False, f"Value {new_val} did not increase from {old_val}"
            if num_rule == "decreased" and old_val is not None and not (new_val < old_val):
                return False, f"Value {new_val} did not decrease from {old_val}"
            if num_rule == "below" and threshold_num is not None and not (new_val < threshold_num):
                return False, f"Value {new_val} is not below {threshold_num}"
            if num_rule == "above" and threshold_num is not None and not (new_val > threshold_num):
                return False, f"Value {new_val} is not above {threshold_num}"

        return True, "All conditions satisfied"
