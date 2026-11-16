import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from taskmanager import create_app  # noqa: E402


@pytest.fixture
def app(tmp_path):
    return create_app({"TESTING": True, "DATABASE": str(tmp_path / "test.sqlite3")})


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def setup(client):
    """Ayşe ve Mehmet üye, Zeynep üye olmayan bir proje kurar."""
    project = client.post("/api/projects", json={"name": "Demo Proje"}).get_json()
    ayse = client.post("/api/people", json={"name": "Ayşe", "email": "ayse@example.com"}).get_json()
    mehmet = client.post("/api/people", json={"name": "Mehmet", "email": "mehmet@example.com"}).get_json()
    zeynep = client.post("/api/people", json={"name": "Zeynep", "email": "zeynep@example.com"}).get_json()
    pid = project["id"]
    assert client.post(f"/api/projects/{pid}/members", json={"person_id": ayse["id"]}).status_code == 201
    assert client.post(f"/api/projects/{pid}/members", json={"person_id": mehmet["id"]}).status_code == 201
    return {"pid": pid, "ayse": ayse["id"], "mehmet": mehmet["id"], "zeynep": zeynep["id"]}
