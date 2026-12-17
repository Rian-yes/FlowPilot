import asyncio
import base64
import hashlib
import logging
import re
import time
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional, Tuple
from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup
import markdownify
from pydantic import BaseModel, Field
from scrapling import Selector

from app.config import settings
from app.crawler.headless_runner import HeadlessRunner

logger = logging.getLogger(__name__)

class ScrapedHeading(BaseModel):
    level: str
    text: str

class ScrapedLink(BaseModel):
    text: str
    href: str
    is_external: bool

class ScrapedImage(BaseModel):
    src: str
    alt: str = ""
    title: str = ""
    caption: str = ""
    width: Optional[int] = None
    height: Optional[int] = None
    format: str = "IMAGE"
    category: str = "photo"  # "photo", "diagram", "illustration", "logo", "icon"
    is_content_image: bool = True
    srcset: Optional[str] = None
    high_res: Optional[str] = None

class ScrapedTable(BaseModel):
    headers: List[str]
    rows: List[List[str]]

class ScrapeMetadata(BaseModel):
    title: str = ""
    description: str = ""
    keywords: str = ""
    author: str = ""
    og_title: str = ""
    og_description: str = ""
    og_image: str = ""
    canonical: str = ""

class ScrapeResult(BaseModel):
    success: bool
    url: str
    mode: str
    escalated_from_fast: bool = False
    status_code: int = 200
    duration_ms: float = 0.0
    metadata: ScrapeMetadata
    headings: List[ScrapedHeading] = []
    links: List[ScrapedLink] = []
    images: List[ScrapedImage] = []
    tables: List[ScrapedTable] = []
    markdown: str = ""
    text_content: str = ""
    content_hash: str = ""
    html_length: int = 0
    raw_html: str = ""
    screenshot_base64: Optional[str] = None
    error: Optional[str] = None

SPA_JS_INDICATORS = [
    "you need to enable javascript to run this app",
    "javascript is required",
    "please enable javascript",
    "enable javascript to run this app",
    "requires javascript to be enabled",
]

def is_spa_requiring_js(html: str) -> bool:
    """Checks if the raw HTML indicates a JavaScript-dependent Single Page Application."""
    lower = html.lower()
    for indicator in SPA_JS_INDICATORS:
        if indicator in lower:
            return True
    if ('<div id="root"></div>' in html or '<div id="app"></div>' in html or '<div id="__next"></div>' in html) and len(html) < 5000:
        return True
    return False

UI_ASSET_KEYWORDS = [
    "/icons/", "oojs_ui", "wordmark", "tagline", "wikimedia.svg",
    "mediawiki_compact.svg", "enwiki-25", "semi-protection",
    "cscr-featured", "stylised_atom", "symbol_category", "favicon",
    "pixel.gif", "spacer.gif", "blank.gif", "avatar-placeholder",
    "sprite", "button-icon", "ui-icon", "centralautologin", "1x1"
]

def parse_srcset_entries(srcset_str: str, base_url: str) -> List[Dict[str, Any]]:
    """Parses srcset or data-srcset into candidate URLs and resolution weights."""
    results = []
    if not srcset_str or not srcset_str.strip():
        return results
    entries = re.split(r',\s+(?=[^\s]+)', srcset_str.strip())
    for entry in entries:
        parts = entry.strip().split()
        if not parts:
            continue
        candidate_url = parts[0].strip().strip('"\'')
        if not candidate_url or candidate_url.startswith(('javascript:', 'mailto:', 'tel:', '#')):
            continue
        if candidate_url.startswith('data:') and len(candidate_url) < 150:
            continue
        candidate_url = re.sub(r'\s+', '%20', candidate_url)
        abs_u = urljoin(base_url, candidate_url)
        desc = parts[1] if len(parts) > 1 else '1x'
        score = 1.0
        if desc.endswith('x'):
            try:
                score = float(desc[:-1])
            except Exception:
                pass
        elif desc.endswith('w'):
            try:
                score = float(desc[:-1]) / 400.0
            except Exception:
                pass
        results.append({'url': abs_u, 'score': score, 'descriptor': desc})
    results.sort(key=lambda x: x['score'], reverse=True)
    return results

