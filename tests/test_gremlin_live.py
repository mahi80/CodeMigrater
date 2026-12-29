"""Opt-in live Gremlin Server contract test.

Set CODEMIGRATER_TEST_GREMLIN_URL to a disposable Gremlin Server endpoint.
The test writes only graph_id values under its unique test namespace and removes
those records at teardown.
"""
from __future__ import annotations

import os
import uuid

import pytest

from codemigrater.models import GraphNode, GraphRelationship, GraphSnapshot
from codemigrater.storage.gremlin import GremlinSnapshotStore


@pytest.mark.integration
def test_live_gremlin_projection_replacement_and_graph_isolation():
    endpoint = os.getenv("CODEMIGRATER_TEST_GREMLIN_URL")
    if not endpoint:
        pytest.skip("CODEMIGRATER_TEST_GREMLIN_URL is not configured")

    from gremlin_python.driver.client import Client

    traversal_source = os.getenv("CODEMIGRATER_TEST_GREMLIN_TRAVERSAL_SOURCE", "g")
    graph_id = f"codemigrater-integration:{uuid.uuid4().hex}"
    store = GremlinSnapshotStore(endpoint, traversal_source)
    verifier = Client(endpoint, traversal_source)

    def count(script: str, bindings: dict) -> int:
        return int(verifier.submit(script, bindings=bindings).all().result()[0])

    try:
        first = GraphSnapshot(
            graph_id=graph_id, snapshot_id="first", source="integration://gremlin",
            nodes=[
                GraphNode(id="node-a", type="service", label="A"),
                GraphNode(id="node-b", type="service", label="B"),
            ],
            relationships=[
                GraphRelationship(
                    id="edge-ab", source_id="node-a", target_id="node-b",
                    type="calls", properties={"generation": 1},
                )
            ],
        )
        store.write_snapshot(first)
        assert count(
            "g.V().hasLabel('CM_Node').has('graph_id', gid).count()",
            {"gid": graph_id},
        ) == 2
        assert count(
            "g.E().has('graph_id', gid).count()", {"gid": graph_id}
        ) == 1

        replacement = GraphSnapshot(
            graph_id=graph_id, snapshot_id="second", source="integration://gremlin",
            nodes=[GraphNode(id="node-c", type="database", label="C")],
            relationships=[],
        )
        store.write_snapshot(replacement)
        assert count(
            "g.V().hasLabel('CM_Node').has('graph_id', gid).count()",
            {"gid": graph_id},
        ) == 1
        assert count(
            "g.V().hasLabel('CM_Snapshot').has('graph_id', gid).count()",
            {"gid": graph_id},
        ) == 1
        assert count(
            "g.E().has('graph_id', gid).count()", {"gid": graph_id}
        ) == 0
        assert count(
            "g.V().hasLabel('CM_Node').has('graph_id', gid).has('id', nid).count()",
            {"gid": graph_id, "nid": "node-c"},
        ) == 1
    finally:
        try:
            verifier.submit(
                "g.E().has('graph_id', gid).drop().iterate()",
                bindings={"gid": graph_id},
            ).all().result()
            verifier.submit(
                "g.V().has('graph_id', gid).drop().iterate()",
                bindings={"gid": graph_id},
            ).all().result()
        finally:
            verifier.close()
            store.close()
