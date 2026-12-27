# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Modo colaborativo: enseñar puntos llevando la brida con la mano.

1. «Liberar robot» apaga el torque de los MX-64: el operario lleva el efector
   final (TCP de la herramienta activa) a donde quiera.
2. «Guardar punto» (o la barra espaciadora) lee la pose actual (FK de los
   encoders) y agrega una fila a la tabla. Se pueden agregar, quitar, mover
   y editar filas sin límite.
3. Cada fila tiene el tiempo de movimiento para llegar a ese punto y la espera
   en él antes de seguir. El tiempo se revisa con el mismo análisis de par y
   velocidad del control de velocidad (delta_core.feasibility): si es menor
   que el mínimo que pueden cumplir los motores, la celda se marca en rojo.
4. «Ejecutar trayectoria» bloquea el robot (torque ON en la pose actual),
   pasa la tabla a Tarea > Puntos XYZ, la analiza y la ejecuta.
"""
from __future__ import annotations

import json
import os

import numpy as np
from PySide6 import QtCore, QtGui, QtWidgets

from delta_core import feasibility
from delta_core import kinematics as K
from delta_core.kinematics.analytic import fk_closed

from . import style

COLS = ["X [mm]", "Y [mm]", "Z [mm]", "Tiempo de movimiento [s]", "Espera [s]"]
from delta_core.paths import USER_DIR  # noqa: E402

FOLDER = os.path.join(USER_DIR, "trayectorias")
FACTOR_AUTO = 1.4          # tiempo sugerido = 1.4 × mínimo alcanzable (redondeado a 0,1 s) ...
V_COMODA = 100.0           # ... y nunca más rápido que 100 mm/s de promedio (velocidad cómoda junto al operario)
T_DEFAULT = 1.0


class TeachDialog(QtWidgets.QDialog):
    def __init__(self, mw):
        super().__init__(mw)
        self.mw = mw
        self.setWindowTitle("Modo colaborativo · enseñar puntos")
        self.setWindowFlag(QtCore.Qt.WindowMaximizeButtonHint, True)
        self.resize(760, 620)
        v = QtWidgets.QVBoxLayout(self)
        info = QtWidgets.QLabel(
            "Pulse <b>Liberar robot</b>, lleve la brida o el efector final con la mano y pulse <b>Guardar punto</b> "
            "(o la <b>barra espaciadora</b>) en cada posición. Ajuste el <b>tiempo de movimiento</b> para llegar a cada "
            "punto y la <b>espera</b> en él. Luego pulse <b>Ejecutar trayectoria</b>.", wordWrap=True)
        v.addWidget(info)

        # ---- estado del robot y pose en vivo
        box = QtWidgets.QFrame(objectName="reco"); h = QtWidgets.QHBoxLayout(box)
        self.lbl_state = QtWidgets.QLabel(wordWrap=True); self.lbl_state.setMinimumWidth(250)
        self.lbl_pose = QtWidgets.QLabel(); f = self.lbl_pose.font(); f.setPointSize(f.pointSize() + 2); f.setBold(True)
        self.lbl_pose.setFont(f)
        self.bt_free = QtWidgets.QPushButton("Liberar robot (torque OFF)")
        self.bt_lock = QtWidgets.QPushButton("Bloquear aquí (torque ON)")
        self.bt_free.clicked.connect(lambda: self.set_torque(False)); self.bt_lock.clicked.connect(lambda: self.set_torque(True))
        h.addWidget(self.lbl_state); h.addWidget(self.lbl_pose, 1); h.addWidget(self.bt_free); h.addWidget(self.bt_lock)
        v.addWidget(box)

        # ---- tabla
        self.tb = QtWidgets.QTableWidget(0, len(COLS))
        self.tb.setHorizontalHeaderLabels(COLS)
        self.tb.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.Stretch)
        self.tb.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
        self.tb.setEditTriggers(QtWidgets.QAbstractItemView.DoubleClicked | QtWidgets.QAbstractItemView.EditKeyPressed)
        self.tb.itemChanged.connect(self._changed)
        v.addWidget(self.tb, 1)

        h = QtWidgets.QHBoxLayout()
        self.bt_save_pt = QtWidgets.QPushButton("＋ Guardar punto  (Espacio)", objectName="primary")
        self.bt_save_pt.clicked.connect(self.capture)
        h.addWidget(self.bt_save_pt)
        for txt, fn, tip in (("＋ Fila", self.add_row, "Agrega una fila copiando la seleccionada (para escribir coordenadas a mano)"),
                             ("− Quitar", self.remove, "Quita las filas seleccionadas"),
                             ("↑", lambda: self.move(-1), "Subir la fila"), ("↓", lambda: self.move(1), "Bajar la fila"),
                             ("Ir al punto", self.goto, "Mueve el robot al punto seleccionado (torque ON)"),
                             ("Tiempos sugeridos", self.auto_times, "Pone en cada tramo 1,4 veces el tiempo mínimo alcanzable (y no más de 100 mm/s de promedio)"),
                             ("Vaciar", self.clear, "Borra todos los puntos")):
            b = QtWidgets.QPushButton(txt); b.setToolTip(tip); b.clicked.connect(fn); h.addWidget(b)
        h.addStretch(1)
        v.addLayout(h)

        g = QtWidgets.QHBoxLayout()
        g.addWidget(QtWidgets.QLabel("Ciclos"))
        self.sp_rep = QtWidgets.QSpinBox(minimum=1, maximum=200, value=1); g.addWidget(self.sp_rep)
        g.addSpacing(12); g.addWidget(QtWidgets.QLabel("Movimiento"))
        self.cb_interp = QtWidgets.QComboBox()
        self.cb_interp.addItem("Para en cada punto (quíntico, respeta las esperas)", "quintico")
        self.cb_interp.addItem("Continuo por los puntos (spline, sin esperas)", "spline")
        g.addWidget(self.cb_interp, 1)
        g.addSpacing(12); g.addWidget(QtWidgets.QLabel("Tiempo por defecto"))
        self.sp_tdef = QtWidgets.QDoubleSpinBox(suffix=" s", decimals=1, minimum=0.2, maximum=30, value=T_DEFAULT)
        self.chk_auto = QtWidgets.QCheckBox("auto"); self.chk_auto.setChecked(True)
        self.chk_auto.setToolTip("Al guardar un punto, el tiempo se calcula del tramo (1,4 × mínimo alcanzable)")
        g.addWidget(self.sp_tdef); g.addWidget(self.chk_auto)
        v.addLayout(g)

        self.lbl_check = QtWidgets.QLabel(wordWrap=True); self.lbl_check.setTextFormat(QtCore.Qt.RichText)
        v.addWidget(self.lbl_check)

        h = QtWidgets.QHBoxLayout()
        for txt, fn in (("Abrir…", self.load), ("Guardar…", self.save)):
            b = QtWidgets.QPushButton(txt); b.clicked.connect(fn); h.addWidget(b)
        h.addStretch(1)
        b = QtWidgets.QPushButton("Pasar a Tarea"); b.setToolTip("Copia los puntos a Tarea > Puntos XYZ sin ejecutar")
        b.clicked.connect(lambda: self.to_task(analyze=True)); h.addWidget(b)
        self.bt_run = QtWidgets.QPushButton("▶ Ejecutar trayectoria", objectName="primary"); self.bt_run.clicked.connect(self.run)
        h.addWidget(self.bt_run)
        bc = QtWidgets.QPushButton("Cerrar"); bc.clicked.connect(self.close); h.addWidget(bc)
        v.addLayout(h)

        sc = QtGui.QShortcut(QtGui.QKeySequence(QtCore.Qt.Key_Space), self, self.capture)
        sc.setContext(QtCore.Qt.WindowShortcut)
        self.torque_on = mw.chk_torque.isChecked()
        self._mins = []
        self.timer = QtCore.QTimer(self, interval=100, timeout=self._tick); self.timer.start()
        self._tick(); self._validate()

    # ------------------------------------------------------------ pose y torque
    def tcp_now(self):
        q = np.asarray(self.mw.q_display, float)
        p = fk_closed(self.mw.m, q)
        return None if p is None else (p + self.mw.offset) * 1e3

    def _tick(self):
        p = self.tcp_now()
        self.lbl_pose.setText("TCP  —" if p is None else f"TCP  X {p[0]:7.1f}   Y {p[1]:7.1f}   Z {p[2]:7.1f} mm")
        conn = self.mw.robot is not None or self.mw.remote
        on = self.mw.chk_torque.isChecked()
        if not conn:
            txt, col = "Sin robot conectado", style.WARN
        elif on:
            txt, col = "● Bloqueado (torque ON)", style.OK
        else:
            txt, col = "● Libre: muévalo con la mano", style.ACCENT if hasattr(style, "ACCENT") else style.WARN
        if self.mw.robot is not None and not self.mw.robot.is_real and not self.mw.remote:
            txt += "<br><small>Gemelo digital: muévalo con Movimiento manual</small>"
        self.lbl_state.setText(f"<span style='color:{col}'><b>{txt}</b></span>")
        self.bt_free.setEnabled(conn and on); self.bt_lock.setEnabled(conn and not on)

    def set_torque(self, on):
        if not on and QtWidgets.QMessageBox.question(
                self, "Liberar robot", "Se apagará el torque: los brazos pueden caer por su peso.\n"
                "Sostenga el efector final antes de continuar. ¿Liberar?") != QtWidgets.QMessageBox.Yes:
            return
        self.mw.chk_torque.setChecked(on)          # el motor retiene la pose actual al activar (sin salto)
        self.mw.log("Modo colaborativo: robot " + ("bloqueado (torque ON)" if on else "libre (torque OFF)"))

    # ------------------------------------------------------------ tabla
    def _set_row(self, r, vals):
        self.tb.blockSignals(True)
        for c, val in enumerate(vals):
            it = QtWidgets.QTableWidgetItem(f"{val:g}"); it.setTextAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
            self.tb.setItem(r, c, it)
        self.tb.blockSignals(False)

    def _row(self, r):
        return [float(self.tb.item(r, c).text().replace(",", ".")) for c in range(len(COLS))]

    def rows(self):
        out = []
        for r in range(self.tb.rowCount()):
            try:
                out.append(self._row(r))
            except (AttributeError, ValueError):
                raise ValueError(f"Valor no numérico en el punto {r + 1}")
        return out

    def _insert(self, vals, at=None):
        r = self.tb.rowCount() if at is None else at
        self.tb.insertRow(r); self._set_row(r, vals); self.tb.selectRow(r)
        self._validate()

    def _auto_time(self, p_prev_mm, p_mm):
        if not self.chk_auto.isChecked() or p_prev_mm is None:
            return self.sp_tdef.value()
        tmin = self._seg_min(p_prev_mm, p_mm)
        if tmin is None:
            return self.sp_tdef.value()
        return self._suggest(p_prev_mm, p_mm, tmin)

    @staticmethod
    def _suggest(a, b, tmin):
        d = float(np.linalg.norm(np.asarray(b, float) - np.asarray(a, float)))
        return round(np.ceil(max(FACTOR_AUTO * tmin, d / V_COMODA, 0.5) * 10) / 10, 1)

    def capture(self):
        p = self.tcp_now()
        if p is None:
            QtWidgets.QMessageBox.warning(self, "Guardar punto", "No hay una pose válida del robot."); return
        p = np.round(p, 1) + 0.0
        n = self.tb.rowCount()
        prev = self._row(n - 1)[:3] if n else None
        if prev is not None and np.linalg.norm(np.array(prev) - p) < 0.5:
            self.lbl_check.setText(f"<span style='color:{style.WARN}'>Ese punto es igual al anterior (menos de 0,5 mm): no se guardó.</span>")
            return
        t = 0.0 if n == 0 else self._auto_time(prev, p)
        self._insert([p[0], p[1], p[2], t, 0.0])
        self.mw.log(f"Modo colaborativo: punto {n + 1} guardado en [{p[0]:.1f}, {p[1]:.1f}, {p[2]:.1f}] mm")

    def add_row(self):
        r = self.tb.currentRow()
        if self.tb.rowCount():
            vals = self._row(max(r, 0) if r >= 0 else self.tb.rowCount() - 1)
            vals[3] = max(vals[3], self.sp_tdef.value())
        else:
            p = self.tcp_now(); p = np.zeros(3) if p is None else np.round(p, 1)
            vals = [p[0], p[1], p[2], 0.0, 0.0]
        self._insert(vals, (r + 1) if r >= 0 else None)

    def remove(self):
        rows = sorted({i.row() for i in self.tb.selectedIndexes()}, reverse=True) or ([self.tb.rowCount() - 1] if self.tb.rowCount() else [])
        for r in rows:
            self.tb.removeRow(r)
        self._validate()

    def move(self, d):
        r = self.tb.currentRow(); n = r + d
        if r < 0 or not 0 <= n < self.tb.rowCount():
            return
        a, b = self._row(r), self._row(n)
        self._set_row(r, b); self._set_row(n, a); self.tb.selectRow(n); self._validate()

    def clear(self):
        if self.tb.rowCount() and QtWidgets.QMessageBox.question(self, "Vaciar", "¿Borrar todos los puntos?") == QtWidgets.QMessageBox.Yes:
            self.tb.setRowCount(0); self._validate()

    def _changed(self, *_):
        self._validate()

    # ------------------------------------------------------------ revisión
    def _seg_min(self, a_mm, b_mm):
        off = self.mw.offset
        a = np.asarray(a_mm, float) / 1e3 - off; b = np.asarray(b_mm, float) / 1e3 - off
        if not (K.workspace.is_reachable(self.mw.m, a) and K.workspace.is_reachable(self.mw.m, b)):
            return None
        return feasibility.segment_min_time(self.mw.m, a, b, self.mw.payloads()[0], self.mw.m.dt)

    def auto_times(self):
        try:
            R = self.rows()
        except ValueError as e:
            self.lbl_check.setText(f"<span style='color:{style.BAD}'>{e}</span>"); return
        for i in range(1, len(R)):
            tmin = self._seg_min(R[i - 1][:3], R[i][:3])
            if tmin is not None:
                R[i][3] = self._suggest(R[i - 1][:3], R[i][:3], tmin); self._set_row(i, R[i])
        self._validate()

    def _validate(self):
        """Marca puntos fuera de alcance y tiempos que los motores no pueden cumplir."""
        self.tb.setVerticalHeaderLabels([f"P{i + 1}" for i in range(self.tb.rowCount())])
        try:
            R = self.rows()
        except ValueError as e:
            self.lbl_check.setText(f"<span style='color:{style.BAD}'>{e}</span>"); self.bt_run.setEnabled(False); return False
        errs, warn = [], []
        off = self.mw.offset
        bad_bg, ok_bg = QtGui.QColor(style.BAD), QtGui.QColor(0, 0, 0, 0)
        bad_bg.setAlpha(70)
        self.tb.blockSignals(True)
        for i, r in enumerate(R):
            reach = K.workspace.is_reachable(self.mw.m, np.array(r[:3]) / 1e3 - off)
            for c in range(3):
                self.tb.item(i, c).setBackground(ok_bg if reach else bad_bg)
            if not reach:
                errs.append(f"P{i + 1} está fuera del espacio de trabajo")
            it = self.tb.item(i, 3); it.setBackground(ok_bg); it.setToolTip("")
            if i == 0:
                it.setToolTip("Al primer punto el robot llega a velocidad segura desde donde esté")
            elif reach and K.workspace.is_reachable(self.mw.m, np.array(R[i - 1][:3]) / 1e3 - off):
                tmin = self._seg_min(R[i - 1][:3], r[:3])
                if tmin:
                    it.setToolTip(f"Mínimo alcanzable: {tmin:.2f} s")
                    if r[3] < tmin:
                        it.setBackground(bad_bg)
                        errs.append(f"P{i - 1 + 1}→P{i + 1}: {r[3]:.2f} s es muy poco; los motores necesitan al menos {tmin:.2f} s")
                    elif r[3] < 1.1 * tmin:
                        warn.append(f"P{i}→P{i + 1} está al límite ({r[3]:.2f} s, mínimo {tmin:.2f} s)")
            if r[4] < 0:
                errs.append(f"P{i + 1}: la espera no puede ser negativa")
        self.tb.blockSignals(False)
        if len(R) >= 2 and not errs:                   # el camino entre puntos también debe quedar dentro
            try:
                from delta_core import trajectory
                pts = [dict(x=r[0] / 1e3 - off[0], y=r[1] / 1e3 - off[1], z=r[2] / 1e3 - off[2],
                            t=max(r[3], 0.05) if i else 0.0, pausa=r[4]) for i, r in enumerate(R)]
                interp = self.cb_interp.currentData()
                tr = trajectory.waypoints(pts, interp=interp, dt=self.mw.m.dt)
                out = next((j for j in range(0, len(tr.p), 5) if not K.workspace.is_reachable(self.mw.m, tr.p[j])), None)
                if out is not None:
                    k = trajectory.segment_of(pts, tr.t[out], interp)
                    q = np.round((tr.p[out] + off) * 1e3, 1)
                    errs.append(f"El camino P{k + 1}→P{k + 2} sale del espacio de trabajo (pasa por {q} mm) aunque los puntos "
                                "estén dentro: acerque al centro esos puntos o use «Para en cada punto»")
            except Exception:
                pass
        n = len(R)
        total = sum(r[3] + r[4] for r in R[1:]) + (R[0][4] if R else 0)
        if n < 2:
            msg, col = f"{n} punto(s). Guarde al menos 2 para formar una trayectoria.", style.WARN
        elif errs:
            msg, col = "✗ " + "<br>✗ ".join(errs[:6]) + ("<br>…" if len(errs) > 6 else ""), style.BAD
        else:
            msg = f"✓ {n} puntos · {total:.1f} s por ciclo" + ((" · ⚠ " + "; ".join(warn[:3])) if warn else "")
            col = style.WARN if warn else style.OK
        self.lbl_check.setText(f"<span style='color:{col}'>{msg}</span>")
        ok = n >= 2 and not errs
        self.bt_run.setEnabled(ok)
        try:
            self.mw.view.set_waypoints(np.array([r[:3] for r in R]) / 1e3 if R else None)
        except Exception:
            pass
        return ok

    # ------------------------------------------------------------ archivos
    def points(self):
        return [dict(x=r[0], y=r[1], z=r[2], t=r[3] if i else 0.0, pausa=r[4]) for i, r in enumerate(self.rows())]

    def save(self):
        os.makedirs(FOLDER, exist_ok=True)
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Guardar trayectoria", os.path.join(FOLDER, "trayectoria.json"),
                                                        "Trayectoria (*.json)")
        if not path:
            return
        data = dict(formato="DeltaControllerRobots/puntos/1", unidades="mm, s", ciclos=self.sp_rep.value(),
                    interp=self.cb_interp.currentData(), herramienta=self.mw.tool_panel.tool.name, puntos=self.points())
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=1, ensure_ascii=False)
        self.mw.log(f"Trayectoria guardada en {path}")

    def load(self):
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Abrir trayectoria", FOLDER, "Trayectoria (*.json)")
        if not path:
            return
        try:
            with open(path, encoding="utf-8") as f:
                d = json.load(f)
            pts = d["puntos"]
            self.tb.setRowCount(0)
            for p in pts:
                self._insert([float(p["x"]), float(p["y"]), float(p["z"]), float(p.get("t", 0)), float(p.get("pausa", 0))])
            self.sp_rep.setValue(int(d.get("ciclos", 1)))
            self.cb_interp.setCurrentIndex(max(0, self.cb_interp.findData(d.get("interp", "quintico"))))
        except Exception as e:
            QtWidgets.QMessageBox.warning(self, "Abrir trayectoria", f"No se pudo leer el archivo: {e}")
        self._validate()

    # ------------------------------------------------------------ ejecución
    def goto(self):
        r = self.tb.currentRow()
        if r < 0:
            return
        p = np.array(self._row(r)[:3]) / 1e3 - self.mw.offset
        if not K.workspace.is_reachable(self.mw.m, p):
            QtWidgets.QMessageBox.warning(self, "Ir al punto", "El punto está fuera del espacio de trabajo."); return
        self.mw._move(p, 0.05)

    def to_task(self, analyze=False):
        if not self._validate():
            QtWidgets.QMessageBox.warning(self, "Trayectoria", "Corrija los puntos marcados en rojo."); return False
        mw = self.mw
        mw.clear_code() if mw.code_traj is not None else None
        mw.cb_kind.setCurrentIndex(mw.cb_kind.findData("puntos"))
        mw.wp.set_points(self.points(), self.cb_interp.currentData())
        mw.sp_rep.setValue(self.sp_rep.value()); mw.sl_vel.setValue(100)
        mw.dock_task.show(); mw.dock_task.set_collapsed(False); mw.task_tabs.setCurrentIndex(0)
        if analyze:
            mw.analyze()
            return mw.desc is not None
        return True

    def run(self):
        if not self.to_task(analyze=True):
            return
        mw = self.mw
        if not mw.chk_torque.isChecked():
            if QtWidgets.QMessageBox.question(self, "Ejecutar trayectoria", "El robot está libre. Se activará el torque en la pose "
                                              "actual antes de moverlo. Suelte el efector final.\n¿Continuar?") != QtWidgets.QMessageBox.Yes:
                return
            mw.chk_torque.setChecked(True)
        mw.log(f"Modo colaborativo: ejecutando {self.tb.rowCount()} puntos × {self.sp_rep.value()} ciclo(s)")
        mw.run_routine()

    def closeEvent(self, e):
        self.timer.stop()
        if self.mw.cb_kind.currentData() != "puntos":
            self.mw.view.set_waypoints(None)
        super().closeEvent(e)
