"""Descarga de Ubuntu 20.04 las bibliotecas de apoyo. Son antiguas a propósito: así sirven en más sistemas.

Uso: python3 bibliotecas.py CARPETA
"""
import gzip
import hashlib
import os
import re
import subprocess
import sys
import urllib.request

MIRROR = "http://archive.ubuntu.com/ubuntu/"
WANT = """libxcb-cursor0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 libxcb-randr0 libxcb-render-util0 libxcb-shape0
libxcb-sync1 libxcb-util1 libxcb-xfixes0 libxcb-xinerama0 libxcb-xkb1 libxcb-shm0 libxcb-render0 libxcb-glx0 libzstd1 libxkbcommon-x11-0
libx11-xcb1 libegl1 libgl1 libopengl0 libfontconfig1 libfreetype6 libdbus-1-3 libglib2.0-0 libwayland-client0
libwayland-cursor0 libwayland-egl1 libstdc++6 libgcc-s1 zlib1g libcrypt1 libbz2-1.0""".split()
# la glibc es siempre la del sistema; los controladores gráficos, también
SKIP = re.compile(r"^(libc6|libc-bin|debconf.*|libgl1-mesa-dri|libglx-mesa0|libegl-mesa0|libgbm1|libllvm.*|libdrm.*"
                  r"|fontconfig-config|ucf|fonts-.*|ttf-.*|.*-data|.*-common|gcc-10-base)$")


def get(url):
    with urllib.request.urlopen(url, timeout=120) as r:
        return r.read()


out = os.path.abspath(sys.argv[1])
os.makedirs(out, exist_ok=True)
index = {}
for suite in ("focal", "focal-updates", "focal-security"):
    release = get(f"{MIRROR}dists/{suite}/Release").decode()
    for part in ("main", "universe"):
        name = f"{part}/binary-amd64/Packages.gz"
        data = get(f"{MIRROR}dists/{suite}/{name}")
        if f"{hashlib.sha256(data).hexdigest()} " not in release:
            sys.exit(f"La suma de {suite}/{name} no coincide.")
        for block in gzip.decompress(data).decode().split("\n\n"):
            f = dict(re.findall(r"^([\w-]+): (.*)$", block, re.M))
            if f:
                index[f["Package"]] = f         # las actualizaciones pisan a la versión inicial
todo, done = list(WANT), {}
while todo:
    name = todo.pop()
    if name in done or SKIP.match(name) or name not in index:
        continue
    f = done[name] = index[name]
    for dep in (f.get("Depends", "") + ", " + f.get("Pre-Depends", "")).split(","):
        dep = re.sub(r"[ :(|].*", "", dep.strip())
        if dep:
            todo.append(dep)
missing = [n for n in WANT if n not in done]
if missing:
    sys.exit(f"No están en Ubuntu 20.04: {missing}")
for name, f in sorted(done.items()):
    data = get(MIRROR + f["Filename"])
    if hashlib.sha256(data).hexdigest() != f["SHA256"]:
        sys.exit(f"La suma de {name} no coincide.")
    deb = os.path.join(out, "p.deb")
    with open(deb, "wb") as h:
        h.write(data)
    subprocess.run(["dpkg-deb", "-x", deb, out], check=True)
    os.remove(deb)
print(len(done), "paquetes de apoyo:", " ".join(sorted(done)))
