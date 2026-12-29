"""HTMX UI and HTTP API for read-only discovery and governance."""
from __future__ import annotations
import json
import os
from pathlib import Path
from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field
from codemigrater.discovery.scanner import DiscoveryError, scan_repository
from codemigrater.architecture.projector import project_architecture
from codemigrater.calm.exporter import export_calm
from codemigrater.calm.validation import validate_calm_document
from codemigrater.security.secrets import scan_secrets
from codemigrater.governance.policy import evaluate_policies, validate_policy_document
from codemigrater.models import GraphSnapshot

BASE_DIR = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))
app = FastAPI(title="CodeMigrater API", version="0.1.0",
              description="Read-only architecture discovery and governance foundation")

class ScanRequest(BaseModel):
    root: str
    max_files: int = Field(default=5000, ge=1, le=20000)

class PolicyRequest(BaseModel):
    graph: dict
    policy: dict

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
    return scan_repository(root, max_files=max_files,
        max_file_bytes=int(os.getenv("CODEMIGRATER_MAX_FILE_BYTES", "1000000")))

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
def architecture_project(request: dict) -> dict:
    try:
        graph = GraphSnapshot.model_validate(request["graph"])
        return project_architecture(graph).model_dump(mode="json")
    except (KeyError, ValueError, TypeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

@app.post("/v1/calm/export")
def calm_export(request: dict) -> dict:
    try:
        graph = GraphSnapshot.model_validate(request["graph"])
        projection = project_architecture(graph)
        return export_calm(graph, projection)
    except (KeyError, ValueError, TypeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

@app.post("/v1/security/scan")
def security_scan(request: dict) -> dict:
    try:
        root = Path(request["root"]).expanduser().resolve(strict=True)
        if not _allowed(root):
            raise HTTPException(status_code=403, detail="Repository path is outside configured allowed roots")
        return scan_secrets(root, max_files=int(request.get("max_files", 10000))).model_dump(mode="json")
    except HTTPException:
        raise
    except (KeyError, OSError, ValueError, TypeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

@app.post("/v1/calm/validate")
def calm_validate(request: dict) -> dict:
    try:
        schema_value = request.get("schema_path") or os.getenv("CODEMIGRATER_CALM_SCHEMA")
        if not schema_value:
            raise HTTPException(status_code=503, detail="Set CODEMIGRATER_CALM_SCHEMA or provide schema_path")
        schema_path = Path(schema_value).expanduser().resolve(strict=True)
        if not _allowed(schema_path):
            raise HTTPException(status_code=403, detail="CALM schema path is outside configured allowed roots")
        bundle_value = request.get("schema_bundle_dir") or os.getenv("CODEMIGRATER_CALM_SCHEMA_BUNDLE")
        bundle_path = Path(bundle_value).expanduser().resolve(strict=True) if bundle_value else None
        if bundle_path and not _allowed(bundle_path):
            raise HTTPException(status_code=403, detail="CALM schema bundle is outside configured allowed roots")
        errors = validate_calm_document(request["document"], schema_path, bundle_path)
        return {"valid": not errors, "errors": errors, "schema": str(schema_path)}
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

@app.post("/v1/pipeline/scan")
def scan_pipeline(request: dict) -> dict:
    """Discover source, project architecture, and optionally persist both graph levels."""
    try:
        graph = _scan(request["root"], int(request.get("max_files", 5000)))
        projection = project_architecture(graph)
        result = {"source_snapshot": graph.model_dump(mode="json"),
                  "architecture_projection": projection.model_dump(mode="json"),
                  "stored": []}
        if request.get("persist", False):
            backends = request.get("backends", ["postgres", "gremlin"])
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
def store_snapshot(request: dict) -> dict:
    """Persist a validated snapshot to configured PostgreSQL and/or Gremlin backends."""
    try:
        graph = GraphSnapshot.model_validate(request["graph"])
        backends = request.get("backends", ["postgres", "gremlin"])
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
