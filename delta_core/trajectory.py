# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Rutinas (trayectorias cartesianas) típicas de un Delta.

Cada rutina devuelve un objeto Trajectory con t, p, v, a muestreados a dt.
Todas usan perfiles suaves (quíntico o s(t) de 5º orden) para que la
aceleración sea continua; la exigencia se controla con la duración.
"""
from __future__ import annotations

import dataclasses as dc
import math

import numpy as np

from .kinematics.analytic import ik_closed


@dc.dataclass
class Trajectory:
    t: np.ndarray
    p: np.ndarray
    v: np.ndarray
    a: np.ndarray
    name: str = ""
    params: dict = dc.field(default_factory=dict)

    @property
    def duration(self):
        return float(self.t[-1])

    def joint_reference(self, m):
        """Referencia articular por IK cerrada (q, qd, qdd por diferencias)."""
        q = np.array([ik_closed(m, p) for p in self.p], dtype=float)
        dt = self.t[1] - self.t[0]
        qd = np.gradient(q, dt, axis=0)
        qdd = np.gradient(qd, dt, axis=0)
        return q, qd, qdd


def _s5(tau):
    """Perfil quíntico normalizado s, s', s'' (tau en [0,1])."""
    tau = np.clip(tau, 0, 1)
    s = 10 * tau ** 3 - 15 * tau ** 4 + 6 * tau ** 5
    ds = 30 * tau ** 2 - 60 * tau ** 3 + 30 * tau ** 4
    dds = 60 * tau - 180 * tau ** 2 + 120 * tau ** 3
    return s, ds, dds


def _finish(t, p, name, params, dt):
    v = np.gradient(p, dt, axis=0)
    a = np.gradient(v, dt, axis=0)
    return Trajectory(t, p, v, a, name, params)


def point_to_point(p0, p1, T, dt=0.005, **kw):
    t = np.arange(0, T + dt / 2, dt)
    s, _, _ = _s5(t / T)
    p = np.asarray(p0) + np.outer(s, np.asarray(p1) - np.asarray(p0))
    return _finish(t, p, "Punto a punto", dict(p0=list(p0), p1=list(p1), T=T), dt)


def pick_and_place(center, ancho=0.12, alto=0.025, T=0.8, dt=0.005, ciclos=1, **kw):
    """Ciclo tipo Adept (subir-trasladar-bajar), escalado al espacio de trabajo
    del Delta del LabSIR (25 x 305 x 25 mm en el estándar industrial)."""
    c = np.asarray(center, float)
    A = c + np.array([-ancho / 2, 0, 0]); B = c + np.array([ancho / 2, 0, 0])
    up = np.array([0, 0, alto])
    pts = [A, A + up, B + up, B, B + up, A + up, A]
    seg_T = [0.15, 0.7, 0.15, 0.15, 0.7, 0.15]
    seg_T = np.array(seg_T) / sum(seg_T) * T
    P = []
    for _ in range(ciclos):
        for i in range(6):
            n = max(2, int(round(seg_T[i] / dt)))
            s, _, _ = _s5(np.linspace(0, 1, n, endpoint=False))
            P.append(pts[i] + np.outer(s, pts[i + 1] - pts[i]))
    P.append(A[None])
    p = np.vstack(P)
    t = np.arange(len(p)) * dt
    return _finish(t, p, "Pick & place", dict(center=list(c), ancho=ancho, alto=alto, T=T, ciclos=ciclos), dt)


def circle(center, radio=0.06, T=2.0, vueltas=1, dt=0.005, **kw):
    c = np.asarray(center, float)
    t = np.arange(0, T + dt / 2, dt)
    s, _, _ = _s5(t / T)
    ang = 2 * math.pi * vueltas * s
    p = np.column_stack([c[0] + radio * np.cos(ang), c[1] + radio * np.sin(ang), np.full_like(t, c[2])])
    pre = point_to_point(c, p[0], 0.5, dt)
    p = np.vstack([pre.p, p[1:]])
    t = np.arange(len(p)) * dt
    return _finish(t, p, "Círculo", dict(center=list(c), radio=radio, T=T, vueltas=vueltas), dt)


