import asyncio
import hashlib
import json
import logging
from typing import Any, Dict, List, Optional
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger
from sqlalchemy import select, desc

from app.config import settings
from app.state.database import AsyncSessionLocal
from app.state.models import Target, Snapshot, DiffEvent
from app.state.diff_engine import DiffEngine
from app.crawler.headless_runner import HeadlessRunner
from app.crawler.page_scraper import PageScraper
from app.extractor.traditional_extractor import TraditionalExtractor, ExtractionSchema
from app.extractor.watch_pipeline import WatchPipeline
from app.notifications.dispatcher import dispatcher

logger = logging.getLogger(__name__)

class TargetScheduler:
    """Orchestrates periodic background scraping, diff analysis, and notification alerts."""

    def __init__(self):
        self.scheduler = AsyncIOScheduler()
        self.page_scraper = PageScraper()
        self.traditional_extractor = TraditionalExtractor()

    def start(self) -> None:
        """Starts the background scheduler loop."""
        if not self.scheduler.running:
            self.scheduler.start()
            logger.info("FlowPilot Background Target Scheduler started.")

    def shutdown(self) -> None:
        """Stops the scheduler loop."""
        if self.scheduler.running:
            self.scheduler.shutdown()
            logger.info("FlowPilot Background Target Scheduler shut down.")

    async def init_active_targets(self) -> None:
        """Loads all active targets from the database and schedules them."""
        self.start()
        async with AsyncSessionLocal() as session:
            stmt = select(Target).where(Target.is_active == True)
            targets = (await session.execute(stmt)).scalars().all()
            for target in targets:
                self.schedule_target(target)
            logger.info(f"Initialized {len(targets)} active monitoring target(s).")

    def schedule_target(self, target: Target) -> None:
        """Adds or updates a periodic checking job for a target."""
        job_id = f"target_{target.id}"
        interval = max(1, target.interval_minutes)

        self.scheduler.add_job(
            self.check_target_by_id,
            trigger=IntervalTrigger(minutes=interval),
            id=job_id,
            args=[target.id],
            replace_existing=True,
        )
        logger.info(f"Scheduled target '{target.name}' (ID {target.id}) every {interval} minute(s).")

    def remove_target_job(self, target_id: int) -> None:
        """Removes the job from the scheduler if it exists."""
        job_id = f"target_{target_id}"
        if self.scheduler.get_job(job_id):
            self.scheduler.remove_job(job_id)
            logger.info(f"Removed scheduler job for target ID {target_id}")

    async def check_target_by_id(self, target_id: int) -> Optional[Dict[str, Any]]:
        """Wrapper to fetch target and perform check."""
        async with AsyncSessionLocal() as session:
            stmt = select(Target).where(Target.id == target_id)
            target = (await session.execute(stmt)).scalar_one_or_none()
            if not target or not target.is_active:
                return None

            return await self.execute_target_check(session, target)

    async def execute_target_check(self, session, target: Target) -> Dict[str, Any]:
        """Scrapes target URL, extracts state, diffs against last snapshot, and alerts on changes."""
        logger.info(f"Running automated check for target: '{target.name}' ({target.url})")

        schema = target.extraction_schema if isinstance(target.extraction_schema, dict) else {}
        track_mode = schema.get("mode")
        selector = schema.get("selector")
        subtractive_selectors = schema.get("subtractive_selectors") or []
        include_filters = schema.get("include_filters") or []
        conditions = schema.get("conditions") or {}
        browser_steps: List[Dict[str, Any]] = list(schema.get("browser_steps") or [])
        if schema.get("pre_click_selector") and not browser_steps:
            browser_steps = [{"action": "click", "selector": schema["pre_click_selector"]}]

        # 1. Scrape content (with optional pre-check browser steps)
        scrape_res = await self.page_scraper.scrape(
            url=target.url,
            mode="auto",
            take_screenshot=False,
            session_name=target.session_name,
            browser_steps=browser_steps or None,
        )

        if not scrape_res.success:
            logger.error(f"Failed to scrape target '{target.name}': {scrape_res.error}")
            return {"success": False, "error": scrape_res.error}

        # 2. Extract structured state data
        extracted_data: Dict[str, Any] = {}
        if track_mode in ("number", "text") or selector or subtractive_selectors or include_filters:
            extracted_data = WatchPipeline.extract_content(
                raw_html=getattr(scrape_res, "raw_html", "") or "",
                mode=track_mode if track_mode in ("number", "text") else "text",
                selector=selector,
                subtractive_selectors=subtractive_selectors,
                include_filters=include_filters,
            )
        elif "fields" in schema:
            try:
                schema_model = ExtractionSchema(**target.extraction_schema)
                extracted_data = self.traditional_extractor.extract(scrape_res.markdown, schema_model, url=target.url)
            except Exception as e:
                logger.warning(f"Failed running schema extraction on target {target.name}: {e}")
                extracted_data = {
                    "title": scrape_res.metadata.title,
                    "headings_count": len(scrape_res.headings),
                    "links_count": len(scrape_res.links),
                    "content_hash": scrape_res.content_hash,
                }
        else:
            # Default state tracking: metadata & key page attributes
            extracted_data = {
                "title": scrape_res.metadata.title,
                "description": scrape_res.metadata.description,
                "headings_count": len(scrape_res.headings),
                "links_count": len(scrape_res.links),
                "content_hash": scrape_res.content_hash,
            }

        content_hash = DiffEngine.compute_hash(extracted_data)

        # 3. Retrieve latest snapshot
        latest_stmt = (
            select(Snapshot)
            .where(Snapshot.target_id == target.id)
            .order_by(desc(Snapshot.created_at))
            .limit(1)
        )
        last_snapshot = (await session.execute(latest_stmt)).scalar_one_or_none()

        changes = {}
        added_lines: List[str] = []
        if last_snapshot:
            # Check diff against previous snapshot
            changes = DiffEngine.detect_changes(
                old_data=last_snapshot.extracted_data,
                new_data=extracted_data,
                ignored_fields=["content_hash"]
            )
            # difflib line-level diff for text mode when diff_mode == "added" (default)
            diff_mode = schema.get("diff_mode", "added")
            if (
                (track_mode or extracted_data.get("mode")) == "text"
                and "text" in changes
                and isinstance(changes["text"], dict)
            ):
                added_lines, removed_lines = WatchPipeline.compute_line_diff(
                    str(changes["text"].get("old") or ""),
                    str(changes["text"].get("new") or ""),
                )
                if diff_mode == "added":
                    if added_lines:
                        changes["text"] = {
                            "old": f"({len(removed_lines)} changed/removed)" if removed_lines else "(previous state)",
                            "new": "\n".join(added_lines),
                        }
                    elif removed_lines:
                        changes["text"] = {
                            "old": "\n".join(removed_lines),
                            "new": "(removed)",
                        }

        # 4. Save new Snapshot if changes detected or first run
        condition_passed = True
        condition_reason = ""
        if not last_snapshot or len(changes) > 0 or last_snapshot.content_hash != content_hash:
            new_snapshot = Snapshot(
                target_id=target.id,
                content_hash=content_hash,
                extracted_data=extracted_data,
            )
            session.add(new_snapshot)
            await session.commit()
            await session.refresh(new_snapshot)

            # 5. Evaluate trigger conditions before recording DiffEvent & notifying
            if last_snapshot and len(changes) > 0:
                condition_passed, condition_reason = WatchPipeline.evaluate_conditions(
                    conditions=conditions,
                    mode=track_mode or extracted_data.get("mode") or "text",
                    old_data=last_snapshot.extracted_data,
                    new_data=extracted_data,
                    added_lines=added_lines,
                )
                if condition_passed:
                    diff_event = DiffEvent(
                        target_id=target.id,
                        previous_snapshot_id=last_snapshot.id,
                        current_snapshot_id=new_snapshot.id,
                        changes=changes,
                    )
                    session.add(diff_event)
                    await session.commit()

                    logger.info(f"Verified state change for '{target.name}'! Changes: {changes}")
                    await dispatcher.dispatch_state_change(
                        target_name=target.name,
                        target_url=target.url,
                        changes=changes,
                    )
                else:
                    logger.info(f"Change suppressed for '{target.name}' by condition: {condition_reason}")

        return {
            "success": True,
            "target_id": target.id,
            "target_name": target.name,
            "changes_detected": len(changes) > 0 and condition_passed,
            "condition_passed": condition_passed,
            "condition_reason": condition_reason,
            "changes": changes,
            "extracted_data": extracted_data,
        }

target_scheduler = TargetScheduler()
