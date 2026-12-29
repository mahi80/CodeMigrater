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

def test_python_ast_imports_ignore_comments_and_string_literals(tmp_path):
    (tmp_path / "main.py").write_text(
        "# import fake_dependency\n"
        "example = 'import also_fake'\n"
        "import json as js, pathlib\n"
        "from .service import run as execute\n",
        encoding="utf-8",
    )
    (tmp_path / "service.py").write_text("def run(): pass\n", encoding="utf-8")
    graph = scan_repository(tmp_path)
    specifiers = {
        relationship.properties["specifier"]
        for relationship in graph.relationships
    }
    assert "json" in specifiers
    assert "pathlib" in specifiers
    assert ".service" in specifiers
    assert "fake_dependency" not in specifiers
    assert "also_fake" not in specifiers


def test_python_ast_syntax_error_uses_explicit_regex_fallback(tmp_path):
    (tmp_path / "broken.py").write_text(
        "def broken(:\nimport json\n", encoding="utf-8"
    )
    graph = scan_repository(tmp_path)
    assert any("Python AST parsing failed; regex fallback used" in warning
               for warning in graph.warnings)
    assert any(relationship.properties.get("specifier") == "json"
               for relationship in graph.relationships)

def test_python_relative_from_import_without_module_resolves_alias(tmp_path):
    (tmp_path / "main.py").write_text("from . import service\n", encoding="utf-8")
    (tmp_path / "service.py").write_text("VALUE = 1\n", encoding="utf-8")
    graph = scan_repository(tmp_path)
    edge = next(r for r in graph.relationships if r.type == "imports")
    assert edge.properties["specifier"] == ".service"

def test_dependency_manifests_create_declared_dependency_evidence(tmp_path):
    import json

    (tmp_path / "pyproject.toml").write_text(
        '[project]\nname = "sample"\ndependencies = ["fastapi>=0.115", "pydantic>=2"]\n'
        '[project.optional-dependencies]\ntest = ["pytest>=8"]\n',
        encoding="utf-8",
    )
    (tmp_path / "package.json").write_text(json.dumps({
        "dependencies": {"react": "^19.0.0"},
        "devDependencies": {"vitest": "^3.0.0"},
    }), encoding="utf-8")
    graph = scan_repository(tmp_path)
    deps = [node for node in graph.nodes if node.type == "declared_dependency"]
    labels = {node.label for node in deps}
    assert "fastapi>=0.115" in labels
    assert "pydantic>=2" in labels
    assert "pytest>=8" in labels
    assert "react@^19.0.0" in labels
    assert "vitest@^3.0.0" in labels
    assert all(node.properties.get("resolved_version") is None for node in deps)
    assert any(rel.type == "declares_dependency" for rel in graph.relationships)


def test_dependency_manifest_parser_reports_invalid_manifest(tmp_path):
    (tmp_path / "pyproject.toml").write_text("[project\ninvalid", encoding="utf-8")
    graph = scan_repository(tmp_path)
    assert any("Could not parse dependency manifest pyproject.toml" in warning
               for warning in graph.warnings)


def test_maven_dependency_manifest_is_read_without_build_execution(tmp_path):
    (tmp_path / "pom.xml").write_text(
        "<project xmlns='http://maven.apache.org/POM/4.0.0'>"
        "<dependencies><dependency><groupId>org.example</groupId>"
        "<artifactId>sample</artifactId><version>1.2.3</version>"
        "<scope>test</scope></dependency></dependencies></project>",
        encoding="utf-8",
    )
    graph = scan_repository(tmp_path)
    dependency = next(node for node in graph.nodes
                      if node.type == "declared_dependency")
    assert dependency.label == "org.example:sample:1.2.3"
    assert dependency.properties["scope"] == "test"

def test_requirements_variants_and_gradle_declarations_are_discovered(tmp_path):
    (tmp_path / "requirements-dev.txt").write_text(
        "pytest>=8\nruff>=0.5\n", encoding="utf-8"
    )
    (tmp_path / "build.gradle").write_text(
        "dependencies { implementation 'org.example:core:1.2.3' "
        "testImplementation 'org.example:testkit:2.0.0' }",
        encoding="utf-8",
    )
    graph = scan_repository(tmp_path)
    labels = {node.label for node in graph.nodes if node.type == "declared_dependency"}
    assert "pytest>=8" in labels
    assert "ruff>=0.5" in labels
    assert "org.example:core:1.2.3" in labels
    assert "org.example:testkit:2.0.0" in labels

    testkit = next(node for node in graph.nodes
                   if node.label == "org.example:testkit:2.0.0")
    assert testkit.properties["scope"] == "testImplementation"

def test_uv_lock_records_locked_packages_and_dependency_edges(tmp_path):
    (tmp_path / "uv.lock").write_text(
        'version = 1\n'
        '[[package]]\nname = "alpha"\nversion = "1.2.0"\n'
        'dependencies = [{ name = "beta", specifier = ">=2" }]\n'
        '[[package]]\nname = "beta"\nversion = "2.1.0"\n',
        encoding="utf-8",
    )
    graph = scan_repository(tmp_path)
    locked = {node.label for node in graph.nodes if node.type == "locked_dependency"}
    assert locked == {"alpha==1.2.0", "beta==2.1.0"}
    edge = next(rel for rel in graph.relationships if rel.type == "lockfile_depends_on")
    assert edge.properties["specifier"] == ">=2"
    assert edge.provenance[0].evidence_type == "lockfile_dependency"


