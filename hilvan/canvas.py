"""Lienzo: dibujo de puntadas y herramientas de edición."""
import copy
import math

from PySide6.QtCore import QLineF, QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPixmap, QPolygonF, QTransform
from PySide6.QtWidgets import QWidget
from shapely.geometry import LineString, Point

from . import engine as E

HOOPS = [("10 × 10 cm", 100, 100), ("13 × 18 cm", 130, 180), ("16 × 26 cm", 160, 260),
         ("20 × 30 cm", 200, 300), ("36 × 36 cm", 360, 360)]
DRAW = "Clic izquierdo: punto recto. Clic derecho: punto curvo. Enter termina, Retroceso borra el último, Esc cancela."
HINT = {
    "select": "Clic para seleccionar, arrastra para mover. Esquinas: escalar. Círculo: girar. Mayús: sumar.",
    "nodes": "Arrastra los nodos. Doble clic agrega uno, clic derecho: recto/curvo, Supr borra. En una columna son pares "
             "(Mayús mueve el par).",
    "rails": "Un clic en un lado y otro enfrente. Izq.: recto, der.: curvo, doble clic: punta. Enter termina, "
             "Retroceso borra, Esc cancela.",
    "run": DRAW, "satin": "Dibuja el eje de la columna. " + DRAW, "fill": "Dibuja el contorno. " + DRAW,
    "rect": "Arrastra para dibujar un rectángulo.", "ellipse": "Arrastra para dibujar una elipse.",
    "pan": "Arrastra para mover la vista. Esc para salir.",
    "zoombox": "Arrastra un recuadro sobre lo que quieres ver de cerca. Esc para salir.",
    "measure": "Clic en un punto y luego en otro para medir. Esc para salir.",
}
# nombre que recibe lo que se dibuja con cada puntada
NAMES = {"run": "Corrido", "triple": "Corrido triple", "satin": "Satín", "zigzag": "Zigzag", "estitch": "Puntada E",
         "column": "Satín por trazo", "fill": "Relleno"}
DRAWING = ("run", "satin", "fill", "rect", "ellipse")       # herramientas que admiten otra puntada


def cut_mark(p, q):
    """El símbolo de corte: un disco con el hilo partido en dos."""
    ink = QColor("#1d2329")
    p.setPen(QPen(ink, 1.4))
    p.setBrush(QColor("white"))
    p.drawEllipse(q, 7, 7)
    p.setPen(QPen(ink, 1.8))
    p.drawLine(q + QPointF(-5, 0), q + QPointF(-2, 0))
    p.drawLine(q + QPointF(2, 0), q + QPointF(5, 0))
    p.setPen(QPen(QColor("#c2413a"), 1.8))
    p.drawLine(q + QPointF(1.6, -4), q + QPointF(-1.6, 4))


def has(lst, o):
    return any(x is o for x in lst)


SNAP = 7        # píxeles: más cerca que esto, los dos puntos de un par forman una punta


