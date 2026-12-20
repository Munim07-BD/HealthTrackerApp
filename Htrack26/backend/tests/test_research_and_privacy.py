"""Removed research features, notifications and encryption at rest."""

import shutil
from io import BytesIO

import pytest
from PIL import Image, ImageDraw, ImageFont

from app.core import file_crypto
from app.core.config import settings
from tests.test_doctor_portal import _doctor, _patient


def _result(client, headers, test_name, unit, value, day, **extra):
    body = {"test_name": test_name, "unit": unit, "value": value, "test_date": f"2026-0{day}-01", **extra}
    response = client.post("/api/auth/results", headers=headers, json=body)
    assert response.status_code == 200, response.text


def test_research_pages_are_gone(client, admin_headers):
    _, patient = _patient(client, "Former Research Patient")
    assert client.get("/api/auth/research-consent", headers=patient).status_code == 404
    assert client.put("/api/auth/research-consent", headers=patient, json={"consent": True}).status_code in (404, 405)
    for path in ("/api/admin/research/datasets", "/api/researcher/datasets"):
        assert client.get(path, headers=admin_headers).status_code == 404
    assert client.get("/api/admin/research/dataset", headers=admin_headers,
                      params={"test_name": "Glucose", "unit": "mg/dL"}).status_code == 404


def test_trend_alert_notification_says_possible_trend(client):
    _, headers = _patient(client, "Notified Patient")
    for day, value in enumerate([90, 96, 104], start=1):
        _result(client, headers, "Glucose", "mg/dL", value, day)

    notes = client.get("/api/auth/notifications", headers=headers).json()
    assert notes["unread"] >= 1
    alert = notes["notifications"][0]
    assert alert["kind"] == "trend_alert" and alert["link"] == "/trends"
    assert "possible rising trend" in alert["message"]
    assert "not a diagnosis" in alert["message"] and "consult a doctor" in alert["message"]
    assert "Endocrinology" in alert["message"]

    alerts = client.get("/api/auth/results", headers=headers).json()["alerts"]
    assert alerts[0]["title"] == "Possible trend in Glucose"
    assert client.post("/api/auth/notifications/read-all", headers=headers).status_code == 200
    assert client.get("/api/auth/notifications", headers=headers).json()["unread"] == 0


def test_identical_unread_trend_alert_is_not_repeated(client):
    _, headers = _patient(client, "Quiet Patient")
    for day, value in enumerate([90, 96, 104, 111, 119], start=1):
        _result(client, headers, "Glucose", "mg/dL", value, day)
    notes = client.get("/api/auth/notifications", headers=headers).json()
    assert notes["unread"] == 1

    # Once read, a new concerning result alerts again.
    client.post("/api/auth/notifications/read-all", headers=headers)
    _result(client, headers, "Glucose", "mg/dL", 128, 6)
    assert client.get("/api/auth/notifications", headers=headers).json()["unread"] == 1


def test_sharing_and_referrals_notify_doctors_and_patients(client):
    _, doctor = _doctor(client, "notify.doc@test.org", "Nia Notify")
    colleague_id, colleague = _doctor(client, "notify.col@test.org", "Cal Colleague", specialty="Cardiology")
    patient_id, headers = _patient(client, "Sharing Notified")
    _result(client, headers, "Glucose", "mg/dL", 95, 1)

    doctor_id = client.get("/api/doctor/auth/me", headers=doctor).json()["doctor"]["id"]
    assert client.post("/api/auth/sharing", headers=headers,
                       json={"doctor_id": doctor_id, "test_names": ["Glucose"], "duration_days": 7}).status_code == 201
    shared = client.get("/api/doctor/notifications", headers=doctor).json()["notifications"][0]
    assert shared["kind"] == "shared" and shared["link"] == f"/doctor/patients/{patient_id}"

    referral = client.post(f"/api/doctor/patients/{patient_id}/referrals", headers=doctor,
                           json={"doctor_id": colleague_id, "reason": "Second opinion"})
    assert referral.status_code in (200, 201), referral.text
    asked = client.get("/api/auth/notifications", headers=headers).json()["notifications"][0]
    assert asked["kind"] == "referral" and "Nothing is shared until you approve" in asked["message"]

    grant_id = referral.json()["grant"]["id"]
    assert client.post(f"/api/auth/sharing/{grant_id}/approve", headers=headers).status_code == 200
    assert client.get("/api/doctor/notifications", headers=colleague).json()["notifications"][0]["title"] == "Referral approved"


def test_report_files_are_encrypted_at_rest(client):
    patient_id, headers = _patient(client, "Encrypted Files")
    pdf = b"%PDF-1.4\n% private lab report\n%%EOF"
    upload = client.post(f"/api/patients/{patient_id}/reports", headers=headers,
                         files={"file": ("lab.pdf", pdf, "application/pdf")})
    assert upload.status_code == 200, upload.text
    report = upload.json()["report"]

    stored = (settings.upload_dir / report["stored_filename"]).read_bytes() if "stored_filename" in report else None
    if stored is None:
        stored = max(settings.upload_dir.glob("*.pdf"), key=lambda p: p.stat().st_mtime).read_bytes()
    assert file_crypto.is_encrypted(stored) and b"private lab report" not in stored

    view = client.get(f"/api/patients/{patient_id}/reports/{report['id']}/view", headers=headers)
    assert view.status_code == 200 and view.content == pdf

    # Files saved before encryption existed are encrypted in place and still open.
    legacy = settings.upload_dir / "legacy-plain.pdf"
    legacy.write_bytes(pdf)
    assert file_crypto.encrypt_existing_files() >= 1
    assert file_crypto.is_encrypted(legacy.read_bytes())
    assert file_crypto.read_file(legacy) == pdf


@pytest.mark.skipif(shutil.which("tesseract") is not None, reason="Checks the offline engine used without Tesseract")
def test_photo_ocr_works_offline_without_tesseract(client):
    pytest.importorskip("rapidocr_onnxruntime")
    patient_id, headers = _patient(client, "Offline OCR")
    image = Image.new("RGB", (1200, 280), "white")
    try:
        font = ImageFont.truetype("arial.ttf", 48)
    except OSError:
        font = ImageFont.truetype("DejaVuSans.ttf", 48)
    ImageDraw.Draw(image).text((48, 85), "Glucose 108 mg/dL 70-99", font=font, fill="black")
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    upload = client.post(f"/api/patients/{patient_id}/reports", headers=headers,
                         files={"file": ("photo.png", buffer.getvalue(), "image/png")})
    report_id = upload.json()["report"]["id"]

    extraction = client.get(f"/api/auth/reports/{report_id}/extract", headers=headers)
    assert extraction.status_code == 200, extraction.text
    candidate = extraction.json()["candidates"][0]
    assert (candidate["test_name"], candidate["value"], candidate["unit"].lower()) == ("Glucose", 108, "mg/dl")
    assert (candidate["reference_low"], candidate["reference_high"]) == (70, 99)
