# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Editor de rutinas en Python (Barra de herramientas > Editor de rutinas)."""
from __future__ import annotations

import keyword
import re

from PySide6 import QtCore, QtGui, QtWidgets

from delta_core import routine_code as RC
from delta_core import trajectory as TR


class PyHighlighter(QtGui.QSyntaxHighlighter):
    def __init__(self, doc):
        super().__init__(doc)

        def fmt(color, bold=False, italic=False):
            f = QtGui.QTextCharFormat(); f.setForeground(QtGui.QColor(color))
            if bold:
                f.setFontWeight(QtGui.QFont.Bold)
            f.setFontItalic(italic)
            return f
        kw = r"\b(" + "|".join(keyword.kwlist) + r")\b"
        self.rules = [(re.compile(kw), fmt("#c0392b", True)),
                      (re.compile(r"\b(np|math|DT|rutina|INTERP|True|False|None)\b"), fmt("#8e44ad", True)),
                      (re.compile(r"\b[0-9]+(\.[0-9]*)?([eE][-+]?[0-9]+)?\b"), fmt("#d35400")),
                      (re.compile(r"\bdef\s+(\w+)"), fmt("#2471a3", True)),
                      (re.compile(r"(\"[^\"\n]*\"|'[^'\n]*')"), fmt("#1e8449")),
                      (re.compile(r"#[^\n]*"), fmt("#7f8c8d", italic=True))]
        self.tq = fmt("#1e8449")

    def highlightBlock(self, text):
        for rx, f in self.rules:
            for m in rx.finditer(text):
                g = 1 if rx.groups and rx.pattern.startswith(r"\bdef") else 0
                self.setFormat(m.start(g), m.end(g) - m.start(g), f)
        # cadenas triples (docstrings) de varias líneas
        self.setCurrentBlockState(0)
        if self.previousBlockState() == 1:
            start, frm = 0, 0
        else:
            start = text.find('"""'); frm = start + 3
        while start >= 0:
            end = text.find('"""', frm)
            if end < 0:
                self.setCurrentBlockState(1); self.setFormat(start, len(text) - start, self.tq); return
            self.setFormat(start, end + 3 - start, self.tq)
            start = text.find('"""', end + 3); frm = start + 3


class _Gutter(QtWidgets.QWidget):
    def __init__(self, ed):
        super().__init__(ed); self.ed = ed

    def sizeHint(self):
        return QtCore.QSize(self.ed.gutter_width(), 0)

    def paintEvent(self, ev):
        self.ed.paint_gutter(ev)


