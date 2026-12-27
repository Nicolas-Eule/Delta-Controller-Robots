# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Rutinas de proceso para robots industriales (posición del TCP + giro ψ(t) + inclinación).

Reutiliza las rutinas del Delta (trajectory.py) y añade paletizado, soldadura
con oscilación y pintura en barrido. Unidades SI; los campos de la interfaz
están en mm, grados y segundos (FIELDS).
"""
from __future__ import annotations

import dataclasses as dc
import math

import numpy as np

from .. import trajectory as T


@dc.dataclass
class Task:
    t: np.ndarray
    p: np.ndarray
    giro: np.ndarray
    inclinacion: float
    name: str
    kind: str
    params: dict

    @property
    def duration(self):
        return float(self.t[-1])

    @property
    def dt(self):
        return float(self.t[1] - self.t[0])


# clave -> (nombre, [(campo, etiqueta, unidad, valor por defecto, mín, máx)]). "L" = escala con el robot (m)
S, MM, DEG, N = "s", "mm", "°", ""
FIELDS = {
    "pick_place": ("Pick & place", [("ancho", "Traslado", MM, 0.30, 5, 5000), ("alto", "Altura de subida", MM, 0.05, 1, 2000),
                                    ("T", "Tiempo de ciclo", S, 1.6, 0.1, 60), ("ciclos", "Ciclos", N, 1, 1, 50),
                                    ("giro_deg", "Giro de la pieza", DEG, 90, -180, 180)]),
    "paletizado": ("Paletizado en malla", [("nx", "Columnas", N, 2, 1, 6), ("ny", "Filas", N, 2, 1, 6), ("capas", "Capas", N, 1, 1, 4),
                                           ("paso", "Paso entre cajas", MM, 0.08, 5, 1500), ("alto_caja", "Alto de caja", MM, 0.04, 1, 1000),
                                           ("alto", "Altura de subida", MM, 0.10, 1, 2000), ("T", "Tiempo por caja (ida y vuelta)", S, 2.4, 0.2, 60)]),
    "soldadura": ("Cordón de soldadura con oscilación", [("largo", "Largo del cordón", MM, 0.24, 5, 5000), ("amplitud", "Amplitud", MM, 0.006, 0, 200),
                                                        ("paso", "Paso de la oscilación", MM, 0.012, 1, 500), ("vel", "Velocidad de avance", "mm/s", 0.04, 1, 1000),
                                                        ("inclinacion_deg", "Inclinación de la antorcha", DEG, 20, -60, 60)]),
    "pintura": ("Pintura en barrido", [("largo", "Ancho del panel", MM, 0.26, 5, 5000), ("alto", "Fondo del panel", MM, 0.18, 5, 5000),
                                       ("pasadas", "Pasadas", N, 4, 1, 40), ("T", "Tiempo total", S, 5.0, 0.5, 300)]),
    "circulo": ("Círculo", [("radio", "Radio", MM, 0.08, 1, 3000), ("T", "Tiempo por vuelta", S, 2.5, 0.2, 60), ("vueltas", "Vueltas", N, 1, 1, 20)]),
    "cuadrado": ("Cuadrado con esquinas", [("lado", "Lado", MM, 0.16, 5, 5000), ("T", "Tiempo por vuelta", S, 4.0, 0.4, 60)]),
    "helice": ("Hélice", [("radio", "Radio", MM, 0.06, 1, 3000), ("altura", "Altura", MM, 0.08, 1, 3000), ("vueltas", "Vueltas", N, 2, 1, 20),
                          ("T", "Tiempo", S, 4.0, 0.4, 120)]),
    "ocho": ("Figura en ocho", [("ancho", "Ancho", MM, 0.20, 5, 5000), ("T", "Tiempo", S, 3.5, 0.3, 60)]),
    "puntos": ("Puntos XYZ", []),
}
SCALED = {MM, "mm/s"}


def defaults(robot, kind):
    """Valores por defecto (SI), con las longitudes escaladas al tamaño del robot."""
    k = float(np.clip(np.linalg.norm(robot.centro[:2]) / 0.40, 0.5, 6.0))
    out = {}
    for f, _lbl, unit, v, _lo, _hi in FIELDS[kind][1]:
        out[f] = v * k if unit in SCALED else v
    if "T" in out and k > 1:
        out["T"] = round(out["T"] * math.sqrt(k), 2)
    return out


def _chain(pts, times, dt):
    P = [np.asarray(pts[0], float)[None]]
    for a, b, tt in zip(pts[:-1], pts[1:], times):
        P.append(T.point_to_point(a, b, max(tt, 4 * dt), dt).p[1:])
    return np.vstack(P)


def _smooth(n):
    return T._s5(np.linspace(0, 1, n))[0]


def _weld(c, dt, largo, amplitud, paso, vel):
    """Avance en Y con oscilación transversal en X; entra y sale con velocidad cero."""
    Tt = largo / vel
    t = np.arange(0, Tt + dt / 2, dt)
    ta = min(0.3, Tt / 4)                                       # rampa trapezoidal suavizada
    v = np.clip(np.minimum(t, Tt - t) / ta, 0, 1); v = v * v * (3 - 2 * v)
    s = np.concatenate([[0], np.cumsum((v[1:] + v[:-1]) / 2)]); s = s / s[-1] * largo
    env = v
    return np.column_stack([c[0] + amplitud * env * np.sin(2 * math.pi * s / paso), c[1] - largo / 2 + s, np.full_like(t, c[2])])


def build(robot, kind, centro=None, velocidad=1.0, puntos=None, **kw):
    """Construye la rutina. kw: valores SI de FIELDS (los que falten, por defecto)."""
    dt = robot.dt
    c = np.array(robot.centro if centro is None else centro, float)
    a = defaults(robot, kind); a.update({k: v for k, v in kw.items() if v is not None})
    giro, inc = None, 0.0
    if kind == "pick_place":
        tr = T.pick_and_place(c, a["ancho"], a["alto"], a["T"], dt, int(a["ciclos"]))
        # se desplaza en Y (frente al robot) para usar el giro de la base
        d = tr.p - c; p = c + np.column_stack([-d[:, 1], d[:, 0], d[:, 2]])
        giro = math.radians(a["giro_deg"]) * (d[:, 0] / a["ancho"] + 0.5)
    elif kind == "paletizado":
        nx, ny, nz = int(a["nx"]), int(a["ny"]), int(a["capas"])
        s, hb = a["paso"], a["alto_caja"]
        pick = c + np.array([0, -(ny + 1) * s / 2 - s / 2, 0]); pts, tm = [pick], []
        top = c[2] + (nz - 1) * hb + a["alto"]
        for iz in range(nz):
            for ix in range(nx):
                for iy in range(ny):
                    q = c + np.array([(ix - (nx - 1) / 2) * s, (iy + 0.5) * s, iz * hb])
                    u, w = np.array([pick[0], pick[1], top]), np.array([q[0], q[1], top])
                    pts += [u, w, q, w, u, pick]
                    f = a["T"] / 2
                    tm += [0.25 * f, 0.5 * f, 0.25 * f] * 2
        p = _chain(pts, tm, dt)
    elif kind == "soldadura":
        p = _weld(c, dt, a["largo"], a["amplitud"], max(a["paso"], 1e-3), max(a["vel"], 1e-3)); inc = math.radians(a["inclinacion_deg"])
    elif kind == "pintura":
        n = int(a["pasadas"]); pts = []
        for i in range(n):
            x = c[0] - a["alto"] / 2 + (a["alto"] * i / (n - 1) if n > 1 else a["alto"] / 2)
            ys = (-1, 1) if i % 2 == 0 else (1, -1)
            pts += [np.array([x, c[1] + k * a["largo"] / 2, c[2]]) for k in ys]
        ln = np.array([np.linalg.norm(b - q) for q, b in zip(pts[:-1], pts[1:])]); wt = np.sqrt(ln)
        p = _chain(pts, a["T"] * wt / wt.sum(), dt)
    elif kind == "puntos":
        p = T.waypoints(puntos or [], interp=a.get("interp", "quintico"), dt=dt).p
    else:
        fn = {"circulo": T.circle, "cuadrado": T.square, "helice": T.helix, "ocho": T.figure_eight}[kind]
        p = fn(c, dt=dt, **{k: (int(v) if k == "vueltas" else v) for k, v in a.items()}).p
    if giro is None:
        giro = np.zeros(len(p))
    if robot.tarea != "6d":
        inc = 0.0
    task = Task(np.arange(len(p)) * dt, p, giro, inc, FIELDS[kind][0], kind, dict(a, centro=c.tolist()))
    return retime(task, velocidad)


def retime(task, k):
    """La misma ruta, k veces más rápido."""
    if abs(k - 1) < 1e-9:
        return task
    dt = task.dt
    t = np.arange(0, task.duration / k + dt / 2, dt)
    src = np.clip(t * k, 0, task.duration)
    i = np.minimum((src / dt).astype(int), len(task.t) - 2); f = src / dt - i

    def itp(y):                                       # Hermite cúbica: conserva la aceleración continua a tramos
        g = np.gradient(y, axis=0); s = f if y.ndim == 1 else f[:, None]
        return ((2 * s ** 3 - 3 * s ** 2 + 1) * y[i] + (s ** 3 - 2 * s ** 2 + s) * g[i]
                + (3 * s ** 2 - 2 * s ** 3) * y[i + 1] + (s ** 3 - s ** 2) * g[i + 1])
    return dc.replace(task, t=t, p=itp(task.p), giro=itp(task.giro), params=dict(task.params, velocidad=k))
