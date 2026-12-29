"""HTTP API for local discovery and deterministic policy evaluation."""
from __future__ import annotations

import json
import os
from pathlib import Path
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from codemigrater.discovery.scanner import DiscoveryError, scan_repository
from codemigrater.governance.policy import evaluate_policies, validate_policy_document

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


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "codemigrater", "version": "0.1.0"}


@app.post("/v1/discovery/scan")
def scan(request: ScanRequest) -> dict:
    try:
        root = Path(request.root).expanduser().resolve(strict=True)
        if not _allowed(root):
            raise HTTPException(status_code=403, detail="Repository path is outside configured allowed roots")
        graph = scan_repository(root, max_files=request.max_files,
                                max_file_bytes=int(os.getenv("CODEMIGRATER_MAX_FILE_BYTES", "1000000")))
        return graph.model_dump(mode="json")
    except HTTPException:
        raise
    except (OSError, DiscoveryError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/v1/governance/evaluate")
def evaluate(request: PolicyRequest) -> dict:
    try:
        policy = validate_policy_document(request.policy)
        result = evaluate_policies(
            __import__("codemigrater.models", fromlist=["GraphSnapshot"]).GraphSnapshot.model_validate(request.graph),
            policy,
        )
        return result.model_dump(mode="json")
    except (ValueError, TypeError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
