"""Loss-preserving projection of CALM documents into CodeMigrater graph snapshots."""
from __future__ import annotations

import hashlib
import json
from typing import Any

from codemigrater.models import GraphNode, GraphRelationship, GraphSnapshot, Provenance
from codemigrater.calm.semantics import import_calm_document, validate_calm_semantics


def calm_document_to_snapshot(
    document: dict[str, Any],
    *,
    graph_id: str | None = None,
    source: str = "calm://imported-document",
) -> GraphSnapshot:
    """Represent CALM nodes and relationships without flattening CALM semantics.

    CALM relationships become first-class graph nodes containing their complete
    original record. Endpoint links are labelled with their CALM role. This avoids
    pretending that CALM constructs such as options or deployment/composition are
    interchangeable with ordinary dependency edges.
    """
    detached = import_calm_document(document)
    errors = validate_calm_semantics(detached)
    if errors:
        raise ValueError("CALM semantic validation failed: " + "; ".join(errors))

    canonical = json.dumps(detached, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
    resolved_graph_id = graph_id or f"calm:{digest[:16]}"
    snapshot_id = "calm-" + digest[:24]

    nodes: list[GraphNode] = [
        GraphNode(
            id="calm-document:" + digest[:24],
            type="calm_document",
            label="Imported CALM document",
            properties={
                "schema": detached.get("$schema"),
                "metadata": detached.get("metadata"),
                "top_level_extensions": {
                    key: value for key, value in detached.items()
                    if key not in {"$schema", "metadata", "nodes", "relationships"}
                },
            },
            provenance=[Provenance(
                origin="imported", evidence_type="calm_document_metadata",
                confidence=1.0,
            )],
        )
    ]
    relationships: list[GraphRelationship] = []
    declared_node_ids = {
        item["unique-id"]: item for item in detached.get("nodes", [])
    }
    for calm_id, item in sorted(declared_node_ids.items()):
        nodes.append(GraphNode(
            id=f"calm-node:{calm_id}",
            type=f"calm_{item.get('node-type', 'unknown')}",
            label=str(item.get("name") or calm_id),
            properties={"calm_unique_id": calm_id, "calm_document": item},
            provenance=[Provenance(
                origin="imported", evidence_type="calm_document",
                confidence=1.0,
            )],
        ))

    for item in sorted(detached.get("relationships", []), key=lambda value: value["unique-id"]):
        calm_id = item["unique-id"]
        relation_node_id = f"calm-relationship:{calm_id}"
        relation_type = next(iter(item["relationship-type"]))
        nodes.append(GraphNode(
            id=relation_node_id,
            type="calm_relationship",
            label=str(item.get("description") or calm_id),
            properties={
                "calm_unique_id": calm_id,
                "calm_relationship_kind": relation_type,
                "calm_relationship": item,
            },
            provenance=[Provenance(
                origin="imported", evidence_type="calm_document",
                confidence=1.0,
            )],
        ))

        details = item["relationship-type"][relation_type]
        endpoints: list[tuple[str, str]] = []
        if relation_type in {"composed-of", "deployed-in"}:
            endpoints.append(("container", details["container"]))
            endpoints.extend(("member", member) for member in details["nodes"])
        elif relation_type == "interacts":
            endpoints.append(("actor", details["actor"]))
            endpoints.extend(("participant", member) for member in details["nodes"])
        elif relation_type == "connects":
            endpoints.append(("source", details["source"]["node"]))
            endpoints.append(("destination", details["destination"]["node"]))
        # CALM options are preserved in the relationship node's raw payload. Their
        # alternatives are not represented as active architecture edges.
        for role, endpoint in endpoints:
            relationships.append(GraphRelationship(
                id="calm-endpoint:" + hashlib.sha256(
                    f"{calm_id}:{role}:{endpoint}".encode("utf-8")
                ).hexdigest()[:24],
                source_id=relation_node_id,
                target_id=f"calm-node:{endpoint}",
                type="calm_endpoint",
                properties={"role": role, "calm_relationship_kind": relation_type},
                provenance=[Provenance(
                    origin="imported", evidence_type="calm_relationship_reference",
                    confidence=1.0,
                )],
            ))

    return GraphSnapshot(
        graph_id=resolved_graph_id,
        snapshot_id=snapshot_id,
        source=source,
        nodes=nodes,
        relationships=relationships,
        warnings=[
            "Imported CALM relationships are represented as first-class relationship nodes.",
            "Endpoint links preserve CALM roles; they are not normalized runtime dependency claims.",
            "Original CALM node and relationship objects are retained in node properties.",
        ],
    )
