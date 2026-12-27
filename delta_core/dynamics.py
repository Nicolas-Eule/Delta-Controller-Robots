# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Modelo dinámico simplificado del Delta (método de masas concentradas,
Codourey) y planta de simulación con los servos MX-64.

    tau = M(q) q_dd + C(q, q_d) q_d + G(q)
    M  = I_b I3 + m_p J^T J
    C q_d = m_p J^T J_dot q_d
    G  = -(m_brazo L1/2 + m_codo_eq L1) g cos(q) + m_p g J^T e_z

con I_b = J_m + m_brazo L1^2/3 + m_codo_eq L1^2,
m_codo_eq = m_codo + frac * m_antebrazo y
m_p = m_plataforma + carga + 3 (1 - frac) m_antebrazo.
"""
from __future__ import annotations

import math

import numpy as np

from .kinematics import geometry as geo
from .kinematics.analytic import fk_closed
from .model import G, DeltaModel


class DeltaDynamics:
    def __init__(self, m: DeltaModel, payload: float = 0.0):
        self.m = m
        self.set_payload(payload)

    def set_payload(self, payload: float):
        m = self.m
        self.payload = payload
        self.m_codo_eq = m.m_codo + m.frac_codo * m.m_antebrazo
        self.m_p = m.m_plataforma + payload + 3 * (1 - m.frac_codo) * m.m_antebrazo
        self.I_b = m.J_m + m.m_brazo * m.L1 ** 2 / 3 + self.m_codo_eq * m.L1 ** 2
        self.g_arm = (m.m_brazo * m.L1 / 2 + self.m_codo_eq * m.L1) * G

    def terms(self, q, qd, p=None):
        """Devuelve M, h = C q_d + G y el jacobiano J."""
        q = np.asarray(q, float); qd = np.asarray(qd, float)
        if p is None:
            p = fk_closed(self.m, q)
        J = geo.jacobian(self.m, p, q)
        eps = 1e-6
        q2 = q + eps * qd
        p2 = fk_closed(self.m, q2)
        Jd = (geo.jacobian(self.m, p2, q2) - J) / eps if p2 is not None else np.zeros((3, 3))
        M = self.I_b * np.eye(3) + self.m_p * J.T @ J
        h = self.m_p * J.T @ (Jd @ qd) - self.g_arm * np.cos(q) + self.m_p * G * J.T @ np.array([0, 0, 1.0])
        return M, h, J

    def inverse(self, q, qd, qdd, p=None):
        M, h, _ = self.terms(q, qd, p)
        return M @ np.asarray(qdd) + h

    def friction(self, qd):
        """Fricción del reductor (viscosa + Coulomb suavizada) con los parámetros nominales."""
        qd = np.asarray(qd, float)
        return self.m.b_visc * qd + self.m.tau_coul * np.tanh(qd / 0.02)


class ServoPlant:
    """Planta 'real' para simulación: dinámica de Codourey + motores MX-64
    (modelo eléctrico y firmware, delta_core/motor.py) + fricción del reductor
    + retardo de comunicación + cuantización del encoder (4096 ppr) y de la
    velocidad (0,114 rpm, Protocolo 1.0) con ruido. Puede tener parámetros
    distintos al modelo nominal del controlador (discrepancia de modelo)."""

    POS_RES = 2 * math.pi / 4096
    VEL_RES = 0.114 * 2 * math.pi / 60

    def __init__(self, m: DeltaModel, payload=0.0, inertia_scale=1.10, friction_scale=1.30,
                 q0=None, rng=None):
        from .motor import MX64Motor
        self.m = m
        self.true = m.copy(J_m=m.J_m * inertia_scale, b_visc=m.b_visc * friction_scale,
                           tau_coul=m.tau_coul * friction_scale,
                           m_brazo=m.m_brazo * inertia_scale, m_antebrazo=m.m_antebrazo * inertia_scale)
        self.dyn = DeltaDynamics(self.true, payload)
        self.q = np.array(m.home_q if q0 is None else q0, float)
        self.qd = np.zeros(3)
        self.tau_applied = np.zeros(3)
        self.rng = rng or np.random.default_rng(0)
        sim = m.raw.get("simulacion", {})
        self.motor = MX64Motor(self.true)
        self.delay_s = float(sim.get("retardo_ms", 2.0)) * 1e-3
        self.vel_noise = float(sim.get("ruido_vel_rad_s", 0.03))
        self._queue = []
        self.goal = np.zeros(3)

    def set_payload(self, payload):
        self.dyn.set_payload(payload)

    @property
    def mode(self):
        return self.motor.mode

    @mode.setter
    def mode(self, v):
        self.motor.mode = "position" if v == "position" else "current"

    def available_torque(self, tau, w):
        m = self.true
        lim = np.minimum(m.tau_stall * np.clip(1 - np.abs(w) / m.w_noload, 0, 1), m.tau_lim)
        same = np.sign(tau) == np.sign(w)
        lim = np.where(same, lim, m.tau_lim)
        return np.clip(tau, -lim, lim)

    def _delayed(self, cmd, h):
        """Retardo de transporte (USB + bus): el motor ve la orden delay_s después."""
        n = int(round(self.delay_s / h))
        if n <= 0:
            return cmd
        if not self._queue:
            self._queue = [cmd.copy()] * n
        self._queue.append(cmd.copy())
        return self._queue.pop(0)

    def accelerations(self, tau):
        fr = self.motor.friction(self.qd)
        M, hh, _ = self.dyn.terms(self.q, self.qd)
        return np.linalg.solve(M, tau - hh - fr)

    def step(self, cmd, dt, substeps):
        h = dt / substeps
        cmd = np.asarray(cmd, float)
        for _ in range(substeps):
            c = self._delayed(cmd, h)
            tau = self.motor.torque(c, self.q, self.qd, h)
            qdd = self.accelerations(tau)
            self.qd = self.qd + h * qdd
            self.q = self.q + h * self.qd
            self.q = np.clip(self.q, self.m.q_min - 0.2, self.m.q_max + 0.2)
            self.tau_applied = tau
        return self.measure()

    def measure(self):
        qm = np.round(self.q / self.POS_RES) * self.POS_RES
        v = self.qd + self.rng.normal(0, self.vel_noise, 3) if self.vel_noise > 0 else self.qd
        vm = np.round(v / self.VEL_RES) * self.VEL_RES
        return qm, vm
