import pytest
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def test_image_proxy_invalid_url():
    response = client.get("/api/v1/scraper/image-proxy?url=invalid-url")
    assert response.status_code == 400

def test_image_proxy_live_manga_cover():
    test_img = "https://img-r2.2xstorage.com/thumb/the-ruined-world-was-mistaken-for-a-game.webp"
    referer = "https://mangakakalot.gg/"
    response = client.get(f"/api/v1/scraper/image-proxy?url={test_img}&referer={referer}")
    assert response.status_code == 200
    assert "image" in response.headers.get("content-type", "")
    assert len(response.content) > 1000
