"""Mide archivos de bordado y compara dos carpetas.

  python medir.py diseño.dst                 mide un archivo
  python medir.py wilcom/ hilvan/ [-o x.md]  compara los archivos con el mismo nombre
"""
import argparse
import math
import statistics as st
from pathlib import Path

import pyembroidery as pe

EXT = {".dst", ".pes", ".jef", ".exp", ".vp3", ".xxx"}


def dist(a, b):
    return math.hypot(b[0] - a[0], b[1] - a[1])


def axial(a, b):
    return math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) % 180


def gap(a, b):
    d = abs(a - b) % 180
    return min(d, 180 - d)


def read(path):
    """Devuelve los tramos cosidos sin cortes ni saltos, en mm, y el número de colores."""
    pat = pe.read(str(path))
    if pat is None or not pat.stitches:
        raise ValueError(f"No pude leer {path}")
    paths, cur, colors = [], [], 1
    for x, y, c in pat.stitches:
        c &= pe.COMMAND_MASK
        if c == pe.STITCH:
            cur.append((x / 10, y / 10))
            continue
        # un salto corto solo parte una puntada larga; un corte sí termina el tramo
        if c in (pe.TRIM, pe.COLOR_CHANGE, pe.STOP, pe.END) or c == pe.JUMP and cur and \
                dist(cur[-1], (x / 10, y / 10)) > 0.5:
            if len(cur) > 1:
                paths.append(cur)
            cur = []
        colors += c in (pe.COLOR_CHANGE, pe.STOP)
    if len(cur) > 1:
        paths.append(cur)
    return paths, colors


def ties(p):
    """Puntadas de remate (menores de 1.2 mm y con retroceso) al inicio y al final."""
    def count(q):
        n = 0
        for a, b in zip(q, q[1:]):
            if dist(a, b) > 1.2:
                break
            n += 1
        return n if n > 1 else 0
    return count(p), count(p[::-1])


