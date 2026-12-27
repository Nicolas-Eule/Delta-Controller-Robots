# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Identidad de Delta Controller Robots: logo, icono y animación de carga triangular.

La animación se inspira en los «loaders geométricos» de CSS (un trazo que
recorre el contorno de un triángulo con stroke-dasharray mientras un punto
lo persigue): aquí un tramo naranja recorre el triángulo del Delta, un punto
gira sobre los vértices y el triángulo «respira». Se usa como cursor de
ocupado (QApplication.setOverrideCursor) y como indicador en la barra de estado.
"""
from __future__ import annotations

import math
import os

from PySide6 import QtCore, QtGui, QtWidgets

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOGO = os.path.join(ROOT, "assets", "Delta_Icono.svg")      # logo dentro del programa
ICON = os.path.join(ROOT, "assets", "Delta_Icono.svg")              # barra de título y barra de tareas
APP_NAME = "Delta Controller Robots"
APP_ID = "DeltaControllerRobots.App"
SETTINGS = ("DeltaControllerRobots", "app")
APP_VERSION = "5.0.0"
# AUTOR debe coincidir con LICENSE.md y scripts\DeltaControllerRobots.iss
AUTOR = "Jorge Nicolas Garzón Acevedo"
CONTACT = "jngarzona@unal.edu.co"
COPYRIGHT = f"© 2026 {AUTOR}"
ORANGE = QtGui.QColor("#E8912D")
INK = QtGui.QColor("#1b1b1b")
FRAMES = 24


def render_svg(path, w, h, ratio=1.0):
    """SVG -> QPixmap transparente de w x h (lógicos), centrado y sin deformar."""
    from PySide6 import QtSvg
    pm = QtGui.QPixmap(int(w * ratio), int(h * ratio)); pm.fill(QtCore.Qt.transparent)
    r = QtSvg.QSvgRenderer(path)
    if r.isValid():
        s = r.defaultSize(); k = min(pm.width() / s.width(), pm.height() / s.height())
        rw, rh = s.width() * k, s.height() * k
        p = QtGui.QPainter(pm); p.setRenderHint(QtGui.QPainter.Antialiasing); p.setRenderHint(QtGui.QPainter.SmoothPixmapTransform)
        r.render(p, QtCore.QRectF((pm.width() - rw) / 2, (pm.height() - rh) / 2, rw, rh)); p.end()
    pm.setDevicePixelRatio(ratio)
    return pm


def logo_pixmap(height=40):
    from PySide6 import QtSvg
    s = QtSvg.QSvgRenderer(LOGO).defaultSize()
    w = height * s.width() / max(1, s.height())
    app = QtWidgets.QApplication.instance()
    ratio = app.devicePixelRatio() if app else 1.0
    return render_svg(LOGO, w, height, ratio)


def app_icon():
    icon = QtGui.QIcon()
    for n in (16, 20, 24, 32, 40, 48, 64, 128, 256):
        icon.addPixmap(render_svg(ICON, n, n))
    return icon


def set_windows_app_id():
    """En Windows, agrupa la ventana con su propio icono en la barra de tareas (y no con el de python.exe)."""
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
        except Exception:
            pass


def _tri(c, r):
    return [QtCore.QPointF(c.x() + r * math.cos(math.radians(a)), c.y() - r * math.sin(math.radians(a)))
            for a in (90, 210, 330)]


def paint_triangle(p: QtGui.QPainter, rect: QtCore.QRectF, phase: float, dark=False):
    """phase en [0, 1): un ciclo completo de la animación."""
    p.setRenderHint(QtGui.QPainter.Antialiasing)
    s = min(rect.width(), rect.height())
    c = QtCore.QPointF(rect.center().x(), rect.center().y() + s * 0.08)
    breath = 1.0 + 0.06 * math.sin(2 * math.pi * phase)
    pts = _tri(c, s * 0.40 * breath)
    path = QtGui.QPainterPath(pts[0]); path.lineTo(pts[1]); path.lineTo(pts[2]); path.closeSubpath()
    w = max(1.5, s * 0.10)
    base = QtGui.QColor(INK if not dark else QtGui.QColor("#d0d0d0")); base.setAlpha(70)
    p.setPen(QtGui.QPen(base, w, QtCore.Qt.SolidLine, QtCore.Qt.RoundCap, QtCore.Qt.RoundJoin)); p.setBrush(QtCore.Qt.NoBrush)
    p.drawPath(path)
    # tramo que recorre el contorno (equivalente a stroke-dashoffset animado)
    seg = 0.28 + 0.12 * math.sin(2 * math.pi * phase)
    a0 = phase % 1.0
    stroke = QtGui.QPainterPath()
    n = 24
    for k in range(n + 1):
        pt = path.pointAtPercent((a0 + seg * k / n) % 1.0)
        stroke.moveTo(pt) if k == 0 else stroke.lineTo(pt)
    p.setPen(QtGui.QPen(ORANGE, w * 1.25, QtCore.Qt.SolidLine, QtCore.Qt.RoundCap, QtCore.Qt.RoundJoin))
    p.drawPath(stroke)
    # punto que persigue al tramo
    dot = path.pointAtPercent((a0 + 0.62) % 1.0)
    p.setPen(QtCore.Qt.NoPen); p.setBrush(ORANGE.darker(130))
    p.drawEllipse(dot, w * 0.95, w * 0.95)


def triangle_pixmap(phase, size=32, dark=False, cursor=False):
    pm = QtGui.QPixmap(size, size); pm.fill(QtCore.Qt.transparent)
    p = QtGui.QPainter(pm)
    if cursor:                               # flecha pequeña arriba a la izquierda + triángulo abajo a la derecha
        arrow = QtGui.QPolygonF([QtCore.QPointF(1, 1), QtCore.QPointF(1, 13), QtCore.QPointF(4.5, 10),
                                 QtCore.QPointF(7, 15), QtCore.QPointF(9, 14), QtCore.QPointF(6.5, 9), QtCore.QPointF(11, 9)])
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        p.setPen(QtGui.QPen(QtCore.Qt.white, 1)); p.setBrush(QtCore.Qt.black); p.drawPolygon(arrow)
        p.setPen(QtCore.Qt.NoPen); p.setBrush(QtGui.QColor(255, 255, 255, 200))
        p.drawEllipse(QtCore.QRectF(size * 0.34, size * 0.34, size * 0.64, size * 0.64))
        paint_triangle(p, QtCore.QRectF(size * 0.36, size * 0.36, size * 0.60, size * 0.60), phase)
    else:
        paint_triangle(p, QtCore.QRectF(0, 0, size, size), phase, dark)
    p.end()
    return pm


class TriangleSpinner(QtWidgets.QWidget):
    """Indicador de carga para la barra de estado o diálogos."""

    def __init__(self, size=20, parent=None):
        super().__init__(parent)
        self.setFixedSize(size, size)
        self.phase = 0.0
        self.timer = QtCore.QTimer(self, interval=40, timeout=self._tick)
        self.hide()

    def _tick(self):
        self.phase = (self.phase + 1 / FRAMES) % 1.0; self.update()

    def start(self):
        self.show(); self.timer.start()

    def stop(self):
        self.timer.stop(); self.hide()

    def paintEvent(self, ev):
        p = QtGui.QPainter(self)
        dark = self.palette().window().color().lightness() < 110
        paint_triangle(p, QtCore.QRectF(self.rect()), self.phase, dark)


class BusyCursor(QtCore.QObject):
    """Cursor de ocupado animado (triángulo). Se puede anidar: begin()/end() o 'with busy:'."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.depth = 0
        self.frames = []
        self.k = 0
        self.timer = QtCore.QTimer(self, interval=45, timeout=self._tick)

    def _cursors(self):
        if not self.frames:
            self.frames = [QtGui.QCursor(triangle_pixmap(i / FRAMES, 32, cursor=True), 1, 1) for i in range(FRAMES)]
        return self.frames

    def begin(self):
        self.depth += 1
        if self.depth == 1:
            QtWidgets.QApplication.setOverrideCursor(self._cursors()[0]); self.timer.start()

    def end(self):
        if self.depth == 0:
            return
        self.depth -= 1
        if self.depth == 0:
            self.timer.stop(); QtWidgets.QApplication.restoreOverrideCursor()

    def _tick(self):
        self.k = (self.k + 1) % FRAMES
        QtWidgets.QApplication.changeOverrideCursor(self._cursors()[self.k])

    def __enter__(self):
        self.begin(); QtWidgets.QApplication.processEvents(); return self

    def __exit__(self, *a):
        self.end()
