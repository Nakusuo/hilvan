"""Genera con Hilván los diseños de prueba (pruebas/hilvan/*.dst)."""
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from hilvan import engine as E  # noqa: E402


def rect(w, h, x=0, y=0):
    return [[x - w / 2, y - h / 2, 0], [x + w / 2, y - h / 2, 0], [x + w / 2, y + h / 2, 0], [x - w / 2, y + h / 2, 0]]


def circle(d):
    return [[d / 2 * math.cos(i * math.tau / 72), d / 2 * math.sin(i * math.tau / 72), 0] for i in range(72)]


def fill(*c, **k):
    return E.Obj("fill", list(c), True, **{"spacing": 0.38, "length": 4.0, "underlay": False, "pull": 0, "angle": -60, **k})


def satin(line, **k):
    return E.Obj("satin", [line], False, **{"spacing": 0.38, "auto": False, "underlay": False, "pull": 0, **k})


LINE = [[-20, 0, 0], [20, 0, 0]]
ARC = [[-10 * math.cos(i * math.pi / 40), -10 * math.sin(i * math.pi / 40), 0] for i in range(41)]
TESTS = {
    "01_cuadrado_base": [fill(rect(40, 40))],
    "02_cuadrado_sep030": [fill(rect(40, 40), spacing=0.30)],
    "03_cuadrado_sep050": [fill(rect(40, 40), spacing=0.50)],
    "04_cuadrado_largo3": [fill(rect(40, 40), length=3.0)],
    "05_cuadrado_ang45": [fill(rect(40, 40), angle=-45)],
    "06_cuadrado_refuerzo": [fill(rect(40, 40), underlay=True)],
    "07_circulo": [fill(circle(40))],
    "08_anillo": [fill(circle(40), circle(20))],
    "09_satin_4mm": [satin(LINE, width=4)],
    "10_satin_2mm": [satin(LINE, width=2)],
    "11_satin_10mm": [satin(LINE, width=10)],
    "12_satin_curvo": [satin(ARC, width=4)],
    "13_corrido_recto": [E.Obj("run", [[[-25, 0, 0], [25, 0, 0]]], False, length=2.5)],
    "14_dos_cuadrados": [fill(rect(10, 10, -7.5)), fill(rect(10, 10, 7.5))],
    "15_satin_refuerzo": [satin(LINE, width=4, underlay=True)],
}

if __name__ == "__main__":
    out = HERE / "hilvan"
    out.mkdir(exist_ok=True)
    for name, objs in TESTS.items():
        E.export(objs, str(out / f"{name}.dst"))
    print(f"{len(TESTS)} diseños en {out}")
