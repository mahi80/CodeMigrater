from codemigrater.discovery.scanner import scan_repository
from codemigrater.governance.policy import evaluate_policies


def test_policy_gate_fails_on_forbidden_external_prefix(tmp_path):
    (tmp_path / "main.py").write_text("import unsafe_package.core\n", encoding="utf-8")
    graph = scan_repository(tmp_path)
    result = evaluate_policies(graph, {"rules": [{
        "id": "SEC-1", "kind": "forbid_external_dependency",
        "severity": "error", "prefixes": ["unsafe_package"]
    }]})
    assert not result.passed
    assert result.findings[0].rule_id == "SEC-1"


def test_warning_does_not_block(tmp_path):
    (tmp_path / "main.py").write_text("print('ok')\n", encoding="utf-8")
    graph = scan_repository(tmp_path)
    result = evaluate_policies(graph, {"rules": [{
        "id": "SIZE", "kind": "max_source_files", "severity": "warning", "maximum": 0
    }]})
    assert result.passed


def test_required_node_type_and_forbidden_relationship_type_are_enforced(tmp_path):
    from codemigrater.models import GraphNode, GraphRelationship, GraphSnapshot, Provenance
    graph = GraphSnapshot(
        graph_id="repo:policy", snapshot_id="s1", source="fixture://policy",
        nodes=[GraphNode(id="a", type="service", label="A")],
        relationships=[GraphRelationship(
            id="edge", source_id="a", target_id="a", type="calls",
            provenance=[Provenance(origin="source", evidence_type="fixture")],
        )],
    )
    result = evaluate_policies(graph, {"rules": [
        {"id": "ARCH-1", "kind": "require_node_type", "node_type": "database", "severity": "error"},
        {"id": "ARCH-2", "kind": "forbid_relationship_type", "relationship_type": "calls", "severity": "critical"},
    ]})
    assert result.passed is False
    assert {finding.rule_id for finding in result.findings} == {"ARCH-1", "ARCH-2"}
    assert result.findings[1].evidence[0].evidence_type == "fixture"


def test_policy_validation_requires_rule_specific_fields():
    import pytest
    from codemigrater.governance.policy import validate_policy_document
    with pytest.raises(ValueError, match="node_type"):
        validate_policy_document({"rules": [{"id": "R1", "kind": "require_node_type"}]})
