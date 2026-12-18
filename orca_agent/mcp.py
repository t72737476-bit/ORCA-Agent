"""MCP bawaan Orca: server disediakan Orca, pengguna tidak menambah
server sendiri. Paket ringan aktif bawaan; paket lengkap opsional,
dinyalakan lewat /mcp atau @nama di chat.

Semua berjalan di dalam proses Orca (Python standard library),
tanpa npx dan tanpa install tambahan, ringan untuk Termux.
GitHub: token klasik pengguna, disimpan hanya di HP (0600),
tidak pernah dikirim ke model; setiap tindakan GitHub meminta
izin pengguna dengan niatnya.
"""

import base64
import html
import json
import os
import re
import sqlite3
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from .compress import compress_output
from .config import config_path, data_dir
from .security import redact_secrets, resolve_in_project

# nama -> (deskripsi, paket)  paket: "ringan" aktif bawaan,
# "lengkap" opsional
MCP_SERVERS = {
    "fetch": ("buka URL, baca isinya sebagai teks", "ringan"),
    "search": ("cari di internet", "ringan"),
    "memory": ("ingat hal penting antar sesi (lokal)", "ringan"),
    "time": ("tanggal/jam akurat", "ringan"),
    "docs": ("dokumentasi library terbaru", "lengkap"),
    "sqlite": ("query database .db proyek (read-only)", "lengkap"),
    "thinking": ("berpikir bertahap untuk masalah rumit", "lengkap"),
    "github": ("repo, issue, workflow GitHub (izin per tindakan)",
               "lengkap"),
}

DEFAULT_MCP = {n for n, (_, p) in MCP_SERVERS.items() if p == "ringan"}

GITHUB_TOKEN_URL = ("https://github.com/settings/tokens/new"
                    "?scopes=repo,workflow,delete_repo"
                    "&description=Orca%20Agent%20MCP")


def _state_path() -> Path:
    return config_path().parent / "mcp.json"


def _secrets_path() -> Path:
    return config_path().parent / "secrets.json"


def load_mcp_state() -> set:
    path = _state_path()
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return {n for n in data.get("enabled", []) if n in MCP_SERVERS}
        except (ValueError, OSError):
            pass
    return set(DEFAULT_MCP)


def save_mcp_state(enabled: set):
    path = _state_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"enabled": sorted(enabled)}, indent=2),
                    encoding="utf-8")


def load_secrets() -> dict:
    path = _secrets_path()
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return {}


def save_secrets(secrets: dict):
    path = _secrets_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(secrets, indent=2), encoding="utf-8")
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def github_user() -> str:
    return load_secrets().get("github_user", "")


def _schema(name, desc, props, required=()):
    return {"type": "function", "function": {
        "name": name, "description": desc,
        "parameters": {"type": "object", "properties": props,
                       "required": list(required)}}}


_STR = {"type": "string"}
_INT = {"type": "integer"}

TOOL_SCHEMAS_BY_SERVER = {
    "fetch": [_schema("mcp__fetch__fetch_url",
                      "Buka URL dan baca isinya sebagai teks bersih",
                      {"url": _STR}, ["url"])],
    "search": [_schema("mcp__search__web_search",
                       "Cari di internet, hasil judul+URL+cuplikan",
                       {"query": _STR}, ["query"])],
    "memory": [
        _schema("mcp__memory__memory_save",
                "Simpan ingatan penting antar sesi",
                {"key": _STR, "value": _STR}, ["key", "value"]),
        _schema("mcp__memory__memory_search",
                "Cari ingatan yang pernah disimpan",
                {"query": _STR}, ["query"]),
    ],
    "time": [_schema("mcp__time__time_now",
                     "Tanggal dan jam sekarang", {})],
    "docs": [_schema("mcp__docs__docs_search",
                     "Cari dokumentasi resmi library/framework",
                     {"library": _STR, "query": _STR},
                     ["library", "query"])],
    "sqlite": [_schema("mcp__sqlite__sqlite_query",
                       "Query SELECT ke file .db di proyek (read-only)",
                       {"db_path": _STR, "sql": _STR},
                       ["db_path", "sql"])],
    "thinking": [_schema("mcp__thinking__think",
                         "Catat satu langkah berpikir bertahap",
                         {"thought": _STR, "step": _INT}, ["thought"])],
    "github": [
        _schema("mcp__github__list_repos",
                "Daftar repo milik pengguna GitHub", {}),
        _schema("mcp__github__read_file",
                "Baca file dari repo GitHub",
                {"repo": _STR, "path": _STR}, ["repo", "path"]),
        _schema("mcp__github__write_file",
                "Tulis/timpa file di repo GitHub (termasuk workflow)",
                {"repo": _STR, "path": _STR, "content": _STR,
                 "message": _STR}, ["repo", "path", "content"]),
        _schema("mcp__github__list_issues",
                "Daftar issue repo GitHub", {"repo": _STR}, ["repo"]),
        _schema("mcp__github__create_issue",
                "Buat issue di repo GitHub",
                {"repo": _STR, "title": _STR, "body": _STR},
                ["repo", "title"]),
        _schema("mcp__github__workflow_runs",
                "Lihat run GitHub Actions terakhir",
                {"repo": _STR}, ["repo"]),
        _schema("mcp__github__delete_repo",
                "HAPUS repo GitHub (tidak bisa dibatalkan)",
                {"repo": _STR}, ["repo"]),
    ],
}

