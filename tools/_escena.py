# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Escena 3D fuera de pantalla para las animaciones del repositorio (usa los mismos modelos y sombreado que la app).

En un equipo sin pantalla:  xvfb-run -a -s "-screen 0 1600x1000x24" python tools/animaciones_robots.py
"""
import os
import shutil
import subprocess
import sys
import tempfile

R = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, R)
os.environ.setdefault("PYQTGRAPH_QT_LIB", "PySide6")
import matplotlib
matplotlib.use("Agg")
import numpy as np
from PIL import Image, ImageDraw, ImageFont

FD = os.path.join(os.path.dirname(matplotlib.__file__), "mpl-data", "fonts", "ttf")
INK, MUTED, GRID = "#191919", "#666666", "#e4e4e4"
COL = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
XYZ = ["#d9363e", "#1f9d55", "#257de0"]
BG = "#f8f9fb"
_F = {}


def font(size, bold=False, mono=False):
    k = (size, bold, mono)
    if k not in _F:
        _F[k] = ImageFont.truetype(os.path.join(FD, "DejaVuSans" + ("Mono" if mono else "") + ("-Bold" if bold else "") + ".ttf"), size)
    return _F[k]


def rgb(c, a=1.0):
    c = c.lstrip("#"); return tuple(int(c[i:i + 2], 16) / 255 for i in (0, 2, 4)) + (a,)


def guardar_gif(path, frames, fps=12, colores=160, lossy=20):
    """GIF con paleta común (sin parpadeo de color). Si existe gifsicle, lo comprime más."""
    frames = [f.convert("RGB") for f in frames]; n = len(frames); pick = [frames[int(i)] for i in np.linspace(0, n - 1, min(6, n))]
    w, h = frames[0].size; m = Image.new("RGB", (w, h * len(pick)))
    for i, f in enumerate(pick):
        m.paste(f, (0, i * h))
    fijos = [int(c[i:i + 2], 16) for c in COL + XYZ + [INK, MUTED, BG] for i in (1, 3, 5)]; m = m.quantize(colores - len(fijos) // 3, method=Image.Quantize.MEDIANCUT)
    pal = Image.new("P", (1, 1)); pal.putpalette((fijos + m.getpalette()[:3 * (colores - len(fijos) // 3)] + [248, 249, 251] * 256)[:768])   # los colores de las fórmulas y flechas siempre están
    q = [f.quantize(palette=pal, dither=Image.Dither.NONE) for f in frames]
    os.makedirs(os.path.dirname(path), exist_ok=True)
    q[0].save(path, save_all=True, append_images=q[1:], duration=int(1000 / fps), loop=0, optimize=False, disposal=1)
    g = os.environ.get("GIFSICLE") or shutil.which("gifsicle")
    if g:
        t = tempfile.mktemp(".gif"); subprocess.run([g, "-O3", f"--lossy={lossy}", path, "-o", t], check=True, stderr=subprocess.DEVNULL); shutil.move(t, path)
    return os.path.getsize(path)


class Escena:
    """Visor OpenGL oculto con robots, flechas, marcos, superficies y etiquetas proyectadas."""
    app = None

    def __init__(self, w=480, h=360, ss=1.5, bg=BG):
        from PySide6 import QtWidgets
        import pyqtgraph.opengl as gl
        from app.shading import robot_shader
        from app.view3d import NavGLView
        Escena.app = Escena.app or QtWidgets.QApplication.instance() or QtWidgets.QApplication(["escena"])
        self.gl, self.sh, self.size, self.ss = gl, robot_shader(), (w, h), ss
        self.w = NavGLView(); f = self.w.format(); f.setSamples(4); self.w.setFormat(f); self.w.resize(int(w * ss), int(h * ss)); self.w.setBackgroundColor(bg); self.w.show()
        self.labels, self.parts = [], []; self.rb = None
        for _ in range(3):
            Escena.app.processEvents()

    # ------------------------------------------------ objetos
    def limpiar(self):
        for it in list(self.w.items):
            self.w.removeItem(it)
        self.labels, self.parts, self.rb = [], [], None

    def camara(self, c, dist, el=18, az=-52):
        from pyqtgraph import Vector
        self.w.opts["center"] = Vector(*c); self.w.setCameraPosition(distance=dist, elevation=el, azimuth=az)

    def rejilla(self, size, step=None, z=0.0):
        g = self.gl.GLGridItem(glOptions="translucent"); g.setSize(size, size); g.setSpacing(step or size / 12, step or size / 12); g.setColor((90, 98, 110, 60)); g.translate(0, 0, z); self.w.addItem(g)
        return g

    def malla(self, V, F, color=None, colors=None, N=None, alpha=1.0, crease=38.0, encima=False):
        """Malla sombreada; alpha < 1 la hace translúcida."""
        from app import robot_shapes as S
        gl = self.gl
        if N is None:
            V, N, F = S._normals(np.asarray(V, float), np.asarray(F), crease)
        C = np.tile(rgb(color), (len(V), 1)) if colors is None else colors
        md = gl.MeshData(vertexes=np.asarray(V, np.float32), faces=np.asarray(F, np.uint32), vertexColors=np.asarray(C, np.float32)); md._vertexNormals = np.asarray(N, np.float32)
        if alpha < 1:
            C = np.array(C, np.float32); C[:, 3] = alpha; md.setVertexColors(C)
            it = gl.GLMeshItem(meshdata=md, shader="shaded_t", smooth=True, glOptions=self._trans()); it.setDepthValue(5)
        else:
            it = gl.GLMeshItem(meshdata=md, shader=self.sh, smooth=True, glOptions=self._top() if encima else "opaque")
            if encima:
                it.setDepthValue(20)
        self.w.addItem(it)
        return it

    @staticmethod
    def _trans():
        from OpenGL.GL import GL_BLEND, GL_CULL_FACE, GL_DEPTH_TEST, GL_ONE_MINUS_SRC_ALPHA, GL_SRC_ALPHA
        return {GL_DEPTH_TEST: True, GL_BLEND: True, GL_CULL_FACE: True, "glBlendFunc": (GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)}

    @staticmethod
    def _top():
        from OpenGL.GL import GL_BLEND, GL_CULL_FACE, GL_DEPTH_TEST
        return {GL_DEPTH_TEST: False, GL_BLEND: False, GL_CULL_FACE: False}

    def linea(self, P, color=COL[0], width=2.5, encima=False, alpha=1.0):
        it = self.gl.GLLinePlotItem(pos=np.asarray(P, np.float32), color=rgb(color, alpha), width=width * self.ss, antialias=True, glOptions="translucent"); self.w.addItem(it)
        if encima:
            from OpenGL.GL import GL_BLEND, GL_CULL_FACE, GL_DEPTH_TEST, GL_ONE_MINUS_SRC_ALPHA, GL_SRC_ALPHA
            it.setGLOptions({GL_DEPTH_TEST: False, GL_BLEND: True, GL_CULL_FACE: False, "glBlendFunc": (GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA)}); it.setDepthValue(19)
        return it

    def esfera(self, r, color, p=(0, 0, 0), alpha=1.0, encima=False, n=20):
        from app import robot_shapes as S
        a = np.linspace(-np.pi / 2, np.pi / 2, n); it = self.malla(*S.lathe([(r * np.cos(x), r * np.sin(x)) for x in a], 2 * n), color, alpha=alpha, crease=70, encima=encima); mover(it, p)
        return it

    def flecha(self, r, color, encima=True, punta=3.2):
        """Flecha unitaria; se coloca con `apuntar`."""
        from app import robot_shapes as S
        it = self.malla(*S.lathe([(1, 0), (1, 0.999), (1, 1.0)], 16), color, encima=encima); cab = self.malla(*S.lathe([(1, 0), (0.02, 1)], 20), color, encima=encima); it._cab, it._r, it._p = cab, r, punta
        return it

    def marco(self, L, r=None, encima=True):
        return [self.flecha(r or L * 0.035, c, encima) for c in XYZ]

    def robot(self, rb, tool=None, ghost=False):
        from app import robot_shapes as S
        self.rb = rb; self.parts = [(p, self.malla(p.v, p.f, colors=p.c, N=p.n, alpha=0.25 if ghost else 1.0, color="#000000")) for p in S.build(rb, tool)]
        return self.parts

    def encuadrar(self, rb, extra=(), k=0.92, el=18, az=-52, q=None):
        from app import robot_shapes as S
        F, o = rb.frames(rb.home if q is None else q); E = list(np.atleast_2d(extra)) if len(extra) else []
        for p, _ in self.parts:
            M = S.pose(p, F[0], o[0]); v = p.v @ M[:3, :3].T + M[:3, 3]; E += [v.min(0), v.max(0)]
        E = np.array(E); c = (E.min(0) + E.max(0)) / 2; d = float(np.linalg.norm(np.ptp(E, axis=0))); self.camara(c, k * d * max(1.0, self.size[0] / self.size[1] / 1.3), el, az)
        return d

    def pose(self, q, parts=None):
        import pyqtgraph as pg
        from app import robot_shapes as S
        F, o = self.rb.frames(np.asarray(q, float))
        for p, it in parts or self.parts:
            it.setTransform(pg.Transform3D(*S.pose(p, F[0], o[0]).flatten()))
        return F[0], o[0]

    # ------------------------------------------------ imagen
    def pixel(self, p):
        w = self.w; vp = (0, 0, w.width(), w.height())
        try:
            P = w.projectionMatrix(vp, vp)
        except TypeError:
            P = w.projectionMatrix(vp)
        m = np.array((P * w.viewMatrix()).data()).reshape(4, 4).T; c = m @ np.r_[np.asarray(p, float), 1.0]
        return ((c[0] / c[3] + 1) / 2 * self.size[0], (1 - c[1] / c[3]) / 2 * self.size[1])

    def imagen(self, etiquetas=()):
        """etiquetas: (punto 3D, texto, color[, dx, dy])."""
        from PySide6.QtGui import QImage
        Escena.app.processEvents(); g = self.w.grabFramebuffer().convertToFormat(QImage.Format.Format_RGB888)
        a = np.frombuffer(g.constBits(), np.uint8).reshape(g.height(), g.bytesPerLine())[:, :g.width() * 3].reshape(g.height(), g.width(), 3)
        im = Image.fromarray(a.copy()).resize(self.size, Image.LANCZOS); d = ImageDraw.Draw(im)
        for e in etiquetas:
            x, y = self.pixel(e[0]); dx, dy = (e[3], e[4]) if len(e) > 3 else (6, -16)
            d.text((x + dx, y + dy), e[1], fill=e[2], font=font(13, True), stroke_width=2, stroke_fill=BG)
        return im


def mover(it, p, Rm=None, s=1.0):
    import pyqtgraph as pg
    M = np.eye(4); M[:3, :3] = (np.eye(3) if Rm is None else Rm) * s; M[:3, 3] = p; it.setTransform(pg.Transform3D(*M.flatten()))


def apuntar(it, p, v):
    """Coloca la flecha en p con vector v."""
    from app import robot_shapes as S
    import pyqtgraph as pg
    L = float(np.linalg.norm(v)); it.setVisible(L > 1e-6); it._cab.setVisible(L > 1e-6)
    if L <= 1e-6:
        return
    W = S._frame(v); r = it._r; h = min(r * it._p * 2.2, 0.6 * L); k = h / (r * it._p * 2.2)
    M = np.eye(4); M[:3, :3] = W @ np.diag([r * k, r * k, L - h]); M[:3, 3] = p; it.setTransform(pg.Transform3D(*M.flatten()))
    M = np.eye(4); M[:3, :3] = W @ np.diag([r * it._p * k, r * it._p * k, h]); M[:3, 3] = np.asarray(p) + W[:, 2] * (L - h); it._cab.setTransform(pg.Transform3D(*M.flatten()))


def poner_marco(fl, o, Rm, L):
    for i, f in enumerate(fl):
        apuntar(f, o, np.asarray(Rm)[:, i] * L)


def formula(tex, size=13, color=INK, bg=BG):
    """Fórmula (mathtext) como imagen PIL."""
    import matplotlib.pyplot as plt
    k = ("f", tex, size, color)
    if k not in _F:
        f = plt.figure(figsize=(0.1, 0.1), dpi=144); f.patch.set_facecolor(bg); f.text(0, 0, tex, fontsize=size * 0.72, color=color); p = tempfile.mktemp(".png")
        f.savefig(p, bbox_inches="tight", pad_inches=0.03, facecolor=bg); plt.close(f); im = Image.open(p).convert("RGB"); _F[k] = im.resize((max(1, im.width * 100 // 144), max(1, im.height * 100 // 144)), Image.LANCZOS); os.remove(p)
    return _F[k]


class Panel:
    """Columna de texto, fórmulas y números al lado de la escena."""

    def __init__(self, w, h):
        self.im = Image.new("RGB", (w, h), BG); self.d = ImageDraw.Draw(self.im); self.y, self.w = 12, w

    def texto(self, t, size=13, color=INK, bold=False, dy=5):
        for ln in self._ajustar(t, font(size, bold)):
            self.d.text((10, self.y), ln, fill=color, font=font(size, bold)); self.y += int(size * 1.35)
        self.y += dy
        return self

    def _ajustar(self, t, f):
        out = []
        for par in t.split("\n"):
            ln = ""
            for w in par.split(" "):
                if ln and self.d.textlength(ln + " " + w, font=f) > self.w - 18:
                    out.append(ln); ln = w
                else:
                    ln = (ln + " " + w) if ln else w
            out.append(ln)
        return out

    def tex(self, t, size=13, color=INK, dy=6):
        f = formula(t, size, color)
        if f.width > self.w - 16:
            f = f.resize((self.w - 16, f.height * (self.w - 16) // f.width), Image.LANCZOS)
        self.im.paste(f, (10, self.y)); self.y += f.height + dy
        return self

    def matriz(self, M, nombre="", dec=2, colcol=None, size=12):
        f = font(size, mono=True); M = np.atleast_2d(M); cw = int(self.d.textlength("-0.00" + "0" * (dec - 2), font=f)) + 7; x0 = 10
        if nombre:
            self.d.text((x0, self.y + (len(M) * (size + 5) - size) // 2 - 2), nombre, fill=INK, font=font(size, True)); x0 += int(self.d.textlength(nombre, font=font(size, True))) + 8
        h = len(M) * (size + 5); self.d.line([(x0 + 4, self.y), (x0, self.y), (x0, self.y + h), (x0 + 4, self.y + h)], fill=MUTED, width=1)
        for i, r in enumerate(M):
            for j, v in enumerate(r):
                s = f"{v + 0.0:.{dec}f}".replace("-0." + "0" * dec, "0." + "0" * dec); self.d.text((x0 + 4 + (j + 1) * cw - self.d.textlength(s, font=f) - 3, self.y + 2 + i * (size + 5)), s, fill=colcol[j] if colcol else INK, font=f)
        x1 = x0 + 8 + M.shape[1] * cw; self.d.line([(x1 - 4, self.y), (x1, self.y), (x1, self.y + h), (x1 - 4, self.y + h)], fill=MUTED, width=1); self.y += h + 8
        return self


def juntar(a, b):
    o = Image.new("RGB", (a.width + b.width, max(a.height, b.height)), BG); o.paste(a, (0, 0)); o.paste(b, (a.width, 0)); return o


def _registrar_translucido():
    """Sombreado suave con transparencia real, para elipsoides y fantasmas."""
    from pyqtgraph.opengl import shaders as sh
    from app import shading as H
    if "shaded_t" not in sh.ShaderProgram.names:
        new = "a_position" in sh.getShaderProgram("shaded").shaders[0].code
        fr = """
        #ifdef GL_ES
        precision mediump float;
        #endif
        varying vec4 v_color; varying vec3 v_normal;
        void main() { vec3 n = normalize(v_normal); float d = 0.62 + 0.38 * abs(dot(n, normalize(vec3(-0.4, 0.7, 0.6)))); float e = pow(1.0 - abs(n.z), 2.0);
          gl_FragColor = vec4(v_color.rgb * d, min(1.0, v_color.a + 0.35 * e)); }"""
        sh.ShaderProgram("shaded_t", [sh.VertexShader(H._VERT_NEW if new else H._VERT_OLD), sh.FragmentShader(fr)])


_registrar_translucido()
