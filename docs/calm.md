# CALM integration

CodeMigrater exports a conservative CALM 1.3 architecture document using the FINOS release schema URI:

`https://calm.finos.org/release/1.3/meta/calm.json`

The initial exporter emits:
- A system node representing the scanned repository boundary.
- Service nodes representing directory-derived components.
- A standard `composed-of` relationship from the system to the discovered components.
- CodeMigrater provenance and observed static dependencies in CALM metadata.

It intentionally does **not** translate static imports into CALM `connects` relationships. An import does not prove a runtime API connection, interface contract or protocol. Those relationships require stronger evidence.

For schema validation, obtain and pin the complete official CALM 1.3 schema bundle (including referenced `core`, `interface`, `control` and `flow` documents) from FINOS. Supply the root schema file to `validate_calm_document`. Do not validate against a draft schema or claim full conformance based only on a partial schema file.


## Semantic validation and import preservation

The CALM validation API now combines the supplied local JSON Schema result with CodeMigrater semantic checks. Semantic checks detect duplicate node/relationship identifiers and dangling references in `composed-of` relationships. They are intentionally conservative and do not replace the official schema or attempt to validate every CALM relationship variant.

The helper `import_calm_document` creates a detached copy of a CALM JSON object without projecting it into a narrower internal model. Unknown fields, vendor extensions and metadata are preserved. This is a lossless document-ingestion primitive, not yet a full CALM-to-CodeMigrater graph importer or round-trip exporter.

Full CALM conformance still requires the complete pinned official CALM 1.3 schema bundle. No remote schema retrieval is performed. Every JSON resource in the bundle is checked as a schema, including resources without `$id`; only resources with a valid `$id` can be registered for URI-based references. Invalid JSON, invalid schema definitions and duplicate schema `$id` values are rejected instead of silently skipped or overwritten. The root schema is not double-registered when it also resides inside the bundle. Semantic validation currently does not infer interface connectivity, runtime flows, control implementation or architecture risk.


## Relationship reference checks and graph import

Semantic validation additionally checks common CALM relationship forms:
- `composed-of` and `deployed-in`: container and member node references.
- `interacts`: actor and participating node references.
- `connects`: source/destination node references and interface IDs declared by those nodes.
- `options`: referenced node and relationship IDs.

These checks are supplemental and intentionally do not claim exhaustive validation of every CALM release or extension. The official, locally pinned schema remains required for structural conformance.

The `POST /v1/calm/import` endpoint converts a semantically checked document into a graph snapshot. CALM nodes and CALM relationships are retained as separate first-class graph nodes with their complete original JSON objects in properties. Endpoint references are represented by role-labelled `calm_endpoint` edges. Alternative options remain preserved as raw relationship data and are not projected as active architecture edges.

This representation is intentionally loss-preserving rather than a claim that every CALM relationship is equivalent to a CodeMigrater dependency edge. The importer is not yet a CALM 1.3 release-conformance certification or a full bidirectional round-trip implementation.


## CALM baseline comparison

Use `POST /v1/calm/compare` with:
- `graph`: a discovered `GraphSnapshot`.
- `calm_document`: the approved CALM architecture JSON.
- `node_mapping`: explicit mapping from each CALM `unique-id` to a discovered graph node ID.

The report identifies mapped and unmapped baseline nodes and evaluates expected CALM `connects` relationships. A connection is considered verified only when the discovered graph contains the same directed endpoint pair with provenance explicitly marked `runtime`. Static import evidence remains `not_verified`, not a pass.

This is a conservative evidence comparison. It does not automatically match nodes by name, prove interface compatibility, or certify complete CALM compliance. Mapping errors and unevaluable relationships are reported separately.

For interface evidence, runtime relationships may optionally carry `source_interfaces` and `destination_interfaces` arrays in their properties. The report compares these declared identifiers with the CALM endpoint interface IDs and distinguishes missing evidence from mismatches. Matching identifiers are not proof of protocol, schema, authentication or behavioral compatibility. Many-to-one mappings are rejected as ambiguous rather than silently accepted.
