"""HTMX UI and HTTP API for read-only discovery and governance."""
from __future__ import annotations
import json
import os
from pathlib import Path
from typing import Literal
from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, ConfigDict, Field
from codemigrater.discovery.scanner import DiscoveryError, scan_repository
from codemigrater.architecture.projector import project_architecture
from codemigrater.calm.exporter import export_calm
from codemigrater.calm.validation import validate_calm_document
from codemigrater.calm.semantics import validate_calm_semantics
from codemigrater.calm.importer import calm_document_to_snapshot
from codemigrater.architecture.compliance import compare_with_calm_baseline
from codemigrater.architecture.drift import compare_snapshots, classify_drift
from codemigrater.security.secrets import scan_secrets
from codemigrater.governance.policy import evaluate_policies, validate_policy_document
from codemigrater.models import GraphSnapshot

BASE_DIR = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))
app = FastAPI(title="CodeMigrater API", version="0.1.0",
              description="Read-only architecture discovery and governance foundation")

Backend = Literal["postgres", "gremlin"]

class StrictRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

class ScanRequest(StrictRequest):
    root: str = Field(min_length=1, max_length=4096)
    max_files: int = Field(default=5000, ge=1, le=20000)

class GraphRequest(StrictRequest):
    graph: dict

class PolicyRequest(GraphRequest):
    policy: dict

class SecurityScanRequest(StrictRequest):
    root: str = Field(min_length=1, max_length=4096)
    max_files: int = Field(default=10000, ge=1, le=10000)
    max_file_bytes: int = Field(default=1000000, ge=1, le=5000000)

class DriftCompareRequest(StrictRequest):
    baseline: dict
    current: dict
    policy: dict | None = None
    expected_baseline_snapshot_id: str | None = Field(default=None, min_length=1, max_length=256)
    baseline_registry: dict | None = None

class CalmCompareRequest(StrictRequest):
    graph: dict
    calm_document: dict
    node_mapping: dict[str, str] = Field(default_factory=dict)

class GovernanceReportRequest(StrictRequest):
    graph: dict
    policy: dict
    calm_document: dict | None = None
    node_mapping: dict[str, str] = Field(default_factory=dict)
    baseline: dict | None = None
    current: dict | None = None
    drift_policy: dict | None = None
    expected_baseline_snapshot_id: str | None = Field(default=None, min_length=1, max_length=256)
    baseline_registry: dict | None = None

class CalmValidateRequest(StrictRequest):
    document: dict
    schema_path: str | None = Field(default=None, max_length=4096)
    schema_bundle_dir: str | None = Field(default=None, max_length=4096)

class PipelineScanRequest(ScanRequest):
    persist: bool = False
    backends: list[Backend] = Field(default_factory=lambda: ["postgres", "gremlin"], max_length=2)

class StorageSnapshotRequest(GraphRequest):
    backends: list[Backend] = Field(default_factory=lambda: ["postgres", "gremlin"], min_length=1, max_length=2)

def _allowed(path: Path) -> bool:
    configured = os.getenv("CODEMIGRATER_ALLOWED_ROOTS", ".")
    roots = [Path(p).expanduser().resolve() for p in configured.split(os.pathsep) if p]
    return any(path == root or root in path.parents for root in roots)

def _scan(root_value: str, max_files: int = 5000) -> GraphSnapshot:
    root = Path(root_value).expanduser().resolve(strict=True)
    if not root.is_dir():
        raise DiscoveryError("Repository root must be a directory")
    if not _allowed(root):
        raise PermissionError("Repository path is outside configured allowed roots")
    max_file_bytes = int(os.getenv("CODEMIGRATER_MAX_FILE_BYTES", "1000000"))
    if not 1 <= max_file_bytes <= 5_000_000:
        raise DiscoveryError("CODEMIGRATER_MAX_FILE_BYTES must be between 1 and 5000000")
    return scan_repository(root, max_files=max_files, max_file_bytes=max_file_bytes)

@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    return templates.TemplateResponse(request=request, name="index.html", context={})

@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "codemigrater", "version": "0.1.0"}

