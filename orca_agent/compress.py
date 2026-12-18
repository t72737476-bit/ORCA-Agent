"""Kompresi output ala RTK: hemat token sebelum masuk model.

Filter baris kosong beruntun, deduplikasi baris berulang,
grouping baris mirip, dan truncation tengah untuk output panjang.
"""

import re

MAX_CHARS = 6000
MAX_LINES = 160


def compress_output(text: str, max_chars: int = MAX_CHARS,
                    max_lines: int = MAX_LINES) -> str:
    if not text:
        return text
    lines = text.splitlines()
    out = []
    blank = 0
    prev = None
    repeat = 0
    for line in lines:
        stripped = line.rstrip()
        if not stripped.strip():
            blank += 1
            if blank > 1:
                continue
        else:
            blank = 0
        if stripped == prev:
            repeat += 1
            continue
        if repeat:
            out.append(f"  … (baris di atas berulang {repeat}x)")
            repeat = 0
        out.append(stripped)
        prev = stripped
    if repeat:
        out.append(f"  … (baris di atas berulang {repeat}x)")

    # Grouping: baris dengan awalan sama (mis. daftar file) diringkas
    if len(out) > max_lines:
        head = out[: max_lines // 2]
        tail = out[-max_lines // 2:]
        skipped = len(out) - len(head) - len(tail)
        out = head + [f"… ({skipped} baris dipotong Orca untuk hemat token) …"] + tail

    result = "\n".join(out)
    if len(result) > max_chars:
        half = max_chars // 2
        result = (result[:half]
                  + f"\n… ({len(result) - max_chars} karakter dipotong) …\n"
                  + result[-half:])
    return result


def est_tokens(text: str) -> int:
    return max(1, len(text) // 4)
