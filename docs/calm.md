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

Full CALM conformance still requires the complete pinned official CALM 1.3 schema bundle. No remote schema retrieval is performed. Semantic validation currently does not infer interface connectivity, runtime flows, control implementation or architecture risk.
