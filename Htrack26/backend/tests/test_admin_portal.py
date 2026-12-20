"""Admin portal: admin accounts, doctor verification, prescription access hours, patients."""

from datetime import datetime, timezone
from io import BytesIO

import pytest
from PIL import Image

from app.cli import main as cli
from app.services.access_hours import describe, normalize_windows, open_state

ALL_WEEK = [{"day": d, "start": "00:00", "end": "24:00"} for d in range(7)]


def _bearer(response) -> dict:
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def _register_doctor(client, email, name="Dr. Review Me", specialty="Cardiology") -> int:
    response = client.post(
        "/api/doctor/auth/register",
        json={"full_name": name, "email": email, "specialty": specialty,
              "licence_number": "LIC-777", "password": "doctorpass1"},
    )
    assert response.status_code == 201, response.text
    return response.json()["doctor"]["id"]


def _doctor_login(client, email, password="doctorpass1"):
    return client.post("/api/doctor/auth/login", json={"email": email, "password": password})


def _patient(client, name):
    patient = client.post("/api/auth/register", json={"full_name": name, "password": "patientpass1"}).json()["patient"]
    login = client.post("/api/auth/login", json={"patient_code": patient["patient_code"], "password": "patientpass1"})
    return patient, _bearer(login)


def _closed_today_windows() -> list[dict]:
    """A UTC window on a weekday three days away, so it is never open during the test."""
    day = (datetime.now(timezone.utc).weekday() + 3) % 7
    return [{"day": day, "start": "09:00", "end": "10:00"}]


# --- pure access-hours logic ------------------------------------------------------

def test_access_hours_rules():
    weekdays = [{"day": d, "start": "09:00", "end": "17:00"} for d in range(5)]
    assert describe(weekdays) == "Mon–Fri 09:00–17:00"
    assert describe(ALL_WEEK) == "Every day, all day"
    assert describe([]) == "No hours set"

    monday_10_dhaka = datetime(2026, 11, 30, 4, 0, tzinfo=timezone.utc)  # 10:00 in Dhaka (UTC+6)
    state = open_state(weekdays, "Asia/Dhaka", monday_10_dhaka)
    assert state.open_now and state.closes_at.hour == 17

    monday_18_dhaka = datetime(2026, 11, 30, 12, 0, tzinfo=timezone.utc)
    state = open_state(weekdays, "Asia/Dhaka", monday_18_dhaka)
    assert not state.open_now and (state.opens_at.day, state.opens_at.hour) == (1, 9)

    # Same instant, different time zone: 04:00 UTC is before London opening hours.
    assert not open_state(weekdays, "Europe/London", monday_10_dhaka).open_now
    # Turned off means closed, whatever the windows say.
    assert not open_state(ALL_WEEK, "UTC", monday_10_dhaka, enabled=False).open_now
    # Back-to-back windows across midnight are one opening; 24/7 never closes.
    overnight = [{"day": 0, "start": "22:00", "end": "24:00"}, {"day": 1, "start": "00:00", "end": "06:00"}]
    state = open_state(overnight, "UTC", datetime(2026, 11, 30, 23, 0, tzinfo=timezone.utc))
    assert state.open_now and (state.closes_at.day, state.closes_at.hour) == (1, 6)
    assert open_state(ALL_WEEK, "UTC", monday_10_dhaka).closes_at is None

    for bad in (
        [{"day": 0, "start": "10:00", "end": "09:00"}],
        [{"day": 0, "start": "09:00", "end": "12:00"}, {"day": 0, "start": "11:00", "end": "13:00"}],
        [{"day": 0, "start": "9am", "end": "10:00"}],
    ):
        with pytest.raises(ValueError):
            normalize_windows(bad)


# --- admin accounts -------------------------------------------------------------

