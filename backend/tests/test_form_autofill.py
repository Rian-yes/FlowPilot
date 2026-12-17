import pytest
from fastapi.testclient import TestClient
from app.forms.inspector import FormInspector
from app.forms.matcher import FormMatcher
from app.forms.schemas import FormAutofillRequest, FormFieldInfo
from app.forms.autofiller import FormAutofiller
from app.main import app

SAMPLE_FORM_HTML = """
<!DOCTYPE html>
<html>
<head><title>Test Application Form</title></head>
<body>
    <h1>Job Application Portal</h1>
    <form id="job-app-form" action="/submit" method="POST">
        <div>
            <label for="cand-fname">First Name:</label>
            <input type="text" id="cand-fname" name="first_name" autocomplete="given-name" required />
        </div>
        <div>
            <label for="cand-lname">Last Name:</label>
            <input type="text" id="cand-lname" name="last_name" autocomplete="family-name" required />
        </div>
        <div>
            <label>Email Address
                <input type="email" id="user-email" name="email" placeholder="name@domain.com" />
            </label>
        </div>
        <div>
            <span id="phone-lbl">Contact Phone Number</span>
            <input type="tel" name="phone_number" aria-labelledby="phone-lbl" />
        </div>
        <div>
            <label for="country-sel">Select Country</label>
            <select id="country-sel" name="country">
                <option value="US">United States</option>
                <option value="CA">Canada</option>
                <option value="UK">United Kingdom</option>
            </select>
        </div>
        <div>
            <label for="cover-letter">Cover Letter / Notes</label>
            <textarea id="cover-letter" name="notes" placeholder="Tell us about yourself..."></textarea>
        </div>
        <div>
            <button type="submit" id="submit-application-btn">Submit Application</button>
        </div>
    </form>

    <div class="newsletter-box">
        <label for="standalone-sub">Subscribe to Job Alerts</label>
        <input type="email" id="standalone-sub" name="subscriber_email" placeholder="Subscribe email" />
    </div>
</body>
</html>
"""

def test_form_inspector_parses_forms_and_fields():
    result = FormInspector.inspect_html(SAMPLE_FORM_HTML, base_url="http://testserver.local")

    assert result.forms_count == 1
    assert len(result.forms) == 1
    form = result.forms[0]
    assert form.form_id == "job-app-form"
    assert form.method == "POST"
    assert form.submit_button_selector == "#submit-application-btn"

    # Form has 6 fields: first_name, last_name, email, phone_number, country, notes
    assert len(form.fields) == 6
    field_names = [f.name for f in form.fields]
    assert "first_name" in field_names
    assert "email" in field_names
    assert "country" in field_names

    # Check standalone field
    assert len(result.standalone_fields) == 1
    assert result.standalone_fields[0].field_id == "standalone-sub"
    assert result.fields_count == 7

def test_form_matcher_heuristic_and_autocomplete():
    result = FormInspector.inspect_html(SAMPLE_FORM_HTML, base_url="http://testserver.local")
    profile = {
        "first_name": "Sarah",
        "last_name": "Connor",
        "email": "sarah.connor@sky.net",
        "phone": "+1-800-555-0199",
        "country": "United States",
        "summary": "Experienced operations lead.",
    }

    all_fields = list(result.forms[0].fields) + list(result.standalone_fields)
    matches = FormMatcher.match_fields(all_fields, profile)

    match_dict = {m.field.name: m for m in matches if m.field.name}

    # Autocomplete matches
    assert match_dict["first_name"].matched_profile_key == "first_name"
    assert match_dict["first_name"].value_to_fill == "Sarah"
    assert match_dict["first_name"].confidence == 1.0

    assert match_dict["last_name"].matched_profile_key == "last_name"
    assert match_dict["last_name"].value_to_fill == "Connor"

    # Email
    assert match_dict["email"].matched_profile_key == "email"
    assert match_dict["email"].value_to_fill == "sarah.connor@sky.net"

    # Country select option resolution
    assert match_dict["country"].matched_profile_key == "country"
    assert match_dict["country"].value_to_fill == "US"  # Matched option label "United States" to value "US"

    # Notes / summary
    assert match_dict["notes"].matched_profile_key == "summary"

