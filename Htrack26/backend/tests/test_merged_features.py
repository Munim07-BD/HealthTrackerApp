"""Features brought over from the Supabase version (htrack26-main):
standard test names, the general lab-row reader, batch saving, report deletion,
terms, password changes, account deletion, brute-force limits and security headers."""

from io import BytesIO

import pytest
from PIL import Image

from app.core.config import settings
from app.core.rate_limit import RateLimiter, failed_logins
from app.services.report_extraction import _merge, _parse, parse_row, reading_notice, specialty_for
from app.services.lab_names import canonical_name, catalog_specialty
from tests.test_doctor_portal import _patient


def _png() -> bytes:
    buffer = BytesIO()
    Image.new("RGB", (40, 40), "white").save(buffer, format="PNG")
    return buffer.getvalue()


def _upload(client, patient_id, headers) -> int:
    response = client.post(
        f"/api/patients/{patient_id}/reports", headers=headers,
        files={"file": ("lab.png", _png(), "image/png")},
    )
    assert response.status_code == 200, response.text
    return response.json()["report"]["id"]


# --- standard test names and the lab-row reader --------------------------------------

def test_spellings_map_to_one_standard_name():
    for spelling in ("Hb", "haemoglobin", "Hemoglobin (Hb)", " HGB "):
        assert canonical_name(spelling) == "Hemoglobin"
    assert canonical_name("SGPT") == "ALT"
    assert canonical_name("Fasting blood sugar") == "Glucose (fasting)"
    assert canonical_name("Glucose") == "Glucose"
    # Unknown tests keep their own (tidied) name.
    assert canonical_name("  Serum   zinc ") == "Serum zinc"
    assert catalog_specialty("LDL-C") == "Cardiology"
    assert catalog_specialty("Serum zinc") is None
    # Specialty names match the doctor specialties, so suggestions find doctors.
    assert specialty_for("Platelet count") == "Haematology"
    assert specialty_for("Serum zinc") == "General medicine"


def test_general_lab_rows_are_read_cautiously():
    row = parse_row("Platelet count 250 10^3/uL 150 - 400")
    assert row == {
        "test_name": "Platelets", "reported_name": "Platelet count", "value": 250.0,
        "unit": "10^3/uL", "reference_low": 150.0, "reference_high": 400.0,
    }
    assert parse_row("LDL 130 mg/dL < 100")["reference_high"] == 100
    assert parse_row("HDL: 52 mg/dL > 40")["reference_low"] == 40
    assert parse_row("TSH 2,5 uIU/mL")["value"] == 2.5
    # Not lab values: no unit-like word and no range.
    assert parse_row("Date 12 Jan 2026") is None
    assert parse_row("Page 1 of 2") is None
    assert parse_row("12345") is None

    text = "Fasting Blood Glucose 98 mg/dL 70-99\nSGOT 31 U/L 5-40\nPatient name Rahim"
    found = {c["test_name"]: c for c in _parse(text, page=2)}
    assert set(found) == {"Glucose (fasting)", "AST"}
    assert found["Glucose (fasting)"]["reported_name"] == "Fasting Blood Glucose"
    assert found["AST"]["page"] == 2 and found["AST"]["source"] == "SGOT 31 U/L 5-40"


