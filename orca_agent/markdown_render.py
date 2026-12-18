"""Render markdown jawaban AI untuk terminal, gaya Claude Code.

Blok code (```) dipisah dari teks biasa dengan bingkai dan
syntax highlighting berwarna. Teks biasa: inline `code`,
**bold**, dan heading ikut berwarna.

Hasil: list baris (kind, runs)
  kind: "text" | "code" | "code_head" | "code_foot" | "blank"
  runs: list (teks, style) — style dipetakan ke warna oleh CLI.
"""

import re

KEYWORDS = {
    # Python
    "def", "class", "return", "if", "elif", "else", "for", "while",
    "import", "from", "as", "with", "try", "except", "finally",
    "raise", "pass", "break", "continue", "lambda", "yield", "async",
    "await", "global", "nonlocal", "assert", "del", "in", "is", "not",
    "and", "or", "None", "True", "False", "self",
    # JS/TS/Kotlin/Java/C
    "function", "const", "let", "var", "new", "this", "typeof",
    "instanceof", "switch", "case", "default", "do", "void", "int",
    "long", "float", "double", "bool", "boolean", "char", "public",
    "private", "protected", "static", "final", "fun", "val", "object",
    "interface", "extends", "implements", "package", "namespace",
    "struct", "enum", "typedef", "sizeof", "null", "true", "false",
    "undefined", "export", "require", "echo", "then", "fi", "done",
    "esac", "local", "export",
}

_TOKEN_RE = re.compile(
    r"(?P<comment>\#.*$|//.*$|/\*.*?\*/)"
    r"|(?P<string>'(?:\\.|[^'\\])*'|\"(?:\\.|[^\"\\])*\"|`(?:\\.|[^`\\])*`)"
    r"|(?P<decorator>@\w+)"
    r"|(?P<number>\b\d+(?:\.\d+)?\b)"
    r"|(?P<word>[A-Za-z_]\w*)"
    r"|(?P<other>.)",
    re.MULTILINE,
)


def highlight_code_line(line: str):
    """Pecah satu baris code jadi run (teks, style)."""
    runs = []
    pos = 0
    for m in _TOKEN_RE.finditer(line):
        if m.start() > pos:
            runs.append((line[pos:m.start()], "code"))
        kind = m.lastgroup
        text = m.group()
        if kind == "word":
            after = line[m.end():m.end() + 1]
            if text in KEYWORDS:
                style = "keyword"
            elif after == "(":
                style = "func"
            elif text[:1].isupper():
                style = "type"
            else:
                style = "code"
            runs.append((text, style))
        elif kind in ("comment", "string", "number", "decorator"):
            runs.append((text, kind))
        else:
            runs.append((text, "code"))
        pos = m.end()
    if pos < len(line):
        runs.append((line[pos:], "code"))
    # gabungkan run sejenis bersebelahan
    merged = []
    for text, style in runs:
        if merged and merged[-1][1] == style:
            merged[-1] = (merged[-1][0] + text, style)
        else:
            merged.append((text, style))
    return merged or [("", "code")]


_INLINE_RE = re.compile(r"(`[^`]+`|\*\*[^*]+\*\*)")


def _inline_runs(text: str, base_style="text"):
    runs = []
    for part in _INLINE_RE.split(text):
        if not part:
            continue
        if part.startswith("`") and part.endswith("`") and len(part) > 2:
            runs.append((part[1:-1], "inline_code"))
        elif part.startswith("**") and part.endswith("**") and len(part) > 4:
            runs.append((part[2:-2], "bold"))
        else:
            runs.append((part, base_style))
    return runs


def _wrap_runs(runs, width):
    """Wrap run berstyle jadi baris-baris selebar width."""
    # pecah jadi kata (dengan spasi penutup) per style
    words = []
    for text, style in runs:
        for piece in re.findall(r"\S+\s*|\s+", text):
            words.append((piece, style))
    lines = []
    current = []
    length = 0
    for piece, style in words:
        stripped = piece.rstrip()
        add = len(stripped) if current else len(piece.lstrip())
        if current and length + 1 + len(stripped) > width and stripped:
            lines.append(current)
            current = []
            length = 0
            piece = piece.lstrip()
            stripped = piece.rstrip()
        if not current and not stripped:
            continue
        current.append((piece, style))
        length += add if length == 0 else 1 + len(stripped) \
            if False else len(piece.rstrip()) + (1 if length else 0)
        # hitung ulang panjang baris dari isi sebenarnya
        length = sum(len(t.rstrip()) for t, _ in current) + \
            max(0, len(current) - 1)
    if current:
        lines.append(current)
    # rapikan spasi ekor tiap baris
    out = []
    for line in lines:
        line = [(t, s) for t, s in line]
        while line and not line[-1][0].strip():
            line.pop()
        if line:
            text, style = line[-1]
            line[-1] = (text.rstrip(), style)
        out.append(line or [("", "text")])
    return out or [[("", "text")]]


def render_markdown(text: str, width: int):
    """Render teks markdown jadi baris siap gambar."""
    width = max(16, width)
    out = []
    in_code = False
    for raw in text.split("\n"):
        stripped = raw.strip()
        if stripped.startswith("```"):
            if in_code:
                out.append(("code_foot", [("╰─", "code_border")]))
                in_code = False
            else:
                lang = stripped[3:].strip()
                label = f"╭─ {lang}" if lang else "╭─ code"
                out.append(("code_head", [(label, "code_border")]))
                in_code = True
            continue
        if in_code:
            # code tidak di-wrap kata; potong keras per lebar
            code_width = max(8, width - 2)
            chunks = [raw[i:i + code_width]
                      for i in range(0, max(1, len(raw)), code_width)]
            for chunk in chunks:
                out.append(("code", highlight_code_line(chunk)))
            continue
        if not stripped:
            out.append(("blank", [("", "text")]))
            continue
        heading = re.match(r"^(#{1,6})\s+(.*)$", stripped)
        if heading:
            for line in _wrap_runs(_inline_runs(heading.group(2), "heading"),
                                   width):
                out.append(("text", line))
            continue
        for line in _wrap_runs(_inline_runs(raw), width):
            out.append(("text", line))
    if in_code:
        out.append(("code_foot", [("╰─", "code_border")]))
    return out
