import asyncio
import datetime
import json
import sqlite3
import sys
from pathlib import Path
from playwright.async_api import async_playwright

OUTPUT_DIR = Path("docs/screenshots")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

DB_PATH = Path("backend/storage/flowpilot.db")

def populate_sample_showcase_data():
    """Populates realistic, presentation-grade monitored targets and alert events in SQLite."""
    if not DB_PATH.exists():
        return
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    now = datetime.datetime.now(datetime.timezone.utc).isoformat()
    earlier = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=35)).isoformat()

    # Clear existing to ensure clean showcase
    cursor.execute("DELETE FROM diff_events")
    cursor.execute("DELETE FROM snapshots")
    cursor.execute("DELETE FROM targets")

    # Insert 3 representative monitored portals
    cursor.execute("""
        INSERT INTO targets (id, name, url, interval_minutes, is_active, extraction_schema, created_at, updated_at)
        VALUES 
        (1, 'Hacker News Frontpage', 'https://news.ycombinator.com', 15, 1, '{}', ?, ?),
        (2, 'Quotes & Authors Portal', 'https://quotes.toscrape.com', 30, 1, '{}', ?, ?),
        (3, 'Wikipedia Web Scraping Article', 'https://en.wikipedia.org/wiki/Web_scraping', 60, 1, '{}', ?, ?)
    """, (earlier, now, earlier, now, earlier, now))

    # Insert 3 snapshots
    cursor.execute("""
        INSERT INTO snapshots (id, target_id, content_hash, extracted_data, created_at)
        VALUES 
        (1, 1, 'hash_initial_123', '{"title": "Hacker News", "articles": 30}', ?),
        (2, 1, 'hash_updated_456', '{"title": "Hacker News", "articles": 34}', ?),
        (3, 2, 'hash_quotes_789', '{"title": "Quotes to Scrape", "quotes": 10}', ?)
    """, (earlier, now, earlier))

    # Insert representative state change events
    changes_json1 = json.dumps({
        "articles_count": {"old": 30, "new": 34},
        "top_story": {"old": "Show HN: New Scraper v1", "new": "Show HN: FlowPilot Autonomous Observer"}
    })
    changes_json2 = json.dumps({
        "tags_count": {"old": 10, "new": 14},
        "author_bio": {"old": "Draft Author Note", "new": "Verified Bio & Citations Added"}
    })

    cursor.execute("""
        INSERT INTO diff_events (id, target_id, previous_snapshot_id, current_snapshot_id, changes, created_at)
        VALUES 
        (1, 1, 1, 2, ?, ?),
        (2, 2, 3, 3, ?, ?)
    """, (changes_json1, now, changes_json2, earlier))

    conn.commit()
    conn.close()
    print("[*] Sample database targets and events populated.")

