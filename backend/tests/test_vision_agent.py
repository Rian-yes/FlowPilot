import pytest
from unittest.mock import AsyncMock, patch
from fastapi.testclient import TestClient
from app.extractor.vision_agent import VisionAgent
from app.main import app

@pytest.mark.asyncio
async def test_vision_agent_fallback_mode(tmp_path):
    # Create sample dummy image file
    img_file = tmp_path / "sample.png"
    img_file.write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15c4\x00\x00\x00\nIDATx\x9cc\x00\x01\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82")

    agent = VisionAgent(api_key=None)
    result = await agent.extract_from_image(
        image_source=img_file,
        prompt="Extract the job title and salary",
        schema_fields=["job_title", "salary"],
    )

    assert result["success"] is True
    assert result["mode"] == "simulated_vlm_preview"
    assert "job_title" in result["extracted_data"]
    assert "salary" in result["extracted_data"]

@pytest.mark.asyncio
async def test_vision_agent_live_gemini_mock(tmp_path):
    img_file = tmp_path / "sample.png"
    img_file.write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15c4\x00\x00\x00\nIDATx\x9cc\x00\x01\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82")

    agent = VisionAgent(api_key="mock_gemini_key", model="gemini-2.5-flash")

    gemini_api_response = {
        "candidates": [
            {
                "content": {
                    "parts": [
                        {
                            "text": '{"application_status": "Interview Scheduled", "company": "Acme Corp", "date": "2026-11-20"}'
                        }
                    ]
                }
            }
        ]
    }

    import httpx
    mock_response = httpx.Response(200, json=gemini_api_response, request=httpx.Request("POST", "http://mock"))

    with patch("httpx.AsyncClient.post", new_callable=AsyncMock) as mock_post:
        mock_post.return_value = mock_response

        res = await agent.extract_from_image(
            image_source=img_file,
            prompt="Extract application card details",
        )

        assert res["success"] is True
        assert res["extracted_data"]["application_status"] == "Interview Scheduled"
        assert res["extracted_data"]["company"] == "Acme Corp"

@pytest.mark.asyncio
async def test_scraper_vlm_extract_api():
    test_html = """data:text/html,<!DOCTYPE html><html><body>
    <div class='dashboard'>
        <h1>Account Overview</h1>
        <p class='balance'>Balance: $1,245.50</p>
    </div>
    </body></html>"""

    with TestClient(app) as test_client:
        res = test_client.post("/api/v1/scraper/extract-vlm", json={
            "url": test_html,
            "prompt": "Extract the account balance and page heading",
            "schema_fields": ["heading", "balance"]
        })

        assert res.status_code == 200
        data = res.json()
        assert data["url"] == test_html
        assert "screenshot_url" in data
        assert "vlm_result" in data
        assert data["vlm_result"]["success"] is True
