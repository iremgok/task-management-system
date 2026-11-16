"""Testler arasında paylaşılan yardımcılar."""

PASSWORD = "Sifre1234"


def make_client(app):
    """CSRF başlığını her istekte otomatik gönderen test istemcisi."""
    client = app.test_client()
    client.environ_base["HTTP_X_REQUESTED_WITH"] = "fetch"
    return client


def login(app, email, password=PASSWORD):
    client = make_client(app)
    res = client.post("/api/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.get_json()
    return client
