# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Modelos 3D de los robots industriales: carcasas, servomotores, bridas, cables y herramientas.

Todo se genera con primitivas propias a partir de las cotas del robot (`rb.off`, `rb.tcp`, `rb.radio`, límites), así que el
dibujo sigue siendo coherente al cambiar o escalar las dimensiones. El estilo es el habitual de los robots industriales de
fundición; no se usa ni se copia geometría, marca o archivo CAD de ningún fabricante.

`build(rb, herramienta)` devuelve piezas `Part` ya situadas en el marco de su eslabón; el visor solo aplica la pose.
Solo numpy: se puede probar sin ventana.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.interpolate import PchipInterpolator

# ------------------------------------------------------------------ materiales: (r, g, b, código de acabado)
PAINT, METAL, MATTE = 1.0, 0.6, 0.3                      # el sombreador lee el acabado en el canal alfa
DARK = (0.17, 0.18, 0.20, MATTE)
RUBBER = (0.09, 0.09, 0.10, MATTE)
STEEL = (0.74, 0.76, 0.79, METAL)
CAST = (0.42, 0.44, 0.47, METAL)
COPPER = (0.80, 0.49, 0.28, METAL)
LIGHT = (0.90, 0.91, 0.92, PAINT)
COLORS = {"antropomorfico": "#f0701a", "scara": "#e9ebee", "paletizador": "#f6bf0c", "cartesiano": "#2f6fb3",
          "cilindrico": "#e9ebee", "polar": "#d8432b"}
TOOL_FOR = {"soldadura": "antorcha", "pintura": "pistola", "paletizado": "ventosa"}


@dataclass
class Part:
    """Malla (vértices, normales, caras, colores) en el marco de un eslabón. rot = -1: fija a la base."""
    v: np.ndarray
    n: np.ndarray
    f: np.ndarray
    c: np.ndarray
    rot: int = -1                                         # eslabón que da el giro
    org: int = -1                                         # eslabón que da el origen
    via: tuple | None = None                              # (k, vector): suma R_k · vector al origen (barras de paralelogramo)


def pose(part, R, o):
    """Matriz 4×4 de la pieza para los marcos R (ns, 3, 3), o (ns, 3)."""
    M = np.eye(4)
    if part.rot >= 0:
        M[:3, :3] = R[part.rot]
    if part.org >= 0:
        M[:3, 3] = o[part.org]
    if part.via is not None:
        M[:3, 3] += R[part.via[0]] @ np.asarray(part.via[1], float)
    return M


# ------------------------------------------------------------------ primitivas: (V, F) cerradas con normales hacia fuera
def _vec(*a):
    return np.array(a, float)


def _frame(d, up=(0, 0, 1)):
    """Matriz con columnas (u, v, d): v lo más parecido a `up`."""
    d = np.asarray(d, float); d = d / np.linalg.norm(d)
    up = np.asarray(up, float)
    if abs(d @ up) > 0.98 * np.linalg.norm(up):
        up = _vec(1, 0, 0) if abs(d[0]) < 0.9 else _vec(0, 1, 0)
    u = np.cross(up, d); u /= np.linalg.norm(u)
    return np.stack([u, np.cross(d, u), d], 1)


def _skin(rings):
    """Superficie cerrada por anillos (k, m, 3) con tapas en abanico, orientada hacia fuera."""
    rings = np.asarray(rings, float); k, m = rings.shape[:2]
    V = np.vstack([rings.reshape(-1, 3), rings[0].mean(0), rings[-1].mean(0)])
    i = np.arange(m); j = (i + 1) % m
    F = [np.stack([a * m + i, a * m + j, a * m + m + j], 1) for a in range(k - 1)]
    F += [np.stack([a * m + i, a * m + m + j, a * m + m + i], 1) for a in range(k - 1)]
    F += [np.stack([j, i, np.full(m, k * m)], 1), np.stack([(k - 1) * m + i, (k - 1) * m + j, np.full(m, k * m + 1)], 1)]
    F = np.vstack(F); T = V[F]
    if np.einsum("ij,ij->", T[:, 0], np.cross(T[:, 1], T[:, 2])) < 0:
        F = F[:, ::-1]
    return V, F


def rrect(w, h, r, n=5):
    """Rectángulo redondeado (4·(n+1), 2) de ancho w y alto h; r = radio de esquina."""
    r = float(np.clip(r, 1e-6, min(w, h) / 2)); a = np.linspace(0, np.pi / 2, n + 1); P = []
    for k, (sx, sy) in enumerate(((1, 1), (-1, 1), (-1, -1), (1, -1))):
        t = a + k * np.pi / 2
        P.append(np.stack([sx * (w / 2 - r) + r * np.cos(t), sy * (h / 2 - r) + r * np.sin(t)], 1))
    return np.vstack(P)


def _inset(P, d):
    """Contorno desplazado hacia dentro una distancia d."""
    e = np.roll(P, -1, 0) - P; ln = np.linalg.norm(e, axis=1, keepdims=True)
    n = np.stack([-e[:, 1], e[:, 0]], 1) / np.maximum(ln, 1e-12)
    b = n + np.roll(n, 1, 0)
    return P + d * b / np.maximum((b * b).sum(1, keepdims=True) / 2, 0.35)


def prism(poly, z0, z1, bevel=0.0):
    """Contorno 2D antihorario extruido de z0 a z1 con aristas matadas."""
    poly = np.asarray(poly, float); h = z1 - z0; b = min(bevel, 0.45 * h)
    lay = [(z0, 0.0), (z1, 0.0)] if b <= 0 else [(z0, b), (z0 + 0.3 * b, 0.3 * b), (z0 + b, 0), (z1 - b, 0), (z1 - 0.3 * b, 0.3 * b), (z1, b)]
    return _skin([np.column_stack([_inset(poly, d) if d else poly, np.full(len(poly), z)]) for z, d in lay])


def capsule(a, b, ra, rb, n=20):
    """Contorno 2D que envuelve dos círculos (brazo «de hueso»): a, b centros; ra, rb radios."""
    a, b = np.asarray(a, float), np.asarray(b, float); d = b - a; L = np.linalg.norm(d); th = np.arctan2(d[1], d[0])
    g = np.arccos(np.clip((ra - rb) / max(L, 1e-9), -1, 1))
    t1 = th + np.linspace(g, 2 * np.pi - g, n); t2 = th + np.linspace(-g, g, n)
    return np.vstack([a + ra * np.stack([np.cos(t1), np.sin(t1)], 1), b + rb * np.stack([np.cos(t2), np.sin(t2)], 1)])


def lathe(prof, n=40):
    """Revolución del perfil [(radio, z)] alrededor de Z."""
    t = np.arange(n) * 2 * np.pi / n
    return _skin([np.column_stack([max(r, 1e-6) * np.cos(t), max(r, 1e-6) * np.sin(t), np.full(n, z)]) for r, z in prof])


def cyl(r, z0, z1, bevel=None, n=40):
    b = min(0.12 * r if bevel is None else bevel, 0.45 * abs(z1 - z0))
    return lathe([(r - b, z0), (r - 0.3 * b, z0 + 0.3 * b), (r, z0 + b), (r, z1 - b), (r - 0.3 * b, z1 - 0.3 * b), (r - b, z1)], n)


