from codemigrater.models import GraphNode, GraphSnapshot
from codemigrater.storage.postgres import PostgresSnapshotStore
from codemigrater.storage.reconcile import reconcile_gremlin


def snapshot(graph_id: str, snapshot_id: str) -> GraphSnapshot:
    return GraphSnapshot(
        graph_id=graph_id,
        snapshot_id=snapshot_id,
        source="fixture://reconcile",
        nodes=[GraphNode(id=f"{graph_id}:node", type="service", label=graph_id)],
    )


class FakeConnection:
    def __init__(self, rows):
        self.rows = rows
        self.query = None
        self.params = None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, query, params=()):
        self.query = query
        self.params = params
        return self

    def fetchall(self):
        return self.rows


def test_postgres_lists_latest_snapshot_payloads_by_graph(monkeypatch):
    first = snapshot("repo:a", "snap-a").model_dump(mode="json")
    second = snapshot("repo:b", "snap-b").model_dump(mode="json")
    connection = FakeConnection([(first,), (second,)])
    store = PostgresSnapshotStore.__new__(PostgresSnapshotStore)
    store._psycopg = type("Psycopg", (), {"connect": staticmethod(lambda dsn: connection)})
    store._dsn = "postgresql://test"

    result = store.list_latest_snapshots()

    assert {item.graph_id for item in result} == {"repo:a", "repo:b"}
    assert "DISTINCT ON (graph_id)" in connection.query
    assert connection.params == ()


def test_postgres_latest_snapshot_query_can_be_scoped(monkeypatch):
    payload = snapshot("repo:only", "snap-only").model_dump(mode="json")
    connection = FakeConnection([(payload,)])
    store = PostgresSnapshotStore.__new__(PostgresSnapshotStore)
    store._psycopg = type("Psycopg", (), {"connect": staticmethod(lambda dsn: connection)})
    store._dsn = "postgresql://test"

    result = store.list_latest_snapshots(graph_id="repo:only")

    assert len(result) == 1
    assert "WHERE graph_id = %s" in connection.query
    assert connection.params == ("repo:only",)


def test_reconciliation_projects_each_graph_and_continues_after_failure(monkeypatch):
    snapshots = [snapshot("repo:a", "snap-a"), snapshot("repo:b", "snap-b")]
    monkeypatch.setattr(
        "codemigrater.storage.reconcile.PostgresSnapshotStore.list_latest_snapshots",
        lambda self, graph_id=None: snapshots,
    )

    class FakeGremlin:
        instance = None

        def __init__(self, endpoint, traversal_source):
            self.writes = []
            self.closed = False
            FakeGremlin.instance = self

        def write_snapshot(self, item):
            self.writes.append(item.graph_id)
            if item.graph_id == "repo:a":
                raise RuntimeError("simulated unavailable graph")

        def close(self):
            self.closed = True

    monkeypatch.setattr("codemigrater.storage.reconcile.GremlinSnapshotStore", FakeGremlin)

    result = reconcile_gremlin("postgresql://test", "ws://gremlin")

    assert result.selected == 2
    assert result.projected == 1
    assert result.failed_graph_ids == ("repo:a",)
    assert FakeGremlin.instance.writes == ["repo:a", "repo:b"]
    assert FakeGremlin.instance.closed
