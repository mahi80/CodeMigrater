"""CI security gate for high-confidence credential patterns."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
from codemigrater.security.secrets import scan_secrets

parser = argparse.ArgumentParser()
parser.add_argument("repository", nargs="?", default=".")
parser.add_argument("--out", default="codemigrater-security-report.json")
args = parser.parse_args()
result = scan_secrets(Path(args.repository).resolve())
payload = result.model_dump(mode="json")
Path(args.out).write_text(json.dumps(payload, indent=2), encoding="utf-8")
print(json.dumps({"files_scanned": result.files_scanned,
                  "finding_count": len(result.findings),
                  "findings": [finding.model_dump(mode="json") for finding in result.findings]},
                 indent=2))
raise SystemExit(1 if any(f.severity in {"critical", "high"} for f in result.findings) else 0)
