# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Ventana principal de Delta Controller Robots (paneles plegables, barra de herramientas y menús)."""
from __future__ import annotations

import importlib.util
import math
import os
import time

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore, QtGui, QtWidgets

from delta_core import benchmark, control, descriptors, executor, feasibility, orders, recommender, stress, trajectory
from delta_core import export as EXP
from delta_core import kinematics as K
from delta_core.comms import MqttLink
from delta_core.hardware.robots import DynamixelRobot, SimRobot
from delta_core.kinematics.analytic import fk_closed, ik_closed
from delta_core.knowledge import KnowledgeBase
from delta_core.model import DeltaModel
from delta_core.orders import FIELDS
from delta_core.paths import USER_DIR

from . import panels as P
from . import style
from .branding import APP_NAME, SETTINGS, TriangleSpinner, app_icon, logo_pixmap
from .code_editor import RoutineEditor
from .sidebar import CollapsibleDock
from .view3d import make_view
from .workers import MqttBridge, Worker

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODES = ["Gemelo digital (local)", "Dynamixel por USB (U2D2)", "Raspberry Pi 5 (MQTT / Node-RED)"]
SUBS = ("state", "result", "log", "telemetria", "alarma", "ejecucion", "status", "app/rutina", "calibracion")
LAYOUT_VERSION = 3
EXEC_DIR = os.path.join(USER_DIR, "ejecuciones")


def scroll(w):
    sa = QtWidgets.QScrollArea(); sa.setWidgetResizable(True); sa.setWidget(w)
    sa.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff); sa.setFrameShape(QtWidgets.QFrame.NoFrame)
    return sa


