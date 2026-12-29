import json
import pytest
from codemigrater.calm.validation import validate_calm_document, CalmValidationUnavailable


def test_validation_uses_supplied_schema(tmp_path):
    jsonschema = pytest.importorskip("jsonschema")
    schema = {"$schema": "https://json-schema.org/draft/2020-12/schema",
              "type": "object", "required": ["name"],
              "properties": {"name": {"type": "string"}}}
    path = tmp_path / "schema.json"
    path.write_text(json.dumps(schema), encoding="utf-8")
    assert validate_calm_document({"name": "sample"}, path) == []
    assert validate_calm_document({"name": 42}, path)
