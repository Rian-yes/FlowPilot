import asyncio
import json
import logging
from pathlib import Path
from typing import Any, Dict, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.crawler.page_scraper import PageScraper
from app.forms.autofiller import FormAutofiller
from app.forms.inspector import FormInspector
from app.forms.matcher import FormMatcher
from app.forms.schemas import (
    FormAutofillRequest,
    FormAutofillResult,
    FormInspectionResult,
    InteractiveSessionRequest,
    InteractiveSessionResponse,
)
from pydantic import BaseModel
from app.state.database import get_db
from app.state.models import LearnedFieldMapping, UserProfile

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/forms", tags=["Forms"])

class InspectRequest(BaseModel):
    url: Optional[str] = None
    html: Optional[str] = None
    profile_id: Optional[int] = None

@router.post("/inspect", response_model=FormInspectionResult)
async def inspect_page_forms(payload: InspectRequest, db: AsyncSession = Depends(get_db)):
    """Extracts all forms, interactive fields, and matches them against persona data."""
    if not payload.url and not payload.html:
        raise HTTPException(status_code=400, detail="Either 'url' or 'html' must be provided.")

    html_content = payload.html
    target_url = payload.url or "http://localhost"

    if not html_content and payload.url:
        try:
            scraper = PageScraper()
            scraped = await scraper.scrape(payload.url)
            html_content = scraped.raw_html
        except Exception as e:
            logger.error(f"Failed to fetch {payload.url} for form inspection: {e}")
            raise HTTPException(status_code=502, detail=f"Failed to fetch webpage: {str(e)}")

    inspection = FormInspector.inspect_html(html_content, base_url=target_url)

    # Resolve profile data for matching preview
    profile_data: Dict[str, Any] = {}
    if payload.profile_id:
        prof = await db.get(UserProfile, payload.profile_id)
        if prof:
            profile_data = prof.data
    else:
        # Check for default profile, falling back to any existing profile
        stmt = select(UserProfile).where(UserProfile.is_default == True).limit(1)
        prof = (await db.execute(stmt)).scalars().first()
        if not prof:
            prof = (await db.execute(select(UserProfile).limit(1))).scalars().first()
        if prof:
            profile_data = prof.data

    if profile_data:
        all_fields = []
        for form in inspection.forms:
            all_fields.extend(form.fields)
        all_fields.extend(inspection.standalone_fields)
        inspection.matches = FormMatcher.match_fields(all_fields, profile_data)

    return inspection

@router.post("/autofill", response_model=FormAutofillResult)
async def autofill_form(payload: FormAutofillRequest, db: AsyncSession = Depends(get_db)):
    """Runs automated form inspection and population using headless browser."""
    profile_data: Dict[str, Any] = {}

    if payload.custom_profile:
        profile_data = payload.custom_profile
    elif payload.profile_id:
        prof = await db.get(UserProfile, payload.profile_id)
        if not prof:
            raise HTTPException(status_code=404, detail="Specified profile_id not found.")
        profile_data = prof.data
    else:
        # Fetch default profile
        stmt = select(UserProfile).where(UserProfile.is_default == True).limit(1)
        prof = (await db.execute(stmt)).scalars().first()
        if prof:
            profile_data = prof.data
        else:
            # Fallback to any profile
            any_prof = (await db.execute(select(UserProfile).limit(1))).scalar_one_or_none()
            if any_prof:
                profile_data = any_prof.data

    if not profile_data:
        raise HTTPException(
            status_code=400,
            detail="No profile data available. Please provide custom_profile or configure a default profile."
        )

    autofiller = FormAutofiller()
    result = await autofiller.execute(payload, profile_data)
    return result

async def _run_headed_assistant(target_url: str, initial_profile: Dict[str, Any]):
    from playwright.async_api import async_playwright
    p = await async_playwright().start()
    launch_kwargs = {
        "headless": False,
        "args": ["--start-maximized", "--disable-blink-features=AutomationControlled"]
    }
    if settings.BROWSER_CHANNEL:
        launch_kwargs["channel"] = settings.BROWSER_CHANNEL
    try:
        browser = await p.chromium.launch(**launch_kwargs)
    except Exception as e:
        logger.warning(f"Failed to launch Chrome channel ({e}), falling back to default Chromium.")
        launch_kwargs.pop("channel", None)
        browser = await p.chromium.launch(**launch_kwargs)

    context = await browser.new_context(no_viewport=True)
    page = await context.new_page()

    script_path = Path(__file__).resolve().parents[4] / "frontend" / "static" / "flowpilot-fill.js"
    script_content = ""
    if script_path.exists():
        script_content = script_path.read_text(encoding="utf-8")

    init_js = f"""
    window.__FLOWPILOT_INITIAL_PROFILE__ = {json.dumps(initial_profile)};
    {script_content}
    """

    try:
        await page.add_init_script(init_js)
        await page.goto(target_url, wait_until="domcontentloaded", timeout=45000)
    except Exception as e:
        logger.warning(f"Interactive browser page navigation notice: {e}")

    try:
        await page.evaluate(f"""
        if (!window.__FLOWPILOT_WIDGET_LOADED__) {{
            {init_js}
        }}
        """)
    except Exception:
        pass

    try:
        await page.wait_for_timeout(900000) # Keep browser alive up to 15 min or until closed
    except Exception:
        pass
    finally:
        try:
            await browser.close()
            await p.stop()
        except Exception:
            pass