def measure(path):
    paths, colors = read(path)
    pts = [q for p in paths for q in p]
    xs, ys = [q[0] for q in pts], [q[1] for q in pts]
    segs = [(a, b) for p in paths for a, b in zip(p, p[1:]) if dist(a, b) > 0.05]
    out = {"puntadas": len(segs), "tramos": len(paths), "colores": colors,
           "ancho_mm": max(xs) - min(xs), "alto_mm": max(ys) - min(ys),
           "hilo_m": sum(dist(a, b) for a, b in segs) / 1000,
           "remate_inicio": st.median(ties(p)[0] for p in paths),
           "remate_final": st.median(ties(p)[1] for p in paths)}
    long = [(a, b) for a, b in segs if dist(a, b) > 1.2]
    if not long:
        return out
    # satín: cada puntada invierte la dirección de la anterior
    trios = [(a, b, c) for p in paths for a, b, c in zip(p, p[1:], p[2:])
             if dist(a, b) > 1.2 and dist(b, c) > 1.2]
    back = [(a, b, c) for a, b, c in trios if gap(axial(a, b), axial(b, c)) < 40 and
            (b[0] - a[0]) * (c[0] - b[0]) + (b[1] - a[1]) * (c[1] - b[1]) < 0]
    if trios and len(back) > 0.55 * len(trios):
        tight = [t for t in back if dist(t[0], t[2]) < 1.2]     # descarta el refuerzo en zigzag
        out |= {"tipo": "satín", "separacion_mm": st.mean(dist(a, c) for a, _, c in tight),
                "ancho_columna_mm": st.median(dist(a, b) for a, b, _ in tight),
                "refuerzo_%": 100 * (1 - len(tight) / len(segs))}
        return out
    # tatami o corrido: ángulo dominante y filas
    bins = [0.0] * 180
    for a, b in long:
        bins[round(axial(a, b)) % 180] += dist(a, b)
    peak = max(range(180), key=lambda i: sum(bins[(i + k) % 180] for k in range(-3, 4)))
    near = [(a, b) for a, b in long if gap(axial(a, b), peak) < 5]
    w = [dist(a, b) for a, b in near]
    ang = peak + sum(((axial(a, b) - peak + 90) % 180 - 90) * d for (a, b), d in zip(near, w)) / sum(w)
    ca, sa = math.cos(math.radians(ang)), math.sin(math.radians(ang))
    rows = []
    for p in paths:
        q = [(x * ca + y * sa, -x * sa + y * ca) for x, y in p]
        row = [q[0]]
        for a, b in zip(q, q[1:]):
            same = dist(a, b) < 1.2 or gap(axial(a, b), 0) < 8
            turn = len(row) > 1 and (b[0] - a[0]) * (row[-1][0] - row[0][0]) < 0
            if same and not turn and abs(b[1] - st.mean(k[1] for k in row)) < 0.16:
                row.append(b)
            else:
                rows.append(row)
                row = [b]
        rows.append(row)
    rows = [r for r in rows if abs(r[-1][0] - r[0][0]) > 3]
    lens = [abs(b[0] - a[0]) for r in rows for a, b in zip(r[1:-1], r[2:-1]) if abs(b[0] - a[0]) > 1]
    y = [st.mean(k[1] for k in r) for r in rows]
    step = [abs(b - a) for a, b in zip(y, y[1:]) if 0.05 < abs(b - a) < 1.2]
    if len(step) < 8:
        out |= {"tipo": "corrido", "largo_mm": st.median(dist(a, b) for a, b in long)}
        return out
    L = st.median(lens) if lens else 0
    out |= {"tipo": "tatami", "angulo": (-ang + 90) % 180 - 90, "separacion_mm": 2 * st.mean(step), "largo_mm": L,
            "refuerzo_%": 100 * (1 - sum(len(r) for r in rows) / len(segs))}
    if L:
        def phase(r):
            m = [k[0] / L % 1 for k in r[1:-1]]
            if not m:
                return None
            c, s = sum(math.cos(math.tau * v) for v in m), sum(math.sin(math.tau * v) for v in m)
            return math.atan2(s, c) / math.tau % 1
        ph = [phase(r) for r in rows]
        off = [min((b - a) % 1, (a - b) % 1) for a, b in zip(ph, ph[1:]) if a is not None and b is not None]
        if off:
            out["desfase"] = st.median(off)
    return out


def show(v):
    return "—" if v is None else v if isinstance(v, str) else f"{v:.2f}".rstrip("0").rstrip(".")


def files(d):
    return {f.stem.lower(): f for f in sorted(Path(d).iterdir()) if f.suffix.lower() in EXT}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("referencia")
    ap.add_argument("propio", nargs="?")
    ap.add_argument("-o", "--salida")
    a = ap.parse_args()
    out = []
    if not a.propio:
        p = Path(a.referencia)
        for f in files(p).values() if p.is_dir() else [p]:
            out += [f"## {f.name}", *(f"- {k}: {show(v)}" for k, v in measure(f).items()), ""]
    else:
        ref, own = files(a.referencia), files(a.propio)
        for n in sorted(ref.keys() & own.keys()):
            r, o = measure(ref[n]), measure(own[n])
            out += [f"## {n}", "", "| Medida | Referencia | Hilván | Diferencia |", "|---|---:|---:|---:|"]
            for k in dict.fromkeys([*r, *o]):
                x, y = r.get(k), o.get(k)
                if isinstance(x, str) or isinstance(y, str) or x is None or y is None:
                    d = "" if x == y else "**distinto**"
                else:
                    d = "0%" if x == y else f"{100 * (y - x) / abs(x):+.0f}%" if x else "—"
                    if k == "angulo":
                        d = f"{(y - x + 90) % 180 - 90:+.1f}°"
                out.append(f"| {k} | {show(x)} | {show(y)} | {d} |")
            out.append("")
        for t, s in (("Faltan en Hilván", ref.keys() - own.keys()), ("Faltan en la referencia", own.keys() - ref.keys())):
            if s:
                out += [f"{t}: " + ", ".join(sorted(s)), ""]
    text = "\n".join(out)
    if a.salida:
        Path(a.salida).write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
