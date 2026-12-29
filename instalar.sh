#!/usr/bin/env bash
# Instala Hilván en tu usuario (sin sudo). Para quitarlo: ./instalar.sh --quitar
set -euo pipefail
DEST="$HOME/.local/share/hilvan"
BIN="$HOME/.local/bin/hilvan"
MENU="$HOME/.local/share/applications/hilvan.desktop"
if [ "${1:-}" = "--quitar" ]; then
  rm -rf "$DEST" "$BIN" "$MENU"; echo "Hilván desinstalado."; exit 0
fi
cd "$(dirname "$(readlink -f "$0")")"
mkdir -p "$DEST" "$(dirname "$BIN")" "$(dirname "$MENU")"
python3 -m venv "$DEST/venv" || {
  echo "Falta el módulo venv. En Ubuntu/Debian/Mint: sudo apt install python3-venv"; exit 1; }
"$DEST/venv/bin/pip" install -r requirements.txt
rm -rf "$DEST/hilvan"; cp -r hilvan "$DEST/hilvan"
cat > "$BIN" <<X
#!/usr/bin/env bash
export PYTHONPATH="$DEST"
exec "$DEST/venv/bin/python" -m hilvan "\$@"
X
chmod +x "$BIN"
cat > "$MENU" <<X
[Desktop Entry]
Type=Application
Name=Hilván
Comment=Digitalizador de bordado
Exec="$BIN" %f
Icon=applications-graphics
Categories=Graphics;
X
echo "Listo. Abre Hilván desde el menú de aplicaciones o con: $BIN"
