"""Deja en el paquete solo lo que Hilván usa y copia las bibliotecas que pueden faltar en otra distribución."""
import glob
import os
import re
import shutil
import subprocess
import sys

root, extra = os.path.abspath(sys.argv[1]), os.path.realpath(sys.argv[2])
EXTRA = ":".join(f"{extra}/{d}" for d in ("usr/lib/x86_64-linux-gnu", "lib/x86_64-linux-gnu"))
site = glob.glob(root + "/python/lib/python3.*/site-packages")[0]
qt = site + "/PySide6"

# --- Qt: solo lo de escritorio
keep_modules = {"QtCore", "QtGui", "QtWidgets"}
for f in os.listdir(qt):
    path = os.path.join(qt, f)
    if f in ("Qt", "__init__.py", "_config.py", "_git_pyside_version.py", "support") or f.startswith("libpyside6.") or \
            f.split(".")[0] in keep_modules and f.endswith(".so"):
        continue
    shutil.rmtree(path) if os.path.isdir(path) else os.remove(path)
for f in os.listdir(qt + "/Qt"):
    if f not in ("lib", "plugins", "translations"):
        path = os.path.join(qt, "Qt", f)
        shutil.rmtree(path) if os.path.isdir(path) else os.remove(path)
for f in glob.glob(qt + "/Qt/translations/*"):
    if os.path.basename(f) != "qtbase_es.qm":
        shutil.rmtree(f) if os.path.isdir(f) else os.remove(f)
plugins = {"platforms": r"xcb|wayland|offscreen", "platformthemes": "portal", "xcbglintegrations": "",
           "imageformats": "jpeg|webp|svg|ico|gif", "iconengines": "", "platforminputcontexts": "compose|ibus",
           "wayland-shell-integration": "", "wayland-decoration-client": "", "wayland-graphics-integration-client": ""}
for folder in os.listdir(qt + "/Qt/plugins"):
    path = os.path.join(qt, "Qt/plugins", folder)
    if folder not in plugins:
        shutil.rmtree(path)
        continue
    for f in os.listdir(path):
        if not re.search(plugins[folder], f):
            os.remove(os.path.join(path, f))
for name in ("pip", "setuptools", "wheel", "pkg_resources"):
    for path in glob.glob(f"{site}/{name}") + glob.glob(f"{site}/{name}-*"):
        shutil.rmtree(path)
std = os.path.dirname(site)
for name in ("test", "idlelib", "tkinter", "turtledemo", "ensurepip", "lib2to3"):
    shutil.rmtree(f"{std}/{name}", ignore_errors=True)
for path in glob.glob(f"{std}/lib-dynload/_tkinter*") + glob.glob(root + "/python/lib/libtcl*") + \
        glob.glob(root + "/python/lib/libtk*"):
    os.remove(path)
for path in ("include", "share", "lib/tcl8.6", "lib/tk8.6", "lib/tcl9.0", "lib/tk9.0", "lib/itcl4.2.4", "lib/pkgconfig"):
    shutil.rmtree(f"{root}/python/{path}", ignore_errors=True)
for path in glob.glob(site + "/numpy/**/tests", recursive=True) + glob.glob(site + "/shapely/tests"):
    shutil.rmtree(path, ignore_errors=True)


def needs(path):
    out = subprocess.run(["ldd", path], capture_output=True, text=True,
                         env={**os.environ, "LD_LIBRARY_PATH": EXTRA, "LD_PRELOAD": ""}).stdout
    return {m[1]: m[2] for m in re.finditer(r"(\S+) => (\S+)", out)}


def binaries():
    for folder, _, files in os.walk(root):
        for f in files:
            path = os.path.join(folder, f)
            if ".so" in f and not os.path.islink(path):
                yield path


# --- bibliotecas de Qt que ya nadie pide
libs, seen = qt + "/Qt/lib/", set()
start = [p for p in binaries() if not p.startswith(libs)]
for path in start:
    seen |= {os.path.realpath(t) for t in needs(path).values() if t.startswith("/")}
for f in os.listdir(libs):
    path = os.path.join(libs, f)
    if os.path.isfile(path) and os.path.realpath(path) not in seen:
        os.remove(path)
    elif os.path.isdir(path):
        shutil.rmtree(path)

# --- bibliotecas del sistema: todas menos las de la propia glibc
glibc = re.compile(r"^(ld-linux.*|lib(c|m|dl|pthread|rt|resolv|util|nsl|anl|BrokenLocale|mvec|thread_db)\.so.*)$")
os.makedirs(root + "/lib", exist_ok=True)
bad = {}
for path in list(binaries()):
    for name, target in needs(path).items():
        if target == "not":
            bad.setdefault(name, path)
        elif target.startswith("/") and not target.startswith(root) and not glibc.match(name) \
                and not os.path.basename(name).startswith("stops-python"):
            if not os.path.realpath(target).startswith(extra):
                bad.setdefault(name, path)      # vendría de este equipo, no de las bibliotecas de apoyo
                continue
            shutil.copy(os.path.realpath(target), f"{root}/lib/{name}")
if bad:
    sys.exit(f"Faltan bibliotecas al construir: {bad}")
print(len(os.listdir(root + "/lib")), "bibliotecas de apoyo:", " ".join(sorted(os.listdir(root + "/lib"))))