def box(w, d, h, r=None, bevel=None):
    """Caja w × d × h centrada en el origen con aristas suaves."""
    m = min(w, d, h)
    return prism(rrect(w, d, 0.18 * m if r is None else r), -h / 2, h / 2, 0.08 * m if bevel is None else bevel)


def loft(p0, p1, secs, up=(0, 0, 1), steps=5, bevel=0.0):
    """Cuerpo de fundición de p0 a p1. secs = [(t, ancho u, alto v, redondez 0..1, du, dv)] interpoladas con suavidad."""
    p0, p1 = np.asarray(p0, float), np.asarray(p1, float); L = np.linalg.norm(p1 - p0); W = _frame(p1 - p0, up)
    S = np.array([list(s) + [0.0] * (6 - len(s)) for s in secs], float)
    t = np.unique(np.concatenate([np.linspace(a, b, steps + 1) for a, b in zip(S[:-1, 0], S[1:, 0])]))
    Y = PchipInterpolator(S[:, 0], S[:, 1:])(t); ins = np.zeros(len(t))
    if bevel > 0:                                          # extremos con arista suave
        e = bevel / L
        t = np.concatenate([[t[0], t[0] + 0.3 * e, t[0] + e], t[1:-1][(t[1:-1] > t[0] + e) & (t[1:-1] < t[-1] - e)], [t[-1] - e, t[-1] - 0.3 * e, t[-1]]])
        Y = PchipInterpolator(S[:, 0], S[:, 1:])(t); ins = np.zeros(len(t)); ins[[0, -1]] = bevel; ins[[1, -2]] = 0.3 * bevel
    rings = []
    for ti, (w, h, k, du, dv), d in zip(t, Y, ins):
        w, h = w - 2 * d, h - 2 * d
        P = rrect(w, h, k * min(w, h) / 2) + (du, dv)
        rings.append(p0 + (p1 - p0) * ti + P @ W[:, :2].T)
    return _skin(rings)


def tube(pts, r, n=12, steps=8):
    """Cable o manguera por una curva suave que pasa por pts."""
    pts = np.asarray(pts, float); s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))]
    from scipy.interpolate import CubicSpline
    C = CubicSpline(s, pts)(np.linspace(0, s[-1], steps * (len(pts) - 1) + 1)) if len(pts) > 2 else pts
    T = np.gradient(C, axis=0); T /= np.linalg.norm(T, axis=1, keepdims=True)
    u = _frame(T[0])[:, 0]; a = np.arange(n) * 2 * np.pi / n; rings = []
    for c, d in zip(C, T):
        u = u - (u @ d) * d; u /= np.linalg.norm(u); v = np.cross(d, u)
        rings.append(c + r * (np.cos(a)[:, None] * u + np.sin(a)[:, None] * v))
    return _skin(rings)


def place(m, at=(0, 0, 0), z=None, up=(0, 0, 1)):
    """Mueve la malla a `at`; si se da z, su eje Z local apunta en esa dirección."""
    V, F = m
    return (V if z is None else V @ _frame(z, up).T) + np.asarray(at, float), F


def _normals(V, F, crease=38.0):
    """Normales por esquina con arista viva por encima de `crease` grados; devuelve vértices repetidos donde hace falta."""
    _, idx = np.unique(np.round(V / 1e-7).astype(np.int64), axis=0, return_inverse=True); idx = idx.reshape(-1)
    fn = np.cross(V[F[:, 1]] - V[F[:, 0]], V[F[:, 2]] - V[F[:, 0]]); A = np.linalg.norm(fn, axis=1); ok = A > 1e-16
    F, fn = F[ok], fn[ok]; un = fn / A[ok][:, None]
    vid = idx[F].ravel(); fid = np.repeat(np.arange(len(F)), 3); o = np.argsort(vid, kind="stable"); sv, sf = vid[o], fid[o]
    _, start, cnt = np.unique(sv, return_index=True, return_counts=True)
    g = np.repeat(np.arange(len(cnt)), cnt); k = cnt[g]                     # pares (esquina, cara vecina del mismo vértice)
    i = np.repeat(np.arange(len(sv)), k); j = np.arange(len(i)) - np.repeat(np.cumsum(k) - k, k) + start[g][i]
    m = np.einsum("ij,ij->i", un[sf[i]], un[sf[j]]) > np.cos(np.radians(crease))
    N = np.zeros((len(sv), 3)); np.add.at(N, i[m], fn[sf[j[m]]])
    N /= np.maximum(np.linalg.norm(N, axis=1, keepdims=True), 1e-30)
    Nc = np.empty_like(N); Nc[o] = N
    key = np.column_stack([vid, np.round(Nc * 1e3)]).astype(np.int64)
    _, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
    return V[F.ravel()[first]], Nc[first], inv.reshape(-1, 3)


class Body:
    """Acumula primitivas de color para una pieza."""

    def __init__(self, rot=-1, org=None, via=None):
        self.rot, self.org, self.via = rot, rot if org is None else org, via
        self.V, self.N, self.F, self.C, self.k = [], [], [], [], 0

    def add(self, mesh, color, at=(0, 0, 0), z=None, up=(0, 0, 1)):
        V, N, F = _normals(*place(mesh, at, z, up))
        self.V.append(V); self.N.append(N); self.F.append(F + self.k); self.C.append(np.tile(np.asarray(color, float), (len(V), 1)))
        self.k += len(V)
        return self

    def bolts(self, at, axis, R, n, r, color=STEEL, phase=0.0):
        W = _frame(axis)
        for a in phase + np.arange(n) * 2 * np.pi / n:
            self.add(cyl(r, -0.2 * r, 0.7 * r, 0.15 * r, 6), color, np.asarray(at, float) + W @ _vec(R * np.cos(a), R * np.sin(a), 0), axis)
        return self

    def hub(self, at, axis, r, a, b, color, cap=DARK, bolts=8):
        """Articulación: cilindro de a hasta b sobre el eje, con junta oscura y tapa atornillada en b."""
        at, ax = np.asarray(at, float), np.asarray(axis, float); s = np.sign(b - a)
        self.add(cyl(r, 0, abs(b - a)), color, at + ax * a, ax * s)
        if cap is not None:
            self.add(cyl(0.78 * r, 0, 0.14 * r, 0.05 * r), cap, at + ax * (b - s * 0.03 * r), ax * s)
            self.bolts(at + ax * (b + s * 0.10 * r), ax * s, 0.62 * r, bolts, 0.07 * r)
        return self

    def motor(self, at, axis, r, L, up=(0, 0, 1)):
        """Servomotor: brida, cuerpo aleteado, tapa del encoder y conector."""
        ax = np.asarray(axis, float); W = _frame(ax, up); at = np.asarray(at, float)
        self.add(prism(rrect(2.1 * r, 2.1 * r, 0.35 * r), 0, 0.22 * L, 0.05 * r), CAST, at, ax, up)
        self.add(prism(rrect(1.8 * r, 1.8 * r, 0.5 * r), 0.2 * L, 0.78 * L, 0.05 * r), DARK, at, ax, up)
        for k in range(4):
            z = (0.30 + 0.12 * k) * L
            self.add(prism(rrect(1.94 * r, 1.94 * r, 0.5 * r), z, z + 0.05 * L, 0.01 * r), DARK, at, ax, up)
        self.add(cyl(0.78 * r, 0.76 * L, L, 0.15 * r), RUBBER, at, ax, up)
        self.add(box(0.6 * r, 0.6 * r, 0.7 * r), RUBBER, at + W @ _vec(0, 1.05 * r, 0.62 * L), ax, up)
        return self

    def part(self):
        return Part(np.vstack(self.V).astype(np.float32), np.vstack(self.N).astype(np.float32), np.vstack(self.F).astype(np.uint32),
                    np.vstack(self.C).astype(np.float32), self.rot, self.org, self.via)