@app.post("/ui/scan", response_class=HTMLResponse)
def ui_scan(request: Request, root: str = Form(...)):
    try:
        graph = _scan(root)
        return templates.TemplateResponse(request=request, name="result.html", context={
            "nodes": len(graph.nodes), "relationships": len(graph.relationships),
            "warnings": len(graph.warnings), "snapshot_id": graph.snapshot_id,
            "graph_json": json.dumps(graph.model_dump(mode="json"), indent=2)})
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except (OSError, DiscoveryError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

@app.post("/v1/discovery/scan")
def scan(request: ScanRequest) -> dict:
    try:
        return _scan(request.root, request.max_files).model_dump(mode="json")
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except (OSError, DiscoveryError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

@app.post("/v1/architecture/project")
def architecture_project(request: GraphRequest) -> dict:
    try:
        graph = GraphSnapshot.model_validate(request.graph)
        return project_architecture(graph).model_dump(mode="json")
    except (KeyError, ValueError, TypeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

@app.post("/v1/calm/export")
def calm_export(request: GraphRequest) -> dict:
    try:
        graph = GraphSnapshot.model_validate(request.graph)
        projection = project_architecture(graph)
        return export_calm(graph, projection)
    except (KeyError, ValueError, TypeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

@app.post("/v1/security/scan")
def security_scan(request: SecurityScanRequest) -> dict:
    try:
        root = Path(request.root).expanduser().resolve(strict=True)
        if not root.is_dir():
            raise ValueError("Security scan root must be a directory")
        if not _allowed(root):
            raise HTTPException(status_code=403, detail="Repository path is outside configured allowed roots")
        return scan_secrets(root, max_files=request.max_files,
                            max_file_bytes=request.max_file_bytes).model_dump(mode="json")
    except HTTPException:
        raise
    except (KeyError, OSError, ValueError, TypeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

@app.post("/v1/calm/import")
def calm_import(request: CalmValidateRequest) -> dict:
    """Import a CALM document into a loss-preserving internal graph snapshot."""
    try:
        return calm_document_to_snapshot(request.document).model_dump(mode="json")
    except (KeyError, ValueError, TypeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

@app.post("/v1/architecture/drift")
def architecture_drift(request: DriftCompareRequest) -> dict:
    """Compare explicit baseline/current snapshots and optionally apply drift policy labels."""
    try:
        baseline = GraphSnapshot.model_validate(request.baseline)
        current = GraphSnapshot.model_validate(request.current)
        if request.expected_baseline_snapshot_id and baseline.snapshot_id != request.expected_baseline_snapshot_id:
            raise ValueError("Baseline snapshot_id does not match expected_baseline_snapshot_id")
        approval = None
        if request.baseline_registry is not None:
            from codemigrater.architecture.baseline import verify_registered_baseline
            approval = verify_registered_baseline(baseline, request.baseline_registry)
        report = compare_snapshots(baseline, current)
        if approval:
            report["baseline_approval"] = approval
        if request.policy is not None:
            report = classify_drift(report, request.policy)
        return report
    except (KeyError, ValueError, TypeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

@app.post("/v1/calm/compare")
def calm_compare(request: CalmCompareRequest) -> dict:
    """Compare a discovered graph with a CALM baseline using explicit identity mapping."""
    try:
        discovered = GraphSnapshot.model_validate(request.graph)
        baseline = calm_document_to_snapshot(request.calm_document)
        return compare_with_calm_baseline(discovered, baseline, request.node_mapping)
    except (KeyError, ValueError, TypeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

@app.post("/v1/calm/validate")
def calm_validate(request: CalmValidateRequest) -> dict:
    try:
        schema_value = request.schema_path or os.getenv("CODEMIGRATER_CALM_SCHEMA")
        if not schema_value:
            raise HTTPException(status_code=503, detail="Set CODEMIGRATER_CALM_SCHEMA or provide schema_path")
        schema_path = Path(schema_value).expanduser().resolve(strict=True)
        if not _allowed(schema_path):
            raise HTTPException(status_code=403, detail="CALM schema path is outside configured allowed roots")
        bundle_value = request.schema_bundle_dir or os.getenv("CODEMIGRATER_CALM_SCHEMA_BUNDLE")
        bundle_path = Path(bundle_value).expanduser().resolve(strict=True) if bundle_value else None
        if bundle_path and not _allowed(bundle_path):
            raise HTTPException(status_code=403, detail="CALM schema bundle is outside configured allowed roots")
        schema_errors = validate_calm_document(request.document, schema_path, bundle_path)
        semantic_errors = validate_calm_semantics(request.document)
        errors = schema_errors + semantic_errors
        return {"valid": not errors, "errors": errors,
                "schema_errors": schema_errors, "semantic_errors": semantic_errors,
                "schema": str(schema_path)}
    except HTTPException:
        raise
    except (KeyError, OSError, ValueError, TypeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

@app.post("/v1/governance/evaluate")
def evaluate(request: PolicyRequest) -> dict:
    try:
        policy = validate_policy_document(request.policy)
        return evaluate_policies(GraphSnapshot.model_validate(request.graph), policy).model_dump(mode="json")
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

@app.post("/v1/governance/report")
def governance_report(request: GovernanceReportRequest) -> dict:
    """Return a deterministic aggregate of supplied policy, CALM and drift checks."""
    try:
        from codemigrater.architecture.report import build_governance_report
        graph = GraphSnapshot.model_validate(request.graph)
        baseline = GraphSnapshot.model_validate(request.baseline) if request.baseline is not None else None
        current = GraphSnapshot.model_validate(request.current) if request.current is not None else None
        return build_governance_report(
            graph, request.policy, calm_document=request.calm_document,
            node_mapping=request.node_mapping, baseline=baseline, current=current,
            drift_policy=request.drift_policy,
            expected_baseline_snapshot_id=request.expected_baseline_snapshot_id,
            baseline_registry=request.baseline_registry,
        )
    except (KeyError, ValueError, TypeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

@app.post("/v1/pipeline/scan")
def scan_pipeline(request: PipelineScanRequest) -> dict:
    """Discover source, project architecture, and optionally persist both graph levels."""
    try:
        graph = _scan(request.root, request.max_files)
        projection = project_architecture(graph)
        result = {"source_snapshot": graph.model_dump(mode="json"),
                  "architecture_projection": projection.model_dump(mode="json"),
                  "stored": []}
        if request.persist:
            backends = request.backends
            architecture_snapshot = GraphSnapshot(
                graph_id=graph.graph_id + ":architecture",
                snapshot_id=projection.projection_id,
                source=graph.source,
                nodes=projection.components + [n for n in graph.nodes if n.type == "external_dependency"],
                relationships=[r for r in projection.relationships
                               if r.type in {"depends_on", "references_external"}],
                warnings=projection.warnings,
            )
            stores = []
            if "postgres" in backends:
                dsn = os.getenv("CODEMIGRATER_POSTGRES_DSN")
                if not dsn:
                    raise HTTPException(status_code=503, detail="PostgreSQL DSN is not configured")
                from codemigrater.storage.postgres import PostgresSnapshotStore
                store = PostgresSnapshotStore(dsn)
                store.initialize()
                stores.append(("postgres", store))
            if "gremlin" in backends:
                endpoint = os.getenv("CODEMIGRATER_GREMLIN_URL")
                if not endpoint:
                    raise HTTPException(status_code=503, detail="Gremlin URL is not configured")
                from codemigrater.storage.gremlin import GremlinSnapshotStore
                stores.append(("gremlin", GremlinSnapshotStore(
                    endpoint, os.getenv("CODEMIGRATER_GREMLIN_TRAVERSAL_SOURCE", "g"))))
            try:
                for name, store in stores:
                    store.write_snapshot(graph)
                    store.write_snapshot(architecture_snapshot)
                    result["stored"].append(name)
            finally:
                for _, store in stores:
                    close = getattr(store, "close", None)
                    if close:
                        close()
        result["summary"] = {
            "source_nodes": len(graph.nodes),
            "source_relationships": len(graph.relationships),
            "architecture_components": len(projection.components),
            "architecture_relationships": len(projection.relationships),
            "warnings": graph.warnings + projection.warnings,
        }
        return result
    except HTTPException:
        raise
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except (KeyError, OSError, ValueError, TypeError, DiscoveryError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

@app.post("/v1/storage/snapshot")
def store_snapshot(request: StorageSnapshotRequest) -> dict:
    """Persist a validated snapshot to configured PostgreSQL and/or Gremlin backends."""
    try:
        graph = GraphSnapshot.model_validate(request.graph)
        backends = request.backends
        stored = []
        if "postgres" in backends:
            dsn = os.getenv("CODEMIGRATER_POSTGRES_DSN")
            if not dsn:
                raise HTTPException(status_code=503, detail="PostgreSQL DSN is not configured")
            from codemigrater.storage.postgres import PostgresSnapshotStore
            store = PostgresSnapshotStore(dsn)
            store.initialize()
            store.write_snapshot(graph)
            stored.append("postgres")
        if "gremlin" in backends:
            endpoint = os.getenv("CODEMIGRATER_GREMLIN_URL")
            if not endpoint:
                raise HTTPException(status_code=503, detail="Gremlin URL is not configured")
            from codemigrater.storage.gremlin import GremlinSnapshotStore
            store = GremlinSnapshotStore(endpoint, os.getenv("CODEMIGRATER_GREMLIN_TRAVERSAL_SOURCE", "g"))
            try:
                store.write_snapshot(graph)
            finally:
                store.close()
            stored.append("gremlin")
        if not stored:
            raise HTTPException(status_code=400, detail="Select postgres and/or gremlin backend")
        return {"snapshot_id": graph.snapshot_id, "stored": stored}
    except HTTPException:
        raise
    except (KeyError, ValueError, TypeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
