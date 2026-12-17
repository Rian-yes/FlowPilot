import asyncio
import datetime
import hashlib
import logging
import re
import shutil
import time
from pathlib import Path
from typing import Any, Dict, List, Optional
from bs4 import BeautifulSoup
from pydantic import BaseModel, Field
from playwright.async_api import async_playwright, Browser, BrowserContext, Page

from app.config import settings

logger = logging.getLogger(__name__)

class ComponentSnapshot(BaseModel):
    name: str
    selector: Optional[str] = None
    screenshot_url: str
    description: str

class FeatureItem(BaseModel):
    title: str
    content: str
    category: str

class FeatureAuditResult(BaseModel):
    url: str
    title: str
    subtitle: Optional[str] = None
    timestamp: str
    browser_mode: str
    full_page_screenshot: str
    viewport_screenshot: str
    components: List[ComponentSnapshot] = Field(default_factory=list)
    features: List[FeatureItem] = Field(default_factory=list)
    toc: List[Dict[str, Any]] = Field(default_factory=list)
    infobox_data: Dict[str, str] = Field(default_factory=dict)
    stats: Dict[str, Any] = Field(default_factory=dict)
    summary_markdown: str = ""

class FeatureSnapshotter:
    """Automates headless or headed browser visual audits and feature extraction."""

    def __init__(self, output_dir: Optional[Path] = None):
        self.output_dir = output_dir or (settings.SCREENSHOT_STORAGE_PATH / "features")
        self.output_dir.mkdir(parents=True, exist_ok=True)

    async def capture_and_document(
        self,
        url: str,
        headed: bool = False,
        capture_components: bool = True,
        timeout_ms: int = 30000,
    ) -> FeatureAuditResult:
        """Captures 2x retina screenshots and structures article features."""
        url = url.strip()
        if not url.startswith(("http://", "https://", "data:", "file://")):
            url = f"https://{url}"

        url_hash = hashlib.md5(f"{url}_{time.time()}".encode()).hexdigest()[:8]
        timestamp = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
        browser_mode_str = "Headed Browser" if headed else "Headless Chrome (2x Retina)"

        components: List[ComponentSnapshot] = []

        async with async_playwright() as p:
            launch_kwargs = {
                "headless": not headed,
                "args": [
                    "--disable-dev-shm-usage",
                    "--no-sandbox",
                    "--force-device-scale-factor=2",
                ],
            }
            if settings.BROWSER_CHANNEL:
                launch_kwargs["channel"] = settings.BROWSER_CHANNEL

            try:
                browser: Browser = await p.chromium.launch(**launch_kwargs)
            except Exception as e:
                logger.warning(f"Failed to launch with channel {settings.BROWSER_CHANNEL}: {e}")
                launch_kwargs.pop("channel", None)
                browser = await p.chromium.launch(**launch_kwargs)

            # High-DPI Presentation Viewport (1440x900 @ 2x)
            context: BrowserContext = await browser.new_context(
                user_agent=settings.DEFAULT_USER_AGENT,
                viewport={"width": 1440, "height": 900},
                device_scale_factor=2,
            )
            page: Page = await context.new_page()

            logger.info(f"Navigating to {url} for feature documentation audit (headed={headed})...")
            await page.goto(url, wait_until="load", timeout=timeout_ms)

            # Wait for content rendering
            try:
                await page.wait_for_selector("body", timeout=5000)
                await page.wait_for_load_state("networkidle", timeout=3000)
            except Exception:
                pass

            # 1. Capture Viewport Hero Screenshot
            viewport_file = self.output_dir / f"viewport_{url_hash}.png"
            await page.screenshot(path=str(viewport_file), full_page=False)
            viewport_url = f"/api/v1/screenshots/features/viewport_{url_hash}.png"

            # 2. Scroll gently down to load lazy assets
            try:
                await page.evaluate("""async () => {
                    await new Promise((resolve) => {
                        let totalHeight = 0;
                        const distance = 600;
                        const timer = setInterval(() => {
                            const scrollHeight = document.body.scrollHeight;
                            window.scrollBy(0, distance);
                            totalHeight += distance;
                            if (totalHeight >= Math.min(scrollHeight, 4000)) {
                                clearInterval(timer);
                                window.scrollTo(0, 0);
                                resolve();
                            }
                        }, 60);
                    });
                }""")
                await page.wait_for_timeout(600)
            except Exception:
                pass

            # 3. Capture Full-Page High-Res Screenshot
            full_file = self.output_dir / f"fullpage_{url_hash}.png"
            try:
                await page.screenshot(path=str(full_file), full_page=True, timeout=45000)
            except Exception as e:
                logger.warning(f"Full-page screenshot capture timed out or failed: {e}. Falling back to viewport.")
                shutil.copyfile(viewport_file, full_file)
            full_page_url = f"/api/v1/screenshots/features/fullpage_{url_hash}.png"

            # 4. Component-level visual snapshots
            if capture_components:
                component_targets = [
                    {
                        "name": "Infobox / Key Facts Summary",
                        "selectors": [
                            "table.infobox",
                            ".vcard",
                            ".infobox_v3",
                            "aside.portable-infobox",
                            ".sidebar-content",
                        ],
                        "description": "Structured metadata table summarizing core properties and key facts.",
                    },
                    {
                        "name": "Table of Contents (TOC)",
                        "selectors": [
                            "#toc",
                            "nav.vector-toc",
                            "nav[aria-label='Contents']",
                            ".toc",
                            "div[role='navigation'][aria-labelledby='mw-toc-heading']",
                        ],
                        "description": "Hierarchical outline of article sections and topic breakdown.",
                    },
                    {
                        "name": "Lead Summary & Article Header",
                        "selectors": [
                            "#content header, .mw-content-container #firstHeading",
                            "#bodyContent > .mw-parser-output > p:not(.mw-empty-elt):first-of-type",
                            "#firstHeading",
                        ],
                        "description": "Lead paragraph introducing the subject and scope.",
                    },
                    {
                        "name": "References & Citations",
                        "selectors": [
                            ".reflist",
                            ".references",
                            "#mw-content-text .mw-references-wrap",
                        ],
                        "description": "Scholarly and academic references substantiating facts.",
                    },
                ]

                for comp in component_targets:
                    for sel in comp["selectors"]:
                        try:
                            loc = page.locator(sel).first
                            if await loc.count() > 0 and await loc.is_visible(timeout=1000):
                                comp_file = self.output_dir / f"{comp['name'].lower().replace(' ', '_').replace('/', '_')}_{url_hash}.png"
                                await loc.screenshot(path=str(comp_file), timeout=8000)
                                comp_url = f"/api/v1/screenshots/features/{comp_file.name}"
                                components.append(
                                    ComponentSnapshot(
                                        name=comp["name"],
                                        selector=sel,
                                        screenshot_url=comp_url,
                                        description=comp["description"],
                                    )
                                )
                                break
                        except Exception:
                            continue

            # 5. Extract DOM & Semantic Features
            html = await page.content()
            page_title = await page.title()
            await browser.close()

        # Parse HTML with BeautifulSoup for structural feature extraction
        soup = BeautifulSoup(html, "html.parser")

        # Title resolution
        heading_el = soup.find("h1", id="firstHeading") or soup.find("h1")
        resolved_title = heading_el.get_text(strip=True) if heading_el else page_title

        subtitle_el = soup.find("div", id="siteSub")
        subtitle = subtitle_el.get_text(strip=True) if subtitle_el else "From Wikipedia, the free encyclopedia"

        # Content container resolution
        content_container = soup.find("div", id="mw-content-text") or soup.find("div", id="content") or soup.body or soup
        parser_outputs = content_container.find_all("div", class_="mw-parser-output")
        if parser_outputs:
            parser_output = max(parser_outputs, key=lambda el: len(el.get_text(strip=True)))
        else:
            parser_output = content_container

        # Lead paragraph / summary
        lead_summary = ""
        for p_tag in parser_output.find_all("p"):
            text = p_tag.get_text(strip=True)
            text_cleaned = re.sub(r"\[\d+\]", "", text).strip()
            if len(text_cleaned) > 80:
                lead_summary = text_cleaned
                break

        # Table of Contents
        toc_items = []
        for h in soup.find_all(["h2", "h3", "h4"]):
            span_headline = h.find("span", class_="mw-headline") or h
            text = span_headline.get_text(strip=True)
            text_cleaned = re.sub(r"\[edit\]", "", text).strip()
            if text_cleaned and text_cleaned not in ("Contents", "Navigation", "Personal tools"):
                level = int(h.name[1])
                h_id = h.get("id") or (span_headline.get("id") if span_headline else "")
                toc_items.append({"level": level, "title": text_cleaned, "id": h_id})

        # Infobox key-value facts
        infobox_data = {}
        infobox = soup.select_one("table.infobox, .infobox, table.vcard, .sidebar, aside.portable-infobox")
        if infobox:
            for tr in infobox.find_all(["tr", "div"]):
                th = tr.find(["th", "td", "div"], class_="infobox-label") or tr.find("th")
                td = tr.find(["td", "div"], class_="infobox-data") or tr.find("td")
                if th and td and th != td:
                    k = re.sub(r"\s+", " ", th.get_text(strip=True))
                    v = re.sub(r"\s+", " ", td.get_text(strip=True))
                    v_clean = re.sub(r"\[\d+\]", "", v).strip()
                    if k and v_clean and 1 < len(k) < 60:
                        infobox_data[k] = v_clean[:250]

        # Statistics
        all_text = parser_output.get_text(" ", strip=True)
        words = re.findall(r"\b\w+\b", all_text)
        word_count = len(words)
        read_time = max(1, round(word_count / 220))

        headings_count = len(soup.find_all(["h1", "h2", "h3", "h4"]))
        images_count = len(soup.find_all("img"))
        reflist = soup.find("div", class_="reflist") or soup.find("ol", class_="references")
        citations_count = len(reflist.find_all("li")) if reflist else len(soup.find_all("sup", class_="reference"))

        all_links = soup.find_all("a", href=True)
        internal_links = sum(1 for a in all_links if a["href"].startswith(("/wiki/", "#")))
        external_links = sum(1 for a in all_links if a["href"].startswith(("http://", "https://")))

        stats = {
            "word_count": word_count,
            "estimated_read_time_min": read_time,
            "headings_count": headings_count,
            "images_count": images_count,
            "citations_count": citations_count,
            "internal_links_count": internal_links,
            "external_links_count": external_links,
        }

        # Documented Features List
        features = [
            FeatureItem(
                title="Lead Summary & Scope",
                content=lead_summary or "Article introduction and subject scope definition.",
                category="Summary",
            ),
            FeatureItem(
                title="Hierarchical Table of Contents",
                content=f"Documented {len(toc_items)} top-level sections and subsections providing an organized topic roadmap.",
                category="Structure",
            ),
            FeatureItem(
                title="Structured Infobox Data",
                content=f"Extracted {len(infobox_data)} canonical key-value facts and categorical specifications.",
                category="Metadata",
            ),
            FeatureItem(
                title="Scholarly Citation Network",
                content=f"Supported by {citations_count} verified citations and references with {external_links} external links.",
                category="Citations",
            ),
        ]

        # Summary Markdown
        markdown_lines = [
            f"# Feature Audit: {resolved_title}",
            f"> **Source:** [{url}]({url}) | **Captured:** {timestamp} | **Mode:** {browser_mode_str}",
            "",
            "## 1. Executive Summary",
            lead_summary,
            "",
            "## 2. Quantitative Content Metrics",
            f"- **Word Count:** {word_count:,} words",
            f"- **Estimated Read Time:** ~{read_time} minutes",
            f"- **Document Sections:** {len(toc_items)} outline headings",
            f"- **Verified Citations:** {citations_count} references",
            f"- **Media Assets:** {images_count} figures/images",
            "",
            "## 3. Key Facts (Infobox)",
        ]
        if infobox_data:
            for k, v in list(infobox_data.items())[:10]:
                markdown_lines.append(f"- **{k}:** {v}")
        else:
            markdown_lines.append("*No infobox table detected.*")

        markdown_lines.extend([
            "",
            "## 4. Table of Contents Hierarchy",
        ])
        for item in toc_items[:15]:
            indent = "  " * (item["level"] - 2)
            markdown_lines.append(f"{indent}- {item['title']}")

        summary_markdown = "\n".join(markdown_lines)

        return FeatureAuditResult(
            url=url,
            title=resolved_title,
            subtitle=subtitle,
            timestamp=timestamp,
            browser_mode=browser_mode_str,
            full_page_screenshot=full_page_url,
            viewport_screenshot=viewport_url,
            components=components,
            features=features,
            toc=toc_items,
            infobox_data=infobox_data,
            stats=stats,
            summary_markdown=summary_markdown,
        )

feature_snapshotter = FeatureSnapshotter()