X, Y, Z = _vec(1, 0, 0), _vec(0, 1, 0), _vec(0, 0, 1)


def _brand(b, at, z, h, up, flip=False, color=DARK, hole=LIGHT):
    """La letra D de la app en relieve (triángulo redondeado con hueco). flip: la pieza se reflejará después."""
    P = np.array([(-0.36, -0.5), (0.02, -0.5), (0.42, -0.06), (0.42, 0.06), (0.02, 0.5), (-0.36, 0.5)]) * h
    if flip:
        P = (P * (-1, 1))[::-1]
    b.add(prism(P, 0, 0.05 * h, 0.015 * h), color, at, z, up)
    b.add(prism(P * 0.42, 0.04 * h, 0.07 * h, 0.01 * h), hole, np.asarray(at) + _frame(z, up) @ _vec(0.04 * h if flip else -0.04 * h, 0, 0), z, up)


def _mirror(P):
    """Refleja el diseño (lado del brazo) respecto al plano XZ de cada eslabón: el brazo queda hacia la cámara."""
    for p in P:
        p.v, p.n, p.f = p.v * np.float32([1, -1, 1]), p.n * np.float32([1, -1, 1]), p.f[:, ::-1].copy()
    return P


# ------------------------------------------------------------------ herramientas (del plato, x = 0, al TCP, x = L)
def _tool(b, at, tcp, r, kind, big=False):
    L = float(np.linalg.norm(tcp))
    if L < 0.15 * r:
        return
    d = np.asarray(tcp, float) / L; W = _frame(d); s = min(r, 0.75 * L); at = np.asarray(at, float)

    def add(m, c, p=(0, 0, 0), z=(0, 0, 1)):                # Z local = dirección de la herramienta
        b.add((m[0] @ _frame(z).T if tuple(z) != (0, 0, 1) else m[0], m[1]), c, at + W @ np.asarray(p, float), d)
    add(cyl(0.52 * s, 0, 0.16 * L), CAST)
    if kind == "antorcha":
        add(cyl(0.36 * s, 0.14 * L, 0.42 * L), DARK); add(lathe([(0.24 * s, 0.4 * L), (0.24 * s, 0.62 * L), (0.30 * s, 0.64 * L), (0.30 * s, 0.86 * L), (0.18 * s, 0.93 * L)]), COPPER)
        add(cyl(0.045 * s, 0.9 * L, L, 0.0, 10), STEEL)
        b.add(tube([at + W @ _vec(*p) for p in ((0, 0.3 * s, 0.3 * L), (0, 0.75 * s, 0.25 * L), (0, 1.0 * s, -0.1 * L), (0, 0.95 * s, -0.5 * L))], 0.11 * s), RUBBER)
    elif kind == "pistola":
        add(box(0.62 * s, 0.9 * s, 0.42 * L), LIGHT, (0, 0, 0.35 * L)); add(cyl(0.32 * s, 0.54 * L, 0.72 * L), STEEL)
        add(lathe([(0.36 * s, 0.70 * L), (0.36 * s, 0.80 * L), (0.14 * s, 0.86 * L)]), DARK)
        add(cyl(0.05 * s, 0.84 * L, L, 0.0, 10), STEEL)
        add(cyl(0.36 * s, 0.4 * s, 1.15 * s), DARK, (0, 0, 0.34 * L), (0, 1, 0))
    elif kind == "ventosa" and big:                         # cabezal de vacío para cajas
        add(cyl(0.3 * s, 0.14 * L, 0.45 * L), STEEL)
        add(box(3.4 * r, 2.4 * r, 0.22 * L), CAST, (0, 0, 0.50 * L))
        for x in (-1.3, 0, 1.3):
            for y in (-0.8, 0.8):
                add(lathe([(0.12 * r, 0.58 * L), (0.12 * r, 0.74 * L), (0.30 * r, 0.78 * L), (0.24 * r, 0.85 * L), (0.34 * r, 0.9 * L), (0.38 * r, L)], 20), RUBBER, (x * r, y * r, 0))
    elif kind == "ventosa":
        add(cyl(0.20 * s, 0.14 * L, 0.68 * L), STEEL); add(cyl(0.3 * s, 0.3 * L, 0.45 * L), DARK)
        add(lathe([(0.16 * s, 0.62 * L), (0.38 * s, 0.70 * L), (0.28 * s, 0.77 * L), (0.42 * s, 0.84 * L), (0.32 * s, 0.9 * L), (0.5 * s, L)]), RUBBER)
    else:                                                   # pinza neumática de dos dedos
        add(box(1.5 * s, 0.85 * s, 0.42 * L), DARK, (0, 0, 0.36 * L)); add(box(1.7 * s, 0.4 * s, 0.10 * L), STEEL, (0, 0, 0.60 * L))
        for k in (-1, 1):
            add(box(0.22 * s, 0.5 * s, 0.42 * L), CAST, (k * 0.5 * s, 0, 0.79 * L)); add(box(0.10 * s, 0.44 * s, 0.2 * L), RUBBER, (k * 0.35 * s, 0, 0.89 * L))


def _flange(b, at, axis, r):
    b.add(cyl(r, -0.22 * r, 0.12 * r, 0.05 * r), STEEL, at, axis); b.bolts(np.asarray(at) + np.asarray(axis) * 0.12 * r, axis, 0.72 * r, 8, 0.08 * r, DARK)


# ------------------------------------------------------------------ bloques comunes de los brazos
def _pedestal(r, h, col, w=3.7):
    """Base fija: placa anclada, cuerpo que pasa de cuadrado a redondo y caja de conectores."""
    b = Body(); foot = min(0.32 * r, 0.2 * h)
    b.add(prism(rrect(w * r, w * r, 0.7 * r), 0, foot, 0.06 * r), CAST)
    for x in (-1, 1):
        for y in (-1, 1):
            b.add(cyl(0.16 * r, 0, 0.16 * r, None, 6), DARK, (x * (w / 2 - 0.36) * r, y * (w / 2 - 0.36) * r, foot))
    b.add(loft((0, 0, foot), (0, 0, h - 0.12 * r), [(0, (w - 0.75) * r, (w - 0.75) * r, 0.45), (0.35, 0.86 * (w - 0.6) * r, 0.86 * (w - 0.6) * r, 0.7), (1, 2.85 * r, 2.85 * r, 1)], X, 8), col)
    b.add(cyl(1.32 * r, h - 0.2 * r, h + 0.02 * r, 0.02 * r), RUBBER)
    zc = foot + min(0.75 * r, 0.4 * (h - foot)); s = min(r, 0.6 * (h - foot)); x = -(w - 0.75) / 2 * r
    b.add(box(0.7 * s, 1.7 * s, 1.0 * s), DARK, (x, 0, zc))
    for y in (-0.45, 0.45):
        b.add(cyl(0.24 * s, 0, 0.35 * s), STEEL, (x - 0.33 * s, y * s, zc), -X)
        b.add(tube([(x - 0.6 * s, y * s, zc), (x - 1.2 * s, y * s, zc - 0.1 * s), (x - 1.9 * s, y * s, 0.14 * s), (x - 3.0 * s, y * 1.5 * s, 0.14 * s)], 0.13 * s), RUBBER)
    return b.part()


