"""Command-line entry point."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from codemigrater.discovery.scanner import scan_repository
from codemigrater.governance.policy import evaluate_policies


def main() -> None:
    parser = argparse.ArgumentParser(prog="codemigrater")
    sub = parser.add_subparsers(dest="command", required=True)
    scan = sub.add_parser("scan", help="Read-only source discovery")
    scan.add_argument("repository")
    scan.add_argument("--out", default="codemigrater-graph.json")
    scan.add_argument("--max-files", type=int, default=5000)
    drift = sub.add_parser("drift", help="Compare baseline and current graph snapshots")
    drift.add_argument("baseline")
    drift.add_argument("current")
    drift.add_argument("--out", help="Write JSON report to this path instead of stdout")
    drift.add_argument("--policy", help="Optional JSON file containing deterministic drift_rules")
    drift.add_argument("--expect-baseline-snapshot-id", help="Fail unless the supplied baseline has this exact snapshot_id")
    drift.add_argument("--baseline-registry", help="JSON registry requiring an approved graph/snapshot identity")
    reconcile = sub.add_parser("reconcile-gremlin", help="Rebuild Gremlin current state from PostgreSQL")
    reconcile.add_argument("--graph-id", help="Reconcile only this graph identity")
    reconcile.add_argument("--dry-run", action="store_true", help="Count selected snapshots without writing Gremlin")
    evaluate = sub.add_parser("evaluate", help="Evaluate a JSON policy against a graph snapshot")
    evaluate.add_argument("graph")
    evaluate.add_argument("policy")
    governance = sub.add_parser("governance-report", help="Build a consolidated evidence-aware governance report")
    governance.add_argument("graph")
    governance.add_argument("policy")
    governance.add_argument("--calm-document", help="Optional CALM JSON document")
    governance.add_argument("--node-mapping", help="Optional JSON mapping from CALM IDs to discovered node IDs")
    governance.add_argument("--baseline", help="Optional baseline graph snapshot; requires --current")
    governance.add_argument("--current", help="Optional current graph snapshot; requires --baseline")
    governance.add_argument("--drift-policy", help="Optional JSON drift_rules policy")
    governance.add_argument("--expect-baseline-snapshot-id", help="Require this exact baseline snapshot ID")
    governance.add_argument("--baseline-registry", help="Optional approved-baseline registry JSON")
    governance.add_argument("--out", help="Write JSON report to this path instead of stdout")
    args = parser.parse_args()

    if args.command == "drift":
        from codemigrater.models import GraphSnapshot
        from codemigrater.architecture.drift import compare_snapshots, classify_drift
        baseline = GraphSnapshot.model_validate_json(Path(args.baseline).read_text(encoding="utf-8"))
        current = GraphSnapshot.model_validate_json(Path(args.current).read_text(encoding="utf-8"))
        if args.expect_baseline_snapshot_id and baseline.snapshot_id != args.expect_baseline_snapshot_id:
            raise SystemExit("Baseline snapshot_id does not match --expect-baseline-snapshot-id")
        approval = None
        if args.baseline_registry:
            from codemigrater.architecture.baseline import verify_registered_baseline
            registry = json.loads(Path(args.baseline_registry).read_text(encoding="utf-8"))
            approval = verify_registered_baseline(baseline, registry)
        report = compare_snapshots(baseline, current)
        if approval:
            report["baseline_approval"] = approval
        if args.policy:
            policy = json.loads(Path(args.policy).read_text(encoding="utf-8"))
            report = classify_drift(report, policy)
        rendered = json.dumps(report, indent=2, sort_keys=True)
        if args.out:
            Path(args.out).write_text(rendered + "\n", encoding="utf-8")
        else:
            print(rendered)
        raise SystemExit(0)
    elif args.command == "reconcile-gremlin":
        from dataclasses import asdict
        from codemigrater.storage.reconcile import reconcile_from_environment
        result = reconcile_from_environment(graph_id=args.graph_id, dry_run=args.dry_run)
        print(json.dumps(asdict(result), indent=2))
        raise SystemExit(1 if result.failed_graph_ids else 0)
    elif args.command == "governance-report":
        from codemigrater.models import GraphSnapshot
        from codemigrater.architecture.report import build_governance_report
        graph = GraphSnapshot.model_validate_json(Path(args.graph).read_text(encoding="utf-8"))
        policy = json.loads(Path(args.policy).read_text(encoding="utf-8"))
        baseline = GraphSnapshot.model_validate_json(Path(args.baseline).read_text(encoding="utf-8")) if args.baseline else None
        current = GraphSnapshot.model_validate_json(Path(args.current).read_text(encoding="utf-8")) if args.current else None
        calm_document = json.loads(Path(args.calm_document).read_text(encoding="utf-8")) if args.calm_document else None
        node_mapping = json.loads(Path(args.node_mapping).read_text(encoding="utf-8")) if args.node_mapping else None
        drift_policy = json.loads(Path(args.drift_policy).read_text(encoding="utf-8")) if args.drift_policy else None
        baseline_registry = json.loads(Path(args.baseline_registry).read_text(encoding="utf-8")) if args.baseline_registry else None
        report = build_governance_report(
            graph, policy, calm_document=calm_document, node_mapping=node_mapping,
            baseline=baseline, current=current, drift_policy=drift_policy,
            expected_baseline_snapshot_id=args.expect_baseline_snapshot_id,
            baseline_registry=baseline_registry,
        )
        rendered = json.dumps(report, indent=2, sort_keys=True)
        if args.out:
            Path(args.out).write_text(rendered + "\\n", encoding="utf-8")
        else:
            print(rendered)
        raise SystemExit({"pass": 0, "fail": 1, "indeterminate": 2}[report["status"]])
    elif args.command == "scan":
        graph = scan_repository(args.repository, max_files=args.max_files)
        Path(args.out).write_text(graph.model_dump_json(indent=2), encoding="utf-8")
        print(f"Wrote {len(graph.nodes)} nodes and {len(graph.relationships)} relationships to {args.out}")
    else:
        from codemigrater.models import GraphSnapshot
        graph = GraphSnapshot.model_validate_json(Path(args.graph).read_text(encoding="utf-8"))
        policy = json.loads(Path(args.policy).read_text(encoding="utf-8"))
        result = evaluate_policies(graph, policy)
        print(result.model_dump_json(indent=2))
        raise SystemExit(0 if result.passed else 1)


if __name__ == "__main__":
    main()
