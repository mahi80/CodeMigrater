"""Read-only, bounded source discovery. No discovered code is executed."""
from __future__ import annotations
import ast
import hashlib
import json
import os
import re
from pathlib import Path
from typing import Iterable
from codemigrater.models import GraphNode, GraphRelationship, GraphSnapshot, Provenance

SUPPORTED = {".py": "python", ".java": "java", ".ts": "typescript",
             ".tsx": "typescript", ".js": "javascript", ".jsx": "javascript"}
SKIP_DIRS = {".git", ".hg", ".svn", "node_modules", ".venv", "venv", "env",
             "__pycache__", "dist", "build", "target", "vendor", ".next",
             ".pytest_cache", ".mypy_cache", ".ruff_cache", "coverage"}
IMPORT_PATTERNS = {
    "python": [re.compile(r"^\s*from\s+([.\w]+)\s+import\s+", re.M),
               re.compile(r"^\s*import\s+([\w.]+)", re.M)],
    "java": [re.compile(r"^\s*import\s+(?:static\s+)?([\w.]+)\s*;", re.M)],
    "typescript": [re.compile(r"""\b(?:import|export)\s+(?:[^;]*?\s+from\s+)?["']([^"']+)["']"""),
                   re.compile(r"""\bimport\s*\(\s*["']([^"']+)["']\s*\)""")],
    "javascript": [re.compile(r"""\b(?:import|export)\s+(?:[^;]*?\s+from\s+)?["']([^"']+)["']"""),
                   re.compile(r"""\b(?:require|import)\s*\(\s*["']([^"']+)["']\s*\)""")],
}

class DiscoveryError(ValueError):
    pass

def _iter_files(root: Path, max_files: int) -> Iterable[Path]:
    count = 0
    for current, dirs, names in os.walk(root, followlinks=False):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS
                         and not (Path(current) / d).is_symlink())
        for name in sorted(names):
            path = Path(current) / name
            if path.is_symlink() or path.suffix.lower() not in SUPPORTED:
                continue
            count += 1
            if count > max_files:
                raise DiscoveryError(f"Repository exceeds configured limit of {max_files} source files")
            yield path

def _line_for(content: str, match_start: int) -> int:
    return content.count("\n", 0, match_start) + 1


