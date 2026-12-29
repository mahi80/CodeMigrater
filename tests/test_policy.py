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
