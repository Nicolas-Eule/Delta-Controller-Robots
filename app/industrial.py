# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Página «Robots industriales»: brazo antropomórfico 6R, SCARA, paletizador,
cartesiano, cilíndrico, polar y robots propios.

Todo ocurre en simulación (no mueve motores): se elige robot, rutina, cinemática
y ley de control; se analiza si la rutina cabe en el alcance, el par y la
velocidad; se simula con la planta perturbada; se comparan las leyes y se busca
la mayor velocidad que respeta una tolerancia.
"""
from __future__ import annotations

import csv
import os

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore, QtWidgets

from delta_core.industrial import control as C
from delta_core.industrial import kinematics as K
from delta_core.industrial import library, recommend, routines as RT, simulate as S, urdf

from . import robot_shapes, style
from .shading import robot_shader
from .panels import fmt, item, legend, plot, table, wrap_label

COLORS = ["#2f6a9e", "#c08a2d", "#3f8f5a", "#8e5ea2", "#c0504d", "#4aa3a2"]


def _spin(v, lo, hi, dec=1, step=None):
    s = QtWidgets.QDoubleSpinBox(decimals=dec, minimum=lo, maximum=hi)
    s.setSingleStep(step or max(10 ** -dec, abs(v) / 20 if v else 1)); s.setValue(v); s.setKeyboardTracking(False)
    return s


# ------------------------------------------------------------------ visores
class ChainView3D(QtWidgets.QWidget):
    """Robot de n articulaciones con carcasas, motores y herramienta (robot_shapes), ruta y rastro."""

    def __init__(self, parent=None):
        super().__init__(parent)
        import pyqtgraph.opengl as gl

        from .view3d import NavGLView
        self.gl = gl; self.shader = robot_shader()
        v = QtWidgets.QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0)
        self.w = NavGLView(); self.w.setSizePolicy(QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Ignored); v.addWidget(self.w, 1)
        fmt = self.w.format(); fmt.setSamples(4); self.w.setFormat(fmt)                       # bordes suaves
        self.grid = gl.GLGridItem(glOptions="translucent"); self.w.addItem(self.grid)
        self.path = gl.GLLinePlotItem(pos=np.zeros((2, 3)), color=pg.mkColor(style.SERIES[0]).getRgbF(), width=2, antialias=True)
        self.trace = gl.GLLinePlotItem(pos=np.zeros((2, 3)), color=pg.mkColor("#e5912e").getRgbF(), width=2, antialias=True)
        self.w.addItem(self.path); self.w.addItem(self.trace)
        self.parts, self.items = [], []
        self._aspect = 1.0
        self.rb = self.q = self.tool = None
        self.apply_theme()

    def apply_theme(self):
        self.w.setBackgroundColor(style.THEME["view_bg"])
        self.grid.setColor((255, 255, 255, 40) if style.THEME.get("name") == "oscuro" else (90, 98, 110, 70))

    def _rebuild(self):
        gl = self.gl
        for it in self.items:
            self.w.removeItem(it)
        self.parts, self.items = robot_shapes.build(self.rb, self.tool), []
        for p in self.parts:
            md = gl.MeshData(vertexes=p.v, faces=p.f, vertexColors=p.c); md._vertexNormals = p.n   # normales con aristas vivas
            it = gl.GLMeshItem(meshdata=md, shader=self.shader, smooth=True, glOptions="opaque"); self.w.addItem(it); self.items.append(it)

    def set_robot(self, rb):
        self.rb = rb; self._rebuild()
        size = float(np.linalg.norm(rb.skeleton(rb.home)[-1])) + 0.2
        g = max(1.0, round(size * 2.2, 1)); self.grid.setSize(g, g); self.grid.setSpacing(g / 20, g / 20)
        R, o = rb.frames(rb.home); E = []                                                      # encuadre: caja del robot y zona de trabajo
        for p in self.parts:
            M = robot_shapes.pose(p, R[0], o[0]); v = p.v @ M[:3, :3].T + M[:3, 3]; E += [v.min(0), v.max(0)]
        E = np.array(E + [rb.centro]); c = (E.min(0) + E.max(0)) / 2
        from pyqtgraph import Vector
        self.w.opts["center"] = Vector(*c); self.w.setCameraPosition(distance=0.86 * float(np.linalg.norm(np.ptp(E, axis=0))) * self._aspect, elevation=18, azimuth=-52)
        self.set_path(None); self.set_trace(None); self.set_q(rb.home)

    def resizeEvent(self, ev):
        """El campo visual es horizontal: en ventanas anchas se aleja la cámara para no cortar el robot (respeta el zoom del usuario)."""
        a = max(1.0, self.width() / max(self.height(), 1))
        self.w.opts["distance"] *= a / self._aspect; self._aspect = a
        super().resizeEvent(ev)

    def set_tool(self, tool):
        """Herramienta dibujada: None = la habitual del robot."""
        if tool != self.tool:
            self.tool = tool
            if self.rb is not None:
                self._rebuild(); self.set_q(self.q)

    def set_q(self, q):
        self.q = np.asarray(q, float); R, o = self.rb.frames(self.q)
        for p, it in zip(self.parts, self.items):
            it.setTransform(pg.Transform3D(*robot_shapes.pose(p, R[0], o[0]).flatten()))

    def set_path(self, P):
        self.path.setData(pos=np.zeros((2, 3)) if P is None or len(P) < 2 else np.asarray(P))

    def set_trace(self, P):
        self.trace.setData(pos=np.zeros((2, 3)) if P is None or len(P) < 2 else np.asarray(P))


class ChainView2D(QtWidgets.QWidget):
    """Respaldo sin OpenGL: vistas superior y lateral."""

    def __init__(self, parent=None):
        super().__init__(parent)
        h = QtWidgets.QHBoxLayout(self); h.setContentsMargins(0, 0, 0, 0)
        self.p = [plot("Superior (XY) [mm]", "x", "y"), plot("Lateral (XZ) [mm]", "x", "z")]
        self.items = []
        for w in self.p:
            w.setAspectLocked(True); h.addWidget(w)
            self.items.append((w.plot(pen=pg.mkPen(style.SERIES[0], width=1.5)), w.plot(pen=pg.mkPen("#e5912e", width=1.5)),
                               w.plot(pen=pg.mkPen("#7a8691", width=5), symbol="o", symbolSize=9, symbolBrush="#3a4048", symbolPen=None)))

    def _set(self, k, P):
        P = np.zeros((0, 3)) if P is None else np.asarray(P) * 1e3
        for its, j in zip(self.items, (1, 2)):
            its[k].setData(P[:, 0], P[:, j])

    def apply_theme(self): ...

    def set_robot(self, rb):
        self.rb = rb; self.set_path(None); self.set_trace(None); self.set_q(rb.home)

    def set_tool(self, tool): ...

    def set_q(self, q): self._set(2, self.rb.skeleton(q))
    def set_path(self, P): self._set(0, P)
    def set_trace(self, P): self._set(1, P)


def make_chain_view():
    if os.environ.get("DELTA_VISTA_2D") != "1":
        try:
            return ChainView3D()
        except Exception:
            pass
    return ChainView2D()


# ------------------------------------------------------------------ editor del robot
class RobotEditor(QtWidgets.QDialog):
    """Cotas, masas y motores de un robot; se guarda como robot propio (.toml)."""
    LINK = ["Articulación", "Tipo", "Eje", "X [mm]", "Y [mm]", "Z [mm]", "Masa [kg]", "CMx [mm]", "CMy [mm]", "CMz [mm]", "Ixx", "Iyy", "Izz", "Ixy", "Ixz", "Iyz"]
    MOTOR = ["Motor", "Tipo", "Mín", "Máx", "Vel. máx", "Par / fuerza máx", "Inercia rotor", "Fricción viscosa", "Fricción Coulomb"]

    def __init__(self, rb, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Dimensiones y motores del robot"); self.resize(1120, 640)
        self.rb, self.saved = rb, None
        v = QtWidgets.QVBoxLayout(self)
        v.addWidget(wrap_label("Con todas las articulaciones en cero, los marcos están alineados con la base (X al frente, Z arriba). X, Y, Z es la posición de "
                               "cada articulación respecto a la anterior. Las inercias van en kg·m² respecto al centro de masa (CM). Se guarda como robot propio: "
                               "el de fábrica no cambia. El tipo y el eje se editan en el archivo .toml.", "muted"))
        h = QtWidgets.QHBoxLayout(); v.addLayout(h)
        self.ed_name = QtWidgets.QLineEdit(rb.nombre + (" (copia)" if not rb.path or rb.path.startswith(library.FACTORY) else ""))
        self.sp_k = _spin(1.0, 0.1, 10, 2, 0.05); b = QtWidgets.QPushButton("Escalar todo"); b.clicked.connect(self._scale)
        b.setToolTip("Mismo material: masa ∝ k³, inercia ∝ k⁵ y par ∝ k⁴")
        h.addWidget(QtWidgets.QLabel("Nombre")); h.addWidget(self.ed_name, 1); h.addWidget(QtWidgets.QLabel("Factor de tamaño")); h.addWidget(self.sp_k); h.addWidget(b)
        self.t1, self.t2 = table(self.LINK), table(self.MOTOR)
        v.addWidget(self.t1, 3); v.addWidget(self.t2, 2)
        f = QtWidgets.QHBoxLayout(); v.addLayout(f)
        self.tcp = [_spin(0, -5000, 5000, 1, 5) for _ in range(3)]; self.cen = [_spin(0, -20000, 20000, 1, 10) for _ in range(3)]
        f.addWidget(QtWidgets.QLabel("TCP desde el último eje [mm]"))
        for s in self.tcp:
            f.addWidget(s)
        f.addSpacing(16); f.addWidget(QtWidgets.QLabel("Centro de trabajo [mm]"))
        for s in self.cen:
            f.addWidget(s)
        f.addStretch(1)
        bb = QtWidgets.QDialogButtonBox(QtWidgets.QDialogButtonBox.Save | QtWidgets.QDialogButtonBox.Cancel)
        bb.button(QtWidgets.QDialogButtonBox.Save).setText("Guardar como robot propio"); bb.button(QtWidgets.QDialogButtonBox.Cancel).setText("Cancelar")
        bb.accepted.connect(self._save); bb.rejected.connect(self.reject); v.addWidget(bb)
        self._fill()

    def _fill(self):
        rb = self.rb

        def put(t, rows, fixed):
            t.setRowCount(len(rows))
            for i, r in enumerate(rows):
                for j, x in enumerate(r):
                    it = QtWidgets.QTableWidgetItem(x if isinstance(x, str) else f"{x:.6g}")
                    if j in fixed:
                        it.setFlags(it.flags() & ~QtCore.Qt.ItemIsEditable)
                    t.setItem(i, j, it)
            t.resizeColumnsToContents()
        put(self.t1, [[j.nombre, j.tipo, j.eje] + [x * 1e3 for x in j.offset] + [j.masa] + [x * 1e3 for x in j.com] + list(j.inercia) for j in rb.joints], (1, 2))
        rows = []
        for m in rb.motors:
            k = 180 / np.pi if m.tipo == "R" else 1e3
            rows.append([m.nombre, "° , N·m" if m.tipo == "R" else "mm , N", m.q_min * k, m.q_max * k, m.v_max * k, m.tau_max, m.J_rotor, m.b, m.tau_c])
        put(self.t2, rows, (1,))
        for s, x in zip(self.tcp, rb.tcp):
            s.setValue(x * 1e3)
        for s, x in zip(self.cen, rb.centro):
            s.setValue(x * 1e3)

    def robot(self):
        r = self.rb.copy()

        def num(t, i, j):
            tx = t.item(i, j).text().replace(",", ".")
            try:
                return float(tx)
            except ValueError:
                raise ValueError(f"«{tx}» no es un número (fila {i + 1}, columna «{t.horizontalHeaderItem(j).text()}»)") from None
        for i, j in enumerate(r.joints):
            g = [num(self.t1, i, k) for k in range(3, 16)]
            j.nombre = self.t1.item(i, 0).text(); j.offset = [x / 1e3 for x in g[:3]]; j.masa = g[3]; j.com = [x / 1e3 for x in g[4:7]]; j.inercia = g[7:]
        for i, m in enumerate(r.motors):
            k = np.pi / 180 if m.tipo == "R" else 1e-3
            g = [num(self.t2, i, c) for c in range(2, 9)]
            m.nombre = self.t2.item(i, 0).text(); m.q_min, m.q_max, m.v_max = g[0] * k, g[1] * k, g[2] * k
            m.tau_max, m.J_rotor, m.b, m.tau_c = g[3:]
        r.tcp = np.array([s.value() / 1e3 for s in self.tcp]); r.centro = np.array([s.value() / 1e3 for s in self.cen])
        r.nombre = self.ed_name.text().strip() or "Robot propio"
        r._pack(); r.home = np.clip(r.home, r.q_min, r.q_max)
        return r

    def _scale(self):
        try:
            self.rb = library.scale(self.robot(), self.sp_k.value())
        except ValueError as e:
            QtWidgets.QMessageBox.warning(self, "Revise los datos", str(e)); return
        self.sp_k.setValue(1.0); self._fill()

    def _save(self):
        try:
            r = self.robot()
            path = os.path.join(library.USER, library.slug(r.nombre) + ".toml")
            same = self.rb.path and os.path.abspath(self.rb.path) == os.path.abspath(path)
            if os.path.exists(path) and not same and QtWidgets.QMessageBox.question(
                    self, "Ya existe", f"Ya hay un robot «{r.nombre}». ¿Reemplazarlo?") != QtWidgets.QMessageBox.Yes:
                return
            tmp = path + ".tmp"
            library.save(r, tmp); library.load(tmp)                      # valida antes de reemplazar
            os.replace(tmp, path); self.saved = path
        except (ValueError, OSError) as e:
            QtWidgets.QMessageBox.warning(self, "Revise los datos", str(e)); return
        self.accept()


# ------------------------------------------------------------------ página
class IndustrialPage(QtWidgets.QWidget):
    def __init__(self, main):
        super().__init__(main)
        self.main = main
        self.rb = self.plan_ = self.log_ = None
        self.gains, self.spins = {}, {}
        root = QtWidgets.QHBoxLayout(self); root.setContentsMargins(6, 6, 6, 6)
        sp = QtWidgets.QSplitter(QtCore.Qt.Horizontal); root.addWidget(sp)
        sa = QtWidgets.QScrollArea(); sa.setWidgetResizable(True); sa.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        sa.setWidget(self._left()); sa.setMinimumWidth(sa.widget().minimumSizeHint().width() + 24); sp.addWidget(sa)
        right = QtWidgets.QSplitter(QtCore.Qt.Vertical); sp.addWidget(right)
        top = QtWidgets.QWidget(); tv = QtWidgets.QVBoxLayout(top); tv.setContentsMargins(0, 0, 0, 0)
        self.view = make_chain_view(); tv.addWidget(self.view, 1); tv.addLayout(self._player())
        right.addWidget(top); right.addWidget(self._tabs())
        right.setSizes([470, 330]); sp.setSizes([400, 1100]); sp.setStretchFactor(1, 1)
        self.timer = QtCore.QTimer(self); self.timer.setInterval(33); self.timer.timeout.connect(self._tick)

    # -------------------------------------------------------- construcción
    def _left(self):
        w = QtWidgets.QWidget(); v = QtWidgets.QVBoxLayout(w)
        self.lbl_name = wrap_label(name="h2"); self.lbl_desc = wrap_label(name="muted"); v.addWidget(self.lbl_name); v.addWidget(self.lbl_desc)
        h = QtWidgets.QHBoxLayout(); v.addLayout(h)
        for t, fn, tip in (("Dimensiones…", self.edit_robot, "Cambiar cotas, masas y motores, o escalar el robot"),
                           ("Exportar URDF…", self.export_urdf, "Para usarlo en otro simulador")):
            b = QtWidgets.QPushButton(t); b.setToolTip(tip); b.clicked.connect(fn); h.addWidget(b)
        g = QtWidgets.QGroupBox("Rutina"); f = QtWidgets.QFormLayout(g); v.addWidget(g); self.form = f
        self.cb_kind = QtWidgets.QComboBox()
        for k, (n, _) in RT.FIELDS.items():
            self.cb_kind.addItem(n, k)
        f.addRow("Tipo", self.cb_kind)
        self.cen = [_spin(0, -20000, 20000, 0, 10) for _ in range(3)]
        hc = QtWidgets.QHBoxLayout()
        for s, n in zip(self.cen, "XYZ"):
            s.setPrefix(n + " "); s.setButtonSymbols(QtWidgets.QAbstractSpinBox.NoButtons); s.setMinimumWidth(70); hc.addWidget(s); s.valueChanged.connect(self._dirty)
        f.addRow("Centro [mm]", hc)
        self.box = QtWidgets.QWidget(); self.fields = QtWidgets.QFormLayout(self.box); self.fields.setContentsMargins(0, 0, 0, 0); f.addRow(self.box)
        self.sp_v = _spin(100, 5, 1000, 0, 5); self.sp_v.setSuffix(" %"); self.sp_v.valueChanged.connect(self._dirty); f.addRow("Velocidad", self.sp_v)
        g = QtWidgets.QGroupBox("Método"); f = QtWidgets.QFormLayout(g); v.addWidget(g)
        self.cb_ik = QtWidgets.QComboBox()
        for k, (n, _) in K.SOLVERS.items():
            self.cb_ik.addItem(n, k)
        self.cb_law = QtWidgets.QComboBox()
        for k in C.ORDER:
            self.cb_law.addItem(C.LAWS[k].name, k)
        self.cb_law.setCurrentIndex(C.ORDER.index("ctc"))
        self.sp_load = _spin(0, 0, 1000, 2, 0.1); self.chk_known = QtWidgets.QCheckBox("El controlador conoce la carga"); self.chk_known.setChecked(True)
        self.sp_tol = _spin(1.0, 0.01, 100, 2, 0.1)
        f.addRow("Cinemática", self.cb_ik); f.addRow("Control", self.cb_law); f.addRow("Carga [kg]", self.sp_load); f.addRow(self.chk_known)
        f.addRow("Tolerancia [mm]", self.sp_tol)
        self.cb_ik.currentIndexChanged.connect(self._dirty); self.sp_load.valueChanged.connect(self._dirty)
        grid = QtWidgets.QGridLayout(); v.addLayout(grid)
        for i, (t, fn, tip, prim) in enumerate((
                ("Analizar rutina", self.analyze, "Alcance, par, velocidad y tiempo mínimo", False), ("Simular", self.simulate, "Ejecuta la rutina en la planta simulada", True),
                ("Recomendar método", self.compare, "El robot simula cada cinemática con cada ley de control y recomienda la mejor", False),
                ("Velocidad máxima", self.fastest, "La mayor velocidad que mantiene el error máximo dentro de la tolerancia", False))):
            b = QtWidgets.QPushButton(t, objectName="primary" if prim else ""); b.setToolTip(tip); b.clicked.connect(fn); grid.addWidget(b, i // 2, i % 2)
        self.lbl_res = wrap_label("Pulse «Analizar rutina» para empezar."); self.lbl_res.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
        v.addWidget(self.lbl_res); v.addStretch(1)
        self.cb_kind.currentIndexChanged.connect(self._rebuild_fields); self.cb_law.currentIndexChanged.connect(self._theory)
        return w

    def _player(self):
        h = QtWidgets.QHBoxLayout()
        self.bt_play = QtWidgets.QPushButton("▶ Reproducir"); self.bt_play.clicked.connect(self.toggle_play); self.bt_play.setEnabled(False)
        self.sl = QtWidgets.QSlider(QtCore.Qt.Horizontal); self.sl.valueChanged.connect(self._show_frame); self.sl.setEnabled(False)
        self.lbl_t = QtWidgets.QLabel("", objectName="muted"); self.lbl_t.setMinimumWidth(330)
        h.addWidget(self.bt_play); h.addWidget(self.sl, 1); h.addWidget(self.lbl_t)
        return h

    def _tabs(self):
        t = self.tabs = QtWidgets.QTabWidget()
        self.p_err, self.p_q, self.p_tau = plot("Error del TCP", ylabel="mm"), plot("Error articular (° o mm)", ylabel="q_r − q"), plot("Par de cada eje", ylabel="% del máximo")
        w = QtWidgets.QWidget(); h = QtWidgets.QHBoxLayout(w); h.setContentsMargins(0, 0, 0, 0)
        for p in (self.p_err, self.p_q, self.p_tau):
            h.addWidget(p)
        t.addTab(w, "Gráficas")
        self.tb_ax = table(["Eje", "Par usado", "Velocidad usada", "Margen al límite", "Par máximo", "Velocidad máxima"], 0); t.addTab(self.tb_ax, "Ejes")
        self.tb_cmp = table(["Controlador", "RMS [mm]", "Máx [mm]", "Giro máx [°]", "Energía [J]", "Vibración [%]", "Cómputo [µs]", "Estado"], 7); t.addTab(self.tb_cmp, "Comparativa")
        w = QtWidgets.QWidget(); v = QtWidgets.QVBoxLayout(w)
        self.lbl_th = wrap_label(); self.lbl_th.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse); v.addWidget(self.lbl_th)
        self.gbox = QtWidgets.QWidget(); self.gform = QtWidgets.QFormLayout(self.gbox); v.addWidget(self.gbox); v.addStretch(1); t.addTab(w, "Teoría y ganancias")
        w = QtWidgets.QWidget(); self.jog = QtWidgets.QFormLayout(w)
        sa = QtWidgets.QScrollArea(); sa.setWidgetResizable(True); sa.setWidget(w); t.addTab(sa, "Mover ejes")
        b = QtWidgets.QPushButton("Exportar CSV…"); b.clicked.connect(self.export_csv); t.setCornerWidget(b)
        return t

    # -------------------------------------------------------- robot y rutina
    def set_robot(self, path):
        self.stop_play()
        self.rb = rb = library.load(path)
        self.lbl_name.setText(rb.nombre); self.lbl_desc.setText(f"{rb.familia}. {rb.descripcion}\n{rb.fuente}")
        for s, x in zip(self.cen, rb.centro):
            s.blockSignals(True); s.setValue(x * 1e3); s.blockSignals(False)
        self.sp_load.setMaximum(max(rb.carga_max * 2, 0.1)); self.sp_load.setValue(0)
        self.sp_load.setToolTip(f"Carga de diseño: {rb.carga_max:.3g} kg")
        i = self.cb_ik.findData("analitica"); self.cb_ik.model().item(i).setEnabled(bool(rb.analitica))
        self.cb_ik.setCurrentIndex(i if rb.analitica else self.cb_ik.findData("numerica"))
        self.sp_v.setValue(100); self.view.set_robot(rb)
        while self.jog.rowCount():
            self.jog.removeRow(0)
        self.jogs = []
        for k, m in enumerate(rb.motors):
            u = 180 / np.pi if m.tipo == "R" else 1e3
            s = _spin(rb.home[k] * u, m.q_min * u, m.q_max * u, 1, 5 if m.tipo == "R" else 10); s.setSuffix(" °" if m.tipo == "R" else " mm")
            s.valueChanged.connect(self._jog); self.jogs.append((s, u)); self.jog.addRow(m.nombre, s)
        self.lbl_jog = QtWidgets.QLabel(objectName="muted"); self.jog.addRow("TCP", self.lbl_jog)
        self.tb_cmp.setRowCount(0); self._rebuild_fields(); self._theory(); self._jog()

    def _jog(self):
        q = np.array([s.value() / u for s, u in self.jogs]); self.stop_play(); self.view.set_q(q)
        p, _ = self.rb.fk(q)
        self.lbl_jog.setText("[{:.1f}, {:.1f}, {:.1f}] mm    κ(J) = {:.1f}".format(*(p * 1e3), K.manipulability(self.rb, q)))

    def _rebuild_fields(self):
        while self.fields.rowCount():
            self.fields.removeRow(0)
        kind = self.cb_kind.currentData(); self.edits = {}
        self.view.set_tool(robot_shapes.TOOL_FOR.get(kind))
        self.ed_pts = None
        if kind == "puntos":
            self.ed_pts = QtWidgets.QPlainTextEdit(); self.ed_pts.setMinimumHeight(110)
            c, d = self.rb.centro * 1e3, 100 * np.clip(np.linalg.norm(self.rb.centro[:2]) / 0.4, 0.5, 6)
            self.ed_pts.setPlainText("\n".join(f"{x:.0f}; {y:.0f}; {z:.0f}; {t}" for x, y, z, t in
                                               ((c[0], c[1] - d, c[2], 0), (c[0], c[1], c[2] + d / 2, 1), (c[0], c[1] + d, c[2], 1), (c[0], c[1] - d, c[2], 1.5))))
            self.ed_pts.textChanged.connect(self._dirty)
            self.fields.addRow(wrap_label("Una línea por punto: x; y; z; t   (mm, y segundos del tramo que llega al punto)", "muted")); self.fields.addRow(self.ed_pts)
        else:
            dfl = RT.defaults(self.rb, kind)
            for f, lbl, unit, _v, lo, hi in RT.FIELDS[kind][1]:
                k = 1e3 if unit in RT.SCALED else 1.0
                if f == "inclinacion_deg" and self.rb.tarea != "6d" or f == "giro_deg" and self.rb.tarea == "xyz":
                    continue
                s = _spin(dfl[f] * k, lo, hi, 0 if unit == "" else (2 if unit == "s" else 1)); s.valueChanged.connect(self._dirty)
                self.fields.addRow(f"{lbl} [{unit}]" if unit else lbl, s); self.edits[f] = (s, k)
        for s in self.cen:
            s.setEnabled(kind != "puntos")
        self._dirty()

    def _dirty(self, *_):
        """Cambió la rutina: el análisis y la simulación anteriores ya no valen."""
        self.stop_play(); self.plan_ = self.log_ = None; self.bt_play.setEnabled(False); self.sl.setEnabled(False)
        self.view.set_trace(None)
        try:
            self.view.set_path(self.task().p)
        except Exception:
            self.view.set_path(None)

    def task(self):
        kind = self.cb_kind.currentData(); pts = None
        if kind == "puntos":
            pts = []
            for i, ln in enumerate(x for x in self.ed_pts.toPlainText().splitlines() if x.strip()):
                try:
                    a = [float(x.strip().replace(",", ".")) for x in ln.split(";")]
                    pts.append(dict(x=a[0] / 1e3, y=a[1] / 1e3, z=a[2] / 1e3, t=a[3] if len(a) > 3 else 1.0))
                except (ValueError, IndexError):
                    raise ValueError(f"Punto {i + 1}: escriba x; y; z; t") from None
        return RT.build(self.rb, kind, [s.value() / 1e3 for s in self.cen], self.sp_v.value() / 100, pts, **{f: s.value() / k for f, (s, k) in self.edits.items()})

    def _theory(self):
        key = self.cb_law.currentData(); L = C.LAWS[key]
        self.lbl_th.setText(f"<b>{L.name}.</b> {L.description}<br><br><code>{L.theory.replace(chr(10), '<br>')}</code><br><br>"
                            "Las ganancias se multiplican por la inercia, así que sirven para robots de cualquier tamaño. El modelo del controlador es el "
                            "nominal; la planta simulada tiene 10 % más de masa y 30 % más de fricción.")
        while self.gform.rowCount():
            self.gform.removeRow(0)
        self.spins = {}
        for k, lbl, lo, hi, dec in C.GAIN_FIELDS[key]:
            s = _spin(self.gains.get(k, C.DEFAULTS[k]), lo, hi, dec); s.valueChanged.connect(lambda v, k=k: self.gains.__setitem__(k, v))
            self.gform.addRow(lbl, s); self.spins[k] = s
        b = QtWidgets.QPushButton("Valores de fábrica"); b.clicked.connect(lambda: (self.gains.clear(), self._theory())); self.gform.addRow(b)

    # -------------------------------------------------------- acciones
    def _err(self, title, e):
        self.lbl_res.setText(f"<b style='color:{style.BAD}'>{title}.</b> {e}"); self.main.log(f"{title}: {e}")

    def _kw(self):
        return dict(gains=dict(self.gains), carga=self.sp_load.value(), carga_conocida=self.chk_known.isChecked())

    def analyze(self):
        try:
            with self.main.busy_cursor:
                t = self.task(); pay = self.rb.with_payload(self.sp_load.value()); pl = S.plan(pay, t, self.cb_ik.currentData())
        except (ValueError, K.IKError) as e:
            self._err("La rutina no es posible", e); return None
        rq = S.requirements(pay, pl); k, why, ax = S.max_speed(pay, pl)
        self.plan_ = pl
        self.tb_ax.setRowCount(self.rb.n)
        for i, m in enumerate(self.rb.motors):
            r = m.tipo == "R"; u = 180 / np.pi if r else 1e3
            for j, (tx, bad) in enumerate(((m.nombre, 0), (f"{rq['par'][i] * 100:.0f} %", rq["par"][i] > 1), (f"{rq['vel'][i] * 100:.0f} %", rq["vel"][i] > 1),
                                           (f"{rq['margen'][i] * u:.1f} {'°' if r else 'mm'}", 0), (f"{m.tau_max:.4g} {'N·m' if r else 'N'}", 0), (f"{m.v_max * u:.4g} {'°/s' if r else 'mm/s'}", 0))):
                self.tb_ax.setItem(i, j, item(tx, j > 0, style.BAD if bad else None))
        over = max(rq["par"].max(), rq["vel"].max()) > 1
        head = (f"<b style='color:{style.BAD}'>La rutina exige más de lo que dan los motores.</b> Baje la velocidad a {k * self.sp_v.value():.0f} % o menos."
                if over else "<b>La rutina es posible.</b>")
        self.lbl_res.setText(f"{head}<br>Duración {t.duration:.2f} s, recorrido {np.linalg.norm(np.diff(t.p, axis=0), axis=1).sum() * 1e3:.0f} mm.<br>"
                             f"Uso máximo: par {rq['par'].max() * 100:.0f} %, velocidad {rq['vel'].max() * 100:.0f} %.<br>"
                             f"Con un margen del 10 % los motores permiten {t.duration / k:.2f} s ({k * self.sp_v.value():.0f} %); limita "
                             f"{'el par' if why == 'par' else 'la velocidad'} de «{self.rb.motors[ax].nombre}».<br>Cinemática: {pl.ik_us:.0f} µs por punto.")
        self.view.set_path(t.p); self.view.set_q(pl.q[0]); self.tabs.setCurrentWidget(self.tb_ax)
        return pl

    def _need(self):
        if self.main.busy:
            QtWidgets.QMessageBox.information(self, "Ocupado", "Espere a que termine la tarea en curso."); return None
        return self.plan_ if self.plan_ is not None else self.analyze()

    def _run(self, fn, done, label):
        from .workers import Worker
        rb, pl = self.rb, self.plan_
        self.setEnabled(False)

        def end(cb):
            def f(x):
                self.setEnabled(True); cb(x)
            return f
        ok = self.main._start(Worker(lambda wk: fn(wk, rb, pl)), end(done), label, end(lambda m: self._err("No se completó", m)))
        if not ok:
            self.setEnabled(True)

    def simulate(self):
        if self._need() is None:
            return
        law, kw = self.cb_law.currentData(), self._kw()

        def done(res):
            m, lg = res
            ok = m["max_mm"] <= self.sp_tol.value()
            self.lbl_res.setText(f"<b>{C.LAWS[law].name}</b> en simulación: error RMS {m['rms_mm']:.2f} mm, máximo {m['max_mm']:.2f} mm "
                                 f"(<b style='color:{style.OK if ok else style.BAD}'>{'dentro' if ok else 'fuera'} de la tolerancia</b>).<br>"
                                 + (f"Error de orientación máximo {m['ang_deg']:.2f}°.<br>" if self.rb.tarea != "xyz" else "")
                                 + f"Energía {m['energia_J']:.0f} J, par pico {m['par_pico'] * 100:.0f} %, "
                                   f"saturación {m['saturacion'] * 100:.1f} % del tiempo, cómputo {m['ctrl_us']:.0f} µs por ciclo.")
            self.show_log(lg); self.tabs.setCurrentIndex(0); self.toggle_play()
            self.main.log(f"{self.rb.nombre} · {self.cb_kind.currentText()} · {C.LAWS[law].name}: RMS {m['rms_mm']:.2f} mm, máx {m['max_mm']:.2f} mm (simulado)")
        self._run(lambda wk, rb, pl: S.simulate(rb, pl, law, stop=wk.stop_event, progress=lambda f: wk.progress.emit(f, "Simulando"), **kw), done, "Simulando")

    def compare(self):
        """El robot recomienda su método: prueba cada cinemática con cada ley y explica la elección."""
        if self._need() is None:
            return
        kw, tol = self._kw(), self.sp_tol.value()

        def done(r):
            rk, b = r["ranking"], r["mejor"]
            malas = [k for k in C.ORDER if k in r["fallos"]]
            self.tb_cmp.setRowCount(len(rk) + len(malas))
            for i, m in enumerate(rk):
                v = [f"{C.LAWS[m['ley']].name} · {K.SOLVERS[m['cinematica']][0]}"] + [fmt(m[x], d) for x, d in (("rms_mm", 3), ("max_mm", 3), ("ang_deg", 2), ("energia_J", 0),
                     ("vibracion", 2), ("computo_us", 0))] + ["Recomendado" if i == 0 and m["cumple"] else ("Cumple" if m["cumple"] else "Fuera de tolerancia")]
                for j, tx in enumerate(v):
                    self.tb_cmp.setItem(i, j, item(tx, 0 < j < 7))
            for i, k in enumerate(malas, len(rk)):
                for j, tx in enumerate([C.LAWS[k].name] + ["–"] * 6 + [r["fallos"][k]]):
                    self.tb_cmp.setItem(i, j, item(tx, 0 < j < 7))
            self.tb_cmp.resizeColumnToContents(0); self.tabs.setCurrentWidget(self.tb_cmp)
            n = f"{K.SOLVERS[b['cinematica']][0]} + {C.LAWS[b['ley']].name}"; why = "<br>".join("• " + x for x in r["razones"])
            if b["cumple"]:
                for cb, k in ((self.cb_law, b["ley"]), (self.cb_ik, b["cinematica"])):
                    cb.blockSignals(True); cb.setCurrentIndex(cb.findData(k)); cb.blockSignals(False)
                self._theory()
                self.lbl_res.setText(f"<b>Recomendado: {n}</b>, con error máximo {b['max_mm']:.2f} mm.<br>{why}")
            else:
                self.lbl_res.setText(f"<b style='color:{style.BAD}'>Ninguno cumple {tol:.2f} mm.</b> El mejor es {n}, con {b['max_mm']:.2f} mm. Baje la velocidad o use «Velocidad máxima».<br>{why}")
            self.show_log(r["log"])
        self._run(lambda wk, rb, pl: recommend.recommend(rb, pl.task, tol_mm=tol, stop=wk.stop_event, progress=lambda f: wk.progress.emit(f, "Comparando"), **kw), done, "Comparando")

    def fastest(self):
        if self._need() is None:
            return
        law, kw, tol, ik, pct, dur = self.cb_law.currentData(), self._kw(), self.sp_tol.value(), self.cb_ik.currentData(), self.sp_v.value(), self.plan_.task.duration

        def done(r):
            if r is None:
                self._err("No hay velocidad que cumpla", f"{C.LAWS[law].name} no mantiene {tol:.2f} mm ni muy despacio"); return
            k, T, m = r
            self.sp_v.setValue(max(5, np.floor(pct * k)))
            self.lbl_res.setText(f"<b>{C.LAWS[law].name}</b> mantiene {tol:.2f} mm hasta el <b>{pct * k:.0f} %</b>: {T:.2f} s por rutina (antes {dur:.2f} s), "
                                 f"{3600 / T:.0f} rutinas por hora.<br>Error máximo {m['max_mm']:.2f} mm, energía {m['energia_J']:.0f} J. La velocidad quedó en ese valor.")
        self._run(lambda wk, rb, pl: S.fastest(rb, pl.task, law, tol, ik, stop=wk.stop_event, progress=lambda f: wk.progress.emit(f, "Buscando la velocidad máxima"), **kw),
                  done, "Velocidad máxima")

    # -------------------------------------------------------- resultados
    def show_log(self, lg):
        self.log_ = lg; t = lg["t"]
        for p in (self.p_err, self.p_q, self.p_tau):
            p.clear(); legend(p)
        self.p_err.plot(t, lg["err_mm"], pen=pg.mkPen(style.SERIES[0], width=2), name="error")
        self.p_err.addLine(y=self.sp_tol.value(), pen=pg.mkPen(style.WARN, style=QtCore.Qt.DashLine))
        for i, m in enumerate(self.rb.motors):
            u = 180 / np.pi if m.tipo == "R" else 1e3; c = pg.mkPen(COLORS[i % 6], width=1.6)
            self.p_q.plot(t, (lg["q_ref"][:, i] - lg["q"][:, i]) * u, pen=c, name=m.nombre)
            self.p_tau.plot(t, lg["tau"][:, i] / m.tau_max * 100, pen=c, name=m.nombre)
        self.view.set_path(lg["p_ref"])
        self.sl.blockSignals(True); self.sl.setMaximum(len(t) - 1); self.sl.setValue(0); self.sl.blockSignals(False)
        self.sl.setEnabled(True); self.bt_play.setEnabled(True); self._show_frame(0)

    def _show_frame(self, k):
        lg = self.log_
        if lg is None:
            return
        self.view.set_q(lg["q"][k]); self.view.set_trace(lg["p"][:k + 1:5] if k > 10 else None)
        self.lbl_t.setText("t = {:.2f} s   TCP = [{:.1f}, {:.1f}, {:.1f}] mm   error {:.2f} mm".format(lg["t"][k], *(lg["p"][k] * 1e3), lg["err_mm"][k]))

    def toggle_play(self):
        if self.timer.isActive():
            self.stop_play(); return
        if self.log_ is None:
            return
        if self.sl.value() >= self.sl.maximum():
            self.sl.setValue(0)
        self._clock = QtCore.QElapsedTimer(); self._clock.start(); self._k0 = self.sl.value()
        self.timer.start(); self.bt_play.setText("❚❚ Pausa")

    def stop_play(self):
        if hasattr(self, "timer"):
            self.timer.stop(); self.bt_play.setText("▶ Reproducir")

    def _tick(self):
        k = self._k0 + int(self._clock.elapsed() / 1000 / self.rb.dt)
        self.sl.setValue(min(k, self.sl.maximum()))
        if k >= self.sl.maximum():
            self.stop_play()

    def apply_theme(self):
        self.view.apply_theme()

    # -------------------------------------------------------- archivos
    def edit_robot(self):
        d = RobotEditor(self.rb, self)
        if d.exec() == QtWidgets.QDialog.Accepted and d.saved:
            self.main.log(f"Robot guardado en {d.saved}"); self.main.reload_robots(d.saved)

    def export_urdf(self):
        p, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Exportar URDF", self.rb.key + ".urdf", "URDF (*.urdf)")
        if p:
            urdf.write_urdf(self.rb, p); self.main.log(f"URDF guardado en {p}")

    def export_csv(self):
        lg = self.log_
        if lg is None:
            QtWidgets.QMessageBox.information(self, "Exportar", "Primero simule una rutina."); return
        p, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Exportar simulación", f"{self.rb.key}_{self.cb_kind.currentData()}.csv", "CSV (*.csv)")
        if p:
            write_csv(p, self.rb, lg); self.main.log(f"Simulación guardada en {p}")


def write_csv(path, rb, lg):
    names = [m.nombre for m in rb.motors]
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["t [s]", "x_ref [m]", "y_ref [m]", "z_ref [m]", "x [m]", "y [m]", "z [m]", "error [mm]", "error giro [°]"]
                   + [f"q_ref {n}" for n in names] + [f"q {n}" for n in names] + [f"par {n}" for n in names])
        for row in np.column_stack([lg["t"], lg["p_ref"], lg["p"], lg["err_mm"], lg["ang_deg"], lg["q_ref"], lg["q"], lg["tau"]]):
            w.writerow([f"{x:.6g}".replace(".", ",") for x in row])
