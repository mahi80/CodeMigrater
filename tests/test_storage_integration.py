import os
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
