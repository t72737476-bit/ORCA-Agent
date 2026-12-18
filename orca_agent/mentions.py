"""Pemanggilan @ untuk MCP dan skill bawaan.

Contoh: "@github @craft-anything pelajari repo ini"
Token @ yang dikenal diaktifkan dan dibuang dari teks yang
dikirim ke model; @ yang tidak dikenal dibiarkan apa adanya.
"""

import re

from .mcp import MCP_SERVERS
from .skills import SKILLS

_MENTION_RE = re.compile(r"(?<![\w@])@([a-z][a-z0-9-]*)")


def parse_mentions(text: str):
    """Kembalikan (teks_bersih, [mcp], [skill])."""
    mcp_found, skill_found = [], []

    def repl(m):
        name = m.group(1)
        if name in MCP_SERVERS:
            if name not in mcp_found:
                mcp_found.append(name)
            return ""
        if name in SKILLS:
            if name not in skill_found:
                skill_found.append(name)
            return ""
        return m.group(0)

    clean = _MENTION_RE.sub(repl, text)
    clean = re.sub(r"[ \t]{2,}", " ", clean).strip()
    return clean, mcp_found, skill_found


def mention_items(prefix: str):
    """Item menu @: (nama, kelompok, deskripsi)."""
    items = []
    for name, (desc, paket) in MCP_SERVERS.items():
        if name.startswith(prefix):
            items.append((name, "MCP", f"{desc} · {paket}"))
    for name, (desc, _prompt) in SKILLS.items():
        if name.startswith(prefix):
            items.append((name, "Skill", desc))
    return items
