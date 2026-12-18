"""Aturan keamanan keras di kode (bukan hanya prompt).

- Sandbox: tool file hanya boleh di dalam folder proyek.
- Denylist: perintah shell yang jelas merusak ditolak total.
- Klasifikasi: perintah berisiko wajib izin pengguna.
- Redaksi: rahasia disensor sebelum dikirim ke model.
"""

import re
from pathlib import Path

DENY_PATTERNS = [
    r"\brm\s+(-[a-z]*r[a-z]*f|-[a-z]*f[a-z]*r)\s+(/|~|\$HOME|\*)",
    r"\bmkfs\b",
    r"\bdd\s+.*of=/dev/",
    r">\s*/dev/(sd|mmcblk|nvme)",
    r"\bshutdown\b|\breboot\b|\bpoweroff\b",
    r":\(\)\s*\{.*\};\s*:",
    r"\bchmod\s+-R\s+777\s+/",
    r"\bcurl\b.*\|\s*(sudo\s+)?(ba)?sh\b.*(rm|mkfs)",
]

RISKY_PATTERNS = [
    r"\brm\b", r"\bmv\b", r"\bsudo\b", r"\bchmod\b", r"\bchown\b",
    r"\bpkg\s+(install|uninstall|remove)\b", r"\bapt(-get)?\s+(install|remove)\b",
    r"\bpip\s+install\b", r"\bgit\s+(push|reset|clean|checkout\s+--)\b",
    r"\bkill(all)?\b", r">\s*\S", r"\bcurl\b", r"\bwget\b",
]

SECRET_PATTERNS = [
    (re.compile(r"(sk-[A-Za-z0-9_\-]{16,})"), "sk-••••"),
    (re.compile(r"(ghp_[A-Za-z0-9]{20,})"), "ghp_••••"),
    (re.compile(r"(github_pat_[A-Za-z0-9_]{20,})"), "github_pat_••••"),
    (re.compile(r"(AKIA[0-9A-Z]{16})"), "AKIA••••"),
    (re.compile(r"((?:api[_-]?key|token|password|secret)\s*[:=]\s*)[^\s\"']+",
                re.IGNORECASE), r"\1••••"),
]

SENSITIVE_NAMES = {".env", "id_rsa", "id_ed25519", "credentials",
                   ".netrc", "config.json"}


class SecurityError(Exception):
    pass


def resolve_in_project(project: Path, raw: str) -> Path:
    """Ubah path dari model jadi path absolut di dalam proyek."""
    p = Path(raw).expanduser()
    if not p.is_absolute():
        p = project / p
    p = p.resolve()
    root = project.resolve()
    if p != root and root not in p.parents:
        raise SecurityError(f"Path di luar folder proyek ditolak: {raw}")
    return p


def check_command(command: str) -> str:
    """Kembalikan 'deny', 'ask', atau 'allow'."""
    for pat in DENY_PATTERNS:
        if re.search(pat, command):
            return "deny"
    for pat in RISKY_PATTERNS:
        if re.search(pat, command):
            return "ask"
    return "allow"


def redact_secrets(text: str) -> str:
    for pat, repl in SECRET_PATTERNS:
        text = pat.sub(repl, text)
    return text


def is_sensitive_file(path: Path) -> bool:
    name = path.name.lower()
    return name in SENSITIVE_NAMES or name.endswith((".pem", ".key"))
