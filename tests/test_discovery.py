from codemigrater.discovery.scanner import scan_repository


def test_scan_discovers_python_import_and_provenance(tmp_path):
    (tmp_path / "app.py").write_text("from .service import run\n", encoding="utf-8")
    (tmp_path / "service.py").write_text("def run():\n    return True\n", encoding="utf-8")
    graph = scan_repository(tmp_path)
    assert sum(n.type == "source_file" for n in graph.nodes) == 2
    edge = next(r for r in graph.relationships if r.type == "imports")
    assert edge.provenance[0].file_path == "app.py"
    assert edge.provenance[0].line == 1
    assert edge.provenance[0].confidence == 0.85


def test_scan_does_not_follow_symlinks(tmp_path):
    outside = tmp_path.parent / "outside.py"
    outside.write_text("import os\n", encoding="utf-8")
    (tmp_path / "linked.py").symlink_to(outside)
    graph = scan_repository(tmp_path)
    assert not any(n.properties.get("path") == "linked.py" for n in graph.nodes)


def test_external_import_is_not_claimed_as_local(tmp_path):
    (tmp_path / "main.py").write_text("import requests\n", encoding="utf-8")
    graph = scan_repository(tmp_path)
    assert any(r.type == "references_external" for r in graph.relationships)


def test_snapshot_id_changes_when_source_content_changes(tmp_path):
    source = tmp_path / "main.py"
    source.write_text("value = 1\\n", encoding="utf-8")
    first = scan_repository(tmp_path)
    source.write_text("value = 2\\n", encoding="utf-8")
    second = scan_repository(tmp_path)
    assert first.snapshot_id != second.snapshot_id