class Canvas(QWidget):
    changed = Signal()
    selected = Signal()
    info = Signal(str)
    mode_changed = Signal()             # otra herramienta o forma de mirar

    def __init__(self):
        super().__init__()
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.objs, self.sel = [], []
        self.tool, self.color = "select", "#c8102e"
        self.z, self.off = 4.0, QPointF(0, 0)
        self.touched = False        # ya se hizo zoom o desplazamiento a mano
        self.hoop, self.real = HOOPS[0], True
        self.draft, self.mouse = [], QPointF()
        self.drag = self.last_node = None
        self.image, self.image_w, self.image_on = None, 80.0, True
        self.flat, self.pm, self.sim, self.drawn = [], None, None, 0
        self.joins, self.marks = None, False        # remates del diseño; ¿se ven cortes y saltos?
        self.cuts, self.jumps = [], []
        self.next_kind = None           # puntada elegida para lo próximo; None = la de la herramienta
        self.view_mode = None           # pan | zoombox | measure; no interrumpe lo que se está dibujando
        self.ruler, self.zbox = [], None
        self.show_stitches, self.show_outlines, self.show_needles, self.grid = True, False, False, True
        self.needles = None             # (puntadas contadas, sus pinchazos)

    # --- coordenadas
    def to_mm(self, p):
        return (p.x() - self.off.x()) / self.z, (p.y() - self.off.y()) / self.z

    def view(self):
        return QTransform(self.z, 0, 0, self.z, self.off.x(), self.off.y())

    def dirty(self):
        self.pm = None
        self.needles = None
        self.drawn = 0
        self.update()

    def rebuild(self):
        self.flat, self.cuts = E.layout(self.objs, self.joins)
        self.jumps = [i for i, s in enumerate(self.flat) if not s[0]]
        self.dirty()

    def draw_cuts(self, p, n):
        """Saltos en línea punteada y el símbolo de corte, hasta la puntada `n`."""
        v = self.view()
        lines = [QLineF(v.map(QPointF(*self.flat[i][2:4])), v.map(QPointF(*self.flat[i][4:6])))
                 for i in self.jumps if i < n]
        if lines:       # con borde blanco: la línea se ve sobre cualquier hilo
            for pen in (QPen(QColor(255, 255, 255, 220), 3.2), QPen(QColor("#1d2329"), 1.4, Qt.DotLine)):
                p.setPen(pen)
                p.drawLines(lines)
        for before, x, y in self.cuts:
            if before <= n:
                cut_mark(p, v.map(QPointF(x, y)))

    def fit(self, rect=None):
        w, h = self.hoop[1:]
        r = rect or QRectF(-w / 2, -h / 2, w, h)
        self.touched = rect is not None
        self.z = max(0.2, min(self.width() / (r.width() * 1.1), self.height() / (r.height() * 1.1)))
        self.off = QPointF(self.width() / 2, self.height() / 2) - r.center() * self.z
        self.dirty()

    def zoom(self, factor, at=None):
        """Acerca o aleja sin mover el punto `at` (por defecto, el centro)."""
        at = at if at is not None else QPointF(self.width() / 2, self.height() / 2)
        f = min(max(self.z * factor, 0.2), 120) / self.z
        self.off = at + (self.off - at) * f
        self.z *= f
        self.touched = True
        self.dirty()

    def actual_size(self):
        """Un milímetro del diseño mide un milímetro en la pantalla (según lo que ella declara)."""
        dpi = self.screen().physicalDotsPerInch()
        self.zoom((dpi if 50 <= dpi <= 400 else 96) / 25.4 / self.z)

    def set_view(self, mode):
        self.view_mode, self.ruler, self.zbox = mode, [], None
        self.set_cursor()
        self.info.emit(HINT.get(mode or self.tool, ""))
        self.mode_changed.emit()
        self.setFocus()
        self.update()

    def set_cursor(self):
        self.setCursor(Qt.OpenHandCursor if self.view_mode == "pan" else
                       Qt.ArrowCursor if not self.view_mode and self.tool in ("select", "nodes") else Qt.CrossCursor)

    def resizeEvent(self, _):
        self.dirty() if self.touched else self.fit()

    # --- dibujo
    def draw_stitches(self, p, a, b):
        p.setRenderHint(QPainter.Antialiasing)
        batch, state = [], None

        def cosmetic(col, style=Qt.SolidLine):
            pen = QPen(col, 1, style)
            pen.setCosmetic(True)
            p.setPen(pen)

        def flush():
            if not batch:
                return
            st, col, k = state
            c = QColor(col)
            if not st:
                cosmetic(QColor(90, 90, 90, 160), Qt.DotLine)
            elif self.real:
                p.setPen(QPen(c.darker(145) if c.lightness() > 25 else QColor("#000"), 0.42,
                              Qt.SolidLine, Qt.RoundCap))
                p.drawLines(batch)
                g = 30 + k * 9
                p.setPen(QPen(c.lighter(100 + k * 6) if c.lightness() > 25 else QColor(g, g, g + 2),
                              0.27, Qt.SolidLine, Qt.RoundCap))
            else:
                cosmetic(c if c.lightness() < 225 else QColor("#a9a9a9"))
            p.drawLines(batch)
            batch.clear()

        for st, col, x0, y0, x1, y1 in self.flat[a:b]:
            if not st and self.real:
                continue
            # el hilo brilla distinto según su dirección
            k = round(4 * abs(math.sin(math.atan2(y1 - y0, x1 - x0) + 0.5))) if self.real else 0
            if (st, col, k) != state or self.real and len(batch) > 24:
                flush()
                state = (st, col, k)
            batch.append(QLineF(x0, y0, x1, y1))
        flush()

    def base_pixmap(self):
        r = self.devicePixelRatioF()
        pm = QPixmap(int(self.width() * r), int(self.height() * r))
        pm.setDevicePixelRatio(r)
        pm.fill(QColor("#dfe3e6"))
        p = QPainter(pm)
        p.setTransform(self.view(), True)
        w, h = self.hoop[1:]
        hoop = QRectF(-w / 2, -h / 2, w, h)
        p.fillRect(hoop, QColor("#fbfaf7"))
        if self.image is not None and self.image_on:
            ih = self.image_w * self.image.height() / self.image.width()
            p.setOpacity(0.45)
            p.drawPixmap(QRectF(-self.image_w / 2, -ih / 2, self.image_w, ih), self.image,
                         QRectF(self.image.rect()))
            p.setOpacity(1)
        for step, col in ((2, "#ecebe6"), (10, "#d3d5d4")):
            if not self.grid or step * self.z < 7:
                continue
            p.setPen(QPen(QColor(col), 0))
            for i in range(-int(w / 2 // step), int(w / 2 // step) + 1):
                p.drawLine(QPointF(i * step, -h / 2), QPointF(i * step, h / 2))
            for i in range(-int(h / 2 // step), int(h / 2 // step) + 1):
                p.drawLine(QPointF(-w / 2, i * step), QPointF(w / 2, i * step))
        p.setPen(QPen(QColor("#7d8891"), 0))
        p.drawRect(hoop)
        p.drawLine(QPointF(-3, 0), QPointF(3, 0))
        p.drawLine(QPointF(0, -3), QPointF(0, 3))
        return pm, p

    @staticmethod
    def outline(o):
        path = QPainterPath()
        if o.kind == "raw":
            x0, y0, x1, y1 = o.bounds()
            path.addRect(x0, y0, x1 - x0, y1 - y0)
            return path
        if o.kind == "rails":
            a, b = (E.flatten(c) for c in o.contours)
            path.moveTo(*a[0])
            for q in a[1:] + b[::-1]:
                path.lineTo(*q)
            path.closeSubpath()
            return path
        for c in o.contours:
            pts = E.flatten(c, o.closed)
            if pts:
                path.moveTo(*pts[0])
                for q in pts[1:]:
                    path.lineTo(*q)
        return path

    def draw_pairs(self, p, a, b):
        """Las líneas que unen cada pareja."""
        v = self.view()
        p.setPen(QPen(QColor("#33404d"), 1.2, Qt.DashLine))
        for m, n in zip(a, b):
            p.drawLine(v.map(QPointF(m[0], m[1])), v.map(QPointF(n[0], n[1])))

    def sel_rect(self):
        bs = [o.bounds() for o in self.sel]
        if not bs:
            return None
        x0, y0 = min(b[0] for b in bs), min(b[1] for b in bs)
        return QRectF(x0, y0, max(b[2] for b in bs) - x0, max(b[3] for b in bs) - y0)

    def handles(self):
        r = self.sel_rect()
        if r is None or self.tool != "select":
            return {}
        v = self.view()
        return {"tl": v.map(r.topLeft()), "tr": v.map(r.topRight()),
                "bl": v.map(r.bottomLeft()), "br": v.map(r.bottomRight()),
                "rot": v.map(QPointF(r.center().x(), r.top())) - QPointF(0, 26)}

    def paintEvent(self, _):
        n = len(self.flat) if self.sim is None else self.sim
        if self.pm is None or n < self.drawn:
            self.pm, p = self.base_pixmap()
            self.drawn = 0
        else:
            p = QPainter(self.pm)
            p.setTransform(self.view(), True)
        if n > self.drawn:
            if self.show_stitches:
                self.draw_stitches(p, self.drawn, n)
            self.drawn = n
        p.end()
        p = QPainter(self)
        p.drawPixmap(0, 0, self.pm)
        p.setRenderHint(QPainter.Antialiasing)
        v, blue = self.view(), QColor("#0b6bcb")

        def marks(nodes):
            p.setPen(QPen(blue, 1.4))
            p.setBrush(QColor("white"))
            for nd in nodes:
                q = v.map(QPointF(nd[0], nd[1]))
                (p.drawEllipse if nd[2] else p.drawRect)(QRectF(q.x() - 4, q.y() - 4, 8, 8))

        if self.show_outlines:
            self.draw_outlines(p)
        if self.show_needles:
            self.draw_needles(p, n)
        if self.marks or self.sim is not None:     # el simulador siempre enseña los saltos
            self.draw_cuts(p, n)
        if self.sim is not None:
            if 0 < n <= len(self.flat):
                q = v.map(QPointF(*self.flat[n - 1][4:6]))
                p.setPen(QPen(QColor("#c2413a"), 1.6))
                p.drawEllipse(q, 7, 7)
                p.drawLine(q - QPointF(12, 0), q + QPointF(12, 0))
                p.drawLine(q - QPointF(0, 12), q + QPointF(0, 12))
            self.draw_view_tool(p)
            return
        for o in self.sel:
            p.setPen(QPen(blue, 1.4))
            p.setBrush(Qt.NoBrush)
            p.drawPath(v.map(self.outline(o)))
            if o.kind == "column" and not self.drag:    # el eje de cada columna de satín
                p.setPen(QPen(QColor("#33404d"), 1.2, Qt.DashLine))
                for xy in E.column_axes(o):
                    p.drawPolyline([v.map(QPointF(x, y)) for x, y in xy])
            if o.kind == "rails":
                self.draw_pairs(p, *o.contours)
                for i in E.rails_crossed(o):        # aviso en amarillo y negro: se ve sobre cualquier hilo
                    lines = [[v.map(QPointF(x, y)) for x, y in piece] for piece in E.rails_pieces(o)[i]]
                    for pen in (QPen(QColor("#111111"), 6), QPen(QColor("#ffd400"), 2.6)):
                        p.setPen(pen)
                        for line in lines:
                            p.drawPolyline(line)
            if self.tool == "nodes" and o.kind != "raw":
                for c in o.contours:
                    marks(c)
        hs = self.handles()
        if hs:
            p.setPen(QPen(blue, 1, Qt.DashLine))
            p.setBrush(Qt.NoBrush)
            p.drawRect(QRectF(hs["tl"], hs["br"]))
            p.setPen(QPen(blue, 1.4))
            p.setBrush(QColor("white"))
            for k, q in hs.items():
                (p.drawEllipse if k == "rot" else p.drawRect)(QRectF(q.x() - 5, q.y() - 5, 10, 10))
        if self.draft and self.tool == "rails":
            self.paint_rails_draft(p)
        elif self.draft:
            box = self.tool in ("rect", "ellipse")
            if box:
                path = QPainterPath()
                r = QRectF(QPointF(*self.draft[0][:2]), self.mouse).normalized()
                (path.addRect if self.tool == "rect" else path.addEllipse)(r)
            else:
                nodes = self.draft + [[self.mouse.x(), self.mouse.y(), 0]]
                path = self.outline(E.Obj(contours=[nodes], closed=self.tool == "fill" and len(nodes) > 2))
            p.setPen(QPen(QColor(self.color), 2))
            p.setBrush(Qt.NoBrush)
            p.drawPath(v.map(path))
            if not box:
                marks(self.draft)
        self.draw_view_tool(p)

    def draw_outlines(self, p):
        """El dibujo de cada objeto, tal como se trazó."""
        v = self.view()
        p.setBrush(Qt.NoBrush)
        for o in self.objs:
            if o.visible:
                c = QColor(o.color)
                p.setPen(QPen(c.darker(130) if c.lightness() < 200 else QColor("#7d8891"), 1.3))
                p.drawPath(v.map(self.outline(o)))

    def draw_needles(self, p, n):
        """Cada lugar donde entra la aguja, hasta la puntada `n`."""
        if self.needles is None or self.needles[0] != n:
            pts = [QPointF(*s[4:6]) for s in self.flat[:n]]
            if pts:
                pts.append(QPointF(*self.flat[0][2:4]))
            self.needles = n, QPolygonF(self.view().map(QPolygonF(pts)))
        for pen in (QPen(QColor("white"), 4.4, Qt.SolidLine, Qt.RoundCap),
                    QPen(QColor("#111111"), 2.6, Qt.SolidLine, Qt.RoundCap)):
            p.setPen(pen)
            p.drawPoints(self.needles[1])

    def draw_view_tool(self, p):
        """La regla y el recuadro de zoom."""
        if self.zbox:
            p.setPen(QPen(QColor("#0b6bcb"), 1.4, Qt.DashLine))
            p.setBrush(QColor(11, 107, 203, 30))
            p.drawRect(QRectF(*self.zbox).normalized())
        if not self.ruler:
            return
        a = self.ruler[0]
        b = self.ruler[1] if len(self.ruler) > 1 else (self.mouse.x(), self.mouse.y())
        qa, qb = self.view().map(QPointF(*a)), self.view().map(QPointF(*b))
        for pen in (QPen(QColor("white"), 4), QPen(QColor("#0b6bcb"), 1.8)):
            p.setPen(pen)
            p.drawLine(qa, qb)
            for q in (qa, qb):
                p.drawLine(q - QPointF(6, 0), q + QPointF(6, 0))
                p.drawLine(q - QPointF(0, 6), q + QPointF(0, 6))
        text = f"{E.dist(a, b):.2f} mm"
        box = QRectF(p.fontMetrics().boundingRect(text)).adjusted(-7, -4, 7, 4)
        box.moveCenter((qa + qb) / 2 - QPointF(0, 16))
        p.setPen(QPen(QColor("#0b6bcb"), 1.2))
        p.setBrush(QColor("white"))
        p.drawRoundedRect(box, 3, 3)
        p.setPen(QColor("#1d2329"))
        p.drawText(box, Qt.AlignCenter, text)

    def paint_rails_draft(self, p):
        """Los dos bordes y las parejas de la columna que se está dibujando."""
        v, mouse = self.view(), [self.mouse.x(), self.mouse.y(), 0]
        waiting = len(self.draft) % 2          # falta el punto de enfrente: sigue al ratón
        a, b, _ = E.pair_up(self.draft + [mouse] if waiting else self.draft)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(QColor(self.color), 2))
        for side in (a, b):
            if len(side) > 1:
                p.drawPath(v.map(self.outline(E.Obj(contours=[side], closed=False))))
        self.draw_pairs(p, a, b)
        if not waiting:                        # guía hacia el par siguiente
            end = min((a[-1], b[-1]), key=lambda n: E.dist(n, mouse))
            p.setPen(QPen(QColor(self.color), 1, Qt.DotLine))
            p.drawLine(v.map(QPointF(end[0], end[1])), v.map(self.mouse))
        p.setPen(QPen(QColor("#0b6bcb"), 1.4))
        p.setBrush(QColor("white"))
        for nd in self.draft:
            q = v.map(QPointF(nd[0], nd[1]))
            (p.drawEllipse if nd[2] else p.drawRect)(QRectF(q.x() - 4, q.y() - 4, 8, 8))

    def add_side_point(self, pos, mm, curve):
        """Un clic de la herramienta de columna: completa un par o empieza el siguiente."""
        node = [*mm, curve]
        if len(self.draft) % 2:                # enfrente de su pareja; muy cerca, hacen punta
            other = self.draft[-1]
            if (self.view().map(QPointF(other[0], other[1])) - pos).manhattanLength() < SNAP:
                node[:2] = other[:2]
        before = E.pair_up(self.draft)[2]
        self.draft.append(node)
        turned = E.pair_up(self.draft)[2] > before
        self.info.emit("Ese par estaba al revés: lo di la vuelta para que los bordes no se crucen."
                       if turned else HINT["rails"])

    # --- interacción
    def set_tool(self, t, keep=False):
        """Cambia de herramienta. `keep` conserva los puntos que ya se habían puesto."""
        self.tool = t
        if not keep:
            self.draft = []
        if t in ("run", "satin", "rails", "fill"):      # cada una dibuja con su propia puntada
            self.next_kind = None
        self.view_mode, self.ruler, self.zbox = None, [], None
        self.set_cursor()
        self.info.emit(HINT.get(t, ""))
        self.mode_changed.emit()
        self.setFocus()
        self.update()

    def pick(self, mm):
        tol = 5 / self.z
        for o in reversed(self.objs):
            x0, y0, x1, y1 = o.bounds()
            if not o.visible or o.locked or not (x0 - tol <= mm[0] <= x1 + tol and y0 - tol <= mm[1] <= y1 + tol):
                continue
            if o.kind == "raw":
                if any(abs(a[0] - mm[0]) < tol + 1 and abs(a[1] - mm[1]) < tol + 1
                       for c in o.contours for a in c):
                    return o
                continue
            if o.kind in ("fill", "column", "rails") and self.outline(o).contains(QPointF(*mm)):
                return o
            m = tol + (o.width / 2 if o.kind in ("satin", "zigzag") else o.width if o.kind == "estitch" else 0)
            for c in o.contours:
                pts = E.flatten(c, o.closed)
                if len(pts) > 1 and LineString(pts).distance(Point(mm)) < m:
                    return o
        return None

    def hit_node(self, pos):
        for o in self.sel:
            for c in o.contours if o.kind != "raw" else []:
                for i, nd in enumerate(c):
                    if (self.view().map(QPointF(nd[0], nd[1])) - pos).manhattanLength() < 10:
                        return o, c, i
        return None

    def mousePressEvent(self, e):
        pos, mm = e.position(), self.to_mm(e.position())
        if e.button() == Qt.MiddleButton or e.button() == Qt.LeftButton and e.modifiers() & Qt.AltModifier:
            self.drag = ("pan", pos, QPointF(self.off))
            return
        if self.view_mode:
            if e.button() != Qt.LeftButton:
                return
            if self.view_mode == "pan":
                self.drag = ("pan", pos, QPointF(self.off))
                self.setCursor(Qt.ClosedHandCursor)
            elif self.view_mode == "zoombox":
                self.drag, self.zbox = ("zoom", pos), (pos, pos)
            else:
                self.ruler = (self.ruler if len(self.ruler) == 1 else []) + [mm]
                self.mouse = QPointF(*mm)
                if len(self.ruler) == 2:
                    self.info.emit(f"Distancia: {E.dist(*self.ruler):.2f} mm. Otro clic empieza una medida nueva.")
            self.update()
            return
        if self.sim is not None:
            return
        t, right = self.tool, e.button() == Qt.RightButton
        if t in ("run", "satin", "fill"):
            self.draft.append([*mm, int(right)])
        elif t == "rails":
            self.add_side_point(pos, mm, int(right))
        elif t in ("rect", "ellipse"):
            self.draft = [[*mm, 0]]
        elif t == "nodes":
            h = self.hit_node(pos)
            if h and right:
                h[1][h[2]][2] = 1 - h[1][h[2]][2]
                self.changed.emit()
            elif h:
                self.drag, self.last_node = ("node", h), h
            else:
                self.choose(self.pick(mm), e.modifiers())
        elif not right:
            for k, q in self.handles().items():
                if (q - pos).manhattanLength() < 13:
                    self.drag = (k, mm, copy.deepcopy(self.sel), self.sel_rect(), False)
                    return
            o = self.pick(mm)
            if o is None or not has(self.sel, o) or e.modifiers() & Qt.ShiftModifier:
                self.choose(o, e.modifiers())
            if self.sel:
                self.drag = ("move", mm, copy.deepcopy(self.sel), self.sel_rect(), False)
        self.update()

    def unit(self, o):
        """El objeto y los de su grupo, que se eligen juntos."""
        if o.group is None:
            return [o]
        return [o] + [x for x in self.objs if x is not o and x.group == o.group and not x.locked]

    def choose(self, o, mods=Qt.NoModifier):
        unit = self.unit(o) if o else []
        if mods & Qt.ShiftModifier and o:
            self.sel = ([x for x in self.sel if not has(unit, x)] if has(self.sel, o) else
                        self.sel + [x for x in unit if not has(self.sel, x)])
        else:
            self.sel = unit
        self.last_node = None
        self.selected.emit()

    def mouseMoveEvent(self, e):
        mm = self.to_mm(e.position())
        self.mouse = QPointF(*mm)
        if len(self.ruler) == 1:
            self.info.emit(f"Distancia: {E.dist(self.ruler[0], mm):.2f} mm")
            self.update()
        if self.drag:
            k = self.drag[0]
            if k == "zoom":
                self.zbox = (self.drag[1], e.position())
                self.update()
                return
            if k == "pan":
                self.off = self.drag[2] + e.position() - self.drag[1]
                self.touched = True
                self.dirty()
                return
            if k == "node":
                o, c, i = self.drag[1]
                if o.kind == "rails":
                    self.drag_side(o, c, i, mm, e)
                else:
                    c[i][0], c[i][1] = mm
            else:
                self.transform_drag(k, mm, e.modifiers())
        if self.drag or self.draft:
            self.update()

    def drag_side(self, o, c, i, mm, e):
        """Mueve un punto de un lado; con Mayús, el par entero."""
        other = o.contours[1 if c is o.contours[0] else 0][i]
        if e.modifiers() & Qt.ShiftModifier:
            other[0] += mm[0] - c[i][0]
            other[1] += mm[1] - c[i][1]
            c[i][0], c[i][1] = mm
        elif (self.view().map(QPointF(other[0], other[1])) - e.position()).manhattanLength() < SNAP:
            c[i][0], c[i][1] = other[0], other[1]       # junto a su pareja: vuelve a ser punta
        else:
            c[i][0], c[i][1] = mm
        if E.rails_crossed(o):
            self.info.emit("Los dos bordes se atraviesan en el tramo marcado en amarillo: separa o intercambia esos puntos.")
        else:
            self.info.emit(HINT["nodes"])

    def transform_drag(self, k, mm, mods):
        _, start, orig, r, moved = self.drag
        da = 0
        if k == "move":
            dx, dy = mm[0] - start[0], mm[1] - start[1]
            if math.hypot(dx, dy) * self.z < 3 and not moved:
                return

            def fn(x, y):
                return x + dx, y + dy
        elif k == "rot":
            cx, cy = r.center().x(), r.center().y()
            da = math.degrees(math.atan2(mm[1] - cy, mm[0] - cx)) + 90
            if mods & Qt.ShiftModifier:
                da = round(da / 15) * 15
            ca, sa = math.cos(math.radians(da)), math.sin(math.radians(da))

            def fn(x, y):
                return cx + (x - cx) * ca - (y - cy) * sa, cy + (x - cx) * sa + (y - cy) * ca
        else:
            ax = r.right() if "l" in k else r.left()
            ay = r.bottom() if "t" in k else r.top()
            s = max(abs(mm[0] - ax) / max(r.width(), .1), abs(mm[1] - ay) / max(r.height(), .1), 0.05)

            def fn(x, y):
                return ax + (x - ax) * s, ay + (y - ay) * s
        for o, src in zip(self.sel, orig):
            o.contours = src.contours
            o.transform(fn)
            o.angle = (src.angle + da + 90) % 180 - 90 if da else src.angle
        self.drag = (k, start, orig, r, True)

    def mouseReleaseEvent(self, e):
        d, self.drag = self.drag, None
        if self.view_mode:
            if d and d[0] == "zoom":
                start, end = d[1], e.position()
                self.set_view(None)
                if abs(end.x() - start.x()) > 8 and abs(end.y() - start.y()) > 8:
                    self.fit(QRectF(QPointF(*self.to_mm(start)), QPointF(*self.to_mm(end))).normalized())
                else:                           # un clic sin arrastrar: el doble de cerca ahí
                    self.zoom(2, end)
            else:
                self.set_cursor()
            return
        if d and (d[0] == "node" or len(d) == 5 and d[4]):
            self.changed.emit()
        elif self.draft and self.tool in ("rect", "ellipse"):
            x0, y0 = self.draft[0][:2]
            x1, y1 = self.to_mm(e.position())
            self.draft = []
            if abs(x1 - x0) > 1 and abs(y1 - y0) > 1:
                if self.tool == "rect":
                    c = [[x0, y0, 0], [x1, y0, 0], [x1, y1, 0], [x0, y1, 0]]
                else:
                    cx, cy, rx, ry = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2, (y1 - y0) / 2
                    c = [[cx + rx * math.cos(a * math.pi / 6), cy + ry * math.sin(a * math.pi / 6), 1]
                         for a in range(12)]
                kind = self.next_kind or "fill"
                self.add([E.Obj(kind, [c], True, self.color, "Rectángulo" if self.tool == "rect" else "Elipse",
                                length=2.5 if kind in ("run", "triple") else 4.0)])
        self.update()

    def mouseDoubleClickEvent(self, e):
        if self.view_mode:                  # el segundo clic cuenta como uno más
            self.mousePressEvent(e)
            return
        if self.sim is not None:
            return
        if self.tool in ("run", "satin", "fill"):
            if e.button() == Qt.RightButton:    # dos puntos curvos rápidos, no terminar
                self.mousePressEvent(e)
            else:
                self.finish()
        elif self.tool == "rails":
            # el segundo clic sobre el mismo sitio cierra el par en punta; con dos pares o más, termina
            if e.button() == Qt.RightButton:
                self.mousePressEvent(e)
                return
            if len(self.draft) % 2:
                self.mousePressEvent(e)
            if len(self.draft) >= 4:
                self.finish()
        elif self.tool == "nodes" and len(self.sel) == 1 and self.sel[0].kind == "rails":
            o = self.sel[0]
            hit = E.rails_nearest(o, self.to_mm(e.position()))
            if hit and hit[0] < 25 / self.z and not self.hit_node(e.position()):
                E.add_pair(o, hit[1], hit[2])
                self.changed.emit()
        elif self.tool == "nodes" and len(self.sel) == 1 and self.sel[0].kind != "raw":
            mm, best, o = self.to_mm(e.position()), None, self.sel[0]
            for c in o.contours:
                for i in range(len(c) if o.closed else len(c) - 1):
                    a, b = c[i], c[(i + 1) % len(c)]
                    d = E.dist(a, mm) + E.dist(mm, b) - E.dist(a, b)
                    if best is None or d < best[0]:
                        best = (d, c, i)
            if best and best[0] < 25 / self.z and not self.hit_node(e.position()):
                best[1].insert(best[2] + 1, [*mm, 0])
                self.changed.emit()

    def add(self, objs):
        self.objs += objs
        self.sel = list(objs)
        self.changed.emit()

    def finish_rails(self):
        a, b, _ = E.pair_up(self.draft)
        pairs = [(m, n) for i, (m, n) in enumerate(zip(a, b))       # un par repetido no cuenta
                 if i == 0 or max(E.dist(m, a[i - 1]), E.dist(n, b[i - 1])) > 2 / self.z]
        a, b = [m for m, _ in pairs], [n for _, n in pairs]
        if len(pairs) < 2 or E.rails_widest(E.Obj("rails", [a, b], False)) < 0.5:
            self.info.emit("Hacen falta al menos dos pares y algo de ancho entre los dos lados.")
            return
        lonely = len(self.draft) % 2
        self.draft = []
        self.add([E.Obj("rails", [a, b], False, self.color, "Columna")])
        if lonely:
            self.info.emit("El último clic quedó sin pareja y no se usó.")
        self.update()

    def finish(self):
        if self.tool == "rails":
            if self.draft:
                self.finish_rails()
            return
        d, self.draft = self.draft, []
        d = [n for i, n in enumerate(d) if i == 0 or E.dist(n, d[i - 1]) > 2 / self.z]
        if len(d) >= (3 if self.tool == "fill" else 2):
            kind = self.next_kind or self.tool
            self.add([E.Obj(kind, [d], self.tool == "fill", self.color, NAMES[kind],
                            length=2.5 if kind in ("run", "triple") else 4.0)])
        self.update()

    def delete(self):
        n, self.last_node = self.last_node, None
        if self.tool == "nodes" and n and has(self.sel, n[0]):
            if n[2] < len(n[1]) and len(n[1]) > (3 if n[0].closed else 2):
                if n[0].kind == "rails":        # se quita el par completo
                    for c in n[0].contours:
                        del c[n[2]]
                else:
                    del n[1][n[2]]
        else:
            self.objs = [o for o in self.objs if not has(self.sel, o)]
            self.sel = []
        self.changed.emit()

    def keyPressEvent(self, e):
        k = e.key()
        if k == Qt.Key_Escape and self.view_mode:
            self.set_view(None)
            return
        if self.sim is not None:
            return
        if k in (Qt.Key_Return, Qt.Key_Enter):
            self.finish()
        elif k == Qt.Key_Escape:
            self.draft = []
            self.choose(None)
        elif k == Qt.Key_Backspace and self.draft:
            self.draft.pop()
        elif k in (Qt.Key_Delete, Qt.Key_Backspace) and self.sel:
            self.delete()
        elif k in (Qt.Key_Left, Qt.Key_Right, Qt.Key_Up, Qt.Key_Down) and self.sel:
            s = 5 if e.modifiers() & Qt.ShiftModifier else 0.5
            dx = s * ((k == Qt.Key_Right) - (k == Qt.Key_Left))
            dy = s * ((k == Qt.Key_Down) - (k == Qt.Key_Up))
            for o in self.sel:
                o.transform(lambda x, y: (x + dx, y + dy))
            self.changed.emit()
        else:
            super().keyPressEvent(e)
        self.update()

    def wheelEvent(self, e):
        f = min(max(self.z * 1.0015 ** e.angleDelta().y(), min(0.5, self.z)), 120) / self.z
        self.off = e.position() + (self.off - e.position()) * f
        self.z *= f
        self.touched = True
        self.dirty()
