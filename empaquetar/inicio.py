"""Arranque del paquete: completa las bibliotecas que falten en el sistema y abre Hilván."""
import ctypes
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
LIBS = os.path.join(HERE, "lib")


def load_missing():
    """Las del sistema van primero; las del paquete solo cubren las que no están.

    Una biblioteca ya cargada sirve a todas las que la piden por su nombre, así que basta con
    cargarlas antes que Qt. Se repite hasta que no avance: unas dependen de otras.
    """
    pending, used = sorted(os.listdir(LIBS)), []
    while pending:
        left = []
        for name in pending:
            for path in (name, os.path.join(LIBS, name)):
                try:
                    ctypes.CDLL(path)
                except OSError:
                    continue
                if path != name:
                    used.append(name)
                break
            else:
                left.append(name)
        if len(left) == len(pending):
            break
        pending = left
    return used, pending


def self_test(folder):
    """Abre la ventana, borda, exporta y sale: comprueba que el paquete funciona en este equipo."""
    from PySide6.QtCore import QTimer
    from PySide6.QtGui import QFontDatabase
    from PySide6.QtWidgets import QApplication
    from hilvan import app as A, engine as E
    import cv2
    import numpy as np
    os.makedirs(folder, exist_ok=True)
    q = QApplication(sys.argv[:1])
    q.setStyle("Fusion")
    w = A.Main()
    w.resize(1280, 820)
    w.show()
    done = []

    def run():
        square = [[[-30, -5, 0], [0, -5, 0], [0, 25, 0], [-30, 25, 0]]]
        w.c.objs += [E.Obj("fill", square, True, "#c8102e", "Relleno"),
                     E.Obj("satin", [[[8, 25, 0], [18, -5, 1], [34, 25, 0]]], False, "#1f4e9c", "Satín", width=4),
                     E.Obj("zigzag", [[[-30, 34, 0], [34, 34, 0]]], False, "#1d8a43", "Zigzag")]
        w.commit()
        if QFontDatabase.families():        # un sistema recién instalado puede no traer ninguna fuente
            w.add_text("Hola", q.font().family(), 14)
            w.c.objs[-1].transform(lambda x, y: (x, y - 25))
            w.commit()
        for ext in E.EXPORTS:
            path = os.path.join(folder, "prueba." + ext)
            E.export(w.c.objs, path)
            assert E.stats(E.import_machine(path))["stitches"] > 500, ext
        image = np.full((200, 200, 3), 255, np.uint8)
        cv2.circle(image, (100, 100), 70, (40, 40, 200), -1)
        cv2.imwrite(os.path.join(folder, "prueba.png"), image)
        assert E.digitize_image(os.path.join(folder, "prueba.png"), 60, 2)
        q.processEvents()
        assert w.grab().save(os.path.join(folder, "ventana.png"))
        done.append(E.stats(w.c.objs)["stitches"])

    def step():
        try:
            run()
        except Exception:
            import traceback
            traceback.print_exc()
        q.exit(0 if done else 1)

    QTimer.singleShot(500, step)
    code = q.exec()
    print("Prueba correcta:" if done else "La prueba falló.", *done, "puntadas ·", q.platformName())
    sys.exit(code)


used, missing = load_missing()
if "--diagnostico" in sys.argv:
    print("Bibliotecas que pone el paquete:", ", ".join(used) or "ninguna")
    print("Sin resolver:", ", ".join(missing) or "ninguna")
sys.path.insert(0, os.path.join(HERE, "app"))
args = [a for a in sys.argv[1:] if a != "--diagnostico"]
if args[:1] == ["--prueba"]:
    self_test(args[1] if len(args) > 1 else "prueba-hilvan")
sys.argv = ["hilvan"] + args
from hilvan.app import main     # noqa: E402

main()
