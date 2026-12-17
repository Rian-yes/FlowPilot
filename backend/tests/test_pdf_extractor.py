import io
import pytest
from pypdf import PdfWriter
from app.forms.pdf_extractor import PDFProfileExtractor

def create_mock_resume_pdf() -> bytes:
    """Generates an in-memory test PDF with structured resume text."""
    writer = PdfWriter()
    # Add a blank page
    page = writer.add_blank_page(width=612, height=792)
    
    # We can use writer annotations or basic text stream
    # But simpler: write text using basic PDF text object or test PDFProfileExtractor.parse_profile directly,
    # and also test bytes via a real written page if possible
    stream = io.BytesIO()
    writer.write(stream)
    return stream.getvalue()

SAMPLE_RESUME_TEXT = """
Alexander Wright
Full Stack Engineer
Email: alex.wright@flowpilot.dev | Phone: +1 (555) 345-6789 | Location: San Francisco, CA
LinkedIn: linkedin.com/in/alex-wright-dev | GitHub: github.com/alexwright

Summary:
Experienced software engineer with over 6 years of expertise building scalable distributed systems, autonomous scrapers, and responsive user interfaces.

Experience:
Senior Software Engineer at Nexus Tech
- Spearheaded migration to FastAPI microservices.
- Automated web monitoring pipelines using Playwright and Docker.

Skills:
Python, JavaScript, TypeScript, React, FastAPI, Docker, PostgreSQL, Redis, Linux, Git, Playwright
"""

def test_pdf_extractor_parse_profile():
    profile = PDFProfileExtractor.parse_profile(SAMPLE_RESUME_TEXT)

    assert profile["full_name"] == "Alexander Wright"
    assert profile["first_name"] == "Alexander"
    assert profile["last_name"] == "Wright"
    assert profile["email"] == "alex.wright@flowpilot.dev"
    assert "(555) 345-6789" in profile["phone"]
    assert profile["job_title"] == "Full Stack Engineer"
    assert "San Francisco" in profile["city"]
    assert "CA" in profile["country"]
    assert "alex-wright-dev" in profile["linkedin"]
    assert "alexwright" in profile["github"]
    assert "Python" in profile["skills"]
    assert "FastAPI" in profile["skills"]
    assert "Nexus Tech" in profile["company"]
    assert "Experienced software engineer" in profile["summary"]

def test_pdf_extractor_fallback_behavior():
    raw = "Only text with test.user@example.com and nothing else."
    profile = PDFProfileExtractor.parse_profile(raw)
    assert profile["email"] == "test.user@example.com"
    assert profile["first_name"] == "Test"
    assert profile["last_name"] == "User"

def test_api_upload_pdf_endpoint(monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import app

    # Monkeypatch text extraction to return SAMPLE_RESUME_TEXT for test PDF
    monkeypatch.setattr(
        PDFProfileExtractor,
        "extract_text_from_pdf",
        lambda file_bytes: SAMPLE_RESUME_TEXT
    )

    client = TestClient(app)
    import uuid
    unique_name = f"Alexander Wright Resume {uuid.uuid4().hex[:6]}"
    fake_pdf = b"%PDF-1.4 mock content"
    files = {"file": ("alex_wright_resume.pdf", fake_pdf, "application/pdf")}
    data = {"profile_name": unique_name, "is_default": "true"}

    response = client.post("/api/v1/profiles/upload-pdf", files=files, data=data)
    assert response.status_code == 201
    res_data = response.json()

    assert "profile" in res_data
    assert res_data["profile"]["name"] == unique_name
    assert res_data["profile"]["is_default"] is True
    assert res_data["extracted_data"]["email"] == "alex.wright@flowpilot.dev"
    assert res_data["extracted_data"]["full_name"] == "Alexander Wright"
    assert "FastAPI" in res_data["extracted_data"]["skills"]

def test_api_upload_non_pdf_rejected():
    from fastapi.testclient import TestClient
    from app.main import app

    client = TestClient(app)
    files = {"file": ("document.txt", b"plain text", "text/plain")}
    response = client.post("/api/v1/profiles/upload-pdf", files=files)
    assert response.status_code == 400
    assert "valid PDF" in response.json()["detail"]

def test_interactive_session_endpoint(monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import app
    import app.api.v1.forms as forms_module

    # Mock the headed assistant runner so it doesn't open a physical browser window during test
    async def mock_runner(url, profile_dict):
        pass

    monkeypatch.setattr(forms_module, "_run_headed_assistant", mock_runner)

    client = TestClient(app)
    payload = {
        "url": "https://httpbin.org/forms/post",
        "custom_profile": {
            "first_name": "Alex",
            "last_name": "Mercer",
            "email": "alex.mercer@flowpilot.dev"
        }
    }
    response = client.post("/api/v1/forms/interactive-session", json=payload)
    assert response.status_code == 200
    res_data = response.json()
    assert res_data["status"] == "launched"
    assert res_data["url"] == "https://httpbin.org/forms/post"
    assert "FlowPilot" in res_data["message"]

def test_document_merge_and_conflict_detection(monkeypatch):
    from fastapi.testclient import TestClient
    from app.main import app
    import time

    # 1. Verify parse_profile auto-parses custom Key: Value & academic fields
    parsed_resume = PDFProfileExtractor.parse_profile("Name: Adi Rehan, Job: Developer, Age: 26")
    assert parsed_resume["full_name"] == "Adi Rehan"
    assert parsed_resume["job_title"] == "Developer"
    assert parsed_resume["age"] == "26"

    parsed_marksheet = PDFProfileExtractor.parse_profile("Name: Adi Rehan, Age: 16\nCGPA: 8.95\nABC ID: ABC123456789")
    assert parsed_marksheet["full_name"] == "Adi Rehan"
    assert parsed_marksheet["age"] == "16"
    assert parsed_marksheet["cgpa"] == "8.95"
    assert parsed_marksheet["abc_id"] == "ABC123456789"

    # 2. Test API merge + conflict flagging
    client = TestClient(app)
    pname = f"Adi Merge Test {int(time.time() * 1000)}"
    create_res = client.post("/api/v1/profiles/", json={
        "name": pname,
        "is_default": False,
        "data": {"full_name": "Adi Rehan", "job_title": "Developer", "age": "26"}
    })
    assert create_res.status_code == 201
    pid = create_res.json()["id"]

    monkeypatch.setattr(PDFProfileExtractor, "extract_from_bytes", lambda b: dict(parsed_marksheet))
    files = {"file": ("marksheet.pdf", b"%PDF-1.4 dummy", "application/pdf")}
    merge_res = client.post("/api/v1/profiles/upload-pdf", files=files, data={"target_profile_id": str(pid)})
    assert merge_res.status_code == 201
    mdata = merge_res.json()

    assert "cgpa" in mdata["added_fields"]
    assert "abc_id" in mdata["added_fields"]
    assert mdata["profile"]["data"]["cgpa"] == "8.95"
    assert mdata["profile"]["data"]["job_title"] == "Developer"
    assert any(c["key"] == "age" and c["existing_value"] == "26" and c["new_value"] == "16" for c in mdata["conflicts"])


