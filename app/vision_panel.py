# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Panel de visión de máquina: cámara, detección, calibración cámara-robot y comportamientos."""
from __future__ import annotations

import numpy as np
from PySide6 import QtCore, QtGui, QtWidgets

from delta_core import vision as V


def _sp(v, lo=-1000, hi=1000, suf=" mm", dec=1):
    s = QtWidgets.QDoubleSpinBox(); s.setRange(lo, hi); s.setDecimals(dec); s.setValue(v); s.setSuffix(suf)
    return s


class ImageView(QtWidgets.QLabel):
    clicked = QtCore.Signal(float, float)        # píxel de la imagen original

    def __init__(self):
        super().__init__(alignment=QtCore.Qt.AlignCenter)
        self.setMinimumSize(320, 240); self.setSizePolicy(QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Ignored)
        self.setStyleSheet("background:#202124; color:#bbb;"); self.setText("Sin imagen: pulse «Capturar»")
        self.img_size = None

    def set_bgr(self, img):
        h, w = img.shape[:2]; self.img_size = (w, h)
        q = QtGui.QImage(np.ascontiguousarray(img[:, :, ::-1]).data, w, h, 3 * w, QtGui.QImage.Format_RGB888).copy()
        self._pm = QtGui.QPixmap.fromImage(q); self._fit()

    def _fit(self):
        if getattr(self, "_pm", None) is not None:
            self.setPixmap(self._pm.scaled(self.size(), QtCore.Qt.KeepAspectRatio, QtCore.Qt.SmoothTransformation))

    def resizeEvent(self, e):
        super().resizeEvent(e); self._fit()

    def mousePressEvent(self, e):
        if self.img_size is None or self.pixmap() is None:
            return
        pm = self.pixmap(); ox = (self.width() - pm.width()) / 2; oy = (self.height() - pm.height()) / 2
        k = self.img_size[0] / pm.width()
        u, v = (e.position().x() - ox) * k, (e.position().y() - oy) * k
        if 0 <= u < self.img_size[0] and 0 <= v < self.img_size[1]:
            self.clicked.emit(u, v)


