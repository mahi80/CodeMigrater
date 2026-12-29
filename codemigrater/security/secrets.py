"""Bounded, deterministic secret-pattern scan. Secret values are never returned."""
from __future__ import annotations
import hashlib
import os
import re
from pathlib import Path
from pydantic import BaseModel

SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", "dist", "build",
             "target", "coverage", ".pytest_cache"}
TEXT_SUFFIXES = {".py", ".java", ".ts", ".tsx", ".js", ".jsx", ".json", ".yaml", ".yml",
                 ".toml", ".ini", ".cfg", ".conf", ".properties", ".env", ".txt", ".sh", ".sql",
                 ".pem", ".key", ".md", ".rst", ".xml"}
PATTERNS = [
    ("SEC-SECRET-AWS", "critical", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("SEC-SECRET-GITHUB", "high", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}\b")),
    ("SEC-SECRET-SLACK", "high", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{20,}\b")),
    ("SEC-PRIVATE-KEY", "critical", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
]

class SecretFinding(BaseModel):
    rule_id: str
    severity: str
    path: str
    line: int
    fingerprint: str
    message: str

class SecretScanResult(BaseModel):
    findings: list[SecretFinding]
    files_scanned: int
    warnings: list[str]


def scan_secrets(root_path: str | Path, *, max_files: int = 10000,
                 max_file_bytes: int = 1_000_000) -> SecretScanResult:
    root = Path(root_path).expanduser().resolve(strict=True)
    if not root.is_dir():
        raise ValueError("Secret scan root must be a directory")
    findings: list[SecretFinding] = []
    warnings: list[str] = []
    scanned = 0
    for current, dirs, names in os.walk(root, followlinks=False):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not (Path(current) / d).is_symlink())
        for name in sorted(names):
            path = Path(current) / name
            if path.is_symlink() or (path.suffix.lower() not in TEXT_SUFFIXES and not name.startswith(".env")):
                continue
            scanned += 1
            if scanned > max_files:
                raise ValueError(f"Secret scan exceeds configured file limit {max_files}")
            try:
                if path.stat().st_size > max_file_bytes:
                    warnings.append(f"Skipped oversized file: {path.relative_to(root).as_posix()}")
                    continue
                text = path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                warnings.append(f"Could not read file: {path.relative_to(root).as_posix()}")
                continue
            relative = path.relative_to(root).as_posix()
            for rule_id, severity, pattern in PATTERNS:
                for match in pattern.finditer(text):
                    line = text.count("\n", 0, match.start()) + 1
                    fingerprint = hashlib.sha256(
                        f"{rule_id}:{relative}:{line}".encode()).hexdigest()[:20]
                    findings.append(SecretFinding(
                        rule_id=rule_id, severity=severity, path=relative, line=line,
                        fingerprint=fingerprint,
                        message="Potential hard-coded credential or private key detected; value redacted.",
                    ))
    return SecretScanResult(findings=findings, files_scanned=scanned, warnings=warnings)
