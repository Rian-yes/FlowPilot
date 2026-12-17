import asyncio
import os
import shutil
from pathlib import Path
from playwright.async_api import async_playwright

SCREENSHOTS_DIR = Path("docs/screenshots")
SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)

ARTIFACT_DIR = Path(r"C:\Users\Share\.gemini\antigravity-cli\brain\ed036569-164c-4152-aaea-d3a2bddc1806")

async def capture_big_form():
    async with async_playwright() as p:
        print("Launching Chromium for 2x Retina Big Form Capture...")
        browser = await p.chromium.launch(
            channel="chrome",
            headless=True,
            args=["--force-device-scale-factor=2", "--high-dpi-support=1"]
        )

        context = await browser.new_context(
            viewport={"width": 1440, "height": 1050},
            device_scale_factor=2
        )
        page = await context.new_page()

        # 1. Navigate to Big Enterprise Application Form
        print("Navigating to http://127.0.0.1:8080/enterprise-job-application.html...")
        await page.goto("http://127.0.0.1:8080/enterprise-job-application.html", wait_until="networkidle")
        await page.wait_for_timeout(1000)

        # Snapshot 1: Unfilled big form with floating badge hovering
        snap1_path = SCREENSHOTS_DIR / "11_big_form_unfilled_floating_badge.png"
        print("Capturing Snapshot 11: Unfilled big form with floating badge...")
        await page.screenshot(path=str(snap1_path), full_page=False)

        # Snapshot 2: Open floating popover
        print("Clicking Floating Action Button to display popover...")
        await page.evaluate("""
            () => {
                const root = document.getElementById('flowpilot-floating-root');
                const fab = root.shadowRoot.getElementById('fp-fab-btn');
                fab.click();
            }
        """)
        await page.wait_for_timeout(800)

        snap2_path = SCREENSHOTS_DIR / "12_big_form_floating_popover_open.png"
        print("Capturing Snapshot 12: Floating popover open showing 40 detected fields...")
        await page.screenshot(path=str(snap2_path), full_page=False)

        # Snapshot 3: Click Auto-Fill Form Inputs
        print("Clicking '⚡ Auto-Fill Form Inputs'...")
        await page.evaluate("""
            () => {
                const root = document.getElementById('flowpilot-floating-root');
                const fillBtn = root.shadowRoot.getElementById('fp-fill-btn');
                fillBtn.click();
            }
        """)
        await page.wait_for_timeout(1200)

        # Scroll slightly up to show the top filled sections + floating toast
        await page.evaluate("window.scrollTo(0, 160)")
        await page.wait_for_timeout(600)

        snap3_path = SCREENSHOTS_DIR / "13_big_form_autofill_completed_overview.png"
        print("Capturing Snapshot 13: Filled overview with toast and emerald highlights...")
        await page.screenshot(path=str(snap3_path), full_page=False)

        # Snapshot 4: Close-up on Professional Experience & Technical Stack (Section 3 & 5)
        print("Scrolling to Professional Experience & Technical Stack sections...")
        await page.evaluate("""
            () => {
                const sections = document.querySelectorAll('section');
                if (sections.length >= 3) {
                    sections[2].scrollIntoView({ behavior: 'instant', block: 'center' });
                }
            }
        """)
        await page.wait_for_timeout(800)

        snap4_path = SCREENSHOTS_DIR / "14_big_form_section_professional_and_stack.png"
        print("Capturing Snapshot 14: Professional Experience & Stack close-up...")
        await page.screenshot(path=str(snap4_path), full_page=False)

        # Snapshot 5: Close-up on Statements, Cover Letter & Submission (Section 7)
        print("Scrolling to Statements & Submission section...")
        await page.evaluate("""
            () => {
                const sections = document.querySelectorAll('section');
                if (sections.length >= 7) {
                    sections[6].scrollIntoView({ behavior: 'instant', block: 'center' });
                }
            }
        """)
        await page.wait_for_timeout(800)

        snap5_path = SCREENSHOTS_DIR / "15_big_form_section_statements_and_submission.png"
        print("Capturing Snapshot 15: Statements, Cover Letter & Submission close-up...")
        await page.screenshot(path=str(snap5_path), full_page=False)

        await browser.close()
        print("Browser session closed.")

        # Copy all new snapshots to the Brain Artifacts directory
        new_snaps = [
            "11_big_form_unfilled_floating_badge.png",
            "12_big_form_floating_popover_open.png",
            "13_big_form_autofill_completed_overview.png",
            "14_big_form_section_professional_and_stack.png",
            "15_big_form_section_statements_and_submission.png"
        ]

        if ARTIFACT_DIR.exists():
            for s in new_snaps:
                src = SCREENSHOTS_DIR / s
                dst = ARTIFACT_DIR / s
                if src.exists():
                    shutil.copy2(src, dst)
                    print(f"Copied {s} -> {dst}")

        print("✓ All 5 high-resolution big form snapshots successfully generated!")

if __name__ == "__main__":
    asyncio.run(capture_big_form())
