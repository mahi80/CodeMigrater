# Architecture

## Product boundary

CodeMigrater is an independently deployable application. It borrows patterns and integration opportunities from SmartIDE, GraphBuilder and BlueDefence, but does not import their private implementation code at runtime.

## Logical pipeline

1. **Discovery** reads source files without executing them and records file-level import evidence.
2. **Internal graph contract** represents source files, external references, relationships, provenance and immutable snapshots.
3. **Architecture projection** will aggregate source evidence into architecture-level components without deleting source-level detail.
4. **CALM adapter** validates documents against an explicitly supplied CALM schema. The project does not embed an invented CALM schema or claim conformance without a pinned official schema and fixtures.
5. **Graph storage** uses a pluggable adapter. The optional Neo4j writer is an initial persistence implementation; Amazon Neptune support is a later adapter.
6. **Governance** evaluates deterministic, version-controlled policy documents. Only error/critical findings block by default.
7. **AI agents** are planned as advisory interfaces. All proposed actions must pass deterministic policy checks and human approval where configured.

## Provenance

Every statically discovered import relationship records the source file and line. Confidence is a heuristic indicator, not proof of runtime communication. Unresolved imports are represented as external references rather than guessed local edges.

## Security boundaries

- Repository scanning is read-only and never executes source code.
- Symlinks are skipped.
- File count and file-size limits bound resource use.
- The API restricts scan roots to configured allowed directories.
- Policy documents are data, never executable code.
- Secrets are supplied through environment/secret managers, never committed.

## Current limitations

The initial scanner uses conservative language-specific regular expressions. It does not resolve all package managers, dynamic imports, reflection, generated code, runtime traffic or deployment topology. Architecture discovery must report these limits rather than infer certainty.