class VisionPanel(QtWidgets.QWidget):
    routine = QtCore.Signal(str, str)        # (código, acción: "editor" | "analizar" | "ejecutar")
    targets = QtCore.Signal(object)          # puntos (mm) para mostrarlos en el visor 3D

    def __init__(self, mw):
        super().__init__()
        self.mw = mw
        self.cam = None; self.sim = None; self.img = None; self.objs = []; self.xy = None
        self.calib = V.Calibration.load()
        h = QtWidgets.QHBoxLayout(self); h.setContentsMargins(6, 6, 6, 6)
        self.view = ImageView(); self.view.clicked.connect(self._clicked); h.addWidget(self.view, 3)
        tabs = QtWidgets.QTabWidget(); tabs.setMinimumWidth(360); h.addWidget(tabs, 2)
        if V.cv2 is None:
            self.view.setText("La visión necesita OpenCV:\npip install opencv-python")
        # --- cámara y detección
        w = QtWidgets.QWidget(); f = QtWidgets.QFormLayout(w)
        self.cb_src = QtWidgets.QComboBox(); self.cb_src.addItems(["Cámara simulada", "Cámara USB 0", "Cámara USB 1", "Imagen de archivo…"])
        self.cb_src.currentIndexChanged.connect(self._source_changed); f.addRow("Fuente", self.cb_src)
        hb = QtWidgets.QHBoxLayout()
        b = QtWidgets.QPushButton("Capturar"); b.clicked.connect(self.capture); hb.addWidget(b)
        self.chk_live = QtWidgets.QCheckBox("En vivo"); self.chk_live.toggled.connect(self._live); hb.addWidget(self.chk_live)
        self.b_scene = QtWidgets.QPushButton("Nueva escena"); self.b_scene.clicked.connect(self._new_scene); hb.addWidget(self.b_scene)
        f.addRow(hb)
        self.colors = {}
        gc = QtWidgets.QGridLayout()
        for i, c in enumerate(V.COLORS):
            ch = QtWidgets.QCheckBox(c); ch.setChecked(True); ch.toggled.connect(self.redetect); self.colors[c] = ch
            gc.addWidget(ch, i // 3, i % 3)
        f.addRow("Colores", gc)
        self.sp_area = _sp(120, 10, 100000, " px²", 0); self.sp_area.valueChanged.connect(self.redetect)
        f.addRow("Área mínima", self.sp_area)
        self.tb = QtWidgets.QTableWidget(0, 5); self.tb.setHorizontalHeaderLabels(["#", "Color", "u, v [px]", "x [mm]", "y [mm]"])
        self.tb.horizontalHeader().setStretchLastSection(True); self.tb.verticalHeader().hide(); f.addRow(self.tb)
        tabs.addTab(w, "Cámara")
        # --- calibración
        w = QtWidgets.QWidget(); v = QtWidgets.QVBoxLayout(w)
        v.addWidget(QtWidgets.QLabel("Homografía de la mesa: 4 o más puntos repartidos en las esquinas. En cada fila: "
                                     "lleve el TCP sobre una marca de la mesa, pulse «TCP actual» y haga clic sobre la marca "
                                     "en la imagen.", wordWrap=True, objectName="muted"))
        self.tc = QtWidgets.QTableWidget(0, 4); self.tc.setHorizontalHeaderLabels(["u [px]", "v [px]", "x [mm]", "y [mm]"])
        self.tc.verticalHeader().hide(); v.addWidget(self.tc, 1)
        hb = QtWidgets.QHBoxLayout()
        for txt, fn in (("+ Fila", self._add_row), ("− Fila", lambda: self.tc.removeRow(self.tc.currentRow())),
                        ("TCP actual", self._tcp_to_row)):
            bb = QtWidgets.QPushButton(txt); bb.clicked.connect(fn); hb.addWidget(bb)
        v.addLayout(hb)
        f2 = QtWidgets.QFormLayout(); self.sp_zmesa = _sp(self.calib.z_mesa, -1000, 0)
        f2.addRow("z del TCP tocando la mesa", self.sp_zmesa); v.addLayout(f2)
        hb = QtWidgets.QHBoxLayout()
        bc = QtWidgets.QPushButton("Calcular y guardar", objectName="primary"); bc.clicked.connect(self.fit_calib); hb.addWidget(bc)
        self.b_simcal = QtWidgets.QPushButton("Usar la de la cámara simulada"); self.b_simcal.clicked.connect(self._sim_calib)
        hb.addWidget(self.b_simcal); v.addLayout(hb)
        self.lbl_cal = QtWidgets.QLabel(objectName="muted", wordWrap=True); v.addWidget(self.lbl_cal)
        tabs.addTab(w, "Calibración")
        # --- comportamiento
        w = QtWidgets.QWidget(); f = QtWidgets.QFormLayout(w)
        self.cb_beh = QtWidgets.QComboBox()
        for k, lbl in V.BEHAVIORS.items():
            self.cb_beh.addItem(lbl, k)
        self.cb_beh.currentIndexChanged.connect(self._beh_changed); f.addRow("Comportamiento", self.cb_beh)
        self.sp_hobj = _sp(10, 0, 300); f.addRow("Altura del objeto", self.sp_hobj)
        self.sp_seg = _sp(40, 5, 300); f.addRow("Altura segura sobre la mesa", self.sp_seg)
        self.sp_dx, self.sp_dy = _sp(0, -300, 300), _sp(-70, -300, 300)
        hd = QtWidgets.QHBoxLayout(); hd.addWidget(self.sp_dx); hd.addWidget(self.sp_dy); f.addRow("Zona de descarga x, y", hd)
        self.tz = QtWidgets.QTableWidget(0, 3); self.tz.setHorizontalHeaderLabels(["Color", "x [mm]", "y [mm]"])
        self.tz.verticalHeader().hide(); self.tz.setMaximumHeight(150)
        for i, (c, (x, y)) in enumerate({"rojo": (-70, -70), "verde": (0, -80), "azul": (70, -70), "amarillo": (0, 80)}.items()):
            self.tz.insertRow(i)
            for j, t in enumerate((c, x, y)):
                self.tz.setItem(i, j, QtWidgets.QTableWidgetItem(str(t)))
        self.lbl_z = QtWidgets.QLabel("Zonas por color"); f.addRow(self.lbl_z, self.tz)
        self.sp_insp = _sp(30, 5, 300); self.lbl_insp = QtWidgets.QLabel("Altura de inspección sobre el objeto")
        f.addRow(self.lbl_insp, self.sp_insp)
        self.sp_tv, self.sp_tb, self.sp_pausa = _sp(0.8, 0.1, 10, " s", 2), _sp(0.4, 0.1, 10, " s", 2), _sp(0.3, 0, 10, " s", 2)
        f.addRow("Tiempo de traslado", self.sp_tv); f.addRow("Tiempo de bajar / subir", self.sp_tb)
        f.addRow("Pausa para agarrar / soltar", self.sp_pausa)
        hb = QtWidgets.QHBoxLayout()
        for txt, act in (("Ver código en el editor", "editor"), ("Analizar", "analizar"), ("▶ Ejecutar", "ejecutar")):
            bb = QtWidgets.QPushButton(txt, objectName="primary" if act != "editor" else ""); bb.clicked.connect(lambda _=0, a=act: self.emit_routine(a))
            hb.addWidget(bb)
        f.addRow(hb)
        tabs.addTab(w, "Comportamiento")
        self.timer = QtCore.QTimer(self, interval=150, timeout=self.capture)
        self._fill_calib(); self._beh_changed(); self._source_changed()

    # ------------------------------------------------------------ cámara
    def _source_changed(self):
        self.chk_live.setChecked(False)
        if self.cam is not None:
            self.cam.close(); self.cam = None
        i = self.cb_src.currentIndex()
        self.b_scene.setVisible(i == 0); self.b_simcal.setVisible(i == 0)
        if i == 3:
            p, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Imagen", "", "Imágenes (*.png *.jpg *.jpeg *.bmp)")
            if p and V.cv2 is not None:
                self.img = V.cv2.imread(p); self.redetect()

    def _new_scene(self):
        if self.sim is None:
            self.sim = V.SimCamera()
        self.sim.new_scene(); self.capture()

    def _live(self, on):
        self.timer.start() if on else self.timer.stop()

    def capture(self):
        try:
            i = self.cb_src.currentIndex()
            if i == 0:
                self.sim = self.sim or V.SimCamera(); self.img = self.sim.capture()
                if not self.calib.ok:
                    self._sim_calib()
            elif i in (1, 2):
                self.cam = self.cam or V.Camera(i - 1); self.img = self.cam.capture()
            if self.img is not None:
                self.redetect()
        except Exception as e:  # noqa: BLE001
            self.chk_live.setChecked(False); self.view.setText(str(e)); self.mw.log(f"Visión: {e}")

    def redetect(self):
        if self.img is None or V.cv2 is None:
            return
        self.objs = V.detect(self.img, [c for c, ch in self.colors.items() if ch.isChecked()], self.sp_area.value())
        self.xy = self.calib.to_robot([[o["u"], o["v"]] for o in self.objs]) if self.calib.ok and self.objs else None
        self.view.set_bgr(V.draw(self.img, self.objs, self.xy))
        self.tb.setRowCount(len(self.objs))
        for r, o in enumerate(self.objs):
            vals = [r + 1, o["color"], f"{o['u']:.0f}, {o['v']:.0f}"] + \
                   ([f"{self.xy[r][0]:.1f}", f"{self.xy[r][1]:.1f}"] if self.xy is not None else ["–", "–"])
            for j, t in enumerate(vals):
                self.tb.setItem(r, j, QtWidgets.QTableWidgetItem(str(t)))
        if self.xy is not None:
            z = self.sp_zmesa.value() + self.sp_hobj.value()
            self.targets.emit(np.c_[self.xy, np.full(len(self.xy), z)] * 1e-3)

    # ------------------------------------------------------------ calibración
    def _add_row(self, vals=None):
        r = self.tc.rowCount(); self.tc.insertRow(r)
        for j in range(4):
            self.tc.setItem(r, j, QtWidgets.QTableWidgetItem("" if vals is None else f"{vals[j]:.2f}"))
        self.tc.setCurrentCell(r, 0)

    def _row(self):
        r = self.tc.currentRow()
        if r < 0:
            self._add_row(); r = self.tc.rowCount() - 1
        return r

    def _clicked(self, u, v):
        r = self._row()
        self.tc.setItem(r, 0, QtWidgets.QTableWidgetItem(f"{u:.1f}")); self.tc.setItem(r, 1, QtWidgets.QTableWidgetItem(f"{v:.1f}"))

    def _tcp_to_row(self):
        from delta_core.kinematics.analytic import fk_closed
        p = fk_closed(self.mw.m, self.mw.q_display)
        if p is None:
            return
        tcp = (p + self.mw.offset) * 1e3; r = self._row()
        self.tc.setItem(r, 2, QtWidgets.QTableWidgetItem(f"{tcp[0]:.1f}")); self.tc.setItem(r, 3, QtWidgets.QTableWidgetItem(f"{tcp[1]:.1f}"))
        self.sp_zmesa.setValue(tcp[2])

    def _fill_calib(self):
        self.tc.setRowCount(0)
        for p in self.calib.pairs:
            self._add_row(p)
        e = self.calib.error()
        self.lbl_cal.setText("Sin calibración." if not self.calib.ok else
                             f"Calibración activa: {len(self.calib.pairs)} puntos, error de reproyección {e:.2f} mm"
                             + ("  ⚠ revise los puntos (> 2 mm)" if e and e > 2 else ""))
        self.sp_zmesa.setValue(self.calib.z_mesa)

    def fit_calib(self):
        pairs = []
        for r in range(self.tc.rowCount()):
            try:
                pairs.append(tuple(float(self.tc.item(r, j).text().replace(",", ".")) for j in range(4)))
            except (AttributeError, ValueError):
                continue
        try:
            self.calib = V.Calibration(pairs, self.sp_zmesa.value()); self.calib.fit(); self.calib.save()
        except Exception as e:  # noqa: BLE001
            QtWidgets.QMessageBox.warning(self, "Calibración", str(e)); return
        self._fill_calib(); self.redetect(); self.mw.log(f"Calibración de la cámara guardada en {V.CALIB_FILE}")

    def _sim_calib(self):
        self.sim = self.sim or V.SimCamera()
        self.calib = self.sim.calibration(self.sp_zmesa.value()); self._fill_calib(); self.redetect()

    # ------------------------------------------------------------ comportamiento
    def _beh_changed(self):
        k = self.cb_beh.currentData()
        for wdg, on in ((self.tz, k == "clasificar"), (self.lbl_z, k == "clasificar"), (self.sp_insp, k == "inspeccionar"),
                        (self.lbl_insp, k == "inspeccionar")):
            wdg.setVisible(on)
        for s in (self.sp_dx, self.sp_dy):
            s.setEnabled(k == "recoger")

    def params(self):
        zm = self.sp_zmesa.value()
        zonas = {}
        for r in range(self.tz.rowCount()):
            try:
                zonas[self.tz.item(r, 0).text().strip()] = (float(self.tz.item(r, 1).text()), float(self.tz.item(r, 2).text()))
            except (AttributeError, ValueError):
                pass
        return dict(z_agarre=zm + self.sp_hobj.value(), z_seguro=zm + self.sp_hobj.value() + self.sp_seg.value(),
                    t_viaje=self.sp_tv.value(), t_bajar=self.sp_tb.value(), pausa=self.sp_pausa.value(), inicio=(0.0, 0.0),
                    descarga=(self.sp_dx.value(), self.sp_dy.value()), z_descarga=zm + self.sp_hobj.value() + 5, zonas=zonas,
                    z_inspeccion=zm + self.sp_hobj.value() + self.sp_insp.value(), pausa_inspeccion=max(self.sp_pausa.value(), 0.3))

    def emit_routine(self, action):
        if not self.objs:
            QtWidgets.QMessageBox.information(self, "Visión", "No hay objetos detectados: capture una imagen."); return
        if self.xy is None:
            QtWidgets.QMessageBox.information(self, "Visión", "Falta la calibración cámara-robot (pestaña Calibración)."); return
        xy = self.xy
        idx = V.order_nearest([tuple(p) for p in xy])
        objs = [(float(xy[i][0]), float(xy[i][1]), self.objs[i]["color"]) for i in idx]
        self.routine.emit(V.behavior_code(self.cb_beh.currentData(), objs, self.params()), action)

    def closeEvent(self, e):
        self.timer.stop()
        if self.cam is not None:
            self.cam.close()
        super().closeEvent(e)