def _turret(i, r, z0, S, col, motors=True):
    """Torre giratoria del eje 1 hasta el hombro S (marco i); el brazo va al lado +Y."""
    b = Body(i); S = np.asarray(S, float); top = S[2] - 0.15 * r
    b.add(cyl(1.55 * r, z0, z0 + 0.42 * r, 0.08 * r), col); b.bolts((0, 0, z0 + 0.42 * r), Z, 1.38 * r, 14, 0.07 * r)
    lean = S[0]
    b.add(loft((0, -0.28 * r, z0 + 0.3 * r), (lean, -0.28 * r, max(top, z0 + 0.9 * r)),
               [(0, 2.35 * r, 2.5 * r, 0.7), (0.5, 1.75 * r, 2.35 * r, 0.6), (1, 1.6 * r, 2.2 * r, 0.6)], X, 6), col)
    b.hub(S, Y, 1.22 * r, 0.52 * r, -1.12 * r, col, None)
    b.add(cyl(1.08 * r, 0.45 * r, 0.62 * r, 0.02 * r), RUBBER, S, Y)
    if motors:
        b.motor(S + _vec(0, -1.1 * r, 0), -Y, 0.62 * r, 1.25 * r)
        b.motor((-1.15 * r, -0.2 * r, z0 + 0.4 * r), Z, 0.5 * r, 1.35 * r, -X)
        b.add(tube([(-1.45 * r, 0.35 * r, z0 + 0.5 * r), (-1.5 * r, 0.6 * r, z0 + 1.3 * r), (S[0] - 1.25 * r, 0.62 * r, S[2] - 0.2 * r), (S[0] - 0.75 * r, 0.45 * r, S[2] + 1.0 * r)], 0.13 * r), RUBBER)
    return b.part()


def _lower_arm(i, r, E, col):
    """Brazo principal: placa de fundición con cintura, al lado +Y, de la articulación al codo E."""
    b = Body(i); E = np.asarray(E, float); L = np.linalg.norm(E); u = E / L; side = np.cross(Y, u); y = 1.08 * r
    c = Y * y
    b.add(loft(c - u * 0.2 * r, c + E + u * 0.1 * r, [(0, 1.9 * r, 0.78 * r, 0.35), (0.28, 1.62 * r, 0.92 * r, 0.42), (0.62, 1.42 * r, 0.88 * r, 0.42), (1, 1.7 * r, 0.74 * r, 0.35)], Y, 8), col)
    a, e = c + u * 1.55 * r, c + E - u * 1.45 * r            # panel hundido en la cara exterior
    if (e - a) @ u > 0.8 * r:
        b.add(loft(a + Y * 0.40 * r, e + Y * 0.38 * r, [(0, 0.8 * r, 0.16 * r, 0.6), (1, 0.62 * r, 0.16 * r, 0.6)], Y, 2, 0.03 * r), DARK)
        _brand(b, (a + e) / 2 + Y * 0.47 * r, Y, 0.66 * r, u, True, col, DARK)
    for p, q in ((0 * E, 1.24), (E, 1.10)):
        b.hub(p, Y, q * r, 0.6 * r, 1.58 * r, col)
    b.add(tube([c - side * 1.0 * r - Y * 0.5 * r + u * 0.7 * r, c - side * 1.05 * r - Y * 0.55 * r + E * 0.5, c + E - side * 0.95 * r - Y * 0.6 * r - u * 0.5 * r], 0.13 * r), RUBBER)
    for t in (0.3, 0.7):
        b.add(box(0.34 * r, 0.3 * r, 0.2 * r), CAST, c + E * t - side * 0.88 * r - Y * 0.5 * r, u)
    return b.part()


def _antropomorfico(rb, tool, col):
    r, off = rb.radio, rb.off; r = min(r, 0.2 * np.linalg.norm(off[2]), 0.2 * np.linalg.norm(off[4]))
    zs = off[0, 2] if off[0, 2] > 0.25 * (off[0, 2] + off[1, 2]) else off[0, 2] + 0.40 * off[1, 2]
    P = [_pedestal(r, zs, col), _turret(0, r, zs - off[0, 2], off[1], col), _lower_arm(1, r, off[2], col)]
    b = Body(2); A = off[3]                                   # cabeza del antebrazo con los motores 4, 5 y 6 atrás
    b.hub((0, 0, 0), Y, 1.05 * r, 0.52 * r, -1.0 * r, col, None); b.add(cyl(0.95 * r, 0.45 * r, 0.62 * r, 0.02 * r), RUBBER, z=Y)
    b.motor((0, -0.95 * r, 0), -Y, 0.52 * r, 1.1 * r)
    c = A + _vec(0, -0.2 * r, 0)
    b.add(loft(c - X * 1.35 * r, A + X * 1.05 * r, [(0, 1.75 * r, 1.75 * r, 0.45), (0.45, 1.9 * r, 2.0 * r, 0.55), (0.8, 1.85 * r, 1.9 * r, 0.85), (1, 1.8 * r, 1.8 * r, 1)], Z, 6, 0.08 * r), col)
    if np.linalg.norm(A) > 0.6 * r:
        b.add(loft(_vec(0, -0.22 * r, 0), c, [(0, 1.7 * r, 1.45 * r, 0.6), (1, 1.75 * r, 1.45 * r, 0.6)], X, 3), col)
    for y, z in ((-0.42, 0.42), (0.42, 0.42), (0, -0.42)):
        b.motor(c + _vec(-1.32 * r, y * r, z * r), -X, 0.36 * r, 1.0 * r)
    b.add(cyl(0.84 * r, 1.0 * r, 1.12 * r, 0.02 * r), RUBBER, A, X); P.append(b.part())

    b = Body(3); W = off[4]; L = W[0] if W[0] > 2.6 * r else np.linalg.norm(W); q = min(r, 0.28 * L)   # antebrazo con horquilla
    b.add(cyl(0.9 * r, 1.1 * r, 1.32 * r, 0.05 * r), col, z=X); b.bolts((1.32 * r, 0, 0), X, 0.8 * r, 10, 0.06 * r)
    b.add(loft(X * 1.28 * r, W - X * 0.95 * q, [(0, 1.62 * r, 1.62 * r, 1), (0.35, 1.42 * r, 1.4 * r, 0.9), (0.8, 1.42 * q, 1.18 * q, 0.6), (1, 1.62 * q, 1.12 * q, 0.5)], Z, 7), col)
    for s in (-1, 1):
        m = capsule((-1.25 * q, 0), (0, 0), 0.50 * q, 0.62 * q); V, F = prism(m, 0.50 * q, 0.84 * q, 0.06 * q)
        V = np.stack([V[:, 0], s * V[:, 2], V[:, 1]], 1); F = F if s < 0 else F[:, ::-1]
        b.add((V, F), col, W); b.add(cyl(0.42 * q, 0, 0.08 * q), DARK, W + Y * s * 0.82 * q, Y * s); b.bolts(W + Y * s * 0.88 * q, Y * s, 0.31 * q, 6, 0.045 * q)
    b.add(tube([(1.2 * r, 0, 0.72 * r), (1.75 * r, 0, 1.08 * r), (0.35 * L + 0.8 * r, 0, 1.12 * r), (0.72 * L, 0, 0.92 * r), (L - 0.7 * q, 0, 0.72 * q)], 0.13 * r), RUBBER)
    for t in (0.42, 0.72):
        b.add(box(0.26 * r, 0.42 * r, 0.42 * r), CAST, (t * L, 0, (0.95 if t < 0.5 else 0.78) * r))
    P.append(b.part())

    b = Body(4); D = off[5]; ld = max(np.linalg.norm(D), 0.4 * q); d = D / max(np.linalg.norm(D), 1e-9) if np.linalg.norm(D) > 1e-6 else X
    b.add(cyl(0.60 * q, -0.47 * q, 0.47 * q), col, z=Y)
    b.add(loft((0, 0, 0), d * max(ld - 0.12 * q, 0.5 * q), [(0, 0.9 * q, 1.0 * q, 0.6), (0.6, 0.98 * q, 1.02 * q, 0.9), (1, 0.98 * q, 0.98 * q, 1)], Z, 5), col); P.append(b.part())
    b = Body(5); _flange(b, (0, 0, 0), d, 0.46 * q); _tool(b, d * 0.1 * q, rb.tcp - d * 0.1 * q, 0.95 * q, tool or "pinza"); P.append(b.part())
    return _mirror(P) if np.allclose(off[:, 1], 0) and rb.tcp[1] == 0 else P


