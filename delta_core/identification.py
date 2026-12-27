# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Identificación por mínimos cuadrados (método numérico) de:

1) La rigidez del lazo interno del servo (para la vía «posicion» del control):
       tau_med = K_s (q_cmd - q) - B q_dot + c_i
   con tau_med = k_t * corriente medida (dir. 68 del MX-64). Sirve cualquier
   rutina ejecutada en modo posición (PID o cualquier ley en cascada).

2) Los parámetros dinámicos del Delta. El modelo de Codourey es LINEAL en
       theta = [I_b, m_p, g_brazo, b, tau_c]
   porque
       tau_i = I_b q_dd_i
             + m_p [J^T J q_dd + J^T J_dot q_dot + g J^T e_z]_i
             - g_brazo cos(q_i)
             + b q_dot_i + tau_c sgn(q_dot_i)
   => tau = Y(q, q_dot, q_dd) theta, y theta = argmin ||Y theta - tau||^2
   (ecuaciones normales resueltas con QR / lstsq). Se informa el número de
   condición de Y (excitación de la trayectoria) y el intervalo de confianza
   de cada parámetro.

Las derivadas se obtienen con un filtro de Savitzky-Golay (ajuste polinómico
local por mínimos cuadrados), implementado con numpy para que corra en la Pi.
"""
from __future__ import annotations

import numpy as np

from .dynamics import DeltaDynamics
from .kinematics import geometry as geo
from .kinematics.analytic import fk_closed
from .model import G

PARAMS = [("I_b", "Inercia equivalente por brazo (rotor + brazo + codo)", "kg·m²"),
          ("m_p", "Masa equivalente en la plataforma (incluye carga)", "kg"),
          ("g_brazo", "Momento de gravedad del brazo (m_b L1/2 + m_codo L1) g", "N·m"),
          ("b", "Fricción viscosa del reductor", "N·m·s/rad"),
          ("tau_c", "Fricción de Coulomb del reductor", "N·m")]


def savgol_coeffs(window=15, order=3, deriv=0, dt=1.0):
    half = window // 2
    x = np.arange(-half, half + 1, dtype=float)
    A = np.vander(x, order + 1, increasing=True)
    pinv = np.linalg.pinv(A)
    fact = np.prod(np.arange(1, deriv + 1)) if deriv > 0 else 1.0
    return pinv[deriv] * fact / dt ** deriv


def savgol(y, window=15, order=3, deriv=0, dt=1.0):
    """Filtro de Savitzky-Golay por columnas (bordes por reflexión)."""
    y = np.asarray(y, float)
    c = savgol_coeffs(window, order, deriv, dt)[::-1]
    half = window // 2
    pad = np.concatenate([y[half:0:-1], y, y[-2:-half - 2:-1]], axis=0)
    out = np.empty_like(y)
    for j in range(y.shape[1]):
        out[:, j] = np.convolve(pad[:, j], c, mode="valid")
    return out


def derivatives(q, dt, window=15):
    window = max(5, min(window, (len(q) // 2) * 2 - 1))
    return (savgol(q, window, 3, 0, dt), savgol(q, window, 3, 1, dt), savgol(q, window, 3, 2, dt))


def _lstsq(Y, y):
    th, *_ = np.linalg.lstsq(Y, y, rcond=None)
    r = y - Y @ th
    dof = max(1, len(y) - Y.shape[1])
    s2 = float(r @ r) / dof
    try:
        cov = s2 * np.linalg.inv(Y.T @ Y)
        sd = np.sqrt(np.maximum(np.diag(cov), 0))
    except np.linalg.LinAlgError:
        sd = np.full(Y.shape[1], np.nan)
    ss = float(((y - y.mean()) ** 2).sum()) or 1.0
    return th, sd, 1 - float(r @ r) / ss, float(np.sqrt(np.mean(r ** 2))), np.linalg.cond(Y)


def fit_servo_stiffness(log, skip=20):
    """K_s y B por mínimos cuadrados con lo registrado en modo posición."""
    t = np.asarray(log["t"], float)
    _, qd_all, _ = derivatives(np.asarray(log["q"], float), float(t[1] - t[0]))
    q, cmd, tau = (np.asarray(log[k], float)[skip:] for k in ("q", "cmd", "tau"))
    qd = qd_all[skip:]
    n = len(q)
    if n < 30:
        raise ValueError("Hacen falta al menos 30 muestras")
    e = cmd - q
    ok = np.abs(tau) < 0.9 * np.max(np.abs(tau)) + 1e-9          # fuera de saturación
    rows, ys = [], []
    for i in range(3):
        Yi = np.zeros((n, 5)); Yi[:, 0] = e[:, i]; Yi[:, 1] = -qd[:, i]; Yi[:, 2 + i] = 1.0
        rows.append(Yi[ok[:, i]]); ys.append(tau[ok[:, i], i])
    Y = np.vstack(rows); y = np.concatenate(ys)
    th, sd, r2, rms, cond = _lstsq(Y, y)
    return dict(K_s=float(th[0]), B=float(th[1]), sd_K_s=float(sd[0]), sd_B=float(sd[1]),
                r2=r2, rms=rms, cond=float(cond), n=int(len(y)))


def regressor(m, q, qd, qdd):
    """Matriz Y (3x5) del modelo de Codourey en una muestra."""
    p = fk_closed(m, q)
    if p is None:
        return None
    J = geo.jacobian(m, p, q)
    eps = 1e-6
    q2 = q + eps * qd
    p2 = fk_closed(m, q2)
    Jd = (geo.jacobian(m, p2, q2) - J) / eps if p2 is not None else np.zeros((3, 3))
    Y = np.zeros((3, 5))
    Y[:, 0] = qdd
    Y[:, 1] = J.T @ (J @ qdd) + J.T @ (Jd @ qd) + G * J.T @ np.array([0, 0, 1.0])
    Y[:, 2] = -np.cos(q)
    Y[:, 3] = qd
    Y[:, 4] = np.tanh(qd / 0.02)
    return Y


def fit_dynamics(m, log, skip=20, every=2):
    """theta = [I_b, m_p, g_brazo, b, tau_c] por mínimos cuadrados con (q, tau) medidos."""
    t = np.asarray(log["t"], float)
    dt = float(t[1] - t[0])
    q = np.asarray(log["q"], float)
    tau = np.asarray(log["tau"], float)
    qf, qd, qdd = derivatives(q, dt)
    tauf = savgol(tau, 9, 2, 0, dt)
    rows, ys = [], []
    for k in range(skip, len(q) - skip, every):
        Y = regressor(m, qf[k], qd[k], qdd[k])
        if Y is not None:
            rows.append(Y); ys.append(tauf[k])
    if len(rows) < 20:
        raise ValueError("Muy pocas muestras válidas para identificar")
    Y = np.vstack(rows); y = np.concatenate(ys)
    scale = np.maximum(np.abs(Y).max(0), 1e-12)                 # escalado de columnas: mejor condicionado
    th, sd, r2, rms, cond = _lstsq(Y / scale, y)
    th, sd = th / scale, sd / scale
    d = DeltaDynamics(m)
    nominal = [d.I_b, d.m_p, d.g_arm, m.b_visc, m.tau_coul]
    return dict(theta=th.tolist(), sd=sd.tolist(), nominal=nominal, r2=r2, rms=rms, cond=float(cond),
                n=int(len(y)), names=[p[0] for p in PARAMS])


def apply_to_model(m, res, payload_known=0.0):
    """Nuevo DeltaModel con J_m, fricciones y masa de plataforma identificadas
    (los términos de brazo y codo se mantienen del CAD)."""
    I_b, m_p, _, b, tc = res["theta"]
    d = DeltaDynamics(m)
    J_m = max(1e-5, I_b - (d.I_b - m.J_m))
    m_plat = max(1e-3, m.m_plataforma + (m_p - d.m_p) - payload_known)
    return m.copy(J_m=J_m, b_visc=max(0.0, b), tau_coul=max(0.0, tc), m_plataforma=m_plat)


def excitation_trajectory(m, T=8.0, amp_deg=12.0, dt=None):
    """Trayectoria articular excitante (serie de Fourier de 3 armónicos por
    motor, frecuencias distintas) alrededor de la pose de inicio: buena para
    identificar porque hace cond(Y) pequeño."""
    dt = dt or m.dt
    t = np.arange(0, T, dt)
    q0 = m.home_q - np.radians(25)
    A = np.radians(amp_deg)
    w0 = 2 * np.pi / T
    q = np.zeros((len(t), 3))
    rng = np.random.default_rng(3)
    for i in range(3):
        for h, a in zip((1, 2, 3), A * np.array([0.6, 0.3, 0.15])):
            ph = rng.uniform(0, 2 * np.pi)
            q[:, i] += a * (np.sin((h + i) * w0 * t + ph) - np.sin(ph))
    win = np.minimum(1, np.minimum(t, T - t) / 0.5)              # entra y sale con suavidad
    q = q0 + q * (win ** 2 * (3 - 2 * win))[:, None]
    return t, q