def test_admin_login_and_role_separation(client, admin_headers):
    assert client.post("/api/admin/auth/login", json={"email": "root@htrack26.test", "password": "nope"}).status_code == 401
    me = client.get("/api/admin/auth/me", headers=admin_headers).json()["admin"]
    assert me["email"] == "root@htrack26.test" and me["full_name"] == "Root Admin"

    # Admin routes refuse missing, patient and doctor tokens; admin tokens don't work elsewhere.
    _, patient_headers = _patient(client, "Role Patient")
    _register_doctor(client, "role-doc@clinic.test")
    doctor_headers = _bearer(_doctor_login(client, "role-doc@clinic.test"))
    for headers in ({}, patient_headers, doctor_headers):
        assert client.get("/api/admin/dashboard", headers=headers).status_code == 401
        assert client.get("/api/patients", headers=headers).status_code == 401
    assert client.get("/api/auth/me", headers=admin_headers).status_code == 401
    assert client.get("/api/doctor/auth/me", headers=admin_headers).status_code == 401

    # Restarting the app must not create a second admin or reset the password.
    from app.db.session import init_db
    init_db()
    assert [a["email"] for a in client.get("/api/admin/admins", headers=admin_headers).json()["admins"]].count(
        "root@htrack26.test") == 1


def test_self_registration_creates_only_the_first_admin(client, tmp_path, monkeypatch):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    from app.db.session import get_db
    from app.entities import Admin

    engine = create_engine(f"sqlite:///{(tmp_path / 'registration.db').as_posix()}")
    Admin.metadata.create_all(engine)

    def isolated_db():
        with Session(engine) as db:
            yield db

    monkeypatch.setitem(client.app.dependency_overrides, get_db, isolated_db)
    payload = {
        "full_name": "Registration Test",
        "email": "registration@htrack26.test",
        "password": "test-password",
    }
    path = "/api/admin/auth/register"
    first = client.post(path, json=payload)
    assert first.status_code == 201 and first.json()["pending"] is False
    # Later sign-ups are queued for the first admin's approval and cannot log in yet.
    second = client.post(path, json={**payload, "email": "second@htrack26.test"})
    assert second.status_code == 201 and second.json()["pending"] is True
    login = {key: payload[key] for key in ("email", "password")}
    assert client.post("/api/admin/auth/login", json=login).status_code == 200
    pending_login = {**login, "email": "second@htrack26.test"}
    assert client.post("/api/admin/auth/login", json=pending_login).status_code == 403


def test_manage_admin_accounts(client, admin_headers):
    response = client.post("/api/admin/admins", headers=admin_headers,
                           json={"full_name": "Second Admin", "email": "Second@Htrack26.test", "password": "secondpass1"})
    assert response.status_code == 201, response.text
    second_id = response.json()["admin"]["id"]
    assert client.post("/api/admin/admins", headers=admin_headers,
                       json={"full_name": "Dup", "email": "second@htrack26.test", "password": "secondpass1"}).status_code == 409
    assert client.post("/api/admin/admins", headers=admin_headers,
                       json={"full_name": "Short", "email": "short@htrack26.test", "password": "short"}).status_code == 422

    admins = client.get("/api/admin/admins", headers=admin_headers).json()["admins"]
    me = next(a for a in admins if a["is_you"])
    assert me["email"] == "root@htrack26.test"
    assert client.post(f"/api/admin/admins/{me['id']}/deactivate", headers=admin_headers).status_code == 400

    second = _bearer(client.post("/api/admin/auth/login", json={"email": "second@htrack26.test", "password": "secondpass1"}))
    second_other_device = _bearer(
        client.post("/api/admin/auth/login", json={"email": "second@htrack26.test", "password": "secondpass1"})
    )

    # Password change: needs the current password, keeps this device, logs out the others.
    bad = client.put("/api/admin/auth/password", headers=second,
                     json={"current_password": "wrong", "new_password": "brandnew123"})
    assert bad.status_code == 400
    assert client.put("/api/admin/auth/password", headers=second,
                      json={"current_password": "secondpass1", "new_password": "brandnew123"}).status_code == 200
    assert client.get("/api/admin/auth/me", headers=second).status_code == 200
    assert client.get("/api/admin/auth/me", headers=second_other_device).status_code == 401
    assert client.post("/api/admin/auth/login",
                       json={"email": "second@htrack26.test", "password": "secondpass1"}).status_code == 401

    # Deactivating logs them out and blocks login; reactivating restores it.
    assert client.post(f"/api/admin/admins/{second_id}/deactivate", headers=admin_headers).status_code == 200
    assert client.get("/api/admin/auth/me", headers=second).status_code == 401
    assert client.post("/api/admin/auth/login",
                       json={"email": "second@htrack26.test", "password": "brandnew123"}).status_code == 403
    assert client.post(f"/api/admin/admins/{second_id}/reactivate", headers=admin_headers).status_code == 200
    assert client.post("/api/admin/auth/login",
                       json={"email": "second@htrack26.test", "password": "brandnew123"}).status_code == 200


