"""Logo orca ASCII/blok berwarna, ukuran mengikuti layar."""

import base64
import curses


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
