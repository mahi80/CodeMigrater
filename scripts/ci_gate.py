"""Reference CI gate: scan repository, evaluate policy and write an artifact snapshot."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
from codemigrater.discovery.scanner import scan_repository
from codemigrater.governance.policy import evaluate_policies

parser = argparse.ArgumentParser()
parser.add_argument("repository", nargs="?", default=".")
parser.add_argument("policy", nargs="?", default="examples/policy.json")
parser.add_argument("--out", default="codemigrater-ci-graph.json")
args = parser.parse_args()

graph = scan_repository(Path(args.repository).resolve(), max_files=10000)
Path(args.out).write_text(graph.model_dump_json(indent=2), encoding="utf-8")
policy = json.loads(Path(args.policy).read_text(encoding="utf-8"))
result = evaluate_policies(graph, policy)
print(json.dumps({
    "snapshot_id": graph.snapshot_id,
    "nodes": len(graph.nodes),
    "relationships": len(graph.relationships),
    "passed": result.passed,
    "findings": [finding.model_dump(mode="json") for finding in result.findings],
}, indent=2))
raise SystemExit(0 if result.passed else 1)
