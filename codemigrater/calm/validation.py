"""CALM document validation against a caller-supplied official schema.

No CALM schema is embedded or invented here. Supply the schema version approved by
your organization so validation results are reproducible and auditable.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any


class CalmValidationUnavailable(RuntimeError):
    pass


def validate_calm_document(document: dict[str, Any], schema_path: str | Path) -> list[str]:
    try:
        from jsonschema import Draft202012Validator
    except ImportError as exc:
        raise CalmValidationUnavailable(
            "Install CodeMigrater with the 'calm' extra to validate JSON Schema documents."
        ) from exc
    schema_file = Path(schema_path)
    schema = json.loads(schema_file.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema)
    return [f"{'.'.join(map(str, error.absolute_path)) or '$'}: {error.message}"
            for error in sorted(validator.iter_errors(document),
                                key=lambda e: list(map(str, e.absolute_path)))]
