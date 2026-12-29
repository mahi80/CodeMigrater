import json
import pytest

from codemigrater.cli import main
from codemigrater.models import GraphNode, GraphSnapshot


def write_snapshot(path, snapshot_id, label):
    graph = GraphSnapshot(
        graph_id="repo:cli",
        snapshot_id=snapshot_id,
        source="fixture://cli",
        nodes=[GraphNode(id="service", type="service", label=label)],
    )
    path.write_text(graph.model_dump_json(), encoding="utf-8")


def test_drift_cli_pins_baseline_and_writes_policy_report(tmp_path, monkeypatch):
    baseline = tmp_path / "baseline.json"
    current = tmp_path / "current.json"
    policy = tmp_path / "policy.json"
    output = tmp_path / "report.json"
    write_snapshot(baseline, "approved-1", "Payments")
    write_snapshot(current, "head-2", "Payments API")
    policy.write_text(json.dumps({"drift_rules": [{
        "id": "SERVICE-CHANGE", "entity_kind": "nodes",
        "change_kind": "changed", "entity_type": "service",
        "severity": "warning",
    }]}), encoding="utf-8")
    monkeypatch.setattr("sys.argv", [
        "codemigrater", "drift", str(baseline), str(current),
        "--policy", str(policy), "--out", str(output),
        "--expect-baseline-snapshot-id", "approved-1",
    ])

    with pytest.raises(SystemExit) as exit_info:
        main()
    assert exit_info.value.code == 0

    report = json.loads(output.read_text(encoding="utf-8"))
    assert report["baseline_snapshot_id"] == "approved-1"
    assert report["nodes"]["changed"][0]["severity"] == "warning"


def test_drift_cli_rejects_unexpected_baseline_snapshot_id(tmp_path, monkeypatch):
    baseline = tmp_path / "baseline.json"
    current = tmp_path / "current.json"
    write_snapshot(baseline, "actual", "A")
    write_snapshot(current, "head", "B")
    monkeypatch.setattr("sys.argv", [
        "codemigrater", "drift", str(baseline), str(current),
        "--expect-baseline-snapshot-id", "approved",
    ])

    with pytest.raises(SystemExit, match="does not match"):
        main()
