# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Paneles reutilizables: indicadores, editor de puntos, herramienta, árbol de
la estación, gráficas de movimiento y comparativa."""
from __future__ import annotations

import math

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore, QtWidgets

from delta_core import control
from delta_core import kinematics as K
from delta_core import tools as T

from . import style

PLOTS = []


def plot(title="", xlabel="t [s]", ylabel=""):
    w = pg.PlotWidget(title=title)
    w.showGrid(x=True, y=True, alpha=0.15)
    w.setLabel("bottom", xlabel); w.setLabel("left", ylabel)
    for ax in ("bottom", "left"):
        w.getAxis(ax).enableAutoSIPrefix(False)
    w.setMinimumHeight(120)
    w.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Ignored)
    PLOTS.append(w)
    retheme(w)
    return w


def retheme(w=None):
    t = style.THEME
    for p in ([w] if w else PLOTS):
        p.setBackground(t["plot_bg"])
        for ax in ("bottom", "left"):
            a = p.getAxis(ax); a.setPen(t["plot_fg"]); a.setTextPen(t["plot_fg"])
        p.setTitle(p.plotItem.titleLabel.text, color=t["plot_fg"], size="9.5pt")


def legend(w):
    lg = w.addLegend(offset=(8, 2), labelTextColor=style.THEME["plot_fg"], colCount=4)
    return lg


def item(text, right=False, color=None):
    it = QtWidgets.QTableWidgetItem(text)
    it.setFlags(it.flags() & ~QtCore.Qt.ItemIsEditable)
    if right:
        it.setTextAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
    if color:
        from PySide6 import QtGui
        it.setForeground(QtGui.QColor(color))
    return it


def fmt(v, d=2):
    if v is None or (isinstance(v, float) and not math.isfinite(v)):
        return "–"
    return f"{v:.{d}f}"


def table(headers, stretch=None):
    tb = QtWidgets.QTableWidget(0, len(headers))
    tb.setHorizontalHeaderLabels(headers)
    tb.verticalHeader().hide(); tb.setAlternatingRowColors(True)
    tb.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
    tb.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Ignored)
    tb.setMinimumHeight(90)
    h = tb.horizontalHeader(); h.setDefaultAlignment(QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter)
    h.setSectionResizeMode(QtWidgets.QHeaderView.Interactive)
    if stretch is not None:
        h.setSectionResizeMode(stretch, QtWidgets.QHeaderView.Stretch)
    return tb


def wrap_label(text="", name=None):
    lb = QtWidgets.QLabel(text)
    if name:
        lb.setObjectName(name)
    lb.setWordWrap(True)
    lb.setSizePolicy(QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Preferred)
    return lb


# ------------------------------------------------------------------ indicadores
class KpiStrip(QtWidgets.QWidget):
    """Cinta translúcida de indicadores sobre el visor 3D (Vista > Cinta de indicadores)."""
    ITEMS = [("dur", "Duración", "s"), ("len", "Recorrido", "mm"), ("vmax", "V. pico", "mm/s"),
             ("par", "Par req.", "%"), ("err", "Error RMS", "mm"), ("energia", "Energía", "A²s"),
             ("cpu", "Cómputo", "µs"), ("estado", "Estado", "")]

    def __init__(self, parent=None):
        super().__init__(parent, objectName="ribbon")
        self.setAttribute(QtCore.Qt.WA_StyledBackground, True)
        v = QtWidgets.QVBoxLayout(self); v.setContentsMargins(12, 4, 12, 4); v.setSpacing(0)
        h = QtWidgets.QHBoxLayout(); h.setSpacing(0); v.addLayout(h)
        self.v = {}
        for i, (k, lbl, unit) in enumerate(self.ITEMS):
            if i:
                sep = QtWidgets.QFrame(objectName="kpisep"); sep.setFixedWidth(1); sep.setFixedHeight(30); h.addWidget(sep)
            f = QtWidgets.QFrame(objectName="kpi"); fv = QtWidgets.QVBoxLayout(f); fv.setContentsMargins(12, 2, 12, 2); fv.setSpacing(0)
            val = QtWidgets.QLabel("–", objectName="kpival"); cap = QtWidgets.QLabel(f"{lbl} ({unit})" if unit else lbl, objectName="kpilbl")
            fv.addWidget(val); fv.addWidget(cap); h.addWidget(f, 1)
            f.setSizePolicy(QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Fixed)
            self.v[k] = val
        self.pose = QtWidgets.QLabel(objectName="ribbonpose"); self.pose.setContentsMargins(12, 2, 0, 0); v.addWidget(self.pose)

    def set(self, key, text, color=None, tip=None):
        lb = self.v[key]; lb.setText(text)
        lb.setStyleSheet(f"color: {color};" if color else "")
        if tip:
            lb.setToolTip(tip)


# ------------------------------------------------------------------ editor de puntos
class WaypointEditor(QtWidgets.QWidget):
    changed = QtCore.Signal()
    capture = QtCore.Signal()
    COLS = ["X [mm]", "Y [mm]", "Z [mm]", "t tramo [s]", "Pausa [s]"]

    def __init__(self):
        super().__init__()
        v = QtWidgets.QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0)
        self.tb = table(self.COLS)
        self.tb.setMinimumHeight(170)
        self.tb.horizontalHeader().setSectionResizeMode(QtWidgets.QHeaderView.Stretch)
        self.tb.itemChanged.connect(lambda *_: self.changed.emit())
        v.addWidget(self.tb)
        h = QtWidgets.QHBoxLayout()
        for txt, fn in (("+ Punto", self.add), ("− Quitar", self.remove), ("↑", lambda: self.move(-1)),
                        ("↓", lambda: self.move(1)), ("Capturar pose", self.capture.emit)):
            b = QtWidgets.QPushButton(txt); b.clicked.connect(fn); h.addWidget(b)
            b.setSizePolicy(QtWidgets.QSizePolicy.Minimum, QtWidgets.QSizePolicy.Fixed)
        h.addStretch(1)
        v.addLayout(h)
        h = QtWidgets.QHBoxLayout()
        h.addWidget(QtWidgets.QLabel("Interpolación"))
        self.interp = QtWidgets.QComboBox(); self.interp.addItem("Quíntica (para en cada punto)", "quintico")
        self.interp.addItem("Spline cúbica (continua)", "spline")
        self.interp.currentIndexChanged.connect(lambda *_: self.changed.emit())
        h.addWidget(self.interp, 1)
        v.addLayout(h)
        for r in ([0, 0, -300, 0, 0], [60, 0, -320, 0.6, 0.2], [60, 60, -300, 0.6, 0], [-40, 50, -330, 0.8, 0], [0, 0, -300, 0.8, 0]):
            self.add(r)

    def add(self, row=None):
        if row is None or isinstance(row, bool):
            r = self.tb.currentRow()
            row = [float(self.tb.item(max(r, 0), c).text()) for c in range(5)] if self.tb.rowCount() else [0, 0, -300, 0, 0]
            row[3] = max(row[3], 0.6)
        self.tb.blockSignals(True)
        i = self.tb.rowCount(); self.tb.insertRow(i)
        for c, val in enumerate(row):
            it = QtWidgets.QTableWidgetItem(f"{val:g}"); it.setTextAlignment(QtCore.Qt.AlignRight | QtCore.Qt.AlignVCenter)
            self.tb.setItem(i, c, it)
        self.tb.blockSignals(False); self.changed.emit()

    def set_points(self, puntos, interp=None):
        """Reemplaza la tabla (puntos en mm, como llegan de Node-RED)."""
        self.tb.blockSignals(True); self.tb.setRowCount(0); self.tb.blockSignals(False)
        for p in puntos:
            self.add([float(p["x"]), float(p["y"]), float(p["z"]), float(p.get("t", 0.8)), float(p.get("pausa", 0.0))])
        if interp:
            self.interp.setCurrentIndex(max(0, self.interp.findData(interp)))

    def add_point(self, p_mm):
        self.add([round(p_mm[0], 1), round(p_mm[1], 1), round(p_mm[2], 1), 0.8, 0.0])

    def remove(self):
        if self.tb.rowCount() > 2:
            self.tb.removeRow(max(self.tb.currentRow(), 0)); self.changed.emit()

    def move(self, d):
        r = self.tb.currentRow(); n = r + d
        if r < 0 or not 0 <= n < self.tb.rowCount():
            return
        self.tb.blockSignals(True)
        for c in range(5):
            a, b = self.tb.takeItem(r, c), self.tb.takeItem(n, c)
            self.tb.setItem(r, c, b); self.tb.setItem(n, c, a)
        self.tb.blockSignals(False); self.tb.selectRow(n); self.changed.emit()

    def points(self):
        out = []
        for r in range(self.tb.rowCount()):
            try:
                x, y, z, t, pa = (float(self.tb.item(r, c).text().replace(",", ".")) for c in range(5))
            except (AttributeError, ValueError):
                raise ValueError(f"Valor no numérico en la fila {r + 1}")
            out.append(dict(x=x / 1000, y=y / 1000, z=z / 1000, t=t, pausa=pa))
        return out


# ------------------------------------------------------------------ herramienta
class ToolPanel(QtWidgets.QWidget):
    changed = QtCore.Signal(object)
    state_changed = QtCore.Signal(object)

    def __init__(self, flange=0.0):
        super().__init__()
        self.flange = flange
        f = QtWidgets.QFormLayout(self)
        self.cb = QtWidgets.QComboBox()
        self._load()
        self.cb.currentIndexChanged.connect(self._rebuild)
        f.addRow("Herramienta", self.cb)
        self.desc = wrap_label(name="muted"); f.addRow(self.desc)
        self.joints_box = QtWidgets.QWidget(); self.jf = QtWidgets.QFormLayout(self.joints_box); self.jf.setContentsMargins(0, 0, 0, 0)
        f.addRow(self.joints_box)
        self.state = QtWidgets.QPushButton(); self.state.setCheckable(True)
        self.state.toggled.connect(self._state); f.addRow(self.state)
        self.info = wrap_label(name="muted"); f.addRow(self.info)
        self._rebuild()

    def _load(self):
        self.tools = {t.key: t for t in T.catalog()}
        for t in self.tools.values():
            t.flange = self.flange
        self.cb.blockSignals(True); self.cb.clear()
        for t in self.tools.values():
            self.cb.addItem(t.name + ("  ★" if t.key != t.tipo else ""), t.key)
        self.cb.blockSignals(False)

    def reload(self, select=None):
        """Vuelve a leer las herramientas propias (tras el diálogo Modelo de herramienta)."""
        key = select or self.cb.currentData()
        self._load()
        i = self.cb.findData(key); self.cb.setCurrentIndex(max(0, i)); self._rebuild()

    @property
    def tool(self):
        return self.tools[self.cb.currentData()]

    def _rebuild(self):
        t = self.tool
        while self.jf.rowCount():
            self.jf.removeRow(0)
        for j in t.joints:
            s = QtWidgets.QSlider(QtCore.Qt.Horizontal); s.setRange(int(j.lo), int(j.hi)); s.setValue(int(j.value))
            lb = QtWidgets.QLabel(f"{j.value:.0f}°"); lb.setFixedWidth(42)
            s.valueChanged.connect(lambda v, j=j, lb=lb: (setattr(j, "value", float(v)), lb.setText(f"{v}°"), self._emit()))
            row = QtWidgets.QHBoxLayout(); row.addWidget(s); row.addWidget(lb)
            self.jf.addRow(j.name, row)
        self.desc.setText(t.description)
        self.state.setVisible(bool(t.state_name))
        self.state.blockSignals(True); self.state.setChecked(t.state); self.state.blockSignals(False)
        self._label_state()
        self._emit()

    def _label_state(self):
        t = self.tool
        if t.state_name:
            self.state.setText(f"{t.state_name}: {'activado' if t.state else 'desactivado'}")

    def _state(self, on):
        self.tool.state = on; self._label_state(); self.state_changed.emit(self.tool)

    def _emit(self):
        t = self.tool; o = t.tcp_offset * 1000
        grip = ""
        if t.gripper and "apertura_abierta" in t.dims:
            grip = (f"\nPinza: apertura {t.dims['apertura_abierta'] * 1e3:.0f} mm abierta / "
                    f"{t.dims.get('apertura_cerrada', 0) * 1e3:.0f} mm cerrada")
        self.info.setText(f"Masa {t.mass * 1000:.0f} g (se suma a la carga conocida por el modelo)\n"
                          f"TCP respecto a la plataforma: [{o[0]:.1f}, {o[1]:.1f}, {o[2]:.1f}] mm" + grip)
        self.changed.emit(t)


# ------------------------------------------------------------------ árbol de la estación
class StationTree(QtWidgets.QWidget):
    visibility = QtCore.Signal(str, bool)
    INFO = {
        "estructura": "Estructura de aluminio del CAD Robot_Delta.stp (solo visual).",
        "robot": "Delta rotacional 3-RUU. Tres Dynamixel MX-64; R = {R} mm, r = {r} mm, L1 = {L1} mm, L2 = {L2} mm.",
        "herramienta": "Efector final activo; se cambia en la pestaña Herramienta.",
        "trayectoria": "Rutina planificada para el TCP.",
        "puntos": "Puntos del editor de trayectorias.",
        "rastro": "Recorrido real del TCP en la última ejecución.",
        "espacio": "Espacio de trabajo válido (2 000 poses muestreadas).",
        "ejes": "Marco del robot: X rojo, Y verde, Z azul; origen en el plano de los motores.",
        "rejilla": "Piso de la estructura, celdas de 50 mm.",
        "celda": "Celda flexible: dos ABB IRB140 y SCADA, conectados por MQTT a través de Node-RED.",
    }

    def __init__(self, model):
        super().__init__()
        self.m = model
        v = QtWidgets.QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0)
        self.tree = QtWidgets.QTreeWidget(); self.tree.setHeaderHidden(True)
        root = QtWidgets.QTreeWidgetItem(["Estación"]); self.tree.addTopLevelItem(root)
        delta = QtWidgets.QTreeWidgetItem(["Robot Delta"]); root.addChild(delta)
        self.nodes = {}
        for parent, key, label, on in [(delta, "robot", "Brazos y plataforma", True), (delta, "herramienta", "Herramienta", True),
                                       (root, "estructura", "Estructura", True), (root, "trayectoria", "Trayectoria", True),
                                       (root, "puntos", "Puntos XYZ", True), (root, "rastro", "Rastro de ejecución", True),
                                       (root, "espacio", "Espacio de trabajo", False), (root, "ejes", "Ejes del robot", True),
                                       (root, "rejilla", "Rejilla", True)]:
            it = QtWidgets.QTreeWidgetItem([label]); it.setData(0, QtCore.Qt.UserRole, key)
            it.setCheckState(0, QtCore.Qt.Checked if on else QtCore.Qt.Unchecked); parent.addChild(it); self.nodes[key] = it
        cel = QtWidgets.QTreeWidgetItem(["Celda flexible (MQTT)"]); cel.setData(0, QtCore.Qt.UserRole, "celda"); root.addChild(cel)
        for n in ("ABB IRB140 #1", "ABB IRB140 #2", "SCADA / Node-RED"):
            c = QtWidgets.QTreeWidgetItem([n]); c.setData(0, QtCore.Qt.UserRole, "celda"); cel.addChild(c)
        self.tree.expandAll()
        self.tree.itemChanged.connect(self._changed)
        self.tree.currentItemChanged.connect(self._info)
        v.addWidget(self.tree, 1)
        self.props = wrap_label(name="muted"); self.props.setMinimumHeight(60); v.addWidget(self.props)

    def set_tool_name(self, name):
        self.nodes["herramienta"].setText(0, f"Herramienta: {name}")

    def _changed(self, it, col):
        key = it.data(0, QtCore.Qt.UserRole)
        if key and key != "celda":
            self.visibility.emit(key, it.checkState(0) == QtCore.Qt.Checked)

    def _info(self, it, _prev):
        key = it.data(0, QtCore.Qt.UserRole) if it else None
        txt = self.INFO.get(key, "")
        self.props.setText(txt.format(R=f"{self.m.R * 1e3:.2f}", r=f"{self.m.r * 1e3:.2f}",
                                      L1=f"{self.m.L1 * 1e3:.1f}", L2=f"{self.m.L2 * 1e3:.1f}"))


# ------------------------------------------------------------------ gráficas de movimiento
class MotionPlots(QtWidgets.QWidget):
    def __init__(self):
        super().__init__()
        h = QtWidgets.QHBoxLayout(self); h.setContentsMargins(0, 0, 0, 0)
        self.p = [plot("Posición del TCP", ylabel="mm"), plot("Velocidad", ylabel="mm/s"), plot("Aceleración", ylabel="m/s²")]
        for w in self.p:
            h.addWidget(w)
        legend(self.p[0])

    def show(self, traj, meas=None):
        for w in self.p:
            w.clear()
        legend(self.p[0])
        if traj is None:
            return
        data = [traj.p * 1e3, traj.v * 1e3, traj.a]
        for k, w in enumerate(self.p):
            for i, ax in enumerate("XYZ"):
                w.plot(traj.t, data[k][:, i], pen=pg.mkPen(style.AXES[i], width=2), name=f"{ax} ref." if k == 0 else None)
        if meas is not None:
            t, P = meas
            dt = t[1] - t[0]
            k = np.ones(9) / 9           # media móvil de 45 ms: el encoder está cuantizado
            sm = lambda X: np.column_stack([np.convolve(np.pad(X[:, i], 4, mode="edge"), k, "valid") for i in range(3)])  # noqa: E731
            V = sm(np.gradient(sm(P), dt, axis=0))
            A = sm(np.gradient(V, dt, axis=0))
            for k, d in enumerate([P * 1e3, V * 1e3, A]):
                for i, ax in enumerate("XYZ"):
                    self.p[k].plot(t, d[:, i], pen=pg.mkPen(style.AXES[i], width=1.2, style=QtCore.Qt.DashLine),
                                   name=f"{ax} medido" if k == 0 else None)


# ------------------------------------------------------------------ comparativa
class ComparePanel(QtWidgets.QWidget):
    run = QtCore.Signal()

    def __init__(self):
        super().__init__()
        v = QtWidgets.QVBoxLayout(self); v.setContentsMargins(6, 6, 6, 6)
        h = QtWidgets.QHBoxLayout()
        b = QtWidgets.QPushButton("Comparar todos los métodos en el gemelo digital", objectName="primary"); b.clicked.connect(self.run.emit)
        self.chk_store = QtWidgets.QCheckBox("Guardar en la base de conocimiento"); self.chk_store.setChecked(True)
        h.addWidget(b); h.addWidget(self.chk_store); v.addLayout(h)
        self.hit = wrap_label(name="muted"); v.addWidget(self.hit)
        sp = QtWidgets.QSplitter(QtCore.Qt.Horizontal); v.addWidget(sp, 1)
        left = QtWidgets.QSplitter(QtCore.Qt.Vertical)
        self.tb_ctrl = table(["Control", "RMS [mm]", "Máx [mm]", "Final [mm]", "Energía [A²·s]", "Jerk [m/s³]", "Satur. [%]", "Cómputo [µs]"], 0)
        self.tb_solv = table(["Cinemática", "Éxito [%]", "t med [µs]", "t p95 [µs]", "Error máx [mm]", "Saltos", "Iter."], 0)
        left.addWidget(self.tb_ctrl); left.addWidget(self.tb_solv)
        sp.addWidget(left)
        right = QtWidgets.QTabWidget()
        self.pl_err = plot("Error cartesiano", ylabel="mm"); legend(self.pl_err)
        self.pl_bar = plot("Métricas normalizadas (1 = peor)", xlabel="", ylabel="")
        tau_box = QtWidgets.QWidget(); tv = QtWidgets.QVBoxLayout(tau_box); tv.setContentsMargins(0, 0, 0, 0)
        self.cb_tau = QtWidgets.QComboBox()
        for k in control.ORDER:
            self.cb_tau.addItem(control.CONTROLLERS[k].name, k)
        self.cb_tau.currentIndexChanged.connect(self._plot_tau)
        self.pl_tau = plot("Par articular", ylabel="N·m"); tv.addWidget(self.cb_tau); tv.addWidget(self.pl_tau)
        right.addTab(self.pl_err, "Error vs tiempo"); right.addTab(self.pl_bar, "Comparación gráfica"); right.addTab(tau_box, "Par")
        sp.addWidget(right); sp.setSizes([520, 600])
        self.res = None

    def fill(self, res):
        self.res = res
        C, S = res["controllers"], res["solvers"]
        self.tb_ctrl.setRowCount(len(C))
        for i, (k, m) in enumerate(C.items()):
            vals = [control.CONTROLLERS[k].name, fmt(m["rms_mm"]), fmt(m["max_mm"]), fmt(m["final_mm"]), fmt(m["energia"], 3),
                    fmt(m["jerk"], 0), fmt(m["saturacion"] * 100, 1), fmt(m["t_ctrl_us"], 0)]
            for j, t in enumerate(vals):
                self.tb_ctrl.setItem(i, j, item(t, j > 0))
        self.tb_solv.setRowCount(len(S))
        for i, (k, m) in enumerate(S.items()):
            vals = [K.REGISTRY[k].name, fmt(m["exito"] * 100, 1), fmt(m["t_med_us"], 0), fmt(m["t_p95_us"], 0),
                    fmt(m["err_max_mm"], 3), str(m["saltos_rama"]), fmt(m["iter_med"], 1)]
            for j, t in enumerate(vals):
                self.tb_solv.setItem(i, j, item(t, j > 0, style.BAD if (j == 1 and m["exito"] < 0.999) else None))
        for tb in (self.tb_ctrl, self.tb_solv):
            tb.resizeColumnsToContents()
        self.pl_err.clear(); legend(self.pl_err)
        for i, (k, lg) in enumerate(res["logs"].items()):
            self.pl_err.plot(lg["t"], lg["err_mm"], pen=pg.mkPen(style.SERIES[i % 5], width=2), name=control.CONTROLLERS[k].name)
        self.pl_bar.clear(); lgb = legend(self.pl_bar)
        mets = [("rms_mm", "Error RMS"), ("max_mm", "Error máx"), ("energia", "Energía"), ("jerk", "Jerk"), ("t_ctrl_us", "Cómputo")]
        keys = list(C); n = len(keys); w = 0.8 / n
        for i, k in enumerate(keys):
            ys = [C[k][m] / (max(C[x][m] for x in keys) or 1) for m, _ in mets]
            bg = pg.BarGraphItem(x=np.arange(len(mets)) + (i - (n - 1) / 2) * w, height=ys, width=w * 0.92,
                                 brush=style.SERIES[i % 5], pen=None)
            self.pl_bar.addItem(bg); lgb.addItem(bg, control.CONTROLLERS[k].name)
        self.pl_bar.setYRange(0, 1.4, padding=0)
        self.pl_bar.getAxis("bottom").setTicks([[(i, lbl) for i, (_, lbl) in enumerate(mets)]])
        self._plot_tau()

    def _plot_tau(self):
        self.pl_tau.clear(); legend(self.pl_tau)
        if not self.res:
            return
        lg = self.res["logs"].get(self.cb_tau.currentData())
        if lg is not None:
            for i in range(3):
                self.pl_tau.plot(lg["t"], lg["tau"][:, i], pen=pg.mkPen(style.SERIES[i], width=1.6), name=f"θ{i + 1}")


# ------------------------------------------------------------------ motores (telemetría y esfuerzos)
class MotorPanel(QtWidgets.QWidget):
    """Telemetría en vivo de los tres MX-64 y análisis de esfuerzos de la última rutina."""
    reboot = QtCore.Signal(int)
    COLS = ["Motor", "θ [°]", "ω [rpm]", "I [A]", "τ [N·m]", "Carga [%]", "PWM [%]", "V [V]", "T [°C]", "Error"]
    STRESS = [("par_rms_nm", "τ RMS [N·m]", 2), ("par_pico_nm", "τ pico [N·m]", 2), ("par_eq_cubico_nm", "τ eq. cúbico [N·m]", 2),
              ("par_pico_pct_bloqueo", "τ pico / bloqueo [%]", 0), ("t_sobre_50pct", "Tiempo > 50 % bloqueo", 2),
              ("corriente_rms_a", "I RMS [A]", 2), ("corriente_pico_a", "I pico [A]", 2), ("energia_cobre_j", "Pérdidas cobre [J]", 2),
              ("potencia_mec_pico_w", "P mec. pico [W]", 2), ("trabajo_pos_j", "Trabajo + [J]", 2), ("trabajo_neg_j", "Trabajo − [J]", 2),
              ("vel_pico_rpm", "ω pico [rpm]", 1), ("vel_pico_pct_vacio", "ω pico / vacío [%]", 0), ("temp_max_c", "T máx [°C]", 1),
              ("temp_aumento_c", "ΔT [°C]", 1), ("margen_termico_c", "Margen térmico [°C]", 1), ("tension_min_v", "V mín [V]", 1),
              ("pwm_pico_pct", "PWM pico [%]", 0)]
    WINDOW_S = 120.0

    def __init__(self):
        super().__init__()
        v = QtWidgets.QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0)
        top = QtWidgets.QHBoxLayout()
        self.lbl_status = wrap_label("Sin telemetría", "muted"); top.addWidget(self.lbl_status, 1)
        self.cb_reboot = QtWidgets.QSpinBox(minimum=0, maximum=252, value=1, prefix="ID ")
        b = QtWidgets.QPushButton("Reiniciar motor (borra error)"); b.clicked.connect(lambda: self.reboot.emit(self.cb_reboot.value()))
        self.bt_csv = QtWidgets.QPushButton("Guardar última ejecución (CSV)…"); self.bt_csv.setEnabled(False)
        self.bt_csv.clicked.connect(self.save_csv)
        for x in (self.cb_reboot, b, self.bt_csv):
            top.addWidget(x)
        v.addLayout(top)
        sp = QtWidgets.QSplitter(QtCore.Qt.Horizontal)
        left = QtWidgets.QWidget(); lv = QtWidgets.QVBoxLayout(left); lv.setContentsMargins(0, 0, 0, 0)
        self.tb = table(self.COLS); self.tb.setRowCount(3); lv.addWidget(self.tb, 2)
        self.tb_st = table(["Indicador", "Motor 1", "Motor 2", "Motor 3"], stretch=0); lv.addWidget(self.tb_st, 3)
        self.lbl_alert = wrap_label("", None); lv.addWidget(self.lbl_alert)
        sp.addWidget(left)
        right = QtWidgets.QWidget(); rv = QtWidgets.QVBoxLayout(right); rv.setContentsMargins(0, 0, 0, 0)
        self.pl_temp = plot("Temperatura de los motores", ylabel="°C"); legend(self.pl_temp)
        self.pl_tau = plot("Par estimado (corriente × kt)", ylabel="N·m"); legend(self.pl_tau)
        rv.addWidget(self.pl_temp); rv.addWidget(self.pl_tau)
        sp.addWidget(right); sp.setSizes([620, 520])
        v.addWidget(sp, 1)
        self.c_temp = [self.pl_temp.plot(pen=pg.mkPen(style.SERIES[k], width=2), name=f"M{k + 1}") for k in range(3)]
        self.c_tau = [self.pl_tau.plot(pen=pg.mkPen(style.SERIES[k], width=1.5), name=f"M{k + 1}") for k in range(3)]
        self.buf_t, self.buf_temp, self.buf_tau = [], [[], [], []], [[], [], []]
        self.last_exec = None
        self._n = 0

    def update_telemetry(self, motores, t=None):
        import time as _t
        t = _t.time() if t is None else t
        for r, mtr in enumerate(motores[:3]):
            err = mtr.get("error_txt") or ""
            vals = [str(mtr["id"]), fmt(mtr["q_deg"], 1), fmt(mtr["w_rpm"], 1), fmt(mtr["corriente_a"], 2), fmt(mtr["par_nm"], 2),
                    fmt(mtr["carga_pct"], 0), fmt(mtr["pwm_pct"], 0), fmt(mtr["tension_v"], 1), fmt(mtr["temp_c"], 1), err or "—"]
            hot = mtr["temp_c"] >= 65
            for c, x in enumerate(vals):
                col = style.BAD if (c == 9 and err) or (c == 8 and hot) else None
                self.tb.setItem(r, c, item(x, 1 <= c <= 8, col))
        self.buf_t.append(t)
        for k, mtr in enumerate(motores[:3]):
            self.buf_temp[k].append(mtr["temp_c"]); self.buf_tau[k].append(mtr["par_nm"])
        while self.buf_t and t - self.buf_t[0] > self.WINDOW_S:
            self.buf_t.pop(0)
            for b in self.buf_temp + self.buf_tau:
                b.pop(0)
        self._n += 1
        if self._n % 4 == 0 and self.isVisible():          # redibujar a ~5 Hz
            x = np.asarray(self.buf_t) - t
            for k in range(min(3, len(motores))):
                self.c_temp[k].setData(x, self.buf_temp[k]); self.c_tau[k].setData(x, self.buf_tau[k])
        self.lbl_status.setText(f"Telemetría en vivo · {len(motores)} motores · T máx {max(m['temp_c'] for m in motores):.1f} °C")

    def show_stress(self, esfuerzo, ejecucion=None):
        if not esfuerzo:
            return
        mot = esfuerzo["motores"]
        self.tb_st.setHorizontalHeaderLabels(["Indicador"] + [f"Motor {m['id']}" for m in mot])
        self.tb_st.setRowCount(len(self.STRESS))
        for r, (k, lbl, d) in enumerate(self.STRESS):
            self.tb_st.setItem(r, 0, item(lbl))
            for c, m in enumerate(mot):
                self.tb_st.setItem(r, c + 1, item(fmt(m[k], d), True))
        al = esfuerzo.get("alertas") or []
        self.lbl_alert.setText(("⚠ " + "<br>⚠ ".join(al)) if al else
                               f"Rutina de {esfuerzo['duracion_s']:.2f} s, {esfuerzo['muestras']} muestras: sin alertas de esfuerzo.")
        self.lbl_alert.setStyleSheet(f"color: {style.WARN if al else style.OK};")
        if ejecucion is not None:
            self.last_exec = ejecucion; self.bt_csv.setEnabled(True)

    def save_csv(self):
        if not self.last_exec or not self.last_exec.get("registro"):
            return
        import csv
        name = self.last_exec.get("nombre", "ejecucion")
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Guardar registro", f"{name}.csv", "CSV (*.csv)")
        if path:
            write_exec_csv(path, self.last_exec["registro"])


def write_exec_csv(path, reg):
    """Guarda el registro (listas) que llega por MQTT en <prefijo>/ejecucion."""
    import csv
    n = len(reg["t"]); nm = len(reg["q"][0]) if n else 3
    cols = ["t"] + [f"{a}_{i + 1}" for a in ("q_deg", "w_rpm", "par_nm", "i_a", "pwm_pct", "v", "temp_c") for i in range(nm)]
    with open(path, "w", newline="") as f:
        w = csv.writer(f); w.writerow(cols)
        for k in range(n):
            row = [reg["t"][k]]
            for a, sc in (("q", 180 / math.pi), ("qd", 60 / (2 * math.pi)), ("tau", 1), ("current_a", 1),
                          ("pwm_pct", 1), ("voltage_v", 1), ("temp_c", 1)):
                row += [round(x * sc, 4) for x in reg[a][k]]
            w.writerow(row)