class CodeEdit(QtWidgets.QPlainTextEdit):
    def __init__(self):
        super().__init__()
        f = QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.FixedFont); f.setPointSize(10); self.setFont(f)
        self.setTabStopDistance(4 * self.fontMetrics().horizontalAdvance(" "))
        self.setLineWrapMode(QtWidgets.QPlainTextEdit.NoWrap)
        self.gutter = _Gutter(self)
        self.problems = {}
        self.blockCountChanged.connect(lambda _: self.setViewportMargins(self.gutter_width(), 0, 0, 0))
        self.updateRequest.connect(self._upd)
        self.cursorPositionChanged.connect(self._highlight)
        self.setViewportMargins(self.gutter_width(), 0, 0, 0)
        PyHighlighter(self.document())

    def gutter_width(self):
        return 14 + self.fontMetrics().horizontalAdvance("9") * max(3, len(str(self.blockCount())))

    def _upd(self, rect, dy):
        self.gutter.scroll(0, dy) if dy else self.gutter.update(0, rect.y(), self.gutter.width(), rect.height())

    def resizeEvent(self, e):
        super().resizeEvent(e)
        cr = self.contentsRect()
        self.gutter.setGeometry(QtCore.QRect(cr.left(), cr.top(), self.gutter_width(), cr.height()))

    def paint_gutter(self, ev):
        p = QtGui.QPainter(self.gutter)
        pal = self.palette()
        p.fillRect(ev.rect(), pal.alternateBase())
        b = self.firstVisibleBlock(); n = b.blockNumber()
        top = round(self.blockBoundingGeometry(b).translated(self.contentOffset()).top())
        while b.isValid() and top <= ev.rect().bottom():
            h = round(self.blockBoundingRect(b).height())
            ln = n + 1
            if ln in self.problems:
                p.fillRect(0, top, 5, h, QtGui.QColor("#e74c3c" if self.problems[ln][0] == "error" else "#f1c40f"))
            p.setPen(pal.placeholderText().color())
            p.drawText(0, top, self.gutter.width() - 6, h, QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter, str(ln))
            b = b.next(); top += h; n += 1

    def set_problems(self, probs):
        self.problems = {ln: (kind, msg) for ln, kind, msg in probs}
        self._highlight(); self.gutter.update()

    def _highlight(self):
        sels = []
        cur = QtWidgets.QTextEdit.ExtraSelection()
        cur.format.setBackground(self.palette().alternateBase()); cur.format.setProperty(QtGui.QTextFormat.FullWidthSelection, True)
        cur.cursor = self.textCursor(); cur.cursor.clearSelection(); sels.append(cur)
        for ln, (kind, _m) in self.problems.items():
            s = QtWidgets.QTextEdit.ExtraSelection()
            c = QtGui.QColor("#e74c3c" if kind == "error" else "#f1c40f"); c.setAlpha(55)
            s.format.setBackground(c); s.format.setProperty(QtGui.QTextFormat.FullWidthSelection, True)
            blk = self.document().findBlockByNumber(ln - 1)
            if blk.isValid():
                s.cursor = QtGui.QTextCursor(blk); sels.append(s)
        self.setExtraSelections(sels)

    def goto(self, line):
        blk = self.document().findBlockByNumber(max(0, line - 1))
        self.setTextCursor(QtGui.QTextCursor(blk)); self.setFocus(); self.centerCursor()

    def keyPressEvent(self, e):
        c = self.textCursor()
        if e.key() == QtCore.Qt.Key_Tab and not c.hasSelection():
            self.insertPlainText("    "); return
        if e.key() == QtCore.Qt.Key_Backtab:
            line = c.block().text()
            if line.startswith("    "):
                c.movePosition(QtGui.QTextCursor.StartOfBlock)
                for _ in range(4):
                    c.deleteChar()
            return
        if e.key() in (QtCore.Qt.Key_Return, QtCore.Qt.Key_Enter):
            line = c.block().text()[:c.positionInBlock()]
            ind = re.match(r"\s*", line).group(0)
            if line.rstrip().endswith(":"):
                ind += "    "
            super().keyPressEvent(e); self.insertPlainText(ind); return
        super().keyPressEvent(e)


