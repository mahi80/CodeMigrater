# Roadmap

## M0 — Foundation (implemented on feature branch)
- [x] Versioned graph contracts and provenance.
- [x] Read-only bounded discovery for Python, Java, TypeScript and JavaScript import patterns.
- [x] JSON snapshots, CLI and FastAPI API.
- [x] HTMX dashboard for local scans.
- [x] Deterministic policy evaluation and CI exit codes.
- [x] PostgreSQL snapshot/evidence persistence adapter.
- [x] Gremlin graph projection adapter.
- [x] Docker Compose local PostgreSQL and TinkerPop Gremlin Server.
- [x] CALM JSON Schema validation hook using an externally pinned schema.
- [x] Synthetic banking repository fixture.

## M1 — Discovery quality
- [ ] AST-backed extraction for Python, Java and TypeScript.
- [ ] Dependency manifest ingestion (pip, Poetry, npm, Maven, Gradle).
- [ ] Framework/API/entry-point discovery.
- [ ] Architecture component aggregation with source evidence.
- [ ] Incremental scans and stable cross-snapshot identity.

## M2 — CALM architecture
- [ ] Pin official CALM schema version and upstream fixtures.
- [ ] Schema-versioned CALM export mapping.
- [ ] CALM import and declared-intent graph.
- [ ] Architecture drift detection with confirmed/suspected/unverifiable classification.
- [ ] Controls and metadata mapping with unsupported-field reporting.

## M3 — Graph platform
- [ ] Gremlin traversal/query API and optimized graph queries.
- [ ] PostgreSQL migrations and snapshot retrieval API.
- [ ] Neptune IAM/TLS compatibility tests against target service.
- [ ] Multi-repository/tenant isolation and graph lineage.

## M4 — Security-as-code and process-as-code
- [ ] SAST/SCA/DAST result ingestion.
- [ ] Policy packs, waivers, severity thresholds and signed evidence.
- [ ] GitHub Actions reusable gate and branch protection guidance.
- [ ] Requirement/commit/test traceability.

## M5 — AWS Bedrock agents
- [ ] Bedrock model/tool adapter.
- [ ] Architecture and security explanation agents.
- [ ] CALM-grounded answer validation.
- [ ] Human approval and policy-gated remediation.
- [ ] Prompt-injection and agent evaluation suite.

## M6 — Enterprise readiness
- [ ] Authentication, RBAC and tenant isolation.
- [ ] Audit logging, retention and data governance.
- [ ] EKS/Lambda deployment profiles and IAM least privilege.
- [ ] Performance, reliability and security verification.
