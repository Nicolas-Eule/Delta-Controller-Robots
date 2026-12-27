# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Leyes de control para robots de n articulaciones.

Son las mismas cinco del Delta (delta_core/control), generalizadas: las
ganancias se fijan como frecuencia natural ω_n [rad/s] y se multiplican por la
matriz de inercia, de modo que sirven igual para un giro (N·m/rad) que para un
avance (N/m) y para robots de tamaños distintos.

    e = q_r − q ,   ė = q̇_r − q̇̂      (q̇̂: observador alfa-beta sobre el encoder)
"""
from __future__ import annotations

import time

import numpy as np

from ..control import AlphaBeta

DEFAULTS = dict(wn=45.0, zeta=1.0, ki=0.5, wn_pid=45.0, smc_lambda=45.0, smc_kd=45.0, smc_k=4.0, smc_phi=0.25,
                mpc_n=10, mpc_qp=3e4, mpc_qv=30.0, mpc_r=1e-3, filtro_hz=60.0)

GAIN_FIELDS = {
    "pid": [("wn_pid", "ω_n [rad/s]", 1, 200, 1), ("zeta", "ζ", 0.2, 3, 2), ("ki", "Integral [× ω_n/3]", 0, 3, 2)],
    "ff": [("wn_pid", "ω_n [rad/s]", 1, 200, 1), ("zeta", "ζ", 0.2, 3, 2)],
    "ctc": [("wn", "ω_n [rad/s]", 1, 200, 1), ("zeta", "ζ", 0.2, 3, 2)],
    "smc": [("smc_lambda", "λ [1/s]", 1, 200, 1), ("smc_kd", "K_D [1/s]", 0, 200, 1), ("smc_k", "K robusta [rad/s²]", 0, 100, 1),
            ("smc_phi", "φ capa límite [rad/s]", 0.01, 5, 2)],
    "mpc": [("mpc_n", "Horizonte N", 2, 40, 0), ("mpc_qp", "Q_p", 1, 1e7, 0), ("mpc_qv", "Q_v", 0, 1e5, 1), ("mpc_r", "R", 1e-6, 1, 6)],
}


class Law:
    key = name = theory = description = ""

    def __init__(self, robot, gains=None):
        self.r = robot
        self.g = dict(DEFAULTS, **{k: v for k, v in (gains or {}).items() if k in DEFAULTS})

    def reset(self, q, qd, qdd, dt):
        self.qr, self.qdr, self.qddr, self.dt = q, qd, qdd, dt
        self.obs = AlphaBeta(dt, self.g["filtro_hz"], q[0])
        self.N_ = len(q)
        # inercia constante por eje (la que ve un PID descentralizado): media a lo largo de la rutina
        idx = np.linspace(0, len(q) - 1, min(len(q), 40)).astype(int)
        M, _ = self.r.dynamics(q[idx], qd[idx])
        self.J0 = np.einsum("bii->bi", M).mean(0)
        self.ei = np.zeros(self.r.n)

    def step(self, k, q):
        t0 = time.perf_counter()
        _, v = self.obs.update(q)
        k = min(k, self.N_ - 1)
        tau = np.clip(self.law(k, q, v), -self.r.tau_max, self.r.tau_max)
        return tau, (time.perf_counter() - t0) * 1e6


class PID(Law):
    key, name = "pid", "PID descentralizado"
    description = "Un PID por eje con inercia constante, sin modelo del robot. Es la referencia clásica."
    theory = "τ_i = J₀ᵢ (ω_n² e_i + 2ζω_n ė_i + K_I ∫e_i dt)"

    def law(self, k, q, v):
        w, z = self.g["wn_pid"], self.g["zeta"]
        e, ed = self.qr[k] - q, self.qdr[k] - v
        self.ei += e * self.dt
        return self.J0 * (w * w * e + 2 * z * w * ed + self.g["ki"] * w ** 3 / 3 * self.ei)


class FeedForward(Law):
    key, name = "ff", "PD + prealimentación dinámica"
    description = "El modelo calcula por adelantado el par de la rutina; el PD corrige lo que falta."
    theory = "τ = M(q_r) q̈_r + h(q_r, q̇_r) + F(q̇_r) + J₀ (ω_n² e + 2ζω_n ė)"

    def reset(self, q, qd, qdd, dt):
        super().reset(q, qd, qdd, dt)
        self.tff = self.r.inverse(q, qd, qdd)                      # toda la rutina de una vez

    def law(self, k, q, v):
        w, z = self.g["wn_pid"], self.g["zeta"]
        return self.tff[k] + self.J0 * (w * w * (self.qr[k] - q) + 2 * z * w * (self.qdr[k] - v))


class ComputedTorque(Law):
    key, name = "ctc", "Par calculado"
    description = "Cancela la dinámica con el modelo y deja un error lineal y desacoplado."
    theory = "τ = M(q)(q̈_r + 2ζω_n ė + ω_n² e) + h(q, q̇) + F(q̇_r)   →   ë + 2ζω_n ė + ω_n² e = 0"

    def law(self, k, q, v):
        w, z = self.g["wn"], self.g["zeta"]
        M, h = self.r.dynamics(q, v)
        a = self.qddr[k] + 2 * z * w * (self.qdr[k] - v) + w * w * (self.qr[k] - q)
        return M @ a + h + self.r.friction(self.qdr[k])


class SlidingMode(Law):
    key, name = "smc", "Modos deslizantes"
    description = "Lleva el error a la superficie s = ė + λe; el término saturado absorbe errores del modelo."
    theory = "s = ė + λe ,   τ = M(q)(q̈_r + λė + K_D s + K sat(s/φ)) + h + F(q̇_r)"

    def law(self, k, q, v):
        g = self.g
        e, ed = self.qr[k] - q, self.qdr[k] - v
        s = ed + g["smc_lambda"] * e
        M, h = self.r.dynamics(q, v)
        a = self.qddr[k] + g["smc_lambda"] * ed + g["smc_kd"] * s + g["smc_k"] * np.clip(s / g["smc_phi"], -1, 1)
        return M @ a + h + self.r.friction(self.qdr[k])


class MPC(Law):
    key, name = "mpc", "MPC (control predictivo)"
    description = "Optimiza los próximos N pasos sobre el robot linealizado y respeta los límites de par."
    theory = ("min Σ Q_p(q_j−q_r)² + Q_v(q̇_j−q̇_r)² + R(v_j−q̈_r)²   s.a.  |M v + h| ≤ τ_máx\n"
              "τ = M(q) v₀* + h(q, q̇) + F(q̇_r)")

    def reset(self, q, qd, qdd, dt):
        super().reset(q, qd, qdd, dt)
        N = self.N = int(self.g["mpc_n"])
        j = np.arange(1, N + 1)
        lag = j[:, None] - 1 - np.arange(N)[None]
        Gp = np.where(lag >= 0, (lag + 0.5) * dt * dt, 0.0); Gv = np.where(lag >= 0, dt, 0.0)
        Qp, Qv, R = self.g["mpc_qp"], self.g["mpc_qv"], self.g["mpc_r"]
        self.jdt = j * dt
        self.H = Qp * Gp.T @ Gp + Qv * Gv.T @ Gv + R * np.eye(N)
        self.Hi = np.linalg.inv(self.H); self.L = 1 / np.linalg.eigvalsh(self.H).max()
        self.GpQ, self.GvQ, self.R_ = Gp.T * Qp, Gv.T * Qv, R

    def law(self, k, q, v):
        i = np.minimum(np.arange(k + 1, k + 1 + self.N), self.N_ - 1); i0 = np.minimum(np.arange(k, k + self.N), self.N_ - 1)
        M, h = self.r.dynamics(q, v)
        g = (self.GpQ @ (q + self.jdt[:, None] * v - self.qr[i]) + self.GvQ @ (v - self.qdr[i]) - self.R_ * self.qddr[i0])
        F = self.r.friction(self.qdr[k])
        md = np.diag(M); lo, hi = (-self.r.tau_max - h - F) / md, (self.r.tau_max - h - F) / md
        lo, hi = np.minimum(lo, hi), np.maximum(lo, hi)
        u = -self.Hi @ g
        if np.any(u < lo) or np.any(u > hi):                       # QP con cotas: gradiente proyectado
            u = np.clip(u, lo, hi)
            for _ in range(30):
                u = np.clip(u - self.L * (self.H @ u + g), lo, hi)
        return M @ u[0] + h + F


LAWS = {c.key: c for c in (PID, FeedForward, ComputedTorque, SlidingMode, MPC)}
ORDER = ["pid", "ff", "ctc", "smc", "mpc"]
