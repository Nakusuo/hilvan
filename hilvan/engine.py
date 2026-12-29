"""Motor de Hilván: objetos de bordado -> puntadas -> archivos de máquina.

Unidades: milímetros, eje Y hacia abajo. Un nodo es [x, y, curva] (curva 0/1).
"""
import json
import math
from bisect import bisect_right
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field

import numpy as np
import pyembroidery as pe
import shapely
from shapely import affinity
from shapely.geometry import LineString, MultiPoint, MultiPolygon, Point, Polygon
from shapely.ops import unary_union
from shapely.validation import make_valid

LOCK = 0.6          # largo de las puntadas de remate
MAX_TRAVEL = 15.0   # recorrido interno máximo sin cortar hilo
CURVE = 0.5         # cuánto se aprieta el satín en las curvas (medido con diseños de prueba)
MAX_SATIN = 7.0     # satines más anchos se parten para que no se enganchen
PULL, SPACING = 0.2, 0.38       # tirón y separación de un objeto recién creado
GAP = 2.0                       # separación de los dientes del zigzag y de la puntada E
# Puntadas que solo siguen una línea: sin refuerzo, sin tirón y sin valores de tela.
LINE_KINDS = ("run", "triple", "zigzag", "estitch")
CORNER = 0.6        # giro (radianes) a partir del cual un punto es una esquina

# Remates y cortes. tie_in / tie_out: cuándo rematar al empezar y al terminar cada tramo;
# count y length: cuántas puntadas y de qué largo; trim: se corta si el salto es mayor (mm),
# None = no cortar nunca. Estos son los de siempre: valen mientras no se elija otra cosa.
JOINS = dict(tie_in="always", tie_out="always", count=2, length=LOCK, trim=2.0)
TIE_WHEN = ("always", "cut", "never")       # siempre, solo junto a un corte o color, nunca
MAX_TRIM = 24.0     # un salto más largo sin corte se escribe en DST como varios y se lee como corte

# Cómo se cose sobre cada tela. Son puntos de partida: hay que probarlos en un retazo.
#   pull: compensación de tirón por lado      tatami: separación entre filas de ida
#   satin: factor sobre la separación automática del satín (más de 1 = más abierto)
#   fill: separación del segundo refuerzo del tatami
#   zz: satín dibujado, zigzag de apoyo desde este ancho y con esta separación
#   col: separación del zigzag bajo el satín por trazo (None = sin zigzag)
FABRICS = {
    "algodon": dict(name="Algodón o dril", pull=0.20, tatami=0.38, satin=1.00, fill=1.5, zz=(2.5, 3.0), col=None,
                    note="Tela firme: son los valores de siempre de Hilván."),
    "polo": dict(name="Polo o camiseta", pull=0.35, tatami=0.40, satin=1.04, fill=1.5, zz=(2.0, 2.5), col=2.5,
                 note="El punto cede: más tirón, puntada algo más abierta y zigzag de apoyo."),
    "polar": dict(name="Polar o felpa", pull=0.40, tatami=0.40, satin=1.00, fill=1.3, zz=(2.0, 2.0), col=2.0,
                  note="El pelo hunde el hilo: tirón alto y refuerzo más cerrado para asentarlo."),
    "mezclilla": dict(name="Mezclilla", pull=0.20, tatami=0.40, satin=1.03, fill=2.5, zz=(4.0, 3.5), col=None,
                      note="Gruesa y estable: poco tirón, algo más abierto y refuerzo ligero."),
    "gorra": dict(name="Gorra", pull=0.30, tatami=0.42, satin=1.06, fill=1.8, zz=(2.0, 2.5), col=2.5,
                  note="Rígida y curva: tirón medio, más abierto para forzar menos la aguja y refuerzo de apoyo."),
    "toalla": dict(name="Toalla", pull=0.40, tatami=0.36, satin=0.95, fill=1.2, zz=(2.0, 2.0), col=2.0,
                   note="El rizo asoma: tirón alto, puntada más junta y refuerzo cerrado."),
}


@dataclass
class Obj:
    # run | triple | satin | zigzag | estitch | column (satín por trazo) | rails (dos lados) | fill | raw
    kind: str = "fill"
    contours: list = field(default_factory=list)
    closed: bool = True
    color: str = "#c8102e"
    name: str = ""
    spacing: float = 0.38           # separación: tatami, entre filas de ida; satín, mismo lado
    length: float = 4.0             # largo de puntada
    angle: float = 0.0              # ángulo del relleno
    width: float = 3.0              # ancho del satín, del zigzag y de los dientes de la puntada E
    pull: float = 0.2               # compensación de tirón
    underlay: bool = True
    auto: bool = True               # satín: separación según el ancho
    visible: bool = True
    under1: dict = None             # primer refuerzo; None = automático según la puntada
    under2: dict = None             # segundo refuerzo
    manual: list = None             # "pull" / "spacing" puestos a mano; None = se deduce del valor
    cloth: dict = None              # tela del diseño que sigue este objeto (la pone apply_fabric)
    join: dict = None               # remates y cortes propios; None = los del diseño
    gap: float = GAP                # zigzag y puntada E: distancia entre dientes
    flip: bool = False              # puntada E: dientes al otro lado
    group: int = None               # objetos con el mismo número se eligen juntos
    locked: bool = False            # bloqueado: no se elige ni se mueve

    def bounds(self):
        pts = [p for c in self.contours for p in flatten(c, self.closed)]
        if not pts:
            return 0, 0, 0, 0
        m = self.width / 2 if self.kind in ("satin", "zigzag") else 0
        if self.kind == "estitch" and (self.flip or not self.closed):      # en una figura, van hacia dentro
            m = self.width
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        return min(xs) - m, min(ys) - m, max(xs) + m, max(ys) + m

    def transform(self, fn):
        self.contours = [[[*fn(n[0], n[1]), n[2]] for n in c] for c in self.contours]


# ------------------------------------------------------------ geometría
def dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def flatten(nodes, closed=False, step=0.4):
    """Convierte nodos (rectos y curvos) en una polilínea."""
    n = len(nodes)
    if n < 2:
        return [(p[0], p[1]) for p in nodes]
    if not any(p[2] for p in nodes):
        out = [(p[0], p[1]) for p in nodes]
        return out + [out[0]] if closed and out[0] != out[-1] else out
    out = [(nodes[0][0], nodes[0][1])]
    for piece in _pieces(nodes, closed, step):
        out += piece
    return out


def _pieces(nodes, closed=False, step=0.4):
    """La polilínea de cada tramo entre un nodo y el siguiente (sin repetir el de salida)."""
    n = len(nodes)

    def tangent(i):
        if not nodes[i][2]:
            return None
        a = nodes[(i - 1) % n] if closed else nodes[max(i - 1, 0)]
        b = nodes[(i + 1) % n] if closed else nodes[min(i + 1, n - 1)]
        d = dist(a, b) or 1
        return (b[0] - a[0]) / d, (b[1] - a[1]) / d

    for i in range(n if closed else n - 1):
        p, q = nodes[i], nodes[(i + 1) % n]
        ta, tb = tangent(i), tangent((i + 1) % n)
        d = dist(p, q)
        if ta is None and tb is None:
            yield [(q[0], q[1])]
            continue
        c1 = (p[0] + ta[0] * d * .36, p[1] + ta[1] * d * .36) if ta else p
        c2 = (q[0] - tb[0] * d * .36, q[1] - tb[1] * d * .36) if tb else q
        k = max(4, min(80, int(d / step)))
        piece = []
        for j in range(1, k + 1):
            t = j / k
            u = 1 - t
            piece.append(tuple(u**3 * p[m] + 3 * u * u * t * c1[m] + 3 * u * t * t * c2[m] + t**3 * q[m]
                               for m in (0, 1)))
        yield piece


class Walker:
    """Posición a lo largo de una polilínea según la distancia recorrida."""

    def __init__(self, pts, closed):
        self.pts = [p for i, p in enumerate(pts) if i == 0 or dist(p, pts[i - 1]) > 1e-6]
        self.closed = closed
        self.cum = [0.0]
        for a, b in zip(self.pts, self.pts[1:]):
            self.cum.append(self.cum[-1] + dist(a, b))
        self.total = self.cum[-1]

    def at(self, s):
        s = s % self.total if self.closed else min(max(s, 0), self.total)
        i = min(bisect_right(self.cum, s), len(self.pts) - 1)
        a, b = self.pts[i - 1], self.pts[i]
        t = (s - self.cum[i - 1]) / (self.cum[i] - self.cum[i - 1])
        return a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t

    def normal(self, s, win):
        a, b = self.at(s - win), self.at(s + win)
        d = dist(a, b)
        if d < 1e-6:
            a, b = self.at(s - win / 7), self.at(s + win / 5)
            d = dist(a, b) or 1
        return -(b[1] - a[1]) / d, (b[0] - a[0]) / d


def run_along(pts, length):
    """Puntada corrida que respeta las esquinas."""
    if len(pts) < 2:
        return list(pts)
    corners = [0]
    for i in range(1, len(pts) - 1):
        a, b, c = pts[i - 1], pts[i], pts[i + 1]
        turn = abs(math.remainder(math.atan2(c[1] - b[1], c[0] - b[0])
                                  - math.atan2(b[1] - a[1], b[0] - a[0]), math.tau))
        if turn > 0.6:
            corners.append(i)
    corners.append(len(pts) - 1)
    out = [pts[0]]
    for i, j in zip(corners, corners[1:]):
        w = Walker(pts[i:j + 1], False)
        if w.total < 0.05:
            continue
        k = max(1, math.ceil(w.total / length))
        out += [w.at(w.total * m / k) for m in range(1, k + 1)]
    return out


# ------------------------------------------------------------ telas
def fabric(key, pull=None, tatami=None, satin=None, under=None):
    """Los valores de una tela. La personalizada (key="custom") parte del algodón."""
    base = FABRICS.get(key, FABRICS["algodon"])
    under = under if under in FABRICS else key if key in FABRICS else "algodon"
    return dict(id=key, pull=float(base["pull"] if pull is None else pull),
                tatami=float(base["tatami"] if tatami is None else tatami),
                satin=float(base["satin"] if satin is None else satin), under=under)


def apply_fabric(objs, cloth):
    """Pone la tela del diseño en cada objeto (None = sin tela). Lo ajustado a mano no cambia."""
    for o in objs:
        o.cloth = dict(cloth) if cloth and o.kind != "raw" else None


def manual_values(o):
    """Qué puso la persona a mano. En proyectos sin ese registro, lo distinto de lo inicial."""
    if o.manual is not None:
        return set(o.manual)
    return {k for k, first in (("pull", PULL), ("spacing", SPACING)) if abs(getattr(o, k) - first) > 1e-9}


def pull_of(o):
    """La compensación de tirón que se cose."""
    return o.cloth["pull"] if o.cloth and "pull" not in manual_values(o) else o.pull


def row_spacing(o):
    """La separación de tatami que se cose."""
    return o.cloth["tatami"] if o.cloth and "spacing" not in manual_values(o) else o.spacing


def hand_set(o):
    """Lo que este objeto tiene ajustado a mano frente a la tela."""
    if o.kind == "raw" or o.kind in LINE_KINDS:
        return []
    mine = manual_values(o)
    out = ["tirón"] if "pull" in mine else []
    if o.kind == "fill" and "spacing" in mine or o.kind != "fill" and not o.auto:
        out.append("densidad")
    if o.under1 is not None or o.under2 is not None or not o.underlay:
        out.append("refuerzo")
    return out