def helix(center, radio=0.05, altura=0.06, T=3.0, vueltas=2, dt=0.005, **kw):
    c = np.asarray(center, float)
    t = np.arange(0, T + dt / 2, dt)
    s, _, _ = _s5(t / T)
    ang = 2 * math.pi * vueltas * s
    p = np.column_stack([c[0] + radio * np.cos(ang), c[1] + radio * np.sin(ang), c[2] - altura / 2 + altura * s])
    pre = point_to_point(c, p[0], 0.5, dt)
    p = np.vstack([pre.p, p[1:]])
    t = np.arange(len(p)) * dt
    return _finish(t, p, "Hélice", dict(center=list(c), radio=radio, altura=altura, T=T, vueltas=vueltas), dt)


def figure_eight(center, ancho=0.10, T=3.0, dt=0.005, **kw):
    c = np.asarray(center, float)
    t = np.arange(0, T + dt / 2, dt)
    s, _, _ = _s5(t / T)
    ang = 2 * math.pi * s
    p = np.column_stack([c[0] + ancho / 2 * np.sin(ang), c[1] + ancho / 4 * np.sin(2 * ang), np.full_like(t, c[2])])
    return _finish(t, p, "Figura en ocho", dict(center=list(c), ancho=ancho, T=T), dt)


def square(center, lado=0.10, T=2.0, dt=0.005, **kw):
    """Cuadrado con paradas en las esquinas (curvatura alta, arranques/paradas)."""
    c = np.asarray(center, float)
    h = lado / 2
    pts = [c + np.array(v) for v in ([-h, -h, 0], [h, -h, 0], [h, h, 0], [-h, h, 0], [-h, -h, 0])]
    P = [point_to_point(c, pts[0], 0.4, dt).p[:-1]]
    for i in range(4):
        P.append(point_to_point(pts[i], pts[i + 1], T / 4, dt).p[:-1])
    P.append(pts[-1][None])
    p = np.vstack(P)
    t = np.arange(len(p)) * dt
    return _finish(t, p, "Cuadrado", dict(center=list(c), lado=lado, T=T), dt)


def _clamped_spline(tk, yk, t):
    """Spline cúbica con velocidad cero en los extremos (por eje)."""
    n = len(tk) - 1
    h = np.diff(tk)
    A = np.zeros((n + 1, n + 1)); b = np.zeros(n + 1)
    A[0, 0], A[0, 1] = 2 * h[0], h[0]; b[0] = 3 * (yk[1] - yk[0]) / h[0]
    A[n, n - 1], A[n, n] = h[-1], 2 * h[-1]; b[n] = -3 * (yk[n] - yk[n - 1]) / h[-1]
    for i in range(1, n):
        A[i, i - 1], A[i, i], A[i, i + 1] = h[i - 1], 2 * (h[i - 1] + h[i]), h[i]
        b[i] = 3 * ((yk[i + 1] - yk[i]) / h[i] - (yk[i] - yk[i - 1]) / h[i - 1])
    c = np.linalg.solve(A, b)
    i = np.clip(np.searchsorted(tk, t, side="right") - 1, 0, n - 1)
    hi, dx = h[i], t - tk[i]
    bb = (yk[i + 1] - yk[i]) / hi - hi * (2 * c[i] + c[i + 1]) / 3
    d = (c[i + 1] - c[i]) / (3 * hi)
    return yk[i] + bb * dx + c[i] * dx ** 2 + d * dx ** 3


def _pchip(tk, yk, t):
    """Hermite cúbica monótona (Fritsch-Carlson) con velocidad cero en los extremos:
    pasa por los puntos SIN pasarse de ellos (no hay sobreoscilación entre dos puntos)."""
    h = np.diff(tk); dlt = np.diff(yk) / h
    n = len(tk); d = np.zeros(n)
    for k in range(1, n - 1):
        if dlt[k - 1] * dlt[k] > 0:
            w1, w2 = 2 * h[k] + h[k - 1], h[k] + 2 * h[k - 1]
            d[k] = (w1 + w2) / (w1 / dlt[k - 1] + w2 / dlt[k])
    i = np.clip(np.searchsorted(tk, t, side="right") - 1, 0, n - 2)
    s = (t - tk[i]) / h[i]
    h00, h10 = 2 * s ** 3 - 3 * s ** 2 + 1, s ** 3 - 2 * s ** 2 + s
    h01, h11 = -2 * s ** 3 + 3 * s ** 2, s ** 3 - s ** 2
    return h00 * yk[i] + h10 * h[i] * d[i] + h01 * yk[i + 1] + h11 * h[i] * d[i + 1]


