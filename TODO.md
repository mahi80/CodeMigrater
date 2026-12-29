# CodeMigrater — Coding Bot Backlog

This is the implementation backlog for the coding bot. Work through the phases in order unless a dependency requires otherwise. Keep changes isolated to this repository; do not modify SmartIDE, GraphBuilder or BlueDefence.

## Working rules

- Work on a dedicated feature branch; never push directly to `main`.
- Preserve read-only source discovery: never execute scanned repository code.
- Keep PostgreSQL as the durable source of truth and Gremlin as a rebuildable projection.
- Keep security and governance gates deterministic. AI suggestions must never override hard policy failures.
- Add tests and documentation with every feature. Do not claim a capability is complete until its acceptance criteria pass.
- Keep secrets, tokens, credentials and private source contents out of logs, reports and test fixtures.
- Use pinned, reproducible dependencies and schema versions. Disable untrusted remote schema resolution.
- Open/update a draft PR with a concise summary, test evidence, limitations and migration notes. Do not merge without explicit maintainer approval.

## Execution plan — agreed priority order

This section is the delivery sequence for the existing backlog. Work top-to-bottom; do not start later product layers while their evidence foundations are incomplete. Keep every item evidence-backed, tested and documented. The draft PR remains unmerged until its acceptance criteria and maintainer review are complete.

### Milestone 0 — Stabilise the current hardening branch
- [ ] Verify both push and pull-request CI workflows on the same latest commit after the requirements parser changes; fix failures before adding more features.
- [ ] Review npm root/transitive lockfile edge resolution and requirements-file parsing for false positives, duplicate identities and malformed-input behavior.
- [ ] Keep README, TODO and PR description aligned with verified implementation; record exact commit and CI run evidence.

**Exit criteria:** latest branch head has green push and PR workflows; no known regression in existing discovery, API, CALM, governance or live Gremlin tests.

### Milestone 1 — Complete source and dependency intelligence
- [x] Add Java AST-backed import discovery using pinned tree-sitter grammar; retain valid imports and emit an explicit warning when malformed syntax prevents complete parsing.
- [x] Add JavaScript and TypeScript AST-backed discovery for static imports, re-exports, literal dynamic imports and require calls, including TSX; latest branch-head push and pull-request CI both passed on `f2238ae`.
- [ ] Preserve JavaScript/TypeScript import and export aliases as separate symbol-level evidence, and improve explicit unresolved/ambiguous resolution states.
- [ ] Add pnpm and Yarn lockfile support with fixtures for supported format versions.
- [ ] Add Gradle version-catalog, multi-project and workspace dependency support.
- [ ] Improve monorepo/workspace package identity and direct/transitive/dev/optional dependency classification.
- [ ] Add adversarial, malformed, large-repository and generated-code fixtures.

**Exit criteria:** supported parser/manifest formats have valid, invalid and ambiguous tests; emitted edges retain provenance; discovery remains deterministic, bounded and read-only.

### Milestone 2 — Complete CALM validation and round-trip confidence
- [ ] Pin and verify a complete official CALM 1.3 schema bundle, including all local references.
- [ ] Expand semantic validation across supported node and relationship variants, identifiers, endpoints and composition rules.
- [ ] Add golden valid/invalid CALM fixtures with path-level expected diagnostics.
- [ ] Add import/export round-trip tests for supported fields and vendor extensions; explicitly document any intentionally lossy mappings.
- [ ] Expand interface and contract comparison tests while keeping exact payload equality distinct from semantic compatibility.

**Exit criteria:** offline schema and semantic validation are reproducible; supported round trips preserve fields/extensions; unsupported semantics are reported rather than guessed.

### Milestone 3 — Prove storage and graph recovery
- [ ] Add live PostgreSQL integration tests for snapshot replacement, rollback, uniqueness and persistence across process restart.
- [ ] Add Gremlin reconnect, timeout, unavailable-server, partial-write and retry tests.
- [ ] Prove reconciliation is idempotent and repairs deleted, stale and incomplete projections from PostgreSQL.
- [ ] Document graph labels, property/index assumptions and tested Gremlin Server compatibility; test Neptune separately before claiming support.
- [ ] Add failure-injection tests proving API outcomes do not claim durable success when persistence/projection steps fail.

**Exit criteria:** PostgreSQL remains authoritative; replay/reconciliation behavior is repeatable; failure states are observable and tested.

