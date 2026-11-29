import os
import tempfile

import pytest

# Point the app at a throwaway SQLite database and upload folder BEFORE it is
# imported, so tests run without PostgreSQL and never touch real data.
_tmp = tempfile.mkdtemp(prefix="htrack26-test-")
os.environ["DATABASE_URL"] = "sqlite:///" + os.path.join(_tmp, "test.db").replace("\\", "/")
os.environ["UPLOAD_DIR"] = os.path.join(_tmp, "uploads")

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as test_client:
        yield test_client
