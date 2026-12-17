import logging
import re
from typing import Dict, List, Optional, Tuple
from bs4 import BeautifulSoup, Tag
from app.forms.schemas import DetectedForm, FormFieldInfo, FormInspectionResult

logger = logging.getLogger(__name__)

class FormInspector:
    """Extracts interactive forms, inputs, selects, textareas, and submit buttons from HTML."""

    IGNORED_INPUT_TYPES = {"hidden", "submit", "reset", "button", "image"}

    @classmethod
    def inspect_html(cls, html: str, base_url: str = "") -> FormInspectionResult:
        soup = BeautifulSoup(html, "html.parser")
        forms: List[DetectedForm] = []
        standalone_fields: List[FormFieldInfo] = []

        all_form_tags = soup.find_all("form")
        fields_in_forms = set()

        for idx, form_tag in enumerate(all_form_tags):
            form_id = form_tag.get("id") or form_tag.get("name") or f"form_{idx + 1}"
            action = form_tag.get("action")
            method = (form_tag.get("method") or "POST").upper()
            form_selector = f"#{form_tag['id']}" if form_tag.get("id") else f"form:nth-of-type({idx + 1})"

            fields: List[FormFieldInfo] = []
            submit_btn_selector = cls._find_submit_button(form_tag, form_selector)

            # Find all interactive elements inside this form
            for element in form_tag.find_all(["input", "select", "textarea"]):
                if not isinstance(element, Tag):
                    continue
                tag_name = element.name.lower()
                inp_type = (element.get("type") or "text").lower() if tag_name == "input" else tag_name

                if inp_type in cls.IGNORED_INPUT_TYPES:
                    continue

                field_info = cls._parse_field(element, soup, form_selector, len(fields))
                fields.append(field_info)
                fields_in_forms.add(id(element))

            forms.append(
                DetectedForm(
                    form_id=form_id,
                    name=form_tag.get("name"),
                    action=action,
                    method=method,
                    fields=fields,
                    submit_button_selector=submit_btn_selector,
                )
            )

        # Inspect standalone inputs (SPA / modern component structures & ARIA textboxes)
        aria_selector = {"role": ["textbox", "combobox"]}
        for element in soup.find_all(["input", "select", "textarea"]):
            if not isinstance(element, Tag) or id(element) in fields_in_forms:
                continue

            # Check if it has a form ancestor
            if element.find_parent("form") is not None:
                continue

            tag_name = element.name.lower()
            inp_type = (element.get("type") or "text").lower() if tag_name == "input" else tag_name

            if inp_type in cls.IGNORED_INPUT_TYPES:
                continue

            field_info = cls._parse_field(element, soup, None, len(standalone_fields))
            standalone_fields.append(field_info)

        # Also inspect ARIA role="textbox" / role="combobox" / contenteditable elements (e.g. Google Forms, custom React widgets)
        for element in soup.find_all(attrs=aria_selector):
            if not isinstance(element, Tag) or element.name.lower() in ("input", "select", "textarea"):
                continue
            if id(element) in fields_in_forms:
                continue
            field_info = cls._parse_field(element, soup, None, len(standalone_fields))
            standalone_fields.append(field_info)

        total_fields = sum(len(f.fields) for f in forms) + len(standalone_fields)

        return FormInspectionResult(
            url=base_url,
            forms_count=len(forms),
            fields_count=total_fields,
            forms=forms,
            standalone_fields=standalone_fields,
        )

    @classmethod
    def _parse_field(cls, element: Tag, soup: BeautifulSoup, form_selector: Optional[str], index: int) -> FormFieldInfo:
        tag_name = element.name.lower()
        inp_type = (element.get("type") or "text").lower() if tag_name == "input" else tag_name
        elem_id = element.get("id")
        elem_name = element.get("name")
        placeholder = element.get("placeholder")
        autocomplete = element.get("autocomplete")
        required = element.has_attr("required")
        current_value = element.get("value") or ""

        # Extract options if select
        options: List[Dict[str, str]] = []
        if tag_name == "select":
            for opt in element.find_all("option"):
                if isinstance(opt, Tag):
                    val = opt.get("value", opt.get_text(strip=True))
                    label = opt.get_text(strip=True) or val
                    options.append({"value": val, "label": label})

        # Find associated label
        label = cls._find_label(element, soup)

        # Determine reliable CSS selector
        selector = cls._generate_selector(element, form_selector, index)
        field_id = elem_id or elem_name or f"{tag_name}_{index + 1}"

        return FormFieldInfo(
            field_id=field_id,
            tag=tag_name,
            type=inp_type,
            name=elem_name,
            label=label,
            placeholder=placeholder,
            autocomplete=autocomplete,
            required=required,
            current_value=current_value,
            options=options,
            selector=selector,
        )

    @classmethod
    def _find_label(cls, element: Tag, soup: BeautifulSoup) -> Optional[str]:
        # 1. <label for="id">
        elem_id = element.get("id")
        if elem_id:
            lbl = soup.find("label", attrs={"for": elem_id})
            if lbl:
                text = lbl.get_text(strip=True)
                if text:
                    return text

        # 2. Parent <label>
        parent_lbl = element.find_parent("label")
        if parent_lbl:
            # Strip element's own text if any
            text = parent_lbl.get_text(strip=True)
            if text:
                return text

        # 3. aria-label or aria-labelledby
        if element.get("aria-label"):
            return element["aria-label"].strip()

        if element.get("aria-labelledby"):
            target_ids = element["aria-labelledby"].split()
            texts = []
            for tid in target_ids:
                ref = soup.find(id=tid)
                if ref:
                    t = ref.get_text(strip=True)
                    if t:
                        texts.append(t)
            if texts:
                return " ".join(texts)

        # 4. Preceding sibling label or text
        prev = element.find_previous_sibling(["label", "span", "p"])
        if prev and prev.get_text(strip=True):
            candidate = prev.get_text(strip=True)
            if len(candidate) <= 60:
                return candidate

        # 5. Title attribute
        if element.get("title"):
            return element["title"].strip()

        # 6. Question container (e.g. Google Forms [role="listitem"] -> [role="heading"])
        listitem = element.find_parent(attrs={"role": "listitem"})
        if listitem:
            heading = listitem.find(attrs={"role": "heading"})
            if heading and heading.get_text(strip=True):
                return heading.get_text(strip=True)[:100]

        return None

    @classmethod
    def _find_submit_button(cls, form_tag: Tag, form_selector: str) -> Optional[str]:
        # Button or input with type="submit"
        submit_btn = form_tag.find(["button", "input"], attrs={"type": "submit"})
        if submit_btn and isinstance(submit_btn, Tag):
            if submit_btn.get("id"):
                return f"#{submit_btn['id']}"
            return f"{form_selector} [type='submit']"

        # Plain button inside form (HTML default is type="submit")
        plain_btn = form_tag.find("button")
        if plain_btn and isinstance(plain_btn, Tag):
            btn_type = plain_btn.get("type", "submit").lower()
            if btn_type in {"submit", ""}:
                if plain_btn.get("id"):
                    return f"#{plain_btn['id']}"
                return f"{form_selector} button"

        # Fallback: button with text matching common action keywords
        keywords = ["submit", "send", "apply", "save", "continue", "sign in", "login", "register"]
        for btn in form_tag.find_all("button"):
            if isinstance(btn, Tag) and any(kw in btn.get_text(strip=True).lower() for kw in keywords):
                if btn.get("id"):
                    return f"#{btn['id']}"
                return f"{form_selector} button"

        return None

    @classmethod
    def _generate_selector(cls, element: Tag, form_selector: Optional[str], index: int) -> str:
        tag = element.name.lower()
        elem_id = element.get("id")
        if elem_id and re.match(r"^[A-Za-z0-9_-]+$", elem_id):
            return f"#{elem_id}"

        elem_name = element.get("name")
        if elem_name:
            if form_selector:
                return f'{form_selector} {tag}[name="{elem_name}"]'
            return f'{tag}[name="{elem_name}"]'

        placeholder = element.get("placeholder")
        if placeholder and len(placeholder) < 40 and '"' not in placeholder:
            if form_selector:
                return f'{form_selector} {tag}[placeholder="{placeholder}"]'
            return f'{tag}[placeholder="{placeholder}"]'

        role = element.get("role")
        if role:
            return f'{tag}[role="{role}"]'

        # Fallback to nth-of-type
        if form_selector:
            return f"{form_selector} {tag}:nth-of-type({index + 1})"
        return f"{tag}:nth-of-type({index + 1})"
