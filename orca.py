#!/usr/bin/env python3
"""
Orca Agent — UI CLI prototype (v0.3-ui)

Tampilan terminal untuk Orca Agent di Termux: banner, area chat,
menu perintah `/`, mode /plan dan /build, tampilan tool call,
prompt izin, dan token pemakaian real-time di status bar.

Ini baru UI-nya. Mesin AI (API key OpenAI-compatible, tool calling,
RTK, repo map) menyusul; jawaban di sini masih simulasi supaya
tampilannya bisa dinilai dulu.

Hanya Python standard library (curses). Jalankan: orca
"""

import base64
import curses
import os
import sys
import textwrap
import time
from pathlib import Path

VERSION = "0.3-ui"

COMMANDS = [
    ("/plan", "mode rencana (read-only)"),
    ("/build", "mode eksekusi (edit + perintah, dengan izin)"),
    ("/add", "masukkan file ke konteks  ·  /add <file>"),
    ("/drop", "keluarkan file dari konteks  ·  /drop <file>"),
    ("/ls", "file yang ada di konteks"),
    ("/map", "repo map proyek"),
    ("/cd", "pindah folder proyek  ·  /cd <folder>"),
    ("/new", "mulai chat baru"),
    ("/history", "ringkasan riwayat chat"),
    ("/compact", "rangkum riwayat, hemat token"),
    ("/save", "simpan percakapan  ·  /save <file.md>"),
    ("/clear", "bersihkan layar"),
    ("/diff", "perubahan sejak checkpoint"),
    ("/undo", "kembali ke checkpoint sebelum edit"),
    ("/commit", "commit perubahan ke git  ·  /commit [pesan]"),
    ("/git", "perintah git  ·  /git <args>"),
    ("/model", "lihat / ganti model  ·  /model [nama]"),
    ("/tokens", "pemakaian token sesi ini"),
    ("/status", "provider, model, mode, folder, token"),
    ("/run", "jalankan perintah shell  ·  /run <perintah>"),
    ("/test", "jalankan test, AI perbaiki kalau gagal"),
    ("/tools", "daftar tool agent"),
    ("/help", "bantuan semua perintah"),
    ("/exit", "keluar"),
]

TOOLS = [
    "read_file    baca isi file",
    "list_files   daftar file (glob)",
    "grep         cari teks di proyek",
    "write_file   buat / timpa file",
    "edit_file    ubah file (search/replace)",
    "run_command  jalankan perintah shell",
    "git_status   keadaan repo",
    "git_diff     diff repo",
]

SPINNER = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"

# Pasangan warna
C_ACCENT, C_BUILD, C_PLAN, C_DIM, C_USER, C_AI, C_ERR, C_OK, C_BADGE_B, C_BADGE_P = range(1, 11)

