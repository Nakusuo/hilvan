#!/usr/bin/env bash
# Construye los paquetes de Linux: hilvan-linux-x86_64.tar.gz, hilvan_amd64.deb y Hilvan-x86_64.AppImage.
# Hace falta python3, dpkg-deb y mksquashfs.
# Uso: empaquetar/construir.sh VERSION PYTHON.tar.gz RUNTIME_APPIMAGE CARPETA_SALIDA
set -euo pipefail
VERSION="$1"; PYTHON="$(readlink -f "$2")"; RUNTIME="$(readlink -f "$3")"
mkdir -p "$4"; SALIDA="$(readlink -f "$4")"
cd "$(dirname "$(readlink -f "$0")")/.."
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
H="$T/hilvan-linux-x86_64"
mkdir -p "$H/app"

python3 empaquetar/bibliotecas.py "$T/apoyo"
tar xzf "$PYTHON" -C "$H"                     # deja $H/python
"$H/python/bin/python3" -m pip install -q --no-cache-dir --only-binary=:all: --no-compile \
  --disable-pip-version-check --root-user-action=ignore -r empaquetar/requisitos.txt
cp -r hilvan "$H/app/hilvan"
find "$H" -name __pycache__ -prune -exec rm -rf {} +
"$H/python/bin/python3" -B empaquetar/podar.py "$H" "$T/apoyo"
"$H/python/bin/python3" -m compileall -q --invalidation-mode unchecked-hash "$H/python/lib" "$H/app" || true
install -m755 empaquetar/hilvan "$H/hilvan"
install -m644 empaquetar/inicio.py empaquetar/hilvan.desktop hilvan/icono.png "$H/"
install -m755 instalar.sh "$H/instalar.sh"
echo "$VERSION" > "$H/VERSION"
chmod -R u+w,go+rX "$H"

echo "== tar.gz"
tar czf "$SALIDA/hilvan-linux-x86_64.tar.gz" --owner=0 --group=0 -C "$T" hilvan-linux-x86_64

echo "== deb"
D="$T/deb"; mkdir -p "$D/DEBIAN" "$D/opt" "$D/usr/bin" "$D/usr/share/applications" "$D/usr/share/icons/hicolor/256x256/apps"
cp -r "$H" "$D/opt/hilvan"; rm "$D/opt/hilvan/instalar.sh"
ln -s /opt/hilvan/hilvan "$D/usr/bin/hilvan"
cp empaquetar/hilvan.desktop "$D/usr/share/applications/"
cp hilvan/icono.png "$D/usr/share/icons/hicolor/256x256/apps/hilvan.png"
cat > "$D/DEBIAN/control" <<X
Package: hilvan
Version: $VERSION
Architecture: amd64
Maintainer: Nakusuo <165285786+Nakusuo@users.noreply.github.com>
Section: graphics
Priority: optional
Installed-Size: $(du -sk "$D/opt" | cut -f1)
Depends: libc6 (>= 2.31)
Homepage: https://github.com/Nakusuo/hilvan
Description: Programa de bordado
 Dibuja o importa un diseño, lo convierte en puntadas y lo exporta a la bordadora
 (DST, PES, JEF, EXP, VP3, PEC y XXX). Trae todo lo que necesita para funcionar.
X
chmod -R go-w "$D"
dpkg-deb --root-owner-group -Zxz -z6 --build "$D" "$SALIDA/hilvan_amd64.deb" >/dev/null

echo "== AppImage"
rm "$H/instalar.sh"
ln -s hilvan "$H/AppRun"; mv "$H/icono.png" "$H/hilvan.png"; ln -s hilvan.png "$H/.DirIcon"
mksquashfs "$H" "$T/fs" -root-owned -noappend -comp zstd -quiet -no-progress
cat "$RUNTIME" "$T/fs" > "$SALIDA/Hilvan-x86_64.AppImage"
chmod +x "$SALIDA/Hilvan-x86_64.AppImage"
ls -lh "$SALIDA"