def _python_imports(content: str) -> list[tuple[str, int]]:
    """Extract Python imports from syntax nodes, never from comments or strings."""
    tree = ast.parse(content)
    imports: list[tuple[str, int]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.extend((alias.name, node.lineno) for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            prefix = "." * node.level
            module = node.module or ""
            if module:
                imports.append((prefix + module, node.lineno))
            elif prefix:
                imports.extend((prefix + alias.name, node.lineno) for alias in node.names)
    return sorted(imports, key=lambda item: item[1])


def scan_repository(root_path: str | Path, *, max_files: int = 5000,
                    max_file_bytes: int = 1_000_000) -> GraphSnapshot:
    if max_files < 1 or max_file_bytes < 1:
        raise DiscoveryError("Scan limits must be positive integers")
    root = Path(root_path).expanduser().resolve(strict=True)
    if not root.is_dir():
        raise DiscoveryError("Repository root must be a directory")
    graph_id = "repo:" + hashlib.sha256(str(root).encode()).hexdigest()[:16]
    files = list(_iter_files(root, max_files))
    relative_paths = {p: p.relative_to(root).as_posix() for p in files}
    nodes: list[GraphNode] = []
    relationships: list[GraphRelationship] = []
    file_ids: dict[Path, str] = {}
    import_records: list[tuple[Path, str, int]] = []
    warnings: list[str] = []
    for path in files:
        rel = relative_paths[path]
        try:
            if path.stat().st_size > max_file_bytes:
                warnings.append(f"Skipped oversized file: {rel}")
                continue
            content = path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            warnings.append(f"Could not read {rel}: {exc.__class__.__name__}")
            continue
        language = SUPPORTED[path.suffix.lower()]
        file_id = "file:" + graph_id + ":" + hashlib.sha256(rel.encode()).hexdigest()[:20]
        file_ids[path] = file_id
        nodes.append(GraphNode(id=file_id, type="source_file", label=path.name,
            properties={"path": rel, "language": language, "loc": len(content.splitlines()),
                        "content_sha256": hashlib.sha256(content.encode("utf-8")).hexdigest()},
            provenance=[Provenance(file_path=rel, evidence_type="file_inventory", confidence=1.0)]))
        if language == "python":
            try:
                import_records.extend((path, specifier, line)
                                      for specifier, line in _python_imports(content))
            except SyntaxError:
                warnings.append(f"Python AST parsing failed; regex fallback used: {rel}")
                for pattern in IMPORT_PATTERNS[language]:
                    for match in pattern.finditer(content):
                        import_records.append((path, match.group(1), _line_for(content, match.start())))
        else:
            for pattern in IMPORT_PATTERNS[language]:
                for match in pattern.finditer(content):
                    import_records.append((path, match.group(1), _line_for(content, match.start())))
    for source_path, specifier, line in import_records:
        source_id = file_ids.get(source_path)
        if not source_id:
            continue
        target_path: Path | None = None
        if source_path.suffix.lower() == ".py":
            if specifier.startswith("."):
                level = len(specifier) - len(specifier.lstrip("."))
                module = specifier.lstrip(".")
                base = source_path.parent
                for _ in range(max(level - 1, 0)):
                    base = base.parent
                candidate = base / module.replace(".", "/")
            else:
                candidate = root / specifier.replace(".", "/")
            options = [Path(str(candidate) + ".py"), candidate / "__init__.py"]
            target_path = next((option for option in options if option in file_ids), None)
        elif specifier.startswith("."):
            candidate = (source_path.parent / specifier).resolve()
            options = [candidate, *[Path(str(candidate) + ext) for ext in SUPPORTED],
                       candidate / "__init__.py", candidate / "index.ts", candidate / "index.js"]
            target_path = next((option for option in options if option in file_ids), None)
        elif source_path.suffix.lower() == ".java":
            suffix = specifier.replace(".", "/") + ".java"
            target_path = next((p for p in file_ids if relative_paths[p].endswith(suffix)), None)
        target_id = file_ids.get(target_path) if target_path else None
        rel_id = hashlib.sha256(f"{source_id}|{specifier}|{line}".encode()).hexdigest()[:24]
        relationships.append(GraphRelationship(id="rel:" + rel_id, source_id=source_id,
            target_id=target_id or "external:" + graph_id + ":" + hashlib.sha256(specifier.encode()).hexdigest()[:20],
            type="imports" if target_id else "references_external",
            properties={"specifier": specifier, "resolved": bool(target_id)},
            provenance=[Provenance(file_path=relative_paths[source_path], line=line,
                                   evidence_type="static_import_pattern", confidence=0.85)]))
        if not target_id:
            external_id = "external:" + graph_id + ":" + hashlib.sha256(specifier.encode()).hexdigest()[:20]
            if not any(n.id == external_id for n in nodes):
                nodes.append(GraphNode(id=external_id, type="external_dependency", label=specifier,
                    properties={"specifier": specifier},
                    provenance=[Provenance(file_path=relative_paths[source_path], line=line,
                                           evidence_type="static_import_pattern", confidence=0.85)]))
    seed_payload = {
        "nodes": [n.model_dump(mode="json") for n in sorted(nodes, key=lambda item: item.id)],
        "relationships": [r.model_dump(mode="json") for r in sorted(relationships, key=lambda item: item.id)],
    }
    seed = json.dumps(seed_payload, sort_keys=True, separators=(",", ":"))
    return GraphSnapshot(graph_id=graph_id, snapshot_id=hashlib.sha256(seed.encode()).hexdigest()[:24],
                         source=str(root), nodes=nodes, relationships=relationships, warnings=warnings)
