import hashlib
import logging
import time
from pathlib import Path
from typing import Any, Dict, List, Optional
from playwright.async_api import async_playwright, Browser, BrowserContext, Page

from app.config import settings
from app.forms.inspector import FormInspector
from app.forms.matcher import FormMatcher
from app.forms.schemas import (
    FieldMatch,
    FormAutofillRequest,
    FormAutofillResult,
    FormFieldInfo,
)

logger = logging.getLogger(__name__)

class FormAutofiller:
    """Automates form inspection, semantic data mapping, and live browser form population."""

    def __init__(self, headless: Optional[bool] = None, timeout_ms: Optional[int] = None):
        self.headless = settings.HEADLESS_MODE if headless is None else headless
        self.timeout_ms = timeout_ms or settings.BROWSER_TIMEOUT_MS

    async def execute(self, request: FormAutofillRequest, profile_data: Dict[str, Any]) -> FormAutofillResult:
        """Executes form inspection and optional live population/submission."""
        execution_log: List[str] = []
        execution_log.append(f"Starting form operation on '{request.url}' (dry_run={request.dry_run}, auto_submit={request.auto_submit})")

        before_screenshot_path: Optional[str] = None
        after_screenshot_path: Optional[str] = None
        fields_filled = 0
        submitted = False

        async with async_playwright() as p:
            launch_kwargs = {
                "headless": self.headless,
                "args": ["--disable-dev-shm-usage", "--no-sandbox"],
            }
            if settings.BROWSER_CHANNEL:
                launch_kwargs["channel"] = settings.BROWSER_CHANNEL

            try:
                browser: Browser = await p.chromium.launch(**launch_kwargs)
            except Exception as e:
                logger.warning(f"Failed to launch with channel {settings.BROWSER_CHANNEL}, falling back to default chromium: {e}")
                launch_kwargs.pop("channel", None)
                browser: Browser = await p.chromium.launch(**launch_kwargs)

            context: BrowserContext = await browser.new_context(
                user_agent=settings.DEFAULT_USER_AGENT,
                viewport={"width": 1280, "height": 800},
                java_script_enabled=True,
            )
            page: Page = await context.new_page()

            try:
                # 1. Navigate to target URL
                execution_log.append(f"Navigating to {request.url}...")
                await page.goto(request.url, wait_until="load", timeout=self.timeout_ms)

                if request.wait_selector:
                    try:
                        await page.wait_for_selector(request.wait_selector, timeout=5000)
                    except Exception:
                        pass
                else:
                    # Hydration wait
                    try:
                        await page.wait_for_function(
                            """() => {
                                const root = document.querySelector('#root, #app, #__next, form, main');
                                return !!root && (document.body.innerText || '').length > 20;
                            }""",
                            timeout=min(4000, self.timeout_ms),
                        )
                    except Exception:
                        pass

                # 2. Capture Initial (Before) Screenshot
                url_hash = hashlib.md5(f"{request.url}_{time.time()}".encode()).hexdigest()[:10]
                before_filename = f"before_fill_{url_hash}.png"
                before_target = settings.SCREENSHOT_STORAGE_PATH / before_filename
                try:
                    await page.screenshot(path=str(before_target), full_page=True)
                    before_screenshot_path = f"/api/v1/screenshots/{before_filename}"
                    execution_log.append(f"Captured initial screenshot: {before_filename}")
                except Exception as e:
                    execution_log.append(f"Warning: Failed to capture initial screenshot: {e}")

                # 3. Inspect DOM
                html = await page.content()
                inspection = FormInspector.inspect_html(html, base_url=request.url)

                all_fields: List[FormFieldInfo] = []
                for form in inspection.forms:
                    all_fields.extend(form.fields)
                all_fields.extend(inspection.standalone_fields)

                execution_log.append(
                    f"DOM Inspection complete: {inspection.forms_count} form(s), {len(all_fields)} interactive field(s) discovered."
                )

                # 4. Semantic Matcher
                matches = FormMatcher.match_fields(all_fields, profile_data)
                actionable_matches = [m for m in matches if m.matched_profile_key and m.value_to_fill is not None and m.confidence >= 0.5]
                execution_log.append(f"Matcher mapped {len(actionable_matches)} field(s) with high confidence against profile.")

                # 5. Dry-Run or Live Execution
                if request.dry_run:
                    execution_log.append("[DRY-RUN] Simulating fill operations without modifying DOM:")
                    for m in actionable_matches:
                        execution_log.append(
                            f"  -> Would fill '{m.field.field_id}' ({m.field.selector}) with '{m.value_to_fill}' "
                            f"[Key: {m.matched_profile_key}, Confidence: {int(m.confidence * 100)}%, Reason: {m.match_reason}]"
                        )
                    if request.auto_submit:
                        execution_log.append("  -> Would attempt submit button trigger (auto_submit=True)")
                else:
                    # Live DOM interaction
                    for m in actionable_matches:
                        try:
                            field = m.field
                            val = m.value_to_fill
                            locator = page.locator(field.selector).first

                            # Check element visibility
                            is_visible = await locator.is_visible()
                            if not is_visible:
                                # Fallback by id or name if available
                                if field.field_id:
                                    locator = page.locator(f"#{field.field_id}").first
                                elif field.name:
                                    locator = page.locator(f"[name='{field.name}']").first

                            if field.tag == "select":
                                try:
                                    await locator.select_option(str(val), timeout=3000)
                                except Exception:
                                    # Try by label
                                    await locator.select_option(label=str(val), timeout=3000)
                                execution_log.append(f"Selected option '{val}' on select '{field.selector}'")
                                fields_filled += 1
                            elif field.type == "checkbox":
                                if bool(val):
                                    await locator.check(timeout=3000)
                                else:
                                    await locator.uncheck(timeout=3000)
                                execution_log.append(f"Toggled checkbox '{field.selector}' to {bool(val)}")
                                fields_filled += 1
                            elif field.type == "radio":
                                # Check matching radio option by value or label text
                                radio_name = field.name
                                clicked_radio = False
                                if radio_name:
                                    radios = page.locator(f"input[type='radio'][name='{radio_name}']")
                                    r_count = await radios.count()
                                    val_low = str(val).strip().lower()
                                    for r_idx in range(r_count):
                                        r_loc = radios.nth(r_idx)
                                        r_val = (await r_loc.get_attribute("value") or "").strip().lower()
                                        if r_val == val_low or (val_low in r_val and len(val_low) >= 2):
                                            await r_loc.check(timeout=3000)
                                            clicked_radio = True
                                            break
                                if not clicked_radio:
                                    await locator.check(timeout=3000)
                                execution_log.append(f"Selected radio button '{field.selector}' ({val})")
                                fields_filled += 1
                            elif field.tag not in ("input", "textarea", "select"):
                                # ARIA role="textbox" / contenteditable element
                                await locator.scroll_into_view_if_needed(timeout=2000)
                                await locator.click(timeout=3000)
                                await locator.fill(str(val), timeout=3000)
                                execution_log.append(f"Filled ARIA/contenteditable '{field.selector}' with '{val}'")
                                fields_filled += 1
                            else:
                                fill_val = str(val)
                                if field.type == "date":
                                    iso_date = FormMatcher.normalize_date_iso(fill_val)
                                    if iso_date:
                                        fill_val = iso_date
                                await locator.scroll_into_view_if_needed(timeout=2000)
                                await locator.click(timeout=3000)
                                await locator.fill(fill_val, timeout=3000)
                                execution_log.append(f"Filled '{field.selector}' with '{fill_val}'")
                                fields_filled += 1
                        except Exception as fill_err:
                            execution_log.append(f"Failed to fill field '{m.field.selector}': {fill_err}")

                    # 6. Auto-Submit if requested
                    if request.auto_submit and fields_filled > 0:
                        submit_selector = None
                        # Find submit button from first form
                        for form in inspection.forms:
                            if form.submit_button_selector:
                                submit_selector = form.submit_button_selector
                                break

                        if not submit_selector:
                            submit_selector = "button[type='submit'], input[type='submit'], button"

                        try:
                            execution_log.append(f"Triggering form submit using selector: {submit_selector}")
                            submit_loc = page.locator(submit_selector).first
                            await submit_loc.scroll_into_view_if_needed(timeout=2000)
                            await submit_loc.click(timeout=4000)
                            submitted = True
                            execution_log.append("Submit button clicked successfully. Awaiting network/navigation...")
                            try:
                                await page.wait_for_load_state("networkidle", timeout=4000)
                            except Exception:
                                pass
                            await page.wait_for_timeout(1000)
                        except Exception as submit_err:
                            execution_log.append(f"Submit action failed or timed out: {submit_err}")

                    # 7. Capture After Screenshot
                    after_filename = f"after_fill_{url_hash}.png"
                    after_target = settings.SCREENSHOT_STORAGE_PATH / after_filename
                    try:
                        await page.screenshot(path=str(after_target), full_page=True)
                        after_screenshot_path = f"/api/v1/screenshots/{after_filename}"
                        execution_log.append(f"Captured post-action screenshot: {after_filename}")
                    except Exception as e:
                        execution_log.append(f"Warning: Failed to capture after screenshot: {e}")

                await browser.close()

                return FormAutofillResult(
                    url=request.url,
                    dry_run=request.dry_run,
                    submitted=submitted,
                    fields_detected=len(all_fields),
                    fields_matched=len(actionable_matches),
                    fields_filled=fields_filled,
                    execution_log=execution_log,
                    matches=matches,
                    before_screenshot=before_screenshot_path,
                    after_screenshot=after_screenshot_path,
                )

            except Exception as e:
                logger.error(f"Error during form autofill on {request.url}: {e}", exc_info=True)
                await browser.close()
                execution_log.append(f"Fatal error: {str(e)}")
                return FormAutofillResult(
                    url=request.url,
                    dry_run=request.dry_run,
                    submitted=False,
                    fields_detected=0,
                    fields_matched=0,
                    fields_filled=0,
                    execution_log=execution_log,
                    error=str(e),
                )