# Logo orca sebagai bitmap 96x72 (1 bit per piksel, base64).
# Dirender jadi ASCII berwarna dengan ukuran mengikuti layar:
# badan orca putih terang, garis perut teal — seperti warna orca
# asli (hitam-putih) yang dibalik supaya terbaca di terminal gelap.
_LOGO_B64 = (
    "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAYAAAAAAAAAAAAAAA+AAAAAAAAAAAAAAA/"
    "AAAAAAAAAAAAAAA/AAAAAAAAAAAAAAAfgAAAAAAAAAAAAAAfwAAAAAAAAAAAAAAfwAAAAAAA"
    "AAAAAAAf4AAAAAAAAAAAAAAf4AAAAAAAAAAAAAAf8AAAAAAAAAAAAAAf8AAAAAAAAAAAAAAP"
    "+AAAAAAAAAAAAAAP+AAAAAAAAAAAAAAP+AAAAAAAAAAAAAAP/AAAAAAAAAAAAAAf/AAAAAAA"
    "AAAAAAAf/gAAAAAAAAAAAAAf/gAAAAAAAAAAAAAf/gAAAAAAAAAAAAAf/wAAAAAAAAAAAAAf"
    "/4AAAAAAAAAAAAAf/8AAAAAAAAAAAAAf//8AAAAAAAAAAAA/////wAAAAAAAAAA//////AAA"
    "AAAAAAD//////8AAAAAAAAP///////AAAAAAAB////////wAAAAAAH/////8B/4AAAAAAf//"
    "///4Af+AAAAAB//////4AH+AAAAAD//////4AH/AAAAAP//////+AP/gAAAA////////x//w"
    "AAAB///////////8AAAD///////////8AAAP///////////+AAAf///////////+AAA/////"
    "///////8AAB////////////4AAD//////////wAwAAH/////////8AAwAAP/////////gABg"
    "AAf////////+AAHAAA///+P////wAAcAAB//+AAD//8AABwAAB//wAAAAAAAAHAAAD//AAAA"
    "AAAAAcAAAH/8AAAAAAAADwAAAH/wP/8AAAAA+AAAAP/n///+AAAPwAAAAf/+AAAP///8AAAA"
    "Af/gAAAAD/+AAAAAA/+AAAAAAAAAAAAAB/4AAAAAAAAAAAAAD/gAAAAAAAAAAAAAD/AAAAAA"
    "AAAAAAAAH+AAAAAAAAAAAAAAH4AAAAAAAAAAAAAAPwAAAAAAAAAAAAAAPwAAAAAAAAAAAAAA"
    "PgAAAAAAAAAAAAAAfAAAAAAAAAAAAAAAeAAAAAAAAAAAAAAAeAAAAAAAAAAAAAAAcAAAAAAA"
    "AAAAAAAAMAAAAAAAAAAAAAAAIAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"
)
_LOGO_W, _LOGO_H = 96, 72
_LOGO_BITS = base64.b64decode(_LOGO_B64)
_LOGO_CACHE = {}