def detect_image_format(url_str: str) -> str:
    """Extracts uppercase clean file format from URL path."""
    path = urlparse(url_str).path.lower()
    for ext in ['jpeg', 'jpg', 'png', 'webp', 'svg', 'gif', 'avif', 'tiff', 'tif', 'bmp', 'ico']:
        if f'.{ext}' in path:
            return 'JPG' if ext == 'jpeg' else ext.upper()
    return 'IMAGE'

class PageScraper:
    """Complete web page scraper utilizing Scrapling for traditional DOM/XPath/CSS parsing."""

    def __init__(self):
        self.headless_runner = HeadlessRunner()

    async def scrape(
        self,
        url: str,
        mode: Literal["auto", "fast", "browser"] = "auto",
        wait_selector: Optional[str] = None,
        take_screenshot: bool = False,
        timeout_ms: int = 30000,
        session_name: Optional[str] = None,
        browser_steps: Optional[List[Dict[str, Any]]] = None,
    ) -> ScrapeResult:
        """Fetches and completely extracts structured data, links, images, tables, and markdown."""
        start_time = time.perf_counter()
        url = url.strip()
        if not url.startswith(("http://", "https://", "data:", "file://")):
            url = f"https://{url}"

        html_content = ""
        status_code = 200
        screenshot_path = None
        escalated_from_fast = False

        try:
            if mode == "browser" or browser_steps or url.startswith("data:") or (session_name and self.headless_runner.session_manager.session_exists(session_name)):
                crawl_res = await self.headless_runner.crawl_url(
                    url=url,
                    session_name=session_name,
                    wait_selector=wait_selector,
                    take_screenshot=take_screenshot,
                    capture_aria=False,
                    browser_steps=browser_steps,
                )
                html_content = crawl_res.html
                status_code = crawl_res.status_code
                screenshot_path = crawl_res.screenshot_path
            else:
                # First attempt: Fast HTTP fetch with Chrome TLS fingerprint impersonation
                crawl_res = await asyncio.to_thread(self.headless_runner.fetch_static, url, session_name)
                html_content = crawl_res.html
                status_code = crawl_res.status_code

                # Auto-escalation: If this is an SPA that requires JavaScript to render
                if is_spa_requiring_js(html_content):
                    logger.info(f"Detected JavaScript requirement for {url}. Automatically escalating to headless browser...")
                    crawl_res = await self.headless_runner.crawl_url(
                        url=url,
                        session_name=session_name,
                        wait_selector=wait_selector,
                        take_screenshot=take_screenshot,
                        capture_aria=False,
                    )
                    html_content = crawl_res.html
                    status_code = crawl_res.status_code
                    screenshot_path = crawl_res.screenshot_path
                    mode = "browser"
                    escalated_from_fast = True

            # Clean out noscript warning tags if real content exists so obsolete warnings do not pollute output
            clean_html = re.sub(r'<noscript\b[^>]*>[\s\S]*?<\/noscript>', '', html_content, flags=re.IGNORECASE)

            # Resolve all relative src and href attributes to absolute URLs
            def resolve_relative_attr(match):
                attr = match.group(1)
                quote = match.group(2)
                val = match.group(3).strip()
                if not val.startswith(("http://", "https://", "data:", "#", "javascript:", "mailto:", "tel:")):
                    return f'{attr}={quote}{urljoin(url, val)}{quote}'
                return match.group(0)

            clean_html = re.sub(r'\b(src|href)=(["\'])([^"\'>\s]+)\2', resolve_relative_attr, clean_html, flags=re.IGNORECASE)

            # Parse with Scrapling Selector
            selector = Selector(clean_html or html_content, url=url, adaptive=True)
            domain = urlparse(url).netloc.lower()

            # 1. Metadata Extraction
            title = (
                selector.css("title::text").get()
                or selector.css('meta[property="og:title"]::attr(content)').get()
                or ""
            ).strip()

            description = (
                selector.css('meta[name="description"]::attr(content)').get()
                or selector.css('meta[property="og:description"]::attr(content)').get()
                or ""
            ).strip()

            keywords = (
                selector.css('meta[name="keywords"]::attr(content)').get()
                or ""
            ).strip()

            author = (
                selector.css('meta[name="author"]::attr(content)').get()
                or ""
            ).strip()

            canonical = (
                selector.css('link[rel="canonical"]::attr(href)').get()
                or ""
            ).strip()

            og_title = (
                selector.css('meta[property="og:title"]::attr(content)').get()
                or ""
            ).strip()

            og_description = (
                selector.css('meta[property="og:description"]::attr(content)').get()
                or ""
            ).strip()

            og_image = (
                selector.css('meta[property="og:image"]::attr(content)').get()
                or ""
            ).strip()
            if og_image:
                og_image = urljoin(url, og_image)

            meta = ScrapeMetadata(
                title=title,
                description=description,
                keywords=keywords,
                author=author,
                og_title=og_title,
                og_description=og_description,
                og_image=og_image,
                canonical=canonical,
            )

            # 2. Headings Extraction
            headings: List[ScrapedHeading] = []
            for h in selector.css("h1, h2, h3, h4, h5, h6"):
                text = (h.text or "").strip()
                if text:
                    tag_name = getattr(h, "tag", "h").lower()
                    headings.append(ScrapedHeading(level=tag_name, text=text))

            # 3. Links Extraction (deduplicated, absolute URLs)
            links: List[ScrapedLink] = []
            seen_links = set()
            for a in selector.css("a[href]"):
                raw_href = a.attrib.get("href", "").strip()
                if not raw_href or raw_href.startswith(("#", "javascript:", "mailto:", "tel:")):
                    continue
                abs_href = urljoin(url, raw_href)
                if abs_href in seen_links:
                    continue
                seen_links.add(abs_href)

                link_text = (a.text or "").strip() or abs_href
                link_netloc = urlparse(abs_href).netloc.lower()
                is_ext = bool(link_netloc and link_netloc != domain)
                links.append(ScrapedLink(text=link_text, href=abs_href, is_external=is_ext))

            # 4. Images Extraction (resolves standard, lazy-loaded, picture, and srcset attributes)
            images: List[ScrapedImage] = []
            seen_imgs = set()
            soup = BeautifulSoup(clean_html or html_content, "html.parser")

            # Check all picture tags for high-res sources
            for pic in soup.find_all("picture"):
                for source in pic.find_all("source"):
                    source_srcset = source.get("srcset", "").strip() or source.get("data-srcset", "").strip()
                    if source_srcset:
                        entries = parse_srcset_entries(source_srcset, url)
                        if entries:
                            top_candidate = entries[0]["url"]
                            norm_key = top_candidate.split("?")[0].lower()
                            if norm_key not in seen_imgs:
                                seen_imgs.add(norm_key)
                                fmt = detect_image_format(top_candidate)
                                images.append(
                                    ScrapedImage(
                                        src=top_candidate,
                                        alt="",
                                        title="",
                                        caption="",
                                        format=fmt,
                                        category="photo" if fmt in ["JPG", "PNG", "WEBP", "AVIF"] else "diagram",
                                        is_content_image=True,
                                        srcset=source_srcset,
                                        high_res=top_candidate,
                                    )
                                )

            # Check all img tags
            for img in soup.find_all("img"):
                src = img.get("src", "").strip()
                srcset = img.get("srcset", "").strip() or img.get("data-srcset", "").strip()
                alt = (img.get("alt") or "").strip()
                title = (img.get("title") or "").strip()

                # Width and height resolution
                w_val = img.get("data-file-width") or img.get("width")
                h_val = img.get("data-file-height") or img.get("height")
                w: Optional[int] = None
                h: Optional[int] = None
                try:
                    if w_val:
                        w = int(float(str(w_val).replace("px", "").strip()))
                    if h_val:
                        h = int(float(str(h_val).replace("px", "").strip()))
                except Exception:
                    pass

                # Caption extraction from nearest figure or thumbnail container
                caption = ""
                container = img.find_parent(class_=["thumbinner", "figure", "thumb", "gallerybox", "wp-caption"]) or img.find_parent("figure")
                if container:
                    cap_el = container.find(class_=["thumbcaption", "figcaption", "gallerytext", "caption", "wp-caption-text"]) or container.find("figcaption")
                    if cap_el:
                        caption = cap_el.get_text(" ", strip=True)
                        caption = re.sub(r'\[\d+\]|\[edit\]', '', caption).strip()

                # Responsive srcset candidate parsing
                srcset_candidates = parse_srcset_entries(srcset, url)

                candidates = [
                    img.get("data-hi-res-src"),
                    img.get("data-zoom-image"),
                    img.get("data-original"),
                    img.get("data-src"),
                    img.get("data-lazy-src"),
                    img.get("data-full-src"),
                    src,
                ]

                best_src = None
                high_res = None

                if srcset_candidates:
                    high_res = srcset_candidates[0]["url"]
                    best_src = srcset_candidates[0]["url"]
                else:
                    for c in candidates:
                        if c and str(c).strip():
                            c_clean = str(c).strip().strip('"\'')
                            if c_clean.startswith(("javascript:", "mailto:", "tel:", "#")):
                                continue
                            if c_clean.startswith("data:") and len(c_clean) < 150:
                                continue
                            if any(bad in c_clean for bad in ["${", "{{", "<%"]):
                                continue
                            c_clean = re.sub(r'\s+', '%20', c_clean)
                            best_src = urljoin(url, c_clean)
                            high_res = best_src
                            break

                if not best_src:
                    continue

                # Deduplicate by normalized URL
                norm_key = best_src.split("?")[0].lower()
                if norm_key in seen_imgs:
                    continue
                seen_imgs.add(norm_key)

                fmt = detect_image_format(best_src)

                # Classify UI assets/icons vs real content photos
                is_ui_asset = any(k in best_src.lower() for k in UI_ASSET_KEYWORDS)
                classes = " ".join(img.get("class") or []).lower()
                if any(cls in classes for cls in ["mw-logo-icon", "mw-logo-wordmark", "mw-logo-tagline", "ui-icon"]):
                    is_ui_asset = True

                if w is not None and h is not None:
                    if w <= 32 and h <= 32:
                        is_ui_asset = True

                category = "photo"
                if is_ui_asset:
                    if any(l in best_src.lower() or l in classes for l in ["logo", "wordmark", "tagline"]):
                        category = "logo"
                    else:
                        category = "icon"
                elif fmt == "SVG" or "diagram" in alt.lower() or "chart" in alt.lower() or "schematic" in alt.lower():
                    category = "diagram"
                elif fmt in ["JPG", "PNG", "WEBP", "AVIF", "TIFF", "TIF"]:
                    category = "photo"
                elif fmt == "GIF":
                    category = "illustration"
                else:
                    category = "photo"

                images.append(
                    ScrapedImage(
                        src=best_src,
                        alt=alt,
                        title=title,
                        caption=caption,
                        width=w,
                        height=h,
                        format=fmt,
                        category=category,
                        is_content_image=not is_ui_asset,
                        srcset=srcset or None,
                        high_res=high_res,
                    )
                )

            # If og_image exists and was not captured, prepend it as the lead featured image
            if og_image and og_image.strip():
                clean_og = og_image.strip()
                norm_og = clean_og.split("?")[0].lower()
                if norm_og not in seen_imgs:
                    seen_imgs.add(norm_og)
                    images.insert(0, ScrapedImage(
                        src=clean_og,
                        alt="Featured Lead Image",
                        title="OpenGraph Cover Image",
                        caption="Primary cover visual extracted from webpage metadata.",
                        format=detect_image_format(clean_og),
                        category="photo",
                        is_content_image=True,
                        high_res=clean_og
                    ))

            # Sort images: Content photos & diagrams first (by resolution and caption quality), then assets
            def img_sort_key(img_item: ScrapedImage) -> int:
                if img_item.is_content_image:
                    if img_item.category == "photo":
                        res_score = (img_item.width or 100) * (img_item.height or 100)
                        bonus = 1000000 if img_item.caption else (500000 if img_item.alt else 0)
                        return 20000000 + bonus + min(res_score, 10000000)
                    elif img_item.category == "diagram":
                        return 15000000
                    return 10000000
                else:
                    if img_item.category == "logo":
                        return 5000000
                    return 1000000

            images.sort(key=img_sort_key, reverse=True)

            # 5. Tables Extraction
            tables: List[ScrapedTable] = []
            for table_el in selector.css("table"):
                headers = [
                    (th.text or "").strip()
                    for th in table_el.css("th")
                    if (th.text or "").strip()
                ]
                rows = []
                for tr in table_el.css("tr"):
                    row_vals = [
                        (td.text or "").strip()
                        for td in tr.css("td")
                    ]
                    if any(row_vals):
                        rows.append(row_vals)
                if headers or rows:
                    tables.append(ScrapedTable(headers=headers, rows=rows))

            # 6. Markdown Conversion & Clean Text
            soup_for_md = BeautifulSoup(clean_html or html_content, "html.parser")

            # Remove scripts, styles, noscript, svg, template, and iframes
            for el in soup_for_md.find_all(["script", "style", "noscript", "svg", "template", "iframe"]):
                el.decompose()

            # Remove navigation and utility chrome that clutters markdown
            for el in soup_for_md.find_all(class_=["mw-jump-link", "vector-header", "vector-settings", "vector-menu", "noprint"]):
                el.decompose()

            # Find primary content container if available
            target_container = (
                soup_for_md.find("div", id="mw-content-text")
                or soup_for_md.find("article")
                or soup_for_md.find("main")
                or soup_for_md.find("div", class_=re.compile(r"content|post-body|entry-content|article", re.I))
                or soup_for_md.body
                or soup_for_md
            )

            # Fix relative URLs inside target container for markdown links and images
            for a_el in target_container.find_all("a", href=True):
                a_el["href"] = urljoin(url, a_el["href"])
            for img_el in target_container.find_all("img"):
                img_src = img_el.get("src")
                if img_src:
                    img_el["src"] = urljoin(url, img_src)

            md = markdownify.markdownify(
                str(target_container),
                heading_style="ATX",
                strip=["script", "style", "noscript", "svg", "template"]
            )
            # Normalize excessive newlines in markdown
            lines = [l.rstrip() for l in md.splitlines()]
            cleaned_md = re.sub(r'\n{3,}', '\n\n', "\n".join(lines)).strip()

            # Clean readable text from container
            clean_text = target_container.get_text(" ", strip=True)
            clean_text = re.sub(r'\s+', ' ', clean_text).strip()

            # Content hash
            content_hash = hashlib.sha256(html_content.encode("utf-8")).hexdigest()

            # Optional screenshot base64
            screenshot_base64 = None
            if screenshot_path and Path(screenshot_path).is_file():
                with open(screenshot_path, "rb") as f:
                    b64_data = base64.b64encode(f.read()).decode("utf-8")
                    screenshot_base64 = f"data:image/png;base64,{b64_data}"

            elapsed_ms = round((time.perf_counter() - start_time) * 1000, 2)

            return ScrapeResult(
                success=True,
                url=url,
                mode=mode,
                escalated_from_fast=escalated_from_fast,
                status_code=status_code,
                duration_ms=elapsed_ms,
                metadata=meta,
                headings=headings,
                links=links,
                images=images,
                tables=tables,
                markdown=cleaned_md,
                text_content=clean_text,
                content_hash=content_hash,
                html_length=len(html_content),
                raw_html=html_content,
                screenshot_base64=screenshot_base64,
            )

        except Exception as e:
            elapsed_ms = round((time.perf_counter() - start_time) * 1000, 2)
            logger.error(f"Scraping failed for {url}: {e}", exc_info=True)
            return ScrapeResult(
                success=False,
                url=url,
                mode=mode,
                status_code=status_code or 500,
                duration_ms=elapsed_ms,
                metadata=ScrapeMetadata(),
                error=str(e),
            )
