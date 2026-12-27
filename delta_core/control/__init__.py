# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Leyes de control articulares (complementos intercambiables).

Arquitectura en cascada (v3.5)
------------------------------
Cada ley de control calcula el PAR que quiere en cada articulación,

    tau_des = tau_ff (modelo dinámico)  +  tau_fb (realimentación de la ley)

y luego ese par se entrega al motor por una de dos «vías»:

  via = "posicion" (por defecto, la que funciona en el robot real)
      El lazo interno del MX-64 es un P sobre la tensión con rigidez K_s
      [N m/rad]. Para que el servo produzca tau_des se le manda

          q_cmd = q_med + (tau_des + B_e qd_ref) / K_s

      (B_e qd_ref compensa la fuerza contraelectromotriz con la velocidad de
      referencia, sin ruido). El servo actúa entonces como ACTUADOR DE PAR
      rápido y la dinámica del lazo cerrado la decide la ley externa.

  via = "par" (experimental)
      tau_des se manda como corriente (Protocolo 1.0, dir. 70/71). En el
      MX-64 este modo es tosco: lazo de corriente lento, 4,5 mA de resolución
      y fricción del reductor 200:1 sin compensar, por eso vibra.

La velocidad que usan las leyes NO es la «present speed» del servo (ruidosa
y cuantizada a 0,114 rpm), sino la de un observador alfa-beta sobre la
posición del encoder.

