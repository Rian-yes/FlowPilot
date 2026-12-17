import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.crawler.page_scraper import PageScraper

client = TestClient(app)

def test_health_check_endpoint():
    response = client.get("/api/v1/scraper/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"

def test_frontend_index_serving():
    response = client.get("/")
    assert response.status_code == 200
    assert "FlowPilot" in response.text
    assert "Scrapling" in response.text

@pytest.mark.asyncio
async def test_page_scraper_with_browser_data_url():
    scraper = PageScraper()
    html_sample = """
    <!DOCTYPE html>
    <html>
    <head>
        <title>Demo Page Title</title>
        <meta name="description" content="Demo Page Meta Description">
        <meta property="og:title" content="OG Demo Title">
    </head>
    <body>
        <h1>Main Headline</h1>
        <h2>Subheading</h2>
        <p>Paragraph with <a href="/internal-link">Internal Link</a> and <a href="https://other.com/external">External Link</a></p>
        <img src="/assets/logo.png" alt="Company Logo" />
        <table>
            <tr><th>Product</th><th>Price</th></tr>
            <tr><td>Widget A</td><td>$19.99</td></tr>
        </table>
    </body>
    </html>
    """
    data_url = f"data:text/html,{html_sample}"

    result = await scraper.scrape(
        url=data_url,
        mode="browser",
        take_screenshot=False
    )

    assert result.success is True
    assert result.metadata.title == "Demo Page Title"
    assert result.metadata.description == "Demo Page Meta Description"
    assert len(result.headings) >= 2
    assert any(h.text == "Main Headline" for h in result.headings)
    assert len(result.links) >= 1
    assert any("other.com" in l.href and l.is_external for l in result.links)
    assert len(result.images) >= 1
    assert result.images[0].alt == "Company Logo"
    assert len(result.tables) >= 1
    assert result.tables[0].headers == ["Product", "Price"]
    assert "Widget A" in result.tables[0].rows[0]
    assert "Main Headline" in result.markdown
    assert result.content_hash != ""

def test_scrape_api_validation_error():
    response = client.post("/api/v1/scraper/scrape", json={"url": ""})
    assert response.status_code == 400

@pytest.mark.asyncio
async def test_image_extraction_with_srcset_and_captions():
    scraper = PageScraper()
    wiki_sample = """
    <!DOCTYPE html>
    <html>
    <head><title>Black Hole Article</title></head>
    <body>
        <h1>Black Hole</h1>
        <div class="thumbinner">
            <img src="//thumb.wikimedia.org/image_330.jpg"
                 srcset="//thumb.wikimedia.org/image_960.jpg 2x, //thumb.wikimedia.org/image_330.jpg 1x"
                 alt="Event Horizon Telescope black hole photo"
                 data-file-width="4320" data-file-height="4320" width="258" height="258" class="mw-file-element" />
            <div class="thumbcaption">The first direct visual evidence of a supermassive black hole.</div>
        </div>
        <img src="/static/images/icons/enwiki-25.svg" width="20" height="20" class="mw-logo-icon" alt="" />
    </body>
    </html>
    """
    data_url = f"data:text/html,{wiki_sample}"
    result = await scraper.scrape(url=data_url, mode="browser")

    assert result.success is True
    assert len(result.images) >= 2
    
    # Content image should be first and have high resolution, caption, and format
    content_img = result.images[0]
    assert content_img.is_content_image is True
    assert content_img.category == "photo"
    assert "image_960.jpg" in content_img.src or "image_960.jpg" in (content_img.high_res or "")
    assert content_img.width == 4320
    assert content_img.height == 4320
    assert "first direct visual evidence" in content_img.caption

    # Server UI asset should be categorized as icon or logo and is_content_image False
    ui_asset = [img for img in result.images if not img.is_content_image][0]
    assert ui_asset.is_content_image is False
    assert ui_asset.category in ["icon", "logo"]

