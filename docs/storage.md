# Graph persistence

## PostgreSQL

PostgreSQL is the durable snapshot and evidence store. The adapter creates:
- `cm_graph_snapshots`: immutable/versioned snapshot payload and metadata.
- `cm_graph_nodes`: normalized node rows scoped to a snapshot.
- `cm_graph_relationships`: normalized relationship rows scoped to a snapshot.

Configure `CODEMIGRATER_POSTGRES_DSN`. The current writer is append-by-snapshot and idempotent for the same snapshot ID.

## Gremlin

Gremlin is the traversal-oriented graph projection. Configure `CODEMIGRATER_GREMLIN_URL` and optionally `CODEMIGRATER_GREMLIN_TRAVERSAL_SOURCE`.

The current adapter targets a Gremlin Server-compatible endpoint. Local TinkerPop Gremlin Server is used for development. Amazon Neptune compatibility, TLS/IAM authentication and production traversal behavior require a dedicated integration test against the selected Neptune engine/version.

## Consistency

The two stores are not a distributed transaction. PostgreSQL is the durable source of snapshot payloads; Gremlin is a rebuildable projection. Production orchestration should record projection status and retry Gremlin writes from PostgreSQL after transient failures.
