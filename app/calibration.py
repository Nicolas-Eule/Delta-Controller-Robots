# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Asistente gráfico de calibración de los MX-64 (signo, offset y orden de los brazos).

Hace lo mismo que rpi/calibrar.py pero sin consola: con el torque apagado
el usuario pone UN brazo horizontal, luego lo baja unos 30°, y el programa
detecta qué motor se movió. Funciona con el U2D2 (USB directo) o con la
Raspberry Pi 5 (orden MQTT cmd/calibrar; la Pi guarda en su .toml).
Es opcional: solo se habilita con el robot real conectado.
"""
from __future__ import annotations

import shutil

from PySide6 import QtCore, QtWidgets

from delta_core.design import calib_arm, set_keys

from .branding import TriangleSpinner


class CalibrationDialog(QtWidgets.QDialog):
    def __init__(self, mw):
        super().__init__(mw)
        self.mw = mw
        self.remote = mw.remote
        self.setWindowTitle("Calibrar robot · Delta Controller Robots")
        self.setMinimumWidth(560)
        self.res = {}                 # id -> (signo, offset, h, d)
        self.h = None
        self._cb = None
        v = QtWidgets.QVBoxLayout(self)
        via = "Raspberry Pi 5 (MQTT)" if self.remote else "U2D2 (USB)"
        v.addWidget(QtWidgets.QLabel(
            f"<b>Calibración guiada</b> · conexión: {via}<br>"
            "Se apaga el torque para mover los brazos a mano. Calibre los tres brazos de a uno, en cualquier orden:"
            "<ol><li>Ponga <b>un</b> brazo horizontal (use un nivel) y pulse <i>Leer horizontal</i>.</li>"
            "<li>Baje <b>ese mismo</b> brazo unos 30° y pulse <i>Leer bajado</i>.</li></ol>"
            "El programa detecta qué motor se movió; no depende del LED.", wordWrap=True))
        self.tb = QtWidgets.QTableWidget(0, 5)
        self.tb.setHorizontalHeaderLabels(["ID", "Horizontal [°]", "Bajado [°]", "Signo", "Offset [°]"])
        self.tb.horizontalHeader().setStretchLastSection(True); self.tb.setMinimumHeight(130)
        v.addWidget(self.tb)
        h = QtWidgets.QHBoxLayout()
        self.b_h = QtWidgets.QPushButton("1. Leer horizontal"); self.b_h.clicked.connect(self.read_h)
        self.b_d = QtWidgets.QPushButton("2. Leer bajado"); self.b_d.clicked.connect(self.read_d); self.b_d.setEnabled(False)
        self.spin = TriangleSpinner(20)
        b_reset = QtWidgets.QToolButton(text="Reiniciar"); b_reset.clicked.connect(self.reset)
        for w in (self.b_h, self.b_d, self.spin):
            h.addWidget(w)
        h.addStretch(1); h.addWidget(b_reset); v.addLayout(h)
        self.msg = QtWidgets.QLabel(objectName="muted", wordWrap=True); v.addWidget(self.msg)
        self.ccw = QtWidgets.QCheckBox("Visto DESDE ARRIBA, el orden ID1 → ID2 → ID3 va en sentido antihorario")
        self.ccw.setChecked(True); v.addWidget(self.ccw)
        bb = QtWidgets.QDialogButtonBox()
        self.b_save = bb.addButton("Guardar calibración", QtWidgets.QDialogButtonBox.AcceptRole); self.b_save.setEnabled(False)
        bb.addButton("Cerrar", QtWidgets.QDialogButtonBox.RejectRole)
        self.b_save.clicked.connect(self.save); bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self.timeout = QtCore.QTimer(self, singleShot=True, interval=5000, timeout=self._timeout)

    # -------------------------------------------------------------- lectura
    def _read(self, cb):
        self.spin.start(); self.b_h.setEnabled(False); self.b_d.setEnabled(False)
        if self.remote:
            self._cb = cb
            self.mw.link.publish("cmd/calibrar", {"accion": "leer"}); self.timeout.start()
            return
        busy = QtWidgets.QApplication.instance().busy_cursor
        busy.begin()
        try:
            ids, pos = self.mw.robot.raw_positions_deg()
            self._done(); cb(ids, pos)
        except Exception as e:  # noqa: BLE001
            self._done(); self._fail(str(e))
        finally:
            busy.end()

    def on_reply(self, msg):
        """Respuesta de la Pi en el tema 'calibracion'."""
        if msg.get("guardado"):
            self.mw.log(f"La Pi guardó la calibración: {msg}"); return
        self.timeout.stop(); self._done()
        if msg.get("error"):
            self._fail(msg["error"]); return
        if self._cb:
            cb, self._cb = self._cb, None
            cb(msg["ids"], msg["pos_deg"])

    def _timeout(self):
        self._cb = None; self._done(); self._fail("La Raspberry Pi no respondió (¿servidor actualizado a la v3?)")

    def _done(self):
        self.spin.stop(); self.b_h.setEnabled(True); self.b_d.setEnabled(self.h is not None)

    def _fail(self, txt):
        self.msg.setText(f"<span style='color:#c0392b'>{txt}</span>")

    def read_h(self):
        def got(ids, pos):
            self.ids, self.h = ids, pos
            self.b_d.setEnabled(True)
            self.msg.setText(f"Brazo {len(self.res) + 1} de 3: ahora baje ese mismo brazo unos 30° y pulse «Leer bajado».")
        self._read(got)

    def read_d(self):
        def got(ids, d):
            h = self.h
            mov = [abs(b - a) for a, b in zip(h, d)]
            k = max(range(len(mov)), key=lambda j: mov[j]); i = ids[k]
            self.h = None; self.b_d.setEnabled(False)
            if mov[k] < 5:
                self._fail("Ningún motor se movió 5° o más. Repita con ese brazo."); return
            if i in self.res:
                self._fail(f"El brazo del ID {i} ya estaba calibrado. Mueva otro."); return
            s, off = calib_arm(h[k], d[k])
            self.res[i] = (s, off, h[k], d[k])
            r = self.tb.rowCount(); self.tb.insertRow(r)
            for j, t in enumerate([i, f"{h[k]:.1f}", f"{d[k]:.1f}", s, off]):
                self.tb.setItem(r, j, QtWidgets.QTableWidgetItem(str(t)))
            done = len(self.res) >= len(ids)
            self.msg.setText("Listo: confirme el sentido y pulse «Guardar calibración»." if done else
                             f"ID {i}: signo {s}, offset {off}°. Siga con otro brazo (horizontal).")
            self.b_save.setEnabled(done)
        self._read(got)

    def reset(self):
        self.res, self.h = {}, None; self.tb.setRowCount(0); self.b_save.setEnabled(False); self._done(); self.msg.clear()

    # -------------------------------------------------------------- guardar
    def result(self):
        ids = sorted(self.res)
        order = ids if self.ccw.isChecked() else [ids[0]] + ids[1:][::-1]
        return order, [self.res[i][0] for i in order], [self.res[i][1] for i in order]

    def save(self):
        order, signo, off = self.result()
        if self.remote:
            self.mw.link.publish("cmd/calibrar", dict(accion="guardar", ids=order, signo=signo, offset_deg=off))
        else:
            self.mw.robot.apply_calibration(order, signo, off)
        # también en el .toml local de la app (lo usa el modo U2D2)
        path = self.mw.m.path
        shutil.copy(path, path + ".bak")
        with open(path, encoding="utf-8") as f:
            t = set_keys(f.read(), "dynamixel", dict(ids=order, signo=signo, offset_deg=off))
        with open(path, "w", encoding="utf-8") as f:
            f.write(t)
        self.mw.m.raw.setdefault("dynamixel", {}).update(ids=order, signo=signo, offset_deg=off)
        self.mw.log(f"Calibración guardada: ids={order} signo={signo} offset={off} (copia en .bak)")
        QtWidgets.QMessageBox.information(self, "Calibración", "Calibración guardada. Active el torque y pruebe «Home».")
        self.accept()
