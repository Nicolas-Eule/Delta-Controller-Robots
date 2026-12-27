# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Modelo físico del servomotor Dynamixel MX-64 (12 V, reducción 200:1).

Se usa en las dos plantas del gemelo digital (modelo de Codourey y PyBullet)
para que la simulación tenga la física del motor y no un par ideal.

Motor de corriente continua visto a la salida del reductor (inductancia
despreciable, L/R ~ 0,1 ms frente a 1 ms de paso):

    u   = R i + k_e w              (malla eléctrica, u = tensión PWM media)
    tau = k_t i - b w - tau_c sgn(w)   (par útil a la salida, fricción del reductor)

Constantes deducidas de la hoja de datos (no son parámetros libres):
    R   = V / i_bloqueo            k_t = tau_bloqueo / i_bloqueo
    k_e = V / w_vacío
de ahí sale sola la recta par-velocidad tau_max(w) = tau_bloqueo (1 - w / w_vacío)
y un amortiguamiento eléctrico B_e = k_t k_e / R (fuerza contraelectromotriz).

Firmware (dos modos, como el MX-64 real):
  - posición: u = sat(K_v (q_obj - q), ±V), un P sobre la tensión. Su rigidez
    estática es K_s = K_v k_t / R [N m/rad]  (= «rigidez_servo_nm_rad»).
  - par (Protocolo 1.0, dir. 70/71): lazo de corriente de primer orden con
    constante tau_i, cuantizado a 4,5 mA y limitado por la tensión disponible.
"""
from __future__ import annotations

import numpy as np

CUR_RES_A = 4.5e-3          # resolución de corriente del MX-64 (Protocolo 1.0)


class MX64Motor:
    def __init__(self, m, n=3, ks=None, tension_v=None, tau_i=None):
        sim = m.raw.get("simulacion", {}) if getattr(m, "raw", None) else {}
        ctl = m.raw.get("control", {}) if getattr(m, "raw", None) else {}
        self.V = float(tension_v or sim.get("tension_v", 12.0))
        self.R = self.V / m.i_stall
        self.kt = m.tau_stall / m.i_stall
        self.ke = self.V / m.w_noload
        self.Ks = float(ks or ctl.get("rigidez_servo_nm_rad", 20.0))
        self.Kv = self.Ks * self.R / self.kt                   # V/rad
        self.tau_i = float(tau_i or sim.get("tau_corriente_ms", 3.0) * 1e-3)
        self.i_max = m.tau_lim / self.kt
        self.b, self.tau_c = m.b_visc, m.tau_coul
        self.mode = "position"
        self.i = np.zeros(n)
        self.u = np.zeros(n)

    @property
    def B_e(self):
        """Amortiguamiento eléctrico (contraelectromotriz) [N m s/rad]."""
        return self.kt * self.ke / self.R

    def reset(self):
        self.i[:] = 0.0

    def torque(self, cmd, q, w, h):
        """Par en el eje de salida tras un subpaso h. cmd = posición objetivo o par pedido."""
        V, R, ke = self.V, self.R, self.ke
        if self.mode == "position":
            u = np.clip(self.Kv * (np.asarray(cmd) - q), -V, V)
            i = (u - ke * w) / R                              # sin inductancia: corriente inmediata
        else:
            i_des = np.round(np.asarray(cmd) / self.kt / CUR_RES_A) * CUR_RES_A
            i_des = np.clip(i_des, -self.i_max, self.i_max)
            i_hi, i_lo = (V - ke * w) / R, (-V - ke * w) / R  # la tensión limita la corriente
            i_tgt = np.clip(i_des, i_lo, i_hi)
            i = self.i + (i_tgt - self.i) * min(1.0, h / self.tau_i)
            u = R * i + ke * w
        self.i = np.clip(i, -self.i_max * 1.2, self.i_max * 1.2)
        self.u = u
        return self.kt * self.i

    def friction(self, w):
        return self.b * w + self.tau_c * np.tanh(w / 0.02)
