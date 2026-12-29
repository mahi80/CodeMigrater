import pytest

from codemigrater.architecture.baseline import verify_registered_baseline
from codemigrater.models import GraphSnapshot


def snapshot():
    return GraphSnapshot(
        graph_id="repo:payments", snapshot_id="approved-2026-12",
        source="fixture://payments", nodes=[],
    )


def registry():
    return {
        "registry_version": "1",
        "baselines": [{
            "graph_id": "repo:payments",
            "snapshot_id": "approved-2026-12",
            "approved_by": "architecture-board",
            "approved_at": "2026-12-20T10:00:00Z",
            "approval_reference": "ADR-042",
        }],
    }


def test_registry_returns_audit_approval_metadata():
    approval = verify_registered_baseline(snapshot(), registry())
    assert approval["approved_by"] == "architecture-board"
    assert approval["approval_reference"] == "ADR-042"


def test_registry_rejects_unregistered_snapshot():
    with pytest.raises(ValueError, match="exactly one"):
        verify_registered_baseline(
            snapshot(),
            {"registry_version": "1", "baselines": []},
        )


def test_registry_rejects_missing_approval_identity():
    data = registry()
    data["baselines"][0]["approved_by"] = " "
    with pytest.raises(ValueError, match="approved_by"):
        verify_registered_baseline(snapshot(), data)


def test_registry_rejects_invalid_approval_timestamp():
    data = registry()
    data["baselines"][0]["approved_at"] = "last Tuesday"
    with pytest.raises(ValueError, match="ISO-8601"):
        verify_registered_baseline(snapshot(), data)