class MainWindow(QtWidgets.QMainWindow):
    def __init__(self, config=None):
        super().__init__()
        self.m = DeltaModel.load(config)
        self.settings = QtCore.QSettings(*SETTINGS)
        self.setWindowTitle(f"{APP_NAME} · Robot Delta")
        self.setWindowIcon(app_icon())
        self.busy_cursor = QtWidgets.QApplication.instance().busy_cursor
        self.kb = KnowledgeBase()
        self.meta = recommender.MetaModel()
        self.robot = self.link = self.worker = None
        self.busy = False
        self.remote_busy = False
        self.pending_order = None          # id de la orden de Node-RED en curso
        self.traj = self.traj_tcp = self.desc = self.rec = None
        self.code_traj = None              # rutina hecha en el editor de código (TCP)
        self.last_met = self.last_meas = self.last_esf = None
        self.calib_dlg = None
        self.q_display = self.m.home_q.copy()
        self._ws_loaded = False
        self.bridge = MqttBridge(); self.bridge.message.connect(self.on_mqtt)
        self._build()
        self._restore()
        self.log("Modelo cargado: R={:.2f} r={:.2f} L1={:.1f} L2={:.1f} mm".format(
            self.m.R * 1e3, self.m.r * 1e3, self.m.L1 * 1e3, self.m.L2 * 1e3))
        with self.busy_cursor:
            self.train_meta()
        self.timer = QtCore.QTimer(self); self.timer.timeout.connect(self.poll_state); self.timer.start(60)
        self.connect_robot()

    # ================================================================ construcción
    def _build(self):
        self.setDockOptions(QtWidgets.QMainWindow.AnimatedDocks | QtWidgets.QMainWindow.AllowTabbedDocks)
        self._menus()
        self.addToolBar(QtCore.Qt.TopToolBarArea, self._header())
        self.addToolBarBreak()
        self.tools_bar = self._toolbar(); self.addToolBar(QtCore.Qt.TopToolBarArea, self.tools_bar)
        central = QtWidgets.QWidget(objectName="central"); v = QtWidgets.QVBoxLayout(central)
        v.setContentsMargins(0, 0, 0, 0); v.setSpacing(0)
        self.view = make_view(self.m); v.addWidget(self.view, 1)
        # cinta translúcida sobre el visor: el modelo se ve detrás (Vista > Cinta de indicadores)
        self.kpi = P.KpiStrip(central); self.lbl_pose = self.kpi.pose
        central.installEventFilter(self)
        # página 0: robot Delta; página 1: robots industriales de otros mecanismos (simulación)
        self.delta_page = central
        self.pages = QtWidgets.QStackedWidget(); self.pages.addWidget(central); self.industrial = None
        self.setCentralWidget(self.pages)
        # paneles acoplables
        self.tree = P.StationTree(self.m); self.tree.visibility.connect(self._visibility)
        self.dock_tree = self._dock("Estación", self.tree, QtCore.Qt.LeftDockWidgetArea, "dock_estacion")
        self.dock_task = self._dock("Tarea", self._task_panel(), QtCore.Qt.RightDockWidgetArea, "dock_tarea")
        self.analysis = QtWidgets.QTabWidget()
        self.motion = P.MotionPlots(); self.compare = P.ComparePanel(); self.compare.run.connect(self.compare_all)
        self.motors = P.MotorPanel(); self.motors.reboot.connect(self.reboot_motor)
        self.analysis.addTab(self.motion, "Gráficas de movimiento")
        self.analysis.addTab(self.motors, "Motores y esfuerzos")
        self.analysis.addTab(self.compare, "Comparativa de métodos")
        self.analysis.addTab(self._kb_panel(), "Base de conocimiento")
        self.analysis.addTab(self._log_panel(), "Registro")
        self.dock_an = self._dock("Análisis", self.analysis, QtCore.Qt.BottomDockWidgetArea, "dock_analisis")
        self.editor = RoutineEditor(self.settings, self.m.dt)
        self.editor.load.connect(self.load_code); self.editor.analyze.connect(self.analyze_code)
        self.editor.run.connect(self.run_code); self.editor.status.connect(self.log)
        self.loaded_code = None; self.analyzed = set()     # rutinas por código ya analizadas (huella de la trayectoria)
        self.dock_code = self._dock("Editor de rutinas", self.editor, QtCore.Qt.RightDockWidgetArea, "dock_codigo")
        self.splitDockWidget(self.dock_task, self.dock_code, QtCore.Qt.Horizontal); self.dock_code.hide()
        from .vision_panel import VisionPanel
        self.vision = VisionPanel(self)
        self.vision.routine.connect(self.vision_routine); self.vision.targets.connect(self.view.set_waypoints)
        self.dock_vis = self._dock("Visión", self.vision, QtCore.Qt.BottomDockWidgetArea, "dock_vision")
        self.tabifyDockWidget(self.dock_an, self.dock_vis); self.dock_an.raise_(); self.dock_vis.hide()
        self.m_view.addSeparator()
        self.m_view.addAction(self.tools_bar.toggleViewAction())
        self.tools_bar.toggleViewAction().setText("Barra de herramientas")
        self.m_view.addAction(self.act_fold_tb)
        self.spinner = TriangleSpinner(18); self.statusBar().addPermanentWidget(self.spinner)
        self.progress = QtWidgets.QProgressBar(); self.progress.setFixedWidth(240); self.progress.hide()
        self.statusBar().addPermanentWidget(self.progress)
        self._default_state = self.saveState()
        self.tool_panel.changed.connect(self._tool_changed); self.tool_panel.state_changed.connect(self._publish_tool)
        self._tool_changed(self.tool_panel.tool)

    def _dock(self, title, w, area, name):
        d = CollapsibleDock(title, w, self); d.setObjectName(name)
        d.setFeatures(QtWidgets.QDockWidget.DockWidgetMovable | QtWidgets.QDockWidget.DockWidgetFloatable |
                      QtWidgets.QDockWidget.DockWidgetClosable)
        self.addDockWidget(area, d); self.m_view.addAction(d.toggleViewAction())
        d.collapsedChanged.connect(lambda on, n=name: self.settings.setValue(f"plegado/{n}", on))
        return d

    def _menus(self):
        mb = self.menuBar()
        f = mb.addMenu("Archivo")
        f.addAction("Exportar análisis de la rutina (CSV)…", lambda: self.export_analysis("csv"))
        f.addAction("Exportar análisis de la rutina (LaTeX .tex)…", lambda: self.export_analysis("tex"))
        f.addSeparator()
        f.addAction("Exportar base de conocimiento (CSV)…", self.export_kb)
        f.addAction("Importar base de conocimiento…", self.import_kb)
        f.addAction("Guardar captura del visor…", lambda: self.view.save_png() if hasattr(self.view, "save_png") else None)
        f.addSeparator(); f.addAction("Salir", self.close)
        self.m_view = mb.addMenu("Vista")
        self.m_view.addAction("Tema claro / oscuro", lambda: self.bt_theme.toggle(), "Ctrl+T")
        self.m_view.addAction("Restablecer distribución", self.reset_layout)
        self.m_view.addAction("Robot sólido 3D / alámbrico", self._toggle_render, "Ctrl+R")
        self.act_ribbon = self.m_view.addAction("Cinta de indicadores"); self.act_ribbon.setShortcut("Ctrl+I")
        self.act_ribbon.setCheckable(True); self.act_ribbon.toggled.connect(self._show_ribbon)
        self.m_view.addSeparator()
        r = mb.addMenu("Robot")
        r.addAction("Conectar", self.connect_robot); r.addAction("Home", self.go_home)
        r.addAction("PARO", self.emergency_stop, "Esc")
        r.addSeparator()
        self.m_robot = r
        self.m_file = f
        h = mb.addMenu("Ayuda")
        h.addAction(f"Acerca de {APP_NAME}", self.about)

    def about(self):
        from app.branding import APP_VERSION, COPYRIGHT, CONTACT
        QtWidgets.QMessageBox.about(
            self, f"Acerca de {APP_NAME}",
            f"<b>{APP_NAME}</b> versión {APP_VERSION}<br>Robots Delta y robots industriales de otros mecanismos<br>"
            "Cinemática, control y recomendación de métodos consciente de la tarea.<br><br>"
            f"{COPYRIGHT}<br><b>Solo para uso académico y no comercial</b> (PolyForm Noncommercial 1.0.0, ver LICENSE.md). "
            "Para usarlo o mejorarlo en la industria, contacte antes al autor.<br><br>"
            f"Contacto del autor: <a href='mailto:{CONTACT}'>{CONTACT}</a>")

    def _header(self):
        tb = QtWidgets.QToolBar("Barra principal"); tb.setObjectName("header"); tb.setMovable(False)
        box = QtWidgets.QFrame(objectName="header"); h = QtWidgets.QHBoxLayout(box); h.setContentsMargins(12, 6, 12, 6)
        logo = QtWidgets.QLabel(objectName="logo"); logo.setPixmap(logo_pixmap(42)); logo.setToolTip(APP_NAME)
        h.addWidget(logo); h.addSpacing(12)
        self.cb_robot = QtWidgets.QComboBox(); self.cb_robot.setMinimumWidth(210)
        self.cb_robot.setToolTip("Robot Delta (simulado o real) u otro robot industrial (simulado)")
        self._fill_robots(); self.cb_robot.currentIndexChanged.connect(self._robot_changed)
        h.addWidget(QtWidgets.QLabel("Robot")); h.addWidget(self.cb_robot); h.addSpacing(12)
        self.cb_mode = QtWidgets.QComboBox(); self.cb_mode.addItems(MODES)
        dx, mq = self.m.raw.get("dynamixel", {}), self.m.raw.get("mqtt", {})
        self.ed_port = QtWidgets.QLineEdit(dx.get("puerto", "COM3")); self.ed_port.setFixedWidth(80)
        self.ed_broker = QtWidgets.QLineEdit(self.settings.value("broker", mq.get("broker_app", mq.get("broker", "localhost")))); self.ed_broker.setFixedWidth(120)
        # todo lo que es propio del Delta va en un contenedor que se oculta con otros robots
        self.delta_bar = QtWidgets.QWidget(); hd = QtWidgets.QHBoxLayout(self.delta_bar); hd.setContentsMargins(0, 0, 0, 0)
        for w in (QtWidgets.QLabel("Conexión"), self.cb_mode, QtWidgets.QLabel("Puerto"), self.ed_port,
                  QtWidgets.QLabel("Broker"), self.ed_broker):
            hd.addWidget(w)
        b = QtWidgets.QPushButton("Conectar"); b.clicked.connect(self.connect_robot); hd.addWidget(b)
        self.lbl_conn = QtWidgets.QLabel("●  desconectado"); self.lbl_conn.setMinimumWidth(170); hd.addWidget(self.lbl_conn)
        h.addWidget(self.delta_bar)
        h.addStretch(1)
        self.bt_theme = QtWidgets.QToolButton(); self.bt_theme.setCheckable(True); self.bt_theme.setText("☾  Oscuro")
        self.bt_theme.toggled.connect(self.toggle_theme); h.addWidget(self.bt_theme)
        self.chk_torque = QtWidgets.QCheckBox("Torque"); self.chk_torque.setChecked(True)
        self.chk_torque.toggled.connect(self.toggle_torque); h.addWidget(self.chk_torque)
        self.bt_home = bh = QtWidgets.QPushButton("Home"); bh.clicked.connect(self.go_home); h.addWidget(bh)
        bs = QtWidgets.QPushButton("PARO", objectName="stop"); bs.clicked.connect(self.emergency_stop); h.addWidget(bs)
        tb.addWidget(box)
        return tb

    # ---------------------------------------------------------------- otros robots
    def _fill_robots(self, select=None):
        from delta_core.industrial import catalog
        cb = self.cb_robot; cb.blockSignals(True); cb.clear()
        cb.addItem("Robot Delta", "")
        for path, name, own in catalog():
            cb.addItem(("★ " if own else "") + name, path)
        if select:
            cb.setCurrentIndex(max(0, cb.findData(select)))
        cb.blockSignals(False)

    def reload_robots(self, select):
        self._fill_robots(select); self._robot_changed()

    def _robot_changed(self, *_):
        path = self.cb_robot.currentData()
        if self.busy:                                      # no cambiar de robot con una rutina en marcha
            self.cb_robot.blockSignals(True); self.cb_robot.setCurrentIndex(max(0, self.cb_robot.findData(getattr(self, "_robot_path", ""))))
            self.cb_robot.blockSignals(False)
            QtWidgets.QMessageBox.information(self, "Ocupado", "Espere a que termine la tarea en curso."); return
        if path:
            try:
                if self.industrial is None:
                    from .industrial import IndustrialPage
                    self.industrial = IndustrialPage(self); self.pages.addWidget(self.industrial)
                self.industrial.set_robot(path)
            except Exception as e:
                QtWidgets.QMessageBox.warning(self, "Robot no válido", f"No se pudo abrir el robot:\n{e}")
                self.cb_robot.setCurrentIndex(0); return
        elif self.industrial is not None:
            self.industrial.stop_play()
        self._robot_path = path
        self._show_delta(not path)
        self.setWindowTitle(f"{APP_NAME} · {self.cb_robot.currentText().lstrip('★ ')}")

    def _show_delta(self, on):
        """Muestra u oculta los paneles, menús y barras que solo sirven para el Delta (el PARO queda siempre)."""
        if on == (self.pages.currentIndex() == 0):
            return
        if on:
            self.pages.setCurrentIndex(0)
            for d in self._docks_open:
                d.show()
            self.tools_bar.setVisible(self._tb_open)
        else:
            self._docks_open = [d for d in self._docks() if not d.isHidden()]; self._tb_open = not self.tools_bar.isHidden()
            for d in self._docks():
                d.hide()
            self.tools_bar.hide(); self.pages.setCurrentWidget(self.industrial)
        for w in (self.delta_bar, self.chk_torque, self.bt_home):
            w.setVisible(on)
        if on:
            for a, was in self._acts_state:
                a.setEnabled(was)
        else:
            keep = ("Salir", "PARO")
            self._acts_state = [(a, a.isEnabled()) for mn in (self.m_file, self.m_view, self.m_robot) for a in mn.actions()
                                if a.text() and a.text() not in keep and not a.text().startswith("Tema")]
            for a, _ in self._acts_state:
                a.setEnabled(False)

    # ---------------------------------------------------------------- barra de herramientas
    def _toolbar(self):
        tb = QtWidgets.QToolBar("Barra de herramientas"); tb.setObjectName("herramientas"); tb.setMovable(True)
        tb.setToolButtonStyle(QtCore.Qt.ToolButtonTextBesideIcon); tb.setIconSize(QtCore.QSize(16, 16))
        st = self.style().standardIcon
        SP = QtWidgets.QStyle
        self.act_fold_tb = QtGui.QAction("«", self, checkable=True, toolTip="Plegar / desplegar la barra de herramientas")
        self.act_fold_tb.setShortcut("Ctrl+Shift+B")
        self.act_fold_tb.toggled.connect(self._fold_toolbar); tb.addAction(self.act_fold_tb)
        self._tb_actions = []

        def add(text, fn, icon=None, tip=None, menu=None):
            a = QtGui.QAction(st(icon) if icon is not None else QtGui.QIcon(), text, self)
            a.setToolTip(tip or text); a.triggered.connect(fn)
            if menu is not None:
                menu.addAction(a)
            tb.addAction(a); self._tb_actions.append(a)
            return a

        def sep():
            self._tb_actions.append(tb.addSeparator())
        # exportar
        bt = QtWidgets.QToolButton(); bt.setText("Exportar análisis"); bt.setIcon(st(SP.SP_DialogSaveButton))
        bt.setToolButtonStyle(QtCore.Qt.ToolButtonTextBesideIcon); bt.setPopupMode(QtWidgets.QToolButton.InstantPopup)
        mexp = QtWidgets.QMenu(bt)
        mexp.addAction("Datos de la rutina (.csv)…", lambda: self.export_analysis("csv"))
        mexp.addAction("Informe LaTeX (.tex)…", lambda: self.export_analysis("tex"))
        bt.setMenu(mexp); self._tb_actions.append(tb.addWidget(bt))
        sep()
        # paneles
        add("Estación", lambda: self.dock_tree.toggle(), SP.SP_FileDialogListView, "Plegar / desplegar el panel Estación")
        add("Tarea", lambda: self.dock_task.toggle(), SP.SP_FileDialogDetailedView, "Plegar / desplegar el panel Tarea")
        add("Análisis", lambda: self.dock_an.toggle(), SP.SP_FileDialogContentsView, "Plegar / desplegar el panel Análisis")
        add("Ver rutina", lambda: self.collapse_all(True), SP.SP_TitleBarMaxButton, "Pliega todos los paneles para ver la rutina en grande")
        self.act_panels = add("Paneles", self.toggle_panels, SP.SP_TitleBarNormalButton,
                              "Oculta todos los paneles o los vuelve a abrir todos")
        sep()
        # rutina
        add("Editor de rutinas", self.open_editor, SP.SP_FileIcon, "Escribir rutinas en Python")
        add("Visión", self.open_vision, SP.SP_DesktopIcon, "Visión de máquina: detectar objetos y generar la rutina del comportamiento")
        add("Colaborativo", self.open_teach, SP.SP_DialogYesButton,
            "Modo colaborativo: libere el robot, llévelo con la mano y guarde puntos para formar una trayectoria", self.m_robot)
        add("Teoría de control", self.open_control, SP.SP_MessageBoxInformation,
            "Ecuaciones, ganancias, polos, gemelo PyBullet/URDF e identificación por mínimos cuadrados", self.m_robot)
        add("Analizar", lambda: self.analyze(), SP.SP_FileDialogInfoView, "Analizar rutina y recomendar")
        add("Ejecutar", lambda: self.run_routine(), SP.SP_MediaPlay, "Ejecutar rutina")
        sep()
        # robot
        self.act_calib = add("Calibrar robot", self.open_calibration, SP.SP_BrowserReload,
                             "Calibración guiada de los MX-64 (requiere robot real: U2D2 o Raspberry Pi 5)", self.m_robot)
        self.act_calib.setEnabled(False)
        add("Modelo del robot", self.open_robot_model, SP.SP_ComputerIcon, "Cotas y modelo 3D del robot", self.m_robot)
        add("Modelo de herramienta", self.open_tool_model, SP.SP_DriveHDIcon, "Registrar una herramienta propia", self.m_robot)
        return tb

    def _fold_toolbar(self, folded):
        for a in self._tb_actions:
            a.setVisible(not folded)
        self.act_fold_tb.setText("»  Herramientas" if folded else "«")
        self.settings.setValue("barra_plegada", folded)

    def collapse_all(self, on):
        for d in self._docks():
            if d.isVisible():
                d.set_collapsed(on)

    def _docks(self):
        return (self.dock_tree, self.dock_task, self.dock_an, self.dock_code, self.dock_vis)

    def open_teach(self):
        from .teach import TeachDialog
        if getattr(self, "teach_dlg", None) is None:
            self.teach_dlg = TeachDialog(self)
        self.teach_dlg.show(); self.teach_dlg.raise_(); self.teach_dlg.activateWindow()

    def open_control(self):
        from .control_theory import ControlTheoryDialog
        if getattr(self, "control_dlg", None) is None:
            self.control_dlg = ControlTheoryDialog(self)
        else:
            self.control_dlg.sync_from_main()
        if getattr(self, "last_ctrl_log", None) is not None and self.control_dlg.log is None:
            self.control_dlg.show_log(self.last_ctrl_log, getattr(self, "last_ctrl_src", "última ejecución"))
        self.control_dlg.show(); self.control_dlg.raise_(); self.control_dlg.activateWindow()

    def _control_log(self, lg, src, met=None):
        self.last_ctrl_log, self.last_ctrl_src = lg, src
        dlg = getattr(self, "control_dlg", None)
        if dlg is not None and dlg.isVisible():
            dlg.show_log(lg, src, met)

    def open_vision(self):
        self.dock_vis.show(); self.dock_vis.set_collapsed(False); self.dock_vis.raise_()

    def vision_routine(self, code, action):
        """Código del comportamiento de visión -> editor de rutinas -> analizar o ejecutar."""
        self.open_editor(); self.editor.ed.setPlainText(code)
        if action == "editor" or self.editor.do_load() is None or self.loaded_code != code:
            return
        if action == "analizar":
            self.analyze_code(code)
        elif action == "ejecutar":
            self.run_code(code)

    def toggle_panels(self):
        """Paneles: si hay alguno abierto los cierra todos; si no, abre (y despliega) los principales."""
        main = self._docks()[:3]
        if any(d.isVisible() for d in self._docks()):
            self._open_before = [d for d in self._docks() if d.isVisible()]
            for d in self._docks():
                d.hide()
        else:
            for d in getattr(self, "_open_before", None) or main:
                d.show(); d.set_collapsed(False)
            self._open_before = None

    def open_editor(self):
        self.dock_code.show(); self.dock_code.set_collapsed(False); self.dock_code.raise_()

    def open_calibration(self):
        if not self.act_calib.isEnabled():
            return
        if self.busy:
            QtWidgets.QMessageBox.information(self, "Ocupado", "Espere a que termine la tarea en curso."); return
        from .calibration import CalibrationDialog
        if QtWidgets.QMessageBox.question(self, "Calibrar robot", "Se apagará el torque de los motores y los brazos caerán por "
                                          "su peso. Sostenga los brazos.\n¿Continuar?") != QtWidgets.QMessageBox.Yes:
            return
        self.chk_torque.blockSignals(True); self.chk_torque.setChecked(False); self.chk_torque.blockSignals(False)
        self.calib_dlg = CalibrationDialog(self); self.calib_dlg.exec(); self.calib_dlg = None

    def open_robot_model(self):
        from .model_import import RobotModelDialog
        RobotModelDialog(self).exec()

    def open_tool_model(self):
        from .model_import import ToolModelDialog
        ToolModelDialog(self).exec()

    def apply_config(self, path):
        """Cambia el modelo del robot (.toml) y reconstruye la ventana."""
        if self.busy:
            QtWidgets.QMessageBox.information(self, "Ocupado", "Espere a que termine la tarea en curso."); return
        if path:
            self.settings.setValue("config", path)
        else:
            self.settings.remove("config")
        self.log(f"Cargando modelo {path or 'de fábrica'}…")
        with self.busy_cursor:
            self.close()
            w = MainWindow(path)
            w.show()
        QtWidgets.QApplication.instance().main_window = w

    # ---------------------------------------------------------------- rutina por código
    def _set_code(self, traj):
        self.code_traj = traj
        self._schedule_feas()
        self.code_box.setVisible(traj is not None)
        if traj is not None:
            self.lbl_code.setText(f"<b>Rutina activa: código del editor</b> ({traj.duration:.2f} s, {len(traj.t)} muestras)")

    def clear_code(self):
        self._set_code(None); self.desc = None; self._preview_waypoints(); self.view.set_path(None)

    def _fingerprint(self, traj, offset):
        """Huella de la rutina por código + herramienta + ciclos y velocidad (cambiar la velocidad pide analizar de nuevo)."""
        import hashlib
        extra = "|".join(map(str, self.exec_params())).encode() if hasattr(self, "sp_rep") else b""
        return hashlib.md5(np.round(traj.p, 6).tobytes() + np.round(offset, 6).tobytes() + extra).hexdigest()

    def workspace_bounds(self):
        """Mín./máx. del TCP por eje en el espacio de trabajo actual (con la herramienta activa) [mm]."""
        key = (self.tool_panel.tool.key, tuple(np.round(self.offset, 6)))
        if getattr(self, "_ws_bounds", (None,))[0] != key:
            pts, _ = K.workspace.sample(self.m, 3000, np.random.default_rng(1))
            P = (pts + self.offset) * 1e3
            self._ws_bounds = (key, P.min(0), P.max(0))
        return self._ws_bounds[1], self._ws_bounds[2]

    def load_code(self, traj, code):
        """«Cargar rutina»: comprueba el espacio de trabajo y la deja activa (falta analizarla)."""
        plat = traj.p - self.offset
        idx = [i for i in range(0, len(plat), 5) if not K.workspace.is_reachable(self.m, plat[i])]
        if idx:
            lo, hi = self.workspace_bounds()
            P = traj.p * 1e3; bad = P[idx[0]]
            pct = 100 * len(idx) / len(range(0, len(plat), 5))
            rows = "".join(f"<tr><td><b>{a}</b></td><td align=right>{lo[k]:.0f}</td><td align=right>{hi[k]:.0f}</td>"
                           f"<td align=right>{P[:, k].min():.0f}</td><td align=right>{P[:, k].max():.0f}</td></tr>"
                           for k, a in enumerate("xyz"))
            box = QtWidgets.QMessageBox(self); box.setIcon(QtWidgets.QMessageBox.Warning); box.setWindowTitle("Rutina fuera del espacio de trabajo")
            box.setTextFormat(QtCore.Qt.RichText)
            box.setText(
                f"La rutina sale del espacio de trabajo con la herramienta <b>{self.tool_panel.tool.name}</b> "
                f"({pct:.0f} % de las muestras). Primer punto fuera: [{bad[0]:.1f}, {bad[1]:.1f}, {bad[2]:.1f}] mm "
                f"(t = {traj.t[idx[0]]:.2f} s).<br><br>"
                "<table cellspacing=6><tr><th>Eje</th><th>mín. robot</th><th>máx. robot</th><th>mín. rutina</th><th>máx. rutina</th></tr>"
                f"{rows}</table><br>Coordenadas del TCP en mm. Tenga en cuenta que el espacio de trabajo del Delta "
                "<b>no es una caja</b>: es una <b>semiesfera achatada</b> (más ancha en el centro de su altura y más estrecha "
                "arriba y abajo), así que un punto puede estar dentro de estos límites y aun así quedar fuera. Ajuste la rutina "
                "(centro, radio o alturas) y vuelva a cargarla.<br><br>Para verlo, active <b>Espacio de trabajo</b> en el panel "
                "<b>Estación</b>.")
            bshow = box.addButton("Mostrar espacio de trabajo", QtWidgets.QMessageBox.ActionRole)
            box.addButton(QtWidgets.QMessageBox.Close); box.exec()
            if box.clickedButton() is bshow:
                self.dock_tree.show(); self.dock_tree.set_collapsed(False)
                self.tree.nodes["espacio"].setCheckState(0, QtCore.Qt.Checked)
            self.editor.set_state("✗ No cargada: la rutina sale del espacio de trabajo", style.BAD)
            self.view.set_path(traj.p)
            return False
        self._set_code(traj); self.loaded_code = code
        self.desc = None; self.view.set_path(traj.p)
        fp = self._fingerprint(traj, self.offset)
        done = fp in self.analyzed
        self.editor.set_state(f"✓ Rutina cargada ({traj.duration:.2f} s). " +
                              ("Ya fue analizada: puede ejecutarla." if done else "Ahora pulse «Analizar rutina y recomendar»."),
                              style.OK)
        self.log(f"Rutina por código cargada: {traj.duration:.2f} s, {len(traj.t)} muestras, dentro del espacio de trabajo")
        return True

    def _check_loaded(self, code):
        if self.code_traj is None or self.loaded_code is None:
            QtWidgets.QMessageBox.information(self, "Editor de rutinas", "Primero pulse «Cargar rutina»."); return False
        if code != self.loaded_code:
            QtWidgets.QMessageBox.information(self, "Editor de rutinas", "El código cambió desde que se cargó. "
                                              "Pulse «Cargar rutina» otra vez."); return False
        return True

    def analyze_code(self, code):
        if not self._check_loaded(code):
            return
        self.analyze()
        if self.desc is not None:
            self.analyzed.add(self._fingerprint(self.code_traj, self.offset))
            self.editor.set_state("✓ Rutina analizada: ya puede ejecutarla las veces que quiera.", style.OK)

    def run_code(self, code):
        if not self._check_loaded(code):
            return
        if self._fingerprint(self.code_traj, self.offset) not in self.analyzed:
            QtWidgets.QMessageBox.warning(self, "Ejecutar rutina", "Esta rutina no se ha analizado con estos ciclos y esta velocidad.\n"
                                          "Pulse «Analizar rutina y recomendar» al menos una vez antes de ejecutarla.")
            return
        if self.desc is None:
            self.analyze()
        self.run_routine()

    def export_context(self):
        total, _est, unknown = self.payloads()
        tool = self.tool_panel.tool
        src = MODES[self.cb_mode.currentIndex()]
        filas = [["Rutina", self.traj_tcp.name, ""], ["Herramienta", tool.name, ""],
                 ["Offset del TCP (x, y, z)", ", ".join(f"{v + 0.0:.1f}" for v in tool.tcp_offset * 1e3), "mm"],
                 ["Carga útil", self.sp_payload.value(), "g"], ["Carga conocida por el modelo", self.chk_known.isChecked(), ""],
                 ["Tolerancia pedida", self.sp_tol.value(), "mm"], ["Arranque en frío", self.chk_cold.isChecked(), ""],
                 ["Cinemática elegida", self.cb_solver.currentText(), ""], ["Control elegido", self.cb_ctrl.currentText(), ""],
                 ["Conexión", src, ""], ["Ejecutada", self.last_met is not None, ""]]
        info = dict(filas=filas, herramienta=tool.name, fuente=src, tolerancia_mm=self.sp_tol.value(),
                    solver=self.cb_solver.currentData(), controlador=self.cb_ctrl.currentData(),
                    cinematica_nombre=self.cb_solver.currentText(), control_nombre=self.cb_ctrl.currentText())
        return dict(traj=self.traj_tcp, desc=self.desc, rec=self.rec, met=self.last_met, meas=self.last_meas,
                    esf=self.last_esf, model=self.m, info=info)

    def export_analysis(self, fmt):
        if self.traj_tcp is None:
            QtWidgets.QMessageBox.information(self, "Exportar", "Primero analice o ejecute una rutina."); return
        name = time.strftime("%Y%m%d_%H%M%S") + "_" + str(self.traj_tcp.params.get("kind", "rutina"))
        if fmt == "csv":
            f1, f2 = "CSV para Excel en español (; y coma decimal) (*.csv)", "CSV internacional (, y punto decimal) (*.csv)"
            path, flt = QtWidgets.QFileDialog.getSaveFileName(self, "Exportar datos de la rutina", f"{name}.csv", f"{f1};;{f2}")
            if not path:
                return
            with self.busy_cursor:
                EXP.to_csv(path, self.export_context(), *((";", ",") if flt != f2 else (",", ".")))
            self.log(f"CSV exportado por secciones: {path}"); return
        from .report_dialog import ReportDialog
        dlg = ReportDialog(self, self.settings, f"{name}.tex")
        if dlg.exec() != QtWidgets.QDialog.Accepted:
            return
        with self.busy_cursor:
            path, missing = EXP.to_tex(dlg.path, self.export_context(), dlg.fields(), copy_assets=dlg.copy_assets())
        folder = os.path.dirname(path)
        msg = (f"Informe guardado en:\n{path}\n\nPara compilarlo:\n"
               "  1. Compilador de LaTeX: pdfLaTeX.\n"
               "  2. Deje en la misma carpeta que el .tex los archivos\n"
               "       Delta_Marca_Agua.pdf  (marca de agua)\n       Delta_Icono.pdf  (portada y encabezado)\n"
               "     Si compila en otro equipo o Compilador de LaTeX, súbalos junto al .tex.\n"
               "  3. Compile dos veces para que salgan el índice y «Página X de Y».")
        if missing:
            msg += "\n\nFaltan en la carpeta: " + ", ".join(missing) + f"\n(cópielos de {EXP.LATEX_ASSETS})."
        else:
            msg += f"\n\nLos dos PDF ya se copiaron en {folder}."
        QtWidgets.QMessageBox.information(self, "Informe LaTeX", msg)
        self.log(f"Informe LaTeX exportado: {path}")

    # ---------------------------------------------------------------- panel de tarea
    def _task_panel(self):
        w = QtWidgets.QWidget(); v = QtWidgets.QVBoxLayout(w); v.setContentsMargins(6, 6, 6, 6)
        self.task_tabs = QtWidgets.QTabWidget()
        self.task_tabs.addTab(scroll(self._tab_routine()), "Rutina")
        self.task_tabs.addTab(self._tab_reco(), "Recomendación")
        self.tool_panel = P.ToolPanel(self.m.h_brida)
        self.task_tabs.addTab(scroll(self.tool_panel), "Herramienta")
        self.task_tabs.addTab(scroll(self._tab_jog()), "Manual")
        v.addWidget(self.task_tabs, 1)
        ge = QtWidgets.QGroupBox("Ejecución (el operario decide)"); g = QtWidgets.QGridLayout(ge)
        self.cb_solver, self.cb_ctrl = QtWidgets.QComboBox(), QtWidgets.QComboBox()
        for k in K.ORDER:
            self.cb_solver.addItem(K.REGISTRY[k].name, k)
        for k in control.ORDER:
            self.cb_ctrl.addItem(control.CONTROLLERS[k].name, k)
        g.addWidget(QtWidgets.QLabel("Cinemática"), 0, 0); g.addWidget(self.cb_solver, 0, 1)
        g.addWidget(QtWidgets.QLabel("Control"), 1, 0); g.addWidget(self.cb_ctrl, 1, 1)
        bu = QtWidgets.QPushButton("Usar recomendación"); bu.clicked.connect(self.use_recommendation)
        bv = QtWidgets.QPushButton("Verificar en gemelo"); bv.clicked.connect(self.compare_all)
        self.bt_run = QtWidgets.QPushButton("▶  Ejecutar rutina", objectName="primary"); self.bt_run.clicked.connect(self.run_routine)
        g.addWidget(bu, 2, 0); g.addWidget(bv, 2, 1); g.addWidget(self.bt_run, 3, 0, 1, 2)
        g.setColumnStretch(1, 1)
        v.addWidget(ge)
        w.setMinimumWidth(380)
        return w

    def _tab_routine(self):
        w = QtWidgets.QWidget(); v = QtWidgets.QVBoxLayout(w)
        gb = QtWidgets.QGroupBox("Rutina del TCP"); f = QtWidgets.QFormLayout(gb)
        self.cb_kind = QtWidgets.QComboBox()
        for k in trajectory.EDITABLE:
            self.cb_kind.addItem(trajectory.ROUTINES[k][0], k)
        self.cb_kind.currentIndexChanged.connect(self._rebuild_fields)
        f.addRow("Tipo", self.cb_kind)
        self.code_box = QtWidgets.QFrame(objectName="reco"); hc = QtWidgets.QHBoxLayout(self.code_box)
        self.lbl_code = QtWidgets.QLabel(wordWrap=True); hc.addWidget(self.lbl_code, 1)
        bq = QtWidgets.QToolButton(text="Quitar"); bq.clicked.connect(self.clear_code); hc.addWidget(bq)
        self.code_box.hide(); f.addRow(self.code_box)
        self.fields_box = QtWidgets.QWidget(); self.fields_form = QtWidgets.QFormLayout(self.fields_box)
        self.fields_form.setContentsMargins(0, 0, 0, 0); f.addRow(self.fields_box)
        self.wp = P.WaypointEditor(); self.wp.capture.connect(self._capture_point)
        self.wp.changed.connect(self._preview_waypoints); self.wp.changed.connect(self._schedule_feas); f.addRow(self.wp)
        v.addWidget(gb)
        v.addWidget(self._exec_group())
        gc = QtWidgets.QGroupBox("Condiciones"); fc = QtWidgets.QFormLayout(gc)
        self.sp_payload = QtWidgets.QDoubleSpinBox(suffix=" g", decimals=0, maximum=1500)
        self.chk_known = QtWidgets.QCheckBox("El modelo conoce la carga"); self.chk_known.setChecked(True)
        self.sp_tol = QtWidgets.QDoubleSpinBox(suffix=" mm", decimals=1, minimum=0.1, maximum=50, value=2.0)
        self.chk_cold = QtWidgets.QCheckBox("Arranque en frío (estado inicial incierto)")
        self.sp_payload.valueChanged.connect(self._schedule_feas)
        fc.addRow("Carga útil", self.sp_payload); fc.addRow("", self.chk_known)
        fc.addRow("Tolerancia", self.sp_tol); fc.addRow("", self.chk_cold)
        v.addWidget(gc)
        gp = QtWidgets.QGroupBox("Prioridades del operario (pesos de la ecuación 1)"); fp = QtWidgets.QGridLayout(gp)
        self.sliders = {}
        for i, (k, lbl) in enumerate(recommender.CRITERIA.items()):
            s = QtWidgets.QSlider(QtCore.Qt.Horizontal); s.setRange(0, 100); s.setValue(int(recommender.DEFAULT_WEIGHTS[k] * 100))
            val = QtWidgets.QLabel(str(s.value())); val.setFixedWidth(28)
            s.valueChanged.connect(lambda x, val=val: val.setText(str(x))); s.sliderReleased.connect(self.rerank)
            fp.addWidget(QtWidgets.QLabel(lbl), i, 0); fp.addWidget(s, i, 1); fp.addWidget(val, i, 2)
            self.sliders[k] = s
        v.addWidget(gp)
        b = QtWidgets.QPushButton("Analizar rutina y recomendar", objectName="primary"); b.clicked.connect(self.analyze)
        v.addWidget(b); v.addStretch(1)
        self._rebuild_fields()
        return w

    # ---------------------------------------------------------------- ciclos y velocidad
    def _exec_group(self):
        ge = QtWidgets.QGroupBox("Ejecución: ciclos y velocidad"); fe = QtWidgets.QFormLayout(ge)
        self.sp_rep = QtWidgets.QSpinBox(minimum=1, maximum=trajectory.MAX_REPETICIONES, value=1)
        self.sp_rep.setSuffix(" ciclo(s)")
        self.sp_rep.setToolTip("Veces que se repite la rutina. Si la rutina no termina donde empezó, "
                               "se agrega un tramo suave de regreso al inicio entre ciclos.")
        self.sl_vel = QtWidgets.QSlider(QtCore.Qt.Horizontal); self.sl_vel.setRange(10, int(feasibility.K_MAX * 100))
        self.sl_vel.setSingleStep(5); self.sl_vel.setPageStep(25); self.sl_vel.setValue(100)
        self.sl_vel.setToolTip("Más velocidad = menos tiempo. El robot no deja pasar del máximo que pueden dar "
                               "los MX-64 (par y velocidad, con 15 % de margen).")
        self.lbl_vel = QtWidgets.QLabel("100 %"); self.lbl_vel.setFixedWidth(46)
        b = QtWidgets.QToolButton(text="Máx."); b.setToolTip("Poner la velocidad en el máximo alcanzable")
        b.clicked.connect(self._vel_to_max)
        h = QtWidgets.QHBoxLayout(); h.addWidget(self.sl_vel, 1); h.addWidget(self.lbl_vel); h.addWidget(b)
        self.lbl_time = P.wrap_label(name="muted"); self.lbl_feas = P.wrap_label()
        fe.addRow("Ciclos", self.sp_rep); fe.addRow("Velocidad", h); fe.addRow(self.lbl_time); fe.addRow(self.lbl_feas)
        self.feas = None; self._feas_key = None
        self._feas_timer = QtCore.QTimer(self, singleShot=True, interval=400, timeout=self._update_feasibility)
        self.sp_rep.valueChanged.connect(self._show_exec)
        self.sl_vel.valueChanged.connect(self._show_exec)
        self.sl_vel.sliderReleased.connect(self._clamp_vel)
        return ge

    def exec_params(self):
        return self.sp_rep.value(), self.sl_vel.value() / 100.0

    def _schedule_feas(self, *_):
        if hasattr(self, "_feas_timer"):
            self._feas_timer.start()

    def _base_traj(self):
        """Rutina de la plataforma a 100 % y un ciclo (para el análisis de velocidad)."""
        if self.code_traj is not None:
            tcp = self.code_traj
        else:
            kind, params = self.routine_params(base=True)
            tcp = trajectory.build(kind, dt=self.m.dt, **params)
        return trajectory.shift(tcp, self.offset)

    def speed_check(self):
        """Factor de velocidad máximo de la rutina actual (en caché)."""
        base = self._base_traj()
        total = self.payloads()[0]
        import hashlib
        key = hashlib.md5(np.round(base.p[::4], 5).tobytes() + f"{total:.4f}".encode()).hexdigest()
        if key != self._feas_key:
            self.feas = feasibility.speed_limit(self.m, base, total); self._feas_key = key
        return base, self.feas

    def _update_feasibility(self):
        try:
            self.speed_check()
        except Exception:
            self.feas = None
        self._show_exec()

    def _show_exec(self, *_):
        rep, vel = self.exec_params()
        self.lbl_vel.setText(f"{vel * 100:.0f} %")
        f = self.feas
        if f is None:
            self.lbl_time.setText(""); self.lbl_feas.setText(""); return
        tc = f["t_base"] / vel
        total = tc * rep
        self.lbl_time.setText(f"Duración por ciclo: {f['t_base']:.2f} s a 100 % → <b>{tc:.2f} s</b> a {vel * 100:.0f} %"
                              + (f" · {rep} ciclos ≈ {total:.1f} s (más los regresos al inicio)" if rep > 1 else ""))
        ids = list(getattr(self.robot, "ids", []) or self.m.raw.get("dynamixel", {}).get("ids", [1, 2, 3]))
        txt = feasibility.explain(f, ids)
        if vel > f["k_max"] * 1.005:
            self.lbl_feas.setText(f"<span style='color:{style.BAD}'>✗ El robot no alcanza esta velocidad. {txt}.</span>")
        elif vel > 0.9 * f["k_max"]:
            self.lbl_feas.setText(f"<span style='color:{style.WARN}'>⚠ Cerca del límite. {txt}.</span>")
        else:
            self.lbl_feas.setText(f"<span style='color:{style.OK}'>✓ Alcanzable. {txt}.</span>")

    def _clamp_vel(self):
        if self.feas and self.sl_vel.value() / 100 > self.feas["k_max"] * 1.005:
            self.sl_vel.setValue(max(10, int(self.feas["k_max"] * 100)))
            self.log(f"Velocidad limitada al {self.sl_vel.value()} %: {feasibility.explain(self.feas)}")

    def _vel_to_max(self):
        self._update_feasibility()
        if self.feas:
            self.sl_vel.setValue(max(10, int(self.feas["k_max"] * 100)))

    def _tab_reco(self):
        w = QtWidgets.QWidget(); v = QtWidgets.QVBoxLayout(w); v.setContentsMargins(6, 6, 6, 6)
        card = QtWidgets.QFrame(objectName="reco"); vc = QtWidgets.QVBoxLayout(card)
        vc.addWidget(QtWidgets.QLabel("RECOMENDACIÓN DEL ROBOT", objectName="kpilbl"))
        self.lbl_rec_title = P.wrap_label("Analice una rutina para recibir una recomendación", "h2")
        self.lbl_rec_sub = P.wrap_label(name="muted")
        self.txt_reasons = P.wrap_label(); self.txt_reasons.setTextFormat(QtCore.Qt.RichText)
        for x in (self.lbl_rec_title, self.lbl_rec_sub, self.txt_reasons):
            vc.addWidget(x)
        sp = QtWidgets.QSplitter(QtCore.Qt.Vertical)
        sp.addWidget(scroll(card))
        self.tb_rank = P.table(["#", "Cinemática", "Control", "Error RMS [mm]", "Error máx [mm]", "Cómputo [µs]",
                                "Energía [A²·s]", "Jerk [m/s³]", "Afinidad [%]", "Alertas"], 9)
        self.tb_rank.itemSelectionChanged.connect(self._rank_selected)
        self.tb_desc = P.table(["Descriptor φ", "Valor"], 0)
        tabs = QtWidgets.QTabWidget(); tabs.addTab(self.tb_rank, "Ranking (25 combinaciones)"); tabs.addTab(self.tb_desc, "Descriptores φ")
        sp.addWidget(tabs); sp.setSizes([330, 300])
        v.addWidget(sp)
        return w

    def _tab_jog(self):
        w = QtWidgets.QWidget(); v = QtWidgets.QVBoxLayout(w)
        ga = QtWidgets.QGroupBox("Espacio articular"); fa = QtWidgets.QFormLayout(ga)
        self.sp_q = []
        for i in range(3):
            s = QtWidgets.QDoubleSpinBox(suffix=" °", decimals=2)
            s.setRange(math.degrees(self.m.q_min), math.degrees(self.m.q_max)); s.setValue(math.degrees(self.m.theta_cad))
            fa.addRow(f"θ{i + 1}", s); self.sp_q.append(s)
        h = QtWidgets.QHBoxLayout()
        b1 = QtWidgets.QPushButton("Calcular FK"); b1.clicked.connect(self._jog_fk)
        b2 = QtWidgets.QPushButton("Mover", objectName="primary"); b2.clicked.connect(self.jog_joint)
        h.addWidget(b1); h.addWidget(b2); fa.addRow(h)
        gc = QtWidgets.QGroupBox("Espacio cartesiano (TCP de la herramienta)"); fc = QtWidgets.QFormLayout(gc)
        self.sp_p = []
        for lbl, val, lo, hi in [("X", 0, -150, 150), ("Y", 0, -150, 150), ("Z", -300, -480, -170)]:
            s = QtWidgets.QDoubleSpinBox(suffix=" mm", decimals=1); s.setRange(lo, hi); s.setValue(val)
            fc.addRow(lbl, s); self.sp_p.append(s)
        self.sp_speed = QtWidgets.QDoubleSpinBox(suffix=" mm/s", decimals=0, minimum=5, maximum=400, value=80)
        fc.addRow("Velocidad", self.sp_speed)
        h2 = QtWidgets.QHBoxLayout()
        b3 = QtWidgets.QPushButton("Calcular IK"); b3.clicked.connect(self._jog_ik)
        b4 = QtWidgets.QPushButton("Mover", objectName="primary"); b4.clicked.connect(self.jog_cart)
        h2.addWidget(b3); h2.addWidget(b4); fc.addRow(h2)
        self.lbl_jog = P.wrap_label(name="muted")
        info = P.wrap_label(
            "Geometría del CAD: R = {:.2f} mm, r = {:.2f} mm, L1 = {:.1f} mm, L2 = {:.1f} mm. Pose del CAD: θ = {:.0f}°. "
            "Límites: θ ∈ [{:.0f}°, {:.0f}°], z de la plataforma ∈ [{:.0f}, {:.0f}] mm, rótula ≤ {:.0f}°.".format(
                self.m.R * 1e3, self.m.r * 1e3, self.m.L1 * 1e3, self.m.L2 * 1e3, math.degrees(self.m.theta_cad),
                math.degrees(self.m.q_min), math.degrees(self.m.q_max), self.m.z_min * 1e3, self.m.z_max * 1e3,
                math.degrees(self.m.rotula_max)), "muted")
        for x in (ga, gc, self.lbl_jog, info):
            v.addWidget(x)
        v.addStretch(1)
        return w

    def _kb_panel(self):
        w = QtWidgets.QWidget(); v = QtWidgets.QVBoxLayout(w); v.setContentsMargins(6, 6, 6, 6)
        self.lbl_kb = P.wrap_label(name="muted"); v.addWidget(self.lbl_kb)
        h = QtWidgets.QHBoxLayout()
        b1 = QtWidgets.QPushButton("Reentrenar meta-modelo", objectName="primary"); b1.clicked.connect(self.train_meta)
        self.sp_ngen = QtWidgets.QSpinBox(minimum=1, maximum=2000, value=30)
        b2 = QtWidgets.QPushButton("Generar rutinas simuladas"); b2.clicked.connect(self.generate_kb)
        b3 = QtWidgets.QPushButton("Evaluar recomendador"); b3.clicked.connect(self.evaluate_recommender)
        b4 = QtWidgets.QPushButton("Exportar CSV"); b4.clicked.connect(self.export_kb)
        b5 = QtWidgets.QPushButton("Importar base…"); b5.clicked.connect(self.import_kb)
        for x in (b1, QtWidgets.QLabel("N ="), self.sp_ngen, b2, b3, b4, b5):
            h.addWidget(x)
        h.addStretch(1); v.addLayout(h)
        sp = QtWidgets.QSplitter(QtCore.Qt.Horizontal)
        self.pl_imp = P.plot("Importancia de los descriptores (error previsto con MPC)", xlabel="importancia relativa")
        self.txt_eval = QtWidgets.QPlainTextEdit(readOnly=True); self.txt_eval.setPlaceholderText("Resultado de la evaluación")
        sp.addWidget(self.pl_imp); sp.addWidget(self.txt_eval); sp.setSizes([700, 400])
        v.addWidget(sp, 1)
        return w

    def _log_panel(self):
        w = QtWidgets.QWidget(); v = QtWidgets.QVBoxLayout(w); v.setContentsMargins(6, 6, 6, 6)
        self.txt_log = QtWidgets.QPlainTextEdit(readOnly=True); v.addWidget(self.txt_log, 1)
        h = QtWidgets.QHBoxLayout()
        self.chk_pub = QtWidgets.QCheckBox("Publicar recomendación, herramienta y resultados en MQTT (Node-RED)")
        self.chk_pub.setChecked(True); h.addWidget(self.chk_pub)
        self.chk_nodered = QtWidgets.QCheckBox("Aceptar rutinas de Node-RED (sin pedir confirmación)")
        self.chk_nodered.setToolTip("Con esta casilla activa, una orden en <prefijo>/app/rutina mueve el robot sin diálogo.\n"
                                    "Actívela solo con la zona de trabajo despejada.")
        self.chk_nodered.setChecked(self.settings.value("nodered", False, type=bool))
        self.chk_nodered.toggled.connect(lambda on: self.settings.setValue("nodered", on))
        h.addWidget(self.chk_nodered)
        b = QtWidgets.QPushButton("Conectar solo MQTT"); b.clicked.connect(self.connect_mqtt_only); h.addWidget(b)
        h.addStretch(1); v.addLayout(h)
        return w

    # ================================================================ distribución y tema
    def _restore(self):
        geo = self.settings.value("geometry"); state = self.settings.value("state")
        if geo is not None:
            self.restoreGeometry(geo)
        else:
            scr = QtGui.QGuiApplication.primaryScreen().availableGeometry()
            self.resize(int(scr.width() * 0.92), int(scr.height() * 0.9))
            self._size_docks(scr.width(), scr.height())
        if state is not None:
            self.restoreState(state, LAYOUT_VERSION)
        for d in self._docks():
            if str(self.settings.value(f"plegado/{d.objectName()}", "false")).lower() == "true" and d.isVisible():
                QtCore.QTimer.singleShot(0, lambda d=d: d.set_collapsed(True))
        on = str(self.settings.value("cinta", "true")).lower() == "true"
        self.act_ribbon.setChecked(on); self._show_ribbon(on)
        if str(self.settings.value("barra_plegada", "false")).lower() == "true":
            self.act_fold_tb.setChecked(True)
        if self.settings.value("theme", "claro") == "oscuro":
            self.bt_theme.setChecked(True)
        self.view.set_render_mode(self.settings.value("render", "solido"))
        if hasattr(self.view, "act_solid"):
            self.view.act_solid.toggled.connect(lambda on: self.settings.setValue("render", "solido" if on else "alambrico"))

    def eventFilter(self, obj, ev):
        if obj is self.delta_page and ev.type() in (QtCore.QEvent.Resize, QtCore.QEvent.Show):
            self._place_ribbon()
        return super().eventFilter(obj, ev)

    def _place_ribbon(self):
        c = self.delta_page; h = self.kpi.sizeHint().height()
        self.kpi.setGeometry(0, c.height() - h, c.width(), h); self.kpi.raise_()

    def _show_ribbon(self, on):
        self.kpi.setVisible(on); self.settings.setValue("cinta", on)
        if on:
            self._place_ribbon()

    def _toggle_render(self):
        if hasattr(self.view, "act_solid") and self.view.act_solid.isEnabled():
            self.view.act_solid.toggle()

    def _size_docks(self, W, H):
        self.resizeDocks([self.dock_tree, self.dock_task], [int(W * 0.14), int(W * 0.30)], QtCore.Qt.Horizontal)
        self.resizeDocks([self.dock_an], [int(H * 0.30)], QtCore.Qt.Vertical)

    def reset_layout(self):
        for d in self._docks():
            d.set_collapsed(False)
        self.restoreState(self._default_state)
        self._size_docks(self.width(), self.height())

    def toggle_theme(self, dark):
        name = "oscuro" if dark else "claro"
        style.apply(QtWidgets.QApplication.instance(), name)
        self.bt_theme.setText("☀  Claro" if dark else "☾  Oscuro")
        P.retheme(); self.view.apply_theme()
        if self.industrial is not None:
            self.industrial.apply_theme()
        self.settings.setValue("theme", name)
        self.view.set_q(self.q_display)

    def _visibility(self, key, on):
        if key == "espacio" and on and not self._ws_loaded:
            pts, _ = K.workspace.sample(self.m, 2000, np.random.default_rng(0))
            off = self.tool_panel.tool.tcp_offset
            self.view.set_workspace(pts + off); self._ws_loaded = True
        self.view.set_visible(key, on)

    # ================================================================ utilidades
    def log(self, msg):
        if hasattr(self, "txt_log"):
            self.txt_log.appendPlainText(f"[{time.strftime('%H:%M:%S')}] {msg}")
        self.statusBar().showMessage(msg.splitlines()[0][:160], 8000)

    def _start(self, worker, on_done, label, on_fail=None):
        if self.busy:
            QtWidgets.QMessageBox.information(self, "Ocupado", "Espere a que termine la tarea en curso."); return False
        self.busy, self.worker = True, worker
        self.progress.setValue(0); self.progress.setFormat(label + " %p%"); self.progress.show()
        self.busy_cursor.begin(); self.spinner.start()
        worker.progress.connect(lambda f, t: (self.progress.setValue(int(f * 100)), self.statusBar().showMessage(t)))
        worker.state.connect(self._on_state); worker.log.connect(self.log)

        def fin(res):
            self.busy = False; self.progress.hide(); self.busy_cursor.end(); self.spinner.stop(); on_done(res)

        def fail(msg):
            self.busy = False; self.progress.hide(); self.busy_cursor.end(); self.spinner.stop(); self.view.stop_trace(); self.log(f"ERROR: {msg}")
            if on_fail is not None:
                on_fail(msg)
            else:
                QtWidgets.QMessageBox.warning(self, "No se completó", msg)
        worker.done.connect(fin); worker.failed.connect(fail); worker.start()
        return True

    @property
    def offset(self):
        return self.tool_panel.tool.tcp_offset

    def _on_state(self, s):
        self.q_display = np.array(s["q"]); self._show_pose(self.q_display, np.array(s["p"]) if "p" in s else None)

    def _show_pose(self, q, p=None):
        self.view.set_q(q)
        p = fk_closed(self.m, q) if p is None else p
        if p is not None:
            tcp = (np.asarray(p) + self.offset) * 1e3 + 0.0
            self.lbl_pose.setText("θ = [{:.1f}, {:.1f}, {:.1f}]°     TCP = [{:.1f}, {:.1f}, {:.1f}] mm     κ(J) = {:.2f}".format(
                *np.degrees(q), *tcp, K.geometry.condition_number(self.m, p, q)))

    # ================================================================ herramienta
    def _tool_changed(self, tool):
        QtCore.QTimer.singleShot(0, self._schedule_feas)
        self.view.set_tool(tool); self.tree.set_tool_name(tool.name)
        if self._ws_loaded:
            self._ws_loaded = False
            if self.tree.nodes["espacio"].checkState(0) == QtCore.Qt.Checked:
                self._visibility("espacio", True)
        self._publish_tool(tool)
        if self.traj_tcp is not None:
            self.desc = None

    def _publish_tool(self, tool):
        # Con la Raspberry Pi se envía siempre: la Pi mueve los AX-12A del brazo 3 GDL con estos ángulos
        if self.link and (self.chk_pub.isChecked() or self.remote):
            self.link.publish("herramienta", tool.to_dict(), retain=True)

    # ================================================================ conexión
    def connect_robot(self):
        if self.busy:
            return
        mode = self.cb_mode.currentIndex()
        self.disconnect_robot()
        self.busy_cursor.begin(); QtWidgets.QApplication.processEvents()
        try:
            self._connect(mode)
        finally:
            self.busy_cursor.end()

    def _connect(self, mode):
        try:
            if mode == 0:
                self.robot = SimRobot(self.m); self.robot.connect(); self._conn("●  gemelo digital", style.OK)
            elif mode == 1:
                self.m.raw.setdefault("dynamixel", {})["puerto"] = self.ed_port.text().strip()
                self.robot = DynamixelRobot(self.m); self.robot.connect(); self._conn(f"●  MX-64 en {self.ed_port.text()}", style.OK)
            else:
                self._connect_mqtt(); self.robot = None; self._conn(f"●  Pi 5 vía {self.ed_broker.text()}", style.OK)
            if mode != 2 and (self.chk_pub.isChecked() or self.chk_nodered.isChecked()):
                try:
                    self._connect_mqtt(quiet=True)
                except Exception:
                    pass
            self.log(f"Conectado: {MODES[mode]}")
            self.act_calib.setEnabled(mode in (1, 2))
        except Exception as e:
            self.robot = None; self._conn("●  sin conexión", style.BAD); self.act_calib.setEnabled(False)
            self.log(f"No se pudo conectar ({MODES[mode]}): {e}")

    def _connect_mqtt(self, quiet=False):
        if self.link:
            return
        mq = self.m.raw.get("mqtt", {})
        link = MqttLink(self.ed_broker.text().strip() or "localhost", mq.get("puerto", 1883), mq.get("prefijo", "celda/delta"),
                        on_message=self.bridge)
        for t in SUBS:
            link.subscribe(t)
        link.connect(timeout=2.0 if quiet else 5.0)
        self.link = link
        self.settings.setValue("broker", link.host)
        self.log(f"MQTT conectado a {link.host}:{link.port} (prefijo {link.prefix})")
        self._publish_tool(self.tool_panel.tool)

    def connect_mqtt_only(self):
        try:
            self._connect_mqtt()
        except Exception as e:
            self.log(f"MQTT: {e}")

    def disconnect_robot(self):
        if self.robot is not None:
            try:
                self.robot.close()
            except Exception:
                pass
        self.robot = None
        if self.link:
            self.link.close(); self.link = None

    def _conn(self, txt, color):
        self.lbl_conn.setText(txt); self.lbl_conn.setStyleSheet(f"color: {color}; font-weight: 600;")

    @property
    def remote(self):
        return self.cb_mode.currentIndex() == 2 and self.link is not None

    def poll_state(self):
        if self.robot is None:
            return
        if not self.busy:
            try:
                q, _, _ = self.robot.read()
                if self.robot.is_real or np.max(np.abs(q - self.q_display)) > 1e-6:
                    self.q_display = q; self._show_pose(q)
                    if self.link and self.chk_pub.isChecked() and not self.remote:
                        self.link.publish("state", dict(q=q, p=fk_closed(self.m, q), tau=[0, 0, 0], ocupado=False, modo="app"))
            except Exception as e:
                self.log(f"Lectura: {e}")
        try:                                   # telemetría en caché: no toca el bus durante una rutina
            tel = self.robot.telemetry()
            self.motors.update_telemetry(tel)
            if self.link and self.chk_pub.isChecked() and not self.remote:
                self._tel_n = getattr(self, "_tel_n", 0) + 1
                if self._tel_n % 3 == 0:
                    self.link.publish("telemetria", dict(t=time.time(), motores=tel, fuente="app"))
        except Exception:
            pass

    def on_mqtt(self, sub, msg):
        if sub == "calibracion":
            if self.calib_dlg is not None:
                self.calib_dlg.on_reply(msg)
            elif msg.get("guardado"):
                self.log(f"Calibración guardada en la Pi: {msg}")
            return
        if sub == "app/rutina":
            self.run_external(msg); return
        if sub == "state" and self.remote:
            q = np.array(msg.get("q", self.q_display)); self.q_display = q
            self.remote_busy = bool(msg.get("ocupado", False))
            self._show_pose(q, np.array(msg["p"]) if msg.get("p") else None)
        elif sub == "telemetria" and self.remote and msg.get("motores"):
            self.motors.update_telemetry(msg["motores"], msg.get("t"))
        elif sub == "alarma":
            self.log(f"⚠ ALARMA {msg.get('nivel', '')}: {msg.get('motivo', msg)}")
            if msg.get("nivel") == "paro":
                self.motors.lbl_alert.setText("⛔ " + str(msg.get("motivo"))); self.motors.lbl_alert.setStyleSheet(f"color: {style.BAD};")
        elif sub == "status" and self.remote:
            on = bool(msg.get("online"))
            self._conn(f"●  Pi 5 vía {self.ed_broker.text()}" if on else "●  Pi 5 fuera de línea", style.OK if on else style.BAD)
            self.log("Raspberry Pi en línea" if on else "La Raspberry Pi se desconectó del broker")
            if not on and self.pending_order is not None:
                self._ack(self.pending_order, "fallida", motivo="La Raspberry Pi se desconectó"); self.pending_order = None
        elif sub == "ejecucion" and self.remote:
            if msg.get("esfuerzo"):
                self.motors.show_stress(msg["esfuerzo"], msg); self.last_esf = msg["esfuerzo"]
            self._save_exec(msg)
            if msg.get("abortada") and self.pending_order is not None:
                self._ack(self.pending_order, "fallida", motivo=msg.get("motivo")); self.pending_order = None
        elif sub == "result" and self.remote:
            if self.pending_order is not None:
                self._ack(self.pending_order, "terminada", metricas=msg.get("metricas"),
                          solver=msg.get("solver"), controlador=msg.get("controlador")); self.pending_order = None
            met = msg.get("metricas", {})
            if msg.get("control_log"):
                self._control_log(executor.control_log_arrays(msg["control_log"]),
                                  "robot real (Pi)" if msg.get("fuente") == "real" else "Pi simulada", met)
            self.log(f"Resultado desde la Pi: {msg.get('solver')} + {msg.get('controlador')} → RMS {met.get('rms_mm', float('nan')):.2f} mm")
            self._kpi_measured(met)
            if msg.get("descriptores"):
                self.kb.add_benchmark(msg.get("fuente", "real"), msg.get("rutina", {}), msg["descriptores"],
                                      {"controllers": {msg["controlador"]: met}})
                self._kb_stats()
        elif sub == "log":
            self.log(f"Pi › {msg.get('msg', msg)}")

    def reboot_motor(self, dxl_id):
        if self.remote:
            self.link.publish("cmd/reboot", {"id": int(dxl_id)}); self.log(f"Reinicio del motor {dxl_id} enviado a la Pi")
        elif self.robot is not None and not self.busy:
            try:
                self.robot.reboot(int(dxl_id)); self.log(f"Motor {dxl_id} reiniciado (active el torque de nuevo)")
            except Exception as e:
                self.log(f"Reinicio: {e}")

    def _save_exec(self, msg):
        if not msg.get("registro"):
            return
        try:
            os.makedirs(EXEC_DIR, exist_ok=True)
            path = os.path.join(EXEC_DIR, f"{msg.get('nombre', time.strftime('%Y%m%d_%H%M%S'))}.csv")
            P.write_exec_csv(path, msg["registro"])
            self.log(f"Registro de la ejecución guardado en {path}")
        except Exception as e:
            self.log(f"No se pudo guardar el registro: {e}")

    def _ack(self, oid, evento, **kw):
        if self.link:
            self.link.publish("app/estado", dict(id=oid, evento=evento, t=time.time(), **kw))
        self.log(f"Node-RED › orden {oid or ''} {evento}" + (f": {kw.get('motivo')}" if kw.get("motivo") else ""))

    def run_external(self, msg):
        """Orden de rutina desde Node-RED (<prefijo>/app/rutina). Ver delta_core/orders.py."""
        if self.pages.currentIndex() != 0:                 # la orden es para el Delta: se vuelve a su pantalla
            self.cb_robot.setCurrentIndex(0)
        oid = msg.get("id") if isinstance(msg, dict) else None
        if not self.chk_nodered.isChecked():
            self._ack(oid, "rechazada", motivo="La app no acepta rutinas de Node-RED: active la casilla en Análisis → Registro"); return
        if self.busy or (self.remote and self.remote_busy) or self.pending_order is not None:
            self._ack(oid, "rechazada", motivo="El robot está ocupado"); return
        if self.robot is None and not self.remote:
            self._ack(oid, "rechazada", motivo="La app no tiene robot conectado"); return
        try:
            o = orders.parse(msg)
            self.cb_kind.setCurrentIndex(self.cb_kind.findData(o["kind"]))
            if o["kind"] == "puntos":
                self.wp.set_points(o["puntos"], o["interp"])
            else:
                for k, v in o["ui"].items():
                    if k in self.field_widgets:
                        self.field_widgets[k][0].setValue(v)
            self.sp_rep.setValue(o.get("repeticiones", 1)); self.sl_vel.setValue(int(round(o.get("velocidad", 1.0) * 100)))
            self.sp_payload.setValue(o["carga_g"]); self.chk_known.setChecked(o["carga_conocida"])
            self.analyze(interactive=False)
            if o["metodo"] != "recomendado":
                s, c = o["metodo"]["solver"], o["metodo"]["controlador"]
                if s not in K.ORDER or c not in control.ORDER:
                    raise orders.OrderError(f"Método desconocido. Solvers: {K.ORDER}; controladores: {control.ORDER}")
                self.cb_solver.setCurrentIndex(K.ORDER.index(s)); self.cb_ctrl.setCurrentIndex(control.ORDER.index(c))
        except Exception as e:
            self._ack(oid, "rechazada", motivo=str(e)); return
        self.pending_order = oid if oid is not None else f"nr-{int(time.time())}"
        self._ack(self.pending_order, "aceptada", rutina=o["kind"], solver=self.cb_solver.currentData(),
                  controlador=self.cb_ctrl.currentData(), recomendado=o["metodo"] == "recomendado")
        if not self.run_routine(auto=True):
            self._ack(self.pending_order, "fallida", motivo="No se pudo iniciar la rutina"); self.pending_order = None

    def toggle_torque(self, on):
        if self.remote:
            self.link.publish("cmd/enable", {"on": on})
        elif self.robot is not None:
            self.robot.enable(on)

    def emergency_stop(self):
        if self.worker is not None:
            self.worker.stop_event.set()
        if self.link:
            self.link.publish("cmd/stop", {})
        if self.robot is not None:
            try:
                self.robot.enable(False)
            except Exception:
                pass
        self.chk_torque.blockSignals(True); self.chk_torque.setChecked(False); self.chk_torque.blockSignals(False)
        self.log("PARO: torque desactivado")

    # ================================================================ movimiento manual
    def _ensure_robot(self):
        if self.remote:
            return True
        if self.robot is None:
            QtWidgets.QMessageBox.warning(self, "Sin robot", "Conecte el gemelo digital, los motores o la Raspberry Pi."); return False
        if not self.chk_torque.isChecked():
            self.chk_torque.setChecked(True)
        return True

    def _confirm_real(self):
        if (self.robot is not None and self.robot.is_real) or self.remote:
            return QtWidgets.QMessageBox.question(self, "Robot real", "El robot real se va a mover.\n¿La zona de trabajo está despejada?") \
                == QtWidgets.QMessageBox.Yes
        return True

    def _move(self, p_plat, speed=0.08):
        if not self._ensure_robot() or not self._confirm_real():
            return
        if self.remote:
            self.link.publish("cmd/move", {"p": list(map(float, p_plat))}); return
        robot = self.robot

        def job(wk):
            return executor.move_to(self.m, robot, p_plat, speed=speed, stop_event=wk.stop_event,
                                    on_state=wk.state.emit, realtime=True, state_every=4)
        self._start(Worker(job), lambda r: self.log("Movimiento terminado"), "Moviendo")

    def go_home(self):
        self._move(fk_closed(self.m, self.m.home_q))

    def jog_cart(self):
        p = np.array([s.value() for s in self.sp_p]) * 1e-3 - self.offset
        if not K.workspace.is_reachable(self.m, p):
            self.lbl_jog.setText("El punto está fuera del espacio de trabajo con esta herramienta."); return
        self._move(p, self.sp_speed.value() * 1e-3)

    def jog_joint(self):
        q = np.radians([s.value() for s in self.sp_q]); p = fk_closed(self.m, q)
        if p is None or not K.geometry.is_valid_pose(self.m, p, q):
            self.lbl_jog.setText("Configuración no válida (límites, rótulas o z)."); return
        self._move(p, self.sp_speed.value() * 1e-3)

    def _jog_fk(self):
        q = np.radians([s.value() for s in self.sp_q]); p = fk_closed(self.m, q)
        if p is None:
            self.lbl_jog.setText("Sin solución de FK."); return
        for s, v in zip(self.sp_p, (p + self.offset) * 1e3):
            s.setValue(v)
        self.lbl_jog.setText(f"κ(J) = {K.geometry.condition_number(self.m, p, q):.2f}")

    def _jog_ik(self):
        p = np.array([s.value() for s in self.sp_p]) * 1e-3 - self.offset; q = ik_closed(self.m, p)
        if q is None:
            self.lbl_jog.setText("Sin solución de IK: fuera de alcance."); return
        for s, v in zip(self.sp_q, np.degrees(q)):
            s.setValue(v)
        ok = K.geometry.is_valid_pose(self.m, p, q)
        self.lbl_jog.setText(f"κ(J) = {K.geometry.condition_number(self.m, p, q):.2f}" + ("" if ok else "  ·  fuera de límites"))

    def _capture_point(self):
        p = fk_closed(self.m, self.q_display)
        if p is not None:
            self.wp.add_point((p + self.offset) * 1e3)

    # ================================================================ rutina y análisis
    def _rebuild_fields(self):
        if getattr(self, "code_box", None) is not None and self.code_traj is not None:
            self._set_code(None)
        while self.fields_form.rowCount():
            self.fields_form.removeRow(0)
        self.field_widgets = {}
        kind = self.cb_kind.currentData()
        for key, lbl, unit, val, lo, hi, sc in FIELDS[kind]:
            if key == "ciclos":                     # los ciclos ahora son comunes a todas las rutinas (grupo Ejecución)
                continue
            sp = QtWidgets.QDoubleSpinBox(); sp.setRange(lo, hi); sp.valueChanged.connect(self._schedule_feas)
            sp.setDecimals(2 if unit == "s" else (0 if unit in ("", "mm") else 1)); sp.setValue(val)
            if unit:
                sp.setSuffix(f" {unit}")
            self.fields_form.addRow(lbl, sp); self.field_widgets[key] = (sp, sc)
        self.wp.setVisible(kind == "puntos")
        self._preview_waypoints()
        self._schedule_feas()

    def _preview_waypoints(self):
        if self.cb_kind.currentData() == "puntos":
            try:
                self.view.set_waypoints(np.array([[w["x"], w["y"], w["z"]] for w in self.wp.points()]))
            except ValueError:
                pass
        else:
            self.view.set_waypoints(None)

    def routine_params(self, base=False):
        """(kind, parámetros SI). base=True: sin ciclos ni velocidad (rutina a 100 %, un ciclo)."""
        kind, params = self._routine_params()
        if not base:
            rep, vel = self.exec_params()
            if rep > 1:
                params["repeticiones"] = rep
            if vel != 1.0:
                params["velocidad"] = vel
        return kind, params

    def _routine_params(self):
        if self.code_traj is not None:
            return "muestras", dict(p=np.round(self.code_traj.p, 6).tolist())
        kind = self.cb_kind.currentData()
        if kind == "puntos":
            return kind, dict(puntos=self.wp.points(), interp=self.wp.interp.currentData())
        v = {k: sp.value() * sc for k, (sp, sc) in self.field_widgets.items()}
        if kind == "p2p":
            return kind, dict(p0=[v["x0"], v["y0"], v["z0"]], p1=[v["x1"], v["y1"], v["z1"]], T=v["T"])
        params = {k: x for k, x in v.items() if k not in ("cx", "cy", "cz")}
        params["center"] = [v["cx"], v["cy"], v["cz"]]
        for k in ("ciclos", "vueltas"):
            if k in params:
                params[k] = int(round(params[k]))
        return kind, params

    def weights(self):
        return {k: s.value() / 100 for k, s in self.sliders.items()}

    def payloads(self):
        """(carga total en la plataforma, carga que conoce el modelo, carga del usuario no modelada)."""
        user, tool = self.sp_payload.value() / 1000, self.tool_panel.tool.mass
        known = self.chk_known.isChecked()
        return user + tool, tool + (user if known else 0.0), 0.0 if known else user

    def build_traj(self):
        rep, vel = self.exec_params()
        base, f = self.speed_check()
        if vel > f["k_max"] * 1.005:
            raise ValueError(
                f"Con la velocidad al {vel * 100:.0f} % cada ciclo duraría {f['t_base'] / vel:.2f} s, pero el robot "
                f"necesita al menos {f['t_min']:.2f} s.\n{feasibility.explain(f, list(self.m.raw.get('dynamixel', {}).get('ids', [1, 2, 3])))}.\n\n"
                "Baje la velocidad (botón «Máx.» la deja en el máximo alcanzable) o aumente la duración de la rutina. "
                "El límite sale del par y la velocidad de los MX-64 con la carga actual y 15 % de margen.")
        if self.code_traj is not None:
            tcp = trajectory.repeat(trajectory.retime(self.code_traj, vel), rep)
            tcp.params.update(kind="codigo", repeticiones=rep, velocidad=vel)
        else:
            kind, params = self.routine_params()
            tcp = trajectory.build(kind, dt=self.m.dt, **params)
        plat = trajectory.shift(tcp, self.offset)
        bad = [i for i in range(0, len(plat.p), 5) if not K.workspace.is_reachable(self.m, plat.p[i])]
        if bad:
            raise ValueError(self._out_message(plat, bad[0]))
        return tcp, plat

    def _out_message(self, plat, i):
        """Explica dónde y por qué la rutina sale del espacio de trabajo."""
        oz = self.offset[2]
        tcp = (plat.p[i] + self.offset) * 1e3
        z = plat.p[i][2]
        msg = f"La rutina sale del espacio de trabajo con la herramienta actual: TCP en {np.round(tcp, 1)} mm (t = {plat.t[i]:.2f} s)."
        if self.code_traj is None and self.cb_kind.currentData() == "puntos":
            pts = self.wp.points(); interp = self.wp.interp.currentData()
            base_T = trajectory.waypoints(pts, interp=interp, dt=self.m.dt).duration
            rep, vel = self.exec_params()
            t1 = (plat.t[i] * vel) % (base_T + 1e-9)
            k = trajectory.segment_of(pts, t1, interp)
            fuera = [j + 1 for j in (k, k + 1) if not K.workspace.is_reachable(
                self.m, np.array([pts[j]["x"], pts[j]["y"], pts[j]["z"]]) - self.offset)]
            msg += (f"\nOcurre en el tramo P{k + 1} → P{k + 2}: " +
                    (f"el punto P{fuera[0]} está fuera." if fuera else "aunque los puntos estén dentro, el camino entre ellos se sale."))
        if not self.m.z_min <= z <= self.m.z_max:
            msg += (f"\nMotivo: la altura. Con esta herramienta el TCP debe quedar entre z = {(self.m.z_min + oz) * 1e3:.0f} "
                    f"y {(self.m.z_max + oz) * 1e3:.0f} mm.")
        else:
            msg += ("\nMotivo: el radio. A esa altura el punto queda demasiado lejos del eje del robot (borde lateral de la "
                    "semiesfera achatada); cerca de las alturas extremas el radio alcanzable se reduce.")
        msg += "\n\nSolución: acerque al centro o baje un poco esos puntos, o use «Para en cada punto» (recta entre puntos)."
        return msg

    def analyze(self, interactive=True):
        with self.busy_cursor:
            return self._analyze(interactive)

    def _analyze(self, interactive=True):
        self.last_met = self.last_meas = self.last_esf = None
        try:
            self.traj_tcp, self.traj = self.build_traj()
        except Exception as e:
            self.desc = None
            if not interactive:
                raise
            QtWidgets.QMessageBox.warning(self, "Rutina no válida", str(e)); return
        self.view.set_path(self.traj_tcp.p)
        total, est, unknown = self.payloads()
        p_now = fk_closed(self.m, self.q_display)
        d = descriptors.compute(self.m, self.traj, total, True, self.sp_tol.value(), self.chk_cold.isChecked(), p_now)
        d["carga_desconocida_kg"] = unknown
        self.desc = d
        self.tb_desc.setRowCount(len(descriptors.FEATURES))
        for i, k in enumerate(descriptors.FEATURES):
            lbl, unit = descriptors.LABELS[k]
            self.tb_desc.setItem(i, 0, P.item(f"{lbl} [{unit}]")); self.tb_desc.setItem(i, 1, P.item(P.fmt(d[k], 3), True))
        self.motion.show(self.traj_tcp)
        tr = self.traj_tcp
        self.kpi.set("dur", f"{tr.duration:.2f}")
        self.kpi.set("len", f"{np.sum(np.linalg.norm(np.diff(tr.p, axis=0), axis=1)) * 1e3:.0f}")
        self.kpi.set("vmax", f"{d['v_max'] * 1e3:.0f}")
        self.kpi.set("par", f"{d['par_ratio'] * 100:.0f}", style.BAD if d["par_ratio"] > 1 else (style.WARN if d["par_ratio"] > 0.5 else None))
        st, col = ("Satura par", style.BAD) if d["par_ratio"] > 1 else (("Singularidad", style.WARN) if d["kappa_max"] > 4.5
                                                                        else ("En límites", style.OK))
        self.kpi.set("estado", st, col)
        self.rerank()
        self.task_tabs.setCurrentIndex(1)

    def rerank(self):
        if self.desc is None:
            return
        self.rec = recommender.recommend(self.meta, self.desc, self.weights())
        b = self.rec.best
        self.lbl_rec_title.setText(f"{K.REGISTRY[b.solver].name}  +  {control.CONTROLLERS[b.controller].name}")
        self.lbl_rec_sub.setText(f"Afinidad {b.afinidad:.0f} %  ·  confianza {self.rec.confidence} ({self.rec.confidence_value:.2f})  ·  {self.rec.model_info}")
        self.txt_reasons.setText("<ul style='margin-left:-18px'>" + "".join(f"<li>{r}</li>" for r in self.rec.reasons) + "</ul>")
        rows = self.rec.ranking[:20]
        self.tb_rank.setRowCount(len(rows))
        for i, c in enumerate(rows):
            p = c.pred
            vals = [str(i + 1), K.REGISTRY[c.solver].name, control.CONTROLLERS[c.controller].name, P.fmt(p.get("error_mm")),
                    P.fmt(p.get("error_max_mm")), P.fmt(p.get("computo_us"), 0), P.fmt(p.get("energia")), P.fmt(p.get("jerk"), 0),
                    P.fmt(c.afinidad, 0), "; ".join(c.flags)]
            for j, t in enumerate(vals):
                self.tb_rank.setItem(i, j, P.item(t, 3 <= j <= 8, style.WARN if (j == 9 and c.flags) else None))
        self.tb_rank.resizeColumnsToContents()
        if b.pred:
            self.kpi.set("err", f"≈ {b.pred['error_mm']:.2f}", tip="previsto por el meta-modelo")
            self.kpi.set("energia", f"≈ {b.pred['energia']:.2f}"); self.kpi.set("cpu", f"≈ {b.pred['computo_us']:.0f}")
        self.use_recommendation()
        if self.link and self.chk_pub.isChecked():
            self.link.publish("recommendation", dict(solver=b.solver, controlador=b.controller, afinidad=b.afinidad,
                                                     confianza=self.rec.confidence, razones=self.rec.reasons,
                                                     rutina=self.traj_tcp.params, prevision=b.pred))

    def _rank_selected(self):
        r = self.tb_rank.currentRow()
        if self.rec and 0 <= r < len(self.rec.ranking):
            c = self.rec.ranking[r]
            self.cb_solver.setCurrentIndex(K.ORDER.index(c.solver)); self.cb_ctrl.setCurrentIndex(control.ORDER.index(c.controller))

    def use_recommendation(self):
        if self.rec:
            b = self.rec.best
            self.cb_solver.setCurrentIndex(K.ORDER.index(b.solver)); self.cb_ctrl.setCurrentIndex(control.ORDER.index(b.controller))

    def _kpi_measured(self, met):
        self.kpi.set("err", f"{met['rms_mm']:.2f}", tip="medido en la última ejecución")
        self.kpi.set("energia", f"{met['energia']:.2f}"); self.kpi.set("cpu", f"{met['t_ctrl_us']:.0f}")

    def _ready(self):
        if self.desc is None or self.traj is None:
            self.analyze()
        return self.desc is not None

    def run_routine(self, auto=False):
        if not self._ready() or not self._ensure_robot() or (not auto and not self._confirm_real()):
            return False
        s, c = self.cb_solver.currentData(), self.cb_ctrl.currentData()
        total, est, _ = self.payloads()
        if self.rec and (s, c) != (self.rec.best.solver, self.rec.best.controller):
            self.log(f"El operario eligió {s} + {c} en lugar de la recomendación ({self.rec.best.solver} + {self.rec.best.controller})")
        if self.remote:
            kind, params = self.routine_params()
            self.link.publish("cmd/run", dict(rutina=dict(kind=kind, **params), solver=s, controlador=c, carga=total,
                                              ganancias=dict(getattr(self, "ctrl_gains", None) or {}),
                                              carga_conocida=self.chk_known.isChecked(), carga_estimada=est,
                                              offset_tcp=self.offset.tolist(), tolerancia_mm=self.sp_tol.value(),
                                              arranque_frio=self.chk_cold.isChecked()))
            self.log("Rutina enviada a la Raspberry Pi"); return True
        robot, traj, traj_tcp, desc = self.robot, self.traj, self.traj_tcp, dict(self.desc)
        if isinstance(robot, SimRobot):
            robot.set_payload(total)

        def job(wk):
            executor.move_to(self.m, robot, traj.p[0], stop_event=wk.stop_event, on_state=wk.state.emit, realtime=True, state_every=4)
            self.view.start_trace()
            robot.start_recording()
            try:
                met, lg = executor.execute(self.m, robot, traj, s, c, payload_estimate=est, stop_event=wk.stop_event,
                                           on_state=wk.state.emit, realtime=True, state_every=4,
                                           gains=getattr(self, "ctrl_gains", None))
            finally:
                rec = robot.stop_recording()
            return met, lg, rec

        def done(res):
            self.view.stop_trace()
            met, lg, rec = res
            esf = stress.summarize(self.m, rec, ids=robot.ids)
            ex = dict(nombre=time.strftime("%Y%m%d_%H%M%S") + "_" + traj.params.get("kind", "rutina"), esfuerzo=esf,
                      registro=stress.decimate(rec, 2), rutina=traj.params, solver=s, controlador=c, abortada=False)
            self.motors.show_stress(esf, ex); self.last_esf = esf
            if robot.is_real:
                self._save_exec(ex)
            if self.pending_order is not None:
                self._ack(self.pending_order, "terminada", metricas=met, solver=s, controlador=c); self.pending_order = None
            src = "real" if robot.is_real else "sim"
            self.kb.add_benchmark(src, traj.params, desc, {"controllers": {c: met}}); self._kb_stats()
            pred = next((x.pred for x in (self.rec.ranking if self.rec else []) if x.solver == s and x.controller == c), None)
            extra = f" (previsto {pred['error_mm']:.2f} mm)" if pred else ""
            self.log(f"Rutina terminada con {s} + {c}: error RMS {met['rms_mm']:.2f} mm{extra}, máx {met['max_mm']:.2f} mm, "
                     f"cómputo {met['t_ctrl_us']:.0f} µs")
            self._kpi_measured(met)
            self.last_met, self.last_meas = met, (lg["t"], lg["p"] + self.offset)
            self._control_log(lg, "robot real" if robot.is_real else "gemelo (ejecución)", met)
            self.motion.show(traj_tcp, self.last_meas)
            if self.link and self.chk_pub.isChecked():
                self.link.publish("result", dict(metricas=met, descriptores=desc, rutina=traj.params, solver=s, controlador=c,
                                                 fuente=src, esfuerzo=esf))

        def failed(msg):
            if self.pending_order is not None:
                self._ack(self.pending_order, "fallida", motivo=msg); self.pending_order = None
            else:
                QtWidgets.QMessageBox.warning(self, "No se completó", msg)
        return self._start(Worker(job), done, "Ejecutando", on_fail=failed)

    def compare_all(self):
        if not self._ready():
            return
        traj, desc = self.traj, dict(self.desc)
        total, est, _ = self.payloads()

        def job(wk):
            return benchmark.run_all(self.m, traj, payload=total, payload_estimate=est, cold_start=desc["arranque_frio"] > 0.5,
                                     progress=wk.progress.emit, seed=int(time.time()) % 100000,
                                     gains=getattr(self, "ctrl_gains", None))

        def done(res):
            self.compare.fill(res)
            if self.compare.chk_store.isChecked():
                self.kb.add_benchmark("sim", traj.params, desc, res); self._kb_stats()
            truth = recommender.rank_measured(res, desc, self.weights())
            if self.rec and self.rec.ranking and self.rec.ranking[0].pred:
                b = self.rec.best
                pos = next(i for i, x in enumerate(truth) if (x.solver, x.controller) == (b.solver, b.controller))
                self.compare.hit.setText(f"Mejor medido: {truth[0].label}. La recomendación quedó en el puesto {pos + 1} de "
                                         f"{len(truth)} (pérdida de puntaje {truth[pos].score - truth[0].score:.3f}).")
            self.analysis.setCurrentWidget(self.compare); self.dock_an.show(); self.dock_an.raise_()
            self.log("Comparativa terminada en el gemelo digital")
        self._start(Worker(job), done, "Comparando")

    # ================================================================ base de conocimiento
    def _kb_stats(self):
        st = self.kb.stats()
        txt = ", ".join(f"{k}: {v}" for k, v in sorted(st.items())) or "vacía"
        self.lbl_kb.setText(f"Archivo: {self.kb.path}   ·   Registros: {txt}   ·   Rutinas distintas: {self.kb.count_routines()}"
                            f"   ·   {'bosque aleatorio' if recommender.HAVE_SK else 'k-vecinos'}")

    def train_meta(self):
        self.meta.fit(self.kb, log=self.log); self._kb_stats()
        self.pl_imp.clear()
        imp = self.meta.importances.get(("controller", "mpc")) if self.meta.importances else None
        if imp is not None:
            names = [descriptors.LABELS[f][0] for f in descriptors.MODEL_FEATURES]
            order = np.argsort(imp)
            self.pl_imp.addItem(pg.BarGraphItem(x0=0, y=np.arange(len(order)), height=0.6, width=imp[order], brush=style.SERIES[0], pen=None))
            self.pl_imp.getAxis("left").setTicks([[(i, names[j]) for i, j in enumerate(order)]])
        if self.desc is not None:
            self.rerank()

    def generate_kb(self):
        n = self.sp_ngen.value()
        spec = importlib.util.spec_from_file_location("gen", os.path.join(ROOT, "tools", "generar_base_conocimiento.py"))
        gen = importlib.util.module_from_spec(spec); spec.loader.exec_module(gen)
        kb_path = self.kb.path

        def job(wk):
            kb = KnowledgeBase(kb_path); rng = np.random.default_rng(int(time.time())); done = 0
            while done < n and not wk.stop_event.is_set():
                kind, kw = gen.random_routine(self.m, rng)
                try:
                    tr = trajectory.build(kind, dt=self.m.dt, **kw)
                    if any(not K.workspace.is_reachable(self.m, p) for p in tr.p[::5]):
                        continue
                except Exception:
                    continue
                payload = float(rng.choice([0.0, 0.05, 0.1, 0.2, 0.3, 0.4])); known = bool(rng.random() < 0.5)
                cold = bool(rng.random() < 0.3); tol = float(rng.choice([0.5, 1.0, 2.0, 5.0, 10.0]))
                d = descriptors.compute(self.m, tr, payload, known, tol, cold)
                res = benchmark.run_all(self.m, tr, payload, payload if known else 0.0, cold, seed=int(rng.integers(1 << 30)))
                kb.add_benchmark("sim", tr.params, d, res)
                done += 1; wk.progress.emit(done / n, f"Rutina {done}/{n}: {tr.name}")
            return done
        self._start(Worker(job), lambda k: (self.log(f"{k} rutinas nuevas en la base"), self.train_meta()), "Generando")

    def evaluate_recommender(self):
        from delta_core import evaluation
        kb_path, w = self.kb.path, self.weights()
        self._start(Worker(lambda wk: evaluation.evaluate(KnowledgeBase(kb_path), w, progress=wk.progress.emit)),
                    lambda r: self.txt_eval.setPlainText(evaluation.report(r)), "Evaluando")

    def export_kb(self):
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Exportar", "base_conocimiento.csv", "CSV (*.csv)")
        if path:
            self.kb.export_csv(path); self.log(f"Exportado: {path}")

    def import_kb(self):
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Importar base", "", "SQLite (*.sqlite *.db)")
        if path:
            self.kb.import_db(path); self.train_meta()

    def closeEvent(self, ev):
        if self.pages.currentIndex() != 0:                 # la distribución que se guarda es la del Delta
            self.industrial.stop_play(); self._show_delta(True)
        self.settings.setValue("geometry", self.saveGeometry()); self.settings.setValue("state", self.saveState(LAYOUT_VERSION))
        if self.worker is not None:
            self.worker.stop_event.set(); self.worker.wait(2000)
        self.disconnect_robot()
        self.timer.stop()
        super().closeEvent(ev)
