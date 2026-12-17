import re
import logging
from typing import Any, Dict, List, Optional
from pydantic import BaseModel
from scrapling import Selector

logger = logging.getLogger(__name__)

class FieldRule(BaseModel):
    """Definition of a traditional extraction rule for a single data field."""
    name: str
    css: Optional[str] = None
    xpath: Optional[str] = None
    regex: Optional[str] = None
    attribute: Optional[str] = None  # None for inner text, or e.g. "href", "src", "value"
    is_list: bool = False
    default: Any = None
    adaptive: bool = False  # Utilize Scrapling's adaptive selector engine

class ExtractionSchema(BaseModel):
    """Schema containing multiple field rules for extracting structured data from a page."""
    name: str
    fields: List[FieldRule]

class TraditionalExtractor:
    """Traditional web data extraction engine powered by Scrapling (CSS, XPath, Regex, Adaptive)."""

    def __init__(self, adaptive: bool = True):
        self.default_adaptive = adaptive

    def extract(self, html: str, schema: ExtractionSchema, url: str = "") -> Dict[str, Any]:
        """Extracts structured dictionary based on the provided schema rules."""
        selector = Selector(html, url=url, adaptive=self.default_adaptive)
        data: Dict[str, Any] = {}

        for rule in schema.fields:
            try:
                extracted_val = self._extract_field(selector, rule)
                data[rule.name] = extracted_val if extracted_val is not None else rule.default
            except Exception as e:
                logger.warning(f"Failed extracting rule '{rule.name}': {e}")
                data[rule.name] = rule.default

        return data

    def _extract_field(self, selector: Selector, rule: FieldRule) -> Any:
        elements = None

        if rule.css:
            elements = selector.css(rule.css, adaptive=rule.adaptive)
        elif rule.xpath:
            elements = selector.xpath(rule.xpath, adaptive=rule.adaptive)
        elif rule.regex:
            matches = selector.re(rule.regex)
            return matches if rule.is_list else (matches[0] if matches else None)

        if not elements:
            return [] if rule.is_list else None

        if rule.is_list:
            results = []
            for el in elements:
                val = self._get_element_value(el, rule.attribute, rule.regex)
                if val is not None:
                    results.append(val)
            return results
        else:
            first_el = elements[0]
            return self._get_element_value(first_el, rule.attribute, rule.regex)

    def _get_element_value(self, element: Any, attribute: Optional[str], regex: Optional[str]) -> Optional[str]:
        if attribute:
            val = element.attrib.get(attribute)
        else:
            val = element.text

        if val and regex:
            match = re.search(regex, str(val))
            return match.group(1) if (match and match.groups()) else (match.group(0) if match else None)

        return val.strip() if isinstance(val, str) else val
