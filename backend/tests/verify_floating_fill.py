import asyncio
from playwright.async_api import async_playwright

async def main():
    async with async_playwright() as p:
        browser = await p.chromium.launch(channel="chrome", headless=True)
        page = await browser.new_page(viewport={"width": 1440, "height": 900})
        page.on("pageerror", lambda err: print(f"[PAGE ERROR] {err}"))
        page.on("console", lambda msg: print(f"[CONSOLE] {msg.text}"))

        print("Navigating to FlowPilot frontend...")
        await page.goto("http://127.0.0.1:8080/", wait_until="domcontentloaded")
        await page.wait_for_selector("#nav-btn-forms", timeout=10000)

        # Switch to View 4: Form Autofill Studio
        print("Switching to View 4: Form Autofill Studio...")
        await page.click("#nav-btn-forms")
        await page.wait_for_timeout(1000)

        # Check widget root element
        widget_exists = await page.evaluate("!!document.getElementById('flowpilot-floating-root')")
        print(f"Widget root element in DOM: {widget_exists}")
        assert widget_exists, "flowpilot-floating-root not found in DOM"

        # Check shadow root and FAB button
        fab_exists = await page.evaluate("""
            () => {
                const root = document.getElementById('flowpilot-floating-root');
                if (!root || !root.shadowRoot) return false;
                const fab = root.shadowRoot.getElementById('fp-fab-btn');
                return !!fab;
            }
        """)
        print(f"Floating Action Button in Shadow DOM: {fab_exists}")
        assert fab_exists, "Floating Action Button not found in Shadow DOM"

        # Click the floating button to open popover
        print("Clicking Floating Action Button...")
        await page.evaluate("""
            () => {
                const root = document.getElementById('flowpilot-floating-root');
                const fab = root.shadowRoot.getElementById('fp-fab-btn');
                fab.click();
            }
        """)
        await page.wait_for_timeout(600)

        # Check popover is open
        popover_open = await page.evaluate("""
            () => {
                const root = document.getElementById('flowpilot-floating-root');
                const pop = root.shadowRoot.getElementById('fp-popover');
                return pop && pop.classList.contains('open');
            }
        """)
        print(f"Floating Popover Assistant open: {popover_open}")
        assert popover_open, "Popover failed to open"

        # Scroll to playground form
        await page.evaluate("document.getElementById('playground-section').scrollIntoView({ behavior: 'instant' })")
        await page.wait_for_timeout(500)

        # Click Auto-Fill Form Inputs button
        print("Clicking '⚡ Auto-Fill Form Inputs' inside floating popover...")
        await page.evaluate("""
            () => {
                const root = document.getElementById('flowpilot-floating-root');
                const fillBtn = root.shadowRoot.getElementById('fp-fill-btn');
                fillBtn.click();
            }
        """)
        await page.wait_for_timeout(1000)

        # Check playground field values
        f_name = await page.input_value("#play-first-name")
        l_name = await page.input_value("#play-last-name")
        email = await page.input_value("#play-email")
        company = await page.input_value("#play-company")
        title = await page.input_value("#play-job-title")

        print("--- Verified Filled Playground Fields ---")
        print(f"First Name: {f_name}")
        print(f"Last Name:  {l_name}")
        print(f"Email:      {email}")
        print(f"Company:    {company}")
        print(f"Job Title:  {title}")

        assert f_name != "", "First name was not filled"
        assert email != "", "Email was not filled"

        # Capture documentation screenshot
        screenshot_path = "docs/screenshots/10_inpage_floating_autofill_playground.png"
        await page.screenshot(path=screenshot_path, full_page=False)
        print(f"Captured screenshot at {screenshot_path}")

        await browser.close()
        print("✓ All Floating Widget in-page autofill verifications passed successfully!")

if __name__ == "__main__":
    asyncio.run(main())
