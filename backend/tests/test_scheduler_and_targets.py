import pytest
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def test_target_lifecycle():
    # 1. Create Target
    create_payload = {
        "name": "HN Top Stories",
        "url": "https://news.ycombinator.com",
        "interval_minutes": 15,
        "extraction_schema": {}
    }
    res = client.post("/api/v1/targets/", json=create_payload)
    assert res.status_code == 201
    data = res.json()
    assert "target_id" in data
    target_id = data["target_id"]

    # 2. List Targets
    list_res = client.get("/api/v1/targets/")
    assert list_res.status_code == 200
    targets = list_res.json()
    assert any(t["id"] == target_id for t in targets)

    # 3. Get Details
    detail_res = client.get(f"/api/v1/targets/{target_id}")
    assert detail_res.status_code == 200
    detail_data = detail_res.json()
    assert detail_data["target"]["name"] == "HN Top Stories"

    # 4. Trigger Run
    run_res = client.post(f"/api/v1/targets/{target_id}/run")
    assert run_res.status_code == 200
    run_data = run_res.json()
    assert run_data["success"] is True

    # 5. List Events
    events_res = client.get("/api/v1/events/")
    assert events_res.status_code == 200
    assert isinstance(events_res.json(), list)

    # 6. Delete Target
    del_res = client.delete(f"/api/v1/targets/{target_id}")
    assert del_res.status_code == 200

    # Verify deleted
    get_del = client.get(f"/api/v1/targets/{target_id}")
    assert get_del.status_code == 404

def test_notification_dispatch_mock():
    # Test notification endpoint
    payload = {
        "topic": "flowpilot-test-automated",
        "title": "Automated Unit Test Alert",
        "message": "Testing push gateway"
    }
    res = client.post("/api/v1/events/test-notification", json=payload)
    assert res.status_code == 200
    assert res.json()["success"] is True
