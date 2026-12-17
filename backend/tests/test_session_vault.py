import pytest
from fastapi.testclient import TestClient
from app.crawler.session_manager import SessionManager
from app.main import app

client = TestClient(app)

def test_session_manager_metadata_and_crud(tmp_path):
    mgr = SessionManager(session_dir=tmp_path)
    assert mgr.list_sessions() == []

    # 1. Import session
    test_cookies = [
        {"name": "auth_token", "value": "xyz123", "domain": ".example.com", "path": "/"},
        {"name": "session_id", "value": "s9988", "domain": "app.example.com", "path": "/"},
    ]
    test_storage = {"jwt": "eyJh...", "theme": "dark"}

    mgr.import_session("test_portal", {"cookies": test_cookies, "local_storage": test_storage})

    # 2. Verify exists & metadata
    assert mgr.session_exists("test_portal") is True
    sessions = mgr.list_sessions()
    assert len(sessions) == 1
    s = sessions[0]
    assert s["session_name"] == "test_portal"
    assert s["cookie_count"] == 2
    assert ".example.com" in s["domains"]
    assert s["has_local_storage"] is True

    # 3. Get session
    full = mgr.get_session("test_portal")
    assert full["session_name"] == "test_portal"
    assert len(full["cookies"]) == 2

    # 4. Cookie header
    header = mgr.get_cookie_header_for_fetcher("test_portal")
    assert "auth_token=xyz123" in header.get("Cookie", "")

    # 5. Rename session
    renamed = mgr.rename_session("test_portal", "renamed_portal")
    assert renamed == "renamed_portal"
    assert mgr.session_exists("test_portal") is False
    assert mgr.session_exists("renamed_portal") is True
    assert mgr.get_session("renamed_portal")["session_name"] == "renamed_portal"

    # 6. Delete session
    assert mgr.delete_session("renamed_portal") is True
    assert mgr.session_exists("renamed_portal") is False

def test_sessions_api_endpoints():
    with TestClient(app) as test_client:
        # 1. Upload session
        upload_payload = {
            "session_name": "api_test_session",
            "cookies": [{"name": "cf_clearance", "value": "abc", "domain": "target.org"}],
            "local_storage": {"user_id": "42"}
        }
        res = test_client.post("/api/v1/sessions/upload", json=upload_payload)
        assert res.status_code == 201
        data = res.json()
        assert data["success"] is True
        assert data["cookie_count"] == 1

        # 2. List sessions
        list_res = test_client.get("/api/v1/sessions/")
        assert list_res.status_code == 200
        all_sessions = list_res.json()
        assert any(s["session_name"] == "api_test_session" for s in all_sessions)

        # 3. Get session
        get_res = test_client.get("/api/v1/sessions/api_test_session")
        assert get_res.status_code == 200
        assert get_res.json()["session_name"] == "api_test_session"

        # 4. Delete session
        del_res = test_client.delete("/api/v1/sessions/api_test_session")
        assert del_res.status_code == 200
        assert del_res.json()["success"] is True

        # 5. Verify 404 on deleted
        del_again = test_client.delete("/api/v1/sessions/api_test_session")
        assert del_again.status_code == 404
