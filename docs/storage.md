# Graph persistence

## PostgreSQL

PostgreSQL is the durable snapshot and evidence store. The adapter creates:
- `cm_graph_snapshots`: immutable/versioned snapshot payload and metadata.
- `cm_graph_nodes`: normalized node rows scoped to a snapshot.
- `cm_graph_relationships`: normalized relationship rows scoped to a snapshot.

Configure `CODEMIGRATER_POSTGRES_DSN`. Each distinct snapshot ID preserves a separate historical snapshot. Rewriting an existing snapshot ID replaces its payload and normalized node/relationship rows in one PostgreSQL transaction; rows removed from the replacement are deleted. Treat snapshot IDs as immutable identifiers at the application level and use a new ID for a new point-in-time snapshot.

## Gremlin

Gremlin is the traversal-oriented graph projection. Configure `CODEMIGRATER_GREMLIN_URL` and optionally `CODEMIGRATER_GREMLIN_TRAVERSAL_SOURCE`.

The adapter targets a Gremlin Server-compatible endpoint. It replaces the current node/edge projection for one `graph_id`, with all cleanup and lookup operations scoped to that graph identity. Repeated writes are replayable, but a multi-request Gremlin projection is not atomic: a failure can leave a partial projection until the write is retried or rebuilt from PostgreSQL. Local TinkerPop Gremlin Server is used for development. Amazon Neptune compatibility, TLS/IAM authentication and production traversal behavior require a dedicated integration test against the selected Neptune engine/version.

## Consistency

The two stores are not a distributed transaction. PostgreSQL is the durable source of snapshot payloads; Gremlin is a rebuildable projection. Production orchestration should record projection status and retry Gremlin writes from PostgreSQL after transient failures. PostgreSQL replacement of a snapshot's normalized rows is transactional; Gremlin is a replaceable projection and must never be treated as the system of record.


## Reconciliation and rebuild

PostgreSQL stores the durable snapshot history. Gremlin represents the latest known projection for each `graph_id`. Reconciliation selects the newest PostgreSQL snapshot per graph identity (ordered by `created_at`, then `snapshot_id`) and replaces that graph's Gremlin projection.

Configure both `CODEMIGRATER_POSTGRES_DSN` and `CODEMIGRATER_GREMLIN_URL`, then run:

```bash
codemigrater reconcile-gremlin --dry-run
codemigrater reconcile-gremlin
codemigrater reconcile-gremlin --graph-id "repo:payments"
```

The dry run reads PostgreSQL and reports how many graph identities would be selected; it does not connect to or modify Gremlin. A normal run continues across graph identities when one projection fails, reports failed graph IDs, and exits non-zero if any failed. Re-running is safe because each graph projection is replaced from the selected durable snapshot.

This operation is not a distributed transaction and does not provide an atomic whole-graph swap. During a failed projection, a graph may be partially populated until the next successful reconciliation. Run reconciliation after Gremlin data loss, deployment changes, or detected projection inconsistency.


## Snapshot drift reports

Compare two serialized `GraphSnapshot` JSON files from the same `graph_id`:

```bash
codemigrater drift baseline.json current.json --out drift-report.json
```

The deterministic JSON report lists added, removed and changed nodes and relationships. Changes include before/after values and the provenance attached to the baseline and current entities. The comparison uses entity IDs as identity; it deliberately does not fuzzy-match renamed entities. By default it assigns no severity and does not infer runtime impact. Static import evidence must not be interpreted as proof of runtime connectivity.

An optional policy file can attach explicit severity labels:

```json
{
  "name": "production-boundaries",
  "drift_rules": [
    {
      "id": "DB-REMOVED",
      "entity_kind": "nodes",
      "change_kind": "removed",
      "entity_type": "database",
      "severity": "critical"
    },
    {
      "id": "SERVICE-CHANGE",
      "entity_kind": "nodes",
      "change_kind": "changed",
      "entity_type": "service",
      "severity": "warning"
    }
  ]
}
```

Run `codemigrater drift baseline.json current.json --policy examples/drift-policy.json --out drift-report.json --expect-baseline-snapshot-id approved-baseline-2026-12`. The expected snapshot ID pins the intended baseline and fails closed if the supplied file does not match. Rules are evaluated in document order; the first matching rule wins. Unmatched changes remain `info`. These are governance labels, not automatically inferred impact or risk scores.

The API equivalent is `POST /v1/architecture/drift`, with `baseline`, `current` and optional `policy` fields. The response includes the selected baseline and current snapshot IDs for audit traceability.


### Live Gremlin integration test

The default CI suite uses a fake Gremlin driver to verify query construction, parameter binding and graph-scoped cleanup. It does not prove server compatibility. An opt-in live test is available:

```bash
CODEMIGRATER_TEST_GREMLIN_URL=ws://localhost:8182/gremlin pytest -m integration tests/test_gremlin_live.py
```

Optionally set `CODEMIGRATER_TEST_GREMLIN_TRAVERSAL_SOURCE` (defaults to `g`). The test creates a unique `graph_id`, verifies node/edge projection, rewrites that graph with a smaller snapshot, and checks that stale nodes/edges are removed. It cleans up its test graph in a `finally` block. Run it only against a disposable test graph/server; it is not enabled in standard CI and does not establish Amazon Neptune TLS/IAM compatibility.
