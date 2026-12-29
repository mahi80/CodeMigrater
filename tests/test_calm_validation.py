import json
import pytest
from codemigrater.calm.validation import validate_calm_document


def test_validation_uses_supplied_schema(tmp_path):
    pytest.importorskip("jsonschema")
    schema = {"$schema": "https://json-schema.org/draft/2020-12/schema",
              "type": "object", "required": ["name"],
              "properties": {"name": {"type": "string"}}}
    path = tmp_path / "schema.json"
    path.write_text(json.dumps(schema), encoding="utf-8")
    assert validate_calm_document({"name": "sample"}, path) == []
    assert validate_calm_document({"name": 42}, path)


def test_validation_resolves_only_local_schema_bundle_refs(tmp_path):
    pytest.importorskip("jsonschema")
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    dependency = {"$id": "https://schemas.example.test/name.json",
                  "$schema": "https://json-schema.org/draft/2020-12/schema",
                  "type": "string"}
    (bundle / "name.json").write_text(json.dumps(dependency), encoding="utf-8")
    root_schema = {"$id": "https://schemas.example.test/root.json",
                   "$schema": "https://json-schema.org/draft/2020-12/schema",
                   "type": "object", "properties": {
                       "name": {"$ref": "https://schemas.example.test/name.json"}}}
    path = tmp_path / "root.json"
    path.write_text(json.dumps(root_schema), encoding="utf-8")
    assert validate_calm_document({"name": "valid"}, path, bundle) == []
    assert validate_calm_document({"name": 123}, path, bundle)


def test_validation_fails_closed_on_malformed_bundle_json(tmp_path):
    pytest.importorskip("jsonschema")
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "broken.json").write_text("{not-json", encoding="utf-8")
    root = tmp_path / "root.json"
    root.write_text(json.dumps({
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "type": "object",
    }), encoding="utf-8")
    with pytest.raises(ValueError, match="Invalid JSON in CALM schema bundle"):
        validate_calm_document({}, root, bundle)


def test_validation_rejects_duplicate_bundle_schema_ids(tmp_path):
    pytest.importorskip("jsonschema")
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    schema = {
        "$id": "https://schemas.example.test/shared.json",
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "type": "string",
    }
    (bundle / "a.json").write_text(json.dumps(schema), encoding="utf-8")
    (bundle / "b.json").write_text(json.dumps(schema), encoding="utf-8")
    root = tmp_path / "root.json"
    root.write_text(json.dumps({
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "type": "object",
    }), encoding="utf-8")
    with pytest.raises(ValueError, match="Duplicate CALM schema"):
        validate_calm_document({}, root, bundle)


def test_validation_does_not_register_root_schema_twice_when_inside_bundle(tmp_path):
    pytest.importorskip("jsonschema")
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    root = bundle / "root.json"
    root.write_text(json.dumps({
        "$id": "https://schemas.example.test/root.json",
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "type": "object",
        "properties": {"name": {"type": "string"}},
    }), encoding="utf-8")
    assert validate_calm_document({"name": "valid"}, root, bundle) == []



@pytest.mark.parametrize("schema_id", [[], {}, 42, ""])
def test_validation_rejects_invalid_bundle_schema_ids(tmp_path, schema_id):
    pytest.importorskip("jsonschema")
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    resource = {
        "$id": schema_id,
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "type": "string",
    }
    (bundle / "invalid.json").write_text(json.dumps(resource), encoding="utf-8")
    root = tmp_path / "root.json"
    root.write_text(json.dumps({
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "type": "object",
    }), encoding="utf-8")
    with pytest.raises(ValueError, match="schema \$id must be a non-empty string"):
        validate_calm_document({}, root, bundle)


def test_validation_rejects_invalid_root_schema_id(tmp_path):
    pytest.importorskip("jsonschema")
    root = tmp_path / "root.json"
    root.write_text(json.dumps({
        "$id": ["not", "a", "uri"],
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "type": "object",
    }), encoding="utf-8")
    with pytest.raises(ValueError, match="Root CALM schema \$id"):
        validate_calm_document({}, root)


def test_validation_rejects_invalid_bundle_schema_definition(tmp_path):
    pytest.importorskip("jsonschema")
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    dependency = {
        "$id": "https://schemas.example.test/invalid.json",
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "type": 42,
    }
    (bundle / "invalid.json").write_text(json.dumps(dependency), encoding="utf-8")
    root = tmp_path / "root.json"
    root.write_text(json.dumps({
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "type": "object",
        "properties": {"value": {"$ref": "https://schemas.example.test/invalid.json"}},
    }), encoding="utf-8")
    with pytest.raises(ValueError, match="Invalid CALM schema resource"):
        validate_calm_document({"value": "x"}, root, bundle)

def test_validation_rejects_invalid_bundle_schema_without_id(tmp_path):
    pytest.importorskip("jsonschema")
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    dependency = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "type": 42,
    }
    (bundle / "invalid.json").write_text(json.dumps(dependency), encoding="utf-8")
    root = tmp_path / "root.json"
    root.write_text(json.dumps({
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "type": "object",
    }), encoding="utf-8")
    with pytest.raises(ValueError, match="Invalid CALM schema resource"):
        validate_calm_document({}, root, bundle)