async def capture_all_screenshots():
    populate_sample_showcase_data()

    print("[*] Launching Playwright browser in 2x Retina mode...")
    async with async_playwright() as p:
        browser = await p.chromium.launch(
            channel="chrome",
            headless=True,
            args=[
                "--no-sandbox",
                "--disable-dev-shm-usage",
                "--force-device-scale-factor=2",
            ]
        )
        context = await browser.new_context(
            viewport={"width": 1440, "height": 900},
            device_scale_factor=2,
        )
        page = await context.new_page()

        print("[*] Navigating to FlowPilot Dashboard at http://127.0.0.1:8080/ ...")
        await page.goto("http://127.0.0.1:8080/", wait_until="networkidle")
        await page.wait_for_timeout(1000)

        # ----------------------------------------------------
        # SHOT 1: Instant Scraper with Live Extracted Results
        # ----------------------------------------------------
        if not (OUTPUT_DIR / "01_instant_scraper_overview.png").exists():
            print("[*] Capturing Shot 1: Instant Scraper Overview...")
            await page.evaluate("switchView('scraper')")
            await page.fill("#url-input", "https://quotes.toscrape.com")
            await page.click("#submit-btn")
            # Wait for results to render
            await page.wait_for_selector("#results-section:not(.hidden)", timeout=30000)
            await page.wait_for_timeout(1200)
            await page.screenshot(path=str(OUTPUT_DIR / "01_instant_scraper_overview.png"))
            print("  -> Saved 01_instant_scraper_overview.png")

        # ----------------------------------------------------
        # SHOT 2: Extracted Links Interactive Table
        # ----------------------------------------------------
        if not (OUTPUT_DIR / "02_instant_scraper_links_table.png").exists():
            print("[*] Capturing Shot 2: Extracted Links Tab...")
            await page.click("#tab-btn-links")
            await page.wait_for_timeout(600)
            await page.screenshot(path=str(OUTPUT_DIR / "02_instant_scraper_links_table.png"))
            print("  -> Saved 02_instant_scraper_links_table.png")

        # ----------------------------------------------------
        # SHOT 3: Monitored Portals Dashboard & Session Vault
        # ----------------------------------------------------
        if not (OUTPUT_DIR / "03_monitored_portals_observer.png").exists():
            print("[*] Capturing Shot 3: Monitored Portals Dashboard...")
            await page.evaluate("switchView('targets')")
            await page.wait_for_timeout(1000)
            await page.screenshot(path=str(OUTPUT_DIR / "03_monitored_portals_observer.png"))
            print("  -> Saved 03_monitored_portals_observer.png")

        # ----------------------------------------------------
        # SHOT 4: State Diff Alerts & Multi-Channel Gateway
        # ----------------------------------------------------
        if not (OUTPUT_DIR / "04_state_diff_alerts_gateway.png").exists():
            print("[*] Capturing Shot 4: State Diff Alerts & Notification Gateway...")
            await page.evaluate("switchView('events')")
            await page.wait_for_timeout(1000)
            await page.screenshot(path=str(OUTPUT_DIR / "04_state_diff_alerts_gateway.png"))
            print("  -> Saved 04_state_diff_alerts_gateway.png")

        # ----------------------------------------------------
        # SHOT 5: Form Autofill Studio & Field Dissection
        # ----------------------------------------------------
        if not (OUTPUT_DIR / "05_form_autofill_studio.png").exists():
            print("[*] Capturing Shot 5: Form Autofill Studio...")
            await page.evaluate("switchView('forms')")
            await page.wait_for_timeout(600)
            await page.screenshot(path=str(OUTPUT_DIR / "05_form_autofill_studio.png"))
            print("  -> Saved 05_form_autofill_studio.png")

        # ----------------------------------------------------
        # SHOT 6: Feature Showcase & Visual Audit (Wikipedia)
        # ----------------------------------------------------
        print("[*] Capturing Shot 6: Feature Showcase & Visual Audit...")
        await page.evaluate("switchView('showcase')")
        await page.wait_for_timeout(600)
        
        # Trigger visual audit on Wikipedia Web Scraping
        await page.fill("#audit-url-input", "https://en.wikipedia.org/wiki/Web_scraping")
        await page.click("#audit-submit-btn")
        # Wait for audit results to render
        await page.wait_for_selector("#audit-results:not(.hidden)", timeout=120000)
        await page.wait_for_timeout(1500)
        await page.screenshot(path=str(OUTPUT_DIR / "06_feature_showcase_visual_audit.png"))
        print("  -> Saved 06_feature_showcase_visual_audit.png")

        # ----------------------------------------------------
        # SHOT 7: Modular Component Snapshot Gallery
        # ----------------------------------------------------
        print("[*] Capturing Shot 7: Modular Component Snapshots Gallery...")
        component_gallery = page.locator("#components-gallery-grid")
        await component_gallery.scroll_into_view_if_needed()
        await page.wait_for_timeout(600)
        await page.screenshot(path=str(OUTPUT_DIR / "07_modular_component_gallery.png"))
        print("  -> Saved 07_modular_component_gallery.png")

        # ----------------------------------------------------
        # SHOT 8: Presentation Mode Fullscreen Dashboard
        # ----------------------------------------------------
        print("[*] Capturing Shot 8: Presentation Mode Fullscreen...")
        await page.evaluate("() => { window.scrollTo(0, 0); togglePresentationMode(); }")
        await page.wait_for_timeout(800)
        await page.screenshot(path=str(OUTPUT_DIR / "08_presentation_mode_fullscreen.png"))
        print("  -> Saved 08_presentation_mode_fullscreen.png")

        # ----------------------------------------------------
        # SHOT 9: Interactive Lightbox Zoom Modal
        # ----------------------------------------------------
        print("[*] Capturing Shot 9: Lightbox Zoom Modal...")
        await page.evaluate("() => { togglePresentationMode(); openShowcaseLightbox(currentAudit.viewport_screenshot, 'Hero Viewport Snapshot (2x Retina)'); }")
        await page.wait_for_timeout(800)
        await page.screenshot(path=str(OUTPUT_DIR / "09_interactive_lightbox_modal.png"))
        print("  -> Saved 09_interactive_lightbox_modal.png")

        await browser.close()
        print("\n[+] All 9 documentation screenshots successfully captured and saved to docs/screenshots/!")

if __name__ == "__main__":
    asyncio.run(capture_all_screenshots())
