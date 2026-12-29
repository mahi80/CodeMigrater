# CodeMigrater

**Architecture discovery, CALM modelling, knowledge-graph governance and AI-assisted modernization.**

CodeMigrater is an independent platform for discovering software architecture from client repositories, preserving source evidence, validating architecture documents, persisting graph snapshots and enforcing deterministic governance policies.

## Implemented foundation

- Read-only scanner for Python, Java, TypeScript and JavaScript import relationships.
- File/line provenance and JSON graph snapshots.
- CLI and FastAPI endpoints.
- HTMX dashboard for local repository scans.
- Deterministic policy engine with non-zero CI exit on blocking findings.
- PostgreSQL durable snapshot store.
- Gremlin graph projection adapter.
- Optional JSON Schema validation against a caller-supplied, pinned CALM schema.
- Docker Compose for local PostgreSQL and TinkerPop Gremlin Server.
- GitHub Actions lint, tests and policy gate.

## Run locally

```bash
python -m venv .venv
# activate the environment
pip install -e ".[dev,calm]"
export CODEMIGRATER_ALLOWED_ROOTS="$PWD"
uvicorn codemigrater.api:app --reload
```

Open http://127.0.0.1:8000. The API only scans paths under `CODEMIGRATER_ALLOWED_ROOTS`.

Start local graph stores with `docker compose up -d`. Configure `CODEMIGRATER_POSTGRES_DSN` and `CODEMIGRATER_GREMLIN_URL` before calling `POST /v1/storage/snapshot`.

## CLI

```bash
codemigrater scan ./some-repository --out graph.json
codemigrater evaluate graph.json examples/policy.json
```

The CI gate is also executable locally:

```bash
python scripts/ci_gate.py . examples/policy.json
```

## CALM status

The current release includes a schema-validation adapter, not a claim of complete CALM support. Provide a pinned official CALM JSON Schema and validate against it. CALM import/export mapping, control semantics and architecture drift are planned next.

## Important limitations

Static import extraction is heuristic and does not prove runtime communication. Dynamic imports, full AST analysis, package manifests, API contracts, deployment topology and runtime telemetry are not yet covered. PostgreSQL is the durable snapshot store; Gremlin is a rebuildable traversal projection. The two backends are not a distributed transaction. Amazon Neptune authentication and compatibility require target-environment integration tests.

AI/Bedrock agents and production security integrations are planned. Deterministic policy gates remain authoritative; an LLM cannot override them.

See [docs/architecture.md](docs/architecture.md), [docs/storage.md](docs/storage.md) and [docs/roadmap.md](docs/roadmap.md).
