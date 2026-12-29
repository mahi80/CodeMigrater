from codemigrater.models import GraphNode, GraphRelationship, GraphSnapshot
from codemigrater.storage.gremlin import GremlinSnapshotStore


class FakeResult:
    def all(self):
        return self

    def result(self):
        return []


class FakeClient:
    def __init__(self, endpoint, traversal_source):
        self.endpoint = endpoint
        self.traversal_source = traversal_source
        self.calls = []
        self.closed = False

    def submit(self, script, bindings=None):
        self.calls.append((script, bindings or {}))
        return FakeResult()

    def close(self):
        self.closed = True


def test_gremlin_adapter_uses_bound_parameters_and_replaces_graph_edges(monkeypatch):
    import sys
    import types
    fake = FakeClient("ws://localhost:8182/gremlin", "g")
    driver_module = types.ModuleType("gremlin_python.driver.client")
    driver_module.Client = lambda endpoint, traversal_source: fake
    driver_package = types.ModuleType("gremlin_python.driver")
    gremlin_package = types.ModuleType("gremlin_python")
    monkeypatch.setitem(sys.modules, "gremlin_python", gremlin_package)
    monkeypatch.setitem(sys.modules, "gremlin_python.driver", driver_package)
    monkeypatch.setitem(sys.modules, "gremlin_python.driver.client", driver_module)

    store = GremlinSnapshotStore("ws://localhost:8182/gremlin")
    snapshot = GraphSnapshot(
        graph_id="repo:test", snapshot_id="snapshot-1", source="fixture",
        nodes=[GraphNode(id="a", type="service", label="A"),
               GraphNode(id="b", type="service", label="B")],
        relationships=[GraphRelationship(id="ab", source_id="a", target_id="b", type="depends_on")],
    )
    store.write_snapshot(snapshot)
    store.close()
    assert fake.closed
    assert fake.calls[0][1] == {"gid": "repo:test"}
    assert any("addE('CM_REL')" in script and bindings["rid"] == "ab"
               for script, bindings in fake.calls)
    assert all("repo:test" not in script for script, _ in fake.calls)
    assert all("label" not in bindings for _, bindings in fake.calls)
    node_call = next((script, bindings) for script, bindings in fake.calls if "addV('CM_Node')" in script)
    assert node_call[1]["node_label"] == "A"


def test_gremlin_projection_cleanup_is_graph_scoped_and_precedes_rebuild(monkeypatch):
    import sys
    import types

    fake = FakeClient("ws://localhost:8182/gremlin", "g")
    driver_module = types.ModuleType("gremlin_python.driver.client")
    driver_module.Client = lambda endpoint, traversal_source: fake
    driver_package = types.ModuleType("gremlin_python.driver")
    gremlin_package = types.ModuleType("gremlin_python")
    monkeypatch.setitem(sys.modules, "gremlin_python", gremlin_package)
    monkeypatch.setitem(sys.modules, "gremlin_python.driver", driver_package)
    monkeypatch.setitem(sys.modules, "gremlin_python.driver.client", driver_module)

    store = GremlinSnapshotStore("ws://localhost:8182/gremlin")
    snapshot = GraphSnapshot(
        graph_id="repo:isolated", snapshot_id="snapshot-2", source="fixture",
        nodes=[GraphNode(id="shared-node-id", type="service", label="isolated")],
        relationships=[],
    )
    store.write_snapshot(snapshot)

    scripts = [script for script, _ in fake.calls]
    assert "g.E().has('graph_id', gid).drop().iterate()" == scripts[0]
    assert "hasLabel('CM_Node').has('graph_id', gid).drop()" in scripts[1]
    assert "hasLabel('CM_Snapshot').has('graph_id', gid).drop()" in scripts[2]
    assert scripts.index("g.E().has('graph_id', gid).drop().iterate()") < next(
        i for i, script in enumerate(scripts) if "g.addV('CM_Node')" in script
    )
    assert all("repo:isolated" not in script for script, _ in fake.calls)
    assert all(bindings.get("gid") == "repo:isolated" for _, bindings in fake.calls)
    store.close()
