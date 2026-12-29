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


def test_end_to_end_pipeline_returns_source_and_architecture_graphs(tmp_path, monkeypatch):
    services = tmp_path / "services"
    services.mkdir()
    (tmp_path / "api.py").write_text("from services.payments import pay\\n", encoding="utf-8")
    (services / "payments.py").write_text("def pay(): return True\\n", encoding="utf-8")
    monkeypatch.setenv("CODEMIGRATER_ALLOWED_ROOTS", str(tmp_path))
    response = TestClient(app).post("/v1/pipeline/scan", json={"root": str(tmp_path)})
    assert response.status_code == 200
    body = response.json()
    assert body["summary"]["source_nodes"] >= 2
    assert body["summary"]["architecture_components"] == 2
    assert body["architecture_projection"]["source_snapshot_id"] == body["source_snapshot"]["snapshot_id"]