def segment_of(puntos, t, interp="quintico"):
    """Índice k del tramo P(k) -> P(k+1) en que está el instante t de una rutina por puntos (un ciclo, 100 %)."""
    tk = 0.0
    for k in range(1, len(puntos)):
        tk += max(float(puntos[k].get("t", 1.0)), 0.05) + (float(puntos[k].get("pausa", 0.0)) if interp != "spline" else 0.0)
        if t <= tk + 1e-9:
            return k - 1
    return len(puntos) - 2


def waypoints(puntos, interp="quintico", dt=0.005, **kw):
    """Rutina por puntos XYZ. puntos = [{'x','y','z' [m], 't' [s] del tramo que
    llega al punto, 'pausa' [s]}, ...]. interp: 'quintico' (para en cada
    punto) o 'spline' (pasa por los puntos sin detenerse; Hermite monótona, que
    no se sale más allá de los puntos guardados)."""
    P = np.array([[w["x"], w["y"], w["z"]] for w in puntos], float)
    if len(P) < 2:
        raise ValueError("Se necesitan al menos dos puntos")
    seg = np.array([max(float(w.get("t", 1.0)), 0.05) for w in puntos[1:]])
    if interp == "spline" and len(P) > 2:
        tk = np.r_[0, np.cumsum(seg)]
        t = np.arange(0, tk[-1] + dt / 2, dt)
        p = np.column_stack([_pchip(tk, P[:, k], t) for k in range(3)])
    else:
        chunks = [P[:1]]
        for i in range(1, len(P)):
            n = max(2, int(round(seg[i - 1] / dt)))
            s, _, _ = _s5(np.linspace(0, 1, n + 1)[1:])
            chunks.append(P[i - 1] + np.outer(s, P[i] - P[i - 1]))
            pausa = float(puntos[i].get("pausa", 0.0))
            if pausa > 0:
                chunks.append(np.repeat(P[i][None], int(round(pausa / dt)), axis=0))
        p = np.vstack(chunks)
        t = np.arange(len(p)) * dt
    return _finish(t, p, "Puntos XYZ", dict(puntos=puntos, interp=interp), dt)


def samples(p, dt=0.005, name="Rutina por código", **kw):
    """Trayectoria dada muestra a muestra (m, ya a dt). La usa el editor de rutinas por código
    y la Raspberry Pi cuando recibe una rutina hecha con código (kind 'muestras')."""
    P = np.asarray(p, float).reshape(-1, 3)
    if len(P) < 2:
        raise ValueError("La rutina debe tener al menos dos muestras")
    t = np.arange(len(P)) * dt
    return _finish(t, P, name, dict(n=len(P), duracion=float(t[-1]), origen="codigo"), dt)


def retime(traj: Trajectory, factor: float) -> Trajectory:
    """Misma ruta, recorrida factor veces más rápido (factor 2 = mitad de tiempo)."""
    factor = float(factor)
    if abs(factor - 1.0) < 1e-9:
        return traj
    if factor <= 0:
        raise ValueError("El factor de velocidad debe ser positivo")
    dt = float(traj.t[1] - traj.t[0])
    T = traj.duration / factor
    t = np.arange(0, T + dt / 2, dt)
    src = np.clip(t * factor, 0, traj.duration)
    p = np.column_stack([np.interp(src, traj.t, traj.p[:, k]) for k in range(3)])
    out = _finish(t, p, traj.name, dict(traj.params), dt)
    return out


def repeat(traj: Trajectory, n: int, T_return=None) -> Trajectory:
    """Repite la rutina n veces. Si no termina donde empezó, agrega un tramo
    suave de regreso al inicio entre ciclo y ciclo."""
    n = int(n)
    if n <= 1:
        return traj
    dt = float(traj.t[1] - traj.t[0])
    p0, p1 = traj.p[0], traj.p[-1]
    gap = float(np.linalg.norm(p1 - p0))
    back = np.empty((0, 3))
    if gap > 5e-4:
        Tr = T_return or max(0.4, 2.0 * gap / 0.15)          # ~ 0.15 m/s de pico en el regreso
        back = point_to_point(p1, p0, Tr, dt).p[1:]
    p = np.vstack([traj.p] + [np.vstack([back, traj.p[1:]]) for _ in range(n - 1)])
    t = np.arange(len(p)) * dt
    return _finish(t, p, traj.name, dict(traj.params), dt)


