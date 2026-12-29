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


def test_discovery_rejects_excessive_file_limit(tmp_path, monkeypatch):
    monkeypatch.setenv("CODEMIGRATER_ALLOWED_ROOTS", str(tmp_path))
    response = TestClient(app).post(
        "/v1/discovery/scan",
        json={"root": str(tmp_path), "max_files": 20001},
    )
    assert response.status_code == 422


def test_security_scan_rejects_excessive_file_limit(tmp_path):
    response = TestClient(app).post(
        "/v1/security/scan",
        json={"root": str(tmp_path), "max_files": 10001},
    )
    assert response.status_code == 422


def test_pipeline_rejects_unknown_backend_and_extra_fields(tmp_path):
    client = TestClient(app)
    unknown_backend = client.post(
        "/v1/pipeline/scan",
        json={"root": str(tmp_path), "persist": True, "backends": ["redis"]},
    )
    unexpected_field = client.post(
        "/v1/pipeline/scan",
        json={"root": str(tmp_path), "execute_source": True},
    )
    assert unknown_backend.status_code == 422
    assert unexpected_field.status_code == 422


def test_security_scan_rejects_non_directory(tmp_path, monkeypatch):
    file_path = tmp_path / "not-a-directory.py"
    file_path.write_text("print('safe')", encoding="utf-8")
    monkeypatch.setenv("CODEMIGRATER_ALLOWED_ROOTS", str(tmp_path))
    response = TestClient(app).post("/v1/security/scan", json={"root": str(file_path)})
    assert response.status_code == 400


def test_calm_validate_returns_schema_and_semantic_diagnostics(tmp_path, monkeypatch):
    import json
    schema_path = tmp_path / "schema.json"
    schema_path.write_text(json.dumps({
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "type": "object",
    }), encoding="utf-8")
    monkeypatch.setenv("CODEMIGRATER_ALLOWED_ROOTS", str(tmp_path))
    document = {
        "nodes": [{"unique-id": "one"}, {"unique-id": "one"}],
        "relationships": [{
            "unique-id": "composition",
            "relationship-type": {
                "composed-of": {"container": "one", "nodes": ["missing"]}
            },
        }],
    }
    response = TestClient(app).post(
        "/v1/calm/validate",
        json={"document": document, "schema_path": str(schema_path)},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["valid"] is False
    assert body["schema_errors"] == []
    assert any("duplicate identifier" in item for item in body["semantic_errors"])
    assert any("unknown node 'missing'" in item for item in body["semantic_errors"])


def test_calm_import_endpoint_returns_loss_preserving_graph(tmp_path):
    document = {
        "nodes": [{"unique-id": "service", "node-type": "service",
                   "name": "Service", "description": "Imported"}],
        "relationships": [],
        "metadata": {"x-vendor": "preserve"},
    }
    response = TestClient(app).post("/v1/calm/import", json={"document": document})
    assert response.status_code == 200
    body = response.json()
    service_node = next(node for node in body["nodes"] if node["properties"].get("calm_unique_id") == "service")
    assert service_node["properties"]["calm_document"] == document["nodes"][0]
    assert body["graph_id"].startswith("calm:")


def test_calm_compare_endpoint_reports_static_edges_as_unverified():
    from codemigrater.models import GraphNode, GraphRelationship, GraphSnapshot
    graph = GraphSnapshot(
        graph_id="repo:api", snapshot_id="scan", source="fixture://api",
        nodes=[
            GraphNode(id="gateway", type="service", label="Gateway"),
            GraphNode(id="orders", type="service", label="Orders"),
        ],
        relationships=[GraphRelationship(
            id="imports", source_id="gateway", target_id="orders", type="imports"
        )],
    )
    calm = {
        "nodes": [
            {"unique-id": "gateway-calm", "node-type": "service", "name": "Gateway",
             "description": "Gateway"},
            {"unique-id": "orders-calm", "node-type": "service", "name": "Orders",
             "description": "Orders"},
        ],
        "relationships": [{
            "unique-id": "gateway-orders",
            "relationship-type": {"connects": {
                "source": {"node": "gateway-calm", "interfaces": []},
                "destination": {"node": "orders-calm", "interfaces": []},
            }},
        }],
    }
    response = TestClient(app).post("/v1/calm/compare", json={
        "graph": graph.model_dump(mode="json"),
        "calm_document": calm,
        "node_mapping": {"gateway-calm": "gateway", "orders-calm": "orders"},
    })
    assert response.status_code == 200
    assert response.json()["expected_connections"][0]["status"] == "not_verified"


def test_architecture_drift_api_applies_policy_classification():
    from codemigrater.models import GraphNode, GraphSnapshot
    baseline = GraphSnapshot(
        graph_id="repo:drift-api", snapshot_id="base", source="fixture://base",
        nodes=[GraphNode(id="db", type="database", label="Primary DB")],
        relationships=[],
    )
    current = GraphSnapshot(
        graph_id="repo:drift-api", snapshot_id="head", source="fixture://head",
        nodes=[], relationships=[],
    )
    response = TestClient(app).post("/v1/architecture/drift", json={
        "baseline": baseline.model_dump(mode="json"),
        "current": current.model_dump(mode="json"),
        "policy": {"drift_rules": [{
            "id": "DB-REMOVED", "entity_kind": "nodes",
            "change_kind": "removed", "entity_type": "database",
            "severity": "critical",
        }]},
    })
    assert response.status_code == 200
    report = response.json()
    assert report["nodes"]["removed"][0]["severity"] == "critical"
    assert report["nodes"]["removed"][0]["severity_rule"] == "DB-REMOVED"


def test_architecture_drift_api_rejects_unapproved_baseline_snapshot_id():
    from codemigrater.models import GraphSnapshot
    baseline = GraphSnapshot(
        graph_id="repo:drift-pin", snapshot_id="baseline-1",
        source="fixture://baseline", nodes=[],
    )
    current = GraphSnapshot(
        graph_id="repo:drift-pin", snapshot_id="current-2",
        source="fixture://current", nodes=[],
    )
    response = TestClient(app).post("/v1/architecture/drift", json={
        "baseline": baseline.model_dump(mode="json"),
        "current": current.model_dump(mode="json"),
        "expected_baseline_snapshot_id": "approved-baseline",
    })
    assert response.status_code == 400
    assert "does not match" in response.json()["detail"]


def test_architecture_drift_api_includes_registered_baseline_approval():
    from codemigrater.models import GraphSnapshot
    baseline = GraphSnapshot(
        graph_id="repo:registered", snapshot_id="approved-1",
        source="fixture://baseline", nodes=[],
    )
    current = GraphSnapshot(
        graph_id="repo:registered", snapshot_id="current-2",
        source="fixture://current", nodes=[],
    )
    response = TestClient(app).post("/v1/architecture/drift", json={
        "baseline": baseline.model_dump(mode="json"),
        "current": current.model_dump(mode="json"),
        "baseline_registry": {
            "registry_version": "1",
            "baselines": [{
                "graph_id": "repo:registered", "snapshot_id": "approved-1",
                "approved_by": "review-board",
                "approved_at": "2026-12-20T10:00:00Z",
            }],
        },
    })
    assert response.status_code == 200
    assert response.json()["baseline_approval"]["approved_by"] == "review-board"
