import json
import pytest

from codemigrater.cli import main
from codemigrater.models import GraphNode, GraphSnapshot


def write_graph(path, snapshot_id, nodes):
    graph = GraphSnapshot(
        graph_id="repo:governance-cli",
        snapshot_id=snapshot_id,
        source=f"fixture://{snapshot_id}",
        nodes=nodes,
    )
    path.write_text(graph.model_dump_json(), encoding="utf-8")


def test_governance_report_cli_writes_json_and_returns_success(tmp_path, monkeypatch):
    graph_path = tmp_path / "graph.json"
    policy_path = tmp_path / "policy.json"
    output_path = tmp_path / "report.json"
    write_graph(graph_path, "current", [])
    policy_path.write_text(json.dumps({"rules": []}), encoding="utf-8")
    monkeypatch.setattr("sys.argv", [
        "codemigrater", "governance-report", str(graph_path), str(policy_path),
        "--out", str(output_path),
    ])
    with pytest.raises(SystemExit) as exit_info:
        main()
    assert exit_info.value.code == 0
    report = json.loads(output_path.read_text(encoding="utf-8"))
    assert report["status"] == "pass"


def test_governance_report_cli_returns_indeterminate_for_policy_warning(tmp_path, monkeypatch):
    graph_path = tmp_path / "graph.json"
    policy_path = tmp_path / "policy.json"
    write_graph(graph_path, "current", [])
    policy_path.write_text(json.dumps({
        "rules": [{"id": "future", "kind": "unsupported-kind"}],
    }), encoding="utf-8")
    monkeypatch.setattr("sys.argv", [
        "codemigrater", "governance-report", str(graph_path), str(policy_path),
    ])
    with pytest.raises(SystemExit) as exit_info:
        main()
    assert exit_info.value.code == 2


def test_governance_report_cli_returns_failure_for_critical_drift(tmp_path, monkeypatch):
    graph_path = tmp_path / "graph.json"
    baseline_path = tmp_path / "baseline.json"
    current_path = tmp_path / "current.json"
    policy_path = tmp_path / "policy.json"
    drift_policy_path = tmp_path / "drift-policy.json"
    write_graph(graph_path, "current", [])
    write_graph(baseline_path, "base", [GraphNode(id="db", type="database", label="DB")])
    write_graph(current_path, "current", [])
    policy_path.write_text(json.dumps({"rules": []}), encoding="utf-8")
    drift_policy_path.write_text(json.dumps({"drift_rules": [{
        "id": "DB-REMOVED", "entity_kind": "nodes",
        "change_kind": "removed", "entity_type": "database",
        "severity": "critical",
    }]}), encoding="utf-8")
    monkeypatch.setattr("sys.argv", [
        "codemigrater", "governance-report", str(graph_path), str(policy_path),
        "--baseline", str(baseline_path), "--current", str(current_path),
        "--drift-policy", str(drift_policy_path),
    ])
    with pytest.raises(SystemExit) as exit_info:
        main()
    assert exit_info.value.code == 1
