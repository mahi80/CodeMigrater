import os
import time
import pytest
from codemigrater.models import GraphNode, GraphRelationship, GraphSnapshot, Provenance
from codemigrater.storage.postgres import PostgresSnapshotStore


def sample_snapshot():
    return GraphSnapshot(
        graph_id="repo:integration-test", snapshot_id="integration-snapshot-v1",
        source="fixture://integration",
        nodes=[
            GraphNode(id="n1", type="software_component", label="payments"),
            GraphNode(id="n2", type="software_component", label="accounts"),
        ],
        relationships=[GraphRelationship(
            id="r1", source_id="n1", target_id="n2", type="depends_on",
            provenance=[Provenance(file_path="payments/api.py", line=4, evidence_type="test", confidence=1.0)],
        )],
    )


@pytest.mark.integration
def test_postgres_persists_snapshot_nodes_and_relationships():
    dsn = os.getenv("CODEMIGRATER_TEST_POSTGRES_DSN")
    if not dsn:
        pytest.skip("PostgreSQL integration DSN not configured")
    store = PostgresSnapshotStore(dsn)
    store.initialize()
    snapshot = sample_snapshot()
    store.write_snapshot(snapshot)
    import psycopg
    with psycopg.connect(dsn) as conn:
        assert conn.execute(
            "SELECT count(*) FROM cm_graph_snapshots WHERE snapshot_id=%s",
            (snapshot.snapshot_id,),
        ).fetchone()[0] == 1
        assert conn.execute(
            "SELECT count(*) FROM cm_graph_nodes WHERE snapshot_id=%s",
            (snapshot.snapshot_id,),
        ).fetchone()[0] == 2
        assert conn.execute(
            "SELECT count(*) FROM cm_graph_relationships WHERE snapshot_id=%s",
            (snapshot.snapshot_id,),
        ).fetchone()[0] == 1


@pytest.mark.integration
def test_gremlin_projects_snapshot_vertices_and_edges():
    endpoint = os.getenv("CODEMIGRATER_TEST_GREMLIN_URL")
    if not endpoint:
        pytest.skip("Gremlin integration endpoint not configured")
    from codemigrater.storage.gremlin import GremlinSnapshotStore
    from gremlin_python.driver.client import Client

    snapshot = sample_snapshot()
    deadline = time.monotonic() + 90
    last_error = None
    while time.monotonic() < deadline:
        store = GremlinSnapshotStore(endpoint)
        try:
            store.write_snapshot(snapshot)
            last_error = None
            break
        except Exception as exc:
            last_error = exc
            time.sleep(2)
        finally:
            store.close()
    if last_error is not None:
        raise last_error
    client = Client(endpoint, "g")
    try:
        count = client.submit(
            "g.V().has('CM_Node','id',src).outE('CM_REL').has('id',rid).count()",
            bindings={"src": "n1", "rid": "r1"},
        ).all().result()[0]
        assert count == 1
    finally:
        client.close()


@pytest.mark.integration
def test_postgres_replaces_removed_nodes_and_relationships_for_same_snapshot_id():
    dsn = os.getenv("CODEMIGRATER_TEST_POSTGRES_DSN")
    if not dsn:
        pytest.skip("PostgreSQL integration DSN not configured")
    store = PostgresSnapshotStore(dsn)
    store.initialize()
    snapshot = sample_snapshot()
    store.write_snapshot(snapshot)

    replacement = snapshot.model_copy(update={
        "nodes": snapshot.nodes[:1],
        "relationships": [],
    })
    store.write_snapshot(replacement)

    import psycopg
    with psycopg.connect(dsn) as conn:
        assert conn.execute(
            "SELECT count(*) FROM cm_graph_nodes WHERE snapshot_id=%s",
            (snapshot.snapshot_id,),
        ).fetchone()[0] == 1
        assert conn.execute(
            "SELECT count(*) FROM cm_graph_relationships WHERE snapshot_id=%s",
            (snapshot.snapshot_id,),
        ).fetchone()[0] == 0
