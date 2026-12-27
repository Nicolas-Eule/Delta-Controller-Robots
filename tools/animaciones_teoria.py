# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Animaciones de la sección formativa (docs/aprende). Cada una resuelve de verdad el problema que muestra.

    python tools/animaciones_teoria.py [nombre ...]        (sin nombres: todas)
"""
import os
import sys

from _escena import BG, COL, INK, MUTED, R, XYZ, Escena, Panel, apuntar, font, guardar_gif, juntar, mover, poner_marco, rgb

import matplotlib.pyplot as plt
import numpy as np
from PIL import Image
from scipy.integrate import solve_ivp
from scipy.linalg import expm, solve_continuous_are

OUT = os.path.join(R, "docs", "img", "aprende")
AZ, NA, VE, AM, RO, MO = COL[0], COL[1], COL[2], COL[3], XYZ[0], COL[6]
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "axes.edgecolor": MUTED, "axes.labelcolor": INK, "text.color": INK, "xtick.color": MUTED, "ytick.color": MUTED, "axes.spines.top": False, "axes.spines.right": False, "figure.facecolor": BG, "axes.facecolor": BG, "legend.frameon": False, "grid.color": "#e3e6eb", "axes.axisbelow": True})
T = {}


def anim(f):
    T[f.__name__] = f; return f


def fig(n=1, w=640, h=340, **k):
    f, a = plt.subplots(1, n, figsize=(w / 100, h / 100), dpi=100, **k); return f, a


def cuadro(f):
    f.canvas.draw(); return Image.fromarray(np.asarray(f.canvas.buffer_rgba())[..., :3].copy())


def grabar(f, paso, n, nombre, fps=14, pausa=8):
    """Llama paso(i) para i = 0…n-1 y deja quieto el último cuadro."""
    L = []
    for i in range(n):
        paso(i); L.append(cuadro(f))
    plt.close(f); fin(nombre, L, fps, pausa)


def fin(nombre, L, fps=12, pausa=0):
    L += [L[-1]] * pausa; print(nombre, guardar_gif(os.path.join(OUT, nombre + ".gif"), L, fps) // 1024, "KB", flush=True)


def limpio(a, t="", igual=True):
    a.set_title(t, loc="left", size=10, weight="bold")
    if igual:
        a.set_aspect("equal"); a.set_xticks([]); a.set_yticks([])
        for s in a.spines.values():
            s.set_visible(False)


_E = {}


def esc(w=640, h=400):
    if "e" not in _E:
        _E["e"] = Escena(w, h)
    e = _E["e"]; e.limpiar(); e.size = (w, h); e.w.resize(int(w * e.ss), int(h * e.ss))
    for _ in range(3):
        e.app.processEvents()
    return e


def rot(k, a):
    k = np.asarray(k, float); k = k / np.linalg.norm(k); K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]]); return np.eye(3) + np.sin(a) * K + (1 - np.cos(a)) * K @ K


def suave(x):
    x = np.clip(x, 0, 1); return x * x * x * (10 - 15 * x + 6 * x * x)


def rampa(z, a="#dbe9fb", b="#1c5fb8"):
    z = (z - z.min()) / max(np.ptp(z), 1e-12); A, B = np.array(rgb(a)), np.array(rgb(b)); return A + (B - A) * z[:, None]


def superficie(e, X, Y, Z, colores=None, alpha=1.0):
    """Malla de una superficie z(x, y), visible por las dos caras."""
    n, m = X.shape; V = np.stack([X, Y, Z], -1).reshape(-1, 3); i = np.arange(n * m).reshape(n, m); q = np.stack([i[:-1, :-1], i[1:, :-1], i[1:, 1:], i[:-1, 1:]], -1).reshape(-1, 4); F = np.vstack([q[:, [0, 1, 2]], q[:, [0, 2, 3]]])
    d1, d2 = np.gradient(np.stack([X, Y, Z], -1), axis=0), np.gradient(np.stack([X, Y, Z], -1), axis=1); N = np.cross(d1, d2).reshape(-1, 3); N /= np.linalg.norm(N, axis=1)[:, None] + 1e-12
    if N[:, 2].mean() < 0:
        N, F = -N, F[:, ::-1]
    C = rampa(Z.ravel()) if colores is None else colores
    return e.malla(V, F, colors=C, N=N, alpha=alpha)


def malla_lineas(e, X, Y, Z, k=4, c="#5b7fae", dz=0.004):
    for i in range(0, X.shape[0], k):
        e.linea(np.stack([X[i], Y[i], Z[i] + dz], -1), c, 0.8, alpha=0.5)
    for j in range(0, X.shape[1], k):
        e.linea(np.stack([X[:, j], Y[:, j], Z[:, j] + dz], -1), c, 0.8, alpha=0.5)


# ---------------------------------------------------------------- brazo plano de dos barras (ejemplo de toda la sección)
L1 = L2 = 1.0; m1 = m2 = 1.0; I0 = 1 / 12; G = 9.81


def fk2(q):
    a, b = q[0], q[0] + q[1]; return np.array([[0, 0], [L1 * np.cos(a), L1 * np.sin(a)], [L1 * np.cos(a) + L2 * np.cos(b), L1 * np.sin(a) + L2 * np.sin(b)]])


def J2(q):
    a, b = q[0], q[0] + q[1]; return np.array([[-L1 * np.sin(a) - L2 * np.sin(b), -L2 * np.sin(b)], [L1 * np.cos(a) + L2 * np.cos(b), L2 * np.cos(b)]])


def M2(q):
    c = np.cos(q[1]); a = I0 + m1 / 4 + I0 + m2 * (1 + 0.25 + c); b = I0 + m2 * (0.25 + 0.5 * c); return np.array([[a, b], [b, I0 + m2 / 4]])


def h2(q, v):
    s = 0.5 * m2 * np.sin(q[1]); return np.array([-s * (2 * v[0] * v[1] + v[1] ** 2), s * v[0] ** 2])


def g2(q):
    return G * np.array([(m1 / 2 + m2) * np.cos(q[0]) + m2 / 2 * np.cos(q[0] + q[1]), m2 / 2 * np.cos(q[0] + q[1])])


def V2(q):
    return G * (m1 / 2 * np.sin(q[0]) + m2 * (np.sin(q[0]) + 0.5 * np.sin(q[0] + q[1])))


# ================================================================ Bloque 1. Geometría
@anim
def so2():
    """Una matriz de rotación: sus columnas son los ejes girados."""
    f, a = fig(2); a[0].set_xlim(-1.4, 1.4); a[0].set_ylim(-1.4, 1.4); limpio(a[0], "El marco gira"); t = np.linspace(0, 2 * np.pi, 100); a[0].plot(np.cos(t), np.sin(t), color="#d5dae2", lw=1)
    P = np.array([[0, 0], [0.7, 0], [0.7, 0.18], [0.18, 0.18], [0.18, 0.5], [0, 0.5], [0, 0]]); l, = a[0].plot([], [], color=INK, lw=1.5); fi = a[0].fill([0], [0], color="#cfe0f8", zorder=0)[0]; q = [a[0].annotate("", (1, 0), (0, 0), arrowprops=dict(arrowstyle="-|>", color=c, lw=2.5)) for c in XYZ[:2]]
    a[1].axis("off"); a[1].set_xlim(0, 1); a[1].set_ylim(0, 1); a[1].text(0, 0.93, "La matriz guarda los dos ejes", size=10, weight="bold"); tx = [a[1].text(x, y, "", size=17, color=c, family="DejaVu Sans Mono", ha="right") for x, y, c in ((0.48, 0.6, XYZ[0]), (0.48, 0.42, XYZ[0]), (0.88, 0.6, XYZ[1]), (0.88, 0.42, XYZ[1]))]; a[1].text(0.02, 0.51, "R =", size=15); tt = a[1].text(0.02, 0.22, "", size=11); a[1].text(0.02, 0.08, r"$R^TR=I,\quad \det R=1$", size=12, color=MUTED)

    def p(i):
        th = 2 * np.pi * i / 60; M = np.array([[np.cos(th), -np.sin(th)], [np.sin(th), np.cos(th)]]); X = P @ M.T; l.set_data(*X.T); fi.set_xy(X)
        for k in (0, 1):
            q[k].xy = M[:, k]
        for k, v in enumerate((M[0, 0], M[1, 0], M[0, 1], M[1, 1])):
            tx[k].set_text(f"{v:+.2f}")
        tt.set_text(f"ángulo = {np.degrees(th):.0f}°")
    grabar(f, p, 60, "so2", 15, 0)


@anim
def so3():
    """Toda rotación es un giro alrededor de un eje (Euler, Rodrigues, mapa exponencial)."""
    e = esc(440, 380); e.camara((0, 0, 0), 4.6, 20, -55); w = np.array([1, 0.6, 1.4]); w /= np.linalg.norm(w); e.esfera(1.0, AZ, alpha=0.08, n=26); e.rejilla(3, 0.25, -1.05); base = e.marco(1, 0.012); poner_marco(base, np.zeros(3), np.eye(3), 1.0); mk = e.marco(1, 0.03); ej = e.flecha(0.02, MO); apuntar(ej, -1.3 * w, 2.7 * w); ar = [e.linea(np.zeros((2, 3)), c, 2.5) for c in XYZ]; out = []
    for i in range(48):
        th = 2 * np.pi / 3 * suave(i / 40) if i < 41 else 2 * np.pi / 3; Rm = rot(w, th); poner_marco(mk, np.zeros(3), Rm, 1.0)
        for k in range(3):
            ar[k].setData(pos=np.array([rot(w, x)[:, k] for x in np.linspace(0, max(th, 1e-3), 30)], np.float32))
        pn = Panel(300, 380); pn.texto("Una rotación, un eje y un ángulo", 14, bold=True, dy=4); pn.tex(r"$R=e^{[\omega]\theta}$", 16); pn.tex(r"$=I+\sin\theta\,[\omega]+(1-\cos\theta)\,[\omega]^2$", 13); pn.texto(f"eje ω = ({w[0]:.2f}, {w[1]:.2f}, {w[2]:.2f})", 12, MO, True); pn.texto(f"ángulo θ = {np.degrees(th):.0f}°", 13, bold=True); pn.matriz(Rm, "R =", 2, XYZ); pn.texto("Los arcos son los caminos que siguen los tres ejes sobre la esfera.", 12, MUTED); out.append(juntar(e.imagen([(1.45 * w, "ω", MO)]), pn.im))
    fin("so3", out, 12, 6)


def euler_R(a, b, c):
    return rot((0, 0, 1), a) @ rot((0, 1, 0), b) @ rot((1, 0, 0), c)


def q_de(Rm):
    from scipy.spatial.transform import Rotation as Q
    return Q.from_matrix(Rm)


@anim
def cuaternion3d():
    """Interpolar ángulos de Euler no da el camino más corto; slerp sí."""
    from scipy.spatial.transform import Slerp
    A, B = np.radians([0, -58, 0]), np.radians([165, -60, 172]); RA, RB = euler_R(*A), euler_R(*B); s = Slerp([0, 1], q_de(np.stack([RA, RB]))); e = esc(440, 380); e.camara((0, 0, 0.1), 3.9, 28, 60); e.esfera(1.0, AZ, alpha=0.10, n=26); e.rejilla(3, 0.25, -1.05); u = np.linspace(0, 1, 60); Pe = np.array([euler_R(*(A + (B - A) * x))[:, 1] for x in u]); Pq = s(u).as_matrix()[:, :, 1]
    e.linea(Pe * 1.005, NA, 2, alpha=0.35); e.linea(Pq * 1.005, AZ, 2, alpha=0.35); le, lq = e.linea(Pe[:2], NA, 4), e.linea(Pq[:2], AZ, 4); fe, fq = e.flecha(0.025, NA), e.flecha(0.025, AZ); de = [np.degrees(np.sum([(q_de(euler_R(*(A + (B - A) * u[i])).T @ euler_R(*(A + (B - A) * u[i + 1])))).magnitude() for i in range(k)])) for k in range(60)]; tot = np.degrees((q_de(RA).inv() * q_de(RB)).magnitude()); out = []
    for i in range(48):
        k = min(59, int(59 * suave(i / 42))); le.setData(pos=Pe[:k + 2].astype(np.float32) * 1.005); lq.setData(pos=Pq[:k + 2].astype(np.float32) * 1.005); apuntar(fe, np.zeros(3), Pe[k]); apuntar(fq, np.zeros(3), Pq[k]); q = s(u[k]).as_quat(); pn = Panel(300, 380); pn.texto("De una orientación a otra", 14, bold=True, dy=4); pn.texto("Con cuaterniones (slerp)", 13, AZ, True, 2); pn.tex(r"$q(s)=\frac{\sin((1-s)\Omega)}{\sin\Omega}q_0+\frac{\sin(s\Omega)}{\sin\Omega}q_1$", 13); pn.texto(f"Ha girado {tot * u[k]:.0f}° de {tot:.0f}°", 13); pn.texto(f"q = ({q[3]:.2f}, {q[0]:.2f}, {q[1]:.2f}, {q[2]:.2f})", 12, MUTED, dy=14); pn.texto("Interpolando ángulos de Euler", 13, NA, True, 2); pn.texto(f"Ha girado {de[k]:.0f}° de {de[-1]:.0f}°", 13); pn.texto("Llega a la misma orientación, pero da un rodeo.", 12, MUTED); out.append(juntar(e.imagen(), pn.im))
    fin("cuaternion3d", out, 12, 8)


@anim
def giro_instantaneo():
    """En el plano, todo movimiento rígido es un giro alrededor de un punto."""
    f, a = plt.subplots(figsize=(6.4, 3.4), dpi=100); a.set_xlim(-0.4, 6); a.set_ylim(-0.5, 3.2); limpio(a, "Cualquier movimiento plano es un giro alrededor de un centro"); S = np.array([[0, 0], [1.1, 0], [1.1, 0.6], [0, 0.6]]); p0, a0, p1, a1 = np.array([0.4, 0.2]), 0.0, np.array([4.6, 0.9]), 1.7
    Rm = lambda x: np.array([[np.cos(x), -np.sin(x)], [np.sin(x), np.cos(x)]]); D = Rm(a1 - a0); c = np.linalg.solve(np.eye(2) - D, p1 - D @ p0)
    for p, x, col in ((p0, a0, "#cfd6e0"), (p1, a1, "#cfd6e0")):
        a.fill(*(S @ Rm(x).T + p).T, color=col)
    a.plot(*c, "o", color=MO, ms=8); a.text(c[0] + 0.12, c[1] + 0.05, "centro", color=MO, weight="bold"); g = a.fill([0], [0], color=AZ, alpha=0.75)[0]; r = [a.plot([], [], color=MO, lw=1, ls="--")[0] for _ in S]; tr = [a.plot([], [], color=AZ, lw=1.4)[0] for _ in S]; H = []

    def q(i):
        s = suave(i / 44); X = (S @ Rm(a0).T + p0 - c) @ Rm((a1 - a0) * s).T + c; H.append(X); g.set_xy(X)
        for k in range(4):
            r[k].set_data([c[0], X[k, 0]], [c[1], X[k, 1]]); tr[k].set_data(*np.array(H)[:, k].T)
    grabar(f, q, 46, "giro_instantaneo", 14, 10)


@anim
def tornillo():
    """Teorema de Chasles: todo movimiento rígido es un tornillo."""
    from app import robot_shapes as S
    e = esc(440, 380); e.camara((0, 0, 0.75), 3.7, 16, -58); e.rejilla(3, 0.25, 0); w = np.array([0.12, 0.05, 1.0]); w /= np.linalg.norm(w); r = np.array([0, 0, 0.0]); ej = e.flecha(0.02, MO); apuntar(ej, r - 0.05 * w, 1.75 * w); p0 = np.array([0.75, 0, 0.2]); mk = e.marco(0.45, 0.02); V, F = S.prism([(-0.16, -0.1), (0.16, -0.1), (0.16, 0.1), (-0.16, 0.1)], -0.06, 0.06)[:2]; caja = e.malla(V, F, NA); h = 0.16; ln = e.linea(np.zeros((2, 3)), AZ, 3); out = []; Th = 2.3 * np.pi
    def pose(th):
        Rm = rot(w, th); return Rm, r + Rm @ (p0 - r) + h * th * w
    for i in range(54):
        th = Th * suave(i / 46); Rm, p = pose(th); mover(caja, p, Rm); poner_marco(mk, p, Rm, 0.42); ln.setData(pos=np.array([pose(x)[1] for x in np.linspace(0, max(th, 1e-3), 80)], np.float32)); M = np.eye(4); M[:3, :3] = Rm; M[:3, 3] = p; pn = Panel(300, 380); pn.texto("Un giro y un avance sobre el mismo eje", 14, bold=True, dy=4); pn.tex(r"$T=e^{[S]\theta}\,T_0,\quad S=(\omega,\;v)$", 14); pn.tex(r"$v=-\omega\times r+h\,\omega$", 14); pn.texto(f"giro θ = {np.degrees(th):.0f}°", 13, bold=True, dy=2); pn.texto(f"avance h·θ = {h * th:.2f} m", 13, bold=True); pn.matriz(M, "T =", 2, XYZ + [INK]); pn.texto("Con h = 0 es una articulación que gira; sin giro, una que avanza.", 12, MUTED); out.append(juntar(e.imagen(), pn.im))
    fin("tornillo", out, 12, 8)


@anim
def newton_ik():
    """La cinemática inversa numérica: Newton amortiguado sobre un brazo de dos barras."""
    f, a = fig(2, gridspec_kw={"width_ratios": [1.15, 1]}); limpio(a[0], "El brazo busca el punto"); a[0].set_xlim(-1.2, 2.2); a[0].set_ylim(-0.7, 2.2); x = np.array([0.5, 1.45]); q = np.array([-0.5, 0.35]); a[0].plot(*x, "o", color=NA, ms=10); b, = a[0].plot([], [], "-o", color=AZ, lw=4, ms=6, mfc="white"); H = [q.copy()]; E = [np.linalg.norm(fk2(q)[2] - x)]
    for _ in range(9):
        J = J2(q); r = x - fk2(q)[2]; q = q + np.linalg.solve(J.T @ J + 0.5 * min(1, r @ r) * np.eye(2), J.T @ r); H.append(q.copy()); E.append(np.linalg.norm(fk2(q)[2] - x))
    for h in H[:-1]:
        a[0].plot(*fk2(h).T, color="#c9d3e2", lw=1.2, zorder=0)
    a[1].set_yscale("log"); a[1].set_xlim(-0.3, 9.3); a[1].set_ylim(1e-16, 20); a[1].set_title("Distancia al objetivo [m]", loc="left", size=10, weight="bold"); a[1].set_xlabel("iteración"); a[1].grid(axis="y"); l, = a[1].plot([], [], "-o", color=NA, ms=6); n = 6

    def p(i):
        k, s = min(i // n, 9), suave((i % n) / (n - 1)) if i // n < 9 else 0; q = H[k] + (H[min(k + 1, 9)] - H[k]) * s; b.set_data(*fk2(q).T); l.set_data(range(k + 1), np.maximum(E[:k + 1], 1e-16))
    f.tight_layout(); grabar(f, p, 9 * n + 1, "newton_ik", 14, 10)


@anim
def jacobiano2d():
    """El jacobiano convierte un círculo de velocidades de los ejes en una elipse de velocidades de la mano."""
    f, a = fig(2, gridspec_kw={"width_ratios": [1, 1.5]}); limpio(a[0], "Velocidad de los ejes"); limpio(a[1], "Velocidad de la mano"); a[0].set_xlim(-1.5, 1.5); a[0].set_ylim(-1.5, 1.5); t = np.linspace(0, 2 * np.pi, 80); C = np.stack([np.cos(t), np.sin(t)]); a[0].fill(*C, color=MO, alpha=0.18); a[0].plot(*C, color=MO, lw=2); a[0].axhline(0, color="#d5dae2", lw=1, zorder=0); a[0].axvline(0, color="#d5dae2", lw=1, zorder=0); a[0].text(1.12, 0.08, "eje 1", color=AZ); a[0].text(0.06, 1.15, "eje 2", color=NA)
    a[1].set_xlim(-0.6, 3.0); a[1].set_ylim(-0.9, 1.9); b, = a[1].plot([], [], "-o", color=INK, lw=4, ms=7, mfc="white"); el = a[1].fill([0], [0], color=MO, alpha=0.18)[0]; ol, = a[1].plot([], [], color=MO, lw=2); fl = [a[1].annotate("", (1, 0), (0, 0), arrowprops=dict(arrowstyle="-|>", color=c, lw=2.4)) for c in (AZ, NA)]; tx = a[1].text(2.95, 1.62, "", ha="right", size=9.5)

    def p(i):
        s = 0.5 - 0.5 * np.cos(2 * np.pi * i / 64); q = np.array([1.25 - 1.15 * s, -1.9 + 1.86 * s]); X = fk2(q); J = J2(q); P = X[2][:, None] + 0.36 * J @ C; b.set_data(*X.T); el.set_xy(P.T); ol.set_data(*P)
        for k in (0, 1):
            fl[k].xy = X[2] + 0.36 * J[:, k]; fl[k].set_position(X[2]); fl[k].xyann = X[2]
        sv = np.linalg.svd(J, compute_uv=False); tx.set_text(f"área ∝ |det J| = {abs(np.linalg.det(J)):.2f}\nκ = " + (f"{sv[0] / sv[1]:.1f}" if sv[0] / sv[1] < 100 else "> 100"))
    f.tight_layout(); grabar(f, p, 64, "jacobiano2d", 14, 0)


# ================================================================ Bloque 2. Mecánica
def simular2(tau, y0, T_, dt=0.005, fr=0.0):
    f = lambda t, y: np.r_[y[2:], np.linalg.solve(M2(y[:2]), tau(t, y) - h2(y[:2], y[2:]) - g2(y[:2]) - fr * y[2:])]
    t = np.arange(0, T_, dt); s = solve_ivp(f, (0, T_), y0, t_eval=t, rtol=1e-9, atol=1e-10); return s.t, s.y.T


@anim
def lagrange2d():
    """Doble péndulo: la energía pasa de potencial a cinética y la suma no cambia."""
    t, Y = simular2(lambda t, y: np.zeros(2), [0.5, 0.6, 0, 0], 5.0, 0.01); K = np.array([0.5 * y[2:] @ M2(y[:2]) @ y[2:] for y in Y]); V = np.array([V2(y[:2]) for y in Y]); V -= V.min(); f, a = fig(2, gridspec_kw={"width_ratios": [1, 1.35]}); limpio(a[0], "Brazo sin motores"); a[0].set_xlim(-2.1, 2.1); a[0].set_ylim(-2.2, 1.9); b, = a[0].plot([], [], "-o", color=INK, lw=4, ms=7, mfc="white", zorder=3); tr, = a[0].plot([], [], color=AZ, lw=1.3); P = np.array([fk2(y[:2])[2] for y in Y])
    a[1].set_xlim(0, 5); a[1].set_ylim(0, (K + V).max() * 1.15); a[1].set_title("Energía [J]", loc="left", size=10, weight="bold"); a[1].set_xlabel("tiempo [s]"); a[1].grid(axis="y"); L = [a[1].plot([], [], color=c, lw=2, label=n)[0] for c, n in ((NA, "cinética T"), (AZ, "potencial V"), (INK, "T + V"))]; a[1].legend(loc="upper right", ncols=3, fontsize=8, bbox_to_anchor=(1, 1.02))

    def p(i):
        k = min(int(i * 500 / 84), len(t) - 1); b.set_data(*fk2(Y[k, :2]).T); tr.set_data(*P[max(0, k - 120):k + 1].T)
        for l, v in zip(L, (K, V, K + V)):
            l.set_data(t[:k + 1], v[:k + 1])
    f.tight_layout(); grabar(f, p, 84, "lagrange2d", 17, 4); print("   variación de T+V:", np.ptp(K + V))


def pendulo(y0, T_, n, b=0.0, u=lambda t, y: 0.0):
    t = np.linspace(0, T_, n); return t, solve_ivp(lambda t, y: [y[1], -np.sin(y[0]) - b * y[1] + u(t, y)], (0, T_), y0, t_eval=t, rtol=1e-9, atol=1e-10).y.T


@anim
def hamilton3d():
    """El sistema se mueve sobre las curvas de nivel de su energía H(q, p)."""
    e = esc(640, 400); q, p = np.meshgrid(np.linspace(-np.pi * 1.25, np.pi * 1.25, 90), np.linspace(-2.7, 2.7, 70), indexing="ij"); H = p ** 2 / 2 + 1 - np.cos(q); z = 0.45; Z = H * z; e.camara((0, 0, 0.75), 11.5, 34, -62); superficie(e, q, p, Z); malla_lineas(e, q, p, Z, 6); out = []; S = []
    for (a, b), c in (((0.9, 0), VE), ((2.2, 0), NA), ((-3.9, 2.25), RO)):
        t, Y = pendulo((a, b), 7.0, 160); Y = Y[np.abs(Y[:, 0]) < np.pi * 1.25]; P = np.c_[Y, (Y[:, 1] ** 2 / 2 + 1 - np.cos(Y[:, 0])) * z + 0.03]; S.append((P, e.linea(P[:2], c, 4), e.esfera(0.11, c)))
    for i in range(60):
        for P, l, b in S:
            k = min(int(i * 160 / 60) + 1, len(P) - 1); l.setData(pos=P[:k + 1].astype(np.float32)); mover(b, P[k])
        out.append(e.imagen([((3.9, -2.9, 0), "posición q", INK, -40, 14), ((-3.9, -2.9, 0), "momento p", INK, -20, 14), ((-3.9, 2.7, z * 5.2), "energía H", INK, -10, -26)]))
    fin("hamilton3d", out, 13, 6)


@anim
def fase2d():
    """El mismo péndulo sin fricción (conserva) y con fricción (cae al reposo)."""
    f, a = fig(2, sharey=True); X, Y = np.meshgrid(np.linspace(-4, 4, 60), np.linspace(-2.8, 2.8, 50)); S = []
    for x, b, t in ((a[0], 0.0, "Sin fricción: la energía se conserva"), (a[1], 0.25, "Con fricción: siempre baja")):
        x.contour(X, Y, Y ** 2 / 2 + 1 - np.cos(X), 12, colors="#cfd6e0", linewidths=0.8); x.set_title(t, loc="left", size=9.5, weight="bold"); x.set_xlabel("ángulo q [rad]"); x.set_xlim(-4, 4); x.set_ylim(-2.8, 2.8)
        for y0, c in (((0.9, 0), VE), ((2.4, 0), NA), ((-3.7, 2.1), RO)):
            P = pendulo(y0, 14, 420, b)[1]; S.append((P, x.plot([], [], color=c, lw=1.8)[0], x.plot([], [], "o", color=c, ms=7)[0]))
    a[0].set_ylabel("velocidad [rad/s]")

    def p(i):
        k = int((i + 1) * 420 / 70) - 1
        for P, l, o in S:
            l.set_data(*P[:k + 1].T); o.set_data(*P[k:k + 1].T)
    f.tight_layout(); grabar(f, p, 70, "fase2d", 15, 6)


def geodesica(q0, q1, T_=1.0, n=81):
    """Trayectoria sin fuerzas del brazo (geodésica de la métrica M) que une q0 y q1."""
    from scipy.optimize import least_squares
    F = lambda t, y: np.r_[y[2:], np.linalg.solve(M2(y[:2]), -h2(y[:2], y[2:]))]; t = np.linspace(0, T_, n); sol = lambda v: solve_ivp(F, (0, T_), np.r_[q0, v], t_eval=t, rtol=1e-9, atol=1e-10).y.T; r = least_squares(lambda v: sol(v)[-1, :2] - q1, q1 - q0, xtol=1e-12); return t, sol(r.x), np.abs(r.fun).max()


@anim
def geodesica2d():
    """La inercia define una forma de medir distancias: la geodésica gasta menos energía que la recta en los ejes."""
    q0, q1 = np.array([-0.6, 2.6]), np.array([1.6, 0.1]); t, Y, err = geodesica(q0, q1); Q = Y[:, :2]; Lr = np.array([q0 + (q1 - q0) * s for s in t]); v = q1 - q0; Kg = np.array([0.5 * y[2:] @ M2(y[:2]) @ y[2:] for y in Y]); Kr = np.array([0.5 * v @ M2(q) @ v for q in Lr]); f, a = fig(3, 760, 320, gridspec_kw={"width_ratios": [1.1, 1, 1]})
    limpio(a[0], "El brazo"); a[0].set_xlim(-0.8, 2.1); a[0].set_ylim(-0.9, 2.1); br = [a[0].plot([], [], "-o", color=c, lw=3.5, ms=5, mfc="white")[0] for c in (NA, AZ)]
    U, W = np.meshgrid(np.linspace(-1, 2, 60), np.linspace(-0.3, 3, 60)); a[1].contourf(U, W, 0.5 * (I0 * 2 + m1 / 4 + 1.25 + np.cos(W)), 14, cmap="Blues", alpha=0.55); a[1].set_title("Espacio de los ejes", loc="left", size=10, weight="bold"); a[1].set_xlabel("q₁ [rad]"); a[1].set_ylabel("q₂ [rad]"); li = [a[1].plot([], [], color=c, lw=2.5, label=n)[0] for c, n in ((NA, "recta"), (AZ, "geodésica"))]; a[1].legend(fontsize=8, loc="lower left"); a[1].set_xlim(-1, 2); a[1].set_ylim(-0.3, 3)
    a[2].set_title("Energía cinética [J]", loc="left", size=10, weight="bold"); a[2].set_xlabel("tiempo [s]"); a[2].set_xlim(0, 1); a[2].set_ylim(0, Kr.max() * 1.12); a[2].grid(axis="y"); ke = [a[2].plot([], [], color=c, lw=2.5)[0] for c in (NA, AZ)]

    def p(i):
        k = min(int(80 * i / 44), 80)
        for j, (X, K) in enumerate(((Lr, Kr), (Q, Kg))):
            br[j].set_data(*fk2(X[k]).T); li[j].set_data(*X[:k + 1].T); ke[j].set_data(t[:k + 1], K[:k + 1])
    f.tight_layout(); grabar(f, p, 45, "geodesica2d", 13, 12); print("   acción geodésica", Kg.mean(), "recta", Kr.mean(), "error extremo", err, "var K", np.ptp(Kg) / Kg.mean())


@anim
def geodesica3d():
    """Una partícula libre sobre una superficie sigue una geodésica: gira sin que nadie la empuje de lado."""
    e = esc(640, 400); hf = lambda x, y: 1.1 * np.exp(-((x - 0.1) ** 2 + (y + 0.1) ** 2) / 0.9) + 0.35 * np.exp(-((x - 1.5) ** 2 + (y - 1.2) ** 2) / 0.4); d = 1e-4
    X, Y = np.meshgrid(np.linspace(-2.4, 2.4, 90), np.linspace(-2.2, 2.2, 90), indexing="ij"); Z = hf(X, Y); e.camara((0, 0, 0.1), 7.0, 36, -62); superficie(e, X, Y, Z); malla_lineas(e, X, Y, Z, 6)
    def F(t, s):
        x, y, u, v = s; hx, hy = (hf(x + d, y) - hf(x - d, y)) / (2 * d), (hf(x, y + d) - hf(x, y - d)) / (2 * d); k = 1e-3; hxx = (hf(x + k, y) - 2 * hf(x, y) + hf(x - k, y)) / k ** 2; hyy = (hf(x, y + k) - 2 * hf(x, y) + hf(x, y - k)) / k ** 2; hxy = (hf(x + k, y + k) - hf(x + k, y - k) - hf(x - k, y + k) + hf(x - k, y - k)) / (4 * k * k); c = (hxx * u * u + 2 * hxy * u * v + hyy * v * v) / (1 + hx * hx + hy * hy); return [u, v, -hx * c, -hy * c]
    S = []
    for y0, c in ((-1.2, NA), (-0.55, RO), (0.15, MO), (0.9, VE)):
        s = solve_ivp(F, (0, 6.5), [-2.35, y0, 1, 0], t_eval=np.linspace(0, 6.5, 200), rtol=1e-8, atol=1e-9).y.T; s = s[(np.abs(s[:, 0]) < 2.38) & (np.abs(s[:, 1]) < 2.18)]; P = np.c_[s[:, :2], hf(s[:, 0], s[:, 1]) + 0.03]; S.append((P, e.linea(P[:2], c, 4), e.esfera(0.06, c)))
    out = []
    for i in range(56):
        for P, l, b in S:
            k = min(int(i * 200 / 52) + 1, len(P) - 1); l.setData(pos=P[:k + 1].astype(np.float32)); mover(b, P[k])
        out.append(e.imagen())
    fin("geodesica3d", out, 13, 8)


@anim
def friccion2d():
    """Adherencia y deslizamiento: un eje lento avanza a saltos."""
    k, m, Fs, Fc, vs, v = 2.0, 0.6, 1.0, 0.55, 0.08, 0.22; dt = 2e-3; n = 9000; x = np.zeros(n); u = 0.0; Fk = np.zeros(n)
    for i in range(1, n):
        F = k * (v * i * dt - x[i - 1]); Fk[i] = F
        if u == 0 and abs(F) <= Fs:
            x[i] = x[i - 1]; continue
        s = np.sign(u) if u else np.sign(F); a = (F - s * (Fc + (Fs - Fc) * np.exp(-(u / vs) ** 2))) / m; un = u + a * dt; u = 0.0 if u and un * u <= 0 else un; x[i] = x[i - 1] + u * dt
    t = np.arange(n) * dt; f, a = plt.subplots(2, 1, figsize=(6.4, 3.6), dpi=100, gridspec_kw={"height_ratios": [1, 1.5]}); limpio(a[0], "Un resorte tira de un bloque a velocidad constante"); a[0].set_aspect("auto"); a[0].set_xlim(-0.5, 5.6); a[0].set_ylim(0, 1); a[0].axhline(0.14, color=MUTED, lw=1.5); bl = plt.Rectangle((0, 0.15), 0.55, 0.42, color=AZ); a[0].add_patch(bl); re, = a[0].plot([], [], color=INK, lw=1.4); ti, = a[0].plot([], [], ">", color=NA, ms=11)
    a[1].set_xlim(0, 18); a[1].set_ylim(0, 4.1); a[1].grid(axis="y"); a[1].set_xlabel("tiempo [s]"); a[1].set_ylabel("posición [m]"); a[1].plot(t, v * t, color=NA, lw=1.3, ls="--", label="orden"); l, = a[1].plot([], [], color=AZ, lw=2.2, label="bloque"); a[1].legend(fontsize=8, loc="upper left")

    def p(i):
        j = min(int(i * n / 90), n - 1); bl.set_x(x[j]); q = x[j] + 0.55; r = v * t[j] + 1.0; z = np.linspace(0, 1, 40); re.set_data(q + (r - q) * z, 0.36 + 0.09 * np.sin(z * 16 * np.pi) * (z > 0.05) * (z < 0.95)); ti.set_data([r + 0.05], [0.36]); l.set_data(t[:j + 1:10], x[:j + 1:10])
    f.tight_layout(); grabar(f, p, 90, "friccion2d", 15, 4)


# ================================================================ Bloque 3. Ecuaciones diferenciales, estabilidad y control
@anim
def integradores2d():
    """El mismo péndulo con tres integradores: Euler inventa energía."""
    dt, n = 0.12, 260; F = lambda y: np.array([y[1], -np.sin(y[0])]); A = [np.array([1.2, 0.0])]; B = [A[0]]; C = [A[0]]
    for _ in range(n):
        A.append(A[-1] + dt * F(A[-1])); y = B[-1]; k1 = F(y); k2 = F(y + dt / 2 * k1); k3 = F(y + dt / 2 * k2); k4 = F(y + dt * k3); B.append(y + dt / 6 * (k1 + 2 * k2 + 2 * k3 + k4)); q, v = C[-1]; v = v - dt * np.sin(q); C.append(np.array([q + dt * v, v]))
    f, a = fig(3, 760, 300, sharex=True, sharey=True); S = []; H = lambda P: P[:, 1] ** 2 / 2 + 1 - np.cos(P[:, 0])
    for x, P, c, t in ((a[0], A, RO, "Euler explícito"), (a[1], C, NA, "Euler simpléctico"), (a[2], B, AZ, "Runge-Kutta 4")):
        P = np.array(P); x.set_title(t, loc="left", size=10, weight="bold"); x.set_xlim(-3.4, 3.4); x.set_ylim(-2.4, 2.4); x.set_xlabel("ángulo [rad]"); th = pendulo((1.2, 0), 8, 200)[1]; x.plot(*th.T, color="#cfd6e0", lw=4, zorder=0); S.append((P, x.plot([], [], color=c, lw=1.5)[0], x.plot([], [], "o", color=c, ms=7)[0], x.text(-3.2, 2.0, "", size=9, color=MUTED), H(P)))
    a[0].set_ylabel("velocidad [rad/s]")

    def p(i):
        k = int((i + 1) * n / 75)
        for P, l, o, s, h in S:
            j = k if np.abs(P[:k + 1, 0]).max() < 3.4 else int(np.argmax(np.abs(P[:, 0]) >= 3.4)); l.set_data(*P[:j + 1].T); o.set_data(*P[j:j + 1].T); s.set_text(f"energía: {100 * (h[j] / h[0] - 1) + 0.0:+.1f} %".replace("-0.0", "0.0").replace("+0.0", "0.0").replace(".", ","))
    f.tight_layout(); grabar(f, p, 75, "integradores2d", 15, 6)


@anim
def lyapunov3d():
    """Si una función con forma de tazón solo puede bajar, el sistema termina en el fondo."""
    e = esc(640, 400); kp, kd = 1.4, 0.55; X, Y = np.meshgrid(np.linspace(-2.6, 2.6, 80), np.linspace(-2.6, 2.6, 80), indexing="ij"); s = 0.28; V = lambda x, y: s * (0.5 * kp * x * x + 0.5 * y * y); Z = V(X, Y); Z[X ** 2 * kp + Y ** 2 > 7.6] = np.nan; r = np.sqrt(np.linspace(1e-5, 7.2, 36)); th = np.linspace(0, 2 * np.pi, 90); RR, TT = np.meshgrid(r, th, indexing="ij"); X, Y = RR * np.cos(TT) / np.sqrt(kp), RR * np.sin(TT); Z = V(X, Y); e.camara((0, 0, 0.35), 7.4, 34, -60); superficie(e, X, Y, Z); malla_lineas(e, X, Y, Z, 5); e.rejilla(6, 0.5, -0.02); S = []; out = []
    for y0, c in (((2.15, 0.6), NA), ((-1.6, 1.7), RO), ((0.4, -2.5), MO)):
        t = np.linspace(0, 12, 240); y = solve_ivp(lambda t, y: [y[1], -kp * y[0] - kd * y[1]], (0, 12), y0, t_eval=t, rtol=1e-9).y.T; P = np.c_[y, V(*y.T) + 0.03]; S.append((P, e.linea(P[:2], c, 4), e.esfera(0.075, c), e.linea(np.c_[y[:2], [0, 0]], c, 2, alpha=0.6)))
    for i in range(64):
        for P, l, b, g in S:
            k = min(int(240 * (i / 60) ** 1.1) + 1, 239); l.setData(pos=P[:k + 1].astype(np.float32)); mover(b, P[k]); Q = P[:k + 1].copy(); Q[:, 2] = 0; g.setData(pos=Q.astype(np.float32))
        out.append(e.imagen([((2.5, -2.4, 0), "error", INK, -10, 12), ((-2.6, -2.4, 0), "velocidad del error", INK, -30, 12), ((0, 2.6, 1.05), "V", INK, 0, -20)]))
    fin("lyapunov3d", out, 13, 6)


@anim
def pd2d():
    """Un eje con PD: poco amortiguamiento oscila, demasiado es lento, el crítico llega antes sin pasarse."""
    f, a = fig(2, gridspec_kw={"width_ratios": [1, 1.5]}); t = np.linspace(0, 10, 300); w = 1.6; S = []; limpio(a[0], "Tres ejes iguales"); a[0].set_xlim(-0.2, 1.75); a[0].set_ylim(-0.4, 3.0); a[1].axhline(1, color=MUTED, lw=1, ls="--"); a[1].set_xlim(0, 10); a[1].set_ylim(0, 1.75); a[1].set_title("Posición", loc="left", size=10, weight="bold"); a[1].set_xlabel("tiempo [s]"); a[1].grid(axis="y")
    for j, (z, c, n) in enumerate(((0.15, NA, "ζ = 0,15 oscila"), (1.0, AZ, "ζ = 1 crítico"), (3.0, MO, "ζ = 3 lento"))):
        y = solve_ivp(lambda t, y: [y[1], w * w * (1 - y[0]) - 2 * z * w * y[1]], (0, 10), [0, 0], t_eval=t, rtol=1e-8).y[0]; a[0].plot([0, 1.7], [2 - j] * 2, color="#cfd6e0", lw=5, solid_capstyle="round", zorder=0); a[0].plot([1, 1], [2 - j - 0.2, 2 - j + 0.2], color=MUTED, lw=1, ls="--"); a[0].text(0, 2 - j + 0.3, n, color=c, weight="bold", size=9); S.append((y, 2 - j, a[0].plot([], [], "s", color=c, ms=17)[0], a[1].plot([], [], color=c, lw=2.2)[0]))

    def p(i):
        k = min(int((i / 66) ** 1.15 * 300), 299)
        for y, h, o, l in S:
            o.set_data([y[k]], [h]); l.set_data(t[:k + 1], y[:k + 1])
    f.tight_layout(); grabar(f, p, 68, "pd2d", 15, 8)


@anim
def smc2d():
    """Modos deslizantes: primero alcanza la recta y después desliza hasta el origen, aunque haya una perturbación."""
    lam, eta, phi = 1.2, 2.4, 0.06; dt = 0.004; n = 1500; f, a = fig(2, gridspec_kw={"width_ratios": [1.15, 1]}); S = []; x = np.linspace(-2.4, 2.4, 2); a[0].plot(x, -lam * x, color=MO, lw=2); a[0].text(-1.5, 2.05, "s = 0", color=MO, weight="bold"); a[0].set_xlim(-2.4, 2.4); a[0].set_ylim(-2.4, 2.4); a[0].set_title("Plano de fase", loc="left", size=10, weight="bold"); a[0].set_xlabel("error e"); a[0].set_ylabel("velocidad del error"); a[0].axhline(0, color="#dde2ea", lw=1, zorder=0); a[0].axvline(0, color="#dde2ea", lw=1, zorder=0); a[1].set_title("Error en el tiempo", loc="left", size=10, weight="bold"); a[1].set_xlim(0, 6); a[1].set_ylim(-2.4, 2.4); a[1].grid(axis="y"); a[1].set_xlabel("tiempo [s]")
    for y0, c in (((2.0, 1.0), NA), ((-2.1, 0.4), AZ), ((1.0, -2.2), VE)):
        P = np.zeros((n, 2)); P[0] = y0
        for i in range(1, n):
            e, v = P[i - 1]; s = v + lam * e; d = 0.9 * np.sin(5 * i * dt); u = -lam * v - eta * np.clip(s / phi, -1, 1); P[i] = [e + dt * v, v + dt * (u + d)]
        S.append((P, a[0].plot([], [], color=c, lw=2)[0], a[0].plot([], [], "o", color=c, ms=7)[0], a[1].plot([], [], color=c, lw=2)[0]))
    t = np.arange(n) * dt

    def p(i):
        k = min(int(n * (i / 66) ** 1.2), n - 1)
        for P, l, o, m in S:
            l.set_data(*P[:k + 1].T); o.set_data(*P[k:k + 1].T); m.set_data(t[:k + 1], P[:k + 1, 0])
    f.tight_layout(); grabar(f, p, 68, "smc2d", 15, 8)


def modos_viga(n=4, N=80):
    """Viga en voladizo: raíces y formas modales de Euler-Bernoulli (longitud 1)."""
    from scipy.optimize import brentq
    b = [brentq(lambda x: np.cos(x) + 1 / np.cosh(x), max(0.1, (k - 0.5) * np.pi - 1.0), (k - 0.5) * np.pi + 1.0) for k in range(1, n + 1)]; x = np.linspace(0, 1, N); P = []
    for k in b:
        s = (np.cosh(k) + np.cos(k)) / (np.sinh(k) + np.sin(k)); y = np.cosh(k * x) - np.cos(k * x) - s * (np.sinh(k * x) - np.sin(k * x)); P.append(y / np.sqrt(np.trapezoid(y * y, x)))
    return x, np.array(b), np.array(P)


def brazo_flexible(acc, dt, w1=2 * np.pi * 1.6, z=0.01):
    """Flexión w(x, t) de un eslabón que gira con aceleración acc(t): EI·w'''' + m·ẅ = -m·x·θ̈, por modos."""
    x, b, P = modos_viga(); w = w1 * (b / b[0]) ** 2; c = np.trapezoid(P * x, x, axis=1); q = np.zeros((len(acc), 4)); v = np.zeros(4)
    for i in range(1, len(acc)):
        v = v + dt * (-w * w * q[i - 1] - 2 * z * w * v - c * acc[i]); q[i] = q[i - 1] + dt * v
    return x, q @ P


def _perfiles():
    dt = 1e-3; n = 2600; t = np.arange(n) * dt; A = 0.3; T_ = 0.62; T1 = 1 / 1.6
    def th(s):
        u = np.clip(s / T_, 0, 1); return A * suave(u)
    a = th(t); K = np.exp(-0.01 * np.pi); b = (th(t) + K * th(t - T1 / 2)) / (1 + K); acc = lambda y: np.gradient(np.gradient(y, dt), dt); return dt, t, a, b, brazo_flexible(acc(a), dt), brazo_flexible(acc(b), dt)


@anim
def viga2d():
    """Un eslabón flexible vibra al frenar; partir la orden en dos pasos cancela la vibración."""
    dt, t, a_, b_, (x, wa), (_, wb) = _perfiles(); f, a = fig(2, gridspec_kw={"width_ratios": [1, 1.4]}); limpio(a[0], "Eslabón flexible"); a[0].set_xlim(-0.15, 1.15); a[0].set_ylim(-0.35, 0.75); a[0].plot(0, 0, "o", color=INK, ms=10); L = [a[0].plot([], [], color=c, lw=3.5)[0] for c in (NA, AZ)]; a[1].set_xlim(0, t[-1]); a[1].set_title("Desviación de la punta [mm por metro]", loc="left", size=10, weight="bold"); a[1].set_xlabel("tiempo [s]"); a[1].grid(axis="y"); m = 1e3 * max(np.abs(wa).max(), np.abs(wb).max()); a[1].set_ylim(-m * 1.15, m * 1.35); l = [a[1].plot([], [], color=c, lw=2, label=n)[0] for c, n in ((NA, "orden suave"), (AZ, "orden en dos pasos (input shaping)"))]; a[1].legend(fontsize=8, loc="upper right")

    def p(i):
        k = min(int(i * len(t) / 78), len(t) - 1)
        for g, th, w, s in ((L[0], a_, wa, l[0]), (L[1], b_, wb, l[1])):
            c, z = np.cos(th[k]), np.sin(th[k]); d = w[k]; g.set_data(x * c - d * z, x * z + d * c); s.set_data(t[:k + 1:6], 1e3 * w[:k + 1:6, -1])
    f.tight_layout(); grabar(f, p, 79, "viga2d", 15, 6); k = t > 1.0; print("   residuo tras 1 s:", 1e3 * np.abs(wa[k, -1]).max(), 1e3 * np.abs(wb[k, -1]).max())


@anim
def viga3d():
    """La solución de la ecuación en derivadas parciales es una superficie: flexión en cada punto y cada instante."""
    dt, t, _, _, (x, wa), (_, wb) = _perfiles(); e = esc(640, 400); e.camara((0, -0.1, 0.0), 5.9, 26, -58); m = np.abs(wa).max(); s = 0.8 / m; I = np.linspace(0, len(t) - 1, 110).astype(int); out = []; X, Y = np.meshgrid(np.linspace(-2, 2, 110), np.linspace(-0.2, 0.8, 24), indexing="ij"); j = np.linspace(0, len(x) - 1, 24).astype(int)
    e.rejilla(4.4, 0.4, -0.75); it = []
    for i in range(46):
        n = max(3, int(110 * (i + 1) / 42)); n = min(n, 110)
        for q in it:
            e.w.removeItem(q)
        it = []; na = len(e.w.items)
        for w, y0 in ((wa, -0.95), (wb, 0.55)):
            Z = s * w[I][:, j]; C = 0.5 + 0.5 * np.clip(Z / (s * m), -1, 1); A, B, D = np.array(rgb(AZ)), np.array(rgb("#cdd6e3")), np.array(rgb(NA)); c = C.ravel()[:, None]; col = np.where(c < 0.5, A + (B - A) * 2 * c, B + (D - B) * (2 * c - 1)); superficie(e, X[:n], Y[:n] + y0, Z[:n], col[:n * 24]); malla_lineas(e, X[:n], Y[:n] + y0, Z[:n], 6, "#7c8aa0"); e.linea(np.c_[X[:n, 0], Y[:n, -1] + y0, Z[:n, -1] + 0.01], INK, 2)
        it = list(e.w.items)[na:]; out.append(e.imagen([((2.0, -1.3, -0.75), "tiempo", INK, -30, 10), ((-2.0, -0.95, 0.2), "orden suave", NA, -60, -46), ((-2.0, 0.6, 0.35), "input shaping", AZ, -40, -40)]))
    fin("viga3d", out, 12, 10)


# ================================================================ Bloque 4. Probabilidad
@anim
def kalman2d():
    """Filtro de Kalman: combina un modelo y una medida ruidosa según la confianza en cada uno."""
    rng = np.random.default_rng(4); dt = 0.05; n = 120; A = np.eye(4); A[0, 2] = A[1, 3] = dt; q = 1.2; Q = q * np.array([[dt ** 3 / 3, 0, dt ** 2 / 2, 0], [0, dt ** 3 / 3, 0, dt ** 2 / 2], [dt ** 2 / 2, 0, dt, 0], [0, dt ** 2 / 2, 0, dt]]); H = np.eye(2, 4); s = 0.16; Rm = s * s * np.eye(2); tt = np.arange(n) * dt; X = np.c_[1.5 * np.cos(tt), 0.95 * np.sin(2 * tt)]; Z = X + rng.normal(0, s, X.shape); x = np.r_[Z[0], 0, 0]; P = np.diag([s * s, s * s, 4, 4]); E, C = [], []
    for z in Z:
        x = A @ x; P = A @ P @ A.T + Q; K = P @ H.T @ np.linalg.inv(H @ P @ H.T + Rm); x = x + K @ (z - H @ x); P = (np.eye(4) - K @ H) @ P; E.append(x.copy()); C.append(P[:2, :2].copy())
    E = np.array(E); f, a = fig(2, gridspec_kw={"width_ratios": [1.45, 1]}); limpio(a[0], "Seguir una pieza con una cámara ruidosa"); a[0].set_xlim(-2, 2); a[0].set_ylim(-1.45, 1.6); a[0].plot(*X.T, color="#cfd6e0", lw=4, label="real"); zz, = a[0].plot([], [], ".", color=NA, ms=5, alpha=0.7, label="medidas"); l, = a[0].plot([], [], color=AZ, lw=2.2, label="estimación"); el, = a[0].plot([], [], color=MO, lw=2); a[0].legend(fontsize=8, ncols=3, loc="upper center"); ez, ee = np.linalg.norm(Z - X, axis=1), np.linalg.norm(E[:, :2] - X, axis=1); a[1].set_xlim(0, tt[-1]); a[1].set_ylim(0, 0.55); a[1].set_title("Error [m]", loc="left", size=10, weight="bold"); a[1].grid(axis="y"); a[1].set_xlabel("tiempo [s]"); m1_, = a[1].plot([], [], color=NA, lw=1, alpha=0.7); m2_, = a[1].plot([], [], color=AZ, lw=2.2); th = np.linspace(0, 2 * np.pi, 40)

    def p(i):
        k = min(int(i * n / 72), n - 1); zz.set_data(*Z[:k + 1].T); l.set_data(*E[:k + 1, :2].T); w, U = np.linalg.eigh(C[k]); B = E[k, :2][:, None] + U @ (3 * np.sqrt(w)[:, None] * np.array([np.cos(th), np.sin(th)])); el.set_data(*B); m1_.set_data(tt[:k + 1], ez[:k + 1]); m2_.set_data(tt[:k + 1], ee[:k + 1])
    f.tight_layout(); grabar(f, p, 73, "kalman2d", 14, 8); print("   RMS medida / filtro:", np.sqrt(np.mean(ez[20:] ** 2)), np.sqrt(np.mean(ee[20:] ** 2)))


@anim
def bayes3d():
    """Regla de Bayes: creencia previa por verosimilitud da una creencia más estrecha."""
    e = esc(640, 400); X, Y = np.meshgrid(np.linspace(-2.6, 2.6, 80), np.linspace(-2, 2, 64), indexing="ij"); D = np.stack([X, Y], -1)
    def gau(m, S):
        d = D - m; return np.exp(-0.5 * np.einsum("...i,ij,...j", d, np.linalg.inv(S), d)) / (2 * np.pi * np.sqrt(np.linalg.det(S)))
    m1_, S1 = np.array([-0.7, 0.2]), np.array([[0.75, 0.35], [0.35, 0.45]]); m2_, S2 = np.array([0.7, -0.15]), np.array([[0.22, -0.08], [-0.08, 0.5]]); S3 = np.linalg.inv(np.linalg.inv(S1) + np.linalg.inv(S2)); m3 = S3 @ (np.linalg.solve(S1, m1_) + np.linalg.solve(S2, m2_)); k = 1.6; e.camara((0, 0, 0.35), 7.2, 28, -66); e.rejilla(6, 0.5, 0); out = []; it = []; G1, G2, G3 = (k * gau(a, b) for a, b in ((m1_, S1), (m2_, S2), (m3, S3)))
    RQ, TQ = np.meshgrid(np.linspace(1e-3, 2.9, 40), np.linspace(0, 2 * np.pi, 72), indexing="ij")

    def campana(m, Sg):
        C = np.stack([RQ * np.cos(TQ), RQ * np.sin(TQ)], -1) @ np.linalg.cholesky(Sg).T + m; return C[..., 0], C[..., 1]
    for i in range(56):
        for q in it:
            e.w.removeItem(q)
        na = len(e.w.items); a, b, c = suave(i / 12), suave((i - 13) / 12), suave((i - 28) / 16); et = []
        for Gk, s, col, al, m, Sg, t in ((G1, a, AZ, 0.5, m1_, S1, "lo que creía"), (G2, b, NA, 0.5, m2_, S2, "lo que mide"), (G3, c, MO, 0.75, m3, S3, "lo que concluye")):
            if s > 0.01:
                XX, YY = campana(m, Sg); superficie(e, XX, YY, s * Gk.max() * np.exp(-RQ ** 2 / 2) + 0.004, np.tile(rgb(col), (XX.size, 1)), al); et.append(((m[0], m[1], Gk.max() * s), t, col, -45, -30))
        it = list(e.w.items)[na:]; e.camara((0, 0, 0.35), 7.2, 28, -66 + 12 * i / 56); out.append(e.imagen(et))
    fin("bayes3d", out, 12, 10)


@anim
def particulas2d():
    """Filtro de partículas: miles de hipótesis, sobreviven las que explican las medidas."""
    rng = np.random.default_rng(3); B = np.array([[0.6, 0.7], [5.2, 0.5], [3.0, 3.2]]); n = 26; tt = np.linspace(0, 1, n); X = np.c_[0.9 + 4.2 * tt, 1.9 + 0.9 * np.sin(2.4 * np.pi * tt)]; N = 1500; P = rng.uniform([0, 0], [6, 3.6], (N, 2)); f, a = plt.subplots(figsize=(6.4, 3.6), dpi=100); limpio(a, "Localizar una herramienta midiendo distancias a tres balizas"); a.set_xlim(-0.1, 6.1); a.set_ylim(-0.1, 3.7); a.plot(*B.T, "^", color=NA, ms=11); a.plot(*X.T, color="#cfd6e0", lw=3); s = a.scatter(*P.T, s=5, color=AZ, alpha=0.35, lw=0); r, = a.plot([], [], "o", color=INK, ms=9); m, = a.plot([], [], "x", color=RO, ms=11, mew=3); tx = a.text(6.05, 0.02, "", ha="right", size=9.5); st = {"P": P, "k": -1, "e": 0}; sg = 0.12

    def p(i):
        k = i // 3
        if k != st["k"] and k < n:
            P = st["P"]
            if k:
                P = P + (X[k] - X[k - 1]) + rng.normal(0, 0.06, P.shape)
            z = np.linalg.norm(B - X[k], axis=1) + rng.normal(0, sg, 3); d = np.linalg.norm(P[:, None] - B[None], axis=2); u = min(1 + k, 3); w = -0.5 * np.sum(((d - z)[:, :u] / (sg if k > 2 else 3 * sg)) ** 2, axis=1); w = np.exp(w - w.max()); w /= w.sum(); P = P[np.searchsorted(np.cumsum(w), (np.arange(N) + rng.random()) / N).clip(0, N - 1)] + rng.normal(0, 0.015, (N, 2)); st.update(P=P, k=k)
        c = st["P"].mean(0); s.set_offsets(st["P"]); r.set_data(*X[min(k, n - 1)][:, None]); m.set_data(*c[:, None]); tx.set_text(f"medidas usadas: {min(k + 1, 3)} de 3 balizas · error {1e3 * np.linalg.norm(c - X[min(k, n - 1)]):.0f} mm")
    f.tight_layout(); grabar(f, p, 3 * n, "particulas2d", 12, 6)


@anim
def incertidumbre3d():
    """Un pequeño error en cada eje se vuelve una nube en la herramienta; el jacobiano predice su forma."""
    import pyqtgraph as pg
    from delta_core.industrial import library
    rb = library.load("antropomorfico_6r"); e = esc(440, 380); e.robot(rb); qa, qb = np.radians([0, 5, 30, 0, 40, 0]), np.radians([35, 50, -20, 30, 50, 0]); D = e.encuadrar(rb, [rb.fk(qa)[0], rb.fk(qb)[0]], 1.05, q=qa); e.rejilla(round(2 * D, 1), round(2 * D, 1) / 20); rng = np.random.default_rng(1); sg = np.radians(2.5); W = rng.normal(0, sg, (350, 6)); sc = e.gl.GLScatterPlotItem(pos=np.zeros((350, 3)), color=rgb(NA, 0.9), size=5.0 * e.ss, pxMode=True); sc.setGLOptions("translucent"); e.w.addItem(sc); sc.setDepthValue(15); el = e.esfera(1.0, MO, alpha=0.3, n=16); out = []
    for i in range(44):
        q = qa + (qb - qa) * (0.5 - 0.5 * np.cos(2 * np.pi * i / 44)); e.pose(q); p = rb.fk(q)[0]; C = np.array([rb.fk(q + w)[0] for w in W]); sc.setData(pos=C.astype(np.float32)); J = rb.jacobian(q)[:3]; S = sg ** 2 * J @ J.T; w, U = np.linalg.eigh(S); M = np.eye(4); M[:3, :3] = U @ np.diag(3 * np.sqrt(np.maximum(w, 1e-10))); M[:3, 3] = p; el.setTransform(pg.Transform3D(*M.flatten())); Sm = np.cov(C.T); pn = Panel(300, 380); pn.texto("Del error en los ejes al error en la herramienta", 14, bold=True, dy=4); pn.tex(r"$\Sigma_p=J\,\Sigma_q\,J^T$", 17); pn.texto("Puntos: 350 pruebas con 2,5° de ruido en cada eje (exagerado para que se vea).", 12, NA); pn.texto("Elipsoide: lo que predice el jacobiano (3σ).", 12, MO, dy=10); pn.texto("Desviación mayor", 12, MUTED, dy=0); pn.texto(f"predicha {1e3 * np.sqrt(w[-1]):.1f} mm · medida {1e3 * np.sqrt(np.linalg.eigvalsh(Sm)[-1]):.1f} mm", 13, bold=True); pn.texto("Con el brazo estirado, el mismo error de los ejes se nota más.", 12, MUTED); out.append(juntar(e.imagen(), pn.im))
    fin("incertidumbre3d", out, 12)


# ================================================================ Bloque 5. Optimización y control óptimo
def _valle(x, y):
    return 0.12 * (1 - x) ** 2 * 4 + 0.9 * (y - x ** 2 * 0.7) ** 2


@anim
def descenso3d():
    """Bajar por una superficie de costo: gradiente frente a Newton."""
    from scipy.optimize import approx_fprime
    e = esc(640, 400); X, Y = np.meshgrid(np.linspace(-2, 2.2, 90), np.linspace(-1.2, 2.8, 90), indexing="ij"); s = 0.42; F = lambda p: _valle(p[0], p[1]); sat = lambda z: s * np.log1p(z) * 1.3; Z = sat(_valle(X, Y)); e.camara((0.1, 0.8, 0.3), 7.0, 40, -118); superficie(e, X, Y, Z); malla_lineas(e, X, Y, Z, 6); g = lambda p: approx_fprime(p, F, 1e-7); H = lambda p: np.array([approx_fprime(p, lambda q: g(q)[k], 1e-5) for k in (0, 1)]); a = [np.array([-1.7, 2.4])]; b = [a[0]]
    for _ in range(60):
        a.append(a[-1] - 0.13 * g(a[-1]))
    for _ in range(9):
        h = H(b[-1]); w = np.linalg.eigvalsh(h)[0]; d = -np.linalg.solve(h + max(0, 0.15 - w) * np.eye(2), g(b[-1])); t = 1.0
        while F(b[-1] + t * d) > F(b[-1]) + 1e-4 * t * g(b[-1]) @ d and t > 1e-6:
            t /= 2
        b.append(b[-1] + t * d)
    P = [np.array([[*p, sat(F(p)) + 0.04] for p in q]) for q in (a, b)]; L = [e.linea(p[:2], c, 4) for p, c in zip(P, (NA, RO))]; B = [e.esfera(0.06, c) for c in (NA, RO)]; K = [[e.esfera(0.035, c, p=x) for x in p[:14]] for p, c in zip(P, (NA, RO))]; e.esfera(0.07, VE, p=(1, 0.7, sat(0) + 0.02)); out = []
    def en(p, u):
        k = min(int(u), len(p) - 2); z = min(u - k, 1); q = p[:k + 1]; x = p[k] + (p[k + 1] - p[k]) * z; return np.vstack([q, x])
    for i in range(62):
        for p, l, b_ in zip(P, L, B):
            q = en(p, i / 6.5 if p is P[1] else i); l.setData(pos=(q if len(q) > 1 else p[:2]).astype(np.float32)); mover(b_, q[-1])
        for kk, p, sp in zip(K, P, (1, 6.5)):
            for n_, o in enumerate(kk):
                o.setVisible(n_ * sp <= i)
        out.append(e.imagen([((1, 0.7, 0), "mínimo", VE, 8, 4), (P[0][min(i, 60)], f"gradiente, paso {min(i, 60)}", NA, 8, -20), (en(P[1], i / 6.5)[-1], f"Newton, paso {min(int(i / 6.5), 9)}", RO, 8, 6)]))
    fin("descenso3d", out, 12, 8); print("   costo final gradiente/Newton:", F(a[-1]), F(b[-1]))


@anim
def qp2d():
    """Una optimización con límites: la solución queda en el borde y los multiplicadores dicen qué límite estorba."""
    from scipy.optimize import lsq_linear
    A = np.array([[1.0, 0.35], [0.2, 0.75]]); f, a = plt.subplots(figsize=(6.4, 3.6), dpi=100); X, Y = np.meshgrid(np.linspace(-2.2, 3.2, 90), np.linspace(-1.7, 1.9, 70)); a.set_aspect("equal"); a.set_xlabel("par del eje 1"); a.set_ylabel("par del eje 2"); a.set_title("Pares óptimos dentro de los límites de los motores", loc="left", size=10, weight="bold"); a.add_patch(plt.Rectangle((-1, -0.8), 2, 1.6, fc="#dff5ec", ec=VE, lw=1.8)); a.text(-0.95, -0.72, "región permitida", color="#0b7a5c", size=8.5); op, = a.plot([], [], "o", color=MUTED, ms=8, mfc="white", mew=1.8); so, = a.plot([], [], "o", color=AZ, ms=10); l, = a.plot([], [], color=MUTED, lw=1, ls="--"); tr, = a.plot([], [], color=AZ, lw=1.6, alpha=0.6); C = [None]; H = []; a.set_xlim(-2.2, 3.2); a.set_ylim(-1.7, 1.9); tx = a.text(3.1, -1.55, "", ha="right", size=9.5)

    def p(i):
        th = 2 * np.pi * i / 64; u0 = np.array([0.55 + 1.6 * np.cos(th), 1.25 * np.sin(th)]); r = lsq_linear(A, A @ u0, ([-1, -0.8], [1, 0.8]), method="bvls"); u = r.x; H.append(u); W = np.einsum("...i,ij,...j", np.stack([X - u0[0], Y - u0[1]], -1), A.T @ A, np.stack([X - u0[0], Y - u0[1]], -1))
        if C[0]:
            C[0].remove()
        C[0] = a.contour(X, Y, W, [0.05, 0.2, 0.5, 1, 1.8, 3], colors="#b9c6da", linewidths=0.9, zorder=0); op.set_data(*u0[:, None]); so.set_data(*u[:, None]); l.set_data(*np.c_[u0, u]); tr.set_data(*np.array(H).T); n = int(np.sum(np.abs(np.abs(u) - [1, 0.8]) < 1e-6)); tx.set_text(("sin límites activos", "un límite activo", "dos límites activos")[n])
    f.tight_layout(); grabar(f, p, 64, "qp2d", 13, 0)


@anim
def tiempo_minimo2d():
    """Ir de un punto a otro en el menor tiempo: acelerar a fondo y frenar a fondo. El límite de tirón lo hace suave."""
    f, a = fig(2, gridspec_kw={"width_ratios": [1, 1.25]}); n = 400
    n = 20001

    def perfil(tipo):
        if tipo == "bang":
            T_ = 2.0; t = np.linspace(0, T_, n); u = np.where(t < T_ / 2, 1.0, -1.0)
        else:
            j = 4.0; tj = 0.25; tc = (-3 * tj + np.sqrt(tj * tj + 4)) / 2; ts = [tj, tc, tj, 0, tj, tc, tj]; T_ = sum(ts); t = np.linspace(0, T_, n); e = np.cumsum(ts); s = np.array([1, 0, -1, 0, -1, 0, 1]); ji = s[np.minimum(np.searchsorted(e, t, side="right"), 6)] * j; u = np.r_[0, np.cumsum((ji[1:] + ji[:-1]) / 2 * np.diff(t))]
        v = np.r_[0, np.cumsum((u[1:] + u[:-1]) / 2 * np.diff(t))]; x = np.r_[0, np.cumsum((v[1:] + v[:-1]) / 2 * np.diff(t))]; return t, x, v, u
    A, B = perfil("bang"), perfil("s"); a[0].set_title("Plano posición-velocidad", loc="left", size=10, weight="bold"); a[0].set_xlabel("posición"); a[0].set_ylabel("velocidad"); a[0].set_xlim(-0.05, 1.08); a[0].set_ylim(0, 1.12); a[0].grid(True); a[1].set_title("Aceleración", loc="left", size=10, weight="bold"); a[1].set_xlabel("tiempo"); a[1].set_xlim(0, B[0][-1] * 1.02); a[1].set_ylim(-1.25, 1.6); a[1].grid(axis="y"); S = [(P, a[0].plot([], [], color=c, lw=2.4)[0], a[0].plot([], [], "o", color=c, ms=8)[0], a[1].plot([], [], color=c, lw=2.2, label=f"{l}: {P[0][-1]:.2f}".replace(".", ","))[0]) for P, c, l in ((A, NA, "tiempo mínimo"), (B, AZ, "con límite de tirón"))]; a[1].legend(fontsize=8, loc="upper right")

    def p(i):
        T_ = B[0][-1] * i / 56
        for (t, x, v, u), l, o, m in S:
            k = max(1, np.searchsorted(t, T_)); k = min(k, len(t) - 1); l.set_data(x[:k + 1], v[:k + 1]); o.set_data([x[k]], [v[k]]); m.set_data(t[:k + 1], u[:k + 1])
    f.tight_layout(); grabar(f, p, 57, "tiempo_minimo2d", 14, 10); print("   x final", A[1][-1], B[1][-1])


@anim
def valor3d():
    """Función de valor: el costo que falta desde cada estado. El control óptimo baja por ella."""
    A, B, Q, Rr = np.array([[0, 1], [0, 0]]), np.array([[0], [1.0]]), np.diag([1.0, 0.3]), np.array([[0.6]]); P = solve_continuous_are(A, B, Q, Rr); K = np.linalg.solve(Rr, B.T @ P); e = esc(640, 400); r = np.sqrt(np.linspace(1e-5, 6.5, 36)); th = np.linspace(0, 2 * np.pi, 90); w, U = np.linalg.eigh(P); RR, TT = np.meshgrid(r, th, indexing="ij"); S = U @ np.diag(1 / np.sqrt(w)) @ U.T; Z0 = np.stack([RR * np.cos(TT), RR * np.sin(TT)], -1) @ S.T; X, Y = Z0[..., 0], Z0[..., 1]; s = 0.24; Z = s * RR ** 2; e.camara((0, 0, 0.6), 8.6, 24, -20); superficie(e, X, Y, Z, rampa(Z.ravel(), "#e8e2fd", "#4d33c4")); malla_lineas(e, X, Y, Z, 5, "#7a66d8"); e.rejilla(6, 0.5, -0.02); L = []; out = []
    for th0, c in ((0.3, NA), (2.3, VE), (4.2, RO)):
        x0 = S @ (np.sqrt(6.2) * np.array([np.cos(th0), np.sin(th0)])); y = solve_ivp(lambda t, x: (A - B @ K) @ x, (0, 6), x0, t_eval=np.linspace(0, 6, 200), rtol=1e-9).y.T; Pp = np.c_[y, s * np.einsum("bi,ij,bj->b", y, P, y) + 0.03]; L.append((Pp, e.linea(Pp[:2], c, 4), e.esfera(0.075, c)))
    for i in range(58):
        for Pp, l, b in L:
            k = min(int(200 * (i / 54) ** 1.2) + 1, 199); l.setData(pos=Pp[:k + 1].astype(np.float32)); mover(b, Pp[k])
        out.append(e.imagen([((2.9, 0, 0), "posición", INK, -10, 12), ((0, -2.9, 0), "velocidad", INK, -30, 12), ((0, 2.3, 1.5), "costo que falta V(x)", MO, -40, -24)]))
    fin("valor3d", out, 13, 6)


@anim
def mpc2d():
    """MPC: en cada instante planea un tramo del futuro, aplica solo el primer paso y vuelve a planear."""
    from scipy.optimize import lsq_linear
    dt, N, n = 0.1, 14, 70; A, B = np.array([[1, dt], [0, 1]]), np.array([dt * dt / 2, dt]); Mx = np.array([np.linalg.matrix_power(A, i + 1) for i in range(N)]); Bu = np.zeros((N, N))
    for i in range(N):
        for j in range(i + 1):
            Bu[i, j] = (np.linalg.matrix_power(A, i - j) @ B)[0]
    ref = lambda t: np.where(t < 0.8, 0, np.where(t < 3.8, 1.0, 0.25)); x = np.zeros(2); X, Us, Pl = [x], [], []; um = 1.5
    for k in range(n):
        r = ref((k + 1 + np.arange(N)) * dt); q = lsq_linear(np.vstack([Bu, 0.12 * np.eye(N)]), np.r_[r - Mx[:, 0] @ x, np.zeros(N)], (-um, um)).x; Pl.append(np.r_[x[0], Mx[:, 0] @ x + Bu @ q]); Us.append(q[0]); x = A @ x + B * q[0]; X.append(x)
    X = np.array(X); t = np.arange(n + 1) * dt; f, a = plt.subplots(2, 1, figsize=(6.4, 3.8), dpi=100, sharex=True, gridspec_kw={"height_ratios": [2, 1]}); a[0].plot(t, ref(t), color=MUTED, ls="--", lw=1.3, label="objetivo"); re, = a[0].plot([], [], color=AZ, lw=2.6, label="recorrido"); pl, = a[0].plot([], [], "-o", color=NA, lw=1.4, ms=3.5, label="plan actual"); o, = a[0].plot([], [], "o", color=AZ, ms=9); ba = a[0].axvspan(0, 1, color=NA, alpha=0.08); a[0].set_ylim(-0.2, 1.35); a[0].legend(fontsize=8, ncols=3, loc="upper right"); a[0].set_title("Posición", loc="left", size=10, weight="bold"); a[1].set_title("Aceleración pedida y sus límites", loc="left", size=10, weight="bold"); a[1].axhspan(-um, um, color=VE, alpha=0.08); u, = a[1].step([], [], color=AZ, lw=2, where="post"); a[1].set_ylim(-2, 2); a[1].set_xlim(0, 7); a[1].set_xlabel("tiempo [s]")

    def p(k):
        k = min(k, n - 1); re.set_data(t[:k + 1], X[:k + 1, 0]); pl.set_data(t[k] + dt * np.arange(N + 1), Pl[k]); o.set_data([t[k]], [X[k, 0]]); ba.set_x(t[k]); ba.set_width(N * dt); u.set_data(t[:k + 1], Us[:k + 1])
    f.tight_layout(); grabar(f, p, n, "mpc2d", 10, 6)


@anim
def mpc3d():
    """Planear en tres dimensiones con un obstáculo: el horizonte se dobla antes de llegar."""
    from scipy.optimize import minimize
    e = esc(640, 400); g = np.array([1.9, 0.15, 0.7]); c, r = np.array([0.1, 0.0, 0.62]), 0.52; N, dt = 10, 0.16; x = np.r_[-1.9, -0.15, 0.55, 0, 0, 0]; e.camara((0, 0, 0.5), 5.4, 26, -66); e.rejilla(5, 0.25, 0); e.esfera(r, RO, p=c, alpha=0.35, n=24); e.esfera(0.05, VE, p=g); e.linea(np.array([x[:3], g]), MUTED, 1.2, alpha=0.5); re, pl, b = e.linea(np.zeros((2, 3)), AZ, 5), e.linea(np.zeros((2, 3)), NA, 3, True), e.esfera(0.06, AZ); u = np.zeros((N, 3)); H = [x[:3].copy()]; out = []; mn = 9
    def roll(x, u):
        v = x[3:] + dt * np.cumsum(u, 0); v0 = np.vstack([x[3:], v[:-1]]); return x[:3] + np.cumsum(dt * v0 + 0.5 * dt * dt * u, 0), v
    def J(z):
        u = z.reshape(N, 3); P, v = roll(x, u); d = np.linalg.norm(P - c, axis=1) - r - 0.09; return np.sum((P - g) ** 2) * 0.5 + 6 * np.sum((P[-1] - g) ** 2) + 0.4 * np.sum(v[-1] ** 2) + 0.05 * np.sum(u ** 2) + 900 * np.sum(np.minimum(d, 0) ** 2)
    for i in range(34):
        s = minimize(J, u.ravel() + (1e-3 if i == 0 else 0) * np.tile([0, 1, 1], N), method="L-BFGS-B", bounds=[(-3, 3)] * (3 * N)); u = s.x.reshape(N, 3); P, v = roll(x, u)
        for k in (0, 1):
            q = P[0] * (k / 2) + x[:3] * (1 - k / 2); re.setData(pos=np.array(H + [q], np.float32)); pl.setData(pos=np.vstack([q, P]).astype(np.float32)); mover(b, q); out.append(e.imagen([(g, "meta", VE), (c + [0, 0, r], "obstáculo", RO, -30, -22), (P[-1], "plan", NA, 6, 4)]))
        x = np.r_[P[0], v[0]]; mn = min(mn, np.linalg.norm(x[:3] - c) - r); H.append(x[:3].copy()); u = np.vstack([u[1:], u[-1:] * 0])
    fin("mpc3d", out, 13, 8); print("   distancia mínima al obstáculo", mn, "error final", np.linalg.norm(x[:3] - g))


@anim
def contacto2d():
    """Tocar una superficie: el control rígido golpea; el control de impedancia cede y se asienta."""
    dt, n = 1e-3, 2600; ke, be, w = 4000.0, 8.0, 0.0; t = np.arange(n) * dt; xd = np.minimum(-0.06 + 0.12 * t, 0.02); S = []
    for k, z in ((9000.0, 0.12), (400.0, 1.0)):
        m = 1.5; b = 2 * z * np.sqrt(k * m); x, v = -0.06, 0.12; X, F = np.zeros(n), np.zeros(n)
        for i in range(n):
            vd = 0.12 if xd[i] < 0.02 else 0.0; fe = max(0.0, ke * x + be * v) if x > w else 0.0; v += dt * (k * (xd[i] - x) + b * (vd - v) - fe) / m; x += dt * v; X[i], F[i] = x, fe
        S.append((X, F))
    f, a = fig(2, gridspec_kw={"width_ratios": [1, 1.35]}); limpio(a[0], "Herramienta contra una pared"); a[0].set_aspect("auto"); a[0].set_xlim(-75, 32); a[0].set_ylim(0, 2.4); a[0].axvspan(0, 32, color="#dfe3ea"); a[1].set_title("Fuerza de contacto [N]", loc="left", size=10, weight="bold"); a[1].set_xlim(0, 2.6); a[1].set_xlabel("tiempo [s]"); a[1].grid(axis="y"); a[1].set_ylim(0, max(s[1].max() for s in S) * 1.2); R_ = []
    for j, ((X, F), c, l) in enumerate(zip(S, (RO, AZ), ("muy rígido", "impedancia"))):
        y = 1.55 - 1.05 * j; q = plt.Rectangle((-75, y), 20, 0.4, color=c); a[0].add_patch(q); a[0].text(-73, y + 0.47, l, color=c, weight="bold", size=9); R_.append((q, a[1].plot([], [], color=c, lw=2, label=l)[0]))
    a[1].legend(fontsize=8, loc="upper left")

    def p(i):
        k = min(int(i * n / 74), n - 1)
        for (X, F), (q, l) in zip(S, R_):
            q.set_x(1e3 * X[k] - 20); l.set_data(t[:k + 1:4], F[:k + 1:4])
    f.tight_layout(); grabar(f, p, 75, "contacto2d", 14, 6); print("   pico / final:", [(s[1].max(), s[1][-1]) for s in S])


@anim
def cono3d():
    """Cono de fricción: mientras la fuerza esté dentro, la pieza no resbala."""
    from app import robot_shapes as S
    e = esc(440, 380); e.camara((0, 0, 0.45), 4.8, 18, -58); e.rejilla(3, 0.25, 0); mu = 0.5; h = 1.3; e.malla(*S.lathe([(0.001, 0), (mu * h, h)], 48), VE, alpha=0.3); f = e.flecha(0.03, AZ); n = e.flecha(0.015, MUTED); tg = e.flecha(0.02, NA); V, F = S.prism([(-0.35, -0.35), (0.35, -0.35), (0.35, 0.35), (-0.35, 0.35)], -0.22, 0.0)[:2]; caja = e.malla(V, F, "#c9d3e2"); out = []; dx = np.zeros(3); m = 60
    for i in range(m):
        a = 2 * np.pi * i / m * 1.5; k = 0.75 * suave(i / 44); d = np.array([k * np.cos(a), k * np.sin(a), 0]); N = 1.0; ok = k <= mu
        if not ok:
            dx = dx + 0.018 * d
        o = dx; mover(caja, o + [0, 0, 0.0]); apuntar(f, o, [d[0], d[1], N]); apuntar(n, o, [0, 0, N]); apuntar(tg, o, d); pn = Panel(300, 380); pn.texto("¿Resbala o no?", 14, bold=True, dy=4); pn.tex(r"$\|f_t\|\leq\mu\,f_n$", 17); pn.texto("fuerza normal 1,00", 13, MUTED, dy=2); pn.texto(f"fuerza tangencial {k:.2f}".replace(".", ","), 13, NA, True, 2); pn.texto("límite μ·N = 0,50", 13, "#0b7a5c", True, 10); pn.texto("No resbala: la fuerza está dentro del cono" if ok else "Resbala: la fuerza salió del cono", 14, "#0b7a5c" if ok else RO, True); out.append(juntar(e.imagen(), pn.im))
    fin("cono3d", out, 12, 6)


# ================================================================ Bloque 6. Celda
@anim
def celda3d():
    """Los siete robots trabajando a la vez, cada uno con el método que recomendó."""
    import animaciones_robots as A
    import pyqtgraph as pg
    from app import robot_shapes as S
    from delta_core.industrial import library
    e = esc(1000, 520); K = [("paletizador", "paletizado", (0.2, 1.7), 0), ("cartesiano", "circulo", (-2.6, 1.5), 0), ("antropomorfico_6r", "soldadura", (-2.1, -0.7), 0), ("scara", "pick_place", (-1.0, -0.9), 0), ("cilindrico", "helice", (0.25, -0.8), 0), ("polar", "ocho", (1.45, -0.5), 0)]; L = []; et = []
    base = {"antropomorfico_6r": 0.45, "scara": 0.45}
    for k, r, (x, y), _ in K:
        rb = library.load(k); d = A.carga(k, r); b = str(d["mejor"]); o = np.array([x, y, base.get(k, 0.0)]); parts = [(p, e.malla(p.v, p.f, colors=p.c, N=p.n)) for p in S.build(rb, A.TOOL.get(r))]
        if k in base:
            V, F = S.prism([(-0.24, -0.24), (0.24, -0.24), (0.24, 0.24), (-0.24, 0.24)], 0, base[k] - 0.012)[:2]; e.malla(V, F, "#8d97a5").translate(x, y, 0)
        e.linea(d["p_ref"][::4] + o, AZ, 2); L.append((rb, parts, d[f"{b}_q"], d["t"], o)); et.append((o + [0, 0, {"paletizador": 2.25, "cartesiano": 1.8, "cilindrico": 1.2, "polar": 0.95}.get(k, 0.85)], f"{A.NOM[k]}: {A.LEY[b]}".replace("Antropomórfico", "Brazo"), INK, -60, -18))
    na = len(e.w.items); D = A.EscDelta(e, estructura=True); od = np.array([-0.75, 0.45, 0.92]); [i.translate(*od) for i in list(e.w.items)[na:]]; d = A.carga("delta", "ocho"); qd, td = d["ff_q"], d["t"]; e.linea(d["p_ref"][::4] + od, AZ, 2); et.append((od + [0, 0, 0.22], "Delta: prealimentación", INK, -60, -18)); e.rejilla(7, 0.5, 0); e.camara((-0.1, 0.3, 0.75), 6.4, 22, -74); out = []; n = 66
    for i in range(n):
        for rb, parts, q, t, o in L:
            k = int(i / n * (len(t) - 1)); F, c = rb.frames(q[k])
            for pz, it in parts:
                M = np.array(S.pose(pz, F[0], c[0]), float); M[:3, 3] += o; it.setTransform(pg.Transform3D(*M.flatten()))
        D.pose(qd[int(i / n * (len(td) - 1))]); out.append(e.imagen(et))
    fin("celda3d", out, 12)


@anim
def celda2d():
    """La celda como conversación: se publica la tarea, cada robot simula y ofrece, y se elige."""
    f, a = plt.subplots(figsize=(7.6, 3.9), dpi=100); a.set_xlim(0, 10); a.set_ylim(0, 5.1); a.axis("off"); a.text(0.05, 4.8, "Quién hace la tarea lo deciden las ofertas de los robots", size=11, weight="bold"); caja = lambda x, y, w, h, c, t, s=9: (a.add_patch(plt.matplotlib.patches.FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.03,rounding_size=0.12", fc="white", ec=c, lw=1.6)), a.text(x + w / 2, y + h / 2, t, ha="center", va="center", size=s))[1]
    from delta_core import cell
    of = json_ofertas(); el = cell.elegir(of, "precision"); caja(0.15, 2.0, 1.9, 1.0, NA, "Orden: círculo,\n0,1 kg, error\nmáximo 0,3 mm", 8.5); caja(3.0, 2.0, 1.7, 1.0, MUTED, "Bus MQTT\n(coordinador)", 9); Y = np.linspace(4.05, 0.15, 7); N = ["Delta", "Brazo 6R", "SCARA", "Paletizador", "Cartesiano", "Cilíndrico", "Polar"]; K = ["delta", "antropomorfico_6r", "scara", "paletizador", "cartesiano", "cilindrico", "polar"]; B, TX = [], []
    for y, n in zip(Y, N):
        r = plt.matplotlib.patches.FancyBboxPatch((5.35, y), 4.5, 0.42, boxstyle="round,pad=0.03,rounding_size=0.1", fc="white", ec=AZ, lw=1.3); a.add_patch(r); B.append(r); a.text(5.45, y + 0.21, n, va="center", size=8.6, weight="bold"); TX.append(a.text(9.8, y + 0.21, "", va="center", ha="right", size=8, color=MUTED)); a.plot([4.78, 5.3], [2.5, y + 0.21], color="#d5dae2", lw=1.2, zorder=0)
    a.plot([2.12, 2.92], [2.5, 2.5], color="#d5dae2", lw=1.2, zorder=0); m0, = a.plot([], [], "o", color=NA, ms=9); ms = [a.plot([], [], "o", color=NA, ms=7)[0] for _ in Y]; fr = a.text(3.85, 1.55, "", ha="center", va="top", size=9.5, color=INK); O = {o["robot"]: o for o in of}; LE = {"pid": "PID", "ff": "prealim.", "ctc": "par calc.", "smc": "deslizantes", "mpc": "MPC"}

    def p(i):
        s = np.clip(i / 9, 0, 1); m0.set_data([2.12 + 0.8 * s], [2.5]) if i < 11 else m0.set_data([], []); u = np.clip((i - 10) / 10, 0, 1); w = np.clip((i - 44) / 12, 0, 1)
        for k, y in enumerate(Y):
            pt = lambda z: ([4.78 + 0.52 * z], [2.5 + (y + 0.21 - 2.5) * z]); ms[k].set_data(*pt(u)) if 10 <= i < 21 else (ms[k].set_data(*pt(1 - w)) if 44 <= i < 57 else ms[k].set_data([], [])); ms[k].set_color(NA if i < 30 else AZ); o = O[K[k]]
            if 21 <= i < 26 + 2 * k:
                TX[k].set_text("simulando" + "." * (i % 4))
            elif i >= 26 + 2 * k:
                TX[k].set_text(f"{LE[o['control']]} · {o['error_max_mm']:.2f} mm".replace(".", ",").replace("prealim,", "prealim.").replace("calc,", "calc.") + (" · sí" if o["viable"] else " · no cumple"))
            if i >= 58 and K[k] == el["robot"]:
                B[k].set_facecolor("#d9f3e9"); B[k].set_edgecolor("#0b7a5c"); B[k].set_linewidth(2.4)
        fr.set_text("" if i < 21 else "cada robot prueba\nen su gemelo digital" if i < 44 else "ofertas con método\ny error" if i < 58 else "gana la oferta\nmás precisa")
    grabar(f, p, 64, "celda2d", 11, 22)


def json_ofertas():
    import json
    return json.load(open(os.path.join(R, "docs", "resultados", "celda_ofertas.json"), encoding="utf-8"))["ofertas"]


if __name__ == "__main__":
    ns = sys.argv[1:] or list(T); malos = [n for n in ns if n not in T]
    if malos:
        sys.exit(f"No existe: {malos}. Opciones: {', '.join(T)}")
    for n in ns:
        T[n]()
    sys.stdout.flush(); os._exit(0)