def test_cli_admin_commands(client):
    assert cli(["create-admin", "cli@htrack26.test", "--name", "CLI Admin", "--password", "clipass123"]) == 0
    assert cli(["create-admin", "cli@htrack26.test", "--password", "clipass123"]) == 1
    assert cli(["create-admin", "bad-email", "--password", "clipass123"]) == 1
    assert client.post("/api/admin/auth/login", json={"email": "cli@htrack26.test", "password": "clipass123"}).status_code == 200
    assert cli(["set-admin-password", "cli@htrack26.test", "--password", "newclipass1"]) == 0
    assert client.post("/api/admin/auth/login", json={"email": "cli@htrack26.test", "password": "newclipass1"}).status_code == 200
    assert cli(["list-admins"]) == 0


# --- doctor verification ------------------------------------------------------------

def test_doctor_verification_flow(client, admin_headers):
    doctor_id = _register_doctor(client, "review@clinic.test", "Dr. Review Me")
    doctor_headers = _bearer(_doctor_login(client, "review@clinic.test"))

    pending = client.get("/api/admin/doctors", headers=admin_headers, params={"status": "pending"}).json()
    assert doctor_id in [d["id"] for d in pending["doctors"]]
    assert pending["counts"]["pending"] >= 1
    found = client.get("/api/admin/doctors", headers=admin_headers, params={"q": "LIC-777"}).json()["doctors"]
    assert doctor_id in [d["id"] for d in found]
    assert client.get("/api/admin/doctors", headers=admin_headers, params={"status": "bogus"}).status_code == 422
    dashboard = client.get("/api/admin/dashboard", headers=admin_headers).json()
    assert doctor_id in [d["id"] for d in dashboard["pending_doctors"]]

    # Reject needs a reason, which the doctor then sees.
    assert client.post(f"/api/admin/doctors/{doctor_id}/reject", headers=admin_headers, json={}).status_code == 422
    rejected = client.post(f"/api/admin/doctors/{doctor_id}/reject", headers=admin_headers,
                           json={"note": "Licence number not found in the register"})
    assert rejected.status_code == 200 and rejected.json()["doctor"]["account_status"] == "rejected"
    me = client.get("/api/doctor/auth/me", headers=doctor_headers).json()["doctor"]
    assert me["verification_status"] == "rejected"
    assert me["verification_note"] == "Licence number not found in the register"
    assert client.get("/api/doctor/patients", headers=doctor_headers).status_code == 403

    # Back to pending, then approve (approving twice is refused).
    assert client.post(f"/api/admin/doctors/{doctor_id}/reopen", headers=admin_headers).json()["doctor"][
        "verification_status"] == "pending"
    approved = client.post(f"/api/admin/doctors/{doctor_id}/approve", headers=admin_headers)
    assert approved.status_code == 200, approved.text
    assert approved.json()["doctor"]["verified_at"] is not None
    assert client.post(f"/api/admin/doctors/{doctor_id}/approve", headers=admin_headers).status_code == 400
    assert client.get("/api/doctor/patients", headers=doctor_headers).status_code == 200

    # Suspension logs the doctor out and blocks login with the reason; reactivation restores it.
    suspended = client.post(f"/api/admin/doctors/{doctor_id}/suspend", headers=admin_headers,
                            json={"note": "Under investigation"})
    assert suspended.json()["doctor"]["account_status"] == "suspended"
    assert client.get("/api/doctor/auth/me", headers=doctor_headers).status_code == 401
    blocked = _doctor_login(client, "review@clinic.test")
    assert blocked.status_code == 403 and "Under investigation" in blocked.json()["detail"]
    assert _doctor_login(client, "review@clinic.test", "wrong-password").status_code == 401
    suspended_list = client.get("/api/admin/doctors", headers=admin_headers, params={"status": "suspended"}).json()
    assert doctor_id in [d["id"] for d in suspended_list["doctors"]]
    assert client.post(f"/api/admin/doctors/{doctor_id}/reactivate", headers=admin_headers).status_code == 200
    assert _doctor_login(client, "review@clinic.test").status_code == 200

    detail = client.get(f"/api/admin/doctors/{doctor_id}", headers=admin_headers).json()
    assert "activity" not in detail
    assert detail["stats"] == {"active_patients": 0, "notes_written": 0, "referrals_sent": 0}
    assert client.get("/api/admin/doctors/999999", headers=admin_headers).status_code == 404

    # The separate Activity Log page was removed.
    assert client.get("/api/admin/activity", headers=admin_headers).status_code == 404


