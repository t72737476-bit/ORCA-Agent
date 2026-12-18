#!/usr/bin/env bash
# Installer Orca Agent.
#
# Install langsung dari GitHub:
#   curl -fsSL https://raw.githubusercontent.com/t72737476-bit/ORCA-Agent/main/orca.sh | bash
#
# Atau dari clone lokal:
#   bash orca.sh
set -e

REPO_TARBALL="https://codeload.github.com/t72737476-bit/ORCA-Agent/tar.gz/refs/heads/main"

# --- cari sumber: lokal (clone) atau unduh dari GitHub ---
SCRIPT_DIR="$(cd "$(dirname "$0")" 2>/dev/null && pwd || echo .)"
SRC_DIR=""
TMP_DIR=""
if [ -f "$SCRIPT_DIR/orca_agent/cli.py" ] && [ -f "$SCRIPT_DIR/orca.py" ]; then
  SRC_DIR="$SCRIPT_DIR"
else
  echo "Mengunduh Orca Agent dari GitHub..."
  TMP_DIR="$(mktemp -d)"
  trap 'rm -rf "$TMP_DIR"' EXIT
  if command -v curl >/dev/null 2>&1; then
    curl -fsSL "$REPO_TARBALL" -o "$TMP_DIR/orca.tar.gz"
  elif command -v wget >/dev/null 2>&1; then
    wget -q "$REPO_TARBALL" -O "$TMP_DIR/orca.tar.gz"
  else
    echo "Butuh curl atau wget. Di Termux: pkg install curl" >&2
    exit 1
  fi
  tar -xzf "$TMP_DIR/orca.tar.gz" -C "$TMP_DIR"
  SRC_DIR="$(find "$TMP_DIR" -maxdepth 1 -type d -name 'ORCA-Agent-*' | head -1)"
  if [ -z "$SRC_DIR" ]; then
    echo "Gagal mengekstrak unduhan." >&2
    exit 1
  fi
fi

# --- Python ---
if ! command -v python3 >/dev/null 2>&1; then
  if command -v pkg >/dev/null 2>&1; then
    echo "Python belum terpasang, memasang..."
    pkg install -y python
  else
    echo "Python 3 belum terpasang. Pasang dulu, lalu ulangi." >&2
    exit 1
  fi
fi

# --- lokasi install ---
if [ -n "$PREFIX" ]; then
  INSTALL_DIR="$PREFIX/lib/orca-agent"
  BIN_DIR="$PREFIX/bin"
else
  INSTALL_DIR="$HOME/.local/lib/orca-agent"
  BIN_DIR="$HOME/.local/bin"
fi
mkdir -p "$INSTALL_DIR" "$BIN_DIR"

# --- salin program ---
rm -rf "$INSTALL_DIR/orca_agent" "$INSTALL_DIR/prompts"
cp -r "$SRC_DIR/orca_agent" "$INSTALL_DIR/"
cp -r "$SRC_DIR/prompts" "$INSTALL_DIR/" 2>/dev/null || mkdir -p "$INSTALL_DIR/prompts"
cp "$SRC_DIR/orca.py" "$SRC_DIR/orca_setup.py" "$INSTALL_DIR/"
find "$INSTALL_DIR" -name '__pycache__' -type d -exec rm -rf {} + 2>/dev/null || true

# --- tanam prompt keamanan ke dalam CLI ---
python3 - "$INSTALL_DIR" <<'PYEOF'
import pathlib, re, sys
install = pathlib.Path(sys.argv[1])
prompt_file = install / "prompts" / "security.md"
text = prompt_file.read_text(encoding="utf-8") if prompt_file.exists() else ""
text = re.sub(r"<!--.*?-->", "", text, flags=re.S).strip()
target = install / "orca_agent" / "_security_prompt.py"
target.write_text(
    '"""Prompt keamanan tertanam dari prompts/security.md saat install."""\n\n'
    f"SECURITY_PROMPT = {text!r}\n", encoding="utf-8")
print("Prompt keamanan tertanam." if text else
      "prompts/security.md masih kosong, prompt keamanan belum diisi.")
PYEOF

# --- perintah orca & orca-setup ---
cat > "$BIN_DIR/orca" <<EOF2
#!/usr/bin/env bash
exec python3 "$INSTALL_DIR/orca.py" "\$@"
EOF2
cat > "$BIN_DIR/orca-setup" <<EOF2
#!/usr/bin/env bash
exec python3 "$INSTALL_DIR/orca_setup.py" "\$@"
EOF2
chmod +x "$BIN_DIR/orca" "$BIN_DIR/orca-setup"

echo ""
echo "🐋 Orca Agent terpasang."
echo "   Perintah: $BIN_DIR/orca dan $BIN_DIR/orca-setup"
case ":$PATH:" in
  *":$BIN_DIR:"*) ;;
  *) echo "   Tambahkan ke PATH: export PATH=\"$BIN_DIR:\$PATH\"" ;;
esac
echo ""
echo "Langkah berikutnya:"
echo "  1. orca-setup    (sekali saja, isi API key)"
echo "  2. orca          (mulai chat)"
echo "Sudah pernah setup? Langsung jalankan: orca"
