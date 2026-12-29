# CodeMigrater

**Evidence-first architecture discovery, CALM modelling, graph snapshots and governance for legacy software modernization.**

CodeMigrater is an independent architecture-discovery workbench. It scans supported repositories without executing source code, preserves file/line evidence, derives an architecture graph, exports conservative CALM 1.3 models, and applies deterministic governance and credential-pattern checks. PostgreSQL stores durable snapshots; Gremlin provides a rebuildable traversal projection.

## What works today

- Bounded, read-only import discovery for Python, Java, TypeScript and JavaScript, with file hashes, snapshot identity and line-level provenance.
- Directory-based architecture projection with evidence links. Directory grouping is a heuristic, not proof of deployed services.
- Conservative CALM 1.3 system/service export. Static imports are not misrepresented as runtime connections.
- Offline CALM validation against a user-supplied, locally pinned schema bundle; remote schema retrieval is disabled.
- FastAPI API and HTMX dashboard, with scan roots constrained by `CODEMIGRATER_ALLOWED_ROOTS`.
- Deterministic governance policies and a non-zero CI gate.
- Selected high-confidence secret-pattern checks with redacted findings and a failing CI gate for high/critical findings.
- PostgreSQL snapshot/evidence store and Gremlin graph projection.
- CI: lint, unit/API tests, PostgreSQL integration, repository policy gate and secret scanning. Gremlin adapter contract tests run in CI; live Gremlin server smoke testing remains a local/integration-environment check.

## Architecture

```text
Source repository (read-only)
        |
        v
Bounded discovery + provenance
        |
        +------> Source graph snapshot
        |                 |
        v                 v
Architecture projection  PostgreSQL (authoritative snapshots)
        |                 |
        +------> CALM     +------> Gremlin (rebuildable projection)
        |
        +------> Governance + security gates
                         |
                         v
                    CI decision
```

PostgreSQL is authoritative. PostgreSQL and Gremlin do not participate in a distributed transaction; Gremlin is rebuildable from persisted snapshots.

## Quick start

Requirements: Python 3.12+ and Docker Compose for local database services.

```bash
git clone https://github.com/mahi80/CodeMigrater.git
cd CodeMigrater
git checkout feat/architecture-discovery-mvp
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\\Scripts\\Activate.ps1
pip install -e ".[dev,calm]"
export CODEMIGRATER_ALLOWED_ROOTS="$PWD"  # PowerShell: $env:CODEMIGRATER_ALLOWED_ROOTS = (Get-Location).Path
uvicorn codemigrater.api:app --reload
```

Open http://127.0.0.1:8000. For persisted pipeline mode, start services with `docker compose up -d` and configure `CODEMIGRATER_POSTGRES_DSN` and `CODEMIGRATER_GREMLIN_URL`; see [docs/storage.md](docs/storage.md).

## End-to-end API

- `POST /v1/pipeline/scan` — discover source, project architecture and optionally persist source and architecture snapshots (`persist: true`).
- `POST /v1/architecture/project` — derive an architecture view from a source graph.
- `POST /v1/calm/export` — export a conservative CALM 1.3 architecture document.
- `POST /v1/calm/validate` — validate against a local CALM schema bundle; remote reference resolution is disabled.
- `POST /v1/security/scan` — scan selected files for supported credential patterns; values are redacted.
- `POST /v1/governance/evaluate` — evaluate deterministic governance rules.
- `POST /v1/storage/snapshot` — persist a supplied graph snapshot.
- `GET /health` — service health.

## CLI and quality gates

```bash
codemigrater scan ./examples/banking --out graph.json
codemigrater evaluate graph.json examples/policy.json
python scripts/ci_gate.py . examples/policy.json
python scripts/security_gate.py .
ruff check --select E4,E7,E9,F codemigrater tests scripts
pytest
```

## CALM compatibility boundary

The exporter emits a conservative CALM 1.3 system/service model and a `composed-of` relationship. It does not infer runtime connectivity from static imports. Observed dependencies and source evidence remain CodeMigrater metadata.

Provide a complete, pinned official CALM 1.3 schema bundle, including referenced files, for schema validation. The repository does not bundle an incomplete schema or claim official-schema conformance without that bundle. CALM import, semantic control mapping and architecture drift detection are not implemented yet.

## Security and operational boundaries

- Source code is parsed as data and is never executed by discovery.
- Scans are bounded and API roots are restricted by `CODEMIGRATER_ALLOWED_ROOTS`.
- CALM schema references are resolved locally only.
- Secret values are not emitted in findings.
- The current scanner is a narrow credential-pattern baseline, not full SAST, SCA, dependency vulnerability analysis or DAST.
- Live Gremlin interoperability, production TLS/IAM, backup/restore, multi-tenant isolation and deployment hardening require environment-specific verification.

## Roadmap

1. AST-backed language parsers and package/dependency manifest ingestion.
2. CALM import, semantic validation and architecture drift reports.
3. Live Gremlin integration suite and graph rebuild/reconciliation tooling.
4. API-contract, deployment and runtime-observation evidence.
5. SAST/SCA integrations, policy waivers, RBAC and tenant isolation.
6. Production deployment profiles, observability, backup/restore and AWS Neptune compatibility.

## Project status

This is an actively developed MVP, not yet a production-certified migration platform. See [Pull Request #1](https://github.com/mahi80/CodeMigrater/pull/1) for the current feature branch and CI evidence.