from fastapi.testclient import TestClient

from codemigrater.api import app
from codemigrater.architecture.report import build_governance_report
from codemigrater.models import GraphNode, GraphSnapshot


def snapshot(snapshot_id, nodes=None):
    return GraphSnapshot(
        graph_id="repo:governance",
        snapshot_id=snapshot_id,
        source=f"fixture://{snapshot_id}",
        nodes=nodes or [],
        relationships=[],
    )


def test_consolidated_governance_report_passes_when_supplied_policy_passes():
    report = build_governance_report(snapshot("current"), {"rules": []})
    assert report["status"] == "pass"
    assert report["sections"]["architecture_policy"]["passed"] is True


def test_consolidated_governance_report_marks_calm_without_runtime_evidence_indeterminate():
    graph = snapshot("current", [
        GraphNode(id="gateway", type="service", label="Gateway"),
        GraphNode(id="orders", type="service", label="Orders"),
    ])
    calm = {
        "nodes": [
            {"unique-id": "gw", "node-type": "service", "name": "Gateway"},
            {"unique-id": "orders", "node-type": "service", "name": "Orders"},
        ],
        "relationships": [{
            "unique-id": "gw-orders",
            "relationship-type": {"connects": {
                "source": {"node": "gw", "interfaces": []},
                "destination": {"node": "orders", "interfaces": []},
            }},
        }],
    }
    report = build_governance_report(
        graph, {"rules": []}, calm_document=calm,
        node_mapping={"gw": "gateway", "orders": "orders"},
    )
    assert report["status"] == "indeterminate"
    assert report["sections"]["calm_comparison"]["expected_connections"][0]["status"] == "not_verified"


def test_consolidated_governance_report_fails_on_blocking_drift_policy():
    baseline = snapshot("base", [GraphNode(id="db", type="database", label="DB")])
    current = snapshot("head")
    report = build_governance_report(
        current, {"rules": []}, baseline=baseline, current=current,
        drift_policy={"drift_rules": [{
            "id": "DB-REMOVED", "entity_kind": "nodes",
            "change_kind": "removed", "entity_type": "database",
            "severity": "critical",
        }]},
    )
    assert report["status"] == "fail"
    assert report["sections"]["drift"]["nodes"]["removed"][0]["severity"] == "critical"


def test_governance_report_api_combines_policy_and_drift():
    baseline = snapshot("base", [GraphNode(id="db", type="database", label="DB")])
    current = snapshot("head")
    response = TestClient(app).post("/v1/governance/report", json={
        "graph": current.model_dump(mode="json"),
        "policy": {"rules": []},
        "baseline": baseline.model_dump(mode="json"),
        "current": current.model_dump(mode="json"),
        "drift_policy": {"drift_rules": [{
            "id": "DB-REMOVED", "entity_kind": "nodes",
            "change_kind": "removed", "entity_type": "database",
            "severity": "critical",
        }]},
    })
    assert response.status_code == 200
    assert response.json()["status"] == "fail"
    assert "architecture_policy" in response.json()["sections"]
    assert "drift" in response.json()["sections"]


def test_governance_report_api_requires_baseline_and_current_together():
    response = TestClient(app).post("/v1/governance/report", json={
        "graph": snapshot("current").model_dump(mode="json"),
        "policy": {"rules": []},
        "baseline": snapshot("base").model_dump(mode="json"),
    })
    assert response.status_code == 400
    assert "must be supplied together" in response.json()["detail"]


def test_consolidated_governance_report_keeps_policy_warnings_indeterminate():
    report = build_governance_report(
        snapshot("current"), {"rules": [{"id": "future-rule", "kind": "not-yet-supported"}]}
    )
    assert report["status"] == "indeterminate"
    assert report["sections"]["architecture_policy"]["passed"] is True
    assert report["sections"]["architecture_policy"]["findings"][0]["severity"] == "warning"
