import asyncio
import logging
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select, desc
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.crawler.session_manager import SessionManager
from app.state.database import get_db
from app.state.models import Target, Snapshot, DiffEvent
from app.core.scheduler import target_scheduler

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/targets", tags=["targets"])

class TargetCreate(BaseModel):
    name: str = Field(..., description="Descriptive name of the monitoring target")
    url: str = Field(..., description="Target webpage URL to monitor")
    interval_minutes: int = Field(30, description="Polling frequency in minutes")
    session_name: Optional[str] = Field(None, description="Optional saved authentication session name")
    extraction_schema: Optional[Dict[str, Any]] = Field(default_factory=dict, description="Custom field extraction rules")

class TargetUpdate(BaseModel):
    name: Optional[str] = None
    url: Optional[str] = None
    is_active: Optional[bool] = None
    interval_minutes: Optional[int] = None
    session_name: Optional[str] = None
    extraction_schema: Optional[Dict[str, Any]] = None

class PickElementRequest(BaseModel):
    url: Optional[str] = None
    session_name: Optional[str] = None
    timeout_seconds: int = 120

@router.get("/")
async def list_targets(db: AsyncSession = Depends(get_db)):
    """Lists all registered monitoring targets along with their latest snapshot status."""
    stmt = select(Target).order_by(desc(Target.created_at))
    targets = (await db.execute(stmt)).scalars().all()

    result = []
    for t in targets:
        # Fetch latest snapshot
        snap_stmt = select(Snapshot).where(Snapshot.target_id == t.id).order_by(desc(Snapshot.created_at)).limit(1)
        latest_snap = (await db.execute(snap_stmt)).scalar_one_or_none()

        result.append({
            "id": t.id,
            "name": t.name,
            "url": t.url,
            "interval_minutes": t.interval_minutes,
            "is_active": t.is_active,
            "session_name": t.session_name,
            "extraction_schema": t.extraction_schema or {},
            "created_at": t.created_at,
            "last_checked": latest_snap.created_at if latest_snap else None,
            "last_data": latest_snap.extracted_data if latest_snap else None,
        })
    return result

@router.post("/", status_code=201)
async def create_target(payload: TargetCreate, db: AsyncSession = Depends(get_db)):
    """Registers a new web monitoring target and adds it to the background scheduler."""
    target = Target(
        name=payload.name,
        url=payload.url,
        interval_minutes=max(1, payload.interval_minutes),
        session_name=payload.session_name,
        extraction_schema=payload.extraction_schema or {},
        is_active=True,
    )
    db.add(target)
    await db.commit()
    await db.refresh(target)

    # Schedule background job
    target_scheduler.schedule_target(target)

    return {"message": "Target registered and scheduled successfully.", "target_id": target.id}

@router.patch("/{target_id}")
async def update_target(target_id: int, payload: TargetUpdate, db: AsyncSession = Depends(get_db)):
    """Updates an existing monitoring target's configuration and reschedules it."""
    stmt = select(Target).where(Target.id == target_id)
    target = (await db.execute(stmt)).scalar_one_or_none()
    if not target:
        raise HTTPException(status_code=404, detail="Target not found.")

    if payload.name is not None:
        target.name = payload.name
    if payload.url is not None:
        target.url = payload.url
    if payload.is_active is not None:
        target.is_active = payload.is_active
    if payload.interval_minutes is not None:
        target.interval_minutes = max(1, payload.interval_minutes)
    if payload.session_name is not None:
        target.session_name = payload.session_name or None
    if payload.extraction_schema is not None:
        target.extraction_schema = payload.extraction_schema

    await db.commit()
    await db.refresh(target)

    if target.is_active:
        target_scheduler.schedule_target(target)
    else:
        target_scheduler.remove_target_job(target.id)

    return {"success": True, "message": f"Target '{target.name}' updated.", "target_id": target.id}