### Milestone 4 — Enterprise security and software supply-chain evidence
- [ ] Integrate pinned SAST tooling for supported languages and normalize findings with file/line provenance.
- [ ] Add SCA using lockfile evidence and a documented vulnerability-data refresh policy.
- [ ] Generate CycloneDX or SPDX SBOMs with tool/version and source provenance.
- [ ] Add deterministic severity mapping, expiring waivers, reviewer identity and audit records.
- [ ] Implement authentication, RBAC and server-side authorization tests.
- [ ] Implement tenant isolation across repositories, snapshots, graph namespaces, policies and reports.
- [ ] Complete threat models for scanning, archive/path handling, schema resolution, graph queries and tenant boundaries.

**Exit criteria:** security findings are reproducible and traceable; access-control and cross-tenant denial tests pass; waivers cannot silently bypass blocking policy.

### Milestone 5 — Productise architecture intelligence
- [ ] Build an interactive architecture dashboard for components, dependencies, evidence, hotspots and drift history.
- [ ] Add an evidence-linked modernisation assessment for legacy components, technology risks and dependency concentration.
- [ ] Add phased migration-plan generation as advisory output only; require human approval and deterministic policy checks.
- [ ] Add an enterprise governance view for CALM status, policy violations, approvals and audit evidence.
- [ ] Add exportable assessment and governance reports with clear evidence, confidence and limitation labels.

**Exit criteria:** users can move from a repository scan to an explainable architecture view, prioritised assessment and governed plan without automatic source rewriting.

### Milestone 6 — Production qualification and release
- [ ] Add non-root production images, pinned runtime dependencies and supported deployment profiles.
- [ ] Add structured logs, metrics, tracing, correlation IDs and operational health probes.
- [ ] Add graceful shutdown, bounded jobs, cancellation, rate limits and back-pressure.
- [ ] Define PostgreSQL migrations, backup/restore, retention and tested recovery objectives.
- [ ] Run large-repository, concurrency and resource-exhaustion benchmarks and publish measured limits.
- [ ] Publish deployment, upgrade, rollback, incident and recovery runbooks.
- [ ] Complete an end-to-end release scenario across discovery, persistence, Gremlin, CALM, security, governance, drift and dashboard.
- [ ] Publish a release checklist and supported language/runtime/database compatibility matrix.

**Exit criteria:** clean deployment and recovery are repeatable; operational signals and resource limits are documented; release claims match automated evidence.

### Delivery guardrails
- Do not introduce LLM-driven code changes or automatic migration execution in these milestones.
- AI-generated assessments, if later added, must be advisory, evidence-linked, sandboxed and subject to deterministic policy gates and human approval.
- Do not claim full language coverage, complete SAST/SCA/DAST, CALM conformance, production readiness or Neptune compatibility until the corresponding tests and evidence exist.
- Keep implementation commits scoped; after each milestone, update this backlog, README and draft PR with exact test/CI evidence.

## Phase 1 — Source analysis and dependency intelligence

- [ ] Replace/extend regex-only import extraction with language-aware AST parsers for Python, Java, JavaScript and TypeScript (Python now uses `ast` for valid syntax; Java/JavaScript/TypeScript remain regex-based).
- [ ] Preserve exact file, line, symbol and import evidence for every discovered relationship.
- [ ] Handle aliases, relative imports, re-exports, package namespaces, conditional imports and common dynamic-import patterns; explicitly mark unresolved/ambiguous cases.
- [ ] Expand dependency manifest and lockfile parsing (initial support: pyproject.toml project dependencies/optional groups, requirements*.txt, package.json dependencies/dev/optional/peer, Maven pom.xml, Gradle common configurations, package/version evidence and conservative dependency edges from uv.lock and poetry.lock, and package/version plus unambiguous root/transitive dependency edges from npm package-lock.json v2/v3; pnpm/yarn lockfiles, Gradle dependency catalogs and workspace resolution remain).
- [ ] Model direct, transitive (when lockfile evidence permits), dev and optional dependencies separately; retain version constraints and resolved versions without guessing. Initial direct declarations and selected scopes are represented; transitive and resolved-version evidence is not implemented.
- [ ] Add language/plugin interfaces so parsers can be extended without changing the pipeline contract.
- [ ] Add fixtures for monorepos, workspaces, generated code, symlinks, malformed files, large repositories and adversarial inputs. Basic malformed-manifest warnings and common ecosystem fixtures are now covered.

**Acceptance criteria**

- [ ] Parser tests cover valid, invalid and ambiguous syntax for every supported language.
- [ ] Every graph edge has provenance and a confidence/evidence classification.
- [ ] Discovery remains bounded, deterministic, read-only and does not execute repository code.
- [ ] Snapshot IDs change when relevant source or dependency evidence changes and remain stable for identical inputs under the documented identity rules.

