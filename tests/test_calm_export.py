from codemigrater.architecture.projector import project_architecture
from codemigrater.calm.exporter import CALM_SCHEMA, export_calm
from codemigrater.discovery.scanner import scan_repository


def test_calm_export_is_conservative_and_preserves_import_evidence(tmp_path):
    (tmp_path / "payments").mkdir()
    (tmp_path / "accounts").mkdir()
    (tmp_path / "payments" / "api.py").write_text(
        "from accounts.service import debit\\n", encoding="utf-8")
    (tmp_path / "accounts" / "service.py").write_text("def debit(): return True\\n", encoding="utf-8")
    snapshot = scan_repository(tmp_path)
    projection = project_architecture(snapshot)
    calm = export_calm(snapshot, projection)
    assert calm["$schema"] == CALM_SCHEMA
    assert {node["node-type"] for node in calm["nodes"]} == {"system", "service"}
    assert calm["relationships"][0]["relationship-type"]["composed-of"]
    deps = calm["metadata"]["codemigrater"]["observed-source-dependencies"]
    assert deps[0]["relationship"] == "depends_on"
    assert deps[0]["evidence"][0]["file_path"] == "payments/api.py"
