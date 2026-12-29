"""Conservative CALM semantic checks and lossless document ingestion."""
from __future__ import annotations

from copy import deepcopy
from typing import Any


def validate_calm_semantics(document: dict[str, Any]) -> list[str]:
    """Check common CALM cross-reference invariants without rewriting input.

    The supplied pinned CALM JSON Schema remains authoritative for structural
    conformance. These checks add repository-independent identity/reference checks.
    """
    if not isinstance(document, dict):
        return ["$: document must be an object"]

    errors: list[str] = []
    nodes = document.get("nodes", [])
    relationships = document.get("relationships", [])
    if not isinstance(nodes, list):
        return ["nodes: must be an array"]
    if not isinstance(relationships, list):
        return ["relationships: must be an array"]

    node_ids: set[str] = set()
    interfaces_by_node: dict[str, set[str]] = {}
    for index, node in enumerate(nodes):
        path = f"nodes.{index}"
        if not isinstance(node, dict):
            errors.append(f"{path}: must be an object")
            continue
        uid = node.get("unique-id")
        if not isinstance(uid, str) or not uid.strip():
            errors.append(f"{path}.unique-id: must be a non-empty string")
            continue
        if uid in node_ids:
            errors.append(f"{path}.unique-id: duplicate identifier '{uid}'")
        node_ids.add(uid)

        interface_ids: set[str] = set()
        interfaces = node.get("interfaces", [])
        if not isinstance(interfaces, list):
            errors.append(f"{path}.interfaces: must be an array")
        else:
            for interface_index, interface in enumerate(interfaces):
                interface_path = f"{path}.interfaces.{interface_index}"
                if not isinstance(interface, dict):
                    errors.append(f"{interface_path}: must be an object")
                    continue
                interface_id = interface.get("unique-id")
                if not isinstance(interface_id, str) or not interface_id.strip():
                    errors.append(f"{interface_path}.unique-id: must be a non-empty string")
                elif interface_id in interface_ids:
                    errors.append(f"{interface_path}.unique-id: duplicate interface identifier '{interface_id}' on node '{uid}'")
                else:
                    interface_ids.add(interface_id)
        interfaces_by_node[uid] = interface_ids

    relationship_ids: set[str] = set()
    for index, relationship in enumerate(relationships):
        path = f"relationships.{index}"
        if not isinstance(relationship, dict):
            errors.append(f"{path}: must be an object")
            continue
        uid = relationship.get("unique-id")
        if not isinstance(uid, str) or not uid.strip():
            errors.append(f"{path}.unique-id: must be a non-empty string")
        elif uid in relationship_ids:
            errors.append(f"{path}.unique-id: duplicate identifier '{uid}'")
        else:
            relationship_ids.add(uid)

        relation_type = relationship.get("relationship-type")
        if not isinstance(relation_type, dict) or len(relation_type) != 1:
            errors.append(f"{path}.relationship-type: must contain exactly one relationship kind")
            continue
        kind, details = next(iter(relation_type.items()))
        base = f"{path}.relationship-type.{kind}"
        if kind in {"composed-of", "deployed-in"}:
            if not isinstance(details, dict):
                errors.append(f"{base}: must be an object")
                continue
            container = details.get("container")
            members = details.get("nodes")
            if not isinstance(container, str) or not container.strip():
                errors.append(f"{base}.container: required non-empty node ID")
            if not isinstance(members, list) or not members:
                errors.append(f"{base}.nodes: must be a non-empty array")
            else:
                for member_index, member in enumerate(members):
                    if not isinstance(member, str) or not member.strip():
                        errors.append(f"{base}.nodes.{member_index}: must be a non-empty node ID")
        elif kind == "interacts":
            if not isinstance(details, dict):
                errors.append(f"{base}: must be an object")
                continue
            actor, members = details.get("actor"), details.get("nodes")
            if not isinstance(actor, str) or not actor.strip():
                errors.append(f"{base}.actor: required non-empty node ID")
            if not isinstance(members, list) or not members:
                errors.append(f"{base}.nodes: must be a non-empty array")
            else:
                for member_index, member in enumerate(members):
                    if not isinstance(member, str) or not member.strip():
                        errors.append(f"{base}.nodes.{member_index}: must be a non-empty node ID")
        elif kind == "connects":
            if not isinstance(details, dict):
                errors.append(f"{base}: must be an object")
                continue
            for endpoint_name in ("source", "destination"):
                endpoint = details.get(endpoint_name)
                endpoint_path = f"{base}.{endpoint_name}"
                if not isinstance(endpoint, dict):
                    errors.append(f"{endpoint_path}: must be an object")
                    continue
                endpoint_node = endpoint.get("node")
                if not isinstance(endpoint_node, str) or not endpoint_node.strip():
                    errors.append(f"{endpoint_path}.node: required non-empty node ID")
                interface_refs = endpoint.get("interfaces", [])
                if not isinstance(interface_refs, list):
                    errors.append(f"{endpoint_path}.interfaces: must be an array")
                else:
                    for interface_index, interface_id in enumerate(interface_refs):
                        if not isinstance(interface_id, str) or not interface_id.strip():
                            errors.append(f"{endpoint_path}.interfaces.{interface_index}: must be a non-empty interface ID")
        elif kind == "options":
            if not isinstance(details, list):
                errors.append(f"{base}: must be an array")
            else:
                for option_index, option in enumerate(details):
                    if not isinstance(option, dict):
                        errors.append(f"{base}.{option_index}: must be an object")
                        continue
                    for ref_kind in ("nodes", "relationships"):
                        refs = option.get(ref_kind, [])
                        if not isinstance(refs, list):
                            errors.append(f"{base}.{option_index}.{ref_kind}: must be an array")

    # Resolve all cross-references after collecting declarations.
    for index, relationship in enumerate(relationships):
        if not isinstance(relationship, dict):
            continue
        relation_type = relationship.get("relationship-type")
        if not isinstance(relation_type, dict) or len(relation_type) != 1:
            continue
        kind, details = next(iter(relation_type.items()))
        base = f"relationships.{index}.relationship-type.{kind}"
        if kind in {"composed-of", "deployed-in"} and isinstance(details, dict):
            refs = [("container", details.get("container"))]
            members = details.get("nodes")
            if isinstance(members, list):
                refs.extend((f"nodes.{i}", value) for i, value in enumerate(members))
            for field, ref in refs:
                if isinstance(ref, str) and ref not in node_ids:
                    errors.append(f"{base}.{field}: unknown node '{ref}'")
        elif kind == "interacts" and isinstance(details, dict):
            refs = [("actor", details.get("actor"))]
            members = details.get("nodes")
            if isinstance(members, list):
                refs.extend((f"nodes.{i}", value) for i, value in enumerate(members))
            for field, ref in refs:
                if isinstance(ref, str) and ref not in node_ids:
                    errors.append(f"{base}.{field}: unknown node '{ref}'")
        elif kind == "connects" and isinstance(details, dict):
            for endpoint_name in ("source", "destination"):
                endpoint = details.get(endpoint_name)
                if not isinstance(endpoint, dict):
                    continue
                endpoint_node = endpoint.get("node")
                if isinstance(endpoint_node, str) and endpoint_node not in node_ids:
                    errors.append(f"{base}.{endpoint_name}.node: unknown node '{endpoint_node}'")
                refs = endpoint.get("interfaces")
                if isinstance(refs, list) and isinstance(endpoint_node, str):
                    declared = interfaces_by_node.get(endpoint_node, set())
                    for interface_index, interface_id in enumerate(refs):
                        if isinstance(interface_id, str) and interface_id not in declared:
                            errors.append(f"{base}.{endpoint_name}.interfaces.{interface_index}: unknown interface '{interface_id}' on node '{endpoint_node}'")
        elif kind == "options" and isinstance(details, list):
            for option_index, option in enumerate(details):
                if not isinstance(option, dict):
                    continue
                for ref_kind in ("nodes", "relationships"):
                    refs = option.get(ref_kind)
                    known = node_ids if ref_kind == "nodes" else relationship_ids
                    if isinstance(refs, list):
                        for ref_index, ref in enumerate(refs):
                            if isinstance(ref, str) and ref not in known:
                                errors.append(f"{base}.{option_index}.{ref_kind}.{ref_index}: unknown {ref_kind[:-1]} '{ref}'")

    return errors


def import_calm_document(document: dict[str, Any]) -> dict[str, Any]:
    """Return a lossless detached copy; unknown extension fields are preserved."""
    if not isinstance(document, dict):
        raise ValueError("CALM document must be an object")
    return deepcopy(document)