READ_ONLY_MCP = {
    "mcp__fetch__fetch_url", "mcp__search__web_search",
    "mcp__memory__memory_search", "mcp__time__time_now",
    "mcp__docs__docs_search", "mcp__sqlite__sqlite_query",
    "mcp__thinking__think",
    "mcp__github__list_repos", "mcp__github__read_file",
    "mcp__github__list_issues", "mcp__github__workflow_runs",
}


def server_of(tool_name: str) -> str:
    parts = tool_name.split("__")
    return parts[1] if len(parts) > 2 and parts[0] == "mcp" else ""


def schemas_for(enabled: set, mode: str):
    out = []
    for server in sorted(enabled):
        for schema in TOOL_SCHEMAS_BY_SERVER.get(server, []):
            if mode == "plan" and \
                    schema["function"]["name"] not in READ_ONLY_MCP:
                continue
            out.append(schema)
    return out


def intent(tool_name: str, args: dict) -> str:
    """Niat tindakan dalam bahasa manusia, untuk prompt izin."""
    repo = args.get("repo", "")
    table = {
        "mcp__github__list_repos": "melihat daftar repo GitHub-mu",
        "mcp__github__read_file":
            f"membaca file {args.get('path','')} di repo {repo}",
        "mcp__github__write_file":
            f"menulis file {args.get('path','')} di repo {repo} "
            f"(commit: {args.get('message') or 'Update dari Orca Agent'})",
        "mcp__github__list_issues": f"melihat issue repo {repo}",
        "mcp__github__create_issue":
            f"membuat issue '{args.get('title','')}' di repo {repo}",
        "mcp__github__workflow_runs":
            f"melihat hasil GitHub Actions repo {repo}",
        "mcp__github__delete_repo":
            f"MENGHAPUS repo {repo} — tidak bisa dibatalkan",
    }
    return table.get(tool_name, tool_name)


def risk(tool_name: str) -> str:
    if tool_name == "mcp__github__delete_repo":
        return "MERUSAK: repo hilang permanen"
    if tool_name in READ_ONLY_MCP:
        return "hanya membaca, tidak mengubah apa pun"
    return "mengubah data di GitHub"