def _logo_pixel(x, y):
    i = y * _LOGO_W + x
    return (_LOGO_BITS[i // 8] >> (7 - i % 8)) & 1


def logo_lines(cols):
    """Baris ASCII logo selebar `cols`: list of list of (teks, level).

    Level warna: 3 badan (putih tebal), 2 tepi badan (putih),
    1 garis perut (teal), 0 sangat tipis (redup).
    """
    if cols in _LOGO_CACHE:
        return _LOGO_CACHE[cols]
    rows = max(6, round(cols * _LOGO_H / _LOGO_W * 0.5))
    ramp = " .:-=+*#%@"
    out = []
    for r in range(rows):
        y0 = r * _LOGO_H // rows
        y1 = max(y0 + 1, (r + 1) * _LOGO_H // rows)
        cells = []
        for c in range(cols):
            x0 = c * _LOGO_W // cols
            x1 = max(x0 + 1, (c + 1) * _LOGO_W // cols)
            filled = sum(_logo_pixel(x, y) for y in range(y0, y1) for x in range(x0, x1))
            density = filled / ((x1 - x0) * (y1 - y0))
            ch = ramp[min(len(ramp) - 1, int(density * len(ramp)))]
            level = 3 if ch in "@%#" else 2 if ch in "*+=" else 1 if ch in "-:" else 0
            cells.append((ch, level))
        # gabungkan run selevel, buang ekor kosong
        runs = []
        for ch, level in cells:
            if runs and runs[-1][1] == level:
                runs[-1][0] += ch
            else:
                runs.append([ch, level])
        while runs and runs[-1][0].strip() == "":
            runs.pop()
        out.append([(t, lv) for t, lv in runs])
    _LOGO_CACHE[cols] = out
    return out


# --- Logo versi kompleks: blok terisi warna penuh -------------------
# Tiap sel terminal = 2 piksel vertikal (karakter ▀/▄/█) dengan
# warna 256: badan gradasi biru gelap seperti punggung orca,
# perut dan bercak mata putih, garis tepi cyan menyala.
# Kelas piksel: 0 luar, 1 badan, 2 perut/bercak mata, 3 garis tepi.
def _logo_classes():
    ext = [[False] * _LOGO_W for _ in range(_LOGO_H)]
    stack = [(x, 0) for x in range(_LOGO_W)] + [(x, _LOGO_H - 1) for x in range(_LOGO_W)] \
        + [(0, y) for y in range(_LOGO_H)] + [(_LOGO_W - 1, y) for y in range(_LOGO_H)]
    while stack:
        x, y = stack.pop()
        if ext[y][x] or _logo_pixel(x, y):
            continue
        ext[y][x] = True
        for nx, ny in ((x+1, y), (x-1, y), (x, y+1), (x, y-1)):
            if 0 <= nx < _LOGO_W and 0 <= ny < _LOGO_H and not ext[ny][nx]:
                stack.append((nx, ny))
    grid = []
    for y in range(_LOGO_H):
        row = []
        for x in range(_LOGO_W):
            if _logo_pixel(x, y):
                near_ext = any(
                    0 <= nx < _LOGO_W and 0 <= ny < _LOGO_H and ext[ny][nx]
                    for nx, ny in ((x+1, y), (x-1, y), (x, y+1), (x, y-1)))
                row.append(3 if near_ext else 1)
            elif ext[y][x]:
                row.append(0)
            else:
                row.append(2)
        grid.append(row)
    return grid


_LOGO_GRID = _logo_classes()
_LOGO_BLOCK_CACHE = {}

# Nama warna -> indeks palet 256
LOGO_COLORS = {"dark": 17, "mid": 24, "light": 31, "rim": 51, "belly": 231}
LOGO_PAIRS = {}


def init_logo_pairs():
    """Alokasikan pasangan warna logo; panggil setelah start_color."""
    if curses.COLORS < 256:
        return
    n = 20
    names = list(LOGO_COLORS) + [None]
    for fg in names:
        for bg in names:
            curses.init_pair(n, LOGO_COLORS[fg] if fg else -1,
                             LOGO_COLORS[bg] if bg else -1)
            LOGO_PAIRS[(fg, bg)] = n
            n += 1


def _sample_class(x0, x1, y0, y1):
    counts = [0, 0, 0, 0]
    for y in range(y0, y1):
        for x in range(x0, x1):
            counts[_LOGO_GRID[y][x]] += 1
    total = max(1, (x1 - x0) * (y1 - y0))
    if counts[3] / total >= 0.22:
        return "rim"
    if (counts[1] + counts[3]) / total >= 0.35:
        frac = y0 / _LOGO_H
        return "dark" if frac < 0.38 else "mid" if frac < 0.68 else "light"
    if counts[2] / total >= 0.35:
        return "belly"
    return None


def logo_block_lines(cols):
    """Baris logo blok berwarna: list of list of (teks, (fg, bg))."""
    if cols in _LOGO_BLOCK_CACHE:
        return _LOGO_BLOCK_CACHE[cols]
    rows = max(6, round(cols * _LOGO_H / _LOGO_W * 0.5))
    sub = rows * 2
    out = []
    for r in range(rows):
        cells = []
        for c in range(cols):
            x0 = c * _LOGO_W // cols
            x1 = max(x0 + 1, (c + 1) * _LOGO_W // cols)
            halves = []
            for half in (0, 1):
                sy = r * 2 + half
                y0 = sy * _LOGO_H // sub
                y1 = max(y0 + 1, (sy + 1) * _LOGO_H // sub)
                halves.append(_sample_class(x0, x1, y0, y1))
            top, bot = halves
            if top is None and bot is None:
                cells.append((" ", (None, None)))
            elif bot is None:
                cells.append(("▀", (top, None)))
            elif top is None:
                cells.append(("▄", (bot, None)))
            elif top == bot:
                cells.append(("█", (top, None)))
            else:
                cells.append(("▀", (top, bot)))
        runs = []
        for ch, key in cells:
            if runs and runs[-1][1] == key:
                runs[-1][0] += ch
            else:
                runs.append([ch, key])
        while runs and runs[-1][0].strip() == "":
            runs.pop()
        out.append([(t, k) for t, k in runs])
    _LOGO_BLOCK_CACHE[cols] = out
    return out


def est_tokens(text: str) -> int:
    return max(1, len(text) // 4)


class OrcaUI:
    def __init__(self, stdscr):
        self.scr = stdscr
        self.mode = "build"               # "build" | "plan"
        self.model = "belum setup"
        self.folder = Path.cwd()
        self.messages = []                # (kind, text) kind: user/ai/tool/sys/err/perm
        self.context_files = []
        self.buf = ""
        self.cursor = 0
        self.input_offset = 0
        self.history = []
        self.hist_idx = None
        self.palette_idx = 0
        self.tokens_in = 0
        self.tokens_out = 0
        self.stream = None                # dict saat jawaban simulasi mengalir
        self.perm_wait = None             # dict saat menunggu izin y/n/a
        self.started = time.time()
        self._welcome()

    # ---------------------------------------------------------- isi awal
    def _welcome(self):
        self.add("sys", "Selamat datang di Orca Agent — UI prototype.")
        self.add("sys", "Prompt keamanan tertanam di CLI, dibaca AI di awal chat.")
        self.add("sys", "Ketik / untuk menu · /plan rencana · /build eksekusi.")

    def add(self, kind, text):
        self.messages.append([kind, text])

    # ---------------------------------------------------------- gambar
    def draw(self):
        scr = self.scr
        h, w = scr.getmaxyx()
        scr.erase()
        if h < 9 or w < 30:
            scr.addstr(0, 0, "Layar terlalu kecil untuk Orca."[: w - 1])
            scr.refresh()
            return

        # Layout dihitung ulang dari ukuran layar saat ini, jadi
        # resize Termux (font diperbesar/diperkecil, rotasi, split
        # screen) tidak mengacaukan tampilan.
        header_h = 3 if h >= 15 else 1
        input_y = h - 4                 # kotak input 3 baris + status 1 baris
        palette = self.palette_items()
        # Menu / tidak boleh memakan area chat sampai habis.
        pal_h = max(0, min(7, len(palette), input_y - header_h - 3))
        chat_top = header_h
        chat_bottom = input_y - pal_h

        self._draw_header(w, header_h)
        self._draw_chat(chat_top, chat_bottom, w, h)
        if pal_h:
            self._draw_palette(palette, input_y - pal_h, pal_h, w)
        self._draw_input(input_y, w)
        self._draw_status(h - 1, w)
        scr.refresh()

    def _put(self, y, x, text, attr=0):
        h, w = self.scr.getmaxyx()
        if y < 0 or y >= h or x >= w:
            return
        text = text[: max(0, w - x - 1)]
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
            self._put(1, 1, f"model: {self.model}   folder: {folder}", curses.color_pair(C_DIM))
            self._put(2, 0, "─" * (w - 1), curses.color_pair(C_DIM))

    def _logo_cols(self, w, h):
        """Lebar logo mengikuti layar; 0 = sembunyikan di layar mungil."""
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
        """Semua baris chat yang sudah di-wrap.

        Tiap baris: (prefix, attr_prefix, segmen, attr_segmen);
        segmen logo berupa list run (teks, attr) berwarna.
        """
        lines = []
        cols = self._logo_cols(w, h)
        if cols:
            level_attr = {
                3: curses.color_pair(C_USER) | curses.A_BOLD,
                2: curses.color_pair(C_USER),
                1: curses.color_pair(C_ACCENT),
                0: curses.color_pair(C_DIM),
            }
            indent = " " * max(0, (w - cols) // 2 - 1)
            if LOGO_PAIRS:
                for runs in logo_block_lines(cols):
                    lines.append((indent, 0,
                                  [(t, curses.color_pair(LOGO_PAIRS[k])) for t, k in runs], 0))
            else:
                for runs in logo_lines(cols):
                    lines.append((indent, 0, [(t, level_attr[lv]) for t, lv in runs], 0))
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
            prefix, attr = styles.get(kind, ("  ", 0))
            body_attr = curses.color_pair(C_USER) if kind == "ai" else attr
            body_w = max(10, w - len(prefix) - 2)
            first = True
            for para in text.split("\n"):
                wrapped = textwrap.wrap(para, body_w) or [""]
                for seg in wrapped:
                    lines.append((prefix if first else " " * len(prefix), attr, seg, body_attr))
                    first = False
            if kind in ("user", "ai"):
                lines.append(("", 0, "", 0))
        if self.stream and self.stream.get("thinking"):
            frame = SPINNER[int(time.time() * 10) % len(SPINNER)]
            lines.append((f"{frame} ", curses.color_pair(C_ACCENT),
                          "Orca berpikir…", curses.color_pair(C_DIM)))
        return lines

    def _draw_chat(self, top, bottom, w, h):
        lines = self._wrapped_lines(w, h)
        visible = lines[-(bottom - top):] if bottom > top else []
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

    def palette_items(self):
        if not self.buf.startswith("/") or " " in self.buf:
            return []
        return [(c, d) for c, d in COMMANDS if c.startswith(self.buf)]

    def _draw_palette(self, items, y0, pal_h, w):
        self.palette_idx = max(0, min(self.palette_idx, len(items) - 1))
        start = max(0, min(self.palette_idx - pal_h + 1, len(items) - pal_h))
        for row, i in enumerate(range(start, start + pal_h)):
            cmd, desc = items[i]
            attr = curses.A_REVERSE if i == self.palette_idx else 0
            line = f" {cmd:<10} {desc}"
            self._put(y0 + row, 1, line.ljust(w - 3), attr)

    def _draw_input(self, y, w):
        mode_attr = curses.color_pair(C_BUILD if self.mode == "build" else C_PLAN)
        self._put(y, 1, "╭" + "─" * (w - 4) + "╮", mode_attr)
        self._put(y + 1, 1, "│", mode_attr)
        self._put(y + 1, w - 2, "│", mode_attr)
        prompt = "> "
        self._put(y + 1, 3, prompt, curses.color_pair(C_ACCENT) | curses.A_BOLD)
        avail = max(4, w - 8)
        if self.cursor < self.input_offset:
            self.input_offset = self.cursor
        if self.cursor > self.input_offset + avail:
            self.input_offset = self.cursor - avail
        self.input_offset = max(0, min(self.input_offset, max(0, len(self.buf) - avail)))
        if self.cursor < self.input_offset:
            self.input_offset = self.cursor
        view = self.buf[self.input_offset:self.input_offset + avail]
        self._put(y + 1, 3 + len(prompt), view)
        self._put(y + 2, 1, "╰" + "─" * (w - 4) + "╯", mode_attr)
        # kursor
        cx = 3 + len(prompt) + (self.cursor - self.input_offset)
        try:
            self.scr.move(y + 1, min(cx, w - 3))
        except curses.error:
            pass

    def _draw_status(self, y, w):
        badge = " BUILD " if self.mode == "build" else " PLAN "
        badge_attr = curses.color_pair(C_BADGE_B if self.mode == "build" else C_BADGE_P) | curses.A_BOLD
        self._put(y, 1, badge, badge_attr)
        total = self.tokens_in + self.tokens_out
        live = " · mengalir…" if self.stream else ""
        if w >= 95:
            status = (f"  token in {self.tokens_in} · out {self.tokens_out} · total {total}{live}"
                      f"   / menu · Ctrl+C batal · Ctrl+D keluar")
        elif w >= 62:
            status = f"  in {self.tokens_in} · out {self.tokens_out} · total {total}{live}  / menu · ^C batal"
        else:
            status = f"  in {self.tokens_in} · out {self.tokens_out} · tot {total}"
        self._put(y, 1 + len(badge), status, curses.color_pair(C_DIM))

    # ---------------------------------------------------------- perintah
    def run_command(self, text):
        parts = text.split()
        cmd = parts[0].lower()
        arg = text[len(parts[0]):].strip()

        if cmd == "/exit":
            return False
        elif cmd == "/plan":
            self.mode = "plan"
            self.add("sys", "Mode PLAN — read-only. Orca hanya membaca dan menyusun rencana.")
        elif cmd == "/build":
            self.mode = "build"
            self.add("sys", "Mode BUILD — Orca boleh mengedit dan menjalankan perintah, dengan izinmu.")
        elif cmd == "/help":
            self.add("ai", "Perintah Orca:")
            for c, d in COMMANDS:
                self.add("tool", f"{c:<10} {d}")
        elif cmd == "/tools":
            self.add("ai", "Tool bawaan agent:")
            for t in TOOLS:
                self.add("tool", t)
        elif cmd == "/tokens":
            total = self.tokens_in + self.tokens_out
            self.add("ai", f"Token sesi ini — in: {self.tokens_in} · out: {self.tokens_out} · total: {total}")
        elif cmd == "/status":
            self.add("ai", f"Mode: {self.mode.upper()} · model: {self.model} · folder: {self.folder} · "
                           f"file konteks: {len(self.context_files)} · token total: {self.tokens_in + self.tokens_out}")
        elif cmd == "/model":
            if arg:
                self.model = arg
                self.add("sys", f"Model diganti ke {arg} (tampilan UI; API belum terhubung).")
            else:
                self.add("ai", f"Model sekarang: {self.model}. Ganti dengan /model <nama>.")
        elif cmd == "/add":
            if not arg:
                self.add("err", "Pakai: /add <file>")
            elif not (self.folder / arg).is_file():
                self.add("err", f"File tidak ditemukan: {arg}")
            elif arg in self.context_files:
                self.add("sys", f"{arg} sudah ada di konteks.")
            else:
                self.context_files.append(arg)
                self.add("sys", f"Ditambahkan ke konteks: {arg}")
        elif cmd == "/drop":
            if arg in self.context_files:
                self.context_files.remove(arg)
                self.add("sys", f"Dikeluarkan dari konteks: {arg}")
            else:
                self.add("err", f"{arg or '(kosong)'} tidak ada di konteks.")
        elif cmd == "/ls":
            if self.context_files:
                self.add("ai", "File di konteks:")
                for f in self.context_files:
                    self.add("tool", f)
            else:
                self.add("ai", "Belum ada file di konteks. Tambahkan dengan /add <file>.")
        elif cmd == "/map":
            self.add("ai", f"Repo map {self.folder.name}/ (pratinjau UI):")
            try:
                entries = sorted(p.name + ("/" if p.is_dir() else "")
                                   for p in self.folder.iterdir() if not p.name.startswith("."))
            except OSError:
                entries = []
            for e in entries[:15]:
                self.add("tool", e)
            if len(entries) > 15:
                self.add("tool", f"… dan {len(entries) - 15} lainnya")
            if not entries:
                self.add("tool", "(folder kosong)")
        elif cmd == "/new":
            self.messages = []
            self.tokens_in = self.tokens_out = 0
            self._welcome()
        elif cmd == "/clear":
            self.messages = []
        elif cmd == "/history":
            users = [t for k, t in self.messages if k == "user"]
            if users:
                self.add("ai", "Pesanmu di sesi ini:")
                for u in users[-10:]:
                    self.add("tool", u[:70])
            else:
                self.add("ai", "Belum ada riwayat.")
        elif cmd == "/compact":
            self.add("sys", "Riwayat dirangkum (simulasi UI). Token konteks dipangkas.")
        elif cmd == "/save":
            if not arg:
                self.add("err", "Pakai: /save <file.md>")
            else:
                out = []
                for kind, t in self.messages:
                    if kind in ("user", "ai"):
                        out.append(f"**{'Kamu' if kind == 'user' else 'Orca'}:**\n\n{t}\n")
                try:
                    Path(arg).expanduser().write_text("\n---\n\n".join(out), encoding="utf-8")
                    self.add("sys", f"Percakapan tersimpan ke {arg}")
                except OSError as e:
                    self.add("err", f"Gagal menyimpan: {e}")
        elif cmd == "/cd":
            if not arg:
                self.add("ai", f"Folder proyek sekarang: {self.folder}")
            else:
                target = (self.folder / arg).expanduser() if not arg.startswith(("~", "/")) \
                    else Path(arg).expanduser()
                target = target.resolve()
                if target.is_dir():
                    self.folder = target
                    self.context_files = []
                    self.add("sys", f"Pindah ke folder proyek: {target}")
                    self.add("sys", "Lampiran file lama dilepas (beda proyek).")
                else:
                    self.add("err", f"Folder tidak ditemukan: {arg}")
        elif cmd in ("/diff", "/undo", "/commit", "/git", "/run", "/test"):
            self.add("sys", f"{cmd} — bagian mesin agent, menyusul setelah UI ini disetujui.")
        else:
            self.add("err", f"Perintah tidak dikenal: {cmd}. Ketik /help")
        return True

    # ---------------------------------------------------------- simulasi jawaban
    def start_demo(self, text):
        self.tokens_in += est_tokens(text) + 120   # + prompt keamanan & konteks
        wants_edit = any(k in text.lower() for k in
                         ("buat", "edit", "ubah", "fix", "perbaiki", "tambah", "tulis"))
        now = time.time()
        events = [(now + 0.9, "tool", "Read(contoh.py) — 42 baris"),
                  (now + 1.5, "tool", "Grep(\"def main\") — 3 hasil")]
        if wants_edit and self.mode == "build":
            events.append((now + 2.1, "perm", None))
            answer = ("Selesai. File sudah kuubah sesuai permintaanmu, dan checkpoint "
                      "tersimpan — kalau hasilnya tidak cocok, /undo mengembalikannya. "
                      "Ini masih simulasi UI; mesin AI aslinya menyusul.")
        elif wants_edit and self.mode == "plan":
            answer = ("Ini mode PLAN, jadi aku tidak mengubah apa pun. Rencananya: "
                      "1) baca file terkait, 2) buat checkpoint, 3) edit seperlunya, "
                      "4) jalankan test. Pindah ke /build kalau mau dieksekusi.")
        else:
            answer = ("Halo, aku Orca. Ini tampilan UI-nya — jawaban model asli nanti "
                      "mengalir di sini kata demi kata, lengkap dengan tool call dan "
                      "token real-time di status bar bawah, seperti yang sedang kamu lihat.")
        self.stream = {"thinking": True, "events": events, "answer": answer,
                       "words": answer.split(" "), "shown": 0, "next_word": None,
                       "ai_idx": None}

    def tick_stream(self):
        st = self.stream
        if not st:
            return
        now = time.time()
        while st["events"] and st["events"][0][0] <= now:
            _, kind, payload = st["events"].pop(0)
            if kind == "tool":
                self.add("tool", payload)
            elif kind == "perm":
                self.add("perm", "Izinkan Orca mengedit contoh.py?")
                self.add("diff_del", "- print(\"halo\")")
                self.add("diff_add", "+ print(\"halo dari Orca\")")
                self.add("perm", "[y] ya   [n] tidak   [a] selalu untuk sesi ini")
                self.perm_wait = {"since": now}
                st["thinking"] = False
                return
        if st["events"] or self.perm_wait:
            return
        if st["next_word"] is None:
            st["thinking"] = False
            st["next_word"] = now
            self.add("ai", "")
            st["ai_idx"] = len(self.messages) - 1
        if now >= st["next_word"] and st["shown"] < len(st["words"]):
            st["shown"] += 1
            self.messages[st["ai_idx"]][1] = " ".join(st["words"][:st["shown"]])
            self.tokens_out += 1
            st["next_word"] = now + 0.045
        if st["shown"] >= len(st["words"]):
            self.stream = None

    def answer_permission(self, key):
        label = {"y": "ya", "n": "tidak", "a": "selalu"}[key]
        self.add("sys", f"Izin: {label}" + (" — edit diterapkan (simulasi)." if key in "ya"
                                             else " — edit dibatalkan."))
        self.perm_wait = None
        if self.stream:
            self.stream["thinking"] = True

    # ---------------------------------------------------------- input
    def submit(self):
        text = self.buf.strip()
        self.buf = ""
        self.cursor = 0
        self.hist_idx = None
        if not text:
            return True
        self.history.append(text)
        if text.startswith("/"):
            return self.run_command(text)
        self.add("user", text)
        self.start_demo(text)
        return True

    def handle_key(self, key):
        """Kembalikan False untuk keluar."""
        if self.perm_wait:
            if isinstance(key, str) and key.lower() in ("y", "n", "a"):
                self.answer_permission(key.lower())
            return True

        palette = self.palette_items()

        if key == curses.KEY_RESIZE:
            return True
        if key in (3,):                      # Ctrl+C
            if self.stream:
                self.stream = None
                self.add("sys", "[dibatalkan]")
            else:
                self.buf = ""
                self.cursor = 0
            return True
        if key == 4:                         # Ctrl+D
            return False if not self.buf else True
        if key == 27:                        # Esc
            self.buf = ""
            self.cursor = 0
            return True
        if key in (curses.KEY_ENTER, 10, 13):
            if palette:
                exact = [c for c, _ in palette if c == self.buf]
                if not exact:
                    self.buf = palette[self.palette_idx][0] + " "
                    self.cursor = len(self.buf)
                    return True
            return self.submit()
        if key == 9:                         # Tab: lengkapi perintah
            if palette:
                self.buf = palette[self.palette_idx][0] + " "
                self.cursor = len(self.buf)
            return True
        if key == curses.KEY_UP:
            if palette:
                self.palette_idx = max(0, self.palette_idx - 1)
            elif self.history:
                self.hist_idx = (len(self.history) - 1 if self.hist_idx is None
                                 else max(0, self.hist_idx - 1))
                self.buf = self.history[self.hist_idx]
                self.cursor = len(self.buf)
            return True
        if key == curses.KEY_DOWN:
            if palette:
                self.palette_idx = min(len(palette) - 1, self.palette_idx + 1)
            elif self.hist_idx is not None:
                self.hist_idx += 1
                if self.hist_idx >= len(self.history):
                    self.hist_idx = None
                    self.buf = ""
                else:
                    self.buf = self.history[self.hist_idx]
                self.cursor = len(self.buf)
            return True
        if key == curses.KEY_LEFT:
            self.cursor = max(0, self.cursor - 1)
            return True
        if key == curses.KEY_RIGHT:
            self.cursor = min(len(self.buf), self.cursor + 1)
            return True
        if key in (curses.KEY_HOME, 1):      # Home / Ctrl+A
            self.cursor = 0
            return True
        if key in (curses.KEY_END, 5):       # End / Ctrl+E
            self.cursor = len(self.buf)
            return True
        if key == 21:                        # Ctrl+U
            self.buf = self.buf[self.cursor:]
            self.cursor = 0
            return True
        if key == 11:                        # Ctrl+K
            self.buf = self.buf[:self.cursor]
            return True
        if key in (curses.KEY_BACKSPACE, 127, 8):
            if self.cursor > 0:
                self.buf = self.buf[:self.cursor - 1] + self.buf[self.cursor:]
                self.cursor -= 1
                self.palette_idx = 0
            return True
        if key == curses.KEY_DC:
            self.buf = self.buf[:self.cursor] + self.buf[self.cursor + 1:]
            return True
        if isinstance(key, str) and key.isprintable():
            self.buf = self.buf[:self.cursor] + key + self.buf[self.cursor:]
            self.cursor += 1
            self.palette_idx = 0
            return True
        return True

    def run(self):
        self.scr.timeout(40)
        while True:
            self.tick_stream()
            self.draw()
            try:
                key = self.scr.get_wch()
            except curses.error:
                continue
            if isinstance(key, str) and len(key) == 1 and ord(key) < 32:
                key = ord(key)
            if not self.handle_key(key):
                break


def main(stdscr):
    curses.curs_set(1)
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
    # C_DIM dibuat redup lewat A_DIM saat menggambar status/header sederhana:
    OrcaUI(stdscr).run()


if __name__ == "__main__":
    if not sys.stdout.isatty():
        print("Orca UI butuh terminal interaktif (jalankan di Termux: orca).")
        sys.exit(1)
    try:
        curses.wrapper(main)
    except KeyboardInterrupt:
        pass
    print("Sampai jumpa dari Orca.")