class RoutineEditor(QtWidgets.QWidget):
    load = QtCore.Signal(object, str)     # (Trajectory del TCP, código): «Cargar rutina»
    analyze = QtCore.Signal(str)          # código: solo si es el cargado
    run = QtCore.Signal(str)
    status = QtCore.Signal(str)

    def __init__(self, settings, dt=0.005):
        super().__init__()
        self.settings, self.dt = settings, dt
        v = QtWidgets.QVBoxLayout(self); v.setContentsMargins(6, 6, 6, 6)
        note = QtWidgets.QLabel(
            "Escriba una función <b>rutina()</b> en Python. Puede devolver una lista de puntos como en "
            "<b>Puntos XYZ</b> (x, y, z en mm, tiempo del tramo y pausa en s) o una trayectoria hecha como las "
            "rutinas preestablecidas (en metros). Cargue un ejemplo para ver su código y modificarlo.",
            objectName="muted", wordWrap=True)
        v.addWidget(note)
        bar = QtWidgets.QHBoxLayout()
        self.cb_ex = QtWidgets.QComboBox()
        for k in RC.EXAMPLE_KEYS:
            self.cb_ex.addItem(TR.ROUTINES[k][0], k)
        b_ex = QtWidgets.QPushButton("Ver código del ejemplo"); b_ex.clicked.connect(self.load_example)
        b_open = QtWidgets.QToolButton(text="Abrir…"); b_open.clicked.connect(self.open_file)
        b_save = QtWidgets.QToolButton(text="Guardar…"); b_save.clicked.connect(self.save_file)
        b_chk = QtWidgets.QPushButton("✓ Verificar"); b_chk.clicked.connect(lambda: self.verify(True))
        for w in (QtWidgets.QLabel("Ejemplo"), self.cb_ex, b_ex):
            bar.addWidget(w)
        bar.addStretch(1)
        for w in (b_open, b_save, b_chk):
            bar.addWidget(w)
        v.addLayout(bar)
        split = QtWidgets.QSplitter(QtCore.Qt.Vertical)
        self.ed = CodeEdit()
        self.problems = QtWidgets.QListWidget(); self.problems.setMaximumHeight(110)
        self.problems.itemActivated.connect(lambda it: self.ed.goto(it.data(QtCore.Qt.UserRole)))
        self.problems.itemClicked.connect(lambda it: self.ed.goto(it.data(QtCore.Qt.UserRole)))
        split.addWidget(self.ed); split.addWidget(self.problems); split.setStretchFactor(0, 1); split.setSizes([500, 80])
        self.ed.setMinimumHeight(220)
        v.addWidget(split, 1)
        hb = QtWidgets.QHBoxLayout()
        bl = QtWidgets.QPushButton("⤓  Cargar rutina"); bl.clicked.connect(self.do_load)
        bl.setToolTip("Ejecuta rutina(), comprueba que quede dentro del espacio de trabajo y la deja lista para analizar")
        ba = QtWidgets.QPushButton("Analizar rutina y recomendar", objectName="primary"); ba.clicked.connect(lambda: self.analyze.emit(self.code()))
        br = QtWidgets.QPushButton("▶  Ejecutar rutina", objectName="primary"); br.clicked.connect(lambda: self.run.emit(self.code()))
        br.setToolTip("Se habilita después de analizar al menos una vez la rutina cargada")
        hb.addWidget(bl); hb.addWidget(ba); hb.addWidget(br); v.addLayout(hb)
        self.lbl_state = QtWidgets.QLabel("Rutina sin cargar", objectName="muted"); v.addWidget(self.lbl_state)
        self.ed.setPlainText(settings.value("codigo_rutina", "") or RC.example("puntos"))
        self._lint_timer = QtCore.QTimer(self, singleShot=True, interval=600, timeout=lambda: self.verify(False))
        self.ed.textChanged.connect(self._lint_timer.start)
        self.verify(False)

    def code(self):
        return self.ed.toPlainText()

    def load_example(self):
        if self.code().strip() and self.ed.document().isModified():
            if QtWidgets.QMessageBox.question(self, "Reemplazar código", "¿Reemplazar el código actual por el ejemplo?") \
                    != QtWidgets.QMessageBox.Yes:
                return
        self.ed.setPlainText(RC.example(self.cb_ex.currentData())); self.ed.document().setModified(False)

    def open_file(self):
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Abrir rutina", "", "Python (*.py)")
        if path:
            with open(path, encoding="utf-8") as f:
                self.ed.setPlainText(f.read())

    def save_file(self):
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Guardar rutina", "rutina_delta.py", "Python (*.py)")
        if path:
            with open(path, "w", encoding="utf-8") as f:
                f.write(self.code())
            self.ed.document().setModified(False)

    def _show(self, probs):
        self.problems.clear()
        for ln, kind, msg in probs:
            it = QtWidgets.QListWidgetItem(("⛔ " if kind == "error" else "⚠ ") + f"Línea {ln}: {msg}")
            it.setData(QtCore.Qt.UserRole, ln); self.problems.addItem(it)
        if not probs:
            self.problems.addItem("✓ Sin errores de sintaxis ni nombres sin definir")
        self.ed.set_problems(probs)

    def verify(self, execute=True):
        """Revisión estática; con execute=True además ejecuta rutina() y valida el resultado."""
        self.settings.setValue("codigo_rutina", self.code())
        probs = RC.lint(self.code())
        if execute and not any(k == "error" for _l, k, _m in probs):
            try:
                tr = RC.run(self.code(), self.dt)
                self._show(probs)
                self.problems.addItem(f"✓ rutina() devolvió {len(tr.t)} muestras · {tr.duration:.2f} s")
                return tr
            except RC.RoutineError as e:
                probs = probs + [(e.line or 1, "error", str(e))]
        self._show(probs)
        return None

    def do_load(self):
        busy = getattr(QtWidgets.QApplication.instance(), "busy_cursor", None)
        if busy:
            busy.begin()
        try:
            tr = self.verify(True)
        finally:
            if busy:
                busy.end()
        if tr is not None:
            self.load.emit(tr, self.code())
        else:
            self.status.emit("La rutina tiene errores: revise la lista bajo el editor")
        return tr

    def set_state(self, txt, color=None):
        self.lbl_state.setText(txt); self.lbl_state.setStyleSheet(f"color: {color};" if color else "")