def test_poetry_lock_records_locked_packages_and_declared_edges(tmp_path):
    (tmp_path / "poetry.lock").write_text(
        '[[package]]\nname = "sample"\nversion = "3.4.5"\n'
        '[package.dependencies]\nrequests = "^2.31"\n'
        '[[package]]\nname = "requests"\nversion = "2.31.0"\n',
        encoding="utf-8",
    )
    graph = scan_repository(tmp_path)
    locked = {node.label for node in graph.nodes if node.type == "locked_dependency"}
    assert locked == {"sample==3.4.5", "requests==2.31.0"}
    edge = next(rel for rel in graph.relationships if rel.type == "lockfile_depends_on")
    assert edge.properties["specifier"] == "^2.31"
    assert edge.provenance[0].evidence_type == "lockfile_dependency"


def test_malformed_python_lockfile_is_reported(tmp_path):
    (tmp_path / "uv.lock").write_text("not = [valid", encoding="utf-8")
    graph = scan_repository(tmp_path)
    assert any("Could not parse dependency manifest uv.lock" in warning
               for warning in graph.warnings)

def test_npm_package_lock_records_locked_packages_and_dependency_edges(tmp_path):
    import json

    (tmp_path / "package-lock.json").write_text(json.dumps({
        "name": "fixture", "lockfileVersion": 3,
        "packages": {
            "": {"name": "fixture", "dependencies": {"alpha": "^1.0.0"}},
            "node_modules/alpha": {"version": "1.2.0",
                                   "dependencies": {"beta": "^2.0.0"}},
            "node_modules/beta": {"version": "2.1.0"},
        },
    }), encoding="utf-8")
    graph = scan_repository(tmp_path)
    locked = {node.label for node in graph.nodes if node.type == "locked_dependency"}
    assert locked == {"alpha@1.2.0", "beta@2.1.0"}
    edges = [rel for rel in graph.relationships if rel.type == "lockfile_depends_on"]
    transitive_edge = next(rel for rel in edges if rel.properties.get("dependency_origin") is None)
    root_edge = next(rel for rel in edges if rel.properties.get("dependency_origin") == "root_manifest")
    assert transitive_edge.properties["specifier"] == "^2.0.0"
    assert transitive_edge.provenance[0].evidence_type == "lockfile_dependency"
    assert root_edge.properties["specifier"] == "^1.0.0"
    assert root_edge.properties["scope"] == "runtime"
    assert root_edge.provenance[0].evidence_type == "lockfile_root_dependency"


def test_malformed_npm_package_lock_is_reported(tmp_path):
    (tmp_path / "package-lock.json").write_text('{"packages": []}', encoding="utf-8")
    graph = scan_repository(tmp_path)
    assert any("Could not parse dependency manifest package-lock.json" in warning
               for warning in graph.warnings)



def test_npm_package_lock_v2_links_root_dev_dependency_to_top_level_package(tmp_path):
    import json

    (tmp_path / "package-lock.json").write_text(json.dumps({
        "name": "fixture", "lockfileVersion": 2,
        "packages": {
            "": {"name": "fixture", "devDependencies": {"vitest": "^3.0.0"}},
            "node_modules/vitest": {"version": "3.1.0", "dev": True},
        },
        "dependencies": {"vitest": {"version": "3.1.0", "dev": True}},
    }), encoding="utf-8")
    graph = scan_repository(tmp_path)
    locked = next(node for node in graph.nodes
                  if node.type == "locked_dependency" and node.properties["name"] == "vitest")
    edge = next(rel for rel in graph.relationships
                if rel.type == "lockfile_depends_on"
                and rel.properties.get("dependency_origin") == "root_manifest")
    assert edge.target_id == locked.id
    assert edge.properties["specifier"] == "^3.0.0"
    assert edge.properties["scope"] == "dev"


def test_requirements_parser_preserves_url_fragments_and_joins_continuations(tmp_path):
    (tmp_path / "requirements.txt").write_text(
        "# ignored comment\n"
        "package-a>=1.2 \\\n"
        "    ,<2.0  # bounded release\n"
        "package-b @ https://example.invalid/pkg.whl#sha256=abcdef123456\n"
        "package-c==3.0    # ordinary inline comment\n"
        "-r other-requirements.txt\n"
        "--extra-index-url https://packages.example.invalid/simple\n",
        encoding="utf-8",
    )
    graph = scan_repository(tmp_path)
    labels = {node.label for node in graph.nodes if node.type == "declared_dependency"}
    assert "package-a>=1.2 ,<2.0" in labels
    assert "package-b @ https://example.invalid/pkg.whl#sha256=abcdef123456" in labels
    assert "package-c==3.0" in labels
    assert not any(label.startswith(("#", "-r", "--")) for label in labels)


