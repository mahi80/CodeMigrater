# Deterministic architecture governance

CodeMigrater governance is rule-driven. A policy is JSON configuration, not LLM output, and cannot be overridden by recommendations.

## Architecture policy rules

The `POST /v1/governance/evaluate` endpoint and `codemigrater evaluate graph.json policy.json` support:

| Rule kind | Required configuration | Behavior |
|---|---|---|
| `forbid_external_dependency` | `specifiers` and/or `prefixes` | Reports matching `references_external` edges |
| `require_node_type` | `node_type` | Fails when the graph has no node of the required type |
| `forbid_relationship_type` | `relationship_type` | Reports every relationship of the prohibited type |
| `require_tests` | none | Requires a discovered path containing `test` or beginning `spec/` |
| `max_source_files` | `maximum` | Fails when source-file node count exceeds the configured maximum |

Each rule has an `id` and optional severity: `info`, `warning`, `error` or `critical`. Error and critical findings block the policy result. Unsupported rule kinds are reported as warnings rather than silently ignored.

## Drift severity policy

Architecture drift uses a separate `drift_rules` array. Each rule requires:
- `id`: stable rule identifier.
- `entity_kind`: `nodes`, `relationships` or `any`.
- `change_kind`: `added`, `removed`, `changed` or `any`.
- `severity`: `info`, `warning`, `error` or `critical`.
- Optional `entity_type`: exact graph entity type.

Rules are evaluated in order; the first match wins. Unmatched changes remain `info`. The output includes the matched rule ID and the baseline/current snapshot IDs. This is explicit policy classification, not a machine-inferred risk score.

Example policy: [`examples/drift-policy.json`](../examples/drift-policy.json).

## Evidence and interpretation

- Findings retain provenance when the triggering graph relationship has evidence.
- Missing evidence must not be interpreted as proof that a control or connection is absent in production.
- Static imports do not prove runtime connectivity.
- A CALM expected connection is only runtime-verified when a directed discovered relationship has provenance origin `runtime`.
- Interface IDs can be compared when runtime relationship properties explicitly contain `source_interfaces` and `destination_interfaces`.
- Opaque interface contract payloads can additionally be compared by exact canonical JSON equality when runtime evidence supplies `source_interface_contracts` and `destination_interface_contracts` maps keyed by interface ID. A missing payload is indeterminate; an explicit payload mismatch is a failure in the consolidated report. This is exact payload comparison, not semantic protocol/schema compatibility.
- Baseline identity is explicit. The drift CLI supports `--expect-baseline-snapshot-id` to fail if the selected baseline file is not the approved snapshot.


Example architecture policy: [`examples/architecture-policy.json`](../examples/architecture-policy.json). It requires a database node and blocks an explicitly named unapproved runtime relationship type; adapt the identifiers to the graph vocabulary used by the target repository.

## Approved baseline registry

For controlled environments, a local JSON registry can pin the exact approved graph and snapshot identity, together with the approver and approval timestamp. The drift CLI verifies this entry before comparing:

```bash
codemigrater drift baseline.json current.json \
  --baseline-registry examples/baseline-registry.json \
  --policy examples/drift-policy.json \
  --out drift-report.json
```

The registry must contain exactly one matching `graph_id` and `snapshot_id`, a non-empty `approved_by`, and an ISO-8601 `approved_at`. The report carries the approval metadata. The checked-in example is illustrative; production teams must maintain the registry through their own reviewed change-control process. This local file is not a distributed approval service or tamper-proof audit ledger.

Example: [`examples/baseline-registry.json`](../examples/baseline-registry.json).

## Consolidated governance report

`POST /v1/governance/report` combines the deterministic architecture-policy evaluation with optional CALM baseline comparison and optional snapshot drift analysis. The request requires `graph` and `policy`; CALM comparison is enabled by supplying `calm_document` and its explicit `node_mapping`; drift analysis is enabled by supplying both `baseline` and `current`. Drift options include `drift_policy`, `expected_baseline_snapshot_id` and `baseline_registry`.

The top-level status is:
- `pass`: every supplied check completed without blocking findings.
- `fail`: at least one supplied check produced an explicit blocking finding (policy error/critical, explicit CALM interface-ID mismatch, or drift error/critical).
- `indeterminate`: evidence is incomplete (for example, a CALM connection lacks runtime evidence or node mapping is incomplete), or drift has warning severity.

Omitted sections are not assessed. This is an aggregation of the existing deterministic checks, not a certification. CALM interface-ID equality is not protocol/schema compatibility, and the report does not infer runtime behavior from static imports.

The same aggregation is available offline through the `codemigrater governance-report GRAPH POLICY` command. Optional flags are `--calm-document`, `--node-mapping`, `--baseline` plus `--current`, `--drift-policy`, `--expect-baseline-snapshot-id`, `--baseline-registry` and `--out`. The command exits with code 0 for pass, 1 for fail and 2 for indeterminate so CI can distinguish a blocking finding from incomplete evidence.
