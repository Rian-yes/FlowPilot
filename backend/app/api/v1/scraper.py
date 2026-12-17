import logging
from typing import List, Literal, Optional
from urllib.parse import urlparse
from fastapi import APIRouter, HTTPException, Query, Response
from pydantic import BaseModel, Field
from curl_cffi import requests as cffi_requests
from app.config import settings
from app.crawler.page_scraper import PageScraper, ScrapeResult

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/scraper", tags=["scraper"])
page_scraper = PageScraper()

class ScrapeRequest(BaseModel):
    url: str = Field(..., description="Target webpage URL to scrape")
    mode: Literal["auto", "fast", "browser"] = Field("auto", description="'auto' to auto-detect SPA and escalate, 'fast' for high-speed curl_cffi, 'browser' for Playwright Chromium")
    wait_selector: Optional[str] = Field(None, description="CSS selector to wait for when using browser mode")
    take_screenshot: bool = Field(False, description="Whether to capture a viewport screenshot in browser mode")

@router.post("/scrape", response_model=ScrapeResult)
async def scrape_url(request: ScrapeRequest):
    """Scrapes the entire webpage using Scrapling and returns full structured data."""
    if not request.url or not request.url.strip():
        raise HTTPException(status_code=400, detail="A valid URL is required.")

    result = await page_scraper.scrape(
        url=request.url,
        mode=request.mode,
        wait_selector=request.wait_selector,
        take_screenshot=request.take_screenshot,
    )

    if not result.success:
        raise HTTPException(
            status_code=result.status_code if result.status_code >= 400 else 500,
            detail=result.error or "Failed to scrape the specified URL."
        )

    return result

@router.get("/image-proxy")
async def image_proxy(
    url: str = Query(..., description="Target image URL to proxy"),
    referer: Optional[str] = Query(None, description="Original page URL for anti-hotlink Referer header")
):
    """Proxies images to bypass hotlink / anti-leech protection (e.g. Cloudflare 403 on image CDNs)."""
    if not url or not url.startswith(("http://", "https://")):
        raise HTTPException(status_code=400, detail="Invalid image URL.")

    headers = {"User-Agent": settings.DEFAULT_USER_AGENT}
    if referer:
        headers["Referer"] = referer

    try:
        resp = cffi_requests.get(url, headers=headers, impersonate="chrome124", timeout=15)

        # Retry logic: If 403 and referer doesn't have www., try adding www.
        if resp.status_code == 403 and referer:
            parsed = urlparse(referer)
            if parsed.netloc and not parsed.netloc.startswith("www."):
                alt_ref = f"{parsed.scheme}://www.{parsed.netloc}/"
                headers["Referer"] = alt_ref
                resp = cffi_requests.get(url, headers=headers, impersonate="chrome124", timeout=15)

        if resp.status_code != 200:
            raise HTTPException(status_code=resp.status_code, detail="Failed to fetch image from upstream.")

        content_type = resp.headers.get("content-type", "image/jpeg")
        return Response(
            content=resp.content,
            media_type=content_type,
            headers={
                "Cache-Control": "public, max-age=86400",
                "Access-Control-Allow-Origin": "*",
            }
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Image proxy error: {str(e)}")

@router.get("/health")
async def health_check():
    return {"status": "healthy", "service": "FlowPilot Scraper API"}

class VLMExtractRequest(BaseModel):
    url: str
    prompt: str = "Extract all key structured entities, statuses, and metrics from this webpage."
    schema_fields: Optional[List[str]] = None
    session_name: Optional[str] = None

@router.post("/extract-vlm")
async def extract_with_vlm(payload: VLMExtractRequest):
    """Captures page screenshot with headless browser and performs visual grounding with Multimodal Gemini."""
    from app.crawler.headless_runner import HeadlessRunner
    from app.extractor.vision_agent import vision_agent
    import os

    runner = HeadlessRunner()
    try:
        crawl_res = await runner.crawl_url(
            url=payload.url,
            session_name=payload.session_name,
            take_screenshot=True,
            capture_aria=False,
        )
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"Failed to navigate and capture screenshot: {str(e)}")

    if not crawl_res.screenshot_path:
        raise HTTPException(status_code=500, detail="Failed to capture screenshot for vision grounding.")

    filename = os.path.basename(crawl_res.screenshot_path)
    screenshot_url = f"/api/v1/screenshots/{filename}"

    vlm_result = await vision_agent.extract_from_image(
        image_source=crawl_res.screenshot_path,
        prompt=payload.prompt,
        schema_fields=payload.schema_fields,
    )

    return {
        "url": payload.url,
        "title": crawl_res.title,
        "screenshot_url": screenshot_url,
        "vlm_result": vlm_result,
    }

class FeatureAuditRequest(BaseModel):
    url: str
    headed: bool = False
    capture_components: bool = True

@router.post("/feature-audit")
async def perform_feature_audit(payload: FeatureAuditRequest):
    """Executes high-resolution automated headless or headed visual audit and documents page features."""
    from app.crawler.feature_snapshotter import feature_snapshotter

    try:
        result = await feature_snapshotter.capture_and_document(
            url=payload.url,
            headed=payload.headed,
            capture_components=payload.capture_components,
        )
        return result
    except Exception as e:
        logger.error(f"Feature audit failed on {payload.url}: {e}", exc_info=True)
        raise HTTPException(status_code=502, detail=f"Visual audit failed: {str(e)}")


