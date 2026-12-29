import pytest

from codemigrater.architecture.drift import compare_snapshots
from codemigrater.models import GraphNode, GraphRelationship, GraphSnapshot, Provenance


def make_snapshot(snapshot_id, nodes, relationships):
    return GraphSnapshot(
        graph_id="repo:drift",
        snapshot_id=snapshot_id,
        source="fixture://repo",
        nodes=nodes,
        relationships=relationships,
    )


def test_drift_reports_added_removed_changed_with_provenance():
    evidence = [Provenance(file_path="src/payments.py", line=8,
                           evidence_type="static_import_pattern", confidence=0.85)]
    baseline = make_snapshot(
        "base",
        [GraphNode(id="a", type="service", label="Payments"),
         GraphNode(id="b", type="service", label="Accounts")],
        [GraphRelationship(id="ab", source_id="a", target_id="b", type="imports",
                           provenance=evidence)],
    )
    current = make_snapshot(
        "head",
        [GraphNode(id="a", type="service", label="Payments API",
                   provenance=evidence),
         GraphNode(id="c", type="service", label="Ledger", provenance=evidence)],
        [GraphRelationship(id="ac", source_id="a", target_id="c", type="imports",
                           provenance=evidence)],
    )

    report = compare_snapshots(baseline, current)

    assert report["summary"] == {
        "nodes_added": 1, "nodes_removed": 1, "nodes_changed": 1,
        "relationships_added": 1, "relationships_removed": 1,
        "relationships_changed": 0,
    }
    assert report["nodes"]["changed"][0]["changes"] == [
        {"field": "label", "before": "Payments", "after": "Payments API"}
    ]
    assert report["relationships"]["added"][0]["evidence"][0]["file_path"] == "src/payments.py"


def test_drift_is_deterministic_and_ignores_dict_key_order():
    first = make_snapshot("base", [
        GraphNode(id="a", type="service", label="A", properties={"x": 1, "y": 2})
    ], [])
    second = make_snapshot("head", [
        GraphNode(id="a", type="service", label="A", properties={"y": 2, "x": 1})
    ], [])

    assert compare_snapshots(first, second) == compare_snapshots(first, second)
    assert compare_snapshots(first, second)["summary"]["nodes_changed"] == 0


def test_drift_rejects_different_graph_identities():
    baseline = make_snapshot("base", [], [])
    current = make_snapshot("head", [], [])
    current.graph_id = "repo:other"

    with pytest.raises(ValueError, match="same graph_id"):
        compare_snapshots(baseline, current)


def test_drift_severity_is_policy_classified_and_unmatched_changes_stay_info():
    from codemigrater.architecture.drift import classify_drift
    baseline = make_snapshot("base", [
        GraphNode(id="api", type="service", label="API"),
        GraphNode(id="db", type="database", label="DB"),
    ], [])
    current = make_snapshot("head", [
        GraphNode(id="api", type="service", label="API v2"),
        GraphNode(id="cache", type="cache", label="Cache"),
    ], [])
    report = compare_snapshots(baseline, current)
    classified = classify_drift(report, {"name": "production-boundaries", "drift_rules": [
        {"id": "DB-REMOVED", "entity_kind": "nodes", "change_kind": "removed",
         "entity_type": "database", "severity": "critical"},
        {"id": "SERVICE-CHANGE", "entity_kind": "nodes", "change_kind": "changed",
         "entity_type": "service", "severity": "warning"},
    ]})
    removed_db = classified["nodes"]["removed"][0]
    changed_service = classified["nodes"]["changed"][0]
    added_cache = classified["nodes"]["added"][0]
    assert (removed_db["severity"], removed_db["severity_rule"]) == ("critical", "DB-REMOVED")
    assert (changed_service["severity"], changed_service["severity_rule"]) == ("warning", "SERVICE-CHANGE")
    assert (added_cache["severity"], added_cache["severity_rule"]) == ("info", None)
    assert classified["classification"]["classified_changes"] == 3


def test_drift_classification_rejects_non_array_rules():
    from codemigrater.architecture.drift import classify_drift
    report = compare_snapshots(make_snapshot("base", [], []), make_snapshot("head", [], []))
    with pytest.raises(ValueError, match="drift_rules"):
        classify_drift(report, {"drift_rules": {}})


def test_drift_changed_record_retains_before_and_after_states_for_policy():
    from codemigrater.architecture.drift import classify_drift
    baseline = make_snapshot("base", [GraphNode(id="a", type="service", label="A")], [])
    current = make_snapshot("head", [GraphNode(id="a", type="service", label="B")], [])
    report = compare_snapshots(baseline, current)
    changed = report["nodes"]["changed"][0]
    assert changed["before_state"]["label"] == "A"
    assert changed["after_state"]["label"] == "B"
    classified = classify_drift(report, {"drift_rules": [{
        "id": "svc-change", "entity_kind": "nodes", "change_kind": "changed",
        "entity_type": "service", "severity": "warning",
    }]})
    assert classified["nodes"]["changed"][0]["severity_rule"] == "svc-change"
