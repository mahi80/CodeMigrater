# CodeMigrater

**Evidence-first architecture discovery, CALM modelling, graph snapshots and governance for legacy software modernization.**

CodeMigrater is an independent architecture-discovery workbench. It scans supported repositories without executing source code, preserves file/line evidence, derives an architecture graph, exports conservative CALM 1.3 models, and applies deterministic governance and credential-pattern checks. PostgreSQL stores durable snapshots; Gremlin provides a rebuildable traversal projection.

## What works today

- Bounded, read-only import discovery for Python, Java, TypeScript and JavaScript, with Python AST extraction for valid syntax, explicit regex fallback on Python syntax errors, tree-sitter Java, JavaScript and TypeScript AST import extraction (including TSX), with partial-import warnings on malformed syntax. JS/TS import aliases are not yet emitted as separate symbol-level evidence. File hashes, snapshot identity and line-level provenance. Also reads common Python, npm, Maven and Gradle dependency declarations without executing build tooling, plus package/version evidence from `uv.lock`, `poetry.lock` and npm `package-lock.json` v2/v3. Python lockfile dependency edges are emitted only when the referenced package name resolves unambiguously; npm root and transitive dependency edges are emitted only when the lockfile path resolves uniquely. Declared constraints are not treated as resolved versions.
- Directory-based architecture projection with evidence links. Directory grouping is a heuristic, not proof of deployed services.
- Conservative CALM 1.3 system/service export. Static imports are not misrepresented as runtime connections.
- Offline CALM validation against a user-supplied, locally pinned schema bundle; remote schema retrieval is disabled.
- FastAPI API and HTMX dashboard, with scan roots constrained by `CODEMIGRATER_ALLOWED_ROOTS`.
- Deterministic governance policies, including required architecture node types and prohibited relationship types, with a non-zero CI gate.
- Selected high-confidence secret-pattern checks with redacted findings and a failing CI gate for high/critical findings.
- PostgreSQL snapshot/evidence store and graph-scoped Gremlin projection, with a PostgreSQL-backed Gremlin reconciliation CLI.
- CALM document import preserving node, relationship, metadata and extension payloads in an internal graph representation.
- CALM baseline comparison using explicit identity mappings; runtime connectivity requires runtime-provenance evidence.
- Interface-ID evidence comparison, optional exact opaque interface-contract payload comparison, and policy-classified architecture drift reports.
- Optional approved-baseline registry checks with exact graph/snapshot identity and approval metadata.
- Consolidated governance report with explicit pass/fail/indeterminate semantics; missing runtime evidence never becomes a pass.
- CI: lint, unit/API tests, PostgreSQL integration, live Gremlin Server projection/replacement integration, repository policy gate and secret scanning. The live Gremlin test uses a disposable TinkerPop 3.7.3 service in CI; Amazon Neptune TLS/IAM compatibility remains separately unverified.

## Architecture

The diagram below describes the implemented MVP workflow. Dashed boundaries indicate optional or separately configured capabilities. It deliberately distinguishes static source evidence from runtime architecture: CodeMigrater does not infer live service-to-service communication from import statements.

```mermaid
flowchart TB
    subgraph Inputs["Inputs and user interfaces"]
        SRC["Source repository<br/>read-only"]
        USER["Engineer / CI pipeline"]
        UI["HTMX dashboard"]
        CLI["CLI"]
    end

    subgraph App["CodeMigrater application"]
        API["FastAPI API"]
        PIPE["Scan pipeline<br/>bounded orchestration"]
        DISC["Discovery scanner<br/>Python · Java · JS · TypeScript"]
        SG["Source graph snapshot<br/>files · imports · unresolved refs<br/>hashes · line provenance"]
        PROJ["Architecture projector<br/>directory-based heuristic"]
        AG["Architecture graph<br/>components · evidence links"]
        CALM["CALM 1.3 exporter / validator<br/>local pinned schema bundle"]
        SEC["Credential-pattern scanner<br/>redacted findings"]
        GOV["Deterministic governance<br/>policy evaluation"]
        RESULT["Scan results and gate decision"]
    end

    subgraph Persistence["Persistence and graph projection"]
        PG[("PostgreSQL<br/>authoritative snapshots<br/>evidence and metadata")]
        GR[("Gremlin Server<br/>rebuildable graph projection")]
    end

    USER --> UI
    USER --> CLI
    UI <--> API
    CLI --> PIPE
    API --> PIPE
    SRC --> DISC
    PIPE --> DISC
    DISC --> SG
    SG --> PROJ
    PROJ --> AG
    AG --> CALM
    SG --> SEC
    AG --> GOV
    SEC --> GOV
    CALM --> RESULT
    GOV --> RESULT
    SG --> PG
    AG --> PG
    SG -. projection .-> GR
    AG -. projection .-> GR
    PG -. rebuild source .-> GR
    RESULT --> API
    RESULT --> UI

    classDef primary fill:#e8f1ff,stroke:#3569a8,color:#15263d
    classDef store fill:#edf7ed,stroke:#49834b,color:#18351a
    classDef guard fill:#fff4df,stroke:#b17a20,color:#49320c
    class API,PIPE,DISC,SG,PROJ,AG primary
    class PG,GR store
    class SEC,GOV,CALM guard
```

