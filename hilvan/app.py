"""Ventana principal de Hilván."""
import copy
import os
import sys

from PySide6.QtCore import (QEvent, QLibraryInfo, QPointF, QRectF, QSettings, QSize, Qt, QTimer, QTranslator,
                            Signal)
from PySide6.QtGui import (QAction, QActionGroup, QColor, QFont, QIcon, QKeySequence, QPainter,
                           QPainterPath, QPen, QPixmap)
from PySide6.QtWidgets import (QAbstractItemView, QAbstractSpinBox, QApplication, QCheckBox, QColorDialog, QComboBox,
                               QDialog, QDialogButtonBox, QDockWidget, QDoubleSpinBox, QFileDialog,
                               QFontComboBox, QFormLayout, QFrame, QGroupBox, QHBoxLayout, QLabel,
                               QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMessageBox,
                               QPlainTextEdit, QPushButton, QScrollArea, QSizePolicy, QSlider, QSpinBox,
                               QTabWidget, QTextEdit, QToolBar, QToolButton, QTreeWidget, QTreeWidgetItem,
                               QVBoxLayout, QWidget)

from . import engine as E
from .canvas import DRAWING, HINT, HOOPS, NAMES, Canvas, has

THREADS = ["#111111", "#4d4d4d", "#9a9a9a", "#d9d9d9", "#ffffff", "#f3e7cf", "#d8b98a", "#9c6b3f",
           "#5b3a21", "#7a1022", "#c8102e", "#ef5350", "#f7a1b5", "#e0457b", "#9c2a7a", "#5e2d91",
           "#9a86d6", "#1b2a5e", "#1f4e9c", "#2f86d6", "#8cc7ee", "#0f7c86", "#46bfb4", "#0f5132",
           "#1d8a43", "#7cc04b", "#c9dc58", "#fff06a", "#fbc21a", "#f08a1c", "#d9531e", "#b8892b"]
KINDS = [("fill", "Relleno tatami"), ("column", "Satín por trazo"), ("satin", "Satín"),
         ("rails", "Satín de dos lados"), ("run", "Corrido"), ("triple", "Corrido triple"), ("zigzag", "Zigzag"),
         ("estitch", "Puntada E")]
KNAME = dict(KINDS, raw="Importado")
# barra rápida y menú Puntada: (puntada, nombre corto, nombre en el menú)
STITCHES = [("Contorno", [("run", "Corrido", "Corrido"), ("triple", "Triple", "Corrido triple"),
                          ("satin", "Satín", "Satín de contorno"), ("zigzag", "Zigzag", "Zigzag"),
                          ("estitch", "E", "Puntada E")]),
            ("Relleno", [("column", "Satín", "Satín de relleno"), ("fill", "Tatami", "Tatami")])]
UNDER_TYPES = [("borde", "Borde"), ("centro", "Centro"), ("zigzag", "Zigzag"), ("tatami", "Tatami")]
# campo, nombre, mínimo, máximo, paso, ayuda, tipos de refuerzo que lo usan
UNDER_FIELDS = [
    ("length", "Largo", 0.5, 10, 0.1, "Largo máximo de cada puntada", ("borde", "centro", "zigzag", "tatami")),
    ("spacing", "Separación", 0.3, 10, 0.1, "Distancia entre pasadas", ("zigzag", "tatami")),
    ("margin", "Margen", 0, 10, 0.05, "Cuánto se mete desde el borde; en Centro, desde las puntas",
     ("borde", "centro", "zigzag", "tatami")),
]
TOOLS = [("select", "Seleccionar"), ("nodes", "Nodos"), ("run", "Corrido"), ("satin", "Satín"), ("rails", "Columna"),
         ("fill", "Relleno"), ("rect", "Rectángulo"), ("ellipse", "Elipse")]

# Los dos juegos de teclas. (acción, sección, nombre, teclas de Digitalizador, teclas de Hilván)
KEYSETS = [("digitalizador", "Digitalizador"), ("hilvan", "Hilván")]
KEYS = [
    ("select", "Herramientas", "Seleccionar", ["O"], ["V"]),
    ("nodes", "Herramientas", "Nodos", ["H"], ["N"]),
    ("fill", "Herramientas", "Relleno", ["F3"], ["F"]),
    ("rails", "Herramientas", "Columna de dos lados", ["F4", "Shift+A"], ["C"]),
    ("draw_column", "Herramientas", "Satín por trazo", ["F5"], []),
    ("run", "Herramientas", "Corrido", ["F8", "Shift+N"], ["R"]),
    ("draw_triple", "Herramientas", "Corrido triple", ["F9"], []),
    ("satin", "Herramientas", "Satín de ancho fijo", [], ["S"]),
    ("rect", "Herramientas", "Rectángulo", [], ["M"]),
    ("ellipse", "Herramientas", "Elipse", [], ["E"]),
    ("text", "Herramientas", "Texto", ["A"], ["X"]),
    ("measure", "Herramientas", "Medir distancia", ["M"], []),
    ("to_satin", "Puntada", "Pasar a satín", ["Shift+I"], []),
    ("to_tatami", "Puntada", "Pasar a tatami", ["Shift+M"], []),
    ("underlay", "Puntada", "Refuerzo sí / no", ["U"], []),
    ("recalc", "Puntada", "Recalcular puntadas", ["G"], []),
    ("next", "Selección y objetos", "Objeto siguiente", ["Tab"], ["Tab"]),
    ("prev", "Selección y objetos", "Objeto anterior", ["Shift+Tab"], ["Shift+Tab"]),
    ("deselect", "Selección y objetos", "Quitar la selección", ["X"], []),
    ("group", "Selección y objetos", "Agrupar", ["Ctrl+G"], ["Ctrl+G"]),
    ("ungroup", "Selección y objetos", "Desagrupar", ["Ctrl+U"], ["Ctrl+U"]),
    ("lock", "Selección y objetos", "Bloquear", ["K"], []),
    ("unlock", "Selección y objetos", "Desbloquear todo", ["Shift+K"], []),
    ("mirror_h", "Selección y objetos", "Reflejar horizontal", ["Ctrl+1"], []),
    ("mirror_v", "Selección y objetos", "Reflejar vertical", ["Alt+1"], []),
    ("real", "Ver", "Vista realista", ["T"], ["T"]),
    ("stitches", "Ver", "Ver puntadas", ["S"], []),
    ("outlines", "Ver", "Ver contornos", ["L"], []),
    ("needles", "Ver", "Ver puntos de aguja", ["."], []),
    ("marks", "Ver", "Ver cortes y saltos", ["Shift+C"], ["J"]),
    ("grid", "Ver", "Cuadrícula", ["Shift+G"], []),
    ("zoombox", "Ver", "Zoom con recuadro", ["B"], []),
    ("zoom_in", "Ver", "Acercar", ["Z"], []),
    ("zoom_out", "Ver", "Alejar", ["Shift+Z"], []),
    ("real_size", "Ver", "Tamaño real", ["1"], []),
    ("all", "Ver", "Ver todo", ["0"], []),
    ("selection", "Ver", "Ver la selección", ["Shift+0"], ["Z"]),
    ("hoop", "Ver", "Ajustar al bastidor", [], ["0"]),
    ("pan", "Ver", "Mover la vista", ["P"], []),
    ("sim", "Ver", "Simulador", ["Shift+R"], []),
]
# iguales en los dos juegos
FIXED_KEYS = [
    ("Al dibujar", "Terminar", "Enter"), ("Al dibujar", "Borrar el último punto", "Retroceso"),
    ("Al dibujar", "Cancelar", "Esc"),
    ("Selección y objetos", "Eliminar", "Supr"),
    ("Selección y objetos", "Mover 0.5 mm (con Mayús, 5 mm)", "Flechas"),
    ("Archivo y edición", "Nuevo · Abrir · Guardar", "Ctrl+N · Ctrl+O · Ctrl+S"),
    ("Archivo y edición", "Importar · Exportar a máquina", "Ctrl+I · Ctrl+E"),
    ("Archivo y edición", "Deshacer · Rehacer", "Ctrl+Z · Ctrl+Y"),
    ("Archivo y edición", "Copiar · Pegar · Duplicar", "Ctrl+C · Ctrl+V · Ctrl+D"),
    ("Archivo y edición", "Seleccionar todo · Centrar", "Ctrl+A · Ctrl+M"),
]


def keys_of(name, keyset):
    row = next(r for r in KEYS if r[0] == name)
    return row[3 if keyset == "digitalizador" else 4]


def typing():
    """¿El teclado está en un campo donde se escribe?"""
    w = QApplication.focusWidget()
    return isinstance(w, (QLineEdit, QAbstractSpinBox, QTextEdit, QPlainTextEdit)) or \
        isinstance(w, QComboBox) and w.isEditable()


