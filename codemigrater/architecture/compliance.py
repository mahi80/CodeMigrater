"""Evidence-aware comparison of discovered graphs with imported CALM baselines."""
from __future__ import annotations

from typing import Any

from codemigrater.models import GraphSnapshot


def _canonical_contract(value: Any) -> str:
    """Canonical JSON identity for an opaque interface contract payload."""
    import json
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _interface_contract_status(
    calm_node: Any,
    interface_ids: set[str],
    runtime_contracts: Any,
) -> str:
    """Compare complete opaque interface declarations only when both sides exist."""
    if not interface_ids:
        return "not_requested"
    if not isinstance(runtime_contracts, dict):
        return "contract_evidence_missing"
    declared = {
        item.get("unique-id"): item
        for item in calm_node.properties.get("calm_document", {}).get("interfaces", [])
        if isinstance(item, dict) and isinstance(item.get("unique-id"), str)
    }
    for interface_id in sorted(interface_ids):
        expected = declared.get(interface_id)
        observed = runtime_contracts.get(interface_id)
        if expected is None or observed is None:
            return "contract_evidence_missing"
        if _canonical_contract(expected) != _canonical_contract(observed):
            return "contract_mismatch"
    return "contract_match"


def compare_with_calm_baseline(
    discovered: GraphSnapshot,
    baseline: GraphSnapshot,
    node_mapping: dict[str, str],
) -> dict[str, Any]:
    """Compare explicit CALM-ID to discovered-node mappings.

    A mapping entry maps a CALM unique-id to a discovered graph node ID. Static
    imports are never treated as proof that a CALM runtime connection exists.
    Only discovered relationships whose provenance origin is explicitly runtime
    can satisfy a CALM connects expectation.
    """
    calm_nodes = {
        str(node.properties["calm_unique_id"]): node
        for node in baseline.nodes
        if node.properties.get("calm_unique_id") and node.type != "calm_relationship"
    }
    calm_relationships = [
        node for node in baseline.nodes
        if node.type == "calm_relationship"
    ]
    discovered_nodes = {node.id: node for node in discovered.nodes}
    mapping_errors: list[dict[str, str]] = []
    mapped: dict[str, str] = {}
    reverse_mappings: dict[str, list[str]] = {}
    for calm_id, discovered_id in sorted(node_mapping.items()):
        if calm_id not in calm_nodes:
            mapping_errors.append({"calm_id": calm_id, "reason": "unknown_calm_node"})
        elif discovered_id not in discovered_nodes:
            mapping_errors.append({"calm_id": calm_id, "reason": "unknown_discovered_node"})
        else:
            mapped[calm_id] = discovered_id
            reverse_mappings.setdefault(discovered_id, []).append(calm_id)
    for discovered_id, calm_ids in sorted(reverse_mappings.items()):
        if len(calm_ids) > 1:
            mapping_errors.append({"calm_id": ",".join(calm_ids), "reason": "ambiguous_many_to_one_mapping"})
            for calm_id in calm_ids:
                mapped.pop(calm_id, None)

    node_results = []
    for calm_id in sorted(calm_nodes):
        discovered_id = mapped.get(calm_id)
        node_results.append({
            "calm_id": calm_id,
            "status": "mapped" if discovered_id else "unmapped",
            "discovered_node_id": discovered_id,
            "label": calm_nodes[calm_id].label,
        })

    expected_connections = []
    for relation_node in sorted(calm_relationships, key=lambda item: item.properties["calm_unique_id"]):
        relation = relation_node.properties["calm_relationship"]
        kind = relation_node.properties["calm_relationship_kind"]
        if kind != "connects":
            continue
        details = relation["relationship-type"]["connects"]
        source_calm = details["source"]["node"]
        destination_calm = details["destination"]["node"]
        source_discovered = mapped.get(source_calm)
        destination_discovered = mapped.get(destination_calm)
        runtime_matches = []
        if source_discovered and destination_discovered:
            runtime_matches = [
                rel for rel in discovered.relationships
                if rel.source_id == source_discovered
                and rel.target_id == destination_discovered
                and any(p.origin == "runtime" for p in rel.provenance)
            ]
        required_source = set(details["source"].get("interfaces", []))
        required_destination = set(details["destination"].get("interfaces", []))
        interface_status = "not_evaluable_unmapped"
        source_contract_status = "not_evaluable_unmapped"
        destination_contract_status = "not_evaluable_unmapped"
        matched_evidence_id = None
        if not source_discovered or not destination_discovered:
            status = "not_evaluable_unmapped"
        elif not runtime_matches:
            status = "not_verified"
            interface_status = "not_verified_without_runtime_connection"
        else:
            status = "runtime_evidence_found"
            interface_status = "interface_evidence_missing"
            source_contract_status = "contract_evidence_missing"
            destination_contract_status = "contract_evidence_missing"
            for candidate in runtime_matches:
                source_interfaces = candidate.properties.get("source_interfaces")
                destination_interfaces = candidate.properties.get("destination_interfaces")
                if source_interfaces is None or destination_interfaces is None:
                    continue
                matched_evidence_id = candidate.id
                if required_source.issubset(set(source_interfaces)) and required_destination.issubset(set(destination_interfaces)):
                    interface_status = "declared_interface_ids_match"
                    source_contract_status = _interface_contract_status(
                        calm_nodes[source_calm], required_source,
                        candidate.properties.get("source_interface_contracts"),
                    )
                    destination_contract_status = _interface_contract_status(
                        calm_nodes[destination_calm], required_destination,
                        candidate.properties.get("destination_interface_contracts"),
                    )
                    break
                interface_status = "declared_interface_ids_mismatch"
        expected_connections.append({
            "calm_relationship_id": relation_node.properties["calm_unique_id"],
            "source_calm_id": source_calm,
            "destination_calm_id": destination_calm,
            "source_discovered_id": source_discovered,
            "destination_discovered_id": destination_discovered,
            "status": status,
            "interface_status": interface_status,
            "source_contract_status": source_contract_status,
            "destination_contract_status": destination_contract_status,
            "matched_runtime_relationship_id": matched_evidence_id,
            "required_interfaces": {
                "source": details["source"].get("interfaces", []),
                "destination": details["destination"].get("interfaces", []),
            },
        })

    summary = {
        "calm_nodes": len(calm_nodes),
        "mapped_nodes": sum(item["status"] == "mapped" for item in node_results),
        "unmapped_nodes": sum(item["status"] == "unmapped" for item in node_results),
        "expected_connections": len(expected_connections),
        "runtime_verified_connections": sum(item["status"] == "runtime_evidence_found" for item in expected_connections),
        "unverified_connections": sum(item["status"] == "not_verified" for item in expected_connections),
        "unevaluable_connections": sum(item["status"] == "not_evaluable_unmapped" for item in expected_connections),
        "interface_verified_connections": sum(item["interface_status"] == "declared_interface_ids_match" for item in expected_connections),
        "interface_mismatches": sum(item["interface_status"] == "declared_interface_ids_mismatch" for item in expected_connections),
        "interface_evidence_missing": sum(item["interface_status"] == "interface_evidence_missing" for item in expected_connections),
        "contract_mismatches": sum("contract_mismatch" in {item["source_contract_status"], item["destination_contract_status"]} for item in expected_connections),
        "contract_evidence_missing": sum("contract_evidence_missing" in {item["source_contract_status"], item["destination_contract_status"]} for item in expected_connections),
    }
    return {
        "report_version": "1.0.0",
        "discovered_graph_id": discovered.graph_id,
        "discovered_snapshot_id": discovered.snapshot_id,
        "calm_graph_id": baseline.graph_id,
        "calm_snapshot_id": baseline.snapshot_id,
        "summary": summary,
        "node_mapping": node_results,
        "mapping_errors": mapping_errors,
        "expected_connections": expected_connections,
        "limitations": [
            "Node identity matching requires an explicit caller-supplied mapping; labels are not used as identity.",
            "Static imports and inferred dependencies do not prove runtime connectivity.",
            "Only relationships with provenance origin 'runtime' can satisfy a CALM connects expectation.",
            "Interface IDs are compared only when runtime relationship properties explicitly carry source_interfaces and destination_interfaces.",
            "Opaque interface contracts are compared only when runtime relationship properties carry complete source_interface_contracts and destination_interface_contracts maps keyed by interface ID; equality is exact canonical JSON equality, not semantic protocol compatibility.",
            "This report is evidence comparison, not full CALM compliance certification.",
        ],
    }
