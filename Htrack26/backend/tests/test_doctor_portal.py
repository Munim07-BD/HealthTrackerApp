"""Doctor accounts, patient-controlled sharing and the doctor portal."""

from app.cli import main as cli
from app.services.trend_analysis import FALLING, NOT_ENOUGH_DATA, RISING, STABLE, SUDDEN_CHANGE, analyze


def _doctor(client, email, name, specialty="Endocrinology", approve=True):
    response = client.post(
        "/api/doctor/auth/register",
        json={
            "full_name": name,
            "email": email,
            "specialty": specialty,
            "licence_number": "LIC-12345",
            "password": "doctorpass1",
        },
    )
    assert response.status_code == 201, response.text
    doctor = response.json()["doctor"]
    assert doctor["verification_status"] == "pending"
    if approve:
        assert cli(["approve-doctor", email]) == 0
    login = client.post("/api/doctor/auth/login", json={"email": email.upper(), "password": "doctorpass1"})
    assert login.status_code == 200, login.text
    assert login.json()["role"] == "doctor"
    return doctor["id"], {"Authorization": f"Bearer {login.json()['access_token']}"}


def _patient(client, name):
    patient = client.post("/api/auth/register", json={"full_name": name, "password": "patientpass1"}).json()["patient"]
    login = client.post("/api/auth/login", json={"patient_code": patient["patient_code"], "password": "patientpass1"})
    return patient["id"], {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_trend_rules():
    assert analyze([5.0]).label == NOT_ENOUGH_DATA
    assert analyze([92, 95, 99, 108]).label == RISING
    assert analyze([108, 99, 95, 92]).label == FALLING
    assert analyze([100, 101, 100, 101, 100]).label == STABLE
    assert analyze([100, 101, 100, 140, 100]).label == SUDDEN_CHANGE
    rules = {rule.rule: rule for rule in analyze([92, 95, 99, 108]).rules}
    assert rules["Consecutive rises"].fired and rules["Consecutive rises"].detail == "3 in a row"
    assert rules["Slope"].fired


def test_specialties_and_duplicate_email(client):
    assert "Nephrology" in client.get("/api/doctor/auth/specialties").json()["specialties"]
    _doctor(client, "dup@clinic.test", "Dr. Dup")
    response = client.post(
        "/api/doctor/auth/register",
        json={"full_name": "Dr. Dup", "email": "dup@clinic.test", "specialty": "Other",
              "licence_number": "LIC-1", "password": "doctorpass1"},
    )
    assert response.status_code == 409
    assert client.post("/api/doctor/auth/login", json={"email": "dup@clinic.test", "password": "wrong"}).status_code == 401


def test_pending_doctor_cannot_see_data(client):
    _, headers = _doctor(client, "pending@clinic.test", "Dr. Pending", approve=False)
    assert client.get("/api/doctor/auth/me", headers=headers).json()["doctor"]["verification_status"] == "pending"
    assert client.get("/api/doctor/patients", headers=headers).status_code == 403
    # Patients can't pick unverified doctors either.
    _, patient_headers = _patient(client, "Picky Patient")
    names = [d["full_name"] for d in client.get("/api/auth/doctors", headers=patient_headers).json()["doctors"]]
    assert "Dr. Pending" not in names


def test_sharing_and_doctor_portal(client):
    a_id, a = _doctor(client, "a@clinic.test", "Dr. A. Example")
    b_id, b = _doctor(client, "b@clinic.test", "Dr. B. Sample", specialty="Nephrology")
    c_id, c = _doctor(client, "c@clinic.test", "Dr. C. Test", specialty="General medicine")
    pid, patient = _patient(client, "Shared Patient")

    for day, value in (("2026-01-09", 92), ("2026-04-03", 95), ("2026-07-14", 99), ("2026-10-12", 108)):
        client.post("/api/auth/results", headers=patient,
                    json={"test_name": "Glucose", "value": value, "unit": "mg/dL", "test_date": day})
    client.post("/api/auth/results", headers=patient,
                json={"test_name": "Hemoglobin", "value": 13.8, "unit": "g/dL", "test_date": "2026-10-12"})

    # Nothing shared yet: the doctor sees no patients and can't open this one.
    assert client.get("/api/doctor/patients", headers=a).json()["patients"] == []
    assert client.get(f"/api/doctor/patients/{pid}", headers=a).status_code == 403

    # Patient can only share tests they actually have.
    bad = client.post("/api/auth/sharing", headers=patient,
                      json={"doctor_id": a_id, "test_names": ["Cholesterol"], "duration_days": 7})
    assert bad.status_code == 400
    shared = client.post("/api/auth/sharing", headers=patient,
                         json={"doctor_id": a_id, "test_names": ["Glucose"], "duration_days": 7})
    assert shared.status_code == 201, shared.text
    grant_id = shared.json()["grant"]["id"]

    # Doctor portal: list, overview, graph, note.
    cards = client.get("/api/doctor/patients", headers=a).json()["patients"]
    assert [card["patient"]["id"] for card in cards] == [pid]
    assert cards[0]["flag"] == "Trend"
    assert client.get("/api/doctor/patients", headers=a, params={"q": "nobody"}).json()["patients"] == []

    overview = client.get(f"/api/doctor/patients/{pid}", headers=a).json()
    assert [t["test_name"] for t in overview["tests"]] == ["Glucose"]
    assert overview["tests"][0]["trend"] == "rising" and overview["tests"][0]["latest"]["value"] == 108

    detail = client.get(f"/api/doctor/patients/{pid}/test", headers=a, params={"name": "Glucose"}).json()
    assert [r["value"] for r in detail["results"]] == [92, 95, 99, 108]
    assert client.get(f"/api/doctor/patients/{pid}/test", headers=a, params={"name": "Hemoglobin"}).status_code == 403
    assert client.post(f"/api/doctor/patients/{pid}/notes", headers=a,
                       json={"test_name": "Glucose", "note": "Recheck in 3 months"}).status_code == 201
    detail = client.get(f"/api/doctor/patients/{pid}/test", headers=a, params={"name": "Glucose"}).json()
    assert detail["notes"][0]["note"] == "Recheck in 3 months"
    # A doctor can delete their own note, and only their own.
    extra = client.post(f"/api/doctor/patients/{pid}/notes", headers=a,
                        json={"test_name": "Glucose", "note": "Typo note"}).json()["note"]["id"]
    assert client.delete(f"/api/doctor/notes/{extra}", headers=b).status_code == 404
    assert client.delete(f"/api/doctor/notes/{extra}", headers=a).status_code == 200
    assert client.delete(f"/api/doctor/notes/{extra}", headers=a).status_code == 404
    detail = client.get(f"/api/doctor/patients/{pid}/test", headers=a, params={"name": "Glucose"}).json()
    assert [n["note"] for n in detail["notes"]] == ["Recheck in 3 months"]
    # Notes are private to the doctor who wrote them, and the patient's data stays scoped.
    assert client.get(f"/api/doctor/patients/{pid}", headers=b).status_code == 403

    # Colleague: active straight away, same tests.
    colleagues = client.get("/api/doctor/colleagues", headers=a).json()["doctors"]
    assert a_id not in [d["id"] for d in colleagues]
    added = client.post(f"/api/doctor/patients/{pid}/colleagues", headers=a, json={"doctor_id": b_id})
    assert added.status_code == 201, added.text
    assert client.post(f"/api/doctor/patients/{pid}/colleagues", headers=a, json={"doctor_id": b_id}).status_code == 409
    assert client.get(f"/api/doctor/patients/{pid}", headers=b).json()["tests"][0]["test_name"] == "Glucose"
    assert [d["id"] for d in client.get(f"/api/doctor/patients/{pid}", headers=a).json()["care_team"]] == [b_id]

    # Referral: nothing shared until the patient approves.
    referral = client.post(f"/api/doctor/patients/{pid}/referrals", headers=a,
                           json={"doctor_id": c_id, "reason": "Kidney function review"})
    assert referral.status_code == 201, referral.text
    referral_id = referral.json()["grant"]["id"]
    assert client.get(f"/api/doctor/patients/{pid}", headers=c).status_code == 403
    sharing = client.get("/api/auth/sharing", headers=patient).json()
    assert [g["id"] for g in sharing["needs_approval"]] == [referral_id]
    assert sharing["available_tests"] == ["Glucose", "Hemoglobin"]
    assert client.post(f"/api/auth/sharing/{referral_id}/approve", headers=patient).status_code == 200
    assert client.get(f"/api/doctor/patients/{pid}", headers=c).status_code == 200
    assert client.get("/api/doctor/referrals", headers=a).json()["referrals"][0]["status"] == "active"

    # Revoking Dr. A also ends the colleague and the referral that came through them.
    assert client.post(f"/api/auth/sharing/{grant_id}/revoke", headers=patient).status_code == 200
    for headers in (a, b, c):
        assert client.get(f"/api/doctor/patients/{pid}", headers=headers).status_code == 403
    sharing = client.get("/api/auth/sharing", headers=patient).json()
    assert sharing["active"] == []
    assert {g["status"] for g in sharing["ended"]} == {"revoked", "ended"}

    # Every view and change is in the patient's access log.
    log = client.get("/api/auth/access-log", headers=patient).json()
    messages = " | ".join(entry["message"] for entry in log["entries"])
    assert "Dr. A. Example viewed your Glucose results." in messages
    assert "approved a referral to Dr. C. Test" in messages
    assert log["total_entries"] >= 8

    # A doctor token is not a patient token, and vice versa.
    assert client.get("/api/auth/me", headers=a).status_code == 401
    assert client.get("/api/doctor/auth/me", headers=patient).status_code == 401
    assert client.post("/api/doctor/auth/logout", headers=a).status_code == 200
    assert client.get("/api/doctor/patients", headers=a).status_code == 401
