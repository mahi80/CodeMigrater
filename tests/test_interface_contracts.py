from codemigrater.architecture.compliance import compare_with_calm_baseline
from codemigrater.models import GraphNode, GraphRelationship, GraphSnapshot, Provenance


def make_graph(contract):
    discovered = GraphSnapshot(
        graph_id="repo:contracts", snapshot_id="scan", source="fixture://runtime",
        nodes=[
            GraphNode(id="client", type="service", label="Client"),
            GraphNode(id="server", type="service", label="Server"),
        ],
        relationships=[GraphRelationship(
            id="runtime-call", source_id="client", target_id="server",
            type="calls",
            properties={
                "source_interfaces": ["client-api"],
                "destination_interfaces": ["server-api"],
                "source_interface_contracts": {"client-api": contract},
                "destination_interface_contracts": {"server-api": contract},
            },
            provenance=[Provenance(origin="runtime", evidence_type="runtime_observation")],
        )],
    )
    calm = {
        "nodes": [
            {"unique-id": "c", "node-type": "service", "name": "Client",
             "interfaces": [{"unique-id": "client-api", "protocol": "https", "schema": "v1"}]},
            {"unique-id": "s", "node-type": "service", "name": "Server",
             "interfaces": [{"unique-id": "server-api", "protocol": "https", "schema": "v1"}]},
        ],
        "relationships": [{
            "unique-id": "c-s",
            "relationship-type": {"connects": {
                "source": {"node": "c", "interfaces": ["client-api"]},
                "destination": {"node": "s", "interfaces": ["server-api"]},
            }},
        }],
    }
    baseline = __import__("codemigrater.calm.importer", fromlist=["calm_document_to_snapshot"]).calm_document_to_snapshot(calm)
    return discovered, baseline


def test_interface_contract_exact_payload_match_is_reported():
    contract = {"unique-id": "interface", "protocol": "https", "schema": "v1"}
    discovered, baseline = make_graph(contract)
    result = compare_with_calm_baseline(discovered, baseline, {"c": "client", "s": "server"})
    connection = result["expected_connections"][0]
    assert connection["source_contract_status"] == "contract_match"
    assert connection["destination_contract_status"] == "contract_match"


def test_interface_contract_mismatch_is_explicit():
    contract = {"unique-id": "interface", "protocol": "https", "schema": "v2"}
    discovered, baseline = make_graph(contract)
    result = compare_with_calm_baseline(discovered, baseline, {"c": "client", "s": "server"})
    connection = result["expected_connections"][0]
    assert connection["source_contract_status"] == "contract_mismatch"
    assert connection["destination_contract_status"] == "contract_mismatch"
    assert result["summary"]["contract_mismatches"] == 1


def test_interface_contract_missing_runtime_payload_is_not_a_match():
    discovered, baseline = make_graph({"unique-id": "interface", "protocol": "https", "schema": "v1"})
    discovered.relationships[0].properties.pop("source_interface_contracts")
    result = compare_with_calm_baseline(discovered, baseline, {"c": "client", "s": "server"})
    connection = result["expected_connections"][0]
    assert connection["source_contract_status"] == "contract_evidence_missing"
    assert connection["destination_contract_status"] == "contract_match"