Todas devuelven (modo, comando) y dejan en self.info el desglose del par
(ff, fb, superficie s del modo deslizante...) para graficar la teoría.
"""
from __future__ import annotations

import math
import time

import numpy as np

from ..dynamics import DeltaDynamics

VIAS = {"posicion": "Par a través del lazo de posición del servo (cascada)",
        "par": "Par directo por corriente (experimental)"}

DEFAULTS = dict(
    via="posicion", rigidez_servo_nm_rad=20.0, filtro_vel_hz=12.0,
    ff_kp_extra=0.0,
    ctc_wn=30.0, ctc_zeta=1.0, ctc_ki=0.0,
    smc_lambda=25.0, smc_kd=0.2, smc_k=0.3, smc_phi=0.4,
    mpc_n=12, mpc_qp=1e4, mpc_qv=40.0, mpc_r=1e-3,
)


def gains_from(model, overrides=None):
    g = dict(DEFAULTS)
    raw = getattr(model, "raw", None) or {}
    for src in (raw.get("control", {}), overrides or {}):
        for k, v in src.items():
            if k in g and v is not None:
                g[k] = str(v) if isinstance(DEFAULTS[k], str) else type(DEFAULTS[k])(v)
    return g


class AlphaBeta:
    """Observador alfa-beta (Kalman de estado estacionario de un doble
    integrador): estima posición y velocidad a partir de la posición medida.
    Polos continuos dobles en -w_f  =>  alfa ~ 2 w_f dt,  beta ~ (w_f dt)^2."""

    def __init__(self, dt, f_hz, q0):
        wt = 2 * math.pi * f_hz * dt
        self.a = min(0.95, 2 * wt); self.b = min(0.9, wt * wt)
        self.dt = dt
        self.x = np.array(q0, float); self.v = np.zeros_like(self.x)

    def update(self, q):
        xp = self.x + self.dt * self.v
        r = np.asarray(q, float) - xp
        self.x = xp + self.a * r
        self.v = self.v + self.b / self.dt * r
        return self.x, self.v


class Controller:
    key = "base"
    name = "Base"
    description = ""
    theory = ""                 # ecuación en texto (se muestra en la app)

    def __init__(self, model, payload_estimate=0.0, gains=None):
        self.m = model
        self.dyn = DeltaDynamics(model, payload_estimate)
        self.g = gains_from(model, gains)
        self.via = self.g["via"] if self.g["via"] in VIAS else "posicion"
        self.mode = "current" if self.via == "par" else "position"
        self.Ks = float(self.g["rigidez_servo_nm_rad"])
        from ..motor import MX64Motor
        self.B_e = MX64Motor(model).B_e
        self.info = {}

    def reset(self, q_ref, qd_ref, qdd_ref, dt):
        self.qr, self.qdr, self.qddr, self.dt = q_ref, qd_ref, qdd_ref, dt
        self.n = len(q_ref)
        self.obs = AlphaBeta(dt, self.g["filtro_vel_hz"], q_ref[0])
        self.ei = np.zeros(3)

    def ref(self, k):
        k = min(k, self.n - 1)
        return self.qr[k], self.qdr[k], self.qddr[k]

    def law(self, k, q, qd):  # pragma: no cover - interfaz
        """Devuelve (tau_ff, tau_fb) en N m."""
        raise NotImplementedError

    def step(self, k, q, qd_raw):
        _, qd = self.obs.update(q)
        ff, fb = self.law(k, q, qd)
        tau = ff + fb
        self.info.update(tau_ff=ff, tau_fb=fb, tau_des=tau, qd_hat=qd)
        return self.deliver(k, q, tau)

    def deliver(self, k, q, tau):
        tau = np.clip(tau, -self.m.tau_lim, self.m.tau_lim)
        if self.via == "par":
            self.info["cmd"] = tau
            return "current", tau
        _, qdr, _ = self.ref(k)
        q_cmd = q + (tau + self.B_e * qdr) / self.Ks
        self.info["cmd"] = q_cmd
        return "position", q_cmd

    def timed_step(self, k, q, qd):
        t0 = time.perf_counter()
        out = self.step(k, q, qd)
        return out, (time.perf_counter() - t0) * 1e6

    def poles(self):
        """Polos del error en lazo cerrado (ideal, modelo exacto)."""
        return []


class ServoPID(Controller):
    key = "pid"
    name = "PID (lazo del servo)"
    description = ("Referencia: manda la posición objetivo al PID interno del MX-64. Sin modelo; "
                   "el error crece con la velocidad y la gravedad.")
    theory = "q_cmd = q_ref   →   τ = K_s (q_ref − q) − B_e q̇   (P del firmware)"

    def __init__(self, model, payload_estimate=0.0, gains=None):
        super().__init__(model, payload_estimate, gains)
        self.mode, self.via = "position", "posicion"

    def step(self, k, q, qd):
        qr, _, _ = self.ref(k)
        _, v = self.obs.update(q)
        e = qr - q
        self.info.update(tau_ff=np.zeros(3), tau_fb=self.Ks * e, tau_des=self.Ks * e, qd_hat=v, cmd=qr)
        return "position", qr

    def poles(self):
        I = self.dyn.I_b + self.dyn.m_p * 0.5
        return list(np.roots([I, self.B_e, self.Ks]))


class Feedforward(Controller):
    key = "ff"
    name = "PID + prealimentación dinámica"
    description = ("El P del servo corrige; el modelo dinámico (inercia, Coriolis y gravedad) "
                   "aporta por adelantado el par que la trayectoria necesita.")
    theory = ("τ_ff = M(q_r) q̈_r + C(q_r, q̇_r) q̇_r + G(q_r)\n"
              "q_cmd = q_r + (τ_ff + B_e q̇_r) / K_s   →   el servo solo corrige el error del modelo")

    def law(self, k, q, qd):
        qr, qdr, qddr = self.ref(k)
        ff = self.dyn.inverse(qr, qdr, qddr) + self.dyn.friction(qdr)
        fb = self.Ks * (qr - q) * (1 + self.g["ff_kp_extra"])
        return ff, fb


class ComputedTorque(Controller):
    key = "ctc"
    name = "Par calculado"
    description = ("Linealiza por realimentación con el modelo dinámico y fija la dinámica del "
                   "error con un PD: ë + 2ζω_n ė + ω_n² e = 0.")
    theory = ("τ = M(q) [q̈_r + K_d ė + K_p e (+ K_i ∫e)] + C(q,q̇) q̇ + G(q)\n"
              "K_p = ω_n²,  K_d = 2 ζ ω_n   →   ë + K_d ė + K_p e = 0")

    def __init__(self, model, payload_estimate=0.0, gains=None):
        super().__init__(model, payload_estimate, gains)
        wn, z = self.g["ctc_wn"], self.g["ctc_zeta"]
        self.kp, self.kd, self.ki = wn ** 2, 2 * z * wn, self.g["ctc_ki"]

    def law(self, k, q, qd):
        qr, qdr, qddr = self.ref(k)
        e, ed = qr - q, qdr - qd
        self.ei = np.clip(self.ei + e * self.dt, -0.05, 0.05)
        M, h, _ = self.dyn.terms(q, qd)
        ff = M @ qddr + h + self.dyn.friction(qdr)
        fb = M @ (self.kd * ed + self.kp * e + self.ki * self.ei)
        return ff, fb

    def poles(self):
        return list(np.roots([1, self.kd, self.kp]))


class SlidingMode(Controller):
    key = "smc"
    name = "Modos deslizantes"
    description = ("Lleva el error a la superficie s = ė + λe y lo mantiene ahí con un término "
                   "robusto; la capa límite φ evita el castañeteo (chattering).")
    theory = ("s = ė + λ e\n"
              "τ = M(q)(q̈_r + λ ė) + C q̇ + G + K_D s + K sat(s/φ)\n"
              "V = ½ sᵀ M s  →  V̇ ≤ −K_D |s|² − K |s|  (fuera de la capa)")

    def __init__(self, model, payload_estimate=0.0, gains=None):
        super().__init__(model, payload_estimate, gains)
        self.lam, self.kd, self.K, self.phi = (self.g["smc_lambda"], self.g["smc_kd"],
                                              self.g["smc_k"], self.g["smc_phi"])

    def law(self, k, q, qd):
        qr, qdr, qddr = self.ref(k)
        e, ed = qr - q, qdr - qd
        s = ed + self.lam * e
        M, h, _ = self.dyn.terms(q, qd)
        ff = M @ qddr + h + self.dyn.friction(qdr)
        fb = M @ (self.lam * ed) + self.kd * s + self.K * np.clip(s / self.phi, -1, 1)
        self.info["s"] = s
        return ff, fb

    def poles(self):
        return [-self.lam]


class MPC(Controller):
    """MPC lineal sobre el robot linealizado por realimentación.

    Con tau = M(q) v + h(q, qd) cada articulación se comporta como un doble
    integrador q_dd = v. En cada ciclo se resuelve, por articulación, el QP

        min  sum_{j=1..N} Qp (q_j - qr_j)^2 + Qv (qd_j - qdr_j)^2 + R (v_j - qddr_j)^2
        s.a. v_min <= v_j <= v_max   (límites de par convertidos a aceleración)

    con previsión de la referencia N pasos adelante. El QP con cotas se
    resuelve por gradiente proyectado con arranque en caliente (sin
    dependencias externas, apto para la Raspberry Pi).
    """
    key = "mpc"
    name = "MPC (control predictivo)"
    description = ("Optimiza los próximos N pasos con la referencia futura y respeta los límites "
                   "de par del MX-64. El mejor cerca de saturación; más cómputo.")
    theory = ("x = [q, q̇],  x_{j+1} = A x_j + B v_j   (doble integrador tras linealizar)\n"
              "min Σ Qp(q_j−q_r)² + Qv(q̇_j−q̇_r)² + R(v_j−q̈_r)²   s.a.  τ_min ≤ M v + h ≤ τ_max\n"
              "τ = M(q) v₀* + C q̇ + G   (horizonte retrocedente)")

    def __init__(self, model, payload_estimate=0.0, gains=None):
        super().__init__(model, payload_estimate, gains)
        self.N, self.Qp, self.Qv, self.R = (int(self.g["mpc_n"]), self.g["mpc_qp"],
                                            self.g["mpc_qv"], self.g["mpc_r"])
        self.iters = 40

    def reset(self, q_ref, qd_ref, qdd_ref, dt):
        super().reset(q_ref, qd_ref, qdd_ref, dt)
        N = self.N
        A = np.array([[1, dt], [0, 1]]); B = np.array([[0.5 * dt * dt], [dt]])
        self.Phi = np.zeros((2 * N, 2)); self.Gam = np.zeros((2 * N, N))
        Ap = np.eye(2)
        for j in range(N):
            Ap = A @ Ap
            self.Phi[2 * j:2 * j + 2] = Ap
            for i in range(j + 1):
                self.Gam[2 * j:2 * j + 2, i:i + 1] = np.linalg.matrix_power(A, j - i) @ B
        Qd = np.tile([self.Qp, self.Qv], N)
        self.Qd = Qd
        self.H = self.Gam.T @ (Qd[:, None] * self.Gam) + self.R * np.eye(N)
        self.step_size = 1.0 / np.linalg.eigvalsh(self.H).max()
        self.Hinv = np.linalg.inv(self.H)
        self.v_prev = np.zeros((3, N))
        # ganancia equivalente del primer paso sin cotas: v0 = -K_eq [e_q, e_qd]
        self.K_eq = (self.Hinv @ self.Gam.T @ (Qd[:, None] * self.Phi))[0]

    def law(self, k, q, qd):
        N = self.N
        idx = np.minimum(np.arange(k + 1, k + 1 + N), self.n - 1)
        M, h, _ = self.dyn.terms(q, qd)
        md = np.diag(M)
        tau_max = self.m.tau_lim * 0.95
        v_hi = (tau_max - h) / md
        v_lo = (-tau_max - h) / md
        v0 = np.empty(3)
        for i in range(3):
            xr = np.empty(2 * N); xr[0::2] = self.qr[idx, i]; xr[1::2] = self.qdr[idx, i]
            ar = self.qddr[np.minimum(np.arange(k, k + N), self.n - 1), i]
            x0 = np.array([q[i], qd[i]])
            g = self.Gam.T @ (self.Qd * (self.Phi @ x0 - xr)) - self.R * ar
            lo, hi = min(v_lo[i], v_hi[i]), max(v_lo[i], v_hi[i])
            v = np.clip(-self.Hinv @ g, lo, hi)
            if np.any(v <= lo + 1e-9) or np.any(v >= hi - 1e-9):
                vw = np.clip(np.r_[self.v_prev[i, 1:], self.v_prev[i, -1]], lo, hi)
                v = v if (0.5 * v @ self.H @ v + g @ v) <= (0.5 * vw @ self.H @ vw + g @ vw) else vw
                for _ in range(self.iters):
                    v = np.clip(v - self.step_size * (self.H @ v + g), lo, hi)
            self.v_prev[i] = v
            v0[i] = v[0]
        _, qdr, qddr = self.ref(k)
        ff = M @ qddr + h + self.dyn.friction(qdr)
        return ff, M @ (v0 - qddr)

    def poles(self):
        if not hasattr(self, "K_eq"):
            return []
        kp, kd = self.K_eq
        return list(np.roots([1, kd, kp]))


CONTROLLERS = {c.key: c for c in (ServoPID, Feedforward, ComputedTorque, SlidingMode, MPC)}
ORDER = ["pid", "ff", "ctc", "smc", "mpc"]


def make_controller(key, model, payload_estimate=0.0, gains=None):
    return CONTROLLERS[key](model, payload_estimate, gains)