## Phase 2 — CALM import, semantics and architecture drift

- [ ] Complete CALM 1.3 import using a complete, pinned official schema bundle (semantic checks and loss-preserving graph projection added; release-specific conformance and broader mapping verification remain).
- [ ] Validate schema version, node/relation types, identifiers, references and required fields; produce actionable path-level diagnostics (duplicate IDs and common relationship/interface references are checked; full release schema verification remains).
- [ ] Expand semantic checks beyond JSON Schema (duplicate IDs and dangling `composed-of` references are implemented; invalid composition semantics, all relationship variants and policy constraints remain).
- [ ] Preserve unknown vendor extensions safely and round-trip supported CALM documents without silently dropping data (detached lossless document copy implemented; semantic graph round-trip not implemented).
- [x] Add explicit CALM-ID to discovered-node mapping for baseline comparison; reject ambiguous many-to-one mappings and keep static imports separate from runtime evidence. (Automatic source-to-CALM matching remains intentionally unsupported.)
- [x] Implement deterministic baseline-vs-current snapshot drift reports for added/removed/changed nodes and relationships, with before/after values and provenance (interface IDs and optional exact opaque contract-payload comparison are implemented when runtime evidence carries those fields; semantic protocol/schema compatibility and impact classification remain future work).
- [x] Add deterministic drift severity labels and machine-readable JSON output; CLI can pin the expected baseline snapshot ID. (A local JSON baseline registry with exact graph/snapshot identity and approval metadata is implemented; a centrally managed, tamper-evident reviewer workflow and drift severity acceptance thresholds remain.)
- [ ] Add golden CALM fixtures, invalid-document fixtures, round-trip tests and expanded drift regression tests. (Focused importer, semantic, interface-evidence and API regression tests added; full golden release-schema corpus remains.)

**Acceptance criteria**

- [ ] Offline validation works with network access disabled and a pinned, complete schema bundle.
- [ ] Import/export round trips preserve supported fields and extensions.
- [ ] Drift output is deterministic, traceable to evidence and distinguishes observed changes from heuristic changes.

- [x] Add consolidated governance reporting through API and offline CLI, combining policy evaluation, optional CALM comparison and optional drift analysis with explicit pass/fail/indeterminate outcomes. (Missing runtime evidence and incomplete mapping remain indeterminate; this is not a certification.)

## Phase 3 — Gremlin runtime integration and graph reconciliation

- [x] Add a real Gremlin Server integration test profile using the pinned TinkerPop 3.7.3 service in GitHub Actions.
- [x] Add live tests for vertex/edge creation, parameter binding, snapshot replacement, stale-record removal and cleanup; both push and pull-request CI workflows passed on commit `44afb20`.
- [ ] Test reconnects, timeouts, unavailable server, partial writes and retry behavior.
- [x] Implement reconciliation/rebuild from PostgreSQL snapshots into an empty or stale Gremlin graph (CLI + mocked unit coverage; live Gremlin recovery verification remains pending).
- [ ] Define graph schema/index assumptions and document supported Gremlin Server/Neptune compatibility separately.
- [x] Add CI service health checks and bounded startup/readiness waits for the live Gremlin integration step.

**Acceptance criteria**

- [x] Live Gremlin integration suite passes against the pinned local server (both push and pull-request workflows green on `44afb20`).
- [ ] Re-running projection is idempotent and reconciliation repairs missing/stale graph data.
- [ ] Failures are observable and do not falsely report a successful durable snapshot.

## Phase 4 — Security analysis, access control and tenancy

- [ ] Integrate established SAST tooling for supported languages with pinned versions and normalized findings.
- [ ] Add SCA/dependency vulnerability scanning using lockfile/SBOM evidence and a documented vulnerability database update policy.
- [ ] Generate CycloneDX or SPDX SBOMs; attach provenance and scanner versions to reports.
- [ ] Define severity mapping, suppression/waiver workflow, expiry, reviewer identity and audit trail.
- [ ] Implement authentication and RBAC for viewer, analyst, maintainer and administrator roles.
- [ ] Add tenant isolation for repositories, snapshots, graph namespaces, policies, reports and API access.
- [ ] Enforce authorization server-side on every endpoint and background job; test cross-tenant access denial.
- [ ] Add secure secret/config handling, rate limits, request size limits, audit logging and safe error responses.
- [ ] Threat-model the scanner, archive/path handling, schema validation, graph queries and multi-tenant boundaries.

