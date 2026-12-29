"""PostgreSQL snapshot store using psycopg; optional at runtime."""
from __future__ import annotations

import json
from codemigrater.models import GraphSnapshot


DDL = """
CREATE TABLE IF NOT EXISTS cm_graph_snapshots (
  snapshot_id TEXT PRIMARY KEY,
  graph_id TEXT NOT NULL,
  schema_version TEXT NOT NULL,
  source TEXT NOT NULL,
  created_at TIMESTAMPTZ NOT NULL,
  payload JSONB NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_cm_snapshots_graph ON cm_graph_snapshots(graph_id, created_at DESC);
CREATE TABLE IF NOT EXISTS cm_graph_nodes (
  snapshot_id TEXT NOT NULL REFERENCES cm_graph_snapshots(snapshot_id) ON DELETE CASCADE,
  node_id TEXT NOT NULL,
  node_type TEXT NOT NULL,
  label TEXT NOT NULL,
  properties JSONB NOT NULL,
  provenance JSONB NOT NULL,
  PRIMARY KEY(snapshot_id, node_id)
);
CREATE TABLE IF NOT EXISTS cm_graph_relationships (
  snapshot_id TEXT NOT NULL REFERENCES cm_graph_snapshots(snapshot_id) ON DELETE CASCADE,
  relationship_id TEXT NOT NULL,
  source_id TEXT NOT NULL,
  target_id TEXT NOT NULL,
  relationship_type TEXT NOT NULL,
  properties JSONB NOT NULL,
  provenance JSONB NOT NULL,
  PRIMARY KEY(snapshot_id, relationship_id)
);
"""


class PostgresSnapshotStore:
    def __init__(self, dsn: str):
        try:
            import psycopg
        except ImportError as exc:
            raise RuntimeError("Install psycopg[binary] to use PostgreSQL storage") from exc
        self._psycopg = psycopg
        self._dsn = dsn

    def initialize(self) -> None:
        with self._psycopg.connect(self._dsn) as conn:
            conn.execute(DDL)

    def write_snapshot(self, snapshot: GraphSnapshot) -> None:
        payload = snapshot.model_dump(mode="json")
        with self._psycopg.connect(self._dsn) as conn:
            conn.execute(
                """INSERT INTO cm_graph_snapshots
                   (snapshot_id, graph_id, schema_version, source, created_at, payload)
                   VALUES (%s,%s,%s,%s,%s,%s::jsonb)
                   ON CONFLICT(snapshot_id) DO UPDATE SET graph_id=EXCLUDED.graph_id,\n                   schema_version=EXCLUDED.schema_version,source=EXCLUDED.source,\n                   created_at=EXCLUDED.created_at,payload=EXCLUDED.payload""",
                (snapshot.snapshot_id, snapshot.graph_id, snapshot.schema_version,
                 snapshot.source, snapshot.created_at, json.dumps(payload)),
            )
            # A snapshot ID is a complete replacement unit. Delete its previous
            # normalized projection inside this transaction so removed entities
            # cannot survive a retry or a corrected snapshot payload.
            conn.execute("DELETE FROM cm_graph_relationships WHERE snapshot_id=%s",
                         (snapshot.snapshot_id,))
            conn.execute("DELETE FROM cm_graph_nodes WHERE snapshot_id=%s",
                         (snapshot.snapshot_id,))
            for node in snapshot.nodes:
                conn.execute(
                    """INSERT INTO cm_graph_nodes
                       (snapshot_id,node_id,node_type,label,properties,provenance)
                       VALUES (%s,%s,%s,%s,%s::jsonb,%s::jsonb)
                       ON CONFLICT(snapshot_id,node_id) DO UPDATE SET
                       node_type=EXCLUDED.node_type,label=EXCLUDED.label,
                       properties=EXCLUDED.properties,provenance=EXCLUDED.provenance""",
                    (snapshot.snapshot_id,node.id,node.type,node.label,
                     json.dumps(node.properties),json.dumps([p.model_dump(mode="json") for p in node.provenance])),
                )
            for rel in snapshot.relationships:
                conn.execute(
                    """INSERT INTO cm_graph_relationships
                       (snapshot_id,relationship_id,source_id,target_id,relationship_type,properties,provenance)
                       VALUES (%s,%s,%s,%s,%s,%s::jsonb,%s::jsonb)
                       ON CONFLICT(snapshot_id,relationship_id) DO UPDATE SET
                       source_id=EXCLUDED.source_id,target_id=EXCLUDED.target_id,
                       relationship_type=EXCLUDED.relationship_type,
                       properties=EXCLUDED.properties,provenance=EXCLUDED.provenance""",
                    (snapshot.snapshot_id,rel.id,rel.source_id,rel.target_id,rel.type,
                     json.dumps(rel.properties),json.dumps([p.model_dump(mode="json") for p in rel.provenance])),
                )

    def list_latest_snapshots(self, graph_id: str | None = None) -> list[GraphSnapshot]:
        """Load the newest durable snapshot for each graph identity.

        Reconciliation intentionally projects the latest state per graph_id;
        historical snapshots remain available in PostgreSQL but are not replayed
        into the current-state Gremlin projection.
        """
        query = """
            SELECT DISTINCT ON (graph_id) payload
            FROM cm_graph_snapshots
            {where_clause}
            ORDER BY graph_id, created_at DESC, snapshot_id DESC
        """
        if graph_id is None:
            sql = query.format(where_clause="")
            params = ()
        else:
            sql = query.format(where_clause="WHERE graph_id = %s")
            params = (graph_id,)
        with self._psycopg.connect(self._dsn) as conn:
            rows = conn.execute(sql, params).fetchall()
        snapshots = []
        for row in rows:
            payload = row[0]
            if isinstance(payload, str):
                payload = json.loads(payload)
            snapshots.append(GraphSnapshot.model_validate(payload))
        return snapshots

