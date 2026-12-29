from codemigrater.calm.importer import calm_document_to_snapshot


def document():
    return {
        "$schema": "https://calm.finos.org/release/1.3/meta/calm.json",
        "metadata": {"owner": "architecture-team", "x-extra": {"keep": True}},
        "nodes": [
            {"unique-id": "gateway", "node-type": "service", "name": "Gateway",
             "description": "Entry point", "interfaces": [{"unique-id": "https"}],
             "x-vendor": {"criticality": "high"}},
            {"unique-id": "orders", "node-type": "service", "name": "Orders",
             "description": "Order processing", "interfaces": [{"unique-id": "orders-api"}]},
        ],
        "relationships": [{
            "unique-id": "gateway-orders",
            "description": "Gateway calls orders",
            "relationship-type": {"connects": {
                "source": {"node": "gateway", "interfaces": ["https"]},
                "destination": {"node": "orders", "interfaces": ["orders-api"]},
            }},
            "metadata": {"protocol": "HTTPS", "x-extra": True},
        }],
    }


def test_calm_import_preserves_original_objects_and_relationship_roles():
    original = document()
    snapshot = calm_document_to_snapshot(original, graph_id="repo:calm-test")

    gateway = next(node for node in snapshot.nodes if node.properties.get("calm_unique_id") == "gateway")
    relation = next(node for node in snapshot.nodes if node.properties.get("calm_unique_id") == "gateway-orders")
    assert gateway.properties["calm_document"] == original["nodes"][0]
    assert gateway.properties["calm_document"]["x-vendor"]["criticality"] == "high"
    assert relation.properties["calm_relationship"] == original["relationships"][0]
    assert {(edge.properties["role"], edge.target_id) for edge in snapshot.relationships} == {
        ("source", "calm-node:gateway"),
        ("destination", "calm-node:orders"),
    }
    assert original["metadata"]["x-extra"]["keep"] is True


def test_calm_import_is_deterministic_for_same_document():
    first = calm_document_to_snapshot(document())
    second = calm_document_to_snapshot(document())
    assert first.graph_id == second.graph_id
    assert first.snapshot_id == second.snapshot_id
    assert [node.model_dump(mode="json") for node in first.nodes] == [
        node.model_dump(mode="json") for node in second.nodes
    ]


def test_calm_import_rejects_semantically_invalid_relationship_refs():
    invalid = document()
    invalid["relationships"][0]["relationship-type"]["connects"]["destination"]["node"] = "missing"
    try:
        calm_document_to_snapshot(invalid)
    except ValueError as exc:
        assert "unknown node 'missing'" in str(exc)
    else:
        raise AssertionError("Expected invalid CALM reference to be rejected")


def test_calm_import_preserves_document_level_metadata_and_extensions():
    source = document()
    source["x-document-extension"] = {"owner": "platform"}
    snapshot = calm_document_to_snapshot(source)
    document_node = next(node for node in snapshot.nodes if node.type == "calm_document")
    assert document_node.properties["metadata"] == source["metadata"]
    assert document_node.properties["top_level_extensions"]["x-document-extension"] == {
        "owner": "platform"
    }
