# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Delta Controller Robots · punto de entrada:  python -m app.main  [--config ruta.toml] [--2d] [--tema oscuro]"""
import argparse
import os
import sys

os.environ.setdefault("PYQTGRAPH_QT_LIB", "PySide6")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6 import QtCore, QtGui, QtWidgets  # noqa: E402

from app import style  # noqa: E402


def app_settings():
    """Preferencias de la app; la primera vez importa las de la versión anterior (nombre viejo)."""
    from app.branding import SETTINGS
    from delta_core import paths
    s = QtCore.QSettings(*SETTINGS)
    if not s.value("migrado"):
        paths.migrate()
        old = QtCore.QSettings("UNAL-LabSIR", "DeltaConsciente")
        for k in old.allKeys():
            if s.value(k) is None and k not in ("state", "geometry"):
                v = old.value(k)
                s.setValue(k, paths.migrated_path(v) if k == "config" else v)
        s.setValue("migrado", "4.0")
    return s


def _user_config():
    """Copia el .toml de fábrica a Documentos\\Delta Controller Robots\\config para poder guardar la calibración."""
    import shutil
    from delta_core.model import CONFIG_DEFAULT
    from delta_core.paths import USER_DIR
    dst = os.path.join(USER_DIR, "config", os.path.basename(CONFIG_DEFAULT))
    try:
        if not os.path.exists(dst):
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copy(CONFIG_DEFAULT, dst)
        return dst
    except OSError:
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=None)
    ap.add_argument("--2d", dest="two_d", action="store_true", help="vistas 2D (sin OpenGL)")
    ap.add_argument("--tema", choices=["claro", "oscuro"], default=None)
    a, qt_args = ap.parse_known_args()
    if a.two_d:
        os.environ["DELTA_VISTA_2D"] = "1"
    QtCore.QLocale.setDefault(QtCore.QLocale.c())          # punto decimal en todo el programa
    from app.branding import set_windows_app_id
    set_windows_app_id()                                     # icono propio en la barra de tareas de Windows
    app = QtWidgets.QApplication([sys.argv[0]] + qt_args)
    app.setApplicationName("Delta Controller Robots"); app.setOrganizationName("DeltaControllerRobots")
    app.setFont(QtGui.QFont("Segoe UI", 9))
    settings = app_settings()
    if a.tema:
        settings.setValue("theme", a.tema)
    style.apply(app, settings.value("theme", "claro"))
    from app.branding import BusyCursor, app_icon
    app.busy_cursor = BusyCursor(app)
    app.setWindowIcon(app_icon())
    from app.main_window import MainWindow
    cfg = a.config or settings.value("config") or None          # modelo propio elegido en «Modelo del robot»
    if cfg and not os.path.exists(cfg):
        cfg = None
    if cfg is None and getattr(sys, "frozen", False):
        cfg = _user_config()                                     # instalado: Program Files es de solo lectura
    with app.busy_cursor:
        app.main_window = MainWindow(cfg)
    app.main_window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
