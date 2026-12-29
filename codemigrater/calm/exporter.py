"""Conservative CALM 1.3 export from an architecture projection.

Only the standard CALM system/service nodes and composed-of relationship are emitted.
Static source imports are retained as CodeMigrater metadata, not misrepresented as
runtime communication or API-level CALM connects relationships.
"""
from __future__ import annotations
from codemigrater.models import ArchitectureProjection, GraphSnapshot


CALM_SCHEMA = "https://calm.finos.org/release/1.3/meta/calm.json"


def export_calm(snapshot: GraphSnapshot, projection: ArchitectureProjection) -> dict:
    if projection.source_snapshot_id != snapshot.snapshot_id:
        raise ValueError("Architecture projection does not belong to the supplied source snapshot")
    system_id = "codemigrater-system-" + snapshot.graph_id.split(":")[-1]
    nodes = [{
        "unique-id": system_id,
        "node-type": "system",
        "name": "Discovered application",
        "description": "Application boundary inferred from the scanned repository.",
    }]
    for component in projection.components:
        nodes.append({
            "unique-id": component.id.replace(":", "-"),
            "node-type": "service",
            "name": component.label,
            "description": (
                f"Source-derived component containing "
                f"{component.properties.get('file_count', 0)} source files. "
                "Boundary is inferred from repository directory structure."
            ),
            "metadata": {
                "codemigrater-component-id": component.id,
                "source-node-ids": component.properties.get("source_node_ids", []),
            },
        })
    component_ids = [component.id.replace(":", "-") for component in projection.components]
    relationships = []
    if component_ids:
        relationships.append({
            "unique-id": "codemigrater-composition-" + projection.projection_id,
            "description": "The discovered application contains the source-derived components.",
            "relationship-type": {
                "composed-of": {"container": system_id, "nodes": component_ids}
            },
        })
    dependencies = []
    for edge in projection.relationships:
        if edge.type in {"depends_on", "references_external"}:
            dependencies.append({
                "source": edge.source_id,
                "target": edge.target_id,
                "relationship": edge.type,
                "evidence": [p.model_dump(mode="json") for p in edge.provenance],
            })
    return {
        "$schema": CALM_SCHEMA,
        "nodes": nodes,
        "relationships": relationships,
        "metadata": {
            "codemigrater": {
                "source-snapshot-id": snapshot.snapshot_id,
                "projection-id": projection.projection_id,
                "discovery-kind": "static-source-analysis",
                "limitations": [
                    "Directory-based components are heuristic, not proven deployment boundaries.",
                    "Static imports do not prove runtime communication.",
                    "Observed source dependencies are retained here as metadata, not CALM runtime relationships.",
                ],
                "observed-source-dependencies": dependencies,
            }
        },
    }
