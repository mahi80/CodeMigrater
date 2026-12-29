"""Optional Gremlin Server / Neptune-compatible graph projection adapter."""
from __future__ import annotations

import json
from codemigrater.models import GraphSnapshot


class GremlinSnapshotStore:
    """Projects a snapshot to a Gremlin graph using parameter bindings.

    The target must expose a Gremlin Server-compatible WebSocket endpoint and support
    the standard Gremlin traversal steps used below. Credentials/TLS are configured
    by the deployment endpoint; do not put secrets in source or graph payloads.
    """
    def __init__(self, endpoint: str, traversal_source: str = "g"):
        try:
            from gremlin_python.driver.client import Client
        except ImportError as exc:
            raise RuntimeError("Install gremlinpython to use Gremlin storage") from exc
        self._client = Client(endpoint, traversal_source)

    def close(self) -> None:
        self._client.close()

    def write_snapshot(self, snapshot: GraphSnapshot) -> None:
        # Keep the Gremlin projection current per graph identity. PostgreSQL retains
        # immutable historical snapshots; old edges for this graph are replaced.
        self._client.submit(
            "g.E().has('graph_id', gid).drop().iterate()",
            bindings={"gid": snapshot.graph_id},
        ).all().result()
        self._client.submit(
            """g.V().has('CM_Snapshot','id',sid).fold()
               .coalesce(unfold(),addV('CM_Snapshot').property('id',sid))
               .property('graph_id',gid).property('schema_version',sv)
               .property('payload',payload).iterate()""",
            bindings={"sid": snapshot.snapshot_id, "gid": snapshot.graph_id,
                      "sv": snapshot.schema_version,
                      "payload": json.dumps(snapshot.model_dump(mode="json"), separators=(",", ":"))},
        ).all().result()
        for node in snapshot.nodes:
            self._client.submit(
                """g.V().has('CM_Node','id',nid).fold()
                   .coalesce(unfold(),addV('CM_Node').property('id',nid))
                   .property('node_type',nt).property('label',label)
                   .property('snapshot_id',sid).property('graph_id',gid)
                   .property('properties',props).iterate()""",
                bindings={"nid": node.id, "nt": node.type, "label": node.label,
                          "sid": snapshot.snapshot_id,
                          "props": json.dumps(node.properties, separators=(",", ":")), "gid": snapshot.graph_id},
            ).all().result()
        for rel in snapshot.relationships:
            self._client.submit(
                """g.E().has('CM_REL','id',rid).drop().iterate();
                   g.V().has('CM_Node','id',src).as('s')
                    .V().has('CM_Node','id',dst).addE('CM_REL').from('s')
                    .property('id',rid).property('relationship_type',rt)
                    .property('snapshot_id',sid).property('graph_id',gid)
                    .property('properties',props).iterate()""",
                bindings={"rid": rel.id, "src": rel.source_id, "dst": rel.target_id,
                          "rt": rel.type, "sid": snapshot.snapshot_id, "gid": snapshot.graph_id,
                          "props": json.dumps(rel.properties, separators=(",", ":"))},
            ).all().result()