### Architecture boundaries

- **Read-only discovery:** scanned source is treated as data and is never executed. File count and size limits bound work; symlinks are skipped and API roots are restricted by `CODEMIGRATER_ALLOWED_ROOTS`.
- **Evidence-first modelling:** source relationships retain file/line provenance and content hashes. Unresolved imports remain external references rather than guessed local dependencies.
- **Heuristic architecture projection:** top-level directory grouping creates logical components and evidence links. It is not proof of deployable service boundaries or runtime connectivity.
- **Persistence of record:** PostgreSQL is authoritative. Gremlin is a rebuildable traversal projection; writes to the two stores are not a distributed transaction.
- **CALM boundary:** export is conservative. Static imports are not emitted as runtime `connects` relationships. Validation uses a complete, locally supplied and pinned CALM schema bundle; remote schema retrieval is disabled.
- **Deterministic controls:** governance policies and credential-pattern checks produce findings and CI gate outcomes. The current credential scanner is not full SAST or SCA.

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
- `POST /v1/calm/validate` — validate against a local CALM schema bundle and supplemental semantic checks; remote reference resolution is disabled.
- `POST /v1/calm/import` — import CALM documents into a loss-preserving internal graph representation.
- `POST /v1/calm/compare` — compare discovered architecture with a CALM baseline using explicit node mappings.
- `POST /v1/architecture/drift` — compare baseline/current snapshots and optionally apply deterministic severity rules.
- `POST /v1/security/scan` — scan selected files for supported credential patterns; values are redacted.
- `POST /v1/governance/evaluate` — evaluate deterministic governance rules.
- `POST /v1/governance/report` — combine architecture policy, optional CALM comparison and optional baseline/current drift into one evidence-aware report (`pass`, `fail` or `indeterminate`).
- `POST /v1/storage/snapshot` — persist a supplied graph snapshot.
- `GET /health` — service health.

## CLI and quality gates

Compare two snapshots and produce an evidence-linked architecture drift report:

```bash
codemigrater drift baseline.json current.json --out drift-report.json
```

Run `codemigrater governance-report graph.json policy.json --out governance-report.json` for the same aggregate report offline; optional flags add CALM and drift comparisons. Exit codes are 0 (pass), 1 (fail) and 2 (indeterminate). See [docs/storage.md](docs/storage.md) for drift semantics and [docs/governance.md](docs/governance.md) for report usage and limitations.


Rebuild the current Gremlin projection from the latest durable PostgreSQL snapshots:

```bash
codemigrater reconcile-gremlin --dry-run
codemigrater reconcile-gremlin
codemigrater reconcile-gremlin --graph-id "repo:payments"
```

See [docs/storage.md](docs/storage.md) for reconciliation behavior and recovery limits.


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

Provide a complete, pinned official CALM 1.3 schema bundle, including referenced files, for schema validation. The repository does not bundle an incomplete schema or claim official-schema conformance without that bundle. CALM import and baseline comparison are implemented as conservative internal representations; full bidirectional round-trip and exhaustive release conformance remain outstanding. Drift comparison supports policy labels, not inferred risk scores.

## Security and operational boundaries

- Source code is parsed as data and is never executed by discovery.
- Scans are bounded and API roots are restricted by `CODEMIGRATER_ALLOWED_ROOTS`.
- CALM schema references are resolved locally only.
- Secret values are not emitted in findings.
- The current scanner is a narrow credential-pattern baseline, not full SAST, SCA, dependency vulnerability analysis or DAST.
- Live Gremlin interoperability, production TLS/IAM, backup/restore, multi-tenant isolation and deployment hardening require environment-specific verification.

## Roadmap

1. AST-backed language parsers and expanded package/dependency manifest and lockfile ingestion.
2. Complete CALM 1.3 release-schema verification, bidirectional round-trip and deeper interface/contract validation.
3. Live Gremlin integration suite and graph rebuild/reconciliation tooling.
4. API-contract, deployment and runtime-observation evidence.
5. SAST/SCA integrations, policy waivers, RBAC and tenant isolation.
6. Production deployment profiles, observability, backup/restore and AWS Neptune compatibility.

## Project status

This is an actively developed MVP, not yet a production-certified migration platform. See [Draft Pull Request #2](https://github.com/mahi80/CodeMigrater/pull/2) for current hardening, governance changes, limitations and CI evidence.
