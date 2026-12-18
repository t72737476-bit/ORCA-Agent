"""Tool bawaan agent. Semua lewat sandbox + kompresi output."""

import difflib
import fnmatch
import re
import subprocess
from pathlib import Path

from .compress import compress_output
from .security import SecurityError, check_command, is_sensitive_file, \
    redact_secrets, resolve_in_project

READ_ONLY_TOOLS = {"read_file", "list_files", "grep", "git_status", "git_diff"}

TOOL_SCHEMAS = [
    {"type": "function", "function": {
        "name": "read_file",
        "description": "Baca isi file di folder proyek",
        "parameters": {"type": "object", "properties": {
            "path": {"type": "string"}}, "required": ["path"]}}},
    {"type": "function", "function": {
        "name": "list_files",
        "description": "Daftar file proyek, pola glob opsional mis. **/*.py",
        "parameters": {"type": "object", "properties": {
            "pattern": {"type": "string"}}}}},
    {"type": "function", "function": {
        "name": "grep",
        "description": "Cari teks/regex di file proyek",
        "parameters": {"type": "object", "properties": {
            "pattern": {"type": "string"},
            "path": {"type": "string"}}, "required": ["pattern"]}}},
    {"type": "function", "function": {
        "name": "write_file",
        "description": "Buat atau timpa file dengan isi lengkap",
        "parameters": {"type": "object", "properties": {
            "path": {"type": "string"}, "content": {"type": "string"}},
            "required": ["path", "content"]}}},
    {"type": "function", "function": {
        "name": "edit_file",
        "description": "Ganti teks lama (harus persis & unik) dengan teks baru",
        "parameters": {"type": "object", "properties": {
            "path": {"type": "string"}, "old_text": {"type": "string"},
            "new_text": {"type": "string"}},
            "required": ["path", "old_text", "new_text"]}}},
    {"type": "function", "function": {
        "name": "run_command",
        "description": "Jalankan perintah shell di folder proyek",
        "parameters": {"type": "object", "properties": {
            "command": {"type": "string"}}, "required": ["command"]}}},
    {"type": "function", "function": {
        "name": "git_status", "description": "Keadaan repo git",
        "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {
        "name": "git_diff", "description": "Diff repo git",
        "parameters": {"type": "object", "properties": {}}}},
]


def tool_label(name: str, args: dict) -> str:
    if name in ("read_file", "write_file", "edit_file"):
        return f"{name}({args.get('path', '')})"
    if name == "grep":
        return f"grep({args.get('pattern', '')!r})"
    if name == "run_command":
        return f"run_command({args.get('command', '')})"
    if name == "list_files":
        return f"list_files({args.get('pattern', '*')})"
    return f"{name}()"


def preview_diff(project: Path, name: str, args: dict) -> str:
    """Diff yang ditunjukkan ke pengguna sebelum izin edit."""
    if name not in ("write_file", "edit_file"):
        return ""
    try:
        path = resolve_in_project(project, args.get("path", ""))
    except SecurityError:
        return ""
    old = path.read_text(encoding="utf-8", errors="ignore") if path.exists() else ""
    if name == "write_file":
        new = args.get("content", "")
    else:
        new = old.replace(args.get("old_text", ""), args.get("new_text", ""), 1)
    diff = difflib.unified_diff(old.splitlines(), new.splitlines(),
                                 fromfile=f"a/{args.get('path')}",
                                 tofile=f"b/{args.get('path')}", lineterm="")
    return "\n".join(list(diff)[:60])


