"""Offline CALM/JSON Schema validation against an explicitly pinned local schema bundle."""
from __future__ import annotations
import json
from pathlib import Path


class CalmValidationUnavailable(RuntimeError):
    pass


def validate_calm_document(document: dict, schema_path: str | Path,
                           schema_bundle_dir: str | Path | None = None) -> list[str]:
    try:
        from jsonschema import Draft202012Validator, validators
        from referencing import Registry, Resource
    except ImportError as exc:
        raise CalmValidationUnavailable(
            "Install CodeMigrater with the 'calm' extra to validate JSON Schema documents."
        ) from exc

    schema_file = Path(schema_path).resolve(strict=True)
    schema = json.loads(schema_file.read_text(encoding="utf-8"))
    if not isinstance(schema, dict):
        raise ValueError("Root CALM schema must contain an object")
    root_id = schema.get("$id")
    if root_id is not None and (not isinstance(root_id, str) or not root_id.strip()):
        raise ValueError("Root CALM schema $id must be a non-empty string")
    Draft202012Validator.check_schema(schema)
    registry = Registry()
    registered_ids: set[str] = set()
    if schema_bundle_dir:
        bundle = Path(schema_bundle_dir).resolve(strict=True)
        if not bundle.is_dir():
            raise ValueError("CALM schema bundle path must be a directory")
        for candidate in sorted(bundle.rglob("*.json")):
            if candidate.resolve() == schema_file:
                continue
            if candidate.is_symlink():
                continue
            try:
                resource_doc = json.loads(candidate.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                raise ValueError(f"Invalid JSON in CALM schema bundle file: {candidate.name}") from exc
            if not isinstance(resource_doc, dict):
                raise ValueError(f"CALM schema bundle file must contain an object: {candidate.name}")
            schema_id = resource_doc.get("$id")
            if schema_id is not None:
                if not isinstance(schema_id, str) or not schema_id.strip():
                    raise ValueError(f"CALM schema $id must be a non-empty string: {candidate.name}")
                if schema_id in registered_ids:
                    raise ValueError(f"Duplicate CALM schema $id in bundle: {schema_id}")
                registered_ids.add(schema_id)
            try:
                resource_validator = validators.validator_for(
                    resource_doc, default=Draft202012Validator
                )
                resource_validator.check_schema(resource_doc)
                if schema_id is not None:
                    resource = Resource.from_contents(resource_doc)
                    registry = registry.with_resource(schema_id, resource)
            except Exception as exc:
                raise ValueError(f"Invalid CALM schema resource: {candidate.name}") from exc
    if root_id is not None:
        if root_id in registered_ids:
            raise ValueError(f"Root CALM schema $id is duplicated in bundle: {root_id}")
        registry = registry.with_resource(root_id, Resource.from_contents(schema))
    validator = Draft202012Validator(schema, registry=registry)
    try:
        errors = sorted(validator.iter_errors(document),
                        key=lambda error: list(map(str, error.absolute_path)))
    except Exception as exc:
        # Missing remote/bundled refs are an explicit validation setup error. No remote
        # retrieval is attempted; this keeps validation deterministic and SSRF-safe.
        raise ValueError(f"CALM schema bundle is incomplete or invalid: {exc.__class__.__name__}") from exc
    return [f"{'.'.join(map(str, error.absolute_path)) or '$'}: {error.message}"
            for error in errors]
