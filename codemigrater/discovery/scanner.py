"""Read-only, bounded source discovery. No discovered code is executed."""
from __future__ import annotations
import ast
import hashlib
import json
import os
import re
import tomllib

import tree_sitter_java
import tree_sitter_javascript
import tree_sitter_typescript
from tree_sitter import Language, Parser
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




def _java_imports(content: str) -> tuple[list[tuple[str, int]], bool]:
    """Extract Java import declarations from tree-sitter syntax nodes."""
    parser = Parser(Language(tree_sitter_java.language()))
    tree = parser.parse(content.encode("utf-8"))
    imports: list[tuple[str, int]] = []

    def visit(node) -> None:
        if node.type == "import_declaration":
            declaration = node.text.decode("utf-8", errors="replace")
            match = re.fullmatch(
                r"\s*import\s+(static\s+)?([\w.$]+(?:\.\*)?)\s*;\s*",
                declaration,
            )
            if match:
                specifier = ("static " if match.group(1) else "") + match.group(2)
                imports.append((specifier, node.start_point[0] + 1))
        for child in node.children:
            visit(child)

    visit(tree.root_node)
    return sorted(imports, key=lambda item: item[1]), tree.root_node.has_error



def _javascript_typescript_imports(
    content: str, language_name: str, *, tsx: bool = False
) -> tuple[list[tuple[str, int, list[dict[str, str]]]], bool]:
    """Extract static and literal dynamic module references from JS/TS AST nodes."""
    if language_name == "typescript":
        grammar = tree_sitter_typescript.language_tsx() if tsx else tree_sitter_typescript.language_typescript()
    else:
        grammar = tree_sitter_javascript.language()
    parser = Parser(Language(grammar))
    tree = parser.parse(content.encode("utf-8"))
    imports: list[tuple[str, int, list[dict[str, str]]]] = []
    seen: set[tuple[str, int]] = set()

    def add_source(node, bindings: list[dict[str, str]] | None = None) -> None:
        if node is None or node.type not in {"string", "string_literal"}:
            return
        raw = node.text.decode("utf-8", errors="replace")
        if len(raw) >= 2 and raw[0] in {"'", '"'} and raw[-1] == raw[0]:
            specifier = raw[1:-1]
            record = (specifier, node.start_point[0] + 1)
            if specifier and record not in seen:
                seen.add(record)
                imports.append((specifier, record[1], bindings or []))

    def binding_evidence(statement) -> list[dict[str, str]]:
        evidence: list[dict[str, str]] = []
        def visit_binding(node) -> None:
            if node.type in {"import_specifier", "export_specifier"}:
                name = node.child_by_field_name("name")
                alias = node.child_by_field_name("alias")
                if name is not None:
                    imported = name.text.decode("utf-8", errors="replace")
                    local = alias.text.decode("utf-8", errors="replace") if alias is not None else imported
                    evidence.append({"kind": node.type, "imported": imported, "local": local})
            elif node.type == "namespace_import":
                identifiers = [child for child in node.named_children if child.type == "identifier"]
                if identifiers:
                    local = identifiers[-1].text.decode("utf-8", errors="replace")
                    evidence.append({"kind": "namespace_import", "imported": "*", "local": local})
            elif node.type == "import_clause":
                for child in node.named_children:
                    if child.type == "identifier":
                        local = child.text.decode("utf-8", errors="replace")
                        evidence.append({"kind": "default_import", "imported": "default", "local": local})
                    else:
                        visit_binding(child)
                return
            for child in node.named_children:
                visit_binding(child)
        visit_binding(statement)
        return evidence

    def visit(node) -> None:
        if node.type in {"import_statement", "export_statement"}:
            add_source(node.child_by_field_name("source"), binding_evidence(node))
        elif node.type == "call_expression":
            function = node.child_by_field_name("function")
            if function is not None:
                name = function.text.decode("utf-8", errors="replace")
                if name in {"import", "require"}:
                    arguments = node.child_by_field_name("arguments")
                    if arguments is not None and arguments.named_children:
                        add_source(arguments.named_children[0])
        for child in node.children:
            visit(child)

    visit(tree.root_node)
    return sorted(imports, key=lambda item: item[1]), tree.root_node.has_error