@router.post("/pick-element")
async def pick_element_in_browser(payload: PickElementRequest):
    """Launches a headed browser with an inspect-element-style highlighter so the user can
    click any element (e.g. notification badge, price, job count) to capture its CSS selector & URL."""
    from playwright.async_api import async_playwright

    target_url = (payload.url or "").strip() or "https://www.google.com"
    session_manager = SessionManager()

    launch_kwargs: Dict[str, Any] = {
        "headless": False,
        "args": ["--start-maximized"],
    }
    if settings.BROWSER_CHANNEL:
        launch_kwargs["channel"] = settings.BROWSER_CHANNEL

    picked_data: Dict[str, Any] = {}
    picked_event = asyncio.Event()

    def on_pick(source, data):
        if isinstance(data, dict):
            picked_data.update(data)
        picked_event.set()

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

            await context.expose_binding("flowpilotPickElement", on_pick)
            await context.add_init_script("""
                (() => {
                    const initPicker = () => {
                        if (document.getElementById('flowpilot-picker-banner')) return;

                        // Modes: 'browse' | 'target' | 'ignore' | 'preclick'
                        let mode = 'browse';
                        let targetSelector = '';
                        let targetText = '';
                        let targetDigits = '';
                        const ignoreSelectors = [];
                        let preClickSelector = '';
                        const markedNodes = [];

                        const banner = document.createElement('div');
                        banner.id = 'flowpilot-picker-banner';
                        banner.style.cssText = 'position:fixed;top:12px;left:50%;transform:translateX(-50%);z-index:2147483647;background:#0f172a;color:#f8fafc;border:2px solid #38bdf8;border-radius:9999px;padding:6px 12px;font:600 12px/1.3 system-ui,sans-serif;box-shadow:0 10px 28px rgba(0,0,0,0.45);display:flex;align-items:center;gap:6px;flex-wrap:nowrap;white-space:nowrap;';

                        const mkBtn = (label, bg) => {
                            const b = document.createElement('button');
                            b.textContent = label;
                            b.type = 'button';
                            b.style.cssText = `background:${bg};color:#fff;border:1px solid rgba(255,255,255,0.18);border-radius:9999px;padding:5px 11px;font:600 12px system-ui,sans-serif;cursor:pointer;transition:opacity .12s;`;
                            return b;
                        };

                        const btnBrowse = mkBtn('🌐 Browse', '#334155');
                        const btnTarget = mkBtn('🎯 Target', '#1e293b');
                        const btnIgnore = mkBtn('🚫 Ignore', '#1e293b');
                        const btnPre = mkBtn('👆 Pre-Click', '#1e293b');
                        const btnClear = mkBtn('↺ Clear', '#1e293b');
                        const btnDone = mkBtn('✅ Done', '#16a34a');

                        const info = document.createElement('span');
                        info.style.cssText = 'color:#94a3b8;font-weight:500;margin:0 4px;';
                        info.textContent = 'Navigate, then pick:';

                        banner.append(btnBrowse, btnTarget, btnIgnore, btnPre, info, btnClear, btnDone);
                        (document.body || document.documentElement).appendChild(banner);

                        const box = document.createElement('div');
                        box.id = 'flowpilot-picker-box';
                        box.style.cssText = 'position:fixed;z-index:2147483646;pointer-events:none;border:2px solid #22c55e;background:rgba(34,197,94,0.16);border-radius:4px;display:none;transition:all 0.05s ease;';
                        (document.body || document.documentElement).appendChild(box);

                        const syncUI = () => {
                            btnBrowse.style.background = mode === 'browse' ? '#0284c7' : '#1e293b';
                            btnTarget.style.background = mode === 'target' ? '#16a34a' : '#1e293b';
                            btnIgnore.style.background = mode === 'ignore' ? '#dc2626' : '#1e293b';
                            btnPre.style.background = mode === 'preclick' ? '#d97706' : '#1e293b';

                            if (mode === 'browse') box.style.display = 'none';
                            if (mode === 'target') {
                                box.style.borderColor = '#22c55e';
                                box.style.background = 'rgba(34,197,94,0.16)';
                            } else if (mode === 'ignore') {
                                box.style.borderColor = '#ef4444';
                                box.style.background = 'rgba(239,68,68,0.16)';
                            } else if (mode === 'preclick') {
                                box.style.borderColor = '#f59e0b';
                                box.style.background = 'rgba(245,158,11,0.18)';
                            }

                            const parts = [];
                            if (targetSelector) parts.push('Target✓');
                            if (ignoreSelectors.length) parts.push(`Ignore(${ignoreSelectors.length})`);
                            if (preClickSelector) parts.push('Pre-Click✓');
                            info.textContent = parts.length ? parts.join(' · ') : 'Browse or pick mode';
                        };

                        const setMode = (next) => { mode = (mode === next && next !== 'browse') ? 'browse' : next; syncUI(); };

                        btnBrowse.addEventListener('click', (e) => { e.preventDefault(); e.stopPropagation(); setMode('browse'); }, true);
                        btnTarget.addEventListener('click', (e) => { e.preventDefault(); e.stopPropagation(); setMode('target'); }, true);
                        btnIgnore.addEventListener('click', (e) => { e.preventDefault(); e.stopPropagation(); setMode('ignore'); }, true);
                        btnPre.addEventListener('click', (e) => { e.preventDefault(); e.stopPropagation(); setMode('preclick'); }, true);

                        btnClear.addEventListener('click', (e) => {
                            e.preventDefault();
                            e.stopPropagation();
                            targetSelector = '';
                            targetText = '';
                            targetDigits = '';
                            ignoreSelectors.length = 0;
                            preClickSelector = '';
                            while (markedNodes.length) {
                                const m = markedNodes.pop();
                                m.el.style.outline = m.prevOutline;
                            }
                            syncUI();
                        }, true);

                        btnDone.addEventListener('click', (e) => {
                            e.preventDefault();
                            e.stopPropagation();
                            if (window.flowpilotPickElement) {
                                window.flowpilotPickElement({
                                    selector: targetSelector,
                                    subtractive_selectors: ignoreSelectors,
                                    pre_click_selector: preClickSelector,
                                    text: targetText,
                                    digits: targetDigits,
                                    url: window.location.href
                                });
                            }
                        }, true);

                        const getSelector = (el, preferClassOnly = false) => {
                            if (!el || el.nodeType !== 1) return '';
                            if (el.id) return '#' + CSS.escape(el.id);
                            if (preferClassOnly && el.classList && el.classList.length > 0) {
                                const cls = Array.from(el.classList).filter(c => !c.startsWith('css-')).slice(0, 2);
                                if (cls.length) return el.tagName.toLowerCase() + cls.map(c => '.' + CSS.escape(c)).join('');
                            }
                            const parts = [];
                            let cur = el;
                            while (cur && cur.nodeType === 1 && cur.tagName.toLowerCase() !== 'html') {
                                let part = cur.tagName.toLowerCase();
                                if (cur.classList && cur.classList.length > 0) {
                                    const cls = Array.from(cur.classList).slice(0, 2).map(c => '.' + CSS.escape(c)).join('');
                                    part += cls;
                                }
                                const parent = cur.parentElement;
                                if (parent) {
                                    const siblings = Array.from(parent.children).filter(c => c.tagName === cur.tagName);
                                    if (siblings.length > 1) {
                                        part += `:nth-of-type(${siblings.indexOf(cur) + 1})`;
                                    }
                                }
                                parts.unshift(part);
                                if (cur.id) { parts[0] = '#' + CSS.escape(cur.id); break; }
                                cur = parent;
                                if (parts.length >= 4) break;
                            }
                            return parts.join(' > ') || el.tagName.toLowerCase();
                        };

                        document.addEventListener('mousemove', (e) => {
                            if (mode === 'browse') return;
                            const el = document.elementFromPoint(e.clientX, e.clientY);
                            if (!el || banner.contains(el) || el.id === 'flowpilot-picker-box') return;
                            const r = el.getBoundingClientRect();
                            box.style.display = 'block';
                            box.style.left = r.left + 'px';
                            box.style.top = r.top + 'px';
                            box.style.width = r.width + 'px';
                            box.style.height = r.height + 'px';
                        }, true);

                        document.addEventListener('click', (e) => {
                            if (mode === 'browse') return;
                            const el = document.elementFromPoint(e.clientX, e.clientY);
                            if (!el || banner.contains(el) || el.id === 'flowpilot-picker-box') return;

                            if (mode === 'preclick') {
                                // Record pre-click selector AND allow the real click to open popups/tabs!
                                preClickSelector = getSelector(el);
                                markedNodes.push({ el, prevOutline: el.style.outline });
                                el.style.outline = '2px dashed #f59e0b';
                                mode = 'browse';
                                syncUI();
                                return;
                            }

                            e.preventDefault();
                            e.stopPropagation();

                            if (mode === 'target') {
                                targetSelector = getSelector(el);
                                targetText = (el.innerText || el.textContent || '').trim().slice(0, 200);
                                const digitsMatch = targetText.match(/[-+]?\\d[\\d,.]*/);
                                targetDigits = digitsMatch ? digitsMatch[0] : '';
                                markedNodes.push({ el, prevOutline: el.style.outline });
                                el.style.outline = '2px solid #22c55e';
                                syncUI();
                            } else if (mode === 'ignore') {
                                const igSel = getSelector(el, true);
                                if (igSel && !ignoreSelectors.includes(igSel)) {
                                    ignoreSelectors.push(igSel);
                                    try {
                                        document.querySelectorAll(igSel).forEach(node => {
                                            markedNodes.push({ el: node, prevOutline: node.style.outline });
                                            node.style.outline = '2px solid #ef4444';
                                        });
                                    } catch (_) {
                                        markedNodes.push({ el, prevOutline: el.style.outline });
                                        el.style.outline = '2px solid #ef4444';
                                    }
                                }
                                syncUI();
                            }
                        }, true);

                        syncUI();
                    };
                    if (document.readyState === 'loading') {
                        document.addEventListener('DOMContentLoaded', initPicker);
                    } else {
                        initPicker();
                    }
                })();
            """)

            page = await context.new_page()
            if payload.session_name and session_manager.session_exists(payload.session_name):
                await session_manager.load_session(context, page=page, session_name=payload.session_name)

            await page.goto(target_url, wait_until="load", timeout=settings.BROWSER_TIMEOUT_MS)

            start_time = asyncio.get_event_loop().time()
            max_wait = min(payload.timeout_seconds, 300)
            while asyncio.get_event_loop().time() - start_time < max_wait:
                if picked_event.is_set() or page.is_closed():
                    break
                await asyncio.sleep(0.3)

            await browser.close()

        if not picked_data:
            return {"success": False, "message": "No element was selected before closing."}

        return {
            "success": True,
            "selector": picked_data.get("selector", ""),
            "subtractive_selectors": picked_data.get("subtractive_selectors", []),
            "pre_click_selector": picked_data.get("pre_click_selector", ""),
            "text": picked_data.get("text", ""),
            "digits": picked_data.get("digits", ""),
            "url": picked_data.get("url", target_url),
        }
    except Exception as e:
        logger.error(f"Element picker error: {e}")
        raise HTTPException(status_code=500, detail=f"Element picker failed: {str(e)}")

