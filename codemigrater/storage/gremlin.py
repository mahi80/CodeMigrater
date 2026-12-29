"""Optional Gremlin Server / Neptune-compatible graph projection adapter."""
from __future__ import annotations

import json

from codemigrater.models import GraphSnapshot


class GremlinSnapshotStore:
    """Replace the current graph projection using repository-scoped identities.

    PostgreSQL remains the durable snapshot history. Gremlin contains the current
    projection for each graph_id and can be rebuilt from PostgreSQL after failure.
    """

    def __init__(self, endpoint: str, traversal_source: str = "g"):
        try:
            from gremlin_python.driver.client import Client
        except ImportError as exc:
            raise RuntimeError("Install gremlinpython to use Gremlin storage") from exc
        self._client = Client(endpoint, traversal_source)

    def close(self) -> None:
        self._client.close()

    def _submit(self, script: str, bindings: dict) -> None:
        self._client.submit(script, bindings=bindings).all().result()

    def write_snapshot(self, snapshot: GraphSnapshot) -> None:
        """Replace all projected nodes and edges for one graph identity.

        Every operation is scoped by graph_id. The sequence is intentionally
        retryable: a failed projection can be replayed from its authoritative
        PostgreSQL snapshot. It is not an atomic multi-request Gremlin transaction.
        """
        gid = snapshot.graph_id

        # Remove edges before vertices so no stale edge can outlive its endpoint.
        self._submit(
            "g.E().has('graph_id', gid).drop().iterate()",
            {"gid": gid},
        )
        self._submit(
            "g.V().hasLabel('CM_Node').has('graph_id', gid).drop().iterate()",
            {"gid": gid},
        )
        self._submit(
            "g.V().hasLabel('CM_Snapshot').has('graph_id', gid).drop().iterate()",
            {"gid": gid},
        )

        self._submit(
            """g.addV('CM_Snapshot').property('id', sid)
               .property('graph_id', gid).property('schema_version', sv)
               .property('payload', payload).iterate()""",
            {
                "sid": snapshot.snapshot_id,
                "gid": gid,
                "sv": snapshot.schema_version,
                "payload": json.dumps(
                    snapshot.model_dump(mode="json"), separators=(",", ":")
                ),
            },
        )

        for node in snapshot.nodes:
            self._submit(
                """g.addV('CM_Node').property('id', nid)
                   .property('node_type', nt).property('label', node_label)
                   .property('snapshot_id', sid).property('graph_id', gid)
                   .property('properties', props).iterate()""",
                {
                    "nid": node.id,
                    "nt": node.type,
                    "node_label": node.label,
                    "sid": snapshot.snapshot_id,
                    "gid": gid,
                    "props": json.dumps(node.properties, separators=(",", ":")),
                },
            )

        for rel in snapshot.relationships:
            self._submit(
                """g.V().hasLabel('CM_Node').has('graph_id', gid).has('id', src).as('source')
                   .V().hasLabel('CM_Node').has('graph_id', gid).has('id', dst)
                   .addE('CM_REL').from('source')
                   .property('id', rid).property('relationship_type', rt)
                   .property('snapshot_id', sid).property('graph_id', gid)
                   .property('properties', props).iterate()""",
                {
                    "rid": rel.id,
                    "src": rel.source_id,
                    "dst": rel.target_id,
                    "rt": rel.type,
                    "sid": snapshot.snapshot_id,
                    "gid": gid,
                    "props": json.dumps(rel.properties, separators=(",", ":")),
                },
            )
