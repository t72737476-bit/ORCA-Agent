#!/data/data/com.termux/files/usr/bin/bash
# Installer Orca Agent (UI prototype) — memasang perintah `orca`
set -e
cd "$(dirname "$0")"

if ! command -v python3 >/dev/null 2>&1; then
  echo "Python belum terpasang, memasang..."
  pkg install -y python
fi

BIN_DIR="${PREFIX:-$HOME/.local}/bin"
mkdir -p "$BIN_DIR"
cp orca.py "$BIN_DIR/orca"
chmod +x "$BIN_DIR/orca"

echo "Orca terpasang: $BIN_DIR/orca"
echo "Jalankan dengan: orca"
echo "(Ini UI prototype — orca-setup dan mesin AI menyusul.)"
