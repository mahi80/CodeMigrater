"""Reference CI gate: scan the checked-out repository and enforce its policy pack."""
from __future__ import annotations
import json
import sys
from pathlib import Path
from codemigrater.discovery.scanner import scan_repository
from codemigrater.governance.policy import evaluate_policies

root = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
policy_path = Path(sys.argv[2] if len(sys.argv) > 2 else "examples/policy.json")
graph = scan_repository(root, max_files=10000)
result = evaluate_policies(graph, json.loads(policy_path.read_text(encoding="utf-8")))
print(json.dumps({
    "snapshot_id": graph.snapshot_id,
    "nodes": len(graph.nodes),
    "relationships": len(graph.relationships),
    "passed": result.passed,
    "findings": [finding.model_dump(mode="json") for finding in result.findings],
}, indent=2))
raise SystemExit(0 if result.passed else 1)