def test_lab_report_lines_from_local_labs_are_read_right():
    # Thousands and lakh commas are whole numbers, never decimals.
    wbc = parse_row("Total WBC Count 11,200 /cumm 4,000 - 11,000")
    assert (wbc["test_name"], wbc["value"], wbc["reference_low"], wbc["reference_high"]) == (
        "White blood cells", 11200, 4000, 11000)
    assert parse_row("Platelet Count 2,45,000 /cumm 1,50,000 - 4,50,000")["value"] == 245000
    # A flag after the value is not part of the number.
    hb = parse_row("Haemoglobin 10.2 L g/dL 12.0 - 15.5")
    assert (hb["test_name"], hb["value"], hb["unit"]) == ("Hemoglobin", 10.2, "g/dL")
    # Units of several words, and "Up to" ranges.
    esr = parse_row("ESR (Westergren) 32 mm in 1st hour 0 - 20")
    assert (esr["test_name"], esr["value"], esr["reference_high"]) == ("ESR", 32, 20)
    assert parse_row("Serum Creatinine 0.92 mg/dl Up to 1.1")["reference_high"] == 1.1
    # The reference range may come before the unit.
    k = parse_row("Serum Potassium 4.8 3.5 - 5.1 mmol/L")
    assert (k["test_name"], k["value"], k["reference_low"], k["reference_high"], k["unit"]) == (
        "Potassium", 4.8, 3.5, 5.1, "mmol/L")
    # The hours in "2 hrs after breakfast" are part of the name, not the value.
    pp = parse_row("Blood Sugar 2 hrs ABF 9.8 mmol/L < 7.8")
    assert (pp["test_name"], pp["value"]) == ("Glucose (2h after meal)", 9.8)
    # A garbled unit is dropped for a known test (the patient types it), never kept as text.
    garbled = parse_row("Haemoglobin 12.4 7P/6 12.0 - 15.5")
    assert (garbled["value"], garbled["unit"]) == (12.4, "")
    # Header lines are not tests.
    assert parse_row("Age 38 Years Sex F") is None
    assert parse_row("Ref. No 2231 / 26") is None


def test_ocr_slips_in_test_names_are_forgiven_only_when_safe():
    assert canonical_name("Neurophils") == "Neutrophils"
    assert canonical_name("R.B.S.") == "Glucose (random)"
    assert canonical_name("S. Uric Acid") == "Uric acid"
    # Short names never fuzzy-match each other.
    assert canonical_name("VLDL") == "VLDL"
    assert canonical_name("HDL") != canonical_name("LDL")


def test_two_readers_are_merged_and_disagreements_flagged():
    first = [
        {"test_name": "Hemoglobin", "value": 10.2, "unit": "", "reference_low": None, "reference_high": None},
        {"test_name": "ESR", "value": 32.0, "unit": "mm/h", "reference_low": 0.0, "reference_high": 20.0},
    ]
    second = [
        {"test_name": "Hemoglobin", "value": 10.2, "unit": "g/dL", "reference_low": 12.0, "reference_high": 15.5},
        {"test_name": "ESR", "value": 52.0, "unit": "mm/h", "reference_low": 0.0, "reference_high": 20.0},
        {"test_name": "Platelets", "value": 245000.0, "unit": "/cumm", "reference_low": None, "reference_high": None},
    ]
    merged = {c["test_name"]: c for c in _merge([first, second])}
    # The second reader fills what the first left out, without a warning.
    assert merged["Hemoglobin"]["unit"] == "g/dL"
    assert merged["Hemoglobin"]["reference_low"] == 12.0 and "check" not in merged["Hemoglobin"]
    # A different value keeps the first reading and asks the patient to check.
    assert merged["ESR"]["value"] == 32.0 and "52" in merged["ESR"]["check"]
    # A row only one reader found is kept, with a warning.
    assert "Only one" in merged["Platelets"]["check"]


def test_reading_notice_warns_about_small_photos_and_empty_readings():
    def png(side):
        buffer = BytesIO()
        Image.new("RGB", (side, side), "white").save(buffer, format="PNG")
        return buffer.getvalue()

    row = [{"test_name": "Hemoglobin", "value": 12.0}]
    assert "small" in reading_notice(png(400), is_pdf=False, candidates=row)
    assert reading_notice(png(1400), is_pdf=False, candidates=row) is None
    assert "No test values" in reading_notice(b"%PDF", is_pdf=True, candidates=[])


def test_results_are_saved_under_the_standard_name(client):
    _, headers = _patient(client, "Synonym Patient")
    response = client.post("/api/auth/results", headers=headers, json={
        "test_name": "Hb", "value": 13.1, "unit": "g/dL", "test_date": "2026-03-01",
    })
    assert response.status_code == 200, response.text
    result = client.get("/api/auth/results", headers=headers).json()["results"][0]
    assert (result["test_name"], result["reported_name"]) == ("Hemoglobin", "Hb")


