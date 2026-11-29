"""End-to-end smoke test covering the main patient workflow."""


def test_health(client):
    assert client.get("/").json()["status"] == "success"
    assert client.get("/api/health").json()["status"] == "healthy"
    assert client.get("/api/database/health").json()["status"] == "connected"


def test_patient_workflow(client):
    # Register + login
    response = client.post(
        "/api/auth/register",
        json={"full_name": "Test Patient", "email": "t@example.com", "password": "secret123"},
    )
    assert response.status_code == 201
    patient = response.json()["patient"]
    pid = patient["id"]
    assert patient["patient_code"].startswith("HT26-")

    response = client.post(
        "/api/auth/login",
        json={"patient_code": patient["patient_code"], "password": "secret123"},
    )
    assert response.status_code == 200
    headers = {"Authorization": f"Bearer {response.json()['access_token']}"}

    assert client.get("/api/auth/me", headers=headers).json()["patient"]["patient_id"] == pid
    assert client.get(f"/api/patients/{pid}", headers=headers).status_code == 200
    assert client.get("/api/patients/search", params={"q": "Test"}).json()["total_results"] >= 1

    # Consultation + prescription
    response = client.post(
        "/api/consultations",
        json={"patient_id": pid, "doctor_name": "Dr. Who", "consultation_date": "2026-01-01", "reason": "Checkup"},
    )
    assert response.status_code == 201
    consultation_id = response.json()["consultation"]["id"]
    assert client.put(f"/api/consultations/{consultation_id}", json={"status": "completed"}).status_code == 200

    response = client.post(
        "/api/prescriptions",
        json={
            "patient_id": pid,
            "consultation_id": consultation_id,
            "doctor_name": "Dr. Who",
            "prescription_details": "Rest",
            "prescribed_date": "2026-01-02",
        },
    )
    assert response.status_code == 201
    assert client.get(f"/api/patients/{pid}/consultations", headers=headers).json()["total_consultations"] == 1
    assert client.get(f"/api/patients/{pid}/prescriptions", headers=headers).json()["total_prescriptions"] == 1

    # Medical report upload + view
    png = b"\x89PNG\r\n\x1a\n" + b"0" * 16
    response = client.post(
        f"/api/patients/{pid}/reports",
        headers=headers,
        files={"file": ("scan.png", png, "image/png")},
    )
    assert response.status_code == 200, response.text
    report_id = response.json()["report"]["id"]
    assert client.get(f"/api/patients/{pid}/reports", headers=headers).json()["total_reports"] == 1
    assert client.get(f"/api/patients/{pid}/reports/{report_id}/view", headers=headers).content == png

    # Diagnostic results, history, profile
    response = client.post(
        "/api/auth/results",
        headers=headers,
        json={"test_name": "Glucose", "value": 5.4, "unit": "mmol/L", "test_date": "2026-01-03"},
    )
    assert response.status_code == 200
    assert len(client.get("/api/auth/results", headers=headers).json()["results"]) == 1
    assert len(client.get("/api/auth/history", headers=headers).json()["events"]) == 3
    response = client.put("/api/auth/profile", headers=headers, json={"full_name": "Renamed Patient"})
    assert response.json()["patient"]["full_name"] == "Renamed Patient"

    # Ownership check + logout
    assert client.get(f"/api/patients/{pid + 999}", headers=headers).status_code == 403
    assert client.post("/api/auth/logout", headers=headers).status_code == 200
    assert client.get("/api/auth/me", headers=headers).status_code == 401