def test_profiles_crud_api():
    with TestClient(app) as client:
        # 1. Get profiles (seeds default if empty)
        res = client.get("/api/v1/profiles/")
        assert res.status_code == 200
        profiles = res.json()
        assert len(profiles) >= 1
        assert profiles[0]["is_default"] is True
        default_id = profiles[0]["id"]

        # 2. Create custom profile
        custom_payload = {
            "name": "QA Test Profile",
            "is_default": False,
            "data": {
                "first_name": "Jane",
                "last_name": "Doe",
                "email": "jane.doe@qa.test",
                "phone": "555-123-4567",
            },
        }
        create_res = client.post("/api/v1/profiles/", json=custom_payload)
        assert create_res.status_code == 201
        created = create_res.json()
        created_id = created["id"]
        assert created["name"] == "QA Test Profile"

        # 3. Update profile
        update_res = client.put(f"/api/v1/profiles/{created_id}", json={"name": "QA Test Profile Updated"})
        assert update_res.status_code == 200
        assert update_res.json()["name"] == "QA Test Profile Updated"

        # 4. Delete profile
        del_res = client.delete(f"/api/v1/profiles/{created_id}")
        assert del_res.status_code == 204

def test_forms_inspect_api_with_html():
    with TestClient(app) as client:
        res = client.post("/api/v1/forms/inspect", json={"html": SAMPLE_FORM_HTML})
        assert res.status_code == 200
        data = res.json()
        assert data["forms_count"] == 1
        assert data["fields_count"] == 7
        assert len(data["matches"]) > 0

@pytest.mark.asyncio
async def test_form_autofiller_live_browser_simulation():
    # Use data URL for isolated, lightning-fast browser interaction
    test_html = """data:text/html,<!DOCTYPE html><html><body>
    <form id='quick-form' onsubmit='window.submitted=true; return false;'>
        <input id='inp-email' type='email' name='email' />
        <input id='inp-phone' type='tel' name='phone' />
        <button id='btn-sub' type='submit'>Submit</button>
    </form>
    </body></html>"""

    autofiller = FormAutofiller(headless=True)
    req = FormAutofillRequest(
        url=test_html,
        dry_run=False,
        auto_submit=True,
    )
    profile = {
        "email": "playwright.test@flowpilot.dev",
        "phone": "+1-555-0100",
    }

    result = await autofiller.execute(req, profile)
    assert result.error is None
    assert result.fields_detected == 2
    assert result.fields_filled == 2
    assert result.submitted is True
    assert result.before_screenshot is not None
    assert result.after_screenshot is not None

def test_hungarian_fuzzy_date_and_aria_fields():
    html = """
    <html><body>
      <form id="adv-form">
        <label for="f-name">First Name</label>
        <input id="f-name" name="fname" type="text" />
        <label for="full-n">Full Name</label>
        <input id="full-n" name="applicant_name" type="text" />
        <label for="bday">DOB</label>
        <input id="bday" name="birth_date" type="date" />
      </form>
      <div role="listitem">
        <div role="heading">ABC ID</div>
        <div role="textbox" aria-label="ABC ID" contenteditable="true"></div>
      </div>
    </body></html>
    """
    insp = FormInspector.inspect_html(html, base_url="http://test.local")
    all_fields = list(insp.forms[0].fields) + list(insp.standalone_fields)
    profile = {
        "first_name": "Adi",
        "full_name": "Adi Rehan",
        "date_of_birth": "14 Dec, 2005",
        "abc_id": "ABC99887766",
    }
    matches = FormMatcher.match_fields(all_fields, profile)
    by_id = {m.field.field_id: m for m in matches}

    assert by_id["f-name"].matched_profile_key == "first_name"
    assert by_id["full-n"].matched_profile_key == "full_name"
    assert by_id["bday"].matched_profile_key == "date_of_birth"
    assert by_id["bday"].value_to_fill == "2005-12-14"

    aria_match = next(m for m in matches if m.field.tag == "div")
    assert aria_match.matched_profile_key == "abc_id"
    assert aria_match.value_to_fill == "ABC99887766"

def test_learned_mappings_and_resume_pdf_endpoints():
    with TestClient(app) as client:
        # 1. Create / update learned field mapping
        res = client.post("/api/v1/forms/mappings", json={
            "domain": "jobs.example.com",
            "selector": "#custom-abc-input",
            "profile_key": "abc_id",
            "field_label": "ABC ID"
        })
        assert res.status_code == 201
        mid = res.json()["id"]

        list_res = client.get("/api/v1/forms/mappings?domain=jobs.example.com")
        assert list_res.status_code == 200
        assert any(m["selector"] == "#custom-abc-input" and m["profile_key"] == "abc_id" for m in list_res.json())

        del_res = client.delete(f"/api/v1/forms/mappings/{mid}")
        assert del_res.status_code == 200

        # 2. Missing resume PDF returns 404
        miss_res = client.get("/api/v1/profiles/999999/resume.pdf")
        assert miss_res.status_code == 404