# --- prescription access hours --------------------------------------------------------

def test_prescription_access_hours(client, admin_headers):
    doctor_id = _register_doctor(client, "hours@clinic.test", "Dr. Hours")
    assert client.post(f"/api/admin/doctors/{doctor_id}/approve", headers=admin_headers).status_code == 200
    doctor = _bearer(_doctor_login(client, "hours@clinic.test"))

    patient, patient_headers = _patient(client, "Prescription Patient")
    pid = patient["id"]
    consultation = client.post("/api/consultations", json={
        "patient_id": pid, "doctor_name": "Dr. Who", "consultation_date": "2026-11-01", "reason": "Checkup"})
    client.post("/api/prescriptions", json={
        "patient_id": pid, "consultation_id": consultation.json()["consultation"]["id"],
        "doctor_name": "Dr. Who", "prescription_details": "Metformin 500mg twice daily", "prescribed_date": "2026-11-02"})
    other, _ = _patient(client, "Unshared Patient")

    # Without a patient grant there is nothing to see, whatever the hours.
    assert client.get(f"/api/doctor/patients/{pid}/prescriptions", headers=doctor).status_code == 403
    client.post("/api/auth/results", headers=patient_headers,
                json={"test_name": "Glucose", "value": 101, "unit": "mg/dL", "test_date": "2026-11-01"})
    assert client.post("/api/auth/sharing", headers=patient_headers,
                       json={"doctor_id": doctor_id, "test_names": ["Glucose"], "duration_days": 7}).status_code == 201

    # 1) No hours anywhere: closed.
    access = client.get("/api/doctor/prescription-access", headers=doctor).json()["prescription_access"]
    assert access["source"] == "none" and access["open_now"] is False
    closed = client.get(f"/api/doctor/patients/{pid}/prescriptions", headers=doctor)
    assert closed.status_code == 403 and "not set" in closed.json()["detail"]

    # Bad schedules are refused.
    url = f"/api/admin/doctors/{doctor_id}/prescription-access"
    for bad in (
        {"timezone": "Mars/Base", "windows": ALL_WEEK},
        {"timezone": "UTC", "windows": []},
        {"timezone": "UTC", "windows": [{"day": 0, "start": "12:00", "end": "11:00"}]},
        {"timezone": "UTC", "windows": [{"day": 7, "start": "09:00", "end": "10:00"}]},
    ):
        assert client.put(url, headers=admin_headers, json=bad).status_code == 422, bad
    zones = client.get("/api/admin/timezones", headers=admin_headers).json()
    assert "Asia/Dhaka" in zones["timezones"] and zones["default"] == "Asia/Dhaka"

    # 2) Default hours that are closed right now.
    saved = client.put("/api/admin/prescription-access/default", headers=admin_headers,
                       json={"timezone": "UTC", "windows": _closed_today_windows()})
    assert saved.status_code == 200, saved.text
    access = client.get("/api/doctor/prescription-access", headers=doctor).json()["prescription_access"]
    assert access["source"] == "default" and not access["open_now"] and access["opens_at"]
    closed = client.get(f"/api/doctor/patients/{pid}/prescriptions", headers=doctor)
    assert closed.status_code == 403 and "09:00–10:00" in closed.json()["detail"]

    # 3) This doctor's own hours, open around the clock: prescriptions are visible and logged.
    saved = client.put(url, headers=admin_headers, json={"enabled": True, "timezone": "Asia/Dhaka", "windows": ALL_WEEK})
    assert saved.status_code == 200 and saved.json()["prescription_access"]["source"] == "custom"
    opened = client.get(f"/api/doctor/patients/{pid}/prescriptions", headers=doctor)
    assert opened.status_code == 200, opened.text
    body = opened.json()
    assert body["total_prescriptions"] == 1
    assert body["prescriptions"][0]["prescription_details"] == "Metformin 500mg twice daily"
    assert body["prescription_access"]["open_now"] is True
    overview = client.get(f"/api/doctor/patients/{pid}", headers=doctor).json()
    assert overview["prescription_access"]["summary"] == "Prescriptions only: Every day, all day (Asia/Dhaka)"
    log = client.get("/api/auth/access-log", headers=patient_headers).json()["entries"]
    assert any(entry["message"] == "Dr. Hours viewed your prescriptions." for entry in log)
    # Still only for patients who shared with this doctor.
    assert client.get(f"/api/doctor/patients/{other['id']}/prescriptions", headers=doctor).status_code == 403

    # The admin sees it on the overview and dashboard.
    overview = client.get("/api/admin/prescription-access", headers=admin_headers).json()
    row = next(d for d in overview["doctors"] if d["id"] == doctor_id)
    assert row["prescription_access"]["open_now"] is True
    assert client.get("/api/admin/dashboard", headers=admin_headers).json()["prescription_access"]["doctors_open_now"] >= 1

    # 4) Turned off for this doctor: closed even though the hours cover now.
    client.put(url, headers=admin_headers, json={"enabled": False, "timezone": "UTC", "windows": ALL_WEEK})
    closed = client.get(f"/api/doctor/patients/{pid}/prescriptions", headers=doctor)
    assert closed.status_code == 403 and "not given your account access" in closed.json()["detail"]

    # 5) Back to the default (closed now), and the default can't be "cleared" twice.
    assert client.delete(url, headers=admin_headers).json()["prescription_access"]["source"] == "default"
    assert client.delete(url, headers=admin_headers).status_code == 400
    assert client.get(f"/api/doctor/patients/{pid}/prescriptions", headers=doctor).status_code == 403

    # 6) Patient ends sharing: no prescriptions even when hours are open.
    client.put(url, headers=admin_headers, json={"timezone": "UTC", "windows": ALL_WEEK})
    grant_id = client.get("/api/auth/sharing", headers=patient_headers).json()["active"][0]["id"]
    client.post(f"/api/auth/sharing/{grant_id}/revoke", headers=patient_headers)
    assert client.get(f"/api/doctor/patients/{pid}/prescriptions", headers=doctor).status_code == 403

    assert client.delete("/api/admin/prescription-access/default", headers=admin_headers).status_code == 200
    assert client.delete("/api/admin/prescription-access/default", headers=admin_headers).status_code == 400


