# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Barras laterales plegables (collapsible sidebar) para los paneles acoplables.

Cada panel tiene en su título un botón para plegarlo: queda como un riel
delgado con el nombre (vertical a los lados, horizontal abajo) y un clic en
el riel lo despliega con el tamaño que tenía.
"""
from __future__ import annotations

from PySide6 import QtCore, QtGui, QtWidgets

RAIL = 26
QMAX = 16777215
ARROWS = {  # área -> (plegar, desplegar)
    QtCore.Qt.LeftDockWidgetArea: ("◀", "▶"), QtCore.Qt.RightDockWidgetArea: ("▶", "◀"),
    QtCore.Qt.BottomDockWidgetArea: ("▼", "▲"), QtCore.Qt.TopDockWidgetArea: ("▲", "▼"),
}


class _Rail(QtWidgets.QAbstractButton):
    def __init__(self, dock):
        super().__init__(dock)
        self.dock = dock
        self.setCursor(QtCore.Qt.PointingHandCursor)
        self.setToolTip(f"Desplegar «{dock.windowTitle()}»")
        self.clicked.connect(lambda: dock.set_collapsed(False))

    def vertical(self):
        return self.dock.area() in (QtCore.Qt.LeftDockWidgetArea, QtCore.Qt.RightDockWidgetArea)

    def sizeHint(self):
        return QtCore.QSize(RAIL, 120) if self.vertical() else QtCore.QSize(120, RAIL)

    def paintEvent(self, ev):
        p = QtGui.QPainter(self); p.setRenderHint(QtGui.QPainter.Antialiasing)
        pal = self.palette()
        bg = pal.button().color()
        if self.underMouse():
            bg = bg.darker(108) if bg.lightness() > 128 else bg.lighter(130)
        p.fillRect(self.rect(), bg)
        p.setPen(pal.buttonText().color())
        f = p.font(); f.setBold(True); p.setFont(f)
        arrow = ARROWS.get(self.dock.area(), ("", "»"))[1]
        txt = f"{arrow}   {self.dock.windowTitle()}"
        if self.vertical():
            p.translate(self.width() / 2 + 5, 10); p.rotate(90)
            p.drawText(0, 0, txt)
        else:
            p.drawText(self.rect().adjusted(10, 0, 0, 0), QtCore.Qt.AlignVCenter | QtCore.Qt.AlignLeft, txt)


class _TitleBar(QtWidgets.QWidget):
    def __init__(self, dock):
        super().__init__(dock)
        self.dock = dock
        h = QtWidgets.QHBoxLayout(self); h.setContentsMargins(8, 2, 2, 2); h.setSpacing(2)
        self.lbl = QtWidgets.QLabel(dock.windowTitle()); f = self.lbl.font(); f.setBold(True); self.lbl.setFont(f)
        h.addWidget(self.lbl, 1)
        self.bt_fold = self._btn("", "Plegar el panel", lambda: dock.set_collapsed(True))
        self.bt_float = self._btn("❐", "Desacoplar / acoplar", lambda: dock.setFloating(not dock.isFloating()))
        self.bt_close = self._btn("✕", "Cerrar (se vuelve a abrir desde Vista)", dock.close)
        for b in (self.bt_fold, self.bt_float, self.bt_close):
            h.addWidget(b)
        self.refresh()

    def _btn(self, txt, tip, fn):
        b = QtWidgets.QToolButton(); b.setText(txt); b.setToolTip(tip); b.setAutoRaise(True); b.clicked.connect(fn)
        b.setFixedSize(22, 20)
        return b

    def refresh(self):
        self.bt_fold.setText(ARROWS.get(self.dock.area(), ("–", ""))[0])
        self.bt_fold.setVisible(not self.dock.isFloating())


class CollapsibleDock(QtWidgets.QDockWidget):
    collapsedChanged = QtCore.Signal(bool)

    def __init__(self, title, widget, parent):
        super().__init__(title, parent)
        self.inner = widget
        self.box = QtWidgets.QWidget()
        lay = QtWidgets.QVBoxLayout(self.box); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(0)
        self.rail = _Rail(self); self.rail.hide()
        lay.addWidget(widget); lay.addWidget(self.rail)
        self.setWidget(self.box)
        self.tbar = _TitleBar(self); self._no_title = QtWidgets.QWidget()
        self.setTitleBarWidget(self.tbar)
        self.collapsed = False
        self._size = None
        self.dockLocationChanged.connect(lambda _a: self.tbar.refresh())
        self.topLevelChanged.connect(self._floating)

    def area(self):
        mw = self.parent()
        return mw.dockWidgetArea(self) if isinstance(mw, QtWidgets.QMainWindow) else QtCore.Qt.NoDockWidgetArea

    def _vertical(self):
        return self.area() in (QtCore.Qt.LeftDockWidgetArea, QtCore.Qt.RightDockWidgetArea)

    def _floating(self, on):
        if on and self.collapsed:
            self.set_collapsed(False)
        self.tbar.refresh()

    def toggle(self):
        if not self.isVisible():
            self.show(); self.set_collapsed(False)
        else:
            self.set_collapsed(not self.collapsed)

    def set_collapsed(self, on):
        if on == self.collapsed or (on and self.isFloating()):
            return
        mw = self.parent()
        vert = self._vertical()
        if on:
            self._size = self.width() if vert else self.height()
            self.inner.hide(); self.rail.show(); self.setTitleBarWidget(self._no_title)
            if vert:
                self.setFixedWidth(RAIL)
            else:
                self.setFixedHeight(RAIL)
        else:
            self.setMinimumSize(0, 0); self.setMaximumSize(QMAX, QMAX)
            self.rail.hide(); self.inner.show(); self.setTitleBarWidget(self.tbar); self.tbar.refresh()
            if self._size and isinstance(mw, QtWidgets.QMainWindow):
                QtCore.QTimer.singleShot(0, lambda s=self._size: mw.resizeDocks(
                    [self], [s], QtCore.Qt.Horizontal if vert else QtCore.Qt.Vertical))
        self.collapsed = on
        self.rail.update()
        self.collapsedChanged.emit(on)
