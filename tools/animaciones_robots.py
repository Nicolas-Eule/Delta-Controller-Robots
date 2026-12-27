# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Animaciones de los robots: cada rutina, cinemática directa, inversa y jacobiano (GIF en docs/img/anim).

    python tools/estudio.py                       (antes: genera los registros que se animan)
    python tools/animaciones_robots.py [rutinas|galeria|directa|inversa|jacobiano] [robot ...]
"""
import os
import sys

from _escena import BG, COL, INK, MUTED, R, Escena, Panel, apuntar, font, guardar_gif, juntar, mover, poner_marco

import numpy as np
from PIL import Image, ImageDraw

from delta_core.industrial import control as C, kinematics as K, library, routines as RT

LOG, OUT = os.path.join(R, "salida", "estudio"), os.path.join(R, "docs", "img", "anim")
NOM = {"delta": "Delta", "antropomorfico_6r": "Antropomórfico 6R", "scara": "SCARA", "paletizador": "Paletizador", "cartesiano": "Cartesiano", "cilindrico": "Cilíndrico", "polar": "Polar"}
RUT = [k for k in RT.FIELDS if k != "puntos"]; RUTN = {k: v[0] for k, v in RT.FIELDS.items()}; RUT_D = ["pick_place", "circulo", "helice", "ocho", "cuadrado"]
LEY = {"pid": "PID", "ff": "prealimentación", "ctc": "par calculado", "smc": "modos deslizantes", "mpc": "MPC"}
TOOL = {"soldadura": "antorcha", "pintura": "pistola", "paletizado": "ventosa"}


class EscDelta:
    """Robot Delta con las mallas del CAD, sin la estructura exterior."""

    def __init__(self, e, estructura=False):
        from app.robot_mesh import ASSET, RobotMeshes
        from delta_core.kinematics.analytic import fk_closed
        from delta_core.model import DeltaModel
        self.e, self.m, self.fk = e, DeltaModel.load(), fk_closed; self.M = RobotMeshes(self.m, ASSET); self.mov = {}
        pal = {0: (0.24, 0.26, 0.29, 1.0)}
        for V, F, c in self.M.static():
            if estructura or (not (c[0] > 0.95 and c[2] < 0.3) and V[:, 2].min() > -0.15):
                e.malla(V, F, colors=None, color="#%02x%02x%02x" % tuple(int(255 * max(x, 0.2)) for x in c[:3]))
        gl = e.gl
        for n, lst in self.M.parts.items():
            if n == "fijo":
                continue
            self.mov[n] = []
            for V, F, c in lst:
                c = (1.0, 0.52, 0.16, 1.0) if "brazo" in n.lower() else (max(c[0], 0.22), max(c[1], 0.23), max(c[2], 0.25), 1.0)
                md = gl.MeshData(vertexes=V.copy(), faces=F); it = gl.GLMeshItem(meshdata=md, color=c, shader=e.sh, smooth=False, glOptions="opaque"); it.md = md; e.w.addItem(it); self.mov[n].append(it)

    def pose(self, q):
        p = self.fk(self.m, q)
        for n, Vs in self.M.pose(q, p).items():
            for it, V in zip(self.mov[n], Vs):
                it.md.setVertexes(V); it.meshDataChanged()
        return p


def carga(robot, rut):
    return np.load(os.path.join(LOG, f"{robot}__{rut}.npz"))


def cuadros_rutina(robot, rut, size, n=40, ss=1.5):
    """Lista de (imagen, t, error) de la rutina con el método recomendado."""
    d = carga(robot, rut); b = str(d["mejor"]); q, p, pr, t, er = d[f"{b}_q"], d[f"{b}_p"], d["p_ref"], d["t"], d[f"{b}_err_mm"]; e = ESC(size, ss); e.limpiar()
    if robot == "delta":
        r = EscDelta(e); e.camara((0, 0, -0.175), 0.66 * max(1, size[0] / size[1] / 1.3), 14, -52); e.rejilla(0.6, 0.05, -0.36)
    else:
        rb = library.load(robot); e.robot(rb, TOOL.get(rut)); D = e.encuadrar(rb, pr[::20], 0.80, q=q[0]); e.rejilla(round(2.2 * D, 1), round(2.2 * D, 1) / 20); r = e
    e.linea(pr, COL[0], 2.0); tr = e.linea(pr[:2], COL[1], 3.0); out = []
    for k in np.linspace(0, len(t) - 1, n).astype(int):
        r.pose(q[k]); tr.setData(pos=p[:max(k, 2) + 1:max(1, len(t) // 800)].astype(np.float32)); out.append((e.imagen(), t[k], er[k]))
    return out, b, str(d["cin"])


_E = {}


def ESC(size, ss=1.5):
    """Un solo visor (los sombreadores pertenecen a su contexto): se redimensiona según la figura."""
    if "e" not in _E:
        _E["e"] = Escena(*size, ss=ss)
    e = _E["e"]
    if (e.size, e.ss) != (size, ss):
        e.size, e.ss = size, ss; e.w.resize(int(size[0] * ss), int(size[1] * ss))
        for _ in range(3):
            e.app.processEvents()
    return e


def rutinas(robot):
    for rut in (RUT_D if robot == "delta" else RUT):
        fr, b, _ = cuadros_rutina(robot, rut, (480, 340)); out = []
        for im, t, er in fr:
            o = Image.new("RGB", (480, 384), BG); o.paste(im, (0, 44)); d = ImageDraw.Draw(o); d.text((12, 6), f"{NOM[robot]} · {RUTN[rut]}", fill=INK, font=font(14, True)); d.text((12, 25), f"Control: {LEY[b]}", fill=MUTED, font=font(12))
            d.text((468, 25), f"t = {t:5.2f} s   error {er:4.2f} mm", fill=MUTED, font=font(12), anchor="ra"); out.append(o)
        print(robot, rut, guardar_gif(os.path.join(OUT, f"{robot}_{rut}.gif"), out) // 1024, "KB", flush=True)


def galeria(robot):
    """Todas las rutinas de un robot a la vez."""
    L = RUT_D if robot == "delta" else RUT; col = 5 if robot == "delta" else 4; w, h = (220, 250) if col == 5 else (270, 220); T = [cuadros_rutina(robot, r, (w, h - 22), 36, 2)[0] for r in L]; out = []
    fil = -(-len(L) // col)
    for i in range(36):
        o = Image.new("RGB", (col * w, fil * h), BG); d = ImageDraw.Draw(o)
        for j, r in enumerate(L):
            x, y = j % col * w, j // col * h; o.paste(T[j][i][0], (x, y + 22)); d.text((x + 8, y + 5), RUTN[r].replace(" con oscilación", ""), fill=INK, font=font(12, True))
        out.append(o)
    print(robot, "galería", guardar_gif(os.path.join(OUT, f"{robot}_galeria.gif"), out, 11, 80, 45) // 1024, "KB", flush=True)


# ------------------------------------------------------------------ cinemática
QF = {"antropomorfico_6r": [35, 30, 10, 40, 45, 60], "scara": [30, 60, -0.15, 60], "paletizador": [25, 25, 35, 60], "cartesiano": [0.75, 0.25, -0.35], "cilindrico": [35, 0.4, 0.3, 60], "polar": [30, -20, 0.4]}
SP = (480, 380); PW = 330


def rad(rb, q):
    return np.where(rb.mrev, np.radians(q), np.asarray(q, float))


def mm(p):
    return "(" + ", ".join(f"{int(round(1e3 * x))}" for x in p) + ") mm"


def suave(x):
    x = np.clip(x, 0, 1); return x * x * x * (10 - 15 * x + 6 * x * x)


def qtxt(rb, i, q):
    return (f"{np.degrees(q) + 0.0:.0f}°" if rb.mrev[i] else f"{q * 1e3 + 0.0:.0f} mm").replace("-0°", "0°") if abs(q) < 0.008 else (f"{np.degrees(q):.0f}°" if rb.mrev[i] else f"{q * 1e3:.0f} mm")


def directa(robot):
    """Mueve un eje a la vez y muestra cómo se encadenan los marcos hasta el TCP."""
    if robot == "delta":
        return directa_delta()
    rb = library.load(robot); q1 = rad(rb, QF[robot]); q0 = np.clip(np.zeros(rb.n), rb.q_min, rb.q_max); e = ESC(SP); e.limpiar(); e.robot(rb); P = [rb.fk(q0)[0], rb.fk(q1)[0]]
    D = e.encuadrar(rb, P, 0.95, q=q1); e.rejilla(round(2 * D, 1), round(2 * D, 1) / 20); L = 0.13 * D; mk = [e.marco(L * 0.8, L * 0.03) for _ in range(rb.ns)]; tcp = e.marco(L * 1.2, L * 0.045); eje = e.linea(np.zeros((2, 3)), COL[6], 3, True); out = []; m = 9
    for i in list(range(rb.n)) + [rb.n]:
        for s in (np.linspace(0, 1, m) if i < rb.n else [1] * 10):
            q = np.where(np.arange(rb.n) < i, q1, q0).astype(float)
            if i < rb.n:
                q[i] = q0[i] + (q1[i] - q0[i]) * suave(s)
            F, o = e.pose(q); p, Rt = rb.fk(q)
            for k in range(rb.ns):
                poner_marco(mk[k], o[k], F[k], L * 0.75)
            poner_marco(tcp, p, Rt, L * 1.1)
            if i < rb.n:
                k = int(np.argmax(np.abs(rb.A[:, i]) > 0.5)); a = F[k] @ rb.ax[k]; eje.setData(pos=np.array([o[k] - a * 2.2 * L, o[k] + a * 2.2 * L], np.float32))
            eje.setVisible(i < rb.n); pn = Panel(PW, SP[1]); pn.texto("Cinemática directa", 16, bold=True, dy=0); pn.texto("De los ejes a la posición de la herramienta", 12, MUTED)
            pn.tex(r"$T(q)=T_1(q_1)\,T_2(q_2)\cdots T_{%d}(q_{%d})\,T_{tcp}$" % (rb.ns, rb.n) if rb.ns == rb.n else r"$T(q)=T_1\,T_2\cdots T_{%d}\,T_{tcp},\quad q_s=A\,q$" % rb.ns, 14)
            for j in range(rb.n):
                pn.d.text((10 + (j % 3) * 104, pn.y + (j // 3) * 18), f"q{j + 1} = {qtxt(rb, j, q[j])}", fill=COL[6] if j == i else INK, font=font(12, j == i))
            pn.y += (rb.n + 2) // 3 * 18 + 8; pn.matriz(np.vstack([np.column_stack([Rt, p]), [0, 0, 0, 1]]), "T =", 2, ["#d9363e", "#1f9d55", "#257de0", INK]); pn.texto(f"TCP = {mm(p)}", 13, bold=True)
            pn.texto(f"Se mueve: {rb.motors[i].nombre} ({'gira' if rb.mrev[i] else 'avanza'})" if i < rb.n else "Cada columna de color es un eje del marco de la herramienta.", 12, COL[6] if i < rb.n else MUTED); out.append(juntar(e.imagen(), pn.im))
    print(robot, "directa", guardar_gif(os.path.join(OUT, f"{robot}_directa.gif"), out, 11) // 1024, "KB", flush=True)


def soluciones(rb, p, Rd, q):
    """Soluciones analíticas (sin filtrar por límites) para dibujar las ramas."""
    S = [np.array(s, float) for s in K.ANALYTIC[rb.analitica](rb, p, Rd, q)]; U = []
    for s in S:
        X = rb.skeleton(s)
        if not any(np.abs(X - Y).max() < 1e-3 for _, Y in U):
            U.append((s, X))
    return U


INV = {
    "antropomorfico_6r": ("Se separa la muñeca (Pieper)", [r"$p_w=p-d_6\,R\,\hat x$", r"$q_1=\mathrm{atan2}(p_{wy},p_{wx})$", r"$\cos\gamma=\frac{x^2+z^2-L_2^2-L_3^2}{2L_2L_3}$", r"$R_{36}=R_{03}^T R\;\to\;q_4,q_5,q_6$"], "Las líneas son las otras posturas que llegan al mismo punto."),
    "scara": ("Triángulo de dos barras en el plano", [r"$\cos q_2=\frac{x^2+y^2-L_1^2-L_2^2}{2L_1L_2}$", r"$q_1=\mathrm{atan2}(y,x)-\mathrm{atan2}(L_2s_2,L_1+L_2c_2)$", r"$q_3=z-z_0,\quad q_4=\psi-q_1-q_2$"], "Codo a la izquierda o a la derecha: dos soluciones."),
    "paletizador": ("Triángulo vertical con paralelogramos", [r"$q_1=\mathrm{atan2}(y,x)$", r"$\cos\gamma=\frac{x_r^2+z_r^2-L_2^2-L_3^2}{2L_2L_3}$", r"$q_3=q_2+\gamma-\pi/2$"], "q₃ es el ángulo del antebrazo respecto al suelo: no depende de q₂."),
    "cartesiano": ("Un eje por coordenada", [r"$q_1=x-x_0$", r"$q_2=y-y_0$", r"$q_3=z-z_0$"], "Una sola solución y ningún acople."),
    "cilindrico": ("Coordenadas cilíndricas", [r"$q_1=\mathrm{atan2}(y,x)$", r"$q_2=z-z_0$", r"$q_3=\sqrt{x^2+y^2}-r_0$", r"$q_4=\psi-q_1$"], "Cada eje es una coordenada cilíndrica del punto."),
    "polar": ("Coordenadas esféricas", [r"$q_1=\mathrm{atan2}(y,x)$", r"$q_2=\mathrm{atan2}(-(z-z_c),\sqrt{x^2+y^2})$", r"$q_3=\sqrt{x^2+y^2+(z-z_c)^2}-r_0$"], "Cada eje es una coordenada esférica del punto."),
}


def inversa(robot):
    """El punto deseado se mueve y se resuelven los ejes; se dibujan las otras ramas."""
    if robot == "delta":
        return inversa_delta()
    rb = library.load(robot); e = ESC(SP); e.limpiar(); e.robot(rb); c = rb.centro.copy(); s = 0.28 * np.linalg.norm(c[:2]); n = 44; th = np.linspace(0, 2 * np.pi, n, endpoint=False)
    P = c + np.stack([0.45 * s * np.sin(2 * th), s * np.cos(th), 0.35 * s * np.sin(th)], 1); q = rb.home; sc = K.seeds(rb); Rd = K.target_R(rb, np.array(0.0)); Q = []
    for sd in sc:
        try:
            q = K.ik_analytic(rb, P[0], Rd, sd); break
        except K.IKError:
            continue
    for p in P:
        q = K.ik_analytic(rb, p, Rd, q); Q.append(q)
    D = e.encuadrar(rb, P, 0.95, q=Q[0]); e.rejilla(round(2 * D, 1), round(2 * D, 1) / 20); e.linea(np.vstack([P, P[:1]]), COL[0], 2.5); bola = e.esfera(0.018 * D, COL[1], encima=True)
    pal = [COL[6], COL[2], COL[4], COL[3], COL[7], COL[5], COL[1], COL[0]]; lin = [e.linea(np.zeros((2, 3)), pal[i], 3, True, 0.8) for i in range(8)]; tri = e.linea(np.zeros((2, 3)), INK, 2.5, True); tit, eqs, nota = INV[robot]; out = []
    for p, q in zip(P, Q):
        F, o = e.pose(q); mover(bola, p); act = rb.skeleton(q); U = [X for _, X in soluciones(rb, p, Rd, q) if np.abs(X[:-1] - act[:-1]).max() > 1e-3]; U = [X for i, X in enumerate(U) if not any(np.abs(X - Y).max() < 0.02 * D for Y in U[:i])]
        for i, l in enumerate(lin):
            l.setVisible(i < len(U))
            if i < len(U):
                l.setData(pos=U[i].astype(np.float32))
        tri.setData(pos=act.astype(np.float32)); pn = Panel(PW, SP[1]); pn.texto("Cinemática inversa", 16, bold=True, dy=0); pn.texto(tit, 12, MUTED); pn.texto(f"Se pide: {mm(p)}", 13, COL[1], True)
        for t in eqs:
            pn.tex(t, 14)
        for j in range(rb.n):
            pn.d.text((10 + (j % 3) * 104, pn.y + (j // 3) * 18), f"q{j + 1} = {qtxt(rb, j, q[j])}", fill=INK, font=font(12, True))
        pn.y += (rb.n + 2) // 3 * 18 + 8; pn.texto(nota, 12, MUTED); out.append(juntar(e.imagen([(p, "objetivo", COL[1])]), pn.im))
    print(robot, "inversa", guardar_gif(os.path.join(OUT, f"{robot}_inversa.gif"), out, 11) // 1024, "KB", flush=True)


def elipsoide(J, p, esc):
    U, s, _ = np.linalg.svd(J); return U, np.maximum(s, 1e-3 * s[0]) * esc


JQ = {"antropomorfico_6r": ([0, 10, 35, 0, 45, 0], [0, 62, -48, 0, 40, 0]), "scara": ([10, 100, -0.1, 0], [-10, 6, -0.1, 0]), "paletizador": ([0, 0, 25, 0], [0, 60, -8, 0]), "cartesiano": ([0.3, -0.2, -0.45], [0.8, 0.2, -0.15]), "cilindrico": ([-15, 0.2, 0.05, 0], [25, 0.4, 0.45, 0]), "polar": ([-15, 15, 0.05], [20, -35, 0.5])}


def jacobiano(robot):
    """Columnas del jacobiano (velocidad que da cada eje) y elipsoide de manipulabilidad."""
    if robot == "delta":
        return jacobiano_delta()
    rb = library.load(robot); qa, qb = rad(rb, JQ[robot][0]), rad(rb, JQ[robot][1]); e = ESC(SP); e.limpiar(); e.robot(rb); D = e.encuadrar(rb, [rb.fk(qa)[0], rb.fk(qb)[0]], 1.15, q=(qa + qb) / 2); e.rejilla(round(2 * D, 1), round(2 * D, 1) / 20)
    pal = COL[:rb.n]; fl = [e.flecha(0.007 * D, c) for c in pal]; el = e.esfera(1.0, COL[6], alpha=0.28, n=16); L0 = np.where(rb.mrev, 1.0, 0.45 * np.linalg.norm(rb.centro)); n = 44; out = []; smax = max(np.linalg.svd(rb.jacobian(q)[:3] * L0, compute_uv=False)[0] for q in (qa, qb)); esc = 0.30 * D / smax
    for i in range(n):
        q = qa + (qb - qa) * (0.5 - 0.5 * np.cos(2 * np.pi * i / n)); e.pose(q); p, _ = rb.fk(q); J = rb.jacobian(q)[:3]; Js = J * L0
        for k, f in enumerate(fl):
            apuntar(f, p, Js[:, k] * esc)
        U, s = elipsoide(Js, p, esc)
        import pyqtgraph as pg
        M = np.eye(4); M[:3, :3] = U @ np.diag(s) * 0.8; M[:3, 3] = p; el.setTransform(pg.Transform3D(*M.flatten())); sv = np.linalg.svd(Js, compute_uv=False); w = float(np.prod(sv)); wr = w / WMAX.setdefault(robot, max(np.prod(np.linalg.svd(rb.jacobian(qa + (qb - qa) * x)[:3] * L0, compute_uv=False)) for x in np.linspace(0, 1, 30)))
        pn = Panel(PW, SP[1]); pn.texto("Jacobiano", 16, bold=True, dy=0); pn.texto("Cuánto se mueve la herramienta con cada eje", 12, MUTED); pn.tex(r"$\dot p=J(q)\,\dot q,\qquad J=[\,J_1\;J_2\cdots J_{%d}\,]$" % rb.n, 14)
        pn.matriz(J, "J =", 2, pal, 11 if rb.n > 4 else 12); pn.texto("Una columna y una flecha por eje, del mismo color", 11, MUTED); pn.tex(r"$w=\sigma_1\sigma_2\sigma_3$", 14, dy=2); y = pn.y; pn.d.rectangle((10, y, 10 + 220, y + 12), outline=MUTED); pn.d.rectangle((10, y, 10 + 220 * wr, y + 12), fill=COL[6] if wr > 0.25 else COL[7]); pn.d.text((238, y - 2), f"{100 * wr:.0f} %", fill=INK, font=font(12, True)); pn.y += 20
        kap = sv[0] / max(sv[2], 1e-9); pn.texto(f"κ = {kap:.1f}" if kap < 100 else "κ > 100", 13, bold=True, dy=2); pn.texto("Cerca de una singularidad: pierde una dirección" if wr < 0.25 else "Se mueve con facilidad en todas las direcciones" if kap < 6 else "Hay direcciones más difíciles que otras", 12, COL[7] if wr < 0.25 else MUTED); out.append(juntar(e.imagen(), pn.im))
    print(robot, "jacobiano", guardar_gif(os.path.join(OUT, f"{robot}_jacobiano.gif"), out, 11) // 1024, "KB", flush=True)


WMAX = {}


# ------------------------------------------------------------------ Delta
def _delta():
    from delta_core.kinematics import geometry as G
    e = ESC(SP); e.limpiar(); r = EscDelta(e); e.camara((0, 0, -0.17), 0.82, 14, -52); e.rejilla(0.6, 0.05, -0.36); return e, r, r.m, G


def directa_delta():
    e, r, m, G = _delta(); q1 = np.radians([62, 40, 78]); q0 = np.radians([55, 55, 55]); from app import robot_shapes as S
    esf = [e.esfera(m.L2, c, alpha=0.10, n=22) for c in (COL[0], COL[2], COL[3])]; pt = [e.esfera(0.007, c, encima=True) for c in (COL[0], COL[2], COL[3])]; tc = e.esfera(0.009, COL[1], encima=True); esp = e.esfera(0.007, COL[7], encima=True); ln = [e.linea(np.zeros((2, 3)), c, 2.5, True) for c in (COL[0], COL[2], COL[3])]; out = []
    for i in range(4):
        for s in (np.linspace(0, 1, 11) if i < 3 else [1] * 10):
            q = np.where(np.arange(3) < i, q1, q0).astype(float)
            if i < 3:
                q[i] = q0[i] + (q1[i] - q0[i]) * suave(s)
            p = r.pose(q); E = G.elbows(m, q); pu = r.fk(m, q, lower=False)
            for k in range(3):
                mover(esf[k], E[k]); mover(pt[k], E[k]); ln[k].setData(pos=np.array([E[k], p], np.float32))
            mover(tc, p); mover(esp, pu); pn = Panel(PW, SP[1]); pn.texto("Cinemática directa", 16, bold=True, dy=0); pn.texto("Tres esferas que se cortan en un punto", 12, MUTED); pn.tex(r"$\|p-e_i(q_i)\|^2=L_2^2,\qquad i=1,2,3$", 14)
            pn.texto("Cada codo solo permite que la plataforma esté sobre una esfera de radio L₂. Las tres se cortan en dos puntos: el naranja es el real y el rojo, la solución espejo.", 12)
            for j in range(3):
                pn.d.text((10 + j * 100, pn.y), f"q{j + 1} = {np.degrees(q[j]):.0f}°", fill=(COL[0], COL[2], COL[3])[j], font=font(13, True))
            pn.y += 26; pn.texto(f"TCP = {mm(p)}", 13, COL[1], True); pn.texto(f"Espejo: z = {pu[2] * 1e3:.0f} mm", 12, COL[7]); out.append(juntar(e.imagen(), pn.im))
    print("delta directa", guardar_gif(os.path.join(OUT, "delta_directa.gif"), out, 11) // 1024, "KB", flush=True)


def inversa_delta():
    from delta_core.kinematics.analytic import ik_closed
    e, r, m, G = _delta(); n = 44; th = np.linspace(0, 2 * np.pi, n, endpoint=False); P = np.stack([0.055 * np.cos(th), 0.055 * np.sin(th), -0.30 + 0.02 * np.sin(2 * th)], 1); e.linea(np.vstack([P, P[:1]]), COL[0], 2.5); C3 = (COL[0], COL[2], COL[3])
    H = G.shoulders(m); a = np.linspace(0, 2 * np.pi, 60); cir = [e.linea(np.array([[*(H[k] + (G.elbows(m, np.full(3, x))[k] - H[k]))] for x in a]), C3[k], 2.0, True, 0.7) for k in range(3)]; b = e.esfera(0.009, COL[1], encima=True); ln = [e.linea(np.zeros((3, 3)), c, 3.5, True) for c in C3]; out = []
    for p in P:
        q = ik_closed(m, p); r.pose(q); E = G.elbows(m, q); mover(b, p)
        for k in range(3):
            ln[k].setData(pos=np.array([H[k], E[k], p], np.float32))
        pn = Panel(PW, SP[1]); pn.texto("Cinemática inversa", 16, bold=True, dy=0); pn.texto("Cada brazo se resuelve por separado", 12, MUTED); pn.texto(f"Se pide: {mm(p)}", 13, COL[1], True)
        pn.tex(r"$E_i\cos q_i+F_i\sin q_i+G_i=0$", 14); pn.tex(r"$t_i=\tan(q_i/2)=\frac{-F_i\pm\sqrt{E_i^2+F_i^2-G_i^2}}{G_i-E_i}$", 14); pn.texto("El codo debe estar en su círculo y a una distancia L₂ de la plataforma. Hay dos cortes; se usa el codo hacia afuera.", 12)
        for j in range(3):
            pn.d.text((10 + j * 100, pn.y), f"q{j + 1} = {np.degrees(q[j]):.0f}°", fill=C3[j], font=font(13, True))
        out.append(juntar(e.imagen([(p, "objetivo", COL[1])]), pn.im))
    print("delta inversa", guardar_gif(os.path.join(OUT, "delta_inversa.gif"), out, 11) // 1024, "KB", flush=True)


def jacobiano_delta():
    from delta_core.kinematics.analytic import ik_closed
    import pyqtgraph as pg
    e, r, m, G = _delta(); C3 = (COL[0], COL[2], COL[3]); n = 44; fl = [e.flecha(0.0045, c) for c in C3]; el = e.esfera(1.0, COL[6], alpha=0.28, n=16); out = []; W = [abs(np.linalg.det(G.jacobian(m, np.array([x, 0, -0.30]), ik_closed(m, np.array([x, 0, -0.30]))))) for x in np.linspace(0, 0.1, 9)]; w0 = max(W)
    for i in range(n):
        a = 2 * np.pi * i / n; p = np.array([0.10 * np.sin(a), 0.03 * np.sin(2 * a), -0.29 + 0.045 * np.cos(a)]); q = ik_closed(m, p); r.pose(q); J = G.jacobian(m, p, q); esc = 0.55
        for k in range(3):
            apuntar(fl[k], p, J[:, k] * esc)
        U, s = elipsoide(J, p, esc); M = np.eye(4); M[:3, :3] = U @ np.diag(s) * 0.8; M[:3, 3] = p; el.setTransform(pg.Transform3D(*M.flatten())); sv = np.linalg.svd(J, compute_uv=False)
        pn = Panel(PW, SP[1]); pn.texto("Jacobiano", 16, bold=True, dy=0); pn.texto("Derivando la condición de las tres barras", 12, MUTED); pn.tex(r"$A\,\dot p=B\,\dot q\;\;\Rightarrow\;\;J=A^{-1}B$", 14); pn.tex(r"$A_i=(p-e_i)^T,\quad B_{ii}=(p-e_i)^T\,\partial e_i/\partial q_i$", 13); pn.matriz(J, "J =", 3, C3)
        pn.texto("Los tres motores empujan a la vez: por eso el Delta es rápido y liviano.", 12, MUTED); pn.texto(f"κ = {sv[0] / sv[2]:.1f}", 13, bold=True, dy=2); pn.texto("Cerca de 1 en el centro; crece hacia los bordes.", 12, MUTED); out.append(juntar(e.imagen(), pn.im))
    print("delta jacobiano", guardar_gif(os.path.join(OUT, "delta_jacobiano.gif"), out, 11) // 1024, "KB", flush=True)


if __name__ == "__main__":
    F = dict(rutinas=rutinas, galeria=galeria, directa=directa, inversa=inversa, jacobiano=jacobiano); a = sys.argv[1:]; fs = [x for x in a if x in F] or list(F); rs = [x for x in a if x in NOM] or list(NOM)
    for r in rs:
        for f in fs:
            F[f](r)
    sys.stdout.flush(); os._exit(0)