# --- reviewing a report: batch save and delete -----------------------------------------

def test_batch_save_and_report_deletion(client):
    patient_id, headers = _patient(client, "Batch Patient")
    report_id = _upload(client, patient_id, headers)
    batch = {
        "report_id": report_id,
        "results": [
            {"test_name": "SGPT", "reported_name": "SGPT (ALT)", "value": 30, "unit": "U/L",
             "test_date": "2026-04-01", "reference_low": 5, "reference_high": 40},
            {"test_name": "Haemoglobin", "value": 12.5, "unit": "g/dL", "test_date": "2026-04-01"},
        ],
    }
    response = client.post("/api/auth/results/batch", headers=headers, json=batch)
    assert response.status_code == 200, response.text
    assert len(response.json()["ids"]) == 2
    saved = client.get("/api/auth/results", headers=headers).json()["results"]
    assert {(r["test_name"], r["reported_name"], r["report_id"]) for r in saved} == {
        ("ALT", "SGPT (ALT)", report_id), ("Hemoglobin", "Haemoglobin", report_id),
    }

    # A bad row saves nothing at all.
    bad = {"report_id": report_id, "results": [
        {"test_name": "Urea", "value": 20, "unit": "mg/dL", "test_date": "2026-04-01"},
        {"test_name": "Urea", "value": 20, "unit": "mg/dL", "test_date": "2026-04-01",
         "reference_low": 50, "reference_high": 10},
    ]}
    assert client.post("/api/auth/results/batch", headers=headers, json=bad).status_code == 422
    assert len(client.get("/api/auth/results", headers=headers).json()["results"]) == 2

    # Another patient cannot attach values to this report, or delete it.
    other_id, other = _patient(client, "Batch Intruder")
    assert client.post("/api/auth/results/batch", headers=other, json=batch).status_code == 404
    assert client.delete(f"/api/patients/{other_id}/reports/{report_id}", headers=other).status_code == 404
    assert client.delete(f"/api/patients/{patient_id}/reports/{report_id}", headers=other).status_code == 403

    files_before = {p.name for p in settings.upload_dir.iterdir()}
    deleted = client.delete(f"/api/patients/{patient_id}/reports/{report_id}", headers=headers)
    assert deleted.status_code == 200, deleted.text
    assert deleted.json()["deleted_results"] == 2
    assert client.get("/api/auth/results", headers=headers).json()["results"] == []
    assert client.get(f"/api/patients/{patient_id}/reports", headers=headers).json()["reports"] == []
    assert len(files_before - {p.name for p in settings.upload_dir.iterdir()}) == 1


# --- terms ---------------------------------------------------------------------------

def test_terms_must_be_accepted_per_version(client):
    _, patient = _patient(client, "Terms Patient")
    status = client.get("/api/auth/terms", headers=patient).json()
    assert status["accepted"] is False and status["version"] == settings.terms_version

    stale = client.post("/api/auth/terms", headers=patient, json={"version": "0"})
    assert stale.status_code == 400
    accepted = client.post("/api/auth/terms", headers=patient, json={"version": settings.terms_version})
    assert accepted.status_code == 200 and accepted.json()["accepted"] is True
    # Agreeing again is harmless.
    assert client.post("/api/auth/terms", headers=patient, json={"version": settings.terms_version}).status_code == 200
    assert client.get("/api/auth/terms", headers=patient).json()["accepted"] is True

    assert client.get("/api/auth/terms").status_code == 401


# --- passwords and accounts ---------------------------------------------------------

def test_patient_changes_password_and_other_devices_are_logged_out(client):
    patient = client.post("/api/auth/register", json={"full_name": "Password Patient", "password": "firstpass1"}).json()["patient"]
    code = patient["patient_code"]

    def login(password):
        return client.post("/api/auth/login", json={"patient_code": code, "password": password})

    phone = {"Authorization": f"Bearer {login('firstpass1').json()['access_token']}"}
    laptop = {"Authorization": f"Bearer {login('firstpass1').json()['access_token']}"}

    wrong = client.put("/api/auth/password", headers=phone,
                       json={"current_password": "nope", "new_password": "secondpass2"})
    assert wrong.status_code == 400
    changed = client.put("/api/auth/password", headers=phone,
                         json={"current_password": "firstpass1", "new_password": "secondpass2"})
    assert changed.status_code == 200, changed.text
    assert client.get("/api/auth/me", headers=phone).status_code == 200
    assert client.get("/api/auth/me", headers=laptop).status_code == 401
    assert login("firstpass1").status_code == 401
    assert login("secondpass2").status_code == 200