def _paletizador(rb, tool, col):
    off = rb.off; L1, L2 = np.linalg.norm(off[2]), np.linalg.norm(off[3]); r = min(rb.radio * 1.15, 0.16 * min(L1, L2))
    P = [_pedestal(r, off[0, 2], col, 4.2), _turret(0, r, 0.0, off[1], col), _lower_arm(1, r, off[2], col)]
    a, e, g = 0.22 * L2, off[3] / L2, 0.9 * r                 # brazo trasero; nivelación de la garra
    b = Body(2)                                               # antebrazo con cola para la barra del paralelogramo
    b.hub((0, 0, 0), Y, 1.12 * r, 0.52 * r, -0.95 * r, col, DARK); b.add(cyl(0.98 * r, 0.45 * r, 0.62 * r, 0.02 * r), RUBBER, z=Y)
    t0 = a / (a + L2)
    b.add(loft(-e * a + Y * -0.25 * r, off[3] - e * 0.55 * r + Y * -0.1 * r, [(0, 0.95 * r, 1.0 * r, 0.5), (t0, 1.45 * r, 2.05 * r, 0.45), (t0 + 0.35 * (1 - t0), 1.35 * r, 1.65 * r, 0.42), (1, 0.95 * r, 1.0 * r, 0.42)], Z, 9, 0.06 * r), col)
    b.add(cyl(0.62 * r, -0.62 * r, 0.42 * r), col, off[3], Y); _brand(b, off[3] * 0.42 + Y * 0.58 * r, Y, 0.55 * r, Z, True)
    b.add(cyl(0.34 * r, -1.45 * r, 0.3 * r), STEEL, -e * a, Y); P.append(b.part())

    def rod(rot, org, via, v, y, rr=0.2 * r):                 # barra con rótulas en los extremos
        b = Body(rot, org, via); u = v / np.linalg.norm(v); c = Y * y
        b.add(cyl(rr, 0.2 * r, np.linalg.norm(v) - 0.2 * r, 0.02 * r, 24), col, c, u)
        for p in (0 * v, v):
            b.add(cyl(0.38 * r, -0.17 * r, 0.17 * r), CAST, p + c, Y); b.add(cyl(0.18 * r, -0.24 * r, 0.24 * r), STEEL, p + c, Y)
        return b.part()
    P.append(rod(1, 1, (2, -e * a), off[2], -1.42 * r))       # motor 3 -> cola del antebrazo
    b = Body(2, 1); m = prism(capsule((0, 0), (-a, 0), 0.62 * r, 0.4 * r), 1.0 * r, 1.26 * r, 0.04 * r)      # manivela en el hombro
    b.add((np.stack([m[0][:, 0], -m[0][:, 2], m[0][:, 1]], 1), m[1]), CAST); P.append(b.part())
    w1, w2 = _vec(-1.55 * r, 0, 0.55 * r), _vec(0, 0, 1.55 * r)                                                 # orientación de la garra
    P.append(rod(1, 1, (3, w1), off[2], 1.98 * r, 0.14 * r)); P.append(rod(2, 2, (3, w2), off[3], 1.98 * r, 0.14 * r))
    b = Body(3, 2)                                            # triángulo del codo
    T = np.array([w1[[0, 2]], (0, 0), w2[[0, 2]]]); T = np.vstack([p + 0.36 * r * np.stack([np.cos(t := np.arange(24) * np.pi / 12), np.sin(t)], 1) for p in T])
    from scipy.spatial import ConvexHull
    V, F = prism(T[ConvexHull(T).vertices], 1.62 * r, 1.8 * r, 0.03 * r); b.add((np.stack([V[:, 0], V[:, 2], V[:, 1]], 1), F[:, ::-1]), CAST); P.append(b.part())
    b = Body(3); H = off[4]                                   # cabezal: horquilla, cuerpo y motor del giro
    for s in (-1, 1):
        b.add(cyl(0.6 * r, 0, 0.3 * r), col, Y * s * 0.62 * r, Y * s)
    b.add(loft(_vec(0, 0.85 * r, 0), w2 + Y * 0.85 * r, [(0, 0.24 * r, 0.9 * r, 0.6), (1, 0.24 * r, 0.6 * r, 0.8)], X, 3), col); b.add(cyl(0.16 * r, 0.7 * r, 1.95 * r), STEEL, w2, Y)
    x = H[0]; b.add(loft((-0.15 * r, 0, -0.1 * r), (x, 0, max(H[2], -0.6 * r) + 0.45 * r), [(0, 2.0 * r, 0.95 * r, 0.4), (0.6, 1.75 * r, 1.05 * r, 0.5), (1, 1.5 * r, 1.0 * r, 0.8)], Z, 4), col)
    b.add(cyl(0.78 * r, H[2] + 0.12 * r, 0.62 * r), col, (x, H[1], 0)); b.motor((x, H[1], 0.6 * r), Z, 0.46 * r, 1.1 * r); P.append(b.part())
    b = Body(4); _flange(b, (0, 0, 0), -Z, 0.6 * r); _tool(b, (0, 0, -0.05 * r), rb.tcp + Z * 0.05 * r, r, tool or "ventosa", True); P.append(b.part())
    return _mirror(P) if np.allclose(off[:, 1], 0) and rb.tcp[1] == 0 else P


