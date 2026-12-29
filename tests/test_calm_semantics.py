import pytest

from codemigrater.calm.semantics import import_calm_document, validate_calm_semantics


def valid_document():
    return {
        "$schema": "https://calm.finos.org/release/1.3/meta/calm.json",
        "nodes": [
            {"unique-id": "system-a", "node-type": "system", "name": "A"},
            {"unique-id": "service-a", "node-type": "service", "name": "Service A",
             "x-vendor-extension": {"preserve": True}},
        ],
        "relationships": [{
            "unique-id": "composition-a",
            "relationship-type": {
                "composed-of": {"container": "system-a", "nodes": ["service-a"]}
            },
        }],
        "metadata": {"vendor": {"custom": "value"}},
    }


def test_semantic_validation_accepts_valid_composition():
    assert validate_calm_semantics(valid_document()) == []


def test_semantic_validation_detects_duplicate_ids_and_dangling_composition_refs():
    document = valid_document()
    document["nodes"].append({"unique-id": "service-a", "node-type": "service", "name": "duplicate"})
    document["relationships"][0]["relationship-type"]["composed-of"]["nodes"].append("missing")

    errors = validate_calm_semantics(document)

    assert any("duplicate identifier 'service-a'" in item for item in errors)
    assert any("unknown node 'missing'" in item for item in errors)


def test_semantic_validation_rejects_malformed_relationship_contract():
    document = valid_document()
    document["relationships"][0]["relationship-type"] = {"composed-of": [], "connects": {}}
    errors = validate_calm_semantics(document)
    assert any("exactly one relationship kind" in item for item in errors)


def test_import_preserves_unknown_extensions_and_does_not_mutate_input():
    original = valid_document()
    imported = import_calm_document(original)
    assert imported == original
    assert imported is not original
    assert imported["nodes"][1]["x-vendor-extension"] == {"preserve": True}
    imported["metadata"]["vendor"]["custom"] = "changed"
    assert original["metadata"]["vendor"]["custom"] == "value"


def test_import_requires_object():
    with pytest.raises(ValueError, match="object"):
        import_calm_document([])


def test_semantics_resolves_connects_node_and_interface_references():
    document = {
        "nodes": [
            {"unique-id": "gateway", "interfaces": [{"unique-id": "https"}]},
            {"unique-id": "orders", "interfaces": [{"unique-id": "orders-api"}]},
        ],
        "relationships": [{
            "unique-id": "gateway-orders",
            "relationship-type": {"connects": {
                "source": {"node": "gateway", "interfaces": ["https"]},
                "destination": {"node": "orders", "interfaces": ["orders-api"]},
            }},
        }],
    }
    assert validate_calm_semantics(document) == []


def test_semantics_detects_unknown_connects_interface_and_interacts_actor():
    document = {
        "nodes": [{"unique-id": "gateway", "interfaces": [{"unique-id": "https"}]}],
        "relationships": [
            {"unique-id": "connect", "relationship-type": {"connects": {
                "source": {"node": "gateway", "interfaces": ["missing-interface"]},
                "destination": {"node": "missing-service", "interfaces": []},
            }}},
            {"unique-id": "interaction", "relationship-type": {"interacts": {
                "actor": "missing-actor", "nodes": ["gateway"],
            }}},
        ],
    }
    errors = validate_calm_semantics(document)
    assert any("unknown interface 'missing-interface'" in item for item in errors)
    assert any("unknown node 'missing-service'" in item for item in errors)
    assert any("unknown node 'missing-actor'" in item for item in errors)


def test_semantics_checks_deployed_in_and_options_references():
    document = {
        "nodes": [{"unique-id": "container"}, {"unique-id": "service"}],
        "relationships": [
            {"unique-id": "deployment", "relationship-type": {
                "deployed-in": {"container": "container", "nodes": ["service"]}
            }},
            {"unique-id": "choice", "relationship-type": {
                "options": [{"description": "Option A", "nodes": ["missing"], "relationships": ["absent"]}]
            }},
        ],
    }
    errors = validate_calm_semantics(document)
    assert any("unknown node 'missing'" in item for item in errors)
    assert any("unknown relationship 'absent'" in item for item in errors)
