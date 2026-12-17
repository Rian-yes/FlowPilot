import hashlib
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional
from playwright.async_api import async_playwright, Browser, BrowserContext, Page
from app.config import settings
from app.crawler.session_manager import SessionManager

logger = logging.getLogger(__name__)

@dataclass
class CrawlResult:
    url: str
    html: str
    title: str
    status_code: int = 200
    screenshot_path: Optional[str] = None
    aria_snapshot: Optional[str] = None
    content_hash: str = ""

    def __post_init__(self):
        if not self.content_hash and self.html:
            self.content_hash = hashlib.sha256(self.html.encode("utf-8")).hexdigest()

class HeadlessRunner:
    """Orchestrates headless Chromium crawls with session injection and snapshotting."""

    def __init__(self, headless: Optional[bool] = None, timeout_ms: Optional[int] = None):
        self.headless = settings.HEADLESS_MODE if headless is None else headless
        self.timeout_ms = timeout_ms or settings.BROWSER_TIMEOUT_MS
        self.session_manager = SessionManager()

    async def crawl_url(
        self,
        url: str,
        session_name: Optional[str] = None,
        wait_selector: Optional[str] = None,
        take_screenshot: bool = False,
        capture_aria: bool = False,
        wait_until: str = "domcontentloaded",
        browser_steps: Optional[List[Dict[str, Any]]] = None,
    ) -> CrawlResult:
        """Navigates to URL, restores session, waits for content, and returns crawl result."""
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

            if session_name and self.session_manager.session_exists(session_name):
                await self.session_manager.load_session(context, page=None, session_name=session_name)

            page: Page = await context.new_page()

            # Navigate to target
            response = await page.goto(url, wait_until="load", timeout=self.timeout_ms)
            status_code = response.status if response else 200

            # If localStorage needs to be injected, we can load it after initial navigation
            if session_name and self.session_manager.session_exists(session_name):
                await self.session_manager.load_session(context, page=page, session_name=session_name)

            if wait_selector:
                await page.wait_for_selector(wait_selector, timeout=self.timeout_ms)
            else:
                # Intelligent wait for SPA hydration (React, Vue, Next.js, Angular)
                try:
                    await page.wait_for_function(
                        """() => {
                            const root = document.querySelector('#root, #app, #__next, [data-reactroot], main');
                            if (root && root.children.length > 0 && root.innerText.trim().length > 0) {
                                return true;
                            }
                            if (document.body) {
                                const text = (document.body.innerText || '')
                                    .replace(/You need to enable JavaScript/gi, '')
                                    .replace(/JavaScript is required/gi, '')
                                    .trim();
                                if (text.length > 25) return true;
                            }
                            return false;
                        }""",
                        timeout=min(5000, self.timeout_ms),
                    )
                except Exception:
                    pass

            # Wait briefly for dynamic network activity to settle
            try:
                await page.wait_for_load_state("networkidle", timeout=min(3000, self.timeout_ms))
            except Exception:
                pass  # Networkidle might timeout on persistent polling, which is normal

            # Execute pre-extraction browser steps (e.g. click notification bell, wait, scroll)
            if browser_steps:
                for step in browser_steps:
                    if not isinstance(step, dict):
                        continue
                    action = (step.get("action") or "").lower().strip()
                    sel = (step.get("selector") or "").strip()
                    try:
                        if action == "click" and sel:
                            await page.locator(sel).first.click(timeout=min(5000, self.timeout_ms))
                            await page.wait_for_timeout(800)
                        elif action == "wait":
                            secs = float(step.get("seconds") or 1.0)
                            await page.wait_for_timeout(int(min(secs, 10.0) * 1000))
                        elif action == "fill" and sel:
                            await page.locator(sel).first.fill(str(step.get("value") or ""))
                        elif action == "scroll":
                            await page.evaluate("window.scrollBy(0, 600)")
                    except Exception as step_err:
                        logger.warning(f"Browser step '{action}' ({sel}) failed: {step_err}")

            # Update session in case cookies refreshed
            if session_name:
                await self.session_manager.save_session(context, page, session_name)

            # Scroll down to trigger lazy loading of images / IntersectionObserver
            try:
                await page.evaluate("""async () => {
                    await new Promise((resolve) => {
                        let totalHeight = 0;
                        const distance = 500;
                        const timer = setInterval(() => {
                            const scrollHeight = document.body.scrollHeight;
                            window.scrollBy(0, distance);
                            totalHeight += distance;
                            if (totalHeight >= Math.min(scrollHeight, 3500)) {
                                clearInterval(timer);
                                window.scrollTo(0, 0);
                                resolve();
                            }
                        }, 80);
                    });
                }""")
                await page.wait_for_timeout(800)
            except Exception:
                pass

            html_content = await page.content()
            page_title = await page.title()

            screenshot_path = None
            if take_screenshot:
                filename = f"snap_{hashlib.md5(url.encode()).hexdigest()[:10]}.png"
                target_file = settings.SCREENSHOT_STORAGE_PATH / filename
                await page.screenshot(path=str(target_file), full_page=True)
                screenshot_path = str(target_file)

            aria_snapshot = None
            if capture_aria:
                try:
                    aria_snapshot = await page.locator("body").aria_snapshot()
                except Exception as e:
                    logger.warning(f"Failed to capture aria snapshot: {e}")

            await browser.close()

            return CrawlResult(
                url=url,
                html=html_content,
                title=page_title,
                status_code=status_code,
                screenshot_path=screenshot_path,
                aria_snapshot=aria_snapshot,
            )

    def fetch_static(self, url: str, session_name: Optional[str] = None) -> CrawlResult:
        """Fast HTTP fetch using curl_cffi with browser TLS impersonation."""
        from curl_cffi import requests

        headers = {"User-Agent": settings.DEFAULT_USER_AGENT}
        if session_name:
            headers.update(self.session_manager.get_cookie_header_for_fetcher(session_name))

        resp = requests.get(url, headers=headers, impersonate="chrome124", timeout=self.timeout_ms / 1000)
        return CrawlResult(
            url=url,
            html=resp.text,
            title="",
            status_code=resp.status_code,
        )
