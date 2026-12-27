# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Solución cerrada: IK por brazo (ecuación A cos q + B sin q = C) y FK por
intersección de tres esferas. Es la referencia exacta para los demás métodos."""
from __future__ import annotations

import math

import numpy as np

from . import geometry as geo
from .base import KinematicSolver, SolveResult, register


def ik_closed(m, p):
    p = np.asarray(p, dtype=float)
    q = np.empty(3)
    for i, f in enumerate(m.phi):
        c, s = math.cos(f), math.sin(f)
        x = c * p[0] + s * p[1]          # radial en el plano del brazo
        y = -s * p[0] + c * p[1]         # tangencial
        z = p[2]
        a = x - (m.R - m.r)
        A, B = -2 * m.L1 * a, 2 * m.L1 * z
        C = m.L2 ** 2 - a * a - y * y - z * z - m.L1 ** 2
        rho = math.hypot(A, B)
        if rho < 1e-12 or abs(C) > rho:
            return None
        base, d = math.atan2(B, A), math.acos(C / rho)
        t1, t2 = base + d, base - d
        t1 = math.atan2(math.sin(t1), math.cos(t1))
        t2 = math.atan2(math.sin(t2), math.cos(t2))
        q[i] = t1 if math.cos(t1) >= math.cos(t2) else t2   # rama "codo afuera"
    return q


def fk_closed(m, q, lower=True):
    E = geo.elbows(m, q)
    p1, p2, p3 = E
    d12 = p2 - p1
    d = np.linalg.norm(d12)
    if d < 1e-12:
        return None
    ex = d12 / d
    i = ex @ (p3 - p1)
    ey = p3 - p1 - i * ex
    nj = np.linalg.norm(ey)
    if nj < 1e-12:
        return None
    ey /= nj
    ez = np.cross(ex, ey)
    j = ey @ (p3 - p1)
    x = d / 2.0
    y = (i * i + j * j - 2 * i * x) / (2 * j)
    z2 = m.L2 ** 2 - x * x - y * y
    if z2 < 0:
        return None
    base = p1 + x * ex + y * ey
    s1, s2 = base + math.sqrt(z2) * ez, base - math.sqrt(z2) * ez
    if lower:
        return s1 if s1[2] < s2[2] else s2
    return s1 if s1[2] >= s2[2] else s2


@register
class AnalyticSolver(KinematicSolver):
    key = "analitico"
    name = "Analítico (cerrado)"
    description = "IK y FK en forma cerrada. Exacto y rápido; sirve de referencia."

    def fk(self, q, seed=None):
        def run():
            p = fk_closed(self.m, q)
            return SolveResult(p if p is not None else np.full(3, np.nan), p is not None, 0)
        return self._timed(run)

    def ik(self, p, seed=None):
        def run():
            q = ik_closed(self.m, p)
            return SolveResult(q if q is not None else np.full(3, np.nan), q is not None, 0)
        return self._timed(run)
