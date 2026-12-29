"""Ventana principal de Hilván."""
import copy
import os
import sys

from PySide6.QtCore import QPointF, Qt, QTimer, Signal
from PySide6.QtGui import (QAction, QActionGroup, QColor, QFont, QIcon, QKeySequence, QPainter,
                           QPainterPath, QPen, QPixmap)
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QColorDialog, QComboBox,
                               QDialog, QDialogButtonBox, QDockWidget, QDoubleSpinBox, QFileDialog,
                               QFontComboBox, QFormLayout, QFrame, QGroupBox, QHBoxLayout, QLabel,
                               QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMessageBox,
                               QPushButton, QScrollArea, QSizePolicy, QSlider, QSpinBox, QTabWidget,
                               QToolBar, QToolButton, QVBoxLayout, QWidget, QWidgetAction)

from . import engine as E
from .canvas import HOOPS, Canvas, has

THREADS = ["#111111", "#4d4d4d", "#9a9a9a", "#d9d9d9", "#ffffff", "#f3e7cf", "#d8b98a", "#9c6b3f",
           "#5b3a21", "#7a1022", "#c8102e", "#ef5350", "#f7a1b5", "#e0457b", "#9c2a7a", "#5e2d91",
           "#9a86d6", "#1b2a5e", "#1f4e9c", "#2f86d6", "#8cc7ee", "#0f7c86", "#46bfb4", "#0f5132",
           "#1d8a43", "#7cc04b", "#c9dc58", "#fff06a", "#fbc21a", "#f08a1c", "#d9531e", "#b8892b"]
KINDS = [("fill", "Relleno tatami"), ("column", "Satín por trazo"), ("satin", "Satín"),
         ("rails", "Satín de dos lados"), ("run", "Corrido")]
