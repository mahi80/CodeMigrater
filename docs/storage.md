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
