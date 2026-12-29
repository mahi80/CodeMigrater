"""Rebuild the current Gremlin projection from authoritative PostgreSQL snapshots."""
from __future__ import annotations

import os
from dataclasses import dataclass

from codemigrater.storage.gremlin import GremlinSnapshotStore
from codemigrater.storage.postgres import PostgresSnapshotStore


@dataclass(frozen=True)
class ReconciliationResult:
    selected: int
    projected: int
    failed_graph_ids: tuple[str, ...]


def reconcile_gremlin(
    postgres_dsn: str,
    gremlin_endpoint: str,
    traversal_source: str = "g",
    graph_id: str | None = None,
    dry_run: bool = False,
) -> ReconciliationResult:
    """Project latest PostgreSQL snapshot per graph into Gremlin.

    A failed graph is reported and does not prevent independent graph identities
    from being rebuilt. Callers must treat any failure as an unsuccessful run.
    """
    postgres = PostgresSnapshotStore(postgres_dsn)
    snapshots = postgres.list_latest_snapshots(graph_id=graph_id)
    if dry_run:
        return ReconciliationResult(
            selected=len(snapshots), projected=0, failed_graph_ids=()
        )

    gremlin = GremlinSnapshotStore(gremlin_endpoint, traversal_source)
    projected = 0
    failed: list[str] = []
    try:
        for snapshot in snapshots:
            try:
                gremlin.write_snapshot(snapshot)
                projected += 1
            except Exception:
                # Do not include payloads or credentials in operational output.
                failed.append(snapshot.graph_id)
    finally:
        gremlin.close()

    return ReconciliationResult(
        selected=len(snapshots),
        projected=projected,
        failed_graph_ids=tuple(failed),
    )


def reconcile_from_environment(
    graph_id: str | None = None, dry_run: bool = False
) -> ReconciliationResult:
    dsn = os.getenv("CODEMIGRATER_POSTGRES_DSN")
    endpoint = os.getenv("CODEMIGRATER_GREMLIN_URL")
    if not dsn:
        raise RuntimeError("CODEMIGRATER_POSTGRES_DSN is not configured")
    if not endpoint and not dry_run:
        raise RuntimeError("CODEMIGRATER_GREMLIN_URL is not configured")
    if dry_run:
        # A dry run only reads PostgreSQL; no Gremlin endpoint is needed.
        postgres = PostgresSnapshotStore(dsn)
        snapshots = postgres.list_latest_snapshots(graph_id=graph_id)
        return ReconciliationResult(
            selected=len(snapshots), projected=0, failed_graph_ids=()
        )
    return reconcile_gremlin(
        postgres_dsn=dsn,
        gremlin_endpoint=endpoint,
        traversal_source=os.getenv("CODEMIGRATER_GREMLIN_TRAVERSAL_SOURCE", "g"),
        graph_id=graph_id,
    )
