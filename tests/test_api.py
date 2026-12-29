from fastapi.testclient import TestClient
from codemigrater.api import app


def test_health_endpoint():
    response = TestClient(app).get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_scan_rejects_path_outside_allowed_roots(tmp_path, monkeypatch):
    allowed = tmp_path / "allowed"
    blocked = tmp_path / "blocked"
    allowed.mkdir()
    blocked.mkdir()
    monkeypatch.setenv("CODEMIGRATER_ALLOWED_ROOTS", str(allowed))
    response = TestClient(app).post("/v1/discovery/scan", json={"root": str(blocked)})
    assert response.status_code == 403