MAX_REPETICIONES = 200


def excitation(center, amplitud=0.035, T=8.0, dt=0.005, **kw):
    """Trayectoria excitante para identificación (multiseno: armónicos distintos
    en x, y, z con entrada y salida suaves). Hace que la matriz de regresión
    tenga buen número de condición."""
    c = np.asarray(center, float)
    t = np.arange(0, T + dt / 2, dt)
    w0 = 2 * math.pi / T
    win = np.clip(np.minimum(t, T - t) / min(0.8, T / 4), 0, 1)
    win = win ** 2 * (3 - 2 * win)
    A = float(amplitud)
    x = A * (0.6 * np.sin(1 * w0 * t) + 0.4 * np.sin(4 * w0 * t + 0.7))
    y = A * (0.6 * np.sin(2 * w0 * t + 1.1) + 0.4 * np.sin(5 * w0 * t + 0.3))
    z = 0.5 * A * (0.6 * np.sin(3 * w0 * t + 0.5) + 0.4 * np.sin(7 * w0 * t + 1.9))
    p = c + np.column_stack([x, y, z]) * win[:, None]
    return _finish(t, p, "Excitación (identificación)", dict(center=list(c), amplitud=A, T=T), dt)


def shift(traj: Trajectory, offset) -> Trajectory:
    """Trayectoria de la plataforma a partir de la del TCP (offset = TCP - plataforma)."""
    off = np.asarray(offset, float)
    return Trajectory(traj.t, traj.p - off, traj.v, traj.a, traj.name, dict(traj.params, offset_tcp=off.tolist()))


ROUTINES = {
    "pick_place": ("Pick & place (ciclo tipo Adept)", pick_and_place),
    "circulo": ("Círculo", circle),
    "helice": ("Hélice", helix),
    "ocho": ("Figura en ocho", figure_eight),
    "cuadrado": ("Cuadrado con esquinas", square),
    "p2p": ("Punto a punto", point_to_point),
    "excitacion": ("Excitación (identificación)", excitation),
    "puntos": ("Puntos XYZ (editor)", waypoints),
    "muestras": ("Rutina por código", samples),
}
EDITABLE = [k for k in ROUTINES if k != "muestras"]     # las que se eligen en la pestaña Rutina

DEFAULT_CENTER = [0.0, 0.0, -0.30]


def build(kind: str, dt=0.005, **params) -> Trajectory:
    """Construye la rutina. Parámetros comunes a todas las rutinas:
    repeticiones (ciclos, >= 1) y velocidad (factor de tiempo, 1.0 = 100 %)."""
    fn = ROUTINES[kind][1]
    rep = int(round(float(params.pop("repeticiones", 1) or 1)))
    vel = float(params.pop("velocidad", 1.0) or 1.0)
    if not 1 <= rep <= MAX_REPETICIONES:
        raise ValueError(f"Repeticiones fuera de rango (1 a {MAX_REPETICIONES})")
    if kind == "pick_place" and rep > 1:                   # el pick & place ya sabe repetirse sin tramo de regreso
        params["ciclos"] = int(params.get("ciclos", 1)) * rep; rep = 1
    if kind == "p2p":
        params.setdefault("p0", [0.0, 0.0, -0.30])
        params.setdefault("p1", [0.08, 0.05, -0.34])
        params.setdefault("T", 1.0)
        params.pop("center", None)
    elif kind in ("puntos", "muestras"):
        params.pop("center", None)
    else:
        params.setdefault("center", DEFAULT_CENTER)
    traj = fn(dt=dt, **params)
    traj = repeat(retime(traj, vel), rep)
    traj.params["kind"] = kind
    if rep > 1 or kind == "pick_place":
        traj.params["repeticiones"] = rep if kind != "pick_place" else 1
    if vel != 1.0:
        traj.params["velocidad"] = vel
    return traj