def test_patient_deletes_account_and_everything_in_it(client):
    patient_id, headers = _patient(client, "Leaving Patient")
    report_id = _upload(client, patient_id, headers)
    client.post("/api/auth/results", headers=headers, json={
        "test_name": "Creatinine", "value": 1.0, "unit": "mg/dL", "test_date": "2026-02-01", "report_id": report_id,
    })
    client.post("/api/auth/terms", headers=headers, json={"version": settings.terms_version})
    files_before = {p.name for p in settings.upload_dir.iterdir()}

    assert client.post("/api/auth/delete-account", headers=headers,
                       json={"password": "patientpass1"}).status_code == 422  # must type DELETE
    assert client.post("/api/auth/delete-account", headers=headers,
                       json={"password": "wrong", "confirm": "DELETE"}).status_code == 400
    response = client.post("/api/auth/delete-account", headers=headers,
                           json={"password": "patientpass1", "confirm": "DELETE"})
    assert response.status_code == 200, response.text
    assert response.json()["files_removed"] == 1
    assert len(files_before - {p.name for p in settings.upload_dir.iterdir()}) == 1

    # The session and the account are gone.
    assert client.get("/api/auth/me", headers=headers).status_code == 401

    from sqlalchemy import func, select

    from app.db.session import SessionLocal
    from app.entities import DiagnosticResult, MedicalReport, Patient, TermsAcceptance

    with SessionLocal() as db:
        assert db.get(Patient, patient_id) is None
        for entity, column in ((DiagnosticResult, DiagnosticResult.patient_id),
                               (MedicalReport, MedicalReport.patient_id),
                               (TermsAcceptance, TermsAcceptance.account_id)):
            assert db.scalar(select(func.count()).select_from(entity).where(column == patient_id)) == 0


# --- protection ----------------------------------------------------------------------

def test_failed_logins_are_limited_but_correct_ones_never_count(client):
    failed_logins.reset()
    patient = client.post("/api/auth/register", json={"full_name": "Locked Patient", "password": "rightpass1"}).json()["patient"]
    code = patient["patient_code"]
    for _ in range(5):  # successful logins do not use up attempts
        assert client.post("/api/auth/login", json={"patient_code": code, "password": "rightpass1"}).status_code == 200
    for _ in range(settings.max_failed_logins):
        assert client.post("/api/auth/login", json={"patient_code": code, "password": "badpass"}).status_code == 401
    blocked = client.post("/api/auth/login", json={"patient_code": code, "password": "rightpass1"})
    assert blocked.status_code == 429
    # Other accounts are not affected.
    _patient(client, "Unaffected Patient")
    failed_logins.reset()
    assert client.post("/api/auth/login", json={"patient_code": code, "password": "rightpass1"}).status_code == 200


def test_rate_limiter_window():
    now = [0.0]
    limiter = RateLimiter(max_calls=2, per_seconds=60, clock=lambda: now[0])
    assert limiter.allow("a") and limiter.allow("a") and not limiter.allow("a")
    assert limiter.allow("b")
    now[0] = 61
    assert limiter.allow("a")


def test_security_headers_and_request_size(client):
    response = client.get("/api/health")
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["Cache-Control"] == "no-store"
    too_big = client.post(
        "/api/auth/login", content=b"{}",
        headers={"Content-Type": "application/json", "Content-Length": str(settings.max_upload_bytes + 10**6)},
    )
    assert too_big.status_code == 413


@pytest.fixture(autouse=True)
def _fresh_login_counters():
    failed_logins.reset()
    yield
    failed_logins.reset()
