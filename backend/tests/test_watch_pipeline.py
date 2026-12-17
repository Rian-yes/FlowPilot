from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
import pytest

from app.extractor.watch_pipeline import WatchPipeline
from app.core.scheduler import TargetScheduler
from app.state.models import Target, Snapshot, DiffEvent


SAMPLE_HTML_V1 = """
<html><body>
  <div id="notifications-root">
    <div class="header"><button>+ Add Random Notification</button><button>Clear</button></div>
    <div id="notifications-feed">
      <div class="notif-row"><div class="notif-text">Schedule for the Event - JTP - Campus Drive has been created.</div><div class="notif-time">02:52 PM</div></div>
      <div class="notif-row"><div class="notif-text">New Opportunity - Fabit Robotics - Internship.</div><div class="notif-time">Yesterday</div></div>
    </div>
  </div>
</body></html>
"""

SAMPLE_HTML_V2 = """
<html><body>
  <div id="notifications-root">
    <div class="header"><button>+ Add Random Notification</button><button>Clear</button></div>
    <div id="notifications-feed">
      <div class="notif-row"><div class="notif-text">New Opportunity - Quantum Robotics - ML Engineer.</div><div class="notif-time">08:49 PM</div></div>
      <div class="notif-row"><div class="notif-text">Result Published: Interview Round 1 shortlist is now available.</div><div class="notif-time">08:48 PM</div></div>
      <div class="notif-row"><div class="notif-text">Schedule for the Event - JTP - Campus Drive has been created.</div><div class="notif-time">02:52 PM</div></div>
      <div class="notif-row"><div class="notif-text">New Opportunity - Fabit Robotics - Internship.</div><div class="notif-time">Yesterday</div></div>
    </div>
  </div>
</body></html>
"""


def test_subtractive_selectors_and_line_diff():
    v1 = WatchPipeline.extract_content(
        SAMPLE_HTML_V1,
        mode="text",
        selector="#notifications-root",
        subtractive_selectors=[".notif-time", "button"],
    )
    v2 = WatchPipeline.extract_content(
        SAMPLE_HTML_V2,
        mode="text",
        selector="#notifications-root",
        subtractive_selectors=[".notif-time", "button"],
    )

    assert "Clear" not in v1["text"]
    assert "02:52 PM" not in v1["text"]

    added, removed = WatchPipeline.compute_line_diff(v1["text"], v2["text"])
    assert removed == []
    assert added == [
        "New Opportunity - Quantum Robotics - ML Engineer.",
        "Result Published: Interview Round 1 shortlist is now available.",
    ]


def test_conditions_text_and_number():
    # Keyword match
    ok, _ = WatchPipeline.evaluate_conditions(
        {"contains_text": "Internship, ML Engineer"},
        mode="text",
        old_data={"text": ""},
        new_data={"text": "New Opportunity - Quantum Robotics - ML Engineer."},
        added_lines=["New Opportunity - Quantum Robotics - ML Engineer."],
    )
    assert ok is True

    ok_miss, _ = WatchPipeline.evaluate_conditions(
        {"contains_text": "Internship"},
        mode="text",
        old_data={"text": ""},
        new_data={"text": "Campus Drive"},
        added_lines=["Campus Drive"],
    )
    assert ok_miss is False

    ok_excl, _ = WatchPipeline.evaluate_conditions(
        {"exclude_text": "Closed, Expired"},
        mode="text",
        old_data={"text": ""},
        new_data={"text": "Role Closed"},
        added_lines=["Role Closed"],
    )
    assert ok_excl is False

    # Numeric rules
    assert WatchPipeline.evaluate_conditions({"number_condition": "increased"}, "number", {"value": 10}, {"value": 12})[0] is True
    assert WatchPipeline.evaluate_conditions({"number_condition": "increased"}, "number", {"value": 10}, {"value": 9})[0] is False
    assert WatchPipeline.evaluate_conditions({"number_condition": "below", "threshold": 500}, "number", {"value": 600}, {"value": 450})[0] is True
    assert WatchPipeline.evaluate_conditions({"number_condition": "above", "threshold": 500}, "number", {"value": 400}, {"value": 450})[0] is False


@pytest.mark.asyncio
async def test_scheduler_pipeline_with_conditions():
    from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
    from app.state.database import Base

    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    SessionLocal = async_sessionmaker(engine, expire_on_commit=False)

    scheduler = TargetScheduler()
    html_pages = [
        SAMPLE_HTML_V1,
        # Second page adds an item that fails `contains_text: "Google"`
        SAMPLE_HTML_V2,
    ]
    call_idx = {"i": 0}

    async def fake_scrape(**kwargs):
        html = html_pages[call_idx["i"]]
        call_idx["i"] += 1
        return SimpleNamespace(
            success=True,
            raw_html=html,
            markdown="",
            metadata=SimpleNamespace(title="Notifications", description=""),
            headings=[],
            links=[],
            content_hash=f"hash_{call_idx['i']}",
        )

    async with SessionLocal() as db:
        target = Target(
            name="Test Portal",
            url="http://127.0.0.1:8090/",
            interval_minutes=1,
            extraction_schema={
                "mode": "text",
                "diff_mode": "added",
                "selector": "#notifications-root",
                "subtractive_selectors": [".notif-time", "button"],
                "conditions": {"contains_text": "Google"},
            },
            is_active=True,
        )
        db.add(target)
        await db.commit()
        await db.refresh(target)

        with patch.object(scheduler.page_scraper, "scrape", side_effect=fake_scrape), \
             patch("app.core.scheduler.dispatcher.dispatch_state_change", new_callable=AsyncMock) as mock_dispatch:
            # First run: baseline snapshot
            res1 = await scheduler.execute_target_check(db, target)
            assert res1["success"] is True
            assert res1["changes_detected"] is False
            mock_dispatch.assert_not_called()

            # Second run: changes exist, but condition ("Google") suppresses alert
            res2 = await scheduler.execute_target_check(db, target)
            assert res2["success"] is True
            assert res2["condition_passed"] is False
            assert res2["changes_detected"] is False
            mock_dispatch.assert_not_called()

    await engine.dispose()