def follow_fabric(o):
    """Olvida los ajustes a mano: el objeto vuelve a los valores de la tela."""
    o.pull, o.spacing, o.auto = PULL, SPACING, True
    o.underlay, o.under1, o.under2, o.manual = True, None, None, None


# ------------------------------------------------------------ refuerzo
def underlays(o):
    """Los dos refuerzos que se cosen. Lo que el objeto no fije sale de su tipo de puntada."""
    def u(on, kind, length, spacing, margin):
        return dict(on=on, type=kind, length=length, spacing=spacing, margin=margin)

    on = o.underlay
    cloth = FABRICS[o.cloth["under"] if o.cloth else "algodon"]
    if o.kind == "fill":
        auto = u(on, "borde", 2.2, 1.5, 0.35), u(on, "tatami", 5.0, cloth["fill"], 0.35)
    elif o.kind in ("satin", "rails"):
        least, gap = cloth["zz"]
        width = o.width if o.kind == "satin" else rails_widest(o)     # en dos lados, el ancho dibujado
        auto = (u(on and width > 1.2, "borde", 2.2, 2.0, min(0.35, width * 0.22)),
                u(on and width >= least, "zigzag", 5.0, gap, 0.2))
    else:
        auto = u(on, "borde", 2.2, 2.0, 0.35), u(on and bool(cloth["col"]), "zigzag", 5.0, cloth["col"] or 2.0, 0.35)
        if cloth["col"]:
            auto[1]["min"] = 2.0        # bajo un trazo muy fino el zigzag solo amontona
    off = {} if on else {"on": False}       # apagado entero: lo puesto a mano se guarda para cuando vuelva
    return tuple({**a, **(own or {}), **off} for a, own in zip(auto, (o.under1, o.under2)))


def _split(pts, length):
    """Parte las puntadas más largas que `length`."""
    out = list(pts[:1])
    for a, b in zip(pts, pts[1:]):
        n = max(1, math.ceil(dist(a, b) / length))
        out += [(a[0] + (b[0] - a[0]) * m / n, a[1] + (b[1] - a[1]) * m / n) for m in range(1, n + 1)]
    return out


def _column_underlay(cross, total, u, first, widest):
    """Un refuerzo dentro de una columna de satín.

    cross(s) -> x, y, nx, ny, medio ancho izquierdo, medio ancho derecho.
    Empieza en el extremo `first` (0 o 1); devuelve (puntos, extremo donde termina).
    """
    margin, kind = u["margin"], u["type"]
    length, spacing = max(u["length"], 0.5), max(u["spacing"], 0.2)
    end = total * (1 - 1e-9)

    def at(s, f):           # f: -1 borde derecho, 0 eje, 1 borde izquierdo (descontado el margen)
        x, y, nx, ny, hl, hr = cross(s)
        off = (hl - hr) / 2 + f * max((hl + hr) / 2 - margin, 0)
        return x + nx * off, y + ny * off

    if kind == "borde" and widest - 2 * margin < 0.5:   # no caben dos líneas: queda una al centro
        kind, margin = "centro", 0.0
    if kind == "borde":
        k = max(2, math.ceil(total / length))
        ss = [end * i / k for i in range(k + 1)]
        ss = ss[::-1] if first else ss
        # en columnas muy anchas ni el cruce al otro lado puede ir en una sola puntada
        return _split([at(s, 1) for s in ss] + [at(s, -1) for s in reversed(ss)], MAX_SATIN), first
    if kind == "centro":
        a = min(margin, total / 3)
        k = max(1, math.ceil((end - 2 * a) / length))
        ss = [a + (end - 2 * a) * i / k for i in range(k + 1)]
        return [at(s, 0) for s in (ss[::-1] if first else ss)], 1 - first
    if kind == "zigzag":
        k = max(2, math.ceil(total / (spacing / 2)))
        pts = [at(end * (k - i if first else i) / k, 1 if i % 2 else -1) for i in range(k + 1)]
        return _split(pts, length), 1 - first
    # tatami: líneas a lo largo de la columna, con las puntadas alternadas
    lines = min(60, max(2, math.ceil(max(widest - 2 * margin, 0) / spacing) + 1))
    k = max(1, math.ceil(total / length))
    out, way = [], first
    for j in range(lines):
        ss = [0.0] + [end * (i + 0.5 * (j % 2)) / k for i in range(0 if j % 2 else 1, k)] + [end]
        out += [at(s, 2 * j / (lines - 1) - 1) for s in (ss[::-1] if way else ss)]
        way = 1 - way
    return out, way


# ------------------------------------------------------------ satín
def satin_spacing(o, width=None):
    """Columnas angostas necesitan menos densidad que las anchas."""
    if not o.auto:
        return o.spacing
    factor = o.cloth["satin"] if o.cloth else 1
    return factor * 0.9 * min(0.53, max(0.34, 0.53 - 0.03 * (o.width if width is None else width)))


class _Zigzag:
    """Va sumando las puntadas de ida y vuelta de un satín."""

    def __init__(self, out):
        self.out = out
        self.last, self.short = {1: None, -1: None}, {1: False, -1: False}

    def add(self, i, x, y, nx, ny, half, width, spacing, depth=None):
        sg = 1 if i % 2 else -1
        p = x + nx * half * sg, y + ny * half * sg
        # puntadas cortas en el lado interior de las curvas cerradas
        if depth is not None:       # quien llama ya decidió hasta dónde entra
            p = x + nx * half * sg * depth, y + ny * half * sg * depth
        elif self.last[sg] and dist(p, self.last[sg]) < spacing * 0.55 and not self.short[sg]:
            self.last[sg] = p
            p, self.short[sg] = (x + nx * half * sg * 0.6, y + ny * half * sg * 0.6), True
        else:
            self.last[sg], self.short[sg] = p, False
        parts = max(1, math.ceil(width / MAX_SATIN))
        if self.out and not i and dist(self.out[-1], p) > MAX_SATIN:
            self.out += _split([self.out[-1], p], MAX_SATIN)[1:-1]
        if self.out and parts > 1 and i:
            a, shift = self.out[-1], (i % 3 - 1) * (0.12 if parts < 4 else 0.35 / parts)
            self.out += [(a[0] + (p[0] - a[0]) * (m / parts + shift),
                          a[1] + (p[1] - a[1]) * (m / parts + shift)) for m in range(1, parts)]
        self.out.append(p)


def _curve_steps(w, win, half, spacing, end):
    """Dónde cae cada puntada: en las curvas se aprietan, midiendo a medio camino entre
    el eje y el borde de afuera."""
    n = max(8, math.ceil(w.total / 0.25))
    s = np.linspace(0, end, n + 1)
    nv = np.array([w.normal(v, win) for v in s])
    ang = np.unwrap(np.arctan2(nv[:, 1], nv[:, 0]))
    bend = _average(np.abs(np.gradient(ang, s)), 3)
    dens = 2 * (1 + CURVE * np.minimum(half * bend, 1)) / spacing
    cum = np.concatenate([[0], np.cumsum((dens[1:] + dens[:-1]) / 2 * np.diff(s))])
    k = max(2, math.ceil(cum[-1] - 1e-6))
    return np.interp(np.linspace(0, cum[-1], k + 1), cum, s).tolist()


def gen_satin(o, pts):
    """Satín de ancho fijo sobre una línea dibujada."""
    spacing = satin_spacing(o)
    if len(pts) < 2:
        return []
    w = Walker(pts, o.closed)
    if w.total < 0.5:
        return []
    half = o.width / 2 + pull_of(o)
    win = max(spacing, o.width * 0.25)
    end = w.total * (1 - 1e-9)

    def cross(s):
        return (*w.at(s), *w.normal(s, win), o.width / 2, o.width / 2)

    out, way = [], 0
    for u in underlays(o):
        if u["on"]:
            more, way = _column_underlay(cross, w.total, u, way, o.width)
            out += more
    ss = _curve_steps(w, win, o.width / 2, spacing, end)
    zz = _Zigzag(out)
    for i, s in enumerate(ss[::-1] if way else ss):
        zz.add(i, *w.at(s), *w.normal(s, win), half, o.width, spacing)
    return [out]


# ------------------------------------------------------------ satín por trazo
# La forma (una letra, por ejemplo) se reduce a su eje medio, el eje se divide en trazos y
# cada trazo se cose como una columna de satín cuyo ancho sigue al de la forma.
class Column:
    """Un trazo: eje muestreado, normal y medio ancho a cada lado."""

    def __init__(self, xy, nv, hl, hr, closed=False, rank=0):
        self.xy, self.nv, self.hl, self.hr = xy, nv, hl, hr
        self.closed, self.rank = closed, rank
        self.s = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(xy, axis=0).T))])
        self.total = float(self.s[-1])
        self.widest = float((hl + hr).max())
        self._rows = np.column_stack([xy, nv, hl, hr]).tolist()
        self._s = self.s.tolist()
        self._area = None

    def cross(self, s):
        i = min(max(bisect_right(self._s, s), 1), len(self._s) - 1)
        a, b = self._rows[i - 1], self._rows[i]
        t = min(max((s - self._s[i - 1]) / ((self._s[i] - self._s[i - 1]) or 1), 0), 1)
        x, y, nx, ny, hl, hr = (u + (v - u) * t for u, v in zip(a, b))
        d = math.hypot(nx, ny) or 1
        return x, y, nx / d, ny / d, hl, hr

    def rails(self):
        return self.xy + self.nv * self.hl[:, None], self.xy - self.nv * self.hr[:, None]

    def area(self):
        if self._area is None:
            a, b = self.rails()
            idx = np.unique(np.append(np.arange(0, len(a), 3), len(a) - 1))
            quads = [Polygon([a[i], a[j], b[j], b[i]]) for i, j in zip(idx, idx[1:])]
            self._area = unary_union([make_valid(q) for q in quads])
        return self._area

    def moved(self, dx, dy):
        c = Column(self.xy + (dx, dy), self.nv, self.hl, self.hr, self.closed, self.rank)
        c._area = affinity.translate(self.area(), dx, dy)
        return c

    def starting_at(self, i):
        """El mismo anillo empezando en otra muestra."""
        def turn(v):
            return np.concatenate([v[i:-1], v[:i + 1]])
        return Column(turn(self.xy), turn(self.nv), turn(self.hl), turn(self.hr), True, self.rank)


def _parts(g):
    return [x for x in getattr(g, "geoms", [g]) if isinstance(x, Polygon) and not x.is_empty]


def _segments(poly):
    out = []
    for r in (poly.exterior, *poly.interiors):
        c = np.asarray(r.coords)
        out.append(np.hstack([c[:-1], c[1:]]))
    seg = np.vstack(out)
    return seg[np.hypot(seg[:, 2] - seg[:, 0], seg[:, 3] - seg[:, 1]) > 1e-9]


def _ray(p, n, seg):
    """Distancia desde cada punto p, en la dirección n, hasta el primer borde."""
    ex, ey = seg[:, 2] - seg[:, 0], seg[:, 3] - seg[:, 1]
    wx, wy = seg[:, 0] - p[:, :1], seg[:, 1] - p[:, 1:]
    with np.errstate(divide="ignore", invalid="ignore"):
        den = n[:, :1] * ey - n[:, 1:] * ex
        t = (wx * ey - wy * ex) / den
        u = (wx * n[:, 1:] - wy * n[:, :1]) / den
    return np.where((u >= 0) & (u <= 1) & (t > 1e-9), t, np.inf).min(axis=1)


