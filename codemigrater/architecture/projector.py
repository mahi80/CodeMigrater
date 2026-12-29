"""Aggregate file-level source evidence into a separate architecture-level projection."""
from __future__ import annotations
import hashlib
from collections import defaultdict
from codemigrater.models import ArchitectureProjection, GraphNode, GraphRelationship, GraphSnapshot, Provenance


def project_architecture(snapshot: GraphSnapshot) -> ArchitectureProjection:
    file_nodes = {node.id: node for node in snapshot.nodes if node.type == "source_file"}
    path_to_component: dict[str, str] = {}
    component_files: dict[str, list[str]] = defaultdict(list)
    component_labels: dict[str, str] = {}
    for node in file_nodes.values():
        path = str(node.properties.get("path", ""))
        parts = path.split("/")
        component = parts[0] if len(parts) > 1 else "root"
        component_id = "component:" + hashlib.sha256(
            f"{snapshot.graph_id}:{component}".encode()).hexdigest()[:20]
        path_to_component[node.id] = component_id
        component_files[component_id].append(node.id)
        component_labels[component_id] = component
    components = [
        GraphNode(id=component_id, type="software_component", label=component_labels[component_id],
                  properties={"file_count": len(file_ids), "source_node_ids": sorted(file_ids)},
                  provenance=[Provenance(origin="source", evidence_type="directory_aggregation",
                                         confidence=1.0)])
        for component_id, file_ids in sorted(component_files.items())
    ]
    relationships: list[GraphRelationship] = []
    for file_id, component_id in path_to_component.items():
        relationships.append(GraphRelationship(
            id="contains:" + hashlib.sha256(f"{component_id}:{file_id}".encode()).hexdigest()[:20],
            source_id=component_id, target_id=file_id, type="contains_source_file",
            provenance=file_nodes[file_id].provenance))
    grouped: dict[tuple[str, str, str], list[Provenance]] = defaultdict(list)
    for edge in snapshot.relationships:
        source_component = path_to_component.get(edge.source_id)
        if not source_component:
            continue
        target_component = path_to_component.get(edge.target_id)
        if target_component and target_component == source_component:
            continue
        target = target_component or edge.target_id
        kind = "depends_on" if target_component else "references_external"
        grouped[(source_component, target, kind)].extend(edge.provenance)
    for (source, target, kind), evidence in sorted(grouped.items()):
        rel_id = hashlib.sha256(f"{source}:{target}:{kind}".encode()).hexdigest()[:24]
        relationships.append(GraphRelationship(
            id="architecture-rel:" + rel_id, source_id=source, target_id=target, type=kind,
            properties={"evidence_count": len(evidence)}, provenance=evidence))
    return ArchitectureProjection(
        projection_id=hashlib.sha256(f"{snapshot.snapshot_id}:architecture-v1".encode()).hexdigest()[:24],
        source_snapshot_id=snapshot.snapshot_id, components=components, relationships=relationships,
        warnings=["Directory-based aggregation is heuristic; it does not prove deployable service boundaries."])
