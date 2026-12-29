"""Versioned internal graph contracts. CALM is deliberately not the storage schema."""
from __future__ import annotations
from datetime import datetime, timezone
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field

class Provenance(BaseModel):
    origin: Literal["source", "declared", "runtime", "imported"] = "source"
    repository_id: str | None = None
    file_path: str | None = None
    line: int | None = None
    symbol: str | None = None
    commit_sha: str | None = None
    evidence_type: str | None = None
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)

class GraphNode(BaseModel):
    model_config = ConfigDict(extra="allow")
    id: str
    type: str
    label: str
    properties: dict[str, Any] = Field(default_factory=dict)
    provenance: list[Provenance] = Field(default_factory=list)

class GraphRelationship(BaseModel):
    id: str
    source_id: str
    target_id: str
    type: str
    properties: dict[str, Any] = Field(default_factory=dict)
    provenance: list[Provenance] = Field(default_factory=list)

class GraphSnapshot(BaseModel):
    graph_id: str
    schema_version: str = "1.0.0"
    snapshot_id: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    source: str
    nodes: list[GraphNode]
    relationships: list[GraphRelationship] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)

class ArchitectureProjection(BaseModel):
    projection_id: str
    source_snapshot_id: str
    components: list[GraphNode]
    relationships: list[GraphRelationship]
    warnings: list[str] = Field(default_factory=list)

class PolicyFinding(BaseModel):
    rule_id: str
    severity: Literal["info", "warning", "error", "critical"]
    message: str
    subject: str
    evidence: list[Provenance] = Field(default_factory=list)

class PolicyResult(BaseModel):
    passed: bool
    findings: list[PolicyFinding]
    evaluated_rules: int