def _near(p, seg):
    """Distancia de cada punto al borde."""
    a, e = seg[:, :2], seg[:, 2:] - seg[:, :2]
    t = np.clip(((p[:, None, :] - a) * e).sum(-1) / (e * e).sum(-1), 0, 1)
    d = p[:, None, :] - (a + t[..., None] * e)
    return np.hypot(d[..., 0], d[..., 1]).min(axis=1)


def _length(p):
    return float(np.hypot(*np.diff(p, axis=0).T).sum()) if len(p) > 1 else 0.0


def _resample(p, ds):
    s = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(p, axis=0).T))])
    t = np.linspace(0, s[-1], max(3, math.ceil(s[-1] / ds) + 1))
    return np.column_stack([np.interp(t, s, p[:, 0]), np.interp(t, s, p[:, 1])])


def _average(v, half, closed=False):
    """Media móvil; en las líneas abiertas los extremos no se mueven."""
    half = min(half, len(v) - 2)
    if half < 1:
        return v
    if closed:
        ext = np.concatenate([v[-half - 1:-1], v, v[1:half + 1]])
    else:
        ext = np.concatenate([2 * v[0] - v[half:0:-1], v, 2 * v[-1] - v[-2:-half - 2:-1]])
    kernel = np.ones(2 * half + 1) / (2 * half + 1)
    if v.ndim == 1:
        return np.convolve(ext, kernel, "valid")
    return np.column_stack([np.convolve(ext[:, i], kernel, "valid") for i in range(v.shape[1])])


def _medial(poly):
    """Eje medio como grafo: posiciones, radio del círculo inscrito, vecinos y paso de muestreo."""
    step = max(poly.length / 6000, min(0.3, max(0.08, poly.area / poly.length / 3.5)))
    edge = shapely.get_coordinates(shapely.segmentize(poly, step))
    lines = shapely.get_parts(shapely.voronoi_polygons(MultiPoint(edge), only_edges=True))
    xy, owner = shapely.get_coordinates(lines, return_index=True)
    pos, idx = np.unique(np.round(xy, 4), axis=0, return_inverse=True)
    idx = idx.ravel()
    shapely.prepare(poly)
    inside = shapely.contains_xy(poly, pos[:, 0], pos[:, 1])
    tree = shapely.STRtree(shapely.points(edge))
    radius = np.hypot(*(pos - edge[tree.nearest(shapely.points(pos))]).T)
    ok = inside & (radius > step * 0.6)
    adj = {}
    for k in np.nonzero(owner[1:] == owner[:-1])[0]:
        a, b = int(idx[k]), int(idx[k + 1])
        if a != b and ok[a] and ok[b]:
            adj.setdefault(a, set()).add(b)
            adj.setdefault(b, set()).add(a)
    return pos, radius, adj, step


def _walk(adj, a, b, stop=lambda n: False):
    path = [a, b]
    while len(adj[b]) == 2 and b != path[0] and not stop(b):
        a, b = b, next(n for n in adj[b] if n != a)
        path.append(b)
    return path


def _prune(pos, radius, adj, step):
    """Quita las ramas que solo apuntan a una esquina y no son un trazo."""
    hairs = True        # primero los pelillos del muestreo, o tapan las ramas de verdad
    while True:
        cut = {}
        for leaf in [n for n in adj if len(adj[n]) == 1]:
            path = _walk(adj, leaf, next(iter(adj[leaf])))
            end = path[-1]
            if len(adj[end]) < 3:
                continue
            length, big, tip = _length(pos[path]), radius[end], radius[leaf]
            corner = tip < 0.6 * big and length < 3.3 * big or length + tip - big < 0.5 * big
            if length < 4 * step or corner and not hairs:
                cut.setdefault(end, []).append((length, path))
        if not cut:
            if not hairs:
                return
            hairs = False
        for end, branches in cut.items():
            if len(branches) >= len(adj[end]):
                branches = sorted(branches, key=lambda b: b[0])[:-2]
            for _, path in branches:
                for a, b in zip(path, path[1:]):
                    adj[a].discard(b)
                    adj[b].discard(a)
        for n in [n for n in adj if not adj[n]]:
            del adj[n]


def _edges(pos, radius, adj):
    """Tramos del eje entre cruces y puntas: [(nodo_a, nodo_b, puntos)], cruces."""
    parent = {}

    def find(n):
        while parent.get(n, n) != n:
            parent[n] = parent.get(parent[n], parent[n])
            n = parent[n]
        return n

    forks = [n for n in adj if len(adj[n]) > 2]
    for j in forks:             # dos cruces pegados son un solo cruce
        for nb in list(adj[j]):
            path = _walk(adj, j, nb)
            end = path[-1]
            if len(adj[end]) > 2 and _length(pos[path]) < 1.1 * max(radius[j], radius[end]):
                for n in path[1:]:
                    parent[find(n)] = find(j)
    group = {}
    for j in forks:
        group.setdefault(find(j), []).append(j)
    junction = {g: (pos[m].mean(axis=0), float(radius[m].max())) for g, m in group.items()}

    def terminal(n):
        return len(adj[n]) != 2 or find(n) in junction

    edges, seen = [], set()
    for t in [n for n in adj if terminal(n)]:
        for nb in adj[t]:
            if (t, nb) in seen or find(t) == find(nb):
                continue
            path = _walk(adj, t, nb, terminal)
            seen.update(zip(path, path[1:]))
            seen.update(zip(path[1:], path))
            a, b = find(t), find(path[-1])
            if a != b or a in junction and _length(pos[path]) > 2.5 * junction[a][1]:
                edges.append((a, b, pos[path]))
    for t in adj:               # anillos sueltos, como una O
        for nb in adj[t]:
            if (t, nb) in seen or terminal(t) or terminal(nb):
                continue
            path = _walk(adj, t, nb, lambda n: n == t)
            seen.update(zip(path, path[1:]))
            seen.update(zip(path[1:], path))
            edges.append((None, None, pos[path]))
    return edges, junction


def _strokes(edges, junction, caps):
    """Une en cada cruce los tramos que siguen derecho: [(puntos, cerrado, cruces_que_atraviesa, extremos)]."""
    ends = {}
    for i, (a, b, _) in enumerate(edges):
        if a is not None:
            ends.setdefault(a, []).append((i, 0))
            ends.setdefault(b, []).append((i, 1))

    def heading(node, i, side, look):
        pts = edges[i][2][::-1] if side else edges[i][2]
        big = junction[node][1]
        s = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(pts, axis=0).T))])
        near, far = min(0.7 * big, s[-1] / 2), min(look * big, s[-1])
        d = np.array([np.interp(far, s, pts[:, k]) - np.interp(near, s, pts[:, k]) for k in (0, 1)])
        if edges[i][1 - side] not in junction and s[-1] < 3 * big:
            cap = _cap_ahead(caps, pts[-1], pts[-1] - junction[node][0], big)
            if cap:
                d = cap[0] - junction[node][0]
        return d / (np.hypot(*d) or 1)

    pair = {}
    for node, lst in ends.items():
        if len(lst) == 2:
            pair[lst[0]], pair[lst[1]] = lst[1], lst[0]
        elif len(lst) > 2 and node in junction:
            # de lejos se ve mejor el rumbo, pero en un anillo (la panza de la «a») el palo
            # dobla enseguida y solo se reconoce de cerca
            d, close = ([heading(node, *e, look) for e in lst] for look in (2.4, 1.5))
            ring = [edges[i][0] == edges[i][1] for i, _ in lst]
            for dot, m, n in sorted((min(float(d[m] @ d[n]), float(close[m] @ close[n]))
                                     if ring[m] != ring[n] else float(d[m] @ d[n]), m, n)
                                    for m in range(len(lst)) for n in range(m + 1, len(lst))):
                if dot < -0.7 and lst[m] not in pair and lst[n] not in pair:
                    pair[lst[m]], pair[lst[n]] = lst[n], lst[m]

    used, out = set(), []

    def follow(i, side):
        pts, through, first = [], [], (i, side)
        start = edges[i][side] if edges[i][0] is not None else None
        while True:
            used.add(i)
            seg = edges[i][2][::-1] if side else edges[i][2]
            pts.append(seg)
            node = edges[i][1 - side]
            nxt = pair.get((i, 1 - side))
            if nxt is None:
                return np.vstack(pts), False, through, (start, node)
            if node in junction:
                through.append(node)
            i, side = nxt
            if i in used:
                return np.vstack(pts), (i, side) == first, through, (None, None)

    for i in range(len(edges)):
        for side in (0, 1):
            if i not in used and edges[i][0] is not None and (i, side) not in pair:
                out.append(follow(i, side))
    for i in range(len(edges)):
        if i in used:
            continue
        if edges[i][0] is None:
            used.add(i)
            out.append((edges[i][2], True, [], (None, None)))
        else:
            out.append(follow(i, 0))
    return out


def _cap_ahead(caps, end, way, big, reach=1.7):
    """El remate recto en el que termina un trazo que llega a `end` con dirección `way`."""
    way = way / (np.hypot(*way) or 1)
    found = None
    for mid, size, normal in caps:
        gap = float(np.hypot(*(mid - end)))
        if 0.8 * big < size < 3.3 * big and gap < reach * big and -(way @ normal) > 0.6 \
                and (reach <= 1.7 or (mid - end) @ way > 0.85 * gap) and (found is None or gap < found[0]):
            found = gap, mid, normal
    return found and found[1:]


def _arrival(pts, big):
    """Dirección con la que un trazo llega a su último punto, sin la deformación del final."""
    s = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(pts, axis=0).T))])
    a, b = (np.array([np.interp(max(s[-1] - back * big, 0), s, pts[:, k]) for k in (0, 1)]) for back in (2.5, 1))
    return b - a


def _extend(pts, big, seg, reach=None, caps=(), far=1.7):
    """Endereza el final del eje y lo prolonga hasta el borde (o `reach` mm).

    Si el trazo acaba en un remate recto, va a su centro y llega de frente, para que las
    últimas puntadas queden paralelas al corte de la letra.
    """
    s = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(pts, axis=0).T))])
    cap = _cap_ahead(caps, pts[-1], _arrival(pts, big), big, far) if caps else None
    if cap:
        mid, normal = cap
        knee = mid + normal * 0.45 * big
        keep = pts[np.hypot(*(pts - mid).T) > 1.1 * big]
        if len(keep) > 1 and (knee - keep[-1]) @ normal < 0:
            return np.vstack([keep, knee, mid + normal * 0.05])
    trim = min((0.8 if reach is not None else 0.6) * big, s[-1] * 0.4)
    keep = pts[s <= s[-1] - trim]
    if len(keep) < 2:
        keep = pts[:2]
    s = s[:len(keep)]
    back = max(s[-1] - 2 * big, 0)
    d = keep[-1] - np.array([np.interp(back, s, keep[:, 0]), np.interp(back, s, keep[:, 1])])
    d = d / (np.hypot(*d) or 1)
    if reach is None:
        hit = float(_ray(keep[-1:], d[None], seg)[0])
        add = max(hit - 0.05, 0) if hit < 3 * big + trim else trim
    else:
        add = trim + reach
    return np.vstack([keep, keep[-1] + d * add])


def _features(poly):
    """Esquinas de verdad del contorno (los puntos de una curva no cuentan) y remates:
    los lados rectos que van de una esquina a otra, como (centro, largo, normal hacia dentro)."""
    sharp, caps = [], []
    for r in (poly.exterior, *poly.interiors):
        c = np.asarray(r.coords)[:-1]
        u, v = c - np.roll(c, 1, axis=0), np.roll(c, -1, axis=0) - c
        turn = np.abs(np.arctan2(u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0], (u * v).sum(1)))
        corner = turn > 0.6
        sharp.append(c[corner])
        for i in np.nonzero(corner & np.roll(corner, -1))[0]:
            side = v[i]
            size = float(np.hypot(*side))
            mid = c[i] + side / 2
            normal = np.array([-side[1], side[0]]) / (size or 1)
            if not poly.contains(Point(mid + normal * 0.05)):
                normal = -normal
            caps.append((mid, size, normal))
    return np.vstack(sharp), caps


