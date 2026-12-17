import asyncio
import logging
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from app.config import settings
from app.crawler.headless_runner import HeadlessRunner
from app.crawler.session_manager import SessionManager

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/sessions", tags=["Sessions"])
session_manager = SessionManager()
_active_recordings: Dict[str, asyncio.Event] = {}

class SessionUploadRequest(BaseModel):
    session_name: str
    cookies: List[Dict[str, Any]] = []
    local_storage: Dict[str, Any] = {}

class SessionTestRequest(BaseModel):
    session_name: str
    url: str

class SessionRecordRequest(BaseModel):
    session_name: Optional[str] = None
    url: str = "https://www.google.com"
    timeout_seconds: int = 120

class SessionStopRecordRequest(BaseModel):
    session_name: str

class SessionRenameRequest(BaseModel):
    new_name: str

@router.get("/")
async def list_sessions():
    """Lists all stored browser authentication sessions with cookie and domain statistics."""
    return session_manager.list_sessions()

@router.get("/{session_name}")
async def get_session(session_name: str):
    """Retrieves session details and stored credentials structure."""
    session_data = session_manager.get_session(session_name)
    if not session_data:
        raise HTTPException(status_code=404, detail=f"Session '{session_name}' not found.")
    return session_data

@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_session(payload: SessionUploadRequest):
    """Uploads cookies and localStorage from an external export or browser extension."""
    if not payload.session_name:
        raise HTTPException(status_code=400, detail="session_name is required.")

    path = session_manager.import_session(
        session_name=payload.session_name,
        session_data={
            "cookies": payload.cookies,
            "local_storage": payload.local_storage,
        },
    )
    return {
        "success": True,
        "session_name": payload.session_name,
        "cookie_count": len(payload.cookies),
        "file_path": str(path),
    }

@router.patch("/{session_name}/rename", status_code=status.HTTP_200_OK)
async def rename_session(session_name: str, payload: SessionRenameRequest):
    """Renames a stored session and updates any targets referencing it."""
    from sqlalchemy import update
    from app.state.database import AsyncSessionLocal
    from app.state.models import Target

    new_name = (payload.new_name or "").strip()
    if not new_name:
        raise HTTPException(status_code=400, detail="new_name is required.")
    try:
        renamed = session_manager.rename_session(session_name, new_name)
    except ValueError as e:
        raise HTTPException(status_code=409, detail=str(e))
    if not renamed:
        raise HTTPException(status_code=404, detail=f"Session '{session_name}' not found or invalid name.")

    async with AsyncSessionLocal() as db:
        await db.execute(update(Target).where(Target.session_name == session_name).values(session_name=renamed))
        await db.commit()

    return {"success": True, "old_name": session_name, "session_name": renamed}

@router.delete("/{session_name}", status_code=status.HTTP_200_OK)
async def delete_session(session_name: str):
    """Deletes a stored session."""
    deleted = session_manager.delete_session(session_name)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Session '{session_name}' not found.")
    return {"success": True, "message": f"Session '{session_name}' deleted successfully."}

@router.post("/test")
async def test_session(payload: SessionTestRequest):
    """Navigates to a target URL with the requested session injected to verify login validity."""
    if not session_manager.session_exists(payload.session_name):
        raise HTTPException(status_code=404, detail=f"Session '{payload.session_name}' does not exist.")

    runner = HeadlessRunner()
    try:
        crawl_res = await runner.crawl_url(
            url=payload.url,
            session_name=payload.session_name,
            take_screenshot=True,
            capture_aria=False,
        )
        screenshot_url = None
        if crawl_res.screenshot_path:
            import os
            filename = os.path.basename(crawl_res.screenshot_path)
            screenshot_url = f"/api/v1/screenshots/{filename}"

        return {
            "success": crawl_res.status_code < 400,
            "status_code": crawl_res.status_code,
            "title": crawl_res.title,
            "url": crawl_res.url,
            "screenshot": screenshot_url,
        }
    except Exception as e:
        logger.error(f"Failed to test session '{payload.session_name}' on {payload.url}: {e}")
        raise HTTPException(status_code=500, detail=f"Session verification failed: {str(e)}")

@router.post("/record-headed/stop")
async def stop_headed_recording(payload: SessionStopRecordRequest):
    """Signals an active headed recording session to save immediately and close."""
    stop_event = _active_recordings.get(payload.session_name)
    if not stop_event:
        raise HTTPException(status_code=404, detail=f"No active recording for '{payload.session_name}'.")
    stop_event.set()
    return {"success": True, "message": f"Stop signal sent for '{payload.session_name}'."}