def test_admin_gives_medical_report_access(client, admin_headers):
    doctor_id = _register_doctor(client, "reports@clinic.test", "Dr. Reports")
    assert client.post(f"/api/admin/doctors/{doctor_id}/approve", headers=admin_headers).status_code == 200
    doctor = _bearer(_doctor_login(client, "reports@clinic.test"))
    patient, patient_headers = _patient(client, "Report Patient")
    pid = patient["id"]
    png = BytesIO()
    Image.new("RGB", (40, 40), "white").save(png, format="PNG")
    uploaded = client.post(f"/api/patients/{pid}/reports", headers=patient_headers,
                           files={"file": ("cbc.png", png.getvalue(), "image/png")})
    assert uploaded.status_code == 200, uploaded.text
    report_id = uploaded.json()["report"]["id"]
    client.post("/api/auth/results", headers=patient_headers,
                json={"test_name": "Glucose", "value": 101, "unit": "mg/dL", "test_date": "2026-11-01"})
    assert client.post("/api/auth/sharing", headers=patient_headers,
                       json={"doctor_id": doctor_id, "test_names": ["Glucose"], "duration_days": 7}).status_code == 201
    url = f"/api/admin/doctors/{doctor_id}/prescription-access"
    reports_url = f"/api/doctor/patients/{pid}/reports"

    # Old-style schedule (prescriptions only): reports stay closed.
    client.put(url, headers=admin_headers, json={"timezone": "UTC", "windows": ALL_WEEK})
    closed = client.get(reports_url, headers=doctor)
    assert closed.status_code == 403 and "medical reports" in closed.json()["detail"]
    assert client.get(f"/api/doctor/patients/{pid}/prescriptions", headers=doctor).status_code == 200

    # Both: reports listed and the file opens; both views are logged for the patient.
    saved = client.put(url, headers=admin_headers,
                       json={"prescriptions": True, "reports": True, "timezone": "UTC", "windows": ALL_WEEK})
    access = saved.json()["prescription_access"]
    assert (access["prescriptions"], access["reports"]) == (True, True)
    assert access["summary"].startswith("Prescriptions and reports:")
    listed = client.get(reports_url, headers=doctor)
    assert listed.status_code == 200, listed.text
    assert [r["original_filename"] for r in listed.json()["reports"]] == ["cbc.png"]
    assert listed.json()["report_access"]["open_now"] is True
    file = client.get(f"{reports_url}/{report_id}/view", headers=doctor)
    assert file.status_code == 200 and file.headers["content-type"] == "image/png"
    assert file.content == png.getvalue()
    log = [e["message"] for e in client.get("/api/auth/access-log", headers=patient_headers).json()["entries"]]
    assert "Dr. Reports opened your report cbc.png." in log
    mine = client.get("/api/doctor/prescription-access", headers=doctor).json()["prescription_access"]
    assert mine["open_now"] is True and mine["report_access"]["open_now"] is True

    # Reports only: prescriptions close.
    client.put(url, headers=admin_headers,
               json={"prescriptions": False, "reports": True, "timezone": "UTC", "windows": ALL_WEEK})
    assert client.get(reports_url, headers=doctor).status_code == 200
    assert client.get(f"/api/doctor/patients/{pid}/prescriptions", headers=doctor).status_code == 403

    # Neither needs no hours, and everything is closed.
    off = client.put(url, headers=admin_headers, json={"prescriptions": False, "reports": False, "timezone": "UTC"})
    assert off.status_code == 200 and off.json()["prescription_access"]["enabled"] is False
    assert client.get(reports_url, headers=doctor).status_code == 403
    # Hours that are closed right now keep reports closed too.
    client.put(url, headers=admin_headers,
               json={"reports": True, "timezone": "UTC", "windows": _closed_today_windows()})
    assert client.get(f"{reports_url}/{report_id}/view", headers=doctor).status_code == 403

    # Only reports of patients who shared with this doctor, and only while they do.
    client.put(url, headers=admin_headers, json={"reports": True, "timezone": "UTC", "windows": ALL_WEEK})
    other, other_headers = _patient(client, "Not Shared")
    assert client.get(f"/api/doctor/patients/{other['id']}/reports", headers=doctor).status_code == 403
    grant_id = client.get("/api/auth/sharing", headers=patient_headers).json()["active"][0]["id"]
    client.post(f"/api/auth/sharing/{grant_id}/revoke", headers=patient_headers)
    assert client.get(f"{reports_url}/{report_id}/view", headers=doctor).status_code == 403