def _corners(p, closed, big, ds, sharp):
    """Índices donde el trazo dobla en ángulo y conviene empezar otra columna."""
    a, b = max(1, round(0.3 * big / ds)), max(3, round(1.4 * big / ds))
    n = len(p) - 1 if closed else len(p)
    if n < 2 * b + 3:
        return []
    if not closed and len(sharp):       # las esquinas de la punta de un trazo no son quiebres
        away = np.minimum(np.hypot(*(sharp - p[0]).T), np.hypot(*(sharp - p[-1]).T))
        sharp = sharp[away > 1.8 * big]
    i = np.arange(n) if closed else np.arange(b, n - b)
    u = p[(i - a) % n] - p[(i - b) % n]
    v = p[(i + b) % n] - p[(i + a) % n]
    turn = np.abs(np.arctan2(u[:, 0] * v[:, 1] - u[:, 1] * v[:, 0], (u * v).sum(1)))
    out = []
    for k in np.argsort(-turn):
        j = int(i[k])
        if turn[k] < 0.95:
            break
        # sin una esquina del contorno por fuera del giro es una curva cerrada, no un quiebre
        come, go = u[k] / (np.hypot(*u[k]) or 1), v[k] / (np.hypot(*v[k]) or 1)
        outer = (come - go) / (np.hypot(*(come - go)) or 1)
        to = sharp - p[j]
        gap = np.hypot(*to.T)
        if not np.any((gap < 3 * big) & (to @ outer > 0.7 * gap)):
            continue
        if all(min(abs(j - q), n - abs(j - q) if closed else n) > 2 * b for q in out):
            out.append(j)
    return sorted(out)


def _column(pts, closed, big, ds, seg, poly, masks, rank):
    """Del eje de un trazo a su columna: suaviza, mide el ancho y descarta los cruces."""
    half = max(1, round(0.45 * big / ds))
    pts = _average(_average(pts, half, closed), half, closed)
    if closed:
        d = np.roll(pts[:-1], -3, axis=0) - np.roll(pts[:-1], 3, axis=0)
        d = np.vstack([d, d[:1]])
    else:
        i = np.arange(len(pts))
        d = pts[np.minimum(i + 3, len(pts) - 1)] - pts[np.maximum(i - 3, 0)]
    d = d / np.maximum(np.hypot(d[:, 0], d[:, 1]), 1e-9)[:, None]
    nv = np.column_stack([-d[:, 1], d[:, 0]])
    # solo cuentan los bordes cercanos al trazo
    lo, hi = pts.min(axis=0) - 3 * big - 1, pts.max(axis=0) + 3 * big + 1
    near = seg[((np.maximum(seg[:, :2], seg[:, 2:]) >= lo) & (np.minimum(seg[:, :2], seg[:, 2:]) <= hi)).all(1)]
    hl, hr = _ray(pts, nv, near), _ray(pts, -nv, near)
    r = _near(pts, near)
    w = max(1, round(1.5 * big / ds))
    local = np.array([r[max(0, i - w):i + w + 1].max() for i in range(len(r))])
    inside = shapely.contains_xy(poly, pts[:, 0], pts[:, 1])
    good = inside & (hl < 1.6 * local + 0.2) & (hr < 1.6 * local + 0.2)
    for centre, rad in masks:       # en un cruce la normal se escapa por el otro trazo
        good &= np.hypot(*(pts - centre).T) > 1.15 * rad
    if good.sum() < 2:
        hl, hr = r.copy(), r.copy()
    else:
        i = np.arange(len(pts))
        hl = np.interp(i, i[good], hl[good])
        hr = np.interp(i, i[good], hr[good])
    for h in (hl, hr):
        m = max(1, round(0.5 * big / ds))
        h[:] = np.median(np.lib.stride_tricks.sliding_window_view(np.pad(h, m, "edge"), 2 * m + 1), axis=1)
    return Column(pts, nv, _average(hl, 2, closed), _average(hr, 2, closed), closed, rank)


def _axis_column(poly, rank=0):
    """Una sola columna a lo largo del eje mayor, para puntos, barras y retazos."""
    box = np.asarray(poly.minimum_rotated_rectangle.exterior.coords)
    a, b = box[1] - box[0], box[2] - box[1]
    d = a if np.hypot(*a) >= np.hypot(*b) else b
    d = d / (np.hypot(*d) or 1)
    if d[0] < -1e-6 or abs(d[0]) <= 1e-6 and d[1] < 0:
        d = -d
    n = np.array([-d[1], d[0]])
    seg = _segments(poly)
    centre = box[:4].mean(axis=0)
    t = (np.asarray(poly.exterior.coords) - centre) @ d
    lo, hi = t.min() + 0.08, t.max() - 0.08
    if hi - lo < 0.2:
        return None
    xy, half = [], []
    ex, ey = seg[:, 2] - seg[:, 0], seg[:, 3] - seg[:, 1]
    for s in np.linspace(lo, hi, max(3, math.ceil((hi - lo) / 0.2) + 1)):
        p = centre + d * s
        wx, wy = seg[:, 0] - p[0], seg[:, 1] - p[1]
        with np.errstate(divide="ignore", invalid="ignore"):
            den = n[0] * ey - n[1] * ex
            v = (wx * ey - wy * ex) / den
            u = (wx * n[1] - wy * n[0]) / den
        cut = np.sort(v[(u >= 0) & (u < 1)])
        if len(cut) < 2:
            continue
        lo_, hi_ = max(zip(cut[::2], cut[1::2]), key=lambda c: c[1] - c[0])
        xy.append(p + n * (lo_ + hi_) / 2)
        half.append((hi_ - lo_) / 2)
    if len(xy) < 2:
        return None
    half = _average(np.array(half), 3)
    return Column(_average(np.array(xy), 3), np.tile(n, (len(xy), 1)), half, half.copy(), False, rank)


def _quad_column(poly):
    """Una forma de cuatro lados (barra, tilde, trazo cortado en diagonal): el satín va de
    un lado largo al otro y las puntadas giran solas para acabar paralelas a los extremos."""
    c = np.asarray(poly.simplify(0.08).exterior.coords)[:-1]
    if len(c) != 4:
        return None
    size = np.hypot(*(np.roll(c, -1, axis=0) - c).T)
    if size[0] + size[2] > size[1] + size[3]:
        c = np.roll(c, -1, axis=0)              # ahora los lados 0 y 2 son los extremos
    a0, b0, b1, a1 = c                          # los lados largos van de a0 a a1 y de b0 a b1
    length = float(np.hypot(*((a1 + b1) - (a0 + b0))) / 2)
    f = np.linspace(0, 1, max(3, math.ceil(length / 0.2) + 1))[:, None]
    a, b = a0 + (a1 - a0) * f, b0 + (b1 - b0) * f
    width = np.hypot(*(a - b).T)
    if length < 0.2 or width.min() < 1e-3:
        return None
    return Column((a + b) / 2, (a - b) / width[:, None], width / 2, width / 2)


