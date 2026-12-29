# Roadmap

## M0 — Working foundation
- [x] Versioned graph contracts and provenance.
- [x] Read-only bounded discovery for Python, Java, TypeScript and JavaScript import patterns.
- [x] Content-addressed source graph snapshots.
- [x] Directory-based architecture projection with source evidence.
- [x] JSON snapshots, CLI, FastAPI API and HTMX dashboard.
- [x] CALM 1.3 conservative export and local/offline schema validation adapter.
- [x] Deterministic policy evaluation and CI exit codes.
- [x] High-confidence credential scanning as a security gate.
- [x] PostgreSQL durable snapshot/evidence persistence.
- [x] Gremlin graph projection and CI integration test.
- [x] PostgreSQL integration test.
- [x] Synthetic banking repository fixture.
- [x] GitHub Actions lint, unit/API, database, discovery/policy and secret-scan gates.

## M1 — Discovery quality
- [ ] AST-backed extraction for Python, Java and TypeScript.
- [ ] Dependency manifest ingestion (pip, Poetry, npm, Maven, Gradle).
- [ ] Framework/API/entry-point discovery.
- [ ] Service-boundary inference beyond directory heuristics.
- [ ] Incremental scans and stable identity using Git remote identity.
- [ ] Import confidence calibration and unresolved-import review.

## M2 — CALM governance
- [ ] Pin complete official CALM 1.3 schema bundle and upstream fixtures.
- [ ] CALM import and declared-intent graph.
- [ ] Architecture drift detection with confirmed/suspected/unverifiable classification.
- [ ] Controls and metadata mapping with unsupported-field reporting.
- [ ] Validate exports against complete official schema bundle in CI.

## M3 — Graph platform
- [ ] Gremlin traversal/query API and optimized graph queries.
- [ ] PostgreSQL migrations and snapshot retrieval API.
- [ ] Neptune IAM/TLS compatibility tests against target service.
- [ ] Multi-repository/tenant isolation and graph lineage.
- [ ] Projection status, retry and rebuild workflow.

## M4 — Security-as-code and process-as-code
- [ ] SAST/SCA/DAST result ingestion.
- [ ] Policy packs, waivers, severity thresholds and signed evidence.
- [ ] GitHub Actions reusable gate and branch-protection guidance.
- [ ] Requirement/commit/test traceability.
- [ ] Secret scanner tuning, allowlists and SARIF output.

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