@router.get("/{target_id}")
async def get_target_details(target_id: int, db: AsyncSession = Depends(get_db)):
    """Retrieves target details, snapshots, and verified diff history."""
    stmt = select(Target).where(Target.id == target_id)
    target = (await db.execute(stmt)).scalar_one_or_none()
    if not target:
        raise HTTPException(status_code=404, detail="Target not found.")

    # Fetch snapshots
    snap_stmt = select(Snapshot).where(Snapshot.target_id == target_id).order_by(desc(Snapshot.created_at)).limit(10)
    snapshots = (await db.execute(snap_stmt)).scalars().all()

    # Fetch diff events
    diff_stmt = select(DiffEvent).where(DiffEvent.target_id == target_id).order_by(desc(DiffEvent.created_at)).limit(10)
    diffs = (await db.execute(diff_stmt)).scalars().all()

    return {
        "target": {
            "id": target.id,
            "name": target.name,
            "url": target.url,
            "interval_minutes": target.interval_minutes,
            "is_active": target.is_active,
            "created_at": target.created_at,
        },
        "snapshots": [{"id": s.id, "created_at": s.created_at, "data": s.extracted_data} for s in snapshots],
        "diff_events": [{"id": d.id, "created_at": d.created_at, "changes": d.changes} for d in diffs],
    }

@router.post("/{target_id}/run")
async def run_target_check(target_id: int):
    """Manually triggers an immediate crawl and diff check for the target."""
    result = await target_scheduler.check_target_by_id(target_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Target not found or is currently inactive.")
    return result

@router.delete("/{target_id}")
async def delete_target(target_id: int, db: AsyncSession = Depends(get_db)):
    """Deletes a target and cancels its periodic scheduler job."""
    stmt = select(Target).where(Target.id == target_id)
    target = (await db.execute(stmt)).scalar_one_or_none()
    if not target:
        raise HTTPException(status_code=404, detail="Target not found.")

    target_scheduler.remove_target_job(target_id)
    await db.delete(target)
    await db.commit()
    return {"message": f"Target '{target.name}' deleted successfully."}