def _split_shape(poly):
    """Las columnas que cubren una forma."""
    if not poly.interiors and poly.area > 0.9 * poly.convex_hull.area:
        c = _quad_column(poly) or _axis_column(poly)
        return [c] if c else []
    pos, radius, adj, step = _medial(poly)
    _prune(pos, radius, adj, step)
    edges, junction = _edges(pos, radius, adj)
    sharp, caps = _features(poly)
    seg = _segments(poly)
    shapely.prepare(poly)
    cols = []
    for pts, closed, through, ends in _strokes(edges, junction, caps):
        if len(pts) < 2 or _length(pts) < 2 * step:
            continue
        big = max(float(np.median(_near(pts[::max(1, len(pts) // 60)], seg))), step)
        ds = min(0.2, max(0.06, big / 6))
        for j in through:                   # el eje se deforma dentro del cruce
            centre, rad = junction[j]
            far = np.hypot(*(pts - centre).T) > 0.8 * rad
            far[[0, -1]] = True
            pts = pts[far]
        if not closed:
            for node in (ends[1], ends[0]):
                meet = junction.get(node)
                pts = _extend(pts, meet[1] if meet else big, seg, 0.0 if meet else None,
                              () if meet else caps)
                pts = pts[::-1]
        masks = [junction[j] for j in (*through, *ends) if j in junction]
        pts = _resample(pts, ds)
        cuts = _corners(pts, closed, big, ds, sharp)
        if closed and cuts:                 # un anillo con esquinas se abre en la primera
            pts = np.concatenate([pts[cuts[0]:-1], pts[:cuts[0] + 1]])
            cuts, closed, opened = [c - cuts[0] for c in cuts[1:]], False, True
        else:
            opened = False
        marks = [0, *cuts, len(pts) - 1]
        parts = [pts[i:j + 1] for i, j in zip(marks, marks[1:])]
        count = len(parts)
        # quién gana cada esquina: el que va derecho a un remate (el pie de un palo) o, si no, el largo
        wins, feet = [], []
        for a, b in zip(parts, parts[1:] + parts[:1]):
            fa = len(a) > 2 and _cap_ahead(caps, a[-1], _arrival(a, big), big, 3) is not None
            fb = len(b) > 2 and _cap_ahead(caps, b[0], _arrival(b[::-1], big), big, 3) is not None
            wins.append(fa if fa != fb else _length(a) >= _length(b))
            feet.append(caps if fa != fb else ())
        for k, piece in enumerate(parts):
            rank = len(through)
            if len(piece) < 3:
                continue
            # en una esquina solo una columna llega al borde y se cose encima;
            # la otra termina debajo de ella para no amontonar hilo
            if k < count - 1 or opened:
                top = wins[k]
                piece = _extend(piece, big, seg, None if top else 0.0, feet[k] if top else (), 3)
                rank += 0.5 * top
            if k > 0 or opened:
                top = not wins[k - 1]
                piece = _extend(piece[::-1], big, seg, None if top else 0.0, feet[k - 1] if top else (), 3)[::-1]
                rank += 0.5 * top
            if count > 1 or opened:
                piece = _resample(piece, ds)
            cols.append(_column(piece, closed, big, ds, seg, poly, masks, rank))
    # lo que ningún trazo alcanzó a cubrir (remates, pies de letra) lleva su propia columna
    size = float(np.median([c.widest for c in cols])) if cols else 0
    covered = unary_union([c.area() for c in cols]).buffer(0.2) if cols else Polygon()
    for g in _parts(poly.difference(covered)):
        if g.area > max(0.7, 0.03 * size * size) and not g.buffer(-0.18).is_empty:
            for piece in _parts(g.buffer(0.25).intersection(poly)):
                c = _axis_column(piece, -1)
                if c:
                    cols.append(c)
    if not cols:
        c = _axis_column(poly)
        cols = [c] if c else []
    return cols


_shapes = {}


def columns(o):
    """[(forma, sus columnas)] para un objeto de satín por trazo.

    El eje se calcula con la forma llevada al origen: mover el objeto no lo repite.
    """
    if not o.contours or not o.contours[0]:
        return []
    x0, y0 = o.contours[0][0][:2]
    local = [[[round(n[0] - x0, 3), round(n[1] - y0, 3), n[2]] for n in c] for c in o.contours]
    key = json.dumps(local)
    if key not in _shapes:
        if len(_shapes) > 100:
            _shapes.clear()
        _shapes[key] = [(p, _split_shape(p)) for p in to_polygons(local)]
    return [(affinity.translate(p, x0, y0), [c.moved(x0, y0) for c in cols]) for p, cols in _shapes[key]]


def column_axes(o):
    """El eje de cada columna, para dibujarlo sobre el lienzo."""
    return [c.xy.tolist() for _, cols in columns(o) for c in cols]


def _sew_column(o, col, way):
    """Refuerzos y satín de una columna, empezando por el extremo `way`."""
    out = []
    for u in underlays(o):
        if u["on"] and col.total > 0.6 and col.widest >= u.get("min", 0):
            more, way = _column_underlay(col.cross, col.total, u, way, col.widest)
            out += more
    pull = pull_of(o)
    width = col.hl + col.hr + 2 * pull
    spacing = np.array([satin_spacing(o, v) for v in width])
    ang = np.unwrap(np.arctan2(col.nv[:, 1], col.nv[:, 0]))
    bend = np.abs(np.gradient(ang)) / np.maximum(np.gradient(col.s), 1e-6)
    # en las curvas la separación se mide entre el eje y el borde de afuera
    dens = 2 * (1 + CURVE * np.minimum(np.maximum(col.hl, col.hr) * _average(bend, 3), 1)) / spacing
    cum = np.concatenate([[0], np.cumsum((dens[1:] + dens[:-1]) / 2 * np.diff(col.s))])
    k = max(2, math.ceil(cum[-1]))
    ss = np.interp(np.linspace(0, cum[-1], k + 1), cum, col.s)
    zz = _Zigzag(out)
    for i, s in enumerate(ss[::-1] if way else ss):
        x, y, nx, ny, hl, hr = col.cross(s)
        half = (hl if i % 2 else hr) + pull
        zz.add(i, x, y, nx, ny, half, hl + hr + 2 * pull, satin_spacing(o, hl + hr + 2 * pull))
    return out


def gen_columns(o):
    out = []
    todo_shapes = list(columns(o))
    while todo_shapes:
        cur = out[-1][-1] if out else None
        k = min(range(len(todo_shapes)), key=lambda i: todo_shapes[i][0].distance(Point(cur)) if cur
                else todo_shapes[i][0].bounds[0])
        _, cols = todo_shapes.pop(k)
        todo = [(c, c.area()) for c in cols]
        mine = []
        while todo:
            rank = min(c.rank for c, _ in todo)     # los trazos que cruzan van encima
            best = None
            for i, (c, _) in enumerate(todo):
                if c.rank != rank:
                    continue
                if c.closed:
                    j = int(np.argmin(np.hypot(*(c.xy - (cur or c.xy[0])).T))) % (len(c.xy) - 1)
                    options = [(c.xy[j], 0, j)]
                else:
                    options = [(c.xy[0], 0, 0), (c.xy[-1], 1, 0)]
                for p, way, j in options:
                    d = dist(p, cur) if cur else p[0]
                    if best is None or d < best[0]:
                        best = (d, i, way, j)
            _, i, way, j = best
            col, _ = todo[i]
            pts = _sew_column(o, col.starting_at(j) if col.closed and j else col, way)
            if mine and pts:
                a, b = mine[-1][-1], pts[0]
                gap = dist(a, b)
                # se avanza cosiendo solo por donde una columna posterior lo va a tapar
                if gap < 1.2 or gap < MAX_TRAVEL and \
                        unary_union([z for _, z in todo]).buffer(0.2).covers(LineString([a, b])):
                    mine[-1] += run_along([a, b], 2.0)[1:-1] + pts
                else:
                    mine.append(pts)
            elif pts:
                mine.append(pts)
            todo.pop(i)
            if pts:
                cur = pts[-1]
        out += mine
    return out


# ------------------------------------------------------------ satín de dos lados
# contours = [un borde, el otro], con el mismo número de nodos: el nodo i de uno hace pareja
# con el nodo i del otro. Las puntadas van de borde a borde y giran siguiendo las parejas.
THIN = 0.35             # más angosto que esto no se hace zigzag: va una línea y no se amontona hilo


def _meet(p, q, r, s):
    """¿Se cortan de verdad los segmentos p-q y r-s? Tocarse en una punta no cuenta."""
    def side(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    return side(p, q, r) * side(p, q, s) < 0 and side(r, s, p) * side(r, s, q) < 0


def pair_up(clicks):
    """Reparte en los dos bordes los clics dados de a pares (uno en cada lado).

    Si una pareja se marcó al revés y los bordes se cruzarían, la da vuelta.
    Devuelve (borde, borde, cuántas parejas giró); un clic suelto al final no cuenta.
    """
    a, b, turned = [], [], 0
    for p, q in zip(clicks[::2], clicks[1::2]):
        if a and _meet(a[-1], p, b[-1], q):
            p, q, turned = q, p, turned + 1
        a.append(list(p))
        b.append(list(q))
    return a, b, turned


def rails_pieces(o):
    """[(tramo de un borde, tramo del otro)] entre cada pareja y la siguiente."""
    sides = [[[(c[i][0], c[i][1]), *piece] for i, piece in enumerate(_pieces(c))] for c in o.contours]
    return list(zip(*sides))


def rails_crossed(o):
    """Los tramos en que un borde atraviesa al otro (casi siempre, un punto puesto al revés)."""
    return [i for i, (a, b) in enumerate(rails_pieces(o)) if LineString(a).crosses(LineString(b))]


def _along(piece, f):
    """Los puntos de una polilínea en las fracciones `f` de su largo."""
    p = np.asarray(piece, float)
    s = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(p, axis=0).T))])
    return np.column_stack([np.interp(np.asarray(f) * s[-1], s, p[:, k]) for k in (0, 1)])


def _rails_samples(o):
    """Los dos bordes muestreados a la par, y la dirección de la puntada en cada muestra."""
    a, b = [], []
    for k, (pa, pb) in enumerate(rails_pieces(o)):
        n = max(2, math.ceil(max(_length(np.asarray(pa)), _length(np.asarray(pb))) / 0.2) + 1)
        f = np.linspace(0, 1, n)[1 if k else 0:]
        a.append(_along(pa, f))
        b.append(_along(pb, f))
    if not a:
        return None
    a, b = np.vstack(a), np.vstack(b)
    width = np.hypot(*(a - b).T)
    real = np.nonzero(width > 1e-6)[0]
    if not len(real):
        return None
    # en una punta los dos bordes coinciden: la dirección es la de la muestra abierta más cercana
    i = np.arange(len(a))
    j = np.clip(np.searchsorted(real, i), 1, len(real) - 1) if len(real) > 1 else np.zeros_like(i)
    near = real[j] if len(real) == 1 else np.where(i - real[j - 1] <= real[j] - i, real[j - 1], real[j])
    nv = ((a - b)[near]) / width[near][:, None]
    return a, b, width, nv


def rails_widest(o):
    s = _rails_samples(o)
    return float(s[2].max()) if s else 0.0


def rails_nearest(o, mm):
    """(distancia, tramo, fracción) de la línea de pareja que pasa más cerca de un punto."""
    best = None
    for i, (pa, pb) in enumerate(rails_pieces(o)):
        f = np.linspace(0, 1, 41)
        for t, p, q in zip(f, _along(pa, f), _along(pb, f)):
            d = LineString([p, q]).distance(Point(mm))
            if best is None or d < best[0]:
                best = d, i, float(t)
    return best


def add_pair(o, i, f):
    """Mete una pareja nueva en el tramo `i`, a la fracción `f` de cada borde."""
    f = min(max(f, 0.05), 0.95)
    for c, piece in zip(o.contours, rails_pieces(o)[i]):
        x, y = _along(piece, [f])[0]
        c.insert(i + 1, [float(x), float(y), int(c[i][2] or c[i + 1][2])])


def _spread(pts, near=0.3, most=3):
    """Salta los puntos del refuerzo que caerían una y otra vez en el mismo sitio (un abanico)."""
    kept, cells = [], {}                    # los puntos guardados, por casillas de lado `near`
    for p in pts:
        x, y = int(p[0] // near), int(p[1] // near)
        around = (q for i in (x - 1, x, x + 1) for j in (y - 1, y, y + 1) for q in cells.get((i, j), ()))
        if sum(dist(p, q) < near for q in around) < most:
            kept.append(p)
            cells.setdefault((x, y), []).append(p)
    return kept


def gen_rails(o):
    """Satín de ancho variable entre los dos bordes dibujados."""
    s = _rails_samples(o)
    if not s:
        return []
    a, b, width, nv = s
    mid = (a + b) / 2
    pull = np.minimum(pull_of(o), width / 2)        # en las puntas la compensación se apaga
    full = width + 2 * pull
    spacing = np.array([satin_spacing(o, v) for v in full])

    # Cuánto avanza cada muestra, medido atravesado a la puntada. En las curvas, a medio camino
    # entre el eje y el borde de afuera, igual que en los demás satines.
    d = np.where(((nv[1:] * nv[:-1]).sum(1) < 0)[:, None], nv[:-1], nv[1:] + nv[:-1])
    d = d / np.maximum(np.hypot(*d.T), 1e-9)[:, None]
    across = np.column_stack([-d[:, 1], d[:, 0]])
    da, db, dm = (np.abs((np.diff(v, axis=0) * across).sum(1)) for v in (a, b, mid))
    outer = np.maximum(da, db)
    advance = np.maximum(dm + CURVE * (np.minimum(outer, 2 * dm) - dm), (1 + CURVE) / 2 * outer)
    cum = np.concatenate([[0], np.cumsum(2 * advance / ((spacing[1:] + spacing[:-1]) / 2))])
    if cum[-1] <= 0:
        return []
    k = max(2, math.ceil(cum[-1] - 1e-6))
    where = np.interp(np.linspace(0, cum[-1], k + 1), cum, np.arange(len(cum)))

    out, way = [], 0
    for u in underlays(o):
        if not u["on"]:
            continue
        # el refuerzo no entra en las puntas, donde no cabe
        room = np.nonzero(width >= max(1.0, 2 * u["margin"] + 0.4))[0]
        if len(room) < 2:
            continue
        cut = slice(room[0], room[-1] + 1)
        col = Column(mid[cut], nv[cut], width[cut] / 2, width[cut] / 2)
        if col.total > 0.6:
            more, way = _column_underlay(col.cross, col.total, u, way, col.widest)
            out += more

    out = _spread(out)
    zz = _Zigzag(out)
    count, shorts, last = 0, 0, {1: None, -1: None}
    order = where[::-1] if way else where
    for j, t in enumerate(order):
        i = min(int(t), len(a) - 2)
        f = t - i
        p, q = a[i] + (a[i + 1] - a[i]) * f, b[i] + (b[i + 1] - b[i]) * f
        w = float(np.hypot(*(p - q)))
        x, y = (p + q) / 2
        if w < THIN:
            if not out or dist(out[-1], (x, y)) >= 1.0 or j == len(order) - 1:
                out += _split([out[-1], (float(x), float(y))], MAX_SATIN)[1:] if out else [(float(x), float(y))]
            continue
        nx, ny = (p - q) / w
        comp = min(pull_of(o), w / 2)
        half, sg = w / 2 + comp, 1 if count % 2 else -1
        gap = satin_spacing(o, w + 2 * comp)
        edge = x + nx * half * sg, y + ny * half * sg
        # donde un lado casi no avanza (curva cerrada, abanico) las puntadas entran a distinta
        # hondura en vez de caer todas en el mismo agujero
        depth = 1.0
        if last[sg] and dist(edge, last[sg]) < gap * 0.55:
            depth, shorts = (0.6, 0.8, 0.4)[shorts % 3], shorts + 1
        else:
            last[sg] = edge
        zz.add(count, float(x), float(y), float(nx), float(ny), half, w + 2 * comp, gap, depth)
        count += 1
    return [out]


# ------------------------------------------------------------ tatami
def to_polygons(contours):
    """Regla par-impar: un contorno dentro de otro es un hueco."""
    shape = None
    for c in contours:
        pts = flatten(c, True)
        if len(pts) < 4:
            continue
        g = make_valid(Polygon(pts))
        shape = g if shape is None else shape.symmetric_difference(g)
    if shape is None:
        return []
    out = []
    for g in getattr(shape, "geoms", [shape]):
        out += [x for x in (g.geoms if isinstance(g, MultiPolygon) else [g])
                if isinstance(x, Polygon) and x.area > 0.05]
    return out


def _sections(poly, spacing):
    """Agrupa las filas en zonas que se cosen de corrido, sin saltar huecos."""
    x0, y0, x1, y1 = poly.bounds
    done, active = [], []
    r = math.ceil(y0 / spacing + 1e-6)
    while r * spacing < y1:
        y = r * spacing
        hit = poly.intersection(LineString([(x0 - 1, y), (x1 + 1, y)]))
        segs = sorted((g.bounds[0], g.bounds[2]) for g in getattr(hit, "geoms", [hit])
                      if g.geom_type == "LineString" and g.length > 0.15)
        over = [[a for a in active if a[-1][2] < s[1] and a[-1][3] > s[0]] for s in segs]
        nxt = []
        for s, ov in zip(segs, over):
            row = (r, y, s[0], s[1])
            if len(ov) == 1 and sum(any(ov[0] is z for z in v) for v in over) == 1:
                ov[0].append(row)
                nxt.append(ov[0])
            else:
                sec = [row]
                done.append(sec)
                nxt.append(sec)
        active = nxt
        r += 1
    return done


def _stitch_section(sec, up, right, length, pull):
    pts = []
    for r, y, a, b in (reversed(sec) if up else sec):
        a, b = a - pull, b + pull
        off = r % 4 * 0.25 * length
        n = math.ceil((a + 0.6 - off) / length)
        mid = []
        while n * length + off < b - 0.6:
            mid.append((n * length + off, y))
            n += 1
        row = [(a, y), *mid, (b, y)]
        pts += row if right else row[::-1]
        right = not right
    return pts


def _zigzag_section(sec, up, right, length, pull):
    rows = list(reversed(sec)) if up else sec
    pts = []
    for i, (_, y, a, b) in enumerate(rows):
        pts.append((a - pull if right == (i % 2 == 0) else b + pull, y))
    _, y, a, b = rows[-1]
    pts.append((b + pull if right == (len(rows) % 2 == 1) else a - pull, y))
    return _split(pts, length)


def _tatami(poly, spacing, length, angle, pull, cur, stitch=_stitch_section):
    rot = affinity.rotate(poly, -angle, origin=(0, 0))
    inside = rot.buffer(pull + 0.2)
    ca, sa = math.cos(math.radians(angle)), math.sin(math.radians(angle))
    left = _sections(rot, spacing)
    if cur:
        cur = (cur[0] * ca + cur[1] * sa, -cur[0] * sa + cur[1] * ca)
    paths = []
    while left:
        best = None
        for sec in left:
            for up in (False, True):
                row = sec[-1] if up else sec[0]
                for right in (True, False):
                    p = (row[2] if right else row[3], row[1])
                    d = dist(p, cur) if cur else p[1]
                    if best is None or d < best[0]:
                        best = (d, sec, up, right)
        _, sec, up, right = best
        left = [s for s in left if s is not sec]
        pts = stitch(sec, up, right, length, pull)
        if paths and dist(paths[-1][-1], pts[0]) < MAX_TRAVEL and \
                inside.covers(LineString([paths[-1][-1], pts[0]])):
            paths[-1] += run_along([paths[-1][-1], pts[0]], 2.5)[1:-1] + pts
        else:
            paths.append(pts)
        cur = pts[-1]
    return [[(x * ca - y * sa, x * sa + y * ca) for x, y in p] for p in paths]


def _fill_layer(o, poly, u, cur):
    """Un refuerzo de relleno sobre la forma ya metida hacia dentro."""
    length, spacing = max(u["length"], 0.5), max(u["spacing"], 0.3)
    if u["type"] == "borde":
        return [run_along(list(r.simplify(0.05).coords), length) for r in (poly.exterior, *poly.interiors)]
    if u["type"] == "tatami":
        return _tatami(poly, spacing, length, o.angle, 0, cur)
    if u["type"] == "zigzag":
        return _tatami(poly, spacing / 2, length, o.angle + 90, 0, cur, _zigzag_section)
    # centro: una línea por el eje mayor de la forma
    box = list(poly.minimum_rotated_rectangle.exterior.coords)
    a, b, c = box[0], box[1], box[2]
    if dist(a, b) < dist(b, c):
        a, b, c = b, c, box[3]
    mx, my = (a[0] + c[0]) / 2, (a[1] + c[1]) / 2
    dx, dy = (b[0] - a[0]) / 2, (b[1] - a[1]) / 2
    hit = poly.intersection(LineString([(mx - dx, my - dy), (mx + dx, my + dy)]))
    paths = [run_along(list(g.coords), length) for g in getattr(hit, "geoms", [hit])
             if g.geom_type == "LineString" and g.length > 0.5]
    if cur and paths and dist(paths[-1][-1], cur) < dist(paths[0][0], cur):
        paths = [p[::-1] for p in paths[::-1]]
    return paths


def _fill_underlay(o, poly, cur):
    layers = [u for u in underlays(o) if u["on"]]
    paths = []
    if not layers:
        return paths, cur
    base = min(u["margin"] for u in layers)
    for g in _parts(poly.buffer(-base)):
        if g.area <= 4:
            continue
        block = []
        for u in layers:
            extra = u["margin"] - base
            new = []
            for h in _parts(g.buffer(-extra)) if extra > 1e-9 else [g]:
                last = new[-1][-1] if new else block[-1][-1] if block else cur
                new += [p for p in _fill_layer(o, h, u, last) if len(p) > 1]
            if len(block) == 1 and new and g.buffer(0.1).covers(LineString([block[0][-1], new[0][0]])):
                block[0] += run_along([block[0][-1], new[0][0]], 2.2)[1:-1] + new.pop(0)
            block += new
        paths += block
        if paths:
            cur = paths[-1][-1]
    return paths, cur


def gen_fill(o):
    out = []
    polys = to_polygons(o.contours)
    while polys:
        cur = out[-1][-1] if out else None
        i = min(range(len(polys)), key=lambda k: polys[k].distance(Point(cur)) if cur
                else polys[k].bounds[0])
        poly = polys.pop(i)
        paths, cur = _fill_underlay(o, poly, cur)
        # la separación se mide entre dos filas de ida, como en la industria
        pull = pull_of(o)
        top = _tatami(poly, row_spacing(o) / 2, o.length, o.angle, pull, cur)
        if paths and top and dist(paths[-1][-1], top[0][0]) < MAX_TRAVEL and \
                poly.buffer(pull + .2).covers(LineString([paths[-1][-1], top[0][0]])):
            paths[-1] += run_along([paths[-1][-1], top[0][0]], 2.5)[1:-1] + top.pop(0)
        out += paths + top
    return out


# ------------------------------------------------------------ contornos: corrido triple, zigzag y puntada E
def triple(pts):
    """Cada puntada tres veces: adelante, atrás y adelante."""
    out = list(pts[:1])
    for a, b in zip(pts, pts[1:]):
        out += [b, a, b]
    return out


def _legs(nodes, closed):
    """La línea partida en sus esquinas: (tramos, giro al final de cada tramo, giro al empezar).

    El giro es 0 donde no hay esquina y positivo cuando se dobla hacia el lado de la normal.
    """
    pts = []
    for p in flatten(nodes, closed, 0.3):
        if not pts or dist(p, pts[-1]) > 1e-3:
            pts.append(p)
    if closed and len(pts) > 2:
        if dist(pts[0], pts[-1]) < 1e-3:
            pts.pop()
    else:
        closed = False
    n = len(pts)
    if n < 2:
        return [], [], 0.0, closed

    def turn(i):
        a, b, c = pts[i - 1], pts[i], pts[(i + 1) % n]
        t = math.remainder(math.atan2(c[1] - b[1], c[0] - b[0]) - math.atan2(b[1] - a[1], b[0] - a[0]), math.tau)
        return t if abs(t) > CORNER else 0.0

    corners = {i: turn(i) for i in (range(n) if closed else range(1, n - 1))}
    corners = {i: t for i, t in corners.items() if t}
    if closed:
        first = min(corners, default=0)         # un contorno cerrado empieza en una esquina
        pts = pts[first:] + pts[:first] + [pts[first]]
        corners = {(i - first) % n: t for i, t in corners.items()}
        start = corners.get(0, 0.0)
        cuts = sorted(i for i in corners if i) + [n]
        ends = [corners.get(i % n, 0.0) for i in cuts]
    else:
        start = 0.0
        cuts = sorted(corners) + [n - 1]
        ends = [corners.get(i, 0.0) for i in cuts]
    legs = [Walker(pts[i:j + 1], False) for i, j in zip([0] + cuts, cuts)]
    return legs, ends, start, closed


def _bend(w, s, total_closed=False):
    """Cuánto dobla la línea en `s`: radianes por milímetro, con signo."""
    a, b = max(s - 0.6, 0), min(s + 0.6, w.total)
    if b - a < 1e-6:
        return 0.0
    (ax, ay), (bx, by) = w.normal(a, 0.4), w.normal(b, 0.4)
    return math.atan2(ax * by - ay * bx, ax * bx + ay * by) / (b - a)


def _miter(before, after):
    """En una esquina: hacia dónde queda el pico (bisectriz) y cuánto se alarga."""
    ax, ay = before.normal(before.total, 0.2)
    bx, by = after.normal(0, 0.2)
    d = math.hypot(ax + bx, ay + by)
    if d < 1e-6:
        return ax, ay, 1.0
    cos_half = d / 2
    return (ax + bx) / d, (ay + by) / d, min(1 / cos_half, 2.5)


def _sign(v):
    return 1 if v > 0 else -1


def _beyond(w, s):
    """La posición a `s` mm del comienzo del tramo; antes o después de él, sigue recto."""
    if 0 <= s <= w.total:
        return w.at(s)
    end = 0 if s < 0 else w.total
    (x, y), (nx, ny) = w.at(end), w.normal(end, 0.2)
    return x + ny * (s - end), y - nx * (s - end)


def _reach(turn, sg, half):
    """Cuánto se alarga (o se acorta) el borde `sg` al llegar a una esquina para acabar en la bisectriz."""
    if not turn:
        return 0.0
    t = half * math.tan(min(abs(turn), 2.2) / 2)        # en puntas muy agudas, la esquina queda cortada
    return -t if _sign(turn) == sg else t


def gen_zigzag(o, nodes):
    """Picos a un lado y al otro de la línea; las esquinas quedan en inglete."""
    legs, ends, start, closed = _legs(nodes, o.closed)
    if not legs or sum(w.total for w in legs) < 0.5:
        return []
    half, step = o.width / 2, max(o.gap, 0.5) / 2
    plan, side = [], None                   # (puntadas del tramo, lado en que empieza)
    for k, w in enumerate(legs):
        n = max(1, round(w.total / step))
        need = -_sign(ends[k]) if ends[k] else 0            # en la esquina, el pico va por fuera
        if side is None:
            if start:
                side = -_sign(start)
            elif closed:
                side, need = 1, 1                           # sin esquinas: cierra donde empezó
                n = max(4, n)
            else:
                side = need * (-1) ** n if need else 1
        if need:
            even = need == side
            if (n % 2 == 0) != even:
                n += 1 if w.total / step >= n or n < 2 else -1
            n = max(n, 2 if even else 1)
        plan.append((n, side))
        side *= (-1) ** n
    out, inner = [], {1: None, -1: None}
    for k, (w, (n, side)) in enumerate(zip(legs, plan)):
        head = ends[k - 1] if k else start          # la esquina de la que sale este tramo
        tail = ends[k]
        for i in range(n + 1):
            sg = side * (-1) ** i
            a, b = -_reach(head, sg, half), w.total + _reach(tail, sg, half)
            if b < a:
                a = b = (a + b) / 2
            s = a + (b - a) * i / n
            near = min(max(s, 0), w.total)
            (x, y), (nx, ny), bend = _beyond(w, s), w.normal(near, 0.6), _bend(w, near)
            depth, curved = half, bend and _sign(bend) == sg
            if curved:                              # curva cerrada: por dentro no pasa del centro
                depth = min(half, 0.9 / abs(bend))
            p = x + nx * depth * sg, y + ny * depth * sg
            if curved:                              # y no amontona agujeros: alterna puntadas cortas
                if inner[sg] and dist(p, inner[sg]) < 0.5:
                    p, inner[sg] = (x + nx * depth * sg * 0.55, y + ny * depth * sg * 0.55), None
                else:
                    inner[sg] = p
            if not out or dist(out[-1], p) >= 0.25:
                out.append(p)
    return [_split(out, MAX_SATIN)]


def gen_estitch(o, nodes, side):
    """La línea cosida y, cada cierta distancia, un diente de ida y vuelta hacia el lado `side`."""
    legs, ends, start, closed = _legs(nodes, o.closed)
    if not legs or sum(w.total for w in legs) < 0.5:
        return []
    width, gap = o.width, max(o.gap, 0.5)
    out = [legs[0].at(0)]
    for k, w in enumerate(legs):
        head = ends[k - 1] if k else start
        tail = ends[k]
        n = max(1, round(w.total / gap))
        last = 0.0
        for i in range(0 if not k else 1, n + 1):
            s = w.total * i / n
            m = max(1, math.ceil((s - last) / 2.5))        # la línea de base sigue la curva
            out += [w.at(last + (s - last) * j / m) for j in range(1, m + 1) if s > last]
            last = s
            if closed and k == len(legs) - 1 and i == n:
                break                                       # ese diente ya se cosió al empezar
            x, y = w.at(s)
            if i == 0 and head or i == n and tail:
                before, after = (legs[k - 1], w) if i == 0 else (w, legs[(k + 1) % len(legs)])
                nx, ny, far = _miter(before, after)
                depth = width * min(far, 1.6)
            else:
                nx, ny = w.normal(s, 0.6)
                depth = width
                # por dentro de una esquina el diente acaba en la bisectriz; si queda muy corto, sobra
                for turn, d in ((head, s), (tail, w.total - s)):
                    if turn and _sign(turn) == side:
                        depth = min(depth, d / math.tan(min(abs(turn), 2.2) / 2))
                if depth < width * 0.6:
                    depth = 0
                bend = _bend(w, s)
                if bend and _sign(bend) == side:
                    depth = min(depth, 0.75 / abs(bend))
            if depth < 0.4:
                continue
            tip = (x + nx * depth * side, y + ny * depth * side)
            base = out[-1]
            out += _split([base, tip], MAX_SATIN)[1:] + _split([tip, base], MAX_SATIN)[1:]
    return [out]


def teeth_sides(o):
    """Hacia qué lado van los dientes de cada contorno: en una figura cerrada, hacia dentro."""
    shapes = [flatten(c, o.closed) for c in o.contours]
    sides = []
    for i, pts in enumerate(shapes):
        side = 1                            # línea abierta: a la derecha según se dibujó
        if o.closed and len(pts) > 2:
            area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1]))
            side = 1 if area > 0 else -1
            inside = sum(len(other) > 2 and Polygon(other).buffer(0).contains(Point(pts[0]))
                         for j, other in enumerate(shapes) if j != i)
            if inside % 2:                  # es un hueco: hacia fuera de él, donde hay tela del diseño
                side = -side
        sides.append(-side if o.flip else side)
    return sides


def convert(o, kind):
    """Cambia la puntada de un objeto. Devuelve False si con su forma no se puede."""
    if o.kind == "raw" or "rails" in (o.kind, kind) and o.kind != kind:
        return False
    if kind == "column" and not o.closed:
        return False
    if kind == "fill" and not any(len(flatten(c, o.closed)) > 2 for c in o.contours):
        return False
    # un corrido con el largo de un relleno dibuja mal las curvas, y al revés
    if kind in ("run", "triple") and o.kind not in ("run", "triple") and o.length == 4.0:
        o.length = 2.5
    elif kind == "fill" and o.kind in ("run", "triple") and o.length == 2.5:
        o.length = 4.0
    o.kind = kind
    return True


# ------------------------------------------------------------ general
def _clean(path, least=0.25):
    out = path[:1]
    for p in path[1:]:
        if dist(p, out[-1]) >= least:
            out.append(p)
    return out


def _lock(path, tie_in=True, tie_out=True, count=JOINS["count"], length=LOCK):
    """El tramo con sus remates: `count` idas y vueltas cortas sobre la primera y la última puntada."""
    def tie(a, b):
        d = dist(a, b) or 1
        t = min(length, d) / d
        return a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
    head, tail = [path[0]], []
    if tie_in:
        s = tie(path[0], path[1])
        head = [path[0] if (count - k) % 2 == 0 else s for k in range(count + 1)]
    if tie_out:
        e = tie(path[-1], path[-2])
        tail = [path[-1] if k % 2 == 0 else e for k in range(1, count + 1)]
    return head + path[1:] + tail


_cache = {}


def sew(o):
    """Los tramos que cose un objeto, todavía sin remates."""
    key = json.dumps([o.kind, o.contours, o.closed, o.spacing, o.length, o.angle,
                      o.width, o.pull, o.underlay, o.auto, o.under1, o.under2, o.manual, o.cloth, o.gap, o.flip])
    if key in _cache:
        return _cache[key]
    if o.kind == "raw":
        res = [[(p[0], p[1]) for p in c] for c in o.contours if len(c) > 1]
    else:
        if o.kind == "fill":
            paths = gen_fill(o)
        elif o.kind == "column":
            paths = gen_columns(o)
        elif o.kind == "rails":
            paths = gen_rails(o)
        elif o.kind == "satin":
            paths = [p for c in o.contours for p in gen_satin(o, flatten(c, o.closed))]
        elif o.kind == "zigzag":
            paths = [p for c in o.contours for p in gen_zigzag(o, c)]
        elif o.kind == "estitch":
            paths = [p for c, side in zip(o.contours, teeth_sides(o)) for p in gen_estitch(o, c, side)]
        else:
            paths = [run_along(flatten(c, o.closed), o.length) for c in o.contours]
        res = [p for p in (_clean(q, 0.4 if o.kind == "fill" else 0.25) for q in paths) if len(p) > 1]
        if o.kind == "triple":
            res = [triple(p) for p in res]
    if len(_cache) > 800:
        _cache.clear()
    _cache[key] = res
    return res


def generate(o):
    """Lista de tramos de un objeto suelto, con los remates de siempre."""
    return sew(o) if o.kind == "raw" else [_lock(p) for p in sew(o)]


# ------------------------------------------------------------ remates y cortes
def join_rules(values=None):
    """Un juego completo y válido de remates y cortes a partir de lo guardado."""
    v = {**JOINS, **(values or {})}
    trim = v["trim"]
    return dict(tie_in=v["tie_in"] if v["tie_in"] in TIE_WHEN else "always",
                tie_out=v["tie_out"] if v["tie_out"] in TIE_WHEN else "always",
                count=min(max(int(v["count"]), 1), 8), length=min(max(float(v["length"]), 0.3), 3.0),
                trim=None if trim is None else min(max(float(trim), 0.0), MAX_TRIM))


def rules_of(o, joins=None):
    """Los remates y cortes que rigen un objeto: los suyos o, si no tiene, los del diseño."""
    return join_rules(o.join or joins)


def connections(objs, joins=None):
    """El bordado en orden, con remates, cortes y saltos ya decididos.

    Es la única fuente de lo que se exporta y de lo que se dibuja. Devuelve un dict por tramo:
    obj, path (con sus remates), color (empieza otro hilo), cut (se corta antes de ir a él)
    y jump (se llega sin coser). El corte y sus valores son los del objeto del que sale el hilo.
    """
    items = [(o, p) for o in objs if o.visible for p in sew(o)]
    if not items:
        return []
    pts = [q for o, p in items for q in (p if o.kind == "raw" else _lock(p))]
    cx = (min(p[0] for p in pts) + max(p[0] for p in pts)) / 2
    cy = (min(p[1] for p in pts) + max(p[1] for p in pts)) / 2

    def far(a, b):      # en décimas de milímetro desde el centro, como queda escrito en el archivo
        return dist(((a[0] - cx) * 10, (a[1] - cy) * 10), ((b[0] - cx) * 10, (b[1] - cy) * 10))

    rules = [rules_of(o, joins) for o, _ in items]
    color = [i > 0 and o.color != items[i - 1][0].color for i, (o, _) in enumerate(items)]
    cut = [False] + [rules[i - 1]["trim"] is not None and
                     (color[i] or far(items[i - 1][1][-1], items[i][1][0]) > rules[i - 1]["trim"] * 10)
                     for i in range(1, len(items))]
    out, last = [], len(items) - 1
    for i, (o, path) in enumerate(items):
        if o.kind != "raw":     # lo importado ya trae sus propios remates
            r = rules[i]
            # el principio y el final del diseño cuentan como corte
            before = i == 0 or cut[i] or color[i]
            after = i == last or cut[i + 1] or color[i + 1]
            path = _lock(path, r["tie_in"] == "always" or r["tie_in"] == "cut" and before,
                         r["tie_out"] == "always" or r["tie_out"] == "cut" and after,
                         r["count"], r["length"])
        jump = i == 0 or color[i] or far(out[-1]["path"][-1], path[0]) > 0.5
        out.append(dict(obj=o, path=path, color=color[i], cut=cut[i], jump=jump))
    return out


def layout(objs, joins=None):
    """(puntadas, cortes) en el orden en que se bordan.

    Puntadas: (es_puntada, color, x0, y0, x1, y1); las que no lo son, saltos.
    Cortes: (cuántas puntadas van antes, x, y).
    """
    out, cuts, cur = [], [], None
    for step in connections(objs, joins):
        col, path = step["obj"].color, step["path"]
        if step["cut"]:
            cuts.append((len(out), *cur))
        if cur and dist(cur, path[0]) > 0.05:
            out.append((False, col, *cur, *path[0]))
        out += [(True, col, *a, *b) for a, b in zip(path, path[1:])]
        cur = path[-1]
    return out, cuts


def flat(objs, joins=None):
    """Todas las puntadas en orden: (es_puntada, color, x0, y0, x1, y1)."""
    return layout(objs, joins)[0]


def stats(objs, f=None):
    st = [s for s in (flat(objs) if f is None else f) if s[0]]
    colors, prev = 0, None
    for o in objs:
        if o.visible and o.color != prev:
            colors, prev = colors + 1, o.color
    if not st:
        return dict(stitches=0, colors=0, w=0, h=0, thread=0)
    xs = [v for s in st for v in (s[2], s[4])]
    ys = [v for s in st for v in (s[3], s[5])]
    return dict(stitches=len(st), colors=colors, w=max(xs) - min(xs), h=max(ys) - min(ys),
                thread=sum(dist(s[2:4], s[4:6]) for s in st) / 1000)


# ------------------------------------------------------------ archivos de máquina
EXPORTS = ["dst", "pes", "jef", "exp", "vp3", "pec", "xxx"]


def _pec_encode(pattern, f):
    """Como el codificador PEC de la biblioteca, pero marcando corte solo donde lo hay.

    El original marca corte en todos los saltos y pierde los cortes sin salto.
    """
    from pyembroidery import PecWriter as pec
    color_two, jumping, first, cut = True, True, True, False
    xx = yy = 0
    for x, y, command in pattern.stitches:
        command &= pe.COMMAND_MASK
        dx, dy = int(round(x - xx)), int(round(y - yy))
        if command in (pe.STITCH, pe.JUMP):
            xx, yy = xx + dx, yy + dy
        if command == pe.STITCH:
            if cut:
                pec.write_trimjump(f, 0, 0)
                jumping, cut = True, False
            if jumping:
                if dx != 0 and dy != 0:
                    pec.write_stitch(f, 0, 0)
                jumping = False
            pec.write_stitch(f, dx, dy)
        elif command == pe.JUMP:
            jumping = True
            (pec.write_trimjump if cut and not first else pec.write_jump)(f, dx, dy)
            cut = False
        elif command == pe.TRIM:
            cut = True
        elif command == pe.COLOR_CHANGE:
            if jumping:
                pec.write_stitch(f, 0, 0)
                jumping = False
            f.write(b"\xfe\xb0")
            f.write(b"\x02" if color_two else b"\x01")
            color_two = not color_two
        elif command == pe.END:
            f.write(b"\xff")
            break
        first = False


@contextmanager
def _brother_cuts():
    from pyembroidery import PecWriter
    original = PecWriter.pec_encode
    PecWriter.pec_encode = _pec_encode
    try:
        yield
    finally:
        PecWriter.pec_encode = original


def _chosen(objs, joins):
    """¿Se eligieron remates y cortes? Sin elegirlos, PES, PEC y JEF se escriben como siempre."""
    return joins is not None or any(o.join for o in objs)


def export_note(objs, ext, joins=None):
    """Lo que conviene saber de este archivo cuando sus cortes no son los que se ven; None si lo son."""
    steps = connections(objs, joins)
    cuts = sum(s["cut"] for s in steps)
    if not _chosen(objs, joins):
        loose = sum(s["jump"] and not s["cut"] for s in steps[1:])
        if ext in ("pes", "pec") and loose:
            return (f"Como hasta ahora, este {ext.upper()} marca corte en todos los saltos, también en {loose} "
                    "que Hilván no corta. Para que sean exactamente los que ves, abre Remates y cortes y acepta.")
        if ext == "jef" and cuts:
            return ("Como hasta ahora, este JEF no lleva órdenes de corte: decide la máquina. Para escribir los "
                    "cortes que ves, abre Remates y cortes y acepta.")
        return None
    if ext in ("dst", "jef"):
        limit = 242 if ext == "dst" else 254        # más de dos saltos seguidos se leen como corte
        long = 0
        for a, b in zip(steps, steps[1:]):
            (x0, y0), (x1, y1) = a["path"][-1], b["path"][0]
            long += not b["cut"] and max(abs(x1 - x0), abs(y1 - y0)) * 10 > limit
        if long:
            return (f"Hay {long} saltos largos sin corte. El {ext.upper()} los guarda como varios saltos seguidos "
                    "y una máquina con cortahilos podría cortar ahí.")
    return None


def export(objs, path, joins=None):
    steps = connections(objs, joins)
    if not steps:
        raise ValueError("No hay puntadas para exportar.")
    pts = [p for step in steps for p in step["path"]]
    cx = (min(p[0] for p in pts) + max(p[0] for p in pts)) / 2
    cy = (min(p[1] for p in pts) + max(p[1] for p in pts)) / 2
    pat = pe.EmbPattern()
    for i, step in enumerate(steps):
        if step["cut"]:
            pat.add_command(pe.TRIM)
        if i == 0 or step["color"]:
            if i:
                pat.add_command(pe.COLOR_CHANGE)
            pat.add_thread({"hex": step["obj"].color, "name": step["obj"].color})
        c = [((x - cx) * 10, (y - cy) * 10) for x, y in step["path"]]
        if step["jump"]:
            pat.add_stitch_absolute(pe.JUMP, *c[0])
        for p in c:
            pat.add_stitch_absolute(pe.STITCH, *p)
    pat.add_command(pe.END)
    ext = path.rsplit(".", 1)[-1].lower()
    if ext == "jef" and _chosen(objs, joins):
        pe.write(pat, path, {"trims": True})        # en JEF un corte son tres saltos sin avance
    elif ext in ("pes", "pec") and _chosen(objs, joins):
        with _brother_cuts():
            pe.write(pat, path)
    else:
        pe.write(pat, path)


def import_machine(path):
    pat = pe.read(path)
    if pat is None or not pat.stitches:
        raise ValueError("Formato no reconocido.")
    objs, paths, cur, idx = [], [], [], 0

    def flush():
        nonlocal paths, cur, idx
        if len(cur) > 1:
            paths.append(cur)
        cur = []
        if paths:
            th = pat.threadlist[idx] if idx < len(pat.threadlist) else None
            col = "#%06x" % (th.color & 0xFFFFFF) if th else \
                ["#c8102e", "#1f4e9c", "#1d7a3e", "#e8a317", "#222222", "#7b3fa0"][idx % 6]
            objs.append(Obj(kind="raw", contours=paths, closed=False, color=col,
                            name=f"Color {idx + 1}"))
            idx += 1
        paths = []

    for x, y, cmd in pat.stitches:
        cmd &= pe.COMMAND_MASK
        if cmd == pe.STITCH:
            cur.append([x / 10, y / 10, 0])
        elif cmd in (pe.COLOR_CHANGE, pe.STOP, pe.END):
            flush()
        else:
            if len(cur) > 1:
                paths.append(cur)
            cur = []
    flush()
    return objs


def import_svg(path):
    import svgelements as se
    objs, mm = [], 25.4 / 96
    for el in se.SVG.parse(path, ppi=96).elements():
        if not isinstance(el, se.Shape):
            continue
        contours, closed = [], False
        for sub in abs(se.Path(el)).as_subpaths():
            pts = []
            for seg in se.Path(sub):
                if isinstance(seg, se.Move):
                    pts.append(seg.end)
                elif isinstance(seg, (se.Line, se.Close)):
                    closed |= isinstance(seg, se.Close)
                    pts.append(seg.end)
                else:
                    k = max(4, min(60, int(seg.length(error=1e-2) * mm / 0.5)))
                    pts += [seg.point(i / k) for i in range(1, k + 1)]
            c = [[q.x * mm, q.y * mm, 0] for q in pts if q is not None]
            c = [q for i, q in enumerate(c) if i == 0 or dist(q, c[i - 1]) > 0.02]
            if len(c) > 1:
                contours.append(c)
        if not contours:
            continue
        name = el.id or type(el).__name__
        if el.fill is not None and el.fill.value is not None and el.fill.alpha:
            objs.append(Obj("fill", contours, True, el.fill.hexrgb, name))
        if el.stroke is not None and el.stroke.value is not None and el.stroke.alpha:
            w = (el.stroke_width or 1) * mm
            objs.append(Obj("satin" if w >= 1 else "run", json.loads(json.dumps(contours)),
                            closed, el.stroke.hexrgb, name + " borde", width=max(w, 1), length=2.5))
    return objs


def digitize_image(path, width_mm, colors, min_area=2.0):
    """Imagen -> un relleno por color. Omite el color de fondo (el del borde)."""
    import cv2
    import numpy as np
    img = cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_UNCHANGED)
    if img is None:
        raise ValueError("No pude leer la imagen.")
    if img.ndim == 2:
        img = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)
    if img.shape[2] == 4:
        a = img[:, :, 3:].astype(float) / 255
        img = (img[:, :, :3] * a + 255 * (1 - a)).astype(np.uint8)
    f = 900 / max(img.shape[:2])
    img = cv2.resize(img, None, fx=f, fy=f, interpolation=cv2.INTER_AREA if f < 1 else cv2.INTER_CUBIC)
    img = cv2.medianBlur(img, 7)
    h, w = img.shape[:2]
    lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB).reshape(-1, 3).astype(np.float32)
    cv2.setRNGSeed(7)
    _, lb, cen = cv2.kmeans(lab, colors + 1, None, (3, 30, 0.5), 3, cv2.KMEANS_PP_CENTERS)
    lb = cv2.medianBlur(lb.reshape(h, w).astype(np.uint8), 7)
    edge = np.concatenate([lb[0], lb[-1], lb[:, 0], lb[:, -1]])
    bg = np.bincount(edge).argmax()
    bgr = cv2.cvtColor(cen.reshape(1, -1, 3).clip(0, 255).astype(np.uint8), cv2.COLOR_LAB2BGR)[0]
    mm = width_mm / w
    objs = []
    for i in range(colors + 1):
        if i == bg:
            continue
        # un pequeño traslape evita rendijas entre colores vecinos
        k = 2 * max(1, round(0.25 / mm)) + 1
        mask = cv2.dilate((lb == i).astype(np.uint8), np.ones((k, k), np.uint8))
        cs = cv2.findContours(mask, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_NONE)[0]
        keep = []
        for c in cs:
            if cv2.contourArea(c) * mm * mm < min_area:
                continue
            c = cv2.approxPolyDP(c, 1.2, True).reshape(-1, 2)
            if len(c) > 2:
                keep.append([[float(x - w / 2) * mm, float(y - h / 2) * mm, 0] for x, y in c])
        if keep:
            b, g, r = map(int, bgr[i])
            objs.append((sum(p.area for p in to_polygons(keep)),
                         Obj("fill", keep, True, f"#{r:02x}{g:02x}{b:02x}", f"Zona {len(objs) + 1}")))
    return [o for _, o in sorted(objs, key=lambda t: -t[0])]


def dumps(objs, cloth=None, joins=None):
    """El proyecto como texto. La tela y los remates del diseño van una sola vez."""
    items = []
    for o in objs:
        d = asdict(o)
        del d["cloth"]
        for k, plain in (("manual", None), ("join", None), ("gap", GAP), ("flip", False), ("group", None),
                         ("locked", False)):        # solo si hay algo que decir
            if d[k] == plain:
                del d[k]
        items.append(d)
    data = {"app": "hilvan", "version": 1, "objects": items}
    if cloth:
        data["fabric"] = cloth
    if joins:
        data["joins"] = joins
    return json.dumps(data)


def loads_project(text):
    """(objetos, tela del diseño o None, remates y cortes del diseño o None)."""
    d = json.loads(text)
    if d.get("app") != "hilvan":
        raise ValueError("No es un proyecto de Hilván.")
    saved = d.get("fabric")
    cloth = fabric(saved["id"], *(saved.get(k) for k in ("pull", "tatami", "satin", "under"))) if saved else None
    objs = [Obj(**o) for o in d["objects"]]
    apply_fabric(objs, cloth)
    joins = d.get("joins")
    return objs, cloth, join_rules(joins) if joins else None


def loads(text):
    return loads_project(text)[0]