def _manifest_dependencies(root: Path, graph_id: str) -> tuple[list[GraphNode], list[GraphRelationship], list[str]]:
    """Read bounded, declarative dependency metadata without executing build tooling."""
    nodes: list[GraphNode] = []
    relationships: list[GraphRelationship] = []
    warnings: list[str] = []
    manifests = [root / name for name in (
        "pyproject.toml", "uv.lock", "poetry.lock", "package.json", "package-lock.json", "pom.xml", "build.gradle", "build.gradle.kts"
    )]
    manifests.extend(sorted(root.glob("requirements*.txt")))
    for manifest in manifests:
        if not manifest.is_file() or manifest.is_symlink():
            continue
        try:
            if manifest.stat().st_size > 1_000_000:
                warnings.append(f"Skipped oversized dependency manifest: {manifest.name}")
                continue
            raw = manifest.read_text(encoding="utf-8", errors="strict")
            declarations: list[tuple[str, str, str]] = []
            npm_root_dependencies: list[tuple[str, str, str]] = []
            if manifest.name == "pyproject.toml":
                data = tomllib.loads(raw)
                project = data.get("project", {})
                if isinstance(project, dict):
                    for item in project.get("dependencies", []) or []:
                        if isinstance(item, str):
                            declarations.append(("python", item, "runtime"))
                    optional = project.get("optional-dependencies", {})
                    if isinstance(optional, dict):
                        for group, values in optional.items():
                            if isinstance(values, list):
                                declarations.extend(("python", item, f"optional:{group}")
                                                    for item in values if isinstance(item, str))
            elif manifest.name in {"uv.lock", "poetry.lock"}:
                data = tomllib.loads(raw)
                packages = data.get("package", [])
                if not isinstance(packages, list):
                    raise ValueError("lockfile package section must be an array")
                locked: dict[str, list[tuple[str, str, str]]] = {}
                for package in packages:
                    if not isinstance(package, dict):
                        raise ValueError("lockfile package entry must be a table")
                    name, version = package.get("name"), package.get("version")
                    if not isinstance(name, str) or not isinstance(version, str):
                        continue
                    normalized = name.lower().replace("_", "-")
                    source_key = json.dumps(package.get("source", {}), sort_keys=True, separators=(",", ":"))
                    package_id = "locked-dependency:" + hashlib.sha256(
                        f"{normalized}=={version}|{source_key}".encode()
                    ).hexdigest()[:20]
                    locked.setdefault(normalized, []).append((name, version, package_id))
                    nodes.append(GraphNode(
                        id=package_id, type="locked_dependency", label=f"{name}=={version}",
                        properties={"ecosystem": "python", "name": name, "version": version,
                                    "lockfile": manifest.name,
                                    "source": package.get("source")},
                        provenance=[Provenance(file_path=manifest.relative_to(root).as_posix(),
                                               evidence_type="lockfile_package", confidence=1.0)],
                    ))
                for package in packages:
                    if not isinstance(package, dict):
                        continue
                    parent_name, parent_version = package.get("name"), package.get("version")
                    if not isinstance(parent_name, str) or not isinstance(parent_version, str):
                        continue
                    parent_matches = locked.get(parent_name.lower().replace("_", "-"), [])
                    parent = next((item for item in parent_matches if item[1] == parent_version), None)
                    if parent is None:
                        continue
                    dependencies = package.get("dependencies", [])
                    dependency_items: list[tuple[str, str | None]] = []
                    if manifest.name == "uv.lock" and isinstance(dependencies, list):
                        dependency_items.extend(
                            (item["name"], item.get("specifier"))
                            for item in dependencies
                            if isinstance(item, dict) and isinstance(item.get("name"), str)
                        )
                    elif manifest.name == "poetry.lock" and isinstance(dependencies, dict):
                        dependency_items.extend(
                            (name, value.get("version") if isinstance(value, dict) else value)
                            for name, value in dependencies.items()
                            if isinstance(name, str) and name.lower() != "python"
                        )
                    for dependency_name, specifier in dependency_items:
                        matches = locked.get(dependency_name.lower().replace("_", "-"), [])
                        if len(matches) != 1:
                            continue
                        child = matches[0]
                        relationships.append(GraphRelationship(
                            id="rel:" + hashlib.sha256(f"{parent[2]}|{child[2]}".encode()).hexdigest()[:24],
                            source_id=parent[2], target_id=child[2], type="lockfile_depends_on",
                            properties={"evidence": manifest.name, "specifier": specifier},
                            provenance=[Provenance(file_path=manifest.relative_to(root).as_posix(),
                                                   evidence_type="lockfile_dependency", confidence=1.0)],
                        ))
            elif manifest.name.startswith("requirements") and manifest.suffix == ".txt":
                logical_lines: list[str] = []
                pending = ""
                for physical_line in raw.splitlines():
                    # PEP 508 direct URLs may contain #sha256= or #egg= fragments.
                    # In requirements files, an inline comment is separated by whitespace.
                    if physical_line.lstrip().startswith("#"):
                        continue
                    uncommented = re.sub(r"\s+#.*$", "", physical_line).strip()
                    if not uncommented and not pending:
                        continue
                    continued = uncommented.endswith("\\")
                    fragment = uncommented[:-1].rstrip() if continued else uncommented
                    pending = (pending + " " + fragment).strip()
                    if not continued:
                        if pending:
                            logical_lines.append(pending)
                        pending = ""
                if pending:
                    warnings.append(f"Incomplete line continuation in dependency manifest: {manifest.name}")
                for value in logical_lines:
                    # Include directives and pip options require recursive/environmental
                    # interpretation; retain no guessed dependency from those lines.
                    if value and not value.startswith("-"):
                        declarations.append(("python", value, "runtime"))
            elif manifest.name == "package.json":
                data = json.loads(raw)
                for section, kind in (("dependencies", "runtime"),
                                      ("devDependencies", "dev"),
                                      ("optionalDependencies", "optional"),
                                      ("peerDependencies", "peer")):
                    values = data.get(section, {})
                    if isinstance(values, dict):
                        declarations.extend(("npm", f"{name}@{version}", kind)
                                            for name, version in values.items()
                                            if isinstance(version, str))
            elif manifest.name == "package-lock.json":
                data = json.loads(raw)
                packages = data.get("packages", {})
                if not isinstance(packages, dict):
                    raise ValueError("package-lock packages section must be an object")
                locked_packages: dict[str, dict] = {}
                root_package = packages.get("", {})
                if isinstance(root_package, dict):
                    for section, scope in (("dependencies", "runtime"),
                                           ("devDependencies", "dev"),
                                           ("optionalDependencies", "optional"),
                                           ("peerDependencies", "peer")):
                        values = root_package.get(section, {})
                        if isinstance(values, dict):
                            npm_root_dependencies.extend(
                                (name, constraint, scope)
                                for name, constraint in values.items()
                                if isinstance(name, str) and isinstance(constraint, str)
                            )
                for package_path, package in packages.items():
                    if not package_path or not isinstance(package, dict):
                        continue
                    name, version = package.get("name"), package.get("version")
                    if not isinstance(name, str):
                        name = package_path.rsplit("node_modules/", 1)[-1]
                    if not isinstance(version, str):
                        continue
                    package_id = "locked-dependency:" + hashlib.sha256(
                        f"npm|{package_path}|{version}".encode()
                    ).hexdigest()[:20]
                    locked_packages[package_path] = package
                    nodes.append(GraphNode(
                        id=package_id, type="locked_dependency", label=f"{name}@{version}",
                        properties={"ecosystem": "npm", "name": name, "version": version,
                                    "lockfile": manifest.name, "package_path": package_path,
                                    "dev": bool(package.get("dev", False)),
                                    "optional": bool(package.get("optional", False))},
                        provenance=[Provenance(file_path=manifest.relative_to(root).as_posix(),
                                               evidence_type="lockfile_package", confidence=1.0)],
                    ))
                for package_path, package in locked_packages.items():
                    dependencies = package.get("dependencies", {})
                    if not isinstance(dependencies, dict):
                        continue
                    parent_version = package.get("version")
                    parent_name = package.get("name") or package_path.rsplit("node_modules/", 1)[-1]
                    parent_id = "locked-dependency:" + hashlib.sha256(
                        f"npm|{package_path}|{parent_version}".encode()
                    ).hexdigest()[:20]
                    for dependency_name, constraint in dependencies.items():
                        if not isinstance(dependency_name, str):
                            continue
                        candidates = [
                            path for path in locked_packages
                            if path.endswith("node_modules/" + dependency_name)
                            or path == "node_modules/" + dependency_name
                        ]
                        if len(candidates) != 1:
                            continue
                        child_path = candidates[0]
                        child_package = locked_packages[child_path]
                        child_version = child_package.get("version")
                        child_id = "locked-dependency:" + hashlib.sha256(
                            f"npm|{child_path}|{child_version}".encode()
                        ).hexdigest()[:20]
                        relationships.append(GraphRelationship(
                            id="rel:" + hashlib.sha256(f"{parent_id}|{child_id}".encode()).hexdigest()[:24],
                            source_id=parent_id, target_id=child_id, type="lockfile_depends_on",
                            properties={"evidence": manifest.name, "specifier": constraint},
                            provenance=[Provenance(file_path=manifest.relative_to(root).as_posix(),
                                                   evidence_type="lockfile_dependency", confidence=1.0)],
                        ))
            elif manifest.name == "pom.xml":
                import xml.etree.ElementTree as ET
                document = ET.fromstring(raw)
                ns = {"m": "http://maven.apache.org/POM/4.0.0"}
                for dep in document.findall(".//m:dependencies/m:dependency", ns):
                    group = dep.findtext("m:groupId", default="", namespaces=ns)
                    artifact = dep.findtext("m:artifactId", default="", namespaces=ns)
                    version = dep.findtext("m:version", default="", namespaces=ns)
                    scope = dep.findtext("m:scope", default="compile", namespaces=ns)
                    if group and artifact:
                        declarations.append(("maven", f"{group}:{artifact}:{version}", scope))
            else:
                pattern = re.compile(
                    r"""(testImplementation|testRuntimeOnly|implementation|api|compileOnly|runtimeOnly|annotationProcessor)\s*\(?\s*['"]([^:'"]+):([^:'"]+):([^'"]+)['"]"""
                )
                declarations.extend(("maven", f"{g}:{a}:{v}", scope)
                                    for scope, g, a, v in pattern.findall(raw))
            source_id = "manifest:" + hashlib.sha256(
                manifest.relative_to(root).as_posix().encode()
            ).hexdigest()[:20]
            nodes.append(GraphNode(
                id=source_id, type="dependency_manifest", label=manifest.name,
                properties={"path": manifest.relative_to(root).as_posix()},
                provenance=[Provenance(file_path=manifest.relative_to(root).as_posix(),
                                       evidence_type="dependency_manifest", confidence=1.0)],
            ))
            if manifest.name == "package-lock.json":
                for dependency_name, constraint, scope in npm_root_dependencies:
                    child_path = "node_modules/" + dependency_name
                    child_package = locked_packages.get(child_path)
                    if not isinstance(child_package, dict) or not isinstance(child_package.get("version"), str):
                        continue
                    child_id = "locked-dependency:" + hashlib.sha256(
                        f"npm|{child_path}|{child_package['version']}".encode()
                    ).hexdigest()[:20]
                    relationships.append(GraphRelationship(
                        id="rel:" + hashlib.sha256(
                            f"{source_id}|{child_id}|root|{scope}".encode()
                        ).hexdigest()[:24],
                        source_id=source_id, target_id=child_id, type="lockfile_depends_on",
                        properties={"evidence": manifest.name, "specifier": constraint,
                                    "scope": scope, "dependency_origin": "root_manifest"},
                        provenance=[Provenance(
                            file_path=manifest.relative_to(root).as_posix(),
                            evidence_type="lockfile_root_dependency", confidence=1.0
                        )],
                    ))
            for ecosystem, declaration, scope in declarations:
                dep_id = "declared-dependency:" + hashlib.sha256(
                    f"{ecosystem}|{declaration}".encode()
                ).hexdigest()[:20]
                if not any(node.id == dep_id for node in nodes):
                    nodes.append(GraphNode(
                        id=dep_id, type="declared_dependency", label=declaration,
                        properties={"ecosystem": ecosystem, "declaration": declaration,
                                    "scope": scope, "resolved_version": None},
                        provenance=[Provenance(file_path=manifest.relative_to(root).as_posix(),
                                               evidence_type="declared_dependency", confidence=1.0)],
                    ))
                relationships.append(GraphRelationship(
                    id="rel:" + hashlib.sha256(f"{source_id}|{dep_id}|{scope}".encode()).hexdigest()[:24],
                    source_id=source_id, target_id=dep_id, type="declares_dependency",
                    properties={"ecosystem": ecosystem, "scope": scope,
                                "version_evidence": "declared_constraint_only"},
                    provenance=[Provenance(file_path=manifest.relative_to(root).as_posix(),
                                           evidence_type="dependency_manifest", confidence=1.0)],
                ))
        except Exception as exc:
            warnings.append(f"Could not parse dependency manifest {manifest.name}: {exc.__class__.__name__}")
    return nodes, relationships, warnings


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
    import_records: list[tuple[Path, str, int, list[dict[str, str]]]] = []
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
                import_records.extend((path, specifier, line, [])
                                      for specifier, line in _python_imports(content))
            except SyntaxError:
                warnings.append(f"Python AST parsing failed; regex fallback used: {rel}")
                for pattern in IMPORT_PATTERNS[language]:
                    for match in pattern.finditer(content):
                        import_records.append((path, match.group(1), _line_for(content, match.start()), []))
        elif language == "java":
            java_imports, has_errors = _java_imports(content)
            import_records.extend((path, specifier, line, []) for specifier, line in java_imports)
            if has_errors:
                warnings.append(f"Java AST parsing reported syntax errors; partial imports retained: {rel}")
        elif language in {"javascript", "typescript"}:
            js_imports, has_errors = _javascript_typescript_imports(content, language, tsx=path.suffix.lower() == ".tsx")
            import_records.extend((path, specifier, line, bindings) for specifier, line, bindings in js_imports)
            if has_errors:
                warnings.append(f"{language.title()} AST parsing reported syntax errors; partial imports retained: {rel}")
        else:
            for pattern in IMPORT_PATTERNS[language]:
                for match in pattern.finditer(content):
                    import_records.append((path, match.group(1), _line_for(content, match.start()), []))
    for source_path, specifier, line, bindings in import_records:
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
            java_specifier = specifier.removeprefix("static ")
            if java_specifier.endswith(".*"):
                java_specifier = ""
            elif specifier.startswith("static "):
                java_specifier = java_specifier.rsplit(".", 1)[0]
            if java_specifier:
                suffix = java_specifier.replace(".", "/") + ".java"
                target_path = next((p for p in file_ids if relative_paths[p].endswith(suffix)), None)
        target_id = file_ids.get(target_path) if target_path else None
        rel_id = hashlib.sha256(f"{source_id}|{specifier}|{line}".encode()).hexdigest()[:24]
        relationships.append(GraphRelationship(id="rel:" + rel_id, source_id=source_id,
            target_id=target_id or "external:" + graph_id + ":" + hashlib.sha256(specifier.encode()).hexdigest()[:20],
            type="imports" if target_id else "references_external",
            properties={"specifier": specifier, "resolved": bool(target_id),
                        **({"bindings": bindings} if bindings else {})},
            provenance=[Provenance(file_path=relative_paths[source_path], line=line,
                                   evidence_type=("java_ast_import" if source_path.suffix.lower() == ".java" else "javascript_typescript_ast_import" if source_path.suffix.lower() in {".js", ".jsx", ".ts", ".tsx"} else "static_import_pattern"), confidence=(1.0 if source_path.suffix.lower() in {".java", ".js", ".jsx", ".ts", ".tsx"} else 0.85))]))
        if not target_id:
            external_id = "external:" + graph_id + ":" + hashlib.sha256(specifier.encode()).hexdigest()[:20]
            if not any(n.id == external_id for n in nodes):
                nodes.append(GraphNode(id=external_id, type="external_dependency", label=specifier,
                    properties={"specifier": specifier},
                    provenance=[Provenance(file_path=relative_paths[source_path], line=line,
                                           evidence_type="static_import_pattern", confidence=0.85)]))
    manifest_nodes, manifest_relationships, manifest_warnings = _manifest_dependencies(root, graph_id)
    nodes.extend(manifest_nodes)
    relationships.extend(manifest_relationships)
    warnings.extend(manifest_warnings)
    seed_payload = {
        "nodes": [n.model_dump(mode="json") for n in sorted(nodes, key=lambda item: item.id)],
        "relationships": [r.model_dump(mode="json") for r in sorted(relationships, key=lambda item: item.id)],
    }
    seed = json.dumps(seed_payload, sort_keys=True, separators=(",", ":"))
    return GraphSnapshot(graph_id=graph_id, snapshot_id=hashlib.sha256(seed.encode()).hexdigest()[:24],
                         source=str(root), nodes=nodes, relationships=relationships, warnings=warnings)
