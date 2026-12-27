# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Métodos iterativos sobre las ecuaciones de cierre F(p, q) = 0.

- Newton-Raphson: paso completo  dx = -J^-1 F.
- Levenberg-Marquardt: paso amortiguado (J^T J + lambda diag) dx = -J^T F,
  más robusto cerca de singularidades o con semillas lejanas.
En la IK el jacobiano dF/dq es diagonal: cada brazo se resuelve por separado.
"""
from __future__ import annotations

import numpy as np

from . import geometry as geo
from .base import KinematicSolver, SolveResult, register

TOL = 1e-12      # sobre F [m^2] ~ error de posición < 1e-6 m
TOL_IK = 1e-12


def _default_p(m):
    return np.array([0.0, 0.0, -(m.L1 * np.sin(m.theta_cad) + np.sqrt(
        m.L2 ** 2 - (m.R - m.r + m.L1 * np.cos(m.theta_cad)) ** 2))])


def fk_newton(m, q, p0, itmax=40):
    p = np.array(p0, dtype=float)
    for k in range(itmax):
        F = geo.residual(m, p, q)
        if np.max(np.abs(F)) < TOL:
            return p, k, True
        try:
            p = p - np.linalg.solve(geo.A_matrix(m, p, q), F)
        except np.linalg.LinAlgError:
            return p, k, False
        if not np.all(np.isfinite(p)):
            return p, k, False
    return p, itmax, bool(np.max(np.abs(geo.residual(m, p, q))) < TOL)


def fk_lm(m, q, p0, itmax=100, lam=1e-3):
    p = np.array(p0, dtype=float)
    F = geo.residual(m, p, q)
    cost = F @ F
    for k in range(itmax):
        if np.max(np.abs(F)) < TOL:
            return p, k, True
        J = geo.A_matrix(m, p, q)
        H, g = J.T @ J, J.T @ F
        D = np.diag(np.diag(H)) + 1e-12 * np.eye(3)
        while True:
            dp = -np.linalg.solve(H + lam * D, g)
            pn = p + dp
            Fn = geo.residual(m, pn, q)
            cn = Fn @ Fn
            if cn < cost:
                p, F, cost, lam = pn, Fn, cn, max(lam / 10, 1e-12)
                break
            lam *= 10
            if lam > 1e12:
                return p, k, False
    return p, itmax, bool(np.max(np.abs(F)) < TOL)


def ik_newton(m, p, q0, itmax=40):
    q = np.array(q0, dtype=float)
    for k in range(itmax):
        F = geo.residual(m, p, q)
        if np.max(np.abs(F)) < TOL_IK:
            return q, k, True
        b = geo.B_diag(m, p, q)
        if np.any(np.abs(b) < 1e-14):
            return q, k, False
        q = q - F / b
    return q, itmax, bool(np.max(np.abs(geo.residual(m, p, q))) < TOL_IK)


def ik_lm(m, p, q0, itmax=100, lam=1e-3):
    q = np.array(q0, dtype=float)
    F = geo.residual(m, p, q)
    for k in range(itmax):
        if np.max(np.abs(F)) < TOL_IK:
            return q, k, True
        b = geo.B_diag(m, p, q)
        lam_i = np.full(3, lam)
        qn = q.copy()
        for i in range(3):          # LM escalar por brazo
            while True:
                h = b[i] * b[i]
                step = -b[i] * F[i] / (h + lam_i[i] * h + 1e-30)
                trial = q.copy(); trial[i] += step
                fi = geo.residual(m, p, trial)[i]
                if fi * fi < F[i] * F[i] or abs(F[i]) < TOL_IK:
                    qn[i] = q[i] + step
                    break
                lam_i[i] *= 10
                if lam_i[i] > 1e12:
                    return q, k, False
        q = qn
        F = geo.residual(m, p, q)
        lam = max(lam / 10, 1e-12)
    return q, itmax, bool(np.max(np.abs(F)) < TOL_IK)


def _wrap(q):
    return np.arctan2(np.sin(q), np.cos(q))


@register
class NewtonRaphsonSolver(KinematicSolver):
    key = "nr"
    name = "Newton-Raphson"
    description = "Convergencia cuadrática con buena semilla; puede saltar de rama con semilla lejana."
    iterative = True

    def fk(self, q, seed=None):
        p0 = _default_p(self.m) if seed is None else seed
        def run():
            p, k, ok = fk_newton(self.m, q, p0)
            return SolveResult(p, ok, k)
        return self._timed(run)

    def ik(self, p, seed=None):
        q0 = self.m.home_q if seed is None else seed
        def run():
            q, k, ok = ik_newton(self.m, p, q0)
            q = _wrap(q)
            return SolveResult(q, ok, k)
        return self._timed(run)


@register
class LevenbergMarquardtSolver(KinematicSolver):
    key = "lm"
    name = "Levenberg-Marquardt"
    description = "Newton amortiguado: más robusto cerca de singularidades, algo más lento."
    iterative = True

    def fk(self, q, seed=None):
        p0 = _default_p(self.m) if seed is None else seed
        def run():
            p, k, ok = fk_lm(self.m, q, p0)
            return SolveResult(p, ok, k)
        return self._timed(run)

    def ik(self, p, seed=None):
        q0 = self.m.home_q if seed is None else seed
        def run():
            q, k, ok = ik_lm(self.m, p, q0)
            return SolveResult(_wrap(q), ok, k)
        return self._timed(run)