def stitch_icon(kind):
    """El dibujo de cada puntada para la barra rápida."""
    pm = QPixmap(48, 48)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    ink, acc = QColor("#33404d"), QColor("#c2413a")

    def line(width, color=acc):
        p.setPen(QPen(color, width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))

    if kind == "run":
        line(4.5)
        for x in (5, 19, 33):
            p.drawLine(x, 24, x + 9, 24)
    elif kind == "triple":
        line(3.2)
        for y in (16, 24, 32):
            for x in (5, 19, 33):
                p.drawLine(x, y, x + 9, y)
    elif kind == "satin":
        line(2.8)
        for x in range(6, 45, 5):
            p.drawLine(x, 14, x, 34)
    elif kind == "zigzag":
        line(3.2)
        p.drawPolyline([QPointF(x, 12 if i % 2 else 36) for i, x in enumerate(range(5, 46, 8))])
    elif kind == "estitch":
        line(3.6)
        p.drawLine(5, 35, 43, 35)
        for x in (7, 19, 31, 43):
            p.drawLine(x, 35, x, 12)
    elif kind == "column":
        path = QPainterPath()
        path.addEllipse(QRectF(5, 9, 38, 30))
        p.setClipPath(path)
        line(3.4)
        for x in range(-24, 56, 5):
            p.drawLine(x, 44, x + 22, 4)
        p.setClipping(False)
        line(2, ink)
        p.drawPath(path)
    else:                               # tatami: filas con las puntadas alternadas
        line(2.6)
        for row, y in enumerate(range(11, 42, 6)):
            for x in range(-4 + 8 * (row % 2), 44, 16):
                p.drawLine(max(x, 7), y, max(min(x + 11, 41), 7), y)
        line(2, ink)
        p.drawRect(5, 7, 38, 34)
    p.end()
    return QIcon(pm)


def swatch(color):
    pm = QPixmap(16, 16)
    pm.fill(QColor(color))
    p = QPainter(pm)
    p.setPen(QColor(0, 0, 0, 90))
    p.drawRect(0, 0, 15, 15)
    p.end()
    return QIcon(pm)


