import urllib.parse
import pytest
from fastapi.testclient import TestClient
from app.crawler.feature_snapshotter import FeatureSnapshotter
from app.main import app

RAW_HTML = """<!DOCTYPE html>
<html>
<head><title>Web Scraping - Wikipedia</title></head>
<body>
    <div id="content">
        <h1 id="firstHeading">Web scraping</h1>
        <div id="siteSub">From Wikipedia, the free encyclopedia</div>
        <div class="mw-parser-output">
            <table class="infobox">
                <tr><th>Field of study</th><td>Data extraction, Information retrieval</td></tr>
                <tr><th>Subclass of</th><td>Automated data mining</td></tr>
            </table>

            <p><b>Web scraping</b>, web harvesting, or web data extraction is data scraping used for extracting data from websites. Web scraping software may directly access the World Wide Web using the Hypertext Transfer Protocol or a web browser.</p>

            <nav id="toc" class="vector-toc" aria-label="Contents">
                <h2>Contents</h2>
                <ul>
                    <li><a href="#History">History</a></li>
                    <li><a href="#Techniques">Techniques</a></li>
                </ul>
            </nav>

            <h2 id="History"><span class="mw-headline">History</span></h2>
            <p>The earliest web scrapers were related to the World Wide Web Wanderers, automated bots designed to measure the size of the Web.</p>

            <h2 id="Techniques"><span class="mw-headline">Techniques</span></h2>
            <p>Web scraping can be done manually or via automated web crawlers using DOM parsing, XPath, and regular expressions.</p>

            <div class="reflist">
                <ol class="references">
                    <li>Citation 1: Reference on Web Scraping</li>
                    <li>Citation 2: Automated extraction standards</li>
                </ol>
            </div>
        </div>
    </div>
</body>
</html>"""

SAMPLE_WIKI_HTML = f"data:text/html;charset=utf-8,{urllib.parse.quote(RAW_HTML)}"

@pytest.mark.asyncio
async def test_feature_snapshotter_captures_components_and_features(tmp_path):
    snapshotter = FeatureSnapshotter(output_dir=tmp_path)
    result = await snapshotter.capture_and_document(
        url=SAMPLE_WIKI_HTML,
        headed=False,
        capture_components=True,
    )

    assert result.title == "Web scraping"
    assert "From Wikipedia" in result.subtitle
    assert "Web scraping" in result.summary_markdown
    assert result.stats["headings_count"] >= 2
    assert result.stats["citations_count"] >= 2
    assert "Field of study" in result.infobox_data
    assert len(result.toc) >= 2
    assert result.viewport_screenshot.startswith("/api/v1/screenshots/")
    assert result.full_page_screenshot.startswith("/api/v1/screenshots/")
    assert len(result.components) >= 1

def test_feature_audit_api_endpoint():
    with TestClient(app) as test_client:
        res = test_client.post("/api/v1/scraper/feature-audit", json={
            "url": SAMPLE_WIKI_HTML,
            "headed": False,
            "capture_components": True,
        })
        assert res.status_code == 200
        data = res.json()
        assert data["title"] == "Web scraping"
        assert "stats" in data
        assert "toc" in data
        assert "components" in data
