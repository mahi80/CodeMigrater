"""Evidence-aware comparison of discovered graphs with imported CALM baselines."""
from __future__ import annotations

from typing import Any

from codemigrater.models import GraphSnapshot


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
        if node.properties.get("calm_unique_id")
    }
    calm_relationships = [
        node for node in baseline.nodes
        if node.type == "calm_relationship"
    ]
    discovered_nodes = {node.id: node for node in discovered.nodes}
    mapping_errors: list[dict[str, str]] = []
    mapped: dict[str, str] = {}
    for calm_id, discovered_id in sorted(node_mapping.items()):
        if calm_id not in calm_nodes:
            mapping_errors.append({"calm_id": calm_id, "reason": "unknown_calm_node"})
        elif discovered_id not in discovered_nodes:
            mapping_errors.append({"calm_id": calm_id, "reason": "unknown_discovered_node"})
        else:
            mapped[calm_id] = discovered_id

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
        runtime_match = False
        if source_discovered and destination_discovered:
            runtime_match = any(
                rel.source_id == source_discovered
                and rel.target_id == destination_discovered
                and any(p.origin == "runtime" for p in rel.provenance)
                for rel in discovered.relationships
            )
        if not source_discovered or not destination_discovered:
            status = "not_evaluable_unmapped"
        elif runtime_match:
            status = "runtime_evidence_found"
        else:
            status = "not_verified"
        expected_connections.append({
            "calm_relationship_id": relation_node.properties["calm_unique_id"],
            "source_calm_id": source_calm,
            "destination_calm_id": destination_calm,
            "source_discovered_id": source_discovered,
            "destination_discovered_id": destination_discovered,
            "status": status,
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
            "Interface identifiers are reported for review; runtime interface compatibility is not inferred.",
            "This report is evidence comparison, not full CALM compliance certification.",
        ],
    }