class ToolRunner:
    def __init__(self, project: Path, checkpoint):
        self.project = project.resolve()
        self.checkpoint = checkpoint

    def needs_permission(self, name: str, args: dict) -> bool:
        if name in READ_ONLY_TOOLS:
            return False
        if name == "run_command":
            return check_command(args.get("command", "")) != "allow"
        return True

    def run(self, name: str, args: dict) -> str:
        try:
            result = getattr(self, f"tool_{name}")(args)
        except SecurityError as e:
            result = f"DITOLAK KEAMANAN: {e}"
        except Exception as e:  # tool tidak boleh menjatuhkan agent
            result = f"ERROR {name}: {e}"
        return redact_secrets(compress_output(str(result)))

    # ---------------------------------------------------------- baca
    def tool_read_file(self, args):
        path = resolve_in_project(self.project, args["path"])
        if is_sensitive_file(path):
            return "File sensitif, isi tidak dikirim ke model."
        if not path.exists():
            return f"File tidak ditemukan: {args['path']}"
        text = path.read_text(encoding="utf-8", errors="ignore")
        numbered = [f"{i+1:4}  {line}" for i, line in enumerate(text.splitlines())]
        return "\n".join(numbered) or "(file kosong)"

    def tool_list_files(self, args):
        pattern = args.get("pattern") or "**/*"
        skip = {".git", "node_modules", "__pycache__", ".venv"}
        found = []
        for path in sorted(self.project.rglob("*")):
            if any(p in skip for p in path.parts):
                continue
            if path.is_file():
                rel = str(path.relative_to(self.project))
                if fnmatch.fnmatch(rel, pattern) or pattern in ("*", "**/*"):
                    found.append(rel)
            if len(found) >= 300:
                break
        return "\n".join(found) or "(tidak ada file cocok)"

    def tool_grep(self, args):
        pattern = re.compile(args["pattern"])
        base = resolve_in_project(self.project, args.get("path") or ".")
        files = [base] if base.is_file() else [
            p for p in sorted(base.rglob("*")) if p.is_file()
            and ".git" not in p.parts and p.stat().st_size < 512_000]
        hits = []
        for path in files:
            if is_sensitive_file(path):
                continue
            try:
                lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
            except OSError:
                continue
            for i, line in enumerate(lines, 1):
                if pattern.search(line):
                    rel = path.relative_to(self.project)
                    hits.append(f"{rel}:{i}: {line.strip()[:160]}")
                if len(hits) >= 80:
                    return "\n".join(hits)
        return "\n".join(hits) or "(tidak ada hasil)"

    # ---------------------------------------------------------- tulis
    def tool_write_file(self, args):
        path = resolve_in_project(self.project, args["path"])
        self.checkpoint.snapshot(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(args.get("content", ""), encoding="utf-8")
        return f"File ditulis: {args['path']} ({len(args.get('content',''))} karakter)"

    def tool_edit_file(self, args):
        path = resolve_in_project(self.project, args["path"])
        if not path.exists():
            return f"File tidak ditemukan: {args['path']}"
        text = path.read_text(encoding="utf-8", errors="ignore")
        old = args.get("old_text", "")
        if text.count(old) == 0:
            return "old_text tidak ditemukan persis di file. Baca file dulu."
        if text.count(old) > 1:
            return "old_text muncul lebih dari sekali, buat lebih spesifik."
        self.checkpoint.snapshot(path)
        path.write_text(text.replace(old, args.get("new_text", ""), 1),
                        encoding="utf-8")
        return f"File diedit: {args['path']}"

    # ---------------------------------------------------------- shell/git
    def _shell(self, command, timeout=120):
        proc = subprocess.run(command, shell=True, cwd=self.project,
                              capture_output=True, text=True, timeout=timeout)
        out = proc.stdout + (("\n[stderr]\n" + proc.stderr) if proc.stderr else "")
        return f"[exit {proc.returncode}]\n{out}".strip()

    def tool_run_command(self, args):
        command = args.get("command", "")
        if check_command(command) == "deny":
            return f"DITOLAK KEAMANAN: perintah terlarang: {command}"
        return self._shell(command)

    def tool_git_status(self, args):
        return self._shell("git status --short --branch", timeout=30)

    def tool_git_diff(self, args):
        return self._shell("git diff", timeout=30)
