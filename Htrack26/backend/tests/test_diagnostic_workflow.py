from datetime import timedelta
from io import BytesIO
import shutil

import pytest
from PIL import Image, ImageDraw, ImageFont
from sqlalchemy import select

from app.core.security import utc_now
from app.db.session import SessionLocal
from app.entities import AccessGrant
from tests.test_doctor_portal import _doctor, _patient


@pytest.mark.parametrize(("file_type", "extension"), [("image/png", "png"), ("application/pdf", "pdf")])
def test_report_ocr_reads_image_without_saving_results(client, file_type, extension):
    if not shutil.which("tesseract") or (extension == "pdf" and not shutil.which("pdftoppm")):
        pytest.skip("OCR tools are installed by the backend Docker image")

    patient_id, headers = _patient(client, "OCR Patient " + extension)
    image = Image.new("RGB", (1200, 280), "white")
    font = ImageFont.truetype("DejaVuSans.ttf", 48)
    ImageDraw.Draw(image).text((48, 85), "Glucose 108 mg/dL 70-99", font=font, fill="black")
    report = BytesIO()
    image.save(report, format=extension.upper())
    upload = client.post(
        f"/api/patients/{patient_id}/reports",
        headers=headers,
        files={"file": (f"lab.{extension}", report.getvalue(), file_type)},
    )
    assert upload.status_code == 200, upload.text
    report_id = upload.json()["report"]["id"]

    extraction = client.get(f"/api/auth/reports/{report_id}/extract", headers=headers)
    assert extraction.status_code == 200, extraction.text
    candidate = extraction.json()["candidates"][0]
    assert (candidate["test_name"], candidate["value"]) == ("Glucose", 108)
    assert (candidate["reference_low"], candidate["reference_high"]) == (70, 99)
    assert client.get("/api/auth/results", headers=headers).json()["results"] == []

    _, other = _patient(client, "Different Patient " + extension)
    assert client.get(f"/api/auth/reports/{report_id}/extract", headers=other).status_code == 404


def test_saved_results_alert_and_suggest_verified_doctors_until_share_expires(client):
    doctor_id, doctor = _doctor(client, "alert-verified@clinic.test", "Dr. Alert Verified")
    hidden_id, _ = _doctor(client, "alert-hidden@clinic.test", "Dr. Alert Pending", approve=False)
    patient_id, patient = _patient(client, "Alert Patient")

    for day, value in enumerate((80, 90, 135), start=1):
        confirmed = client.post("/api/auth/results", headers=patient, json={
            "test_name": "Glucose", "value": value, "unit": "mg/dL",
            "test_date": f"2026-01-0{day}", "reference_low": 70, "reference_high": 100,
        })
        assert confirmed.status_code == 200, confirmed.text

    alert = client.get("/api/auth/results", headers=patient).json()["alerts"][0]
    assert alert["specialty"] == "Endocrinology"
    assert doctor_id in {d["id"] for d in alert["doctors"]}
    assert hidden_id not in {d["id"] for d in alert["doctors"]}
    assert {rule["rule"] for rule in alert["rules"]} == {
        "Consecutive rises", "Slope", "Sudden jump", "Lab reference range",
    }
    assert client.get(f"/api/doctor/patients/{patient_id}", headers=doctor).status_code == 403
    share = client.post("/api/auth/sharing", headers=patient, json={
        "doctor_id": doctor_id, "test_names": ["Glucose"], "duration_days": 1,
    })
    assert share.status_code == 201, share.text
    assert client.get(f"/api/doctor/patients/{patient_id}", headers=doctor).status_code == 200
    with SessionLocal() as db:
        grant = db.scalar(select(AccessGrant).where(AccessGrant.id == share.json()["grant"]["id"]))
        grant.expires_at = utc_now() - timedelta(seconds=1)
        db.commit()
    assert client.get(f"/api/doctor/patients/{patient_id}", headers=doctor).status_code == 403


def test_delete_one_trend_keeps_other_tests_and_patients(client):
    patient_id, headers = _patient(client, "Trend Delete Patient")
    _, other_headers = _patient(client, "Trend Delete Other")
    for owner, test_name, unit, value in [
        (headers, "Glucose", "mg/dL", 91), (headers, "Glucose", "mg/dL", 99),
        (headers, "Glucose", "mmol/L", 5.4), (headers, "Creatinine", "mg/dL", 0.9),
        (other_headers, "Glucose", "mg/dL", 95),
    ]:
        body = {"test_name": test_name, "unit": unit, "value": value, "test_date": "2026-11-01"}
        assert client.post("/api/auth/results", headers=owner, json=body).status_code == 200

    series = {"test_name": "Glucose", "unit": "mg/dL"}
    response = client.delete("/api/auth/results", headers=headers, params=series)
    assert response.status_code == 200, response.text
    assert response.json()["deleted"] == 2

    left = client.get("/api/auth/results", headers=headers).json()["results"]
    assert sorted((r["test_name"], r["unit"]) for r in left) == [("Creatinine", "mg/dL"), ("Glucose", "mmol/L")]
    assert len(client.get("/api/auth/results", headers=other_headers).json()["results"]) == 1
    assert client.delete("/api/auth/results", headers=headers, params=series).status_code == 404
    assert client.delete("/api/auth/results", params=series).status_code == 401