KNAME = dict(KINDS, raw="Importado")
UNDER_TYPES = [("borde", "Borde"), ("centro", "Centro"), ("zigzag", "Zigzag"), ("tatami", "Tatami")]
# campo, nombre, mínimo, máximo, paso, ayuda, tipos de refuerzo que lo usan
UNDER_FIELDS = [
    ("length", "Largo", 0.5, 10, 0.1, "Largo máximo de cada puntada", ("borde", "centro", "zigzag", "tatami")),
    ("spacing", "Separación", 0.3, 10, 0.1, "Distancia entre pasadas", ("zigzag", "tatami")),
    ("margin", "Margen", 0, 10, 0.05, "Cuánto se mete desde el borde; en Centro, desde las puntas",
     ("borde", "centro", "zigzag", "tatami")),
]
TOOLS = [("select", "Seleccionar", "V"), ("nodes", "Nodos", "N"), ("run", "Corrido", "R"),
         ("satin", "Satín", "S"), ("rails", "Columna", "C"), ("fill", "Relleno", "F"), ("rect", "Rectángulo", "M"),
         ("ellipse", "Elipse", "E")]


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
        self.build_docks()
        self.build_actions()
        self.build_fabric_bar()
        self.stat = QLabel()
        self.statusBar().addPermanentWidget(self.stat)
        self.c.info.connect(self.statusBar().showMessage)
        self.c.changed.connect(self.commit)
        self.c.selected.connect(self.sync_sel)
        self.timer = QTimer(self, interval=30)
        self.timer.timeout.connect(self.tick)
        self.resize(1320, 820)
        self.c.set_tool("select")
        self.refresh()

    # --- construcción
    def act(self, menu, text, fn, key=None, check=None):
        a = QAction(text, self)
        if key:
            a.setShortcut(QKeySequence(key))
        if check is None:
            a.triggered.connect(lambda *_: fn())
        else:
            a.setCheckable(True)
            a.setChecked(check)
            a.toggled.connect(fn)
        menu.addAction(a)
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
        self.act(m, "Seleccionar todo", self.select_all, "Ctrl+A")
        self.act(m, "Eliminar", self.c.delete)
        m.addSeparator()
        self.act(m, "Reflejar horizontal", lambda: self.mirror(-1, 1))
        self.act(m, "Reflejar vertical", lambda: self.mirror(1, -1))
        self.act(m, "Centrar en el bastidor", self.center, "Ctrl+M")
        m.addSeparator()
        self.act(m, "Remates y cortes…", self.edit_joins)
        m = mb.addMenu("&Imagen")
        self.act(m, "Imagen de fondo para calcar…", self.load_image)
        self.act(m, "Mostrar imagen", self.show_image, check=True)
        self.act(m, "Quitar imagen", self.clear_image)
        m.addSeparator()
        self.act(m, "Digitalizar imagen automáticamente…", self.auto)
        m = mb.addMenu("&Ver")
        self.act(m, "Vista realista", self.set_real, "T", True)
        self.act(m, "Ver cortes y saltos", self.set_marks, "J", False)
        self.act(m, "Ajustar al bastidor", lambda: self.c.fit(), "0")
        self.act(m, "Ajustar a la selección", self.zoom_sel, "Z")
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
        g = QActionGroup(self)
        for t, label, key in TOOLS:
            a = QAction(tool_icon(t), label, self, checkable=True, checked=t == "select")
            a.setShortcut(key)
            a.setToolTip(f"{label} ({key})")
            a.triggered.connect(lambda _, t=t: self.c.set_tool(t))
            g.addAction(a)
            tb.addAction(a)
        a = QAction(tool_icon("text"), "Texto", self, shortcut="X")
        a.triggered.connect(lambda *_: self.text())
        tb.addAction(a)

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
                     "pull": spin(0, 1.5, 0.2, 0.05),
                     "auto": QCheckBox("Separación automática"),
                     "closed": QCheckBox("Trazo cerrado")}
        f.addRow("Puntada", self.kind)
        for k, lab in (("spacing", "Separación"), ("length", "Largo"), ("angle", "Ángulo"),
                       ("width", "Ancho"), ("pull", "Comp. de tirón")):
            f.addRow(lab, self.rows[k])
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
            if o.kind not in ("raw", "run"):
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
            if o.kind not in ("raw", "run"):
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
        for i, o in enumerate(self.c.objs):
            it = QListWidgetItem(swatch(o.color), f"{i + 1}. {o.name or 'Objeto'} · {KNAME[o.kind]}")
            it.setData(Qt.UserRole, i)
            it.setFlags((it.flags() | Qt.ItemIsUserCheckable) & ~Qt.ItemIsDropEnabled)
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
        follows = on and bool(self.fabric) and o.kind != "run"      # valores que vienen de la tela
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
                    "run": {"length", "closed"}}[o.kind]
            self.props.setTabEnabled(1, o.kind != "run")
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
        self.c.update()

    def list_sel(self):
        if not self.loading:
            self.c.sel = [self.c.objs[i.data(Qt.UserRole)] for i in self.list.selectedItems()]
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
            if k in ("kind", "closed") and "rails" in (o.kind, v):
                continue
            if o.kind != "raw" and not (k == "kind" and v == "column" and not o.closed):
                if k in ("pull", "spacing"):        # desde ahora la tela ya no lo cambia
                    o.manual = sorted(E.manual_values(o) | {k})
                setattr(o, k, v)
        self.commit()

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
            self.c.add(copy.deepcopy(self.clip))

    def select_all(self):
        self.c.sel = [o for o in self.c.objs if o.visible]
        self.sync_sel()

    def mirror(self, sx, sy):
        r = self.c.sel_rect()
        if r:
            cx, cy = r.center().x(), r.center().y()
            for o in self.c.sel:
                o.transform(lambda x, y: (cx + (x - cx) * sx, cy + (y - cy) * sy))
                o.angle = -o.angle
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
        kind.addItem("Satín por trazo", "column")
        kind.addItem("Relleno tatami", "fill")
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
        """Durante la simulación no se edita."""
        for d in [*self.findChildren(QDockWidget), self.tools, self.menuBar()]:
            d.setEnabled(not on)
        for a in self.findChildren(QAction):
            if not isinstance(a, QWidgetAction):     # los controles del simulador
                a.setEnabled(not on)
        self.fabric_bar.setEnabled(not on)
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
    w = Main()
    w.show()
    if len(sys.argv) > 1:
        w.open_path(sys.argv[1])
    sys.exit(app.exec())
