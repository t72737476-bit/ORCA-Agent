"""Mesin agent Orca: loop chat + tool calling.

Prompt keamanan pengguna ditanam saat install ke modul
_security_prompt (dari prompts/security.md) dan dibaca di awal
setiap chat sebagai bagian system prompt.
"""

import json
from pathlib import Path

from . import context as ctx
from .checkpoint import Checkpoint
from .compress import est_tokens
from .provider import ProviderError, stream_chat
from .security import redact_secrets
from .tools import READ_ONLY_TOOLS, TOOL_SCHEMAS, ToolRunner, preview_diff, \
    tool_label

try:
    from ._security_prompt import SECURITY_PROMPT
except ImportError:
    SECURITY_PROMPT = ""

BASE_PROMPT = """Kamu adalah Orca Agent, AI coding agent di terminal Termux.
Bahasa: ikuti bahasa pengguna (default Bahasa Indonesia).
Kamu bekerja di folder proyek pengguna dengan tool yang tersedia.
Aturan kerja:
- Baca file sebelum mengedit. Jangan menebak isi file.
- Edit sekecil mungkin, tepat sasaran. Jelaskan singkat sebelum/sesudah tool.
- Di mode PLAN kamu read-only: susun rencana, jangan mengubah apa pun.
- Di mode BUILD kamu boleh mengedit dan menjalankan perintah; tindakan
  berisiko meminta izin pengguna lewat sistem, bukan lewat chat.
- Jangan pernah menampilkan API key, token, atau rahasia.
- Selesai: ringkas apa yang berubah dan bagaimana memverifikasinya."""


class Engine:
    def __init__(self, cfg: dict, project: Path):
        self.cfg = cfg
        self.project = Path(project).resolve()
        self.mode = "build"
        self.context_files = []
        self.checkpoint = Checkpoint(self.project)
        self.tools = ToolRunner(self.project, self.checkpoint)
        self.messages = []
        self.tokens_in = 0
        self.tokens_out = 0
        self.allow_all = False
        self.reset_chat()

    def set_project(self, project: Path):
        self.project = Path(project).resolve()
        self.context_files = []
        self.checkpoint = Checkpoint(self.project)
        self.tools = ToolRunner(self.project, self.checkpoint)
        self.reset_chat()

    def system_prompt(self) -> str:
        parts = [BASE_PROMPT]
        if SECURITY_PROMPT.strip():
            parts.append("PROMPT KEAMANAN DARI PEMILIK ORCA "
                         "(wajib dipatuhi):\n" + SECURITY_PROMPT.strip())
        parts.append(f"Folder proyek: {self.project}\nMode: {self.mode.upper()}")
        instructions = ctx.project_instructions(self.project)
        if instructions:
            parts.append("Instruksi proyek:\n" + instructions)
        parts.append("Repo map:\n" + ctx.repo_map(self.project))
        if self.context_files:
            parts.append("File terlampir:\n" + ctx.attachment_text(
                self.project, self.context_files))
        return "\n\n".join(parts)

    def reset_chat(self):
        self.messages = [{"role": "system", "content": self.system_prompt()}]
        self.allow_all = False

    def refresh_system(self):
        self.messages[0] = {"role": "system", "content": self.system_prompt()}

    def compact(self, on_text=None) -> str:
        """Rangkum riwayat jadi satu pesan ringkasan."""
        history = [m for m in self.messages[1:] if m.get("content")]
        if len(history) < 4:
            return "Riwayat masih pendek, belum perlu /compact."
        transcript = "\n".join(
            f"{m['role']}: {str(m['content'])[:2000]}" for m in history)
        result = stream_chat(
            self.cfg["base_url"], self.cfg["api_key"], self.cfg["model"],
            [{"role": "system", "content":
              "Rangkum percakapan coding ini: tujuan, keputusan, file yang "
              "diubah, keadaan terakhir, langkah berikutnya. Singkat."},
             {"role": "user", "content": transcript[:30000]}],
            on_text=on_text)
        summary = result["content"]
        self.messages = [self.messages[0],
                         {"role": "user",
                          "content": "[Ringkasan chat sebelumnya]\n" + summary},
                         {"role": "assistant",
                          "content": "Siap, konteks ringkasan diterima."}]
        return "Riwayat dirangkum. Token konteks sekarang jauh lebih kecil."

    def send(self, user_text: str, on_text=None, on_tool=None,
             on_usage=None, ask_permission=None):
        """Kirim satu pesan; loop tool sampai model selesai.

        ask_permission(label, diff) -> True/False/'all'
        """
        self.refresh_system()
        self.messages.append({"role": "user",
                              "content": redact_secrets(user_text)})
        tools = TOOL_SCHEMAS if self.mode == "build" else [
            t for t in TOOL_SCHEMAS
            if t["function"]["name"] in READ_ONLY_TOOLS]
        for _step in range(25):
            try:
                result = stream_chat(
                    self.cfg["base_url"], self.cfg["api_key"],
                    self.cfg["model"], self.messages, tools=tools,
                    on_text=on_text)
            except ProviderError as e:
                return f"ERROR provider: {e}"
            usage = result.get("usage") or {}
            self.tokens_in += usage.get("prompt_tokens") or est_tokens(
                json.dumps(self.messages))
            self.tokens_out += usage.get("completion_tokens") or est_tokens(
                result["content"])
            if on_usage:
                on_usage(self.tokens_in, self.tokens_out)
            assistant_msg = {"role": "assistant",
                             "content": result["content"] or None}
            if result["tool_calls"]:
                assistant_msg["tool_calls"] = result["tool_calls"]
            self.messages.append(assistant_msg)
            if not result["tool_calls"]:
                return result["content"]
            for call in result["tool_calls"]:
                name = call["function"]["name"]
                try:
                    args = json.loads(call["function"]["arguments"] or "{}")
                except ValueError:
                    args = {}
                label = tool_label(name, args)
                if on_tool:
                    on_tool(label)
                if self.mode == "plan" and name not in READ_ONLY_TOOLS:
                    output = "DITOLAK: mode PLAN read-only."
                elif (self.tools.needs_permission(name, args)
                      and not self.allow_all and ask_permission):
                    diff = preview_diff(self.project, name, args)
                    decision = ask_permission(label, diff)
                    if decision == "all":
                        self.allow_all = True
                        output = self.tools.run(name, args)
                    elif decision:
                        output = self.tools.run(name, args)
                    else:
                        output = "Pengguna menolak izin untuk tindakan ini."
                else:
                    output = self.tools.run(name, args)
                self.messages.append({
                    "role": "tool", "tool_call_id": call["id"],
                    "content": output})
        return "Berhenti: batas 25 langkah tool tercapai."
