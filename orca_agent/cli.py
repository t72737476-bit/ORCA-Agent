"""UI terminal Orca Agent: chat, menu /, paste, izin tool, token."""

import curses
import os
import queue
import subprocess
import textwrap
import threading
import time
from pathlib import Path

from . import VERSION
from .commands import COMMANDS, TOOLS_INFO
from .compress import compress_output
from .config import is_configured, load_config, masked_key, save_config
from .context import repo_map
from .engine import Engine
from .input_editor import InputEditor
from .logo import LOGO_PAIRS, init_logo_pairs, logo_block_lines, logo_lines
from . import mcp as mcp_mod
from .github_auth import run_github_connect
from .markdown_render import render_markdown
from .mentions import mention_items, parse_mentions
from .skills import SKILLS, skill_tokens
from .security import check_command, resolve_in_project

SPINNER = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"
(C_ACCENT, C_BUILD, C_PLAN, C_DIM, C_USER, C_AI, C_ERR, C_OK,
 C_BADGE_B, C_BADGE_P) = range(1, 11)

# Warna syntax highlighting: style -> (fg 256, bg 256)
CODE_COLORS = {
    "code": (252, 236),        # teks code di latar gelap
    "keyword": (141, 236),     # ungu
    "string": (114, 236),      # hijau
    "number": (215, 236),      # oranye
    "comment": (245, 236),     # abu redup
    "func": (81, 236),         # cyan
    "type": (221, 236),        # kuning
    "decorator": (215, 236),
    "code_border": (44, -1),   # bingkai teal
    "inline_code": (215, 236), # `code` di tengah teks
    "bold": (231, -1),
    "heading": (81, -1),
}
CODE_PAIRS = {}


def init_code_pairs():
    if curses.COLORS < 256:
        return
    n = 60
    for style, (fg, bg) in CODE_COLORS.items():
        curses.init_pair(n, fg, bg)
        CODE_PAIRS[style] = n
        n += 1


def style_attr(style, fallback=0):
    if style in CODE_PAIRS:
        attr = curses.color_pair(CODE_PAIRS[style])
        if style in ("bold", "heading"):
            attr |= curses.A_BOLD
        return attr
    return fallback


