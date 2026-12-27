# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Ventana «Teoría de control» (v3.5).

Muestra, para la ley elegida: la ecuación, las ganancias (editables), los
polos de la dinámica del error, la vía por la que el par llega al MX-64 y
la física del gemelo (Codourey o PyBullet + URDF). Grafica lo que hizo el
controlador en la última ejecución (gemelo o robot real): seguimiento, error,
par del modelo frente a par de realimentación, superficie deslizante y
velocidad estimada. Incluye la identificación por mínimos cuadrados de la
rigidez del servo y de los parámetros dinámicos.
"""
from __future__ import annotations

import math

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore, QtGui, QtWidgets

from delta_core import benchmark, control, design, identification as ID, trajectory
from delta_core.motor import MX64Motor

from . import style
from .panels import fmt, item, legend, plot, table
from .workers import Worker

# (clave, etiqueta, mínimo, máximo, decimales, paso)
COMMON = [("rigidez_servo_nm_rad", "K_s rigidez del servo [N·m/rad]", 1, 200, 2, 0.5),
          ("filtro_vel_hz", "Observador de velocidad [Hz]", 1, 60, 1, 1)]
FIELDS = {
    "pid": [],
    "ff": [("ff_kp_extra", "P extra sobre K_s [×]", 0, 5, 2, 0.1)],
    "ctc": [("ctc_wn", "ω_n [rad/s]", 1, 120, 1, 1), ("ctc_zeta", "ζ", 0.2, 3, 2, 0.05), ("ctc_ki", "K_i [1/s³]", 0, 5000, 0, 50)],
    "smc": [("smc_lambda", "λ [1/s]", 1, 120, 1, 1), ("smc_kd", "K_D [N·m·s/rad]", 0, 5, 3, 0.05),
            ("smc_k", "K robusta [N·m]", 0, 3, 3, 0.05), ("smc_phi", "φ capa límite [rad/s]", 0.01, 5, 3, 0.05)],
    "mpc": [("mpc_n", "Horizonte N [pasos]", 2, 40, 0, 1), ("mpc_qp", "Q_p", 10, 1e6, 0, 500),
            ("mpc_qv", "Q_v", 0, 1e4, 1, 5), ("mpc_r", "R", 1e-6, 1, 6, 1e-4)],
}


class ControlTheoryDialog(QtWidgets.QDialog):
    def __init__(self, main):
        super().__init__(main)
        self.main = main
        self.m = main.m
        self.setWindowTitle("Teoría de control – Delta Controller Robots")
        self.resize(1180, 720)
        self.log = None; self.log_src = ""
        self.ident = {}
        h = QtWidgets.QHBoxLayout(self)
        left = QtWidgets.QWidget(); lv = QtWidgets.QVBoxLayout(left); lv.setContentsMargins(0, 0, 0, 0)
        left.setMaximumWidth(430)
        h.addWidget(left);

        gb = QtWidgets.QGroupBox("Ley de control"); f = QtWidgets.QFormLayout(gb)
        self.cb = QtWidgets.QComboBox()
        for k in control.ORDER:
            self.cb.addItem(control.CONTROLLERS[k].name, k)
        self.cb_via = QtWidgets.QComboBox()
        for k, txt in control.VIAS.items():
            self.cb_via.addItem(txt, k)
        self.cb_plant = QtWidgets.QComboBox()
        self.cb_plant.addItem("Modelo de Codourey + motor MX-64", "modelo")
        self.cb_plant.addItem("PyBullet + URDF + motor MX-64", "pybullet")
        f.addRow("Controlador", self.cb); f.addRow("Vía del par", self.cb_via); f.addRow("Física del gemelo", self.cb_plant)
        lv.addWidget(gb)

        self.eq = QtWidgets.QLabel(wordWrap=True, textInteractionFlags=QtCore.Qt.TextSelectableByMouse)
        self.eq.setFont(QtGui.QFont("Consolas", 10)); self.eq.setObjectName("reco")
        self.eq.setStyleSheet("padding:6px;")
        lv.addWidget(self.eq)
        self.desc = QtWidgets.QLabel(wordWrap=True); self.desc.setObjectName("muted"); lv.addWidget(self.desc)

        self.gb_g = QtWidgets.QGroupBox("Ganancias"); self.form = QtWidgets.QFormLayout(self.gb_g)
        lv.addWidget(self.gb_g)
        self.lbl_poles = QtWidgets.QLabel(wordWrap=True); lv.addWidget(self.lbl_poles)

        row = QtWidgets.QHBoxLayout()
        self.bt_run = QtWidgets.QPushButton("Probar en el gemelo", objectName="primary")
        self.bt_vias = QtWidgets.QPushButton("Comparar vías")
        self.bt_save = QtWidgets.QPushButton("Guardar en la configuración")
        for b in (self.bt_run, self.bt_vias, self.bt_save):
            row.addWidget(b)
        lv.addLayout(row)
        self.lbl_met = QtWidgets.QLabel(wordWrap=True); lv.addWidget(self.lbl_met)
        lv.addStretch(1)

        self.tabs = QtWidgets.QTabWidget(); h.addWidget(self.tabs, 1)
        self.pl_q = plot("Seguimiento articular (― medido, - - referencia)", ylabel="°")
        self.pl_e = plot("Error articular e = q_ref − q", ylabel="°")
        tw = QtWidgets.QWidget(); tv = QtWidgets.QVBoxLayout(tw); tv.setContentsMargins(0, 0, 0, 0)
        self.cb_joint = QtWidgets.QComboBox(); self.cb_joint.addItems(["Motor 1", "Motor 2", "Motor 3"])
        self.pl_tau = plot("Par: modelo (prealimentación) + realimentación", ylabel="N·m")
        tv.addWidget(self.cb_joint); tv.addWidget(self.pl_tau)
        self.pl_s = plot("Superficie deslizante s = ė + λe (modos deslizantes)", ylabel="rad/s")
        self.pl_v = plot("Velocidad: observador α-β frente a la del servo", ylabel="rad/s")
        self.tabs.addTab(self.pl_q, "Seguimiento"); self.tabs.addTab(self.pl_e, "Error")
        self.tabs.addTab(tw, "Par ff / fb"); self.tabs.addTab(self.pl_s, "Superficie s"); self.tabs.addTab(self.pl_v, "Velocidad")
        self.tabs.addTab(self._ident_tab(), "Identificación (mínimos cuadrados)")
        self.lbl_src = QtWidgets.QLabel(objectName="muted")
        self.tabs.setCornerWidget(self.lbl_src)

        self.spins = {}
        self.cb.currentIndexChanged.connect(self._rebuild)
        self.cb_via.currentIndexChanged.connect(self._update_theory)
        self.cb_joint.currentIndexChanged.connect(self._plot_tau)
        self.bt_run.clicked.connect(self.run_twin)
        self.bt_vias.clicked.connect(self.compare_vias)
        self.bt_save.clicked.connect(self.save_config)
        self.cb_plant.currentIndexChanged.connect(self._plant_changed)
        g = control.gains_from(self.m, getattr(main, "ctrl_gains", None))
        self.cb_via.setCurrentIndex(max(0, self.cb_via.findData(g["via"])))
        kind = self.m.raw.get("simulacion", {}).get("planta", "modelo")
        self.cb_plant.setCurrentIndex(max(0, self.cb_plant.findData(kind)))
        self.sync_from_main()

    # ------------------------------------------------------------------ ganancias
    def sync_from_main(self):
        k = self.main.cb_ctrl.currentData()
        self.cb.setCurrentIndex(max(0, self.cb.findData(k)))
        self._rebuild()

    def gains(self):
        g = {k: sp.value() for k, sp in self.spins.items()}
        g["via"] = self.cb_via.currentData()
        return g

    def _rebuild(self):
        key = self.cb.currentData()
        while self.form.rowCount():
            self.form.removeRow(0)
        self.spins = {}
        cur = control.gains_from(self.m, getattr(self.main, "ctrl_gains", None))
        for k, lbl, lo, hi, dec, stp in COMMON + FIELDS.get(key, []):
            sp = QtWidgets.QDoubleSpinBox(decimals=dec, minimum=lo, maximum=hi, singleStep=stp)
            sp.setValue(float(cur[k])); sp.valueChanged.connect(self._update_theory)
            self.form.addRow(lbl, sp); self.spins[k] = sp
        self.cb_via.setEnabled(key != "pid")
        self._update_theory()
        if self.main.cb_ctrl.currentData() != key:
            self.main.cb_ctrl.setCurrentIndex(max(0, self.main.cb_ctrl.findData(key)))

    def _update_theory(self):
        key = self.cb.currentData()
        g = self.gains()
        self.main.ctrl_gains = dict(getattr(self.main, "ctrl_gains", {}) or {}, **g)
        C = control.CONTROLLERS[key]
        ctrl = control.make_controller(key, self.m, 0.0, g)
        if key == "mpc":
            tr = trajectory.build("p2p", dt=self.m.dt)
            ctrl.reset(*tr.joint_reference(self.m), self.m.dt)
        mot = MX64Motor(self.m, ks=g["rigidez_servo_nm_rad"])
        via = "" if key == "pid" else (
            "\n\nVía «posición»:  q_cmd = q + (τ + B_e q̇_r) / K_s" if g["via"] == "posicion"
            else "\n\nVía «par»:  i_cmd = τ / k_t  (dir. 70/71, Protocolo 1.0)")
        self.eq.setText(C.theory + via)
        self.desc.setText(C.description + f"\nMotor MX-64: R = {mot.R:.2f} Ω, k_t = {mot.kt:.3f} N·m/A, "
                          f"k_e = {mot.ke:.3f} V·s/rad, B_e = k_t k_e / R = {mot.B_e:.3f} N·m·s/rad.")
        poles = ctrl.poles()
        if poles:
            ps = ", ".join(f"{p.real:.1f}{'+' if p.imag >= 0 else '−'}{abs(p.imag):.1f}j" if abs(np.imag(p)) > 1e-6
                           else f"{np.real(p):.1f}" for p in np.atleast_1d(poles))
            wn = max(abs(complex(p)) for p in np.atleast_1d(poles))
            ts = 4 / max(1e-6, min(-complex(p).real for p in np.atleast_1d(poles)))
            self.lbl_poles.setText(f"<b>Polos del error en lazo cerrado:</b> {ps} s⁻¹  ·  ancho de banda ≈ {wn / (2 * math.pi):.1f} Hz"
                                   f"  ·  tiempo de establecimiento ≈ {ts * 1e3:.0f} ms  ·  lazo a {1 / self.m.dt:.0f} Hz")
        else:
            self.lbl_poles.setText("")

    def _plant_changed(self):
        kind = self.cb_plant.currentData()
        if kind == "pybullet":
            from delta_core.physics_pybullet import available
            if not available():
                QtWidgets.QMessageBox.warning(self, "PyBullet", "PyBullet no está instalado.\n\nEn una terminal: pip install pybullet")
                self.cb_plant.setCurrentIndex(0); return
        self.m.raw.setdefault("simulacion", {})["planta"] = kind
        rob = getattr(self.main, "robot", None)
        if rob is not None and hasattr(rob, "set_plant"):
            rob.set_plant(kind)
        self.main.log(f"Física del gemelo: {self.cb_plant.currentText()}")

    def save_config(self):
        g = self.gains()
        vals = {k: (float(v) if k != "mpc_n" else int(v)) for k, v in g.items() if k != "via"}
        vals["via"] = g["via"]
        try:
            with open(self.m.path, encoding="utf-8") as f:
                txt = f.read()
            txt = design.set_keys(txt, "control", vals)
            txt = design.set_keys(txt, "simulacion", {"planta": self.cb_plant.currentData()})
            with open(self.m.path, "w", encoding="utf-8") as f:
                f.write(txt)
            self.m.raw.setdefault("control", {}).update(vals)
            self.main.log(f"Ganancias guardadas en {self.m.path}. Para la Raspberry Pi se envían con cada rutina.")
            QtWidgets.QMessageBox.information(self, "Guardado", f"Ganancias guardadas en\n{self.m.path}")
        except OSError as e:
            QtWidgets.QMessageBox.warning(self, "No se pudo guardar", str(e))

    # ------------------------------------------------------------------ simulación
    def _traj(self):
        return self.main.traj if getattr(self.main, "traj", None) is not None else \
            trajectory.build("circulo", dt=self.m.dt, radio=0.05, T=2.0)

    def run_twin(self):
        key, g, kind, tr = self.cb.currentData(), self.gains(), self.cb_plant.currentData(), self._traj()
        total, est, _ = self.main.payloads() if hasattr(self.main, "payloads") else (0.0, 0.0, None)

        def job(wk):
            return benchmark.run_controller(self.m, tr, key, payload=total, payload_estimate=est, gains=g, plant=kind)

        def done(res):
            met, lg = res
            self.show_log(lg, f"gemelo ({'PyBullet' if lg.get('planta') == 'PyBulletPlant' else 'Codourey'})", met)
        self.main._start(Worker(job), done, "Simulando el control")

    def compare_vias(self):
        key, kind, tr = self.cb.currentData(), self.cb_plant.currentData(), self._traj()
        g = self.gains()
        total, est, _ = self.main.payloads() if hasattr(self.main, "payloads") else (0.0, 0.0, None)

        def job(wk):
            out = {}
            for via in control.VIAS:
                out[via] = benchmark.run_controller(self.m, tr, key, payload=total, payload_estimate=est,
                                                    gains=dict(g, via=via), plant=kind)
            return out

        def done(res):
            rows = [f"<b>{control.CONTROLLERS[key].name}</b> en el gemelo:"]
            for via, (met, _) in res.items():
                rows.append(f"• {control.VIAS[via]}: RMS {met['rms_mm']:.2f} mm, máx {met['max_mm']:.2f} mm, "
                            f"vibración {met['vibracion']:.3f} N·m")
            self.lbl_met.setText("<br>".join(rows))
            met, lg = res[g["via"]]
            self.show_log(lg, "gemelo", None)
        self.main._start(Worker(job), done, "Comparando vías")

    # ------------------------------------------------------------------ gráficas
    def show_log(self, lg, src, met=None):
        self.log, self.log_src = lg, src
        self.lbl_src.setText(f"Datos: {src}  ")
        if met is not None:
            self.lbl_met.setText(f"<b>Resultado ({src}):</b> error RMS {met['rms_mm']:.2f} mm, máx {met['max_mm']:.2f} mm, "
                                 f"vibración {met.get('vibracion', float('nan')):.3f} N·m, saturación {met['saturacion'] * 100:.0f} %, "
                                 f"cómputo {met['t_ctrl_us']:.0f} µs")
        t = np.asarray(lg["t"])
        for pl in (self.pl_q, self.pl_e, self.pl_s, self.pl_v):
            pl.clear(); legend(pl)
        q, qr = np.degrees(lg["q"]), np.degrees(lg.get("q_ref", lg["q"]))
        for i in range(3):
            c = style.SERIES[i]
            self.pl_q.plot(t, q[:, i], pen=pg.mkPen(c, width=2), name=f"θ{i + 1}")
            self.pl_q.plot(t, qr[:, i], pen=pg.mkPen(c, width=1, style=QtCore.Qt.DashLine))
            self.pl_e.plot(t, qr[:, i] - q[:, i], pen=pg.mkPen(c, width=1.6), name=f"e{i + 1}")
            if "s" in lg and np.any(lg["s"]):
                self.pl_s.plot(t, lg["s"][:, i], pen=pg.mkPen(c, width=1.4), name=f"s{i + 1}")
            if "qd_hat" in lg:
                self.pl_v.plot(t, lg["qd_hat"][:, i], pen=pg.mkPen(c, width=1.8), name=f"θ̇{i + 1} observador")
                if "qd" in lg:
                    self.pl_v.plot(t, lg["qd"][:, i], pen=pg.mkPen(c, width=0.8, style=QtCore.Qt.DotLine))
        if "s" in lg and np.any(lg["s"]):
            phi = self.gains().get("smc_phi", 0.4)
            for y in (phi, -phi):
                self.pl_s.addLine(y=y, pen=pg.mkPen(style.WARN, style=QtCore.Qt.DashLine))
        self._plot_tau()

    def _plot_tau(self):
        self.pl_tau.clear(); legend(self.pl_tau)
        lg = self.log
        if lg is None:
            return
        i = self.cb_joint.currentIndex(); t = np.asarray(lg["t"])
        if "tau_ff" in lg:
            self.pl_tau.plot(t, lg["tau_ff"][:, i], pen=pg.mkPen(style.SERIES[0], width=2), name="τ_ff modelo")
            self.pl_tau.plot(t, lg["tau_fb"][:, i], pen=pg.mkPen(style.SERIES[1], width=1.6), name="τ_fb realimentación")
        self.pl_tau.plot(t, lg["tau"][:, i], pen=pg.mkPen(style.SERIES[2], width=1, style=QtCore.Qt.DotLine), name="τ medido")

    # ------------------------------------------------------------------ identificación
    def _ident_tab(self):
        w = QtWidgets.QWidget(); v = QtWidgets.QVBoxLayout(w)
        txt = QtWidgets.QLabel(
            "Método numérico: mínimos cuadrados lineales  θ̂ = argmin ‖Y θ − τ‖²  (descomposición QR). "
            "Use la rutina «Excitación (identificación)» en el robot real con el controlador PID, y luego pulse los botones. "
            "Sin datos del robot se usa la última ejecución del gemelo.", wordWrap=True)
        v.addWidget(txt)
        row = QtWidgets.QHBoxLayout()
        b1 = QtWidgets.QPushButton("1. Rigidez del servo K_s"); b2 = QtWidgets.QPushButton("2. Parámetros dinámicos")
        b3 = QtWidgets.QPushButton("Aplicar al modelo"); b4 = QtWidgets.QPushButton("Cargar rutina de excitación")
        for b in (b4, b1, b2, b3):
            row.addWidget(b)
        v.addLayout(row)
        self.tb_id = table(["Parámetro", "Estimado", "± 1σ", "Nominal (CAD)", "Unidad"])
        v.addWidget(self.tb_id, 1)
        self.lbl_id = QtWidgets.QLabel(wordWrap=True); v.addWidget(self.lbl_id)
        self.pl_id = plot("Par medido vs. predicho por el modelo identificado (motor 1)", ylabel="N·m")
        v.addWidget(self.pl_id, 1)
        b1.clicked.connect(self.ident_servo); b2.clicked.connect(self.ident_dyn)
        b3.clicked.connect(self.apply_ident); b4.clicked.connect(self.load_excitation)
        return w

    def _need_log(self):
        lg = self.log or getattr(self.main, "last_ctrl_log", None)
        if lg is None:
            QtWidgets.QMessageBox.information(self, "Sin datos", "Ejecute primero una rutina (robot real o «Probar en el gemelo»).")
        return lg

    def load_excitation(self):
        mw = self.main
        i = mw.cb_kind.findData("excitacion")
        if i >= 0:
            mw.cb_kind.setCurrentIndex(i)
            mw.cb_ctrl.setCurrentIndex(max(0, mw.cb_ctrl.findData("pid")))
            self.cb.setCurrentIndex(max(0, self.cb.findData("pid")))
            mw.log("Rutina de excitación cargada en Tarea (controlador PID). Ejecútela y vuelva a Identificación.")

    def ident_servo(self):
        lg = self._need_log()
        if lg is None:
            return
        try:
            r = ID.fit_servo_stiffness(lg)
        except Exception as e:
            QtWidgets.QMessageBox.warning(self, "Identificación", str(e)); return
        self.ident["servo"] = r
        mot = MX64Motor(self.m)
        rows = [("K_s", r["K_s"], r["sd_K_s"], self.gains()["rigidez_servo_nm_rad"], "N·m/rad"),
                ("B (fcem + D)", r["B"], r["sd_B"], mot.B_e, "N·m·s/rad")]
        self._fill(rows)
        self.lbl_id.setText(f"Ajuste τ = K_s (q_cmd − q) − B q̇ + c:  R² = {r['r2']:.4f}, error RMS {r['rms']:.4f} N·m, "
                            f"cond(Y) = {r['cond']:.0f}, {r['n']} muestras. «Aplicar» copia K_s a las ganancias.")

    def ident_dyn(self):
        lg = self._need_log()
        if lg is None:
            return
        try:
            r = ID.fit_dynamics(self.m, lg)
        except Exception as e:
            QtWidgets.QMessageBox.warning(self, "Identificación", str(e)); return
        self.ident["dyn"] = r
        rows = [(f"{n} – {d}", th, sd, nom, u) for (n, d, u), th, sd, nom in zip(ID.PARAMS, r["theta"], r["sd"], r["nominal"])]
        self._fill(rows)
        self.lbl_id.setText(f"τ = Y(q, q̇, q̈) θ con {r['n']} ecuaciones: R² = {r['r2']:.4f}, error RMS {r['rms']:.4f} N·m, "
                            f"cond(Y escalada) = {r['cond']:.1f} (menor = trayectoria más excitante).")
        # validación: par medido vs predicho
        t = np.asarray(lg["t"]); dt = t[1] - t[0]
        qf, qd, qdd = ID.derivatives(np.asarray(lg["q"]), dt)
        th = np.asarray(r["theta"])
        pred = np.array([(ID.regressor(self.m, a, b, c) @ th)[0] if ID.regressor(self.m, a, b, c) is not None else np.nan
                         for a, b, c in zip(qf, qd, qdd)])
        self.pl_id.clear(); legend(self.pl_id)
        self.pl_id.plot(t, np.asarray(lg["tau"])[:, 0], pen=pg.mkPen(style.SERIES[4], width=1), name="medido")
        self.pl_id.plot(t, pred, pen=pg.mkPen(style.SERIES[0], width=2), name="modelo identificado")

    def _fill(self, rows):
        self.tb_id.setRowCount(len(rows))
        for i, (n, est, sd, nom, u) in enumerate(rows):
            for j, tx in enumerate([n, fmt(est, 5), fmt(sd, 5), fmt(nom, 5), u]):
                self.tb_id.setItem(i, j, item(tx, 0 < j < 4))
        self.tb_id.resizeColumnsToContents()

    def apply_ident(self):
        msg = []
        if "servo" in self.ident:
            ks = self.ident["servo"]["K_s"]
            self.spins["rigidez_servo_nm_rad"].setValue(ks)
            msg.append(f"K_s = {ks:.2f} N·m/rad")
        if "dyn" in self.ident:
            total, _, _ = self.main.payloads() if hasattr(self.main, "payloads") else (0.0, 0.0, None)
            new = ID.apply_to_model(self.m, self.ident["dyn"], total)
            for k in ("J_m", "b_visc", "tau_coul", "m_plataforma"):
                setattr(self.m, k, getattr(new, k))
            msg.append(f"J_m = {new.J_m:.5f} kg·m², b = {new.b_visc:.4f}, τ_c = {new.tau_coul:.4f}, "
                       f"m_plataforma = {new.m_plataforma * 1000:.1f} g")
        if not msg:
            return
        self._update_theory()
        self.main.log("Identificación aplicada (en memoria): " + "; ".join(msg) +
                      ". Use «Guardar en la configuración» para K_s; los parámetros dinámicos se guardan en [motor] y [masa] a mano.")
        self.lbl_id.setText(self.lbl_id.text() + "<br><b>Aplicado:</b> " + "; ".join(msg))
