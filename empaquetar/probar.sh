#!/bin/sh
# Prueba los paquetes en un sistema recién instalado. /s = paquetes, /r = resultados
set -eu
export HOME=/root
echo "== Instalador (tar.gz)"
command -v tar >/dev/null && command -v gzip >/dev/null || zypper -nq install tar gzip >/dev/null
mkdir /t; tar xzf /s/hilvan-linux-x86_64.tar.gz -C /t
/t/hilvan-linux-x86_64/instalar.sh; rm -rf /t
~/.local/bin/hilvan --diagnostico --prueba /r/instalador
test -f ~/.local/share/applications/hilvan.desktop
~/.local/share/hilvan/instalar.sh --quitar; test ! -e ~/.local/share/hilvan
echo "== AppImage"
APPIMAGE_EXTRACT_AND_RUN=1 /s/Hilvan-x86_64.AppImage --prueba /r/appimage
if command -v dpkg >/dev/null; then
  echo "== deb"
  dpkg -i /s/hilvan_amd64.deb
  hilvan --prueba /r/deb
  dpkg -r hilvan
fi
