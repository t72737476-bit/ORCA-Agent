"""Editor blok pesan: paste multi-baris dan hapus teks.

Murni logika teks (tanpa curses) supaya bisa dites.
Buffer bisa banyak baris; kursor adalah indeks karakter.
"""


class InputEditor:
    def __init__(self):
        self.buf = ""
        self.cursor = 0

    def clear(self):
        self.buf = ""
        self.cursor = 0

    def set(self, text: str):
        self.buf = text
        self.cursor = len(text)

    def insert(self, text: str):
        """Sisipkan teks ketikan/paste di posisi kursor."""
        text = text.replace("\r\n", "\n").replace("\r", "\n")
        self.buf = self.buf[:self.cursor] + text + self.buf[self.cursor:]
        self.cursor += len(text)

    def backspace(self):
        if self.cursor > 0:
            self.buf = self.buf[:self.cursor - 1] + self.buf[self.cursor:]
            self.cursor -= 1

    def delete(self):
        if self.cursor < len(self.buf):
            self.buf = self.buf[:self.cursor] + self.buf[self.cursor + 1:]

    def delete_word_before(self):
        """Ctrl+W: hapus satu kata sebelum kursor."""
        i = self.cursor
        while i > 0 and self.buf[i - 1] in " \t\n":
            i -= 1
        while i > 0 and self.buf[i - 1] not in " \t\n":
            i -= 1
        self.buf = self.buf[:i] + self.buf[self.cursor:]
        self.cursor = i

    def delete_to_start(self):
        """Ctrl+U: hapus dari awal sampai kursor."""
        self.buf = self.buf[self.cursor:]
        self.cursor = 0

    def delete_to_end(self):
        """Ctrl+K: hapus dari kursor sampai akhir."""
        self.buf = self.buf[:self.cursor]

    def move_left(self):
        self.cursor = max(0, self.cursor - 1)

    def move_right(self):
        self.cursor = min(len(self.buf), self.cursor + 1)

    def move_word_left(self):
        i = self.cursor
        while i > 0 and self.buf[i - 1] in " \t\n":
            i -= 1
        while i > 0 and self.buf[i - 1] not in " \t\n":
            i -= 1
        self.cursor = i

    def move_word_right(self):
        i, n = self.cursor, len(self.buf)
        while i < n and self.buf[i] in " \t\n":
            i += 1
        while i < n and self.buf[i] not in " \t\n":
            i += 1
        self.cursor = i

    def move_home(self):
        """Ctrl+A: ke awal baris saat ini."""
        self.cursor = self.buf.rfind("\n", 0, self.cursor) + 1

    def move_end(self):
        """Ctrl+E: ke akhir baris saat ini."""
        nxt = self.buf.find("\n", self.cursor)
        self.cursor = len(self.buf) if nxt == -1 else nxt

    def move_up(self):
        lines = self.buf[:self.cursor].split("\n")
        if len(lines) < 2:
            self.cursor = 0
            return
        col = len(lines[-1])
        prev_start = self.cursor - col - 1 - len(lines[-2])
        self.cursor = prev_start + min(col, len(lines[-2]))

    def move_down(self):
        before = self.buf[:self.cursor]
        col = len(before) - (before.rfind("\n") + 1)
        nxt = self.buf.find("\n", self.cursor)
        if nxt == -1:
            self.cursor = len(self.buf)
            return
        line_end = self.buf.find("\n", nxt + 1)
        if line_end == -1:
            line_end = len(self.buf)
        self.cursor = min(nxt + 1 + col, line_end)

    @property
    def is_multiline(self):
        return "\n" in self.buf


def extract_bracketed_paste(chars):
    """Ambil isi paste dari urutan karakter setelah ESC [ 200 ~.

    chars: iterator karakter berikutnya. Berhenti di ESC [ 201 ~.
    Kembalikan teks paste.
    """
    out = []
    tail = ""
    for ch in chars:
        tail += ch
        if tail.endswith("\x1b[201~"):
            return ("".join(out) + tail)[: -len("\x1b[201~")]
        if len(tail) > 8:
            out.append(tail[:-8])
            tail = tail[-8:]
    return "".join(out) + tail