def tool_icon(kind):
    pm = QPixmap(48, 48)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    ink, acc = QColor("#33404d"), QColor("#c2413a")
    p.setPen(QPen(ink, 3.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    if kind == "select":
        path = QPainterPath(QPointF(14, 8))
        for x, y in ((14, 38), (22, 31), (27, 42), (32, 40), (27, 29), (37, 28)):
            path.lineTo(x, y)
        p.fillPath(path, ink)
    elif kind == "nodes":
        p.drawLine(10, 38, 24, 12)
        p.drawLine(24, 12, 39, 34)
        for x, y in ((10, 38), (24, 12), (39, 34)):
            p.fillRect(x - 5, y - 5, 10, 10, acc)
    elif kind == "run":
        p.setPen(QPen(acc, 4, Qt.DashLine))
        path = QPainterPath(QPointF(7, 36))
        path.cubicTo(18, 0, 30, 48, 41, 12)
        p.drawPath(path)
    elif kind == "satin":
        p.setPen(QPen(acc, 2.6))
        for i in range(10):
            p.drawLine(6 + i * 4, 34, 9 + i * 4, 14)
    elif kind == "rails":                # una hoja: dos bordes y las puntadas que giran entre ellos
        path = QPainterPath(QPointF(5, 43))
        path.cubicTo(4, 18, 20, 5, 44, 4)
        path.cubicTo(43, 28, 30, 44, 5, 43)
        p.fillPath(path, acc)
        p.setClipPath(path)
        p.setPen(QPen(QColor("#f6e3e1"), 2.2))
        for x0, y0, x1, y1 in ((0, 34, 17, 45), (2, 22, 30, 46), (8, 11, 39, 37), (19, 2, 47, 26), (33, -2, 49, 12)):
            p.drawLine(x0, y0, x1, y1)
        p.setClipping(False)
    elif kind == "fill":
        path = QPainterPath()
        path.addEllipse(7, 7, 34, 34)
        p.setClipPath(path)
        p.setPen(QPen(acc, 2.4))
        for i in range(12):
            p.drawLine(4, 6 + i * 4, 44, 2 + i * 4)
        p.setClipping(False)
        p.setPen(QPen(ink, 2.5))
        p.drawPath(path)
    elif kind == "rect":
        p.drawRect(9, 13, 30, 22)
    elif kind == "ellipse":
        p.drawEllipse(8, 12, 32, 24)
    elif kind == "text":
        f = QFont()
        f.setPixelSize(36)
        f.setBold(True)
        p.setFont(f)
        p.drawText(pm.rect(), Qt.AlignCenter, "A")
    p.end()
    return QIcon(pm)


def spin(lo, hi, val, step=0.1, suffix=" mm", dec=2):
    s = QDoubleSpinBox()
    s.setDecimals(dec)
    s.setRange(lo, hi)
    s.setSingleStep(step)
    s.setValue(val)
    s.setSuffix(suffix)
    s.setKeyboardTracking(False)
    return s


def fabric_note(cloth):
    """Lo que se le explica a la persona sobre la tela elegida."""
    if not cloth:
        return "Sin tela elegida: cada objeto se cose con sus propios valores."
    head = E.FABRICS[cloth["id"]]["note"] if cloth["id"] in E.FABRICS else "Tus propios valores."
    return (f"{head} Tirón {cloth['pull']:.2f} mm por lado, tatami a {cloth['tatami']:.2f} mm, separación del "
            f"satín al {round(cloth['satin'] * 100)} %. Punto de partida: pruébalo en un retazo.")


def ask(parent, title, rows):
    d = QDialog(parent)
    parent.last_dialog = d          # si se suelta aquí, Qt lo borra con sus campos antes de leerlos
    d.setWindowTitle(title)
    f = QFormLayout(d)
    for label, w in rows:
        f.addRow(w) if label is None else f.addRow(label, w)
    b = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    b.accepted.connect(d.accept)
    b.rejected.connect(d.reject)
    f.addRow(b)
    return bool(d.exec())


LOOSE = "Sin remate junto a un corte,\nel hilo se puede soltar."      # en dos renglones: así no se recorta
TIE_NAMES = [("Siempre", "always"), ("Solo en corte o color", "cut"), ("Nunca", "never")]


class JoinFields(QWidget):
    """Los remates y cortes, para la ventana del diseño y la pestaña del objeto."""
    changed = Signal(str, object)       # qué se cambió y su valor nuevo

    def __init__(self, values):
        super().__init__()
        f = QFormLayout(self)
        f.setContentsMargins(0, 0, 0, 0)
        self.ties = {}
        for key, label, tip in (("tie_in", "Rematar al empezar", "Al comienzo de cada tramo cosido"),
                                ("tie_out", "Rematar al terminar", "Al final de cada tramo cosido")):
            box = self.ties[key] = QComboBox()
            for name, when in TIE_NAMES:
                box.addItem(name, when)
            box.setToolTip(tip + ". El principio y el final del diseño cuentan como corte.")
            box.currentIndexChanged.connect(lambda _, k=key, w=box: self.changed.emit(k, w.currentData()))
            f.addRow(label, box)
        self.count = QSpinBox()
        self.count.setRange(1, 8)
        self.count.setKeyboardTracking(False)
        self.count.setToolTip("Puntadas cortas de ida y vuelta en cada remate")
        f.addRow("Puntadas de remate", self.count)
        self.length = spin(0.3, 3.0, E.LOCK, 0.1)
        self.length.setToolTip("Como mucho, el largo de la primera o la última puntada del tramo")
        f.addRow("Largo del remate", self.length)
        self.never = QComboBox()            # una lista: en algunos temas una casilla vacía parece marcada
        self.never.addItem("En saltos largos", False)
        self.never.addItem("Nunca", True)
        self.never.setToolTip("Nunca: para máquinas sin cortahilos; tampoco corta al cambiar de color.\n"
                              "En DST y JEF, un salto de más de 24 mm puede leerse como corte.")
        f.addRow("Cortar el hilo", self.never)
        self.trim = spin(0, E.MAX_TRIM, 2.0, 0.5)
        self.trim.setToolTip("Se corta el hilo cuando el salto es más largo que esto")
        f.addRow("Si salta más de", self.trim)
        self.warn = QLabel()                # ocupa su sitio aun vacío: al salir no aprieta la ventana
        f.addRow(self.warn)
        self.count.valueChanged.connect(lambda v: self.changed.emit("count", v))
        self.length.valueChanged.connect(lambda v: self.changed.emit("length", v))
        self.trim.valueChanged.connect(lambda v: self.changed.emit("trim", v))
        self.never.currentIndexChanged.connect(
            lambda _: self.changed.emit("trim", None if self.never.currentData() else self.trim.value()))
        self.changed.connect(lambda *_: self.sync_state())
        self.set(values)

    def set(self, v):
        self.blockSignals(True)
        for key, box in self.ties.items():
            box.setCurrentIndex(box.findData(v[key]))
        self.count.setValue(v["count"])
        self.length.setValue(v["length"])
        self.never.setCurrentIndex(int(v["trim"] is None))
        self.trim.setValue(E.JOINS["trim"] if v["trim"] is None else v["trim"])
        self.blockSignals(False)
        self.sync_state()

    def get(self):
        return E.join_rules(dict(tie_in=self.ties["tie_in"].currentData(), tie_out=self.ties["tie_out"].currentData(),
                                 count=self.count.value(), length=self.length.value(),
                                 trim=None if self.never.currentData() else self.trim.value()))

    def sync_state(self):
        ties = [box.currentData() for box in self.ties.values()]
        loose = "never" in ties
        self.warn.setText(LOOSE if loose else "\n")
        self.warn.setStyleSheet("background:#fff1c2;color:#4a3500;border:1px solid #d9a400;border-radius:3px;"
                                "padding:4px 6px" if loose else "border:1px solid transparent;padding:4px 6px")
        for w in (self.count, self.length):
            w.setEnabled(ties != ["never", "never"])
        self.trim.setEnabled(not self.never.currentData())


class Main(QMainWindow):
    def __init__(self):
        super().__init__()
        self.c = Canvas()
        self.setCentralWidget(self.c)
        self.path, self.clip, self.loading = None, [], False
        self.fabric = self.custom = None        # tela del diseño y la última personalizada
        self.joins = None                       # remates y cortes del diseño; None = los de siempre
        self.hist, self.hi, self.saved = [E.dumps([])], 0, E.dumps([])
        self.settings = QSettings("hilvan", "hilvan")
        self.keyset = self.settings.value("atajos")
        if self.keyset not in dict(KEYSETS):
            self.keyset = "digitalizador"
        self.keyed, self.plain, self.viewing = {}, [], []   # con tecla; todas; las que solo miran
        self.build_docks()
        self.build_actions()
        self.build_stitch_bar()
        self.build_fabric_bar()
        self.stat = QLabel()
        self.statusBar().addPermanentWidget(self.stat)
        self.c.info.connect(self.statusBar().showMessage)
        self.c.changed.connect(self.commit)
        self.c.selected.connect(self.sync_sel)
        self.timer = QTimer(self, interval=30)
        self.timer.timeout.connect(self.tick)
        self.c.mode_changed.connect(self.sync_modes)
        self.resize(1320, 820)
        self.apply_keys()
        self.c.set_tool("select")
        self.refresh()
        QApplication.instance().installEventFilter(self)

    # --- construcción
    def act(self, menu, text, fn, key=None, check=None, name=None, view=False):
        """Una acción de menú. `name` la une a la tabla de teclas; `view` = solo mira, no edita."""
        a = QAction(text, self)
        if key:
            a.setShortcut(QKeySequence(key))
        if check is None:
            a.triggered.connect(lambda *_: fn())
        else:
            a.setCheckable(True)
            a.setChecked(check)
            a.toggled.connect(fn)
        if menu is not None:
            menu.addAction(a)
        if name:
            self.keyed[name] = a
        self.plain.append(a)
        if view:
            self.viewing.append(a)
        return a

    def build_actions(self):
        mb = self.menuBar()
        m = mb.addMenu("&Archivo")
        self.act(m, "Nuevo", self.new, "Ctrl+N")
        self.act(m, "Abrir…", self.open, "Ctrl+O")
        self.act(m, "Guardar", self.save, "Ctrl+S")
        self.act(m, "Guardar como…", self.save_as, "Ctrl+Shift+S")
        m.addSeparator()
        self.act(m, "Importar SVG o archivo de máquina…", self.import_file, "Ctrl+I")
        self.act(m, "Exportar a máquina (DST, PES…)…", self.export, "Ctrl+E")
        self.act(m, "Exportar vista como PNG…", self.export_png)
        m.addSeparator()
        self.act(m, "Salir", self.close, "Ctrl+Q")

        m = mb.addMenu("&Editar")
        self.act(m, "Deshacer", lambda: self.step(-1), "Ctrl+Z")
        self.act(m, "Rehacer", lambda: self.step(1), "Ctrl+Y")
        m.addSeparator()
        self.act(m, "Copiar", self.copy, "Ctrl+C")
        self.act(m, "Pegar", self.paste, "Ctrl+V")
        self.act(m, "Duplicar", lambda: (self.copy(), self.paste()), "Ctrl+D")
        self.act(m, "Eliminar\tSupr", self.c.delete)
        m.addSeparator()
        self.act(m, "Seleccionar todo", self.select_all, "Ctrl+A")
        self.act(m, "Objeto siguiente", lambda: self.cycle(1), name="next")
        self.act(m, "Objeto anterior", lambda: self.cycle(-1), name="prev")
        self.act(m, "Quitar la selección", lambda: self.c.choose(None), name="deselect")
        m.addSeparator()
        self.act(m, "Agrupar", self.group, name="group")
        self.act(m, "Desagrupar", self.ungroup, name="ungroup")
        self.act(m, "Bloquear", self.lock_objects, name="lock")
        self.act(m, "Desbloquear todo", self.unlock_all, name="unlock")
        m.addSeparator()
        self.act(m, "Reflejar horizontal", lambda: self.mirror(-1, 1), name="mirror_h")
        self.act(m, "Reflejar vertical", lambda: self.mirror(1, -1), name="mirror_v")
        self.act(m, "Centrar en el bastidor", self.center, "Ctrl+M")
        m.addSeparator()
        self.act(m, "Remates y cortes…", self.edit_joins)
        sm = m.addMenu("Atajos de teclado")
        g = QActionGroup(self)
        for key, label in KEYSETS:
            a = self.act(sm, label, lambda key=key: self.set_keyset(key), view=True)
            a.setCheckable(True)
            a.setChecked(key == self.keyset)
            g.addAction(a)
        sm.addSeparator()
        self.act(sm, "Tabla de teclas…", self.show_keys, view=True)

        tools = mb.addMenu("&Herramientas")
        self.tool_group = QActionGroup(self)
        self.tool_actions = {}
        for t, label in TOOLS:
            a = QAction(tool_icon(t), label, self, checkable=True, checked=t == "select")
            a.triggered.connect(lambda _, t=t: self.c.set_tool(t))
            self.tool_group.addAction(a)
            self.tool_actions[t] = self.keyed[t] = a
            self.plain.append(a)
        text = self.act(None, "Texto", self.text, name="text")
        text.setIcon(tool_icon("text"))
        for t in ("select", "nodes"):
            tools.addAction(self.tool_actions[t])
        tools.addSeparator()
        tools.addAction(self.tool_actions["run"])
        self.act(tools, "Corrido triple", lambda: self.draw_with("run", "triple"), name="draw_triple")
        tools.addAction(self.tool_actions["satin"])
        self.act(tools, "Satín por trazo", lambda: self.draw_with("fill", "column"), name="draw_column")
        for t in ("rails", "fill", "rect", "ellipse"):
            tools.addAction(self.tool_actions[t])
        tools.addAction(text)
        tools.addSeparator()
        self.view_actions = {}
        self.view_actions["measure"] = self.act(tools, "Medir distancia", lambda v: self.view_mode("measure", v),
                                                check=False, name="measure", view=True)

        m = mb.addMenu("&Puntada")
        self.stitch_group = QActionGroup(self)
        self.stitch_group.setExclusionPolicy(QActionGroup.ExclusionPolicy.ExclusiveOptional)
        self.stitch_actions = {}
        for section, items in STITCHES:
            m.addSection(section)
            for kind, short, label in items:
                a = self.stitch_actions[kind] = QAction(stitch_icon(kind), label, self, checkable=True)
                a.setIconText(short)
                a.setToolTip(f"{label}: cambia lo seleccionado o lo próximo que dibujes")
                a.triggered.connect(lambda _, k=kind: self.use_stitch(k))
                self.stitch_group.addAction(a)
                m.addAction(a)
                self.plain.append(a)
        m.addSeparator()
        self.act(m, "Pasar a satín", self.to_satin, name="to_satin")
        self.act(m, "Pasar a tatami", self.to_tatami, name="to_tatami")
        self.act(m, "Refuerzo sí / no", self.toggle_underlay, name="underlay")
        m.addSeparator()
        self.act(m, "Recalcular puntadas", self.recalc, name="recalc")

        m = mb.addMenu("&Imagen")
        self.act(m, "Imagen de fondo para calcar…", self.load_image)
        self.act(m, "Mostrar imagen", self.show_image, check=True)
        self.act(m, "Quitar imagen", self.clear_image)
        m.addSeparator()
        self.act(m, "Digitalizar imagen automáticamente…", self.auto)

        m = mb.addMenu("&Ver")
        self.act(m, "Vista realista", self.set_real, check=True, name="real", view=True)
        self.act(m, "Ver puntadas", self.set_stitches, check=True, name="stitches", view=True)
        self.act(m, "Ver contornos", lambda v: self.set_view_flag("show_outlines", v), check=False,
                 name="outlines", view=True)
        self.act(m, "Ver puntos de aguja", lambda v: self.set_view_flag("show_needles", v), check=False,
                 name="needles", view=True)
        self.act(m, "Ver cortes y saltos", self.set_marks, check=False, name="marks", view=True)
        self.act(m, "Cuadrícula", lambda v: self.set_view_flag("grid", v), check=True, name="grid", view=True)
        m.addSeparator()
        self.view_actions["zoombox"] = self.act(m, "Zoom con recuadro", lambda v: self.view_mode("zoombox", v),
                                                check=False, name="zoombox", view=True)
        self.act(m, "Acercar", lambda: self.c.zoom(1.25), name="zoom_in", view=True)
        self.act(m, "Alejar", lambda: self.c.zoom(0.8), name="zoom_out", view=True)
        self.act(m, "Tamaño real", self.c.actual_size, name="real_size", view=True)
        self.act(m, "Ver todo", self.see_all, name="all", view=True)
        self.act(m, "Ver la selección", self.zoom_sel, name="selection", view=True)
        self.act(m, "Ajustar al bastidor", lambda: self.c.fit(), name="hoop", view=True)
        self.view_actions["pan"] = self.act(m, "Mover la vista", lambda v: self.view_mode("pan", v),
                                            check=False, name="pan", view=True)
        m.addSeparator()
        self.act(m, "Simulador", self.toggle_sim, name="sim", view=True)
        m.addSeparator()
        hm = m.addMenu("Bastidor")
        g = QActionGroup(self)
        for h in HOOPS:
            a = self.act(hm, h[0], lambda h=h: self.set_hoop(h))
            a.setCheckable(True)
            a.setChecked(h is HOOPS[0])
            g.addAction(a)

        sb = QToolBar("Simulador")
        self.addToolBar(Qt.TopToolBarArea, sb)
        self.play = QPushButton("▶ Simular")
        self.play.clicked.connect(self.toggle_play)
        self.stop = QPushButton("■ Salir del simulador")
        self.stop.clicked.connect(self.stop_sim)
        self.stop.setEnabled(False)
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setEnabled(False)
        self.slider.valueChanged.connect(self.seek)
        self.speed = QComboBox()
        for n, v in (("Lento", 3), ("Normal", 15), ("Rápido", 60), ("Muy rápido", 200)):
            self.speed.addItem(n, v)
        self.speed.setCurrentIndex(1)
        self.simlab = QLabel("  ")
        for w in (self.play, self.stop, self.speed, self.slider, self.simlab):
            sb.addWidget(w)

        self.tools = tb = QToolBar("Herramientas")
        tb.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
        self.addToolBar(Qt.LeftToolBarArea, tb)
        for a in self.tool_actions.values():
            tb.addAction(a)
        tb.addAction(text)

    def build_stitch_bar(self):
        self.addToolBarBreak()
        self.stitch_bar = bar = QToolBar("Puntadas")
        bar.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        bar.setIconSize(QSize(24, 24))
        self.addToolBar(Qt.TopToolBarArea, bar)
        for i, (section, items) in enumerate(STITCHES):
            if i:
                bar.addSeparator()
            bar.addWidget(QLabel(f" <b>{section}</b>  "))
            for kind, *_ in items:
                bar.addAction(self.stitch_actions[kind])

    def build_fabric_bar(self):
        self.addToolBarBreak()
        self.fabric_bar = bar = QToolBar("Tela")
        self.addToolBar(Qt.TopToolBarArea, bar)
        bar.addWidget(QLabel(" Tela del diseño  "))
        self.fab = QComboBox()
        self.fab.addItem("Sin elegir", "")
        for k, f in E.FABRICS.items():
            self.fab.addItem(f["name"], k)
        self.fab.addItem("Personalizada", "custom")
        self.fab.activated.connect(lambda _: self.choose_fabric(self.fab.currentData()))
        bar.addWidget(self.fab)
        self.fab_edit = QPushButton("Ajustar…")
        self.fab_edit_action = bar.addWidget(self.fab_edit)
        self.fab_edit.clicked.connect(lambda: self.choose_fabric("custom"))
        self.fab_help = QLabel()
        self.fab_help.setWordWrap(True)
        self.fab_help.setContentsMargins(10, 0, 6, 0)
        self.fab_help.setMinimumWidth(200)
        self.fab_help.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.fab_help.setFixedHeight(2 * self.fab_help.fontMetrics().lineSpacing() + 4)     # dos renglones
        bar.addWidget(self.fab_help)
        b = QPushButton("Remates y cortes…")
        b.clicked.connect(self.edit_joins)
        bar.addWidget(b)

    def dock(self, title, w, area):
        d = QDockWidget(title, self)
        d.setObjectName(title)
        d.setWidget(w)
        self.addDockWidget(area, d)

    def build_docks(self):
        self.list = QListWidget()
        self.list.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.list.setDragDropMode(QAbstractItemView.InternalMove)
        self.list.itemSelectionChanged.connect(self.list_sel)
        self.list.itemChanged.connect(self.item_changed)
        self.list.model().rowsMoved.connect(lambda *_: QTimer.singleShot(0, self.reorder))
        self.dock("Secuencia de bordado", self.list, Qt.RightDockWidgetArea)

        self.props = QTabWidget()
        self.props.setMinimumHeight(340)
        page = QWidget()
        f = self.form = QFormLayout(page)
        self.kind = QComboBox()
        for k, n in KINDS:
            self.kind.addItem(n, k)
        self.rows = {"spacing": spin(0.2, 5, 0.4, 0.05), "length": spin(1, 7, 3.5),
                     "angle": spin(-90, 90, 0, 5, "°", 0), "width": spin(0.8, 25, 3, 0.2),
                     "pull": spin(0, 1.5, 0.2, 0.05), "gap": spin(0.5, 10, E.GAP, 0.25),
                     "auto": QCheckBox("Separación automática"),
                     "closed": QCheckBox("Trazo cerrado")}
        f.addRow("Puntada", self.kind)
        for k, lab in (("spacing", "Separación"), ("length", "Largo"), ("angle", "Ángulo"),
                       ("width", "Ancho"), ("gap", "Separación"), ("pull", "Comp. de tirón")):
            f.addRow(lab, self.rows[k])
        self.rows["gap"].setToolTip("Distancia entre un diente y el siguiente del mismo lado")
        self.flip_side = QPushButton("Cambiar de lado")
        self.flip_side.setToolTip("Pone los dientes de la puntada E al otro lado de la línea")
        self.flip_side.clicked.connect(self.flip_teeth)
        f.addRow(self.flip_side)
        f.addRow(self.rows["auto"])
        f.addRow(self.rows["closed"])
        self.fab_note = QLabel()
        self.fab_note.setWordWrap(True)
        f.addRow(self.fab_note)
        self.fab_reset = QPushButton("Usar los valores de la tela")
        self.fab_reset.clicked.connect(self.follow_fabric)
        f.addRow(self.fab_reset)
        self.kind.currentIndexChanged.connect(lambda: self.set_prop("kind", self.kind.currentData()))
        for k, x in self.rows.items():
            (x.toggled if isinstance(x, QCheckBox) else x.valueChanged).connect(
                lambda v, k=k: self.set_prop(k, v))
        self.props.addTab(page, "Puntada")
        self.props.addTab(self.build_underlay(), "Refuerzo")
        self.props.addTab(self.build_connections(), "Conexiones")
        self.dock("Propiedades del objeto", self.props, Qt.RightDockWidgetArea)

        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(8, 4, 8, 4)
        h.setSpacing(2)
        self.cur = QLabel()
        self.cur.setFixedSize(40, 26)
        h.addWidget(self.cur)
        h.addSpacing(8)
        for col in THREADS:
            b = QToolButton()
            b.setFixedSize(24, 26)
            b.setToolTip(col)
            b.setStyleSheet(f"QToolButton{{background:{col};border:1px solid #8a9299;border-radius:2px}}"
                            "QToolButton:hover{border:2px solid #0b6bcb}")
            b.clicked.connect(lambda _, c=col: self.set_color(c))
            h.addWidget(b)
        b = QPushButton("Otro…")
        b.clicked.connect(self.other_color)
        h.addWidget(b)
        h.addStretch()
        self.dock("Hilos", w, Qt.BottomDockWidgetArea)
        self.show_color()

    def build_underlay(self):
        page = QWidget()
        v = QVBoxLayout(page)
        self.unders = []
        for i, title in enumerate(("Primer refuerzo", "Segundo refuerzo")):
            box = QGroupBox(title)
            box.setCheckable(True)
            f = QFormLayout(box)
            kind = QComboBox()
            for k, n in UNDER_TYPES:
                kind.addItem(n, k)
            f.addRow("Tipo", kind)
            fields = {}
            for k, label, lo, hi, inc, tip, _ in UNDER_FIELDS:
                x = fields[k] = spin(lo, hi, lo, inc)
                x.setToolTip(tip)
                f.addRow(label, x)
                x.valueChanged.connect(lambda val, i=i, k=k: self.set_under(i, k, val))
            box.toggled.connect(lambda val, i=i: self.set_under(i, "on", val))
            kind.currentIndexChanged.connect(lambda _, i=i, w=kind: self.set_under(i, "type", w.currentData()))
            v.addWidget(box)
            self.unders.append((box, kind, fields))
        self.under_note = QLabel()
        self.under_note.setWordWrap(True)
        v.addWidget(self.under_note)
        self.under_reset = QPushButton("Volver al automático")
        self.under_reset.clicked.connect(self.reset_under)
        v.addWidget(self.under_reset)
        v.addStretch()
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.NoFrame)
        area.setWidget(page)
        return area

    def build_connections(self):
        page = QWidget()
        v = QVBoxLayout(page)
        self.conn_note = QLabel()
        self.conn_note.setWordWrap(True)
        v.addWidget(self.conn_note)
        self.conn = JoinFields(E.JOINS)
        self.conn.changed.connect(self.set_join)
        v.addWidget(self.conn)
        self.conn_reset = QPushButton("Volver a los del diseño")
        self.conn_reset.clicked.connect(self.reset_joins)
        v.addWidget(self.conn_reset)
        hint = QLabel("El corte se decide al salir de este objeto hacia lo siguiente.")
        hint.setWordWrap(True)
        v.addWidget(hint)
        v.addStretch()
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.NoFrame)
        area.setWidget(page)
        return area

    def sync_connections(self, o):
        self.conn.set(E.rules_of(o, self.joins))
        self.conn_note.setText("Este objeto usa sus propios valores." if o.join else
                               "Este objeto usa los valores del diseño.")
        self.conn_reset.setEnabled(any(x.join for x in self.c.sel))

    def set_join(self, key, value):
        if self.loading:
            return
        for o in self.c.sel:
            if o.kind != "raw":
                o.join = E.join_rules({**E.rules_of(o, self.joins), key: value})
        self.commit()

    def reset_joins(self):
        for o in self.c.sel:
            o.join = None
        self.commit()

    def edit_joins(self):
        """La ventana de remates y cortes para todo el diseño."""
        fields, old = JoinFields(E.join_rules(self.joins)), []
        note = QLabel("Valen para todo el diseño. Un objeto puede tener los suyos en la pestaña Conexiones.\n"
                      "El principio y el final del diseño cuentan como corte.")
        note.setWordWrap(True)
        back = QPushButton("Dejar como venía")
        back.setToolTip("Quita estos ajustes: el diseño vuelve a coserse y exportarse como siempre")
        back.clicked.connect(lambda: (old.append(True), back.window().accept()))
        if ask(self, "Remates y cortes", [(None, fields), (None, note), (None, back)]):
            self.joins = None if old else fields.get()
            self.commit()
        self.c.setFocus()

    def set_marks(self, v):
        self.c.marks = v
        self.c.update()
        if v:
            self.statusBar().showMessage("El disco con el hilo partido marca un corte; la línea punteada, un salto.", 8000)

    def sync_under(self, o):
        for (box, kind, fields), u in zip(self.unders, E.underlays(o)):
            box.setChecked(u["on"])
            kind.setCurrentIndex(kind.findData(u["type"]))
            for k, *_, used_by in UNDER_FIELDS:
                fields[k].setValue(u[k])
                fields[k].setEnabled(u["on"] and u["type"] in used_by)
            kind.setEnabled(u["on"])
        manual = o.under1 is not None or o.under2 is not None
        self.under_note.setText("Refuerzo ajustado a mano." if manual else
                                f"Refuerzo de la tela: {self.fabric_name()}." if self.fabric else
                                "Refuerzo automático según la puntada del objeto.")
        self.under_reset.setText("Volver al de la tela" if self.fabric else "Volver al automático")
        self.under_reset.setEnabled(manual)

    def set_under(self, i, k, v):
        if self.loading:
            return
        for o in self.c.sel:
            if o.kind != "raw" and o.kind not in E.LINE_KINDS:
                # "min" es una condición del automático; puesto a mano se cose siempre
                under = [{a: b for a, b in u.items() if a != "min"} for u in E.underlays(o)]
                under[i][k] = v
                if not o.underlay:          # estaba todo apagado: quedan los dos como se ven
                    o.under1, o.under2, o.underlay = under[0], under[1], True
                else:                       # el que no se toca sigue a la tela
                    setattr(o, f"under{i + 1}", under[i])
        self.commit()

    def reset_under(self):
        for o in self.c.sel:
            o.under1, o.under2, o.underlay = None, None, True
        self.commit()

    # --- tela
    def fabric_name(self):
        key = self.fabric["id"] if self.fabric else ""
        return E.FABRICS[key]["name"] if key in E.FABRICS else "Personalizada" if key else "Sin elegir"

    def sync_fabric(self):
        key = self.fabric["id"] if self.fabric else ""
        self.fab.setCurrentIndex(self.fab.findData(key))
        self.fab_edit_action.setVisible(key == "custom")
        self.fab_help.setText(fabric_note(self.fabric))
        self.fab_help.setToolTip(fabric_note(self.fabric))

    def choose_fabric(self, key):
        if key == "custom":
            cloth = self.edit_fabric()
            if not cloth:
                self.sync_fabric()      # canceló: queda la que había
                return
            self.custom = cloth
        else:
            cloth = E.fabric(key) if key else None
        self.fabric = cloth
        self.commit()
        self.c.setFocus()

    def edit_fabric(self):
        """Pregunta los valores de la tela personalizada; parte de la que está puesta."""
        now = self.fabric if self.fabric and self.fabric["id"] == "custom" else \
            self.custom or self.fabric or E.fabric("algodon")
        pull = spin(0, 1.5, now["pull"], 0.05)
        tatami = spin(0.25, 1.0, now["tatami"], 0.01)
        satin = spin(70, 150, now["satin"] * 100, 1, " %", 0)
        satin.setToolTip("Sobre la separación automática: más de 100 % deja el satín más abierto")
        under = QComboBox()
        for k, f in E.FABRICS.items():
            under.addItem(f["name"], k)
        under.setCurrentIndex(under.findData(now["under"]))
        note = QLabel("Punto de partida: borda un retazo y ajusta desde ahí.")
        if not ask(self, "Tela personalizada", [("Comp. de tirón (por lado)", pull), ("Separación del tatami", tatami),
                                                ("Separación del satín", satin), ("Refuerzo como en", under),
                                                ("", note)]):
            return None
        return E.fabric("custom", pull.value(), tatami.value(), satin.value() / 100, under.currentData())

    def follow_fabric(self):
        for o in self.c.sel:
            if o.kind != "raw" and o.kind not in E.LINE_KINDS:
                E.follow_fabric(o)
        self.commit()

    # --- estado
    def commit(self):
        E.apply_fabric(self.c.objs, self.fabric)
        s = E.dumps(self.c.objs, self.fabric, self.joins)
        if s != self.hist[self.hi]:
            self.hist = (self.hist[:self.hi + 1] + [s])[-80:]
            self.hi = len(self.hist) - 1
        self.refresh()

    def step(self, d):
        if 0 <= self.hi + d < len(self.hist):
            self.hi += d
            self.c.objs, self.fabric, self.joins = E.loads_project(self.hist[self.hi])
            self.c.sel, self.c.last_node = [], None
            self.refresh()

    def refresh(self):
        QApplication.setOverrideCursor(Qt.WaitCursor)     # las letras en satín tardan un momento
        err = None
        self.c.joins = self.joins
        try:
            self.c.rebuild()
        except Exception as e:
            err, self.c.flat, self.c.cuts, self.c.jumps = e, [], [], []
            self.c.dirty()
        QApplication.restoreOverrideCursor()
        if err:
            self.error(f"No pude calcular las puntadas: {err}\nPuedes deshacer con Ctrl+Z.")
        self.sync_fabric()
        self.loading = True
        self.list.clear()
        groups = list(dict.fromkeys(o.group for o in self.c.objs if o.group is not None))
        for i, o in enumerate(self.c.objs):
            mark = f" · grupo {groups.index(o.group) + 1}" if o.group is not None else ""
            it = QListWidgetItem(swatch(o.color), f"{i + 1}. {o.name or 'Objeto'} · {KNAME[o.kind]}{mark}"
                                                  f"{' · bloqueado' if o.locked else ''}")
            it.setData(Qt.UserRole, i)
            it.setFlags((it.flags() | Qt.ItemIsUserCheckable) & ~Qt.ItemIsDropEnabled)
            if o.locked:
                it.setFlags(it.flags() & ~Qt.ItemIsSelectable)
            it.setCheckState(Qt.Checked if o.visible else Qt.Unchecked)
            self.list.addItem(it)
        self.loading = False
        st = E.stats(self.c.objs, self.c.flat)
        cuts = len(self.c.cuts)
        self.stat.setText(f"{st['stitches']:,} puntadas  ·  {cuts} corte{'' if cuts == 1 else 's'}  ·  "
                          f"{st['colors']} colores  ·  "
                          f"{st['w']:.1f} × {st['h']:.1f} mm  ·  {st['thread']:.1f} m de hilo  ")
        over = st["w"] > self.c.hoop[1] or st["h"] > self.c.hoop[2]
        self.stat.setStyleSheet("color:#b3261e;font-weight:bold" if over else "")
        self.stat.setToolTip("El diseño es más grande que el bastidor" if over else "")
        mark = "" if self.hist[self.hi] == self.saved else " *"
        self.setWindowTitle(f"{os.path.basename(self.path) if self.path else 'Sin título'}{mark} — Hilván")
        self.sync_sel()

    def sync_sel(self):
        self.loading = True
        for i in range(self.list.count()):
            it = self.list.item(i)
            it.setSelected(has(self.c.sel, self.c.objs[it.data(Qt.UserRole)]))
        o = self.c.sel[0] if self.c.sel else None
        on = bool(o) and o.kind != "raw"
        self.props.setEnabled(on)
        follows = on and bool(self.fabric) and o.kind not in E.LINE_KINDS  # valores que vienen de la tela
        self.form.setRowVisible(self.fab_note, follows)
        self.form.setRowVisible(self.fab_reset, follows)
        if on:
            self.kind.setCurrentIndex(self.kind.findData(o.kind))
            # el satín por trazo rellena formas: una línea abierta no sirve
            self.kind.model().item(self.kind.findData("column")).setEnabled(o.closed)
            # la columna de dos lados se guarda por parejas: no se convierte desde ni hacia otra puntada
            self.kind.model().item(self.kind.findData("rails")).setEnabled(o.kind == "rails")
            self.kind.setEnabled(o.kind != "rails")
            show = {"fill": {"spacing", "length", "angle", "pull"},
                    "column": {"spacing", "auto", "pull"},
                    "satin": {"spacing", "auto", "width", "pull", "closed"},
                    "rails": {"spacing", "auto", "pull"},
                    "run": {"length", "closed"}, "triple": {"length", "closed"},
                    "zigzag": {"width", "gap", "closed"}, "estitch": {"width", "gap", "closed"}}[o.kind]
            self.form.setRowVisible(self.flip_side, o.kind == "estitch")
            self.props.setTabEnabled(1, o.kind not in E.LINE_KINDS)
            self.sync_under(o)
            self.sync_connections(o)
            for k, x in self.rows.items():
                v = getattr(o, k)
                if k == "pull":
                    v = E.pull_of(o)            # lo que de verdad se cose
                elif k == "spacing" and o.kind == "fill":
                    v = E.row_spacing(o)
                x.setChecked(v) if isinstance(x, QCheckBox) else x.setValue(v)
                self.form.setRowVisible(x, k in show)
            self.rows["spacing"].setEnabled(not (o.kind in ("satin", "column", "rails") and o.auto))
            mine = E.hand_set(o)
            self.fab_note.setText(f"Ajustado a mano: {', '.join(mine)}. Lo demás sigue la tela." if mine else
                                  f"Sigue la tela: {self.fabric_name()}.")
            self.fab_reset.setEnabled(any(E.hand_set(x) for x in self.c.sel))
        self.loading = False
        self.sync_bar()
        self.c.update()

    def list_sel(self):
        if not self.loading:
            old, new = self.c.sel, [self.c.objs[i.data(Qt.UserRole)] for i in self.list.selectedItems()]
            # un grupo entra o sale entero: se toca uno y van todos
            gone = {o.group for o in old if o.group is not None and not has(new, o)}
            gone -= {o.group for o in new if not has(old, o)}
            new = [o for o in new if o.group not in gone]
            self.c.sel = new + [x for o in new for x in self.c.unit(o) if not has(new, x)]
            self.c.sel = list({id(o): o for o in self.c.sel}.values())
            self.sync_sel()

    def item_changed(self, it):
        if not self.loading:
            self.c.objs[it.data(Qt.UserRole)].visible = it.checkState() == Qt.Checked
            QTimer.singleShot(0, self.commit)

    def reorder(self):
        self.c.objs = [self.c.objs[self.list.item(i).data(Qt.UserRole)] for i in range(self.list.count())]
        self.commit()

    def set_prop(self, k, v):
        if self.loading:
            return
        for o in self.c.sel:
            if k == "kind":
                E.convert(o, v)
                continue
            if k == "closed" and o.kind == "rails":
                continue
            if o.kind != "raw":
                if k in ("pull", "spacing"):        # desde ahora la tela ya no lo cambia
                    o.manual = sorted(E.manual_values(o) | {k})
                setattr(o, k, v)
        self.commit()

    def flip_teeth(self):
        for o in self.c.sel:
            if o.kind == "estitch":
                o.flip = not o.flip
        self.commit()

    # --- puntadas
    def say(self, text):
        self.statusBar().showMessage(text, 8000)

    def draw_with(self, tool, kind):
        """Pone la herramienta de dibujo con una puntada distinta de la suya."""
        self.c.set_tool(tool)
        self.c.next_kind = kind
        self.say(f"{KNAME[kind]}: {HINT[tool]}")
        self.sync_bar()

    def use_stitch(self, kind):
        """Un clic en la barra: cambia lo seleccionado o, si no hay nada, lo próximo que se dibuje."""
        c = self.c
        c.setFocus()
        if c.tool == "rails" and c.draft:       # cambiar de herramienta perdería los puntos
            self.say("Termina la columna (Enter) o cancélala (Esc) antes de elegir otra puntada.")
            self.sync_bar()
            return
        if c.sel and not c.draft:
            done = [o for o in c.sel if E.convert(o, kind)]
            if done:
                self.commit()
            if len(done) < len(c.sel):
                self.say("La columna de dos lados y lo importado no cambian de puntada."
                         if any(o.kind in ("raw", "rails") for o in c.sel) else
                         "El satín de relleno necesita una figura cerrada." if kind == "column" else
                         "El tatami necesita una figura, no una línea de dos puntos.")
            if c.tool not in DRAWING:
                self.sync_bar()
                return
        filled = kind in ("column", "fill")
        if c.tool not in DRAWING or filled and c.tool in ("run", "satin"):
            c.set_tool("fill" if filled else "satin" if kind == "satin" else "run", keep=c.tool in DRAWING)
        c.next_kind = kind
        if not c.sel or c.draft:
            self.say(f"Lo próximo que dibujes irá en {self.stitch_actions[kind].text()}.")
        self.sync_bar()

    def sync_bar(self):
        """Marca en la barra la puntada de lo seleccionado, o la de lo próximo."""
        c = self.c
        if c.sel and not c.draft:
            kinds = {o.kind for o in c.sel}
            now = kinds.pop() if len(kinds) == 1 else None
        else:
            now = c.next_kind or {"run": "run", "satin": "satin", "fill": "fill", "rect": "fill",
                                  "ellipse": "fill"}.get(c.tool)
        for kind, a in self.stitch_actions.items():
            a.setChecked(kind == now)

    def to_satin(self):
        """Las figuras, a satín de relleno; las líneas, a satín de contorno."""
        for o in self.c.sel:
            if o.kind != "rails":           # ya es satín
                E.convert(o, "column" if o.kind in ("fill", "column") and o.closed else "satin")
        self.commit()

    def to_tatami(self):
        left = [o for o in self.c.sel if not E.convert(o, "fill")]
        self.commit()
        if left:
            self.say("La columna de dos lados, lo importado y las líneas rectas no pasan a tatami.")

    def toggle_underlay(self):
        objs = [o for o in self.c.sel if o.kind != "raw" and o.kind not in E.LINE_KINDS]
        if not objs:
            self.say("Elige un relleno o un satín: los contornos no llevan refuerzo.")
            return
        on = any(u["on"] for o in objs for u in E.underlays(o))
        for o in objs:
            o.underlay = not on
            if not on and not any(u["on"] for u in E.underlays(o)):
                o.under1 = o.under2 = None
        self.commit()
        self.say("Refuerzo: no." if on else "Refuerzo: sí." if any(u["on"] for o in objs for u in E.underlays(o))
                 else "Es demasiado fino para llevar refuerzo automático.")

    def recalc(self):
        E._cache.clear()
        self.refresh()
        self.say("Puntadas recalculadas.")

    # --- selección, grupos y bloqueo
    def cycle(self, step):
        """Pasa al objeto (o grupo) siguiente en la secuencia de bordado."""
        units = []
        for o in self.c.objs:
            if o.visible and not o.locked and not any(has(u, o) for u in units):
                units.append(self.c.unit(o))
        if not units:
            return
        now = next((i for i, u in enumerate(units) if self.c.sel and has(u, self.c.sel[0])), None)
        self.c.sel = list(units[(0 if step > 0 else -1) if now is None else (now + step) % len(units)])
        self.c.last_node = None
        self.sync_sel()

    def group(self):
        if len(self.c.sel) < 2:
            self.say("Elige dos o más objetos para agruparlos (Mayús y clic suma).")
            return
        number = max((o.group or 0 for o in self.c.objs), default=0) + 1
        for o in self.c.sel:
            o.group = number
        self.commit()

    def ungroup(self):
        for o in self.c.sel:
            o.group = None
        self.commit()

    def lock_objects(self):
        if not self.c.sel:
            return
        for o in self.c.sel:
            o.locked = True
        self.c.sel = []
        self.commit()

    def unlock_all(self):
        free = [o for o in self.c.objs if o.locked]
        for o in free:
            o.locked = False
        if free:
            self.c.sel = free
        self.commit()

    # --- teclas
    def apply_keys(self):
        for name, a in self.keyed.items():
            keys = keys_of(name, self.keyset)
            a.setShortcuts([QKeySequence(k) for k in keys])
            label = next(r[2] for r in KEYS if r[0] == name)
            a.setToolTip(f"{label} ({' o '.join(keys)})" if keys else label)
        self.taken = {QKeySequence(k).toString() for name in self.keyed for k in keys_of(name, self.keyset)}
        keys = keys_of("sim", self.keyset)
        self.play.setToolTip(f"Simular el bordado ({keys[0]})" if keys else "Simular el bordado")

    def set_keyset(self, key):
        self.keyset = key
        self.settings.setValue("atajos", key)
        self.apply_keys()
        self.say(f"Atajos de {dict(KEYSETS)[key]} activos.")

    def keys_dialog(self):
        """La tabla del juego de teclas activo."""
        d = QDialog(self)
        d.setWindowTitle(f"Tabla de teclas · {dict(KEYSETS)[self.keyset]}")
        d.resize(460, 560)
        v = QVBoxLayout(d)
        tree = d.tree = QTreeWidget()
        tree.setHeaderLabels(["Acción", "Tecla"])
        tree.setRootIsDecorated(False)
        rows = [(section, label, " o ".join(keys_of(name, self.keyset) + (["Esc"] if name == "deselect" else [])))
                for name, section, label, *_ in KEYS] + FIXED_KEYS
        for section in dict.fromkeys(r[0] for r in rows):
            head = QTreeWidgetItem(tree, [section, ""])
            f = head.font(0)
            f.setBold(True)
            head.setFont(0, f)
            for _, label, keys in (r for r in rows if r[0] == section):
                if keys:
                    QTreeWidgetItem(head, ["    " + label, keys])
            head.setExpanded(True)
        tree.setColumnWidth(0, 270)
        v.addWidget(tree)
        note = QLabel("Las teclas no actúan mientras escribes en un campo. Se cambia de juego en "
                      "Editar → Atajos de teclado.")
        note.setWordWrap(True)
        v.addWidget(note)
        b = QDialogButtonBox(QDialogButtonBox.Close)
        b.button(QDialogButtonBox.Close).setText("Cerrar")
        b.rejected.connect(d.reject)
        v.addWidget(b)
        return d

    def show_keys(self):
        self.keys_dialog().exec()

    def eventFilter(self, obj, e):
        """Con el teclado en un campo, ninguna tecla de acción actúa."""
        t = e.type()
        if t == QEvent.ShortcutOverride and typing():
            key = QKeySequence(e.keyCombination()).toString()
            if key.replace("Backtab", "Tab") in self.taken:
                e.accept()
                return True
        elif t == QEvent.KeyRelease and e.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Escape):
            w = QApplication.focusWidget()
            if obj is w and typing() and w.window() is self:
                self.c.setFocus()           # dado Enter, las teclas vuelven al lienzo
        return False

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape and self.c.sim is None:
            self.c.choose(None)
        else:
            super().keyPressEvent(e)

    def show_color(self):
        self.cur.setStyleSheet(f"background:{self.c.color};border:2px solid #33404d;border-radius:3px")

    def set_color(self, c):
        self.c.color = c
        self.show_color()
        if self.c.sel:
            for o in self.c.sel:
                o.color = c
            self.commit()

    def other_color(self):
        c = QColorDialog.getColor(QColor(self.c.color), self, "Color de hilo")
        if c.isValid():
            self.set_color(c.name())

    # --- edición
    def copy(self):
        self.clip = copy.deepcopy(self.c.sel)

    def paste(self):
        for o in self.clip:
            o.transform(lambda x, y: (x + 5, y + 5))
        if self.clip:
            new, numbers = copy.deepcopy(self.clip), {}
            top = max((o.group or 0 for o in self.c.objs), default=0)
            for o in new:                   # la copia de un grupo es otro grupo
                if o.group is not None:
                    o.group = numbers.setdefault(o.group, top + len(numbers) + 1)
            self.c.add(new)

    def select_all(self):
        self.c.sel = [o for o in self.c.objs if o.visible and not o.locked]
        self.sync_sel()

    def mirror(self, sx, sy):
        r = self.c.sel_rect()
        if r:
            cx, cy = r.center().x(), r.center().y()
            for o in self.c.sel:
                o.transform(lambda x, y: (cx + (x - cx) * sx, cy + (y - cy) * sy))
                o.angle = -o.angle
                if o.kind == "estitch" and not o.closed:    # los dientes también se reflejan
                    o.flip = not o.flip
            self.commit()

    def center(self):
        if not self.c.sel:
            self.select_all()
        r = self.c.sel_rect()
        if r:
            for o in self.c.sel:
                o.transform(lambda x, y: (x - r.center().x(), y - r.center().y()))
            self.commit()

    def text(self):
        t, fnt, h, bold = QLineEdit("Hola"), QFontComboBox(), spin(4, 200, 20, 1), QCheckBox()
        bold.setChecked(True)
        kind = QComboBox()
        for k in ("column", "fill", "run", "triple", "satin", "zigzag", "estitch"):
            kind.addItem(KNAME[k], k)
        kind.setCurrentIndex(max(kind.findData(self.c.next_kind), 0))
        if ask(self, "Texto", [("Texto", t), ("Fuente", fnt), ("Altura", h), ("Negrita", bold),
                               ("Puntada", kind)]):
            self.add_text(t.text(), fnt.currentFont().family(), h.value(), bold.isChecked(), kind.currentData())

    def add_text(self, text, family, height, bold=True, kind="column"):
        f = QFont(family)
        f.setPixelSize(200)
        f.setBold(bold)
        path = QPainterPath()
        path.addText(0, 0, f, text)
        r = path.boundingRect()
        if r.isEmpty():
            return
        s, cs = height / r.height(), []
        for poly in path.simplified().toSubpathPolygons():
            c = []
            for p in poly:
                q = [(p.x() - r.center().x()) * s, (p.y() - r.center().y()) * s, 0]
                if not c or E.dist(q, c[-1]) > 0.05:
                    c.append(q)
            if len(c) > 3:
                cs.append(c[:-1] if E.dist(c[0], c[-1]) < 0.05 else c)
        self.c.add([E.Obj(kind, cs, True, self.c.color, f"Texto “{text}”", length=3)])

    # --- vista
    def set_real(self, v):
        self.c.real = v
        self.c.dirty()

    def set_hoop(self, h):
        self.c.hoop = h
        self.c.fit()
        self.refresh()

    def zoom_sel(self):
        r = self.c.sel_rect()
        if r:
            self.c.fit(r.adjusted(-1, -1, 1, 1))

    def see_all(self):
        """Todo el diseño en pantalla; sin nada, el bastidor."""
        boxes = [o.bounds() for o in self.c.objs if o.visible]
        if not boxes:
            self.c.fit()
            return
        x0, y0, x1, y1 = (f(b[i] for b in boxes) for i, f in enumerate((min, min, max, max)))
        self.c.fit(QRectF(x0 - 1, y0 - 1, x1 - x0 + 2, y1 - y0 + 2))

    def set_view_flag(self, name, v):
        setattr(self.c, name, v)
        self.c.dirty()

    def set_stitches(self, v):
        self.set_view_flag("show_stitches", v)
        if not v and not self.c.show_outlines:
            keys = keys_of("outlines", self.keyset)
            self.say(f"Puntadas ocultas. Con {keys[0]} ves los contornos." if keys else
                     "Puntadas ocultas. Puedes ver los contornos desde el menú Ver.")

    def view_mode(self, mode, on):
        if on:
            self.c.set_view(mode)
        elif self.c.view_mode == mode:
            self.c.set_view(None)

    def sync_modes(self):
        for t, a in self.tool_actions.items():
            a.setChecked(t == self.c.tool)
        for mode, a in self.view_actions.items():
            a.blockSignals(True)            # solo refleja lo que hace el lienzo
            a.setChecked(mode == self.c.view_mode)
            a.blockSignals(False)
        self.sync_bar()

    def toggle_sim(self):
        self.stop_sim() if self.c.sim is not None else self.toggle_play()

    # --- simulador
    def toggle_play(self):
        if not self.c.flat:
            return
        if self.c.sim is None or self.c.sim >= len(self.c.flat):
            self.c.sim = 0
            self.c.draft = []
            self.slider.setRange(0, len(self.c.flat))
            self.slider.setValue(0)
            self.c.dirty()
        self.timer.stop() if self.timer.isActive() else self.timer.start()
        self.play.setText("❚❚ Pausar" if self.timer.isActive() else "▶ Continuar")
        self.lock(True)

    def lock(self, on):
        """Durante la simulación no se edita; mirar sí se puede."""
        for d in [*self.findChildren(QDockWidget), self.tools, self.stitch_bar, self.fabric_bar]:
            d.setEnabled(not on)
        for a in self.plain:
            if a not in self.viewing:
                a.setEnabled(not on)
        self.stop.setEnabled(on)
        self.slider.setEnabled(on)

    def tick(self):
        self.slider.setValue(self.c.sim + self.speed.currentData())
        if self.c.sim >= len(self.c.flat):
            self.timer.stop()
            self.play.setText("▶ Repetir")

    def seek(self, n):
        if self.c.sim is not None:
            self.c.sim = n
            self.simlab.setText(f"  {n:,} / {len(self.c.flat):,}  ")
            self.c.update()

    def stop_sim(self):
        self.timer.stop()
        self.c.sim = None
        self.play.setText("▶ Simular")
        self.simlab.setText("  ")
        self.lock(False)
        self.c.dirty()
        self.sync_sel()

    # --- archivos
    def error(self, e):
        QMessageBox.warning(self, "Hilván", str(e))

    def load(self, objs, path=None, cloth=None, joins=None):
        self.c.objs, self.c.sel, self.path, self.fabric, self.joins = objs, [], path, cloth, joins
        E.apply_fabric(objs, cloth)
        self.hist, self.hi = [E.dumps(objs, cloth, joins)], 0
        self.saved = self.hist[0]
        self.refresh()

    def ok_discard(self):
        if self.hist[self.hi] == self.saved:
            return True
        r = QMessageBox.question(self, "Hilván", "Hay cambios sin guardar. ¿Guardarlos?",
                                 QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel)
        return self.save() if r == QMessageBox.Save else r == QMessageBox.Discard

    def closeEvent(self, e):
        e.accept() if self.ok_discard() else e.ignore()

    def new(self):
        if self.ok_discard():
            self.load([])

    def open(self):
        if not self.ok_discard():
            return
        p, _ = QFileDialog.getOpenFileName(self, "Abrir proyecto", "", "Proyecto Hilván (*.hilvan)")
        if p:
            self.open_path(p)

    def open_path(self, p):
        try:
            if p.lower().endswith(".hilvan"):
                with open(p, encoding="utf-8") as f:
                    objs, cloth, joins = E.loads_project(f.read())
                self.load(objs, p, cloth, joins)
            else:
                objs = E.import_svg(p) if p.lower().endswith(".svg") else E.import_machine(p)
                if not objs:
                    raise ValueError("no contiene formas ni puntadas.")
                self.c.add(objs)
                self.center()
        except Exception as e:
            self.error(f"No pude abrir {os.path.basename(p)}: {e}")

    def save(self):
        if not self.path:
            return self.save_as()
        try:
            with open(self.path, "w", encoding="utf-8") as f:
                f.write(self.hist[self.hi])
        except OSError as e:
            self.error(f"No pude guardar: {e}")
            return False
        self.saved = self.hist[self.hi]
        self.refresh()
        return True

    def save_as(self):
        p, _ = QFileDialog.getSaveFileName(self, "Guardar proyecto", "diseño.hilvan", "Proyecto Hilván (*.hilvan)")
        if not p:
            return False
        self.path = p if p.endswith(".hilvan") else p + ".hilvan"
        return self.save()

    def import_file(self):
        p, _ = QFileDialog.getOpenFileName(
            self, "Importar", "", "SVG y bordado (*.svg *.dst *.pes *.jef *.exp *.vp3 *.xxx *.hus *.sew *.u01 *.pec)")
        if p:
            self.open_path(p)

    def export(self):
        base = os.path.splitext(self.path)[0] if self.path else "diseño"
        p, flt = QFileDialog.getSaveFileName(self, "Exportar a máquina", base + ".dst",
                                             ";;".join(f"{x.upper()} (*.{x})" for x in E.EXPORTS))
        if not p:
            return
        if os.path.splitext(p)[1][1:].lower() not in E.EXPORTS:
            p += "." + flt.split(" ")[0].lower()
        try:
            E.export(self.c.objs, p, self.joins)
            note = E.export_note(self.c.objs, os.path.splitext(p)[1][1:].lower(), self.joins)
            self.statusBar().showMessage(f"Exportado: {p}", 8000)
            if note:
                QMessageBox.information(self, "Hilván", note)
        except Exception as e:
            self.error(f"No pude exportar: {e}")

    def export_png(self):
        p, _ = QFileDialog.getSaveFileName(self, "Exportar PNG", "diseño.png", "PNG (*.png)")
        if p:
            self.c.choose(None)
            self.c.grab().save(p if p.endswith(".png") else p + ".png")

    # --- imagen
    def ask_image(self):
        return QFileDialog.getOpenFileName(self, "Elegir imagen", "", "Imágenes (*.png *.jpg *.jpeg *.bmp *.webp)")[0]

    def load_image(self):
        p = self.ask_image()
        if not p:
            return
        pm, w = QPixmap(p), spin(5, 400, 80, 5)
        if pm.isNull():
            self.error("No pude leer la imagen.")
        elif ask(self, "Imagen de fondo", [("Ancho real", w)]):
            self.c.image, self.c.image_w = pm, w.value()
            self.c.dirty()

    def show_image(self, v):
        self.c.image_on = v
        self.c.dirty()

    def clear_image(self):
        self.c.image = None
        self.c.dirty()

    def auto(self):
        p = self.ask_image()
        if not p:
            return
        w, n = spin(10, 400, 80, 5), QSpinBox()
        n.setRange(1, 10)
        n.setValue(3)
        if not ask(self, "Digitalizar imagen", [("Ancho del bordado", w), ("Colores (sin el fondo)", n)]):
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        err = None
        try:
            self.c.add(E.digitize_image(p, w.value(), n.value()))
        except Exception as e:
            err = e
        QApplication.restoreOverrideCursor()
        if err:
            self.error(f"No pude digitalizar la imagen: {err}")


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Hilván")
    app.setDesktopFileName("hilvan")
    app.setStyle("Fusion")
    app.setWindowIcon(QIcon(os.path.join(os.path.dirname(os.path.abspath(__file__)), "icono.png")))
    es = QTranslator(app)       # los botones propios de Qt (Aceptar, Cancelar…) también en español
    if es.load("qtbase_es", QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
        app.installTranslator(es)
    w = Main()
    w.show()
    if len(sys.argv) > 1:
        w.open_path(sys.argv[1])
    sys.exit(app.exec())
