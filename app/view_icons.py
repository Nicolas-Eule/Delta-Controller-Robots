# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Iconos dibujados para la barra del visor 3D y descripciones emergentes con retardo de 1 s."""
from __future__ import annotations

from PySide6 import QtCore, QtGui, QtWidgets

S = 22


def _pen(c, w=1.4):
    return QtGui.QPen(c, w, QtCore.Qt.SolidLine, QtCore.Qt.RoundCap, QtCore.Qt.RoundJoin)


def _cube(p, c, face=None):
    P = QtCore.QPointF
    top = [P(11, 3), P(19, 7), P(11, 11), P(3, 7)]
    left = [P(3, 7), P(11, 11), P(11, 20), P(3, 16)]
    right = [P(11, 11), P(19, 7), P(19, 16), P(11, 20)]
    acc = QtGui.QColor("#E8912D")
    for name, poly in (("top", top), ("left", left), ("right", right)):
        fill = QtGui.QColor(acc) if face in (name, "all") else QtCore.Qt.NoBrush
        if face == "all":
            fill = QtGui.QColor(acc).lighter({"top": 135, "left": 100, "right": 80}[name])
        p.setBrush(fill); p.setPen(_pen(c)); p.drawPolygon(QtGui.QPolygonF(poly))


def icon(kind, color):
    pm = QtGui.QPixmap(S * 2, S * 2); pm.setDevicePixelRatio(2); pm.fill(QtCore.Qt.transparent)
    p = QtGui.QPainter(pm); p.setRenderHint(QtGui.QPainter.Antialiasing); p.setPen(_pen(color))
    if kind == "Isométrica":
        _cube(p, color); p.setPen(_pen(QtGui.QColor("#E8912D"), 2)); p.drawPoint(QtCore.QPointF(11, 11))
    elif kind == "Frente":
        _cube(p, color, "left")
    elif kind == "Derecha":
        _cube(p, color, "right")
    elif kind == "Izquierda":                      # espejo del cubo: cara lateral del otro lado
        p.translate(S, 0); p.scale(-1, 1); _cube(p, color, "right"); p.resetTransform()
    elif kind == "Superior":
        _cube(p, color, "top")
    elif kind == "Ajustar":
        for x, y, dx, dy in ((3, 3, 1, 1), (19, 3, -1, 1), (3, 19, 1, -1), (19, 19, -1, -1)):
            p.drawPolyline([QtCore.QPointF(x, y + 5 * dy), QtCore.QPointF(x, y), QtCore.QPointF(x + 5 * dx, y)])
        p.drawEllipse(QtCore.QPointF(11, 11), 3, 3)
    elif kind == "Sólido":
        _cube(p, color, "all")
    elif kind == "Captura":
        p.drawRoundedRect(QtCore.QRectF(2.5, 6.5, 17, 12), 2, 2)
        p.drawRect(QtCore.QRectF(7, 4, 6, 2.5)); p.drawEllipse(QtCore.QPointF(11, 12.5), 3.6, 3.6)
    elif kind == "Ayuda":
        p.drawEllipse(QtCore.QPointF(11, 11), 8.5, 8.5)
        f = p.font(); f.setBold(True); f.setPixelSize(12); p.setFont(f)
        p.drawText(QtCore.QRectF(0, 0, S, S), QtCore.Qt.AlignCenter, "?")
    p.end()
    return QtGui.QIcon(pm)


class DelayedTips(QtCore.QObject):
    """Muestra la descripción de un botón solo después de 1 s con el cursor quieto encima."""

    def __init__(self, parent=None, delay=1000):
        super().__init__(parent)
        self.timer = QtCore.QTimer(self, singleShot=True, interval=delay, timeout=self._show)
        self.w = None

    def watch(self, w, text):
        w.setProperty("tip_text", text); w.setToolTip(""); w.installEventFilter(self)

    def _show(self):
        if self.w is not None and self.w.underMouse():
            QtWidgets.QToolTip.showText(QtGui.QCursor.pos() + QtCore.QPoint(12, 18), self.w.property("tip_text"), self.w)

    def eventFilter(self, obj, ev):
        t = ev.type()
        if t in (QtCore.QEvent.Enter, QtCore.QEvent.MouseMove, QtCore.QEvent.HoverMove):
            if t == QtCore.QEvent.MouseMove and QtWidgets.QToolTip.isVisible() and self.w is obj:
                return False
            self.w = obj; self.timer.start()
        elif t in (QtCore.QEvent.Leave, QtCore.QEvent.MouseButtonPress):
            self.timer.stop(); QtWidgets.QToolTip.hideText()
        elif t == QtCore.QEvent.ToolTip:
            return True
        return False
