# CodeMigrater

**Architecture discovery, CALM modelling, knowledge-graph governance and AI-assisted modernization.**

CodeMigrater is an independent platform for discovering software architecture from client repositories, preserving source evidence, projecting architecture models, validating CALM documents, persisting graph snapshots and enforcing deterministic governance policies.

## Implemented foundation on the feature branch

- Read-only scanner for Python, Java, TypeScript and JavaScript import relationships.
- Repository-scoped, content-addressed graph snapshots with file/line provenance.
- Directory-based architecture projection with traceable source evidence.
- Conservative CALM 1.3 export and offline validation against a locally pinned schema bundle.
- FastAPI API and lightweight HTMX dashboard.
- Deterministic policy gate and high-confidence secret-pattern security gate.
- PostgreSQL durable snapshot store and Gremlin traversal projection.
- Docker Compose for local PostgreSQL and TinkerPop Gremlin Server.
- GitHub Actions CI: lint, unit/API tests, PostgreSQL integration, Gremlin integration, repository policy gate and secret scanning.
- Synthetic banking repository fixture.

## Run locally

```bash
python -m venv .venv
# activate the environment
pip install -e ".[dev,calm]"
export CODEMIGRATER_ALLOWED_ROOTS="$PWD"
uvicorn codemigrater.api:app --reload
```

Open http://127.0.0.1:8000. The API only scans paths under `CODEMIGRATER_ALLOWED_ROOTS`.

Start local graph stores with `docker compose up -d`. Configure `CODEMIGRATER_POSTGRES_DSN` and `CODEMIGRATER_GREMLIN_URL` before using persisted pipeline mode.

## End-to-end API

- `POST /v1/pipeline/scan`: scan repository, produce source graph and architecture projection; optionally persist both to PostgreSQL and Gremlin with `persist: true`.
- `POST /v1/calm/export`: produce a conservative CALM 1.3 architecture document from a source graph.
- `POST /v1/calm/validate`: validate a document against a local CALM schema bundle; remote reference retrieval is disabled.
- `POST /v1/security/scan`: detect selected high-confidence hard-coded credential patterns; secret values are redacted.
- `POST /v1/governance/evaluate`: run deterministic policy rules.
- `POST /v1/storage/snapshot`: persist a supplied source graph snapshot.

## CLI and CI

```bash
codemigrater scan ./examples/banking --out graph.json
codemigrater evaluate graph.json examples/policy.json
python scripts/ci_gate.py . examples/policy.json
python scripts/security_gate.py .
```

## CALM status

The exporter emits CALM 1.3 system/service nodes and a `composed-of` relationship. It does not misrepresent static imports as runtime `connects` relationships; observed dependencies and evidence are retained in CodeMigrater metadata. Full CALM import, control semantics and architecture drift remain planned.

For validation, provide a pinned official CALM 1.3 schema bundle, including all referenced schema files. The repository does not claim conformance from an incomplete schema.

## Important limitations

Static import extraction is heuristic and does not prove runtime communication. Dynamic imports, full AST semantics, package manifests, API contracts, deployment topology and runtime telemetry are not yet covered. Directory-based components are inferred, not proven deployment units.

PostgreSQL is the durable snapshot store; Gremlin is a rebuildable graph projection. The two backends are not a distributed transaction. Neptune IAM/TLS compatibility requires testing against the selected AWS environment.

The initial security gate covers selected credential patterns, not full SAST/SCA/DAST. AI/Bedrock agents, enterprise identity, RBAC, waivers and production deployment are planned. Deterministic policy gates remain authoritative.
