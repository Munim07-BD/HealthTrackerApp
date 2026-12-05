import os
import tempfile

import pytest

# Point the app at a throwaway SQLite database and upload folder BEFORE it is
# imported, so tests run without PostgreSQL and never touch real data.
_tmp = tempfile.mkdtemp(prefix="htrack26-test-")
os.environ["DATABASE_URL"] = "sqlite:///" + os.path.join(_tmp, "test.db").replace("\\", "/")
os.environ["UPLOAD_DIR"] = os.path.join(_tmp, "uploads")
os.environ["ADMIN_EMAIL"] = "root@htrack26.test"
os.environ["ADMIN_PASSWORD"] = "adminpass1"
os.environ["ADMIN_NAME"] = "Root Admin"

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(scope="session")
def admin_headers(client):
    """The start-up admin created from ADMIN_EMAIL / ADMIN_PASSWORD."""
    response = client.post("/api/admin/auth/login", json={"email": "root@htrack26.test", "password": "adminpass1"})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}
