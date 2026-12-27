# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Aproximación de la cinemática con redes de base radial (RBF) ajustadas con
enjambre de partículas (PSO), y el híbrido RBF + Newton-Raphson.

Red:  y = W^T phi(x),  phi_j(x) = exp(-||x - c_j||^2 / (2 s^2))  (+ término lineal)
- Centros c_j: k-means sobre los datos de entrenamiento.
- PSO optimiza (log s, log lambda): ancho de las bases y regularización.
- Pesos W: mínimos cuadrados regularizados (cerrado) para cada partícula.
El costo de PSO es el RMSE sobre un conjunto de validación.
Los datos salen de la solución cerrada, así que la red aprende la cinemática
exacta del modelo y se guarda en caché (assets/rbf_*.npz).
"""
from __future__ import annotations

import hashlib
import os
import time

import numpy as np

from . import workspace
from .base import KinematicSolver, SolveResult, register
from .numeric import fk_newton, ik_newton, _wrap

CACHE_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "assets")


def kmeans(X, k, rng, iters=40):
    C = X[rng.choice(len(X), k, replace=False)].copy()
    for _ in range(iters):
        d = ((X[:, None, :] - C[None]) ** 2).sum(-1)
        lab = d.argmin(1)
        for j in range(k):
            pts = X[lab == j]
            if len(pts):
                C[j] = pts.mean(0)
    return C


class RBFNet:
    def __init__(self, centers, s, W, xm, xs, ym, ys):
        self.c, self.s, self.W = centers, s, W
        self.xm, self.xs, self.ym, self.ys = xm, xs, ym, ys

    @staticmethod
    def _phi(Xn, c, s):
        d2 = ((Xn[:, None, :] - c[None]) ** 2).sum(-1)
        return np.hstack([np.exp(-d2 / (2 * s * s)), Xn, np.ones((len(Xn), 1))])

    def __call__(self, x):
        x = np.atleast_2d(x)
        Xn = (x - self.xm) / self.xs
        y = self._phi(Xn, self.c, self.s) @ self.W
        y = y * self.ys + self.ym
        return y[0] if y.shape[0] == 1 else y

    @classmethod
    def train_pso(cls, X, Y, n_centers=100, particles=14, iters=25, seed=0, log=None):
        rng = np.random.default_rng(seed)
        xm, xs = X.mean(0), X.std(0) + 1e-12
        ym, ys = Y.mean(0), Y.std(0) + 1e-12
        Xn, Yn = (X - xm) / xs, (Y - ym) / ys
        n = len(X)
        idx = rng.permutation(n)
        tr, va = idx[: int(0.8 * n)], idx[int(0.8 * n):]
        C = kmeans(Xn[tr], n_centers, rng)

        def fit(theta):
            s, lam = np.exp(theta[0]), np.exp(theta[1])
            Ph = cls._phi(Xn[tr], C, s)
            W = np.linalg.solve(Ph.T @ Ph + lam * np.eye(Ph.shape[1]), Ph.T @ Yn[tr])
            err = cls._phi(Xn[va], C, s) @ W - Yn[va]
            return float(np.sqrt(np.mean((err * ys) ** 2))), W, s

        lo, hi = np.array([np.log(0.05), np.log(1e-12)]), np.array([np.log(3.0), np.log(1e-1)])
        pos = rng.uniform(lo, hi, (particles, 2))
        vel = np.zeros_like(pos)
        pbest, pcost = pos.copy(), np.array([fit(p)[0] for p in pos])
        g = pbest[pcost.argmin()].copy()
        w, c1, c2 = 0.72, 1.49, 1.49          # constantes de Clerc
        for it in range(iters):
            r1, r2 = rng.random(pos.shape), rng.random(pos.shape)
            vel = w * vel + c1 * r1 * (pbest - pos) + c2 * r2 * (g - pos)
            pos = np.clip(pos + vel, lo, hi)
            cost = np.array([fit(p)[0] for p in pos])
            better = cost < pcost
            pbest[better], pcost[better] = pos[better], cost[better]
            g = pbest[pcost.argmin()].copy()
            if log:
                log(f"PSO iter {it + 1}/{iters}: RMSE validación = {pcost.min() * 1e3:.3f} (mm o mrad)")
        rmse, W, s = fit(g)
        net = cls(C, s, W, xm, xs, ym, ys)
        net.val_rmse = rmse
        return net

    def save(self, path):
        np.savez(path, c=self.c, s=self.s, W=self.W, xm=self.xm, xs=self.xs, ym=self.ym, ys=self.ys,
                 rmse=getattr(self, "val_rmse", np.nan))

    @classmethod
    def load(cls, path):
        d = np.load(path)
        net = cls(d["c"], float(d["s"]), d["W"], d["xm"], d["xs"], d["ym"], d["ys"])
        net.val_rmse = float(d["rmse"])
        return net


def _model_hash(m):
    key = f"{m.R:.6f}{m.r:.6f}{m.L1:.6f}{m.L2:.6f}{m.phi.round(6)}{m.q_min:.4f}{m.q_max:.4f}{m.z_min}{m.z_max}{m.rotula_max:.4f}"
    return hashlib.md5(key.encode()).hexdigest()[:10]


_NETS: dict = {}


def get_nets(m, n_samples=3000, log=None):
    """Redes FK (q->p) e IK (p->q) entrenadas, desde caché si existen."""
    h = _model_hash(m)
    if h in _NETS:
        return _NETS[h]
    os.makedirs(CACHE_DIR, exist_ok=True)
    f_fk, f_ik = os.path.join(CACHE_DIR, f"rbf_fk_{h}.npz"), os.path.join(CACHE_DIR, f"rbf_ik_{h}.npz")
    if os.path.exists(f_fk) and os.path.exists(f_ik):
        nets = RBFNet.load(f_fk), RBFNet.load(f_ik)
    else:
        t0 = time.time()
        P, Q = workspace.sample(m, n_samples, np.random.default_rng(1))
        if log:
            log(f"Entrenando PSO-RBF con {len(P)} poses del espacio de trabajo...")
        fk = RBFNet.train_pso(Q, P, log=log)
        ik = RBFNet.train_pso(P, Q, log=log, seed=1)
        try:
            fk.save(f_fk); ik.save(f_ik)
        except OSError:
            pass   # carpeta de solo lectura: se usa en memoria
        nets = fk, ik
        if log:
            log(f"PSO-RBF listo en {time.time() - t0:.1f} s")
    _NETS[h] = nets
    return nets


@register
class PSORBFSolver(KinematicSolver):
    key = "pso_rbf"
    name = "PSO-RBF"
    description = "Red RBF ajustada con PSO: tiempo constante y sin semilla, pero con error residual."

    def __init__(self, model):
        super().__init__(model)
        self.fk_net, self.ik_net = get_nets(model)

    def fk(self, q, seed=None):
        return self._timed(lambda: SolveResult(np.asarray(self.fk_net(np.asarray(q))), True, 0))

    def ik(self, p, seed=None):
        return self._timed(lambda: SolveResult(np.asarray(self.ik_net(np.asarray(p))), True, 0))


@register
class HybridRBFNewtonSolver(KinematicSolver):
    key = "rbf_nr"
    name = "Híbrido RBF + NR"
    description = "La red RBF da la semilla y Newton-Raphson refina: robusto en arranque en frío y exacto."
    iterative = True

    def __init__(self, model):
        super().__init__(model)
        self.fk_net, self.ik_net = get_nets(model)

    def fk(self, q, seed=None):
        def run():
            p0 = np.asarray(self.fk_net(np.asarray(q)))
            p, k, ok = fk_newton(self.m, q, p0)
            return SolveResult(p, ok, k)
        return self._timed(run)

    def ik(self, p, seed=None):
        def run():
            q0 = np.asarray(self.ik_net(np.asarray(p)))
            q, k, ok = ik_newton(self.m, p, q0)
            return SolveResult(_wrap(q), ok, k)
        return self._timed(run)
