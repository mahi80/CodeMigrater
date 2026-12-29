"""Deterministic, evidence-preserving snapshot drift comparison."""
from __future__ import annotations

from typing import Any
from codemigrater.models import GraphSnapshot


def _canonical(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: _canonical(value[key]) for key in sorted(value)}
    if isinstance(value, list):
        return [_canonical(item) for item in value]
    return value


def _node_state(node) -> dict[str, Any]:
    return {
        "type": node.type,
        "label": node.label,
        "properties": _canonical(node.properties),
    }


def _relationship_state(rel) -> dict[str, Any]:
    return {
        "source_id": rel.source_id,
        "target_id": rel.target_id,
        "type": rel.type,
        "properties": _canonical(rel.properties),
    }


def _changes(before: dict[str, Any], after: dict[str, Any]) -> list[dict[str, Any]]:
    result = []
    for field in sorted(set(before) | set(after)):
        old = before.get(field)
        new = after.get(field)
        if old != new:
            result.append({"field": field, "before": old, "after": new})
    return result


def compare_snapshots(baseline: GraphSnapshot, current: GraphSnapshot) -> dict[str, Any]:
    """Compare snapshots by stable entity IDs; never infer runtime impact.

    Provenance is attached to each change record. An ID that changes is reported
    as a removal plus an addition; no fuzzy identity matching is attempted.
    """
    if baseline.graph_id != current.graph_id:
        raise ValueError("Snapshots must have the same graph_id")

    before_nodes = {item.id: item for item in baseline.nodes}
    after_nodes = {item.id: item for item in current.nodes}
    before_rels = {item.id: item for item in baseline.relationships}
    after_rels = {item.id: item for item in current.relationships}

    node_added = [
        {"id": key, "state": _node_state(after_nodes[key]),
         "evidence": [p.model_dump(mode="json") for p in after_nodes[key].provenance]}
        for key in sorted(after_nodes.keys() - before_nodes.keys())
    ]
    node_removed = [
        {"id": key, "state": _node_state(before_nodes[key]),
         "evidence": [p.model_dump(mode="json") for p in before_nodes[key].provenance]}
        for key in sorted(before_nodes.keys() - after_nodes.keys())
    ]
    node_changed = []
    for key in sorted(before_nodes.keys() & after_nodes.keys()):
        old_state, new_state = _node_state(before_nodes[key]), _node_state(after_nodes[key])
        changes = _changes(old_state, new_state)
        if changes:
            node_changed.append({
                "id": key, "changes": changes,
                "baseline_evidence": [p.model_dump(mode="json") for p in before_nodes[key].provenance],
                "current_evidence": [p.model_dump(mode="json") for p in after_nodes[key].provenance],
            })

    rel_added = [
        {"id": key, "state": _relationship_state(after_rels[key]),
         "evidence": [p.model_dump(mode="json") for p in after_rels[key].provenance]}
        for key in sorted(after_rels.keys() - before_rels.keys())
    ]
    rel_removed = [
        {"id": key, "state": _relationship_state(before_rels[key]),
         "evidence": [p.model_dump(mode="json") for p in before_rels[key].provenance]}
        for key in sorted(before_rels.keys() - after_rels.keys())
    ]
    rel_changed = []
    for key in sorted(before_rels.keys() & after_rels.keys()):
        old_state, new_state = _relationship_state(before_rels[key]), _relationship_state(after_rels[key])
        changes = _changes(old_state, new_state)
        if changes:
            rel_changed.append({
                "id": key, "changes": changes,
                "baseline_evidence": [p.model_dump(mode="json") for p in before_rels[key].provenance],
                "current_evidence": [p.model_dump(mode="json") for p in after_rels[key].provenance],
            })

    return {
        "report_version": "1.0.0",
        "graph_id": baseline.graph_id,
        "baseline_snapshot_id": baseline.snapshot_id,
        "current_snapshot_id": current.snapshot_id,
        "summary": {
            "nodes_added": len(node_added), "nodes_removed": len(node_removed),
            "nodes_changed": len(node_changed), "relationships_added": len(rel_added),
            "relationships_removed": len(rel_removed), "relationships_changed": len(rel_changed),
        },
        "nodes": {"added": node_added, "removed": node_removed, "changed": node_changed},
        "relationships": {"added": rel_added, "removed": rel_removed, "changed": rel_changed},
        "limitations": [
            "Comparison uses stable entity IDs; changed IDs appear as removal plus addition.",
            "Property changes are observed snapshot differences, not proof of behavioral impact.",
            "Static import relationships do not establish runtime connectivity.",
            "No severity or risk score is inferred by this report.",
        ],
    }


def classify_drift(report: dict[str, Any], policy: dict[str, Any] | None = None) -> dict[str, Any]:
    """Attach deterministic policy severities to drift records.

    Rules match entity_kind (node/relationship), change_kind (added/removed/changed)
    and optional entity_type. First matching rule wins in document order. Unmatched
    changes remain informational; no runtime impact or risk is inferred.
    """
    policy = policy or {}
    rules = policy.get("drift_rules", [])
    if not isinstance(rules, list):
        raise ValueError("drift_rules must be an array")
    for index, rule in enumerate(rules):
        if not isinstance(rule, dict) or not rule.get("id"):
            raise ValueError(f"drift_rules[{index}] requires an id")
        if rule.get("entity_kind") not in {"nodes", "relationships", "any"}:
            raise ValueError(f"drift rule {rule.get('id')} has invalid entity_kind")
        if rule.get("change_kind") not in {"added", "removed", "changed", "any"}:
            raise ValueError(f"drift rule {rule.get('id')} has invalid change_kind")
        if rule.get("severity", "warning") not in {"info", "warning", "error", "critical"}:
            raise ValueError(f"drift rule {rule.get('id')} has invalid severity")
        if rule.get("entity_type") is not None and not isinstance(rule["entity_type"], str):
            raise ValueError(f"drift rule {rule.get('id')} entity_type must be a string")

    classified = 0
    for entity_kind in ("nodes", "relationships"):
        for change_kind in ("added", "removed", "changed"):
            for item in report.get(entity_kind, {}).get(change_kind, []):
                state = item.get("state", {})
                entity_type = state.get("type")
                if change_kind == "changed":
                    entity_type = item.get("current_type") or entity_type
                    if entity_type is None:
                        # The state type is included in the change list when changed.
                        type_change = next((c for c in item.get("changes", []) if c.get("field") == "type"), None)
                        entity_type = (type_change or {}).get("after")
                severity = "info"
                matched_rule = None
                for rule in rules:
                    if rule.get("entity_kind") not in (entity_kind, "any"):
                        continue
                    if rule.get("change_kind") not in (change_kind, "any"):
                        continue
                    expected_type = rule.get("entity_type")
                    if expected_type and expected_type != entity_type:
                        continue
                    severity = rule.get("severity", "warning")
                    matched_rule = rule.get("id")
                    break
                item["severity"] = severity
                item["severity_rule"] = matched_rule
                classified += 1

    report["classification"] = {
        "policy_name": policy.get("name"),
        "classified_changes": classified,
        "unmatched_default": "info",
        "method": "first matching deterministic drift_rules entry",
    }
    report["limitations"].append(
        "Drift severities are policy labels, not inferred runtime impact or quantified risk."
    )
    return report