class OrcaUI:
    def __init__(self, stdscr):
        self.scr = stdscr
        self.cfg = load_config()
        self.folder = Path.cwd()
        self.engine = Engine(self.cfg, self.folder) if is_configured(self.cfg) else None
        self.messages = []
        self.editor = InputEditor()
        self.history = []
        self.hist_idx = None
        self.palette_idx = 0
        self.events = queue.Queue()
        self.busy = False
        self.thinking = False
        self.perm_wait = None
        self.perm_confirm = None   # nama repo yang harus diketik ulang
        self.perm_typed = ""
        self.current_ai = None
        self.tokens_in = 0
        self.tokens_out = 0
        self.scroll_offset = 0      # baris chat digeser ke atas dari bawah
        self._last_line_count = 0
        self._welcome()

    @property
    def mode(self):
        return self.engine.mode if self.engine else "build"

    @property
    def model(self):
        return self.cfg.get("model", "belum setup")

    def _welcome(self):
        self.add("sys", f"Selamat datang di Orca Agent v{VERSION}.")
        self.add("sys", "Prompt keamanan tertanam di CLI, dibaca AI di awal chat.")
        if self.engine:
            self.add("sys", "Ketik / untuk menu · @ untuk MCP & skill "
                            "(mis. @github @craft-anything).")
            self.add("sys", "/plan rencana · /build eksekusi · /mcp · /skills")
            self.add("sys", "Paste teks panjang aman: tidak langsung terkirim. "
                            "Alt+Enter baris baru, Enter kirim.")
        else:
            self.add("err", "Belum setup. Keluar (Ctrl+D), jalankan orca-setup, "
                            "lalu orca lagi.")

    def add(self, kind, text):
        self.messages.append([kind, text])
        return self.messages[-1]

    # ------------------------------------------------------------ gambar
    def _input_rows(self, w, h):
        avail = max(8, w - 7)
        rows = 0
        for para in self.editor.buf.split("\n"):
            rows += max(1, (len(para) + avail - 1) // avail)
        return max(1, min(rows, 6, max(1, h // 4)))

    def draw(self):
        scr = self.scr
        h, w = scr.getmaxyx()
        scr.erase()
        if h < 9 or w < 30:
            scr.addstr(0, 0, "Layar terlalu kecil untuk Orca."[:w - 1])
            scr.refresh()
            return
        header_h = 3 if h >= 15 else 1
        input_rows = self._input_rows(w, h)
        input_h = input_rows + 2
        input_y = h - 1 - input_h
        palette = self.palette_items()
        chips = self._chips_text()
        chip_h = 1 if chips else 0
        pal_h = max(0, min(7, len(palette),
                           input_y - header_h - 3 - chip_h))
        self._draw_header(w, header_h)
        self._draw_chat(header_h, input_y - pal_h - chip_h, w, h)
        if pal_h:
            self._draw_palette(palette, input_y - pal_h - chip_h,
                               pal_h, w)
        if chip_h:
            self._put(input_y - 1, 1, chips,
                      curses.color_pair(C_ACCENT) | curses.A_BOLD)
        self._draw_input(input_y, w, input_rows)
        self._draw_status(h - 1, w)
        scr.refresh()

    def _put(self, y, x, text, attr=0):
        h, w = self.scr.getmaxyx()
        if y < 0 or y >= h or x >= w:
            return
        text = text[:max(0, w - x - 1)]
        try:
            if curses.pair_number(attr) == C_DIM:
                attr |= curses.A_DIM
        except (curses.error, ValueError):
            pass
        try:
            self.scr.addstr(y, x, text, attr)
        except curses.error:
            pass

    def _draw_header(self, w, header_h):
        self._put(0, 1, "ORCA AGENT", curses.color_pair(C_ACCENT) | curses.A_BOLD)
        if w >= 44:
            self._put(0, 12, f"v{VERSION}", curses.color_pair(C_DIM))
        if w >= 62:
            right = f"Termux · {self.folder.name or '/'}"
            self._put(0, w - len(right) - 2, right, curses.color_pair(C_DIM))
        if header_h >= 3:
            folder = str(self.folder).replace(str(Path.home()), "~", 1)
            self._put(1, 1, f"model: {self.model}   folder: {folder}",
                      curses.color_pair(C_DIM))
            self._put(2, 0, "─" * (w - 1), curses.color_pair(C_DIM))

    def _logo_cols(self, w, h):
        if w >= 70 and h >= 34:
            return 56
        if w >= 58 and h >= 30:
            return 48
        if w >= 46 and h >= 29:
            return 40
        if w >= 38 and h >= 22:
            return 32
        return 0

    def _wrapped_lines(self, w, h):
        lines = []
        cols = self._logo_cols(w, h)
        if cols:
            level_attr = {3: curses.color_pair(C_USER) | curses.A_BOLD,
                          2: curses.color_pair(C_USER),
                          1: curses.color_pair(C_ACCENT),
                          0: curses.color_pair(C_DIM)}
            indent = " " * max(0, (w - cols) // 2 - 1)
            if LOGO_PAIRS:
                for runs in logo_block_lines(cols):
                    lines.append((indent, 0, [(t, curses.color_pair(LOGO_PAIRS[k]))
                                              for t, k in runs], 0))
            else:
                for runs in logo_lines(cols):
                    lines.append((indent, 0, [(t, level_attr[lv])
                                              for t, lv in runs], 0))
            lines.append(("", 0, "", 0))
        styles = {
            "user": ("> ", curses.color_pair(C_USER) | curses.A_BOLD),
            "ai": ("● ", curses.color_pair(C_AI)),
            "tool": ("  └ ", curses.color_pair(C_DIM)),
            "sys": ("  ", curses.color_pair(C_DIM)),
            "err": ("  ", curses.color_pair(C_ERR)),
            "perm": ("  ", curses.color_pair(C_PLAN) | curses.A_BOLD),
            "diff_add": ("  ", curses.color_pair(C_OK)),
            "diff_del": ("  ", curses.color_pair(C_ERR)),
        }
        for kind, text in self.messages:
            if kind == "ai":
                body_w = max(16, w - 4)
                first = True
                for mkind, runs in render_markdown(text, body_w):
                    prefix = "● " if first else "  "
                    p_attr = curses.color_pair(C_AI) if first else 0
                    first = False
                    if mkind == "code":
                        seg = [("│ ", style_attr("code_border"))] + [
                            (t, style_attr(st, curses.color_pair(C_USER)))
                            for t, st in runs]
                        # latar gelap memenuhi lebar blok code
                        used = 2 + sum(len(t) for t, _ in runs)
                        if used < body_w:
                            seg.append((" " * (body_w - used),
                                        style_attr("code")))
                        lines.append((prefix, p_attr, seg, 0))
                    elif mkind in ("code_head", "code_foot"):
                        seg = [(t, style_attr(st)) for t, st in runs]
                        lines.append((prefix, p_attr, seg, 0))
                    elif mkind == "blank":
                        lines.append(("", 0, "", 0))
                    else:
                        seg = [(t, style_attr(st, curses.color_pair(C_USER)))
                               for t, st in runs]
                        lines.append((prefix, p_attr, seg, 0))
                lines.append(("", 0, "", 0))
                continue
            prefix, attr = styles.get(kind, ("  ", 0))
            body_attr = curses.color_pair(C_USER) if kind == "ai" else attr
            body_w = max(10, w - len(prefix) - 2)
            first = True
            for para in text.split("\n"):
                wrapped = textwrap.wrap(para, body_w, replace_whitespace=False,
                                        drop_whitespace=False) or [""]
                for seg in wrapped:
                    lines.append((prefix if first else " " * len(prefix),
                                  attr, seg, body_attr))
                    first = False
            if kind in ("user", "ai"):
                lines.append(("", 0, "", 0))
        if self.thinking:
            frame = SPINNER[int(time.time() * 10) % len(SPINNER)]
            lines.append((f"{frame} ", curses.color_pair(C_ACCENT),
                          "Orca berpikir…", curses.color_pair(C_DIM)))
        return lines

    def _draw_chat(self, top, bottom, w, h):
        lines = self._wrapped_lines(w, h)
        # Saat pengguna sedang scroll ke atas membaca, jawaban baru
        # tidak boleh menyeret layar ke bawah.
        if self.scroll_offset > 0 and len(lines) > self._last_line_count:
            self.scroll_offset += len(lines) - self._last_line_count
        self._last_line_count = len(lines)
        height = max(0, bottom - top)
        max_offset = max(0, len(lines) - height)
        self.scroll_offset = max(0, min(self.scroll_offset, max_offset))
        end = len(lines) - self.scroll_offset
        visible = lines[max(0, end - height):end] if height else []
        y = top
        for prefix, p_attr, seg, attr in visible:
            self._put(y, 1, prefix, p_attr)
            x = 1 + len(prefix)
            if isinstance(seg, list):
                for text, run_attr in seg:
                    self._put(y, x, text, run_attr)
                    x += len(text)
            else:
                self._put(y, x, seg, attr)
            y += 1

    def _chips_text(self):
        if not self.engine:
            return ""
        chips = ["@" + n for n in sorted(self.engine.active_mcp)]
        chips += ["@" + n for n in sorted(self.engine.active_skills)]
        return "aktif: " + " ".join(chips) if chips else ""

    def _mention_token(self):
        """Token @ yang sedang diketik di kursor: (awal, prefix)."""
        buf, cur = self.editor.buf, self.editor.cursor
        i = cur
        while i > 0 and (buf[i - 1].islower() or buf[i - 1].isdigit()
                         or buf[i - 1] == "-"):
            i -= 1
        if i > 0 and buf[i - 1] == "@" and \
                (i == 1 or buf[i - 2] in " \t\n"):
            return i - 1, buf[i:cur]
        return None

    def palette_items(self):
        token = self._mention_token()
        if token is not None:
            return [("@" + name, f"{group} · {desc}")
                    for name, group, desc in mention_items(token[1])]
        buf = self.editor.buf
        if not buf.startswith("/") or " " in buf or "\n" in buf:
            return []
        return [(c, d) for c, d in COMMANDS if c.startswith(buf)]

    def _draw_palette(self, items, y0, pal_h, w):
        self.palette_idx = max(0, min(self.palette_idx, len(items) - 1))
        start = max(0, min(self.palette_idx - pal_h + 1, len(items) - pal_h))
        for row, i in enumerate(range(start, start + pal_h)):
            cmd, desc = items[i]
            attr = curses.A_REVERSE if i == self.palette_idx else 0
            self._put(y0 + row, 1, f" {cmd:<16} {desc}".ljust(w - 3), attr)

    def _draw_input(self, y, w, rows):
        mode_attr = curses.color_pair(C_BUILD if self.mode == "build" else C_PLAN)
        self._put(y, 1, "╭" + "─" * (w - 4) + "╮", mode_attr)
        for r in range(rows):
            self._put(y + 1 + r, 1, "│", mode_attr)
            self._put(y + 1 + r, w - 2, "│", mode_attr)
        self._put(y + 1, 3, "> ", curses.color_pair(C_ACCENT) | curses.A_BOLD)
        self._put(y + rows + 1, 1, "╰" + "─" * (w - 4) + "╯", mode_attr)
        avail = max(8, w - 7)
        # Pecah buffer jadi baris visual + posisi kursor
        visual = []
        cursor_row = cursor_col = 0
        pos = 0
        for para in self.editor.buf.split("\n"):
            chunks = [para[i:i + avail] for i in range(0, max(1, len(para)), avail)] or [""]
            for ci, chunk in enumerate(chunks):
                start = pos + ci * avail
                if start <= self.editor.cursor <= start + len(chunk):
                    cursor_row = len(visual)
                    cursor_col = self.editor.cursor - start
                visual.append(chunk)
            pos += len(para) + 1
        scroll = max(0, min(cursor_row - rows + 1, len(visual) - rows))
        for r in range(rows):
            idx = scroll + r
            if idx < len(visual):
                self._put(y + 1 + r, 5, visual[idx])
        try:
            self.scr.move(y + 1 + (cursor_row - scroll),
                          min(5 + cursor_col, w - 3))
        except curses.error:
            pass

    def _draw_status(self, y, w):
        badge = " BUILD " if self.mode == "build" else " PLAN "
        badge_attr = curses.color_pair(
            C_BADGE_B if self.mode == "build" else C_BADGE_P) | curses.A_BOLD
        self._put(y, 1, badge, badge_attr)
        total = self.tokens_in + self.tokens_out
        live = " · mengalir…" if self.busy else ""
        if self.scroll_offset > 0:
            live += f" · ↑{self.scroll_offset} baris (↓/ketik untuk kembali)"
        if w >= 95:
            status = (f"  token in {self.tokens_in} · out {self.tokens_out} "
                      f"· total {total}{live}   / menu · paste aman · "
                      f"Ctrl+W hapus kata · Ctrl+D keluar")
        elif w >= 62:
            status = (f"  in {self.tokens_in} · out {self.tokens_out} · "
                      f"total {total}{live}  / menu · ^W hapus kata")
        else:
            status = f"  in {self.tokens_in} · out {self.tokens_out} · tot {total}"
        self._put(y, 1 + len(badge), status, curses.color_pair(C_DIM))

    # ------------------------------------------------------------ mesin
    def _ask_permission(self, label, diff):
        event = threading.Event()
        self.events.put(("perm", label, diff, event))
        event.wait()
        return self.perm_result

    def send_to_engine(self, text):
        if not self.engine:
            self.add("err", "Belum setup. Jalankan orca-setup dulu.")
            return
        self.busy = True
        self.thinking = True
        self.current_ai = None

        def on_text(chunk):
            self.events.put(("text", chunk))

        def on_tool(label):
            self.events.put(("tool", label))

        def on_usage(tin, tout):
            self.events.put(("usage", tin, tout))

        def worker():
            try:
                result = self.engine.send(
                    text, on_text=on_text, on_tool=on_tool,
                    on_usage=on_usage, ask_permission=self._ask_permission)
                self.events.put(("done", result))
            except Exception as e:
                self.events.put(("error", f"ERROR: {e}"))

        threading.Thread(target=worker, daemon=True).start()

    def poll_events(self):
        while True:
            try:
                event = self.events.get_nowait()
            except queue.Empty:
                return
            kind = event[0]
            if kind == "text":
                self.thinking = False
                if self.current_ai is None:
                    self.current_ai = self.add("ai", "")
                self.current_ai[1] += event[1]
            elif kind == "tool":
                self.thinking = True
                self.add("tool", event[1])
                self.current_ai = None
            elif kind == "usage":
                self.tokens_in, self.tokens_out = event[1], event[2]
            elif kind == "perm":
                _, label, diff, done_event = event
                self.thinking = False
                self.perm_confirm = None
                self.perm_typed = ""
                if label.startswith("DELETE_REPO::"):
                    first, _, rest = label.partition("\n")
                    self.perm_confirm = first.split("::", 1)[1]
                    label = rest
                self.add("perm", f"Izin diperlukan: {label}")
                for line in (diff or "").splitlines()[:20]:
                    self.add("diff_add" if line.startswith("+") else
                             "diff_del" if line.startswith("-") else "sys", line)
                if self.perm_confirm:
                    self.add("perm",
                             f"Ketik ulang nama repo persis "
                             f"({self.perm_confirm}) lalu Enter untuk "
                             f"menghapus. Esc/n untuk batal.")
                elif label.startswith("MCP GitHub"):
                    self.add("perm", "[ Izinkan ]  tekan y      "
                                     "[ Tolak ]  tekan n")
                else:
                    self.add("perm", "[y] izinkan   [n] tolak   "
                                     "[a] izinkan semua sesi ini")
                self.perm_wait = done_event
            elif kind == "done":
                self.busy = False
                self.thinking = False
                if self.current_ai is None and event[1]:
                    self.add("ai", event[1])
                self.current_ai = None
            elif kind == "error":
                self.busy = False
                self.thinking = False
                self.add("err", event[1])
                self.current_ai = None
            elif kind == "sys":
                self.add("sys", event[1])
            elif kind == "busy_done":
                self.busy = False
                self.thinking = False

    # ------------------------------------------------------------ perintah
    def _cmd_mcp(self, arg):
        eng = self.engine
        if not eng:
            self.add("err", "Belum setup.")
            return
        parts = arg.split()
        if not parts:
            lines = ["MCP bawaan Orca (pengguna tidak menambah server):"]
            for name, (desc, paket) in mcp_mod.MCP_SERVERS.items():
                state = "NYALA" if name in eng.active_mcp else "MATI"
                extra = ""
                if name == "github":
                    user = mcp_mod.github_user()
                    extra = (f" · terhubung @{user}" if user
                             else " · BELUM TERHUBUNG")
                lines.append(f"@{name:<9} {state:<6} {desc} ({paket}){extra}")
            lines.append("Pakai: /mcp on|off <nama> · "
                         "/mcp github connect|disconnect · "
                         "atau ketik @nama di chat")
            self.add("ai", "\n".join(lines))
            return
        if parts[0] in ("on", "off") and len(parts) > 1:
            name = parts[1].lstrip("@")
            if name not in mcp_mod.MCP_SERVERS:
                self.add("err", f"MCP tidak dikenal: {name}")
                return
            if parts[0] == "on":
                eng.active_mcp.add(name)
            else:
                eng.active_mcp.discard(name)
            mcp_mod.save_mcp_state(eng.active_mcp)
            eng.refresh_system()
            self.add("sys", f"@{name} {'nyala' if parts[0]=='on' else 'mati'}.")
            return
        if parts[:2] == ["github", "connect"]:
            def on_done(user):
                eng.active_mcp.add("github")
                mcp_mod.save_mcp_state(eng.active_mcp)
                eng.refresh_system()
                self.events.put(("sys",
                                 f"GitHub terhubung sebagai @{user}. "
                                 "@github nyala."))
            try:
                url = run_github_connect(on_done=on_done)
                self.add("sys", "Halaman hubungkan GitHub dibuka di "
                                f"browser: {url}")
                self.add("sys", "Pencet 'Buat Token Klasik' (izin sudah "
                                "tercentang), Generate, salin token, "
                                "tempel, Hubungkan. Lalu kembali ke sini.")
            except OSError as e:
                self.add("err", f"Tidak bisa membuka halaman: {e}")
            return
        if parts[:2] == ["github", "disconnect"]:
            secrets = mcp_mod.load_secrets()
            secrets.pop("github_token", None)
            secrets.pop("github_user", None)
            mcp_mod.save_secrets(secrets)
            eng.active_mcp.discard("github")
            mcp_mod.save_mcp_state(eng.active_mcp)
            eng.refresh_system()
            self.add("sys", "GitHub diputuskan, token dihapus dari HP.")
            return
        self.add("err", "Pakai: /mcp · /mcp on|off <nama> · "
                        "/mcp github connect|disconnect")

    def _cmd_skills(self, arg):
        eng = self.engine
        if not eng:
            self.add("err", "Belum setup.")
            return
        parts = arg.split()
        if not parts:
            lines = ["Skill bawaan Orca (panggil dengan @nama):"]
            for name, (desc, _p) in SKILLS.items():
                state = "NYALA" if name in eng.active_skills else "MATI"
                lines.append(f"@{name:<16} {state:<6} {desc} "
                             f"(~{skill_tokens(name)} token)")
            lines.append("Pakai: /skills on|off <nama> · "
                         "atau ketik @nama di chat")
            self.add("ai", "\n".join(lines))
            return
        if parts[0] in ("on", "off") and len(parts) > 1:
            name = parts[1].lstrip("@")
            if name not in SKILLS:
                self.add("err", f"Skill tidak dikenal: {name}")
                return
            if parts[0] == "on":
                eng.active_skills.add(name)
            else:
                eng.active_skills.discard(name)
            eng.refresh_system()
            self.add("sys", f"@{name} {'nyala' if parts[0]=='on' else 'mati'}.")
            return
        self.add("err", "Pakai: /skills · /skills on|off <nama>")

    def run_command(self, text):
        parts = text.split()
        cmd = parts[0].lower()
        cmd = {"/token": "/tokens", "/tool": "/tools",
               "/histori": "/history", "/keluar": "/exit",
               "/bantuan": "/help"}.get(cmd, cmd)
        arg = text[len(parts[0]):].strip()
        eng = self.engine
        if cmd == "/exit":
            raise KeyboardInterrupt
        elif cmd == "/help":
            self.add("ai", "Perintah Orca:\n" + "\n".join(
                f"{c:<10} {d}" for c, d in COMMANDS))
        elif cmd == "/mcp":
            self._cmd_mcp(arg)
        elif cmd == "/skills":
            self._cmd_skills(arg)
        elif cmd == "/tools":
            self.add("ai", "Tool agent:\n" + "\n".join(TOOLS_INFO))
        elif cmd in ("/plan", "/build"):
            if eng:
                eng.mode = cmd[1:]
                eng.refresh_system()
            self.add("sys", f"Mode {cmd[1:].upper()} aktif.")
        elif cmd == "/clear":
            self.messages = []
        elif cmd == "/new":
            if eng:
                from .skills import DEFAULT_SKILLS
                eng.active_skills = set(DEFAULT_SKILLS)
                eng.reset_chat()
            self.messages = []
            self._welcome()
        elif cmd == "/status":
            self.add("ai", f"model: {self.model}\n"
                           f"base URL: {self.cfg.get('base_url', '-')}\n"
                           f"API key: {masked_key(self.cfg) or 'belum setup'}\n"
                           f"mode: {self.mode}\nfolder: {self.folder}\n"
                           f"token in {self.tokens_in} · out {self.tokens_out}")
        elif cmd == "/tokens":
            self.add("ai", f"Token sesi ini — in {self.tokens_in}, "
                           f"out {self.tokens_out}, "
                           f"total {self.tokens_in + self.tokens_out}.")
        elif cmd == "/model":
            if arg:
                self.cfg["model"] = arg
                save_config(self.cfg)
                if eng:
                    eng.cfg = self.cfg
                self.add("sys", f"Model diganti: {arg}")
            else:
                self.add("ai", f"Model sekarang: {self.model}")
        elif cmd == "/add":
            if not eng or not arg:
                self.add("err", "Pakai: /add <file>")
            else:
                try:
                    path = resolve_in_project(self.folder, arg)
                    rel = str(path.relative_to(self.folder.resolve()))
                    if not path.exists():
                        self.add("err", f"File tidak ditemukan: {arg}")
                    elif rel in eng.context_files:
                        self.add("sys", f"Sudah terlampir: {rel}")
                    else:
                        eng.context_files.append(rel)
                        eng.refresh_system()
                        self.add("sys", f"Terlampir ke konteks: {rel}")
                except Exception as e:
                    self.add("err", str(e))
        elif cmd == "/drop":
            if eng and arg in eng.context_files:
                eng.context_files.remove(arg)
                eng.refresh_system()
                self.add("sys", f"Dilepas dari konteks: {arg}")
            else:
                self.add("err", f"Tidak ada di konteks: {arg}")
        elif cmd == "/ls":
            files = eng.context_files if eng else []
            self.add("ai", "File di konteks:\n" + ("\n".join(files) if files
                                                   else "(kosong)"))
        elif cmd == "/map":
            self.add("ai", "Repo map:\n" + repo_map(self.folder))
        elif cmd == "/cd":
            if not arg:
                self.add("ai", f"Folder proyek sekarang: {self.folder}")
            else:
                target = Path(arg).expanduser()
                if not target.is_absolute():
                    target = self.folder / target
                target = target.resolve()
                if target.is_dir():
                    self.folder = target
                    os.chdir(target)
                    if eng:
                        eng.set_project(target)
                    self.add("sys", f"Pindah ke folder proyek: {target}")
                    self.add("sys", "Lampiran file lama dilepas (beda proyek).")
                else:
                    self.add("err", f"Folder tidak ditemukan: {arg}")
        elif cmd == "/diff":
            self.add("ai", eng.checkpoint.diff() if eng else "Belum setup.")
        elif cmd == "/undo":
            self.add("sys", eng.checkpoint.undo() if eng else "Belum setup.")
        elif cmd == "/history":
            count = len(eng.messages) - 1 if eng else 0
            self.add("ai", f"Riwayat chat: {count} pesan, "
                           f"token in {self.tokens_in} · out {self.tokens_out}.")
        elif cmd == "/compact":
            if not eng:
                self.add("err", "Belum setup.")
            elif self.busy:
                self.add("sys", "Tunggu jawaban selesai dulu.")
            else:
                self.busy = True
                self.thinking = True

                def compact_worker():
                    try:
                        msg = eng.compact()
                        self.events.put(("sys", msg))
                    except Exception as e:
                        self.events.put(("error", f"ERROR compact: {e}"))
                    self.events.put(("busy_done",))
                threading.Thread(target=compact_worker, daemon=True).start()
        elif cmd == "/save":
            name = arg or "orca-chat.md"
            try:
                path = resolve_in_project(self.folder, name)
                lines = ["# Percakapan Orca Agent\n"]
                for kind, text in self.messages:
                    lines.append(f"**{kind}:** {text}\n")
                path.write_text("\n".join(lines), encoding="utf-8")
                self.add("sys", f"Tersimpan: {name}")
            except Exception as e:
                self.add("err", str(e))
        elif cmd in ("/git", "/run", "/commit"):
            if cmd == "/git":
                command = f"git {arg}"
            elif cmd == "/commit":
                msg = arg or "Update dari Orca Agent"
                command = f"git add -A && git commit -m {msg!r}"
            else:
                command = arg
            if not command.strip() or check_command(command) == "deny":
                self.add("err", "Perintah kosong atau terlarang.")
            else:
                proc = subprocess.run(command, shell=True, cwd=self.folder,
                                      capture_output=True, text=True, timeout=120)
                out = compress_output(proc.stdout + proc.stderr)
                self.add("tool", f"$ {command}\n[exit {proc.returncode}]\n{out}")
                if eng:
                    eng.messages.append({
                        "role": "user",
                        "content": f"[Output perintah {command}]\n{out}"})
        elif cmd == "/test":
            prompt = (f"Jalankan test proyek ini"
                      + (f" dengan perintah: {arg}" if arg else "")
                      + ". Kalau gagal, cari sumber masalahnya, perbaiki, "
                        "lalu jalankan lagi sampai hijau.")
            self.add("user", text)
            self.send_to_engine(prompt)
        else:
            self.add("err", f"Perintah tidak dikenal: {cmd}. Ketik /help.")

    def submit(self):
        text = self.editor.buf.strip()
        if not text:
            return
        self.scroll_offset = 0
        self.history.append(self.editor.buf)
        self.hist_idx = None
        self.editor.clear()
        self.palette_idx = 0
        if text.startswith("/") and "\n" not in text:
            self.run_command(text)
        else:
            clean, mcp_names, skill_names = parse_mentions(text)
            if (mcp_names or skill_names) and not clean and self.engine:
                for name in mcp_names:
                    self.engine.active_mcp.add(name)
                if mcp_names:
                    mcp_mod.save_mcp_state(self.engine.active_mcp)
                for name in skill_names:
                    self.engine.active_skills.add(name)
                self.engine.refresh_system()
                aktif = " ".join("@" + n for n in mcp_names + skill_names)
                self.add("sys", f"Aktif: {aktif}. Sekarang ketik "
                                "permintaanmu.")
                return
            self.add("user", text)
            self.send_to_engine(text)


    def scroll_chat(self, delta):
        self.scroll_offset = max(0, self.scroll_offset + delta)

    def history_prev(self):
        if not self.history:
            return
        if self.hist_idx is None:
            self.hist_idx = len(self.history) - 1
        else:
            self.hist_idx = max(0, self.hist_idx - 1)
        self.editor.set(self.history[self.hist_idx])

    def history_next(self):
        if self.hist_idx is None:
            return
        self.hist_idx += 1
        if self.hist_idx >= len(self.history):
            self.hist_idx = None
            self.editor.clear()
        else:
            self.editor.set(self.history[self.hist_idx])

    # ------------------------------------------------------------ input
    def _read_escape(self):
        """Baca kelanjutan urutan ESC; tangani paste dan Alt+key."""
        self.scr.timeout(30)
        try:
            nxt = self.scr.get_wch()
        except curses.error:
            return "esc"
        finally:
            self.scr.timeout(50)
        if nxt in ("\n", "\r"):
            self.editor.insert("\n")          # Alt+Enter: baris baru
            return None
        if nxt == "b":
            self.editor.move_word_left()
            return None
        if nxt == "f":
            self.editor.move_word_right()
            return None
        if nxt == "\x7f":
            self.editor.delete_word_before()  # Alt+Backspace
            return None
        if nxt != "[":
            return None
        seq = ""
        self.scr.timeout(30)
        try:
            while len(seq) < 8:
                ch = self.scr.get_wch()
                if not isinstance(ch, str):
                    break
                seq += ch
                if ch.isalpha() or ch == "~":
                    break
        except curses.error:
            pass
        finally:
            self.scr.timeout(50)
        if seq == "200~":
            self._read_paste()
        return None

    def _read_paste(self):
        """Bracketed paste: ambil semua sampai ESC [ 201 ~."""
        chars = []
        tail = ""
        self.scr.timeout(2000)
        try:
            while True:
                ch = self.scr.get_wch()
                if not isinstance(ch, str):
                    continue
                tail += ch
                if tail.endswith("\x1b[201~"):
                    chars.append(tail[:-len("\x1b[201~")])
                    break
                if len(tail) > 8:
                    chars.append(tail[:-8])
                    tail = tail[-8:]
        except curses.error:
            chars.append(tail)
        finally:
            self.scr.timeout(50)
        self.editor.insert("".join(chars))

    def handle_key(self, key):
        if self.perm_wait is not None:
            if self.perm_confirm:
                if key in ("\n", "\r"):
                    ok = self.perm_typed.strip() == self.perm_confirm
                    self.perm_result = ok
                    self.add("perm", "Dikonfirmasi." if ok else
                             "Nama repo tidak sama — dibatalkan.")
                    event, self.perm_wait = self.perm_wait, None
                    self.perm_confirm = None
                    event.set()
                elif key == "\x1b":
                    self.perm_result = False
                    event, self.perm_wait = self.perm_wait, None
                    self.perm_confirm = None
                    event.set()
                elif key in (curses.KEY_BACKSPACE, "\x7f", "\x08"):
                    self.perm_typed = self.perm_typed[:-1]
                elif isinstance(key, str) and key.isprintable():
                    self.perm_typed += key
                return
            if isinstance(key, str) and key.lower() in ("y", "n", "a"):
                self.perm_result = {"y": True, "n": False, "a": "all"}[key.lower()]
                event, self.perm_wait = self.perm_wait, None
                event.set()
            return
        ed = self.editor
        palette = self.palette_items()
        if key == "\x1b":
            if self._read_escape() == "esc":
                ed.clear()
        elif key in ("\n", "\r"):
            # Enter = jalankan persis yang diketik. Melengkapi command
            # hanya dengan Tab, supaya huruf yang sudah dihapus tidak
            # muncul lagi sendiri.
            if not self.busy:
                self.submit()
        elif key == "\t":
            if palette:
                chosen = palette[self.palette_idx][0]
                token = self._mention_token()
                if token is not None and chosen.startswith("@"):
                    start = token[0]
                    ed.buf = (ed.buf[:start] + chosen + " "
                              + ed.buf[ed.cursor:])
                    ed.cursor = start + len(chosen) + 1
                else:
                    ed.set(chosen + (" " if chosen in
                                     ("/add", "/drop", "/cd", "/save",
                                      "/git", "/run", "/commit",
                                      "/model", "/test", "/mcp",
                                      "/skills")
                                     else ""))
                self.palette_idx = 0
        elif key in (curses.KEY_BACKSPACE, "\x7f", "\x08"):
            ed.backspace()
            self.palette_idx = 0
        elif key == curses.KEY_DC:
            ed.delete()
        elif key == "\x17":      # Ctrl+W
            ed.delete_word_before()
        elif key == "\x15":      # Ctrl+U
            ed.delete_to_start()
        elif key == "\x0b":      # Ctrl+K
            ed.delete_to_end()
        elif key == "\x01":      # Ctrl+A
            ed.move_home()
        elif key == "\x05":      # Ctrl+E
            ed.move_end()
        elif key == "\x03":      # Ctrl+C
            ed.clear()
        elif key == "\x04":      # Ctrl+D
            if not ed.buf:
                raise KeyboardInterrupt
            ed.delete()
        elif key == curses.KEY_LEFT:
            ed.move_left()
        elif key == curses.KEY_RIGHT:
            ed.move_right()
        elif key == curses.KEY_HOME:
            ed.move_home()
        elif key == curses.KEY_END:
            ed.move_end()
        elif key == curses.KEY_UP:
            if palette:
                self.palette_idx = max(0, self.palette_idx - 1)
            elif ed.is_multiline:
                ed.move_up()
            else:
                self.scroll_chat(3)
        elif key == curses.KEY_DOWN:
            if palette:
                self.palette_idx = min(len(palette) - 1, self.palette_idx + 1)
            elif ed.is_multiline:
                ed.move_down()
            else:
                self.scroll_chat(-3)
        elif key == curses.KEY_PPAGE:
            self.scroll_chat(15)
        elif key == curses.KEY_NPAGE:
            self.scroll_chat(-15)
        elif key == "\x10":      # Ctrl+P: history sebelumnya
            self.history_prev()
        elif key == "\x0e":      # Ctrl+N: history berikutnya
            self.history_next()
        elif key == curses.KEY_MOUSE:
            try:
                _id, _x, _y, _z, bstate = curses.getmouse()
            except curses.error:
                bstate = 0
            if bstate & getattr(curses, "BUTTON4_PRESSED", 0):
                self.scroll_chat(3)
            elif bstate & getattr(curses, "BUTTON5_PRESSED", 0):
                self.scroll_chat(-3)
        elif key == curses.KEY_RESIZE:
            pass
        elif isinstance(key, str) and key.isprintable():
            self.scroll_offset = 0
            ed.insert(key)
            self.palette_idx = 0

    def run(self):
        self.scr.timeout(50)
        while True:
            self.poll_events()
            self.draw()
            try:
                key = self.scr.get_wch()
            except curses.error:
                continue
            except KeyboardInterrupt:
                return
            try:
                self.handle_key(key)
            except KeyboardInterrupt:
                return


def main(stdscr=None):
    def _main(scr):
        curses.curs_set(1)
        scr.keypad(True)
        # Sengaja tanpa mousemask: di Termux mouse capture membuat
        # swipe layar tidak diteruskan sebagai scroll/panah.
        if curses.has_colors():
            curses.start_color()
            curses.use_default_colors()
            curses.init_pair(C_ACCENT, curses.COLOR_CYAN, -1)
            curses.init_pair(C_BUILD, curses.COLOR_GREEN, -1)
            curses.init_pair(C_PLAN, curses.COLOR_YELLOW, -1)
            curses.init_pair(C_DIM, curses.COLOR_WHITE, -1)
            curses.init_pair(C_USER, curses.COLOR_WHITE, -1)
            curses.init_pair(C_AI, curses.COLOR_CYAN, -1)
            curses.init_pair(C_ERR, curses.COLOR_RED, -1)
            curses.init_pair(C_OK, curses.COLOR_GREEN, -1)
            curses.init_pair(C_BADGE_B, curses.COLOR_BLACK, curses.COLOR_GREEN)
            curses.init_pair(C_BADGE_P, curses.COLOR_BLACK, curses.COLOR_YELLOW)
            init_logo_pairs()
            init_code_pairs()
        os.write(1, b"\x1b[?2004h")   # bracketed paste on
        try:
            OrcaUI(scr).run()
        finally:
            os.write(1, b"\x1b[?2004l")

    if stdscr is not None:
        _main(stdscr)
    else:
        curses.wrapper(_main)


if __name__ == "__main__":
    main()
