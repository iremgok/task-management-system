import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from helpers import PASSWORD, make_client  # noqa: E402
from taskmanager import create_app  # noqa: E402


@pytest.fixture
def app(tmp_path):
    return create_app({"TESTING": True, "DATABASE": str(tmp_path / "test.sqlite3")})


@pytest.fixture
def anon(app):
    return make_client(app)


@pytest.fixture
def client(app):
    """Ayşe olarak giriş yapmış istemci. İlk kayıt olduğu için Ayşe sistem yöneticisidir."""
    c = make_client(app)
    res = c.post("/api/auth/register", json={"name": "Ayşe", "email": "ayse@example.com", "password": PASSWORD})
    assert res.status_code == 201, res.get_json()
    assert res.get_json()["role"] == "admin"
    return c


@pytest.fixture
def setup(client):
    """Ayşe'nin (Yürütücü) projesi; Mehmet üye, Zeynep üye değil."""
    project = client.post("/api/projects", json={"name": "Demo Proje"}).get_json()
    mehmet = client.post("/api/people", json={"name": "Mehmet", "email": "mehmet@example.com", "password": PASSWORD}).get_json()
    zeynep = client.post("/api/people", json={"name": "Zeynep", "email": "zeynep@example.com", "password": PASSWORD}).get_json()
    me = client.get("/api/auth/me").get_json()
    pid = project["id"]
    assert client.post(f"/api/projects/{pid}/members", json={"person_id": mehmet["id"]}).status_code == 201
    return {"pid": pid, "ayse": me["id"], "mehmet": mehmet["id"], "zeynep": zeynep["id"]}