def test_requirements_parser_warns_on_unfinished_continuation(tmp_path):
    (tmp_path / "requirements-dev.txt").write_text("package-a>=1.0 \\\n", encoding="utf-8")
    graph = scan_repository(tmp_path)
    assert any("Incomplete line continuation" in warning for warning in graph.warnings)


def test_java_ast_imports_ignore_comments_strings_and_preserve_static_imports(tmp_path):
    package_dir = tmp_path / "com" / "acme"
    package_dir.mkdir(parents=True)
    (package_dir / "Helper.java").write_text(
        "package com.acme;\npublic class Helper {}\n", encoding="utf-8"
    )
    (package_dir / "Main.java").write_text(
        "// import fake.comment.Dependency;\n"
        "package com.acme;\n"
        "import com.acme.Helper;\n"
        "import java.util.*;\n"
        "import static java.util.Collections.emptyList;\n"
        "class Main { String example = \"import fake.string.Dependency;\"; }\n",
        encoding="utf-8",
    )
    graph = scan_repository(tmp_path)
    edges = [rel for rel in graph.relationships
             if rel.provenance[0].file_path == "com/acme/Main.java"]
    specifiers = {rel.properties["specifier"] for rel in edges}
    assert "com.acme.Helper" in specifiers
    assert "java.util.*" in specifiers
    assert "static java.util.Collections.emptyList" in specifiers
    assert "fake.comment.Dependency" not in specifiers
    assert "fake.string.Dependency" not in specifiers
    local = next(rel for rel in edges if rel.properties["specifier"] == "com.acme.Helper")
    assert local.type == "imports"
    assert local.provenance[0].line == 3
    assert local.provenance[0].evidence_type == "java_ast_import"
    assert local.provenance[0].confidence == 1.0


def test_java_ast_reports_syntax_errors_and_retains_valid_imports(tmp_path):
    (tmp_path / "Main.java").write_text(
        "import java.util.List;\nclass Main { void broken( { }\n",
        encoding="utf-8",
    )
    graph = scan_repository(tmp_path)
    assert any(rel.properties.get("specifier") == "java.util.List"
               for rel in graph.relationships)
    assert any("Java AST parsing reported syntax errors; partial imports retained"
               in warning for warning in graph.warnings)


def test_javascript_ast_imports_static_reexports_dynamic_and_require(tmp_path):
    (tmp_path / "helper.js").write_text("export const value = 1;\n", encoding="utf-8")
    (tmp_path / "main.js").write_text(
        "// import 'fake-comment';\n"
        "import value from './helper.js';\n"
        "export { value as renamed } from './helper.js';\n"
        "const lazy = import('./lazy.js');\n"
        "const lib = require('node:fs');\n"
        "const text = \"import fake-string from 'bad';\";\n",
        encoding="utf-8",
    )
    graph = scan_repository(tmp_path)
    edges = [rel for rel in graph.relationships
             if rel.provenance[0].file_path == "main.js"]
    specifiers = {rel.properties["specifier"] for rel in edges}
    assert "./helper.js" in specifiers
    assert "./lazy.js" in specifiers
    assert "node:fs" in specifiers
    assert "fake-comment" not in specifiers
    assert "bad" not in specifiers
    assert sum(rel.properties["specifier"] == "./helper.js" for rel in edges) == 2
    assert all(rel.provenance[0].evidence_type == "javascript_typescript_ast_import"
               for rel in edges)
    helper_edges = [rel for rel in edges if rel.properties["specifier"] == "./helper.js"]
    binding_records = [binding for edge in helper_edges
                       for binding in edge.properties.get("bindings", [])]
    assert {"kind": "default_import", "imported": "default", "local": "value"} in binding_records
    assert {"kind": "export_specifier", "imported": "value", "local": "renamed"} in binding_records


def test_typescript_and_tsx_ast_imports_include_reexports_and_jsx(tmp_path):
    (tmp_path / "types.ts").write_text("export type Item = { id: string };\n", encoding="utf-8")
    (tmp_path / "component.tsx").write_text(
        "import type { Item } from './types';\n"
        "export { Item } from './types';\n"
        "export const View = () => <div data-id=\"x\" />;\n",
        encoding="utf-8",
    )
    graph = scan_repository(tmp_path)
    edges = [rel for rel in graph.relationships
             if rel.provenance[0].file_path == "component.tsx"]
    assert [rel.properties["specifier"] for rel in edges] == ["./types", "./types"]
    assert all(rel.provenance[0].evidence_type == "javascript_typescript_ast_import"
               for rel in edges)
    assert not any("Typescript AST parsing reported syntax errors" in warning
                   for warning in graph.warnings)


def test_typescript_ast_reports_malformed_source_but_keeps_import(tmp_path):
    (tmp_path / "broken.ts").write_text(
        "import { value } from './module';\nconst broken: = ;\n",
        encoding="utf-8",
    )
    graph = scan_repository(tmp_path)
    assert any(rel.properties.get("specifier") == "./module"
               for rel in graph.relationships)
    assert any("Typescript AST parsing reported syntax errors; partial imports retained"
               in warning for warning in graph.warnings)
