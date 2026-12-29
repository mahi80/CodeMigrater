# CodeMigrater

**Architecture discovery, CALM modelling, knowledge-graph governance and AI-assisted modernization.**

CodeMigrater is an independent platform targeting enterprise architecture discovery and governance workflows. It is designed to:

1. Discover source-level components and dependencies from client repositories.
2. Preserve evidence and provenance for every discovered relationship.
3. Project source evidence into architecture-level models.
4. Validate architecture documents against an explicitly supplied CALM schema.
5. Persist graph snapshots through pluggable graph stores (Neo4j first; Neptune adapter planned).
6. Evaluate security and process policies as executable CI/CD gates.
7. Integrate AI agents through AWS Bedrock without allowing agents to bypass deterministic policy gates.

## Design principles

- Source observations, declared architecture and runtime observations remain distinct.
- CALM is an interoperability format, not the internal graph database schema.
- Static analysis never claims to prove runtime behaviour.
- Unknown or unsupported CALM constructs are reported, not silently discarded.
- Policy gates fail closed only for explicitly configured mandatory rules.
- Repository scanning is read-only by default and never executes discovered code.

## Status

Initial project bootstrap. The first milestone is a local, read-only discovery pipeline with JSON graph output, policy evaluation and tests. Neo4j, CALM schema validation and Bedrock are optional integration milestones.

See [docs/architecture.md](docs/architecture.md) and [docs/roadmap.md](docs/roadmap.md).
