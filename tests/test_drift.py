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