def _scara(rb, tool, col):
    off = rb.off; L1, L2 = np.linalg.norm(off[1]), np.linalg.norm(off[2]); r = min(rb.radio, 0.24 * min(L1, L2)); h = off[0, 2]
    P = [_pedestal(r, max(h - 1.72 * r, 0.3 * h), col, 3.9)]
    ac = (0.24, 0.26, 0.29, PAINT)
    b = Body(0); E = off[1]; m = capsule((0, 0), E[:2], 1.5 * r, 1.22 * r)
    b.add(prism(m, -1.7 * r, -0.62 * r, 0.12 * r), col); b.add(prism(capsule((0, 0), E[:2], 1.42 * r, 1.14 * r), -0.66 * r, -0.2 * r, 0.16 * r), ac)
    b.add(cyl(1.05 * r, -0.3 * r, 0.05 * r), col); b.bolts((0, 0, 0.05 * r), Z, 0.82 * r, 8, 0.07 * r); b.add(cyl(1.0 * r, -0.3 * r, 0.0, 0.02 * r), RUBBER, (E[0], E[1], 0)); P.append(b.part())
    b = Body(1); E = off[2]; u = E / L2; qx, qy = E[0], E[1]
    b.add(prism(capsule((0, 0), E[:2], 1.28 * r, 0.98 * r), 0.02 * r, 0.95 * r, 0.1 * r), col)
    b.add(loft(-u * 0.95 * r + Z * 1.75 * r, u * (L2 - 1.15 * r) + Z * 1.6 * r, [(0, 1.75 * r, 1.7 * r, 0.45), (0.5, 1.8 * r, 1.75 * r, 0.42), (1, 1.6 * r, 1.4 * r, 0.42)], Z, 5, 0.18 * r), col)
    a = u * (0.42 * L2 - 0.1 * r); w = np.cross(Z, u)
    for s in (-1, 1):                                         # rejillas laterales y marca
        for k in range(4):
            b.add(box(0.75 * r, 0.05 * r, 0.09 * r), DARK, -u * 0.1 * r + w * s * 0.89 * r + Z * (1.45 + 0.2 * k) * r, Z, w)
        _brand(b, a + u * 0.45 * r + w * s * 0.89 * r + Z * 1.72 * r, w * s, 0.62 * r, Z)
    b.add(cyl(0.72 * r, 0.9 * r, 1.45 * r), ac, (qx, qy, 0)); b.add(cyl(0.5 * r, -0.28 * r, 0.05 * r), STEEL, (qx, qy, 0))
    b.add(tube([-u * 0.7 * r + Z * 2.5 * r, -u * 1.1 * r + Z * 3.6 * r, -u * 0.1 * r + Z * 4.5 * r, u * 0.95 * r + Z * 3.7 * r, u * 0.9 * r + Z * 2.45 * r], 0.2 * r), RUBBER); P.append(b.part())
    b = Body(2); zt = 1.75 * r - rb.q_min[2]                  # husillo de bolas estriado
    b.add(cyl(0.27 * r, off[3, 2], zt, 0.03 * r, 28), STEEL); b.add(cyl(0.42 * r, zt - 0.16 * r, zt + 0.12 * r), DARK)
    z = off[3, 2] + 0.3 * r
    while z < zt - 0.4 * r:
        b.add(cyl(0.285 * r, z, z + 0.05 * r, 0.01 * r, 20), CAST); z += 0.16 * r
    P.append(b.part())
    b = Body(3); b.add(cyl(0.42 * r, -0.02 * r, 0.42 * r), DARK); _flange(b, (0, 0, 0), -Z, 0.5 * r); _tool(b, (0, 0, 0), rb.tcp, 0.85 * r, tool or "ventosa"); P.append(b.part())
    return P


def _rail(b, p, u, L, w, nrm, col=STEEL):
    """Guía lineal de sección en T a lo largo de u, centrada en p."""
    p, u, nrm = np.asarray(p, float), np.asarray(u, float), np.asarray(nrm, float)
    b.add(box(w, 0.55 * w, L, 0.05 * w, 0.03 * w), col, p, u, nrm); b.add(box(0.72 * w, 0.4 * w, L, 0.05 * w, 0.03 * w), col, p + nrm * 0.42 * w, u, nrm)


def _cartesiano(rb, tool, col):
    r, off = rb.radio, rb.off; h = off[0, 2]; m = 3.2 * r
    x0, x1 = off[0, 0] + rb.q_min[0] - m, off[0, 0] + rb.q_max[0] + m + 2.4 * r; yc = off[0, 1] + off[1, 1]
    y0, y1 = yc + rb.q_min[1] - m, yc + rb.q_max[1] + m; Lx, Ly = x1 - x0, y1 - y0; hb = h - 1.75 * r      # techo de los largueros
    b = Body()
    frame = (0.80, 0.82, 0.84, PAINT)
    for x in (x0 + 0.8 * r, x1 - 0.8 * r):
        for y in (y0, y1):
            b.add(box(1.5 * r, 1.5 * r, hb - 1.6 * r - 0.3 * r, 0.2 * r, 0.05 * r), frame, (x, y, (hb - 1.6 * r + 0.3 * r) / 2)); b.add(box(2.6 * r, 2.6 * r, 0.3 * r), CAST, (x, y, 0.15 * r))
            for sx in (-1, 1):
                for sy in (-1, 1):
                    b.add(cyl(0.14 * r, 0, 0.14 * r, None, 6), DARK, (x + sx * 1.02 * r, y + sy * 1.02 * r, 0.3 * r))
        b.add(box(1.1 * r, Ly - 1.4 * r, 1.1 * r, 0.12 * r, 0.05 * r), frame, (x, yc, hb - 2.4 * r))
    for y in (y0, y1):
        b.add(box(Lx, 1.5 * r, 1.6 * r, 0.12 * r, 0.05 * r), col, ((x0 + x1) / 2, y, hb - 0.8 * r)); _rail(b, ((x0 + x1) / 2, y, hb + 0.13 * r), X, Lx - 0.8 * r, 0.5 * r, Z)
        for x in (x0 + 0.25 * r, x1 - 0.25 * r):
            b.add(box(0.28 * r, 0.9 * r, 0.6 * r), RUBBER, (x, y, hb + 0.3 * r))
    b.add(box(Lx - 1.5 * r, 0.7 * r, 0.12 * r, 0.03 * r, 0.02 * r), DARK, ((x0 + x1) / 2, y0 - 1.1 * r, hb - 0.7 * r)); P = [b.part()]

    dy0, dy1 = y0 - off[0, 1], y1 - off[0, 1]; ym = (dy0 + dy1) / 2; zb = hb - h                            # puente (marco 0)
    b = Body(0)
    for y in (dy0, dy1):
        b.add(box(2.6 * r, 1.5 * r, 0.42 * r), CAST, (0, y, zb + 0.6 * r)); b.add(box(2.1 * r, 1.35 * r, 0.8 * r), col, (0, y, zb + 1.1 * r))
    b.add(box(1.7 * r, Ly + 0.6 * r, 1.7 * r, 0.15 * r, 0.06 * r), col, (0, ym, 0)); _brand(b, (-0.86 * r, ym + 0.32 * Ly, 0), -X, 0.9 * r, Z)
    for z in (-0.5, 0.5):
        _rail(b, (0.98 * r, ym, z * r), Y, Ly - 1.6 * r, 0.42 * r, X)
    b.motor((-0.3 * r, dy0 - 0.7 * r, zb + 1.1 * r), -Y, 0.55 * r, 1.4 * r); b.add(box(1.0 * r, Ly - 2.2 * r, 0.12 * r, 0.03 * r, 0.02 * r), DARK, (-0.4 * r, ym, 0.95 * r)); P.append(b.part())

    b = Body(1); xz = off[2, 0]; xr = 2.15 * r                                                                 # carro Y (marco 1): la columna va delante del puente
    b.add(box(0.5 * r, 2.6 * r, 2.5 * r), CAST, (1.42 * r, 0, 0)); b.add(box(0.34 * r, 2.3 * r, 3.4 * r), col, (1.62 * r, 0, 0.35 * r))
    b.add(box(1.9 * r, 0.32 * r, 2.4 * r), col, (2.3 * r, 1.05 * r, 0.2 * r)); b.add(box(1.9 * r, 0.32 * r, 2.4 * r), col, (2.3 * r, -1.05 * r, 0.2 * r))
    b.motor((2.2 * r, 1.2 * r, 0.6 * r), Y, 0.5 * r, 1.35 * r); P.append(b.part())
    return P, xr


