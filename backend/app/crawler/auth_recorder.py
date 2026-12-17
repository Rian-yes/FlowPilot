import asyncio
import logging
from playwright.async_api import async_playwright
from app.crawler.session_manager import SessionManager
from app.config import settings

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

async def record_portal_session(portal_name: str, login_url: str):
    """
    Launches a visible, interactive browser window to allow manual user login.
    Once completed, extracts and saves cookies and localStorage to persistent session storage.
    """
    session_manager = SessionManager()
    logger.info(f"Opening browser for portal '{portal_name}' at {login_url}")
    print("\n" + "=" * 60)
    print(f"FLOWPILOT AUTH RECORDER - {portal_name.upper()}")
    print("A browser window will open. Please log into your portal manually.")
    print("Once logged in, return to this terminal and press ENTER to save your session.")
    print("=" * 60 + "\n")

    async with async_playwright() as p:
        launch_kwargs = {"headless": False}
        if settings.BROWSER_CHANNEL:
            launch_kwargs["channel"] = settings.BROWSER_CHANNEL

        try:
            browser = await p.chromium.launch(**launch_kwargs)
        except Exception:
            launch_kwargs.pop("channel", None)
            browser = await p.chromium.launch(**launch_kwargs)

        context = await browser.new_context(user_agent=settings.DEFAULT_USER_AGENT)
        page = await context.new_page()

        await page.goto(login_url)

        # Wait for user confirmation in terminal
        await asyncio.to_thread(input, "Press ENTER here when you have completed login: ")

        saved_path = await session_manager.save_session(context, page, portal_name)
        print(f"\n[✓] Session successfully captured and saved to: {saved_path}")

        await browser.close()

if __name__ == "__main__":
    import sys
    name = sys.argv[1] if len(sys.argv) > 1 else "default"
    url = sys.argv[2] if len(sys.argv) > 2 else "https://example.com"
    asyncio.run(record_portal_session(name, url))
