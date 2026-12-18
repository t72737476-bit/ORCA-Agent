"""Konteks proyek: repo map, lampiran file, instruksi proyek."""

import re
from pathlib import Path

from .compress import compress_output, est_tokens
from .security import is_sensitive_file

SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv",
             "build", "dist", ".gradle", "target", ".idea"}
CODE_EXT = {".py", ".js", ".ts", ".tsx", ".jsx", ".kt", ".java", ".c",
            ".h", ".cpp", ".rs", ".go", ".sh", ".html", ".css", ".md",
            ".json", ".toml", ".yaml", ".yml", ".xml", ".gradle"}

SIG_PATTERNS = [
    re.compile(r"^\s*(?:async\s+)?def\s+\w+\s*\(.*\)\s*(?:->.*)?:"),
    re.compile(r"^\s*class\s+\w+.*:"),
    re.compile(r"^\s*(?:export\s+)?(?:async\s+)?function\s+\w+\s*\("),
    re.compile(r"^\s*(?:fun|class|object|interface)\s+\w+"),
    re.compile(r"^\s*(?:public|private|protected)\s+[\w<>\[\]]+\s+\w+\s*\("),
]


def iter_project_files(project: Path, limit: int = 400):
    count = 0
    for path in sorted(project.rglob("*")):
        if count >= limit:
            break
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        if path.is_file() and path.suffix in CODE_EXT:
            count += 1
            yield path


def repo_map(project: Path, max_chars: int = 5000) -> str:
    lines = []
    for path in iter_project_files(project):
        rel = path.relative_to(project)
        sigs = []
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        for line in text.splitlines():
            if any(p.match(line) for p in SIG_PATTERNS):
                sigs.append(line.strip()[:100])
            if len(sigs) >= 8:
                break
        lines.append(str(rel) + (": " + "; ".join(sigs) if sigs else ""))
    result = "\n".join(lines) or "(folder proyek kosong)"
    return compress_output(result, max_chars=max_chars)


def project_instructions(project: Path) -> str:
    for name in ("ORCA.md", "AGENTS.md", "CLAUDE.md"):
        f = project / name
        if f.exists():
            try:
                return f.read_text(encoding="utf-8", errors="ignore")[:6000]
            except OSError:
                pass
    return ""


def attachment_text(project: Path, files) -> str:
    parts = []
    for rel in files:
        path = project / rel
        if is_sensitive_file(path):
            parts.append(f"### {rel}\n(file sensitif, isi tidak dikirim)")
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError as e:
            parts.append(f"### {rel}\n(tidak terbaca: {e})")
            continue
        parts.append(f"### {rel}\n```\n{compress_output(text, 8000)}\n```")
    return "\n\n".join(parts)


def context_tokens(project: Path, files) -> int:
    total = est_tokens(repo_map(project))
    for rel in files:
        try:
            total += est_tokens((project / rel).read_text(
                encoding="utf-8", errors="ignore"))
        except OSError:
            pass
    return total