def _gantry(rb, tool, col):
    """Pórtico: el eje Z queda en x = 0 del carro; por eso la viga del puente se retrasa xr."""
    P, xr = _cartesiano(rb, tool, col)
    for p in P[1:]:
        p.v = p.v - np.array([xr + 0.1 * rb.radio, 0, 0], np.float32)
    P[0].v = P[0].v - np.array([xr + 0.1 * rb.radio, 0, 0], np.float32)
    r, off = rb.radio, rb.off; top = -off[2, 2] + 1.6 * r - rb.q_min[2]
    b = Body(2); b.add(box(1.35 * r, 1.45 * r, top + 0.1 * r, 0.12 * r, 0.04 * r), LIGHT, (0, 0, (top - 0.1 * r) / 2 + 0.05 * r))
    _rail(b, (-0.76 * r, 0, top / 2), Z, top - 0.6 * r, 0.4 * r, -X); b.add(box(1.6 * r, 1.7 * r, 0.3 * r), CAST, (0, 0, top)); b.motor((0, 0, top + 0.1 * r), Z, 0.45 * r, 1.1 * r)
    b.add(box(0.12 * r, 0.5 * r, top - 0.8 * r, 0.03 * r, 0.02 * r), DARK, (0.72 * r, 0, top / 2))
    b.add(cyl(0.62 * r, -0.35 * r, 0.05 * r), CAST); _flange(b, (0, 0, -0.35 * r), -Z, 0.55 * r); _tool(b, (0, 0, -0.4 * r), rb.tcp + Z * 0.4 * r, r, tool or "ventosa"); P.append(b.part())
    return P


def _cilindrico(rb, tool, col):
    r, off = rb.radio, rb.off; zt = off[1, 2] + rb.q_max[1] + 2.1 * r; zl = off[1, 2] + rb.q_min[1] - 1.75 * r; ac = (0.93, 0.47, 0.13, PAINT)
    zl = max(zl, -off[0, 2] + 0.8 * r)
    P = [_pedestal(r, off[0, 2] + zl, col, 4.4)]
    b = Body(0); H = zt - zl                                  # columna: dos guías, husillo y armario trasero
    b.add(cyl(1.95 * r, zl, zl + 0.45 * r, 0.08 * r), ac); b.bolts((0, 0, zl + 0.45 * r), Z, 1.78 * r, 14, 0.07 * r)
    for y in (-1.25, 1.25):
        b.add(cyl(0.3 * r, zl + 0.3 * r, zt, 0.02 * r, 28), STEEL, (0, y * r, 0))
    b.add(cyl(0.17 * r, zl + 0.3 * r, zt, 0.02 * r, 20), CAST, (-0.95 * r, 1.0 * r, 0))
    for y in (-1.15, 1.15):                                   # dos armarios: el brazo pasa entre ellos
        b.add(box(1.1 * r, 1.0 * r, H - 0.4 * r, 0.25 * r, 0.08 * r), col, (-1.95 * r, y * r, (zl + zt) / 2 + 0.2 * r))
    b.add(box(3.4 * r, 3.5 * r, 0.5 * r, 0.6 * r, 0.1 * r), ac, (-0.85 * r, 0, zt + 0.1 * r))
    b.motor((-0.95 * r, 1.0 * r, zt + 0.3 * r), Z, 0.45 * r, 1.4 * r, -X); _brand(b, (-2.5 * r, 1.15 * r, zt - 1.6 * r), -X, 0.8 * r, Z)
    for k in range(5):
        b.add(box(0.05 * r, 0.7 * r, 0.09 * r), DARK, (-2.5 * r, 1.15 * r, zl + (1.4 + 0.24 * k) * r))
    P.append(b.part())
    e = off[2, 0]; b = Body(1)                                # carro vertical con la guía del brazo
    for y in (-1.25, 1.25):
        b.add(cyl(0.58 * r, -0.95 * r, 0.95 * r), CAST, (0, y * r, 0))
    b.add(box(1.25 * r, 3.2 * r, 1.45 * r, 0.2 * r), ac, (0.12 * r, 0, 0)); xf = max(e - 0.2 * r, 1.4 * r)
    b.add(loft((0.4 * r, 0, 0), (xf, 0, 0), [(0, 2.4 * r, 1.75 * r, 0.3), (1, 1.75 * r, 1.65 * r, 0.3)], Z, 4, 0.08 * r), col); b.add(box(0.12 * r, 1.45 * r, 1.35 * r), RUBBER, (xf, 0, 0))
    b.motor((0.75 * r, -1.0 * r, 0), -Y, 0.45 * r, 1.2 * r); P.append(b.part())
    b = Body(2); G = off[3]; tail = min(rb.q_max[2] + e + 0.2 * r, rb.q_max[2] + 4 * r)                         # brazo telescópico
    b.add(box(tail + G[0], 0.95 * r, 0.95 * r, 0.12 * r, 0.05 * r), LIGHT, ((G[0] - tail) / 2, 0, 0)); _rail(b, ((G[0] - tail) / 2, 0, 0.5 * r), X, tail + G[0] - 0.8 * r, 0.32 * r, Z)
    b.add(box(1.5 * r, 1.4 * r, 1.4 * r, 0.3 * r), ac, (G[0], G[1], 0)); b.add(cyl(0.55 * r, min(G[2], -0.75 * r) + 0.12 * r, 0), CAST, (G[0], G[1], 0)); b.motor((G[0], G[1], 0.65 * r), Z, 0.42 * r, 1.1 * r, X)
    P.append(b.part())
    b = Body(3); _flange(b, (0, 0, 0), -Z, 0.55 * r); _tool(b, (0, 0, 0), rb.tcp, r, tool or "pinza"); P.append(b.part())
    return P