# --- patients -------------------------------------------------------------------------

def test_patient_management(client, admin_headers):
    patient, patient_headers = _patient(client, "Managed Patient")
    pid = patient["id"]

    page = client.get("/api/admin/patients", headers=admin_headers, params={"q": patient["patient_code"]}).json()
    assert [p["id"] for p in page["patients"]] == [pid]
    assert page["counts"]["all"] >= 1

    detail = client.get(f"/api/admin/patients/{pid}", headers=admin_headers).json()
    assert detail["record_counts"] == {"reports": 0, "consultations": 0, "prescriptions": 0, "test_results": 0}
    assert detail["doctors_with_access"] == []

    assert client.post(f"/api/admin/patients/{pid}/deactivate", headers=admin_headers,
                       json={"note": "Duplicate account"}).status_code == 200
    assert client.post(f"/api/admin/patients/{pid}/deactivate", headers=admin_headers).status_code == 400
    assert client.get("/api/auth/me", headers=patient_headers).status_code == 401
    login = client.post("/api/auth/login", json={"patient_code": patient["patient_code"], "password": "patientpass1"})
    assert login.status_code == 403 and "deactivated" in login.json()["detail"]
    inactive = client.get("/api/admin/patients", headers=admin_headers, params={"status": "inactive"}).json()
    assert pid in [p["id"] for p in inactive["patients"]]

    assert client.post(f"/api/admin/patients/{pid}/reactivate", headers=admin_headers).status_code == 200
    login = client.post("/api/auth/login", json={"patient_code": patient["patient_code"], "password": "patientpass1"})
    assert login.status_code == 200
    assert "activity" not in client.get(f"/api/admin/patients/{pid}", headers=admin_headers).json()


