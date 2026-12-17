import pytest
from app.crawler.page_scraper import PageScraper, is_spa_requiring_js

def test_is_spa_detection():
    # React default CRA template
    react_cra_html = """
    <!DOCTYPE html>
    <html lang="en">
      <head><title>React App</title></head>
      <body>
        <noscript>You need to enable JavaScript to run this app.</noscript>
        <div id="root"></div>
        <script src="/static/js/bundle.js"></script>
      </body>
    </html>
    """
    assert is_spa_requiring_js(react_cra_html) is True

    # Standard static HTML
    static_html = """
    <!DOCTYPE html>
    <html>
      <head><title>Static Page</title></head>
      <body>
        <h1>Hello World</h1>
        <p>This is a standard server-rendered article.</p>
      </body>
    </html>
    """
    assert is_spa_requiring_js(static_html) is False

@pytest.mark.asyncio
async def test_spa_browser_execution_strips_noscript_and_renders():
    scraper = PageScraper()
    # A simulated SPA that renders via script and has noscript
    spa_sample = """
    <!DOCTYPE html>
    <html>
    <head><title>SPA Live Test</title></head>
    <body>
        <noscript>You need to enable JavaScript to run this app.</noscript>
        <div id="root"></div>
        <script>
            const el = document.getElementById('root');
            el.innerHTML = '<h1>Rendered Dynamic App</h1><p>Welcome to the SPA!</p>';
        </script>
    </body>
    </html>
    """
    data_url = f"data:text/html,{spa_sample}"

    result = await scraper.scrape(url=data_url, mode="browser")

    assert result.success is True
    # The obsolete noscript warning should NOT appear in markdown or text
    assert "You need to enable JavaScript to run this app" not in result.markdown
    assert "You need to enable JavaScript to run this app" not in result.text_content
    # The rendered content must be present
    assert "Rendered Dynamic App" in result.markdown
    assert any(h.text == "Rendered Dynamic App" for h in result.headings)
