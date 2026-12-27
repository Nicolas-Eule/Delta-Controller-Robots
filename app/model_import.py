# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Modelos 3D propios: robot (cotas clave + mallas) y herramientas.

Formato recomendado: STL binario (o OBJ). El STEP necesita OpenCascade para
triangularse, es lento y pesado; desde Inventor / SolidWorks / Fusion se
exporta a STL en segundos («Guardar como > STL», unidades mm).
"""
from __future__ import annotations

import os
import re

import numpy as np
from PySide6 import QtCore, QtWidgets

from delta_core import design as D
from delta_core import meshio
from delta_core import tools as T

MODELS_DIR = os.path.join(T.USER_DIR, "modelos")
UNITS = {"mm": 1e-3, "cm": 1e-2, "m": 1.0, "pulg": 0.0254}
FORMAT_NOTE = ("Formatos: <b>STL</b> (recomendado) u <b>OBJ</b>. GLB, 3MF, PLY y STEP solo con <i>trimesh</i> instalado; "
               "el STEP es pesado de procesar (requiere OpenCascade), mejor expórtelo a STL desde el CAD.")


def _spin(val, lo=-5000.0, hi=5000.0, dec=2, suf=" mm"):
    s = QtWidgets.QDoubleSpinBox(); s.setRange(lo, hi); s.setDecimals(dec); s.setValue(val); s.setSuffix(suf)
    return s


class _MeshOpts(QtWidgets.QWidget):
    """Unidades, eje vertical y origen del archivo."""

    def __init__(self, origin_hint):
        super().__init__()
        f = QtWidgets.QHBoxLayout(self); f.setContentsMargins(0, 0, 0, 0)
        self.units = QtWidgets.QComboBox(); self.units.addItems(list(UNITS))
        self.up = QtWidgets.QComboBox(); self.up.addItems(["Z", "Y"])
        self.org = [_spin(0.0, -1e5, 1e5, 2, "") for _ in range(3)]
        for w in (QtWidgets.QLabel("Unidades"), self.units, QtWidgets.QLabel("Eje vertical"), self.up,
                  QtWidgets.QLabel(f"Origen ({origin_hint}) X/Y/Z"), *self.org):
            f.addWidget(w)

    def frame(self, V):
        return meshio.to_robot_frame(V, UNITS[self.units.currentText()], self.up.currentText(), [s.value() for s in self.org])


# =================================================================== robot
class RobotModelDialog(QtWidgets.QDialog):
    FIELDS = [  # clave, etiqueta, ayuda
        ("lado_sup", "Lado del triángulo superior (entre actuadores)", "soporte superior de los motores"),
        ("lado_inf", "Lado del triángulo inferior", "une los eslabones inferiores en la plataforma"),
        ("L1", "Eslabón superior", "eje del motor → rótula superior"),
        ("L2", "Eslabón inferior", "rótula superior → rótula inferior"),
        ("h_brida", "Centro del triángulo inferior → brida", "hasta la cara donde el robot hace contacto"),
        ("ancho", "Ancho del paralelogramo", "separación entre las dos barras del eslabón inferior"),
    ]

    def __init__(self, mw):
        super().__init__(mw)
        self.mw, m = mw, mw.m
        self.setWindowTitle("Modelo del robot · Delta Controller Robots"); self.resize(1150, 800)
        v = QtWidgets.QVBoxLayout(self)
        top = QtWidgets.QHBoxLayout(); v.addLayout(top, 1)
        holder = QtWidgets.QWidget(); left = QtWidgets.QVBoxLayout(holder); left.setContentsMargins(0, 0, 0, 0)
        sa = QtWidgets.QScrollArea(); sa.setWidgetResizable(True); sa.setWidget(holder); sa.setFrameShape(QtWidgets.QFrame.NoFrame)
        sa.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff); top.addWidget(sa, 3)
        gb = QtWidgets.QGroupBox("Cotas clave de la estructura (modelo alámbrico)"); f = QtWidgets.QFormLayout(gb)
        self.conv = QtWidgets.QComboBox()
        self.conv.addItem("Triángulo cuyos lados contienen los ejes (R = lado / 2√3)", "ejes")
        self.conv.addItem("Triángulo que une los centros de los actuadores (R = lado / √3)", "puntos")
        self.conv.currentIndexChanged.connect(self._conv_changed)
        f.addRow("Convención del lado", self.conv)
        cur = dict(lado_sup=D.side(m.R) * 1e3, lado_inf=D.side(m.r) * 1e3, L1=m.L1 * 1e3, L2=m.L2 * 1e3,
                   h_brida=m.h_brida * 1e3, ancho=m.raw["geometria"].get("ancho_paralelogramo", 0.072) * 1e3)
        self.cur = cur
        self.sp = {}
        for k, lbl, tip in self.FIELDS:
            s = _spin(cur[k], 0, 5000); s.setToolTip(tip); s.valueChanged.connect(self._derived)
            self.sp[k] = s; f.addRow(lbl, s)
        self.sp_phi = _spin(float(np.degrees(m.phi[0])) % 360, 0, 360, 1, " °")
        self.sp_cad = _spin(float(np.degrees(m.theta_cad)), -90, 180, 1, " °")
        f.addRow("Dirección del brazo 1 (φ₁, los otros a +120°)", self.sp_phi)
        f.addRow("Ángulo de los brazos en la pose del CAD", self.sp_cad)
        lim = m.raw["limites"]
        self.sp_lim = dict(q_min_deg=_spin(lim["q_min_deg"], -180, 180, 1, " °"), q_max_deg=_spin(lim["q_max_deg"], -180, 180, 1, " °"),
                           rotula_max_deg=_spin(lim["rotula_max_deg"], 0, 90, 1, " °"),
                           z_min=_spin(lim["z_min"] * 1e3, -3000, 0), z_max=_spin(lim["z_max"] * 1e3, -3000, 0))
        for k, lbl in (("q_min_deg", "Ángulo mínimo del brazo"), ("q_max_deg", "Ángulo máximo del brazo"),
                       ("rotula_max_deg", "Inclinación máx. de las rótulas"), ("z_min", "z mínimo de la plataforma"),
                       ("z_max", "z máximo de la plataforma")):
            f.addRow(lbl, self.sp_lim[k])
        self.lbl_der = QtWidgets.QLabel(objectName="muted", wordWrap=True); f.addRow(self.lbl_der)
        left.addWidget(gb)
        gm = QtWidgets.QGroupBox("Mallas 3D (opcional, en la pose de ensamble del CAD)"); vm = QtWidgets.QVBoxLayout(gm)
        vm.addWidget(QtWidgets.QLabel(FORMAT_NOTE + " Exporte cada pieza (o grupo) por separado con las coordenadas del "
                                      "ensamble y asígnele su papel: el brazo y la barra se asignan solos al brazo más cercano.",
                                      wordWrap=True, objectName="muted"))
        self.tb = QtWidgets.QTableWidget(0, 3); self.tb.setHorizontalHeaderLabels(["Archivo", "Papel", "Caras"])
        self.tb.horizontalHeader().setSectionResizeMode(0, QtWidgets.QHeaderView.Stretch); self.tb.setMinimumHeight(120)
        vm.addWidget(self.tb)
        hb = QtWidgets.QHBoxLayout()
        ba = QtWidgets.QPushButton("Añadir archivos…"); ba.clicked.connect(self.add_files)
        br = QtWidgets.QPushButton("Quitar"); br.clicked.connect(lambda: self.tb.removeRow(self.tb.currentRow()))
        hb.addWidget(ba); hb.addWidget(br); hb.addStretch(1); vm.addLayout(hb)
        self.opts = _MeshOpts("centro del plano de los ejes de los motores"); vm.addWidget(self.opts)
        left.addWidget(gm)
        self.meshes = []   # (path, V, F)
        # vista previa
        self.preview = None
        try:
            import pyqtgraph.opengl as gl
            self.gl = gl; self.preview = gl.GLViewWidget(); self.preview.setMinimumWidth(300)
            self.preview.setCameraPosition(distance=1.4, elevation=20, azimuth=-55)
            top.addWidget(self.preview, 2)
        except Exception:
            pass
        bb = QtWidgets.QHBoxLayout()
        self.ed_name = QtWidgets.QLineEdit("mi_delta"); self.ed_name.setMaximumWidth(180)
        b_prev = QtWidgets.QPushButton("Vista previa"); b_prev.clicked.connect(self.update_preview)
        b_fac = QtWidgets.QPushButton("Volver al modelo de fábrica"); b_fac.clicked.connect(self.factory)
        b_ok = QtWidgets.QPushButton("Guardar y aplicar", objectName="primary"); b_ok.clicked.connect(self.save)
        b_x = QtWidgets.QPushButton("Cancelar"); b_x.clicked.connect(self.reject)
        for w in (QtWidgets.QLabel("Nombre del modelo"), self.ed_name, b_prev):
            bb.addWidget(w)
        bb.addStretch(1)
        for w in (b_fac, b_ok, b_x):
            bb.addWidget(w)
        v.addLayout(bb)
        self._last_conv = "ejes"
        self._derived(); self.update_preview()

    def values(self):
        d = {k: s.value() for k, s in self.sp.items()}
        d.update(convencion=self.conv.currentData(), phi0=self.sp_phi.value(), theta_cad=self.sp_cad.value(),
                 **{k: s.value() for k, s in self.sp_lim.items()})
        return d

    def _conv_changed(self):
        new = self.conv.currentData()
        for k in ("lado_sup", "lado_inf"):              # misma geometría, otra forma de medir el lado
            s = self.sp[k]; s.blockSignals(True)
            s.setValue(D.side(D.radius(s.value(), self._last_conv), new)); s.blockSignals(False)
        self._last_conv = new; self._derived()

    def model(self):
        g, lim = D.geometry_values(self.values())
        import math
        return self.mw.m.copy(R=g["R"], r=g["r"], L1=g["L1"], L2=g["L2"], h_brida=g["h_brida"],
                              phi=np.radians(g["phi_deg"]), theta_cad=math.radians(g["theta_cad_deg"]),
                              q_min=math.radians(lim["q_min_deg"]), q_max=math.radians(lim["q_max_deg"]),
                              rotula_max=math.radians(lim["rotula_max_deg"]), z_min=lim["z_min"], z_max=lim["z_max"])

    def _derived(self):
        from delta_core.kinematics.analytic import fk_closed
        m = self.model()
        p = fk_closed(m, m.home_q)
        txt = f"R = {m.R * 1e3:.2f} mm · r = {m.r * 1e3:.2f} mm (centro → eje).  "
        txt += (f"Plataforma en la pose del CAD: z = {p[2] * 1e3:.1f} mm; brida en z = {(p[2] - m.h_brida) * 1e3:.1f} mm."
                if p is not None else "<span style='color:#c0392b'>Sin solución de FK en la pose del CAD: revise las cotas.</span>")
        if m.L2 <= abs(m.R - m.r) + 1e-6:
            txt += " <span style='color:#c0392b'>El eslabón inferior es demasiado corto.</span>"
        self.lbl_der.setText(txt)

    def add_files(self):
        paths, _ = QtWidgets.QFileDialog.getOpenFileNames(self, "Mallas del robot", "", meshio.FILTER)
        busy = QtWidgets.QApplication.instance().busy_cursor
        for p in paths:
            with busy:
                try:
                    V, F = meshio.load(p)
                except Exception as e:  # noqa: BLE001
                    QtWidgets.QMessageBox.warning(self, "No se pudo leer", f"{os.path.basename(p)}: {e}"); continue
            r = self.tb.rowCount(); self.tb.insertRow(r)
            self.tb.setItem(r, 0, QtWidgets.QTableWidgetItem(os.path.basename(p)))
            cb = QtWidgets.QComboBox(); cb.addItems(meshio.ROLES)
            low = os.path.basename(p).lower()
            for role, keys in (("brazo", ("superior", "brazo", "upper")), ("barra", ("inferior", "barra", "lower", "antebrazo")),
                               ("plataforma", ("plataforma", "efector", "platform"))):
                if any(k in low for k in keys):
                    cb.setCurrentText(role)
            self.tb.setCellWidget(r, 1, cb); self.tb.setItem(r, 2, QtWidgets.QTableWidgetItem(str(len(F))))
            self.meshes.append((p, V, F))
        self.update_preview()

    def _parts(self):
        out = []
        names = [self.tb.item(r, 0).text() for r in range(self.tb.rowCount())]
        for p, V, F in self.meshes:
            if os.path.basename(p) not in names:
                continue
            r = names.index(os.path.basename(p))
            Vm, Fm = meshio.simplify(self.opts.frame(V), F)
            out.append((Vm, Fm, self.tb.cellWidget(r, 1).currentText(), None))
        return out

    def update_preview(self):
        if self.preview is None:
            return
        from app.view3d import skeleton
        gl = self.gl
        for it in list(self.preview.items):
            self.preview.removeItem(it)
        g = gl.GLGridItem(); g.setSize(0.6, 0.6); g.setSpacing(0.05, 0.05); g.translate(0, 0, -0.6); self.preview.addItem(g)
        m = self.model()
        lines, _p = skeleton(m, m.home_q)
        for L in lines or []:
            self.preview.addItem(gl.GLLinePlotItem(pos=L, color=(0.1, 0.45, 0.85, 1), width=3, antialias=True))
        for V, F, role, _c in self._parts():
            c = meshio.COLORS[role]
            self.preview.addItem(gl.GLMeshItem(meshdata=gl.MeshData(vertexes=V, faces=F), color=(c[0], c[1], c[2], 0.6),
                                               shader="shaded", glOptions="translucent", smooth=False))

    def factory(self):
        if QtWidgets.QMessageBox.question(self, "Modelo de fábrica", "¿Volver al Delta de fábrica (config/delta.toml)?") \
                == QtWidgets.QMessageBox.Yes:
            self.accept(); self.mw.apply_config(None)

    def save(self):
        name = re.sub(r"[^\w\-]+", "_", self.ed_name.text().strip()) or "mi_delta"
        folder = os.path.join(MODELS_DIR, name); os.makedirs(folder, exist_ok=True)
        d = self.values()
        g, lim = D.geometry_values(d)
        same = all(abs(d[k] - self.cur[k]) < 0.01 for k in ("lado_sup", "lado_inf", "L1", "L2")) and \
            abs(self.sp_cad.value() - np.degrees(self.mw.m.theta_cad)) < 0.01
        parts = self._parts()
        busy = QtWidgets.QApplication.instance().busy_cursor
        with busy:
            if parts:
                names = meshio.build_robot_npz(parts, self.model(), d["theta_cad"], os.path.join(folder, "robot_mallas.npz"))
                m3d = dict(mallas="robot_mallas.npz", estructura="")
                self.mw.log("Mallas del modelo: " + ", ".join(names))
            elif same:          # misma geometría: se conservan las mallas que ya tenía
                m3d = dict(mallas=self.mw.m.asset("mallas", os.path.join(os.path.dirname(D.__file__), "..", "assets", "robot_mallas.npz")) or "",
                           estructura=self.mw.m.asset("estructura", os.path.join(os.path.dirname(D.__file__), "..", "assets",
                                                                                   "estructura_estatica.npz")) or "")
                m3d = {k: os.path.abspath(v) if v else "" for k, v in m3d.items()}
            else:               # geometría nueva sin mallas: solo modelo alámbrico
                m3d = dict(mallas="", estructura="")
            out = D.write_config(self.mw.m.path, os.path.join(folder, "robot.toml"), g, lim, m3d)
        self.accept()
        self.mw.apply_config(out)


# =================================================================== herramienta
class ToolModelDialog(QtWidgets.QDialog):
    TYPES = [("ventosa", "Ventosa (solo altura)"), ("pinza", "Pinza fija (altura + apertura)"),
             ("muneca_2gdl", "Muñeca 2 GDL"), ("brazo_3gdl", "Brazo 3 GDL"), ("brida", "Otra herramienta fija (solo altura)")]

    def __init__(self, mw):
        super().__init__(mw)
        self.mw = mw
        self.setWindowTitle("Modelo de herramienta · Delta Controller Robots"); self.resize(620, 640)
        v = QtWidgets.QVBoxLayout(self)
        gl_ = QtWidgets.QGroupBox("Herramientas propias"); hl = QtWidgets.QHBoxLayout(gl_)
        self.lst = QtWidgets.QListWidget(); self.lst.setMaximumHeight(90); hl.addWidget(self.lst, 1)
        bd = QtWidgets.QPushButton("Eliminar"); bd.clicked.connect(self.delete); hl.addWidget(bd)
        self.lst.currentRowChanged.connect(self.load_tool)
        v.addWidget(gl_)
        gb = QtWidgets.QGroupBox("Nueva / editar"); self.f = f = QtWidgets.QFormLayout(gb)
        self.ed_name = QtWidgets.QLineEdit("Mi herramienta"); f.addRow("Nombre", self.ed_name)
        self.cb_type = QtWidgets.QComboBox()
        for k, lbl in self.TYPES:
            self.cb_type.addItem(lbl, k)
        self.cb_type.currentIndexChanged.connect(self._type_changed); f.addRow("Tipo", self.cb_type)
        self.sp_mass = _spin(50, 0, 5000, 0, " g"); f.addRow("Masa", self.sp_mass)
        self.dim = dict(
            h_cuerpo=("Altura del cuerpo (brida → base del elemento)", _spin(30, 0, 1000)),
            h=("Altura total (brida → punto de trabajo, TCP)", _spin(45, 0, 1000)),
            d0=("Brida → primer eje (giro / hombro)", _spin(25, 0, 1000)),
            L1=("Eje hombro / flexión → siguiente eje o extremo", _spin(60, 0, 1000)),
            L2=("Eje codo → extremo", _spin(50, 0, 1000)))
        for k, (lbl, s) in self.dim.items():
            f.addRow(lbl, s)
        self.chk_grip = QtWidgets.QCheckBox("El mecanismo tiene una pinza de apertura y cierre al final")
        self.chk_grip.toggled.connect(self._type_changed); f.addRow(self.chk_grip)
        self.grip = dict(L_pinza=("Último GDL → punta de la pinza (TCP)", _spin(40, 0, 1000)),
                         apertura_abierta=("Apertura de la pinza abierta", _spin(40, 0, 500)),
                         apertura_cerrada=("Apertura de la pinza cerrada", _spin(0, 0, 500)))
        for k, (lbl, s) in self.grip.items():
            f.addRow(lbl, s)
        v.addWidget(gb)
        gm = QtWidgets.QGroupBox("Malla 3D (opcional)"); vm = QtWidgets.QVBoxLayout(gm)
        vm.addWidget(QtWidgets.QLabel(FORMAT_NOTE + " La malla se dibuja unida a la brida (cuerpo fijo de la herramienta); "
                                      "las articulaciones se dibujan con el modelo alámbrico.", wordWrap=True, objectName="muted"))
        hb = QtWidgets.QHBoxLayout(); self.ed_mesh = QtWidgets.QLineEdit(); self.ed_mesh.setPlaceholderText("sin malla")
        b = QtWidgets.QPushButton("Elegir…"); b.clicked.connect(self.pick_mesh)
        hb.addWidget(self.ed_mesh, 1); hb.addWidget(b); vm.addLayout(hb)
        self.opts = _MeshOpts("centro de la cara de montaje"); vm.addWidget(self.opts)
        v.addWidget(gm)
        bb = QtWidgets.QDialogButtonBox()
        bb.addButton("Guardar herramienta", QtWidgets.QDialogButtonBox.AcceptRole).clicked.connect(self.save)
        bb.addButton("Cerrar", QtWidgets.QDialogButtonBox.RejectRole).clicked.connect(self.reject)
        v.addWidget(bb)
        self.custom = T.load_custom(); self._fill_list(); self._type_changed()

    def _fill_list(self):
        self.lst.clear()
        for t in self.custom:
            self.lst.addItem(f"{t.name}  ·  {dict(self.TYPES).get(t.tipo, t.tipo)}")

    def _row(self, w, on):
        self.f.setRowVisible(w, on)

    def _type_changed(self):
        k = self.cb_type.currentData()
        art = k in ("muneca_2gdl", "brazo_3gdl")
        show = dict(h_cuerpo=k in ("ventosa", "pinza"), h=not art, d0=art, L1=art, L2=k == "brazo_3gdl")
        for key, (_l, s) in self.dim.items():
            self._row(s, show[key])
        self._row(self.chk_grip, art)
        g = art and self.chk_grip.isChecked()
        self._row(self.grip["L_pinza"][1], g)
        for key in ("apertura_abierta", "apertura_cerrada"):
            self._row(self.grip[key][1], g or k == "pinza")

    def pick_mesh(self):
        p, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Malla de la herramienta", "", meshio.FILTER)
        if p:
            self.ed_mesh.setText(p)

    def load_tool(self, i):
        if not 0 <= i < len(self.custom):
            return
        t = self.custom[i]
        self.ed_name.setText(t.name); self.cb_type.setCurrentIndex([k for k, _ in self.TYPES].index(t.tipo))
        self.sp_mass.setValue(t.mass * 1e3)
        for k, (_l, s) in {**self.dim, **self.grip}.items():
            if k in t.dims:
                s.setValue(t.dims[k] * 1e3)
        self.chk_grip.setChecked(bool(t.dims.get("pinza"))); self.ed_mesh.setText(t.mesh)

    def delete(self):
        i = self.lst.currentRow()
        if 0 <= i < len(self.custom):
            del self.custom[i]; T.save_custom(self.custom); self._fill_list(); self.mw.tool_panel.reload()

    def save(self):
        k = self.cb_type.currentData()
        dims = {key: s.value() / 1e3 for key, (_l, s) in {**self.dim, **self.grip}.items() if s.isVisibleTo(self)}
        if k in ("ventosa", "pinza") and dims.get("h", 0) < dims.get("h_cuerpo", 0):
            QtWidgets.QMessageBox.warning(self, "Cotas", "La altura total debe ser mayor que la del cuerpo."); return
        if k == "brida":
            dims = dict(h=dims.get("h", 0.0))
        dims["pinza"] = bool(self.chk_grip.isChecked() and k in ("muneca_2gdl", "brazo_3gdl"))
        mesh = ""
        if self.ed_mesh.text().strip():
            src = self.ed_mesh.text().strip()
            try:
                with QtWidgets.QApplication.instance().busy_cursor:
                    V, F = meshio.load(src); V, F = meshio.simplify(self.opts.frame(V), F, 20000)
                    os.makedirs(os.path.join(T.USER_DIR, "herramientas"), exist_ok=True)
                    mesh = os.path.join(T.USER_DIR, "herramientas", re.sub(r"[^\w\-]+", "_", self.ed_name.text()) + ".npz")
                    np.savez_compressed(mesh, v=V.astype(np.float32), f=F.astype(np.int32))
            except Exception as e:  # noqa: BLE001
                QtWidgets.QMessageBox.warning(self, "Malla", f"No se pudo leer la malla: {e}"); return
        key = "u_" + re.sub(r"[^\w]+", "_", self.ed_name.text().strip().lower())
        name = self.ed_name.text().strip() or "Herramienta"
        desc = "Herramienta propia: " + ", ".join(f"{a} = {b * 1e3:.1f} mm" for a, b in dims.items() if not isinstance(b, bool))
        if dims["pinza"]:
            desc += " · con pinza"
        t = T.Tool(key, name, self.sp_mass.value() / 1e3, desc, [T.Joint(*j) for j in T.TYPES[k][1]], tipo=k, dims=dims, mesh=mesh)
        t = T.from_json(t.to_json())
        self.custom = [c for c in self.custom if c.key != key] + [t]
        T.save_custom(self.custom); self._fill_list()
        self.mw.tool_panel.reload(select=key)
        self.mw.log(f"Herramienta guardada: {name}")