class MCPTools:
    def __init__(self, project: Path):
        self.project = Path(project).resolve()

    def needs_permission(self, tool_name: str) -> bool:
        # Semua tindakan GitHub wajib izin per tindakan (keputusan
        # pengguna), termasuk membaca.
        return server_of(tool_name) == "github"

    def run(self, tool_name: str, args: dict) -> str:
        try:
            method = getattr(self, "tool_" + tool_name.replace("__", "_"))
            result = method(args)
        except Exception as e:
            result = f"ERROR {tool_name}: {e}"
        return redact_secrets(compress_output(str(result)))

    # ---------------------------------------------------------- ringan
    def _http_get(self, url, headers=None, timeout=25):
        req = urllib.request.Request(
            url, headers={"User-Agent": "Orca-Agent/1.1",
                          **(headers or {})})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.read().decode("utf-8", errors="ignore")

    def tool_mcp_fetch_fetch_url(self, args):
        url = args.get("url", "")
        if not url.startswith(("http://", "https://")):
            return "URL harus http/https."
        raw = self._http_get(url)
        text = re.sub(r"(?is)<(script|style|nav|footer).*?</\1>", " ", raw)
        text = re.sub(r"(?s)<[^>]+>", "\n", text)
        text = html.unescape(text)
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        return "\n".join(lines)[:12000] or "(halaman kosong)"

    def _ddg_search(self, query):
        url = ("https://html.duckduckgo.com/html/?q="
               + urllib.parse.quote(query))
        raw = self._http_get(url)
        results = []
        for m in re.finditer(
                r'class="result__a" href="([^"]+)"[^>]*>(.*?)</a>'
                r'(?:.*?class="result__snippet"[^>]*>(.*?)</a>)?',
                raw, re.S):
            href, title, snippet = m.groups()
            if "uddg=" in href:
                href = urllib.parse.unquote(
                    href.split("uddg=", 1)[1].split("&")[0])
            clean = lambda s: html.unescape(
                re.sub(r"<[^>]+>", "", s or "")).strip()
            results.append(f"- {clean(title)}\n  {href}\n"
                           f"  {clean(snippet)[:200]}")
            if len(results) >= 8:
                break
        return "\n".join(results) or "(tidak ada hasil)"

    def tool_mcp_search_web_search(self, args):
        return self._ddg_search(args.get("query", ""))

    def _memory_path(self):
        return data_dir() / "memory.json"

    def _load_memory(self):
        path = self._memory_path()
        if path.exists():
            try:
                return json.loads(path.read_text(encoding="utf-8"))
            except (ValueError, OSError):
                pass
        return {}

    def tool_mcp_memory_memory_save(self, args):
        mem = self._load_memory()
        mem[args.get("key", "")] = args.get("value", "")
        path = self._memory_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(mem, indent=2, ensure_ascii=False),
                        encoding="utf-8")
        return f"Diingat: {args.get('key','')}"

    def tool_mcp_memory_memory_search(self, args):
        query = (args.get("query") or "").lower()
        mem = self._load_memory()
        hits = [f"- {k}: {v}" for k, v in mem.items()
                if not query or query in k.lower() or query in v.lower()]
        return "\n".join(hits) or "(belum ada ingatan cocok)"

    def tool_mcp_time_time_now(self, args):
        now = datetime.now().astimezone()
        return (now.strftime("%A, %d %B %Y %H:%M:%S ")
                + str(now.tzinfo)
                + f" (UTC {datetime.now(timezone.utc):%H:%M})")

    # ---------------------------------------------------------- lengkap
    def tool_mcp_docs_docs_search(self, args):
        query = (f"{args.get('library','')} documentation "
                 f"{args.get('query','')}")
        return self._ddg_search(query)

    def tool_mcp_sqlite_sqlite_query(self, args):
        sql = (args.get("sql") or "").strip()
        if not re.match(r"(?is)^(select|pragma|explain)\b", sql):
            return "DITOLAK: sqlite MCP read-only, hanya SELECT/PRAGMA."
        if ";" in sql.rstrip(";"):
            return "DITOLAK: satu query saja."
        path = resolve_in_project(self.project, args.get("db_path", ""))
        if not path.exists():
            return f"Database tidak ditemukan: {args.get('db_path')}"
        conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        try:
            rows = conn.execute(sql).fetchmany(50)
            cols = [d[0] for d in conn.execute(sql).description or []]
        finally:
            conn.close()
        lines = [" | ".join(cols)] if cols else []
        lines += [" | ".join(str(c) for c in row) for row in rows]
        return "\n".join(lines) or "(tidak ada baris)"

    def tool_mcp_thinking_think(self, args):
        step = args.get("step") or "?"
        return f"Langkah {step} dicatat. Lanjutkan berpikir atau bertindak."

    # ---------------------------------------------------------- github
    def _github(self, method, path, payload=None):
        token = load_secrets().get("github_token", "")
        if not token:
            return None, ("GitHub belum terhubung. Pengguna perlu "
                          "/mcp lalu hubungkan GitHub dulu.")
        base = os.environ.get("ORCA_GITHUB_API",
                              "https://api.github.com")
        data = json.dumps(payload).encode() if payload is not None else None
        req = urllib.request.Request(
            base + path, data=data, method=method,
            headers={"Authorization": f"Bearer {token}",
                     "Accept": "application/vnd.github+json",
                     "User-Agent": "Orca-Agent/1.1",
                     "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=25) as resp:
                body = resp.read().decode("utf-8", errors="ignore")
                return (json.loads(body) if body else {}), None
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", errors="ignore")[:300]
            return None, f"GitHub HTTP {e.code}: {detail}"

    def tool_mcp_github_list_repos(self, args):
        data, err = self._github("GET", "/user/repos?per_page=50&sort=updated")
        if err:
            return err
        return "\n".join(
            f"- {r['full_name']} ({'privat' if r.get('private') else 'publik'})"
            for r in data) or "(tidak ada repo)"

    def tool_mcp_github_read_file(self, args):
        repo, path = args.get("repo", ""), args.get("path", "")
        data, err = self._github("GET", f"/repos/{repo}/contents/{path}")
        if err:
            return err
        if isinstance(data, list):
            return "\n".join(f"- {item['path']}" for item in data)
        content = base64.b64decode(data.get("content", "")).decode(
            "utf-8", errors="ignore")
        return content[:15000]

    def tool_mcp_github_write_file(self, args):
        repo, path = args.get("repo", ""), args.get("path", "")
        existing, _ = self._github("GET", f"/repos/{repo}/contents/{path}")
        payload = {
            "message": args.get("message") or "Update dari Orca Agent",
            "content": base64.b64encode(
                (args.get("content") or "").encode()).decode(),
        }
        if isinstance(existing, dict) and existing.get("sha"):
            payload["sha"] = existing["sha"]
        data, err = self._github(
            "PUT", f"/repos/{repo}/contents/{path}", payload)
        if err:
            return err
        return f"File {path} ditulis ke {repo}."

    def tool_mcp_github_list_issues(self, args):
        data, err = self._github(
            "GET", f"/repos/{args.get('repo','')}/issues?per_page=20")
        if err:
            return err
        return "\n".join(f"- #{i['number']} {i['title']} [{i['state']}]"
                         for i in data) or "(tidak ada issue)"

    def tool_mcp_github_create_issue(self, args):
        data, err = self._github(
            "POST", f"/repos/{args.get('repo','')}/issues",
            {"title": args.get("title", ""), "body": args.get("body", "")})
        if err:
            return err
        return f"Issue #{data.get('number')} dibuat: {data.get('html_url','')}"

    def tool_mcp_github_workflow_runs(self, args):
        data, err = self._github(
            "GET", f"/repos/{args.get('repo','')}/actions/runs?per_page=10")
        if err:
            return err
        runs = data.get("workflow_runs", [])
        return "\n".join(
            f"- {r['name']} [{r['status']}/{r.get('conclusion')}] "
            f"{r['created_at']}" for r in runs) or "(belum ada run)"

    def tool_mcp_github_delete_repo(self, args):
        repo = args.get("repo", "")
        _data, err = self._github("DELETE", f"/repos/{repo}")
        if err:
            return err
        return f"Repo {repo} sudah dihapus dari GitHub."


def test_github_token(token: str):
    """(username, error) — tes token klasik ke GitHub."""
    base = os.environ.get("ORCA_GITHUB_API", "https://api.github.com")
    req = urllib.request.Request(
        base + "/user",
        headers={"Authorization": f"Bearer {token}",
                 "Accept": "application/vnd.github+json",
                 "User-Agent": "Orca-Agent/1.1"})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode())
            scopes = resp.headers.get("X-OAuth-Scopes", "")
        return data.get("login", ""), scopes, None
    except urllib.error.HTTPError as e:
        return "", "", f"Token ditolak GitHub (HTTP {e.code})."
    except Exception as e:
        return "", "", f"Tidak bisa menghubungi GitHub: {e}"
