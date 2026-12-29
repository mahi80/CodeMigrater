"""Explicit, reviewable architecture baseline registry."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from codemigrater.models import GraphSnapshot


def verify_registered_baseline(snapshot: GraphSnapshot, registry: dict[str, Any]) -> dict[str, str]:
    """Require an exact graph/snapshot identity with approval metadata."""
    if registry.get("registry_version") != "1":
        raise ValueError("Unsupported baseline registry_version")
    entries = registry.get("baselines")
    if not isinstance(entries, list):
        raise ValueError("Baseline registry baselines must be an array")
    matches = [
        item for item in entries
        if isinstance(item, dict)
        and item.get("graph_id") == snapshot.graph_id
        and item.get("snapshot_id") == snapshot.snapshot_id
    ]
    if len(matches) != 1:
        raise ValueError("Baseline must have exactly one matching registry entry")
    entry = matches[0]
    approved_by = entry.get("approved_by")
    approved_at = entry.get("approved_at")
    if not isinstance(approved_by, str) or not approved_by.strip():
        raise ValueError("Registered baseline requires approved_by")
    if not isinstance(approved_at, str) or not approved_at.strip():
        raise ValueError("Registered baseline requires approved_at")
    try:
        datetime.fromisoformat(approved_at.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("Baseline approved_at must be an ISO-8601 timestamp") from exc
    return {
        "graph_id": snapshot.graph_id,
        "snapshot_id": snapshot.snapshot_id,
        "approved_by": approved_by.strip(),
        "approved_at": approved_at,
        "approval_reference": str(entry.get("approval_reference", "")),
    }
