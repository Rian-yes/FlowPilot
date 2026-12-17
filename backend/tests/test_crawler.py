import pytest
import json
import tempfile
from pathlib import Path
from app.crawler.session_manager import SessionManager
from app.extractor.traditional_extractor import TraditionalExtractor, ExtractionSchema, FieldRule
from app.state.diff_engine import DiffEngine
from app.state.database import init_db, AsyncSessionLocal
from app.state.models import Target, Snapshot, DiffEvent
from sqlalchemy import select

SAMPLE_HTML = """
<!DOCTYPE html>
<html>
<head>
    <title>Application Portal</title>
</head>
<body>
    <div id="applicant-info">
        <h1 class="candidate-name">Jane Doe</h1>
        <span class="app-id">Application #FP-9821</span>
    </div>
    <div class="status-badge status-under-review">Under Review</div>
    <div class="metrics">
        <span class="score">Score: 94.5%</span>
    </div>
    <ul class="documents">
        <li><a href="/docs/resume.pdf">Resume</a></li>
        <li><a href="/docs/transcript.pdf">Transcript</a></li>
        <li><a href="/docs/cover_letter.pdf">Cover Letter</a></li>
    </ul>
</body>
</html>
"""

def test_session_manager_save_and_load(tmp_path: Path):
    manager = SessionManager(session_dir=tmp_path)
    session_name = "test_user"

    # Simulate saving session data
    session_file = tmp_path / f"{session_name}.json"
    dummy_data = {
        "session_name": session_name,
        "cookies": [{"name": "auth_token", "value": "xyz123", "domain": ".example.com", "path": "/"}],
        "local_storage": {"theme": "dark", "user_id": "42"}
    }
    with open(session_file, "w", encoding="utf-8") as f:
        json.dump(dummy_data, f)

    assert manager.session_exists(session_name) is True
    header = manager.get_cookie_header_for_fetcher(session_name)
    assert header == {"Cookie": "auth_token=xyz123"}

def test_traditional_extractor_css_and_xpath():
    extractor = TraditionalExtractor(adaptive=False)
    schema = ExtractionSchema(
        name="candidate_schema",
        fields=[
            FieldRule(name="name", css=".candidate-name"),
            FieldRule(name="status", css=".status-badge"),
            FieldRule(name="app_id", xpath="//span[contains(@class, 'app-id')]"),
            FieldRule(name="score", css=".score", regex=r"Score:\s*([\d\.]+)%"),
            FieldRule(name="doc_links", css=".documents li a", attribute="href", is_list=True),
            FieldRule(name="missing_field", css=".not-found", default="N/A"),
        ]
    )

    result = extractor.extract(SAMPLE_HTML, schema)

    assert result["name"] == "Jane Doe"
    assert result["status"] == "Under Review"
    assert result["app_id"] == "Application #FP-9821"
    assert result["score"] == "94.5"
    assert result["doc_links"] == ["/docs/resume.pdf", "/docs/transcript.pdf", "/docs/cover_letter.pdf"]
    assert result["missing_field"] == "N/A"

def test_diff_engine_state_transitions():
    old_state = {
        "name": "Jane Doe",
        "status": "Under Review",
        "timestamp": "2026-11-20T10:00:00"
    }

    # Case 1: Status changed, timestamp changed (timestamp ignored)
    new_state = {
        "name": "Jane Doe",
        "status": "Interview Scheduled",
        "timestamp": "2026-11-21T14:30:00"
    }

    changes = DiffEngine.detect_changes(old_state, new_state, ignored_fields=["timestamp"])
    assert "status" in changes
    assert changes["status"]["old"] == "Under Review"
    assert changes["status"]["new"] == "Interview Scheduled"
    assert "timestamp" not in changes
    assert "name" not in changes

    # Case 2: Identical state produces empty diff
    no_changes = DiffEngine.detect_changes(new_state, new_state, ignored_fields=["timestamp"])
    assert len(no_changes) == 0

@pytest.mark.asyncio
async def test_database_models_and_persistence():
    await init_db()

    async with AsyncSessionLocal() as session:
        # Create Target
        target = Target(
            name="Sample Portal",
            url="https://portal.example.com",
            session_name="sample_user",
            extraction_schema={"fields": [{"name": "status", "css": ".status"}]}
        )
        session.add(target)
        await session.commit()
        await session.refresh(target)

        assert target.id is not None

        # Create Snapshot
        snapshot = Snapshot(
            target_id=target.id,
            content_hash="hash123",
            extracted_data={"status": "Under Review"}
        )
        session.add(snapshot)
        await session.commit()
        await session.refresh(snapshot)

        assert snapshot.id is not None

        # Create DiffEvent
        diff = DiffEvent(
            target_id=target.id,
            previous_snapshot_id=None,
            current_snapshot_id=snapshot.id,
            changes={"status": {"old": None, "new": "Under Review"}}
        )
        session.add(diff)
        await session.commit()
        await session.refresh(diff)

        assert diff.id is not None

        # Verify query
        stmt = select(Target).where(Target.id == target.id)
        db_target = (await session.execute(stmt)).scalar_one_or_none()
        assert db_target is not None
        assert db_target.name == "Sample Portal"

@pytest.mark.asyncio
async def test_headless_runner_crawl_data_url():
    from app.crawler.headless_runner import HeadlessRunner

    runner = HeadlessRunner(headless=True)
    html_content = "<html><body><h1 id='title'>Test Page</h1><div class='status'>Active</div></body></html>"
    data_url = f"data:text/html,{html_content}"

    result = await runner.crawl_url(
        url=data_url,
        wait_selector="#title",
        take_screenshot=False,
        capture_aria=True,
    )

    assert result.status_code == 200
    assert "Test Page" in result.html
    assert result.content_hash != ""
    assert result.aria_snapshot is not None

