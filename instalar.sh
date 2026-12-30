#!/bin/sh
# Instala Hilván para tu usuario, sin sudo y sin necesitar Python ni otras bibliotecas.
#   curl -fsSL https://raw.githubusercontent.com/Nakusuo/hilvan/main/instalar.sh | sh
# Para quitarlo:   ~/.local/share/hilvan/instalar.sh --quitar
set -eu
URL="https://github.com/Nakusuo/hilvan/releases/latest/download/hilvan-linux-x86_64.tar.gz"
DATOS="${XDG_DATA_HOME:-$HOME/.local/share}"
DEST="$DATOS/hilvan"
BIN="$HOME/.local/bin/hilvan"
MENU="$DATOS/applications/hilvan.desktop"
ICONO="$DATOS/icons/hicolor/256x256/apps/hilvan.png"

if [ "${1:-}" = "--quitar" ]; then
  rm -rf "$DEST"; rm -f "$BIN" "$MENU" "$ICONO"
  echo "Hilván desinstalado. Tus diseños no se tocaron."
  exit 0
fi
if [ "$(uname -s)" != "Linux" ] || [ "$(uname -m)" != "x86_64" ]; then
  echo "Este instalador es para Linux en PC de 64 bits (x86_64). Tu equipo: $(uname -s) $(uname -m)." >&2
  exit 1
fi

T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
AQUI=""
[ -f "$0" ] && AQUI="$(dirname "$(readlink -f "$0")")"
if [ -n "$AQUI" ] && [ -x "$AQUI/python/bin/python3" ] && [ "$AQUI" != "$DEST" ]; then
  ORIGEN="$AQUI"                      # se ejecuta desde el paquete ya descargado
else
  echo "Descargando Hilván…"
  if command -v curl >/dev/null 2>&1; then curl -fL --progress-bar -o "$T/h.tar.gz" "$URL"
  elif command -v wget >/dev/null 2>&1; then wget -O "$T/h.tar.gz" "$URL"
  else echo "Hace falta curl o wget para descargar." >&2; exit 1
  fi
  tar xzf "$T/h.tar.gz" -C "$T"
  ORIGEN="$T/hilvan-linux-x86_64"
fi

echo "Instalando…"
mkdir -p "$DATOS" "$(dirname "$BIN")" "$(dirname "$MENU")" "$(dirname "$ICONO")"
rm -rf "$DEST.nuevo"
cp -r "$ORIGEN" "$DEST.nuevo"         # se cambia solo cuando ya está completo
rm -rf "$DEST"; mv "$DEST.nuevo" "$DEST"
ln -sf "$DEST/hilvan" "$BIN"
cp "$DEST/icono.png" "$ICONO"
sed "s|^Exec=.*|Exec=\"$DEST/hilvan\" %f|; s|^Icon=.*|Icon=$ICONO|" "$DEST/hilvan.desktop" > "$MENU"
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$(dirname "$MENU")" >/dev/null 2>&1 || true
echo "Listo: Hilván $(cat "$DEST/VERSION"). Ábrelo desde el menú de aplicaciones o con: $BIN"
