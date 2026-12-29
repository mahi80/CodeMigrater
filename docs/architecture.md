# Architecture

## Product boundary

CodeMigrater is an independently deployable application. It borrows patterns and integration opportunities from SmartIDE, GraphBuilder and BlueDefence, but does not import their private implementation code at runtime.

## Logical pipeline

1. **Discovery** reads source files and supported dependency manifests without executing source or build tooling. Python imports use the standard-library AST parser when syntax is valid; Java, JavaScript and TypeScript imports remain pattern-based. Manifest evidence currently covers `pyproject.toml`, `requirements.txt`, `package.json`, Maven `pom.xml`, and Gradle `implementation`, `api`, `compileOnly`, `runtimeOnly`, `testImplementation`, `testRuntimeOnly` and `annotationProcessor` declarations.
2. **Source graph** stores file nodes, external import observations, declared dependency nodes, manifest-to-dependency relationships, provenance and content-addressed snapshots. Manifest constraints are declarations, not resolved versions; transitive dependency graphs are not inferred.
3. **Architecture projection** aggregates files by top-level directory into logical components. It preserves links to source-file IDs and dependency evidence. This grouping is explicitly heuristic and is not presented as proof of deployable service boundaries.
4. **CALM adapter** validates documents against an explicitly supplied CALM schema. Complete CALM import/export mapping is planned after the official schema version and fixture set are pinned.
5. **Graph persistence** stores durable snapshot payloads and normalized rows in PostgreSQL, and projects nodes/edges into a Gremlin graph for traversal. PostgreSQL is the durable record; Gremlin is rebuildable. These writes are not a distributed transaction.
6. **Governance** evaluates deterministic, version-controlled policy documents. Error and critical findings block by default; warning and info findings do not.
7. **AI agents** are planned as advisory interfaces. All proposed actions must pass deterministic policy checks and human approval where configured.

## Main API workflow

`POST /v1/pipeline/scan` accepts a repository root and optional persistence backends. It returns the source snapshot and architecture projection. With `persist: true`, it writes both graph levels to the configured PostgreSQL and/or Gremlin stores.

## Provenance and identity

- Source file and relationship IDs are scoped to a repository identity derived from the canonical local root path.
- Snapshot IDs include node properties and relationship evidence, including source content hashes.
- Every statically discovered import relationship records source file and line.
- Confidence is heuristic, not proof of runtime communication.
- Unresolved imports are represented as external references rather than guessed local edges.

The current root-path repository identity is stable within a workspace, but not yet portable across different clone paths. Git remote identity and tenant-aware identity are planned.

## Security boundaries

- Repository scanning is read-only and never executes source code.
- Symlinks are skipped.
- File count and file-size limits bound resource use.
- The API restricts scan roots to configured allowed directories.
- Policy documents are data, never executable code.
- Secrets are supplied through environment/secret managers, never committed.

## Current limitations

The scanner uses Python AST for valid Python syntax and regex fallback for invalid Python files; Java, JavaScript and TypeScript imports still use conservative patterns. Manifest discovery currently reads common top-level files, including `uv.lock` and `poetry.lock` package/version records. Python `uv.lock`/`poetry.lock` and npm `package-lock.json` v2/v3 package records and conservative dependency edges are included only for unambiguous package-name matches; pnpm/yarn lockfiles, all workspace formats and complete transitive resolution remain unsupported. It does not resolve all dynamic imports, reflection, generated code, runtime traffic or deployment topology. Architecture discovery must report these limits rather than infer certainty.