def test_admin_permanently_deletes_doctor_and_patient_accounts(client, admin_headers):
    a_id = _register_doctor(client, "delete-a@clinic.test", "Dr. Gone Soon", specialty="Endocrinology")
    b_id = _register_doctor(client, "delete-b@clinic.test", "Dr. Stays Here", specialty="Nephrology")
    for doctor_id in (a_id, b_id):
        assert client.post(f"/api/admin/doctors/{doctor_id}/approve", headers=admin_headers).status_code == 200
    a = _bearer(_doctor_login(client, "delete-a@clinic.test"))
    b = _bearer(_doctor_login(client, "delete-b@clinic.test"))
    patient, patient_headers = _patient(client, "Patient To Delete")
    pid = patient["id"]
    client.post("/api/auth/results", headers=patient_headers,
                json={"test_name": "Glucose", "value": 101, "unit": "mg/dL", "test_date": "2026-11-01"})
    assert client.post("/api/auth/sharing", headers=patient_headers,
                       json={"doctor_id": a_id, "test_names": ["Glucose"], "duration_days": 7}).status_code == 201
    assert client.post(f"/api/doctor/patients/{pid}/colleagues", headers=a, json={"doctor_id": b_id}).status_code == 201
    assert client.post(f"/api/doctor/patients/{pid}/notes", headers=a,
                       json={"test_name": "Glucose", "note": "Private"}).status_code == 201
    assert client.get(f"/api/doctor/patients/{pid}", headers=b).status_code == 200

    # Deleting a doctor: gone, logged out, and the colleague they brought in loses access too.
    deleted = client.delete(f"/api/admin/doctors/{a_id}", headers=admin_headers)
    assert deleted.status_code == 200, deleted.text
    assert deleted.json()["patients_notified"] == 1
    assert client.get("/api/doctor/auth/me", headers=a).status_code == 401
    assert _doctor_login(client, "delete-a@clinic.test").status_code == 401
    assert client.get(f"/api/admin/doctors/{a_id}", headers=admin_headers).status_code == 404
    assert client.delete(f"/api/admin/doctors/{a_id}", headers=admin_headers).status_code == 404
    assert client.get(f"/api/doctor/patients/{pid}", headers=b).status_code == 403
    log = client.get("/api/auth/access-log", headers=patient_headers).json()["entries"]
    assert any("Dr. Gone Soon" in e["message"] and "deleted by an admin" in e["message"] for e in log)
    # The patient's own records stay.
    assert len(client.get("/api/auth/results", headers=patient_headers).json()["results"]) == 1

    # Deleting a patient: the account and everything in it.
    deleted = client.delete(f"/api/admin/patients/{pid}", headers=admin_headers)
    assert deleted.status_code == 200 and "Patient To Delete" in deleted.json()["message"]
    assert client.get("/api/auth/me", headers=patient_headers).status_code == 401
    login = client.post("/api/auth/login", json={"patient_code": patient["patient_code"], "password": "patientpass1"})
    assert login.status_code == 401
    assert client.get(f"/api/admin/patients/{pid}", headers=admin_headers).status_code == 404
    assert client.delete(f"/api/admin/patients/{pid}", headers=admin_headers).status_code == 404

    # Only admins can delete accounts.
    assert client.delete(f"/api/admin/doctors/{b_id}", headers=b).status_code in (401, 403)


def test_admin_logins_never_expire(client, admin_headers):
    login = client.post("/api/admin/auth/login", json={"email": "root@htrack26.test", "password": "adminpass1"})
    assert login.status_code == 200 and login.json()["expires_at"] is None
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    assert client.get("/api/admin/auth/me", headers=headers).json()["admin"]["expires_at"] is None
    # Logging out still ends the session.
    assert client.post("/api/admin/auth/logout", headers=headers).status_code == 200
    assert client.get("/api/admin/auth/me", headers=headers).status_code == 401


def test_patient_and_doctor_logins_never_expire(client, admin_headers):
    _register_doctor(client, "forever@clinic.test", "Dr. Forever")
    login = _doctor_login(client, "forever@clinic.test")
    assert login.status_code == 200 and login.json()["expires_at"] is None
    doctor = _bearer(login)
    assert client.get("/api/doctor/auth/me", headers=doctor).status_code == 200
    assert client.post("/api/doctor/auth/logout", headers=doctor).status_code == 200
    assert client.get("/api/doctor/auth/me", headers=doctor).status_code == 401

    patient = client.post("/api/auth/register", json={"full_name": "Forever Patient", "password": "patientpass1"}).json()["patient"]
    login = client.post("/api/auth/login", json={"patient_code": patient["patient_code"], "password": "patientpass1"})
    assert login.status_code == 200 and login.json()["expires_at"] is None
    assert client.get("/api/auth/me", headers=_bearer(login)).status_code == 200
