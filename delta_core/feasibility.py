# Copyright (c) 2026 Jorge Nicolas Garzón Acevedo (jngarzona@unal.edu.co)
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""¿Puede el robot cumplir la rutina en el tiempo pedido?

Al escalar el tiempo de una rutina por 1/k (k > 1 = más rápido), en cada
instante las velocidades articulares se multiplican por k y las
aceleraciones por k². Con la dinámica del modelo:

    tau(k) = k² · (M(q)·q̈ + C(q, q̇)·q̇)  +  G(q)  +  b·k·q̇  +  τc·sign(q̇)

Cada MX-64 tiene una recta par-velocidad (par de bloqueo a 0 rpm, 0 N·m a la
velocidad en vacío) y un límite de par por software. La mayor k que respeta
ambas cosas en toda la rutina (con un margen por la incertidumbre del modelo)
da la duración mínima alcanzable: el control deslizante de velocidad no deja
pasar de ahí.
"""
from __future__ import annotations

import numpy as np

from .dynamics import DeltaDynamics
from .kinematics import geometry as geo

MARGEN = 0.85          # se usa el 85 % del par y de la velocidad disponibles
K_MAX = 6.0            # nunca más de 6 veces más rápido que la rutina base


def _components(m, traj, payload, n_max=240):
    """Muestras (q̇, A, G) de la rutina base (k = 1), A = M·q̈ + C·q̇."""
    q, qd, qdd = traj.joint_reference(m)
    step = max(1, len(q) // n_max)
    idx = np.arange(0, len(q), step)
    dyn = DeltaDynamics(m, payload)
    QD, A, G = [], [], []
    for k in idx:
        if np.any(np.isnan(q[k])):
            continue
        p = traj.p[k]
        M, h, _ = dyn.terms(q[k], qd[k], p)
        _, g, _ = dyn.terms(q[k], np.zeros(3), p)
        QD.append(qd[k]); A.append(M @ qdd[k] + h - g); G.append(g)
    return np.array(QD), np.array(A), np.array(G)


def _check(m, QD, A, G, k):
    """Devuelve (ok, razón, motor) para el factor k."""
    w = np.abs(QD) * k
    if np.any(w > MARGEN * m.w_noload):
        i = int(np.argmax(np.max(w, axis=0)))
        return False, "velocidad", i
    tau = k * k * A + G + m.b_visc * k * QD + m.tau_coul * np.sign(QD)
    curve = m.tau_stall * np.clip(1 - w / m.w_noload, 0, 1)
    same = np.sign(tau) == np.sign(QD)
    lim = MARGEN * np.where(same, np.minimum(curve, m.tau_lim), m.tau_lim)
    over = np.abs(tau) - lim
    if np.any(over > 0):
        i = int(np.argmax(np.max(over, axis=0)))
        return False, "par", i
    return True, "", -1


def speed_limit(m, traj, payload=0.0):
    """Analiza la rutina base (la que se ve con el control al 100 %).

    Devuelve dict(k_max, t_base, t_min, limita, motor, ok_base):
      k_max   factor de velocidad máximo alcanzable (1.0 = 100 %)
      t_min   duración mínima de la rutina [s]
      limita  'par' o 'velocidad' (lo que se agota primero); motor: índice 0..2
    """
    QD, A, G = _components(m, traj, payload)
    t_base = float(traj.duration)
    if len(QD) == 0:
        return dict(k_max=1.0, t_base=t_base, t_min=t_base, limita="alcance", motor=-1, ok_base=False)
    ok, why, mot = _check(m, QD, A, G, K_MAX)
    if ok:
        return dict(k_max=K_MAX, t_base=t_base, t_min=t_base / K_MAX, limita="tope de la interfaz", motor=-1, ok_base=True)
    lo, hi = 0.0, K_MAX
    for _ in range(30):
        mid = 0.5 * (lo + hi)
        ok_mid, w_, mo_ = _check(m, QD, A, G, mid)
        if ok_mid:
            lo = mid
        else:
            hi, why, mot = mid, w_, mo_
    lo = max(lo, 1e-3)
    return dict(k_max=lo, t_base=t_base, t_min=t_base / lo, limita=why, motor=mot, ok_base=lo >= 1.0)


def explain(res, ids=None):
    """Texto corto para la interfaz."""
    if res["motor"] < 0:
        return f"Máximo {res['k_max'] * 100:.0f} % ({res['limita']})"
    mid = ids[res["motor"]] if ids else res["motor"] + 1
    que = "el par" if res["limita"] == "par" else "la velocidad"
    return (f"Máximo {res['k_max'] * 100:.0f} % · duración mínima {res['t_min']:.2f} s "
            f"(limita {que} del motor {mid})")


def segment_min_time(m, p0, p1, payload=0.0, dt=0.005):
    """Tiempo mínimo de un tramo quíntico p0 -> p1 (lo usa el modo colaborativo)."""
    from .trajectory import point_to_point
    d = float(np.linalg.norm(np.asarray(p1) - np.asarray(p0)))
    if d < 1e-4:
        return 0.0
    tr = point_to_point(p0, p1, 1.0, dt)
    return speed_limit(m, tr, payload)["t_min"]


__all__ = ["speed_limit", "explain", "segment_min_time", "MARGEN", "geo"]
