from codemigrater.architecture.projector import project_architecture
from codemigrater.discovery.scanner import scan_repository


def test_projector_aggregates_directories_and_keeps_source_evidence(tmp_path):
    (tmp_path / "payments").mkdir()
    (tmp_path / "accounts").mkdir()
    (tmp_path / "payments" / "api.py").write_text(
        "from accounts.service import debit\n", encoding="utf-8")
    (tmp_path / "accounts" / "service.py").write_text(
        "def debit(): return True\n", encoding="utf-8")
    graph = scan_repository(tmp_path)
    projection = project_architecture(graph)
    assert len(projection.components) == 2
    dependency = next(edge for edge in projection.relationships if edge.type == "depends_on")
    assert dependency.provenance[0].file_path == "payments/api.py"
    assert dependency.provenance[0].line == 1
    assert projection.source_snapshot_id == graph.snapshot_id