def _polar(rb, tool, col):
    r, off = rb.radio * 1.1, rb.off; S = off[1]; P = [_pedestal(r, off[0, 2], col, 4.4)]
    b = Body(0)                                               # torre con horquilla
    b.add(cyl(1.75 * r, 0, 0.45 * r, 0.08 * r), col); b.bolts((0, 0, 0.45 * r), Z, 1.58 * r, 14, 0.07 * r)
    zf = max(S[2] - 2.6 * r, 0.9 * r); b.add(loft((0, 0, 0.4 * r), (S[0], 0, zf), [(0, 2.9 * r, 2.7 * r, 0.7), (1, 3.7 * r, 2.4 * r, 0.4)], X, 6, 0.06 * r), col)
    for s in (-1, 1):
        V, F = prism(capsule((S[0], zf - 0.5 * r), (S[0], S[2]), 1.25 * r, 1.0 * r), 1.3 * r, 1.85 * r, 0.08 * r)
        b.add((np.stack([V[:, 0], s * V[:, 2], V[:, 1]], 1), F if s < 0 else F[:, ::-1]), col)
        b.add(cyl(0.72 * r, 0, 0.12 * r), DARK, S + Y * s * 1.82 * r, Y * s); b.bolts(S + Y * s * 1.94 * r, Y * s, 0.56 * r, 8, 0.065 * r)
    b.motor(S + _vec(0, -1.9 * r, 0), -Y, 0.6 * r, 1.4 * r); b.motor((-1.3 * r, 0, 0.5 * r), Z, 0.5 * r, 1.3 * r, -X); P.append(b.part())
    b = Body(1); e = off[2, 0]; xf = max(e - 0.8 * r, 1.6 * r); xb = -min(rb.q_max[2] + 0.4 * r, 0.75 * xf + 2.4 * r)   # carcasa del brazo
    t = -xb / (xf - xb)
    b.add(cyl(0.95 * r, -1.27 * r, 1.27 * r), CAST, z=Y)
    b.add(loft((xb, 0, 0), (xf, 0, 0), [(0, 1.7 * r, 1.8 * r, 0.35), (t, 2.2 * r, 2.35 * r, 0.35), (1, 1.7 * r, 1.75 * r, 0.35)], Z, 8, 0.12 * r), col)
    b.add(box(0.14 * r, 1.45 * r, 1.5 * r), RUBBER, (xf + 0.02 * r, 0, 0)); b.motor((xb + 0.05 * r, 0, 0.1 * r), -X, 0.55 * r, 1.4 * r)
    for s in (-1, 1):
        _brand(b, (0.62 * xf, s * 0.98 * r, 0), Y * s, 0.85 * r, Z)
    b.add(tube([(xb + 0.5 * r, 0.3 * r, 0.9 * r), (0.4 * xb, 0.3 * r, 1.6 * r), (0.3 * xf, 0.3 * r, 1.55 * r), (0.7 * xf, 0.3 * r, 0.95 * r)], 0.15 * r), RUBBER); P.append(b.part())
    b = Body(2); tail = min(rb.q_max[2] + 1.6 * r, e - xb - 0.2 * r + 0)                                       # vástagos y placa
    for y in (-0.45, 0.45):
        b.add(cyl(0.22 * r, -tail, -0.1 * r, 0.02 * r, 24), STEEL, (0, y * r, 0.42 * r), X)
    b.add(box(tail, 0.75 * r, 0.6 * r, 0.1 * r, 0.04 * r), LIGHT, (-tail / 2 - 0.05 * r, 0, -0.32 * r)); b.add(box(0.5 * r, 1.65 * r, 1.65 * r), CAST, (-0.3 * r, 0, 0))
    _flange(b, (0, 0, 0), X, 0.55 * r); _tool(b, (0, 0, 0), rb.tcp, r, tool or "pinza"); P.append(b.part())
    return P


def _generico(rb, tool, col):
    """Cualquier otra cadena: articulación torneada por eje y eslabones de fundición entre ellas."""
    r, off, n = rb.radio, rb.off, rb.ns; P = []
    h0 = off[0, 2]
    if h0 > 0.8 * r and abs(off[0, 0]) + abs(off[0, 1]) < 1e-9:
        P.append(_pedestal(r, h0 - (0.6 * r if h0 > 2 * r else 0), col))
    else:
        b = Body(); b.add(cyl(2 * r, -0.3 * r, 0), CAST)
        if np.linalg.norm(off[0]) > 0.3 * r:
            b.add(loft((0, 0, 0), off[0], [(0, 1.8 * r, 1.8 * r, 0.7), (1, 1.4 * r, 1.4 * r, 0.7)], Z, 4), col)
        P.append(b.part())
    for i, j in enumerate(rb.joints):
        k = r * (1 - 0.4 * i / n); b = Body(i); d = off[i + 1] if i < n - 1 else rb.tcp; ax = rb.ax[i]
        if j.tipo == "R":
            b.hub((0, 0, 0), ax, 1.05 * k, -0.85 * k, 0.85 * k, col)
        else:
            lo, hi = rb.q_min[min(i, rb.n - 1)], rb.q_max[min(i, rb.n - 1)]; b.add(box(1.1 * k, 1.1 * k, max(hi - lo, k)), LIGHT, -ax * (lo + hi) / 2, ax); b.add(box(1.7 * k, 1.7 * k, 1.2 * k), CAST, z=ax)
        if i == n - 1:
            if np.linalg.norm(d) > 1e-6:
                u = d / np.linalg.norm(d); g = min(0.9 * k, 0.4 * np.linalg.norm(d)); _flange(b, u * g, u, 0.55 * k); _tool(b, u * g, d - u * g, 0.9 * k, tool or "pinza")
        elif np.linalg.norm(d) > 0.3 * k:
            b.add(loft((0, 0, 0), d, [(0, 1.5 * k, 1.6 * k, 0.6), (0.5, 1.2 * k, 1.3 * k, 0.6), (1, 1.25 * k, 1.3 * k, 0.6)], Z, 6), col)
        P.append(b.part())
    return P


_BUILD = {"antropomorfico": (_antropomorfico, "RzRyRyRxRyRx"), "paletizador": (_paletizador, "RzRyRyRyRz"), "scara": (_scara, "RzRzPzRz"),
          "cartesiano": (_gantry, "PxPyPz"), "cilindrico": (_cilindrico, "RzPzPxRz"), "polar": (_polar, "RzRyPx")}


def rgb(rb):
    """Color de la carcasa: el del archivo del robot (color = \"#rrggbb\") o el de su familia."""
    h = (rb.color or COLORS.get(rb.analitica, "#f0701a")).lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)) + (PAINT,)


def build(rb, tool=None):
    """Piezas del robot. tool: None (la habitual del robot), 'pinza', 'ventosa', 'antorcha' o 'pistola'."""
    fn, sig = _BUILD.get(rb.analitica, (None, ""))
    if fn is not None and "".join(j.tipo + j.eje for j in rb.joints) == sig:
        try:
            P = fn(rb, tool, rgb(rb))
            if all(np.isfinite(p.v).all() and np.isfinite(p.n).all() for p in P):
                return P
        except (ValueError, ZeroDivisionError, FloatingPointError, IndexError):
            pass                                              # cotas extremas de un robot propio: dibujo genérico
    return _generico(rb, tool, rgb(rb))