**Acceptance criteria**

- [ ] SAST/SCA findings are reproducible, deduplicated and traceable to source/manifest evidence.
- [ ] RBAC and tenant-isolation tests demonstrate that unauthorized users cannot read or mutate another tenant's data.
- [ ] Security gates fail closed for configured blocking severities while supporting approved, expiring waivers.

## Phase 5 — Production readiness, deployment and operations

- [ ] Provide production Docker images with non-root users, minimal base images, pinned dependencies and health checks.
- [ ] Add deployment profiles and documented reference deployment for a supported environment; keep secrets external to images and source control.
- [ ] Add structured logs, metrics, tracing and correlation IDs across API, scan pipeline, PostgreSQL and Gremlin.
- [ ] Add readiness/liveness probes, graceful shutdown, bounded job execution, cancellation and back-pressure.
- [ ] Define PostgreSQL migrations, backup/restore procedures, retention policies and tested recovery objectives.
- [ ] Document Gremlin rebuild/recovery from PostgreSQL and verify recovery after graph data loss.
- [ ] Add load, concurrency, large-repository and resource-exhaustion tests with documented limits.
- [ ] Add operational runbooks for deployment, upgrade, rollback, incident response and data recovery.
- [ ] Verify TLS, IAM/credential rotation and network boundaries for the selected deployment target; do not claim AWS Neptune support until tested against it.

**Acceptance criteria**

- [ ] A clean environment can be deployed from documented instructions without manual source edits.
- [ ] Backup restore and Gremlin rebuild are demonstrated in automated or repeatable integration tests.
- [ ] Dashboards/alerts expose scan failures, queue depth, latency, storage health and security-gate outcomes.

## Phase 6 — Final end-to-end verification and release

- [ ] Add a single documented end-to-end scenario: scan a fixture repository, build source and architecture graphs, persist PostgreSQL snapshots, project to Gremlin, export and validate CALM, run governance/security gates, compare architecture drift and inspect results in the HTMX UI.
- [ ] Run the full test matrix on the latest commit, including live PostgreSQL and Gremlin integration profiles.
- [ ] Run dependency, container and secret scans on the release candidate.
- [ ] Verify README, API docs, architecture diagrams, configuration reference and known limitations match actual behavior.
- [ ] Publish a release checklist and versioned release notes with supported language/runtime/database matrix.
- [ ] Keep PR draft until all blocking acceptance criteria pass; request maintainer review before merge.

## Deferred / explicitly out of scope until separately approved

- [ ] AI/LLM-assisted modernization recommendations or code transformation agents. If introduced, they must be advisory, sandboxed, evidence-linked and subject to deterministic policy gates and human approval.
- [ ] Automated source-code rewriting or migration execution.
- [ ] Claims of full language coverage, complete SAST/SCA/DAST, production certification or universal cloud graph compatibility without corresponding tests and evidence.

## Governance implementation update

- CALM baseline comparison reports explicit node mappings, expected `connects` relationships, mapping errors and unmapped/unevaluable states.
- Drift severity classification supports ordered policy rules, before/after state, matched rule IDs, expected baseline snapshot ID pinning, and an optional approval registry in both CLI and API.
- `POST /v1/architecture/drift` and the CLI expose the same deterministic comparison/classification engine; an example production-boundary policy is in `examples/drift-policy.json`.
- Runtime connectivity requires relationship provenance with `origin="runtime"`; static imports do not satisfy the expected connection.
- Optional runtime relationship properties `source_interfaces` and `destination_interfaces` are compared with CALM endpoint interface IDs. Missing evidence, mismatches and matching identifiers are distinct. Matching identifiers do not prove protocol/schema compatibility.
- Many-to-one CALM-to-discovered mappings are treated as ambiguous and excluded from evaluation.
- Deterministic policy rules now support `require_node_type` and `forbid_relationship_type` in addition to existing dependency, test-file and source-count rules.
- Focused tests cover interface evidence, ambiguous mappings, architecture policy gates, schema-bundle failure modes and consolidated governance outcomes.
- Commits through `40c76b3` passed both push and pull-request CI workflows, including lint, unit/API tests, repository discovery/policy gate and security-as-code gate. Commit `c33b5b1` adds a live TinkerPop 3.7.3 service and integration step to CI; its first execution is pending.

## Bot progress log

Record each completed phase here with commit SHA, test commands/results, known gaps and PR link. Update checkboxes only when the acceptance criteria are met.