@router.post("/record-headed")
async def record_headed_session(payload: SessionRecordRequest):
    """Launches a headed browser window allowing the user to complete login/CAPTCHA manually.
    Continuously snapshots cookies, localStorage, and the full current URL so closing the browser
    never loses captured state, and auto-detects login transitions."""
    from urllib.parse import urlparse
    import uuid
    from playwright.async_api import async_playwright

    session_name = (payload.session_name or "").strip() or f"session_{uuid.uuid4().hex[:8]}"

    launch_kwargs = {
        "headless": False,
        "args": ["--start-maximized"],
    }
    if settings.BROWSER_CHANNEL:
        launch_kwargs["channel"] = settings.BROWSER_CHANNEL

    stop_event = asyncio.Event()
    _active_recordings[session_name] = stop_event

    last_url = payload.url
    login_detected = False

    try:
        async with async_playwright() as p:
            try:
                browser = await p.chromium.launch(**launch_kwargs)
            except Exception:
                launch_kwargs.pop("channel", None)
                browser = await p.chromium.launch(**launch_kwargs)

            context = await browser.new_context(
                no_viewport=True,
            )

            # Expose binding & inject floating "Save & Stop" button into every page of the headed browser
            await context.expose_binding("flowpilotStopRecording", lambda source: stop_event.set())
            await context.add_init_script("""
                (() => {
                    const injectBar = () => {
                        if (document.getElementById('flowpilot-recorder-overlay')) return;
                        const host = document.createElement('div');
                        host.id = 'flowpilot-recorder-overlay';
                        host.style.cssText = 'position:fixed;bottom:18px;right:18px;z-index:2147483647;font-family:system-ui,-apple-system,sans-serif;';
                        const btn = document.createElement('button');
                        btn.textContent = '⏹ FlowPilot: Save & Stop';
                        btn.style.cssText = 'background:#0f172a;color:#f8fafc;border:2px solid #38bdf8;border-radius:9999px;padding:10px 18px;font-size:13px;font-weight:600;cursor:pointer;box-shadow:0 8px 24px rgba(0,0,0,0.35);transition:all 0.15s ease;';
                        btn.onmouseenter = () => { btn.style.background = '#0284c7'; };
                        btn.onmouseleave = () => { btn.style.background = '#0f172a'; };
                        btn.onclick = () => {
                            btn.textContent = 'Saving session...';
                            btn.disabled = true;
                            if (window.flowpilotStopRecording) {
                                window.flowpilotStopRecording();
                            }
                        };
                        host.appendChild(btn);
                        (document.body || document.documentElement).appendChild(host);
                    };
                    if (document.readyState === 'loading') {
                        document.addEventListener('DOMContentLoaded', injectBar);
                    } else {
                        injectBar();
                    }
                })();
            """)

            page = await context.new_page()

            # Pre-load existing session if present
            if session_manager.session_exists(session_name):
                await session_manager.load_session(context, page=page, session_name=session_name)

            target_url = (payload.url or "").strip() or "https://www.google.com"
            await page.goto(target_url, wait_until="load", timeout=settings.BROWSER_TIMEOUT_MS)
            initial_parsed = urlparse(page.url)
            initial_cookies = await context.cookies()
            last_cookie_snapshot = {(c.get("name"), c.get("domain"), c.get("value")) for c in initial_cookies}
            last_url = page.url
            last_saved_url = last_url

            logger.info(f"Headed browser launched for '{session_name}' at {last_url}")

            # Wait for user to close page, click Stop, or timeout — snapshotting on changes
            start_time = asyncio.get_event_loop().time()
            max_wait = min(payload.timeout_seconds, 300)

            while asyncio.get_event_loop().time() - start_time < max_wait:
                if stop_event.is_set() or page.is_closed():
                    break

                current_url = page.url
                current_cookies = await context.cookies()
                current_snapshot = {(c.get("name"), c.get("domain"), c.get("value")) for c in current_cookies}

                # Auto-detect login: URL path changed away from initial page OR new cookies appeared
                current_parsed = urlparse(current_url)
                left_initial_page = (
                    current_parsed.netloc != initial_parsed.netloc
                    or current_parsed.path != initial_parsed.path
                )
                cookies_changed = current_snapshot != last_cookie_snapshot
                url_changed_since_save = current_url != last_saved_url

                if not login_detected and (left_initial_page or len(current_cookies) > len(initial_cookies)):
                    login_detected = True
                    logger.info(f"Auto-detected login transition for '{session_name}' -> {current_url}")

                if cookies_changed or url_changed_since_save:
                    last_url = current_url
                    last_saved_url = current_url
                    last_cookie_snapshot = current_snapshot
                    await session_manager.save_session(context, page, session_name, current_url=last_url)

                await asyncio.sleep(1.0)

            # Final save before closing
            if not page.is_closed():
                last_url = page.url
                await session_manager.save_session(context, page, session_name, current_url=last_url)
                await browser.close()
            else:
                # Page was closed by user; still flush context cookies if browser is alive
                try:
                    await session_manager.save_session(context, None, session_name, current_url=last_url)
                except Exception:
                    pass
                logger.info(f"Page closed by user; saved latest session state (last_url={last_url}).")

        saved = session_manager.get_session(session_name)
        cookies_count = len(saved.get("cookies", [])) if saved else 0
        captured_url = (saved.get("last_url") if saved else None) or last_url

        return {
            "success": True,
            "session_name": session_name,
            "cookies_saved": cookies_count,
            "captured_url": captured_url,
            "login_detected": login_detected,
            "message": f"Captured {cookies_count} cookie(s) for '{session_name}' at {captured_url}.",
        }
    except Exception as e:
        logger.error(f"Headed session recording error: {e}")
        raise HTTPException(status_code=500, detail=f"Recording failed: {str(e)}")
    finally:
        _active_recordings.pop(session_name, None)
