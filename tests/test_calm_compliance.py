from codemigrater.architecture.compliance import compare_with_calm_baseline
from codemigrater.calm.importer import calm_document_to_snapshot
from codemigrater.models import GraphNode, GraphRelationship, GraphSnapshot, Provenance


def calm_baseline():
    return calm_document_to_snapshot({
        "nodes": [
            {"unique-id": "gateway", "node-type": "service", "name": "Gateway",
             "description": "API entry", "interfaces": [{"unique-id": "https"}]},
            {"unique-id": "orders", "node-type": "service", "name": "Orders",
             "description": "Order service", "interfaces": [{"unique-id": "orders-api"}]},
        ],
        "relationships": [{
            "unique-id": "gateway-orders",
            "relationship-type": {"connects": {
                "source": {"node": "gateway", "interfaces": ["https"]},
                "destination": {"node": "orders", "interfaces": ["orders-api"]},
            }},
        }],
    })


def discovered(runtime=False):
    provenance = [Provenance(origin="runtime" if runtime else "source",
                             evidence_type="observed_call" if runtime else "static_import")]
    return GraphSnapshot(
        graph_id="repo:shop", snapshot_id="scan-1", source="fixture://shop",
        nodes=[
            GraphNode(id="svc-gateway", type="service", label="Gateway"),
            GraphNode(id="svc-orders", type="service", label="Orders"),
        ],
        relationships=[
            GraphRelationship(id="edge-1", source_id="svc-gateway",
                              target_id="svc-orders", type="imports",
                              provenance=provenance)
        ],
    )


def test_static_import_does_not_satisfy_calm_runtime_connection():
    report = compare_with_calm_baseline(
        discovered(), calm_baseline(),
        {"gateway": "svc-gateway", "orders": "svc-orders"},
    )
    assert report["summary"]["mapped_nodes"] == 2
    assert report["summary"]["unverified_connections"] == 1
    assert report["expected_connections"][0]["status"] == "not_verified"


def test_explicit_runtime_evidence_can_satisfy_expected_connection():
    report = compare_with_calm_baseline(
        discovered(runtime=True), calm_baseline(),
        {"gateway": "svc-gateway", "orders": "svc-orders"},
    )
    assert report["summary"]["runtime_verified_connections"] == 1
    assert report["expected_connections"][0]["status"] == "runtime_evidence_found"


def test_unmapped_nodes_and_invalid_mapping_are_reported():
    report = compare_with_calm_baseline(
        discovered(), calm_baseline(),
        {"gateway": "missing-node", "ghost": "svc-orders"},
    )
    assert report["summary"]["unmapped_nodes"] == 2
    assert {item["reason"] for item in report["mapping_errors"]} == {
        "unknown_calm_node", "unknown_discovered_node"
    }
    assert report["expected_connections"][0]["status"] == "not_evaluable_unmapped"


def test_runtime_connection_requires_explicit_matching_interface_ids_for_interface_evidence():
    graph = discovered(runtime=True)
    graph.relationships[0].properties = {
        "source_interfaces": ["https"],
        "destination_interfaces": ["wrong-api"],
    }
    report = compare_with_calm_baseline(
        graph, calm_baseline(),
        {"gateway": "svc-gateway", "orders": "svc-orders"},
    )
    connection = report["expected_connections"][0]
    assert connection["status"] == "runtime_evidence_found"
    assert connection["interface_status"] == "declared_interface_ids_mismatch"
    assert report["summary"]["interface_mismatches"] == 1


def test_many_to_one_node_mapping_is_rejected_as_ambiguous():
    report = compare_with_calm_baseline(
        discovered(), calm_baseline(),
        {"gateway": "svc-gateway", "orders": "svc-gateway"},
    )
    assert report["summary"]["mapped_nodes"] == 0
    assert report["mapping_errors"][0]["reason"] == "ambiguous_many_to_one_mapping"
    assert report["expected_connections"][0]["status"] == "not_evaluable_unmapped"


def test_matching_declared_interface_ids_are_reported_without_claiming_protocol_compatibility():
    graph = discovered(runtime=True)
    graph.relationships[0].properties = {
        "source_interfaces": ["https"],
        "destination_interfaces": ["orders-api"],
    }
    report = compare_with_calm_baseline(
        graph, calm_baseline(),
        {"gateway": "svc-gateway", "orders": "svc-orders"},
    )
    connection = report["expected_connections"][0]
    assert connection["interface_status"] == "declared_interface_ids_match"
    assert connection["matched_runtime_relationship_id"] == "edge-1"
    assert report["summary"]["interface_verified_connections"] == 1
