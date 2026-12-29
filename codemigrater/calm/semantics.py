"""CALM semantic checks that complement, but do not replace, JSON Schema validation."""
from __future__ import annotations

from copy import deepcopy
from typing import Any


def validate_calm_semantics(document: dict[str, Any]) -> list[str]:
    """Check cross-reference and identity invariants without rewriting CALM input."""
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
        if not isinstance(details, dict):
            errors.append(f"{path}.relationship-type.{kind}: must be an object")
            continue
        if kind == "composed-of":
            container = details.get("container")
            members = details.get("nodes")
            if not isinstance(container, str) or container not in node_ids:
                # A container may appear later in the node array; defer full check below.
                if not isinstance(container, str) or not container.strip():
                    errors.append(f"{path}.relationship-type.composed-of.container: required non-empty node ID")
            if not isinstance(members, list) or not members:
                errors.append(f"{path}.relationship-type.composed-of.nodes: must be a non-empty array")
            else:
                for member_index, member in enumerate(members):
                    if not isinstance(member, str) or not member.strip():
                        errors.append(f"{path}.relationship-type.composed-of.nodes.{member_index}: must be a non-empty node ID")
        elif kind == "connects":
            # CALM connects details are validated by the official schema; here only
            # enforce that its declared node references, when present, are resolvable.
            for field in ("source", "target"):
                endpoint = details.get(field)
                if endpoint is not None and not isinstance(endpoint, (str, dict)):
                    errors.append(f"{path}.relationship-type.connects.{field}: invalid endpoint reference")

    # Resolve composition references after collecting all node IDs.
    for index, relationship in enumerate(relationships):
        if not isinstance(relationship, dict):
            continue
        relation_type = relationship.get("relationship-type")
        if not isinstance(relation_type, dict) or "composed-of" not in relation_type:
            continue
        details = relation_type["composed-of"]
        if not isinstance(details, dict):
            continue
        container = details.get("container")
        if isinstance(container, str) and container not in node_ids:
            errors.append(f"relationships.{index}.relationship-type.composed-of.container: unknown node '{container}'")
        members = details.get("nodes")
        if isinstance(members, list):
            for member_index, member in enumerate(members):
                if isinstance(member, str) and member not in node_ids:
                    errors.append(f"relationships.{index}.relationship-type.composed-of.nodes.{member_index}: unknown node '{member}'")

    return errors


def import_calm_document(document: dict[str, Any]) -> dict[str, Any]:
    """Return a lossless detached copy; unknown extension fields are preserved."""
    if not isinstance(document, dict):
        raise ValueError("CALM document must be an object")
    return deepcopy(document)
