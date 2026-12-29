"""Deterministic, evidence-aware consolidated governance reporting."""
from __future__ import annotations

from typing import Any

from codemigrater.architecture.compliance import compare_with_calm_baseline
from codemigrater.architecture.drift import classify_drift, compare_snapshots
from codemigrater.calm.importer import calm_document_to_snapshot
from codemigrater.governance.policy import evaluate_policies, validate_policy_document
from codemigrater.models import GraphSnapshot


def build_governance_report(
    graph: GraphSnapshot,
    policy: dict[str, Any],
    *,
    calm_document: dict[str, Any] | None = None,
    node_mapping: dict[str, str] | None = None,
    baseline: GraphSnapshot | None = None,
    current: GraphSnapshot | None = None,
    drift_policy: dict[str, Any] | None = None,
    expected_baseline_snapshot_id: str | None = None,
    baseline_registry: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Combine independent checks without turning missing evidence into a pass."""
    validated_policy = validate_policy_document(policy)
    policy_result = evaluate_policies(graph, validated_policy)
    sections: dict[str, Any] = {
        "architecture_policy": policy_result.model_dump(mode="json"),
    }
    statuses = ["fail" if not policy_result.passed else ("indeterminate" if any(item.severity == "warning" for item in policy_result.findings) else "pass")]

    if calm_document is not None:
        calm_baseline = calm_document_to_snapshot(calm_document)
        calm_result = compare_with_calm_baseline(graph, calm_baseline, node_mapping or {})
        sections["calm_comparison"] = calm_result
        connections = calm_result["expected_connections"]
        mapping_incomplete = bool(calm_result["mapping_errors"]) or any(
            item["status"] != "mapped" for item in calm_result["node_mapping"]
        )
        explicit_mismatch = any(
            item["interface_status"] == "declared_interface_ids_mismatch"
            or "contract_mismatch" in {item["source_contract_status"], item["destination_contract_status"]}
            for item in connections
        )
        if explicit_mismatch:
            statuses.append("fail")
        elif mapping_incomplete or any(
            item["status"] != "runtime_evidence_found"
            or "contract_evidence_missing" in {item["source_contract_status"], item["destination_contract_status"]}
            for item in connections
        ):
            statuses.append("indeterminate")
        else:
            statuses.append("pass")

    if (baseline is None) != (current is None):
        raise ValueError("baseline and current must be supplied together")
    if baseline is not None and current is not None:
        if expected_baseline_snapshot_id and baseline.snapshot_id != expected_baseline_snapshot_id:
            raise ValueError("Baseline snapshot_id does not match expected_baseline_snapshot_id")
        drift_result = compare_snapshots(baseline, current)
        if baseline_registry is not None:
            from codemigrater.architecture.baseline import verify_registered_baseline
            drift_result["baseline_approval"] = verify_registered_baseline(baseline, baseline_registry)
        drift_result = classify_drift(drift_result, drift_policy or {})
        sections["drift"] = drift_result
        severities = [
            item.get("severity", "info")
            for kind in ("nodes", "relationships")
            for change in ("added", "removed", "changed")
            for item in drift_result.get(kind, {}).get(change, [])
        ]
        if any(level in {"error", "critical"} for level in severities):
            statuses.append("fail")
        elif any(level == "warning" for level in severities):
            statuses.append("indeterminate")
        else:
            statuses.append("pass")

    overall = "fail" if "fail" in statuses else (
        "indeterminate" if "indeterminate" in statuses else "pass"
    )
    return {
        "report_version": "1.0.0",
        "graph_id": graph.graph_id,
        "snapshot_id": graph.snapshot_id,
        "status": overall,
        "sections": sections,
        "status_semantics": {
            "pass": "All supplied checks completed without blocking findings.",
            "fail": "At least one supplied check produced an explicit blocking finding.",
            "indeterminate": "Evidence is incomplete or a warning requires human assessment.",
        },
        "limitations": [
            "Only supplied checks are evaluated; omitted CALM or drift inputs are not assessed.",
            "A passing report is not a certification of runtime behavior or full CALM conformance.",
            "CALM runtime connectivity requires explicit runtime provenance; static imports are insufficient.",
            "Drift severity is assigned by configured deterministic policy, not inferred impact.",
        ],
    }
