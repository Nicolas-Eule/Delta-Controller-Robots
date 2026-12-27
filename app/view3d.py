# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Visor 3D de la estación: estructura del CAD, robot, herramienta, trayectoria,
puntos, rastro, espacio de trabajo y ejes. Barra con vistas predefinidas.
Si no hay OpenGL se usan vistas superior y lateral en 2D."""
from __future__ import annotations

import os

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore, QtWidgets

from delta_core.kinematics import geometry as geo
from delta_core.kinematics.analytic import fk_closed

from . import style

ASSET = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "assets", "estructura_estatica.npz")
ELEMENTS = ["estructura", "robot", "herramienta", "trayectoria", "puntos", "rastro", "espacio", "ejes", "rejilla"]
# Frente = cara de la estructura entre las caras Izquierda y Derecha (mira hacia -Y)
VIEWS = {"Isométrica": (22, -55), "Frente": (2, -90), "Izquierda": (2, 180), "Derecha": (2, 0), "Superior": (90, -90)}


def skeleton(m, q):
    p = fk_closed(m, q)
    if p is None:
        return None, None
    S, E, W = geo.shoulders(m), geo.elbows_real(m, q), geo.wrists(m, p)
    L = [np.vstack([S, S[:1]])]
    for i in range(3):
        L.append(np.vstack([S[i], E[i]]))
        t = np.array([-np.sin(m.phi[i]), np.cos(m.phi[i]), 0.0]) * 0.036
        L += [np.vstack([E[i] + s * t, W[i] + s * t]) for s in (-1, 1)]
        L += [np.vstack([E[i] - t, E[i] + t]), np.vstack([W[i] - t, W[i] + t])]
    L.append(np.vstack([W, W[:1]]))
    return L, p


def _nav_class():
    import pyqtgraph.opengl as gl

    class NavGLView(gl.GLViewWidget):
        """Clic central: mover a los lados y subir/bajar (antes acercaba). Shift + flechas: lo mismo con el teclado.
        Ctrl + clic central conserva el desplazamiento en profundidad. Rueda y clic izquierdo sin cambios."""
        STEP = 25

        def mouseMoveEvent(self, ev):
            if ev.buttons() == QtCore.Qt.MouseButton.MiddleButton:
                lpos = ev.position()
                diff = lpos - getattr(self, "mousePos", lpos); self.mousePos = lpos
                if ev.modifiers() & QtCore.Qt.KeyboardModifier.ControlModifier:
                    self.pan(diff.x(), diff.y(), 0, relative="view-upright")
                else:
                    self.pan(diff.x(), 0, diff.y(), relative="view-upright")
                return
            super().mouseMoveEvent(ev)

        def keyPressEvent(self, ev):
            if ev.modifiers() & QtCore.Qt.KeyboardModifier.ShiftModifier:
                d = {QtCore.Qt.Key_Left: (-self.STEP, 0), QtCore.Qt.Key_Right: (self.STEP, 0),
                     QtCore.Qt.Key_Up: (0, -self.STEP), QtCore.Qt.Key_Down: (0, self.STEP)}.get(ev.key())
                if d:
                    self.pan(d[0], 0, d[1], relative="view-upright"); ev.accept(); return
            super().keyPressEvent(ev)

        def mousePressEvent(self, ev):
            self.setFocus(); super().mousePressEvent(ev)
    return NavGLView


def NavGLView():
    return _nav_class()()


class _Base(QtWidgets.QWidget):
    def __init__(self, model, parent=None):
        super().__init__(parent)
        self.m = model
        self.tool = None
        self.q = model.home_q
        self._trace, self._tracing = [], False


class RobotView3D(_Base):
    def __init__(self, model, parent=None):
        super().__init__(model, parent)
        import pyqtgraph.opengl as gl
        self.gl = gl
        lay = QtWidgets.QVBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0); lay.setSpacing(0)
        from .view_icons import DelayedTips
        bar = QtWidgets.QToolBar(); bar.setIconSize(QtCore.QSize(20, 20))
        bar.setToolButtonStyle(QtCore.Qt.ToolButtonIconOnly)
        self.tips = DelayedTips(self)
        self._icon_acts = []

        def act(kind, tip, fn, checkable=False):
            a = bar.addAction(kind); a.setCheckable(checkable)
            if fn is not None:
                a.triggered.connect(fn)
            self._icon_acts.append((a, kind)); self.tips.watch(bar.widgetForAction(a), tip)
            return a
        tips = {"Isométrica": "Vista isométrica", "Frente": "Vista de frente: cara frontal de la estructura (plano XZ)",
                "Izquierda": "Vista desde la cara izquierda (plano YZ)", "Derecha": "Vista desde la cara derecha (plano YZ)", "Superior": "Vista superior (plano XY)"}
        for name in VIEWS:
            act(name, tips[name], lambda _=False, n=name: self.set_view(n))
        bar.addSeparator()
        act("Ajustar", "Ajustar el encuadre al robot", self.fit)
        self.act_solid = act("Sólido", "Sólido 3D: eslabones del CAD (desactívelo para la vista alámbrica)", None, True)
        self.act_solid.toggled.connect(lambda on: self.set_render_mode("solido" if on else "alambrico"))
        act("Captura", "Guardar captura del visor (PNG)", self.save_png)
        bar.addSeparator()
        act("Ayuda", "Navegación:\n· Arrastrar con clic izquierdo: girar\n· Rueda: acercar / alejar\n"
            "· Clic central y arrastrar: mover a los lados y subir / bajar\n· Shift + flechas: mover a los lados y subir / bajar\n"
            "· Ctrl + clic central: acercar / alejar el punto de vista", lambda: None)
        self._paint_icons()
        lay.addWidget(bar)
        self.w = NavGLView(); self.w.setFocusPolicy(QtCore.Qt.StrongFocus)
        self.w.setSizePolicy(QtWidgets.QSizePolicy.Ignored, QtWidgets.QSizePolicy.Ignored)
        lay.addWidget(self.w, 1)
        self.items = {k: [] for k in ELEMENTS}
        g = gl.GLGridItem(); g.setSize(0.6, 0.6); g.setSpacing(0.05, 0.05); g.translate(0, 0, -0.60)
        self._add("rejilla", g)
        for i, d in enumerate(np.eye(3)):
            c = pg.mkColor(style.AXES[i]).getRgbF()
            self._add("ejes", gl.GLLinePlotItem(pos=np.array([[0, 0, 0], d * 0.08]), color=c, width=3))
        est = model.asset("estructura", ASSET) if hasattr(model, "asset") else ASSET
        if est and os.path.exists(est):
            d = np.load(est)
            self.mesh = gl.GLMeshItem(meshdata=gl.MeshData(vertexes=d["vertices"], faces=d["faces"]),
                                      color=(0.62, 0.66, 0.71, 0.28), shader="shaded", glOptions="translucent", smooth=False)
            self._add("estructura", self.mesh)
        self.robot_lines = [gl.GLLinePlotItem(pos=np.zeros((2, 3)), width=3, antialias=True) for _ in range(17)]
        for it in self.robot_lines:
            self._add("robot", it)
        self.tool_line = gl.GLLinePlotItem(pos=np.zeros((2, 3)), width=4, antialias=True)
        self.tool_pts = gl.GLScatterPlotItem(pos=np.zeros((1, 3)), size=8)
        self._add("herramienta", self.tool_line); self._add("herramienta", self.tool_pts)
        acc = pg.mkColor(style.SERIES[0]).getRgbF()
        self.path = gl.GLLinePlotItem(pos=np.zeros((2, 3)), color=acc, width=2, antialias=True)
        self.trace = gl.GLLinePlotItem(pos=np.zeros((2, 3)), color=pg.mkColor(style.SERIES[1]).getRgbF(), width=2)
        self.wps = gl.GLScatterPlotItem(pos=np.zeros((1, 3)), color=pg.mkColor(style.SERIES[1]).getRgbF(), size=11)
        self.cloud = gl.GLScatterPlotItem(pos=np.zeros((1, 3)), color=(0.36, 0.6, 0.84, 0.10), size=3)
        self.tcp = gl.GLScatterPlotItem(pos=np.zeros((1, 3)), color=acc, size=10)
        self._add("trayectoria", self.path); self._add("rastro", self.trace); self._add("puntos", self.wps)
        self._add("espacio", self.cloud); self._add("herramienta", self.tcp)
        self.vis = {k: True for k in ELEMENTS}
        self.mode = "alambrico"
        self._build_solid()
        self.set_visible("espacio", False)
        self.set_view("Isométrica")
        self.apply_theme()
        self.set_q(self.q)

    def _build_solid(self):
        """Mallas del CAD (assets/robot_mallas.npz): fijas y móviles."""
        self.solid_static, self.solid_moving, self.meshes = [], {}, None
        try:
            from .robot_mesh import ASSET as MESHES, RobotMeshes
            path = self.m.asset("mallas", MESHES) if hasattr(self.m, "asset") else MESHES
            if not path:
                raise FileNotFoundError("modelo sin mallas")
            self.meshes = RobotMeshes(self.m, path)
        except Exception:
            self.act_solid.setEnabled(False); self.act_solid.setToolTip("Este modelo no tiene mallas 3D (solo alámbrico)")
            return
        from .shading import robot_shader
        gl = self.gl
        for V, F, c in self.meshes.static():
            col = (c[0], c[1], c[2], 0.55) if c[0] > 0.95 and c[2] < 0.3 else c   # estructura naranja translúcida
            it = gl.GLMeshItem(meshdata=gl.MeshData(vertexes=V, faces=F), color=col, shader="shaded" if col[3] < 1 else robot_shader(), smooth=False,
                               glOptions="translucent" if col[3] < 1 else "opaque")
            it.base_color = c
            self.w.addItem(it); self.solid_static.append(it)
        for name, lst in self.meshes.parts.items():
            if name == "fijo":
                continue
            items = []
            for V, F, c in lst:
                md = gl.MeshData(vertexes=V.copy(), faces=F)
                it = gl.GLMeshItem(meshdata=md, color=c, shader=robot_shader(), smooth=False, glOptions="opaque")
                it.md, it.base_color = md, c
                self.w.addItem(it); items.append(it)
            self.solid_moving[name] = items
        self._apply_visibility()

    def set_render_mode(self, mode):
        if self.meshes is None:
            mode = "alambrico"
        self.mode = mode
        self.act_solid.blockSignals(True); self.act_solid.setChecked(mode == "solido"); self.act_solid.blockSignals(False)
        self._apply_visibility(); self.set_q(self.q)

    def _apply_visibility(self):
        solid = self.mode == "solido"
        for k, its in self.items.items():
            on = self.vis.get(k, True)
            if k == "robot" or (k == "estructura"):
                on = on and not solid
            for it in its:
                it.setVisible(on)
        for it in getattr(self, "solid_static", []):
            it.setVisible(solid and self.vis.get("estructura", True))
        for its in getattr(self, "solid_moving", {}).values():
            for it in its:
                it.setVisible(solid and self.vis.get("robot", True))

    def _add(self, key, it):
        self.w.addItem(it); self.items[key].append(it)

    def set_visible(self, key, on):
        if hasattr(self, "vis"):
            self.vis[key] = on; self._apply_visibility()
        else:
            for it in self.items.get(key, []):
                it.setVisible(on)

    def set_view(self, name):
        el, az = VIEWS[name]
        self.w.setCameraPosition(pos=pg.Vector(0, 0, -0.22), distance=1.6, elevation=el, azimuth=az)

    def fit(self):
        self.w.setCameraPosition(pos=pg.Vector(0, 0, -0.30), distance=0.95)

    def save_png(self):
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Guardar captura", "vista_delta.png", "PNG (*.png)")
        if path:
            self.w.grabFramebuffer().save(path)

    def _paint_icons(self):
        from .view_icons import icon
        col = self.palette().windowText().color()
        for a, kind in self._icon_acts:
            a.setIcon(icon(kind, col))

    def apply_theme(self):
        t = style.THEME
        if hasattr(self, "_icon_acts"):
            QtCore.QTimer.singleShot(0, self._paint_icons)
        self.w.setBackgroundColor(t["view_bg"])
        if hasattr(self, "mesh"):
            self.mesh.setColor(t["struct"])
        for it in self.robot_lines:
            it.setData(color=t["robot"])
        self.cloud.setData(color=t["cloud"])
        dark = t.get("name") == "oscuro"
        for its in list(getattr(self, "solid_moving", {}).values()) + [getattr(self, "solid_static", [])]:
            for it in its:
                c = it.base_color
                if dark and max(c[:3]) < 0.2:
                    c = (0.30, 0.31, 0.34, c[3])
                if it in getattr(self, "solid_static", []) and c[0] > 0.95 and c[2] < 0.3:
                    c = (c[0], c[1], c[2], 0.55)
                it.setColor(c)
        self.tool_line.setData(color=pg.mkColor(style.SERIES[3]).getRgbF())
        self.tool_pts.setData(color=pg.mkColor(style.SERIES[3]).getRgbF())

    def set_tool(self, tool):
        self.tool = tool
        if getattr(self, "tool_mesh", None) is not None:
            self.w.removeItem(self.tool_mesh); self.items["herramienta"].remove(self.tool_mesh); self.tool_mesh = None
        if getattr(tool, "mesh", "") and os.path.exists(tool.mesh):
            try:
                d = np.load(tool.mesh)
                self.tool_mesh = self.gl.GLMeshItem(meshdata=self.gl.MeshData(vertexes=d["v"], faces=d["f"]),
                                                    color=(0.85, 0.55, 0.20, 0.85), shader="shaded", smooth=False,
                                                    glOptions="translucent")
                self._add("herramienta", self.tool_mesh); self._apply_visibility()
            except Exception:
                self.tool_mesh = None
        self.set_q(self.q)

    def set_q(self, q):
        self.q = np.asarray(q)
        lines, p = skeleton(self.m, q)
        if lines is None:
            return
        for it, L in zip(self.robot_lines, lines):
            it.setData(pos=L)
        if self.mode == "solido" and self.meshes is not None:
            for name, Vs in self.meshes.pose(q, p).items():
                for it, V in zip(self.solid_moving[name], Vs):
                    it.md.setVertexes(V); it.meshDataChanged()
        chain = np.array(self.tool.chain()) + p if self.tool else np.vstack([p, p])
        self.tool_line.setData(pos=chain)
        self.tool_pts.setData(pos=chain[1:])
        self.tcp.setData(pos=chain[-1:])
        if getattr(self, "tool_mesh", None) is not None:
            o = p + np.array([0.0, 0.0, -getattr(self.tool, "flange", 0.0)])
            self.tool_mesh.resetTransform(); self.tool_mesh.translate(*o)
        if self._tracing and len(self._trace) < 6000:
            self._trace.append(chain[-1]); self.trace.setData(pos=np.array(self._trace))

    def set_path(self, P):
        self.path.setData(pos=np.asarray(P) if P is not None and len(P) > 1 else np.zeros((2, 3)))

    def set_waypoints(self, P):
        self.wps.setData(pos=np.asarray(P) if P is not None and len(P) else np.zeros((0, 3)))

    def set_workspace(self, P):
        self.cloud.setData(pos=np.asarray(P))

    def start_trace(self):
        self._trace, self._tracing = [], True

    def stop_trace(self):
        self._tracing = False


class RobotView2D(_Base):
    """Respaldo sin OpenGL: vistas superior (XY) y lateral (XZ)."""

    def __init__(self, model, parent=None):
        super().__init__(model, parent)
        lay = QtWidgets.QHBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0)
        self.top = pg.PlotWidget(title="Superior (XY) [mm]"); self.side = pg.PlotWidget(title="Lateral (XZ) [mm]")
        for w in (self.top, self.side):
            w.setAspectLocked(True); w.showGrid(x=True, y=True, alpha=0.2); lay.addWidget(w)
        pen = pg.mkPen("#7a8691", width=2)
        self.lt = [self.top.plot(pen=pen) for _ in range(18)]
        self.ls = [self.side.plot(pen=pen) for _ in range(18)]
        ap = pg.mkPen(style.SERIES[0], width=2)
        self.pt, self.ps = self.top.plot(pen=ap), self.side.plot(pen=ap)
        self.set_q(self.q)

    def set_q(self, q):
        self.q = np.asarray(q)
        lines, p = skeleton(self.m, q)
        if lines is None:
            return
        if self.tool:
            lines = lines + [np.array(self.tool.chain()) + p]
        for a, b, L in zip(self.lt, self.ls, lines):
            a.setData(L[:, 0] * 1e3, L[:, 1] * 1e3); b.setData(L[:, 0] * 1e3, L[:, 2] * 1e3)

    def set_path(self, P):
        P = np.zeros((0, 3)) if P is None else np.asarray(P) * 1e3
        self.pt.setData(P[:, 0], P[:, 1]); self.ps.setData(P[:, 0], P[:, 2])

    def set_tool(self, tool):
        self.tool = tool; self.set_q(self.q)

    def set_visible(self, key, on): ...
    def set_render_mode(self, mode): ...
    def set_waypoints(self, P): ...
    def set_workspace(self, P): ...
    def apply_theme(self): ...
    def start_trace(self): ...
    def stop_trace(self): ...


def make_view(model, parent=None):
    if os.environ.get("DELTA_VISTA_2D") != "1":
        try:
            return RobotView3D(model, parent)
        except Exception:
            pass
    return RobotView2D(model, parent)
