"""Small deterministic policy gate. Rules are configuration, not LLM output."""
from __future__ import annotations

from typing import Any
from codemigrater.models import GraphSnapshot, PolicyFinding, PolicyResult


def evaluate_policies(graph: GraphSnapshot, policy: dict[str, Any]) -> PolicyResult:
    findings: list[PolicyFinding] = []
    rules = policy.get("rules", [])
    for rule in rules:
        rule_id = str(rule.get("id", "unnamed"))
        severity = rule.get("severity", "error")
        kind = rule.get("kind")
        if kind == "forbid_external_dependency":
            blocked = set(rule.get("specifiers", []))
            for rel in graph.relationships:
                specifier = str(rel.properties.get("specifier", ""))
                if rel.type == "references_external" and (
                    specifier in blocked or any(specifier.startswith(p) for p in rule.get("prefixes", []))
                ):
                    findings.append(PolicyFinding(
                        rule_id=rule_id, severity=severity,
                        message=f"External dependency is prohibited: {specifier}",
                        subject=rel.source_id,
                        evidence=rel.provenance,
                    ))
        elif kind == "require_node_type":
            required_type = str(rule.get("node_type", ""))
            if required_type and not any(node.type == required_type for node in graph.nodes):
                findings.append(PolicyFinding(
                    rule_id=rule_id, severity=severity,
                    message=f"Required architecture node type is missing: {required_type}",
                    subject=graph.graph_id,
                ))
        elif kind == "forbid_relationship_type":
            forbidden_type = str(rule.get("relationship_type", ""))
            for rel in graph.relationships:
                if forbidden_type and rel.type == forbidden_type:
                    findings.append(PolicyFinding(
                        rule_id=rule_id, severity=severity,
                        message=f"Relationship type is prohibited: {forbidden_type}",
                        subject=rel.id, evidence=rel.provenance,
                    ))
        elif kind == "require_tests":
            paths = [str(n.properties.get("path", "")).lower() for n in graph.nodes]
            if not any("test" in p or p.startswith("spec/") for p in paths):
                findings.append(PolicyFinding(rule_id=rule_id, severity=severity,
                    message="No test/spec source files were discovered.", subject=graph.graph_id))
        elif kind == "max_source_files":
            actual = sum(n.type == "source_file" for n in graph.nodes)
            maximum = int(rule.get("maximum", 0))
            if maximum > 0 and actual > maximum:
                findings.append(PolicyFinding(rule_id=rule_id, severity=severity,
                    message=f"Source file count {actual} exceeds configured maximum {maximum}.",
                    subject=graph.graph_id))
        else:
            findings.append(PolicyFinding(rule_id=rule_id, severity="warning",
                message=f"Unsupported policy kind: {kind}", subject=graph.graph_id))
    blocking = {"error", "critical"}
    passed = not any(f.severity in blocking for f in findings)
    return PolicyResult(passed=passed, findings=findings, evaluated_rules=len(rules))


def validate_policy_document(document: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(document.get("rules", []), list):
        raise ValueError("Policy document 'rules' must be an array")
    for index, rule in enumerate(document.get("rules", [])):
        if not isinstance(rule, dict) or not rule.get("id") or not rule.get("kind"):
            raise ValueError(f"Policy rule at index {index} requires id and kind")
        if rule.get("severity", "error") not in {"info", "warning", "error", "critical"}:
            raise ValueError(f"Policy rule {rule.get('id')} has invalid severity")
        if rule["kind"] == "require_node_type" and not isinstance(rule.get("node_type"), str):
            raise ValueError(f"Policy rule {rule.get('id')} requires a string node_type")
        if rule["kind"] == "forbid_relationship_type" and not isinstance(rule.get("relationship_type"), str):
            raise ValueError(f"Policy rule {rule.get('id')} requires a string relationship_type")
    return document
