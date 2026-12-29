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
    evaluate = sub.add_parser("evaluate", help="Evaluate a JSON policy against a graph snapshot")
    evaluate.add_argument("graph")
    evaluate.add_argument("policy")
    args = parser.parse_args()

    if args.command == "scan":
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