@router.post("/interactive-session", response_model=InteractiveSessionResponse)
async def launch_interactive_session(payload: InteractiveSessionRequest, db: AsyncSession = Depends(get_db)):
    """Launches headed Chrome with FlowPilot Smart Fill floating widget pre-injected into the target page."""
    profile_data: Dict[str, Any] = {}
    profile_name = "Custom Persona"

    if payload.custom_profile:
        profile_data = payload.custom_profile
        profile_name = "Custom Provided Profile"
    elif payload.profile_id:
        prof = await db.get(UserProfile, payload.profile_id)
        if prof:
            profile_data = prof.data
            profile_name = prof.name
    else:
        stmt = select(UserProfile).where(UserProfile.is_default == True).limit(1)
        prof = (await db.execute(stmt)).scalars().first()
        if prof:
            profile_data = prof.data
            profile_name = prof.name
        else:
            any_prof = (await db.execute(select(UserProfile).limit(1))).scalar_one_or_none()
            if any_prof:
                profile_data = any_prof.data
                profile_name = any_prof.name

    if not profile_data:
        raise HTTPException(
            status_code=400,
            detail="No profile data available. Please provide custom_profile or configure a default profile."
        )

    initial_profile_dict = {
        "id": payload.profile_id or 1,
        "name": profile_name,
        "data": profile_data,
    }

    # Launch headed Chrome non-blocking background task
    asyncio.create_task(_run_headed_assistant(payload.url, initial_profile_dict))

    return InteractiveSessionResponse(
        status="launched",
        url=payload.url,
        profile_name=profile_name,
        message=f"Headed Chrome assistant launched for '{payload.url}' with persona '{profile_name}'. Look at the opened browser window and click the floating ⚡ FlowPilot icon!"
    )

class LearnedMappingCreate(BaseModel):
    domain: str
    selector: str
    profile_key: str
    field_label: Optional[str] = None

@router.get("/mappings")
async def list_learned_mappings(domain: Optional[str] = None, db: AsyncSession = Depends(get_db)):
    """Lists user-taught field mappings, optionally filtered by domain."""
    stmt = select(LearnedFieldMapping)
    if domain:
        stmt = stmt.where(LearnedFieldMapping.domain == domain.lower().strip())
    rows = (await db.execute(stmt)).scalars().all()
    return [
        {
            "id": r.id,
            "domain": r.domain,
            "selector": r.selector,
            "profile_key": r.profile_key,
            "field_label": r.field_label,
        }
        for r in rows
    ]

@router.post("/mappings", status_code=201)
async def save_learned_mapping(payload: LearnedMappingCreate, db: AsyncSession = Depends(get_db)):
    """Upserts a learned (domain, selector) -> profile_key mapping."""
    dom = payload.domain.lower().strip()
    sel = payload.selector.strip()
    if not dom or not sel or not payload.profile_key.strip():
        raise HTTPException(status_code=400, detail="domain, selector, and profile_key are required.")

    stmt = select(LearnedFieldMapping).where(
        LearnedFieldMapping.domain == dom,
        LearnedFieldMapping.selector == sel,
    )
    existing = (await db.execute(stmt)).scalar_one_or_none()
    if existing:
        existing.profile_key = payload.profile_key.strip()
        existing.field_label = payload.field_label
        await db.commit()
        await db.refresh(existing)
        return {"id": existing.id, "domain": existing.domain, "selector": existing.selector, "profile_key": existing.profile_key}

    mapping = LearnedFieldMapping(
        domain=dom,
        selector=sel,
        profile_key=payload.profile_key.strip(),
        field_label=payload.field_label,
    )
    db.add(mapping)
    await db.commit()
    await db.refresh(mapping)
    return {"id": mapping.id, "domain": mapping.domain, "selector": mapping.selector, "profile_key": mapping.profile_key}

@router.delete("/mappings/{mapping_id}")
async def delete_learned_mapping(mapping_id: int, db: AsyncSession = Depends(get_db)):
    """Deletes a learned field mapping by ID."""
    row = await db.get(LearnedFieldMapping, mapping_id)
    if not row:
        raise HTTPException(status_code=404, detail="Mapping not found.")
    await db.delete(row)
    await db.commit()
    return {"success": True}
